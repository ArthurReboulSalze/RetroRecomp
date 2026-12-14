"""Authored gameplay routes for exact Super FX cartridges (host inputs only).

The random extended route never leaves the menus of some Super FX games, so a
conversion at the Extended level and above also replays the authored routes of
the exact ROM (SHA-256) when this table holds it: one route named ``authored``
for most games, more than one where a game has a mode the first route does not
play (Stunt Race FX adds ``authored-2p``, its two-controller Battle Trax; each
route is its own scenario, with its own script hash). A route is a list of controller
states for the headless host (``--input-script``, ``frame p1 p2`` decimal SNES
masks, see ``random_routes.SNES_BITS``): no guest memory or code is patched and
no ROM byte is stored here. The same script drives the native export and its
reference run, and ``tools/snes_packed_check.py`` regenerates it from the ROM
identity of the report.

Events are ``(frame, p1, p2)`` or ``('rep', first_frame, period, count,
((offset, p1, p2), ...))``, a block repeated ``count`` times every ``period``
frames. Each entry says what the route reaches ('reaches'); the routes were
written by hand against the exports of 26 October 2026 and checked with
pictures (docs/SNES_SUPERFX.md). A route proves host inputs reach that game
state in the export; it does not prove gameplay is correct.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re

from . import snes_rows

LINE_LIMIT = 4096  # the 16-bit replay holds this many lines (random_routes.CONSOLE16_LINE_LIMIT)
# A scenario name is also a file name (``<name>-inputs.txt``) and a report key: it must be
# unique among the scenarios of a conversion (the probe names and the random routes' ``long-N``).
SCENARIO_NAME = re.compile('[a-z][a-z0-9]*(-[a-z0-9]+)*')
LONG_ROUTE_NAME = re.compile('long-[0-9]+')
RESERVED_SCENARIOS = frozenset({'demo', 'play', 'advanced', 'early-start', 'menu-confirm'})

ROUTES = snes_rows.ROUTES


def expand(events) -> tuple:
    """The flat ``(frame, p1, p2)`` list of a route, validated."""
    flat = []
    for item in events:
        if item and item[0] == 'rep':
            _, first, period, count, body = item
            flat.extend((first + step * period + offset, p1, p2)
                        for step in range(count) for offset, p1, p2 in body)
        else:
            flat.append(tuple(item))
    previous = -1
    for frame, p1, p2 in flat:
        if (not all(type(value) is int for value in (frame, p1, p2)) or frame <= previous
                or not 0 <= p1 <= 0xffff or not 0 <= p2 <= 0xffff):
            raise ValueError('Invalid authored route event.')
        previous = frame
    if not flat or len(flat) > LINE_LIMIT:
        raise ValueError('Invalid authored route length.')
    return tuple(flat)


@dataclass(frozen=True)
class AuthoredRoute:
    """The same interface as ``random_routes.Route`` for the scenarios and reports."""
    sha256: str
    title: str
    frames: int
    events: tuple
    reaches: str
    name: str = 'authored'
    console: str = 'snes'
    continues_from: None = None

    def script(self) -> str:
        return ''.join(f'{frame} {p1} {p2}\n' for frame, p1, p2 in self.events)

    def script_sha256(self) -> str:
        return hashlib.sha256(self.script().encode('ascii')).hexdigest()

    def metadata(self) -> dict:
        return {'scenario': self.name, 'kind': 'authored', 'frames': self.frames,
                'steps': len(self.events), 'rom_sha256': self.sha256, 'title': self.title,
                'reaches': self.reaches, 'script_sha256': self.script_sha256(),
                'continues_from': None, 'generator': 'snes_routes.authored_routes'}


def route_entries(sha256: str) -> tuple:
    """The route entries of an exact ROM: a table value is one entry (route
    ``authored``) or a tuple of entries, each naming its own scenario."""
    value = ROUTES.get(sha256)
    if value is None:
        return ()
    return (value,) if isinstance(value, dict) else tuple(value)


def authored_routes(sha256: str) -> tuple:
    """The authored routes of this exact ROM, in table order (each its own
    scenario, names unique), or an empty tuple."""
    routes, names = [], set()
    entries = route_entries(sha256)
    for entry in entries:
        name = entry.get('name', 'authored' if len(entries) == 1 else None)
        if (not isinstance(name, str) or SCENARIO_NAME.fullmatch(name) is None
                or name in RESERVED_SCENARIOS or LONG_ROUTE_NAME.fullmatch(name)):
            raise ValueError(f'Invalid authored route scenario name: {name!r}.')
        if name in names:
            raise ValueError(f'Duplicate authored route scenario name: {name}.')
        names.add(name)
        events = expand(entry['events'])
        if events[-1][0] >= entry['frames']:
            raise ValueError('An authored route must end before its last frame.')
        routes.append(AuthoredRoute(sha256, entry['title'], entry['frames'], events, entry['reaches'], name))
    return tuple(routes)
