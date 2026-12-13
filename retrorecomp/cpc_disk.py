"""Amstrad CPC disks as the converter reads them (docs/AMSTRAD_CPC.md): one DSK or EXTENDED DSK image (.dsk), or a ZIP holding
exactly one, never changed. The identity of a disk is the SHA-256 of the image's bytes.

The reader follows the same rules as the runtime's (native/upd765/dsk_image.c): a 256-byte disk block, then one block per track
("Track-Info"), each listing its sector IDs (C, H, R, N) and, in an extended image, the controller status recorded with each
sector and its stored length (several copies of a weak sector). On top of the sectors it reads the AMSDOS catalogue (the
data format, IDs C1h-C9h, directory in cylinder 0; the system format, IDs 41h-49h, directory in cylinder 2 after the two
CP/M tracks) to propose the command that starts the disk from BASIC: `RUN"DISC` when the disk has a DISC file, the one
program it shows otherwise, `|CPM` for a disk that boots CP/M and lists nothing. A disk whose catalogue does not decide is
left undecided with its candidates: the conversion never guesses between two programs."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re
import struct
import zipfile

SIGNATURES = (b'MV - CPC', b'EXTENDED')
MAX_IMAGE = 2 * 1024 * 1024            # far above the largest image a 3" or 3.5" CPC drive can hold
MAX_CYLINDERS = 84
MAX_SECTORS_PER_TRACK = 29
START_FILE = '.start.txt'              # the player's own start command, beside the disk (player_start)

# The AMSDOS formats, by the sector IDs of a track: first sector R, the cylinder of the directory.
FORMATS = {0xC1: ('data', 0), 0x41: ('system', 2), 0x01: ('ibm', 1)}


# The start command of disks whose catalogue does not decide it, keyed by the image's SHA-256 (reviewed data, never a condition on
# a game in code: docs/STANDARDS.md). Each was reviewed on 28 November 2026 by the start check: every candidate typed on the
# reference runner with the pinned CPC 6128 firmware, the picture 3,000 frames later looked at (numbers and a note, no byte of
# a disk). (command, what the command reaches, why the catalogue did not decide).
REVIEWED_START = {
    'df5e7d5108c6fd3471abd7398fd085ddba0fcc7225f499f774ffe5b4187c36ab':
        ('RUN"MASTERER', '2112 AD: its title picture', 'two binaries; RUN"SCREEN returns to BASIC, |CPM finds no boot sector'),
    '83bb22bb957d2a73d4073e80d6abdecf269899ad69793dec63f653314c17514c':
        ('RUN"AVM', 'Animal Vegetable Mineral: its main menu', 'twelve programs; AVM is the loader of ANIVEMIN (the same menu); '
                                                                  'INSIDE starts another game on the disk'),
    '53784f62b86bf1c3527477e36b3557cefa5b349b74f54362ce7b2c2f4960045b':
        ('RUN"FREDDY', 'Freddy Hardest: the menu of its two parts', 'three BASIC programs; POKES1 and POKES2 are cheats'),
    'dc17721a9c857c8f65a330c642cd404b4f965c4781acca36c37907293ba2a1ea':
        ('RUN"FOOTBALL', 'GFL Championship Football: its players menu', 'two BASIC programs; FOOTBALL loads FOOTBALL.BIN '
                                                                        '(SELECT reaches the same menu)'),
    '5181b9dc5a73eaa89a797fe3802ddf1e103549b52d13986ec64b3e52fab667dd':
        ('RUN"SKATIN\'', "Skatin' USA: its title and credits", "three binaries; SKATIN' is the 1 KiB loader of B1 and C1"),
    '88f81caa135a391961d0c728a9fb2011c5b5bccfaf7d446d2b845ad5ba46efb8':
        ('RUN"TAI-PAN', "Tai-Pan: its loader's « press fire »", 'five binaries; TAI-PAN.BIN is the loader of TAI-PAN.BI1-BI4'),
}


@dataclass(frozen=True)
class Sector:
    c: int
    h: int
    r: int
    n: int
    st1: int
    st2: int
    copies: int
    stored: int            # bytes of one copy
    offset: int            # of the first copy in the image

    @property
    def weak(self) -> bool:
        return self.copies > 1


@dataclass(frozen=True)
class Track:
    cylinder: int
    side: int
    sectors: tuple         # Sector, in the image's order (the order they pass under the head)


@dataclass(frozen=True)
class CatalogueFile:
    user: int
    name: str              # NAME.EXT as AMSDOS shows it, attribute bits removed
    hidden: bool           # the system attribute: CAT does not show it
    read_only: bool
    records: int           # 128-byte records, over every extent
    type: str | None = None   # from its AMSDOS header: 'basic', 'protected', 'binary', None (no header)


@dataclass(frozen=True)
class CpcDisk:
    path: Path
    member: str            # the image's name in a ZIP, '' for a .dsk
    data: bytes
    sha256: str
    extended: bool
    cylinders: int
    sides: int
    tracks: tuple          # Track, cylinder * sides + side
    format: str            # 'data', 'system', 'ibm' or 'other' (from cylinder 0's first ID)
    files: tuple = ()      # CatalogueFile, in directory order
    run_command: str | None = None      # RUN"DISC, |CPM, or None: undecided
    candidates: tuple = field(default=())   # the programs a player could start when run_command is None

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def title(self) -> str:
        return self.path.stem

    @property
    def sector_count(self) -> int:
        return sum(len(track.sectors) for track in self.tracks)

    def features(self) -> dict:
        """Numbers about the image, for the inventory and the reports (no byte of it)."""
        sectors = [sector for track in self.tracks for sector in track.sectors]
        sizes = sorted({sector.n for sector in sectors})
        return {
            'extended': self.extended,
            'cylinders': self.cylinders,
            'sides': self.sides,
            'format': self.format,
            'unformatted_tracks': sum(1 for track in self.tracks if not track.sectors),
            'sector_sizes': sizes,
            'weak_sectors': sum(1 for sector in sectors if sector.weak),
            'error_sectors': sum(1 for sector in sectors if (sector.st1 | sector.st2) & 0x21),
            'deleted_sectors': sum(1 for sector in sectors if sector.st2 & 0x40),
            'odd_tracks': sum(1 for track in self.tracks if track.sectors and not _standard_track(track)),
        }


def _standard_track(track: Track) -> bool:
    """Nine 512-byte sectors of one AMSDOS format, IDs in its range, the track's own C and H: a disk no protection touched."""
    if len(track.sectors) != 9:
        return False
    first = min(sector.r for sector in track.sectors)
    if first not in FORMATS:
        return False
    return sorted(sector.r for sector in track.sectors) == list(range(first, first + 9)) and all(
        sector.n == 2 and sector.c == track.cylinder and sector.h == track.side and sector.copies == 1
        and sector.stored == 512 and not (sector.st1 | sector.st2) for sector in track.sectors)


def parse_image(data: bytes) -> tuple[bool, int, int, tuple]:
    """(extended, cylinders, sides, tracks) of a DSK / EXTENDED DSK image; ValueError for anything else."""
    if len(data) < 256 or data[:8] not in SIGNATURES:
        raise ValueError('not a CPC disk image (no "MV - CPC" or "EXTENDED" signature)')
    extended = data[:8] == b'EXTENDED'
    cylinders, sides = data[0x30], data[0x31]
    if not 1 <= cylinders <= MAX_CYLINDERS or sides not in (1, 2):
        raise ValueError(f'a disk of {cylinders} cylinders and {sides} sides')
    standard_size = struct.unpack_from('<H', data, 0x32)[0]
    at, tracks = 256, []
    for index in range(cylinders * sides):
        cylinder, side = divmod(index, sides)
        size = data[0x34 + index] << 8 if extended else standard_size
        if not size:
            tracks.append(Track(cylinder, side, ()))
            continue
        if size < 256 or at + size > len(data) or data[at:at + 10] != b'Track-Info':
            raise ValueError(f'track {cylinder} side {side}: its block is missing or past the end of the image')
        count = data[at + 0x15]
        if count > MAX_SECTORS_PER_TRACK:
            raise ValueError(f'track {cylinder} side {side}: {count} sectors')
        track_n = data[at + 0x14]
        offset, sectors = at + 256, []
        # An early extended image left every stored length out (0); a track with some lengths given means a 0 is no data.
        lengths_given = any(data[at + 0x18 + 8 * s + 6] | data[at + 0x18 + 8 * s + 7] for s in range(count))
        for s in range(count):
            c, h, r, n, st1, st2, length = struct.unpack_from('<6BH', data, at + 0x18 + 8 * s)
            nominal = 128 << (n & 7)
            if extended:
                stored = length
                if not lengths_given:
                    stored = min(nominal, 0x1800)
            else:
                st1 = st2 = 0
                stored = min(128 << (track_n & 7), 0x1800)
            copies = stored // nominal if extended and stored > nominal and stored % nominal == 0 and stored // nominal <= 255 else 1
            if offset + stored > at + size or offset + stored > len(data):
                raise ValueError(f'track {cylinder} side {side}: sector {r:02X}h runs past its track')
            sectors.append(Sector(c, h, r, n, st1, st2, copies, stored // copies, offset))
            offset += stored
        tracks.append(Track(cylinder, side, tuple(sectors)))
        at += size
    return extended, cylinders, sides, tuple(tracks)


def _sector_bytes(data: bytes, tracks: tuple, sides: int, cylinder: int, r: int) -> bytes | None:
    if cylinder * sides >= len(tracks):
        return None
    for sector in tracks[cylinder * sides].sectors:
        if sector.r == r and sector.c == cylinder and sector.n == 2 and sector.stored >= 512:
            return data[sector.offset:sector.offset + 512]
    return None


def _logical_sector(data: bytes, tracks: tuple, sides: int, cylinder: int, base: int, index: int) -> bytes | None:
    """The `index`-th 512-byte sector counted from the directory (nine a track, side 0), as AMSDOS numbers its blocks."""
    return _sector_bytes(data, tracks, sides, cylinder + index // 9, base + index % 9)


def _header_type(record: bytes) -> str | None:
    """The type of an AMSDOS file from its 128-byte header (bytes 0-42h summed in 43h-44h): 'basic', 'protected' (a BASIC
    program saved with ,P), 'binary', or None for a file with no header (ASCII)."""
    if len(record) < 128 or sum(record[:0x43]) & 0xFFFF != record[0x43] | record[0x44] << 8 or not any(record[:0x43]):
        return None
    kind = record[0x12] & 0x0F
    return {0: 'basic', 1: 'protected', 2: 'binary'}.get(kind)


def read_catalogue(data: bytes, tracks: tuple, sides: int) -> tuple[str, tuple]:
    """(format, files) from the AMSDOS directory: 64 entries of 32 bytes in the first four sectors of the directory cylinder,
    1 KiB blocks numbered from there (block 0 and 1 the directory). A format that is not AMSDOS's, or a directory that cannot
    be read, gives no file."""
    first = min((sector.r for sector in tracks[0].sectors), default=None) if tracks else None
    kind, cylinder = FORMATS.get(first, ('other', None))
    if cylinder is None:
        return kind, ()
    directory = b''
    for k in range(4):
        sector = _logical_sector(data, tracks, sides, cylinder, first, k)
        if sector is None:
            return kind, ()
        directory += sector
    files: dict[tuple, dict] = {}
    for entry in range(64):
        raw = directory[entry * 32:entry * 32 + 32]
        user = raw[0]
        if user > 15:
            continue                                          # E5h: free (also the filler of a blank directory)
        name_bytes = bytes(b & 0x7F for b in raw[1:9])
        ext_bytes = bytes(b & 0x7F for b in raw[9:12])
        if any(b < 0x20 for b in name_bytes + ext_bytes):
            continue                                          # not a directory entry (a protection's own data)
        name = name_bytes.decode('latin-1').rstrip()
        ext = ext_bytes.decode('latin-1').rstrip()
        found = files.setdefault((user, name, ext), {'hidden': bool(raw[10] & 0x80), 'read_only': bool(raw[9] & 0x80),
                                                     'records': 0, 'type': None})
        found['records'] += raw[15]
        if raw[12] == 0 and raw[16]:                          # extent 0: the header is the first record of its first block
            sector = _logical_sector(data, tracks, sides, cylinder, first, raw[16] * 2)
            found['type'] = _header_type(sector[:128]) if sector else None
    return kind, tuple(CatalogueFile(user, name + ('.' + ext if ext else ''), f['hidden'], f['read_only'], f['records'],
                                     f['type']) for (user, name, ext), f in files.items())


def run_command(kind: str, files: tuple) -> tuple[str | None, tuple]:
    """The command that starts the disk from BASIC, or (None, candidates). AMSDOS's RUN"name loads NAME, NAME. or NAME.BAS
    first, then NAME.BIN, so the command names a program without its extension. In order: a DISC program (the convention of
    the disk releases); the one command the programs give; the one BASIC program among those CAT shows (the loader of the
    others); the one name every other program's name starts with (GAME before GAME1, GAME2); the start of a numbered series
    of parts (_part_series); the one BASIC program when no file has a program's extension (RUN"GARFIELD.II); a disk with no
    file in the system format boots CP/M (|CPM). Anything else stays undecided: the conversion never picks one of two programs.
    A disk in REVIEWED_START is given its reviewed command first, whatever the catalogue says (disk_from_bytes)."""
    programs = [f for f in files if f.user == 0 and f.name.partition('.')[2] in ('', 'BAS', 'BIN')]
    shown = [f for f in programs if not f.hidden]

    def command(f: CatalogueFile) -> str:
        return 'RUN"' + f.name.partition('.')[0]

    def unique(chosen) -> list:
        return list(dict.fromkeys(command(f) for f in chosen))

    if 'RUN"DISC' in unique(programs):
        return 'RUN"DISC', ()
    pool = shown or programs
    commands = unique(pool)
    if len(commands) == 1:
        return commands[0], ()
    basic = unique(f for f in pool if f.type in ('basic', 'protected'))
    if len(basic) == 1:
        return basic[0], ()
    stems = [c[4:] for c in commands]
    prefixes = [c for c, stem in zip(commands, stems) if stem and all(other.startswith(stem) for other in stems)]
    if len(prefixes) == 1:
        return prefixes[0], ()
    series = _part_series(stems)
    if series is not None:
        return 'RUN"' + series, ()
    if not commands:
        basic = list(dict.fromkeys(f.name for f in (shown or files) if f.user == 0 and f.type in ('basic', 'protected')))
        if len(basic) == 1:
            return 'RUN"' + basic[0], ()
    if not files and kind == 'system':
        return '|CPM', ()
    return None, tuple(commands)


def _numbered(stem: str) -> tuple[str, int] | None:
    """(base, number) of a name ending in digits after at least one other character, else None."""
    base = stem.rstrip('0123456789')
    return (base, int(stem[len(base):])) if base and base != stem else None


def _shortened(short: str, full: str) -> bool:
    """`short` is `full`, or `full` with one character left out (an 8-character name cut to make room for a part's digit)."""
    return short == full or (len(short) == len(full) - 1 and any(full[:i] + full[i + 1:] == short for i in range(len(full))))


def _part_series(stems: list) -> str | None:
    """The program a numbered series of parts starts from, or None. Two rules, for programs no earlier rule decided:
    the one name without a number when every other name is that name, or that name cut by one character, followed by a number
    (FIRELORD with FIRELOR2, FIRELOR3; OLYMPIAD with OLYMPID2); or, when every name is one base followed by a different number,
    the lowest (SUPSTAR1 before SUPSTAR2). A part numbered like the series but named otherwise leaves the disk undecided."""
    if len(stems) < 2:
        return None
    numbered = [_numbered(stem) for stem in stems]
    plain = [stem for stem, number in zip(stems, numbered) if number is None]
    if len(plain) == 1:
        others = [number for number in numbered if number is not None]
        if all(_shortened(base, plain[0]) for base, _ in others):
            return plain[0]
        return None
    if not plain and len({base for base, _ in numbered}) == 1 and len({n for _, n in numbered}) == len(numbered):
        return min(zip(numbered, stems))[1]
    return None


# ---- a disk the catalogue leaves undecided: what the names say (cpc_conversion then tries the candidates) ----

CHEATS = ('POKE', 'CHEAT', 'TRAIN')                 # programs that change the game rather than start it
CONVENTIONAL = ('DISC', 'DISK', 'MENU', 'GAME', 'LOADER', 'LOAD')
ROMAN = {'ii': '2', 'iii': '3', 'iv': '4'}


def _title_words(title: str) -> list:
    """The words of a disk file's name without its bracketed tags: « Bomb Jack 2 (UK) (1987) » gives bomb, jack, 2."""
    plain = re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', title).casefold().replace("'", '')
    return [ROMAN.get(word, word) for word in re.findall(r'[a-z0-9]+', plain)]


def name_evidence(title: str, command: str) -> int:
    """How strongly a program's name says it starts the disk called `title`, 0 strongest: 0 the name is the title (ACE2, ELITE);
    1 it is made from it - the initials (AVTAK, BJ), a word of it (GURIANOS), two words (VIEWKILL), its spelling short of or
    over one letter (GUERILLA), the first initial and the part number (B2); 2 a conventional name (MENU, GAME, LOADER); 3 none."""
    stem = command.partition('"')[2].partition('.')[0].casefold().replace("'", '').replace('-', '')
    words = _title_words(title)
    if not stem or not words:
        return 3
    stem = re.sub(r'(ii|iii|iv)$', lambda found: ROMAN[found[1]], stem)
    joined = ''.join(words)
    letters = [word for word in words if not word.isdigit()]
    number = ''.join(word for word in words if word.isdigit())[:1]
    if stem == joined or (number and stem == ''.join(letters)):
        return 0
    initials = ''.join(word[0] for word in letters)
    if len(initials) > 1 and stem in (initials + number, initials):
        return 1
    if number and letters and stem == letters[0][0] + number:
        return 1
    long_words = [word for word in letters if len(word) >= 4]
    spelled = stem.isalpha() and (_shortened(stem, joined) or _shortened(joined, stem)      # a letter, never a part's digit
                                  or any(_shortened(stem, word) for word in long_words if len(word) >= 7))
    if stem in long_words or spelled:
        return 1
    if any(stem == first + second for i, first in enumerate(long_words) for second in long_words[i + 1:]):
        return 1
    return 2 if re.sub(r'[0-9]+[A-Z]?$', '', command.partition('"')[2].partition('.')[0].upper()) in CONVENTIONAL else 3


def start_candidates(disk: 'CpcDisk') -> list:
    """(command, evidence) of the programs to try on an undecided disk, the likeliest first: the strongest name, then a BASIC
    program (a loader is often one), then the catalogue's order; cheat programs are left out."""
    kinds = {}
    for f in disk.files:
        if f.user == 0:
            kinds.setdefault('RUN"' + f.name.partition('.')[0], f.type)
    commands = [c for c in disk.candidates if not c[4:].startswith(CHEATS)]
    return sorted(((c, name_evidence(disk.title, c)) for c in commands),
                  key=lambda item: (item[1], kinds.get(item[0]) not in ('basic', 'protected')))


def player_start(path) -> str | None:
    """The command in the player's file beside the disk (« <disk name>.start.txt »), or None: its first line, `RUN"NAME`,
    `|CPM` or a bare program name. ValueError when the line cannot be one."""
    path = Path(path)
    beside = path.with_name(path.stem + START_FILE)
    if not beside.is_file():
        return None
    try:
        lines = [line.strip() for line in beside.read_bytes()[:200].decode('utf-8-sig').splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f'{beside.name}: cannot be read ({error}).') from None
    line = lines[0] if lines else ''
    if line.upper().startswith('RUN"'):
        name = line[4:].rstrip('"')
    elif line.upper() == '|CPM':
        return '|CPM'
    else:
        name = line
    if not re.fullmatch(r"[A-Za-z0-9!#$%&'()+\-@^_`{}]{1,8}(\.[A-Za-z0-9]{0,3})?", name):
        raise ValueError(f'{beside.name}: write one line, such as RUN"GAME.')
    return 'RUN"' + name.upper()


def disk_from_bytes(path: Path, member: str, data: bytes) -> CpcDisk:
    extended, cylinders, sides, tracks = parse_image(data)
    kind, files = read_catalogue(data, tracks, sides)
    sha256 = hashlib.sha256(data).hexdigest()
    command, candidates = (REVIEWED_START[sha256][0], ()) if sha256 in REVIEWED_START else run_command(kind, files)
    return CpcDisk(path, member, data, sha256, extended, cylinders, sides, tracks, kind,
                   files, command, candidates)


def _zip_member(path: Path) -> tuple[str, bytes]:
    try:
        with zipfile.ZipFile(path) as bundle:
            members = [info for info in bundle.infolist() if info.filename.casefold().endswith('.dsk') and not info.is_dir()]
            if len(members) != 1:
                raise ValueError(f'{path.name}: a CPC disk archive holds exactly one .dsk ({len(members)} here).')
            if members[0].file_size > MAX_IMAGE:
                raise ValueError(f'{path.name}: {members[0].filename} is larger than any CPC disk.')
            return members[0].filename, bundle.read(members[0])
    except (OSError, zipfile.BadZipFile) as error:
        raise ValueError(f'{path.name}: cannot be read ({error}).') from None


def looks_like_cpc(path: Path) -> bool:
    """A .dsk with the CPCEMU signature, or a ZIP whose one .dsk has it (eight bytes read; nothing else of a ZIP)."""
    suffix = path.suffix.casefold()
    try:
        if suffix == '.dsk':
            with path.open('rb') as source:
                return source.read(8) in SIGNATURES
        if suffix == '.zip':
            with zipfile.ZipFile(path) as bundle:
                members = [info for info in bundle.infolist() if info.filename.casefold().endswith('.dsk')]
                if len(members) != 1 or members[0].file_size > MAX_IMAGE:
                    return False
                with bundle.open(members[0]) as source:
                    return source.read(8) in SIGNATURES
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return False
    return False


def read_disk(path) -> CpcDisk:
    """A .dsk image, or a ZIP holding exactly one; ValueError with the reason otherwise."""
    path = Path(path)
    suffix = path.suffix.casefold()
    if suffix == '.zip':
        member, data = _zip_member(path)
    elif suffix == '.dsk':
        try:
            if path.stat().st_size > MAX_IMAGE:
                raise ValueError(f'{path.name}: larger than any CPC disk.')
            data = path.read_bytes()
        except OSError as error:
            raise ValueError(f'{path.name}: cannot be read ({error.strerror or error}).') from None
        member = ''
    else:
        raise ValueError(f'{path.name}: a CPC disk is a .dsk image or a ZIP holding one.')
    try:
        return disk_from_bytes(path, member, data)
    except ValueError as error:
        raise ValueError(f'{path.name}: {error}.') from None
