"""Multi-disk X68000 games are queued once, as the equivalent ordered M3U."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from retrorecomp.batch import identify
from retrorecomp.rom_sources import RomSources, disk_sets, disk_tag, grouped_files
from retrorecomp.ui_bridge import Bridge
from retrorecomp.x68000 import read_input


def synthetic_dim(path, fill):
    """One stored 2HD track: the smallest DIM the console reader accepts."""
    header = bytearray(256)
    header[1] = 1
    path.write_bytes(bytes(header) + bytes([fill]) * 8 * 1024)
    return path


class DiskSetTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.roms = self.root / 'roms'
        self.roms.mkdir()
        self.sets = self.root / 'datas/x68000-sets'

    def tearDown(self):
        self.temp.cleanup()

    def disk(self, name, fill):
        return synthetic_dim(self.roms / name, fill)

    def test_names_of_set_members(self):
        self.assertEqual(disk_tag('Game (1990)(Pub)(Disk 2 of 3)(User).dim'), ('Game (1990)(Pub)', '', 2, 3))
        self.assertEqual(disk_tag('Game (Fix) (Disk 1) (System).dim'), ('Game (Fix)', '', 1, None))
        self.assertEqual(disk_tag('Game (Disk B).dim'), ('Game', '', 2, None))
        self.assertEqual(disk_tag('Game (Disk 1 of 2)(System)[a2].dim'), ('Game', '[a2]', 1, 2))
        self.assertIsNone(disk_tag('Game (Disk 3 of 2).dim'))
        self.assertIsNone(disk_tag('Diskette Game (Disked).dim'))

    def test_named_disks_become_the_equivalent_ordered_playlist(self):
        second = self.disk('Game (1990)(Pub)(Disk 2 of 2)(User).dim', 2)
        other = self.disk('Other (Pub).dim', 9)
        first = self.disk('Game (1990)(Pub)(Disk 1 of 2)(System).dim', 1)
        before = sorted(self.roms.iterdir())
        sets = disk_sets([second, other, first], self.sets)
        self.assertEqual(sets.grouped, 1)
        self.assertEqual(sets.incomplete, [])
        playlist, rest = sets.paths
        self.assertEqual(rest, other)
        self.assertTrue(playlist.is_relative_to(self.sets))
        self.assertEqual(playlist.name, 'Game (1990)(Pub).m3u')
        # Nothing is written beside the player's disks.
        self.assertEqual(sorted(self.roms.iterdir()), before)
        handwritten = self.root / 'Game.m3u'
        handwritten.write_text(f'{first}\n{second}\n', encoding='utf-8')
        self.assertEqual(read_input(playlist).disks, (first.resolve(), second.resolve()))
        self.assertEqual(read_input(playlist).sha256, read_input(handwritten).sha256)
        # The window shows where the player's disks are, never the playlist kept among the converter's files (the File column).
        self.assertEqual(grouped_files(playlist), [str(first), str(second)])
        self.assertEqual(grouped_files(handwritten), [], "a player's own playlist is the file to show")
        self.assertEqual(grouped_files(other), [])
        self.assertEqual(grouped_files(self.root / 'gone.m3u'), [])
        bridge = SimpleNamespace(next_key=0, items={}, results={}, language='en', reported=lambda item: '', phone_row=lambda item: {})
        row = lambda path: Bridge.row(bridge, {'item': SimpleNamespace(path=path, cover=None, error=''), 'status': 'waiting'})
        self.assertEqual((row(playlist)['path'], row(playlist)['files']), (str(playlist), [str(first), str(second)]))
        self.assertEqual((row(other)['path'], row(other)['files']), (str(other), []))
        item = identify(playlist)
        self.assertEqual((item.system, item.title, item.error), ('x68', 'Game', ''))

    def test_one_disk_brings_the_rest_of_its_set_and_rewrites_nothing(self):
        first = self.disk('Game (Disk A).dim', 1)
        self.disk('Game (Disk B).dim', 2)
        self.disk('Game (Disk C).dim', 3)
        playlist = disk_sets([first], self.sets).paths[0]
        self.assertEqual(len(read_input(playlist).disks), 3)
        stamp = playlist.stat().st_mtime_ns
        self.assertEqual(disk_sets([first], self.sets).paths, [playlist])
        self.assertEqual(playlist.stat().st_mtime_ns, stamp)

    def test_alternate_dumps_stay_apart_and_gaps_are_reported(self):
        primary = [self.disk('Game (Disk 1 of 2).dim', 1), self.disk('Game (Disk 2 of 2).dim', 2)]
        alternate = self.disk('Game (Disk 1 of 2)[a].dim', 3)
        sets = disk_sets([*primary, alternate], self.sets)
        self.assertEqual(sets.grouped, 1)
        self.assertEqual(sets.paths[1], alternate)
        self.assertEqual(sets.incomplete, [('Game[a]', [2], 2)])
        gap = disk_sets([self.disk('Saga (Disk 1).dim', 4), self.disk('Saga (Disk 3).dim', 5)], self.sets)
        self.assertEqual(gap.incomplete, [('Saga', [2], 3)])
        self.assertEqual(len(read_input(gap.paths[0]).disks), 2)

    def test_a_players_own_playlist_keeps_its_disks(self):
        disks = [self.disk('Game (Disk 1 of 2).dim', 1), self.disk('Game (Disk 2 of 2).dim', 2)]
        own = self.roms / 'Game.m3u'
        own.write_text('Game (Disk 1 of 2).dim\nGame (Disk 2 of 2).dim\n', encoding='utf-8')
        sets = disk_sets([*disks, own], self.sets)
        self.assertEqual((sets.paths, sets.grouped), ([own], 0))
        self.assertFalse(self.sets.exists())

    def test_ambiguous_names_stay_separate(self):
        game = self.disk('Game (Disk 1 of 2)(Game).dim', 1)
        demo = self.disk('Game (Disk 1 of 2)(Demo).dim', 2)
        sets = disk_sets([game, demo], self.sets)
        self.assertEqual((sets.paths, sets.grouped), ([game, demo], 0))
        mixed = [self.disk('Mix (Disk 1 of 2).dim', 3), self.disk('Mix (Disk 2 of 3).dim', 4)]
        self.assertEqual(disk_sets(mixed, self.sets).paths, mixed)

    def test_source_lookup_finds_a_set_by_its_own_identity(self):
        disks = [self.disk('Game (Disk 1 of 2).dim', 1), self.disk('Game (Disk 2 of 2).dim', 2)]
        handwritten = self.root / 'Game.m3u'
        handwritten.write_text('\n'.join(map(str, disks)) + '\n', encoding='utf-8')
        game = SimpleNamespace(system='x68', identity=read_input(handwritten).sha256, title='Game',
                               source='', report=str(self.root / 'missing.json'))
        sources = RomSources(self.root / 'datas')
        (_, found), = sources.resolve([game], {'rom_paths': {'x68': str(self.roms)}})
        self.assertIsNotNone(found)
        self.assertTrue(Path(found).is_relative_to(self.root / 'datas/x68000-sets'))
        self.assertEqual(read_input(found).sha256, game.identity)


class DiskSetKindsTests(unittest.TestCase):
    """The grouping opened to every machine that reads disks (1.7.4): the X68000's M3U keeps its bytes, folder and owner;
    another machine's set gets its own folder and a marker line that names it."""

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.roms = self.root / 'roms'
        self.roms.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def test_an_x68000_set_is_the_same_bytes_folder_and_owner_as_before(self):
        import hashlib
        import os
        from retrorecomp.rom_sources import playlist_owner
        first = synthetic_dim(self.roms / 'Game (1990)(Pub)(Disk 1 of 2)(System).dim', 1)
        second = synthetic_dim(self.roms / 'Game (1990)(Pub)(Disk 2 of 2)(User).dim', 2)
        playlist = disk_sets([second, first], self.root / 'sets').paths[0]
        # The bytes and the folder the 1.7.3 code wrote (captured before the change, 13 November 2026).
        lines = [os.path.abspath(first), os.path.abspath(second)]
        digest = hashlib.sha256('\0'.join(map(os.path.normcase, lines)).encode('utf-8')).hexdigest()[:16]
        self.assertEqual(playlist, self.root / 'sets' / digest / 'Game (1990)(Pub).m3u')
        self.assertEqual(playlist.read_text(encoding='utf-8'),
                         '# Retro-Recomp: disks grouped by name; the originals stay in place.\n' + '\n'.join(lines) + '\n')
        self.assertIsNone(playlist_owner(playlist))
        self.assertEqual(identify(playlist).system, 'x68')

    def test_another_machines_set_has_its_folder_and_its_marker(self):
        from unittest.mock import patch
        from retrorecomp import rom_sources
        kinds = (rom_sources.DiskSetKind('x68', ('.dim',), 'x68000-sets', False),
                 rom_sources.DiskSetKind('other', ('.dsk',), 'other-sets', True))
        for name in ('Quest (Disk 1 of 2).dsk', 'Quest (Disk 2 of 2).dsk', 'Quest (Disk 1 of 2).dim', 'Quest (Disk 2 of 2).dim'):
            (self.roms / name).write_bytes(bytes(16))
        with patch.object(rom_sources, 'disk_set_kinds', return_value=kinds), \
                patch.object(rom_sources, 'data_directory', return_value=self.root / 'datas'):
            sets = rom_sources.disk_sets(sorted(self.roms.iterdir()))
            self.assertEqual(sets.grouped, 2)                 # one set per machine, never mixed
            by_folder = {path.parent.parent.name: path for path in sets.paths}
            self.assertEqual(sorted(by_folder), ['other-sets', 'x68000-sets'])
            other = by_folder['other-sets'].read_text(encoding='utf-8').splitlines()
            self.assertEqual(other[1], rom_sources.PLAYLIST_MARKER + 'other')
            self.assertTrue(all(line.endswith('.dsk') for line in other[2:]))
            self.assertNotIn(rom_sources.PLAYLIST_MARKER, by_folder['x68000-sets'].read_text(encoding='utf-8'))
            self.assertEqual(rom_sources.playlist_owner(by_folder['other-sets']), 'other')
            self.assertIsNone(rom_sources.playlist_owner(by_folder['x68000-sets']))
            # A player's own M3U without the marker: the one machine whose disks it lists.
            handwritten = self.root / 'mine.m3u'
            handwritten.write_text('Quest (Disk 1 of 2).dsk\nQuest (Disk 2 of 2).dsk\n', encoding='utf-8')
            self.assertEqual(rom_sources.playlist_owner(handwritten), 'other')



class EachMachinesGroupingTests(unittest.TestCase):
    """What a folder of each machine's disks becomes. Files named by their number alone (« Disk 1 ») are a set only where the profile says
    so (`disk_set_by_folder`, the Commodore 64's): the other machines keep the groupings they had on 13 December 2026."""
    NAMED = ('Game (Disk 1 of 2)', 'Game (Disk 2 of 2)', 'Alone')
    BARE = ('Disk 1', 'Disk 2', 'Side A', 'Side B', 'Disk Utility')

    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def grouped(self, names, suffix, fill=bytes(16)):
        """(the playlists as (name, its disks' names), the files left alone) of a folder « Quest » of these files."""
        folder = self.root / f'{suffix[1:]}-{names[0]}' / 'Quest'
        folder.mkdir(parents=True)
        for name in names:
            (folder / (name + suffix)).write_bytes(fill)
        found = disk_sets(sorted(folder.iterdir()), self.root / 'sets')
        lists = [(path.stem, [Path(line).stem for line in path.read_text(encoding='utf-8').splitlines() if not line.startswith('#')])
                 for path in found.paths if path.suffix == '.m3u']
        return sorted(lists), sorted(path.stem for path in found.paths if path.suffix != '.m3u')

    def keeps_todays_groupings(self, *suffixes):
        for suffix in suffixes:
            with self.subTest(suffix=suffix):
                self.assertEqual(self.grouped(self.NAMED, suffix), ([('Game', list(self.NAMED[:2]))], ['Alone']))
                self.assertEqual(self.grouped(self.BARE, suffix), ([], sorted(self.BARE)))
                # a set whose name is nothing but the bracketed number keeps the name it had
                self.assertEqual(self.grouped(('(Disk 1)', '(Disk 2)'), suffix), ([('Disks', ['(Disk 1)', '(Disk 2)'])], []))

    def never_grouped(self, *suffixes, fill=bytes(16)):
        for suffix in suffixes:
            for names in (self.NAMED, self.BARE):
                with self.subTest(suffix=suffix, names=names):
                    self.assertEqual(self.grouped(names, suffix, fill), ([], sorted(names)))

    def test_x68000(self):
        self.keeps_todays_groupings('.dim', '.xdf', '.d88', '.hdm', '.2hd')

    def test_msx2plus(self):
        self.keeps_todays_groupings('.dsk', '.di1', '.di2')

    def test_amiga(self):
        self.never_grouped('.lha')
        self.keeps_todays_groupings('.adf', '.adz', '.dms')

    def test_amstrad_cpc(self):
        self.never_grouped('.dsk', fill=b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n' + bytes(256))

    def test_commodore_64(self):
        for suffix in ('.d64', '.g64'):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.grouped(self.NAMED, suffix), ([('Game', list(self.NAMED[:2]))], ['Alone']))
                self.assertEqual(self.grouped(('Disk 1', 'Disk 2', 'Disk 10', 'Disk Utility'), suffix),
                                 ([('Quest', ['Disk 1', 'Disk 2', 'Disk 10'])], ['Disk Utility']))     # the folder's name, in the numbers' order

    def test_atari_st(self):
        for suffix in ('.ipf', '.stx', '.msa', '.st'):
            with self.subTest(suffix=suffix):
                self.keeps_todays_groupings(suffix)
        # TOSEC's words after the number describe the disk; a dump code tells another copy of the set.
        named = ('Game (1990)(Pub)(Disk 1 of 2)[intro]', 'Game (1990)(Pub)(Disk 2 of 2)[a]', 'Game (1990)(Pub)(Disk 2 of 2)', 'Game (1990)(Pub)(Disk 1 of 2)[a]')
        self.assertEqual(self.grouped(named, '.st'), ([('Game (1990)(Pub)', [named[0], named[2]]), ('Game (1990)(Pub)[a]', [named[3], named[1]])], []))

    def test_only_the_commodore_64_asks_for_it(self):
        from retrorecomp.rom_sources import disk_set_kinds
        self.assertEqual([kind.profile for kind in disk_set_kinds() if kind.by_folder], ['c64'])


if __name__ == '__main__':
    unittest.main()
