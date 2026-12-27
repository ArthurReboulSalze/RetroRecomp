"""Record this release's role stamps, per console, in assets/release-stamps.json (retrorecomp/compatibility.py).

At release time, on the tree that is published:
    python -B tools/release_stamps.py --write    adds (or replaces) the entry of the running version
    python -B tools/release_stamps.py --check    fails when that entry is missing or differs from the tree
Both refuse while change notes wait in docs/upgrades/: tools/upgrade_notes.py --write joins them first.

The next releases read it to show an export of this release as compatible with them when its console's stamps did
not move, nor its per-game tables and catalogue (the digest recorded beside them). No ROM, no export is read.

--write also records each arcade set's catalogue record in tests/published_sets.json and starts tests/stamp_moves.json
again from the release it records (no move declared since it): tests/test_published_stamps.py compares the tree with the
last recorded release and fails on a move that file does not declare. It runs on Windows only, where the release stamps
are computed (with the Python it records beside them).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
MOVES = ROOT / 'tests' / 'stamp_moves.json'
SETS = ROOT / 'tests' / 'published_sets.json'
sys.path.insert(0, str(ROOT))

from retrorecomp import __version__  # noqa: E402
from retrorecomp.compatibility import RESOURCE, ROLES, load, record, rows_digest, released_keys  # noqa: E402
from retrorecomp.compilation_inputs import role_stamps  # noqa: E402
from retrorecomp.systems import system_ids  # noqa: E402
from tools import upgrade_notes  # noqa: E402


def tree_stamps() -> dict:
    """{key: {role: stamp, 'rows': digest}}: one key per machine, or one 'machine/unit' per stamp unit of a machine that has
    units, but none for a core that is developer only (`released_keys`); `rows` is the machine's digest of what converts a game
    again without moving a stamp (compatibility.py)."""
    return {key: {**{role: role_stamps(*key.split('/', 1))[role] for role in ROLES}, 'rows': rows_digest(system)}
            for system in sorted(system_ids()) for key in released_keys(system)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--write', action='store_true')
    action.add_argument('--check', action='store_true')
    parser.add_argument('--file', type=Path, default=ROOT / RESOURCE)
    options = parser.parse_args(argv)
    if options.write and sys.platform != 'win32':
        print('release stamps are recorded by the Windows converter: run --write on Windows')
        return 2
    # The release's own page says what it changes: neither recorded nor checked while a note of it waits.
    if options.file.resolve() == (ROOT / RESOURCE).resolve() and (notes := upgrade_notes.fragments()):
        print(f'{len(notes)} change notes are not in docs/UPGRADES.md yet: run tools/upgrade_notes.py --write')
        return 1
    stamps = tree_stamps()
    if options.check:
        recorded = load(options.file).get(__version__)
        if recorded != stamps:
            print(f'{options.file.name}: the stamps of {__version__} are '
                  + ('missing' if recorded is None else 'not those of this tree') + ' (run --write)')
            return 1
        print(f'{options.file.name}: {__version__} recorded for {len(stamps)} consoles')
        return 0
    from retrorecomp.compilation_inputs import STAMP_LABEL
    where = {'platform': sys.platform, 'python': '%d.%d' % sys.version_info[:2], 'label': STAMP_LABEL}
    data = record(options.file, __version__, stamps, where)
    options.file.write_bytes((json.dumps(data, indent=1, sort_keys=False) + '\n').encode('utf-8'))
    if options.file.resolve() == (ROOT / RESOURCE).resolve():
        from retrorecomp.catalogue_record import published_records
        SETS.write_bytes((json.dumps({'schema': 1, 'release': __version__, 'sets': published_records()}, indent=1,
                                     sort_keys=True) + '\n').encode('utf-8'))
    if options.file.resolve() == (ROOT / RESOURCE).resolve() and MOVES.is_file():
        moves = json.loads(MOVES.read_text(encoding='utf-8'))
        shipped = len(moves.get('moves', ()))
        MOVES.write_bytes((json.dumps({**moves, 'since': __version__, 'moves': []}, indent=1, ensure_ascii=False)
                           + '\n').encode('utf-8'))
        print(f'{MOVES.name}: {shipped} declared move(s) shipped, starts again from {__version__}')
    print(f'{options.file.name}: {__version__} recorded for {len(stamps)} consoles ({len(data["releases"])} releases)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
