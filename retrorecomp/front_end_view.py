"""Front-end: the window shows the compiled games as a wall of box art, one console at a time.

Another presentation of the Compiled Games inventory (compiled_games.py): the same games, the same covers (the game
cards, game_details.Cards), the same launch (CompiledGamesView.launch) and the same box-art window (gui_covers). Only
the visible rows are drawn; covers are read and scaled off Tk, the visible ones first, and only a bounded number of
them is kept in memory. Mouse, keyboard and gamepad (front_end.GridPad) all work.
"""

from __future__ import annotations

from collections import OrderedDict, deque
from io import BytesIO
import queue
import threading
import time
import tkinter as tk
from tkinter import font as tkfont, ttk

from PIL import Image

from .themes import PALETTE as COLORS
from .front_end import (FOCUS_GROWTH, KEYBOARD, SCALE_TV, SCALE_WINDOW, Glide, GridPad, Notches, cell_aspect, favorites,
                        game_key, keyboard_move, move, search, shelves, sort_games, type_key)
from .front_end_menu import ActionsMenu
from .systems import available_profiles
from . import tk_later

# What the view's parts share (front_end_common), its drawing (front_end_drawing) and its actions (front_end_actions) are
# parts of this module (docs/STANDARDS.md rule 12): every name stays importable from here.
from .front_end_common import (  # noqa: F401
    BADGE_SPIN_MS, BADGE_IDLE_MS, BADGE_STEP, BADGE_DONE_S, search_limit_returns, KEEP_THUMBNAILS, KEEP_PHOTOS,
    FAVORITES, SEARCH, MENU_NOTES, Shelf, rounded)
from .front_end_drawing import FrontEndDrawing
from .front_end_actions import FrontEndActions


class CoverLoader:
    """One worker thread: reads each wanted game's saved cover through the game cards and scales it to `box`. The view
    gives it the games in the order it wants them (the visible ones first) and gets ('cover', key, image|None, ratio)
    back on `events`. Pillow only; no Tk call happens here."""
    def __init__(self, events, cards):
        self.events, self.cards = events, cards
        self.wanted, self.box, self.generation = [], (160, 220), 0
        self.done = set()
        self.condition = threading.Condition()
        self.closed = False
        threading.Thread(target=self.run, daemon=True).start()

    def want(self, games, box, *, reset=False):
        with self.condition:
            if reset or box != self.box:
                self.done.clear()
                self.generation += 1
            self.box = box
            self.wanted = [game for game in games if game_key(game) not in self.done]
            self.condition.notify()

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify()

    def run(self):
        while True:
            with self.condition:
                while not self.closed and not self.wanted:
                    self.condition.wait()
                if self.closed:
                    return
                game = self.wanted.pop(0)
                key, box, generation = game_key(game), self.box, self.generation
                if key in self.done:
                    continue
                self.done.add(key)
            image, ratio = None, None
            try:
                # Only what is already saved (Cards.cached_cover): nothing is searched or read from the executable,
                # so hundreds of games stay quick; a game without one shows its placeholder until the player asks
                # for the missing covers online.
                payload = self.cards.cached_cover(game)
                if payload:
                    with Image.open(BytesIO(payload)) as source:
                        ratio = source.width / source.height if source.height else None
                        picture = source.convert('RGBA')
                    picture.thumbnail((max(1, round(box[0] * FOCUS_GROWTH)), max(1, round(box[1] * FOCUS_GROWTH))),
                                      Image.Resampling.LANCZOS)
                    image = Image.new('RGB', picture.size, COLORS['background'])
                    image.paste(picture, mask=picture.getchannel('A'))
            except Exception:
                image, ratio = None, None
            self.events.put(('cover', generation, key, image, ratio))


class FrontEndView(FrontEndDrawing, FrontEndActions, ActionsMenu, tk.Frame):
    def __init__(self, owner, parent, *, memory=None, cards=None):
        super().__init__(parent, bg=COLORS['background'])
        self.owner, self.tr = owner, owner.tr
        self.memory = memory or owner.played_memory()
        from .game_details import Cards
        self.cards = cards or Cards()
        self.events = queue.Queue()
        self.loader = CoverLoader(self.events, self.cards)
        self.profiles = available_profiles()
        self.shelves, self.shelf, self.games = [], 0, []
        self.focus_index = 0
        self.aspects = {}                 # shelf id -> the shape of its cover slots
        self.ratio_of = {}                # game key -> width / height of its cover
        self.all_games, self.console_names = [], {}
        # The search over every console: its entry in the strip exists while `search_open`; `editing` while the
        # on-screen keyboard is up. `return_shelf`: the console to go back to from the search or the favourites.
        self.query, self.search_open, self.editing, self.kb = '', False, False, (0, 0)
        self.return_shelf = ''
        self.hover_tool = None
        self.thumbnails = OrderedDict()   # key -> PIL image at the focused size
        self.no_cover = set()
        self.photos = OrderedDict()       # (key, width, height) -> PhotoImage
        self.layout = None
        self.menu_items, self.menu_index = None, 0
        self.menu_heading = None   # a question in place of the game's title (« Leave the front-end? »)
        # Games chosen with Ctrl / Shift + click (or Ctrl+A) on the console shown: the menu then acts on all of them.
        self.selected, self.anchor = set(), 0
        self.searching = None      # (done, total, found) while covers are searched online
        self.search_queue = deque()    # (identity, games) of the searches asked while one runs: one worker at a time
        self.typed_searches = {}       # identity -> the title the player typed for that search (find_covers_by_title)
        self.search_identity = None    # what the running search is for (a console, or the games asked)
        self.search_games = {}         # key -> game of the running search: its covers refresh whatever shelf is shown
        self.search_stop = threading.Event()   # set when the view is destroyed: the worker leaves between two games
        self.refreshing = set()    # keys of the covers asked again (« Refresh »): searched online if still missing
        self.search_result = None  # (total, total, found) once the last search of covers ended
        self.controller, self.pad = None, GridPad()
        self.jobs = {}                 # the view's own `after` jobs, cancelled when it is destroyed
        self.pad_seen = False
        self.force_pad_hints = False
        self.pixel_pictures = {}       # the drawn pictures of the strip and the footer (pixel), kept for Tk
        self.scale = self.wanted_scale()
        self.fonts()

        self.tabs = tk.Canvas(self, bg=COLORS['background'], highlightthickness=0, height=self.cx(38))
        self.tabs.pack(fill='x', padx=12, pady=(4, 0))
        self.details = tk.Canvas(self, bg=COLORS['header'], highlightthickness=0, height=self.cx(44))
        self.details.pack(side='bottom', fill='x')
        middle = tk.Frame(self, bg=COLORS['background'])
        middle.pack(fill='both', expand=True)
        self.wall = tk.Canvas(middle, bg=COLORS['background'], highlightthickness=0, yscrollincrement=1,
                              takefocus=True)
        self.scrollbar = ttk.Scrollbar(middle, orient='vertical', command=self.scroll_to)
        self.wall.configure(yscrollcommand=self.scrolled)
        self.scrollbar.pack(side='right', fill='y')
        self.wall.pack(side='left', fill='both', expand=True)
        self.wall.bind('<Configure>', lambda event: self.relayout())
        self.tabs.bind('<Configure>', lambda event: self.draw_tabs())
        self.details.bind('<Configure>', lambda event: self.draw_details())
        self.tabs.bind('<Button-1>', self.tab_clicked)
        self.tabs.bind('<Motion>', self.tab_motion)
        self.tabs.bind('<Leave>', self.tab_motion)
        # The wheel over the strip changes console, one notch for one, like LB / RB (Arthur, 21 Nov 2026: many consoles
        # and no gamepad); Ctrl+Left / Ctrl+Right do the same from anywhere in the front-end (previous_console and
        # next_console, bound below).
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.tabs.bind(sequence, self.strip_wheel)
        # The strip's band slides under its centre (LB / RB, a click), the wheel counts in notches; the actions
        # menu turns the same way (front_end_menu.py).
        self.strip = Glide('slide', self.later, self.winfo_exists, self.draw_tabs)
        self.strip_notches = Notches()
        self.menu_setup()
        from .tooltips import Tooltip
        self.hints = [Tooltip(self.tabs, text, item=tag) for tag, text in (
            ('tool_badge', lambda: self.tr('queue_pill', count=self.badge_count)),
            ('tool_favorites', lambda: self.tr('front_end_tip_favorites')),
            ('tool_search', lambda: self.tr('front_end_tip_search')),
            ('tool_fewer', lambda: self.tr('front_end_fewer_covers')),
            ('tool_more', lambda: self.tr('front_end_more_covers')),
            ('tool_count', lambda: self.tr('front_end_per_row', count=self.layout.columns if self.layout else 0)),
            ('tool_screen', lambda: self.tr('front_end_tv_leave' if self.owner.front_end_fullscreen
                                            else 'front_end_tv')),
            ('tool_scan', lambda: self.tr('scan_games') + '\n' + self.tr('tip_scan_games')))]
        self.wall.bind('<Button-1>', self.clicked)
        self.wall.bind('<Double-1>', lambda event: self.play())
        self.wall.bind('<Button-3>', self.context_menu)
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.wall.bind(sequence, self.wheel)
        # Ctrl + wheel: more or fewer covers per row, like a zoom.
        for sequence in ('<Control-MouseWheel>', '<Control-Button-4>', '<Control-Button-5>'):
            self.wall.bind(sequence, self.zoom_wheel)
        for sequence, action in (('<Left>', lambda: self.step(-1, 0)), ('<Right>', lambda: self.step(1, 0)),
                                 ('<Up>', lambda: self.step(0, -1)), ('<Down>', lambda: self.step(0, 1)),
                                 ('<Prior>', lambda: self.page(-1)), ('<Next>', lambda: self.page(1)),
                                 ('<Home>', lambda: self.end(-1)), ('<End>', lambda: self.end(1)),
                                 ('<Return>', self.accept), ('<KP_Enter>', self.accept),
                                 ('<Escape>', self.back), ('<BackSpace>', self.back),
                                 ('<Tab>', lambda: self.switch(1)), ('<Shift-Tab>', lambda: self.switch(-1)),
                                 ('<ISO_Left_Tab>', lambda: self.switch(-1)),
                                 ('<space>', self.open_menu), ('<App>', self.open_menu),
                                 ('<minus>', lambda: self.change_columns(-1)),
                                 ('<KP_Subtract>', lambda: self.change_columns(-1)),
                                 ('<plus>', lambda: self.change_columns(1)), ('<equal>', lambda: self.change_columns(1)),
                                 ('<KP_Add>', lambda: self.change_columns(1)),
                                 ('<Control-a>', self.select_all), ('<Control-A>', self.select_all),
                                 ('<Control-f>', self.open_search), ('<Control-F>', self.open_search),
                                 ('<F3>', self.open_search),
                                 ('<Shift-F10>', self.open_menu), ('<F11>', self.toggle_tv)):
            try:
                self.wall.bind(sequence, lambda event, action=action: self.key(event, action))
            except tk.TclError:          # a key this platform's Tk does not name (Windows' App is X11's Menu): left out
                pass
        try:
            self.wall.bind('<Menu>', lambda event: self.key(event, self.open_menu))      # the menu key on X11
        except tk.TclError:
            pass
        self.wall.bind('<Key>', self.letter)
        # Ctrl+Left / Ctrl+Right: the previous or next console, like LB / RB. More specific than the plain arrows (which
        # move between covers) and than the <Key> letters, so Tk runs only these; nothing else of the front-end uses them.
        for widget in (self.wall, self.tabs, self.details):
            widget.bind('<Control-Left>', self.previous_console)
            widget.bind('<Control-Right>', self.next_console)
        self.later('drain', 30, self.drain)
        # The recompilations running (the converter's counter, queue_counts): a ring that turns with their number at the
        # top right, a green tick for 3 s once they are all done, nothing otherwise (Arthur, 30 Nov 2026).
        self.badge_count, self.badge_done_until, self.badge_angle = 0, 0.0, 90
        self.later('badge', BADGE_IDLE_MS, self.badge_tick)

    # ---- sizes and fonts
    def px(self, value):
        return max(1, round(value * self.scale))

    def cx(self, value):
        """Sizes of the two bars: in full screen they grow far less than the covers, so they stay thin (Arthur)."""
        return max(1, round(value * (1.15 if self.scale > 1 else 1.0)))

    def fonts(self):
        family = self.owner.ui_font
        self.font_title = tkfont.Font(root=self, family=family, size=self.px(9))
        self.font_focus = tkfont.Font(root=self, family=family, size=self.px(9), weight='bold')
        self.font_tab = tkfont.Font(root=self, family=family, size=self.px(11))
        self.font_tab_bold = tkfont.Font(root=self, family=family, size=self.px(11), weight='bold')
        # The actions menu's text where its rows would not fit otherwise: its readable floor (menu_geometry()).
        self.font_menu_small = tkfont.Font(root=self, family=family, size=self.px(10))
        self.font_small = tkfont.Font(root=self, family=family, size=self.px(8))
        self.font_strip = tkfont.Font(root=self, family=family, size=self.cx(10))
        self.font_strip_bold = tkfont.Font(root=self, family=family, size=self.cx(10), weight='bold')
        self.font_chosen = tkfont.Font(root=self, family=family, size=self.cx(12), weight='bold')
        self.font_count = tkfont.Font(root=self, family=family, size=self.cx(8))
        self.font_detail = tkfont.Font(root=self, family=family, size=self.cx(11), weight='bold')
        self.font_hint = tkfont.Font(root=self, family=family, size=self.cx(9))
        self.font_glyph = tkfont.Font(root=self, family=family, size=self.cx(8), weight='bold')

    def wanted_scale(self):
        return SCALE_TV if getattr(self.owner, 'front_end_fullscreen', False) else SCALE_WINDOW

    def relocalize(self):
        """The interface language changed: names of the favourites and the search, fonts, every text drawn."""
        current = self.shelf_id()
        if self.shelves:
            self.build_shelves()
            self.shelf = self.index_of(current)
        self.apply_scale()

    def apply_scale(self):
        self.scale = self.wanted_scale()
        self.fonts()
        self.tabs.configure(height=self.cx(38))
        self.details.configure(height=self.cx(44))
        self.photos.clear()
        self.relayout(reload=True)
        self.draw_tabs()

    # ---- data
    def build_shelves(self):
        """The strip's entries: the search (while it is open) and the favourites, both over every console, then the
        consoles that have games."""
        consoles = shelves(self.owner.compiled_inventory.snapshot(), self.profiles)
        self.all_games = [game for _, games in consoles for game in games]
        self.console_names = {profile.id: profile.name for profile in self.profiles}
        virtual = [(Shelf(FAVORITES, self.tr('front_end_favorites')), favorites(self.all_games))]
        if self.search_open:
            virtual.insert(0, (Shelf(SEARCH, self.tr('front_end_search')), search(self.all_games, self.query)))
        self.shelves = virtual + consoles

    def shelf_id(self):
        return self.shelves[self.shelf][0].id if self.shelves else ''

    def index_of(self, shelf_id):
        """The strip index of a shelf id; the first console when it is not there (the favourites when there is
        no console at all)."""
        ids = [entry.id for entry, _ in self.shelves]
        if shelf_id in ids:
            return ids.index(shelf_id)
        return next((i for i, name in enumerate(ids) if name not in (FAVORITES, SEARCH)), 0)

    def show(self):
        """Read the inventory again (the view may have been away while games were converted) and draw."""
        current = self.shelf_id() or self.memory.console
        self.build_shelves()
        self.select_shelf(self.index_of(current), keep_focus=True, slide=False)
        self.start_controller()
        self.wall.focus_set()

    def select_shelf(self, index, keep_focus=False, slide=True):
        if not self.shelves:
            self.games = []
            self.relayout()
            self.draw_tabs()
            return
        index %= len(self.shelves)
        previous = self.games[self.focus_index] if keep_focus and self.games else None
        if slide and index != self.shelf:
            # The band slides under the centre: the new entry comes from the side it was on.
            count = len(self.shelves)
            forward = (index - self.shelf) % count
            self.strip.start((1 if forward <= count - forward else -1) * self.cx(110))
        self.shelf = index
        entry, games = self.shelves[index]
        if entry.id != SEARCH:
            self.memory.console = entry.id
            self.memory.save()
        self.selected.clear()
        self.games = sort_games(games, self.memory.order, self.memory.played)
        keys = [game_key(game) for game in self.games]
        self.focus_index = keys.index(game_key(previous)) if previous and game_key(previous) in keys else 0
        self.close_menu(draw=False)
        self.wall.yview_moveto(0)
        self.relayout(reload=True)
        self.draw_tabs()

    # ---- the favourites and the search, over every console
    def toggle_favorites(self):
        """The star: the favourites of every console, and back to the console it was opened from."""
        if self.editing:
            self.finish_editing()
        if self.shelf_id() == FAVORITES:
            self.select_shelf(self.index_of(self.return_shelf))
        else:
            if self.shelf_id() != SEARCH:
                self.return_shelf = self.shelf_id()
            self.select_shelf(self.index_of(FAVORITES))

    def open_search(self):
        """The search of a title over every console: its entry joins the strip and the keyboard comes up."""
        self.close_menu(draw=False)
        if not self.search_open:
            if self.shelf_id() != FAVORITES:
                self.return_shelf = self.shelf_id()
            self.search_open = True
        self.editing, self.kb = True, (0, 0)
        self.refresh_search()

    def refresh_search(self):
        self.build_shelves()
        self.aspects.pop(SEARCH, None)
        self.select_shelf(self.index_of(SEARCH), slide=False)

    def finish_editing(self):
        """The keyboard goes; the results stay (an empty search closes)."""
        self.editing = False
        if not self.query.strip():
            self.close_search()
        else:
            self.draw_tabs()
            self.draw_wall()
            self.draw_details()

    def close_search(self):
        self.editing, self.search_open, self.query = False, False, ''
        self.build_shelves()
        self.select_shelf(self.index_of(self.return_shelf), slide=False)

    def type(self, key):
        """One key of the search: a character, 'space', 'delete' or 'done'."""
        if key == 'done':
            self.finish_editing()
            return
        query = type_key(self.query, key)
        if query != self.query:
            self.query = query
            self.refresh_search()

    def key(self, event, action):
        """A bound key: while the search is typed it goes to the search (F11 still switches the screen)."""
        if self.editing and event.keysym != 'F11':
            self.edit_key(event)
        else:
            action()
        return 'break'

    def edit_key(self, event):
        symbol = event.keysym
        if symbol in ('Return', 'KP_Enter'):
            self.finish_editing()
        elif symbol == 'Escape':
            self.close_search()
        elif symbol == 'BackSpace':
            self.type('delete')
        elif symbol in ('Left', 'Right', 'Up', 'Down'):
            dx = {'Left': -1, 'Right': 1}.get(symbol, 0)
            dy = {'Up': -1, 'Down': 1}.get(symbol, 0)
            self.kb = keyboard_move(*self.kb, dx, dy)
            self.draw_wall()
        elif event.char and event.char.isprintable():
            self.type(event.char)

    def focused(self):
        return self.games[self.focus_index] if self.games else None

    def set_order(self, order):
        self.memory.order = order
        self.memory.save()
        game = self.focused()
        self.games = sort_games(self.games, order, self.memory.played)
        if game:
            self.focus_index = self.games.index(game)
        self.relayout(reload=True)
        self.see(self.focus_index)

    # ---- moving
    def step(self, dx, dy):
        if self.editing:
            self.kb = keyboard_move(*self.kb, dx, dy)
            self.draw_wall()
            return
        if self.menu_items is not None:
            self.menu_step(dy or dx)
            return
        if self.layout and self.games:
            self.go(move(self.focus_index, len(self.games), self.layout.columns, dx, dy))

    def page(self, direction):
        if self.menu_items is not None:
            self.menu_page(direction)
            return
        if self.layout and self.games:
            rows = max(1, self.wall.winfo_height() // self.layout.tile_height)
            self.go(min(len(self.games) - 1, max(0, self.focus_index + direction * rows * self.layout.columns)))

    def end(self, direction):
        """Home and End: the first or last game, or the first or last row of the menu while it is open."""
        if self.menu_items is not None:
            self.menu_select(0 if direction < 0 else len(self.menu_items) - 1, -direction)
        else:
            self.go(0 if direction < 0 else len(self.games) - 1)

    def go(self, index):
        if not self.games:
            return
        index = min(max(index, 0), len(self.games) - 1)
        if index != self.focus_index:
            self.focus_index = index
            self.see(index)
            self.draw_wall()
            self.draw_details()

    def see(self, index):
        if not self.layout:
            return
        _, top = self.layout.origin(index)
        top -= round(self.layout.cover_height * (FOCUS_GROWTH - 1)) + self.px(8)
        bottom = top + self.layout.tile_height + self.px(8)
        view_top = self.wall.canvasy(0)
        view_height = self.wall.winfo_height()
        total = max(1, self.layout.height(len(self.games)))
        if top < view_top:
            self.wall.yview_moveto(max(0, top) / total)
        elif bottom > view_top + view_height:
            self.wall.yview_moveto(max(0, bottom - view_height) / total)
        self.request_covers()

    def switch(self, direction):
        if self.menu_items is None and self.shelves and not self.editing:
            self.select_shelf(self.shelf + direction)

    def previous_console(self, event=None):
        """Ctrl+Left: the previous console, as LB. While the search is typed it does nothing (switch())."""
        self.switch(-1)
        return 'break'

    def next_console(self, event=None):
        """Ctrl+Right: the next console, as RB."""
        self.switch(1)
        return 'break'

    def strip_wheel(self, event):
        """The wheel over the strip: up is the previous console, down the next, one notch for one; round like LB / RB."""
        notches = self.strip_notches.take(event)
        for _ in range(abs(notches)):
            self.switch(1 if notches > 0 else -1)
        return 'break'

    def letter(self, event):
        """A letter or digit jumps to the next game whose title starts with it (it types while the search is)."""
        if self.editing:
            self.edit_key(event)
            return 'break'
        char = event.char.casefold() if event.char and event.char.isprintable() and not event.char.isspace() else ''
        if not char or self.menu_items is not None or not self.games:
            return None
        count = len(self.games)
        for step in range(1, count + 1):
            index = (self.focus_index + step) % count
            if self.games[index].title.casefold().startswith(char):
                self.go(index)
                break
        return 'break'

    # ---- mouse
    def scroll_to(self, *args):
        self.wall.yview(*args)

    def scrolled(self, first, last):
        self.scrollbar.set(first, last)
        if self.layout:
            pending = getattr(self, '_scroll_pending', None)
            if pending is None:
                self._scroll_pending = self.later('scroll', 15, self.after_scroll)

    def after_scroll(self):
        self._scroll_pending = None
        self.draw_wall()
        self.request_covers()

    def zoom_wheel(self, event):
        self.change_columns(1 if getattr(event, 'num', 0) == 5 or getattr(event, 'delta', 0) < 0 else -1)
        return 'break'

    def wheel(self, event):
        if self.menu_items is not None:
            self.menu_wheel(event)       # the menu's rows, a notch a row
            return 'break'
        delta = -1 if getattr(event, 'num', 0) == 4 or getattr(event, 'delta', 0) > 0 else 1
        self.wall.yview_scroll(delta * max(40, (self.layout.tile_height // 3) if self.layout else 60), 'units')
        return 'break'

    def clicked(self, event):
        self.wall.focus_set()
        if self.editing:
            hit = self.keyboard_hit(event.x, event.y)
            if hit is not None:
                self.kb = hit
                self.type(KEYBOARD[hit[0]][hit[1]])
                if self.editing:
                    self.draw_wall()
                return
            self.finish_editing()
            if self.shelf_id() != SEARCH:
                return
        if self.menu_items is not None:
            self.menu_click(event.x, event.y)
            return
        index = self.layout.at(self.wall.canvasx(event.x), self.wall.canvasy(event.y), len(self.games)) \
            if self.layout else None
        if index is None:
            return
        control, shift = bool(event.state & 0x4), bool(event.state & 0x1)
        if control or shift:
            if not self.selected and not shift:
                self.selected.add(game_key(self.games[self.focus_index]))
            if shift:
                low, high = sorted((self.anchor, index))
                self.selected.update(game_key(game) for game in self.games[low:high + 1])
            else:
                key = game_key(self.games[index])
                self.selected.symmetric_difference_update({key})
                self.anchor = index
        else:
            if self.selected:
                self.selected.clear()
                self.draw_wall()
            self.anchor = index
        self.go(index)
        self.draw_wall()
        self.draw_details()

    def chosen(self):
        """The games the menu acts on: the selection, else the focused game."""
        if self.selected:
            return [game for game in self.games if game_key(game) in self.selected]
        return [self.focused()] if self.games else []

    def select_all(self):
        if self.menu_items is None and self.games:
            self.selected = {game_key(game) for game in self.games}
            self.draw_wall()
            self.draw_details()

    def tab_clicked(self, event):
        tool = self.tool_at(event.x)
        if tool == 'screen':
            self.toggle_tv()
        elif tool == 'favorites':
            self.toggle_favorites()
        elif tool == 'search':
            self.finish_editing() if self.editing else self.open_search()
        elif tool in ('fewer', 'more'):
            self.change_columns(-1 if tool == 'fewer' else 1)
        elif tool == 'scan':
            self.scan_library()
        elif not self.editing:
            for left, right, index in getattr(self, 'tab_boxes', []):
                if left <= event.x <= right:
                    # U7 (Arthur, 6 December 2026): a click on the console already chosen opens the consoles menu, as
                    # X + Y does on the pad (Q9); a click on another one chooses it
                    if index == self.shelf:
                        self.open_consoles_menu()
                    else:
                        self.select_shelf(index)
                    break
        self.wall.focus_set()

    def context_menu(self, event):
        """Right-click: on a chosen game the selection stays (the menu acts on all of them); elsewhere it is that game."""
        index = self.layout.at(self.wall.canvasx(event.x), self.wall.canvasy(event.y), len(self.games)) \
            if self.layout and self.menu_items is None else None
        if index is not None and game_key(self.games[index]) in self.selected:
            self.go(index)
        elif self.menu_items is None:
            self.clicked(event)
        if self.games:
            self.open_menu()

    # ---- the gamepad and the loader's results
    def start_controller(self):
        if self.controller is not None:
            return
        try:
            from .player_gamepad import Controller, light_choice
            self.controller = Controller(light=light_choice(self.owner))
        except (OSError, AttributeError):
            self.controller = None
            return
        self.pad = GridPad()
        self.draw_details()
        self.later('pad', 40, self.poll_controller)

    def close_controller(self):
        if self.controller is not None:
            self.controller.close()
            self.controller = None

    def poll_controller(self):
        if not self.winfo_exists() or self.controller is None:
            return
        # The next poll first: an error in one action must never stop the gamepad for the rest of the session.
        self.later('pad', 40, self.poll_controller)
        compiled = self.owner.compiled_view
        running = compiled is not None and compiled.game_process is not None and compiled.game_process.poll() is None
        focus = self.focus_displayof()
        dialog = self.dialog_focus()
        enabled = (self.winfo_viewable() and not running and focus is not None
                   and (dialog is not None or (not self.owner.busy and focus.winfo_toplevel() is self.owner.app
                                               and self.grab_current() is None)))
        try:
            events = self.pad.update(self.controller.poll(), time.monotonic(), enabled)
        except OSError:
            self.close_controller()
            return
        for event in events:
            try:
                self.dialog_pad_event(event, dialog) if dialog is not None else self.pad_event(event)
            except Exception:
                import traceback
                traceback.print_exc()

    def pad_event(self, event):
        if self.editing and not isinstance(event, tuple):
            # The search's keyboard: A types the key, X deletes, Y is a space, Start (or Back) keeps the results,
            # B gives the search up.
            if event == 'a':
                self.type(KEYBOARD[self.kb[0]][self.kb[1]])
                if self.editing:
                    self.draw_wall()
            elif event in ('x', 'y'):
                self.type('delete' if event == 'x' else 'space')
            elif event in ('start', 'back'):
                self.finish_editing()
            elif event == 'b':
                self.close_search()
            return
        if isinstance(event, tuple):
            self.step(event[1], event[2])
        elif event == 'a':
            self.accept()
        elif event == 'b':
            self.back()
        elif event in ('l2', 'r2'):
            # L2: more covers per row; R2: fewer, larger covers (this console only, remembered; Arthur, 16 Nov 2026).
            self.change_columns(1 if event == 'l2' else -1)
        elif event == 'consoles':
            self.open_consoles_menu()       # X and Y together (Arthur, 6 Dec 2026, Q9), like Square + Triangle
        elif event in ('start', 'y'):
            self.open_menu()                # Y acts when it is let go, and not when X was pressed with it
        elif event == 'x' and self.menu_items is None:
            # X: full screen and back (Arthur: on one of the four main buttons, like the actions on Y), when it is let go.
            self.toggle_tv()
        elif event in ('lb', 'rb') and self.menu_items is not None:
            self.menu_page(-1 if event == 'lb' else 1)      # LB / RB: a page of the menu's rows
        elif event in ('lb', 'rb'):
            self.switch(-1 if event == 'lb' else 1)
        elif event == 'back' and self.menu_items is None:
            self.open_search()         # Back / View: the search; the order is in the actions

    def drain(self):
        if not self.winfo_exists():
            return
        changed, lost, covers = False, [], False
        try:
            while True:
                kind, generation, key, image, ratio = self.events.get_nowait()
                if kind == 'found':
                    game = self.search_games.get(key)
                    if game is not None and image:
                        self.cover_changed(game, request=False)
                        covers = True
                    done, total, found = generation
                    self.searching = None if done >= total else generation
                    self.search_result = generation if done >= total else None
                    if done >= total:
                        self.next_search()
                    self.draw_details()
                    self.owner.update_queue_pill()
                    continue
                if key in self.refreshing:
                    self.refreshing.discard(key)
                    if image is None and self.online_covers():
                        lost.append(key)
                if image is None:
                    self.no_cover.add(key)
                else:
                    self.forget_photos(key)
                    self.thumbnails[key] = image
                    self.thumbnails.move_to_end(key)
                    while len(self.thumbnails) > KEEP_THUMBNAILS:
                        old, _ = self.thumbnails.popitem(last=False)
                        with self.loader.condition:
                            self.loader.done.discard(old)
                    if ratio:
                        self.ratio_of[key] = ratio
                changed = True
        except queue.Empty:
            pass
        if covers:
            self.request_covers()
        if changed:
            self.update_aspect()
            self.draw_wall()
        if lost and not self.searching:
            self.find_covers([game for game in self.games if game_key(game) in lost])
        self.later('drain', 30, self.drain)

    def update_aspect(self):
        """Once a dozen covers of the shelf are read, its slots take their shape (once per console; again for
        each new search)."""
        shelf = self.shelf_id()
        if not shelf or shelf in self.aspects:
            return
        found = [self.ratio_of[key] for key in map(game_key, self.games) if key in self.ratio_of]
        if not found or len(found) < min(12, len(self.games)):
            return
        self.aspects[shelf] = cell_aspect(found)
        self.relayout(reload=True)

    def later(self, name, delay, callback):
        """`after`, remembered by name, so that destroying the view cancels what is still waiting."""
        job = tk_later.later(self, delay, callback)
        self.jobs[name] = job
        return job

    def destroy(self):
        self.search_stop.set()
        self.search_queue.clear()
        self.loader.close()
        self.close_controller()
        for job in getattr(self, 'jobs', {}).values():
            tk_later.cancel(self, job)
        super().destroy()
