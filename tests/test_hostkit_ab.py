"""The scripts of tools/hostkit_ab.py against the kit they drive, without a build and without a ROM.

From 1.7.4 to 3 December 2026 the scripts turned the pages of F2 on its tiles, so they compared tiles instead of pages and a game could end at the
Quit tile, far from the end of its script, with both sides « identical ». From 1.7.6 their W, X and C reached no button. Nothing failed."""
from pathlib import Path
import re
import tempfile
import unittest

from tools import hostkit_ab as ab

ROOT = Path(__file__).resolve().parents[1]
PADS = ('one', 'two', 'twin', 'twin-unplug', 'next-missing', 'combo', 'replug', 'persist', 'gb-replug', 'gb-persist', 'capture')


def every_script() -> dict:
    scripts = {f'battery {family}': ab.battery(family, 2, family == 'md', 6 if family in ('md', 'cps1') else 5)
               for family in ('md', 'snes', 'ng', 'cps1', 'nes')}
    scripts |= {f'x68 {kind}': ab.x68_script(kind) for kind in ('play', 'autofire', 'keyboard', 'keyrow', 'mouse', 'states', 'ui')}
    for kind in ('play', 'autofire', 'states', 'ui'):
        scripts |= {f'sms {kind}': ab.sms_script(kind), f'gg {kind}': ab.sms_script(kind, True), f'gb {kind}': ab.gb_script(kind)}
    return scripts | {f'pads {name}': ab.pad_scenario(name)[0] for name in PADS}


class Scripts(unittest.TestCase):
    def test_the_pages_are_reached_through_the_tiles(self):
        """After the F2 that opens the menu come two Returns (Controls, player 1's keyboard), before any other key. Keys between an F2 and the F2 that
        closes it are the menu's; a script that has the keyboard handed to the computer sends F2 to the guest."""
        opened = 0
        for name, text in every_script().items():
            if name == 'x68 keyboard':
                continue
            keys = [line.split(None, 1)[1] for line in text.splitlines() if line.split()[1] == 'press']
            inside = False
            for n, key in enumerate(keys):
                if key == 'press O ctrlalt':          # the options, opened by their own chord
                    inside = not name.endswith('keyrow')
                elif key == 'press F2':
                    if not inside:
                        self.assertEqual(keys[n + 1:n + 3], ['press Return', 'press Return'], (name, n))
                        opened += 1
                    inside = not inside
            self.assertFalse(inside, name)
        self.assertGreater(opened, 50)

    def test_the_keys_are_the_defaults_of_the_kit(self):
        adapter = (ROOT / 'native/hostkit/adapters/rrhk_md.c').read_text(encoding='utf-8')
        defaults = re.findall(r'RRHK_FACE, 0, \{SDL_SCANCODE_([A-Z]), ', adapter)
        self.assertEqual(sorted(set(defaults)), sorted('SDFERT'))
        self.assertLessEqual(set(defaults), set(ab.PLAYER1_KEYS))
        for name, text in every_script().items():
            if 'autofire' in name:
                self.assertIn(' hold S\n', text, name)

    def test_the_rows_at_the_end_of_a_control_page(self):
        """Restore defaults, then the Gamepad row: what DEVICE_ROW_UPS and the Quit rows count on."""
        menu = (ROOT / 'native/hostkit/shell/rrhk_menu.c').read_text(encoding='utf-8')
        self.assertIn('bool rrhk_device_row(void) { return rrhk.gamepad_page && rrhk.row == rrhk_page_rows() - 2 - stick_row(); }', menu)
        self.assertIn('bool rrhk_restore_row(void) { return rrhk.row == rrhk_page_rows() - 1; }', menu)
        # the nine combinations, then Picture, Previous look, Display and Frame (15 and 16 December 2026: F3, Shift+F3, F4 and Ctrl+F4 on the
        # pad), then the Gamepad row and Restore defaults
        self.assertIn('return RRHK_COMBO_ROWS + (rrhk_rewind_offered() ? 1 : 0) + 4 + (rrhk.machine->swap ? 1 : 0);', menu)      # the last: the machine's own swap, on none of these machines
        self.assertEqual((ab.DEVICE_ROW_UPS, ab.QUIT_PAD_UPS, ab.QUIT_KEY_UPS), (2, ab.COMBO_ROWS + 6, ab.COMBO_ROWS + 5))


class EndedEarly(unittest.TestCase):
    def test_a_game_that_ends_before_its_script(self):
        with tempfile.TemporaryDirectory() as folder:
            out, script = Path(folder), Path(folder) / 'x.script'
            script.write_text('10 press F2\n100 quit\n', encoding='ascii')
            (out / 'frames.log').write_text(''.join(f'P {n} 00 960x720\n' for n in range(100)), encoding='ascii')
            self.assertEqual(ab.ended_early(script, out), '')
            (out / 'frames.log').write_text(''.join(f'P {n} 00 960x720\n' for n in range(60)), encoding='ascii')
            self.assertIn('59', ab.ended_early(script, out))
            (out / 'frames.log').unlink()
            self.assertIn('ENDED EARLY', ab.ended_early(script, out))


if __name__ == '__main__':
    unittest.main()
