"""The host-kit self-tests built on tools/hostkit_shell_stubs.h, run by the suite: tools/autofire_selftest.py and
tools/start_select_selftest.py. They compile the shell's input and options files per machine with the shell's other functions as
no-op stubs; when the shell comes to call one more of those, their link breaks. Nothing in tests/ ran them, so such a break went
unseen (rrhk_title_marks, 6 December 2026). Skipped cleanly without a C toolchain or the pinned static SDL2; a failure shows the
linker's or the check's own message. No ROM, no window, no sound device."""
import contextlib
import importlib.util
import io
import re
import runpy
import sys
import time
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
# Every tool that links tools/hostkit_shell_stubs.h, written out (start_select builds on autofire's source).
SELFTESTS = ('autofire_selftest.py', 'start_select_selftest.py')


def _ready():
    spec = importlib.util.spec_from_file_location('hostkit_capabilities_selftest', TOOLS / 'hostkit_capabilities_selftest.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ready()


def _failure(text: str) -> str:
    """The lines that say why: the linker's and the compiler's errors, a failed check, else the end of the output."""
    lines = [line for line in text.splitlines() if re.search(r'undefined symbol|error:|FAIL|AssertionError|Traceback', line)]
    return '\n'.join(lines[:30]) if lines else text[-3000:]


class ShellStubSelfTests(unittest.TestCase):
    def test_the_list_names_every_tool_on_the_stubs(self):
        users = sorted(path.name for path in TOOLS.glob('*.py')
                       if path.name != 'prepare_publication.py' and ('hostkit_shell_stubs.h' in (text := path.read_text(encoding='utf-8'))
                                                                     or 'from autofire_selftest import' in text))
        self.assertEqual(users, sorted(SELFTESTS))

    def test_each_builds_links_and_passes(self):
        reason = _ready()
        if reason:
            self.skipTest(reason)
        sys.path.insert(0, str(TOOLS))          # start_select imports autofire_selftest by name
        try:
            for name in SELFTESTS:
                with self.subTest(name):
                    out = ROOT / '.build' / name.removesuffix('.py').replace('_', '-')
                    started, buffer, error = time.monotonic(), io.StringIO(), None
                    argv = sys.argv
                    sys.argv = [str(TOOLS / name), '--output', str(out)]
                    try:
                        with contextlib.redirect_stdout(buffer):
                            runpy.run_path(str(TOOLS / name), run_name='__main__')
                    except (Exception, SystemExit) as caught:      # a ConversionError carries the build's output
                        error = caught
                    finally:
                        sys.argv = argv
                    text = buffer.getvalue() + (f'\n{type(error).__name__}: {error}' if error is not None else '')
                    self.assertIsNone(error, f'{name}:\n{_failure(text)}')
                    self.assertIn('PASS', text, f'{name}:\n{_failure(text)}')
                    print(f'{name}: {time.monotonic() - started:.1f} s', file=sys.stderr)
        finally:
            sys.path.remove(str(TOOLS))


if __name__ == '__main__':
    unittest.main()
