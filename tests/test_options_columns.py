"""Options in three columns side by side, no tabs (Arthur, 6 December 2026): the shared settings, then box art, firmware, the
account and disk space, then the machines (a list at the top, the page of the one chosen under it). Every explanatory note is a
small « i » with the note as its hint; a status line stays visible; the wheel over the closed list of machines steps one
machine, over every other list it does nothing."""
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

    def markers(self, window):
        return [w for w in walk(window.options_panel) if isinstance(w, tk.Canvas) and hasattr(w, 'note_text')]

    def test_three_columns_and_no_tabs(self):
        root, window = self.open()
        first, second, third = window.options_columns
        self.assertEqual([w for w in walk(window.options_panel) if w.winfo_class() == 'TNotebook'], [])
        positions = [int(holder.grid_info()['column']) for holder in
                     (first.master.master, second.master.master, third)]
        self.assertEqual(positions, [0, 1, 2])
        self.assertLess(first.winfo_rootx(), second.winfo_rootx())
        self.assertLess(second.winfo_rootx(), third.winfo_rootx())
        # The settings of today's Common, the cover check boxes excepted, in the first column.
        self.assertIs(window.custom_output_control.master, first)
        self.assertIs(window.rounded_corners_control.master.master, first)
        # Box art leads the second column and holds the three cover check boxes; then firmware, account, disk space.
        self.assertIs(window.covers_frame.master, second)
        frames = [w for w in second.winfo_children() if w.winfo_class() == 'TLabelframe']
        self.assertEqual(frames, [window.covers_frame, window.firmware_frame, window.account_frame, window.disk_frame])
        texts = [w.cget('text') for w in walk(window.covers_frame) if w.winfo_class() == 'TCheckbutton']
        self.assertEqual(texts[:3], [window.tr('icon'), window.tr('icon_tags'), window.tr('online')])
        in_first = {w.cget('text') for w in walk(first) if w.winfo_class() == 'TCheckbutton'}
        self.assertFalse(in_first & {window.tr('icon'), window.tr('icon_tags'), window.tr('online')})
        self.assertIn(window.tr('use_shared_base'), in_first)
        self.assertIn(window.tr('startup_update_check'), in_first)
        # The machines: the picker, the page of the machine chosen under it.
        self.assertIs(window.options_console_picker.winfo_toplevel(), root)
        self.assertTrue(str(window.options_console_picker).startswith(str(third)))

    def test_each_column_scrolls_on_its_own(self):
        root, window = self.open()
        canvases = [w for w in window.option_scrollers if w.winfo_ismapped()]
        self.assertGreaterEqual(len(canvases), 3)
        first, second, _ = window.options_columns
        self.assertIn(first.master, window.option_scrollers)
        self.assertIn(second.master, window.option_scrollers)
        self.assertIsNot(first.master, second.master)

    def test_the_machines_are_sorted_by_their_title(self):
        for language in ('en', 'fr'):
            root, window = self.open(language)
            titles = [window.tr(key) for _, key, _ in window.options_console_pages]
            self.assertEqual(titles, sorted(titles, key=str.casefold), language)
            self.assertEqual(list(window.options_console_picker.cget('values')), titles)
            self.assertEqual(len({system for system, _, _ in window.options_console_pages}), len(titles))
            window.close_options()
            self.destroy(root)

    def test_the_chosen_machine_page_is_built_at_opening(self):
        root, window = self.open()
        built = [i for i, (_, _, frame) in enumerate(window.options_console_pages) if frame.winfo_children()]
        self.assertEqual(built, [window.options_console_index])

    def wheel(self, root, widget, delta):
        widget.event_generate('<MouseWheel>', delta=delta, x=3, y=3)
        root.update()

    def test_the_wheel_over_the_closed_machine_list_steps_one_machine(self):
        root, window = self.open()
        picker = window.options_console_picker
        window.show_console_page(3)
        for delta, expected in ((-120, 4), (-120, 5), (120, 4), (120, 3)):
            self.wheel(root, picker, delta)
            self.assertEqual(window.options_console_index, expected)
            self.assertEqual(picker.current(), expected)
            self.assertEqual(window.options_console_pages[expected][2].winfo_manager(), 'pack')   # its page shows at once
            self.assertTrue(window.options_console_pages[expected][2].winfo_children())          # and is built
        # No wrap at either end.
        window.show_console_page(0)
        self.wheel(root, picker, 120)
        self.assertEqual(window.options_console_index, 0)
        last = len(window.options_console_pages) - 1
        window.show_console_page(last)
        self.wheel(root, picker, -120)
        self.assertEqual(window.options_console_index, last)
        # X11's buttons 4 and 5.
        window.show_console_page(3)
        picker.event_generate('<Button-5>', x=3, y=3)
        picker.event_generate('<Button-5>', x=3, y=3)
        picker.event_generate('<Button-4>', x=3, y=3)
        root.update()
        self.assertEqual(window.options_console_index, 4)

    def test_every_other_list_ignores_the_wheel(self):
        root, window = self.open()
        others = [w for w in walk(window.options_panel) if isinstance(w, ttk.Combobox)
                  and w is not window.options_console_picker and w.winfo_ismapped()]
        self.assertGreaterEqual(len(others), 3)
        for box in others:
            before = box.get()
            self.wheel(root, box, -120)
            self.wheel(root, box, 120)
            self.assertEqual(box.get(), before)
        self.assertEqual(window.options_console_picker.current(), window.options_console_index)

    def test_the_open_list_has_room_and_scrolls_several_lines_a_notch(self):
        root, window = self.open()
        picker = window.options_console_picker
        self.assertEqual(int(str(picker.cget('height'))), window.PICKER_ROWS)
        self.assertGreaterEqual(window.PICKER_ROWS, 20)
        picker.tk.call('ttk::combobox::Post', picker)          # what a click on the list's arrow does
        root.update()
        popdown = str(picker.tk.call('ttk::combobox::PopdownWindow', picker))
        listbox = popdown + '.f.l'
        try:
            self.assertIn('<MouseWheel>', picker.tk.splitlist(picker.tk.call('bind', listbox)))
            self.assertIn('<Button-5>', picker.tk.splitlist(picker.tk.call('bind', listbox)))
            top = lambda: float(picker.tk.splitlist(picker.tk.call(listbox, 'yview'))[0])
            start = top()
            picker.tk.call('event', 'generate', listbox, '<MouseWheel>', '-delta', '-120')
            root.update()
            moved = top() - start
            self.assertGreater(moved, 0)
            lines = moved * picker.tk.getint(picker.tk.call(listbox, 'size'))
            self.assertAlmostEqual(lines, window.PICKER_NOTCH, delta=0.6)
            picker.tk.call('event', 'generate', listbox, '<MouseWheel>', '-delta', '120')
            root.update()
            self.assertAlmostEqual(top(), start, delta=0.001)
        finally:
            picker.tk.call('ttk::combobox::Unpost', picker)

    def test_a_static_note_is_an_i_that_shows_the_note_as_its_hint(self):
        for language in ('en', 'fr', 'ja'):
            root, window = self.open(language)
            marks = self.markers(window)
            texts = {m.note_text() for m in marks}
            for key in ('theme_note', 'compress_games_note', 'rounded_corners_note', 'firmware_search_explain',
                        'disk_space_note', 'discoveries_cache_note', 'cover_sources_note', 'object_store_note',
                        'rom_folder_note', 'feedback_folder_note'):
                self.assertIn(window.tr(key), texts, (language, key))
            # None of these words is written out any more.
            written = {str(w.cget('text')) for w in walk(window.options_panel) if w.winfo_class() == 'TLabel'}
            for key in ('theme_note', 'compress_games_note', 'rounded_corners_note', 'firmware_search_explain',
                        'disk_space_note', 'discoveries_cache_note', 'cover_sources_note', 'rom_folder_note'):
                self.assertNotIn(window.tr(key), written, (language, key))
            self.assertEqual(window.rounded_corners_note.note_text(), window.tr('rounded_corners_note'))
            self.assertEqual(window.firmware_explain.note_text(), window.tr('firmware_search_explain'))
            # The scan section's note and its time per game, the machine's own note beside the list.
            system = window.options_console_pages[window.options_console_index][0]
            self.assertIn(window.tr('scan_note_' + system), texts)
            self.assertIn(window.level_timings[system].get(), texts)
            window.close_options()
            self.destroy(root)

    def test_the_note_of_the_chosen_machine_follows_the_list(self):
        root, window = self.open()
        picker = window.options_console_picker
        marker = next(w for w in picker.master.winfo_children() if hasattr(w, 'note_text'))
        for index in (0, 5, 11):
            window.show_console_page(index)
            system = window.options_console_pages[index][0]
            from retrorecomp.gui_options import PAGE_LAYOUT
            self.assertEqual(marker.note_text(), window.tr(PAGE_LAYOUT.get(system, {}).get('note', f'options_{system}_note')))

    def test_the_hint_of_an_i_shows_its_text(self):
        root, window = self.open()
        marker = window.rounded_corners_note
        tip = next(t for t in window.tooltips if t.widget is marker)
        tip.show()
        try:
            labels = [w for w in walk(tip.window) if isinstance(w, tk.Label)]
            self.assertEqual([label.cget('text') for label in labels], [window.tr('rounded_corners_note')])
        finally:
            tip.hide()

    def test_a_status_line_stays_visible(self):
        root, window = self.open()
        window.disk_status.set('xyz-status')
        window.tools_status.set('tools-status')
        window.cache_status.set('cache-status')
        root.update()
        shown = {str(w.cget('text')) for w in walk(window.options_panel) if w.winfo_class() == 'TLabel' and w.winfo_ismapped()}
        self.assertIn('xyz-status', shown)
        self.assertIn('cache-status', shown)
        self.assertTrue(window.object_store_label.winfo_ismapped())
        self.assertTrue(window.account_status.get())
        window.close_options()

    def test_every_language_keeps_three_columns_and_its_restart_button(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                root, window = self.open(language)
                self.assertEqual(len(window.options_columns), 3)
                self.assertEqual(str(window.restart_button.cget('text')), window.tr('restart_options'))
                notes = [m for m in self.markers(window) if m.note_text() == window.tr('theme_note')]
                self.assertEqual(len(notes), 1)
                # Nothing a column holds is squeezed or cut off at its edge: every button, check box and list shows at its
                # requested width (the columns do not scroll sideways).
                for column in window.options_columns:
                    for w in walk(column):
                        if w.winfo_class() in ('TButton', 'TCheckbutton', 'TCombobox', 'TSpinbox') and w.winfo_ismapped():
                            self.assertGreaterEqual(w.winfo_width() + 1, w.winfo_reqwidth(),
                                                    (language, w.winfo_class(), str(w.cget('text'))[:30] if w.winfo_class() != 'TCombobox' else ''))
                window.close_options()
                self.destroy(root)

    def test_every_list_of_the_columns_shows_its_longest_value(self):
        """« 自動（12 » was cut (29 November 2026): ttk counts a list's width in digits, a CJK character takes about two."""
        from tkinter import font as tkfont
        for language in LANGUAGES:
            with self.subTest(language=language):
                root, window = self.open(language)
                page = window.options_panel
                face = tkfont.Font(root=root, font=ttk.Style(root).lookup('TCombobox', 'font') or 'TkDefaultFont')
                boxes = [w for w in walk(page) if isinstance(w, ttk.Combobox) and w.winfo_ismapped()
                         and str(w.cget('state')) == 'readonly' and w is not window.options_console_picker]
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
