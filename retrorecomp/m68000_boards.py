"""One or several MC68000 of an arcade board on the Musashi chain: the piece the arcade machines added from December 2026 share.

A board declares its CPUs (`BoardCpu`) and where their code can be (`CodeRegion`). This module writes the guarded native steps of each
CPU, stages the pinned Musashi and gives the CMake text of one static library per CPU (an *instance*). An instance runs in
`native/m68000_board_cpu.c`; `native/m68000_board_sched.c` keeps the instances of one board in step.

The instruction bodies, the decoder, the state rules and the Musashi corrections are the shared ones of the 68000 machines, imported and
never edited. The generator is the CPS-1's (`cps1_codegen.generate_m68k`) with its names and its memory map made parameters: the CPS-1
keeps its own, so that no existing game moves, and `tools/m68000_boards_selftest.py` compares the two texts byte for byte. What differs
from the CPS-1 on purpose is in the runner and in the staged Musashi (`BOARD_OPS`).

Nothing here knows a machine by name. Generated code is a build product of the player's own ROMs and is never distributed.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from .conversion_common import replace_counted
from .dense_tables import dense_map
from .core import run
from .m68000 import adapt_semantics, instruction_literal, mnemonic_names, operation_bodies
from .m68000_state_rules import adapt_state_rules
from .megadrive_codegen import write_changed
from .musashi_fixes import adapt_musashi_ops
from .neogeo_codegen import canonical_instruction, decoder_tool, shared_registers, structural_body, structural_key
from .paths import ASSETS, ROOT

MUSASHI_FILES = ('m68k.h', 'm68kcpu.c', 'm68kcpu.h', 'm68kops.c', 'm68kops.h', 'm68kfpu.c', 'm68kmmu.h')
NATIVE_FILES = ('m68000_board_cpu.c', 'm68000_board_cpu.h', 'm68000_board_instance.h', 'm68000_board_names.h',
                'm68000_state_helpers.h')
SCHEDULER_FILES = ('m68000_board_sched.c', 'm68000_board_sched.h', 'm68000_board_observe.c', 'm68000_board_observe.h')
CHUNKS = 16
MAX_CPUS = 4
SLOT = 32                      # bytes of one observed window in the decoding image (the window, then filler)


@dataclass(frozen=True)
class CodeRegion:
    """A place the code of one CPU can run from.

    `number` is what the board's code view answers for it. `swept`: an immutable image, every even offset translated, no word compared at
    run time (the board must answer this number only while the CPU would fetch exactly this image: for an encrypted CPU, one region per
    decryption state). Otherwise the region is RAM: only the instructions a reference run saw, each guarded by the live words the CPU
    would execute."""
    name: str
    number: int
    size: int
    base: int = 0              # the CPU address the code is decoded at; branches follow the live PC at run time
    swept: bool = False
    dense: bool = True         # observed: a table with one entry per word, or (False) a sorted list for a region with little code


@dataclass(frozen=True)
class Naming:
    """The names the generated text uses: `board_naming` for an instance; the tests give the CPS-1's."""
    prefix: str                # of every C symbol of the CPU
    step_type: str
    header: str                # the runner's header, included by the steps
    stem: str                  # of the generated files
    swept_constant: str | None = None          # the region a swept lookup tests, as text; None: the region's number
    dispatcher: bool = True                    # one function that picks the lookup from the region's number


@dataclass(frozen=True)
class BoardCpu:
    """One 68000 of a board. `encrypted`: the instruction fetches and the PC-relative reads go through views of their own, and the board is
    told of `CMPI.L #x,Dn` and `RTE` (the FD1094's state changes; a CPU with one fixed decrypted view ignores them). `native` False: the
    interpreted instance alone, with no region and nothing generated (a board written before its game's steps exist). `next_pc`: the board asks, in a
    read handler, for the address after the words the instruction has read (an unmapped read that answers the word there)."""
    index: int
    regions: tuple[CodeRegion, ...] = ()
    encrypted: bool = False
    native: bool = True
    observed_limit: int = 65536
    next_pc: bool = False


def board_naming(cpu: BoardCpu) -> Naming:
    return Naming(f'rr_bd{cpu.index}', 'RrBoardStep', 'm68000_board_cpu.h', 'board')


def check(cpus) -> tuple[BoardCpu, ...]:
    """The declaration of a board, refused when it cannot be right."""
    cpus = tuple(cpus)
    if not 1 <= len(cpus) <= MAX_CPUS or [cpu.index for cpu in cpus] != list(range(len(cpus))):
        raise ValueError('The 68000 of a board are numbered 0, 1, 2... (four at most).')
    for cpu in cpus:
        numbers, names = [region.number for region in cpu.regions], [region.name for region in cpu.regions]
        if not cpu.native and not cpu.regions:
            continue
        if not cpu.regions or len(set(numbers)) != len(numbers) or len(set(names)) != len(names) or min(numbers) < 1:
            raise ValueError('The code regions of a 68000 need distinct names and distinct numbers from 1.')
        for region in cpu.regions:
            if not re.fullmatch(r'[a-z][a-z0-9_]*', region.name):
                raise ValueError(f'Invalid code region name: {region.name!r}.')
            if region.size < 2 or region.size & 1 or region.base & 1 or not 0 <= region.base <= 0x1000000 - region.size:
                raise ValueError(f'The code region {region.name} is not an even range of the 24-bit space.')
    return cpus


# ---------------------------------------------------------------- semantics

def decrypted_reads(helper: str) -> str:
    """The translated instructions of an encrypted CPU read their PC-relative operands through the board's fetch view. The text is the
    CPS-2's (`cps1_codegen.adapt_decrypted_reads`); a test compares the two results."""
    def once(old: str, new: str) -> None:
        nonlocal helper
        helper = replace_counted(helper, old, new, count=1, error=lambda missing: ValueError(
            'The MC68000 helpers changed: check the PC-relative reads of an encrypted CPU.'))
    once('static uint32_t read_ea_ex(',
         'extern unsigned m68k_read_pcrelative_8(unsigned), m68k_read_pcrelative_16(unsigned), m68k_read_pcrelative_32(unsigned);\n'
         'static uint32_t mem_read_pc(M68KSize sz, uint32_t a) {\n'
         '    switch (sz) { case M68K_SIZE_B: return m68k_read_pcrelative_8(a);\n'
         '                  case M68K_SIZE_L: return m68k_read_pcrelative_32(a);\n'
         '                  default:          return m68k_read_pcrelative_16(a); }\n}\n\n'
         'static uint32_t read_ea_ex(')
    once('return mem_read(sz, (uint32_t)((int32_t)pc + (int32_t)d16)); }', 'return mem_read_pc(sz, (uint32_t)((int32_t)pc + (int32_t)d16)); }')
    once('return mem_read(sz, (uint32_t)(pc + xv + (int32_t)d8)); }', 'return mem_read_pc(sz, (uint32_t)(pc + xv + (int32_t)d8)); }')
    once('    int sb = (sz == M68K_SIZE_L) ? 4 : 2;\n\n    ExtR er2;',
         '    int sb = (sz == M68K_SIZE_L) ? 4 : 2;\n    const int movem_pc = (mode == 7 && (reg == 2 || reg == 3));\n\n    ExtR er2;')
    once('uint32_t v = m68k_read32(mb); mb += 4;', 'uint32_t v = movem_pc ? mem_read_pc(M68K_SIZE_L, mb) : m68k_read32(mb); mb += 4;')
    once('uint32_t v = (uint32_t)(int32_t)(int16_t)m68k_read16(mb); mb += 2;',
         'uint32_t v = (uint32_t)(int32_t)(int16_t)(movem_pc ? mem_read_pc(M68K_SIZE_W, mb) : m68k_read16(mb)); mb += 2;')
    return helper


def write_semantics(project: Path, naming: Naming, *, encrypted: bool = False) -> tuple[Path, str]:
    """(engine checkout, adapted interpreter text): writes the helpers and the arithmetic clocks every step file uses."""
    engine = ROOT / '.deps/segagenesisrecomp'
    if not (engine / 'external/m68k-recomp-core/common/m68k_decoder.h').is_file():
        from .console16 import dependencies16
        engine, *_ = dependencies16('md', print)
    from .console16 import REPOSITORIES
    if run(['git', '-C', engine, 'rev-parse', 'HEAD']).strip() != REPOSITORIES['md'][1]:
        raise ValueError('MC68000 translation dependency differs from its qualified pin.')
    prefix = naming.prefix
    source = adapt_state_rules(adapt_semantics((engine / 'runner/m68k_interp.c').read_text(encoding='utf-8'), hook_prefix=prefix))
    helper = source[source.index('static uint32_t szmask('):source.index('static uint8_t *s_exec_cov')]
    helper = helper[:helper.rfind('/* =====')]
    timing = source[source.index('static int interp_popcount16('):source.index('static void interp_account_cycles(')]
    timing = timing[:timing.rfind('/* The emit_cycle_accounting')]
    if encrypted:
        helper = decrypted_reads(helper)
    write_changed(project / f'{naming.stem}_step_semantics.h',
        '/* Qualified MC68000 helpers; see embedded GenesisRecomp notices. */\n'
        f'#pragma once\n#include "m68kcpu.h"\n#include "{naming.header}"\n#include <stddef.h>\n'
        f'#define s_illegal_ea {prefix}_illegal_ea\n'
        'static int interp_ea_read_cost(int ea,M68KSize sz);\n'
        'static int game_instruction_hook_site(uint32_t pc) {(void)pc;return 0;}\n'
        'static int genesis_game_instruction_hook(uint32_t pc) {(void)pc;return 0;}\n'
        'static void discover(uint32_t pc) {(void)pc;}\n' + shared_registers(helper + '\n' + timing))
    prefetch = (ASSETS / 'native/md_prefetch.inc').read_text(encoding='utf-8')
    arithmetic = prefetch[prefetch.index('unsigned rr_md_multiply_clocks('):prefetch.index('void rr_md_arithmetic_phase(')]
    write_changed(project / f'{naming.stem}_arithmetic.c', f'#include "{naming.header}"\n' + arithmetic.replace('rr_md_', prefix + '_') +
        f'\nvoid {prefix}_arithmetic_phase(unsigned base,unsigned ea,int multiply) {{\n'
        f' (void)multiply;{prefix}_arithmetic_cycles=base+ea;\n}}\n')
    for name, path in (('m68k_decoder.h', 'external/m68k-recomp-core/common/m68k_decoder.h'),
                       ('rom_parser.h', 'recompiler/src/rom_parser.h')):
        write_changed(project / name, (engine / path).read_text(encoding='utf-8'))
    return engine, source


def instruction_bodies(source: str, prefix: str, *, encrypted: bool = False, corrected: bool = True) -> dict[str, str]:
    """The body of each operation. RESET tells the board through a hook and takes its clocks. For an encrypted CPU, CMPI.L on a data
    register and RTE tell the board where Musashi calls its callbacks: before the flags, and before the frame is read. `corrected` False: the
    shared bodies as the CPS-1 uses them (the comparison with its generator)."""
    bodies = operation_bodies(source)
    bodies['MN_RESET'] = ('if (!(g_cpu.SR & SR_S))\n'
                          f'            return {prefix}_instruction_exception(next_pc, 8, ins->addr, 34);\n'
                          f'        {prefix}_reset_instruction();\n'
                          f'        {prefix}_arithmetic_cycles = CYC_RESET + CYC_INSTRUCTION[ins->words[0]];\n'
                          '        return M68KI_OK;')
    if corrected:
        # NEGX of zero with X set borrows: the shared helper looks at the operand alone and cleared C and X (seen by the differential runs of the
        # review of 2 December 2026, absent from the vectors).
        anchor = '            flags_sub(0u, a, r, sz);\n'
        bodies['MN_NEGX'] = replace_counted(bodies['MN_NEGX'], anchor, anchor + '            if (x) g_cpu.SR |= SR_C | SR_X;\n', count=1,
            error=lambda missing: ValueError('Pinned 68000 NEGX body changed; its correction is refused.'))
    if encrypted:
        anchor = '        if (ins->mnemonic == MN_CMPI) {\n'
        bodies['MN_CMPI'] = replace_counted(bodies['MN_CMPI'], anchor, anchor +
            f'            if (sz == M68K_SIZE_L && ((ins->src_ea >> 3) & 7) == 0) {prefix}_state_compare(imm, (unsigned)(ins->src_ea & 7));\n',
            count=1, error=lambda missing: ValueError('Pinned 68000 CMPI body changed; the state hook of an encrypted CPU is refused.'))
        anchor = '        uint16_t restored_sr = pop16();\n'
        bodies['MN_RTE'] = replace_counted(bodies['MN_RTE'], anchor, f'        {prefix}_state_rte();\n' + anchor,
            count=1, error=lambda missing: ValueError('Pinned 68000 RTE body changed; the state hook of an encrypted CPU is refused.'))
    return bodies


# ---------------------------------------------------------------- decoding

# Instructions of the 68000 whose table entry has no clocks: the handler charges them all.
DATA_CLOCKS = frozenset(('m68k_op_reset', 'm68k_op_divu_16_d', 'm68k_op_divs_16_d'))


def legal_words(musashi: str) -> frozenset[int]:
    """The first words the 68000 runs, read from the opcode table of the pinned Musashi (`m68kops.c`: an entry with 68000 clocks).

    The pinned decoder also accepts some six thousand words that are no 68000 instruction (a byte operation on an address register, an immediate
    destination, instructions of later CPUs). The reference takes the illegal exception there, so they get no native step: they are
    interpreted and counted."""
    entries = re.findall(r'\{(m68k_op_\w+)\s*, 0x([0-9a-f]{4}), 0x([0-9a-f]{4}), \{\s*(\d+),', musashi)
    if len(entries) < 1500:
        raise ValueError('Pinned Musashi changed: its opcode table cannot be read.')
    words = set()
    if not DATA_CLOCKS <= {name for name, *_ in entries}:
        raise ValueError('Pinned Musashi changed: an instruction whose clocks depend on its data has another name.')
    for name, mask, match, clocks in entries:
        if int(clocks) or name in DATA_CLOCKS:
            free, base = ~int(mask, 16) & 0xffff, int(match, 16)
            part = free
            while True:
                words.add(base | part)
                if not part:
                    break
                part = (part - 1) & free
    return frozenset(words)


def observed_windows(region: CodeRegion, records, limit: int) -> list[tuple[int, bytes]]:
    """The bounded observations of one RAM region: (offset, up to eight words), sorted, each once. A record of another shape is dropped."""
    unique = set()
    for record in records or ():
        offset, words = record.get('offset'), record.get('words')
        if type(offset) is not int or not 0 <= offset < region.size or offset & 1:
            continue
        if not isinstance(words, str) or len(words) % 4 or not re.fullmatch(r'[0-9a-fA-F]{4,32}', words):
            continue
        data = bytes.fromhex(words)
        if offset + len(data) <= region.size:
            unique.add((offset, data))
        if len(unique) > limit:
            raise ValueError(f'68000 RAM code observation bound exceeded ({region.name}: more than {limit}).')
    return sorted(unique)


def observed_rows(cpu: BoardCpu, document: dict) -> dict[str, list[dict]]:
    """What a run of the game gathered (`rr_observed_write`, native/m68000_board_observe.h), as the records `generate` takes, by region name. The
    rows of a region the CPU does not declare as RAM are left out: a swept region has every step it can have."""
    names = {region.number: region.name for region in cpu.regions if not region.swept}
    records: dict[str, list[dict]] = {name: [] for name in names.values()}
    for row in document.get('rows', ()):
        if row.get('region') in names:
            records[names[row['region']]].append({'offset': row['offset'], 'words': row['words']})
    return records


def _decode(decoder, work: Path, log: Path, name: str, image: bytes, base: int, pcs, scan: int = 0) -> list[dict]:
    (work / f'{name}.bin').write_bytes(image)
    (work / f'{name}-pcs.txt').write_text(''.join(f'{pc:06x}\n' for pc in pcs), encoding='ascii')
    run([decoder, work / f'{name}.bin', f'{base:x}', work / f'{name}-pcs.txt', work / f'{name}.json',
         *([f'{scan:x}'] if scan else [])], log=log)
    return json.loads((work / f'{name}.json').read_text(encoding='utf-8'))


def slot_image(windows) -> bytes:
    """One slot per window: its bytes, then the 0xff the decoder reads past the end of a lone window."""
    return b''.join(data.ljust(SLOT, b'\xff') for _, data in windows)


def placed(ins: dict | None, region: CodeRegion, offset: int, data: bytes) -> dict | None:
    """What the decoder gave at a slot, moved to the window's own address: the instruction's address and the target of a relative branch.
    None when the instruction does not fit the observed bytes."""
    if ins is None or ins['byte_length'] > len(data):
        return None
    address = region.base + offset
    moved = dict(ins, addr=address)
    first = ins['words'][0]
    # Bcc, BRA, BSR, DBcc, and JSR / JMP d16(PC) (whose body computes the target from the live PC; only the descriptor carries it).
    if ins['has_target'] and (first & 0xf000 == 0x6000 or first & 0xf0f8 == 0x50c8 or first in (0x4eba, 0x4efa)):
        moved['target_addr'] = (ins['target_addr'] + address - ins['addr']) & 0xffffff
    return moved


def decode_windows(decoder, work: Path, log: Path, region: CodeRegion, windows) -> list[dict | None]:
    """The first instruction of each observed window, as if it were decoded alone at its own address, in one run of the decoder."""
    result = []
    step = 0x1000000 // SLOT - 1
    for start in range(0, len(windows), step):
        part = windows[start:start + step]
        image = slot_image(part)
        found = {ins['addr']: ins for ins in _decode(decoder, work, log, 'windows', image, 0, range(0, len(image), SLOT))}
        result += [placed(found.get(index * SLOT), region, offset, data) for index, (offset, data) in enumerate(part)]
    return result


# ---------------------------------------------------------------- generator

def _observed_lookup(naming: Naming, region: CodeRegion, count: int) -> str:
    """The C lookup of one RAM region: the first observed variant at the offset whose words are all the live ones."""
    prefix, step = naming.prefix, naming.step_type
    match = f'''        const {step} *op=&entries[index-1];
        if(op->instruction.byte_length>available)continue;
        int match=1;
        for(unsigned n=0;n<(unsigned)op->instruction.word_count;++n) {{
            uint16_t actual;
            if(!{prefix}_code_word(pc+n*2u,&actual) || actual!=op->instruction.words[n]) {{match=0;break;}}
        }}
        if(match)return op;
    }}
    return NULL;
}}
'''
    head = (f'const {step} *{prefix}_{region.name}_native_lookup(uint32_t pc,uint32_t offset,unsigned available) {{\n'
            f'    if(offset>={region.size}u || (offset&1u))return NULL;\n')
    if region.dense:
        return head + f'    for(unsigned index={region.name}_map_at(offset>>1);index;index=ram_next_at(index-1)) {{\n' + match
    return head + f'''    unsigned low=0,high={count}u;
    while(low<high) {{
        unsigned middle=low+(high-low)/2;
        if({region.name}_keys_at(middle)<(offset>>1))low=middle+1;else high=middle;
    }}
    if(low=={count}u || {region.name}_keys_at(low)!=(offset>>1))return NULL;
    for(unsigned index={region.name}_heads_at(low);index;index=ram_next_at(index-1)) {{
''' + match


def _index_text(naming: Naming, regions, images: dict, instructions, positions, records, table, declarations) -> str:
    """`steps/<stem>_step_index.c`: the descriptors and the tables that find a step from a region and an offset."""
    prefix = naming.prefix
    heads: dict[int, dict] = {region.number: {} for region in regions if not region.swept}
    following = [0] * len(records)
    for index in range(len(records) - 1, -1, -1):
        chain = heads.get(records[index]['region'])
        if chain is not None:
            following[index] = chain.get(records[index]['offset'] >> 1, 0)
            chain[records[index]['offset'] >> 1] = index + 1

    def array(name: str, length, values) -> str:          # `length` stays for the callers; the table is as long as its values
        return dense_map(name, list(values)).text

    text = (f'#include "{naming.header}"\n#include <stddef.h>\n' + ''.join(declarations) +
            f'static const {naming.step_type} entries[]={{\n' + (',\n'.join(table) or '{{0}}') + '\n};\n')
    places: dict[int, dict] = {region.number: {} for region in regions if region.swept}
    for ins, position in zip(instructions, positions):
        if ins['region'] in places:
            places[ins['region']][ins['offset'] >> 1] = position
    for region in regions:
        if region.swept:
            words = len(images[region.name]) // 2
            text += array(f'{region.name}_map', words, (places[region.number].get(i, 0) for i in range(words)))
    for region in regions:
        if not region.swept and region.dense:
            text += array(f'{region.name}_map', region.size // 2, (heads[region.number].get(i, 0) for i in range(region.size // 2)))
    if heads:
        text += array('ram_next', '', following)
    for region in regions:
        if not region.swept and not region.dense:
            offsets = sorted(heads[region.number])
            text += array(f'{region.name}_keys', '', offsets) + array(f'{region.name}_heads', '', (heads[region.number][key] for key in offsets))
    cases = []
    for region in regions:
        if region.swept:
            infix = '' if naming.swept_constant else region.name + '_'
            text += f'''const {naming.step_type} *{prefix}_{infix}native_lookup(uint32_t region,uint32_t offset) {{
    if(region!={naming.swept_constant or f'{region.number}u'} || (offset&1u) || offset>={len(images[region.name])}u)return NULL;
    unsigned index={region.name}_map_at(offset>>1);return index?&entries[index-1]:NULL;
}}
'''
            cases.append(f'    case {region.number}:return {prefix}_{infix}native_lookup(region,offset);\n')
        else:
            text += _observed_lookup(naming, region, len(heads[region.number]))
            cases.append(f'    case {region.number}:return {prefix}_{region.name}_native_lookup(pc,offset,available);\n')
    if naming.dispatcher:
        text += (f'const {naming.step_type} *{prefix}_step(uint32_t region,uint32_t pc,uint32_t offset,unsigned available) {{\n'
                 '    switch(region) {\n' + ''.join(cases) + '    default:return NULL;\n    }\n}\n')
    return text


def generate_steps(project: Path, naming: Naming, regions, images: dict, observed: dict, *, limit: int = 65536, encrypted: bool = False,
                   bodies_of=None, legal: frozenset[int] | None = None) -> dict:
    """Write `steps/` for one CPU: the native step of each distinct form and the index that finds it. `images` gives the bytes of each
    swept region, `observed` the records of each RAM region ({'offset', 'words'}), both keyed by the region's name. `legal`: the first words that may have a
    step (`legal_words`); None: every word the decoder accepts, as the CPS-1 does."""
    engine, source = write_semantics(project, naming, encrypted=encrypted)
    names = mnemonic_names(engine)
    bodies = (bodies_of or (lambda text: instruction_bodies(text, naming.prefix, encrypted=encrypted)))(source)

    def has_step(ins: dict) -> bool:
        name = names[ins['mnemonic']]
        return name in bodies and (legal is None or name == 'MN_ILLEGAL' or ins['words'][0] in legal)

    decoder = decoder_tool(engine)
    work, log = project / 'decode', project / 'decode.log'
    work.mkdir(parents=True, exist_ok=True)
    instructions, details, decoded_total, guarded = [], {}, 0, {}
    for region in regions:
        if region.swept:
            image = images[region.name]
            if not image or len(image) > region.size or len(image) & 1:
                raise ValueError(f'The image of the code region {region.name} does not fit its declaration.')
            # Reset and exception vectors are roots; the sweep tries every even offset anyway.
            end = region.base + len(image)
            roots = {int.from_bytes(image[n:n + 4], 'big') for n in range(4, min(0x100, len(image) - 3), 4)} | {region.base}
            entries = sorted(pc for pc in roots if region.base <= pc < end and not pc & 1)
            decoded = _decode(decoder, work, log, region.name, image, region.base, entries, len(image))
            accepted = [dict(ins, region=region.number, offset=ins['addr'] - region.base) for ins in decoded if has_step(ins)]
            instructions += accepted
            decoded_total += len(decoded)
            details[region.name] = {'bytes': len(image), 'sha256': hashlib.sha256(image).hexdigest(), 'translated_positions': len(accepted)}
            continue
        windows = observed_windows(region, observed.get(region.name, ()), limit)
        keys = set()
        for (offset, _), ins in zip(windows, decode_windows(decoder, work, log, region, windows)):
            if ins is None or not has_step(ins):
                continue
            key = (offset, tuple(ins['words'][:ins['word_count']]))
            if key not in keys:
                keys.add(key)
                instructions.append(dict(ins, region=region.number, offset=offset))
        guarded[region.name] = len(keys)
    instructions.sort(key=lambda ins: (ins['region'], ins['offset'], tuple(ins['words'])))
    swept = {region.number for region in regions if region.swept}
    prefix, stem = naming.prefix, naming.stem
    chunks = [[] for _ in range(CHUNKS)]
    declarations, table, descriptors, forms, positions, records = [], [], {}, {}, [], []
    for ins in instructions:
        name = names[ins['mnemonic']]
        literal = instruction_literal(canonical_instruction(ins, name), name)
        # A swept image shares its descriptors, over the states of an encrypted CPU too; a RAM variant keeps its own place in a chain.
        key = (literal, None, 0) if ins['region'] in swept else (literal, ins['offset'], ins['region'])
        if key not in descriptors:
            form = structural_key(ins)
            if form not in forms:
                symbol = f'{prefix}_form_{len(forms)}'
                forms[form] = symbol
                body = structural_body(ins, name, bodies[name]).replace('rr_ng_', prefix + '_')
                chunks[(ins['words'][0] >> 1) % CHUNKS].append(
                    f'M68kiStatus {symbol}(const M68KInstr *compiled,uint32_t *next_pc) {{\n{body}}}\n')
                declarations.append(f'extern M68kiStatus {symbol}(const M68KInstr*,uint32_t*);\n')
            descriptors[key] = len(table) + 1
            records.append(ins)
            table.append('{' + literal + f',{forms[form]}' + '}')
        positions.append(descriptors[key])
    steps = project / 'steps'
    steps.mkdir(exist_ok=True)
    for index, chunk in enumerate(chunks):
        write_changed(steps / f'{stem}_step_part{index:02d}.c', f'#include "{stem}_step_semantics.h"\n' + shared_registers('\n'.join(chunk)))
    write_changed(steps / f'{stem}_step_index.c', _index_text(naming, regions, images, instructions, positions, records, table, declarations))
    return {'decoded': decoded_total, 'translated_rom_positions': sum(entry['translated_positions'] for entry in details.values()),
            'regions': details, 'guarded_variants': guarded, 'unique_descriptors': len(table), 'structural_bodies': len(forms),
            'semantics_sha256': hashlib.sha256(source.encode()).hexdigest()}


def generate(project: Path, cpus, images: dict, observed: dict | None = None) -> list[dict]:
    """The native steps of every CPU of a board, each in `project/cpu<index>`. `images` and `observed` are keyed by the CPU's index, then by
    the region's name."""
    results = []
    legal = legal_words((_geolith() / 'src/m68k/m68kops.c').read_text(encoding='utf-8')) if any(cpu.native for cpu in cpus) else None
    for cpu in check(cpus):
        if not cpu.native:
            results.append({'interpreted_only': True})
            continue
        folder = project / f'cpu{cpu.index}'
        folder.mkdir(parents=True, exist_ok=True)
        results.append(generate_steps(folder, board_naming(cpu), cpu.regions, images.get(cpu.index, {}), (observed or {}).get(cpu.index, {}),
                                      limit=cpu.observed_limit, encrypted=cpu.encrypted, legal=legal))
    return results


# ---------------------------------------------------------------- staged Musashi

# (what, pattern of the pinned text, replacement, number of places). Each is the 68000's own behaviour, the one the translated steps
# already have: without it the interpreted reference makes other bus accesses than the native code, and on a board a read can acknowledge an
# interrupt or swap a buffer.
BOARD_OPS = (
    ('CLR and Scc read their memory operand before they write it',
     r'\tm68ki_write_(8|16|32)\((EA_\w+\(\)), (0|0xff|COND_\w+\(\) \? 0xff : 0)\);\n',
     r'\t{ unsigned operand = \2; (void)m68ki_read_\1(operand); m68ki_write_\1(operand, \3); }\n', 167),
    ('MOVEM to registers ends with the read of one more word',
     r'(static void m68k_op_movem_(?:16|32)_er_\w+\(void\)\n\{(?:(?!\n\}).)*?)(\n\tUSE_CYCLES\(count<<CYC_MOVEM_[WL]\);)',
     r'\1\n\t(void)m68ki_read_16(ea);\2', 16),
    # N, Z and V are undefined after a divide by zero: the interpreter follows the translated steps, which clear the four flags. The clocks come after
    # the trap, so that its stack writes see the start of the instruction, as on the native path; the same for CHK.
    ('a divide by zero clears N, Z, V and C, and its clocks are charged after the trap',
     r'(\tif\(CPU_TYPE_IS_000\(CPU_TYPE\)\)\n\t\tUSE_CYCLES\(CYC_INSTRUCTION\[REG_IR\]\);\n)(\tm68ki_exception_trap\(EXCEPTION_ZERO_DIVIDE\);\n)',
     r'\tFLAG_N = NFLAG_CLEAR;\n\tFLAG_Z = ZFLAG_CLEAR;\n\tFLAG_V = VFLAG_CLEAR;\n\tFLAG_C = CFLAG_CLEAR;\n\2\1', 22),
    ('the clocks of a CHK trap are charged after the trap',
     r'(\tif\(CPU_TYPE_IS_000\(CPU_TYPE\)\)\n\t\tUSE_CYCLES\([^;]*\);\n)(\tFLAG_N = \(src < 0\)<<7;\n\tm68ki_exception_trap\(EXCEPTION_CHK\);\n)', r'\2\1', 11),
    # A branch or a jump to itself is an instruction like another: the pinned text skipped its turns to the end of the slice, one too many when
    # the slice was a multiple of its clocks, so that the result depended on how the runs were cut.
    ('a branch or a jump to itself takes its clocks turn by turn',
     r'\t+if\(REG_PC == REG_PPC\)\n\t+USE_ALL_CYCLES\(\);\n', '', 11),
    # STOP is one rule for the two paths: the CPU is stopped and charged the instruction, and the run function ends there unless the new
    # status register let an interrupt in. The pinned text threw the rest of the slice away in both cases.
    ('STOP ends the run and charges only its clocks',
     r'(\t\tCPU_STOPPED \|= STOP_LEVEL_STOP;\n\t\tm68ki_set_sr\(new_sr\);\n)\t\tif\(m68ki_remaining_cycles >= CYC_INSTRUCTION\[REG_IR\]\)\n'
     r'\t\t\tm68ki_remaining_cycles = CYC_INSTRUCTION\[REG_IR\];\n\t\telse\n\t\t\tUSE_ALL_CYCLES\(\);\n', r'\1', 1),
)


BOARD_CPU = (
    # An interrupt an instruction unmasks is entered at the instruction's end, by the run function, like any other: its entry has a clock
    # of its own, and the acknowledge sees it.
    ('a write of the status register takes no interrupt itself',
     r'(static inline void m68ki_set_sr\(unsigned value\)\n\{\n\tm68ki_set_sr_noint\(value\);\n)\tm68ki_check_interrupts\(\);\n', r'\1', 1),
    ('the three words of an exception frame are written in the order of the 68000 (low PC, status, high PC)',
     r'(static inline void m68ki_stack_frame_3word\(unsigned pc, unsigned sr\)\n\{\n)\tm68ki_push_32\(pc\);\n\tm68ki_push_16\(sr\);\n',
     r'\1\tREG_SP = MASK_OUT_ABOVE_32(REG_SP - 6);\n\tm68ki_write_16(REG_SP + 4, pc & 0xffff);\n\tm68ki_write_16(REG_SP, sr);\n'
     r'\tm68ki_write_16(REG_SP + 2, pc >> 16);\n', 1),
)


def adapt_musashi(name: str, source: str) -> str:
    """One file of an instance's Musashi: the shared corrections, then the board's. A text that moved is refused."""
    if name not in ('m68kops.c', 'm68kcpu.h'):
        return source
    text = (adapt_musashi_ops(source) if name == 'm68kops.c' else source).replace('\r\n', '\n')
    for what, pattern, replacement, count in BOARD_OPS if name == 'm68kops.c' else BOARD_CPU:
        text, made = re.subn(pattern, replacement, text, flags=re.S)
        if made != count:
            raise ValueError(f'Pinned Musashi changed ({what}: {made} places, {count} expected); the board adaptation is refused.')
    return text


def _geolith() -> Path:
    from .neogeo_build import GEOLITH_REV, pinned_dependency
    return pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV)


def stage(project: Path, cpus) -> None:
    """The sources the instances compile: the pinned Musashi with its adaptations, the runner, the scheduler."""
    check(cpus)
    geolith = _geolith()
    engine = project / 'm68k'
    engine.mkdir(parents=True, exist_ok=True)
    for name in MUSASHI_FILES:
        write_changed(engine / name, adapt_musashi(name, (geolith / 'src/m68k' / name).read_text(encoding='utf-8')))
    write_changed(engine / 'm68kconf.h', (ASSETS / 'native/m68000_board_conf.h').read_text(encoding='utf-8'))
    for name in NATIVE_FILES + SCHEDULER_FILES:
        write_changed(project / name, (ASSETS / 'native' / name).read_text(encoding='utf-8'))


def cmake(cpus) -> str:
    """One static library per CPU (`m68000_cpu0`...) and the scheduler (`m68000_sched`).

    Every file of an instance is compiled with `m68000_board_names.h` in front, which renames its external symbols. A name left out of it
    would be shared by two CPUs without an error, so tentative definitions are refused (`-fno-common`) and
    `tools/m68000_boards_selftest.py` audits the symbols of every instance.

    GCC and Clang only. A board's own functions must be linked before the instances (in the executable, or a library named first): on Linux an
    archive only answers names asked before it."""
    text = ['add_library(m68000_sched STATIC m68000_board_sched.c m68000_board_observe.c)\n'
            'target_include_directories(m68000_sched PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})\n']
    for cpu in check(cpus):
        name = f'm68000_cpu{cpu.index}'
        steps = (' cpu%d/board_arithmetic.c cpu%d/steps/board_step_index.c ' % (cpu.index, cpu.index) +
                 ' '.join(f'cpu{cpu.index}/steps/board_step_part{part:02d}.c' for part in range(CHUNKS))) if cpu.native else ''
        text.append(f'''add_library({name} STATIC m68k/m68kcpu.c m68k/m68kops.c m68000_board_cpu.c{steps})
target_include_directories({name} PRIVATE{f' cpu{cpu.index}' if cpu.native else ''} m68k ${{CMAKE_CURRENT_SOURCE_DIR}})
target_compile_definitions({name} PRIVATE RR_BD_INDEX={cpu.index} RR_BD_ENCRYPTED={int(cpu.encrypted)} RR_BD_NATIVE={int(cpu.native)} RR_BD_NEXT_PC={int(cpu.next_pc)})
target_compile_options({name} PRIVATE -fno-common -include "${{CMAKE_CURRENT_SOURCE_DIR}}/m68000_board_names.h")
if(UNIX)
  # Musashi's FPU code, which no 68000 reaches, names sqrt; on Windows the C library holds it.
  target_link_libraries({name} PUBLIC m)
endif()
''')
    return ''.join(text)
