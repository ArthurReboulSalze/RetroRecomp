"""A game whose every test route is still or black is said so (retrorecomp/route_verdict.py), and one such route names nothing."""
from pathlib import Path
import unittest

from retrorecomp import atarist_notes, route_verdict
from retrorecomp.i18n import log_text, tr
from retrorecomp.languages import LANGUAGES

ROOT = Path(__file__).resolve().parents[1]


def still(last, frames=3600, **extra):
    return {'frames': frames, 'distinct_pictures': 3, 'last_picture_change_frame': last, **extra}


class VerdictTests(unittest.TestCase):
    def test_the_black_game_a_player_received_is_named_with_its_interpreted_share(self):
        # Impact on 1.12.1: 1 non-black picture of 3,600 on both routes, 97 % interpreted; the list form of the Amiga's report.
        report = {'final_checks': [{'reference_match': True}] * 2, 'liveness': [{'route': name, 'frames': 3600, 'nonblack_frames': 1} for name in ('main', 'explore')]}
        self.assertEqual(route_verdict.verdict(report, 96.99), {'kind': 'black', 'routes': 2, 'interpreted_percent': 96.99})
        # The share never names a game by itself, and is left out below half.
        self.assertIsNone(route_verdict.verdict(report, 12)['interpreted_percent'])
        self.assertIsNone(route_verdict.verdict({'liveness': [{'frames': 3600, 'nonblack_frames': 3450}]}, 99.0))

    def test_one_still_route_names_nothing_and_every_route_still_does(self):
        rows = [{'liveness': still(9)}, {'liveness': still(2900)}]
        self.assertIsNone(route_verdict.verdict({'final_checks': rows}))
        self.assertEqual(route_verdict.verdict({'final_checks': [{'liveness': still(9)}, {'liveness': still(359)}]})['kind'], 'still')
        self.assertIsNone(route_verdict.verdict({'final_checks': [{'liveness': still(360)}]}))
        # A dictionary of routes (some machines), and a black route beside a still one: still, the weaker word.
        self.assertEqual(route_verdict.verdict({'liveness': {'a': still(9), 'b': {'frames': 3600, 'nonblack_frames': 10}}})['kind'], 'still')

    def test_a_report_without_figures_or_with_short_routes_says_nothing(self):
        for report in ({}, {'final_checks': None}, {'final_checks': [{'liveness': None}]}, {'liveness': []},
                       {'final_checks': [{'liveness': still(0, frames=5)}]}, {'liveness': [{'frames': 3600, 'distinct_pictures': 2}]}):
            self.assertIsNone(route_verdict.verdict(report), report)

    def test_a_game_that_needs_ataris_tos_is_said_only_when_it_was_built_on_emutos(self):
        # Pharaoh III's "Panic: Bus Error" answers the keys: its routes move to their last frame, and no figure names it.
        identity = '1d04ed8256e85f30930c20cd9f9c4f07a8bf4aa89339cef334d8f14a22e93219'
        report = {'source_identity': identity, 'tos_note': 'EmuTOS is not ...', 'liveness': [still(3600), still(3600)]}
        self.assertEqual(route_verdict.verdict(report), {'kind': 'needs_tos', 'routes': 2, 'interpreted_percent': None})
        self.assertIsNone(route_verdict.verdict({**report, 'tos_note': None}))          # the player's own TOS
        self.assertIsNone(route_verdict.verdict({**report, 'source_identity': '0' * 64}))

    def test_the_dumps_marked_as_needing_ataris_tos_agree_with_the_st_notes(self):
        # Two tables say it (atarist_notes is in the ST's game stamp, this one is in none): neither may move without the other.
        said = {identity for identity, note in atarist_notes.ROUTE_STOPS.items() if 'on EmuTOS' in note and 'TOS 1.04' in note}
        self.assertEqual(len(said), 2)
        self.assertLessEqual(said, route_verdict.NEEDS_ATARI_TOS)
        for identity in route_verdict.NEEDS_ATARI_TOS & set(atarist_notes.ROUTE_STOPS):
            self.assertIn(identity, said, atarist_notes.ROUTE_STOPS[identity])

    def test_the_words_are_in_the_eight_languages_and_the_log_line_is_translated(self):
        for key in ('route_verdict_black', 'route_verdict_still', 'route_verdict_needs_tos'):
            sentence = route_verdict.words({'kind': key[len('route_verdict_'):], 'routes': 2})
            self.assertEqual(sentence, tr(key, 'en', log=2))
            texts = {tr(key, language, log=2) for language in LANGUAGES}
            self.assertEqual(len(texts), len(LANGUAGES))
            for language in LANGUAGES:
                self.assertEqual(log_text(f'Impact: {sentence}', language), f'Impact: {tr(key, language, log=2)}')
        for key in ('created_look', 'route_verdict_interpreted'):
            self.assertEqual(len({tr(key, language, percent=97) for language in LANGUAGES}), len(LANGUAGES))

    def test_the_batch_is_the_one_place_and_the_window_shows_it(self):
        batch = (ROOT / 'retrorecomp/batch.py').read_text(encoding='utf-8')
        self.assertIn("route_verdict.verdict(report, fallback_summary(report, lenient=True)['interpreter_percent'])", batch)
        self.assertIn("'created_look'", (ROOT / 'retrorecomp/queue_import.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
