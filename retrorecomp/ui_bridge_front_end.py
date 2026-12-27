"""The front-end's services for the Rust interface (ui_bridge.py): what it remembers (front_end.Memory), the covers of its wall,
the box-art searches it asks for, the facts of a game's saved card, and the gamepad. No interface here: the wall, its strip,
its menus, its on-screen keyboard and every sentence it shows live in Rust (gui/src/wall*.rs); the rules are the Tk view's
(front_end_view.py), whose logic stays shared in front_end.py.

Covers cross as PNG files (ui_bridge_games.thumbnail), one `wall_cover` event each, read by a single worker in the order the
window asks (the covers on screen first); a new request replaces what was still waiting. Box-art searches run one at a time
(`wall_find`): the window keeps the queue of the ones waiting. The gamepad is read by a thread of its own every 40 ms while
the window lives (`pad`, asked at its start): front_end.GridPad turns the pads' state into events for the front-end and the
list of converted games, and the window says when they must not act (`pad_enable`: another window in front, a game
running)."""
from __future__ import annotations

import queue
import threading
import time

from .cover_sources import CoverServiceError
from .game_logs import record_exception, swallowed
from .transfers import transfer
from .ui_bridge_games import thumbnail
from .ui_bridge_online import background

OTHER = 'other:'         # the keys of « Other » (other_programs.py)
PAD_EVERY = 0.04
PAD_SAID = 3.0          # new pads are looked for this often, to name them in the log (the log's welcome plays first)
PAD_REOPEN = 1.0        # a failed poll: the gamepad library is opened again this often, until it answers


def pads_found(controller):
    """(name, the part of SDL that reads it, vendor:product) of every pad open now; none with a library that cannot say
    (tools/player_gamepad/converter_pads.c). Here and not in player_gamepad.py, which every game's host stamp hashes."""
    import ctypes as C
    describe = getattr(getattr(controller, 'lib', None), 'rr_converter_pads_describe', None)
    if describe is None or not controller.handle:
        return []
    describe.restype, describe.argtypes = C.c_int, [C.c_void_p, C.c_int, C.c_char_p, C.c_int]
    found = []
    for place in range(4):
        text = C.create_string_buffer(256)
        if describe(controller.handle, place, text, len(text)):
            found.append(tuple(text.value.decode('utf-8', 'replace').split('\t')))
    return found


class FrontEndServices:
    """Mixin of ui_bridge.Bridge: the front-end's memory, its covers, the searches of box art and the gamepad."""

    def front_end_setup(self):
        self.wall_lock = threading.Condition()
        self.wall_wanted = []               # the keys still to read, in the window's order
        self.wall_thread = None
        self.wall_finding = False
        self.wall_stop = threading.Event()
        self.pad_thread = None
        self.pad_on = threading.Event()     # the pads act (the window is in front, no game runs)
        self.pad_closing = threading.Event()
        self.pad_rest = threading.Event()   # a question opened: the next poll disarms the pad until it is at rest
        self.front_end_cards = None
        self.pad_controller = None
        self.pads_said = {}                 # the pads the log named, and how many of each

    def played_memory(self):
        """The front-end's memory (front_end.Memory), shared by the wall and every launch of a compiled game."""
        memory = getattr(self, 'front_end_memory', None)
        if memory is None:
            from .front_end import Memory
            memory = self.front_end_memory = Memory()
        return memory

    def wall_cards(self):
        if self.front_end_cards is None:
            from .game_details import Cards
            self.front_end_cards = Cards()
        return self.front_end_cards

    # --- what the front-end remembers --------------------------------------------------------------------------------
    def op_front_end(self):
        """The memory (console shown, order, covers per row, when each game was last played) and the preferences the wall
        follows: the actions menu's style and whether a missing cover is searched online when refreshed."""
        memory = self.played_memory()
        return {'console': memory.console, 'order': memory.order, 'columns': dict(memory.columns),
                'played': dict(memory.played), 'menu': 'list' if self.saved.get('front_end_menu') == 'list' else 'wheel',
                'online_cover': bool(self.saved.get('online_cover', True))}

    def op_front_end_save(self, console=None, order=None, columns=None):
        """The console shown, the order or a console's covers per row changed (front_end.Memory checks nothing more: the
        window's values are its own, within MIN_COLUMNS..MAX_COLUMNS)."""
        from .front_end import MAX_COLUMNS, MIN_COLUMNS, ORDERS
        memory = self.played_memory()
        if isinstance(console, str) and console:
            memory.console = console[:24]
        if order in ORDERS:
            memory.order = order
        if isinstance(columns, dict):
            for system, count in columns.items():
                if isinstance(system, str) and type(count) is int and MIN_COLUMNS <= count <= MAX_COLUMNS:
                    memory.columns[system[:24]] = count
        memory.save()
        return {}

    # --- the wall's covers ---------------------------------------------------------------------------------------------
    def op_wall_covers(self, keys):
        """Read the saved cover of each game (Cards.cached_cover: nothing searched, nothing read from the executable), in
        this order, replacing the keys still waiting: a `wall_cover` event each, its PNG or none (`removed`: by the player,
        so « Search the missing box art » leaves it)."""
        with self.wall_lock:
            self.wall_wanted = [key for key in keys if isinstance(key, str)]
            self.wall_lock.notify()
            if self.wall_thread is None:
                self.wall_thread = threading.Thread(target=self.wall_reader, daemon=True, name='retro-recomp-wall')
                self.wall_thread.start()
        return {}

    def wall_reader(self):
        while True:
            with self.wall_lock:
                while not self.wall_wanted and not self.wall_stop.is_set():
                    self.wall_lock.wait()
                if self.wall_stop.is_set():
                    return
                key = self.wall_wanted.pop(0)
            game = self.compiled_inventory.games.get(key)
            path, removed = None, False
            if game is not None or key.startswith(OTHER):
                try:                                # whatever one picture is: the next ones are read
                    if key.startswith(OTHER):       # a program of the player's own: the picture they gave (ui_bridge_programs.py)
                        path = self.program_thumbnail(self.program_picture(key))
                    else:
                        path = thumbnail(self.wall_cards().cached_cover(game))
                        removed = path is None and self.wall_cards().removed(game)
                except Exception as error:
                    swallowed('wall cover', error, ValueError)
                    path = None
            self.channel.event('wall_cover', key=key, path=path, removed=removed)

    @background
    def op_wall_icon(self, system):
        """The icon of a machine (machine_icons.icon), which stands for its games without box art: its PNG, or none (a machine
        the set does not know, or nothing cached while offline or with online covers off). A program of « Other » is asked by its key."""
        from . import machine_icons
        if str(system).startswith(OTHER):
            return {'path': self.program_thumbnail(self.program_icon(str(system)))}
        return {'path': thumbnail(machine_icons.icon(str(system), bool(self.saved.get('online_cover', True))))}

    def op_wall_find(self, keys, typed=''):
        """Search the box art of these games online (Cards.online_cover), one after the other: `wall_found` after each,
        with the count, and when GitHub's hourly limit returns once it is spent (HH:MM, local time). One search at a time:
        the window waits for the last event (done == total) before it asks the next."""
        games = [game for game in (self.compiled_inventory.games.get(key) for key in keys) if game is not None]
        if self.wall_finding or not games:
            return {'started': False}
        self.wall_finding = True
        cards, stop, typed = self.wall_cards(), self.wall_stop, str(typed or '')[:120]

        def search_all(told):
            from .front_end_common import search_limit_returns
            found = 0
            for done, game in enumerate(games, 1):
                if stop.is_set():
                    return
                try:
                    payload = cards.online_cover(game, typed) if typed else cards.online_cover(game)
                except Exception as error:
                    swallowed('online cover search', error, CoverServiceError, ValueError)
                    payload = None
                found += bool(payload)
                limit = None
                if done == len(games) or not payload:
                    try:
                        returns = search_limit_returns()
                    except Exception as error:
                        swallowed('cover search limit', error, CoverServiceError)
                        returns = None
                    limit = time.strftime('%H:%M', time.localtime(returns)) if returns else None
                told.moved(done)
                self.channel.event('wall_found', key=game.key, path=thumbnail(payload) if payload else None,
                                   done=done, total=len(games), found=found, limit=limit)

        def worker():
            try:
                with transfer('covers', total=len(games) if len(games) > 1 else 0) as told:
                    search_all(told)
            finally:
                self.wall_finding = False
        threading.Thread(target=worker, daemon=True, name='retro-recomp-wall-find').start()
        return {'started': True}

    def op_wall_facts(self, key, language):
        """The year and developer of a game's saved card (Compiled Games' « Fetch details »), for the details line."""
        game = self.compiled_inventory.games.get(key)
        if game is None:
            return {'facts': []}
        try:
            data = self.wall_cards().metadata(game, language)
        except (OSError, ValueError):
            return {'facts': []}
        release = str(data.get('release') or '')[:4]
        return {'facts': [value for value in (release if release.isdigit() else '', str(data.get('developer') or ''))
                          if value]}

    # --- the gamepad ---------------------------------------------------------------------------------------------------
    def op_pad(self, on):
        """Read the pads while the front-end shows (`on`), or stop. `available`: the gamepad library opened."""
        if not on:
            self.pad_closing.set()
            self.pad_on.clear()
            return {'available': False}
        if self.pad_thread is not None and self.pad_thread.is_alive():
            return {'available': self.pad_controller is not None}
        self.pad_closing.clear()
        opened = queue.SimpleQueue()
        self.pad_thread = threading.Thread(target=self.pad_reader, args=(opened,), daemon=True, name='retro-recomp-pad')
        self.pad_thread.start()
        return {'available': opened.get()}

    def pad_light(self):
        from .paths import PAD_LIGHTS
        light = self.saved.get('pad_light')
        return light if light in PAD_LIGHTS else 'orange'

    def op_pad_rest(self):
        """A question just opened in the window: a press already under way must not answer it. The next poll counts as
        disabled, so the pad acts again only once every button and stick is at rest (front_end.GridPad)."""
        self.pad_rest.set()
        return {}

    def op_pad_enable(self, on):
        """The pads act (True) or wait (False: another window in front, a game running, a dialog of the system)."""
        (self.pad_on.set if on else self.pad_on.clear)()
        return {}

    def pad_reader(self, opened):
        """Every PAD_EVERY while the window lives. The gamepad library is opened, polled and closed on this one thread, as SDL
        asks. `opened` says whether the first opening worked. Nothing ends the reader but the window: after a failure it waits
        PAD_REOPEN and opens the library again (`pad_ready` says it did), so a library that opens and then fails every poll
        costs one opening per PAD_REOPEN, not a busy loop."""
        controller, answered, first, failing = None, False, True, False
        try:
            while not self.pad_closing.is_set():
                try:
                    if controller is None:
                        from .front_end import GridPad
                        from .player_gamepad import Controller
                        controller = self.pad_controller = Controller(light=self.pad_light())
                        pad = GridPad()             # at rest first, as at the start
                        name_at = time.monotonic() + PAD_SAID
                        if not first:
                            self.channel.event('pad_ready')
                    if not answered:
                        answered = True
                        opened.put(True)
                    first = False
                    enabled = self.pad_on.is_set()
                    if self.pad_rest.is_set():
                        self.pad_rest.clear()
                        enabled = False
                    for event in pad.update(controller.poll(), time.monotonic(), enabled):
                        if isinstance(event, tuple):
                            self.channel.event('pad', button='move', dx=event[1], dy=event[2])
                        else:
                            self.channel.event('pad', button=event, dx=0, dy=0)
                    if time.monotonic() >= name_at:
                        name_at = time.monotonic() + PAD_SAID
                        self.pads_to_log(pads_found(controller))
                    self.pad_closing.wait(PAD_EVERY)
                except Exception:       # whatever failed (library, driver, a ctypes error): never the end of the reader
                    if not failing:
                        failing = True  # said once: a library that keeps failing does not fill the log
                        record_exception('pad reader')
                    first = False
                    if not answered:
                        answered = True
                        opened.put(False)
                    controller = self.pad_close(controller)
                    self.pad_closing.wait(PAD_REOPEN)
        finally:
            self.pad_close(controller)
            if not answered:
                opened.put(False)       # op_pad waits for it

    def pads_to_log(self, pads):
        """Each pad found, named once in the log (always English), with the part of SDL that reads it: what to ask a player whose
        pad does nothing. One that leaves and comes back is not said again; a second pad of the same kind is."""
        count = {}
        for key in pads:
            count[key] = count.get(key, 0) + 1
            if count[key] > self.pads_said.get(key, 0):
                self.pads_said[key] = count[key]
                name, driver, ids = key
                self.log(f'Gamepad found: {name} ({driver}, {ids})')

    def pad_close(self, controller):
        self.pad_controller = None
        if controller is not None:
            try:
                controller.close()
            except Exception:
                record_exception('pad close')
        return None

    def front_end_close(self):
        self.wall_stop.set()
        self.pad_closing.set()
        with self.wall_lock:
            self.wall_lock.notify_all()
