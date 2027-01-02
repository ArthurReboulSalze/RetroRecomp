"""The Multiplayer window's room for the Rust interface (ui_bridge.py): the games this PC can host and its addresses, the room
itself (host or join, through netplay/lobby_client's controller and worker), what the lobby asks of it (pick, ready, chat,
seats, modes, launch, late joins, turns), the reconversions asked from the room, and the room as it changes, sent as events.
No interface here: the pages, the cards, the round button and every sentence live in Rust (gui/src/mp*.rs); the rules are the
Tk window's (multiplayer_view.py and its parts), whose logic without tkinter is shared in multiplayer_services.py.

The room's worker writes into the controller's model on its own thread; one thread of this bridge (`mp_poll`, every POLL)
reads the model and sends `mp_room` when its version changed (the room, the roster, the game, the checks, the new chat lines and
notes), `mp_link` when the match's link line or its turns changed, and `mp_failed` when the room ended on its own (it is left
here first). The same thread steps « Visible » and the online list (ui_bridge_nearby.py)."""
from __future__ import annotations

import threading
import time

from . import multiplayer_services as services
from .game_logs import record_exception
from .ui_bridge_room_games import RoomGames, core_wanted, mend

POLL = 0.15
ADDRESSES_S = 5
JOIN_WAIT_S = 20                 # a guest's room that has not answered by then: unreachable
CHAT_MAX = 80
SHARINGS = ('per_player', 'everyone', 'turns')
GUN_MODES = ('turns', 'gun_and_pad', 'two_guns')
MODES = SHARINGS + ('link',)
PHRASES = ('GG', 'Ready?', 'Again?', 'Pause please', 'One moment', 'Thanks!')   # RRHK_PHRASE_GG..THANKS (hostkit_session.h)


def address_record(found) -> dict:
    """One of this PC's addresses as the host's page lists it: the address, its adapter's name and its kind."""
    if isinstance(found, str):
        return {'address': found, 'adapter': '', 'kind': ''}
    return {'address': found.address, 'adapter': found.adapter or '', 'kind': found.kind or ''}


class MultiplayerServices(RoomGames):
    """Mixin of ui_bridge.Bridge: the Multiplayer window's room (op_mp_*)."""

    mp_removed_from = frozenset()           # the secrets of the rooms whose host removed this player: not joined again
    mp_join_secret = b''

    def multiplayer_setup(self):
        self.mp_lock = threading.RLock()
        self.mp_window = False              # the Rust window's Multiplayer window is open
        self.mp_controller = None
        self.mp_role = None                 # 'host' or 'guest' while a room is open or opening
        self.mp_mode = 'local'
        self.mp_invitation = ''
        self.mp_name = ''
        self.mp_games = []                  # (inventory entry, control.Game or Stale) this PC can host
        self.mp_stale = set()               # executables of an earlier version (picked: reconverted first)
        self.mp_pending_pick = None
        self.mp_version = -1
        self.mp_seen = (0, 0, 0)            # chat lines, notices and errors sent of this room
        self.mp_refusals = set()            # matches whose refused option was said
        self.mp_link_sent = None
        self.mp_joined_at = None
        self.mp_reconverting = None         # (report, stamp, entry) of a reconversion asked from the room
        self.mp_stale_wait = None
        self.mp_poll_thread = None
        self.mp_closing = threading.Event()
        self.mp_wrong_keys = None           # the keys each host turned away (limits.Admission), over the rooms tried
        self.mp_join_address = ''
        self.mp_join_secret = b''
        self.nearby_setup()

    # --- the window --------------------------------------------------------------------------------------------------
    def op_mp_open(self):
        """The window opens: what its pages need at once; the games and the addresses follow (`mp_games`)."""
        from .netplay import invitation
        with self.mp_lock:
            self.mp_window = True
            self.mp_host_choice = None              # said again by the page that chooses one
        self.mp_poll_start()
        self.mp_load_games()
        secret = bytes(range(16))
        name = services.online_pseudonym()[:16]
        return {'internet': services.internet_ready(), 'internet_warning': self.saved.get('internet_warning') is not False,
                'name': name, 'auto_ready': self.saved.get('multiplayer_auto_ready') is True,
                'port': invitation.DEFAULT_PORT,
                'example': invitation.format_invitation('192.168.1.20', invitation.DEFAULT_PORT, secret),
                'example_code': invitation.encode_secret(secret), 'friends': list(self.nearby_friends())}

    def op_mp_close(self):
        """The window closes (the player answered its question): the room is left, the online list stops."""
        with self.mp_lock:
            self.mp_window = False
            self.mp_host_choice = None
            self.mp_leave_room()
        self.mp_online_close()
        return {}

    def op_mp_reload(self):
        """The collection changed under the Play view's pane (a conversion, a scan): the games to host are read again (`mp_games`)."""
        if self.mp_window:
            self.mp_load_games()
        return {}

    def mp_load_games(self):
        from .netplay.lobby_check import LocalLibrary

        def work():
            try:
                games = LocalLibrary(self.compiled_inventory).hostable()
            except Exception:                   # a library this PC cannot read: no game to offer, said on the page
                games = []
            games = sorted(games, key=lambda item: item[0].title.casefold())
            with self.mp_lock:
                self.mp_games = games
                self.mp_stale = {entry.executable for entry, game in games if getattr(game, 'stale', False)}
            self.channel.event('mp_games', games=[{'key': entry.key, 'title': entry.title, 'system': entry.system,
                                                   'stale': entry.executable in self.mp_stale} for entry, _game in games],
                               addresses=self.mp_addresses())
        threading.Thread(target=work, name='multiplayer-games', daemon=True).start()

    @staticmethod
    def mp_addresses():
        try:
            from .netplay.lan_transport import local_networks
            return [address_record(found) for found in local_networks()]
        except OSError:
            return []

    def op_mp_addresses(self):
        """This PC's addresses again (the host's page asks every few seconds: a hotspot started meanwhile)."""
        return {'addresses': self.mp_addresses()}
    op_mp_addresses.background = True

    def mp_entry(self, key):
        with self.mp_lock:
            return next((entry for entry, _game in self.mp_games if entry.key == key), None)

    def op_mp_auto_ready(self, on):
        self.set_preferences({'multiplayer_auto_ready': bool(on)})
        return {}

    # --- opening and leaving a room ----------------------------------------------------------------------------------
    def mp_log_dir(self):
        from .game_logs import logs_folder
        folder = logs_folder()
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def op_mp_host(self, key, address, port, name, sharing='per_player', internet=False, public=None):
        """Open a room with one of this PC's games, on one of its addresses. {'error': key} when it cannot."""
        from .netplay import ipv6_address, lobby_client
        host_config = services.room_configs()[0]
        entry = self.mp_entry(key)
        if entry is None or self.mp_role is not None:
            return {'error': 'mp_games_none' if entry is None else 'mp_opening'}
        try:
            arguments = (address, int(port), name, sharing if sharing in SHARINGS else 'per_player', self.mp_log_dir())
            if internet and services.internet_ready():
                typed = (public or '').strip() or None
                if typed is not None and not lobby_client.joinable_address(typed):
                    return {'error': 'mp_error_ipv4_only'}
                here = ipv6_address.for_room(address)
                config, text = host_config(*arguments, internet=True, public_address=typed, address6=here.address if here else None,
                                           typed_here=lobby_client.own_address(typed))
            else:
                config, text = host_config(*arguments)
        except (OSError, ValueError, TypeError):    # host_config refuses an address off the local network
            return {'error': 'mp_error_not_local'}
        with self.mp_lock:
            self.mp_role, self.mp_pending_pick, self.mp_invitation, self.mp_name = 'host', entry, text, name
            self.mp_mode = 'internet' if internet and services.internet_ready() else 'local'
        self.mp_start(config)
        return {'ok': True}

    def op_mp_parse(self, text):
        """An invitation pasted in the join page: its address, port and code (the fields stay editable). A key (RR2) stays."""
        from .netplay import invitation
        text = (text or '').strip()
        if not text or text.upper().startswith('RR2'):
            return {'key': bool(text)}
        try:
            found = invitation.parse(text)
        except invitation.InvitationError:
            return {'bad': True}
        return {'address': found.address, 'port': found.port, 'code': invitation.encode_secret(found.secret)}

    def mp_accepted(self, key, passcode):
        """An ask of the online list was accepted: its pass, for the next join with this key only. The room itself is remembered
        as one the player did not choose (its secret is new for every room): joined again by the same key, it still is one."""
        from .netplay import internet_key
        self.mp_pass = (key, passcode)
        self.mp_listed_rooms = {*getattr(self, 'mp_listed_rooms', ()), internet_key.parse_any(key).secret}

    def op_mp_join(self, by, key='', address='', port='', code='', name='', internet=False):
        """Join a room: by a key or an invitation, or by its address and code. {'error': key} when the text is not one."""
        from .netplay import internet_key, invitation, lobby_client
        guest_config = services.room_configs()[1]
        internet = bool(internet) and services.internet_ready()
        key = (key or '').strip()
        try:
            log_dir = self.mp_log_dir()
            if by == 'key' and key.upper().startswith('RR2'):
                config = guest_config(key, name, log_dir)
            elif internet and by == 'address':
                manual = getattr(lobby_client, 'guest_config_manual', None)
                if manual is None:
                    raise invitation.InvitationError('no manual form')
                config = manual((address or '').strip(), int(port or 0), (code or '').strip(), name, log_dir)
            else:
                text = key if by == 'key' else ''
                if by == 'key':
                    found = invitation.parse(text)
                    address, port, secret = found.address, found.port, found.secret
                else:
                    secret = invitation.decode_secret((code or '').strip())
                    if secret is None:
                        raise invitation.InvitationError('bad code')
                config = guest_config(invitation.format_invitation((address or '').strip(), int(port), secret), name, log_dir)
        except (invitation.InvitationError, ValueError, OSError, TypeError) as error:
            codes = {'typo': 'mp_error_key_typo', 'other_version': 'mp_error_key_version', 'code_typo': 'mp_error_code_typo'}
            return {'error': codes.get(getattr(error, 'code', None), 'mp_bad_invitation')}
        if isinstance(config.get('room'), dict):
            found = internet_key.parse_any(config['room']['invitation'], bool(config.get('tests')))
            if self.mp_removed(found.secret):
                return {'error': 'mp_error_kicked'}     # over IPv4 and IPv6 alike: the host refuses the address it saw only
            self.mp_join_address, self.mp_join_secret = found.address, found.secret
        passed, self.mp_pass = getattr(self, 'mp_pass', None), None     # an accepted online ask: its pass, for this key only
        if passed is not None and passed[0] == key and isinstance(config.get('room'), dict):
            config['room']['pass'] = passed[1].hex()
        if isinstance(config.get('room'), dict) and self.mp_room_listed(config):
            config['room']['listed'] = True
        with self.mp_lock:
            self.mp_role, self.mp_name = 'guest', name
            self.mp_mode = 'internet' if internet else 'local'
            self.mp_joined_at = time.monotonic()
        self.mp_start(config)
        return {'ok': True}

    def mp_room_listed(self, config) -> bool:
        from .netplay import internet_key
        listed = getattr(self, 'mp_listed_rooms', ())
        return bool(listed) and internet_key.parse_any(config['room']['invitation'], bool(config.get('tests'))).secret in listed

    def mp_start(self, config):
        from .netplay.lobby_client import LobbyController
        from .netplay.lobby_check import LocalLibrary
        controller = LobbyController(LocalLibrary(self.compiled_inventory))
        controller.converting = self.mp_converting_now
        with self.mp_lock:
            self.mp_forget_games()
            self.mp_controller = controller
            self.mp_version, self.mp_seen, self.mp_refusals, self.mp_link_sent = -1, (0, 0, 0), set(), None
        start = services.room_configs()[2]
        try:
            start(controller, config, log=self.mp_log_dir() / 'worker.txt')
        except OSError as error:
            self.mp_failed(str(error), None)

    def mp_leave_room(self):
        """Close this PC's room (a host closes it for everyone; a guest leaves it). The worker stops on a thread."""
        with self.mp_lock:
            controller, self.mp_controller, self.mp_role = self.mp_controller, None, None
            self.mp_invitation, self.mp_pending_pick, self.mp_joined_at = '', None, None
            self.mp_reconverting = self.mp_stale_wait = None
            self.mp_forget_games()
        self.publish_left()
        if controller is not None:
            close_room = services.room_configs()[3]
            threading.Thread(target=close_room, args=(controller,), name='multiplayer-close', daemon=True).start()

    def op_mp_leave(self):
        self.mp_leave_room()
        return {}

    def mp_failed(self, detail, code, gone=False):
        """The room ended on its own (it did not open, could not be joined, or the host closed it): left here, then said."""
        role = self.mp_role
        if code == 'wrong_key' and role == 'guest' and self.mp_host_wrong_key(time.monotonic()):
            code = 'too_many'
        if code == 'kicked' and role == 'guest' and self.mp_join_secret:
            self.mp_remember_removed(self.mp_join_secret)
        self.mp_leave_room()
        self.channel.event('mp_failed', detail=str(detail or ''), code=code or '', gone=gone, role=role or '')

    REMOVED_KEPT, REMOVED_DAYS = 32, 1.0

    def mp_removed(self, secret: bytes) -> bool:
        """Whether the host of that room removed this player in the last day (kept in the preferences: a restart of the converter
        changes nothing). Only a digest of the room's secret is kept, never the key."""
        import hashlib
        digest, now = hashlib.sha256(b'retro-recomp-removed\0' + secret).hexdigest()[:32], time.time()
        kept = getattr(self, 'saved', {}).get('mp_removed') or []
        return secret in self.mp_removed_from or any(isinstance(item, list) and len(item) == 2 and item[0] == digest
                                                     and isinstance(item[1], (int, float)) and now - item[1] < self.REMOVED_DAYS * 86400
                                                     for item in kept)

    def mp_remember_removed(self, secret: bytes) -> None:
        import hashlib
        self.mp_removed_from = frozenset((*self.mp_removed_from, secret))
        digest, now = hashlib.sha256(b'retro-recomp-removed\0' + secret).hexdigest()[:32], time.time()
        kept = [item for item in (getattr(self, 'saved', {}).get('mp_removed') or [])
                if isinstance(item, list) and len(item) == 2 and isinstance(item[1], (int, float)) and now - item[1] < self.REMOVED_DAYS * 86400]
        if hasattr(self, 'set_preferences'):
            self.set_preferences({'mp_removed': (kept + [[digest, int(now)]])[-self.REMOVED_KEPT:]})

    def mp_host_wrong_key(self, now) -> bool:
        """This PC's own count of the keys that host turned away: True while the host refuses this address without a word
        (`limits.Admission`, the host's own rule: three in a minute, then five minutes), whatever the key."""
        from .netplay.limits import Admission
        tries = self.mp_wrong_keys = getattr(self, 'mp_wrong_keys', None) or Admission()
        host = getattr(self, 'mp_join_address', '')
        return tries.refused(host, now) or tries.failed(host, now)

    # --- what the lobby asks -----------------------------------------------------------------------------------------
    def mp_call(self, method, *arguments):
        controller = self.mp_controller
        if controller is None:
            return None
        hook = getattr(controller, method, None)
        return hook(*arguments) if hook is not None else None

    def op_mp_pick(self, key):
        """The host picks one of its games. {'refused': True} when the room cannot take it; {'stale': True} when it is of an
        earlier version (the window asks to reconvert it first); {'forced': value} its forced video standard."""
        entry = self.mp_entry(key)
        if entry is None or self.mp_controller is None:
            return {'refused': True}
        self.mp_lost = None                     # the player's own choice
        refusal = self.mp_controller.pick(entry)
        if refusal:
            return {'refused': True, 'stale': entry.executable in self.mp_stale}
        return {'forced': services.forced_standard(entry) if self.mp_reconverting is None else None}

    def op_mp_ready(self, on):
        self.mp_call('ready', bool(on))
        return {}

    def op_mp_say(self, text):
        text = ' '.join(str(text or '').split())[:CHAT_MAX]
        if text:
            self.mp_call('say', text)
        return {}

    def op_mp_move(self, guest, seat):
        model = self.mp_model()
        if model is not None and guest and 1 <= int(seat) < max(2, model.seats_max):
            self.mp_call('move', int(guest), int(seat))
        return {}

    def op_mp_sharing(self, mode):
        if mode in MODES:
            self.mp_call('set_sharing', mode)
        return {}

    def op_mp_gun(self, mode):
        if mode in GUN_MODES and self.mp_role == 'host':
            self.mp_call('set_gun_mode', mode)
        return {}

    def op_mp_launch(self, keep_open=False):
        if self.mp_controller is None:
            return {'refused': True}
        game = getattr(self.mp_model(), 'game', None)
        if isinstance(game, dict) and self.mp_converting_now(game.get('machine'), game.get('rom')):
            return {'refused': True}                # its executable is about to be another one (the window's button waits too)
        if self.mp_controller.picked is not None and self.mp_controller.repick(self.mp_controller.picked) in ('sent', 'refused'):
            return {'refused': True}                # converted again a moment ago: the guests answer for the new one first
        return {'refused': bool(self.mp_controller.launch({}, need_ready=True, keep_open=bool(keep_open)))}

    def op_mp_let_in(self, guest):
        if self.mp_role == 'host':
            self.mp_call('let_in', int(guest))
        return {}

    def op_mp_kick(self, guest, name):
        """The host removes a member. `name`: who the question was about (a number goes to the next one who comes)."""
        model = self.mp_model()
        if self.mp_role == 'host' and model is not None and int(guest) > 0:
            with model.lock:
                there = any(player.get('guest') == int(guest) and player.get('name') == name for player in model.players)
            if there:
                self.mp_call('kick', int(guest))
        return {}

    def op_mp_let_watch(self, guest):
        if self.mp_role == 'host':
            self.mp_call('watch', int(guest))
        return {}

    def op_mp_invite_play(self, guest):
        if self.mp_role == 'host':
            self.mp_call('invite_to_play', int(guest))
        return {}

    def op_mp_ask(self, want):
        """A waiting guest asks the host to play or to watch; the same ask again withdraws it."""
        model = self.mp_model()
        if model is None or want not in ('play', 'watch'):
            return {}
        with model.lock:
            mine = next((dict(p) for p in model.players if p.get('guest') == model.me), {})
        self.mp_call('ask', 'none' if mine.get('asked') == want else want)
        return {}

    def op_mp_give(self, seat):
        self.mp_call('pass_token', int(seat))
        return {}

    def op_mp_share(self, mode):
        from .netplay import seat_map
        self.mp_call('set_share_mode', seat_map.SHARED_TURNS if mode == 'turns' else seat_map.SHARED_ALL)
        return {}

    def op_mp_public(self, text):
        text = str(text or '').strip()
        if text:
            self.mp_call('set_public_address', text)
        return {}

    def op_mp_focus(self):
        """The window came back to the front (from Windows' firewall page, say): a firewall read as blocking is read again."""
        if self.mp_role == 'host':
            self.mp_call('recheck_firewall', True)
        return {}

    def op_mp_firewall(self):
        services.open_firewall_settings()
        return {}

    def op_mp_reconvert(self, standard=None, key=None, repick=False):
        """Reconvert one export for the room: the host's pick (`key`), with `standard` (None: Auto) for this game only, or a guest's own
        export of the pick (its latest answer's), made as the host's: its core, and `standard` or the host's where the two differ.
        {'started': False} when it cannot."""
        if key is not None:
            entry = self.mp_entry(key)
        else:
            answer = self.mp_own_answer()
            entry = (answer or {}).get('entry')
        if entry is None or not self.can_reconvert():
            return {'started': False}
        report, stamp = services.report_stamp(entry)
        stale = key is not None and entry.executable in self.mp_stale and not repick
        if stale:
            self.mp_stale_wait = (report, stamp, entry)
        else:
            if key is None and standard is None:
                standard = next((there or 'auto' for name, _, there in answer.get('differs') or () if name == 'standard'), 'same')
            if standard != 'same':                  # what both have already is kept
                self.reconvert_standard = {**(getattr(self, 'reconvert_standard', None) or {}),
                                           entry.identity: None if standard in (None, 'auto') else standard}
            self.mp_reconverting, self.mp_idle_looks = (report, stamp, entry), 0
        core = core_wanted(answer, self.mp_model().game) if key is None else None
        started = self.op_reconvert([entry.key], **({'core': core} if core else {})).get('started', False)
        if not started:
            self.mp_stale_wait = self.mp_reconverting = None
        return {'started': started}

    # --- the room as it changes ----------------------------------------------------------------------------------------
    def mp_model(self):
        controller = self.mp_controller
        return controller.model if controller is not None else None

    def mp_own_answer(self):
        """A guest's latest answer to the current pick (lobby_client.answers), or None."""
        controller = self.mp_controller
        answers = getattr(controller, 'answers', None) if controller is not None else None
        if not answers:
            return None
        record = answers[-1]
        return record if record.get('selection') == getattr(controller.model, 'selection', None) else None

    def mp_poll_start(self):
        with self.mp_lock:
            if self.mp_poll_thread is not None and self.mp_poll_thread.is_alive():
                return
            self.mp_poll_thread = threading.Thread(target=self.mp_poll, name='multiplayer-poll', daemon=True)
            self.mp_poll_thread.start()

    def mp_poll(self):
        """Every POLL while the window is open or « Visible » is on: the room, « Visible » and the online list."""
        while not self.mp_closing.wait(POLL):
            for step in (self.mp_poll_room, self.nearby_tick, self.mp_online_tick):
                try:
                    step()
                except Exception:               # a bug here never ends the thread: the room goes on
                    record_exception('room poll')
            if not self.mp_window and not self.nearby_on():
                with self.mp_lock:
                    if not self.mp_window and not self.nearby_on():
                        self.mp_poll_thread = None
                        return

    def mp_poll_room(self):
        self.mp_watch_games()
        controller = self.mp_controller
        if controller is None:
            return
        model = controller.model
        if self.mp_role == 'host' and hasattr(controller, 'recheck_firewall'):
            controller.recheck_firewall()       # a firewall read as blocking is read again while the room is open
        if model.version != self.mp_version:
            self.mp_version = model.version
            with model.lock:
                room, code, detail = model.room, model.room_code, model.room_detail
            if room == 'error':
                self.mp_failed(detail, code)
                return
            if room in ('host_gone', 'closed') and self.mp_role == 'guest':
                self.mp_failed(detail, code if room == 'host_gone' else 'closed', gone=True)
                return
            if room == 'open' and self.mp_role == 'host' and self.mp_pending_pick is not None:
                entry, self.mp_pending_pick = self.mp_pending_pick, None
                self.channel.event('mp_picked', key=entry.key, **self.op_mp_pick(entry.key))
            self.channel.event('mp_room', **self.mp_snapshot(model))
            self.publish_draw()
        elif self.mp_role == 'guest' and model.room == 'connecting' and self.mp_joined_at is not None:
            if time.monotonic() - self.mp_joined_at > JOIN_WAIT_S:
                self.mp_failed('', 'unreachable')
                return
        link = self.mp_link_state(model)
        if link != self.mp_link_sent:
            self.mp_link_sent = link
            self.channel.event('mp_link', **link)

    def mp_link_state(self, model):
        """The link line (tier, delay, slow link, path) and who holds the shared controls, as the worker says them now."""
        controller = self.mp_controller
        link = (controller.link() if controller is not None else None) or {}
        turn = None
        if model.phase in ('launching', 'playing'):
            status = getattr(getattr(controller, 'worker', None), 'status', None) or {}
            with model.lock:
                launch = dict(getattr(model, 'last_launch', None) or {})
            token = status.get('token')
            turn = {'sharing': status.get('sharing') or launch.get('sharing'), 'holder': token if isinstance(token, int) else None,
                    'names': [str(name) for name in (launch.get('names') or [])]}
        return {'link': {key: link.get(key) for key in ('tier', 'prediction', 'delay', 'slow', 'path')}, 'turn': turn}

    def mp_phrase(self, number):
        """A ready-made chat phrase (the games' six, RRHK_PHRASE_*) in the interface's language, from the games' catalogue."""
        from .i18n import catalog
        english = PHRASES[number - 1]
        return english if self.language == 'en' else catalog(self.language).get('runtime', {}).get(english, english)

    def mp_differs(self, differs, machine):
        from .machine_cores import identity_label, option_names
        from .netplay import lobby_check
        out, two_cores = [], any(name in option_names() for name, _, _ in differs)
        for name, here, there in differs:
            kind, label = services.option_label(name, machine)
            here, there = lobby_check.cores_named(name, here, there) or (here, there)
            if identity_label(name) is not None:
                if two_cores:           # only one core says it: the other's silence is not « 0 », and « Core » is the reason
                    continue
                here, there = here or '0', there or '0'
            out.append({'name': name, 'label': label, 'label_is_key': kind == 'key', 'here': here, 'there': there})
        return out

    def mp_snapshot(self, model) -> dict:
        """The room as the window draws it: plain values, the new chat lines and notes since the last snapshot."""
        from .netplay import late_join, lobby_check, seat_map
        with model.lock:
            players, me, seats_max = [dict(p) for p in model.players], model.me, model.seats_max
            game, sharing, phase, selection = model.game, model.sharing, model.phase, model.selection
            checks = {guest: dict(value) for guest, value in model.checks.items()}
            chat, notices, errors = list(model.chat), list(model.notices), list(model.errors)
            matches = [dict(match) for match in model.matches]
            starting = bool(getattr(model, 'starting', False))
            vacant, late_events = getattr(model, 'vacant', 0), list(getattr(model, 'late', ()))
            fields = {'room': model.room, 'address': list(model.address) if model.address else None,
                      'back': dict(model.last_back) if model.last_back else None, 'internet': model.internet,
                      'invitation': getattr(model, 'key', None) or model.invitation or self.mp_invitation,
                      'public': getattr(model, 'public', None), 'reach': getattr(model, 'reach', None),
                      'public6': getattr(model, 'public6', None), 'reach6': getattr(model, 'reach6', None),
                      'firewall': getattr(model, 'firewall', None), 'firewall_cause': getattr(model, 'firewall_cause', ''),
                      'firewall_network': getattr(model, 'firewall_network', ''), 'listed': sorted(getattr(model, 'listed', {}) or {})}
            fields['code'] = services.room_code({'code': getattr(model, 'code', None),
                                                 'invitation': model.invitation or self.mp_invitation})
        host = self.mp_role == 'host'
        machine = (game or {}).get('machine')
        own = self.mp_own_answer() if not host else None
        rows = []
        for player in players:
            guest = player.get('guest', 0)
            check = checks.get(guest) or {}
            if player.get('check') != 'other':
                differs = []
            elif host:          # « here » is the host's own value: the guest's options stand for « the other side »
                differs = lobby_check.option_differences(check.get('run_options') or '', (game or {}).get('run_options') or '')
            elif guest == me:
                differs = list((own or {}).get('differs') or [])
            else:
                differs = []
            reasons = lobby_check.reason_names(check.get('reasons') or 0)
            rows.append({key: player.get(key) for key in ('seat', 'guest', 'name', 'ready', 'check', 'role', 'asked', 'in_match')}
                        | {'reasons': reasons, 'differs': self.mp_differs(differs, machine)})
        seen_chat, seen_notices, seen_errors = self.mp_seen
        new_chat = []
        for line in chat[seen_chat:] if len(chat) >= seen_chat else chat:
            phrase = line.get('phrase') or 0
            new_chat.append({'name': line.get('name') or '',
                             'text': self.mp_phrase(phrase) if 1 <= phrase <= len(PHRASES) else line.get('text') or ''})
        notes = [{'notice': notice.get('code'), 'words': notice.get('words') or {}} for notice in notices[seen_notices:]]
        for error in errors[seen_errors:]:
            notes.append({'error': error.get('code'), 'setting': services.refused_setting(error.get('detail')),
                          'detail': error.get('detail') if isinstance(error.get('detail'), str) else ''})
        for match in matches:
            key = services.refused_setting(match.get('detail')) if match.get('outcome') == 'refused' else None
            if key and match.get('match_id') not in self.mp_refusals:
                self.mp_refusals.add(match.get('match_id'))
                notes.append({'refused': key})
        self.mp_seen = (len(chat), len(notices), len(errors))
        last = matches[-1] if matches else {}
        late = services.late_state(players, vacant, late_events)
        offered = late_join.offers_late_join(machine, seat_map.BY_NAME.get(sharing, seat_map.LINK))
        return {**fields, 'role': self.mp_role or '', 'mode': self.mp_mode, 'phase': phase, 'starting': starting and phase == 'lobby', 'me': me, 'seats_max': seats_max,
                'sharing': sharing, 'selection': selection, 'vacant': vacant, 'players': rows,
                'game': ({key: game.get(key) for key in ('title', 'machine', 'gun_mode', 'gun_choices', 'gun_note')}
                         if isinstance(game, dict) else None),
                'chat': new_chat, 'notes': notes,
                'refused': services.refused_setting(last.get('detail')) if last.get('outcome') == 'refused' else None,
                'late': {'vacant': late['vacant'], 'watchers': late['watchers'], 'notes': sorted(late['notes'], key=str),
                         'free': late['free'], 'offered': offered, 'most_watchers': late_join.MAX_WATCHERS},
                'own_entry': bool(own and own.get('entry') is not None), 'reconverting': self.mp_reconverting is not None or bool(self.mp_game_state),
                'converting': self.mp_game_state, 'mend': '' if host else mend(own, game),
                'publish': self.publish_state(model)}

    def multiplayer_stop(self):
        """The converter exits: the room is left, « Visible » stops, the published room is withdrawn (2 s at most)."""
        self.mp_closing.set()
        self.mp_leave_room()
        self.nearby_stop()
        self.mp_online_close()
