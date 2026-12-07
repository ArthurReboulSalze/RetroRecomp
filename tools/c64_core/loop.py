"""Stage 1b of the Commodore 64: the inverted loop (B) against the core's own loop (A), in one executable, one run at a time, below normal priority.

    python -B tools/c64_core/loop.py --gate <c64_gate.exe> --roms <folder> --library <folder> --out <folder>
                                     --test t0|t1|t2|t3|t4|t5|controls|cost [--only TEXT] [--frames N] [--reference <folder>]

t0        the original loop with the host in the end-of-frame hook reproduces 1a's recorded hashes (--reference: 1a's full/ folder)
t1, t2    A and B, every frame: picture, samples, state hashes; one leg drawn, one leg with 7 frames of 8 not drawn; PAL (t1), NTSC (t2)
t3        states saved in the hook by one loop, resumed by the other, against the undisturbed run; and a save and load every frame
t4        an authored program that runs a JAM opcode every few cycles: A and B equal, jams seen in a frame's last cycle and in a tail
t5        drive 8 switched off and on, drive 9 connected, at frame ends: A and B equal
controls  one rule broken on purpose per family: each must differ from A, or the gate proves nothing
cost      the frame cost of A and B (an indication only, busy PC)

The tail (how far B runs past a frame's end to the next instruction boundary) fails the gate when it reaches one line. Disks are read in
place and never written; ROMs are found by SHA-1. Pictures, traces and results stay in --out (private)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate as one                                                      # noqa: E402  (1a's driver: ROMs, routes, run)

LINE = {'pal': 63, 'ntsc': 65}
# Authored test programs typed at READY, a few bytes poked at $C000 and started; no ROM byte in them.
JAMS = 'poke49152,2:poke49153,76:poke49154,0:poke49155,192:sys49152;'                         # JAM, JMP $C000
SID = 'poke49152,141:poke49153,24:poke49154,212;poke49155,76:poke49156,0:poke49157,192;sys49152;'  # STA $D418, JMP $C000; lines under 80
THREE = ['Mayhem in Monsterland.d64', 'Maniac Mansion/Disk 1.d64', 'Turrican II - The Final Fight/Disk 1.d64']


def frames_of(name: str, default: int) -> int:
    return one.FRAMES.get(name, default)


def traced(arguments, name: str, folder: Path, label: str, *more) -> tuple[dict, list[str]]:
    trace = folder / f'{label}.trace'
    result = one.run(arguments.gate, arguments.found, arguments.library, name, folder, '--trace', trace, *more)
    lines = trace.read_text().splitlines() if trace.exists() else []
    return result, lines


def first_difference(a: list[str], b: list[str]) -> str:
    for number, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f'frame {number + 1}'
    return 'all' if len(a) == len(b) and a else f'lengths {len(a)} and {len(b)}'


def pair(arguments, name: str, folder: Path, label: str, *more) -> dict:
    a, ta = traced(arguments, name, folder, f'{label}-A', '--loop', 'original', '--state-hash', *more)
    b, tb = traced(arguments, name, folder, f'{label}-B', '--loop', 'inverted', '--state-hash', *more)
    return {'frames': first_difference(ta, tb), 'end': one.same(a, b), 'tail_max': b.get('tail_max'), 'tail_mean': b.get('tail_mean'),
            'jams': b.get('jams'), 'jams_in_last_cycle': b.get('jams_in_last_cycle'), 'jams_in_tail': b.get('jams_in_tail'),
            'seconds': [a.get('seconds'), b.get('seconds')]}


def disks(arguments, names: list[str]) -> list[str]:
    return [n for n in names if arguments.only.lower() in n.lower()]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('gate', 'roms', 'library', 'out'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--test', required=True, choices=('t0', 't1', 't2', 't3', 't4', 't5', 'controls', 'cost'))
    parser.add_argument('--only', default='')
    parser.add_argument('--frames', type=int, default=12000)
    parser.add_argument('--reference', type=Path)
    arguments = parser.parse_args()
    arguments.out.mkdir(parents=True, exist_ok=True)
    arguments.found = one.find_roms(arguments.roms, arguments.out)
    results, failed = {}, []

    def record(key: str, value: dict, good: bool) -> None:
        results[key] = value
        if not good:
            failed.append(key)
        print(key, json.dumps(value), flush=True)

    if arguments.test == 't0':
        for name in disks(arguments, THREE):
            folder = arguments.out / 't0' / name.replace('/', ' - ').removesuffix('.d64')
            now = one.run(arguments.gate, arguments.found, arguments.library, name, folder, '--frames', frames_of(name, arguments.frames))
            before = json.loads((arguments.reference / name.replace('/', ' - ').removesuffix('.d64') / 'full.json').read_text())['plain']
            verdict = one.same(before, now)
            record(name, {'against_1a': verdict}, verdict == 'all')

    elif arguments.test in ('t1', 't2'):
        ntsc = arguments.test == 't2'
        names = disks(arguments, ['Pitstop II.d64', 'Mayhem in Monsterland.d64'] if ntsc else one.PANEL)
        for name in names:
            folder = arguments.out / arguments.test / name.replace('/', ' - ').removesuffix('.d64')
            frames = 6000 if ntsc else frames_of(name, arguments.frames)
            extra = ['--ntsc'] if ntsc else []
            for leg, more in (('drawn', []), ('undrawn', ['--headless-every', '8'])):
                value = pair(arguments, name, folder, leg, '--frames', frames, *extra, *more)
                limit = LINE['ntsc' if ntsc else 'pal']
                record(f'{name} {leg}', value, value['frames'] == 'all' and value['end'] == 'all' and (value['tail_max'] or 0) < limit)

    elif arguments.test == 't3':
        for name in disks(arguments, THREE):
            folder = arguments.out / 't3' / name.replace('/', ' - ').removesuffix('.d64')
            frames = frames_of(name, arguments.frames)
            plain = one.run(arguments.gate, arguments.found, arguments.library, name, folder, '--frames', frames, '--loop', 'original')
            points = sorted({one.first_load(plain), one.middle_of_a_load(plain)[0]})
            for at in points:
                for saver, resumer in (('original', 'inverted'), ('inverted', 'original')):
                    one.run(arguments.gate, arguments.found, arguments.library, name, folder, '--frames', at, '--save-at', at, '--loop', saver)
                    state = folder / f'state-{at}-{saver}.bin'
                    (folder / 'state.bin').replace(state)
                    resumed = one.run(arguments.gate, arguments.found, arguments.library, name, folder, '--frames', frames,
                                      '--resume', state, '--loop', resumer)
                    verdict = one.same(plain, resumed)
                    record(f'{name} saved by {saver} at {at}, resumed by {resumer}', {'verdict': verdict}, verdict == 'all')
            for loop in ('original', 'inverted'):
                every = one.run(arguments.gate, arguments.found, arguments.library, name, folder, '--frames', frames, '--loop', loop,
                                '--reload-every', 1)
                verdict = one.same(plain, every)
                record(f'{name} {loop}, a state saved in the hook and loaded back after every frame', {'verdict': verdict}, verdict == 'all')

    elif arguments.test == 't4':
        name = 'Mayhem in Monsterland.d64'                                  # only inserted; the program is typed
        value = pair(arguments, name, arguments.out / 't4', 'jams', '--frames', 1400, '--type', JAMS, '--no-keys')
        record('jams', value, value['frames'] == 'all' and value['end'] == 'all' and value['jams_in_last_cycle'] and value['jams_in_tail'])

    elif arguments.test == 't5':
        name = 'Mayhem in Monsterland.d64'
        value = pair(arguments, name, arguments.out / 't5', 'drives', '--frames', 4000, '--drive-off-at', 2000, '--drive-on-at', 2100,
                     '--drive9-at', 2200)
        record('drives', value, value['frames'] == 'all' and value['end'] == 'all')

    elif arguments.test == 'controls':
        name = 'Mayhem in Monsterland.d64'
        folder = arguments.out / 'controls'
        _, base = traced(arguments, name, folder, 'A', '--frames', 3000, '--loop', 'original', '--state-hash')
        _, broken = traced(arguments, name, folder, 'cpu-first', '--frames', 3000, '--loop', 'inverted', '--state-hash', '--control', 'cpu-first')
        verdict = first_difference(base, broken)
        record('control cpu-first (the CPU before the clock, events and VIC)', {'differs_at': verdict}, verdict != 'all')
        # Not a control, a finding: the serial bus takes a write one cycle later through an event (SerialPort::setNeedsUpdate,
        # SLOT_SER), so the order of the CPU and the drive inside one cycle cannot be seen. Reported, not gated.
        _, broken = traced(arguments, name, folder, 'drive-first', '--frames', 3000, '--loop', 'inverted', '--state-hash', '--control', 'drive-first')
        results['drive-first (information)'] = {'differs_at': first_difference(base, broken)}
        print('drive-first (information)', results['drive-first (information)'], flush=True)
        # A host write moved from the hook to the yield: the drives switched by T5 (a key pressed a few cycles late in the vertical blank
        # changes nothing a program can see, so it would not make a control).
        switches = ('--drive-off-at', 2000, '--drive-on-at', 2100, '--drive9-at', 2200)
        _, base5 = traced(arguments, name, folder, 'A-drives', '--frames', 2400, '--loop', 'original', '--state-hash', *switches)
        _, broken = traced(arguments, name, folder, 'late-input', '--frames', 2400, '--loop', 'inverted', '--state-hash', '--control', 'late-input', *switches)
        verdict = first_difference(base5, broken)
        record('control late-input', {'differs_at': verdict}, verdict != 'all')
        _, sid = traced(arguments, name, folder, 'sid-A', '--frames', 1500, '--loop', 'original', '--type', SID, '--no-keys')
        _, hook = traced(arguments, name, folder, 'sid-B-hook', '--frames', 1500, '--loop', 'inverted', '--type', SID, '--no-keys',
                         '--reload-every', 1)
        verdict = first_difference(sid, hook)
        record('SID program, B saving in the hook and loading back every frame (must be equal)', {'verdict': verdict}, verdict == 'all')
        _, yielded = traced(arguments, name, folder, 'sid-B-yield', '--frames', 1500, '--loop', 'inverted', '--type', SID, '--no-keys',
                            '--reload-every', 1, '--control', 'yield-save')
        verdict = first_difference(sid, yielded)
        record('control yield-save (SID program)', {'differs_at': verdict}, verdict != 'all')

    elif arguments.test == 'cost':
        name = 'Mayhem in Monsterland.d64'
        for loop in ('original', 'inverted', 'original', 'inverted'):
            result = one.run(arguments.gate, arguments.found, arguments.library, name, arguments.out / 'cost', '--frames', 7000,
                             '--cost', 2800, '--loop', loop)
            print(loop, json.dumps(result.get('cost')), flush=True)
            results.setdefault(loop, []).append(result.get('cost'))

    (arguments.out / f'{arguments.test}-results.json').write_text(json.dumps(results, indent=1))
    print('FAILED: ' + ', '.join(failed) if failed else 'PASSED', flush=True)


if __name__ == '__main__':
    main()
