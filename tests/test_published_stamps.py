"""A published machine's stamps move only when the move is declared (Arthur, 2 and 7 December 2026).

The stamps of the tree are compared with those of the last release recorded in `assets/release-stamps.json`
(tools/release_stamps.py writes it at release time). Every (machine, role) that differs must be listed in
`tests/stamp_moves.json`, with the release that ships it, why, and where the change is told (docs/UPGRADES.md). A machine
the last release did not have is free. The file is the draft of the release's list of reconverted and upgraded machines
and of `LEGACY_GAME_STAMPS`; `tools/release_stamps.py --write` empties it when it records the release.

This replaces the lead's guard script (.build/stamp-guard/stamps.py, untracked, with 1.12.1 written in it).

The recorded stamps are those of the Windows converter (Python 3.14): a module is hashed by its compiled code, which another
Python version compiles differently, so the comparison runs on Windows with the Python the file names, and is skipped
elsewhere. tests/test_stamp_growth.py checks, on any platform, that adding a machine, a board or a set moves nobody.
"""
import json
import sys
import unittest
from pathlib import Path

from retrorecomp import compatibility
from retrorecomp import compilation_inputs as inputs

ROOT = Path(__file__).resolve().parents[1]
MOVES = ROOT / 'tests' / 'stamp_moves.json'


def declared() -> dict:
    return json.loads(MOVES.read_text(encoding='utf-8'))


def last_release() -> tuple[str, dict]:
    releases = compatibility.load(ROOT / compatibility.RESOURCE)
    version = list(releases)[-1]
    return version, releases[version]


def declared_moves(data: dict) -> set:
    return {(machine, role) for entry in data['moves'] for machine in entry['machines'] for role in entry['roles']}


class MovesFileTests(unittest.TestCase):
    def test_the_moves_file_has_its_shape(self):
        data = declared()
        self.assertEqual(data['schema'], 1)
        self.assertRegex(data['python'], r'^3\.\d+$')
        version, recorded = last_release()
        # Once a release is recorded, the moves since the one before it are shipped: the file starts again from it.
        self.assertEqual(data['since'], version, 'tools/release_stamps.py --write resets tests/stamp_moves.json')
        for entry in data['moves']:
            self.assertEqual(set(entry), {'release', 'machines', 'roles', 'why', 'change'})
            self.assertRegex(entry['release'], r'^\d+\.\d+\.\d+$')
            self.assertTrue(entry['machines'] and entry['roles'] and entry['why'].strip() and entry['change'].strip())
            self.assertLessEqual(set(entry['roles']), set(compatibility.ROLES))
            for machine in entry['machines']:
                # A machine, or a machine's stamp unit (machine/unit), that the last release had.
                self.assertIn(machine, recorded, 'a move is declared only for what was published')


@unittest.skipUnless(sys.platform == 'win32', 'the recorded stamps are those of the Windows converter')
class PublishedStampTests(unittest.TestCase):
    def setUp(self):
        self.data = declared()
        if '%d.%d' % sys.version_info[:2] != self.data['python']:
            self.skipTest('the recorded stamps were computed with Python ' + self.data['python'])
        self.version, self.recorded = last_release()
        self.now = {}
        for key in self.recorded:
            try:
                self.now[key] = inputs.role_stamps(*key.split('/', 1))
            except ValueError:
                pass        # a machine published whole that has stamp units now: every role of it moved

    def moved(self) -> set:
        return {(key, role) for key, stamps in self.recorded.items() for role in compatibility.ROLES
                if key not in self.now or self.now[key][role] != stamps.get(role)}

    def test_every_move_since_the_last_release_is_declared(self):
        undeclared = sorted(self.moved() - declared_moves(self.data))
        self.assertEqual(undeclared, [], f'stamps moved since {self.version} without a line in tests/stamp_moves.json '
                                         '(say which release ships the move and why, or keep the stamp)')

    def test_every_declared_move_happened(self):
        # A declared move that did not happen is a line of the release notes too many (a change reverted or moved away).
        stale = sorted(declared_moves(self.data) - self.moved())
        self.assertEqual(stale, [], 'declared in tests/stamp_moves.json, but the stamp is the published one')


if __name__ == '__main__':
    unittest.main()
