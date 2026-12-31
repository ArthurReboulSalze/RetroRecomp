"""Commodore 64 profile (supported on the owner's acceptance of 16 December 2026: see docs/COMMODORE_64.md).

What it converts: a game on the disk images of a 1541 drive (D64 or G64, alone, in a ZIP that holds only them, in an M3U, or as the numbered
files of one folder), or a single program (.prg, .t64) put on a one-disk D64 built in memory (retrorecomp/c64_disk.py), run on VirtualC64's cycle-by-cycle core with the player's own ROMs: the KERNAL, the BASIC, the characters and the
drive's. They are recognised by their content (retrorecomp/c64_firmware.py); none is shipped or fetched, and no free replacement runs
enough games. The whole drive is emulated, so a game's own fast loader and protection run.

The 6510 runs on generated code (retrorecomp/c64_cpu_forms.py), equal to Peddle's frame by frame; only what the main route taught counts as native
(retrorecomp/c64_shapes.py). So does the drive's own 6502 (retrorecomp/c64_drive_forms.py), by its own table. Every report counts each apart.
Not yet: tapes (.tap), cartridges (.crt), a second drive, the SID 8580, the C128.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape

DISK_SUFFIXES = ('.d64', '.g64')
PROGRAM_SUFFIXES = ('.prg', '.t64')
FIRMWARE_OPTIONS = ('c64_kernal', 'c64_basic', 'c64_chars', 'c64_drive')


class Commodore64Profile(SystemProfile):
    id = 'c64'
    name = 'Commodore 64'
    extensions = ('.d64', '.g64', '.zip') + PROGRAM_SUFFIXES
    # A playlist is the C64's by the disks it lists.
    claimed_by_content = ('.m3u',)
    # The numbered disks of one game (« (Disk 1 of 2) », « Disk 1 »...) become one entry, an M3U (rom_sources.disk_sets).
    disk_set = (DISK_SUFFIXES, 'c64-sets')
    disk_set_by_folder = True      # C64 libraries keep a game's disks as « Game/Disk 1.d64 »
    export_folder = 'Commodore 64'
    video_modes = ('pal', 'ntsc')
    status = 'supported'
    linux = 'witnessed'
    developer_only = False
    scope_note = ("Commodore 64 disk games (D64 and G64 images of the 1541 drive) and single programs (.prg, .t64) with the player's own ROMs; "
                  "the 6510 and the drive's own 6502 run on generated code, counted native only where a route taught it")
    # The 6510, then the 6502 of the 1541 drive.
    cpus = (Cpu('6502', 'main', 'instructions'), Cpu('6502', 'sub', 'instructions'))
    media_kinds = ('disk',)
    # The player's own ROMs, all four needed. Not part of the request signature; the identity of the files used is (request_identity).
    firmware = ('kernal', 'basic', 'chars', 'drive')
    option_keys = tuple(OptionKey(name, signature=False, kind='path', label=f'{name}_label') for name in FIRMWARE_OPTIONS)
    quick_state_family = 'c64'
    feedback_kinds = frozenset({33})     # reserved (a kind obliges no record, as the MSX's 26 and 27): nothing is recorded at play
    capabilities = Capabilities(keyboard=True, disks=True)
    default_frames = 6000
    quick_frames = 6000
    fallback_display = 'opcodes'
    # VirtualC64's core with its CPU Peddle, reSID and LZ4 (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/virtualc64.md',)
    # What of a game enters its simulation identity (retrorecomp/simulation_identity.py): its start command and its video standard.
    simulation_sources = (SimulationSource('payload/c64_payload.h', drop=('RR_C64_GAME_TITLE',)),)
    stamp_groups = ('hostkit_computer', 'held_saves', 'conversion_gates')
    host_adapter = 'adapters/rrhk_c64.inc'
    # Its game keeps its quick state, save slots, disk writes, player.cfg, pad keys, joystick port, settings and profiles where
    # RETRO_RECOMP_HOME says (its player's base folder and the kit, native/hostkit/hostkit_home.h): it can be stored in a bundle
    # (docs/BUNDLES.md) and keeps the same files there as alone.
    bundle_home = True
    # Multiplayer (docs/NEW_MACHINE.md step 3): two seats, the two control ports (player 1 in port 2, as in a game played alone), the host typing for everyone; the
    # rollback tier: the state carries the inserted disk as a delta against the image it started from (about 290 KB, a save or a load well under a millisecond
    # on a development PC), the disks the host's game wrote travel to the guests. Two PCs on a network are not proved yet (docs/MULTIPLAYER.md).
    netplay_session = True
    netplay_seats = 2
    netplay_rollback = True
    # The shape of a path record (6510 code seen in the 64 KiB, kept as places in the disks and the ROMs). Nothing is recorded or shared: what runs does not
    # depend on a record (docs/QUALIFICATION.md, gate G16).
    path_spec = PathSpec(order=38, sections=(('mos6502', 'c64'),),
                         source_bounds=(('disk', (174848, 1 << 20)), ('kernal', (8192, 8192)), ('basic', (8192, 8192))),
                         required_sources=('disk',), hashed_sources=('disk', 'kernal', 'basic'),
                         shapes=(('mos6502', 'c64', dict(roles=('disk', 'kernal', 'basic'), caps={'insn': 65536}, windows=((0, 0x10000),),
                                                         contained=True, length=(1, 3))),))
    report_shape = ReportShape('c64_conversion', 'floppy')
    # ScreenScraper 66, TheGamesDB 40 and libretro's folder were read on their own pages on 31 December 2026. IGDB's page refused the read that day: no
    # slug is declared (the empty string) until its platform is read.
    catalogues = Catalogues(libretro='libretro-thumbnails/Commodore_-_64', screenscraper=66, thegamesdb=40, igdb='')
    library_layout = LibraryLayout(folder='c64', summary_glob='*/compilation.json')
    # A ZIP is the C64's only when it holds nothing but its disk images, an M3U when it lists them: asked before the X68000, which reads every
    # other playlist of disks, and before the arcade sets.
    identify = Identify(path_order=8)

    def available(self) -> bool:
        """True when the installation carries the machine's own native files."""
        from ..paths import ASSETS
        return all((ASSETS / name).is_file() for name in ('native/c64_machine/CMakeLists.txt', 'native/c64_machine/c64_session.cpp',
                                                          'native/hostkit/adapters/rrhk_c64.inc'))

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix == '.zip':
            from ..c64_disk import zip_members
            if zip_members(path) is None:
                return None
        elif suffix == '.m3u':
            from ..c64_disk import lists_disks
            if not lists_disks(path):
                return None
        elif suffix in PROGRAM_SUFFIXES:
            from ..c64_disk import looks_like_program
            if not looks_like_program(path):
                return None
        elif suffix not in DISK_SUFFIXES:
            return None
        if not self.available():
            raise UnsupportedConsoleError('The Commodore 64 profile is unavailable in this installation.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Commodore 64; choose Automatic or Commodore 64.', self.id)
        return self

    def request_identity(self, item, options: dict, settings: dict) -> None:
        """The ROMs the machine starts with (the SHA-256 of each) and the start command given beside the disk, when there is one."""
        from .. import c64_firmware
        from ..c64_disk import player_start
        for name in FIRMWARE_OPTIONS:
            settings.pop(name, None)
            try:
                settings[name] = c64_firmware.own_firmware(name, options.get(name)).sha256
            except (OSError, ValueError):
                settings[name] = ''
        try:
            command = player_start(item.path)
        except (OSError, ValueError):
            command = 'unreadable'
        if command:
            settings['c64_start'] = command

    def read_rom(self, path: Path):
        from ..c64_disk import read_input
        return read_input(path)

    def default_video_mode(self, path: Path) -> str:
        from ..c64_disk import video_standard
        return video_standard(path)[0]

    def convert(self, path: Path, **options) -> Path:
        from ..c64_conversion import convert
        return convert(path, **options)


COMMODORE_64 = Commodore64Profile()
