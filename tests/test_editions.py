"""Editions of one game told apart in the queue and in their executables' names (editions.py, amiga_edition.py), on synthetic
archives written by the test (authored words, no game, no ROM, no Kickstart)."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrorecomp import amiga, editions  # noqa: F401 (amiga: patched below)
from retrorecomp.amiga_edition import edition_parts
from retrorecomp.batch import BatchItem, _OutputNames, _variant_titles
from tests.test_amiga_lha import level1
from tests.test_amiga_whdload import hunk_file, slave_code

EXE = '.exe' if os.name == 'nt' else ''


def archive(data=b'\x01', flags=0x1002):
    return level1('Game/Game.Slave', hunk_file(slave_code(flags=flags))) + level1('Game/data/Disk.1', data * 64) + b'\x00'


def item(path, sha, title='A-Train', system='amiga', **extra):
    return BatchItem(Path(path), title, system, sha * 64, **extra)


class AmigaLabelTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, blob=None):
        path = self.folder / name
        path.write_bytes(blob if blob is not None else archive())
        return path

    def test_languages_glued_or_in_whdload_names(self):
        self.assertEqual(edition_parts(self.write('ATrainDe.lha'))[0], 'De')
        self.assertEqual(edition_parts(self.write('ATrain.Pl.lha'))[0], 'Pl')
        self.assertEqual(edition_parts(self.write('ATrain_v1.0_Cz_0123.lha'))[0], 'Cz')
        self.assertEqual(edition_parts(self.write('ATrain.lha'))[0], '')
        self.assertEqual(edition_parts(self.write('It_Came_From_The_Desert.lha'))[0], '')

    def test_chipset_from_the_name_or_the_slave(self):
        self.assertEqual(edition_parts(self.write('Lotus2.lha'))[1], 'OCS')
        self.assertEqual(edition_parts(self.write('Lotus2Aga.lha', archive(flags=0x1002 | 0x20)))[1], 'AGA')
        self.assertEqual(edition_parts(self.write('Lotus2_v1.2_AGA_NTSC.lha'))[1:3], ('AGA', 'NTSC'))


class GroupTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        available = patch('retrorecomp.amiga.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)

    def write(self, name, blob=None):
        path = self.folder / name
        path.write_bytes(blob if blob is not None else archive())
        return path

    def test_the_four_a_trains_are_named_by_language(self):
        items = [item(self.write(name), sha) for name, sha in
                 (('ATrainCz.lha', 'a'), ('ATrainDe.lha', 'b'), ('ATrainFr.lha', 'c'), ('ATrain.Pl.lha', 'd'))]
        self.assertEqual(sorted(_variant_titles(items).values()),
                         ['A-Train (Cz)', 'A-Train (De)', 'A-Train (Fr)', 'A-Train (Pl)'])

    def test_a_part_every_edition_shares_is_left_out_and_aga_tells_apart(self):
        items = [item(self.write('Lotus2.lha'), 'a', 'Lotus 2'),
                 item(self.write('Lotus2Aga.lha', archive(flags=0x1022)), 'b', 'Lotus 2')]
        self.assertEqual(_variant_titles(items), {0: 'Lotus 2 (OCS)', 1: 'Lotus 2 (AGA)'})

    def reads(self):
        """One entry (the archive's size) for each install read from here on."""
        from retrorecomp import amiga_whdload
        real, seen = amiga_whdload.install, []

        def install(blob, choose=None):
            seen.append(len(blob))
            return real(blob, choose=choose)
        patcher = patch.object(amiga_whdload, 'install', install)
        patcher.start()
        self.addCleanup(patcher.stop)
        return seen

    def test_names_that_tell_the_editions_apart_open_no_file(self):
        seen = self.reads()
        items = [item(self.write('ATrainDe.lha'), 'a'), item(self.write('ATrainFr.lha'), 'b')]
        self.assertEqual(_variant_titles(items), {0: 'A-Train (De)', 1: 'A-Train (Fr)'})
        self.assertEqual(seen, [])

    def test_a_file_is_read_once_until_it_changes(self):
        seen = self.reads()
        first, second = self.write('Lotus2.lha'), self.write('Lotus2Aga.lha', archive(flags=0x1022))
        broken = self.write('Lotus2b.lha', b'no archive')
        items = [item(first, 'a', 'Lotus 2'), item(second, 'b', 'Lotus 2')]
        for _ in range(3):
            self.assertEqual(_variant_titles(items), {0: 'Lotus 2 (OCS)', 1: 'Lotus 2 (AGA)'})
            self.assertEqual(edition_parts(broken)[1], 'OCS')
        self.assertEqual(len(seen), 3, 'each once, the one that is no install too')
        first.write_bytes(archive(b'\x02' * 2, flags=0x1022))
        self.assertEqual(edition_parts(first)[1], 'AGA', 'another file under the same name')

    def test_an_archive_cut_anywhere_gives_no_chipset_and_never_an_error(self):
        whole = archive(flags=0x1022)
        for size in range(len(whole)):
            path = self.write(f'Cut{size}.lha', whole[:size])
            try:
                self.assertIn(edition_parts(path)[1], ('OCS', 'AGA'))
            except Exception as error:
                self.fail(f'cut to {size} bytes: {error!r}')
        first, second = self.write('Lotus2.lha', whole[:22]), self.write('Lotus2b.lha')
        self.assertEqual(len(editions.queue_titles([('r0', item(first, 'a', 'Lotus 2'), None), ('r1', item(second, 'b', 'Lotus 2'), None)])), 2)

    def test_a_file_out_of_reach_is_asked_again(self):
        path = self.write('Lotus2.lha', archive(flags=0x1022))
        with patch.object(Path, 'read_bytes', side_effect=OSError('the drive is asleep')):
            self.assertEqual(edition_parts(path)[1], 'OCS')
        self.assertEqual(edition_parts(path)[1], 'AGA')

    def test_the_part_of_the_name_that_differs_comes_before_version_letters(self):
        items = [item('/roms/Sonic Alpha.md', 'a', 'Sonic', 'megadrive'), item('/roms/Sonic Beta.md', 'b', 'Sonic', 'megadrive')]
        self.assertEqual(_variant_titles(items), {0: 'Sonic (Alpha)', 1: 'Sonic (Beta)'})

    def test_names_that_differ_in_their_kind_alone_say_it(self):
        items = [item('/roms/1943_v1.2.lha', 'a', '1943'), item('/roms/1943_v1.2.hdf', 'b', '1943')]
        with patch.object(editions, 'machine_parts', return_value=('', 'OCS', '', '')):
            self.assertEqual(_variant_titles(items), {0: '1943 (LHA)', 1: '1943 (HDF)'})

    def test_brackets_stay_as_before_and_version_letters_last(self):
        items = [item('/roms/Game (Europe).md', 'a', 'Game', 'megadrive'), item('/roms/Game (USA).md', 'b', 'Game', 'megadrive')]
        self.assertEqual(_variant_titles(items), {0: 'Game (Europe)', 1: 'Game (USA)'})
        same = [item('/a/Game.md', 'b', 'Game', 'megadrive'), item('/b/Game.md', 'a', 'Game', 'megadrive')]
        self.assertEqual(_variant_titles(same), {0: 'Game (version B)', 1: 'Game (version A)'})

    def test_one_game_alone_has_no_label_unless_the_queue_gave_one(self):
        self.assertEqual(_variant_titles([item('/roms/ATrainDe.lha', 'a')]), {})
        self.assertEqual(_variant_titles([item('/roms/ATrainDe.lha', 'a', edition='De')]), {0: 'A-Train (De)'})

    def test_a_label_kept_is_never_given_to_another_edition(self):
        def same(sha, **extra):
            return item(f'/{sha}/Game.md', sha, 'Game', 'megadrive', **extra)
        # by SHA-256 the new dump would be « version B », which the converted one is already
        self.assertEqual(_variant_titles([same('a', edition='version B'), same('b')]), {0: 'Game (version B)', 1: 'Game (version A)'})
        self.assertEqual(_variant_titles([same('a', edition='Version A'), same('b', edition='version B'), same('c'), same('d')]),
                         {0: 'Game (Version A)', 1: 'Game (version B)', 2: 'Game (version C)', 3: 'Game (version D)'})
        self.assertEqual(_variant_titles([same('c', edition='version A'), same('a'), same('b')]),
                         {0: 'Game (version A)', 1: 'Game (version C)', 2: 'Game (version B)'})
        # a label the brackets give is taken: the next way that tells them apart
        europe = [item('/roms/Game (Europe).md', 'a', 'Game', 'megadrive'),
                  item('/roms/Game (USA).md', 'b', 'Game', 'megadrive', edition='Europe')]
        labels = _variant_titles(europe)
        self.assertEqual(labels[1], 'Game (Europe)')
        self.assertNotEqual(labels[0].casefold(), labels[1].casefold())

    def test_a_file_whose_own_brackets_say_version_a_shares_it_with_none(self):
        def named(path, sha, **extra):
            return item(path, sha, 'Game', 'megadrive', **extra)
        items = [named('/a/Game.md', 'a'), named('/b/Game.md', 'b'), named('/c/Game (version A).md', 'c')]
        labels = {items[0].path: 'version C', items[1].path: 'version B', items[2].path: 'version A'}
        for order in (items, items[::-1]):
            self.assertEqual(_variant_titles(order), {index: f'Game ({labels[one.path]})' for index, one in enumerate(order)})
        kept = [named('/a/Game.md', 'a', edition='version A'), named('/b/Game.md', 'b'), named('/c/Game (version B).md', 'c')]
        self.assertEqual(_variant_titles(kept), {0: 'Game (version A)', 1: 'Game (version C)', 2: 'Game (version B)'})

    def test_the_queue_shows_the_label_and_a_converted_game_its_executable_s(self):
        rows = [('r0', item(self.write('ATrainCz.lha'), 'a'), None),
                ('r1', item(self.write('ATrainDe.lha'), 'b'), f'/out/A-Train (version B){EXE}'),
                ('r2', item(self.write('Other.lha'), 'c', 'Other'), None)]
        self.assertEqual(editions.queue_titles(rows), {'r0': 'A-Train (Cz)', 'r1': 'A-Train (version B)', 'r2': 'Other'})
        self.assertEqual([row[1].edition for row in rows], ['Cz', 'version B', ''])


class KeptNameTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name)

    def names(self, owned):
        names = _OutputNames.__new__(_OutputNames)
        names.output, names.reserved, names.sources = self.output, {}, {}
        names.original = [(self.output / name, sha * 64) for name, sha in owned]
        names.owners = {name.casefold(): {sha * 64} for name, sha in owned}
        names.existing = set(names.owners)
        return names

    def test_a_converted_edition_keeps_its_name_whatever_its_new_label(self):
        names = self.names([(f'A-Train (version B){EXE}', 'b'), (f'A-Train{EXE}', 'c')])
        target, previous = names.reserve(item('/roms/ATrainDe.lha', 'b'), 'A-Train (De)')
        self.assertEqual(target.name, f'A-Train (version B){EXE}')
        self.assertEqual(previous, [])
        target, _ = names.reserve(item('/roms/ATrainFr.lha', 'c'), 'A-Train (Fr)')
        self.assertEqual(target.name, f'A-Train{EXE}')

    def test_a_name_with_two_bracket_groups_is_kept_with_or_without_the_queue(self):
        for name in ('Game (version B) (2)', 'Game (Europe) (Beta)'):
            title = editions.queue_titles([('r', item('/roms/Game.md', 'b', 'Game', 'megadrive'), f'/out/{name}{EXE}')])['r']
            self.assertEqual(title, name, 'shown as its executable is named')
            for export_title in (title, None):      # the queue's row, the command line
                target, previous = self.names([(name + EXE, 'b')]).reserve(item('/roms/Game.md', 'b', 'Game', 'megadrive'), export_title)
                self.assertEqual((target.name, previous), (name + EXE, []))

    def test_a_new_edition_takes_its_label(self):
        names = self.names([(f'A-Train (version B){EXE}', 'b')])
        target, _ = names.reserve(item('/roms/ATrainCz.lha', 'a'), 'A-Train (Cz)')
        self.assertEqual(target.name, f'A-Train (Cz){EXE}')


if __name__ == '__main__':
    unittest.main()
