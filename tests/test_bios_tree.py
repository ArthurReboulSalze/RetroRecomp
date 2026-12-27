"""The BIOS folder as a tree like the machine picker's, the search of the BIOS folders beside `roms`, the rows of the firmware
dialog and « Récupérer les BIOS ». Scratch folders and authored dummy files only."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import bios_tree, firmware_search as fs
from retrorecomp.console_menu import FAMILY, MAKER, alphabetical, menu_label
from retrorecomp.systems import get_profile
from tests.test_firmware_search import disk_rom, kickstart, msx_main, tos


class Scratch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        self.bios = self.top / 'datas' / 'bios'

    def write(self, relative, data):
        path = self.top / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class TreeTests(Scratch):
    def test_the_tree_follows_the_picker_and_is_made_once(self):
        made = bios_tree.create_tree(self.bios)
        self.assertTrue(made)
        self.assertEqual(bios_tree.create_tree(self.bios), [], 'a second call only adds')
        names = {path.relative_to(self.bios).as_posix() for path in made}
        for expected in ('Home consoles/Sega/Mega-CD', 'Arcade/SNK/Neo Geo', 'Computers/Commodore/Amiga 500',
                         'Computers/Commodore/Amiga 1200', 'Handhelds/Nintendo/Game Boy Advance'):
            self.assertIn(expected, names)
        # every folder is the picker's own words: family word, maker, brand-free label
        for machine in bios_tree.machines():
            profile = get_profile(machine.id)
            self.assertEqual(machine.family, FAMILY[machine.id])
            self.assertEqual(machine.maker, MAKER[machine.id])
            self.assertEqual(machine.label, menu_label(profile))
            self.assertTrue(bios_tree.machine_folder(machine, self.bios).is_dir())
        order = [machine.id for machine in bios_tree.machines()]
        picker = [profile.id for profile in alphabetical([get_profile(i) for i in order])]
        self.assertEqual(order, picker)

    def test_a_machine_added_to_the_picker_gets_its_folder(self):
        from retrorecomp.systems import ALL_PROFILES
        every = {name for machine in bios_tree.machines() for name in machine.options}
        from retrorecomp.firmware_search import path_options
        self.assertEqual(every, {name for name, _, _ in path_options()})
        self.assertTrue(ALL_PROFILES)

    def test_a_file_dropped_in_the_tree_is_found_by_every_lookup(self):
        bios_tree.create_tree(self.bios)
        folder = bios_tree.machine_folder(bios_tree.home_of('msx_bios'), self.bios)
        (folder / 'whatever.dat').write_bytes(msx_main(0))
        self.assertEqual(bios_tree.lookup(['msx_bios', 'gba_bios'], self.bios), {'msx_bios': str(folder / 'whatever.dat')})
        with patch.object(bios_tree, 'store_directory', lambda root=None: self.bios):
            self.assertEqual(bios_tree.fill_options({'msx_bios': ''})['msx_bios'], str(folder / 'whatever.dat'))
            self.assertEqual(bios_tree.fill_options({'msx_bios': 'mine.rom'})['msx_bios'], 'mine.rom', 'a set field is kept')
            from retrorecomp.gui_common import run_options
            self.assertEqual(run_options({'msx_bios': ''})['msx_bios'], str(folder / 'whatever.dat'))


class CommandLineTests(Scratch):
    def test_the_command_line_looks_in_the_tree_like_the_window(self):
        import RetroRecomp
        from types import SimpleNamespace
        from retrorecomp.paths import console_options
        bios_tree.create_tree(self.bios)
        folder = bios_tree.machine_folder(bios_tree.home_of('msx_bios'), self.bios)
        (folder / 'x.rom').write_bytes(msx_main(0))
        args = SimpleNamespace(**{key.name: None for _, key in console_options('path', 'choice')}, backend=None)
        with patch.object(bios_tree, 'store_directory', lambda root=None: self.bios), \
                patch.object(RetroRecomp, 'load_preferences', return_value={}):
            self.assertEqual(RetroRecomp.machine_keywords(args)['msx_bios'], str(folder / 'x.rom'))
        with patch.object(bios_tree, 'store_directory', lambda root=None: self.bios), \
                patch.object(RetroRecomp, 'load_preferences', return_value={'msx_bios': 'saved.rom'}):
            self.assertEqual(RetroRecomp.machine_keywords(args)['msx_bios'], 'saved.rom')


class FreeChoiceTests(Scratch):
    """An empty field is a real choice for optional firmware (OpenBIOS, C-BIOS, EmuTOS): the tree must not override it."""

    def test_only_a_field_the_player_emptied_is_a_free_choice(self):
        self.assertEqual(bios_tree.free_choices({}, {'msx_bios': '', 'psx_bios': ''}), [], 'never set: no choice yet')
        self.assertEqual(bios_tree.free_choices({'msx_bios': 'old.rom'}, {'msx_bios': '', 'psx_bios': ''}), ['msx_bios'])
        saved = {'msx_bios': '', 'bios_free': ['msx_bios']}
        self.assertEqual(bios_tree.free_choices(saved, {'msx_bios': ''}), ['msx_bios'], 'stays free while empty')
        self.assertEqual(bios_tree.free_choices(saved, {'msx_bios': 'mine.rom'}), [], 'a path again: no longer free')

    def test_an_emptied_field_nothing_replaces_is_filled_from_the_tree(self):
        """F9 (1.15.7): a player moved a BIOS into the tree and emptied its field: the field stayed « free » and the BIOS missing."""
        for name in ('ng_bios', 'megacd_bios', 'amiga_kickstart', 'gba_bios', 'coleco_bios', 'msx2plus_diskrom'):
            self.assertEqual(bios_tree.free_choices({name: 'old'}, {name: ''}), [], name)
            self.assertEqual(bios_tree.free_choices({name: '', 'bios_free': [name]}, {name: ''}), [], name)
            with patch.object(bios_tree, 'lookup', side_effect=lambda wanted, root=None: {option: 'found' for option in wanted}):
                self.assertEqual(bios_tree.fill_options({name: ''}, free=[name])[name], 'found', 'as 1.15.6 saved it')
        for name in ('psx_bios', 'msx_bios', 'msx2_bios', 'msx2plus_bios', 'atarist_tos', 'zxs_rom48'):
            self.assertEqual(bios_tree.free_choices({name: 'old'}, {name: ''}), [name], 'a free replacement runs without it')

    def test_the_tree_does_not_fill_a_free_option_and_deleting_nothing_is_needed(self):
        bios_tree.create_tree(self.bios)
        folder = bios_tree.machine_folder(bios_tree.home_of('msx_bios'), self.bios)
        (folder / 'x.rom').write_bytes(msx_main(0))
        with patch.object(bios_tree, 'store_directory', lambda root=None: self.bios):
            self.assertIn('msx_bios', bios_tree.fill_options({'msx_bios': ''}))
            self.assertEqual(bios_tree.fill_options({'msx_bios': ''}, free=['msx_bios'])['msx_bios'], '')
            from retrorecomp.gui_common import run_options
            self.assertEqual(run_options({'msx_bios': '', 'bios_free': ['msx_bios']})['msx_bios'], '')
            self.assertNotIn('bios_free', run_options({'bios_free': ['msx_bios']}))
        self.assertTrue((folder / 'x.rom').is_file())


class CautionTests(Scratch):
    def test_an_ambiguous_or_weak_match_is_never_filled_automatically(self):
        bios_tree.create_tree(self.bios)
        folder = bios_tree.machine_folder(bios_tree.home_of('msx_bios'), self.bios)
        (folder / 'a.rom').write_bytes(msx_main(0))
        (folder / 'b.rom').write_bytes(msx_main(0, fill=5))
        self.assertNotIn('msx_bios', bios_tree.lookup(['msx_bios'], self.bios), 'two different files rank equally')
        (folder / 'b.rom').unlink()
        self.assertIn('msx_bios', bios_tree.lookup(['msx_bios'], self.bios))
        plus = bios_tree.machine_folder(bios_tree.home_of('msx2plus_bios'), self.bios)
        (plus / 'main.rom').write_bytes(msx_main(2))
        (plus / 'd1.rom').write_bytes(disk_rom(1))
        (plus / 'd2.rom').write_bytes(disk_rom(2))
        found = bios_tree.lookup(['msx2plus_bios', 'msx2plus_diskrom'], self.bios)
        self.assertIn('msx2plus_bios', found)
        self.assertNotIn('msx2plus_diskrom', found, 'a check that cannot tell it from other 16 KiB files, two of them')


class CompanionTests(Scratch):
    """A firmware whose check needs a second file is copied with it and checked as a set; a file already in the tree is never removed."""

    def fake(self, basic):
        real = fs.holds

        def holds(option, value):
            path = Path(value)
            if self.bios not in path.parents:
                return True                       # in the dump, beside its companion
            return any(item.read_bytes() == basic for item in path.parent.iterdir() if item.is_file() and item != path)
        return patch.object(fs, 'holds', holds), real

    def test_the_companion_is_copied_with_it_and_a_wrong_neighbour_is_left_behind(self):
        main, basic = b'M' * 0x4000, b'B' * 0x4000
        self.write('dump/a_junk.bin', b'J' * 0x4000)
        source = self.write('dump/os.rom', main)
        self.write('dump/basic.rom', basic)
        folder = self.bios / 'Computers' / 'Amstrad' / 'CPC'
        patcher, _ = self.fake(basic)
        done = bios_tree.Fetched({}, [], [], [])
        with patcher:
            made = bios_tree._copy_one(source, folder, 'cpc_system', done)
        self.assertEqual(made.read_bytes(), main)
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ['basic.rom', 'os.rom'])
        self.assertIn(('cpc_system', 'basic.rom'), done.copied)

    def test_a_failed_set_removes_what_was_made_now_and_nothing_that_was_there(self):
        source = self.write('dump/x.bin', b'M' * 0x4000)
        folder = self.bios / 'Computers' / 'Amstrad' / 'CPC'
        folder.mkdir(parents=True)
        (folder / 'x.bin').write_bytes(b'other')                   # the name is taken by another file
        from retrorecomp.firmware_store import copy_file
        existing = copy_file(source, folder)                      # an identical copy under the other name: `x (sha8).bin`
        self.assertNotEqual(existing.name, 'x.bin')
        patcher, _ = self.fake(b'never there')
        done = bios_tree.Fetched({}, [], [], [])
        with patcher, self.assertRaises(OSError):
            bios_tree._copy_one(source, folder, 'cpc_system', done)
        self.assertTrue(existing.is_file())
        self.assertEqual((folder / 'x.bin').read_bytes(), b'other')
        self.assertEqual(len(list(folder.iterdir())), 2)


class ChoiceTests(Scratch):
    def test_a_fetch_never_changes_which_firmware_the_player_picked(self):
        t102 = self.write('dump/tos-1.02.img', tos(0x0102, 1))
        bios_tree.create_tree(self.bios)
        folder = bios_tree.machine_folder(bios_tree.home_of('atarist_tos'), self.bios)
        (folder / 'tos-1.04.img').write_bytes(tos(0x0104, 3))     # the tree already holds another TOS
        empty = self.top / 'empty'
        empty.mkdir()
        lines, _ = fs.review(fs.search(empty), {'atarist_tos': str(t102)})
        done = bios_tree.fetch(lines, {'atarist_tos': str(t102)}, self.bios)
        self.assertEqual(done.failed, [])
        self.assertEqual(done.values['atarist_tos'], str(folder / 'tos-1.02.img'), 'the exact copied file, not the folder')

    def test_a_folder_the_player_picked_becomes_a_folder_holding_that_choice_only(self):
        self.write('mine/st/tos-1.02.img', tos(0x0102, 1))
        bios_tree.create_tree(self.bios)
        folder = bios_tree.machine_folder(bios_tree.home_of('atarist_tos'), self.bios)
        (folder / 'tos-1.04.img').write_bytes(tos(0x0104, 3))
        value = str(self.top / 'mine' / 'st')
        lines, _ = fs.review(fs.search(self.top / 'empty'), {'atarist_tos': value})
        done = bios_tree.fetch(lines, {'atarist_tos': value}, self.bios)
        chosen = Path(done.values['atarist_tos'])
        self.assertNotEqual(chosen, folder)
        self.assertEqual(sorted(path.name for path in chosen.iterdir()), ['tos-1.02.img'])
        self.assertTrue((folder / 'tos-1.04.img').is_file())


class NameTests(unittest.TestCase):
    def test_windows_reserved_names_and_bad_characters_are_avoided(self):
        self.assertEqual(bios_tree.safe_name('CON'), '_CON')
        self.assertEqual(bios_tree.safe_name('lpt1'), '_lpt1')
        self.assertEqual(bios_tree.safe_name('Nul.txt'), '_Nul.txt')
        self.assertEqual(bios_tree.safe_name('MSX2+'), 'MSX2+')
        self.assertEqual(bios_tree.safe_name('A:B/C. '), 'A-B-C')
        self.assertEqual(bios_tree.safe_name('Console'), 'Console')


class SiblingTests(Scratch):
    def test_a_batocera_share_looks_at_its_bios_folder_first(self):
        for number in range(30):
            self.write(f'share/roms/nes/game{number}.nes', b'x' * 16)
        self.write('share/bios/msx.rom', msx_main(0))
        roms = self.top / 'share' / 'roms'
        self.assertEqual(fs.sibling_bios_folders(roms), [self.top / 'share' / 'bios'])
        self.assertEqual(fs.sibling_bios_folders(roms / 'nes'), [self.top / 'share' / 'bios'], 'inside roms')
        with patch.object(fs, 'MAX_FILES', 5):
            result = fs.search(roms, first=fs.sibling_bios_folders(roms))
        self.assertTrue(result.limited)
        self.assertEqual(result.hits['msx_bios'][0].path, self.top / 'share' / 'bios' / 'msx.rom')
        self.assertEqual(result.priority, [self.top / 'share' / 'bios'])
        self.assertEqual(fs.hint_folders(roms, result.priority), [self.top / 'share' / 'bios'])

    def test_retroarch_system_and_a_plain_bios_beside_a_folder(self):
        (self.top / 'ra' / 'roms').mkdir(parents=True)
        (self.top / 'ra' / 'system').mkdir()
        (self.top / 'ra' / 'BIOS').mkdir()
        found = {place.name for place in fs.sibling_bios_folders(self.top / 'ra' / 'roms')}
        self.assertEqual(found, {'system', 'BIOS'})
        (self.top / 'other' / 'dumps').mkdir(parents=True)
        (self.top / 'other' / 'system').mkdir()
        (self.top / 'other' / 'bios').mkdir()
        self.assertEqual([p.name for p in fs.sibling_bios_folders(self.top / 'other' / 'dumps')], ['bios'],
                         'system only beside a roms folder')


class StateTests(Scratch):
    def test_firmware_already_set_is_not_missing(self):
        mine = self.write('mine/msx.rom', msx_main(0))
        empty = self.top / 'empty'
        empty.mkdir()
        result = fs.search(empty)
        lines, missing = fs.review(result, {'msx_bios': str(mine)})
        self.assertNotIn('msx_bios_label', [label for label, _ in missing])
        rows = bios_tree.rows(result, lines, {'msx_bios': str(mine)}, 'fr')
        by_option = {row['option']: row for row in rows if row['kind'] == 'item'}
        self.assertEqual(by_option['msx_bios']['state'], 'set')
        self.assertEqual(by_option['msx_bios']['name'], 'msx.rom')
        self.assertEqual(by_option['ng_bios']['state'], 'optional')         # NeoFree BIOS takes its place
        self.assertNotIn('ng_bios', bios_tree.REPLACED)                    # emptying the field is no choice: it has its own setting
        self.assertEqual(by_option['psx_bios']['state'], 'optional')
        self.assertEqual([row['kind'] for row in rows[:3]], ['family', 'maker', 'item'])
        self.assertEqual(rows[0]['text'], 'Consoles de salon')

    def test_found_firmware_is_a_row_with_its_file_and_a_tick(self):
        self.write('dump/a/kick.dat', kickstart())
        result = fs.search(self.top / 'dump')
        lines, _ = fs.review(result, {})
        rows = bios_tree.rows(result, lines, {}, 'en')
        item = next(row for row in rows if row.get('option') == 'amiga_kickstart')
        self.assertEqual((item['state'], item['ticked']), ('found', True))
        self.assertEqual(item['name'], 'a')          # a machine that reads a folder: the folder


class FetchTests(Scratch):
    def setup_dump(self):
        self.msx = self.write('dump/x/anything.bin', msx_main(0))
        self.kick = self.write('dump/amiga/k1.rom', kickstart())
        self.tos = self.write('dump/st/t.img', tos())
        self.result = fs.search(self.top / 'dump')
        self.lines, _ = fs.review(self.result, {})
        self.before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (self.msx, self.kick, self.tos)}

    def test_the_copy_lands_in_each_machines_folder_and_originals_stay(self):
        self.setup_dump()
        done = bios_tree.fetch(self.lines, {}, self.bios)
        self.assertEqual(done.failed, [])
        folder = bios_tree.machine_folder(bios_tree.home_of('msx_bios'), self.bios)
        self.assertEqual(done.values['msx_bios'], str(folder / 'anything.bin'))
        self.assertEqual((folder / 'anything.bin').read_bytes(), self.before[self.msx][0])
        kfolder = bios_tree.machine_folder(bios_tree.home_of('amiga_kickstart'), self.bios)
        copies = Path(done.values['amiga_kickstart'])
        self.assertEqual(copies.parent, kfolder)       # a folder of its own: it holds this choice only
        self.assertEqual((copies / 'k1.rom').read_bytes(), kickstart())
        self.assertTrue((Path(done.values['atarist_tos']) / 't.img').is_file())
        for path, (data, mtime) in self.before.items():
            self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (data, mtime), 'originals untouched')

    def test_a_file_already_there_with_the_same_content_is_skipped(self):
        self.setup_dump()
        first = bios_tree.fetch(self.lines, {}, self.bios)
        again = bios_tree.fetch(self.lines, {}, self.bios)
        self.assertTrue(first.copied)
        self.assertEqual(again.copied, [])
        self.assertEqual(len(again.same), len(first.copied))
        self.assertEqual(again.values, first.values)

    def test_only_the_ticked_firmware_is_copied_with_what_is_already_set(self):
        self.setup_dump()
        mine = self.write('mine/own.rom', msx_main(0, fill=7))
        lines, _ = fs.review(self.result, {'msx_bios': str(mine)})
        done = bios_tree.fetch(lines, {'msx_bios': str(mine)}, self.bios, ticked={'amiga_kickstart': True, 'atarist_tos': False})
        self.assertEqual(set(done.values), {'amiga_kickstart', 'msx_bios'})
        self.assertTrue(done.values['msx_bios'].endswith('own.rom'))
        self.assertFalse(any((bios_tree.machine_folder(bios_tree.home_of('atarist_tos'), self.bios)).glob('*')))

    def test_a_firmware_already_set_is_copied_and_its_field_points_at_the_copy(self):
        mine = self.write('mine/own.rom', msx_main(0, fill=7))
        empty = self.top / 'empty'
        empty.mkdir()
        lines, _ = fs.review(fs.search(empty), {'msx_bios': str(mine)})
        done = bios_tree.fetch(lines, {'msx_bios': str(mine)}, self.bios)
        folder = bios_tree.machine_folder(bios_tree.home_of('msx_bios'), self.bios)
        self.assertEqual(done.values, {'msx_bios': str(folder / 'own.rom')})
        self.assertEqual(mine.read_bytes(), msx_main(0, fill=7))

    def test_a_copy_that_does_not_match_is_refused_and_left_out(self):
        self.setup_dump()
        import shutil
        real = shutil.copyfile

        def broken(source, target, *args, **kw):
            real(source, target, *args, **kw)
            with open(target, 'ab') as stream:
                stream.write(b'!')
        with patch('retrorecomp.firmware_store.shutil.copyfile', broken):
            done = bios_tree.fetch(self.lines, {}, self.bios)
        self.assertEqual(done.copied, [])
        self.assertTrue(done.failed)
        self.assertFalse(any(path.suffix == '.tmp' for path in self.bios.rglob('*')))
        for path, (data, _) in self.before.items():
            self.assertEqual(path.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
