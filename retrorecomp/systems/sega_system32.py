"""Sega System 32 profile (experimental, developer only, from 2 December 2026: see docs/SYSTEM32.md).

What it converts: the single-board System 32 games (a NEC V60, a sound Z80, two YM3438 and an RF5C68), from the player's own MAME
romset. The V60's reference and counted fallback is MAME's own core (BSD-3-Clause), staged from its pinned sources; the native code is
one guarded step per instruction. The Multi 32 (a V70, a MultiPCM, two screens) is a machine of its own, later.

The conversion runs for development, through the shared arcade loop and player (docs/ARCADE_PLAYER.md, `sys32_machine`). The machine is
offered nowhere yet (developer only, `available` false): a romset is recognised by the CRCs of its program ROMs and refused by the interface.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, InputLayout, LibraryLayout, PathSpec, ReportShape


class SegaSystem32Profile(SystemProfile):
    id = 'sys32'
    netplay_session = True
    netplay_seats = 4               # the four-player boards; a set's own number is in its HELLO
    netplay_seats_ceiling = True
    name = 'Sega System 32'
    extensions = ('.zip',)
    export_folder = 'System 32'
    video_modes = ('arcade',)
    status = 'experimental'
    linux = 'witnessed'             # twelve sets converted on Debian 13 (WSL), 2 and 3 December 2026: every route's hashes are those of Windows (docs/SYSTEM32.md)
    scope_note = 'Sega System 32 romsets (single board, MAME ZIP); offered in no installation: the machine is in development'
    cpus = (Cpu('v60', 'main', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('romset',)
    # The 93C46 EEPROM keeps the settings and the scores: a save file per romset, as the CPS-2's.
    capabilities = Capabilities()
    quick_state_family = 'rr16'         # the quick-state file of the 16-bit family (console16_state.c), machine number 10 (sys32_machine.MACHINE)
    host_adapter = 'adapters/rrhk_arcade.c'
    scan_budget = 'cps1'        # scan_levels.cps1_budget
    # Four sets use five or six buttons; the walk of `sys32_machine.routes` adds wheels, pedals, guns and trackballs to the pads.
    input_layout = InputLayout(('b1', 'b2', 'b3'), ('b4', 'b5', 'b6'), None, 720, script_format='cps1', script_suffix='.inputs')
    feedback_kinds = frozenset({14, 15, 16})                # the arcade player's one format (native/arcade_player/arcade_hints.h)
    developer_only = True
    title_from_romset = True
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    # The staged V60 core, the board, its picture and its sound after MAME; the chips of the Sega arcade boards and ymfm; the Z80 core.
    notice_files = ('licenses/sys32-mame.md', 'licenses/sega-arcade.md', 'licenses/superzazu-z80.md')
    # The sound Z80 of the arcade boards (`z80_boards`, which reads the Neo Geo's emitter, the Mega Drive's opcode forms and its file writing) and
    # the bounded ZIP reading (`neogeo_build`, which itself calls the conversion gates).
    stamp_groups = ('arcade_player', 'z80_boards', 'megadrive_codegen', 'megadrive_z80', 'neogeo_build', 'conversion_gates')
    # The per-game generated files of the simulation identity: the translated V60 and Z80 steps and the set's board description.
    simulation_sources = (SimulationSource('native/steps/*.cpp'), SimulationSource('native/z80cpu0/z80_steps.inc'), SimulationSource('native/board/board.txt'))
    # Two kinds of learned code: a V60 instruction run from RAM and a sound Z80 one (the shape of the CPS-1's, on the board's own maps).
    # A V60 instruction is 1 to 22 bytes at any byte address; the work RAM is 64 KiB at 200000.
    path_spec = PathSpec(order=30, sections=(('v60', 'sys32'), ('z80', 'sys32-sound')),
                         source_bounds=(('maincpu', (0x1000, 0x400000)), ('soundcpu', (0x8000, 0x800000))),
                         required_sources=('maincpu', 'soundcpu'), hashed_sources=('maincpu', 'soundcpu'),
                         shapes=(('v60', 'sys32', dict(roles=('maincpu',), caps={'insn': 4096},
                                                       windows=((0x200000, 0x210000),), contained=True, length=(1, 22))),
                                 ('z80', 'sys32-sound', dict(roles=('soundcpu',), caps={'insn_masked': 4096},
                                                             windows=((0xe000, 0x10000),), length=(4, 4), guard='mask'))))
    report_shape = ReportShape('arcade_conversion', 'multiplayer_snapshots')
    # The arcade platforms of the cover services, as the Konami boards' (75: ScreenScraper's Mame).
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade', arcadeitalia=True,
                            local_catalogue='assets/sys32-catalogue.json')
    library_layout = LibraryLayout(folder='sys32')
    # A romset ZIP whose program ROMs are in the catalogue (by CRC, never by name), as the CPS boards.
    identify = Identify(path_order=29)

    def available(self) -> bool:
        return False                    # converted for development only (docs/SYSTEM32.md)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix != '.zip' or selected_system != self.id and (selected_system or not self.available()):
            return None
        from ..sys32 import looks_like_sys32_zip
        try:
            if not looks_like_sys32_zip(path):
                return None
        except ValueError:
            return None
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Sega System 32 romset; the System 32 is in development and not offered yet.')
        return self

    def read_rom(self, path: Path):
        from ..sys32 import read_set
        return read_set(path)

    def default_video_mode(self, path: Path) -> str:
        return 'arcade'

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        from ..sys32 import cover_titles
        return cover_titles(path)

    def cover_fallback_titles(self, path: Path) -> tuple[str, ...]:
        from ..sys32 import clone_titles
        return clone_titles(path)

    def cover_sets(self, path: Path) -> tuple[str, ...]:
        from ..sys32 import FAMILY
        from ..cover_sources import catalogue_sets
        return catalogue_sets(FAMILY.catalogue.games(), path)

    def convert(self, path: Path, **options) -> Path:
        """For development: `available()` still says no, so the interface offers nothing."""
        from ..arcade_conversion import convert
        from ..sys32_machine import MACHINE
        return convert(MACHINE, path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        # The set's own catalogue record: a set added to the catalogue moves no other set (catalogue_record).
        from .. import sys32_catalogue
        from ..catalogue_record import request_record
        from ..sys32 import identify_set
        request_record(settings, sys32_catalogue, identify_set, item.path)


SEGA_SYSTEM32 = SegaSystem32Profile()
