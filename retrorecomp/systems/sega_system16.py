"""Sega System 16 (16A and 16B) and System 18 arcade board profiles (experimental, developer only: docs/SEGA_SYSTEM16.md).

A 68000 at 10 MHz, in many sets encrypted with the player's own key file, and a sound Z80. The System 16 profile covers the 16B boards
(315-5195 memory mapper, YM2151, uPD7759) and the 16A ones; the System 18 has the Mega Drive's video chip beside the System 16 layers, two
YM3438 and an RF5C68, so it is a machine of its own. Nothing is converted yet: the profiles identify romsets by the CRC of their
program ROMs (`sys16.py`) and hold the registries of the machines.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SystemProfile
from .specs import Catalogues, Identify, InputLayout, LibraryLayout, PathSpec, ReportShape


def _paths(order: int, machine: str, program: int, sound: int) -> PathSpec:
    """The schema 3 sections of a board: work RAM code of the 68000 and sound RAM code of the Z80."""
    return PathSpec(order=order, sections=(('m68k', machine), ('z80', machine + '-sound')),
                    source_bounds=(('maincpu', (0x1000, program)), ('audiocpu', (0x8000, sound))),
                    required_sources=('maincpu', 'audiocpu'), hashed_sources=('maincpu', 'audiocpu'),
                    shapes=(('m68k', machine, dict(roles=('maincpu',), caps={'insn': 4096}, windows=((0, 0x1000000),), contained=True,
                                                   length=(2, 16), length_align=2, offset_align=2, address_align=2)),
                            ('z80', machine + '-sound', dict(roles=('audiocpu',), caps={'insn_masked': 4096},
                                                             windows=((0xe000, 0x10000),), length=(4, 4), guard='mask'))))


class SegaBoardProfile(SystemProfile):
    """What the two machines have in common."""
    extensions = ('.zip',)
    video_modes = ('arcade',)
    status = 'experimental'
    linux = 'pending'
    developer_only = True
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('romset',)
    quick_state_family = 'rr16'
    # The 16 KiB of work RAM are battery-backed in the reference description.
    capabilities = Capabilities(battery=True)
    # No kind in native/runtime_feedback.h (a file of every game stamp): DECLINED['feedback_kind'] until the new machines share one answer.
    feedback_kinds = frozenset()
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    title_from_romset = True
    host_adapter = 'adapters/rrhk_sys16.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    input_layout = InputLayout(('b1', 'b2', 'b3'), (), None, 720, script_format='cps1', script_suffix='.inputs')
    notice_files = ('licenses/musashi.md', 'licenses/superzazu-z80.md', 'licenses/segagenesisrecomp.md')
    # The groups the 68000 and Z80 translation reads; nothing of them is edited for these machines.
    stamp_groups = ('megadrive_codegen', 'megadrive_z80', 'conversion_gates', 'neogeo_codegen', 'neogeo_build', 'musashi_fixes',
                    'm68000_state_rules', 'md_prefetch')

    def available(self) -> bool:
        return False                    # no conversion loop yet

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def read_rom(self, path: Path):
        from ..core import ConversionError
        raise ConversionError(f'The {self.name} is in development: its romsets are not read yet.')

    def convert(self, path: Path, **options) -> Path:
        from ..core import ConversionError
        raise ConversionError(f'The {self.name} is in development: nothing is converted yet.')


class SegaSystem16Profile(SegaBoardProfile):
    id = 'sys16'
    name = 'Sega System 16'
    export_folder = 'Sega System 16'
    scope_note = 'Sega System 16B and 16A romsets with joystick controls; not converted yet: the machine is in development'
    path_spec = _paths(28, 'sys16', 0x100000, 0x100000)
    report_shape = ReportShape('sys16_conversion', 'native_analysis')
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', igdb='arcade', arcadeitalia=True)
    library_layout = LibraryLayout(folder='sys16')


class SegaSystem18Profile(SegaBoardProfile):
    id = 'sys18'
    name = 'Sega System 18'
    export_folder = 'Sega System 18'
    scope_note = 'Sega System 18 romsets with joystick controls; not converted yet: the machine is in development'
    path_spec = _paths(29, 'sys18', 0x200000, 0x200000)
    report_shape = ReportShape('sys16_conversion', 'native_analysis')
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', igdb='arcade', arcadeitalia=True)
    library_layout = LibraryLayout(folder='sys18')


SEGA_SYSTEM16 = SegaSystem16Profile()
SEGA_SYSTEM18 = SegaSystem18Profile()
