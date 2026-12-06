"""Conversion mode's window, as Arthur chose it on 6 December 2026 (sheet 01, version C): the left panel with its big drawn buttons,
the one place of the window's information text, the small spinning circle (the same in Play mode), the log folded by default, and the
« Visible » toggle beside Multiplayer. The real window is built withdrawn, its data in a temporary folder: no ROM, no game."""
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from retrorecomp.gui_spinner import Spinner
from retrorecomp.gui_toggle import Toggle
from tests.test_toolbar import ToolbarWindow, all_widgets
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
                 if 'textvariable' in widget.keys() and str(widget.cget('textvariable')) == str(app.info)]
        self.assertEqual(shown, [app.info_label])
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
        for button in (app.start_button, app.selected_button, app.stop_button, app.retry_button):
            self.assertTrue(button.winfo_ismapped())
            self.assertLess(button.winfo_rootx(), app.table.winfo_rootx())
        self.assertGreater(app.start_button.winfo_reqheight(), app.selected_button.winfo_reqheight())
        self.assertGreater(app.log_pane.winfo_rooty(), app.table.winfo_rooty())

    def test_the_log_is_folded_by_default_and_the_player_pulls_it_open(self):
        app = self.app
        show(self.root, app)
        for _ in range(3):
            self.root.update()
        self.assertTrue(app.log_is_folded())
        self.assertTrue(app.log_handle.winfo_ismapped())            # its caption stays
        app.log_toggle()
        self.root.update()
        self.assertFalse(app.log_is_folded())
        self.assertGreater(app.log_height(), 80)
        self.assertTrue(app.log.winfo_ismapped())
        app.log_toggle()
        self.root.update()
        self.assertTrue(app.log_is_folded())
        # a click on the caption does the same
        app.log_caption.event_generate('<Button-1>', x=2, y=2)
        self.root.update()
        self.assertFalse(app.log_is_folded())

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

    def test_the_panel_follows_the_language(self):
        app = self.app
        app.language = 'fr'
        app.refresh_language()
        self.assertEqual(app.start_button.cget('text'), 'Tout convertir')
        self.assertEqual(app.log_caption.cget('text'), app.tr('log_pane'))
        self.assertEqual(app.visible_switch.cget('text'), app.tr('mp_visible'))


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

    def test_its_knob_moves_to_the_right_when_on(self):
        app = self.app
        switch = app.visible_switch
        knob = lambda: max(switch.track.coords(item)[0] for item in switch.track.find_all() if switch.track.type(item) == 'oval')
        off = knob()
        app.visible_var.set(True)
        self.assertGreater(knob(), off)
        app.visible_var.set(False)
        self.assertEqual(knob(), off)

    def test_the_count_badge_stays_on_the_multiplayer_button(self):
        app = self.app
        app.nearby_count_changed(3)
        self.assertIsInstance(app.nearby_badge, tk.Label)
        self.assertIs(app.nearby_badge.master, app.multiplayer_button)
        self.assertEqual(app.nearby_badge.cget('text'), '3')
        app.nearby_count_changed(0)


if __name__ == '__main__':
    unittest.main()
