"""Amiga CD32 profile (experimental, developer only, from 22 December 2026: see docs/AMIGA_CD32.md).

What it will convert: a CD32 disc as the player gives it (a CHD, a CUE sheet with its BIN files, or an ISO), with the player's own
Kickstart and extended ROM. The machine is an Amiga 1200 (68EC020, AGA, 2 MiB of chip RAM) with a CD drive, the Akiko chip and 1 KiB of
battery memory.

The discs are recognised, and a developer's tool converts them (tools/amiga_cd32_convert.py, amiga_cd32_conversion.py). The machine is offered nowhere yet: developer only,
`available` false, and `convert` below refuses.
WHDLoad installs of CD32 games are not this machine's: they stay the Amiga 1200's (systems/amiga.py).
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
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
    status = 'experimental'
    linux = 'pending'
    # The per-game generated files of the simulation identity, below the build project: the Amiga's step functions, the same generator.
    simulation_sources = (SimulationSource('native/steps/*.cpp'), SimulationSource('native/steps/*.c'))
    notice_files = ('licenses/vamiga.md', 'licenses/copperscreen.md', 'licenses/disc-decoders.md')      # the machine, its Akiko and the disc's decoders
    developer_only = True
    stamp_groups = ('disc_pack', 'conversion_gates')
    host_adapter = 'adapters/rrhk_cd32.c'
    # The Amiga's number: the bytes at an instruction of the game the interpreter ran in a player's own session.
    feedback_kinds = frozenset({22})
    # The game ends with its disc, read in place from the end of the file: nothing may follow it (as the PlayStation).
    identity_trailer = False
    scope_note = 'Amiga CD32 discs; in development: they are recognised, and converted by a developer\'s tool only'
    cpus = (Cpu('m68ec020', 'main', 'instructions'),)
    media_kinds = ('disc',)
    # The quick state is the 16-bit family's file (console16_state.c), machine number 18, the payload the whole machine (cd32_machine.cpp).
    quick_state_family = 'rr16'
    # 1 KiB of battery memory, on the machine.
    capabilities = Capabilities(battery=True)
    default_frames = 3000
    quick_frames = 3000
    fallback_display = 'opcodes'
    # The Amiga's generator: one step per instruction seen running, compiled from the Core's own processor (retrorecomp/amiga_codegen.py).
    observed_code = ObservedCode('amiga_codegen:moira_bodies', 'rr_amiga_', 'RrAmigaStep', APERTURES,
                                 source_extension='.cpp', steps_head='#include "step_semantics.h"\n', index_extension='.c')
    # A path is an instruction's address and length where it was seen, and its place in the disc or a ROM: numbers, no ROM byte.
    path_spec = PathSpec(order=39, sections=(('m68k', 'cd32'),),
                         source_bounds=(('disc', (1, 1 << 32)), ('kickstart', (0x80000, 0x80000)), ('extended', (0x80000, 0x80000))),
                         required_sources=('disc',), hashed_sources=('disc', 'kickstart', 'extended'),
                         shapes=(('m68k', 'cd32', dict(roles=('disc', 'kickstart', 'extended'), caps={'insn': 65536, 'span': 16384},
                                                       windows=tuple((low, last) for low, last, _ in APERTURES), contained=True, length=(2, 22), length_align=2,
                                                       offset_align=2, address_align=2, span_max=131072)),))
    report_shape = ReportShape('amiga_cd32_conversion', 'cd32_checks')
    # No catalogue is reviewed yet (no cover is fetched for it).
    catalogues = Catalogues()
    library_layout = LibraryLayout(folder='cd32')
    # A CHD, a CUE sheet or an ISO is also the container of other machines' discs: it is claimed by what the disc holds.
    identify = Identify(path_order=72)

    def available(self) -> bool:
        return False                    # in development: offered to nobody

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix not in self.extensions + self.claimed_by_content or selected_system != self.id and not self.available():
            return None
        from ..amiga_cd32 import recognise
        verdict = recognise(path)
        if verdict is None:
            return None
        if isinstance(verdict, str):
            raise UnsupportedConsoleError(verdict)
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: an Amiga CD32 disc; the Amiga CD32 is in development and not converted yet.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Amiga CD32; choose Automatic or Amiga CD32.', self.id)
        return self

    def read_rom(self, path: Path):
        from ..amiga_cd32 import read_input
        return read_input(path)

    def default_video_mode(self, path: Path) -> str:
        return 'pal'

    def convert(self, path, **options):
        raise UnsupportedConsoleError(f'{Path(path).name}: the Amiga CD32 is in development and not converted yet.')


AMIGA_CD32 = AmigaCd32Profile()
