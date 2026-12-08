"""Running a conversion batch: preferences, start, stop, the progress drain, play and the results."""
from __future__ import annotations

import os
from pathlib import Path
import queue
import subprocess
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import core_budget, object_store
from . import online
from . import run_priority
from .batch import convert_batch
from .packing import set_compression
from .publishing import is_pending
from .paths import (
    APP_NAME, save_preferences, save_game_language, save_game_pad_light, selected_bios_path, data_directory, console_options,
)
from .i18n import log_text
from .themes import PALETTE as COLORS
from .dialogs import center_dialog
from .platforms import open_local
from .gui_common import INTERFACE_PREFERENCES, SENDING_AVAILABLE, SEND_EVERY

# The log panel (drain): the lines it keeps (session_log keeps the whole session), how long one turn may read the queue
# before the window gets its turn back (seconds), and the last lines the collection's status mirrors.
LOG_KEEP = 5000
DRAIN_BUDGET = 0.030
LOG_SHOWN = 8


def short_error(message: str, limit: int = 90) -> str:
    """The first line of a conversion's error, cut to `limit` characters: what the queue row shows after « Error »."""
    line = next((part.strip() for part in message.splitlines() if part.strip()), '')
    return line if len(line) <= limit else line[:limit - 1].rstrip() + '…'

class ConversionMixin:
    """Running a conversion batch: preferences, start, stop, the progress drain, play and the results."""

    def announce_finished(self, record):
        """Make the end of a batch unmistakable: a framed log line with the
        totals and the elapsed time, the system bell and the window title."""
        minutes, seconds = divmod(int(record.get('elapsed_seconds') or 0), 60)
        line = self.tr('batch_finished', total=record.get('requested', 0),
                       succeeded=record.get('succeeded', 0), failed=record.get('failed', 0),
                       minutes=minutes, seconds=seconds)
        for text in ('', '=' * 72, line, '=' * 72):
            self.messages.put(('log', text))
        try:
            self.app.bell()
            self.app.title(APP_NAME + ' - ' + self.tr('finished_title'))
            self.app.after(20000, lambda: self.app.title(APP_NAME))
        except tk.TclError:
            pass

    def preferences(self):
        return dict(language=self.language, coverage_default_revision=2,
            gb_validation_default_revision=1,
            output=self.output.get(), custom_output=self.custom_output.get(),
            system_mode=self.system_mode, platform=self.platform_id,
            backend='banked' if self.extended.get() else 'functions',
            **{key.name: getattr(self, key.name).get() for _, key in console_options('flag') if key.label},
            console_scan=self.console_scan_preferences(),
            passes=self.passes.get(), frames=self.frames.get(), jobs=self.jobs.get(),
            console_jobs=self.console_jobs_preferences(),
            use_cover=self.use_cover.get(),
            online_cover=self.online.get(), icon_tags=self.icon_tags.get(),
            ask_missing_cover=self.ask_missing_cover.get(),
            use_shared_base=self.use_shared_base.get(), send_after_batch=self.send_after_batch.get(),
            compress_games=self.compress_games.get(),
            low_priority_conversions=self.low_priority.get(),
            object_store=self.object_store.get(), object_store_gb=self.object_store_gb_value() or object_store.DEFAULT_GB,
            rounded_corners=self.rounded_corners.get(), theme=self.theme.get(),
            startup_update_check=self.check_at_startup.get(), last_update_check=self.last_update_check,
            start_front_end=self.start_front_end.get(),
            start_front_end_fullscreen=self.start_front_end_fullscreen.get(),
            front_end_menu=self.front_end_menu.get(), pad_light=self.pad_light.get(),
            log_split=round(getattr(self, 'log_share', 0.5), 3),
            help_window_size=list(self.help_size) if getattr(self, 'help_size', None) else None,
            multiplayer_auto_ready=bool(getattr(self, 'multiplayer_auto_ready', False)),
            internet_warning=bool(self.internet_warning.get()) if hasattr(self, 'internet_warning') else True,
            nearby_friends=list(getattr(self, 'nearby_friends', ()) or ()),
            online_blocked=list(getattr(self, 'online_blocked', ()) or ()),
            discoveries_waiting=self.discoveries_waiting,
            overwrite=self.overwrite.get(), force=self.force.get(),
            **{key.name: getattr(self, key.name).get() for _, key in console_options('path', 'choice')},
            feedback_paths={system: value.get().strip() for system, value in self.feedback_paths.items() if value.get().strip()},
            rom_paths={system:value.get().strip() for system,value in self.rom_paths.items() if value.get().strip()})

    def console_scan_preferences(self):
        """Per-console scan entries; empty pass/frame fields follow the shared values."""
        settings = {}
        for console, level in self.scan_level.items():
            entry = {}
            if level.get() != 'standard':
                entry['level'] = level.get()
            for key, variables, limit in (('passes', self.scan_passes, 10), ('frames', self.scan_frames, 10000)):
                text = variables[console].get().strip()
                if not text:
                    continue
                try:
                    value = int(text)
                except ValueError:
                    raise ValueError(self.tr('invalid_limits')) from None
                if not 1 <= value <= limit:
                    raise ValueError(self.tr('invalid_limits'))
                entry[key] = value
            if entry:
                settings[console] = entry
        return settings

    def console_jobs_preferences(self):
        """Games converted at once per console; an empty field follows the shared value."""
        settings = {}
        for console, variable in self.scan_jobs.items():
            text = variable.get().strip()
            if not text:
                continue
            try:
                value = int(text)
            except ValueError:
                raise ValueError(self.tr('invalid_limits')) from None
            if not 1 <= value <= core_budget.max_conversions():
                raise ValueError(self.tr('invalid_limits'))
            settings[console] = value
        return settings

    def batch_settings(self, rows):
        """The options of a run of the queue, from the window's settings, checked for `rows` (the firmware they need).
        Raises ValueError with the sentence to show. Used when Convert starts a run and when rows join a line that
        has no queue rows yet; rows joining later are checked by check_firmware against the run's own options."""
        options = self.preferences()
        set_compression(options.get('compress_games', True))   # the option, for the games published by this batch
        if (not 1 <= options['passes'] <= 10 or not 1 <= options['frames'] <= 10000
                or options['jobs'] < 0):
            raise ValueError(self.tr('invalid_limits'))
        if not self.output.get().strip():
            raise ValueError(self.tr('need_output'))
        output = Path(options.pop('output')).expanduser().resolve()
        # Games converted at once per console: the queue is cut by it (convert_in_groups).
        per_console = options.get('console_jobs') or {}
        shared_jobs = core_budget.resolve_conversions(options.pop('jobs'))
        for key in INTERFACE_PREFERENCES:
            options.pop(key, None)
        use_shared = options.pop('use_shared_base', False)
        self.check_conversion_firmware(rows, options)
        # Read here, on Tk's thread: the line's thread that ends the run (BatchSide.finish) never touches a Tk variable.
        return {'options': options, 'output': output, 'per_console': per_console, 'jobs': shared_jobs,
                'use_shared': use_shared, 'pad_light': self.pad_light.get()}

    def check_conversion_firmware(self, rows, options):
        """(Not `check_firmware`: that name is Options' check of one field, OptionsMixin; the same name here hid it from
        27 Nov to 8 Dec 2026, and Options' Check, Browse and « Find firmware » › Use raised.) What the machines of `rows` need before they convert (BIOS, DSP ROM, Kickstart, IPL): ValueError if missing."""
        chosen_rows = rows
        if any(self.items[row].system == 'ng' and not self.items[row].error for row in chosen_rows):
            from .neogeo import validate_bios
            bios = selected_bios_path(options.get('ng_bios'))
            if bios is None:
                raise ValueError(self.tr('ng_bios_required'))
            try:
                validate_bios(bios)
            except ValueError as exc:
                raise ValueError(self.tr('ng_bios_invalid', error=str(exc))) from exc
        if any(self.items[row].system == 'gba' and not self.items[row].error for row in chosen_rows):
            from .gba import bios_status
            if bios_status(options.get('gba_bios')) != 'known':
                raise ValueError(self.tr('gba_bios_required'))
        if any(self.items[row].system in ('cps1', 'cps2') and not self.items[row].error for row in chosen_rows):
            from . import cps1_qsound
            # every CPS-2 set has the QSound board; only the QSound sets of the CPS-1 do
            if any(self.items[row].system == 'cps2' or cps1_qsound.path_needs_dsp_rom(self.items[row].path) for row in chosen_rows
                   if self.items[row].system in ('cps1', 'cps2') and not self.items[row].error):
                try:
                    cps1_qsound.validate_dsp_rom(options.get('qsound_rom'))
                except ValueError as exc:
                    raise ValueError(self.tr('qsound_rom_required') + ' ' + self.tr('qsound_rom_invalid', error=str(exc))) from exc
        if any(self.items[row].system in ('amiga', 'a1200') and not self.items[row].error for row in chosen_rows):
            from . import amiga_kickstart
            # Only the installs that ask for a Kickstart need one; the others convert without (a header read decides)
            for row in chosen_rows:
                system = self.items[row].system
                if system in ('amiga', 'a1200') and not self.items[row].error:
                    amiga_kickstart.require(options.get(f'{system}_kickstart'), self.items[row].path, self.language, plain_68000=system == 'amiga',
                                            slave=self.items[row].variant or None)     # one game of several: its own slave
        for row in chosen_rows:
            if self.items[row].system == 'x68' and not self.items[row].error:
                from .x68000 import machine
                machine(self.items[row].path,options.get('x68_ipl'),options.get('x68_cgrom'),options.get('x68_ram',2))

    def start(self, selected=False):
        if self.busy or self.updating or getattr(self, 'importing', False):
            return
        if not self.ensure_build_tools(lambda: self.start(selected)):
            return
        chosen_rows = [row for row in self.table.get_children()
                       if not selected or row in self.table.selection()]
        if not chosen_rows:
            messagebox.showinfo(APP_NAME, self.tr('need_rom'))
            return
        try:
            settings = self.batch_settings(chosen_rows)
            save_preferences(self.preferences())
        except (ValueError, tk.TclError, OSError) as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        self.busy = self.converting = True
        self.cancel.clear()
        self.stop_now.clear()
        self.last_auto_send = time.monotonic()   # the first send of a long batch comes after SEND_EVERY
        line = self.open_line(settings['jobs'], settings['per_console'])
        for row in chosen_rows:
            self.table.set(row, 'status', self.tr('waiting'))
            self.row_status[row] = 'waiting'
        self.progress_pulse(maximum=len(chosen_rows))   # moving until the first game ends: a long single job is not frozen
        self.end_welcome()      # the log panel's welcome leaves with the first batch
        self.log.configure(state='normal')
        self.log.delete('1.0', 'end')
        self.log.configure(state='disabled')
        self.set_controls(False)
        self.set_status('starting', count=len(chosen_rows))
        self.start_estimate_clock(chosen_rows)      # the estimate in the log, then a clock under the status
        # « Box art not found »: each game that ends without a cover joins one window; the batch never waits for it.
        ask_covers = self.ask_missing_cover.get() and self.use_cover.get()
        self.cover_requests().new_batch()
        self.attach_batch(line, BatchSide(self, settings, self.recovered_batch, ask_covers, self.preferences()))
        self.line_rows(line, chosen_rows, first=True)
        self.update_queue_pill()
        threading.Thread(target=self.run_line, args=(line,), daemon=True).start()

    # --- the line: what converts while the window is busy, and takes new games (live_queue.py) ---------------------

    def open_line(self, jobs, per_console):
        """A new line for a run of the queue or a reconversion; `busy` is already set by the caller."""
        from .core import reset_stop
        from .live_queue import LiveLine
        reset_stop()            # nothing converts yet: where a run lowers the flag (its units never do)
        self.active_rows = []
        self.running_jobs = set()
        self.completed_jobs = 0
        self.line = LiveLine(int(jobs), per_console, self.cancel,
                             on_change=lambda: self.messages.put(('queue_changed',)))
        self.line.batch_side = self.line.reconvert_side = None
        option = getattr(self, 'low_priority', None)
        self.line.low_priority = bool(option and option.get())      # read here, on the window's thread
        self.line.shared_source = {'keys': set(), 'systems': set(), 'lock': threading.Lock()}
        return self.line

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

    def attach_batch(self, line, side):
        side.line = line
        line.batch_side = side
        line.on_row_event = side.event
        line.convert_unit = side.convert_unit      # last: from here the line may form units

    def joinable(self):
        """New games may join: a line runs, Stop was not chosen, no update."""
        line = getattr(self, 'line', None)
        return (line is not None and not getattr(self, 'updating', False) and not self.cancel.is_set()
                and line.accepting())

    def can_reconvert(self):
        """Reconvert and Go further are offered: idle as before, or while a line takes new games (one ROM lookup at a time)."""
        if getattr(self, 'updating', False) or getattr(self, 'looking_up', False):
            return False
        return not self.busy or self.joinable()

    def line_pending_rows(self):
        """The queue's rows waiting, reserved or converting in the running line (none without one)."""
        line = getattr(self, 'line', None)
        if line is None:
            return set()
        return {self.active_rows[index] for index in line.pending_rows() if index < len(self.active_rows)}

    @staticmethod
    def row_keys(item):
        """What two rows of one line must not share while they run: the ROM's identity, and the executable name its
        title gives (two convert_batch calls never see each other's names)."""
        if item.error or not item.system:
            return ()
        from .core import executable_name
        return (('id', item.system, item.sha256), ('name', item.system, executable_name(item.title).casefold()))

    def line_rows(self, line, rows, first=False):
        """Hand queue rows to the line. Their global numbers follow the line's rows (active_rows, the journal and the
        batch side use the same numbers). None when the line had already closed: the rows stay plain waiting rows."""
        side = line.batch_side
        side.add(rows)
        start = line.add_rows([(self.items[row].system, self.row_keys(self.items[row])) for row in rows], first=first,
                              on_taken=side.taken_up_to)
        if start is None:
            side.take_back(len(rows))
            return None
        self.active_rows.extend(rows)
        if not first:
            side.save_rows()        # a crash now recovers them too (the first rows are saved by their unit)
        return start

    def join_line(self, rows):
        """Rows added while a line runs join it (drop, Add ROMs, Add folder): checked like at Convert, marked waiting,
        counted in the totals. A row already waiting or converting in the line is not added twice. Returns how many
        joined."""
        line = getattr(self, 'line', None)
        if line is None or not self.joinable():
            return 0
        pending = self.line_pending_rows()
        rows = [row for row in dict.fromkeys(rows) if row in self.items and row not in pending]
        if not rows:
            return 0
        side = line.batch_side
        try:
            if side is None:
                settings = self.batch_settings(rows)
            else:
                self.check_conversion_firmware(rows, side.settings['options'])
        except (ValueError, tk.TclError, OSError) as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return 0
        if side is None:
            # A reconversion's line: the queue's first rows bring the run's options and journal.
            self.cover_requests().new_batch()
            self.attach_batch(line, BatchSide(self, settings, self.recovered_batch,
                                              self.ask_missing_cover.get() and self.use_cover.get(), self.preferences()))
        if self.line_rows(line, rows) is None:
            return 0
        for row in rows:
            self.table.set(row, 'status', self.tr('waiting'))
            self.row_status[row] = 'waiting'
        self.messages.put(('log', self.tr('queue_joined', count=len(rows))))
        if getattr(self, 'progress', None) is not None:
            self.progress_total_set(len(self.active_rows))
        if getattr(self, 'batch_started', None) is None:
            self.start_estimate_clock(rows)
        else:
            self.batch_estimate = self.rows_estimate(list(dict.fromkeys(self.active_rows)), first_use=False)
        if not self.cancel.is_set():
            self.set_status('batch_running', completed=self.completed_jobs, total=len(self.active_rows),
                            active=len(self.running_jobs))
        self.update_queue_pill()
        return len(rows)

    def run_line(self, line):
        """The line's thread: runs it to its end, then the queue's and the reconversions' endings, and one message."""
        record = fatal = counts = None
        try:
            with run_priority.conversions(line.low_priority):
                units = line.run()
            if line.batch_side is not None and line.rows:
                try:
                    record = line.batch_side.finish(units, len(line.rows))
                except Exception as exc:
                    fatal = str(exc)
            if line.reconvert_side is not None:
                counts = line.reconvert_side.finish()
        except Exception as exc:
            fatal = str(exc)
        finally:
            self.stop_shared_source()
        queue_rows = bool(line.rows)
        if counts is None and not queue_rows:
            counts = {'success': 0, 'failed': 1, 'detail': fatal} if fatal else {'success': 0, 'failed': 0}
        # The events of 1.10.0 when the line held one kind; both ends at once otherwise.
        if queue_rows and line.reconvert_side is not None:
            self.messages.put(('line_done', record, fatal, counts))
        elif queue_rows:
            self.messages.put(('fatal', fatal) if fatal is not None else ('done', record))
        else:
            self.messages.put(('collection_done', counts))

    def line_finished(self, record=None, fatal=None, counts=None, queue_rows=True):
        """The line ended (drain): the window unlocks, then the queue's summary and the reconversions' line. True when
        the window closed (close after the running games)."""
        self.line = None
        self.busy = self.converting = False
        self.resume_conversions()       # never a suspended process left behind the line (and core_budget open again)
        if getattr(self, 'looking_up', False):
            self.busy = True            # a ROM lookup asked during the line still runs: it unlocks at its end
        self.progress_rest()
        from .core import reset_stop
        reset_stop()                    # the run is over, of the queue or of reconversions alone
        if queue_rows:
            self.batch_started = None       # the clock stops with the batch
            self.refresh_first_use()        # tools and engines built by this batch are ready now
            for index in self.running_jobs:
                row = self.active_rows[index]
                self.row_status[row] = 'waiting'
                self.table.set(row, 'status', self.tr('waiting'))
            self.running_jobs.clear()
        if counts is not None and self.compiled_view is not None:
            self.compiled_view.progress.stop()
            self.compiled_view.render()
            summary = self.tr('reconvert_summary', **counts)
            if counts.get('detail'):
                summary += ' · ' + counts['detail']
            self.compiled_view.status.set(summary)
        if self.close_when_idle:
            self.leave_discoveries_waiting()
            self.close()
            return True
        if not self.busy:
            self.set_controls(True)
        if queue_rows:
            if fatal is not None:
                self.set_status('fatal', error=log_text(fatal, self.language))
            elif record is not None:
                self.set_status('summary', **record)
                self.announce_finished(record)
        self.send_discoveries_soon()
        self.apply_dropped_covers()     # the images given during the run reach their games now
        self.update_queue_pill()
        self.start_deferred_reconversions()
        return False

    def start_deferred_reconversions(self):
        """Reconversions whose ROMs were found while the line was closing (gui_collection.begin_reconvert): they start
        now, as one new line, never beside the old one."""
        waiting, self.deferred_reconversions = getattr(self, 'deferred_reconversions', None) or [], []
        if waiting and self.busy:
            self.deferred_reconversions = waiting       # a ROM lookup still runs: its end joins or starts the line
            return
        for chosen, level in waiting:
            self.begin_reconvert(chosen, level)

    def batch_line(self, text):
        """A line of a running batch (batch.py and core.py write French): the log shows it in the player's language."""
        self.messages.put(('log', log_text(text, self.language)))

    def queue_counts(self):
        """The counter's two numbers, read from the real state: the games of the running line not finished yet
        (rows waiting or converting, reconversions waiting or running) and the front-end's box art still to search."""
        games = 0
        line = getattr(self, 'line', None)
        if line is not None:
            games = len(self.line_pending_rows()) + line.pending_tasks()
        covers = 0
        view = getattr(self, 'front_end_view', None)
        if view is not None:
            searching = getattr(view, 'searching', None)
            if searching:
                covers += max(0, searching[1] - searching[0])
            covers += sum(len(waiting) for _, waiting in getattr(view, 'search_queue', ()))
        return games, covers

    def update_queue_pill(self):
        """Called when what the counter counts changes (no timer of its own): hidden when there is nothing."""
        if getattr(self, 'queue_pill', None) is None:
            return
        games, covers = self.queue_counts()
        line = getattr(self, 'line', None)
        if games and line is not None:
            # The conversions' count (Arthur, 6 Dec 2026): the games running now, then finished / all of the line (the queue's
            # rows and the reconversions that joined it).
            running, finished, _ = line.task_counts()
            finished += self.completed_jobs
            counted = self.tr('queue_indicator', running=len(self.running_jobs) + running, done=finished,
                              total=finished + games)      # after Stop, the games that will not start leave the total
        else:
            counted = self.tr('queue_pill', count=games) if games else ''
        parts = ([counted] if counted else []) + ([self.tr('queue_pill_covers', count=covers)] if covers else [])
        if self.conversions_paused():
            # U13: « Pausing… » until every conversion waits (its processes suspended, or at a gate), then « Paused »
            parts.insert(0, self.tr('paused_word' if self.conversions_held() else 'pausing_word'))
        self.show_queue_pill(' · '.join(parts))

    # --- Pause (U13, Arthur's Q8; the lead's way of 7 December 2026: conversion_pause, no checkpoint, no stamp) ------------

    def conversions_paused(self):
        pause = getattr(self, 'conversion_pause', None)
        return pause is not None and pause.active

    def toggle_pause(self):
        """The panel's Pause button, then Resume: the running conversions' processes wait, their memory kept, and go on at
        once; no new game starts meanwhile. A minimised window changes nothing."""
        if self.conversions_paused():
            self.resume_conversions()
        elif self.busy and getattr(self, 'line', None) is not None and not self.cancel.is_set():
            self.pause_conversions()

    def conversions_held(self):
        """« Paused » (the lead's definition after the second review, R2): every process of the conversions is suspended (the
        last sweep found nothing more to take) and nothing new can start (core_budget holds the gates). A conversion inside its
        own Python code meanwhile (code generation) goes on until its next step, which then waits. Until then « Pausing… »."""
        pause = getattr(self, 'conversion_pause', None)
        return pause is not None and pause.settled()

    def pause_conversions(self):
        from .conversion_pause import Pause
        self.conversion_pause = Pause()
        self.conversion_pause.start()
        self.progress_rest()
        self.write_log([self.tr('paused_log')])
        self.pause_button_update()
        self.update_queue_pill()
        self.pause_watch()

    def pause_watch(self):
        """While paused, the indicator follows « Pausing… » to « Paused » (a conversion finishing a step in Python, a sweep)."""
        if not self.conversions_paused():
            return
        self.update_queue_pill()
        self.app.after(400, self.pause_watch)

    def resume_conversions(self):
        """Resume (the button, Stop, closing the window, the line's end): everything the pause suspended goes on."""
        pause = getattr(self, 'conversion_pause', None)
        if pause is None:
            return
        try:
            pause.stop()
        finally:
            self.conversion_pause = None     # dropped only once resumed (the review's N4)
        if getattr(self, 'line', None) is not None:
            self.progress.start()
            self.write_log([self.tr('resumed_log')])
        self.pause_button_update()
        self.update_queue_pill()

    def pause_button_update(self):
        """Pause while a line converts and Stop has not been asked, Resume while paused; its face and word follow."""
        button = getattr(self, 'pause_button', None)
        if button is None:
            return
        line = getattr(self, 'line', None)
        on = self.conversions_paused() or (line is not None and self.busy and not self.cancel.is_set())
        button.configure(state='normal' if on else 'disabled')
        if getattr(self, 'pause_face_shown', None) != self.conversions_paused():
            self.pause_face_shown = self.conversions_paused()
            self.panel_faces_update()           # the faces are drawn again only when Pause and Resume change places

    def set_controls(self, enabled):
        line = getattr(self, 'line', None)
        if enabled and line is not None:
            enabled = False     # a running line keeps the window locked; only its additions stay open (join_controls)
        for control in self.controls:
            control.configure(state='normal' if enabled else 'disabled')
        if self.options_panel is not None and self.options_panel.winfo_exists():
            for control, active_state in self.option_controls:
                control.configure(state=active_state if enabled else 'disabled')
            for system in self.feedback_importing:
                button = self.feedback_import_buttons.get(system)     # its machine's page may not be built (build_console_page)
                if button is not None and button.winfo_exists():
                    button.configure(state='disabled')
        # The credits stay open to visitors during a batch; the compiled games,
        # the help, the leaderboard and the account are not managed here.
        self.credits_button.configure(state='normal')
        self.start_button.configure(state='normal' if enabled else 'disabled')
        self.stop_button.configure(state='disabled' if enabled or (line is not None and self.cancel.is_set())
                                   else 'normal')
        self.update_retry_button()
        self.pause_button_update()
        self.language_field.configure(state='readonly' if enabled else 'disabled')
        self.system_field.configure(state='readonly' if enabled else 'disabled')
        self.update_output_controls()
        self.selection_changed()
        self.update_new_paths()
        self.render_disk_space()
        self.render_option_actions()
        self.join_controls()

    def join_controls(self):
        """While a line runs, Add ROMs and Add folder stay open as long as games may join it (not after Stop, not
        during a folder import). Nothing changes without a line."""
        if getattr(self, 'line', None) is None:
            return
        state = 'normal' if self.joinable() and not getattr(self, 'importing', False) else 'disabled'
        for name in ('add_roms_button', 'add_folder_button'):
            button = getattr(self, name, None)
            if button is not None:
                button.configure(state=state)

    def stop(self):
        """Ask how to stop, then do it. "Stop now": no more games start and the
        build or validation processes of the running conversions are killed;
        nothing is published before a conversion ends, so earlier exports stay
        as they were. "Wait for the running games": no more games start, the
        running ones finish. Closing the dialog changes nothing."""
        if not self.busy or self.cancel.is_set():
            return False
        choice = self.stop_dialog()
        if choice not in ('now', 'wait') or not self.busy:
            return False                # closing the dialog changes nothing: a paused batch stays paused
        # the stop first, the resume after (the review of 7 December 2026, S1): what waited for the resume sees the stop, so no
        # game that never ran starts; a suspended process is killed as well as a running one
        if choice == 'now' and getattr(self, 'stop_now', None) is not None:
            self.stop_now.set()
        self.cancel.set()
        if choice == 'now':
            from .core import stop_processes
            stop_processes()
        self.resume_conversions()       # letting the running games finish needs them running
        self.stop_button.configure(state='disabled')
        self.pause_button_update()
        line = getattr(self, 'line', None)
        if line is not None:
            line.wake()             # no unit or reconversion starts after this; rows not started stay waiting
            self.join_controls()
            self.update_queue_pill()
        self.set_status('stopping' if choice == 'now' else 'stopping_wait')
        return True

    def stop_dialog(self):
        """The two ways to stop: 'now', 'wait', or None when the dialog is
        closed (Escape, the window's close button)."""
        background = COLORS['panel']
        window = tk.Toplevel(self.app)
        window.withdraw()
        window.title(APP_NAME)
        window.configure(bg=background)
        window.resizable(False, False)
        window.transient(self.app)
        chosen = {'value': None}
        body = tk.Frame(window, bg=background, padx=22, pady=18,
                        highlightthickness=1, highlightbackground=COLORS['gold'])
        body.pack(fill='both', expand=True)
        tk.Label(body, text=self.tr('stop_title').upper(), bg=background, fg=COLORS['gold'],
                 font=(self.ui_font, 9, 'bold')).pack(anchor='w')
        # Closing the window comes here too: how long the batch has run against its usual time, so a long step
        # is not taken for a frozen conversion.
        running = self.stop_estimate_text()
        if running:
            tk.Label(body, text=running, bg=background, fg=COLORS['text'], font=(self.ui_font, 9),
                     wraplength=420, justify='left').pack(anchor='w', pady=(10, 0))
        def answer(value):
            chosen['value'] = value
            window.destroy()
        buttons = []
        for value, label, note in (('now', 'stop_now', 'stop_now_note'), ('wait', 'stop_wait', 'stop_wait_note')):
            option = tk.Frame(body, bg=background)
            option.pack(fill='x', pady=(14, 0))
            button = ttk.Button(option, text=self.tr(label),
                                style='Primary.TButton' if value == 'wait' else 'TButton',
                                command=lambda value=value: answer(value))
            button.pack(fill='x')
            tk.Label(option, text=self.tr(note), bg=background, fg=COLORS['muted'], font=(self.ui_font, 9),
                     wraplength=420, justify='left').pack(anchor='w', pady=(4, 0))
            buttons.append(button)
        window.bind('<Escape>', lambda event: window.destroy())
        window.update_idletasks()
        center_dialog(window, self.app, window.winfo_reqwidth(), window.winfo_reqheight(), measured=True)
        window.deiconify()
        window.grab_set()
        buttons[1].focus_set()
        self.app.wait_window(window)
        return chosen['value']

    def write_log(self, lines):
        """The log lines a turn of drain() gathered, written at once: one insert and one scroll (per line, `see` laid the whole
        panel out again: 3,000 lines of a batch held the window over a second, 27 November 2026). The panel keeps the last
        LOG_KEEP lines; every line of the session stays in session_log for problem reports."""
        if not lines:
            return
        session = getattr(self, 'session_log', None)
        if session is not None:
            session.extend(lines)
        self.end_welcome()      # the first real line clears the welcome for good
        self.log.configure(state='normal')
        self.log.insert('end', '\n'.join(lines) + '\n')
        count = int(self.log.index('end-1c').split('.')[0])
        if count > LOG_KEEP + LOG_KEEP // 10:      # a tenth over, so that a long batch deletes once in a while
            self.log.delete('1.0', f'{count - LOG_KEEP}.0')
        self.log.see('end')
        self.log.configure(state='disabled')
        if self.compiled_view is not None:
            self.compiled_view.show_log('\n'.join(lines[-LOG_SHOWN:]))
        lines.clear()

    def progress_pulse(self, maximum=1):
        """The window's small circle turns (one Tk timer, no loop) while a conversion runs, whichever view started it. The
        number of games waits in `progress_total` for the indicator's « done/total ». A circle already turning is left alone."""
        if getattr(self, 'progress', None) is None:
            return
        self.progress_total = max(1, maximum)
        self.progress.start()

    def progress_total_set(self, total):
        """The games of the running line changed (a game joined): kept for the indicator."""
        self.progress_total = max(1, total)

    def progress_count(self, done):
        """A game finished: the indicator's count follows (the circle keeps turning until the line ends)."""
        self.update_queue_pill()

    def progress_rest(self):
        """A conversion ended or was stopped: the circle stops."""
        if getattr(self, 'progress', None) is not None:
            self.progress.stop()

    def drain(self):
        lines = []
        started = time.perf_counter()
        more = False
        try:
            while True:
                if time.perf_counter() - started > DRAIN_BUDGET:
                    more = True                # the rest next turn: the window answers in between
                    break
                event = self.messages.get_nowait()
                kind = event[0]
                if kind == 'log':
                    lines.append(event[1])
                    continue
                self.write_log(lines)          # what came before this event, in order
                if kind == 'footer_progress':
                    # Only while the spinner turns (counting or sending).
                    if getattr(self, 'sending_count', 0) > 0:
                        self.footer_label.configure(text=event[1])
                elif kind == 'notice':
                    messagebox.showinfo(APP_NAME, event[1], parent=self.app)
                elif kind == 'prep_progress':
                    self.show_preparation(*event[1:])
                elif kind == 'drop':
                    self.drop_paths(event[1])
                elif kind == 'drop_blocked':
                    self.messages.put(('log', self.tr('drop_blocked')))
                elif kind == 'raise':
                    # A second start of this installation: show this window.
                    self.app.deiconify()
                    self.app.lift()
                    self.app.focus_force()
                    self.app.attributes('-topmost', True)
                    self.app.after(300, lambda: self.app.attributes('-topmost', False))
                elif kind == 'drop_error':
                    self.messages.put(('log', self.tr('drop_unavailable')))
                elif kind == 'start':
                    row = self.active_rows[event[1]]
                    self.running_jobs.add(event[1])
                    self.job_began(event[1])
                    self.table.set(row, 'status', self.row_running_text(event[1]))
                    self.row_status[row] = 'converting'
                    self.table.see(row)
                    self.update_queue_pill()
                    if not self.cancel.is_set():
                        self.set_status('batch_running', completed=self.completed_jobs,
                                        total=len(self.active_rows), active=len(self.running_jobs))
                elif kind == 'result':
                    row, result = self.active_rows[event[1]], event[2]
                    self.running_jobs.discard(event[1])
                    self.completed_jobs += 1
                    if result['status'] in ('existing', 'current') and self.results.get(row, {}).get('status') == 'success':
                        result = {**self.results[row], **result}
                    self.results[row] = result
                    self.table.set(row, 'video', self.video_display(self.items[row], result))
                    status_key = {'success': 'created', 'error': 'error', 'stopped': 'stopped',
                                  'duplicate': 'duplicate', 'unrecognized': 'unrecognized',
                                  'skipped': 'skipped', 'existing': 'existing', 'current': 'current'}[result['status']]
                    if result['status'] == 'success' and result.get('conversion_stage') == 'experimental':
                        status_key = 'created_experimental'
                    if result['status'] == 'success' and result.get('route_verdict'):
                        status_key = 'created_look'
                    text = (self.same_rom_text(row, result)
                            if result['status'] == 'duplicate' and result.get('duplicate_of')
                            else self.tr(status_key))
                    if result['status'] == 'error' and str(result.get('message') or '').strip():
                        # the short reason after « Error » (4 December 2026: a player saw only « Error »); the whole of it
                        # is in the row's conversion log (right-click)
                        text = f"{text}: {short_error(log_text(str(result['message']), self.language))}"
                    self.row_status[row] = status_key
                    if result.get('pending_install'):
                        self.row_status[row] = 'pending_install'
                        text = self.tr('pending_install')
                    self.table.set(row, 'status', text)
                    self.table.item(row, tags=('error',) if result['status'] in ('error', 'unrecognized', 'skipped') else (result['status'],))
                    self.progress_count(self.completed_jobs)
                    # A long batch (slow computer, big collection) also sends what it
                    # found so far, every SEND_EVERY seconds, so points do not wait for its end.
                    if result['status'] == 'success' and time.monotonic() - getattr(self, 'last_auto_send', 0) > SEND_EVERY:
                        self.send_new_discoveries()
                    if not self.cancel.is_set():
                        self.set_status('batch_running', completed=self.completed_jobs,
                                        total=len(self.active_rows), active=len(self.running_jobs))
                    self.selection_changed()
                elif kind in ('done', 'fatal', 'line_done'):
                    if kind == 'line_done':
                        record, fatal, counts = event[1:]
                    else:
                        record, fatal, counts = (event[1], None, None) if kind == 'done' else (None, event[1], None)
                    if self.line_finished(record, fatal, counts):
                        return
                elif kind == 'queue_changed':
                    self.update_queue_pill()
                elif kind == 'update_check':
                    if len(event) > 2:
                        self.manual_check_done(event[1], event[2])
                    else:
                        self._offer_update(event[1])
                elif kind == 'update_news':
                    self.apply_update_news(*event[1:])
                elif kind == 'base_updated':
                    self.base_update_done(event[1], event[2])
                elif kind == 'update_ready':
                    self.write_log(lines)
                    self._start_prepared_update(event[1], event[2])
                    return
                elif kind == 'update_error':
                    self._update_error(event[1])
                elif kind == 'feedback_import':
                    system, report, error = event[1:]
                    self.feedback_importing.discard(system)
                    button = self.feedback_import_buttons.get(system)
                    if button is not None and button.winfo_exists():
                        button.configure(state='disabled' if self.busy or self.updating else 'normal')
                    if error:
                        self.feedback_status[system].set(self.tr('feedback_import_error'))
                        self.messages.put(('log', f'Gameplay feedback ({system}): {error}'))
                    else:
                        self.feedback_status[system].set(self.tr('feedback_import_summary',
                            **report, kib=report['bytes']/1024))
                elif kind == 'disk_space_measured':
                    token, projects, error = event[1:]
                    # Only the latest measurement of the open options counts.
                    if token is getattr(self, 'disk_cancel', None) and not token.is_set():
                        self.disk_state = ({'phase': 'error', 'error': error} if error else
                                           {'phase': 'measured', 'projects': projects})
                        self.render_disk_space()
                elif kind == 'disk_space_freed':
                    outcome, error = event[1:]
                    self.busy = False
                    self.set_controls(True)
                    self.disk_state = ({'phase': 'error', 'error': error} if error else
                                       {'phase': 'done', 'outcome': outcome})
                    self.render_disk_space()
                elif kind == 'tools_space_measured':
                    token, folders, error = event[1:]
                    if token is getattr(self, 'tools_cancel', None) and not token.is_set():
                        self.tools_state = ({'phase': 'error', 'error': error} if error else
                                            {'phase': 'measured', 'folders': folders})
                        self.render_disk_space()
                elif kind == 'tools_space_removed':
                    outcome, error = event[1:]
                    self.busy = False
                    self.set_controls(True)
                    self.tools_state = ({'phase': 'error', 'error': error} if error else
                                        {'phase': 'done', 'outcome': outcome})
                    self.render_disk_space()
                    self.measure_disk_space()      # the per-game folders went with .build
                elif kind == 'collection_changed':
                    if self.compiled_view is not None:self.compiled_view.render()
                elif kind == 'knowledge_done':
                    self.knowledge_done(event[1], event[2])
                elif kind == 'player':
                    self.player_read(event[1], event[2])
                elif kind == 'sources_ready':
                    self.finish_source_lookup(*event[1:])
                elif kind == 'rom_folder_searched':
                    self.finish_folder_search(*event[1:])
                elif kind == 'collection_quiet':
                    self.collection_refreshing = False
                    if event[1] and self.compiled_view is not None:self.compiled_view.render()
                    self.update_new_paths()
                elif kind == 'collection_done':
                    if self.line_finished(counts=event[1], queue_rows=False):
                        return
                elif kind == 'first_use':
                    self.first_use_ready(event[1])
                elif kind == 'announcement':
                    self.welcome_announcement(event[1])
                elif kind == 'cover_missing':
                    self.cover_missing(*event[1:])
                elif kind == 'cover_drop':
                    self.cover_drop_paths(event[1])
                elif kind == 'cover_title_done':
                    self.cover_title_done(*event[1:])
                elif kind == 'cover_drop_error':
                    self.messages.put(('log', self.tr('cover_ask_no_drop')))
                elif kind == 'reconverted':
                    self.cover_reconverted(*event[1:])
                elif kind == 'cover_applied':
                    self.cover_applied(event[1])
                elif kind == 'auto_sent':
                    self.auto_sent(event[1], event[2])
                elif kind == 'report_sent':
                    self.report_sent(event[1], event[2])
                elif kind == 'report_kept':
                    self.report_kept(event[1])
                elif kind == 'kept_reports':
                    self.kept_reports_done(event[1])
        except queue.Empty:
            pass
        self.write_log(lines)
        for row, result in self.results.items():
            if result.get('pending_install') and not is_pending(Path(result['executable'])):
                result['pending_install'] = False
                self.row_status[row] = 'created_look' if result.get('route_verdict') else 'created'
                self.table.set(row, 'status', self.tr(self.row_status[row]))
                self.selection_changed()
        self.app.after(1 if more else 100, self.drain)

    def play(self):
        """Start the one selected game that was converted (no button or menu entry of conversion mode calls it any more, 6 Dec
        2026: Play lives in Compiled Games; it stays the one place the queue launches a game, with its settings profile)."""
        rows = self.table.selection()
        if self.busy or len(rows) != 1:
            return
        if self.results.get(rows[0], {}).get('pending_install'):
            self.set_status('pending_install')
            return
        executable = self.results.get(rows[0], {}).get('executable')
        if executable:
            path = Path(executable)
            try:
                # A game of the library ticked for custom settings starts on its profile (game_profiles.py).
                self.queue_game = (subprocess.Popen([str(path)], cwd=path.parent, env=self.game_environment_for(path),
                                                    creationflags=run_priority.player_flags()),
                                   os.path.normcase(os.path.abspath(path)))
            except OSError as exc:
                messagebox.showerror(APP_NAME, str(exc))

    def open_output(self):
        path = Path(self.output.get()).expanduser().resolve()
        path.mkdir(parents=True, exist_ok=True)
        open_local(path)

    def remember_export(self, result, preferences):
        if result.get('status') not in ('success','current','existing') or not result.get('report'):return
        from .compiled_games import game_from_report, refresh
        # Called by the conversion worker, before its result/done events. A
        # close-after-current-games cannot kill a late inventory writer.
        try:
            game = game_from_report(Path(result['report']),Path(result['executable']).parent,
                                    source=result.get('rom',''))
            self.compiled_inventory.remember(refresh(game,preferences))
            self.compiled_inventory.save()
            self.messages.put(('collection_changed',))
            self.note_conversion(result, game)
        except (OSError,ValueError,TypeError,KeyError):pass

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
        except Exception:
            pass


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
        self.line, self.taken = None, 0       # the line, and how many of `items` it took (the journal holds those only)
        self.started = time.perf_counter()
        # A selected-only conversion must leave the other recovered rows
        # recoverable, including after a later window close or crash.
        self.recovered_indices = {}
        if recovered is not None:
            for index, row in enumerate(recovered.definition['items']):
                if str(index) not in recovered.done:
                    # By file and game: two games of one archive share a path (docs/ARCHITECTURE.md, « Variants »).
                    self.recovered_indices.setdefault((row['path'], row.get('variant', '')), []).append(index)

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
                self.window.messages.put(('log', self.window.tr('queue_save_failed')))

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
                        item = self.items[index]
                        for saved_index in self.recovered_indices.get((str(item.path), item.variant), []):
                            self.recovered.result(saved_index, value)
                except (OSError, ValueError):
                    self.checkpoint_failed = True
                    window.messages.put(('log', window.tr('queue_save_failed')))
            window.remember_export(value, self.inventory_preferences)
            if self.ask_covers:
                window.check_missing_cover(self.rows[index], value)
        window.messages.put((kind, index, value))

    def convert_unit(self, indices, forward, first):
        """One unit of the line: the batch chosen with Convert (`first`, the call of 1.10.0: a failure there ends the
        run as before), or rows that joined it: a failure there is the failure of those rows only (error results with
        its message); the run, its first rows and its summary go on."""
        if first:
            return self._convert_unit(indices, forward, first)
        ended = set()

        def tracked(kind, local, value):
            if kind == 'result':
                ended.add(local)
            forward(kind, local, value)
        try:
            return self._convert_unit(indices, tracked, first)
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            self.window.messages.put(('log', message))
            for local, index in enumerate(indices):
                if local not in ended:
                    item = self.items[index]
                    tracked('result', local, {'rom': str(item.path), 'title': item.title, 'system': item.system,
                                              'sha256': item.sha256, 'status': 'error', 'message': message})
            return unit_record([self.results.get(index) for index in indices])

    def _convert_unit(self, indices, forward, first):
        from .queue_state import convert_in_groups
        window, settings = self.window, self.settings
        options, use_shared = settings['options'], settings['use_shared']
        self.save_rows()
        items = [self.items[index] for index in indices]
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
            **options, shared_paths=self.shared,
            emit=window.batch_line, on_event=forward)

    def finish(self, units, count):
        """The run's record, then what followed a batch in 1.10.0 (shared paths set aside, journal, game language).
        A run nothing joined keeps its unit's own record and file; otherwise one record for every row of the run
        (queue_state.merge_records), written once."""
        window, settings = self.window, self.settings
        items = self.items[:count]
        try:
            failure = next((unit.error for unit in units if unit.error is not None), None)
            if failure is not None:
                raise failure
            if len(units) == 1 and len(units[0].entries) == count:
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
                    window.messages.put(('log', window.tr('queue_save_failed')))
            if self.recovered is not None and not self.recovered.pending_items():
                try:
                    self.recovered.discard()
                    window.recovered_batch = None
                except OSError:
                    window.messages.put(('log', window.tr('queue_save_failed')))
            for folder in {Path(game['executable']).parent for game in record['games']
                           if game['status'] == 'success'}:
                save_game_language(folder, window.language)
                # D61: a choice made in a game's F2 stays. The window's choice as the run started (run_settings, Tk's
                # thread): Tk is never called from this thread (« main thread is not in main loop »)
                save_game_pad_light(folder, settings.get('pad_light'), keep=True)
            return record
        finally:
            if self.journal is not None:
                self.journal.close()


def unit_record(results):
    """The record of a joined unit that failed: its rows' results counted as convert_batch counts them (merge_records
    adds it to the others)."""
    games = [result for result in results if result is not None]
    count = lambda status: sum(result['status'] == status for result in games)
    return {'requested': len(results), 'games': games, 'cancelled': False,
            'pending': len(results) - len(games) + count('stopped'), 'stopped': count('stopped'),
            'succeeded': count('success'), 'failed': count('error'), 'unrecognized': count('unrecognized'),
            'skipped': count('skipped'), 'duplicates': count('duplicate'), 'existing': count('existing'),
            'current': count('current'),
            'pending_installations': sum(bool(result.get('pending_install')) for result in games)}
