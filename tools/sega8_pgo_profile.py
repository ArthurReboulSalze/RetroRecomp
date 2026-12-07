#!/usr/bin/env python3
"""Record and check the Master System / Game Gear runtime profile (retrorecomp/sega8_pgo.py).

    python -B tools/sega8_pgo_profile.py record WORK GAME[@WEIGHT] [GAME[@WEIGHT] ...]
    python -B tools/sega8_pgo_profile.py check  WORK GAME [GAME ...]

GAME is the folder of a kept conversion (it holds generated/, game.toml, rom.sms or rom.gg and build-native/); it is copied below
WORK, never written. The training and check runs are headless and fixed: 3,600 frames of the same scripted pad.

`record` builds each game instrumented, runs it, merges the counters into native/sms_runtime.profdata and writes
native/sms_runtime.json (compiler, the profile's SHA-256, the digest of every runtime variant, the variants trained). It refuses
to record without a game of each variant in MUST_TRAIN (console, video standard, mapper; `--video-standard` at conversion picks
the standard): clang ignores the counters of a function that differs in a variant nothing trained. `@WEIGHT` makes a run count
that many times in the merge (1 by default): give the common NTSC games of the Sega mapper 4, so that the rarer variants,
trained once, do not outweigh them where the code is the same (without it, one such game lost about 4 %).
`check` builds each game with and without the profile (a mismatched counter set stops the build), requires two different
executables and compares the picture, video-memory and sound fingerprints of every frame, the final picture and RAM, and the
counted interpreter fallback.
It needs the engine (.deps), the portable toolchain and your own dumps; it is not part of the ROM-free tests.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('RETRO_RECOMP_TESTING', '1')
from retrorecomp import core, sega8_conversion, sega8_pgo  # noqa: E402
from tools import pgo_common  # noqa: E402

FRAMES = 3600
PRESS = ('60:S', '65:', '300:A', '310:', '600:A', '610:', '900:R', '1100:RA', '1120:R', '1700:', '1900:R', '2100:RA', '2130:R',
         '2500:L', '2700:R', '2900:RA', '2920:R', '3300:')
# No Game Gear Codemasters cartridge was at hand: that variant is not trained, only checked (a strict build, `check`).
MUST_TRAIN = tuple(sorted({'-'.join(variant) for variant in sega8_pgo.VARIANTS} - {'gg-ntsc-codemasters'}))


def cache(game: Path) -> dict:
    text = (game / 'build-native/CMakeCache.txt').read_text(encoding='utf-8')
    return dict(re.findall(r'^([A-Za-z_]+):[A-Z]+=(.*)$', text, re.M))


def variant_of(source: Path) -> str:
    """The runtime variant of a kept conversion, as sega8_pgo.VARIANTS names it."""
    import tomllib
    system = 'gg' if (source / 'rom.gg').is_file() else 'sms'
    rom = (core.read_game_gear_rom if system == 'gg' else core.read_rom)(source / f'rom.{system}')
    standard = tomllib.loads((source / 'game.toml').read_text(encoding='utf-8'))['video']['standard']
    return f'{system}-{standard}-{"codemasters" if sega8_conversion.codemasters(rom) else "sega"}'


def prepare(source: Path, work: Path) -> tuple[Path, str, dict]:
    """A copy of a kept conversion with this tree's runtime: (game folder, console, the kept build's CMake settings)."""
    system = 'gg' if (source / 'rom.gg').is_file() else 'sms'
    game = work / 'game'
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(source, game, ignore=shutil.ignore_patterns('build-native', 'checks', sega8_pgo.PROJECT_PROFILE))
    kept = cache(source)
    read = core.read_game_gear_rom if system == 'gg' else core.read_rom
    title = json.loads(re.search(r'const char sms_game_title\[\] = (".*?");', (game / 'embedded_rom.c').read_text(encoding='utf-8'))[1])
    import tomllib
    standard = tomllib.loads((game / 'game.toml').read_text(encoding='utf-8'))['video']['standard']
    sega8_conversion.prepare_runtime(game, read(game / f'rom.{system}'), title, Path(kept['ENGINE_DIR']), standard)
    return game, system, kept


def build(game: Path, system: str, kept: dict, out: Path, *options: str) -> Path:
    native = sega8_conversion.prepare_native_source()
    command = [kept['CMAKE_COMMAND'], '-S', str(native), '-B', str(out), '-G', kept['CMAKE_GENERATOR'], '-DCMAKE_BUILD_TYPE=Release',
               f'-DGAME_DIR={game.as_posix()}', f'-DGAME_SYSTEM={system}', '-DSMSRECOMP_BANKED_AOT=ON', *options]
    command += [f'-D{key}={kept[key]}' for key in ('ENGINE_DIR', 'GAME_NAME', 'CMAKE_PREFIX_PATH', 'CMAKE_C_COMPILER',
                                                  'CMAKE_MAKE_PROGRAM', 'CMAKE_RC_COMPILER') if kept.get(key)]
    out.mkdir(parents=True, exist_ok=True)
    log = out / 'build.log'
    with log.open('w', encoding='utf-8') as sink:
        for step in (command, [command[0], '--build', str(out), '--target', kept['GAME_NAME'], '--parallel', str(core.build_jobs())]):
            if subprocess.run(step, stdout=sink, stderr=subprocess.STDOUT).returncode:
                raise SystemExit(f'build failed: {log}')
    return core.build_executable(out, kept['GAME_NAME'])


def interpreter_count(log: str) -> str:
    """The counted interpreter fallback of a run, from its log: calls, and fallback cycles of all Z80 cycles."""
    found = re.search(r'\[exec\] hybrid\(interp\): (\d+) calls, (\d+) of (\d+) Z80 cyc', log)
    if not found:
        raise SystemExit('the run did not report its interpreter fallback: nothing to compare')
    return '{} calls, {} of {} cycles'.format(*found.groups())


def run(exe: Path, work: Path, **extra: str) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    args = [str(exe), '--headless', '--frames', str(FRAMES), '--log', str(work / 'run.log'), '--vdp-trace', str(work / 'vdp.csv'),
            '--dump-frame', str(FRAMES), '--dump-out', str(work / 'last.png')]
    for value in PRESS:
        args += ['--press', value]
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SMSRECOMP_LIBRARY_DIR=str(work / 'learning'),
               RETRO_RECOMP_LIBRARY_DIR=str(work / 'learning'), **extra)
    env.pop('RETRO_RECOMP_LEARNING', None)
    if subprocess.run(args, cwd=work, env=env, timeout=1800).returncode:
        raise SystemExit(f'run failed: {work / "run.log"}')
    result = {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in ('vdp.csv', 'last.png', 'last.png.ram')}
    result['interpreter fallback'] = interpreter_count((work / 'run.log').read_text(encoding='utf-8', errors='replace'))
    return result


def weighted(argument: str) -> tuple[Path, int]:
    """A GAME argument: the folder, and how many times its run counts (`folder@4`)."""
    folder, separator, weight = argument.rpartition('@')
    if not separator or not weight.isdigit() or not int(weight):
        folder, weight = argument, '1'
    return Path(folder).resolve(), int(weight)


def record(work: Path, games: list[Path], weights: list[int] | None = None) -> None:
    weights = weights or [1] * len(games)
    compiler = pgo_common.recording_compiler()
    trained = sorted({variant_of(source) for source in games})
    if missing := sorted(set(MUST_TRAIN) - set(trained)):
        raise SystemExit(f'no game of these variants: {", ".join(missing)}: nothing is recorded')
    raw = pgo_common.fresh_raw_folder(work)
    engine, counters = None, []
    for index, source in enumerate(games):
        game, system, kept = prepare(source, work / f'train{index}')
        engine = Path(kept['ENGINE_DIR'])
        exe = build(game, system, kept, work / f'train{index}/build', '-DSMSRECOMP_PGO_INSTRUMENT=ON')
        run(exe, work / f'train{index}/run', LLVM_PROFILE_FILE=str(raw / f'{index}.profraw'))
        counters.append(pgo_common.counters_of(raw, f'{index}.profraw', source.name))
        print(f'trained on {source.name}', flush=True)
    pgo_common.merge(sega8_pgo.PROFILE_FILE, counters, work / 'merge.log', weights)
    digests = sega8_pgo.variant_digests(work / 'variants', sega8_conversion.prepare_native_source(), engine)
    pgo_common.write_record(sega8_pgo.RECORD_FILE, sega8_pgo.PROFILE_FILE, compiler, digests, [source.name for source in games], FRAMES,
                            trained_variants=trained, weights=weights)
    print(f'recorded {sega8_pgo.PROFILE_FILE.stat().st_size} bytes with {compiler}, {len(digests)} runtime variants, trained: {", ".join(trained)}')


def check(work: Path, games: list[Path]) -> int:
    failed = 0
    for index, source in enumerate(games):
        game, system, kept = prepare(source, work / f'check{index}')
        base = work / f'check{index}'
        profile, message = sega8_pgo.install_profile(game, sega8_conversion.prepare_native_source(), Path(kept['ENGINE_DIR']))
        if profile is None:
            raise SystemExit(f'{source.name}: {message or "no profile with this compiler"}')
        plain = build(game, system, kept, base / 'plain')
        profiled = build(game, system, kept, base / 'profiled', f'-DSMSRECOMP_PGO_PROFILE={profile.as_posix()}', '-DSMSRECOMP_PGO_STRICT=ON')
        sizes = plain.stat().st_size, profiled.stat().st_size
        if unproven := pgo_common.not_applied(plain, profiled):
            raise SystemExit(f'{source.name}: {unproven}')
        first, second = run(plain, base / 'run-plain'), run(profiled, base / 'run-profiled')
        failed += first != second
        print(f'{source.name}: {"IDENTICAL" if first == second else "DIFFERENT " + str([k for k in first if first[k] != second[k]])}'
              f' (interpreter fallback {first["interpreter fallback"]}; executables {sizes[0]} and {sizes[1]} bytes)', flush=True)
    return int(bool(failed))


if __name__ == '__main__':
    if len(sys.argv) < 4 or sys.argv[1] not in ('record', 'check'):
        raise SystemExit(__doc__)
    folder = Path(sys.argv[2]).resolve()
    sources, weights = map(list, zip(*map(weighted, sys.argv[3:])))
    sys.exit((record(folder, sources, weights) if sys.argv[1] == 'record' else check(folder, sources)) or 0)
