"""A game nobody sees hears no real pad (retrorecomp/hidden_runs.py; 29 December 2026: a pad played elsewhere closed hidden matches).

No real pad is opened: the presses are those of SDL's virtual pad, and SDL is started with the switches on. The native part runs when
a C compiler and the pinned SDL2 are here, skipped cleanly otherwise."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from retrorecomp import cli_commands
from retrorecomp.hidden_runs import REAL_PADS_OFF

ROOT = Path(__file__).resolve().parents[1]
LIST = 'retrorecomp/hidden_runs.py'
HERE = 'tests/test_hidden_runs.py'
# The tools that start a match of hidden games: no frame count, so their windows have the focus. The name of their environment.
MATCH_TOOLS = {'netplay_game_smoke': 'HIDDEN', 'netplay_lan_acceptance': 'HIDDEN', 'netplay_lockstep_selftest': 'HIDDEN',
               'session_late_join_selftest': 'HIDDEN', 'window_match_check': 'QUIET'}


def sources() -> dict[str, str]:
    """Every Python file of the converter, the tools and the tests: name -> text."""
    return {path.relative_to(ROOT).as_posix(): path.read_text(encoding='utf-8')
            for folder in ('retrorecomp', 'tools', 'tests') for path in sorted((ROOT / folder).rglob('*.py'))}


def strings(text: str) -> set[str]:
    """The strings and the keyword names of a source (`dict(env, SDL_X='0')` writes a switch without quotes)."""
    tree = ast.parse(text)
    return ({node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
            | {node.arg for node in ast.walk(tree) if isinstance(node, ast.keyword) and node.arg})


def loaded(tool: str):
    spec = importlib.util.spec_from_file_location('hidden_runs_' + tool, ROOT / 'tools' / f'{tool}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def hidden_environments() -> dict[str, dict]:
    """The environment of each hidden run that has no frame count, as the code that starts it makes it."""
    found = {tool: dict(getattr(loaded(tool), name)) for tool, name in MATCH_TOOLS.items()}
    found['play --headless'] = cli_commands.play_environment(None, headless=True)[0]
    return found


class OneListTests(unittest.TestCase):
    def test_the_switches_are_written_in_one_place(self):
        copies = {name: sorted(found) for name, text in sources().items() if name not in (LIST, HERE)
                  and any(switch in text for switch in REAL_PADS_OFF) and (found := strings(text) & REAL_PADS_OFF.keys())}
        self.assertEqual(copies, {}, f'take REAL_PADS_OFF from {LIST} instead of writing the switches again')

    def test_a_copy_would_be_found(self):
        for text in ("E = {'SDL_XINPUT_ENABLED': '0'}", "run(env=dict(e, SDL_JOYSTICK_WGI='0'))"):
            self.assertTrue(strings(text) & REAL_PADS_OFF.keys(), text)


class HiddenRunTests(unittest.TestCase):
    def test_a_hidden_run_without_a_frame_count_has_every_switch(self):
        for name, environment in hidden_environments().items():
            with self.subTest(name):
                self.assertIn(environment['SDL_VIDEODRIVER'], ('dummy', 'offscreen'))
                self.assertEqual({key: environment.get(key) for key in REAL_PADS_OFF}, REAL_PADS_OFF)

    def test_every_tool_that_starts_a_match_is_known(self):
        starts = re.compile(r'\b(?:WorkerProcess|SessionGame|room_cli|match_rig)\b')
        found = {Path(name).stem for name, text in sources().items()
                 if name.startswith('tools/') and starts.search(text) and 'SDL_VIDEODRIVER' in text}
        self.assertEqual(found - MATCH_TOOLS.keys(), set(), 'a tool that starts hidden matches: REAL_PADS_OFF in its environment, its name in MATCH_TOOLS')


class HearingTests(unittest.TestCase):
    """The same environments, given to a real SDL program."""

    @classmethod
    def setUpClass(cls):
        from tools.hostkit_capabilities_selftest import ready
        if reason := ready():
            raise unittest.SkipTest(reason)
        from tools.selftest_build import compile_and_run
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        compile_and_run(Path(folder.name), ROOT / 'tests/hidden_pads_harness.c', target='hears', requires_sdl=True,
                        link_libraries=('SDL2::SDL2-static',), arguments=('ways',), log=True)
        from retrorecomp.platforms import build_executable
        cls.program = build_executable(Path(folder.name) / 'build', 'hears')

    def ask(self, mode: str, environment: dict) -> dict:
        base = {name: value for name, value in os.environ.items() if not name.startswith('SDL_')}
        result = subprocess.run([str(self.program), mode], env={**base, **environment}, capture_output=True, text=True, timeout=60,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_the_focus_of_a_shown_window_lets_the_presses_in(self):
        """Why these runs need the switches, and those with a frame count do not to stay deaf."""
        for driver in ('dummy', 'offscreen'):
            environment = {**REAL_PADS_OFF, 'SDL_VIDEODRIVER': driver}
            with self.subTest(driver):
                self.assertEqual(self.ask('shown', environment)['heard'], 1)
                self.assertEqual(self.ask('hidden', environment)['heard'], 0)

    def test_no_way_to_a_real_pad_is_left(self):
        for name, environment in hidden_environments().items():
            environment = {key: value for key, value in environment.items() if key.startswith('SDL_')}
            with self.subTest(name):
                self.assertEqual(self.ask('ways', environment)['open'], [])
                answer = self.ask('shown', environment)
                self.assertEqual((answer['real'], answer['listed']), (0, 0))

    def test_a_missing_switch_is_seen(self):
        for switch in REAL_PADS_OFF:
            if switch != 'SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT':
                environment = {name: value for name, value in REAL_PADS_OFF.items() if name != switch}
                self.assertEqual(self.ask('ways', environment)['open'], [switch])
        # the ignored devices, which SDL's Linux driver asks about; the Windows drivers stay off
        environment = {name: value for name, value in REAL_PADS_OFF.items() if value == '0'}
        if os.name == 'nt':
            self.assertEqual(self.ask('shown', {**environment, 'SDL_VIDEODRIVER': 'dummy'})['listed'], 2)


if __name__ == '__main__':
    unittest.main()
