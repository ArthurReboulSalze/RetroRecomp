"""Records and checks the profile of the Game Boy runtime (retrorecomp/gameboy_pgo.py).

    python tools/gameboy_pgo_profile.py record --model dmg|cgb --project DIR [--project DIR ...] [--work FOLDER]
    python tools/gameboy_pgo_profile.py check  --model dmg|cgb --project DIR [--work FOLDER] [--frames N]
    python tools/gameboy_pgo_profile.py verify --model dmg|cgb --project DIR [--project DIR ...]

A DIR is a kept build of a conversion (`RetroRecomp.py batch ROM --keep-build`: `.build/<system>_<game>_<hash>_<engine>`). It is only read: each project is copied
into the work folder (default `.build/gb-pgo`), whose copies are built and run headless with SDL's dummy drivers, from scratch folders, no window.

`record` builds each project with the runtime library instrumented (the generated game code is not), runs it on the fixed TRAINING route, merges the raw
profiles of all projects into `native/gb_pgo_<model>.profdata` and writes the SHA-256 of that file and of the adapted runtime sources of the first project (all projects
must have the same runtime) into `native/gb_pgo_<model>.json`. Run it again after any change to the runtime code or to its adaptations (`gameboy_runtime.py`, the native
headers it copies): `retrorecomp/gameboy_pgo.py` ignores a profile that no longer matches and the conversion says so.

`verify` builds nothing: it says, for each kept build, whether the converter would apply the shipped profile to its runtime (exit 1 if one is refused: the profile has gone
stale and every conversion would build plain). Run it on a fresh conversion before a release. A conversion also writes the outcome in its report (`runtime_profile`).

`check` builds the project twice (plain and with the profile) and compares, over the CHECK route (another route than the training one), the picture, the sound
and the machine state of every frame (`--frame-trace`, native/gb_frame_trace.h), the final machine dump and the counted interpreter fallback: they must be
identical. It prints the cost of both builds
(executable size, compile seconds). It does not time anything: the owner of timings is the performance specialist, on a quiet PC.

No ROM is read or written by this tool beyond what the kept project already holds; the profile is counters of code blocks, not data of a game.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('RETRO_RECOMP_TESTING', '1')

from retrorecomp import gameboy_pgo                      # noqa: E402
from retrorecomp.core import run                          # noqa: E402
from retrorecomp.gameboy import SUMMARY                    # noqa: E402
from retrorecomp.paths import data_directory              # noqa: E402
from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install   # noqa: E402
from retrorecomp import toolchain                         # noqa: E402
from tools import pgo_common                              # noqa: E402

EXCLUDE_DIRS = {'build', 'state-checks', 'checks', '.git'}
EXCLUDE_SUFFIX = {'.log', '.csv', '.trace', '.jsonl', '.profraw'}
EXCLUDE_NAMES = {'packed-game.exe'}
TRAIN_FRAMES = 4200
CHECK_FRAMES = 3000


def training_route() -> str:
    """Start twice, then eight directions of 420 frames, a button pulse every 60 frames: the training route (not the check route)."""
    tokens = ['300:S:4', '520:S:4']
    for index, pad in enumerate('RDLURDLU'):
        start = 700 + index * 420
        tokens.append(f'{start}:{pad}:380')
        tokens.extend(f'{pulse}:{"B" if index % 3 == 2 else "A"}:14' for pulse in range(start, start + 360, 60))
    return ','.join(tokens)


def check_route() -> str:
    """Start twice, then segments of 600 frames in one direction with a pulse every 80 frames (another route than the training one)."""
    tokens = ['240:S:4', '440:S:4']
    for index in range(4):
        start = 640 + index * 600
        tokens.append(f'{start}:{"RRDL"[index]}:{580}')
        tokens.extend(f'{pulse}:A:12' for pulse in range(start, start + 560, 80))
    return ','.join(tokens)


def stage(project: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)

    def ignore(folder, names):
        skipped = set()
        for name in names:
            path = Path(folder) / name
            if (path.is_dir() and name in EXCLUDE_DIRS) or (path.is_file() and (path.suffix in EXCLUDE_SUFFIX or name in EXCLUDE_NAMES)):
                skipped.add(name)
        return skipped
    shutil.copytree(project, destination, ignore=ignore)


def build(project: Path, *, instrument: bool = False, profile: Path | None = None) -> tuple[Path, float]:
    """Configures and builds a staged project; returns the executable and the wall seconds."""
    sdl = sdl_install()      # the pinned static SDL2 of the active toolchain, as the converter finds it
    cmake = toolchain.tools_directory() / 'cmake' / 'bin' / ('cmake.exe' if os.name == 'nt' else 'cmake')
    generator = 'Ninja'
    started = time.perf_counter()
    cmakelists = project / 'CMakeLists.txt'
    text = cmakelists.read_bytes().decode('utf-8')
    if instrument:      # the same files the profile is applied to, and no others
        text += gameboy_pgo.CMAKE_INSTRUMENT
    if profile:
        if 'RR_GB_PGO_PROFILE' in text:         # a kept build converted with the first form of the block: replace it
            text = text[:text.index('\n# The runtime library')]
        if 'set(RR_GB_PGO OFF' not in text:     # a kept build from before the option existed
            text += gameboy_pgo.CMAKE
        shutil.copyfile(profile, project / gameboy_pgo.PROJECT_PROFILE)
    cmakelists.write_bytes(text.encode('utf-8'))
    log = project / 'build.log'
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(), '-DGBRECOMP_GENERATED_OPT_LEVEL=2',
         '-DGBRECOMP_GENERATED_COMPILE_JOBS=4', f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}',
         *(['-DRR_GB_PGO=ON', '-DRR_GB_PGO_STRICT=ON'] if profile else [])], log=log, timeout=600)
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', '4'], log=log, timeout=3600)
    return build_executable(project / 'build', 'game'), time.perf_counter() - started


def launch(executable: Path, folder: Path, frames: int, route: str, *extra: str, environment: dict | None = None) -> str:
    """Runs a copy of the executable headless in an empty folder; returns what it printed."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    copy = folder / executable.name
    shutil.copyfile(executable, copy)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', **(environment or {}))
    done = subprocess.run([str(copy), '--headless', '--limit-frames', str(frames), '--input', route, '--save-dir', 'sv', *extra],
                          cwd=folder, env=env, capture_output=True, timeout=1800)
    if done.returncode not in (0,):
        raise SystemExit(f'{executable.name} ended with {done.returncode}: {done.stdout[-300:]!r} {done.stderr[-300:]!r}')
    return (done.stdout + done.stderr).decode('utf-8', 'replace')


def record(model: str, projects: list[Path], work: Path) -> None:
    raw_files: list[Path] = []
    digest = None
    raw_root = pgo_common.fresh_raw_folder(work)
    compiler = pgo_common.recording_compiler()
    for project in projects:
        this = gameboy_pgo.runtime_digest(project)
        if digest and this != digest:
            raise SystemExit(f'{project.name}: its runtime differs from the one of the first project: one profile covers one runtime')
        digest = this
        staged = work / 'record' / project.name
        stage(project, staged)
        executable, seconds = build(staged, instrument=True)
        raw = raw_root / project.name
        raw.mkdir(parents=True, exist_ok=True)
        launch(executable, work / 'run' / project.name, TRAIN_FRAMES, training_route(),
               environment={'LLVM_PROFILE_FILE': str(raw / 'train-%p.profraw')})
        raw_files.append(pgo_common.counters_of(raw, '*.profraw', project.name))
        print(f'trained on {project.name} ({seconds:.0f} s to build)', flush=True)
    target = gameboy_pgo.NATIVE / gameboy_pgo.PROFILE_FILES[model]
    pgo_common.merge(target, raw_files, work / 'merge.log')
    record_file = gameboy_pgo.NATIVE / gameboy_pgo.RECORD_FILES[model]
    pgo_common.write_record(record_file, target, compiler, digest, [project.name for project in projects], TRAIN_FRAMES)
    print(f'wrote {target.name} ({target.stat().st_size} bytes) and {record_file.name}')


def interpreter_count(output: str) -> str:
    """The counted interpreter fallback of a run made with --report-interpreter-hotspots (the lines the conversion reads)."""
    if found := SUMMARY.search(output):
        return '{} handoffs, {} entries, {} instructions, {} cycles'.format(*found.groups())
    if '[INTERP] No interpreter fallback recorded.' in output:
        return 'none'
    raise SystemExit('the run did not report its interpreter fallback: nothing to compare')


def fingerprint(executable: Path, folder: Path, frames: int) -> tuple[str, str, str]:
    output = launch(executable, folder, frames, check_route(), '--frame-trace', 'trace.csv', '--dump-state', 'state.json',
                    '--report-interpreter-hotspots')
    trace = hashlib.sha256((folder / 'trace.csv').read_bytes()).hexdigest()
    state = json.loads((folder / 'state.json').read_text(encoding='utf-8'))
    state.pop('host_configuration', None)
    return trace, hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest(), interpreter_count(output)


def check(model: str, project: Path, work: Path, frames: int) -> int:
    profile, reason = gameboy_pgo.profile_for(project, model)
    print(f'profile: {reason or "the active toolchain is not the converter's clang"}')
    if profile is None:
        return 2
    plain_dir, pgo_dir = work / 'check-plain' / project.name, work / 'check-pgo' / project.name
    stage(project, plain_dir)
    stage(project, pgo_dir)
    plain, plain_seconds = build(plain_dir)
    guided, guided_seconds = build(pgo_dir, profile=profile)
    if unproven := pgo_common.not_applied(plain, guided):
        print(unproven)
        return 3
    a = fingerprint(plain, work / 'run' / 'plain', frames)
    b = fingerprint(guided, work / 'run' / 'pgo', frames)
    print(f'executables differ: plain {hashlib.sha256(plain.read_bytes()).hexdigest()[:16]}, profile {hashlib.sha256(guided.read_bytes()).hexdigest()[:16]}')
    print(f'plain  : {plain.stat().st_size} bytes, {plain_seconds:.0f} s, frame trace {a[0][:16]}, final state {a[1][:16]}')
    print(f'profile: {guided.stat().st_size} bytes, {guided_seconds:.0f} s, frame trace {b[0][:16]}, final state {b[1][:16]}')
    print(f'interpreter fallback: plain {a[2]}; profile {b[2]}')
    print('IDENTICAL (picture, sound, RAM and program counter of every frame, final machine state, interpreter fallback)' if a == b
          else 'DIFFERENT: do not ship this profile')
    return 0 if a == b else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', choices=('record', 'check', 'verify'))
    parser.add_argument('--model', choices=('dmg', 'cgb'), required=True)
    parser.add_argument('--project', action='append', type=Path, required=True)
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'gb-pgo')
    parser.add_argument('--frames', type=int, default=CHECK_FRAMES)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    if args.command == 'verify':
        refused = 0
        for project in args.project:
            profile, reason = gameboy_pgo.profile_for(project, args.model)
            print(f'{project.name}: {reason or "not applicable with the active toolchain"}')
            refused += profile is None
        return 1 if refused else 0
    if args.command == 'record':
        record(args.model, args.project, args.work)
        return 0
    return check(args.model, args.project[0], args.work, args.frames)


if __name__ == '__main__':
    sys.exit(main())
