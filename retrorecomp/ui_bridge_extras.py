"""The bridge's services for the rest of the window (ui_bridge.py): the FAQ's address, the credits' music, the updates of the converter and of the shared base, the build tools a first conversion needs, problem
reports, the time estimates, ROM patches and the firmware search of a folder. No interface here: the window draws and words
everything (gui/src/extras*.rs), and opens its own links and the licences itself (gui/src/local.rs); this mixin reads, checks, downloads and sends with the converter's own modules."""
from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import sys
import threading
import time
import webbrowser

from . import online
from .game_logs import swallowed
from .gui_common import FAQ_FALLBACK_URL, SENDING_AVAILABLE, UPDATE_CHECK_EVERY, base_is_newer, update_error_text
from .i18n import STRINGS, download_lost, log_text
from .paths import program
from .throttle import Throttle
from .transfers import transfer
from .ui_bridge_online import background

MUSIC_EVERY = 0.05          # seconds between two `music` events while the credits play
TOOLS_LOCK = threading.Lock()
SIZE_WAIT = 3.0             # what the question before the first conversion waits for the size of the shared base, at most
CLOCK_EVERY = 1.0           # seconds between two `clock` events while a line runs
# What core.dependencies says while it builds the shared pieces (French log keys), as the window's step keys.
DEPENDENCY_STEPS = {'Téléchargement de smsggrecomp…': 'deps_step_engine', 'Téléchargement de SDL…': 'deps_step_sdl_fetch',
                    'Mise à jour de smsggrecomp vers la version épinglée…': 'deps_step_engine_update',
                    'Mise à jour de SDL vers la version épinglée…': 'deps_step_sdl_update',
                    'Compilation du traducteur Z80 → C…': 'deps_step_translator',
                    'Compilation de SDL2 statique (première utilisation)…': 'deps_step_sdl',
                    'Compilation de SDL2 statique (nouveaux réglages)…': 'deps_step_sdl_again'}


UPDATE_STOP_WAIT = 5.0     # seconds the closing converter waits for a running update to stop, at most


def shared_sdl_ready(fetch: bool = False, progress=None, step=None) -> bool:
    """The static SDL2 of the current settings is installed (Retro-Anvil's prebuilt one is put in place by sdl_install when
    it is missing): the conversions can start, and the batch prepares the Z80 chain itself, only for a game that needs it.
    A status query never downloads (`fetch` False); the install the player asked for may fetch the Windows one, and shows it
    (`progress`, `step`: the download and the placing)."""
    from .platforms import sdl_install, sdl_install_current
    try:
        return sdl_install_current(sdl_install(fetch=fetch, progress=progress, step=step))
    except Exception as error:
        from .updater import ToolInstallError, UpdateConnectionError, UpdateServiceError
        swallowed('SDL check', error, ToolInstallError, UpdateConnectionError, UpdateServiceError)
        return False


def update_fields(update) -> dict | None:
    """What the window shows of a software update."""
    if update is None:
        return None
    return {'version': update.version, 'size': update.size, 'notes': update.notes, 'page': update.page}


class ExtrasServices:
    """Help, the credits, updates, build tools, reports, estimates, patches and the firmware search, for the Bridge."""

    def extras_setup(self):
        self.music = None                    # the credits' MusicPlayer while they are open
        self.music_session = None
        self.music_stop = threading.Event()
        self.update_found = None             # the software Update the last look found (offered, then downloaded)
        self.updating = False
        self.first_use_state = None          # what a first conversion would still download or build (refresh_first_use)
        self.job_started: dict[str, float] = {}
        self.batch_started = None
        self.batch_estimate = None
        self.clock_generation = 0
        self.firmware_cancel = threading.Event()
        self.firmware_lines = []
        self.firmware_current = {}
        self.firmware_result = None
        try:
            from . import bios_tree
            bios_tree.create_tree()      # one folder per machine that takes firmware, for the player to drop their BIOS in
        except OSError:
            pass
        self.patching = False
        self.tools_running = False

    # --- the FAQ ----------------------------------------------------------------------------------------------------------
    @background
    def op_open_faq(self):
        """The FAQ in the interface language when the site's page answers (a quick look), else docs/FAQ.md on GitHub."""
        address, target = online.site_page('faq', self.language), FAQ_FALLBACK_URL
        if address:
            try:
                import urllib.request
                request = urllib.request.Request(address, method='HEAD', headers={'User-Agent': 'Retro-Recomp'})
                with urllib.request.urlopen(request, timeout=4) as answer:
                    if answer.status == 200:
                        target = address
            except Exception as error:          # the site does not answer: the page on GitHub
                swallowed('faq', error)
        webbrowser.open_new_tab(target)
        return {}

    # --- the credits ---------------------------------------------------------------------------------------------------
    def op_music_open(self):
        """The credits opened: a track starts (credits_music.py) and `music` events say where it stands until music_close."""
        from .credits_music import MusicSession
        self.op_music_close()
        if self.music_session is None:
            self.music_session = MusicSession()
        player = self.music = self.music_session.open()
        stop = self.music_stop = threading.Event()

        def tell():
            last = None
            while not stop.wait(MUSIC_EVERY):
                values = list(player.values)
                state = (player.status, values)
                if state != last:
                    last = state
                    self.channel.event('music', status=player.status, values=values)
        threading.Thread(target=tell, daemon=True, name='retro-recomp-music').start()
        return {'title': player.title, 'muted': player.muted, 'effects': self.music_session.effects}

    def op_music_mute(self, muted):
        if self.music is not None:
            self.music.muted = bool(muted)
            self.music_session.set_muted(bool(muted))
        return {}

    def op_music_effects(self, stage):
        if self.music_session is not None and stage in ('full', 'light', 'minimal'):
            self.music_session.set_effects(stage)
        return {}

    def op_music_close(self):
        self.music_stop.set()
        if self.music is not None:
            self.music.close()
            self.music = None
        return {}

    # --- updates -------------------------------------------------------------------------------------------------------
    def look_at_base(self, force=False):
        """The base check (the site's manifest only), None when it cannot be made."""
        check = getattr(online, 'check_base', None)
        if check is None:
            return None
        try:
            info = check(force=True) if force else check()
        except Exception as error:
            swallowed('base check', error, online.ServiceConnectionError, online.ServiceError)
            return None
        return info if isinstance(info, dict) and not info.get('error') else None

    def startup_update_due(self, now=None):
        if self.saved.get('startup_update_check', True) is False:
            return False
        now = time.time() if now is None else now
        last = self.saved.get('last_update_check')
        return not isinstance(last, (int, float)) or last > now or now - last >= UPDATE_CHECK_EVERY

    def beta_refused(self, update):
        """This update is a beta and the player has no beta channel (any more): never offered nor installed, even when a look
        or an offer began while the channel was still on."""
        from .updater import is_beta
        return update is not None and self.saved.get('beta_channel') is not True and is_beta(update.version)

    @background
    def op_update_look(self, startup=False):
        """Look for a new converter and a new shared base. At start (`startup`) only when the option asks and the last look is
        old enough, and silently: a side that cannot be reached is `known: false`. A click looks at once, and says why the
        software side could not be read (`error`)."""
        if startup and not self.startup_update_due():
            return {'looked': False}
        from .updater import check_for_update
        software, software_known, error = None, False, None
        try:
            software, software_known = check_for_update(beta=self.saved.get('beta_channel') is True), True
        except Exception as exc:
            error = update_error_text(exc, self.language)
        if self.beta_refused(software):
            software, software_known = None, False
        base = self.look_at_base(force=not startup)
        if software_known or base is not None:
            self.set_preferences({'last_update_check': time.time()})
        self.update_found = software if software_known else self.update_found
        news = base if base is not None and base_is_newer(base) else None
        return {'looked': True, 'software_known': software_known, 'software': update_fields(software),
                'base_known': base is not None, 'base': {'latest': news['latest']} if news else None,
                'error': error if startup is False and not software_known else None,
                'frozen': bool(getattr(sys, 'frozen', False))}

    @background
    def op_update_base(self):
        """Bring the shared base up to date (online.update_base); the log line and, on a failure, its sentence."""
        self.updating = True
        try:
            if getattr(online, 'update_base', None) is None:
                result = {'error': 'offline'}
            else:
                try:
                    result = self.update_base_told()
                except Exception as exc:
                    result = {'error': str(exc) or type(exc).__name__}
        finally:
            self.updating = False
        if result.get('cancelled'):
            self.log(self.en.base_update_line(result))
            return {'cancelled': True}
        if result.get('error'):
            from . import shared_batch
            problem = shared_batch.update_problem(result, self.tr) or result['error']
            text = self.tr('base_update_failed', error=problem)
            self.log_tr('base_update_failed', error=shared_batch.update_problem(result, self.tr_en) or result['error'])
            return {'error': text}
        self.log(self.en.base_update_line(result))
        version = result.get('version')
        current = result.get('previous') == version and not result.get('downloaded_bytes')
        return {'version': version, 'current': current,
                'size': self.byte_size(result.get('downloaded_bytes', 0)) if result.get('source') else None}

    @background
    def op_update_download(self):
        """Download the update the last look found and stage it; it answers `ready`, and the helper that replaces this
        converter starts only when the player says so (op_update_restart): the download runs in the toolbar's strip while the
        window stays in use (16 December 2026). Only a frozen converter updates itself."""
        from .updater import discard_update, prepare_update
        update = self.update_found
        if update is None or self.beta_refused(update) or not getattr(sys, 'frozen', False):
            raise ValueError(self.tr('update_current'))
        if getattr(self, 'update_ready', None) is not None:
            self.op_update_discard()          # a second download: the first staged one goes, never left on the disk
        self.updating = True
        # its own Cancel (the strip's ×): `stop_update` is the window closing, which every base update also obeys, and nothing
        # clears it (1.15.2 coherence pass, #10); a Cancel of the download must stop it alone (review of 16 December 2026: one
        # cancel stopped every later base update)
        cancel = self.update_cancel = threading.Event()
        stopped = lambda: self.stop_update.is_set() or cancel.is_set()
        every = Throttle(0.2)

        def told(done, total):
            if every.due(final=done >= total):
                self.channel.event('update_progress', done=done, total=total)
        try:
            job_dir, token = prepare_update(update, program(), stopped, told)
            if stopped():
                discard_update(job_dir, program())
                return {'started': False, 'cancelled': True}
        except InterruptedError:
            return {'started': False, 'cancelled': True}     # the player's × or the window closing: nothing to say
        except Exception as exc:
            if stopped():
                return {'started': False, 'cancelled': True}
            return {'started': False, 'error': update_error_text(exc, self.language)}
        finally:
            self.updating = False
        self.update_ready = (job_dir, token)
        return {'started': False, 'ready': True}

    def op_update_restart(self):
        """« Restart to update »: the helper that replaces this converter starts; the window closes when this answers
        `started`. A helper that cannot start is said, and the staged update removed."""
        from .updater import discard_update, start_update_helper
        ready, self.update_ready = getattr(self, 'update_ready', None), None
        if ready is None:
            return {'started': False}
        try:
            start_update_helper(*ready)
        except Exception as exc:
            discard_update(ready[0], program())
            return {'started': False, 'error': update_error_text(exc, self.language)}
        return {'started': True}

    def op_update_discard(self):
        """« Later »: the staged update goes (the next look offers it again); nothing of it stays on the disk."""
        from .updater import discard_update
        ready, self.update_ready = getattr(self, 'update_ready', None), None
        if ready is not None:
            discard_update(ready[0], program())
        return {}

    def op_update_cancel(self):
        """The strip's × on the update's download: it stops at its next piece and removes what came; nothing else is
        stopped (the base's updates obey `stop_update`, the window closing, not this)."""
        cancel = getattr(self, 'update_cancel', None)
        if cancel is not None:
            cancel.set()
        return {'running': self.updating}

    def op_update_stop(self):
        """Closing during an update: its worker stops at its next step and removes what it downloaded."""
        self.stop_update.set()
        return {'running': self.updating}

    def op_startup(self):
        """Once the window is open: what an earlier converter closed during an update left on the disk, the reports kept
        while the service could not take them, and what a first conversion would still need (the queue's estimate)."""
        def worker():
            from . import knowledge_exchange, n64, updater
            try:
                n64.clean_leftovers()
                knowledge_exchange.clean_leftovers()
                if getattr(sys, 'frozen', False):
                    updater.clean_leftovers(program())
            except Exception as error:          # what is left stays on the disk
                swallowed('clean-up at start', error)
            self.send_kept_reports()
            self.refresh_reported()
        threading.Thread(target=worker, daemon=True, name='retro-recomp-leftovers').start()
        self.refresh_first_use()
        return {}

    # --- the build tools -----------------------------------------------------------------------------------------------
    @background
    def op_tools_check(self):
        """What a conversion needs first: `ready`, or what is missing (Windows: git and the compiler; Linux: packages, or
        commands to install by hand) and whether the shared pieces must be built. `note`: the first use takes longer, and what it
        downloads (the log says that size too)."""
        from .updater import missing_build_tools
        try:
            missing = missing_build_tools()
        except Exception as error:
            swallowed('build tools check', error)
            return {'ready': True}           # the conversion reports its own precise error
        from .core import dependencies_ready
        if not missing and (dependencies_ready() or shared_sdl_ready()):
            return {'ready': True, 'missing': {}, 'note': ''}
        sizes = self.first_use_sizes(missing)
        note = '\n'.join(filter(None, (self.first_use_size(sizes), self.first_use_note())))
        if sizes:
            self.log(self.en.first_use_size(sizes))
        if not missing:
            return {'ready': False, 'missing': {}, 'note': note}
        return {'ready': False, 'missing': {key: list(value) if isinstance(value, (list, tuple, set)) else value
                                            for key, value in missing.items()},
                'windows': os.name == 'nt', 'note': note}

    @background
    def op_tools_install(self, missing=None):
        """Install what is missing, then build the shared pieces; `tools_progress` events follow the downloads and steps."""
        from . import updater
        missing = missing or {}
        every = Throttle(0.15)

        def progress(label, done, total):
            if every.due(final=done >= total):
                self.channel.event('tools_progress', label=label, done=done, total=total)

        def step(text, done=None, total=None, **values):
            # A step of the install: its words (an interface string with its values, or a known log line), and for one that
            # can be counted (unpacking the kit) the bytes so far and in all, which a progress strip can draw as a bar.
            key = DEPENDENCY_STEPS.get(text, text)
            shown = self.tr(key, **values) if key in STRINGS else log_text(key, self.language)
            counted = {'done': done, 'total': total} if total else {}
            self.channel.event('tools_progress', step=shown, **counted)
        with TOOLS_LOCK:                # one install at a time, whoever asks: a second one would download it all again
            if self.tools_running:
                return {'ok': False, 'error': self.tr('tools_waiting')}
            self.tools_running = True
        try:
            step('tools_step_preparing')          # at once: the player sees the install start before any byte arrives
            if os.name == 'nt':
                if missing.get('git'):
                    updater.install_git(progress)
                if missing.get('compiler'):
                    updater.install_toolchain(progress)
            elif missing.get('anvil'):
                # The rule shared with the command line (updater.install_kit_or_system): the kit; when it cannot come, the
                # system's own tools convert as before, and the log says so. Missing packages are offered as before the kit
                # (apt or dnf through pkexec, or the sudo command to run); anything else that is missing, the player hears why.
                outcome, lacking, error = updater.install_kit_or_system(progress, step)
                if outcome != 'kit':
                    if outcome == 'missing' and not lacking.get('packages'):
                        raise updater.ToolInstallError(error or 'Missing Linux build tools: ' + ', '.join(lacking.get('commands', ())))
                    self.log_tr('anvil_fallback_system', error=error)
                    if outcome == 'missing':
                        step('tools_step_fallback')
                        missing = {**missing, 'packages': lacking['packages']}
                        updater.install_linux_packages(lacking['packages'], progress)
            elif missing.get('packages'):
                updater.install_linux_packages(missing['packages'], progress)
            from .core import dependencies, dependencies_ready, reset_stop
            # Retro-Anvil's prebuilt SDL2 is put in place here (platforms.sdl_install): the shared pieces of the Z80 chain are
            # then prepared by the batch, only for a game that needs them.
            if not dependencies_ready() and not shared_sdl_ready(fetch=True, progress=progress, step=step):
                reset_stop()
                step('deps_step_start')
                dependencies(emit=step)
                unready = updater.unready_dependencies()
                if unready:
                    raise updater.ToolInstallError('The shared pieces were built, but this file is still missing: '
                                                   + ', '.join(unready))
        except Exception as error:
            text = str(error) or type(error).__name__
            if download_lost(text):
                self.log(log_text(text, 'en'))
                return {'ok': False, 'error': self.tr('deps_download_failed')}
            cause = error.__cause__
            if isinstance(error, updater.ToolInstallError) and isinstance(cause, OSError) and cause.errno != errno.ENOSPC:
                text = self.tr('tools_no_download')         # what the network said (« getaddrinfo failed ») helps no player
            text = log_text(text, self.language)            # core.py's own words are French
            manual = ('' if os.name == 'nt' or not missing.get('packages') or 'sudo ' in text else
                      'sudo ' + ' '.join(updater.linux_install_command(missing.get('packages', ()))))
            return {'ok': False, 'error': self.tr('tools_failed', error=text) + ('\n\n' + manual if manual else '')}
        finally:
            self.tools_running = False
            self.refresh_first_use()
        self.log_tr('tools_done')
        return {'ok': True}

    # --- problem reports -----------------------------------------------------------------------------------------------
    def report_roots(self, rom=None, games=None):
        """Folders whose names must not leave the computer: the games folder, the ROM's folder, the options' ROM folders."""
        from .ui_bridge import conversion_preferences
        roots = [('<games>', games or conversion_preferences(self.saved)['output'])]
        if rom:
            roots.append(('<rom>', str(Path(rom).parent)))
        paths = self.saved.get('rom_paths') if isinstance(self.saved.get('rom_paths'), dict) else {}
        roots += [('<rom>', str(value).strip()) for value in paths.values() if str(value).strip()]
        return roots

    @staticmethod
    def read_report_file(path):
        try:
            data = json.loads(Path(path).read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError):
            return None
        return data if isinstance(data, dict) else None

    def report_context(self, key=None, game=None, log=''):
        """What a failed queue row (`key`) or a compiled game (`game`, its key in Compiled Games) lets a report carry. `log`:
        the window's log lines that name the game."""
        from .batch import system_output
        from .ui_bridge import conversion_preferences
        output = Path(conversion_preferences(self.saved)['output']).expanduser()
        if key is not None:
            item, result = self.items.get(key), self.results.get(key, {})
            if item is None:
                return {}
            report = result.get('report')
            if not report and item.system and item.sha256:
                from .report_folders import find
                report = find(system_output(output, item.system), item.sha256)
            games = system_output(output, item.system) if item.system else None
            return {'game': {'system': item.system, 'identity': item.sha256, 'title': item.title},
                    'error': result.get('message') or item.error or None, 'log': log,
                    'report': self.read_report_file(report) if report else None,
                    'roots': self.report_roots(item.path, str(games) if games else None)}
        if game is not None:
            found = self.compiled_inventory.games.get(game)
            if found is None:
                return {}
            executable = Path(found.executable)
            return {'game': {'system': found.system, 'identity': found.identity, 'title': found.title}, 'error': None,
                    'log': log, 'report': self.read_report_file(found.report) if found.report else None,
                    'roots': self.report_roots(found.source, str(executable.parent.parent))}
        return {}

    def op_report_preview(self, kind='manual', key=None, game=None, log=''):
        """What a report will carry, before the player's message: the game, its error, the sizes, and the whole as text.
        The game's error is `game_error`: an answer's `error` is a failure of the request itself (the window closes the form and
        says it), and the empty one of a manual report closed the form on an empty box (9 December 2026)."""
        if not SENDING_AVAILABLE:
            raise ValueError(self.tr('online_unreachable'))
        context = self.report_context(key, game, log) if kind != 'manual' else {}
        body = online.build_report(kind, game=context.get('game'), error=context.get('error'), log=context.get('log'),
                                   report=context.get('report'), language=self.language,
                                   roots=context.get('roots', ())) if kind != 'manual' else {}
        parts = []
        if body.get('game'):
            parts.append('game: ' + json.dumps(body['game'], ensure_ascii=False))
        if body.get('error'):
            parts.append('error:\n' + body['error'])
        if body.get('report'):
            parts.append('report:\n' + json.dumps(body['report'], ensure_ascii=False, indent=1))
        if body.get('log'):
            parts.append('log:\n' + body['log'])
        game_fields = context.get('game') or {}
        console = ''
        if game_fields.get('system'):
            from .systems import get_profile
            console = get_profile(game_fields['system']).name
        return {'signed_in': bool(online.account()), 'title': game_fields.get('title', ''), 'console': console,
                'game_error': body.get('error') or '', 'log_kib': round(len((body.get('log') or '').encode('utf-8')) / 1024, 1),
                'has_log': bool(body.get('log')), 'details': len(body['report']) if body.get('report') else 0,
                'preview': '\n\n'.join(parts), 'required': kind == 'manual' or not body.get('error')}

    @background
    def op_report_send(self, message, kind='manual', key=None, game=None, log=''):
        """Send the report. A service that cannot take it now: it waits in datas/reports-to-send (`kept`)."""
        from . import report_queue
        context = self.report_context(key, game, log) if kind != 'manual' else {}
        body = None
        try:
            body = online.build_report(kind, game=context.get('game'), error=context.get('error'), log=context.get('log'),
                                       report=context.get('report'), message=message, language=self.language,
                                       roots=context.get('roots', ()))
            with transfer('report'):
                identifier = online.post_report(body)
        except Exception as error:
            if body is not None and report_queue.worth_keeping(error) and report_queue.keep(body):
                text = self.tr('report_kept', error=self.service_problem(error))
                self.log_tr('report_kept', error=self.en.service_problem(error))
                self.note_reported(key, context.get('game'))
                return {'kept': True, 'text': text}
            signed_out = isinstance(error, online.ServiceError) and getattr(error, 'status', None) == 401
            return {'error': self.tr('report_failed', error=self.service_problem(error)), 'signed_out': signed_out}
        text = self.tr('report_sent', id=identifier)
        self.log_tr('report_sent', id=identifier)
        self.note_site_knows()
        self.note_reported(key, context.get('game'))
        threading.Thread(target=self.send_kept_reports, daemon=True, name='retro-recomp-kept-reports').start()
        return {'id': identifier, 'text': text}

    # --- several reports at once, and the « R » of the games already reported (reports_sent.py) --------------------------------
    def reported(self, item):
        if not SENDING_AVAILABLE or not item.system:
            return ''
        from . import reports_sent
        if getattr(self, 'report_marks', None) is None:
            self.report_marks = reports_sent.Marks()
        return self.report_marks.of(item.system, item.sha256, item.title)

    def tell_reported(self):
        """The marks of every row, after a report or the site's list."""
        self.report_marks = None
        # (a part of the bridge alone, as in its tests, has no queue)
        self.channel.event('reported', rows={key: self.reported(item) for key, item in getattr(self, 'items', {}).items()})

    def note_reported(self, key, game):
        from . import reports_sent
        if game and game.get('system'):
            reports_sent.note(game['system'], game.get('identity'), game.get('title'))
            if key is not None:
                self.tell_reported()

    def note_site_knows(self):
        if online.site_knows() and not self.saved.get('reports_site_answers'):
            self.set_preferences({'reports_site_answers': True})

    def refresh_reported(self):
        """The account's reports as the site lists them (a worker's call): those sent from another PC or before this version. One
        call a day at most, and only while the queue holds a game that failed (Arthur, 15 December 2026: as few calls to the site as
        can be); what this PC sends is marked here without asking the site."""
        from . import reports_sent
        try:
            failed = any(result.get('status') == 'error' for result in self.results.values())
            last = self.saved.get('reports_checked')
            due = not isinstance(last, (int, float)) or not 0 <= time.time() - last < 86400
            # a site that finds duplicates itself says so in each answer: its list is never read again for the marks
            if failed and due and not self.saved.get('reports_site_answers') and SENDING_AVAILABLE and online.account():
                self.set_preferences({'reports_checked': time.time()})
                reports_sent.merge(online.my_reports())
                self.tell_reported()
        except Exception as error:      # the marks wait for the next day
            swallowed('reports', error, online.ServiceConnectionError, online.ServiceError)

    @background
    def op_reports_send(self, keys, logs=None, confirmed=False):
        """The reports of several failed games, without a message. Not `confirmed`: only how many would leave (`send`), were already
        sent (`known`) or are games the converter says it does not support (`unsupported`). One the service cannot take now (it
        takes thirty a day) is kept and leaves by itself (report_queue)."""
        from . import report_queue, reports_sent
        if not SENDING_AVAILABLE:
            raise ValueError(self.tr('online_unreachable'))
        counts, chosen, games = {'send': 0, 'known': 0, 'unsupported': 0}, [], set()
        for key in keys:
            item, result = self.items.get(key), self.results.get(key, {})
            if item is None or result.get('status') != 'error':
                continue
            group = ('unsupported' if item.error or reports_sent.unsupported(result.get('message')) else
                     'known' if self.reported(item) == reports_sent.SENT else 'send')
            if group == 'send':             # the same game from two files is one report
                game = (item.system, item.sha256 or item.title)
                if game in games:
                    continue
                games.add(game)
            counts[group] += 1
            if group == 'send':
                chosen.append(key)
        if not confirmed:
            return counts
        sent = kept = 0
        problem, waiting = None, False
        for key in chosen:
            try:
                context = self.report_context(key, None, (logs or {}).get(key, ''))
                body = online.build_report('conversion', game=context['game'], error=context['error'], log=context['log'],
                                           report=context['report'], language=self.language, roots=context['roots'])
            except Exception as error:
                problem = error             # this one cannot be written: the others still leave
                continue
            try:
                if waiting:
                    raise problem       # the service said to wait: the rest is kept without asking it again
                with transfer('report'):
                    online.post_report(body)
                sent += 1
            except Exception as error:
                problem = error
                if not report_queue.worth_keeping(error):
                    break               # signed out, or refused: nothing more leaves, and the sentence says why
                waiting = True
                if not report_queue.keep(body):
                    break
                kept += 1
            reports_sent.note(context['game']['system'], context['game'].get('identity'), context['game'].get('title'))
        self.tell_reported()
        self.note_site_knows()
        def said(view):
            lines = [view.tr('reports_sent', count=sent)] if sent else []
            if kept:
                lines.append(view.tr('reports_kept', count=kept))
            if problem is not None and sent + kept < len(chosen):
                lines.append(view.tr('report_failed', error=view.service_problem(problem)))
            return '\n'.join(lines)
        text = said(self)
        self.log(said(self.en))
        return {'sent': sent, 'kept': kept, 'text': text}

    def send_kept_reports(self):
        """The reports kept since the service last refused them, with a line in the log (a worker's call)."""
        from . import report_queue
        try:
            if not SENDING_AVAILABLE or not online.account() or not report_queue.waiting():
                return
            with transfer('report'):
                result = report_queue.send_waiting()
        except Exception as error:
            swallowed('kept reports', error, online.ServiceConnectionError, online.ServiceError)
            return
        if result['sent']:
            self.log_tr('kept_reports_sent', ids=', '.join(str(one) for one in result['sent']))
        if result['refused']:
            self.log_tr('kept_reports_refused', count=result['refused'])

    # --- time estimates ------------------------------------------------------------------------------------------------
    def refresh_first_use(self):
        """Look, in a worker, at what a first conversion would still download or build; `estimate_stale` tells the window."""
        def worker():
            state = {'tools_missing': False, 'shared_missing': False}
            try:
                from .updater import missing_build_tools
                state['tools_missing'] = bool(missing_build_tools())
            except Exception as error:          # the estimate goes without it
                swallowed('build tools', error)
            try:
                from .core import dependencies_ready
                state['shared_missing'] = not dependencies_ready()
            except Exception as error:
                swallowed('shared parts', error)
            self.first_use_state = state
            self.channel.event('estimate_stale')
        threading.Thread(target=worker, daemon=True, name='retro-recomp-first-use').start()

    def row_level(self, system):
        from .scan_levels import normalize
        entry = normalize(self.saved.get('console_scan')).get(system) or {}
        return entry.get('level', 'standard') if isinstance(entry, dict) else 'standard'

    def rows_estimate(self, keys, first_use=True):
        from . import core_budget, time_estimates
        from .queue_state import normalize_console_jobs
        entries = [(self.items[key].system, self.row_level(self.items[key].system)) for key in keys
                   if key in self.items and self.items[key].system and not self.items[key].error]
        if not entries:
            return None
        jobs = self.saved.get('jobs', 0)
        jobs = core_budget.resolve_conversions(jobs if isinstance(jobs, int) and jobs >= 0 else 0)
        state = self.first_use_state if first_use else None
        try:
            converted = {game.system for game in self.compiled_inventory.snapshot()} if state is not None else None
        except Exception as error:
            swallowed('time estimate', error)
            converted = None
        return time_estimates.queue_estimate(
            entries, jobs=jobs, per_console=normalize_console_jobs(self.saved.get('console_jobs')),
            tools_missing=bool(state and state.get('tools_missing')), shared_missing=bool(state and state.get('shared_missing')),
            converted_machines=converted)

    def duration(self, seconds, *, up=False):
        from . import time_estimates
        return time_estimates.duration_text(seconds, self.tr, up=up)

    def span(self, low, high):
        from . import time_estimates
        return time_estimates.span_text(low, high, self.tr)

    def op_estimate(self, keys):
        """The queue's estimate in sentences: the time, other players' paths, what is not counted, the first use."""
        from . import time_estimates
        estimate = self.rows_estimate(keys)
        if estimate is None or not time_estimates.table():
            return {'text': ''}
        lines = []
        if estimate.games:
            lines.append(self.tr('estimate_queue', span=self.span(estimate.typical, estimate.high),
                                 reference=time_estimates.reference_label()))
            if estimate.paths:
                lines.append(self.tr('estimate_paths_queue'))
        if estimate.unknown:
            lines.append(self.tr('estimate_unknown', count=estimate.unknown))
        if estimate.first_build:
            lines.append(self.tr('estimate_first_build', time=self.duration(estimate.first_build, up=True)))
        elif estimate.first_download:
            lines.append(self.tr('estimate_first_download'))
        return {'text': ' '.join(lines), 'low': estimate.typical if estimate.games else 0, 'high': estimate.high if estimate.games else 0}

    def first_use_note(self):
        """Said where the build tools and shared pieces are offered: the first conversion takes longer, and why."""
        from . import time_estimates
        data = time_estimates.table()
        if not data:
            return ''
        seconds, _ = time_estimates.first_use(shared_missing=True, data=data)
        return self.tr('first_use_note', time=self.duration(seconds, up=True), reference=time_estimates.reference_label())

    def first_use_sizes(self, missing) -> dict:
        """What is downloaded before the first game on this PC, in MB, by the words that name it: the tools that are missing, and the
        shared base when there is none and the option uses it. None for what is downloaded too and whose size is not known here: the
        base when the service does not say in SIZE_WAIT, the system's packages, the sources of SDL2 when it is built from them, the
        machine's engine. {} when no size is known at all."""
        from . import online, updater
        answer = []

        def ask():
            try:
                answer.append(online.first_base_bytes())
            except Exception as error:          # the question goes without it
                swallowed('size of the shared base', error)
        if self.saved.get('use_shared_base', True) is not False:
            worker = threading.Thread(target=ask, daemon=True, name='retro-recomp-base-size')
            worker.start()
            worker.join(SIZE_WAIT)
            base = answer[0] if answer else None
        else:
            base = 0
        sizes = {'first_use_tools': updater.tools_download_bytes(missing), 'first_use_base': base}
        if not any(sizes.values()):
            return {}
        if missing.get('packages') or missing.get('commands'):
            sizes['first_use_packages'] = None
        if not (missing.get('anvil') or missing.get('compiler') or shared_sdl_ready()):       # those two bring theirs, built
            sizes['first_use_sdl'] = None
        sizes['first_use_engine'] = None
        return {key: size and max(1, round(size / 1_000_000)) for key, size in sizes.items() if size != 0}

    def first_use_size(self, sizes) -> str:
        """« Before the first game, at least 723 MB to download: build tools 289 MB, shared base 434 MB, the machine's engine. »"""
        if not sizes:
            return ''
        size = lambda value: self.tr('size_megabytes', value=value)
        parts = [self.tr(key) + (f' {size(value)}' if value else '') for key, value in sizes.items()]
        return self.tr('first_use_size', size=size(sum(filter(None, sizes.values()))), parts=', '.join(parts))

    def start_estimate_clock(self, keys):
        """A new line: its estimate in the log, then a `clock` event each second until it ends."""
        from . import time_estimates
        self.batch_started = time.monotonic()
        self.job_started = {}
        self.batch_estimate = estimate = self.rows_estimate(keys, first_use=False)
        if estimate is not None and estimate.games and time_estimates.table():
            self.log_tr('estimate_log', span=self.en.span(estimate.typical, estimate.high),
                        reference=time_estimates.reference_label())
        self.clock_generation += 1
        generation = self.clock_generation

        def tick():
            while generation == self.clock_generation and self.line is not None:
                self.channel.event('clock', **self.clock_texts())
                time.sleep(CLOCK_EVERY)
        threading.Thread(target=tick, daemon=True, name='retro-recomp-clock').start()

    def clock_texts(self):
        """The line under the status (elapsed against the usual time), each running game's status cell, and the Stop
        dialog's sentence."""
        from . import time_estimates
        started, estimate = self.batch_started, self.batch_estimate
        if started is None:
            return {'line': '', 'rows': {}, 'stop': ''}
        elapsed = time.monotonic() - started
        clock = time_estimates.elapsed_text(elapsed)
        if estimate is None or not estimate.games:
            line, stop = self.tr('estimate_elapsed', elapsed=clock), ''
        else:
            span = self.span(estimate.typical, estimate.high)
            longest = self.duration(estimate.longest, up=True)
            line = (self.tr('estimate_running_over', elapsed=clock, span=span, longest=longest) if elapsed > estimate.high
                    else self.tr('estimate_running', elapsed=clock, span=span))
            stop = self.tr('stop_elapsed', elapsed=clock, span=span, longest=longest,
                           reference=time_estimates.reference_label())
        rows = {}
        for key in list(self.running):
            item, began = self.items.get(key), self.job_started.get(key)
            if item is None or began is None:
                continue
            ticking = time_estimates.elapsed_text(time.monotonic() - began)
            found = time_estimates.game_time(item.system, self.row_level(item.system))
            rows[key] = (self.tr('converting_clock', elapsed=ticking) if found is None
                         else self.tr('converting_elapsed', elapsed=ticking, typical=self.duration(found.typical)))
        return {'line': line, 'rows': rows, 'stop': stop, 'elapsed': clock}

    def stop_estimate_clock(self):
        self.clock_generation += 1
        self.batch_started = None
        self.channel.event('clock', line='', rows={}, stop='')

    # --- ROM patches ---------------------------------------------------------------------------------------------------
    def op_patch_offer(self, key):
        """What the row's menu offers: a patch at all, the sibling machines a patch may make it, and on the file as it is."""
        from . import rom_patch
        item = self.items.get(key)
        if item is None or self.patching or not rom_patch.offered(item):
            return {'offered': False, 'others': [], 'on_file': False}
        return {'offered': True, 'others': [[other.id, other.name] for other in rom_patch.other_machines(item.system)],
                'on_file': rom_patch.has_copier_header(item.path), 'folder': str(item.path.parent),
                'patterns': ['*' + suffix for suffix in rom_patch.PATCH_SUFFIXES]}

    def op_patch_suggest(self, key, patch):
        """A patch that says it makes the game another machine's (« GG2SMS »): that machine and the game's own, to ask."""
        from . import rom_patch
        from .systems import get_profile
        item = self.items.get(key)
        if item is None:
            return {}
        suggested = rom_patch.suggested_system(Path(patch), item.system)
        if not suggested:
            return {}
        return {'system': suggested, 'machine': get_profile(suggested).name, 'original': get_profile(item.system).name}

    @background
    def op_patch_apply(self, key, patches, system=None, on_file=False):
        """Patch a copy of the row's dump (rom_patch.py): the copy's path to queue, and the log line; or the refusal."""
        from . import rom_patch
        item = self.items.get(key)
        if item is None or self.patching:
            return {'error': ''}
        self.patching = True
        self.log_tr('patch_applying', title=item.title)
        try:
            game = rom_patch.apply(item.path, [Path(path) for path in patches], system=item.system, result_system=system,
                                   on_file=bool(on_file))
        except (rom_patch.PatchError, OSError) as error:
            if isinstance(error, OSError):
                error = rom_patch.PatchError('patch_unreadable', str(error))
            values = {'expected': '', 'found': '', 'feature': '', **error.values}
            reason = self.tr(error.key, **values) if error.key in rom_patch.WINDOW_KEYS else str(error)
            text = self.tr('patch_refused', reason=reason)
            self.log_tr('patch_refused', reason=self.tr_en(error.key, **values) if error.key in rom_patch.WINDOW_KEYS else str(error))
            return {'error': text}
        finally:
            self.patching = False
        if self.line is not None:
            self.log_tr('patch_kept_aside', title=game.title)
            return {'path': None}
        check = self.tr_en('patch_check_done' if game.record['patch']['checked'] else 'patch_check_none')
        crc = game.record.get('original', {}).get('crc32')
        form = game.record['patch'].get('applied_form') or ''
        if crc and form in rom_patch.FORM_WORDS:
            check += ' ' + self.tr_en('patch_form_' + form, crc=crc)
        elif crc and not game.record['patch']['checked']:
            check += ' ' + self.tr_en('patch_dump_crc', crc=crc)
        self.log_tr('patch_applied', title=game.title, check=check)
        return {'path': str(game.path)}

    # --- the system's dialog to choose a folder or files ---------------------------------------------------------------
    @background
    def op_native_pick(self, kind='folder', title='', start='', patterns=None, multiple=False, owner=0, all_files='All files', shortcuts=False):
        """The system's own dialog (Explorer on Windows, with the network places a NAS sits in; zenity or kdialog on Linux)
        for a folder (`kind` 'folder') or files ('files', `patterns` like ['*.nes'], `multiple`), over the window whose handle
        is `owner`. The answer: {'available': False} when there is none (the window shows its own picker), else
        {'available': True, 'paths': [...]}, empty when the player cancelled (native_dialog.py). `shortcuts`: a shortcut chosen is
        given as itself, not as the file it points to."""
        from . import native_dialog
        return native_dialog.pick(kind, str(title or ''), str(start or ''), patterns if isinstance(patterns, list) else [],
                                  bool(multiple), int(owner) if isinstance(owner, (int, float)) else 0, str(all_files or 'All files'),
                                  shortcuts=bool(shortcuts))

    @background
    def op_native_pick_close(self):
        """The player clicks again while the system's dialog is out of sight (Linux): it is ended, the window shows its own."""
        from . import native_dialog
        return {'closed': native_dialog.close_open()}

    @background
    def op_native_colour(self, colour='', title='', owner=0):
        """The system's colour dialog for the custom theme (Options): ChooseColor on Windows, zenity or kdialog on Linux, starting
        from `colour` ('#RRGGBB'). The answer: {'available': False} when there is none (the hex field only), else
        {'available': True, 'colour': '#RRGGBB'}, empty when the player cancelled (native_dialog.pick_colour)."""
        from . import native_dialog
        return native_dialog.pick_colour(str(colour or ''), str(title or ''), int(owner) if isinstance(owner, (int, float)) else 0)

    # --- the firmware search of a folder -------------------------------------------------------------------------------
    @background
    def op_firmware_search(self, folder, current=None):
        """Walk `folder` and the BIOS folders beside it first (firmware_search.py), `firmware_progress` events counting the files,
        then the review as the dialog's rows (bios_tree.rows): families, makers, machines and, for each firmware, found, already
        set, missing or optional. `current`: the Options' fields as typed."""
        from . import bios_tree, firmware_search
        self.firmware_cancel = cancel = threading.Event()
        every = Throttle(0.1)
        current = dict(current or {})

        def seen(files, _folder):
            if every.due():
                self.channel.event('firmware_progress', files=files)
        siblings = firmware_search.sibling_bios_folders(Path(folder))
        try:
            result = firmware_search.search(Path(folder), cancel=cancel, progress=seen, first=siblings)
        except OSError:
            result = firmware_search.Search(Path(folder), unreadable=1)
        if cancel.is_set() or result.cancelled:
            return {'cancelled': True}
        lines, _missing = firmware_search.review(result, current)
        self.firmware_lines, self.firmware_current, self.firmware_result = lines, current, result
        tree = bios_tree.lookup([name for name, _, _ in firmware_search.path_options()])
        rows = bios_tree.rows(result, lines, current, self.language, tree)
        for row in rows:
            if row['kind'] == 'item':
                row['status'] = self.tr('firmware_state_' + row['state'])
        summary = [self.tr('firmware_search_summary', files=result.files, links=result.links, large=result.large)]
        if result.priority:
            summary.append(self.tr('firmware_search_first', names='; '.join(str(place) for place in result.priority)))
        if result.limited:
            hints = firmware_search.hint_folders(Path(folder), result.priority)
            summary.append(self.tr('firmware_search_limit', files=result.files))
            if hints:
                summary.append(self.tr('firmware_search_hint', names='; '.join(str(place) for place in hints)))
            else:
                summary.append(self.tr('firmware_search_hint_none'))
        if not any(row['kind'] == 'item' and row['state'] in ('found', 'set') for row in rows):
            return {'lines': [], 'summary': '\n'.join(summary)}
        from .firmware_store import store_directory
        return {'lines': [row for row in rows], 'summary': '\n'.join(summary), 'copy_folder': str(store_directory())}

    @background
    def op_firmware_fetch(self, ticked=None):
        """« Récupérer les BIOS »: copy the ticked firmware of the last review, and what the fields already hold, into the machines'
        folders of the BIOS tree (bios_tree.fetch); the answer's `values` are the Options fields to point at the copies."""
        from . import bios_tree
        ticked = {option: bool(on) for option, on in ticked.items()} if isinstance(ticked, dict) else None
        done = bios_tree.fetch(self.firmware_lines, self.firmware_current, ticked=ticked)
        for option, error in done.failed:
            self.log(f'{option}: {error}')
        return {'values': done.values, 'copied': len(done.copied), 'same': len(done.same),
                'failed': [option for option, _ in done.failed],
                'message': self.tr('firmware_fetched', copied=len(done.copied), same=len(done.same), failed=len(done.failed))}

    def op_firmware_cancel(self):
        self.firmware_cancel.set()
        return {}

    def firmware_line_name(self, machines, label):
        """« Neo Geo · Neo Geo BIOS archive »: the machines, then the option; the option alone when it already names one."""
        text = self.tr(label) if label in STRINGS else label
        if any(text.startswith(machine) for machine in machines):
            return text
        return ' / '.join(machines) + ' · ' + text

    def extras_close(self):
        self.op_music_close()
        self.firmware_cancel.set()
        self.clock_generation += 1
        self.stop_update.set()
        # the update's worker removes what it downloaded: this process does not end under it (bridge.rs waits longer still)
        deadline = time.monotonic() + UPDATE_STOP_WAIT
        while self.updating and time.monotonic() < deadline:
            time.sleep(0.05)
        if getattr(self, 'update_ready', None) is not None:
            self.op_update_discard()         # downloaded, never restarted: nothing stays


ROLE_CHARACTERS = 160     # a folder of many images is described by its first ones


def _shorten(text: str, limit: int = ROLE_CHARACTERS) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip('; ') + '…'
