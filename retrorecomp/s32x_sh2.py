"""What the two SH-2 of a 32X game were seen to run, and the native runs made from it (docs/SEGA_32X.md).

A probe writes one row for each instruction an interpreter began: the address, its word, how often, and whether it was a delay slot. Both CPUs run the same
code from the same addresses: their rows are added. An address that held several words keeps the one seen most; the others stay with the interpreter, which
is what the guards of the runs do whenever the words are not theirs.
"""
from __future__ import annotations

from pathlib import Path

from . import sh2_chain, sh2_decode
from .core import ConversionError

VIEWS = (0, 1, 6)                       # the top three bits of an address that can hold a run: through the cache, around it, the cache's data array
FILES = 8                               # run files, so that a build uses several cores


def read_rows(path: Path) -> list[tuple[int, int, int, bool]]:
    rows = []
    for line in Path(path).read_text(encoding='ascii').splitlines():
        pc, word, count, slot = line.split()
        rows.append((int(pc, 16), int(word, 16), int(count), slot == '1'))
    return rows


def selection(rows) -> tuple[dict[int, int], set[int]]:
    """The word of each address, and the addresses that are entered (the others are only the delay slot of the one before)."""
    total: dict[tuple[int, int], int] = {}
    entered: set[tuple[int, int]] = set()
    for pc, word, count, slot in rows:
        if pc >> 29 not in VIEWS or pc & 1:
            continue
        total[pc, word] = total.get((pc, word), 0) + count
        if not slot:
            entered.add((pc, word))
    words: dict[int, int] = {}
    for (pc, word), count in sorted(total.items()):
        if pc not in words or count > total[pc, words[pc]]:
            words[pc] = word
    plain = {pc for pc, word in words.items() if (pc, word) in entered and sh2_decode.decode(word) is not None}
    return words, plain


def generate(folder: Path, rows) -> dict:
    """`runs<n>.c` and `install.c` in `folder`, and what they hold."""
    words, plain = selection(rows)
    if not plain:
        raise ConversionError('No SH-2 instruction was observed: there is nothing to translate.')
    runs = sh2_chain.write(folder, words, plain, sh2_chain.core_cases(), FILES)
    return {'sh2_instructions': len(plain), 'sh2_runs': runs, 'sh2_addresses_with_several_words': len({(pc, word) for pc, word, _, _ in rows}) - len({pc for pc, *_ in rows})}


def sources() -> list[str]:
    return [f'sh2/runs{i}.c' for i in range(FILES)] + ['sh2/install.c']
