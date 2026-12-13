"""Sega System 24 profile (experimental, developer only, from 2 December 2026: see docs/SEGA_SYSTEM24.md).

The MAME romsets of the System 24 games (Hot Rod, Scramble Spirits, Gain Ground, Crack Down, Bonanza Bros.): two 68000 at 10 MHz, the second one encrypted on
many, a floppy disk or a ROM board, the YM2151 and a DAC. The conversion goes through the shared arcade loop, for development: the machine is offered nowhere
(developer only, `available` false).
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape


class SegaSystem24Profile(SystemProfile):
    id = 'sys24'
    netplay_session = True
    netplay_seats = 4               # Hot Rod's; a set's own number is in its HELLO
    netplay_seats_ceiling = True
    name = 'Sega System 24'
    extensions = ('.zip',)
    export_folder = 'Sega System 24'
    video_modes = ('arcade',)
    status = 'experimental'
    linux = 'pending'
    scope_note = 'Sega System 24 romsets (MAME ZIP); in development, offered in no installation'
    # No sound processor: the two 68000 drive the sound chips.
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('m68000', 'sub', 'instructions'))
    media_kinds = ('romset',)
    quick_state_family = 'rr16'            # the envelope of console16_state.c, as the other arcade boards
    # The disk's first two tracks, which the games write, are the save (MAME keeps them too).
    capabilities = Capabilities(battery=True)
    feedback_kinds = frozenset({14, 15, 16})                # the arcade player's one format (native/arcade_player/arcade_hints.h)
    feedback_limit = 65536                  # the games run from RAM: a minute of a new part brought 2,900 distinct places
    developer_only = True
    title_from_romset = True
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    host_adapter = 'adapters/rrhk_arcade.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    notice_files = ('licenses/sega-system24.md', 'licenses/sega-arcade.md', 'licenses/cps1-ymfm.md', 'licenses/musashi.md', 'licenses/segagenesisrecomp.md')
    # The per-game generated files of the simulation identity: the steps of the two 68000 and the set's board description.
    simulation_sources = (SimulationSource('native/cpu*/steps/*.c'), SimulationSource('native/board/board.txt'))
    # The shared 68000 piece of the new arcade boards and the groups it reads; nothing of them is edited for this machine.
    stamp_groups = ('arcade_player', 'm68000_boards', 'megadrive_codegen', 'megadrive_z80', 'conversion_gates', 'neogeo_codegen', 'neogeo_build', 'musashi_fixes', 'm68000_state_rules',
                    'md_prefetch')
    # The games of the disks run from RAM: the shape holds their places. Not shared.
    path_spec = PathSpec(order=35, sections=(('m68k', 'sys24'),),
                         source_bounds=(('maincpu', (0x1000, 0x40000)),), required_sources=('maincpu',), hashed_sources=('maincpu',),
                         shapes=(('m68k', 'sys24', dict(roles=('maincpu',), caps={'insn': 4096}, windows=((0x080000, 0x100000),),
                                                         contained=True, length=(2, 16), length_align=2, offset_align=2,
                                                         address_align=2)),))
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    # The arcade platforms of the cover services, as the other boards' (75: ScreenScraper's Mame).
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade', arcadeitalia=True,
                            local_catalogue='assets/sys24-catalogue.json')
    library_layout = LibraryLayout(folder='sys24')
    # A romset ZIP whose program ROMs are in the catalogue (by CRC, never by name), as the CPS boards.
    identify = Identify(path_order=22)

    def available(self) -> bool:
        return False                    # for development only (docs/SEGA_SYSTEM24.md)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix != '.zip' or selected_system != self.id and (selected_system or not self.available()):
            return None
        from ..sys24 import looks_like_zip
        try:
            if not looks_like_zip(path):
                return None
        except ValueError:
            return None
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Sega System 24 romset; the System 24 is in development and offered in no installation yet.')
        return self

    def read_rom(self, path: Path):
        from ..sys24 import read_set
        return read_set(path)

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        from ..sys24 import cover_titles
        return cover_titles(path)

    def cover_fallback_titles(self, path: Path) -> tuple[str, ...]:
        from ..sys24 import clone_titles
        return clone_titles(path)

    def cover_sets(self, path: Path) -> tuple[str, ...]:
        from ..sys24 import FAMILY
        from ..cover_sources import catalogue_sets
        return catalogue_sets(FAMILY.catalogue.games(), path)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..sys24_board import MACHINE
        return convert(MACHINE, path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        # The set's own catalogue record: a set added to the catalogue moves no other set (catalogue_record).
        from .. import sys24_catalogue
        from ..catalogue_record import request_record
        from ..sys24 import identify_set
        request_record(settings, sys24_catalogue, identify_set, item.path)


SEGA_SYSTEM24 = SegaSystem24Profile()
