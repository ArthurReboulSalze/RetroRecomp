"""« My phone » and « Convert for Android » for the window (phone_link.py has the transfer, android_build.py the making, android_copies.py the versions
that stay here): the number typed once, the switch that serves this computer's games to the phones it knows, the Android versions made ahead of time, and
one state the window draws, told by the event `phone`. The phone fetches: its page « My PC » is open and its player ticks, or nothing leaves. While the switch
is on, a quiet question every few seconds asks whether that page is open. A game is made on the window's own line of conversions, so that Pause, Stop and the
sharing of the computer hold for it as for any other."""
from __future__ import annotations

import contextlib
import threading
import time
from pathlib import Path

from . import android_app, android_build, android_copies, android_kit, phone_link, phone_work
from .i18n import english_of, log_text
from .throttle import Throttle
from .ui_bridge_bundles import background

EVERY = 3.0
TELL_EVERY = 0.25
LOOK_EVERY = 30.0
PENDING = ('waiting', 'making')
SERVING = 'phone_serving'                   # the preference: absent, off


class PhoneServices:
    """Mixin of ui_bridge.Bridge: op_phone*, op_row_android, the hooks of a conversion that makes both games, and the thread that waits for the phones."""

    phone_thread = None
    phone_halted = False                            # Stop was chosen while a phone's game was made: the ones after it are not
    phone_served: dict = {}                         # the phones whose page is open, each with a thread of its own and what stops it
    phone_copies = None                             # android_copies.Copies, from phone_setup on
    phone_progress = android_build.Progress()       # of the game that is made for a phone's tick now
    phone_notice = ''                               # which side is to be updated: phone_app_old, phone_pc_old
    phone_timer = None
    phone_theme = None                              # the window's colours, for the app of a phone (phone_link.theme)
    phone_work = phone_work.Work(None)              # what the window shows of the game made now; the bridge's own from phone_setup on
    phone_judged: dict = {}                         # {game: (what was read, whether its version here is older)}
    phone_rows_told: dict = {}                      # what the rows of both lists were last told
    phone_rows_lock = threading.Lock()
    phone_asks: dict = {}                           # {game: what happens to it now}, in the order of the card
    phone_state_lock = threading.RLock()            # phone_asks and the timer; nothing else is taken under it
    phone_app_lock = threading.Lock()               # one download of the app at a time: the next one waits for the end of the one stopped
    phone_app_stopped = 0                           # the last download of the app that was stopped, by its number

    def phone_setup(self):
        self.phone_stop = threading.Event()
        self.phone_lock = threading.Lock()
        self.phone_served, self.phone_asks, self.phone_judged, self.phone_rows_told = {}, {}, {}, {}
        self.phone_rows_lock = threading.Lock()
        self.phone_copies = android_copies.Copies()
        self.phone_work = phone_work.Work(lambda state: self.channel.event('phone_work', on=state is not None, **(state or {})), self.phone_waiting, self.phone_stoppable)
        self.phone_watch()

    def phone_close(self):
        stop = getattr(self, 'phone_stop', None)
        if stop is not None:
            self.phone_work.close()
            stop.set()
            for one in list(self.phone_served.values()):
                one.set()

    @staticmethod
    def phone_available() -> bool:
        """This converter can make a phone's game: its kit is here, or can be fetched."""
        return android_kit.available()

    # --- what the window draws

    def op_phone(self):
        return {'available': self.phone_available(), **self.phone_state(), 'work': self.phone_work.state()}

    def op_phone_colours(self, name, colours):
        """The window's theme, as it draws it: the app wears it when it follows this computer. Said with the list of games, to a paired phone only."""
        self.phone_theme = phone_link.theme(name, colours)
        return {}

    def phone_waiting(self) -> list:
        """The games asked for here and not made yet, but for the rows of the queue: those wait in the queue, which shows them."""
        with self.phone_state_lock:
            return [(key, ask['title'], ask['system']) for key, ask in self.phone_asks.items() if ask['state'] in PENDING and not ask.get('row') and not ask.get('beside')]

    def phone_stoppable(self) -> bool:
        """The line makes the phone's games and nothing else: stopping them is stopping it."""
        line = self.line
        return line is not None and not self.cancel.is_set() and line.batch_side is None and line.reconvert_side is None

    def op_phone_stop(self):
        """The × of the strip: the game being made for the phone and those that wait. Never a row of the queue, nor a reconversion."""
        return self.op_stop(now=True) if self.phone_stoppable() else {'stopped': False}

    def phone_state(self) -> dict:
        """The switch, the phones (the last one used first), how much is kept here, and what happens now: asked for, made, on its way, arrived, failed."""
        copies = {} if self.phone_copies is None else self.phone_copies.all()
        with self.phone_state_lock:
            rows = [{'key': key, 'title': ask['title'], 'system': ask['system'], 'state': ask['state'], 'share': round(ask.get('share', 0), 3), 'why': ask.get('why', '')} for key, ask in self.phone_asks.items()]
        return {'serving': self.phone_serving(), 'known': [{'id': one.id, 'name': one.name, 'connected': one.id in self.phone_served} for one in phone_link.known()],
                'ready': len(copies), 'size': sum(copy.size for copy in copies.values()), 'notice': self.phone_notice, 'games': rows}

    def phone_serving(self) -> bool:
        return self.saved.get(SERVING) is True

    def op_phone_serve(self, on):
        """The switch. Off: no phone is looked for, and what is on its way ends."""
        self.phone_turn(bool(on))
        return self.op_phone()

    def phone_turn(self, on: bool):
        if on != self.phone_serving():
            self.set_preferences({SERVING: on})
        if on:
            self.phone_watch()
        else:
            for one in list(self.phone_served.values()):
                one.set()
            self.phone_notice = ''
        self.phone_changed()

    def phone_changed(self):
        """The window is told, a few times a second at most."""
        with self.phone_state_lock:
            if self.phone_timer is None:
                self.phone_timer = threading.Timer(TELL_EVERY, self.phone_tell)
                self.phone_timer.daemon = True
                self.phone_timer.start()

    def phone_tell(self):
        with self.phone_state_lock:
            self.phone_timer = None
        self.channel.event('phone', **self.phone_state())
        with self.phone_rows_lock:                  # one comparison at a time: a row is told what it is now, last
            for name, now in (('games_android', self.phone_games()), ('rows_android', {key: self.phone_row(item) for key, item in list(self.items.items())})):
                before, self.phone_rows_told[name] = self.phone_rows_told.get(name, {}), now
                if changed := {key: value for key, value in now.items() if value != before.get(key, type(value)())}:
                    self.channel.event(name, rows=changed)

    def phone_older(self, copy, game) -> bool:
        """Whether the PC's game was made again since this version, with something that changes it (android_build.beside)."""
        if not game.report:
            return False
        try:
            stat = Path(game.report).stat()
        except (OSError, ValueError):
            return False
        mark, kept = (copy.beside, game.report, stat.st_mtime_ns, stat.st_size), self.phone_judged.get(copy.key)
        if kept is None or kept[0] != mark:         # a report is read once
            kept = self.phone_judged[copy.key] = mark, copy.beside != android_build.beside(self.phone_report(game))
        return kept[1]

    def phone_games(self) -> dict:
        """{a game of the collection: its Android version here, `ready` or `older` than the PC's game, '' none}."""
        copies = {} if self.phone_copies is None else self.phone_copies.all()
        out = {}
        for game in self.compiled_inventory.snapshot():
            copy = copies.get(android_copies.key_of(game.system, game.identity))
            out[game.key] = '' if copy is None else 'older' if self.phone_older(copy, game) else 'ready'
        return out

    def phone_row(self, item) -> dict:
        """What a row of the queue says of its phone's version: `android`, asked for with it; `android_state` and `android_why`."""
        if not item.system or item.system not in android_build.MACHINES:
            return {}
        key = android_copies.key_of(item.system, item.sha256)
        with self.phone_state_lock:
            ask = self.phone_asks.get(key, {})
        state = ask['state'] if ask.get('state') in (*PENDING, 'failed') else 'ready' if self.phone_copies is not None and self.phone_copies.get(key) is not None else ''
        return {**({'android': True} if self.phone_wants(item) else {}), **({'android_state': state} if state else {}), **({'android_why': ask.get('why', '')} if state == 'failed' else {})}

    def phone_ask_set(self, key, title, system, state, **values):
        """One line of the card; `line`: the line of conversions it waits on."""
        with self.phone_state_lock:
            self.phone_asks[key] = {'line': self.phone_asks.get(key, {}).get('line'), **values, 'title': title, 'system': system, 'state': state}
        self.phone_changed()
        self.phone_work.poke()

    def phone_ask_end(self, key, *states) -> bool:
        """This line leaves (only in one of these states, when some are given)."""
        with self.phone_state_lock:
            ask = self.phone_asks.get(key)
            if ask is None or states and ask['state'] not in states:
                return False
            del self.phone_asks[key]
        self.phone_changed()
        self.phone_work.poke()
        return True

    # --- « Convert for Android »

    @background
    def op_phone_convert(self, keys):
        """Games of the collection: each is made on the line and kept here; one whose version is up to date is left alone."""
        games = self.chosen_games(keys)
        good = [game for game in games if android_build.supported(game) and not android_build.other_target(game) and Path(game.executable).is_file()]
        asked = self.phone_ask(good)
        return {'asked': asked, 'ready': len(good) - asked, 'skipped': len(games) - len(good)}

    def phone_ask(self, games) -> int:
        """Asked for on this computer; how many are to be made. What is to be made joins the line from a thread of its own: a line that ends holds nobody."""
        marks, entries = {}, []
        for game in games:
            key = android_copies.key_of(game.system, game.identity)
            with self.phone_state_lock:
                if self.phone_asks.get(key, {}).get('state') in PENDING:
                    continue
                self.phone_asks.pop(key, None)
            if self.phone_fresh(game, marks):
                continue
            self.phone_ask_set(key, game.title, game.system, 'waiting')
            entries.append((game.system, (('id', game.system, game.identity),), lambda key=key, game=game: self.phone_task(key, game)))
        self.phone_changed()

        def join():
            try:
                line = self.phone_line_add(entries)
            except Exception:                       # the converter closes
                for key in keys:
                    self.phone_ask_end(key, 'waiting')
                return
            with self.phone_state_lock:
                for key in keys:
                    if (ask := self.phone_asks.get(key)) is not None:
                        ask['line'] = line
            if self.line is not line:               # it was stopped and ended meanwhile
                self.phone_line_over(line)
        keys = [f'{system}:{identity[0][2]}' for system, identity, _ in entries]
        if entries:
            threading.Thread(target=join, daemon=True, name='retro-recomp-phone-line').start()
        return len(entries)

    def phone_fresh(self, game, marks=None) -> bool:
        """Whether the version kept here is the one this converter would make now."""
        copy = self.phone_copies.get(android_copies.key_of(game.system, game.identity))
        return copy is not None and copy.made == android_build.made(game.system, self.phone_report(game), marks)

    @staticmethod
    def phone_report(game) -> dict:
        from .compiled_games import read_json
        try:
            return read_json(game.report) if game.report else {}
        except (OSError, ValueError):
            return {}

    def phone_task(self, key, game):
        """One game asked for here, on the line."""
        with self.phone_state_lock:
            if self.phone_asks.get(key, {}).get('state') != 'waiting':
                return                              # its cross was touched
        self.phone_ask_set(key, game.title, game.system, 'making')
        progress = android_build.Progress()
        self.phone_made(key, game.title, game.system, lambda: self.phone_make_now(game, progress), progress)

    def phone_made(self, key, title, system, make, progress, beside=False):
        """What came of a game asked for here: kept and ready, or why not. Never raises: the PC's game it may have been made with is good."""
        from .core import StopRequested
        self.phone_work.making(key, title, system, progress, beside)
        try:
            make()
        except (phone_link.Stopped, StopRequested):
            self.phone_ask_end(key)
        except Exception as error:
            self.phone_ask_set(key, title, system, 'failed', why=log_text(str(error) or type(error).__name__, self.language))
            self.log_tr('phone_not_made', title=title, reason=log_text(english_of(error)))
            self.phone_failed(title, log_text(str(error) or type(error).__name__, self.language))
        else:
            self.phone_ask_end(key)
            self.log_tr('phone_ready', title=title)
        finally:
            self.phone_work.over(key)

    def phone_failed(self, title, why):
        """Said in the strip for a few seconds, whatever comes next."""
        self.channel.event('phone_failed', title=title, why=why)

    def op_phone_drop(self, key):
        """The cross of a line: a game that has not begun is not made, for its row of the queue neither; one that failed or arrived just leaves the card. One
        that is being made or sent stays: Stop is the line's, or the phone's."""
        key = str(key)
        if not self.phone_ask_end(key, 'failed', 'there') and self.phone_ask_end(key, 'waiting'):
            self.phone_work.dropped(key)
            for item in list(self.items.values()):
                if self.phone_wants(item) and android_copies.key_of(item.system, item.sha256) == key:
                    item.also_for, item.also_by_list = (), False
                    self.queue_changed()
        return self.op_phone()

    def phone_line_over(self, line):
        """A line ended: what was asked for the phone and waits on it will not be made (Stop)."""
        if self.phone_copies is None:
            return
        with self.phone_state_lock:
            left = [key for key, ask in self.phone_asks.items() if ask['state'] in PENDING and ask['line'] is line]
            for key in left:
                del self.phone_asks[key]
        if left:
            self.phone_changed()
            self.phone_work.poke()

    def op_phone_copies(self):
        """The Android versions kept here, by title; `alone`: its PC game is not in the collection any more; `older`: that game was made again since."""
        here = {}
        for game in self.compiled_inventory.snapshot():
            here.setdefault(android_copies.key_of(game.system, game.identity), game)
        rows = [{'key': copy.key, 'title': copy.title, 'system': copy.system, 'size': copy.size, 'alone': copy.key not in here, 'older': copy.key in here and self.phone_older(copy, here[copy.key])}
                for copy in sorted(self.phone_copies.all().values(), key=lambda copy: (copy.title.casefold(), copy.key))]
        return {'count': len(rows), 'size': sum(row['size'] for row in rows), 'alone': sum(row['alone'] for row in rows), 'copies': rows}

    @background
    def op_phone_copies_remove(self, keys=None, alone=False, copies=None):
        """They leave this computer (`copies`: by machine and dump; `keys`: games of the collection; `alone`: those without their PC game; none: all); the
        phones keep theirs."""
        chosen = None
        if copies is not None:
            chosen = {str(one) for one in copies}
        elif keys is not None:
            chosen = {android_copies.key_of(game.system, game.identity) for game in self.chosen_games(keys)}
        elif alone:
            chosen = set(self.phone_copies.all()) - {android_copies.key_of(game.system, game.identity) for game in self.compiled_inventory.snapshot()}
        freed = self.phone_copies.remove(chosen)
        self.phone_changed()
        return {'freed': freed, **self.op_phone()}

    # --- « PC and Android »: the queue's rows, and a game converted again

    @staticmethod
    def phone_wants(item) -> bool:
        """This row makes both games: its own menu asked for it (kept with the row), or the list « For » did."""
        return 'android' in item.also_for or item.also_by_list

    def phone_can(self, item) -> bool:
        return not item.error and item.system in android_build.MACHINES and self.phone_available()

    def op_row_android(self, keys, on=True):
        """« Convert for Android » in a row's own menu: kept with the row, whatever the list « For » says later; a machine that is not on Android keeps none."""
        for key in keys:
            item = self.items.get(key)
            if item is not None:
                item.also_for = ('android',) if on and self.phone_can(item) else ()
        self.queue_changed()
        self.phone_changed()
        return {}

    def phone_list_marks(self, keys, on):
        """What the list « For » says for these rows; one that is being converted now goes on as it began."""
        for key in keys:
            item = self.items.get(key)
            if item is None or key in self.running:
                continue
            item.also_by_list = bool(on) and self.phone_can(item)
            if not self.phone_wants(item):
                self.phone_row_left(android_copies.key_of(item.system, item.sha256))
        self.phone_changed()

    def phone_row_left(self, game):
        """A row's line leaves the card when it has not begun; one that Compiled Games or a phone asked for stays."""
        with self.phone_state_lock:
            ask = self.phone_asks.get(game)
            if ask is not None and ask['state'] == 'waiting' and ask.get('row'):
                del self.phone_asks[game]

    def phone_list_chosen(self, on):
        """The list « For » changed. « PC »: no row that has not begun makes both any more, but those marked by their own menu. « PC + Android »: the rows a
        line holds and has not begun make both too, as their signs say."""
        if not on:
            self.phone_list_marks(list(self.items), False)
            return
        from .ui_bridge_games import LINE_LOCK
        with LINE_LOCK:
            if (line := self.line) is None:
                return
            keys = [self.active[index] for index in sorted(line.pending_rows()) if index < len(self.active) and self.active[index] not in self.running]
            self.phone_list_marks(keys, True)
            self.phone_rows_joined(self.phone_rows_asked(keys), line)

    def phone_rows_asked(self, keys) -> dict:
        """The rows about to join the line that make both games: {row: its game}, each now waiting on the card."""
        asked = {}
        for key in keys:
            item = self.items.get(key)
            if item is None or not self.phone_wants(item):
                continue
            game = android_copies.key_of(item.system, item.sha256)
            with self.phone_state_lock:
                if self.phone_asks.get(game, {}).get('state') in PENDING:
                    continue
            self.phone_ask_set(game, item.title, item.system, 'waiting', line=None, row=True)
            asked[key] = game
        return asked

    def phone_rows_joined(self, asked, line):
        """What the line did with them: the rows it holds and has not finished wait on it. One that it refused, or had finished already (« Convert
        all » during a run), waits for nothing; one that has finished loses the list's mark too, since nothing more is made for it."""
        held = set() if line is None else {self.active[index] for index in line.pending_rows() if index < len(self.active)}
        with self.phone_state_lock:
            for game in asked.values():
                if (ask := self.phone_asks.get(game)) is not None and ask['line'] is None:
                    ask['line'] = line
        for key, game in asked.items():
            if key not in held:
                self.phone_row_left(game)
        for key in set() if line is None else set(self.active) - held:
            if (item := self.items.get(key)) is not None:
                item.also_by_list = False
        self.phone_changed()
        if line is None:                            # no line took them
            return
        if self.line is not line:
            self.phone_line_over(line)

    def android_also(self, item):
        """Before a conversion: its Android version is built from the same project when the row asks for it, or when there is one here already, which
        would otherwise fall behind its PC game."""
        item.also_build = None
        if self.phone_copies is None or item.error or item.system not in android_build.MACHINES or not self.phone_available():
            return
        key = android_copies.key_of(item.system, item.sha256)
        if self.phone_wants(item) or self.phone_copies.get(key) is not None:
            item.also_build = lambda report, path: self.android_beside(item, key, report, path)

    def android_beside(self, item, key, report, path):
        """The PC's game is published: nothing here may spoil its conversion."""
        if not self.phone_wants(item) and self.phone_copies.get(key) is None:
            return                                  # its cross was touched, or « For: PC » chosen, since the line took it
        progress = android_build.Progress()
        progress.building()

        def make():
            from .compiled_games import game_from_report
            from .special_controls import is_gun_game
            game = game_from_report(path, Path(report['published_directory']), source=str(item.path))
            self.phone_kit()
            made = android_build.make_beside(game, report, item.title, gun=is_gun_game(report), language=self.language, emit=self.log, compiled=progress.compiled)
            self.phone_copies.put(made.folder)
        self.phone_ask_set(key, item.title, item.system, 'making', line=self.line, beside=True)
        self.phone_made(key, item.title, item.system, make, progress, beside=True)

    def android_after(self, item, result):
        """A row of the queue ended. « PC and Android » without its Android version: the PC's game was up to date, or the choice came while it was
        converted. It is made alone then, from a thread of its own: the line's lock is held here."""
        wanted, item.also_by_list = self.phone_wants(item), False          # the list decides again at the next conversion
        if self.phone_copies is None or not wanted:
            return
        key = android_copies.key_of(item.system, item.sha256)
        if result.get('status') not in ('success', 'current', 'existing') or self.cancel.is_set():      # after a Stop nothing is begun again
            self.phone_ask_end(key, *PENDING)
            return
        with self.phone_state_lock:
            if self.phone_asks.get(key, {}).get('state') == 'failed':
                return

        def ask():
            from .compiled_games import game_from_report
            try:
                if result.get('report'):
                    game = game_from_report(Path(result['report']), Path(result['executable']).parent, source=str(item.path))
                else:                               # left as it was: « overwrite » is off
                    game = next((game for game in self.compiled_inventory.snapshot() if (game.system, game.identity) == (item.system, item.sha256)), None)
                self.phone_ask_end(key, 'waiting')
                if game is not None and not self.phone_fresh(game):
                    self.phone_ask([game])
            except (OSError, ValueError, KeyError, TypeError):
                self.phone_ask_end(key, *PENDING)
        threading.Thread(target=ask, daemon=True, name='retro-recomp-phone-row').start()

    # --- the phones

    @background
    def op_phone_pair(self, code, address=''):
        """The number the phone shows: six digits, then the end of its address. They are said to that address only, for they open the phone to
        whoever has them. {'paired': its name} or {'said': what to say} (`error` is the bridge's own word, for a call that failed);
        `phone_not_found` and `phone_several` ask for the whole address."""
        address, digits = str(address).strip(), ''.join(c for c in str(code) if c.isdigit())
        if len(digits) != 9:
            return {'said': 'phone_wrong_number'}
        found = [phone_link.Phone('', '', '', address)] if address else phone_link.search(seconds=1.5)
        found = [one for one in found if one.address.rpartition('.')[2] == str(int(digits[6:]))]
        if address and not found:
            return {'said': 'phone_wrong_number'}
        if len(found) != 1:
            return {'said': 'phone_several' if found else 'phone_not_found'}
        if (old := self.phone_behind(found[0].version)):
            return {'said': old}
        try:
            paired = phone_link.Link(found[0]).pair(digits[:6])
        except phone_link.Refused:
            return {'said': 'phone_wrong_number'}
        except phone_link.Lost:
            return {'said': 'phone_not_found'}
        if (old := self.phone_behind(paired.version)):           # found by its address: only now it says its version
            return {'said': old}
        with self.phone_lock:
            phone_link.keep(paired)
        if (served := self.phone_served.get(paired.id)) is not None:
            served.set()                            # it goes on under the word just given
        self.log_tr('phone_paired', name=paired.name)
        self.phone_turn(True)                       # who types the number wants its games
        return {'paired': paired.name}

    def op_phone_forget(self, phone):
        with self.phone_lock:
            phone_link.forget(str(phone))
        served = self.phone_served.get(str(phone))
        if served is not None:
            served.set()                            # what is being sent to it ends too
        self.phone_changed()
        return self.op_phone()

    @staticmethod
    def phone_behind(version: int) -> str:
        """Which side is behind, when the app and this converter do not speak the same way."""
        return '' if version == phone_link.VERSION else 'phone_app_old' if version < phone_link.VERSION else 'phone_pc_old'

    # --- the app itself, for the player to put on the phone (android_app.py)

    def op_phone_app(self):
        """Whether the app can be had here, whether its file is already there, where it is or will be, and its size."""
        if not android_app.available():
            return {'available': False, 'here': False, 'file': '', 'bytes': 0}
        return {'available': True, 'here': android_app.here(), 'file': str(android_app.place()), 'bytes': android_app.wanted()[0]}

    @background
    def op_phone_app_get(self, number):
        """The app's file in the data folder: {'file'}, {'cancelled'} once stopped, or {'said': what to say}, its reason in the log. `number` grows
        with each request; the event `phone_app` tells how far that one is."""
        every, closing = Throttle(0.2), getattr(self, 'phone_stop', None)

        def told(done, total):
            if every.due(final=done >= total):
                self.channel.event('phone_app', number=number, done=done, total=total)
        try:
            with self.phone_app_lock:
                return {'file': str(android_app.get(told, lambda: self.phone_app_stopped >= number or closing is not None and closing.is_set()))}
        except InterruptedError:
            return {'cancelled': True}
        except Exception as error:
            self.log(f'Android app: {str(error) or type(error).__name__}')
            return {'said': 'setup_phone_failed'}

    def op_phone_app_stop(self, number):
        self.phone_app_stopped = max(self.phone_app_stopped, number)
        return {}

    # --- the thread

    def phone_watch(self):
        """Started once a phone is known and the switch is on: otherwise no question on the network."""
        with self.phone_lock:
            if self.phone_thread is None and not self.phone_stop.is_set() and self.phone_serving() and self.phone_available() and phone_link.known():
                self.phone_thread = threading.Thread(target=self.phone_wait, daemon=True, name='retro-recomp-phone')
                self.phone_thread.start()

    def phone_wait(self):
        from .game_logs import swallowed
        told = ''
        try:
            while not self.phone_stop.wait(EVERY):
                try:
                    known = {one.id: one for one in phone_link.known()}
                    if not known or not self.phone_serving():
                        return
                    for phone in phone_link.search(known.values()):
                        if not phone.token or phone.id in self.phone_served or self.phone_stop.is_set():
                            continue                    # an unknown phone, or one that only says it is a known one
                        if self.phone_told_older(phone):
                            continue
                        with self.phone_lock:
                            if not self.phone_serving() or not any((one.id, one.token) == (phone.id, phone.token) for one in phone_link.known()):
                                continue                # forgotten here since, or the switch was turned off
                            if known[phone.id] != phone or next(iter(known)) != phone.id:
                                phone_link.keep(phone)          # its new address, and the last one used first
                            self.phone_served[phone.id] = threading.Event()
                        threading.Thread(target=self.phone_serve, args=(phone,), daemon=True, name='retro-recomp-phone-games').start()
                except Exception as error:          # a network or a file that is busy for a moment: the next time will do
                    if str(error) != told:
                        told = str(error)
                        swallowed('the phone', error)
        except Exception as error:                  # never the window's trouble
            swallowed('the phone', error)
        finally:
            with self.phone_lock:
                self.phone_thread = None
            self.phone_watch()                      # the switch was turned on again while this one ended

    def phone_told_older(self, phone) -> bool:
        """An app this converter cannot speak with, or the reverse: said once, and nothing is asked of it."""
        old = self.phone_behind(phone.version)
        self.phone_say_older(old, phone)
        return bool(old)

    def phone_say_older(self, old, phone):
        if old != self.phone_notice:
            self.phone_notice = old
            if old:
                self.log_tr(old, name=phone.name)
            self.phone_changed()

    def phone_serve(self, phone):
        """The phone's page is open: one visit, to its end."""
        try:
            self.phone_visit(phone, self.phone_served[phone.id])
        except Exception as error:                  # never the window's trouble
            from .game_logs import swallowed
            swallowed('the phone', error)
        finally:
            self.phone_served.pop(phone.id, None)
            with self.phone_state_lock:             # what arrived, or was on its way, when the phone went
                for key in [key for key, ask in self.phone_asks.items() if ask['state'] in ('making', 'sending', 'there') and ask.get('phone') == phone.id]:
                    del self.phone_asks[key]
            self.phone_changed()
            self.phone_work.left(phone.id)

    def phone_visit(self, phone, stop):
        games, offered, looked, copies = {}, [], [], self.phone_copies
        self.phone_halted = False                   # a Stop of another day says nothing of these games

        def rows():
            if not looked or time.monotonic() - looked[0] > LOOK_EVERY:         # every file is asked whether it is there, and its report read: not each time a version is ready here
                looked[:] = [time.monotonic()]
                games.clear()
                for game in sorted(self.compiled_inventory.snapshot(), key=lambda game: str(game.executable)):
                    if Path(game.executable).is_file() and not android_build.other_target(game):
                        games.setdefault(android_copies.key_of(game.system, game.identity), game)
                offered[:] = phone_link.offered(games.values(), self.phone_report)
            return copies.rows(offered)

        def copy(row):
            return self.phone_reading(row['key'])

        def told(state, row=None, **values):
            key = row and row['key']

            def show(state, **more):
                with self.phone_state_lock:         # asked for here too, and still to be made: that line stays
                    if state != 'making' and (ask := self.phone_asks.get(key)) is not None and ask['state'] in PENDING:
                        return
                self.phone_ask_set(key, row['title'], row['system'], state, phone=phone.id, **more)
            if state == 'sending':
                show('sending', share=values['done'] / max(1, values['size']))
                self.phone_work.sending(phone.id, row, values['done'], values['size'])
            elif state == 'asked':
                self.phone_work.asks(phone.id, values['rows'])
            elif state == 'making':
                show('making')
            elif state == 'received':
                show('there')
                self.phone_work.left(phone.id, key)
                self.log_tr('phone_received', title=row['title'], name=phone.name)
            elif state == 'failed':
                show('failed', why=values.get('why', ''))
                self.phone_work.left(phone.id, key)
                if not values.get('stopped'):
                    self.phone_failed(row['title'], values.get('why', ''))
                self.log_tr('phone_failed', title=row['title'], reason=values.get('why', ''))
            elif state == 'connected':
                self.phone_changed()
                self.log_tr('phone_connected', name=phone.name)
                if isinstance(values.get('contract'), int) and values['contract'] < values.get('asked', android_build.CONTRACT):
                    self.phone_say_older('phone_app_old', phone)            # it lists the games it can start; the others need a newer app

        def make(row):
            try:
                self.phone_make(games[row['key']])
            finally:
                self.phone_work.over(row['key'])
                self.phone_ask_end(row['key'], 'making')
        try:
            phone_link.Transfer(phone_link.Link(phone), rows, copy, make, told, stop, progress=lambda: self.phone_progress.told(), version=lambda: copies.version,
                                theme=lambda: self.phone_theme).run()
        except phone_link.Refused:                  # the app was installed again, or its data erased: the number is asked again
            with self.phone_lock:
                if not any((one.id, one.token) == (phone.id, phone.token) for one in phone_link.known()):
                    return                          # paired again meanwhile: this word is an old one
                phone_link.forget(phone.id)
            self.log_tr('phone_forgotten', name=phone.name)

    @contextlib.contextmanager
    def phone_reading(self, key):
        with self.phone_copies.reading(key) as copy:
            yield copy and copy.folder

    # --- the making

    def phone_kit(self):
        if not android_kit.installed():
            self.log_tr('phone_kit')
            self.phone_work.fetching(0, android_kit.BYTES)
            try:
                android_kit.install(lambda name, done, total: self.phone_work.fetching(done, total or android_kit.BYTES))
            finally:
                self.phone_work.fetching(None)

    def phone_make(self, game):
        """The version of one game a phone's player ticked, made on the line; what stopped it is raised."""
        progress = self.phone_progress = android_build.Progress()

        def work():
            if not self.phone_fresh(game):
                self.phone_work.making(android_copies.key_of(game.system, game.identity), game.title, game.system, progress)
                self.phone_make_now(game, progress)
        self.phone_on_the_line(game, work)

    def phone_make_now(self, game, progress):
        """Its conversion made once more, for the phone alone, in the thread of the line it was given: the result is kept here."""
        import tempfile
        from . import recovered, rom_from_export
        from .rom_sources import RomSources
        from .ui_bridge import conversion_preferences
        preferences = {**conversion_preferences(self.saved), 'language': self.language}
        gun = game.key in self.compiled_inventory.gun_games([game])

        def say(text):
            progress.line(log_text(text, 'en'))     # the log is English in every language
            self.log(text)
        self.phone_kit()
        pairs = RomSources().resolve([game], preferences, known=self.compiled_inventory.snapshot(), cancel=self.cancel)
        if not pairs:
            raise phone_link.Stopped(self.tr('phone_stopped'))
        source = pairs[0][1]
        with tempfile.TemporaryDirectory(prefix='rr-rom-', ignore_cleanup_errors=True) as folder:
            try:
                if source is None:                  # its dump is not in the player's folders: the PC's game gives it back
                    try:
                        source = rom_from_export.write(game, folder)
                    except rom_from_export.CannotGiveBack as why:
                        raise android_build.NotForPhone(self.tr(why.key, title=game.title, **why.values)) from None
                if source is None:
                    raise android_build.NotForPhone(self.tr('phone_no_original'))
                self.phone_copies.put(android_build.make(game, source, preferences, gun=gun, emit=say, building=progress.building, compiled=progress.compiled).folder)
            finally:
                recovered.forget(folder)

    def phone_line_add(self, entries):
        """These tasks (live_queue.LiveLine.add_tasks) on the line that runs, or on a new one; that line. Waits for one that ends, or for folders being
        removed; Lost when the converter closes."""
        from . import core_budget
        from .ui_bridge import conversion_preferences
        from .ui_bridge_games import LINE_LOCK
        while True:
            with LINE_LOCK:
                if getattr(self, 'closing', False) or self.phone_stop.is_set():
                    raise phone_link.Lost('the converter closes')
                line = self.line
                if line is None and not self.cleaning:
                    preferences = conversion_preferences(self.saved)
                    line = self.open_line(core_budget.resolve_conversions(preferences.get('jobs', 0)), preferences.get('console_jobs') or {})
                    try:
                        line.add_tasks(entries)
                        self.start_line(line)
                    except BaseException:
                        self.close_line()
                        raise
                    break
                if line is not None and self.joinable() and line.add_tasks(entries):
                    break
            self.phone_stop.wait(1)                  # a line that ends, or folders being removed: the next one takes it
        self.counts()
        return line

    def phone_on_the_line(self, game, work):
        """One game made while its phone waits: what `work` gives, or what stopped it."""
        from .core import StopRequested
        done, out = threading.Event(), {}
        if self.phone_halted:
            self.phone_halted = False
            raise phone_link.Stopped(self.tr('phone_stopped'))

        def task():
            try:
                out['value'] = work()
            except BaseException as error:
                out['error'] = error
            finally:
                done.set()
        line = self.phone_line_add([(game.system, (('id', game.system, game.identity),), task)])
        stopped = False
        while not done.wait(0.5):
            stopped = stopped or self.line is line and self.cancel.is_set()
            if self.line is not line and not done.wait(1):
                raise phone_link.Stopped(self.tr('phone_stopped'))
        if 'error' in out:
            raise phone_link.Stopped(self.tr('phone_stopped')) if stopped or isinstance(out['error'], StopRequested) else out['error']
        self.phone_halted = stopped                 # « finish the running games »: this one goes to the phone, no other is begun
        return out['value']
