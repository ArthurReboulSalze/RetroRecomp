"""Mega-CD / Sega CD profile (in development from 2 December 2026, supported from 13 December 2026: see docs/MEGACD.md).

What it converts: a Mega-CD disc as the player gives it (a CHD, or a CUE sheet with its BIN files, or an ISO), from every zone (US, Europe at
50 Hz, Japan), with the player's own BIOS of the disc's zone (checked by its hash, never shipped). The machine is the Mega Drive's picture, sound and
Z80 around two 68000: the console's own and the CD unit's, with the drive, its controller, the RF5C164 sample chip and the rotation and scaling chip.

The profile recognises a Mega-CD disc by its boot sector and the BIOS files by their hash; `megacd_conversion.py` converts it. Its engine is mstan's
segacdrecomp, pinned.

The Mega-CD is a machine of its own: it reuses the Mega Drive's files as they are and changes none of them.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape, SharedKnowledge

# Where code may run. The main 68000: the BIOS, the window on the CD unit's program RAM, the word RAM and the console's work RAM. The CD unit's
# 68000: its program RAM and the word RAM as it sees it. The Z80: its own 8 KiB.
MAIN_APERTURES = ((0x000000, 0x020000), (0x020000, 0x040000), (0x200000, 0x240000), (0xff0000, 0x1000000))
SUB_APERTURES = ((0x000000, 0x080000), (0x080000, 0x0e0000))


class MegaCdProfile(SystemProfile):
    id = 'megacd'
    name = 'Mega-CD'
    extensions = ('.chd', '.cue', '.iso')
    claimed_by_content = ('.bin', '.img')      # a bare raw image: claimed by its boot sector only, never by the extension stage
    export_folder = 'Mega-CD'
    video_modes = ('ntsc', 'pal')
    status = 'supported'       # the owner's decision of 13 December 2026, after his play test (G14; docs/QUALIFICATION.md)
    linux = 'witnessed'        # December 2026: Sonic CD converted on Debian 13 (WSL), same simulation identity (docs/MEGACD.md)
    scope_note = "Mega-CD / Sega CD discs of every zone with the player's own BIOS of the disc's zone (a Japanese disc: a Mega-CD 2 BIOS)"
    # Three processors, three counters that are never added. The CD unit's 68000 has the role `sub` (decided for every machine with several main CPUs).
    cpus = (Cpu('m68000', 'main', 'instructions'), Cpu('m68000', 'sub', 'instructions'), Cpu('z80', 'sound', 'instructions'))
    media_kinds = ('disc',)
    firmware = ('bios',)
    quick_state_family = 'rr16'          # the quick-state file of the 16-bit family (megacd_state.c)
    # The 8 KiB of backup RAM the CD unit keeps, formatted by the game's machine (a game refuses an unformatted one).
    capabilities = Capabilities(guns=('menacer', 'justifier'), battery=True)
    # The game will end with its disc, read in place from the end of the file: nothing may follow it (as the PlayStation).
    identity_trailer = False
    host_adapter = 'adapters/rrhk_megacd.c'
    stamp_groups = ('conversion_gates', 'disc_pack', 'guns16', 'z80_boards', 'megadrive_codegen', 'megadrive_z80', 'neogeo_build', 'm68000_state_rules', 'md_prefetch',
                   'path_records')
    # The Mega Drive's numbers in this machine's own file: 5 an instruction of the BIOS (its address and its length, no byte), 6 a 68000 instruction in RAM, 7 the Z80's
    # RAM; the processor is in the high byte of the auxiliary word (native/megacd_machine/megacd_main.c, megacd_conversion.hints).
    feedback_kinds = frozenset({5, 6, 7})
    feedback_limit = 65536                  # a new part of a game brings thousands of distinct instructions at once
    default_frames = 3600
    quick_frames = 2400
    fallback_display = 'opcodes'
    # The per-game generated files of the simulation identity, below the build project (`megacd/<sha12>`): the steps of the three processors, the zone and the pads, the gun.
    simulation_sources = (SimulationSource('game/steps/steps_*.c'), SimulationSource('game/z80cpu0/z80_steps.inc'),
                          SimulationSource('game/megacd_game.h', drop=('RR_MEGACD_TITLE', 'RR_MEGACD_VERSION')), SimulationSource('game/retro_gun_game.h'))
    # Multiplayer (docs/MEGACD.md, section 5): the delay tier. The snapshot is right, but a frame costs too much to run several of them again in 16.7 ms.
    netplay_session = True
    netplay_seats = 2
    netplay_rollback = False
    notice_files = ('licenses/segacdrecomp.md', 'licenses/superzazu-z80.md', 'licenses/geolith.md', 'licenses/disc-decoders.md')
    option_keys = (OptionKey('megacd_bios', kind='path', label='megacd_bios'),)
    # A path is an instruction's address, its length and the bytes' place in the disc or the BIOS: numbers, no byte of either.
    path_spec = PathSpec(order=31, sections=(('m68k', 'megacd'), ('m68k-sub', 'megacd-sub'), ('z80', 'megacd-sound')),
                         source_bounds=(('disc', (1, 1 << 32)), ('bios', (1, 1 << 20))),
                         required_sources=('disc',), hashed_sources=('disc', 'bios'),
                         shapes=(('m68k', 'megacd', dict(roles=('disc', 'bios'), caps={'insn': 65536}, windows=MAIN_APERTURES, contained=True,
                                                         length=(2, 10), length_align=2, offset_align=2, address_align=2)),
                                 ('m68k-sub', 'megacd-sub', dict(roles=('disc', 'bios'), caps={'insn': 65536}, windows=SUB_APERTURES,
                                                                 contained=True, length=(2, 10), length_align=2, offset_align=2,
                                                                 address_align=2)),
                                 ('z80', 'megacd-sound', dict(roles=('disc', 'bios'), caps={'insn': 32768}, windows=((0, 0x2000),),
                                                              length=(1, 4), guard='derived'))))
    # The paths travel as the experimental tier of the base (retrorecomp/megacd_knowledge.py): rows of the player's disc and BIOS for both 68000,
    # qualified for the engine revision that validated them, withdrawn with the machine's name (path_profiles.EXPERIMENTAL_SHARED). The quick
    # check is not taken from received paths: what a route reaches is found by playing it.
    shared_knowledge = SharedKnowledge('experimental', withdrawable=True, quick_check_from_shared=False, module='megacd_knowledge')
    report_shape = ReportShape('megacd_conversion', 'megacd_checks')
    # The cover folder of libretro was checked on 2 December 2026. ScreenScraper, TheGamesDB and IGDB are not reviewed yet (None).
    catalogues = Catalogues(libretro='libretro-thumbnails/Sega_-_Mega-CD_-_Sega_CD', screenscraper=20, thegamesdb=21,        # read 2 December 2026
                            igdb='')                                    # its platform page could not be read: none until it is
    library_layout = LibraryLayout(folder='megacd')
    # A CHD, a CUE sheet or an ISO is also the container of other machines' discs: it is claimed by what the disc holds, never by its extension.
    identify = Identify(path_order=62)

    def available(self) -> bool:
        from ..megacd_conversion import converter_available
        return converter_available()

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        # Nothing is claimed, opened or announced by an installation without the machine's files; a chosen console says why.
        if suffix not in self.extensions + self.claimed_by_content + ('.zip',) or selected_system != self.id and not self.available():
            return None
        if suffix == '.zip':
            from ..disc_zip import disc_view
            path, suffix = disc_view(path, suffix)      # a zipped CUE sheet and its BIN files: read as the sheet unpacked
            if suffix not in self.extensions:
                return None
        from ..megacd import recognise
        verdict = recognise(path)
        if verdict is None:
            return None
        if isinstance(verdict, str):
            raise UnsupportedConsoleError(verdict)
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: a Mega-CD disc; this installation does not carry the Mega-CD files.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Mega-CD; choose Automatic or Mega-CD.', self.id)
        return self

    def read_rom(self, path: Path):
        from ..disc_zip import disc_path
        from ..megacd import read_input
        return read_input(disc_path(path))

    def default_video_mode(self, path: Path) -> str:
        from ..disc_zip import disc_path
        from ..megacd import video_mode
        return video_mode(disc_path(path))

    def convert(self, path, **options):
        from ..disc_zip import disc_path
        from ..megacd_conversion import convert
        return convert(disc_path(path), **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..core import ConversionError
        from ..disc_zip import disc_path
        from ..guns16 import disc_gun
        from ..megacd import machine_identity, read_input
        from ..peripherals import row_of
        from ..request_rows import hold
        try:
            disc = read_input(disc_path(item.path))
        except (ConversionError, OSError, ValueError):
            disc = None
        settings['machine_identity'] = machine_identity(disc or item, options.get('megacd_bios'))
        if disc:
            hold(settings, {'gun': row_of(disc_gun(disc.identity.serial))})
        settings.pop('megacd_bios', None)


MEGA_CD = MegaCdProfile()
