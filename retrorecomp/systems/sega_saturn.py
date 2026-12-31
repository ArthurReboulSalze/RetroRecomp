"""Sega Saturn profile (experimental; in development from 6 December 2026, open to players from 1.20.0).

What it converts: a North American or Japanese Saturn disc as the player gives it (a CUE sheet with its BIN files, a CHD, a CloneCD set or an
image alone; a CUE sheet and its BIN files also in one ZIP), with the player's own BIOS (checked by its hash, never shipped). The machine is two Hitachi SH-2 (SH7604), the SCU with its DSP and DMA, VDP1 and VDP2, the
sound 68000 with the SCSP and its DSP, the SMPC and the CD block.

Its engine is saturnllr by mstan (retrorecomp/saturn_engine.py).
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
    linux = 'witnessed'   # two games converted on Debian 13 (WSL), 26 and 27 December 2026: pictures, sound and counts equal to Windows' (docs/SEGA_SATURN.md); not played there
    scope_note = ("North American and Japanese Sega Saturn discs, with the player's own BIOS of the disc's region; "
                  'experimental: many discs were never tried, and European ones are refused')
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
    # disc, the native code the engine's build generates from it, and the words of which the second SH-2 has its own copy (saturn_words.py).
    simulation_sources = (SimulationSource('title/title.json'), SimulationSource('build/native-inputs/*.c'),
                          SimulationSource('host/saturn_game_config.h', keep=r'#define RR_SATURN_OWN_WORDS .*'))
    # The components compiled into its games (retrorecomp/notices.py): the engine and the decoders of the disc the game holds. The player shell's are added.
    notice_files = ('licenses/saturn-engine.md', 'licenses/disc-decoders.md')
    # Multiplayer, the delay tier: a field costs too much to run it again (docs/SEGA_SATURN.md); the engine's digest compares the two seats.
    netplay_session = True
    netplay_rollback = False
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
    # ScreenScraper 22, TheGamesDB 17 and libretro's folder were read on their own pages on 31 December 2026. IGDB's page refused the read that day: no
    # slug is declared (the empty string) until its platform is read.
    catalogues = Catalogues(libretro='libretro-thumbnails/Sega_-_Saturn', screenscraper=22, thegamesdb=17, igdb='')
    library_layout = LibraryLayout(folder='saturn')
    # A CHD, a CUE sheet or an ISO is also the container of other machines' discs: it is claimed by what the disc holds.
    identify = Identify(path_order=71)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix not in self.extensions + self.claimed_by_content + ('.zip',):
            return None
        if suffix == '.zip':
            from ..disc_zip import disc_view
            path, suffix = disc_view(path, suffix)      # a zipped CUE sheet and its BIN files: read as the sheet unpacked
            if suffix not in self.extensions:
                return None
        from ..saturn import recognise
        verdict = recognise(path)
        if verdict is None:
            return None
        if isinstance(verdict, str):
            raise UnsupportedConsoleError(verdict)
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Sega Saturn; choose Automatic or Sega Saturn.', self.id)
        return self

    def read_rom(self, path: Path):
        from ..disc_zip import disc_path
        from ..saturn import read_input
        return read_input(disc_path(path))

    def disc_header(self, path: Path):
        """The header of the disc at `path` (its areas, its video standard), None when it cannot be read."""
        from ..disc_zip import disc_path
        from ..saturn_disc import describe
        try:
            return describe(disc_path(path)).header
        except (OSError, ValueError):
            return None

    def default_video_mode(self, path: Path) -> str:
        header = self.disc_header(path)
        return header.video_mode if header else 'ntsc'

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..saturn_bios import bios_identity
        bios = options.get('saturn_bios')
        # `item` is a row of the queue: the disc's areas are read from its file. They matter for a folder with a BIOS of each zone.
        header = self.disc_header(item.path) if bios else None
        settings['machine_identity'] = bios_identity(bios, header.area if header else None)
        settings.pop('saturn_bios', None)

    def convert(self, path, **options):
        from ..disc_zip import disc_path
        from ..saturn_conversion import convert
        return convert(disc_path(path), **options)


SEGA_SATURN = SegaSaturnProfile()
