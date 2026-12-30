"""Our machine and each of its chips against vAmiga's, on random programs, scenes and blits (MIT). No ROM, no Kickstart, no game.

    python -B check/run.py --rr <Retro-Recomp source folder> [--scenes N] [--first N] [--blits N]

Uses Retro-Recomp's own pinned and adapted vAmiga and its compiler; everything is built in --work, nothing in the source folder.
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--rr', type=Path, required=True)
    parser.add_argument('--work', type=Path, default=HERE.parent / 'build' / 'check')
    parser.add_argument('--blits', type=int, default=50000, help='random blits of each kind: copies, fills, lines')
    parser.add_argument('--scenes', type=int, default=100, help='random scenes of each kind, a bit more than one frame each')
    parser.add_argument('--first', type=int, default=0, help='number of the first scene: another number, other scenes')
    arguments = parser.parse_args()
    work = arguments.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(arguments.rr.resolve()))
    from retrorecomp import amiga_vamiga
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args

    cmake, generator = toolchain()
    amiga_vamiga.ROOT = work
    core = amiga_vamiga.adapt(amiga_vamiga.source(), work / 'vamiga')
    folder = work / 'build'
    print('Building vAmiga and the checks (a few minutes the first time)...', flush=True)
    run([cmake, '-S', HERE, '-B', folder, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release',
         f'-DRR_VAMIGA_CORE={core.as_posix()}'], log=work / 'build.log', cwd=work)
    run([cmake, '--build', folder, '--parallel', build_jobs(), '--target', 'aga_alice', 'aga_lisa', 'aga_machine', 'machine', 'agnus', 'denise', 'paula', 'cia', 'cias', 'blitter', 'speed', 'vamiga_last_word'], log=work / 'build.log', timeout=7200, cwd=work)
    both = [str(arguments.scenes), str(arguments.first)]
    shown = ['one playfield', 'every mode', 'and sprites', 'and Copper colours', 'and Copper writes to every register', 'and CPU writes']
    # Kinds from 10 on are the same on the ECS, from 20 on the ECS at 60 Hz, from 30 on (the machine) the first Denise at 60 Hz;
    # in the checks of the Amiga 1200, from 10 on they are at 60 Hz.
    def models(names, *tens, ten_is='ECS: '):
        return [(f'{model}{name}', [str(ten + kind), *both]) for ten, model in ((0, ''), (10, ten_is), (20, 'ECS, 60 Hz: '), (30, '60 Hz: ')) if ten in tens
                for kind, name in enumerate(names)]

    groups = {
        'machine': models(['work in memory', 'and registers read on a screen', 'and the CIAs', 'and interrupts', 'and blits', 'everything',
                            'and any register at any moment, STOP, MOVEM', 'and the disk'], 0, 10, 20, 30)
        + [('with the CIAs\' clock late on our side, to see that the check notices', ['5', '20', '0', 'fault']),
           ('with a few dots of the screen changed on our side, to see that the check notices', ['1', '20', '0', 'dots'])],
        'aga_machine': models(['work in memory', 'and registers read on a screen', 'and the CIAs', 'and interrupts', 'and blits', 'everything', 'and any register at any moment, STOP, MOVEM', 'and the disk'], 0, 10,
                              ten_is='60 Hz: ')
        + [('with the CIAs\' clock late on our side, to see that the check notices', ['5', '20', '0', 'fault']),
           ('with a few dots of the screen changed on our side, to see that the check notices', ['1', '20', '0', 'dots'])],
        'aga_alice': models(['bitplanes', 'and sprites', 'and a Copper list', 'and Copper writes to the display registers', 'and blits', 'and CPU writes', 'bitplanes, and a program that goes to 50 or 60 Hz and back'], 0, 10, ten_is='60 Hz: ')
        + [('with a wrong DDFSTRT on our side, to see that the check notices', ['0', '20', '0', 'fault'])],
        'aga_lisa': models(shown, 0, 10, ten_is='60 Hz: ')
        + [('with a wrong scroll on our side, to see that the check notices', ['1', '20', '0', 'fault'])],
        'agnus': models(['bitplanes', 'and sprites', 'and a Copper list', 'and Copper writes to the display registers', 'and blits', 'and CPU writes'], 0, 10, 20)
        + [('with a wrong DDFSTRT on our side, to see that the check notices', ['0', '20', '0', 'fault'])],
        'denise': models(shown, 0, 10, 20)
        + [(f'collisions: {shown[kind]}', [str(kind), *both, 'collisions']) for kind in (1, 2)]
        + [('with a wrong scroll on our side, to see that the check notices', ['1', '20', '0', 'fault'])],
        'paula': [(name, [str(kind), *both]) for kind, name in enumerate(
            ['samples by DMA', 'and new samples, periods and volumes', 'words written by the CPU', 'channels that shape the next one', 'any register at any clock',
             'and a Copper list, blits and a screen'])]
        + [('with wrong periods on our side, to see that the check notices', ['0', '20', '0', 'fault'])],
        'cia': [(name, [str(kind), *both]) for kind, name in enumerate(
            ['steady timers', 'timers written while they run', 'and interrupts read and masked', 'the event counter and its alarm', 'bits on the serial line',
             'everything', 'the serial line both ways'])]
        + [('with a wrong timer value on our side, to see that the check notices', ['0', '20', '0', 'fault'])],
        'cias': [('both in the machine, with Agnus and Paula', ['0', *both]), ('the keyboard in use', ['1', *both]),
                 ('the keyboard from power on, four times', ['2', '4', str(arguments.first)]), ('joysticks, fire buttons, JOYTEST', ['3', *both]),
                 ('keys in the middle of an answer nobody asked for, ours like vAmiga', ['4', *both])]
        + [('with early line pulses on our side, to see that the check notices', ['0', '20', '0', 'fault'])],
    }
    titles = {'aga_machine': 'The whole Amiga 1200 with a 68EC020', 'aga_alice': 'Alice', 'aga_lisa': 'Lisa', 'machine': 'The whole machine with a 68000', 'cia': 'A CIA alone', 'cias': 'The CIAs and what is plugged into them'}
    failed = False
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        for name, checks in groups.items():
            program = str(build_executable(folder, name))
            print(f'{titles.get(name, name.capitalize())}, {arguments.scenes} random {"programs" if name == "machine" else "scenes"} of each kind:', flush=True)
            runs = pool.map(lambda check: subprocess.run([program, *check[1]], capture_output=True, text=True), checks)
            for (label, options), done in zip(checks, runs):
                planted = options[-1] in ('fault', 'dots')
                failed |= (done.returncode == 0) == planted
                print(f'- {label}\n' + (done.stdout.splitlines()[-1] + '\n' if planted and done.stdout else done.stdout) + done.stderr, end='', flush=True)
    print('The Blitter alone:', flush=True)
    blitter = subprocess.run([str(build_executable(folder, 'blitter')), str(arguments.blits)])
    print('vAmiga alone, the same fill at its three accuracy levels:', flush=True)
    subprocess.run([str(build_executable(folder, 'vamiga_last_word'))])
    subprocess.run([str(build_executable(folder, 'speed'))])
    failed |= blitter.returncode != 0
    print('Check FAILED: see the scenes above.' if failed else 'Check passed. This shows equality with vAmiga, not with the hardware.')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
