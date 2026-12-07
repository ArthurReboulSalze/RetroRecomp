"""What the front-end does with the chosen games (front_end_view.py): play, back and quit, the actions menu's
entries and notes, favourites, covers found online or by hand, the library scanned again, the TV mode and the focus. A
mixin of `FrontEndView`. Interface module: no game reads it."""

from __future__ import annotations

from pathlib import Path
import threading
import tkinter as tk

from .front_end import ORDERS, game_key
from .netplay.lobby_check import session_capable
from .platforms import open_local
from .front_end_common import FAVORITES, SEARCH, MENU_NOTES


class FrontEndActions:
    """The actions of `FrontEndView`."""

    # ---- actions
    def accept(self):
        if self.menu_items is not None:
            key, action, enabled = self.menu_items[self.menu_index]
            if enabled:
                self.close_menu()
                action()
            return
        self.play()

    def play(self):
        game = self.focused()
        if game:
            self.owner.launch_compiled_game(game)
            self.draw_details()

    def back(self):
        if self.menu_items is not None:
            self.close_menu()
        elif self.selected:
            self.selected.clear()
            self.draw_wall()
            self.draw_details()
        elif self.search_open and (self.editing or self.shelf_id() == SEARCH):
            self.close_search()        # Back leaves the search first, then asks to leave the front-end
        else:
            # Full screen or not, Back asks to leave the front-end (Arthur, 16 Nov 2026); X, F11 and the corner button
            # are the ways back to the window.
            self.confirm_leave()

    def confirm_leave(self):
        """« Leave the front-end? » with Yes and No, in the same overlay as the menu: up/down or left/right choose,
        A / Enter / a click confirm, B / Esc answer No. Yes is chosen first, so B then A leaves."""
        self.close_menu(draw=False)
        self.menu_heading = self.tr('front_end_leave_question')
        self.menu_items = [('front_end_yes', self.leave, True), ('front_end_no', lambda: None, True)]
        self.menu_index = 0
        self.draw_wall()

    def leave(self):
        self.owner.toggle_front_end()

    def confirm_quit(self):
        """« Quit Retro-Recomp? » for players who run the converter from another front-end with a gamepad: the same Yes / No
        overlay as leaving, No chosen first. Yes goes through the window's own close handler, so the closing card, a running
        conversion's stop question, the base sync and the saved window state all happen as for the close button."""
        self.close_menu(draw=False)
        self.menu_heading = self.tr('front_end_quit_question')
        self.menu_items = [('front_end_yes', self.quit_application, True), ('front_end_no', lambda: None, True)]
        self.menu_index = 1
        self.draw_wall()

    def quit_application(self):
        self.owner.close()

    def dialog_focus(self):
        """The focused widget when it sits in one of the app's own dialogs (the closing card, the stop question): the gamepad
        drives it, so closing the application never needs the keyboard."""
        focus = self.focus_displayof()
        if focus is None:
            return None
        top = focus.winfo_toplevel()
        return focus if top is not self.owner.app and getattr(top, 'master', None) is self.owner.app else None

    def dialog_pad_event(self, event, focus):
        """Directions move the focus, A presses the focused button, B is Escape."""
        if isinstance(event, tuple):
            _, dx, dy = event
            target = focus.tk_focusNext() if dx > 0 or dy > 0 else focus.tk_focusPrev()
            if target is not None:
                target.focus_set()
        elif event == 'a':
            invoke = getattr(focus, 'invoke', None)
            if invoke is not None:
                invoke()
            else:
                focus.event_generate('<Return>')
        elif event == 'b':
            focus.winfo_toplevel().event_generate('<Escape>')

    def actions(self):
        """The actions of the chosen game, in the order of the menu: (key, action, enabled)."""
        game = self.focused()
        # Reconvert: idle, or joining a conversion that runs (the converter's line, live_queue.py).
        idle = self.owner.can_reconvert()
        order = ORDERS[(ORDERS.index(self.memory.order) + 1) % len(ORDERS)]
        games = self.chosen()
        # The shelf's games still without a cover once their saved image was looked for: searched online on demand,
        # for the front-end only (the executables keep their icon).
        missing = [g for g in self.games if game_key(g) in self.no_cover]
        find_missing = ('front_end_find_missing', lambda: self.find_covers(missing, self.shelf_id()), bool(missing))
        # The covers the front-end shows, into the executables (cover_apply.py: the icon is rewritten, never a reconversion).
        apply_shelf = ('front_end_apply_shelf', lambda: self.apply_covers(list(self.games)), bool(self.games))
        if len(games) > 1:
            favorite = all(g.favorite for g in games)
            return [('front_end_refresh_cover', lambda: self.refresh_covers(games), True),
                    ('front_end_find_covers', lambda: self.find_covers(games), True), find_missing,
                    ('front_end_choose_covers', lambda: self.owner.choose_compiled_covers(games), True),
                    ('front_end_apply_selection', lambda: self.apply_covers(games), True), apply_shelf,
                    ('favorite_remove' if favorite else 'favorite_add', lambda: self.favorites(games, not favorite),
                     True),
                    ('reconvert', lambda: self.owner.reconvert_games(games), idle),
                    ('front_end_select_none', self.back, True),
                    ('front_end_tv_leave' if self.owner.front_end_fullscreen else 'front_end_tv', self.toggle_tv,
                     True),
                    ('front_end_leave', self.confirm_leave, True),
                    ('front_end_quit', self.confirm_quit, True)]
        items = [('play', self.play, True),
                 ('card_choose_cover', lambda: self.owner.choose_compiled_covers([game]), True),
                 ('front_end_refresh_cover', lambda: self.refresh_covers([game]), True),
                 ('front_end_find_cover', lambda: self.find_covers([game]), True),
                 ('front_end_find_by_title', lambda: self.find_covers_by_title(game), True), find_missing,
                 ('front_end_apply_cover', lambda: self.apply_covers([game]), True), apply_shelf]
        if self.owner.cover_undo_possible(game):
            items.append(('front_end_undo_cover', lambda: self.owner.undo_applied_cover(game), True))
        items += [
                 ('favorite_remove' if game.favorite else 'favorite_add', lambda: self.favorite(game), True),
                 # Multiplayer: host a room with this game chosen, as Compiled Games offers it (was « Network play (coming
                 # later) »); greyed on a console whose exports cannot play a session yet.
                 ('mp_host_game', lambda: self.owner.show_multiplayer(pick=game), session_capable(game.system)),
                 ('front_end_search_open', self.open_search, True),
                 ('front_end_next_order', lambda: self.set_order(order), True),
                 # U14 (Arthur, 6 December 2026): more or fewer covers per row are on the pad's buttons and the strip's tools,
                 # no longer in this menu.
                 ('front_end_tv_leave' if self.owner.front_end_fullscreen else 'front_end_tv', self.toggle_tv, True),
                 ('open_folder', lambda: self.open_folder(game), True),
                 # Custom settings (game_profiles.py, D36): a tick; greyed, with a note, for an export that predates profiles.
                 ('custom_settings', lambda: self.owner.toggle_custom_settings(game),
                  self.owner.custom_settings_hint(game) is None)]
        if self.owner.custom_settings_profile(game):
            items.append(('custom_settings_reset', lambda: self.confirm_reset(game), True))
        items += [('reconvert', lambda: self.owner.reconvert_games([game]), idle),
                  ('front_end_leave', self.confirm_leave, True),
                  ('front_end_quit', self.confirm_quit, True)]
        return items

    def apply_covers(self, games):
        """« Apply the front-end covers to the games »: the owner counts what would change and asks here, in the menu's
        overlay (Yes / No, No first: it rewrites executables); with nothing to change, the sentence alone."""
        def ask(text, go):
            self.close_menu(draw=False)
            self.menu_heading = text
            self.menu_items = ([('front_end_yes', go, True), ('front_end_no', lambda: None, True)] if go is not None
                               else [('front_end_ok', lambda: None, True)])
            self.menu_index = 1 if go is not None else 0
            self.draw_wall()
        self.owner.apply_front_end_covers(games, ask)

    def confirm_reset(self, game):
        """« Reset custom settings »: the question in the menu's overlay, No chosen first (it replaces the profile). Not while
        the converter's own start of the game runs: the owner says so."""
        if self.owner.game_running(game):
            self.owner.reset_custom_settings(game)
            return
        self.close_menu(draw=False)
        self.menu_heading = self.tr('custom_settings_reset_question')
        self.menu_items = [('front_end_yes', lambda: self.owner.reset_custom_settings(game), True),
                           ('front_end_no', lambda: None, True)]
        self.menu_index = 1
        self.draw_wall()

    def menu_note(self, key):
        """The short note under the menu while `key` is chosen: the fixed ones, and why Custom settings is greyed."""
        if key == 'custom_settings' and self.games:
            return self.owner.custom_settings_hint(self.focused())
        return MENU_NOTES.get(key)

    def open_folder(self, game):
        """« Open folder »: the file manager would open behind a full-screen wall, so the window is restored first."""
        if getattr(self.owner, 'front_end_fullscreen', False):
            self.owner.set_front_end_fullscreen(False)
        open_local(Path(game.executable).parent)

    def open_menu(self):
        if not self.games or self.editing:
            return
        if self.menu_items is not None:
            self.close_menu()
            return
        self.menu_items, self.menu_index, self.menu_first = self.actions(), 0, 0
        self.draw_wall()

    def open_consoles_menu(self):
        """X and Y together on the gamepad (Q9): a menu of every entry of the strip, the chosen one on its row; A goes to it, B or X + Y again
        closes it. Not while a title is typed."""
        if self.editing or not self.shelves:
            return
        heading = self.tr('front_end_consoles')
        if self.menu_items is not None and self.menu_heading == heading:
            self.close_menu()
            return
        if self.menu_items is not None and self.menu_heading is not None:
            return                      # a question is shown (Leave? Reset?): the chord does not answer it
        self.close_menu(draw=False)
        self.menu_heading = heading
        self.menu_items = [(f'shelf:{index}', lambda index=index: self.select_shelf(index), True)
                           for index, (entry, _) in enumerate(self.shelves) if entry.id != SEARCH]
        self.menu_index = next((row for row, (key, _, _) in enumerate(self.menu_items) if key == f'shelf:{self.shelf}'), 0)
        self.menu_first = 0
        self.draw_wall()

    def close_menu(self, draw=True):
        self.menu_heading = None
        if self.menu_items is not None:
            self.menu_items = None
            if draw:
                self.draw_wall()

    def menu_label(self, key):
        if key.startswith('shelf:'):
            entry, games = self.shelves[int(key[6:])]
            return f'{self.entry_label(entry)}  ({len(games)})'
        if key in ('front_end_find_covers', 'front_end_choose_covers'):
            return self.tr(key, count=len(self.selected))
        if key == 'front_end_find_missing':
            return self.tr(key, count=sum(game_key(g) in self.no_cover for g in self.games))
        if key == 'custom_settings':
            return ('[x] ' if self.owner.custom_settings_on(self.focused()) else '[ ] ') + self.tr(key)
        if key == 'front_end_next_order':
            following = ORDERS[(ORDERS.index(self.memory.order) + 1) % len(ORDERS)]
            return self.tr(key, order=self.tr('front_end_order_' + following))
        return self.tr(key)

    def favorite(self, game):
        self.favorites([game], not game.favorite)

    def favorites(self, games, value):
        self.owner.compiled_inventory.set_favorites(games, value)     # one save for all of them
        # The favourites' entry follows: its number everywhere, its games when it is the one shown.
        current, focus = self.shelf_id(), self.focus_index
        self.build_shelves()
        if current == FAVORITES:
            self.select_shelf(self.index_of(FAVORITES), slide=False)
            self.go(min(focus, max(0, len(self.games) - 1)))
        else:
            self.shelf = self.index_of(current)
        self.draw_tabs()
        self.draw_wall()

    def find_covers_by_title(self, game):
        """« Search box art by title… » (right-click, one game): ask for the title, then search by it alone."""
        from .gui_cover_search import ask_cover_title
        typed = ask_cover_title(self.owner.app, self.owner.tr, game.title, missed=False)
        if typed:
            self.find_covers([game], typed=typed)

    def find_covers(self, games, identity=None, typed=''):
        """Search each game's box art online (game_details.Cards.online_cover: the image becomes the game card's cover).
        One worker at a time: a request made while another runs waits in a queue and starts when it ends. `identity`
        (the console, for « Search the missing box art ») makes a request already running or waiting be ignored; without
        it the games asked are the identity. The details line follows the count and the number still waiting."""
        if not games:
            return
        if identity is None:
            identity = tuple(sorted(game_key(game) for game in games))
        if typed:
            identity = (identity, typed)         # the same game again with another title is another search
            self.typed_searches[identity] = typed
        if identity == self.search_identity or any(identity == waiting for waiting, _ in self.search_queue):
            return
        if self.searching:
            self.search_queue.append((identity, list(games)))
            self.draw_details()
            self.owner.update_queue_pill()      # the converter's counter shows the box art still to search
            return
        self.start_search(identity, list(games))

    def start_search(self, identity, games):
        typed = self.typed_searches.pop(identity, '')
        self.searching = (0, len(games), 0)
        self.search_identity = identity
        self.search_games = {game_key(game): game for game in games}
        events, stop = self.events, self.search_stop
        def worker():
            found = 0
            for done, game in enumerate(games, 1):
                if stop.is_set():
                    return
                try:
                    payload = self.cards.online_cover(game, typed) if typed else self.cards.online_cover(game)
                except Exception:
                    payload = None
                found += bool(payload)
                events.put(('found', (done, len(games), found), game_key(game), payload, None))
        threading.Thread(target=worker, daemon=True).start()
        self.draw_details()
        self.owner.update_queue_pill()

    def next_search(self):
        """The running search ended: the next one waiting starts."""
        self.search_identity = None
        if self.search_queue and not self.search_stop.is_set():
            self.start_search(*self.search_queue.popleft())

    def cover_changed(self, game, request=True):
        """A new cover was given (the box-art window or a search): read it again. `request` False: the caller asks for the
        covers once after several games (a search's results: one request each made the search O(n²) on Tk's thread)."""
        key = game_key(game)
        self.thumbnails.pop(key, None)
        self.no_cover.discard(key)
        self.forget_photos(key)
        with self.loader.condition:
            self.loader.done.discard(key)
        if request:
            self.request_covers()

    def refresh_covers(self, games):
        """« Refresh » (the right-click menu): read each game's saved cover again; one still missing or unreadable is
        then searched online when the converter's online covers are on (drain)."""
        for game in games:
            self.refreshing.add(game_key(game))
            self.cover_changed(game, request=False)
        self.request_covers()

    def online_covers(self):
        online = getattr(self.owner, 'online', None)
        try:
            return bool(online.get()) if online is not None else False
        except (AttributeError, tk.TclError):
            return False

    def scan_library(self):
        """The round ↻ button: Compiled Games' own Scan (the same command as its ↻ button), then library_refreshed."""
        view = self.owner.ensure_compiled_view()
        if not view.running:
            view.scan()
        self.draw_tabs()

    def library_refreshed(self):
        """A scan of the games ended: the shelves and every cover are read again."""
        self.thumbnails.clear()
        self.photos.clear()
        self.no_cover.clear()
        self.ratio_of.clear()
        self.aspects.clear()
        current = self.shelf_id() or self.memory.console
        self.build_shelves()
        self.select_shelf(self.index_of(current), keep_focus=True, slide=False)
        self.request_covers(reset=True)
        self.draw_tabs()

    def toggle_tv(self):
        self.owner.set_front_end_fullscreen(not self.owner.front_end_fullscreen)

    def take_focus(self):
        """After a switch to or from full screen, Windows may give the foreground to another window (the console that
        started the converter, say): the gamepad only drives the front-end while its window is in front, so it seemed
        lost (Arthur, 16 Nov 2026). Take the foreground and the keyboard back."""
        if not self.winfo_exists() or not self.winfo_viewable():
            return
        try:
            self.owner.app.focus_force()
            self.wall.focus_set()
        except tk.TclError:
            pass
