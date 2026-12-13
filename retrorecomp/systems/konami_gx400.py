"""Konami's GX400 family of arcade boards (experimental, in development: see docs/KONAMI_GX400.md).

The catalogue read from MAME's nemesis.cpp, the romset reader and the board model of the ten boards in scope exist; they
convert through the shared arcade loop, for development. The machine is a developer-only profile: the window and the batch do not list it.

What it is for: the GX400 board (TwinBee, Gradius...) and the boards that came from it (Nemesis, Salamander, Black Panther, City Bomber, Hyper Crash...): a 68000
and a sound Z80 around two tilemaps and zoomed sprites whose shapes are in RAM. The games of the Bubble System are outside it.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape


class KonamiGx400Profile(SystemProfile):
    id = 'gx400'
    netplay_session = True
    netplay_seats = 2               # the driving games have one player
    netplay_seats_ceiling = True
    name = 'Konami GX400'
    extensions = ('.zip',)
    export_folder = 'Konami GX400'
    video_modes = ('arcade',)
    status = 'experimental'
    linux = 'pending'
    scope_note = ('Konami arcade boards of the GX400 family (MAME or FBNeo romsets), in development: '
                  'every board type in scope converts for development')
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('romset',)
    quick_state_family = 'rr16'
    # These boards keep nothing without power.
    capabilities = Capabilities()
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    title_from_romset = True
    developer_only = True
    host_adapter = 'adapters/rrhk_arcade.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    feedback_kinds = frozenset({14, 15, 16})                # the arcade player's one format (native/arcade_player/arcade_hints.h)
    # The per-game generated files of the simulation identity: the translated steps of the 68000 (m68000_boards), as on the other arcade boards. The ROMs are in it by the set's own hash.
    simulation_sources = (SimulationSource('native/cpu*/steps/*.c'), SimulationSource('native/board/board.txt'))
    # The 68000 program as the CPU addresses it and the sound program. The GX400 runs its game and its loader from RAM.
    path_spec = PathSpec(order=36, sections=(('m68k', 'gx400'), ('z80', 'gx400-sound')),
                         source_bounds=(('maincpu', (0x10000, 0x80000)), ('audiocpu', (0x2000, 0x8000))),
                         required_sources=('maincpu', 'audiocpu'), hashed_sources=('maincpu', 'audiocpu'),
                         shapes=(('m68k', 'gx400', dict(roles=('maincpu',), caps={'insn': 4096}, windows=((0x010000, 0x020000), (0x030000, 0x048000), (0x060000, 0x074000), (0x080000, 0x0c0000)),
                                                        contained=True, length=(2, 16), length_align=2, offset_align=2, address_align=2)),
                                 ('z80', 'gx400-sound', dict(roles=('audiocpu',), caps={'insn_masked': 4096}, windows=((0x4000, 0x8800),), length=(4, 4),
                                                             guard='mask'))))
    # What its games will be built from: the 68000 bodies, the reference processors, the YM2151 and the models after MAME's files.
    notice_files = ('licenses/konami-gx400.md', 'licenses/konami-machine.md', 'licenses/cps1-ymfm.md', 'licenses/musashi.md', 'licenses/superzazu-z80.md',
                    'licenses/segagenesisrecomp.md')
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade',
                            arcadeitalia=True, local_catalogue='assets/gx400-catalogue.json')
    library_layout = LibraryLayout(folder='gx400')
    # The bounded reading of arcade ZIPs, the gates, and what the shared 68000 and Z80 modules of the arcade boards read.
    stamp_groups = ('arcade_player', 'ay38910', 'neogeo_build', 'conversion_gates', 'm68000_boards', 'z80_boards', 'megadrive_z80', 'megadrive_codegen', 'neogeo_codegen', 'musashi_fixes',
                    'm68000_state_rules', 'md_prefetch')
    # Before the Neo Geo: this claim rests on the CRC of the program ROMs, the Neo Geo's on names.
    identify = Identify(path_order=21)

    def available(self) -> bool:
        return False                    # for development only: the interface offers nothing

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Recognised by the CRC of the program ROMs, never by name.
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix != '.zip' or selected_system != self.id and (selected_system or not self.available()):
            return None
        from ..gx400 import looks_like_zip
        try:
            detected = selected_system == self.id or looks_like_zip(path)
        except ValueError:
            detected = False
        if not detected:
            return None
        if not self.available():
            raise UnsupportedConsoleError('The experimental Konami GX400 profile is unavailable in this installation.')
        return self

    def read_rom(self, path: Path):
        from ..gx400 import read_set
        return read_set(path)

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        from ..gx400 import cover_titles
        return cover_titles(path)

    def cover_fallback_titles(self, path: Path) -> tuple[str, ...]:
        # The other official editions of the game, asked last and only by their exact names (artwork.profile_cover_fallback_titles).
        from ..gx400 import clone_titles
        return clone_titles(path)

    def cover_sets(self, path: Path) -> tuple[str, ...]:
        # The MAME sets ArcadeItalia is asked for: the set, then its parent (cover_sources.catalogue_sets).
        from ..gx400_catalogue import games
        from ..cover_sources import catalogue_sets
        return catalogue_sets(games(), path)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..gx400_board import MACHINE
        return convert(MACHINE, path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        # The set's own catalogue record: a set added to the catalogue moves no other set (catalogue_record).
        from .. import gx400_catalogue
        from ..catalogue_record import request_record
        from ..gx400 import identify_set
        request_record(settings, gx400_catalogue, identify_set, item.path)


KONAMI_GX400 = KonamiGx400Profile()
