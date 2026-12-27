"""Every machine says whether a game of it may take a light gun, and by which list (docs/HOST_KIT.md D46). The gun page, its reticle, its pad aim
and the border of a camera gun exist only in a game whose adapter declares a gun; a new machine must answer here."""
from pathlib import Path
import re
import unittest

from retrorecomp.systems import ALL_PROFILES

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = ROOT / 'native/hostkit/adapters'

# machine -> (the converter file that decides it per game, a name in it), or None: no gun
GUNS = {
    'sms': ('retrorecomp/gun_rows.py', 'LIGHT_PHASER'), 'nes': ('retrorecomp/nes_catalog.py', 'ZAPPER'),
    'md': ('retrorecomp/gun_rows.py', 'CARTRIDGES'), 'snes': ('retrorecomp/gun_rows.py', 'CARTRIDGES'), 'psx': ('retrorecomp/gun_rows.py', 'PSX_GUNS'),
    'xboard': ('retrorecomp/sega_cabinets.py', 'lightgun_x'), 'yboard': ('retrorecomp/sega_cabinets.py', 'lightgun_x'),
    'sys32': ('retrorecomp/sys32_machine.py', 'ad_stick'), 'sys18': ('retrorecomp/sys18_board.py', 'guns'),       # Laser Ghost
    'megacd': ('retrorecomp/gun_rows.py', 'MEGACD'),      # the serial of the disc's header
}
NO_GUN = {
    'gg', 'gb', 'gbc', 'gba', 'ng', 'cps1', 'cps2', 'pce', 'pcecd', 'n64', 'sg1000', 'coleco', 'msx', 'msx2', 'msx2plus', 'zxs', 'cpc', 'amiga',
    'a1200', 'atarist', 'x68', 'scummvm', 'sys16', 'sys24', 'konami', 'gx400', 'mitchell', 'cdi',
    's32x',
    # The Sega Saturn: no gun yet, its engine reads no Virtua Gun; retrorecomp/saturn_guns.py keeps the list of the gun
    # games for the day it does (then back in GUNS, with the adapter's gun page).
    'saturn',
    # The Amiga CD32 and the Commodore CDTV (experimental): no game with a gun was tried, so none is offered.
    'cd32',
    'cdtv',
    # The Commodore 64 (in development): no gun is offered yet. Some of its games take a light pen or a gun (the joystick port reads it),
    # and none of them is read yet; they play with the joystick or the keyboard, or not at all.
    'c64',
}


class GunDeclarationTests(unittest.TestCase):
    def test_every_machine_answers(self):
        machines = {profile.id for profile in ALL_PROFILES}
        self.assertFalse(set(GUNS) & NO_GUN)
        self.assertEqual(machines, set(GUNS) | NO_GUN, 'a new machine says here whether its games take a light gun, and by which list')

    def test_the_lists_exist(self):
        for machine, (path, name) in GUNS.items():
            self.assertIn(name.lower(), (ROOT / path).read_text(encoding='utf-8').lower(), machine)

    def test_a_gun_page_comes_only_with_a_gun_and_a_gun_with_its_page(self):
        by_adapter = {}
        for profile in ALL_PROFILES:
            if profile.host_adapter:
                by_adapter.setdefault(Path(profile.host_adapter).name, set()).add(profile.id)
        for path in sorted(ADAPTERS.iterdir()):
            text = path.read_text(encoding='utf-8')
            pointer = re.search(r'\.pointer = ([^,]+(?:\?[^,]+)?),', text)
            page = 'rrhk_pointer_page' in text
            declares = bool(pointer) and pointer.group(1).strip() != 'RRHK_POINTER_NONE'
            self.assertEqual(declares, page, path.name)
            guns = by_adapter.get(path.name, set()) & set(GUNS)
            if path.name in by_adapter:
                self.assertEqual(page, bool(guns), path.name)
            if page:      # never for every game of the machine: a condition of the game decides both
                self.assertRegex(text, r'\.page = [^,]*\?[^,]*(rrhk_pointer_page|&page)', path.name)
                self.assertRegex(pointer.group(1), r'RR16_GUN|\?', path.name)          # RR16_GUN: 0 for a game without one (retro_gun_game.h)


if __name__ == '__main__':
    unittest.main()
