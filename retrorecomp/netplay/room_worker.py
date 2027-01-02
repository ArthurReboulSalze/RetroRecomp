"""The worker of a room (multiplayer stage 2): its life is the room's life, and a game is something that happens in it.

A worker whose CONFIG has a `room` opens the room's endpoint itself (`lan_transport`) and holds it until the converter
says `close_room` or goes away. There is no game in CONFIG: a host's converter sends a `launch` call (the game, resolved
from its own library, and the settings of the match); a guest's worker receives the host's LAUNCH over the room, checks
it with `launch.launch_settings`, **asks its converter** (a `launch_request` event) which executable is that game on this PC,
and gets a `launch` call back. No path, no file name and no command line ever crosses the network.

    CONFIG  {"room": {"role": "host", "address", "port", "secret": hex, "capacity", "name", "log"},
             "tests": bool, "test_settings": {...}}                       the secret is here and nowhere else
            {"room": {"role": "guest", "invitation": "rr1:lan:...", "name", "version": [a, b, c]}, ...}
    CALL    {"call": "launch", "game": {exe, cwd, env, stdout, stderr}, "identity": {machine, stamp, rom},
             "settings": {delay, digest_every, redundancy, options, tier, rollback, ...test hooks when tests}}   host
            {"call": "launch", "match_id": n, "game": {...} [, "test_settings": {...}]}                 guest
            {"call": "launch_refused", "match_id": n, "status": 1 | 2 | 3}                              guest
            {"call": "kick", "guest": n}   {"call": "close_room"}   stop, resume, close_game_pipe (tests)
    CALL    the lobby (`lobby.py`, `lobby_check.py`; the fields are in LOBBY.md):
            {"call": "lobby_chat", "text": s}                                                 host, guest
            {"call": "lobby_select", "game": {lobby.game_dict fields} | null}                 host: the pick
            {"call": "lobby_move", "guest": n, "seat": n}                                     host
            {"call": "lobby_sharing", "mode": "per_player" | "everyone" | "turns"}            host: the input mode (room CONFIG may say it too)
            {"call": "lobby_gun_mode", "mode": "turns" | "gun_and_pad" | "two_guns"}         host: how the picked gun game plays
            {"call": "pass_token", "to": n | absent}     {"call": "share_mode", "mode": 1 | 2}      a match: the turn, the mode
            {"call": "lobby_launch", "game": {exe, cwd, ...}, "settings": {...}, "need_ready": bool}   host
            {"call": "lobby_ready", "ready": bool}                                            guest
            {"call": "lobby_answer", "selection": n, "status": n, "reasons": n, "version": [a, b, c]}  guest: its library's word
            a match that runs takes a member (lobby 7, session ABI 11; LOBBY.md):
            {"call": "lobby_let_in", "guest": n}      host: the member takes the lowest vacant seat (a spectator too: invited)
            {"call": "lobby_watch", "guest": n}       host: the member watches (the next free id above the seats)
            {"call": "lobby_ask", "want": "play" | "watch" | "none"}                          guest: shown to the host only
            the online list (M2, lan_online): {"call": "online_probes", "on": bool}  {"call": "online_max_ping", "ms": n | null}
            {"call": "lobby_watch_only", "guest": n, "on": bool}      host: a member admitted to watch, or invited to play
            {"call": "online_admit", "pass": hex, "pseudonym", "role": "play"|"watch", "tag", "auto": bool}   host: an accepted ask's
                pass (lan_online.admit); a guest's room may carry "pass": hex (the HELLO shows it)
            a host's launch call may say "keep_open": true (seats kept open, only on a proven machine: late_join.offers_late_join)
    EVENT   late_join {guest, seat, what: exported | joined | watching | dropped | left | refused, reason}, lobby_ask
    EVENT   ping_refused {guest, name, ping, max} (host: a member above the room's max ping); host_gone may carry "ping"
    EVENT   listed {guest, tag, watch} (host: a member let in by an online ask's pass: its account's tag, to block it)
    EVENT   room_open, joined_room, joined, left, host_starting, launching, launch_request, launch_failed, launch_error,
            launch_refused, slow_link, seat_dropped, host_gone, match_over, room_error (the room ended), room_trouble (one event or
            call failed, the room goes on), room_closed, and the lobby's
            (`lobby.EVENTS`): lobby_roster, lobby_selection, lobby_check_request, lobby_check, lobby_chat, lobby_notice,
            lobby_launch, lobby_back, lobby_error

The tier (`tier`: "auto" the default, "delay" or "rollback"; `rollback`: the prediction cap, 1 to 8, default 8) is the host's
decision and rides the LAUNCH as one byte. Unless it is "delay", the host starts its own game before it sends the LAUNCH and
decides from that game's HELLO and its machine's profile (`rollback.choose_tier`): the games of a match are the same build (the
launch names the stamp and the guests answered "same"), so their HELLOs say the same; a guest whose game does not (`Settings.rollback_required`) refuses the
match with a reason. The game switch is a new launch, decided again for the game it names.

The converter's EVENT stream is data for its window: the names in it were cleaned by the host (`control.display_name`),
the machine id is a short plain word, the digests are hex. Nothing in it is ever run, opened or used as a path.
Test hooks (`local_source`, `words_filter`, `clock_ppm`, `keep_history`, `last_frame`, ...) are taken from
`test_settings` / the launch call only when CONFIG says `"tests": true`, and can never come from the network.
"""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
import queue
import threading

from . import control, gun_modes, internet_key, invitation, scripted_inputs, seat_map
from . import session_pipe as pipe
from . import worker_channel as channel
from .lan_transport import RoomError, RoomGuest, RoomHost
from .launch import Refusal, game_arguments, launch_settings, merge_options
from .session_pipe import HOST_ENV, LINK_ENV
from .lobby import game_from_dict
from .lockstep import LockstepDriver, Settings
from . import late_join
from .lag_link import LagLink
from .rollback import DEFAULT_PREDICTION, TIER_AUTO, TIER_DELAY, check_tier, choose_tier, driver_for
from .room_log import RoomLog
from .session_game import SessionGame
from .worker import result_message

STATUS_EVERY = 0.1
END_WAIT = 20.0
HELLO_WAIT = 45.0                # seconds the host waits for its own game's HELLO before it launches (a game that starts slowly; a gun game that
                                 # sets its guns first, once: 2,755 frames of Alien3, 8 s on a busy PC, more on an old one)
SLOW_START = 'the host game did not start in time: start it once alone, then launch again'
SLOW_LINK = 8                    # a measured delay above this on a local room is applied with a lobby line (decision of 17 Nov)
TEST_FIELDS = ('local_source', 'words_filter', 'clock_ppm', 'keep_history', 'last_frame', 'waiting_after', 'drop_after',
               'packet_rate', 'probe_seconds', 'pace', 'desync_confirm')


def test_settings(settings: Settings, values: dict, tests: bool) -> Settings:
    """`settings` with the test hooks `values` names, taken only under `tests` (a worker not under test refuses them)."""
    if not values:
        return settings
    if not tests:
        raise ValueError('test settings without "tests": true')
    fields = {name: values[name] for name in values if name in TEST_FIELDS}
    if len(fields) != len(values):
        raise ValueError('a test setting this worker does not know')
    if 'local_source' in fields:
        fields['local_source'] = scripted_inputs.local_source(fields['local_source'])
    if 'words_filter' in fields:
        fields['words_filter'] = scripted_inputs.words_filter(fields['words_filter'])
    return dataclasses.replace(settings, **fields)


def _tier_name(rollback: int) -> str:
    return 'rollback' if rollback else 'delay'


class _Match:
    def __init__(self, match_id: int, driver: LockstepDriver, session: SessionGame, host: bool):
        self.match_id, self.driver, self.session, self.host = match_id, driver, session, host
        self.finished = threading.Event()
        self.cleared = threading.Event()      # set once the worker no longer holds this match (after `finished`)
        self.slow_told = False
        self.delay_logged = False
        self.report = None                    # the host's conversion report of this game, as its converter said


SAVE_NOT_WRITTEN = "[session] the host's save could not be written back"


def keeps_no_save(report) -> bool:
    """Whether a game's conversion report says that it keeps no save: the kit has one sentence for a save that could not be written and
    for a cartridge that has none (rrhk_session.inc), and the room log tells them apart."""
    from ..report_folders import read_report
    saves = (read_report(report) or {}).get('saves') if report else None
    return isinstance(saves, dict) and saves.get('supported') is False


UDP_QUIET = 10.0                    # a gate that waited this long without one datagram of a seat: its UDP does not pass


def udp_closed(driver, link) -> dict | None:
    """The match never started because the game's UDP port is closed: the room, the chat and the launch use TCP, the match UDP on
    the same number, and nothing ever came from {'names'} while the gate waited. None: the match ended for something else."""
    if driver.gate_seconds < UDP_QUIET or not hasattr(link, 'unheard'):
        return None
    names = link.unheard()
    return {'names': names, 'port': link.port()} if names else None


class RoomWorker:
    game: type[SessionGame] | None = None       # the class that starts a game here (`run_worker`); None: SessionGame
    opening: SessionGame | None = None          # the host's game between its start and its first words (`_decide_tier`)
    closing = False                             # the room is to close: no launch goes on (`_closes`)

    def __init__(self, config: dict, reader: channel.Reader, writer: channel.Writer, fd_in: int, game: type[SessionGame] | None = None):
        room = config['room']
        self.game = game
        self.config, self.reader, self.writer, self.fd_in = config, reader, writer, fd_in
        self.tests = config.get('tests') is True
        self.role = room['role']
        if self.role not in ('host', 'guest'):
            raise ValueError('a room is hosted or joined')
        self.room_config = room
        self.test_values = dict(config.get('test_settings') or {})
        self.lock = threading.RLock()
        self.room: RoomHost | RoomGuest | None = None
        self.match: _Match | None = None
        self.pending: dict | None = None        # a host's launch waiting for every guest, or a guest's waiting for its converter
        self.launched_with: dict | None = None  # the host: what the running match was launched with (a late member's LAUNCH_LATE)
        self.late: dict[int, dict] = {}         # the host: seat or spectator id -> the member being let in (guest, token, watch)
        self.late_lock = threading.Lock()       # `late` is changed by the converter's calls and by the driver's events
        self._last_launch: tuple | None = None  # the host's last launch call ('lobby' or 'launch', message): a relaunch repeats it
        self.inbox: queue.Queue = queue.Queue()
        self.calls: queue.Queue = queue.Queue()     # the converter's calls, in order; None: no more will come
        self.finished = threading.Event()       # the room is over: the converter said so, or went away
        self.exit_code = 0
        # The room log (host and guest) and, beside it, the games' own lines (game_logs: `datas/logs/games` in the product):
        # a game that closes by itself leaves its reason there, and the room log says how each match ended.
        log_path = Path(room['log']) if room.get('log') else None
        self.log = RoomLog(log_path)
        self.game_logs = log_path.parent / 'games' if log_path is not None else None

    # ---- what goes to the converter ----

    def emit(self, event: dict) -> None:
        self.writer.send(channel.EVENT, json.dumps(event).encode('utf-8'))

    def _room_event(self, event: dict) -> None:         # the room's thread: only a hand-over
        self.inbox.put(('event', event))

    def _room_launch(self, launch: control.Launch) -> None:
        self.inbox.put(('launch', launch))

    # ---- the room ----

    def open_room(self) -> bool:
        room = self.room_config
        try:
            if self.role == 'host':
                log = self.log
                host = RoomHost(room['address'], room.get('port', invitation.DEFAULT_PORT), bytes.fromhex(room['secret']),
                                room.get('capacity', 4), name=room.get('name', 'Host'), tests=self.tests, log=log,
                                on_event=self._room_event, seat_rate=room.get('seat_rate') if self.tests else None,
                                sharing=seat_map.BY_NAME.get(room.get('sharing', 'per_player'), -1),
                                internet=room.get('internet') is True, address6=room.get('address6'))
                port = host.open()
                self.room = host
                self.emit({'event': 'room_open', 'role': 'host', 'address': host.address, 'address6': host.address6, 'port': port,
                           'capacity': host.capacity})
            else:
                invited = internet_key.parse_any(room['invitation'], self.tests)
                named = room.get('late_join_machines') if self.tests else None       # tests only: their own proven list
                passcode = room.get('pass')
                passcode = bytes.fromhex(passcode) if isinstance(passcode, str) and len(passcode) == 2 * control.PASS_BYTES else b''
                guest = RoomGuest(invited, room.get('name', 'Guest'), tests=self.tests, version=tuple(room.get('version', (0, 0, 0))),
                                  on_event=self._room_event, on_launch=self._room_launch, passcode=passcode,
                                  late_proven=frozenset(named) if isinstance(named, list) else None,
                                  listed=bool(room.get('listed')))
                guest.connect()
                self.room = guest
        except (RoomError, invitation.InvitationError) as error:
            self.emit({'event': 'room_error', 'detail': error.reason,
                       'code': error.code if isinstance(error, RoomError) else 'bad_invitation'})
            return False
        except (KeyError, ValueError, TypeError):
            self.emit({'event': 'room_error', 'detail': 'the room settings are not what they should be', 'code': 'other'})
            return False
        return True

    def handle_inbox(self) -> None:
        """The thread that reacts to the room: slow things (a game starting) never run on the room's own thread."""
        while True:
            kind, item = self.inbox.get()
            if kind == 'stop':
                return
            try:
                if kind == 'event':
                    self._on_event(item)
                elif kind == 'join':
                    self._on_join(*item)
                elif isinstance(item, control.LaunchLate):
                    self._on_late(item)
                else:
                    self._on_launch(item)
            except Exception as error:      # said, never hidden; the room goes on (`room_error` ends it)
                self._trouble(error, f'{type(error).__name__} while handling the room')
                if kind == 'launch':        # the host does not wait for a game that will not start
                    launch = item.launch if isinstance(item, control.LaunchLate) else item
                    self.room.launched(launch.match_id, control.LAUNCHED_FAILED)

    def _trouble(self, error: Exception, detail: str) -> None:
        """A fault in one event or one call: logged, told in the events, and nothing else stops."""
        from ..game_logs import unexpected
        unexpected('room worker', error)
        self.emit({'event': 'room_trouble', 'detail': detail})

    def _chat_from_game(self, phrase: int, text: str) -> None:
        """A line the player typed in the game (the driver's thread): into the room's lobby, as one typed in the window."""
        room = self.room
        if room is not None:
            room.lobby_say(text, phrase)

    def _chat_to_game(self, event: dict) -> None:
        """The room's chat during a match reaches the game too: every line (this player's own included, in the host's order),
        and "too many lines" when this player's was refused."""
        with self.lock:
            match = self.match
        if match is None:
            return
        name = event.get('event')
        if name == 'lobby_chat':
            phrase = event.get('phrase') or 0
            if not isinstance(phrase, int) or not 0 <= phrase <= pipe.PHRASE_COUNT:
                phrase = 0                      # (the lobby never makes one: its text is then shown as it is)
            match.driver.chat_show(phrase, str(event.get('name', '?')), '' if phrase else str(event.get('ascii', '')))
        elif name == 'lobby_notice' and event.get('code') == 'chat_too_fast':
            match.driver.chat_slow()

    def _on_event(self, event: dict) -> None:
        self.emit(event)
        name = event.get('event')
        if name in ('lobby_chat', 'lobby_notice'):
            self._chat_to_game(event)
        if name == 'all_launched' and self.role == 'host':
            self._start_host_match()
        elif name == 'lobby_back' and self.role == 'guest':
            with self.lock:             # called off before this PC's converter answered: its game is not started
                if self.pending is not None and self.pending['match_id'] == event.get('match_id'):
                    self.pending = None
        elif name == 'late_refused' and self.role == 'host':
            with self.lock:
                match = self.match
            seat = event.get('seat')
            if match is not None and isinstance(seat, int):
                match.driver.cancel_join(seat, 'the member\'s game did not start')
        elif name in ('launch_failed',) and self.role == 'host':
            with self.lock:
                pending, self.pending = self.pending, None
            self._drop_game(pending.get('session') if pending else None)

    def _on_launch(self, launch: control.Launch) -> None:
        """A guest: the host's LAUNCH, checked; then the converter is asked which game that is on this PC."""
        message = {'seat': launch.seat, 'seats': launch.seats, 'names': list(launch.names), 'delay': launch.delay or None,
                   'digest_every': launch.digest_every, 'redundancy': launch.redundancy, 'options': launch.options,
                   'sharing': launch.sharing, 'rollback': launch.rollback}
        settings = launch_settings(message, guest=True, machine=launch.machine, rollback_max=control.MAX_ROLLBACK)
        if isinstance(settings, Refusal):
            self.room.launched(launch.match_id, control.LAUNCHED_FAILED)
            self.emit({'event': 'launch_refused', 'match_id': launch.match_id, 'detail': settings.reason})
            return
        save = self.room.take_save(launch.match_id)      # the host's save (None: its game has none): this match plays on it
        if save is not None:
            settings = dataclasses.replace(settings, save=save)
        if settings.rollback:       # the host decided from its game's HELLO: this game must keep snapshots too, or it refuses
            settings = dataclasses.replace(settings, rollback_required=True)
        with self.lock:
            last = self.match
        if last is not None:            # its link is closed (the room gives a LAUNCH only then): what is left of it goes now
            last.cleared.wait(END_WAIT)
        with self.lock:
            if self.match is not None or self.pending is not None:
                self.room.launched(launch.match_id, control.LAUNCHED_FAILED)
                return
            self.pending = {'match_id': launch.match_id, 'settings': settings, 'machine': launch.machine}
        self.emit({'event': 'launch_request', 'match_id': launch.match_id, 'machine': launch.machine,
                   'stamp': launch.stamp.hex(), 'rom': launch.rom_sha.hex(), 'seat': launch.seat, 'seats': launch.seats,
                   'names': list(settings.names), 'tier': _tier_name(settings.rollback), 'prediction': settings.rollback})

    # ---- a match ----

    def _game_config(self, call: dict) -> dict:
        game = call['game']
        if not isinstance(game, dict) or not isinstance(game.get('exe'), str):
            raise ValueError('the launch names no game')
        return game

    @staticmethod
    def _with_link(game: dict, machine: str | None, sharing, seats: int | None = None) -> dict:
        """The game of a link match is started knowing it (session_pipe.LINK_ENV: the consoles it may run; a guest knows the
        seats, the host the machine's link at most), for an engine that builds its consoles before HELLO."""
        if sharing != seat_map.LINK:
            return game
        count = seats or seat_map.link_seats(machine) or 2
        return {**game, 'env': {**(game.get('env') or {}), LINK_ENV: str(count)}}

    def _open_game(self, game: dict, arguments: tuple = ()) -> SessionGame:
        stdout = Path(game['stdout']) if game.get('stdout') else None
        stderr = Path(game['stderr']) if game.get('stderr') else None
        if stdout is None and stderr is None and self.game_logs is not None:
            from ..game_logs import new_game_log
            stdout = stderr = new_game_log(game['exe'], self.game_logs)      # one file for both (None: nowhere, as before)
        return (self.game or SessionGame)(Path(game['exe']), cwd=Path(game['cwd']) if game.get('cwd') else None, env=game.get('env'),
                                          stdout=stdout, stderr=stderr, arguments=arguments)

    def _log_end(self, match: _Match, result: dict) -> None:
        """« match 5 over: <outcome> (<detail>), exit <code> — <the game's own reason line> » in the room log, and the game's
        log cut to its last 64 KB: what a game that closed by itself said is kept, and the log stays small."""
        from ..game_logs import cut, reason_line
        path = getattr(match.session, 'log_path', None)
        line = reason_line(path)
        if line.endswith(SAVE_NOT_WRITTEN) and keeps_no_save(getattr(match, 'report', None)):
            line = '[session] this game keeps no save'
        if path is not None:
            cut(path)
        outcome = match.driver.outcome or 'ended'
        detail = match.driver.detail
        code = result.get('exit_code')
        text = outcome + (f' ({detail})' if detail else '') + f', exit {code if code is not None else "unknown"}'
        self.log.over(match.match_id, text + (f' - {line}' if line else ''))

    def _link(self):
        """The match's link; with the room command's `--lag-ms` (a test of a far player), what this PC sends is held that long."""
        link = self.room.link()
        lag, jitter = float(self.room_config.get('lag_ms') or 0), float(self.room_config.get('jitter_ms') or 0)
        return LagLink(link, lag, jitter) if lag or jitter else link

    def _run_match(self, match_id: int, game: dict, settings: Settings, link, host: bool,
                   session: SessionGame | None = None, arguments: tuple = ()) -> _Match:
        session = session or self._open_game(game, arguments)
        driver = driver_for(session, link, settings)
        driver.on_chat = self._chat_from_game
        match = _Match(match_id, driver, session, host)
        match.report = game.get('report')
        with self.lock:
            self.match = match
        driver.start()
        threading.Thread(target=self._report, args=(match,), name='netplay-room-status', daemon=True).start()
        threading.Thread(target=self._watch, args=(match,), name='netplay-room-match', daemon=True).start()
        return match

    def _report(self, match: _Match) -> None:
        last = None
        while not match.finished.wait(STATUS_EVERY):
            status = match.driver.snapshot()
            status['match_id'] = match.match_id
            if status != last:
                last = status
                self.writer.send(channel.STATUS, json.dumps(status).encode('utf-8'))
            delay = match.driver.delay
            if not match.delay_logged and match.driver.delay_note is not None:
                match.delay_logged = True       # what was measured, so that a report of a player answers by itself
                self.log.delay(match.match_id, match.driver.delay_note)
            if match.host and not match.slow_told and delay is not None and delay > SLOW_LINK and match.driver.settings.delay is None:
                match.slow_told = True        # applied automatically; the lobby says so (the owner's decision of 17 November)
                self.emit({'event': 'slow_link', 'match_id': match.match_id, 'delay': delay,
                           'detail': f'Slow link: delay of {delay} frames'})

    def _watch(self, match: _Match) -> None:
        match.driver.join()
        match.finished.set()
        result = match.driver.result()
        result['match_id'] = match.match_id
        self.writer.send(channel.RESULT, result_message(result))
        with self.lock:
            if self.match is match:
                self.match = None
        match.cleared.set()
        relaunch = match.host and match.driver.outcome == 'relaunch' and match.driver.relaunch_options is not None
        seated = self.room.seated_guests() if relaunch and self.room is not None else None     # before the room ends it
        if self.role == 'host' and self.room is not None:
            self.room.end_match(match.driver.outcome or 'ended')       # and every guest is back in the lobby
        quiet = udp_closed(match.driver, match.driver.link)
        if quiet is not None:
            match.driver.detail = (f'no game packet came from {" and ".join(quiet["names"])}: UDP port {quiet["port"]} is probably '
                                   f'closed (the room itself uses TCP); {match.driver.detail}')
        self._log_end(match, result)
        self.emit({**({'udp_closed': quiet} if quiet else {}), 'event': 'match_over', 'match_id': match.match_id, 'outcome': match.driver.outcome,
                   'detail': match.driver.detail, 'counters': self.room.counters if self.room is not None else {}})
        if relaunch:
            self._relaunch(match.driver.relaunch_options, seated)

    def _relaunch(self, options: str, seated: tuple | None = None) -> None:
        """The host changed a run-changing option in the match (session ABI 9), or restarted after a late join: the same
        launch again at once, for the guests seated in the match that ended (the late players included: a member who only
        waited, or watched, is not seated by it and waits to be let in again), with the new options over the host game's own
        (no "ready" asked: they were playing)."""
        last = self._last_launch
        if last is None:
            return
        kind, message = last
        try:
            if kind == 'lobby':
                self._lobby_launch({**message, 'need_ready': False}, override=options, only=seated)
            else:
                self._host_launch(message, override=options)
        except Exception as error:
            self.emit({'event': 'launch_error', 'detail': f'the match could not start again: {type(error).__name__}'})

    def _start_host_match(self) -> None:
        with self.lock:
            pending, self.pending = self.pending, None
        if pending is None:
            return
        info = pending['info']
        try:
            vacant = pending.get('vacant', 0)
            machine = (pending.get('identity') or {}).get('machine')
            # every match of a machine that takes a member while it runs: spectators even with every seat taken (review S5)
            offered = late_join.offers_late_join(machine, info.sharing, self._proven())
            late = {'vacant': tuple(range(info.seats - vacant, info.seats)), 'late_join': True,
                    'restart_relaunches': machine in late_join.RESTART_FROM_BOOT} if offered else {}
            settings = test_settings(Settings(seat=0, seats=info.seats, names=tuple(info.names), **pending['net'], **late),
                                     pending['values'], self.tests)
            self.launched_with = {'info': info, 'identity': pending.get('identity'), 'save': pending.get('save'),
                                  'net': pending['net']}
            with self.late_lock:
                self.late = {}
            match = self._run_match(info.match_id, pending['game'], settings, self._link(), True, pending.get('session'))
            match.driver.on_join = lambda seat, what, data: self.inbox.put(('join', (seat, what, data)))
        except Exception as error:
            self._drop_game(pending.get('session'))
            self.room.abort('the host could not start its game')
            self.emit({'event': 'launch_error', 'match_id': info.match_id,
                       'detail': f'the game could not be started: {type(error).__name__}'})

    # ---- the converter's calls ----

    def call(self, message: dict) -> None:
        name = message.get('call')
        match = self.match
        if name == 'stop' and match is not None:
            match.driver.stop()
        elif name == 'resume' and match is not None:
            match.driver.resume()
        elif name == 'pass_token' and match is not None:
            to = message.get('to')
            match.driver.pass_token(to if isinstance(to, int) and not isinstance(to, bool) else None)
        elif name == 'share_mode' and match is not None:
            mode = message.get('mode')
            match.driver.set_sharing(mode if isinstance(mode, int) and not isinstance(mode, bool) else -1)
        elif name == 'close_game_pipe' and self.tests and match is not None:
            match.driver.close_game_pipe()
        elif name == 'launch':
            (self._host_launch if self.role == 'host' else self._guest_launch)(message)
        elif name == 'online_probes' and self.role == 'host':
            self.room.answer_probes(message.get('on') is True)
        elif name == 'online_max_ping' and self.role == 'host':
            self.room.set_max_ping(message.get('ms'))
        elif name == 'room_ipv6' and self.role == 'host':
            self.room.move_ipv6(message.get('address') or None)
        elif name == 'room_also' and self.role == 'host':
            try:
                self.room.listen_also(message.get('address'))
            except ValueError:                      # out of the ranges a room may be bound to (Radmin VPN's 26.x): the host is told
                self.emit({'event': 'room_also', 'address': message.get('address'), 'refused': True})
        elif name == 'online_block' and self.role == 'host':
            self.room.block(str(message.get('tag') or ''))
        elif name == 'online_admit' and self.role == 'host':
            passcode = message.get('pass')
            if isinstance(passcode, str) and len(passcode) == 2 * control.PASS_BYTES:
                self.room.admit(bytes.fromhex(passcode), str(message.get('pseudonym') or ''), message.get('role'),
                                str(message.get('tag') or ''), message.get('auto') is True)
        elif isinstance(name, str) and name.startswith('lobby_') and name not in ('lobby_let_in', 'lobby_watch', 'lobby_ask'):
            self._lobby_call(name, message)
        elif name in ('lobby_let_in', 'lobby_watch') and self.role == 'host':
            self._let_in(message, watch=name == 'lobby_watch')
        elif name == 'lobby_ask' and self.role == 'guest':
            want = {'play': control.ASK_PLAY, 'watch': control.ASK_WATCH, 'none': control.ASK_NONE}.get(message.get('want'))
            if want is None:
                self.emit({'event': 'lobby_error', 'call': name, 'detail': 'ask to play, to watch, or nothing'})
            else:
                self.room.lobby_ask(want)
        elif name == 'launch_refused' and self.role == 'guest':
            with self.lock:
                pending, self.pending = self.pending, None
            if pending is not None and pending['match_id'] == message.get('match_id'):
                status = message.get('status')
                self.room.launched(pending['match_id'], status if status in (1, 2, 3) else control.LAUNCHED_FAILED)
        elif name == 'kick' and self.role == 'host':
            self.room.kick(int(message.get('guest', 0)))
        elif name == 'close_room':
            self._closes()
            self.finished.set()

    def _host_launch(self, message: dict, override: str | None = None) -> None:
        self._last_launch = ('launch', dict(message))
        try:
            game = self._game_config(message)
            identity = message['identity']
            values = dict(message.get('settings') or {})
            net = {name: values.pop(name) for name in ('delay', 'digest_every', 'redundancy', 'options', 'sharing') if name in values}
            tier = {name: values.pop(name) for name in ('tier', 'rollback') if name in values}
            check = launch_settings({'seat': 1, 'seats': 2, 'names': ['a', 'b'], 'delay': net.get('delay'),
                                     'digest_every': net.get('digest_every', Settings.digest_every),
                                     'redundancy': net.get('redundancy', Settings.redundancy),
                                     'options': net.get('options', ''), 'sharing': net.get('sharing', seat_map.PER_PLAYER)},
                                    guest=True, machine=identity['machine'])
            if isinstance(check, Refusal):
                raise ValueError(check.reason)
        except (KeyError, ValueError, TypeError) as error:
            self.emit({'event': 'launch_error', 'detail': f'the launch is not what it should be ({type(error).__name__})'})
            return
        session = None
        game = self._with_link(game, identity.get('machine'), net.get('sharing'))
        try:
            session, rollback, host_options, save = self._decide_tier(game, tier, identity['machine'])
            options = merge_options(net.get('options', ''), host_options)
            if override and not isinstance(options, Refusal):
                options = merge_options(options, override)      # the host's change in the last match wins
            if isinstance(options, Refusal):
                raise RoomError(f'the host game\'s options: {options.reason}')
            net['options'] = options
            with self.lock:         # held until `pending` is set: a guest that answers at once finds it there
                self._still_open()  # `run` takes `pending` after `closing` is set: no game is left behind
                if self.match is not None or self.pending is not None:
                    raise RoomError('a match is already running')
                sharing = net.get('sharing', seat_map.PER_PLAYER)
                vacant = self._kept_open(message, identity['machine'], sharing, control.MAX_SEATS)
                info = self.room.launch(machine=identity['machine'], stamp=bytes.fromhex(identity['stamp']),
                                        rom_sha=bytes.fromhex(identity['rom']), delay=net.get('delay') or 0,
                                        digest_every=net.get('digest_every', Settings.digest_every),
                                        redundancy=net.get('redundancy', Settings.redundancy), options=net.get('options', ''),
                                        sharing=sharing, rollback=rollback, save=save, vacant=vacant)
                self.pending = {'info': info, 'game': game, 'values': values, 'session': session, 'save': save,
                                'vacant': info.vacant,
                                'identity': {'machine': identity['machine'], 'stamp': bytes.fromhex(identity['stamp']),
                                             'rom': bytes.fromhex(identity['rom'])},
                                'net': {**net, **self._tier_settings(rollback)}}
        except RoomError as error:
            self._drop_game(session)
            self.emit({'event': 'launch_error', 'detail': error.reason})
            return
        except (KeyError, ValueError, TypeError) as error:
            self._drop_game(session)
            self.emit({'event': 'launch_error', 'detail': f'the launch is not what it should be ({type(error).__name__})'})
            return
        self.emit({'event': 'launching', 'match_id': info.match_id, 'seats': info.seats, 'names': list(info.names),
                   'tier': _tier_name(rollback), 'prediction': rollback})

    # ---- the tier ----

    @staticmethod
    def _tier_settings(rollback: int) -> dict:
        return {'rollback': rollback, 'rollback_required': bool(rollback)}

    def _decide_tier(self, game: dict, asked: dict, machine: str | None) -> tuple[SessionGame, int, str, bytes | None]:
        """The host's tier for this launch: (its game, started and held; the tier byte; its run-changing options). The host's own
        game is started now to read its HELLO: `rollback.choose_tier` decides from it and from the profile of `machine` (unless the host
        asked for the delay tier), and its options are what every seat plays with (the LAUNCH carries them). The driver takes the
        game over at the start of the match. A `RoomError` says why the launch cannot be made."""
        mode, cap = asked.get('tier', TIER_AUTO), asked.get('rollback', DEFAULT_PREDICTION)
        bad = check_tier(mode, cap)
        if bad is not None:                 # refused before any game is started
            raise RoomError(bad.reason)
        try:
            session = self._open_game({**game, 'env': {**(game.get('env') or {}), HOST_ENV: '1'}})
        except OSError as error:            # a missing or unreadable executable: said, never a silent end of the room
            raise RoomError(f'the game could not be started ({error.strerror or type(error).__name__})') from None
        # Said before `closing` is read, as `_closes` sets `closing` before it reads `opening`: one of the two sees the other.
        self.opening = session
        try:
            session.hold()
            self._still_open()
            hello = session.wait_hello(HELLO_WAIT)
            self._still_open()
            save = None
            if hello is None:
                if not session.answered():      # nothing in all that time: launched without its save, every guest would be told their game differs
                    raise RoomError(SLOW_START)
                hello = session.wait_hello(0)   # it came as the wait ended; still None: a game that stopped, said by the launch as before
            if hello is not None and hello.save_size:      # the host's save, what every seat plays on (session ABI 8)
                save = session.wait_save(hello.save_size, HELLO_WAIT)
                self._still_open()
                if save is None:
                    raise RoomError('the host game did not give its save')
            if mode == TIER_DELAY:
                verdict = 0
            else:
                verdict = choose_tier(mode, [hello], cap, rolls=seat_map.rolls_back(machine))
                if isinstance(verdict, Refusal):
                    raise RoomError(verdict.reason)
        except BaseException:
            self._drop_game(session)
            raise
        finally:
            if self.opening is session:
                self.opening = None
        return session, verdict, hello.options if hello is not None else '', save

    def _drop_game(self, session: SessionGame | None) -> None:
        """A game started for a launch that did not happen: it is ended, and what it held here is given back on a thread of its own,
        which waits for it (this process may live long after the room: the Android app's)."""
        if session is None:
            return
        session.give_up()
        threading.Thread(target=session.finish, args=(5.0,), name='netplay-game-dropped', daemon=True).start()

    def _closes(self) -> None:
        """The room is to close: a game of the host's that is still starting is not waited for (it may take 45 s to answer)."""
        self.closing = True
        opening = self.opening
        if opening is not None:
            opening.give_up()

    def _still_open(self) -> None:
        if self.closing:
            raise RoomError('the room is closing')

    # ---- the lobby's calls ----

    def _lobby_call(self, name: str, message: dict) -> None:
        """The window's calls on the lobby. A call that is not what it should be is said (`lobby_error`) and changes nothing."""
        try:
            if name == 'lobby_chat':
                self.room.lobby_say(str(message.get('text', '')))
            elif self.role == 'host' and name == 'lobby_select':
                refusal = self.room.lobby_select(None if message.get('game') is None else game_from_dict(message['game']))
                if refusal is not None:
                    self.emit({'event': 'lobby_error', 'call': name, 'detail': refusal.reason})
            elif self.role == 'host' and name == 'lobby_sharing':
                refusal = self.room.lobby_sharing(seat_map.BY_NAME.get(message.get('mode'), -1))
                if refusal is not None:
                    self.emit({'event': 'lobby_error', 'call': name, 'detail': refusal.reason})
            elif self.role == 'host' and name == 'lobby_gun_mode':
                refusal = self.room.lobby_gun_mode(gun_modes.BY_NAME.get(message.get('mode'), -1))
                if refusal is not None:
                    self.emit({'event': 'lobby_error', 'call': name, 'detail': refusal.reason})
            elif self.role == 'host' and name == 'lobby_move':
                refusal = self.room.lobby_move(int(message['guest']), int(message['seat']))
                if refusal is not None:
                    self.emit({'event': 'lobby_error', 'call': name, 'detail': refusal.reason})
            elif self.role == 'host' and name == 'lobby_launch':
                self._lobby_launch(message)
            elif self.role == 'host' and name == 'lobby_watch_only':
                if not self.room.lobby_watch_only(int(message['guest']), message.get('on') is True):
                    self.emit({'event': 'lobby_error', 'call': name, 'detail': 'no such member'})
            elif self.role == 'guest' and name == 'lobby_ready':
                self.room.lobby_ready(bool(message.get('ready')))
            elif self.role == 'guest' and name == 'lobby_answer':
                run_options = message.get('run_options', '')
                self.room.lobby_answer(int(message['selection']), int(message['status']), int(message.get('reasons', 0)),
                                       tuple(int(number) for number in message.get('version', (0, 0, 0))),
                                       run_options if isinstance(run_options, str) else '')
            else:
                self.emit({'event': 'lobby_error', 'call': name, 'detail': 'a lobby call this seat does not take'})
        except (KeyError, ValueError, TypeError) as error:
            self.emit({'event': 'lobby_error', 'call': name, 'detail': f'the call is not what it should be ({type(error).__name__})'})

    def _lobby_launch(self, message: dict, override: str | None = None, only: tuple | None = None) -> None:
        """The host starts the match of its pick with the guests who have the game: the lobby says who and what the launch's
        options are (the host's pick pushes them; `settings` cannot)."""
        self._last_launch = ('lobby', dict(message))
        game = self._game_config(message)
        values = dict(message.get('settings') or {})
        if 'options' in values or 'sharing' in values:
            raise ValueError('the options of a lobby launch are the pick\'s')
        net = {name: values.pop(name) for name in ('delay', 'digest_every', 'redundancy') if name in values}
        tier = {name: values.pop(name) for name in ('tier', 'rollback') if name in values}
        check = launch_settings({'seat': 1, 'seats': 2, 'names': ['a', 'b'], 'delay': net.get('delay'),
                                 'digest_every': net.get('digest_every', Settings.digest_every),
                                 'redundancy': net.get('redundancy', Settings.redundancy), 'options': ''}, guest=True)
        if isinstance(check, Refusal):
            raise ValueError(check.reason)
        need_ready = bool(message.get('need_ready'))
        picked = self.room.lobby.game
        keep_open = bool(self._kept_open(message, picked.machine if picked is not None else None, self.room.lobby.sharing,
                                         self.room.lobby.seat_limit()))
        refusal = self.room.lobby_can_launch(need_ready, keep_open, only)  # before the host's game is started for nothing
        if refusal is not None:
            self.emit({'event': 'launch_error', 'detail': refusal.reason})
            return
        with self.lock:                 # a match running: refused before a second game window opens (checked again below)
            if self.match is not None or self.pending is not None:
                self.emit({'event': 'launch_error', 'detail': 'a match is already running'})
                return
        session = None
        picked = self.room.lobby.game
        game = self._with_link(game, picked.machine if picked is not None else None, self.room.lobby.sharing)
        self.emit({'event': 'host_starting'})       # its game may need seconds before it answers (its guns set, a slow PC): the window says so
        try:
            session, rollback, host_options, save = self._decide_tier(game, tier, picked.machine if picked is not None else None)
            with self.lock:             # held until `pending` is set: a guest that answers at once finds it there
                self._still_open()      # `run` takes `pending` after `closing` is set: no game is left behind
                if self.match is not None or self.pending is not None:
                    self._drop_game(session)
                    self.emit({'event': 'launch_error', 'detail': 'a match is already running'})
                    return
                options = merge_options(self.room.lobby.game.game_options if self.room.lobby.game is not None else '',
                                        host_options)
                if override and not isinstance(options, Refusal):
                    options = merge_options(options, override)      # the host's change in the last match wins
                if isinstance(options, Refusal):
                    raise RoomError(f'the host game\'s options: {options.reason}')
                machine = picked.machine if picked is not None else None
                limit = self.room.lobby.seat_limit()
                vacant = self._kept_open(message, machine, self.room.lobby.sharing, limit)
                info = self.room.lobby_launch(need_ready=need_ready, delay=net.get('delay') or 0,
                                              digest_every=net.get('digest_every', Settings.digest_every),
                                              redundancy=net.get('redundancy', Settings.redundancy), rollback=rollback,
                                              options=options, save=save, vacant=vacant, only=only)
                if isinstance(info, Refusal):
                    self._drop_game(session)
                    self.emit({'event': 'launch_error', 'detail': info.reason})
                    return
                self.pending = {'info': info, 'game': game, 'values': values, 'session': session, 'save': save,
                                'vacant': info.vacant,
                                'identity': {'machine': picked.machine, 'stamp': picked.digest(), 'rom': picked.rom}
                                if picked is not None else None,
                                'net': {**net, 'options': options, 'sharing': info.sharing, **self._tier_settings(rollback)}}
        except RoomError as error:
            self._drop_game(session)
            self.emit({'event': 'launch_error', 'detail': error.reason, **({'code': 'launch_slow'} if error.reason == SLOW_START else {})})
            return
        except BaseException as error:
            self._drop_game(session)
            # every way out ends « host_starting »: a fault said otherwise would leave the button waiting until the room is closed
            self.emit({'event': 'launch_error', 'detail': f'the launch stopped on a fault ({type(error).__name__})'})
            if not isinstance(error, Exception):
                raise
            from ..game_logs import swallowed
            swallowed('room launch', error)
            return
        self.emit({'event': 'launching', 'match_id': info.match_id, 'seats': info.seats, 'names': list(info.names),
                   'tier': _tier_name(rollback), 'prediction': rollback})

    # ---- a match that runs takes a member (lobby 7) ----

    def _kept_open(self, message: dict, machine: str | None, sharing, seats_max: int) -> int:
        """The seats the host keeps open at a launch: asked (`keep_open`), and only on a proven machine; the room fills them
        up to the game's seats. Tests may name their own proven machines (the room config's `late_join_machines`)."""
        if not message.get('keep_open'):
            return 0
        if not late_join.offers_late_join(machine, sharing, self._proven()):
            return 0
        return max(0, min(seats_max, control.MAX_SEATS) - 1)     # the room's launch keeps what the seated guests leave

    def _proven(self) -> frozenset | None:
        """Tests may name their own proven machines (the room config's `late_join_machines`); None: late_join's list."""
        named = self.room_config.get('late_join_machines') if self.tests else None
        return frozenset(named) if isinstance(named, list) else None

    def _let_in(self, message: dict, watch: bool) -> None:
        """The host lets a member of the room into the running match: the lowest vacant seat (or the next spectator id)."""
        with self.lock:
            match, launched = self.match, self.launched_with
        try:
            guest = int(message['guest'])
        except (KeyError, ValueError, TypeError):
            self.emit({'event': 'lobby_error', 'call': 'lobby_let_in', 'detail': 'which member?'})
            return
        if match is None or launched is None or not match.host:
            self.emit({'event': 'late_join', 'guest': guest, 'what': 'refused', 'reason': 'no match is running'})
            return
        why = self.room.may_let_in(guest)
        if why is not None:                     # before the host's game spends an export on it (review S2)
            self.emit({'event': 'late_join', 'guest': guest, 'what': 'refused', 'reason': why})
            return
        state = match.driver.snapshot()
        if state['paused']:                     # the driver would refuse it: nothing is retired or spent (review 2, NEW-1)
            self.emit({'event': 'late_join', 'guest': guest, 'what': 'refused', 'reason': 'the match is paused'})
            return
        token = int.from_bytes(os.urandom(8), 'little')
        with self.late_lock:
            busy = {int(seat) for seat in state['joining']} | set(self.late)
            seats = launched['info'].seats
            if watch:
                free = [ident for ident in range(seats, seats + late_join.MAX_WATCHERS)
                        if ident not in busy and ident not in state['watchers']]
            else:
                free = [seat for seat in state['vacant'] if seat not in busy]
            seat = free[0] if free else None
            retired = [] if watch or seat is None else [
                ident for ident, entry in self.late.items() if entry['guest'] == guest and entry['watch']]
            for ident in retired:
                del self.late[ident]
            if seat is not None:
                self.late[seat] = {'guest': guest, 'token': token, 'watch': watch}
        if seat is None:
            self.emit({'event': 'late_join', 'guest': guest, 'what': 'refused',
                       'reason': 'no spectator place is free' if watch else 'no seat is free'})
            return
        for ident in retired:
            # a spectator invited to play: its spectator id leaves the driver first (the same queue, in order) and the room
            # at once (review 2, NEW-1): if the seat is then refused, the member waits again, no ghost id is left watching
            match.driver.cancel_join(ident, 'invited to play')
            self.room.late_settled(guest, 'left', ident)
        (match.driver.let_watch if watch else match.driver.let_in)(seat, token)

    def _on_join(self, seat: int, what: str, data: dict) -> None:
        """The host's driver on a member being let in (its own thread hands it here): the image goes to the room, the outcome
        to the room's lobby and to the window."""
        with self.late_lock:
            entry = self.late.get(seat)
            if entry is not None and what in ('dropped', 'left', 'refused'):
                del self.late[seat]
        with self.lock:
            match, launched = self.match, self.launched_with
        if entry is None or match is None or launched is None:
            return
        guest = entry['guest']
        reason = data.get('reason', '')
        if what == 'exported':
            info, identity, net = launched['info'], launched['identity'] or {}, launched['net']
            launch = control.Launch(info.match_id, seat, info.seats, data.get('delay') or 0, net.get('digest_every', Settings.digest_every),
                                    net.get('redundancy', Settings.redundancy), identity.get('machine', ''),
                                    identity.get('stamp', bytes(32)), identity.get('rom', bytes(32)), tuple(info.names),
                                    net.get('options', ''), info.sharing, info.rollback)
            sharing, holder, previous = data['seat_state']
            late = control.LaunchLate(launch, data['frame'], data['token'], entry['watch'], (sharing, holder, tuple(previous)))
            try:
                refusal = self.room.let_in(guest, late, data['image'], launched.get('save'))
            except ValueError as error:
                refusal = Refusal(str(error))
            if refusal is not None:
                match.driver.cancel_join(seat, refusal.reason)
                reason = refusal.reason
        elif what in ('joined', 'watching'):
            self.room.late_settled(guest, what, seat)
        elif what in ('dropped', 'left'):
            self.room.late_settled(guest, what, seat)
        self.emit({'event': 'late_join', 'guest': guest, 'seat': seat, 'what': what, 'reason': reason})

    def _on_late(self, late: control.LaunchLate) -> None:
        """A guest let into a match that runs (or invited to play while watching): its settings from LAUNCH_LATE and the
        checked image, then its converter is asked which game that is, as for any launch."""
        launch = late.launch
        message = {'seat': 1 if late.watch else launch.seat, 'seats': launch.seats, 'names': list(launch.names),
                   'delay': launch.delay or None, 'digest_every': launch.digest_every, 'redundancy': launch.redundancy,
                   'options': launch.options, 'sharing': launch.sharing, 'rollback': launch.rollback}
        settings = launch_settings(message, guest=True, machine=launch.machine, rollback_max=control.MAX_ROLLBACK)
        image = self.room.take_state(launch.match_id)
        if isinstance(settings, Refusal) or image is None or not launch.delay:
            self.room.launched(launch.match_id, control.LAUNCHED_FAILED)
            self.emit({'event': 'launch_refused', 'match_id': launch.match_id,
                       'detail': settings.reason if isinstance(settings, Refusal) else 'the late launch is not complete'})
            return
        with self.lock:
            watching = self.match
        if watching is not None and watching.driver.watching and not late.watch:
            watching.driver.stop()                  # invited to play: the spectator's game makes way for the player's
            watching.cleared.wait(END_WAIT)         # not only finished: the worker must no longer hold it (review B2)
        settings = dataclasses.replace(settings, seat=launch.seat, delay=launch.delay, start_frame=late.start_frame, state=image,
                                       late_token=late.token, start_seat_state=late.seat_state, watch=late.watch,
                                       save=self.room.take_save(launch.match_id))
        with self.lock:
            if self.match is not None or self.pending is not None:
                self.room.launched(launch.match_id, control.LAUNCHED_FAILED)
                return
            self.pending = {'match_id': launch.match_id, 'settings': settings, 'machine': launch.machine}
        self.emit({'event': 'launch_request', 'match_id': launch.match_id, 'machine': launch.machine,
                   'stamp': launch.stamp.hex(), 'rom': launch.rom_sha.hex(), 'seat': launch.seat, 'seats': launch.seats,
                   'names': list(settings.names), 'tier': _tier_name(settings.rollback), 'prediction': settings.rollback,
                   'late': True, 'watch': late.watch})

    def _guest_launch(self, message: dict) -> None:
        with self.lock:
            pending = self.pending
            if pending is None or pending['match_id'] != message.get('match_id'):
                return
            self.pending = None
        try:
            game = self._game_config(message)
            settings = test_settings(pending['settings'], {**self.test_values, **(message.get('test_settings') or {})}, self.tests)
            arguments = game_arguments(pending.get('machine', ''), settings.options or '')    # the host's machine (Neo Geo)
            game = self._with_link(game, pending.get('machine'), settings.sharing, settings.seats)
            try:
                link = self._link()
            except RoomError:           # called off while the converter answered: the room said so (lobby_back)
                return
            self._run_match(pending['match_id'], game, settings, link, False, arguments=arguments)
        except Exception as error:
            self.room.launched(pending['match_id'], control.LAUNCHED_FAILED)
            self.emit({'event': 'launch_error', 'match_id': pending['match_id'],
                       'detail': f'the game could not be started: {type(error).__name__}'})
            return
        self.room.launched(pending['match_id'], control.LAUNCHED_READY)

    # ---- running ----

    def from_converter(self) -> None:
        """Reads the converter's messages. Its calls are answered in order on another thread (`answer_calls`), so that the word to close
        is heard while a launch waits for the host's game."""
        try:
            for kind, payload in self.reader.leftover:
                self._heard(kind, payload)
            while True:
                chunk = os.read(self.fd_in, 65536)
                if not chunk:
                    break
                for kind, payload in self.reader.feed(chunk):
                    self._heard(kind, payload)
        except Exception as error:      # a closed channel, a broken one, a message that is not JSON: the converter is gone
            from ..game_logs import swallowed
            swallowed('room worker', error)
        self._closes()
        self.calls.put(None)

    def _heard(self, kind: int, payload: bytes) -> None:
        if kind == channel.CALL:
            message = json.loads(payload.decode('utf-8'))
            if isinstance(message, dict) and message.get('call') == 'close_room':
                self._closes()
        self.calls.put((kind, payload))

    def answer_calls(self) -> None:
        try:
            while (heard := self.calls.get()) is not None:
                self._channel_message(*heard)
        finally:
            self.finished.set()

    def _channel_message(self, kind: int, payload: bytes) -> None:
        if kind == channel.CALL:
            message = json.loads(payload.decode('utf-8'))
            if isinstance(message, dict):
                try:
                    self.call(message)
                except Exception as error:      # a fault in this call, not the converter going away
                    self._trouble(error, f'{type(error).__name__} in the call {message.get("call")!r}')

    def run(self) -> int:
        if not self.open_room():
            return 2
        threading.Thread(target=self.handle_inbox, name='netplay-room-inbox', daemon=True).start()
        threading.Thread(target=self.answer_calls, name='netplay-room-calls', daemon=True).start()
        threading.Thread(target=self.from_converter, name='netplay-room-channel', daemon=True).start()
        self.finished.wait()
        match = self.match
        if match is not None:           # the converter is gone or the room was closed: this seat leaves, its game stops by itself
            match.driver.stop()
            if not match.finished.wait(END_WAIT):
                match.session.kill()
        with self.lock:
            pending, self.pending = self.pending, None
        self._drop_game(pending.get('session') if pending else None)         # a game started for a launch that never happened
        self.room.close()
        self.inbox.put(('stop', None))
        self.emit({'event': 'room_closed'})
        return self.exit_code


def run_room(config: dict, reader: channel.Reader, writer: channel.Writer, fd_in: int, game: type[SessionGame] | None = None) -> int:
    try:
        worker = RoomWorker(config, reader, writer, fd_in, game)
    except (KeyError, ValueError, TypeError):
        writer.send(channel.EVENT, json.dumps({'event': 'room_error', 'detail': 'the room settings are not what they should be'}).encode('utf-8'))
        return 2
    return worker.run()
