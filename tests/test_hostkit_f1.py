"""The F1 page of every real adapter (docs/HOST_KIT.md, D66). The checks of tools/hostkit_f1_selftest.py run when a C compiler and the
pinned SDL2 build are available, and skip cleanly otherwise. No ROM, no visible window, no sound device."""
import contextlib
import importlib.util
import io
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
spec = importlib.util.spec_from_file_location('hostkit_f1_selftest', ROOT / 'tools/hostkit_f1_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class F1PageTests(unittest.TestCase):
    def test_the_page_of_every_machine_fits_and_names_the_keys_it_answers_to(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = selftest.main([])
        self.assertEqual(code, 0, text.getvalue())
        self.assertIn('PASS', text.getvalue())

    def test_every_adapter_is_one_of_its_machines(self):
        # an adapter added later joins the table, or its page is measured by nobody
        table = (ROOT / 'tools/hostkit_f1_selftest.py').read_text(encoding='utf-8')
        adapters = {re.sub(r'^rrhk_', '', path.stem) for path in (ROOT / 'native/hostkit/adapters').glob('rrhk_*')
                    if 'RrhkMachine *rrhk_adapter(void) {' in path.read_text(encoding='utf-8', errors='replace')}
        missing = {name for name in adapters if not re.search(rf"'{name}'|rrhk_{name}\b", table)}
        self.assertEqual(missing, set())
        self.assertGreater(len(adapters), 15)


if __name__ == '__main__':
    unittest.main()
