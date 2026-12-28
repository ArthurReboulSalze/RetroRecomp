"""« My phone » for the window (phone_link.py has the transfer, android_build.py the making): the number typed once, then the games the phone
asks for. While a phone is known, a quiet question every few seconds asks whether its « My PC » page is open; nothing leaves before it is, and
nothing is made that was not ticked there. A game is made on the window's own line of conversions, so that Pause, Stop and the sharing of the
computer hold for it as for any other."""
from __future__ import annotations

import threading
from pathlib import Path

from . import android_build, android_kit, phone_link
from .i18n import log_text
from .ui_bridge_bundles import background

EVERY = 3.0


class PhoneServices:
    """Mixin of ui_bridge.Bridge: op_phone, op_phone_pair, op_phone_forget, and the thread that waits for the phone."""

    phone_thread = None
    phone_halted = False                            # Stop was chosen while a phone's game was made: the ones after it are not
    phone_served: dict = {}                         # the phones whose page is open, each with a thread of its own and what stops it
    phone_clean = False
    phone_progress = android_build.Progress()       # of the game that is made for a phone now

    def phone_setup(self):
        self.phone_stop = threading.Event()
        self.phone_lock = threading.Lock()
        self.phone_served = {}
        self.phone_watch()

    def phone_close(self):
        stop = getattr(self, 'phone_stop', None)
        if stop is not None:
            stop.set()
            for one in list(self.phone_served.values()):
                one.set()

    def op_phone(self):
        """What the card shows. `available`: this converter can make a phone's game (its kit is here, or can be fetched)."""
        return {'available': android_kit.available(), 'known': [{'id': one.id, 'name': one.name} for one in phone_link.known()]}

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
        try:
            paired = phone_link.Link(found[0]).pair(digits[:6])
        except phone_link.Refused:
            return {'said': 'phone_wrong_number'}
        except phone_link.Lost:
            return {'said': 'phone_not_found'}
        with self.phone_lock:
            phone_link.keep(paired)
        if (old := self.phone_served.get(paired.id)) is not None:
            old.set()                               # it goes on under the word just given
        self.log_tr('phone_paired', name=paired.name)
        self.phone_watch()
        return {'paired': paired.name}

    def op_phone_forget(self, id):
        with self.phone_lock:
            phone_link.forget(str(id))
        stop = self.phone_served.get(str(id))
        if stop is not None:
            stop.set()                              # what is being sent to it ends too
        return self.op_phone()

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
            if not self.phone_clean:                # once: what a converter closed in the middle left
                self.phone_clean = True
                android_build.clean()
            while not self.phone_stop.wait(EVERY):
                try:
                    known = {one.id: one for one in phone_link.known()}
                    if not known:
                        return
                    for phone in phone_link.search(known.values()):
                        if not phone.token or phone.id in self.phone_served or self.phone_stop.is_set():
                            continue                    # an unknown phone, or one that only says it is a known one
                        with self.phone_lock:
                            if not any((one.id, one.token) == (phone.id, phone.token) for one in phone_link.known()):
                                continue                # forgotten here since
                            if known[phone.id] != phone:
                                phone_link.keep(phone)
                            self.phone_served[phone.id] = threading.Event()
                        threading.Thread(target=self.phone_serve, args=(phone,), daemon=True, name='retro-recomp-phone-games').start()
                except Exception as error:          # a network or a file that is busy for a moment: the next time will do
                    if str(error) != told:
                        told = str(error)
                        swallowed('the phone', error)
        except Exception as error:                  # never the window's trouble
            swallowed('the phone', error)
        finally:
            self.phone_thread = None

    def phone_serve(self, phone):
        """The phone's page is open: one transfer, to its end."""
        from .compiled_games import read_json
        games = {}
        self.phone_halted = False                   # a Stop of another day says nothing of these games

        def rows():
            def report_of(game):
                try:
                    return read_json(game.report) if game.report else {}
                except (OSError, ValueError):
                    return {}
            present, by_file = [], {}
            for game in sorted(self.compiled_inventory.snapshot(), key=lambda game: str(game.executable)):
                if not Path(game.executable).is_file() or android_build.other_target(game):
                    continue
                try:
                    place = android_build.console(game), android_build.file_name(game.executable)
                except (KeyError, ValueError):
                    continue
                if place in by_file:                # two files of one name on this computer (a hack in its own folder) would take one place, and one save, there
                    self.log(f'My phone: {game.executable} is not offered, {by_file[place].executable} has the same name.')
                    continue
                by_file[place] = game
                present.append(game)
            games.update(by_file)
            return phone_link.offered(present, report_of)

        def told(state, row=None, **values):
            if state == 'sending':
                self.channel.event('transfer', kind='phone', name=row['title'], done=values['done'], total=values['size'], on=values['done'] < values['size'])
            elif state == 'received':
                self.log_tr('phone_received', title=row['title'], name=phone.name)
            elif state == 'failed':
                self.channel.event('transfer', kind='phone', name=row['title'], done=0, total=0, on=False)
                self.log_tr('phone_failed', title=row['title'], reason=values.get('why', ''))
            elif state == 'connected':
                self.log_tr('phone_connected', name=phone.name)
        try:
            self.phone_games_of(phone, games, rows, told)
        except Exception as error:                  # never the window's trouble
            from .game_logs import swallowed
            swallowed('the phone', error)
        finally:
            self.phone_served.pop(phone.id, None)
            self.channel.event('transfer', kind='phone', name='', done=0, total=0, on=False)         # a transfer cut in the middle leaves no bar

    def phone_games_of(self, phone, games, rows, told):
        try:
            phone_link.Transfer(phone_link.Link(phone), rows, lambda row: self.phone_make(games[row['console'], row['file']]), told, self.phone_served[phone.id],
                                progress=lambda: self.phone_progress.told()).run()
        except phone_link.Refused:                  # the app was installed again, or its data erased: the number is asked again
            with self.phone_lock:
                if not any((one.id, one.token) == (phone.id, phone.token) for one in phone_link.known()):
                    return                          # paired again meanwhile: this word is an old one
                phone_link.forget(phone.id)
            self.log_tr('phone_forgotten', name=phone.name)

    def phone_make(self, game) -> Path:
        """The phone's version of one game, made on the line; what stopped it is raised."""
        from .ui_bridge import conversion_preferences
        preferences = {**conversion_preferences(self.saved), 'language': self.language}
        gun = game.key in self.compiled_inventory.gun_games([game])
        progress = self.phone_progress = android_build.Progress()

        def say(text):
            progress.line(log_text(text, 'en'))     # the log is English in every language
            self.log(text)
        if not android_kit.installed():
            self.log_tr('phone_kit')
            from .transfers import transfer
            with transfer('file', android_kit.NAME, android_kit.BYTES) as moved:
                android_kit.install(lambda name, done, total: moved.moved(done, total or None))

        def work():
            import tempfile
            from . import recovered, rom_from_export
            from .rom_sources import RomSources
            pairs = RomSources().resolve([game], preferences, known=self.compiled_inventory.snapshot(), cancel=self.cancel)
            if not pairs:
                raise phone_link.Stopped(self.tr('phone_stopped'))
            source = pairs[0][1]
            with tempfile.TemporaryDirectory(prefix='rr-rom-', ignore_cleanup_errors=True) as folder:
                try:
                    if source is None:              # its dump is not in the player's folders: the PC's game gives it back
                        try:
                            source = rom_from_export.write(game, folder)
                        except rom_from_export.CannotGiveBack as why:
                            raise android_build.NotForPhone(self.tr(why.key, title=game.title, **why.values)) from None
                    if source is None:
                        raise android_build.NotForPhone(self.tr('phone_no_original'))
                    return android_build.make(game, source, preferences, gun=gun, emit=say, building=progress.building).folder
                finally:
                    recovered.forget(folder)
        return self.phone_on_the_line(game, work)

    def phone_on_the_line(self, game, work):
        from . import core_budget
        from .ui_bridge import conversion_preferences
        from .ui_bridge_games import LINE_LOCK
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
        entry = [(game.system, (('id', game.system, game.identity),), task)]
        while True:
            with LINE_LOCK:
                if getattr(self, 'closing', False) or self.phone_stop.is_set():
                    raise phone_link.Lost('the converter closes')
                line = self.line
                if line is None and not self.cleaning:
                    preferences = conversion_preferences(self.saved)
                    line = self.open_line(core_budget.resolve_conversions(preferences.get('jobs', 0)), preferences.get('console_jobs') or {})
                    try:
                        line.add_tasks(entry)
                        self.start_line(line)
                    except BaseException:
                        self.close_line()
                        raise
                    break
                if line is not None and self.joinable() and line.add_tasks(entry):
                    break
            self.phone_stop.wait(1)                  # a line that ends, or folders being removed: the next one takes it
        self.counts()
        stopped = False
        while not done.wait(0.5):
            stopped = stopped or self.line is line and self.cancel.is_set()
            if self.line is not line and not done.wait(1):
                raise phone_link.Stopped(self.tr('phone_stopped'))
        if 'error' in out:
            raise phone_link.Stopped(self.tr('phone_stopped')) if stopped else out['error']
        self.phone_halted = stopped                 # « finish the running games »: this one goes to the phone, no other is begun
        return out['value']
