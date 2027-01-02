"""Which IPv6 address of this PC an Internet room listens on and puts in its key. Read from the system: no packet, nothing changed.

    found = for_room('192.168.1.5')             # Address6, or None: the room is over IPv4 alone

* Of the adapter that holds the room's IPv4 address, so that the firewall profile read for one is the other's too.
* Global and ready; never a tunnel's (dual_stack.usable), never a temporary one (the privacy addresses Windows and Linux change
  every day, or sooner: the key would stop working in the evening). Of several stable ones, not the one made from the network
  card's number (EUI-64: it names the card for ever) when there is another.
* `gateway`: the router's link-local address on that adapter, whom PCP is asked (reach6).

Windows: GetAdaptersAddresses (adapters.py). Linux: /proc/net/if_inet6 and /proc/net/ipv6_route. Android: what the
app says (`given`, as in adapters.py). Elsewhere, or when the system cannot be read: None, as for a PC without IPv6.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import ipaddress
from pathlib import Path
import sys
from typing import Callable, Iterable

from . import adapters, dual_stack

SUFFIX_RANDOM, DAD_PREFERRED = 5, 4                                     # Windows: IpSuffixOriginRandom, IpDadStatePreferred
TEMPORARY, DAD_FAILED, DEPRECATED, TENTATIVE = 0x01, 0x08, 0x20, 0x40      # Linux: the IFA_F_ flags


@dataclass(frozen=True)
class Address6:
    address: str
    adapter: str = ''
    temporary: bool = False
    ready: bool = True                  # not deprecated, its duplicate check done
    gateway: str = ''                   # the router, link-local
    scope: int = 0                      # the adapter's number, which a link-local address needs

    @property
    def from_card(self) -> bool:
        return ipaddress.IPv6Address(self.address).packed[11:13] == b'\xff\xfe'


def _ipv6(sockaddr: int | None) -> str | None:
    if not sockaddr or int.from_bytes(ctypes.string_at(sockaddr, 2), sys.byteorder) != 23:
        return None
    return str(ipaddress.IPv6Address(ctypes.string_at(sockaddr + 8, 16)))


def _windows() -> list[Address6]:
    found = []
    for item in adapters.windows_adapters(23):                                  # AF_INET6
        gateway, entry = '', item.gateway
        while entry:
            gateway = gateway or _ipv6(entry.contents.address.sockaddr) or ''
            entry = entry.contents.next
        entry = item.unicast
        while entry:
            address = _ipv6(entry.contents.address.sockaddr)
            if address is not None:
                more = ctypes.cast(entry, ctypes.POINTER(adapters._UnicastAddress)).contents
                found.append(Address6(address, item.name or '', more.suffix_origin == SUFFIX_RANDOM, more.dad_state == DAD_PREFERRED,
                                      gateway, item.index6))
            entry = entry.contents.next
    return found


def linux_addresses(inet6: str, routes: str) -> list[Address6]:
    """From the text of /proc/net/if_inet6 (address, interface number, prefix, scope, flags, name, in hexadecimal) and
    /proc/net/ipv6_route (target, its prefix, source, its prefix, next hop, metric, ..., name)."""
    gateways = {}
    for line in routes.splitlines():
        fields = line.split()
        if len(fields) == 10 and fields[0] == '0' * 32 and fields[1] == '00' and fields[4].strip('0'):
            gateways.setdefault(fields[9], str(ipaddress.IPv6Address(bytes.fromhex(fields[4]))))
    found = []
    for line in inet6.splitlines():
        fields = line.split()
        try:
            address, number, flags, name = bytes.fromhex(fields[0]), int(fields[1], 16), int(fields[4], 16), fields[5]
            found.append(Address6(str(ipaddress.IPv6Address(address)), name, bool(flags & TEMPORARY),
                                  not flags & (DAD_FAILED | DEPRECATED | TENTATIVE), gateways.get(name, ''), number))
        except (IndexError, ValueError):
            continue
    return found


# Android: a callable of the app's that gives `Address6`es, with the adapter names `adapters.given` uses. None: no IPv6 is known.
given: Callable[[], Iterable[Address6]] | None = None


def system_addresses6() -> list[Address6]:
    """Every IPv6 address of this PC's adapters, or [] when the system could not be asked. Never raises."""
    if sys.platform == 'android':
        return adapters.told(given)
    try:
        if sys.platform == 'win32':
            return _windows()
        if sys.platform.startswith('linux'):
            return linux_addresses(Path('/proc/net/if_inet6').read_text(encoding='ascii', errors='replace'),
                                   Path('/proc/net/ipv6_route').read_text(encoding='ascii', errors='replace'))
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        pass
    return []


def pick(found, adapter: str, current: str | None = None) -> Address6 | None:
    """The address a room takes among `found` (the module's rules), of that adapter only. The one it has (`current`) while it is still
    good: another stable address that appears is no reason to change the key."""
    kept = [item for item in found if item.adapter == adapter and item.ready and not item.temporary and dual_stack.usable(item.address)]
    return next((item for item in kept if item.address == current), None) or min(kept, key=lambda item: item.from_card, default=None)


def for_room(ipv4: str, current: str | None = None, system=None, system6=None) -> Address6 | None:
    """The address of this PC for a room on the local address `ipv4`."""
    adapter = next((item.adapter for item in (system or adapters.system_addresses)() if item.address == ipv4 and item.adapter), None)
    return pick((system6 or system_addresses6)(), adapter, current) if adapter else None
