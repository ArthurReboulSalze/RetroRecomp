"""What the packed converter leaves out to start faster (Arthur, 7 December 2026, .build/splash-timeline/REPORT.md): Tcl's time
zones and message catalogues, Pillow's AVIF codec. The packaging hook and arguments leave them out, audit_executable refuses an
executable that carries them, and the converter uses none of them."""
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
    def test_the_tkinter_hook_leaves_tcl_s_time_zones_and_catalogues_out_and_keeps_the_rest(self):
        with tempfile.TemporaryDirectory() as folder:
            publication.write_module_hook(Path(folder))
            code = (Path(folder) / 'hook-_tkinter.py').read_text(encoding='utf-8')
        fake = types.SimpleNamespace(tcl_data_missing=False, tk_data_missing=False, data_files=[
            ('_tcl_data/init.tcl', 'x', 'DATA'), ('_tcl_data/tzdata/Europe/Paris', 'x', 'DATA'),
            ('_tcl_data\\msgs\\fr.msg', 'x', 'DATA'), ('_tcl_data/encoding/cp1252.enc', 'x', 'DATA'),
            ('_tk_data/msgs/fr.msg', 'x', 'DATA'), ('_tk_data/ttk/ttk.tcl', 'x', 'DATA')])
        module = types.ModuleType('PyInstaller.utils.hooks.tcl_tk')
        module.tcltk_info = fake
        added = []
        with mock.patch.dict(sys.modules, {'PyInstaller': types.ModuleType('PyInstaller'),
                                           'PyInstaller.utils': types.ModuleType('PyInstaller.utils'),
                                           'PyInstaller.utils.hooks': types.ModuleType('PyInstaller.utils.hooks'),
                                           'PyInstaller.utils.hooks.tcl_tk': module}):
            namespace = {}
            exec(compile(code, 'hook-_tkinter.py', 'exec'), namespace)
            namespace['hook'](types.SimpleNamespace(add_datas=added.extend))
        self.assertEqual([entry[0] for entry in added],
                         ['_tcl_data/init.tcl', '_tcl_data/encoding/cp1252.enc', '_tk_data/msgs/fr.msg', '_tk_data/ttk/ttk.tcl'])

    def test_the_payload_check_and_the_packaging_arguments(self):
        for name in ('_tcl_data/tzdata/Europe/Paris', '_tcl_data\\msgs\\fr.msg', 'PIL/_avif.cp314-win_amd64.pyd'):
            self.assertTrue(publication.excluded_payload(name), name)
        for name in ('_tk_data/msgs/fr.msg', '_tcl_data/init.tcl', 'PIL/_webp.cp314-win_amd64.pyd', 'native/rr.c'):
            self.assertFalse(publication.excluded_payload(name), name)
        arguments = publication.packaging_exclude_args()
        for module in ('numpy', 'PIL.AvifImagePlugin', 'PIL._avif'):
            self.assertIn(module, arguments[1::2])
        self.assertEqual(set(arguments[0::2]), {'--exclude-module'})
        linux = (ROOT / 'tools/package_linux.py').read_text(encoding='utf-8')
        self.assertIn('*packaging_exclude_args()', linux)                   # the Linux packaging leaves them out too
        windows = (ROOT / 'tools/package.ps1').read_text(encoding='utf-8')
        self.assertIn('packaging_exclude_args()', windows)                  # the exe the player runs, tools/package.ps1
        self.assertIn('write_module_hook', windows)                         # the hook folder with the _tkinter hook
        audit = (ROOT / 'tools/prepare_publication.py').read_text(encoding='utf-8')
        self.assertIn('excluded_payload(name)', audit)                        # audit_executable refuses them
        self.assertIn('PACKAGING_EXCLUDED_MODULES', audit[audit.index('def audit_executable'):])

    def test_the_converter_needs_none_of_them(self):
        # Tcl's clock is only read for seconds and milliseconds (no time zone, no catalogue); nothing reads AVIF
        for path in sorted((ROOT / 'retrorecomp').rglob('*.py')):
            text = path.read_text(encoding='utf-8')
            for call in re.findall(r"""call\(\s*['"]clock['"]\s*,\s*['"](\w+)['"]""", text):
                self.assertIn(call, ('seconds', 'milliseconds', 'clicks', 'microseconds'), path.name)
            self.assertNotRegex(text.lower(), r'\bavif\b', path.name)


if __name__ == '__main__':
    unittest.main()
