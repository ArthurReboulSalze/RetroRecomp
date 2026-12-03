"""Sharing discoveries: knowledge export and import, the shared base and sending."""
from __future__ import annotations

import json
from pathlib import Path
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from .dialogs import popup_menu
from . import online, shared_batch
from .paths import APP_NAME
from .themes import PALETTE as COLORS
from .gui_common import BUSY_SEND_RETRY, SENDING_AVAILABLE, SEND_EVERY
from . import tk_later


def _bold_menu_font(menu):
    """The menu's own font in bold (the platform's menu font, so the entry keeps the size of the others)."""
    try:
        actual = menu.tk.call('font', 'actual', menu.cget('font'))
        options = dict(zip(actual[::2], actual[1::2]))
        return (str(options['-family']), int(options['-size']), 'bold')
    except (tk.TclError, KeyError, ValueError):
        return ('TkMenuFont', 9, 'bold')


class SharingMixin:
    """Sharing discoveries: knowledge export and import, the shared base and sending."""

    def knowledge_menu(self):
        menu = tk.Menu(self.app, tearoff=False, bg=COLORS['button'], fg=COLORS['text'],
                       activebackground=COLORS['selected'], activeforeground=COLORS['gold_hover'])
        # The owner's request of 28 November 2026: the sync with the shared base is what players come for, so it is the
        # first entry, in gold and bold; the file import and export follow below the separator.
        if not SENDING_AVAILABLE:
            # Sending arrives with the web service.
            menu.add_command(label=self.tr('knowledge_export_web'), state='disabled')
        else:
            # One entry both ways: the local base first, then this account's discoveries.
            menu.add_command(label=self.tr('knowledge_sync'), command=self.sync_shared_base,
                             foreground=COLORS['gold'], font=_bold_menu_font(menu))
            # Signing out lives in the header (and Options); signing in stays
            # here too, next to the send that needs it.
            if not online.account():
                menu.add_command(label=self.tr('knowledge_sign_in'), command=self.sign_in_dialog)
        menu.add_separator()
        menu.add_command(label=self.tr('knowledge_import'), command=self.import_knowledge)
        menu.add_command(label=self.tr('knowledge_export'), command=self.export_knowledge)
        button = self.knowledge_button
        popup_menu(menu, button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def knowledge_task(self, callback, status='knowledge_working'):
        """File work runs off Tk; the result comes back as one message."""
        self.busy = True
        self.set_controls(False)
        self.messages.put(('log', self.tr(status)))
        if self.compiled_view is not None:
            self.compiled_view.progress.start(15)
            self.compiled_view.status.set(self.tr(status))
        def worker():
            try:
                # An automatic send after a batch finishes first.
                with self.knowledge_lock:
                    outcome = callback()
                self.messages.put(('knowledge_done', outcome, None))
            except Exception as exc:self.messages.put(('knowledge_done', None, str(exc) or type(exc).__name__))
        threading.Thread(target=worker, daemon=True).start()

    def export_knowledge(self):
        """Count the discoveries first; ask where to save only if there are some."""
        if self.busy or self.updating:return
        self.collect_discoveries('collect')

    def collect_discoveries(self, kind):
        """Collect the shareable discoveries off Tk; `kind` tells knowledge_done
        whether they go to a file ('collect') or to the shared base ('send_collect')."""
        games = self.compiled_inventory.snapshot()
        if not games:
            messagebox.showinfo(APP_NAME, self.tr('knowledge_export_empty'), parent=self.app)
            if self.closing_send:self.close()
            return
        self.cancel.clear()
        collect = self.discoveries_collector(self.cancel)
        # The gold spinner turns while counting; its line follows the progress.
        self.counting = True
        self.sending_started('knowledge_counting')
        self.knowledge_task(lambda: (kind, collect()), 'knowledge_counting')

    def discoveries_collector(self, cancel):
        """A function collecting the shareable discoveries off Tk (base_sync.discoveries_collector, the one the command
        line uses too); the Tk values it needs are read now, on the Tk thread."""
        from .base_sync import discoveries_collector
        from .compiled_games import Game
        # Qualified games whose source moved are found like for Reconvert.
        known = [Game('', i.system, i.sha256, i.title, source=str(i.path)) for i in self.items.values() if i.system and i.sha256]
        last = [0.0]
        def progress(stage, done, total):
            now = time.monotonic()
            if stage == 'games' and done and now - last[0] < 0.2:
                return
            last[0] = now
            key = 'counting_roms' if stage == 'roms' else 'counting_games'
            self.messages.put(('footer_progress', self.tr(key, done=done, total=total)))
        # The diagnostic line is a plain line of the log, not translated.
        return discoveries_collector(self.compiled_inventory, self.preferences(), known, cancel, progress,
                                     log=lambda text: self.messages.put(('log', text)))

    def send_knowledge(self, closing=False):
        """Send the discoveries the shared base has not received from this
        account yet; with `closing`, the window closes once it is done."""
        if self.busy or self.updating:return
        self.closing_send = closing
        if not online.account() and not self.sign_in_dialog():
            if closing:self.close()
            return
        self.collect_discoveries('send_collect')

    def online_message(self, error):
        if isinstance(error, online.ServiceConnectionError):
            return self.tr('online_unreachable')
        known = {'invalid_code': 'online_invalid_code', 'invalid_email': 'online_invalid_email',
                 'rate_limited': 'online_rate_limited', 'quota': 'online_rate_limited',
                 'terms_required': 'online_terms_needed', 'too_large': 'online_report_too_large',
                 'invalid_report': 'online_report_invalid', 'unauthorized': 'online_signed_out',
                 'pseudonym_taken': 'online_pseudonym_taken', 'invalid_pseudonym': 'online_pseudonym_invalid',
                 'verify': 'base_error_verify', 'no_path': 'base_error_nopath', 'no_base': 'base_error_nobase',
                 'unavailable': 'base_error_unavailable', 'format': 'base_error_format'}
        reason = getattr(error, 'reason', '') or type(error).__name__
        if reason == 'converter_outdated':
            # The service names the oldest version it accepts uploads from.
            minimum = online.minimum_converter(error, ask=False)
            return self.tr('online_outdated_min', minimum=minimum) if minimum else self.tr('online_outdated')
        return self.tr(known[reason]) if reason in known else self.tr('online_refused', reason=reason)

    def upload_discoveries(self, pending):
        """Worker side of a send: a summary, or {'error': text} to report."""
        try:
            return online.send(pending)
        except (online.ServiceError, online.ServiceConnectionError) as error:
            return {'error': self.online_message(error)}

    def service_problem(self, error):
        """A service or file error in one short, translated phrase."""
        if isinstance(error, (online.ServiceError, online.ServiceConnectionError)):
            return self.online_message(error)
        named = shared_batch.base_problem(error, self.tr)
        if named:
            return named
        return str(error) or type(error).__name__

    # --- The shared base around each batch -----------------------------------

    def prepare_shared_paths(self, keys, enabled, quiet=False):
        """Worker side, before a batch: the shared base for these ROMs
        ('system:identity'). The local base applies whatever the option says
        (its qualified paths replace what the executable used to embed); with
        the option on it is first brought up to date, at most once a day, and
        a signed-in player also fetches the paths found since. Said in a few
        log lines. A failure leaves the conversions as they would be offline.
        `quiet` leaves out the lines that say nothing came. A batch's own
        preparation (not quiet) says where its long steps stand
        (preparation_progress)."""
        progress = None if quiet else self.preparation_progress()
        try:
            outcome = shared_batch.prepare(keys, enabled, progress)
        finally:
            if progress is not None and progress.told:
                self.messages.put(('prep_progress', None, 0, 0))     # the end: the step's log line, the status back
        summary, error = outcome['summary'], outcome['error']
        if isinstance(error, online.UpdateStopped):
            return outcome['paths']            # « Stop now »: the batch ends here, nothing failed
        self.log_published_base(outcome.get('base'), summary, error, quiet)
        if error is not None:
            self.messages.put(('log', self.tr('shared_unavailable', error=self.service_problem(error))))
        elif summary and summary['roms']:
            self.messages.put(('log', self.tr('shared_received', games=summary['roms'], records=summary['records'],
                                              observations=summary['observations'])))
        if error is None and summary and summary.get('deferred'):
            # The imported banks are full: what fitted, in the batch's order; the others keep their cursors.
            self.messages.put(('log', self.tr('shared_full', taken=summary['served'] - summary['deferred'],
                                              total=summary['served'])))
        if error is None and summary:
            self.log_left_out(summary.get('dropped'))
        elif summary and summary['asked'] and not quiet:
            self.messages.put(('log', self.tr('shared_nothing')))
        return outcome['paths']

    # --- Where a batch's preparation stands (Arthur, 1 December 2026: 1,300 cartridges showed only « Conversion des
    # ROM » for ten minutes) ------------------------------------------------------------------------------------------
    # The worker calls the returned function at each step (online.prepare_batch): at most one message every
    # PREP_EVERY seconds reaches the window, plus every change of step and every step's end; the window's thread shows
    # it in the status line (prep_<step>, with its counts) and writes one log line for each step that took a second
    # or more, with its time. No thread of its own.

    PREP_EVERY = 0.2
    PREP_LOGGED = 1.0
    # The steps of an update of the base (online.update_base: the Update button, Knowledge › Sync, a batch's preparation;
    # 2 December 2026: 30 silent seconds) come first.
    PREP_STEPS = (*shared_batch.BASE_STEPS, 'base', 'base_import', 'fetch', 'fetch_more', 'import', 'merge', 'save')

    # Where the base's update may stop: all its steps but its end, when the new base is already in use.
    STOPPING_STEPS = frozenset(shared_batch.BASE_STEPS) - {'base_done'}

    def base_stop_asked(self):
        """Worker side: the window is closing during an update, or « Stop now » was chosen in a batch's preparation."""
        closing, now = getattr(self, 'stop_update', None), getattr(self, 'stop_now', None)
        return bool(closing is not None and closing.is_set()
                    or getattr(self, 'converting', False) and now is not None and now.is_set())

    def preparation_progress(self):
        last = {'stage': None, 'at': 0.0}

        def progress(stage, done, total):
            if stage in self.STOPPING_STEPS and self.base_stop_asked():
                raise online.UpdateStopped()
            now = time.monotonic()
            if stage == last['stage'] and done < total and now - last['at'] < self.PREP_EVERY:
                return
            last.update(stage=stage, at=now)
            progress.told = True
            self.messages.put(('prep_progress', stage, done, total))
        progress.told = False
        return progress

    def update_base_told(self):
        """Worker side: online.update_base, its steps shown like a batch's preparation, whatever ends it."""
        progress = self.preparation_progress()
        try:
            return online.update_base(progress)
        except online.UpdateStopped:
            return {'version': None, 'previous': None, 'downloaded_bytes': 0, 'source': None, 'error': 'stopped'}
        finally:
            if progress.told:
                self.messages.put(('prep_progress', None, 0, 0))

    def show_preparation(self, stage, done, total):
        """Tk's thread: one preparation message (stage None: the preparation is over)."""
        now = time.monotonic()
        current = getattr(self, 'prep_step', None)
        if current is not None and current[0] != stage:
            step, started, step_done, step_total = current
            seconds = now - started
            if seconds >= self.PREP_LOGGED:
                # A step of the base's update ends with its own last count: one that failed says how far it went.
                reached = step_done if step in shared_batch.BASE_STEPS else step_total
                figures = shared_batch.step_figures(step, reached, step_total)
                self.write_log([self.tr('prep_took', step=self.tr('prep_' + step, **figures), seconds=round(seconds))])
            self.prep_step = None
        if stage == 'base_plan':
            self.write_log([shared_batch.plan_line(done, total, self.tr)])
            return
        if stage == 'base_done':
            if not (self.cancel.is_set() and getattr(self, 'converting', False)):
                self.set_status('base_updated', version=done, size=self.byte_size(total))
            return
        if stage is None:
            # The status the batch had before: unless something else has replaced it meanwhile.
            saved = getattr(self, 'prep_saved_status', None)
            if saved is not None and str(self.status_key).startswith('prep_'):
                self.set_status(saved[0], **saved[1])
            self.prep_saved_status = None
            return
        if stage not in self.PREP_STEPS:
            return
        if getattr(self, 'prep_step', None) is None:
            self.prep_step = (stage, now, done, total)
        else:
            self.prep_step = (stage, self.prep_step[1], done, total)
        if self.cancel.is_set() and getattr(self, 'converting', False):
            return                          # « Stopping » stays (a batch stopped earlier leaves its flag up)
        if getattr(self, 'prep_saved_status', None) is None and not str(self.status_key).startswith('prep_'):
            self.prep_saved_status = (self.status_key, dict(self.status_values))
        figures = shared_batch.step_figures(stage, done, total)
        self.set_status('prep_' + stage, **figures)
        if getattr(self, 'syncing', False) and self.compiled_view is not None:
            self.compiled_view.status.set(self.tr('prep_' + stage, **figures))      # Knowledge › Sync shows there too

    def shared_rom_keys(self, entries, options):
        """The shared base's names for the ROMs of a batch (shared_batch.rom_keys)."""
        return shared_batch.rom_keys(entries, (options or {}).get('ng_bios'))

    def start_shared_source(self, enabled, keys, systems):
        """For the length of a batch with Neo Geo games: a cartridge prepared
        during it asks the shared base once, quietly (shared_batch.start_source)."""
        shared_batch.start_source(lambda more: self.prepare_shared_paths(more, enabled, quiet=True), keys, systems)

    def stop_shared_source(self):
        shared_batch.stop_source()

    def log_published_base(self, base, summary, error, quiet=False):
        """The shared base's outcome for this batch in log lines: an update
        that came in, no base and no connection (also as a notice, once per
        session: every game is discovered in full), the local base used because
        there was no connection, its number and the games received, nothing
        new (left to the signed-in sync's own line when there is one), a format
        this version cannot read, and the problem that stopped it, if any.
        Nothing when there is no base and nothing was asked of it. The notice
        is given once per session (shared_batch.base_lines)."""
        for kind, text in shared_batch.base_lines(base, summary, error, self.tr, self.service_problem, quiet):
            if kind == 'notice':
                if getattr(self, 'base_notice_given', False):
                    continue
                self.base_notice_given = True
            self.messages.put((kind, text))

    @staticmethod
    def byte_size(count):
        return shared_batch.byte_size(count)

    # --- The shared base on demand ---------------------------------------------

    def sync_shared_base(self):
        """Knowledge › Sync: bring the local base up to the service's latest
        version (off Tk), then, once signed in, send this account's new
        discoveries (knowledge_done chains the send). Signed out, only the
        base is updated; the result says how to send too."""
        if self.busy or self.updating:
            return
        self.syncing, self.sync_line = True, ''
        self.knowledge_task(lambda: ('base_updated', self.update_base_told()), 'base_update_working')

    def base_update_line(self, result):
        """The short result line of `update_base`."""
        if result.get('error') == 'room' and 'needed_bytes' in result:
            return self.tr('base_update_failed', error=shared_batch.room_sentence(result['needed_bytes'], result['free_bytes'], self.tr))
        if result.get('error'):
            reason = {'offline': 'online_unreachable', 'unavailable': 'base_error_unavailable',
                      'no_base': 'base_error_nobase', 'no_path': 'base_error_nopath', 'format': 'base_error_format',
                      'verify': 'base_error_verify', 'disk': 'base_error_disk', 'room': 'base_error_disk',
                      'too_large': 'base_error_toolarge'}.get(result['error'], 'online_refused')
            problem = self.tr(reason, reason=result['error']) if reason == 'online_refused' else self.tr(reason)
            return self.tr('base_update_failed', error=problem)
        if result.get('source'):
            return self.tr('base_updated', version=result['version'],
                           size=self.byte_size(result.get('downloaded_bytes', 0)))
        return self.tr('base_up_to_date', version=result['version'])

    def forget_rejected_shared(self, shared, results):
        """Shared paths a batch set aside after they broke a conversion no
        longer allow a quick check for that ROM."""
        shared_batch.forget_rejected(shared, results)

    def sending_started(self, key='sending_discoveries'):
        """While discoveries (or a report) travel to the server, the status
        line's green dot becomes a small turning gold circle and the line says so."""
        self.sending_count = getattr(self, 'sending_count', 0) + 1
        if self.sending_count > 1 or not hasattr(self, 'status_dot'):
            return
        self.footer_label.configure(text=self.tr(key))
        def turn(angle=0):
            if self.sending_count <= 0:
                return
            dot = self.status_dot
            dot.delete('spinner')
            dot.itemconfigure('dot', state='hidden')
            dot.create_arc(1, 1, 11, 11, start=angle, extent=270, style='arc', outline=COLORS['gold'],
                           width=2, tags='spinner')
            self.spin_after = tk_later.later(dot, 60, turn, (angle - 30) % 360)
        turn()

    def sending_finished(self):
        self.sending_count = max(0, getattr(self, 'sending_count', 0) - 1)
        if self.sending_count or not hasattr(self, 'status_dot'):
            return
        tk_later.cancel(self.status_dot, getattr(self, 'spin_after', None))
        self.status_dot.delete('spinner')
        self.status_dot.itemconfigure('dot', state='normal')
        self.footer_label.configure(text=self.tr('footer'))

    def send_new_discoveries(self):
        """After a batch, signed in with the option on: send the discoveries the
        shared base has not received from this account, then their claims, in
        a worker. Failures only reach the log; the games stay pending for the
        next batch. Never during an update; the window stays usable."""
        if (not SENDING_AVAILABLE or getattr(self, 'updating', False) or getattr(self, 'auto_sending', True)
                or not self.send_after_batch.get() or not online.account()):
            return
        collect = self.discoveries_collector(threading.Event())
        self.auto_sending = True
        self.last_auto_send = self.last_sent_at = time.monotonic()
        self.sending_started()
        def worker():
            try:
                with self.knowledge_lock:
                    summary = online.send_after_batch(collect)
                self.messages.put(('auto_sent', summary, None))
            except Exception as exc:
                self.messages.put(('auto_sent', None, exc))
        threading.Thread(target=worker, daemon=True, name='retro-recomp-send').start()

    def send_discoveries_soon(self):
        """After a batch: send now, or, when the last send is under SEND_EVERY
        old, once that much time has passed. Many short batches in a row then
        make one send every SEND_EVERY, not one each."""
        last = getattr(self, 'last_sent_at', None)
        wait = 0 if last is None else SEND_EVERY - (time.monotonic() - last)
        if wait <= 0:
            self.send_new_discoveries()
        elif getattr(self, 'deferred_send', None) is None:
            self.discoveries_waiting = True
            self.deferred_send = self.app.after(int(wait * 1000) + 1000, self.deferred_send_due)

    def deferred_send_due(self):
        self.deferred_send = None
        if self.converting:
            return   # a running batch sends what it finds itself (every SEND_EVERY and at its end)
        if self.busy:
            # An import, an export, a send by hand or a ROM search: the send waits for it.
            self.deferred_send = self.app.after(BUSY_SEND_RETRY * 1000, self.deferred_send_due)
            return
        self.send_new_discoveries()

    def manual_send_done(self):
        """Knowledge › Send (or the closing card's "Send and close") went
        through: it was this window's send. The send waiting for SEND_EVERY is
        dropped, the spacing starts again and nothing waits for the next start,
        so closing never sends a second time."""
        if self.deferred_send is not None:
            try:
                self.app.after_cancel(self.deferred_send)
            except (tk.TclError, ValueError):
                pass
            self.deferred_send = None
        self.last_sent_at = time.monotonic()
        self.discoveries_waiting = False

    def leave_discoveries_waiting(self):
        """The window closes at the end of a batch, before the batch's own
        send: with the option on and an account, the next start sends."""
        if SENDING_AVAILABLE and self.send_after_batch.get() and online.account():
            self.discoveries_waiting = True

    def send_option_changed(self, *_):
        """The send option turned off: nothing waits for the next start."""
        try:
            enabled = self.send_after_batch.get()
        except tk.TclError:
            return
        if not enabled:
            self.discoveries_waiting = False

    def auto_sent(self, summary, error):
        self.auto_sending = False
        self.sending_finished()
        if error is None:
            self.discoveries_waiting = False
        if error is not None:
            self.messages.put(('log', self.tr('auto_send_failed', error=self.service_problem(error))))
            return
        claims = (summary or {}).get('claims') or {}
        if (summary or {}).get('games'):
            text = self.tr('auto_send_done', games=summary['games'])
            if claims.get('new'):
                text += ' ' + self.tr('knowledge_send_new', count=claims['new'])
            if claims.get('converted'):
                text += ' ' + self.tr('knowledge_send_converted', count=claims['converted'])
            self.messages.put(('log', text))
        if (summary or {}).get('claims_refused'):
            self.messages.put(('log', self.tr('claims_refused', reason=', '.join(summary['claims_refused']))))
        if (summary or {}).get('games') or claims:
            self.read_after_send()

    def read_after_send(self):
        """A send's claims were taken: new points (and coins) at once, and the
        first reading started from now on (not one already running, which
        predates the claims) says how many games wait for their reward."""
        self.report_queued = self.player_generation + 1
        self.refresh_player(force=True)

    def log_queued(self, data, generation):
        """After a send, once the account was read by a reading started after
        it: how many converted games wait for their reward (beyond the
        service's games per day), credited on the following days. Nothing from
        an older service or with none waiting."""
        wanted = self.report_queued
        if wanted is None or generation < wanted:
            return
        self.report_queued = None
        count, days = online.queued_conversions((data or {}).get('profile'))
        if count:
            days = max(1, days)
            text = self.tr('conversions_queued' if count > 1 else 'conversions_queued_one', count=self.count_text(count),
                           wait=self.tr('conversions_wait_days' if days > 1 else 'conversions_wait_day',
                                        days=self.count_text(days)))
            self.messages.put(('log', text))

    def import_knowledge(self):
        """Check the chosen file first; import only unknown discoveries."""
        if self.busy or self.updating:return
        from .knowledge_exchange import SUFFIX, preview_import
        name = filedialog.askopenfilename(parent=self.app, title=self.tr('knowledge_import'),
            filetypes=[(self.tr('knowledge_file'), '*' + SUFFIX)])
        if name:self.knowledge_task(lambda:('preview', (Path(name), preview_import(Path(name)))),
                                    'knowledge_checking')

    def knowledge_done(self, outcome, error):
        self.busy = False
        self.set_controls(True)
        if getattr(self, 'counting', False):
            self.counting = False
            self.sending_finished()
        if self.manual_sending:
            self.manual_sending = False
            self.sending_finished()
        if self.compiled_view is not None:self.compiled_view.progress.stop()
        if self.closing_anyway():
            self.update_stopped()
            return
        if error:
            text = self.tr('knowledge_failed', error=error)
            self.messages.put(('log', text))
            if self.compiled_view is not None:self.compiled_view.status.set(text)
            messagebox.showerror(APP_NAME, text, parent=self.app)
            self.syncing, self.sync_line = False, ''
            if self.closing_send:self.close()
            return
        kind, summary = outcome
        if kind == 'base_updated':
            line, syncing = self.base_update_line(summary), getattr(self, 'syncing', False)
            self.syncing = False
            if not syncing or summary.get('error') == 'offline':
                self.knowledge_report(line)   # offline, the send would fail the same way
            elif not online.account():
                self.knowledge_report(line + '\n\n' + self.tr('knowledge_sync_signin'))
            else:
                self.messages.put(('log', line))
                self.sync_line = line
                self.closing_send = False
                self.collect_discoveries('send_collect')
            return
        # A sync shows its base line once, with the send's question or result.
        sync_line, self.sync_line = getattr(self, 'sync_line', ''), ''
        base_line = sync_line + '\n\n' if sync_line else ''
        if kind == 'send_collect':
            pending = online.pending(summary)
            if not pending['games']:
                if self.closing_send:self.close()
                else:self.knowledge_report(base_line + self.tr('knowledge_send_none'))
                return
            detail = (base_line + self.tr('knowledge_send_found', games=pending['games'],
                                          consoles=len(pending['consoles']))
                      + '\n\n' + self.tr('knowledge_scope'))
            # On the closing card the player already chose to send. Conversions
            # alone (no new path) are no achievement: a plain question then.
            if (self.closing_send
                    or (self.achievement(pending['discoveries'], detail, self.tr('knowledge_send_action'))
                        if pending['discoveries'] else
                        messagebox.askyesno(APP_NAME, detail, icon='question', parent=self.app))):
                self.sending_started()
                self.manual_sending = True
                self.knowledge_task(lambda:('sent', self.upload_discoveries(pending)), 'knowledge_sending')
            return
        if kind in ('sent', 'signed_out'):
            if kind == 'signed_out':
                text = self.tr('signed_out')
                self.render_player(None)
            elif 'error' in summary:
                text = summary['error']
            else:
                self.manual_send_done()
                text = self.tr('knowledge_send_done', games=summary['games'], kib=summary.get('bytes', 0) / 1024)
                if (summary.get('claims') or {}).get('new'):
                    text += ' ' + self.tr('knowledge_send_new', count=summary['claims']['new'])
                if (summary.get('claims') or {}).get('converted'):
                    text += ' ' + self.tr('knowledge_send_converted', count=summary['claims']['converted'])
                if summary.get('claims'):
                    self.read_after_send()
                if summary.get('claims_refused'):
                    # Quietly, in the log only: the file itself was received.
                    self.messages.put(('log', self.tr('claims_refused', reason=', '.join(summary['claims_refused']))))
            self.messages.put(('log', text))
            if self.compiled_view is not None:self.compiled_view.status.set(text)
            if self.closing_send:
                if 'error' in (summary or {}):messagebox.showwarning(APP_NAME, text, parent=self.app)
                self.close()
            else:
                messagebox.showinfo(APP_NAME, text, parent=self.app)
            return
        if kind == 'collect':
            omitted = summary['omitted']
            if not summary['games']:
                text = self.tr('knowledge_export_none', known=omitted['already_known'],
                               missing=omitted['missing_rom'], unqualified=omitted['unqualified'])
                if omitted['missing_rom']:
                    text += ' ' + self.tr('knowledge_missing_hint')
                self.knowledge_report(text)
                return
            detail = (self.tr('knowledge_export_found', games=summary['games'], consoles=len(summary['consoles']))
                      + '\n\n' + self.tr('knowledge_scope'))
            if not self.achievement(summary['discoveries'], detail, self.tr('knowledge_export_action')):
                return
            from datetime import date
            from .knowledge_exchange import SUFFIX, write_knowledge
            name = filedialog.asksaveasfilename(parent=self.app, title=self.tr('knowledge_export'),
                defaultextension=SUFFIX, initialfile=f'Retro-Recomp-knowledge-{date.today():%Y-%m-%d}{SUFFIX}',
                filetypes=[(self.tr('knowledge_file'), '*' + SUFFIX)])
            if name:self.knowledge_task(lambda:('export', write_knowledge(summary, Path(name))))
            return
        if kind == 'preview':
            source, preview = summary
            if not preview['discoveries']:
                self.knowledge_report(self.tr('knowledge_import_nothing'))
                return
            detail = self.tr('knowledge_import_found', games=preview['games'], consoles=len(preview['consoles']))
            if self.achievement(preview['discoveries'], detail, self.tr('knowledge_import_action')):
                from .knowledge_exchange import import_knowledge
                self.knowledge_task(lambda:('import', import_knowledge(source)))
            return
        if kind == 'export':
            omitted = summary['omitted']
            text = self.tr('knowledge_export_done', games=summary['games'], consoles=len(summary['consoles']),
                           kib=summary['bytes'] / 1024, known=omitted['already_known'],
                           missing=omitted['missing_rom'], unqualified=omitted['unqualified'])
            if omitted['missing_rom']:
                text += ' ' + self.tr('knowledge_missing_hint')
            if summary.get('schema3_only_left_out'):
                text += ' ' + self.tr('knowledge_export_cps1', count=summary['schema3_only_left_out'])
        else:
            text = self.tr('knowledge_import_done', games=summary['new'] + summary['enriched'],
                           new=summary['new'], enriched=summary['enriched'], unchanged=summary['unchanged'])
            self.knowledge_report(text)
            self.log_left_out(summary.get('dropped'))
            return
        self.knowledge_report(text)

    # What an import left out (knowledge_exchange.DROPPED_KEYS): the valid rows a limit of the local base could not keep and the
    # rows refused as invalid are said in one line; duplicates, already known, are not news and are not said.
    LOST_KEYS = ('record_rows_over_limit', 'records_over_bounds', 'observations_over_limit', 'games_over_limit')
    INVALID_KEYS = ('record_rows_invalid', 'records_invalid', 'observations_invalid')

    def log_left_out(self, dropped):
        dropped = dropped if isinstance(dropped, dict) else {}
        lost = sum(int(dropped.get(key) or 0) for key in self.LOST_KEYS)
        invalid = sum(int(dropped.get(key) or 0) for key in self.INVALID_KEYS)
        if lost or invalid:
            self.messages.put(('log', self.tr('knowledge_left_out', lost=lost, invalid=invalid)))

    def knowledge_report(self, text):
        self.messages.put(('log', text))
        if self.compiled_view is not None:self.compiled_view.status.set(text)
        messagebox.showinfo(APP_NAME, text, parent=self.app)
