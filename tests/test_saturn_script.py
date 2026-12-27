"""The engine's build script run by the converter itself (retrorecomp/saturn_script.py): no Python install, no console window."""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import saturn_engine, saturn_script

ROOT = Path(__file__).resolve().parents[1]


class ScriptTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='saturn-script-')
        self.addCleanup(folder.cleanup)
        self.engine = Path(folder.name) / 'engine'
        (self.engine / 'tools').mkdir(parents=True)

    def script(self, name, text):
        (self.engine / 'tools' / name).write_text(textwrap.dedent(text), encoding='utf-8')

    def build(self, *arguments):
        return subprocess.run([str(part) for part in (*saturn_script.command(self.engine), *arguments)], capture_output=True, text=True, timeout=120,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)

    def test_the_converter_runs_the_script_its_tools_and_its_programs(self):
        self.script('build_title.py', '''
            import subprocess, sys
            from pathlib import Path
            from retrorecomp.saturn_script import run_tool
            print('options', sys.argv[1:])
            run_tool([Path(__file__).with_name('tool.py'), '--one', 1])
            print('mine again', sys.argv[1:])
            subprocess.run([sys.executable, '-c', 'print("a program of its own")'], check=True)
            try:
                run_tool([Path(__file__).with_name('tool.py'), '--fail'])
            except subprocess.CalledProcessError as error:
                print('refused with', error.returncode)
            ''')
        self.script('tool.py', '''
            import sys
            print('tool', sys.argv[1:])
            sys.exit(2 if '--fail' in sys.argv else 0)
            ''')
        done = self.build('--title-root', 'a folder')
        self.assertEqual(done.returncode, 0, done.stderr)
        for line in ("options ['--title-root', 'a folder']", "tool ['--one', '1']", "mine again ['--title-root', 'a folder']", 'a program of its own',
                     'refused with 2'):
            self.assertIn(line, done.stdout)

    def test_a_failure_gives_its_words_and_a_code(self):
        self.script('build_title.py', "raise ValueError('no such title')\n")
        done = self.build()
        self.assertEqual(done.returncode, 1)
        self.assertIn('no such title', done.stderr)

    def test_a_packaged_converter_starts_itself(self):
        with mock.patch.object(sys, 'frozen', True, create=True), mock.patch.object(sys, 'executable', 'Retro-Recomp.exe'):
            self.assertEqual(saturn_script.command(self.engine), ['Retro-Recomp.exe', '_saturn-build', self.engine])
        self.assertIn("sys.argv[1] == '_saturn-build'", (ROOT / 'RetroRecomp.py').read_text(encoding='utf-8'))

    def test_the_staged_build_looks_for_no_python(self):
        changed = dict(saturn_engine.ADAPTATIONS)
        new = [after for file in changed.values() for _, after in file]
        self.assertFalse([text for text in new if 'sys.executable' in text or 'Python3' in text])
        self.assertIn('find_package(Python3 REQUIRED COMPONENTS Interpreter)\n', [before for before, _ in changed['cmake/SaturnTitle.cmake']])
        # A packaged converter holds no .py source to copy into the staged script.
        self.assertNotIn('inspect', (ROOT / 'retrorecomp' / 'saturn_engine.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
