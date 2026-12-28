import json
from pathlib import Path
import random
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from retrorecomp.credits_music import TRACKS, MusicSession, MusicPlayer, choose_track
from retrorecomp.compilation_inputs import INTERFACE_MODULES


def run_frames(governor, fps, seconds, start=0.):
    """Feed evenly spaced frames; return the stages seen and the end time."""
    stages, now = [], start
    for _ in range(int(seconds*fps)):
        now += 1/fps
        stages.append(governor.frame(now))
    return stages, now


class CreditsTests(unittest.TestCase):


    def test_random_choice_never_repeats_and_reaches_all_tracks(self):
        last = None
        seen = set()
        rng = random.Random(33)
        for _ in range(500):
            current = choose_track(last, rng)
            self.assertNotEqual(current, last)
            seen.add(current)
            last = current
        self.assertEqual(seen, set(TRACKS))

    def test_choice_and_mute_survive_a_new_application(self):
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.credits_music.MusicPlayer'):
            path = Path(folder)/'datas/credits.json'
            previous = None
            for _ in range(20):
                session = MusicSession(path)
                session.open()
                self.assertNotEqual(session.previous, previous)
                session.set_muted(True)
                previous = session.previous
            self.assertEqual(session.effects, 'full')
            session.set_effects('light')
            session = MusicSession(path)
            self.assertTrue(session.muted)
            self.assertEqual(session.previous, previous)
            self.assertEqual(session.effects, 'light')
            self.assertLess(path.stat().st_size, 200)

    def test_invalid_saved_state_is_nonfatal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'state.json'
            for state in ('{bad', '[]', 'null', '{"muted": "yes"}', '{"effects": 3}'):
                path.write_text(state)
                self.assertFalse(MusicSession(path).muted)
                self.assertEqual(MusicSession(path).effects, 'full')


    def test_missing_player_does_not_leave_a_thread_or_crash_ui(self):
        with patch('retrorecomp.credits_music.Decoder', side_effect=OSError('no device')):
            player = MusicPlayer(TRACKS[0])
            player.thread.join(3)
            self.assertFalse(player.thread.is_alive())
            self.assertEqual(player.status, 'unavailable')
            player.close()

    def test_close_while_loading_never_starts_late_audio(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        class SlowDecoder:
            def __init__(self, data):
                entered.set()
                release.wait(3)
            def start(self): calls.append('start')
            def close(self): calls.append('close')

        with patch('retrorecomp.credits_music.Decoder', SlowDecoder):
            player = MusicPlayer(TRACKS[0])
            self.assertTrue(entered.wait(2))
            player.close()
            release.set()
            player.thread.join(3)
            self.assertFalse(player.thread.is_alive())
            self.assertEqual(calls, ['close'])

    def test_player_shutdown_is_serialized_on_rapid_reopen(self):
        opened = []
        active = []

        class FakeDecoder:
            def __init__(self, data): pass
            def start(self):
                active.append(self)
                opened.append(len(active))
            def mute(self, value): pass
            def info(self): return (0,)*10
            def close(self):
                time.sleep(.03)
                if self in active: active.remove(self)

        with patch('retrorecomp.credits_music.Decoder', FakeDecoder):
            first = MusicPlayer(TRACKS[0])
            limit = time.monotonic()+2
            while first.status != 'playing' and time.monotonic()<limit: time.sleep(.01)
            self.assertEqual(first.status, 'playing')
            first.close()
            second = MusicPlayer(TRACKS[1])
            limit = time.monotonic()+2
            while second.status != 'playing' and time.monotonic()<limit: time.sleep(.01)
            second.close()
            first.thread.join(3); second.thread.join(3)
        self.assertEqual(opened, [1, 1])
        self.assertFalse(active)

    def test_converter_ui_does_not_invalidate_game_profiles(self):
        self.assertTrue({'credits_music','ui_bridge_extras'} <= INTERFACE_MODULES)


class Projects(unittest.TestCase):
    def test_the_boxes_name_what_the_machines_of_1_15_0_and_1_15_2_are_built_on_in_every_language(self):
        import re
        from retrorecomp.i18n import LANGUAGES, tr
        from retrorecomp.upstreams import MACHINE_UPSTREAMS
        source = (Path(__file__).resolve().parents[1] / 'gui/src/credits.rs').read_text(encoding='utf-8')
        named = {name for name, _, _ in re.findall(r'\("([^"]+/[^"]+)", "(https://[^"]+)", "(credits_[a-z0-9_]+)"\)', source)}
        for system in ('cdi', 'megacd', 's32x', 'sys16', 'sys18', 'sys24', 'sys32', 'xboard', 'yboard', 'konami', 'gx400', 'mitchell', 'c64', 'amiga', 'a1200', 'cd32', 'cdtv', 'saturn'):
            self.assertEqual({upstream.repo for upstream in MACHINE_UPSTREAMS[system]} - named, set(), system)
        for role in set(re.findall(r'"(credits_[a-z0-9_]+)"\),', source)):
            for language in LANGUAGES:
                self.assertTrue(tr(role, language).strip(), (role, language))


