"""Sega X Board profile (experimental, developer only, from 2 December 2026: see docs/SEGA_XBOARD.md).

The MAME and FBNeo romsets of the single-board X Board cabinets (After Burner II, Thunder Blade, Super Monaco GP, Line of Fire...): two 68000 at
12.5 MHz on the shared `m68000_boards` piece, a sound Z80, the YM2151 and the SegaPCM. The plain sets go through the shared arcade loop, for development:
the machine is offered nowhere (developer only, `available` false).
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape


class SegaXBoardProfile(SystemProfile):
    id = 'xboard'
    netplay_session = True
    netplay_seats = 2               # Line of Fire's two players; the one-player games are shared or played in turns
    netplay_seats_ceiling = True
    name = 'Sega X Board'
    extensions = ('.zip',)
    export_folder = 'Sega X Board'
    video_modes = ('arcade',)
    status = 'experimental'
    linux = 'pending'
    scope_note = 'Sega X Board romsets (single board, MAME or FBNeo ZIP); in development, offered in no installation'
    # The sub 68000 is a CPU of its own in every count.
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('m68000', 'sub', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('romset',)
    quick_state_family = 'rr16'            # the envelope of console16_state.c, as the other arcade boards
    # The main 68000's two 16 KiB work RAMs are battery-backed.
    capabilities = Capabilities(battery=True)
    feedback_kinds = frozenset({14, 15, 16})                # the arcade player's one format (native/arcade_player/arcade_hints.h)
    developer_only = True
    title_from_romset = True
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    host_adapter = 'adapters/rrhk_arcade.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    notice_files = ('licenses/sega-xboard.md', 'licenses/sega-arcade.md', 'licenses/cps1-ymfm.md', 'licenses/musashi.md', 'licenses/superzazu-z80.md',
                    'licenses/segagenesisrecomp.md')
    # The per-game generated files of the simulation identity: the steps of the two 68000 and the set's board description.
    simulation_sources = (SimulationSource('native/cpu*/steps/*.c'), SimulationSource('native/board/board.txt'))
    # The shared 68000 and Z80 pieces of the new arcade boards and the groups they read; nothing of them is edited for this machine.
    stamp_groups = ('arcade_player', 'z80_boards', 'm68000_boards', 'megadrive_codegen', 'megadrive_z80', 'conversion_gates', 'neogeo_codegen', 'neogeo_build', 'musashi_fixes',
                    'm68000_state_rules', 'md_prefetch')
    # Code in RAM (the two battery-backed work RAMs and the shared RAM) is not expected; the shape holds it if a game has some. Not shared.
    path_spec = PathSpec(order=33, sections=(('m68k', 'xboard'),),
                         source_bounds=(('maincpu', (0x1000, 0x100000)),), required_sources=('maincpu',), hashed_sources=('maincpu',),
                         shapes=(('m68k', 'xboard', dict(roles=('maincpu',), caps={'insn': 4096}, windows=((0x080000, 0x0c0000),),
                                                         contained=True, length=(2, 16), length_align=2, offset_align=2,
                                                         address_align=2)),))
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    # The arcade platforms of the cover services, as the other boards' (75: ScreenScraper's Mame).
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade', arcadeitalia=True,
                            local_catalogue='assets/xboard-catalogue.json')
    library_layout = LibraryLayout(folder='xboard')
    # A romset ZIP whose program ROMs are in the catalogue (by CRC, never by name), as the CPS boards.
    identify = Identify(path_order=24)

    def available(self) -> bool:
        return False                    # for development only (docs/SEGA_XBOARD.md)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix != '.zip' or selected_system != self.id and (selected_system or not self.available()):
            return None
        from ..xboard import looks_like_zip
        try:
            if not looks_like_zip(path):
                return None
        except ValueError:
            return None
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Sega X Board romset; the X Board is in development and offered in no installation yet.')
        return self

    def read_rom(self, path: Path):
        from ..xboard import read_set
        return read_set(path)

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        from ..xboard import cover_titles
        return cover_titles(path)

    def cover_fallback_titles(self, path: Path) -> tuple[str, ...]:
        from ..xboard import clone_titles
        return clone_titles(path)

    def cover_sets(self, path: Path) -> tuple[str, ...]:
        from ..xboard import FAMILY
        from ..cover_sources import catalogue_sets
        return catalogue_sets(FAMILY.catalogue.games(), path)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..xboard_board import MACHINE
        return convert(MACHINE, path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        # The set's own catalogue record: a set added to the catalogue moves no other set (catalogue_record).
        from .. import xboard_catalogue
        from ..catalogue_record import request_record
        from ..xboard import identify_set
        request_record(settings, xboard_catalogue, identify_set, item.path)


SEGA_XBOARD = SegaXBoardProfile()
