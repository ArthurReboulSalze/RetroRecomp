"""The shared base around a conversion run, without an interface: its paths for the run's ROMs, where its preparation stands,
and the log lines that say what came. `self` is the run's host: the Tk window (gui_sharing.SharingMixin) or the bridge of the
Rust interface (ui_bridge.py); it gives `messages`, `tr` and, while converting, `converting`, `stop_now` and `stop_update`."""
from __future__ import annotations

import threading

from . import online, shared_batch
from .throttle import Throttle


class SharedBaseRun:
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
            if progress is not None:
                self.base_job_ended(progress)
                if progress.told:
                    self.messages.put(('prep_progress', None, 0, 0))     # the end: the step's log line, the status back
        summary, error = outcome['summary'], outcome['error']
        if isinstance(error, online.UpdateStopped):
            return outcome['paths']            # « Stop now »: the batch ends here, nothing failed
        if ((summary or {}).get('update') or {}).get('error') == 'stopped':
            self.log_tr('base_update_cancelled')     # the panel's Cancel: the base already here is used
        self.log_published_base(outcome.get('base'), summary, error, quiet)
        if error is not None:
            self.messages.put(('log', self.tr_en('shared_unavailable', error=self.en.service_problem(error))))
        elif summary and summary['roms']:
            self.messages.put(('log', self.tr_en('shared_received', games=summary['roms'], records=summary['records'],
                                              observations=summary['observations'])))
        if error is None and summary and summary.get('deferred'):
            # The imported banks are full: what fitted, in the batch's order; the others keep their cursors.
            self.messages.put(('log', self.tr_en('shared_full', taken=summary['served'] - summary['deferred'],
                                              total=summary['served'])))
        if error is None and summary:
            self.log_left_out(summary.get('dropped'))
        elif summary and summary['asked'] and not quiet:
            self.messages.put(('log', self.tr_en('shared_nothing')))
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

    # The updates of the base under way, each with its own Cancel (the strip's ×): created when the job starts, gone when it
    # ends, so that a Cancel never reaches a later job and two at once (the Update button and a batch's preparation) are both
    # stopped by the one line the strip shows for the base (review of 16 December 2026).
    _BASE_JOBS_LOCK = threading.Lock()

    def base_jobs(self) -> set:
        with self._BASE_JOBS_LOCK:
            if getattr(self, '_base_jobs', None) is None:
                self._base_jobs = set()
            return self._base_jobs

    def base_job_ended(self, progress) -> None:
        jobs = self.base_jobs()
        with self._BASE_JOBS_LOCK:
            jobs.discard(getattr(progress, 'cancel', None))

    def op_base_cancel(self):
        """The strip's × on the base: every update of the base under way stops at its next piece, and nothing of it is kept.
        The window shows that × only once a job has told a step, so the job's Cancel exists when it is pressed."""
        jobs = self.base_jobs()
        with self._BASE_JOBS_LOCK:
            for cancel in jobs:
                cancel.set()
        return {}

    def preparation_progress(self):
        """A job's `progress(stage, done, total)`, with its own Cancel (`progress.cancel`); the caller ends the job
        (base_job_ended)."""
        cancel = threading.Event()
        jobs = self.base_jobs()
        with self._BASE_JOBS_LOCK:
            jobs.add(cancel)
        every = Throttle(self.PREP_EVERY)

        def progress(stage, done, total):
            if stage in self.STOPPING_STEPS and cancel.is_set():
                raise online.UpdateCancelled()
            if stage in self.STOPPING_STEPS and self.base_stop_asked():
                raise online.UpdateStopped()
            if not every.due(stage, final=lambda: done >= total):
                return
            progress.told = True
            self.messages.put(('prep_progress', stage, done, total))
        progress.told, progress.cancel = False, cancel
        return progress

    def update_base_told(self):
        """Worker side: online.update_base, its steps shown like a batch's preparation, whatever ends it."""
        progress = self.preparation_progress()
        try:
            return online.update_base(progress)
        except online.UpdateStopped as stopped:
            return {'version': None, 'previous': None, 'downloaded_bytes': 0, 'source': None, 'error': 'stopped',
                    'cancelled': isinstance(stopped, online.UpdateCancelled)}
        finally:
            self.base_job_ended(progress)
            if progress.told:
                self.messages.put(('prep_progress', None, 0, 0))

    def shared_rom_keys(self, entries, options):
        """The shared base's names for the ROMs of a batch (shared_batch.rom_keys)."""
        from .bios_choice import UNASKED
        options = options or {}
        return shared_batch.rom_keys(entries, options.get('ng_bios'), options.get(UNASKED, {}).get('ng'))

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
        # the notice is a dialog's: the player's language; the log lines are always English
        said = shared_batch.base_lines(base, summary, error, self.tr, self.service_problem, quiet)
        logged = shared_batch.base_lines(base, summary, error, self.tr_en, self.en.service_problem, quiet)
        for (kind, text), (_, english) in zip(said, logged):
            if kind == 'notice':
                if getattr(self, 'base_notice_given', False):
                    continue
                self.base_notice_given = True
            self.messages.put((kind, english if kind == 'log' else text))

    @staticmethod
    def byte_size(count):
        return shared_batch.byte_size(count)

    # --- The shared base on demand ---------------------------------------------

    def base_update_line(self, result):
        """The short result line of `update_base`."""
        if result.get('cancelled'):
            return self.tr('base_update_cancelled')
        if result.get('error'):
            problem = shared_batch.update_problem(result, self.tr) or self.tr('online_refused', reason=result['error'])
            return self.tr('base_update_failed', error=problem)
        if result.get('source'):
            return self.tr('base_updated', version=result['version'],
                           size=self.byte_size(result.get('downloaded_bytes', 0)))
        return self.tr('base_up_to_date', version=result['version'])

    def forget_rejected_shared(self, shared, results):
        """Shared paths a batch set aside after they broke a conversion no
        longer allow a quick check for that ROM."""
        shared_batch.forget_rejected(shared, results)

    # What an import left out (knowledge_exchange.DROPPED_KEYS): the valid rows a limit of the local base could not keep and the
    # rows refused as invalid are said in one line; duplicates, already known, are not news and are not said.
    LOST_KEYS = ('record_rows_over_limit', 'records_over_bounds', 'observations_over_limit', 'games_over_limit')

    INVALID_KEYS = ('record_rows_invalid', 'records_invalid', 'observations_invalid')

    def log_left_out(self, dropped):
        dropped = dropped if isinstance(dropped, dict) else {}
        lost = sum(int(dropped.get(key) or 0) for key in self.LOST_KEYS)
        invalid = sum(int(dropped.get(key) or 0) for key in self.INVALID_KEYS)
        if lost or invalid:
            self.messages.put(('log', self.tr_en('knowledge_left_out', lost=lost, invalid=invalid)))
