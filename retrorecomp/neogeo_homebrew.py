"""Neo Geo cartridges that are not a set of the MAME catalogue (GitHub issue of a Discord player, 17 December 2026).

Two kinds of input reach a conversion beside the catalogued sets and the loose `.neo` file:

* a ZIP that holds one `.neo` container (a NeoSD file packed for storage): its container is read from the archive, as a loose one;
* a ZIP of loose cartridge files nobody catalogued, as a homebrew is distributed (`name-p1.bin`, `-s1`, `-m1`, `-v1`..`-vN`,
  `-c1`..`-c2k`): the container is assembled here from the roles of its files, which the preparation tool (lithogen) cannot do
  since it works from a database of known sets and their decryption.

Assembling by roles is a hypothesis about the files, never a check against a reference, so it accepts only what it can place
without guessing, and says "outside the catalogue" in the conversion's log: the program must carry the cartridge header
(`NEO-GEO` at 0x100, in either byte order), every role must be present with a size the board accepts, the sprite files come
in equal pairs, and no file may be a known file of the catalogue (a damaged or other dump of a catalogued game keeps its
own refusal: its decryption and banking are the catalogue's). Anything else gives None and the caller's original refusal.

What a catalogue entry would give and this cannot know: encryption of the graphics, sound or program (a homebrew is not
encrypted), the split of the sample ROM between ADPCM-A and ADPCM-B (all `-v` files are placed one after the other as one
region, the shape MAME gives most sets), a protection chip, gaps between the sprite pairs, and the routes of the game's own
qualification (an unlisted set has the generic ones).
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
from zipfile import ZipFile, ZipInfo

from . import zip_sets
from .neogeo import (MAX_ARCHIVE_EXPANDED_BYTES, MAX_MEMBER_BYTES, MAX_SET_BYTES, NeoGeoSet, REGION_LIMITS, archive_members,
                     neo_from_stream, parse_neo)

# `dod-p1.bin`, `202-p1.p1`, `game.c2`: a role letter and its number at the end of the name, after a separator.
ROLE = re.compile(r'(?:^|[-._])([psmcv])(\d{1,2})(?:\.[a-z0-9]{1,4})?$')
# What may sit in the archive beside the cartridge files without being one.
DOCUMENTS = ('.txt', '.nfo', '.md', '.diz', '.pdf', '.png', '.jpg', '.jpeg', '.gif', '.url', '.html')
# The program's cartridge header, in the byte order of the file (a program as MAME dumps it has its bytes swapped in pairs).
HEADER_NATURAL = b'NEO-GEO'
HEADER_SWAPPED = b'EN-OEG\x00'
# The numbers of games whose board the engine selects by number (geo_neo.c): a set that carries one is the game's, not a homebrew.
BOARD_NUMBERS = frozenset((0x004, 0x006, 0x008, 0x019, 0x027, 0x036, 0x038, 0x047, 0x048, 0x052, 0x066, 0x080, 0x151, 0x236, 0x242,
                           0x250, 0x251, 0x253, 0x256, 0x257, 0x263, 0x266, 0x268, 0x269, 0x271, 0x275, 0x3e7, 0x999, 0x5003, 0xfedc))


def neo_member(archive: ZipFile) -> ZipInfo | None:
    """The one member of the archive that is a NEO container (`.neo` with the signature), or None: no such member, or several."""
    found = [entry for entry in archive.infolist()
             if not entry.is_dir() and zip_sets.flat_name(entry.filename).casefold().endswith('.neo')]
    if len(found) != 1:
        return None
    entry = found[0]
    if entry.flag_bits & 1 or not 4096 <= entry.file_size <= MAX_MEMBER_BYTES:
        return None
    with archive.open(entry) as source:
        return entry if source.read(4) == b'NEO\x01' else None


def _title(stem: str) -> str:
    text = stem.replace('_', ' ').strip()
    return text.title() if text == text.casefold() else text


def _plan(path: Path, catalogue: list[dict]) -> dict | None:
    """Where each file of a ZIP of loose cartridge files goes, or None when it cannot be placed without guessing."""
    records = archive_members(path, hash_contents=True, cartridge_paths=True)
    known = {part['crc32'] for game in catalogue for part in game['files']}
    roles: dict[str, dict[int, dict]] = {}
    for record in records:
        name = record['name'].casefold()
        match = ROLE.search(name)
        if match is None:
            if name.endswith(DOCUMENTS):
                continue
            return None
        letter, number = match[1], int(match[2])
        if number in roles.setdefault(letter, {}) or record['crc32'] in known:
            return None
        roles[letter][number] = record
    if set(roles) != set('psmvc'):
        return None
    ordered = {letter: [roles[letter][number] for number in sorted(roles[letter])] for letter in roles}
    for letter, files in ordered.items():
        if sorted(roles[letter]) != list(range(1, len(files) + 1)):
            return None
    program, fixed, sound = ordered['p'], ordered['s'], ordered['m']
    if len(fixed) != 1 or len(sound) != 1 or len(program) > 2:
        return None
    if len(program) == 2 and program[0]['bytes'] != 0x100000:
        return None
    program_bytes = sum(item['bytes'] for item in program)
    if not 0x200 <= program_bytes <= REGION_LIMITS[0] or program_bytes & 1:
        return None
    size = fixed[0]['bytes']
    if not (size % 0x20000 == 0 and 0 < size <= REGION_LIMITS[1] or 0x4000 <= size < 0x20000 and not size & (size - 1)):
        return None
    size = sound[0]['bytes']
    if not 0x10000 <= size <= REGION_LIMITS[2] or size & (size - 1):
        return None
    graphics = ordered['c']
    if len(graphics) % 2 or any(a['bytes'] != b['bytes'] for a, b in zip(graphics[::2], graphics[1::2])):
        return None
    graphics_bytes = sum(item['bytes'] for item in graphics)
    if not graphics_bytes or graphics_bytes % 128 or graphics_bytes > REGION_LIMITS[5]:
        return None
    samples = sum(item['bytes'] for item in ordered['v'])
    if not samples or samples > REGION_LIMITS[3]:
        return None
    with ZipFile(path) as archive:
        with archive.open(program[0]['archive_path']) as source:
            start = source.read(0x10a)
    if len(start) < 0x10a:
        return None
    if start[0x100:0x107] == HEADER_NATURAL:
        swap = True
    elif start[0x100:0x107] == HEADER_SWAPPED[:7]:
        swap = False
    else:
        return None
    ngh = start[0x109] | start[0x108] << 8 if swap else start[0x108] | start[0x109] << 8
    if ngh in BOARD_NUMBERS:
        return None
    return {'records': tuple(record for letter in 'psmvc' for record in ordered[letter]), 'ordered': ordered, 'swap': swap,
            'ngh': ngh}


def unlisted_set(path: Path, catalogue: list[dict], set_name: str | None) -> NeoGeoSet | None:
    """The cartridge in `path` when it is a ZIP holding one NEO container or the loose files of a cartridge outside the
    catalogue; None when it is neither (the catalogue's refusal then stands). A damaged container is an error of its own."""
    path = Path(path)
    stem = path.stem
    if set_name not in (None, stem):
        return None
    with zip_sets.zip_errors('Neo Geo'):
        with ZipFile(path) as archive:
            entry = neo_member(archive)
            if entry is not None:
                zip_sets.check_size(path, MAX_SET_BYTES, label='Neo Geo')
                zip_sets.bounded_entries(archive, label='Neo Geo', max_members=1024, max_expanded=MAX_ARCHIVE_EXPANDED_BYTES)
                with archive.open(entry) as source:
                    found = neo_from_stream(source, entry.file_size, path, Path(zip_sets.flat_name(entry.filename)).stem)
                    source.read(1)        # the end of the member: its CRC is checked there
                return dataclasses.replace(found, set_name=stem, origin='neo-in-zip')
        try:
            plan = _plan(path, catalogue)
        except ValueError:
            return None
    if plan is None:
        return None
    members = tuple({key: value for key, value in record.items() if key != 'archive_path'} for record in plan['records'])
    identity = hashlib.sha256(json.dumps(sorted((item['bytes'], item['sha256']) for item in members)).encode()).hexdigest()
    return NeoGeoSet(path, _title(stem), stem, members, identity, ngh=plan['ngh'], origin='loose-files')


def write_container(source: Path, destination: Path, game: NeoGeoSet, catalogue: list[dict]) -> None:
    """Write the NEO container of `game` (read from `source`, a copy of its ZIP) into `destination`, and check it is the
    cartridge the set named. Nothing is written beside the player's files."""
    if game.origin == 'neo-in-zip':
        with ZipFile(source) as archive:
            entry = neo_member(archive)
            if entry is None:
                raise ValueError('Neo Geo cartridge changed during preparation.')
            with archive.open(entry) as stream, destination.open('wb') as out:
                shutil.copyfileobj(stream, out, 1 << 20)
        if parse_neo(destination).sha256 != game.sha256:
            raise ValueError('Neo Geo cartridge changed during preparation.')
        return
    plan = _plan(source, catalogue)
    members = tuple({key: value for key, value in record.items() if key != 'archive_path'} for record in plan['records']) if plan else ()
    if hashlib.sha256(json.dumps(sorted((item['bytes'], item['sha256']) for item in members)).encode()).hexdigest() != game.sha256:
        raise ValueError('Neo Geo cartridge changed during preparation.')
    ordered = plan['ordered']
    with ZipFile(source) as archive:
        def read(record: dict) -> bytes:
            data = archive.read(record['archive_path'])
            if hashlib.sha256(data).hexdigest() != record['sha256']:
                raise ValueError('Neo Geo source changed during cartridge staging.')
            return data

        program = b''.join(read(record) for record in ordered['p'])
        if plan['swap']:
            swapped = bytearray(program)
            swapped[0::2], swapped[1::2] = program[1::2], program[0::2]
            program = bytes(swapped)
        fixed = read(ordered['s'][0])
        sound = read(ordered['m'][0])
        samples = b''.join(read(record) for record in ordered['v'])
        graphics = bytearray()
        for even, odd in zip(ordered['c'][::2], ordered['c'][1::2]):
            low, high = read(even), read(odd)
            joined = bytearray(len(low) * 2)
            joined[0::2], joined[1::2] = low, high
            graphics += joined
    header = bytearray(4096)
    header[:4] = b'NEO\x01'
    struct.pack_into('<6I', header, 4, len(program), len(fixed), len(sound), len(samples), 0, len(graphics))
    struct.pack_into('<I', header, 40, game.ngh)
    header[44:77] = game.title.encode('ascii', errors='replace')[:32].ljust(33, b'\0')
    with destination.open('wb') as out:
        for part in (header, program, fixed, sound, samples, graphics):
            out.write(part)


@contextlib.contextmanager
def build_input(path: Path, game: NeoGeoSet, emit=print):
    """What the build is given for the cartridge `game` (read from `path`): (the file, its set name for the preparation, the
    identity its manifest records). A cartridge of the catalogue and a loose `.neo` are given as they are; one outside the
    catalogue is given as a NEO container written in a scratch folder (never beside the player's file), removed afterwards."""
    if not game.origin:
        yield path, (game.set_name if Path(path).suffix.casefold() != '.neo' else None), game.sha256
        return
    from .neogeo import mirror_short_fixed_rom
    from .neogeo_catalogue import catalogue
    if game.origin == 'neo-in-zip':
        emit('Neo Geo: the NEO cartridge is read from its ZIP.')
    else:
        emit(f'Neo Geo: {game.set_name} is not in the catalogue; its cartridge is assembled from its own files '
             '(program, fixed graphics, sound, samples, sprites), without a MAME check.')
    with tempfile.TemporaryDirectory(prefix='neogeo-cartridge-') as folder:
        container = Path(folder) / (game.set_name + '.neo')
        write_container(Path(path), container, game, catalogue())
        if mirror_short_fixed_rom(container):
            emit('Neo Geo: the 64 KiB fixed-graphics ROM is repeated to 128 KiB, as its chip repeats it.')
        yield container, None, parse_neo(container).sha256
