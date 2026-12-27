"""The tracks of a Sega Saturn image that came without its sheet (`.cue` or `.ccd`), worked out from the image itself.

A disc's music lies after its data in a single-file image, but only the sheet says where each track starts. Without it the common reader
(`psx_disc.read_raw_image`) sees one data track: the game gets no music, and one that looks for its music in the disc's table of contents
leaves for the console's CD player (Panzer Dragoon II). Nothing here changes or writes a file, and a sheet that is there always wins
(`saturn_disc.open_disc`).

What is sure: where the data stops (the first sector without the CD's sync pattern), so where track 2 starts. The two seconds before its
music are in the image or not, which the size written in the disc's volume descriptor tells: it counts the whole disc, and on 56 of the 59
lone images looked at it is the image's own size or two seconds more, to one sector. Any other size longer than the image is a cut image; a
shorter one tells nothing, and the pause must then be heard as two seconds of silence.

What is guessed: every later track. A CD leaves two seconds between two tracks, and they are digital silence on the discs looked at: a track
starts where a silence of about two seconds ends. Measured on 25 December 2026 on eight discs whose tracks are known: their 106 music tracks
were all found, none was invented, and each start is 0 to 2 sectors (27 ms) after the real one, inside the silence. A silence inside a piece of
music, or two pieces that follow each other without one, would still deceive it: the conversion says that these tracks are a guess.

Known limits, accepted. An image cut by 148 to 152 sectors whose pause is stored but not silent passes for one that leaves its pause out: its
music starts two seconds off. An image of data alone is refused, never mislaid, when its last sector is neither data nor blank, or when it ends
in blank sectors and one bad sector lies exactly where the search for the data's end looks. In a folder of several images, a sheet that cannot
be read and does not name this one does not stop the guess: one broken sheet must not refuse a whole library.

When nothing can be guessed the disc is refused with the reason, never given a wrong layout: music that goes on too long without a silence,
data after the music, more tracks than a CD holds, a cut image, a file longer than a CD, or one that is only the first track of its disc.
"""
from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path

from . import psx_disc
from .psx_disc import PREGAP, SECTOR, SYNC, Disc, DiscError, Track

# Word for word the English of `saturn_disc_tracks` in retrorecomp/interface_strings/strings_machines.py (it is translated from this text).
LOST = ('This disc image came without its track list (.cue), and its music tracks cannot be worked out. '
        'Add the .cue with all the files it names.')
SILENCE = 145                      # sectors: two seconds (150), less what a dump's offset cuts at both ends (149 at the least on the known discs)
SHORTEST = 4 * 75                  # sectors: a CD's track lasts four seconds at least, so two closer starts are one
LONGEST = 10 * 60 * 75             # sectors: longer than this without a silence (8.3 minutes at the most on the known discs), a track was missed
MOST = 100 * 60 * 75               # sectors: no CD is longer (its times have two digits of minutes)
CLOSE = 2                          # sectors: how far the size the disc says may be from the image's
_STEP = 256                        # sectors read at once
_ZERO = bytes(SECTOR)


class LostTracks(DiscError):
    """A Saturn image without its sheet whose tracks cannot be worked out."""

    def __init__(self, path: Path):
        super().__init__(f'{Path(path).name}: {LOST}')


def _is_data(sector: bytes) -> bool:
    return sector[:12] == SYNC


def data_end(read, sectors: int) -> int:
    """The first sector after the data of an image whose first sector is data and whose last one is not."""
    data, other = 0, sectors - 1
    while other - data > 1:
        middle = (data + other) // 2
        if _is_data(read(middle, 1)):
            data = middle
        else:
            other = middle
    return other


def silences(read, first: int, end: int) -> tuple[int, list[tuple[int, int]]] | None:
    """The first sector that is not silent from `first` on (`end` when all are), then (first sector, sector after the last) of each long
    silence but one that lasts to the end; None when data is met."""
    found, start, heard = [], None, end
    for base in range(first, end, _STEP):
        block = read(base, min(_STEP, end - base))
        if not any(block):
            start = base if start is None else start
            continue
        for at in range(0, len(block), SECTOR):
            sector = block[at:at + SECTOR]
            if _is_data(sector):
                return None
            here = base + at // SECTOR
            if sector == _ZERO:
                start = here if start is None else start
            else:
                heard = min(heard, here)
                if start is not None and here - start >= SILENCE:
                    found.append((start, here))
                start = None
    return heard, found


def pause_stored(missing: int, silent: int) -> bool | None:
    """Whether the two seconds before track 2 are in the image, from the sectors `missing` from it by the size the disc says and the
    `silent` ones that follow its data; None when that cannot be known."""
    if abs(missing) <= CLOSE:
        return True
    if abs(missing - PREGAP) <= CLOSE:
        return False if silent < SILENCE else None       # the pause left out, or an image cut by as much: its silence would say so
    return True if missing < 0 and silent >= SILENCE else None


def starts(first: int, end: int, quiet: list[tuple[int, int]]) -> list[int]:
    """Where each music track starts: `first`, which is sure, then the end of each silence. Of two starts closer than a track can be, the
    later one counts (some discs have a click between the silence that ends a track and the one before the next)."""
    found = [first]
    for _start, after in quiet:
        if after - first < SHORTEST or end - after < SHORTEST:
            continue
        if after - found[-1] < SHORTEST:
            found[-1] = after
        else:
            found.append(after)
    return found


@lru_cache(maxsize=64)
def _layout(path: str, size: int, modified: int, volume: int) -> tuple | None:
    """(where the data stops, whether the pause before track 2 is in the image, the music tracks' first sectors in the image, none when only
    silence follows the data); None when they cannot be worked out. Kept for the process: the whole of the music is read for it, and a conversion opens its disc several times."""
    sectors = size // SECTOR
    with open(path, 'rb') as file:
        def read(sector: int, count: int) -> bytes:
            file.seek(sector * SECTOR)
            data = file.read(count * SECTOR)
            if len(data) != count * SECTOR:
                raise DiscError(f'{Path(path).name}: short read at sector {sector}')
            return data
        stop = data_end(read, sectors)
        listened = silences(read, stop, sectors)
    if listened is None:
        return None
    heard, quiet = listened
    if heard == sectors:
        return stop, True, ()
    paused = pause_stored(volume - sectors, heard - stop)
    first = stop + PREGAP if paused else stop
    if paused is None or first >= sectors:
        return None
    found = starts(first, sectors, quiet)
    if len(found) >= psx_disc.MAX_TRACKS or any(b - a > LONGEST for a, b in zip(found, [*found[1:], sectors])):
        return None
    return stop, paused, tuple(found)


@lru_cache(maxsize=64)
def _hides_music(path: str, size: int, modified: int) -> bool:
    """Whether an image that ends with data has music before it. Looked for twice in the shortest track a CD can hold; one bad sector alone,
    or a blank one, is not music."""
    with open(path, 'rb') as file:
        def sounds(sector: int) -> bool:
            file.seek(sector * SECTOR)
            data = file.read(SECTOR)
            return not _is_data(data) and any(data)
        return any(sounds(at) and sounds(at + 1) for at in range(0, size // SECTOR - 1, SHORTEST // 2))


def volume_sectors(disc: Disc) -> int:
    """The size of the whole disc, music included, as its volume descriptor (sector 16) gives it."""
    return int.from_bytes(disc.user(disc.tracks[0].start + 16)[80:84], 'little')


def rebuild(disc: Disc) -> Disc:
    """The disc of a bare raw image with the tracks it lost; `disc` itself when it holds data alone, as its volume says. Raises LostTracks
    when it has music whose tracks cannot be worked out, or when its music is not in the file."""
    track, source = disc.tracks[0], disc.sources[0]
    sectors, volume = source.frames(), volume_sectors(disc)
    if sectors > MOST:
        raise LostTracks(disc.path)
    status = os.stat(source.path)
    file = str(source.path), status.st_size, status.st_mtime_ns
    if _is_data(source.read((sectors - 1) * SECTOR, SECTOR)):
        layout = None if _hides_music(*file) else (sectors, True, ())
    else:
        layout = _layout(*file, volume)
    if layout is None:
        raise LostTracks(disc.path)
    stop, paused, found = layout
    if not found:                                         # data alone, blank sectors at its end or not
        if volume - sectors >= PREGAP + SHORTEST:         # the disc goes on after this file, long enough for a track: only its first one is here
            raise LostTracks(disc.path)
        return disc
    shift = 0 if paused else PREGAP                       # what the disc has and the image has not
    tracks = [Track(1, track.mode, 0, stop, 0, source)]
    for number, first in enumerate(found, start=2):
        end = found[number - 1] - PREGAP if number - 1 < len(found) else sectors
        tracks.append(Track(number, 'AUDIO', first + shift, end - first, PREGAP, source, offset=first * SECTOR,
                            stored_pregap=PREGAP if number > 2 or paused else 0))
    made = Disc(disc.path, disc.container, tracks, disc.sources, disc.index, disc.count)
    made.rebuilt = True                                   # its music tracks come from here: the report and the window say so
    return made
