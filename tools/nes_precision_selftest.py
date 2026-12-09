"""Precision mode of the NES host (G10): the switch of rrhk_nes.c on the machine, with authored cartridges and, when given, real ones.

    python -B tools/nes_precision_selftest.py [--engine DIR] [--output DIR] [--rom NAME=PATH[:pal] ...] [--frames N]

The adapter's Precision row turns the host's --exact on or off in the middle of a game by the machine's own in-process snapshot (saved,
the flag flipped, loaded again). This builds the machine as a game does, plays a cartridge on the interpreter with a fixed input in
five plans (the normal paths all along, --exact all along, and three runs that switch in the middle, one of them at the very first
frame as the host does when the game's settings say ON) and requires, frame by frame, the same machine digest and the same sound in
all of them. A switch that does not take effect is caught by a second requirement: after a switch to exact the deferred PPU clock
must be off, and after a switch back it must be what the normal paths have. A mutant of the switch (the flag flips, the snapshot is
not loaded back) has to fail that requirement, or the check could not tell. No ROM: authored cartridges; a real one only by --rom
(its bytes are never printed). The engine is the pinned nesrecomp of `.deps` (read only). Nothing is written outside --output
(default .build/nes-precision-selftest).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

AUTHORED = (0, 1, 2, 4, 69, 85)
LAZY_AUTHORED = (0, 1, 2, 4)    # boards whose PPU clock is deferred in this engine: the positive control of "the switch took effect"


def plans(frames: int) -> dict[str, str]:
    a, b = frames // 4, frames // 2
    return {'normal': f'f{frames}', 'exact': f'E{frames}',
            'switch': f'f{a},e{b},f{frames - a - b}',
            'switch-first': f'e{b},f{frames - b}',
            'from-exact': f'E{a},f{b},e{frames - a - b}'}


def build(project: Path, engine: Path) -> tuple[Path, Path]:
    from retrorecomp.core import run, toolchain
    from retrorecomp.nes_machine import prepare_machine
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args
    cmake, generator = toolchain()
    machine = prepare_machine(project, engine)
    (project / 'retro_nes_config.h').write_text('#define RR_NES_ROM_SHA "' + '0' * 64 + '"\n')
    native = (ROOT / 'native').as_posix()
    text = [
        'cmake_minimum_required(VERSION 3.20)', 'project(NesPrecisionChecks C)',
        f'include("{machine.as_posix()}/cyc.cmake")',
        'list(REMOVE_ITEM NESRECOMP_CYC_SOURCES "${NESRECOMP_CYC_DIR}/cyc_host.c")']
    for name, pal, extra in (('precision0', 0, ''), ('precision1', 1, ''), ('mutant0', 0, ' RR_PRECISION_MUTANT=1')):
        text += [
            f'add_executable({name} ${{NESRECOMP_CYC_SOURCES}} "{(ROOT / "tools/nes_precision_checks.c").as_posix()}" "{native}/platform_io.c")',
            f'target_include_directories({name} PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} "{native}" "{project.as_posix()}")',
            f'target_compile_definitions({name} PRIVATE _CRT_SECURE_NO_WARNINGS RR_NES_PAL={pal} RR_NES_ZAPPER=0{extra})',
            f'target_link_libraries({name} PRIVATE ${{NESRECOMP_CYC_LIBRARIES}})']
    (project / 'CMakeLists.txt').write_text('\n'.join(text) + '\n')
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log')
    return build_executable(project / 'build', 'precision0'), build_executable(project / 'build', 'precision1')


def play(exe: Path, cartridge: str, plan: str) -> dict:
    from retrorecomp.core import run
    return json.loads(run([exe, cartridge, plan]))


def expected_modes(plan: str) -> list[int]:
    return [1 if part[0] in 'eE' else 0 for part in plan.split(',')]


def requirements(name: str, plan: str, row: dict, base: dict, lazy_fast: int) -> list[str]:
    """What a run owes: the baseline's frames and sound, the exact flag of each segment, and the PPU clock that goes with it."""
    problems = []
    for key in ('digests', 'audio', 'hw', 'mem'):
        if row[key] != base[key]:
            at = next((i // 16 for i in range(0, len(row[key]), 16) if row[key][i:i + 16] != base[key][i:i + 16]), None) if key in ('digests', 'audio') else None
            problems.append(f'{name}: {key} differs from the normal run' + (f' from frame {at}' if at is not None else ''))
    if row['exact'] != expected_modes(plan):
        problems.append(f'{name}: the exact flag per segment is {row["exact"]}, wanted {expected_modes(plan)}')
    for exact, lazy in zip(row['exact'], row['lazy']):
        if exact and lazy:
            problems.append(f'{name}: the deferred PPU clock still runs after a switch to exact')
        if not exact and lazy != lazy_fast:
            problems.append(f'{name}: the deferred PPU clock is {lazy} after a switch back to the normal paths (normal run: {lazy_fast})')
    return problems


def check_cartridge(exe: Path, cartridge: str, frames: int, rows: list, must_be_lazy: bool) -> list[str]:
    runs = {name: play(exe, cartridge, plan) for name, plan in plans(frames).items()}
    base = runs['normal']
    lazy_fast = base['lazy'][0]
    problems = []
    if must_be_lazy and not lazy_fast:
        problems.append(f'{cartridge}: the deferred PPU clock does not run on the normal paths: nothing would be proved')
    for name, row in runs.items():
        problems += requirements(f'{cartridge} {name}', plans(frames)[name], row, base, lazy_fast)
        rows.append({'cartridge': cartridge, 'plan': name, 'pal': row['pal'], 'frames': row['frames'], 'lazy': row['lazy'], 'exact': row['exact'],
                     'same_as_normal': all(row[key] == base[key] for key in ('digests', 'audio', 'hw', 'mem'))})
        print(json.dumps(rows[-1]), flush=True)
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--engine', type=Path, default=ROOT / '.deps' / 'nesrecomp')
    parser.add_argument('--output', type=Path, default=ROOT / '.build' / 'nes-precision-selftest')
    parser.add_argument('--rom', action='append', default=[], metavar='NAME=PATH[:pal]', help='a real cartridge (NTSC unless :pal), played on the interpreter')
    parser.add_argument('--frames', type=int, default=120, help='frames per authored cartridge (a real one plays 5 times as many)')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    ntsc, pal = build(args.output, args.engine)
    mutant = ntsc.with_name(ntsc.name.replace('precision0', 'mutant0'))
    rows, problems = [], []
    for exe in (ntsc, pal):
        for mapper in AUTHORED:
            problems += check_cartridge(exe, str(mapper), args.frames, rows, mapper in LAZY_AUTHORED)
    for item in args.rom:
        name, _, path = item.partition('=')
        is_pal = path.endswith(':pal')
        path = path[:-4] if is_pal else path
        if not Path(path).is_file():
            print(f'{name}: {path} not found: skipped')
            continue
        problems += check_cartridge(pal if is_pal else ntsc, path, args.frames * 5, rows, False)
    # The positive control: the mutant switches the flag without setting the machine up again; the requirement must see it.
    row = play(mutant, '0', f'f{args.frames // 2},e{args.frames // 2}')
    caught = requirements('mutant', f'f{args.frames // 2},e{args.frames // 2}', row, play(ntsc, '0', f'f{args.frames}'), 1)
    print(json.dumps({'mutant': 'flag flipped, snapshot not loaded back', 'caught': bool(caught), 'what': caught[:2]}), flush=True)
    if not any('deferred PPU clock still runs' in problem for problem in caught):
        problems.append('the mutant (flag flipped, snapshot not loaded back) was not caught: the check cannot tell a switch that took effect')
    (args.output / 'results.json').write_text(json.dumps({'runs': rows, 'problems': problems}, indent=2) + '\n')
    for problem in problems:
        print('FAIL', problem)
    print('nes_precision_selftest:', 'FAILED' if problems else 'passed', f'({len(rows)} runs)')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
