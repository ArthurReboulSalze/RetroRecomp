"""What a program writes is read as UTF-8 on every PC, never with Windows' own code page (issue 35).

With `text=True` alone Python reads the output in the code page of Windows. On a Chinese, Japanese or Korean one, a character that page
does not hold stops the reader's thread and the output comes back as None: every Mega Drive conversion of 1.15.6 stopped there."""
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path

from retrorecomp import core, packing
from retrorecomp.conversion_common import spawn

ROOT = Path(__file__).resolve().parents[1]
CHILD = r"import sys; sys.stdout.buffer.write(b'\xe2\x80\x94 ok \x94\xff\r\n'); sys.stderr.buffer.write(b'caf\xc3\xa9 \x81\n')"
RUNNERS = {'run', 'Popen', 'check_output', 'check_call', 'call'}       # of subprocess; core's own runner settles it itself


def unread(tree):
    """The lines of the calls of `subprocess` that ask for text without naming its encoding."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in RUNNERS \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == 'subprocess':
            names = {keyword.arg for keyword in node.keywords}
            if names & {'text', 'universal_newlines', 'errors'} and 'encoding' not in names:
                yield node.lineno


class ProgramOutput(unittest.TestCase):
    def check(self, done):
        self.assertEqual((done.stdout, done.stderr), ('\u2014 ok \ufffd\ufffd\n', 'caf\u00e9 \ufffd\n'))

    def test_the_conversion_s_runner_reads_utf_8_and_never_loses_the_output(self):
        for options in ({'text': True}, {'universal_newlines': True}, {'errors': 'replace'}, {'text': True, 'progress': True}):
            with self.subTest(**options):
                self.check(core.run_process([sys.executable, '-c', CHILD], timeout=60, capture_output=True, **options))

    def test_a_probe_and_the_window_s_own_work_do_too(self):
        self.check(spawn([sys.executable, '-c', CHILD], cwd=Path.cwd(), timeout=60, capture_output=True, text=True))
        with core.outside_conversions():
            self.check(core.conversion_run([sys.executable, '-c', CHILD], timeout=60, capture_output=True, text=True))

    def test_bytes_and_a_named_encoding_are_left_alone(self):
        run = [sys.executable, '-c', r"import sys; sys.stdout.buffer.write(b'\xe9')"]
        self.assertEqual(core.run_process(run, timeout=60, capture_output=True).stdout, b'\xe9')
        self.assertEqual(core.run_process(run, timeout=60, capture_output=True, text=True, encoding='latin-1').stdout, '\u00e9')

    @unittest.skipUnless(os.name == 'nt', 'UPX for Windows')
    def test_upx_s_message_loses_a_path_with_an_accent(self):
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder) / '\u00c9t\u00e9.exe'
            game.write_bytes(b'not a program')
            said = packing._windows_attempt(ROOT / 'assets' / 'tools' / 'upx.exe', game)
        self.assertNotIn(folder, said)
        self.assertNotIn('\ufffd', said)

    def test_no_direct_call_leaves_the_encoding_to_the_pc(self):
        found = [f'{path.relative_to(ROOT).as_posix()}:{line}' for path in sorted((ROOT / 'retrorecomp').rglob('*.py'))
                 for line in unread(ast.parse(path.read_text(encoding='utf-8')))]
        self.assertEqual(found, [], 'add encoding=\'utf-8\', errors=\'replace\'')
        self.assertEqual(list(unread(ast.parse("subprocess.run(x, text=True)"))), [1])      # the check does see one


if __name__ == '__main__':
    unittest.main()
