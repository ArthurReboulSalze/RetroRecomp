"""Which machine a file belongs to when its extension is not enough, and the formats no machine reads (Retro-Recomp's own code, MIT).

One table (`FORMATS`) holds every format the converter knows by name and does not read, each with its reason (an interface sentence in
the eight languages: i18n `fmt_*`) and, for a name several machines share, the test of the bytes that tells whose it is:

* `.fds` `.adf` `.adz` `.dms` `.hdf` `.t64` `.crt` `.7z` `.rar` `.mds` `.mdf` `.nrg` `.cdt` `.cas` `.ndd` `.sgx`: read by no machine.
  A machine that one day lists the extension in its profile is asked first: the sentence is then no longer said.
  The Commodore 64 reads `.d64` and `.g64` disks and `.prg` and `.t64` programs (its profile lists them); its cartridges and tapes are not read yet.
* `.tap` (a C64 tape against a ZX Spectrum one), `.sna`
  (an Amstrad CPC snapshot against a ZX Spectrum one), `.dim` (an Atari ST disk against an X68000 one), `.st` (a Sufami Turbo cartridge
  against an Atari ST disk) and `.dsk` (a Spectrum +3 disk, or neither a CPC disk nor an MSX one): the bytes decide, and a file that is another machine's
  unread format is named with its reason instead of being handed to the wrong machine.

An `.ipf` that names the Amiga is the Amiga's; one made for another machine is the Atari ST profile's own refusal (`atarist.other_machine`).

The router (`ROUTER`, asked first by `systems.registry.path_stage`) also settles the M3U playlists: a playlist belongs to the machine of its
first listed file (a PlayStation disc, a Saturn disc, an MSX2+ or X68000 disk set) and a member it lists that is not there is named.

A ColecoVision cartridge dumped as `.bin` or `.rom` (alone or the one cartridge of a ZIP) is told by its bytes in any folder
(`coleco_by_content`): the profile itself takes such a name only when chosen or in its console's folder.

A judge module (`stamp_inputs.JUDGE_MODULES`): it decides which machine reads a file, never what a machine reads, so it is in no stamp.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .systems import ConsoleMismatchError, UnsupportedConsoleError
from .systems.specs import Identify

CPC_SNAPSHOT_MAGIC = b'MV - SNA'
C64_TAPE_MAGIC = b'C64-TAPE-RAW'
SUFAMI_TURBO_MAGIC = b'BANDAI SFC-ADX'
ATARI_DIM_MAGIC = b'BB'
MSX_DISK_SIZES = (368640, 737280)
DISC_SUFFIXES = ('.cue', '.ccd', '.bin', '.img', '.iso', '.chd', '.pbp')
PLAYLIST_BYTES = 32768               # the most a playlist is read for (the readers' own bound)
# Machines whose reader opens a playlist of discs whatever their extensions say (psx_disc.open_disc); the others are asked through
# their own list of extensions: a machine that lists `.m3u` there reads playlists.
PLAYLIST_MACHINES = frozenset(('psx', 'cdi'))


class UnreadFormatError(UnsupportedConsoleError):
    """A known format that no machine reads: the sentence is an interface string (`refusal`), the same in the window's row, the
    folder's grouped line and the command line's message (i18n.LOG_SENTENCES translates it where it is shown)."""

    def __init__(self, key: str):
        from .i18n import STRINGS
        super().__init__(STRINGS[key][0])
        self.refusal = key
        self.detected_system = ''


@dataclass(frozen=True)
class Format:
    key: str                                               # the interface sentence (`fmt_*`)
    applies: Callable[[Path], bool] | None = None          # for a name several machines share: True when this file is the unread kind


def _head(path: Path, count: int) -> bytes | None:
    try:
        with Path(path).open('rb') as source:
            return source.read(count)
    except OSError:
        return None


def _starts(magic: bytes, at: int = 0) -> Callable[[Path], bool]:
    def test(path: Path) -> bool:
        head = _head(path, at + len(magic))
        return head is not None and head[at:at + len(magic)] == magic
    return test


def _atari_dim(path: Path) -> bool:
    """A DIM that Hatari writes (its header starts with the two letters BB), never an X68000 one (its first byte is a media type)."""
    head = _head(path, 2)
    return head is not None and head == ATARI_DIM_MAGIC


COLECO_DUMPS = ('.bin', '.rom')          # names many machines share; a `.col` is the ColecoVision profile's own


def _coleco_header(head: bytes, size: int) -> bool:
    """The first bytes of a ColecoVision cartridge of `size` bytes: the header word the BIOS reads (AA 55 or 55 AA), a size the
    cartridge window holds (4 to 32 KiB) and the game's start address (the word at 800Ah) inside the cartridge itself."""
    from .coleco_rom import header_kind, size_problem
    if len(head) < 12 or size_problem(size) or not header_kind(head):
        return False
    return 0x800C <= int.from_bytes(head[10:12], 'little') < 0x8000 + size


def coleco_by_content(path: Path, suffix: str) -> bool:
    """Whether the bytes alone make a `.bin`, a `.rom` or the one cartridge of a ZIP a ColecoVision cartridge (the BIOS, which
    has no header word, never is one)."""
    try:
        if suffix == '.zip':
            import zipfile
            with zipfile.ZipFile(path) as bundle:
                entries = [e for e in bundle.infolist()
                           if not e.is_dir() and Path(e.filename).suffix.casefold() in ('.col', *COLECO_DUMPS)]
                if len(entries) != 1 or Path(entries[0].filename).suffix.casefold() not in COLECO_DUMPS:
                    return False
                with bundle.open(entries[0]) as member:
                    return _coleco_header(member.read(12), entries[0].file_size)
        return suffix in COLECO_DUMPS and _coleco_header(_head(path, 12) or b'', Path(path).stat().st_size)
    except Exception:                    # an unreadable or damaged file is left to the readers, which say why
        return False


def looks_like_msx_disk(path: Path) -> bool:
    """A raw disk of 360 or 720 KiB: the MSX's by its size alone. Its first sectors do not tell: real disks of sets (Super Deform Snatcher,
    Mid-Garts: 3 of 110 checked on 13 December 2026) carry no boot sector, no FAT, or are blank."""
    try:
        return Path(path).stat().st_size in MSX_DISK_SIZES
    except OSError:
        return False


def _plus3_disk(path: Path) -> bool:
    """A Spectrum +3 disk: a CPC-style `.dsk` (same signature) whose first track no CPC starts from."""
    from .zxs_snapshot import is_plus3_disk
    return is_plus3_disk(_head(path, 0x200) or b'')


def _not_cpc_nor_msx(path: Path) -> bool:
    try:
        from .cpc_disk import looks_like_cpc
        if looks_like_cpc(path):
            return False
        return not looks_like_msx_disk(path)
    except OSError:
        return False


FORMATS: dict[str, Format] = {
    '.fds': Format('fmt_fds'),
    '.adf': Format('fmt_amiga_disk'), '.adz': Format('fmt_amiga_disk'), '.dms': Format('fmt_amiga_disk'),
    '.hdf': Format('fmt_hdf'),
    '.crt': Format('fmt_c64'),
    '.tap': Format('fmt_c64', _starts(C64_TAPE_MAGIC)),
    '.7z': Format('fmt_archive'), '.rar': Format('fmt_archive'),
    '.mds': Format('fmt_disc_image'), '.mdf': Format('fmt_disc_image'), '.nrg': Format('fmt_disc_image'),
    '.cdt': Format('fmt_cdt'), '.cas': Format('fmt_cas'), '.ndd': Format('fmt_ndd'), '.sgx': Format('fmt_sgx'),
    '.sna': Format('fmt_cpc_snapshot', _starts(CPC_SNAPSHOT_MAGIC)),
    '.dim': Format('fmt_atari_dim', _atari_dim),
    '.st': Format('fmt_sufami', _starts(SUFAMI_TURBO_MAGIC)),
    '.dsk': Format('fmt_msx_disk', _not_cpc_nor_msx),
    '.di1': Format('fmt_msx_disk', _not_cpc_nor_msx), '.di2': Format('fmt_msx_disk', _not_cpc_nor_msx),
}


# The Amiga reads a game of one floppy disk (its profile lists these); a playlist of them is refused by the profile or here.
AMIGA_DISKS = ('.adf', '.adz', '.dms')

# Names that are another machine's format under another name, read by that machine's own reader: `.swc` is the Super Wild Card's, the
# same 512-byte copier header as a `.smc`. Said here and not on the profile, whose file several machines share (a stamp).
ALIASES = {'.swc': 'snes'}


def _registry():
    from .systems import registry
    return registry


def unread_key(path: Path, suffix: str, selected_system: str | None = None) -> str | None:
    """The interface sentence key of a file that is a known format nobody reads, else None (the file is some machine's, or unknown)."""
    entry = FORMATS.get(suffix)
    if entry is None:
        return None
    if entry.applies is None:
        # A machine that lists the extension reads it now: the sentence is never said over a machine that takes it.
        return None if any(suffix in profile.extensions for profile in _registry().all_profiles()) else entry.key
    if suffix in ('.dsk', '.di1', '.di2') and selected_system == 'msx2plus':
        return None                       # chosen in the menu: the MSX2+ reader decides, as before
    if suffix == '.dsk' and selected_system != 'cpc' and _plus3_disk(Path(path)):
        return 'zxs_refused_disk'
    return entry.key if entry.applies(Path(path)) else None


def unread_extensions() -> frozenset:
    """Every extension of the table and the aliases: a folder scan lists them, to say what it skipped and to read the aliases."""
    return frozenset(FORMATS) | frozenset(ALIASES)


def split_unread(paths) -> tuple[list, dict]:
    """(the files a machine may read, {sentence key: how many files}) for a folder's files: the files of an unread format are taken
    out and counted, one line per format whatever their number. A shared name (`.dsk`, `.sna`, `.st`...) is told by its bytes."""
    kept, counts = [], {}
    for path in paths:
        key = unread_key(Path(path), Path(path).suffix.casefold())
        if key is None:
            kept.append(path)
        else:
            counts[key] = counts.get(key, 0) + 1
    return kept, counts


def group_lines(counts: dict, translate) -> list[str]:
    """The lines a folder says for what it skipped: `translate(key, **values)` is the caller's own (the window's, the command line's)."""
    return [translate('fmt_group', reason=translate(key), count=count) for key, count in counts.items()]


def _members(path: Path) -> list[Path] | None:
    """The files a playlist lists, beside it (or by their absolute path); None for one that cannot be read, is too large or lists nothing."""
    try:
        if path.stat().st_size > PLAYLIST_BYTES:
            return None
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except (OSError, ValueError):
        return None
    found = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '\x00' in line or '://' in line:
            continue
        member = Path(line)
        found.append(member if member.is_absolute() else path.parent / member)
    return found or None


def reads_playlists(profile) -> bool:
    return profile.id in PLAYLIST_MACHINES or '.m3u' in profile.extensions + getattr(profile, 'claimed_by_content', ())


class FormatRouter:
    """Asked before every machine (`registry.path_stage`): says a known unread format with its reason, and gives a playlist to the machine
    of its first listed file. It is no machine: it is registered nowhere, and answers None for every file that is not one of these."""
    id = 'formats'
    name = 'file formats'
    identify = Identify(path_order=0)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        key = unread_key(path, suffix, selected_system)
        if key is not None:
            raise UnreadFormatError(key)
        if suffix == '.m3u':
            return self.playlist(path, selected_system)
        if suffix in ALIASES:
            from .systems import get_profile
            profile = get_profile(ALIASES[suffix])
            if selected_system and selected_system != profile.id:
                raise ConsoleMismatchError(f'Detected {profile.name}; choose Automatic or {profile.name}.', profile.id)
            return profile
        if suffix in ('.zip', '.ipf'):
            # A ZIP holding only Amiga floppy disks (and texts), an IPF that names the Amiga: said before the machines that read the others.
            from .systems import get_profile
            amiga = get_profile('a1200' if selected_system == 'a1200' else 'amiga')
            found = amiga.identify_path(path, suffix, selected_system) if amiga.available() else None
            if found is not None:
                return found
        if suffix == '.zip':
            # A ZIP holding one NEO container is a Neo Geo cartridge (the machine's own test of names does not see it).
            from .neogeo_homebrew import holds_neo
            if holds_neo(path):
                from .systems import get_profile
                profile = get_profile('ng')
                if selected_system and selected_system != profile.id:
                    raise ConsoleMismatchError(f'Detected {profile.name}; choose Automatic or {profile.name}.', profile.id)
                return profile
        if selected_system in (None, '', 'coleco') and suffix in (*COLECO_DUMPS, '.zip'):
            from .systems.sg1000 import SG1000_FOLDERS      # a folder that names the SG-1000 keeps its say
            if Path(path).parent.name.casefold() not in SG1000_FOLDERS and coleco_by_content(path, suffix):
                from .systems import get_profile
                return get_profile('coleco')
        return None

    def playlist(self, path: Path, selected_system: str | None):
        members = _members(path)
        if not members:
            return None                   # empty: the X68000's reader says so
        from .rom_sources import playlist_owner
        owner = playlist_owner(path)
        # A machine that checks its own sets (the CD-i) takes a playlist marked with it before any disc is looked at: an unreadable
        # first disc must not leave the set to nobody.
        claimed = next((profile for profile in _registry().path_stage() if profile.id == owner), None)
        if getattr(claimed, 'identify_playlist', None) is not None:
            return claimed.identify_playlist(path, selected_system)
        first = members[0]
        suffix = first.suffix.casefold()
        if suffix in ('.zip', '.gz', '.ipf', *AMIGA_DISKS):       # packed Amiga disks, whose names do not say the machine; a ZIP may hold a disc
            from .systems import get_profile
            amiga = get_profile('a1200' if selected_system == 'a1200' else 'amiga')
            found = amiga.identify_playlist(path, selected_system) if amiga.available() else None
            if found is not None:
                return found
        key = unread_key(first, suffix, selected_system) or ('fmt_amiga_disk' if suffix in AMIGA_DISKS else None)
        if key is not None and suffix not in ('.dsk', '.di1', '.di2'):
            raise UnreadFormatError(key)
        if suffix not in DISC_SUFFIXES:
            return None                   # disks of the MSX2+ or the X68000: their own profiles ask for them
        for member in members:
            if not member.is_file():
                raise UnsupportedConsoleError(f'{path.name} lists {member.name}, which is not there: put it beside the playlist.')
        refused = None
        for profile in _registry().path_stage():
            if profile is self or 'disc' not in getattr(profile, 'media_kinds', ()):
                continue
            try:
                found = profile.identify_path(first, suffix, selected_system)
            except ConsoleMismatchError:
                raise
            except UnsupportedConsoleError as exc:
                refused = refused or exc
                continue
            if found is None:
                continue
            if not reads_playlists(found):
                raise UnsupportedConsoleError(
                    f'{path.name} lists a {found.name} disc: {found.name} playlists are not read yet. Add the disc itself ({first.name}).')
            check = getattr(found, 'identify_playlist', None)
            return found if check is None else check(path, selected_system)
        if refused is not None:
            raise refused
        raise UnsupportedConsoleError(f'{path.name} lists {first.name}, which is not a disc of a machine Retro-Recomp reads.')


ROUTER = FormatRouter()

# Machines whose player files may need a preparation before the machine reads them: a module with `unlisted_set(path)` (the
# reading of a file the machine's own reader does not know, or None) and `staged_cartridge(path, reading, emit)` (a context
# manager giving the file the machine converts). The Neo Geo's cartridges outside the catalogue (neogeo_homebrew). The
# machine's own modules, and so its stamps, are untouched: the preparation hands them an input they read as any other.
PREPARERS = {'ng': 'retrorecomp.neogeo_homebrew'}


def prepared_reading(system, path: Path):
    """The reading of `path` by the machine's preparer, or None when the machine has none or the file is not one of its."""
    module = PREPARERS.get(getattr(system, 'id', ''))
    if module is None:
        return None
    import importlib
    return importlib.import_module(module).unlisted_set(Path(path))


def prepared_input(system, path: Path, emit=print):
    """A context manager giving the file to convert for `path`: the file itself, or the preparer's staged one."""
    import contextlib
    reading = prepared_reading(system, path)
    if reading is None:
        return contextlib.nullcontext(path)
    import importlib
    return importlib.import_module(PREPARERS[system.id]).staged_cartridge(Path(path), reading, emit)
