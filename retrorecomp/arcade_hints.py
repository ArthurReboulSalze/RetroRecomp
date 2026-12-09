"""The hints of the player's own game (F12) for the machines on the arcade player: from the private records to the document `ArcadeMachine.merge` takes.

The format is native/arcade_player/arcade_hints.h's, the same for every machine of the player. The rows have no provenance: they are used by one conversion, which checks the
native code against its fresh reference, are never written into the library's observations and are never shared (the Capcom boards' rule).
"""
from __future__ import annotations

from .feedback import records

ROM, PLACE, SOUND_RAM = 14, 15, 16
KINDS = frozenset({ROM, PLACE, SOUND_RAM})


def document(system: str, identity: str, places: tuple[str, ...]) -> dict:
    """{name: {'rows': [...]}} or {name: {'rom': [...], 'ram': [...]}}, as `write_observed` gives them. `places`: the document's name of each processor of the board's
    `cpus()`, '' for one that gives none. A row that cannot be one of these is left out: another board revision, a damaged record."""
    found: dict = {}
    for row in sorted(records(system, identity)):
        processor, region = row.auxiliary >> 24, row.auxiliary & 0xffffff
        name = places[processor] if processor < len(places) else ''
        if not name:
            continue
        if row.kind == PLACE and region and not row.address & 1 and len(row.data) in (2, 4, 6, 8, 10):
            found.setdefault(name, {}).setdefault('rows', []).append({'region': region, 'offset': row.address, 'words': row.data.hex(), 'times': 0})
        elif row.kind == ROM and not region:
            found.setdefault(name, {}).setdefault('rom', []).append(row.address)
        elif row.kind == SOUND_RAM and not region and row.address < 0x10000 and len(row.data) == 4:
            found.setdefault(name, {}).setdefault('ram', []).append({'address': row.address, 'bytes': row.data.hex()})
    return found
