"""Conversion of Mega-CD discs, stage 1 skeleton (docs/MEGACD.md): nothing is converted yet.

This module carries what the profile needs before a conversion exists: the one place the machine's report is written through the common
builder, and `convert`, which reads the disc and the BIOS and refuses plainly. The engine, the native code and the comparison with the
interpreted reference arrive with the next stages.

The route: the devices, the scheduler and the interpreter of mstan's segacdrecomp, with the Genesis engine it pins, in checkouts of their own (PolyForm
Noncommercial; parts of ares under ISC); the machine file, the native code and the player are ours. No GPL part goes into a game.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .core import ConversionError
from .megacd import bios_for, read_input
from .platforms import target_id
from .report_schema import write_report


def skeleton_report(item, scenarios, level='standard') -> dict:
    """The writer's own keys for a conversion that ran `scenarios` (name, frames, then native and interpreted instructions of the main 68000, of the
    CD unit's 68000 and of the Z80).

    The marker key of this shape is ``megacd_checks``. Nothing here is measured: the real writer replaces the numbers with the ones its runs
    produced. The five measures stay apart and unclaimed, and the three processors are never added."""
    checks = [{'scenario': name, 'frames': frames, 'native_entries': native, 'interpreted_opcodes': interpreted,
               'sub_native_entries': sub_native, 'sub_interpreted_opcodes': sub_interpreted,
               'audio_native_opcodes': sound_native, 'audio_interpreted_opcodes': sound_interpreted,
               'interpreter_percent': round(100 * interpreted / max(1, native + interpreted), 6), 'reference_match': None}
              for name, frames, native, interpreted, sub_native, sub_interpreted, sound_native, sound_interpreted in scenarios]
    return {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
            'system': {'id': 'megacd', 'name': 'Mega-CD'}, 'status': 'experimental',
            'target': target_id(), 'rom': item.metadata(), 'scan_level': level,
            'native_validation': {'passed': None, 'scope': 'stage 1 skeleton: nothing was compared',
                                  'cpu_fidelity_validated': False, 'independent_cpu_oracle': False},
            'native_coverage': 'not measured', 'audio_cpu': 'Z80', 'final_checks': checks, 'megacd_checks': checks,
            'game_states': {'supported': False, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': False},
            'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None}


def write_skeleton_report(path, item, scenarios, level='standard') -> dict:
    return write_report(path, skeleton_report(item, scenarios, level))


def convert(path: Path, **options) -> Path:
    """Stage 1: read the disc, find the BIOS of its zone and refuse. The engine and its native code are the next stages."""
    item = read_input(Path(path))
    bios_for(item, options.get('megacd_bios'))
    raise ConversionError('The Mega-CD profile is experimental and does not convert yet: it identifies discs and BIOS files only.')


def developer_available() -> bool:
    """True when this installation carries the Mega-CD converter files. Nothing converts yet, so none does."""
    return False
