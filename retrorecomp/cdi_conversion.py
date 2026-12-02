"""Philips CD-i conversion (Retro-Recomp's own code, MIT). Stage 1a of docs/NEW_MACHINE.md: the machine identifies discs and player ROMs
and converts nothing yet; the engine, the conversion loop, the exported game and its host-kit adapter are the next stages."""
from __future__ import annotations

from .core import ConversionError

NOT_YET = 'The Philips CD-i converter is in development: it identifies discs and converts nothing yet.'


def convert(path, **options):
    raise ConversionError(NOT_YET)
