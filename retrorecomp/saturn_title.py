"""The title manifest of a Saturn disc, written from what the disc holds.

The engine builds a game from a `title.json` (schema `saturn-title-1`): the disc's identity, the BIOS's hash, and the function modules its
build compiles from the code a preparation run sees. This writes one for any disc, with no hand-found entry points: the modules cover the
BIOS and its two service ranges, the IP, the first file the BIOS loads, high work RAM after that file and the whole of low work RAM; the
engine's build finds every entry from the preparation run's calls, interrupts and indirect jumps. A module the run never enters (a disc's IP
whose code only passes through) is dropped when the build reports it (step 4c).
"""
from __future__ import annotations

import re
import zlib

from . import saturn_bios
from .saturn_disc import DiscIdentity

SCHEMA = 'saturn-title-1'
PREPARE_FRAMES = 6400            # the demo, then the whole of `play_route`
HIGH_RAM = 0x06000000
HIGH_RAM_END = 0x06100000
LOW_RAM = 0x00200000
LOW_RAM_BYTES = 0x100000
IP_BASE = 0x06002000
MODULE_ALIGN = 0x2000
# The BIOS's service code copied to work RAM at start: where it sits in the BIOS image and where it runs (MPR-17933).
SERVICES = ({'symbol': 'saturn_rom_services', 'source': 'bios', 'offset': 0x600, 'size': 0xB00, 'base': 0x06000000},
            {'symbol': 'saturn_rom_services_late', 'source': 'bios', 'offset': 0x1100, 'size': 0x700, 'base': 0x06001100})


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


def regions(identity: DiscIdentity) -> list[dict]:
    """The work-RAM modules a game's own code lives in, which a learned span may cut (`modules`): the first file (from the file itself),
    high work RAM after it and the whole of low work RAM (both from the preparation run's RAM at its end). `offset` is into the source."""
    header = identity.header
    first_bytes = header.first_read_bytes or identity.first_file.size
    high = min(_align(header.first_read_address + first_bytes), HIGH_RAM_END)
    out = [{'symbol': 'game_first_read', 'source': 'first_read', 'base': header.first_read_address, 'size': first_bytes, 'offset': 0}]
    if high < HIGH_RAM_END:
        out.append({'symbol': 'game_high', 'source': 'high_ram', 'base': high, 'size': HIGH_RAM_END - high, 'offset': high - HIGH_RAM})
    out.append({'symbol': 'game_low', 'source': 'low_ram', 'base': LOW_RAM, 'size': LOW_RAM_BYTES, 'offset': 0})
    return out


def _piece(region: dict, first: int, end: int, symbol: str) -> dict:
    return {'symbol': symbol, 'source': region['source'], 'offset': region['offset'] + first - region['base'], 'size': end - first,
            'base': first, 'cut': True}


def file_symbol(placement) -> str:
    """The module name of a placed file of the disc: its address and name, and a checksum that keeps two names apart once cleaned."""
    name = re.sub(r'[^A-Za-z0-9]+', '_', placement.name.split(';')[0]).strip('_').lower()[:40]
    return f'file_{placement.base:08x}_{name}_{zlib.crc32(placement.name.encode("utf-8")):08x}'


def modules(identity: DiscIdentity, roots=(), overlays=(), files=(), entries=(), replaced=None,
            bios_sha256: str = saturn_bios.MPR_17933) -> list[dict]:
    """The function modules. `roots`: the entries a release run of the game found missing (addresses, `discovered_roots`), each given to
    every module that holds it. `overlays`: the spans where the game runs code other than the preparation's end image (`learn_overlays`).

    A span is cut out of the module that held it, so a change there no longer refuses the rest of that module (the engine checks a
    module's code as a whole and drops all of it on one changed word). In its place come one module of the same source (the code there at
    the preparation's end) and one capture module per capture: the code the preparation run sees there when it first reaches the
    capture's entry on or after its field. Several modules over one span are tried in turn; the one whose code matches binds. Each such
    module is marked `cut`: the build leaves one out when the run never entered it by a call (its code only reached by a jump).

    `files`: the disc's other program files, each with the address it runs at (`saturn_files.find`), tried before the RAM images: a
    piece of the game is compiled from the disc whether the preparation run loaded it or not. `entries`: the function entries the
    program's own calls and tables name (`saturn_files.entries`), one list for the first file, then one per item of `files`.

    `replaced`: the game put other code over its first file during the preparation (`saturn_build.replaced_first_file`): the entries found in
    the code there at the end. That code becomes one more module at the same place."""
    header = identity.header
    spans_in = sorted((item['base'], item['base'] + item['size'], item) for item in overlays)
    # The ROM services where MPR-17933 copies them; another BIOS copies its own elsewhere, and they run from what the run learns.
    services = SERVICES if bios_sha256 == saturn_bios.MPR_17933 else ()
    out = [{'symbol': 'saturn_bios', 'source': 'bios', 'base': 0}, *[dict(item) for item in services],
           {'symbol': 'game_ip', 'source': 'ip', 'base': IP_BASE}]
    out += [{'symbol': file_symbol(item), 'source': 'file', 'base': item.base, 'size': len(item.data), 'cut': True} for item in files]
    named = {file_symbol(item): set(found) for item, found in zip(files, entries[1:])}
    for region in regions(identity):
        start, stop = region['base'], region['base'] + region['size']
        inside = [(first, end, item) for first, end, item in spans_in if start <= first and end <= stop]
        if not inside:
            out.append({'symbol': region['symbol'], 'source': region['source'], 'base': start,
                        **({} if region['source'] == 'first_read' else {'offset': region['offset'], 'size': region['size']})})
            continue
        at = start
        for first, end, item in inside:
            if at < first:
                out.append(_piece(region, at, first, f'{region["symbol"]}_{at:08x}'))
            out.append(_piece(region, first, end, f'span_{first:08x}'))
            for capture in item.get('captures', ()):
                out.append({'symbol': f'span_{first:08x}_at_{capture["entry"]:08x}_f{capture["after_field"]}', 'source': 'capture',
                            'entry': capture['entry'], 'base': first, 'size': end - first, 'after_field': capture['after_field'],
                            'cut': True})
            at = end
        if at < stop:
            out.append(_piece(region, at, stop, f'{region["symbol"]}_{at:08x}'))
    if replaced is not None:
        first = regions(identity)[0]
        out.append({'symbol': 'game_first_read_end', 'source': 'high_ram', 'base': first['base'], 'size': min(first['size'], HIGH_RAM_END - first['base']),
                    'offset': first['base'] - HIGH_RAM, 'cut': True})
    wanted = sorted(set(roots))
    for module in out:
        if module['source'] == 'bios' and 'size' not in module:
            first, end = 0, saturn_bios.BIOS_BYTES
        elif module['source'] == 'ip':
            first, end = IP_BASE, IP_BASE + header.ip_size
        elif 'size' not in module:          # the whole first file
            first, end = header.first_read_address, header.first_read_address + (header.first_read_bytes or identity.first_file.size)
        else:
            first, end = module['base'], module['base'] + module['size']
        found = {address for address in wanted if first <= address < end and module['symbol'] != 'game_ip'}
        if module['source'] == 'file':          # what the run met at that address may be another piece's: only the file's own entries
            found = named.get(module['symbol'], set())
        elif module['symbol'] == 'game_first_read_end':
            found = set(replaced)
        elif module['source'] == 'first_read' and entries:
            found |= {address for address in entries[0] if first <= address < end}
        if module['source'] == 'capture':
            found.add(module['entry'])
        if found:
            module['roots'] = sorted(found)
    return out


# An SH-2 address seen through the cache-through mirror is the same code (0x2xxxxxxx is 0x0xxxxxxx uncached).
CACHE_THROUGH = 0x20000000


def discovered_roots(identity: DiscIdentity, misses) -> list[int]:
    """Entries to declare from a release run's restarts that found no native entry (`native_miss ... reason=no-entry`), seen by either
    SH-2; `modules` gives each to every module that holds it. A restart is where native code is re-entered with no native frame left
    (after a return into a caller that ran interpreted, a service point, a fallback): the preparation's calls never name those, so a
    game that never declared them by hand runs from there interpreted."""
    out: set[int] = set()
    table = spans(identity)
    for address in misses:
        address &= ~CACHE_THROUGH
        if address & 1:
            continue
        symbol = next((name for name, (first, end) in table.items() if first <= address < end), None)
        # The IP runs once at start: a few restarts there cost nothing, and a module with roots must compile (the build leaves an
        # IP whose code only passes through out only when it has none).
        if symbol and symbol != 'game_ip':
            out.add(address)
    return sorted(out)


# What a learned span is made of: whole 4 KiB pages, neighbours one page apart joined.
SPAN_PAGE = 0x1000
# The preparation run keeps a slower clock than the release run (one to five fields behind on the routes measured, ledger 8): a capture
# waits that long after the field the release run first saw the change at, so it takes the new code, not the old.
CAPTURE_LAG = 8
CAPTURES_PER_SPAN = 4
CAPTURES_TOTAL = 16                     # the engine's preparation takes at most 16 images
SPAN_REASONS = ('module-mismatch', 'code-write')


def _runs(executed) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for first, end in sorted(executed):
        if out and first <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([first, end])
    return [(first, end) for first, end in out]


def _widen(first: int, end: int, runs, region: tuple[int, int]) -> tuple[int, int]:
    """A span grown until neither edge falls inside a run of code the preparation run executed: the generator follows executed code
    straight on, and stops a build whose executed code runs past its module's end (`No function-native lowering`)."""
    for start, stop in runs:
        if start < first < stop:
            first = start
        if start < end < stop:
            end = stop
    return max(first, region[0]), min(end, region[1])


def learn_overlays(identity: DiscIdentity, rows, previous=(), executed=()) -> list[dict]:
    """The spans where a release run met code other than the module's (`module-mismatch`: an overlay loaded over the preparation's
    image) or left native code because the game wrote into it (`code-write`), from the run's miss rows (`saturn_build.read_run`):
    whole pages around each place, inside the game's work-RAM modules (`regions`), joined with `previous`. Each span that still
    misses gains one capture: its earliest place, from a few fields after the run first met it (`CAPTURE_LAG`). `executed`: the
    preparation run's executed ranges (`saturn_build.executed_ranges`), out of which each span's edges are moved (`_widen`)."""
    limits = [(item['base'], item['base'] + item['size']) for item in regions(identity)]
    pages: dict[tuple[int, int], list] = {}
    for row in rows:
        if row['reason'] not in SPAN_REASONS:
            continue
        address = row['target'] & ~CACHE_THROUGH
        region = next(((first, end) for first, end in limits if first <= address < end), None)
        if address & 1 or region is None:
            continue
        page = address & ~(SPAN_PAGE - 1)
        pages.setdefault((max(page, region[0]), min(page + SPAN_PAGE, region[1])), []).append({**row, 'target': address})
    spans_out = [{'base': item['base'], 'size': item['size'], 'captures': [dict(c) for c in item.get('captures', ())], 'rows': []}
                 for item in previous]
    for (first, end) in sorted(pages):
        spans_out.append({'base': first, 'size': end - first, 'captures': [], 'rows': pages[(first, end)]})
    runs = _runs(executed)
    for item in spans_out:
        region = next(((first, end) for first, end in limits if first <= item['base'] < end), None)
        if region:
            first, end = _widen(item['base'], item['base'] + item['size'], runs, region)
            item['base'], item['size'] = first, end - first
    spans_out.sort(key=lambda item: item['base'])
    joined: list[dict] = []
    for item in spans_out:
        last = joined[-1] if joined else None
        if last and item['base'] <= last['base'] + last['size'] + SPAN_PAGE and _same_region(limits, last['base'], item['base'] + item['size']):
            last['size'] = max(last['size'], item['base'] + item['size'] - last['base'])
            last['captures'] += [c for c in item['captures'] if c not in last['captures']]
            last['rows'] += item['rows']
        else:
            joined.append(item)
    total = sum(len(item['captures']) for item in joined)
    for item in joined:
        if not item['rows'] or len(item['captures']) >= CAPTURES_PER_SPAN or total >= CAPTURES_TOTAL:
            continue
        first = min(item['rows'], key=lambda row: (row['first_field'], -row['hits'], row['target']))
        capture = {'entry': first['target'], 'after_field': first['first_field'] + CAPTURE_LAG}
        if capture not in item['captures']:
            item['captures'].append(capture)
            total += 1
    return [{'base': item['base'], 'size': item['size'], 'captures': item['captures']} for item in joined]


def _same_region(limits, first: int, end: int) -> bool:
    return any(start <= first and end <= stop for start, stop in limits)


# The pad's buttons as the engine reads them.
START, A, B, C, UP, DOWN, LEFT, RIGHT = 0x0800, 0x0400, 0x0100, 0x0200, 0x1000, 0x2000, 0x4000, 0x8000
R = 0x0080
PLAY_FROM = 1800                        # thirty seconds of the game's own start and demo before the first Start
PLAY_STARTS, PLAY_START_EVERY = 6, 200  # the title, the menus and the choices, each on its first answer
PLAY_HELD = (B, A, C, B | RIGHT, A | RIGHT, B | LEFT, C | RIGHT, A | DOWN, B, A | UP, C | LEFT, RIGHT)
PLAY_HELD_EVERY, PLAY_HELD_FOR = 130, 100
PADS_MAX = 32                           # the engine's runner takes no more pulses on one pad


def play_route() -> list[str]:
    """What the preparation and the check run press, the same for every game but those of `saturn_routes` (start:fields:mask): the demo first, then Start several
    times, then each button and direction held in turn. A game that only shows its demo never loads its play code, and that code would
    run interpreted for the player. No Start once the play may have begun: it would pause the game."""
    starts = [(PLAY_FROM + PLAY_START_EVERY * i, 10, START) for i in range(PLAY_STARTS)]
    first = PLAY_FROM + PLAY_START_EVERY * PLAY_STARTS
    held = [(first + PLAY_HELD_EVERY * i, PLAY_HELD_FOR, PLAY_HELD[i % len(PLAY_HELD)]) for i in range(PADS_MAX - PLAY_STARTS)]
    return [f'{field}:{fields}:{mask:04x}' for field, fields, mask in starts + held]     # no 0x: the title's own form (engine's build_title.py)


def inputs(route: list[str]) -> list[str]:
    """The engine's runner's options for a route: `field:fields:mask` the first pad, `2:field:fields:mask` the second one, and
    `port:field:fields:across:down:buttons` a light gun (saturn_guns.py). The engine's build_title.py reads the same forms."""
    options = {2: '--pad', 3: '--pad2', 5: '--gun'}
    return [part for pulse in route for part in (options[pulse.count(':')], pulse[2:] if pulse.count(':') == 3 else pulse)]


# The discs that start through the firmware instead of the direct boot (patch 24: the console past its first setup), each with the reason: a program
# that relies on what the firmware's own boot sets up. Keyed by the header's product and version, the edition the title declares. The firmware's
# own start takes about 670 fields (logo and disc check), so the play route's first Start comes about 19 s into the game instead of 30.
# Empty for now: Panzer Dragoon II called the firmware's change of clock only because its sound timer stopped (patch 25), and starts directly.
FIRMWARE_BOOT: dict[tuple[str, str], str] = {}


# The console each BIOS makes: the SMPC's area code (patch 26: 4 North America, 1 Japan) and the name the title gives the BIOS.
CONSOLES = {'U': (4, 'NTSC-U MPR-17933'), 'J': (1, 'NTSC-J')}


def boot(identity: DiscIdentity, bios_sha256: str = saturn_bios.MPR_17933) -> str:
    """How the disc starts: 'firmware' for the discs of FIRMWARE_BOOT and on a BIOS other than MPR-17933 (the direct boot knows that
    image's layout only), else 'direct' (the engine loads the IP and the first file itself)."""
    firmware = (identity.header.product, identity.header.version) in FIRMWARE_BOOT or saturn_bios.ZONES.get(bios_sha256) != 'U'
    return 'firmware' if firmware else 'direct'


FIRMWARE_FIELDS = 900      # the firmware's logo and Sega's licence screen last about 700 fields (Radiant Silvergun on the Japanese BIOS 1.01), with a margin


def first_game_field(identity: DiscIdentity, bios_sha256: str) -> int:
    """The field from which the pictures of a run are the game's, not the firmware's."""
    return FIRMWARE_FIELDS if boot(identity, bios_sha256) == 'firmware' else 0


def bios_name(bios_sha256: str = saturn_bios.MPR_17933) -> str:
    """The BIOS as the title names it: 'NTSC-U MPR-17933', 'NTSC-J BIOS 1.01'."""
    zone = saturn_bios.ZONES.get(bios_sha256, 'U')
    return CONSOLES[zone][1] if zone == 'U' else f"{CONSOLES[zone][1]} {saturn_bios.SUPPORTED[bios_sha256].split(', ')[-1]}"


def area_code(bios_sha256: str = saturn_bios.MPR_17933) -> int:
    """The SMPC's area code of the console the BIOS makes (the engine's SATURNLLR_SMPC_AREA)."""
    return CONSOLES[saturn_bios.ZONES.get(bios_sha256, 'U')][0]


def manifest(identity: DiscIdentity, frames: int = PREPARE_FRAMES, *, roots=(), overlays=(), files=(), entries=(), replaced=None,
             sound_ranges: list[dict] = (), bios_sha256: str = saturn_bios.MPR_17933, pads: list[str] | None = None) -> dict:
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
        'bios_sha256': bios_sha256,
        'disc': {'product': header.product, 'revision': header.version, 'region': header.area, 'first_read_name': first.name,
                 'first_read_address': header.first_read_address, 'first_read_bytes': first.size,      # the file's own size: what the engine checks the disc against (title.hpp); the load stops at the header's
                 'track_count': len(identity.geometry['tracks'])},
        **({'boot': 'firmware'} if boot(identity, bios_sha256) == 'firmware' else {}),     # patch 24; the direct boot is the engine's default
        'sources': ['src/empty.c'],
        'widescreen': False,
        'prepare': {'frames': frames, 'function_modules': modules(identity, roots, overlays, files, entries, replaced, bios_sha256), 'sound_ranges': list(sound_ranges),
                    'pad': play_route() if pads is None else pads},          # the engine's own preparation plays it (its build_title.py), and keeps it in what makes a capture
        'bios_name': bios_name(bios_sha256),
    }
