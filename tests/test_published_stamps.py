"""A published machine's stamps, and a published set's catalogue record, move only when the move is declared (Arthur, 2 and
7 December 2026).

The stamps of the tree are compared with those of the last release recorded in `assets/release-stamps.json`
(tools/release_stamps.py writes it at release time), and the catalogue record of each arcade set (`catalogue_record`, in
the request of its game) with those recorded beside it in `tests/published_sets.json`. Every (machine, role) and every set
that differs must be listed in `tests/stamp_moves.json`, with the release that ships it, why, and where the change is told
(docs/UPGRADES.md); a declared game move of a machine covers its sets. A machine or a set the last release did not have is
free. The file is the draft of the release's list of reconverted and upgraded machines and of `LEGACY_GAME_STAMPS`;
`tools/release_stamps.py --write` empties it when it records the release.

Where the comparison runs follows how the release computed its stamps (`compatibility.recorded_with`). A release of label
v4 (from 1.15.0) hashed each module's syntax tree, the same on Windows and Linux: compared on every platform. A release
of label v3 (up to 1.12.1) hashed bytecode, which only its own Python gives: when the tree's label is v3 too, compared on
Windows with that Python only (skipped elsewhere, failing on Windows with another Python); when the tree's label differs,
every stamp moved by construction and the comparison runs anywhere. The records of the sets are compared everywhere. tests/test_stamp_growth.py checks, on any
platform, that adding a machine, a board or a set moves nobody.
"""
import json
import sys
import unittest
from pathlib import Path

from retrorecomp import catalogue_record, compatibility
from retrorecomp import compilation_inputs as inputs

ROOT = Path(__file__).resolve().parents[1]
MOVES = ROOT / 'tests' / 'stamp_moves.json'
SETS = ROOT / 'tests' / 'published_sets.json'
# The last release recorded without per-set records: they begin with the release after it (1.15.0).
BEFORE_SET_RECORDS = '1.12.1'


def version_key(version: str) -> tuple:
    return tuple(int(part) for part in version.split('.'))


def declared() -> dict:
    return json.loads(MOVES.read_text(encoding='utf-8'))


def published_sets() -> dict:
    return json.loads(SETS.read_text(encoding='utf-8'))


def last_release() -> tuple[str, dict]:
    """The highest version recorded (not the file's last entry)."""
    releases = compatibility.load(ROOT / compatibility.RESOURCE)
    version = max(releases, key=version_key)
    return version, releases[version]


def declared_moves(data: dict) -> set:
    return {(machine, role) for entry in data['moves'] for machine in entry['machines'] for role in entry['roles']}


def declared_sets(data: dict) -> set:
    return {(machine, name) for entry in data['moves'] for machine, names in entry.get('sets', {}).items() for name in names}


class MovesFileTests(unittest.TestCase):
    def test_the_moves_file_has_its_shape(self):
        data = declared()
        self.assertEqual(set(data), {'schema', '_doc', 'since', 'moves'})
        self.assertEqual(data['schema'], 1)
        version, recorded = last_release()
        # Once a release is recorded, the moves since the one before it are shipped: the file starts again from it.
        self.assertEqual(data['since'], version, 'tools/release_stamps.py --write resets tests/stamp_moves.json')
        for entry in data['moves']:
            self.assertLessEqual(set(entry), {'release', 'machines', 'roles', 'why', 'change', 'sets'})
            self.assertRegex(entry['release'], r'^\d+\.\d+\.\d+$')
            self.assertTrue(entry['why'].strip() and entry['change'].strip())
            self.assertTrue(entry['machines'] and entry['roles'] or entry.get('sets'), entry)
            self.assertLessEqual(set(entry['roles']), set(compatibility.ROLES))
            for machine in entry['machines']:
                # A machine, or a machine's stamp unit (machine/unit), that the last release had.
                self.assertIn(machine, recorded, 'a move is declared only for what was published')

    def test_the_release_says_where_its_stamps_were_computed(self):
        version, _ = last_release()
        where = compatibility.recorded_with(version)
        self.assertEqual(set(where), {'platform', 'python', 'label'})
        self.assertRegex(where['python'], r'^3\.\d+$')


class PublishedStampTests(unittest.TestCase):
    def setUp(self):
        self.data = declared()
        self.version, self.recorded = last_release()
        where = compatibility.recorded_with(self.version)
        if where['label'] == 'v3' and inputs.STAMP_LABEL == 'v3':
            # Bytecode stamps compared with bytecode stamps: only the release's own platform and Python give them.
            if sys.platform != where['platform']:
                self.skipTest(f'the bytecode stamps (label v3) of {self.version} come from {where["platform"]} only')
            running = '%d.%d' % sys.version_info[:2]
            if running != where['python']:
                self.fail(f'the stamps of {self.version} were recorded with Python {where["python"]}, this is {running}: run '
                          'this test with that Python (the guard of the published stamps must not go silent)')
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


class PublishedSetTests(unittest.TestCase):
    """The catalogues are in no stamp (stamp_inputs.SLICED_FILES): a change that moves sets' records moves their games
    without moving a stamp, so the records are guarded here."""

    def setUp(self):
        self.data = declared()
        self.published = published_sets()
        self.assertEqual(self.published['schema'], 1)
        if self.published['release'] is None:
            self.assertLessEqual(version_key(self.data['since']), version_key(BEFORE_SET_RECORDS),
                                 'the release was recorded without its sets: run tools/release_stamps.py --write')
            self.skipTest(f'no per-set records before the release after {BEFORE_SET_RECORDS}')
        self.assertEqual(self.published['release'], self.data['since'])
        self.now = catalogue_record.published_records()

    def moved(self) -> set:
        return {(machine, name) for machine, sets in self.published['sets'].items() for name, stamp in sets.items()
                if self.now.get(machine, {}).get(name) != stamp}

    def test_every_moved_set_is_declared(self):
        covered = {machine for machine, role in declared_moves(self.data) if role == 'game'}
        undeclared = sorted(key for key in self.moved() - declared_sets(self.data) if key[0] not in covered)
        self.assertEqual(undeclared, [], f'catalogue records moved since {self.published["release"]} without a line in '
                                         'tests/stamp_moves.json (its `sets`, or the machine\'s game move)')

    def test_every_declared_set_moved(self):
        self.assertEqual(sorted(declared_sets(self.data) - self.moved()), [])



class SetGuardControlTests(unittest.TestCase):
    """The set guard sees a moved record (a positive control: the real file has no release recorded yet)."""

    def run_guard(self, published, moves):
        from unittest.mock import patch
        module = sys.modules[__name__]          # tests.test_published_stamps, or test_published_stamps under discover
        with patch.object(module, 'published_sets', lambda: published), patch.object(module, 'declared', lambda: moves):
            result = unittest.TestResult()
            unittest.defaultTestLoader.loadTestsFromTestCase(PublishedSetTests).run(result)
        return result

    def test_a_moved_set_must_be_declared(self):
        now = catalogue_record.published_records()
        moves = declared()
        name = sorted(now['konami'])[0]
        published = {'schema': 1, 'release': moves['since'], 'sets': {**now, 'konami': {**now['konami'], name: '0' * 64}}}
        result = self.run_guard(published, moves)
        self.assertEqual((len(result.failures), len(result.errors), len(result.skipped)), (1, 0, 0), result.failures)
        entry = {'release': '1.15.0', 'machines': [], 'roles': [], 'sets': {'konami': [name]}, 'why': 'a test', 'change': 'none'}
        result = self.run_guard(published, {**moves, 'moves': [*moves['moves'], entry]})
        self.assertTrue(result.wasSuccessful() and result.testsRun == 2 and not result.skipped, result.failures)


if __name__ == '__main__':
    unittest.main()
