"""Conversion mode's window, as Arthur chose it on 6 December 2026 (sheet 01, version C): the left panel with its big drawn buttons,
the one place of the window's information text, the small spinning circle (the same in Play mode), the log under a handle, and the
« Visible » toggle beside Multiplayer. The real window is built withdrawn, its data in a temporary folder: no ROM, no game."""
import sys
import time
import tkinter as tk
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from retrorecomp.gui_spinner import Spinner
from retrorecomp.i18n import tr
from retrorecomp.gui_toggle import Toggle
from retrorecomp.batch import BatchItem
from tests.test_toolbar import GAMES, ToolbarWindow, all_widgets
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


def show(window, app):
    window.deiconify()
    window.geometry('1300x800+0+0')
    window.update()


class ConversionPanel(ToolbarWindow):
    def test_the_window_has_one_place_for_its_information_text(self):
        app = self.app
        carriers = [widget for widget in all_widgets(self.root)
                    if str(widget.cget('textvariable') if 'textvariable' in widget.keys() else '') in (str(app.status), str(app.detail))]
        self.assertEqual(carriers, [])                          # neither the status line nor the game's line has a label of its own
        shown = [widget for widget in all_widgets(self.root)
                 if 'textvariable' in widget.keys() and str(widget.cget('textvariable')) in (str(app.info), str(app.info_shown))]
        self.assertEqual(shown, [app.info_label])              # it shows the text whole, or cut with « … » on a short window
        # just below the conversions count (the indicator), in the left panel
        self.assertIs(app.info_label.master, app.side_panel)
        self.assertIs(app.queue_pill.master, app.side_panel)
        app.progress.start()                                       # the indicator shows while the circle turns
        self.assertEqual(int(app.info_label.grid_info()['row']), int(app.queue_pill.grid_info()['row']) + 1)
        app.progress.stop()
        app.set_status('ready')
        app.detail.set('One game line')
        self.assertEqual(app.info.get(), app.tr('ready') + '\n\nOne game line')
        app.detail.set('')
        self.assertEqual(app.info.get(), app.tr('ready'))

    def test_the_panel_holds_the_big_buttons_left_of_the_list_and_the_log_below_it(self):
        app = self.app
        show(self.root, app)
        self.assertIs(app.side_panel.master, app.queue_area)
        self.assertLess(app.side_panel.winfo_rootx(), app.table.winfo_rootx())
        for button in (app.start_button, app.selected_button, app.pause_button, app.stop_button, app.retry_button):
            self.assertTrue(button.winfo_ismapped())
            self.assertLess(button.winfo_rootx(), app.table.winfo_rootx())
        self.assertGreater(app.start_button.winfo_reqheight(), app.selected_button.winfo_reqheight())
        self.assertGreater(app.log_pane.winfo_rooty(), app.table.winfo_rooty())

    def test_pause_stop_and_retry_are_one_compact_column_beside_the_convert_buttons(self):
        """Arthur, 7 December 2026: Convert all and Convert narrower, Pause, Stop and Retry stacked beside them."""
        app = self.app
        show(self.root, app)
        column = [app.pause_button, app.stop_button, app.retry_button]
        lefts = {button.winfo_rootx() for button in column}
        self.assertEqual(len(lefts), 1)                                         # one column
        self.assertGreater(lefts.pop(), app.start_button.winfo_rootx() + app.start_button.winfo_width() - 1)
        tops = [button.winfo_rooty() for button in column]
        self.assertEqual(tops, sorted(tops))                                    # Pause, Stop, Retry from the top
        self.assertGreaterEqual(tops[0], app.start_button.winfo_rooty() - 1)
        bottom = app.retry_button.winfo_rooty() + app.retry_button.winfo_height()
        self.assertLessEqual(abs(bottom - app.selected_button.winfo_rooty() - app.selected_button.winfo_height()), 2)   # level
        self.assertLess(app.side_panel.winfo_width(), 200)                      # the panel is tighter than its 214 of 6 December
        self.assertEqual(str(app.pause_button.cget('state')), 'disabled')       # nothing runs: nothing to pause

    def test_the_video_timing_and_a_tip_are_at_the_foot_of_the_left_panel(self):
        """Arthur's window of 7 December 2026: the video timing left the toolbar for the foot of the left panel, under its text, and
        a tip stands just above it: one of twenty, picked at random at each start, the arrow shows the next."""
        app = self.app
        show(self.root, app)
        self.assertIs(app.video_box.master, app.side_panel)
        self.assertNotIn(app.video_box, app.toolbar.pack_slaves())
        self.assertIs(app.video_field.master, app.video_box)
        panel_bottom = app.side_panel.winfo_rooty() + app.side_panel.winfo_height()
        self.assertGreater(app.video_box.winfo_rooty(), app.info_label.winfo_rooty())
        self.assertLessEqual(panel_bottom - (app.video_box.winfo_rooty() + app.video_box.winfo_height()), 2)   # at the very foot
        self.assertLess(app.video_box.winfo_rootx() - app.side_panel.winfo_rootx(), 4)                         # on the left
        cell = app.tips_cell
        self.assertTrue(cell.winfo_ismapped())
        self.assertLessEqual(cell.winfo_rooty() + cell.winfo_height(), app.video_box.winfo_rooty())           # just above it
        self.assertGreater(cell.winfo_rooty(), app.info_label.winfo_rooty())
        self.assertLessEqual(cell.winfo_width(), app.side_panel.winfo_width())                                 # never wider
        from retrorecomp.gui_panel import DAILY_TIPS
        self.assertEqual(app.tip_label.cget('text'), app.tr(f'daily_tip_{app.tip_index + 1}'))
        first = app.tip_index
        arrow = app.tip_arrow                                              # named, focusable, a gold ring on focus
        self.assertEqual(arrow.cget('text'), app.tr('daily_tip_next'))
        self.assertEqual(app.icon_names.get(arrow), 'daily_tip_next')
        self.assertTrue(int(arrow.cget('takefocus')) and int(arrow.cget('highlightthickness')) == 1)
        self.assertEqual(str(arrow.cget('highlightcolor')), __import__("retrorecomp.themes", fromlist=["PALETTE"]).PALETTE["gold"])
        arrow.event_generate('<Button-1>', x=2, y=2)
        self.root.update()
        self.assertEqual(app.tip_index, (first + 1) % DAILY_TIPS)
        self.assertEqual(app.tip_label.cget('text'), app.tr(f'daily_tip_{app.tip_index + 1}'))
        # the start drew its tip once (tip_first, fixed here by the fixture), and the real draw varies, on a generator of its own
        self.assertEqual(self.tip_first.call_count, 1)
        from retrorecomp.gui_panel import ConversionPanelMixin
        with patch('random.Random.randrange', wraps=None) as draw:
            draw.side_effect = [3, 11]
            self.assertEqual([ConversionPanelMixin.tip_first(app) for _ in range(2)], [3, 11])
        self.assertTrue(all(0 <= ConversionPanelMixin.tip_first(app) < DAILY_TIPS for _ in range(20)))
        with __import__('unittest.mock', fromlist=['patch']).patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()                                         # Compiled Games: the queue's foot goes with it
            self.root.update()
            self.assertFalse(app.video_box.winfo_ismapped() or cell.winfo_ismapped())
            app.toggle_compiled_games()
            self.root.update()
        self.assertTrue(app.video_box.winfo_ismapped() and cell.winfo_ismapped())

    def test_the_tips_exist_in_the_eight_languages_and_name_real_keys(self):
        from retrorecomp.gui_panel import DAILY_TIPS
        for code in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            for n in range(1, DAILY_TIPS + 1):
                text = tr(f'daily_tip_{n}', code)
                self.assertNotEqual(text, f'daily_tip_{n}', (code, n))
                self.assertLessEqual(len(text), 130, (code, n))                 # short: a few lines at the panel's width
            self.assertNotEqual(tr('daily_tip_next', code), 'daily_tip_next')
        self.assertIn('F2 > Options > Real full screen', tr('daily_tip_20', 'en'))   # the row's name in the game (D54)
        self.assertIn('F2 > Options > Plein écran réel', tr('daily_tip_20', 'fr'))

    def test_the_log_is_never_folded_and_a_handle_moves_the_split(self):
        """No « Conversion log » caption nor toggle: a small handle between the list and the log, half and half by default,
        dragged up and down, remembered (log_split)."""
        app = self.app
        show(self.root, app)
        for _ in range(3):
            self.root.update()
        self.assertFalse(hasattr(app, 'log_caption'))
        self.assertFalse(hasattr(app, 'log_toggle'))
        self.assertTrue(app.log.winfo_ismapped())
        handle = app.log_handle
        self.assertTrue(handle.winfo_ismapped())
        self.assertLessEqual(handle.winfo_height(), 14)
        self.assertTrue(handle.find_withtag('grip'))
        list_height, log_height = app.list_pane.winfo_height(), app.log_pane.winfo_height()
        self.assertLess(abs(list_height - log_height), 4)                       # half and half
        self.assertGreater(handle.winfo_rooty(), app.table.winfo_rooty())
        self.assertLess(handle.winfo_rooty(), app.log.winfo_rooty())
        # dragged up by 120 pixels: the log grows by as much, and the window remembers the share
        saved = {}
        with patch('retrorecomp.paths.save_preferences', side_effect=lambda value: saved.update(value)):
            y = handle.winfo_rooty() + handle.winfo_height() // 2
            self.assertTrue(handle.bind('<B1-Motion>') and handle.bind('<ButtonRelease-1>'))
            app.log_drag(SimpleNamespace(y_root=y - 120))                      # what the drag's binding calls
            self.root.update()
            app.log_drag_end()
            self.root.update()
        self.assertGreater(app.log_pane.winfo_height(), log_height + 100)
        self.assertLess(app.list_pane.winfo_height(), list_height - 100)
        self.assertAlmostEqual(saved['log_split'], app.log_share, places=3)
        self.assertLess(saved['log_split'], 0.45)
        self.assertEqual(app.preferences()['log_split'], round(app.log_share, 3))
        # never past the least each keeps
        app.log_drag(SimpleNamespace(y_root=-5000))
        self.root.update()
        self.assertGreaterEqual(app.list_pane.winfo_height(), 110)
        app.log_share = 0.5
        app.log_place()

    def test_a_saved_split_is_read_back_and_kept_in_bounds(self):
        app = self.app
        for saved, read in ((0.3, 0.3), (0.99, 0.85), ('x', 0.5), (None, 0.5)):
            app.start_preferences = {'log_split': saved}
            self.assertAlmostEqual(app.saved_log_split(), read, msg=saved)
        app.start_preferences = {}
        self.assertEqual(app.saved_log_split(), 0.5)

    def test_the_circle_replaces_the_bar_in_both_modes_at_the_same_kind_of_place(self):
        app = self.app
        self.assertIsInstance(app.progress, Spinner)
        self.assertIs(app.progress.master, app.queue_pill)           # in the indicator, under the buttons
        bars = [widget for widget in all_widgets(self.root) if widget.winfo_class() == 'TProgressbar']
        self.assertEqual(bars, [])
        # no yellow square either: nothing of the window draws the moving block
        self.assertFalse(app.queue_pill.winfo_ismapped())            # idle: nothing to show
        app.progress.start()
        show(self.root, app)
        self.assertTrue(app.queue_pill.winfo_ismapped())             # it turns: the indicator shows
        self.assertTrue(app.progress.find_withtag('spinner'))
        app.progress.stop()
        self.root.update()
        self.assertFalse(app.queue_pill.winfo_ismapped())
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
        view = app.compiled_view
        self.assertIsInstance(view.progress, Spinner)                # Play mode: the same circle
        bars = [widget for widget in all_widgets(view) if widget.winfo_class() == 'TProgressbar']
        self.assertEqual(bars, [])
        view.progress.start(15)
        self.root.update()
        self.assertTrue(view.progress.find_withtag('spinner'))
        view.progress.stop()

    def test_the_indicator_says_running_and_finished_over_all(self):
        app = self.app
        line = Mock()
        line.pending_tasks.return_value = 0
        line.pending_rows.return_value = {0, 1, 2, 3}
        line.task_counts.return_value = (0, 0, 0)
        app.line, app.active_rows = line, ['a', 'b', 'c', 'd']
        app.running_jobs, app.completed_jobs = {1, 2}, 7
        self.addCleanup(setattr, app, 'line', None)
        with patch.object(type(app), 'queue_counts', return_value=(4, 0)):
            app.update_queue_pill()
        self.assertEqual(app.queue_pill_text, app.tr('queue_indicator', running=2, done=7, total=11))
        for code in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            self.assertIn('7', app.tr('queue_indicator', running=2, done=7, total=11), code)
        self.assertEqual(app.queue_pill_label.cget('text'), app.queue_pill_text)

    def test_the_information_text_never_repeats_the_indicator_count_while_a_batch_runs(self):
        app = self.app
        line = Mock()
        line.pending_tasks.return_value = 0
        line.pending_rows.return_value = {0, 1, 2, 3}
        line.task_counts.return_value = (0, 0, 0)
        app.line, app.active_rows = line, ['a', 'b', 'c', 'd']
        app.running_jobs, app.completed_jobs = {1, 2, 3}, 7
        self.addCleanup(setattr, app, 'line', None)
        app.batch_started = time.monotonic()
        self.addCleanup(setattr, app, 'batch_started', None)
        with patch.object(type(app), 'queue_counts', return_value=(4, 0)):
            app.set_status('batch_running', completed=7, total=11, active=3)
            app.update_queue_pill()
        count = app.tr('queue_indicator', running=3, done=7, total=11)
        self.assertEqual(app.queue_pill_text, count)
        for code in ('en', 'fr'):
            self.assertNotIn(tr('batch_running', code, completed=7, total=11, active=3), app.info.get())
        self.assertNotIn('7/11', app.info.get())
        self.assertNotIn(count, app.info.get())
        self.assertNotIn(app.tr('batch_running', completed=7, total=11, active=3), app.status.get())
        self.assertTrue(app.info.get().strip())                       # the clock line stays

    def test_the_panel_follows_the_language(self):
        app = self.app
        app.language = 'fr'
        app.refresh_language()
        self.assertEqual(app.start_button.cget('text'), 'Tout convertir')
        self.assertEqual(app.pause_button.cget('text'), 'Pause')
        self.assertEqual(app.visible_switch.cget('text'), app.tr('mp_visible'))


class PanelFoot(ToolbarWindow):
    """The window-tips review: the tip never widens the panel (S2), and on the smallest window the video timing stays reachable,
    the tip giving way first (S1)."""

    def test_no_tip_in_no_language_moves_the_list(self):
        app = self.app
        show(self.root, app)
        self.root.update()
        from retrorecomp.gui_panel import DAILY_TIPS
        width, left = app.side_panel.winfo_reqwidth(), app.table.winfo_rootx()
        for code in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            app.language = code
            for n in range(DAILY_TIPS):
                app.tip_show(n)
                self.root.update_idletasks()
                self.assertEqual(app.side_panel.winfo_reqwidth(), width, (code, n + 1))
        app.language = 'en'
        app.tip_show(0)
        self.root.update()
        self.assertEqual(app.table.winfo_rootx(), left)

    def test_on_the_smallest_window_the_video_timing_stays_and_the_tip_gives_way(self):
        app = self.app
        show(self.root, app)
        self.root.geometry('1060x640+0+0')
        app.language = 'de'
        app.tip_show(18)                                                  # among the longest
        app.status.set(app.tr('batch_running', completed=6, total=11, active=3))
        app.detail.set('Wonder Boy III - The Dragon\'s Trap · Master System · NTSC · 256 Ko · ' * 2)
        app.show_queue_pill('Pause · 3 en cours · 6/11 · Pause · 3 en cours')
        for _ in range(4):
            self.root.update()
        area_bottom = app.queue_area.winfo_rooty() + app.queue_area.winfo_height()
        self.assertTrue(app.video_box.winfo_ismapped())
        self.assertLessEqual(app.video_box.winfo_rooty() + app.video_box.winfo_height(), area_bottom)
        self.assertFalse(app.tips_cell.winfo_ismapped())                  # the tip gave way
        self.root.geometry('1300x900+0+0')                                # room again: the tip is back
        app.detail.set('')
        app.show_queue_pill('')
        for _ in range(4):
            self.root.update()
        self.assertTrue(app.tips_cell.winfo_ismapped() and app.video_box.winfo_ismapped())


class ShortWindow(ToolbarWindow):
    """Arthur, 7 December 2026: the window's least height about 15-20 % under the former 640. On the way down the left panel's
    tip goes first, then the log gives way (the list keeping its share), then the window stops; nothing overlaps or is cut, in
    the eight languages (a long text at the left keeps its first lines and « … »)."""

    LONG = ('Wonder Boy III - The Dragon\'s Trap · Master System · NTSC · 256 Ko. ' * 6).strip()

    def at(self, height, width=1100):
        self.root.geometry(f'{width}x{height}+0+0')
        for _ in range(4):
            self.root.update()
        app = self.app
        def bottom(widget):
            return widget.winfo_rooty() + widget.winfo_height()
        return SimpleNamespace(
            height=self.root.winfo_height(), tips=bool(app.tips_cell.winfo_ismapped()), log=app.log_height(),
            list=app.list_pane.winfo_height(), area_bottom=bottom(app.queue_area), video_top=app.video_box.winfo_rooty(),
            video_bottom=bottom(app.video_box), info_bottom=bottom(app.info_label), info_height=app.info_label.winfo_height(),
            footer_bottom=bottom(app.footer_bar), window_bottom=self.root.winfo_rooty() + self.root.winfo_height())

    def test_the_least_height_is_about_a_sixth_under_640_and_the_window_stops_there(self):
        from retrorecomp.gui_window import LEAST_HEIGHT
        from retrorecomp.ui_fonts import scaled
        app = self.app
        show(self.root, app)
        app.fit_minimum_width()
        self.assertTrue(0.80 * 640 <= LEAST_HEIGHT <= 0.85 * 640, LEAST_HEIGHT)
        self.assertEqual(app.least_height(), scaled(self.root, LEAST_HEIGHT))
        self.assertEqual(self.root.wm_minsize()[1], app.least_height())
        if sys.platform == 'win32':                     # a window manager holds the minimum (a bare X server may not)
            self.assertEqual(self.at(300).height, app.least_height())       # asked smaller: it stops at its least

    def test_the_tip_goes_first_then_the_log_gives_way(self):
        from retrorecomp.gui_panel import LOG_MIN
        from retrorecomp.gui_window import LEAST_HEIGHT
        from retrorecomp.ui_fonts import scaled
        app = self.app
        show(self.root, app)
        app.selection_changed = lambda *args, **kwargs: None     # the queue's own line never replaces the test's
        app.detail.set('One game line')                         # a short text: the tip would fit beside it
        app.log_share = 0.5
        tall = self.at(940)
        self.assertTrue(tall.tips)
        self.assertAlmostEqual(tall.list, tall.log, delta=2)                  # the share, as the player left it
        tip_gone = None
        for height in range(900, scaled(self.root, LEAST_HEIGHT) - 1, -10):
            step = self.at(height)
            if not step.tips and tip_gone is None:
                tip_gone = height
            if tip_gone is not None:
                self.assertFalse(step.tips, height)                           # gone, it stays gone on the way down
            if step.log < step.list - 2:                                      # the log gave way (below its share)...
                self.assertIsNotNone(tip_gone, height)                        # ...only once the tip had gone
            self.assertLessEqual(step.video_bottom, step.area_bottom, height)
            self.assertLessEqual(step.info_bottom, step.video_top, height)
            self.assertLessEqual(step.footer_bottom, step.window_bottom, height)
        least = self.at(300)
        self.assertLess(least.log, least.list)                                # the log gave way, the list kept its share
        self.assertGreaterEqual(least.log, scaled(self.root, LOG_MIN))
        back = self.at(940)                                                   # room again: all comes back
        self.assertTrue(back.tips)
        self.assertAlmostEqual(back.list, back.log, delta=2)

    def test_at_the_least_height_nothing_is_cut_in_the_eight_languages(self):
        from retrorecomp.languages import LANGUAGES, LANGUAGE_NAMES
        app = self.app
        show(self.root, app)
        app.selection_changed = lambda *args, **kwargs: None
        for code in LANGUAGES:
            app.language_name.set(LANGUAGE_NAMES[LANGUAGES.index(code)])
            with patch('retrorecomp.gui_window.save_preferences'), patch('retrorecomp.gui_window.save_game_language'):
                app.change_language()                   # the whole window in that language: buttons, indicator, video timing
            self.assertEqual(app.language, code)
            app.set_status('batch_running', completed=6, total=11, active=3)
            app.detail.set(self.LONG)
            app.show_queue_pill('Pause · 3 en cours · 6/11')
            step = self.at(300)
            self.assertFalse(step.tips, code)
            self.assertLessEqual(step.video_bottom, step.area_bottom, code)
            self.assertLessEqual(step.info_bottom, step.video_top, code)
            self.assertGreater(step.info_height, 0, code)
            self.assertLessEqual(step.footer_bottom, step.window_bottom, code)
            self.assertTrue(app.info_elided and app.info_shown.get().endswith('…'), code)   # the long text cut, whole on hover
            app.show_queue_pill('')
        app.detail.set('')
        self.at(940)
        self.assertFalse(app.info_elided)
        self.assertEqual(app.info_shown.get(), app.info.get())

    def test_a_click_on_the_handle_keeps_the_share_and_a_drag_on_a_short_window_keeps_the_pointer_s(self):
        app = self.app
        show(self.root, app)
        app.log_share = 0.5
        self.at(560)
        handle = app.log_handle
        handle.event_generate('<ButtonPress-1>', x=5, y=2)
        app.log_drag_end()                                              # a click, no move: nothing changes
        self.assertEqual(app.log_share, 0.5)
        app.log_drag(SimpleNamespace(y_root=app.queue_split.winfo_rooty() + app.queue_split.winfo_height()))  # to the bottom
        self.root.update()                                              # as between the motion and the release
        pointer = app.log_share
        held = app.list_pane.winfo_height() / app.split_reference(app.queue_split.winfo_height() - app.log_handle.winfo_height())
        app.log_drag_end()
        self.assertGreater(pointer, held + 0.05)                        # the log is held at LOG_MIN: the list could not follow
        self.assertAlmostEqual(app.log_share, min(0.85, pointer))       # the pointer's share is kept, not the held list's

    def squeezed(self, top):
        """The words and controls under `top` that are mapped but shorter than they ask, or out of their parent or the window:
        cut (scrolling areas drawn in a canvas, the list and the log scroll by design and are left out)."""
        from tkinter import ttk
        kinds = (tk.Label, ttk.Label, ttk.Button, tk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Combobox, ttk.Entry)
        window_bottom = self.root.winfo_rooty() + self.root.winfo_height()
        found = []
        def walk(widget):
            for child in widget.winfo_children():
                if isinstance(child, (tk.Canvas, tk.Text, ttk.Treeview, tk.Toplevel)) or not child.winfo_ismapped():
                    continue
                if isinstance(child, kinds):
                    parent = child.master
                    bottom = child.winfo_rooty() + child.winfo_height()
                    if (child.winfo_height() < child.winfo_reqheight() - 1 or bottom > window_bottom
                            or bottom > parent.winfo_rooty() + parent.winfo_height() + 1):
                        found.append((child.winfo_class(), str(child.cget('text'))[:40] if 'text' in child.keys() else '',
                                      child.winfo_height(), child.winfo_reqheight()))
                walk(child)
        walk(top)
        return found

    def test_at_the_least_height_no_word_or_control_is_cut_in_the_queue_and_the_play_view(self):
        """Arthur, 7 December 2026 (via the lead): every view at the new least height; the Play view's foot was cut."""
        from retrorecomp.languages import LANGUAGE_NAMES, LANGUAGES
        app = self.app
        show(self.root, app)
        app.selection_changed = lambda *args, **kwargs: None
        for code in ('fr', 'de'):
            app.language_name.set(LANGUAGE_NAMES[LANGUAGES.index(code)])
            with patch('retrorecomp.gui_window.save_preferences'), patch('retrorecomp.gui_window.save_game_language'):
                app.change_language()
            self.at(300, width=1060)
            self.assertEqual(self.squeezed(app.queue_area), [], code)
            with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
                app.toggle_compiled_games()
                view = app.compiled_view
                view.status.set(app.tr('compiled_hint') + ' ' + app.tr('compiled_hint'))    # a long status line, as with reports
                view.show_log('Done: Alex Kidd in Miracle World')                            # and the converter's last line
                self.at(300, width=1060)
                self.assertEqual(self.squeezed(view), [], code)
                view.clear_log()
                app.toggle_compiled_games()

    def test_the_game_card_keeps_its_buttons_at_the_least_height(self):
        app = self.app
        show(self.root, app)
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
            self.at(300)
            card = app.compiled_view.card
            bottom = card.winfo_rooty() + card.winfo_height()
            for button in (card.choose, card.find, card.fetch):
                self.assertTrue(button.winfo_ismapped())
                self.assertLessEqual(button.winfo_rooty() + button.winfo_height(), bottom)
            app.toggle_compiled_games()


class SplitThroughModes(ToolbarWindow):
    """Arthur's window of 7 December 2026: the handle moved, then Compiled Games, Options or the front-end and back, the list, the
    handle and the log stand exactly where they were (a band appeared under the list, the handle moved); a resize there and back
    too."""

    def places(self):
        app = self.app
        self.root.update()
        return (app.queue_area.winfo_height(), app.queue_split.winfo_height(), app.list_pane.winfo_height(),
                app.log_handle.winfo_y(), app.log_pane.winfo_y(), app.log_pane.winfo_height())

    def test_the_split_survives_every_mode_switch_and_a_resize(self):
        app = self.app
        show(self.root, app)
        for _ in range(3):
            self.root.update()
        handle = app.log_handle
        with patch('retrorecomp.paths.save_preferences'):
            app.log_drag(SimpleNamespace(y_root=handle.winfo_rooty() + handle.winfo_height() // 2 - 90))
            self.root.update()
            app.log_drag_end()
        before = self.places()
        self.assertGreater(before[0], 300)
        app.toggle_compiled_games(); self.root.update()
        app.toggle_compiled_games()
        self.assertEqual(self.places(), before, 'Compiled Games and back')
        with patch.object(type(app), 'busy', False, create=True):
            app.show_options(); self.root.update()
            app.close_options()
        self.assertEqual(self.places(), before, 'Options and back')
        try:
            app.enter_front_end(); self.root.update()
            app.leave_front_end()
        except Exception as error:          # the front-end needs the collection's pictures: said, never silent
            self.fail(f'the front-end could not be opened here: {error!r}')
        self.assertEqual(self.places(), before, 'the front-end and back')
        self.root.geometry('1100x650'); self.root.update()
        self.root.geometry('1300x800'); self.root.update()
        self.assertEqual(self.places(), before, 'a resize there and back')


class PauseButton(ToolbarWindow):
    """U13 (7 December 2026): Pause suspends the running conversions (conversion_pause), the button becomes Resume, the
    indicator and the log say it, Stop and the line's end resume first. No process here: the pause's roots are empty."""

    def running_line(self):
        app = self.app
        line = Mock()
        line.pending_tasks.return_value = 0
        line.pending_rows.return_value = {0, 1}
        line.task_counts.return_value = (0, 0, 0)
        app.line, app.active_rows, app.busy = line, ['a', 'b'], True
        app.running_jobs, app.completed_jobs = {0}, 0
        app.cancel.clear()
        self.addCleanup(setattr, app, 'line', None)
        self.addCleanup(setattr, app, 'busy', False)
        self.addCleanup(app.resume_conversions)
        return line

    def test_pause_then_resume(self):
        app = self.app
        self.running_line()
        app.pause_button_update()
        self.assertEqual(str(app.pause_button.cget('state')), 'normal')
        with patch('retrorecomp.conversion_pause._roots', return_value=set()),                 patch.object(type(app), 'queue_counts', return_value=(2, 0)):
            app.pause_button.invoke()
            self.assertTrue(app.conversions_paused())
            from retrorecomp import core_budget
            self.assertTrue(core_budget.paused())
            self.assertEqual(app.pause_button.cget('text'), app.tr('resume_word'))
            self.assertTrue(app.queue_pill_text.startswith(app.tr('paused_word')))
            self.assertIn(app.tr('paused_log'), app.log.get('1.0', 'end'))
            hint = next(h for h in app.tooltips if h.widget is app.pause_button)
            self.assertIn(app.tr('tip_resume'), hint.text())
            app.pause_button.invoke()
            self.assertFalse(app.conversions_paused())
            self.assertFalse(core_budget.paused())
        self.assertEqual(app.pause_button.cget('text'), app.tr('pause_word'))
        self.assertIn(app.tr('resumed_log'), app.log.get('1.0', 'end'))
        self.assertIn(app.tr('tip_pause'), next(h for h in app.tooltips if h.widget is app.pause_button).text())

    def test_stop_sets_the_stop_before_it_resumes_and_a_cancelled_stop_stays_paused(self):
        """The review's S1: what waited for the resume must see the stop, or a game that never ran starts."""
        app = self.app
        line = self.running_line()
        for choice in ('wait', 'now'):
            seen = []
            real = app.resume_conversions
            with patch('retrorecomp.conversion_pause._roots', return_value=set()),                     patch('retrorecomp.core.stop_processes') as killed:
                app.cancel.clear()
                app.toggle_pause()
                with patch.object(app, 'stop_dialog', return_value=None):
                    self.assertFalse(app.stop())                               # closed the dialog: nothing changes
                self.assertTrue(app.conversions_paused())
                def resume():
                    seen.append((app.cancel.is_set(), killed.called))
                    real()
                with patch.object(app, 'stop_dialog', return_value=choice), patch.object(app, 'resume_conversions', resume):
                    self.assertTrue(app.stop())
            self.assertEqual(seen, [(True, choice == 'now')], choice)         # stopped (and killed) first, then resumed
            self.assertFalse(app.conversions_paused())
        self.assertEqual(line.wake.call_count, 2)
        self.assertEqual(str(app.pause_button.cget('state')), 'disabled')      # after Stop, nothing to pause
        app.toggle_pause()
        self.assertFalse(app.conversions_paused())

    def test_closing_the_window_while_paused_asks_and_resumes(self):
        app = self.app
        self.running_line()
        self.addCleanup(setattr, app, 'close_when_idle', False)
        with patch('retrorecomp.conversion_pause._roots', return_value=set()):
            app.toggle_pause()
            with patch.object(app, 'stop_dialog', return_value=None):
                app.close()                                                    # the same question as for a running batch
            self.assertTrue(app.conversions_paused() and not app.close_when_idle)
            with patch.object(app, 'stop_dialog', return_value='wait'):
                app.close()
            self.assertFalse(app.conversions_paused())
            self.assertTrue(app.close_when_idle)

    def test_pausing_until_every_conversion_process_is_suspended(self):
        app = self.app
        self.running_line()
        with patch('retrorecomp.conversion_pause._roots', return_value=set()),                 patch.object(type(app), 'queue_counts', return_value=(2, 0)):
            with patch('retrorecomp.conversion_pause.Pause.settled', return_value=False):
                app.toggle_pause()
                self.assertTrue(app.queue_pill_text.startswith(app.tr('pausing_word')))      # a process not suspended yet
            # R2: the real sweep found nothing to take, while a conversion is in its own Python code (one running, none at a
            # gate): « Paused » by suspension. Waiting for every conversion at a gate (the base's rule) kept « Pausing… ».
            with patch('retrorecomp.core_budget.held', return_value=(1, 0)):
                app.update_queue_pill()
                self.assertTrue(app.queue_pill_text.startswith(app.tr('paused_word')))
            app.toggle_pause()

    def test_the_lines_end_never_leaves_a_pause_behind(self):
        app = self.app
        self.running_line()
        with patch('retrorecomp.conversion_pause._roots', return_value=set()):
            app.toggle_pause()
            self.assertTrue(app.conversions_paused())
            app.line_finished(queue_rows=False, counts={'success': 0, 'failed': 0})
        self.assertFalse(app.conversions_paused())
        from retrorecomp import core_budget
        self.assertFalse(core_budget.paused())

    def test_the_words_exist_in_the_eight_languages(self):
        for code in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            for key in ('pause_word', 'resume_word', 'paused_word', 'pausing_word', 'tip_pause', 'tip_resume', 'paused_log',
                        'resumed_log'):
                self.assertNotEqual(tr(key, code), key, (key, code))
        self.assertEqual(tr('resume_word', 'fr'), 'Reprendre')


class VisibleToggle(ToolbarWindow):
    def test_visible_is_a_small_toggle_right_of_multiplayer_with_the_same_names(self):
        app = self.app
        switch = app.visible_switch
        self.assertIsInstance(switch, Toggle)
        self.assertIs(switch.master, app.toolbar_centre)
        slaves = app.toolbar_centre.pack_slaves()
        self.assertEqual(slaves.index(switch), slaves.index(app.multiplayer_button) + 1)
        self.assertIsNotNone(app.nearby)
        self.assertFalse(app.visible_var.get())                      # off at every start
        self.assertEqual(switch.cget('text'), app.tr('mp_visible'))
        self.assertTrue(any(hint.widget is switch for hint in app.tooltips))
        self.assertIsNone(app.nearby_badge)

    def test_a_click_turns_it_on_and_off_and_starts_and_stops_the_service(self):
        app = self.app
        switch = app.visible_switch
        with patch.object(app.nearby, 'start', return_value=True) as start, patch.object(app.nearby, 'stop') as stop:
            switch.invoke()
            self.assertTrue(app.visible_var.get())
            start.assert_called_once()
            before = switch.track.find_all()
            self.assertTrue(before)
            switch.invoke()
            self.assertFalse(app.visible_var.get())
            stop.assert_called_once()
        with patch.object(app.nearby, 'start', return_value=True) as start:
            switch.track.event_generate('<Button-1>', x=3, y=3)       # a real click on the drawing
            self.root.update()
            start.assert_called_once()
            self.assertTrue(app.visible_var.get())
        app.visible_var.set(False)

    def test_it_falls_back_to_off_when_the_service_cannot_start(self):
        app = self.app
        with patch.object(app.nearby, 'start', return_value=False), patch('tkinter.messagebox.showinfo') as told:
            app.visible_switch.invoke()
        self.assertFalse(app.visible_var.get())
        told.assert_called_once()

    def test_its_knob_goes_up_when_on(self):
        # Arthur, 7 December 2026: the toggle turned upright, on = up
        app = self.app
        switch = app.visible_switch
        knob = lambda: switch.track.coords(switch.track.find_all()[-1])[1]          # the knob is drawn last
        off = knob()
        app.visible_var.set(True)
        self.assertLess(knob(), off)
        app.visible_var.set(False)
        self.assertEqual(knob(), off)

    def test_it_stands_upright_as_high_as_the_buttons_with_a_picture_and_no_word(self):
        # Arthur, 7 December 2026: no « Visible » beside it, a small picture greyed while off; the hint says what it does
        app = self.app
        switch = app.visible_switch
        self.assertEqual(int(switch.track.cget('height')), app.multiplayer_button.winfo_reqheight())
        self.assertGreater(int(switch.track.cget('height')), int(switch.track.cget('width')))
        self.assertFalse([w for w in switch.winfo_children() if isinstance(w, tk.Label) and w.cget('text')])
        self.assertEqual(switch.cget('text'), app.tr('mp_visible'))                  # still its name, for the screen reader
        off = str(switch.icon.cget('image'))
        self.assertTrue(off)
        app.visible_var.set(True)
        self.assertNotEqual(str(switch.icon.cget('image')), off)                    # gold while on, grey while off
        app.visible_var.set(False)
        self.assertEqual(str(switch.icon.cget('image')), off)
        switch.configure(state='disabled')
        self.assertNotEqual(str(switch.icon.cget('image')), off)
        switch.configure(state='normal')
        hint = next(h for h in app.tooltips if h.widget is switch)
        for code in ('en', 'fr'):
            app.language = code
            self.assertEqual(hint.text(), app.tr('tip_visible'))
            self.assertIn('VPN', hint.text())
        app.language = 'en'
        from retrorecomp import themes                    # on: the theme's accent, read when drawn, never a fixed gold
        with patch.dict(themes.PALETTE, {'gold': themes.PRESETS['ocean']['gold']}):
            app.visible_var.set(True)
            self.assertEqual(switch.picture_colour(), themes.PRESETS['ocean']['gold'])
            app.visible_var.set(False)
            self.assertEqual(switch.picture_colour(), themes.PALETTE['muted'])
        self.assertTrue(switch.bind('<space>'))                                     # the keyboard still turns it
        self.assertEqual(str(switch.cget('takefocus')), '1')
        self.assertEqual(str(switch.cget('highlightcolor')), __import__('retrorecomp.themes', fromlist=['PALETTE']).PALETTE['gold'])         # its gold ring when it has the focus

    def test_the_count_badge_stays_on_the_multiplayer_button(self):
        app = self.app
        app.nearby_count_changed(3)
        self.assertIsInstance(app.nearby_badge, tk.Label)
        self.assertIs(app.nearby_badge.master, app.multiplayer_button)
        self.assertEqual(app.nearby_badge.cget('text'), '3')
        app.nearby_count_changed(0)



def inks(picture):
    """The colours of the opaque pixels of a Pillow picture."""
    return {picture.getpixel((x, y))[:3] for x in range(picture.width) for y in range(picture.height) if picture.getpixel((x, y))[3]}


def menu_entries(menu):
    """(label, state) of every command of a Tk menu."""
    last = menu.index('end')
    return [(menu.entrycget(index, 'label'), menu.entrycget(index, 'state'))
            for index in range(last + 1) if menu.type(index) == 'command'] if last is not None else []


class CoverOnlyInTheRightClick(ToolbarWindow):
    SHA = 'ab' * 32

    def queue_one_game(self):
        app = self.app
        item = BatchItem(Path('C:/roms/Alex Kidd.sms'), 'Alex Kidd', 'sms', self.SHA, 131072, video_hint='ntsc')
        app._insert_prepared({'item': item, 'status': 'waiting', 'result': None})
        app._finish_adding()
        row = next(iter(app.items))
        app.table.selection_set(row)
        return row

    def right_click_menu(self, row):
        app, taken = self.app, {}
        with patch('retrorecomp.gui_queue.popup_menu', side_effect=lambda menu, x, y: taken.setdefault('menu', menu)), \
                patch.object(app.table, 'identify_row', return_value=row):
            app.queue_menu(SimpleNamespace(y=5, x_root=0, y_root=0))
        return taken['menu']

    def test_no_cover_button_is_left_in_conversion_mode(self):
        app = self.app
        names = set(app.icon_names.values())
        for gone in ('choose_cover', 'auto_cover', 'play', 'memory', 'card_choose_cover'):
            self.assertNotIn(gone, names, gone)
        words = {app.tr(key) for key in ('choose_cover', 'auto_cover', 'play', 'cover_into_exe', 'memory', 'card_choose_cover')}
        buttons = [widget for widget in all_widgets(app.queue_area) if widget.winfo_class() in ('TButton', 'Button')]
        for button in buttons:
            self.assertNotIn(str(button.cget('text')), words)
        for gone in ('cover_button', 'auto_cover_button', 'play_button', 'memory_button'):
            self.assertFalse(hasattr(app, gone), gone)

    def test_the_cover_that_goes_into_the_exe_is_an_entry_of_the_right_click_menu(self):
        app = self.app
        row = self.queue_one_game()
        entries = dict(menu_entries(self.right_click_menu(row)))
        self.assertIn(app.tr('cover_into_exe'), entries)
        self.assertEqual(entries[app.tr('cover_into_exe')], 'normal')
        self.assertNotIn(app.tr('choose_cover'), entries)               # the old toolbar wording is gone
        self.assertNotIn(app.tr('play'), entries)                       # Play leaves conversion mode
        menu = self.right_click_menu(row)
        index = next(i for i in range(menu.index('end') + 1)
                     if menu.type(i) == 'command' and menu.entrycget(i, 'label') == app.tr('cover_into_exe'))
        with patch.object(app, 'choose_queue_covers') as picker:
            menu.invoke(index)
        picker.assert_called_once_with([row])

    def test_the_entry_opens_the_covers_picker_with_the_game(self):
        app = self.app
        row = self.queue_one_game()
        self.root.deiconify()
        app.choose_cover()
        self.root.update()
        try:
            self.assertTrue(app.cover_window.winfo_exists())
            self.assertIn(('row', row), app.cover_rows)
        finally:
            app.close_cover_window()

    def test_the_picker_searches_the_box_by_a_typed_title(self):
        """The merged covers work (R23): cover_title_entry in the picker's row, clean_typed on what is typed, Cards.online_cover."""
        app = self.app
        row = self.queue_one_game()
        self.root.deiconify()
        app.choose_cover()
        self.root.update()
        key = ('row', row)
        try:
            widgets = app.cover_rows[key]
            self.assertEqual(str(widgets['search'].cget('state')), 'normal')
            widgets['search'].invoke()                                     # the title field opens under the row
            self.root.update()
            self.assertIsNotNone(widgets['title_box'])
            self.assertEqual(widgets['title_text'].get(), 'Alex Kidd')     # starts with the game's title
            widgets['title_text'].set('  Alex   Kidd in\x07 Miracle World  ')
            picture = BytesIO()
            Image.new('RGBA', (30, 40), (20, 90, 200, 255)).save(picture, format='PNG')
            seen = {}

            def online_cover(cards, game, typed=''):
                seen.update(system=game.system, identity=game.identity, typed=typed)
                cards.set_cover(game, picture.getvalue(), override=True)
                return picture.getvalue()
            with patch('retrorecomp.game_details.Cards.online_cover', online_cover):
                widgets['title_go'].invoke()
                # the window's own drain (every 100 ms) hands the answer back to the row
                for _ in range(250):
                    self.root.update()
                    if app.cover_requests().entries[key].state == 'chosen':
                        break
                    time.sleep(0.02)
            self.assertEqual(seen, {'system': 'sms', 'identity': self.SHA, 'typed': 'Alex Kidd in Miracle World'})
            request = app.cover_requests().entries[key]
            self.assertEqual(request.state, 'chosen')                      # given to the row like a chosen file
            self.assertEqual(app.items[row].cover.name, 'cover.png')
            self.assertEqual(app.table.set(row, 'cover'), app.tr('chosen'))
            self.assertIsNone(widgets['title_box'])
        finally:
            app.close_cover_window()

    def test_the_compiled_games_list_names_the_same_entry(self):
        app = self.app
        self.with_games(GAMES)
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
        view = app.compiled_view
        view.render()
        row = view.table.get_children()[0]
        taken = {}
        with patch('retrorecomp.compiled_games_view.popup_menu', side_effect=lambda menu, x, y: taken.setdefault('menu', menu)),                 patch.object(view.table, 'identify_row', return_value=row):
            view.context_menu(SimpleNamespace(y=5, x_root=0, y_root=0))
        labels = [label for label, _ in menu_entries(taken['menu'])]
        self.assertIn(app.tr('cover_into_exe'), labels)
        self.assertNotIn(app.tr('card_choose_cover'), labels)

    def test_a_search_that_finds_nothing_says_so_on_the_row(self):
        app = self.app
        row = self.queue_one_game()
        self.root.deiconify()
        app.choose_cover()
        self.root.update()
        key = ('row', row)
        try:
            app.cover_title_toggle(key)
            asked = SimpleNamespace(system='sms', identity=self.SHA, title='Alex Kidd', report='')
            app.cover_title_done(key, asked, 'No front cover found')
            self.assertEqual(app.cover_requests().entries[key].state, 'failed')
            self.assertIsNone(app.items[row].cover)
        finally:
            app.close_cover_window()


class KnowledgeBook(ToolbarWindow):
    """Sheet 02 (6 December 2026): one white book with an arrow going in (drawing B), no Knowledge window, the four choices in a
    small menu; Report a problem a plain light pictogram with no frame and no yellow."""

    def open_menu(self):
        app, taken = self.app, {}
        with patch('retrorecomp.gui_sharing.popup_menu', side_effect=lambda menu, x, y: taken.setdefault('menu', menu)):
            app.knowledge_button.invoke()
        return taken['menu']

    def test_knowledge_is_one_white_book_with_an_arrow_like_the_other_pictograms(self):
        from retrorecomp import gui_icons
        from retrorecomp.themes import PALETTE as COLORS
        app = self.app
        self.assertIn('book_in', gui_icons.GLYPHS)
        button = app.knowledge_button
        self.assertEqual(str(button.cget('compound')), 'image')
        normal, disabled = app.button_images[('book_in', False)]
        self.assertEqual(tuple(str(part) for part in button.cget('image')[:3:2]), (str(normal), str(disabled)))
        # drawn in the text colour of the toolbar's other pictograms, never the accent
        seen = []
        real = gui_icons.glyph_picture
        with patch('retrorecomp.gui_window.glyph_picture', side_effect=lambda master, symbol, colour, **k: seen.append((symbol, colour)) or real(master, symbol, colour, **k)):
            app.button_images.pop(('book_in', False))
            app.decorate_button(button, 'book_in')
        self.assertEqual(seen[:2], [('book_in', COLORS['text']), ('book_in', COLORS['disabled'])])
        picture = gui_icons.draw_glyph('book_in', COLORS['text'])
        self.assertEqual(inks(picture), {tuple(int(COLORS['text'][i:i + 2], 16) for i in (1, 3, 5))})
        self.assertNotEqual(COLORS['text'], COLORS['gold'])
        self.assertEqual(picture.size, (24, 24))
        hint = next(h for h in app.tooltips if h.widget is button)
        self.assertEqual(hint.text(), app.tr('knowledge') + '\n' + app.tr('tip_knowledge'))

    def test_a_click_shows_the_four_choices_directly_and_opens_no_window(self):
        app = self.app
        toplevels = lambda: [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]
        before = toplevels()
        with patch('retrorecomp.gui_sharing.SENDING_AVAILABLE', True), \
                patch.object(app, 'import_knowledge') as imported, patch.object(app, 'export_knowledge') as exported, \
                patch.object(app, 'sync_shared_base') as synced, patch.object(app, 'show_library') as memory:
            menu = self.open_menu()
            self.assertEqual(toplevels(), before)                          # no Knowledge window
            entries = menu_entries(menu)
            # the update first, in gold and bold (the owner's request of 28 November 2026), then the other three
            self.assertEqual([label for label, _ in entries], [app.tr('knowledge_sync'), app.tr('knowledge_import'),
                                                              app.tr('knowledge_export'), app.tr('memory')])
            self.assertEqual({state for _, state in entries}, {'normal'})
            for index, action in enumerate((synced, imported, exported, memory)):
                menu.invoke(index)
                action.assert_called_once_with()                           # the action that was already there
        self.assertEqual(menu.type('end'), 'command')

    def test_the_update_entry_waits_for_the_service(self):
        app = self.app
        with patch('retrorecomp.gui_sharing.SENDING_AVAILABLE', False):
            entries = dict(menu_entries(self.open_menu()))
        self.assertEqual(entries[app.tr('knowledge_sync')], 'disabled')
        self.assertEqual(entries[app.tr('knowledge_import')], 'normal')

    def test_the_menu_follows_the_language(self):
        app = self.app
        app.language = 'fr'
        app.refresh_language()
        labels = [label for label, _ in menu_entries(self.open_menu())]
        self.assertEqual(labels[1], 'Importer des découvertes…')
        self.assertEqual(labels[-1], 'Mémoire des jeux')

    def test_report_a_problem_is_a_plain_light_pictogram_with_no_frame_and_no_yellow(self):
        from retrorecomp import gui_icons
        from retrorecomp.themes import PALETTE as COLORS
        app = self.app
        button = app.report_button
        self.assertEqual(str(button.cget('style')), 'Plain.Toolbar.TButton')
        self.assertEqual(str(button.cget('compound')), 'image')
        self.assertTrue(button.cget('text'))                                # kept for the screen reader
        style = app.style
        for option in ('bordercolor', 'lightcolor', 'darkcolor', 'background'):
            self.assertEqual(style.lookup('Plain.Toolbar.TButton', option), COLORS['background'], option)   # no frame at rest
        for option in ('background', 'bordercolor', 'lightcolor', 'darkcolor'):
            for state in (['active'], ['pressed'], ['active', 'focus']):
                self.assertNotEqual(style.lookup('Plain.Toolbar.TButton', option, state), COLORS['gold'], (option, state))
                self.assertNotEqual(style.lookup('Plain.Toolbar.TButton', option, state), COLORS['gold_hover'], (option, state))
        self.assertEqual(style.lookup('Plain.Toolbar.TButton', 'bordercolor', ['active']), COLORS['hover'])   # a light highlight
        rest, disabled = app.button_images[('report', 'plain')]
        lit = app.button_images[('report', 'plain-lit')][0]
        self.assertEqual(tuple(str(part) for part in button.cget('image')[:3:2]), (str(rest), str(disabled)))
        button.event_generate('<Enter>')                                     # under the pointer: the text colour, not the accent
        self.assertEqual(str(button.cget('image')[0]), str(lit))
        button.event_generate('<Leave>')
        self.assertEqual(str(button.cget('image')[0]), str(rest))
        seen = set()
        for colour in (COLORS['muted'], COLORS['text']):
            seen |= inks(gui_icons.draw_glyph('report', colour))
        gold = tuple(int(COLORS['gold'][i:i + 2], 16) for i in (1, 3, 5))
        self.assertNotIn(gold, seen)
        hint = next(h for h in app.tooltips if h.widget is button)
        self.assertEqual(hint.text(), app.tr('report_title') + '\n' + app.tr('tip_report_problem'))


class CompiledGamesConsoleFilter(ToolbarWindow):
    def test_a_console_chosen_by_its_label_shows_its_games_only(self):
        # review of 7 December 2026: the list is alphabetical, the filter must find the machine by its label, never its position
        from retrorecomp.compiled_games import Game
        from retrorecomp.console_menu import menu_label
        from retrorecomp.gui_common import PROFILES
        app = self.app
        fake = [Game(f'C:/games/{p.id}/{p.id}.exe', p.id, f'{i:064x}', f'Game of {p.id}')
                for i, p in enumerate(PROFILES)]
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
            self.root.update()
            view = app.compiled_view
            try:
                with patch.object(view.inventory, 'snapshot', return_value=list(fake)):
                    for profile in (next(p for p in PROFILES if p.id == 'psx'), next(p for p in PROFILES if p.id == 'sms'), PROFILES[0]):
                        view.consoles.set(menu_label(profile))
                        view.render()
                        self.assertEqual({view.rows[row].system for row in view.rows}, {profile.id}, menu_label(profile))
                    view.consoles.current(0)                                      # all consoles
                    view.render()
                    self.assertEqual(len(view.rows), len(PROFILES))
            finally:
                app.toggle_compiled_games()
                self.root.update()


if __name__ == '__main__':
    unittest.main()
