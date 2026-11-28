"""The PC CD of an adventure game (an ISO, or BIN files and their CUE sheet): its files and its CD music.

ScummVM reads folders, so scummvm_export treats such an image as it treats a ZIP of a game folder: the files are copied out
of it, and each audio track becomes a WAV file ScummVM plays in place of the CD. The sectors and the ISO 9660 records are
the shared disc reader's (psx_disc); this adds the Joliet names of Windows-era discs, large directories and the audio files.
One image is one disc: a game on several discs is copied into one folder, as ScummVM asks.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import wave
from pathlib import Path

from . import psx_disc
from .psx_disc import DiscError

EXTENSIONS = ('.iso', '.cue')
SECTOR_DATA = 2048
SECTOR_AUDIO = 2352
MAX_FILES = 20000
MAX_DEPTH = 16
MAX_DIRECTORY_SECTORS = 4096
_JOLIET = (b'%/@', b'%/C', b'%/E')
_TRACK_FILE = re.compile(r'track_?0*(\d+)\.(?:ogg|flac|fla|mp3|m4a|wav)', re.IGNORECASE)


@dataclass(frozen=True)
class DiscFile:
    name: str          # path on the disc, with '/'
    lba: int
    file_size: int     # the name zipfile.ZipInfo gives it: scummvm_export reads both alike


@dataclass(frozen=True)
class AudioTrack:
    """One CD audio track, as the file ScummVM looks for. Its own CD code plays the disc's track number N+1 when an engine
    asks for track N (backends/audiocd), so the file of CD track 2, the first audio track after the data, is track1."""
    number: int        # the CD's number
    sectors: int

    @property
    def name(self) -> str:
        return f'track{self.number - 1}.wav'

    @property
    def file_size(self) -> int:
        return 44 + self.sectors * SECTOR_AUDIO


class _Volume(psx_disc.Iso9660):
    joliet = False

    def __init__(self, disc):
        super().__init__(disc)
        for sector in range(17, 32):
            data = disc.user(self.base + sector)
            if data[1:6] != b'CD001' or data[0] == 255:
                break
            if data[0] == 2 and data[88:91] in _JOLIET:
                self.joliet = True
                self.root = self._record(data[156:190])
                break

    def _record(self, rec: bytes):
        entry = psx_disc.Iso9660._record(rec)
        if not self.joliet:
            return entry
        name = rec[33:33 + rec[32]].decode('utf-16-be', errors='replace').split(';', 1)[0]
        return psx_disc.IsoEntry(name, entry.lba, entry.size, entry.directory)

    def listdir(self, entry):
        """A large directory in pieces: records never cross a sector, and the shared reader bounds one reading."""
        sectors = (entry.size + SECTOR_DATA - 1) // SECTOR_DATA
        if not entry.directory or sectors > MAX_DIRECTORY_SECTORS:
            raise DiscError('a directory too large to read')
        out = []
        for first in range(0, sectors, 64):
            size = min(entry.size - first * SECTOR_DATA, 64 * SECTOR_DATA)
            out += super().listdir(psx_disc.IsoEntry(entry.name, entry.lba + first, size, True))
        return out


def _safe(name: str) -> bool:
    return bool(name) and name not in ('.', '..') and not any(c in '/\\:*?"<>|' or ord(c) < 32 for c in name)


def listing(path) -> tuple[list[DiscFile], list[AudioTrack]]:
    """The files and the audio tracks of a data CD; DiscError when the image is not one this reader can read."""
    path = Path(path)
    try:
        disc = psx_disc.open_disc(path)
        try:
            if disc.tracks[0].audio:
                raise DiscError(f'{path.name}: track 1 is CD audio, not data')
            volume = _Volume(disc)
            files, seen = [], set()
            folders = [('', volume.root, 0)]
            while folders:
                prefix, folder, depth = folders.pop(0)
                if folder.lba in seen or depth > MAX_DEPTH:
                    continue
                seen.add(folder.lba)
                for entry in volume.listdir(folder):
                    name = entry.name.rstrip('.')
                    if not _safe(name):
                        raise DiscError(f'{path.name}: a file name that cannot be written ({entry.name!r})')
                    if entry.directory:
                        folders.append((prefix + name + '/', entry, depth + 1))
                    else:
                        files.append(DiscFile(prefix + name, entry.lba, entry.size))
                        if len(files) > MAX_FILES:
                            raise DiscError(f'{path.name}: more than {MAX_FILES} files')
            audio = [AudioTrack(t.number, t.length) for t in disc.tracks if t.audio and t.length > 0]
            return files, audio
        finally:
            disc.close()
    except (OSError, ValueError, IndexError) as exc:      # a damaged image: short records, sectors outside the disc
        if isinstance(exc, DiscError):
            raise
        raise DiscError(f'{path.name}: {exc}') from exc


def missing_audio(tracks: list[AudioTrack], names: list[str]) -> list[AudioTrack]:
    """The tracks whose music the game folder does not already hold as a file (`names`: the files at its top)."""
    held = {int(match.group(1)) for match in map(_TRACK_FILE.fullmatch, names) if match}
    return [track for track in tracks if track.number - 1 not in held]


def extract(path, members: list, target: Path) -> None:
    """Write `members` ([(relative path, DiscFile)]) of the image under `target`."""
    disc = psx_disc.open_disc(Path(path))
    try:
        base = disc.data_track().start
        for relative, item in members:
            out = target / relative
            out.parent.mkdir(parents=True, exist_ok=True)
            left, sector = item.file_size, base + item.lba
            with open(out, 'wb') as written:
                while left > 0:
                    block = disc.user(sector)[:left]
                    written.write(block)
                    left -= len(block)
                    sector += 1
    finally:
        disc.close()


def write_audio(path, tracks: list[AudioTrack], target: Path) -> None:
    """Each of `tracks` as 44.1 kHz 16-bit stereo WAV in `target`."""
    wanted = {track.number for track in tracks}
    disc = psx_disc.open_disc(Path(path))
    try:
        for track in disc.tracks:
            if track.number not in wanted or not track.audio:
                continue
            with wave.open(str(target / AudioTrack(track.number, track.length).name), 'wb') as out:
                out.setnchannels(2)
                out.setsampwidth(2)
                out.setframerate(44100)
                for first in range(0, track.length, 256):
                    last = min(first + 256, track.length)
                    out.writeframes(b''.join(disc.raw(track.start + n) for n in range(first, last)))
    finally:
        disc.close()
