"""A complete base of paths kept as its archive (kept_base.py, format 2 of the local store): what is read, what a process that
dies at any moment leaves, what 1.12.1's own code makes of the folder, a damaged archive, an archive a batch holds open, the
room asked for. Synthetic bases and a temporary data folder (tests/test_shared_base.BaseHarness); no real base, no network."""
import collections
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import unittest
from unittest.mock import patch
import zipfile

from retrorecomp import kept_base, knowledge_exchange as kx, online
from tests.test_shared_base import KEY, OTHER_KEY, BaseHarness, entry, part

ROOT = Path(__file__).resolve().parents[1]
THIRD_KEY = 'sms:' + 'ef' * 32
TAG = 'v1.12.1'

# A process that applies a base and dies (no handler runs) just before its n-th change or flush on the disk; 0: it goes to the end.
DIES = textwrap.dedent('''
    import os, pathlib, sys
    sys.path.insert(0, sys.argv[1])
    from retrorecomp import knowledge, knowledge_exchange as kx
    def parts(module):
        # knowledge_exchange and, since 1.15.0, the two modules it is split into (docs/STANDARDS.md rule 12)
        import importlib
        found = [module]
        for name in ('knowledge_document', 'knowledge_base_archive'):
            try:
                found.append(importlib.import_module('retrorecomp.' + name))
            except ImportError:
                pass
        return found
    bank, archive, version, complete, stop = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), int(sys.argv[4]), sys.argv[5] == '1', int(sys.argv[6])
    knowledge.imported_path = lambda: bank
    for part in parts(kx):
        part.imported_path = lambda: bank
        part.installer_base_path = lambda: bank.with_name('no-copy.zip')
        part._current_engines = lambda: {}
    import retrorecomp.core_budget as budget
    budget.workers = lambda *a, **k: 1
    calls = 0
    def dying(real):
        def call(*args, **kwargs):
            global calls
            calls += 1
            if calls == stop:
                os._exit(9)
            return real(*args, **kwargs)
        return call
    for name in ('replace', 'fsync', 'unlink', 'mkdir'):
        setattr(os, name, dying(getattr(os, name)))
    kx.apply_base_archive(archive, version=version, cursor=version, complete=complete)
    print(calls)
''')

# What a release's own code says of the folder: the base it uses, the entries it reads; then, when an archive is given, its update.
RELEASE = textwrap.dedent('''
    import json, pathlib, sys
    sys.path.insert(0, sys.argv[1])
    from retrorecomp import knowledge, knowledge_exchange as kx
    def parts(module):
        # knowledge_exchange and, since 1.15.0, the two modules it is split into (docs/STANDARDS.md rule 12)
        import importlib
        found = [module]
        for name in ('knowledge_document', 'knowledge_base_archive'):
            try:
                found.append(importlib.import_module('retrorecomp.' + name))
            except ImportError:
                pass
        return found
    bank, copy, wanted = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), sys.argv[4].split(',')
    knowledge.imported_path = lambda: bank
    for part in parts(kx):
        part.imported_path = lambda: bank
        part.installer_base_path = lambda: copy
        part._current_engines = lambda: {}
    if len(sys.argv) > 5:
        kx.apply_base_archive(pathlib.Path(sys.argv[5]), version=int(sys.argv[6]))
    base = kx.settle_local_base('')
    with kx.BaseEntries() as entries:
        read = [sha for sha in wanted if entries.text(sha)]
    print(json.dumps({'version': base and base['version'], 'origin': base and base['origin'], 'read': read}))
''')


class KeptBaseTests(BaseHarness):
    def setUp(self):
        super().setUp()
        self.one = entry(part(1, 'standard', (0x100,)))
        self.two = entry(part(1, 'standard', (0x100,)), part(2, 'standard', (0x200,)))
        self.other = entry(part(3, 'standard', (0x300,)), identity='cd' * 32)
        self.third = entry(part(4, 'standard', (0x400,)), identity='ef' * 32)
        self.games = {1: {KEY: (self.one[0], [1]), OTHER_KEY: (self.other[0], [3])},
                      2: {KEY: (self.two[0], [1, 2]), OTHER_KEY: (self.other[0], [3])},
                      3: {KEY: (self.two[0], [1, 2]), OTHER_KEY: (self.other[0], [3]), THIRD_KEY: (self.third[0], [4])}}
        for version in (1, 2, 3):
            self.publish(version, self.games[version], entries=[self.one, self.two, self.other, self.third], cursor=10 * version)

    def blob(self, version, earlier=None):
        base = self.server.base
        return (base['downloads'][f'retro-recomp-base3-{version}.zip'] if earlier is None
                else base['files'][f'retro-recomp-base3-{earlier}-{version}.zip'])

    def lay(self, data):
        """An archive in the store's folder, as a download leaves it."""
        self.store.mkdir(parents=True, exist_ok=True)
        path = self.store / 'download-test.part'
        path.write_bytes(data)
        return path

    def complete(self, version):
        return kx.apply_base_archive(self.lay(self.blob(version)), version=version, cursor=10 * version, complete=True)

    def difference(self, earlier, version):
        path = self.lay(self.blob(version, earlier))
        try:
            return kx.apply_base_archive(path, version=version, cursor=10 * version)
        finally:
            path.unlink()

    def whole(self, version, label=''):
        """The base in use is `version` and gives the right text for each of its games."""
        base = kx.local_base()
        self.assertEqual(base['version'], version, label)
        with kx.BaseEntries() as entries:
            for key, (sha, _) in self.games[version].items():
                self.assertEqual(base['index']['games'][key]['entry'], sha, label)
                self.assertEqual(hashlib.sha256(entries.text(sha) or b'').hexdigest(), sha, f'{label} {key}')

    def files(self):
        return sorted(path.relative_to(self.store).as_posix() for path in self.store.rglob('*') if path.is_file())

    def names(self, *entries):
        state = kept_base.read_state()
        return sorted([state['archive'].join(('v2/', '')), f"v2/index-{state['index_sha256'][:12]}.json", 'v2/store.json',
                       *(f'v2/entries/{value[0]}.json' for value in entries)])

    # --- What is kept ------------------------------------------------------------------------------------------------------

    def test_a_complete_base_stays_its_archive_and_a_difference_adds_only_its_entries(self):
        base = self.complete(1)
        self.assertEqual((base['version'], base['store'], base['origin'], base['cursor']), (1, 'archive', 'download', 10))
        self.assertEqual(self.files(), self.names())
        self.assertEqual((self.store / 'v2' / kept_base.read_state()['archive']).read_bytes(), self.blob(1), 'byte for byte')
        self.whole(1)
        self.assertEqual(self.difference(1, 3)['cursor'], 30)
        self.assertEqual(self.files(), self.names(self.two, self.third))
        self.whole(3)
        # The next complete base takes everything over.
        self.assertEqual(self.complete(2)['version'], 2)
        self.assertEqual(self.files(), self.names())
        self.whole(2)

    def test_the_unpacked_store_of_an_earlier_release_goes_when_the_complete_base_is_in_use_and_not_before(self):
        self.unpack(1)
        before = self.files()
        with patch('retrorecomp.kept_base._write_state', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.complete(2)
        (self.store / 'download-test.part').unlink(missing_ok=True)
        self.assertEqual([name for name in self.files() if not name.startswith('v2/')], before, 'the earlier store is untouched')
        self.whole(1)
        # An unpacked base takes its differences as it did.
        self.assertEqual(self.difference(1, 2)['store'], 'files')
        self.whole(2)
        self.complete(3)
        self.assertEqual(self.files(), self.names())
        self.assertFalse(kept_base.read_state()['replacing'])
        self.whole(3)

    def test_a_complete_base_that_is_not_whole_is_refused_and_changes_nothing(self):
        self.complete(1)
        before = self.files()

        def members(change):
            import io
            with zipfile.ZipFile(io.BytesIO(self.blob(2))) as source:
                held = {info.filename: source.read(info) for info in source.infolist()}
            change(held)
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w') as target:
                for name, data in held.items():
                    target.writestr(name, data)
            return buffer.getvalue()
        for label, data, reason in (
                ('an entry is missing', members(lambda held: held.pop(f'entries/{self.two[0]}.json')), 'incomplete'),
                ('an entry is another', members(lambda held: held.update({f'entries/{self.two[0]}.json': b'{}'})), 'checksum'),
                ('another index', members(lambda held: held.update({'index.json': b'{}'})), 'checksum'),
                ('not an archive', b'nothing', 'format')):
            with self.subTest(label):
                with self.assertRaises(kx.BaseArchiveError) as caught:
                    kx.apply_base_archive(self.lay(data), version=2, complete=True)
                self.assertEqual(caught.exception.reason, reason)
                (self.store / 'download-test.part').unlink()
                self.assertEqual(self.files(), before)
                self.whole(1)

    def test_the_programs_newer_copy_replaces_the_kept_archive(self):
        self.complete(1)
        self.install(3, self.games[3], [self.two, self.other, self.third])
        self.assertEqual(kx.settle_local_base(self.url)['store'], 'copy')
        self.assertEqual(self.files(), ['state.json'])
        self.whole(3)
        # And an older copy does not: what it lacks comes from the archive.
        self.complete(3)
        self.install(1, self.games[1], [self.one, self.other])
        self.assertEqual(kx.settle_local_base(self.url)['store'], 'archive')
        self.whole(3)

    def test_a_store_of_a_later_format_is_neither_read_nor_touched(self):
        (self.store / 'v2/entries').mkdir(parents=True)
        (self.store / 'v2/store.json').write_text(json.dumps({'format': 3, 'version': 99}), encoding='utf-8')
        (self.store / 'v2/base-0123456789ab.zip').write_bytes(b'later')
        self.unpack(1)
        before = self.files()
        self.assertEqual(kx.settle_local_base(self.url)['version'], 1)
        self.assertEqual(self.files(), before)

    # --- A process that dies -------------------------------------------------------------------------------------------------

    def dies(self, archive, version, complete, stop):
        path = self.lay(archive)
        return subprocess.run([sys.executable, '-B', '-c', DIES, str(ROOT), str(self.bank), str(path), str(version), str(int(complete)), str(stop)],
                              capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def format_1_is_whole_or_gone(self, label):
        state = kx.read_base_state()
        if state is None or state['origin'] != 'download':
            return
        raw = (self.store / 'index.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), state['index_sha256'], label)
        for game in json.loads(raw)['games'].values():
            self.assertTrue((self.store / 'entries' / f"{game['entry']}.json").is_file(), label)

    def cut_at_each_step(self, start, archive, version, complete, earlier):
        """Kill the update at each of its changes in turn: the base in use is the earlier one or the new one, whole; the next
        update ends with the same files as one that was never cut."""
        import shutil
        shutil.rmtree(self.store, ignore_errors=True)
        start()
        done = self.dies(archive, version, complete, 0)
        self.assertEqual(done.returncode, 0, done.stderr)
        steps = int(done.stdout)
        self.assertGreater(steps, 8)
        (self.store / 'download-test.part').unlink(missing_ok=True)
        kx.settle_local_base(self.url)
        expected, seen = self.files(), set()
        for stop in range(1, steps + 1):
            shutil.rmtree(self.store)
            start()
            result = self.dies(archive, version, complete, stop)
            self.assertEqual(result.returncode, 9, f'step {stop} of {steps}: {result.stderr}')
            self.format_1_is_whole_or_gone(f'format 1 after the cut at step {stop} of {steps}')
            now = kx.local_base()['version']
            seen.add(now)
            self.assertIn(now, (earlier, version))
            self.whole(now, f'cut at step {stop} of {steps}')
            self.assertEqual(kx.settle_local_base(self.url)['version'], now)
            self.whole(now, f'settled after step {stop}')
            if now == earlier:
                again = self.dies(archive, version, complete, 0)
                self.assertEqual(again.returncode, 0, again.stderr)
                kx.settle_local_base(self.url)
            for path in (*self.store.rglob('*.tmp'), *self.store.glob('download-*')):
                path.unlink()                          # what clean_leftovers removes after an hour
            self.assertEqual(self.files(), expected, f'after step {stop} and the next update')
            self.whole(version, f'the update after step {stop}')
        self.assertEqual(seen, {earlier, version}, 'some cuts fall before the commit, some after')

    def test_cut_at_each_step_of_a_complete_base_over_an_unpacked_one(self):
        self.cut_at_each_step(lambda: self.unpack(1), self.blob(2), 2, True, 1)

    def test_cut_at_each_step_of_a_complete_base_over_a_kept_one(self):
        self.cut_at_each_step(lambda: (self.complete(1), self.difference(1, 2)), self.blob(3), 3, True, 2)

    def test_cut_at_each_step_of_a_difference_on_a_kept_base(self):
        self.cut_at_each_step(lambda: self.complete(1), self.blob(3, 1), 3, False, 1)

    # --- The release before, on the same folder --------------------------------------------------------------------------------

    def release(self, tree, *update):
        wanted = ','.join(sorted({self.one[0], self.two[0], self.other[0], self.third[0]}))
        done = subprocess.run([sys.executable, '-B', '-c', RELEASE, str(tree), str(self.bank), str(self.installer), wanted, *map(str, update)],
                              cwd=tree, capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_the_tags_own_code_on_the_folder_and_back(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'tag.tar'
            try:
                with archive.open('wb') as out:
                    done = subprocess.run(['git', 'archive', TAG, 'retrorecomp'], cwd=ROOT, stdout=out, stderr=subprocess.DEVNULL, timeout=120)
            except OSError:
                done = None
            if done is None or done.returncode:
                self.skipTest(f'the tag {TAG} is not in this checkout')
            with tarfile.open(archive) as source:
                source.extractall(folder, filter='data')
            self.assertFalse((Path(folder) / 'retrorecomp/kept_base.py').exists())
            # 1. The new version keeps a complete base; 1.12.1, without a copy of the program's, sees no base at all.
            self.unpack(1)
            self.complete(3)
            mine = [name for name in self.files() if name.startswith('v2/')]
            self.assertEqual(self.release(folder), {'version': None, 'origin': None, 'read': []})
            # 2. With the program's copy beside it, it uses that one, and reads from it every entry its index names.
            self.install(1, self.games[1], [self.one, self.other])
            seen = self.release(folder)
            self.assertEqual((seen['version'], seen['origin'], seen['read']), (1, 'installer', sorted([self.one[0], self.other[0]])))
            # 3. It updates to a complete base its own way, unpacked, and removes nothing of ours.
            seen = self.release(folder, self.lay(self.blob(2)), 2)
            self.assertEqual((seen['version'], seen['origin']), (2, 'download'))
            self.assertEqual(seen['read'], sorted([self.one[0], self.two[0], self.other[0]]))
            (self.store / 'download-test.part').unlink(missing_ok=True)
            self.assertEqual([name for name in self.files() if name.startswith('v2/')], mine)
            # 4. Back on this version: ours is the highest, whole. Then 1.12.1 goes higher, and its base is the one in use.
            kx._installer_head.cache_clear()
            self.assertEqual(kx.settle_local_base(self.url)['store'], 'archive')
            self.whole(3)
            kept_base.forget()
            self.complete(1)
            self.release(folder, self.lay(self.blob(3)), 3)
            (self.store / 'download-test.part').unlink(missing_ok=True)
            self.assertEqual(kx.settle_local_base(self.url)['store'], 'files')
            self.whole(3)

    # --- Damage, an archive held open --------------------------------------------------------------------------------------------

    def test_a_damaged_archive_is_found_by_reading_and_a_complete_base_is_downloaded_again(self):
        self.assertEqual(online.update_base()['version'], 3)
        state = kept_base.read_state()
        path = self.store / 'v2' / state['archive']
        with zipfile.ZipFile(path) as archive:
            info = archive.getinfo(f'entries/{self.two[0]}.json')
        data = bytearray(path.read_bytes())
        at = info.header_offset + 30 + len(info.filename) + 4
        data[at:at + 8] = bytes(8)
        path.write_bytes(data)
        with kx.BaseEntries() as entries:
            self.assertIsNone(entries.text(self.two[0]), 'never a wrong path')
            self.assertIsNotNone(entries.text(self.other[0]), 'the others are still read')
        self.server.hits.clear()
        result = online.update_base(now=self.later())
        self.assertEqual((result['error'], result['version'], result['source']), (None, 3, 'full'))
        self.assertEqual(self.files(), sorted([*self.names(), 'site.json']))
        self.whole(3)

    def test_a_mark_on_a_whole_archive_is_only_removed(self):
        self.complete(1)
        (self.store / 'v2/check-the-archive').write_bytes(b'')
        self.assertEqual(kx.settle_local_base(self.url)['store'], 'archive')
        self.assertEqual(self.files(), self.names())

    def test_an_archive_a_batch_holds_open_is_read_to_the_end_and_removed_later(self):
        self.complete(1)
        with kx.BaseEntries() as entries:
            self.assertIsNotNone(entries.text(self.one[0]))
            self.complete(3)
            self.assertEqual(kx.local_base()['version'], 3)
            self.assertIsNotNone(entries.text(self.other[0]), 'the batch goes on with the archive it opened')
        kx.settle_local_base(self.url)
        self.assertEqual(self.files(), self.names())
        # The same archive again, while a batch reads it: nothing to replace.
        with kx.BaseEntries() as entries:
            self.complete(3)
            self.assertIsNotNone(entries.text(self.third[0]))
        self.whole(3)

    # --- The room, what the window and the command line say ------------------------------------------------------------------------


    def test_the_facts_of_the_store(self):
        self.assertEqual(kx.base_facts(), {'version': None, 'store': None, 'files': 0, 'bytes': 0, 'copy_version': None, 'missing': 0})
        self.unpack(1)
        self.assertEqual(kx.base_facts()['store'], 'files')
        self.complete(2)
        facts = kx.base_facts()
        self.assertEqual((facts['version'], facts['store'], facts['files'], facts['copy_version']), (2, 'archive', 3, None))
        self.assertEqual(facts['bytes'], sum(os.path.getsize(self.store / name) for name in self.files()))
        self.install(3, self.games[3], [self.two, self.other, self.third])
        self.assertEqual((kx.base_facts()['version'], kx.base_facts()['store'], kx.base_facts()['copy_version']), (3, 'copy', 3))

    def test_the_room_is_asked_before_the_download_and_both_figures_are_said_in_every_language(self):
        from retrorecomp import shared_batch, ui_bridge
        from retrorecomp.i18n import tr
        from retrorecomp.languages import LANGUAGES
        usage = collections.namedtuple('usage', 'total used free')
        with patch('shutil.disk_usage', return_value=usage(10, 0, 5 * 1048576)):
            result = online.update_base()
            caught = online.sync_base([KEY])['error']
        self.assertEqual((result['error'], result['source'], result['downloaded_bytes']), ('room', None, 0))
        self.assertEqual(result['free_bytes'], 5 * 1048576)
        self.assertEqual(result['needed_bytes'], len(self.blob(3)) + kx.BASE_DISK_MARGIN)
        self.assertEqual([name for name in self.gets() if name != 'base3'], [], 'nothing was downloaded')
        owner = ui_bridge.Bridge.__new__(ui_bridge.Bridge)
        for code in LANGUAGES:
            owner.language = code
            needed, free = (tr('size_megabytes', code, value=value) for value in ('268.4', '5.2'))
            sentence = tr('base_error_room', code, needed=needed, free=free)
            self.assertIn(needed, sentence)
            self.assertIn(free, sentence)
            self.assertEqual(owner.base_update_line(result), tr('base_update_failed', code, error=sentence))
            self.assertEqual(shared_batch.base_problem(caught, lambda key, **values: tr(key, code, **values)), sentence)

if __name__ == '__main__':
    unittest.main()
