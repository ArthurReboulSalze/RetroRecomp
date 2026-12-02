"""The Z80 that plays the sound of an arcade board beside another CPU: the piece the arcade machines added from December 2026 share.

A board declares its Z80s (`BoardZ80`): the ranges of their ROM to translate, the RAM that may run code, and whether the instruction
fetches see a view of their own (the MC-8123 and the Kabuki shape). This module stages the pinned core and writes the guarded native
steps of each Z80; `native/z80_board_cpu.c` runs them. Each Z80 is one compilation unit, so two of them never share a symbol.

The instruction bodies, the opcode forms and the corrections of the core are the shared ones of the sound Z80s (`neogeo_z80`,
`megadrive_z80`), imported and never edited. The steps are the CPS-1's (`cps1_codegen.generate_z80`) with its ROM windows, its RAM window and
its names made parameters: the CPS-1 keeps its own, so that no existing game moves, and tests compare the two texts.

Nothing here knows a machine by name. Generated code is a build product of the player's own ROMs and is never distributed.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

from .conversion_common import replace_counted
from .megadrive_codegen import write_changed
from .megadrive_z80 import opcode_key
from .neogeo_z80 import Emitter, adapt_source
from .paths import ASSETS

NATIVE_FILES = ('z80_board_cpu.c', 'z80_board_cpu.h')
MAX_CPUS = 2
ROM_LIMIT = 8 * 1024 * 1024
# The places of the pinned core this module changes. Each text must be there exactly once, or the pin moved.
NEXT_BYTE = 'static inline uint8_t nextb(z80* const z) {\n  return rb(z, z->pc++);\n}\n'
NEXT_OPCODE = NEXT_BYTE + '''
// an instruction byte (M1) is fetched through the board's own view when it has one, an operand is a data read
static inline uint8_t nextop(z80* const z) {
  return RR_BZ_FETCH(z->pc++);
}
'''
PREFIX_SITES = tuple(
    (f'  case {code}: cyc += 0; cyc += exec_opcode_{name}(z, nextb(z){extra}); break;\n',
     f'  case {code}: cyc += 0; cyc += exec_opcode_{name}(z, nextop(z){extra}); break;\n')
    for code, name, extra in (('0xCB', 'cb', ''), ('0xED', 'ed', ''), ('0xDD', 'ddfd', ', &z->ix'), ('0xFD', 'ddfd', ', &z->iy')))
STEP = '''static unsigned z80_step_s(z80* const z) {
  unsigned cyc = 0;
  if (z->halted) {
    cyc += exec_opcode(z, 0x00);
  } else {
    const uint8_t opcode = nextb(z);
    cyc += exec_opcode(z, opcode);
  }

  cyc += process_interrupts(z);
  return cyc;
}
'''
BOARD_STEP = '''#include "z80_steps.inc"
// one instruction: a native step when the live bytes are the ones it was made from, else the interpreter, counted
static int rr_bz_try(z80* const z, unsigned* cycles) {
  if (force_reference) return 0;
  uint32_t offset;
  const RrBoardZ80Step* op = BZ(code_location)(z->pc, &offset) ? rr_bz_rom_step(offset) : NULL;
  unsigned ram = op ? 0 : rr_bz_ram_first(z->pc);
  for (;;) {
    if (!op) {
      if (!ram) return 0;
      op = rr_bz_ram_step(ram);
      ram = rr_bz_ram_next(ram, z->pc);
    }
    int match = 1;
    for (unsigned n = 0; n < 4 && match; ++n) if (op->mask & (1u << n)) {
      uint8_t actual;
      // a constant byte of the form is an instruction fetch, except the last byte of DD CB d op and FD CB d op
      const int m1 = !(n == 3 && (op->bytes[0] == 0xdd || op->bytes[0] == 0xfd) && op->bytes[1] == 0xcb);
      match = BZ(code_byte)((uint16_t)(z->pc + n), m1, &actual) && actual == op->bytes[n];
    }
    if (match) { ++native_count; *cycles = op->execute(z); return 1; }
    op = NULL;
  }
}
static unsigned rr_bz_instruction(z80* const z) {
  unsigned cyc = 0;
  if (z->halted) return exec_opcode(z, 0x00);
  if (rr_bz_try(z, &cyc)) return cyc;
  note_interpreted(z->pc);
  const uint8_t opcode = nextop(z);
  return exec_opcode(z, opcode);
}
'''
# The board puts its byte on the bus when the interrupt is accepted; the pinned core uses one given in advance.
ACCEPTANCE = '''    inc_r(z);

    switch (z->interrupt_mode) {
    case 0:
      cyc += 11;
'''
BOARD_ACCEPTANCE = '''    inc_r(z);
    z->irq_data = RR_BZ_ACKNOWLEDGE();

    switch (z->interrupt_mode) {
    case 0:
      ++interpreted_count;   // the opcode the device supplies is interpreted
      cyc += 11;
'''
# The two entry points that run a whole step with the interrupts last are not used: a board step takes the requests first.
UNUSED_ENTRY = ('''Z80_EXPORT unsigned z80_step(z80* const z) {
  return z80_step_s(z);
}
''', '''Z80_EXPORT unsigned z80_step_n(z80* const z, unsigned cycles) {
  unsigned cyc = 0;
  while (cyc < cycles) {
    cyc += z80_step_s(z);
  }
  return cyc;
}
''')
UNUSED_DECLARATIONS = ('Z80_EXPORT unsigned z80_step(z80* const z); /* return cycles used */\n',
                       'Z80_EXPORT unsigned z80_step_n(z80* const z, unsigned cycles);\n')


@dataclass(frozen=True)
class BoardZ80:
    """One Z80 of a board.

    `swept`: ranges (first, end) of ROM offsets translated at every byte position. `observed`: ranges translated only where a reference run
    executed (sample banks: megabytes of data). `ram`: windows (first, end) of CPU addresses that may run code, each step guarded by the live
    bytes. `opcodes`: the instruction fetches see an image of their own. A key is the physical ROM offset, so a bank has one entry wherever it
    is mapped."""
    index: int = 0
    swept: tuple[tuple[int, int], ...] = ((0, 0x8000),)
    observed: tuple[tuple[int, int], ...] = ()
    ram: tuple[tuple[int, int], ...] = ()
    opcodes: bool = False
    seen_limit: int = 4096


def check(cpus) -> tuple[BoardZ80, ...]:
    """The declaration of a board, refused when it cannot be right."""
    cpus = tuple(cpus)
    if not 1 <= len(cpus) <= MAX_CPUS or [cpu.index for cpu in cpus] != list(range(len(cpus))):
        raise ValueError('The Z80s of a board are numbered 0, 1 (two at most).')
    for cpu in cpus:
        ranges = sorted((*cpu.swept, *cpu.observed))
        if any(not 0 <= first < end <= ROM_LIMIT for first, end in ranges) or any(a[1] > b[0] for a, b in zip(ranges, ranges[1:])):
            raise ValueError('The ROM ranges of a Z80 must be ordered, in bounds and apart.')
        windows = sorted(cpu.ram)
        if any(not 0 <= first < end <= 0x10000 for first, end in windows) or any(a[1] > b[0] for a, b in zip(windows, windows[1:])):
            raise ValueError('The RAM windows of a Z80 must lie apart in its 64 KiB.')
    return cpus


def m1_positions(raw: bytes) -> tuple[int, ...]:
    """Which of the first four bytes of an instruction are fetched with M1: the opcode, the byte after CB, ED, DD or FD, and any chain of DD and
    FD. Operands, displacements and the last byte of DD CB d op are data reads."""
    positions, pos = [], 0
    while pos < 4:
        positions.append(pos)
        op = raw[pos]
        pos += 1
        if op in (0xcb, 0xed):
            if pos < 4:
                positions.append(pos)
            break
        if op not in (0xdd, 0xfd):
            break
        if pos < 4 and raw[pos] == 0xcb:
            positions.append(pos)
            break
    return tuple(positions)


def window(rom: bytes, opcodes: bytes | None, offset: int) -> bytes:
    """The four bytes the CPU would see from a ROM offset; past the end the first bytes wrap (the guard compares the live ones)."""
    pick = [(offset + n) % len(rom) for n in range(4)]
    if opcodes is None:
        return bytes(rom[index] for index in pick)
    m1 = m1_positions(bytes(opcodes[index] for index in pick))
    return bytes(opcodes[index] if n in m1 else rom[index] for n, index in enumerate(pick))


def observed_ram(cpu: BoardZ80, records) -> list[tuple[int, tuple[int, bytes]]]:
    """(address, opcode form) of the instructions seen in the declared RAM windows, bounded and in order."""
    found = set()
    for item in records or ():
        pc, raw = item.get('address'), item.get('bytes')
        if type(pc) is not int or not any(first <= pc < end for first, end in cpu.ram):
            continue
        if not isinstance(raw, str) or not re.fullmatch('[0-9a-fA-F]{8}', raw):
            continue
        key = opcode_key(bytes.fromhex(raw))
        if key is not None:
            found.add((pc, key))
    if len(found) > cpu.seen_limit:
        raise ValueError('Z80 RAM code observation bound exceeded.')
    return sorted(found)


def observed_rom(cpu: BoardZ80, offsets, size: int) -> list[int]:
    """The offsets seen in the ranges that are not swept, bounded and in order."""
    found = sorted({offset for offset in offsets or () if type(offset) is int and offset < size
                    and any(first <= offset < end for first, end in cpu.observed)})
    if len(found) > cpu.seen_limit:
        raise ValueError('Z80 ROM code observation bound exceeded.')
    return found


def _array(kind: str, name: str, values) -> str:
    values = list(values) or [0]
    return f'static const {kind} {name}[]={{' + ','.join(map(str, values)) + '};\n'


def generate(project: Path, cpu: BoardZ80, geolith: Path, rom: bytes, seen: dict | None = None, opcodes: bytes | None = None) -> dict:
    """Write `z80cpu<n>/z80_steps.inc`. `seen` is {'rom': [offset...], 'ram': [{'address', 'bytes'}...]}, merged over the runs by the board."""
    check((cpu,) if cpu.index == 0 else (BoardZ80(), cpu))
    if bool(opcodes) != cpu.opcodes or opcodes is not None and len(opcodes) != len(rom):
        raise ValueError('The opcode view of a Z80 is as long as its ROM, and only a CPU declared with one has it.')
    emitter = Emitter(adapt_source((Path(geolith) / 'src/z80/z80.c').read_text(encoding='utf-8')))
    seen = seen or {}
    swept = [(first, min(end, len(rom))) for first, end in cpu.swept if first < len(rom)]
    forms = {first: [opcode_key(window(rom, opcodes, offset)) for offset in range(first, end)] for first, end in swept}
    places = [(offset, opcode_key(window(rom, opcodes, offset))) for offset in observed_rom(cpu, seen.get('rom'), len(rom))]
    places = [(offset, key) for offset, key in places if key is not None]
    ram = observed_ram(cpu, seen.get('ram'))
    ordered = sorted({key for row in forms.values() for key in row if key is not None} | {key for _, key in places} | {key for _, key in ram})
    if len(ordered) >= 0xffff:
        raise ValueError('Too many Z80 opcode forms.')
    indices = {key: index + 1 for index, key in enumerate(ordered)}
    functions, entries = [], []
    for index, (mask, raw) in enumerate(ordered):
        code = emitter.emit(raw)
        if 'exec_opcode' in code:
            raise ValueError('Runtime Z80 opcode dispatch leaked into AOT.')
        functions.append(f'static unsigned rr_bz_op_{index}(z80 *z) {{unsigned cyc=0;\n{code}\nreturn cyc;}}\n')
        entries.append('{' + str(mask) + ',{' + ','.join(map(str, raw)) + f'}},rr_bz_op_{index}' + '}')
    text = ['/* Generated static Z80 bodies from the pinned core; notices embedded. */\n', *functions,
            'static const RrBoardZ80Step rr_bz_entries[]={\n' + (',\n'.join(entries) or '{0,{0,0,0,0},NULL}') + '\n};\n']
    tests = []
    for first, end in swept:
        text.append(_array('uint16_t', f'rr_bz_map_{first:x}', (indices.get(key, 0) for key in forms[first])))
        tests.append(f'    if(offset>={first}u && offset<{end}u){{const unsigned index=rr_bz_map_{first:x}[offset-{first}u];'
                     'return index?&rr_bz_entries[index-1]:NULL;}\n')
    text.append(_array('uint32_t', 'rr_bz_seen_offset', (offset for offset, _ in places)))
    text.append(_array('uint16_t', 'rr_bz_seen_index', (indices[key] for _, key in places)))
    text.append(_array('uint16_t', 'rr_bz_ram_address', (pc for pc, _ in ram)))
    text.append(_array('uint16_t', 'rr_bz_ram_index', (indices[key] for _, key in ram)))
    text.append('static const RrBoardZ80Step *rr_bz_rom_step(uint32_t offset) {\n' + ''.join(tests) + f'''    unsigned low=0,high={len(places)}u;
    while(low<high) {{const unsigned middle=(low+high)/2;if(rr_bz_seen_offset[middle]<offset)low=middle+1;else high=middle;}}
    return low<{len(places)}u && rr_bz_seen_offset[low]==offset?&rr_bz_entries[rr_bz_seen_index[low]-1]:NULL;
}}
/* RAM steps by address; a place is a position from 1, and several forms may share one address. */
static unsigned rr_bz_ram_first(uint16_t pc) {{
    unsigned low=0,high={len(ram)}u;
    while(low<high) {{const unsigned middle=(low+high)/2;if(rr_bz_ram_address[middle]<pc)low=middle+1;else high=middle;}}
    return low<{len(ram)}u && rr_bz_ram_address[low]==pc?low+1:0;
}}
static unsigned rr_bz_ram_next(unsigned place,uint16_t pc) {{return place<{len(ram)}u && rr_bz_ram_address[place]==pc?place+1:0;}}
static const RrBoardZ80Step *rr_bz_ram_step(unsigned place) {{return &rr_bz_entries[rr_bz_ram_index[place-1]-1];}}
''')
    folder = Path(project) / f'z80cpu{cpu.index}'
    folder.mkdir(parents=True, exist_ok=True)
    write_changed(folder / 'z80_steps.inc', ''.join(text))
    result = {'rom_bytes': len(rom), 'rom_sha256': hashlib.sha256(rom).hexdigest(), 'structural_bodies': len(ordered),
              'translated_positions': sum(key is not None for row in forms.values() for key in row), 'observed_positions': len(places),
              'guarded_ram_variants': len(ram)}
    if opcodes is not None:
        result['opcodes_sha256'] = hashlib.sha256(opcodes).hexdigest()
    return result


def core_source(source: str) -> str:
    """The pinned core with the shared corrections and the board's own places: the instruction fetch, the acceptance of /INT and the step."""
    source = adapt_source(source)

    def once(old: str, new: str, what: str) -> None:
        nonlocal source
        source = replace_counted(source, old, new, count=1, error=lambda missing: ValueError(f'Pinned Z80 core changed: cannot patch {what}.'))
    once(NEXT_BYTE, NEXT_OPCODE, 'the byte fetch')
    for old, new in PREFIX_SITES:
        once(old, new, 'a prefix fetch')
    once(ACCEPTANCE, BOARD_ACCEPTANCE, 'the interrupt acceptance')
    once(STEP, '', 'the step')
    # the translated bodies use every helper of the core, GET_BIT included: the steps come last, as on the CPS-1
    once('#undef GET_BIT', BOARD_STEP + '#undef GET_BIT', 'the end of the helpers')
    for entry in UNUSED_ENTRY:
        once(entry, '', 'an entry point')
    return source


def stage(project: Path, cpus, geolith: Path) -> None:
    """The runner, the staged core and its header, once for all the Z80s of the board."""
    check(cpus)
    project = Path(project)
    for name in NATIVE_FILES:
        write_changed(project / name, (ASSETS / 'native' / name).read_text(encoding='utf-8'))
    header = (Path(geolith) / 'src/z80/z80.h').read_text(encoding='utf-8')
    for line in UNUSED_DECLARATIONS:
        header = replace_counted(header, line, '', count=1, error=lambda missing: ValueError('Pinned Z80 header changed.'))
    write_changed(project / 'z80.h', header)
    write_changed(project / 'z80_core.inc', core_source((Path(geolith) / 'src/z80/z80.c').read_text(encoding='utf-8')))


def cmake(cpus) -> str:
    """One static library per Z80: `z80_cpu0`, `z80_cpu1`."""
    return ''.join(f'''add_library(z80_cpu{cpu.index} STATIC z80_board_cpu.c)
target_include_directories(z80_cpu{cpu.index} PRIVATE z80cpu{cpu.index} ${{CMAKE_CURRENT_SOURCE_DIR}})
target_compile_definitions(z80_cpu{cpu.index} PRIVATE RR_BZ_INDEX={cpu.index} RR_BZ_OPCODES={int(cpu.opcodes)})
''' for cpu in check(cpus))
