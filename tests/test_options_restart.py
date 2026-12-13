"""Options › « Save and restart Retro-Recomp » without a window: when the button is enabled (gui_common.RESTART_OPTIONS),
the command line that opens the converter again (updater.restart_command), the entry point that waits for the old
process, and the quit path that starts it. Every process start is mocked: nothing is ever relaunched."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import gui_common, updater
from retrorecomp.gui_common import INTERFACE_PREFERENCES, RESTART_OPTIONS, restart_needed

ROOT = Path(__file__).resolve().parents[1]



class EnableRule(unittest.TestCase):
    def test_the_theme_is_the_option_that_needs_a_restart(self):
        self.assertIn('theme', RESTART_OPTIONS)
        # Rounded corners apply at once (gui_options.apply_rounded_corners): never a reason to restart.
        self.assertNotIn('rounded_corners', RESTART_OPTIONS)


    def test_enabled_only_once_a_restart_option_changed(self):
        started = {'theme': 'retro'}
        self.assertFalse(restart_needed(started, {'theme': 'retro'}))
        self.assertTrue(restart_needed(started, {'theme': 'daylight'}))
        self.assertFalse(restart_needed(started, {'theme': 'retro', 'rounded_corners': False}))

    def test_every_restart_option_is_a_saved_window_preference(self):
        for name in RESTART_OPTIONS:
            self.assertIn(name, INTERFACE_PREFERENCES)

    def test_a_declared_set_not_a_name_test(self):
        # A later option joins RESTART_OPTIONS; the rule follows it with no other change.
        with patch.object(gui_common, 'RESTART_OPTIONS', ('theme', 'later_option')):
            self.assertTrue(restart_needed({'theme': 'retro', 'later_option': 1}, {'theme': 'retro', 'later_option': 2}))
        source = Path(ROOT, 'retrorecomp/ui_bridge_options.py').read_text(encoding='utf-8')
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

if __name__ == '__main__':
    unittest.main()
