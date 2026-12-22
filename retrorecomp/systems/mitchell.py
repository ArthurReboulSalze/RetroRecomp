"""Mitchell's Kabuki board (in development from 22 December 2026: see docs/MITCHELL.md).

What it is for: Pang, Super Pang, Block Block, Dokaben and Capcom's quiz games on the same board: one encrypted Z80 that runs the game and its sound, one map of
tiles, sprites, a YM2413 and an MSM6295. The mahjong and poker games, which have a panel of their own, and the bootlegs on other boards are outside it.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape


class MitchellProfile(SystemProfile):
    id = 'mitchell'
    netplay_session = False         # until a match between two PCs has proved it (the player shell and the snapshots are there)
    netplay_seats = 2
    name = 'Mitchell'
    extensions = ('.zip',)
    export_folder = 'Mitchell'
    video_modes = ('arcade',)
    status = 'experimental'
    developer_only = True
    scope_note = ('Mitchell and Capcom arcade games of the Kabuki board (MAME or FBNeo romsets): Pang, Super Pang, Block Block, Dokaben, quiz games; '
                  'the mahjong and poker games are not converted')
    cpus = (Cpu('z80', 'main', 'instructions'),)
    media_kinds = ('romset',)
    quick_state_family = 'rr16'
    capabilities = Capabilities(battery=True)               # the EEPROM of every game, and the work RAM of some
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    title_from_romset = True
    host_adapter = 'adapters/rrhk_arcade.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    feedback_kinds = frozenset({14, 15, 16})                # the arcade player's one format (native/arcade_player/arcade_hints.h)
    # The per-game generated files of the simulation identity: the translated steps of the Z80. The ROMs are in it by the set's own hash.
    simulation_sources = (SimulationSource('native/z80cpu*/z80_steps.inc'), SimulationSource('native/board/board.txt'))
    # The program is translated whole; what may be learned is the code a game writes in its work RAM.
    path_spec = PathSpec(order=39, sections=(('z80', 'mitchell'),),
                         source_bounds=(('maincpu', (0x50000, 0xa0000)),), required_sources=('maincpu',), hashed_sources=('maincpu',),
                         shapes=(('z80', 'mitchell', dict(roles=('maincpu',), caps={'insn_masked': 4096}, windows=((0xe000, 0x10000),), length=(4, 4),
                                                          guard='mask')),))
    notice_files = ('licenses/mitchell.md', 'licenses/cps1-ymfm.md', 'licenses/superzazu-z80.md')
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade',
                            arcadeitalia=True, local_catalogue='assets/mitchell-catalogue.json')
    library_layout = LibraryLayout(folder='mitchell')
    # The bounded reading of arcade ZIPs, the gates, and what the shared Z80 module of the arcade boards reads.
    stamp_groups = ('arcade_player', 'neogeo_build', 'conversion_gates', 'z80_boards', 'megadrive_z80', 'megadrive_codegen')
    # Before the Neo Geo: this claim rests on the CRC of the program ROMs, the Neo Geo's on names.
    identify = Identify(path_order=19)

    def available(self) -> bool:
        return False                    # in development: offered to nobody

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Recognised by the CRC of the program ROMs, never by name. Nothing is claimed while the machine is offered to nobody; a chosen console says why.
        if suffix != '.zip' or selected_system not in (None, self.id) or selected_system is None and not self.available():
            return None
        from ..mitchell import looks_like_zip
        try:
            detected = selected_system == self.id or looks_like_zip(path)
        except ValueError:
            detected = False
        if not detected:
            return None
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: Mitchell\'s board is in development and not converted yet.')
        return self

    def read_rom(self, path: Path):
        from ..mitchell import read_set
        return read_set(path)

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        from ..mitchell import cover_titles
        return cover_titles(path)

    def cover_fallback_titles(self, path: Path) -> tuple[str, ...]:
        # The other official editions of the game, asked last and only by their exact names (artwork.profile_cover_fallback_titles).
        from ..mitchell import clone_titles
        return clone_titles(path)

    def cover_sets(self, path: Path) -> tuple[str, ...]:
        # The MAME sets ArcadeItalia is asked for: the set, then its parent (cover_sources.catalogue_sets).
        from ..mitchell_catalogue import games
        from ..cover_sources import catalogue_sets
        return catalogue_sets(games(), path)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..mitchell_board import MACHINE
        return convert(MACHINE, path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        # The set's own catalogue record: a set added to the catalogue moves no other set (catalogue_record).
        from .. import mitchell_catalogue
        from ..catalogue_record import request_record
        from ..mitchell import identify_set
        request_record(settings, mitchell_catalogue, identify_set, item.path)


MITCHELL = MitchellProfile()
