"""Building the Game Boy Advance engine for one cartridge, and running its headless host.

Three programs come out of the staged engine (`gba_engine.py`):

* the recompiler `gba_recompile`, built once per engine revision and patch set and shared by every game;
* the generated code of the BIOS (`generate_bios`), which the engine runs as the real system ROM; it is derived
  from the player's file, so it lives in the conversion's private project folder and never leaves it;
* the **probe host** of one cartridge: the engine's own runtime and `run_game()` behind a three-line `main`, linked with
  that cartridge's generated shards. It has no window and no sound (the engine's SDL is absent from this build), and it is
  what the conversion runs to observe a game. It is not the player: the player is a host-kit adapter (a later stage).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import timings
from .conversion_common import probe_environment, spawn, write_if_changed
from .core import ConversionError, run
from .paths import ROOT
from .platforms import build_executable, build_jobs, cmake_target_args

MAIN_CPP = '''// Headless probe host of a Retro-Recomp Game Boy Advance conversion: the engine's own run_game(), nothing else.
#include "runtime.h"

int main(int argc, char** argv) { return gbarecomp::run_game(argc, argv); }
'''
NO_SYSTEM_SDL = '''# The engine takes whatever SDL2 the system has on its own, for a window of its own that no conversion uses, and links it. On a player's Linux that is a shared
# library made for a newer glibc than Retro-Anvil's (the link fails), or one more library the finished game would need. Empty entries: it looks for none.
set(SDL2_INCLUDE_DIR "" CACHE PATH "" FORCE)
set(SDL2_LIBRARY "" CACHE FILEPATH "" FORCE)
'''
# The project that links one cartridge's generated code to the engine's runtime (the engine's own recipe, `runtime.cmake`).
PROJECT_CMAKE = '''cmake_minimum_required(VERSION 3.20)
project(gba_probe C CXX)
set(GBARECOMP_COMPILER_CACHE OFF CACHE STRING "")
set(GBARECOMP_GENERATED_BIOS_DIR "@BIOS@" CACHE PATH "")
@NO_SYSTEM_SDL@add_subdirectory("@ENGINE@" engine EXCLUDE_FROM_ALL)
include("${CMAKE_CURRENT_BINARY_DIR}/engine/runtime.cmake")
gbarecomp_add_runtime_target(gba_probe GAME_GENERATED_DIR "@GAME@")
if(NOT WIN32 AND NOT APPLE)
  # The engine's four archives call each other; GNU ld needs them in a group (the engine's own tools do the same).
  target_link_libraries(gba_probe PRIVATE -Wl,--start-group gbarecomp_armv4t gbarecomp_gba gbarecomp_runtime gbarecomp_debug -Wl,--end-group)
endif()
target_sources(gba_probe PRIVATE "${CMAKE_CURRENT_LIST_DIR}/main.cpp")
'''
HOST_NAME = 'gba_probe'
SHARD_COUNT = 8
RTC_EPOCH = '1767225600'      # 2026-01-01 00:00:00 UTC: the start of the guest-timed clock of the scenarios (seconds since 1970)


@dataclass(frozen=True)
class Run:
    """What one run of the probe host left behind."""
    scenario: str
    frames: int
    returncode: int
    output: str
    coverage: dict
    misses: str
    iwram: bytes | None
    aborted: str = ''
    frame_sha256: str = ''
    cycles: int | None = None        # the guest's cycle count at the common VBlank of the snapshot, not the engine's idle counter
    mem_hash: str = ''               # work RAM, IWRAM, VRAM, OAM, palette and I/O registers at that VBlank
    cpu_hash: str = ''               # the CPU registers there
    ewram: bytes | None = None       # the 256 KB of work RAM at the end of the run (code a game copies there is matched with its source)
    samples: tuple = ()              # (address, 1,024 live bytes) found at the first miss of a RAM address, and again when they changed
    capped: tuple = ()               # (address, versions kept) of the RAM addresses whose further versions the probe's cap refused
    audio_hash: str = ''             # a hash of every sample the sound mixer produced up to that VBlank, in order
    audio_samples: int | None = None  # and how many there were


@contextlib.contextmanager
def exclusive(lock_file: Path):
    """One process at a time holds `lock_file` (a lock the system drops with the process, so that a crashed conversion leaves nothing behind)."""
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(lock_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(descriptor, b'x')                                          # a byte to lock
        os.close(descriptor)
    except FileExistsError:
        pass
    with open(lock_file, 'r+b') as handle:
        if os.name == 'nt':
            import msvcrt
            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)        # waits up to ten seconds, then raises: asked again
                    break
                except OSError:
                    continue
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def recompiler(stage: Path, key: str, cmake, generator: str, emit: Callable[[str], None]) -> Path:
    """`gba_recompile` of the staged engine, built once per `key` (engine revision and patch set). Two conversions of one batch that need the same new key
    build it one after the other (the second finds it built): two builds in one folder broke the second one's configuration."""
    build = ROOT / '.deps' / f'gbarecomp-build-{key}'
    program = build_executable(build, 'gba_recompile')
    if program.is_file():
        return program
    with exclusive(build.with_suffix('.lock')):
        if program.is_file():
            return program
        emit('Building the Game Boy Advance recompiler…')
        with timings.phase('compile'):
            run([cmake, '-S', stage / 'engine', '-B', build, '-G', generator, *cmake_target_args(),
                 '-DGBARECOMP_COMPILER_CACHE=OFF'], log=build.with_suffix('.log'), timeout=900)
            run([cmake, '--build', build, '--config', 'Release', '--target', 'gba_recompile', '--parallel', build_jobs()],
                log=build.with_suffix('.log'), timeout=3600)
        if not program.is_file():
            raise ConversionError('The Game Boy Advance recompiler was not built.')
    return program


def generate_bios(recompile: Path, stage: Path, bios_path: Path, out: Path, emit: Callable[[str], None]) -> Path:
    """Generated code of the game's BIOS, from its file. The recompiler checks the file's SHA-1 against the one its configuration names: the
    engine's own for the original, ours for emibios (gba_bios.config_text)."""
    from . import gba_bios
    image = Path(bios_path).read_bytes()
    original = gba_bios.kind(image) == gba_bios.ORIGINAL
    config = stage / 'engine' / 'bios' / 'gba_bios.toml' if original else out.with_suffix('.toml')
    if not original:
        write_if_changed(config, gba_bios.config_text(image).encode('utf-8'))
    marker = out / 'bios_recompiled.cpp'
    stamp = out / 'bios.stamp'
    identity = json.dumps({'sha1': hashlib.sha1(image).hexdigest(), 'recompiler': recompile.stat().st_size,
                           'config': hashlib.sha256(config.read_bytes()).hexdigest()})
    if marker.is_file() and stamp.is_file() and stamp.read_text(encoding='utf-8') == identity:
        return out
    emit('Generating the BIOS code from your own system ROM (private, never exported)…' if original else 'Generating the BIOS code from emibios…')
    out.mkdir(parents=True, exist_ok=True)
    with timings.phase('code_generation'):
        result = run([recompile, '--bios', bios_path, '--config', config, '--out', out], log=out.with_suffix('.log'),
                     timeout=600)
    if 'identity sha1' in result and '(verified)' not in result:
        raise ConversionError('The BIOS file is not the one its configuration names (SHA-1 mismatch).')
    if not marker.is_file():
        raise ConversionError('The BIOS code was not generated.')
    write_if_changed(stamp, identity.encode('utf-8'))
    return out


GENERATION_TIMEOUT = 900                # seconds; a generation takes one to a few seconds in practice
# The trial switch of the engine's static pointer-table scan (docs/GAME_BOY_ADVANCE.md, "Static candidates"): off unless set to 1. The scan needs the generator's
# function cap lifted (its default, 4,096, applies to speculative walks only and would drop functions the product emits today once the scan is on).
STATIC_SCAN_VARIABLE = 'RETRO_RECOMP_GBA_STATIC_SCAN'
STATIC_MAX_FUNCTIONS = 65536


def static_scan() -> bool:
    return os.environ.get(STATIC_SCAN_VARIABLE) == '1'


RECEIVED_GENERATION_TIMEOUT = 300       # with rows received from other players: a wrong root can make the generator loop (see GAME_BOY_ADVANCE.md)


class GeneratorTimeout(ConversionError):
    """The generator was stopped because it did not end in its time."""


def generate_game(recompile: Path, rom_path: Path, config: Path, out: Path, emit: Callable[[str], None],
                  timeout: int = GENERATION_TIMEOUT) -> dict:
    """The cartridge's generated shards, sharded, from the engine's analysis plus our observations. A generator that does not end within `timeout`
    seconds is stopped and reported as a conversion error (so that the caller can convert again without the rows it received), never as a raw timeout."""
    out.mkdir(parents=True, exist_ok=True)
    try:
        result = run([recompile, '--rom', rom_path, '--config', config, '--entry', '0x08000000',
                      *(['--max-functions', str(STATIC_MAX_FUNCTIONS)] if static_scan() else []),
                      '--codegen-shards', str(SHARD_COUNT), '--out', out], log=out.with_suffix('.log'), timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise GeneratorTimeout(f'The generator did not end within {timeout} seconds (a root it was given makes it loop); it was stopped.') from error
    found = re.search(r'discovered (\d+) functions \(arm=(\d+) thumb=(\d+)', result)
    return {'functions': int(found[1]) if found else None, 'arm': int(found[2]) if found else None,
            'thumb': int(found[3]) if found else None,
            'shards': len(list(out.glob('recompiled_[0-9][0-9][0-9].cpp')))}


def host_project(project: Path, stage: Path, game: Path, bios: Path) -> Path:
    """The CMake project of the probe host (a few lines, rewritten only when its text changes)."""
    folder = project / 'host'
    text = (PROJECT_CMAKE.replace('@NO_SYSTEM_SDL@', NO_SYSTEM_SDL).replace('@ENGINE@', (stage / 'engine').as_posix()).replace('@GAME@', game.as_posix())
            .replace('@BIOS@', bios.as_posix()))
    write_if_changed(folder / 'CMakeLists.txt', text.encode('utf-8'))
    write_if_changed(folder / 'main.cpp', MAIN_CPP.encode('utf-8'))
    return folder


def build_host(project: Path, cmake, generator: str, emit: Callable[[str], None]) -> Path:
    """Compile the probe host of one cartridge; returns the executable."""
    folder, build = project / 'host', project / 'host-build'
    with timings.phase('compile'):
        run([cmake, '-S', folder, '-B', build, '-G', generator, *cmake_target_args()], log=project / 'build.log', timeout=900)
        run([cmake, '--build', build, '--config', 'Release', '--target', HOST_NAME, '--parallel', build_jobs()],
            log=project / 'build.log', timeout=7200)
    program = build_executable(build, HOST_NAME)
    if not program.is_file():
        raise ConversionError('The Game Boy Advance probe host was not built.')
    return program


def input_script(frames: int, kind: str) -> str:
    """A deterministic key script in the engine's own format (`frame,0xKEYS`, active low).

    `boot` presses nothing. `generic` is not play: it presses A and Start now and then, then holds Right and taps A and B
    for the second half, which reaches menus and first scenes of most games and proves nothing about gameplay."""
    if kind == 'boot':
        return '# frame,keyinput_active_low\n0,0x03ff\n'
    events, previous = [], None
    for frame in range(frames):
        keys = (1 if frame % 20 < 2 else 0) | (8 if frame % 97 < 2 else 0)
        if frame >= frames // 2:
            keys |= 0x10 | (1 if frame % 45 < 3 else 0) | (2 if frame % 70 < 3 else 0)
        value = 0x3ff & ~keys
        if value != previous:
            events.append((frame, value))
            previous = value
    return '# frame,keyinput_active_low\n' + ''.join(f'{frame},0x{value:04x}\n' for frame, value in events)


# The test switches of the player a conversion must not inherit from the shell that runs it.
PLAYER_SWITCHES = ('RETRORECOMP_GBA_INPUT', 'RETRORECOMP_GBA_DUMP', 'RETRORECOMP_GBA_STATE', 'RETRORECOMP_GBA_SELFTEST', 'RETRORECOMP_GBA_ROWS',
                   'RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_HOST_TEST_NO_AUDIO', 'RETRORECOMP_HOST_TEST_FILTER')
PLAYER_STATS = re.compile(r'\[host\] frames=(\d+).*?interpreted=(\d+)')


@dataclass
class PlayerRun:
    """One run of the exported player on a scenario: what it said, the hash of its last picture and its per-frame rows (`frame,picture,sound,audible`)."""
    returncode: int
    frames: int | None
    interpreted: int | None
    picture_sha256: str | None
    rows: bytes


def run_player(executable: Path, folder: Path, frames: int, script: Path | None, timeout: int = 1800) -> PlayerRun:
    """The exported player, hidden and silent (SDL dummy drivers), bounded by the frame limit, started from a fresh `datas` of `folder`'s own, with the
    key script of a scenario. The clock of a clock cartridge is fixed by the player itself in such a run.

    The player keeps its cartridge save and settings beside itself (`datas`), so each run starts a copy of it in the emptied `folder`: a save left by an
    earlier run (another scenario side by side, an earlier conversion of this project) changed what the next one showed and made the delivered copy differ
    from the player as built (a player's report of 12 Dec 2026)."""
    if folder.exists():
        for stale in folder.glob('**/*'):
            if stale.is_file():
                stale.unlink()
    folder.mkdir(parents=True, exist_ok=True)
    runner = folder / executable.name
    shutil.copy2(executable, runner)
    rows, picture = folder / 'rows.csv', folder / 'picture.ppm'
    environment = {key: value for key, value in os.environ.items() if key not in PLAYER_SWITCHES}
    environment.update(RETRORECOMP_HOST_TEST_FRAMES=str(frames), RETRORECOMP_HOST_TEST_NO_AUDIO='1', RETRORECOMP_GBA_ROWS=str(rows),
                       RETRORECOMP_GBA_DUMP=str(picture), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    if script is not None:
        environment['RETRORECOMP_GBA_INPUT'] = str(script)
    try:
        result = spawn([runner], cwd=folder, timeout=timeout, env=environment, phase='native_runs', stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    except subprocess.TimeoutExpired as error:
        raise ConversionError(f'The player did not end within {timeout} seconds on a scenario of {frames} frames (it was stopped).') from error
    stats = PLAYER_STATS.search(result.stdout or '')
    return PlayerRun(result.returncode, int(stats.group(1)) if stats else None, int(stats.group(2)) if stats else None,
                     hashlib.sha256(picture.read_bytes()).hexdigest() if picture.is_file() else None,
                     rows.read_bytes() if rows.is_file() else b'')


def frame_rows(rows: bytes) -> list:
    """The per-frame rows of a player run as `delivery_evidence.FrameRow`."""
    from .delivery_evidence import FrameRow
    found = []
    for line in rows.decode('ascii', errors='replace').splitlines():
        parts = line.split(',')
        if len(parts) == 4:
            found.append(FrameRow(int(parts[0]), parts[1], parts[2], parts[3] == '1'))
    return found


def _capped(path: Path) -> tuple:
    """The `CAPPED address versions` lines of the probe's miss-bytes file: the addresses whose versions the probe's cap refused."""
    found = []
    try:
        lines = path.read_text(encoding='ascii', errors='replace').splitlines()
    except OSError:
        return ()
    for line in lines:
        parts = line.split()
        if len(parts) == 3 and parts[0] == 'CAPPED':
            try:
                found.append((int(parts[1], 16), int(parts[2])))
            except ValueError:
                continue
    return tuple(found)


def _samples(path: Path) -> tuple:
    """The (address, bytes) lines of the probe's miss-bytes file."""
    found = []
    try:
        lines = path.read_text(encoding='ascii', errors='replace').splitlines()
    except OSError:
        return ()
    for line in lines:
        head, _, body = line.partition(' ')
        try:
            found.append((int(head, 16), bytes.fromhex(body.strip())))
        except ValueError:
            continue
    return tuple(found)


# What the engine prints whatever happens, or as the detail of an error already named: never the reason a run stopped.
_NOT_A_REASON = re.compile(r'runtime_trace: |self_heal: |save_flushed |bridge state for |last \d+ |#\d|cyc=|final_pc=|vblank_snapshot |[a-z_]+=\S')
_REASON = re.compile(r'overflow|abort|fatal|undefined|unimplemented|cannot|did not|invalid|missing|terminate called|what\(\)', re.IGNORECASE)
LAST_WORDS = 600                 # characters of the engine's output an error keeps


def last_words(output: str) -> str:
    """Why a run that ended with an error stopped, in the engine's own words: the last lines that name a failure (two at most), or its last lines when
    none does. Paths are cut to their file name: the sentence goes into a report a player may send."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    told = [line for line in lines if not _NOT_A_REASON.match(line)]
    kept = [line for line in told if _REASON.search(line)][-2:] or told[-3:] or lines[-3:]
    text = ' | '.join(dict.fromkeys(kept))
    text = re.sub(r'(?:[A-Za-z]:|(?<![\w.]))[\\/](?:[^\\/\s":|]+(?: [^\\/\s":|]+)*[\\/])+', '', text)
    return text if len(text) <= LAST_WORDS else text[:LAST_WORDS - 1] + '…'


def run_scenario(host: Path, rom_path: Path, rom_sha1: str, bios_path: Path, folder: Path, scenario: str, frames: int,
                 script: Path | None, timeout: int = 900, reference: bool = False, bios_sha1: str = '') -> Run:
    """Run the probe host headless for `frames` frames of one scenario and collect what it reports."""
    work = folder / (scenario + ('-reference' if reference else ''))
    for stale in work.glob('*') if work.is_dir() else ():
        if stale.is_file():
            stale.unlink()
    work.mkdir(parents=True, exist_ok=True)
    coverage, miss, dump, wram_dump = work / 'coverage.json', work / 'miss.toml.frag', work / 'iwram.bin', work / 'ewram.bin'
    samples_file = work / 'miss-bytes.txt'
    values = {'GBARECOMP_COVERAGE_JSON': str(coverage), 'GBARECOMP_MISS_FRAG': str(miss),
              'GBARECOMP_IWRAM_DUMP': str(dump), 'GBARECOMP_EWRAM_DUMP': str(wram_dump), 'GBARECOMP_MISS_BYTES': str(samples_file), 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy',
              # A clock cartridge reads the host's wall clock, and the interpreter replay lasts a hundred times longer than the native
              # run: unpinned, the two runs see different seconds and a game that shows the time differs by a frame. In every
              # scenario the clock starts from a fixed time and advances with the guest's cycles (an anchored patch of the engine);
              # the exported player played by a person keeps the host's clock.
              'GBARECOMP_RTC_GUEST_EPOCH': RTC_EPOCH, 'GBARECOMP_VBLANK_SNAPSHOT': '1'}
    if script is not None:
        values['GBARECOMP_INPUT_REPLAY'] = str(script)
    if reference:
        values['GBARECOMP_FORCE_INTERP'] = '1'          # the engine's own interpreter runs every instruction
    environment = probe_environment(remove=('GBARECOMP_INPUT_REPLAY', 'GBARECOMP_FORCE_INTERP', 'GBARECOMP_STRICT_STATIC'),
                                    **values)
    command = [host, '--rom', rom_path, '--rom-sha1', rom_sha1, '--bios', bios_path, *(['--bios-sha1', bios_sha1] if bios_sha1 else []), '--frames', str(frames),
               '--no-window', '--uncapped', '--volume', '0', '--save', work / 'game.sav', '--dump-png', work / 'frame.png']
    result = spawn(command, cwd=work, timeout=timeout, env=environment, phase='native_runs', stdout=subprocess.PIPE,
                   stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    try:
        data = json.loads(coverage.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    aborted = last_words(result.stdout) if result.returncode else ''
    (work / 'output.log').write_text(result.stdout, encoding='utf-8', errors='replace')
    picture = work / 'frame.png'
    # The engine's final line also prints `cycles=`: the cycles it spent in its idle pump, which stopped growing after the first
    # seconds of every cartridge seen (62,191,750 on three of them). The snapshot is taken at the first VBlank after the frame limit.
    snapshot = re.search(r'vblank_snapshot frame=\d+ cycles=(\d+) mem=([0-9a-f]+) cpu=([0-9a-f]+)(?: audio=([0-9a-f]+) audio_samples=(\d+))?', result.stdout)
    return Run(scenario, frames, result.returncode, result.stdout, data,
               miss.read_text(encoding='utf-8') if miss.is_file() else '',
               dump.read_bytes() if dump.is_file() else None, aborted,
               hashlib.sha256(picture.read_bytes()).hexdigest() if picture.is_file() else '',
               int(snapshot[1]) if snapshot else None, snapshot[2] if snapshot else '', snapshot[3] if snapshot else '',
               wram_dump.read_bytes() if wram_dump.is_file() else None, _samples(samples_file), _capped(samples_file),
               snapshot[4] or '' if snapshot else '', int(snapshot[5]) if snapshot and snapshot[5] else None)
