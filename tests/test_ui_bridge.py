"""The services of the Rust window (retrorecomp/ui_bridge.py): the protocol, the requests the window makes and the events it reads,
with no Tk anywhere. No ROM: the queue is fed small authored files, and the preferences land in the test run's scratch folder."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from retrorecomp import data_places, ui_bridge
from retrorecomp.i18n import STRINGS, tr

ROOT = Path(__file__).resolve().parents[1]


class Conversation:
    """The window's side of a bridge served in a thread: requests in, answers and events out, as JSON lines."""

    def __init__(self):
        self.requests = queue.Queue()
        self.lines = queue.Queue()
        self.number = 0
        outer = self

        class Writer:
            def write(self, data):
                for line in data.decode('utf-8').splitlines():
                    outer.lines.put(json.loads(line))

            def flush(self):
                pass

        def reader():
            while True:
                line = self.requests.get()
                if line is None:
                    return
                yield line

        self.thread = threading.Thread(target=ui_bridge.serve, args=(reader(), Writer()), daemon=True)
        self.thread.start()
        self.events = []

    def ask(self, op, **fields):
        self.number += 1
        self.requests.put(json.dumps({'id': self.number, 'op': op, **fields}).encode('utf-8'))
        while True:
            message = self.lines.get(timeout=60)
            if message.get('re') == self.number:
                return message
            self.events.append(message)

    def wait_for(self, name, timeout=60):
        for index, event in enumerate(self.events):
            if event.get('ev') == name:
                return self.events.pop(index)
        while True:
            message = self.lines.get(timeout=timeout)
            if message.get('ev') == name:
                return message
            self.events.append(message)

    def close(self):
        self.ask('quit')
        self.requests.put(None)
        self.thread.join(10)


class BridgeTest(unittest.TestCase):
    def setUp(self):
        # The games folder in a scratch folder too: a new language is written into each console's games there
        # (op_strings), never into the real Export/Games.
        self.games = tempfile.TemporaryDirectory()
        self.window = Conversation()
        self.window.ask('preferences', values={'output': self.games.name, 'custom_output': True, 'language': 'en'})
        self.assertEqual(Path(self.window.ask('hello')['output']), Path(self.games.name).resolve())

    def tearDown(self):
        self.window.close()
        self.games.cleanup()

    def test_no_request_takes_a_name_the_bridge_keeps(self):
        """`id` is the request's number and `op` its name (Bridge.handle takes both out): an operation that wants one never gets it, and its window waits."""
        import inspect
        for name in dir(ui_bridge.Bridge):
            if name.startswith('op_'):
                self.assertFalse({'id', 'op'} & set(inspect.signature(getattr(ui_bridge.Bridge, name)).parameters), name)

    def test_every_request_of_the_phones_page_is_answered(self):
        """.build/arm64/android/phone-window-contract.md, asked as the window asks."""
        from unittest.mock import patch
        from retrorecomp import phone_link
        phone_link.keep(phone_link.Phone('p1', 'Galaxy', 'c0de' * 8, '192.0.2.7'))
        self.addCleanup(phone_link.forget, 'p1')
        with patch.object(phone_link, 'search', return_value=[]):
            state = self.window.ask('phone')
            self.assertEqual((state['serving'], state['known'], state['games']), (False, [{'id': 'p1', 'name': 'Galaxy', 'connected': False}], []))
            self.assertEqual(self.window.ask('phone_pair', code='482915007', address=''), {'re': self.window.number, 'said': 'phone_not_found'})
            for op, fields, told in (('phone_serve', {'on': True}, 'serving'), ('phone_serve', {'on': False}, 'serving'), ('phone_convert', {'keys': []}, 'asked'), ('row_android', {'keys': [], 'on': True}, 're'),
                                     ('phone_drop', {'key': 'nes:none'}, 'games'), ('phone_copies', {}, 'copies'), ('phone_copies_remove', {'copies': ['nes:none']}, 'freed'), ('phone_copies_remove', {'alone': True}, 'freed')):
                with self.subTest(op, **fields):
                    answer = self.window.ask(op, **fields)
                    self.assertNotIn('error', answer)
                    self.assertIn(told, answer)
            self.assertEqual(self.window.ask('phone_forget', phone='p1')['known'], [])

    def test_the_look_is_reset_once_then_a_choice_stays(self):
        # Arthur, 16 December 2026: every player's look goes back to the defaults once (custom theme in Retro-Recomp's colours,
        # no random theme, square corners), then what they choose stays, start after start
        from retrorecomp.gui_common import LOOK_RESET, reset_look
        from retrorecomp.paths import load_preferences, save_preferences
        fresh = reset_look({})
        self.assertEqual((fresh['theme'], fresh['theme_custom'], fresh['theme_random'], fresh['rounded_corners'], fresh['look_reset']),
                         ('custom', ['#232323', '#D4A737'], False, False, LOOK_RESET))
        self.assertIsNone(reset_look(fresh), 'once')
        self.assertIsNotNone(reset_look({'look_reset': True}), 'a marker that is no revision')
        local_rs = (Path(__file__).resolve().parents[1] / 'gui' / 'src' / 'local.rs').read_text(encoding='utf-8')
        self.assertIn(f'const LOOK_RESET: f64 = {LOOK_RESET}.0;', local_rs, 'the window shows the reset before the bridge answers')
        # and its version: a first start after an update says the new one at once (local.rs start_answer), so the two are raised together
        from retrorecomp import __version__
        cargo = (Path(__file__).resolve().parents[1] / 'gui' / 'Cargo.toml').read_text(encoding='utf-8')
        self.assertIn(f'\nversion = "{__version__}"\n', cargo)
        # a player of 1.15.1: a preset, the random theme, rounded corners and a pair typed
        player = {key: value for key, value in load_preferences().items() if key != 'look_reset'}
        save_preferences({**player, 'theme': 'ocean', 'theme_random': True, 'rounded_corners': True, 'theme_custom': ['#101820', '#F2AA4C']})
        for _ in range(2):
            self.window.close()
            self.window = Conversation()
            hello = self.window.ask('hello')
            self.assertEqual((hello['theme'], hello['theme_custom'], hello['theme_random'], hello['rounded_corners']),
                             ('custom', ['#232323', '#D4A737'], False, False))
            values = self.window.ask('options')['values']
            values.update({'theme': 'ocean', 'theme_random': True, 'corner_strength': 25})     # the Corners slider (rounded_corners follows it)
            self.assertNotIn('error', self.window.ask('save_options', values=values))
            # the next start keeps the choice made after the reset
            self.window.close()
            self.window = Conversation()
            hello = self.window.ask('hello')
            self.assertEqual((hello['theme'], hello['theme_random'], hello['rounded_corners']), ('ocean', True, True))
            self.assertEqual(load_preferences()['look_reset'], LOOK_RESET)
            # a later revision would reset it again: the same path, once more
            save_preferences({**load_preferences(), 'look_reset': LOOK_RESET - 1})

    def test_saved_themes_survive_a_restart_and_bad_ones_are_left_out(self):
        # the floppy disk of Options › Appearance (Arthur, 16 December 2026): the window writes the list, the page reads it back
        from retrorecomp.gui_common import SAVED_THEME_NAME_MOST, SAVED_THEMES_MOST, saved_themes
        themes = {'version': 1, 'themes': [{'name': ' Deep   sea ', 'colours': ['#101820', 'f2aa4c']},
                                            {'name': 'deep sea', 'colours': ['#000000', '#FFFFFF']},
                                            {'name': 'x' * 40, 'colours': ['#abc', 'rgb(1, 2, 3)']},
                                            {'name': '', 'colours': ['#000000', '#FFFFFF']}, {'name': 'Bad', 'colours': ['#000000']}, 'junk']}
        self.assertNotIn('error', self.window.ask('preferences', values={'theme_saved': themes}))
        for _ in range(2):          # this start, then the next one
            listed = self.window.ask('options')['themes_saved']
            self.assertEqual(listed, [{'name': 'Deep sea', 'colours': ['#101820', '#F2AA4C']},
                                      {'name': 'x' * SAVED_THEME_NAME_MOST, 'colours': ['#AABBCC', '#010203']}])
            self.window.close()
            self.window = Conversation()
        # the saved theme shown, by its name (two of them may share their colours): kept by the Options save while the custom
        # theme shows its colours, dropped on a preset or other colours; the page opens on it again after a restart
        twins = {'version': 1, 'themes': [{'name': 'Night', 'colours': ['#101820', '#F2AA4C']},
                                          {'name': 'Twin', 'colours': ['#101820', '#F2AA4C']}]}
        self.window.ask('preferences', values={'theme_saved': twins})
        values = self.window.ask('options')['values']
        values.update({'theme': 'custom', 'theme_background': '#101820', 'theme_accent': '#F2AA4C', 'theme_saved_name': 'Twin'})
        self.assertNotIn('error', self.window.ask('save_options', values=values))
        self.window.close()
        self.window = Conversation()
        self.assertEqual(self.window.ask('options')['values']['theme_saved_name'], 'Twin')
        from retrorecomp.paths import load_preferences
        for change in ({'theme': 'ocean'}, {'theme_accent': '#F2AA4D'}, {'theme_saved_name': 'Gone'}):
            self.assertNotIn('error', self.window.ask('save_options', values={**values, **change}))
            self.assertNotIn('theme_saved_name', load_preferences(), change)
            self.assertEqual(self.window.ask('options')['values']['theme_saved_name'], '', change)
        # names compared as the window compares them (str.lower / to_lowercase): « Straße » and « STRASSE » are two themes
        pair = {'version': 1, 'themes': [{'name': name, 'colours': ['#000000', '#FFFFFF']} for name in ('Straße', 'STRASSE', 'NIGHT', 'night')]}
        self.assertEqual([theme['name'] for theme in saved_themes({'theme_saved': pair})], ['Straße', 'STRASSE', 'NIGHT'])
        for other in ({'version': 2, 'themes': themes['themes']}, [], None, {'version': 1, 'themes': {}}):
            self.assertEqual(saved_themes({'theme_saved': other}), [], other)
        many = {'version': 1, 'themes': [{'name': f'T{index}', 'colours': ['#000000', '#FFFFFF']} for index in range(60)]}
        self.assertEqual(len(saved_themes({'theme_saved': many})), SAVED_THEMES_MOST)
        rust = (Path(__file__).resolve().parents[1] / 'gui' / 'src' / 'options.rs').read_text(encoding='utf-8')
        self.assertIn(f'SAVED_THEME_NAME_MOST: usize = {SAVED_THEME_NAME_MOST};', rust)
        self.assertIn(f'SAVED_THEMES_MOST: usize = {SAVED_THEMES_MOST};', rust)

    def test_the_look_reset_never_wipes_the_preferences_nor_stops_the_start(self):
        # review of 16 December 2026: load_preferences gives {} on any read error, and the look reset wrote over it
        from unittest import mock
        from retrorecomp.paths import load_preferences
        file = data_places.file('Retro-Recomp.json')
        self.window.close()
        kept = {'language': 'en', 'theme': 'ocean', 'theme_saved': {'version': 1, 'themes': []}, 'passes': 4}
        # a file that is there but not JSON (half written): left as it is
        file.write_text('{"theme": "ocean", ', encoding='utf-8')
        self.window = Conversation()
        self.assertNotIn('error', self.window.ask('hello'))
        self.assertEqual(file.read_text(encoding='utf-8'), '{"theme": "ocean", ')
        self.window.close()
        # a file locked at that start (an antivirus): nothing written, every preference still there
        file.write_text(json.dumps(kept), encoding='utf-8')
        read = Path.read_text
        def locked(path, *args, **kwargs):
            if path.name == 'Retro-Recomp.json':
                raise PermissionError('locked')
            return read(path, *args, **kwargs)
        with mock.patch.object(Path, 'read_text', locked):
            self.window = Conversation()
            self.assertNotIn('error', self.window.ask('hello'))
            self.window.close()
        self.assertEqual(json.loads(file.read_text(encoding='utf-8')), kept)
        # a data folder that cannot be written: the window starts all the same, the reset waits for the next start
        with mock.patch('retrorecomp.paths._write_preferences', side_effect=PermissionError('read-only')):
            self.window = Conversation()
            hello = self.window.ask('hello')
            self.assertEqual((hello.get('error'), hello['theme']), (None, 'ocean'))
            self.window.close()
        self.assertNotIn('look_reset', load_preferences())
        # then a start that can: reset once, the rest kept
        self.window = Conversation()
        self.assertEqual(self.window.ask('hello')['theme'], 'custom')
        after = load_preferences()
        self.assertEqual((after['passes'], after['theme_saved'], after['look_reset']), (4, kept['theme_saved'], 1))

    def test_the_lists_columns_are_kept_by_name(self):
        columns = {'widths': {'title': 300.0, 'file': 180.5}, 'hidden': ['size']}
        self.window.ask('preferences', values={'queue_columns': columns})
        answer = self.window.ask('hello')
        self.assertEqual(answer['queue_columns'], columns)
        self.assertEqual(answer['games_columns'], [], 'nothing set: as designed')
        former = [212, 104.0, 108, 70, 66, 28, 154]
        self.assertEqual(ui_bridge.columns(former), former, 'the widths of 1.15.6, for the window to carry over')
        self.assertEqual(ui_bridge.columns({'widths': {'title': 'wide', 'file': -3, 'size': 70}, 'hidden': [3, 'cover']}),
                         {'widths': {'size': 70.0}, 'hidden': ['cover']})
        self.assertEqual(ui_bridge.columns({'widths': 3}), {'widths': {}, 'hidden': []})
        self.assertEqual(ui_bridge.columns('all'), [])

    def test_no_writer_overwrites_an_unreadable_preferences_file(self):
        # Arthur, 16 December 2026: a settings file that is there but cannot be read is never written over: every writer is
        # refused (paths.save_preferences), the file is kept byte for byte, and the player is told
        from unittest import mock
        from retrorecomp.paths import PreferencesUnreadable, load_preferences, save_preferences
        file = data_places.file('Retro-Recomp.json')
        self.window.close()
        good = {**load_preferences(), 'theme_last': 'ocean'}
        for broken in (b'{"theme": "ocean", ', b'[1, 2]', b'\xff\xfe not text'):
            file.write_bytes(broken)
            with self.assertRaises(PreferencesUnreadable, msg=broken):
                save_preferences({'theme': 'ocean'})
            self.assertEqual(load_preferences(), {}, 'a reader gets the defaults')
            # the start (the look reset) writes nothing, and the hello tells the player once
            self.window = Conversation()
            self.assertNotIn('error', self.window.ask('hello'))
            self.assertIn(str(file), self.window.wait_for('notice', timeout=10)['text'])
            # the window's own preferences (theme_last, columns, saved themes): kept for this run only, nothing written
            self.assertNotIn('error', self.window.ask('preferences', values={'theme_last': 'lava'}))
            # the Options save: refused with the same words, so the page stays open
            values = self.window.ask('options')['values']
            self.assertIn(str(file), self.window.ask('save_options', values=values)['error'])
            self.assertFalse([event for event in self.window.events if event.get('ev') == 'notice'], 'told once a run')
            self.window.close()
            self.assertEqual(file.read_bytes(), broken, broken)
        # a file locked at the moment of a write: refused too, every setting kept
        file.write_text(json.dumps(good), encoding='utf-8')
        before = file.read_bytes()
        read = Path.read_text
        def locked(path, *args, **kwargs):
            if path.name == 'Retro-Recomp.json':
                raise PermissionError('locked')
            return read(path, *args, **kwargs)
        with mock.patch.object(Path, 'read_text', locked):
            with self.assertRaises(PreferencesUnreadable):
                save_preferences({'theme': 'ocean'})
        self.assertEqual(file.read_bytes(), before)
        # readable again: the writes go through, merged into what is there
        self.window = Conversation()
        self.window.ask('preferences', values={'theme_last': 'lava'})
        self.assertEqual({key: load_preferences().get(key) for key in good}, {**good, 'theme_last': 'lava'})

    def test_refused_preferences_wait_for_the_next_save_and_are_told_in_the_window_language(self):
        # review of 16 December 2026: what a refused write kept in memory reached the file at the next save that worked; the
        # notice in the window's language; a write that fails (read-only folder, lock) told the same way, not raised
        from unittest import mock
        from retrorecomp.i18n import tr
        from retrorecomp.paths import load_preferences
        file = data_places.file('Retro-Recomp.json')
        self.window.close()
        good = load_preferences()
        # an unreadable file, the window last shown in French: the notice is French
        data_places.file('window-start.json').write_text(json.dumps({'language': 'fr'}), encoding='utf-8')
        file.write_bytes(b'{"half": ')
        self.window = Conversation()
        self.window.ask('hello')
        notice = self.window.wait_for('notice', timeout=10)['text']
        self.assertEqual(notice, tr('preferences_unreadable', 'fr', path=str(file)))
        self.window.ask('preferences', values={'theme_last': 'lava', 'card_width': 250})
        self.assertEqual(file.read_bytes(), b'{"half": ')
        # readable again: the next write carries what waited
        file.write_text(json.dumps(good), encoding='utf-8')
        self.window.ask('preferences', values={'card_closed': True})
        saved = load_preferences()
        self.assertEqual((saved['theme_last'], saved['card_width'], saved['card_closed']), ('lava', 250, True))
        self.window.close()
        # a file that cannot be written: no exception, the « could not be saved » notice once, and the Options save carries what
        # waited once the file can be written again
        replace = os.replace
        def refused(source, target, *args, **kwargs):
            if str(target).endswith('Retro-Recomp.json'):
                raise PermissionError('read-only')
            return replace(source, target, *args, **kwargs)
        self.window = Conversation()
        self.window.ask('hello')
        with mock.patch('retrorecomp.paths.os.replace', refused):
            self.assertNotIn('error', self.window.ask('preferences', values={'theme_last': 'neon'}))
            notice = self.window.wait_for('notice', timeout=10)['text']
            self.assertEqual(notice, tr('preferences_unwritable', self.window.ask('hello')['language'], path=str(file)))
            values = self.window.ask('options')['values']
            self.assertIn(str(file), self.window.ask('save_options', values=values)['error'], 'the page stays open and says why')
        self.assertEqual(load_preferences()['theme_last'], 'lava')
        self.assertNotIn('error', self.window.ask('save_options', values=values))
        self.assertEqual(load_preferences()['theme_last'], 'neon')
        self.window.close()
        file.write_text(json.dumps(good), encoding='utf-8')      # the next tests start from what they had
        self.window = Conversation()

    def test_a_write_between_a_read_and_its_write_is_never_lost(self):
        # coherence pass of 1.15.2: the background workers (the update check, a ROM lookup, the ROM folders, the account) write
        # the preferences while the Options save reads, changes and writes them; every write is made to the latest file
        import threading
        import time
        from unittest import mock
        from retrorecomp import paths
        from retrorecomp.paths import load_preferences, update_preferences
        mark = str(time.time_ns())               # this run's own values: the scratch preferences outlive a run
        # one writer at a time: a second one, started while the first holds the file, waits and merges into its result
        def first(latest):
            other = threading.Thread(target=update_preferences, args=(lambda now: {**now, 'second': mark},))
            other.start()
            time.sleep(0.3)                     # unlocked, the second would write here and be lost under the first
            started.append(other)
            return {**latest, 'first': mark}
        started = []
        update_preferences(first)
        started[0].join(10)
        self.assertEqual((load_preferences().get('first'), load_preferences().get('second')), (mark, mark))
        # the Options save: a background write between its read and its write is kept, and the save's own changes too
        values = self.window.ask('options')['values']
        root = paths.preferred_games_root
        hooked = []

        def background_write_meanwhile(preferences):
            # once, right after the save's read (it asks the games folder again after its write)
            if not hooked:
                hooked.append(True)
                writer = threading.Thread(target=self.window_writes, args=({'update_seen': mark},))
                writer.start()
                writer.join(10)
            return root(preferences)
        with mock.patch.object(paths, 'preferred_games_root', background_write_meanwhile):
            self.assertNotIn('error', self.window.ask('save_options', values={**values, 'passes': '4'}))
        saved = load_preferences()
        self.assertEqual((saved.get('update_seen'), saved['passes'], saved['first'], saved['second']), (mark, 4, mark, mark))

    def test_a_rom_folder_added_meanwhile_for_another_machine_stays(self):
        # review of spec/prefs-lock: the ROM folders were one value, replaced whole by the Options save; a folder the ROM lookup
        # added for another machine while Options was open was lost. They are merged machine by machine now.
        import threading
        import time
        from unittest import mock
        from retrorecomp import paths
        from retrorecomp.paths import export_directory, load_preferences
        mark = str(time.time_ns())
        gb, nes = Path(tempfile.gettempdir()) / f'gb-{mark}', Path(tempfile.gettempdir()) / f'nes-{mark}'
        values = self.window.ask('options')['values']
        root, hooked = paths.preferred_games_root, []

        def lookup_adds_a_folder(preferences):
            if not hooked:      # once, right after the save's read
                hooked.append(True)
                folders = {**load_preferences().get('rom_paths', {}), 'gb': str(gb)}
                writer = threading.Thread(target=self.window_writes, args=({'rom_paths': folders},))
                writer.start()
                writer.join(10)
            return root(preferences)
        with mock.patch.object(paths, 'preferred_games_root', lookup_adds_a_folder):
            self.assertNotIn('error', self.window.ask('save_options', values={**values, 'rom_paths/nes': str(nes)}))
        folders = load_preferences()['rom_paths']
        self.assertEqual((Path(folders['gb']), Path(folders['nes'])), (gb.resolve(), nes.resolve()))
        # paths given as the page gives them (absolute) but unchanged are no change: what another writer put there stays
        inside = export_directory() / 'Games'
        before = {'output': 'Games', 'rom_paths': {'nes': 'roms/nes'}, 'passes': 3}
        change = paths.preferences_change(before, {'output': str(inside), 'rom_paths': {'nes': str(export_directory() / 'roms' / 'nes')},
                                                   'passes': 3})
        latest = {'output': 'Elsewhere', 'rom_paths': {'nes': 'other', 'gb': 'gb'}, 'passes': 5}
        self.assertEqual(change(dict(latest)), latest)
        # a dict the file did not have yet when the save read it: entry by entry too
        change = paths.preferences_change({}, {'rom_paths': {'nes': str(export_directory() / 'roms' / 'nes')}})
        self.assertEqual(change({'rom_paths': {'gb': 'gb'}}), {'rom_paths': {'gb': 'gb', 'nes': str(Path('roms') / 'nes')}})

    def test_nothing_slow_runs_under_the_preferences_lock(self):
        # the paths are resolved (normalised_preferences) before the lock is taken: another writer is never held up by the disk
        import threading
        from unittest import mock
        from retrorecomp import paths
        normalise, free = paths.normalised_preferences, []

        def checked(value):
            probe = threading.Thread(target=lambda: free.append(paths._PREFERENCES_LOCK.acquire(blocking=False) and
                                                                 (paths._PREFERENCES_LOCK.release() or True)))
            probe.start()
            probe.join(10)
            return normalise(value)
        with mock.patch.object(paths, 'normalised_preferences', checked):
            paths.update_preferences(paths.preferences_set({'rom_paths': {'nes': 'roms/nes'}}))
            paths.save_preferences(paths.load_preferences())
            paths.update_preferences(paths.preferences_change({}, {'passes': 3}))
        self.assertEqual(free, [True] * 4, 'the lock was free each time the paths were resolved')

    def window_writes(self, values):
        """A background worker of the bridge writing the preferences (ui_bridge.set_preferences's path)."""
        from retrorecomp.paths import preferences_set, update_preferences
        update_preferences(preferences_set(values))

    def test_hello_gives_what_the_window_draws(self):
        answer = self.window.ask('hello', protocol=ui_bridge.PROTOCOL)
        self.assertEqual(answer['protocol'], ui_bridge.PROTOCOL)
        # no theme saved: the custom one in Retro-Recomp's colours, the same at each start (Arthur, 16 December 2026)
        from retrorecomp.gui_common import CUSTOM_THEME_START
        self.assertEqual((answer['theme'], answer['theme_custom'], answer['theme_random']), ('custom', list(CUSTOM_THEME_START), False))
        first = self.window.ask('options')['values']
        self.assertEqual((first['theme'], first['theme_random'], first['theme_background'], first['theme_accent']),
                         ('custom', False) + CUSTOM_THEME_START)
        self.assertTrue(answer['systems'])
        self.assertTrue(all({'id', 'label', 'name', 'video_modes', 'fallback_display'} <= set(system) for system in answer['systems']))
        self.assertEqual(len(answer['languages']), 8)
        self.assertEqual(set(answer['strings']), set(STRINGS))
        self.assertTrue(0.05 <= answer['log_split'] <= 0.95)
        self.assertIn(answer['system_mode'], ['auto', *(system['id'] for system in answer['systems'])])

    def test_what_games_are_made_for_is_kept(self):
        self.assertIs(self.window.ask('hello')['convert_android'], False)
        self.window.ask('preferences', values={'convert_android': True})
        self.assertIs(self.window.ask('hello')['convert_android'], True)

    def test_strings_follow_the_language_and_keep_their_fields(self):
        french = self.window.ask('strings', language='fr')['strings']
        self.assertEqual(french['ready'], STRINGS['ready'][1])
        self.assertIn('{count}', french['starting'])
        for key in ('picker_choose', 'picker_cancel', 'picker_rom_files', 'picker_all_files', 'dialog_ok', 'dialog_yes', 'dialog_no'):
            self.assertTrue(french[key])
        self.assertEqual(self.window.ask('hello')['language'], 'fr')
        games = Path(self.games.name)
        Path(games, 'Nintendo NES').mkdir()
        self.window.ask('strings', language='de')
        self.assertRegex((games / 'Nintendo NES' / 'datas' / 'Retro-Recomp.ini').read_text(), r'language ?= ?de')

    def test_the_window_reads_this_pc_itself(self):
        # the file picker's folders, the clipboard, the licences, the credits and the window's own links are the window's
        # (gui/src/local.rs, credits.rs), not services
        for op in ('list_dir', 'clipboard_get', 'clipboard_set', 'notices', 'notice', 'credits', 'open_link'):
            self.assertIn('error', self.window.ask(op))

    def test_hello_is_kept_for_the_next_start(self):
        # what the window draws with before the bridge answers, next time (gui/src/local.rs reads it)
        from retrorecomp.ui_bridge import START_FILE
        hello = self.window.ask('hello')
        kept = json.loads(data_places.file(START_FILE).read_text(encoding='utf-8'))
        self.assertEqual(kept['protocol'], hello['protocol'])
        self.assertEqual(kept['strings'], hello['strings'])
        self.assertNotIn('update_error', kept)
        self.window.ask('strings', language='de')
        kept = json.loads(data_places.file(START_FILE).read_text(encoding='utf-8'))
        self.assertEqual(kept['language'], 'de')
        self.assertEqual(kept['strings']['ready'], self.window.ask('strings', language='de')['strings']['ready'])

    def test_a_scan_sends_rows_then_its_end_and_a_path_given_again_is_named(self):
        self.window.ask('hello')
        with tempfile.TemporaryDirectory() as folder:
            rom = Path(folder, 'Authored Test.sms')
            rom.write_bytes(bytes(range(256)) * 128)
            self.assertEqual(self.window.ask('scan', paths=[folder]), {'re': self.window.number})
            rows = self.window.wait_for('rows')['rows']
            done = self.window.wait_for('scan_done')
            self.assertEqual(done['again'], [])
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertTrue(set(ui_bridge.ITEM_FIELDS) <= set(row))
            self.assertEqual(Path(row['path']).name, rom.name)
            self.assertTrue(row['key'].startswith('r'))
            self.window.ask('scan', paths=[str(rom)])
            again = self.window.wait_for('scan_done')['again']
            self.assertEqual([Path(path).name for path in again], [rom.name])
            info = self.window.ask('row_info', key=row['key'])
            self.assertFalse(info['conversion_log'])
            self.window.ask('remove', keys=[row['key']])
            self.window.ask('scan', paths=[str(rom)])
            self.assertEqual(len(self.window.wait_for('rows')['rows']), 1)
            self.window.wait_for('scan_done')

    def test_converting_nothing_is_refused_with_the_window_words(self):
        self.window.ask('hello')
        answer = self.window.ask('convert', keys=['r999'])
        self.assertEqual(answer['error'], STRINGS['need_rom'][0])
        self.assertEqual(self.window.ask('stop', now=True), {'re': self.window.number, 'stopped': False})

    def test_an_unknown_request_answers_an_error(self):
        self.assertIn('unknown request', self.window.ask('nothing_like_it')['error'])

    def test_preferences_are_merged(self):
        self.window.ask('preferences', values={'log_split': 0.3})
        hello = self.window.ask('hello')
        self.assertEqual((hello['log_split'], hello['log_closed']), (0.3, False))
        self.window.ask('preferences', values={'log_closed': True})
        hello = self.window.ask('hello')
        self.assertEqual((hello['log_split'], hello['log_closed']), (0.3, True), 'folded, it keeps its share')
        self.window.ask('preferences', values={'log_split': 1.0, 'log_closed': False})
        self.assertTrue(self.window.ask('hello')['log_closed'], 'a share of 1: folded by an earlier window')

    def test_the_windows_place_is_kept_and_a_first_start_takes_the_usual_log(self):
        # Arthur, 16 December 2026: the window's place and size (gui/src/local.rs reads them from the preferences at its start),
        # merged like every preference; the log's usual share is the window's own (grip.rs LOG_USUAL)
        from retrorecomp.paths import load_preferences
        from retrorecomp.ui_bridge import LOG_USUAL
        self.assertEqual(self.window.ask('hello')['log_split'], LOG_USUAL, 'nothing saved: the usual share')
        place = {'x': 210, 'y': 64, 'width': 1113.0, 'height': 932.0, 'maximized': False}
        self.window.ask('preferences', values={'window': place})
        self.window.ask('preferences', values={'log_split': 0.4})
        self.assertEqual(load_preferences()['window'], place, 'kept as the window sent it, beside the other preferences')
        self.window.ask('preferences', values={'window': {**place, 'maximized': True}})
        self.assertTrue(load_preferences()['window']['maximized'])
        self.assertEqual(load_preferences()['log_split'], 0.4)

    def test_the_covers_width_and_whether_it_is_closed_are_kept(self):
        hello = self.window.ask('hello')
        self.assertEqual((hello['card_width'], hello['card_closed']), (0, False))
        self.window.ask('preferences', values={'card_width': 250, 'card_closed': True})
        hello = self.window.ask('hello')
        self.assertEqual((hello['card_width'], hello['card_closed']), (250, True))
        self.window.ask('preferences', values={'card_width': 3})
        self.assertEqual(self.window.ask('hello')['card_width'], 0)

    def test_the_windows_style_and_its_side_bar_are_told(self):
        hello = self.window.ask('hello')
        self.assertEqual((hello['window_style'], hello['bar_closed']), ('classic', None), 'never chosen, never folded')
        self.window.ask('preferences', values={'window_style': 'modern'})
        self.assertEqual(self.window.ask('hello')['window_style'], 'modern')
        self.assertEqual(self.window.ask('options')['values']['window_style'], 'modern')
        for said, told in ((True, True), (False, False), ('x', None), (1, None)):
            self.window.ask('preferences', values={'bar_closed': said})
            self.assertIs(self.window.ask('hello')['bar_closed'], told, repr(said))

    # --- Options (ui_bridge_options.py) -------------------------------------------------------------------------------
    def test_options_give_the_values_and_every_machine_page(self):
        from retrorecomp import machine_cores       # PSXRecomp is offered on Windows alone
        from retrorecomp.gui_common import PROFILES
        from retrorecomp.scan_levels import LEVELS
        answer = self.window.ask('options')
        values = answer['values']
        self.assertEqual(Path(values['output']), Path(self.games.name).resolve())       # whole, where a runner's folder has a short name
        self.assertTrue(values['custom_output'])
        for key in ('passes', 'frames', 'jobs', 'theme', 'window_style', 'pad_light', 'front_end_menu', 'object_store_gb'):
            self.assertIsInstance(values[key], str, key)
        self.assertEqual(answer['scan_levels'], list(LEVELS))
        self.assertEqual({machine['id'] for machine in answer['machines']}, {profile.id for profile in PROFILES})
        neo_geo = next(machine for machine in answer['machines'] if machine['id'] == 'ng')
        bios = next(option for option in neo_geo['options'] if option['name'] == 'ng_bios')
        self.assertTrue(bios['check'])
        self.assertEqual(bios['status'], STRINGS['ng_bios_missing'][0])
        self.assertEqual(bios['patterns'], ['*.zip'])
        for machine in answer['machines']:
            self.assertIn(machine['tab'], STRINGS)
            self.assertIn(machine['note'], STRINGS)
            for option in machine['options']:
                if option['kind'] == 'choice':
                    self.assertIn(values[option['name']], [choice['value'] for choice in option['choices']])
        # the window draws a machine's core first, under the machine list, and the choice of BIOS; no other row asks for that place
        tops = {machine['id']: [option['name'] for option in machine['options'] if option.get('top')] for machine in answer['machines']}
        self.assertEqual({system: names for system, names in tops.items() if names}, {**({'psx': ['psx_core']} if len(machine_cores.offered('psx')) > 1 else {}), 'sms': ['sms_core'], 'gg': ['gg_core'], 'ng': ['ng_firmware'], 'gba': ['gba_firmware'],
                                                                                               'amiga': ['amiga_core'], 'a1200': ['a1200_core'], 'cd32': ['cd32_core'], 'cdtv': ['cdtv_core']})
        self.assertTrue(answer['covers']['providers'])
        self.assertGreaterEqual(answer['max_jobs'], 1)

    def test_the_window_asks_the_one_default_core_rule(self):
        """Nothing chosen: the options page, its save and a run take machine_cores.former_backend, never a copy of it."""
        from unittest import mock
        from retrorecomp import machine_cores, ui_bridge
        from retrorecomp.paths import load_preferences
        with mock.patch.object(machine_cores, 'former_backend', return_value='functions'):
            values = self.window.ask('options')['values']
            self.assertEqual((values['sms_core'], values['gg_core']), ('functions', 'functions'))
            self.assertNotIn('error', self.window.ask('save_options', values=values))
            self.assertEqual(load_preferences()['backend'], 'functions')
            self.assertEqual(ui_bridge.conversion_preferences({})['backend'], 'functions')

    def test_a_saved_core_that_is_gone_is_said_shown_and_rewritten(self):
        from retrorecomp import ui_bridge
        from retrorecomp.paths import load_preferences, save_preferences
        self.window.close()
        self.addCleanup(save_preferences, load_preferences())         # the other tests share this scratch folder
        save_preferences({**load_preferences(), 'sms_core': 'gone', 'backend': 'functions', 'coverage_default_revision': 2,
                          'core_choice_revision': 1})
        self.window = Conversation()
        self.window.ask('hello')
        notices = [event['text'] for event in self.window.events if event.get('ev') == 'notice']
        self.assertEqual(len(notices), 1, notices)
        self.assertIn('RR-Banked', notices[0])
        read = ui_bridge.conversion_preferences(load_preferences())                                      # never refused
        self.assertEqual((read['sms_core'], read['backend']), (None, 'banked'))
        values = self.window.ask('options')['values']
        self.assertEqual(values['sms_core'], 'automatic')
        self.assertEqual(load_preferences()['sms_core'], 'gone')                                          # until a save
        self.assertNotIn('error', self.window.ask('save_options', values=values))
        self.assertIsNone(load_preferences()['sms_core'])

    def test_options_are_saved_with_the_window_checks(self):
        from retrorecomp.paths import load_preferences
        values = self.window.ask('options')['values']
        values.update({'passes': '5', 'scan_passes/nes': '2', 'scan_level/nes': 'thorough', 'console_jobs/nes': '',
                       'theme': 'ocean', 'pad_light': 'off', 'rom_paths/nes': '/somewhere/roms', 'object_store_gb': '7',
                       'compress_games': False, 'extended': False})
        answer = self.window.ask('save_options', values=values)
        self.assertNotIn('error', answer)
        self.assertFalse(answer['output_changed'])
        saved = load_preferences()
        self.assertEqual(saved['theme_custom'], ['#232323', '#D4A737'], 'the look reset\'s pair, unchanged by a save on another theme')
        self.assertEqual((saved['passes'], saved['theme'], saved['pad_light'], saved['object_store_gb']), (5, 'ocean', 'off', 7))
        self.assertEqual(saved['console_scan']['nes'], {'level': 'thorough', 'passes': 2})
        self.assertEqual({k: Path(v) for k, v in saved['rom_paths'].items()}, {'nes': Path('/somewhere/roms').absolute()})
        # The « extended » box is gone (1.15.2): a value sent for it changes nothing; the saved backend is kept, and the Master
        # System's and the Game Gear's engines are their Core choice, read once from it: before the page of « Automatic » was saved.
        self.assertEqual((saved['backend'], saved['core_choice_revision']), ('banked', 1))
        self.assertEqual((saved['sms_core'], saved['gg_core']), (None, None), 'nothing was chosen')
        from retrorecomp.paths import save_preferences
        unchecked = {key: value for key, value in saved.items() if key not in ('sms_core', 'gg_core', 'core_choice_revision')}
        save_preferences({**unchecked, 'backend': 'functions'})        # a player who had unchecked the box before 1.15.2
        carried = self.window.ask('options')['values']
        self.assertEqual((carried['sms_core'], carried['gg_core']), ('functions', 'functions'))
        save_preferences(saved)
        self.assertFalse(saved['compress_games'])
        self.assertEqual(self.window.ask('hello')['theme'], 'ocean')
        # the custom theme (1.15.2): its two colours are saved, sent with the hello, and a value that is not two colours is none
        self.assertEqual((carried['theme_background'], carried['theme_accent']), ('#232323', '#D4A737'))
        custom = self.window.ask('save_options', values={**carried, 'theme': 'custom', 'theme_background': '#f5f0e1', 'theme_accent': 'zz'})
        self.assertNotIn('error', custom)
        kept = load_preferences()
        self.assertEqual((kept['theme'], kept.get('theme_custom')), ('custom', ['#232323', '#D4A737']), 'a colour typed wrong keeps the pair')
        self.window.ask('save_options', values={**carried, 'theme': 'custom', 'theme_background': '#f5f0e1', 'theme_accent': '9a6700'})
        self.assertEqual(load_preferences()['theme_custom'], ['#F5F0E1', '#9A6700'])
        self.window.ask('save_options', values={**carried, 'theme': 'custom', 'theme_background': '#f5f0e1', 'theme_accent': 'zz'})
        self.assertEqual((load_preferences()['theme'], load_preferences()['theme_custom']), ('custom', ['#F5F0E1', '#9A6700']),
                         'a colour typed wrong keeps the last pair')
        self.window.ask('save_options', values={**carried, 'theme': 'ocean', 'theme_background': '#f5f0e1', 'theme_accent': '9a6700'})
        self.assertEqual(load_preferences()['theme_custom'], ['#F5F0E1', '#9A6700'], 'another theme leaves the pair as it was')
        self.assertEqual(self.window.ask('hello')['theme_custom'], ['#F5F0E1', '#9A6700'])
        self.assertEqual(self.window.ask('options')['values']['theme_accent'], '#9A6700')
        from retrorecomp.gui_common import CUSTOM_THEME_START, custom_theme, hex_colour, random_theme
        # the defaults of 16 December 2026: a player who never chose sees the custom theme in Retro-Recomp's colours, the same at
        # each start; what a player saved stays as it is
        self.assertEqual([random_theme(prefs) for prefs in ({}, {'theme': 'retro'}, {'theme_random': True}, {'theme_random': False})],
                         [False, False, True, False])
        theme_rs = (Path(__file__).resolve().parents[1] / 'gui' / 'src' / 'theme.rs').read_text(encoding='utf-8')
        self.assertIn('pub const CUSTOM_START: (Rgb, Rgb) = (0x%s, 0x%s);' % tuple(c[1:].lower() for c in CUSTOM_THEME_START), theme_rs,
                      'the window starts from the same pair')
        for typed, colour in (('#abc', '#AABBCC'), (' RGB(26, 43,60) ', '#1A2B3C'), ('1a2b3c', '#1A2B3C')):
            self.assertEqual(hex_colour(typed), colour, typed)
        for wrong in ('#12345', '##123456', 'rgb(1,2)', 'rgb(256,0,0)', 'rgb(+1,2,3)', 'rgb(1,2,3', '', None, 12):
            self.assertIsNone(hex_colour(wrong), wrong)
        for wrong in (['#F5F0E1'], ['#F5F0E1', 'gold'], '#F5F0E1', None):
            self.assertIsNone(custom_theme({'theme_custom': wrong}), wrong)
        save_preferences(saved)
        again = self.window.ask('options')['values']
        self.assertEqual((again['passes'], again['scan_passes/nes'], Path(again['rom_paths/nes'])), ('5', '2', Path('/somewhere/roms').absolute()))
        invalid = STRINGS['invalid_limits'][0]
        for change in ({'passes': '11'}, {'frames': 'many'}, {'scan_frames/nes': '0'}, {'custom_output': True, 'output': ' '}):
            self.assertEqual(self.window.ask('save_options', values={**again, **change})['error'], invalid, change)
        self.assertEqual(load_preferences()['passes'], 5)       # a refused page saves nothing
        moved = self.window.ask('save_options', values={**again, 'custom_output': False})
        self.assertTrue(moved['output_changed'])

    def test_the_page_tasks_answer(self):
        self.assertIsInstance(self.window.ask('level_estimate', console='nes', level='standard')['text'], str)
        self.window.ask('firmware_status', name='ng_bios', value='')
        status = self.window.wait_for('firmware_status')
        self.assertEqual((status['name'], status['ok'], status['text']), ('ng_bios', False, STRINGS['ng_bios_missing'][0]))
        self.assertIn(self.window.ask('discoveries_clear')['key'], ('discoveries_cache_done', 'discoveries_cache_empty'))
        self.window.ask('space_measure')
        parts = {}
        while len(parts) < 4:
            event = self.window.wait_for('space', timeout=120)
            parts[event['part']] = event
        self.assertIn(parts['store']['phase'], ('measured', 'error'))
        self.assertEqual(parts['boxart']['phase'], 'measured')
        self.assertEqual(set(parts['boxart']) - {'ev', 'part', 'phase'}, {'used', 'thumbnail_each', 'cover_each', 'share'})
        self.assertIn(parts['tools']['phase'], ('measured', 'unavailable', 'error'))
        self.window.ask('space_cancel')
        self.assertEqual(self.window.ask('open_url', which='https://example.com'), {'re': self.window.number})

    def test_hello_gives_what_compiled_games_needs(self):
        answer = self.window.ask('hello')
        self.assertIsInstance(answer['target'], str)
        self.assertTrue(answer['boxart'])
        self.assertTrue(answer['cover_patterns'])
        self.assertTrue(all(isinstance(system['session'], bool) for system in answer['systems']))

    def test_compiled_games_list_and_scan_an_empty_folder(self):
        self.window.ask('hello')
        answer = self.window.ask('games')
        self.assertEqual((answer['games'], answer['unidentified'], answer['rebuilt']), ([], [], 0))
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(self.window.ask('games_scan', folder=folder)['started'])
            # the default games folder is read too, as the Tk window does: only this folder's part is known
            done = self.window.wait_for('games_done')
            self.assertIsNone(done['error'])
            self.assertFalse([game for game in done['games'] if Path(game['executable']).is_relative_to(Path(folder).resolve())])
        self.assertEqual(self.window.ask('favorite', keys=['/gone'], value=True), {'re': self.window.number})
        self.assertIn('error', self.window.ask('game_menu', key='/gone'))
        plan = self.window.ask('delete_plan', keys=['/gone'])
        self.assertEqual((plan['plans'], plan['refused']), ([], []))
        # the front-end's refresh of the machine shown: a scan and a quiet refresh limited to it (Arthur, 17 Dec 2026)
        self.assertTrue(self.window.ask('games_scan', systems=['sms'])['started'])
        self.assertIsNone(self.window.wait_for('games_done')['error'])
        self.assertEqual(self.window.ask('games_refresh', systems=['sms'], every=20), {'re': self.window.number})

    def test_a_queue_row_opens_the_box_art_window(self):
        self.window.ask('hello')
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'Authored Test.sms').write_bytes(bytes(range(256)) * 128)
            self.window.ask('scan', paths=[folder])
            row = self.window.wait_for('rows')['rows'][0]
            self.window.wait_for('scan_done')
            self.window.ask('covers_open', keys=[row['key']], kind='queue')
            rows = self.window.wait_for('covers')['rows']
            self.assertEqual(len(rows), 1)
            self.assertEqual((rows[0]['kind'], rows[0]['state'], rows[0]['key']), ('queue', 'waiting', f"row/{row['key']}"))
            self.assertIsNone(rows[0]['thumb'])
            picture = Path(folder, 'not an image.png')
            picture.write_bytes(b'nothing')
            self.window.ask('cover_give', key=rows[0]['key'], path=str(picture))
            refused = self.window.wait_for('covers')['rows'][0]
            self.assertEqual(refused['state'], 'waiting')
            self.assertTrue(refused['message'])
            self.window.ask('covers_close')

    def test_a_game_record_names_its_shared_base_only_for_the_shared_consoles(self):
        from retrorecomp.compiled_games import Game
        from retrorecomp.ui_bridge_games import game_record
        game = Game(executable='/export/Game', system='sms', identity='ab' * 32, title='Authored', level='extended', favorite=True)
        record = game_record(game, frozenset({'sms'}))
        self.assertEqual((record['title'], record['level'], record['favorite']), ('Authored', 'extended', True))
        self.assertEqual(record['base_key'], 'sms:' + 'ab' * 32)
        self.assertNotIn('base_key', game_record(game, frozenset()))
        json.dumps(record)

    # --- the account, the knowledge, the leaderboard and Game memory (ui_bridge_online.py) ---------------------------------
    def test_signed_out_the_corner_says_so_without_the_network(self):
        from unittest.mock import patch
        with patch('retrorecomp.online.account', return_value=None):
            view = self.window.ask('account')
            self.assertFalse(view['signed'])
            self.assertIn('available', view)
            # a background reading answers too, later, and the requests sent meanwhile are not held behind it
            self.assertFalse(self.window.ask('player', force=True)['signed'])
            self.assertEqual(self.window.ask('closing'), {'re': self.window.number, 'wait': 0})

    def test_only_the_site_pages_known_open(self):
        from unittest.mock import patch
        with patch('retrorecomp.ui_bridge_online.SENDING_AVAILABLE', True), \
                patch('retrorecomp.online.service_url', return_value='https://site.invalid'), \
                patch('webbrowser.open_new_tab') as opened:
            self.window.ask('open_url', which='site:/account#shop')
            self.window.ask('open_url', which='site://elsewhere.invalid/')
            self.window.ask('open_url', which='site:/account/../admin')
        self.assertEqual([call.args[0] for call in opened.call_args_list], ['https://site.invalid/account#shop'])

    def test_no_converted_game_has_nothing_to_collect(self):
        # the scratch data folder is the whole run's: other tests may have recorded games in it
        from unittest.mock import patch
        with patch('retrorecomp.compiled_games.Inventory.snapshot', return_value=[]):
            answer = self.window.ask('knowledge_collect', kind='collect')
        self.assertTrue(answer.get('empty'), answer)

    def test_the_hello_says_where_each_console_keeps_its_game_memory(self):
        # the window reads the records itself (gui/src/memory.rs): the hello gives it the folder and the profile's layout
        import os
        from unittest.mock import patch
        from retrorecomp.library import library_root
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': folder}):
            systems = {system['id']: system for system in self.window.ask('hello')['systems']}
            self.assertEqual(systems['x68']['memory'], {'folder': str(library_root('x68')), 'glob': '*/compilation.json',
                                                        'identity': 'folder_suffix', 'companion': None})
        self.assertEqual(systems['nes']['memory']['identity'], 'grandfolder')
        self.assertEqual(systems['sms']['memory']['companion'], 'observations.log')
        self.assertTrue(all(system['memory'] is None or set(system['memory']) == {'folder', 'glob', 'identity', 'companion'}
                            for system in systems.values()))
        for gone in ('memory', 'memory_folder', 'open_game_folder'):
            self.assertIn('error', self.window.ask(gone, system='x68', key='k'), gone)

    def test_a_board_event_gives_what_the_window_draws(self):
        from retrorecomp.ui_bridge import Bridge
        answer = {'entries': [{'rank': 1, 'pseudonym': 'Ann', 'total': 900, 'games': 4, 'numbers': False,
                               'counts': {'sms': {'gold': 2, 'diamond': 1}, 'nes': {'gold': 1}}, 'title': 'Archivist'}],
                  'you': {'rank': 7, 'total': 120}, 'demo': True}
        event = Bridge.board_event(object.__new__(Bridge), 'board', [(answer, None, {}), {}])
        json.dumps(event)
        entry = event['entries'][0]
        self.assertEqual((event['kind'], event['demo'], event['you']), ('board', True, {'rank': 7, 'total': 120}))
        self.assertEqual((entry['name'], entry['shared'], entry['counts']), ('Ann', False, {'gold': 3, 'diamond': 1}))
        self.assertIsNone(entry['frame'])
        failed = Bridge.board_event(object.__new__(Bridge), 'board', [(answer, 'offline', {}), {}])
        self.assertEqual((failed['error'], failed['entries']), ('offline', []))

    def test_the_welcome_waits_for_nothing_when_the_start_up_look_is_off(self):
        hello = self.window.ask('hello')
        self.assertEqual(hello['ready_en'], tr('ready', 'en'))
        self.assertIs(hello['start_front_end'], False)
        self.window.ask('preferences', values={'startup_update_check': False})
        self.assertEqual(self.window.ask('announcement'), {'re': self.window.number, 'kind': 'nothing', 'text': ''})

    def test_the_front_end_remembers_what_it_is_told(self):
        memory = self.window.ask('front_end')
        self.assertIn(memory['order'], ('last_played', 'title', 'converted'))
        self.assertIn(memory['menu'], ('wheel', 'list'))
        self.window.ask('front_end_save', console='sms', order='title', columns={'sms': 7, 'nes': 99})
        memory = self.window.ask('front_end')
        self.assertEqual((memory['console'], memory['order']), ('sms', 'title'))
        self.assertEqual(memory['columns'].get('sms'), 7)
        self.assertNotIn('nes', memory['columns'])          # out of MIN_COLUMNS..MAX_COLUMNS: refused

    def test_the_wall_answers_for_games_it_does_not_know(self):
        self.window.ask('wall_covers', keys=['/no/such/game'])
        event = self.window.wait_for('wall_cover')
        self.assertEqual((event['key'], event['path']), ('/no/such/game', None))
        self.assertEqual(self.window.ask('wall_facts', key='/no/such/game', language='en')['facts'], [])
        self.assertIs(self.window.ask('wall_find', keys=['/no/such/game'])['started'], False)
        self.assertIs(self.window.ask('pad', on=False)['available'], False)
        self.window.ask('pad_enable', on=False)

    def test_the_multiplayer_window_opens_with_its_games_and_addresses(self):
        hello = self.window.ask('hello')
        self.assertTrue(all(len(system['handheld']) == 2 for system in hello['systems']))
        opened = self.window.ask('mp_open')
        self.assertTrue({'internet', 'internet_warning', 'name', 'auto_ready', 'port', 'example', 'example_code', 'friends'} <= set(opened))
        loaded = self.window.wait_for('mp_games')
        self.assertTrue(all({'key', 'title', 'system', 'stale'} <= set(game) for game in loaded['games']))
        self.assertTrue(all({'address', 'adapter', 'kind'} <= set(found) for found in loaded['addresses']))
        # the example invitation reads back as its address, port and code; anything else is said to be bad
        parsed = self.window.ask('mp_parse', text=opened['example'])
        self.assertEqual((parsed['address'], parsed['port'], parsed['code']), ('192.168.1.20', opened['port'], opened['example_code']))
        self.assertIs(self.window.ask('mp_parse', text='not an invitation')['bad'], True)
        self.assertIs(self.window.ask('mp_parse', text='RR2-ABCDE')['key'], True)
        self.assertEqual(self.window.ask('mp_close'), {'re': self.window.number})

    def test_a_room_that_cannot_open_says_why_with_a_window_key(self):
        self.window.ask('mp_open')
        self.window.wait_for('mp_games')
        answer = self.window.ask('mp_host', key='/no/such/game', address='192.168.1.20', port=47620, name='Arthur')
        self.assertEqual(answer['error'], 'mp_games_none')
        answer = self.window.ask('mp_join', by='address', address='192.168.1.20', port='47620', code='not a code', name='Lucas')
        self.assertIn(answer['error'], STRINGS)
        # with no room, the lobby's requests are refused or do nothing
        self.assertIs(self.window.ask('mp_pick', key='/no/such/game')['refused'], True)
        self.assertIs(self.window.ask('mp_launch')['refused'], True)
        self.assertEqual(self.window.ask('mp_ready', on=True), {'re': self.window.number})
        self.window.ask('mp_close')

    def test_nearby_keeps_the_friends_and_forgets_unknown_calls(self):
        self.assertEqual(self.window.ask('nearby_add', address='example.com')['error'], 'mp_nearby_friend_bad')
        self.assertEqual(self.window.ask('nearby_add', address='100.64.0.7')['friends'], ['100.64.0.7'])
        self.assertEqual(self.window.ask('mp_open')['friends'], ['100.64.0.7'])

    def test_the_hostable_games_are_read_again_only_while_the_multiplayer_is_open(self):
        self.window.ask('mp_reload')
        self.window.ask('mp_open')
        self.window.wait_for('mp_games')
        self.window.ask('mp_reload')
        self.window.wait_for('mp_games')
        self.window.ask('mp_close')
        self.window.ask('mp_reload')
        self.window.ask('hello')
        self.assertFalse([event for event in self.window.events if event.get('ev') == 'mp_games'])
        self.assertIs(self.window.ask('mp_call_answer', call=99, yes=True)['gone'], True)
        self.assertEqual(self.window.ask('online_answer', call=99, choice='accept'), {'re': self.window.number})
        self.assertIs(self.window.ask('visible', on=False)['on'], False)
        self.window.ask('mp_close')

    def test_an_empty_queue_has_no_estimate_and_no_patch(self):
        self.assertEqual(self.window.ask('estimate', keys=[])['text'], '')
        self.assertFalse(self.window.ask('patch_offer', key='nothing')['offered'])

    def test_the_build_tools_check_answers_without_installing(self):
        from unittest.mock import patch
        from retrorecomp import online
        with patch.object(online, 'first_base_bytes', return_value=434_000_000), patch('retrorecomp.updater.missing_build_tools', return_value={}), \
                patch('retrorecomp.core.dependencies_ready', return_value=True):
            self.assertEqual(self.window.ask('tools_check'), {'re': self.window.number, 'ready': True, 'missing': {}, 'note': ''})
        self.window.events.clear()
        with patch.object(online, 'first_base_bytes', return_value=434_000_000), \
                patch('retrorecomp.updater.missing_build_tools', return_value={'git': True}):
            answer = self.window.ask('tools_check')
        self.assertEqual((answer['ready'], answer['missing']), (False, {'git': True}))          # the tools to install, by name
        size = 'Before the first game, at least 474 MB to download: build tools 40 MB, shared base 434 MB'
        self.assertIn('474', answer['note'])
        self.assertTrue(any(line.startswith(size) for event in self.window.events if event.get('ev') == 'log' for line in event['lines']), 'the log, in English')

    def test_the_build_tools_are_installed_once_at_a_time(self):
        import threading
        from unittest.mock import patch
        from tests.bridge_host import bridge
        host = bridge(language='en', tools_running=False, refresh_first_use=lambda: None)
        started, free = threading.Event(), threading.Event()
        self.addCleanup(free.set)

        def install(*args, **kwargs):
            started.set()
            free.wait(20)
        answers = []
        with patch('retrorecomp.updater.install_linux_packages', side_effect=install) as packages, patch('retrorecomp.updater.install_git', side_effect=install) as git, \
                patch('retrorecomp.core.dependencies_ready', return_value=True):
            missing = {'git': True} if os.name == 'nt' else {'packages': ['cmake']}
            first = threading.Thread(target=lambda: answers.append(host.op_tools_install(missing)))
            first.start()
            self.assertTrue(started.wait(20))
            self.assertFalse(host.op_tools_install(missing)['ok'])
            free.set()
            first.join(20)
            self.assertEqual((answers, git.call_count + packages.call_count), ([{'ok': True}], 1))
            self.assertTrue(host.op_tools_install(missing)['ok'], 'and again once it ended')

    def test_the_window_hears_a_report_leave_before_its_answer(self):
        # Arthur, 18 December 2026: the toolbar's bar for every sending and every download, however quick
        from unittest.mock import patch
        from retrorecomp import online
        self.window.events.clear()
        with patch.object(online, 'post_report', return_value=7), patch.object(ui_bridge.Bridge, 'send_kept_reports'):
            self.assertEqual(self.window.ask('report_send', message='It fails at once').get('id'), 7)
        told = [event for event in self.window.events if event.get('ev') == 'transfer']
        self.assertEqual([(event['kind'], event['on']) for event in told], [('report', True), ('report', False)])

    def test_a_manual_report_preview_names_no_game(self):
        if not ui_bridge.SENDING_AVAILABLE:
            self.skipTest('no report service in this build')
        answer = self.window.ask('report_preview', kind='manual')
        self.assertIn('signed_in', answer)
        self.assertEqual(answer['title'], '')
        self.assertIn('preview', answer)
        # an answer's `error` means the request failed: the window closes the form and says it. The game's error is its own key,
        # empty here: under `error` it closed « Report a problem » on an empty box (9 December 2026).
        self.assertNotIn('error', answer)
        self.assertEqual(answer['game_error'], '')

    def test_hello_says_whether_the_converter_is_packaged_and_takes_no_instance_in_a_test(self):
        hello = self.window.ask('hello')
        self.assertIs(hello['frozen'], False)
        self.assertEqual(hello['update_error'], '')
        self.assertNotIn('another', hello)


class BridgeProcessTest(unittest.TestCase):
    def test_the_bridge_never_imports_tk_and_answers_on_stdout_alone(self):
        script = ('import sys, json; from retrorecomp import ui_bridge; '
                  'assert "tkinter" not in sys.modules, "tkinter imported"; '
                  'code = ui_bridge.serve(); '
                  'assert "tkinter" not in sys.modules, "tkinter imported by a request"; sys.exit(code)')
        process = subprocess.run([sys.executable, '-B', '-c', script], cwd=ROOT, capture_output=True, timeout=120,
                                 input=b'{"id":1,"op":"hello"}\n{"id":2,"op":"options"}\n{"id":3,"op":"quit"}\n')
        self.assertEqual(process.returncode, 0, process.stderr.decode(errors='replace'))
        lines = [json.loads(line) for line in process.stdout.decode('utf-8').splitlines()]
        self.assertEqual([line.get('re') for line in lines], [1, 2, 3])
        self.assertNotIn('error', lines[1])
        self.assertNotIn('tkinter', process.stderr.decode(errors='replace'))

    def test_the_entry_point_reaches_the_bridge_without_the_interface(self):
        process = subprocess.run([sys.executable, '-B', 'RetroRecomp.py', '_bridge'], cwd=ROOT, capture_output=True, timeout=120,
                                 input=b'{"id":7,"op":"quit"}\n')
        self.assertEqual(process.returncode, 0, process.stderr.decode(errors='replace'))
        self.assertEqual(json.loads(process.stdout.decode('utf-8').splitlines()[0]), {'re': 7})


if __name__ == '__main__':
    unittest.main()


class QuietStderrTests(unittest.TestCase):
    """The window starts the converter with no stderr on Windows (no console behind it): the bridge must still start."""

    def test_a_missing_stderr_is_replaced_by_a_file_and_not_by_a_crash(self):
        import io
        from unittest import mock
        from retrorecomp import ui_bridge
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {'RETRO_RECOMP_DATA_DIR': folder}), \
                mock.patch.object(sys, 'stderr', None):
            stream = ui_bridge.quiet_stderr()
            self.assertIs(sys.stderr, stream)
            self.assertIsInstance(stream.fileno(), int)
            stream.write('x\n')
            stream.flush()
            self.assertTrue((Path(folder) / 'logs' / 'bridge.log').is_file())
            stream.close()

    def test_a_working_stderr_is_kept(self):
        from unittest import mock
        from retrorecomp import ui_bridge
        fake = mock.Mock()
        with mock.patch.object(sys, 'stderr', fake):
            self.assertIs(ui_bridge.quiet_stderr(), fake)
