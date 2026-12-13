"""Konami 68000 arcade boards (experimental, in development: see docs/KONAMI.md).

The catalogue read from MAME's drivers, the romset reader and the board model of the ten board types exist; they convert through the shared arcade
loop, for development. The machine is a developer-only profile: the window and the batch do not list it.

What it converts: the boards of MAME's tmnt.cpp and tmnt2.cpp (Teenage Mutant Ninja Turtles, M.I.A., Punk Shot, Lightning Fighters,
Thunder Cross II, Bells & Whistles, Sunset Riders, Turtles in Time...), X-Men (xmen.cpp) and Run and Gun (rungun.cpp): a 68000 and a sound Z80 around Konami's tile, sprite and sample chips.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape


class KonamiProfile(SystemProfile):
    id = 'konami'
    netplay_session = True
    netplay_seats = 4               # the four-player cabinets; a set says its own number
    netplay_seats_ceiling = True
    name = 'Konami 68000'
    extensions = ('.zip',)
    export_folder = 'Konami 68000'
    video_modes = ('arcade',)
    status = 'experimental'
    linux = 'pending'
    scope_note = ('Konami 68000 arcade boards of the Teenage Mutant Ninja Turtles family (MAME or FBNeo romsets), X-Men and Run and Gun, in development: '
                  'ten board types convert for development')
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('romset',)
    quick_state_family = 'rr16'
    # The ER5911 EEPROM of the later boards keeps their settings and scores: a save file per romset, when the conversion exists.
    capabilities = Capabilities()
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    title_from_romset = True
    developer_only = True
    host_adapter = 'adapters/rrhk_arcade.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    feedback_kinds = frozenset({14, 15, 16})                # the arcade player's one format (native/arcade_player/arcade_hints.h)
    # The per-game generated files of the simulation identity: the translated steps and the set's board description. The list is
    # settled with the shared pieces that write the steps (docs/KONAMI.md, section 2).
    simulation_sources = (SimulationSource('native/steps/*.c'), SimulationSource('native/board/board.txt'))
    # The sources of a game: the 68000 program as the CPU addresses it and the sound program. The work RAM of the boards is 16 KiB at
    # a different address on each (two blocks on the M.I.A. board, 128 KiB on Run and Gun's): the windows below cover them all.
    path_spec = PathSpec(order=26, sections=(('m68k', 'konami'), ('z80', 'konami-sound')),
                         source_bounds=(('maincpu', (0x1000, 0x300000)), ('audiocpu', (0x8000, 0x30000))),
                         required_sources=('maincpu', 'audiocpu'), hashed_sources=('maincpu', 'audiocpu'),
                         shapes=(('m68k', 'konami', dict(roles=('maincpu',), caps={'insn': 4096},
                                                         windows=((0x040000, 0x044000), (0x060000, 0x064000), (0x080000, 0x084000),
                                                                  (0x090000, 0x094000), (0x100000, 0x108000), (0x110000, 0x114000), (0x204000, 0x208000),
                                                                  (0x380000, 0x3a0000)),
                                                         contained=True, length=(2, 16), length_align=2, offset_align=2,
                                                         address_align=2)),
                                 ('z80', 'konami-sound', dict(roles=('audiocpu',), caps={'insn_masked': 4096},
                                                              windows=((0x8000, 0x8800), (0xc000, 0xe000), (0xf000, 0xf800)), length=(4, 4),
                                                              guard='mask'))))
    # What its games will be built from: the 68000 bodies, the reference processors, the YM2151 and the models after MAME's files.
    notice_files = ('licenses/konami-machine.md', 'licenses/cps1-ymfm.md', 'licenses/musashi.md', 'licenses/superzazu-z80.md',
                    'licenses/segagenesisrecomp.md', 'licenses/sega-arcade.md')
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade',
                            arcadeitalia=True, local_catalogue='assets/konami-catalogue.json')
    library_layout = LibraryLayout(folder='konami')
    # The bounded reading of arcade ZIPs, the gates, and what the shared 68000 and Z80 modules of the arcade boards read.
    stamp_groups = ('arcade_player', 'neogeo_build', 'conversion_gates', 'm68000_boards', 'z80_boards', 'megadrive_z80', 'megadrive_codegen', 'neogeo_codegen', 'musashi_fixes',
                    'm68000_state_rules', 'md_prefetch')
    # After the Capcom boards and before the Neo Geo: this claim rests on the CRC of the program ROMs, the Neo Geo's on names.
    identify = Identify(path_order=28)

    def available(self) -> bool:
        return False                    # for development only: the interface offers nothing

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Recognised by the CRC of the program ROMs, never by name.
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix != '.zip' or selected_system != self.id and (selected_system or not self.available()):
            return None
        from ..konami_sets import looks_like_konami_zip
        try:
            detected = selected_system == self.id or looks_like_konami_zip(path)
        except ValueError:
            detected = False
        if not detected:
            return None
        if not self.available():
            raise UnsupportedConsoleError('The experimental Konami 68000 profile is unavailable in this installation.')
        return self

    def read_rom(self, path: Path):
        from ..konami_sets import read_set
        return read_set(path)

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        from ..konami_sets import cover_titles
        return cover_titles(path)

    def cover_fallback_titles(self, path: Path) -> tuple[str, ...]:
        # The other official editions of the game, asked last and only by their exact names (artwork.profile_cover_fallback_titles).
        from ..konami_sets import clone_titles
        return clone_titles(path)

    def cover_sets(self, path: Path) -> tuple[str, ...]:
        # The MAME sets ArcadeItalia is asked for: the set, then its parent (cover_sources.catalogue_sets).
        from ..konami_catalogue import games
        from ..cover_sources import catalogue_sets
        return catalogue_sets(games(), path)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..konami_machine import machine_for
        return convert(machine_for(path), path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        # The set's own catalogue record: a set added to the catalogue moves no other set (catalogue_record).
        from .. import konami_catalogue
        from ..catalogue_record import request_record
        from ..konami_sets import identify_set
        request_record(settings, konami_catalogue, identify_set, item.path)


KONAMI = KonamiProfile()
