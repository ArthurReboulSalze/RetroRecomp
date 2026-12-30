"""The first start's panels (first_start.py, ui_bridge_setup.py): when they show, what they keep, and that keeping a ROM folder reads no
game, then or later. Every folder and file is authored here; no BIOS and no ROM."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import base_sync, data_places, first_start, paths, rom_folder_map, rom_sources
from retrorecomp.compiled_games import Game, Inventory
from retrorecomp.systems import ALL_PROFILES, PROFILES
from retrorecomp.systems.registry import FIRMWARE_NEED, NOTHING, OWN, SOME, firmware_need
from tests.bridge_host import bridge

SHA = 'cd' * 32


class NeedTests(unittest.TestCase):
    def test_every_machine_with_a_firmware_field_says_what_it_asks(self):
        fields = {profile.id: {key.name for key in profile.option_keys if key.kind == 'path'} for profile in ALL_PROFILES}
        self.assertEqual(set(FIRMWARE_NEED), {system for system, options in fields.items() if options})
        for system, (need, *options) in FIRMWARE_NEED.items():
            self.assertIn(need, (OWN, SOME, NOTHING), system)
            self.assertTrue(options and set(options) <= fields[system], system)
        self.assertEqual(firmware_need('sms'), ('', ()))

    def test_the_words_of_the_options_say_the_same(self):
        """A field called optional is no machine's own, and one called required is."""
        from retrorecomp.i18n import STRINGS
        for profile in ALL_PROFILES:
            need, options = firmware_need(profile.id)
            for key in profile.option_keys:
                words = STRINGS[key.label][0] if key.label in STRINGS else key.label
                if key.name in options and 'optional' in words:
                    self.assertNotEqual(need, OWN, key.name)
                if key.kind == 'path' and 'required' in words:
                    self.assertEqual(need, OWN, key.name)

    def test_the_groups_of_the_panel(self):
        groups = first_start.bios_machines('en', {'gba_bios', 'c64_kernal'})
        names = {need: [name for name, _ in rows] for need, rows in groups.items()}
        self.assertEqual(sorted(names[OWN]), ['C64', 'CD-i', 'CPS-2', 'ColecoVision', 'Game Boy Advance', 'Mega-CD', 'PC Engine CD'])
        self.assertEqual(sorted(names[SOME]), ['Amiga 1200', 'Amiga 500', 'CPS-1', 'MSX', 'MSX2', 'MSX2+'])
        self.assertEqual(dict(groups[OWN])['Game Boy Advance'], True)
        self.assertEqual(dict(groups[OWN])['C64'], False, 'one ROM of four is not enough')
        # experimental, or not offered: not there; the CPC's are fetched
        shown = {name for rows in groups.values() for name, _ in rows}
        from retrorecomp.console_menu import menu_label
        for profile in ALL_PROFILES:
            if profile.status != 'supported' or profile not in PROFILES or profile.id == 'cpc':
                self.assertNotIn(menu_label(profile, 'en'), shown)

    def test_the_firmware_dialog_calls_the_fetched_ones_optional(self):
        from retrorecomp import bios_tree
        rows = {row['option']: row['state'] for row in bios_tree.rows(None, [], {}, 'en') if row['kind'] == 'item'}
        self.assertEqual((rows['cpc_system'], rows['cpc_amsdos'], rows['coleco_bios']), ('optional', 'optional', 'missing'))


class Scratch(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.data = self.root / 'datas'
        self.enter(patch.dict(os.environ, {paths.DATA_DIRECTORY_VARIABLE: str(self.data)}))
        self.enter(patch.object(first_start, 'installation_only', return_value=True))

    def enter(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def host(self, **values):
        """A bridge as a start finds the settings."""
        host = bridge(saved=paths.load_preferences(), language='en', setup_language='en', firmware_lines=[], preferences_pending={}, preferences_told=False,
                      preferences_refused=lambda error: self.fail(error), **values)
        del host.set_preferences                # the bridge's own: written to the file
        return host

    def ask(self, host, op, **fields):
        return getattr(host, 'op_' + op)(**fields)

    def opened_before(self):
        path = data_places.file('window-start.json')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"language": "en"}', encoding='utf-8')

    def roms(self, *names, place='Library/roms'):
        folder = self.root / place
        for name in names:
            (folder / name).mkdir(parents=True)
            (folder / name / 'a game.zip').write_bytes(b'authored')
        return folder


class DueTests(Scratch):
    def test_a_new_player_sees_them_until_the_end_and_stays_new_when_closed_in_the_middle(self):
        self.assertEqual(self.host().setup_due(), {'updated': ''})
        self.opened_before()                    # this start's hello is kept; the player closes the window on the second panel
        self.assertEqual(self.host().setup_due(), {'updated': ''}, 'the next start shows them again, still as to a new player')
        self.ask(self.host(), 'setup_end')
        self.assertIsNone(self.host().setup_due())

    def test_a_player_who_updates_sees_them_once(self):
        self.opened_before()
        paths.save_preferences({'language': 'fr', 'theme': 'ocean'})
        with patch('retrorecomp.version_text', return_value='1.20.0'):
            self.assertEqual(self.host().setup_due(), {'updated': '1.20.0'})
        host = self.host()
        self.ask(host, 'setup')
        self.ask(host, 'setup_end')
        self.assertIsNone(self.host().setup_due())
        kept = paths.load_preferences()
        self.assertEqual((kept['language'], kept['theme'], kept['setup']['number']), ('fr', 'ocean', first_start.NUMBER))
        with patch.object(first_start, 'NUMBER', first_start.NUMBER + 1):
            self.assertIsNotNone(self.host().setup_due(), 'panels that changed are shown once more')

    def test_a_damaged_mark_shows_them_again(self):
        for mark in ('x', {'number': True}, {'number': '1'}, [], {'number': 0}):
            self.assertTrue(first_start.due({'setup': mark}), mark)
        self.assertFalse(first_start.due({'setup': {'number': first_start.NUMBER}}))

    def test_never_in_a_test_nor_beside_the_installation(self):
        patch.stopall()
        self.assertFalse(first_start.installation_only(), 'this is a test')
        with patch.object(paths, 'running_tests', return_value=False):
            with patch.dict(os.environ, {'RETRO_RECOMP_SINGLE_INSTANCE': '0'}):
                self.assertFalse(first_start.installation_only())
            with patch.dict(os.environ, {'RETRO_RECOMP_SINGLE_INSTANCE': '1'}):
                self.assertTrue(first_start.installation_only())

    def test_the_kept_hello_never_brings_them(self):
        from retrorecomp.ui_bridge import START_SKIPPED
        self.assertIn('setup', START_SKIPPED)


class LanguageTests(Scratch):
    def test_the_installers_language_comes_before_the_computers(self):
        with patch.object(first_start, 'computer_language', return_value='de'):
            with patch.object(first_start, 'installer_language', return_value='it'):
                self.assertEqual(first_start.first_language(), 'it')
            with patch.object(first_start, 'installer_language', return_value=None):
                self.assertEqual(first_start.first_language(), 'de')

    def test_the_names_a_system_gives_a_language(self):
        for value, code in (('fr_FR.UTF-8', 'fr'), ('ja-JP', 'ja'), ('zh_CN', 'zh'), ('C.UTF-8', None), ('', None), (None, None), ('pt_BR', None)):
            self.assertEqual(first_start.known_language(value), code, value)
        self.assertEqual(first_start.known_language('pt_BR', 'es_ES'), 'es')

    @unittest.skipIf(os.name == 'nt', 'the variables of POSIX')
    def test_linux_says_it_in_its_variables(self):
        with patch.dict(os.environ, {'LANGUAGE': 'pt:ru', 'LC_ALL': '', 'LANG': 'de_DE.UTF-8'}):
            self.assertEqual(first_start.computer_language(), 'ru')

    @unittest.skipUnless(os.name == 'nt', "Windows' list of programs")
    def test_the_installers_choice_is_read_for_this_folder_only(self):
        import winreg
        entries = {'{A}_is1': (r'C:\Elsewhere', 'german'), '{B}_is1': (str(self.root) + '\\', 'French'), 'Other': (str(self.root), 'spanish')}

        class Opened:
            def __init__(self, name): self.name = name
            def __enter__(self): return self
            def __exit__(self, *_): return False
        value = lambda key, name: (entries[key.name.rsplit('\\', 1)[-1]][name.endswith('Language')], 1)
        with patch.object(winreg, 'OpenKey', side_effect=lambda hive, name: Opened(name)), patch.object(winreg, 'QueryInfoKey', return_value=(len(entries), 0, 0)), \
                patch.object(winreg, 'EnumKey', side_effect=lambda key, at: list(entries)[at]), patch.object(winreg, 'QueryValueEx', side_effect=value), \
                patch.object(paths, 'program', return_value=self.root / 'Retro-Recomp.exe'):
            self.assertEqual(first_start.installer_language(), 'fr')


class RomFolderTests(Scratch):
    def test_it_is_only_kept_and_nothing_inside_is_looked_at(self):
        folder = self.roms('megadrive', 'snes', 'PSX', 'holiday pictures')
        (self.root / 'Library' / 'bios').mkdir()
        host, listed, scandir = self.host(), [], os.scandir

        def seen(place='.'):
            listed.append(Path(place))
            return scandir(place)
        with patch.object(os, 'scandir', side_effect=seen), patch.object(rom_sources, 'walk_files', side_effect=AssertionError('a search')):
            answer = self.ask(host, 'setup_roms', root=str(folder))
        inside = [place for place in listed if folder in place.parents]
        self.assertEqual(inside, [], 'the names of the direct subfolders are enough')
        self.assertIn(folder, listed)
        self.assertEqual((answer['root'], answer['answered'], answer['bios']), (str(folder), True, str(self.root / 'Library' / 'bios')))
        self.assertEqual(sorted(answer['machines']), [['Mega Drive', 'megadrive'], ['PlayStation', 'PSX'], ['Super Nintendo', 'snes']])
        kept = paths.load_preferences()
        self.assertEqual((kept['rom_root'], kept['rom_model']), (str(folder), 'batocera'))
        self.assertEqual(kept.get('rom_folder_names'), None)

    def test_a_folder_of_another_sort_is_kept_without_a_family(self):
        paths.save_preferences({'rom_model': 'batocera'})
        answer = self.ask(self.host(), 'setup_roms', root=str(self.roms('My games', 'Others', 'snes')))
        self.assertEqual((answer['machines'], answer['model'], answer['answered']), ([], '', True))
        self.assertEqual(paths.load_preferences()['rom_model'], '', 'the family of the folder before is not this one\'s')

    def test_each_family_is_recognised_by_its_own_names(self):
        for model in rom_folder_map.table()['models']:
            names = {names[model][0] for names in rom_folder_map.table()['machines'].values() if names.get(model)}
            found = first_start.recognise(names, 'D:/roms')
            self.assertEqual({name for _, name in first_start.folders_of(names, found)}, {name for _, name in first_start.folders_of(names, model)}, model)
            self.assertEqual(first_start.recognise(names, f'D:/{model}/roms'), model, 'two families that agree: the path says which')

    def test_a_share_that_does_not_answer_is_kept_as_given(self):
        silent = threading.Event()
        self.addCleanup(silent.set)
        host = self.host()
        with patch.object(first_start, 'subfolders', side_effect=lambda root: silent.wait(30) and []), patch.object(first_start, 'WAIT', 0.2):
            began = time.monotonic()
            answer = self.ask(host, 'setup_roms', root=r'\\nas\Games')
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual((answer['answered'], answer['machines']), (False, []))
        self.assertIn('nas', paths.load_preferences()['rom_root'])

    def test_a_slow_answer_about_an_earlier_folder_writes_nothing(self):
        first, second = self.roms('nes', 'snes', place='One/roms'), self.roms('My games', place='Two')
        host, slow, real = self.host(), threading.Event(), first_start.subfolders
        self.addCleanup(slow.set)
        with patch.object(first_start, 'subfolders', side_effect=lambda root: (Path(root) != first or slow.wait(20)) and real(root)):
            answers = []
            waiting = threading.Thread(target=lambda: answers.append(self.ask(host, 'setup_roms', root=str(first))))
            waiting.start()
            deadline = time.monotonic() + 10
            while host.setup_asked < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.ask(host, 'setup_roms', root=str(second))
            slow.set()
            waiting.join(20)
        self.assertEqual(answers, [{'late': True}])
        self.assertEqual((paths.load_preferences()['rom_root'], paths.load_preferences()['rom_model']), (str(second), ''))

    def test_the_installations_own_folder_says_what_its_option_does(self):
        with patch.object(paths, 'ROOT', self.root):
            own = self.roms('nes', 'snes', place='ROMS')
            self.assertTrue(self.ask(self.host(), 'setup_roms', root=str(own))['listed_at_start'])
            paths.update_preferences(paths.preferences_set({'load_roms_at_start': False}))
            self.assertFalse(self.ask(self.host(), 'setup_roms')['listed_at_start'])
        self.assertFalse(self.ask(self.host(), 'setup_roms', root=str(self.roms('gb', place='Mine')))['listed_at_start'])

    def test_the_next_start_reads_none_of_it(self):
        from retrorecomp import ui_bridge
        paths.save_preferences({'rom_root': str(self.roms('nes', 'snes')), 'rom_model': 'batocera'})
        host = self.host(queue_epoch=0, restore_choices={}, recovered_batch=None, folder_icons_started=True)
        with patch.object(ui_bridge, 'ROOT', self.root / 'installation'), patch.object(host, 'queue_to_restore', return_value=[]), patch.object(host, 'tell_waiting'):
            self.assertEqual(host.op_start_roms()['paths'], [])


class AutomaticSendTests(Scratch):
    """The one thing that runs by itself and knew the player's ROM folders: the send of discoveries."""

    def setUp(self):
        super().setUp()
        self.folder = self.roms('nes', 'snes')
        self.options = {'rom_root': str(self.folder), 'rom_model': 'batocera'}
        self.game = Game('/g/One.exe', 'nes', SHA, 'One', source=str(self.root / 'gone.nes'))

    def test_it_looks_in_no_folder(self):
        with patch.object(rom_sources, 'walk_files', side_effect=AssertionError('a folder is searched')):
            found = rom_sources.RomSources().resolve([self.game], self.options, search=False)
        self.assertEqual(found, [(self.game, None)])
        walked = []
        with patch.object(rom_sources, 'walk_files', side_effect=lambda folder, *_: walked.append(folder) or []):
            rom_sources.RomSources().resolve([self.game], self.options)
        self.assertEqual(walked, [self.folder / 'nes'], 'at the player\'s word it does')

    def test_the_bridge_asks_for_it_so(self):
        from retrorecomp import ui_bridge_online
        for progress, search in ((True, True), (False, False)):
            with patch('retrorecomp.base_sync.discoveries_collector') as asked, patch('retrorecomp.ui_bridge.conversion_preferences', return_value={}):
                host = bridge(items={}, compiled_inventory=None, saved={})
                ui_bridge_online.OnlineServices.collector(host, threading.Event(), progress=progress)
            self.assertEqual(asked.call_args.kwargs['search'], search)

    def test_a_rom_it_did_not_look_for_is_not_remembered_as_missing(self):
        from retrorecomp import knowledge_document
        inventory = Inventory(self.root / 'list' / 'compiled-games.json')
        inventory.games = {self.game.key: self.game}
        kept = []
        with patch.object(knowledge_document, '_save_cache', side_effect=lambda cache: kept.append(dict(cache))), patch.object(knowledge_document, '_signature', return_value='s'), \
                patch.object(knowledge_document, 'qualified_reports', return_value={('nes', SHA): {}}), patch.object(rom_sources, 'walk_files', return_value=[]), \
                patch('retrorecomp.compiled_games.refresh_changed'):
            for search, remembered in ((False, False), (True, True)):
                kept.clear()
                collected = base_sync.discoveries_collector(inventory, self.options, [], None, search=search)()
                self.assertEqual(collected['omitted']['missing_rom'], 1)
                self.assertEqual(f'nes:{SHA}' in kept[-1], remembered)


class ChoiceTests(Scratch):
    def test_keep_my_settings_puts_everything_back(self):
        folder = self.roms('nes', 'snes')
        before = {'language': 'fr', 'theme': 'custom', 'theme_custom': ['#101820', '#F2AA4C'], 'theme_random': False, 'jobs': 3}
        paths.save_preferences(before)
        host = self.host()
        host.language = 'fr'
        self.ask(host, 'setup')
        host.set_preferences({'theme': 'lava', 'theme_random': False, 'theme_custom': ['#000000', '#FFFFFF']})
        host.set_preferences({'language': 'de'})
        host.language = 'de'
        self.ask(host, 'setup_roms', root=str(folder))
        with patch('retrorecomp.batch.system_output', return_value=self.root / 'none'):
            answer = self.ask(host, 'setup_end', keep=True)
        kept = paths.load_preferences()
        self.assertEqual({name: value for name, value in kept.items() if name != 'setup'}, before)
        self.assertEqual(kept['setup']['number'], first_start.NUMBER)
        self.assertEqual((answer['language'], answer['theme'], answer['theme_custom']), ('fr', 'custom', ['#101820', '#F2AA4C']))
        self.assertEqual(answer['strings']['setup_next'], 'Suivant')

    def test_keep_my_settings_with_nothing_touched_says_nothing_to_show_again(self):
        paths.save_preferences({'theme': 'ocean', 'theme_random': True})
        host = self.host()
        self.ask(host, 'setup')
        self.assertEqual(self.ask(host, 'setup_end', keep=True), {'language': 'en'}, 'a random theme on the screen stays')

    def test_the_search_counts_what_it_is_sure_of_and_the_copy_sets_it(self):
        held = self.root / 'held.bin'
        held.write_bytes(b'authored')
        paths.save_preferences({'coleco_bios': str(held)})
        host = self.host()
        line = lambda option, ticked, same=False: SimpleNamespace(option=option, ticked=ticked, same=same)

        def searched(folder, current):
            self.assertEqual((folder, current['coleco_bios']), ('D:/bios', str(held)))
            host.firmware_lines = [line('gba_bios', True), line('megacd_bios', False), line('coleco_bios', False, same=True)]
            return {'lines': [], 'summary': ''}
        host.op_firmware_search = searched
        answer = self.ask(host, 'setup_search', folder='D:/bios')
        own = dict(answer['machines'][OWN])
        self.assertEqual((answer['found'], answer['already']), (1, 1))
        self.assertEqual((own['Game Boy Advance'], own['Mega-CD'], own['ColecoVision']), (True, False, True), 'two candidates: the player chooses later')
        self.assertNotIn('gba_bios', paths.load_preferences(), 'nothing is set before the copy')

        def fetched(ticked):
            self.assertEqual(ticked, {'gba_bios': True, 'megacd_bios': False, 'coleco_bios': False})
            return {'values': {'gba_bios': str(held)}, 'copied': 1, 'same': 0, 'failed': ['x']}
        host.op_firmware_fetch = fetched
        answer = self.ask(host, 'setup_copy')
        self.assertEqual((answer['copied'], answer['failed'], dict(answer['machines'][OWN])['Game Boy Advance']), (1, 1, True))
        self.assertEqual(paths.load_preferences()['gba_bios'], str(held))

    def test_a_search_stopped_says_so(self):
        host = self.host()
        host.op_firmware_search = lambda folder, current: {'cancelled': True}
        self.assertEqual(self.ask(host, 'setup_search', folder='x'), {'cancelled': True})


if __name__ == '__main__':
    unittest.main()
