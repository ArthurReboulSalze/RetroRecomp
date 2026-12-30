"""Sega Saturn: the discs with a preparation route of their own (saturn_routes.py): what an entry may hold, that it reaches the title and every check run,
and that every other disc keeps the common route to the letter."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import saturn, saturn_build, saturn_conversion, saturn_routes, saturn_title
from tests.test_saturn_disc import header, write_disc

# The common route as the discs of 29 December 2026 were converted with it. A change of it asks for every game again: it is written here on purpose.
COMMON = '309b85fce921d1237750b0528c67d1187da7323b5ecd90cbb04fa99102b4b6dc'


class Built(Exception):
    pass


class SaturnRoutesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_an_entry_is_what_the_runner_takes(self):
        for key, route in saturn_routes.ROUTES.items():
            with self.subTest(route.game):
                self.assertRegex(key, r'^[0-9a-f]{64}$')
                self.assertTrue(route.why)
                self.assertTrue(0 < len(route.pulses) <= saturn_title.PADS_MAX)
                self.assertTrue(all(first + fields <= after for (first, fields, _), (after, _, _) in zip(route.pulses, route.pulses[1:])))
                self.assertLessEqual(sum(route.pulses[-1][:2]), saturn_title.PREPARE_FRAMES)
                self.assertTrue(all(fields > 0 and mask and not mask & ~0xFFF8 for _, fields, mask in route.pulses))
                self.assertNotEqual(saturn_routes.pads(route), saturn_title.play_route())

    def test_every_other_disc_keeps_the_common_route_to_the_letter(self):
        self.assertIsNone(saturn_routes.own_route(b'another program'))
        self.assertEqual(saturn_routes.pads(None), saturn_title.play_route())
        self.assertEqual(hashlib.sha256(' '.join(saturn_title.play_route()).encode()).hexdigest(), COMMON)
        identity = saturn.read_input(write_disc(self.root, 'disc', header())).identity
        self.assertEqual(json.dumps(saturn_title.manifest(identity, pads=saturn_routes.pads(None))), json.dumps(saturn_title.manifest(identity)))

    def _asked(self, own: bool) -> dict:
        """What a conversion of an authored disc hands the build, with or without an entry for its first program."""
        disc, seen, said = write_disc(self.root, 'disc', header()), {}, []

        def build(*_args, **asked):
            seen.update(asked)
            raise Built

        held: dict = {}
        saturn_conversion.program_files(saturn.read_input(disc), self.root, held)
        entry = saturn_routes.OwnRoute('authored', 'its menu wants another button', ((100, 10, saturn_title.A), (200, 20, saturn_title.UP | saturn_title.B)))
        table = {hashlib.sha256(held['first']).hexdigest(): entry} if own else {}
        with mock.patch.object(saturn_routes, 'ROUTES', table), mock.patch.object(saturn_build, 'build', build), \
                mock.patch.object(saturn_conversion.bios_check, 'find', return_value=(self.root / 'bios.bin', 'a BIOS', '0' * 64)):
            with self.assertRaises(Built):
                saturn_conversion.convert(disc, saturn_bios=self.root, output=self.root / 'out', work=self.root / 'work', emit=said.append)
        return {**seen, 'said': [line for line in said if 'route of its own' in line]}

    def test_a_conversion_hands_the_build_the_route_of_its_disc(self):
        own, common = self._asked(True), self._asked(False)
        self.assertEqual(own['pads'], ['100:10:0400', '200:20:1100'])
        self.assertEqual(len(own['said']), 1)
        self.assertEqual((common['pads'], common['said']), (saturn_title.play_route(), []))

    def test_the_title_and_the_check_runs_press_what_they_are_given(self):
        identity = saturn.read_input(write_disc(self.root, 'disc', header())).identity
        given, common = ['100:10:0400'], saturn_title.play_route()
        for asked, pressed in ((given, given), (None, common)):
            with self.subTest(pressed[0]):
                title = saturn_build.write_title(self.root / 'project', identity, Path('C:/engine'), pads=asked)
                self.assertEqual(json.loads((title / 'title.json').read_text(encoding='utf-8'))['prepare']['pad'], pressed)
                with mock.patch('subprocess.run', side_effect=Built) as run, self.assertRaises(Built):
                    saturn_build.probe(Path('game'), Path('bios'), Path('cue'), 6400, log=self.root / 'check.log', pads=asked)
                command = run.call_args[0][0]
                self.assertEqual([value for option, value in zip(command, command[1:]) if option == '--pad'], pressed)


if __name__ == '__main__':
    unittest.main()
