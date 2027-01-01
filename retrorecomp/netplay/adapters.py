"""This PC's network adapters and their IPv4 addresses, read from the system: no socket, no packet, nothing changed.

    for found in system_addresses():        # LocalAddress(address, adapter, kind, gateway, metric, up)

Why (3 December 2026): a room used to find its addresses through the PC's own name and a few UDP probes, which are empty on a
Linux PC without a default route (a hotspot without Internet), and gave no order: Hyper-V, WSL or a VPN could come first, with
nothing to tell them apart. Here each address comes with its adapter's name, and `by_preference` puts first the network the
other players are most likely on.

* Windows: `GetAdaptersAddresses` (iphlpapi). Linux: `getifaddrs` (libc), `/proc/net/route` for the default routes and
  `/sys/class/net` for what an interface is. Android: what the app says (`given`). Elsewhere, or when the system call fails: an
  empty list, and `lan_transport` falls back to the probes.
* `kind` is a guess for the player, never a security decision: `lan`, `hotspot` (this PC shares its network: it is the .1 of a
  network without a gateway, or the adapter Windows makes for its hotspot), `vpn`, `virtual` (a virtual machine's or a
  container's network) or `loopback`. The ranges a room may use are `invitation.is_lan_address`'s business, as before.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import ipaddress
from pathlib import Path
import sys
from typing import Callable, Iterable

LAN, HOTSPOT, VPN, VIRTUAL, LOOPBACK = 'lan', 'hotspot', 'vpn', 'virtual', 'loopback'
# Windows' descriptions and names (in lower case). The VPNs first: some call themselves « virtual adapter » too.
WINDOWS_VPN = ('vpn', 'tap-', 'tunnel', 'wintun', 'wireguard', 'tailscale', 'zerotier', 'hamachi', 'radmin', 'nordlynx',
               'fortinet', 'anyconnect', 'juniper', 'globalprotect')
WINDOWS_HOTSPOT = ('wi-fi direct virtual', 'hosted network virtual')
WINDOWS_VIRTUAL = ('hyper-v', 'vethernet', 'virtualbox', 'vmware', 'wsl', 'docker', 'parallels')
IF_LOOPBACK, IF_PPP, IF_PROP_VIRTUAL, IF_TUNNEL = 24, 23, 53, 131     # IfType values
LINUX_VPN = ('tun', 'tap', 'wg', 'tailscale', 'zt', 'ppp', 'nordlynx', 'proton', 'ipsec', 'vpn')
LINUX_VIRTUAL = ('docker', 'br-', 'virbr', 'veth', 'vnet', 'vmnet', 'vboxnet', 'lxcbr', 'lxdbr', 'incusbr', 'podman', 'cni',
                 'waydroid')
LINK_LOCAL = ipaddress.IPv4Network('169.254.0.0/16')
NO_METRIC = 1 << 31


@dataclass(frozen=True)
class LocalAddress:
    """One IPv4 address of this PC. `adapter`: the name the system shows for it ('' when the probes found it)."""
    address: str
    adapter: str = ''
    kind: str = LAN
    gateway: bool = False            # a default route leaves by this adapter
    metric: int = NO_METRIC
    up: bool = True
    prefix: int = 24                 # the network's prefix length (its mask), for the broadcast address nearby PCs listen on

    def broadcast(self) -> str:
        """The directed broadcast address of this address's network (a prefix of 31 or 32 has none: the address itself)."""
        network = ipaddress.IPv4Network(f'{self.address}/{self.prefix if 0 < self.prefix <= 32 else 24}', strict=False)
        return str(network.broadcast_address) if network.prefixlen < 31 else self.address


def _shares(address: str, gateway: bool) -> bool:
    """The PC that makes a network is usually its .1, and that network has no gateway for it: 192.168.137.1 (Windows), 10.42.0.1
    (NetworkManager)."""
    return not gateway and address.rsplit('.', 1)[-1] == '1' and ipaddress.IPv4Address(address) not in LINK_LOCAL


def windows_kind(if_type: int, name: str, description: str, address: str, gateway: bool) -> str:
    text = f'{name} {description}'.casefold()
    if if_type == IF_LOOPBACK:
        return LOOPBACK
    if any(word in text for word in WINDOWS_HOTSPOT):
        return HOTSPOT
    if if_type in (IF_PPP, IF_PROP_VIRTUAL, IF_TUNNEL) or any(word in text for word in WINDOWS_VPN):
        return VPN
    if any(word in text for word in WINDOWS_VIRTUAL):
        # Hyper-V's external switch carries the PC's real network (it has the gateway); its internal ones do not
        return LAN if gateway else VIRTUAL
    return HOTSPOT if _shares(address, gateway) else LAN


def linux_kind(name: str, address: str, gateway: bool) -> str:
    if name == 'lo':
        return LOOPBACK
    if name.startswith(LINUX_VPN):
        return VPN
    if name.startswith(LINUX_VIRTUAL):
        return VIRTUAL
    return HOTSPOT if _shares(address, gateway) else LAN


def _rank(found: LocalAddress) -> tuple:
    """The network with a gateway first (a box's, or a hotspot this PC joined), then the hotspot this PC makes, then a network
    without a gateway (a switch, a cable between two PCs), then the VPNs, then the virtual machines' networks."""
    if found.kind == LAN:
        place = 0 if found.gateway else 2
    else:
        place = {HOTSPOT: 1, VPN: 3, VIRTUAL: 4}.get(found.kind, 5)
    return not found.up, ipaddress.IPv4Address(found.address) in LINK_LOCAL and place < 3, place, found.metric


def by_preference(addresses) -> list[LocalAddress]:
    """Each address once, the likeliest network first (the system's own order is kept between equals)."""
    first = {}
    for found in sorted(addresses, key=_rank):
        first.setdefault(found.address, found)
    return list(first.values())


# ---- Windows ----

class _SocketAddress(ctypes.Structure):
    _fields_ = [('sockaddr', ctypes.c_void_p), ('length', ctypes.c_int)]


class _AdapterAddress(ctypes.Structure):
    """The common start of IP_ADAPTER_UNICAST_ADDRESS and IP_ADAPTER_GATEWAY_ADDRESS."""


_AdapterAddress._fields_ = [('length', ctypes.c_uint32), ('flags', ctypes.c_uint32),
                            ('next', ctypes.POINTER(_AdapterAddress)), ('address', _SocketAddress)]


class _UnicastAddress(ctypes.Structure):
    """IP_ADAPTER_UNICAST_ADDRESS_LH, up to its on-link prefix length."""


_UnicastAddress._fields_ = [('length', ctypes.c_uint32), ('flags', ctypes.c_uint32), ('next', ctypes.c_void_p),
                            ('address', _SocketAddress), ('prefix_origin', ctypes.c_int), ('suffix_origin', ctypes.c_int),
                            ('dad_state', ctypes.c_int), ('valid', ctypes.c_uint32), ('preferred', ctypes.c_uint32),
                            ('lease', ctypes.c_uint32), ('prefix_length', ctypes.c_uint8)]


class _Adapter(ctypes.Structure):
    """IP_ADAPTER_ADDRESSES_LH, up to the IPv4 metric."""


_Adapter._fields_ = [
    ('length', ctypes.c_uint32), ('index', ctypes.c_uint32), ('next', ctypes.POINTER(_Adapter)), ('guid', ctypes.c_char_p),
    ('unicast', ctypes.POINTER(_AdapterAddress)), ('anycast', ctypes.c_void_p), ('multicast', ctypes.c_void_p),
    ('dns_server', ctypes.c_void_p), ('dns_suffix', ctypes.c_wchar_p), ('description', ctypes.c_wchar_p),
    ('name', ctypes.c_wchar_p), ('physical', ctypes.c_ubyte * 8), ('physical_length', ctypes.c_uint32),
    ('flags', ctypes.c_uint32), ('mtu', ctypes.c_uint32), ('if_type', ctypes.c_uint32), ('status', ctypes.c_int),
    ('index6', ctypes.c_uint32), ('zones', ctypes.c_uint32 * 16), ('prefix', ctypes.c_void_p), ('sent', ctypes.c_uint64),
    ('received', ctypes.c_uint64), ('wins', ctypes.c_void_p), ('gateway', ctypes.POINTER(_AdapterAddress)),
    ('metric', ctypes.c_uint32)]


def _ipv4(sockaddr: int | None) -> str | None:
    """The IPv4 address of a sockaddr_in (Windows' and Linux' have the same layout), or None for another family."""
    if not sockaddr:
        return None
    raw = ctypes.string_at(sockaddr, 2)
    if int.from_bytes(raw, sys.byteorder) != 2:                                # AF_INET
        return None
    return str(ipaddress.IPv4Address(ctypes.string_at(sockaddr + 4, 4)))


def windows_adapters(family: int) -> list:
    """The adapters that are up, with their addresses of that family (2: IPv4, 23: IPv6) and their gateways. The records live in one
    buffer, kept with each."""
    query = ctypes.windll.iphlpapi.GetAdaptersAddresses
    query.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    query.restype = ctypes.c_uint32
    size = ctypes.c_uint32(32768)
    for _try in range(4):                                                      # the list may grow between two calls
        buffer = ctypes.create_string_buffer(size.value)
        # no anycast, multicast or DNS server, with the gateways
        result = query(family, 0x02 | 0x04 | 0x08 | 0x80, None, buffer, ctypes.byref(size))
        if result != 111:                                                      # ERROR_BUFFER_OVERFLOW
            break
    if result != 0:
        return []
    found = []
    adapter = ctypes.cast(buffer, ctypes.POINTER(_Adapter))
    while adapter:
        item = adapter.contents
        item.buffer = buffer
        if item.status == 1:                                                   # IfOperStatusUp: the others cannot be bound
            found.append(item)
        adapter = item.next
    return found


def _windows() -> list[LocalAddress]:
    found = []
    for item in windows_adapters(2):
        gateway, entry = False, item.gateway
        while entry:
            gateway = gateway or _ipv4(entry.contents.address.sockaddr) not in (None, '0.0.0.0')
            entry = entry.contents.next
        entry = item.unicast
        while entry:
            address = _ipv4(entry.contents.address.sockaddr)
            if address is not None:
                prefix = ctypes.cast(entry, ctypes.POINTER(_UnicastAddress)).contents.prefix_length
                found.append(LocalAddress(address, item.name or '', windows_kind(
                    item.if_type, item.name or '', item.description or '', address, gateway), gateway, item.metric,
                    prefix=prefix if 0 < prefix <= 32 else 24))
            entry = entry.contents.next
    return found


# ---- Linux ----

class _Interface(ctypes.Structure):
    """struct ifaddrs (glibc, musl)."""


_Interface._fields_ = [('next', ctypes.POINTER(_Interface)), ('name', ctypes.c_char_p), ('flags', ctypes.c_uint),
                       ('address', ctypes.c_void_p), ('netmask', ctypes.c_void_p), ('peer', ctypes.c_void_p),
                       ('data', ctypes.c_void_p)]


def default_routes(text: str) -> dict[str, int]:
    """The interfaces of `/proc/net/route` that have a default route through a gateway, with its lowest metric."""
    found = {}
    for line in text.splitlines()[1:]:
        fields = line.split()
        try:
            name, target, gateway, metric = fields[0], int(fields[1], 16), int(fields[2], 16), int(fields[6])
        except (IndexError, ValueError):
            continue
        if target == 0 and gateway != 0:
            found[name] = min(metric, found.get(name, metric))
    return found


def _linux() -> list[LocalAddress]:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.getifaddrs.argtypes, libc.getifaddrs.restype = [ctypes.POINTER(ctypes.POINTER(_Interface))], ctypes.c_int
    libc.freeifaddrs.argtypes, libc.freeifaddrs.restype = [ctypes.POINTER(_Interface)], None
    try:
        routes = default_routes(Path('/proc/net/route').read_text(encoding='ascii', errors='replace'))
    except OSError:
        routes = {}
    head = ctypes.POINTER(_Interface)()
    if libc.getifaddrs(ctypes.byref(head)) != 0:
        return []
    found = []
    try:
        entry = head
        while entry:
            item = entry.contents
            address = _ipv4(item.address)
            if address is not None and item.flags & 0x1:                       # IFF_UP
                name = (item.name or b'').decode('utf-8', errors='replace')
                gateway = name in routes
                mask = _ipv4(item.netmask)
                prefix = ipaddress.IPv4Network(f'0.0.0.0/{mask}').prefixlen if mask else 24
                found.append(LocalAddress(address, name, linux_kind(name, address, gateway), gateway,
                                          routes.get(name, NO_METRIC), bool(item.flags & 0x40), prefix or 24))     # IFF_RUNNING
            entry = item.next
    finally:
        libc.freeifaddrs(head)
    return found


# ---- Android ----

# An app may not read /proc/net there: the app's own side asks the system and puts its answer here, a callable that gives
# `LocalAddress`es. None (every other program): nothing is known, as where the system could not be asked.
given: Callable[[], Iterable[LocalAddress]] | None = None


def told(ask: Callable[[], Iterable] | None) -> list:
    """What the app answers (`given`, here and in ipv6_address), [] when it set nothing or failed. Never raises."""
    try:
        return list(ask()) if ask is not None else []
    except Exception as error:      # the app's own code: a fault there closes no room
        from ..game_logs import swallowed
        swallowed('addresses of the app', error)
        return []


def system_addresses() -> list[LocalAddress]:
    """Every IPv4 address of this PC's adapters, or [] when the system could not be asked. Never raises."""
    if sys.platform == 'android':
        return told(given)
    try:
        if sys.platform == 'win32':
            return _windows()
        if sys.platform.startswith('linux'):
            return _linux()
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        pass
    return []
