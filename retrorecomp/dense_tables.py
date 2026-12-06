"""Dense lookup tables in generated C, as small as their values allow (table slimming, 1.15.0; idea from popcar2's SNES ROM map).

A generator that maps every position of a ROM (a byte, a 68000 word, a dispatch slot) to a number (a step, a function, 0 for
none) writes that map with `dense_map`. The map is written in one of two layouts:

* **flat**: one array of the narrowest unsigned type that holds every value (`uint8_t`, `uint16_t` or `uint32_t`);
* **paged**: the distinct pages of 2^k entries written once each, end to end, in the order they first appear (an empty page is
  one of them, written only if some page is empty), and for every page the number of its copy, in the narrowest type. No pointer
  is written, so the table needs no relocation in a position-independent executable. A read costs one load more, so this layout
  is chosen only when it is at most three quarters of the flat size (`4 * paged <= 3 * flat`), which happens when long runs of the
  ROM hold data or repeat.

The output depends only on the values: the same input gives the same text, byte for byte (the object cache and the identity of a
delivered executable rely on it). The C emitters inside the recompilers apply the same rule through `native/dense_table_emit.h`;
`tests/test_dense_tables.py` checks that the two write the same text on the same input.

    table = dense_map('rom_map', values)   # the caller's file includes <stdint.h>
    text += table.text                     # the declarations: name, or name_data and name_index, and name_at
    ... f'{table.reader}(offset >> 1)' ... # an expression reading entry i

The caller checks that i is below the length: past it a flat table is read out of its bounds, and a paged one returns what the
padding of its last page holds (0).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

TYPES = ((0xFF, 'uint8_t', 1), (0xFFFF, 'uint16_t', 2), (0xFFFFFFFF, 'uint32_t', 4))
PAGE_BITS = range(6, 13)          # pages of 64 to 4,096 entries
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
    pages: int             # entries of the page index (0 when flat)
    distinct_pages: int    # pages written (0 when flat)
    bytes: int             # the data's size in the executable: values, then the page index
    flat_bytes: int        # what the flat layout takes
    text: str              # the C declarations

    @property
    def reader(self) -> str:
        """The name of the C function that reads entry i: `name_at(i)`."""
        return f'{self.name}_at'


def _lines(values) -> str:
    values = list(values)
    return ',\n'.join(','.join(map(str, values[i:i + PER_LINE])) for i in range(0, len(values), PER_LINE))


def _pages(values: Sequence[int], bits: int) -> tuple[list[tuple], list[int]]:
    """The distinct pages in the order they first appear (each padded with zeros), and the number of each page's copy."""
    page = 1 << bits
    distinct: dict[tuple, int] = {}
    numbers = []
    for first in range(0, len(values), page):
        chunk = tuple(values[first:first + page])
        chunk += (0,) * (page - len(chunk))
        numbers.append(distinct.setdefault(chunk, len(distinct)))
    return list(distinct), numbers


def choose(values: Sequence[int]) -> tuple[str, int, int]:
    """(ctype, page bits or 0 for flat, data bytes): the layout `dense_map` writes for these values."""
    ctype, size = narrowest(max(values, default=0))
    flat = max(len(values), 1) * size
    best, best_bits = flat, 0
    for bits in PAGE_BITS:
        if len(values) <= 2 << bits:                   # two pages or fewer: paging cannot pay
            break
        distinct, numbers = _pages(values, bits)
        total = len(distinct) * (size << bits) + len(numbers) * narrowest(len(distinct) - 1)[1]
        if total < best:
            best, best_bits = total, bits
    if best_bits and 4 * best > 3 * flat:
        return ctype, 0, flat
    return ctype, best_bits, best


def dense_map(name: str, values: Sequence[int]) -> DenseMap:
    """The C text of a constant map from 0..len(values)-1 to values, and the name of its reader (see the module's comment)."""
    values = list(values)
    if any(not isinstance(value, int) or isinstance(value, bool) for value in values):
        raise TypeError('a dense map holds whole numbers')
    ctype, bits, total = choose(values)
    flat_bytes = max(len(values), 1) * narrowest(max(values, default=0))[1]
    if not bits:
        text = (f'static const {ctype} {name}[{max(len(values), 1)}]={{\n{_lines(values) or "0"}\n}};\n'
                f'static inline uint32_t {name}_at(uint32_t i){{return {name}[i];}}\n')
        return DenseMap(name, len(values), ctype, 'flat', 0, 0, 0, total, flat_bytes, text)
    distinct, numbers = _pages(values, bits)
    itype = narrowest(len(distinct) - 1)[0]
    text = (f'static const {ctype} {name}_data[{len(distinct) << bits}]={{\n{_lines(v for page in distinct for v in page)}\n}};\n'
            f'static const {itype} {name}_index[{len(numbers)}]={{\n{_lines(numbers)}\n}};\n'
            f'static inline uint32_t {name}_at(uint32_t i){{return {name}_data[((uint32_t){name}_index[i>>{bits}]<<{bits})|(i&{(1 << bits) - 1}u)];}}\n')
    return DenseMap(name, len(values), ctype, 'paged', bits, len(numbers), len(distinct), total, flat_bytes, text)
