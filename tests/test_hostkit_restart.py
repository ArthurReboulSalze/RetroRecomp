"""A game that starts itself again (docs/HOST_KIT.md D71): the kit's loop on a fake machine (tools/hostkit_restart_selftest.py, when a C
compiler and the pinned SDL2 build are available), and, with no compiler, that the machines use the shared function and nothing of their
own. No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'native'
spec = importlib.util.spec_from_file_location('hostkit_restart_selftest', ROOT / 'tools' / 'hostkit_restart_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)

# The machines whose session is one per process: the adapter that asks, the main that lets the new run go, and what it must have done first.
MACHINES = {
    'Amiga': ('hostkit/adapters/rrhk_amiga.inc', 'amiga_machine/amiga_player.c', ('player_store_exit();', 'rr_amiga_finish(session);', 'rr_feedback_finish();')),
    'Atari ST': ('hostkit/adapters/rrhk_atarist.inc', 'atarist_machine/atarist_player.c', ('writes_tick(true);', 'player_store_exit();')),
    'Nintendo 64': ('hostkit/adapters/rrhk_n64.inc', 'n64_machine/n64_player.c', ('saves_store();\n        if (frame_log)', 'hints_finish();\n        if (!rrhk')),
    'Neo Geo': ('neogeo_main.c', 'neogeo_main.c', ('int result=execute(argc,argv);',)),
    'PlayStation, PSXRecomp': ('psxr_machine/psxr_main.c', 'psxr_machine/psxr_main.c', ('engine_stop();', 'report();', 'rrhk_close();')),
}


class RestartLoop(unittest.TestCase):
    def test_the_new_run_follows_the_files_and_takes_the_window_s_place(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        found, cases = selftest.run_checks(ROOT / '.build/hostkit-restart-selftest')
        self.assertEqual(found, [])
        self.assertGreaterEqual(len(cases), 14)


class OneFunction(unittest.TestCase):
    def text(self, name):
        return (NATIVE / name).read_text(encoding='utf-8')

    def test_every_machine_that_starts_its_program_again_uses_it(self):
        for machine, (adapter, main, before) in MACHINES.items():
            with self.subTest(machine=machine):
                self.assertIn('rrhk_start_again(', self.text(adapter))
                text = self.text(main)
                go = text.index('rrhk_start_again_now()')
                for step in before:
                    self.assertLess(text.rindex(step, 0, go + 40), go, step)

    def test_no_other_file_starts_a_program_by_itself(self):
        """No third copy: the kit's function and the bundle's launcher."""
        allowed = {'hostkit/shell/rrhk_restart.inc', 'bundle/bundle_launcher.c'}
        starting = {path.relative_to(NATIVE).as_posix() for path in NATIVE.rglob('*') if path.suffix in ('.c', '.cpp', '.h', '.inc')
                    and re.search(r'CreateProcess[AW]\(|ShellExecute(Ex)?[AW]\(|\bexecv?[lpe]*\(\s*"/proc', path.read_text(encoding='utf-8', errors='replace'))}
        self.assertLessEqual(starting, allowed)
        self.assertIn('hostkit/shell/rrhk_restart.inc', starting)

    def test_on_android_the_app_opens_the_game_again(self):
        """A program cannot start itself there: /proc/self/exe is the system's own."""
        kit, play = self.text('hostkit/shell/rrhk_restart.inc'), (ROOT / 'arm64/android/app/src/Play.java').read_text(encoding='utf-8')
        self.assertEqual(kit.count('execv('), 1)
        before = kit[:kit.index('execv(')]
        self.assertGreater(before.rindex('#if defined(__linux__) && !RESTART_BY_APP'), before.rindex('#endif'))
        self.assertIn('rrhk_environment("RR_ANDROID_AGAIN", restart.argument[0] ? restart.argument : "=");', kit)
        self.assertIn('System.getenv("RR_ANDROID_AGAIN")', play)
        self.assertIn('again.equals("=") ? getIntent().getStringArrayExtra("args")', play)


if __name__ == '__main__':
    unittest.main()
