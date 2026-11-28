"""The start of an ADPCM voice on the X68000 machine base: DMA channel 3 armed before the chip is started.

tests/x68000_adpcm_harness.c is linked with the real dmac.c and adpcm.c produced by tools/x68000_base74.py from the
pinned hissorii/px68k checkout. No ROM, disk or firmware is involved.
"""
import unittest

from tests.x68000_base_harness import build_and_run


class AdpcmVoiceStartTests(unittest.TestCase):
    def test_every_byte_of_a_voice_reaches_a_chip_that_is_playing(self):
        build, cases = build_and_run('x68000_adpcm_harness.c', ['x68k/dmac.c', 'x68k/adpcm.c'])
        self.addCleanup(build.cleanup)
        self.assertEqual(cases['voice'], {'received': '4', 'dropped': '0', 'first': '21', 'mtc': '0'})


if __name__ == '__main__':
    unittest.main()
