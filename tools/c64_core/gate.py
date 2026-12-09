"""Run the stage 1a gate of the Commodore 64 on a list of disks, one headless process at a time, below normal priority.

    python -B tools/c64_core/gate.py --gate <c64_gate.exe> --roms <folder> --library <folder> --out <folder> [--only TEXT] [--frames N]
                                     [--mode run|twice|state|full|cost] [--save-at N]

The disks are read in place and never written. The ROMs are found by SHA-1, not by name. A route is: LOAD of the first real program of
the directory, RUN when BASIC waits again, then Space, fire, N, fire and Return in turn. Pictures and results stay in --out (private).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROMS = {'kernal': '1d503e56df85a62fee696e7618dc5b4e781df1bb', 'basic': '79015323128650c742a3694c9429aa91f355905e',
        'char': 'adc7c31e18c7c7413d54802ef2f4193da14711aa', 'dos-low': '8e0547430135ba462525c224e76356bd3d430f11',
        'dos-high': 'f5d60777440829e46dc91285e662ba072acd2d8b'}
PANEL = ['Bombjack.d64', 'IK+.d64', 'Impossible Mission.d64', 'Pitstop II.d64', 'Turrican II - The Final Fight/Disk 1.d64',
         'Mayhem in Monsterland.d64', 'Maniac Mansion/Disk 1.d64', 'Elite.d64']
MULTI = ['Airborne Ranger.d64', 'Armalyte.d64', 'California Games.d64', 'Creatures.d64', "Flimbo's Quest.d64",
         'GI Joe - A Real American Hero.d64', 'Law Of The West.d64', 'Predator.d64', 'Winter Games.d64', 'Summer Games II/Disk 1.d64',
         'The Last Ninja/Disk 1.d64', 'The Last Ninja 2/Disk 1.d64', 'The Last Ninja 3/Disk 1.d64', 'Turrican/Disk 1.d64',
         'Turbo Charge/Disk 1.d64', 'Myth - History in the Making/Disk 1.d64', 'Project Firestart/Disk 1.d64', 'World Games/Disk 1.d64',
         'Skate Or Die/Disk 1.d64', 'The Castles Of Doctor Creep.d64', 'Archon.d64']
# What each crack's intro and menus ask, at frames counted from RUN (gate.cpp); a disk not listed gets the default cycle of keys.
# « diskN » puts in the N-th image of the same folder.
ROUTES = {
    'Bombjack.d64': '400 space,900 space,1400 stop,2200 t,2500 n,2700 n,2900 n,3400 l,5000 cycle', 'IK+.d64': '400 space,900 space,1400 stop,1800 cycle',
    'Pitstop II.d64': '400 space,1200 space,1800 stop,3600 fire2,4500 down2,4600 down2,4700 down2,4800 down2,5000 fire2,6500 cycle',
    'Impossible Mission.d64': '400 space,1500 space,2700 space,3500 t,3800 n,4000 n,4200 n,4400 n,4600 n,5200 l,6800 cycle',
    'Elite.d64': '2000 space,2600 n,2800 n,3000 8,3200 n,3400 n,3600 n,4600 n,4800 space,5600 f1,7000 cycle',
    'Turrican II - The Final Fight/Disk 1.d64': '500 disk2,1000 fire2,1200 space,4000 cycle',
    'Archon.d64': '700 space,1300 space,1900 space,2600 g,3000 g,3600 cycle',
    'Airborne Ranger.d64': '1000 stop,1600 cycle', 'Armalyte.d64': '1500 stop,2000 cycle', 'California Games.d64': '800 stop,1400 cycle',
    'Creatures.d64': '2200 down2,2300 down2,2400 down2,2500 fire2,2700 return,3600 cycle',
    "Flimbo's Quest.d64": '700 space,1500 n,1800 n,2100 n,2400 n,2700 n,3000 n,3900 cycle',
    'GI Joe - A Real American Hero.d64': '1000 stop,1500 cycle', 'Law Of The West.d64': '1200 stop,1800 cycle',
    'Predator.d64': '1800 down,1860 down,1920 down,1980 down,2040 down,2100 down,2200 return,3000 cycle',
    'The Last Ninja/Disk 1.d64': '1300 down2,1500 down2,1700 fire2,2500 cycle',
    'The Last Ninja 3/Disk 1.d64': '400 space,800 n,1300 n,1800 n,2300 n,2800 n,3300 n,9000 cycle',
    'Turrican/Disk 1.d64': '400 space,' + ','.join(f'{when} n' for when in range(3000, 6600, 300)) + ',7000 cycle',
    'Turbo Charge/Disk 1.d64': '400 space,900 space,1400 n,1800 n,2200 n,2600 n,3600 disk2,4300 cycle',
    'Myth - History in the Making/Disk 1.d64': '900 disk2,1500 space,2500 space,4200 down,4260 down,4320 down,4380 down,4440 down,4600 return,6000 cycle',
    'Project Firestart/Disk 1.d64': '1200 stop,1800 cycle', 'World Games/Disk 1.d64': '1000 stop,1600 cycle',
    'Skate Or Die/Disk 1.d64': '1000 f7,1600 cycle', 'The Castles Of Doctor Creep.d64': '1000 stop,1600 cycle',
}
FRAMES = {'The Last Ninja 3/Disk 1.d64': 18500, 'Turrican/Disk 1.d64': 14000, 'Archon.d64': 13000}        # longer loads or more questions
LOW = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def find_roms(folder: Path, work: Path) -> dict[str, Path]:
    by_hash = {hashlib.sha1(p.read_bytes()).hexdigest(): p for p in folder.iterdir() if p.is_file() and p.stat().st_size <= 65536}
    missing = [name for name, sha in ROMS.items() if sha not in by_hash]
    if missing:
        raise SystemExit(f'ROMs not found by their SHA-1: {missing}')
    found = {name: by_hash[sha] for name, sha in ROMS.items()}
    joined = work / 'dos-joined.bin'                                # the core takes one 16 KB drive ROM
    joined.write_bytes(found.pop('dos-low').read_bytes() + found.pop('dos-high').read_bytes())
    return {**found, 'dos': joined}


def first_program(image: bytes) -> tuple[str, str]:
    """What to type to load the first real program, and its name as read. « * » when the directory gives none."""
    track18 = sum(21 for _ in range(17)) * 256
    sector, seen = image[track18 + 1], set()
    while sector < 19 and sector not in seen:
        seen.add(sector)
        data = image[track18 + sector * 256:][:256]
        for entry in range(8):
            e = data[entry * 32:][:32]
            if e[2] & 0x87 == 0x82:
                raw = e[5:21].rstrip(b'\xa0')
                typed = ''.join(chr(c).lower() if chr(c).isalnum() and c < 128 or c in b" +-!#$%&'()/.;=<>@[]" else '?' for c in raw)
                return typed or '*', raw.decode('latin-1')
        if data[0] != 18:
            break
        sector = data[1]
    return '*', ''


def run(gate: Path, roms: dict[str, Path], library: Path, name: str, out: Path, *more) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    if '--shots' in more:
        for old in out.glob('shot-*.ppm'):
            old.unlink()
    disk = library / name
    typed, _ = first_program(disk.read_bytes())
    command = [str(gate), '--disk', str(disk), '--load', typed, '--out', str(out), *[str(m) for m in more]]
    if name in ROUTES:
        command += ['--route', ROUTES[name]]
        for number in (n for n in range(1, 5) if f'disk{n}' in ROUTES[name]):
            command += [f'--disk{number}', str(disk.with_name(f'Disk {number}.d64'))]
    for rom, path in roms.items():
        command += [f'--{rom}', str(path)]
    started = time.perf_counter()
    done = subprocess.run(command, capture_output=True, text=True, errors='replace', creationflags=LOW, timeout=1500)
    if done.returncode or not done.stdout.strip():
        return {'error': f'exit {done.returncode}: {done.stderr[-300:]}'}
    return {**json.loads(done.stdout.splitlines()[-1]), 'typed': typed, 'seconds': round(time.perf_counter() - started, 1)}


def first_load(result: dict) -> int:
    return 1200 if result.get('run_at', 0) > 1300 else 600


def middle_of_a_load(result: dict) -> tuple[int, str]:
    # « 9757 drive stopped after 5084 frames, ... »
    stops = [(int(e.split()[0]), int(e.split()[4])) for e in result.get('events', []) if 'drive stopped after' in e]
    later = [(end, length) for end, length in stops[1:] if length >= 60]
    return (later[-1][0] - later[-1][1] // 2, 'a later load') if later else (first_load(result), 'the first load')


def same(one: dict, other: dict) -> str:
    """« all », or what differs between two runs of the same route."""
    keys = ('picture', 'sound', 'samples', 'machine', 'ram', 'state', 'run_at', 'pc', 'jams')
    if 'error' in one or 'error' in other:
        return 'error: ' + str(one.get('error') or other.get('error'))
    return ', '.join(k for k in keys if one[k] != other[k]) or 'all'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('gate', 'roms', 'library', 'out'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--only', default='')
    parser.add_argument('--frames', type=int, default=9000)
    parser.add_argument('--mode', choices=('run', 'twice', 'state', 'full', 'cost'), default='run')
    parser.add_argument('--save-at', type=int, default=0)
    parser.add_argument('--list', choices=('panel', 'multi', 'all'), default='all')
    parser.add_argument('--extra', default='', help='more options for the gate, separated by spaces')
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    roms, results = find_roms(a.roms, a.out), {}
    disks = {'panel': PANEL, 'multi': MULTI, 'all': PANEL + MULTI}[a.list]
    for name in [d for d in disks if a.only.lower() in d.lower()]:
        folder = a.out / name.replace('/', ' - ').removesuffix('.d64')
        more = ['--frames', max(a.frames, FRAMES.get(name, 0)) if a.mode == 'full' else a.frames, *a.extra.split()]
        if a.mode == 'run':
            result = run(a.gate, roms, a.library, name, folder, *more, '--shots', 300)
        elif a.mode == 'cost':
            result = run(a.gate, roms, a.library, name, folder, *more, '--cost', a.save_at)
        elif a.mode == 'twice':
            first = run(a.gate, roms, a.library, name, folder, *more, '--shots', 300)
            second = run(a.gate, roms, a.library, name, folder, *more)
            result = {'same': same(first, second), 'first': first, 'second': second}
        elif a.mode == 'full':
            # Gates 1 to 3 in four runs: the route with its pictures; the same again, saving a state in the middle of the last load that
            # ended after RUN (else of the first load); another process resuming that state; a run that goes back in place there.
            plain = run(a.gate, roms, a.library, name, folder, *more, '--shots', 300)
            at, where = middle_of_a_load(plain)
            saver = run(a.gate, roms, a.library, name, folder, *more, '--save-at', at)
            resumed = run(a.gate, roms, a.library, name, folder, *more, '--resume', folder / 'state.bin')
            back = run(a.gate, roms, a.library, name, folder, *more, '--reload-at', at)
            result = {'same': {'again': same(plain, saver), 'resumed': same(plain, resumed), 'back': same(plain, back), 'at': at, 'in': where,
                               'saved_with': next((e for e in saver.get('events', []) if 'state saved' in e), saver.get('error')),
                               **{k: plain.get(k) for k in ('run_at', 'jams', 'at_ready', 'different_of_last_500', 'motor_periods', 'track_moves')}},
                      'plain': plain, 'saver': saver, 'resumed': resumed, 'back': back}
        else:
            # A state in the middle of the first load, and one in the middle of the last load that ended after RUN. For each: the run
            # that saves, another process that resumes the file, and a run that goes back in place, all against the undisturbed run.
            plain = run(a.gate, roms, a.library, name, folder, *more)
            points = [a.save_at] if a.save_at else sorted({first_load(plain), middle_of_a_load(plain)[0]})
            result = {'same': {}, 'plain': plain, 'points': {}}
            for at in points:
                saver = run(a.gate, roms, a.library, name, folder, *more, '--save-at', at)
                resumed = run(a.gate, roms, a.library, name, folder, *more, '--resume', folder / 'state.bin')
                back = run(a.gate, roms, a.library, name, folder, *more, '--reload-at', at)
                result['points'][at] = {'saver': saver, 'resumed': resumed, 'back': back}
                result['same'][at] = {'saved_with': next((e for e in saver.get('events', []) if 'state saved' in e), saver.get('error')),
                                      'saver': same(plain, saver), 'resumed': same(plain, resumed), 'back': same(plain, back)}
        results[name] = result
        (folder / f'{a.mode}.json').write_text(json.dumps(result, indent=1), encoding='utf-8')
        short = result if a.mode in ('run', 'cost') else result['same']
        print(name, json.dumps({k: v for k, v in short.items() if k not in ('events', 'picture', 'sound', 'machine', 'ram')} if a.mode == 'run' else short)[:900], flush=True)
    (a.out / f'{a.mode}-results.json').write_text(json.dumps(results, indent=1), encoding='utf-8')


if __name__ == '__main__':
    sys.exit(main())
