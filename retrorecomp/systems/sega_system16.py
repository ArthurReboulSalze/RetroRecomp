"""Sega System 16 (16A and 16B) and System 18 arcade board profiles (experimental, developer only: docs/SEGA_SYSTEM16.md).

A 68000 at 10 MHz, in many sets encrypted with the player's own key file, and a sound Z80. The System 16 profile covers the 16B boards
(315-5195 memory mapper, YM2151, uPD7759) and the 16A ones; the System 18 has the Mega Drive's video chip beside the System 16 layers, two
YM3438 and an RF5C68, so it is a machine of its own. Both convert in the developer's hands only (`available()` is false): the profiles identify romsets
by the CRC of their program ROMs (`sys16.py`) and hold the registries of the machines.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile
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
    netplay_session = True
    netplay_seats = 4               # what the arcade player seats; a set says its own number (Passing Shot and D. D. Crew have four, Moonwalker three)
    netplay_seats_ceiling = True
    linux = 'pending'
    developer_only = True
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('romset',)
    quick_state_family = 'rr16'
    # The 16 KiB of work RAM are battery-backed in the reference description.
    capabilities = Capabilities(battery=True)
    feedback_kinds = frozenset({14, 15, 16})                # the arcade player's one format (native/arcade_player/arcade_hints.h)
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    title_from_romset = True
    host_adapter = 'adapters/rrhk_arcade.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    input_layout = InputLayout(('b1', 'b2', 'b3'), (), None, 720, script_format='cps1', script_suffix='.inputs')
    notice_files = ('licenses/sega-system16.md', 'licenses/sega-arcade.md', 'licenses/musashi.md', 'licenses/superzazu-z80.md', 'licenses/segagenesisrecomp.md')
    # The per-game generated files of the simulation identity, to be confirmed with the conversion.
    simulation_sources = (SimulationSource('native/steps/*.c'), SimulationSource('native/board/board.txt'))
    # The groups the 68000 and Z80 translation reads; nothing of them is edited for these machines.
    stamp_groups = ('arcade_player', 'z80_boards', 'm68000_boards', 'megadrive_codegen', 'megadrive_z80', 'conversion_gates', 'neogeo_codegen', 'neogeo_build', 'musashi_fixes',
                    'm68000_state_rules', 'md_prefetch')

    def available(self) -> bool:
        return False                    # no conversion loop yet

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Arcade romsets are recognised by their program ROM CRCs, never by name. Nothing is claimed while nothing can be converted.
        if suffix != '.zip' or selected_system not in (None, self.id) or not self.available():
            return None
        from ..sys16 import looks_like_zip
        try:
            detected = selected_system == self.id or looks_like_zip(path, self.id)
        except ValueError:
            detected = False
        return self if detected else None

    def read_rom(self, path: Path):
        from ..sys16 import read_set
        return read_set(path, self.id)

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        from ..sys16 import cover_titles
        return cover_titles(path, self.id)

    def cover_fallback_titles(self, path: Path) -> tuple[str, ...]:
        # The other official editions of the game, asked last and only by their exact names (artwork.profile_cover_fallback_titles).
        from ..sys16 import clone_titles
        return clone_titles(path, self.id)

    def cover_sets(self, path: Path) -> tuple[str, ...]:
        # The MAME sets ArcadeItalia is asked for: the set, then its parent (cover_sources.catalogue_sets).
        from ..sys16 import FAMILIES
        from ..cover_sources import catalogue_sets
        return catalogue_sets(FAMILIES[self.id].catalogue.games(), path)

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def request_identity(self, item, options: dict, settings: dict) -> None:
        # The set's own catalogue record: a set added to the catalogue moves no other set (catalogue_record).
        from ..catalogue_record import request_record
        from ..sys16 import FAMILIES, identify_set
        request_record(settings, FAMILIES[self.id].catalogue, lambda path: identify_set(path, self.id), item.path)


class SegaSystem16Profile(SegaBoardProfile):
    id = 'sys16'
    name = 'Sega System 16'
    export_folder = 'Sega System 16'
    scope_note = 'Sega System 16B and 16A romsets with joystick controls; not offered yet: the machine is in development'
    path_spec = _paths(28, 'sys16', 0x100000, 0x100000)
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade', arcadeitalia=True,
                            local_catalogue='assets/sys16-catalogue.json')
    library_layout = LibraryLayout(folder='sys16')
    # A romset ZIP whose program ROMs are in the catalogue of the machine (by CRC, never by name).
    identify = Identify(path_order=26)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..sys16_board import MACHINE
        return convert(MACHINE, path, **options)


class SegaSystem18Profile(SegaBoardProfile):
    id = 'sys18'
    name = 'Sega System 18'
    export_folder = 'Sega System 18'
    scope_note = 'Sega System 18 romsets with joystick controls; not offered yet: the machine is in development'
    path_spec = _paths(29, 'sys18', 0x200000, 0x200000)
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade', arcadeitalia=True,
                            local_catalogue='assets/sys18-catalogue.json')
    library_layout = LibraryLayout(folder='sys18')
    identify = Identify(path_order=27)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..sys18_board import MACHINE
        return convert(MACHINE, path, **options)


SEGA_SYSTEM16 = SegaSystem16Profile()
SEGA_SYSTEM18 = SegaSystem18Profile()
