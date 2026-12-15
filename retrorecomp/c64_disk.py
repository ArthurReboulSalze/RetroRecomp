"""Commodore 64 disks as the converter reads them: one D64 or G64 image (.d64, .g64), a ZIP holding only such images, an M3U listing
one to eight of them (rom_sources.disk_sets writes one for the numbered files of a folder: Disk 1, Disk 2...), and single programs
(.prg, .t64) put on a one-disk D64 built in memory. MIT. Nothing is ever changed or run here.

Rules:
* Identity: a single image is its SHA-256; a set (M3U or ZIP) is the SHA-256 of 'c64-disk-set-v1', a NUL and the
  disks' SHA-256 joined by NULs, in order. A ZIP is the identity of its disks, never of the archive: the same disks are the same
  game however they are packed (a claim of `recovered` still wins, as for the other machines).
* Every read is bounded: a D64 is at most 206,114 bytes, a G64 at most 1 MiB, a ZIP 64 MiB, an M3U 32 KiB and a start file 200
  bytes; an M3U line holds no NUL and no '://'.
* The D64 sizes are the 35, 40 and 42 track images, each with or without its error bytes (one a sector). A G64 stores the GCR
  bit stream of the half-tracks; a track starts anywhere and a sector may run round its end, so each sync (ten or more 1 bits)
  is found at bit level, wrapping. Only the tracks the directory needs are decoded.
* The directory is read from track 18 sector 1 along the chain inside track 18 (at most 18 sectors, a loop stops it). A damaged
  directory gives what could be read, never an exception.
* The start command (`start_program`): the first CLOSED program whose name can be typed. Many cracks begin with DEL separator
  entries, so LOAD"*" is never the first choice. Typed: PETSCII letters as lower case letters, digits and ` + - ! # $ % & ' ( ) .
  ; < > @ [ ] = /`; every other character, and `, : " *` too, as '?' (the DOS wildcard for one character). A name whose typed
  pattern also matches an EARLIER entry (any type but a scratched one) would load that entry: it is skipped for the next
  unambiguous program, and when none is, the command falls back on '*'.
* The player's own start command, one line in `<name>.start.txt` beside the image (cpc_disk's convention), wins over the rule.
* A program (.prg: two bytes of load address then the data; .t64: a tape image of up to 144 of them) is the identity of the FILE (its
  SHA-256) and is put, each program under its own name, on a 35 track D64 that is rebuilt identically every time (`program_disk`). A program
  that loads at $0801 (BASIC, or a BASIC stub) starts like a disk's: LOAD"NAME",8,1 then RUN. Any other load address is machine code with no
  BASIC line to run: a first program of the disk, RETRO-RECOMP RUN, loads it with the first-line idiom (`10 IF A=0 THEN A=1:LOAD"NAME",8,1`)
  and calls it with `SYS` at the LOAD address (the only entry the file can give: a guess, said in the start's reason). A T64's own
  start addresses are the programs' load addresses; an end address that runs past the file is cut at the file's end (many old tapes do).
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import os
from pathlib import Path
import re
import zipfile

from . import recovered

DISK_SUFFIXES = ('.d64', '.g64')
PROGRAM_SUFFIXES = ('.prg', '.t64')
MAX_DISKS = 8
MAX_D64 = 206_114
MAX_G64 = 1024 * 1024
MAX_ZIP = 64 * 1024 * 1024
MAX_M3U = 32 * 1024
MAX_START = 200
MAX_PRG = 65538                            # the two bytes of address and the 64 KiB of the machine
MAX_T64 = 1024 * 1024
MAX_PROGRAMS = 144                         # the 1541's directory
BASIC_START = 0x0801
BOOT_NAME = b'RETRO-RECOMP RUN'
SET_TAG = 'c64-disk-set-v1'
START_FILE = '.start.txt'                 # the Amstrad CPC's convention (cpc_disk.START_FILE): the same name on every computer

# D64 size -> (tracks, with error bytes)
D64_SIZES = {174848: (35, False), 175531: (35, True), 196608: (40, False), 197376: (40, True), 205312: (42, False),
             206114: (42, True)}
G64_SIGNATURE = b'GCR-1541'
GCR = (0x0A, 0x0B, 0x12, 0x13, 0x0E, 0x0F, 0x16, 0x17, 0x09, 0x19, 0x1A, 0x1B, 0x0D, 0x1D, 0x1E, 0x15)
_UNGCR = {format(code, '05b'): nibble for nibble, code in enumerate(GCR)}
DIRECTORY_TRACK = 18
TYPES = ('DEL', 'SEQ', 'PRG', 'USR', 'REL')
_TYPED_PUNCTUATION = frozenset(b" +-!#$%&'().;<>@[]=/")


def sectors_in_track(track: int) -> int:
    """Sectors of a 1541 track: 21 for 1-17, 19 for 18-24, 18 for 25-30, 17 beyond."""
    return 21 if track <= 17 else 19 if track <= 24 else 18 if track <= 30 else 17


def _d64_offset(track: int, sector: int) -> int:
    return (sum(sectors_in_track(t) for t in range(1, track)) + sector) * 256


def sector(image: bytes, track: int, sector: int) -> bytes:
    """The 256 bytes of a sector of a D64 image; ValueError for a size no D64 has or a sector the disk does not have."""
    if len(image) not in D64_SIZES:
        raise ValueError(f'a D64 image is one of {sorted(D64_SIZES)} bytes, not {len(image)}.')
    if not 1 <= track <= D64_SIZES[len(image)][0] or not 0 <= sector < sectors_in_track(track):
        raise ValueError(f'track {track} sector {sector} is not on this disk.')
    start = _d64_offset(track, sector)
    return image[start:start + 256]


# ---- G64 ----

def _g64_header_ok(data: bytes) -> bool:
    return (len(data) >= 12 and data[:8] == G64_SIGNATURE and data[8] == 0 and 1 <= data[9] <= 168
            and len(data) >= 12 + 4 * data[9])


def _g64_track_bits(image: bytes, track: int) -> str | None:
    """The bits of a track, as a string of 0 and 1, or None when the image has no such track."""
    half = (track - 1) * 2
    if not _g64_header_ok(image) or track < 1 or half >= image[9]:
        return None
    offset = int.from_bytes(image[12 + 4 * half:16 + 4 * half], 'little')
    if offset == 0 or offset + 2 > len(image):
        return None
    length = int.from_bytes(image[offset:offset + 2], 'little')
    body = image[offset + 2:offset + 2 + length]
    if len(body) != length or length < 64:
        return None
    return bin(int.from_bytes(body, 'big') | 1 << (8 * length))[3:]


def _ungcr(bits: str, count: int) -> bytes | None:
    """`count` bytes from the GCR bits (ten bits a byte), or None at a code GCR does not have."""
    if len(bits) < 10 * count:
        return None
    out = bytearray()
    for at in range(0, 10 * count, 10):
        high, low = _UNGCR.get(bits[at:at + 5]), _UNGCR.get(bits[at + 5:at + 10])
        if high is None or low is None:
            return None
        out.append(high << 4 | low)
    return bytes(out)


def g64_track(image: bytes, track: int) -> dict[int, bytes]:
    """{sector: its 256 bytes} of the sectors of a track whose header and data blocks are both found and their checksums right."""
    bits = _g64_track_bits(image, track)
    if bits is None:
        return {}
    size = len(bits)
    ring = bits * (3 + 2700 // size)                     # a block may run round the end of the track
    ends: dict[int, int] = {}
    for found in re.finditer('1{10,}', bits * 2):         # the syncs, at bit level, wrapping
        if found.start() >= size:
            break
        ends.setdefault(found.end() % size, found.end() % size)
    syncs = sorted(ends)
    sectors: dict[int, bytes] = {}
    for index, at in enumerate(syncs):
        head = _ungcr(ring[at:at + 60], 6)
        if head is None or head[0] != 0x08 or head[1] != head[2] ^ head[3] ^ head[4] ^ head[5] or head[3] != track:
            continue
        follow = syncs[(index + 1) % len(syncs)]
        block = _ungcr(ring[follow:follow + 2580], 258)
        if block is None or block[0] != 0x07:
            continue
        data = block[1:257]
        check = 0
        for value in data:
            check ^= value
        if check == block[257]:
            sectors.setdefault(head[2], data)
    return sectors


def g64_sector(image: bytes, track: int, sector: int) -> bytes | None:
    """The 256 bytes of a sector of a G64 image, or None when it cannot be read."""
    return g64_track(image, track).get(sector)


# ---- directory ----

@dataclass(frozen=True)
class Entry:
    type: str            # 'DEL', 'SEQ', 'PRG', 'USR' or 'REL'
    closed: bool         # a file that was not closed ("splat") is false
    raw: bytes           # the name as stored, the 0xA0 padding removed
    blocks: int

    @property
    def name(self) -> str:
        return petscii_text(self.raw)


@dataclass(frozen=True)
class Directory:
    name: str
    entries: tuple       # Entry, in directory order; scratched entries (type byte 0) are not listed


@dataclass(frozen=True)
class Start:
    command: str         # what is typed, without the newline
    program: str         # the program it loads ('' for the wildcard)
    reason: str
    player: bool = False # the command is the player's own, from the .start.txt file beside the disk


def petscii_text(raw: bytes) -> str:
    """A PETSCII name as readable text: letters and the characters ASCII shares, '?' for the rest."""
    return ''.join(chr(c) if 0x20 <= c <= 0x5D and c != 0x5C else chr(c - 0x80) if 0xC1 <= c <= 0xDA else '?' for c in raw)


def typed_name(raw: bytes) -> str:
    """The name as it is typed after LOAD": lower case letters, digits, a few signs, and '?' for the other characters."""
    return ''.join(chr(c + 32) if 0x41 <= c <= 0x5A else chr(c) if 0x30 <= c <= 0x39 or c in _TYPED_PUNCTUATION else '?'
                   for c in raw)


def _matches(typed: str, raw: bytes) -> bool:
    """Whether the DOS takes `raw` for the typed pattern ('?' for any character, the same length)."""
    return len(typed) == len(raw) and all(t == '?' or ord(t.upper()) == c for t, c in zip(typed, raw))


def _reader(image: bytes, suffix: str):
    """A function (track, sector) -> bytes | None for the image, decoding a G64 track once."""
    if suffix == '.g64':
        cache: dict[int, dict[int, bytes]] = {}

        def read_g64(track: int, wanted: int) -> bytes | None:
            if track not in cache:
                cache[track] = g64_track(image, track)
            return cache[track].get(wanted)
        return read_g64

    def read_d64(track: int, wanted: int) -> bytes | None:
        try:
            return sector(image, track, wanted)
        except ValueError:
            return None
    return read_d64


def directory(image: bytes, suffix: str) -> Directory:
    """The disk's name and files: from track 18 sector 1 along the chain inside track 18 (at most 18 sectors, a loop stops it).
    A damaged or unreadable directory gives what could be read; ValueError only for a suffix that is no C64 image."""
    suffix = suffix.casefold()
    if suffix not in DISK_SUFFIXES:
        raise ValueError(f'{suffix or "a file without suffix"} is not a Commodore 64 disk image (.d64 or .g64).')
    read = _reader(image, suffix)
    header = read(DIRECTORY_TRACK, 0)
    name = petscii_text(header[0x90:0xA0].rstrip(b'\xa0')) if header else ''
    entries, seen, at = [], set(), 1
    while at not in seen and len(seen) < 18:
        seen.add(at)
        data = read(DIRECTORY_TRACK, at)
        if data is None:
            break
        for index in range(8):
            raw = data[index * 32:index * 32 + 32]
            kind = raw[2]
            if kind == 0 or kind & 7 > 4:
                continue                                     # scratched, or a type no file has
            entries.append(Entry(TYPES[kind & 7], bool(kind & 0x80), bytes(raw[5:21]).rstrip(b'\xa0'),
                                 raw[30] | raw[31] << 8))
        if data[0] != DIRECTORY_TRACK or data[1] >= sectors_in_track(DIRECTORY_TRACK):
            break
        at = data[1]
    return Directory(name, tuple(entries))


def start_program(listing: Directory) -> Start:
    """What is typed to start the game (see the module's rules)."""
    ambiguous, untypeable, programs = [], 0, 0
    for index, entry in enumerate(listing.entries):
        if entry.type != 'PRG' or not entry.closed:
            continue
        programs += 1
        typed = typed_name(entry.raw)
        if not typed.strip('?'):
            untypeable += 1
            continue
        if any(_matches(typed, earlier.raw) for earlier in listing.entries[:index]):
            ambiguous.append(entry.name)
            continue
        reason = 'the first closed PRG file whose name can be typed'
        if ambiguous or index:
            reason += f' (not: {", ".join(ambiguous)}, which would load an earlier entry)' if ambiguous else ' (after other entries)'
        return Start(f'load"{typed}",8,1', entry.name, reason)
    if not programs:
        reason = 'no closed PRG file in the directory: LOAD"*" takes its first entry'
    else:
        reason = (f'no closed PRG file can be loaded by its name ({len(ambiguous)} also match an earlier entry, {untypeable} '
                  'cannot be typed): LOAD"*" takes the first entry')
    return Start('load"*",8,1', '', reason)


def player_start(path) -> str | None:
    """The start command in the player's file beside the image (`<name>.start.txt`, one line of at most 200 bytes), or None.
    The line is `load"NAME",8,1` (the `,8,1` may be left out) or a bare name; it is typed in lower case. ValueError when the
    file cannot be one."""
    path = Path(path)
    beside = path.with_name(path.stem + START_FILE)
    if not beside.is_file():
        return None
    try:
        if beside.stat().st_size > MAX_START:
            raise ValueError(f'{beside.name}: a start file is at most {MAX_START} bytes.')
        lines = [line.strip() for line in beside.read_bytes().decode('utf-8-sig').splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f'{beside.name}: cannot be read ({error}).') from None
    if len(lines) != 1:
        raise ValueError(f'{beside.name}: write one line, such as load"GAME",8,1.')
    line = lines[0]
    full = re.fullmatch(r'load\s*"([^"]{1,16})"\s*(?:,\s*8\s*(?:,\s*1)?)?', line, re.I)
    name = full[1] if full else line
    if not re.fullmatch(r'[\x20-\x7e]{1,16}', name) or '"' in name:
        raise ValueError(f'{beside.name}: write one line, such as load"GAME",8,1.')
    return f'load"{name.lower()}",8,1'


# ---- single programs: .prg and .t64, put on a D64 built here ----

DIRECTORY_SECTORS = (1, 4, 7, 10, 13, 16, 2, 5, 8, 11, 14, 17, 3, 6, 9, 12, 15, 18)     # the order a 1541 gives a directory
D64_TRACKS = 35


def program_name(text: str) -> bytes:
    """A file name as a disk name: upper case letters, digits and the signs a name can be typed with, at most 16 characters."""
    kept = ''.join(c if c.isascii() and (c.isalnum() or ord(c) in _TYPED_PUNCTUATION) else ' ' for c in text.upper())
    return re.sub(r' +', ' ', kept).strip()[:16].encode('ascii') or b'PROGRAM'


def prg_program(data: bytes, stem: str) -> tuple[bytes, int, bytes]:
    """(name, load address, data) of a .prg: two bytes of address then the program; ValueError for what no C64 file can be."""
    if not 3 <= len(data) <= MAX_PRG:
        raise ValueError(f'a .prg is a two byte address and 1 to 65,536 bytes of program, not {len(data)} bytes in all.')
    address = data[0] | data[1] << 8
    if data[:2] == b'\x60\x1a':
        raise ValueError('this .prg starts with the header of an Atari ST program ($601A), not a Commodore 64 address.')
    if address + len(data) - 2 > 0x10000:
        raise ValueError(f'this .prg loads at ${address:04X} and runs past the end of the 64 KiB.')
    return program_name(clean_title(stem)), address, data[2:]


def t64_programs(data: bytes) -> list[tuple[bytes, int, bytes]]:
    """[(name, load address, data)] of the files of a T64 tape image, in tape order. An end address that runs past the next file or
    the end of the image (a common fault of old tools) is cut there, and an end below the start takes everything up to there."""
    if len(data) < 0x60 or data[:3] != b'C64':
        raise ValueError('not a T64 tape image (no "C64" signature).')
    slots = min((data[0x22] | data[0x23] << 8) or (data[0x24] | data[0x25] << 8) or 1, (len(data) - 0x40) // 32)
    entries = []
    for number in range(slots):
        raw = data[0x40 + 32 * number:0x60 + 32 * number]
        offset = int.from_bytes(raw[8:12], 'little')
        if raw[0] != 1 or not 0x40 < offset < len(data):
            continue
        entries.append((offset, raw[2] | raw[3] << 8, raw[4] | raw[5] << 8, bytes(raw[16:32]).rstrip(b' \x00\xa0') or b'PROGRAM'))
    if not entries:
        raise ValueError('this T64 holds no program file.')
    if len(entries) > MAX_PROGRAMS:
        raise ValueError(f'this T64 holds {len(entries)} programs; a disk directory holds {MAX_PROGRAMS}.')
    offsets = sorted({offset for offset, *_ in entries} | {len(data)})
    programs = []
    for offset, start, end, name in entries:
        room = offsets[offsets.index(offset) + 1] - offset
        length = end - start if 0 < end - start <= room else room
        length = min(length, 0x10000 - start)
        if length > 0:
            programs.append((name, start, data[offset:offset + length]))
    if not programs:
        raise ValueError('this T64 holds no program with any data.')
    return programs


def _boot_program(raw: bytes, address: int) -> bytes:
    """The BASIC program (without its address) that loads a machine code file by the first-line idiom and calls it:
    10 IF A=0 THEN A=1:LOAD"NAME",8,1 / 20 SYS address."""
    name = typed_name(raw).upper().encode('ascii')
    lines = [bytes((0x8B, 0x41, 0xB2, 0x30, 0xA7, 0x41, 0xB2, 0x31, 0x3A, 0x93, 0x22)) + name + bytes((0x22, 0x2C, 0x38, 0x2C, 0x31)),
             bytes((0x9E,)) + str(address).encode('ascii')]
    out, at = bytearray(), BASIC_START
    for number, line in zip((10, 20), lines):
        at += 5 + len(line)
        out += at.to_bytes(2, 'little') + number.to_bytes(2, 'little') + line + b'\x00'
    return bytes(out) + b'\x00\x00'


class _Disk:
    """A 35 track D64 being written: the BAM, the directory on track 18 and files in chains of sectors with an interleave of 10."""

    def __init__(self, title: bytes):
        self.image = bytearray(174848)
        self.title = title
        self.tracks = [track for track in range(1, D64_TRACKS + 1) if track != DIRECTORY_TRACK]
        self.free = {track: set(range(sectors_in_track(track))) for track in self.tracks}
        self.at, self.next_sector = 0, 0
        self.files: list[tuple[bytes, int, int, int]] = []        # name, first track, first sector, blocks

    def _take(self) -> tuple[int, int]:
        for _ in range(len(self.tracks) + 1):
            track = self.tracks[self.at]
            if self.free[track]:
                count = sectors_in_track(track)
                found = self.next_sector % count
                while found not in self.free[track]:
                    found = (found + 1) % count
                self.free[track].remove(found)
                self.next_sector = found + 10
                return track, found
            self.at, self.next_sector = (self.at + 1) % len(self.tracks), 0
        raise ValueError('these programs do not fit on one 1541 disk (about 165 KB).')

    def add(self, name: bytes, address: int, program: bytes) -> None:
        body = address.to_bytes(2, 'little') + program
        chain = [self._take() for _ in range(max(1, -(-len(body) // 254)))]
        for index, (track, number) in enumerate(chain):
            piece = body[index * 254:index * 254 + 254]
            at = _d64_offset(track, number)
            if index + 1 < len(chain):
                self.image[at:at + 2] = bytes(chain[index + 1])
            else:
                self.image[at:at + 2] = bytes((0, len(piece) + 1))
            self.image[at + 2:at + 2 + len(piece)] = piece
        self.files.append((name, chain[0][0], chain[0][1], len(chain)))

    def finish(self) -> bytes:
        if len(self.files) > MAX_PROGRAMS:
            raise ValueError(f'a disk directory holds {MAX_PROGRAMS} files.')
        sectors = [0] + list(DIRECTORY_SECTORS[:max(1, -(-len(self.files) // 8))])
        bam = _d64_offset(DIRECTORY_TRACK, 0)
        self.image[bam:bam + 4] = bytes((DIRECTORY_TRACK, 1, 0x41, 0))
        for track in range(1, D64_TRACKS + 1):
            free = set(range(sectors_in_track(track))) if track == DIRECTORY_TRACK else self.free[track]
            if track == DIRECTORY_TRACK:
                free -= set(sectors)
            mask = sum(1 << sector for sector in free)
            at = bam + 4 * track
            self.image[at:at + 4] = bytes((len(free),)) + mask.to_bytes(3, 'little')
        self.image[bam + 0x90:bam + 0xA0] = self.title.ljust(16, b'\xa0')
        self.image[bam + 0xA0:bam + 0xAB] = b'\xa0\xa0RR\xa02A\xa0\xa0\xa0\xa0'
        for index, sector in enumerate(sectors[1:]):
            base = _d64_offset(DIRECTORY_TRACK, sector)
            last = index == len(sectors) - 2
            self.image[base:base + 2] = bytes((0, 0xFF)) if last else bytes((DIRECTORY_TRACK, sectors[index + 2]))
            for slot, (name, track, number, blocks) in enumerate(self.files[index * 8:index * 8 + 8]):
                raw = bytearray(32)
                raw[2:5] = bytes((0x82, track, number))
                raw[5:21] = name.ljust(16, b'\xa0')
                raw[30:32] = blocks.to_bytes(2, 'little')
                self.image[base + slot * 32:base + slot * 32 + 32] = raw
        return bytes(self.image)


def program_disk(data: bytes, suffix: str, stem: str) -> tuple[bytes, Start]:
    """(the D64, the start) of a .prg or .t64: the same bytes every time for the same file. See the module's rules."""
    programs = [prg_program(data, stem)] if suffix == '.prg' else t64_programs(data)
    disk = _Disk(program_name(clean_title(stem)))
    name, address, _ = programs[0]
    boot = address != BASIC_START
    if boot:
        disk.add(BOOT_NAME, BASIC_START, _boot_program(name, address))
    for entry in programs:
        disk.add(*entry)
    image = disk.finish()
    found = start_program(directory(image, '.d64'))
    if boot:
        reason = (f'machine code at ${address:04X}: {BOOT_NAME.decode()} loads {petscii_text(name)} and calls it with SYS {address}, its load '
                  'address (the file gives no other entry)')
    else:
        reason = f'the program {petscii_text(name)} of the file, loaded at $0801'
        if len(programs) > 1:
            reason += f', the first of {len(programs)} on the tape'
    return image, Start(found.command, found.program, reason)


# ---- reading ----

@dataclass(frozen=True)
class C64Disk:
    name: str
    sha256: str
    size: int
    format: str          # 'd64' or 'g64'


@dataclass(frozen=True)
class C64Input:
    path: Path
    sha256: str
    size: int
    title: str
    disks: tuple
    start: Start
    content_sha256: str = ''      # the file's own digest when it was rebuilt from the game's export ('' = the identity)
    sources: tuple = ()           # the image files of an M3U, in order (empty for one file or a ZIP)
    members: tuple = ()           # the ZIP's members, in disk order
    program: str = ''             # '.prg' or '.t64': the one disk is built from the program file (program_disk), not read

    @property
    def game_key(self) -> str:
        return self.sha256

    def disk_data(self) -> list[bytes]:
        """The disks' bytes, in order, checked again against the digests read at the start."""
        if self.program:
            data = [program_disk(_read_program(self.path), self.program, self.path.stem)[0]]
        elif self.members:
            with zipfile.ZipFile(self.path) as bundle:
                data = [_member_bytes(bundle, name, self.path) for name in self.members]
        else:
            data = [_read_file(path) for path in (self.sources or (self.path,))]
        for disk, blob in zip(self.disks, data):
            if hashlib.sha256(blob).hexdigest() != disk.sha256:
                raise ValueError(f'{disk.name} changed during the conversion.')
        return data

    def metadata(self) -> dict:
        kind = 'c64-program' if self.program else 'c64-zip' if self.path.suffix.casefold() == '.zip' else 'c64-set' if (
            self.path.suffix.casefold() == '.m3u' or len(self.disks) > 1) else 'c64-disk'
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size, 'format': kind,
                'disks': [{'name': d.name, 'sha256': d.sha256, 'size': d.size, 'format': d.format} for d in self.disks],
                'start': {'command': self.start.command, 'program': self.start.program, 'reason': self.start.reason, 'player': self.start.player}}


def disk_set_identity(digests) -> str:
    """The game key of a disk set from its disks' SHA-256 in order: the one disk's, or the digest of all of them."""
    digests = list(digests)
    if len(digests) == 1:
        return digests[0]
    return hashlib.sha256((SET_TAG + '\0' + '\0'.join(digests)).encode('ascii')).hexdigest()


def _check_image(name: str, data: bytes) -> str:
    """The format ('d64' or 'g64') of an image by its name and bytes; ValueError for anything else."""
    suffix = Path(name).suffix.casefold()
    if suffix == '.d64':
        if len(data) not in D64_SIZES:
            raise ValueError(f'{name}: not a D64 image (35, 40 or 42 tracks, 174,848 to 206,114 bytes; this file has '
                             f'{len(data)}).')
        return 'd64'
    if suffix == '.g64':
        if len(data) > MAX_G64 or not _g64_header_ok(data):
            raise ValueError(f'{name}: not a G64 image (no GCR-1541 header, or larger than 1 MiB).')
        return 'g64'
    raise ValueError(f'{name}: a Commodore 64 disk is a .d64 or .g64 image.')


def looks_like_d64(path) -> bool:
    path = Path(path)
    try:
        return path.suffix.casefold() == '.d64' and path.stat().st_size in D64_SIZES
    except OSError:
        return False


def looks_like_g64(path) -> bool:
    path = Path(path)
    try:
        if path.suffix.casefold() != '.g64' or not 12 <= path.stat().st_size <= MAX_G64:
            return False
        with path.open('rb') as source:
            head = source.read(10)
        return head[:8] == G64_SIGNATURE and head[8] == 0 and 1 <= head[9] <= 168
    except OSError:
        return False


def _natural(name: str) -> list:
    return [int(part) if part.isdigit() else part for part in re.split(r'(\d+)', name.casefold())]


def zip_members(path) -> list[str] | None:
    """The images of a ZIP in natural order (Disk 2 before Disk 10), or None when it holds anything else than one to eight
    .d64 or .g64 files (a folder inside, another file, a repeated name)."""
    try:
        with zipfile.ZipFile(path) as bundle:
            names = [info.filename for info in bundle.infolist() if not info.is_dir()]
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return None
    if not 1 <= len(names) <= MAX_DISKS or len(set(names)) != len(names):
        return None
    if any(Path(name).suffix.casefold() not in DISK_SUFFIXES or '/' in name.strip('/') or '\\' in name for name in names):
        return None
    return sorted(names, key=_natural)


def _read_file(path: Path) -> bytes:
    limit = MAX_G64 if path.suffix.casefold() == '.g64' else MAX_D64
    try:
        if path.stat().st_size > limit:
            raise ValueError(f'{path.name}: larger than any Commodore 64 disk image of its kind.')
        return path.read_bytes()
    except OSError as error:
        raise ValueError(f'{path.name}: cannot be read ({error.strerror or error}).') from None


def _read_program(path: Path) -> bytes:
    limit = MAX_T64 if path.suffix.casefold() == '.t64' else MAX_PRG
    try:
        if path.stat().st_size > limit:
            raise ValueError(f'{path.name}: larger than any program of its kind.')
        return path.read_bytes()
    except OSError as error:
        raise ValueError(f'{path.name}: cannot be read ({error.strerror or error}).') from None


def looks_like_program(path) -> bool:
    """Whether a .prg or .t64 can be a Commodore 64 program (the checks of program_disk)."""
    path = Path(path)
    try:
        if path.suffix.casefold() not in PROGRAM_SUFFIXES or path.stat().st_size > (MAX_T64 if path.suffix.casefold() == '.t64' else MAX_PRG):
            return False
        program_disk(path.read_bytes(), path.suffix.casefold(), path.stem)
        return True
    except (OSError, ValueError):
        return False


def _member_bytes(bundle: zipfile.ZipFile, name: str, archive: Path) -> bytes:
    limit = MAX_G64 if Path(name).suffix.casefold() == '.g64' else MAX_D64
    try:
        with bundle.open(name) as source:
            data = source.read(limit + 1)
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile) as error:
        raise ValueError(f'{archive.name}: {name} cannot be read ({error}).') from None
    if len(data) > limit:
        raise ValueError(f'{archive.name}: {name} is larger than any Commodore 64 disk image of its kind.')
    return data


def clean_title(name: str) -> str:
    """A file name as a game title, its extension and bracketed tags dropped (the rule of atarist.clean_title, which cannot be
    imported here: that module pulls in the whole converter)."""
    stem = Path(name).stem
    return (re.sub(r'\s*[(\[][^)\]]*[)\]]', '', stem).strip() or stem)[:160]


def _playlist(path: Path) -> list[Path]:
    try:
        if path.stat().st_size > MAX_M3U:
            raise ValueError(f'{path.name}: a disk playlist is at most 32 KiB.')
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f'{path.name}: cannot be read ({error}).') from None
    disks = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '\x00' in line or '://' in line:
            raise ValueError(f'{path.name}: only local disk paths are accepted in a Commodore 64 playlist.')
        value = Path(line)
        disks.append(value if value.is_absolute() else path.parent / value)
    if not 1 <= len(disks) <= MAX_DISKS or len({os.path.normcase(os.path.abspath(d)) for d in disks}) != len(disks):
        raise ValueError(f'{path.name}: a Commodore 64 disk set is one to {MAX_DISKS} distinct disks.')
    if any(disk.suffix.casefold() not in DISK_SUFFIXES for disk in disks):
        raise ValueError(f'{path.name}: a Commodore 64 disk set lists .d64 or .g64 images only.')
    return disks


def lists_disks(path) -> bool:
    """Whether an M3U is a set of Commodore 64 disks: what it lists first is one (a playlist of another machine is left to it)."""
    try:
        return bool(_playlist(Path(path)))
    except ValueError:
        return False


def video_standard(path) -> tuple[str, str]:
    """The video standard a disk is played with when the player chose none, and why: NTSC for a file whose name says it is American or
    Japanese, else PAL (most of what was sold on disk, and every European crack, runs on it)."""
    name = Path(path).stem.upper()
    if any(tag in name for tag in ('(USA', '(U)', 'NTSC', '(JAPAN')):
        return 'ntsc', "the file's name says so"
    return 'pal', 'the default for a Commodore 64 disk'


def read_input(path) -> C64Input:
    """A .d64 or .g64, a ZIP of images, an M3U of them, or a .prg or .t64 program; ValueError with the reason otherwise."""
    path = Path(path)
    suffix = path.suffix.casefold()
    sources: tuple = ()
    members: tuple = ()
    try:
        file_size = path.stat().st_size
    except OSError as error:
        raise ValueError(f'{path.name}: cannot be read ({error.strerror or error}).') from None
    if suffix == '.zip':
        if file_size > MAX_ZIP:
            raise ValueError(f'{path.name}: a disk archive is at most 64 MiB.')
        blob = path.read_bytes()
        names = zip_members(path)
        if names is None:
            raise ValueError(f'{path.name}: a Commodore 64 archive holds one to {MAX_DISKS} .d64 or .g64 images and nothing else.')
        with zipfile.ZipFile(io.BytesIO(blob)) as bundle:
            images = [(Path(name).name, _member_bytes(bundle, name, path)) for name in names]
        members, size, file_digest = tuple(names), file_size, hashlib.sha256(blob).hexdigest()
    elif suffix == '.m3u':
        sources = tuple(_playlist(path))
        images = [(disk.name, _read_file(disk)) for disk in sources]
        size, file_digest = sum(len(data) for _, data in images), hashlib.sha256(path.read_bytes()).hexdigest()
    elif suffix in DISK_SUFFIXES:
        images = [(path.name, _read_file(path))]
        size, file_digest = len(images[0][1]), hashlib.sha256(images[0][1]).hexdigest()
    elif suffix in PROGRAM_SUFFIXES:
        blob = _read_program(path)
        try:
            image, program_start = program_disk(blob, suffix, path.stem)
        except ValueError as error:
            raise ValueError(f'{path.name}: {error}') from None
        images, size, file_digest = [(path.stem + '.d64', image)], len(blob), hashlib.sha256(blob).hexdigest()
    else:
        raise ValueError(f'{path.name}: a Commodore 64 game is a .d64 or .g64 image, a ZIP of them, an M3U, or a single .prg or .t64 program.')
    try:
        disks = tuple(C64Disk(name, hashlib.sha256(data).hexdigest(), len(data), _check_image(name, data)) for name, data in images)
    except ValueError as error:
        raise ValueError(error if suffix in DISK_SUFFIXES else f'{path.name}: {error}') from None
    beside = player_start(path) or (player_start(sources[0]) if sources else None)
    if beside is not None:
        start = Start(beside, '', 'the start command of the player\'s own .start.txt file', True)
    elif suffix in PROGRAM_SUFFIXES:
        start = program_start
    else:
        start = start_program(directory(images[0][1], Path(images[0][0]).suffix))
    title = clean_title(path.name)
    program = suffix if suffix in PROGRAM_SUFFIXES else ''
    identity = file_digest if program else disk_set_identity(disk.sha256 for disk in disks)       # a program is its file
    claim = recovered.claimed(path, file_digest)      # a file rebuilt from the game's export keeps the game's identity
    if claim is None:
        return C64Input(path, identity, size, title, disks, start, '', sources, members, program)
    return C64Input(path, claim.identity, size, title, disks, start, file_digest, sources, members, program)
