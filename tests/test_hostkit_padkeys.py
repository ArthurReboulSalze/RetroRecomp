"""A key of the machine on a control of the pad (docs/HOST_KIT.md D48). The checks of tools/hostkit_padkeys_selftest.py run when a C compiler and the pinned
SDL2 build are available, and skip cleanly otherwise. No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = ROOT / 'native/hostkit/adapters'
spec = importlib.util.spec_from_file_location('hostkit_padkeys_selftest', ROOT / 'tools' / 'hostkit_padkeys_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class PadKeysTests(unittest.TestCase):
    def test_a_control_presses_the_key_the_player_gave_it(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        code, output, seconds = selftest.run_checks(ROOT / '.build/hostkit-padkeys-selftest')
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count('PASS'), 4 + 2 * len(selftest.adapters()), output)     # the keys, then player.cfg
        self.assertLess(seconds, selftest.HANG_SECONDS, output)     # a hang, not a speed (a busy PC)


class PadKeysSourceTests(unittest.TestCase):
    def test_every_computer_and_no_console_has_them(self):
        """What includes the computers' part gives its keyboard and the six « Key » rows; nothing else does."""
        found = {}
        for path in ADAPTERS.iterdir():
            text = path.read_text(encoding='utf-8')
            if path.name in ('rrhk_cd32.c', 'rrhk_cdtv.c'):        # their computers' part is one file (four rows on the CD32, as an Amiga 1200's)
                self.assertIn('#include "hostkit/adapters/rrhk_amiga_cd.inc"', text)
                self.assertIn('RRHK_KEY_', text)
                continue
            if path.name == 'rrhk_amiga_cd.inc':
                self.assertIn('rrc_pad_key_table(', text)
                continue
            found[path.name] = ('#include "hostkit/adapters/rrhk_computer.inc"' in text, bool(re.search(r'RRHK_KEY_ACTIONS\(\w_KEY1\)\};', text)),
                                bool(re.search(r'^      rrc_pad_key_table\(', text, re.M)))
        computers = {name for name, parts in found.items() if any(parts)}
        self.assertEqual(computers, {'rrhk_zxs.inc', 'rrhk_cpc.inc', 'rrhk_amiga.inc', 'rrhk_atarist.inc', 'rrhk_msx.inc', 'rrhk_x68k.inc', 'rrhk_c64.inc'})
        self.assertTrue(all(all(found[name]) for name in computers), found)

    def test_one_filter_decides_what_the_guest_reads_of_the_keyboard(self):
        for path in ADAPTERS.glob('*.inc'):
            self.assertIsNone(re.search(r'static int [a-z]_bound\(', path.read_text(encoding='utf-8')), path.name)


if __name__ == '__main__':
    unittest.main()
