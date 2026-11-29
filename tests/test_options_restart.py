"""Options › « Save and restart Retro-Recomp » without a window: when the button is enabled (gui_common.RESTART_OPTIONS),
the command line that opens the converter again (updater.restart_command), the entry point that waits for the old
process, and the quit path that starts it. Every process start is mocked: nothing is ever relaunched."""
import subprocess
import sys
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import gui, gui_common, gui_options, updater
from retrorecomp.gui_common import INTERFACE_PREFERENCES, RESTART_OPTIONS, restart_needed

ROOT = Path(__file__).resolve().parents[1]


class EnableRule(unittest.TestCase):
    def test_the_theme_is_the_option_that_needs_a_restart(self):
        self.assertIn('theme', RESTART_OPTIONS)
        # Rounded corners apply at once (gui_options.apply_rounded_corners): never a reason to restart.
        self.assertNotIn('rounded_corners', RESTART_OPTIONS)

    def test_every_restart_option_is_a_saved_window_preference(self):
        for name in RESTART_OPTIONS:
            self.assertIn(name, INTERFACE_PREFERENCES)
            self.assertIn(f'{name}=self.{name}.get()', ''.join(
                Path(ROOT, 'retrorecomp/gui_conversion.py').read_text(encoding='utf-8').split()), name)

    def test_enabled_only_once_a_restart_option_changed(self):
        started = {'theme': 'retro'}
        self.assertFalse(restart_needed(started, {'theme': 'retro'}))
        self.assertTrue(restart_needed(started, {'theme': 'daylight'}))
        self.assertFalse(restart_needed(started, {'theme': 'retro', 'rounded_corners': False}))

    def test_a_declared_set_not_a_name_test(self):
        # A later option joins RESTART_OPTIONS; the rule follows it with no other change.
        with patch.object(gui_common, 'RESTART_OPTIONS', ('theme', 'later_option')):
            self.assertTrue(restart_needed({'theme': 'retro', 'later_option': 1}, {'theme': 'retro', 'later_option': 2}))
        source = Path(ROOT, 'retrorecomp/gui_options.py').read_text(encoding='utf-8')
        self.assertNotIn("== 'theme'", source)


class RestartCommand(unittest.TestCase):
    def test_the_packaged_converter_starts_its_own_executable(self):
        exe = Path('C:/Games/Retro-Recomp/Retro-Recomp.exe') if sys.platform == 'win32' else Path('/opt/rr/Retro-Recomp')
        with patch.object(updater.sys, 'frozen', True, create=True), patch.object(updater.sys, 'executable', str(exe)):
            command, folder = updater.restart_command(4321)
        self.assertEqual(command, [str(exe.resolve()), '_restart', '4321'])
        self.assertEqual(folder, exe.resolve().parent)

    def test_a_source_run_starts_python_with_retrorecomp_py(self):
        with patch.object(updater.sys, 'frozen', False, create=True):
            command, folder = updater.restart_command(77)
        self.assertEqual(command, [sys.executable, str(ROOT / 'RetroRecomp.py'), '_restart', '77'])
        self.assertEqual(folder, ROOT)

    def test_start_restart_detaches_like_the_update_helper(self):
        with patch.object(updater.subprocess, 'Popen') as popen, patch.object(updater.os, 'getpid', return_value=99):
            updater.start_restart()
        popen.assert_called_once()
        command = popen.call_args.args[0]
        self.assertEqual(command[-2:], ['_restart', '99'])
        options = popen.call_args.kwargs
        # Its own onefile bundle (not the one this process's bootloader removes), no console, no inherited handles.
        self.assertEqual(options['env']['PYINSTALLER_RESET_ENVIRONMENT'], '1')
        self.assertIs(options['stdin'], subprocess.DEVNULL)
        self.assertTrue(options['close_fds'])
        if sys.platform == 'win32':
            self.assertEqual(options['creationflags'], subprocess.CREATE_NO_WINDOW)

    def test_the_new_process_waits_for_the_old_one_and_never_fails_on_it(self):
        with patch.object(updater, '_wait_for_process') as wait:
            updater.wait_for_restart(1234)
        wait.assert_called_once_with(1234)
        for error in (TimeoutError('slow'), OSError('gone'), ValueError('bad')):
            with patch.object(updater, '_wait_for_process', side_effect=error):
                updater.wait_for_restart(1234)          # the window opens anyway


class EntryPoint(unittest.TestCase):
    def test_restart_waits_then_opens_the_window(self):
        import RetroRecomp
        order = []
        with patch.object(sys, 'argv', ['RetroRecomp.py', '_restart', '555']), \
                patch.object(updater, 'wait_for_restart', side_effect=lambda pid: order.append(('wait', pid))), \
                patch.object(gui, 'launch', side_effect=lambda **values: order.append(('launch', values))):
            self.assertEqual(RetroRecomp.main(), 0)
        self.assertEqual(order, [('wait', 555), ('launch', {})])


class Stub(gui_options.OptionsMixin):
    """The window's parts that save_and_restart and start_restart_process use, without Tk."""
    def __init__(self, theme='daylight'):
        self.started_options = {'theme': 'retro'}
        self.theme = Mock(get=Mock(return_value=theme))
        self.app = Mock()
        self.app.winfo_exists.return_value = True
        self.close_when_idle = self.closing_send = False
        self.closing_send_deadline = None
        self.restart_after_close = False
        self.close_options = Mock(return_value=True)
        self.close = Mock()
        self.language = 'en'

    def tr(self, key, **values):
        return key


class SaveAndRestart(unittest.TestCase):
    def test_nothing_happens_while_no_restart_option_changed(self):
        window = Stub(theme='retro')
        window.save_and_restart()
        window.close_options.assert_not_called()
        window.close.assert_not_called()

    def test_options_that_do_not_save_keep_the_window(self):
        window = Stub()
        window.close_options.return_value = False         # an invalid field: the error shows, Options stay open
        window.save_and_restart()
        window.close.assert_not_called()
        self.assertFalse(window.restart_after_close)

    def test_it_saves_then_quits_through_the_normal_path(self):
        window = Stub()
        calls = []
        window.close_options.side_effect = lambda: calls.append('save') or True
        window.close.side_effect = lambda: (calls.append(('close', window.restart_after_close)),
                                            setattr(window.app.winfo_exists, 'side_effect', tk.TclError('destroyed')))
        window.save_and_restart()
        self.assertEqual(calls, ['save', ('close', True)])
        self.assertTrue(window.restart_after_close)

    def test_a_question_answered_stay_cancels_the_restart(self):
        window = Stub()                                   # close() returns with the window open, nothing left waiting
        window.save_and_restart()
        window.close.assert_called_once_with()
        self.assertFalse(window.restart_after_close)

    def test_a_close_left_waiting_keeps_the_restart(self):
        for flag in ('close_when_idle', 'closing_send', 'closing_send_deadline'):
            with self.subTest(waiting=flag):
                window = Stub()
                window.close.side_effect = lambda window=window, flag=flag: setattr(
                    window, flag, 12.0 if flag == 'closing_send_deadline' else True)
                window.save_and_restart()
                self.assertTrue(window.restart_after_close)

    def test_a_process_that_cannot_start_keeps_the_window(self):
        window = Stub()
        window.restart_after_close = True
        with patch.object(updater, 'start_restart', side_effect=OSError('denied')), \
                patch.object(gui_options.messagebox, 'showerror') as error:
            self.assertFalse(window.start_restart_process())
        error.assert_called_once()
        self.assertFalse(window.restart_after_close)
        with patch.object(updater, 'start_restart') as start:
            self.assertTrue(window.start_restart_process())
        start.assert_called_once_with()


class QuitPath(unittest.TestCase):
    """Application.close starts the new converter just before the window goes, after the preferences are saved."""
    def window(self, restart, started=True):
        order = []
        window = Mock(updating=False, busy=False, closing_checked=True, recovered_batch=None, restart_after_close=restart)
        window.multiplayer_may_close.return_value = True
        window.send_before_closing.return_value = False
        window.preferences.return_value = {}
        window.start_restart_process.side_effect = lambda: order.append('restart') or started
        window.app.destroy.side_effect = lambda: order.append('destroy')
        return window, order

    def test_the_restart_comes_after_the_save_and_before_the_window_goes(self):
        window, order = self.window(restart=True)
        with patch.object(gui, 'save_preferences', side_effect=lambda options: order.append('save')):
            gui.Application.close(window)
        self.assertEqual(order, ['save', 'restart', 'destroy'])

    def test_a_plain_quit_restarts_nothing(self):
        window, order = self.window(restart=False)
        with patch.object(gui, 'save_preferences'):
            gui.Application.close(window)
        self.assertEqual(order, ['destroy'])

    def test_a_failed_start_leaves_the_window_open(self):
        window, order = self.window(restart=True, started=False)
        with patch.object(gui, 'save_preferences'):
            gui.Application.close(window)
        self.assertEqual(order, ['restart'])

    def test_a_running_batch_asks_as_quitting_does(self):
        window, order = self.window(restart=True)
        window.busy = True
        window.closing_after_recompile = False
        window.cancel.is_set.return_value = False
        window.stop.return_value = False                  # « Stop » declined: nothing is cut, nothing restarts
        gui.Application.close(window)
        window.stop.assert_called_once_with()
        self.assertEqual(order, [])


if __name__ == '__main__':
    unittest.main()
