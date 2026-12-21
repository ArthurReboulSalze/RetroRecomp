"""The LY=LYC interrupt at dot 4 of a visible line (retrorecomp/gameboy_hardware.adapt_lyc_interrupt, both machines) and the halted fast-forward that
stops at that dot (retrorecomp/gameboy_runtime.adapt_halt_line_start, the original Game Boy's path). No ROM, no compiler: what the text promises, on
synthetic sources and on the pinned engine when its checkout is present. The behaviour is measured by the test pictures cgb-acid2 and dmg-acid2
(0 pixels differ with both fixes, 40 and 32 before) and the Mooneye PPU interrupt tests of tools/gameboy_testroms.py, test ROMs of the player's
downloads, not kept here."""
import shutil
import tempfile
import unittest
from pathlib import Path

from retrorecomp import gameboy_hardware as hardware
from retrorecomp import gameboy_runtime as runtime
from retrorecomp.core import ConversionError

PINNED = Path(__file__).resolve().parents[1] / '.deps' / 'gb-recompiled' / 'runtime' / 'src'
PRESENT = all((PINNED / name).exists() for name in ('audio.c', 'ppu.c', 'gbrt.c'))

LINE_START = ('                    if (ppu->mode_cycles == 4u) {\n'
              '                        ppu->visible_mode = PPU_MODE_OAM;\n'
              '                        update_stat(ppu, ctx);\n'
              '                        break;\n'
              '                    }\n')
HALT = ('    switch (ppu->mode) {\n        case PPU_MODE_OAM: target = CYCLES_OAM_SCAN; break;\n'
        '        case PPU_MODE_HBLANK: target = ppu->hblank_length; break;\n    }\n')


class LycAtDotFour(unittest.TestCase):
    def test_the_interrupt_line_is_checked_where_the_equality_shows(self):
        out = hardware.adapt_lyc_interrupt(LINE_START)
        shown = out.index('update_stat(ppu, ctx);')
        checked = out.index('check_stat_interrupt(ppu, ctx, "lyc-visible");')
        self.assertLess(shown, checked)                            # after STAT shows mode 2 and LY=LYC, before the step ends
        self.assertLess(checked, out.index('break;'))

    def test_a_moved_marker_is_refused(self):
        with self.assertRaises(ConversionError):
            hardware.adapt_lyc_interrupt(LINE_START.replace('4u', '5u'))
        with self.assertRaises(ConversionError):
            hardware.adapt_lyc_interrupt(hardware.adapt_lyc_interrupt(LINE_START))


class HaltStopsAtDotFour(unittest.TestCase):
    def test_the_object_search_is_reached_in_two_steps(self):
        out = runtime.adapt_halt_line_start(HALT)
        self.assertNotIn('case PPU_MODE_OAM: target = CYCLES_OAM_SCAN; break;', out)
        self.assertIn('ppu->visible_mode == PPU_MODE_HBLANK && ppu->mode_cycles < 4u ? 4u : CYCLES_OAM_SCAN', out)
        self.assertIn('case PPU_MODE_HBLANK: target = ppu->hblank_length; break;', out)

    def test_a_moved_marker_is_refused(self):
        with self.assertRaises(ConversionError):
            runtime.adapt_halt_line_start(HALT.replace('CYCLES_OAM_SCAN; break;', 'CYCLES_OAM_SCAN + 4u; break;'))
        with self.assertRaises(ConversionError):
            runtime.adapt_halt_line_start(runtime.adapt_halt_line_start(HALT))

    def test_it_is_not_tied_to_the_mode_3_bound(self):
        # tools/gameboy_halt_selftest.py builds the runtime with and without the mode 3 bound: both must stop at dot 4, or the two traces part.
        out = runtime.adapt_halt_mode3(runtime.adapt_halt_line_start(
            HALT.replace('        case PPU_MODE_HBLANK:', '        /* Mode 3 ends on a dynamic FIFO event; advance only one CPU M-cycle. */\n'
                         '        case PPU_MODE_DRAW: target = ppu->mode_cycles + 4u; break;\n        case PPU_MODE_HBLANK:')))
        self.assertIn('mode_cycles < 4u ? 4u : CYCLES_OAM_SCAN', out)
        self.assertIn('pixels_left - 1u', out)


@unittest.skipUnless(PRESENT, 'the engine checkout is not present')
class OnThePinnedEngine(unittest.TestCase):
    def ppu_of(self, model: str) -> str:
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / 'runtime' / 'src').mkdir(parents=True)
            for name in ('audio.c', 'ppu.c', 'gbrt.c'):
                shutil.copyfile(PINNED / name, project / 'runtime' / 'src' / name)
            gbrt = project / 'runtime' / 'src' / 'gbrt.c'
            gbrt.write_text(runtime.adapt_unused_io_bits(gbrt.read_text(encoding='utf-8')), encoding='utf-8')
            hardware.adapt_hardware(project, model)
            return (project / 'runtime' / 'src' / 'ppu.c').read_text(encoding='utf-8')

    def test_both_machines_receive_the_check(self):
        for model in ('dmg', 'cgb'):
            with self.subTest(model):
                self.assertEqual(self.ppu_of(model).count('check_stat_interrupt(ppu, ctx, "lyc-visible");'), 1)

    def test_the_halt_step_applies_to_the_pinned_cpu(self):
        out = runtime.adapt_halt_line_start((PINNED / 'gbrt.c').read_text(encoding='utf-8'))
        self.assertIn('mode_cycles < 4u ? 4u : CYCLES_OAM_SCAN', out)


if __name__ == '__main__':
    unittest.main()
