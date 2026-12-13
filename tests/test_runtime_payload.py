"""The packaged converter's one file on Linux (tools/runtime_payload.py, gui/src/runtime.rs): the window with the converter's
folder appended. What the writer appends reads back whole, a damaged or foreign file is refused, the Rust reader expects the
same layout, and the unpacked converter takes the one file, not itself, as the installation (paths.program)."""
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import runtime_payload
from retrorecomp import paths, window


class RuntimePayload(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.folder, ignore_errors=True))
        self.window = self.folder / 'window'
        self.window.write_bytes(b'\x7fELF window bytes')
        converter = self.folder / 'converter'
        (converter / '_internal/assets').mkdir(parents=True)
        (converter / 'Retro-Recomp').write_bytes(b'program')
        (converter / 'Retro-Recomp').chmod(0o755)
        (converter / '_internal/assets/text.json').write_bytes(b'{"a": 1}' * 100)
        (converter / '_internal/empty').write_bytes(b'')
        if os.name != 'nt':
            os.symlink('assets/text.json', converter / '_internal/again.json')
        self.converter = converter

    def test_what_is_appended_reads_back_whole(self):
        one = self.folder / 'one'
        build = runtime_payload.write(self.window, self.converter, one)
        data = one.read_bytes()
        self.assertTrue(data.startswith(self.window.read_bytes()))
        records = runtime_payload.read(data)
        self.assertEqual(records['_internal/assets/text.json'], (runtime_payload.FILE, b'{"a": 1}' * 100))
        self.assertEqual(records['_internal/empty'], (runtime_payload.FILE, b''))
        if os.name != 'nt':
            self.assertEqual(records['Retro-Recomp'], (runtime_payload.EXECUTABLE, b'program'))
            self.assertEqual(records['_internal/again.json'], (runtime_payload.LINK, b'assets/text.json'))
        self.assertEqual(len(build), 16)
        self.assertEqual(runtime_payload.read_trailer(data)[2], build)
        # the same folder gives the same build, so an unchanged converter is not unpacked again
        runtime_payload.write(self.window, self.converter, self.folder / 'two')
        self.assertEqual((self.folder / 'two').read_bytes(), data)

    def test_damage_and_foreign_files_are_refused(self):
        one = self.folder / 'one'
        runtime_payload.write(self.window, self.converter, one)
        data = bytearray(one.read_bytes())
        self.assertIsNone(runtime_payload.read_trailer(self.window.read_bytes()))
        with self.assertRaises(ValueError):
            runtime_payload.write(one, self.converter, self.folder / 'twice')
        start = runtime_payload.read_trailer(bytes(data))[0]
        data[start + 30] ^= 0xFF
        with self.assertRaises(ValueError):
            runtime_payload.read(bytes(data))
        with self.assertRaises(ValueError):
            runtime_payload.read_trailer(bytes(data[:-41]) + bytes(data[-40:]))

    @unittest.skipIf(os.name == 'nt', 'symbolic links')
    def test_a_link_leaving_the_folder_is_refused(self):
        os.symlink('/etc/passwd', self.converter / 'outside')
        with self.assertRaises(ValueError):
            runtime_payload.write(self.window, self.converter, self.folder / 'one')

    def test_the_window_reads_the_same_layout(self):
        rust = (ROOT / 'gui/src/runtime.rs').read_text(encoding='utf-8')
        self.assertIn(f'const MAGIC: &[u8; 8] = b"{runtime_payload.MAGIC.decode()}";', rust)
        self.assertIn(f'const FORMAT: u32 = {runtime_payload.FORMAT};', rust)
        self.assertIn(f'const TRAILER: usize = {runtime_payload.TRAILER.size};', rust)
        self.assertIn(f'const ENTRY: usize = {runtime_payload.ENTRY.size};', rust)
        self.assertIn(f'const EXECUTABLE: u8 = {runtime_payload.EXECUTABLE};', rust)
        self.assertIn(f'const LINK: u8 = {runtime_payload.LINK};', rust)
        self.assertIn(f'pub const LAUNCHER_VARIABLE: &str = "{paths.LAUNCHER_VARIABLE}";', rust)

    def test_the_window_finds_a_running_converter_as_it_does(self):
        # gui/src/runtime.rs pins the token and port of one folder; window.instance_token must give the same
        rust = (ROOT / 'gui/src/runtime.rs').read_text(encoding='utf-8')
        token, port = re.search(r'instance\(Path::new\("([^"]+)"\)\);\s*assert_eq!\(\(token\.as_str\(\), port\), \("(\w+)", (\d+)\)\)',
                                rust).group(2, 3)
        # The folder as the pin writes it, on every system: on Windows, resolve() would put a drive before it.
        folder = mock.Mock(**{'resolve.return_value': PurePosixPath('/Games/Retro-Recomp')})
        with mock.patch.object(window, 'ROOT', folder):
            self.assertEqual(window.instance_token(), (token, int(port)))


class Packaging(unittest.TestCase):
    def test_both_packaging_scripts_append_a_folder_build_to_the_window(self):
        linux = (ROOT / 'tools/package_linux.py').read_text(encoding='utf-8')
        windows = (ROOT / 'tools/package.ps1').read_text(encoding='utf-8')
        for script in (linux, windows):
            self.assertIn('--onedir', script)
            self.assertNotIn('--onefile', script)
            self.assertIn('make_one_file', script)
        # the window is the one file's head, never a file inside the converter
        self.assertNotIn('$window;.', windows)
        self.assertNotIn("str(window)+':.'", linux)
        # on Windows the window takes the converter's icon and version details
        self.assertIn('version_file=', windows)
        self.assertIn('icon=', windows)


class Program(unittest.TestCase):
    def test_the_one_file_is_the_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            one = Path(folder) / 'Retro-Recomp'
            one.write_bytes(b'')
            with mock.patch.dict(os.environ, {paths.LAUNCHER_VARIABLE: str(one)}):
                with mock.patch.object(sys, 'frozen', True, create=True):
                    self.assertEqual(paths.program(), one)
                    self.assertEqual(paths.export_directory(), one.resolve().parent)
                # a source run ignores the variable
                self.assertEqual(paths.program(), Path(sys.executable))
            with mock.patch.object(sys, 'frozen', True, create=True), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop(paths.LAUNCHER_VARIABLE, None)
                self.assertEqual(paths.program(), Path(sys.executable))
                self.assertIsNone(window.one_file())


if __name__ == '__main__':
    unittest.main()
