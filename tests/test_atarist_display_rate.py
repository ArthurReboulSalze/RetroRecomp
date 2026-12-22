"""The Atari ST's pace follows the machine's own picture rate (1.15.7): what the adapter does, and the judgement of tools/atarist_display_rate_check.py on made-up runs.

The check itself builds the player and runs it against a stand-in screen, a few seconds once the core is built: here only when a current build of the core already exists in the
workspace and a compiler is available, as tests/test_atarist_hardware.py."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))


def tool():
    spec = importlib.util.spec_from_file_location('atarist_display_rate_check', ROOT / 'tools' / 'atarist_display_rate_check.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = tool()


def core_is_current() -> bool:
    from retrorecomp import atarist_hatari
    try:
        ready = json.loads((check.hardware.HATARI / 'ready.json').read_text(encoding='utf-8'))
        return ready.get('adaptation') == atarist_hatari.adaptation_digest() and (check.hardware.HATARI / 'build' / 'src' / 'libretro-hatari.a').exists()
    except (OSError, ValueError):
        return False


def run_log(machine_hz: int, frames_per_second: float, seconds: int, locked: bool) -> dict:
    """The events of a game at one rate: 882 or 735 samples a frame into a device that plays 44,100 a second, a flash every second."""
    samples = 882 if machine_hz == 50 else 735
    lines, waiting = [f'V 0 {int(locked)}'], 1300.0
    for frame in range(round(seconds * frames_per_second)):
        time = frame / frames_per_second
        flash = frame % round(frames_per_second) == 20
        if flash:
            lines.append(f'W {round(time * 1e6)}')
        lines.append(f'Q {round(time * 1e6)} {round(waiting)} {samples} {100 if flash else -1}')
        waiting = max(0.0, waiting + samples - check.AUDIO_RATE / frames_per_second)
    return check.read_log('\n'.join(lines))


class JudgementTests(unittest.TestCase):
    def test_a_50_hz_game_at_its_own_rate_passes(self):
        result = check.measure(run_log(50, 50.0, 30, False))
        self.assertEqual(check.problems('50', 59.95, [50], result), [])
        self.assertLess(result['tone_after_white_ms_largest'], 60)

    def test_a_50_hz_game_locked_to_a_60_hz_screen_fails_on_its_lock_its_speed_its_queue_and_its_sound(self):
        result = check.measure(run_log(50, 59.95, 30, True))
        self.assertGreater(result['queue_ms_last'], 5000)          # 0.2 s more every second
        self.assertGreater(result['tone_after_white_ms_last'], 5000)
        found = check.problems('50', 59.95, [50], result)
        self.assertEqual(len(found), 4, found)

    def test_a_60_hz_game_is_to_be_locked_and_a_50_hz_one_too_on_a_50_hz_screen(self):
        self.assertEqual(check.problems('60', 59.95, [60], check.measure(run_log(60, 59.95, 30, True))), [])
        self.assertTrue(check.problems('60', 59.95, [60], check.measure(run_log(60, 59.95, 30, False))))
        self.assertEqual(check.problems('50', 50.0, [50], check.measure(run_log(50, 50.0, 30, True))), [])

    def test_a_run_whose_rate_never_changed_is_not_taken_for_one_that_switched(self):
        self.assertTrue(check.problems('switching', 59.95, [50, 60, 50], check.measure(run_log(50, 50.0, 30, False))))

    def test_the_program_assembles_for_every_pair_of_rates(self):
        for parts in ([(50, 1000)], [(60, 1000)], [(50, 8), (60, 8), (50, 1000)]):
            self.assertGreater(len(check.flash_program(parts)), 2540)


class AdapterTests(unittest.TestCase):
    TEXT = (ROOT / 'native' / 'hostkit' / 'adapters' / 'rrhk_atarist.inc').read_text(encoding='utf-8')

    def test_the_rate_is_followed_after_each_live_frame_and_not_read_before_the_first(self):
        frame = self.TEXT[self.TEXT.index('static bool s_run_frame('):]
        frame = frame[:frame.index('\n}\n')]
        self.assertIn('if (!rrhk_session_silent()) s_follow_rate();', frame)
        self.assertLess(frame.index('rr_st_frame(session)'), frame.index('s_follow_rate()'))
        opened = self.TEXT[self.TEXT.index('static int player_run_windowed('):]
        self.assertNotIn('rr_st_refresh_rate', opened)      # Hatari is still at the 60 Hz of its reset there

    def test_the_rate_is_taken_once_it_has_held(self):
        follow = self.TEXT[self.TEXT.index('static void s_follow_rate(void)'):]
        follow = follow[:follow.index('\n}\n')]
        self.assertIn('sa.rate_held = rate == sa.rate ? sa.rate_held + 1 : 1;', follow)
        self.assertIn('sa.rate_held == S_RATE_HELD', follow)


class PlayerTests(unittest.TestCase):
    @unittest.skipUnless(core_is_current(), 'no current build of the adapted Hatari core (python -B tools/atarist_display_rate_check.py builds it)')
    def test_the_player_keeps_the_machines_rate_and_its_sound_with_the_picture(self):
        try:
            check.build_player(ROOT / 'native')
        except Exception as error:      # no compiler: not a failure of the repository
            self.skipTest(f'the player cannot be built here: {error}')
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = check.main([])
        self.assertEqual(code, 0, said.getvalue())


if __name__ == '__main__':
    unittest.main()
