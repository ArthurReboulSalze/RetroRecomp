"""The Atari ST's table of known route stops: keyed by a dump's SHA-256, words about a game and never its bytes, merged into the report's route_warnings."""
import hashlib
import re
import unittest
from pathlib import Path

from retrorecomp import atarist_hatari, atarist_notes


class RouteStopsTests(unittest.TestCase):
    def test_every_key_is_a_sha256_and_every_note_a_sentence_that_names_its_game(self):
        for identity, note in atarist_notes.ROUTE_STOPS.items():
            self.assertRegex(identity, r'^[0-9a-f]{64}$')
            self.assertRegex(note, r'^[A-Z][\w\' -]+: .{40,}')
            self.assertFalse(re.search(r'[^\x20-\x7e]', note), note)   # plain text: it goes in a report and in documents

    def test_a_dump_in_the_table_gets_its_words_and_any_other_nothing(self):
        identity = next(iter(atarist_notes.ROUTE_STOPS))
        words = atarist_notes.route_stops(identity)
        self.assertEqual(len(words), 1)
        self.assertTrue(words[0].startswith('known stop (panel of 13 November 2026): '))
        self.assertEqual(atarist_notes.route_stops('0' * 64), [])
        self.assertEqual(atarist_notes.route_stops(''), [])

    def test_no_note_claims_an_answer_or_a_bypass(self):
        for note in atarist_notes.ROUTE_STOPS.values():
            self.assertNotRegex(note.lower(), r'\b(patch|crack|bypass|skip)ed\b|\bis the answer\b')


class BootResolutionTests(unittest.TestCase):
    def test_every_key_is_a_disk_images_sha256_and_every_value_a_resolution_of_the_st(self):
        for identity, resolution in atarist_notes.BOOT_RESOLUTION.items():
            self.assertRegex(identity, r'^[0-9a-f]{64}$')
            self.assertIn(resolution, ('low', 'med', 'high'))

    def test_only_a_reviewed_disk_gets_one(self):
        identity = next(iter(atarist_notes.BOOT_RESOLUTION))
        self.assertEqual(atarist_notes.boot_resolution(identity), 'med')
        self.assertIsNone(atarist_notes.boot_resolution('0' * 64))


class PadMouseTests(unittest.TestCase):
    def test_every_key_is_a_sha256_and_every_note_names_its_game_and_what_was_seen(self):
        for disk_set, note in atarist_notes.PAD_MOUSE.items():
            self.assertRegex(disk_set, r'^[0-9a-f]{64}$')
            self.assertRegex(note, r'^[A-Z][\w\' ()-]+: .{40,}')

    def test_only_a_reviewed_set_starts_as_the_mouse(self):
        self.assertTrue(atarist_notes.pad_is_mouse(next(iter(atarist_notes.PAD_MOUSE))))
        self.assertFalse(atarist_notes.pad_is_mouse('0' * 64))
        self.assertFalse(atarist_notes.pad_is_mouse(''))

    def test_a_set_is_its_disks_in_order_and_a_single_disk_its_own_image(self):
        first, second = b'first', b'second'
        self.assertEqual(atarist_notes.disk_set_sha256([first]), hashlib.sha256(first).hexdigest())
        self.assertNotEqual(atarist_notes.disk_set_sha256([first, second]), atarist_notes.disk_set_sha256([second, first]))
        self.assertNotEqual(atarist_notes.disk_set_sha256([first, second]), atarist_notes.disk_set_sha256([first]))

    def test_the_conversion_gives_the_default_to_the_game_and_names_it_in_the_report(self):
        source = (Path(atarist_notes.__file__).parent / 'atarist_conversion.py').read_text(encoding='utf-8')
        self.assertIn('mouse_game = pad_is_mouse(disk_set_sha256(', source)
        self.assertIn("'pad_acts_as': {'default': 'mouse' if mouse_game else 'joystick'", source)


class DiskChangeSignalTests(unittest.TestCase):
    def test_the_adapted_fdc_shows_an_eject_after_any_command(self):
        added = [new for name, old, new in atarist_hatari.REPLACEMENTS if name == 'src/fdc.c' and old.strip() == 'DiskControllerByte = FDC.STR;']
        self.assertEqual(len(added), 1)
        self.assertIn('!FDC.StatusTypeI', added[0])
        self.assertIn('Floppy_DriveTransitionUpdateState ( FDC.DriveSelSignal ) == 1', added[0])


if __name__ == '__main__':
    unittest.main()
