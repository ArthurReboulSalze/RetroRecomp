"""A match that runs takes a member of the room (lobby 7, session ABI 11): the part of the room's transport that carries it.

`RoomHost` and `RoomGuest` (`lan_transport`, the only module of the package that imports `socket`) take these mixins; nothing
here opens or names a socket. The driver decides (`late_join`); this carries:

* the host: `let_in` adds a member of the room to the running match under its seat or spectator id (its datagram keys are
  derived for this match and that id, as for any seat), then sends it, on the sealed control stream, the host's save,
  LAUNCH_LATE, STATE_HEAD and the image in STATE_DATA chunks. `late_settled` follows the driver's word (joined, watching,
  dropped, left) in the room and its lobby. A late member whose game does not start (LAUNCHED other than ready) is reported
  (`late_refused`) and never fails the match that runs;
* the guest: a LAUNCH_LATE is never taken in a room of the online list (`listed`: an accepted ask, not a room the player chose
  by itself), to play or to watch; elsewhere only for a machine THIS PC knows to load another process's state (its own
  late_join.PROVEN_MACHINES, never a link match: a hostile host does not run our window), only while the host's roster shows this
  member waiting, being let in or watching, and only for the pick it answered "same" to; an image larger than its own
  late_join.MAX_IMAGE is refused at STATE_HEAD, before one byte of it is kept; the image is taken whole, then checked (its size and SHA-256 against STATE_HEAD, the kit's
  header against LAUNCH_LATE: ABI, frame, token) before the caller hears of it. Anything else: LAUNCHED failed, no match.
"""
from __future__ import annotations

import hashlib

from . import control, datagram, handshake, late_join, seat_map, session_pipe as pipe
from .launch import Refusal

LATE_EVENTS = ('joined', 'watching', 'dropped', 'left')


class HostLate:
    """The host's side (a mixin of `lan_transport.RoomHost`)."""

    def seated_guests(self) -> tuple:
        """The guests who play in the match that runs (the late players included; the spectators and those waiting not)."""
        with self._lock:
            return self.lobby.seated()

    def may_let_in(self, guest_id: int) -> str | None:
        """Why this member cannot be let in (before the host's game spends an export on it), or None."""
        with self._lock:
            if self.lobby.role_of(guest_id) not in (control.ROLE_WAITING, control.ROLE_WATCHING):
                return 'that member is not waiting or watching'
            if not self.lobby.holds_the_game(guest_id):
                return 'that member does not hold the game, in the same version'
        return None

    def let_in(self, guest_id: int, late: control.LaunchLate, image: bytes, save: bytes | None = None) -> Refusal | None:
        """Sends a member of the room into the running match (its seat, or a spectator's id when `late.watch`) with the state
        `image` the host's game exported and the host's `save`. A `Refusal` says why not; nothing is sent then."""
        launch = late.launch
        with self._lock:
            match, now = self._match, self._clock()
            peer = next((item for item in self._peers if item.guest_id == guest_id and item.name is not None
                         and not item.closed and not item.closing), None)
            role = self.lobby.role_of(guest_id)
            if match is None or not match.ready or launch.match_id != match.match_id:
                return Refusal('no match is running')
            if peer is None or role not in (control.ROLE_WAITING, control.ROLE_WATCHING):
                return Refusal('that member is not waiting or watching')
            if not self.lobby.holds_the_game(guest_id):
                return Refusal('that member does not hold the game, in the same version')
            if launch.seat in match.seats and match.seats[launch.seat] is not peer:
                return Refusal('that seat is taken')
            if not 0 < len(image) <= control.MAX_STATE or (save is not None and len(save) > control.MAX_SAVE):
                return Refusal('the state is larger than a room carries')
            if peer.seat is not None:                   # a spectator invited to play: its watching ends here
                self._receiver.drop_seat(peer.seat)
                match.seats.pop(peer.seat, None)
                match.senders.pop(peer.seat, None)
            to_host, to_guest = handshake.udp_keys(peer.session.key, match.match_id, launch.seat)
            kwargs = {} if self._seat_rate is None else {'rate': self._seat_rate, 'burst': max(60.0, self._seat_rate / 4)}
            self._receiver.add_seat(launch.seat, peer.ip, to_host, now, **kwargs)
            match.seats[launch.seat] = peer
            match.senders[launch.seat] = datagram.Sender(to_guest, match.match_id, 0)
            peer.seat, peer.status = launch.seat, None
            data = save or b''
            with peer.lock:          # the save's and the image's frames may wait whole (each: head, tag, offset)
                peer.limit = (self.PENDING_LIMIT_BASE + len(data) + len(image)
                              + (len(data) // control.SAVE_CHUNK + len(image) // control.STATE_CHUNK + 4) * 64)
            peer.send(control.SaveHead(len(data), hashlib.sha256(data).digest()))
            for offset in range(0, len(data), control.SAVE_CHUNK):
                peer.send(control.SaveData(offset, data[offset:offset + control.SAVE_CHUNK]))
            peer.send(late)
            peer.send(control.StateHead(len(image), hashlib.sha256(image).digest()))
            for offset in range(0, len(image), control.STATE_CHUNK):
                peer.send(control.StateData(offset, image[offset:offset + control.STATE_CHUNK]))
            self.lobby.letting_in(guest_id)
            self.log.match(match.match_id, f'{peer.name} is let in ({"watching" if late.watch else "seat " + str(launch.seat + 1)})')
        self._flush()
        return None

    def late_settled(self, guest_id: int, what: str, seat: int | None = None) -> None:
        """The driver's word on a late member: 'joined' (it plays), 'watching', 'dropped' (its join did not end) or 'left' (a
        spectator gone). The last two take it out of the match; it waits in the room again. With `seat` (the id the driver's
        event names), a word about an id this member no longer holds is ignored: a spectator invited to play has a seat now,
        and its old spectator id's 'left' must not take that seat away."""
        if what not in LATE_EVENTS:
            raise ValueError('a late member\'s outcome the room does not know')
        with self._lock:
            match = self._match
            peer = next((item for item in self._peers if item.guest_id == guest_id), None)
            if seat is not None and (peer is None or peer.seat != seat):
                self._counters.count('late_stale')
                return
            if what == 'joined':
                self.lobby.late_joined(guest_id)
            elif what == 'watching':
                self.lobby.late_watching(guest_id)
            else:
                if match is not None and peer is not None and peer.seat is not None and match.seats.get(peer.seat) is peer:
                    self._receiver.drop_seat(peer.seat)
                    match.seats.pop(peer.seat, None)
                    match.senders.pop(peer.seat, None)
                    peer.seat, peer.status = None, None
                self.lobby.late_back(guest_id)
        self._flush()

    def _late_launched(self, peer, message: control.Launched) -> None:
        """A late member's answer to its LAUNCH_LATE: ready changes nothing here (the driver hears its game); anything else is
        reported and never ends the match that runs."""
        if peer.status is not None:
            self._counters.count('launched_ignored', peer.ip)
            return
        peer.status = message.status
        if message.status != control.LAUNCHED_READY:
            self._emit({'event': 'late_refused', 'guest': peer.guest_id, 'seat': peer.seat, 'status': message.status})


class GuestLate:
    """The guest's side (a mixin of `lan_transport.RoomGuest`)."""

    def _late_message(self, message, now: float) -> bool:
        """LAUNCH_LATE, STATE_HEAD, STATE_DATA; True when the message was one of them."""
        if isinstance(message, control.LaunchLate):
            self._late_launch(message)
        elif isinstance(message, control.StateHead):
            late = self._late
            if late is None or late.get('size') is not None:
                self._counters.count('state_ignored')
            elif late.get('swallow'):
                late.update(size=message.size, got=0)
            elif message.size > late_join.MAX_IMAGE:
                self._late_failed('the state is larger than this PC takes', swallow=message.size)
            else:
                late.update(size=message.size, sha256=message.sha256, data=bytearray())
        elif isinstance(message, control.StateData):
            late = self._late
            if late is not None and late.get('swallow') and late.get('size') is not None:
                late['got'] += len(message.data)            # the image of a launch this PC refused: read, never kept
                if late['got'] >= late['size']:
                    self._late = None
                return True
            if late is None or late.get('size') is None or message.offset != len(late['data']) \
                    or message.offset + len(message.data) > late['size']:
                self._late_failed('a state chunk out of order')
                return True
            late['data'] += message.data
            if len(late['data']) == late['size']:
                self._late_complete()
        else:
            return False
        return True

    def _late_announced(self, message) -> bool:
        """A STATE_DATA chunk within the image the host announced is not counted against the frame rate (an image is
        thousands of frames), as a SAVE_DATA within the announced save."""
        late = self._late
        if not isinstance(message, control.StateData) or late is None or late.get('size') is None:
            return False
        if late.get('swallow'):                         # a refused launch's image: within its announced size
            return late['got'] + len(message.data) <= late['size']
        return message.offset == len(late['data']) and message.offset + len(message.data) <= late['size']

    def _late_launch(self, late: control.LaunchLate) -> None:
        launch = late.launch
        stream = self._stream
        running = self._match
        seated = running is not None and running.launch.seat < running.launch.seats
        if (not self.lobby.may_be_let_in() or seated or self._late is not None or launch.match_id < self._last_match):
            self._counters.count('launch_ignored')
            if self._late is None:              # its image follows all the same: read, never kept, never counted (review 2, S2)
                self._late = {'swallow': True, 'size': None}
            return
        self._last_match = launch.match_id
        proven = self._late_proven if self._late_proven is not None else late_join.PROVEN_MACHINES
        status, code = self.lobby.launch_status(launch), 'launch_refused'
        detail = 'this PC does not hold the game the host picked, in the same version'
        # The gate on THIS side, before a byte of the image is kept: a native loader gets another PC's state only from a room the
        # player chose (never one of the online list), and only on a machine this PC knows to load another process's state.
        if self.listed:
            status, code = control.LAUNCHED_FAILED, 'late_listed'
            detail = 'a room of the online list: this PC takes no match in progress from it'
        elif launch.machine not in proven or launch.sharing == seat_map.LINK:
            status, code = control.LAUNCHED_FAILED, 'late_machine'
            detail = 'this machine does not take a player in a match that runs'
        save, self._save = self._save, None
        if status == control.LAUNCHED_READY and (save is None or len(save['data']) != save['size']
                                                  or hashlib.sha256(bytes(save['data'])).digest() != save['sha256']):
            status = control.LAUNCHED_FAILED
        if status != control.LAUNCHED_READY:
            stream.send(control.Launched(launch.match_id, status))
            self._emit({'event': 'launch_refused', 'match_id': launch.match_id, 'detail': detail, 'code': code})
            self._late = {'swallow': True, 'size': None}            # its image follows: read, never kept, never counted
            return
        self._late = {'late': late, 'save': bytes(save['data']) if save['size'] else None, 'size': None}

    def _late_failed(self, why: str, swallow: int = 0) -> None:
        """The late launch is refused: LAUNCHED failed; with `swallow`, the rest of its image (that many bytes) is read and
        dropped, never kept and never counted against the frame rate."""
        late = self._late
        self._late = {'swallow': True, 'size': swallow, 'got': 0} if swallow else None
        self._counters.count('late_failed')
        launched = late.get('late') if late is not None else None
        if launched is not None and self._stream is not None and not self._stream.closed:
            self._stream.send(control.Launched(launched.launch.match_id, control.LAUNCHED_FAILED))
        self._emit({'event': 'launch_refused', 'match_id': launched.launch.match_id if launched else 0, 'detail': why})

    def _late_reset(self) -> None:
        """BACK: whatever late launch was under way is over (a stale one would refuse every later LAUNCH_LATE)."""
        self._late = None

    def _late_complete(self) -> None:
        late = self._late
        image = bytes(late['data'])
        launch_late = late['late']
        launch = launch_late.launch
        header = pipe.state_header(image)
        if hashlib.sha256(image).digest() != late['sha256']:
            self._late_failed('the state image is not the one the host announced')
            return
        if (header is None or header['abi'] != pipe.ABI or header['frame'] != launch_late.start_frame
                or header['token'] != launch_late.token):
            self._late_failed('the state image does not match its launch')
            return
        self._late = None
        to_host, to_guest = handshake.udp_keys(self._session.key, launch.match_id, launch.seat)
        receiver = datagram.GuestReceiver(self._counters, self._host, launch.match_id, launch.seat, to_guest, launch.seats,
                                          self._clock())
        self._match = self._match_class(launch, receiver, datagram.Sender(to_host, launch.match_id, launch.seat))
        self._saves = {launch.match_id: late['save']}
        self._states = {launch.match_id: image}
        if self._on_launch is not None:
            self._outbox.append(('launch', launch_late))

    def take_state(self, match_id: int) -> bytes | None:
        """The state image of a LAUNCH_LATE (checked), given once."""
        with self._lock:
            return self._states.pop(match_id, None)

    def lobby_ask(self, want: int) -> None:
        """Waiting during a match: ask the host to play (`control.ASK_PLAY`) or to watch; `ASK_NONE` withdraws."""
        with self._lock:
            self._act(self.lobby.ask(want, self._clock()))
        self._flush()
