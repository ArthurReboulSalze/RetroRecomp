"""The console menu of the window: every machine has a short, unique label that fits the closed field whole,
and the drop-down list is as wide as its longest entry. Labels are interface data: no stamp moves."""
import unittest
from unittest.mock import Mock

from retrorecomp import stamp_inputs
from retrorecomp.console_menu import (FIELD_CHARACTERS, LIST_PADDING, MENU_LABELS, field_characters,
                                      menu_label, popdown_extra, profile_for_label)
from retrorecomp.gui_common import PROFILES
from retrorecomp.i18n import tr
from retrorecomp.languages import LANGUAGES, LANGUAGE_NAMES
from retrorecomp.systems import ALL_PROFILES


def entries(language='en'):
    return [tr('automatic', language), *(menu_label(profile) for profile in PROFILES)]


class MenuLabels(unittest.TestCase):
    def test_every_label_is_unique_and_the_two_amigas_differ(self):
        labels = [menu_label(profile) for profile in PROFILES]
        self.assertEqual(len(labels), len(set(labels)))
        for language in LANGUAGES:
            self.assertEqual(len(entries(language)), len(set(entries(language))))
        by_id = {profile.id: menu_label(profile) for profile in PROFILES}
        self.assertEqual((by_id['amiga'], by_id['a1200']), ('Amiga 500', 'Amiga 1200'))
        self.assertNotIn('Commodore', ' '.join(label for profile, label in zip(PROFILES, labels) if profile.id != 'c64'))    # the Amigas are short; the 64 is « Commodore 64 »

    def test_labels_are_data_keyed_by_real_profile_ids(self):
        self.assertLessEqual(set(MENU_LABELS), {profile.id for profile in ALL_PROFILES})
        for profile in PROFILES:
            self.assertEqual(profile_for_label(PROFILES, menu_label(profile)), profile)
        self.assertIsNone(profile_for_label(PROFILES, tr('automatic')))

    def test_the_full_names_are_unchanged(self):
        names = {profile.id: profile.name for profile in ALL_PROFILES}
        self.assertEqual(names['amiga'], 'Commodore Amiga')
        self.assertEqual(names['a1200'], 'Commodore Amiga 1200')
        self.assertEqual(names['pce'], 'PC Engine / TurboGrafx-16')

    def test_the_menu_moves_no_stamp(self):
        self.assertIn('console_menu', stamp_inputs.INTERFACE_MODULES)


if __name__ == '__main__':
    unittest.main()
