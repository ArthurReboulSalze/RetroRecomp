"""The online services the Rust interface asks of the converter (ui_bridge.py): the account (the header's player corner,
signing in by e-mailed code, the pseudonym, signing out), the Knowledge menu (sync with the shared base, import, export,
send), the sends after each batch, and the leaderboard's data. No interface here: what the window shows, the sentences it
writes from these numbers and its drawings (portraits, name styles, badges, pins, the podium) live in Rust (gui/src/account*.rs,
gui/src/board.rs). Pictures cross as PNG files (ui_bridge_games.thumbnail): the window's decoder reads PNG only.

The network calls are `background` operations: they run in a worker and answer when they end, so the window and the
other requests never wait for the site. The rules are the Tk window's (gui_account, gui_sharing, gui_leaderboard), whose
service code is shared: online.py, base_sync.discoveries_collector, knowledge_exchange, shared_run."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import conversion_counts, online
from .game_logs import record_exception, swallowed
from .gui_common import BUSY_SEND_RETRY, CLOSING_SEND, SEND_EVERY, SENDING_AVAILABLE
from .ui_bridge_games import background, thumbnail
from .board_data import frame_fit, portrait_shift

# The site's pages the window may open (open_url 'site:<page>'): the window never sends an address of its own.
SITE_PAGES = ('/account', '/account#shop', '/account#items', '/privacy')
# How long after a page of the site was opened a focus reads the account again (gui_account.focus_player).
SITE_RETURN = 15


def shop_looks(catalog, profile) -> dict:
    """What the window draws of the shop items an account view or a board entry equips (online.looks): each slot's `data`
    as the catalog gives it, the console badge shown with its label and colour, and the badges of a first place."""
    found = online.looks(catalog or {}, online.equipped(profile))

    def data(slot):
        item = found.get(slot)
        value = item.get('data') if isinstance(item, dict) else None
        return value if isinstance(value, dict) else None
    badges = []
    for badge in found['badges']:
        details = badge.get('data') if isinstance(badge.get('data'), dict) else {}
        label = details.get('label') if isinstance(details.get('label'), str) else details.get('console')
        badges.append({'id': badge.get('id', ''), 'label': str(label or badge.get('id', ''))[:6].upper(),
                       'color': details.get('color') if isinstance(details.get('color'), str) else None})
    frame = data('frame')
    return {'name_style': data('name_style'), 'pin': data('pin'), 'header_theme': data('header_theme'),
            'hover': data('hover'), 'badges': badges, 'top': online.top_badges(profile),
            'frame': {'id': found['frame'].get('id'), **frame_fit(frame)} if frame and frame.get('image') else None}


def title_names(title) -> dict:
    """A title of the site ({'id', 'name': {language: text}}): its names, for the window to pick the language's."""
    names = title.get('name') if isinstance(title, dict) else None
    return {code: text.strip()[:48] for code, text in names.items()
            if isinstance(code, str) and isinstance(text, str) and text.strip()} if isinstance(names, dict) else {}


def coin_balance(profile):
    """The RR coins balance of `GET account`, or None before the site says (gui_account.coin_balance)."""
    coins = profile.get('coins') if isinstance(profile, dict) else None
    balance = coins.get('balance') if isinstance(coins, dict) else None
    return balance if type(balance) is int else None


def picture(raw):
    """A picture's bytes as a PNG file the window reads, or None; never raising: a picture is decoration."""
    try:
        return thumbnail(raw) if raw else None
    except Exception as error:
        swallowed('picture', error, ValueError)
        return None


class OnlineServices:
    """Mixin of ui_bridge.Bridge: the account, the Knowledge menu, the sends after a batch, the leaderboard."""

    deferred_counts = None          # the timer of a send of the conversion counts left waiting

    @background
    def op_announcement(self):
        """The developer's message for the log's welcome (announcement.read, as gui_welcome.fetch_announcement): only with
        the start-up look for updates on and a service set. kind: 'message', 'offline' or 'nothing'."""
        from . import announcement
        if self.saved.get('startup_update_check', True) is False or not online.service_url():
            return {'kind': announcement.NOTHING, 'text': ''}
        kind, text = announcement.read()
        return {'kind': kind, 'text': text}

    def online_setup(self):
        self.knowledge_lock = threading.Lock()
        self.knowledge_cancel = threading.Event()
        self.held = {}                      # what a Knowledge step keeps for the next: the collected summary, a file to import
        self.auto_sending = False
        self.last_sent_at = None
        self.deferred_send = None           # a threading.Timer: the send that waits for SEND_EVERY
        self.deferred_counts = None         # the same for the conversion counts (conversion_counts.SPACING)
        self.discoveries_waiting = bool(self.saved.get('discoveries_waiting'))
        self.player_generation = 0
        self.player_reading = False
        self.report_queued = None           # a reading started after a send says how many games wait for their reward
        self.site_opened = 0.0
        self.player_checked = None
        self.board_ticket = 0
        self.online_timer_lock = threading.Lock()

    # --- the account ------------------------------------------------------------------------------------------------------
    def player_view(self, data=None) -> dict:
        """The header's player corner from an answer of online.player (or the cache): who is signed in, the name, title,
        place, coins, the portrait and frame as PNG files, the equipped looks. Signed out: `signed` False."""
        current = online.account() if SENDING_AVAILABLE else None
        data = data or {}
        account = data.get('account') or current
        view = {'available': SENDING_AVAILABLE, 'signed': bool(account)}
        if not account:
            return view
        profile = data.get('profile') or {}
        board = data.get('board') or {}
        you = board.get('you') or {}
        looks = shop_looks(data.get('shop') or {}, profile)
        frame = looks.pop('frame')
        frame_png = picture(data.get('frame')) if frame else None
        view.update(
            email=account.get('email', ''),
            name=profile.get('pseudonym') or account.get('pseudonym') or str(account.get('email', '')).split('@')[0],
            title=title_names(profile.get('title')), rank=you.get('rank'), total=you.get('total', 0) or 0,
            pending=you.get('pending', 0) or 0, demo=bool(board.get('demo')), error=data.get('error'),
            coins=coin_balance(profile), chosen=online.pseudonym_chosen(profile), portrait=picture(data.get('avatar')),
            frame={'picture': frame_png, **{key: frame[key] for key in ('hole', 'fit') if key in frame}}
            if frame and frame_png else None, looks=looks)
        shift = portrait_shift(data.get('shop') or {}, (profile.get('avatar') or {}).get('url'))
        if shift:
            view['shift'] = shift
        return view

    def op_account(self, start=False):
        """The corner from the local cache at once (no request). `start`: the window has just opened: discoveries left
        waiting when it last closed leave in a few seconds (gui.launch)."""
        if start and self.discoveries_waiting:
            self.later(6, self.send_new_discoveries)
        if start:
            self.later(8, self.send_counts)     # a withdrawal or a number left unsent goes now
        return self.player_view(online.cached_player() if SENDING_AVAILABLE and online.account() else None)

    @background
    def op_player(self, force=False):
        """Read the account from the site (online.player: at most every PLAYER_REFRESH unless `force`). Offline, the last
        known corner stays: `kept` True. A reading started after a send's claims logs the games waiting for their reward."""
        if not SENDING_AVAILABLE or not online.account():
            return self.player_view(None)
        self.player_generation += 1
        generation = self.player_generation
        self.player_checked = time.monotonic()
        cached = online.cached_player()
        try:
            data = online.player(force=force) or {'account': online.account()}
        except (online.ServiceError, online.ServiceConnectionError) as error:
            if cached:
                return {**self.player_view(cached), 'kept': True}
            data = {'account': online.account(), 'error': self.online_message(error)}
        except Exception:
            return {**self.player_view(cached), 'kept': True}
        self.log_queued(data, generation)
        return self.player_view(data)

    def op_player_due(self):
        """The window is in front again: is the account worth reading again? After PLAYER_REFRESH, or 15 s after a page of
        the site was opened from here (gui_account.focus_player)."""
        last = self.player_checked
        if not SENDING_AVAILABLE or not online.account() or last is None:
            return {'due': False}
        wait = SITE_RETURN if self.site_opened > last else online.PLAYER_REFRESH
        return {'due': time.monotonic() - last >= wait}

    def log_queued(self, data, generation):
        """After a send, once the account was read by a reading started after it: how many converted games wait for their
        reward (gui_sharing.log_queued)."""
        wanted = self.report_queued
        if wanted is None or generation < wanted:
            return
        self.report_queued = None
        count, days = online.queued_conversions((data or {}).get('profile'))
        if count:
            days = max(1, days)
            wait = self.tr_en('conversions_wait_days' if days > 1 else 'conversions_wait_day', days=days)
            self.log_tr('conversions_queued' if count > 1 else 'conversions_queued_one', count=count, wait=wait)

    def read_after_send(self):
        """A send's claims were taken: the window reads the account again at once; that reading logs what waits."""
        self.report_queued = self.player_generation + 1
        self.channel.event('player_stale')

    @background
    def op_sign_in_code(self, email):
        """Ask the site to e-mail a sign-in code (the terms were accepted in the window)."""
        try:
            online.request_code(str(email).strip(), self.language)
        except (online.ServiceError, online.ServiceConnectionError) as error:
            return {'message': self.online_message(error)}
        return {}

    @background
    def op_sign_in(self, email, code):
        from . import __version__
        from .platforms import target_id
        try:
            data = online.sign_in(str(email).strip(), str(code).strip(), f'Retro-Recomp {__version__} ({target_id()})')
        except (online.ServiceError, online.ServiceConnectionError) as error:
            return {'message': self.online_message(error)}
        self.log_tr('signin_done', email=data['email'])
        self.send_counts()                  # and the number of games recompiled (or a withdrawal still owed)
        # No pseudonym is asked with the code: a new account, or one whose name the server generated, is asked once after.
        return {'signed': True, 'ask_pseudonym': data.get('pseudonym_chosen') is False}

    @background
    def op_set_pseudonym(self, name):
        chosen = ' '.join(str(name).split())
        if not online.valid_pseudonym(chosen):
            return {'message': self.tr('online_pseudonym_invalid')}
        try:
            online.set_pseudonym(chosen)
        except (online.ServiceError, online.ServiceConnectionError) as error:
            return {'message': self.online_message(error)}
        self.log_tr('pseudonym_saved', name=chosen)
        return {'saved': True}

    @background
    def op_sign_out(self):
        self.multiplayer_signing_out()        # the room on the online list goes with the token (2 s at most)
        try:
            if conversion_counts.owes_withdrawal():
                conversion_counts.deliver()     # the last moment this account can still be told
        except Exception:
            record_exception('withdrawal at sign-out')
        with self.knowledge_lock:
            online.sign_out()
        self.tell_reported()                # the marks were the account's
        self.log_tr('signed_out')
        return self.player_view(None)

    def open_site(self, page):
        if page not in SITE_PAGES or not SENDING_AVAILABLE:
            return
        import webbrowser
        self.site_opened = time.monotonic()
        webbrowser.open_new_tab(online.service_url() + page)

    # --- the Knowledge menu -----------------------------------------------------------------------------------------------
    def knowledge_known(self):
        from .compiled_games import Game
        # Qualified games of the queue whose source moved are found like for Reconvert.
        return [Game('', item.system, item.sha256, item.title, source=str(item.path))
                for item in self.items.values() if item.system and item.sha256]

    def collector(self, cancel, progress=True):
        """base_sync.discoveries_collector with the bridge's values; its progress as `knowledge_progress` events. Without progress it is the
        send that leaves by itself: it reads no folder of the player's (Arthur, 30 December 2026)."""
        from .base_sync import discoveries_collector
        from .ui_bridge import conversion_preferences
        last = [0.0]

        def told(stage, done, total):
            now = time.monotonic()
            if stage == 'games' and done and now - last[0] < 0.2:
                return
            last[0] = now
            self.channel.event('knowledge_progress', stage=stage, done=done, total=total)
        return discoveries_collector(self.compiled_inventory, conversion_preferences(self.saved), self.knowledge_known(),
                                     cancel, told if progress else None, log=self.log, search=progress)

    @background
    def op_knowledge_collect(self, kind):
        """Count the shareable discoveries, for an export ('collect') or a send ('send_collect'). The summary stays here for
        the next step; the window gets its numbers."""
        self.held.pop(kind, None)
        if not self.compiled_inventory.snapshot():
            return {'empty': True}
        self.knowledge_cancel.clear()
        collect = self.collector(self.knowledge_cancel)
        with self.knowledge_lock:
            summary = collect()
        if kind == 'send_collect':
            pending = online.pending(summary)
            self.held[kind] = pending
            return {'games': pending['games'], 'consoles': len(pending['consoles']), 'discoveries': pending['discoveries']}
        self.held[kind] = summary
        omitted = summary['omitted']
        return {'games': summary['games'], 'consoles': len(summary['consoles']), 'discoveries': summary['discoveries'],
                'known': omitted['already_known'], 'missing': omitted['missing_rom'], 'unqualified': omitted['unqualified']}

    @background
    def op_knowledge_export(self, folder):
        """Write what the last 'collect' kept into `folder`, under the dated name the Tk window proposed
        (Retro-Recomp-knowledge-YYYY-MM-DD.rrknowledge; a number is added rather than replacing a file)."""
        from datetime import date
        from .knowledge_exchange import SUFFIX, write_knowledge
        summary = self.held.pop('collect', None)
        if summary is None:
            raise ValueError('nothing collected')
        stem = f'Retro-Recomp-knowledge-{date.today():%Y-%m-%d}'
        target = Path(folder) / (stem + SUFFIX)
        number = 2
        while target.exists():
            target = Path(folder) / f'{stem} ({number}){SUFFIX}'
            number += 1
        with self.knowledge_lock:
            written = write_knowledge(summary, target)
        omitted = written['omitted']
        return {'games': written['games'], 'consoles': len(written['consoles']), 'kib': written['bytes'] / 1024,
                'known': omitted['already_known'], 'missing': omitted['missing_rom'], 'unqualified': omitted['unqualified'],
                'cps1': written.get('schema3_only_left_out') or 0, 'path': str(target)}

    @background
    def op_knowledge_preview(self, path):
        from .knowledge_exchange import preview_import
        preview = preview_import(Path(path))
        self.held['import'] = Path(path)
        return {'discoveries': preview['discoveries'], 'games': preview['games'], 'consoles': len(preview['consoles'])}

    @background
    def op_knowledge_import(self):
        from .knowledge_exchange import import_knowledge
        source = self.held.pop('import', None)
        if source is None:
            raise ValueError('nothing to import')
        with self.knowledge_lock:
            summary = import_knowledge(source)
        self.log_left_out(summary.get('dropped'))
        return {'new': summary['new'], 'enriched': summary['enriched'], 'unchanged': summary['unchanged']}

    @background
    def op_knowledge_send(self):
        """Send what the last 'send_collect' kept (the player said yes): a summary, or `error` to show."""
        pending = self.held.pop('send_collect', None)
        if pending is None:
            raise ValueError('nothing collected')
        self.channel.event('sending', on=True, key='sending_discoveries')
        try:
            with self.knowledge_lock:
                summary = online.send(pending)
        except (online.ServiceError, online.ServiceConnectionError) as error:
            return {'error': self.online_message(error), 'error_log': self.en.online_message(error)}
        finally:
            self.channel.event('sending', on=False)
        self.manual_send_done()
        claims = summary.get('claims') or {}
        if summary.get('claims_refused'):
            self.log_tr('claims_refused', reason=', '.join(summary['claims_refused']))
        if claims:
            self.read_after_send()
        return {'games': summary['games'], 'kib': summary.get('bytes', 0) / 1024, 'new': claims.get('new') or 0,
                'converted': claims.get('converted') or 0}

    @background
    def op_base_sync(self):
        """Knowledge › Sync's first step: the local base up to the service's latest version. Its line, and whether the send
        can follow (signed in, online)."""
        with self.knowledge_lock:
            result = self.update_base_told()
        return {'line': self.base_update_line(result), 'line_log': self.en.base_update_line(result), 'offline': result.get('error') == 'offline',
                'signed': bool(online.account())}

    def op_knowledge_cancel(self):
        self.knowledge_cancel.set()
        return {}

    # --- the sends after each batch (gui_sharing.send_new_discoveries) ------------------------------------------------------
    def send_allowed(self):
        from .ui_bridge import conversion_preferences
        return (SENDING_AVAILABLE and conversion_preferences(self.saved).get('send_after_batch') and bool(online.account()))

    def later(self, seconds, call):
        timer = threading.Timer(seconds, call)
        timer.daemon = True
        timer.start()
        return timer

    def send_discoveries_soon(self):
        """After a batch: send now, or once SEND_EVERY has passed since the last send (many short batches make one send)."""
        last = self.last_sent_at
        wait = 0 if last is None else SEND_EVERY - (time.monotonic() - last)
        if wait <= 0:
            self.send_new_discoveries()
            return
        with self.online_timer_lock:
            if self.deferred_send is None and self.send_allowed():
                self.set_waiting(True)
                self.deferred_send = self.later(wait + 1, self.deferred_send_due)

    def deferred_send_due(self):
        with self.online_timer_lock:
            self.deferred_send = None
        if self.converting:
            return              # a running batch sends what it finds at its end
        if self.knowledge_lock.locked():
            with self.online_timer_lock:
                self.deferred_send = self.later(BUSY_SEND_RETRY, self.deferred_send_due)
            return
        self.send_new_discoveries()

    def set_waiting(self, waiting):
        """Discoveries wait for a send: kept in the preferences, so the next start sends them when this one cannot."""
        if waiting != self.discoveries_waiting:
            self.discoveries_waiting = waiting
            self.set_preferences({'discoveries_waiting': waiting})

    def send_new_discoveries(self):
        """Signed in with the option on: send what the shared base has not received from this account, in a worker. A
        failure only reaches the log; the games stay pending for the next batch."""
        if self.auto_sending or not self.send_allowed():
            return
        self.auto_sending = True
        self.last_sent_at = time.monotonic()
        collect = self.collector(threading.Event(), progress=False)
        self.channel.event('sending', on=True, key='sending_discoveries')

        def worker():
            summary = error = None
            try:
                with self.knowledge_lock:
                    summary = online.send_after_batch(collect)
            except Exception as exc:
                error = exc
            finally:
                self.auto_sending = False
                self.channel.event('sending', on=False)
            self.auto_sent(summary, error)
        threading.Thread(target=worker, daemon=True, name='retro-recomp-send').start()

    def auto_sent(self, summary, error):
        if error is not None:
            self.log_tr('auto_send_failed', error=self.en.service_problem(error))
            return
        self.set_waiting(False)
        summary = summary or {}
        claims = summary.get('claims') or {}
        if summary.get('games'):
            text = self.tr_en('auto_send_done', games=summary['games'])
            if claims.get('new'):
                text += ' ' + self.tr_en('knowledge_send_new', count=claims['new'])
            if claims.get('converted'):
                text += ' ' + self.tr_en('knowledge_send_converted', count=claims['converted'])
            self.log(text)
        if summary.get('claims_refused'):
            self.log_tr('claims_refused', reason=', '.join(summary['claims_refused']))
        if summary.get('games') or claims:
            self.read_after_send()

    def manual_send_done(self):
        """Knowledge › Send went through: the send waiting for SEND_EVERY is dropped and the spacing starts again."""
        with self.online_timer_lock:
            if self.deferred_send is not None:
                self.deferred_send.cancel()
                self.deferred_send = None
        self.last_sent_at = time.monotonic()
        self.set_waiting(False)

    def op_closing(self):
        """The window is closing: a send left waiting by the spacing leaves now; the window waits for it at most CLOSING_SEND
        seconds (`wait`), then the next start sends it (gui.send_before_closing)."""
        with self.online_timer_lock:
            deferred, self.deferred_send = self.deferred_send, None
        if deferred is not None:
            deferred.cancel()
            self.send_new_discoveries()
        return {'wait': CLOSING_SEND if self.auto_sending else 0}

    def online_close(self):
        with self.online_timer_lock:
            if self.deferred_send is not None:
                self.deferred_send.cancel()
                self.deferred_send = None
                self.set_waiting(True)
        if self.auto_sending:
            self.set_waiting(True)
        with self.online_timer_lock:
            if self.deferred_counts is not None:
                self.deferred_counts.cancel()      # kept on disk: the next start sends it
                self.deferred_counts = None
        self.knowledge_cancel.set()

    # --- the conversion counts (conversion_counts.py): a number per machine, with the discoveries ---------------------------
    def sending_chosen(self, before, after):
        """« Send my new discoveries and the number of games » was saved in Options: turned on by the player's own hand, it also
        asks again for an account whose numbers were erased on the site. Turned off, nothing leaves; what left stays there."""
        if SENDING_AVAILABLE and after and not before:
            # signed out, the choice waits for the next account that signs in
            self.set_preferences({'counts_told': True, 'counts_chosen': not conversion_counts.set_consent(True)})
            self.send_counts()

    def counts_go(self):
        """Whether the numbers may leave now: the one sending option is on, and the player was told. An account of before this
        (1.15.0 had a box of its own, off at first) is told in the log once, and nothing leaves until the next batch or start."""
        if conversion_counts.owes_withdrawal():
            return True                         # an erasure asked in 1.15.0 always goes
        if self.saved.get('send_after_batch', True) is False:
            return False
        if self.saved.get('counts_chosen'):
            self.set_preferences({'counts_chosen': not conversion_counts.set_consent(True)})
        if conversion_counts.known():
            return True                         # its answer is kept: yes, or no (erased on the site, or the box unticked in 1.15.0)
        if not self.saved.get('counts_told'):
            self.set_preferences({'counts_told': True})
            self.log_tr('counts_told')
            return False
        return conversion_counts.set_consent(True)

    def send_counts(self):
        """Tell the site what it is owed, in a worker and without a word: nothing without an account or with the sends off."""
        if not SENDING_AVAILABLE or not online.account() or not self.counts_go():
            return
        games = self.compiled_inventory.snapshot()

        def worker():
            try:
                _outcome, wait = conversion_counts.deliver(games)
            except Exception:
                record_exception('conversion counts delivery')           # never the player's log: the next batch or start tries again
                return
            if wait is None:
                return
            with self.online_timer_lock:
                if self.deferred_counts is None:
                    self.deferred_counts = self.later(wait + 1, self.deferred_counts_due)
        threading.Thread(target=worker, daemon=True, name='retro-recomp-counts').start()

    def deferred_counts_due(self):
        with self.online_timer_lock:
            self.deferred_counts = None
        self.send_counts()

    # --- the leaderboard --------------------------------------------------------------------------------------------------
    def op_board(self, period='all'):
        """Load the ranking (`all` or `month`): `board` events with this request's ticket, in the order of
        gui_leaderboard.board_messages (a kept board at once, then the fresh one, then the podium's pictures)."""
        from .board_data import board_messages
        self.board_ticket += 1
        ticket = self.board_ticket
        period = 'month' if period == 'month' else 'all'

        def worker():
            try:
                for kind, *data in board_messages(period, self.online_message):
                    if ticket != self.board_ticket:
                        return              # a newer load (the period switch) wins
                    self.channel.event('board', ticket=ticket, **self.board_event(kind, data))
            except Exception as exc:
                self.channel.event('board', ticket=ticket, kind='board', error=str(exc) or type(exc).__name__, entries=[])
        threading.Thread(target=worker, daemon=True, name='retro-recomp-board').start()
        return {'ticket': ticket, 'mine': self.my_pseudonym(), 'signed': bool(SENDING_AVAILABLE and online.account())}

    @staticmethod
    def my_pseudonym():
        cached = online.cached_player() if SENDING_AVAILABLE and online.account() else None
        if not cached:
            return None
        return (cached.get('profile') or {}).get('pseudonym') or (cached.get('account') or {}).get('pseudonym')

    def board_event(self, kind, data) -> dict:
        from .board_data import FRAME_KEY, board_date, portrait_path
        if kind == 'stale':
            return {'kind': 'stale', 'date': board_date(data[0])}
        if kind == 'portraits':
            return {'kind': 'pictures', 'pictures': self.board_pictures(data[0])}
        if kind == 'kept':
            (board, when, shop), held = data
            answer, error = board, None
        else:
            (answer, error, shop), held = data
            when = None
        entries = []
        for entry in (answer or {}).get('entries', []) if not error else []:
            counts = {}
            for console in (entry.get('counts') or {}).values():
                for name, value in (console.items() if isinstance(console, dict) else ()):
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        counts[name] = counts.get(name, 0) + int(value)
            looks = shop_looks(shop, entry)
            frame = looks.pop('frame')
            entries.append({'rank': entry.get('rank'), 'name': entry.get('pseudonym') or '', 'total': entry.get('total', 0) or 0,
                            'games': entry.get('games', 0) or 0, 'shared': entry.get('numbers', True) is not False,
                            'counts': counts, 'title': title_names(entry.get('title')), 'looks': looks,
                            'portrait': portrait_path(entry),
                            'frame': {'key': FRAME_KEY + frame['id'], **{key: frame[key] for key in ('hole', 'fit') if key in frame}}
                            if frame and frame.get('id') else None})
            shift = portrait_shift(shop, portrait_path(entry))
            if shift:
                entries[-1]['shift'] = shift
        you = (answer or {}).get('you') or {}
        return {'kind': 'kept' if kind == 'kept' else 'board', 'error': error, 'entries': entries,
                'date': board_date(when) if when else None,
                'demo': bool((answer or {}).get('demo')), 'you': {'rank': you.get('rank'), 'total': you.get('total', 0) or 0},
                'pictures': self.board_pictures(held)}

    @staticmethod
    def board_pictures(held) -> dict:
        """{portrait path or frame key: PNG file} of the podium's pictures."""
        return {key: path for key, path in ((key, picture(raw)) for key, raw in (held or {}).items()) if path}
