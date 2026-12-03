"""What the two SH-2 of a 32X game were seen to run, and the native runs made from it (docs/SEGA_32X.md).

A probe writes one row for each instruction an interpreter began: the address, its word, how often, whether it was a delay slot and, in the cache's data
array, which bytes the whole line held then. Both CPUs run the same code from the same addresses: their rows are added.

An address of the cartridge or of SDRAM that held several words keeps the one seen most; the others stay with the interpreter, which is what the guards of the
runs do whenever the words are not theirs. In the data array games load small routines over each other: there each content of a line is kept whole, the one
seen most in the first set of words, the others in further sets (`sh2_chain.write`, images).
"""
from __future__ import annotations

from pathlib import Path

from . import sh2_chain, sh2_decode
from .core import ConversionError

VIEWS = (0, 1)                          # the top three bits of an address outside the data array that can hold a run: through the cache, around it
ARRAY = 0xC0000000
FILES = 8                               # run files, so that a build uses several cores


def read_rows(path: Path) -> list[tuple[int, int, int, bool, int]]:
    rows = []
    for text in Path(path).read_text(encoding='ascii').splitlines():
        pc, word, count, slot, line = text.split()
        rows.append((int(pc, 16), int(word, 16), int(count), slot == '1', int(line, 16)))
    return rows


def _entered(words: dict[int, int], rows) -> set[int]:
    """The addresses entered as instructions (the others are only the delay slot of the one before)."""
    return {pc for pc, word, _, slot, _ in rows if not slot and words.get(pc) == word and sh2_decode.decode(word) is not None}


def selection(rows) -> tuple[dict[int, int], set[int]]:
    """Outside the data array: the word of each address, and the addresses that are entered."""
    rows = [row for row in rows if row[0] >> 29 in VIEWS and not row[0] & 1]
    total: dict[tuple[int, int], int] = {}
    for pc, word, count, _, _ in rows:
        total[pc, word] = total.get((pc, word), 0) + count
    words: dict[int, int] = {}
    for (pc, word), count in sorted(total.items()):
        if pc not in words or count > total[pc, words[pc]]:
            words[pc] = word
    return words, _entered(words, rows)


def images(rows) -> list[tuple[dict[int, int], set[int]]]:
    """The data array's sets of words: each line's contents by how much they ran. Two contents whose code that ran is the same are one."""
    lines: dict[int, dict[int, list]] = {}
    for row in rows:
        if row[0] >> 12 == ARRAY >> 12 and not row[0] & 1:
            lines.setdefault(row[0] & ~15, {}).setdefault(row[4], []).append(row)
    sets: list[tuple[dict[int, int], set[int]]] = []
    for line in sorted(lines):
        merged: dict[tuple, list] = {}
        for content in lines[line].values():
            merged.setdefault(tuple(sorted({(pc, word) for pc, word, *_ in content})), []).extend(content)
        for rank, code in enumerate(sorted(merged, key=lambda code: (-sum(row[2] for row in merged[code]), code))):
            if rank == len(sets):
                sets.append(({}, set()))
            sets[rank][0].update(dict(code))
            sets[rank][1].update(_entered(dict(code), merged[code]))
    return sets + _pairs(rows, sets)


def _pairs(rows, sets) -> list[tuple[dict[int, int], set[int]]]:
    """A delay slot that is the first word of a line belongs to a branch whose line may have had any content: the pairs that no set holds, each where it fits."""
    array = {row[:2] for row in rows if row[0] >> 12 == ARRAY >> 12}
    wanted = {(pc, word) for pc, word, _, slot, _ in rows if slot and pc >> 12 == ARRAY >> 12 and not pc & 15}
    extra: list[tuple[dict[int, int], set[int]]] = []
    for pc, word in sorted(wanted):
        branches = sorted(code for at, code in array if at == pc - 2 and (op := sh2_decode.decode(code)) and op.delayed)
        for branch in branches[:1]:                                     # one is enough: the branch is done when its slot is entered
            if any(words.get(pc) == word and (op := sh2_decode.decode(words.get(pc - 2, 0))) and op.delayed and pc - 2 in entered for words, entered in sets):
                continue
            place = next((words for words in extra if pc not in words[0] and pc - 2 not in words[0] and pc + 2 not in words[0] and pc - 4 not in words[0]), None)
            if place is None:
                extra.append(place := ({}, set()))
            place[0].update({pc - 2: branch, pc: word})
            place[1].add(pc - 2)
    return extra


def generate(folder: Path, rows) -> dict:
    """`runs<n>.c` and `install.c` in `folder`, and what they hold."""
    words, plain = selection(rows)
    array = images(rows)
    if array:
        words |= array[0][0]
        plain |= array[0][1]
    if not plain:
        raise ConversionError('No SH-2 instruction was observed: there is nothing to translate.')
    runs = sh2_chain.write(folder, words, plain, sh2_chain.core_cases(), FILES, array[1:])
    outside = [row for row in rows if row[0] >> 29 in VIEWS]
    return {'sh2_instructions': len(plain) + sum(len(entered) for _, entered in array[1:]), 'sh2_runs': runs, 'sh2_data_array_sets': len(array),
            'sh2_addresses_with_several_words': len({row[:2] for row in outside}) - len({row[0] for row in outside})}


def sources() -> list[str]:
    return [f'sh2/runs{i}.c' for i in range(FILES)] + ['sh2/install.c']
