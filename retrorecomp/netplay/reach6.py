"""Opening the player's box for an Internet room over IPv6. There is nothing to translate: the PC's own address is the public one, and
what stands in the way is the box's firewall, which many boxes keep closed. NOT TRIED ON A REAL BOX (December 2026): the parsers and
the exchanges are tested on made-up answers only (tests/test_netplay_ipv6.py), and the room's words say what the box said, no more.

    hole = open_hole(address, port, local_address)      # Hole: `state` OPENED or NEEDED
    renew(hole)                                         # the seconds granted, 0 when refused
    close_hole(hole)                                    # when the room closes or the address changes

In order: (a) UPnP, the service WANIPv6FirewallControl:1 of the box (its firewall's state, then a pinhole for TCP and one for UDP
towards this PC's address and port, from anywhere); (b) PCP (RFC 6887), asked of the router by its link-local address, a MAP of
the port to itself. Only this PC's own address is ever asked for. UPnP is asked over IPv4 (as reach.py does); a box that takes a
pinhole only from the IPv6 address it is for refuses it, and (b) is then the way.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import ipaddress
import secrets
import socket
import struct
import time

from . import reach

SERVICE = reach.IPV6_FIREWALL
LEASE_SECONDS = reach.LEASE_SECONDS
PROTOCOLS = (6, 17)                             # TCP, UDP
PCP_PORT, PCP_VERSION, PCP_MAP = 5351, 2, 1
OPENED, NEEDED, OFF = 'opened', 'needed', 'off'          # OFF: the box says its IPv6 firewall is off (nothing was opened)


@dataclass(frozen=True)
class Hole:
    state: str                                  # OPENED: the box says so; NEEDED: it did not, the player may have to allow it
    address: str = ''
    port: int = 0
    lease: int = 0                              # seconds granted (0: nothing to renew)
    via: str = field(default='', repr=False)    # 'upnp', 'pcp', or '' (the box says it has no firewall)
    control: str = field(default='', repr=False)
    ids: tuple = field(default=(), repr=False)          # UPnP: the number of each pinhole
    gateway: tuple = field(default=(), repr=False)      # PCP: (link-local address, scope)
    nonces: tuple = field(default=(), repr=False)       # PCP: one per mapping


# ---- UPnP ----

def _call(control, action, arguments, opener, timeout):
    return reach._soap_call(control, SERVICE, action, arguments, opener, timeout)


def _add(control, address, port, protocol, opener, timeout) -> int | None:
    """One pinhole; its number, or None."""
    body = _call(control, 'AddPinhole', {'RemoteHost': '', 'RemotePort': 0, 'InternalClient': address, 'InternalPort': port,
                                         'Protocol': protocol, 'LeaseTime': LEASE_SECONDS}, opener, timeout)
    number = reach.parse_soap(body, 'UniqueID') if body is not None else None
    return int(number) if number and len(number) <= 5 and number.isascii() and number.isdigit() and int(number) <= 0xffff else None


def _upnp(address, port, local_address, socket_factory, opener, timeout, http_timeout, clock) -> Hole | None:
    url = reach.upnp_discover(local_address, socket_factory, timeout, clock)
    found = reach.upnp_service(url, opener, http_timeout, (SERVICE,)) if url else None
    if found is None:
        return None
    control = found[0]
    status = _call(control, 'GetFirewallStatus', {}, opener, http_timeout)
    if status is None:
        return None
    if reach.parse_soap(status, 'FirewallEnabled') == '0':
        return Hole(OFF, address, port)
    if reach.parse_soap(status, 'InboundPinholeAllowed') != '1':
        return None
    ids = []
    for protocol in PROTOCOLS:
        number = _add(control, address, port, protocol, opener, http_timeout)
        if number is None:
            for held in ids:
                _call(control, 'DeletePinhole', {'UniqueID': held}, opener, http_timeout)
            return None
        ids.append(number)
    return Hole(OPENED, address, port, LEASE_SECONDS, 'upnp', control, tuple(ids))


# ---- PCP ----

def pcp_request(address: str, port: int, protocol: int, nonce: bytes, lifetime: int) -> bytes:
    """A MAP of `port` to itself for this PC's address (lifetime 0 removes it)."""
    client = ipaddress.IPv6Address(address).packed
    return (struct.pack('>BBHI', PCP_VERSION, PCP_MAP, 0, lifetime) + client
            + nonce + struct.pack('>B3xHH', protocol, port, port) + client)


def parse_pcp(data: bytes, address: str, port: int, protocol: int, nonce: bytes) -> int | None:
    """The seconds granted by the answer to that very request, 0 when the box refused; None: not its answer."""
    if not 60 <= len(data) <= 1100 or data[0] != PCP_VERSION or data[1] != 0x80 | PCP_MAP or data[24:36] != nonce:
        return None
    result, lifetime = data[3], struct.unpack_from('>I', data, 4)[0]
    given, (inside, outside) = data[36], struct.unpack_from('>HH', data, 40)
    if result or given != protocol or inside != port or outside != port or data[44:60] != ipaddress.IPv6Address(address).packed:
        return 0                                # refused, or another port or address than the key says
    return lifetime


def pcp_socket(address: str):
    """The socket of a real request: UDP from that address."""
    sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    try:
        sock.bind((address, 0))
    except OSError:
        sock.close()
        raise
    return sock


def _pcp_ask(hole: Hole, protocol: int, nonce: bytes, lifetime: int, make_socket, clock, timeout: float = 2.0) -> int:
    request = pcp_request(hole.address, hole.port, protocol, nonce, lifetime)
    gateway, scope = hole.gateway
    try:
        sock = make_socket(hole.address)
    except OSError:
        return 0
    try:
        deadline = clock() + timeout
        for wait in reach.NATPMP_WAITS:
            end = min(clock() + wait, deadline)
            try:
                sock.sendto(request, (gateway, PCP_PORT, 0, scope))
            except OSError:
                return 0
            for _ in range(reach.MAX_DATAGRAMS):
                left = end - clock()
                if left <= 0:
                    break
                try:
                    sock.settimeout(left)
                    data, source = sock.recvfrom(1200)
                except TimeoutError:
                    break
                except OSError:
                    return 0
                if source[0].split('%', 1)[0] == gateway and source[1] == PCP_PORT:
                    granted = parse_pcp(data, hole.address, hole.port, protocol, nonce)
                    if granted is not None:
                        return min(granted, LEASE_SECONDS) if lifetime else 0
        return 0
    finally:
        sock.close()


def _pcp_all(hole: Hole, make_socket, clock) -> int:
    """Both mappings; the shorter lease, or 0 (and then none is kept)."""
    granted = [_pcp_ask(hole, protocol, nonce, LEASE_SECONDS, make_socket, clock) for protocol, nonce in zip(PROTOCOLS, hole.nonces)]
    if not all(granted):
        for protocol, nonce, seconds in zip(PROTOCOLS, hole.nonces, granted):
            if seconds:
                _pcp_ask(hole, protocol, nonce, 0, make_socket, clock)
        return 0
    return min(granted)


# ---- what the room calls ----

def open_hole(address: str, port: int, local_address: str, gateway: str = '', scope: int = 0, *, socket_factory=reach.udp_socket,
              opener=None, make_socket=pcp_socket, timeout: float = 2.5, http_timeout: float = reach.HTTP_TIMEOUT,
              clock=time.monotonic, rng=secrets.token_bytes) -> Hole:
    """Ask the box to let the Internet reach `address` on `port`, TCP and UDP. A few seconds: for a thread."""
    opener = opener or reach.make_opener()
    found = _upnp(address, port, local_address, socket_factory, opener, timeout, http_timeout, clock)
    if found is not None:
        return found
    try:
        asked = bool(gateway) and ipaddress.IPv6Address(gateway).is_link_local      # the router on this very link, nobody else
    except ValueError:
        asked = False
    if asked:
        hole = Hole(OPENED, address, port, via='pcp', gateway=(gateway, scope), nonces=(rng(12), rng(12)))
        granted = _pcp_all(hole, make_socket, clock)
        if granted:
            return replace(hole, lease=granted)
    return Hole(NEEDED, address, port)


def renew(hole: Hole, *, opener=None, make_socket=pcp_socket, http_timeout: float = reach.HTTP_TIMEOUT, clock=time.monotonic) -> int:
    """The same opening for as long again: the seconds granted, or 0."""
    if hole.via == 'upnp':
        opener = opener or reach.make_opener()
        answers = [_call(hole.control, 'UpdatePinhole', {'UniqueID': number, 'NewLeaseTime': LEASE_SECONDS}, opener, http_timeout)
                   for number in hole.ids]
        return LEASE_SECONDS if all(body is not None and reach.soap_ok(body, 'UpdatePinhole') for body in answers) else 0
    return _pcp_all(hole, make_socket, clock) if hole.via == 'pcp' else 0


def close_hole(hole: Hole, *, opener=None, make_socket=pcp_socket, http_timeout: float = reach.HTTP_TIMEOUT, clock=time.monotonic) -> None:
    """The box's firewall as it was (its lease ends it anyway)."""
    if hole.via == 'upnp':
        opener = opener or reach.make_opener()
        for number in hole.ids:
            _call(hole.control, 'DeletePinhole', {'UniqueID': number}, opener, http_timeout)
    elif hole.via == 'pcp':
        for protocol, nonce in zip(PROTOCOLS, hole.nonces):
            _pcp_ask(hole, protocol, nonce, 0, make_socket, clock)
