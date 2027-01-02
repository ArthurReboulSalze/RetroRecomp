"""The registration list of the machines.

Adding a machine registers its profile here, once: its profile module (`systems/<machine>.py`, which
carries all of the data the registries elsewhere read) and one line below. This module is an interface
module of the stamps (`stamp_inputs.INTERFACE_MODULES`): no stamp hashes it, so registering a machine
moves the stamp of no other console. The profile modules, which are stamped, hold the data; the generic
code in `systems/__init__.py` reads the registered profiles and names none of them.

The order of the registration is the one of the documents and settings (X68000 before CPS-1). The order of
detection is not this one: each profile declares its own `identify` orders.

Two optional capabilities of a profile are read here and by the registry and report checks with `getattr`, so that
declaring them in a profile module moves no stamp of another console (the profile base class is hashed by the values each machine resolves, stamp_inputs.VALUE_MODULES):
* `emulated` (str): the machine runs its games in an emulator instead of recompiling them, and says why in one sentence.
  It declares no CPU; its report has no CPU section, a native share of 0 and an `engine` section (report_schema).
* `accepts_folders` (bool): the machine takes a game folder as its input. `discover_folders` offers a folder to the
  machine's `find_folders(root, notice)`; the machine's `identify_path` claims a folder it recognises. File discovery
  (`systems.discover_roms`) is not changed: the folders are added beside the files.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import SystemProfile
from .amiga_cd32 import AMIGA_CD32
from .amiga_cdtv import AMIGA_CDTV
from .amiga import AMIGA, AMIGA1200
from .amstrad_cpc import AMSTRAD_CPC
from .atari_st import ATARI_ST
from .commodore_64 import COMMODORE_64
from .cps1 import CPS1
from .cps2 import CPS2
from .game_boy import GAME_BOY
from .game_boy_color import GAME_BOY_COLOR
from .game_gear import GAME_GEAR
from .gamewatch import GAMEWATCH
from .gba import GAME_BOY_ADVANCE
from .konami import KONAMI
from .konami_gx400 import KONAMI_GX400
from .mega_cd import MEGA_CD
from .console16 import MEGA_DRIVE, SUPER_NINTENDO
from .master_system import MASTER_SYSTEM
from .mitchell import MITCHELL
from .msx import MSX, MSX2, MSX2PLUS
from .n64 import NINTENDO_64
from .neogeo import NEOGEO
from .nes import NES
from .pc_engine import PC_ENGINE
from .pc_engine_cd import PC_ENGINE_CD
from .philips_cdi import PHILIPS_CDI
from .scummvm import SCUMMVM
from .sega_32x import SEGA_32X
from .sega_saturn import SEGA_SATURN
from .sega_system16 import SEGA_SYSTEM16, SEGA_SYSTEM18
from .sg1000 import SG1000
from .coleco import COLECO
from .psx import PLAYSTATION
from .sega_system32 import SEGA_SYSTEM32
from .sega_system24 import SEGA_SYSTEM24
from .sega_xboard import SEGA_XBOARD
from .sega_yboard import SEGA_YBOARD
from .x68000 import X68000
from .zx_spectrum import ZX_SPECTRUM

# Extensions of files that are cartridge images or disks of machines the converter does not handle, plus the
# containers and headerless names every machine may sit in. They are listed by `discover_roms` so that the
# window can say "unknown console" instead of skipping them silently. Each machine's own extensions are added
# from its profile.
FOREIGN_EXTENSIONS = frozenset({
    '.zip', '.bin', '.rom', '.fds', '.sc',
    '.a26', '.a78', '.7z',
})

_REGISTERED: list[SystemProfile] = []


def register(profile: SystemProfile) -> None:
    """Add one machine. Its id and its identification orders must not collide with a registered one."""
    if not isinstance(profile, SystemProfile):
        raise TypeError('only a SystemProfile can be registered')
    if any(known.id == profile.id for known in _REGISTERED):
        raise ValueError(f'console id already registered: {profile.id}')
    for stage in ('path_order', 'content_order'):
        order = getattr(profile.identify, stage)
        if order is not None and any(getattr(known.identify, stage) == order for known in _REGISTERED):
            raise ValueError(f'identification order {order} ({stage}) is already taken: {profile.id}')
    _REGISTERED.append(profile)


def unregister(system_id: str) -> SystemProfile:
    """Remove one machine (tests that register a synthetic profile put the registry back this way)."""
    for index, profile in enumerate(_REGISTERED):
        if profile.id == system_id:
            return _REGISTERED.pop(index)
    raise KeyError(system_id)


for _profile in (MASTER_SYSTEM, GAME_GEAR, GAME_BOY, NES, MEGA_DRIVE, SUPER_NINTENDO, NEOGEO, X68000, CPS1, CPS2, PC_ENGINE, GAME_BOY_ADVANCE, AMIGA, AMIGA1200, ATARI_ST, NINTENDO_64, SCUMMVM, PLAYSTATION, MSX, MSX2, MSX2PLUS, ZX_SPECTRUM, PC_ENGINE_CD, SG1000, GAME_BOY_COLOR, COLECO, AMSTRAD_CPC, KONAMI, PHILIPS_CDI, SEGA_SYSTEM16, SEGA_SYSTEM18, SEGA_SYSTEM32, MEGA_CD, SEGA_32X, SEGA_XBOARD, SEGA_YBOARD, SEGA_SYSTEM24, KONAMI_GX400, SEGA_SATURN, COMMODORE_64, MITCHELL, AMIGA_CD32, AMIGA_CDTV, GAMEWATCH):
    register(_profile)
del _profile


# What each machine that takes firmware asks of its player: `own`, no game starts without the player's file; `some`, only some games do;
# `nothing`, a free BIOS, or one the converter fetches with its owner's leave, takes the place of an empty field. Then the options of that
# file. As its page of docs/ says. It is here, beside the registration, and not in the profile: a word there moves the machine's game stamp.
# tests/test_first_start.py holds it against the profiles' own options, a machine more or less fails it.
OWN, SOME, NOTHING = 'own', 'some', 'nothing'
FIRMWARE_NEED = {
    'coleco': (OWN, 'coleco_bios'),
    'pcecd': (OWN, 'pcecd_system_card'),
    'cdi': (OWN, 'cdi_player_rom'),
    'megacd': (OWN, 'megacd_bios'),
    'saturn': (OWN, 'saturn_bios'),
    'cps2': (OWN, 'qsound_rom'),
    'cd32': (OWN, 'cd32_roms'),
    'cdtv': (OWN, 'cdtv_roms'),
    'c64': (OWN, 'c64_kernal', 'c64_basic', 'c64_chars', 'c64_drive'),
    'x68': (OWN, 'x68_ipl', 'x68_cgrom'),
    'cps1': (SOME, 'qsound_rom'),                       # the QSound boards
    'amiga': (SOME, 'amiga_kickstart'),                 # the games on disks, and the WHDLoad installs that ask for one
    'a1200': (SOME, 'a1200_kickstart'),
    'msx': (SOME, 'msx_bios'),                          # the cartridges written in BASIC
    'msx2': (SOME, 'msx2_bios', 'msx2_subrom'),
    'msx2plus': (SOME, 'msx2plus_bios', 'msx2plus_subrom', 'msx2plus_diskrom'),        # and the disks
    'ng': (NOTHING, 'ng_bios'),                         # NeoFree BIOS, built in
    'gba': (NOTHING, 'gba_bios'),                       # emibios, built in
    'psx': (NOTHING, 'psx_bios'),                       # OpenBIOS
    'atarist': (NOTHING, 'atarist_tos'),                # EmuTOS
    'zxs': (NOTHING, 'zxs_rom48', 'zxs_rom128'),        # fetched
    'cpc': (NOTHING, 'cpc_system', 'cpc_amsdos'),       # fetched
}


def firmware_need(system_id: str) -> tuple[str, tuple[str, ...]]:
    """(what the machine asks: OWN, SOME or NOTHING, '' for one that takes no firmware; the options of that file)."""
    need = FIRMWARE_NEED.get(system_id)
    return (need[0], tuple(need[1:])) if need else ('', ())


def all_profiles() -> tuple[SystemProfile, ...]:
    """Every console the converter knows, whether or not this installation can convert it."""
    return tuple(_REGISTERED)


def listed_profiles() -> tuple[SystemProfile, ...]:
    """The machines every installation carries, in registration order (`systems.PROFILES`)."""
    return tuple(profile for profile in _REGISTERED if not profile.developer_only)


def in_development(profile: SystemProfile) -> bool:
    """A machine nobody is offered yet: developer only, experimental, and not opened on this PC. The X68000 is developer
    only too (it needs files of its player) but published: it is none of these."""
    return profile.developer_only and profile.status == 'experimental' and not profile.available()


def convertible_profiles() -> tuple[SystemProfile, ...]:
    """The profiles this installation can convert: the developer-only ones only with their files."""
    return listed_profiles() + tuple(profile for profile in _REGISTERED
                                     if profile.developer_only and profile.available())


def experimental_profiles() -> tuple[SystemProfile, ...]:
    # Read from the profiles' own status attribute, so this registry cannot drift from the statuses the
    # documents and interface lint against.
    return tuple(profile for profile in convertible_profiles() if profile.status == 'experimental')


def rom_candidate_extensions() -> frozenset:
    """Every extension `discover_roms` lists: the machines' own and the foreign ones."""
    return frozenset(extension for profile in _REGISTERED if not in_development(profile)
                     for extension in profile.extensions) | FOREIGN_EXTENSIONS


def path_stage() -> tuple[SystemProfile, ...]:
    """The profiles that look at the file itself, in the order they are asked. The format router comes first (format_routing: the
    known formats no machine reads, said with their reason, and the playlists given to the machine of their first file); it is no
    machine and is registered nowhere."""
    from ..format_routing import ROUTER
    return (ROUTER, *sorted((profile for profile in _REGISTERED if profile.identify.path_order is not None),
                            key=lambda profile: profile.identify.path_order))


def content_stage() -> tuple[SystemProfile, ...]:
    """The profiles that sniff the bytes of a headerless dump, in the order they are asked."""
    return tuple(sorted((profile for profile in _REGISTERED if profile.identify.content_order is not None),
                        key=lambda profile: profile.identify.content_order))


def emulated(profile: SystemProfile) -> str:
    """The reason a machine is emulated (empty for a recompiled machine)."""
    return getattr(profile, 'emulated', '') or ''


def folder_profiles() -> tuple[SystemProfile, ...]:
    """The registered machines that take a game folder as their input."""
    return tuple(profile for profile in _REGISTERED if getattr(profile, 'accepts_folders', False))


class FolderDiscoveryUnavailable(Exception):
    """A machine's folder discovery cannot run yet (its build tools are missing). `key` is the interface sentence that says so."""

    def __init__(self, key: str, message: str = ''):
        super().__init__(message or key)
        self.key = key


def discover_folders(folder, unavailable: list | None = None, notice=None) -> list:
    """The game folders at or below `folder` that a machine taking folders recognises, beside `discover_roms`.
    A machine whose discovery cannot run (FolderDiscoveryUnavailable) is skipped; its exception is appended to
    `unavailable` when the caller gives a list, so the interface can say why nothing was found. `notice` receives the
    interface sentence of a long step that starts during the discovery (the first build of a machine's detection)."""
    found = {}
    for profile in folder_profiles():
        if profile.available():
            try:
                paths = profile.find_folders(folder, notice)
            except FolderDiscoveryUnavailable as exc:
                if unavailable is not None:
                    unavailable.append(exc)
                continue
            for path in paths:
                found.setdefault(str(path).casefold(), path)
    return sorted(found.values(), key=lambda path: str(path).casefold())


def discover_games(folder, unavailable: list | None = None, notice=None) -> tuple[list, list]:
    """(cartridge files, game folders) at or below `folder`, for the window and the command line alike.
    The files of a folder a machine recognised as a game are that game's data, not cartridges: a `.bin` of an
    adventure's data is never offered as a ROM of its own (it would be an unrecognised row, or an error)."""
    from . import discover_roms
    from ..format_routing import unread_extensions
    roms = discover_roms(Path(folder))
    # The files of a format no machine reads are listed too, so that the folder says what it skipped (queue_import, the command line);
    # `rom_candidate_extensions` is not changed: ScummVM's look at a folder reads it.
    unread = unread_extensions()
    extra = [path for path in Path(folder).rglob('*') if path.suffix.casefold() in unread and path.is_file()]
    roms = sorted({*roms, *extra}, key=lambda path: str(path).casefold())
    games = discover_folders(folder, unavailable, notice)
    roots = [Path(game) for game in games]
    tracks = sheet_tracks(roms)
    return [rom for rom in roms if rom not in tracks and not any(root == rom or root in rom.parents for root in roots)], games


_SHEET_FILE = re.compile(r'^\s*FILE\s+(?:"([^"\r\n]+)"|(\S+))', re.IGNORECASE | re.MULTILINE)


def _key(path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def sheet_tracks(roms) -> set:
    """The files of a disc that a listed sheet already stands for: the tracks a CUE sheet names (`FILE "Game (Track 1).bin"`) and the
    `.img` and `.sub` beside a CloneCD `.ccd` of the same name. The sheet is the disc, and it is the row the player converts; a track listed
    beside it would be one more row, refused as "no recognized cartridge header" (a PC Engine CD of three tracks gave three).
    Read from the sheet's own text, 64 KiB at most, and compared by name without touching the disk; a sheet that cannot be read
    hides nothing. Only what one walk or one drop found is hidden: a track dropped without its sheet is a row of its own
    (queue_import.expand_paths)."""
    listed = {_key(rom): rom for rom in roms}
    hidden = set()
    for sheet in roms:
        suffix = sheet.suffix.casefold()
        if suffix == '.ccd':
            for image in (listed.get(_key(sheet.with_suffix(part))) for part in ('.img', '.sub')):
                if image is not None:
                    hidden.add(image)
        elif suffix == '.cue':
            try:
                with sheet.open('rb') as source:
                    text = source.read(65536).decode('utf-8', 'replace')
            except OSError:
                continue
            for match in _SHEET_FILE.finditer(text):
                track = listed.get(_key(sheet.parent / (match.group(1) or match.group(2))))
                if track is not None and track != sheet and track.suffix.casefold() not in ('.cue', '.chd'):
                    hidden.add(track)
    return hidden


_LISTS = {'ALL_PROFILES': all_profiles, 'PROFILES': listed_profiles,
          'EXPERIMENTAL_PROFILES': experimental_profiles, 'ROM_CANDIDATE_EXTENSIONS': rom_candidate_extensions}


def __getattr__(name: str):
    if name in _LISTS:
        return _LISTS[name]()
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


def exported(name: str):
    """What `retrorecomp.systems` hands out under this name: a list above or a profile constant."""
    if name in _LISTS:
        return _LISTS[name]()
    value = globals().get(name)
    if isinstance(value, SystemProfile):
        return value
    raise KeyError(name)
