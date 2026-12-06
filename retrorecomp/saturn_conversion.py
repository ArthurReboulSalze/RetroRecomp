"""Sega Saturn conversion (private branch, in development).

The pipeline (disc and BIOS, a generated title, the staged engine, the build, the player shell and the report) is added in steps 4b to
4e (`.build/saturn/step4-plan.md`, private). Until then a conversion is refused with a reason.
"""
from __future__ import annotations


class SaturnNotReady(RuntimeError):
    """The Sega Saturn conversion is not written yet."""


def convert(path, **options):
    raise SaturnNotReady(f'{path}: the Sega Saturn conversion is in development.')
