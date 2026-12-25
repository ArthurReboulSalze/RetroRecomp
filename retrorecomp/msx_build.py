"""The MSX on the banked Z80 chain: the generated bodies of a cartridge and its BIOS, the learning passes, the game project
(headless check, reference, game) and the comparison of the native run with the reference.

* The generator is the shared banked Z80 generator built for the MSX's own machine description (systems/msx.py,
  `MSX_MACHINE`: a region map, the cartridge as source 0 and the BIOS as source 1, one wait state per M1 cycle), in its own
  folders (`core.dependencies(emit, MSX_MACHINE)`).
* The generator reads the cartridge as `rom.sms` beside `game.toml` and the BIOS from `banked.sources`; it keys positions modulo
  the image size, so it gets the cartridge padded to whole banks with FFh, exactly as the machine sees it.
* Code the interpreter ran from RAM is learned (`--learn`) and translated with byte guards on the next generation
  (`native.patterns`), at most three passes.
* The project builds three programs from the same bodies and machine: `msx_check` (the headless native run), `msx_reference`
  (the reference interpreter alone on the same machine) and `game` (the player, with the host kit and SDL2).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Callable

from . import resource_rebuild
from . import z80_chain_build

# The fields a native run must give exactly as the reference does: the CPU (main and shadow registers, I, R, IM, IFF, WZ),
# time and interrupts, RAM, VRAM, the picture of the last frame and a running hash of every frame, the sound, the PSG, the
# slots and the cartridge banks, the watched bytes; on the MSX2 the V9938 (registers, command registers, status, pointer,
# palette, collision, blink, lines) and the memory mapper (null on both sides for an MSX1).
COMPARED = ('frames', 'cycles', 'interrupts', 'pc', 'sp', 'af', 'bc', 'de', 'hl', 'ix', 'iy', 'af2', 'bc2', 'de2', 'hl2',
            'i', 'r', 'im', 'iff1', 'iff2', 'wz', 'halted', 'primary', 'secondary', 'vdp_regs', 'vdp_status', 'vram_fnv',
            'ram_fnv', 'frame_fnv', 'frame_trace', 'audio_samples', 'audio_fnv', 'psg', 'psg_latch', 'port_c', 'blocks',
            'watch', 'mapper', 'v9938')
GAME_TOML = '''# MSX: the cartridge is source 0 of the region map; the BIOS is named in banked.sources.
[game]
output_prefix = "game"
platform = "sms"
rom = "rom.sms"
crc32 = 0x00000000
[mapper]
kind = "sega"
[functions]
extra = []
blacklist = []
'''
# The machine and the glue, from native/msx_machine; the host kit's companions, from native/.
# The machine's C sources (both VDPs, the sound, the cartridges, the MSX2 board), compiled into every program; the files
# they include; the mains and the glue.
MACHINE_SOURCES = ('msx_machine.c', 'msx_psg.c', 'msx_cart.c', 'msx_v9938.c', 'msx_v9938_draw.c',
                   'msx_v9938_cmd.c', 'msx_msx2.c', 'msx_state.c', 'msx_fdc.c')
MACHINE_FILES = (*MACHINE_SOURCES, 'msx_machine.h', 'msx_glue.inc', 'msx_route.inc', 'msx_headless.inc', 'msx_state_file.inc', 'msx_snapshot.inc',
                 'msx_native_main.c',
                 'msx_reference_main.c', 'msx_player.c', 'msx_sram.c', 'msx_sram.h', 'msx_fdc.h')
# The TMS9918A, shared with the other machines that have the chip (native/tms9918): compiled into every program, staged beside the machine.
# Each is one folder of native/: (folder, the sources compiled into every program, the other files staged with them). Another shared module
# (the AY-3-8910) is one more line here: the staging, the project and the reference checks read this list.
SHARED_MODULES = (('tms9918', ('tms9918.c',), ('tms9918.h', 'tms_tiles.inc')),
                  ('ay38910', ('ay38910.c',), ('ay38910.h',)))
SHARED_SOURCES = tuple(name for _, sources, _ in SHARED_MODULES for name in sources)      # in the work folder, flat
# The glue every machine on the banked Z80 chain shares (native/z80_chain_glue.inc), included by msx_glue.inc.
CHAIN_FILES = ('z80_chain_glue.inc', 'z80_learned_set.h',)
KIT_FILES = ('media_request.h', 'retro_menu.c', 'retro_menu.h', 'font6x10.h', 'font10x20.h', 'runtime_i18n.h', 'runtime_catalog.inc',
             'retro_keyboard.h', 'display_settings.h', 'autofire.h', 'game_options.h', 'audio_filter.h', 'audio_cushion.h',
             'stereo_fir.h', 'audio_output.inc', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h',
             'platform_io.c', 'platform_io.h', 'embedded_resources.h', 'console16_video.h', 'runtime_feedback.h',
             'runtime_feedback.c', 'runtime_feedback_sdl.h', 'state_io.h', 'state_envelope.h', 'gamestate.h',
             'cart_save.c', 'cart_save.h', 'disk_copies.inc', 'save_read.h', 'save_set_aside.h', 'save_set_aside.c')
BUILD_TIMEOUT = 2 * 3600


def _run_registered(*args, **kwargs):
    """core.conversion_run (the tests stand in for it here)."""
    from .core import conversion_run
    return conversion_run(*args, **kwargs)



class MsxBuildError(RuntimeError):
    """The generator, the build or a run failed."""


def _flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0


def padded(image: bytes, mapper: str | None) -> bytes:
    """The cartridge as the machine sees it: whole banks (16 KiB for ASCII 16 and R-Type, whose banks span two regions, else 8 KiB),
    padded with FFh by the region map itself; the same image feeds the generator, the checked runs and the game."""
    from .systems.msx import MSX_MACHINE
    return MSX_MACHINE.regions.image(image, 2 if mapper in ('ascii16', 'rtype') else 1)


def generator(emit: Callable[[str], None] = print) -> tuple[Path, Path]:
    """The MSX machine's own Z80 -> C generator (built once, in its own folders) and the engine checkout."""
    from .systems.msx import MSX_MACHINE
    return z80_chain_build.generator(MSX_MACHINE, emit)


def instrument_reference(path: Path) -> None:
    """The MSX's addition to its copy of the reference interpreter: its own interrupt acceptance exported (behaviour
    unchanged; the reference runner reads /INT after each instruction, as the native loop does). Refuses a copy whose M1
    count is not taken back after the DD/FD fallback (z80_chain_build.DDFD_R_BACK)."""
    from .systems.msx import MSX_MACHINE
    z80_chain_build.instrument_reference(path, 'msx_reference_accept', MSX_MACHINE, MsxBuildError)


_write = z80_chain_build.write_if_changed


def generate(work: Path, cartridge: bytes, bios: bytes, emit: Callable[[str], None] = print, *, keep_rom: bool = True) -> None:
    """The bodies of `cartridge` (padded as the machine sees it) and `bios` in `work/generated`, with the learned patterns."""
    from .systems.msx import MSX_MACHINE
    z80_chain_build.generate_bodies(work, MSX_MACHINE, cartridge, (('bios.rom', bios),), GAME_TOML, emit,
                                    loop_name='msx_banked_loop.inc', accept='msx_reference_accept', keep_rom=keep_rom,
                                    error=MsxBuildError)


def stage_sources(work: Path) -> None:
    """The machine, the glue, the mains and the host kit's companions, copied beside the generated bodies."""
    from . import hostkit
    from .paths import ASSETS
    z80_chain_build.stage_files(work, ((ASSETS / 'native' / 'msx_machine', MACHINE_FILES),
                                       *((ASSETS / 'native' / folder, (*sources, *files)) for folder, sources, files in SHARED_MODULES),
                                       (ASSETS / 'native', (*CHAIN_FILES, *KIT_FILES))))
    if (work / MUSIC_MARK).is_file():
        z80_chain_build.stage_files(work, ((ASSETS / 'native' / 'msx_machine', MUSIC_FILES),))
    hostkit.stage(work, 'msx')
    # What the computers' adapters share (the guest keyboard, the captured mouse), included by the MSX adapter (the kit stages its shared
    # pieces, rrhk_sprite_option.inc, by itself).
    _write(work / 'hostkit' / 'adapters' / 'rrhk_computer.inc', (ASSETS / 'native' / 'hostkit' / 'adapters' / 'rrhk_computer.inc').read_bytes())
    _write(work / 'hostkit' / 'adapters' / 'rrhk_save_held.inc', (ASSETS / 'native' / 'hostkit' / 'adapters' / 'rrhk_save_held.inc').read_bytes())


# MSX-MUSIC (the MSX2+'s YM2413): its module, the generated quick-state copy of the chip and emu2413 (vendored unmodified,
# MIT), staged and compiled only into an MSX2+ work folder, marked by set_music, so the MSX and MSX2 programs hold none of it.
MUSIC_FILES = ('msx_music.c', 'msx_music.h', 'msx_opll_state.inc', 'emu2413/emu2413.c', 'emu2413/emu2413.h')
MUSIC_MARK = 'msx_music.on'


def set_music(work: Path, on: bool) -> None:
    """Mark the work folder as an MSX2+ one (its programs get MSX-MUSIC) or not."""
    mark = work / MUSIC_MARK
    if on:
        _write(mark, b'MSX-MUSIC\n')
    else:
        mark.unlink(missing_ok=True)


def project_cmake(version: str, game: bool, bodies: bool = True, music: bool = False) -> str:
    """The project: the reference runner always; with `bodies` the generated bodies and the headless native check; with
    `game` the player too (it needs the bodies)."""
    from . import hostkit
    machine = ' '.join((*MACHINE_SOURCES, *SHARED_SOURCES, 'msx_music.c') if music else (*MACHINE_SOURCES, *SHARED_SOURCES))
    music_flag = ' RR_MSX_MUSIC=1' if music else ''
    lines = [
        'cmake_minimum_required(VERSION 3.20)',
        'project(RetroMsx LANGUAGES C)',
        'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'if(MSVC)', '  add_compile_options(/utf-8 /wd4996 /wd4244 /wd4267)', 'endif()',
        f'add_executable(msx_reference msx_reference_main.c {machine} runtime_reference.c)',
    ]
    if bodies or game:
        lines += [
            'file(GLOB bodies "generated/game_banked_ops_*.c")',
            'add_library(msx_bodies OBJECT generated/game_banked_index.c ${bodies})',
            'target_include_directories(msx_bodies PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" "${CMAKE_CURRENT_SOURCE_DIR}/generated")',
            'target_compile_definitions(msx_bodies PRIVATE SMSRECOMP_BANKED_AOT)',
            f'add_executable(msx_check msx_native_main.c {machine} runtime_reference.c $<TARGET_OBJECTS:msx_bodies>)',
        ]
    lines += [
        f'foreach(target msx_reference{" msx_check" if bodies or game else ""})',
        '  target_include_directories(${target} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" "${CMAKE_CURRENT_SOURCE_DIR}/generated")',
        f'  target_compile_definitions(${{target}} PRIVATE SMSRECOMP_BANKED_AOT _CRT_SECURE_NO_WARNINGS{music_flag})',
        '  if(NOT WIN32)', '    target_link_libraries(${target} PRIVATE m)', '  endif()',
        'endforeach()',
    ]
    if game:
        kit = ' '.join(hostkit.sources('msx'))
        lines += [
            'if(WIN32)', '  enable_language(RC)', 'else()', '  enable_language(ASM)', 'endif()',
            'find_package(SDL2 CONFIG REQUIRED)',
            f'add_executable(game msx_player.c msx_sram.c cart_save.c {machine} runtime_reference.c retro_menu.c platform_io.c save_set_aside.c '
            f'runtime_feedback.c {kit}',
            '  $<TARGET_OBJECTS:msx_bodies>)',
            'target_include_directories(game PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" "${CMAKE_CURRENT_SOURCE_DIR}/generated")',
            'if(WIN32)', '  target_sources(game PRIVATE content.rc)',
            '  target_link_libraries(game PRIVATE shell32 user32 gdi32)',
            'else()', '  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)',
            '  target_link_libraries(game PRIVATE m)', 'endif()',
            *resource_rebuild.CMAKE_LINES,
            'target_link_libraries(game PRIVATE SDL2::SDL2-static)',
            f'target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED SMSRECOMP_BANKED_AOT _CRT_SECURE_NO_WARNINGS{music_flag} '
            f'[[RR_RECOMP_VERSION="{version}"]])',
            'if(MSVC)', '  target_link_options(game PRIVATE /SUBSYSTEM:WINDOWS /ENTRY:mainCRTStartup)', 'endif()',
            'if(WIN32 AND NOT MSVC)',
            '  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)', 'endif()',
        ]
    return '\n'.join(lines) + '\n'


def build(work: Path, targets: tuple[str, ...], emit: Callable[[str], None] = print) -> dict[str, Path]:
    """Configure and build `targets` of the project in `work` (the SDL2 of the converter for the game)."""
    from . import __version__, core
    from .platforms import build_executable, sdl_install
    game = 'game' in targets
    bodies = game or 'msx_check' in targets or (work / 'generated' / 'game_banked_index.c').is_file()
    _write(work / 'CMakeLists.txt', project_cmake(__version__, game, bodies, (work / MUSIC_MARK).is_file()).encode('utf-8'))
    cmake, generator_kind = core.toolchain()
    log = work / 'build.log'
    extra = [f'-DCMAKE_PREFIX_PATH={Path(sdl_install()).as_posix()}'] if game else []
    core.run([cmake, '-S', work, '-B', work / 'build', '-G', generator_kind, *core.cmake_target_args(),
              '-DCMAKE_BUILD_TYPE=Release', *extra], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    for target in targets:
        core.run([cmake, '--build', work / 'build', '--config', 'Release', '--target', target, '--parallel',
                  core.build_jobs()], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    return {target: build_executable(work / 'build', target) for target in targets}


def run(exe: Path, args: list[str], image: bytes | None = None, timeout: int = 1800) -> dict:
    """One headless run; its JSON report. The cartridge, when given, reaches the program on its standard input."""
    result = _run_registered([str(exe), *args, *(['--cart', '-'] if image is not None else [])], input=image,
                            capture_output=True, timeout=timeout, creationflags=_flags())
    if result.returncode:
        raise MsxBuildError(f'{exe.name} failed: {result.stderr.decode(errors="replace").strip()[-500:]}')
    return json.loads(result.stdout)


def run_game(game: Path, options: list[str], report: Path, timeout: int = 1800) -> dict:
    """The game's headless replay (`--headless`, from its own resources): its report, read from `report` (the game is linked
    for the Windows subsystem, so its standard output is not relied on)."""
    report.unlink(missing_ok=True)
    result = _run_registered([str(game), '--headless', *options, '--report', str(report)], capture_output=True,
                            timeout=timeout, creationflags=_flags())
    if result.returncode or not report.is_file():
        raise MsxBuildError(f'{game.name} --headless failed (exit {result.returncode}): '
                            f'{result.stderr.decode(errors="replace").strip()[-300:]}')
    return json.loads(report.read_text(encoding='utf-8'))


def game_exit_code(game: Path, options: list[str], timeout: int = 120) -> int:
    """The exit code of a headless run of the game (a refused quick state ends it with 4)."""
    return _run_registered([str(game), '--headless', *options], capture_output=True, timeout=timeout,
                          creationflags=_flags()).returncode


def frame_rows(path: Path) -> list:
    """The rows of a --rows file as delivery_evidence.FrameRow (frame, picture, sound, audible, ram, pc)."""
    from .delivery_evidence import FrameRow
    rows = []
    for line in path.read_text(encoding='utf-8').splitlines()[1:]:
        frame, cpu, ram, picture, sound, samples, audible, pc = line.split(',')
        rows.append(FrameRow(int(frame), picture, sound=sound, audible=audible == '1', ram=ram, pc=pc))
    return rows


def differences(native: dict, reference: dict) -> dict:
    """The compared fields that differ (a field missing on either side differs)."""
    return {key: (native.get(key), reference.get(key)) for key in COMPARED
            if key not in native or key not in reference or native[key] != reference[key]}


def build_reference(work: Path, emit: Callable[[str], None] = print) -> Path:
    """The reference runner alone, before any body is generated (the mapper probe runs it)."""
    from .cpu import prepare_reference
    from .systems.msx import MSX_MACHINE
    _, engine = generator(emit)
    work.mkdir(parents=True, exist_ok=True)
    prepare_reference(work, engine, m1_counter=MSX_MACHINE.counts_m1)
    instrument_reference(work / 'runtime_reference.c')
    stage_sources(work)
    return build(work, ('msx_reference',), emit)['msx_reference']


# The mapper probe. For a mapper cartridge, a short run of the reference under each mapper shows which one the program
# really drives (the static guess reads LD (nn),A stores only; Aleste reaches its registers through computed addresses).
# The runner counts the program's cartridge writes per 2 KB window (--count-cart-writes); a run is credible when it does not
# fall into empty memory (a wrong mapper sends the program to an empty slot: reads of unmapped memory explode).
PROBE_FRAMES = 300
PROBE_WINDOWS = {                              # the 2 KB windows (address >> 11) holding each mapper's registers
    'ascii16': (12, 14),                       # 6000h-67FFh, 7000h-77FFh
    'ascii8': (12, 13, 14, 15),                # 6000h-7FFFh
    # 5000h, 7000h, 9000h, B000h, and the SCC's own sound registers at 9800h-9FFFh: a game playing SCC music writes there far
    # more than to its bank registers, and those writes counted as stray ones made the probe take The Goonies R Good Enough
    # (Konami SCC: 37 bank and 145 sound writes) for ASCII 8 (6 of 24), 14 November 2026.
    'konami-scc': (10, 14, 18, 19, 22),
    'konami': (12, 16, 20),                    # 6000h, 8000h, A000h
}
# R-Type's board is probed only for an image laid out as its own (msx_rom.rtype_header, the static guess): no other cartridge's
# choice can move. Its register is any address of 7000h-7FFFh.
RTYPE_WINDOWS = (14, 15)
PROBE_IGNORED = (23, 31)                       # B800h-BFFFh (C-BIOS's slot probes at BFxxh), F800h-FFFFh (FFFFh)
PROBE_LOST = 5000                              # unmapped reads in the probe beyond which a run is taken as lost


# A run that does not work, told from one that waits for the player (28 November 2026, on 139 mapper cartridges of a player's two
# folders). The probe's 300 frames are the BIOS's start-up and little more: Penguin-kun Wars 2 under the Konami mapper read empty memory
# 404 times in them (below PROBE_LOST) and 50,644 times in 1,800 frames, where every working run stayed under 320. And a cartridge that
# never gets going stays silent on a picture the BIOS's start-up already showed (a black screen, C-BIOS's « No cartridge found »),
# where a menu that waits for a key has drawn a picture of its own.
BOOT_FRAMES = 360          # the BIOS's start-up: C-BIOS hands over before frame 230
CONFIRM_FRAMES = 1800      # the confirmation run
LOST_UNMAPPED = 20000      # unmapped reads of a conversion's route beyond which the program ran into empty memory


def started(rows: list) -> bool:
    """The program got going on a route, from its frame rows: it made sound, or it ends on a picture that the first BOOT_FRAMES
    frames never showed."""
    if not rows:
        return False
    if any(row.audible for row in rows):
        return True
    return rows[-1].picture not in {row.picture for row in rows if row.frame <= BOOT_FRAMES}


def confirm_choice(runs: dict, chosen: str) -> str:
    """The mapper kept after the confirmation runs: `chosen` when it works, or when no other does; else the working one with the most
    audible frames, then the most pictures of its own (a pure function of the runs). A run is {'unmapped', 'started', 'audible',
    'pictures'}."""
    def works(m):
        return runs[m]['started'] and runs[m]['unmapped'] <= PROBE_LOST
    if chosen not in runs or works(chosen):
        return chosen
    others = [m for m in runs if m != chosen and works(m)]
    if not others:
        return chosen
    return max(others, key=lambda m: (runs[m]['audible'], runs[m]['pictures'], -list(runs).index(m)))


def confirm_mapper(reference: Path, folder: Path, data: bytes, bios_args: list[str], chosen: str, probe: dict,
                   static: str | None) -> tuple[str, dict]:
    """(mapper, runs): the probe's choice played longer, with the keys and joystick of a play route. Only when it does not work
    (confirm_choice) are the other mappers that wrote to a register of theirs played the same way. `folder` takes the script and
    the frame rows."""
    from .msx_routes import events, route_seed, script
    folder.mkdir(parents=True, exist_ok=True)
    inputs, rows = folder / 'confirm.inputs', folder / 'confirm.csv'
    inputs.write_text(script(events(CONFIRM_FRAMES, route_seed(hashlib.sha256(data).hexdigest(), 'play'), 3)), encoding='ascii',
                      newline='\n')

    def play(mapper: str) -> dict:
        try:
            report = run(reference, [*bios_args, '--mapper', mapper, '--frames', str(CONFIRM_FRAMES), '--script', str(inputs),
                                     '--rows', str(rows)], padded(data, mapper), timeout=600)
        except (MsxBuildError, subprocess.TimeoutExpired, ValueError, OSError) as error:
            return {'failed': str(error)[:200], 'unmapped': PROBE_LOST + 1, 'started': False, 'audible': 0, 'pictures': 0}
        listed = list(frame_rows(rows))
        return {'unmapped': report['unmapped_reads'], 'started': started(listed), 'audible': sum(1 for row in listed if row.audible),
                'pictures': len({row.picture for row in listed})}
    runs = {chosen: play(chosen)}
    if not (runs[chosen]['started'] and runs[chosen]['unmapped'] <= PROBE_LOST):
        for mapper, record in probe.items():
            if mapper not in runs and 'failed' not in record and (record.get('register_writes') or mapper == static):
                runs[mapper] = play(mapper)
    return confirm_choice(runs, chosen), runs


def choose_mapper(details: dict, static: str | None) -> str | None:
    """The probe's choice: among credible runs, the highest share of writes on the mapper's own registers; on an equal share
    the static guess, then the narrowest register set (ASCII 16's windows lie inside ASCII 8's). A pure function of the
    counts, so the choice never depends on timing."""
    def share(m):
        d = details[m]
        return d['register_writes'] / (d['register_writes'] + d['other_writes'])
    # One register write is no evidence when another run made two or more: a program that stops after its first bank switch under the
    # wrong mapper would otherwise win with every write on a register (Super Daisenryaku under ASCII 8, 14 November 2026).
    least = 2 if any('failed' not in d and d['register_writes'] >= 2 for d in details.values()) else 1
    credible = [m for m, d in details.items()
                if 'failed' not in d and d['unmapped_reads'] <= PROBE_LOST and d['register_writes'] >= least]
    if not credible:
        return None
    best = max(share(m) for m in credible)
    tied = [m for m in credible if share(m) == best]
    if static in tied:
        return static
    windows = {**PROBE_WINDOWS, 'rtype': RTYPE_WINDOWS}
    return min(tied, key=lambda m: (len(windows[m]), list(windows).index(m)))


def probe_mapper(reference: Path, data: bytes, bios_args: list[str], static: str | None) -> tuple[str | None, dict]:
    """The mapper the program drives, from a probe run under each candidate; (None, details) when no run is credible. Under an ASCII
    mapper the run has a blank SRAM behind every bank value past the cartridge (`--sram-probe`): a battery-backed board's writes to its
    SRAM are counted apart (`sram_writes`), not as writes the cartridge would ignore, which made the probe refuse the right mapper of
    Deep Dungeon (ASCII 8, 2 KiB SRAM) and Super Daisenryaku (ASCII 16, 2 KiB SRAM)."""
    details = {}
    probed = {**PROBE_WINDOWS, **({'rtype': RTYPE_WINDOWS} if static == 'rtype' else {})}
    for mapper, windows in probed.items():
        try:
            result = _run_registered([str(reference), *bios_args, '--mapper', mapper, '--frames', str(PROBE_FRAMES),
                                     '--count-cart-writes', *(['--sram-probe'] if mapper in ('ascii8', 'ascii16') else []),
                                     '--cart', '-'], input=padded(data, mapper),
                                    capture_output=True, timeout=600, creationflags=_flags())
            if result.returncode:
                raise ValueError(f'exit {result.returncode}')
            report = json.loads(result.stdout)
        except (subprocess.TimeoutExpired, ValueError, OSError) as error:
            details[mapper] = {'failed': str(error)[:200]}
            continue
        counts = report['cart_writes']
        inside = sum(counts[w] for w in windows)
        other = sum(n for w, n in enumerate(counts) if w not in windows and w not in PROBE_IGNORED)
        details[mapper] = {'register_writes': inside, 'other_writes': other, 'unmapped_reads': report['unmapped_reads'],
                           **({'sram_writes': report.get('sram_writes', 0)} if mapper in ('ascii8', 'ascii16') else {})}
    return choose_mapper(details, static), details


def learn(work: Path, cartridge: bytes, bios: bytes, args: list, emit: Callable[[str], None] = print, *,
          passes: int = 3, keep_rom: bool = True, insert: bool = True, workers: int = 1) -> tuple[Path, list[int]]:
    """Generate, build the headless check and run it with learning, at most `passes` times: it stops when nothing fell back
    or nothing new was seen. `args` is one run's options, or a list of them (every route of a conversion: each pass runs
    every route, `workers` at once, and unites what they learned). Returns the check program and the fallback steps of
    each pass (summed over the routes). `insert` False runs the machine with an empty cartridge slot (the bodies are still
    generated from `cartridge`)."""
    from .delivery_evidence import replay_routes
    runs = args if args and isinstance(args[0], (list, tuple)) else [args]
    patterns = work / 'native.patterns'
    counts = []
    for _ in range(passes):
        generate(work, cartridge, bios, emit, keep_rom=keep_rom)
        stage_sources(work)
        check = build(work, ('msx_check', 'msx_reference'), emit)['msx_check']

        def trial(index):
            learned = work / f'learned-{index}.txt'
            learned.unlink(missing_ok=True)
            result = run(check, [*runs[index], '--learn', str(learned)], cartridge if insert else None)
            return result['fallback_steps'], set(learned.read_text(encoding='utf-8').split()) if learned.is_file() else set()
        trials = replay_routes(range(len(runs)), trial, workers=workers)
        counts.append(sum(steps for steps, _ in trials))
        seen = set().union(*(found for _, found in trials))
        if not counts[-1] or not seen:
            break
        known = set(patterns.read_text(encoding='utf-8').split()) if patterns.is_file() else set()
        if seen <= known:
            break
        patterns.write_text(''.join(f'{line}\n' for line in sorted(known | seen)), encoding='utf-8', newline='\n')
    else:
        # The last pass still learned something: the bodies are generated once more, so the checked program (and the game
        # built beside it) hold every pattern the report counts.
        generate(work, cartridge, bios, emit, keep_rom=keep_rom)
        check = build(work, ('msx_check', 'msx_reference'), emit)['msx_check']
    return check, counts


def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean(work: Path) -> None:
    shutil.rmtree(work, ignore_errors=True)
