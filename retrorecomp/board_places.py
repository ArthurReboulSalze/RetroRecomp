"""The places interpreted instructions ran on an arcade board, merged from run to run: one neutral copy for the boards on `m68000_boards` and `z80_boards`.

A board's `..._write_observed` gives them by processor: rows of each 68000 (region, offset, words, and how many times), bytes of each Z80's RAM, and offsets of a
banked Z80's ROM. The next conversion pass translates what is here.
"""
from __future__ import annotations


def _keep(kept: list, fresh, key: tuple[str, ...]) -> bool:
    """The rows not kept yet, in the order they come. Whether there was one."""
    seen, changed = {tuple(row[name] for name in key) for row in kept}, False
    for row in fresh:
        if (mark := tuple(row[name] for name in key)) not in seen:
            seen.add(mark); kept.append(dict(row)); changed = True
    return changed


def merge(known: dict, new: dict, processors: tuple[str, ...], sounds: tuple[str, ...] = ('z80',)) -> bool:
    """Adds to `known` what `new` saw more. `processors`: the names of the 68000, `sounds` those of the Z80; a missing one is created in `known` and accepted in `new`."""
    changed = False
    for name in processors:
        changed |= _keep(known.setdefault(name, {'rows': []})['rows'], new.get(name, {}).get('rows', ()), ('region', 'offset', 'words'))
    for name in sounds:
        kept, seen = known.setdefault(name, {'rom': [], 'ram': []}), new.get(name, {})
        for offset in seen.get('rom', ()):
            if offset not in kept['rom']:
                kept['rom'].append(offset); changed = True
        changed |= _keep(kept['ram'], seen.get('ram', ()), ('address', 'bytes'))
    return changed
