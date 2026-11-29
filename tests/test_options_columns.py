"""Options › Common in two columns (Arthur, 29 November 2026: « qu'on remplisse l'espace vide sur la droite »): the settings of
each column on one row, its sections on the next so that « BIOS and firmware » and « Box art » start on one line, the notes
wrapped at their column's width, and one column below the width two need (small screens, large fonts)."""
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp.gui import Application
from retrorecomp.languages import LANGUAGES
from tools.gui_patching import keep_windows_invisible, patch_gui
keep_windows_invisible()      # this module maps a real window: transparent, Arthur works at this PC


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


class CommonColumns(unittest.TestCase):
    def open(self, language='en'):
        from tests.tk_cleanup import release_tk
        release_tk(self)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for item in (patch_gui('load_preferences', return_value={'language': language}),
                     patch_gui('preferred_games_root', return_value=(folder / 'exports', False)),
                     patch_gui('data_directory', return_value=folder),
                     patch('retrorecomp.compiled_games.data_directory', return_value=folder),
                     patch_gui('save_preferences'), patch_gui('save_cover_settings')):
            item.start()
            self.addCleanup(item.stop)
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.destroy, root)
        window = Application(root)
        root.deiconify()
        root.geometry('1120x940+0+0')
        window.show_options()
        for _ in range(6):
            root.update()
        return root, window

    @staticmethod
    def destroy(root):
        try:
            root.destroy()
        except tk.TclError:
            pass                                  # already closed by the test

    def page(self, window):
        return window.options_columns[0].master

    def test_two_columns_with_the_sections_on_one_line(self):
        root, window = self.open()
        left, right, left_low, right_low = window.options_columns
        self.assertTrue(self.page(window)._retro_wide)
        self.assertEqual({(int(f.grid_info()['row']), int(f.grid_info()['column'])) for f in window.options_columns},
                         {(0, 0), (0, 1), (1, 0), (1, 1)})
        self.assertIs(window.firmware_frame.master, left_low)
        self.assertIs(window.account_frame.master, left_low)
        self.assertIs(window.disk_frame.master, left_low)
        self.assertIs(window.covers_frame.master, right_low)
        self.assertIs(window.rounded_corners_control.master, right)
        self.assertIs(window.custom_output_control.master, left)
        self.assertEqual(window.firmware_frame.winfo_rooty(), window.covers_frame.winfo_rooty())   # BIOS beside Box art
        self.assertLess(abs(left.winfo_width() - right.winfo_width()), 4)
        # Every note wraps inside its column.
        for column in window.options_columns:
            for label in walk(column):
                if label.winfo_class() == 'TLabel' and label.winfo_ismapped() and int(str(label.cget('wraplength')) or 0):
                    self.assertLessEqual(label.winfo_rootx() + label.winfo_width(),
                                         column.winfo_rootx() + column.winfo_width() + 1, label.cget('text')[:40])

    def test_one_column_below_the_width_two_need_and_back(self):
        root, window = self.open()
        left, right, left_low, right_low = window.options_columns
        page = self.page(window)
        # The window cannot go below its minimum size here: the page reads as 600 pixels wide while it lays out again.
        with patch.object(type(page), 'winfo_width', lambda self: 600):
            window.place_common()
            for _ in range(4):
                root.update()
            self.assertFalse(page._retro_wide)
            self.assertEqual([(int(f.grid_info()['row']), int(f.grid_info()['column'])) for f in window.options_columns],
                             [(0, 0), (1, 0), (2, 0), (3, 0)])
            self.assertGreater(right.winfo_rooty(), left.winfo_rooty())
            self.assertGreater(left_low.winfo_rooty(), right.winfo_rooty())
        window.place_common()
        root.update()
        self.assertTrue(page._retro_wide)
        self.assertEqual(int(right.grid_info()['column']), 1)

    def test_every_language_keeps_two_columns_and_its_restart_button(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                root, window = self.open(language)
                self.assertTrue(self.page(window)._retro_wide)
                self.assertEqual(str(window.restart_button.cget('text')), window.tr('restart_options'))
                notes = [w for w in walk(window.options_panel) if isinstance(w, ttk.Label)
                         and w.cget('text') == window.tr('theme_note')]
                self.assertEqual(len(notes), 1)
                window.close_options()
                self.destroy(root)

    def test_every_list_of_common_shows_its_longest_value(self):
        """« 自動（12 » was cut (29 November 2026): ttk counts a list's width in digits, a CJK character takes about two."""
        from tkinter import font as tkfont
        for language in LANGUAGES:
            with self.subTest(language=language):
                root, window = self.open(language)
                page = self.page(window)
                face = tkfont.Font(root=root, font=ttk.Style(root).lookup('TCombobox', 'font') or 'TkDefaultFont')
                boxes = [w for w in walk(page) if isinstance(w, ttk.Combobox) and w.winfo_ismapped()
                         and str(w.cget('state')) == 'readonly']
                self.assertGreaterEqual(len(boxes), 4)          # theme, front-end menu, passes, jobs, box-art source
                for box in boxes:
                    longest = max(face.measure(str(value)) for value in box.cget('values'))
                    self.assertLessEqual(longest, box.winfo_width() - 16, (language, box.get()))
                window.close_options()
                self.destroy(root)

    def test_passwords_are_masked_with_a_bullet(self):
        root, window = self.open()
        masks = {str(entry.cget('show')) for entry in walk(window.covers_frame) if isinstance(entry, ttk.Entry)}
        self.assertEqual(masks - {''}, {'•'})


if __name__ == '__main__':
    unittest.main()
