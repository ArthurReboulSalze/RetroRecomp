"""A conversion run of the queue, without an interface: the firmware its games need, its part of the running line
(BatchSide: the rows' items, options, recovery journal, shared paths and results) and its records. Shared by the Tk window
(gui_conversion.py) and the bridge of the Rust interface (ui_bridge.py); `window` is whichever of the two hosts the run."""
from __future__ import annotations

from pathlib import Path
import threading
import time

from . import one_version, online, player_copies
from .batch import convert_batch
from .gui_common import SENDING_AVAILABLE
from .i18n import english_of, log_back, log_text
from .paths import save_game_language, save_game_pad_light, selected_bios_path, data_directory


def short_error(message: str, limit: int = 90) -> str:
    """The first line of a conversion's error, cut to `limit` characters: what the queue row shows after « Error »."""
    line = next((part.strip() for part in message.splitlines() if part.strip()), '')
    return line if len(line) <= limit else line[:limit - 1].rstrip() + '…'


def check_firmware(items, options, language, tr, note=None, log_tr=None):
    """What the machines of `items` need before they convert (BIOS, DSP ROM, IPL): ValueError if missing. Only checks of the
    whole batch run here, before the line opens (one file each): nothing opens an item's own file, so a queue of hundreds of
    installs on a NAS starts at once. What depends on one game (an Amiga install's Kickstart, an X68000 set's disks) is
    checked by that game's own conversion, which fails that game alone with the same sentence. `note(text)` is told what a
    long step does (the log, always in English: `log_tr` is the English `tr`, else `tr` says it)."""
    if any(item.system == 'ng' and not item.error for item in items):
        from .neogeo import validate_bios
        bios = selected_bios_path(options.get('ng_bios'))
        if bios is None:
            raise ValueError(tr('ng_bios_required'))
        try:
            validate_bios(bios)
        except ValueError as exc:
            raise ValueError(tr('ng_bios_invalid', error=str(exc))) from exc
    if any(item.system == 'gba' and not item.error for item in items):
        from . import gba_bios
        status = gba_bios.status(options.get('gba_bios'))
        if status == gba_bios.MISSING:
            raise ValueError(tr('gba_bios_required'))
        if status == gba_bios.UNKNOWN:
            raise ValueError(tr('gba_bios_invalid', error=gba_bios.REFUSED))
    qsound = [item for item in items if item.system in ('cps1', 'cps2') and not item.error]
    if qsound:
        from . import cps1_qsound
        try:
            cps1_qsound.validate_dsp_rom(options.get('qsound_rom'))      # one file: a good ROM settles it for every set
        except ValueError as exc:
            # every CPS-2 set has the QSound board; only the QSound sets of the CPS-1 do (a read of each set, said in the log)
            if _any_needs_qsound(qsound, cps1_qsound, log_tr or tr, note):
                raise ValueError(tr('qsound_rom_required') + ' ' + tr('qsound_rom_invalid', error=str(exc))) from exc
    if any(item.system == 'x68' and not item.error for item in items):
        # the machine's files and memory, once; each set's disks are read by its own conversion
        if not selected_bios_path(options.get('x68_ipl')) or not selected_bios_path(options.get('x68_cgrom')):
            raise ValueError('Select your IPL (iplrom.dat) and font ROM (cgrom.dat) in Options → Sharp X68000.')
        if options.get('x68_ram', 2) not in (2, 4):
            raise ValueError('This X68000 profile accepts 2 or 4 MiB RAM.')


def _any_needs_qsound(items, cps1_qsound, tr, note):
    """Whether one of these CPS sets needs the QSound ROM; a CPS-2 set does at once, the CPS-1 sets are read one by one
    (a line at the start, the count at most every few seconds, one at the end) when any is left to read."""
    if any(item.system == 'cps2' for item in items):
        return True
    from .throttle import Throttle
    throttle, total = Throttle(PROGRESS_EVERY), len(items)
    for done, item in enumerate(items, 1):
        if note is not None and total > 1 and throttle.due(final=done == total):
            note(tr('firmware_scan', done=done, total=total))
        if cps1_qsound.path_needs_dsp_rom(item.path):
            return True
    return False


PROGRESS_EVERY = 2.0


class RunHost:
    """What a run's host does for its line, the same in the Tk window (gui_conversion.ConversionMixin) and the bridge of the
    Rust interface (ui_bridge.py): the shared base's source, the rows' keys, the batch's log lines and the exports it
    remembers. The host gives `messages`, `tr`, `language` and `compiled_inventory`."""

    def share_source(self, line, enabled, keys, systems):
        """The Neo Geo source of the shared base (shared_batch.start_source) is one for the whole process: a line keeps
        one over the union of every key and console its units and reconversions asked, so that a later unit or task
        never replaces it with less while earlier games still run. Started as soon as the union holds a Neo Geo game
        (with only a first unit, the call of 1.10.0)."""
        state = getattr(line, 'shared_source', None)
        if state is None:
            return self.start_shared_source(enabled, list(keys), set(systems))
        with state['lock']:
            known = (len(state['keys']), 'ng' in state['systems'])
            state['keys'].update(keys)
            state['systems'].update(systems)
            if 'ng' not in state['systems'] or known == (len(state['keys']), True):
                return              # no Neo Geo, or nothing new for the source that already runs
            self.start_shared_source(enabled, sorted(state['keys']), set(state['systems']))

    @staticmethod
    def row_keys(item):
        """What two rows of one line must not share while they run: the ROM's identity, and the executable name its
        title gives (two convert_batch calls never see each other's names)."""
        if item.error or not item.system:
            return ()
        from .core import executable_name
        return (('id', item.system, item.sha256), ('name', item.system, executable_name(item.title).casefold()))

    def batch_line(self, text):
        """A line of a running batch (batch.py and core.py write French): the log always shows it in English."""
        self.messages.put(('log', log_text(log_back(text, self.language), 'en')))

    def remember_export(self, result, preferences):
        if result.get('status') not in ('success','current','existing') or not result.get('report'):return
        from .compiled_games import game_from_report, refresh
        # Called by the conversion worker, before its result/done events. A
        # close-after-current-games cannot kill a late inventory writer.
        try:
            game = game_from_report(Path(result['report']),Path(result['executable']).parent,
                                    source=result.get('rom',''))
            one_version.enlist(self.compiled_inventory, result, refresh(game,preferences), one_version.memory_of(self, result))
            player_copies.forget(self.compiled_inventory, result)
            self.compiled_inventory.save()
            self.messages.put(('collection_changed',))
            self.note_conversion(result, game)
            if preferences.get('write_gamelist', True) is not False:
                self.write_gamelists([game])
            self.place_folder_icons(game, preferences)
        except (OSError,ValueError,TypeError,KeyError):pass

    def place_folder_icons(self, game, preferences):
        """The icons of the game's machine folder and of the games folder, in a worker (the machine's picture may have to be fetched):
        never a wait or an error for a conversion (folder_icons.py; the option « Folder icons »)."""
        from . import folder_icons
        if not folder_icons.enabled(preferences):
            return

        online, generation = folder_icons.online(preferences), folder_icons.generation()

        def worker():
            report = folder_icons.after_conversion(game.executable, game.system, online=online, preferences=preferences,
                                                   generation=generation)
            said = folder_icons.to_say(report)
            if said:
                self.messages.put(('log', self.tr_en('folder_icons_stopped', folder=said[0], error=said[1])))
        threading.Thread(target=worker, daemon=True, name='retro-recomp-folder-icons').start()

    def write_gamelists(self, games):
        """Write or merge the gamelist.xml of the folders these games sit in (gamelist_xml.py); never an error for a conversion."""
        try:
            from . import game_names, gamelist_xml
            return gamelist_xml.write_games(games, names=game_names.names())
        except Exception as error:
            self.messages.put(('log', self.tr_en('gamelists_failed', error=str(error))))
            return []

    def note_conversion(self, result, game):
        """A game converted successfully while signed in: the next send tells
        the service (the gift for a game the base already knew, the depth
        coins; online.note_conversion). Skipped games are not conversions.
        What the shared base became for the game travels with the note: the
        conversion that set its paths aside says so (imported_hints_rejected)."""
        if result.get('status') != 'success' or not SENDING_AVAILABLE:
            return
        identity, rejected = game.identity, bool(result.get('imported_hints_rejected'))
        try:
            if game.system == 'ng':
                # The base knows a Neo Geo game by cartridge and BIOS together, and its
                # conversion says itself when it set imported hints aside.
                from .knowledge_exchange import report_game_key
                identity, flagged = report_game_key(result.get('report'))
                if identity is None:
                    return
                rejected = rejected or flagged
            online.note_conversion(game.system, identity, rejected=rejected)
        except Exception as error:      # the note is lost, never the conversion
            from .game_logs import swallowed
            swallowed('note of a conversion', error)


class BatchSide:
    """The queue's part of a running line (live_queue.py): the rows' items by their number in the run, the run's
    options, its recovery journal, the shared base's paths and the results. `add` and `take_back` run on Tk's thread
    before and after the line takes the rows; the rest runs in the line's threads (events one at a time)."""

    def __init__(self, window, settings, recovered, ask_covers, inventory_preferences):
        self.window, self.settings, self.recovered = window, settings, recovered
        self.ask_covers, self.inventory_preferences = ask_covers, inventory_preferences
        self.items, self.rows, self.results = [], [], {}
        self.lock = threading.Lock()
        self.journal, self.journal_failed, self.checkpoint_failed = None, False, False
        self.shared, self.asked = {}, set()
        self.copies = player_copies.Asked()   # the player's copies its card showed, and the answer
        self.line, self.taken = None, 0       # the line, and how many of `items` it took (the journal holds those only)
        self.started = time.perf_counter()

    def add(self, rows):
        with self.lock:
            self.rows.extend(rows)
            self.items.extend(self.window.items[row] for row in rows)

    def taken_up_to(self, start, count):
        """Called by the line, under its lock, once it took rows start..start+count: only those reach the journal."""
        with self.lock:
            self.taken = start + count

    def take_back(self, count):
        with self.lock:
            del self.rows[len(self.rows) - count:]
            del self.items[len(self.items) - count:]

    def save_rows(self):
        """The recovery journal holds every row of the run: written with the first ones, extended with those that join."""
        from .queue_state import BatchJournal
        with self.lock:
            taken = self.items[:self.taken]
            if self.journal_failed or not taken:
                return
            try:
                if self.journal is None:
                    self.journal = BatchJournal.create(data_directory() / 'pending-batches', taken,
                                                       self.settings['output'])
                elif len(self.journal.definition['items']) < len(taken):
                    self.journal.extend(taken[len(self.journal.definition['items']):])
            except (OSError, ValueError):
                self.journal_failed = True
                self.window.messages.put(('log', self.window.tr_en('queue_save_failed')))

    def event(self, kind, index, value):
        window = self.window
        if kind == 'result':
            self.results[index] = value
            if not self.checkpoint_failed:
                try:
                    with self.lock:
                        if self.journal is not None and index < len(self.journal.definition['items']):
                            self.journal.result(index, value)
                    if self.recovered is not None:
                        # A selected-only conversion must leave the other recovered rows recoverable, including after a later
                        # window close or crash: this row only, by its file and game.
                        item = self.items[index]
                        self.recovered.settle([(str(item.path), item.variant)], value['status'])
                except (OSError, ValueError):
                    self.checkpoint_failed = True
                    window.messages.put(('log', window.tr_en('queue_save_failed')))
            try:       # what the window keeps of a result never ends the unit: the row still says it, the line goes on
                window.remember_export(value, self.inventory_preferences)
                if self.ask_covers:
                    window.check_missing_cover(self.rows[index], value)
                window.android_after(self.items[index], value)
            except Exception as exc:
                window.messages.put(('log', english_of(exc)))
        window.messages.put((kind, index, value))

    def convert_unit(self, indices, forward, first):
        """One unit of the line: the batch chosen with Convert (`first`), or rows that joined it. A game's error is its own
        row's: what escapes the unit's call (not a game's own result) sends the rows it had not finished one by one, so that
        only the one that fails again is in error and the others are converted (Arthur, 13 Dec 2026)."""
        ended = set()

        def tracked(kind, local, value):
            if kind == 'result':
                ended.add(local)
            forward(kind, local, value)
        try:
            return self._convert_unit(indices, tracked, first)
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            self.window.messages.put(('log', english_of(exc)))
            left = [local for local in range(len(indices)) if local not in ended]
            for local in left:
                if self.window.cancel.is_set():
                    break
                error = message
                if len(left) > 1:
                    try:
                        self._convert_unit([indices[local]], lambda kind, _, value, at=local: tracked(kind, at, value), False)
                    except Exception as again:
                        error = str(again) or type(again).__name__
                        self.window.messages.put(('log', english_of(again)))
                if local not in ended:
                    item = self.items[indices[local]]
                    tracked('result', local, {'rom': str(item.path), 'title': item.title, 'system': item.system,
                                              'sha256': item.sha256, 'status': 'error', 'message': error})
            return unit_record([self.results.get(index) for index in indices])

    def _convert_unit(self, indices, forward, first):
        from .queue_state import convert_in_groups
        window, settings = self.window, self.settings
        options, use_shared = settings['options'], settings['use_shared']
        self.save_rows()
        items = [self.items[index] for index in indices]
        for item in items:
            window.android_also(item)           # « PC and Android »
        # The shared base's paths for these ROMs join the imported banks first; each conversion checks them again.
        keys = window.shared_rom_keys([(item.system, item.sha256, item.path) for item in items
                                       if item.system and item.sha256 and not item.error], options)
        systems = {item.system for item in items}
        with self.lock:
            fresh = [key for key in keys if key not in self.asked]
            self.asked.update(keys)
        if first:
            self.shared.update(window.prepare_shared_paths(keys, use_shared))
        elif fresh:
            self.shared.update(window.prepare_shared_paths(fresh, use_shared, quiet=True))
        # One Neo Geo source for the whole line, over everything it asked (share_source).
        window.share_source(self.line, use_shared, keys, systems)
        # The line lowered the Stop flag when it opened (open_line): no unit lowers it again (clear_stop).
        return convert_in_groups(items, settings['output'], jobs=settings['jobs'], per_console=settings['per_console'],
            cancel=window.cancel, stop_now=window.stop_now, convert=convert_batch, clear_stop=False,
            in_use=getattr(window, 'earlier_in_use', None),     # « Replace » never takes the game being played
            asked=self.copies, **options, shared_paths=self.shared,
            emit=window.batch_line, on_event=forward)

    def finish(self, units, count):
        """The run's record, then what followed a batch in 1.10.0 (shared paths set aside, journal, game language).
        A run nothing joined keeps its unit's own record and file; otherwise one record for every row of the run
        (queue_state.merge_records), written once."""
        window, settings = self.window, self.settings
        items = self.items[:count]
        try:
            for unit in units:
                if unit.error is not None:
                    window.messages.put(('log', english_of(unit.error)))
            if len(units) == 1 and len(units[0].entries) == count and units[0].record is not None:
                record = units[0].record
            else:
                from .library import atomic_json
                from .queue_state import merge_records
                results = [self.results.get(index) for index in range(count)]
                record = merge_records(items, results, units, [unit.record for unit in units if unit.record],
                                       settings['jobs'], time.perf_counter() - self.started, settings['output'])
                if None in results:
                    record['cancelled'] = True      # rows that never started (Stop)
                directory = settings['output'] / 'datas'
                directory.mkdir(parents=True, exist_ok=True)
                atomic_json(directory / 'Retro-Recomp-batch.json', record)
            window.forget_rejected_shared(self.shared, record['games'])
            if self.journal is not None:
                try:
                    self.journal.finish(record)
                except OSError:
                    window.messages.put(('log', window.tr_en('queue_save_failed')))
            for folder in {Path(game['executable']).parent for game in record['games']
                           if game['status'] == 'success'}:
                save_game_language(folder, window.language)
                # D61: a choice made in a game's F2 stays. The window's choice as the run started (run_settings, Tk's
                # thread): Tk is never called from this thread (« main thread is not in main loop »)
                save_game_pad_light(folder, settings.get('pad_light'), keep=True)
            return record
        finally:
            self.keep_unfinished()

    def keep_unfinished(self):
        """What is left of this run (a Stop) joins the unfinished runs the window holds: converted or removed later in this window, its
        rows do not come back at the next start."""
        from .queue_state import UnfinishedRuns
        runs = self.recovered if self.recovered is not None else UnfinishedRuns()
        journal, self.journal = self.journal, None
        if journal is not None and journal.stream is not None:
            runs.add(journal)
        self.window.recovered_batch = runs or None


def unit_record(results):
    """The record of a joined unit that failed: its rows' results counted as convert_batch counts them (merge_records
    adds it to the others)."""
    games = [result for result in results if result is not None]
    count = lambda status: sum(result['status'] == status for result in games)
    return {'requested': len(results), 'games': games, 'cancelled': False,
            'pending': len(results) - len(games) + count('stopped'), 'stopped': count('stopped'),
            'succeeded': count('success'), 'failed': count('error'), 'unrecognized': count('unrecognized'),
            'skipped': count('skipped'), 'measured': count('measured'), 'duplicates': count('duplicate'), 'existing': count('existing'),
            'current': count('current'),
            'pending_installations': sum(bool(result.get('pending_install')) for result in games)}
