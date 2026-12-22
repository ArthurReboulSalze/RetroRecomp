"""A receipt of the previous release takes the quick upgrade when its game stamp is listed, whatever keys the request gained
since (freshness.GAME_KEYS_ADDED). Proved against the REAL earlier releases, not a synthetic request: the tree of each tag is
taken with `git archive`, and that tree's own code computes its game stamp and the game part of its request; the running
tree then lists that stamp and must accept the receipt, and must refuse it when the stamp is not listed.

Without the record of added keys, the stamp-isolation work (stamp algorithm v3) would have reconverted every export in full
at the next release: its requests carry `scan_budget` and `judge`, which no receipt of 1.11.2 has. A new game-part key that is
not recorded makes this test fail, and so does a key removed (freshness.GAME_KEYS_REMOVED): 1.15.2 first left `backend`, the
Master System / Game Gear build's mode, out of the other machines' requests, and every 1.15.1 export would have converted in full.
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
from importlib.util import find_spec
tree, scratch, legacy, samples, option_sets = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4]), json.loads(sys.argv[5])
stamps = json.loads(sys.argv[6])       # {system: game stamp} this tree is to compute, as if its game code were that release's
sys.path.insert(0, tree)
from retrorecomp import compilation_inputs, freshness
try:
    from retrorecomp import machine_cores        # 1.15.2: the batch names the request's core before it asks for the request
except ImportError:
    machine_cores = None
real_stamps = compilation_inputs.role_stamps
out = {}
table = json.loads(legacy) if legacy else None
# A set is identified by its file's name, a disk set of the X68000 stubbed: no sample needs a real file.
named = [patch('retrorecomp.x68000.machine', return_value=(None, SimpleNamespace(sha256='m' * 64)))]
named += [patch(f'retrorecomp.{module}.identify_set', side_effect=lambda path, *a, **k: {'set': Path(path).stem})
          for module in ('gx400', 'konami_sets', 'mitchell', 'sys24', 'sys32', 'xboard', 'yboard')
          if find_spec(f'retrorecomp.{module}')]        # an older release has fewer machines
for stub in named:
    stub.start()
for sample in samples:
    system, name = sample if isinstance(sample, list) else (sample, 'game.bin')
    key = system if name == 'game.bin' else f'{system}:{name}'
    if system not in compilation_inputs.SYSTEMS:
        continue
    item = SimpleNamespace(system=system, path=Path(name), sha256='e' * 64, title='Game', cover=None)
    entry = {'games': [], 'legacy_games': [], 'former_games': []}
    units = getattr(compilation_inputs, 'stamp_units', lambda name: ())(system)
    if not units or '' in units:        # a machine cut into units has no stamp of its own
        entry['stamp'] = compilation_inputs.role_stamps(system)['game']
    try:
        with patch('retrorecomp.neogeo.validate_bios', return_value={'sha256': 'b' * 64}), \
                patch('retrorecomp.paths.selected_bios_path', return_value=Path('neogeo.zip')), \
                patch('retrorecomp.neogeo_knowledge.library_root', return_value=Path(scratch)), \
                patch.dict(compilation_inputs.LEGACY_GAME_STAMPS, table or {}, clear=table is not None), \
                patch.dict(getattr(compilation_inputs, 'LEGACY_GAME_STAMPS_WINDOWS', {}), {}, clear=table is not None), \
                patch.object(compilation_inputs, 'role_stamps', lambda name, *unit: {
                    **real_stamps(name, *unit), **({'game': stamps[name]} if name in stamps else {})}):
            for options in option_sets:
                options = dict(options)
                if machine_cores:
                    machine_cores.resolve(system, options)
                written, real_hash = [], freshness._hash
                with patch.object(freshness, '_hash', lambda s: (written.append(dict(s)), real_hash(s))[1]):
                    parts = freshness.request_parts(item, options)
                entry['keys'] = sorted(set(entry.get('keys', written[1])) & set(written[1]))
                entry['games'].append(parts['game'])
                entry['legacy_games'].append(parts.get('legacy_games', []))
                entry['former_games'].append(parts.get('former_games', []))
    except Exception as exc:
        entry = {'error': type(exc).__name__ + ': ' + str(exc)}
    out[key] = entry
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


def probe(tree: Path, scratch: Path, legacy=None, samples=SAMPLES, option_sets=OPTION_SETS, stamps=None) -> dict:
    env = {**os.environ, 'RETRO_RECOMP_LIBRARY_DIR': str(scratch / 'library'),   # no shared hints: knowledge 'disabled'
           'RETRO_RECOMP_DATA_DIR': str(scratch / 'datas')}
    done = subprocess.run([sys.executable, '-B', '-c', PROBE, str(tree), str(scratch), json.dumps(legacy) if legacy is not None else '',
                           json.dumps(samples), json.dumps(option_sets), json.dumps(stamps or {})],
                          cwd=tree, env=env, capture_output=True, text=True, check=True, timeout=600)
    return json.loads(done.stdout.strip().splitlines()[-1])


class RealPreviousReleaseTests(unittest.TestCase):
    """The receipts the real releases 1.12.0 and 1.11.2 (the first with added keys) wrote, against the running tree."""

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


# Every machine 1.15.2 must not convert again for a moved player shell, and the Sega pair whose converter reads `backend`.
SAMPLES_1_15_1 = (*SAMPLES, 'n64', 'amiga', 'a1200', 'atarist', 'cdi')
# The window passed `backend` with every request of 1.15.1 (the command line too, « banked » by default): both values.
OPTION_SETS_1_15_1 = tuple({**options, 'backend': mode} for options in OPTION_SETS for mode in ('banked', 'functions'))


# One sample per key of the listed stamps (LEGACY_GAME_STAMPS and the Windows table): the machine or unit, and the file.
LISTED_SAMPLES = {
    'gx400': ('gx400', 'nemesis.zip'), 'konami/base': ('konami', 'tmnt.zip'), 'konami/tmnt2': ('konami', 'tmnt2.zip'),
    'konami/xmen': ('konami', 'xmen.zip'), 'konami/rungun': ('konami', 'rungun.zip'), 'md': ('md', 'game.md'),
    'megacd': ('megacd', 'game.cue'), 'nes': ('nes', 'game.nes'), 'pce': ('pce', 'game.pce'), 'pcecd': ('pcecd', 'game.cue'),
    'psx': ('psx', 'game.cue'), 'scummvm': ('scummvm', 'game'), 'snes': ('snes', 'game.sfc'),
    'sys16': ('sys16', 'bodyslam.zip'), 'sys18': ('sys18', 'astorm.zip'), 'sys24': ('sys24', 'hotrod.zip'),
    'sys32': ('sys32', 'ga2.zip'), 'x68': ('x68', 'game.dim'), 'xboard': ('xboard', 'thndrbld.zip'),
    'yboard': ('yboard', 'gforce2.zip')}
# The SDK stamp the real 1.15.1 wrote into an X68000 request (its `x68_sdk`, derived from its game stamp).
X68_SDK_1_15_1 = 'bafb20010befd6895b40edef17e1ae4e8937b79bc7f5acd7bd68a2f583411517'


class ListedStampTests(unittest.TestCase):
    """What needs no tag, so that CI checks it: each listed stamp has a sample below, and the X68000's derived SDK stamp is the
    one 1.15.1 wrote. The values themselves are checked against assets/release-stamps.json (tests/test_legacy_compat.py)."""

    def test_every_listed_stamp_has_a_sample(self):
        from retrorecomp import compilation_inputs
        listed = set(compilation_inputs.LEGACY_GAME_STAMPS) | set(compilation_inputs.LEGACY_GAME_STAMPS_WINDOWS)
        self.assertEqual(listed - set(LISTED_SAMPLES), set(), 'add a sample to LISTED_SAMPLES')

    def test_the_x68000_derives_the_sdk_stamp_1_15_1_wrote(self):
        from retrorecomp import compatibility
        from retrorecomp.systems import get_profile
        settings = {}
        get_profile('x68').legacy_identity(settings, compatibility.load()['1.15.1']['x68']['game'])
        self.assertEqual(settings, {'x68_sdk': X68_SDK_1_15_1})


class RealRemovedKeyTests(unittest.TestCase):
    """The receipts the real 1.15.1 wrote, against the running tree."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.scratch = Path(cls.folder.name)
        tree = tree_of('v1.15.1', cls.scratch / 'v1.15.1')
        cls.old = None
        if tree is not None:
            cls.old = probe(tree, cls.scratch / 'work', samples=SAMPLES_1_15_1, option_sets=OPTION_SETS_1_15_1)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        if self.old is None:
            self.skipTest('v1.15.1 is not in this checkout')

    def current(self, legacy, stamps):
        return probe(ROOT, self.scratch / 'now', legacy, SAMPLES_1_15_1, OPTION_SETS_1_15_1, stamps)

    def test_the_listed_stamps_match_the_receipts_of_1_15_1(self):
        # The tree's own table, not a patched one: what 1.15.1 wrote for each listed machine is among the forms accepted here
        # (Windows-only entries are refused elsewhere).
        from retrorecomp import compilation_inputs
        samples = list(LISTED_SAMPLES.values())
        old = probe(self.scratch / 'v1.15.1', self.scratch / 'listed-old', samples=samples, option_sets=OPTION_SETS_1_15_1)
        now = probe(ROOT, self.scratch / 'listed-now', samples=samples, option_sets=OPTION_SETS_1_15_1)
        for key, (system, name) in LISTED_SAMPLES.items():
            sample = f'{system}:{name}'
            with self.subTest(key=key):
                self.assertNotIn('error', old[sample])
                self.assertNotIn('error', now[sample])
                listed = compilation_inputs.legacy_game_stamps(*key.split('/', 1))
                for index, game in enumerate(old[sample]['games']):
                    check = self.assertIn if listed else self.assertNotIn
                    check(game, now[sample]['legacy_games'][index], f'{key}: a receipt of 1.15.1')

    def test_the_recorded_keys_are_the_ones_the_real_1_15_1_wrote(self):
        written = probe(self.scratch / 'v1.15.1', self.scratch / 'keys', samples=SAMPLES_1_15_1,
                        option_sets=OPTION_SETS_1_15_1)
        for system, entry in written.items():
            with self.subTest(system=system):
                self.assertEqual(set(entry['keys']), recorded_keys_1_15_1(system))

    def test_the_same_game_code_takes_the_quick_upgrade_of_a_1_15_1_receipt(self):
        errors = {system: entry['error'] for system, entry in self.old.items() if 'error' in entry}
        self.assertEqual(errors, {})
        stamps = {system: entry['stamp'] for system, entry in self.old.items()}
        same = self.current(None, stamps)                     # unmoved game stamps: nothing listed
        listed = self.current({system: [stamp] for system, stamp in stamps.items()}, {})     # moved, the old one listed
        for system, entry in self.old.items():
            for index, (game, options) in enumerate(zip(entry['games'], OPTION_SETS_1_15_1)):
                with self.subTest(system=system, options=options):
                    now = same[system]
                    if system in ('sms', 'gg') and options['backend'] == 'functions':
                        # The mode it read was the Functions core, whose 1.15.2 request has stamps and knowledge of its own.
                        self.assertNotIn(game, [now['games'][index - 1], *now['former_games'][index - 1]])
                        continue
                    self.assertIn(game, [now['games'][index], *now['former_games'][index]], 'a full conversion')
                    self.assertIn(game, [*listed[system]['legacy_games'][index], listed[system]['games'][index]])

    def test_a_moved_game_stamp_still_converts_in_full(self):
        now = self.current({}, {})
        for system, entry in self.old.items():
            if now[system]['stamp'] == entry['stamp']:
                continue
            with self.subTest(system=system):
                for index, game in enumerate(entry['games']):
                    self.assertNotIn(game, [now[system]['games'][index], *now[system]['former_games'][index],
                                            *now[system]['legacy_games'][index]])

    def test_the_batch_rule_upgrades_it_whether_or_not_the_player_shell_moved(self):
        from retrorecomp import compilation_inputs, freshness, machine_cores
        entry = self.old['gb']
        item = SimpleNamespace(system='gb', path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)
        real = compilation_inputs.role_stamps
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.scratch / 'library')}), \
                patch.object(compilation_inputs, 'role_stamps', lambda name, *unit: {**real(name, *unit), 'game': entry['stamp']}), \
                patch('retrorecomp.freshness._no_new_hints', return_value=True):
            options = dict(OPTION_SETS_1_15_1[0])
            machine_cores.resolve('gb', options)
            self.assertNotIn('backend', options)
            parts = freshness.request_parts(item, options)
            target = Path(folder) / 'Game'
            target.write_bytes(b'export written by 1.15.1')
            path = Path(folder) / 'conversion-report.json'
            for host in ('host-1.15.1', parts['host']):
                report = {'version': '1.15.1', 'rom': {'sha256': item.sha256}, 'executable': target.name,
                          'native_validation': {'passed': True},
                          'export_receipt': {'schema': 3, 'request': 'request-1.15.1', 'game': entry['games'][0],
                                             'host': host, 'sha256': freshness.digest(target)}}
                path.write_text(json.dumps(report), encoding='utf-8')
                with self.subTest(host=host[:11]):
                    self.assertIsNone(freshness.current(item, target, path, parts['request'], print))
                    previous = freshness.upgradable(item, target, path, parts, print)
                    self.assertIsNotNone(previous)
                    self.assertEqual(freshness.upgrade_record(previous)['discovery']['version'], '1.15.1')


# The game-part keys the real 1.11.2 wrote for the sample machines and option sets above (read from `git archive v1.11.2` with that
# tree's own request_parts, 1 December 2026). Kept here so that the check below needs no tag: a key today's request writes that
# is neither in this list nor recorded in freshness.GAME_KEYS_ADDED breaks the legacy comparison. When LEGACY_GAME_STAMPS moves
# to a newer release, record that release's keys here in the same way.
KEYS_WRITTEN_BY_1_11_2 = frozenset(('bios', 'coleco_bios', 'engine', 'frames', 'knowledge', 'msx_bios', 'passes', 'rom',
                                    'scan_level', 'system', 'target', 'zx_rom'))
# The same for 1.12.0 (git archive v1.12.0, 1 December 2026), the release LEGACY_GAME_STAMPS lists in 1.12.1: it writes the keys
# recorded as added after 1.11.2 too.
KEYS_WRITTEN_BY_1_12_0 = KEYS_WRITTEN_BY_1_11_2 | frozenset(('judge', 'scan_budget'))


# The same for 1.15.1 (git archive v1.15.1, 16 December 2026), with the keys a row of a per-game table adds.
KEYS_WRITTEN_BY_1_15_1 = KEYS_WRITTEN_BY_1_12_0 | frozenset((
    'atarist_timer_d', 'atarist_tos', 'backend', 'catalogue', 'machine_identity', 'proposed_standard', 'rows'))
# Every key recorded per release, for GAME_KEYS_REMOVED: a removed key must have been written by the release it names.
KEYS_WRITTEN_BY = {'1.11.2': KEYS_WRITTEN_BY_1_11_2, '1.12.0': KEYS_WRITTEN_BY_1_12_0, '1.15.1': KEYS_WRITTEN_BY_1_15_1}
# What the real 1.15.1 wrote into the game part of every sample request, per machine: the keys all of them share, and each
# machine's own. A check below needs no tag (a CI clone has none); RealRemovedKeyTests compares this record with the real
# tree where the tag is there. At the next release, record that release's keys in the same way.
SHARED_KEYS_1_15_1 = frozenset(('backend', 'engine', 'frames', 'judge', 'knowledge', 'passes', 'rom', 'scan_budget', 'system',
                                'target'))
OWN_KEYS_1_15_1 = {'sms': ('proposed_standard',), 'gba': ('bios',), 'msx': ('msx_bios',), 'sg1000': ('proposed_standard',),
                   'coleco': ('coleco_bios', 'proposed_standard'), 'zxs': ('zx_rom',), 'ng': ('bios', 'catalogue'),
                   'cps1': ('catalogue',), 'atarist': ('atarist_timer_d', 'atarist_tos'), 'cdi': ('machine_identity',)}
# Two option sets that differ in what 1.15.1 could write, and both values of the key since removed.
KEY_OPTION_SETS = tuple({**options, 'backend': mode} for options in OPTION_SETS for mode in ('banked', 'functions'))


def recorded_keys_1_15_1(system) -> set:
    return set(SHARED_KEYS_1_15_1) | set(OWN_KEYS_1_15_1.get(system, ()))


def game_keys(system, scratch: Path) -> set:
    """The keys every sample request of one machine holds in its game part with the running tree, ROM-free, the firmware
    stubbed, the core named as the batch names it."""
    from retrorecomp import freshness, machine_cores
    written, keys = [], None
    real = freshness._hash
    item = SimpleNamespace(system=system, path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)
    for chosen in KEY_OPTION_SETS:
        options = dict(chosen)
        machine_cores.resolve(system, options)
        written.clear()
        with patch.object(freshness, '_hash', side_effect=lambda settings: (written.append(dict(settings)), real(settings))[1]), \
                patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(scratch / 'library')}), \
                patch('retrorecomp.neogeo.validate_bios', return_value={'sha256': 'b' * 64}), \
                patch('retrorecomp.paths.selected_bios_path', return_value=Path('neogeo.zip')), \
                patch('retrorecomp.neogeo_knowledge.library_root', return_value=scratch):
            freshness.request_parts(item, options)
        game = set(written[1])          # the request, then its game part
        keys = game if keys is None else keys & game
    return keys


class RemovedKeyTests(unittest.TestCase):
    def test_every_key_1_15_1_wrote_that_a_request_lacks_today_is_recorded_as_removed(self):
        from retrorecomp import freshness
        with tempfile.TemporaryDirectory() as scratch:
            for system in SAMPLES_1_15_1:
                with self.subTest(system=system):
                    for key in sorted(recorded_keys_1_15_1(system) - game_keys(system, Path(scratch))):
                        self.assertIn(key, freshness.GAME_KEYS_REMOVED,
                                      'a key 1.15.1 wrote is gone: record it in freshness.GAME_KEYS_REMOVED (its closed set '
                                      'of values; none for an open set, a full conversion declared in docs/UPGRADES.md)')
                        self.assertNotIn(system, freshness.GAME_KEYS_REMOVED[key][2], f'{system} read {key}')

    def test_a_removed_key_is_put_back_where_the_machine_never_read_it(self):
        from retrorecomp import freshness
        game = {'system': 'gb', 'rom': 'e' * 64}
        self.assertEqual(freshness.former_shapes(game), [{**game, 'backend': 'banked'}, {**game, 'backend': 'functions'}])
        self.assertEqual(freshness.former_shapes({'system': 'sms', 'backend': 'banked'}), [])

    def test_an_open_set_key_gives_no_form(self):
        from retrorecomp import freshness
        with patch.dict(freshness.GAME_KEYS_REMOVED, {'gone_hash': ('1.15.1', (), ())}):
            forms = freshness.former_shapes({'system': 'gb'})
        self.assertFalse([form for form in forms if 'gone_hash' in form])

    def test_a_removed_key_is_never_overwritten(self):
        from retrorecomp import freshness
        self.assertEqual(freshness.former_shapes({'system': 'gb', 'backend': 'banked'}), [])

    def test_every_removed_key_was_written_by_the_release_it_names(self):
        from retrorecomp import __version__, freshness
        for key, (since, values, readers) in freshness.GAME_KEYS_REMOVED.items():
            with self.subTest(key=key):
                self.assertLessEqual(freshness._release(since), freshness._release(__version__))
                self.assertIn(since, KEYS_WRITTEN_BY, 'record the keys that release wrote')
                self.assertIn(key, KEYS_WRITTEN_BY[since])

    def test_an_export_holding_a_removed_key_with_nothing_else_moved_is_current(self):
        from retrorecomp import freshness
        item = SimpleNamespace(system='gb', path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(Path(folder) / 'library')}), \
                patch('retrorecomp.freshness._no_new_hints', return_value=True):
            written = []
            real = freshness._hash
            with patch.object(freshness, '_hash', side_effect=lambda s: (written.append(dict(s)), real(s))[1]):
                parts = freshness.request_parts(item, {'use_cover': False, 'passes': 3, 'frames': 1200, 'language': 'en'})
            former = real({**written[0], 'backend': 'banked'})
            self.assertIn(former, parts['former_requests'])
            target = Path(folder) / 'Game'
            target.write_bytes(b'export with the key since removed')
            path = Path(folder) / 'conversion-report.json'
            path.write_text(json.dumps({'version': '1.15.1', 'rom': {'sha256': item.sha256}, 'executable': target.name,
                                        'export_receipt': {'schema': 3, 'request': former, 'game': 'g', 'host': 'h',
                                                           'sha256': freshness.digest(target)}}), encoding='utf-8')
            self.assertIsNone(freshness.current(item, target, path, parts['request'], print))
            self.assertIsNotNone(freshness.current(item, target, path, parts['request'], print, parts['former_requests']))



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
