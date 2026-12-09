"""The converter's toolbar (retrorecomp/gui.py, gui_collection.py, gui_window.py): the buttons that show only their
picture, the New paths button (its red dot and its list of games), the problem report button, and the way Front-end and
Multiplayer stand apart. The real window is built withdrawn, its data in a temporary folder: no ROM, no game."""
import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import gui_welcome
from retrorecomp.compiled_games import Game
from retrorecomp.gui import Application
from tools.gui_patching import keep_window_data_in, patch_gui, keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


def game(title, system='gb', index=0):
    return Game(f'C:/games/{system}/{title}.exe', system, f'{index:02x}' * 32, title, status='new_hints', hints=2)


GAMES = [game('Sonic 2', 'md', 1), game('Super Mario Land', 'gb', 2), game('Contra', 'nes', 3),
         game('Alex Kidd', 'sms', 4), game('Street Fighter II', 'snes', 5)]


class ToolbarWindow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name).resolve()
        keep_window_data_in(self, folder / 'datas')
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        with patch_gui('load_preferences', return_value={'language': 'en'}), \
                patch_gui('preferred_games_root', return_value=(folder / 'exports', False)), \
                patch.object(Application, 'tip_first', return_value=0) as tip_first:      # the start's tip, fixed: layouts repeat
            self.app = Application(self.root)
        self.tip_first = tip_first
        self.root.update_idletasks()
        self.addCleanup(self.close_window)

    def close_window(self):
        # Every pending timer is cancelled through the widget that owns its command (as test_dropfiles does), so that
        # destroying the window finds no command still scheduled.
        owners = {name: widget for widget in all_widgets(self.root) for name in (widget._tclCommands or [])}
        for job in self.root.tk.call('after', 'info'):
            command = self.root.tk.call('after', 'info', job)[0]
            owners.get(command, self.root).after_cancel(job)
        self.root.destroy()

    def with_games(self, games):
        """The collection holds `games` as games with new paths (the button counts them)."""
        patcher = patch.object(self.app.compiled_inventory, 'snapshot', return_value=games)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app.update_new_paths()

    def dialog(self, act, games=GAMES):
        """Open the list for `games`; `act(window, boxes)` plays the user's part before the window closes (it must close
        it, as a button does). Returns what the dialog returned."""
        def wait(window):
            self.root.update()
            act(window, [w for w in all_widgets(window) if w.winfo_class() == 'TCheckbutton'])
            self.assertFalse(window.winfo_exists())
        with patch.object(self.root, 'wait_window', side_effect=wait):
            return self.app.new_paths_dialog(games)


def all_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from all_widgets(child)


def pressed(window, text):
    button = next(w for w in all_widgets(window) if w.winfo_class() == 'TButton' and w.cget('text') == text)
    button.invoke()
    return button


class PicturesOnly(ToolbarWindow):
    def test_options_knowledge_and_front_end_show_only_their_picture_and_keep_text_and_hint(self):
        app = self.app
        hints = {id(hint.widget): hint.text() for hint in app.tooltips}
        for button, name, tip in ((app.options_button, 'options', 'tip_options'),
                                  (app.knowledge_button, 'knowledge', 'tip_knowledge'),
                                  (app.front_end_button, 'front_end', 'tip_front_end'),
                                  (app.report_button, 'report_title', 'tip_report_problem')):
            self.assertEqual(str(button.cget('compound')), 'image', name)
            self.assertTrue(button.cget('text'), name)               # kept for the screen reader
            self.assertEqual(hints[id(button)], app.tr(name) + '\n' + app.tr(tip))

    def test_front_end_and_multiplayer_stand_in_the_middle_with_the_accent_style(self):
        app = self.app
        self.root.deiconify()
        self.root.geometry('1300x700+0+0')
        self.root.update()
        self.root.withdraw()
        centre = app.toolbar_centre
        self.assertIn(centre, app.toolbar.pack_slaves())
        self.assertIs(app.front_end_button.master, centre)
        self.assertIs(app.multiplayer_button.master, centre)
        for button in (app.front_end_button, app.multiplayer_button):
            self.assertEqual(str(button.cget('style')), 'Centre.Feature.Toolbar.TButton')   # the accent, a bit larger
        self.assertEqual(str(app.options_button.cget('style')), 'Toolbar.TButton')
        # Left of the rarely used buttons, right of the view's, not stuck to either side.
        left = app.new_paths_buttons[0].winfo_rootx() + app.new_paths_buttons[0].winfo_width()
        right = app.knowledge_button.winfo_rootx()
        self.assertGreater(app.front_end_button.winfo_rootx(), left + 20)
        self.assertLess(app.multiplayer_button.winfo_rootx() + app.multiplayer_button.winfo_width(), right - 20)
        self.assertLess(app.front_end_button.winfo_rootx(), app.multiplayer_button.winfo_rootx())   # Front-end first
        # Front-end's picture is Arthur's « F3 » (four covers, one lit, a small pad), drawn at FEATURE_SIZE by the smooth helper
        from retrorecomp.gui_drawing import FEATURE_SIZE
        from retrorecomp.gui_icons import GLYPHS
        self.assertIn('front_end', GLYPHS)
        picture = app.button_images[('front_end', 'feature')][0]
        self.assertEqual((picture.width(), picture.height()), (FEATURE_SIZE, FEATURE_SIZE))
        self.assertEqual(app.front_end_button.cget('image')[0], str(picture))
        # Multiplayer's: two players, the one in front on the left (Arthur's « P2, inversé »)
        self.assertIn('players', GLYPHS)
        players = app.button_images[('players', 'feature')][0]
        self.assertEqual(app.multiplayer_button.cget('image')[0], str(players))
        # a bit larger than the small buttons (Arthur, 20 Nov 2026); Convert is larger still since 29 Nov 2026
        for small in (app.options_button,):
            for button in (app.front_end_button, app.multiplayer_button):
                self.assertGreater(button.winfo_reqheight(), small.winfo_reqheight())

    def test_the_toolbar_pictures_follow_the_screen_up_to_125_percent(self):
        from retrorecomp.ui_fonts import toolbar_scale
        root = self.root
        before = float(root.tk.call('tk', 'scaling'))
        try:
            for factor, expected in ((1.0, 1.0), (1.2, 1.2), (1.5, 1.25), (2.0, 1.25)):
                root.tk.call('tk', 'scaling', 96 / 72 * factor)
                self.assertAlmostEqual(toolbar_scale(root), expected, places=2)
        finally:
            root.tk.call('tk', 'scaling', before)

    def test_convert_s_picture_is_drawn_at_each_scale_of_its_own(self):
        """Each toolbar scale gets Convert's picture drawn at its own size (40 px at 100 %, 50 at 125 %: form B, 3 December 2026), never a resampled one."""
        from retrorecomp import gui_icons
        root = self.root
        before = float(root.tk.call('tk', 'scaling'))
        try:
            for factor, side in ((1.0, 40), (1.25, 50), (2.0, 50)):
                root.tk.call('tk', 'scaling', 96 / 72 * factor)
                picture = gui_icons.hero_picture(root, gui_icons.HERO_CONVERT, '#d4a737')
                self.assertEqual((picture.width(), picture.height()), (side, side))
        finally:
            root.tk.call('tk', 'scaling', before)

    def test_the_switch_shows_and_names_where_a_click_leads(self):
        from retrorecomp.branding import ICON_PATHS
        app = self.app
        for name in ('switch_compiled', 'switch_queue'):
            self.assertIn(name, ICON_PATHS)
        button = app.compiled_button
        hint = next(h for h in app.tooltips if h.widget is button)
        self.assertEqual(str(button.cget('compound')), 'image')
        self.assertEqual(button.cget('image')[0], str(app.button_images[('switch', 'games')][0]))   # « la chaîne »
        self.assertEqual(button.cget('text'), app.tr('compiled_games'))          # the name stays on the widget
        self.assertEqual(hint.text(), app.tr('compiled_games') + '\n' + app.tr('tip_compiled_games'))
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
        self.assertEqual(button.cget('image')[0], str(app.button_images[('switch', 'queue')][0]))
        # One picture of where a click leads (Arthur, 29 Nov 2026): the game ready to play in the queue (it leads to Compiled
        # Games), the cartridge in Compiled Games; the same size, in the theme's accent; the button keeps one width in both views.
        games, queue = (app.button_images[('switch', variant)][0] for variant in ('games', 'queue'))
        self.assertEqual((games.width(), games.height()), (queue.width(), queue.height()))
        self.assertEqual(queue.width(), queue.height())
        self.assertGreaterEqual(queue.height(), 30)
        self.assertEqual(button.cget('text'), app.tr('conversion_queue'))
        self.assertEqual(hint.text(), app.tr('conversion_queue') + '\n' + app.tr('tip_conversion_queue'))
        self.assertEqual(str(button.cget('style')), 'Compiled.Toolbar.TButton')   # a toggle: dark, gold dashed border
        self.assertEqual(str(app.style.lookup('Compiled.Toolbar.TButton', 'rrdash')), '1')

    def test_the_queue_buttons_show_only_their_picture_and_keep_name_hint_and_a_readable_disabled_state(self):
        app = self.app
        hints = {id(hint.widget): hint.text() for hint in app.tooltips}
        # Add ROMs stays on the toolbar; the four big buttons of the left panel carry their word drawn under their picture
        # (sheet 01 C, 6 December 2026); there is no cover, automatic cover, Play or Game memory button in this mode any more.
        for button, name, tip in ((app.add_roms_button, 'add_roms', 'tip_add_roms'),
                                  (app.open_folder_button, 'open_folder', 'tip_open_folder')):
            self.assertEqual(str(button.cget('compound')), 'image', name)
            self.assertEqual(hints[id(button)], app.tr(name).rstrip('…') + '\n' + app.tr(tip))
        for gone in ('cover_button', 'auto_cover_button', 'play_button', 'memory_button', 'detail_row'):
            self.assertFalse(hasattr(app, gone), gone)
        pictures = {}
        for button, name, tip, symbol, word in (
                (app.start_button, 'start', 'tip_start', 'convert_fan', 'start_all_word'),
                (app.selected_button, 'start_selected', 'tip_start_selected', 'convert_one', 'start_word'),
                (app.stop_button, 'stop', 'tip_stop', 'stop', 'stop'),
                (app.retry_button, 'retry', 'tip_retry', 'retry_failed', 'retry_word')):
            self.assertEqual(str(button.cget('compound')), 'image', name)      # the word is drawn in the picture
            self.assertEqual(button.cget('text'), app.tr(word))
            self.assertEqual(hints[id(button)], app.tr(name).rstrip('…') + '\n' + app.tr(tip))
            normal, disabled = app.button_images[(symbol, 'panel')]
            image = button.cget('image')
            self.assertEqual((str(image[0]), str(image[1]), str(image[2])), (str(normal), 'disabled', str(disabled)), name)  # greyed, never hidden
            self.assertEqual((normal.width(), normal.height()), (disabled.width(), disabled.height()), name)
            self.assertIs(button.master if button.master is app.side_panel else button.master.master, app.side_panel)
            pictures[name] = str(normal)
        # Every item of the queue against the selected rows: two different pictures.
        self.assertNotEqual(pictures['start'], pictures['start_selected'])
        self.assertEqual(str(app.start_button.cget('style')), 'Convert.Toolbar.TButton')   # the accent outline
        # Add ROMs is the queue's main button as Play is Compiled Games': a 24 px picture (Arthur, 29 Nov 2026), on the plain dark
        # button of the row with a light picture (3 December 2026: gold is Convert's alone)
        self.assertEqual(str(app.add_roms_button.cget('style')), 'Toolbar.TButton')
        from retrorecomp.gui_drawing import HERO_SIZE
        picture = app.button_images[('add_roms', 'hero')][0]
        self.assertEqual((picture.width(), picture.height()), (HERO_SIZE, HERO_SIZE))
        self.assertEqual(app.add_roms_button.winfo_reqheight(), app.add_folder_button.winfo_reqheight())

    def test_open_folder_stands_at_the_top_left_of_new_paths_in_both_modes(self):
        """Arthur, 6 December 2026 (U3): Open folder moved up beside New paths; it shows in the queue and in Compiled Games."""
        app = self.app
        self.root.deiconify()
        self.root.geometry('1300x700+0+0')
        self.root.update()
        self.assertIs(app.open_folder_button.master, app.toolbar)
        slaves = app.toolbar.pack_slaves()
        self.assertEqual(slaves.index(app.new_paths_buttons[0]), slaves.index(app.open_folder_button) + 1)   # just left of it
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
        self.root.update()
        self.assertTrue(app.open_folder_button.winfo_ismapped())                  # still there in Play mode
        self.assertGreater(app.open_folder_button.winfo_rootx(), app.compiled_button.winfo_rootx())
        with patch('retrorecomp.gui_conversion.open_local') as opened:
            app.open_folder_button.invoke()
        opened.assert_called_once()
        self.root.withdraw()

    def test_help_explains_multiplayer_with_the_window_s_own_mode_names_and_its_guide(self):
        """Arthur, 20 Nov 2026: Help gets a Multiplayer section (local network, Internet, a VPN between friends, the same game
        in the same version, the controller modes) and a link to docs/MULTIPLAYER.md."""
        from retrorecomp.gui_common import MULTIPLAYER_URL
        app = self.app
        with patch('retrorecomp.gui_window.webbrowser.open_new_tab') as browser:
            app.show_help()
            self.addCleanup(lambda: app.help_window.winfo_exists() and app.help_window.destroy())
            self.root.update_idletasks()
            texts = {str(widget.cget('text')) for widget in all_widgets(app.help_window)
                     if widget.winfo_class() in ('Label', 'TButton')}
            for key in ('help_mp_title', 'help_mp_intro', 'help_mp_local', 'help_mp_internet', 'help_mp_vpn',
                        'mp_sharing_per_player', 'mp_sharing_everyone', 'mp_sharing_turns', 'help_mp_link_note', 'help_mp_guide'):
                self.assertIn(app.tr(key), texts, key)
            # three modes, never the link cable as a fourth (Arthur, 20 Nov 2026): it is said under one controller per player
            self.assertNotIn(app.tr('mp_sharing_link'), texts)
            self.assertIn('Tailscale', app.tr('help_mp_vpn_text'))
            self.assertIn('24611', app.tr('help_mp_internet_text'))
            guide = next(widget for widget in all_widgets(app.help_window)
                         if widget.winfo_class() == 'TButton' and str(widget.cget('text')) == app.tr('help_mp_guide'))
            guide.invoke()
        browser.assert_called_once_with(MULTIPLAYER_URL)
        self.assertTrue(MULTIPLAYER_URL.endswith('/docs/MULTIPLAYER.md'))

    def test_help_opens_at_most_three_fifths_of_the_screen_and_keeps_the_player_s_size(self):
        # Arthur, 7 December 2026: it opened as tall as the screen; its content scrolls
        from retrorecomp.dialogs import screen_room
        from retrorecomp.gui_window import HELP_SCREEN_SHARE
        app = self.app
        app.help_size = None
        self.root.deiconify()                     # mapped (invisible: keep_windows_invisible), so the dialog has a size
        self.addCleanup(self.root.withdraw)
        app.show_help()
        window = app.help_window
        self.root.update()
        _room_width, room_height = screen_room(app.app)
        self.assertLessEqual(window.winfo_height(), round(room_height * HELP_SCREEN_SHARE) + 4)
        self.assertIsNone(app.help_size)                                      # the opening size is not the player's
        window.geometry(f'{window.winfo_width() + 30}x{window.winfo_height() - 40}')
        self.root.update()
        wanted = (window.winfo_width(), window.winfo_height())
        self.assertEqual(app.help_size, wanted)
        with patch('retrorecomp.gui_window.save_preferences') as saved:
            window.destroy()
            self.root.update()
        saved.assert_called_once()
        self.assertEqual(saved.call_args[0][0]['help_window_size'], list(wanted))
        app.show_help()                                                       # it opens again at the player's size
        self.addCleanup(lambda: app.help_window.winfo_exists() and app.help_window.destroy())
        self.root.update()
        self.assertEqual((app.help_window.winfo_width(), app.help_window.winfo_height()), wanted)
        app.help_size = None

    def test_the_main_buttons_of_a_row_share_one_style_and_play_keeps_its_neighbours_size(self):
        app = self.app
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
        self.root.update_idletasks()
        play = app.compiled_view.play_button
        self.assertEqual(str(play.cget('style')), 'Toolbar.TButton')
        # Back to the size of the other toolbar buttons (Arthur, 29 Nov 2026): as large as the queue's gold Add ROMs, as tall
        # as its neighbours, with a larger picture than theirs.
        self.assertEqual((play.winfo_reqwidth(), play.winfo_reqheight()),
                         (app.add_roms_button.winfo_reqwidth(), app.add_roms_button.winfo_reqheight()))
        for neighbour in (app.compiled_view.scan_button, app.compiled_view.add_button):
            self.assertEqual(play.winfo_reqheight(), neighbour.winfo_reqheight())
        from retrorecomp.gui_icons import HERO_PLAY
        picture = app.button_images[(HERO_PLAY, 'hero')][0]
        self.assertEqual(picture.width(), app.button_images[('refresh', False)][0].width())    # the same 24 px picture
        # Convert all (sheet 01 C, 6 December 2026): the largest of the panel's four, set apart by its solid accent outline; each
        # button carries its picture with its word under it.
        start = app.start_button
        for neighbour in (app.selected_button, app.stop_button, app.retry_button):
            self.assertGreater(start.winfo_reqheight(), neighbour.winfo_reqheight())
        self.assertGreater(app.selected_button.winfo_reqheight(), app.stop_button.winfo_reqheight())
        style = app.style
        for option in ('background', 'lightcolor', 'darkcolor'):
            self.assertEqual(style.lookup('Convert.Toolbar.TButton', option), style.lookup('Toolbar.TButton', option), option)
        from retrorecomp.themes import PALETTE as COLORS
        self.assertEqual(style.lookup('Convert.Toolbar.TButton', 'bordercolor'), COLORS['gold'])
        self.assertNotEqual(style.lookup('Toolbar.TButton', 'bordercolor'), COLORS['gold'])
        self.assertEqual(str(style.lookup('Convert.Toolbar.TButton', 'rrline')), '2')
        normal, disabled = app.button_images[('convert_fan', 'panel')]
        small = app.button_images[('stop', False)][0]
        self.assertGreater(normal.width(), small.width())                                      # a bigger picture
        self.assertEqual((normal.width(), normal.height()), (disabled.width(), disabled.height()))

    def test_every_pictogram_of_the_window_is_one_24_px_set_and_the_buttons_keep_their_size(self):
        """Arthur, 29 Nov 2026: every pictogram drawn as Convert and Add ROMs are, 24 px in a 36 x 34 button."""
        from retrorecomp import gui_icons
        from retrorecomp.ui_fonts import toolbar_scale
        app = self.app
        convert_side = round(gui_icons.CONVERT_SIZE * toolbar_scale(self.root))      # 40 at 96 dpi, the screen's scale otherwise
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
            app.toggle_compiled_games()
        app.update_new_paths()
        app.update_news = {'software': object(), 'base': None}
        app.refresh_update_badge()
        self.root.update_idletasks()
        for (symbol, flag), (normal, disabled) in app.button_images.items():
            if symbol == 'switch':
                continue
            if flag == 'panel':                     # the left panel's big buttons: picture and word, larger than the set's 24 px
                self.assertTrue(symbol in gui_icons.GLYPHS or symbol in gui_icons.HERO_DRAWERS, (symbol, 'is not of the set'))
                self.assertGreater(normal.width(), 24, symbol)
                continue
            if symbol == 'discord':                 # Discord's own brand picture, never redrawn: the box of the set only
                self.assertEqual((normal.width(), normal.height()), (24, 24))
                continue
            self.assertTrue(symbol in gui_icons.GLYPHS or symbol in gui_icons.HERO_DRAWERS, (symbol, 'is not of the set'))
            for picture in (normal, disabled):
                if symbol == gui_icons.HERO_CONVERT:     # the picture, its word under it (form B)
                    self.assertTrue(picture.width() >= convert_side and convert_side + 8 < picture.height() < convert_side + 24, symbol)
                    continue
                self.assertEqual((picture.width(), picture.height()), (24, 24), symbol)
        small = [app.new_paths_buttons[0], app.add_folder_button, app.options_button, app.knowledge_button, app.discord_button,
                 app.update_button, app.credits_button, app.help_button, app.open_folder_button]
        sizes = {(button.winfo_reqwidth(), button.winfo_reqheight()) for button in small}
        self.assertEqual(len(sizes), 1, sizes)                       # one size for the whole set, as before (36 x 34)
        width, height = sizes.pop()
        # The frameless report button (no frame, no side padding, Arthur 7 Dec 2026): the set's height, 6 narrower.
        self.assertEqual((app.report_button.winfo_reqwidth(), app.report_button.winfo_reqheight()), (width - 6, height))
        self.assertLessEqual(height, 36)
        self.assertEqual(app.add_roms_button.winfo_reqheight(), height)
        self.assertEqual(str(app.help_button.cget('compound')), 'image')
        self.assertEqual(app.help_button.cget('text'), '?')                                 # kept for the screen reader

    def test_the_video_word_is_a_small_screen_with_its_hint(self):
        app = self.app
        label = app.video_label
        self.assertEqual(str(label.cget('compound')), 'image')
        self.assertEqual(label.cget('text'), app.tr('video_timing'))
        hint = next(h for h in app.tooltips if h.widget is label)
        self.assertEqual(hint.text(), app.tr('video_timing') + '\n' + app.tr('tip_video_timing'))
        self.assertTrue(app.video_icon.width() > 0)                              # held, so Tk keeps it

    def test_the_names_follow_the_language_even_when_another_string_shares_the_text(self):
        # « Stop » is also the text of another string in some language: the reverse map of refresh_language could take it.
        app = self.app
        for code in ('ru', 'fr', 'de', 'en'):
            app.language = code
            app.refresh_language()
            self.assertEqual(app.stop_button.cget('text'), app.tr('stop'), code)
            self.assertEqual(app.start_button.cget('text'), app.tr('start_all_word'), code)
            self.assertEqual(app.selected_button.cget('text'), app.tr('start_word'), code)
            self.assertEqual(app.retry_button.cget('text'), app.tr('retry_word'), code)
            self.assertEqual(app.video_label.cget('text'), app.tr('video_timing'), code)

    def test_pause_stop_and_retry_show_a_bigger_picture_alone_with_their_name_in_the_hint(self):
        # Arthur, 7 December 2026: no word under the three small buttons, their picture bigger, filling the button; the name
        # stays the button's text (screen reader) and starts its hint, in every interface language; a greyed face when disabled.
        from retrorecomp.gui_panel import PANEL_BUTTONS, PANEL_MIN, scaled
        from retrorecomp.ui_fonts import toolbar_scale
        app = self.app
        sizes = {attribute: (size, worded) for attribute, _n, _w, size, _g, worded in PANEL_BUTTONS}
        self.assertEqual({a for a, (_s, worded) in sizes.items() if not worded}, {'pause_button', 'stop_button', 'retry_button'})
        side = round(26 * toolbar_scale(app.app))
        for code in ('en', 'fr', 'de', 'ja'):
            app.language = code
            app.refresh_language()
            app.app.update_idletasks()        # the panel keeps its least width: its text never narrower than before
            self.assertGreaterEqual(app.panel_big.winfo_reqwidth() + app.panel_small.winfo_reqwidth(),
                                    scaled(app.app, PANEL_MIN) - scaled(app.app, 6), code)
            for button, symbol, word, name in ((app.pause_button, 'pause', 'pause_word', 'pause_word'),
                                               (app.stop_button, 'stop', 'stop', 'stop'),
                                               (app.retry_button, 'retry_failed', 'retry_word', 'retry')):
                normal, disabled = app.button_images[(symbol, 'panel')]
                for picture in (normal, disabled):          # the picture alone: as high as wide, no word under it
                    self.assertEqual((picture.width(), picture.height()), (side, side), (code, symbol))
                self.assertGreater(side, round(18 * toolbar_scale(app.app)))          # bigger than with its word (18)
                self.assertEqual(str(button.cget('compound')), 'image')
                self.assertEqual(button.cget('text'), app.tr(word), code)
                self.assertTrue(next(h for h in app.tooltips if h.widget is button).text().startswith(app.tr(name)), (code, symbol))
        self.assertNotEqual(app.start_button.cget('text'), '')
        convert = app.button_images[('convert_fan', 'panel')][0]
        self.assertGreater(convert.height(), round(38 * toolbar_scale(app.app)) + 8)     # Convert all keeps its word under it
        app.language = 'en'
        app.refresh_language()

    def test_the_full_screen_button_is_a_picture_whose_hint_follows_its_state(self):
        app = self.app
        button = app.front_end_screen_button
        self.assertEqual(button.master, app.toolbar)                        # not in the middle pair
        self.assertEqual(button.winfo_manager(), '')                        # only while the front-end is open
        self.assertEqual(str(button.cget('compound')), 'image')
        hint = next(h for h in app.tooltips if h.widget is button)
        self.assertEqual(hint.text(), app.tr('front_end_fullscreen') + '\n' + app.tr('tip_front_end_fullscreen'))
        enter = str(button.cget('image')[0])
        app.front_end_fullscreen = True
        app.front_end_screen_picture()
        self.assertEqual(hint.text(), app.tr('front_end_window') + '\n' + app.tr('tip_front_end_fullscreen'))
        self.assertNotEqual(str(button.cget('image')[0]), enter)
        self.assertEqual(button.cget('text'), app.tr('front_end_window'))

    def test_play_game_in_compiled_games_is_the_same_gold_picture_with_its_hint_and_name(self):
        app = self.app
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
        button = app.compiled_view.play_button
        self.assertIs(button.master, app.collection_actions)
        self.assertEqual(str(button.cget('compound')), 'image')
        self.assertEqual(str(button.cget('style')), 'Toolbar.TButton')   # the plain button, its own drawing (3 December 2026)
        self.assertEqual(button.cget('text'), app.tr('play'))                          # the accessible name
        hint = next(h for h in app.tooltips if h.widget is button)
        self.assertEqual(hint.text(), app.tr('play') + '\n' + app.tr('tip_play'))
        from retrorecomp.gui_icons import HERO_PLAY
        normal, disabled = app.button_images[(HERO_PLAY, 'hero')]
        self.assertEqual(tuple(str(part) for part in button.cget('image')[:3:2]), (str(normal), str(disabled)))
        self.assertFalse(hasattr(app, 'play_button'))      # conversion mode has no Play game button any more (6 Dec 2026)
        app.language = 'fr'
        app.refresh_language()
        app.compiled_view.localize()
        self.assertEqual(button.cget('text'), 'Lancer le jeu')

    def test_the_welcome_message_types_at_140_characters_a_second(self):
        self.assertEqual(gui_welcome.MESSAGE_RATE, 140)


class NewPathsButton(ToolbarWindow):
    def button(self):
        return self.app.new_paths_buttons[0]

    def test_a_red_dot_shows_while_games_have_new_paths_and_goes_away_with_them(self):
        app, button = self.app, self.button()
        plain = app.button_images[('new_paths', False)][0]
        self.assertEqual(str(button.cget('image')[0]), str(plain))
        self.assertEqual(str(button.cget('state')), 'disabled')
        self.with_games(GAMES)
        badge = app.button_images[('new_paths', 'badge')][0]
        self.assertEqual(str(button.cget('image')[0]), str(badge))
        self.assertNotEqual(str(badge), str(plain))
        self.assertEqual(str(button.cget('state')), 'normal')
        self.assertEqual(str(button.cget('compound')), 'image')
        # The count is in the text kept on the widget and in the hint.
        self.assertIn('(5)', button.cget('text'))
        hint = next(h for h in app.tooltips if h.widget is button).text()
        self.assertTrue(hint.startswith(app.tr('recompile_new_paths', count=5) + '\n'))
        self.with_games([])
        self.assertEqual(str(button.cget('image')[0]), str(plain))
        self.assertEqual(str(button.cget('state')), 'disabled')
        # The same mechanism as the update button's dot (one helper, one cache).
        self.assertIs(app.button_images[('new_paths', 'badge')][0], badge)

    def test_the_dot_is_really_drawn_in_the_badge_colour(self):
        from retrorecomp.gui_drawing import BADGE_COLOR
        self.with_games(GAMES)
        from retrorecomp import gui_icons
        badge = gui_icons.draw_glyph('new_paths', '#e8e8e8', badge=BADGE_COLOR)
        plain = gui_icons.draw_glyph('new_paths', '#e8e8e8')
        self.assertEqual('#%02x%02x%02x' % badge.getpixel((19, 5))[:3], BADGE_COLOR)       # a solid dot, no half-tone
        self.assertEqual(badge.getpixel((19, 5))[3], 255)
        self.assertEqual(plain.getpixel((19, 5))[3], 0)                                   # the corner is free without it
        self.assertNotEqual(badge.tobytes(), plain.tobytes())
        self.assertEqual(self.app.button_images[('new_paths', 'badge')][0].width(), 24)

    def test_the_update_button_still_uses_the_same_dot(self):
        app = self.app
        app.update_news = {'software': object(), 'base': None}
        app.refresh_update_badge()
        self.assertIn(('download', 'badge'), app.button_images)
        self.assertEqual(str(app.update_button.cget('image')[0]), str(app.button_images[('download', 'badge')][0]))
        self.assertEqual(str(app.update_button.cget('compound')), 'image')
        app.update_news = {}
        app.refresh_update_badge()
        self.assertEqual(str(app.update_button.cget('image')[0]), str(app.button_images[('download', False)][0]))

    def test_the_button_opens_the_list_and_reconverts_only_what_was_ticked(self):
        app = self.app
        self.with_games(GAMES)
        seen = []

        def act(window, boxes):
            seen.append([box.cget('text') for box in boxes])
            boxes[1].invoke()
            boxes[3].invoke()
            pressed(window, app.tr('reconvert'))
        with patch.object(app, 'reconvert_games') as reconvert, patch.object(app, 'toggle_compiled_games'), \
                patch.object(self.root, 'wait_window', side_effect=lambda w: act(w, [x for x in all_widgets(w)
                                                                                    if x.winfo_class() == 'TCheckbutton'])):
            self.button().invoke()
        self.assertEqual(seen, [[g.title for g in GAMES]])
        reconvert.assert_called_once()
        self.assertEqual([g.title for g in reconvert.call_args.args[0]], ['Sonic 2', 'Contra', 'Street Fighter II'])
        self.assertEqual(reconvert.call_args.kwargs, {'skip_missing': True})

    def test_cancel_reconverts_nothing(self):
        app = self.app
        self.with_games(GAMES)
        with patch.object(app, 'reconvert_games') as reconvert:
            with patch.object(self.root, 'wait_window', side_effect=lambda w: pressed(w, app.tr('knowledge_cancel'))):
                self.button().invoke()
        reconvert.assert_not_called()

    def test_escape_and_closing_the_window_reconvert_nothing(self):
        app = self.app
        self.with_games(GAMES)
        with patch.object(app, 'reconvert_games') as reconvert:
            with patch.object(self.root, 'wait_window', side_effect=lambda w: w.event_generate('<Escape>')):
                self.button().invoke()
            with patch.object(self.root, 'wait_window', side_effect=lambda w: w.destroy()):
                self.button().invoke()
        reconvert.assert_not_called()

    def test_the_list_has_every_game_ticked_and_unticking_excludes_it(self):
        def act(window, boxes):
            self.assertEqual(len(boxes), 5)
            self.assertTrue(all(box.instate(['selected']) for box in boxes))
            boxes[2].invoke()
            self.assertFalse(boxes[2].instate(['selected']))
            pressed(window, self.app.tr('reconvert'))
        chosen = self.dialog(act)
        self.assertEqual([g.title for g in chosen], ['Sonic 2', 'Super Mario Land', 'Alex Kidd', 'Street Fighter II'])

    def test_with_nothing_ticked_reconvert_is_off(self):
        def act(window, boxes):
            go = next(w for w in all_widgets(window) if w.winfo_class() == 'TButton'
                      and w.cget('text') == self.app.tr('reconvert'))
            self.assertEqual(str(go.cget('state')), 'normal')
            for box in boxes:
                box.invoke()
            self.assertEqual(str(go.cget('state')), 'disabled')
            boxes[0].invoke()
            self.assertEqual(str(go.cget('state')), 'normal')
            pressed(window, self.app.tr('knowledge_cancel'))
        self.assertEqual(self.dialog(act), [])

    def test_many_games_scroll(self):
        many = [game(f'Game {index}', 'gb', index) for index in range(20)]

        def act(window, boxes):
            self.assertEqual(len(boxes), 20)
            self.assertTrue(any(w.winfo_class() == 'TScrollbar' for w in all_widgets(window)))
            pressed(window, self.app.tr('reconvert'))
        self.assertEqual(len(self.dialog(act, many)), 20)

    def test_the_closing_card_and_the_leaderboard_reconvert_the_games_they_chose_without_the_list(self):
        app = self.app
        with patch.object(app, 'new_paths_dialog') as listing, patch.object(app, 'reconvert_games') as reconvert, \
                patch.object(app, 'toggle_compiled_games'):
            app.recompile_new_paths(GAMES[:2])
        listing.assert_not_called()
        self.assertEqual([g.title for g in reconvert.call_args.args[0]], ['Sonic 2', 'Super Mario Land'])

    def test_nothing_opens_while_busy_or_without_games(self):
        app = self.app
        with patch.object(app, 'new_paths_dialog') as listing:
            app.choose_new_paths()                     # no game with new paths
            self.with_games(GAMES)
            app.busy = True
            app.choose_new_paths()
        listing.assert_not_called()


class HeroPictures(unittest.TestCase):
    """The hero buttons' pictures, drawn with Pillow (retrorecomp/gui_icons.py): no window needed."""

    def test_every_drawing_fills_its_size_keeps_a_transparent_background_and_differs_from_the_others(self):
        from retrorecomp import gui_icons
        seen = []
        for name in (*gui_icons.HERO_DRAWERS, *gui_icons.GLYPHS):
            for size in (26, 39):                                       # 96 dpi and a 150 % screen
                picture = gui_icons.draw_picture(name, '#191919', size)
                self.assertEqual((picture.mode, picture.size), ('RGBA', (size, size)), name)
                self.assertEqual(picture.getpixel((0, 0))[3], 0, name)      # the button's face shows through
                self.assertGreater(sum(1 for alpha in picture.getchannel('A').tobytes() if alpha > 200), size, name)
            seen.append(gui_icons.draw_picture(name, '#191919', 24).tobytes())
        self.assertEqual(len(set(seen)), len(seen))

    def test_a_hollow_triangle_is_hollow_and_the_greyed_look_is_the_same_drawing_in_grey(self):
        from retrorecomp import gui_icons
        for name in ('play_hollow_double',):
            dark = gui_icons.draw_picture(name, '#191919', 24)
            grey = gui_icons.draw_picture(name, '#777777', 24)
            for point in ((10, 11), (10, 12), (5, 12)):
                self.assertEqual(dark.getpixel(point)[3], 0, (name, point))   # inside both outlines: empty
            self.assertEqual(dark.getchannel('A').tobytes(), grey.getchannel('A').tobytes(), name)
            colours = {grey.getpixel((x, y))[:3] for x in range(24) for y in range(24) if grey.getpixel((x, y))[3]}
            self.assertEqual(colours, {(0x77, 0x77, 0x77)}, name)          # one readable grey, its edges smoothed by alpha

    def test_convert_is_a_cartridge_and_a_gear_in_the_theme_accent(self):
        from retrorecomp import gui_icons, themes
        for preset in themes.PRESETS:
            colour = themes.palette_of(preset)['gold']
            picture = gui_icons.draw_picture(gui_icons.HERO_CONVERT, colour, 32)
            left, top, right, bottom = picture.getchannel('A').point(lambda value: 255 if value >= 128 else 0).getbbox()
            self.assertGreaterEqual(min(right - left, bottom - top), 27, preset)                  # it fills the button
            colours = {picture.getpixel((x, y))[:3] for x in range(32) for y in range(32) if picture.getpixel((x, y))[3]}
            self.assertEqual(colours, {tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))}, preset)
            self.assertLess(picture.getpixel((11, 9))[3], 16, preset)          # the label window is hollow: the face shows
        self.assertFalse(hasattr(gui_icons, 'draw_convert'))                  # the wide picture is gone

    def test_the_switch_pictures_fill_one_box_in_the_theme_accent_with_no_gear(self):
        from retrorecomp import gui_icons, themes
        for preset in themes.PRESETS:
            colour = themes.palette_of(preset)['gold']
            rgb = tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
            boxes = {}
            for variant in ('games', 'queue'):
                picture = gui_icons.draw_switch(variant, colour)
                alpha = picture.getchannel('A').point(lambda value: 255 if value >= 128 else 0)    # half covered or more
                left, top, right, bottom = alpha.getbbox()
                boxes[variant] = (top, bottom)
                self.assertGreaterEqual(bottom - top, 0.85 * picture.height, (preset, variant))     # it fills the button
                colours = {picture.getpixel((x, y))[:3] for x in range(picture.width) for y in range(picture.height)
                           if picture.getpixel((x, y))[3]}
                self.assertEqual(colours, {rgb}, (preset, variant))                                 # the accent, nothing baked
                self.assertLess(picture.getpixel((picture.width // 2, picture.height // 2))[3], 255)  # a hole: the button shows
            self.assertEqual(boxes['games'], boxes['queue'], preset)                                # the same height
        self.assertNotIn('_switch_gear', vars(gui_icons))
        # In the queue the switch shows a game ready to play (it leads to Compiled Games): a solid square around a play mark;
        # in Compiled Games a cartridge (it leads to the queue): its label window is a hole at the top.
        to_games, to_queue = (gui_icons.draw_switch(variant, '#d4a737') for variant in ('games', 'queue'))
        self.assertEqual(to_games.getpixel((5, 5))[3], 255)
        self.assertEqual(to_games.getpixel((15, 15))[3], 0)
        self.assertEqual(to_queue.getpixel((14, 10))[3], 0)
        self.assertEqual(to_queue.getpixel((14, 19))[3], 255)

    def assertSharpColumn(self, picture, x, y, width, label):
        """A straight upright stroke `width` pixels wide from column `x`, at row `y`: whole pixels, clear on both sides."""
        self.assertEqual([picture.getpixel((column, y))[3] for column in range(x - 1, x + width + 1)],
                         [0] + [255] * width + [0], label)

    def assertSharpRow(self, picture, x, y, height, label):
        """The same for a straight level stroke `height` pixels tall from row `y`, at column `x`."""
        self.assertEqual([picture.getpixel((x, row))[3] for row in range(y - 1, y + height + 1)],
                         [0] + [255] * height + [0], label)

    @staticmethod
    def half_tones(picture):
        return sum(1 for alpha in picture.getchannel('A').tobytes() if 0 < alpha < 255)

    def test_the_pictures_are_smooth_with_knife_sharp_straight_edges_at_every_scale(self):
        """Smooth (Arthur, 29 Nov 2026): curves and diagonals antialiased, straight strokes on whole pixels at every scale,
        each scale drawn at its own size (never a resampled copy)."""
        from PIL import Image
        from retrorecomp import gui_icons
        for size in (24, 32, 40):
            convert = gui_icons.draw_picture(gui_icons.HERO_CONVERT, '#d4a737', size)
            scale = size / gui_icons.CONVERT_BASE
            left, stroke = int(3 * scale + 0.5), max(1, int(2 * scale + 0.5))
            self.assertSharpColumn(convert, left, int(16 * scale), stroke, ('convert', size))     # the cartridge's left side
            self.assertGreater(self.half_tones(convert), 20, size)                                 # the gear is antialiased
            self.assertGreater(sum(convert.getchannel('A').tobytes()), 255 * 40, size)
            add = gui_icons.draw_picture('add_roms', '#d4a737', size)
            self.assertGreater(self.half_tones(add), 4, size)
        for scale in (1.0, 1.25, 1.5):
            for variant in ('games', 'queue'):
                switch = gui_icons.draw_switch(variant, '#d4a737', scale)
                side = switch.width
                edge = int((2 if variant == 'games' else 4) * side / gui_icons.SWITCH_PIXELS + 0.5)
                row = side * 2 // 3
                self.assertEqual(switch.getpixel((edge - 1, row))[3], 0, (variant, scale))       # its left side: clear...
                self.assertEqual(switch.getpixel((edge, row))[3], 255, (variant, scale))         # ...then whole
                self.assertGreater(self.half_tones(switch), 4, (variant, scale))
        for name in (gui_icons.HERO_CONVERT, 'add_roms'):
            small, large = (gui_icons.draw_picture(name, '#d4a737', size) for size in (24, 32))
            for resample in (Image.Resampling.NEAREST, Image.Resampling.LANCZOS, Image.Resampling.BOX):
                self.assertNotEqual(small.resize((32, 32), resample).tobytes(), large.tobytes(), name)   # not resampled
        self.assertEqual(gui_icons.draw_switch('games', '#d4a737', 1.0).size, (30, 30))
        self.assertEqual(gui_icons.draw_switch('games', '#d4a737', 1.25).size, (38, 38))

    def test_the_pictograms_are_smooth_in_every_theme_and_state_and_differ_from_each_other(self):
        """One set, 24 px, the theme's colour only (its edges smoothed by alpha, never by a darker colour), the red dot where
        it belongs, no dark fringe around it."""
        from retrorecomp import gui_icons, themes
        from retrorecomp.gui_drawing import BADGE_COLOR
        rgb = lambda colour: tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
        for preset in themes.PRESETS:
            palette = themes.palette_of(preset)
            for colour in (palette['text'], palette['gold'], palette['disabled']):
                for name in gui_icons.GLYPHS:
                    picture = gui_icons.draw_glyph(name, colour)
                    self.assertEqual(picture.size, (24, 24), name)
                    colours = {pixel[:3] for pixel in picture.getdata() if pixel[3]}     # every pixel (getpixel each: 15 s)
                    self.assertEqual(colours, {rgb(colour)}, (preset, name))
                    self.assertIn(255, picture.getchannel('A').tobytes(), name)
                    left, top, right, bottom = picture.getchannel('A').getbbox()
                    self.assertGreaterEqual(min(right - left, bottom - top), 14, name)      # it fills the 24 px box
        pictures = [gui_icons.draw_glyph(name, '#ffffff').tobytes() for name in gui_icons.GLYPHS]
        self.assertEqual(len(set(pictures)), len(pictures))
        for name in ('new_paths', 'download'):
            dotted = gui_icons.draw_glyph(name, '#e8e8e8', badge=BADGE_COLOR)
            solid = {pixel[:3] for pixel in dotted.getdata() if pixel[3] == 255}
            self.assertEqual(solid, {rgb('#e8e8e8'), rgb(BADGE_COLOR)}, name)
            for x, y in ((x, y) for x in range(14, 24) for y in range(10)):            # around the dot: no dark fringe
                red, green, blue, alpha = dotted.getpixel((x, y))
                if alpha >= 64:
                    for channel, value in enumerate((red, green, blue)):
                        low, high = sorted((rgb('#e8e8e8')[channel], rgb(BADGE_COLOR)[channel]))
                        self.assertTrue(low - 3 <= value <= high + 3, (name, x, y, dotted.getpixel((x, y))))

    def test_straight_strokes_are_whole_pixels_and_curves_are_antialiased(self):
        """The recipe (29 Nov 2026): a straight horizontal or vertical stroke covers whole pixels exactly (sharp after the
        reduction), a ring's flat sides too; curves and diagonals have half-tones; a picture of straight lines only (the
        full-screen brackets) has none at all."""
        from retrorecomp import gui_icons
        draw = lambda name, size=24: gui_icons.draw_glyph(name, '#ffffff', size)
        info = draw('info')
        self.assertEqual([info.getpixel((x, 12))[3] for x in range(24)][:5], [0, 0, 255, 255, 0])   # the ring's flat side
        self.assertSharpColumn(info, 11, 14, 2, 'info stem')
        folder = draw('folder')
        self.assertSharpRow(folder, 12, 20, 2, 'folder bottom')
        self.assertSharpColumn(folder, 2, 14, 2, 'folder side')
        self.assertSharpColumn(draw('memory_chip'), 6, 9, 2, 'chip side')
        self.assertSharpRow(draw('clear'), 6, 3, 2, 'clear bar')
        self.assertSharpColumn(draw('download'), 11, 6, 2, 'download shaft')
        self.assertSharpColumn(draw('play_game'), 4, 12, 2, 'play game side')
        for name in ('fullscreen_enter', 'fullscreen_exit'):
            self.assertEqual(set(draw(name).getchannel('A').tobytes()), {0, 255}, name)
        for name in ('info', 'help', 'options', 'refresh', 'network', 'players', 'play_hollow_double', 'clear', 'cover_auto'):
            self.assertGreaterEqual(self.half_tones(draw(name)), 8, name)
        big = draw('info', 36)                                    # 150 %: its own drawing, the stem still on whole pixels
        self.assertSharpColumn(big, 17, 21, 3, 'info stem at 36 px')

    def test_the_pictograms_are_drawn_at_each_size_of_their_own(self):
        """A larger box draws the 24 px design at its own size, never a resampled copy of the 24 px picture."""
        from PIL import Image
        from retrorecomp import gui_icons
        for name in ('refresh', 'info', 'options', 'network'):
            small = gui_icons.draw_glyph(name, '#ffffff')
            big = gui_icons.draw_glyph(name, '#ffffff', 36)
            self.assertEqual(big.size, (36, 36), name)
            for resample in (Image.Resampling.NEAREST, Image.Resampling.LANCZOS, Image.Resampling.BOX):
                self.assertNotEqual(small.resize((36, 36), resample).tobytes(), big.tobytes(), name)
            left, top, right, bottom = big.getchannel('A').getbbox()
            self.assertGreaterEqual(right - left, 27, name)                       # the design grown, not centred at 24

    def test_the_set_keeps_its_symmetry(self):
        """Symmetric pictures stay symmetric on the box's own axis (x = 12): the snapped circles and the mirrored shapes come
        out alike on both sides (the same rule on both sides of every shape); the refresh arrows are the same turned half a turn."""
        from PIL import ImageChops
        from retrorecomp import gui_icons
        for name in ('info', 'stop', 'memory_chip', 'fullscreen_enter', 'fullscreen_exit', 'options', 'network', 'download'):
            alpha = gui_icons.draw_glyph(name, '#ffffff').getchannel('A')
            self.assertEqual(ImageChops.difference(alpha, alpha.transpose(0)).getextrema()[1], 0, name)
        alpha = gui_icons.draw_glyph('refresh', '#ffffff').getchannel('A')
        self.assertEqual(ImageChops.difference(alpha, alpha.rotate(180)).getextrema()[1], 0)
        for name in ('info', 'help'):                                   # the ring of the set: 20 px across
            alpha = gui_icons.draw_glyph(name, '#ffffff').getchannel('A')
            self.assertEqual(alpha.getbbox(), (2, 2, 22, 22), name)

    def test_the_front_end_pad_buttons_are_round_with_centred_letters_and_readable(self):
        """The footer's pad buttons (29 Nov 2026, smooth the same day): round faces with antialiased edges, the letters in the
        middle, a lighter line inside the top edge, a darker bottom edge, white letters that read on every face."""
        from PIL import ImageChops
        from retrorecomp import gui_icons, themes
        rgb = lambda colour: tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
        for height in (20, 22):
            for letter, face in gui_icons.PAD_FACES.items():
                picture = gui_icons.pad_button(letter, face, gui_icons.PAD_INK, height)
                self.assertEqual(picture.size, (height, height), letter)
                alpha = picture.getchannel('A')
                self.assertGreater(self.half_tones(picture), 8, letter)                        # a smooth round edge
                self.assertEqual(ImageChops.difference(alpha, alpha.transpose(0)).getextrema()[1], 0, letter)   # round
                self.assertEqual((alpha.getpixel((height // 2, 0)), alpha.getpixel((height // 2, height - 1))), (255, 255),
                                 letter)                                                       # top and bottom on the grid
                ink = [(x, y) for x in range(height) for y in range(height) if min(picture.getpixel((x, y))[:3]) >= 235]
                xs, ys = [x for x, _ in ink], [y for _, y in ink]
                self.assertLessEqual(abs(min(xs) + max(xs) + 1 - height), 1, letter)            # centred across
                self.assertEqual(min(ys) + max(ys) + 1, height, letter)                         # and down
                colours = {picture.getpixel((x, y))[:3] for x in range(height) for y in range(height)
                           if picture.getpixel((x, y))[3] == 255}
                light, dark = rgb(gui_icons._shade(face, '#ffffff', 0.38)), rgb(gui_icons._shade(face, '#000000', 0.32))
                for wanted in (rgb(face), light, dark, (255, 255, 255)):                      # face, highlight, edge, letter
                    self.assertIn(wanted, colours, letter)
                self.assertGreaterEqual(themes.contrast_ratio(gui_icons.PAD_INK, face), 4.5, letter)
            pill = gui_icons.pad_button('L2', '#5a5a5a', '#ffffff', height)
            self.assertEqual(pill.size, (gui_icons.pad_button_width('L2', height), height))
            self.assertEqual(pill.width % 2, 0)
            self.assertEqual([pill.getpixel((pill.width // 2, y))[3] for y in (0, height - 1)], [255, 255])
            self.assertIsNone(gui_icons.pad_label('Ctrl+F'))                     # a keyboard key stays text
        for preset in themes.PRESETS:
            palette = themes.palette_of(preset)
            ink = max((palette['text'], palette['background']), key=lambda ink: themes.contrast_ratio(ink, palette['border']))
            self.assertGreaterEqual(themes.contrast_ratio(ink, palette['border']), 3, preset)

    def test_the_default_play_picture_is_one_line_to_switch(self):
        from retrorecomp import gui_icons
        self.assertIn(gui_icons.HERO_PLAY, gui_icons.GLYPHS)
        self.assertIn(gui_icons.HERO_PLAY, gui_icons.ICONS)                    # and a polyline fallback exists


class DiscordButton(ToolbarWindow):
    """The community's Discord server (1.9.1): a picture-only button left of Knowledge (Arthur's placement, 21 Nov 2026),
    Discord's own white symbol (Arthur's choice), a translated hint, and the server's invitation in the web browser."""

    def test_it_stands_left_of_knowledge_and_shows_only_its_picture_with_name_and_hint(self):
        app = self.app
        slaves = app.toolbar.pack_slaves()
        self.assertEqual(slaves.index(app.discord_button), slaves.index(app.knowledge_button) + 1)   # packed next: left
        self.assertEqual(str(app.discord_button.pack_info()['side']), 'right')
        self.assertEqual(str(app.discord_button.cget('compound')), 'image')
        hints = {id(hint.widget): hint.text() for hint in app.tooltips}
        self.assertEqual(hints[id(app.discord_button)], 'Discord\n' + app.tr('tip_discord'))

    def test_it_opens_the_server_s_invitation_and_stays_available_while_a_conversion_runs(self):
        from retrorecomp.gui_common import DISCORD_URL
        self.assertEqual(DISCORD_URL, 'https://discord.gg/VZeJYfNZgz')
        app = self.app
        app.set_controls(False)
        self.assertEqual(str(app.discord_button.cget('state')), 'normal')
        with patch('retrorecomp.gui_account.webbrowser.open_new_tab') as opened:
            app.discord_button.invoke()
        opened.assert_called_once_with(DISCORD_URL)
        app.set_controls(True)

    def test_the_picture_is_discord_s_own_white_symbol_in_the_toolbar_s_box(self):
        from retrorecomp.gui_icons import DISCORD_SYMBOL, discord_picture
        from retrorecomp.paths import ASSETS
        from PIL import Image
        with Image.open(ASSETS / DISCORD_SYMBOL) as image:
            self.assertEqual(image.size, (528, 400))                      # the brand file as Discord gives it
            colours = {pixel[:3] for pixel in image.convert('RGBA').getdata() if pixel[3] == 255}
        self.assertEqual(colours, {(255, 255, 255)})                       # white only
        picture = discord_picture(self.root)
        self.assertEqual((picture.width(), picture.height()), (18, 18))
        images = self.app.button_images[('discord', False)]
        self.assertIn(str(images[0]), str(self.app.discord_button.cget('image')))


class ReportButton(ToolbarWindow):
    def test_it_is_the_last_button_after_credits_and_opens_the_report_flow(self):
        app = self.app
        with patch.object(app, 'report_problem') as report:
            app.report_button.invoke()
        report.assert_called_once_with('manual')
        slaves = app.toolbar.pack_slaves()
        if app.report_button.winfo_manager():
            self.assertLess(slaves.index(app.report_button), slaves.index(app.credits_button))   # packed first: more right
        def gaps(button):                     # pack_info gives 0, (0, 3) or '0 3' depending on Tk
            return [int(gap) for gap in str(button.pack_info()['padx']).strip('()').replace(',', ' ').split()]
        if app.report_button.winfo_manager():
            # Against the window's edge, its picture 8 from the credits' frame as between the others (Arthur, 7 Dec 2026).
            self.assertIn(gaps(app.report_button), ([0], [0, 0]))
            self.assertEqual(gaps(app.credits_button), [0, 3])
        else:
            self.assertIn(gaps(app.credits_button), ([0], [0, 0]))
        self.assertEqual(str(app.report_button.cget('compound')), 'image')

    def test_the_report_button_stays_available_while_a_conversion_runs(self):
        app = self.app
        app.set_controls(False)
        self.assertEqual(str(app.report_button.cget('state')), 'normal')
        app.set_controls(True)

    def test_the_rom_count_sits_in_the_middle_of_the_status_line_in_the_queue_only(self):
        # Arthur, 20 Nov 2026: out of the toolbar, between the status line's two texts, in its small type
        app = self.app
        self.root.deiconify()
        self.root.geometry('1300x700+0+0')
        self.root.update()
        footer = app.status_dot.master
        self.assertIs(app.count_label.master, footer)
        self.assertNotIn(app.count_label, app.toolbar.pack_slaves())
        self.assertEqual(app.count_label.cget('font'), app.version_label.cget('font'))
        left = app.footer_label.winfo_x() + app.footer_label.winfo_width()
        right = app.tagline.winfo_x() - 12                                     # the motto's own left margin
        self.assertLess(left, app.count_label.winfo_x())
        self.assertLess(app.count_label.winfo_x() + app.count_label.winfo_width(), right)
        middle = app.count_label.winfo_x() + app.count_label.winfo_width() / 2
        self.assertLess(abs(middle - (left + right) / 2), 4)                   # centred in the room left between them
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            app.toggle_compiled_games()
            self.assertFalse(app.count_label.winfo_manager())                  # the queue's count: not in Compiled Games
            app.toggle_compiled_games()
        self.assertTrue(app.count_label.winfo_manager())
        self.root.withdraw()



class IconOncePerProcess(ToolbarWindow):
    @unittest.skipUnless(os.name == 'nt', 'the .ico is the Windows icon')
    def test_the_ico_is_read_by_the_first_main_window_only(self):
        # Tk on Windows keeps every icon it read from a .ico file to the end of the process; the window class's -default icon
        # covers every later root (retrorecomp/gui.py, ICO_GIVEN). setUp built a main window already.
        from retrorecomp import gui
        self.assertEqual(len(gui.ICO_GIVEN), 1)
        calls = []
        folder = Path(self.temp.name).resolve()
        second = tk.Tk()
        second.withdraw()
        self.addCleanup(second.destroy)
        with patch.object(tk.Tk, 'iconbitmap', lambda root, *args, **kwargs: calls.append((args, kwargs))),                 patch_gui('load_preferences', return_value={'language': 'en'}),                 patch_gui('preferred_games_root', return_value=(folder / 'exports', False)):
            Application(second)
        self.assertEqual(calls, [])
        self.assertEqual(len(gui.ICO_GIVEN), 1)


class ReopenedWindowsLeaveNothing(ToolbarWindow):
    """A session keeps one root: a page or a list opened and closed again and again leaves no Python callback in Tcl (a
    variable's trace or a bind_all command would keep the closed window's objects for the rest of the session)."""
    def callbacks(self):
        import gc
        import re
        gc.collect()
        tcl = self.root.tk
        # A timer that is pending right now (the 20 ms repaint a closed page queues, the conversion queue's 100 ms drain) owns
        # a command until it fires; whether one is in flight at this very moment depends on the clock (on Linux the count read
        # 296 then 297 by timing alone), so only the commands NO pending timer owns are counted: those are the leaked ones.
        pending = {str(tcl.splitlist(tcl.call('after', 'info', job))[0]) for job in tcl.splitlist(tcl.call('after', 'info'))}
        commands = sum(1 for name in tcl.splitlist(tcl.call('info', 'commands'))
                       if re.match(r'^[0-9]', name) and str(name) not in pending)
        traces = sum(len(tcl.splitlist(tcl.call('trace', 'info', 'variable', name))) for name in tcl.splitlist(tcl.call('info', 'globals')))
        return commands, traces

    def test_options_opened_and_closed(self):
        self.app.show_options()
        with patch_gui('save_preferences'):
            self.app.close_options()
        self.root.update()
        first = self.callbacks()
        for _ in range(3):
            self.app.show_options()
            self.root.update_idletasks()
            with patch_gui('save_preferences'):
                self.app.close_options()
            self.root.update()
        commands, traces = self.callbacks()
        self.assertLessEqual(commands, first[0])
        self.assertEqual(traces, first[1])

    def test_the_new_paths_list_opened_and_closed(self):
        self.with_games(GAMES)
        self.dialog(lambda window, boxes: window.destroy())
        self.root.update()
        first = self.callbacks()
        for _ in range(3):
            self.dialog(lambda window, boxes: window.destroy())
            self.root.update()
        self.assertEqual(self.callbacks(), first)



class LongUseStaysFlat(ToolbarWindow):
    """Arthur, 27 November 2026: « vérifier qu'il n'y a pas d'autres bugs qui peuvent faire ramer l'interface ». A session
    that goes through every view again and again must not pile anything up: Python callbacks and traces in Tcl, pending
    timers, widgets, Tk images, `bind all` scripts, tooltips. Counts, not times: they hold on a busy PC."""
    def state(self):
        import re
        tcl = self.root.tk
        commands, traces = ReopenedWindowsLeaveNothing.callbacks(self)
        def widgets(widget):
            return 1 + sum(widgets(child) for child in widget.winfo_children())
        return {'commands': commands, 'traces': traces,
                'timers': len(tcl.splitlist(tcl.call('after', 'info'))), 'widgets': widgets(self.root),
                'images': len(tcl.splitlist(tcl.call('image', 'names'))),
                'bind_all': sum(len(str(tcl.call('bind', 'all', s))) for s in tcl.splitlist(tcl.call('bind', 'all'))),
                'bind_root': sum(len(str(tcl.call('bind', str(self.root), s))) for s in tcl.splitlist(tcl.call('bind', str(self.root)))),
                'tooltips': len(self.app.tooltips)}

    def cycle(self, number):
        app = self.app
        app.toggle_compiled_games(); self.root.update()
        app.toggle_compiled_games(); self.root.update()
        app.toggle_front_end(); self.root.update()
        app.toggle_front_end(); self.root.update()
        app.show_options(); self.root.update_idletasks()
        app.show_console_page(number % len(app.options_console_pages)); self.root.update_idletasks()
        with patch_gui('save_preferences'):
            app.close_options()
        for line in range(300):
            app.messages.put(('log', f'cycle {number} line {line}'))
        while not app.messages.empty():
            self.root.update()
        self.root.update()

    def test_every_view_again_and_again_piles_nothing_up(self):
        self.cycle(0)                       # first use builds what stays (the collection's view, the front-end's)
        first = self.state()
        for number in range(1, 5):
            self.cycle(number)
        last = self.state()
        self.assertLessEqual(last['commands'], first['commands'], (first, last))
        self.assertLessEqual(last['timers'], first['timers'], (first, last))     # transient jobs come and go; none piles up
        for key in ('traces', 'widgets', 'images', 'bind_all', 'bind_root', 'tooltips'):
            self.assertEqual(last[key], first[key], key)

    def test_the_log_panel_does_not_grow_without_end(self):
        from retrorecomp import gui_conversion
        with patch.object(gui_conversion, 'LOG_KEEP', 200):
            for line in range(1000):
                self.app.messages.put(('log', f'line {line}'))
            while not self.app.messages.empty():
                self.root.update()
        lines = int(self.app.log.index('end-1c').split('.')[0])
        self.assertLessEqual(lines, 200 + 20 + 1)
        self.assertEqual(self.app.session_log[-1], 'line 999')


class CacheMeasureStopsWithOptions(ToolbarWindow):
    """1.12.0 CI (1 December 2026): Options closed before its Common page was drawn left the compiled-code cache's measure
    unstarted, and its poll ran every 200 ms for the rest of the session. The poll belongs to the panel now."""
    def polls(self):
        tcl = self.root.tk
        return [job for job in tcl.splitlist(tcl.call('after', 'info'))
                if 'poll_object_store' in str(tcl.call('after', 'info', job))]

    def test_options_closed_at_once_leave_no_cache_poll(self):
        app = self.app
        for _ in range(3):
            app.show_options()                  # no update: the page is never drawn, so the measure never starts
            with patch_gui('save_preferences'):
                app.close_options()
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(self.polls(), [])


class OptionsPagesBuiltWhenShown(ToolbarWindow):
    """Options built the 27 machine pages at each opening (1.2 s of 1.5 s on the owner's PC, 27 November 2026): a page is
    built the first time it is shown, once."""
    def built(self):
        return [index for index, (_, _, frame) in enumerate(self.app.options_console_pages) if frame.winfo_children()]

    def test_only_the_page_shown_is_built(self):
        self.app.show_options()
        self.addCleanup(lambda: self.app.options_panel is not None and self.app.close_options())
        self.root.update()
        first = self.built()                              # the machines are a column now: the chosen page, and only it
        self.assertEqual(first, [self.app.options_console_index])
        other = (first[0] + 5) % len(self.app.options_console_pages)
        self.app.show_console_page(other)
        children = len(self.app.options_console_pages[other][2].winfo_children())
        self.assertEqual(sorted(self.built()), sorted({first[0], other}))
        self.app.show_console_page(first[0])
        self.app.show_console_page(other)                    # shown again: not built again
        self.assertEqual(len(self.app.options_console_pages[other][2].winfo_children()), children)


class OptionsRestartButton(ToolbarWindow):
    """Options › « Save and restart Retro-Recomp » (Arthur, 29 November 2026), to the left of « Save and close the options »:
    greyed with a hint that says why until an option that shows only at the next start (the colour theme) changed. The
    quit path is mocked here: tests/test_options_restart.py covers it and the relaunch, never started for real."""
    def footer(self):
        self.app.show_options()
        self.addCleanup(lambda: self.app.options_panel is not None and self.app.close_options())
        self.root.update_idletasks()
        button = self.app.restart_button
        close = next(w for w in button.master.winfo_children() if w.cget('text') == self.app.tr('close_options'))
        hint = next(t for t in self.app.tooltips if t.widget is button)
        return button, close, hint

    def test_left_of_save_and_close_and_greyed_until_the_theme_changes(self):
        button, close, hint = self.footer()
        self.assertEqual(button.cget('text'), 'Save and restart Retro-Recomp')
        self.assertLess(button.winfo_x() + button.winfo_width(), close.winfo_x() + 1)
        self.assertEqual(button.winfo_y(), close.winfo_y())
        self.assertTrue(button.instate(['disabled']))
        self.assertEqual(hint.text(), self.app.tr('tip_restart_options_off'))
        started = self.app.theme.get()
        self.app.theme.set('daylight' if started != 'daylight' else 'ocean')
        self.assertTrue(button.instate(['!disabled']))
        self.assertEqual(hint.text(), self.app.tr('tip_restart_options'))
        self.app.theme.set(started)                       # back to what the window started with: nothing to restart for
        self.assertTrue(button.instate(['disabled']))

    def test_still_enabled_when_options_open_again(self):
        self.footer()
        self.app.theme.set('daylight' if self.app.theme.get() != 'daylight' else 'ocean')
        with patch_gui('save_preferences'):
            self.assertTrue(self.app.close_options())
        self.assertIsNone(self.app.restart_button)
        button, _, _ = self.footer()                      # the window still shows the colours it started with
        self.assertTrue(button.instate(['!disabled']))

    def test_the_button_saves_then_quits_through_close(self):
        button, _, _ = self.footer()
        self.app.theme.set('daylight' if self.app.theme.get() != 'daylight' else 'ocean')
        with patch_gui('save_preferences') as save, patch.object(self.app, 'close') as close:
            button.invoke()
        save.assert_called()
        close.assert_called_once_with()
        self.assertIsNone(self.app.options_panel)         # saved and closed like « Save and close the options »
        self.assertFalse(self.app.restart_after_close)    # the mocked close kept the window: no restart left pending


class OptionsOpeningStaysLight(ToolbarWindow):
    """Options opened slowly (29 November 2026): the disk measurement ran while the panel was built, the hatch walked every widget
    before each repaint. The measurement now starts once the panel is drawn, and its last result stays for the session."""
    def test_the_disk_measurement_starts_after_the_panel_is_drawn_and_its_result_stays(self):
        from retrorecomp import build_cleanup
        calls = []

        def leftover(cancel=None):
            calls.append(1)
            return []
        with patch.object(build_cleanup, 'leftover_projects', leftover):
            self.app.show_options()
            self.addCleanup(lambda: self.app.options_panel is not None and self.app.close_options())
            self.root.update_idletasks()
            self.assertEqual(calls, [])                                 # not during the build and the first draw
            self.assertEqual(self.app.disk_state['phase'], 'measuring')
            deadline = time.monotonic() + 5
            while not calls and time.monotonic() < deadline:
                self.root.update()
                time.sleep(0.02)
            self.assertEqual(calls, [1])
            self.assertTrue(self.app.options_panel.winfo_exists())
            self.app.close_options()
            self.app.disk_state = {'phase': 'measured', 'projects': []}      # what the first measurement left
            self.app.show_options()
            self.assertEqual(self.app.disk_state['phase'], 'measured')       # shown at once, replaced when the new one arrives

    def test_the_body_hatch_does_not_walk_the_widgets(self):
        self.app.show_options()
        self.addCleanup(lambda: self.app.options_panel is not None and self.app.close_options())
        self.root.update()
        self.assertEqual(self.app.protected_square_areas(self.app.body), ())
        self.app.body._background_extent = None
        self.app.paint_background(self.app.body)
        self.assertTrue(self.app.body.find_withtag('background_hatch'))


class EveryMachinePageBuilds(ToolbarWindow):
    """The pages are built when shown: every registered machine must still HAVE one, and it must build. Each page is built
    here, in a real window, and carries what build_console_tab makes for every machine (its scan section and the time a
    game takes at its level), the honest counterpart of tests/test_machine_registry.py's reading of the source."""
    def test_every_machine_has_a_page_that_builds(self):
        from retrorecomp.gui_options import PROFILES
        self.app.show_options()
        self.addCleanup(lambda: self.app.options_panel is not None and self.app.close_options())
        self.assertEqual(sorted(system for system, _, _ in self.app.options_console_pages), sorted(profile.id for profile in PROFILES))
        scan_title = self.app.tr('scan_section')
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        for index, (system, _, frame) in enumerate(self.app.options_console_pages):
            with self.subTest(machine=system):
                self.app.show_console_page(index)
                self.root.update_idletasks()
                frames = [w for w in descendants(frame) if w.winfo_class() == 'TLabelframe']
                self.assertTrue(any(w.cget('text') == scan_title for w in frames), system)
                self.assertIn(system, self.app.level_timings)
        self.assertEqual(set(self.app.level_timings), {profile.id for profile in PROFILES})


class CollectionStateChangesOnly(ToolbarWindow):
    """The collection's drain runs ten times a second and asked its buttons to redraw each time: now only on a change."""
    def test_the_buttons_are_configured_once_per_change(self):
        view = self.app.ensure_compiled_view()
        view.conversion_state()
        calls = []
        original = view.scan_button.configure
        with patch.object(view.scan_button, 'configure', side_effect=lambda *a, **k: (calls.append(k), original(*a, **k))[1]):
            for _ in range(10):
                view.conversion_state()
            self.assertEqual(calls, [])
            self.app.busy = True
            for _ in range(10):
                view.conversion_state()
            self.app.busy = False
        self.assertEqual(calls, [{'state': 'disabled'}])
        view.conversion_state()


if __name__ == '__main__':
    unittest.main()
