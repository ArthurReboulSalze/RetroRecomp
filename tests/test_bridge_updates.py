"""The update path of the Rust window's bridge (ui_bridge_extras): when to look, what a look says offline, updating the shared
base, downloading the converter and closing meanwhile. No request: every network call is replaced."""
from __future__ import annotations

import re
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import online, updater
from retrorecomp.gui_common import UPDATE_CHECK_EVERY
from retrorecomp.i18n import LANGUAGES, tr
from tests.bridge_host import bridge

UPDATE = updater.Update('9.9.9', 'https://example.invalid/x.exe', 'https://example.invalid/page', 'a' * 64, 12, notes='notes')


def host(**attributes):
    return bridge(**{'update_found': None, 'updating': False, 'stop_update': threading.Event(), **attributes})


class Look(unittest.TestCase):
    def test_a_start_looks_once_a_period_and_only_with_the_option(self):
        owner = host()
        now = 1_000_000.0
        self.assertTrue(owner.startup_update_due(now), 'never looked: due, the option being on by default')
        owner.saved = {'last_update_check': now - 60}
        self.assertFalse(owner.startup_update_due(now))
        owner.saved = {'last_update_check': now - UPDATE_CHECK_EVERY}
        self.assertTrue(owner.startup_update_due(now))
        owner.saved = {'last_update_check': now + 500}
        self.assertTrue(owner.startup_update_due(now), 'a clock that went back does not stop the looks')
        owner.saved = {'startup_update_check': False}
        self.assertFalse(owner.startup_update_due(now))
        self.assertEqual(owner.op_update_look(startup=True), {'looked': False})

    def test_offline_is_silent_at_start_and_said_after_a_click(self):
        owner = host()
        with patch('retrorecomp.updater.check_for_update', side_effect=updater.UpdateConnectionError()), \
                patch.object(online, 'check_base', return_value={'error': 'offline'}):
            start = owner.op_update_look(startup=True)
            self.assertEqual((start['software_known'], start['base_known'], start['error']), (False, False, None))
            self.assertNotIn('last_update_check', owner.saved, 'nothing was read: the next start looks again')
            clicked = owner.op_update_look()
        self.assertTrue(clicked['error'])
        self.assertEqual(owner.lines, [])

    def test_what_a_look_found_is_offered_and_kept_for_the_download(self):
        owner = host()
        base = {'latest': 7, 'installed': 6}
        with patch('retrorecomp.updater.check_for_update', return_value=UPDATE), patch.object(online, 'check_base', return_value=base), \
                patch('retrorecomp.ui_bridge_extras.base_is_newer', return_value=True):
            answer = owner.op_update_look()
        self.assertEqual(answer['software'], {'version': '9.9.9', 'size': 12, 'notes': 'notes', 'page': UPDATE.page})
        self.assertEqual(answer['base'], {'latest': 7})
        self.assertIs(owner.update_found, UPDATE)
        self.assertAlmostEqual(owner.saved['last_update_check'], time.time(), delta=60)


class BetaChannel(unittest.TestCase):
    """Arthur, 8 December 2026: test versions for those who ask, off by default; switched off, none stays installable."""
    BETA = updater.Update('9.9.9-beta.2', 'https://example.invalid/x.exe', 'https://example.invalid/page', 'a' * 64, 12)

    def look(self, owner, found):
        with patch('retrorecomp.updater.check_for_update', side_effect=found) as check, patch.object(online, 'check_base', return_value=None):
            return owner.op_update_look(), check

    def test_the_choice_is_read_at_each_look(self):
        owner = host()
        for saved, asked in (({}, False), ({'beta_channel': True}, True), ({'beta_channel': False}, False)):
            owner.saved = saved
            _, check = self.look(owner, lambda beta: None)
            check.assert_called_once_with(beta=asked)

    def test_a_beta_found_while_the_channel_was_being_turned_off_is_neither_offered_nor_installed(self):
        owner = host(update_found=None)
        owner.saved = {'beta_channel': True}

        def turned_off(beta):
            owner.saved = {'beta_channel': False}
            return self.BETA
        answer, _ = self.look(owner, turned_off)
        self.assertFalse(answer['software_known'])
        self.assertIsNone(answer['software'])
        owner.update_found = self.BETA          # an offer still shown from before
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), patch('retrorecomp.updater.prepare_update') as prepare, \
                self.assertRaises(ValueError):
            owner.op_update_download()
        prepare.assert_not_called()
        self.assertFalse(owner.beta_refused(UPDATE), 'a release is for everybody')

    def test_the_options_forget_the_offer_of_the_channel_left_and_ask_for_a_new_look(self):
        from retrorecomp import ui_bridge_options as options
        owner = host(update_found=self.BETA)
        owner.saved = {'beta_channel': True}
        values = {'passes': '3', 'frames': '3600', 'jobs': '0', 'output': 'C:/Games', 'custom_output': True}
        stored = {'beta_channel': True}
        # the Options save starts from the file as a writer reads it (read_preferences), the page from load_preferences
        with patch.object(options, 'load_preferences', side_effect=lambda: dict(stored)), patch.object(options, 'read_preferences', side_effect=lambda: dict(stored)), \
                patch.object(options, 'update_preferences', side_effect=lambda change: stored.update(change(dict(stored))) or dict(stored)), \
                patch('retrorecomp.cover_settings.save_settings'), patch.object(options, '_apply_cap'):
            self.assertFalse(owner.op_save_options({**values, 'beta_channel': True})['channel_changed'])
            self.assertIs(owner.update_found, self.BETA)
            self.assertTrue(owner.op_save_options(values)['channel_changed'])
            self.assertIsNone(owner.update_found)
            self.assertIs(stored['beta_channel'], False)
        window = (Path(__file__).resolve().parents[1] / 'gui/src/extras_app.rs').read_text(encoding='utf-8')
        body = window[window.index('fn channel_changed'):]
        self.assertIn('self.ui.extras.software = None;', body[:body.index('\n    }\n')])


class Base(unittest.TestCase):
    def test_an_update_of_the_base_says_one_line_and_every_failure_is_a_sentence(self):
        owner = host()
        done = {'version': 9, 'previous': 7, 'downloaded_bytes': 2048, 'source': 'delta', 'error': None}
        owner.update_base_told = lambda: done
        self.assertEqual(owner.op_update_base(), {'version': 9, 'current': False, 'size': owner.byte_size(2048)})
        self.assertEqual(owner.lines, [owner.base_update_line(done)])
        for error in ('offline', 'disk', 'stopped', 'something new'):
            owner.lines.clear()
            owner.update_base_told = lambda error=error: {'error': error}
            text = owner.op_update_base()['error']
            self.assertEqual(owner.lines, [text])
            self.assertTrue(text.startswith(tr('base_update_failed', 'en', error='')[:10]), text)
            self.assertFalse(owner.updating)

        # the progress panel's Cancel: no failure to say, its line in the log
        owner.lines.clear()
        owner.update_base_told = lambda: {'error': 'stopped', 'cancelled': True}
        self.assertEqual(owner.op_update_base(), {'cancelled': True})
        self.assertEqual(owner.lines, [tr('base_update_cancelled', 'en')])

        def raising():
            raise OSError('the disk refuses')
        owner.update_base_told = raising
        self.assertIn('the disk refuses', owner.op_update_base()['error'])
        self.assertFalse(owner.updating)


class Download(unittest.TestCase):
    def test_only_a_packed_converter_with_a_found_update_downloads(self):
        for owner, frozen in ((host(), True), (host(update_found=UPDATE), False)):
            with patch('retrorecomp.ui_bridge_extras.sys.frozen', frozen, create=True), self.assertRaises(ValueError):
                owner.op_update_download()

    def test_closing_during_the_download_starts_no_helper_and_removes_what_came(self):
        owner = host()
        owner.update_found = UPDATE

        def prepare(update, program, stopped, progress=None):
            self.assertEqual(owner.op_update_stop(), {'running': True})
            return Path('job'), 'token'
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), \
                patch('retrorecomp.updater.prepare_update', side_effect=prepare), \
                patch('retrorecomp.updater.discard_update') as discard, patch('retrorecomp.updater.start_update_helper') as start:
            self.assertEqual(owner.op_update_download(), {'started': False, 'cancelled': True})
        start.assert_not_called()
        discard.assert_called_once()
        self.assertFalse(owner.updating)

    def test_the_strips_cross_stops_the_download_silently_and_only_it(self):
        # review of 16 December 2026: the × answered with an error card, and its flag stopped every later base update
        owner = host()
        owner.update_found = UPDATE

        def prepare(update, program, stopped, progress=None):
            owner.op_update_cancel()
            if stopped():
                raise InterruptedError('The download was stopped.')
            return Path('job'), 'token'
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), \
                patch('retrorecomp.updater.prepare_update', side_effect=prepare), patch('retrorecomp.updater.start_update_helper') as start:
            self.assertEqual(owner.op_update_download(), {'started': False, 'cancelled': True}, 'no error: the player asked it')
        start.assert_not_called()
        self.assertFalse(owner.stop_update.is_set(), 'the closing flag, which the base updates obey, is left alone')
        self.assertFalse(owner.base_stop_asked())

    def test_a_download_begun_while_the_window_closes_keeps_the_closing_flag(self):
        # 1.15.2 coherence pass, #10: `stop_update` is the window closing; a download never clears it, so the base's updates and
        # this download both still see it
        owner = host()
        owner.update_found = UPDATE
        owner.stop_update.set()

        def prepare(update, program, stopped, progress=None):
            self.assertTrue(stopped(), 'the window is closing: the download stops at once')
            return Path('job'), 'token'
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), \
                patch('retrorecomp.updater.prepare_update', side_effect=prepare), \
                patch('retrorecomp.updater.discard_update') as discard, patch('retrorecomp.updater.start_update_helper') as start:
            self.assertEqual(owner.op_update_download(), {'started': False, 'cancelled': True})
        start.assert_not_called()
        discard.assert_called_once()
        self.assertTrue(owner.stop_update.is_set())
        self.assertTrue(owner.base_stop_asked())

    def test_a_second_download_removes_the_first_staged_one(self):
        owner = host()
        owner.update_found = UPDATE
        jobs = iter([(Path('job1'), 'one'), (Path('job2'), 'two')])
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), \
                patch('retrorecomp.updater.prepare_update', side_effect=lambda *arguments, **named: next(jobs)), \
                patch('retrorecomp.updater.discard_update') as discard:
            owner.op_update_download()
            owner.op_update_download()
        self.assertEqual([call.args[0] for call in discard.call_args_list], [Path('job1')])
        self.assertEqual(owner.update_ready, (Path('job2'), 'two'))

    def test_a_helper_that_cannot_start_is_said_and_cleans_up(self):
        owner = host()
        owner.update_found = UPDATE
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), \
                patch('retrorecomp.updater.prepare_update', return_value=(Path('job'), 'token')), \
                patch('retrorecomp.updater.discard_update') as discard, \
                patch('retrorecomp.updater.start_update_helper', side_effect=OSError('refused')):
            self.assertEqual(owner.op_update_download(), {'started': False, 'ready': True})
            answer = owner.op_update_restart()
        self.assertFalse(answer['started'])
        self.assertIn('refused', answer['error'])
        discard.assert_called_once()

    def test_the_download_waits_for_the_players_restart_and_later_leaves_nothing(self):
        # the download runs in the toolbar's strip (16 December 2026): the converter is replaced only on the player's word
        owner = host()
        owner.update_found = UPDATE
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), \
                patch('retrorecomp.updater.prepare_update', return_value=(Path('job'), 'token')), \
                patch('retrorecomp.updater.discard_update') as discard, patch('retrorecomp.updater.start_update_helper') as start:
            self.assertEqual(owner.op_update_download(), {'started': False, 'ready': True})
            start.assert_not_called()
            self.assertEqual(owner.op_update_restart(), {'started': True})
            start.assert_called_once_with(Path('job'), 'token')
            self.assertEqual(owner.op_update_restart(), {'started': False}, 'once')
            owner.op_update_download()
            self.assertEqual(owner.op_update_discard(), {})
            discard.assert_called_once()
            self.assertEqual(owner.op_update_restart(), {'started': False})


class Closing(unittest.TestCase):
    def closing(self, **attributes):
        return host(**{'music': None, 'music_stop': threading.Event(), 'firmware_cancel': threading.Event(),
                       'clock_generation': 0, **attributes})

    def test_closing_waits_for_the_update_to_remove_what_it_downloaded(self):
        owner, removed = self.closing(update_found=UPDATE), threading.Event()
        started = threading.Event()

        def prepare(update, program, stopped, progress=None):
            started.set()
            owner.stop_update.wait(30)
            time.sleep(0.2)                       # the step it was at
            return Path('job'), 'token'
        with patch('retrorecomp.ui_bridge_extras.sys.frozen', True, create=True), \
                patch('retrorecomp.updater.prepare_update', side_effect=prepare), \
                patch('retrorecomp.updater.discard_update', side_effect=lambda *_: removed.set()), \
                patch('retrorecomp.updater.start_update_helper') as start:
            worker = threading.Thread(target=owner.op_update_download, daemon=True)
            worker.start()
            self.assertTrue(started.wait(30))
            owner.extras_close()
            self.assertTrue(removed.is_set(), 'the process would have ended with the download still on the disk')
            worker.join(30)
        start.assert_not_called()

    def test_a_worker_that_does_not_answer_holds_the_converter_a_bounded_time(self):
        with patch('retrorecomp.ui_bridge_extras.UPDATE_STOP_WAIT', 0.2):
            began = time.monotonic()
            self.closing(updating=True).extras_close()
        self.assertLess(time.monotonic() - began, 5)


class Words(unittest.TestCase):
    def test_every_language_names_what_is_new(self):
        for code in LANGUAGES:
            software, base = tr('update_news_software', code, version='1.5.5'), tr('update_news_base', code, version='414')
            self.assertIn('1.5.5', software, code)
            self.assertIn('414', base, code)
            self.assertNotEqual(software.replace('1.5.5', ''), base.replace('414', ''), code)

    def test_the_tips_and_the_pause_words_exist_in_the_eight_languages(self):
        view = (Path(__file__).resolve().parents[1] / 'gui/src/view.rs').read_text(encoding='utf-8')
        tips = int(re.search(r'DAILY_TIPS: usize = (\d+);', view).group(1))
        keys = [f'daily_tip_{number}' for number in range(1, tips + 1)]
        for code in LANGUAGES:
            for key in keys:
                self.assertNotEqual(tr(key, code), key, (code, key))
                self.assertLessEqual(len(tr(key, code)), 130, (code, key))        # short: a few lines at the panel's width
            for key in ('daily_tip_next', 'pause_word', 'resume_word', 'paused_word', 'pausing_word', 'tip_pause', 'tip_resume',
                        'paused_log', 'resumed_log'):
                self.assertNotEqual(tr(key, code), key, (code, key))


if __name__ == '__main__':
    unittest.main()
