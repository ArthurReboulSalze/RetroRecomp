"""The wide digest of the runs of one build (native/wide_digest.h): its checks run when a C compiler is available
(tools/wide_digest_selftest.py), and every session that uses it includes the header."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('wide_digest_selftest', ROOT / 'tools' / 'wide_digest_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class WideDigestTests(unittest.TestCase):
    def test_a_changed_bit_changes_the_value_which_is_the_pinned_one(self):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        with tempfile.TemporaryDirectory() as folder:
            result = selftest.run_checks(Path(folder))
        self.assertEqual((result['failed'], result['passed']), (0, 4))
        self.assertEqual(result['value'], selftest.PINNED)

    def test_the_sessions_include_the_header_and_keep_no_copy(self):
        for name in ('amiga_machine/amiga_session.cpp', 'atarist_machine/atarist_session.c', 'c64_machine/c64_session.cpp'):
            text = (ROOT / 'native' / name).read_text(encoding='utf-8')
            self.assertIn('#include "../wide_digest.h"', text)
            self.assertNotIn('0x9e3779b97f4a7c15', text)


if __name__ == '__main__':
    unittest.main()
