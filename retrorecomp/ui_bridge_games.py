"""The services of the Rust window's Compiled Games and box-art window (gui/src/games.rs, covers.rs), mixed into the bridge
(ui_bridge.Bridge): the collection (its games, scans and quiet refreshes, favourites, Play, custom settings, Delete game),
the selected game's card (its cover and its details), the reconversions with their ROM lookup, and the box-art requests
with their application to the executables. The views themselves (filters, sorting, words, layout) are Rust's; the games
cross the bridge as plain records (`game_record`), named by their key (the executable's normalised path).

Long work runs in workers and answers with events: games_progress / games_done (a scan), games_changed (the collection was
written: the window asks `games` again), card / card_cover / meta_found / meta_saved (the card), explored, lookup_ask /
lookup_end (a reconversion's ROM lookup), reconverted (a game of a reconversion ended), covers (the box-art window's rows),
cover_applied (an executable got its cover), covers_writing and deleting (how far a run of covers or a deletion is), played (a game
started from the window ended)."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import subprocess
import threading
import time

from . import box_art_cache, core_budget, game_names, game_presence, run_priority
from .compiled_games import Game, base_key, default_roots, folder_system, folders_changed, gone, refresh, refresh_changed, scan
from .cover_requests import CoverApplier, CoverRefused, CoverRequests, box_art_missing, image_bytes, read_cover, \
    saved_card_cover
from .game_logs import append_bridge_log, swallowed
from .i18n import english_of, log_text
from .path_profiles import STABLE_SHARED
from .paths import data_directory
from .platforms import target_id
from .player_copies import Asked
from .reconvert_run import ReconvertSide, reconvert_options
from .scan_progress import ScanProgress
from .systems import get_profile
from .transfers import transfer
from .ui_bridge_bundles import BundleServices, background

THUMBNAILS = box_art_cache.THUMBNAILS     # bounded by their bytes, the least recently used out (box_art_cache.py)
THUMBNAIL_BOUND = 512           # the card's picture and the box-art window's are drawn from this size at most
# The running line's life (`Bridge.line`): held while « is there a line » is asked and one is opened (op_convert, begin_reconvert),
# while it is stopped, and while its end is told and reset (run_line), so that two lines are never open at once. Taken from the
# window's requests, the ROM lookup's workers and the line's own thread. Lock order: LINE_LOCK first, then any of cover_lock,
# LiveLine.events_lock, LiveLine.condition, BatchSide.lock and the channel's; nothing that holds one of those takes LINE_LOCK (what
# the line calls back, `counts` included, reads `line` without it). It is never held together with QUEUE_LOCK.
LINE_LOCK = threading.RLock()
REFUSAL_WAIT = 0.6              # what the right-click menu waits for a game's original, to know the cores that can make it
RESCANNED = {'missing': 'its file is gone', 'changed': 'its file is not the one the conversion made', 'unverified': 'not a program of this kind'}
APPLY_RETRY = 1.5               # an image given while a line runs is looked at again after this (gui_covers.APPLY_RETRY_MS)


def start_line(executable, devices: float, settings: float, process: float) -> str:
    """The line of datas/logs/bridge.log that says where the time of a game's start went, in milliseconds (a player's « the game
    freezes a moment before it starts »): `devices`, the other consoles' settings files read (device_settings.share_devices);
    `settings`, the game's custom settings and its new log, the old ones tidied; `process`, its creation by the system. The game's
    file name only, never its folder."""
    return (f'{time.strftime("%Y-%m-%d %H:%M:%S")} [game start] {Path(executable).name}: shared devices {devices * 1000:.0f} ms, '
            f'custom settings and logs {settings * 1000:.0f} ms, process creation {process * 1000:.0f} ms')


def thumbnail(payload: bytes | None) -> str | None:
    """A PNG of at most THUMBNAIL_BOUND px a side for an image's bytes (any format the box-art reader takes), kept in the data
    folder by its digest: what the Rust window reads (its own decoder reads PNG only). None when there is no image."""
    if not payload:
        return None
    folder = data_directory() / THUMBNAILS
    path = folder / (hashlib.sha1(payload).hexdigest() + '.png')
    if path.is_file():
        try:
            os.utime(path)          # used: the last to go
        except OSError:
            pass
        return str(path)
    try:
        from io import BytesIO
        from PIL import Image
        with Image.open(BytesIO(payload)) as source:
            image = source.convert('RGBA')
        image.thumbnail((THUMBNAIL_BOUND, THUMBNAIL_BOUND), Image.Resampling.LANCZOS)
        folder.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix('.part')
        image.save(partial, format='PNG')
        os.replace(partial, path)
        try:
            box_art_cache.thumbnail_added(folder, path.stat().st_size)
        except OSError:
            pass
        return str(path)
    except (OSError, ValueError):
        return None


_refusals = {}                  # (core, machine, game) -> why not: a game's identity is its content's, so the answer stays
_refusal_readers = {}           # an original being read -> its thread: a drive that sleeps has one, however many times its game is clicked
_refusal_lock = threading.Lock()


def refused_in_time(core, game, report=None) -> str:
    """Why `core` cannot make a compiled game again (machine_cores.refusal), read from its original where that is known, REFUSAL_WAIT at most: a menu
    never waits for a drive that sleeps. An original that says nothing in time leaves the word to the game's own `report` (refused_before). ''
    when neither can tell: the reconversion asks again once it has the original (reconvert_run)."""
    if not core.refusal:
        return ''
    from .machine_cores import refused_before
    key = (core.id, game.system, game.identity)
    if key not in _refusals and game.source:
        # one archive may be a game of two machines, each with its own answer
        place = (os.path.normcase(os.path.abspath(game.source)), game.system, game.identity)
        with _refusal_lock:
            reader = _refusal_readers.get(place)
            if reader is None:
                starting = threading.Thread(target=_read_refusals, args=(place, game.system, game.identity, Path(game.source)),
                                            daemon=True, name='retro-recomp-core-refusal')
                try:
                    starting.start()
                    reader = _refusal_readers[place] = starting         # only once it runs: it forgets itself when it ends
                except RuntimeError as error:                           # no thread to be had now: the next click tries again
                    swallowed('core refusal', error)
        if reader is not None:
            reader.join(REFUSAL_WAIT)
    return _refusals[key] if key in _refusals else refused_before(core, report)


def _read_refusals(place, system, identity, source) -> None:
    """What each core of the machine that refuses some games says of one original, read once for all of them."""
    from .machine_cores import offered, refusal
    try:
        from .batch import identify
        item = identify(source, system, identity=identity) if source.is_file() else None
        if item is not None and not item.error and item.sha256 == identity:
            for core in offered(system):
                if core.refusal:
                    _refusals[core.id, system, identity] = refusal(core, system, source, item.variant)
    except Exception as error:      # noqa: BLE001 - what cannot be read refuses nothing here
        swallowed('core refusal', error, OSError)
    finally:
        with _refusal_lock:
            _refusal_readers.pop(place, None)


def machines(systems) -> set | None:
    """The machines a scan or a refresh is limited to, as the window names them (the front-end's machine shown); None, or
    anything that is not a list of names: every machine."""
    if not isinstance(systems, list) or not all(isinstance(system, str) for system in systems):
        return None
    return set(systems)


def request_key(key) -> str:
    """A box-art request's key ((system, identity), or ('row', queue key)) as the window writes it."""
    return f'{key[0]}/{key[1]}'


def game_record(game, shared=frozenset(), guns=frozenset(), shown=None) -> dict:
    """What the window knows of a compiled game: the fields it shows, filters and sorts on. `title` is the name the list shows
    (game_names.shown_names: a given name or the real title, with what tells it from a namesake, `tag`); `real_title` is the game's own."""
    title, tag = (shown or {}).get(game.key) or (game.title, '')
    record = {'key': game.key, 'executable': game.executable, 'system': game.system, 'identity': game.identity,
              'title': title, 'real_title': game.title, 'level': game.level, 'version': game.version, 'compatible': game.compatible,
              'hints': game.hints, 'status': game.status, 'favorite': game.favorite, 'reportless': game.reportless,
              'rebuilt': game.rebuilt, 'target': game.target, 'modified': game.modified}
    if tag:
        record['tag'] = tag                    # the automatic difference at the end of `title` (« (4P) »): kept when the title is cut
    if game.missing_hardware:
        record['missing_hardware'] = game.missing_hardware
    if game.no_session:
        record['no_session'] = True
    if game.key in guns:
        record['gun'] = True
    if game.system in shared:
        record['base_key'] = base_key(game)
    return record


class GamesServices(BundleServices, CoverApplier):
    """The Compiled Games requests of the bridge (op_*); `self` is the Bridge (inventory, preferences, language, channel)."""

    def games_setup(self):
        self.games_running = False             # a scan, a rescan or a quiet refresh is at work
        self.games_refreshed_at = {}           # by the machines refreshed (None: every one), when
        self.games_pending = None              # (kind, work) asked while a scan ran: run after it, the last one wins
        self.games_lock = threading.Lock()
        self.games_cancel = threading.Event()  # the player stops the scan (op_games_scan_stop), or the window closes
        self.bundles_setup()
        self.presence = game_presence.Presence(self.games_told)
        self.status_before = {}                # {key: its status before its drive went away}
        self.unidentified, self.rebuilt_games = [], []
        self.game_process, self.played = None, None
        self.looking_up = False
        self.lookup = None
        self.lookup_cancel = threading.Event()
        self.deferred_reconversions = []
        self.delete_plans = []
        self.meta_rows = {}
        self.cover_list = CoverRequests()
        self.cover_shown = []                  # the requests the box-art window lists, in their order
        self.cover_retry = None
        self.cover_lock = threading.Lock()
        self.take_back_failed = set()     # exports that did not give their original back: their folder is asked for
        self.originals_asked = []         # (game, sentence, core, level): a reconversion from its export failed, its original's folder is asked for
        self.originals_lock = threading.Lock()

    # --- the collection -----------------------------------------------------------------------------------------------
    def game(self, key):
        game = self.compiled_inventory.games.get(key)
        if game is None:
            raise ValueError(self.tr('game_launch_failed'))
        return game

    def chosen_games(self, keys):
        return [game for game in (self.compiled_inventory.games.get(key) for key in keys) if game is not None]

    def games_records(self):
        games = self.compiled_inventory.snapshot()
        guns = self.compiled_inventory.gun_games(games)
        given = game_names.names()
        shown = game_names.shown_names(games, given)
        records = [game_record(game, STABLE_SHARED, guns, shown) for game in games]
        for record, game in zip(records, games):
            if core := self.compiled_inventory.core_name(game):
                record['core'] = core               # the « Core » column: the primary one, and a machine's only one, are named too
        android = self.phone_games()
        for record, game in zip(records, games):
            if android.get(game.key):
                record['android'] = android[game.key]
        for record in records:
            if game_names.key(record['system'], record['identity']) in given:
                record['renamed'] = True
        return records + self.bundle_records()          # the bundles, listed among the games (ui_bridge_bundles.py)

    def op_games(self):
        """The collection as it is now, and what the status line says of the last scan."""
        if self.compiled_inventory.relocation_pending:
            self.compiled_inventory.relocate()
        self.bundles_first_look()
        return {'games': self.games_records(), 'unidentified': [Path(path).name for path in self.unidentified],
                'rebuilt': len(self.rebuilt_games)}

    def games_work(self, callback, queue=False):
        """A scan or a rescan in a worker, one at a time; a line may run meanwhile (Arthur, 13 Dec 2026). With `queue`, one
        asked while another runs waits for it (games_queue) instead of being refused."""
        with self.games_lock:
            if self.games_running:
                if queue:
                    self.games_pending = ('scan', lambda: self.games_work(callback))
                return queue
            self.games_running = True

        def worker():
            error, summary = None, None
            try:
                summary = callback()
            except Exception as exc:
                error = str(exc) or type(exc).__name__
            self.games_running = False
            # `waiting`: a scan the player asked meanwhile runs next (the window keeps saying a search is under way)
            waiting = self.games_pending is not None and self.games_pending[0] == 'scan'
            self.games_over(summary if isinstance(summary, dict) else None, error, waiting)
            self.games_next()
        threading.Thread(target=worker, daemon=True, name='retro-recomp-games').start()
        return True

    def games_over(self, summary, error=None, waiting=False):
        """`games_done`, whatever happened: the window's buttons wait for it. A list that cannot be made (`games` None) leaves the one it shows."""
        try:
            games = self.games_records()
        except Exception as exc:
            games, error = None, error or str(exc) or type(exc).__name__
            swallowed('games list', exc)
        self.channel.event('games_done', games=games, error=error, waiting=waiting, unidentified=[Path(path).name for path in self.unidentified],
                           rebuilt=len(self.rebuilt_games), summary=summary)

    def games_queue(self, kind, work):
        """Keep the latest request asked while a scan runs (the front-end's switch or its Refresh): a Refresh is never replaced
        by a switch's quiet refresh; any other request replaces the one waiting."""
        if not (kind == 'refresh' and self.games_pending is not None and self.games_pending[0] == 'scan'):
            self.games_pending = (kind, work)

    def games_next(self):
        """After a scan or a quiet refresh: the request that waited for it."""
        with self.games_lock:
            pending, self.games_pending = self.games_pending, None
        if pending is not None:
            pending[1]()

    def op_games_scan(self, folder=None, systems=None):
        """Scan games (with `folder`: a folder the player added, kept among the collection's roots, which is then all that is looked at; with
        `systems`, only those machines': the one picked beside the list, or shown in the front-end). A folder unchanged since the last scan is not read again
        (compiled_games.FolderCache); the rows of the machines scanned whose files changed are read again."""
        from .ui_bridge import conversion_preferences
        if folder:
            path = str(Path(folder).expanduser().resolve())
            if path not in self.compiled_inventory.roots:
                self.compiled_inventory.roots.append(path)
        preferences = conversion_preferences(self.saved)
        roots = [Path(path)] if folder else [*default_roots(preferences), *map(Path, self.compiled_inventory.roots)]
        chosen = None if folder else machines(systems)       # a folder the player added: every machine's games in it
        self.games_cancel.clear()
        if self.games_running:
            self.log('  The list is being refreshed: the scan starts right after it.')
        # pressed while a scan runs: it waits for it (the window shows that a search is under way meanwhile)
        return {'started': self.games_work(lambda: self.scan_asked(chosen, preferences, roots, bool(folder)), queue=True)}

    def op_games_scan_stop(self):
        """Stop: what was found stays, nothing leaves the list for a scan that did not end. One that waits for a quiet refresh never starts."""
        self.games_cancel.set()
        with self.games_lock:
            waiting = self.games_pending is not None and self.games_pending[0] == 'scan'
            if waiting:
                self.games_pending = None
        if waiting:
            self.games_over({'added': 0, 'moved': 0, 'same': 0, 'updated': 0, 'removed': 0, 'missing': 0, 'stopped': True, 'away': [], 'unrecognised': 0,
                             'unknown': []})
        return {}

    def scan_asked(self, chosen, preferences, roots, within=False) -> dict:
        """A scan the player asked, told as it goes (games_progress); what it changed in the list, for the sentence it leaves."""
        places = [os.path.normcase(str(root)) for root in roots]

        def listed():
            return {game.key: (game.identity, game.size, game.modified, game.executable) for game in self.compiled_inventory.snapshot()
                    if (chosen is None or game.system in chosen)
                    and (not within or any(game.key.startswith(os.path.join(place, '')) for place in places))}
        before, unknown, away = listed(), {}, set()
        told = ScanProgress(lambda fields: self.channel.event('games_progress', **fields), before, len(before), self.log)
        with told:
            self.scan_machines(chosen, preferences, roots, told=told, unknown=unknown, within=within, away=away)
        # the folders out of reach that matter: the one just added, those the player added, those of games listed (a default folder may not exist)
        rows = [game for game in self.compiled_inventory.snapshot() if chosen is None or game.system in chosen]
        added = {os.path.normcase(path) for path in self.compiled_inventory.roots}
        away = [place for place in sorted(away) if within or os.path.normcase(place) in added or any(Path(game.executable).is_relative_to(place) for game in rows)]
        if within and os.path.normcase(str(roots[0])) in map(os.path.normcase, away):
            self.compiled_inventory.roots = [path for path in self.compiled_inventory.roots if os.path.normcase(path) != os.path.normcase(str(roots[0]))]
            self.compiled_inventory.save()
        # a scan of everything names what may be a game: a program that is not ours, beside them, is said where the player looks for one
        said = [(path, why) for path, why in sorted(unknown.items()) if not (chosen is None and not within and why == 'not_ours')]
        after = listed()
        missing = sum(1 for game in rows if game.status == 'missing' and game.key in after)
        return told.changes(after, said, self.games_cancel.is_set(), away, missing)

    def scan_machines(self, chosen, preferences, roots=None, *, told=None, unknown=None, within=False, away=None):
        """Scan these machines' exports (None: every machine's); a folder unchanged since the last scan is not read again."""
        roots = roots or [*default_roots(preferences), *map(Path, self.compiled_inventory.roots)]
        found, rebuilt = [], []
        # while a line runs, no report is rebuilt: an export it is publishing has none yet, and the line writes it
        scan(self.compiled_inventory, roots, preferences, unidentified=found, rebuilt=rebuilt, rebuild=self.line is None,
             cancel=self.games_cancel if told is not None else None, systems=chosen, within=within, told=told, unknown=unknown, away=away)
        inside = [game for game in self.compiled_inventory.snapshot() if any(Path(game.executable).is_relative_to(root) for root in roots)] if within else None
        refresh_changed(self.compiled_inventory, preferences, inside, systems=chosen, told=told, cancel=self.games_cancel if told is not None else None)
        if within or told is not None and self.games_cancel.is_set():
            # the folders not looked at keep what the last scan found there
            self.unidentified = list(dict.fromkeys([*self.unidentified, *found]))
        elif chosen is None:
            self.unidentified = found
        else:
            # the status line's count: the other machines' as the last scan found them, these machines' as now
            others = [path for path in self.unidentified if folder_system(Path(path).parent) not in chosen]
            self.unidentified = others + found
        self.rebuilt_games = rebuilt
        self.look_for_bundles()

    def op_games_rescan(self, keys):
        """Rescan the selected games (their binary checked again); a deleted one leaves the list."""
        from .ui_bridge import conversion_preferences
        games, preferences = self.chosen_games(keys), conversion_preferences(self.saved)

        def work():
            began = time.monotonic()
            for number, game in enumerate(games, 1):
                fresh = refresh(Game(**asdict(game)), preferences, verify_binary=True)
                if fresh.status == 'missing' and gone(fresh.executable):
                    self.compiled_inventory.leave(fresh)
                else:
                    self.compiled_inventory.remember(fresh)
                self.log(f'  {number} of {len(games)}: {game.title}, {RESCANNED.get(fresh.status, "checked")}')
            self.compiled_inventory.save()
            self.log(f'Rescan done in {time.monotonic() - began:.1f} s.')
        return {'started': bool(games) and self.games_work(work)}

    def op_games_present(self, local=False):
        """Are the games of the list still there? Asked when the window comes back to the front, when a list opens, and, for the
        disks of this PC alone (`local`), every few seconds while one shows. Answers at once: the folders are read by a thread
        for each drive (game_presence.py), and `games_changed` follows when something did."""
        self.presence.ask([*self.compiled_inventory.snapshot(), *self.bundles.values()], only_local=bool(local))
        self.programs_present(local=bool(local))        # « Other »'s files with them (ui_bridge_programs.py)
        if not local:
            self.bundles_look()             # one made or copied there meanwhile
        return {}

    def games_told(self, games, answers):
        """What a drive answered: a game whose executable is gone leaves the list, one whose drive is away is greyed until the
        drive answers again. Nothing on the disk is touched."""
        from .ui_bridge import conversion_preferences
        inventory, here = self.compiled_inventory, game_presence
        absent = [game.executable for game in games if answers.get(game.executable) == here.GONE]
        if absent and self.line is not None:
            time.sleep(1)                       # a conversion may be replacing it: asked once more
            answers = {**answers, **here.look(absent)}
        left, changed = set(), self.bundles_told(games, answers)
        for asked in games:
            game, answer = inventory.games.get(asked.key), answers.get(asked.executable)
            if game is None:
                continue
            if answer == here.GONE:
                inventory.leave(game)
                left.add(game.system)
            elif answer == here.AWAY and game.status != 'missing':
                self.status_before[game.key] = game.status
                game.status, changed = 'missing', True
            elif answer == here.THERE and game.status == 'missing':
                before = self.status_before.pop(game.key, None)
                if before:
                    game.status = before
                else:
                    inventory.remember(refresh(Game(**asdict(game)), conversion_preferences(self.saved)))
                changed = True
        if left or changed:
            inventory.save()
            self.channel.event('games_changed')
        if left:
            self.op_games_refresh(systems=sorted(left))        # renamed or moved beside: found again under its new name

    def op_games_refresh(self, keys=None, every=0, systems=None):
        """Re-read, in the background, the rows whose files changed (at most once per `every` seconds; with `systems`, only
        those machines': the front-end's machine shown); games_changed when some did."""
        from .ui_bridge import conversion_preferences
        chosen = machines(systems)
        which = None if chosen is None else tuple(sorted(chosen))
        if self.line is not None or time.monotonic() - self.games_refreshed_at.get(which, -every) < every:
            return {}
        with self.games_lock:
            if self.games_running:
                # the player switched machine while a scan runs: the last machine shown is refreshed after it
                if chosen is not None and not keys:
                    self.games_queue('refresh', lambda: self.op_games_refresh(systems=systems, every=every))
                return {}
            self.games_running = True
        self.games_refreshed_at[which] = time.monotonic()
        games = self.chosen_games(keys) if keys else None
        preferences = conversion_preferences(self.saved)

        def worker():
            try:
                # the machine shown: scanned again only when one of its folders changed (a game converted or copied there)
                # or no scan recorded it yet (the first switch to it), at low priority; the list shown stays meanwhile
                if chosen is not None and games is None and folders_changed(self.compiled_inventory, chosen):
                    run_priority.background_thread()
                    self.scan_machines(chosen, preferences)
                    changed = 1
                else:
                    changed = refresh_changed(self.compiled_inventory, preferences, games, systems=chosen)
            except Exception as error:
                swallowed('games refresh', error)
                changed = 0
            self.games_running = False
            self.channel.event('games_refreshing', on=False)
            if changed:
                self.channel.event('games_changed')
            self.games_next()
        self.channel.event('games_refreshing', on=True)          # the front-end's Refresh picture turns meanwhile
        threading.Thread(target=worker, daemon=True, name='retro-recomp-refresh').start()
        return {}

    def op_game_rename(self, key, name=''):
        """« Rename »: the name the list shows for this game (empty: its own title again). Presentation only: nothing is
        converted again (game_names.py)."""
        game = self.game(key)
        kept = game_names.rename(game.system, game.identity, name, game.title)
        self.channel.event('games_changed')
        return {'name': kept}

    def op_gamelists_write(self, systems=None):
        """« Write gamelist.xml »: the file of every machine folder (of these machines, else all) with games, merged with the
        player's own (gamelist_xml.py). Runs apart; answers at once, then `gamelists_written`."""
        wanted = {s for s in systems if isinstance(s, str)} if isinstance(systems, list) else None
        games = [g for g in self.compiled_inventory.snapshot() if g.status != 'missing' and (wanted is None or g.system in wanted)]

        def work():
            try:
                from . import gamelist_xml
                changed = gamelist_xml.write_games(games, names=game_names.names())
                self.channel.event('gamelists_written', folders=len(changed))
            except Exception as error:
                self.channel.event('gamelists_written', error=str(error) or type(error).__name__, error_log=english_of(error))
        threading.Thread(target=work, daemon=True, name='retro-recomp-gamelist').start()
        return {}

    def op_favorite(self, keys, value):
        self.compiled_inventory.set_favorites(self.chosen_games(keys), bool(value))
        return {}

    def op_explored(self):
        """« Games to explore »: the games someone already finished at the Thorough level (online.explored, cached half an
        hour there), as an event."""
        def worker():
            from . import online
            try:
                found = online.explored() if online.sending_available() else {'games': {}, 'explorer': None}
            except Exception:
                found = {'games': {}, 'explorer': None}
            games = found.get('games') or {}
            self.channel.event('explored', games=sorted(games), explorer=found.get('explorer'),
                               depth=found.get('depth') or {})
        threading.Thread(target=worker, daemon=True, name='retro-recomp-explored').start()
        return {}

    # --- one game ---------------------------------------------------------------------------------------------------------
    def game_running(self, game):
        return (self.game_process is not None and self.game_process.poll() is None
                and getattr(self.played, 'executable', None) == game.executable)

    @background
    def op_game_menu(self, key):
        """What the right-click menu of one game needs that only its files say."""
        from . import game_profiles
        game = self.game(key)
        hint = None
        if not game_profiles.supported(game):
            hint = 'custom_settings_old_hint' if game_profiles.offered(game) else 'custom_settings_not_offered'
        return {'custom_hint': hint, 'custom_on': game_profiles.active(game),
                'custom_profile': game_profiles.supported(game) and game_profiles.has_profile(game.executable),
                'undo_cover': self.cover_undo_possible(game), 'has_cover': self.has_cover(game), 'cores': self.other_cores(game)}

    def other_cores(self, game) -> list:
        """« Reconvert with… »: the cores this game may be made again with (machine_cores.offers), each with its name as the row says it and the words
        of its card. None for a game of another system's, which is not converted here."""
        from . import machine_cores
        from .compiled_games import read_json
        from .netplay.lobby_check import session_capable
        if len(machine_cores.offered(game.system)) < 2 or (game.target and game.target != target_id()):
            return []
        try:
            report = read_json(game.report) if game.report else {}
        except (OSError, ValueError):
            report = {}
        now = machine_cores.made_with(game.system, report, [Path(game.executable)])
        found = machine_cores.offers(game.system, now, lambda core: refused_in_time(core, game, report))
        match = session_capable(game.system) and (not game.no_session or bool(now and now.no_match))
        return [{'id': core.id, 'name': machine_cores.short_name(core), 'experimental': machine_cores.told_experimental(game.system, core),
                 'words': machine_cores.change_words(now, core, self.tr, match)} for core in found]

    @staticmethod
    def has_cover(game):
        from .game_details import Cards
        try:
            return Cards().cached_cover(game) is not None
        except (OSError, ValueError, KeyError):
            return False

    def op_custom_settings(self, key):
        """Tick « Custom settings » (the machine's settings copied into the game's profile the first time) or untick it."""
        from . import game_profiles
        game = self.game(key)
        if not game_profiles.supported(game):
            return {'on': False}
        if game_profiles.active(game):
            game_profiles.untick(game, self.compiled_inventory)
            return {'on': False}
        try:
            game_profiles.tick(game, self.compiled_inventory)
        except OSError:
            raise ValueError(self.tr('custom_settings_failed')) from None
        return {'on': True}

    def op_custom_settings_reset(self, key):
        from . import game_profiles
        game = self.game(key)
        if not (game_profiles.supported(game) and game_profiles.has_profile(game.executable)):
            return {}
        if self.game_running(game):
            raise ValueError(self.tr('custom_settings_running'))
        try:
            game_profiles.create_profile(game, replace=True)
        except OSError:
            raise ValueError(self.tr('custom_settings_failed')) from None
        return {}

    def op_play(self, key):
        """Start one compiled game or one bundle (one at a time); `played` when it ends, a game's discoveries then read again."""
        bundle = self.bundles.get(key)
        game = bundle or self.game(key)
        if self.game_process is not None and self.game_process.poll() is None or getattr(self, 'program_running', None) is not None:
            return {'started': False}           # one at a time, a program of « Other » included (ui_bridge_programs.py)
        if game.target != target_id():
            raise ValueError(self.tr('game_other_platform'))
        if game.status == 'missing':            # its drive is away: said without waiting for it, and asked again
            self.op_games_present()
            raise ValueError(self.tr('game_missing'))
        from . import device_settings, game_profiles
        from .game_logs import new_game_log
        path = Path(game.executable)
        asked = time.perf_counter()
        try:
            device_settings.share_devices(game.executable)
            shared = time.perf_counter()
            # a bundle has no settings of its own: none is passed, as in a match
            environment = game_profiles.launch_environment(game, session=True) if bundle else game_profiles.launch_environment(game)
            log = new_game_log(path)
            output = open(log, 'wb') if log is not None else subprocess.DEVNULL
            ready = time.perf_counter()
            try:
                process = subprocess.Popen([str(path)], cwd=path.parent, stdout=output, stderr=subprocess.STDOUT,
                                           env=environment, creationflags=run_priority.player_flags())
                created = time.perf_counter()
            finally:
                if log is not None:
                    output.close()
        except OSError:
            self.op_games_present()             # deleted a moment ago: it leaves the list
            raise ValueError(self.tr('game_launch_failed')) from None
        self.game_process, self.played = process, game
        if bundle is None:
            try:
                self.played_memory().mark_played(game)
            except Exception as error:      # the game is started: only its date is lost
                swallowed('last played', error)

        def watch():
            try:                            # from this worker: the start never waits for its own line
                append_bridge_log(start_line(path, shared - asked, ready - shared, created - ready))
            except Exception as error:      # the line is lost, never the « played » the window waits for
                swallowed('game start line', error)
            process.wait()
            self.channel.event('played', key=game.key)
            if bundle is None:
                self.op_games_refresh([game.key])
        threading.Thread(target=watch, daemon=True, name='retro-recomp-played').start()
        return {'started': True}

    def output_folders(self):
        """The folders nothing is deleted outside of: « Delete game » and the player's copies (player_copies)."""
        from .ui_bridge import conversion_preferences
        return [*default_roots(conversion_preferences(self.saved)), *map(Path, self.compiled_inventory.roots)]

    def op_delete_plan(self, keys):
        """« Delete game… »: what would go for each game (game_removal.plan), kept for `delete`; the titles refused."""
        from .game_removal import Newer, Refused, plan, share_out
        games = self.chosen_games(keys)
        if self.games_running or self.line is not None:
            raise ValueError(self.tr('delete_game_busy'))
        if any(self.game_running(game) for game in games):
            raise ValueError(self.tr('delete_game_running'))
        roots = self.output_folders()
        plans, refused, newer = [], [], []
        leaving = {game.identity for game in games}
        for game in games:
            try:
                plans.append(plan(game, roots, leaving))
            except Newer:
                newer.append(game.title)
            except Refused:
                refused.append(game.title)
        if newer:
            # Said with its own sentence, and nothing of the selection goes: the player takes those out and asks again.
            self.delete_plans = []
            raise ValueError(f"{', '.join(newer)}: {self.tr('newer_export')}")
        share_out(plans)
        self.delete_plans = plans
        return {'plans': [{'title': item.game.title, 'files': [str(path) for path in item.files]} for item in plans],
                'trash': all(item.trash for item in plans), 'saves': sum(len(item.saves) for item in plans),
                'kept': any(getattr(item, 'kept', None) for item in plans), 'refused': refused,
                'bundles': self.bundles_with([item.game for item in plans if item.saves])}

    def op_delete(self, with_saves=False):
        from .game_removal import delete
        plans, self.delete_plans = self.delete_plans, []
        errors, gone = [], []
        for done, item in enumerate(plans):
            self.channel.event('deleting', done=done, total=len(plans))     # one at a time, and the other requests wait meanwhile
            try:
                delete(item, bool(with_saves))
                self.compiled_inventory.forget(item.game)
                gone.append(item.game.executable)
                self.log(f'  deleted: {item.game.title}')
            except (OSError, subprocess.SubprocessError) as error:
                errors.append(f'{item.game.title}: {error}')
                self.log(f'  not deleted: {item.game.title} ({error})')
        self.compiled_inventory.save()
        self.take_back_pictures(gone)
        return {'done': len(plans) - len(errors), 'errors': errors}

    def take_back_pictures(self, executables):
        """The cover and the gamelist link we wrote for front-ends leave with a deleted game or a removed box art. In a
        worker: a move or a whole folder's write may hold the gamelist for a while, and the window's requests do not wait."""
        executables = list(executables)
        if not executables:
            return

        def work():
            try:
                from . import gamelist_xml
                gamelist_xml.take_back(executables)
            except Exception as error:        # never a reason to fail what the player asked
                swallowed('front-end cover', error)
        threading.Thread(target=work, name='retro-recomp-take-back', daemon=False).start()

    # --- the card: its cover and its details ------------------------------------------------------------------------------
    def card_worker(self, name, key, work):
        def worker():
            try:
                values = work()
            except Exception as exc:
                values = {'error': str(exc) or type(exc).__name__}
            self.channel.event(name, key=key, **values)
        threading.Thread(target=worker, daemon=True, name='retro-recomp-card').start()

    def op_card(self, key, language):
        """The card of one game, from what is saved (an export's icon at worst): `card`."""
        from .game_details import Cards
        if key in self.bundles:
            self.card_worker('card', key, lambda: {'cover': self.bundle_picture(self.bundles[key]), 'metadata': {}})
            return {}
        game = self.game(key)

        def work():
            cards = Cards()
            try:
                cards.from_rom_gamelist(game)       # opening a card: a scraped gamelist beside the source ROM (never the wall)
            except Exception as error:          # the card is shown from what is saved
                swallowed('card', error, ValueError)
            cover = cards.cover(game)
            if cover is None:           # its machine's icon, as in the front-end
                from .cover_apply import stand_in
                cover = stand_in(game.system, bool(self.saved.get('online_cover', True)))
            return {'cover': thumbnail(cover), 'metadata': cards.metadata(game, language), **self.firmware_of(game)}
        self.card_worker('card', key, work)
        return {}

    def op_card_cover(self, key, typed=''):
        """« Find cover »: the conversion's own box search, online; `typed`, the title the player gave after a miss."""
        from .game_details import Cards
        game = self.game(key)

        def work():
            try:
                return {'cover': thumbnail(Cards().online_cover(game, typed)), 'missed': False}
            except Exception:
                return {'cover': None, 'missed': True}
        self.card_worker('card_cover', key, work)
        return {}

    def op_meta_search(self, key, language, refresh=True):
        """The entries the details services know for a game (`meta_found`); `known` when it has details and `refresh` is off."""
        from .game_details import Cards
        from .game_metadata import search
        game = self.game(key)

        def work():
            if not refresh and Cards().metadata(game, language):
                return {'known': True, 'rows': []}
            with transfer('details'):
                rows = search(game.title, game.system, language) or []
            self.meta_rows[key] = rows
            return {'known': False, 'rows': [{'title': row.get('title', ''), 'release': row.get('release', ''),
                                              'provider': row.get('provider', '')} for row in rows]}
        self.card_worker('meta_found', key, work)
        return {}

    def op_meta_save(self, key, language, index):
        """The entry chosen, completed (its article) and saved with the card: `meta_saved`."""
        from .game_details import Cards
        from .game_metadata import complete
        game = self.game(key)
        rows = self.meta_rows.pop(key, [])
        if not 0 <= index < len(rows):
            raise ValueError(self.tr('card_failed'))
        row = rows[index]

        def work():
            with transfer('details'):
                chosen = complete(row)
            return {'metadata': Cards().save_metadata(game, language, chosen)}
        self.card_worker('meta_saved', key, work)
        return {}

    # --- reconversions ----------------------------------------------------------------------------------------------------
    def joinable(self):
        line = self.line
        return line is not None and not self.cancel.is_set() and line.accepting()

    def can_reconvert(self):
        return not self.looking_up and not self.cleaning and (self.line is None or self.joinable())

    def op_reconvert(self, keys, level=None, skip_missing=False, copies=None, remove_copies=False, core=None):
        """Reconvert (or « Go further » at `level`): the ROMs found off the window's thread, then asked for by console
        (lookup_ask) when some are missing; `skip_missing` (new paths) leaves those for later. `copies`: the question asked
        before (op_copies), `remove_copies`: it was answered « Remove them ». `core`: « Reconvert with… », the core these games are made
        again with, whatever Options say; without one, theirs or the one chosen there (batch._Conversion.resolve_settings)."""
        asked, started = self.copies_answered(copies, remove_copies), False
        try:
            started = self.start_lookup(keys, level, skip_missing, asked, core)
            return {'started': started}
        finally:
            if not started:
                asked.rest(self.log)

    def start_lookup(self, keys, level, skip_missing, asked, core=None):
        """The ROMs of these games searched on a thread of their own; whether it began. `asked` is then the lookup's,
        kept in its own state: one that was cancelled finds another in its place, or none, and stops there."""
        games = self.chosen_games(keys)
        if not games or not self.can_reconvert():
            return False
        if any(game.target and game.target != target_id() for game in games):
            raise ValueError(self.tr('game_other_platform'))
        if core is not None:
            from .machine_cores import offered
            if any(core not in {each.id for each in offered(game.system)} for game in games):
                raise ValueError(f'unknown core: {core}')
        from .ui_bridge import conversion_preferences
        options = conversion_preferences(self.saved)
        known = [*self.compiled_inventory.snapshot(),
                 *(Game('', item.system, item.sha256, item.title, source=str(item.path))
                   for item in self.items.values() if item.system and item.sha256)]
        with self.originals_lock:                   # an original asked for by a failed reconversion (next_original) may take the lookup first
            if self.looking_up:
                return False
            self.looking_up = True
            cancel = self.lookup_cancel = threading.Event()         # its own: a cancelled one may still be reading
            state = self.lookup = {'pairs': [], 'level': level, 'asked': {}, 'asking': None, 'copies': asked, 'core': core}

        def worker():
            from .rom_sources import RomSources
            try:
                pairs = RomSources().resolve(games, options, known=known, cancel=cancel)
            except Exception:
                pairs = [(game, None) for game in games]
            if self.lookup is not state:
                return
            pairs = self.take_back_from_exports(pairs)
            if skip_missing:
                pairs = [(game, source) for game, source in pairs if source is not None]
            state['pairs'] = list(pairs)
            self.locate_missing(state)
        self.lookup_thread(worker, state)
        return True

    def lookup_thread(self, work, state):
        """A step of the lookup, off the window's thread. Whatever happens in it the lookup ends: the window would wait for
        ever and refuse every reconversion."""
        def guarded():
            try:
                work()
            except Exception as exc:
                self.log(str(exc))
                self.end_lookup(False, state)
        threading.Thread(target=guarded, daemon=True, name='retro-recomp-lookup').start()

    def take_back_from_exports(self, pairs):
        """The games whose ROM was not found, to be read from their own export when they are converted (rom_from_export,
        checked against their identity); the others stay without, and their folder is asked for."""
        from . import rom_from_export
        from . import take_back_marks
        failed = getattr(self, 'take_back_failed', set())
        out, planned = [], 0
        for game, source in pairs:
            if (source is None and not self.lookup_cancel.is_set() and (game.system, game.identity) not in failed
                    and not take_back_marks.marked(game.system, game.identity)):
                try:
                    if rom_from_export.available(
                            game, lambda why: self.log_tr(why.key, title=game.title, **why.values)):
                        source, planned = rom_from_export.Embedded(), planned + 1
                except Exception as exc:                       # this game's folder is asked for, the others go on
                    self.log_tr('rom_export_failed', title=game.title, reason=str(exc))
            out.append((game, source))
        if planned:
            self.log_tr('rom_export_planned', count=planned)
        return out

    def saved_rom_folder(self, system):
        text = str((self.saved.get('rom_paths') or {}).get(system) or '').strip()
        if text and Path(text).expanduser().is_dir():
            return text
        from .rom_folder_map import mapped_folders
        mapped = mapped_folders(self.saved, system)
        return str(mapped[0]) if mapped else ''

    def locate_missing(self, state):
        """The ROMs still missing (gui_collection.locate_missing): the folder of each console's ROMs is asked for, at most
        twice per console (the second time with the choice to skip them); then the reconversion starts with what was
        found, the games skipped logged. `state`: the lookup's own; nothing is done for one that is over."""
        if self.lookup is not state:
            return None
        if self.lookup_cancel.is_set():
            return self.end_lookup(False, state)
        missing = {}
        for game, source in state['pairs']:
            if source is None:
                missing.setdefault(game.system, []).append(game)
        for system, games in missing.items():
            times = state['asked'].get(system, 0)
            if times >= 2:
                continue
            state['asking'] = system
            self.channel.event('lookup_ask', system=system, console=get_profile(system).name, count=len(games),
                               titles=[game.title for game in games], again=times == 1,
                               start=self.saved_rom_folder(system), reason=state.get('reason', '') if times == 0 else '')
            return None
        chosen = [(game, source) for game, source in state['pairs'] if source is not None]
        for game, source in state['pairs']:
            if source is None:
                self.log_tr('rom_skipped', title=game.title)
        started = False
        if chosen:
            started = self.begin_reconvert(chosen, state['level'], state.get('copies'), state.get('core'))
        return self.end_lookup(started, state)

    def end_lookup(self, started, state):
        """The end of the lookup `state`, once: the next one may begin."""
        with self.originals_lock:
            if self.lookup is not state:
                return
            self.lookup, self.looking_up = None, False
        asked = (state or {}).get('copies')
        if asked is not None:
            asked.rest(self.log)            # a game whose ROM was not found, a lookup that was cancelled
        self.channel.event('lookup_end', started=bool(started))
        self.start_deferred()
        self.next_original()

    def start_deferred(self):
        """The reconversions kept while a line closed or Options removed folders, once nothing is in their way (the end of a line, of
        a lookup, of a cleaning); one still in the way keeps them again."""
        with LINE_LOCK:
            if self.deferred_reconversions and not self.looking_up:
                waiting, self.deferred_reconversions = self.deferred_reconversions, []
                for chosen, level, asked, core in waiting:
                    self.begin_reconvert(chosen, level, asked, core)
                    asked.rest(self.log)

    def ask_original(self, game, sentence, core=None, level=None):
        """A reconversion from the game's export failed (reconvert_run): its original's folder is asked for at once, with the reason, by the
        prompt of a reconversion's missing ROMs; one game at a time, after a lookup in progress. Called from the line's threads. `core`: the one
        « Reconvert with… » asked for, `level`: « Go further »'s; the conversion from the original is for them too."""
        with self.originals_lock:
            self.originals_asked.append((game, sentence, core, level))
        self.next_original()

    def next_original(self):
        with self.originals_lock:
            if self.looking_up or self.lookup is not None or not self.originals_asked:
                return
            game, sentence, core, level = self.originals_asked.pop(0)
            self.looking_up = True
            self.lookup_cancel = threading.Event()
            state = self.lookup = {'pairs': [(game, None)], 'level': level, 'asked': {}, 'asking': None, 'reason': sentence, 'core': core}
        self.lookup_thread(lambda: self.locate_missing(state), state)

    def op_lookup_answer(self, folder=None, skip=False):
        """The answer to lookup_ask: a folder to search, or (skip) the console's games left out; neither cancels."""
        state = self.lookup
        if state is None or state['asking'] is None:
            return {}
        system, state['asking'] = state['asking'], None
        if skip:
            state['asked'][system] = 2
            self.lookup_thread(lambda: self.locate_missing(state), state)
            return {}
        cancel = self.lookup_cancel
        if not folder:
            cancel.set()
            self.end_lookup(False, state)
            return {}
        state['asked'][system] = state['asked'].get(system, 0) + 1
        games = [game for game, source in state['pairs'] if source is None and game.system == system]

        def worker():
            from .rom_sources import RomSources
            try:
                found = RomSources().resolve(games, {'rom_paths': {system: str(folder)}}, cancel=cancel)
            except Exception:
                found = [(game, None) for game in games]
            sources = {id(game): source for game, source in found if source is not None}
            state['pairs'] = [(game, sources.get(id(game), source)) for game, source in state['pairs']]
            if sources:
                paths = dict(self.saved.get('rom_paths') or {})
                paths[system] = str(folder)
                self.set_preferences({'rom_paths': paths})
            self.log_tr('rom_folder_found', console=get_profile(system).name, found=len(sources), total=len(found),
                             folder=str(folder))
            self.locate_missing(state)
        self.lookup_thread(worker, state)
        return {}

    def op_lookup_cancel(self):
        state = self.lookup
        if state is not None:
            self.lookup_cancel.set()
            self.end_lookup(False, state)
        return {}

    def begin_reconvert(self, chosen, level=None, asked=None, core=None):
        """Reconvert (game, source) pairs: one task per game on the line; a new line when none runs. False when nothing
        was handed (the line was closing, or Options removes folders: kept for the end of that; stopped, or the window closed: refused).
        `asked`: the copies the card showed (player_copies.Asked), emptied by whoever keeps them. `core`: « Reconvert with… »."""
        with LINE_LOCK:
            return not getattr(self, 'closing', False) and self._begin_reconvert(chosen, level, asked or Asked(), core)

    def defer_reconvert(self, chosen, level, asked, core):
        kept = Asked()
        kept.take(asked)
        self.deferred_reconversions.append((chosen, level, kept, core))
        return False

    def _begin_reconvert(self, chosen, level, asked, core):
        """begin_reconvert, LINE_LOCK held."""
        if self.cleaning:                   # a lookup that ends then: no line converts over the folders being removed
            return self.defer_reconvert(chosen, level, asked, core)
        from .ui_bridge import conversion_preferences
        preferences = conversion_preferences(self.saved)
        options, use_shared, per_console = reconvert_options(preferences, level)
        line = self.line
        if line is not None and not self.joinable():
            if self.cancel.is_set():
                self.log_tr('queue_closed')
                return False
            return self.defer_reconvert(chosen, level, asked, core)
        if line is not None:
            side = line.reconvert_side or ReconvertSide(self, line)

            def taken():
                line.reconvert_side = side
                side.copies.take(asked)
            if not line.add_tasks(side.tasks(chosen, options, line.jobs, line.per_console, use_shared, core), taken):
                return self.defer_reconvert(chosen, level, asked, core)
            self.log_tr('queue_joined', count=len(chosen))
            self.counts()
            return True
        jobs = core_budget.resolve_conversions(preferences.get('jobs', 0))
        line = self.open_line(jobs, per_console)
        try:
            side = line.reconvert_side = ReconvertSide(self, line)
            line.add_tasks(side.tasks(chosen, options, line.jobs, line.per_console, use_shared, core))
            self.start_line(line)
            side.copies.take(asked)          # its thread waits for LINE_LOCK before it runs anything
        except BaseException:
            self.close_line()               # nothing of it runs: tasks start from the line's own thread
            raise
        self.counts()
        return True

    # --- the box-art window -----------------------------------------------------------------------------------------------
    def covers_event(self):
        """The box-art window's rows as they are now (`covers`); none when it is closed."""
        entries = self.cover_list.entries
        rows = []
        for key in self.cover_shown:
            request = entries.get(key)
            if request is None:
                continue
            picture = request.payload if request.payload is not None else request.current
            game = request.game
            identity = getattr(game, 'identity', None) or getattr(game, 'sha256', '')
            try:
                console = get_profile(game.system).name
            except (KeyError, ValueError, TypeError):
                console = game.system or ''
            rows.append({'key': request_key(key), 'title': game.title, 'console': console, 'kind': request.kind,
                         'state': request.state, 'message': log_text(request.message, self.language) if request.message else request.message, 'current': request.current is not None,
                         'thumb': thumbnail(picture), 'can_title': bool(game.system and identity)})
        self.channel.event('covers', rows=rows, busy=self.line is not None)

    def show_cover_rows(self, requests):
        for request in requests:
            if request is not None and request.key not in self.cover_shown:
                self.cover_shown.append(request.key)
        self.covers_event()

    def cover_request(self, key):
        system, _, rest = str(key).partition('/')
        return self.cover_list.entries.get((system, rest))

    def op_covers_open(self, keys, kind='card'):
        """« Choose box art… »: the queue's rows (`kind` queue) or Compiled Games' games (card) in the box-art window."""
        with self.cover_lock:
            requests = []
            if kind == 'queue':
                for row in keys:
                    item = self.items.get(row)
                    if item is None:
                        continue
                    current = image_bytes(item.cover) if item.cover else None
                    requests.append(self.cover_list.add(item, item.path, row, kind='queue', current=current))
            else:
                for game in self.chosen_games(keys):
                    source = Path(game.source) if game.source else None
                    if source is None or not source.exists():
                        source = next((item.path for item in self.items.values()
                                       if item.system == game.system and item.sha256 == game.identity
                                       and item.path.exists()), None)
                    requests.append(self.cover_list.add(game, source, kind='card', current=saved_card_cover(game)))
            self.show_cover_rows(requests)
        return {}

    def check_missing_cover(self, row, result):
        """A game of a batch that ended without box art joins the window (gui_covers.check_missing_cover); never raises."""
        from .cover_requests import EXPORTED
        if result.get('status') not in EXPORTED or not result.get('report') or not result.get('executable'):
            return
        try:
            from .compiled_games import game_from_report, read_json
            report = Path(result['report'])
            if not box_art_missing(read_json(report)):
                return
            game = game_from_report(report, Path(result['executable']).parent, source=result.get('rom', ''))
        except (OSError, ValueError, TypeError, KeyError):
            return
        with self.cover_lock:
            request = self.cover_list.add(game, Path(result.get('rom', '')), row)
            if request is None or request.kind != 'missing':
                return
            self.log_tr('cover_ask_listed', title=game.title)
            self.show_cover_rows([request])

    def op_cover_give(self, key, path):
        """An image for one game of the window (chosen or dropped): a queue row takes it as its chosen box art, an exported
        game keeps it as its own cover and gets it applied once nothing else runs."""
        with self.cover_lock:
            request = self.cover_request(key)
            if request is None or request.state == 'applying':
                return {}
            if (request.kind == 'queue' and self.line is not None and request.row in self.active
                    and request.row not in self.results):
                self.cover_list.refuse(request.key, 'cover_pick_busy')
                self.covers_event()
                return {}
            try:
                payload = read_cover(Path(path))
                cover = Path(path)
                if request.kind != 'queue':
                    from .game_details import Cards
                    cover = Cards().set_cover(request.game, payload, override=True)
            except CoverRefused as refused:
                self.cover_list.refuse(request.key, refused.key)
                self.covers_event()
                return {}
            except (OSError, ValueError) as error:
                request.state = 'failed'
                self.cover_list.refuse(request.key, str(error))
                self.covers_event()
                return {}
            self.cover_list.give(request.key, payload)
            item = self.items.get(request.row) if request.row else None
            row = None
            if item is not None and (request.kind == 'queue' or (item.system, item.sha256) == request.key):
                item.cover, row = cover, request.row
            self.log_tr('cover_ask_given', title=request.game.title, name=Path(path).name)
            self.covers_event()
        if request.kind != 'queue':
            self.channel.event('cover_applied', system=request.game.system, identity=request.game.identity,
                               cover=thumbnail(payload), phase='ready')
        self.apply_dropped_covers()
        return {'row': row}

    def op_cover_title(self, key, typed):
        """The box searched by the title the player typed (game_details.Cards.online_cover), given like a chosen file."""
        from types import SimpleNamespace
        from .cover_requests import clean_typed
        request = self.cover_request(key)
        typed = clean_typed(typed)
        if request is None or request.state == 'applying' or not typed:
            return {}
        game = request.game
        identity = getattr(game, 'identity', None) or game.sha256
        asked = SimpleNamespace(system=game.system, identity=identity, title=game.title, report='')

        def work():
            from .game_details import Cards
            error = ''
            try:
                Cards().online_cover(asked, typed)
            except Exception as exc:
                error = str(exc) or type(exc).__name__
            found = None if error else Cards().override(asked)
            if found is None:
                with self.cover_lock:
                    request.state = 'failed'
                    self.cover_list.refuse(request.key, error or 'No front cover found')
                    self.covers_event()
                return
            self.op_cover_give(key, str(found))
        threading.Thread(target=work, daemon=True, name='cover-title-search').start()
        return {}

    def op_cover_skip(self, key):
        with self.cover_lock:
            request = self.cover_request(key)
            if request is not None:
                self.cover_list.skip(request.key)
                self.covers_event()
        return {}

    def op_covers_close(self):
        """The window closes: the games without box art still waiting are skipped (and the later ones of this batch)."""
        with self.cover_lock:
            waiting = [request for request in self.cover_list.open() if request.kind == 'missing']
            if waiting:
                self.log_tr('cover_ask_closed', count=len(waiting))
            self.cover_list.close()
            self.cover_shown = []
        return {}

    def op_cover_never(self):
        """« Don't ask again »: the option is turned off and saved, the window closes."""
        self.set_preferences({'ask_missing_cover': False})
        self.log_tr('cover_ask_never_log')
        return self.op_covers_close()

    def apply_dropped_covers(self):
        """The images given to exported games reach their executables once no line runs (gui_covers.apply_dropped_covers)."""
        with self.cover_lock:
            if not any(request.state == 'ready' and request.kind != 'queue' for request in self.cover_list.entries.values()):
                return
            if self.line is not None or self.cleaning:
                if self.cover_retry is None:
                    def again():
                        self.cover_retry = None
                        self.apply_dropped_covers()
                    self.cover_retry = threading.Timer(APPLY_RETRY, again)
                    self.cover_retry.daemon = True
                    self.cover_retry.start()
                self.covers_event()
                return
            ready = self.cover_list.take_ready()
            self.covers_event()
        self.log_tr('cover_ask_applying_log', count=len(ready))
        jobs = []
        for request in ready:
            payload = request.payload
            if payload is None:
                from .game_details import Cards
                chosen = Cards().override(request.game)
                payload = chosen.read_bytes() if chosen else None
            jobs.append((request.game, payload))

        def each(outcome):
            game = outcome.game
            with self.cover_lock:
                self.cover_list.finished((game.system, game.identity), outcome.applied,
                                         '' if outcome.applied else self.cover_apply_reason(outcome))
                self.covers_event()
        self.start_cover_apply(jobs, each)

    def op_covers_apply(self, keys, go=False):
        """« Apply the front-end covers to the games »: the sentence of the plan; with `go`, the work starts."""
        plan = self.cover_apply_plan(self.chosen_games(keys))
        text = self.tr('cover_apply_question', count=len(plan['ready']), without=len(plan['without']),
                       busy=len(plan['busy']), same=len(plan['same']))
        if go and plan['ready']:
            self.start_cover_apply(plan['ready'])
        text_log = self.tr_en('cover_apply_question', count=len(plan['ready']), without=len(plan['without']),
                              busy=len(plan['busy']), same=len(plan['same']))
        return {'text': text, 'text_log': text_log, 'ready': len(plan['ready'])}

    @background
    def op_cover_remove(self, keys):
        """« Remove the box art »: the machine's icon stands for these games at once, in the window and, as soon as nothing
        uses them, in their executables (cover_apply: the previous file is kept for the undo). No search brings the old one
        back by itself."""
        from .game_details import Cards
        cards, games = Cards(), self.chosen_games(keys)
        for game in games:
            cards.remove_cover(game)
        self.take_back_pictures([game.executable for game in games])
        with self.cover_lock:
            for game in games:          # an image given to it and still waiting for a line to end is not applied after all
                request = self.cover_list.entries.get((game.system, game.identity))
                if request is not None and request.state == 'ready':
                    self.cover_list.skip(request.key)
        plan = self.cover_apply_plan(games)
        for game in plan['busy']:
            self.log_tr('cover_apply_left', title=game.title, reason=self.tr_en('cover_apply_busy'))
        if plan['ready']:
            self.start_cover_apply(plan['ready'])
        return {'removed': len(games)}

    def op_cover_undo(self, key):
        self.undo_applied_cover(self.game(key))
        return {}

    def game_message(self, kind, rest):
        """The messages of a reconversion and of the box art (Messages.put): events of the window, or the cover's next step."""
        if kind == 'reconverted':
            system, identity, status, message = rest
            self.channel.event('reconverted', system=system, identity=identity, status=status, message=message)
            self.mp_conversion_ended(system, identity, status)
            with self.cover_lock:
                request = self.cover_list.finished((system, identity), status in ('success', 'current'), message)
                if request is not None:
                    applied = request.state == 'applied'
                    self.log_tr('cover_ask_applied_log' if applied else 'cover_ask_failed_log',
                                     title=request.game.title, error=message)
                    self.covers_event()
        elif kind == 'covers_writing':
            self.channel.event('covers_writing', done=rest[0], total=rest[1])
        elif kind == 'collection_changed':
            self.channel.event('games_changed')
        elif kind == 'cover_applied':
            game = rest[0]
            if hasattr(game, 'identity'):
                self.channel.event('cover_applied', system=game.system, identity=game.identity, cover=None, phase='done')
        elif kind == 'cover_missing':
            pass        # the bridge lists those games itself (check_missing_cover)

