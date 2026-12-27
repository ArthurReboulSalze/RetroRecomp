"""Sega Saturn profile (experimental, developer only, from 6 December 2026).

What it converts: a Saturn disc as the player gives it (a CUE sheet with its BIN files, a CHD or an ISO), with the player's own BIOS
(checked by its hash, never shipped). The machine is two Hitachi SH-2 (SH7604), the SCU with its DSP and DMA, VDP1 and VDP2, the
sound 68000 with the SCSP and its DSP, the SMPC and the CD block.

The machine is offered nowhere: developer only, `available` false. Its engine is saturnllr by mstan (retrorecomp/saturn_engine.py).
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape

# Where SH-2 code may run: the BIOS (512 KiB), low work RAM (1 MiB) and high work RAM (1 MiB), at their cached addresses.
APERTURES = ((0x00000000, 0x00080000), (0x00200000, 0x00300000), (0x06000000, 0x06100000))


class SegaSaturnProfile(SystemProfile):
    id = 'saturn'
    name = 'Sega Saturn'
    extensions = ('.chd', '.cue', '.iso')
    # Claimed by what the disc holds only (identify_path), never by the extension stage: a `.bin` or `.img` is a cartridge or another
    # machine's disc, a `.m3u` a playlist of any machine.
    claimed_by_content = ('.ccd', '.img', '.bin', '.m3u')
    export_folder = 'Sega Saturn'
    video_modes = ('ntsc', 'pal')
    status = 'experimental'
    linux = 'pending'     # the engine's software video is the Linux route; not built there yet
    developer_only = True
    scope_note = ("Sega Saturn discs with the player's own BIOS (MPR-17933, North America, first); "
                  'in development: no installation offers it yet')
    # Two SH-2 (master and slave) and the sound 68000; the SCU DSP and the SCSP DSP are reported by the engine beside them.
    cpus = (Cpu('sh2', 'main', 'instructions'), Cpu('sh2', 'sub', 'instructions'), Cpu('m68000', 'sound', 'instructions'))
    media_kinds = ('disc',)
    firmware = ('bios',)
    # The engine's own whole-machine state (format version 1), not the 16-bit family's envelope: no machine number is taken there.
    quick_state_family = 'saturn'
    # 32 KiB of backup RAM, kept beside the game.
    capabilities = Capabilities(battery=True)
    # The game reads its disc in place: nothing may follow it in the file (as the PlayStation and the CD-i).
    identity_trailer = False
    stamp_groups = ('disc_pack', 'conversion_gates')
    default_frames = 6400                                # the preparation's own route (saturn_title.PREPARE_FRAMES): the demo, then play
    quick_frames = 6400
    fallback_display = 'opcodes'
    # The per-game generated files of the simulation identity, below the build project: the title manifest the converter writes from the
    # disc and the native code the engine's build generates from it.
    simulation_sources = (SimulationSource('title/title.json'), SimulationSource('native-inputs/*.c'))
    # The components compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/saturn-engine.md',)
    # The player shell: the engine's runner hands its machine to our host (native/saturn_machine/saturn_host.c).
    host_adapter = 'adapters/rrhk_saturn.c'
    option_keys = (OptionKey('saturn_bios', kind='path', label='saturn_bios'),)
    # A path is an instruction's address and length where it was seen, and its place in the disc or the BIOS: numbers, no ROM byte.
    path_spec = PathSpec(order=37, sections=(('sh2', 'saturn'),),
                         source_bounds=(('disc', (1, 1 << 32)), ('bios', (1, 1 << 19))),
                         required_sources=('disc',), hashed_sources=('disc', 'bios'),
                         shapes=(('sh2', 'saturn', dict(roles=('disc', 'bios'), caps={'insn': 65536, 'span': 16384}, windows=APERTURES,
                                                        contained=True, length=(2, 2), length_align=2, offset_align=2,
                                                        address_align=2, span_max=1 << 20)),))
    report_shape = ReportShape('saturn_conversion', 'saturn_checks')
    # No catalogue is reviewed yet (no cover is fetched for it).
    catalogues = Catalogues()
    library_layout = LibraryLayout(folder='saturn')
    # A CHD, a CUE sheet or an ISO is also the container of other machines' discs: it is claimed by what the disc holds.
    identify = Identify(path_order=71)

    def available(self) -> bool:
        return False                    # in development: offered to nobody

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Nothing is claimed, opened or announced while the machine is offered to nobody; a chosen console says why.
        if suffix not in self.extensions + self.claimed_by_content or selected_system != self.id and not self.available():
            return None
        from ..saturn import recognise
        verdict = recognise(path)
        if verdict is None:
            return None
        if isinstance(verdict, str):
            raise UnsupportedConsoleError(verdict)
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Sega Saturn disc; the Sega Saturn is in development and not converted yet.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Sega Saturn; choose Automatic or Sega Saturn.', self.id)
        return self

    def read_rom(self, path: Path):
        from ..saturn import read_input
        return read_input(path)

    def default_video_mode(self, path: Path) -> str:
        try:
            from ..saturn_disc import describe
            return describe(path).header.video_mode
        except (OSError, ValueError):
            return 'ntsc'

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..saturn_bios import bios_identity
        settings['machine_identity'] = bios_identity(options.get('saturn_bios'))
        settings.pop('saturn_bios', None)

    def convert(self, path, **options):
        from ..saturn_conversion import convert
        return convert(path, **options)


SEGA_SATURN = SegaSaturnProfile()
