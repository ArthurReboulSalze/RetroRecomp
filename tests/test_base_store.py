"""The local base of paths: the installer's copy, updates by difference, the split.

One base outside the executable: the installer's copy beside the program is only
read; updates add a newer index and the entries the copy lacks. These tests use
a fake service that serves a format-2 manifest, difference archives and a
complete base at a direct address (tests/test_shared_base.py), and a temporary
application folder holding the installer's copy.
"""
import hashlib
import io
import json
import os
import shutil
import time
import unittest
import zipfile
from unittest.mock import Mock, patch

from retrorecomp.i18n import tr
from retrorecomp import knowledge, knowledge_base_archive, knowledge_document, knowledge_exchange, online, online_base, shared_batch
from retrorecomp import imported_store
from tests.test_shared_base import (ENGINE, IDENTITY, KEY, OTHER_ENGINE, OTHER_KEY, BaseHarness, base_archive, entry,
                                    part, qualified)
from tests.test_shared_ng import GAME_KEY as NG_KEY, IDENTITY as NG_IDENTITY, ng_record
from tests.test_shared_sync import sms_record


def bank_record(system, identity):
    """The qualified bank's record for one game ({} when none)."""
    return knowledge_exchange.read_qualified_bank().get(system, {}).get(identity, {})


class StoreTests(BaseHarness):
    def entries_on_disk(self):
        return sorted(path.name for folder in (self.store / 'entries', self.store / 'v2/entries') if folder.exists() for path in folder.iterdir())

    # --- The installer's copy ---------------------------------------------------

    def test_the_first_run_on_the_installer_copy_points_at_it_without_copying(self):
        built = entry(part(5, 'extended', (0x100,)), qualified=[qualified((0x300,), level='thorough')])
        self.install(4, {KEY: (built[0], [5])}, [built])
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': ''}):
            prepared = online.prepare_batch([KEY])
        base = prepared['base']
        self.assertEqual((base['version'], base['origin'], base['offline'], base['update'], base['games']),
                         (4, 'installer', False, None, 1))
        state = json.loads((self.store / 'state.json').read_text(encoding='utf-8'))
        self.assertEqual((state['version'], state['origin']), (4, 'installer'))
        self.assertFalse((self.store / 'index.json').exists(), 'the index is read from the copy')
        self.assertEqual(self.entries_on_disk(), [], 'and so are the entries')
        self.assertEqual(self.server.hits, [], 'no service, no request')
        self.assertEqual(bank_record('sms', IDENTITY)['rom_entries'], [[0x300, 0, 0, 0, 1]])
        self.assertEqual(knowledge.imported_record('sms', IDENTITY)['rom_entries'], [[0x100, 0, 0, 0, 1]])
        self.assertEqual(prepared['paths'], {KEY: {'level': 'thorough', 'records': 2}})
        # The copy is left as it was.
        self.assertEqual(self.installer.read_bytes(), base_archive(4, {KEY: (built[0], [5])}, {built[0]: built[1]}))

    def test_stored_and_deflated_archives_read_alike(self):
        built = entry(part(5, 'standard', (0x100,)))
        games = {KEY: (built[0], [5])}
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            with self.subTest(compression):
                knowledge_exchange._installer_head.cache_clear()
                self.installer.parent.mkdir(parents=True, exist_ok=True)
                self.installer.write_bytes(base_archive(4, games, {built[0]: built[1]}, compression=compression))
                self.assertEqual(knowledge_exchange.local_base()['version'], 4)
                with knowledge_exchange.BaseEntries() as entries:
                    self.assertEqual(entries.text(built[0]), knowledge_exchange.canonical_bytes(built[1]))
        # A downloaded difference or complete base may be stored as well.
        self.publish(6, games, entries=[built])
        blob = base_archive(6, games, {built[0]: built[1]}, compression=zipfile.ZIP_STORED)
        self.server.base['downloads']['retro-recomp-base3-6.zip'] = blob
        self.server.base['manifest']['full'].update(sha256=hashlib.sha256(blob).hexdigest(), bytes=len(blob))
        self.installer.unlink()
        knowledge_exchange._installer_head.cache_clear()
        self.assertEqual(online.update_base()['version'], 6)

    def test_an_entry_is_looked_up_in_the_local_folder_before_the_copy(self):
        built = entry(part(5, 'standard', (0x100,)))
        self.install(4, {KEY: (built[0], [5])}, [built])
        (self.store / 'entries').mkdir(parents=True)
        (self.store / 'entries' / f'{built[0]}.json').write_bytes(b'from the folder')
        with knowledge_exchange.BaseEntries() as entries:
            self.assertEqual(entries.text(built[0]), b'from the folder')
            self.assertEqual(entries.text('0' * 64), None)
            self.assertIsNone(entries.text('../' + 'a' * 61), 'only hashes name entries')
        (self.store / 'entries' / f'{built[0]}.json').unlink()
        with knowledge_exchange.BaseEntries() as entries:
            self.assertEqual(entries.text(built[0]), knowledge_exchange.canonical_bytes(built[1]))

    def test_without_a_copy_or_a_connection_the_batch_is_discovered_in_full(self):
        self.stop_server()
        prepared = online.prepare_batch([KEY])
        base = prepared['base']
        self.assertEqual((base['version'], base['offline'], prepared['paths']), (None, True, {}))
        self.assertIsInstance(base['error'], online.ServiceConnectionError)
        # No service at all says the same; with the option off nothing is said.
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': ''}):
            self.assertTrue(online.prepare_batch([KEY])['base']['offline'])
            self.assertIsNone(online.prepare_batch([KEY], enabled=False)['base'])

    def test_a_copy_and_no_connection_say_the_local_base_is_used(self):
        built = entry(part(5, 'standard', (0x100,)))
        self.install(4, {KEY: (built[0], [5])}, [built])
        self.stop_server()
        base = online.prepare_batch([KEY])['base']
        self.assertEqual((base['version'], base['offline'], base['origin']), (4, True, 'installer'))
        self.assertEqual(base['update']['error'], 'offline')
        self.assertEqual(online.shared_paths([KEY]), {KEY: {'level': 'standard', 'records': 1}})

    def test_a_newer_copy_replaces_the_download_and_the_entries_nothing_names_are_removed(self):
        old = entry(part(1, 'standard', (0x100,)))
        self.publish(3, {KEY: (old[0], [1])}, entries=[old])
        self.unpack(3)
        self.assertEqual(self.entries_on_disk(), [f'{old[0]}.json'])
        # A program update lays a newer copy: it takes over, the download is dropped.
        newer = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.install(5, {KEY: (newer[0], [1, 2])}, [newer])
        self.assertEqual((knowledge_exchange.local_base()['version'], knowledge_exchange.local_base()['origin']),
                         (5, 'installer'))
        base = knowledge_exchange.settle_local_base(self.url)
        self.assertEqual(base['origin'], 'installer')
        self.assertEqual(knowledge_exchange.read_base_state()['origin'], 'installer')
        self.assertEqual(self.entries_on_disk(), [])
        self.assertFalse((self.store / 'index.json').exists())
        # The download is newer than a stale copy: it stays.
        self.publish(9, {KEY: (newer[0], [1, 2])}, entries=[newer])
        online.update_base()
        self.assertEqual((knowledge_exchange.local_base()['version'], knowledge_exchange.local_base()['origin']),
                         (9, 'download'))

    def test_the_entries_the_copy_holds_go_when_the_copy_is_the_base_in_use(self):
        first, second = entry(part(1, 'standard', (0x100,))), entry(part(2, 'standard', (0x200,)), identity='cd' * 32)
        games = {KEY: (first[0], [1]), OTHER_KEY: (second[0], [2])}
        self.publish(3, games, entries=[first, second])
        self.unpack(3)
        self.assertEqual(len(self.entries_on_disk()), 2, 'what a converter before 1.15.0 left')
        # A program update lays the same games in a newer copy: the unpacked entries are named, and held by the copy.
        self.install(4, games, [first, second])
        knowledge_exchange.settle_local_base(self.url)
        self.assertEqual(self.entries_on_disk(), [])
        self.assertEqual(online.sync_base([KEY, OTHER_KEY], now=self.later())['games'], 2, 'read from the copy')

    def test_a_copy_that_is_the_downloaded_base_takes_over_and_keeps_its_cursor(self):
        first = entry(part(1, 'standard', (0x100,)))
        games = {KEY: (first[0], [1])}
        self.publish(3, games, entries=[first], cursor=77)
        self.unpack(3, cursor=77)
        self.assertEqual(self.entries_on_disk(), [f'{first[0]}.json'])
        self.installer.parent.mkdir(parents=True, exist_ok=True)
        self.installer.write_bytes(self.server.base['downloads']['retro-recomp-base3-3.zip'])      # the release's own copy
        base = knowledge_exchange.settle_local_base(self.url)
        self.assertEqual((base['version'], base['origin'], base['cursor'], self.entries_on_disk()), (3, 'installer', 77, []))
        state = knowledge_exchange.read_base_state()
        self.assertEqual((state['origin'], state['cursor']), ('installer', 77))
        self.assertEqual(online.update_base(now=self.later())['source'], None, 'up to date')

    def test_entries_left_by_an_earlier_version_go_at_the_next_start_and_a_damaged_copy_keeps_them(self):
        first, second = entry(part(1, 'standard', (0x100,))), entry(part(2, 'standard', (0x200,)), identity='cd' * 32)
        games = {KEY: (first[0], [1]), OTHER_KEY: (second[0], [2])}
        self.install(4, games, [first, second])
        knowledge_exchange.settle_local_base(self.url)
        state = knowledge_exchange.read_base_state()
        (self.store / 'entries').mkdir(parents=True, exist_ok=True)
        for sha, value in (first, second):
            (self.store / 'entries' / f'{sha}.json').write_bytes(knowledge_exchange.canonical_bytes(value))
        # The copy's second entry is not the one its name says: the local one stays and is the one read.
        self.install(4, games, [first, (second[0], first[1])])
        knowledge_exchange.settle_local_base(self.url)
        self.assertEqual(knowledge_exchange.read_base_state(), state, 'the store already said the copy')
        self.assertEqual(self.entries_on_disk(), [f'{second[0]}.json'])
        with knowledge_exchange.BaseEntries() as entries:
            self.assertEqual(entries.text(second[0]), knowledge_exchange.canonical_bytes(second[1]))

    def test_a_base_that_came_by_differences_keeps_the_entries_the_copy_holds_too(self):
        first, second = entry(part(1, 'standard', (0x100,))), entry(part(2, 'standard', (0x200,)), identity='cd' * 32)
        self.publish(3, {KEY: (first[0], [1])}, entries=[first])
        self.unpack(3)
        games = {KEY: (first[0], [1]), OTHER_KEY: (second[0], [2])}
        self.publish(4, games, entries=[second])
        online.update_base(now=self.later())
        self.install(3, {KEY: (first[0], [1])}, [first])
        self.assertEqual(knowledge_exchange.settle_local_base(self.url)['origin'], 'download')
        self.assertEqual(len(self.entries_on_disk()), 2)

    def test_a_damaged_download_falls_back_on_the_copy(self):
        built = entry(part(1, 'standard', (0x100,)))
        self.install(2, {KEY: (built[0], [1])}, [built])
        newer = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.publish(2, {KEY: (built[0], [1])}, entries=[built])
        self.publish(3, {KEY: (newer[0], [1, 2])}, entries=[newer])
        self.assertEqual(online.update_base()['version'], 3)
        (self.store / 'index.json').write_text('{}', encoding='utf-8')
        self.assertEqual(knowledge_exchange.local_base()['version'], 2)
        self.assertEqual(online.local_base_version(), 2)

    # --- Updates ----------------------------------------------------------------

    def test_a_difference_from_the_copys_version_carries_only_the_new_entries(self):
        first = entry(part(1, 'standard', (0x100,)))
        second = entry(part(2, 'standard', (0x200,)), identity='cd' * 32)
        games = {KEY: (first[0], [1])}
        self.publish(5, games, entries=[first])
        self.install(5, games, [first])
        grown = {**games, OTHER_KEY: (second[0], [2])}
        self.publish(6, grown, entries=[second])
        self.server.hits.clear()
        result = online.update_base()
        self.assertEqual({name: result[name] for name in ('version', 'previous', 'source', 'error')},
                         {'version': 6, 'previous': 5, 'source': 'delta', 'error': None})
        self.assertGreater(result['downloaded_bytes'], 0)
        self.assertEqual(self.gets(), ['base3', 'base3/files/retro-recomp-base3-5-6.zip'])
        self.assertEqual(self.entries_on_disk(), [f'{second[0]}.json'], 'what the copy lacks, nothing else')
        base = knowledge_exchange.local_base()
        self.assertEqual((base['version'], base['origin'], base['games']), (6, 'download', 2))
        with knowledge_exchange.BaseEntries() as entries:
            self.assertIsNotNone(entries.text(first[0]), 'still read from the copy')
        summary = online.sync_base([KEY, OTHER_KEY])
        self.assertEqual((summary['games'], summary['error'], summary['update']), (2, None, None))
        self.assertEqual(online.update_base()['source'], None, 'up to date: nothing is downloaded')

    def test_a_complete_base_then_the_difference_that_leads_on_from_it(self):
        one = entry(part(1, 'standard', (0x100,)))
        two = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        three = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)), part(3, 'extended', (0x300,)))
        self.publish(1, {KEY: (one[0], [1])}, entries=[one], full=False)
        self.publish(2, {KEY: (two[0], [1, 2])}, entries=[two], full=False)
        # The latest complete base published is version 2, the current one is 3.
        self.publish(3, {KEY: (three[0], [1, 2, 3])}, entries=[three], cursor=77, full=2)
        self.server.hits.clear()
        seen = []
        result = online.update_base(progress=lambda stage, done, total: seen.append((stage, done, total)))
        self.assertEqual((result['version'], result['previous'], result['source'], result['error']),
                         (3, None, 'full', None))
        self.assertEqual(self.gets(), ['base3', 'dl/retro-recomp-base3-2.zip', 'base3/files/retro-recomp-base3-2-3.zip'])
        self.assertEqual(knowledge_exchange.local_base()['cursor'], 77)
        self.assertEqual(knowledge_exchange.local_base()['version'], 3)
        full, follow = (self.server.base['manifest']['full'], self.server.base['manifest']['deltas']['2'])
        self.assertEqual(seen[:2], [('base_ask', 0, 0), ('base_plan', None, {'version': 3, 'bytes': full['bytes'] + follow['bytes']})])
        stages = [stage for at, (stage, _, _) in enumerate(seen) if not at or seen[at - 1][0] != stage]
        self.assertEqual(stages, ['base_ask', 'base_plan', 'base_full', 'base_check', 'base_install',
                                  'base_follow', 'base_check', 'base_install', 'base_done'])
        self.assertIn(('base_full', full['bytes'], full['bytes']), seen)
        self.assertIn(('base_follow', follow['bytes'], follow['bytes']), seen)
        self.assertEqual([item for item in seen if item[0] == 'base_install'][-1], ('base_install', 1, 1))
        self.assertEqual(seen[-1], ('base_done', 3, full['bytes'] + follow['bytes']))
        self.assertEqual(self.entries_on_disk(), [f'{three[0]}.json'], 'the entries version 3 does not name are gone')
        # An older client with a difference for its version takes that one.
        self.assertEqual(online.update_base()['source'], None)

    # --- What the window says of an update (2 December 2026: 30 silent seconds) ---------------------------------


    def drain(self, owner):
        """The stages the run reported, in order, each once (the window words them from the `prep` events the bridge sends)."""
        stages = []
        while not owner.messages.empty():
            kind, *rest = owner.messages.get_nowait()
            self.assertEqual(kind, 'prep_progress')
            if rest[0] is not None and rest[0] not in stages:
                stages.append(rest[0])
        return stages

    def two_bases(self):
        one, two = entry(part(1, 'standard', (0x100,))), entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.publish(1, {KEY: (one[0], [1])}, entries=[one])
        self.assertEqual(online.update_base()['version'], 1)
        self.publish(2, {KEY: (two[0], [1, 2])}, entries=[two])


    def test_the_unfinished_files_of_a_killed_update_go_after_an_hour_and_nothing_else(self):
        import os, time
        from retrorecomp.knowledge_exchange import base_directory, clean_leftovers, local_base
        self.two_bases()
        entries = base_directory() / 'entries'
        entries.mkdir(parents=True, exist_ok=True)
        files = [base_directory() / 'download-abc.part', entries / ('a' * 64 + '.x1.tmp'), base_directory() / 'download-new.part']
        for path in files:
            path.write_bytes(b'half')
        for path in files[:2]:
            os.utime(path, (time.time() - 7200,) * 2)
        kept = sorted(path.name for path in entries.glob('*.json'))
        self.assertEqual(clean_leftovers(), 2)
        self.assertEqual([path.exists() for path in files], [False, False, True])
        self.assertEqual(sorted(path.name for path in entries.glob('*.json')), kept)
        self.assertEqual(local_base()['version'], 1)


    def many(self, version, count=40):
        """Publish `count` games, each with an entry of its own for this version."""
        built = {f'sms:{number:064x}': entry(part(version, 'standard', (0x100 + 0x10 * number,)), identity=f'{number:064x}')
                 for number in range(count)}
        self.publish(version, {key: (value[0], [version]) for key, value in built.items()}, entries=built.values())
        return sorted(f'{value[0]}.json' for value in built.values())

    def test_the_entries_are_written_by_several_threads_and_the_figures_stay_exact_and_in_order(self):
        import threading
        from retrorecomp import core_budget
        self.many(0)
        online.update_base()                 # a complete base is not unpacked: a difference is
        names, real, writers, told_on, seen = self.many(1), knowledge_exchange._write_flushed, set(), set(), []
        together, most, lock = [0], [0], threading.Lock()

        def write(fd, raw):
            with lock:
                writers.add(threading.current_thread().name)
                together[0] += 1
                most[0] = max(most[0], together[0])
            time.sleep(0.002 * (raw[-9] % 5))                    # the writes end out of order
            real(fd, raw)
            with lock:
                together[0] -= 1

        def progress(stage, done, total):
            told_on.add(threading.current_thread())
            seen.append((stage, done, total))
        with patch.object(knowledge_base_archive, '_write_flushed', write), \
                patch.object(core_budget, 'share', return_value=3):
            self.assertIsNone(online.update_base(progress)['error'])
        self.assertEqual(self.entries_on_disk(), names)
        for name in names:
            raw = (self.store / 'v2/entries' / name).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest() + '.json', name)
        for stage in ('base_check', 'base_install'):
            self.assertEqual([item for item in seen if item[0] == stage], [(stage, done, 40) for done in range(41)])
        self.assertEqual(told_on, {threading.current_thread()})
        self.assertGreater(len(writers), 1)
        self.assertLessEqual(most[0], 3, "within the conversions' share of the PC")

    def test_at_most_eight_writers_whatever_the_pc(self):
        from concurrent.futures import ThreadPoolExecutor
        from retrorecomp import core_budget
        self.many(0)
        online.update_base()
        for share, expected in ((1, 1), (64, 8)):
            with self.subTest(share), patch.object(core_budget, 'share', return_value=share), \
                    patch('concurrent.futures.ThreadPoolExecutor', wraps=ThreadPoolExecutor) as pool:
                self.many(share, count=2)
                self.assertIsNone(online.update_base()['error'])
                self.assertEqual(pool.call_args.args, (expected,))

    def test_one_write_that_fails_in_the_middle_of_the_pool_keeps_the_earlier_base(self):
        import threading
        self.many(1)
        self.unpack(1)
        before = self.entries_on_disk()
        self.many(2)
        real, calls, lock, replaced = os.fsync, [], threading.Lock(), []

        def fsync(fd):
            if threading.current_thread().name.startswith('base-write'):
                with lock:
                    calls.append(fd)
                    number = len(calls)
                if number == 20:
                    raise OSError('the disk refuses')
            real(fd)
        real_replace = os.replace

        def replace(source, target):
            replaced.append(os.path.basename(os.path.dirname(target)))
            real_replace(source, target)
        with patch('retrorecomp.knowledge_base_archive.os.fsync', fsync), patch('retrorecomp.knowledge_base_archive.os.replace', replace):
            result = online.update_base()
        self.assertEqual((result['error'], result['version']), ('disk', 1))
        self.assertNotIn('entries', replaced, 'no entry takes its name before all are on the disk')
        self.assertEqual(knowledge_exchange.local_base()['version'], 1)
        self.assertEqual(self.entries_on_disk(), before, 'the earlier entries, and no temporary file left')
        self.assertFalse([thread for thread in threading.enumerate() if thread.name.startswith('base-write')])
        self.assertEqual(online.update_base()['version'], 2, 'the next update goes through')

    def test_the_steps_of_a_batchs_daily_update_are_told_too(self):
        self.two_bases()
        seen = []
        online.prepare_batch([KEY], now=self.later(), progress=lambda stage, done, total: seen.append(stage))
        self.assertEqual(list(dict.fromkeys(seen))[:7], ['base_ask', 'base_plan', 'base_delta', 'base_check', 'base_install',
                                                         'base_done', 'base'])

    def test_the_full_download_follows_a_redirect_to_a_safe_place_only(self):
        built = entry(part(1, 'standard', (0x100,)))
        self.server.base['redirect'] = True
        self.publish(1, {KEY: (built[0], [1])}, entries=[built])
        self.assertEqual(online.update_base()['error'], None)
        self.assertEqual(self.gets(), ['base3', 'redirect/retro-recomp-base3-1.zip', 'dl/retro-recomp-base3-1.zip'])
        # A redirect to another host is refused.
        shutil.rmtree(self.store)
        self.server.base['redirect_to'] = 'https://elsewhere.example/base.zip'
        result = online.update_base()
        self.assertEqual((result['error'], result['source']), ('service', None))
        self.assertFalse(list(self.store.glob('download-*')), 'no scratch file is left behind')

    def test_direct_addresses_are_limited_to_the_release_files_of_the_project(self):
        good = 'https://github.com/ArthurReboulSalze/RetroRecomp/releases/download/v1.5.4/Retro-Recomp-base-412.zip'
        self.assertTrue(online._direct_ok(good))
        self.assertTrue(online._direct_ok('https://github.com/ArthurReboulSalze/RetroRecomp-base/releases/download/b412/'
                                          'retro-recomp-base-412.zip'))
        for bad in ('https://api.github.com/repos/ArthurReboulSalze/RetroRecomp/releases/assets/1',
                    'https://github.com/someone/else/releases/download/v1/x.zip',
                    'https://github.com/ArthurReboulSalze/RetroRecomp/archive/main.zip',
                    'http://github.com/ArthurReboulSalze/RetroRecomp/releases/download/v1/x.zip',
                    'https://user:pw@github.com/ArthurReboulSalze/RetroRecomp/releases/download/v1/x.zip',
                    'https://objects.githubusercontent.com/some/file.zip', 'https://example.com/x.zip',
                    'ftp://github.com/x.zip', 'file:///C:/x.zip', 'not a url'):
            with self.subTest(bad):
                self.assertFalse(online._direct_ok(bad))
        # GitHub sends its downloads on to its own storage hosts, and to nothing else.
        self.assertTrue(online._direct_ok('https://objects.githubusercontent.com/some/file.zip', redirected=True))
        self.assertTrue(online._direct_ok('https://release-assets.githubusercontent.com/a/b', redirected=True))
        self.assertFalse(online._direct_ok('https://example.com/x.zip', redirected=True))
        self.assertFalse(online._direct_ok('http://objects.githubusercontent.com/x', redirected=True))
        # A plain address on this computer only works with a test service on this computer.
        self.assertTrue(online._direct_ok(f'{self.url}/dl/x.zip'))
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': 'https://retro-recomp.com'}):
            self.assertFalse(online._direct_ok(f'{self.url}/dl/x.zip'))

    def test_a_download_that_is_not_what_the_manifest_says_is_refused_and_the_base_stays(self):
        one = entry(part(1, 'standard', (0x100,)))
        two = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.publish(1, {KEY: (one[0], [1])}, entries=[one])
        self.assertEqual(online.update_base()['version'], 1)
        self.publish(2, {KEY: (two[0], [1, 2])}, entries=[two])
        manifest = self.server.base['manifest']
        delta = manifest['deltas']['1']
        name = delta['file']
        good = self.server.base['files'][name]
        def attempt(label, mutate_manifest=None, blob=None):
            self.server.base['manifest'] = json.loads(json.dumps(manifest))
            if mutate_manifest:
                mutate_manifest(self.server.base['manifest']['deltas']['1'])
            self.server.base['files'][name] = blob if blob is not None else good
            result = online.update_base()
            self.assertEqual((result['error'], result['version'], result['source']), ('verify', 1, None), label)
            self.assertEqual(knowledge_exchange.local_base()['version'], 1, label)
            self.assertEqual(self.entries_on_disk(), [], label)
            self.assertFalse(list(self.store.glob('download-*')), label)
        attempt('a wrong hash', lambda item: item.update(sha256='f' * 64))
        attempt('a wrong size', lambda item: item.update(bytes=item['bytes'] + 1))
        attempt('bytes changed on the way', blob=good[:-20] + bytes(20))
        # Right hash and size, but not a base archive.
        rubbish = b'this is not a zip file'
        attempt('not an archive', lambda item: item.update(sha256=hashlib.sha256(rubbish).hexdigest(),
                                                           bytes=len(rubbish)), blob=rubbish)
        # An archive of the wrong version, or whose index is not the one its manifest names.
        wrong = base_archive(7, {KEY: (two[0], [1, 2])}, {two[0]: two[1]})
        attempt('another version', lambda item: item.update(sha256=hashlib.sha256(wrong).hexdigest(), bytes=len(wrong)),
                blob=wrong)
        tampered = self.rewrite(good, lambda members: members.update({'index.json': members['index.json'] + b' '}))
        attempt('another index', lambda item: item.update(sha256=hashlib.sha256(tampered).hexdigest(),
                                                          bytes=len(tampered)), blob=tampered)
        # An entry whose text is not the one its name says.
        forged = self.rewrite(good, lambda members: members.update(
            {f'entries/{two[0]}.json': knowledge_exchange.canonical_bytes(one[1])}))
        attempt('a forged entry', lambda item: item.update(sha256=hashlib.sha256(forged).hexdigest(), bytes=len(forged)),
                blob=forged)
        # An index that names an entry nothing holds.
        missing = self.rewrite(good, lambda members: members.pop(f'entries/{two[0]}.json'))
        attempt('an entry nobody holds', lambda item: item.update(sha256=hashlib.sha256(missing).hexdigest(),
                                                                  bytes=len(missing)), blob=missing)
        # And the good one still goes through afterwards.
        self.server.base['manifest'] = manifest
        self.server.base['files'][name] = good
        self.assertEqual(online.update_base()['version'], 2)

    def rewrite(self, blob, change):
        """An archive's bytes with its members changed by `change` (a dict of name: bytes)."""
        import io
        with zipfile.ZipFile(io.BytesIO(blob)) as source:
            members = {info.filename: source.read(info) for info in source.infolist()}
        change(members)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as target:
            for name, data in members.items():
                target.writestr(name, data)
        return buffer.getvalue()

    def test_an_archive_beyond_the_bounds_is_refused(self):
        one = entry(part(1, 'standard', (0x100,)))
        self.publish(1, {KEY: (one[0], [1])}, entries=[one])
        with patch.object(knowledge_exchange, 'BASE_ENTRY_LIMIT', 16), patch.object(knowledge_base_archive, 'BASE_ENTRY_LIMIT', 16):
            self.assertEqual(online.update_base()['error'], 'too_large')
        with patch.object(knowledge_base_archive, 'BASE_ZIP_MEMBERS', 2):
            self.assertEqual(online.update_base()['error'], 'too_large')
        with patch.object(knowledge_base_archive, 'BASE_UNPACKED_LIMIT', 10):
            self.assertEqual(online.update_base()['error'], 'too_large')
        # The manifest's own sizes are bounded too: a huge difference is not even asked for.
        manifest = self.server.base['manifest']
        manifest['full']['bytes'] = online.BASE_FULL_LIMIT + 1
        self.assertEqual(online.update_base()['error'], 'no_path')
        self.assertEqual(self.gets().count('dl/retro-recomp-base3-1.zip'), 3)

    def test_the_old_base_stays_when_writing_the_new_one_fails_halfway(self):
        one = entry(part(1, 'standard', (0x100,)))
        two = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.publish(1, {KEY: (one[0], [1])}, entries=[one])
        online.update_base()
        self.publish(2, {KEY: (two[0], [1, 2])}, entries=[two])
        with patch('retrorecomp.kept_base._write_state', side_effect=OSError('disk full')):
            result = online.update_base()
        self.assertEqual((result['error'], result['version']), ('disk', 1))
        self.assertEqual(knowledge_exchange.local_base()['version'], 1)
        result = online.update_base()
        self.assertEqual((result['error'], knowledge_exchange.local_base()['version']), (None, 2))
        self.assertEqual(self.entries_on_disk(), [f'{two[0]}.json'])

    def test_what_update_base_says_when_it_cannot_update(self):
        keys = ('version', 'previous', 'downloaded_bytes', 'source', 'error')
        # No base published yet.
        result = online.update_base()
        self.assertEqual(result, {'version': None, 'previous': None, 'downloaded_bytes': 0, 'source': None,
                                  'error': 'no_base'})
        built = entry(part(1, 'standard', (0x100,)))
        self.publish(1, {KEY: (built[0], [1])}, entries=[built], format=4)
        result = online.update_base()
        self.assertEqual((result['error'], result['source']), ('format', None))
        self.assertEqual(sorted(result), sorted(keys))
        # A version no difference leads from and no complete base is newer than.
        self.publish(1, {KEY: (built[0], [1])}, entries=[built])
        self.assertEqual(online.update_base()['version'], 1)
        self.publish(2, {KEY: (built[0], [1])}, entries=[built], full=False)
        self.server.base['manifest']['deltas'] = {}
        result = online.update_base()
        self.assertEqual((result['error'], result['version'], result['previous']), ('no_path', 1, 1))
        self.server.base['fail'] = True
        self.assertEqual(online.update_base()['error'], 'service')
        self.stop_server()
        self.assertEqual(online.update_base()['error'], 'offline')
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': ''}):
            self.assertEqual(online.update_base()['error'], 'unavailable')

    # --- The batch: once a day, only with the option ----------------------------------

    def test_a_batch_updates_at_most_once_a_day_and_only_with_the_option(self):
        built = entry(part(1, 'standard', (0x100,)))
        self.publish(1, {KEY: (built[0], [1])}, entries=[built])
        with patch.object(online_base, '_run_update', wraps=online._run_update) as run:
            online.prepare_batch([KEY], enabled=False)
            self.assertEqual(run.call_count, 0)
            online.prepare_batch([KEY])
            online.prepare_batch([KEY])
            online.prepare_batch([KEY], now=time.time() + online.BASE_UPDATE_EVERY - 120)
            self.assertEqual(run.call_count, 1)
            online.prepare_batch([KEY], now=self.later())
            self.assertEqual(run.call_count, 2)
            online.prepare_batch([KEY], now=self.later() + 60)
            self.assertEqual(run.call_count, 2, 'the day counts from the last update')
            online.prepare_batch([KEY], now=self.later(2) + 60)
            self.assertEqual(run.call_count, 3)

    # --- Looking only ---------------------------------------------------------------------

    def test_checking_reads_the_manifest_only_and_downloads_nothing(self):
        old = entry(part(1, 'standard', (0x100,)))
        games = {KEY: (old[0], [1])}
        self.publish(3, games, entries=[old])
        self.install(3, games, [old])
        new = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.publish(5, {KEY: (new[0], [1, 2])}, entries=[new])
        before = sorted(path.name for path in self.folder.rglob('*'))
        self.assertEqual(online.check_base(), {'local': 3, 'latest': 5, 'newer': True, 'error': None})
        self.assertEqual(self.gets(), ['base3'])
        self.assertEqual(self.entries_on_disk(), [])
        self.assertEqual(knowledge_exchange.local_base()['version'], 3)
        self.assertEqual(sorted(path.name for path in self.folder.rglob('*')), sorted(before + ['base', 'site.json']))
        # Within six hours: from the file, no request. Forced or later: the manifest again.
        self.server.hits.clear()
        self.assertEqual(online.check_base(now=time.time() + online.BASE_CHECK_EVERY - 60)['latest'], 5)
        self.assertEqual(self.server.hits, [])
        self.assertEqual(online.check_base(force=True)['latest'], 5)
        self.assertEqual(online.check_base(now=time.time() + online.BASE_CHECK_EVERY + 60)['latest'], 5)
        self.assertEqual(self.gets(), ['base3', 'base3'])
        # The local base is the latest: nothing newer.
        online.update_base()
        self.assertEqual(online.check_base(force=True), {'local': 5, 'latest': 5, 'newer': False, 'error': None})

    def test_the_size_of_a_first_base_is_read_from_the_manifest_alone(self):
        """What the window says before the first conversion: nothing is downloaded for it, and no size is made up."""
        built = entry(part(1, 'standard', (0x100,)))
        games = {KEY: (built[0], [1])}
        self.publish(3, games, entries=[built])
        full = self.server.base['manifest']['full']['bytes']
        self.assertEqual(online.first_base_bytes(), full)
        self.assertEqual(self.gets(), ['base3'])
        # A complete base older than the latest: the difference that follows it is downloaded too.
        self.publish(5, games, full=3)
        manifest = self.server.base['manifest']
        self.assertEqual(online.first_base_bytes(), full + manifest['deltas']['3']['bytes'])
        # The beginning an earlier, cut download left is not downloaded again.
        kept = online._resume_path(manifest['full'])
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(b'x' * 10)
        self.assertEqual(online.first_base_bytes(), full - 10 + manifest['deltas']['3']['bytes'])
        self.server.base['fail'] = True
        self.assertIsNone(online.first_base_bytes())
        self.server.base['fail'] = False
        self.stop_server()
        self.assertIsNone(online.first_base_bytes(), 'offline')
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': ''}):
            self.assertEqual(online.first_base_bytes(), 0)
        self.install(3, games, [built])
        self.assertEqual(online.first_base_bytes(), 0, "the installer's copy is a base")

    def test_checking_is_silent_when_the_service_cannot_be_reached(self):
        built = entry(part(1, 'standard', (0x100,)))
        # No base anywhere and none published: nothing to offer.
        self.assertEqual(online.check_base(), {'local': None, 'latest': None, 'newer': False, 'error': None})
        self.publish(2, {KEY: (built[0], [1])}, entries=[built])
        self.assertEqual(online.check_base(force=True), {'local': None, 'latest': 2, 'newer': True, 'error': None})
        self.server.base['fail'] = True
        self.assertEqual(online.check_base(force=True)['error'], 'service')
        self.server.base['fail'] = False
        self.publish(2, {KEY: (built[0], [1])}, entries=[built], format=4)
        self.assertEqual(online.check_base(force=True)['error'], 'format')
        self.publish(2, {KEY: (built[0], [1])}, entries=[built])
        self.stop_server()
        # Offline: no error raised, what was last seen is still reported.
        result = online.check_base(force=True)
        self.assertEqual((result['error'], result['local'], result['latest']), ('offline', None, 2))
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': ''}):
            self.assertEqual(online.check_base(force=True)['error'], None)

    def test_the_manifest_read_by_a_check_brings_the_revocations_to_the_next_batch(self):
        built = entry(part(47, 'standard', (0x100,)), part(52, 'standard', (0x180,)))
        self.publish(1, {KEY: (built[0], [47, 52])}, entries=[built])
        online.sync_base([KEY])
        self.assertEqual(len(knowledge.imported_record('sms', IDENTITY)['rom_entries']), 2)
        self.publish(1, {KEY: (built[0], [47, 52])}, entries=[built], revoked=[47])
        online.check_base(force=True)
        # The batch is within its day, so it asks nothing, yet the revocation applies.
        self.server.hits.clear()
        summary = online.sync_base([KEY])
        self.assertEqual((self.server.hits, summary['discarded']), ([], 1))
        self.assertEqual(knowledge.imported_record('sms', IDENTITY)['rom_entries'], [[0x180, 0, 0, 0, 1]])

    def window(self):
        """(a bridge over real messages, its log)."""
        from queue import Queue
        import threading
        from retrorecomp import ui_bridge
        owner = ui_bridge.Bridge.__new__(ui_bridge.Bridge)
        owner.language, owner.messages = 'en', Queue()
        owner.cancel, owner.converting = threading.Event(), False
        log = []
        owner.log = log.append
        return owner, log

    def shown(self, owner):
        """The window's side of the run: the bridge's messages, its events kept."""
        from retrorecomp import ui_bridge
        owner.channel = Mock()
        owner.messages = ui_bridge.Messages(owner)
        return lambda: [call.kwargs for call in owner.channel.event.call_args_list if call.args == ('prep',)]

    def test_the_window_shows_each_step_of_a_difference_and_one_line_at_its_start(self):
        self.two_bases()
        owner, log = self.window()
        events = self.shown(owner)
        with patch.object(type(owner), 'PREP_EVERY', 0.0):
            self.assertEqual(owner.update_base_told()['version'], 2)
        stages = [event['stage'] for event in events() if event['stage'] is not None]
        self.assertEqual([stage for at, stage in enumerate(stages) if stage not in stages[:at]],
                         ['base_ask', 'base_plan', 'base_delta', 'base_check', 'base_install', 'base_done'])
        size = shared_batch.byte_size(self.server.base['manifest']['deltas']['1']['bytes'], lambda key, **values: tr(key, 'en', **values))
        self.assertEqual(log, [f'Shared base: updating from no. 1 to no. 2 ({size} to download).'], 'no step took a second')
        done = next(event for event in events() if event['stage'] == 'base_done')
        self.assertEqual(done['figures'], {'version': 2, 'size': size})

    def test_the_progress_panel_gets_the_bytes_and_its_cancel_keeps_nothing(self):
        # the base's progress panel (16 December 2026): a Cancel that stops and keeps nothing, and raw counts with each step
        from retrorecomp.i18n import tr
        from retrorecomp.knowledge_exchange import base_directory, local_base
        self.two_bases()
        owner, log = self.window()
        events = self.shown(owner)
        plain = owner.preparation_progress

        def cancelling():
            inner = plain()

            def progress(stage, done, total):
                if stage == 'base_delta':
                    owner.op_base_cancel()
                inner(stage, done, total)
            progress.told = inner.told
            return progress
        owner.preparation_progress = cancelling
        result = owner.update_base_told()
        self.assertEqual((result['error'], result['cancelled']), ('stopped', True))
        self.assertEqual(owner.base_update_line(result), tr('base_update_cancelled', 'en'))
        self.assertEqual(local_base()['version'], 1)
        self.assertEqual([path.name for path in base_directory().rglob('*') if path.suffix in ('.part', '.tmp')], [])
        owner.preparation_progress = plain
        with patch.object(type(owner), 'PREP_EVERY', 0.0):
            self.assertEqual(owner.update_base_told()['version'], 2, 'a Cancel pressed for one update does not stop the next')
        delta = self.server.base['manifest']['deltas']['1']['bytes']
        plan = [event for event in events() if event['stage'] == 'base_plan'][-1]
        self.assertEqual((plan['done'], plan['total']), (0, delta))
        last = [event for event in events() if event['stage'] == 'base_delta'][-1]
        self.assertEqual((last['done'], last['total']), (delta, delta))
        self.assertTrue(all('done' not in event for event in events() if event['stage'] in (None, 'base_done')))

    def test_a_cancel_reaches_the_jobs_under_way_and_never_a_later_one(self):
        # review of 16 December 2026: one Cancel per job, created when it starts; the strip's × stops every update of the base
        # under way (the Update button and a batch's preparation together) and nothing that starts after it
        import threading
        self.two_bases()
        owner, _ = self.window()
        owner.stop_update = threading.Event()
        owner.op_base_cancel()                              # nothing under way: nothing kept for later
        first, second = owner.preparation_progress(), owner.preparation_progress()
        owner.op_base_cancel()
        for progress in (first, second):
            with self.assertRaises(online.UpdateCancelled):
                progress('base_ask', 0, 0)
            owner.base_job_ended(progress)
        self.assertEqual(owner.base_jobs(), set())
        self.assertEqual(owner.update_base_told()['version'], 2, 'a later update is not stopped')

    def test_closing_stops_the_update_at_any_step_and_the_base_in_use_stays_whole(self):
        from retrorecomp.knowledge_exchange import base_directory, local_base
        import threading
        self.two_bases()
        for step in ('base_ask', 'base_plan', 'base_delta', 'base_check', 'base_install'):
            with self.subTest(step=step):
                owner, _ = self.window()
                owner.stop_update = threading.Event()
                plain = owner.preparation_progress

                def closing_at(step=step):
                    inner = plain()

                    def progress(stage, done, total):
                        if stage == step:
                            owner.stop_update.set()
                        inner(stage, done, total)
                    progress.told = False
                    return progress
                owner.preparation_progress = closing_at
                self.assertEqual(owner.update_base_told()['error'], 'stopped')
                self.assertEqual(local_base()['version'], 1)
                self.assertEqual([path.name for path in base_directory().rglob('*') if path.suffix in ('.part', '.tmp')], [])
        self.assertEqual(online.update_base()['version'], 2, 'the next update goes through')

    def test_a_flag_left_by_a_stopped_batch_hides_nothing(self):
        self.two_bases()
        owner, _ = self.window()
        owner.cancel.set()
        owner.update_base_told()
        self.assertTrue(self.drain(owner))

    def test_a_failure_during_the_install_keeps_the_base(self):
        self.two_bases()
        owner, log = self.window()
        events = self.shown(owner)
        real = os.replace

        def refuse_entries(source, target):
            if os.path.basename(os.path.dirname(target)) == 'entries':
                raise OSError('the disk refuses')
            real(source, target)
        with patch('retrorecomp.knowledge_base_archive.os.replace', side_effect=refuse_entries), \
                patch.object(type(owner), 'PREP_LOGGED', 0.0):
            result = owner.update_base_told()
        self.assertEqual((result['error'], result['version']), ('disk', 1))
        self.assertEqual(knowledge_exchange.local_base()['version'], 1, 'the earlier base stays')
        self.assertIsNone(events()[-1]['stage'], 'the step is gone from the status line')
        # The step that failed says how far it went, never its total.
        self.assertEqual(log[-1], 'Shared base: installing 0 / 1 games (0 s)')


class RepairTests(BaseHarness):
    """A local base that lost entries (a player's, 22 December 2026: no. 38, the program's copy gone): no difference can be applied
    to it, so the same update takes the complete base, once."""

    def setUp(self):
        super().setUp()
        self.one, self.two = entry(part(1, 'standard', (0x100,))), entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.other = entry(part(3, 'standard', (0x300,)), identity='cd' * 32)
        self.third = entry(part(4, 'standard', (0x400,)), identity='ef' * 32)

    def at_two(self, full=True):
        """Base 2 in use, by a difference on the program's copy of base 1; base 3 is published (`full`: its complete base)."""
        first = {KEY: (self.one[0], [1]), OTHER_KEY: (self.other[0], [3])}
        second = {**first, KEY: (self.two[0], [1, 2])}
        self.publish(1, first, entries=[self.one, self.other])
        self.install(1, first, [self.one, self.other])
        self.publish(2, second, entries=[self.two])
        self.assertEqual(online.update_base()['source'], 'delta')
        self.publish(3, {**second, 'sms:' + 'ef' * 32: (self.third[0], [4])}, entries=[self.third], full=full)
        self.server.hits.clear()

    def lose_copy(self):
        self.installer.unlink()

    def update(self):
        seen = []
        result = online.update_base(progress=lambda stage, done, total: seen.append((stage, done, total)))
        return result, seen

    def held(self):
        """The version in use and every file of the store but the service's facts."""
        return knowledge_exchange.local_base()['version'], {path.relative_to(self.store).as_posix(): path.read_bytes()
                for path in self.store.rglob('*') if path.is_file() and path.name != 'site.json'}

    DELTA, FULL = 'base3/files/retro-recomp-base3-2-3.zip', 'dl/retro-recomp-base3-3.zip'

    def whole(self, version):
        base = knowledge_exchange.local_base()
        self.assertEqual((base['version'], knowledge_exchange.missing_entries(base)), (version, set()))
        with knowledge_exchange.BaseEntries() as entries:
            for game in base['index']['games'].values():
                self.assertEqual(hashlib.sha256(entries.text(game['entry']) or b'').hexdigest(), game['entry'])

    def test_a_base_whose_copy_is_gone_ends_on_the_target_number(self):
        self.at_two()
        self.lose_copy()
        result, _ = self.update()
        self.assertEqual((result['version'], result['previous'], result['source'], result['error']), (3, 2, 'full', None))
        self.assertEqual(self.gets(), ['base3', self.DELTA, self.FULL])
        manifest = self.server.base['manifest']
        self.assertEqual(result['downloaded_bytes'], manifest['deltas']['2']['bytes'] + manifest['full']['bytes'])
        self.whole(3)
        self.server.hits.clear()
        self.assertEqual((online.update_base()['error'], self.gets()), (None, ['base3']), 'and it stays up to date')

    def test_one_deleted_entry_is_repaired_too_and_so_is_a_batchs_daily_update(self):
        self.at_two()
        (self.store / 'entries' / f'{self.two[0]}.json').unlink()
        summary = online.sync_base([KEY, OTHER_KEY], now=self.later())
        self.assertEqual((summary['version'], summary['games'], summary['error'], summary['update']['source']), (3, 2, None, 'full'))
        self.whole(3)

    def test_a_kept_archive_that_lost_a_later_entry_is_repaired(self):
        self.publish(1, {KEY: (self.one[0], [1])}, entries=[self.one])
        online.update_base()
        self.publish(2, {KEY: (self.two[0], [1, 2])}, entries=[self.two])
        online.update_base()
        self.publish(3, {KEY: (self.two[0], [1, 2]), OTHER_KEY: (self.other[0], [3])}, entries=[self.other])
        (self.store / 'v2/entries' / f'{self.two[0]}.json').unlink()
        self.assertEqual((online.update_base()['source'], knowledge_exchange.local_base()['store']), ('full', 'archive'))
        self.whole(3)

    def test_an_older_complete_base_and_the_difference_that_follows_it_repair_too(self):
        self.at_two(full=1)
        self.lose_copy()
        result, seen = self.update()
        self.assertEqual((result['version'], result['source'], result['error']), (3, 'full', None))
        self.assertEqual(self.gets(), ['base3', self.DELTA, 'dl/retro-recomp-base3-1.zip', 'base3/files/retro-recomp-base3-1-3.zip'])
        manifest = self.server.base['manifest']
        self.assertIn(('base_plan', 2, {'version': 3, 'bytes': manifest['full']['bytes'] + manifest['deltas']['1']['bytes'],
                                        'repair': True}), seen)
        self.whole(3)

    def test_the_log_says_it_with_the_size_before_the_download(self):
        from retrorecomp.cli_commands import base_steps
        self.at_two()
        self.lose_copy()
        lines = []
        self.assertIsNone(online.update_base(base_steps(lines.append))['error'])
        size = shared_batch.byte_size(self.server.base['manifest']['full']['bytes'], lambda key, **values: tr(key, 'en', **values))
        said = f'Shared base: the local base (no. 2) is incomplete; the complete base is fetched instead, up to no. 3 ({size} to download).'
        self.assertEqual(lines.count(said), 1)
        first = next(at for at, line in enumerate(lines) if line.startswith('Shared base: downloading the complete base'))
        self.assertLess(lines.index(said), first)

    def test_the_windows_log_says_it_in_english_in_every_language(self):
        self.at_two()
        self.lose_copy()
        owner, log = StoreTests.window(self)
        owner.language = 'fr'
        StoreTests.shown(self, owner)
        self.assertEqual(owner.update_base_told()['version'], 3)
        self.assertEqual(len([line for line in log if 'the local base (no. 2) is incomplete' in line]), 1, log)

    def test_a_cut_difference_fails_as_before_without_the_complete_base(self):
        self.at_two()
        self.lose_copy()
        name = self.DELTA.rsplit('/', 1)[1]
        self.server.base['files'][name] = self.server.base['files'][name][:-100]
        before = self.held()
        result, _ = self.update()
        self.assertEqual((result['version'], result['source'], result['error']), (2, None, 'verify'))
        self.assertEqual(self.gets(), ['base3', self.DELTA])
        self.assertEqual(self.held(), before)

    def test_a_difference_that_lacks_an_entry_itself_does_not_blame_a_healthy_base(self):
        self.at_two()
        base = self.server.base
        games = base['versions'][3]
        blob = base_archive(3, games, base['entries'], wanted=[])
        base['files'][self.DELTA.rsplit('/', 1)[1]] = blob
        base['manifest']['deltas']['2'].update(sha256=hashlib.sha256(blob).hexdigest(), bytes=len(blob))
        result, _ = self.update()
        self.assertEqual((result['version'], result['error'], self.gets()), (2, 'verify', ['base3', self.DELTA]))

    def test_the_complete_base_is_tried_once_and_the_old_base_stays_when_it_fails_too(self):
        self.at_two()
        self.lose_copy()
        base, before = self.server.base, self.held()
        name = self.FULL.rsplit('/', 1)[1]
        # Right size and hash, but without an entry its index names: 'incomplete' again, the very reason that starts the repair.
        blob = base_archive(3, base['versions'][3], base['entries'], wanted=[self.third[0]])
        good, base['downloads'][name] = base['downloads'][name], blob
        base['manifest']['full'].update(sha256=hashlib.sha256(blob).hexdigest(), bytes=len(blob))
        result, seen = self.update()
        self.assertEqual((result['version'], result['source'], result['error']), (2, None, 'verify'))
        self.assertEqual(self.gets(), ['base3', self.DELTA, self.FULL])
        self.assertEqual(len([item for item in seen if item[0] == 'base_plan']), 2)
        self.assertEqual(self.held(), before)
        # The next update tries again, and goes through once the file is right.
        base['downloads'][name] = good
        base['manifest']['full'].update(sha256=hashlib.sha256(good).hexdigest(), bytes=len(good))
        self.assertEqual(self.update()[0]['version'], 3)

    def test_without_a_complete_base_that_reaches_the_target_the_update_fails_as_before(self):
        self.at_two(full=False)
        self.lose_copy()
        result, seen = self.update()
        self.assertEqual((result['version'], result['error'], self.gets()), (2, 'verify', ['base3', self.DELTA]))
        self.assertEqual(len([item for item in seen if item[0] == 'base_plan']), 1)

    def test_a_healthy_base_makes_no_other_request(self):
        self.at_two()
        result, seen = self.update()
        self.assertEqual((result['version'], result['source'], result['error']), (3, 'delta', None))
        self.assertEqual(self.gets(), ['base3', self.DELTA])
        size = self.server.base['manifest']['deltas']['2']['bytes']
        self.assertEqual(result['downloaded_bytes'], size)
        self.assertEqual([item for item in seen if item[0] == 'base_plan'], [('base_plan', 2, {'version': 3, 'bytes': size})])

    def test_doctor_says_how_many_entries_are_missing(self):
        from retrorecomp.cli_doctor import base_line
        self.at_two()
        self.assertNotIn('missing', base_line(knowledge_exchange.base_facts()))
        self.lose_copy()
        self.assertTrue(base_line(knowledge_exchange.base_facts()).endswith('; incomplete, entries missing: 1'))


class SplitTests(BaseHarness):
    """Qualified paths of this converter's engine go to the qualified bank; the
    rest to the imported banks, checked again by every conversion."""

    def games(self, *entries_, version=1):
        games = {key: (value[0], sources) for (key, sources), value in entries_}
        self.publish(version, games, entries=[value for _, value in entries_])

    def test_a_full_bank_takes_the_base_in_queue_order_and_the_rest_at_a_later_batch(self):
        """1 December 2026: past MAX_BYTES the whole import was refused. The local base's games go in the batch's order
        while the bank fits; a game left out is not marked as imported, so a later batch brings it in."""
        first = entry(part(5, 'standard', (0x100,)), identity='cd' * 32)
        second = entry(part(6, 'standard', (0x140,)))
        self.games(((OTHER_KEY, [5]), first), ((KEY, [6]), second))
        size = imported_store.packed_length({'format': imported_store.FORMAT, 'record': {**sms_record(0x100), 'engine': ENGINE}})
        with patch.object(imported_store, 'STORE_LIMIT', size + size // 2):    # one game fits, not two
            base = online.prepare_batch([KEY, OTHER_KEY])['base']      # KEY first in the queue
        self.assertEqual((base['games'], base['deferred'], base['error']), (1, 1, None))
        self.assertTrue(knowledge.imported_record('sms', IDENTITY))
        self.assertFalse(knowledge.imported_record('sms', 'cd' * 32))
        lines = shared_batch.base_lines(base, None, None, lambda key, **values: (key, values), str)
        self.assertIn(('log', ('shared_full', {'taken': 1, 'total': 2})), lines)
        # Room again: the game left out comes in, the other is not imported twice.
        base = online.prepare_batch([KEY, OTHER_KEY])['base']
        self.assertEqual((base['games'], base['deferred']), (1, 0))
        self.assertTrue(knowledge.imported_record('sms', 'cd' * 32))

    def test_the_qualified_elements_of_the_engine_go_to_the_qualified_bank_and_the_rest_to_the_imported_ones(self):
        built = entry(part(47, 'extended', (0x100,), [[1, 0x300, 0, 2, 0x10]]),
                      qualified=[qualified((0x200, 0x240), level='extended', by='maintainer'),
                                 qualified((0x900,), engine=OTHER_ENGINE, level='thorough')])
        self.games(((KEY, [47]), built))
        prepared = online.prepare_batch([KEY])
        self.assertEqual((prepared['base']['games'], prepared['base']['qualified']), (1, 1))
        self.assertEqual(bank_record('sms', IDENTITY),
                         {**sms_record(0x200, 0x240), 'engine': ENGINE}, 'the validated record of the engine')
        self.assertEqual(knowledge_exchange.qualified_bank_path(), knowledge.imported_path().with_name('qualified.json.gz'))
        imported = knowledge.imported_record('sms', IDENTITY)
        self.assertEqual(sorted(row[0] for row in imported['rom_entries']), [0x100, 0x900],
                         'the pending part and the other engine\'s qualified paths, not this engine\'s')
        self.assertEqual(knowledge.imported_observations('sms', IDENTITY), [[1, 0x300, 0, 2, 0x10]])
        # The level of the other engine's paths counts, and so does the engine's own.
        self.assertEqual(prepared['paths'], {KEY: {'level': 'thorough', 'records': 3}})
        use = self.state('base-use.json')[KEY]
        self.assertEqual((use['qualified'], use['engine_id'], use['sources'], use['level'], use['records']),
                         ({'engine': ENGINE, 'level': 'extended', 'by': 'maintainer'}, ENGINE, [47], 'thorough', 2))

    def test_the_qualified_bank_merges_per_game_and_keeps_the_others(self):
        first = entry(qualified=[qualified((0x100,))])
        second = entry(qualified=[qualified((0x200,))], identity='cd' * 32)
        self.games(((KEY, []), first), ((OTHER_KEY, []), second))
        online.prepare_batch([KEY])
        self.assertEqual(sorted(knowledge_exchange.read_qualified_bank()['sms']), [IDENTITY])
        online.prepare_batch([OTHER_KEY])
        bank = knowledge_exchange.read_qualified_bank()['sms']
        self.assertEqual(sorted(bank), sorted([IDENTITY, 'cd' * 32]))
        self.assertEqual(bank[IDENTITY]['rom_entries'], [[0x100, 0, 0, 0, 1]])
        # A newer entry replaces that game's record, whatever it held; a game that leaves the base leaves the bank.
        grown = entry(qualified=[qualified((0x100, 0x140))])
        self.publish(2, {KEY: (grown[0], []), OTHER_KEY: (second[0], [])}, entries=[grown])
        online.prepare_batch([KEY, OTHER_KEY], now=self.later())
        bank = knowledge_exchange.read_qualified_bank()['sms']
        self.assertEqual(len(bank[IDENTITY]['rom_entries']), 2)
        self.assertEqual(bank['cd' * 32]['rom_entries'], [[0x200, 0, 0, 0, 1]])
        self.publish(3, {OTHER_KEY: (second[0], [])})
        online.prepare_batch([KEY, OTHER_KEY], now=self.later(2))
        self.assertEqual(sorted(knowledge_exchange.read_qualified_bank()['sms']), ['cd' * 32])
        self.assertEqual(online.shared_paths([KEY]), {})

    def test_the_qualified_bank_is_bounded_and_validated(self):
        built = entry(qualified=[qualified((0x100,))])
        self.games(((KEY, []), built))
        online.prepare_batch([KEY])
        self.assertIn([0x100, 0, 0, 0, 1], bank_record('sms', IDENTITY)['rom_entries'])
        # A record schema 3 refuses (the base builds none, but a damaged entry could carry one) is not written.
        broken = entry(qualified=[qualified(record={'engine': ENGINE, 'rom_bytes': 'many'})], identity='cd' * 32)
        self.publish(2, {KEY: (built[0], []), OTHER_KEY: (broken[0], [])}, entries=[broken])
        online.prepare_batch([KEY, OTHER_KEY], now=self.later())
        self.assertEqual(bank_record('sms', 'cd' * 32), {})
        # A full bank (per console) takes no new game; that game's paths are imported to be checked.
        full = entry(qualified=[qualified((0x700,))], identity='ee' * 32)
        self.publish(3, {KEY: (built[0], []), 'sms:' + 'ee' * 32: (full[0], [])}, entries=[full])
        with patch.object(knowledge_exchange, 'CONSOLE_LIMIT', 1), patch.object(knowledge_document, 'CONSOLE_LIMIT', 1):
            online.prepare_batch([KEY, 'sms:' + 'ee' * 32], now=self.later(2))
        self.assertEqual(bank_record('sms', 'ee' * 32), {})
        self.assertEqual(knowledge.imported_record('sms', 'ee' * 32)['rom_entries'], [[0x700, 0, 0, 0, 1]])
        self.assertTrue(bank_record('sms', IDENTITY))

    def test_a_new_engine_turns_the_qualified_paths_into_paths_to_check_with_their_level(self):
        built = entry(part(47, 'standard', (0x100,)), qualified=[qualified((0x200,), level='extended')])
        other = entry(qualified=[qualified((0x300,), level='thorough')], identity='cd' * 32)
        self.games(((KEY, [47]), built), ((OTHER_KEY, []), other))
        online.prepare_batch([KEY, OTHER_KEY])
        self.assertEqual(sorted(knowledge_exchange.read_qualified_bank()['sms']), sorted([IDENTITY, 'cd' * 32]))
        self.assertEqual(online.shared_paths([KEY, OTHER_KEY]),
                         {KEY: {'level': 'extended', 'records': 2}, OTHER_KEY: {'level': 'thorough', 'records': 1}})
        # The converter now has another engine revision.
        self.engines['sms'] = 'e' * 40
        prepared = online.prepare_batch([KEY])
        # The game of the batch: its old qualified paths are now paths to check, with their level.
        self.assertEqual(bank_record('sms', IDENTITY), {})
        imported = knowledge.imported_record('sms', IDENTITY)
        self.assertEqual(sorted(row[0] for row in imported['rom_entries']), [0x100, 0x200])
        use = self.state('base-use.json')[KEY]
        self.assertEqual((use['qualified'], use['engine_id'], use['level'], use['records']), (None, 'e' * 40, 'extended', 2))
        self.assertEqual(prepared['paths'][KEY], {'level': 'extended', 'records': 2})
        # The game of no batch loses its stale record too, but is not imported until a batch asks for it.
        self.assertEqual(knowledge_exchange.read_qualified_bank().get('sms', {}).get('cd' * 32), None)
        self.assertEqual(knowledge.imported_record('sms', 'cd' * 32), {})
        online.prepare_batch([OTHER_KEY])
        self.assertEqual(knowledge.imported_record('sms', 'cd' * 32)['rom_entries'], [[0x300, 0, 0, 0, 1]])
        self.assertEqual(online.shared_paths([OTHER_KEY]), {OTHER_KEY: {'level': 'thorough', 'records': 1}})

    def test_an_element_whose_record_was_not_built_with_its_engine_does_not_qualify(self):
        liar = entry(qualified=[qualified(engine=ENGINE, record={**sms_record(0x100), 'engine': OTHER_ENGINE})])
        self.games(((KEY, []), liar))
        online.prepare_batch([KEY])
        self.assertEqual(bank_record('sms', IDENTITY), {})
        self.assertEqual(knowledge.imported_record('sms', IDENTITY)['rom_entries'], [[0x100, 0, 0, 0, 1]])

    def test_a_deleted_qualified_bank_is_filled_again(self):
        built = entry(qualified=[qualified((0x100,))])
        self.games(((KEY, []), built))
        online.prepare_batch([KEY])
        knowledge_exchange.qualified_bank_path().unlink()
        online.prepare_batch([KEY])
        self.assertTrue(bank_record('sms', IDENTITY))
        # Or a bank that lost the game.
        knowledge_exchange.write_qualified_bank({'sms': {'cd' * 32: {**sms_record(0x500)}}})
        online.prepare_batch([KEY])
        self.assertTrue(bank_record('sms', IDENTITY))

    def test_revoking_or_quarantining_a_source_leaves_the_qualified_paths_alone(self):
        built = entry(part(47, 'standard', (0x100,)), qualified=[qualified((0x200,))])
        self.games(((KEY, [47]), built))
        online.prepare_batch([KEY])
        self.publish(1, {KEY: (built[0], [47])}, entries=[built], revoked=[47], quarantined=[[47, KEY]])
        summary = online.sync_base([KEY], now=self.later())
        self.assertEqual(summary['discarded'], 1)
        self.assertEqual(knowledge.imported_record('sms', IDENTITY), {})
        self.assertEqual(bank_record('sms', IDENTITY)['rom_entries'], [[0x200, 0, 0, 0, 1]])
        self.assertEqual(online.shared_paths([KEY]), {KEY: {'level': 'standard', 'records': 1}})

    def test_a_rejection_sets_the_imported_paths_aside_and_keeps_the_qualified_ones(self):
        built = entry(part(47, 'standard', (0x100,)), qualified=[qualified((0x200,)), qualified((0x900,), engine=OTHER_ENGINE)])
        self.games(((KEY, [47]), built))
        online.prepare_batch([KEY])
        knowledge.discard_imported('sms', IDENTITY, 'conversion broke')
        online.forget_shared([KEY])
        use = self.state('base-use.json')[KEY]
        self.assertEqual((use['rejected'], use['sources'], use['records']), ([built[0]], [], 0))
        self.assertEqual(online.shared_paths([KEY]), {KEY: {'level': 'standard', 'records': 1}},
                         'only the qualified paths remain')
        online.sync_base([KEY], now=self.later())
        self.assertEqual(knowledge.imported_record('sms', IDENTITY), {}, 'nothing of the entry is imported again')
        self.assertTrue(bank_record('sms', IDENTITY))
        # A game with only qualified paths has nothing to reject.
        only = entry(qualified=[qualified((0x300,))], identity='cd' * 32)
        self.publish(2, {KEY: (built[0], [47]), OTHER_KEY: (only[0], [])}, entries=[only])
        online.prepare_batch([OTHER_KEY], now=self.later(2))
        online.forget_shared([OTHER_KEY])
        self.assertEqual(self.state('base-use.json')[OTHER_KEY]['rejected'], [])

    def test_without_the_option_the_qualified_paths_still_apply_but_no_pending_path_comes_in(self):
        built = entry(part(47, 'standard', (0x100,)), qualified=[qualified((0x200,))])
        self.games(((KEY, [47]), built))
        online.update_base()
        self.server.hits.clear()
        prepared = online.prepare_batch([KEY], enabled=False)
        self.assertEqual(self.server.hits, [])
        self.assertEqual(bank_record('sms', IDENTITY)['rom_entries'], [[0x200, 0, 0, 0, 1]])
        self.assertEqual(knowledge.imported_record('sms', IDENTITY), {})
        self.assertEqual(prepared['paths'], {KEY: {'level': 'standard', 'records': 1}})
        self.assertEqual(prepared['base']['version'], 1)
        # Turning the option on later brings the pending part in.
        online.prepare_batch([KEY])
        self.assertEqual(knowledge.imported_record('sms', IDENTITY)['rom_entries'], [[0x100, 0, 0, 0, 1]])

    def test_a_neo_geo_element_qualifies_by_engine_and_loader_together(self):
        from retrorecomp.neogeo_build import GEOLITH_REV, LITHOGEN_REV
        from retrorecomp.neogeo_knowledge import compact_record, entry_set
        current = {'engine': f'{GEOLITH_REV}:{LITHOGEN_REV}', 'level': 'extended', 'by': 'players',
                   'record': compact_record(NG_IDENTITY, ng_record(rom=((1, 2), (1, 4)), ram=(), z80=()))}
        newer_loader = ng_record(rom=((1, 8),), ram=(), z80=(), loader='9' * 40)
        stale = {'engine': f'{GEOLITH_REV}:{"9" * 40}', 'level': 'thorough', 'by': 'players',
                 'record': compact_record(NG_IDENTITY, newer_loader)}
        built = entry(identity=NG_IDENTITY, system='ng', qualified=[current, stale])
        self.publish(1, {NG_KEY: (built[0], [])}, entries=[built])
        prepared = online.prepare_batch([NG_KEY])
        self.assertEqual(prepared['base']['qualified'], 1)
        kept = knowledge_exchange.read_qualified_bank()['ng'][NG_IDENTITY]
        self.assertEqual((kept['engine'], kept['loader']), (GEOLITH_REV, LITHOGEN_REV))
        self.assertEqual({row for name, row in entry_set(kept) if name == 'rom_entries'}, {(1, 2), (1, 4)})
        # The same emulator core with another loader is another engine: its paths are only to check.
        imported = knowledge.imported_record('ng', NG_IDENTITY)
        self.assertEqual({row for name, row in entry_set(imported) if name == 'rom_entries'}, {(1, 8)})
        self.assertEqual(prepared['paths'], {NG_KEY: {'level': 'thorough', 'records': 2}})
        # With the loader changed, the qualified record turns into one to check, level kept.
        self.engines['ng'] = f'{GEOLITH_REV}:{"7" * 40}'
        online.prepare_batch([NG_KEY])
        self.assertEqual(knowledge_exchange.read_qualified_bank().get('ng', {}), {})
        self.assertEqual(self.state('base-use.json')[NG_KEY]['qualified'], None)
        self.assertEqual(online.shared_paths([NG_KEY]), {NG_KEY: {'level': 'thorough', 'records': 2}})
        self.assertEqual(knowledge_exchange.record_engine('ng', kept), f'{GEOLITH_REV}:{LITHOGEN_REV}')
        self.assertEqual(knowledge_exchange.record_engine('sms', sms_record()), ENGINE)
        self.assertEqual(knowledge_exchange.record_engine('sms', 'nothing'), '')


class EntryTests(unittest.TestCase):
    def test_only_format_3_entries_are_read_and_the_qualified_elements_must_be_there(self):
        part_ = part(5, 'quick', (0x100,))
        two_sha, two = entry(part_, qualified=[qualified((0x200,))])
        found = knowledge_exchange.base_entry(two_sha, two, 'sms', IDENTITY)
        self.assertEqual((found['sources'], len(found['qualified']), found['format']), ([5], 1, 3))
        self.assertEqual(found['qualified'][0]['engine'], ENGINE, 'handed back with the engine the rest works on')
        # Formats 1 and 2, which converters before 1.6.0 read, are not a base any more.
        for format_ in (1, 2):
            old = {**two, 'format': format_}
            if format_ == 1:
                old = {name: value for name, value in old.items() if name != 'qualified'}
            sha = hashlib.sha256(knowledge_exchange.canonical_bytes(old)).hexdigest()
            self.assertIsNone(knowledge_exchange.base_entry(sha, old, 'sms', IDENTITY))
        without = {name: value for name, value in two.items() if name != 'qualified'}
        self.assertIsNone(knowledge_exchange.base_entry(hashlib.sha256(knowledge_exchange.canonical_bytes(without)).hexdigest(),
                                                        without, 'sms', IDENTITY))
        # Malformed elements are left out one by one, whatever they hold.
        good = two['qualified'][0]
        odd = {**two, 'qualified': [good, {**good, 'cores': 'x' * 300}, {**good, 'cores': 'a' * 40, 'level': 'galactic'},
                                    {**good, 'cores': 'b' * 40, 'by': 'nobody'}, {**good, 'cores': 'c' * 40, 'record': []},
                                    {**good, 'cores': 'd' * 40, 'record': {}}, {'engine': ENGINE}, 5]}
        odd_sha = hashlib.sha256(knowledge_exchange.canonical_bytes(odd)).hexdigest()
        self.assertEqual([item['engine'] for item in knowledge_exchange.base_entry(odd_sha, odd, 'sms', IDENTITY)['qualified']],
                         [ENGINE])
        self.assertIsNone(knowledge_exchange.base_entry(two_sha, two, 'sms', 'cd' * 32))
        self.assertIsNone(knowledge_exchange.base_entry('0' * 64, two, 'sms', IDENTITY))
        current, others = knowledge_exchange.split_qualified(
            'sms', knowledge_exchange.base_entry(two_sha, two, 'sms', IDENTITY)['qualified'], ENGINE)
        self.assertEqual((current['engine'], others), (ENGINE, []))
        self.assertEqual(knowledge_exchange.split_qualified('sms', [current], None)[0], None)
        self.assertEqual(knowledge_exchange.split_qualified('sms', [current], OTHER_ENGINE), (None, [current]))


class BaseSizeBoundsTests(unittest.TestCase):
    """The full base of 1 July 2026 onwards unpacks to more than 1 GiB (no. 28: 1,218,222,201 bytes in 5,370 members, 261 MB
    zipped): a player with no local base downloaded it, and it was refused as a format. Synthetic archives only: the size
    is the `file_size` the zip says, never bytes on disk."""

    def archive(self, padding_size):
        raw = knowledge_exchange.canonical_bytes({'format': 3, 'version': 28, 'built_utc': 'x', 'games': {}})
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as target:
            target.writestr('manifest.json', json.dumps({'format': 3, 'version': 28, 'built_utc': 'x', 'games': 0,
                                                         'index_sha256': hashlib.sha256(raw).hexdigest()}))
            target.writestr('index.json', raw)
            target.writestr('entries/padding', b'')
        archive = zipfile.ZipFile(io.BytesIO(buffer.getvalue()))
        self.addCleanup(archive.close)
        archive.getinfo('entries/padding').file_size = padding_size
        return archive

    def test_the_size_of_the_live_base_is_accepted_and_four_gib_is_the_edge(self):
        old_limit = 1024 ** 3
        self.assertEqual(knowledge_exchange.BASE_UNPACKED_LIMIT, 8 * 1024 ** 3)
        self.assertGreater(knowledge_exchange.BASE_UNPACKED_LIMIT, 1_218_222_201 * 6)
        self.assertEqual(knowledge_exchange.read_archive_head(self.archive(old_limit + 1))['version'], 28)
        self.assertEqual(knowledge_exchange.read_archive_head(self.archive(1_218_222_201))['version'], 28)
        edge = knowledge_exchange.BASE_UNPACKED_LIMIT
        self.assertEqual(knowledge_exchange.read_archive_head(self.archive(edge - 1000))['version'], 28)
        with self.assertRaises(knowledge_exchange.BaseArchiveError) as caught:
            knowledge_exchange.read_archive_head(self.archive(edge + 1))
        self.assertEqual(caught.exception.reason, 'too_large')   # not "a format this version cannot read"

    def test_the_ceiling_of_each_release_is_a_pure_function_the_site_can_mirror(self):
        ceiling = knowledge_exchange.base_unpacked_ceiling
        self.assertEqual(ceiling('1.9.1'), 1024 ** 3)
        self.assertEqual(ceiling('1.6.0'), 1024 ** 3)
        self.assertEqual(ceiling('1.9.2'), knowledge_exchange.BASE_UNPACKED_LIMIT)
        self.assertEqual(ceiling('2.0.0'), knowledge_exchange.BASE_UNPACKED_LIMIT)
        self.assertEqual(ceiling('garbage'), 1024 ** 3)

    def test_a_disk_without_room_is_its_own_error_and_changes_nothing(self):
        import collections
        import tempfile
        usage = collections.namedtuple('usage', 'total used free')
        with tempfile.TemporaryDirectory() as folder:
            from pathlib import Path
            target = Path(folder) / 'not' / 'made' / 'yet'
            with patch('shutil.disk_usage', return_value=usage(10, 0, 1000)):
                with self.assertRaises(OSError) as caught:
                    knowledge_exchange.require_room_for(target, 5)
            self.assertEqual(online._error_code(caught.exception), 'room')
            self.assertEqual((caught.exception.needed, caught.exception.free), (5 + knowledge_exchange.BASE_DISK_MARGIN, 1000))
            self.assertEqual(online._error_code(OSError('the disk refuses')), 'disk')
            with patch('shutil.disk_usage', return_value=usage(10, 0, 5 + knowledge_exchange.BASE_DISK_MARGIN)):
                knowledge_exchange.require_room_for(target, 5)
            self.assertFalse(target.exists())

    def test_too_many_members_are_refused_for_the_same_reason(self):
        with patch.object(knowledge_base_archive, 'BASE_ZIP_MEMBERS', 2):
            with self.assertRaises(knowledge_exchange.BaseArchiveError) as caught:
                knowledge_exchange.read_archive_head(self.archive(0))
        self.assertEqual(caught.exception.reason, 'too_large')
        self.assertGreater(knowledge_exchange.BASE_ZIP_MEMBERS, 5370 * 10)


    def test_the_batch_line_names_every_error_the_base_can_return(self):
        from retrorecomp import shared_batch
        from retrorecomp.i18n import tr
        say = lambda key, **values: tr(key, 'en', **values)

        def problem(error):
            return shared_batch.base_problem(error, say) or getattr(error, 'reason', '') or str(error)

        base = lambda error: {'version': 27, 'games': 0, 'offline': False, 'note': None, 'error': error}
        reasons = [*online.BASE_ERRORS, 'checksum', 'incomplete']
        for reason in reasons:
            if reason == 'service':
                continue   # the service's own words (online_refused) are the window's too
            for error in (reason, knowledge_exchange.BaseArchiveError(reason)):
                named = problem(error)
                self.assertNotEqual(named, reason, reason)
                lines = shared_batch.base_lines(base(error), None, None, say, problem)
                text = ' '.join(line for _, line in lines)
                self.assertIn(named, text, reason)
                self.assertNotRegex(text, r'Shared base: %s ' % reason)
        too_large = knowledge_exchange.BaseArchiveError('too_large', 'the archive is too large')
        text = shared_batch.base_lines(base(too_large), None, None, say, problem)[0][1]
        self.assertEqual(text, say('shared_base_unavailable', error=say('base_error_toolarge')))
        self.assertIn('larger than this version', text)

    def test_a_too_large_archive_has_its_own_reason_in_the_update_and_in_every_language(self):
        from retrorecomp import shared_batch, ui_bridge
        from retrorecomp.i18n import tr
        from retrorecomp.languages import LANGUAGES
        too_large = knowledge_exchange.BaseArchiveError('too_large', 'the archive is too large')
        self.assertEqual(online._error_code(too_large), 'too_large')
        self.assertIn('too_large', online.BASE_ERRORS)
        self.assertEqual(online._error_code(knowledge_exchange.BaseArchiveError('format')), 'verify')
        owner = ui_bridge.Bridge.__new__(ui_bridge.Bridge)
        for code in LANGUAGES:
            owner.language = code
            phrase = tr('base_error_toolarge', code)
            self.assertNotEqual(phrase, tr('base_error_format', code))
            self.assertNotEqual(phrase, tr('base_error_verify', code))
            line = owner.base_update_line({'version': 28, 'error': 'too_large'})
            self.assertEqual(line, tr('base_update_failed', code, error=phrase))

if __name__ == '__main__':
    unittest.main()
