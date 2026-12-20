"""The documented machines that need the player's original to reconvert or update a game are those the code has
(rom_from_export.supports, and the sets with a key file, romset_from_export.keyed): docs/FAQ.md and docs/UPGRADES.md each mark their table. A
new machine, or one the take-back newly covers, changes both. No ROM is needed."""
from pathlib import Path
import re
import unittest

from retrorecomp import rom_from_export, romset_from_export
from retrorecomp.systems import ALL_PROFILES

ROOT = Path(__file__).resolve().parents[1]
PAGES = ('docs/FAQ.md', 'docs/UPGRADES.md')
BLOCK = re.compile(r'<!-- needs-original -->\n(.*?)<!-- /needs-original -->', re.DOTALL)


def documented(page: str) -> list:
    """The names in the first column of the page's marked table, each row naming one machine or several with commas."""
    blocks = BLOCK.findall((ROOT / page).read_text(encoding='utf-8'))
    assert len(blocks) == 1, f'{page}: one <!-- needs-original --> table is expected, {len(blocks)} found'
    rows = [line.split('|')[1].strip() for line in blocks[0].splitlines() if line.startswith('|')]
    return [name.strip() for row in rows[2:] for name in row.split(',')]      # after the header and its rule


class NeedsOriginalTests(unittest.TestCase):
    def test_how_many_sets_carry_a_key_is_the_number_documented(self):
        text = ' '.join((ROOT / 'docs/UPGRADES.md').read_text(encoding='utf-8').split())
        for system, name in (('cps2', 'CPS-2'), ('sys16', 'System 16'), ('sys18', 'System 18'), ('sys24', 'System 24'), ('xboard', 'X Board')):
            module = romset_from_export.catalogue(system)
            sets = [game for game in module.games() if module.supported(game)]
            with self.subTest(name):
                self.assertRegex(text, rf'{sum(map(bool, map(romset_from_export.key_files, sets)))} (sets )?of {len(sets)} on the {name}')

    def test_the_documented_machines_are_those_the_take_back_does_not_cover(self):
        # A machine still experimental is offered in no installation: the public pages do not name it.
        needed = sorted(profile.name for profile in ALL_PROFILES
                        if profile.status == 'supported' and (not rom_from_export.supports(profile.id) or profile.id in romset_from_export.UNDO
                                                              and romset_from_export.keyed(profile.id)))
        for page in PAGES:
            with self.subTest(page=page):
                self.assertEqual(sorted(documented(page)), needed)


if __name__ == '__main__':
    unittest.main()
