"""A room published on the online list (M2): the part of the host's transport that the list adds. The lead's yes of 7 December
2026, with his conditions (.build/next-version/M2-contract.md §12). A mixin of `lan_transport.RoomHost`; nothing here opens or
names a socket.

* The ping probe of a Public room (`ping_probe`): while the converter says the room is published Public (`answer_probes`),
  a well-formed PROBE on the room's UDP port gets its 13-byte ECHO, at most `ping_probe.RATE` a second in all. Otherwise a
  probe is dropped and counted, like any stranger's datagram.
* Members let in from the list (`admit`, review B4 of 7 Dec 2026): each accepted ask gets its own pass, sealed with the
  room's key for that asker alone (internet_key.online_payload). The member shows it in its HELLO; the room then names it
  by the pseudonym of the account that asked, whatever name it typed, and a pass given to WATCH makes it watch only. A pass
  is used once. Once the room has let anyone in to watch without the host's click (an automatic Public answer, `auto`), the
  room's key is no longer only in the hands the host chose: from then on a member with no pass of a player's also watches
  only. A member who watches only is seated by the host's explicit invite alone (`lobby_watch_only` off, or « let in »
  during a match), never by its own name or the host's next launch.
* Members admitted to watch (`lobby_watch_only`): the lobby never seats them and ignores their « Ready » until the host
  invites them; the roster shows them watching.
* Kicked and blocked members (`kick`, `block`): their address is refused for the room's life, in words (REJECT_KICKED).
* The max ping at entry: with `set_max_ping(ms)`, each member that joins is measured on the lobby's own PINGs (the host sends
  one every two seconds, the member answers PONG: only the answer to one of them counts, once). After `PING_SAMPLES` answers, a median above the room's max gets a
  REJECT_PING carrying the figure, and the member leaves the room; the player is told the number. A member is measured
  once, at entry; a member already in the room when the max is set is not.
"""
from __future__ import annotations

import statistics

from . import control, ping_probe

PING_SAMPLES = 3
PASSES_KEPT = 32                    # passes not used yet (the room's own cap of 10 pending asks, many times over)
BARRED_KEPT = 256
PASS_LIFE = 900.0                   # seconds: an ask lives 60 s (240 at « slower »); the pass outlives it, then goes
PINGS_AWAITED = 8
MAX_RTT_MS = 10000                  # a PONG later than this is not one of ours (or a broken one): not a sample
MAX_PINGS = (10, 1000)              # the online list's ping_max_ms (online_list.PING_MS)


class HostOnline:
    """The host's side (a mixin of `lan_transport.RoomHost`)."""

    _probes = None
    max_ping_ms = None
    _max_ping_since = 0.0
    _passes = None                  # pass -> (pseudonym, role, tag, when)
    _barred: dict = {}              # addresses of kicked and blocked members: refused while the room is open (insertion order)
    _tags: dict = {}                # an online ask's tag -> the address its member came from
    guarded = False                 # a watch ask was answered without the host's click: no pass, no seat

    def admit(self, passcode: bytes, name: str, role: str, tag: str, auto: bool = False) -> bool:
        """The converter accepted an online ask: `passcode` (internet_key.PASS_BYTES) lets ONE member in as `name` (the
        asking account's pseudonym), to play or to watch (`role`). `auto`: the answer was given without the host's click."""
        if not isinstance(passcode, bytes) or len(passcode) != control.PASS_BYTES or role not in ('play', 'watch'):
            return False
        with self._lock:
            now = self._clock()
            passes = self._passes = {key: value for key, value in (self._passes or {}).items()
                                     if now - value[3] < PASS_LIFE}
            while len(passes) >= PASSES_KEPT:
                del passes[next(iter(passes))]
            passes[bytes(passcode)] = (control.display_name(name, '?'), role, tag if isinstance(tag, str) else '', now)
            if auto:
                self.guarded = True
        return True

    def _bar(self, address: str) -> None:
        self._barred = dict(list({**self._barred, address: True}.items())[-BARRED_KEPT:])

    def block(self, tag: str) -> None:
        """The host blocked an account of the online list: out of the room with its passes, and its address with it, for as long
        as the room is open (the site refuses its next asks)."""
        with self._lock:
            self._passes = {key: value for key, value in (self._passes or {}).items() if value[2] != tag}
            if tag in self._tags:
                self._bar(self._tags[tag])
            found = [peer.guest_id for peer in self._peers if getattr(peer, 'tag', None) == tag and not peer.closing]
            for guest in found:
                self.kick(guest)
        self._flush()

    def _let_in_by(self, passcode: bytes):
        """(name, watch only, tag) for a HELLO's pass: the ask's pseudonym and role when the pass is one of ours (it is then
        used up), else (None, the room's guard, None)."""
        with self._lock:
            entry = (self._passes or {}).pop(bytes(passcode), None) if passcode else None
            if entry is None or self._clock() - entry[3] >= PASS_LIFE:
                return None, self.guarded, None
        name, role, tag, _when = entry
        return name, role == 'watch', tag or None

    def answer_probes(self, on: bool) -> None:
        """The converter published the room Public (on) or stopped (off)."""
        with self._lock:
            self._probes = ping_probe.Responder(self._clock()) if on else None

    def set_max_ping(self, ms) -> None:
        """The room's max ping for members who join from now on; None for none."""
        valid = isinstance(ms, int) and not isinstance(ms, bool) and MAX_PINGS[0] <= ms <= MAX_PINGS[1]
        with self._lock:
            self.max_ping_ms = ms if valid else None
            self._max_ping_since = self._clock()

    def lobby_watch_only(self, guest: int, on: bool) -> bool:
        """A member admitted to watch from the online list (on), or invited to play (off): the lobby's rule
        (`lobby.HostLobby.set_watch_only`), host side only."""
        with self._lock:
            done = self.lobby.set_watch_only(guest, on)
        self._flush()
        return done

    def _probe(self, data: bytes, source, now: float) -> None:
        """A datagram that looks like a probe (`ping_probe.looks_like_probe`): its echo, or a silent drop."""
        probes = self._probes
        echo = probes.answer(data, now) if probes is not None else None
        if echo is None:
            self._counters.count('probe_dropped')
            return
        self._send_echo(echo, source)          # the transport sends it (lan_transport: the one module with sockets)

    @staticmethod
    def _pinged(peer, time_ms: int) -> None:
        """A PING goes to that member: its answer is awaited."""
        peer.pings = [*getattr(peer, 'pings', ()), time_ms][-PINGS_AWAITED:]

    def _pong(self, peer, message: control.Pong, now: float) -> None:
        """A member's PONG: one sample of its link while it is measured at entry."""
        limit = self.max_ping_ms
        if limit is None or getattr(peer, 'ping_done', False) or peer.closing or peer.joined_at < self._max_ping_since:
            return
        asked = getattr(peer, 'pings', ())
        if message.time_ms not in asked:            # a time of its own, or an answer already counted (as lockstep._pong)
            self._counters.count('pong_refused', peer.ip)
            return
        asked.remove(message.time_ms)
        rtt = (int(now * 1000) - message.time_ms) & 0xffffffff
        if rtt > MAX_RTT_MS:
            return
        samples = peer.__dict__.setdefault('ping_samples', [])
        samples.append(rtt)
        if len(samples) < PING_SAMPLES:
            return
        peer.ping_done = True
        figure = int(statistics.median(samples))
        if figure <= limit:
            return
        peer.send(control.Reject(control.REJECT_PING, figure))
        peer.closing, peer.closing_since = True, self._clock()
        self.log.note(f'{peer.ip} was turned away: its link ({figure} ms) is above the room\'s max ping ({limit} ms)')
        self._emit({'event': 'ping_refused', 'guest': peer.guest_id, 'name': peer.name, 'ping': figure, 'max': limit})
