"""Build a private NESRecomp compiler with bank-independent native ROM coverage.

Hot discovered paths use upstream native blocks. Every remaining PRG position
runs the native body of its opcode, one per opcode the ROM holds, with the
operands read on the live bus. The pinned checkout is never edited.
"""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import shutil

from .conversion_common import replace_counted
from .core import ConversionError, replace_once, run
from .paths import ROOT, ASSETS
from .platforms import build_executable, cmake_target_args, build_jobs


def _replace_count(source: str, old: str, new: str, count: int) -> str:
    return replace_counted(source, old, new, count=count,
                           error=lambda old: ConversionError(f'Pinned NES codegen changed around {old!r}.'))


def _dense_codegen(source: str) -> str:
    # The dynamic-PC mode reuses the proven bus-cycle templates (the upstream
    # interpreter's, Emit.p NULL) with the opcode selected at conversion time and
    # the operands read on the live bus. It does not emit or call an opcode
    # decoder. Each body returns before remapping is possible.
    source = replace_once(source, 'static void emit_umbrella(',
        (ASSETS / 'native/nes_dense_codegen.inc').read_text(encoding='utf-8') + '\n' +
        (ASSETS / 'native/nes_live_codegen.inc').read_text(encoding='utf-8') + '\nstatic void emit_umbrella(')
    source = replace_once(source,
        '    for (uint32_t bank = 0; bank < p->banks; bank++)\n'
        '        for (uint32_t slot = 0; slot < SLOT_COUNT; slot++)\n'
        '            if (slot_used(p, bank, slot))',
        '    emit_dense_rom(p, f, prefix);\n    emit_live_native(p, f, prefix);\n\n'
        '    for (uint32_t bank = 0; bank < p->banks; bank++)\n'
        '        for (uint32_t slot = 0; slot < SLOT_COUNT; slot++)\n'
        '            if (slot_used(p, bank, slot))')
    source = replace_once(source,
        '        "    return v && ((v->bits[k >> 3] >> (k & 7)) & 1);\\n"',
        '        "    return (v && ((v->bits[k >> 3] >> (k & 7)) & 1)) || dense_has(addr);\\n"')
    source = replace_once(source,
        '        "        if (!v || !((v->bits[k >> 3] >> (k & 7)) & 1)) return;\\n"',
        '        "        if (!v || !((v->bits[k >> 3] >> (k & 7)) & 1)) {\\n"\n'
        '        "            if (!dense_has(pc)) return;\\n"\n'
        '        "            dense_step(pc); continue;\\n"\n'
        '        "        }\\n"')
    source = replace_once(source,
        '        "    if (!hw_prg_is_rom(addr) || !hw_prg_is_stable()) return false;\\n"',
        '        "    if (ram_has(addr)) return true;\\n"\n'
        '        "    if (addr < 0x8000) return dense_has(addr);\\n"\n'
        '        "    if (!hw_prg_is_rom(addr)) return false;\\n"\n'
        '        "    if (!hw_prg_is_stable()) return dense_has(addr);\\n"')
    source = replace_once(source,
        '        "        if (!hw_prg_is_rom(pc) || !hw_prg_is_stable()) return;\\n"',
        '        "        if (ram_has(pc)) { live_step(pc); continue; }\\n"\n'
        '        "        if (pc < 0x8000) { if (!dense_has(pc)) return; live_step(pc); continue; }\\n"\n'
        '        "        if (!hw_prg_is_rom(pc)) return;\\n"\n'
        '        "        if (!hw_prg_is_stable()) { if (!dense_has(pc)) return; live_step(pc); continue; }\\n"')
    return source


def patched_codegen(source: str) -> str:
    source = replace_once(source,
        '''/* Whether every byte of the instruction is a byte this block knows: inside
 * $8000-$FFFF (the program counter wraps from $FFFF to $0000) and inside the
 * one slot whose bank the block was generated for. An instruction that
 * reaches into the next slot reads a byte from a bank chosen at run time, so
 * neither its operand nor its length can be folded; the interpreter runs it. */
static bool fits_in_slot(const Pos *at, int len) {
    uint16_t addr = pos_addr(at);
    if ((uint32_t)addr + (uint32_t)len - 1 > 0xFFFF) return false;
    return at->k + (uint32_t)len <= SLOT_SIZE;
}
''',
        '''/* NROM wires every PRG slot permanently. Its operand bytes remain known
 * across a 4 KiB slot boundary; a bank-switched cartridge still falls back.
 * Instructions crossing $FFFF read CPU RAM and remain interpreted. */
static bool fits_in_slot(const Program *p, const Pos *at, int len) {
    uint16_t addr = pos_addr(at);
    if ((uint32_t)addr + (uint32_t)len - 1 > 0xFFFF) return false;
    if (at->k + (uint32_t)len <= SLOT_SIZE) return true;
    return p->mapper == 0 && p->fixed[at->slot + 1] >= 0;
}

/* The instruction's own byte, including an operand in NROM's next fixed
 * slot. Call only after fits_in_slot() has validated the full instruction. */
static uint8_t insn_byte(const Program *p, const Pos *at, uint32_t delta) {
    uint32_t offset = at->k + delta;
    uint32_t bank = offset < SLOT_SIZE ? at->bank : (uint32_t)p->fixed[at->slot + 1];
    return prg_byte(p, bank, offset);
}
''')
    source = replace_once(source, 'if (!fits_in_slot(&at, len)) continue;',
                          'if (!fits_in_slot(p, &at, len)) continue;')
    source = _replace_count(source, 'prg_byte(p, at.bank, at.k + 1)',
                            'insn_byte(p, &at, 1)', 3)
    source = _replace_count(source, 'prg_byte(p, at.bank, at.k + 2)',
                            'insn_byte(p, &at, 2)', 2)
    source = _replace_count(source, 'prg_byte(e->p, e->at.bank, e->at.k + 1)',
                            'insn_byte(e->p, &e->at, 1)', 2)
    source = replace_once(source, 'prg_byte(e->p, e->at.bank, e->at.k + 2)',
                          'insn_byte(e->p, &e->at, 2)')
    source = replace_once(source, 'prg_byte(e->p, e->at.bank, e->at.k + (uint32_t)k)',
                          'insn_byte(e->p, &e->at, (uint32_t)k)')
    source = replace_once(source,
                          'An instruction\'s own operand bytes. fits_in_slot() kept the whole\n * instruction inside one slot, so these are always the block\'s own bank.',
                          'An instruction\'s own operand bytes, possibly in the next NROM slot.')
    source = _dense_codegen(source)
    return source


def patched_cart_header(source: str) -> str:
    """`common/nes_cart.h` of the pinned engine, with the PAL NES 2.0 header and mapper 4 submappers 1 to 3 (MMC6, hard-wired mirroring, MC-ACC) accepted.

    The pinned `nes_cart_variant_supported` refuses every NES 2.0 header whose timing field is not 0 or 2, so a dump that
    declares PAL (1) failed with "unsupported cartridge metadata" in the compiler and again in the runtime, although the
    converter models PAL itself (RR_NES_PAL). Only Dendy (3) stays refused, as the engine's later revisions do. The compiler's
    staged copy and the machine's copy of the header take this one change."""
    source = replace_once(source, 'c->nes2 && c->timing != 0 && c->timing != 2', 'c->nes2 && c->timing == 3')
    # Mapper 4 submappers: 1 MMC6 (its 1 KiB of work RAM, nes_machine._mmc6), 2 MMC3C with the mirroring wired on the
    # board (header's, not $A000's), 3 MC-ACC (Acclaim's MMC3, whose interrupt counter differs: nes_machine._mcacc).
    # Submapper 4 (NEC's early IRQ) and 5 (T9552) stay refused: their behaviour is not modelled.
    return replace_once(source, '    default: return c->submapper == 0;',
                        '    case 4: return c->submapper <= 3;\n    default: return c->submapper == 0;')


def prepare_compiler(engine: Path, cmake: str | Path, generator: str, emit) -> Path:
    upstream = (engine / 'recompiler/src/cyc_codegen.c').read_text(encoding='utf-8')
    patched = patched_codegen(upstream)
    cart_header = patched_cart_header((engine / 'common/nes_cart.h').read_text(encoding='utf-8'))
    revision = run(['git', '-C', engine, 'rev-parse', 'HEAD']).strip()
    identity = sha256((patched + cart_header).encode('utf-8')).hexdigest()[:12]
    stage = ROOT / '.build' / 'nes-compiler' / f'{revision[:8]}-{identity}'
    source = stage / 'source'
    if not source.is_dir():
        shutil.copytree(engine / 'recompiler', source)
    common = stage / 'common'
    if not common.is_dir():
        shutil.copytree(engine / 'common', common)
    header = common / 'nes_cart.h'
    header_changed = header.read_text(encoding='utf-8') != cart_header
    if header_changed:
        header.write_text(cart_header, encoding='utf-8')
    codegen = source / 'src/cyc_codegen.c'
    source_changed = not codegen.is_file() or codegen.read_text(encoding='utf-8') != patched
    if source_changed:
        codegen.write_text(patched, encoding='utf-8')
    build = stage / 'build'
    compiler = build_executable(build, 'NESRecomp')
    if source_changed or header_changed or not compiler.is_file():
        emit('Building NES compiler with bank-independent native ROM coverage…')
        run([cmake, '-S', source, '-B', build, '-G', generator, *cmake_target_args()], timeout=600)
        run([cmake, '--build', build, '--config', 'Release', '--parallel', build_jobs()], timeout=1800)
    if not compiler.is_file():
        raise ConversionError('NESRecomp produced no compiler executable.')
    return compiler
