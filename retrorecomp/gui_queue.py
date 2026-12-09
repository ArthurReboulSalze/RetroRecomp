"""The queue of ROMs: restoring it, dropping and importing paths, the list and its menu."""
from __future__ import annotations

import json
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from .dialogs import popup_menu
from .batch import BatchItem, identify_all, system_output
from .publishing import is_pending
from .report_schema import fallback_summary
from .paths import ROOT, APP_NAME, games_root, data_directory
from .i18n import log_text
from .dropfiles import enable_file_drop
from . import rom_patch
from .systems import find_profile, get_profile
from .systems.registry import discover_games, folder_profiles
from .themes import PALETTE as COLORS
from .platforms import open_local
from .gui_common import PROFILES
from .console_menu import alphabetical, menu_label, profile_for_label


# Shapes a dump can come in besides a machine's own extension (an archive, a raw dump, a Game Boy Color cartridge).
GENERIC_ROM_EXTENSIONS = ('.zip', '.bin', '.rom', '.gbc', '.sc')
# The queue's columns and the keys of their captions (None: « ROM », the same in every language).
QUEUE_CAPTIONS = (('title', 'game'), ('system', 'console'), ('video', 'video_timing'), ('size', None),
                  ('cover', 'cover'), ('status', 'conversion'))


def _zipped_disc(path: Path) -> bool:
    """A ZIP holding a CUE sheet (disc_zip): read from its directory only; one it refuses is still a disc."""
    from .disc_zip import DiscZipError, sheet_in
    try:
        return sheet_in(path) is not None
    except DiscZipError:
        return True


def rom_patterns() -> str:
    """The ROM picker's filter: the generic shapes and every profile's own extensions, so a new machine is offered
    without touching this list (1.7.0 missed the Amiga's .lha this way)."""
    extensions = dict.fromkeys(GENERIC_ROM_EXTENSIONS)
    for profile in PROFILES:
        extensions.update(dict.fromkeys(getattr(profile, 'extensions', ()) or ()))
    return ' '.join('*' + extension for extension in extensions)



def conversion_log(result: dict, item) -> Path | None:
    """The conversion log of a queue row: the one its conversion in this window wrote, else the newest one of its title
    (game_logs: datas/logs/conversions); None when there is none."""
    from .game_logs import latest_conversion_log
    written = result.get('conversion_log')
    if written and Path(written).is_file():
        return Path(written)
    return latest_conversion_log(item.title) if item is not None and getattr(item, 'title', None) else None


def queue_key(item) -> tuple:
    """A queued row: its file and the game in it (docs/ARCHITECTURE.md, « Variants »); one game: the file alone, as before."""
    return (item.path, getattr(item, 'variant', ''))


def _prepare_item(item, set_aside, output):
    """One identified game and its existing export, without Tk calls."""
    status = ('skipped' if item.skipped else 'unrecognized' if item.unknown
              else 'invalid' if item.error else 'waiting')
    prepared = {'item': item, 'status': status, 'result': None}
    if set_aside and item.system and not item.error:
        prepared['set_aside'] = set_aside   # the window says in one line why the menu's choice was set aside
    if item.error:
        return prepared
    folder = system_output(output, item.system)
    report_path = folder / 'datas/reports' / item.key / 'conversion-report.json'
    try:
        report = json.loads(report_path.read_text(encoding='utf-8'))
        filename = report['executable']
        if Path(filename).name != filename:
            raise ValueError('Invalid executable filename in report')
        if report.get('rebuilt'):
            raise ValueError('Rebuilt from the executable: no conversion result to show')
        target = folder / filename
        if target.is_file() and report.get('rom', {}).get('sha256') == item.sha256:
            pending = is_pending(target)
            summary = fallback_summary(report, lenient=True)
            summary['video_standard'] = summary['video_standard'] or item.video_hint
            prepared['result'] = dict(status='success', executable=str(target.resolve()), report=str(report_path),
                pending_install=pending, **summary)
            if isinstance(report.get('route_verdict'), dict):
                prepared['result']['route_verdict'] = report['route_verdict']
            prepared['status'] = ('pending_install' if pending else
                                  'created_look' if 'route_verdict' in prepared['result'] else
                                  'created_experimental' if report.get('status') == 'experimental' else 'created')
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return prepared


class QueueMixin:
    """The queue of ROMs: restoring it, dropping and importing paths, the list and its menu."""

    def restore_queue(self):
        from .queue_state import recover
        journal=recover(data_directory()/'pending-batches')
        if journal is None:return False
        self.recovered_batch=journal
        self.output.set(journal.definition['output']);self.custom_output.set(True)
        self.custom_output_path=Path(journal.definition['output'])
        for item in journal.pending_items():
            status='invalid' if item.error else 'waiting'
            row=self.table.insert('','end',values=(item.title,
                get_profile(item.system).name if item.system else self.tr('unknown_console'),
                self.video_display(item),self.tr('size',value=item.size//1024) if item.size else '-',
                self.tr('auto'),self.tr(item.refusal or status)))
            self.items[row]=item;self.row_status[row]=status
        self.count.set(f'{len(self.items)} ROM'+('s' if len(self.items)!=1 else ''))
        self.update_empty_state();self.update_output_controls();self.apply_queue_sort()
        self.set_status('queue_restored',count=len(self.items))
        return True

    def enable_drops(self):
        try:
            self.file_drop = enable_file_drop(self.app, self.queue_drop,
                lambda error: self.messages.put(('drop_error', str(error))))
        except OSError as error:
            self.messages.put(('drop_error', str(error)))

    def queue_drop(self, paths):
        # No Tk calls or ROM reads inside the native window procedure.
        kind = 'drop_blocked' if not self.may_add() else 'drop'
        self.messages.put((kind, paths))

    def may_add(self):
        """ROMs may be added: the window is idle, or a conversion line runs and takes new games (live_queue.py); never
        during an update, a folder import, or a busy step that is not a conversion line."""
        if getattr(self, 'updating', False) or getattr(self, 'importing', False):
            return False
        return not self.busy or self.joinable()

    def drop_paths(self, paths):
        if not self.may_add():
            self.messages.put(('log', self.tr('drop_blocked')))
            return
        try:
            self.import_paths(paths)
        except OSError:
            self.messages.put(('log', self.tr('drop_unreadable')))

    def system_choices(self):
        # The short menu label of each machine (console_menu.py), never its long name; « Automatic » first, then the
        # machines in the alphabetical order of their label.
        return (self.tr('automatic'), *(menu_label(profile) for profile in alphabetical(PROFILES)))

    def system_display(self):
        return self.tr('automatic') if self.system_mode == 'auto' else menu_label(get_profile(self.system_mode))

    def change_system(self, event=None):
        if self.busy:
            return
        selected = self.system_name.get()
        profile = profile_for_label(PROFILES, selected)
        self.system_mode = profile.id if profile else 'auto'
        self.reload_queue()

    def update_output_controls(self):
        if self.output_field is None or not self.output_field.winfo_exists():
            return
        state = 'normal' if self.custom_output.get() and not self.busy else 'disabled'
        self.output_field.configure(state=state)
        self.output_browse.configure(state=state)

    def change_output_mode(self):
        if self.busy:
            return
        if self.custom_output.get():
            self.output.set(str(self.custom_output_path or games_root()))
        else:
            self.custom_output_path = Path(self.output.get()).expanduser()
            self.output.set(str(games_root()))
        self.update_output_controls()
        self.reload_queue()

    def reload_queue(self):
        if self.busy or not self.items:
            return
        # Each row by its file and its game: two games of one archive share a path (docs/ARCHITECTURE.md, « Variants »).
        previous = [(queue_key(item), item.cover, item.standard_override, item.system)
                    for item in self.items.values()]
        selected = {queue_key(self.items[row]) for row in self.table.selection()}
        self.table.delete(*self.table.get_children())
        self.items.clear(); self.results.clear(); self.row_status.clear()
        self.add_paths(dict.fromkeys(key[0] for key, _, _, _ in previous))
        remembered = {key: (cover, override, system) for key, cover, override, system in previous}
        for row in [row for row, item in self.items.items() if queue_key(item) not in remembered]:
            # A game of the archive the player had removed from the list stays out.
            self.table.delete(row)
            self.items.pop(row, None)
            self.results.pop(row, None)
            self.row_status.pop(row, None)
        for row, item in self.items.items():
            cover, override, system = remembered[queue_key(item)]
            item.cover = cover
            if not item.error and item.system == system:
                item.standard_override = override
            self.table.set(row, 'cover', self.tr('chosen' if cover else 'auto'))
            self.table.set(row, 'video', self.video_display(item, self.results.get(row)))
            if queue_key(item) in selected:
                self.table.selection_add(row)
        self.apply_queue_sort()
        self.selection_changed()

    def video_display(self, item: BatchItem, result: dict | None = None) -> str:
        if item.error or not item.video_hint:
            return '-'
        if item.system in ('cps1', 'cps2'):
            return 'Arcade 59.64 Hz'
        if item.system == 'konami':
            return 'Arcade 59.19 Hz'
        if item.system == 'ng':
            return 'MVS · Europe'
        if item.standard_override:
            return self.tr('video_selected', standard=item.standard_override.upper())
        if result and result.get('video_standard'):
            return result['video_standard'].upper()
        return self.tr('video_guess', standard=item.video_hint.upper())

    def change_video(self, event=None):
        rows = self.table.selection()
        if self.busy or len(rows) != 1:
            return
        row = rows[0]
        item = self.items[row]
        selected = self.video_name.get().lower()
        before = item.standard_override
        item.standard_override = selected if selected in get_profile(item.system).video_modes else None
        result = self.results.get(row)
        # A converted row whose choice changed is converted again, even when Auto had picked that very standard: the export
        # records what the player chose (a forced NTSC chosen after an Auto NTSC conversion was never applied, so never
        # recorded: popcar2, 7 Dec 2026).
        if result and item.standard_override != before:
            self.results.pop(row)
            self.row_status[row] = 'waiting'
            self.table.set(row, 'status', self.tr('waiting'))
            self.table.item(row, tags=())
        self.table.set(row, 'video', self.video_display(item, self.results.get(row)))
        self.selection_changed()

    def add_paths(self, paths):
        """Add ROMs, folders or disk sets to the queue. Once the whole addition
        is in, games that already have an export are offered for removal."""
        outer = not getattr(self, 'adding_depth', 0)
        if outer:
            self.compiled_added = []
            self.added_rows = []
        self.adding_depth = getattr(self, 'adding_depth', 0) + 1
        try:
            self._add_paths(paths)
        finally:
            self.adding_depth -= 1
        if outer:
            self.offer_compiled(self.compiled_added)
            self.join_added()

    def join_added(self):
        """The rows of the addition that just ended join the running line, if there is one (gui_conversion.join_line)."""
        rows, self.added_rows = getattr(self, 'added_rows', None) or [], None
        if rows and getattr(self, 'line', None) is not None:
            self.join_line([row for row in rows if self.table.exists(row)])

    def already_queued(self, row):
        """A path given again is never a second row (the queue's rule). While a line runs, its row joins the line
        unless it is already waiting or converting there: then the log says so with the duplicate rule's wording."""
        if getattr(self, 'line', None) is None or row not in self.items:
            return
        if row in self.line_pending_rows():
            self.messages.put(('log', f"{self.items[row].title} : {self.tr('duplicate')}"))
        elif getattr(self, 'added_rows', None) is not None:
            self.added_rows.append(row)

    def _expand_paths(self, paths, found=lambda count: None, cancel=None, notice=lambda key: None, suspects=None):
        """Files to queue from files, folders and disk sets, without Tk calls.
        A multi-disk X68000 game is one entry: its disks become one playlist. `suspects` (a list) receives, for each folder
        where a machine that takes folders recognised nothing, (its sentence, its name, the files queued from it)."""
        from .rom_sources import disk_sets
        files, logs = [], []
        unavailable = []
        def walk(entries):
            sets = disk_sets(entries)
            if sets.grouped:
                logs.append(self.tr('x68_sets_grouped', count=sets.grouped))
            for title, missing, total in sets.incomplete:
                logs.append(self.tr('x68_set_incomplete', title=title,
                                    missing=', '.join(map(str, missing)), total=total))
            for path in sets.paths:
                if cancel is not None and cancel.is_set():
                    return
                path = Path(path)
                if path.is_dir():
                    try:
                        # Game folders of a machine that takes folders, beside the files (never walked again); the
                        # files inside such a folder are the game's data and are not queued as cartridges.
                        before = len(unavailable)
                        roms, games = discover_games(path, unavailable, notice)
                        if not roms and not games and len(unavailable) == before:
                            logs.append(self.tr('import_folder_empty', folder=path.name or str(path)))
                        for profile in folder_profiles():
                            for game in games:
                                aside = getattr(profile, 'files_set_aside', lambda folder: [])(Path(game))
                                if aside:
                                    logs.append(self.tr('adventure_data_kept', folder=Path(game).name,
                                                        names=', '.join(aside[:4]) + (', ...' if len(aside) > 4 else '')))
                            if suspects is not None and roms and not games and len(unavailable) == before:
                                note = getattr(profile, 'unrecognised_note', lambda folder: '')(path)
                                if note:
                                    suspects.append((note, path.name or str(path), list(roms)))
                        walk(roms)
                    except OSError:
                        logs.append(self.tr('drop_unreadable'))
                        continue
                    files.extend(games)
                    found(len(files))
                    continue
                if path.suffix.casefold() in ('.7z', '.rar'):
                    logs.append(self.tr('archive_unopened', name=path.name))
                for profile in folder_profiles():
                    getattr(profile, 'look_ahead', lambda path, notice: None)(path, notice)
                files.append(path)
                found(len(files))
        walk(list(paths))
        # A machine whose folder discovery cannot run yet (no build tools): say so once, never a traceback.
        logs.extend(self.tr(key) for key in dict.fromkeys(exc.key for exc in unavailable))
        return files, logs

    def _prepare_path(self, path, mode, output):
        """Identify one ROM and read its existing export, without Tk calls. A file that holds several games (an Amiga archive
        of two installs: `batch.identify_all`) gives one row per game: the first here, the others in `also` (`_prepared_rows`)."""
        set_aside = None
        try:
            items = identify_all(path, None if mode == 'auto' else mode)
            if len(items) == 1 and items[0].skipped:
                # The console menu settles only a file nothing recognises (a dump without a header): a cartridge
                # recognised as another machine's is converted for that machine, never refused for the menu (Arthur,
                # 13 Nov 2026). The item keeps no choice, so the check before conversion reads it as Automatic.
                set_aside, items = mode, identify_all(path, None)
        except Exception as exc:        # a reader that fails is one row in error, never a scan that stops in silence
            items = [BatchItem(Path(path), Path(path).stem, error=f'{type(exc).__name__}: {exc}',
                               selected_system='' if mode == 'auto' else mode)]
        prepared = _prepare_item(items[0], set_aside, output)
        if len(items) > 1:
            prepared['also'] = [_prepare_item(item, set_aside, output) for item in items[1:]]
        for row in [prepared, *prepared.get('also', ())]:
            # gui_titles: from the cache only, never a request (a row in error is left as it is; one game of several too).
            if not row['item'].error:
                self.readable_title(row['item'], row['result'] is not None)
        return prepared

    @staticmethod
    def _prepared_rows(prepared) -> list:
        """The rows one prepared file gives: itself, then the other games it holds (`_prepare_path`)."""
        return [prepared, *prepared.get('also', ())]

    def _insert_prepared(self, prepared):
        item, status, result = prepared['item'], prepared['status'], prepared['result']
        if prepared.get('set_aside'):
            self.messages.put(('log', self.tr('console_choice_set_aside', title=item.title,
                detected=get_profile(item.system).name, chosen=get_profile(prepared['set_aside']).name)))
        row = self.table.insert('', 'end', values=(item.title,
            get_profile(item.system).name if item.system else self.tr('unknown_console'),
            self.video_display(item, result),
            self.tr('size', value=item.size//1024) if item.size else '-',
            self.tr('auto'), self.tr(item.refusal or status)),
            tags=('error',) if item.error else ('success',) if result else ())
        self.items[row] = item
        self.row_status[row] = status
        added = getattr(self, 'added_rows', None)
        if added is not None:
            added.append(row)       # a running line takes them once the addition is in (join_added)
        if result:
            self.results[row] = result
            self.compiled_added.append(row)
        return row

    def _finish_adding(self):
        self.count.set(f'{len(self.items)} ROM' + ('s' if len(self.items) != 1 else ''))
        self.learn_titles()          # gui_titles: the DATs the new rows' machines lack, then their readable titles
        self.update_empty_state()
        self.apply_queue_sort()      # added rows take their place in a sorted list
        self.selection_changed()     # the queue's estimate follows what was added
        self.app.after_idle(self.fit_minimum_width)

    def _add_paths(self, paths):
        files, logs = self._expand_paths(paths)
        for line in logs:
            self.messages.put(('log', line))
        existing = {item.path: row for row, item in self.items.items()}
        queued = {queue_key(item) for item in self.items.values()}
        several = {item.path for item in self.items.values() if item.variant}
        output = Path(self.output.get()).expanduser()
        for path in files:
            if path.resolve() in existing and path.resolve() not in several:
                self.already_queued(existing[path.resolve()])
                continue
            # A file of several games already queued: only the games the player removed from the list come back.
            rows = [row for row in self._prepared_rows(self._prepare_path(path, self.system_mode, output))
                    if queue_key(row['item']) not in queued]
            if not rows and path.resolve() in existing:
                self.already_queued(existing[path.resolve()])
            for prepared in rows:
                existing[prepared['item'].path] = self._insert_prepared(prepared)
        self._finish_adding()

    def import_paths(self, paths):
        """Add files or folders from the window: folders are walked and ROMs
        read in a worker, with a progress bar, so a slow computer never looks
        frozen. A few plain files are added at once."""
        paths = [Path(path) for path in paths]
        if not paths or not self.may_add():
            return
        slow = any(getattr(profile, 'slow_to_identify', lambda path: False)(path)
                   for profile in folder_profiles() for path in paths[:8])
        # A CHD is read through the converter's reader, built at its first use under the shared-setup lock, which a paused
        # conversion may hold: never on the window's thread, always on the scan's worker (the Pause's fourth review, N1).
        slow = slow or any(path.suffix.lower() == '.chd' for path in paths)
        # A zipped disc is unpacked before it is recognised (disc_zip): never on the window's thread either.
        slow = slow or any(path.suffix.lower() == '.zip' and _zipped_disc(path) for path in paths)
        if len(paths) <= 8 and not slow and not any(path.is_dir() for path in paths):
            before = len(self.items)
            self.add_paths(paths)
            if getattr(self, 'line', None) is None:      # while a line runs, its status line stays
                self.set_status('drop_added', count=len(self.items) - before)
            return
        self.importing = True
        if getattr(self, 'line', None) is None:
            self.cancel.clear()     # never while a line runs: it would take back a Stop
        self.set_controls(False)
        self.compiled_added = []
        self.added_rows = []
        before = len(self.items)
        mode, output = self.system_mode, Path(self.output.get()).expanduser()
        existing = {item.path for item in self.items.values()}
        queued = {queue_key(item) for item in self.items.values()}
        several = {item.path for item in self.items.values() if item.variant}
        state = {'found': 0, 'total': 0, 'done': 0, 'ready': [], 'logs': [], 'finished': False, 'notice': None,
                 'again': []}
        self.progress.start()
        self.set_status('import_scanning', count=0)

        def notice(key):
            # A long step of the scan (the first build of a machine's detection): the window says it at once, not at the end.
            state['notice'] = key
            self.messages.put(('log', self.tr(key)))

        def worker():
            from .core import outside_conversions
            with outside_conversions():     # the window's own work: a batch's Pause and Stop leave the scan alone (S2)
                scan()

        def scan():
            try:
                suspects, refused = [], set()
                files, logs = self._expand_paths(paths, lambda count: state.update(found=count), self.cancel, notice,
                                                 suspects)
                state['logs'] = logs
                state['total'] = len(files)
                for path in files:
                    if self.cancel.is_set():
                        break
                    try:
                        if path.resolve() not in existing or path.resolve() in several:
                            prepared = self._prepare_path(path, mode, output)
                            if prepared['status'] in ('unrecognized', 'invalid'):
                                refused.add(path)
                            existing.add(prepared['item'].path)
                            rows = [row for row in self._prepared_rows(prepared) if queue_key(row['item']) not in queued]
                            state['ready'].extend(rows)
                            if not rows:
                                state['again'].append(path.resolve())
                        else:
                            state['again'].append(path.resolve())     # already in the queue (already_queued)
                    except OSError:
                        pass
                    state['done'] += 1
                # A folder where no file was accepted and no game was recognised: the rows alone would name other machines.
                state['logs'].extend(self.tr(note, folder=name) for note, name, roms in suspects
                                     if all(Path(rom) in refused for rom in roms))
            except Exception as exc:        # the window says what stopped the scan: the worker never ends in silence
                state['logs'].append(f'{type(exc).__name__}: {exc}')
            finally:
                state['finished'] = True

        def poll():
            ready, state['ready'] = state['ready'], []
            for prepared in ready:
                self._insert_prepared(prepared)
            if state['total']:
                self.set_status('import_reading', done=state['done'], total=state['total'])
            else:
                self.set_status(state['notice'] or 'import_scanning', count=state['found'])
            if ready:
                self._finish_adding()
            if not state['finished'] or state['ready']:
                self.app.after(80, poll)
                return
            self.progress.stop()
            for line in state['logs']:
                self.messages.put(('log', line))
            self._finish_adding()
            self.importing = False
            self.set_controls(True)
            if getattr(self, 'line', None) is None:
                self.set_status('drop_added', count=len(self.items) - before)
            rows = {item.path: row for row, item in self.items.items()}
            for path in dict.fromkeys(state['again']):
                if path in rows:
                    self.already_queued(rows[path])
            self.offer_compiled(self.compiled_added)
            self.join_added()

        threading.Thread(target=worker, daemon=True).start()
        poll()

    def choose_roms(self):
        if not self.may_add():
            return
        paths = filedialog.askopenfilenames(title=self.tr('pick_roms'), initialdir=ROOT / 'ROMS',
            filetypes=[('ROM files', rom_patterns()), ('All files', '*.*')])
        self.import_paths(paths)

    def choose_directory(self):
        if not self.may_add():
            return
        path = filedialog.askdirectory(title=self.tr('pick_folder'), initialdir=ROOT / 'ROMS')
        if path:
            self.import_paths([Path(path)])

    def select_all_rows(self):
        self.table.selection_set(self.table.get_children())

    def queue_menu(self, event):
        """Right-click on the queue: the row's actions, then list housekeeping.
        Removing rows never touches the ROM files, and the label says so."""
        row = self.table.identify_row(event.y)
        if row and row not in self.table.selection():
            self.table.selection_set(row)
            self.table.focus(row)
        rows = self.table.selection()
        if not rows:
            return
        one = len(rows) == 1
        item = self.items.get(rows[0]) if one else None
        result = self.results.get(rows[0], {}) if one else {}
        free = not self.busy and not self.updating
        def state(enabled):
            return 'normal' if enabled else 'disabled'
        colors = dict(bg=COLORS['button'], fg=COLORS['text'], activebackground=COLORS['selected'],
                      activeforeground=COLORS['gold_hover'])
        menu = tk.Menu(self.app, tearoff=False, **colors)
        menu.add_command(label=self.tr('start_selected'), command=lambda: self.start(selected=True), state=state(free))
        if any(self.row_status.get(row) in ('error', 'stopped') for row in rows):
            menu.add_command(label=self.tr('retry'), command=self.retry_failed, state=state(free))
        # A failed row, or a game that was created but is wrong, can be reported (an identical
        # ROM skipped is not a problem: its first copy was converted).
        menu.add_command(label=self.tr('report_problem'), command=self.report_row_problem,
                         state=state(one and self.report_available()
                                     and self.row_status.get(rows[0]) not in ('waiting', 'converting', 'duplicate', None)))
        menu.add_separator()
        # The only place of the cover (Arthur, 6 Dec 2026, U5): the box art that goes into the exe, in the picker window of the
        # merged covers work (drop an image, choose a file, or search by a typed title).
        menu.add_command(label=self.tr('cover_into_exe'), command=self.choose_cover, state=state(free))
        menu.add_command(label=self.tr('auto_cover'), command=self.automatic_cover, state=state(free))
        if item is not None and not item.error:
            video = tk.Menu(menu, tearoff=False, **colors)
            for label in (self.tr('auto'), *(mode.upper() for mode in get_profile(item.system).video_modes)):
                video.add_radiobutton(label=label, variable=self.video_name, value=label, command=self.change_video)
            menu.add_cascade(label=self.tr('video_timing'), menu=video, state=state(free))
        patchable = one and free and not getattr(self, 'patching', False) and item is not None and rom_patch.offered(item)
        menu.add_command(label=self.tr('apply_patch'), command=lambda: self.apply_patch_to(rows[0]), state=state(patchable))
        # A hack that makes the game a sibling machine's (a Game Boy « DX » colour hack, GG2SMS): the same entry, as that machine.
        for other in (rom_patch.other_machines(item.system) if patchable else []):
            menu.add_command(label=self.tr('apply_patch_as', machine=other.name),
                             command=lambda other=other.id: self.apply_patch_to(rows[0], result_system=other))
        if patchable and rom_patch.has_copier_header(item.path):
            # An old patch made on the headered dump: the IPS goes on the file as it is, not on the image without the header.
            menu.add_command(label=self.tr('apply_patch_on_file'), command=lambda: self.apply_patch_to(rows[0], on_file=True))
        menu.add_separator()
        menu.add_command(label=self.tr('open_rom_folder'), state=state(item is not None),
                         command=lambda: item and open_local(item.path.parent))
        executable = result.get('executable')
        menu.add_command(label=self.tr('open_game_folder'), state=state(bool(executable)),
                         command=lambda: executable and open_local(Path(executable).parent))
        # What the conversion said (datas/logs/conversions): this window's, else the newest one of the game's title.
        log = conversion_log(result, item) if one else None
        menu.add_command(label=self.tr('open_conversion_log'), state=state(log is not None),
                         command=lambda: log and open_local(log))
        menu.add_separator()
        menu.add_command(label=self.tr('remove_from_list', count=len(rows)), command=self.remove_selected,
                         state=state(free))
        menu.add_command(label=self.tr('clear'), command=self.clear, state=state(free))
        menu.add_command(label=self.tr('select_all'), command=self.select_all_rows)
        popup_menu(menu, event.x_root, event.y_root)

    def apply_patch_to(self, row, result_system=None, on_file=False):
        """« Apply a hack / translation… »: the player picks a patch file they already have; a copy of the dump is patched in
        the data folder (rom_patch.py) and joins the list as a game of its own, « Title [hack] ». The dump is only read.
        One patch at a time (`patching` greys the entry); a conversion started meanwhile keeps its queue as it is."""
        item = self.items.get(row)
        if item is None or self.busy or self.updating or getattr(self, 'patching', False):
            return
        # Several files at once for a game on several disks (one patch per disk); one for any other game.
        chosen = filedialog.askopenfilenames(parent=self.app, title=self.tr('pick_patch'), initialdir=item.path.parent,
            filetypes=[('Patch', ' '.join('*' + suffix for suffix in rom_patch.PATCH_SUFFIXES)), ('All files', '*.*')])
        if not chosen:
            return
        # A patch that makes the game another machine's says so in its name or its readme (« GG2SMS »): the player confirms.
        suggested = None if result_system else rom_patch.suggested_system(Path(chosen[0]), item.system)
        if suggested and messagebox.askyesno(APP_NAME, self.tr('patch_other_machine',
                machine=get_profile(suggested).name, original=get_profile(item.system).name), parent=self.app):
            result_system = suggested
        self.patching = True
        self.messages.put(('log', self.tr('patch_applying', title=item.title)))
        outcome = {}

        def worker():
            try:
                outcome['game'] = rom_patch.apply(item.path, [Path(path) for path in chosen], system=item.system, result_system=result_system,
                                                  on_file=on_file)
            except rom_patch.PatchError as error:
                outcome['error'] = error
            except OSError as error:
                outcome['error'] = rom_patch.PatchError('patch_unreadable', str(error))

        thread = threading.Thread(target=worker, daemon=True, name='retro-recomp-patch')
        thread.start()

        def poll():
            try:
                if not self.app.winfo_exists():
                    return
                if thread.is_alive():
                    self.app.after(100, poll)
                    return
            except tk.TclError:
                return                       # the window closed while the copy was being patched
            self.patch_finished(outcome)
        poll()

    def patch_finished(self, outcome):
        self.patching = False
        error = outcome.get('error')
        if error is not None:
            values = {'expected': '', 'found': '', 'feature': '', **error.values}
            reason = self.tr(error.key, **values) if error.key in rom_patch.WINDOW_KEYS else str(error)
            self.messages.put(('log', self.tr('patch_refused', reason=reason)))
            messagebox.showwarning(APP_NAME, self.tr('patch_refused', reason=reason), parent=self.app)
            return
        game = outcome['game']
        if self.busy or self.updating:
            # A conversion started while the copy was patched: its queue is left as it is. The copy stays in datas/patched,
            # and applying the patch again later finds it (rom_patch reuses it).
            self.messages.put(('log', self.tr('patch_kept_aside', title=game.title)))
            return
        check = self.tr('patch_check_done' if game.record['patch']['checked'] else 'patch_check_none')
        crc = game.record.get('original', {}).get('crc32')
        form = game.record['patch'].get('applied_form') or ''
        if crc and form in rom_patch.FORM_WORDS:
            # The patch went on the machine's own image (no copier header, its byte order): said, with those bytes' CRC32.
            check += ' ' + self.tr('patch_form_' + form, crc=crc)
        elif crc and not game.record['patch']['checked']:
            check += ' ' + self.tr('patch_dump_crc', crc=crc)       # the same ROM can sit under two names (MSX row, 6 Dec)
        self.messages.put(('log', self.tr('patch_applied', title=game.title, check=check)))
        self.add_paths([game.path])
        wanted = Path(game.path).resolve()
        row = next((row for row, item in self.items.items() if Path(item.path).resolve() == wanted), None)
        if row is not None:
            self.table.selection_set(row)
            self.table.see(row)

    def remove_selected(self):
        if self.busy:
            return
        for row in self.table.selection():
            if self.recovered_batch is not None:
                journal=self.recovered_batch
                item=self.items[row]
                for index,saved in enumerate(journal.definition['items']):
                    # this row's game only: two games of one archive share a path
                    if (saved['path'],saved.get('variant',''))==(str(item.path),item.variant):
                        try:journal.result(index,{'status':'removed'})
                        except OSError:pass
            self.table.delete(row)
            self.items.pop(row, None)
            self.results.pop(row, None)
            self.row_status.pop(row, None)
        self.add_paths([])
        self.selection_changed()

    def clear(self):
        self.table.selection_set(self.table.get_children())
        self.remove_selected()

    def choose_output(self):
        path = filedialog.askdirectory(title=self.tr('pick_output'), initialdir=self.output.get())
        if path:
            self.output.set(path)
            self.custom_output_path = Path(path)
            self.reload_queue()

    def choose_cover(self):
        """The box-art window (gui_covers) for the selected rows: drop an image on a game or choose a file."""
        rows = [row for row in self.table.selection() if row in self.items]
        if not rows:
            messagebox.showinfo(APP_NAME, self.tr('one_cover'))
            return
        self.choose_queue_covers(rows)

    def automatic_cover(self):
        for row in self.table.selection():
            self.items[row].cover = None
            self.table.set(row, 'cover', self.tr('auto'))
        self.selection_changed()

    def video_hint_key(self):
        """The Video choice's hover hint: what it does, or why it is greyed (one game at a time, never during a conversion)."""
        if self.busy:
            return 'tip_video_busy'
        if len(self.table.selection()) != 1:
            return 'tip_video_one_row'
        return 'tip_video_timing'

    def selection_changed(self):
        rows = self.table.selection()
        self.selected_button.configure(state='normal' if rows and not self.busy and not self.updating else 'disabled')
        result = self.results.get(rows[0], {}) if len(rows) == 1 else {}
        item = self.items[rows[0]] if len(rows) == 1 else None
        if item and not item.error:
            self.video_field.configure(values=(self.tr('auto'),
                *(mode.upper() for mode in get_profile(item.system).video_modes)))
        self.video_name.set((item.standard_override.upper() if item and item.standard_override
                             else self.tr('auto')))
        self.video_field.configure(state='readonly' if item and not item.error and not self.busy else 'disabled')
        if len(rows) == 1:
            text = log_text(item.error or result.get('message') or str(item.path), self.language)
            if result.get('status') == 'duplicate' and result.get('duplicate_of'):
                text = self.same_rom_text(rows[0], result)
            elif result.get('status') == 'existing':
                text = self.tr('existing')
            if item.cover:
                text += f" · {self.tr('cover')}: {item.cover.name}"
            if result.get('status') == 'success':
                comparison = result.get('reference_vdp_trace_match')
                if getattr(find_profile(item.system), 'fallback_display', 'cycles') == 'opcodes':
                    text = self.tr('fallback16', opcodes=result.get('main_interpreted_opcodes', 0),
                        audio_opcodes=result.get('audio_interpreted_opcodes', 0))
                    device = result.get('device')
                    if device and (device.get('instructions') or device.get('mode') == 'interpreted'):
                        text += ' · ' + self.tr('fallback_device', chip=str(device['chip']).upper(),
                            instructions=device['instructions'], per_frame=device['per_frame'])
                    for extra in self.other_processors(result):
                        text += ' · ' + extra
                elif result.get('interpreter_percent') is None or comparison is None:
                    text = self.tr('fallback_cycles', cycles=result.get('interpreter_cycles', 0))
                else:
                    text = self.tr('fallback', percent=result['interpreter_percent'],
                                   comparison=self.tr('vdp_equal' if comparison else 'vdp_different'))
                if result.get('ram_one_by_one_instructions'):
                    # Game Boy: WRAM/HRAM code run one instruction at a time is counted apart, never shown as native.
                    text += ' · ' + self.tr('ram_one_by_one', count=result['ram_one_by_one_instructions'])
                found = result.get('route_verdict')
                if found:
                    text = self.tr('route_verdict_' + found['kind'], log=found['routes']) + ' · ' + text
                    if found.get('interpreted_percent'):
                        text += ' · ' + self.tr('route_verdict_interpreted', percent=round(found['interpreted_percent']))
            text += ' · ' + self.video_display(item, result)
            self.detail.set(text)
        else:
            estimate = self.queue_estimate_text()
            self.detail.set(self.tr('shared') + ('\n' + estimate if estimate else ''))

    CPU_NAMES = {'m68000': '68000', 'z80': 'Z80', 'sh2': 'SH-2', 'v60': 'V60'}

    def other_processors(self, result):
        """What a machine with more than a main and a sound processor adds to the line: each other processor's interpreted
        instructions, then each microcontroller emulated on purpose, with its own count. Never added to another's."""
        lines = []
        for number, (role, cpu) in enumerate((result.get('other_cpus') or {}).items(), 2):
            lines.append(self.tr('fallback_other_cpu', number=number, name=self.CPU_NAMES.get(cpu['arch'], cpu['arch']),
                                 opcodes=cpu['interpreted_opcodes']))
        for chip, count in (result.get('emulated_processors') or {}).items():
            lines.append(self.tr('emulated_chip', chip=chip, count='?' if count is None else count))
        return lines

    # --- sorting the list by a column (Arthur, 30 November 2026: « trier les ROM par catégorie, par console ») ----------
    # A click on a caption sorts by that column, a second click reverses it; equal values keep the titles' order. The
    # conversion follows the list as it is shown when Convert is pressed (start reads the rows in this order); rows
    # that join a running line go behind it whatever their place here.

    def label_queue_headings(self):
        key, reverse = getattr(self, 'queue_sort_key', None), getattr(self, 'queue_sort_reverse', False)
        for column, caption in QUEUE_CAPTIONS:
            text = self.tr(caption) if caption else 'ROM'
            self.table.heading(column, text=text + ('  ▼' if reverse else '  ▲') if column == key else text)

    def sort_queue(self, column):
        self.queue_sort_reverse = (not getattr(self, 'queue_sort_reverse', False)
                                   if column == getattr(self, 'queue_sort_key', None) else False)
        self.queue_sort_key = column
        self.apply_queue_sort()

    def apply_queue_sort(self):
        """Put the rows in the chosen order (nothing when no column was clicked); the selection stays."""
        column = getattr(self, 'queue_sort_key', None)
        if column is None:
            return
        rows = [row for row in self.table.get_children() if row in self.items]
        rows.sort(key=lambda row: self.items[row].title.casefold())
        if column != 'title':
            value = ((lambda row: self.items[row].size or 0) if column == 'size'
                     else lambda row: str(self.table.set(row, column)).casefold())
            rows.sort(key=value, reverse=self.queue_sort_reverse)     # stable: equal values keep the titles' order
        elif self.queue_sort_reverse:
            rows.reverse()
        for index, row in enumerate(rows):
            self.table.move(row, '', index)
        self.label_queue_headings()

    def failed_rows(self):
        return [row for row in self.table.get_children() if self.row_status.get(row) in ('error', 'stopped')]

    def update_retry_button(self):
        self.retry_button.configure(state='normal' if self.failed_rows() and not self.busy and not self.updating
                                    else 'disabled')

    def retry_failed(self):
        rows = self.failed_rows()
        if not rows or self.busy:
            return
        self.table.selection_set(rows)
        self.start(selected=True)
