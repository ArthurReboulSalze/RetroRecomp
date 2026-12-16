"""The Commodore 64's routes: the same game plays the same script, inside what the player's event file accepts. No ROM."""
import unittest

from retrorecomp import c64_routes
from retrorecomp.c64_conversion import play_frames, routes_of

GAME = 'ab' * 32


class RouteTest(unittest.TestCase):
    def test_a_route_is_the_games_own_and_always_the_same(self):
        one = c64_routes.route(GAME, 'main', 900, 7000)
        self.assertEqual(one, c64_routes.route(GAME, 'main', 900, 7000))
        self.assertNotEqual(one, c64_routes.route('cd' * 32, 'main', 900, 7000))
        self.assertNotEqual(one, c64_routes.route(GAME, 'explore', 900, 7000))

    def test_nothing_is_pressed_before_the_program_runs_and_everything_fits(self):
        for name, frames in (('main', 8000), ('explore', 8000), ('long-1', 20000)):
            events = c64_routes.route(GAME, name, 2000, frames)
            with self.subTest(route=name):
                self.assertGreaterEqual(events[0][0], 2000 + c64_routes.ANSWERS_FROM)
                self.assertLess(len(events), 4096)                       # c64_player.c, MAX_EVENTS
                for begin, end, kind, code in events:
                    self.assertTrue(begin < end <= frames)
                    self.assertTrue(0 < code < 32 if kind in ('joy', 'joy1') else kind == 'key' and 0 <= code < 65)
                self.assertEqual(len(events), c64_routes.script(events).count('\n'))

    def test_the_intro_the_trainer_and_the_title_are_answered_before_play(self):
        events = c64_routes.route(GAME, 'main', 0, 9000)
        first = [(kind, code) for _, _, kind, code in events[:len(c64_routes.ANSWERS)]]
        self.assertEqual(first, list(c64_routes.ANSWERS))
        self.assertIn(('key', c64_routes.SPACE), first)
        self.assertIn(('key', c64_routes.STOP), first)
        self.assertIn(('key', c64_routes.N), first)
        self.assertIn(('joy', c64_routes.FIRE), first)

    def test_a_route_is_long_enough_to_get_past_the_questions(self):
        answered = c64_routes.ANSWERS_FROM + len(c64_routes.ANSWERS) * c64_routes.ANSWER_ROUNDS * c64_routes.ANSWER_EVERY
        for asked in (None, 600, 1800):                                  # the command line's own default is too short for this machine
            self.assertGreater(play_frames(asked), answered + 2000)
        self.assertEqual(play_frames(12000), 12000)
        self.assertLessEqual(play_frames(10 ** 9), 30000)

    def test_the_routes_of_a_scan_level(self):
        self.assertEqual(routes_of(1000, 6000, 'quick'), [('main', 7000)])
        self.assertEqual([name for name, _ in routes_of(1000, 6000, 'standard')][:2], ['main', 'explore'])
        self.assertGreater(len(routes_of(1000, 6000, 'extended')), 2)


if __name__ == '__main__':
    unittest.main()
