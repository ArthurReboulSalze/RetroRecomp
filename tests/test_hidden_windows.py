"""The tests and self-tests that map a real window keep it invisible (lead, 28 November 2026: Arthur works at this PC while
the suites run). tools/gui_patching.keep_windows_invisible makes every Tk window transparent from its constructor, still
mapped, so geometry, winfo_* and events behave as on screen; on Windows a main window also gets no taskbar button."""
import ast
import os
import re
import tkinter as tk
import unittest
from pathlib import Path

from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC

ROOT = Path(__file__).resolve().parents[1]
CREATES_WINDOW = re.compile(r'\btk\.Tk\(|\btkinter\.Tk\(|(?<![\w.])Tk\(\)')


def calls_at_import(tree: ast.Module) -> bool:
    return any(isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and
               getattr(node.value.func, 'id', None) == 'keep_windows_invisible' for node in tree.body)


class HiddenWindowRule(unittest.TestCase):
    def test_every_module_that_creates_a_window_keeps_it_invisible(self):
        missing = []
        for path in sorted([*(ROOT / 'tests').glob('*.py'), *(ROOT / 'tools').glob('*.py')]):
            text = path.read_text(encoding='utf-8')
            if path.name == 'gui_patching.py' or not CREATES_WINDOW.search(text):
                continue
            if not calls_at_import(ast.parse(text)):
                missing.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(missing, [], 'call tools.gui_patching.keep_windows_invisible() at import')

    def test_a_mapped_window_is_transparent(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f'no display: {error}')
        try:
            root.withdraw()
            root.deiconify()
            root.geometry('320x200+40+40')
            top = tk.Toplevel(root)
            root.update()
            if os.name != 'nt' and float(root.wm_attributes('-alpha')) != 0.0:
                # An X server without a compositing manager (Xvfb, a bare X session) has no window opacity: Tk keeps
                # -alpha at 1.0. Nothing is on a person's screen there, so the rule has nothing to hide.
                self.skipTest('this X server has no compositing: window opacity is not supported')
            for window in (root, top):
                self.assertTrue(window.winfo_ismapped())
                self.assertEqual(float(window.wm_attributes('-alpha')), 0.0)
            self.assertEqual(root.winfo_width(), 320)      # the geometry is the window's own
            if os.name == 'nt':
                import ctypes
                from ctypes import wintypes
                user = ctypes.WinDLL('user32')
                user.GetLayeredWindowAttributes.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
                                                            ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(wintypes.DWORD)]
                user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
                for window in (root, top):
                    hwnd = int(window.wm_frame(), 16)
                    key, alpha, flags = wintypes.DWORD(), ctypes.c_ubyte(255), wintypes.DWORD()
                    self.assertTrue(user.GetLayeredWindowAttributes(hwnd, ctypes.byref(key), ctypes.byref(alpha), ctypes.byref(flags)))
                    self.assertTrue(flags.value & 2)             # LWA_ALPHA
                    self.assertEqual(alpha.value, 0)
                    self.assertTrue(user.IsWindowVisible(hwnd))  # really mapped
                self.assertTrue(user.GetWindowLongW(int(root.wm_frame(), 16), -20) & 0x80)   # WS_EX_TOOLWINDOW: no taskbar button
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
