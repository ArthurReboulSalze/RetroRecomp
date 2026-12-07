"""The title manifest of a Saturn disc, written from what the disc holds (private branch).

The engine builds a game from a `title.json` (schema `saturn-title-1`): the disc's identity, the BIOS's hash, and the function modules its
build compiles from the code a preparation run sees. This writes one for any disc, with no hand-found entry points: the modules cover the
BIOS and its two service ranges, the IP, the first file the BIOS loads, high work RAM after that file and the whole of low work RAM; the
engine's build finds every entry from the preparation run's calls, interrupts and indirect jumps. A module the run never enters (a disc's IP
whose code only passes through) is dropped when the build reports it (step 4c).
"""
from __future__ import annotations

from . import saturn_bios
from .saturn_disc import DiscIdentity

SCHEMA = 'saturn-title-1'
PREPARE_FRAMES = 3600
HIGH_RAM = 0x06000000
HIGH_RAM_END = 0x06100000
LOW_RAM = 0x00200000
LOW_RAM_BYTES = 0x100000
IP_BASE = 0x06002000
MODULE_ALIGN = 0x2000
# The BIOS's service code copied to work RAM at start: where it sits in the BIOS image and where it runs (MPR-17933).
SERVICES = ({'symbol': 'saturn_services', 'source': 'bios', 'offset': 0x600, 'size': 0xB00, 'base': 0x06000000},
            {'symbol': 'saturn_services_late', 'source': 'bios', 'offset': 0x1100, 'size': 0x700, 'base': 0x06001100})


def _align(value: int) -> int:
    return -(-value // MODULE_ALIGN) * MODULE_ALIGN


def spans(identity: DiscIdentity) -> dict[str, tuple[int, int]]:
    """Where each module's code runs: symbol -> (first address, end), in the order a lookup must try them (the services before the
    work RAM they sit in)."""
    header = identity.header
    first_bytes = header.first_read_bytes or identity.first_file.size
    high = min(_align(header.first_read_address + first_bytes), HIGH_RAM_END)
    out = {'saturn_bios': (0, saturn_bios.BIOS_BYTES)}
    out.update((item['symbol'], (item['base'], item['base'] + item['size'])) for item in SERVICES)
    out['game_ip'] = (IP_BASE, IP_BASE + header.ip_size)
    out['game_first_read'] = (header.first_read_address, header.first_read_address + first_bytes)
    if high < HIGH_RAM_END:
        out['game_high'] = (high, HIGH_RAM_END)
    out['game_low'] = (LOW_RAM, LOW_RAM + LOW_RAM_BYTES)
    return out


def modules(identity: DiscIdentity, roots: dict[str, list[int]] | None = None) -> list[dict]:
    """The function modules; `roots` adds the entries a release run of the game found missing (symbol -> addresses, `discovered_roots`)."""
    header = identity.header
    first_bytes = header.first_read_bytes or identity.first_file.size
    high = min(_align(header.first_read_address + first_bytes), HIGH_RAM_END)
    out = [{'symbol': 'saturn_bios', 'source': 'bios', 'base': 0}, *[dict(item) for item in SERVICES],
           {'symbol': 'game_ip', 'source': 'ip', 'base': IP_BASE},
           {'symbol': 'game_first_read', 'source': 'first_read', 'base': header.first_read_address}]
    if high < HIGH_RAM_END:
        out.append({'symbol': 'game_high', 'source': 'high_ram', 'offset': high - HIGH_RAM, 'size': HIGH_RAM_END - high, 'base': high})
    out.append({'symbol': 'game_low', 'source': 'low_ram', 'offset': 0, 'size': LOW_RAM_BYTES, 'base': LOW_RAM})
    for module in out:
        found = sorted(set((roots or {}).get(module['symbol'], ())))
        if found:
            module['roots'] = found
    return out


# An SH-2 address seen through the cache-through mirror is the same code (0x2xxxxxxx is 0x0xxxxxxx uncached).
CACHE_THROUGH = 0x20000000


def discovered_roots(identity: DiscIdentity, misses) -> dict[str, list[int]]:
    """Entries to declare from a release run's restarts that found no native entry (`native_miss ... reason=no-entry`): each address,
    seen by either SH-2, goes to the first module whose span holds it. A restart is where native code is re-entered with no native
    frame left (after a return into a caller that ran interpreted, a service point, a fallback): the preparation's calls never name
    those, so a game that never declared them by hand runs from there interpreted."""
    out: dict[str, set[int]] = {}
    table = spans(identity)
    for address in misses:
        address &= ~CACHE_THROUGH
        if address & 1:
            continue
        symbol = next((name for name, (first, end) in table.items() if first <= address < end), None)
        # The IP runs once at start: a few restarts there cost nothing, and a module with roots must compile (the build leaves an
        # IP whose code only passes through out only when it has none).
        if symbol and symbol != 'game_ip':
            out.setdefault(symbol, set()).add(address)
    return {symbol: sorted(found) for symbol, found in out.items()}


SOUND_RAM_BYTES = 0x80000


def sound_program(sound_ram: bytes) -> list[dict]:
    """The sound 68000's program span, from its reset vectors in sound RAM: from the first instruction to the initial stack, the span a
    Saturn sound driver keeps its code in. The engine compiles it as a guarded catalog (native only where the words are those seen), so
    data inside the span costs build time, never correctness. Empty when the vectors are not a plausible driver."""
    if len(sound_ram) < 8:
        return []
    stack, start = int.from_bytes(sound_ram[0:4], 'big'), int.from_bytes(sound_ram[4:8], 'big')
    if start & 1 or not 0x400 <= start < stack <= SOUND_RAM_BYTES or stack - start > 0x40000:
        return []
    return [{'address': start, 'size': stack - start}]


def manifest(identity: DiscIdentity, frames: int = PREPARE_FRAMES, *, roots: dict[str, list[int]] | None = None,
             sound_ranges: list[dict] = ()) -> dict:
    header, first = identity.header, identity.first_file
    product = header.product or 'saturn'
    return {
        'schema': SCHEMA,
        'id': 'saturn-' + ''.join(c if c.isalnum() else '-' for c in product.lower()).strip('-'),
        'version': '0.0.1',
        'name': header.title or product,
        'profile_namespace': 'RetroRecomp',
        'executable': 'game',
        'region': ', '.join(header.zones) or header.area,
        'players': 2,
        'cover': 'assets/cover.png',
        'bios_sha256': saturn_bios.MPR_17933,
        'disc': {'product': header.product, 'revision': header.version, 'region': header.area, 'first_read_name': first.name,
                 'first_read_address': header.first_read_address, 'first_read_bytes': header.first_read_bytes or first.size,
                 'track_count': len(identity.geometry['tracks'])},
        'sources': ['src/empty.c'],
        'widescreen': False,
        'prepare': {'frames': frames, 'function_modules': modules(identity, roots), 'sound_ranges': list(sound_ranges)},
        'bios_name': 'NTSC-U MPR-17933',
    }
