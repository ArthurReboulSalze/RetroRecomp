"""The wide digest of the Amiga's runs (native/wide_digest.h): its checks run when a C compiler is available
(tools/wide_digest_selftest.py), the session uses the header, and the Atari ST's own copy has the same steps."""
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

    def test_the_session_includes_the_header_and_the_atari_st_copy_is_the_same(self):
        amiga = (ROOT / 'native/amiga_machine/amiga_session.cpp').read_text(encoding='utf-8')
        self.assertIn('#include "../wide_digest.h"', amiga)
        self.assertNotIn('0x9e3779b97f4a7c15', amiga)

        def body(name, function):
            text = (ROOT / name).read_text(encoding='utf-8')
            start = text.index('{', text.index(function))
            return text[start:text.index('\n}\n', start)]
        self.assertEqual(body('native/wide_digest.h', 'uint64_t rr_wide_digest('), body('native/atarist_machine/atarist_session.c', 'uint64_t wide('))


if __name__ == '__main__':
    unittest.main()
