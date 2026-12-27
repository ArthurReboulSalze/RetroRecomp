"""The room's limits, as pure objects on a clock the caller gives (no socket, no thread, no real time).

`SECURITY_REVIEW.md` section 2.7 holds the numbers; they are constants here, one place, each with the test that
holds it. Everything is bounded in memory: a table never has more entries than a room can have (a few addresses),
and an entry that expired is dropped.
"""
from __future__ import annotations

import collections

# what a stranger on the network may cost before it has proven anything
UNAUTHENTICATED_PER_ADDRESS = 2
UNAUTHENTICATED_IN_ROOM = 8
HANDSHAKE_SECONDS = 5.0
INTERNET_HANDSHAKE_SECONDS = 10.0  # an Internet room: round trips of a far player (INTERNET_PLAN.md 3)
# The whole room (INTERNET_PLAN.md 3, Arthur's go of 19 November 2026): past this many failed handshakes in the window, from
# any addresses, a new handshake starts at most every ROOM_SLOW_SECONDS until the window is quiet again. Joined guests are never
# touched, so a stranger who sprays wrong keys cannot lock the players out; with 128-bit secrets this guards the host's CPU and
# the room's calm, not the secret.
ROOM_FAILURES = 30
ROOM_FAILURE_WINDOW = 600.0
ROOM_SLOW_SECONDS = 10.0
FAILURES_PER_MINUTE = 3
REFUSED_SECONDS = 300.0
FAILURE_WINDOW = 60.0
TABLE_LIMIT = 256                  # addresses remembered at once (a flood from many sources cannot grow the table)
JOINS_PER_MINUTE = 6               # authenticated joins from one address (a guest that joins and leaves in a loop is refused)
JOIN_WINDOW = 60.0
# datagrams, before and after the tag check. The two buckets BEFORE the tag are CPU guards only: they are set well above
# what honest seats send (about 170 a second each) so that a spoofer, who can copy a seat's address and the public
# fields of the head, cannot empty them with a trickle and starve a real seat (transport review L1); a flood above them
# costs the host what the `recvfrom` cost already. The seat's own bucket, after the tag, is the real limit.
ADDRESS_RATE, ADDRESS_BURST = 20000.0, 2000.0
TOTAL_RATE, TOTAL_BURST = 40000.0, 4000.0
SEAT_RATE, SEAT_BURST = 240.0, 60.0
# A datagram from an address no seat is known at (a guest with two lines, an operator's NAT): its tag is checked too, the seat
# being the key and never an address, but from a small share of its own, per source and for all of them together, so that the
# seats' buckets above are never touched. One datagram that verifies makes the address the seat's own.
STRANGER_RATE, STRANGER_BURST = 40.0, 40
STRANGERS_RATE, STRANGERS_BURST = 1000.0, 400
SEAT_OVER_SECONDS = 5.0            # above the seat's limit for this long, running: the seat is dropped
SEAT_QUIET_SECONDS = 1.0           # a gap this long without an excess ends the streak
# control frames
FRAME_RATE, FRAME_BURST = 20.0, 40.0


def source_of(address: str) -> str:
    """What the limits, the refusals and the bans count an address by: an IPv4 address itself, the /64 of an IPv6 one (a subscriber
    owns at least that: 2^64 addresses to come back from), spelled 'a:b:c:d::/64'. One who owns more networks meets the room's own
    slowdown. Text work only (about a microsecond): it is asked of every datagram that passed the size and head checks."""
    if ':' not in address:
        return address
    head, middle, tail = address.split('%', 1)[0].lower().partition('::')
    left, right = head.split(':') if head else [], tail.split(':') if tail else []
    groups = left + ['0'] * (8 - len(left) - len(right)) + right if middle else left
    if len(groups) != 8 or any(len(group) > 4 for group in groups):
        return address                              # not an IPv6 address of the kind a socket gives (no IPv4 inside): itself
    return ':'.join(group.lstrip('0') or '0' for group in groups[:4]) + '::/64'


class TokenBucket:
    """A rate limit: `rate` a second, `burst` at once; the clock is the caller's."""

    def __init__(self, rate: float, burst: float, now: float):
        self.rate, self.burst, self.tokens, self.at = rate, burst, float(burst), now

    def take(self, now: float) -> bool:
        self.tokens = min(self.burst, self.tokens + max(0.0, now - self.at) * self.rate)
        self.at = now
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False


class SeatLimit:
    """A seat's datagram bucket after the tag check, and the streak of excess that ends the seat (`over`)."""

    def __init__(self, now: float, rate: float = SEAT_RATE, burst: float = SEAT_BURST):
        self.bucket = TokenBucket(rate, burst, now)
        self.over_since: float | None = None
        self.last_excess = 0.0

    def take(self, now: float) -> bool:
        if self.bucket.take(now):
            return True
        if self.over_since is None or now - self.last_excess > SEAT_QUIET_SECONDS:
            self.over_since = now
        self.last_excess = now
        return False

    def over(self, now: float) -> bool:
        """The seat has been above its limit for `SEAT_OVER_SECONDS`, running."""
        return (self.over_since is not None and now - self.last_excess <= SEAT_QUIET_SECONDS
                and now - self.over_since >= SEAT_OVER_SECONDS)


class Strangers:
    """The tag checks the addresses no seat is known at may cost: a bucket per source (a bounded table) and one for all."""

    def __init__(self, now: float):
        self._all = TokenBucket(STRANGERS_RATE, STRANGERS_BURST, now)
        self._sources: dict[str, TokenBucket] = {}

    def __len__(self) -> int:
        return len(self._sources)

    def take(self, address: str, now: float) -> bool:
        bucket = self._sources.get(address)
        if bucket is None:
            while len(self._sources) >= TABLE_LIMIT:            # a flood of sources: the oldest are forgotten
                del self._sources[next(iter(self._sources))]
            bucket = self._sources[address] = TokenBucket(STRANGER_RATE, STRANGER_BURST, now)
        return bucket.take(now) and self._all.take(now)


class Admission:
    """Who may open a connection and how often one may fail: two unauthenticated connections per source address, eight
    in the room, three failed handshakes a minute and then five minutes of refusal for that address."""

    def __init__(self):
        self._open: dict[str, int] = {}
        self._failures: dict[str, list] = {}        # address -> failure times within the window
        self._joins: dict[str, list] = {}           # address -> times of its authenticated joins within the window
        self._refused_until: dict[str, float] = {}
        self._room_failures: collections.deque = collections.deque(maxlen=ROOM_FAILURES + 1)
        self._last_slow_accept = -ROOM_SLOW_SECONDS

    def refused(self, address: str, now: float) -> bool:
        until = self._refused_until.get(address)
        if until is None:
            return False
        if now >= until:
            del self._refused_until[address]
            return False
        return True

    def room_slowed(self, now: float) -> bool:
        """Whether the room takes new handshakes slowly: more than ROOM_FAILURES failed in the last ROOM_FAILURE_WINDOW."""
        while self._room_failures and now - self._room_failures[0] >= ROOM_FAILURE_WINDOW:
            self._room_failures.popleft()
        return len(self._room_failures) > ROOM_FAILURES

    def may_accept(self, address: str, now: float) -> bool:
        if not (not self.refused(address, now) and self._open.get(address, 0) < UNAUTHENTICATED_PER_ADDRESS
                and sum(self._open.values()) < UNAUTHENTICATED_IN_ROOM):
            return False
        if self.room_slowed(now):
            if now - self._last_slow_accept < ROOM_SLOW_SECONDS:
                return False
            self._last_slow_accept = now
        return True

    def opened(self, address: str) -> None:
        self._open[address] = self._open.get(address, 0) + 1

    def closed(self, address: str) -> None:
        """An unauthenticated connection ended (it was authenticated, failed, or timed out)."""
        left = self._open.get(address, 0) - 1
        if left > 0:
            self._open[address] = left
        else:
            self._open.pop(address, None)

    def failed(self, address: str, now: float) -> bool:
        """One failed handshake; True when that address is now refused."""
        self._room_failures.append(now)
        times = [moment for moment in self._failures.get(address, []) if now - moment < FAILURE_WINDOW]
        times.append(now)
        if address not in self._failures and len(self._failures) >= TABLE_LIMIT:
            self._forget(now)
        self._failures[address] = times
        if len(times) >= FAILURES_PER_MINUTE:
            self._refuse(address, now)
            del self._failures[address]
            return True
        return False

    def joined(self, address: str, now: float) -> bool:
        """One authenticated join (the guest proved the secret); False when that address joins too often: it is then
        refused for five minutes, as after failed handshakes (a guest with the invitation cannot make a join and a leave a
        hundred times a second: transport review N2)."""
        times = [moment for moment in self._joins.get(address, []) if now - moment < JOIN_WINDOW]
        if len(times) >= JOINS_PER_MINUTE:
            self._joins.pop(address, None)
            self._refuse(address, now)
            return False
        times.append(now)
        if address not in self._joins and len(self._joins) >= TABLE_LIMIT:
            self._forget(now)
        self._joins[address] = times
        return True

    def _refuse(self, address: str, now: float) -> None:
        if address not in self._refused_until and len(self._refused_until) >= TABLE_LIMIT:
            self._forget(now)
        self._refused_until[address] = now + REFUSED_SECONDS

    def _forget(self, now: float) -> None:
        for table in (self._failures, self._joins):
            for address in [name for name, times in table.items() if all(now - moment >= FAILURE_WINDOW for moment in times)]:
                del table[address]
        for address in [name for name, until in self._refused_until.items() if now >= until]:
            del self._refused_until[address]
        for table in (self._failures, self._joins, self._refused_until):
            while len(table) >= TABLE_LIMIT:            # a flood of sources: the oldest are forgotten, the room stays bounded
                del table[next(iter(table))]


class NonceMemory:
    """The last handshake nonces: a message 1 replayed is refused."""

    def __init__(self, size: int = 64):
        self._order: collections.deque = collections.deque(maxlen=size)
        self._set: set = set()

    def seen(self, nonce: bytes) -> bool:
        return nonce in self._set

    def remember(self, nonce: bytes) -> None:
        if len(self._order) == self._order.maxlen:
            self._set.discard(self._order[0])
        self._order.append(nonce)
        self._set.add(nonce)


class Counters:
    """Drops and refusals by reason and by address, for the log's ten-second lines (`room_log`)."""

    def __init__(self):
        self.total: collections.Counter = collections.Counter()
        self._window: collections.Counter = collections.Counter()

    def count(self, reason: str, address: str = '-') -> None:
        self.total[reason] += 1
        if len(self._window) < TABLE_LIMIT or (reason, address) in self._window:
            self._window[(reason, address)] += 1

    def take_window(self) -> dict:
        window, self._window = dict(self._window), collections.Counter()
        return window
