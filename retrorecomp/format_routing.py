"""Which machine a file belongs to when its extension is not enough, and the formats no machine reads (Retro-Recomp's own code, MIT).

One table (`FORMATS`) holds every format the converter knows by name and does not read, each with its reason (an interface sentence in
the eight languages: i18n `fmt_*`) and, for a name several machines share, the test of the bytes that tells whose it is:

* `.fds` `.adf` `.adz` `.dms` `.hdf` `.d64` `.t64` `.g64` `.crt` `.7z` `.rar` `.mds` `.mdf` `.nrg` `.cdt` `.cas` `.ndd` `.sgx`: read by no machine.
  A machine that one day lists the extension in its profile is asked first: the sentence is then no longer said.
* `.ipf` (the Amiga's, by the platform its header names, against the Atari ST's), `.tap` (a C64 tape against a ZX Spectrum one), `.sna`
  (an Amstrad CPC snapshot against a ZX Spectrum one), `.dim` (an Atari ST disk against an X68000 one), `.st` (a Sufami Turbo cartridge
  against an Atari ST disk) and `.dsk` (neither a CPC disk nor an MSX one): the bytes decide, and a file that is another machine's
  unread format is named with its reason instead of being handed to the wrong machine.

The router (`ROUTER`, asked first by `systems.registry.path_stage`) also settles the M3U playlists: a playlist belongs to the machine of its
first listed file (a PlayStation disc, a Saturn disc, an MSX2+ or X68000 disk set) and a member it lists that is not there is named.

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
IPF_MAGIC = b'CAPS'
IPF_PLATFORMS_AT = 72                # the four platform words of the INFO record, after the CAPS record (12) and the INFO header (12)
IPF_AMIGA, IPF_ATARI_ST = 1, 2
MSX_DISK_SIZES = (368640, 737280)
DISC_SUFFIXES = ('.cue', '.ccd', '.bin', '.img', '.iso', '.chd', '.pbp')
PLAYLIST_BYTES = 32768               # the most a playlist is read for (the readers' own bound)
# Machines whose reader opens a playlist of discs whatever their extensions say (psx_disc.open_disc); the others are asked through
# their own list of extensions: a machine that lists `.m3u` there reads playlists.
PLAYLIST_MACHINES = frozenset(('psx',))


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


def _ipf_is_amiga(path: Path) -> bool:
    """The platform an IPF names (SPS's INFO record): the Amiga's, and none of the Atari ST's, is an Amiga disk."""
    head = _head(path, IPF_PLATFORMS_AT + 16)
    if head is None or len(head) < IPF_PLATFORMS_AT + 16 or head[:4] != IPF_MAGIC:
        return False
    platforms = [int.from_bytes(head[IPF_PLATFORMS_AT + 4 * index:IPF_PLATFORMS_AT + 4 * index + 4], 'big') for index in range(4)]
    return IPF_AMIGA in platforms and IPF_ATARI_ST not in platforms


def _atari_dim(path: Path) -> bool:
    """A DIM that Hatari writes (its header starts with the two letters BB), never an X68000 one (its first byte is a media type)."""
    head = _head(path, 2)
    return head is not None and head == ATARI_DIM_MAGIC


def looks_like_msx_disk(path: Path) -> bool:
    """A raw disk of 360 or 720 KiB whose first sectors say FAT12 as MSX-DOS writes it: a boot sector with its media byte (0xF8 to 0xFF at
    offset 0x15 beside 512-byte sectors), or a first FAT sector starting with that media byte, or a boot sector that starts with a jump."""
    try:
        size = Path(path).stat().st_size
    except OSError:
        return False
    if size not in MSX_DISK_SIZES:
        return False
    head = _head(path, 1024)
    if head is None or len(head) < 1024:
        return False
    media = lambda value: 0xF8 <= value <= 0xFF
    return (head[0x0B:0x0D] == b'\x00\x02' and media(head[0x15])) or media(head[512]) or head[0] in (0xEB, 0xE9)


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
    '.ipf': Format('fmt_amiga_disk', _ipf_is_amiga),
    '.hdf': Format('fmt_hdf'),
    '.d64': Format('fmt_c64'), '.t64': Format('fmt_c64'), '.g64': Format('fmt_c64'), '.crt': Format('fmt_c64'),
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
        return None

    def playlist(self, path: Path, selected_system: str | None):
        members = _members(path)
        if not members:
            return None                   # empty: the X68000's reader says so
        first = members[0]
        suffix = first.suffix.casefold()
        key = unread_key(first, suffix, selected_system)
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
            return found
        if refused is not None:
            raise refused
        raise UnsupportedConsoleError(f'{path.name} lists {first.name}, which is not a disc of a machine Retro-Recomp reads.')


ROUTER = FormatRouter()
