"""« My phone » and « Convert for Android » for the window (phone_link.py has the transfer, android_build.py the making, android_copies.py the versions
that stay here): the number typed once, the games asked for here or ticked on the phone, and one state the window draws, told by the event `phone`.
While a phone is known, a quiet question every few seconds asks whether the app is on its screen; nothing leaves before it is. A game is made on the
window's own line of conversions, so that Pause, Stop and the sharing of the computer hold for it as for any other."""
from __future__ import annotations

import contextlib
import threading
import time
from pathlib import Path

from . import android_build, android_copies, android_kit, phone_link
from .i18n import log_text
from .ui_bridge_bundles import background

EVERY = 3.0
TELL_EVERY = 0.25
LOOK_EVERY = 30.0
PENDING = ('waiting', 'making')
COUNTED = (*PENDING, 'ready', 'sending', 'no_room', 'app_old')


class Visit:
    """A phone whose app is open: what ends its transfer, and the games the player took off the card meanwhile."""

    def __init__(self):
        self.stop, self.transfer, self.dropped = threading.Event(), None, set()


class PhoneServices:
    """Mixin of ui_bridge.Bridge: op_phone*, op_row_android, the hooks of a conversion that makes both games, and the thread that waits for the phones."""

    phone_thread = None
    phone_halted = False                            # Stop was chosen while a phone's game was made: the ones after it are not
    phone_served: dict = {}                         # {phone: Visit}, each with a thread of its own
    phone_copies = None                             # android_copies.Copies, from phone_setup on
    phone_progress = android_build.Progress()       # of the game that is made for a phone's tick now
    phone_notice = ''                               # which side is to be updated: phone_app_old, phone_pc_old
    phone_timer = None

    def phone_setup(self):
        self.phone_stop = threading.Event()
        self.phone_lock = threading.Lock()
        self.phone_state_lock = threading.RLock()   # phone_asks, phone_held and the timer; nothing else is taken under it
        self.phone_served, self.phone_asks, self.phone_held = {}, {}, {}
        self.phone_copies = android_copies.Copies()
        if self.phone_available():
            android_build.clean()                   # before any line opens
        self.phone_watch()

    def phone_close(self):
        stop = getattr(self, 'phone_stop', None)
        if stop is not None:
            stop.set()
            for one in list(self.phone_served.values()):
                one.stop.set()

    @staticmethod
    def phone_available() -> bool:
        """This converter can make a phone's game: its kit is here, or can be fetched."""
        return android_kit.available()

    # --- what the window draws

    def op_phone(self):
        return {'available': self.phone_available(), **self.phone_state()}

    def phone_state(self) -> dict:
        """The whole of it: the phones, the last one used first; the games asked for here that are not on that one yet, those that arrived since, and
        how many wait."""
        known = phone_link.known()
        if self.phone_copies is None:
            return {'known': [{'id': one.id, 'name': one.name, 'connected': False} for one in known], 'waiting': 0, 'notice': '', 'games': []}
        with self.phone_state_lock:
            asks = {key: dict(ask) for key, ask in self.phone_asks.items()}
            held = dict(self.phone_held.get(known[0].id, {})) if known else {}
        rows = [{'key': key, 'title': ask['title'], 'system': ask['system'], 'state': ask['state'], 'share': round(ask.get('share', 0), 3), 'why': ask.get('why', '')} for key, ask in asks.items()]
        rows += [{'key': copy.key, 'title': copy.title, 'system': copy.system, 'state': held.get(copy.key, 'ready'), 'share': 0, 'why': ''}
                 for copy in self.phone_copies.goes(known[0].id if known else '') if copy.key not in asks]
        return {'known': [{'id': one.id, 'name': one.name, 'connected': one.id in self.phone_served} for one in known],
                'waiting': sum(row['state'] in COUNTED for row in rows), 'notice': self.phone_notice, 'games': rows}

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

    def phone_ask_set(self, key, title, system, state, **values):
        """One line of the card; `line`: the line of conversions it waits on."""
        with self.phone_state_lock:
            self.phone_asks[key] = {'line': self.phone_asks.get(key, {}).get('line'), **values, 'title': title, 'system': system, 'state': state}
        self.phone_changed()

    def phone_ask_end(self, key, *states) -> bool:
        """This line leaves (only in one of these states, when some are given)."""
        with self.phone_state_lock:
            ask = self.phone_asks.get(key)
            if ask is None or states and ask['state'] not in states:
                return False
            del self.phone_asks[key]
        self.phone_changed()
        return True

    # --- « Convert for Android »

    @background
    def op_phone_convert(self, keys):
        """Games of the collection: each is made on the line and kept, then goes to the phone; one whose version here is up to date only goes."""
        games = self.chosen_games(keys)
        good = [game for game in games if android_build.supported(game) and not android_build.other_target(game) and Path(game.executable).is_file()]
        self.phone_ask(good)
        return {'asked': len(good), 'skipped': len(games) - len(good)}

    def phone_ask(self, games):
        """Asked for on this computer. What is to be made joins the line from a thread of its own: a line that ends holds nobody."""
        marks, entries = {}, []
        for game in games:
            key = android_copies.key_of(game.system, game.identity)
            with self.phone_state_lock:
                if self.phone_asks.get(key, {}).get('state') in PENDING:
                    continue
                self.phone_asks.pop(key, None)
            for visit in list(self.phone_served.values()):
                visit.dropped.discard(key)
                if visit.transfer is not None:
                    visit.transfer.refused.discard(key)
            self.phone_copies.ask(key)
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
        self.phone_made(key, game.title, game.system, lambda: self.phone_make_now(game, android_build.Progress()))

    def phone_made(self, key, title, system, make):
        """What came of a game asked for here: kept and ready, or why not. Never raises: the PC's game it may have been made with is good."""
        from .core import StopRequested
        try:
            make()
        except (phone_link.Stopped, StopRequested):
            self.phone_ask_end(key)
        except Exception as error:
            why = str(error) or type(error).__name__
            self.phone_ask_set(key, title, system, 'failed', why=why)
            self.log_tr('phone_not_made', title=title, reason=why)
        else:
            self.phone_ask_end(key)
            self.log_tr('phone_ready', title=title)

    def op_phone_drop(self, key):
        """The cross of a line: not made if it has not begun, and it goes to no phone by itself any more. A finished version stays here."""
        key = str(key)
        for visit in list(self.phone_served.values()):
            visit.dropped.add(key)
        self.phone_copies.drop(key)
        for item in list(self.items.values()):
            if item.also_for and android_copies.key_of(item.system, item.sha256) == key:
                item.also_for = ()
                self.queue_changed()
        self.phone_ask_end(key)
        self.phone_changed()
        return self.phone_state()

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

    def op_phone_copies(self):
        """The Android versions kept here; `alone`: those whose PC game is not in the collection any more."""
        copies = self.phone_copies.all()
        here = {android_copies.key_of(game.system, game.identity) for game in self.compiled_inventory.snapshot()}
        return {'count': len(copies), 'size': sum(copy.size for copy in copies.values()), 'alone': sum(key not in here for key in copies)}

    @background
    def op_phone_copies_remove(self, keys=None, alone=False):
        """They leave this computer (`keys`: games of the collection; none: all, or those without their PC game); the phones keep theirs."""
        chosen = None
        if keys is not None:
            chosen = {android_copies.key_of(game.system, game.identity) for game in self.chosen_games(keys)}
        elif alone:
            chosen = set(self.phone_copies.all()) - {android_copies.key_of(game.system, game.identity) for game in self.compiled_inventory.snapshot()}
        freed = self.phone_copies.remove(chosen)
        self.phone_changed()
        return {'freed': freed, **self.op_phone_copies()}

    # --- « PC and Android »: the queue's rows, and a game converted again

    def op_row_android(self, keys, on=True):
        """The choice kept with these rows of the queue; a machine that is not on Android keeps none."""
        for key in keys:
            item = self.items.get(key)
            if item is not None:
                item.also_for = ('android',) if on and not item.error and item.system in android_build.MACHINES and self.phone_available() else ()
        self.queue_changed()
        return {}

    def phone_rows_asked(self, keys) -> list[str]:
        """« Convert for Android » on rows of the queue, before they join the line."""
        asked = []
        for key in keys:
            item = self.items.get(key)
            if item is None or 'android' not in item.also_for:
                continue
            game = android_copies.key_of(item.system, item.sha256)
            self.phone_copies.ask(game)
            with self.phone_state_lock:
                if self.phone_asks.get(game, {}).get('state') in PENDING:
                    continue
            self.phone_ask_set(game, item.title, item.system, 'waiting')
            asked.append(game)
        return asked

    def phone_rows_joined(self, asked, line):
        with self.phone_state_lock:
            for key in asked:
                if (ask := self.phone_asks.get(key)) is not None and ask['line'] is None:
                    ask['line'] = line
        if line is None:                            # no line took them
            for key in asked:
                self.phone_ask_end(key, *PENDING)
        elif self.line is not line:
            self.phone_line_over(line)

    def android_also(self, item):
        """Before a conversion: its Android version is built from the same project when the row asks for it, or when there is one here already, which
        would otherwise fall behind its PC game."""
        item.also_build = None
        if self.phone_copies is None or item.error or item.system not in android_build.MACHINES or not self.phone_available():
            return
        key = android_copies.key_of(item.system, item.sha256)
        if 'android' in item.also_for or self.phone_copies.get(key) is not None:
            item.also_build = lambda report, path: self.android_beside(item, key, report, path)

    def android_beside(self, item, key, report, path):
        """The PC's game is published: nothing here may spoil its conversion."""
        def make():
            from .compiled_games import game_from_report
            from .special_controls import is_gun_game
            game = game_from_report(path, Path(report['published_directory']), source=str(item.path))
            self.phone_kit()
            made = android_build.make_beside(game, report, item.title, gun=is_gun_game(report), language=self.language, emit=self.log)
            if 'android' in item.also_for:
                self.phone_copies.ask(key)
            self.phone_copies.put(made.folder)
        self.phone_ask_set(key, item.title, item.system, 'making', line=self.line)
        self.phone_made(key, item.title, item.system, make)

    def android_after(self, item, result):
        """A row of the queue ended. « PC and Android » without its Android version: the PC's game was up to date, or the choice came while it was
        converted. It is made alone then, from a thread of its own: the line's lock is held here."""
        if self.phone_copies is None or 'android' not in item.also_for:
            return
        key = android_copies.key_of(item.system, item.sha256)
        if result.get('status') not in ('success', 'current', 'existing') or not result.get('report'):
            self.phone_ask_end(key, *PENDING)
            return
        with self.phone_state_lock:
            if self.phone_asks.get(key, {}).get('state') == 'failed':
                return

        def ask():
            from .compiled_games import game_from_report
            try:
                game = game_from_report(Path(result['report']), Path(result['executable']).parent, source=str(item.path))
                self.phone_ask_end(key, 'waiting')
                if not self.phone_fresh(game):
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
        if (old := self.phone_older(found[0].version)):
            return {'said': old}
        try:
            paired = phone_link.Link(found[0]).pair(digits[:6])
        except phone_link.Refused:
            return {'said': 'phone_wrong_number'}
        except phone_link.Lost:
            return {'said': 'phone_not_found'}
        if (old := self.phone_older(paired.version)):           # found by its address: only now it says its version
            return {'said': old}
        with self.phone_lock:
            phone_link.keep(paired)
        if (served := self.phone_served.get(paired.id)) is not None:
            served.stop.set()                       # it goes on under the word just given
        self.phone_changed()
        self.log_tr('phone_paired', name=paired.name)
        self.phone_watch()
        return {'paired': paired.name}

    def op_phone_forget(self, id):
        with self.phone_lock:
            phone_link.forget(str(id))
        served = self.phone_served.get(str(id))
        if served is not None:
            served.stop.set()                       # what is being sent to it ends too
        if self.phone_copies is not None:
            self.phone_copies.forget(str(id))
            self.phone_changed()
        return self.op_phone()

    @staticmethod
    def phone_older(version: int) -> str:
        """Which side is behind, when the app and this converter do not speak the same way."""
        return '' if version == phone_link.VERSION else 'phone_app_old' if version < phone_link.VERSION else 'phone_pc_old'

    # --- the thread

    def phone_watch(self):
        """Started once a phone is known: no phone, no question on the network."""
        with self.phone_lock:
            if self.phone_thread is None and not self.phone_stop.is_set() and android_kit.available() and phone_link.known():
                self.phone_thread = threading.Thread(target=self.phone_wait, daemon=True, name='retro-recomp-phone')
                self.phone_thread.start()

    def phone_wait(self):
        from .game_logs import swallowed
        told = ''
        try:
            while not self.phone_stop.wait(EVERY):
                try:
                    known = {one.id: one for one in phone_link.known()}
                    if not known:
                        return
                    for phone in phone_link.search(known.values()):
                        if not phone.token or phone.id in self.phone_served or self.phone_stop.is_set():
                            continue                    # an unknown phone, or one that only says it is a known one
                        if self.phone_told_older(phone):
                            continue
                        with self.phone_lock:
                            if not any((one.id, one.token) == (phone.id, phone.token) for one in phone_link.known()):
                                continue                # forgotten here since
                            if known[phone.id] != phone or next(iter(known)) != phone.id:
                                phone_link.keep(phone)          # its new address, and the last one used first
                            self.phone_served[phone.id] = Visit()
                        threading.Thread(target=self.phone_serve, args=(phone,), daemon=True, name='retro-recomp-phone-games').start()
                except Exception as error:          # a network or a file that is busy for a moment: the next time will do
                    if str(error) != told:
                        told = str(error)
                        swallowed('the phone', error)
        except Exception as error:                  # never the window's trouble
            swallowed('the phone', error)
        finally:
            self.phone_thread = None

    def phone_told_older(self, phone) -> bool:
        """An app this converter cannot speak with, or the reverse: said once, and nothing is asked of it."""
        old = self.phone_older(phone.version)
        if old != self.phone_notice:
            self.phone_notice = old
            if old:
                self.log_tr(old, name=phone.name)
            self.phone_changed()
        return bool(old)

    def phone_serve(self, phone):
        """The app is on the phone's screen: one visit, to its end."""
        try:
            self.phone_visit(phone, self.phone_served[phone.id])
        except Exception as error:                  # never the window's trouble
            from .game_logs import swallowed
            swallowed('the phone', error)
        finally:
            self.phone_served.pop(phone.id, None)
            with self.phone_state_lock:             # what was on its way waits again
                for key in [key for key, ask in self.phone_asks.items() if ask['state'] == 'sending' and ask.get('phone') == phone.id]:
                    del self.phone_asks[key]
            self.phone_changed()
            self.channel.event('transfer', kind='phone', name='', done=0, total=0, on=False)         # a transfer cut in the middle leaves no bar

    def phone_visit(self, phone, visit):
        games, looked, copies = {}, [], self.phone_copies
        self.phone_halted = False                   # a Stop of another day says nothing of these games

        def rows(have, refused):
            if not isinstance(have.get('games'), list) or type(have.get('room')) is not int or type(have.get('contract')) is not int:
                raise phone_link.Lost('it did not say what it holds')
            copies.heard(phone.id, have)
            if not looked or time.monotonic() - looked[0] > LOOK_EVERY:         # every file is asked whether it is there: not at each game that arrives
                looked[:] = [time.monotonic()]
                games.clear()
                for game in sorted(self.compiled_inventory.snapshot(), key=lambda game: str(game.executable)):
                    if Path(game.executable).is_file() and not android_build.other_target(game):
                        games.setdefault(android_copies.key_of(game.system, game.identity), game)
            judged = copies.on(phone.id).keys() - copies.all().keys()
            found, held = copies.rows(phone.id, phone_link.offered(games.values(), self.phone_report, judged), have['room'], have['contract'], refused)
            with self.phone_state_lock:
                self.phone_held[phone.id] = held
            self.phone_changed()
            return found

        def copy(row):
            return self.phone_reading(row['key'])

        def told(state, row=None, **values):
            key = row and row['key']
            if state == 'sending':
                if key in visit.dropped:
                    raise phone_link.Unwanted(row['file'])
                self.phone_ask_set(key, row['title'], row['system'], 'sending', share=values['done'] / max(1, values['size']), phone=phone.id)
                self.channel.event('transfer', kind='phone', name=row['title'], done=values['done'], total=values['size'], on=values['done'] < values['size'])
            elif state == 'making':
                self.phone_ask_set(key, row['title'], row['system'], 'making')
            elif state == 'received':
                copies.received(phone.id, copies.get(key), row['console'], row['file'])
                self.phone_ask_set(key, row['title'], row['system'], 'there')
                self.log_tr('phone_received', title=row['title'], name=phone.name)
            elif state == 'failed':
                self.phone_ask_set(key, row['title'], row['system'], 'failed', why=values.get('why', ''))
                self.channel.event('transfer', kind='phone', name=row['title'], done=0, total=0, on=False)
                self.log_tr('phone_failed', title=row['title'], reason=values.get('why', ''))
            elif state == 'connected':
                with self.phone_state_lock:         # what arrived the last time was seen
                    for old in [old for old, ask in self.phone_asks.items() if ask['state'] == 'there']:
                        del self.phone_asks[old]
                self.phone_changed()
                self.log_tr('phone_connected', name=phone.name)

        def make(row):
            try:
                self.phone_make(games[row['key']])
            finally:
                self.phone_ask_end(row['key'], 'making')
        visit.transfer = phone_link.Transfer(phone_link.Link(phone), rows, copy, make, told, visit.stop, progress=lambda: self.phone_progress.told(), version=lambda: copies.version)
        try:
            visit.transfer.run()
        except phone_link.Refused:                  # the app was installed again, or its data erased: the number is asked again
            with self.phone_lock:
                if not any((one.id, one.token) == (phone.id, phone.token) for one in phone_link.known()):
                    return                          # paired again meanwhile: this word is an old one
                phone_link.forget(phone.id)
            copies.forget(phone.id)
            self.log_tr('phone_forgotten', name=phone.name)

    @contextlib.contextmanager
    def phone_reading(self, key):
        with self.phone_copies.reading(key) as copy:
            yield copy and copy.folder

    # --- the making

    def phone_kit(self):
        if not android_kit.installed():
            self.log_tr('phone_kit')
            from .transfers import transfer
            with transfer('file', android_kit.NAME, android_kit.BYTES) as moved:
                android_kit.install(lambda name, done, total: moved.moved(done, total or None))

    def phone_make(self, game):
        """The version of one game a phone's player ticked, made on the line; what stopped it is raised."""
        progress = self.phone_progress = android_build.Progress()
        self.phone_on_the_line(game, lambda: self.phone_fresh(game) or self.phone_make_now(game, progress))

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
                self.phone_copies.put(android_build.make(game, source, preferences, gun=gun, emit=say, building=progress.building).folder)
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
            raise phone_link.Stopped(self.tr('phone_stopped')) if stopped else out['error']
        self.phone_halted = stopped                 # « finish the running games »: this one goes to the phone, no other is begun
        return out['value']
