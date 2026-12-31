"""What the packed converter leaves out to start faster (Arthur, 7 December 2026): Tk and Tcl (the window is the Rust program,
bundled instead) and Pillow's AVIF codec. The packaging arguments leave them out, audit_executable refuses an executable that
carries them, and the converter uses none of them."""
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import prepare_publication as publication  # noqa: E402


class PackagingExcludes(unittest.TestCase):
    def test_no_tk_is_packed_and_the_window_is(self):
        # the window is the Rust program (gui/): Tk, Tcl and Pillow's Tk bridge stay out of the executable, the window goes in
        with tempfile.TemporaryDirectory() as folder:
            publication.write_module_hook(Path(folder))
            self.assertEqual(sorted(path.name for path in Path(folder).iterdir()), ['hook-retrorecomp.py'])
            hidden = (Path(folder) / 'hook-retrorecomp.py').read_text(encoding='utf-8')
        self.assertNotIn('tkinter', hidden)
        for module in ('tkinter', '_tkinter', 'PIL.ImageTk', 'PIL._tkinter_finder'):
            self.assertIn(module, publication.PACKAGING_EXCLUDED_MODULES)
        windows = (ROOT / 'tools/package.ps1').read_text(encoding='utf-8')
        linux = (ROOT / 'tools/package_linux.py').read_text(encoding='utf-8')
        self.assertIn('PYINSTALLER_VERSION', windows)                        # package.ps1 checks it before building
        self.assertIn("('PyInstaller', PYINSTALLER_VERSION)", linux)
        # the Pillow packaged is the one whose notice is shipped
        self.assertIn('PILLOW_VERSION', windows)
        self.assertIn("('Pillow', PILLOW_VERSION)", linux)
        self.assertIn(f'| Pillow and bundled image codecs | {publication.PILLOW_VERSION};', (ROOT / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8'))
        for script in (windows, linux):
            self.assertIn('build_window', script)
            self.assertNotIn('--splash', script)

    def test_the_payload_check_and_the_packaging_arguments(self):
        for name in ('_tcl_data/tzdata/Europe/Paris', '_tcl_data\\msgs\\fr.msg', 'PIL/_avif.cp314-win_amd64.pyd', '_tk_data/msgs/fr.msg',
                     '_tcl_data/init.tcl'):
            self.assertTrue(publication.excluded_payload(name), name)
        for name in ('PIL/_webp.cp314-win_amd64.pyd', 'native/rr.c'):
            self.assertFalse(publication.excluded_payload(name), name)
        arguments = publication.packaging_exclude_args()
        for module in ('numpy', 'PIL.AvifImagePlugin', 'PIL._avif'):
            self.assertIn(module, arguments[1::2])
        self.assertEqual(set(arguments[0::2]), {'--exclude-module'})
        linux = (ROOT / 'tools/package_linux.py').read_text(encoding='utf-8')
        self.assertIn('*packaging_exclude_args()', linux)                   # the Linux packaging leaves them out too
        windows = (ROOT / 'tools/package.ps1').read_text(encoding='utf-8')
        self.assertIn('packaging_exclude_args()', windows)                  # the exe the player runs, tools/package.ps1
        self.assertIn('write_module_hook', windows)                         # the hook folder with the public modules
        audit = (ROOT / 'tools/prepare_publication.py').read_text(encoding='utf-8')
        self.assertIn('excluded_payload(name)', audit)                        # audit_executable refuses them
        self.assertIn('PACKAGING_EXCLUDED_MODULES', audit[audit.index('def audit_executable'):])

    def test_the_converter_needs_none_of_them(self):
        # no converter module imports Tk (the window is the Rust program), nothing reads AVIF
        for path in sorted((ROOT / 'retrorecomp').rglob('*.py')):
            text = path.read_text(encoding='utf-8')
            if path.name == 'branding.py':
                # never imported, kept unchanged for the host stamps that hash it (stamp_inputs.HOST_MODULES)
                self.assertNotIn('retrorecomp.branding', '\n'.join(p.read_text(encoding='utf-8') for p in (ROOT / 'retrorecomp').rglob('*.py')
                                                                   if p.name not in ('branding.py', 'stamp_inputs.py')))
                continue
            self.assertNotRegex(text, r'^\s*(import tkinter|from tkinter|import _tkinter|from PIL import ImageTk)', path.name)
            self.assertNotRegex(text.lower(), r'\bavif\b', path.name)


if __name__ == '__main__':
    unittest.main()
