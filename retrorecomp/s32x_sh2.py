"""What the two SH-2 of a 32X game were seen to run, and the native runs made from it (docs/SEGA_32X.md).

A probe writes one row for each instruction an interpreter began: the address, its word, how often, whether it was a delay slot and which bytes its cache line
held then. Both CPUs run the same code from the same addresses: their rows are added.

A line may have held several codes: routines loaded over each other in SDRAM or in the cache's data array, code that rewrites itself. Each content is kept whole,
the one that ran most in the first set of words, the others in further sets (`sh2_chain.write`, images). Outside the data array two contents that never disagree
on a word that ran are one: what differs is data. Code run around the cache keeps the word seen most at each address; whatever is in no set is interpreted.

What was seen also says where more code is: the other side of its branches, what comes after, the calls whose address it loads (`followed`). It is added as code that
never ran: the runs compare the words in place before they are used, whoever found them.
"""
from __future__ import annotations

from pathlib import Path

from . import s32x, sh2_chain, sh2_decode
from .core import ConversionError

AROUND = 1                              # the top three bits of an address seen around the cache; 0 is through it
ARRAY = 0xC0000000
FILES = 8                               # run files, so that a build uses several cores
FOLLOWED = 0xFFFFFFFF                   # the content of a line nobody saw: the cartridge's own words


def read_rows(path: Path) -> list[tuple[int, int, int, bool, int]]:
    rows = []
    for text in Path(path).read_text(encoding='ascii').splitlines():
        pc, word, count, slot, line = text.split()
        rows.append((int(pc, 16), int(word, 16), int(count), slot == '1', int(line, 16)))
    return rows


def _entered(words: dict[int, int], rows) -> set[int]:
    """The addresses entered as instructions (the others are only the delay slot of the one before)."""
    return {pc for pc, word, _, slot, _ in rows if not slot and words.get(pc) == word and sh2_decode.decode(word) is not None}


def followed(rows, data: bytes) -> list[tuple[int, int, int, bool, int]]:
    """Rows of no run for the code that the code seen leads to, in the cartridge and in the part of it that the boot copies to SDRAM."""
    header = s32x.module_header(data)
    if header is None:
        return []
    copied = s32x.SDRAM_BASE + header.destination

    def word(pc: int) -> int | None:
        at = pc & 0x1fffffff
        if pc >> 29 > AROUND or pc & 1:
            return None
        if s32x.ROM_BASE <= at < s32x.ROM_BASE + len(data) - 1:
            at -= s32x.ROM_BASE
        elif copied <= at < copied + header.length - 1 and header.source + at - copied < len(data) - 1:
            at += header.source - copied
        else:
            return None
        return data[at] << 8 | data[at + 1]

    seen = {(pc, word_, slot) for pc, word_, _, slot, _ in rows}
    todo = [pc for pc, code, slot in seen if not slot and word(pc) == code]
    found: dict[tuple[int, bool], int] = {}
    while todo:
        pc = todo.pop()
        code = word(pc)
        op = sh2_decode.decode(code) if code is not None else None
        if op is None or (pc, False) in found:
            continue
        found[pc, False] = code
        if op.name in ('BRA', 'BSR', 'BT', 'BF', 'BT_S', 'BF_S'):
            todo.append(pc + 4 + op.disp & 0xffffffff)
        if op.name == 'MOV_L_PC':                                       # a call through the register this loads, a few instructions later
            at = (pc & ~3) + 4 + op.disp
            high, low = word(at), word(at + 2)
            if high is not None and low is not None:
                for later in range(pc + 2, pc + 24, 2):
                    call = sh2_decode.decode(word(later) or 0)
                    if call and call.name in ('JSR', 'JMP') and op.rn in (call.rn, call.rm):
                        todo.append(high << 16 | low)
                        break
        if op.delayed and (slot := word(pc + 2)) is not None:
            found[pc + 2, True] = slot
        if op.name not in ('BRA', 'RTS', 'JMP', 'BRAF', 'RTE'):
            todo.append(pc + (4 if op.delayed else 2))
    return [(pc, code, 0, slot, FOLLOWED) for (pc, slot), code in sorted(found.items()) if (pc, code, slot) not in seen]


def selection(rows) -> tuple[dict[int, int], set[int]]:
    """The word seen most at each address, and the addresses that are entered: what is not told apart by line."""
    rows = [row for row in rows if row[0] >> 29 == AROUND and not row[0] & 1]
    total: dict[tuple[int, int], int] = {}
    for pc, word, count, _, _ in rows:
        total[pc, word] = total.get((pc, word), 0) + count
    words: dict[int, int] = {}
    for (pc, word), count in sorted(total.items()):
        if pc not in words or count > total[pc, words[pc]]:
            words[pc] = word
    return words, _entered(words, rows)


def _line_codes(contents) -> list[tuple[dict[int, int], list]]:
    """The codes one line held, the one that ran most first: (its words, its rows)."""
    codes: list[tuple[dict[int, int], list]] = []
    for content in sorted(contents.values(), key=lambda content: -sum(row[2] for row in content)):
        words: dict[int, int] = {}
        for row in sorted(content, key=lambda row: row[2]):             # contents no longer told apart may disagree: the word seen most stays
            words[row[0]] = row[1]
        for known, kept in codes:
            alike = known == words if content[0][0] >> 12 == ARRAY >> 12 else all(known.get(pc, word) == word for pc, word in words.items())
            if alike:
                known.update(words)
                kept.extend(content)
                break
        else:
            codes.append((words, list(content)))
    return sorted(codes, key=lambda code: -sum(row[2] for row in code[1]))


def images(rows) -> list[tuple[dict[int, int], set[int]]]:
    """The sets of words of the code run through the cache and from its data array."""
    lines: dict[int, dict[int, list]] = {}
    for row in rows:
        if (row[0] >> 12 == ARRAY >> 12 or row[0] >> 29 == 0) and not row[0] & 1:
            lines.setdefault(row[0] & ~15, {}).setdefault(row[4], []).append(row)
    sets: list[tuple[dict[int, int], set[int]]] = [({}, set())] if lines else []
    for line in sorted(lines):
        for rank, (words, content) in enumerate(_line_codes(lines[line])):
            if rank == len(sets):
                sets.append(({}, set()))
            sets[rank][0].update(words)
            sets[rank][1].update(_entered(words, content))
    return sets + _pairs(rows, sets)


def _pairs(rows, sets) -> list[tuple[dict[int, int], set[int]]]:
    """A delay slot that is the first word of a line belongs to a branch whose line may have had any content: the pairs that no set holds, each where it fits."""
    array = {row[:2] for row in rows if row[0] >> 12 == ARRAY >> 12 or row[0] >> 29 == 0}
    wanted = {(pc, word) for pc, word, _, slot, _ in rows if slot and (pc >> 12 == ARRAY >> 12 or pc >> 29 == 0) and not pc & 15}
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


def generate(folder: Path, rows, data: bytes = b'') -> dict:
    """`runs<n>.c` and `install.c` in `folder`, and what they hold. `data`: the cartridge, to follow the code seen."""
    more = followed(rows, data)
    rows = [*rows, *more]
    words, plain = selection(rows)
    sets = images(rows)
    if sets:
        words |= sets[0][0]
        plain |= sets[0][1]
    if not plain:
        raise ConversionError('No SH-2 instruction was observed: there is nothing to translate.')
    runs = sh2_chain.write(folder, words, plain, sh2_chain.core_cases(), FILES, sets[1:])
    return {'sh2_instructions_followed': sum(not slot for _, _, _, slot, _ in more), 'sh2_instructions': len(plain) + sum(len(entered) for _, entered in sets[1:]), 'sh2_runs': runs, 'sh2_further_sets': max(0, len(sets) - 1),
            'sh2_instructions_in_further_sets': sum(len(entered) for _, entered in sets[1:])}


def sources() -> list[str]:
    return [f'sh2/runs{i}.c' for i in range(FILES)] + ['sh2/install.c']
