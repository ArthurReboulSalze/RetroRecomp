"""The ping probe of a Public room on the online list (M2; the lead's yes of 7 December 2026, with his conditions). Pure: no
socket, no clock of its own; lan_transport moves the bytes on the room's own UDP port.

The « Online games » page shows a ping beside each Public room: the converter sends a PROBE to the room's port, one per listed
Public room per list refresh, only while the page is shown. The room answers with an ECHO:

    PROBE  'RRP' | version u8 = 1 | kind u8 = 0 | nonce 8 | zeros 19          exactly PROBE_SIZE (32) bytes
    ECHO   'RRP' | version u8 = 1 | kind u8 = 1 | nonce 8                       ECHO_SIZE (13) bytes

The lead's conditions, held here:
* the answer is never larger than the probe (13 bytes for 32: no amplification);
* it holds only the probe's random nonce and the fixed tag: no game, no pseudonym, no state of the room;
* the room answers only while it is published Public (the transport has no `Responder` otherwise), at most 20 answers in
  any second in all (`Responder`), and drops anything that is not exactly a version-1 PROBE of PROBE_SIZE bytes with zero
  padding (`MAX_PER_SECOND`: any one second, a bucket of 5 refilled at 15 a second);
* the kind is versioned (`VERSION`), and SECURITY_REVIEW.md lists it under amplification and spoofing.

A spoofed source gets 13 bytes for 32: the reflection is smaller than what was sent, and capped at `MAX_PER_SECOND` whatever
the number of senders. A match datagram is never taken for a probe: those start with 'RRNG' and are 40 bytes or more.
"""
from __future__ import annotations

from .limits import TokenBucket

MAGIC = b'RRP'
VERSION = 1
PROBE, ECHO = 0, 1
NONCE_SIZE = 8
PROBE_SIZE = 32
ECHO_SIZE = len(MAGIC) + 2 + NONCE_SIZE
# At most 20 answers in any one second, for the whole room (the lead's condition): a bucket of BURST that refills at RATE never
# lets more than BURST + RATE through in one second.
RATE = 15.0
BURST = 5.0
MAX_PER_SECOND = 20

_PADDING = bytes(PROBE_SIZE - ECHO_SIZE)


def probe(nonce: bytes) -> bytes:
    """A probe carrying `nonce` (8 random bytes, the caller's)."""
    if len(nonce) != NONCE_SIZE:
        raise ValueError('a nonce of 8 bytes')
    return MAGIC + bytes((VERSION, PROBE)) + nonce + _PADDING


def echo_of(data: bytes) -> bytes | None:
    """The echo of a well-formed probe, or None for anything else (a silent drop)."""
    if len(data) != PROBE_SIZE or data[:3] != MAGIC or data[3] != VERSION or data[4] != PROBE or data[ECHO_SIZE:] != _PADDING:
        return None
    return MAGIC + bytes((VERSION, ECHO)) + data[5:ECHO_SIZE]


def is_echo(data: bytes, nonce: bytes) -> bool:
    """`data` is the room's echo of the probe that carried `nonce`."""
    return len(data) == ECHO_SIZE and data == MAGIC + bytes((VERSION, ECHO)) + nonce


def looks_like_probe(data: bytes) -> bool:
    """The transport's first look: the size and the tag (then `Responder.answer` decides)."""
    return len(data) == PROBE_SIZE and data[:3] == MAGIC


class Responder:
    """The room's answers while it is published Public: `answer(data, now)` is the echo to send back, or None (not a probe,
    or over the room's rate)."""

    def __init__(self, now: float, rate: float = RATE, burst: float = BURST):
        self.bucket = TokenBucket(rate, burst, now)
        self.answered = 0
        self.dropped = 0

    def answer(self, data: bytes, now: float) -> bytes | None:
        echo = echo_of(data)
        if echo is None or not self.bucket.take(now):
            self.dropped += 1
            return None
        self.answered += 1
        return echo
