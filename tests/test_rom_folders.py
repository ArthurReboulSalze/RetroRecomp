"""The ROM folder mapping (rom_folder_map), its search in rom_sources, its bridge requests and the firmware copies."""
import os
import tempfile
import unittest
from pathlib import Path

from retrorecomp import firmware_store, rom_folder_map as rfm, rom_sources
from retrorecomp.i18n import tr
from retrorecomp.paths import export_directory, load_preferences, save_preferences
from retrorecomp.systems import ALL_PROFILES
from retrorecomp.systems.registry import in_development
from retrorecomp.ui_bridge_roms import RomFolderServices

from tests.test_firmware_search import kickstart, tos


class Tree(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, relative, data=b'x'):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def prefs(self, **extra):
        return {'rom_root': str(self.root), 'rom_model': 'batocera', **extra}


class TableTests(unittest.TestCase):
    def test_every_family_answers_for_every_offered_machine(self):
        table = rfm.table()
        self.assertEqual(set(table['models']), {'batocera', 'retropie', 'retrobat'})
        offered = [p.id for p in ALL_PROFILES if not in_development(p)]
        missing = [system for system in offered if system not in table['machines']]
        self.assertEqual(missing, [], 'add each machine to assets/rom-folders.json')
        for system, families in table['machines'].items():
            for family, names in families.items():
                self.assertIn(family, table['models'], system)
                for name in names:
                    self.assertEqual(rfm.clean_name(name), name, (system, family))

    def test_the_sources_are_cited(self):
        self.assertTrue(all(url.startswith('https://') for urls in rfm.table()['sources'].values() for url in urls))

    def test_every_arcade_machine_has_its_set_names(self):
        arcade = {p.id for p in ALL_PROFILES if set(p.extensions) == {'.zip'}} | {'ng'}
        self.assertEqual(set(rfm.table()['catalogues']), arcade)
        for system in arcade:
            self.assertTrue(rfm.set_names(system), system)


class NameTests(unittest.TestCase):
    def test_names_stay_inside_the_root(self):
        for bad in ('', '  ', '..', '../x', 'a/../b', 'C:\\games', '/roms', '\\\\host\\share', 'a/b/c/d/e', 'a|b', 'x.',
                    'a/ b'):
            self.assertEqual(rfm.clean_name(bad), '', bad)
        self.assertEqual(rfm.clean_name(' megadrive '), 'megadrive')
        self.assertEqual(rfm.clean_name('amiga\\whdl'), 'amiga/whdl')


class MappingTests(Tree):
    def test_the_existing_folder_is_found_whatever_its_case(self):
        self.write('MegaDrive/a.md')
        state = rfm.state(self.prefs())
        md = next(m for m in state['machines'] if m['id'] == 'md')
        self.assertEqual((md['folder'], md['exists'], md['custom']), ('MegaDrive', True, False))
        self.assertTrue(state['root_ok'])

    def test_a_players_choice_wins_and_a_missing_one_is_said(self):
        self.write('genesis/a.md')
        prefs = self.prefs(rom_folder_names={'md': 'My MD'})
        md = next(m for m in rfm.state(prefs)['machines'] if m['id'] == 'md')
        self.assertEqual((md['folder'], md['exists'], md['custom']), ('My MD', False, True))
        self.assertEqual(rfm.mapped_folders(prefs, 'md'), [])

    def test_create_adds_only_the_missing_folders(self):
        kept = self.write('gb/game.gb')
        done, failed = rfm.create(self.prefs(), ['gb', 'md'])
        self.assertEqual((done, failed), (['gb', 'md'], []))
        self.assertEqual(kept.read_bytes(), b'x')
        self.assertTrue((self.root / 'megadrive').is_dir())

    def test_the_root_is_never_created(self):
        prefs = {'rom_root': str(self.root / 'absent')}
        self.assertEqual(rfm.create(prefs, ['gb']), ([], [('gb', 'root')]))
        self.assertFalse((self.root / 'absent').exists())

    def test_the_list_stays_under_the_root(self):
        self.write('b/x')
        self.write('a/sub/x')
        self.assertEqual(rfm.list_folders(self.prefs())['folders'], ['a', 'b'])
        self.assertEqual(rfm.list_folders(self.prefs(), 'a')['folders'], ['sub'])
        self.assertFalse(rfm.list_folders(self.prefs(), '..')['ok'])

    def test_the_saved_folder_comes_first_and_once(self):
        self.write('gb/a.gb')
        other = self.root / 'other'
        other.mkdir()
        prefs = self.prefs(rom_paths={'gb': str(other)})
        self.assertEqual(rom_sources.search_folders(prefs, 'gb'), [other, self.root / 'gb'])
        prefs = self.prefs(rom_paths={'gb': str(self.root / 'gb')})
        self.assertEqual(rom_sources.search_folders(prefs, 'gb'), [self.root / 'gb'])


def link(place: Path, target: Path, junction=False):
    """`place` made a link to the folder `target`: a symbolic link, or on Windows a junction, which needs no right."""
    if os.name == 'nt' and junction:
        import _winapi
        return _winapi.CreateJunction(str(target), str(place))
    try:
        place.symlink_to(target, target_is_directory=True)
    except OSError:
        raise unittest.SkipTest('this account cannot make a symbolic link')


class LinkTests(Tree):
    """A RetroBat root whose machine folders are links to a NAS (WhizKid87, 20 December 2026): every machine was « Missing »."""

    KINDS = (True, False) if os.name == 'nt' else (False,)

    def setUp(self):
        super().setUp()
        self.nas = self.root / 'nas'
        self.root = self.root / 'roms'
        self.root.mkdir()

    def names(self, folder, *extensions):
        return sorted(path.relative_to(folder).as_posix() for path in rom_sources.walk_files(folder, set(extensions)))

    def test_a_machine_folder_that_is_a_link_is_found_listed_and_read(self):
        from retrorecomp.queue_import import expand_paths
        for junction in self.KINDS:
            with self.subTest(junction=junction):
                self.setUp()
                game = self.nas / 'one/sub/a.gb'
                game.parent.mkdir(parents=True)
                game.write_bytes(b'x' * 0x8000)
                link(self.root / 'gb', self.nas / 'one', junction)
                prefs = self.prefs(rom_model='retrobat')
                machine = next(m for m in rfm.state(prefs)['machines'] if m['id'] == 'gb')
                self.assertEqual((machine['folder'], machine['exists']), ('gb', True))
                self.assertEqual(rfm.list_folders(prefs)['folders'], ['gb'])
                self.assertEqual(rom_sources.search_folders(prefs, 'gb'), [self.root / 'gb'])
                self.assertEqual(self.names(self.root / 'gb', '.gb'), ['sub/a.gb'])
                # « Add this machine's games » hands the folder to the queue, which enters it
                files, _ = expand_paths(rfm.add_paths(prefs, 'gb', rom_sources.walk_files), lambda key, **values: key)
                self.assertEqual([Path(file) for file in files], [self.root / 'gb/sub/a.gb'])

    def test_links_that_lead_back_are_not_entered_twice(self):
        for junction in self.KINDS:
            with self.subTest(junction=junction):
                self.setUp()
                games = self.nas / 'mame'
                (games / 'set').mkdir(parents=True)
                (self.nas / 'more').mkdir()
                for path in (games / 'a.zip', games / 'set/b.zip', self.nas / 'more/c.zip', self.nas / 'd.zip'):
                    path.write_bytes(b'x')
                link(self.root / 'mame', games, junction)
                link(games / 'set/self', games, junction)               # up to the folder that is read
                link(games / 'again', games / 'set', junction)          # one that is read already
                link(games / 'above', self.nas, junction)               # above it: d.zip is not this machine's
                link(games / 'more', self.nas / 'more', junction)       # another place: read
                found = self.names(self.root / 'mame', '.zip')
                self.assertEqual(sorted(name.rsplit('/', 1)[-1] for name in found), ['a.zip', 'b.zip', 'c.zip'])

    def test_a_second_name_that_is_a_link_to_the_first_is_one_folder(self):
        names = rfm.table()['machines']['md']['retropie']
        self.assertGreater(len(names), 1)
        (self.root / names[0]).mkdir()
        link(self.root / names[1], self.root / names[0], True)
        prefs = self.prefs(rom_model='retropie')
        self.assertEqual(rfm.mapped_folders(prefs, 'md'), [self.root / names[0]])
        machine = next(m for m in rfm.state(prefs)['machines'] if m['id'] == 'md')
        self.assertEqual((machine['folder'], machine['others']), (names[0], []))
        saved = {**prefs, 'rom_paths': {'md': str(self.root / names[1])}}
        self.assertEqual(rom_sources.search_folders(saved, 'md'), [self.root / names[1]])

    def test_nothing_is_created_through_a_link_nor_over_one_that_leads_nowhere(self):
        self.nas.mkdir()
        link(self.root / 'handheld', self.nas, True)
        prefs = self.prefs(rom_folder_names={'gb': 'handheld/gb', 'gg': 'gone'})
        gone = self.nas / 'gone'
        gone.mkdir()
        link(self.root / 'gone', gone, True)
        gone.rmdir()
        machine = next(m for m in rfm.state(prefs)['machines'] if m['id'] == 'gg')
        self.assertFalse(machine['exists'])
        done, failed = rfm.create(prefs, ['gb', 'gg'])
        self.assertEqual((done, [system for system, _ in failed]), ([], ['gb', 'gg']))
        self.assertEqual(list(self.nas.iterdir()), [])


class NoModelTests(Tree):
    def test_without_a_family_only_typed_names_are_used(self):
        self.write('gb/a.gb')
        self.write('mine/b.gb')
        prefs = self.prefs(rom_model='')
        self.assertEqual(rfm.state(prefs)['model'], '')
        self.assertEqual(rom_sources.search_folders(prefs, 'gb'), [])
        self.assertEqual(rfm.create(prefs, ['gb']), ([], [('gb', 'no_folder')]))
        prefs = self.prefs(rom_model='', rom_folder_names={'gb': 'mine'})
        self.assertEqual(rom_sources.search_folders(prefs, 'gb'), [self.root / 'mine'])

    def test_a_folder_typed_for_two_machines_is_shared(self):
        self.write('sega/a.sms')
        self.write('sega/b.gg')
        prefs = self.prefs(rom_model='', rom_folder_names={'sms': 'sega', 'gg': 'sega'})
        self.assertEqual(rfm.add_paths(prefs, 'sms', rom_sources.walk_files), [self.root / 'sega' / 'a.sms'])
        self.assertEqual(rfm.add_paths(prefs, 'gg', rom_sources.walk_files), [self.root / 'sega' / 'b.gg'])


class SharedFolderTests(Tree):
    def test_a_shared_folder_gives_a_board_its_sets_only(self):
        self.write('mame/sf2.zip')
        self.write('mame/pacman.zip')
        self.write('cps1/ffight.zip')
        prefs = self.prefs(rom_model='retrobat')       # Batocera itself has no cps1 folder
        paths = rfm.add_paths(prefs, 'cps1', rom_sources.walk_files)
        self.assertEqual(paths, [self.root / 'cps1', self.root / 'mame' / 'sf2.zip'])
        records = rom_sources.RomSources(self.root / 'index').candidates(prefs, 'cps1', __import__('threading').Event())
        self.assertEqual(sorted(p.name for p in records), ['ffight.zip', 'sf2.zip'])

    def test_a_folder_two_machines_share_gives_each_its_files(self):
        self.write('pcengine/card.pce')
        self.write('pcengine/disc.cue')
        prefs = self.prefs(rom_model='retropie')
        folder = self.root / 'pcengine'
        self.assertEqual(rfm.add_paths(prefs, 'pce', rom_sources.walk_files), [folder / 'card.pce'])
        self.assertEqual(rfm.add_paths(prefs, 'pcecd', rom_sources.walk_files), [folder / 'disc.cue'])
        # Under Batocera the PC Engine CD has its own folder: pcengine is the PC Engine's alone.
        self.assertEqual(rfm.add_paths(self.prefs(), 'pce', rom_sources.walk_files), [folder])


class Host(RomFolderServices):
    language = 'en'

    def __init__(self):
        self.saved = {}
        self.scans = []

    def tr(self, key, **values):
        return tr(key, 'fr', **values)

    def set_preferences(self, values):
        self.saved = {**load_preferences(), **values}
        save_preferences(self.saved)

    def op_scan(self, paths, mode='auto'):
        self.scans.append((list(paths), mode))


class BridgeTests(Tree):
    def test_the_requests_save_the_choices_and_scan_one_machine(self):
        host = Host()
        state = host.op_rom_library_set(root=str(self.root), model='retrobat')
        self.assertEqual((state['root'], state['model']), (str(self.root), 'retrobat'))
        host.op_rom_library_set(folders={'gb': 'handheld/gb'})
        self.assertEqual(load_preferences()['rom_folder_names'], {'gb': 'handheld/gb'})
        self.assertEqual(host.op_rom_library_create(['gb'])['created'], ['gb'])
        self.write('handheld/gb/a.gb')
        self.assertEqual(host.op_rom_library_add('gb'), {'count': 1})
        self.assertEqual(host.scans, [([self.root / 'handheld' / 'gb'], 'gb')])
        host.op_rom_library_set(folders={'gb': ''})
        self.assertEqual(load_preferences()['rom_folder_names'], {})
        with self.assertRaisesRegex(ValueError, '« ../out » n’est pas un nom de dossier'):
            host.op_rom_library_set(folders={'gb': '../out'})
        with self.assertRaises(ValueError):
            host.op_rom_library_set(model='launchbox')

    def test_a_root_inside_the_application_is_saved_relative(self):
        save_preferences({'rom_root': str(export_directory() / 'Roms')})
        self.assertEqual(load_preferences()['rom_root'], 'Roms')
        self.assertEqual(rfm.root_path(load_preferences()), export_directory() / 'Roms')


class FirmwareStoreTests(Tree):
    def test_copies_are_reused_never_overwritten_and_originals_untouched(self):
        source = self.write('nas/gba_bios.bin', b'one')
        store = self.root / 'store'
        first = firmware_store.copy_file(source, store)
        self.assertEqual(firmware_store.copy_file(source, store), first)
        other = self.write('nas2/gba_bios.bin', b'two')
        second = firmware_store.copy_file(other, store)
        self.assertNotEqual(second, first)
        self.assertEqual((first.read_bytes(), second.read_bytes(), source.read_bytes()), (b'one', b'two', b'one'))

    def test_a_folder_option_copies_the_recognised_files_and_their_key(self):
        self.write('bios/kick/kick13.rom', kickstart())
        self.write('bios/kick/rom.key', b'key')
        self.write('bios/kick/readme.txt', b'not firmware')
        self.write('bios/tos/tos.img', tos())
        store = self.root / 'store'
        values, failed = firmware_store.copy_into(
            {'amiga_kickstart': str(self.root / 'bios/kick'), 'atarist_tos': str(self.root / 'bios/tos')}, store)
        self.assertEqual(failed, [])
        self.assertEqual(sorted(os.listdir(store / 'amiga_kickstart')), ['kick13.rom', 'rom.key'])
        self.assertEqual(os.listdir(store / 'atarist_tos'), ['tos.img'])
        self.assertEqual(values['amiga_kickstart'], str(store / 'amiga_kickstart'))

    def test_a_failed_copy_keeps_the_original(self):
        missing = str(self.root / 'nowhere' / 'bios.bin')
        values, failed = firmware_store.copy_into({'gba_bios': missing}, self.root / 'store')
        self.assertEqual(values, {'gba_bios': missing})
        self.assertEqual([option for option, _ in failed], ['gba_bios'])
        self.assertFalse((self.root / 'store').exists())


if __name__ == '__main__':
    unittest.main()
