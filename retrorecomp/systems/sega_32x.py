"""Sega 32X profile (experimental, developer only, from 2 December 2026: see docs/SEGA_32X.md).

What it will convert: a 32X cartridge, from the player's own dump. The machine is a Mega Drive with an adapter that holds two SH-2
(SH7604), 256 KiB of SDRAM, a frame-buffer video chip mixed with the Mega Drive's picture, and PWM sound.

Today the profile reads a cartridge by its module header and converts nothing: the machine is offered nowhere (developer only,
`available` false) until its conversion loop exists.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape

# Where SH-2 code may be: the cartridge, SDRAM, and the cache's data array some games run from (one per CPU). Cache-through views are folded.
SH2_WINDOWS = ((0x02000000, 0x02400000), (0x06000000, 0x06040000), (0xC0000000, 0xC0001000))


class Sega32XProfile(SystemProfile):
    id = 's32x'
    name = 'Sega 32X'
    extensions = ('.32x',)
    archived_rom_limits = (('.32x', 4 * 1024 * 1024),)
    export_folder = 'Sega 32X'
    video_modes = ('ntsc', 'pal')
    status = 'experimental'
    # Multiplayer: the delay tier, every PC waiting for every pad. The machine has its in-process snapshot (the host's F8 and F9 in a match, and a correction when it is
    # asked for by hand), but a frame of four processors is too dear to be run again five times in one (docs/SEGA_32X.md). Two pads, four for a cartridge that declares the Team Player.
    netplay_session = True
    netplay_rollback = False
    netplay_seats = 4
    netplay_seats_ceiling = True
    linux = 'pending'
    developer_only = True
    scope_note = 'Sega 32X cartridges; not converted yet: the machine is in development'
    # Four processors, four counters that are never added: the Mega Drive's 68000, the master and the slave SH-2, the sound Z80.
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('sh2', 'sub', 'instructions'), Cpu('sh2', 'sub2', 'instructions'),
            Cpu('z80', 'sound', 'cycles'))
    media_kinds = ('cartridge',)
    # The Mega Drive half is staged by the Mega Drive's own modules, with its host (s32x_build.py).
    quick_state_family = 'rr16'
    host_adapter = 'adapters/rrhk_md.c'
    stamp_groups = ('megadrive_codegen', 'megadrive_z80', 'md_prefetch', 'guns16', 'conversion_gates')
    # Battery RAM and serial EEPROM cartridges.
    capabilities = Capabilities(battery=True)
    # No kind in native/runtime_feedback.h yet: it waits for the lead's reservation (DECLINED['feedback_kind'] of the registry test).
    feedback_kinds = frozenset()
    # The third-party components its games will hold (the Mega Drive half, the SH-2); the others join with what is compiled.
    notice_files = ('licenses/segagenesisrecomp.md', 'licenses/sh2-recomp-core.md', 'licenses/s32x-machine.md')
    # What a conversion writes that decides the run, below the folder of a game's build (build_cleanup.report_project: s32x/<sha12>, whose `project` is the generated
    # one): the Mega Drive half's files as the Mega Drive's own profile lists them, the SH-2 runs (retrorecomp/s32x_sh2.py) and the machine's settings.
    simulation_sources = (SimulationSource('project/steps/*.c'),
                          SimulationSource('project/generated/*_layout.c', drop=('AUTO-GENERATED',)),
                          SimulationSource('project/md_z80_generated.c'),
                          SimulationSource('project/md_step_semantics.h'),
                          SimulationSource('project/m68000_state_helpers.h'),
                          SimulationSource('project/retro_md_game.h', drop=('RR_MD_TITLE',)),
                          SimulationSource('project/sh2/runs*.c'),
                          SimulationSource('project/sh2/install.c'),
                          SimulationSource('project/s32x_game.h', drop=('RR_S32X_TITLE', 'RR_S32X_VERSION')))
    default_frames = 3600
    quick_frames = 1200
    fallback_display = 'opcodes'
    # Numbers about the cartridge only. A 68000 instruction run from work RAM; a SH-2 entry of the cartridge, an instruction copied
    # from it (address, place in the ROM, length) or a longer copied span. The two SH-2 share one section: the code is the same.
    path_spec = PathSpec(order=32, sections=(('m68k', 's32x'), ('sh2', 's32x'), ('z80', 's32x-sound')),
                         source_bounds=(('rom', (0x800, 4 * 1024 * 1024)),), required_sources=('rom',), hashed_sources=('rom',),
                         shapes=(('m68k', 's32x', dict(roles=('rom',), caps={'phys': 65536, 'insn': 2048},
                                                       entry_align=2, entry_min=0x200, entry_tail=8,
                                                       windows=((0xe00000, 0x1000000),), contained=True,
                                                       length=(2, 16), length_align=2, address_align=2)),
                                 ('sh2', 's32x', dict(roles=('rom',), caps={'insn': 65536, 'span': 16384}, windows=SH2_WINDOWS,
                                                      contained=True, length=(2, 2), length_align=2, offset_align=2, address_align=2,
                                                      span_max=0x40000)),
                                 ('z80', 's32x-sound', dict(roles=('rom',), caps={'insn': 32768}, windows=((0, 0x4000), (0x8000, 0x10000)),
                                                            length=(4, 4), guard='derived'))))
    report_shape = ReportShape('s32x_conversion', 's32x_checks')
    # ScreenScraper 19, TheGamesDB 33 and libretro's folder were read on their own pages on 2 December 2026. IGDB's page refused the read
    # that day: no slug is declared (the empty string) until its platform is read.
    catalogues = Catalogues(libretro='libretro-thumbnails/Sega_-_32X', screenscraper=19, thegamesdb=33, igdb='')
    library_layout = LibraryLayout(folder='s32x')
    # `.32x` is this machine's alone; the header is checked all the same, since a Mega Drive file may be renamed.
    identify = Identify(path_order=70)

    def available(self) -> bool:
        return False                    # developer only: a conversion is started by its developer (docs/SEGA_32X.md)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix not in self.extensions or selected_system != self.id and not self.available():
            return None
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Sega 32X; choose Automatic or Sega 32X.', self.id)
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Sega 32X cartridge; the 32X is in development and not converted yet.')
        return self

    def read_rom(self, path: Path):
        from ..s32x import read_32x_rom
        return read_32x_rom(path)

    def default_video_mode(self, path: Path) -> str:
        standard = self.read_rom(path).standard
        return 'pal' if standard == 'pal' else 'ntsc'

    def convert(self, path: Path, **options) -> Path:
        from ..s32x_conversion import convert
        return convert(path, **options)


SEGA_32X = Sega32XProfile()
