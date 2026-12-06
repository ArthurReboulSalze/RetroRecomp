"""Which machines offer Rewind (HOST_KIT D53): the four whose multiplayer rollback proves a copy loaded and run again is the same
frame, and no other, the tables derived from them included (the PC Engine CD copies the PC Engine's, the 32X patches the Mega
Drive's). A machine joins the list with its proof, and this test with it."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = ROOT / 'native' / 'hostkit' / 'adapters'
OFFERING = {'rrhk_nes.c', 'rrhk_md.c', 'rrhk_pce.c', 'rrhk_cps1.c'}    # the Super Nintendo withdrawn for 1.15.0 (D53)


class RewindMachines(unittest.TestCase):
    def test_the_adapters_that_offer_rewind(self):
        found = {path.name for path in ADAPTERS.iterdir() if path.is_file() and '.rewind = true' in path.read_text(encoding='utf-8')}
        self.assertEqual(found, OFFERING)

    def test_the_tables_made_from_them_turn_it_off(self):
        self.assertIn('machine.rewind = false;', (ADAPTERS / 'rrhk_pcecd.c').read_text(encoding='utf-8'))
        from retrorecomp.s32x_patch import adapter
        patched = adapter((ADAPTERS / 'rrhk_md.c').read_text(encoding='utf-8'))
        self.assertIn('.rewind = false,', patched)
        self.assertNotIn('.rewind = true', patched)


if __name__ == '__main__':
    unittest.main()
