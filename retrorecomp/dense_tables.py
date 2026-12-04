"""Dense lookup tables in generated C, as small as their values allow (table slimming, 1.15.0; idea from popcar2's SNES ROM map).

A generator that maps every position of a ROM (a byte, a 68000 word, a dispatch slot) to a number (a step, a function, 0 for
none) writes that map with `dense_map`. The map is written in one of two layouts:

* **flat**: one array of the narrowest unsigned type that holds every value (`uint8_t`, `uint16_t` or `uint32_t`);
* **paged**: pages of 2^k entries of that type, each distinct page written once, every empty page pointing to one shared zero
  page, and a table of page pointers. A read costs one load more, so it is chosen only when it saves at least a quarter of the
  flat size (`PAGED_SAVING`), which happens when long runs of the ROM hold data or repeat.

The output depends only on the values: the same input gives the same text, byte for byte (the object cache and the identity of a
delivered executable rely on it). The C emitters inside the recompilers apply the same rule through `native/dense_table_emit.h`;
`tests/test_dense_tables.py` checks that the two choose the same layout and write the same text on the same input.

    table = dense_map('rom_map', values)
    text += table.text                     # the declarations
    ... f'{table.reader}(offset >> 1)' ... # an expression reading entry i (no bound check: the caller checks i < length)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

TYPES = ((0xFF, 'uint8_t', 1), (0xFFFF, 'uint16_t', 2), (0xFFFFFFFF, 'uint32_t', 4))
PAGE_BITS = range(6, 13)          # pages of 64 to 4,096 entries
POINTER_BYTES = 8                 # a page pointer on the 64-bit hosts the games are built for
PAGED_SAVING = 0.25               # paged only when it is at least this much smaller than flat
PER_LINE = 32                     # values per line of the generated text


def narrowest(maximum: int) -> tuple[str, int]:
    """The C type and its size in bytes of the narrowest unsigned type holding 0..maximum."""
    if maximum < 0:
        raise ValueError('a dense map holds unsigned values')
    for limit, name, size in TYPES:
        if maximum <= limit:
            return name, size
    raise ValueError(f'{maximum} does not fit 32 bits')


@dataclass(frozen=True)
class DenseMap:
    name: str
    length: int
    ctype: str
    layout: str            # 'flat' or 'paged'
    page_bits: int         # 0 when flat
    pages: int             # pages in the pointer table (0 when flat)
    distinct_pages: int    # pages written, the zero page included (0 when flat)
    bytes: int             # the data's size in the executable: values, pages and pointers
    flat_bytes: int        # what the flat layout would take
    text: str              # the C declarations

    @property
    def reader(self) -> str:
        """The name of the C function that reads entry i: `name_at(i)`."""
        return f'{self.name}_at'


def _lines(values) -> str:
    values = list(values)
    return ',\n'.join(','.join(map(str, values[i:i + PER_LINE])) for i in range(0, len(values), PER_LINE))


def _paged_size(values: Sequence[int], bits: int, size: int) -> tuple[int, int, int]:
    """(bytes, pages, distinct pages) of the paged layout with pages of 2^bits entries."""
    page = 1 << bits
    count = (len(values) + page - 1) >> bits
    distinct = set()
    for index in range(count):
        chunk = tuple(values[index * page:(index + 1) * page])
        distinct.add(chunk + (0,) * (page - len(chunk)) if any(chunk) else ())
    distinct.add(())                                   # the zero page is always written
    return len(distinct) * page * size + count * POINTER_BYTES, count, len(distinct)


def choose(values: Sequence[int]) -> tuple[str, int, int]:
    """(ctype, page bits or 0 for flat, data bytes): the layout `dense_map` writes for these values."""
    ctype, size = narrowest(max(values, default=0))
    flat = max(len(values), 1) * size
    best = (flat, 0)
    for bits in PAGE_BITS:
        if len(values) <= 2 << bits:                   # fewer than two pages: paging cannot pay
            break
        total = _paged_size(values, bits, size)[0]
        if total < best[0]:
            best = (total, bits)
    if best[1] and best[0] > flat * (1 - PAGED_SAVING):
        best = (flat, 0)
    return ctype, best[1], best[0]


def dense_map(name: str, values: Sequence[int]) -> DenseMap:
    """The C text of a constant map from 0..len(values)-1 to values, and the name of its reader (see the module's comment)."""
    values = list(values)
    if any(not isinstance(value, int) or isinstance(value, bool) for value in values):
        raise TypeError('a dense map holds whole numbers')
    ctype, bits, total = choose(values)
    size = narrowest(max(values, default=0))[1]
    flat_bytes = max(len(values), 1) * size
    if not bits:
        text = (f'static const {ctype} {name}[{max(len(values), 1)}]={{\n{_lines(values) or "0"}\n}};\n'
                f'static inline uint32_t {name}_at(uint32_t i){{return {name}[i];}}\n')
        return DenseMap(name, len(values), ctype, 'flat', 0, 0, 0, total, flat_bytes, text)
    page = 1 << bits
    count = (len(values) + page - 1) >> bits
    seen: dict[tuple, str] = {(): f'{name}_zero'}
    parts = [f'static const {ctype} {name}_zero[{page}]={{0}};\n']
    pointers = []
    for index in range(count):
        chunk = tuple(values[index * page:(index + 1) * page])
        if not any(chunk):
            pointers.append(f'{name}_zero')
            continue
        chunk += (0,) * (page - len(chunk))
        if chunk not in seen:
            seen[chunk] = f'{name}_p{len(seen) - 1}'
            parts.append(f'static const {ctype} {seen[chunk]}[{page}]={{\n{_lines(chunk)}\n}};\n')
        pointers.append(seen[chunk])
    parts.append(f'static const {ctype} *const {name}_pages[{count}]={{\n' +
                 ',\n'.join(','.join(pointers[i:i + 8]) for i in range(0, count, 8)) + '\n};\n')
    parts.append(f'static inline uint32_t {name}_at(uint32_t i){{return {name}_pages[i>>{bits}][i&{page - 1}u];}}\n')
    return DenseMap(name, len(values), ctype, 'paged', bits, count, len(seen), total, flat_bytes, ''.join(parts))
