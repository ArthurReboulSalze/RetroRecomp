"""Optimize the hardware code before fresh native/reference validation.

Retro-Anvil's clang (llvm-mingw on Windows, Zig on Linux since 1.15.2): a clang instrumentation profile of the machine core,
trained on this game at conversion time (`_build_game_clang`); RETRO_RECOMP_PGO=0 turns it off, and no step of it can fail a
conversion. The system's gcc (Linux without Retro-Anvil, the offline fallback): a short boot/play profile of the machine core,
trained on the game's own build.

Instrumented programs are private training inputs only. The caller receives
control after the non-instrumented build succeeds, or an exception on failure.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

from . import timings
from .core import ConversionError, StopRequested, run
from .platforms import build_executable, build_jobs, cmake_target_args

# Windows. The profile is trained on 1,800 frames of a fixed walk (the spike of 6 December 2026: 600 frames give less of the
# gain); the profile-guided build must give the plain build's per-frame hashes over the first 1,200 of them.
CLANG_TRAINING_FRAMES = 1800
CLANG_IDENTITY_FRAMES = 1200
PROFILE_KEY_LABEL = 'nes-clang-profile-v1'
SUMMARY = re.compile(r'mode=(\S+) frames=(\d+) cycles=(\d+) native_cycles=(\d+)')


class NotIdentical(ConversionError):
    """The profile-guided build did not give the plain build's hashes: kept apart from a failed run, which may be chance."""


_PLATFORM = 'Windows' if os.name == 'nt' else 'Linux'      # in the conversion's messages


def clang_profile() -> Path | None:
    """llvm-profdata of Retro-Anvil when this conversion can use a clang profile (llvm-mingw's on Windows, the kit's own on
    Linux since 1.15.2), else None."""
    if os.environ.get('RETRO_RECOMP_PGO', '1').strip() == '0':
        return None
    from . import toolchain
    if os.name != 'nt':
        from . import anvil
        return anvil.llvm_profdata() if toolchain.active() == toolchain.ANVIL else None
    if toolchain.active() != toolchain.LLVM:
        return None
    tool = toolchain.tools_directory() / 'llvm-mingw' / 'bin' / 'llvm-profdata.exe'
    return tool if tool.is_file() else None


def training_input(frames: int) -> str:
    """The fixed input of the training run and of the identity check: Start twice (title and menu), then a deterministic walk
    through the buttons every 20 frames. It is written from nothing but the frame count: no ROM byte, no save of a player."""
    lines = ['120 START', '124 -', '300 START', '304 -']
    moves = ['RIGHT', 'RIGHT+A', 'RIGHT+B', 'A', 'RIGHT+A+B', 'LEFT', 'RIGHT+A', 'DOWN', 'UP', 'RIGHT+B', 'A+B', 'RIGHT']
    frame, index = 400, 0
    while frame < frames:
        lines.append(f'{frame} {moves[index % len(moves)]}')
        if index % 17 == 16:
            lines.append(f'{frame + 2} START')
            lines.append(f'{frame + 4} -')
        frame += 20
        index += 1
    return '\n'.join(lines) + '\n'


# What a recorded profile of this game depends on: the machine core as staged (the engine's sources with our patches and the
# native files they include: `machine/`, whose state key hashes them), the cartridge, and the CMake file without the lines that
# only name the version and the title. The generated 6502 code is left out: the profile describes the machine core.
PROFILE_KEY_DROPPED = re.compile(r'^.*(RR_RECOMP_VERSION|RR_GAME_TITLE).*$', re.MULTILINE)


def profile_key(project: Path, frames: int) -> str:
    from . import toolchain
    from .object_store import file_key
    parts = [PROFILE_KEY_LABEL, frames, json.dumps(toolchain.describe(), sort_keys=True), 'rom', (project / 'rom.nes').read_bytes(),
             'CMakeLists.txt', PROFILE_KEY_DROPPED.sub('', (project / 'CMakeLists.txt').read_text(encoding='utf-8')).encode('utf-8')]
    machine = project / 'machine'
    for path in sorted(machine.rglob('*')):
        if path.is_file():
            parts += [path.relative_to(project).as_posix(), path.read_bytes()]
    return file_key(*parts)


def _train(project: Path, instrumented: Path, scratch: Path, script: Path, tool: Path, frames: int) -> Path:
    """The private training run of the instrumented executable; returns the merged profile (a file whose name carries its
    content, so that Ninja rebuilds the objects when it changes). Any shortfall raises."""
    training = scratch / 'training'
    training.mkdir()
    private = training / instrumented.name
    shutil.copy2(instrumented, private)          # a game writes its battery RAM beside itself: never the player's saves
    output = run([private, '--frames', str(frames), '--input', script, '--wav-out', os.devnull], cwd=training,
                 log=project / 'build.log', timeout=1200)
    if not re.search(rf'\bmode=native frames={frames}\b', output):
        raise ConversionError('NES hardware profiling did not complete its bounded native run.')
    counters = sorted(scratch.glob('*.profraw'))
    if not counters:
        raise ConversionError('NES hardware profiling produced no counters.')
    merged = scratch / 'merged.profdata'
    run([tool, 'merge', f'-output={merged.as_posix()}', *counters], log=project / 'build.log', timeout=600)
    if not merged.is_file():
        raise ConversionError('NES hardware profiling produced no profile.')
    return _keep_profile(project, merged.read_bytes())


def _keep_profile(project: Path, data: bytes) -> Path:
    final = project / f'hardware-profile-{hashlib.sha256(data).hexdigest()[:12]}.profdata'
    for old in project.glob('hardware-profile-*.profdata'):
        if old != final:
            old.unlink(missing_ok=True)
    final.write_bytes(data)
    return final


def _same_frames(project: Path, plain: Path, tuned: Path, script: Path, scratch: Path, frames: int) -> str | None:
    """None when the profile-guided executable gives the plain build's per-frame hashes (CPU trace, memory, registers, hardware
    state, picture, sound) and the same cycle counts over `frames` frames of `script`, else the reason. Each runs from a private
    copy, the two side by side."""
    def one(item):
        label, executable = item
        folder = scratch / f'identity-{label}'
        folder.mkdir()
        private = folder / executable.name
        shutil.copy2(executable, private)
        trace = folder / 'frames.hash'
        output = run([private, '--frames', str(frames), '--input', script, '--hash-out', trace, '--wav-out', os.devnull],
                     cwd=folder, log=project / 'build.log', timeout=1200)
        summary = SUMMARY.search(output)
        return trace.read_text(encoding='ascii').splitlines(), summary.groups() if summary else None
    with ThreadPoolExecutor(2) as pool:
        (plain_lines, plain_counts), (tuned_lines, tuned_counts) = pool.map(one, (('plain', plain), ('tuned', tuned)))
    if plain_counts is None or plain_counts != tuned_counts:
        return f'the cycle counts differ ({plain_counts} against {tuned_counts})'
    if plain_lines != tuned_lines:
        first = next((index for index, pair in enumerate(zip(plain_lines, tuned_lines)) if pair[0] != pair[1]),
                     min(len(plain_lines), len(tuned_lines)))
        return f'the per-frame hashes differ from line {first}'
    return None


def _build_game_clang(project: Path, cmake: Path, generator: str, sdl: Path, tool: Path, emit) -> dict:
    """The profile-guided build of the machine core on Windows, with the safeguards of the conversion:

    * the plain build is made first and kept; the export is the profile-guided build only when it gives the plain build's
      per-frame hashes and cycle counts on a fixed input, else the plain build, and the reason is said;
    * the profile comes from this game's own training run (private copy of the executable, a fixed input, no save of a player),
      or from the one recorded for the same machine core, cartridge and toolchain (no training);
    * a failed training, merge, build or identity check never fails the conversion: the plain build is rebuilt and exported."""
    from . import object_store
    configure_seconds = build_seconds = 0.0
    frames, check_frames = CLANG_TRAINING_FRAMES, CLANG_IDENTITY_FRAMES
    data: Path | None = None
    key = None
    source, note = 'none', None
    training_seconds = identity_seconds = 0.0
    enabled = False

    def build(mode: str, raw: Path) -> Path:
        nonlocal configure_seconds, build_seconds
        start = time.perf_counter()
        with timings.phase('compile'):
            run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(),
                 f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}', '-DRR_NES_CLANG_PGO=ON', f'-DRR_NES_PROFILE_MODE={mode}',
                 f'-DRR_NES_PROFILE_DIR={raw.as_posix()}',
                 f'-DRR_NES_PROFILE_DATA={(data or project / "hardware-profile.profdata").as_posix()}'],
                cwd=project, log=project / 'build.log', timeout=600)
        configure_seconds += time.perf_counter() - start
        start = time.perf_counter()
        with timings.phase('compile'):
            run([cmake, '--build', project / 'build', '--config', 'Release', '--target', 'game', '--parallel', build_jobs()],
                cwd=project, log=project / 'build.log', timeout=1800)
        build_seconds += time.perf_counter() - start
        return build_executable(project / 'build', 'game')

    with tempfile.TemporaryDirectory(prefix='hardware-profile-', dir=project) as temporary:
        scratch = Path(temporary)
        plain = build('', scratch)               # this one always has to work: a failure here is the conversion's
        kept = scratch / 'plain'
        kept.mkdir()
        plain_copy = kept / plain.name
        shutil.copy2(plain, plain_copy)
        script = scratch / 'training.input'
        script.write_text(training_input(frames), encoding='ascii')
        try:
            key = profile_key(project, frames)
            known = project / 'hardware-profile.json'
            local = None
            if known.is_file():
                record = json.loads(known.read_text(encoding='utf-8'))
                candidate = project / record.get('file', '')
                if record.get('key') == key and record.get('rejected'):
                    # An earlier pass found this machine core's profile-guided build different from the plain build: the
                    # same inputs give the same answer, so the plain build stays without training again.
                    raise NotIdentical(record['rejected'])
                if record.get('key') == key and candidate.is_file():
                    local = candidate            # an earlier pass of this conversion trained it: the same machine core
            recorded = None if local else object_store.recorded_profile(key)
            if local:
                data, source = local, 'project'
                emit(f'{_PLATFORM}: the hardware code is optimized with the profile measured on this game in an earlier pass or conversion; '
                     'no training run. The plain-build comparison and the route checks follow.')
            elif recorded:
                data, source = _keep_profile(project, Path(recorded).read_bytes()), 'recorded'
                emit(f'{_PLATFORM}: the hardware code is optimized with the profile measured on this same machine core and '
                     'cartridge before; no training run. The plain-build comparison and the route checks follow.')
            else:
                emit(f'{_PLATFORM}: optimizing the hardware code on a short native run of this game; a comparison with the plain '
                     'build and the route checks follow.')
                instrumented = build('generate', scratch)
                start = time.perf_counter()
                with timings.phase('profile_training'):
                    data = _train(project, instrumented, scratch, script, tool, frames)
                training_seconds = time.perf_counter() - start
                source = 'trained'
            (project / 'hardware-profile.json').write_text(json.dumps({'key': key, 'file': data.name}), encoding='utf-8')
            tuned = build('use', scratch)
            cache = (project / 'build/CMakeCache.txt').read_text(encoding='utf-8')
            if 'RR_NES_PROFILE_MODE:STRING=use' not in cache:
                raise ConversionError('Refusing to export an instrumented training executable.')
            start = time.perf_counter()
            with timings.phase('profile_training'):
                different = _same_frames(project, plain_copy, tuned, script, scratch, check_frames)
            identity_seconds = time.perf_counter() - start
            if different:
                raise NotIdentical('the profile-guided build is not the plain build: ' + different)
            enabled = True
            if source == 'trained':
                try:
                    object_store.record_profile(key, data)
                except OSError:
                    pass                         # a full disk or a removed cache: the next conversion trains again
        except StopRequested:
            raise
        except (ConversionError, OSError, ValueError, subprocess.TimeoutExpired) as error:
            # The profile only chooses code layout and inlining. Where a step fails (a build error of the instrumented code, a
            # game that stops before the training frames, a different hash) the export is the plain build, said so.
            note = str(error).splitlines()[0] if str(error) else type(error).__name__
            emit(f'{_PLATFORM}: no hardware profile (' + note + ') - plain build kept.')
            enabled, data, source = False, None, 'none'
            (project / 'hardware-profile.json').unlink(missing_ok=True)
            for old in project.glob('hardware-profile-*.profdata'):
                old.unlink(missing_ok=True)
            if isinstance(error, NotIdentical) and key:
                (project / 'hardware-profile.json').write_text(json.dumps({'key': key, 'rejected': str(error)}), encoding='utf-8')
            build('', scratch)
    (project / 'hardware-optimization.json').write_text(json.dumps({
        'profile_guided': enabled, 'training_frames': frames if enabled and source == 'trained' else 0,
        'training_seconds': training_seconds, 'profile_source': source if enabled else None,
        'identity_frames': check_frames if enabled else 0, 'identity_seconds': identity_seconds,
        **({'compiler_profile': 'clang-instr', 'profile_key': key} if enabled else {}),
        **({'profile_note': note} if note else {}),
    }, indent=2), encoding='utf-8')
    return dict(configure_seconds=configure_seconds, build_seconds=build_seconds,
                hardware_profile_guided=enabled, profile_training_seconds=training_seconds,
                profile_frames=[frames] if enabled and source == 'trained' else [],
                profile_source=source if enabled else None, profile_identity_frames=check_frames if enabled else 0,
                profile_identity_seconds=identity_seconds, profile_note=note)


def build_game(project: Path, cmake: Path, generator: str, sdl: Path,
               play_script: Path | None, emit) -> dict:
    tool = clang_profile()
    if tool is not None:
        return _build_game_clang(project, cmake, generator, sdl, tool, emit)
    # This build writes no record of its own: the one a conversion with the clang profile left in a kept project folder would
    # say "profile-guided" of an executable that is not.
    (project / 'hardware-optimization.json').unlink(missing_ok=True)
    configure_seconds = build_seconds = 0.0
    with tempfile.TemporaryDirectory(prefix='hardware-profile-', dir=project) as temporary:
        profile = Path(temporary)

        def build(mode):
            nonlocal configure_seconds, build_seconds
            start = time.perf_counter()
            with timings.phase('compile'):
                run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(),
                     # Named OFF every time: the option is a CMake cache entry, and a project folder that an earlier conversion
                     # configured for the clang profile keeps it ON, which would ask this build for a Windows training target.
                     f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}', '-DRR_NES_CLANG_PGO=OFF', f'-DRR_NES_PROFILE_MODE={mode}',
                     f'-DRR_NES_PROFILE_DIR={profile.as_posix()}'], cwd=project,
                    log=project / 'build.log', timeout=600)
            configure_seconds += time.perf_counter() - start
            cache = (project / 'build/CMakeCache.txt').read_text(encoding='utf-8')
            training = mode == 'generate' and 'RR_NES_PGO_AVAILABLE:INTERNAL=TRUE' in cache
            start = time.perf_counter()
            with timings.phase('compile'):
                run([cmake, '--build', project / 'build', '--config', 'Release',
                     '--target', 'nes_profile' if training else 'game', '--parallel', build_jobs()],
                    cwd=project, log=project / 'build.log', timeout=1800)
            build_seconds += time.perf_counter() - start

        build('generate')
        cache = (project / 'build/CMakeCache.txt').read_text(encoding='utf-8')
        enabled = 'RR_NES_PGO_AVAILABLE:INTERNAL=TRUE' in cache
        training_seconds = 0.0
        if enabled:
            emit('NES Linux: optimizing hardware code with short boot/play profiles; fresh checks follow.')
            executable = build_executable(project / 'build', 'nes_profile')
            start = time.perf_counter()
            # Training cannot read or change a user's ordinary saves. PCM and
            # compiler counters are private temporary files, never knowledge.
            training = profile / 'training'
            training.mkdir()
            private_game = training / executable.name
            shutil.copy2(executable, private_game)
            for frames, script in ((240, None), (600, play_script)):
                command = [private_game, project / 'rom.nes', '--frames', str(frames),
                           '--wav-out', training / 'samples.wav']
                if script:
                    command += ['--input', script]
                with timings.phase('profile_training'):
                    output = run(command, cwd=training, log=project / 'build.log', timeout=600)
                if not re.search(rf'\bmode=native frames={frames}\b', output):
                    raise ConversionError('NES hardware profiling did not complete its bounded native run.')
            training_seconds = time.perf_counter() - start
            if not any(profile.rglob('*.gcda')):
                raise ConversionError('NES compiler produced no usable hardware profile; refusing to export the training build.')
            build('use')
            # A failed configure/rebuild propagates before the caller's normal
            # validation or export. Never hand back an instrumented program.
            cache = (project / 'build/CMakeCache.txt').read_text(encoding='utf-8')
            if 'RR_NES_PROFILE_MODE:STRING=use' not in cache:
                raise ConversionError('NES export is still configured for profiling.')
    return dict(configure_seconds=configure_seconds, build_seconds=build_seconds,
                hardware_profile_guided=enabled, profile_training_seconds=training_seconds,
                profile_frames=[240, 600] if enabled else [])
