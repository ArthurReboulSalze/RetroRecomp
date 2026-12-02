"""Conversion of the Konami 68000 boards, stage 1 skeleton (docs/KONAMI.md): nothing is converted yet.

This module carries what the profile needs before a conversion exists: the one place the machine's report is written through the
common builder, and `convert`, which reads the romset and refuses plainly. The board model, the native code and the comparison with the
interpreted reference arrive with the next stages.

The route: a board model in our own C after MAME's BSD-3-Clause drivers and chips, ymfm for the YM2151, Musashi and the pinned Z80 core
as the reference, the project's 68000 and Z80 translation above them. No GPL part goes into a game.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import __version__, konami_catalogue
from .core import ConversionError
from .konami_sets import read_set
from .platforms import target_id
from .report_schema import write_report


def skeleton_report(source, scenarios, level='standard') -> dict:
    """The writer's own keys for a conversion that ran `scenarios` (name, frames, native and interpreted 68000 instructions, native and
    interpreted Z80 instructions).

    The marker key of this shape is ``konami_checks``. Nothing here is measured: the real writer replaces the numbers with the ones its
    runs produced. The five measures stay apart and unclaimed, and the two processors are never added."""
    checks = [{'scenario': name, 'frames': frames, 'native_entries': native, 'interpreted_opcodes': interpreted,
               'audio_native_opcodes': sound_native, 'audio_interpreted_opcodes': sound_interpreted,
               'interpreter_percent': round(100 * interpreted / max(1, native + interpreted), 6), 'reference_match': None}
              for name, frames, native, interpreted, sound_native, sound_interpreted in scenarios]
    return {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
            'system': {'id': 'konami', 'name': 'Konami 68000', 'board': source.board}, 'status': 'experimental',
            'target': target_id(), 'rom': source.metadata(), 'scan_level': level,
            'native_validation': {'passed': None, 'scope': 'stage 1 skeleton: nothing was compared',
                                  'cpu_fidelity_validated': False, 'independent_cpu_oracle': False},
            'native_coverage': 'not measured', 'audio_cpu': 'Z80', 'final_checks': checks, 'konami_checks': checks,
            'game_states': {'supported': False, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': False},
            'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None}


def write_skeleton_report(path, source, scenarios, level='standard') -> dict:
    return write_report(path, skeleton_report(source, scenarios, level))


def convert(path: Path, **options) -> Path:
    """Stage 1: read the romset and refuse. The board model and its native code are the next stages."""
    found = read_set(Path(path))
    if not found.supported:
        raise ConversionError(konami_catalogue.unsupported_reason(konami_catalogue.by_set()[found.set_name]))
    raise ConversionError('The Konami 68000 profile is experimental and does not convert yet: '
                          'it identifies romsets and writes reports only.')


def developer_available() -> bool:
    """True when this installation carries the Konami converter files. Nothing converts yet, so none does."""
    return False
