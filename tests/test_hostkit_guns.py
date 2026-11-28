"""Light guns (docs/HOST_KIT.md D37): a pad's stick aims the gun, one gun per player, two mice one gun each. The loop checks of
tools/hostkit_guns_selftest.py (virtual pads, the real Light Phaser module, injected mice) run when a C compiler and the pinned
SDL2 build are available, skipped cleanly otherwise. No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('hostkit_guns_selftest', ROOT / 'tools' / 'hostkit_guns_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)
KIT = ROOT / 'native/hostkit'


def read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


class GunLoopTests(unittest.TestCase):
    def test_the_pad_aims_and_fires_and_two_mice_take_a_gun_each(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        ok, report = selftest.check_cases(selftest.build(ROOT / '.build/hostkit-guns-selftest'))
        self.assertTrue(ok, report['failures'])


class GunSourceTests(unittest.TestCase):
    def test_every_adapter_takes_the_player_and_reads_one_gun(self):
        for path in sorted((KIT / 'adapters').glob('*.c')):
            text = read(path)
            if '.pointer_input' not in text:
                continue
            self.assertIn('static void pointer_input(int player, RrhkPointer p)', text, path.name)
            if path.name == 'rrhk_md.c':
                # Two Konami Justifiers: the second player's aim goes to the second gun.
                self.assertIn('.pointer_players = RR16_GUNS', text)     # guns16.py's one count (review G3)
                self.assertIn('.player = (unsigned char)player', text)
                continue
            if path.name == 'rrhk_snes.c':
                # Two Konami Justifiers on a listed cartridge (guns16.SNES_JUSTIFIER), one gun on every other.
                self.assertIn('.pointer_players = RR16_GUNS', text)
                self.assertIn('.player = (unsigned char)player', text)
                continue
            self.assertRegex(text, r'if \(player(\)| \|\|)', path.name)

    def test_the_stick_threshold_is_one_constant(self):
        self.assertIn('#define RRHK_STICK_THRESHOLD 16000', read(KIT / 'hostkit.h'))
        for name in ('shell/rrhk_input.c', 'adapters/rrhk_computer.inc', 'shell/rrhk_pointer.c'):
            self.assertNotIn('16000', read(KIT / name), name)

    def test_the_mice_are_base_only_and_the_platform_reads_need_no_new_link(self):
        mice = read(KIT / 'shell/rrhk_mice.inc')
        self.assertIn('rrhk_base_read_file()', mice)
        self.assertIn('rr_ini_set(L"Mice", key, wide, rrhk_base_file());', mice)
        self.assertNotIn('RIDEV_NOLEGACY', re.sub(r'/\*.*?\*/', '', mice, flags=re.S))   # SDL keeps its own mouse
        self.assertIn('SDL_SetWindowsMessageHook', mice)
        self.assertIn('dlopen("libXi.so.6"', mice)
        from retrorecomp.game_profiles import is_base_only
        self.assertTrue(is_base_only('Mice', 'gun1'))
        self.assertFalse(is_base_only('NES.Zapper', 'pad_speed'))


class GunReviewTests(unittest.TestCase):
    """The 28 November 2026 review: G1 (the pad plays a game whose gun is an option) and G2 (every source shoots off the screen,
    in the shell, not in two adapters)."""

    def test_the_shot_off_the_screen_is_the_shells(self):
        pointer = read(KIT / 'shell/rrhk_pointer.c')
        self.assertIn('static RrhkPointer off_screen_shot(RrhkPointer in, bool reload)', pointer)
        self.assertEqual(pointer.count('off_screen_shot(in,'), 3)     # the pad, the system mouse, a mouse of its own
        for name in ('rrhk_sms.c', 'rrhk_nes.c', 'rrhk_md.c', 'rrhk_snes.c', 'rrhk_psx.c'):
            code = re.sub(r'/\*.*?\*/', '', read(KIT / 'adapters' / name), flags=re.S)
            self.assertNotIn('|| p.aux', code, name)
        for name in ('rrhk_sms.c', 'rrhk_nes.c'):
            self.assertIn('.pointer_trigger_only = true', read(KIT / 'adapters' / name), name)
        for name in ('rrhk_md.c', 'rrhk_snes.c'):
            self.assertIn('.pointer_trigger_only = RR16_GUN == RR_GUN_JUSTIFIER', read(KIT / 'adapters' / name), name)
        self.assertNotIn('pointer_trigger_only', read(KIT / 'adapters/rrhk_psx.c'))   # its Justifier has an Aux button

    def test_a_game_whose_gun_is_an_option_starts_with_pad_aiming_off(self):
        self.assertIn('rrhk.pointer_speed = machine->pointer_optional ? 0 : 5;', read(KIT / 'shell/rrhk_input.c'))
        self.assertIn('.pointer_optional = RR_NES_ZAPPER_OPTIONAL != 0', read(KIT / 'adapters/rrhk_nes.c'))
        for name in ('rrhk_md.c', 'rrhk_snes.c'):
            self.assertIn('.pointer_optional = RR16_GUN_OPTIONAL != 0', read(KIT / 'adapters' / name), name)

    def test_the_optional_games_are_catalogue_data(self):
        from retrorecomp.nes_catalog import ZAPPER_OPTIONAL, ZAPPER_TITLES, zapper_optional
        self.assertTrue(set(ZAPPER_OPTIONAL) <= set(ZAPPER_TITLES))
        for name in ('Operation Wolf (USA).nes', 'Super Mario Bros. + Duck Hunt (USA).nes', 'Mad City (Japan).nes'):
            self.assertTrue(zapper_optional(name), name)
        for name in ('Duck Hunt (World).nes', "Hogan's Alley (World).nes", 'Unlabelled.nes'):
            self.assertFalse(zapper_optional(name), name)


if __name__ == '__main__':
    unittest.main()
