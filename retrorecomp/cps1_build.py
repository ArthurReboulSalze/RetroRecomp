"""Build the CPS-1 runtimes from pinned sources.

The board itself is Retro-Recomp code adapted from MAME (BSD-3-Clause);
Musashi and the Z80 core come from the Geolith copy the Neo Geo already pins;
the YM2151 is ymfm (BSD-3-Clause), pinned here. Pinned checkouts are only
read: every compiled file is copied into the project folder first, and each
adaptation checks the exact upstream text it replaces.

Targets: cps1_probe (reference), cps1_trace_probe (per-instruction trace),
and, in a game's native project, cps1_native_probe (translated 68000/Z80).
"""
from __future__ import annotations
import os
from pathlib import Path

from .conversion_common import replace_counted, write_if_changed
from .musashi_fixes import adapt_musashi_ops
from .paths import ROOT, ASSETS
from . import hostkit
from .platforms import build_executable, cmake_target_args, build_jobs, sdl_install, sdl_library

YMFM_REPOSITORY = 'https://github.com/aaronsgiles/ymfm.git'
YMFM_REVISION = '81aec25ccbb98f4873a255f7551ac4dadac59b4a'
NATIVE_FILES = ('cps1_machine.c', 'cps1_machine.h', 'cps1_oki.c', 'cps1_oki.h',
                'cps1_opm.cpp', 'cps1_opm.h', 'cps1_probe.c', 'cps1_eeprom.c', 'cps1_eeprom.h',
                'cps1_qsound.c', 'cps1_qsound.h', 'cps1_cps2_board.inc')
AOT_FILES = ('cps1_native.c', 'cps1_native.h', 'cps1_z80_native.h', 'm68000_state_helpers.h')
MUSASHI_FILES = ('m68k.h', 'm68kcpu.c', 'm68kcpu.h', 'm68kops.c', 'm68kops.h', 'm68kfpu.c', 'm68kmmu.h')
YMFM_FILES = ('ymfm.h', 'ymfm_fm.h', 'ymfm_fm.ipp', 'ymfm_opm.h', 'ymfm_opm.cpp')
MUSASHI_DISPATCH = ('\t\t\tREG_IR = m68ki_read_imm_16();\n\t\t\tm68ki_instruction_jump_table[REG_IR]();\n'
                    '\t\t\tUSE_CYCLES(CYC_INSTRUCTION[REG_IR]);')
Z80_DISPATCH = '    const uint8_t opcode = nextb(z);\n    cyc += exec_opcode(z, opcode);'
Z80_IM0_DISPATCH = '      cyc += exec_opcode(z, z->irq_data);'


def sources() -> tuple[Path, Path]:
    from .neogeo_build import pinned_dependency, GEOLITH_REV
    geolith = pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV)
    ymfm = pinned_dependency('ymfm', YMFM_REPOSITORY, YMFM_REVISION)
    return geolith, ymfm


def _write(target: Path, text: str) -> None:
    """Write a text file with the platform's line ends, unless it already holds exactly this text."""
    write_if_changed(target, text.replace('\n', os.linesep).encode('utf-8'))


def _replace_once(text: str, old: str, new: str, what: str) -> str:
    return replace_counted(text, old, new, count=1,
                           error=lambda missing: ValueError(f'Pinned {what} changed; CPS-1 adaptation refused.'))


def musashi_core(geolith: Path, *, native: bool) -> str:
    core = (geolith / 'src/m68k/m68kcpu.c').read_text(encoding='utf-8')
    # Interrupts pending at a slice start are taken between instructions.
    core = 'extern int cps1_m68k_entry;\n' + _replace_once(
        core, '\t/* See if interrupts came in */\n\tm68ki_check_interrupts();\n',
        '\t/* See if interrupts came in */\n\tcps1_m68k_entry = 1;\n\tm68ki_check_interrupts();\n\tcps1_m68k_entry = 0;\n',
        'Musashi interrupt entry')
    if native:
        core = _replace_once(core, MUSASHI_DISPATCH, '''            extern int rr_cps1_native_run(void);
            extern void rr_cps1_note_instruction(uint32_t,int);
            /* A native run retires one or more guarded instructions and
             * charges the same clocks as the table below. */
            if(!rr_cps1_native_run()) {
                rr_cps1_note_instruction(REG_PC,0);
                REG_IR=m68ki_read_imm_16();
                m68ki_instruction_jump_table[REG_IR]();
                USE_CYCLES(CYC_INSTRUCTION[REG_IR]);
            }''', 'Musashi dispatch')
    # Bus waits outside an instruction's own timing (VPA autovector sync), and
    # the clocks of an SR write that unmasks an interrupt inside its handler.
    # Quick states keep the register block only: the cycle tables and host
    # callbacks after it are this process's addresses, never the saved ones.
    # The block ends with the last integer field (`mmu_sr`), so the compiler's
    # padding before the first pointer is never part of a state.
    return (core + '\nvoid cps1_m68k_use_cycles(int cycles) { USE_CYCLES(cycles); }\n'
            'int cps1_m68k_instruction_cycles(void) { return CYC_INSTRUCTION[REG_IR]; }\n'
            '#include <stddef.h>\n#include <string.h>\n'
            'unsigned cps1_m68k_state_bytes(void) { return (unsigned)(offsetof(m68ki_cpu_core, mmu_sr) + sizeof m68ki_cpu.mmu_sr); }\n'
            'void cps1_m68k_state_get(void *dst) { memcpy(dst, &m68ki_cpu, cps1_m68k_state_bytes()); }\n'
            'void cps1_m68k_state_set(const void *src) { memcpy(&m68ki_cpu, src, cps1_m68k_state_bytes()); }\n')


def z80_core(geolith: Path, *, native: bool, kabuki: bool = False) -> str:
    """The Z80 core of the board. `kabuki` reads instruction bytes from the opcode view (retrorecomp/cps1_kabuki.py); the
    reference core, built once for every set, always does, and answers like the plain core without an opcode image."""
    from .neogeo_z80 import adapt_source
    from . import cps1_kabuki
    source = adapt_source((geolith / 'src/z80/z80.c').read_text(encoding='utf-8'))
    fetch, dispatch = 'nextb', Z80_DISPATCH
    if kabuki or not native:
        source = cps1_kabuki.patch_core(source)
        fetch, dispatch = 'nextop', cps1_kabuki.DISPATCH_OP
    if not native:
        return source
    source = _replace_once(source, dispatch, f'''    if(!rr_cps1_z80_try(z,&cyc)) {{
        rr_cps1_z80_note_fallback(z->pc);
        const uint8_t opcode={fetch}(z);cyc+=exec_opcode(z,opcode);
    }}''', 'Z80 dispatch')
    # IM 0 runs the opcode the interrupting device supplies instead of fetching it: always the reference core,
    # so it is counted as interpreted, like the Neo Geo does.
    source = _replace_once(source, Z80_IM0_DISPATCH,
        '      extern uint64_t rr_cps1_interpreted_z80;\n      ++rr_cps1_interpreted_z80;\n' + Z80_IM0_DISPATCH,
        'Z80 IM 0 dispatch')
    source = _replace_once(source, 'static unsigned exec_opcode(z80* const z, uint8_t opcode);',
        '#include "cps1_z80_native.h"\nstatic int rr_cps1_z80_try(z80*,unsigned*);\n'
        'static unsigned exec_opcode(z80* const z, uint8_t opcode);', 'Z80 declarations')
    helpers = '''#include "cps1_z80_steps.inc"
static int rr_cps1_z80_try(z80 *z,unsigned *cycles) {
    if(rr_cps1_force_reference || rr_cps1_force_z80_reference)return 0;
    uint32_t offset;const RrCps1Z80Step *op=NULL;
    if(rr_cps1_z80_code_location(z->pc,&offset))op=rr_cps1_z80_native_lookup(offset);
    else if(z->pc>=0xd000u && z->pc<0xd800u)op=rr_cps1_z80_ram_lookup(z->pc);
    if(!op)return 0;
    for(unsigned n=0;n<4;++n)if(op->mask&(1u<<n)) {
        uint8_t actual;if(!rr_cps1_z80_code_byte((uint16_t)(z->pc+n),&actual) || actual!=op->bytes[n])return 0;
    }
    ++rr_cps1_native_z80;*cycles=op->execute(z);return 1;
}
#undef GET_BIT'''
    if kabuki:
        helpers = _replace_once(helpers, cps1_kabuki.NATIVE_CHECK, cps1_kabuki.NATIVE_CHECK_OP, 'Z80 opcode check')
    return _replace_once(source, '#undef GET_BIT', helpers, 'Z80 helpers end')


def ymfm_source(name: str, text: str) -> str:
    """Quick states continue exactly like the saved run.

    - The YM2151 fills its noise LFO waveform as the noise LFSR runs; ymfm
      does not save that table, so a restored game using the noise LFO
      sounded different until it refilled. It is saved with the registers.
    - ymfm's save_restore ends by invalidating its caches, which forces a
      channel prepare and resets the 4096-sample prepare cadence, so the
      active-channel mask of a restored run could differ from the saved one.
      The engine keeps those three values instead, and each operator rebuilds
      its cache, a pure function of the registers restored before it."""
    if name == 'ymfm_opm.cpp':
        return _replace_once(text, '\tstate.save_restore(m_regdata);\n}',
            '\tstate.save_restore(m_regdata);\n\t// Retro-Recomp CPS-1: the noise LFO waveform is running state\n'
            '\tstate.save_restore(m_lfo_waveform[3]);\n}', 'ymfm OPM registers state')
    if name != 'ymfm_fm.ipp':
        return text
    text = _replace_once(text, '\t// invalidate any caches\n\tinvalidate_caches();\n}',
        '\t// Retro-Recomp CPS-1: keep the prepare cadence and channel masks\n'
        '\tstate.save_restore(m_active_channels);\n\tstate.save_restore(m_modified_channels);\n'
        '\tstate.save_restore(m_prepare_count);\n}', 'ymfm engine state')
    return _replace_once(text, '\tstate.save_restore(m_keyon_live);\n}',
        '\tstate.save_restore(m_keyon_live);\n\tif (!state.saving())\n'
        '\t\tm_regs.cache_operator_data(m_choffs, m_opoffs, m_cache);\n}', 'ymfm operator state')


def _engine(project: Path, *, native: bool, kabuki: bool = False) -> None:
    geolith, ymfm = sources()
    for name in NATIVE_FILES + (AOT_FILES if native else ()):
        _write(project / name, (ASSETS / 'native' / name).read_text(encoding='utf-8'))
    for name in MUSASHI_FILES:
        text = (geolith / 'src/m68k' / name).read_text(encoding='utf-8')
        _write(project / 'engine/m68k' / name, adapt_musashi_ops(text) if name == 'm68kops.c' else text)
    _write(project / 'engine/m68k/m68kconf.h', (ASSETS / 'native/cps1_m68kconf.h').read_text(encoding='utf-8'))
    _write(project / 'engine/m68k/m68kcpu.c', musashi_core(geolith, native=native))
    _write(project / 'engine/z80/z80.h', (geolith / 'src/z80/z80.h').read_text(encoding='utf-8'))
    _write(project / 'engine/z80/z80.c', z80_core(geolith, native=native, kabuki=kabuki))
    for name in YMFM_FILES:
        _write(project / 'engine/ymfm' / name, ymfm_source(name, (ymfm / 'src' / name).read_text(encoding='utf-8')))


CMAKE_HEAD = '''cmake_minimum_required(VERSION 3.20)
project(RetroCps1 LANGUAGES C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
if(MSVC)
  add_compile_options(/utf-8 /wd4996 /wd4244 /wd4267)
endif()
set(CPS1_BOARD cps1_machine.c cps1_oki.c cps1_opm.cpp cps1_eeprom.c cps1_qsound.c
  engine/m68k/m68kcpu.c engine/m68k/m68kops.c engine/z80/z80.c engine/ymfm/ymfm_opm.cpp)
function(cps1_library name)
  add_library(${name} STATIC ${CPS1_BOARD} ${ARGN})
  if(RR_CPS2)
    target_compile_definitions(${name} PUBLIC RR_CPS2=1)
  endif()
  target_include_directories(${name} PUBLIC . engine/m68k engine/z80 engine/ymfm)
  if(MSVC)
    target_compile_definitions(${name} PUBLIC __BYTE_ORDER__=1234 __ORDER_LITTLE_ENDIAN__=1234)
  endif()
endfunction()
'''


def prepare_reference(project: Path) -> Path:
    _engine(project, native=False)
    _write(project / 'CMakeLists.txt', CMAKE_HEAD + '''cps1_library(cps1_reference)
add_executable(cps1_probe cps1_probe.c)
target_link_libraries(cps1_probe PRIVATE cps1_reference)
# Diagnostic variant: per-instruction PC and cycle trace (--cpu-trace).
cps1_library(cps1_reference_trace)
target_compile_definitions(cps1_reference_trace PUBLIC CPS1_TRACE=1)
add_executable(cps1_trace_probe cps1_probe.c)
target_link_libraries(cps1_trace_probe PRIVATE cps1_reference_trace)
''')
    return project


def prepare_native(project: Path, board: Path, game: dict, observations: dict | None = None) -> dict:
    """Generate the game's translated code and its native CMake project."""
    from .cps1_codegen import generate
    # A board with a Kabuki sound CPU has an opcode view of its sound ROM beside the data view (cps1_board.write_board).
    _engine(project, native=True, kabuki=(board / 'audiocpu-op.bin').is_file())
    geolith, _ = sources()
    from .neogeo_z80 import adapt_source
    analysis = generate(project, board, game, adapt_source((geolith / 'src/z80/z80.c').read_text(encoding='utf-8')),
                        observations)
    from .cps1_board import board_kind
    _write(project / 'CMakeLists.txt', CMAKE_HEAD + ('set(RR_CPS2 ON)\n' if board_kind(board) == 'cps2' else '') + '''file(GLOB CPS1_STEPS "${CMAKE_CURRENT_SOURCE_DIR}/steps/cps1_step_*.c")
cps1_library(cps1_native cps1_native.c cps1_arithmetic.c ${CPS1_STEPS})
target_compile_definitions(cps1_native PUBLIC CPS1_NATIVE=1)
add_executable(cps1_native_probe cps1_probe.c)
target_link_libraries(cps1_native_probe PRIVATE cps1_native)
''')
    return analysis


def _build(project: Path, target: str, prefix: Path | None = None) -> Path:
    from .core import run, toolchain
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(),
         *([f'-DCMAKE_PREFIX_PATH={prefix.as_posix()}'] if prefix else [])],
        log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--target', target,
         '--parallel', build_jobs()], log=project / 'build.log', timeout=3600)
    return build_executable(project / 'build', target)


def build_reference(project: Path | None = None, target: str = 'cps1_probe') -> Path:
    project = project or ROOT / '.build' / 'cps1-reference'
    prepare_reference(project)
    return _build(project, target)


def build_native(board: Path, game: dict, observations: dict | None = None,
                 project: Path | None = None) -> tuple[Path, dict]:
    project = project or ROOT / '.build' / 'cps1-native' / game['set']
    analysis = prepare_native(project, board, game, observations)
    return _build(project, 'cps1_native_probe'), analysis


# ------------------------------------------------------------------ game build

HOST_FILES = ('cps1_host.c', 'cps1_host.h', 'cps1_main.c', 'cps1_persistence.c', 'cps1_persistence.h', 'save_read.h', 'save_set_aside.h', 'save_set_aside.c', 'console16_state.c',
              'console16_state.h', 'console16_video.h', 'platform_io.c', 'platform_io.h',
              'embedded_resources.h', 'retro_console16.h', 'retro_menu.c', 'retro_menu.h', 'font6x10.h',
              'font10x20.h', 'runtime_i18n.h', 'runtime_catalog.inc', 'retro_keyboard.h',
              'display_settings.h', 'autofire.h', 'game_options.h', 'audio_filter.h', 'audio_cushion.h',
              'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h', 'gun16.h')
NOTICE_FILES = ('LICENSE', 'licenses/cps1-machine.md', 'licenses/cps1-ymfm.md', 'licenses/musashi.md',
                'licenses/superzazu-z80.md', 'licenses/segagenesisrecomp.md', 'licenses/SDL2.md',
                'licenses/xbr.md', 'licenses/Noto.md', 'licenses/UPX.md', 'licenses/llvm-mingw.md')
PACK_REGIONS = ('board.txt', 'maincpu.bin', 'audiocpu.bin', 'gfx.bin', 'oki.bin', 'stars.bin', 'audiocpu-op.bin', 'qsound.bin',
                'audiorom_raw.bin', 'qsound_dsp.bin', 'maincpu-op.bin')
# Host pad bits (native/cps1_host.h): buttons 1-6, Start, Coin, Up, Down, Left, Right.
ACTIONS = {**{f'button{n}': n - 1 for n in range(1, 7)}, 'start': 6, 'coin': 7,
           'joystick_up': 8, 'joystick_down': 9, 'joystick_left': 10, 'joystick_right': 11}


def input_table(game: dict) -> list[tuple[int, int, int, int]]:
    """(port, mask, action, player) for players 1 to 4 (Start/Coin n belong to
    player n); other controls (service, test) stay released."""
    rows = []
    for index, port in enumerate(('IN0', 'IN1', 'IN2', 'IN3')):
        for mask, name, player in game['inputs'].get(port, {}).get('inputs', ()):
            if name[:-1] in ('start', 'coin') and name[-1:].isdigit():
                name, player = name[:-1], int(name[-1])
            if name in ACTIONS and player in (1, 2, 3, 4):
                rows.append((index, mask, ACTIONS[name], player))
    if not rows:
        raise ValueError('CPS-1 set ' + game['set'] + ' has no mapped player controls.')
    return rows


def player_count(game: dict) -> int:
    """Players the host offers controls for: at least two, as on every board."""
    return max(2, max(player for *_, player in input_table(game)))


DIP_PORTS = ('DSWA', 'DSWB', 'DSWC')
DIP_SETTINGS = 24    # RR_CPS1_DIP_SETTINGS in native/cps1_host.h


def test_menu_switch(game: dict) -> bool:
    """The boards whose game settings (difficulty, coinage, number of players) live in a test menu that a service switch opens: the
    CPS-2, and the QSound boards of the CPS-1.5, where that switch is bit 6 of IN0 (MAME's PORT_SERVICE_NO_TOGGLE)."""
    if game.get('machine') == 'cps2':
        return True
    return game.get('machine') == 'qsound' and any(mask == 0x40 and name == 'service'
                                                   for mask, name, _ in game['inputs'].get('IN0', {}).get('inputs', ()))


def dip_table(game: dict) -> tuple[int, str]:
    """(count, C initializer) of the RrCps1Dip rows: port, mask, default, name,
    settings, then the condition (port, equals, mask, value; port -1 = none)."""
    import json
    from .cps1_catalogue import dips
    rows = []
    for dip in dips(game):
        settings = dip['settings']
        if dip['port'] not in DIP_PORTS or not 1 < len(settings) <= DIP_SETTINGS:
            raise ValueError(f'Unsupported CPS-1 switch {dip["name"]} in {game["set"]}.')
        condition = dip.get('condition')
        if condition and condition[0] not in DIP_PORTS:
            raise ValueError(f'Unsupported CPS-1 switch condition in {game["set"]}.')
        rows.append('{%d,%d,%d,%s,%d,{%s},{%s},%s}' % (
            DIP_PORTS.index(dip['port']), dip['mask'], dip['default'], json.dumps(dip['name']), len(settings),
            ','.join(str(value) for value, _ in settings), ','.join(json.dumps(label) for _, label in settings),
            '%d,%d,%d,%d' % (DIP_PORTS.index(condition[0]), int(condition[2]), condition[1], condition[3])
            if condition else '-1,0,0,0'))
    if test_menu_switch(game):
        # The service switch is one setting of the page, kept as bit 7 of the third bank (native/cps1_machine.c, SERVICE_SWITCH_BIT).
        rows.append('{%d,128,128,%s,2,{128,0},{%s,%s},-1,0,0,0}' % (DIP_PORTS.index('DSWC'), json.dumps("Service switch (the game's test menu)"),
                                                                 json.dumps('Off'), json.dumps('On: open the test menu')))
    if game.get('init') == 'init_ecofghtr':
        # Whether the cabinet has the spinners (MAME's "Use Spinners", IN1 bit 4), kept as bit 6 of the third bank (SPINNER_SWITCH_BIT).
        rows.append('{%d,64,64,"Spinners",2,{64,0},{%s,%s},-1,0,0,0}' % (DIP_PORTS.index('DSWC'), json.dumps('Fitted (mouse or pad)'),
                                                                       json.dumps('None (joystick)')))
    return len(rows), ','.join(rows) or '{0}'


def pack(board: Path) -> bytes:
    """The board folder as resource 201: "CPZ1", size, zlib(CPS1PACK table + regions)."""
    import zlib
    entries = [(name, (board / name).read_bytes()) for name in PACK_REGIONS if (board / name).is_file()]
    raw = b'CPS1PACK' + len(entries).to_bytes(4, 'little')
    raw += b''.join(name.encode('ascii').ljust(16, b'\0') + len(data).to_bytes(4, 'little') for name, data in entries)
    raw += b''.join(data for _, data in entries)
    return b'CPZ1' + len(raw).to_bytes(4, 'little') + zlib.compress(raw, 9)


# No compatibility key is listed in the tree of 1.6.4 (docs/GAME_STATES.md, "States written by release 1.6.3"): the quick
# state changed (magic CPS1S002, every structure written field by field), so a state of 1.6.3 is refused cleanly.


def state_config(game_set, title: str) -> str:
    """Quick states load only into the same romset and the same board/runtime sources."""
    import hashlib, importlib, json, os
    from .core import executable_name, module_fingerprint
    abi = hashlib.sha256(b'CPS1-frame-state-v1:' + YMFM_REVISION.encode())
    for name in ('cps1_machine.c', 'cps1_machine.h', 'cps1_oki.c', 'cps1_oki.h', 'cps1_opm.cpp',
                 'cps1_host.c', 'cps1_native.c', 'cps1_eeprom.c', 'cps1_eeprom.h', 'cps1_qsound.c', 'cps1_qsound.h', 'cps1_cps2_board.inc'):
        abi.update((ASSETS / 'native' / name).read_bytes())
    for name in ('retrorecomp.cps1_build', 'retrorecomp.cps1_codegen'):
        importlib.import_module(name); abi.update(name.encode()); abi.update(module_fingerprint(name).encode())
    if os.name != 'nt':
        from .platforms import target_id
        abi.update(target_id().encode())
    stem = Path(executable_name(title)).stem if os.name == 'nt' else executable_name(title)
    return ('#pragma once\n#define RR16_STATE_SYSTEM 4\n#define RR16_STATE_PAL 0\n'
            f'#define RR16_STATE_ROM {json.dumps(game_set.sha256)}\n#define RR16_STATE_ABI {json.dumps(abi.hexdigest())}\n'
            # The previous release's state key is added after this line as `#define RR16_STATE_COMPAT_ABI "<key>"` by
            # the release that follows it when the serialized bytes did not change (docs/GAME_STATES.md, Windows only:
            # the key of a Linux build also hashes its target); the keys of older releases are never kept. None in the
            # tree of 1.6.4: the quick state changed.
            f'#define RR16_STATE_NAME {json.dumps(stem)}\n')


def prepare_game(project: Path, game_set, game: dict, *, title: str, observations: dict | None = None,
                 presentation: dict | None = None, hints=None, dsp_rom: bytes | None = None) -> dict:
    """A playable game project: native board, shared 16-bit host and embedded regions.

    `hints(board)`, when given, answers more observation rows ({'m68k_ram', 'm68k_gfx', 'z80_ram'}) rebuilt from the
    assembled images of the board folder (shared and library paths): build input beside `observations`, which
    stay the player's private ones."""
    import hashlib, json
    from . import __version__
    from .cps1_board import write_board
    board = project / 'board'
    write_board(board, game_set, game, dsp_rom)
    if hints is not None:
        extra = hints(board)
        observations = {name: [*(observations or {}).get(name, ()), *extra.get(name, ())] for name in ('m68k_ram', 'm68k_gfx', 'z80_ram')}
    analysis = prepare_native(project, board, game, observations)
    for name in HOST_FILES:
        _write(project / name, (ASSETS / 'native' / name).read_text(encoding='utf-8'))
    hostkit.stage(project, 'cps1')
    geolith, ymfm = sources()
    notices = [(ASSETS / name).read_text(encoding='utf-8') for name in NOTICE_FILES if (ASSETS / name).is_file()]
    recomp = ROOT / '.deps/segagenesisrecomp/external/m68k-recomp-core/LICENSE'
    for file in (ymfm / 'LICENSE', geolith / 'src/m68k/readme.txt', recomp):
        if file.is_file():
            notices.append(file.read_text(encoding='utf-8'))
    for file in (geolith / 'src/z80/z80.c', geolith / 'deps/miniz/miniz.c'):
        notices.append(file.read_text(encoding='utf-8').split('*/', 1)[0] + '*/')
    _write(project / 'notices.txt', '\n\n'.join(notices))
    packed = project / 'board.pack'
    payload = pack(board)
    pack_changed = not packed.is_file() or packed.read_bytes() != payload
    if pack_changed:
        packed.write_bytes(payload)
    from .core import executable_name
    from .metadata import write_game_metadata
    icon, artwork = False, {'embedded': False, 'source': 'disabled'}
    system = getattr(game_set, 'system_id', 'cps1')
    if presentation is not None:
        from .artwork import prepare_icon
        from .paths import boxart_cache_directory
        artwork = prepare_icon(project, presentation['rom_path'], title,
            presentation.get('boxart_dir') or ROOT / 'BoxArt', explicit=presentation.get('cover'),
            online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
            cache_directory=boxart_cache_directory(system), system_id=system, emit=presentation.get('emit', print))
        icon = artwork['embedded']
    (project / 'artwork.json').write_text(json.dumps(artwork, indent=2), encoding='utf-8')
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=icon,
                                   standard='arcade', system_id=system)
    (project / 'export-identity.bin').write_bytes(b'[Retro-Recomp]\0' + game_set.sha256.encode('ascii') + b'\0')
    _write(project / 'content.rc', '#pragma code_page(65001)\n'
                  f'201 RCDATA "{packed.as_posix()}"\n203 RCDATA "notices.txt"\n'
                  '205 RCDATA "export-identity.bin"\n#include "game_resources.rc"\n')
    if pack_changed and (project / 'content.rc').is_file():
        (project / 'content.rc').touch()     # the resource compiler does not track the pack it includes: a new pack must rebuild it
    from .resources import embed_resources
    embed_resources(project, {201: packed, 203: project / 'notices.txt', 205: project / 'export-identity.bin'})
    table = ','.join('{%d,%d,%d,%d}' % row for row in input_table(game))
    dip_count, dip_rows = dip_table(game)
    _write(project / 'cps1_game.h', '#pragma once\n#define RR_CPS1_TITLE ' + json.dumps(title) +
                  '\n#define RR_CPS1_SET ' + json.dumps(game['set']) +
                  '\n#define RR_CPS1_VERSION ' + json.dumps(__version__) +
                  f'\n#define RR_CPS1_ROTATION {int(game["rotation"])}\n#define RR_CPS1_PLAYERS {player_count(game)}'
                  f'\n#define RR_CPS1_INPUT_TABLE {table}\n#define RR_CPS1_DIP_COUNT {dip_count}'
                  f'\n#define RR_CPS1_DIP_TABLE {dip_rows}\n')
    _write(project / 'retro_gun_game.h', '#pragma once\n#define RR16_GUN 0\n')
    _write(project / 'retro16_state_config.h', state_config(game_set, title))
    cmake = (project / 'CMakeLists.txt').read_text(encoding='utf-8')
    cmake = cmake[:cmake.index('add_executable(cps1_native_probe')] + f'''if(WIN32)
  enable_language(RC)
else()
  enable_language(ASM)
endif()
target_compile_definitions(cps1_native PUBLIC CPS1_FEEDBACK=1)
set(GEO "{geolith.as_posix()}")
find_package(SDL2 CONFIG REQUIRED)
add_executable(game cps1_main.c cps1_host.c cps1_persistence.c save_set_aside.c {' '.join(hostkit.sources('cps1'))} console16_state.c retro_menu.c
  "${{GEO}}/deps/miniz/miniz.c")
target_include_directories(game PRIVATE "${{GEO}}/deps/miniz")
if(WIN32)
  target_sources(game PRIVATE content.rc)
  target_link_libraries(game PRIVATE shell32 user32 gdi32)
else()
  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)
  target_link_libraries(game PRIVATE m)
endif()
target_link_libraries(game PRIVATE cps1_native SDL2::SDL2-static)
target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED RR16_CPS1=1 [[RR_RECOMP_VERSION="{__version__}"]])
if(MSVC)
  target_link_options(game PRIVATE /SUBSYSTEM:WINDOWS /ENTRY:mainCRTStartup)
endif()
if(WIN32 AND NOT MSVC)
  # Same subsystem and entry point as the Visual Studio build: no console window.
  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)
endif()
'''
    _write(project / 'CMakeLists.txt', cmake)
    from .feedback import stage
    stage(project, system, game_set.sha256)
    return {'analysis': analysis, 'artwork': artwork, 'windows_metadata': metadata,
            'packed_sha256': hashlib.sha256(payload).hexdigest()}


def build_game(project: Path) -> Path:
    sdl = sdl_install()
    if not (sdl / sdl_library()).exists():
        from .core import dependencies
        _, sdl, _, _ = dependencies()
    return _build(project, 'game', sdl)
