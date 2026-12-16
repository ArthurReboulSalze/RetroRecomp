#!/usr/bin/env python3
"""Compare the box-art matching of an earlier revision with this tree's, offline: what a change to the matcher loses or gains.

    python -B tools/compare_cover_matching.py --base <revision> LIST [LIST ...]

A LIST is a libretro catalogue as Retro-Recomp caches it (BoxArt/<machine>/Downloaded/libretro-catalog.json): it names its
repository, and every machine that reads that repository is compared. Arcade boards: every set of their catalogue, as a
conversion looks its box up, and the boxes the earlier revision chose that this tree would drop from the saved choices.
Consoles: dumps named like every Nth box of the list, without the tags (--console-sample names each).

Nothing is downloaded. The exit code is 1 when a box found by the earlier revision is lost or dropped."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def matches(tree: Path, lists: dict[str, list[str]], sample: int, saved: dict) -> dict:
    """{'<machine> <set or dump>': box or None} with the matcher of `tree`; `saved` ({key: box}) asks it to judge boxes."""
    sys.path.insert(0, str(tree))
    from retrorecomp import artwork
    from retrorecomp.cover_titles import clean_title
    from retrorecomp.systems import ALL_PROFILES
    out, dropped = {}, []

    def choose(names, rom_name, title, system, extra=()):
        try:
            return artwork.choose_cover(names, rom_name, title, regional_fallback=True, system_id=system,
                                        extra_titles=extra)
        except artwork.ArtworkError:
            return None

    for profile in ALL_PROFILES:
        names = lists.get(artwork.REPOSITORIES.get(profile.id))
        if not names:
            continue
        system, catalogues = profile.id, profile.catalogues
        if not (catalogues and catalogues.arcadeitalia):
            step = max(1, len(names) // sample)
            for name in names[::step]:
                title = clean_title(Path(name).stem)
                out[f'{system} {title}'] = choose(names, title, title, system)
            continue
        games = json.loads((tree / catalogues.local_catalogue).read_text(encoding='utf-8'))['games']
        once, present = artwork._one_per_name(names), set(names)
        for game in games:
            rom_set, key = game['set'], f"{system} {game['set']}"
            path = Path(rom_set + '.zip')
            extra = artwork.profile_cover_titles(system, path)
            title = extra[0] if extra else game.get('title', rom_set)
            found = rom_set + '.png' if rom_set + '.png' in present else choose(once if extra else names, rom_set, title,
                                                                              system, extra)
            out[key] = found or artwork._exact_fallback(names, artwork.profile_cover_fallback_titles(system, path))
            judge = getattr(artwork, '_borrowed', None)
            if judge and saved.get(key) and judge({'source': 'libretro_cache', 'path': Path(saved[key])}, path, title,
                                                  system, extra):
                dropped.append(f'{key}: {saved[key]}')
    return {'boxes': out, 'dropped': dropped}


def run(tree: Path, lists: Path, sample: int, saved: dict, work: Path, name: str) -> dict:
    """`matches` in its own process: two revisions of one package cannot live in one."""
    request, answer = work / (name + '-request.json'), work / (name + '.json')
    request.write_text(json.dumps({'tree': str(tree), 'lists': str(lists), 'sample': sample, 'saved': saved,
                                   'answer': str(answer)}), encoding='utf-8')
    subprocess.run([sys.executable, '-B', '-P', str(Path(__file__).resolve()), '--worker', str(request)], check=True)
    return json.loads(answer.read_text(encoding='utf-8'))


def worker(request: Path) -> None:
    job = json.loads(request.read_text(encoding='utf-8'))
    lists = json.loads(Path(job['lists']).read_text(encoding='utf-8'))
    result = matches(Path(job['tree']), lists, job['sample'], job['saved'])
    Path(job['answer']).write_text(json.dumps(result), encoding='utf-8')


def main() -> int:
    if sys.argv[1:2] == ['--worker']:
        worker(Path(sys.argv[2]))
        return 0
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('lists', nargs='+', type=Path, metavar='LIST')
    parser.add_argument('--base', default='main', help='the revision to compare with (default: main)')
    parser.add_argument('--console-sample', type=int, default=300)
    args = parser.parse_args()
    lists: dict[str, list[str]] = {}
    for path in args.lists:
        record = json.loads(path.read_text(encoding='utf-8'))
        lists[record['repository']] = sorted(set(lists.get(record['repository'], [])) | set(record['names']))
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        base = work / 'base'
        archive = subprocess.run(['git', '-C', str(ROOT), 'archive', args.base, 'retrorecomp', 'assets'],
                                 check=True, capture_output=True).stdout
        with tarfile.open(fileobj=BytesIO(archive)) as tar:
            tar.extractall(base, filter='data')
        together = work / 'lists.json'
        together.write_text(json.dumps(lists), encoding='utf-8')
        before = run(base, together, args.console_sample, {}, work, 'before')['boxes']
        new = run(ROOT, together, args.console_sample, before, work, 'after')
    after, dropped = new['boxes'], new['dropped']
    lost = [k for k, box in before.items() if box and not after.get(k)]
    gained = [k for k, box in after.items() if box and not before.get(k)]
    changed = [k for k, box in before.items() if box and after.get(k) and after[k] != box]
    machines: dict[str, int] = {}
    for key in after:
        machines[key.split(' ', 1)[0]] = machines.get(key.split(' ', 1)[0], 0) + 1
    print(f'base {args.base}; {len(after)} lookups: ' + ', '.join(f'{m} {n}' for m, n in machines.items()))
    print(f"with a box: {sum(map(bool, before.values()))} before, {sum(map(bool, after.values()))} now")
    for label, keys in (('lost', lost), ('gained', gained), ('changed', changed)):
        print(f'{label}: {len(keys)}')
        for key in keys:
            print(f'  {key}: {before.get(key)} -> {after.get(key)}')
    print(f'saved boxes dropped: {len(dropped)}')
    for line in dropped:
        print('  ' + line)
    return 1 if lost or dropped else 0


if __name__ == '__main__':
    sys.exit(main())
