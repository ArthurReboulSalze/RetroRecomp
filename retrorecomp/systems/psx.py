"""Sony PlayStation profile (supported since 1.7.6, open as experimental in 1.7.1: see docs/PLAYSTATION.md).

The machine is listed when the installation carries the converter's own files (`available()`).

What it converts: a PlayStation disc as the player gives it (a PS1 Classics EBOOT, a CUE sheet with its BIN files, a CloneCD image,
a bare raw image or an ISO), run on the Beetle PSX machine (GPL-2.0, pinned) with the player's own BIOS embedded in the game
(OpenBIOS when he has none: the report then says "free BIOS"), the disc appended to the executable and read in place. The
R3000A instructions it runs become guarded native steps that call the core's own instruction code; the rest runs, counted, on the
core's interpreter. The game executable is GPL-2.0 as a whole and holds no noncommercial code.
"""
from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape, SharedKnowledge

# Physical addresses where R3000A code may run: main RAM (2 MiB), the scratchpad (1 KiB) and the BIOS ROM (512 KiB). The
# segments KUSEG, KSEG0 and KSEG1 are views of the same memory, so a path keeps the physical address only.
APERTURES = ((0x00000000, 0x00200000), (0x1f800000, 0x1f800400), (0x1fc00000, 0x1fc80000))
# The extensions only the PlayStation reads here (`.img` is a CloneCD or raw disc image, read by no other machine); a `.bin` is
# shared with the cartridge machines and claimed by its content only (identify_path), so it stays in the registry's foreign list.
# `.m3u` is the X68000's (its disk sets): a PlayStation playlist is not claimed until that machine checks the content too.
# `.chd` is shared with the PC Engine CD (path_order 61, after this one): each claims a CHD by what its disc holds, and a CHD this
# reader cannot open or that holds no PlayStation volume is left to it.
DISC_EXTENSIONS = ('.pbp', '.cue', '.ccd', '.iso', '.img', '.chd')
RAW_EXTENSIONS = ('.bin',)


class PlayStationProfile(SystemProfile):
    id = 'psx'
    # The game's exe ends with its disc pack, which the runtime finds from the file's last 24 bytes (psx_pack, psx_session.c):
    # nothing may follow it, so no identity trailer (export_identity). 1.11.0 appended one and its PlayStation exports
    # could not start (« holds no PlayStation pack »; Arthur, 30 Nov 2026).
    identity_trailer = False
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py), below the build project.
    # The BIOS is not in these files, but for the words of it the steps hold: the firmware identity is compared apart.
    simulation_sources = (SimulationSource('g/rr_psx_steps_*.c'),
                          SimulationSource('g/rr_psx_native_table.c'),
                          SimulationSource('g/rr_psx_shard.h'),
                          SimulationSource('g/psx_game.h', drop=('RR_PSX_TITLE', 'RR_PSX_VERSION')),)
    # The third-party components compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/beetle-psx.md',)
    name = 'Sony PlayStation'
    extensions = DISC_EXTENSIONS
    export_folder = 'PlayStation'
    video_modes = ('ntsc', 'pal')
    status = 'supported'        # the owner's decision of 15 November 2026 after his play test (G14; docs/PLAYSTATION.md, section 8)
    scope_note = 'PlayStation discs (NTSC-U, NTSC-J, PAL), software rendering'
    cpus = (Cpu('r3000a', 'main', 'instructions'),)
    media_kinds = ('disc',)
    firmware = ('bios',)
    quick_state_family = 'rr16'          # the quick-state file of the 16-bit family (console16_state.c), machine number 6
    capabilities = Capabilities(battery=True)
    linux = 'witnessed'                  # Ape Escape on a Debian 13 PC, 8 November 2026: same hashes as Windows (QUALIFICATION.md)
    netplay_rollback = False
    netplay_session = True               # the delay tier: the digest and the host's settings (docs/PLAYSTATION.md, section 10)
    netplay_gun_pad = True               # the second pad is read beside a single gun (pointer_keeps_player2)
    feedback_kinds = frozenset({23})
    default_frames = 3600
    quick_frames = 3600
    fallback_display = 'opcodes'
    option_keys = (OptionKey('psx_bios', kind='path', label='psx_bios'),
                   # Native steps for the disc's code before a route runs it (psx_static): off by default, bigger game and
                   # longer build. It changes no frame the game computes (the same guard as every step).
                   OptionKey('psx_static_discovery', label='psx_static_discovery', hint='tip_psx_static_discovery', default=False))
    stamp_groups = ('conversion_gates', 'path_records')
    host_adapter = 'adapters/rrhk_psx.c'
    path_spec = PathSpec(order=14, sections=(('r3000a', 'psx'),),
                         source_bounds=(('disc', (1, 1 << 32)), ('bios', (1, 1 << 20))),
                         shapes=(('r3000a', 'psx', dict(roles=('disc', 'bios'), caps={'insn': 262144, 'span': 65536},
                                                        windows=APERTURES, contained=True, length=(4, 4), length_align=4,
                                                        offset_align=4, address_align=4, span_max=1 << 21)),))
    # Shares its paths as the experimental tier of the shared base (Arthur, 14 November 2026: « Oui, elle partage »): schema 3 only,
    # withdrawable (docs/COMPILATION_LIBRARY.md). The quick check from shared paths is declined: a conversion always plays its own routes
    # (one pass), and code a game decompresses is not on its disc and does not travel.
    shared_knowledge = SharedKnowledge('experimental', withdrawable=True, quick_check_from_shared=False, module='psx_knowledge')
    report_shape = ReportShape('psx_conversion', 'disc')
    # The observations of a game live under the library's psx folder; no record the memory window summarises yet.
    library_layout = LibraryLayout(folder='psx')
    catalogues = Catalogues(libretro='libretro-thumbnails/Sony_-_PlayStation', screenscraper=57, thegamesdb=10,
                            igdb='ps')
    # A disc is recognised by what it holds (an ISO 9660 volume of system "PLAYSTATION" and its boot executable), never by its
    # extension alone: .bin, .img and .iso are shared with other machines.
    identify = Identify(path_order=60)

    def available(self) -> bool:
        from ..psx import converter_available
        return converter_available()

    # The numbered discs of one game kept as separate files (« (Disc 1) », « (CD 2) », « Disque 2 », « 2 of 3 », a ZIP each) are one
    # entry, an M3U written under datas (rom_sources.disk_sets), when every one of them is a PlayStation disc (psx.claims_set): the game
    # then has the identity of the same discs in a player's own M3U, and its conversion changes to each further disc (docs/PLAYSTATION.md).
    disk_set = (('.cue', '.chd', '.ccd', '.iso', '.img', '.pbp', '.zip'), 'psx-sets')

    def disk_set_claims(self, paths) -> bool:
        from ..psx import claims_set
        return self.available() and claims_set(paths)

    # Such a game was converted one exe per disc before 1.15.7: each disc alone as a game (earlier_exports), whose memory cards the
    # new game's card is made from the first time it is delivered (psx_cards).
    def earlier_games(self, path: Path, variant: str = '') -> tuple:
        from ..disc_digests import remembered
        from ..disc_zip import disc_path
        from ..psx import read_input
        with remembered():              # the digests a scan already took: known without reading the discs again
            return read_input(disc_path(path)).earlier_games

    def merge_earlier_saves(self, folder: Path, title: str, identity: str, parts) -> list:
        from ..psx_cards import carry
        return carry(folder, title, identity, [part.identity for part in parts])

    def identify_playlist(self, path: Path, selected_system: str | None):
        """A playlist of PlayStation discs: itself, its refusal (a listed disc that is missing or not a PlayStation one), or None."""
        from ..psx import recognise
        verdict = recognise(path)
        if verdict is None:
            return None
        if not self.available():
            raise UnsupportedConsoleError('The Sony PlayStation profile is unavailable in this installation.')
        if isinstance(verdict, str):
            raise UnsupportedConsoleError(verdict)
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Sony PlayStation; choose Automatic or Sony PlayStation.', self.id)
        return self

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix == '.zip':
            from ..disc_zip import disc_view
            path, suffix = disc_view(path, suffix)      # a zipped CUE sheet and its BIN files: read as the sheet unpacked
        if suffix not in self.extensions and suffix not in RAW_EXTENSIONS:
            return None
        from ..psx import recognise
        verdict = recognise(path)
        if verdict is None:
            return None
        if not self.available():
            raise UnsupportedConsoleError('The Sony PlayStation profile is unavailable in this installation.')
        if isinstance(verdict, str):
            raise UnsupportedConsoleError(verdict)
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Sony PlayStation; choose Automatic or Sony PlayStation.', self.id)
        return self

    def refine_match(self, path: Path, data: bytes | None):
        """The extension stage names this machine for a `.img`, `.ccd` or `.pbp` that its content check (identify_path) has
        already left: a Saturn image, a PSP EBOOT, another machine's CloneCD dump. A disc is the PlayStation's by what it holds,
        never by its extension, so the file is refused with that reason instead of being labelled a PlayStation disc."""
        raise UnsupportedConsoleError(f'{path.name} is not a disc of a supported machine: a disc is recognised by what it holds '
                                      '(a PlayStation volume and its SYSTEM.CNF, a PC Engine CD boot sector), and this one holds neither.')

    def read_rom(self, path: Path):
        from ..disc_zip import disc_path
        from ..psx import read_input
        return read_input(disc_path(path))

    def default_video_mode(self, path):
        from ..disc_zip import disc_path
        from ..psx import video_mode
        return video_mode(disc_path(path))

    def convert(self, path, **options):
        from ..disc_zip import disc_path
        from ..psx import playable
        from ..psx_conversion import convert
        return convert(playable(disc_path(path)), **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..psx import machine_identity
        settings['machine_identity'] = machine_identity(item, options.get('psx_bios'))
        settings.pop('psx_bios', None)
        # The guns of this disc's serial (psx_guns.py), found as its conversion finds it.
        from ..disc_zip import disc_path
        from ..psx import read_input
        from ..psx_guns import describe
        from ..request_rows import hold_read
        hold_read(settings, lambda: read_input(disc_path(item.path)), lambda disc: {'gun': describe(disc.serial)})


PLAYSTATION = PlayStationProfile()
