"""Wheels and pedals (docs/HOST_KIT.md D40). The loop checks of tools/hostkit_wheel_selftest.py (virtual wheels, pads and pedals) run
when a C compiler and the pinned SDL2 build are available, skipped cleanly otherwise. No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'native/hostkit'
spec = importlib.util.spec_from_file_location('hostkit_wheel_selftest', ROOT / 'tools' / 'hostkit_wheel_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


def read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


class WheelLoopTests(unittest.TestCase):
    def test_a_wheel_is_learned_and_drives_digital_pads_sticks_and_pedals(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        ok, report = selftest.check_cases(selftest.build(ROOT / '.build/hostkit-wheel-selftest'))
        self.assertTrue(ok, report['failures'])


class WheelSourceTests(unittest.TestCase):
    def test_the_set_up_belongs_to_this_pc(self):
        """A profile of one game never holds a wheel (D36): the device and its axes are this PC's."""
        from retrorecomp.game_profiles import is_base_only
        self.assertTrue(is_base_only('Wheel.ff000000333300000100000000007601', 'steer'))
        self.assertFalse(is_base_only('PlayStation.Wheel', 'accelerator'))       # which button a pedal presses is the game's
        wheel = read(KIT / 'shell/rrhk_wheel.inc')
        self.assertNotIn('rr_ini_set(sec, wheel_role_key[r], wide, rrhk.ini_file)', wheel)
        self.assertIn('rr_ini_set(sec, wheel_role_key[r], wide, base_file)', wheel)

    def test_nothing_of_it_runs_without_a_set_up(self):
        wheel = read(KIT / 'shell/rrhk_wheel.inc')
        self.assertIn('return p >= 0 && p < RRHK_MAX_PLAYERS && wheels[p].on &&', wheel)
        self.assertIn('if (wheel_known(guid)) wheel_map(i);', wheel)             # a mapping only for a device that was set up
        self.assertIn('if (!learn.step) return false;', wheel)

    def test_the_machines_that_declare_it(self):
        """A DualShock in digital mode reads no stick; a cabinet with pedals has a word for each."""
        self.assertIn('.digital_pad = digital_pad', read(KIT / 'adapters/rrhk_psx.c'))
        declaring = {path.name for path in (KIT / 'adapters').iterdir() if '.digital_pad =' in read(path)}
        self.assertEqual(declaring, {'rrhk_psx.c'})
        self.assertIn('.pedals = arcade_has_pedals()', read(KIT / 'adapters/rrhk_arcade.c'))
        self.assertNotIn('script_axes', read(KIT / 'adapters/rrhk_arcade.c'))      # the kit makes the words (2 December 2026)

    def test_the_tile_shows_only_where_a_wheel_drives(self):
        """D46: no machine has the « Wheel and pedals » tile unless its adapter says so."""
        declared = {}
        for path in (KIT / 'adapters').iterdir():
            text = read(path)
            for name in ('RRHK_WHEEL_PLUGGED', 'driven()'):
                if f'.wheel = {name}' in text:
                    declared[path.name] = name
        self.assertEqual(declared, {'rrhk_arcade.c': 'driven()', 'rrhk_md.c': 'RRHK_WHEEL_PLUGGED', 'rrhk_snes.c': 'RRHK_WHEEL_PLUGGED',
                                    'rrhk_psx.c': 'RRHK_WHEEL_PLUGGED', 'rrhk_n64.inc': 'RRHK_WHEEL_PLUGGED'})


if __name__ == '__main__':
    unittest.main()
