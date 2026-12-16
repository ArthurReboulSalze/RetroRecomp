"""A disc's digest by several threads and remembered between scans (retrorecomp/disc_digests.py): always the first reader's value."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import batch, cd_chd, disc_digests, psx_disc  # noqa: F401  (batch binds the digest)
from retrorecomp.core import ConversionError
from retrorecomp.systems import UnsupportedConsoleError
from tests.test_psx_chd import SECTOR, ChdTwins, write_chd


class Digests(unittest.TestCase):
    def setUp(self):
        ChdTwins.setUp(self)
        patcher = patch.object(disc_digests, '_store', side_effect=lambda name=disc_digests.NAME: self.dir / 'datas' / name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(disc_digests.flush)

    def of(self, path, compute=None):
        disc = psx_disc.open_disc(path)
        try:
            return (compute or psx_disc.Disc.digest)(disc)
        finally:
            disc.close()

    def test_the_shared_reader_answers_through_here(self):
        self.assertIs(psx_disc.Disc.digest, disc_digests.digest)

    def test_several_threads_give_the_first_readers_digest(self):
        try:
            disc_digests.ensure_tool()
        except (ConversionError, OSError) as error:
            raise unittest.SkipTest(f'the disc reader cannot be built here: {error}')
        long = self.dir / 'long.chd'            # more parts than slots, tracks that end inside a hunk
        write_chd(long, [('MODE2_RAW', self.data * 40, 0), ('AUDIO', os.urandom(SECTOR) * 1501, 0), ('AUDIO', self.gap + self.audio, 150)])
        for path in (self.chd, long):
            for count in (1, 2, 7):
                with patch.object(disc_digests, 'threads', return_value=count):
                    fast = self.of(path, disc_digests.fast_digest)
                self.assertIsNotNone(fast)
                self.assertEqual(fast, self.of(path, disc_digests._SLOW), (path.name, count))
        self.assertEqual(self.of(self.chd), self.of(self.dir / 'g.cue'), 'and the CUE sheet it was made from')
        whole = long.read_bytes()
        long.write_bytes(whole[:len(whole) // 2])
        self.assertIsNone(self.of(long, disc_digests.fast_digest), 'a truncated file is left to the first reader, which names the fault')

    def test_without_the_tool_the_first_reader_answers(self):
        with patch.object(disc_digests, 'ensure_tool', side_effect=ConversionError('no tools')), \
                patch.object(disc_digests, '_unavailable', False), patch.object(disc_digests, '_SLOW', return_value='s' * 64):
            self.assertEqual(self.of(self.chd), 's' * 64)
        self.assertIsNone(self.of(self.dir / 'g.cue', disc_digests.fast_digest), 'a BIN is read as it is')

    def test_a_scan_remembers_a_disc_until_one_of_its_files_changes(self):
        with patch.object(disc_digests, 'fast_digest', return_value=None), \
                patch.object(disc_digests, '_SLOW', side_effect=['a' * 64, 'b' * 64, 'c' * 64]) as computed:
            with disc_digests.remembered():
                self.assertEqual([self.of(self.dir / 'g.cue') for _ in range(2)], ['a' * 64] * 2)
                os.utime(self.dir / 'g.bin', ns=(1, 1))
                self.assertEqual(self.of(self.dir / 'g.cue'), 'b' * 64, 'its BIN file changed')
            self.assertEqual(self.of(self.dir / 'g.cue'), 'c' * 64, 'a conversion reads what it converts')
            self.assertEqual(computed.call_count, 3)

    def test_a_new_reader_forgets_what_the_old_one_remembered(self):
        with patch.object(disc_digests, 'fast_digest', return_value=None), \
                patch.object(disc_digests, '_SLOW', side_effect=['a' * 64, 'b' * 64]), disc_digests.remembered():
            self.assertEqual(self.of(self.chd), 'a' * 64)
            with patch.object(disc_digests, 'REVISION', disc_digests.REVISION + 1):
                self.assertEqual(self.of(self.chd), 'b' * 64)

    def test_stop_never_reads_the_disc_again_the_slow_way(self):
        from retrorecomp.core import StopRequested
        with patch.object(disc_digests, '_runs', return_value=[(0, 1, 0)]), \
                patch.object(disc_digests, 'ensure_tool', side_effect=StopRequested()), patch.object(disc_digests, '_SLOW') as slow:
            with self.assertRaises(StopRequested):
                self.of(self.chd)
        slow.assert_not_called()

    def test_a_conversion_never_builds_the_reader(self):
        with patch.object(disc_digests, '_runs', return_value=[(0, 1, 0)]), \
                patch('retrorecomp.platforms.build_executable', return_value=self.dir / 'absent.exe'), \
                patch.object(disc_digests, '_build') as build:
            self.assertIsNone(self.of(self.chd, disc_digests.fast_digest))
            build.assert_not_called()

    def test_a_damaged_store_costs_only_the_reading(self):
        store = disc_digests._store()
        store.parent.mkdir()
        store.write_text('[1, 2', encoding='utf-8')
        with patch.object(disc_digests, 'fast_digest', return_value=None), patch.object(disc_digests, '_SLOW', return_value='a' * 64), \
                disc_digests.remembered():
            self.assertEqual(self.of(self.chd), 'a' * 64)
            self.assertEqual(self.of(self.chd), 'a' * 64)

    def test_a_chd_opened_again_gives_the_same_tables_without_decoding_them(self):
        self.assertIs(cd_chd.Chd._parse, disc_digests._shared_parse)
        disc_digests._parsed.clear()
        first = cd_chd.Chd(self.chd)
        first.close()
        reference = cd_chd.Chd.__new__(cd_chd.Chd)          # the stamped reader's own decoding, for the comparison
        reference.path = self.chd
        with open(self.chd, 'rb') as reference._file:
            disc_digests._PARSE(reference)
        with patch.object(disc_digests, '_PARSE') as decoded:
            again = cd_chd.Chd(self.chd)
            again.close()
            decoded.assert_not_called()
        names = set(vars(reference)) - {'_file'}
        self.assertEqual({name: getattr(again, name) for name in names}, {name: getattr(reference, name) for name in names})
        self.assertEqual(self.facts_of(self.chd), self.facts_of(self.chd))
        os.utime(self.chd, ns=(1, 1))
        with patch.object(disc_digests, '_PARSE', side_effect=disc_digests._PARSE) as decoded:
            cd_chd.Chd(self.chd).close()
            decoded.assert_called_once()                       # a file that changed is decoded again
            other = self.dir / 'other.chd'                     # another file put in its place, of the same size and date
            other.write_bytes(self.chd.read_bytes())
            os.utime(other, ns=(1, 1))
            os.replace(other, self.chd)
            cd_chd.Chd(self.chd).close()
            self.assertEqual(decoded.call_count, 2)

    def facts_of(self, path):
        disc = psx_disc.open_disc(path)
        try:
            return disc.geometry(), disc.raw(16)
        finally:
            disc.close()


class Identities(unittest.TestCase):
    """What a scan remembers of a whole disc file: the next scan of the same files reads nothing of the disc."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        (self.dir / 'g.bin').write_bytes(bytes(SECTOR * 20))
        (self.dir / 'g.cue').write_text('FILE "g.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        (self.dir / 'raw.iso').write_bytes(bytes(2048 * 20))
        datas = tempfile.TemporaryDirectory()                  # beside the discs' folder, never in it: its date is part of a raw image's key
        self.addCleanup(datas.cleanup)
        self.datas = Path(datas.name)
        for name, value in (('_store', lambda name=disc_digests.NAME: self.datas / name), ('_cache', {})):
            patcher = patch.object(disc_digests, name, side_effect=value) if callable(value) else patch.object(disc_digests, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(disc_digests.flush)                     # before the patches and the folders go
        self.reads = 0

        def read_rom(path):
            self.reads += 1
            return SimpleNamespace(size=SECTOR * 20, sha256=f'{self.reads:064x}', title='')
        self.disc = SimpleNamespace(id='psx', media_kinds=('disc',), title_from_romset=False, read_rom=read_rom,
                                    default_video_mode=lambda path: 'pal')
        for name, value in (('profile_for_path', lambda path, selected=None: self.disc), ('find_profile', lambda name: self.disc)):
            patcher = patch.object(batch, name, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def scan(self, name='g.cue', selected=None):
        return batch.identify_all(self.dir / name, selected)[0]

    def test_the_same_files_are_named_again_without_reading_the_disc(self):
        first = self.scan()
        again = self.scan()
        self.assertEqual(self.reads, 1)
        self.assertEqual((again.system, again.sha256, again.size, again.video_hint, again.title, again.error),
                         (first.system, first.sha256, first.size, first.video_hint, first.title, first.error))
        self.assertEqual(again.title, 'g')

    def test_a_changed_file_is_read_again(self):
        self.scan()
        os.utime(self.dir / 'g.bin', ns=(1, 1))                # the sheet's own file
        self.assertEqual(self.scan().sha256, f'{2:064x}')
        self.scan('raw.iso')
        (self.dir / 'raw.cue').write_text('FILE "raw.iso" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n', encoding='ascii')
        self.scan('raw.iso')                                     # a sheet beside a raw image is how the shared reader reads it
        self.assertEqual(self.reads, 4)

    def test_a_sheet_of_any_name_that_comes_to_name_a_raw_track_is_seen(self):
        track = 'Game (Track 1).bin'
        (self.dir / track).write_bytes(bytes(SECTOR * 20))
        self.scan(track)
        self.scan(track)
        self.assertEqual(self.reads, 1)
        # psx.described_by_sheet reads every sheet of the folder: a new one of another name makes the track a file of that sheet
        (self.dir / 'Game.cue').write_text(f'FILE "{track}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        self.scan(track)
        self.assertEqual(self.reads, 2)
        # and a sheet already there, edited to name it
        (self.dir / 'Game.cue').write_text('FILE "g.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        self.scan(track)
        os.utime(self.dir / 'Game.cue', ns=(5, 5))
        self.scan(track)
        self.assertEqual(self.reads, 4)

    def test_a_conversion_reads_what_it_converts(self):
        self.scan()
        batch.identify(self.dir / 'g.cue')
        self.assertEqual(self.reads, 2)

    def test_each_choice_of_machine_and_each_code_is_its_own(self):
        self.scan()
        self.scan(selected='psx')
        self.assertEqual(self.reads, 2)
        with patch.object(disc_digests, '_code', 'another converter'):
            self.scan()
        self.assertEqual(self.reads, 3)

    def test_only_a_disc_machine_and_only_what_was_recognised(self):
        self.disc.media_kinds = ('cartridge',)
        self.scan()
        self.scan()
        self.assertEqual(self.reads, 2)
        self.disc.media_kinds = ('disc',)
        with patch.object(batch, 'profile_for_path', side_effect=UnsupportedConsoleError('no')):
            self.assertTrue(self.scan().unknown)
        disc_digests.flush()
        self.assertFalse((self.datas / disc_digests.IDENTITIES).exists())

    def test_the_store_is_written_once_for_the_discs_of_a_moment(self):
        from retrorecomp import library
        store = self.datas / disc_digests.IDENTITIES
        armed = []

        class Timer:                                            # the delayed write, fired by the test, never by the clock
            def __init__(self, delay, function):
                self.delay, self.function, self.daemon = delay, function, False
                armed.append(self)

            def start(self):
                pass

            def cancel(self):
                pass
        with patch.object(disc_digests.threading, 'Timer', Timer), \
                patch.object(library, '_atomic_text_write', side_effect=library._atomic_text_write) as written:
            for name in ('a', 'b', 'c'):
                (self.dir / f'{name}.chd').write_bytes(b'MComprHD')
                self.scan(f'{name}.chd')
            self.assertEqual([timer.delay for timer in armed], [disc_digests.FLUSH_AFTER], 'one write armed for the three')
            self.assertFalse(store.exists(), 'waiting for the next ones')
            self.scan('a.chd')
            self.assertEqual(self.reads, 3, 'what waits is known already')
            other = {'revision': disc_digests.identity_revision(), 'discs': {'another process': {'files': [], 'item': {}}}}
            store.write_text(json.dumps(other), encoding='utf-8')
            armed[0].function()
            self.assertEqual(written.call_count, 1)
            self.assertEqual(len(json.loads(store.read_text(encoding='utf-8'))['discs']), 4, "and another process's entry kept")
            with patch.object(disc_digests, 'FLUSH_MOST', 2):
                for name in ('d', 'e'):
                    (self.dir / f'{name}.chd').write_bytes(b'MComprHD')
                    self.scan(f'{name}.chd')
            self.assertEqual(written.call_count, 2, 'a full batch is written at once')
            (self.dir / 'f.chd').write_bytes(b'MComprHD')
            self.scan('f.chd')
            self.assertEqual(written.call_count, 2)
            armed[-1].function()                                # the write armed after the first one, when it comes
            self.assertEqual(written.call_count, 3)
        self.assertEqual(len(json.loads(store.read_text(encoding='utf-8'))['discs']), 7, 'and the last ones a moment later')

    def test_a_damaged_or_foreign_entry_is_read_again(self):
        self.scan()
        disc_digests.flush()
        store = self.datas / disc_digests.IDENTITIES
        store.write_text(store.read_text(encoding='utf-8').replace('"pal"', '7'), encoding='utf-8')
        self.scan()
        self.assertEqual(self.reads, 2)
        disc_digests.flush()
        store.write_text('[1, 2', encoding='utf-8')
        self.scan()
        self.assertEqual(self.reads, 3)
        disc_digests.flush()
        data = json.loads(store.read_text(encoding='utf-8'))
        for entry in data['discs'].values():
            entry['files'] = [{'a': 1}, *entry['files']]          # an element no reader writes: the entry is damaged, never fatal
        store.write_text(json.dumps(data), encoding='utf-8')
        self.assertFalse(self.scan().error)
        self.assertEqual(self.reads, 4)
        self.scan()
        self.assertEqual(self.reads, 4, 'and written anew')


if __name__ == '__main__':
    unittest.main()
