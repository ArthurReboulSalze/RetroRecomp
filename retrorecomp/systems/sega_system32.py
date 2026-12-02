"""Sega System 32 profile (experimental, developer only, from 2 December 2026: see docs/SYSTEM32.md).

What it will convert: the single-board System 32 games (a NEC V60, a sound Z80, two YM3438 and an RF5C68), from the player's own MAME
romset. The V60's reference and counted fallback is MAME's own core (BSD-3-Clause), staged from its pinned sources; the native code is
to be one guarded step per instruction. The Multi 32 (a V70, a MultiPCM, two screens) is a machine of its own, later.

Today the profile recognises a System 32 romset by the CRCs of its program ROMs and converts nothing: the machine is offered nowhere
(developer only, `available` false) until its conversion loop exists.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape


class SegaSystem32Profile(SystemProfile):
    id = 'sys32'
    name = 'Sega System 32'
    extensions = ('.zip',)
    export_folder = 'System 32'
    video_modes = ('arcade',)
    status = 'experimental'
    linux = 'pending'
    scope_note = ('Sega System 32 romsets (single board, MAME ZIP); not converted yet: the machine is in development')
    cpus = (Cpu('v60', 'main', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('romset',)
    # The 93C46 EEPROM keeps the settings and the scores; its save file comes with the conversion.
    capabilities = Capabilities()
    # The host-kit adapter and the 16-bit family ('rr16') come with the player's shell; until then the family is the machine's own name.
    quick_state_family = 'sys32'
    # No kind in native/runtime_feedback.h yet: it waits for the lead's reservation (DECLINED['feedback_kind'] of the registry test).
    feedback_kinds = frozenset()
    developer_only = True
    title_from_romset = True
    fallback_display = 'opcodes'
    default_frames = 3600
    quick_frames = 2400
    # The staged V60 core, the board, its picture and its sound after MAME; the chips of the Sega arcade boards and ymfm; the Z80 core.
    notice_files = ('licenses/sys32-mame.md', 'licenses/sega-arcade.md', 'licenses/superzazu-z80.md')
    # The sound Z80 of the arcade boards (`z80_boards`, which reads the Neo Geo's emitter, the Mega Drive's opcode forms and its file writing) and
    # the bounded ZIP reading (`neogeo_build`, which itself calls the conversion gates).
    stamp_groups = ('z80_boards', 'megadrive_codegen', 'megadrive_z80', 'neogeo_build', 'conversion_gates')
    # The per-game generated files of the simulation identity: the translated V60 and Z80 steps and the set's board description. The list is
    # declared with the machine; the files come with its generator (docs/SYSTEM32.md).
    simulation_sources = (SimulationSource('steps/*.cpp'), SimulationSource('z80cpu0/z80_steps.inc'), SimulationSource('board/board.txt'))
    # Two kinds of learned code: a V60 instruction run from RAM and a sound Z80 one (the shape of the CPS-1's, on the board's own maps).
    # A V60 instruction is 1 to 22 bytes at any byte address; the work RAM is 64 KiB at 200000.
    path_spec = PathSpec(order=30, sections=(('v60', 'sys32'), ('z80', 'sys32-sound')),
                         source_bounds=(('maincpu', (0x1000, 0x400000)), ('soundcpu', (0x8000, 0x800000))),
                         required_sources=('maincpu', 'soundcpu'), hashed_sources=('maincpu', 'soundcpu'),
                         shapes=(('v60', 'sys32', dict(roles=('maincpu',), caps={'insn': 4096},
                                                       windows=((0x200000, 0x210000),), contained=True, length=(1, 22))),
                                 ('z80', 'sys32-sound', dict(roles=('soundcpu',), caps={'insn_masked': 4096},
                                                             windows=((0xe000, 0x10000),), length=(4, 4), guard='mask'))))
    report_shape = ReportShape('sys32_conversion', 'sys32_checks')
    # The arcade platforms of the cover services, as the Konami boards' (75: ScreenScraper's Mame).
    catalogues = Catalogues(libretro='libretro-thumbnails/MAME', screenscraper=75, thegamesdb=23, igdb='arcade', arcadeitalia=True,
                            local_catalogue='assets/sys32-catalogue.json')
    library_layout = LibraryLayout(folder='sys32')
    # A romset ZIP whose program ROMs are in the catalogue (by CRC, never by name), as the CPS boards.
    identify = Identify(path_order=29)

    def available(self) -> bool:
        return False                    # no conversion loop yet (docs/SYSTEM32.md)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix != '.zip' or selected_system not in (None, self.id):
            return None
        from ..sys32 import looks_like_sys32_zip
        try:
            if not looks_like_sys32_zip(path):
                return None
        except ValueError:
            return None
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Sega System 32 romset; the System 32 is in development and not converted yet.')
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
        from ..core import ConversionError
        raise ConversionError('The Sega System 32 is in development: its romsets are recognised, not converted yet.')


SEGA_SYSTEM32 = SegaSystem32Profile()
