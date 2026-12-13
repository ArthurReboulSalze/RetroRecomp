"""A git step of a conversion never waits for a password and gives up on a stalled download (a player's report, 12 December 2026)."""
import subprocess
import unittest
from unittest.mock import patch

from retrorecomp import core


class GitStepTests(unittest.TestCase):
    def step(self, *command):
        seen = {}

        def fake(args, **options):
            seen.update(options)
            return subprocess.CompletedProcess(args, 0, 'ok', '')
        with patch.object(core, 'run_process', fake), patch('retrorecomp.toolchain.reset_incompatible_cache'):
            core.run(list(command))
        return seen

    def test_git_never_prompts_and_a_stalled_download_fails(self):
        environment = self.step('git', 'clone', 'x')['env']
        self.assertEqual(environment['GIT_TERMINAL_PROMPT'], '0')
        self.assertEqual(environment['GIT_HTTP_LOW_SPEED_TIME'], '60')
        self.assertIn('PATH', {name.upper() for name in environment})

    def test_the_players_own_setting_wins(self):
        with patch.dict('os.environ', {'GIT_HTTP_LOW_SPEED_TIME': '300'}):
            self.assertEqual(self.step('C:/Git/bin/git.exe', 'fetch')['env']['GIT_HTTP_LOW_SPEED_TIME'], '300')

    def test_another_step_keeps_its_environment(self):
        self.assertNotIn('env', self.step('cmake', '--build', '.'))


if __name__ == '__main__':
    unittest.main()
