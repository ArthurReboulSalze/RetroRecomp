"""Static candidates of a PlayStation game: code found on the player's disc before a route runs it (trial, 28 November 2026).

A game's code images are placed from the player's own run, never from a per-game table: the boot executable at its header's
address, and every other file of the disc small enough to be code (its raw bytes, and each gzip member inside it, inflated) at the
address its observed words agree on (a run of at least `RUN_WORDS` consecutive observed words found once in the image votes for
the difference between its RAM address and its place). Nothing is placed without observed evidence.

In a placed image a walk follows the R3000A's control flow from the observed addresses the image holds and from the words of the
image that point to a function prologue of the image (`addiu sp,sp,-n`): fall-through, branches and their targets, `j`, `jal` (and
the return after its delay slot), stopping at `jr`; after `jr $ra` the next function is taken to start behind the delay slot (data
that follows the last function is walked too: a candidate the guard never runs, but it costs code). What the walk reaches and no route ran is a candidate: it becomes a native step
like an observed word (guarded by the word the CPU fetches, so a candidate that is not the code there is never executed), is counted
apart, and is never shared or recorded as a path: no route ran it.
"""
from __future__ import annotations

import struct
import time
import zlib
from collections import Counter
from pathlib import Path

from . import psx_disc, psx_native

RUN_WORDS = 8                          # observed words in a row that place an image
FILE_LIMIT = 8 << 20                   # a larger file is data (a volume, movies, music), not searched
INFLATE_LIMIT = 4 << 20                # a gzip member larger than this is not an overlay
IMAGE_LIMIT = 64                       # images searched at most
RAM_BYTES = 0x200000
SKIPPED_EXTENSIONS = ('.STR', '.XA', '.DA', '.MOV', '.PSS', '.AV')


def _gzip_members(data: bytes):
    at = data.find(b'\x1f\x8b\x08')
    while at >= 0:
        d = zlib.decompressobj(31)
        try:
            out = d.decompress(data[at:], INFLATE_LIMIT)
        except zlib.error:
            out = None
        if out is not None and d.eof and len(out) >= 4 * RUN_WORDS:
            yield at, out
        at = data.find(b'\x1f\x8b\x08', at + 1)


def disc_images(path, index: int = 0) -> list[tuple[str, int | None, bytes]]:
    """(name, physical load address or None, bytes) of every candidate code image of one disc."""
    disc = psx_disc.open_disc(path, index)
    try:
        iso = psx_disc.Iso9660(disc)
        ident = psx_disc.identity(disc)
        boot = iso.read(iso.find(ident.boot), FILE_LIMIT)
        images = [(ident.boot, ident.exe.load & 0x1FFFFFFF, boot[0x800:0x800 + ident.exe.size])]

        def walk(entry, prefix=''):
            for child in iso.listdir(entry):
                name = prefix + child.name
                if child.directory:
                    walk(child, name + '/')
                    continue
                if len(images) >= IMAGE_LIMIT or not 4 * RUN_WORDS <= child.size <= FILE_LIMIT:
                    continue
                if name.upper().split(';')[0].endswith(SKIPPED_EXTENSIONS) or name.upper().split(';')[0] == ident.boot.upper():
                    continue
                data = iso.read(child, FILE_LIMIT)
                images.append((name, None, data))
                for at, out in _gzip_members(data):
                    if len(images) < IMAGE_LIMIT:
                        images.append((f'{name}+{at:#x}.gz', None, out))

        walk(iso.root)
        return images
    finally:
        disc.close()


def _observed_runs(pairs) -> list[tuple[int, bytes]]:
    """(address, bytes) of the runs of at least RUN_WORDS consecutive observed addresses, their most run words."""
    best: dict[int, tuple[int, int]] = {}
    for (address, word), seen in pairs.items():
        if address < RAM_BYTES and (address not in best or seen.count > best[address][0]):
            best[address] = (seen.count, word)
    addresses = sorted(best)
    runs, i = [], 0
    while i < len(addresses):
        j = i
        while j + 1 < len(addresses) and addresses[j + 1] == addresses[j] + 4 and j - i < 15:
            j += 1
        if j - i + 1 >= RUN_WORDS:
            runs.append((addresses[i], b''.join(struct.pack('<I', best[a][1]) for a in addresses[i:j + 1])))
        i = j + 1
    return runs


def place(images, pairs) -> list[tuple[str, int, bytes]]:
    """The images whose load address is known: the boot executable's, and each other's by the votes of the observed runs."""
    runs = _observed_runs(pairs)
    placed = []
    for name, load, data in images:
        if load is None:
            votes: Counter = Counter()
            for address, needle in runs:
                at = data.find(needle)
                if at >= 0 and at % 4 == 0 and data.find(needle, at + 4) < 0:
                    votes[address - at] += len(needle) // 4
            if not votes:
                continue
            load = votes.most_common(1)[0][0]
        if 0 <= load and load + len(data) <= RAM_BYTES:
            placed.append((name, load, data[:len(data) & ~3]))
    return placed


def _is_prologue(word: int) -> bool:
    return word >> 16 == 0x27BD and word & 0x8000 != 0      # addiu sp, sp, -n


def walk_image(load: int, data: bytes, roots, table) -> set:
    """The addresses the control flow reaches in one image from `roots` (physical addresses of the image)."""
    end = load + len(data)
    words = struct.unpack(f'<{len(data) // 4}I', data)

    def word_at(address: int) -> int:
        return words[(address - load) >> 2]

    todo = [r for r in roots if load <= r < end]
    for word in words:                      # function pointers held by the image: tables, callbacks
        if word & 0x1F000000 == 0 and word >> 29 == 4:
            target = word & 0x1FFFFFFF
            if load <= target < end and not target & 3 and _is_prologue(word_at(target)):
                todo.append(target)
    seen: set = set()
    while todo:
        address = todo.pop()
        while load <= address < end and address not in seen:
            word = word_at(address)
            if table.name(word) == 'INTERRUPT':
                break
            seen.add(address)
            op, rs, funct = word >> 26, (word >> 21) & 31, word & 63
            delay = address + 4
            after = []
            stop = False
            if op in (2, 3):
                target = (((address + 4) & 0xF0000000) | ((word & 0x03FFFFFF) << 2)) & 0x1FFFFFFF
                after.append(target)
                stop = op == 2
            elif op == 0 and funct in (8, 9):
                stop = funct == 8
            elif op in (1, 4, 5, 6, 7) or (op in (16, 17, 18, 19) and rs == 8):
                offset = word & 0xFFFF
                offset -= 0x10000 if offset & 0x8000 else 0
                after.append(address + 4 + (offset << 2))
            else:
                address += 4
                continue
            if delay < end and table.name(word_at(delay)) != 'INTERRUPT':
                seen.add(delay)
            todo.extend(after)
            if word == 0x03E00008:          # jr $ra: functions lie one after the other, so the next one starts after the delay slot
                todo.append(delay + 4)
            if stop:
                break
            address = delay + 4
    return seen


COUNTED_AS = ('candidates are native steps guarded by the fetched word; they are never counted as executed or observed, never '
              'recorded or shared as paths; the native and interpreted counts are of instructions run')


def add_candidates(path, pairs: dict, cpu_c, *, discs: int = 1, emit=print) -> dict:
    """The option « static discovery » of a conversion: add the candidates to `pairs` (placement and roots from the words already
    in it) and return the report's `static_discovery` block. A disc the pass cannot read is said and the conversion goes on without."""
    started = time.perf_counter()
    try:
        table = psx_native.handlers(Path(cpu_c).read_text(encoding='utf-8'))
        found, facts = candidates(path, pairs, table, discs=discs)
    except (psx_disc.DiscError, psx_native.NativeError, OSError, ValueError, zlib.error) as error:
        emit(f'PlayStation: static discovery refused ({error}); the conversion goes on without it.')
        return {'enabled': True, 'refused': str(error), 'candidates': 0}
    pairs.update(found)
    emit(f'PlayStation: static discovery added {len(found):,} candidate instructions from {len(facts["placed"])} code images '
         'of the disc (never counted as run until a route runs them).')
    return {'enabled': True, 'level': 'walk with the next function after jr $ra', 'counted_as': COUNTED_AS,
            'seconds': round(time.perf_counter() - started, 1), **facts}


def candidates(path, pairs: dict, table, *, discs: int = 1) -> tuple[dict, dict]:
    """The static candidates of a game beyond `pairs` (the observed ones), as pairs for psx_native.write (count 0, their image's
    rank), and the facts of the search: images found, placed (name, address, bytes, observed words, roots, new words)."""
    out: dict = {}
    facts: dict = {'images_found': 0, 'placed': []}
    rank = 0
    for index in range(discs):
        images = disc_images(path, index)
        facts['images_found'] += len(images)
        for name, load, data in place(images, pairs):
            rank += 1
            end = load + len(data)
            words = struct.unpack(f'<{len(data) // 4}I', data)
            roots = [a for (a, w) in pairs if load <= a < end and words[(a - load) >> 2] == w]
            reached = walk_image(load, data, roots, table)
            new = 0
            for address in sorted(reached):
                key = (address, words[(address - load) >> 2])
                if key not in pairs and key not in out:
                    out[key] = psx_native.Observed(0, False, rank)
                    new += 1
            facts['placed'].append({'image': name, 'load': load, 'bytes': len(data), 'observed_in': len(roots), 'new': new})
    facts['candidates'] = len(out)
    return out, facts
