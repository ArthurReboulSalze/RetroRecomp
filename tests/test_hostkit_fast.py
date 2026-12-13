"""A computer's fast loading: the kit's loop on a fake machine (tools/hostkit_fast_selftest.py, when a C compiler and the pinned
SDL2 build are available), and, with no compiler, that the kit itself drops the sound of a fast load. No ROM, no visible window,
no sound heard."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('hostkit_fast_selftest', ROOT / 'tools' / 'hostkit_fast_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class FastLoading(unittest.TestCase):
    def test_the_load_outruns_the_machine_and_play_comes_back_clean(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        code, output = selftest.run_checks(ROOT / '.build/hostkit-fast-selftest')
        self.assertEqual(code, 0, output)
        self.assertRegex(output, r'10 checks, 0 failures')

    def test_the_sound_is_dropped_by_the_kit_for_every_machine(self):
        audio = (ROOT / 'native/hostkit/shell/rrhk_audio.c').read_text(encoding='utf-8')
        self.assertIn('if (rrhk_audio_held() || run->fast) {', audio)
        catalogue = (ROOT / 'native/runtime_catalog.inc').read_text(encoding='ascii')
        row = next(line for line in catalogue.splitlines() if line.lstrip().startswith('{"Fast loading",'))
        self.assertEqual(row.count('","'), 4)          # five game languages


if __name__ == '__main__':
    unittest.main()
