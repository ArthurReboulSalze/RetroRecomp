"""The arcade catalogues are hashed per set (stamps after 1.15.0, P2; Arthur, 7 December 2026).

A catalogue is a sliced file (`stamp_inputs.SLICED_FILES`): in no machine's stamp, each game's request hashes its own set's
record (`catalogue_record`). For every catalogue, without a ROM: a set appended moves no existing record; a field of one set
changed moves that set and its clones only; a table entry changed moves exactly the sets that name it. The pins are in the
unhashed `catalogue_pins` and equal the files; what the converter reads of a catalogue's tables is the reviewed list below.
"""
import ast
import copy
import hashlib
import importlib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import catalogue_pins, catalogue_record, compilation_inputs as inputs, stamp_inputs
from retrorecomp.paths import ASSETS
from retrorecomp.systems import ALL_PROFILES, get_profile

ROOT = Path(__file__).resolve().parents[1]
MODULES = {name: importlib.import_module('retrorecomp.' + name) for name in (
    'cps1_catalogue', 'cps2_catalogue', 'gx400_catalogue', 'konami_catalogue', 'neogeo_catalogue', 'sys16_catalogue',
    'sys18_catalogue', 'sys24_catalogue', 'sys32_catalogue', 'xboard_catalogue', 'yboard_catalogue')}
# The tables the converter reads by a key, and the row's field that key comes from: each key is a text of the row, so the
# record takes the entry (a table read by another key would need the record to follow it: review it here first).
TABLE_READS = {'games': 'the catalogue itself (identification scans every set; the set found is in the request)',
               'boards': "game['board'] (cps1_board.descriptor)", 'mappers': "game['mapper'] (cps1_board.descriptor)",
               'dip_blocks': "game['input'] (the *_catalogue.dips)",
               'kabuki': "game['init'] (cps1_kabuki.keys_for)",
               'source': "the MAME revision, written in the CPS-1/CPS-2 report only (the revision a family is built from is "
                         "the MAME_REVISION constant of its stamped module)"}


def games_of(module) -> list:
    data = module.catalogue()
    return data['games'] if isinstance(data, dict) else data


def stamps(module, games=None, table=None) -> dict:
    """{set: record stamp} for every set of `module`, its games (and one table) replaced when given."""
    data = module.catalogue()
    patched = copy.deepcopy(data)
    if games is not None:
        if isinstance(patched, dict):
            patched['games'] = games
        else:
            patched = games
    if table is not None:
        patched[table[0]] = table[1]
    with patch.object(module, 'catalogue', lambda: patched):
        return {game['set']: catalogue_record.record_stamp(module, game['set']) for game in games_of(module)}


class SlicedFileTests(unittest.TestCase):
    def test_the_catalogues_are_sliced_and_in_no_stamp(self):
        profiles = {profile.catalogues.local_catalogue for profile in ALL_PROFILES if profile.catalogues.local_catalogue}
        self.assertEqual(stamp_inputs.SLICED_FILES, profiles)
        self.assertEqual({module.RESOURCE for module in MODULES.values()}, profiles)
        self.assertFalse(set(inputs.manifest_names()) & stamp_inputs.SLICED_FILES)
        self.assertLessEqual(stamp_inputs.SLICED_FILES, stamp_inputs.RAW_FILES)

    def test_each_pin_is_its_file_and_lives_in_no_stamped_module(self):
        self.assertEqual(set(catalogue_pins.SHA256), stamp_inputs.SLICED_FILES)
        self.assertIn('catalogue_pins', stamp_inputs.INTERFACE_MODULES)
        modules = [name for name in inputs.manifest_names() if name.startswith('retrorecomp.')]
        sources = {name: Path(importlib.util.find_spec(name).origin).read_text(encoding='utf-8') for name in modules}
        for resource, pin in catalogue_pins.SHA256.items():
            with self.subTest(resource):
                self.assertEqual(hashlib.sha256((ASSETS / resource).read_bytes()).hexdigest(), pin)
                self.assertEqual([name for name, text in sources.items() if pin in text], [])
        for module in MODULES.values():
            self.assertEqual(module.SHA256, catalogue_pins.SHA256[module.RESOURCE])

    def test_a_set_appended_moves_no_existing_record(self):
        for name, module in MODULES.items():
            with self.subTest(name):
                before = stamps(module)
                games = copy.deepcopy(games_of(module))
                games.append({**copy.deepcopy(games[0]), 'set': 'zzdummy', 'parent': games[0]['set']})
                after = stamps(module, games)
                self.assertEqual({key: after[key] for key in before}, before)
                self.assertNotEqual(after['zzdummy'], before[games[0]['set']])

    def test_one_set_changed_moves_that_set_and_its_clones_only(self):
        for name, module in MODULES.items():
            with self.subTest(name):
                before = stamps(module)
                games = copy.deepcopy(games_of(module))
                parents = [game for game in games if any(other.get('parent') == game['set'] for other in games)]
                changed = (parents or games)[0]
                changed['title'] = changed.get('title', '') + ' (changed)'
                after = stamps(module, games)
                moved = {key for key in before if before[key] != after[key]}
                clones = {game['set'] for game in games if game.get('parent') == changed['set']}
                self.assertEqual(moved, {changed['set']} | clones)

    def test_one_table_entry_changed_moves_exactly_the_sets_that_name_it(self):
        for name, module in MODULES.items():
            data = module.catalogue()
            if not isinstance(data, dict):
                continue
            for table_name, table in data.items():
                if table_name in catalogue_record.NOT_TABLES or not isinstance(table, dict) or not table:
                    continue
                with self.subTest(name, table=table_name):
                    before = stamps(module)
                    key = sorted(table)[0]
                    edited = {**copy.deepcopy(table), key: {'changed': copy.deepcopy(table[key])}}
                    after = stamps(module, table=(table_name, edited))
                    moved = {set_name for set_name in before if before[set_name] != after[set_name]}
                    naming = set()
                    for set_name in before:
                        tables = catalogue_record.record(data, set_name,
                                                         tuple(catalogue_record._data(other) for other in
                                                               getattr(module, 'shared_catalogues', tuple)()))['tables'][0]
                        if key in tables.get(table_name, {}):
                            naming.add(set_name)
                    self.assertEqual(moved, naming)

    def test_the_cps2_records_hold_the_cps1_boards_they_name(self):
        cps1, cps2 = MODULES['cps1_catalogue'], MODULES['cps2_catalogue']
        game = games_of(cps2)[0]
        value = catalogue_record.record(cps2.catalogue(), game['set'], (cps1.catalogue(),))
        self.assertIn(game['board'], value['tables'][1]['boards'])
        self.assertIn(game['mapper'], value['tables'][1]['mappers'])
        # A CPS-1 set added moves no CPS-2 record (only the CPS-1 tables they name are hashed).
        before = stamps(cps2)
        games = copy.deepcopy(games_of(cps1))
        games.append({**copy.deepcopy(games[0]), 'set': 'zzdummy'})
        patched = {**cps1.catalogue(), 'games': games}
        with patch.object(cps1, 'catalogue', lambda: patched):
            self.assertEqual(stamps(cps2), before)

    def test_what_the_converter_reads_of_a_catalogue_is_reviewed(self):
        # Every subscript of a catalogue's data by a literal key (`catalogue()['x']`, `data['x']` where data = catalogue()).
        read = set()
        for path in sorted((ROOT / 'retrorecomp').glob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            names = set()
            for node in ast.walk(tree):
                if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                        and getattr(node.value.func, 'attr', getattr(node.value.func, 'id', '')) == 'catalogue'):
                    names |= {target.id for target in node.targets if isinstance(target, ast.Name)}
            for node in ast.walk(tree):
                if not isinstance(node, ast.Subscript) or not isinstance(node.slice, ast.Constant):
                    continue
                value = node.value
                if isinstance(value, ast.Subscript):        # data['boards'][game['board']]: the outer one is the table
                    continue
                direct = isinstance(value, ast.Call) and getattr(value.func, 'attr', getattr(value.func, 'id', '')) == 'catalogue'
                if direct or (isinstance(value, ast.Name) and value.id in names):
                    read.add((path.name, node.slice.value))
        keys = {key for _, key in read}
        self.assertLessEqual(keys, set(TABLE_READS), sorted(read))
        for key in ('boards', 'mappers', 'dip_blocks'):
            self.assertIn(key, keys)

    def test_the_request_holds_the_set_s_record(self):
        # A file of the machine's catalogue: its request names its set's record; a file that is none of its sets: None.
        for profile in ALL_PROFILES:
            resource = profile.catalogues.local_catalogue
            if not resource:
                continue
            module = next(module for module in MODULES.values() if module.RESOURCE == resource)
            game = games_of(module)[0]
            with self.subTest(profile.id):
                settings = {}
                identify = lambda *args, **kwargs: dict(game)        # noqa: E731
                catalogue_record.request_record(settings, module, identify, Path('set.zip'))
                self.assertEqual(settings['catalogue'], catalogue_record.record_stamp(module, game['set']))
                settings = {}
                item = SimpleNamespace(system=profile.id, path=ROOT / 'missing.zip', sha256='e' * 64)
                with patch('retrorecomp.neogeo.validate_bios', return_value={'sha256': 'b' * 64}), \
                        patch('retrorecomp.paths.selected_bios_path', return_value=Path('neogeo.zip')):
                    get_profile(profile.id).request_identity(item, {}, settings)
                self.assertIn('catalogue', settings)
                self.assertIsNone(settings['catalogue'])


if __name__ == '__main__':
    unittest.main()
