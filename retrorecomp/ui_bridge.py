"""The services the Rust interface (gui/) asks of the converter, over the bridge: newline-separated JSON on the standard
input and output of `RetroRecomp.py bridge`. No interface here: the window, its state, its words and its drawings live in
Rust; this process reads the preferences, identifies ROMs, runs and stops conversions and opens folders, with the same code
as the Tk window (queue_import, conversion_run, shared_run, live_queue).

Each request is {"id": n, "op": name, ...}; its answer is {"re": n, ...} ({"re": n, "error": text} when it failed). Requests
are taken in order; one that waits for the network (`background`, ui_bridge_online.py) answers from a worker when it ends, so
answers may come out of order. What the converter says on its own (a log line, a game that starts or ends, the end of a run) is {"ev": name, ...}. Protocol version:
PROTOCOL, given by `hello`; the window refuses another."""
from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import types

from . import android_app, android_build, core_budget, data_places, folder_icons, run_priority, version_text
from .batch import BatchItem
from .conversion_run import BatchSide, RunHost, check_firmware
from .cover_requests import COVER_EXTENSIONS
from .gui_common import (CUSTOM_THEME_START, DEFAULT_THEME, LOCAL_PLATFORM, PLATFORMS, PROFILES, SENDING_AVAILABLE, corner_strength,
                         custom_theme, random_theme, reset_look, run_options, window_style)
from .game_logs import record_failure, start_bridge_log
from .i18n import STRINGS, catalog, english_of, game_boy_validation_default, log_back, log_text, tr
from .languages import LANGUAGE_NAMES, LANGUAGES, language_code
from .packing import compression_from_preferences, set_compression
from .paths import (
    ROOT, ASSETS, _PREFERENCES_LOCK, PreferencesUnreadable, console_options, data_directory, export_directory, feedback_search_paths, load_preferences,
    pad_light_choice,
    preferences_file, preferred_games_root, preferences_set, read_preferences, selected_bios_path, update_preferences,
)
from .platforms import open_local
from .queue_import import (
    conversion_log, expand_paths, known_exports, prepare_cached, prepare_path, prepared_rows, queue_key, readable_title, rom_patterns,
)
from .shared_run import SharedBaseRun
from .ui_bridge_extras import ExtrasServices
from .ui_bridge_front_end import FrontEndServices
from .ui_bridge_games import LINE_LOCK, GamesServices, background
from .ui_bridge_multiplayer import MultiplayerServices
from .ui_bridge_nearby import NearbyServices
from .ui_bridge_phone import PhoneServices
from .ui_bridge_programs import ProgramServices
from .ui_bridge_online import OnlineServices
from .ui_bridge_options import OptionsServices
from .ui_bridge_roms import RomFolderServices
from .ui_bridge_bios import BiosServices
from .ui_bridge_copies import CopiesServices
from .ui_bridge_setup import SetupServices
from .ui_bridge_earlier import EarlierServices

PROTOCOL = 1
# What the window draws with at its next start, before this process has answered (gui/src/local.rs): the last hello, kept in
# the data folder. A cache: the hello that follows replaces it, so nothing here is ever the only copy of anything.
START_FILE = 'window-start.json'
# The list's usual share over the log (gui/src/grip.rs LOG_USUAL, the same number): the log about a quarter of the window's
# split, as a first start and the header's wordmark show it.
LOG_USUAL = 0.735
# Hello fields that hold for one start only, never kept.
START_SKIPPED = ('another', 'update_error', 'setup')
# Fields of a BatchItem the window shows or sends back.
SCAN_SAVE_EVERY = 10.0                  # seconds between two saves of the queue while a scan runs
ITEM_FIELDS = ('title', 'system', 'size', 'error', 'refusal', 'video_hint', 'standard_override', 'variant', 'skipped',
               'unknown', 'sha256')


def _plain(value):
    """What json cannot write as it is: paths and sets as text and lists, anything else by its text."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    return str(value)


# The discs of a scan read side by side (a player's 213 Mega-CD discs, 15 December 2026): each is read whole for its identity, mostly
# waiting for the disk or the network. Other files stay one at a time, as their readers were written for.
DISC_SUFFIXES = ('.chd', '.cue', '.iso', '.pbp', '.ccd', '.m3u')
DISCS_AT_ONCE = 4


def read_ahead(files, prepare, skipped, cancel):
    """(path, its future or None) for each file in order; the discs' futures run DISCS_AT_ONCE at a time, ahead of the one asked.
    A scan that stops early (it closes this generator) leaves none queued: only the discs being read are waited for."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=DISCS_AT_ONCE, thread_name_prefix='retro-recomp-scan-disc') as pool:
        futures = {}

        def start(index):
            path = files[index]
            if index not in futures and path.suffix.lower() in DISC_SUFFIXES and not skipped(path):
                futures[index] = pool.submit(prepare, path)
        try:
            for index, path in enumerate(files):
                for later in range(index, min(len(files), index + 2 * DISCS_AT_ONCE)):
                    if cancel.is_set():
                        break
                    start(later)
                yield path, futures.get(index)
                futures.pop(index, None)
        finally:
            for future in futures.values():
                future.cancel()


def columns(value) -> dict | list:
    """A list's columns as the window saved them (gui/src/columns.rs), by name: {'widths': {name: width}, 'hidden': [name]}; or the
    list of widths of 1.15.6 and before, which the window carries over. What is neither is left out."""
    width = lambda number: type(number) in (int, float) and 0 < number < 5000
    if isinstance(value, dict):
        widths, hidden = value.get('widths'), value.get('hidden')
        return {'widths': {name: float(number) for name, number in widths.items() if width(number)} if isinstance(widths, dict) else {},
                'hidden': [name for name in hidden if isinstance(name, str)] if isinstance(hidden, list) else []}
    return [float(number) for number in value[:12] if width(number)] if isinstance(value, list) else []


def interface_strings(language: str) -> dict:
    """Every string of the interface in `language`, as templates ({name} fields left for the window to fill), English where
    the language's catalog has no entry (i18n.tr's own rule)."""
    language = language_code(language)
    if language in ('en', 'fr'):
        return {key: texts[language == 'fr'] for key, texts in STRINGS.items()}
    ui = catalog(language).get('ui', {})
    return {key: ui.get(key, texts[0]) for key, texts in STRINGS.items()}


def log_strings(language: str) -> dict:
    """The English templates the window writes the log with (the log is English in every language): empty when the interface is in
    English already, whose own strings are then the log's."""
    return {} if language_code(language) == 'en' else interface_strings('en')


def conversion_preferences(saved: dict) -> dict:
    """The window's preferences (gui_conversion.preferences) from the saved ones, each read with the window's default: what a
    run converts with. Unknown keys are kept, so a save never loses what another version wrote."""
    from . import machine_cores, object_store
    from .queue_state import normalize_console_jobs
    from .scan_levels import normalize as normalize_scan
    saved = machine_cores.usable(saved)          # a saved core that is gone: the primary, never a refused run
    output, custom = preferred_games_root(saved)
    jobs = saved.get('jobs', 0)
    values = dict(saved)
    values.update(
        output=str(output), custom_output=custom, coverage_default_revision=2, gb_validation_default_revision=1,
        backend=machine_cores.former_backend(saved),
        gb_deep_validation=game_boy_validation_default(saved),
        console_scan=_scan_entries(normalize_scan(saved.get('console_scan'))),
        passes=saved.get('passes', 3) if isinstance(saved.get('passes', 3), int) else 3,
        frames=saved.get('frames', 3600) if isinstance(saved.get('frames', 3600), int) else 3600,
        jobs=min(jobs, core_budget.max_conversions()) if isinstance(jobs, int) and jobs >= 0 else 0,
        console_jobs=normalize_console_jobs(saved.get('console_jobs')),
        use_cover=bool(saved.get('use_cover', True)), online_cover=bool(saved.get('online_cover', True)),
        icon_tags=bool(saved.get('icon_tags', True)), ask_missing_cover=saved.get('ask_missing_cover', True) is not False,
        machine_icon_always=saved.get('machine_icon_always') is True,
        use_shared_base=saved.get('use_shared_base', True) is not False,
        send_after_batch=saved.get('send_after_batch', True) is not False,
        compress_games=compression_from_preferences(saved),
        low_priority_conversions=saved.get('low_priority_conversions') is True,
        object_store=saved.get(object_store.PREFERENCE_ENABLED, True) is not False,
        object_store_gb=object_store.settings(saved)['gb'],
        overwrite=bool(saved.get('overwrite', True)), force=False, pad_light=pad_light_choice(saved),
        feedback_paths={key: str(value) for key, value in feedback_search_paths(saved).items()},
    )
    for _, key in console_options('path'):
        resolved = selected_bios_path(saved.get(key.name)) if saved.get(key.name) else None
        values[key.name] = str(resolved) if resolved else ''
    for _, key in console_options('choice'):
        values[key.name] = saved.get(key.name, key.default)
    for _, key in console_options('flag'):
        if key.label and key.name != 'gb_deep_validation':
            values[key.name] = bool(saved.get(key.name, key.default))
    return values


class Channel:
    """The bridge's two streams: answers and events written whole, one line each, under a lock (workers write too)."""

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.lock = threading.Lock()

    def send(self, message: dict) -> None:
        # backslashreplace: a Linux file name that is not UTF-8 goes as JSON's own \udcXX escape
        line = json.dumps(message, ensure_ascii=False, separators=(',', ':'), default=_plain).encode('utf-8', 'backslashreplace') + b'\n'
        with self.lock:
            try:
                self.writer.write(line)
                self.writer.flush()
            except (OSError, ValueError):
                pass                    # the window went away: the bridge ends when its input closes

    def event(self, event: str, /, **values) -> None:
        self.send({'ev': event, **values})

    def requests(self):
        for line in self.reader:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict):
                yield message


def told(result, language: str):
    """A game's result as the window gets it: its `message` in the player's language, and in English for the log (`message_log`). The
    bridge keeps the result itself, with the words the conversion used."""
    message = result.get('message') if isinstance(result, dict) else None
    if not message:
        return result
    return {**result, 'message': log_text(message, language), 'message_log': log_text(log_back(message, language), 'en')}


class Messages:
    """What the run's code puts in the window's message queue (`messages.put`), sent at once as events. The rows of a run are
    known to the line by their number in it (`active`); the window knows them by their key."""

    step = None     # the preparation step that runs: (stage, started, done, total)

    def __init__(self, bridge):
        self.bridge = bridge

    def preparation(self, stage, done, total):
        """Where a preparation stands (shared_run.preparation_progress; stage None: over): the window shows it in its status
        line, and the log gets the size of a base update as it starts and each step that took PREP_LOGGED or more."""
        from . import shared_batch
        bridge, now = self.bridge, time.monotonic()
        if self.step is not None and self.step[0] != stage:
            name, started, step_done, step_total = self.step
            self.step = None
            if now - started >= bridge.PREP_LOGGED:
                # a step of the base's update ends with its own last count: one that failed says how far it went
                reached = step_done if name in shared_batch.BASE_STEPS else step_total
                figures = shared_batch.step_figures(name, reached, step_total, bridge.tr_en)
                bridge.log_tr('prep_took', step=bridge.tr_en('prep_' + name, **figures), seconds=round(now - started))
        figures, counts = {}, {}
        if stage == 'base_plan':
            bridge.log(shared_batch.plan_line(done, total, bridge.tr_en))
            counts = {'done': 0, 'total': total['bytes']}           # the toolbar's strip: what it downloads
        elif stage == 'base_done':
            figures = {'version': done, 'size': shared_batch.byte_size(total, bridge.tr)}
        elif stage is not None:
            figures = shared_batch.step_figures(stage, done, total, bridge.tr)
            if stage in bridge.PREP_STEPS:
                self.step = (stage, self.step[1] if self.step else now, done, total)
        if stage in shared_batch.BASE_STEPS and isinstance(done, int) and isinstance(total, int):
            counts = {'done': done, 'total': total}                 # the strip's bar: the raw figures
        bridge.channel.event('prep', stage=stage, figures=figures, **counts)

    def put(self, message):
        kind, rest = message[0], message[1:]
        bridge = self.bridge
        if kind == 'log':
            bridge.log(rest[0])
        elif kind in ('start', 'result'):
            index, value = rest
            key = bridge.active[index] if index < len(bridge.active) else None
            if key is None:
                return
            if kind == 'start':
                bridge.running.add(key)
                bridge.job_started[key] = time.monotonic()
                bridge.channel.event('job_start', key=key)
            else:
                bridge.running.discard(key)
                bridge.finished += 1
                bridge.results[key] = value
                bridge.channel.event('job_result', key=key, result=told(value, bridge.language))
                if (item := bridge.items.get(key)) is not None:
                    bridge.mp_conversion_ended(item.system, item.sha256, value.get('status'))
            bridge.counts()
        elif kind == 'prep_progress':
            self.preparation(*rest)
        elif kind == 'notice':
            bridge.channel.event('notice', text=rest[0])
        elif kind == 'queue_changed':
            bridge.counts()
        else:
            bridge.game_message(kind, rest)


def first_language_here() -> str | None:
    from . import first_start
    return first_start.first_language() if first_start.installation_only() else None


def reset_look_once() -> dict:
    """The preferences, with the window's look reset once (gui_common.reset_look) when it is due. Nothing is written when the file
    is there but cannot be read now (locked by an antivirus, half written, not JSON): load_preferences gives {} then, and writing
    the look over it would lose every other preference (save_preferences refuses it too; the hello tells the player). A file that
    cannot be written (a read-only data folder) leaves the reset for the next start: the window starts all the same."""
    try:
        update_preferences(reset_look)
    except OSError:
        pass
    return load_preferences()


class QueueScan:
    """One scan of the queue (Bridge.op_scan), run in its worker: the files walked (`files`), each read or restored (`read`), its
    new rows added (`add`) and sent to the window (`send`), the queue saved."""

    def __init__(self, bridge, paths, mode):
        from .report_folders import Listing
        self.bridge, self.mode = bridge, mode
        self.paths = [Path(path) for path in paths]
        self.output = Path(conversion_preferences(bridge.saved)['output']).expanduser()
        items = list(bridge.items.values())
        self.known = {item.path for item in items}
        self.queued = {queue_key(item) for item in items}
        self.several = {item.path for item in items if item.variant}
        self.exports = known_exports(getattr(bridge, 'compiled_inventory', None))   # the library index, once per scan
        self.listing = Listing()                # each machine's report folders, listed once per scan
        # the files of the queue saved at the last close (F-V12) are read as they were queued, with the console each row had
        self.restored = [path for path in self.paths if bridge.restoring(path) is not None]
        # the ROMS folder the start loads (op_start_roms): walked as a folder dropped is, its converted games left out
        self.start_folder = bridge.start_folder if bridge.start_folder in self.paths else None
        if self.start_folder is not None:
            bridge.start_folder = None
        self.epoch = getattr(bridge, 'queue_epoch', 0)
        self.pending = bridge.__dict__.setdefault('scan_pending', {})
        self.mine = set()                       # the places this scan put in `pending`
        self.again, self.logs, self.refused = [], [], set()
        self.added, self.looked, self.began = 0, 0, time.monotonic()          # said in the log at the end
        self.batch, self.last_sent, self.last_saved = [], time.monotonic(), time.monotonic()

    @staticmethod
    def place(path) -> str:
        return os.path.normcase(os.path.abspath(path))

    def current(self) -> bool:
        """The queue was not cleared since this scan began."""
        return self.epoch == getattr(self.bridge, 'queue_epoch', 0)

    def stopped(self) -> bool:
        return self.bridge.scan_cancel.is_set() or not self.current()

    def skipped(self, path) -> bool:
        """A file already in the queue as one game: not read again."""
        resolved = path.resolve()
        return resolved in self.known and resolved not in self.several

    def run(self):
        from .core import outside_conversions
        bridge = self.bridge
        try:
            with outside_conversions():
                files, suspects = self.files()
                if files:
                    self.progress(len(files), 0, len(files))        # how many there are, before the first (a disc) is read
                for done, (path, ahead) in enumerate(read_ahead(files, self.read, self.skipped, bridge.scan_cancel), 1):
                    if self.stopped():
                        break
                    try:
                        if self.skipped(path):
                            self.again.append(str(path.resolve()))
                        else:
                            prepared = ahead.result() if ahead is not None else self.read(path)
                            if self.stopped():
                                break
                            if not self.lost(path, prepared):
                                self.add(path, prepared)
                    except OSError:
                        pass                    # gone or unreadable since the walk: no row
                    finally:
                        with QUEUE_LOCK:
                            self.pending.pop(self.place(path), None)
                    self.looked = done
                    self.send(done == len(files))
                    self.progress(len(files), done, len(files))
                self.logs.extend(bridge.tr_en(note, folder=name) for note, name, roms in suspects
                                 if all(Path(rom) in self.refused for rom in roms))
        except Exception as exc:        # the window says what stopped the scan: the worker never ends in silence
            self.logs.append(f'{type(exc).__name__}: {exc}')
        self.end()

    def files(self):
        """(the files to read, the saved queue's first; the folders where a machine that takes folders recognised nothing). Each
        new file waits in `pending`: a window closed now keeps it in the saved queue."""
        bridge, restored, suspects = self.bridge, set(self.restored), []
        files, self.logs = self.walk([path for path in self.paths if path not in restored and path != self.start_folder], suspects)
        if self.start_folder is not None:
            found, lines = self.walk([self.start_folder], suspects)
            files.extend(self.not_converted(found))
            empty = bridge.tr_en('import_folder_empty', folder=self.start_folder.name)      # nobody asked for it at each start
            self.logs.extend(line for line in lines if line != empty)
        files = self.restored + files
        with QUEUE_LOCK:
            for path in files if self.current() else ():
                place = self.place(path)
                if place not in (getattr(bridge, 'restore_choices', None) or {}):
                    self.mine.add(place)
                    self.pending.setdefault(place, {'path': os.path.abspath(path), 'variant': '', 'system': '',
                                                    'video': None, 'cover': None})
        self.last_sent = time.monotonic()
        return files, suspects

    def walk(self, paths, suspects):
        bridge = self.bridge
        return expand_paths(paths, bridge.tr_en, lambda count: self.progress(count, 0, 0), bridge.scan_cancel,
                            lambda key: bridge.log_tr(key), suspects)

    def not_converted(self, found):
        """The files of the start's ROMS folder still to queue: not those of the saved queue, nor a game already converted (the
        collection names it as the source of an executable still there), which the import replayed at each start (F-V5, 16 December
        2026); one line says how many."""
        saved, converted = {self.place(path) for path in self.restored}, self.bridge.converted_sources()
        files = [path for path in found if self.place(path) not in saved]
        # a source is written resolved (batch.py): a folder reached through a link or a mapped drive is the same one
        kept = [path for path in files
                if not converted or not converted & {self.place(path), os.path.normcase(os.path.realpath(path))}]
        if len(kept) < len(files):
            self.logs.append(self.bridge.tr_en('start_roms_converted', count=len(files) - len(kept)))
        return kept

    def progress(self, found, done, total):
        self.bridge.channel.event('scan_progress', found=found, done=done, total=total, epoch=self.epoch)

    def lost(self, path, prepared) -> bool:
        """A file of the saved queue whose drive stopped answering while it was read: its rows wait in the saved queue, with their
        choices, instead of becoming one row in error."""
        if not prepared['item'].error or self.bridge.restoring(path) is None:
            return False
        try:
            os.stat(path)
            return False
        except OSError:
            return True

    def read(self, path):
        """One file identified, or restored from the saved queue when its size and time are those saved (no read, no hash);
        each game keeps the file's size and time as taken before the reading, for the next save."""
        bridge = self.bridge
        with QUEUE_LOCK:
            stat = (getattr(bridge, 'restore_stats', None) or {}).get(os.path.normcase(str(path)))
        if stat is None:
            try:
                info = os.stat(path)
                stat = (info.st_size, info.st_mtime_ns)
            except OSError:
                stat = None
        saved = bridge.cached_reading(path, stat)
        if saved is not None:
            prepared = prepare_cached(saved, self.output, readable_title, self.exports, self.listing)
        else:
            rows = bridge.restoring(path) or {}
            mode = next((row['system'] for row in rows.values() if row['system']), self.mode)
            prepared = prepare_path(path, mode, self.output, readable_title, self.exports, self.listing)
        if stat is not None:
            for game in [prepared, *prepared.get('also', ())]:
                game['item'].file_stat = stat
        return prepared

    def add(self, path, prepared):
        """The rows of one file just read that the queue does not hold yet; a file that gives none is named in `again`."""
        bridge = self.bridge
        if prepared['status'] in ('unrecognized', 'invalid'):
            self.refused.add(path)
        self.known.add(prepared['item'].path)
        with QUEUE_LOCK:
            if not self.current():              # « Clear list » came while the file was read: nothing joins the queue after it
                return
            rows = [row for row in bridge.restored_rows(path, prepared_rows(prepared)) if queue_key(row['item']) not in self.queued]
            for row in rows:
                row['item'].cover = row['item'].cover or bridge.reload_covers.pop(queue_key(row['item']), None)
            self.batch.extend(bridge.row(row) for row in rows)
            self.added += len(rows)
        if not rows:
            self.again.append(str(path.resolve()))

    def send(self, last):
        """The rows read so far, a few times a second and with the last file; the queue saved now and then. They say which queue
        they are of (`epoch`): the window drops those that « Clear list » crossed on their way."""
        if not self.current():
            self.batch = []                     # cleared: the bridge holds none of them any more
        if not self.batch or not (last or time.monotonic() - self.last_sent > 0.08):
            return
        self.bridge.channel.event('rows', rows=self.batch, epoch=self.epoch)
        self.batch, self.last_sent = [], time.monotonic()
        if self.last_sent - self.last_saved > SCAN_SAVE_EVERY:
            self.bridge.save_queue()            # a kill in mid-scan keeps what was read and what waits
            self.last_saved = time.monotonic()

    def end(self):
        bridge = self.bridge
        self.send(True)                         # what a stop or a failure left unsent: the converter holds these rows
        for line in self.logs:
            bridge.log(line)
        if self.looked or self.paths and not self.restored and self.start_folder is None:       # (an empty ROMS folder says nothing at each start)
            from .scan_progress import counted
            bridge.log(f'Conversion list: {counted(self.looked, "file")} looked at, {counted(self.added, "game")} added ({time.monotonic() - self.began:.1f} s).')
        bridge.reload_covers = {}
        if not getattr(bridge, 'closing', False):
            with QUEUE_LOCK:                    # a scan the player stopped leaves the files it did not read out of the queue
                for place in self.mine:
                    self.pending.pop(place, None)
        if self.current():
            bridge.save_queue()
            if self.restored or self.start_folder is not None:
                bridge.tell_waiting()
        bridge.channel.event('scan_done', again=self.again)
        bridge.learn_titles()
        bridge.label_editions()


class EnglishView:
    """A bridge whose `tr` is English: the services' formatting methods (service_problem, span, base_update_line...) run on it by
    `Bridge.en` and write in English, whatever the interface's language. Reads fall to the bridge; the methods run on the view."""
    language = 'en'

    def __init__(self, bridge):
        self.bridge = bridge

    def tr(self, key, **values):
        return tr(key, 'en', **values)

    tr_en = tr

    def __getattr__(self, name):
        value = getattr(self.bridge, name)
        if inspect.ismethod(value) and value.__self__ is self.bridge:
            return types.MethodType(value.__func__, self)
        return value


class Bridge(RunHost, SharedBaseRun, OptionsServices, GamesServices, OnlineServices, FrontEndServices, MultiplayerServices,
             NearbyServices, PhoneServices, ExtrasServices, RomFolderServices, EarlierServices, CopiesServices, BiosServices,
             ProgramServices, SetupServices):
    """The converter's side of the Rust interface: the queue's items by key, the preferences, and the running line."""

    # set in __init__; here too for a bridge a test builds without it (always replaced, never changed in place)
    preferences_pending: dict = {}
    preferences_told = False
    recovered_batch = None
    start_folder: Path | None = None
    queue_taken = False
    queue_told = ''
    waiting_told = 0
    lines_opened = 0                    # the lines so far: the number of the last one, which `counts` and `line_done` say
    tidied = None                       # what this start did in the data folder (serve): said once in the log

    def __init__(self, channel: Channel):
        from .compiled_games import Inventory
        from .queue_state import QueueSaver
        self.channel = channel
        reset_look_once()
        self.saved = folder_icons.settle()  # 1.21: « Folder icons » off once, before anything reads the option
        self.preferences_told = False
        # what the window's own writes left only in memory, the file refusing them: merged into the next save that works
        self.preferences_pending: dict = {}
        # a new player's window opens in the language of the installer, else of the computer (first_start.py)
        self.language = language_code(self.saved.get('language') or self.start_language() or first_language_here())
        self.setup_language = self.language
        self.items: dict[str, BatchItem] = {}
        self.results: dict[str, dict] = {}
        self.next_key = 0
        self.messages = Messages(self)
        self.cancel, self.stop_now, self.stop_update = threading.Event(), threading.Event(), threading.Event()
        self.line = None
        self.active: list[str] = []         # the line's rows by number: their keys
        self.running: set[str] = set()
        self.finished = 0
        self.converting = False
        self.conversion_pause = None
        self.recovered_batch = None         # the unfinished runs this converter holds (queue_state.UnfinishedRuns)
        self.reload_covers: dict = {}       # the box art chosen in the queue, while its rows are read again
        self.restore_choices: dict = {}     # the saved queue's rows (F-V12), by file then game, until the start's scan reads them
        self.restore_stats: dict = {}       # their files' (size, modification time) as the start found them
        self.scan_pending: dict = {}        # the files a running scan has not read yet, as saved rows (a close in mid-scan keeps them)
        self.queue_epoch = 0                # raised by « Clear list »: a scan started before it adds nothing after it
        self.queue_taken = False            # the saved queue was read (take_saved_queue): until then nothing is written over it
        self.queue_told = ''                # why the queue is not kept, as last said
        self.waiting_told = 0               # how many saved rows out of reach were last said
        self.queue_saver = QueueSaver(self.save_queue)
        self.start_folder = None            # the ROMS folder, between the start's answer and its scan (op_start_roms)
        self.compiled_inventory = Inventory()
        self.scan_cancel = threading.Event()
        self.base_notice_given = False
        self.cleaning = False              # Options removes folders: no run starts meanwhile
        self.leftovers_lock = threading.Lock()      # held while the clean-up removes one folder (ui_bridge_options.py)
        self.games_setup()
        self.online_setup()
        self.front_end_setup()
        self.programs_setup()
        self.multiplayer_setup()
        self.extras_setup()
        self.phone_setup()

    # --- what the run's code asks of its host -----------------------------------------------------------------------------
    def tr(self, key, **values):
        return tr(key, self.language, **values)

    def log_lines(self, lines):
        self.channel.event('log', lines=[log_text(line, 'en') if line else line for line in lines])

    def tr_en(self, key, **values):
        """A sentence of the log panel: the log is always in English, whatever the interface language (the owner's rule, 1.20.0)."""
        return tr(key, 'en', **values)

    @property
    def en(self):
        """This bridge seen in English (EnglishView): `self.en.method(...)` runs one of the formatting methods of the services with its
        own `tr` in English, for a sentence that goes to the log. Only for methods that format and change nothing."""
        return EnglishView(self)

    def log_tr(self, key, **values):
        """The one way to say a sentence of the interface in the log: formatted in English, never in the player's language."""
        self.log(self.tr_en(key, **values))

    def log(self, text):
        """A line of the log panel, always English: a French line of the core (batch.py, core.py write French) is turned into English
        here, an English one is left as it is (i18n.log_text)."""
        self.channel.event('log', lines=[log_text(text, 'en')])

    # --- requests ---------------------------------------------------------------------------------------------------------
    def handle(self, request: dict):
        """The answer to a request, or LATER when a `background` operation answers from its worker."""
        op = request.get('op', '')
        method = getattr(self, 'op_' + op, None)
        if method is None:
            raise ValueError(f'unknown request: {op}')
        values = {key: value for key, value in request.items() if key not in ('id', 'op')}
        if not getattr(method, 'background', False):
            return method(**values)
        number = request.get('id')

        def worker():
            try:
                self.channel.send({'re': number, **(method(**values) or {})})
            except Exception as exc:
                self.channel.send({'re': number, **failure_answer(exc, self.language)})
        threading.Thread(target=worker, daemon=True, name='retro-recomp-' + op).start()
        return LATER

    def op_hello(self, protocol=PROTOCOL):
        """What the window needs to open. `another`: a converter of this installation already runs and was asked to come to
        the front (window.claim_instance): this window closes at once."""
        from .window import UPDATE_ERROR_VARIABLE, claim_instance, serve_instance
        from .paths import running_tests
        # a test's bridge never takes (nor asks) the installation's own converter
        if os.environ.get('RETRO_RECOMP_SINGLE_INSTANCE', '1') != '0' and not running_tests():
            server = claim_instance()
            if server is None:
                return {'protocol': PROTOCOL, 'another': True}
            if server:
                self.instance_server = server
                serve_instance(server, lambda: self.channel.event('raise'))
        if self.phone_available():
            android_build.clean()               # this converter is the one that runs: what another left in the middle, before any line opens
        from .console_menu import alphabetical, family, machine_tip, maker, menu_label
        output, _ = preferred_games_root(self.saved)
        from .multiplayer_services import handheld
        from .netplay.lobby_check import session_capable
        from .machine_cores import names as core_names
        from .platforms import target_id
        shown = lambda profile: menu_label(profile, self.language)
        systems = [{'id': profile.id, 'label': shown(profile), 'name': profile.name, 'tip': machine_tip(profile, self.language),
                    'video_modes': list(profile.video_modes),
                    'fallback_display': getattr(profile, 'fallback_display', 'cycles'),
                    'session': session_capable(profile.id), 'bundles': bool(profile.bundle_home), 'memory': memory_layout(profile),
                    'handheld': list(handheld(profile.id)), 'family': family(profile),
                    'maker': maker(profile), 'cores': core_names(profile.id)}
                   for profile in alphabetical(PROFILES, shown)]
        mode = self.saved.get('system_mode', 'auto')
        if mode not in ('auto', *(profile.id for profile in PROFILES)):
            mode = 'auto'
        split = self.saved.get('log_split')
        card, multi = self.saved.get('card_width'), self.saved.get('multi_height')
        bar = self.saved.get('bar_closed')
        answer = {'protocol': PROTOCOL, 'version': version_text(), 'platform': PLATFORMS[LOCAL_PLATFORM],
                'languages': [{'code': code, 'name': name} for code, name in zip(LANGUAGES, LANGUAGE_NAMES)],
                'language': self.language, 'strings': interface_strings(self.language), 'strings_en': log_strings(self.language),
                'systems': systems,
                'system_mode': mode, 'theme': str(self.saved.get('theme') or DEFAULT_THEME), 'output': str(output),
                'theme_random': random_theme(self.saved), 'theme_last': str(self.saved.get('theme_last') or ''),
                'theme_custom': custom_theme(self.saved) or list(CUSTOM_THEME_START),
                'rounded_corners': self.saved.get('rounded_corners') is True, 'corner_strength': corner_strength(self.saved),
                'window_style': window_style(self.saved),
                # the log's times (Options, off by default) and this PC's time zone, which the window has no library for
                'log_timestamps': self.saved.get('log_timestamps') is True, 'utc_offset': time.localtime().tm_gmtoff,
                'show_tips': self.saved.get('show_tips') is not False,         # the tips at the foot of the left panel (Options)
                'log_split': split if isinstance(split, (int, float)) and 0.05 <= split <= 1.0 else LOG_USUAL,
                # a share of 1 is how the first Rust windows kept a folded log
                'log_closed': self.saved.get('log_closed') is True or split == 1,
                'card_width': card if isinstance(card, (int, float)) and 100 <= card <= 4000 else 0,        # 0: the usual width
                'card_closed': self.saved.get('card_closed') is True,
                'bar_closed': bar if isinstance(bar, bool) else None,          # « Moderne »'s side bar; None: never folded nor opened by hand
                'multi_height': multi if isinstance(multi, (int, float)) and 100 <= multi <= 4000 else 0,
                'multi_open': self.saved.get('multi_open') is True,
                'queue_columns': columns(self.saved.get('queue_columns')), 'games_columns': columns(self.saved.get('games_columns')),
                'roms': str(ROOT / 'ROMS'), 'home': str(Path.home()), 'assets': str(ASSETS / 'assets'),
                'rom_patterns': rom_patterns().split(), 'sending_available': SENDING_AVAILABLE, 'phone': self.phone_available(), 'phone_app': android_app.available(), 'phone_app_address': android_app.address() if android_app.available() else '', 'android_systems': list(android_build.MACHINES), 'convert_android': self.saved.get('convert_android') is True,
                'max_jobs': core_budget.max_conversions(), 'target': target_id(), 'boxart': str(ROOT / 'BoxArt'),
                'cover_patterns': ['*' + suffix for suffix in COVER_EXTENSIONS],
                'ready_en': tr('ready', 'en'), 'start_front_end': self.saved.get('start_front_end') is True,
                'start_front_end_fullscreen': self.saved.get('start_front_end_fullscreen') is True,
                'frozen': bool(getattr(sys, 'frozen', False)), 'update_error': os.environ.get(UPDATE_ERROR_VARIABLE, '')}     # the log's welcome is in English in every language (gui_welcome)
        answer['setup'] = self.setup_due()      # before this hello is kept: a kept one says the player had a window
        self.save_start(answer)
        try:
            read_preferences()
        except PreferencesUnreadable as error:
            self.preferences_refused(error)
        self.unavailable_cores_told()
        lines, self.tidied = self.tidied.news(data_directory()) if self.tidied else [], None
        for line in lines:
            self.log(line)
        return answer

    def unavailable_cores_told(self):
        """Tell the player, when the window opens, that a saved core is not there any more (machine_cores.usable): the primary
        converts until the Options page is saved."""
        from .machine_cores import fallbacks
        for core, machines in fallbacks(self.saved).items():
            self.channel.event('notice', text=self.tr('core_unavailable', machines=machines, core=core))

    def save_start(self, values: dict):
        """Keep `values` (a hello) as what the window opens with next time (START_FILE); a failed write only costs that."""
        from .library import atomic_json
        self.start_values = {key: value for key, value in values.items() if key not in START_SKIPPED}
        try:
            path = data_places.file(START_FILE, data_directory())
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(path, self.start_values)
        except OSError:
            pass

    def op_strings(self, language):
        """A new interface language: its strings, kept in the preferences and in each export folder's games."""
        from .batch import system_output
        from .paths import save_game_language
        self.language = language_code(language)
        self.set_preferences({'language': self.language})
        output = Path(conversion_preferences(self.saved)['output']).expanduser()
        for profile in PROFILES:
            folder = system_output(output, profile.id)
            if folder.is_dir():
                try:
                    save_game_language(folder, self.language)
                except OSError:
                    pass
        strings, english = interface_strings(self.language), log_strings(self.language)
        if getattr(self, 'start_values', None):
            self.save_start({**self.start_values, 'language': self.language, 'strings': strings, 'strings_en': english})
        return {'strings': strings, 'strings_en': english}

    def op_preferences(self, values):
        self.set_preferences(values)
        if 'convert_android' in values:
            self.phone_list_chosen(values['convert_android'] is True)
        return {}

    def set_preferences(self, values: dict, wanted=None):
        """The window's preferences changed: merged into the file as it is on disk. When that file cannot be read (save_preferences
        refuses it) or written (a read-only folder, a lock), nothing is written: this run keeps the values, they wait in
        `preferences_pending` for the next save that works (this one or the Options save), and the player is told once. `wanted()`
        False once the file is this writer's: what was asked is no longer wanted (first start's panels), and nothing is kept."""
        pending = {**self.preferences_pending, **values}
        change = preferences_set(pending)       # its paths normalised before the lock

        def write(latest):
            self.setup_seen(latest)
            return change(latest)
        with _PREFERENCES_LOCK:                 # what the run keeps changes with the file, in the same order
            if wanted is not None and not wanted():
                return
            try:
                saved = update_preferences(write)
            except OSError as error:
                self.preferences_pending = pending
                self.saved = {**self.saved, **values}
                self.preferences_refused(error)
                return
            self.saved, self.preferences_pending = saved, {}

    def start_language(self) -> str | None:
        """The language the window last showed (its start file), for a start whose preferences name none: a settings file that
        cannot be read is told in the player's language, not the default one."""
        try:
            language = json.loads(data_places.file(START_FILE, data_directory()).read_text(encoding='utf-8')).get('language')
        except (OSError, ValueError, AttributeError):
            return None
        return language if isinstance(language, str) else None

    def preferences_words(self, error: OSError) -> str:
        """Why the settings were not written: the file cannot be read (left as it is), or it cannot be written."""
        if isinstance(error, PreferencesUnreadable):
            return self.tr('preferences_unreadable', path=str(error.path))
        return self.tr('preferences_unwritable', path=str(preferences_file()))

    def preferences_refused(self, error: OSError):
        """Tell the player, once a run, that the settings file cannot be read and so is left as it is (Arthur, 16 December 2026:
        never drop the settings without a word)."""
        if not self.preferences_told:
            self.preferences_told = True
            self.channel.event('notice', text=self.preferences_words(error))

    def op_open(self, key=None, what=None):
        """Open with the system a row's conversion log (`key`, what=conversion_log) or the games folder (what=output): only
        the converter knows where those are. The window opens the folders it knows itself (local.rs open_folder)."""
        if what == 'conversion_log' and key is not None:
            path = conversion_log(self.results.get(key, {}), self.items.get(key))
        elif what == 'output':
            path = Path(conversion_preferences(self.saved)['output']).expanduser().resolve()
            path.mkdir(parents=True, exist_ok=True)
        else:
            path = None
        if path is None:
            return {'opened': False}
        shown = str(path)
        if os.name == 'nt':
            open_local(path)
        else:           # a log too: open_local starts a file as a program (its module is in every machine's build stamp)
            subprocess.Popen(['xdg-open', shown], start_new_session=True)
        return {'opened': True}

    @background
    def op_start_roms(self):
        """What the window reads at start (after `restore`): the files of the queue as the player left it (F-V12: its rows still there
        and not restored already, each with its choices, `restore_choices`; option `restore_queue_at_start`, on by default), then,
        with the option « Load the ROMS folder at start » (`load_roms_at_start`, on by default) and no unfinished run restored, the
        installation's ROMS folder, which the scan walks as a folder dropped on the window (QueueScan.not_converted). From a worker:
        a share that does not answer takes its time. `epoch`: the queue it is of, for a « Clear list » meanwhile."""
        self.folder_icons_at_start()
        self.move_media_at_start()
        self.leftovers_at_start()
        with QUEUE_LOCK:
            epoch = getattr(self, 'queue_epoch', 0)
            if self.saved.get('restore_queue_at_start', True) is False:
                # nothing saved comes back (the file is rewritten as the queue changes)
                self.restore_choices, self.queue_taken = {}, True
        paths = self.queue_to_restore(epoch)
        folder = ROOT / 'ROMS'
        with QUEUE_LOCK:
            if epoch != getattr(self, 'queue_epoch', 0):
                return {'paths': [], 'epoch': epoch}
            if self.saved.get('load_roms_at_start', True) is not False and self.recovered_batch is None and folder.is_dir():
                self.start_folder = folder
                paths.append(str(folder))
        if not paths:
            self.tell_waiting()                 # else the scan says it, once it knows what it could not read
        return {'paths': paths, 'epoch': epoch}

    def folder_icons_at_start(self) -> None:
        """Once per start, after the window is up (this runs for its first reading): with the option on, the games folder and the
        machine folders that exist get their icons; off, the cleaning 1.21 has still to do is tried. In a worker (folder_icons.py)."""
        if getattr(self, 'folder_icons_started', False):
            return
        self.folder_icons_started = True
        if folder_icons.enabled(self.saved):
            self.start_folder_icons(preferred_games_root(self.saved)[0])
        elif self.saved.get(folder_icons.CLEANUP):
            self.start_folder_icons(None, 'clean')

    def move_media_at_start(self) -> None:
        """Once per start: the covers an older version kept in <games folder>/media move to the program's Artwork
        folder (gamelist_xml.py), in a worker, so that a games folder on a slow or absent disk holds nothing up."""
        if getattr(self, 'media_move_started', False):
            return
        self.media_move_started = True
        from . import gamelist_xml
        roots = dict.fromkeys((preferred_games_root(self.saved)[0], export_directory() / 'Games'))
        inventory = getattr(self, 'compiled_inventory', None)
        folders = []
        if inventory is not None:
            with inventory.lock:
                folders = list(dict.fromkeys(Path(game.executable).parent for game in inventory.games.values()))

        def move():
            run_priority.background_thread()            # every picture is read whole: the window and a game go first
            gamelist_xml.move_old_media(list(roots), folders, say=self.log)
        self.media_move = threading.Thread(target=move, daemon=True, name='retro-recomp-media')
        self.media_move.start()

    # --- the queue kept between starts (F-V12) -------------------------------------------------------------------------------
    def queue_file(self) -> Path:
        from .queue_state import QUEUE_FILE
        return data_places.file(QUEUE_FILE, data_directory())

    def take_saved_queue(self) -> bool:
        """Read the saved queue, once: every row of it that the queue does not hold waits in `restore_choices` (its choices) until its
        file is read back or the player removes it, and every save writes it again meanwhile. False when the file is there and cannot
        be read now: nothing is written over it. A file that cannot be understood is kept under another name."""
        from .queue_state import by_file, read_queue, set_aside
        with QUEUE_LOCK:
            if self.queue_taken:
                return True
            path = self.queue_file()
            try:
                read = read_queue(path)
            except OSError:
                return self.queue_trouble('queue_unreadable', name=path.name)
            if read.damaged:
                name = set_aside(path)
                if not name:
                    return self.queue_trouble('queue_unreadable', name=path.name)
                self.log_tr('queue_set_aside', name=name)
            if read.refused:
                self.log_tr('queue_rows_refused', count=read.refused)
            held = {(os.path.normcase(str(item.path)), item.variant) for item in getattr(self, 'items', {}).values()}
            choices = by_file(read.rows, held)
            for place, games in (getattr(self, 'restore_choices', None) or {}).items():
                choices.setdefault(place, {}).update(games)
            self.restore_choices = choices
            self.queue_taken = True
            return True

    def queue_to_restore(self, epoch=0) -> list[str]:
        """The files of the saved queue whose rows are not in the queue yet (a run restored brings its own), once each, those that can
        be reached now; the others (a NAS offline at start) keep their rows in the saved queue (`tell_waiting`)."""
        from .queue_state import reachable
        self.take_saved_queue()
        with QUEUE_LOCK:
            choices = {place: dict(games) for place, games in (getattr(self, 'restore_choices', None) or {}).items()}
        stats, found = reachable(choices)
        found = self.regrouped(found, stats, epoch)
        with QUEUE_LOCK:
            if epoch != getattr(self, 'queue_epoch', 0):
                return []
            self.restore_stats = stats
        return found

    def regrouped(self, found, stats, epoch=0) -> list[str]:
        """The files of the saved queue with the discs of one game that it kept as separate rows (a queue of 1.15.6, before the
        PlayStation grouped them) as one: their playlist (rom_sources.disk_sets) is read in their place, with the first disc's
        choices (video timing, box art). Every saved file the grouping leaves out (a playlist's member, a disc a player's own M3U of
        the queue keeps) leaves the saved queue with its choices: none waits « out of reach » for ever. Only the files a grouping
        can concern are looked at (a disc named with its number, a playlist); a « Clear list » meanwhile leaves everything as it is."""
        from .rom_sources import disk_kind, disk_sets, playlist_disks, tag_for

        def concerned(path):
            path = Path(path)
            if path.suffix.casefold() == '.m3u':
                return True
            kind = disk_kind(path)
            return bool(kind and tag_for(path, kind))
        place_of = lambda path: os.path.normcase(os.path.abspath(path))
        candidates = [path for path in found if concerned(path)]
        if not candidates:
            return found
        try:
            sets = disk_sets([Path(path) for path in candidates])
        except Exception:                   # the restore never fails for a grouping: the files come back as they were saved
            return found
        places = {place_of(path): path for path in found}
        kept, written = set(), []
        for path in sets.paths:
            place = place_of(path)
            if place in places:
                kept.add(place)
                continue
            members = [disk for disk in playlist_disks(path) if disk in places]
            if members:
                written.append((path, members))
        dropped = {place_of(path) for path in candidates} - kept
        with QUEUE_LOCK:
            if epoch != getattr(self, 'queue_epoch', 0):
                return found
            choices = getattr(self, 'restore_choices', None) or {}
            for path, members in written:
                rows = [row for place in members for row in choices.get(os.path.normcase(places[place]), {}).values()]
                first = next((row for row in rows if row.get('video') or row.get('cover')), rows[0] if rows else None)
                if first is not None:
                    choices[os.path.normcase(str(path))] = {'': {'path': str(path), 'variant': '', 'system': first['system'],
                                                                'video': first['video'], 'cover': first['cover']}}
            for place in dropped:
                choices.pop(os.path.normcase(places[place]), None)
        for place in dropped:
            stats.pop(os.path.normcase(places[place]), None)
        member_of = {place: path for path, members in written for place in members}
        out, emitted = [], set()
        for path in found:
            place = place_of(path)
            if place in member_of:
                playlist = member_of[place]
                if str(playlist) not in emitted:
                    emitted.add(str(playlist))
                    try:
                        info = os.stat(playlist)
                        stats[os.path.normcase(str(playlist))] = (info.st_size, info.st_mtime_ns)
                    except OSError:
                        pass
                    out.append(str(playlist))
            elif place not in dropped:
                out.append(path)
        return out

    def tell_waiting(self):
        """One line for the rows of the saved queue that are not shown, their files out of reach; another only when their number changed."""
        with QUEUE_LOCK:
            count = sum(len(games) for games in (getattr(self, 'restore_choices', None) or {}).values())
        if count and count != self.waiting_told:
            self.log_tr('queue_waiting', count=count)
        self.waiting_told = count

    def queue_trouble(self, key, **values) -> bool:
        """Say why the queue is not kept for the next start, once until a save works again."""
        if self.queue_told != key:
            self.queue_told = key
            self.log_tr(key, **values)
        return False

    def restoring(self, path) -> dict | None:
        """The saved rows of a file the restore reads again, by its game in the file; None for any other file."""
        with QUEUE_LOCK:
            return (getattr(self, 'restore_choices', None) or {}).get(os.path.normcase(str(path)))

    def cached_reading(self, path, stat) -> list | None:
        """The saved rows of a file of the saved queue whose size and modification time are those saved (`stat`) and whose every
        game holds its reading (queue_state `ident`): the file is then restored from them, without being read. None for any other
        file (changed, new, a game without a reading): it is read as a drop is."""
        with QUEUE_LOCK:
            saved = (getattr(self, 'restore_choices', None) or {}).get(os.path.normcase(str(path)))
            rows = list(saved.values()) if saved else []
        if stat is None or not rows or any('ident' not in row or tuple(row['file']) != tuple(stat) for row in rows):
            return None
        return rows

    def restored_rows(self, path, rows) -> list:
        """The rows of a file just read again (`rows`, prepared), as the saved queue had them: the games of the file it held,
        each with its choices (video timing, box art); a game of a file of several the player had removed stays out. A file
        whose games no longer match what was saved (saved as one game, now several, or the reverse) gives all its rows. Its
        saved rows leave `restore_choices`: the queue holds them now."""
        with QUEUE_LOCK:
            saved = (getattr(self, 'restore_choices', None) or {}).pop(os.path.normcase(str(path)), None)
        if saved is None:
            return rows
        kept = [row for row in rows if (row['item'].variant or '') in saved] or rows
        from .systems import get_profile
        for row in kept:
            item = row['item']
            choice = saved.get(item.variant or '') or (next(iter(saved.values())) if len(saved) == 1 else None)
            if choice is None:
                continue
            try:
                modes = get_profile(item.system).video_modes if item.system else ()
            except (KeyError, ValueError):
                modes = ()
            # a row read again for another console (`read_again`): a timing chosen for one machine is not the other's
            if choice['video'] in modes and choice.get('machine', item.system) == item.system:
                item.standard_override = choice['video']
            if choice['cover'] and not item.cover and os.path.isfile(choice['cover']):
                item.cover = Path(choice['cover'])
            if choice.get('replace_earlier') is True:
                item.replace_earlier = True
            item.also_for = tuple(choice.get('also_for') or ())
        return kept

    def forget_restored(self, item):
        """A row the player removed: its saved row, if it still waits, waits no more."""
        with QUEUE_LOCK:
            games = (getattr(self, 'restore_choices', None) or {}).get(os.path.normcase(str(item.path)))
            if games is not None:
                games.pop(item.variant or '', None)
                if not games:
                    self.restore_choices.pop(os.path.normcase(str(item.path)), None)

    def queue_changed(self):
        """The queue, or a row's choice, changed: written soon, off the requests' thread, with what else changes meanwhile."""
        self.queue_saver.changed()

    def save_queue(self):
        """Write the queue as it is now, with the saved rows that still wait (a file not read back yet: a window closed during the
        start's scan, a NAS offline). The scan's worker, the saver's timer and the close all save: one at a time, each with the rows
        as they are when its turn comes, so an older picture of the queue never lands after a newer one. A request never waits for
        the disk: only the rows are taken under its lock."""
        from .queue_state import MAX_QUEUE_ROWS, queue_row, save_queue
        with SAVE_LOCK:
            with QUEUE_LOCK:
                items = getattr(self, 'items', None)
                if items is None or not self.take_saved_queue():
                    return
                items = list(items.values())
                waiting = [(place, variant, row) for place, games in (getattr(self, 'restore_choices', None) or {}).items()
                           for variant, row in games.items()]
                # the files a scan has not read yet (a window closed during a long scan keeps them): no row of theirs yet
                unread = list((getattr(self, 'scan_pending', None) or {}).items())
            rows = [queue_row(item) for item in items]
            held = {(os.path.normcase(row['path']), row['variant']) for row in rows}
            rows.extend(row for place, variant, row in waiting if (place, variant) not in held)
            places = {place for place, _ in held}
            rows.extend(row for place, row in unread if place not in places)
            if not save_queue(self.queue_file(), rows):
                self.queue_trouble('queue_save_failed')
            elif len(rows) > MAX_QUEUE_ROWS:
                self.queue_trouble('queue_too_long', count=MAX_QUEUE_ROWS)
            else:
                self.queue_told = ''

    def converted_sources(self):
        """The source ROMs of the converted games whose executable is still there, as normalised paths (a conversion writes its
        source resolved)."""
        inventory = getattr(self, 'compiled_inventory', None)
        if inventory is None:
            return set()
        with inventory.lock:
            games = list(inventory.games.values())
        from .report_folders import there
        return {os.path.normcase(os.path.abspath(game.source)) for game in there(game for game in games if game.source)}

    def op_open_url(self, which):
        """A page in the web browser: a page of the site (`site:/account`, SITE_PAGES), or a cover service's page for its key
        (`cover:<id>`). Only these: the window never sends an address of its own (it opens its fixed ones itself, local.rs)."""
        import webbrowser
        from .cover_sources import PROVIDERS
        if which.startswith('site:'):
            self.open_site(which[5:])
        elif which.startswith('cover:') and which[6:] in PROVIDERS:
            webbrowser.open_new_tab(PROVIDERS[which[6:]][1])
        return {}

    def op_row_info(self, key):
        """What the row's menu offers that only the files know: a conversion log to open, a patch (op_patch_offer), and the exes made
        one per disc of its game before (ui_bridge_earlier)."""
        item = self.items.get(key)
        return {'conversion_log': bool(item is not None and conversion_log(self.results.get(key, {}), item)),
                'patch': self.op_patch_offer(key), 'earlier': self.earlier_info(key),
                'replace_earlier': bool(item is not None and item.replace_earlier)}

    # --- the queue --------------------------------------------------------------------------------------------------------
    def row(self, prepared) -> dict:
        """One prepared game as the window's row: a new key, the item's fields, its status and its existing export."""
        from .rom_sources import grouped_files
        item = prepared['item']
        key = f'r{self.next_key}'
        self.next_key += 1
        self.items[key] = item
        if prepared.get('result'):
            self.results[key] = prepared['result']
        row = {name: getattr(item, name, None) for name in ITEM_FIELDS}
        row['error'] = log_text(item.error, self.language) if item.error else item.error
        row.update(key=key, path=str(item.path), status=prepared['status'], result=told(prepared.get('result'), self.language),
                   cover=bool(item.cover), set_aside=prepared.get('set_aside'), reported=self.reported(item),
                   **self.phone_row(item),
                   files=grouped_files(item.path))         # the discs of a set grouped here: where the game is, for the player
        return row

    def op_scan(self, paths, mode='auto'):
        """Add files or folders: walked and read in a worker; rows come as `rows` events, then `scan_done`. A path already in
        the queue is named in `again` (the window says so, or adds it to a running line)."""
        self.scan_cancel.clear()
        scan = QueueScan(self, paths, mode)
        threading.Thread(target=scan.run, daemon=True, name='retro-recomp-scan').start()
        return {}

    def learn_titles(self):
        """After rows were added, in the scan's worker: with « online covers » on, fetch the DATs the waiting rows' machines
        still lack (game_titles, once per machine a week), then retitle the rows still waiting from them (queue_import
        .readable_title) and send the new titles as one `titles` event. Nothing is retitled while a line converts: a running
        game's export is found by its title."""
        from . import game_titles
        if self.converting or not self.saved.get('online_cover', True):
            return

        def waiting():
            return [(key, item) for key, item in list(self.items.items())
                    if key not in self.results and not item.error and item.system and item.sha256 and not item.title_checked]
        systems = sorted({item.system for _, item in waiting()} & game_titles.DAT_SYSTEMS)
        learned = {system for system in systems if game_titles.dat_index(system, download=True) is not None}
        if not learned or self.converting:
            return
        titles = {}
        for key, item in waiting():
            if item.system in learned:
                readable_title(item, False)
                if item.file_title:
                    titles[key] = item.title
        if titles:
            self.channel.event('titles', titles=titles)
            self.log_tr('titles_readable', count=len(titles))

    def label_editions(self):
        """The queue's editions of one game told apart (editions.py: « A-Train (De) », « A-Train (Fr) »), as their executables
        are or will be named; the titles that change go as one `titles` event. Nothing is relabelled while a line converts:
        a running game's export name is chosen from its label."""
        from .editions import queue_titles
        if self.converting:
            return
        shown = self.__dict__.setdefault('shown_titles', {})
        with QUEUE_LOCK:
            rows = [(key, item, (self.results.get(key) or {}).get('executable')) for key, item in self.items.items()]
        items = {key: item for key, item, _ in rows}
        titles = {key: title for key, title in queue_titles(rows).items() if title != shown.get(key, items[key].title)}
        shown.update(titles)
        for key in [key for key in shown if key not in items]:
            shown.pop(key)
        if titles:
            self.channel.event('titles', titles=titles)

    def op_restore(self):
        """The rows of the runs left unfinished (queue_state.recover): a converter closed, killed or stopped in the middle. They
        convert into the games folder of the preferences, never the run's own: a run always wrote where the preferences said, so
        another folder there is one the player chose since."""
        from .queue_state import recover
        runs = recover(data_directory() / 'pending-batches', lambda name: self.log_tr('queue_set_aside', name=name))
        with QUEUE_LOCK:
            self.recovered_batch = runs
            epoch = getattr(self, 'queue_epoch', 0)
            rows = [self.row({'item': item, 'status': 'invalid' if item.error else 'waiting', 'result': None})
                    for item in (runs.pending_items() if runs is not None else ())]
        return {'rows': rows, 'epoch': epoch}

    def settle_unfinished(self, rows, status):
        """These rows ((file, game)) are no longer to convert in any unfinished run held; a run without any left is deleted."""
        if self.recovered_batch is None or not rows:
            return
        try:
            self.recovered_batch.settle(rows, status)
        except OSError:
            self.log_tr('queue_save_failed')
        if not self.recovered_batch:
            self.recovered_batch = None

    def op_remove(self, keys, reload=False):
        """Take rows out of the queue. `reload`: the window reads the same files again at once (another console or games
        folder): a row's chosen box art waits for it, and a recovered run still holds the rows, which nobody removed."""
        removed = []
        with QUEUE_LOCK:
            if reload:
                self.reload_covers = {queue_key(self.items[key]): self.items[key].cover for key in keys
                                      if key in self.items and self.items[key].cover}
            for key in keys:
                item = self.items.pop(key, None)
                self.results.pop(key, None)
                if item is None:
                    continue
                if reload:
                    self.read_again(item)
                else:
                    self.forget_restored(item)
                    removed.append((str(item.path), item.variant))
        self.settle_unfinished(removed, 'removed')
        if not reload:
            self.label_editions()
        self.queue_changed()
        return {}

    def read_again(self, item):
        """A row whose file the window reads again waits as a saved row does (without its reading, nor the console chosen before): a
        window closed meanwhile, or a drive that does not answer, loses neither the row nor its choices."""
        from .queue_state import queue_row
        row = {name: value for name, value in queue_row(item).items() if name not in ('ident', 'file')}
        place = os.path.normcase(str(item.path))
        if getattr(self, 'restore_choices', None) is None:
            self.restore_choices = {}
        self.restore_choices.setdefault(place, {})[item.variant or ''] = {**row, 'system': '', 'machine': item.system}
        (getattr(self, 'restore_stats', None) or {}).pop(place, None)

    def op_clear(self, epoch=0):
        """« Clear list », at any time but during a conversion (the window keeps that rule): the scan, if one runs, stops and adds
        nothing more; every row leaves, those a start's restore has not read yet, the files a scan has not read and what was left of
        the unfinished runs included; the saved queue is written empty, so the next start shows nothing. `epoch`: the window's count
        of its clears, so that both sides know which rows came before."""
        with QUEUE_LOCK:
            self.queue_epoch = max(getattr(self, 'queue_epoch', 0) + 1, epoch)
            self.restore_choices, self.restore_stats, self.queue_taken = {}, {}, True
            self.__dict__.setdefault('scan_pending', {}).clear()
            self.reload_covers, self.start_folder = {}, None
            rows = [(str(item.path), item.variant) for item in self.items.values()]
            for key in self.items:
                self.results.pop(key, None)
            self.items.clear()
        self.scan_cancel.set()
        if getattr(self, 'line', None) is not None:
            self.settle_unfinished(rows, 'removed')      # the line still writes in the runs it holds
        elif self.recovered_batch is not None:
            runs, self.recovered_batch = self.recovered_batch, None
            try:
                runs.discard()
            except OSError:
                self.log_tr('queue_save_failed')
        self.queue_changed()
        return {}

    def op_set_video(self, key, mode):
        """A row's video timing (None: automatic). A converted row whose choice changed loses its result: it converts again."""
        item = self.items[key]
        from .systems import get_profile
        before = item.standard_override
        item.standard_override = mode if mode in get_profile(item.system).video_modes else None
        dropped = bool(self.results.get(key)) and item.standard_override != before
        if dropped:
            self.results.pop(key)
        self.queue_changed()
        return {'standard_override': item.standard_override, 'dropped': dropped}

    def op_set_cover(self, key, path=None):
        self.items[key].cover = Path(path) if path else None
        self.queue_changed()
        return {}

    def op_set_system(self, mode):
        """The console menu: saved, and the queue identified again by the window (scan with the new mode)."""
        self.set_preferences({'system_mode': mode})
        return {}

    # --- a run ------------------------------------------------------------------------------------------------------------
    def settings(self, keys):
        """The run's options from the saved preferences (gui_conversion.batch_settings): ValueError with the sentence to show."""
        options = conversion_preferences(self.saved)
        options['language'] = self.language
        set_compression(options.get('compress_games', True))
        if not 1 <= options['passes'] <= 10 or not 1 <= options['frames'] <= 10000 or options['jobs'] < 0:
            raise ValueError(self.tr('invalid_limits'))
        if not str(options.get('output', '')).strip():
            raise ValueError(self.tr('need_output'))
        output = Path(options.pop('output')).expanduser().resolve()
        per_console = options.get('console_jobs') or {}
        shared_jobs = core_budget.resolve_conversions(options.pop('jobs'))
        use_shared = options.pop('use_shared_base', False)
        options = run_options(options)
        check_firmware([self.items[key] for key in keys], options, self.language, self.tr, note=self.log, log_tr=self.tr_en)
        return {'options': options, 'output': output, 'per_console': per_console, 'jobs': shared_jobs,
                'use_shared': use_shared, 'pad_light': pad_light_choice(self.saved)}

    def op_convert(self, keys, new_only=False, copies=None, remove_copies=False, picked=None, android=False):
        """Convert these rows (the window's order): a new line, or the rows join the running one. `new_only` (« Convert all »
        during a run): a running line takes only the rows it does not hold yet, or that failed in it. `copies`: the question asked
        before (op_copies), `remove_copies`: it was answered « Remove them ». `picked`: whether these are rows the player selected
        (batch.BatchItem.picked), for those this request adds; None (« Retry »): each stays what it was asked as. `android`: what
        the list « For » says now, for these rows; those that their own menu asked for Android (op_row_android) make both whatever it says."""
        self.phone_list_marks(keys, android)
        for_phone = self.phone_rows_asked(keys)
        asked = self.copies_answered(copies, remove_copies)
        try:
            return self.convert_rows(keys, new_only, asked, picked)
        finally:
            if android or for_phone:
                self.phone_rows_joined(for_phone, self.line)
            asked.rest(self.log)            # nothing left in it when a line took the rows

    def convert_rows(self, keys, new_only, asked, picked=None):
        keys = [key for key in dict.fromkeys(keys) if key in self.items]
        if not keys:
            raise ValueError(self.tr('need_rom'))
        if self.cleaning:
            raise ValueError(self.tr('object_store_busy'))
        with LINE_LOCK:
            if self.line is not None:
                if new_only:
                    again = {key for key, result in self.results.items() if result.get('status') in ('error', 'stopped')}
                    keys = [key for key in keys if key not in self.active or key in again]
                joined = self.join(keys, asked, picked)
                return {'joined': len(joined), 'keys': joined}
            settings = self.settings(keys)
            line = self.open_line(settings['jobs'], settings['per_console'])
            try:
                self.attach_batch(line, settings)
                self.start_estimate_clock(keys)
                self.start_line(line)
            except BaseException:
                self.close_line()           # nothing of it runs yet
                raise
            # Last: the first unit converts from here on, so the thread that ends the line is there already. It waits for LINE_LOCK.
            self.hand(line, keys, first=True, asked=asked, picked=picked)
            return {'joined': len(keys)}

    def start_line(self, line):
        """The thread that runs a line just opened and ends it (run_line), LINE_LOCK held."""
        threading.Thread(target=self.run_line, args=(line,), daemon=True, name='retro-recomp-line').start()

    def close_line(self):
        """No line any more, LINE_LOCK held: at a line's end, or when one just opened could not start."""
        from .core import reset_stop
        self.line = None
        self.converting = False
        self.stop_estimate_clock()
        self.resume()
        reset_stop()

    def open_line(self, jobs, per_console):
        """A new line, for a run of the queue or a reconversion (gui_conversion.open_line), LINE_LOCK held."""
        from .core import reset_stop
        from .live_queue import LiveLine
        reset_stop()
        self.cancel.clear()
        self.stop_now.clear()
        self.active, self.running, self.finished = [], set(), 0
        self.converting = True
        line = self.line = LiveLine(int(jobs), per_console, self.cancel,
                                    on_change=lambda: self.messages.put(('queue_changed',)))
        line.batch_side = line.reconvert_side = None
        line.number = self.lines_opened = self.lines_opened + 1
        line.low_priority = bool(self.saved.get('low_priority_conversions') is True)
        line.shared_source = {'keys': set(), 'systems': set(), 'lock': threading.Lock()}
        return line

    def attach_batch(self, line, settings):
        """The queue's part of the line; a game of it that ends without box art joins the box-art window when the options
        ask for it (ask_missing_cover and use_cover)."""
        preferences = conversion_preferences(self.saved)
        ask_covers = bool(preferences.get('ask_missing_cover') and preferences.get('use_cover'))
        with self.cover_lock:
            self.cover_list.new_batch()
            self.cover_shown = [key for key in self.cover_shown if key in self.cover_list.entries]
        side = BatchSide(self, settings, self.recovered_batch, ask_covers, preferences)
        side.line = line
        line.batch_side = side
        line.on_row_event = side.event
        line.convert_unit = side.convert_unit

    def hand(self, line, keys, first=False, asked=None, picked=None):
        side = line.batch_side
        side.add(keys)

        def taken(start, count):            # before any unit can start: a row's first event finds its key
            side.taken_up_to(start, count)
            if picked is not None:
                for key in keys:
                    self.items[key].picked = picked is True
            if asked is not None:
                side.copies.take(asked)
            self.active.extend(keys)
        start = line.add_rows([(self.items[key].system, self.row_keys(self.items[key])) for key in keys], first=first, on_taken=taken)
        if start is None:
            side.take_back(len(keys))
            return None
        if not first:
            side.save_rows()
        self.counts()
        return start

    def join(self, keys, asked=None, picked=None):
        line = self.line
        if line is None or self.cancel.is_set() or not line.accepting():
            return []
        pending = {self.active[index] for index in line.pending_rows() if index < len(self.active)}
        keys = [key for key in keys if key not in pending]
        if not keys:
            return []
        if line.batch_side is None:
            self.attach_batch(line, self.settings(keys))      # a reconversion's line: the queue's first rows bring their run
        else:
            check_firmware([self.items[key] for key in keys], line.batch_side.settings['options'], self.language, self.tr, note=self.log,
                           log_tr=self.tr_en)
        if self.hand(line, keys, asked=asked, picked=picked) is None:
            return []
        if getattr(self, 'batch_started', None) is not None:      # the run's usual time now covers these rows too
            self.batch_estimate = self.rows_estimate([key for key in dict.fromkeys(self.active) if key in self.items], first_use=False)
        self.log_tr('queue_joined', count=len(keys))
        return keys

    def run_line(self, line):
        record = fatal = fatal_log = counts = None
        with LINE_LOCK:
            pass                            # op_convert hands the first rows once this thread is there: the line is not empty then
        try:
            with run_priority.conversions(line.low_priority):
                units = line.run()
            if line.batch_side is not None and line.rows:
                record = line.batch_side.finish(units, len(line.rows))
            if line.reconvert_side is not None:
                counts = line.reconvert_side.finish()
        except Exception as exc:
            fatal, fatal_log = str(exc) or type(exc).__name__, english_of(exc)
            record_failure('conversion line', exc)
            if line.batch_side is not None:
                line.batch_side.keep_unfinished()
        finally:
            self.stop_shared_source()
            self.copies_left(line)
        with LINE_LOCK:                     # the next line opens once this one is told and reset
            self.close_line()
            if record is not None:
                self.announce(record)
            self.channel.event('line_done', line=line.number, record=_summary(record), fatal=log_text(fatal, self.language) if fatal else None,
                               fatal_log=log_text(fatal_log, 'en') if fatal else None,
                               unfinished=sorted(self.running), counts=counts)
            self.running.clear()
        if line.batch_side is not None and line.rows:
            self.refresh_first_use()         # tools and engines built by this line are ready now
            self.send_discoveries_soon()     # this account's new discoveries leave (at most every SEND_EVERY)
            self.send_counts()               # and the number of games recompiled with them
        self.apply_dropped_covers()          # the images given during the run reach their games now
        self.phone_line_over(line)           # what was asked for the phone and never began
        self.start_deferred()

    def announce(self, record):
        minutes, seconds = divmod(int(record.get('elapsed_seconds') or 0), 60)
        line = self.tr_en('batch_finished', total=record.get('requested', 0), succeeded=record.get('succeeded', 0),
                       failed=record.get('failed', 0), minutes=minutes, seconds=seconds)
        self.log_lines(['', '=' * 72, line, '=' * 72])

    def counts(self):
        """The indicator's numbers: games running, finished and in the line, and the pause. `converting`, `reconverting`: a line runs, with
        games of the collection: one put off (start_deferred) opens without a request of the window, which learns it here. `line`: which
        one; these numbers can reach the window after the `line_done` of the line they count."""
        line = self.line
        pending = tasks_running = tasks_done = 0
        if line is not None:
            pending = len({self.active[index] for index in line.pending_rows() if index < len(self.active)})
            # the reconversions on the line, counted with the queue's rows (gui_conversion.update_queue_pill)
            tasks_running, tasks_done, _ = line.task_counts()
            pending += line.pending_tasks()
        pause = self.conversion_pause
        done = self.finished + tasks_done
        self.channel.event('counts', running=len(self.running) + tasks_running, done=done, total=done + pending,
                           paused=pause is not None and pause.active, held=pause is not None and pause.settled(),
                           converting=line is not None, reconverting=getattr(line, 'reconvert_side', None) is not None,
                           line=getattr(line, 'number', 0), stopping=self.cancel.is_set())

    def op_stop(self, now=False):
        """« Stop now »: no more games start and the running ones are killed; otherwise the running ones finish."""
        with LINE_LOCK:                     # never against the reset of a line that ends
            if self.line is None or self.cancel.is_set():
                return {'stopped': False}
            if now:
                self.stop_now.set()
            self.cancel.set()
            if now:
                from .core import stop_processes
                stop_processes()
            self.resume()
            self.line.wake()
            self.counts()
            return {'stopped': True}

    def op_pause(self):
        from .conversion_pause import Pause
        with LINE_LOCK:                     # a line's end resumes: a pause made just after it would hold the next line
            if self.line is None or self.cancel.is_set() or self.conversion_pause is not None:
                return {}
            self.conversion_pause = Pause()
            self.conversion_pause.start()
        self.log_tr('paused_log')
        self.counts()
        threading.Thread(target=self.watch_pause, daemon=True, name='retro-recomp-pause').start()
        return {}

    def watch_pause(self):
        """« Pausing… » until every conversion waits, then « Paused »: the indicator follows."""
        while self.conversion_pause is not None:
            self.counts()
            if self.conversion_pause is not None and self.conversion_pause.settled():
                return
            time.sleep(0.4)

    def op_resume(self):
        if self.resume() and self.line is not None:
            self.log_tr('resumed_log')
        self.counts()
        return {}

    def resume(self):
        pause = self.conversion_pause
        if pause is None:
            return False
        try:
            pause.stop()
        finally:
            self.conversion_pause = None
        return True

    def close(self):
        """The window closed: the queue is kept for the next start (F-V12), a pause never outlives it, a running line stops now."""
        try:
            self.queue_saver.stop()
            # a window closed before its start asked for the queue (a second one, sent back to the first) has nothing to write
            if self.queue_taken or self.items or getattr(self, 'scan_pending', None) or getattr(self, 'restore_choices', None):
                self.save_queue()
        except Exception as error:              # never in the way of closing
            from .game_logs import swallowed
            swallowed('queue at close', error)
        with LINE_LOCK:
            self.closing = True                 # a scan cut by the close keeps its unread files in the saved queue; no line opens
            if self.line is not None and not self.op_stop(now=True)['stopped']:
                # a gentle Stop (« finish the running games ») was in progress: op_stop leaves it alone, the close ends its games too
                from .core import stop_processes
                self.stop_now.set()
                stop_processes()
                self.line.wake()
            self.resume()                       # after the Stop, as op_stop does: a game held between two steps starts no other
        self.scan_cancel.set()
        self.games_cancel.set()
        self.lookup_cancel.set()
        if self.cover_retry is not None:
            self.cover_retry.cancel()
        self.online_close()
        self.front_end_close()
        self.multiplayer_stop()
        self.phone_close()
        self.extras_close()
        server = getattr(self, 'instance_server', None)
        if server is not None:
            server.close()


def memory_layout(profile):
    """Where a machine keeps the game memory the window lists (Knowledge › Game memory, gui/src/memory.rs reads it): its
    library folder and its profile's library layout; None when it keeps none the window can summarise."""
    from .library import library_root
    layout = profile.library_layout
    if not (layout and layout.summary_glob):
        return None
    return {'folder': str(library_root(profile.id)), 'glob': layout.summary_glob, 'identity': layout.identity,
            'companion': layout.companion}


def _scan_entries(saved):
    """The per-console scan entries as the window writes them: the standard level is left out (console_scan_preferences)."""
    entries = {}
    for console, entry in saved.items():
        entry = {key: value for key, value in entry.items() if not (key == 'level' and value == 'standard')}
        if entry:
            entries[console] = entry
    return entries


def _summary(record):
    """The fields of a run's record the window shows (the games are already known to it, one by one)."""
    if record is None:
        return None
    return {key: value for key, value in record.items() if key != 'games'}


# What a `background` operation's handle() returns: its answer comes later, from its worker.
LATER = object()
# The queue's rows, shown, saved and waiting (F-V12): changed by the scan's worker, the start's and the window's requests in turn.
QUEUE_LOCK = threading.RLock()
# The saved queue's file, one writer at a time: taken before QUEUE_LOCK, never after it.
SAVE_LOCK = threading.Lock()


def failure_answer(exc, language) -> dict:
    """The answer to a request that failed: `error` in the player's language (a dialog, the status line) and `error_log`, the same in
    English, which is what the window writes in the log."""
    return {'error': failure_text(exc, language), 'error_log': log_text(english_of(exc), 'en')}


def failure_text(exc, language) -> str:
    if not isinstance(exc, (ValueError, OSError)):
        record_failure('request', exc)
    return log_text(str(exc) or type(exc).__name__, language)


def quiet_stderr():
    """A usable stderr. The Rust window has no console on Windows, so the converter it starts inherits no stderr and a windowed
    build then has `sys.stderr = None` (9 December 2026: « 'NoneType' object has no attribute 'fileno' » at the window's start).
    Then what the bridge prints goes to datas/logs/bridge.log, or nowhere when that cannot be opened."""
    if sys.stderr is not None:
        return sys.stderr
    try:
        from .paths import data_directory
        folder = data_directory() / 'logs'
        folder.mkdir(parents=True, exist_ok=True)
        stream = open(folder / 'bridge.log', 'a', encoding='utf-8', buffering=1)
    except OSError:
        stream = open(os.devnull, 'w', encoding='utf-8')
    sys.stderr = stream
    return stream


def private_stdin():
    """The window's requests on a descriptor of the bridge's own, the standard input left empty for every program it starts.

    A program started without a `stdin` inherits ours. On Windows, git asks what its standard input is as it starts, and that
    question waits while another thread reads the same pipe, as the bridge always does: `git rev-parse HEAD` then never ended, until
    the window sent something (the 1.15.0 beta, 12 December 2026: a Nintendo 64 and a Game Boy Advance conversion stopped at their
    time limit on a git step). So no child may ever see this pipe."""
    number = sys.stdin.fileno() if sys.stdin is not None else 0
    reader = os.fdopen(os.dup(number), 'rb')       # os.dup: not inheritable
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, number)
    os.close(empty)
    if os.name == 'nt':
        # subprocess asks Windows for the standard handle, which a windowed build's dup2 does not change.
        import ctypes
        import msvcrt
        handle = msvcrt.get_osfhandle(number)
        os.set_handle_inheritable(handle, True)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.SetStdHandle.argtypes = (ctypes.c_ulong, ctypes.c_void_p)
        kernel.SetStdHandle(ctypes.c_ulong(-10 & 0xffffffff), handle)      # STD_INPUT_HANDLE
    return reader


def serve(reader=None, writer=None) -> int:
    """`RetroRecomp.py bridge`: answer the window until its input closes. Requests run one at a time in order; long work
    (a scan, a run) goes to workers and answers at once. stdout carries the protocol alone: anything else printed goes to
    stderr."""
    tidied = data_places.at_start()         # before anything here reads or writes the data folder
    start_bridge_log()
    if writer is None:
        err = quiet_stderr()
        out = os.dup(sys.stdout.fileno())
        os.dup2(err.fileno(), sys.stdout.fileno())
        sys.stdout = err
        writer = os.fdopen(out, 'wb', buffering=0)
    reader = reader or private_stdin()
    from . import transfers
    from .updater import use_installed_tools
    use_installed_tools()                  # the converter's own portable tools first on PATH: the conversions run here
    channel = Channel(reader, writer)
    transfers.follow()                     # every download and every sending in the toolbar's bar
    transfers.listen(lambda kind, name, done, total, on: channel.event('transfer', kind=kind, name=name, done=done, total=total, on=on))
    bridge = Bridge(channel)
    bridge.tidied = tidied
    try:
        for request in channel.requests():
            number = request.get('id')
            if request.get('op') == 'quit':
                channel.send({'re': number})
                break
            try:
                answer = bridge.handle(request)
                if answer is not LATER:
                    channel.send({'re': number, **(answer or {})})
            except Exception as exc:
                channel.send({'re': number, **failure_answer(exc, bridge.language)})
    finally:
        bridge.close()
    return 0
