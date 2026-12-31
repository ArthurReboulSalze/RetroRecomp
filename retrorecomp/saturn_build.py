"""Building a Sega Saturn game with the staged engine.

A game's project folder holds its title (`title/`: the manifest written from the disc, a CMake file that includes the staged engine's title
rules, an empty source and a placeholder cover), a working copy of its disc with one file per track (the layout the engine's CUE reader
takes, made from any container through the common reader), and the engine's build folder. The build is the engine's own title build
(`tools/build_title.py`, adapted in `saturn_engine.ADAPTATIONS`): a preparation run of the original code, the native modules generated from
what it saw, then the game itself, with our portable tools and the core budget's jobs.

The engine's build is a Python script: the converter runs it itself (`saturn_script`), so a player needs no Python.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Callable

from . import disc_pack, psx_disc, saturn_bios, saturn_disc, saturn_engine, saturn_guns, saturn_limits, saturn_script, saturn_title, saturn_words
from .conversion_common import write_if_changed
from .core import ConversionError
from .paths import ASSETS, data_directory

SECTOR = 2352
BUILD_TIMEOUT = 4 * 3600
DISC_MARKER = 'disc.json'
HELD = '?held'                       # what the game itself holds, its BIOS or its disc, in place of a file (native/saturn_machine/saturn_host.h)
PRESENTED = 'presented.json'         # what stage_host put in the game of its cover and its properties, for the report
# The player shell's files of native/ beside the host kit (stage_host), and those of them the game compiles itself.
HOST_SOURCES = ('saturn_game.c', 'saturn_host.c', 'saturn_bands.c', 'saturn_disc.c', *disc_pack.SOURCES, 'retro_menu.c', 'runtime_feedback.c')
HOST_FILES = ('saturn_machine/saturn_game.c', 'saturn_machine/saturn_host.c', 'saturn_machine/saturn_bands.c', 'saturn_machine/saturn_disc.c',
              'saturn_machine/saturn_host.h', *disc_pack.FILES, 'platform_io.h', 'platform_io.c', 'save_read.h', 'save_set_aside.h', 'embedded_resources.h', 'retro_menu.c', 'retro_menu.h', 'font6x10.h', 'font10x20.h', 'runtime_i18n.h',
              'runtime_catalog.inc', 'retro_keyboard.h', 'display_settings.h', 'autofire.h', 'game_options.h', 'audio_filter.h',
              'audio_cushion.h', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h', 'console16_video.h')


def engine_cache() -> Path:
    return data_directory() / 'engines' / 'saturn'


def _png_1x1() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(b'\x00\x00\x00\x00')) + chunk(b'IEND', b''))


def stage_host(project: Path, digest: str, engine: Path, bios: Path, name: str = 'saturn', presentation: dict | None = None,
               own_words: saturn_words.OwnWords | None = None, gun: str = '') -> Path:
    """The player shell of the game, below `host/`: our game entry and host (native/saturn_machine), the host kit with the Saturn
    adapter, the reader of the disc the game holds, the shared menu and the exit-only recorder; the player's BIOS, the notices, the export marker, the icon
    and the game's properties as resources.
    `presentation`: the title and what the player chose for the cover (None: no cover looked for). Unchanged files keep their timestamps."""
    from . import feedback, hostkit
    from .conversion_common import export_identity_marker
    from .notices import notice_text
    from .resources import embed_resources
    host = project / 'host'
    for file in HOST_FILES:
        write_if_changed(host / Path(file).name, (ASSETS / 'native' / file).read_bytes())
    disc_pack.stage_decoder(host)
    hostkit.stage(host, 'saturn')
    feedback.stage(host, 'saturn', digest, cmake=False)
    write_if_changed(host / 'bios.bin', Path(bios).read_bytes())
    # The full terms of the engine's parts, read from the staged engine (saturn_engine.LICENCE_FILES).
    write_if_changed(host / 'notices.txt', notice_text('saturn', extra=saturn_engine.licence_texts(engine)).encode('utf-8'))
    write_if_changed(host / 'export-identity.bin', export_identity_marker(digest))
    # The game's name and disc (its data folder, its saves and states: native/saturn_machine/saturn_game.c).
    write_if_changed(host / 'saturn_game_config.h', (f'#pragma once\n#define RR_SATURN_GAME_NAME {json.dumps(name)}\n'
                                                     f'#define RR_SATURN_DISC_SHA {json.dumps(digest)}\n{saturn_words.config(own_words)}{gun}').encode('utf-8'))
    from .metadata import write_game_metadata
    from .core import executable_name
    title = (presentation or {}).get('title') or name
    artwork = {'embedded': False, 'source': 'disabled'}
    if presentation:
        from .artwork import prepare_icon
        from .paths import ROOT, boxart_cache_directory
        artwork = prepare_icon(host, Path(presentation['path']), title, presentation.get('boxart_dir') or ROOT / 'BoxArt', explicit=presentation.get('cover'),
                               online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
                               cache_directory=boxart_cache_directory('saturn'), system_id='saturn', emit=presentation.get('emit', print))
    metadata = write_game_metadata(host, title, executable_name(title), light_phaser=False, icon=artwork['embedded'], standard='ntsc', system_id='saturn')
    write_if_changed(host / PRESENTED, json.dumps({'artwork': artwork, 'windows_metadata': metadata}, indent=2).encode('utf-8'))
    write_if_changed(host / 'content.rc', b'#pragma code_page(65001)\n103 RCDATA "bios.bin"\n203 RCDATA "notices.txt"\n205 RCDATA "export-identity.bin"\n'
                                          b'#include "game_resources.rc"\n')
    embed_resources(host, {103: host / 'bios.bin', 203: host / 'notices.txt', 205: host / 'export-identity.bin'})      # Linux: content.rc's files as linked bytes
    return host


def host_cmake(host: Path) -> str:
    """The title's CMake lines that put our shell in the game (RR_SATURN_HOST, set by the adapted title build on the game's own
    configure only): the engine's runner becomes `saturn_runner_main`, called by our entry point, and hands the machine to our host
    (SATURNLLR_EXTERNAL_HOST, 04-converter.patch). The engine's own SDL3 window and launcher are off (the game is configured as the
    preparation build is); the shell links the converter's static SDL2."""
    from . import __version__, hostkit
    sources = ' '.join(f'"${{RR_HOST}}/{name}"' for name in (*HOST_SOURCES, *hostkit.sources('saturn')))
    return '\n'.join((
        'if(RR_SATURN_HOST)',
        f'  set(RR_HOST "{host.as_posix()}")',
        '  if(WIN32)', '    enable_language(RC)', '  endif()',
        '  find_package(SDL2 CONFIG REQUIRED)',
        f'  target_sources(saturn-bios PRIVATE {sources} ${{RR_SATURN_FUNCTION_PARTS}})',
        '  if(WIN32)', '    target_sources(saturn-bios PRIVATE "${RR_HOST}/content.rc")',
        '    target_link_libraries(saturn-bios PRIVATE shell32 user32 gdi32)',
        '    target_link_options(saturn-bios PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)',
        '  else()', '    target_sources(saturn-bios PRIVATE "${RR_HOST}/platform_io.c" "${RR_HOST}/embedded_resources.c" "${RR_HOST}/embedded_resources.S")', '  endif()',
        '  set_source_files_properties("${RR_HOST}/zstddeclib.c" "${RR_HOST}/disc_pack_sound.c" PROPERTIES COMPILE_OPTIONS "-O2;-w")',
        '  target_include_directories(saturn-bios PRIVATE "${RR_HOST}")',
        '  target_link_libraries(saturn-bios PRIVATE SDL2::SDL2-static)',
        '  target_compile_definitions(saturn-bios PRIVATE SATURNLLR_RUNNER_ENTRY=saturn_runner_main SATURNLLR_EXTERNAL_HOST=1 SATURNLLR_EXTERNAL_MEDIA=1',
        f'                             SDL_MAIN_HANDLED [[RR_RECOMP_VERSION="{__version__}"]])',
        'endif()', ''))


# The preparation run's program (SATURNLLR_PREPARE) is a Debug build of the engine: without optimisation, playing its 6,400 fields
# took 21 of Power Slave's 25 minutes on Windows, and 80 of 84 with Retro-Anvil on Linux. With -O2 it records the same thing (execution map,
# memories, sound, DSP program: the same bytes). The BIOS catalogue stays unoptimised: hardly any instruction runs there (0.08 %) and it
# alone took three more minutes to compile. Zig adds its undefined-behaviour checks to what it compiles without optimisation, and a
# program linked with -O2 lacks their run time: they are off for that file.
PREPARATION_FLAGS = (
    'if(SATURNLLR_PREPARE)\n  set(CMAKE_C_FLAGS_DEBUG "-O2")\n  set(CMAKE_CXX_FLAGS_DEBUG "-O2")\nendif()\n')
PREPARATION_CATALOGUE = (
    'if(SATURNLLR_PREPARE)\n  set_source_files_properties("${CMAKE_BINARY_DIR}/saturnllr/private/saturn_firmware.c"\n'
    '                              TARGET_DIRECTORY saturn-bios PROPERTIES COMPILE_OPTIONS "-O0;-fno-sanitize=undefined")\nendif()\n')


def write_title(project: Path, identity: saturn_disc.DiscIdentity, engine: Path, host: Path | None = None, *,
                roots=(), overlays=(), files=(), entries=(), replaced=None, sound_ranges: list = (),
                bios_sha256: str = saturn_bios.MPR_17933, pads: list[str] | None = None) -> Path:
    """The title folder of the game (rewritten only where it changes, so the engine's build keeps its receipts)."""
    title = project / 'title'
    manifest = saturn_title.manifest(identity, roots=roots, overlays=overlays, files=files, entries=entries, replaced=replaced,
                                     sound_ranges=sound_ranges, bios_sha256=bios_sha256, pads=pads)
    for placement in files:
        write_if_changed(title / 'files' / f'{saturn_title.file_symbol(placement)}.bin', placement.data)
    write_if_changed(title / 'title.json', (json.dumps(manifest, indent=2) + '\n').encode('utf-8'))
    write_if_changed(title / 'CMakeLists.txt', (
        'cmake_minimum_required(VERSION 3.20)\n'
        'project(RetroRecompSaturn LANGUAGES C CXX)\n'
        'if(NOT WIN32)\n  enable_language(ASM)\nendif()\n'          # embedded_resources.S; before the engine's folder, which holds the game's target
        f'include("{(engine / "cmake" / "SaturnTitle.cmake").as_posix()}")\n'
        + PREPARATION_FLAGS +
        'saturnllr_add_title(MANIFEST "${CMAKE_CURRENT_SOURCE_DIR}/title.json")\n'
        + PREPARATION_CATALOGUE
        + (host_cmake(host) if host else '')).encode('utf-8'))
    write_if_changed(title / 'src' / 'empty.c', b'/* A Retro-Recomp Saturn title adds no source of its own. */\n')
    write_if_changed(title / 'assets' / 'cover.png', _png_1x1())
    return title


def _msf(sectors: int) -> str:
    return f'{sectors // 4500:02d}:{sectors // 75 % 60:02d}:{sectors % 75:02d}'


def write_disc(source: Path, project: Path, digest: str) -> Path:
    """A working copy of the disc with one file per track, each starting at its index 00 (an unstored pregap is written as silence), for the
    engine's build; the game itself reads the player's dump (saturn_disc.c), numbered the same way (`disc_pack.shift_of`)."""
    folder = project / 'disc'
    cue = folder / 'disc.cue'
    marker = folder / DISC_MARKER
    if cue.is_file() and marker.is_file() and json.loads(marker.read_text(encoding='utf-8')).get('sha256') == digest:
        return cue
    folder.mkdir(parents=True, exist_ok=True)
    disc = saturn_disc.open_disc(source)
    lines = []
    try:
        for track in disc.tracks:
            if not track.raw:
                raise ConversionError(f'{source.name}: track {track.number} leaves out a part of its sectors: use a whole dump of the disc.')
            name = f'track{track.number:02d}.bin'
            pregap = track.pregap if track.number > 1 else track.stored_pregap % disc_pack.LEAD_IN     # exactly the lead-in: before 00:02:00
            with open(folder / name, 'wb') as out:
                for lba in range(track.start - pregap, track.start + track.length):
                    stored = lba >= track.start - track.stored_pregap
                    out.write(disc.raw(lba) if stored else bytes(SECTOR))
            mode = track.mode if track.mode in ('MODE1/2352', 'MODE2/2352', 'AUDIO') else 'MODE1/2352'
            lines += [f'FILE "{name}" BINARY', f'  TRACK {track.number:02d} {mode}']
            if pregap:
                lines += ['    INDEX 00 00:00:00', f'    INDEX 01 {_msf(pregap)}']
            else:
                lines.append('    INDEX 01 00:00:00')
    except (psx_disc.DiscError, OSError) as error:
        raise ConversionError(f'{source.name}: {error}') from None
    finally:
        disc.close()
    cue.write_text('\n'.join(lines) + '\n', encoding='ascii', newline='\n')
    marker.write_text(json.dumps({'sha256': digest}) + '\n', encoding='utf-8')
    return cue


def _configure_values() -> list[str]:
    """Our toolchain's values the engine's configure does not set itself: the build program, the resource compiler and the linker
    flags (a static runtime, no link timestamp)."""
    from . import toolchain
    keep = ('-DCMAKE_MAKE_PROGRAM=', '-DCMAKE_RC_COMPILER=', '-DCMAKE_EXE_LINKER_FLAGS=')
    return [value for value in toolchain.cmake_arguments() if value.startswith(keep)]


def build(project: Path, identity: saturn_disc.DiscIdentity, disc: Path, digest: str, bios: Path, *,
          profile: str = 'release', roots=(), overlays=(), files=(), entries=(), replaced=None, sound_ranges: list = (), name: str = 'saturn',
          presentation: dict | None = None, own_words: saturn_words.OwnWords | None = None, pads: list[str] | None = None,
          emit: Callable[[str], None] = print) -> Path:
    """The game's executable, built by the engine's title build. Returns its path in the build folder."""
    from . import core
    from .platforms import build_jobs
    from .toolchain import tools_directory
    try:
        engine = saturn_engine.stage(engine_cache())
    except saturn_engine.EngineError as error:
        raise ConversionError(str(error)) from None
    host = stage_host(project, digest, engine, bios, name, presentation, own_words, saturn_guns.config(identity.header.peripherals, identity.header.product))
    found = saturn_bios.identify(bios)
    bios_sha256 = found[1] if found else saturn_bios.MPR_17933
    title = write_title(project, identity, engine, host, roots=roots, overlays=overlays, files=files, entries=entries,
                        replaced=replaced, sound_ranges=sound_ranges, bios_sha256=bios_sha256, pads=pads)
    cue = write_disc(disc, project, digest)
    cmake, _ = core.toolchain()
    compilers = [(tools_directory() / 'llvm-mingw' / 'bin' / name).as_posix() for name in ('clang.exe', 'clang++.exe')] if sys.platform == 'win32' else ['cc', 'c++']
    command = [*saturn_script.command(engine), '--title-root', title, '--disc', cue, '--bios', bios,
               '--build', project / 'build', '--profile', profile, '--jobs', build_jobs(), '--cmake', cmake,
               '--cc', compilers[0], '--cxx', compilers[1],
               '--rr-engine-id', saturn_engine.identity(), '--rr-capture-id', saturn_engine.capture_identity(), '--rr-core-id', saturn_engine.identity()]
    from .platforms import sdl_install, sdl_library
    sdl = sdl_install()
    if not (sdl / sdl_library()).exists():
        _, sdl, _, _ = core.dependencies(emit)
    area = saturn_title.area_code(bios_sha256)            # patch 26: the console's area code; the engine's default is North America
    for value in (*_configure_values(), f'-DCMAKE_PREFIX_PATH={Path(sdl).as_posix()}', *([f'-DSATURNLLR_SMPC_AREA={area}'] if area != 4 else [])):
        command.append('--rr-configure=' + value)       # the equals form: the value itself starts with a dash
    for name in ('prepare.log', 'prepare-images.log'):     # an earlier build's verdict must not be read as this one's
        (project / 'build' / 'native-inputs' / name).unlink(missing_ok=True)
    log = project / 'build.log'
    before = log.stat().st_size if log.exists() else 0
    try:
        core.run(command, cwd=project, log=log, emit=emit, timeout=BUILD_TIMEOUT)
    except ConversionError:
        missed = captures_not_reached(project)
        if missed:
            raise CaptureNotReached(missed) from None
        reason = preparation_stop(project)
        if reason:
            raise ConversionError(f'This Sega Saturn game cannot be converted yet: {reason}. Your disc and your BIOS are not at fault.') from None
        raise
    exe = project / 'build' / 'saturnllr' / ('game.exe' if sys.platform == 'win32' else 'game')
    if not exe.is_file():
        raise ConversionError(f'The Sega Saturn build left no game at {exe}.')
    for name in files_not_compiled(log, before, files):
        emit(f'Sega Saturn: {name} was refused by the generator and is not compiled: its code will be interpreted.')
    return exe


NOT_COMPILED = re.compile(r'^Unentered native image: (\S+)', re.M)


def files_not_compiled(log: Path, before: int, files) -> list[str]:
    """The disc's program files that the build left out, from what it wrote past `before` (the log grows from pass to pass, or starts again)."""
    if not log.exists():
        return []
    written = log.read_bytes()
    said = set(NOT_COMPILED.findall(written[before if len(written) >= before else 0:].decode('utf-8', errors='replace')))
    return [item.name for item in files if saturn_title.file_symbol(item) in said]


class CaptureNotReached(ConversionError):
    """The preparation run never reached a capture module's entry from its field on: the conversion drops that capture and builds
    again (`entries`: the entries named)."""
    def __init__(self, entries):
        self.entries = sorted(entries)
        super().__init__('The Sega Saturn preparation run never reached ' + ', '.join(f'{e:08x}' for e in self.entries) + '.')


NOT_REACHED = re.compile(r'^Declared code entry ([0-9a-f]+) was not reached', re.M)


def preparation_stop(project: Path) -> str | None:
    """Why the engine's preparation run stopped, in words; None when it went well or never started (the build's own message then counts)."""
    for name in ('prepare.log', 'prepare-images.log'):
        path = project / 'build' / 'native-inputs' / name
        reason = saturn_limits.stop_reason(path.read_text(encoding='utf-8', errors='replace')) if path.is_file() else None
        if reason:
            return reason
    return None


def captures_not_reached(project: Path) -> set[int]:
    """The capture entries the engine's preparation runs report as never reached (its two logs)."""
    found: set[int] = set()
    for name in ('prepare.log', 'prepare-images.log'):
        path = project / 'build' / 'native-inputs' / name
        if path.is_file():
            found |= {int(value, 16) for value in NOT_REACHED.findall(path.read_text(encoding='utf-8', errors='replace'))}
    return found


PROBE_TIMEOUT = 1800
# The misses whose place becomes a declared entry: a restart that found none, and the place a CPU was left at when the game wrote into
# the page of its running code (the interpreter goes back to native code only on a branch to an entry, so a loop with no call that
# was left there would stay interpreted for good). An overlay that differs from the captured code (module-mismatch) is not one.
RESTARTS = ('no-entry', 'code-write')
MISS = re.compile(r'^native_miss processor=(\S+) target=([0-9a-f]+) source=[0-9a-f]+ reason=(\S+) first_field=(\d+) hits=(\d+)', re.M)
SHARE = re.compile(r'^native_share processor=(\S+) native=(\d+) interpreted=(\d+) percent=\S+ active=(\d)', re.M)


def liveness(drawn: Path, first_field: int, frames: int) -> dict:
    """What the check run's pictures say of the game from `first_field` on (what comes before is the firmware's), in the common record's words and
    in fields counted from there. One picture in `PICTURE_PERIOD` is looked at and stands for its fields; one the engine could not draw is not there."""
    from PIL import Image
    from .delivery_evidence import FrameRow, liveness_summary, report_fields
    rows, lit = [], 0
    for path in sorted(drawn.glob('frame-*.png')):
        field = int(path.stem.removeprefix('frame-')) - first_field
        if field < 0:
            continue
        with Image.open(path) as picture:
            dots = picture.convert('RGB')
        lit += dots.getbbox() is not None
        rows.append(FrameRow(field, (dots.size, hashlib.sha256(dots.tobytes()).digest())))
    names = ('distinct_pictures', 'picture_changes', 'last_picture_change_frame')
    total = max(0, frames - first_field)
    return {'frames': total, **report_fields(liveness_summary(rows), {name: name for name in names}), 'nonblack_frames': min(total, lit * PICTURE_PERIOD),
            'from_field': first_field, 'one_picture_in': PICTURE_PERIOD}


def probe(exe: Path, bios: Path | str, cue: Path | str, frames: int, *, log: Path, first_field: int = 0, pads: list[str] | None = None) -> dict:
    """A headless release run of the built game on the preparation's own route (`pads`, else `saturn_title.play_route`; the runner's own options): each
    CPU's native and interpreted counts, the restarts that found no native entry (`saturn_title.discovered_roots`), and the native code held
    against the interpreter on many stretches of the run: one that differs refuses the conversion. One picture in `PICTURE_PERIOD` is drawn,
    to know the ones the engine cannot draw and whether the game's own, from `first_field` on, stay black or still (`liveness`); `heard` is
    the digest of the run's whole sound, `seen` the one of its drawn pictures in their order."""
    import subprocess
    with tempfile.TemporaryDirectory(prefix='pictures-', dir=log.parent) as folder:
        drawn, sound = Path(folder) / 'drawn', Path(folder) / 'sound.wav'
        drawn.mkdir()
        with open(log, 'w', encoding='utf-8', errors='replace') as out:
            code = subprocess.run([str(exe), '--headless', str(bios), '--frames', str(frames), '--disc', str(cue), '--check-native', str(CHECK_PERIOD),
                                   '--capture-every', str(PICTURE_PERIOD), str(drawn), '--audio', str(sound),
                                   *saturn_title.inputs(saturn_title.play_route() if pads is None else pads)],
                                  stdout=out, stderr=subprocess.STDOUT, timeout=PROBE_TIMEOUT).returncode    # the converter's priority
        pictures = [(path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in sorted(drawn.glob('*.png'))]
        seen = liveness(drawn, first_field, frames)
        heard = hashlib.sha256(sound.read_bytes()).hexdigest() if sound.is_file() else None
    found = read_run(log.read_text(encoding='utf-8', errors='replace'), code, log, frames // PICTURE_PERIOD)
    found['pictures']['different'] = len({digest for _, digest in pictures})
    found['liveness'] = seen
    found['seen'] = hashlib.sha256(json.dumps(pictures).encode()).hexdigest()
    found['heard'] = heard
    return found


RESULT = re.compile(r'^result=ok .* interrupts=(\d+)', re.M)
# The native code held against the interpreter (19-native-check.patch), one line a processor, and the first differences in words.
CHECK_PERIOD = 256
CHECKED = re.compile(r'^native_check processor=(\S+) stretches=(\d+) instructions=(\d+) different=(\d+) left_out=(\d+) places=(\d+)', re.M)
# Their clocks, on the stretches that read no device and wait for nothing: one that differs is a difference.
TIMED = re.compile(r'^native_time processor=(\S+) stretches=(\d+) native_clocks=(\d+)', re.M)
# The sound processor is held one instruction at a time (52-sound-check.patch); an instruction of the same result in other cycles is counted, not refused.
SOUND_CYCLES = re.compile(r'^sound_cycles instructions=\d+ different=(\d+)', re.M)
DIFFERENCE = re.compile(r'^native_check_difference (.*)$', re.M)


# One picture in so many fields is drawn in the check run; a game that loses this share of them cannot be followed on the screen.
PICTURE_PERIOD = 16
TOO_MANY_LOST = 0.5


def read_run(text: str, code: int, log: Path, drawn: int = 0) -> dict:
    """The check run's log read: refused when the run failed, when the master SH-2 took no interrupt in the whole run (a game stopped
    at boot on a black screen, as PowerSlave on this engine: no vertical blank ever served, no pad read, no sound), or when the engine
    could not draw half of the `drawn` pictures (the runner ends with an error as soon as it misses one: fewer are reported, not refused)."""
    result = RESULT.search(text)
    pictures = saturn_limits.pictures(text, drawn)
    if result is None or code != 0 and not pictures['not_drawn']:
        reason = saturn_limits.stop_reason(text)
        raise ConversionError(f'The Sega Saturn game stopped in its check run ({f"{reason}; " if reason else ""}exit {code}): {log}')
    if not int(result.group(1)):
        raise ConversionError(f'The Sega Saturn game never left its boot in its check run (no interrupt served): {log}')
    checked = {name: {'stretches': int(stretches), 'instructions': int(instructions), 'different': int(different), 'left_out': int(left), 'places': int(places)}
               for name, stretches, instructions, different, left, places in CHECKED.findall(text)}
    for name, stretches, clocks in TIMED.findall(text):
        checked.setdefault(name, {}).update(timed_stretches=int(stretches), clocks=int(clocks))
    for cycles in SOUND_CYCLES.findall(text):
        checked.setdefault('sound-m68000', {}).update(other_cycles=int(cycles))
    if any(row.get('different') for row in checked.values()):
        found = DIFFERENCE.search(text)
        raise ConversionError(f'The native code of this Sega Saturn game does not do what the interpreter does ({found.group(1) if found else "see the log"}): {log}')
    if not sum(row['stretches'] for name, row in checked.items() if name != 'sound-m68000'):
        raise ConversionError(f'The native code of this Sega Saturn game was not compared with the interpreter in its check run: {log}')
    if pictures['not_drawn'] > TOO_MANY_LOST * max(1, drawn):
        raise ConversionError('This Sega Saturn game cannot be converted yet: the engine cannot draw its picture '
                              f'({saturn_limits.pictures_in_words(pictures)}). Your disc and your BIOS are not at fault.')
    rows = [{'processor': processor, 'target': int(target, 16), 'reason': reason, 'first_field': int(field), 'hits': int(hits)}
            for processor, target, reason, field, hits in MISS.findall(text)]
    return {'shares': {name: {'native': int(native), 'interpreted': int(interpreted), 'active': active == '1'}
                       for name, native, interpreted, active in SHARE.findall(text)},
            'checked': checked, 'pictures': pictures, 'assumptions': saturn_limits.assumptions(text), 'misses': sorted({row['target'] for row in rows if row['reason'] in RESTARTS}), 'rows': rows}


def executed_ranges(project: Path) -> list[tuple[int, int]]:
    """The work-RAM ranges the last preparation run executed (the engine's execution map beside the native inputs), end exclusive."""
    path = project / 'build' / 'native-inputs' / 'execution.json'
    try:
        table = json.loads(path.read_text(encoding='utf-8'))['executed_ranges_end_exclusive']
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [(int(first, 16), int(end, 16)) for bank in ('low_wram', 'high_wram') for first, end in table.get(bank, ())]


def execution_evidence(project: Path) -> dict | None:
    """The engine's execution map of the last preparation run (`saturn_files.find`); None before one ran."""
    try:
        evidence = json.loads((project / 'build' / 'native-inputs' / 'execution.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return evidence if isinstance(evidence, dict) and 'ram_words' in evidence else None


# Less than this much of the executed code changed: variables between functions, or a few patched words, which the learned spans handle.
REPLACED_BYTES = 2048


def replaced_first_file(project: Path, base: int, first: bytes, roots=()) -> list[int] | None:
    """The entries of the code a game put over its first file while the preparation played (Power Slave loads its levels' program over its
    menus'), read in the work RAM at the end of the run; None when the file's code is still there. `roots`: the places earlier passes
    found without an entry; the ones the run executed with the words of the end image belong to that code."""
    from . import saturn_files
    evidence = execution_evidence(project)
    ram = project / 'build' / 'native-inputs' / 'high.ram'
    if evidence is None or not ram.is_file():
        return None
    words = saturn_files.executed_words(evidence)
    at = base - saturn_title.HIGH_RAM
    end = ram.read_bytes()[at:at + len(first)]
    changed = sum(2 for address in words
                  if base <= address < base + len(end) and end[address - base:address - base + 2] != first[address - base:address - base + 2])
    if changed < REPLACED_BYTES:
        return None
    return sorted(address for address in roots if base <= address < base + len(end)
                  and int.from_bytes(end[address - base:address - base + 2], 'big') in words.get(address, ()))


def learned_counts(project: Path) -> dict[str, int]:
    """How many sound drivers and DSP programs the preparation run went through (`saturn_learned`)."""
    folder = project / 'build' / 'native-inputs'
    return {name: len(list(folder.glob(pattern))) for name, pattern in (
        ('sound_drivers', 'learned-sound-*.ram'), ('scsp_dsp_programs', 'learned-scsp-*.dsp'), ('scu_dsp_programs', 'learned-scu-*.dsp'))}
