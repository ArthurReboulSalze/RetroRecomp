"""An Internet room over IPv4 and IPv6: the IPv6 half of the host's sockets, and the guest's choice of a family.

* The host listens on one IPv6 address of its own (`check_bind`), never on « :: », with IPV6_V6ONLY: an IPv4 peer is never seen
  through the IPv6 socket. TCP and UDP take the port number the IPv4 sockets have; when they cannot, the room is over IPv4 alone.
* The guest tries IPv6 first and IPv4 `STAGGER` later, or at once when IPv6 refused (`dial`): the first that connects is the one.
* An address is compared in the system's spelling (`clean`), and counted by `limits.source_of` (a /64 for IPv6).
* Two families are two addresses: a key holder refused by one (too many joins, five minutes after failed tries) still gets in by
  the other at once. That is accepted: these limits guard the room's load, and only who holds the key gets that far.
* The family that loses the race is closed before it connects in nearly every case. When both connect within the same moment,
  the loser is a connection that said nothing, one failed try for that family at the host; three in a minute are needed for a
  refusal.
"""
from __future__ import annotations

import errno
import ipaddress
import selectors
import socket
import time

STAGGER = 0.3                       # seconds IPv6 is alone before IPv4 is tried too
GLOBAL = ipaddress.IPv6Network('2000::/3')
NOT_OURS = (ipaddress.IPv6Network('2001::/32'), ipaddress.IPv6Network('2002::/16'))     # Teredo and 6to4: tunnels, nobody gets in
_NO_FAMILY = {getattr(errno, name) for name in ('ENETUNREACH', 'EHOSTUNREACH', 'EADDRNOTAVAIL', 'EAFNOSUPPORT', 'WSAENETUNREACH',
                                                'WSAEHOSTUNREACH', 'WSAEADDRNOTAVAIL', 'WSAEAFNOSUPPORT') if hasattr(errno, name)}
_STARTED = {0, errno.EINPROGRESS, errno.EWOULDBLOCK, getattr(errno, 'WSAEWOULDBLOCK', errno.EWOULDBLOCK)}


class NoIPv6(OSError):
    """Only IPv6 addresses to reach, and this PC has no way to any of them."""


def clean(source) -> tuple[str, int]:
    """(address, port) of a socket's peer, whatever the family, without an IPv6 scope. The system's text is already one spelling
    (RFC 5952): nothing is parsed here, this is on every datagram's way."""
    ip = source[0]
    return (ip.split('%', 1)[0] if '%' in ip else ip), source[1]


def usable(address, tests: bool = False) -> bool:
    """Whether an IPv6 address is one players of the Internet could reach: global, not a tunnel's (::1 under `tests`)."""
    try:
        ip = ipaddress.IPv6Address(address)
    except ValueError:
        return False
    if tests and ip.is_loopback:
        return True
    return ip in GLOBAL and ip.is_global and not any(ip in network for network in NOT_OURS)


def check_bind(address, tests: bool = False) -> str:
    """The IPv6 address a room may listen on, in one spelling, or ValueError. No socket is made here."""
    if not isinstance(address, str) or not usable(address, tests):
        raise ValueError('a room listens on one global IPv6 address of this PC')
    return str(ipaddress.IPv6Address(address))


def bind(address: str, port: int, exclusive) -> tuple[socket.socket, socket.socket]:
    """The TCP listener and the UDP socket of `address` on `port`, not blocking; OSError when either cannot be had."""
    made = []
    try:
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            sock = socket.socket(socket.AF_INET6, kind)
            made.append(sock)
            exclusive(sock, kind == socket.SOCK_STREAM)
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((address, port))
            sock.setblocking(False)
        made[0].listen(16)
    except OSError:
        for sock in made:
            sock.close()
        raise
    return made[0], made[1]


def _tcp(family) -> socket.socket:
    """One outgoing socket (a test gives its own: nothing but loopback is ever dialled there)."""
    return socket.socket(family, socket.SOCK_STREAM)


def in_order(addresses) -> list[str]:
    """IPv6 first (the sort keeps the rest as it was)."""
    return sorted(addresses, key=lambda address: ':' not in address)


def dial(addresses, port: int, timeout: float, stagger: float = STAGGER) -> tuple[socket.socket, str]:
    """A connected socket and the address it reached, the first of `addresses` (`in_order`) to connect within `timeout`. The others
    are dropped before they connect whenever they can be: a host counts a connection that says nothing as a failed try. OSError
    when none did; `NoIPv6` when there was nothing but IPv6 to try and this PC has none."""
    waiting, started = list(addresses), time.monotonic()
    deadline, next_start, lacking = started + timeout, started, True
    poll = selectors.DefaultSelector()
    try:
        while True:
            now = time.monotonic()
            if now >= deadline or not (waiting or poll.get_map()):
                break
            if waiting and (now >= next_start or not poll.get_map()):
                address, next_start = waiting.pop(0), now + stagger
                try:
                    sock = _tcp(socket.AF_INET6 if ':' in address else socket.AF_INET)
                except OSError:                     # a family this PC does not have
                    continue
                sock.setblocking(False)
                code = sock.connect_ex((address, port))
                if code in _STARTED:
                    poll.register(sock, selectors.EVENT_WRITE, address)
                else:
                    sock.close()
                    lacking &= code in _NO_FAMILY
                continue
            for key, _ in poll.select(max(0.0, min(deadline, next_start if waiting else deadline) - now)):
                sock = key.fileobj
                poll.unregister(sock)
                code = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if code == 0:
                    return sock, key.data
                sock.close()
                lacking &= code in _NO_FAMILY
                next_start = 0.0                    # the next address need not wait
        if poll.get_map():
            lacking = False                         # a way out, and no answer
        if lacking and all(':' in address for address in addresses):
            raise NoIPv6('no IPv6 on this PC')
        raise TimeoutError('no address answered')
    finally:
        for key in list(poll.get_map().values()):
            key.fileobj.close()
        poll.close()
