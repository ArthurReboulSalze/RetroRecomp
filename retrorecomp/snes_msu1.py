"""The MSU-1 of a Super Nintendo game: our chip (native/snes_msu1.c) staged over the pinned engine's, and its DMA read.

The engine routes the processor's accesses to $2000-$2007 to `msu1_read`/`msu1_write` and mixes `msu1_mix` after the S-DSP: those calls
are kept as they are. Its DMA unit reads the A-bus through the cartridge alone, so a pack's data streamed by DMA from $2001 never
reached the chip. The player's pack itself is placed beside the game by `msu1_pack`, outside every stamp.
"""
from __future__ import annotations

from .core import ASSETS
from .snes_timing import replace

FILES = (('snes_msu1.c', 'msu1.c'), ('snes_msu1.h', 'snes_msu1.h'))


def dma(source: str) -> str:
    source = replace(source, '#include "snes_dma.h"\n', '#include "snes_dma.h"\n#include "snes/msu1.h"\n#include "snes/snes_msu1.h"\n')
    return replace(source, '    val = valid_a ? snes_read(dma->snes,address) : 0;\n',
                   '    val = !valid_a ? 0 : rr_msu1_window(address) && msu1_enabled() ? msu1_read((uint16_t)address) :\n'
                   '        snes_read(dma->snes,address);\n')


def adapt_engine(staged) -> None:
    folder = staged / 'runner/src/snes'
    for source, name in FILES:
        (folder / name).write_bytes((ASSETS / 'native' / source).read_bytes())
    path = folder / 'dma.c'
    path.write_text(dma(path.read_text(encoding='utf-8')), encoding='utf-8')
