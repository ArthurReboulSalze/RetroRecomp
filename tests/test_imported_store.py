"""The imported banks, one file per game (retrorecomp/imported_store.py, Arthur's go of 1 December 2026).

What a conversion reads must not change: the same record and rows for every game, the same merged hints, the same
knowledge stamp, before and after the former whole-bank files are moved into the store. The « before » side is
knowledge.py itself, loaded a second time from its own file without the store's binding: the stamped code, reading
the former files as the release before did. Records are real ones (the maintainer's snapshot,
assets/compilation-knowledge.json.gz); no ROM is read.
"""
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from retrorecomp import compilation_inputs, imported_store, knowledge, knowledge_exchange
from retrorecomp.feedback import KINDS
from retrorecomp.paths import ASSETS

ROOT = Path(__file__).resolve().parents[1]
ENGINE = 'c' * 40


def former_knowledge():
    """knowledge.py as its own file has it, without the store's binding: the readers of the release before."""
    spec = importlib.util.spec_from_file_location('retrorecomp._former_knowledge', ROOT / 'retrorecomp' / 'knowledge.py')
    module = importlib.util.module_from_spec(spec)
    module.__package__ = 'retrorecomp'
    spec.loader.exec_module(module)
    return module


def snapshot_records(per_console=2):
    """{system: {identity: record}}: real records of the snapshot, a few per console."""
    data = json.loads(gzip.decompress((ASSETS / knowledge.RESOURCE).read_bytes()))
    return {system: dict(list(games.items())[:per_console]) for system, games in data['consoles'].items() if games}


def rows_for(system, count=3, seed=0):
    kind = sorted(KINDS[system])[0]
    return [[kind, 0x100 + 0x10 * n + seed, 0, 2, 0x40 + n] for n in range(count)]


class Store(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name).resolve() / 'datas'
        self.bank = self.data / 'knowledge' / 'imported.json.gz'
        self.rows = self.bank.with_name('imported-observations.json.gz')
        self.cursors = self.bank.with_name(imported_store.CURSORS_NAME)
        for item in (patch('retrorecomp.paths.data_directory', return_value=self.data),
                     patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': '', 'SMSRECOMP_LIBRARY_DIR': '',
                                             'RETRO_RECOMP_BUNDLED_KNOWLEDGE': ''})):
            item.start()
            self.addCleanup(item.stop)

    def former_files(self, consoles, observations, cursors=None):
        knowledge.write_packed(self.bank, knowledge.validate_payload({'schema': 1, 'consoles': consoles}))
        knowledge.write_packed(self.rows, {'schema': 1, 'consoles': observations})
        if cursors is not None:
            self.cursors.write_text(json.dumps(cursors), encoding='utf-8')

    def games(self, consoles, observations):
        return sorted({(s, i) for s, g in consoles.items() for i in g} | {(s, i) for s, g in observations.items() for i in g})


class SameReads(Store):
    def test_every_game_reads_the_same_record_and_rows_before_and_after_the_migration(self):
        consoles = snapshot_records()
        observations = {system: {identity: rows_for(system, seed=n) for n, identity in enumerate(games)}
                        for system, games in consoles.items() if system != 'ng' and KINDS.get(system)}
        self.former_files(consoles, observations)
        former = former_knowledge()
        before = {game: (former.imported_record(*game), former.imported_observations(*game))
                  for game in self.games(consoles, observations)}
        self.assertTrue(all(record for record, _ in before.values()))
        after = {game: (knowledge.imported_record(*game), knowledge.imported_observations(*game)) for game in before}
        self.assertEqual(after, before)
        self.assertFalse(self.bank.exists())
        self.assertTrue(self.bank.with_name(self.bank.name + imported_store.MIGRATED).is_file())
        # The former readers, on the same folder, now find nothing (a converter of the release before fetches again).
        self.assertEqual(former_knowledge().imported_record(*next(iter(before))), {})

    def test_the_merged_hints_and_the_knowledge_stamp_of_a_game_do_not_change(self):
        """record_for (what a conversion's discovery starts from) and knowledge_stamp (what freshness compares) with the
        stamped code's own readers on the former files, then with the store's after the migration."""
        games = []
        for n in range(4):
            data = bytes([n + 1]) * 8192
            games.append(('sms', type('Rom', (), {'data': data, 'sha256': hashlib.sha256(data).hexdigest()})()))
        consoles = {'sms': {rom.sha256: {'engine': ENGINE, 'rom_bytes': 8192,
                                         'rom_entries': [[0x100 + 0x40 * n, 0, 0, 0, 1], [0x2000, 1, 2, 3, 1]]}
                            for n, (_, rom) in enumerate(games)}}
        observations = {'sms': {rom.sha256: rows_for('sms', seed=n) for n, (_, rom) in enumerate(games[:2])}}
        self.former_files(consoles, observations)
        former = former_knowledge()
        with patch.object(knowledge, 'imported_record', former.imported_record), \
                patch.object(knowledge, 'imported_observations', former.imported_observations):
            before = [(knowledge.record_for(system, rom, ENGINE), compilation_inputs.knowledge_stamp(system, rom.sha256))
                      for system, rom in games]
        self.assertTrue(self.bank.is_file(), 'nothing migrated while the former readers were used')
        after = [(knowledge.record_for(system, rom, ENGINE), compilation_inputs.knowledge_stamp(system, rom.sha256))
                 for system, rom in games]
        self.assertFalse(self.bank.is_file())
        self.assertEqual(after, before)
        self.assertTrue(all(record for record, _ in after))

    def test_an_import_reads_and_writes_only_its_own_games(self):
        consoles = snapshot_records(per_console=1)
        self.former_files(consoles, {})
        knowledge.imported_record('md', next(iter(consoles['md'])))           # migrated
        others = {path: path.stat().st_mtime_ns for path in imported_store.folder().rglob('*.json.gz')}
        identity = hashlib.sha256(b'new game').hexdigest()
        record = {'engine': ENGINE, 'rom_bytes': 8192, 'rom_entries': [[0x100, 0, 0, 0, 1]]}
        outcome = knowledge_exchange.import_document({'format': 'retro-recomp-knowledge', 'version': 2, 'converter': '',
                                                      'knowledge': {'schema': 1, 'consoles': {'sms': {identity: record}}},
                                                      'observations': {}, 'titles': {}})
        self.assertEqual(outcome['new'], 1)
        self.assertEqual(knowledge.imported_record('sms', identity), record)
        self.assertEqual({path: path.stat().st_mtime_ns for path in others}, others, 'no other game file rewritten')


class Migration(Store):
    def test_the_cursors_move_with_the_banks_and_the_former_ones_are_kept_one_release(self):
        identity = hashlib.sha256(b'a').hexdigest()
        consoles = {'sms': {identity: {'engine': ENGINE, 'rom_bytes': 8192, 'rom_entries': [[0x100, 0, 0, 0, 1]]}}}
        cursors = {'service': 'x', 'email': 'p@example.test', 'roms': {f'sms:{identity}': {'cursor': 7}}}
        self.former_files(consoles, {}, cursors)
        self.assertTrue(knowledge.imported_record('sms', identity))
        self.assertEqual(json.loads(imported_store.cursors_path().read_text(encoding='utf-8')), cursors)
        for path in (self.bank, self.rows, self.cursors):
            self.assertFalse(path.exists())
            self.assertTrue(path.with_name(path.name + imported_store.MIGRATED).is_file())

    def test_a_damaged_former_bank_is_set_aside_and_its_cursors_are_not_carried(self):
        self.bank.parent.mkdir(parents=True)
        self.bank.write_bytes(b'not a gzip file')
        identity = hashlib.sha256(b'b').hexdigest()
        knowledge.write_packed(self.rows, {'schema': 1, 'consoles': {'sms': {identity: rows_for('sms')}}})
        self.cursors.write_text(json.dumps({'roms': {f'sms:{identity}': {'cursor': 9}}}), encoding='utf-8')
        self.assertEqual(knowledge.imported_record('sms', identity), {})
        self.assertEqual(knowledge.imported_observations('sms', identity), rows_for('sms'), 'what could be read moved')
        self.assertTrue(self.bank.with_name(self.bank.name + imported_store.UNREADABLE).is_file())
        self.assertFalse(imported_store.cursors_path().exists(), 'the paths come again from the service')
        self.assertTrue(self.cursors.with_name(self.cursors.name + imported_store.MIGRATED).is_file())

    def test_no_former_file_no_store_nothing_read(self):
        identity = hashlib.sha256(b'c').hexdigest()
        self.assertEqual((knowledge.imported_record('sms', identity), knowledge.imported_observations('sms', identity)),
                         ({}, []))
        self.assertFalse(imported_store.present())
        self.assertFalse(imported_store.folder().exists())

    def test_a_bank_the_release_before_writes_again_joins_the_store(self):
        identity = hashlib.sha256(b'd').hexdigest()
        first = {'engine': ENGINE, 'rom_bytes': 8192, 'rom_entries': [[0x100, 0, 0, 0, 1]]}
        self.former_files({'sms': {identity: first}}, {})
        self.assertEqual(knowledge.imported_record('sms', identity), first)
        # The release before, on the same folder, fetched again and wrote its own bank: it joins at the next use.
        second = {'engine': ENGINE, 'rom_bytes': 8192, 'rom_entries': [[0x200, 0, 0, 0, 1]]}
        self.former_files({'sms': {identity: second}}, {'sms': {identity: rows_for('sms')}})
        self.assertEqual(sorted(knowledge.imported_record('sms', identity)['rom_entries']),
                         [[0x100, 0, 0, 0, 1], [0x200, 0, 0, 0, 1]])
        self.assertEqual(knowledge.imported_observations('sms', identity), rows_for('sms'))
        self.assertFalse(self.bank.exists())

    def test_a_discard_removes_the_game_and_keeps_the_store(self):
        identity = hashlib.sha256(b'e').hexdigest()
        record = {'engine': ENGINE, 'rom_bytes': 8192, 'rom_entries': [[0x100, 0, 0, 0, 1]]}
        self.former_files({'sms': {identity: record}}, {'sms': {identity: rows_for('sms')}})
        self.assertTrue(knowledge.discard_imported('sms', identity, 'broke a conversion'))
        self.assertEqual((knowledge.imported_record('sms', identity), knowledge.imported_observations('sms', identity)),
                         ({}, []))
        self.assertFalse(imported_store.game_path('sms', identity).exists())
        self.assertTrue(imported_store.present(), 'the banks still exist, empty (base use is not reset)')
        rejected = json.loads(self.bank.with_name('imported-rejected.json').read_text(encoding='utf-8'))
        self.assertEqual((rejected[-1]['rom_sha256'], rejected[-1]['observations']), (identity, 3))

    def test_a_lost_index_is_rebuilt_from_the_games(self):
        identity = hashlib.sha256(b'f').hexdigest()
        record = {'engine': ENGINE, 'rom_bytes': 8192, 'rom_entries': [[0x100, 0, 0, 0, 1]]}
        self.former_files({'sms': {identity: record}}, {})
        index = imported_store.load_index()
        (imported_store.folder() / imported_store.INDEX_NAME).write_text('{damaged', encoding='utf-8')
        self.assertEqual(imported_store.load_index(), index)


class Binding(unittest.TestCase):
    def test_every_process_reads_through_the_store_and_knowledge_py_is_hashed_as_it_is(self):
        """The package binds the store's readers when knowledge is loaded (retrorecomp/__init__.py), in a process that
        never imported the store itself; the stamps still fingerprint knowledge.py's own code."""
        code = ('import importlib.util, retrorecomp.knowledge as k, sys\n'
                'from retrorecomp import compilation_inputs as c\n'
                'print(k.imported_record.__module__, k.imported_observations.__module__, k.discard_imported.__module__)\n'
                'spec = importlib.util.find_spec("retrorecomp.knowledge")\n'
                'print(c.code_fingerprint(spec.loader.get_code("retrorecomp.knowledge")) == '
                'c.code_fingerprint(compile(open(spec.origin, "rb").read(), "", "exec", dont_inherit=True, optimize=0)))\n')
        result = subprocess.run([sys.executable, '-B', '-c', code], cwd=ROOT, capture_output=True, text=True,
                                timeout=120, env={**os.environ, 'PYTHONPATH': str(ROOT)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split(), ['retrorecomp.imported_store'] * 3 + ['True'])

    def test_no_stamp_reads_the_store_or_the_binding(self):
        """Whatever imported_store's and the package's code becomes, no machine's game, host or build stamp moves."""
        from retrorecomp import stamp_inputs
        self.assertIn('imported_store', stamp_inputs.JUDGE_MODULES)
        self.assertIn('__init__', stamp_inputs.INTERFACE_MODULES)
        before = {system: compilation_inputs.role_stamps(system) for system in compilation_inputs.SYSTEMS}
        real = compilation_inputs._code_digest
        edited = lambda name, *rest: 'edited' if name in ('retrorecomp.imported_store', 'retrorecomp') else real(name, *rest)
        compilation_inputs._code_digest.cache_clear()
        with patch.object(compilation_inputs, '_code_digest', side_effect=edited):
            self.assertEqual({system: compilation_inputs.role_stamps(system) for system in compilation_inputs.SYSTEMS},
                             before)
        self.assertEqual(len(before), 27)


if __name__ == '__main__':
    unittest.main()
