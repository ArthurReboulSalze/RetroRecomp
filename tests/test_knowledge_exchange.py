"""ROM-free knowledge export/import: format, additive merge and use."""
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import knowledge, knowledge_exchange
from retrorecomp import imported_store

ENGINE = 'a' * 40
OTHER = 'b' * 40


def md(entries, engine=ENGINE):
    return {'engine': engine, 'rom_bytes': 0x10000, 'rom_entries': [[e] for e in entries]}


class KnowledgeExchangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bank = self.root / 'datas/knowledge/imported.json.gz'
        self.engine = {'md': ENGINE}
        self.patches = [patch('retrorecomp.knowledge.imported_path', return_value=self.bank),
                        patch('retrorecomp.knowledge_document.imported_path', return_value=self.bank), patch('retrorecomp.knowledge_base_archive.imported_path', return_value=self.bank),
                        patch('retrorecomp.knowledge_document.engines', side_effect=lambda: self.engine)]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        imported_store._checked.cache_clear()
        self.temp.cleanup()

    def document(self, consoles, titles=None, **header):
        return {'format': 'retro-recomp-knowledge', 'version': 1, 'converter': '1.2.5',
                'created_utc': '2026-10-23T18:00:00+00:00', 'titles': titles or {},
                'knowledge': {'schema': 1, 'consoles': consoles}, **header}

    def write(self, name, document):
        path = self.root / name
        path.write_bytes(gzip.compress(json.dumps(document).encode()))
        return path

    def test_machines_without_shared_knowledge_have_no_entries(self):
        # 1.5.2 raised KeyError here before every Standard CPS-1 or X68000 batch.
        for system in ('cps1', 'x68'):
            self.assertEqual(knowledge_exchange._entries(system, {}), set())
            self.assertEqual(knowledge_exchange._entries(system, {'rom_entries': [[1]]}), set())

    def test_merge_keeps_order_and_unions_every_field_including_spc(self):
        merged = knowledge.merge_records('md', md([0x200, 0x300]), md([0x300, 0x400]))
        self.assertEqual(merged['rom_entries'], [[0x200], [0x300], [0x400]])
        first = {'engine': ENGINE, 'rom_bytes': 0x10000, 'spc_ranges': [[0x200, 0x202, 7]]}
        second = {'engine': ENGINE, 'rom_bytes': 0x10000, 'spc_refs': [[0x202, 7], [0x300, 9]]}
        merged = knowledge.merge_records('snes', first, second)
        self.assertEqual(merged['spc_refs'], [[0x200, 7], [0x201, 7], [0x202, 7], [0x300, 9]])
        self.assertNotIn('spc_ranges', merged)

    def test_hints_are_compared_for_the_same_rom_whatever_the_compiler(self):
        self.assertFalse(knowledge_exchange.adds_to('md', md([0x200]), md([0x200, 0x300])))
        self.assertTrue(knowledge_exchange.adds_to('md', md([0x400]), md([0x200, 0x300])))
        self.assertFalse(knowledge_exchange.adds_to('md', md([0x200]), md([0x200], OTHER)))
        self.assertEqual(knowledge_exchange.unknown_hints('md', md([0x200, 0x300, 0x400]),
                                                         md([0x200]), md([0x300], OTHER)), 1)
        self.assertFalse(knowledge_exchange.adds_to('md', md([]), {}))

    def test_an_upload_carries_only_what_the_local_base_lacks(self):
        cut = knowledge_exchange.without_known('md', md([0x200, 0x300, 0x400]), md([0x200, 0x300]))
        self.assertEqual(cut['rom_entries'], [[0x400]])
        self.assertEqual((cut['engine'], cut['rom_bytes']), (ENGINE, 0x10000))
        self.assertIsNone(knowledge_exchange.without_known('md', md([0x200]), md([0x200, 0x300])))
        whole = md([0x200, 0x300])
        self.assertIs(knowledge_exchange.without_known('md', whole, {}), whole)
        other_rom = {**md([0x200]), 'rom_bytes': 0x20000}
        self.assertIs(knowledge_exchange.without_known('md', whole, other_rom), whole)
        # The SPC references of a Super Nintendo record are bound to each other: they travel whole.
        snes = {'engine': ENGINE, 'rom_bytes': 0x10000, 'ram_refs': [[0x200, 1, 2], [0x300, 1, 2]],
                'spc_refs': [[0x200, 7], [0x300, 9]]}
        known = {'engine': ENGINE, 'rom_bytes': 0x10000, 'ram_refs': [[0x200, 1, 2]], 'spc_refs': [[0x200, 7]]}
        self.assertIs(knowledge_exchange.without_known('snes', snes, known), snes)
        # Only main-CPU paths known: they are cut, the SPC part stays as it was.
        known_ram = {**known, 'spc_refs': []}
        cut = knowledge_exchange.without_known('snes', snes, known_ram)
        self.assertEqual((cut['ram_refs'], cut['spc_refs']), ([[0x300, 1, 2]], [[0x200, 7], [0x300, 9]]))

    def test_import_is_additive_and_reports_each_outcome(self):
        sha = [hashlib.sha256(bytes([n])).hexdigest() for n in range(4)]
        first = self.write('first.rrknowledge', self.document(
            {'md': {sha[0]: md([0x200]), sha[1]: md([0x200]), sha[2]: md([0x200])}},
            {'md': {sha[0]: 'Game One'}}))
        summary = knowledge_exchange.import_knowledge(first)
        self.assertEqual((summary['games'], summary['new']), (3, 3))
        second = self.write('second.rrknowledge', self.document(
            {'md': {sha[0]: md([0x300]), sha[1]: md([0x200]), sha[2]: md([0x500], OTHER), sha[3]: md([0x600])}},
            {'md': {sha[2]: 'Other engine', sha[3]: 'Game Four'}}))
        # The check before importing counts unknown hints of every compiler.
        preview = knowledge_exchange.preview_import(second)
        self.assertEqual({k: preview[k] for k in ('games', 'discoveries')}, {'games': 3, 'discoveries': 3})
        summary = knowledge_exchange.import_knowledge(second)
        self.assertEqual({k: summary[k] for k in ('new', 'enriched', 'unchanged')},
                         {'new': 1, 'enriched': 2, 'unchanged': 1})
        self.assertEqual(knowledge_exchange.preview_import(second)['discoveries'], 0)
        bank = imported_store.whole_bank()['consoles']['md']
        self.assertEqual(bank[sha[0]]['rom_entries'], [[0x200], [0x300]])
        # Another compiler's hints are merged, not dropped.
        self.assertEqual(bank[sha[2]]['rom_entries'], [[0x200], [0x500]])
        titles = json.loads(self.bank.with_name('imported-titles.json').read_text(encoding='utf-8'))
        self.assertEqual(titles['md'], {sha[0]: 'Game One', sha[2]: 'Other engine', sha[3]: 'Game Four'})

    def test_rejects_foreign_or_unsafe_files(self):
        sha = hashlib.sha256(b'x').hexdigest()
        cases = [self.document({'md': {sha: md([0x200])}}, format='other'),
                 self.document({'md': {sha: md([0x200])}}, path='C:/ROMS/game.md'),
                 self.document({'md': {sha: {**md([0x200]), 'bytes': 'ff'}}}),
                 self.document({'md': {sha: md([0x201])}}),
                 self.document({'md': {sha: md([0x200])}}, {'md': {sha: 'bad\ntitle'}}),
                 self.document({'md': {sha: md([0x200])}}, {'gb': {sha: 'Elsewhere'}})]
        for index, document in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                knowledge_exchange.read_exchange(self.write(f'bad{index}.rrknowledge', document))
        self.assertFalse(self.bank.exists())
        self.assertFalse(imported_store.folder().exists())

    def test_imported_hints_merge_with_bundled_ones_at_use(self):
        data = bytes(range(256)) * 256
        rom = SimpleNamespace(sha256=hashlib.sha256(data).hexdigest(), data=data)
        bundled = {'schema': 1, 'consoles': {'md': {rom.sha256: md([0x200])}}}
        with patch('retrorecomp.knowledge.qualified_bank', return_value=bundled['consoles']):
            self.assertEqual(knowledge.record_for('md', rom, ENGINE)['rom_entries'], [[0x200]])
            knowledge_exchange.import_knowledge(self.write('share.rrknowledge', self.document(
                {'md': {rom.sha256: md([0x300])}})))
            self.assertEqual(knowledge.record_for('md', rom, ENGINE)['rom_entries'], [[0x200], [0x300]])
            # The qualified bank is bound to its compiler; imported hints are not.
            self.assertEqual(knowledge.record_for('md', rom, OTHER)['rom_entries'], [[0x300]])

    def test_failed_conversion_retries_without_imported_hints_and_sets_them_aside(self):
        from retrorecomp import batch
        sha = hashlib.sha256(b'cartridge').hexdigest()
        knowledge_exchange.import_knowledge(self.write('share.rrknowledge', self.document(
            {'md': {sha: md([0x200])}})))
        item = SimpleNamespace(system='md', sha256=sha, title='Shared')
        seen, messages = [], []

        def convert(*args):
            hints = knowledge.imported_record('md', sha)
            seen.append(bool(hints))
            return {'status': 'error', 'message': 'reference mismatch'} if hints else {'status': 'success'}

        with patch('retrorecomp.batch._convert_one', side_effect=convert):
            result = batch._convert_in_budget(1, 0, item, 1, None, None, None, None, [], messages.append, {})
        self.assertEqual(seen, [True, False])
        self.assertEqual(result['status'], 'success')
        self.assertTrue(result['imported_hints_rejected'])
        self.assertEqual(knowledge.imported_record('md', sha), {})
        rejected = json.loads(self.bank.with_name('imported-rejected.json').read_text(encoding='utf-8'))
        self.assertEqual((rejected[0]['rom_sha256'], rejected[0]['reason']), (sha, 'reference mismatch'))
        # A failure the hints did not cause keeps them.
        knowledge_exchange.import_knowledge(self.write('again.rrknowledge', self.document(
            {'md': {sha: md([0x200])}})))
        with patch('retrorecomp.batch._convert_one', return_value={'status': 'error', 'message': 'no'}):
            self.assertEqual(batch._convert_in_budget(1, 0, item, 1, None, None, None, None, [],
                                                      messages.append, {})['status'], 'error')
        self.assertTrue(knowledge.imported_record('md', sha))

    def test_a_step_past_its_time_limit_never_sets_the_imported_hints_aside(self):
        """Under a busy PC a replay can run out of time and pass again on the retry: that says nothing about the hints."""
        from retrorecomp import batch
        sha = hashlib.sha256(b'cartridge').hexdigest()
        knowledge_exchange.import_knowledge(self.write('share.rrknowledge', self.document(
            {'md': {sha: md([0x200])}})))
        item = SimpleNamespace(system='md', sha256=sha, title='Shared')
        messages, calls = [], []

        def convert(*args):
            hints = knowledge.imported_record('md', sha)
            calls.append(bool(hints))
            return ({'status': 'error', 'message': 'timed out', 'timed_out': True} if hints
                    else {'status': 'success'})

        with patch('retrorecomp.batch._convert_one', side_effect=convert):
            result = batch._convert_in_budget(1, 0, item, 1, None, None, None, None, [], messages.append, {})
        self.assertEqual(calls, [True, False])          # still converted once more without them
        self.assertEqual(result['status'], 'success')
        self.assertNotIn('imported_hints_rejected', result)
        self.assertTrue(knowledge.imported_record('md', sha))
        self.assertFalse(self.bank.with_name('imported-rejected.json').exists())
        self.assertTrue(any('kept' in message for message in messages), messages)

    def test_export_holds_only_new_qualified_hints_without_paths(self):
        data = bytes(range(256)) * 256
        rom = SimpleNamespace(sha256=hashlib.sha256(data).hexdigest(), data=data)
        source = self.root / 'ROMS/Fixture (Europe).md'
        source.parent.mkdir(); source.write_bytes(data)
        moved = SimpleNamespace(system='md', identity=rom.sha256, title='Fixture', source='', report='r')
        games = [moved,
                 SimpleNamespace(system='md', identity='0' * 64, title='Missing', source=str(self.root / 'none.md'), report='r'),
                 SimpleNamespace(system='md', identity='2' * 64, title='Old engine', source=str(source), report=''),
                 SimpleNamespace(system='msx', identity='1' * 64, title='Computer', source=str(source), report='')]
        bundled = {'schema': 1, 'consoles': {'md': {rom.sha256: md([0x200])}}}
        profile = SimpleNamespace(read_rom=lambda path: rom)
        qualified = {('md', rom.sha256): {}, ('md', '0' * 64): {}}
        destination = self.root / 'mine.rrknowledge'
        located = []

        def locate(pending):
            # Only qualified games are looked up; the moved one is found again.
            located.append([game.title for game in pending])
            return {('md', rom.sha256): source}

        def export(record):
            with patch('retrorecomp.knowledge.qualified_bank', return_value=bundled['consoles']), \
                    patch('retrorecomp.knowledge_document.profile_for_path', return_value=profile), \
                    patch('retrorecomp.knowledge_document.qualified_reports', return_value=qualified), \
                    patch('retrorecomp.knowledge_document.engines', return_value={'md': ENGINE}), \
                    patch('retrorecomp.knowledge_document.build_record', return_value=record):
                return knowledge_exchange.export_knowledge(games, destination, locate)

        summary = export(md([0x200]))
        self.assertEqual(located, [['Fixture', 'Missing']])
        self.assertEqual({k: summary['omitted'][k] for k in ('already_known', 'missing_rom', 'unqualified')},
                         {'already_known': 1, 'missing_rom': 1, 'unqualified': 1})
        self.assertEqual(summary['games'], 0)
        # Converted with nothing new: kept apart for an account upload (online.pending), never exported;
        # its level is the deepest discovery the report completed.
        qualified[('md', rom.sha256)] = {'scan_level': 'quick', 'upgrade': {'discovery': {'scan_level': 'extended'}}}
        with patch('retrorecomp.knowledge.qualified_bank', return_value=bundled['consoles']), \
                patch('retrorecomp.knowledge_document.profile_for_path', return_value=profile), \
                patch('retrorecomp.knowledge_document.qualified_reports', return_value=qualified), \
                patch('retrorecomp.knowledge_document.engines', return_value={'md': ENGINE}), \
                patch('retrorecomp.knowledge_document.build_record', return_value=md([0x200])):
            found = knowledge_exchange.collect_knowledge(games, locate)
        self.assertEqual(found['converted'], {'md': {rom.sha256: {
            'engine': ENGINE, 'rom_bytes': 0x10000, 'level': 'extended', 'title': 'Fixture'}}})
        self.assertEqual(found['payload']['consoles'], {})
        qualified[('md', rom.sha256)] = {}
        summary = export(md([0x200, 0x300]))
        self.assertEqual(summary['consoles'], {'md': 1})
        document = knowledge_exchange.read_exchange(destination)
        self.assertEqual(document['titles'], {'md': {rom.sha256: 'Fixture'}})
        self.assertEqual(document['knowledge']['consoles']['md'][rom.sha256]['rom_entries'], [[0x200], [0x300]])
        text = gzip.decompress(destination.read_bytes()).decode('ascii')
        self.assertNotIn('ROMS', text)
        self.assertNotIn(str(self.root).replace('\\', '/'), text.replace('\\\\', '/'))


class SchemaOneWritersTests(unittest.TestCase):
    """The writers read the schema 1 view and write schema 1: they never drop a game it cannot hold."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.imported = self.root / 'datas/knowledge/imported.json.gz'
        self.qualified = self.imported.with_name('qualified.json.gz')
        for item in (patch('retrorecomp.knowledge.imported_path', return_value=self.imported),
                     patch('retrorecomp.knowledge_document.imported_path', return_value=self.imported), patch('retrorecomp.knowledge_base_archive.imported_path', return_value=self.imported)):
            item.start()
            self.addCleanup(item.stop)
        self.addCleanup(imported_store._checked.cache_clear)

    def bank(self, path, with_cps1):
        from tests.test_paths_schema import FIXTURES, cps1_document
        from retrorecomp import path_profiles
        system, identity, record = FIXTURES['md']
        document = path_profiles.bank_to_v3({'schema': 1, 'consoles': {system: {identity: record}}})
        if with_cps1:
            cps1 = cps1_document()
            document['games'][cps1['game']] = cps1
        knowledge.write_packed(path, document)
        return path.read_bytes(), (system, identity, record)

    def test_every_writer_refuses_a_schema_3_bank_holding_a_game_without_a_schema_1_form(self):
        before, (system, identity, record) = self.bank(self.imported, with_cps1=True)
        with self.assertRaisesRegex(ValueError, 'schema 3 bank'):
            knowledge.discard_imported(system, identity, 'failed')
        with self.assertRaisesRegex(ValueError, 'schema 3 bank'):
            knowledge_exchange._import_document({'knowledge': {'schema': 1, 'consoles': {}}, 'observations': {}})
        self.assertEqual(self.imported.read_bytes(), before)
        self.assertFalse((self.imported.parent / 'imported-rejected.json').exists())
        qualified, _ = self.bank(self.qualified, with_cps1=True)
        with self.assertRaisesRegex(ValueError, 'schema 3 bank'):
            knowledge_exchange.write_qualified_bank({system: {identity: record}})
        self.assertEqual(self.qualified.read_bytes(), qualified)

    def test_a_schema_3_bank_whose_games_all_have_a_schema_1_form_is_still_rewritten(self):
        _, (system, identity, record) = self.bank(self.qualified, with_cps1=False)
        knowledge_exchange.write_qualified_bank({system: {identity: record}})
        self.assertEqual(knowledge.read(self.qualified), {'schema': 1, 'consoles': {system: {identity: record}}})
        self.bank(self.imported, with_cps1=False)
        self.assertTrue(knowledge.discard_imported(system, identity, 'failed'))
        self.assertEqual(imported_store.whole_bank(), {'schema': 1, 'consoles': {}})


class RawObservationTests(unittest.TestCase):
    """Raw gameplay observations travel as ROM positions, never ROM bytes."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bank = self.root / 'datas/knowledge/imported.json.gz'
        self.library = self.root / 'library'
        self.patches = [patch('retrorecomp.knowledge.imported_path', return_value=self.bank),
                        patch('retrorecomp.knowledge_document.imported_path', return_value=self.bank), patch('retrorecomp.knowledge_base_archive.imported_path', return_value=self.bank),
                        patch('retrorecomp.library.library_root', side_effect=lambda system: self.library / system),
                        patch('retrorecomp.knowledge_document.engines', return_value={'md': ENGINE})]
        for item in self.patches:
            item.start()
        data = b''.join(hashlib.sha256(n.to_bytes(4, 'little')).digest() for n in range(2048))
        self.rom = SimpleNamespace(sha256=hashlib.sha256(data).hexdigest(), data=data)
        self.source = self.root / 'Game.md'
        self.source.write_bytes(data)
        from retrorecomp.feedback import Observation, encode, private_file
        self.in_rom = Observation(6, 0xff0000, 0, data[0x1234:0x1240])   # RAM code copied from the ROM
        self.ram_only = Observation(6, 0xff0100, 0, b'\xde\xad\xbe\xef\x01\x02')
        target = private_file('md', self.rom.sha256)
        target.parent.mkdir(parents=True)
        target.write_bytes(encode([self.in_rom, self.ram_only], 'md', self.rom.sha256))

    def tearDown(self):
        for item in self.patches:
            item.stop()
        imported_store._checked.cache_clear()
        imported_store._read_file.cache_clear()
        self.temp.cleanup()

    def game(self, watch='', status='new_hints'):
        return SimpleNamespace(system='md', identity=self.rom.sha256, title='Shared game', source=str(self.source),
                               report='', status=status, watch=watch)

    def export(self, name='mine.rrknowledge'):
        profile = SimpleNamespace(read_rom=lambda path: self.rom)
        with patch('retrorecomp.knowledge_document.profile_for_path', return_value=profile), \
                patch('retrorecomp.knowledge.qualified_bank', return_value={}):
            return knowledge_exchange.export_knowledge([self.game()], self.root / name)

    def test_only_rom_positions_are_shared(self):
        rows, ram_only = knowledge_exchange.shareable_observations('md', self.rom.sha256, self.rom)
        self.assertEqual((rows, ram_only), ([[6, 0xff0000, 0, 12, 0x1234]], 1))
        summary = self.export()
        self.assertEqual((summary['observation_count'], summary['omitted']['ram_only']), (1, 1))
        text = gzip.decompress((self.root / 'mine.rrknowledge').read_bytes()).decode('ascii')
        self.assertNotIn(self.in_rom.data.hex(), text)
        self.assertNotIn(str(self.root).replace('\\', '/'), text.replace('\\\\', '/'))

    def test_a_record_of_20000_rows_shares_at_most_the_limit_and_the_document_imports(self):
        from retrorecomp.feedback import Observation, encode, private_file, records
        from retrorecomp.knowledge import OBSERVATION_LIMIT
        data = bytes(self.rom.data)
        # 20,000 rows with a ROM position (3 bytes apart, 8 bytes each), newest first, then the two of setUp.
        local = [Observation(5, 0x200 + 2 * n, 0, data[3 * n:3 * n + 8]) for n in range(20000)]
        private_file('md', self.rom.sha256).write_bytes(encode(local + [self.ram_only], 'md', self.rom.sha256))
        rows, ram_only = knowledge_exchange.shareable_observations('md', self.rom.sha256, self.rom)
        self.assertEqual((len(rows), ram_only), (OBSERVATION_LIMIT, 0))
        self.assertEqual(rows, sorted(rows))
        self.assertEqual({row[1] for row in rows}, {0x200 + 2 * n for n in range(OBSERVATION_LIMIT)}, 'the newest rows first')
        summary = self.export()
        self.assertEqual(summary['observation_count'], OBSERVATION_LIMIT)
        shared = self.root / 'mine.rrknowledge'
        private_file('md', self.rom.sha256).unlink()        # another player, same cartridge
        self.assertEqual(knowledge_exchange.preview_import(shared)['discoveries'], OBSERVATION_LIMIT)
        self.assertEqual(knowledge_exchange.import_knowledge(shared)['new'], 1)
        self.assertEqual(len(records('md', self.rom.sha256, 5, self.rom)), OBSERVATION_LIMIT)

    def test_a_record_of_work_ram_rows_costs_a_bounded_number_of_searches_of_the_rom(self):
        from retrorecomp.feedback import Observation, encode, private_file
        from retrorecomp.knowledge import OBSERVATION_LIMIT
        # 10,000 work-RAM rows that are nowhere in the ROM come first: each would cost a full search, so the walk
        # gives up after twice the sharing limit of rows looked at, and the ROM rows behind them stay local.
        ram = [Observation(6, 0xff0000 + n, 0, b'\xde\xad\xbe\xef' + n.to_bytes(2, 'big')) for n in range(10000)]
        private_file('md', self.rom.sha256).write_bytes(encode(ram + [self.in_rom], 'md', self.rom.sha256))
        rows, ram_only = knowledge_exchange.shareable_observations('md', self.rom.sha256, self.rom)
        self.assertEqual((rows, ram_only), ([], 2 * OBSERVATION_LIMIT))

    def test_imported_observations_rebuild_from_the_players_rom(self):
        from retrorecomp.feedback import records, private_file
        self.export()
        private_file('md', self.rom.sha256).unlink()        # another player, same cartridge
        shared = self.root / 'mine.rrknowledge'
        self.assertEqual(knowledge_exchange.preview_import(shared)['discoveries'], 1)
        self.assertEqual(knowledge_exchange.import_knowledge(shared)['new'], 1)
        self.assertEqual(knowledge_exchange.preview_import(shared)['discoveries'], 0)
        self.assertEqual(records('md', self.rom.sha256), [])
        self.assertEqual(records('md', self.rom.sha256, 6, self.rom), [self.in_rom])
        with knowledge.imported_set_aside('md', self.rom.sha256):
            self.assertEqual(records('md', self.rom.sha256, 6, self.rom), [])
        from retrorecomp.compilation_inputs import knowledge_stamp
        before = knowledge_stamp('md', self.rom.sha256)
        self.assertTrue(knowledge.discard_imported('md', self.rom.sha256, 'failed'))
        self.assertEqual(records('md', self.rom.sha256, 6, self.rom), [])
        self.assertNotEqual(knowledge_stamp('md', self.rom.sha256), before)

    def test_reconverted_games_share_hints_not_raw_observations(self):
        game = self.game(status='covered')                    # feedback consumed by a conversion
        profile = SimpleNamespace(read_rom=lambda path: self.rom)
        with patch('retrorecomp.knowledge_document.profile_for_path', return_value=profile):
            summary = knowledge_exchange.collect_knowledge([game])
        self.assertEqual((summary['observation_count'], summary['omitted']['unqualified']), (0, 1))

    def test_unchanged_games_come_from_the_cache_and_sharing_is_tracked(self):
        profile = SimpleNamespace(read_rom=lambda path: self.rom)
        with patch('retrorecomp.knowledge_document.profile_for_path', return_value=profile) as reader:
            first = knowledge_exchange.collect_knowledge([self.game(watch='files-v1')])
            again = knowledge_exchange.collect_knowledge([self.game(watch='files-v1')])
            self.assertEqual(reader.call_count, 1)
            self.assertEqual(again['observations'], first['observations'])
            knowledge_exchange.collect_knowledge([self.game(watch='files-v2')])
            self.assertEqual(reader.call_count, 2)
        key = f'md:{self.rom.sha256}'
        # A new converter version that changes no engine keeps the cache (1.5.5);
        # emptying it (Options › Disk space) makes the next count read the game again.
        with patch('retrorecomp.knowledge_document.profile_for_path', return_value=profile) as reader, \
                patch('retrorecomp.knowledge_document.__version__', '9.9.9'):
            steps = []
            knowledge_exchange.collect_knowledge([self.game(watch='files-v2')],
                                                 progress=lambda *step: steps.append(step))
            self.assertEqual((reader.call_count, steps), (0, []))
            self.assertTrue(knowledge_exchange.clear_discoveries_cache())
            self.assertFalse(knowledge_exchange.clear_discoveries_cache())
            knowledge_exchange.collect_knowledge([self.game(watch='files-v2')],
                                                 progress=lambda *step: steps.append(step))
            self.assertEqual(reader.call_count, 1)
            self.assertEqual(steps, [('games', 0, 1)])
        self.assertEqual(knowledge_exchange.pending_since_shared('account', first), [key])
        knowledge_exchange.mark_shared('account', first)
        self.assertEqual(knowledge_exchange.pending_since_shared('account', first), [])
        self.assertEqual(knowledge_exchange.pending_since_shared('file', first), [key])



class DiscoveryCountCacheTests(unittest.TestCase):
    """A count after a batch costs what the batch changed, with the same result as a count from scratch."""

    COUNT = 6

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bank = self.root / 'datas/knowledge/imported.json.gz'
        self.roms, self.reads, self.located, self.steps = {}, [], [], []
        self.games, self.qualified = [], {}
        for number in range(self.COUNT):
            data = hashlib.sha256(bytes([number])).digest() * 64
            rom = SimpleNamespace(sha256=hashlib.sha256(data).hexdigest(), data=data, number=number)
            source = self.root / f'ROMS/Game {number}.md'
            source.parent.mkdir(exist_ok=True)
            source.write_bytes(data)
            self.roms[str(source)] = rom
            self.qualified[('md', rom.sha256)] = {}
            self.games.append(self.game(rom, source, f'v1-{number}'))
        self.patches = [patch('retrorecomp.knowledge.imported_path', return_value=self.bank),
                        patch('retrorecomp.knowledge_document.imported_path', return_value=self.bank), patch('retrorecomp.knowledge_base_archive.imported_path', return_value=self.bank),
                        patch('retrorecomp.knowledge_document.engines', return_value={'md': ENGINE}),
                        patch('retrorecomp.knowledge_exchange._bundled', return_value={}), patch('retrorecomp.knowledge_document._bundled', return_value={}),
                        patch('retrorecomp.knowledge_document.profile_for_path', side_effect=self.profile),
                        patch('retrorecomp.knowledge_document.qualified_reports', side_effect=lambda reports: self.qualified),
                        patch('retrorecomp.knowledge_document.build_record', side_effect=self.record)]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        imported_store._checked.cache_clear()
        self.temp.cleanup()

    def game(self, rom, source, watch, status='no_hints'):
        return SimpleNamespace(system='md', identity=rom.sha256, title=f'Game {rom.number}', source=str(source) if source else '',
                               report='report', status=status, watch=watch)

    def profile(self, path, system):
        def read(path):
            self.reads.append(Path(path).name)
            return self.roms[str(path)]
        return SimpleNamespace(read_rom=read)

    def record(self, rom, system, report, engine, omitted):
        # The learned paths of the game: report['paths'] (numbers) or its own number.
        return md(report.get("paths", [0x200 + 2 * rom.number]))

    def locate(self, pending):
        self.located.append(sorted(game.title for game in pending))
        return {}

    def count(self, games=None, context='folders-1'):
        self.reads.clear(), self.located.clear(), self.steps.clear()
        return knowledge_exchange.collect_knowledge(self.games if games is None else games, self.locate, context,
                                                    progress=lambda *step: self.steps.append(step))

    def scratch(self, games=None, context='folders-1'):
        """The count the old way: nothing cached, every game examined again."""
        knowledge_exchange.clear_discoveries_cache()
        return self.count(games, context)

    def assertSameCount(self, cached, scratch):
        for key in ('games', 'consoles', 'discoveries', 'omitted', 'observations', 'payload', 'titles', 'levels',
                    'converted', 'schema3_only_found'):
            self.assertEqual(cached[key], scratch[key], key)

    def test_a_second_count_examines_no_game_and_leaves_the_cache_file_alone(self):
        first = self.count()
        self.assertEqual((len(self.reads), len(self.steps)), (self.COUNT, self.COUNT + 1), 'the ROMs, then each game')
        self.assertEqual(first['games'], self.COUNT)
        stamp = knowledge_exchange._cache_path().stat().st_mtime_ns
        again = self.count()
        self.assertEqual((self.reads, self.located, self.steps), ([], [], []))
        self.assertSameCount(again, first)
        self.assertEqual(knowledge_exchange._cache_path().stat().st_mtime_ns, stamp, 'nothing changed: no rewrite')

    def test_a_batch_of_one_examines_that_game_alone(self):
        self.count()
        old = self.games[2]
        self.games[2] = self.game(self.roms[old.source], old.source, 'v2-2', status='new_hints')
        self.qualified[('md', old.identity)] = {'paths': [0x200, 0x2222]}   # its learned paths changed
        cached = self.count()
        self.assertEqual((self.reads, self.located, self.steps),
                         (['Game 2.md'], [['Game 2']], [('roms', 0, 1), ('games', 0, 1)]))
        self.assertEqual(cached['payload']['consoles']['md'][old.identity]['rom_entries'], [[0x200], [0x2222]])
        self.assertSameCount(cached, self.scratch())

    def test_a_game_whose_rom_moved_is_found_again_only_when_its_files_changed(self):
        self.count()
        moved = self.games[1]
        new_place = self.root / 'ROMS/elsewhere.md'
        new_place.write_bytes(Path(moved.source).read_bytes())
        self.roms[str(new_place)] = self.roms[moved.source]
        Path(moved.source).unlink()
        rom = self.roms[str(new_place)]
        self.games[1] = self.game(rom, '', 'v1-1')      # its source is unknown now, its files are the same
        found = lambda pending: {('md', moved.identity): new_place}
        with patch.object(self, 'locate', side_effect=found) as locate:
            cached = self.count()
            self.assertEqual((self.reads, locate.call_count), ([], 0), 'cached: no ROM is located or read')
            self.games[1] = self.game(rom, '', 'v2-1')  # a conversion rewrote its files
            self.count()
            self.assertEqual((self.reads, locate.call_count), (['elsewhere.md'], 1))
            self.assertSameCount(cached, self.scratch())

    def test_a_removed_game_leaves_the_count_and_the_cache(self):
        self.count()
        gone = self.games.pop(3)
        cached = self.count()
        self.assertEqual((self.reads, self.steps), ([], []))
        self.assertNotIn(gone.identity, cached['payload']['consoles']['md'])
        self.assertNotIn(f'md:{gone.identity}', knowledge_exchange._load_cache())
        self.assertSameCount(cached, self.scratch())

    def test_another_rom_folder_setting_counts_every_game_again(self):
        self.count()
        cached = self.count(context='folders-2')
        self.assertEqual(len(self.reads), self.COUNT)
        self.assertSameCount(cached, self.scratch(context='folders-2'))

    def test_a_count_that_stops_on_an_error_keeps_what_it_counted(self):
        def failing(path, system):
            reader = self.profile(path, system)
            if Path(path).name == 'Game 4.md':
                return SimpleNamespace(read_rom=lambda path: (_ for _ in ()).throw(KeyError('a broken record')))
            return reader
        with patch('retrorecomp.knowledge_document.profile_for_path', side_effect=failing):
            with self.assertRaises(KeyError):
                self.count()
        self.assertEqual(len(knowledge_exchange._load_cache()), 4, 'the four games counted before it are kept')
        cached = self.count()
        self.assertEqual(sorted(self.reads), ['Game 4.md', 'Game 5.md'])
        self.assertSameCount(cached, self.scratch())

    def test_the_payload_is_still_checked_for_what_was_counted_and_bounded_as_a_whole(self):
        self.qualified[('md', self.games[0].identity)] = {'paths': [0x200, -1]}        # not a valid row
        with self.assertRaises(ValueError):
            self.count()
        self.qualified[('md', self.games[0].identity)] = {}
        self.count()
        with patch('retrorecomp.path_profiles.GAMES_PER_SYSTEM', self.COUNT - 1):
            with self.assertRaises(ValueError):
                self.count()

    def test_the_count_says_why_each_game_was_counted_again(self):
        first = self.count()
        self.assertEqual(first['recount'], {'reasons': {'no_cache_file': self.COUNT}, 'samples': {}, 'kept': 0})
        self.assertEqual(self.count()['recount'], {'reasons': {}, 'samples': {}, 'kept': self.COUNT})
        # Four stat signatures, as compiled_games.watch_signature writes them: the report of game 0 changed,
        # the executable of game 1, the status of game 2, and game 3 is new to the cache.
        for number in range(self.COUNT):
            self.games[number].watch = f'1:1|2:2|-|{number}'
        self.count()
        self.games[0].watch = '1:1|2:9|-|0'
        self.games[1].watch = '9:9|2:2|-|1'
        self.games[2].status = 'covered'
        cache = knowledge_exchange._load_cache()
        del cache[f'md:{self.games[3].identity}']
        knowledge_exchange._save_cache(cache)
        recount = self.count()['recount']
        self.assertEqual(recount['reasons'], {'watch:report': 1, 'watch:executable': 1, 'status': 1, 'no_entry': 1})
        self.assertEqual((recount['kept'], recount['samples']['watch:report']), (2, ['Game 0']))
        self.assertEqual(self.count(context='folders-2')['recount']['reasons'], {'context': self.COUNT})
        with patch('retrorecomp.knowledge_document.engines', return_value={'md': OTHER}):
            self.assertEqual(self.count(context='folders-2')['recount']['reasons'], {'engine': self.COUNT})
        self.games[5].watch = ''
        self.assertEqual(self.count(context='folders-2')['recount']['reasons'], {'engine': self.COUNT - 1, 'no_watch': 1})
        knowledge_exchange._cache_path().write_bytes(b'not a cache')
        self.assertEqual(self.count()['recount']['reasons'], {'cache_unreadable': self.COUNT})
        line = knowledge_exchange.recount_line({'reasons': {'watch:report': 2, 'context': 1}, 'samples': {'watch:report': ['A']}, 'kept': 7})
        self.assertEqual(line, 'Discoveries count: 3 of 10 games counted again (context 1, watch:report 2), 7 kept [watch:report: A]')

    def test_a_cache_of_another_schema_is_named(self):
        self.count()
        with patch('retrorecomp.knowledge_document.CACHE_SCHEMA', 99):
            self.assertEqual(self.count()['recount']['reasons'], {'cache_schema': self.COUNT})

    def test_the_collector_of_the_interface_and_the_command_line_logs_the_line(self):
        from retrorecomp import base_sync
        inventory = SimpleNamespace(snapshot=lambda: self.games)
        lines = []
        with patch('retrorecomp.compiled_games.refresh_changed', return_value=0):
            base_sync.discoveries_collector(inventory, {'rom_paths': {}}, [], None, log=lines.append)()
            base_sync.discoveries_collector(inventory, {'rom_paths': {}}, [], None, log=lines.append)()
            base_sync.discoveries_collector(inventory, {'rom_paths': {}}, [], None)()   # no log asked: nothing breaks
        self.assertEqual(len(lines), 2)
        self.assertIn(f'{self.COUNT} of {self.COUNT} games counted again (no_cache_file {self.COUNT}), 0 kept', lines[0])
        self.assertIn(f'0 of {self.COUNT} games counted again (none), {self.COUNT} kept', lines[1])

    def test_the_window_and_the_command_line_share_one_cache(self):
        from retrorecomp import base_sync
        from retrorecomp.rom_sources import rom_folders
        inventory = SimpleNamespace(snapshot=lambda: self.games)
        relative = {'rom_paths': {'md': 'ROMS/md'}}             # as the saved preferences write a folder inside Export
        absolute = {'rom_paths': {system: str(path) for system, path in rom_folders(relative).items()}}   # as the window holds it
        lines = []
        with patch('retrorecomp.compiled_games.refresh_changed', return_value=0):
            base_sync.discoveries_collector(inventory, relative, [], None, log=lines.append)()
            base_sync.discoveries_collector(inventory, absolute, [], None, log=lines.append)()
        self.assertIn(f'0 of {self.COUNT} games counted again (none)', lines[1])


class DiscoveryPathTests(unittest.TestCase):
    """Keys of the online leaderboard: only what the bundled snapshot lacks."""
    def document(self, record, rows=()):
        observations = {'gb': {'f' * 64: [list(row) for row in rows]}} if rows else {}
        return {'knowledge': {'schema': 1, 'consoles': {'md': {'a' * 64: record}}}, 'observations': observations}

    def test_new_hints_and_observations_become_keys(self):
        bundled = md([0x200, 0x300])
        with patch('retrorecomp.knowledge_exchange._bundled', side_effect=lambda s, i: bundled if s == 'md' else {}), patch('retrorecomp.knowledge_document._bundled', side_effect=lambda s, i: bundled if s == 'md' else {}):
            paths = knowledge_exchange.discovery_paths(self.document(md([0x200, 0x300, 0x400]),
                                                                     [(2, 0x4000, 1, 3, 9), (2, 0x4000, 1, 3, 77)]))
        game = paths[('md', 'a' * 64)]
        self.assertTrue(game['known'])
        self.assertEqual(len(game['hints']), 1, 'bundled hints are not discoveries')
        self.assertTrue(all(len(key) == 16 for key in game['hints']))
        played = paths[('gb', 'f' * 64)]
        self.assertFalse(played['known'])
        self.assertEqual(len(played['observations']), 1, 'the ROM offset is not part of the path')
        # Same path, same key, whoever sends it.
        with patch('retrorecomp.knowledge_exchange._bundled', return_value={}), patch('retrorecomp.knowledge_document._bundled', return_value={}):
            again = knowledge_exchange.discovery_paths(self.document(md([0x400])))
        self.assertEqual(again[('md', 'a' * 64)]['hints'], game['hints'])

    def test_a_single_number_entry_becomes_a_key(self):
        # A Game Boy Advance root is one number, not a tuple: 1.9.0 raised « 'int' object is not iterable » here and
        # held every automatic send of a player with new GBA roots.
        document = {'knowledge': {'schema': 1, 'consoles': {'gba': {'b' * 64: {}}}}, 'observations': {}}
        with patch('retrorecomp.knowledge_exchange._bundled', return_value={}), patch('retrorecomp.knowledge_document._bundled', return_value={}),                 patch('retrorecomp.knowledge_document._entries',
                      return_value={('gba_root', 330549), ('gba_span', (4, 8))}):
            paths = knowledge_exchange.discovery_paths(document)
        hints = paths[('gba', 'b' * 64)]['hints']
        self.assertEqual(len(hints), 2)
        self.assertIn(knowledge_exchange._path_key(['gba_root', 330549]), hints)
        self.assertIn(knowledge_exchange._path_key(['gba_span', [4, 8]]), hints)

    def test_a_new_game_cannot_flood_the_board(self):
        with patch('retrorecomp.knowledge_exchange._bundled', return_value={}), patch('retrorecomp.knowledge_document._bundled', return_value={}):
            paths = knowledge_exchange.discovery_paths(self.document(md(range(0x200, 0x200 + 2 * 5000, 2))))
        game = paths[('md', 'a' * 64)]
        self.assertFalse(game['known'])
        self.assertEqual(len(game['hints']), knowledge_exchange.PATH_LIMIT)
        self.assertEqual(game['hints'], sorted(game['hints']))


ROM_ID = 'a' * 64


def big(first, count):
    """A valid Mega Drive record with `count` distinct entries from `first` (an even address)."""
    return {'engine': ENGINE, 'rom_bytes': 0x400000, 'rom_entries': [[first + 2 * n] for n in range(count)]}


def watch_row(address, offset=0):
    return [6, 0xff0000 + address, 0, 4, offset]


def document(records=None, observations=None):
    return {'knowledge': {'schema': 1, 'consoles': {'md': records} if records else {}},
            'observations': {'md': observations} if observations else {}, 'titles': {}, 'converter': ''}


class DroppedCountTests(unittest.TestCase):
    """What an import leaves out is counted, never dropped silently: the valid rows lost to a bound
    apart from the invalid or duplicate rows refused. No ROM, no network: an in-memory exchange."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bank = self.root / 'datas/knowledge/imported.json.gz'
        self.patches = [patch('retrorecomp.knowledge.imported_path', return_value=self.bank),
                        patch('retrorecomp.knowledge_document.imported_path', return_value=self.bank), patch('retrorecomp.knowledge_base_archive.imported_path', return_value=self.bank),
                        patch('retrorecomp.library.library_root', side_effect=lambda system: self.root / 'library' / system),
                        patch('retrorecomp.knowledge_exchange._bundled', return_value={}), patch('retrorecomp.knowledge_document._bundled', return_value={}),
                        patch('retrorecomp.knowledge_document.engines', return_value={'md': ENGINE})]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        imported_store._checked.cache_clear()
        imported_store._read_file.cache_clear()
        self.temp.cleanup()

    def counted(self, outcome, **expected):
        """`outcome['dropped']` holds every key, zero but for `expected`."""
        self.assertEqual(set(outcome['dropped']), set(knowledge_exchange.DROPPED_KEYS))
        self.assertEqual(outcome['dropped'], {**knowledge_exchange.new_dropped(), **expected})

    def fetched(self, records=(), observations=(), system='md', identity=ROM_ID):
        return knowledge_exchange.import_fetched(
            {f'{system}:{identity}': {'records': list(records), 'observations': list(observations)}})

    def test_a_clean_fetch_counts_nothing(self):
        outcome = self.fetched([md([0x200, 0x300])], [watch_row(1), watch_row(2)])
        self.assertEqual(outcome['accepted'][f'md:{ROM_ID}'], {'records': 1, 'observations': 2})
        self.counted(outcome)

    def test_rows_past_a_fields_bound_are_counted_when_a_record_is_salvaged(self):
        # The record fails as a whole (one malformed row), so its good rows are salvaged one by one;
        # the field's bound is lowered to 5 so the test needs no 65,000 rows.
        record = {**big(0x200, 8), 'rom_entries': [*big(0x200, 8)['rom_entries'], ['not a row']]}
        with patch('retrorecomp.knowledge_document.FIELDS', {'md': {'rom_entries': (1, 5)}}):
            outcome = self.fetched([record])
        self.assertEqual(outcome['accepted'][f'md:{ROM_ID}']['records'], 1)
        self.counted(outcome, record_rows_over_limit=3, record_rows_invalid=1)
        self.assertEqual(len(imported_store.whole_bank()['consoles']['md'][ROM_ID]['rom_entries']), 5)

    def test_rows_dropped_from_a_rejected_record_are_not_counted_twice(self):
        outcome = self.fetched([{'engine': 5, 'rom_bytes': 0x10000, 'rom_entries': [[0x200]]}, 'a record', None])
        self.assertEqual(outcome['accepted'][f'md:{ROM_ID}']['records'], 0)
        self.counted(outcome, records_invalid=3)

    def test_a_record_that_cannot_join_the_union_is_counted(self):
        # Each record is valid alone; together they exceed the 65,536 entries a field may hold.
        outcome = self.fetched([big(0x200, 40000), big(0x200 + 2 * 50000, 40000)])
        self.assertEqual(outcome['accepted'][f'md:{ROM_ID}']['records'], 2)
        self.counted(outcome, records_over_bounds=1)
        self.assertEqual(len(imported_store.whole_bank()['consoles']['md'][ROM_ID]['rom_entries']), 40000)

    def test_observations_invalid_duplicate_and_over_the_limit_are_counted(self):
        limit = knowledge.OBSERVATION_LIMIT
        rows = [watch_row(n) for n in range(limit + 3)]
        rows += [watch_row(0, offset=9), watch_row(1, offset=9)]   # the same observation, another ROM offset
        rows += [[999, 1, 0, 4, 0], 'a row', [6, 1, 0, 99, 0]]      # unknown kind, not a list, too long
        outcome = self.fetched(observations=rows)
        self.assertEqual(outcome['accepted'][f'md:{ROM_ID}']['observations'], limit)
        self.counted(outcome, observations_over_limit=3, observations_duplicate=2, observations_invalid=3)

    def test_observations_of_machines_that_share_none_are_not_a_loss(self):
        outcome = self.fetched(observations=[watch_row(1)], system='ng', identity='b' * 64)
        self.counted(outcome)

    def test_the_bank_bound_on_games_is_counted(self):
        records = {'1' * 64: md([0x200]), '2' * 64: md([0x300]), '3' * 64: md([0x300])}
        with patch('retrorecomp.knowledge_exchange.CONSOLE_LIMIT', 1), patch('retrorecomp.knowledge_document.CONSOLE_LIMIT', 1):
            outcome = knowledge_exchange._import_document(document(records))
        self.assertEqual((outcome['new'], outcome['unchanged']), (1, 2))
        self.counted(outcome, games_over_limit=2)

    def test_a_full_bank_is_not_a_loss_when_the_game_brings_nothing_new(self):
        with patch('retrorecomp.knowledge_exchange.CONSOLE_LIMIT', 1), patch('retrorecomp.knowledge_document.CONSOLE_LIMIT', 1):
            knowledge_exchange._import_document(document({'1' * 64: md([0x200])}))
            bundled = {'engine': ENGINE, 'rom_bytes': 0x10000, 'rom_entries': [[0x300]]}
            with patch('retrorecomp.knowledge_exchange._bundled', return_value=bundled), patch('retrorecomp.knowledge_document._bundled', return_value=bundled):
                outcome = knowledge_exchange._import_document(document({'2' * 64: md([0x300])}))
        self.assertEqual(outcome['unchanged'], 1)
        self.counted(outcome)

    def test_a_union_over_a_fields_bound_is_counted_and_the_bank_keeps_what_it_had(self):
        self.counted(knowledge_exchange._import_document(document({ROM_ID: big(0x200, 40000)})))
        outcome = knowledge_exchange._import_document(document({ROM_ID: big(0x200 + 2 * 50000, 40000)}))
        self.assertEqual(outcome['unchanged'], 1)
        self.counted(outcome, records_over_bounds=1)
        self.assertEqual(len(imported_store.whole_bank()['consoles']['md'][ROM_ID]['rom_entries']), 40000)

    def test_observations_past_the_banks_bound_for_a_game_are_counted(self):
        limit = knowledge.OBSERVATION_LIMIT
        first = [watch_row(n) for n in range(limit - 100)]
        self.counted(knowledge_exchange._import_document(document(observations={ROM_ID: first})))
        more = [watch_row(n) for n in range(limit - 100, limit + 50)]
        outcome = knowledge_exchange._import_document(document(observations={ROM_ID: more}))
        self.assertEqual(outcome['enriched'], 1)
        self.counted(outcome, observations_over_limit=50)
        self.assertEqual(len(imported_store.whole_observations()['md'][ROM_ID]), limit)

    def test_the_document_stage_drops_join_the_fetched_ones(self):
        limit = knowledge.OBSERVATION_LIMIT
        self.fetched(observations=[watch_row(n) for n in range(limit - 10)])
        # Second call: 40 rows already in the bank (not new, so not lost), 40 new ones of which 10 fit,
        # one malformed row. The call's own bound keeps all 80; the bank's bound cuts the 30 beyond it.
        outcome = self.fetched(observations=[watch_row(n) for n in range(limit - 50, limit + 30)] + ['a row'])
        self.counted(outcome, observations_invalid=1, observations_over_limit=30)

    def test_the_sync_summary_carries_the_counts(self):
        from retrorecomp import online, online_base
        answer = {'roms': {f'md:{ROM_ID}': {'cursor': 1, 'level': 'standard', 'records': [],
                                            'observations': [watch_row(1), 'a row']}}}
        with patch.object(online_base, 'account', return_value={'service': 'x', 'email': 'a'}), \
                patch.object(online_base, 'fetch_knowledge',      # each call's answer is handed over as it comes
                             side_effect=lambda *args, on_served=None, **kwargs:
                             (on_served(answer['roms']), {'roms': {}, 'unasked': []})[1]), \
                patch.object(online_base, '_shared_state', return_value={}), \
                patch.object(online_base, '_save_shared_state'):
            summary = online.sync_shared([f'md:{ROM_ID}'])
        self.assertEqual((summary['observations'], summary['dropped']['observations_invalid']), (1, 1))


if __name__ == '__main__':
    unittest.main()


class LeftOutLineTests(unittest.TestCase):
    """The window says what an import or a sync left out, in one line (gui_sharing.SharingMixin.log_left_out)."""

    def make(self):
        import queue
        from retrorecomp.gui_sharing import SharingMixin
        from retrorecomp.i18n import tr
        window = SharingMixin.__new__(SharingMixin)
        window.messages = queue.Queue()
        window.tr = lambda key, **values: tr(key, 'en', **values)
        return window

    def test_every_dropped_counter_is_said_or_deliberately_quiet(self):
        from retrorecomp.gui_sharing import SharingMixin
        from retrorecomp.knowledge_exchange import DROPPED_KEYS
        said = set(SharingMixin.LOST_KEYS) | set(SharingMixin.INVALID_KEYS)
        self.assertEqual(said | {'observations_duplicate'}, set(DROPPED_KEYS))

    def test_losses_and_refusals_are_said_and_duplicates_are_not(self):
        from retrorecomp.knowledge_exchange import new_dropped
        window = self.make()
        dropped = new_dropped()
        dropped['observations_duplicate'] = 40
        window.log_left_out(dropped)
        self.assertTrue(window.messages.empty())
        dropped.update(records_over_bounds=2, observations_over_limit=5, records_invalid=1, observation_rows_unknown=9)
        window.log_left_out(dropped)
        kind, text = window.messages.get_nowait()
        self.assertEqual(kind, 'log')
        self.assertIn('7 rows past a limit', text)
        self.assertIn('1 rows refused as invalid', text)
        window.log_left_out(None)
        self.assertTrue(window.messages.empty())
