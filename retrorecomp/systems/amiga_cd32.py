"""Amiga CD32 profile (from 22 December 2026, supported from 31 December 2026 on the owner's acceptance: see docs/AMIGA_CD32.md).

What it converts: a CD32 disc as the player gives it (a CHD, a CUE sheet with its BIN files, or an ISO), with the player's own
Kickstart and extended ROM. The machine is an Amiga 1200 (68EC020, AGA, 2 MiB of chip RAM) with a CD drive, the Akiko chip and 1 KiB of
battery memory.

WHDLoad installs of CD32 games are not this machine's: they stay the Amiga 1200's (systems/amiga.py).
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, ObservedCode, PathSpec, ReportShape

# Where 68EC020 code may run on the machine as sold: chip RAM (2 MiB), the extended ROM (512 KiB) and the Kickstart (512 KiB).
# (first address, last address, the end no instruction crosses)
APERTURES = ((0x000000, 0x200000, 0x200000), (0xE00000, 0xE80000, 0xE80000), (0xF80000, 0x1000000, 0x1000000))


class AmigaCd32Profile(SystemProfile):
    id = 'cd32'
    name = 'Amiga CD32'
    extensions = ('.chd', '.cue', '.iso')
    # Claimed by what the disc holds only (identify_path): a `.bin` is a cartridge or another machine's disc.
    claimed_by_content = ('.bin',)
    export_folder = 'Amiga CD32'
    video_modes = ('pal', 'ntsc')
    status = 'supported'
    linux = 'witnessed'        # 31 December 2026: Rise of the Robots, both cores, converted in WSL Debian 13 with the build kit, every check passed
    # The per-game generated files of the simulation identity, below the build project: the Amiga's step functions, the same generator.
    simulation_sources = (SimulationSource('native/steps/*.cpp'), SimulationSource('native/steps/*.c'))
    notice_files = ('licenses/vamiga.md', 'licenses/copperscreen.md', 'licenses/disc-decoders.md')      # the machine, its Akiko and the disc's decoders
    # The Amiga's groups: the native code is written by its generator (retrorecomp/amiga_codegen.py).
    stamp_groups = ('disc_pack', 'm68k_observed', 'hostkit_computer', 'conversion_gates', 'm68k_media_knowledge', 'path_records',
                    'neogeo_codegen', 'm68000_state_rules')
    # The board beside the Amiga, for a build and a quick state (retrorecomp/amiga_cd32_build.py).
    board_sources = ('native/amiga_cd32/akiko.cpp', 'native/amiga_cd32/akiko.h', 'native/amiga_cd32/cd32_board.cpp')
    host_adapter = 'adapters/rrhk_cd32.c'
    # The Amiga's number: the bytes at an instruction of the game the interpreter ran in a player's own session.
    feedback_kinds = frozenset({22})
    # The game ends with its disc, read in place from the end of the file: nothing may follow it (as the PlayStation).
    identity_trailer = False
    scope_note = "Amiga CD32 discs (CHD, CUE/BIN, ISO) with the player's own Kickstart 3.1 (40.60) and extended ROM; no Digital Video cartridge"
    cpus = (Cpu('m68ec020', 'main', 'instructions'),)
    media_kinds = ('disc',)
    firmware = ('roms',)
    # The player's two ROMs: the folder that holds them, or one file with both.
    option_keys = (OptionKey('cd32_roms', kind='path', label='cd32_roms'),)
    # The quick state is the 16-bit family's file (console16_state.c), machine number 19, the payload the whole machine (cd32_machine.cpp).
    quick_state_family = 'rr16'
    # 1 KiB of battery memory, on the machine.
    capabilities = Capabilities(battery=True, mouse=True, keyboard=True)
    default_frames = 3000
    quick_frames = 3000
    fallback_display = 'opcodes'
    # The Amiga's generator: one step per instruction seen running, compiled from the Core's own processor (retrorecomp/amiga_codegen.py).
    observed_code = ObservedCode('amiga_codegen:moira_bodies', 'rr_amiga_', 'RrAmigaStep', APERTURES,
                                 source_extension='.cpp', steps_head='#include "step_semantics.h"\n', index_extension='.c')
    # A path is an instruction's address and length where it was seen, and its place in the disc or a ROM: numbers, no ROM byte.
    path_spec = PathSpec(order=40, sections=(('m68k', 'cd32'),),
                         source_bounds=(('disc', (1, 1 << 32)), ('kickstart', (0x80000, 0x80000)), ('extended', (0x80000, 0x80000))),
                         required_sources=('disc',), hashed_sources=('disc', 'kickstart', 'extended'),
                         shapes=(('m68k', 'cd32', dict(roles=('disc', 'kickstart', 'extended'), caps={'insn': 65536, 'span': 16384},
                                                       windows=tuple((low, last) for low, last, _ in APERTURES), contained=True, length=(2, 22), length_align=2,
                                                       offset_align=2, address_align=2, span_max=131072)),))
    report_shape = ReportShape('amiga_cd32_conversion', 'cd32_checks')
    # ScreenScraper 130, TheGamesDB 4947 and libretro's folder were read on their own pages on 31 December 2026. IGDB's page refused the read that day: no
    # slug is declared (the empty string) until its platform is read.
    catalogues = Catalogues(libretro='libretro-thumbnails/Commodore_-_CD32', screenscraper=130, thegamesdb=4947, igdb='')
    library_layout = LibraryLayout(folder='cd32')
    # A CHD, a CUE sheet or an ISO is also the container of other machines' discs: it is claimed by what the disc holds.
    identify = Identify(path_order=72)

    def available(self) -> bool:
        from ..amiga_cd32_build import CONSOLES, converter_available
        return converter_available(CONSOLES[self.id])

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix not in self.extensions + self.claimed_by_content or selected_system != self.id and not self.available():
            return None
        from ..amiga_cd32 import recognise
        verdict = recognise(path, self.id, selected_system)
        if verdict is None:
            return None
        if isinstance(verdict, str):
            raise UnsupportedConsoleError(verdict)
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: an Amiga CD32 disc; this installation does not carry the Amiga CD32 files.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Amiga CD32; choose Automatic or Amiga CD32.', self.id)
        return self

    def read_rom(self, path: Path):
        from ..amiga_cd32 import read_input
        return read_input(path)

    def default_video_mode(self, path: Path) -> str:
        return 'pal'

    def convert(self, path, **options):
        from ..amiga_cd32_conversion import convert
        return convert(path, system=self.id, amiga_kickstart=options.pop('cd32_roms', None), **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..amiga_cd32_rom import machine_identity
        settings['machine_identity'] = machine_identity(options.get('cd32_roms'), self.id)
        settings.pop('cd32_roms', None)


AMIGA_CD32 = AmigaCd32Profile()
