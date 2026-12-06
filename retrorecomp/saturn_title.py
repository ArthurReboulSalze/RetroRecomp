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


def modules(identity: DiscIdentity) -> list[dict]:
    header = identity.header
    first_bytes = header.first_read_bytes or identity.first_file.size
    high = min(_align(header.first_read_address + first_bytes), HIGH_RAM_END)
    out = [{'symbol': 'saturn_bios', 'source': 'bios', 'base': 0}, *[dict(item) for item in SERVICES],
           {'symbol': 'game_ip', 'source': 'ip', 'base': IP_BASE},
           {'symbol': 'game_first_read', 'source': 'first_read', 'base': header.first_read_address}]
    if high < HIGH_RAM_END:
        out.append({'symbol': 'game_high', 'source': 'high_ram', 'offset': high - HIGH_RAM, 'size': HIGH_RAM_END - high, 'base': high})
    out.append({'symbol': 'game_low', 'source': 'low_ram', 'offset': 0, 'size': LOW_RAM_BYTES, 'base': LOW_RAM})
    return out


def manifest(identity: DiscIdentity, frames: int = PREPARE_FRAMES) -> dict:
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
        'prepare': {'frames': frames, 'function_modules': modules(identity), 'sound_ranges': []},
        'bios_name': 'NTSC-U MPR-17933',
    }
