"""A receipt of the previous release takes the quick upgrade when its game stamp is listed, whatever keys the request gained
since (freshness.GAME_KEYS_ADDED). Proved against the REAL earlier releases, not a synthetic request: the tree of each tag is
taken with `git archive`, and that tree's own code computes its game stamp and the game part of its request; the running
tree then lists that stamp and must accept the receipt, and must refuse it when the stamp is not listed.

Without the record of added keys, the stamp-isolation work (stamp algorithm v3) would have reconverted every export in full
at the next release: its requests carry `scan_budget` and `judge`, which no receipt of 1.11.2 has. A new game-part key that is
not recorded makes this test fail.
"""
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
# One machine per family the request code branches on, that needs no firmware or disk to name its request.
SAMPLES = ('sms', 'gg', 'gb', 'gbc', 'nes', 'md', 'snes', 'pce', 'gba', 'msx', 'sg1000', 'coleco', 'zxs', 'cpc', 'ng', 'cps1')
# The settings the batch hands the request (defaults, and an extended scan whose budget differs).
OPTION_SETS = ({'use_cover': False, 'passes': 3, 'frames': 1200, 'language': 'en'},
               {'use_cover': False, 'passes': 3, 'frames': 1200, 'language': 'en', 'scan_level': 'extended'})

# Run in a fresh process with a tree's own code (argv: tree, scratch, json legacy table or ''): its game stamps and request parts.
PROBE = r'''
import json, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
tree, scratch, legacy, samples, option_sets = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4]), json.loads(sys.argv[5])
sys.path.insert(0, tree)
from retrorecomp import compilation_inputs, freshness
out = {}
table = json.loads(legacy) if legacy else None
for system in samples:
    if system not in compilation_inputs.SYSTEMS:
        continue
    item = SimpleNamespace(system=system, path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)
    entry = {'stamp': compilation_inputs.role_stamps(system)['game'], 'games': [], 'legacy_games': []}
    try:
        with patch('retrorecomp.neogeo.validate_bios', return_value={'sha256': 'b' * 64}), \
                patch('retrorecomp.paths.selected_bios_path', return_value=Path('neogeo.zip')), \
                patch('retrorecomp.neogeo_knowledge.library_root', return_value=Path(scratch)), \
                patch.dict(compilation_inputs.LEGACY_GAME_STAMPS, table or {}, clear=table is not None):
            for options in option_sets:
                parts = freshness.request_parts(item, dict(options))
                entry['games'].append(parts['game'])
                entry['legacy_games'].append(parts.get('legacy_games', []))
    except Exception as exc:
        entry = {'error': type(exc).__name__ + ': ' + str(exc)}
    out[system] = entry
print(json.dumps(out))
'''


def tree_of(tag: str, folder: Path):
    """The tree of a release tag, from this checkout's history; None when the tag is not there (a shallow CI clone)."""
    try:
        data = subprocess.run(['git', 'archive', '--format=tar', tag], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(folder, filter='data')
    return folder


def probe(tree: Path, scratch: Path, legacy=None) -> dict:
    env = {**os.environ, 'RETRO_RECOMP_LIBRARY_DIR': str(scratch / 'library'),   # no shared hints: knowledge 'disabled'
           'RETRO_RECOMP_DATA_DIR': str(scratch / 'datas')}
    done = subprocess.run([sys.executable, '-B', '-c', PROBE, str(tree), str(scratch), json.dumps(legacy) if legacy is not None else '',
                           json.dumps(SAMPLES), json.dumps(OPTION_SETS)],
                          cwd=tree, env=env, capture_output=True, text=True, check=True, timeout=600)
    return json.loads(done.stdout.strip().splitlines()[-1])


class RealPreviousReleaseTests(unittest.TestCase):
    """The receipts the real releases 1.12.0 (listed by this tree) and 1.11.2 (the first with added keys) wrote, against the running tree."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.scratch = Path(cls.folder.name)
        cls.old = {}
        for tag in ('v1.12.0', 'v1.11.2'):
            tree = tree_of(tag, cls.scratch / tag)
            if tree is not None:
                cls.old[tag] = probe(tree, cls.scratch / (tag + '-work'))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def requests(self, tag):
        if tag not in self.old:
            self.skipTest(f'{tag} is not in this checkout')
        return {system: entry for system, entry in self.old[tag].items() if 'error' not in entry}

    def current(self, legacy):
        return probe(ROOT, self.scratch / 'now', legacy)

    def test_a_listed_game_stamp_of_1_12_0_or_1_11_2_takes_the_quick_upgrade_and_an_unlisted_one_does_not(self):
        for tag in ('v1.12.0', 'v1.11.2'):
            self.listed_or_not(tag)

    def listed_or_not(self, tag):
        old = self.requests(tag)
        self.assertGreaterEqual(set(old), {'sms', 'gb', 'nes', 'md', 'snes', 'pce', 'msx', 'ng'})
        listed = self.current({system: [entry['stamp']] for system, entry in old.items()})
        unlisted = self.current({})          # an empty table: nothing listed
        for system, entry in old.items():
            with self.subTest(tag=tag, system=system):
                for index, game in enumerate(entry['games']):
                    now = listed[system]
                    # The running release's own comparison stays strict: today's game part is another one.
                    self.assertNotEqual(game, now['games'][index])
                    self.assertIn(game, now['legacy_games'][index], f'a receipt of {tag} would convert in full')
                    self.assertNotIn(game, unlisted[system]['legacy_games'][index])

    def test_the_listed_stamps_of_1_12_0_still_match_its_receipts(self):
        # The table of this tree lists 1.12.0 (Windows, then Linux): when this interpreter computes one of the listed stamps, the
        # receipt that release wrote is accepted with the tree's own table, not a patched one.
        from retrorecomp import compilation_inputs
        old = self.requests('v1.12.0')
        now = self.current(None)
        checked = 0
        for system, entry in old.items():
            if entry['stamp'] not in compilation_inputs.legacy_game_stamps(system):
                continue                     # another Python than the one that recorded the table: its bytecode differs
            checked += 1
            with self.subTest(system=system):
                for index, game in enumerate(entry['games']):
                    self.assertIn(game, now[system]['legacy_games'][index])
        if not checked:
            self.skipTest('this interpreter computes none of the 1.12.0 stamps the table records')

    def test_the_receipt_of_1_12_0_is_upgraded_by_the_batch_rule(self):
        # The decision itself (freshness.upgradable) on a receipt carrying the game part the real 1.12.0 wrote.
        from retrorecomp import compilation_inputs, freshness
        old = self.requests('v1.12.0')
        for system in ('sms', 'md', 'gb'):
            entry = old[system]
            item = SimpleNamespace(system=system, path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)
            with self.subTest(system=system), tempfile.TemporaryDirectory() as folder, \
                    patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.scratch / 'library')}), \
                    patch('retrorecomp.freshness._no_new_hints', return_value=True):
                target = Path(folder) / 'Game'
                target.write_bytes(b'export written by 1.12.0')
                report = {'version': '1.12.0', 'rom': {'sha256': item.sha256}, 'executable': target.name,
                          'native_validation': {'passed': True},
                          'export_receipt': {'schema': 3, 'request': 'request-1.12.0', 'game': entry['games'][0],
                                             'host': 'host-1.12.0', 'sha256': freshness.digest(target)}}
                path = Path(folder) / 'conversion-report.json'
                path.write_text(json.dumps(report), encoding='utf-8')
                with patch.dict(compilation_inputs.LEGACY_GAME_STAMPS, {system: (entry['stamp'],)}):
                    parts = freshness.request_parts(item, dict(OPTION_SETS[0]))
                    self.assertIsNone(freshness.current(item, target, path, parts['request'], print))
                    previous = freshness.upgradable(item, target, path, parts, print)
                    self.assertIsNotNone(previous, 'the listed 1.12.0 receipt must take the quick upgrade')
                    self.assertEqual(freshness.upgrade_record(previous)['from_release'], '1.12.0')
                with patch.dict(compilation_inputs.LEGACY_GAME_STAMPS, {}, clear=True):
                    parts = freshness.request_parts(item, dict(OPTION_SETS[0]))
                    self.assertIsNone(freshness.upgradable(item, target, path, parts, print), 'unlisted: a full conversion')


# The game-part keys the real 1.11.2 wrote for the sample machines and option sets above (read from `git archive v1.11.2` with that
# tree's own request_parts, 1 December 2026). Kept here so that the check below needs no tag: a key today's request writes that
# is neither in this list nor recorded in freshness.GAME_KEYS_ADDED breaks the legacy comparison. When LEGACY_GAME_STAMPS moves
# to a newer release, record that release's keys here in the same way.
KEYS_WRITTEN_BY_1_11_2 = frozenset(('bios', 'coleco_bios', 'engine', 'frames', 'knowledge', 'msx_bios', 'passes', 'rom',
                                    'scan_level', 'system', 'target', 'zx_rom'))
# The same for 1.12.0 (git archive v1.12.0, 1 December 2026), the release LEGACY_GAME_STAMPS lists in 1.12.1: it writes the keys
# recorded as added after 1.11.2 too.
KEYS_WRITTEN_BY_1_12_0 = KEYS_WRITTEN_BY_1_11_2 | frozenset(('judge', 'scan_budget'))


class AddedKeyTests(unittest.TestCase):
    def test_every_game_key_of_today_was_written_by_1_12_0_or_is_recorded_as_added(self):
        from retrorecomp import freshness
        written = []
        real = freshness._hash

        def capture(settings):
            written.append(dict(settings))
            return real(settings)

        keys = set()
        with tempfile.TemporaryDirectory() as scratch:
            # A game a per-game table names: its request holds `rows`, which no game without a file or a row can show.
            row_game = Path(scratch) / 'Gangster Town (USA).sms'
            row_game.write_bytes(bytes(0x8000))
            for system, path in (*((system, Path('game.bin')) for system in SAMPLES), ('sms', row_game)):
                item = SimpleNamespace(system=system, path=path, sha256='e' * 64, title='Game', cover=None)
                for options in OPTION_SETS:
                    written.clear()
                    with patch.object(freshness, '_hash', side_effect=capture),                             patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(Path(scratch) / 'library')}),                             patch('retrorecomp.neogeo.validate_bios', return_value={'sha256': 'b' * 64}),                             patch('retrorecomp.paths.selected_bios_path', return_value=Path('neogeo.zip')),                             patch('retrorecomp.neogeo_knowledge.library_root', return_value=Path(scratch)):
                        freshness.request_parts(item, dict(options))
                    keys |= set(written[1])          # request, then the game part
                    if path == row_game:
                        self.assertIn('gun', written[1]['rows'])
        self.assertEqual(keys - KEYS_WRITTEN_BY_1_12_0 - set(freshness.GAME_KEYS_ADDED), set(),
                         'a new game-part key: record it in freshness.GAME_KEYS_ADDED with the release before it')
        self.assertTrue(set(freshness.GAME_KEYS_ADDED) <= keys)

    def test_raising_the_judge_revision_overturns_the_older_receipts_too(self):
        from retrorecomp import freshness
        game = {'rom': 'e' * 64, 'judge': freshness.JUDGE_REVISION, 'scan_budget': {'long_routes': 0}}
        self.assertEqual(len(freshness.legacy_shapes(game)), 2)
        self.assertEqual(freshness.legacy_shapes({**game, 'judge': freshness.JUDGE_REVISION + 1}),
                         [{**game, 'judge': freshness.JUDGE_REVISION + 1}])

    def test_every_added_key_names_a_released_version(self):
        from retrorecomp import __version__, freshness
        for key, (since, _implied) in freshness.GAME_KEYS_ADDED.items():
            self.assertLessEqual(freshness._release(since), freshness._release(__version__), key)


if __name__ == '__main__':
    unittest.main()
