"""Custom settings per game, the converter's half (retrorecomp/game_profiles.py, docs/HOST_KIT.md decision D36): the profile's
name against the native test, the copy of the machine's settings without the base-only keys, the tick kept with the library,
the launch variable on every path of the window and never in a multiplayer session, and the entries of the two right-click
menus. No ROM, no game: fake exports in a scratch folder, `subprocess.Popen` replaced, no window shown."""
import os
from pathlib import Path
import re
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import game_profiles
from retrorecomp.compiled_games import Game, Inventory
from retrorecomp.platforms import target_id
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC

ROOT = Path(__file__).resolve().parents[1]
BASE = ('[Interface]\nlanguage=fr\nstart_help=0\n\n'
        '[MasterSystem.Gamepad.Player1]\ndevice=030000005e040000\nname=Pad of the PC\ndeadzone=10\n\n'
        '[MasterSystem.Keyboard.Player1]\nup=82\n\n'
        '[MasterSystem.Options]\naudio_device=Speakers\naudio_volume=80\n\n'
        '[NeoGeo.Runtime]\naes=1\nenhanced=1\n\n'
        '[FallbackRecording]\nabc=1\n\n'
        '[Manettes]\npad_light=off\nrumble=0\n\n'
        '[MasterSystem.Video]\nfilter=2\n')


def unescape(text):
    """A C wide-string literal's body, as the compiler reads it (the escapes checks.c uses)."""
    table = {'\\': '\\', '"': '"', 't': '\t', 'n': '\n'}
    return re.sub(r'\\(u[0-9a-fA-F]{4}|.)',
                  lambda found: chr(int(found.group(1)[1:], 16)) if found.group(1)[0] == 'u' and len(found.group(1)) == 5
                  else table[found.group(1)], text)


def native_vectors():
    """The refused and accepted names of tools/hostkit_profiles/checks.c: the native check's own test vectors."""
    source = (ROOT / 'tools/hostkit_profiles/checks.c').read_text(encoding='utf-8')
    found = {}
    for kind in ('refused', 'accepted'):
        body = re.search(r'static const wchar_t \*const ' + kind + r'\[\] = \{(.*?)\};', source, re.S).group(1)
        found[kind] = [unescape(item) for item in re.findall(r'L"((?:[^"\\]|\\.)*)"', body)]
    return found


class Names(unittest.TestCase):
    def test_the_native_vectors_give_the_same_answers(self):
        vectors = native_vectors()
        self.assertGreater(len(vectors['refused']), 25)
        self.assertGreater(len(vectors['accepted']), 8)
        for name in vectors['refused']:
            self.assertFalse(game_profiles.profile_name_ok(name), repr(name))
        for name in vectors['accepted']:
            self.assertTrue(game_profiles.profile_name_ok(name), repr(name))
        self.assertFalse(game_profiles.profile_name_ok(None))

    def test_more_cases_of_the_same_rule(self):
        ok = game_profiles.profile_name_ok
        self.assertTrue(ok('a' * 200) and not ok('a' * 201))
        self.assertFalse(ok('x\x7f.ini'))
        for device in ('CONOUT$', 'conin$.x', 'COM0', 'com9.ini', 'LPT1', 'Lpt5 .ini', 'AUX .txt', 'NUL'):
            self.assertFalse(ok(device), device)
        for fine in ('COM', 'COM10', 'LPT.ini', 'CONSOLE', 'NULL.ini', 'AUXILIARY.ini', 'Résumé 日本語.ini', 'Игра.ini'):
            self.assertTrue(ok(fine), fine)

    def test_the_name_of_a_profile_comes_from_the_executables_name(self):
        name = game_profiles.profile_file_name
        self.assertEqual(name(Path('C:/g/Sonic.exe')), 'Sonic.ini')
        self.assertEqual(name(Path('C:/g/SONIC.EXE')), 'SONIC.ini')
        self.assertEqual(name('/g/Super Mario Bros. 3'), 'Super Mario Bros. 3.ini')       # Path.stem would cut '. 3'
        self.assertEqual(name('/g/Pokémon Rouge.exe'), 'Pokémon Rouge.ini')
        self.assertEqual(name('/g/Game.exe.exe'), 'Game.exe.ini')

    def test_a_name_the_native_check_would_refuse_gets_a_safe_one_that_never_changes(self):
        for stem in ('CON', 'nul', 'COM1', 'What?', 'a:b', 'x' * 300, 'bad\x01name', 'Game ', 'AUX.'):
            first = game_profiles.profile_file_name('/games/' + stem.replace('/', '_'))
            self.assertTrue(game_profiles.profile_name_ok(first), (stem, first))
            self.assertLessEqual(len(first), 200)
            self.assertEqual(first, game_profiles.profile_file_name('/games/' + stem))      # the same every time
        # Two different unusable names of one folder never share a profile.
        self.assertNotEqual(game_profiles.profile_file_name('/g/CON'), game_profiles.profile_file_name('/g/con'))
        self.assertNotEqual(game_profiles.profile_file_name('/g/a?'), game_profiles.profile_file_name('/g/a*'))
        self.assertTrue(game_profiles.profile_file_name('/g/CON').startswith('CON-'))
        # Every profile of the 27 consoles' plausible titles passes: a proof for what the converter really names.
        for title in ('Sonic The Hedgehog 2', 'Street Fighter II\' - Champion Edition', 'Mr. Do!', '1942 (Japan)'):
            self.assertEqual(game_profiles.profile_file_name(f'/g/{title}.exe'), title + '.ini')

    def test_the_tables_that_copy_the_native_side_do_not_drift(self):
        adapters = ''.join(path.read_text(encoding='utf-8') for path in (ROOT / 'native/hostkit/adapters').iterdir()
                           if path.suffix in ('.c', '.inc', '.h'))
        legacy = set(re.findall(r'\.legacy_ini\s*=\s*L"([^"]+)"', adapters))
        self.assertEqual(legacy, set(game_profiles.LEGACY_INI.values()))
        shell = (ROOT / 'native/hostkit/shell/rrhk_input.c').read_text(encoding='utf-8')
        for text in ('L"language"', 'L"device"', 'L"name"', 'L"audio_device"', 'L"Gamepad"', '.Options', 'RETRO_RECOMP_SETTINGS'):
            self.assertIn(text, shell)
        self.assertEqual(game_profiles.ENV, 'RETRO_RECOMP_SETTINGS')
        self.assertIn('L"FallbackRecording"', (ROOT / 'native/runtime_feedback.c').read_text(encoding='utf-8'))
        self.assertIn('L"NeoGeo.Runtime", L"aes"', (ROOT / 'native/hostkit/adapters/rrhk_ng.c').read_text(encoding='utf-8'))


class Fixture(unittest.TestCase):
    """A fake console folder: an executable that is only a name, and the settings beside it."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name).resolve() / 'Games' / 'Master System'
        (self.folder / 'datas').mkdir(parents=True)
        self.exe = self.folder / 'Example.exe'
        self.exe.write_bytes(b'MZ')
        self.base = self.folder / 'datas' / 'Retro-Recomp.ini'
        self.base.write_text(BASE, encoding='utf-8', newline='')

    def game(self, version='1.10.1', system='sms', **fields):
        return Game(str(self.exe), system, 'a' * 64, 'Example', version=version, target=target_id(), **fields)


class Copy(Fixture):
    def test_the_copy_leaves_out_the_base_only_keys_and_nothing_else(self):
        text = game_profiles.strip_base_only(BASE)
        for gone in ('language', 'device=', 'name=', 'audio_device', 'aes', 'FallbackRecording', 'abc', 'pad_light'):
            self.assertNotIn(gone, text)
        for kept in ('start_help=0', 'deadzone=10', '[MasterSystem.Keyboard.Player1]\nup=82', 'audio_volume=80',
                     'enhanced=1', '[MasterSystem.Video]\nfilter=2', '[MasterSystem.Options]', '[MasterSystem.Gamepad.Player1]',
                     '[Manettes]\nrumble=0'):
            self.assertIn(kept, text)
        self.assertNotIn('[FallbackRecording]', text)
        self.assertEqual(game_profiles.strip_base_only('[Interface]\nlanguage=en\n'), '')     # a section left empty goes
        self.assertEqual(game_profiles.strip_base_only('; note\n[interface]\r\nLANGUAGE = de\r\nx=1\r\n'),
                         '; note\n[interface]\r\nx=1\r\n')                                    # no case, line ends kept

    def test_the_first_tick_copies_the_machines_settings_under_the_ignored_header(self):
        path = game_profiles.create_profile(self.game(), version='1.11.0')
        self.assertEqual(path, self.folder / 'datas' / 'profiles' / 'Example.ini')
        text = path.read_text(encoding='utf-8')
        self.assertTrue(text.startswith('[Retro-Recomp.Profile]\nschema=1\nenabled=1\nsystem=sms\nidentity=' + 'a' * 64
                                        + '\ncreated_with=1.11.0\n'))
        self.assertIn('audio_volume=80', text)
        self.assertNotIn('audio_device', text)
        self.assertEqual(self.base.read_text(encoding='utf-8'), BASE)             # the base file is never touched
        self.assertEqual([p.name for p in path.parent.iterdir()], ['Example.ini'])  # no temporary file left

    def test_an_existing_profile_is_used_as_it_was_unless_it_is_replaced(self):
        game = self.game()
        path = game_profiles.create_profile(game)
        path.write_text('[x]\nmine=1\n', encoding='utf-8')
        self.base.write_text(BASE + '[More]\nk=v\n', encoding='utf-8')
        self.assertEqual(game_profiles.create_profile(game).read_text(encoding='utf-8'), '[x]\nmine=1\n')
        game_profiles.create_profile(game, replace=True)
        self.assertIn('[More]\nk=v', path.read_text(encoding='utf-8'))
        self.assertNotIn('mine=1', path.read_text(encoding='utf-8'))

    def test_the_former_file_stands_in_only_for_the_master_system_and_game_gear_without_a_base_file(self):
        self.base.unlink()
        (self.folder / 'SMSRecomp.ini').write_text('[MasterSystem.Video]\nfilter=3\n[Interface]\nlanguage=de\n', encoding='utf-8')
        for system, expected in (('sms', True), ('gg', True), ('md', False)):
            game = self.game(system=system)
            path = game_profiles.create_profile(game, replace=True)
            text = path.read_text(encoding='utf-8')
            self.assertEqual('filter=3' in text, expected, system)
            self.assertNotIn('language', text)
        self.base.write_text(BASE, encoding='utf-8')                               # a base file hides the former one
        self.assertNotIn('filter=3', game_profiles.create_profile(self.game(), replace=True).read_text(encoding='utf-8'))

    def test_no_settings_yet_gives_a_profile_of_its_header_alone(self):
        self.base.unlink()
        text = game_profiles.create_profile(self.game()).read_text(encoding='utf-8')
        self.assertEqual([line.strip() for line in text.splitlines() if line.strip()][0], '[Retro-Recomp.Profile]')
        self.assertEqual(len([line for line in text.splitlines() if line.startswith('[')]), 1)

    def test_the_base_files_encoding_is_kept(self):
        self.base.write_bytes(('[Interface]\nlanguage=fr\n[MasterSystem.Video]\nlabel=Café\n').encode('utf-16'))
        data = game_profiles.create_profile(self.game()).read_bytes()
        self.assertEqual(data[:2], b'\xff\xfe')
        text = data.decode('utf-16')
        self.assertIn('label=Café', text)
        self.assertNotIn('language', text)
        self.base.write_bytes(b'\xef\xbb\xbf[MasterSystem.Video]\nlabel=Caf\xc3\xa9\n[Interface]\nlanguage=fr\n')
        data = game_profiles.create_profile(self.game(), replace=True).read_bytes()
        self.assertEqual(data[:3], b'\xef\xbb\xbf')
        self.assertIn('label=Café', data.decode('utf-8-sig'))
        self.base.write_bytes(b'[MasterSystem.Video]\nlabel=Caf\xe9\n')              # not UTF-8: carried through byte for byte
        self.assertIn(b'label=Caf\xe9\n', game_profiles.create_profile(self.game(), replace=True).read_bytes())


class Support(Fixture):
    def test_an_export_of_1_10_0_or_before_is_not_supported_a_later_one_is(self):
        for version, expected in (('1.10.0', False), ('1.9.1', False), ('', False), ('dev', False), ('1.10.1', True),
                                  ('1.11.0', True), ('v1.12.0', True), ('2.0.0', True)):
            self.assertEqual(game_profiles.supported(self.game(version)), expected, version)
        # The export of 1.10.0 that the running converter would leave as it is: its host is the new one.
        self.assertTrue(game_profiles.supported(self.game('1.10.0', compatible='1.11.0')))
        self.assertFalse(game_profiles.supported(self.game('1.10.0', compatible='1.10.0')))
        self.assertFalse(game_profiles.supported(self.game('1.10.0', system='scummvm')))      # its runtime of 1.10.0 ignores it
        self.assertTrue(game_profiles.supported(self.game('1.11.0', system='scummvm')))
        self.assertTrue(all(game_profiles.supported(self.game('1.11.0', system=p.id))
                            for p in __import__('retrorecomp.systems', fromlist=['ALL_PROFILES']).ALL_PROFILES
                            if p.id not in game_profiles.NOT_OFFERED))


class Environment(Fixture):
    def test_the_variable_is_set_only_for_a_ticked_game_with_its_profile(self):
        game = self.game(custom_settings=True)
        with patch.dict(os.environ, {'KEEP': '1'}):
            self.assertNotIn(game_profiles.ENV, game_profiles.launch_environment(game))            # no profile yet
            game_profiles.create_profile(game)
            environment = game_profiles.launch_environment(game)
            self.assertEqual(environment[game_profiles.ENV], 'Example.ini')
            self.assertEqual(environment['KEEP'], '1')
            self.assertNotIn(game_profiles.ENV, game_profiles.launch_environment(game, session=True))   # never in a match
            game_profiles.set_enabled(game.executable, False)
            self.assertNotIn(game_profiles.ENV, game_profiles.launch_environment(game))            # switched off: profile kept
            self.assertTrue(game.custom_settings)                       # the header decides, not the library's tick
            game_profiles.set_enabled(game.executable, True)
            self.assertTrue(game_profiles.has_profile(game.executable))
            game.custom_settings, game.version = True, '1.10.0'
            self.assertNotIn(game_profiles.ENV, game_profiles.launch_environment(game))            # an old export

    def test_a_value_inherited_from_the_converters_own_environment_never_passes(self):
        with patch.dict(os.environ, {game_profiles.ENV: 'Other.ini'}):
            self.assertNotIn(game_profiles.ENV, game_profiles.launch_environment(self.game()))

    def test_the_name_passed_is_one_the_native_check_accepts(self):
        game = self.game(custom_settings=True)
        game_profiles.create_profile(game)
        self.assertTrue(game_profiles.profile_name_ok(game_profiles.launch_environment(game)[game_profiles.ENV]))

    def test_a_multiplayer_session_never_passes_it_on(self):
        from retrorecomp.netplay import session_game
        self.assertIn(game_profiles.ENV, session_game.NEVER_IN_A_SESSION)
        seen = {}

        def start(command, **kwargs):
            seen.update(kwargs['env'])
            return Mock()
        with patch.dict(os.environ, {game_profiles.ENV: 'Inherited.ini'}), \
                patch.object(session_game.subprocess, 'Popen', side_effect=start):
            session = session_game.SessionGame(self.exe, env={game_profiles.ENV: 'Given.ini', 'OTHER': '1'})
            session.close_pipe()
            os.close(session._read)
        self.assertEqual(seen.get('OTHER'), '1')
        self.assertNotIn(game_profiles.ENV, seen)


class Library(Fixture):
    def test_the_tick_is_kept_per_executable_and_written_only_when_set(self):
        path = self.folder.parent / 'compiled-games.json'
        inventory = Inventory(path)
        game = self.game('1.10.1', status='no_hints')
        inventory.remember(game)
        inventory.save()
        self.assertNotIn('custom_settings', path.read_text(encoding='utf-8'))        # a library the release before reads
        inventory.set_custom_settings(game, True)
        self.assertTrue(Inventory(path).games[game.key].custom_settings)
        # A fresh row of the same file (a rescan, a reconversion) keeps the tick; another copy of the ROM does not get it.
        fresh = self.game('1.10.2')
        inventory.remember(fresh)
        self.assertTrue(inventory.games[game.key].custom_settings)
        other = Game(str(self.folder / 'Copy.exe'), 'sms', 'a' * 64, 'Copy', version='1.10.1', target=target_id())
        inventory.remember(other)
        self.assertFalse(inventory.games[other.key].custom_settings)
        inventory.set_custom_settings(game, False)
        self.assertFalse(Inventory(path).games[game.key].custom_settings)
        self.assertNotIn('custom_settings', path.read_text(encoding='utf-8'))


class Window(Fixture):
    """The real window (hidden): the right-click menu of Compiled Games, the shared launch, the queue's Play."""

    def setUp(self):
        super().setUp()
        from retrorecomp.gui import Application
        from tools.gui_patching import keep_window_data_in, patch_gui
        keep_window_data_in(self, self.folder.parent / 'window-datas')
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        quiet = patch.object(Application, 'quiet_refresh_collection')
        quiet.start()
        self.addCleanup(quiet.stop)
        with patch_gui('load_preferences', return_value={'language': 'fr'}), \
                patch_gui('preferred_games_root', return_value=(self.folder.parent / 'exports', False)):
            self.app = Application(self.root)
        self.app.compiled_inventory = Inventory(self.folder.parent / 'compiled-games.json')

    def open_view(self, game):
        self.app.compiled_inventory.remember(game)
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            self.app.toggle_compiled_games()
        view = self.app.compiled_view
        view.render()
        self.root.update()
        return view

    def right_click(self, view, game):
        row = next(row for row in view.rows if view.rows[row].executable == game.executable)
        view.table.selection_set(row)
        view.table.identify_row = lambda y: row
        shown = []
        with patch('retrorecomp.compiled_games_view.popup_menu', side_effect=lambda menu, x, y: shown.append(menu)):
            view.context_menu(SimpleNamespace(y=0, x_root=0, y_root=0))
        menu = shown[0]
        entries = {}
        for index in range(menu.index('end') + 1):
            if menu.type(index) in ('command', 'checkbutton'):
                entries[menu.entrycget(index, 'label')] = (index, menu.entrycget(index, 'state'))
        return menu, entries

    def launch(self, game, process=None):
        process = process or Mock(**{'poll.return_value': None})
        with patch('retrorecomp.compiled_games_view.subprocess.Popen', return_value=process) as popen, \
                patch('retrorecomp.game_logs.new_game_log', return_value=None):
            started = self.app.launch_compiled_game(game)
        return started, popen

    def test_the_menu_ticks_unticks_and_resets_and_a_launch_follows_the_tick(self):
        game = self.game()
        view = self.open_view(game)
        tr = view.tr
        menu, entries = self.right_click(view, game)
        self.assertEqual(entries[tr('custom_settings')][1], 'normal')
        self.assertNotIn(tr('custom_settings_reset'), entries)                    # no profile yet: no reset
        order = [menu.entrycget(i, 'label') for i in range(menu.index('end') + 1) if menu.type(i) != 'separator']
        self.assertEqual(order.index(tr('custom_settings')), order.index(tr('open_folder')) + 1)
        # Not ticked: a launch passes nothing.
        started, popen = self.launch(game)
        self.assertTrue(started)
        self.assertNotIn(game_profiles.ENV, popen.call_args.kwargs['env'])
        view.game_process = None
        # Tick: the profile is made, the library keeps it, the next launch passes it.
        menu.invoke(entries[tr('custom_settings')][0])
        self.assertTrue((self.folder / 'datas' / 'profiles' / 'Example.ini').is_file())
        self.assertTrue(self.app.compiled_inventory.games[game.key].custom_settings)
        started, popen = self.launch(game)
        self.assertEqual(popen.call_args.kwargs['env'][game_profiles.ENV], 'Example.ini')
        view.game_process = None
        # The menu now shows the tick and offers the reset; the played date was written once per launch.
        menu, entries = self.right_click(view, game)
        self.assertTrue(menu.getvar(menu.entrycget(entries[tr('custom_settings')][0], 'variable')))
        self.assertIn(tr('custom_settings_reset'), entries)
        # Untick: the profile stays, a launch passes nothing; tick again: used as it was.
        profile = self.folder / 'datas' / 'profiles' / 'Example.ini'
        profile.write_text(profile.read_text(encoding='utf-8') + '[Mine]\nx=1\n', encoding='utf-8')
        menu.invoke(entries[tr('custom_settings')][0])
        self.assertFalse(self.app.compiled_inventory.games[game.key].custom_settings)
        self.assertTrue(profile.is_file())
        started, popen = self.launch(game)
        self.assertNotIn(game_profiles.ENV, popen.call_args.kwargs['env'])
        view.game_process = None
        menu, entries = self.right_click(view, game)
        menu.invoke(entries[tr('custom_settings')][0])
        self.assertIn('[Mine]\nx=1', profile.read_text(encoding='utf-8'))
        # Reset: after the question; the profile is made again from the machine's settings.
        menu, entries = self.right_click(view, game)
        with patch('retrorecomp.compiled_games_view.messagebox.askyesno', return_value=False) as ask:
            menu.invoke(entries[tr('custom_settings_reset')][0])
        self.assertIn(game.title, ask.call_args.args[1])
        self.assertIn('[Mine]', profile.read_text(encoding='utf-8'))                # declined: untouched
        with patch('retrorecomp.compiled_games_view.messagebox.askyesno', return_value=True):
            menu.invoke(entries[tr('custom_settings_reset')][0])
        self.assertNotIn('[Mine]', profile.read_text(encoding='utf-8'))
        self.assertTrue(self.app.compiled_inventory.games[game.key].custom_settings)   # the tick is not changed

    def test_reset_waits_for_the_game_the_converter_started(self):
        game = self.game(custom_settings=True)
        view = self.open_view(game)
        profile = game_profiles.create_profile(game)
        profile.write_text('[Mine]\nx=1\n', encoding='utf-8')
        started, popen = self.launch(game)                                         # still running (poll() is None)
        self.assertTrue(started)
        self.assertTrue(self.app.game_running(game))
        menu, entries = self.right_click(view, game)
        with patch('retrorecomp.compiled_games_view.messagebox.askyesno', return_value=True) as ask, \
                patch('tkinter.messagebox.showinfo') as note:
            menu.invoke(entries[view.tr('custom_settings_reset')][0])
            self.assertFalse(self.app.reset_custom_settings(game))
        ask.assert_not_called()
        self.assertEqual(note.call_args.args[1], view.tr('custom_settings_running'))
        # the launch gave this profile of converter 1.12.1 its switch (its tick was on); the reset was refused
        self.assertEqual(profile.read_text(encoding='utf-8'), '[Retro-Recomp.Profile]\nenabled=1\n[Mine]\nx=1\n')
        view.game_process.poll.return_value = 0                                     # the game ended
        self.assertFalse(self.app.game_running(game))
        self.assertTrue(self.app.reset_custom_settings(game))
        self.assertNotIn('[Mine]', profile.read_text(encoding='utf-8'))

    def test_an_export_of_1_10_0_has_its_entries_greyed_with_the_reason(self):
        game = self.game('1.10.0')
        view = self.open_view(game)
        menu, entries = self.right_click(view, game)
        label = f"{view.tr('custom_settings')} ({view.tr('custom_settings_old_hint')})"
        self.assertEqual(entries[label][1], 'disabled')
        self.assertNotIn(view.tr('custom_settings_reset'), entries)
        self.assertEqual(self.app.custom_settings_hint(game), 'custom_settings_old_hint')
        self.assertFalse(self.app.toggle_custom_settings(game))
        self.assertFalse((self.folder / 'datas' / 'profiles').exists())
        self.assertIsNone(self.app.custom_settings_hint(self.game('1.11.0', system='scummvm')))
        with patch.object(game_profiles, 'NOT_OFFERED', frozenset(('scummvm',))):      # the line a machine without D36 gets
            self.assertEqual(self.app.custom_settings_hint(self.game('1.11.0', system='scummvm')), 'custom_settings_not_offered')
        self.assertIsNone(self.app.custom_settings_hint(self.game('1.11.0')))

    def test_a_compatible_export_of_1_10_0_is_not_greyed(self):
        game = self.game('1.10.0', compatible='1.11.0')
        self.assertIsNone(self.app.custom_settings_hint(game))

    def test_a_profile_that_cannot_be_written_ticks_nothing(self):
        game = self.game()
        self.app.compiled_inventory.remember(game)
        with patch('retrorecomp.game_profiles.create_profile', side_effect=PermissionError('read-only')), \
                patch('tkinter.messagebox.showerror') as error:
            self.assertFalse(self.app.toggle_custom_settings(game))
        error.assert_called_once()
        self.assertFalse(self.app.compiled_inventory.games[game.key].custom_settings)

    def test_the_queues_play_passes_the_profile_too(self):
        from retrorecomp.gui_conversion import ConversionMixin
        game = self.game(custom_settings=True)
        self.app.compiled_inventory.remember(game)
        game_profiles.create_profile(game)
        stub = SimpleNamespace(busy=False, table=SimpleNamespace(selection=lambda: ('row',)),
                               results={'row': {'executable': str(self.exe)}}, queue_game=None,
                               game_environment_for=self.app.game_environment_for)
        with patch('retrorecomp.gui_conversion.subprocess.Popen', return_value=Mock()) as popen:
            ConversionMixin.play(stub)
        self.assertEqual(popen.call_args.kwargs['env'][game_profiles.ENV], 'Example.ini')
        self.assertEqual(popen.call_args.kwargs['cwd'], self.exe.parent)
        # A game that is not in the library, or not ticked, passes nothing.
        stub.results = {'row': {'executable': str(self.folder / 'Unknown.exe')}}
        with patch('retrorecomp.gui_conversion.subprocess.Popen', return_value=Mock()) as popen, \
                patch.dict(os.environ, {game_profiles.ENV: 'Inherited.ini'}):
            ConversionMixin.play(stub)
        self.assertNotIn(game_profiles.ENV, popen.call_args.kwargs['env'])
        game_profiles.untick(game, self.app.compiled_inventory)
        stub.results = {'row': {'executable': str(self.exe)}}
        with patch('retrorecomp.gui_conversion.subprocess.Popen', return_value=Mock()) as popen:
            ConversionMixin.play(stub)
        self.assertNotIn(game_profiles.ENV, popen.call_args.kwargs['env'])

    def test_every_launch_of_a_game_in_the_window_goes_through_the_environment(self):
        # The window starts a converted game in these two places only (a session has its own: SessionGame).
        from retrorecomp import compiled_games_view, gui_conversion
        for module in (compiled_games_view, gui_conversion):
            source = Path(module.__file__).read_text(encoding='utf-8')
            self.assertEqual(len(re.findall(r'Popen\(\[str\(path\)\]', source)), 1, module.__name__)
            self.assertRegex(source, r'Popen\(\[str\(path\)\][^\n]*\n?[^\n]*env=self\.')


class Switch(Fixture):
    """The header's `enabled` is the one state the game's F2 row and both windows share (D36, 3 December 2026)."""

    def inventory(self):
        return Inventory(Path(self.temp.name) / 'compiled-games.json')

    def test_tick_and_untick_write_the_header(self):
        game, inventory = self.game(), self.inventory()
        self.assertIsNone(game_profiles.header_enabled(game.executable))           # no profile yet
        self.assertTrue(game_profiles.tick(game, inventory))
        self.assertIs(game_profiles.header_enabled(game.executable), True)
        self.assertTrue(game_profiles.active(game))
        game_profiles.untick(game, inventory)
        self.assertIs(game_profiles.header_enabled(game.executable), False)
        self.assertFalse(game_profiles.active(game))
        self.assertTrue(game_profiles.has_profile(game.executable))                # kept for the way back

    def test_the_games_own_switch_is_what_the_windows_show(self):
        game = self.game()                                       # never ticked in the library
        path = game_profiles.profile_path(game.executable)
        path.parent.mkdir(parents=True)
        # a profile the game made from its F2 row: its own header, no system nor identity
        path.write_bytes(b'[Retro-Recomp.Profile]\r\nschema=1\r\nenabled=1\r\ncreated_by=game\r\n\r\n[X]\r\ny=2\r\n')
        self.assertTrue(game_profiles.active(game))
        self.assertEqual(game_profiles.launch_environment(game)[game_profiles.ENV], 'Example.ini')
        game_profiles.set_enabled(game.executable, False)                        # the game switched it off
        self.assertFalse(game_profiles.active(game))
        self.assertEqual(path.read_bytes(),
                         b'[Retro-Recomp.Profile]\r\nschema=1\r\nenabled=0\r\ncreated_by=game\r\n\r\n[X]\r\ny=2\r\n')

    def test_a_profile_of_1_12_1_follows_its_tick_until_a_launch_gives_it_the_key(self):
        game = self.game(custom_settings=True)
        path = game_profiles.profile_path(game.executable)
        path.parent.mkdir(parents=True)
        path.write_text('[Retro-Recomp.Profile]\nschema=1\nsystem=sms\n\n[X]\ny=2\n', encoding='utf-8', newline='')
        self.assertIsNone(game_profiles.header_enabled(game.executable))
        self.assertTrue(game_profiles.active(game))
        game_profiles.launch_environment(game)
        self.assertEqual(path.read_text(encoding='utf-8'), '[Retro-Recomp.Profile]\nenabled=1\nschema=1\nsystem=sms\n\n[X]\ny=2\n')
        game.custom_settings = False                                              # the old tick no longer counts
        self.assertTrue(game_profiles.active(game))
        unticked = self.game(custom_settings=False)
        game_profiles.set_enabled(unticked.executable, False)
        self.assertFalse(game_profiles.active(unticked))

    def test_the_switch_keeps_the_files_encoding_and_every_other_byte(self):
        game = self.game()
        path = game_profiles.profile_path(game.executable)
        path.parent.mkdir(parents=True)
        text = '[Retro-Recomp.Profile]\r\nschema=1\r\nEnabled = 1\r\n[Options]\r\nname=Pokémon\r\n'
        path.write_bytes(text.encode('utf-16'))
        self.assertIs(game_profiles.header_enabled(game.executable), True)
        game_profiles.set_enabled(game.executable, False)
        self.assertEqual(path.read_bytes(), text.replace('Enabled = 1', 'enabled=0').encode('utf-16'))
        path.write_bytes('[Options]\nx=1\n'.encode('utf-8-sig'))                    # no header at all: one is put first
        game_profiles.set_enabled(game.executable, True)
        self.assertEqual(path.read_bytes(), '[Retro-Recomp.Profile]\nenabled=1\n[Options]\nx=1\n'.encode('utf-8-sig'))
        self.assertEqual([p.name for p in path.parent.iterdir()], ['Example.ini'])  # no temporary file left

    def test_a_reset_keeps_the_switch_as_it_was(self):
        game, inventory = self.game(), self.inventory()
        game_profiles.tick(game, inventory)
        game_profiles.untick(game, inventory)
        game_profiles.create_profile(game, replace=True)
        self.assertIs(game_profiles.header_enabled(game.executable), False)
        game_profiles.set_enabled(game.executable, True)
        game_profiles.create_profile(game, replace=True)
        self.assertIs(game_profiles.header_enabled(game.executable), True)


if __name__ == '__main__':
    unittest.main()
