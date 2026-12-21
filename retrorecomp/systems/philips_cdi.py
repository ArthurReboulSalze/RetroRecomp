"""Philips CD-i profile (supported from 13 December 2026 on the owner's acceptance; in development since 2 December 2026: see docs/CDI.md).

What it converts: a CD-i disc as the player gives it (a CHD, or a CUE sheet with its BIN files, in raw sectors), with the player's
own player ROM (checked by its hash, never shipped). The machine is an SCC68070 (a 68000-family CPU with its own exception frames,
cycle counts and on-chip devices), the MCD212 video, the CD interface with ADPCM sound, a pointing device and 8 KiB of battery
memory with a clock.

The profile recognises a CD-i disc by its volume label and the player ROMs by their hash. The conversion exists (`cdi_conversion.py`) and is
offered to every player. Its engine is cdiPC (vs-sr-dev/cdipc, MIT), pinned in
`cdi_engine.py`.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape

# Where SCC68070 code may run on a base player: the two banks of RAM (512 KiB each) and the player ROM (512 KiB).
APERTURES = ((0x000000, 0x080000), (0x200000, 0x280000), (0x400000, 0x480000))


def _refused(verdict) -> UnsupportedConsoleError:
    """A refusal that names the machine: the window's row says « Philips CD-i » and why, never « Unknown system »."""
    refused = UnsupportedConsoleError(str(verdict))
    refused.detected_system, refused.refusal = 'cdi', verdict.key
    return refused


class PhilipsCdiProfile(SystemProfile):
    id = 'cdi'
    name = 'Philips CD-i'
    extensions = ('.chd', '.cue', '.iso')
    export_folder = 'Philips CD-i'
    video_modes = ('pal', 'ntsc')
    status = 'supported'
    linux = 'witnessed'   # three discs converted on Debian 13 (WSL), 3 December 2026: traces equal to Windows', byte for byte; not played there
    scope_note = "Philips CD-i discs for the base player (no Digital Video cartridge) with the player's own player ROM (CD-i 220 F2 or CD-i 200)"
    # A name of its own: the SCC68070 runs the 68000's instructions with other frames, cycles and devices, and no file of the
    # 68000 family is built into this machine.
    cpus = (Cpu('scc68070', 'main', 'instructions'),)
    media_kinds = ('disc',)
    firmware = ('player_rom',)
    # The quick state is the 16-bit family's file (console16_state.c), machine number 13, the payload the machine's list of members (cdi_access.inc).
    quick_state_family = 'rr16'
    host_adapter = 'adapters/rrhk_cdi.c'
    # The pointing device (mouse, or the pad moving the pointer) and the 8 KiB of NVRAM.
    capabilities = Capabilities(mouse=True, battery=True)
    # The game will end with its disc, read in place from the end of the file: nothing may follow it (as the PlayStation).
    identity_trailer = False
    stamp_groups = ('disc_pack', 'conversion_gates')
    # The Amiga's number (22, bytes of code), in this machine's own files: the instructions the interpreter ran in a player's game, by their words (docs/CDI.md section 5).
    feedback_kinds = frozenset({22})
    # The player has one controller, a pointer: every seat drives it, together or in turns (proved on one PC, docs/CDI.md section 4).
    netplay_session = True
    netplay_seats = 1
    netplay_shared_only = True
    default_frames = 3600
    quick_frames = 3600
    fallback_display = 'opcodes'
    # The per-game generated files of the simulation identity, below the build project (its native steps and its translated regions).
    simulation_sources = (SimulationSource('g/rr_cdi_forms*.c'), SimulationSource('g/rr_cdi_region*.c'), SimulationSource('g/cdi_game.h', drop=('RR_CDI_TITLE', 'RR_CDI_VERSION')))
    # The third-party component compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/cdipc.md', 'licenses/disc-decoders.md')
    # The second file is the Digital Video cartridge's ROM, optional: only a game with MPEG video is built with it, and only such a game's
    # request holds it (request_identity), so adding it converts no other game again.
    option_keys = (OptionKey('cdi_player_rom', kind='path', label='cdi_player_rom'),
                   OptionKey('cdi_cartridge_rom', signature=False, kind='path', label='cdi_cartridge_rom'))
    # A path is an instruction's address and length where it was seen, and its place in the disc or the ROM: numbers, no ROM byte.
    path_spec = PathSpec(order=27, sections=(('scc68070', 'cdi'),),
                         source_bounds=(('disc', (1, 1 << 32)), ('bios', (1, 1 << 20))),
                         required_sources=('disc',), hashed_sources=('disc', 'bios'),
                         shapes=(('scc68070', 'cdi', dict(roles=('disc', 'bios'), caps={'insn': 65536, 'span': 16384}, windows=APERTURES,
                                                          contained=True, length=(2, 10), length_align=2, offset_align=2,
                                                          address_align=2, span_max=1 << 19)),))
    report_shape = ReportShape('cdi_conversion', 'cdi_checks')
    # ScreenScraper 133 and TheGamesDB 4917 were read on their own platform pages on 2 December 2026. IGDB's pages refused the read that
    # day: no slug is declared (the empty string) until its platform is read.
    catalogues = Catalogues(libretro='libretro-thumbnails/Philips_-_CD-i', screenscraper=133, thegamesdb=4917, igdb='')
    library_layout = LibraryLayout(folder='cdi')
    # A CHD, a CUE sheet or an ISO is also the container of other machines' discs: it is claimed by what the disc holds, never by
    # its extension.
    identify = Identify(path_order=69)

    def available(self) -> bool:
        from ..cdi_conversion import converter_available
        return converter_available()

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix not in self.extensions + ('.zip',) or selected_system != self.id and not self.available():
            return None
        if suffix == '.zip':
            from ..disc_zip import disc_view
            path, suffix = disc_view(path, suffix)      # a zipped CUE sheet and its BIN files: read as the sheet unpacked
            if suffix not in self.extensions:
                return None
        from ..cdi import recognise
        verdict = recognise(path)
        if verdict is None:
            return None
        if verdict is not True:
            raise _refused(verdict)
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Philips CD-i disc; this installation does not carry the CD-i files.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Philips CD-i; choose Automatic or Philips CD-i.', self.id)
        return self

    # The numbered discs of one game (« (Disc 1) », « (Disc 2) ») are one entry, an M3U (rom_sources.disk_sets), when their content
    # says they are a CD-i game's (cdi.claims_set): a CUE sheet or a CHD is also other machines' disc, so the suffix says nothing.
    disk_set = (('.cue', '.chd'), 'cdi-sets')

    def disk_set_claims(self, paths) -> bool:
        from ..cdi import claims_set
        return self.available() and claims_set(paths)

    def identify_playlist(self, path: Path, selected_system: str | None):
        """A set of discs (an M3U) of this machine: itself, its refusal, or None when no disc of it is the CD-i's."""
        from ..cdi import recognise_set
        from ..rom_sources import playlist_owner
        verdict = recognise_set(path, marked=playlist_owner(path) == self.id)
        if verdict is None:
            return None
        if verdict is not True:
            raise _refused(verdict)
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Philips CD-i; choose Automatic or Philips CD-i.', self.id)
        return self

    def read_rom(self, path: Path):
        from ..cdi import read_input
        from ..disc_zip import disc_path
        return read_input(disc_path(path))

    def default_video_mode(self, path: Path) -> str:
        return 'pal'

    def convert(self, path, **options):
        from ..cdi_conversion import convert
        from ..disc_zip import disc_path
        return convert(disc_path(path), **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..cdi import machine_identity
        settings['machine_identity'] = machine_identity(options.get('cdi_player_rom'), options.get('cdi_cartridge_rom'), item)
        settings.pop('cdi_player_rom', None)


PHILIPS_CDI = PhilipsCdiProfile()
