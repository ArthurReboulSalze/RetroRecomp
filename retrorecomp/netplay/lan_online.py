"""A room published on the online list (M2): the part of the host's transport that the list adds. The lead's yes of 7 December
2026, with his conditions (.build/next-version/M2-contract.md §12). A mixin of `lan_transport.RoomHost`; nothing here opens or
names a socket.

* The ping probe of a Public room (`ping_probe`): while the converter says the room is published Public (`answer_probes`),
  a well-formed PROBE on the room's UDP port gets its 13-byte ECHO, at most `ping_probe.RATE` a second in all. Otherwise a
  probe is dropped and counted, like any stranger's datagram.
* Members admitted to watch (`lobby_watch_only`): the lobby never seats them and ignores their « Ready » until the host
  invites them; the roster shows them watching. The host's side only: no message changes.
* The max ping at entry: with `set_max_ping(ms)`, each member that joins is measured on the lobby's own PINGs (the host sends
  one every two seconds, the member answers PONG). After `PING_SAMPLES` answers, a median above the room's max gets a
  REJECT_PING carrying the figure, and the member leaves the room; the player is told the number. A member is measured
  once, at entry; a member already in the room when the max is set is not.
"""
from __future__ import annotations

import statistics

from . import control, ping_probe

PING_SAMPLES = 3
MAX_RTT_MS = 10000                  # a PONG later than this is not one of ours (or a broken one): not a sample
MAX_PINGS = (10, 1000)              # the online list's ping_max_ms (online_list.PING_MS)


class HostOnline:
    """The host's side (a mixin of `lan_transport.RoomHost`)."""

    _probes = None
    max_ping_ms = None
    _max_ping_since = 0.0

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
        try:
            self._udp.sendto(echo, source)
        except OSError:
            self._counters.count('send_error')

    def _pong(self, peer, message: control.Pong, now: float) -> None:
        """A member's PONG: one sample of its link while it is measured at entry."""
        limit = self.max_ping_ms
        if limit is None or getattr(peer, 'ping_done', False) or peer.closing or peer.joined_at < self._max_ping_since:
            return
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
