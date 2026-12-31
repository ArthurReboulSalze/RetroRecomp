"""Commodore CDTV profile (from 23 December 2026, supported from 31 December 2026 on the owner's acceptance: see docs/AMIGA_CDTV.md).

What it converts: a CDTV disc as the player gives it (a CHD, a CUE sheet with its BIN files, or an ISO), with the player's own Kickstart 1.3 and
extended ROM 1.0. The machine is an Amiga 500 with 1 MiB of chip RAM beside a CD drive with its controller and 2 KiB of battery memory.

The discs, the ROMs, the sound, the machine's frame and the conversion are the Amiga CD32's (amiga_cd32*.py,
native/amiga_cd32), with the board of native/amiga_cdtv.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, ObservedCode, PathSpec, ReportShape

# Where 68000 code may run on the machine as sold: chip RAM (1 MiB), the extended ROM and the Kickstart (256 KiB each).
# (first address, last address, the end no instruction crosses)
APERTURES = ((0x000000, 0x100000, 0x100000), (0xF00000, 0xF40000, 0xF40000), (0xFC0000, 0x1000000, 0x1000000))


class AmigaCdtvProfile(SystemProfile):
    id = 'cdtv'
    name = 'Commodore CDTV'
    extensions = ('.chd', '.cue', '.iso')
    # Claimed by what the disc holds only (identify_path): a `.bin` is a cartridge or another machine's disc.
    claimed_by_content = ('.bin',)
    export_folder = 'Commodore CDTV'
    video_modes = ('pal', 'ntsc')
    status = 'supported'
    linux = 'witnessed'        # 31 December 2026: Psycho Killer, both cores, converted in WSL Debian 13 with the build kit, every check passed
    # The per-game generated files of the simulation identity, below the build project: the Amiga's step functions, the same generator.
    simulation_sources = (SimulationSource('native/steps/*.cpp'), SimulationSource('native/steps/*.c'))
    notice_files = ('licenses/vamiga.md', 'licenses/mame-cdtv.md', 'licenses/copperscreen.md', 'licenses/disc-decoders.md')      # the machine, its drive (and its head's times) and the disc's decoders
    # The Amiga's groups: the native code is written by its generator (retrorecomp/amiga_codegen.py).
    stamp_groups = ('disc_pack', 'm68k_observed', 'hostkit_computer', 'conversion_gates', 'm68k_media_knowledge', 'path_records',
                    'neogeo_codegen', 'm68000_state_rules')
    # The board beside the Amiga, for a build and a quick state (retrorecomp/amiga_cd32_build.py).
    board_sources = ('native/amiga_cdtv/cdtv_board.cpp', 'native/amiga_cdtv/cr511.cpp', 'native/amiga_cdtv/cr511.h', 'native/amiga_cdtv/tpi6525.h')
    host_adapter = 'adapters/rrhk_cdtv.c'
    # The Amiga's number: the bytes at an instruction of the game the interpreter ran in a player's own session.
    feedback_kinds = frozenset({22})
    # The game ends with its disc, read in place from the end of the file: nothing may follow it (as the Amiga CD32).
    identity_trailer = False
    scope_note = "Commodore CDTV discs (CHD, CUE/BIN, ISO) with the player's own Kickstart 1.3 and extended ROM 1.0"
    cpus = (Cpu('m68000', 'main', 'instructions'),)
    media_kinds = ('disc',)
    firmware = ('roms',)
    # The player's two ROMs: the folder that holds them, or one file with both.
    option_keys = (OptionKey('cdtv_roms', kind='path', label='cdtv_roms'),)
    # The quick state is the 16-bit family's file (console16_state.c), machine number 20, the payload the whole machine (cd32_machine.cpp).
    quick_state_family = 'rr16'
    # 2 KiB of battery memory, on the machine.
    capabilities = Capabilities(battery=True, mouse=True, keyboard=True)
    default_frames = 3000
    quick_frames = 3000
    fallback_display = 'opcodes'
    # The Amiga's generator: one step per instruction seen running, compiled from the Core's own processor (retrorecomp/amiga_codegen.py).
    observed_code = ObservedCode('amiga_codegen:moira_bodies', 'rr_amiga_', 'RrAmigaStep', APERTURES,
                                 source_extension='.cpp', steps_head='#include "step_semantics.h"\n', index_extension='.c')
    # A path is an instruction's address and length where it was seen, and its place in the disc or a ROM: numbers, no ROM byte.
    path_spec = PathSpec(order=41, sections=(('m68k', 'cdtv'),),
                         source_bounds=(('disc', (1, 1 << 32)), ('kickstart', (0x40000, 0x40000)), ('extended', (0x40000, 0x40000))),
                         required_sources=('disc',), hashed_sources=('disc', 'kickstart', 'extended'),
                         shapes=(('m68k', 'cdtv', dict(roles=('disc', 'kickstart', 'extended'), caps={'insn': 65536, 'span': 16384},
                                                       windows=tuple((low, last) for low, last, _ in APERTURES), contained=True, length=(2, 10), length_align=2,
                                                       offset_align=2, address_align=2, span_max=131072)),))
    report_shape = ReportShape('amiga_cd32_conversion', 'cdtv_checks')
    # ScreenScraper 129 and libretro's folder were read on their own pages on 31 December 2026. TheGamesDB's list has no CDTV (0). IGDB's page
    # refused the read that day: no slug is declared (the empty string) until its platform is read.
    catalogues = Catalogues(libretro='libretro-thumbnails/Commodore_-_CDTV', screenscraper=129, thegamesdb=0, igdb='')
    library_layout = LibraryLayout(folder='cdtv')
    # A CHD, a CUE sheet or an ISO is also the container of other machines' discs: it is claimed by what the disc holds.
    identify = Identify(path_order=73)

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
            raise UnsupportedConsoleError(f'{path.name}: a Commodore CDTV disc; this installation does not carry the Commodore CDTV files.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Commodore CDTV; choose Automatic or Commodore CDTV.', self.id)
        return self

    def read_rom(self, path: Path):
        from ..amiga_cd32 import read_input
        return read_input(path, self.id)

    def default_video_mode(self, path: Path) -> str:
        return 'pal'

    def convert(self, path, **options):
        from ..amiga_cd32_conversion import convert
        return convert(path, system=self.id, amiga_kickstart=options.pop('cdtv_roms', None), **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..amiga_cd32_rom import machine_identity
        settings['machine_identity'] = machine_identity(options.get('cdtv_roms'), self.id)
        settings.pop('cdtv_roms', None)


AMIGA_CDTV = AmigaCdtvProfile()
