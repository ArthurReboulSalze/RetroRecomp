"""An arcade romset's files cut back out of its exported game (rom_from_export): the board loaders undone, driven by the catalogues.

A converted arcade game holds the board's memory as MAME's loader lays it out (arcade_regions.assemble, cps1_board.assemble): every byte of it
came from a place of a file the catalogue names. `files_of` walks the same load operations backwards, from the last one to the first, so that a
byte a later load wrote over is never read as the earlier file's. A file is given only when its CRC-32 and SHA-1 are the catalogue's, so nothing
here has to be trusted: a wrong guess gives no file.

What a board does to its regions after the loader is undone first (`UNDO`, one row a machine): bytes put in another order, a program scrambled
by a chip whose rule is public, a second half the board never reads. What the game does not hold stays unknown: a few bytes the converter
replaced are solved from the file's CRC-32, an unused part is tried as empty or as a repeat, and the rest is missing.

Never given back: a key file. A game whose processor is encrypted holds what the processor executes, not its key (`is_key`).
An interface module: no stamp hashes it.
"""
from __future__ import annotations

from array import array
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import lru_cache, partial
import hashlib
from importlib import import_module
import sys
import zlib



def is_key(region: str) -> bool:
    """Whether a region of a catalogue holds a key file (`key`, `maincpu:key`, `subpcb:maincpu:key`...)."""
    return region.rpartition(':')[2] == 'key'


MAX_PACK = 512 << 20
# The load operations that read a file: (bytes written together, bytes skipped after them, whether the group is written backwards).
# Both loaders' tables say the same of every operation of their catalogues (tests/test_romset_from_export.py).
CONTINUED = ('continue', 'reload', 'ignore')


@dataclass
class Region:
    """A region as the loader left it. `known`: one byte a byte, 255 where the game holds it and 0 where it does not."""
    data: bytearray
    known: bytearray


def whole(data: bytes, size: int | None = None, *, rest_is_empty: bool = False) -> Region:
    """The region whose first bytes are `data`, of `size` bytes: what follows is unknown, or zero when the converter checked that it was."""
    size = len(data) if size is None else size
    missing = max(0, size - len(data))
    return Region(bytearray(data[:size]) + bytearray(missing), bytearray(b'\xff' * min(size, len(data)) + (b'\xff' if rest_is_empty else b'\0') * missing))


# ---- the pack of a game ---------------------------------------------------------------------------------------------------

def _inflate(blob: bytes) -> bytes:
    size = int.from_bytes(blob[4:8], 'little')
    if size > MAX_PACK:
        raise ValueError('the pack is larger than any board')
    stream = zlib.decompressobj()
    raw = stream.decompress(blob[8:], size + 1)
    if len(raw) != size or not stream.eof:
        raise ValueError('the pack does not decode to its size')
    return raw


def unpack(blob: bytes) -> dict[str, bytes]:
    """{name: bytes} of resource 201 of an arcade game: arcade_game.pack's « RRAP » or cps1_build.pack's « CPZ1 »."""
    raw = _inflate(blob)
    if blob[:4] == b'CPZ1' and raw[:8] == b'CPS1PACK':
        at, width = 8, 16
    elif blob[:4] == b'RRAP':
        at, width = 0, 24
    else:
        raise ValueError('not the pack of an arcade game')
    count = int.from_bytes(raw[at:at + 4], 'little')
    if count > 64:
        raise ValueError('not the pack of an arcade game')
    at += 4
    data = at + count * (width + 4)
    found = {}
    for _ in range(count):
        name = raw[at:at + width].rstrip(b'\0').decode('ascii')
        size = int.from_bytes(raw[at + width:at + width + 4], 'little')
        at += width + 4
        if data + size > len(raw):
            raise ValueError('the pack is cut')
        found[name.removesuffix('.bin')] = raw[data:data + size]
        data += size
    return found


# ---- the loader, undone ---------------------------------------------------------------------------------------------------

def _writes(described: dict) -> list[tuple]:
    """(file, its offset, region offset, bytes, layout) of each load of a region in the loader's order; a file of None hides what was there."""
    from .arcade_regions import LAYOUTS
    rows, name, cursor, layout = [], None, 0, LAYOUTS['load']
    for load in described['loads']:
        operation = load['op']
        if operation in ('fill', 'copy'):
            rows.append((None, 0, load['offset'], load['bytes'], LAYOUTS['load']))
            continue
        if operation in LAYOUTS:
            name, cursor, layout = None if load.get('no_dump') else load['name'], 0, LAYOUTS[operation]
        elif operation == 'reload':
            cursor = 0
        elif operation not in CONTINUED:
            raise ValueError('unknown load operation ' + operation)
        if name is None:
            continue
        if operation != 'ignore':
            rows.append((name, cursor, load['offset'], load['bytes'], layout))
        cursor += load['bytes']
    return rows


def _mix(old, new, mask) -> bytes:
    """`new` where `mask` is 255, `old` elsewhere."""
    number = lambda data: int.from_bytes(data, 'little')
    chosen = number(mask)
    every = (1 << 8 * len(mask)) - 1
    return (number(new) & chosen | number(old) & (every ^ chosen)).to_bytes(len(mask), 'little')


def _and(one, two) -> bytes:
    return (int.from_bytes(one, 'little') & int.from_bytes(two, 'little')).to_bytes(len(one), 'little')


def cut(described: list[dict], regions: dict[str, Region], sizes: dict[str, int]) -> dict[str, Region]:
    """What the regions of a set say of each of its files (`sizes`: {name: bytes}): the loads of `described` read from the last to the first."""
    found = {name: whole(b'', size) for name, size in sizes.items()}
    for region in described:
        held = regions.get(region['tag'])
        if held is None:
            continue
        free = bytearray(b'\xff') * len(held.data)               # 0 once a later load wrote there
        for name, cursor, offset, count, (group, skip, backwards) in reversed(_writes(region)):
            step = group + skip
            for index in range(group):
                lane = group - 1 - index if backwards else index
                number = len(range(index, count, group))
                place = slice(offset + lane, offset + lane + (number - 1) * step + 1, step)
                taken = free[place]
                if len(taken) != number:
                    raise ValueError('a load outside its region')
                if name in found:
                    into, seen = slice(cursor + index, cursor + count, group), _and(taken, held.known[place])
                    file = found[name]
                    file.data[into] = _mix(file.data[into], held.data[place], seen)
                    file.known[into] = _mix(file.known[into], seen, seen)
                free[place] = bytes(number)
    return found


# ---- what the game does not hold of a file ----------------------------------------------------------------------------------

def _solved(data: bytes, at: int, count: int, crc32: int) -> bytes:
    """`data` with its `count` (at most four) bytes from `at` such that its CRC-32 is `crc32`: the CRC is linear, so those bytes are a system
    of 32 equations. The caller proves the answer by the file's SHA-1."""
    base = bytearray(data)
    base[at:at + count] = bytes(count)
    start = zlib.crc32(base)
    rows = []                                                   # (what one unknown bit changes in the CRC, the bit)
    for bit in range(8 * count):
        base[at + bit // 8] = 1 << bit % 8
        rows.append([zlib.crc32(base) ^ start, 1 << bit])
        base[at + bit // 8] = 0
    wanted, answer = crc32 ^ start, 0
    for position in range(31, -1, -1):
        pivot = next((row for row in rows if row[0] >> position & 1), None)
        if pivot is None:
            continue
        rows.remove(pivot)
        for row in rows:
            if row[0] >> position & 1:
                row[0] ^= pivot[0]
                row[1] ^= pivot[1]
        if wanted >> position & 1:
            wanted ^= pivot[0]
            answer ^= pivot[1]
    base[at:at + count] = answer.to_bytes(count, 'little')
    return bytes(base)


def candidates(file: Region, crc32: int | None) -> Iterator[bytes]:
    """The whole files a partly known one may be, the likeliest first. With `crc32`, up to four bytes are solved from it."""
    data, known, size = bytes(file.data), bytes(file.known), len(file.data)
    unknown = known.count(0)
    if not unknown:
        yield data
        return
    first, last = known.find(b'\0'), known.rfind(b'\0')
    if crc32 is not None and last - first < 4:
        yield _solved(data, first, last - first + 1, crc32)
    for value in (0xff, 0):
        yield _mix(bytes([value]) * size, data, known)
    part = size // 2                                            # a chip twice as large as what it holds repeats it
    while part and size % part == 0 and part >= 1 << 10:
        repeated, seen = bytes(part), bytes(part)
        for at in range(0, size, part):
            repeated = _mix(repeated, data[at:at + part], known[at:at + part])
            seen = _mix(seen, known[at:at + part], known[at:at + part])
        if 0 in seen:
            break
        yield repeated * (size // part)
        part //= 2


def proved(file: Region, wanted: dict) -> bytes | None:
    """The file the catalogue describes (`wanted`: bytes, crc32, sha1), or None when the game does not say enough of it."""
    if len(file.data) != wanted['bytes'] or not any(file.known):
        return None
    for data in candidates(file, wanted['crc32']):
        if zlib.crc32(data) == wanted['crc32'] and hashlib.sha1(data).hexdigest() == wanted['sha1']:
            return data
    return None


# ---- what each board does to its regions after the loader --------------------------------------------------------------------

@lru_cache(maxsize=1)
def _pang3_inverse() -> bytes:
    from .cps1_board import pang3_decrypt
    program = bytearray(0x100000)
    program[0x80001:0x80201:2] = bytes(range(256))
    table = bytearray(256)
    for value, shown in enumerate(pang3_decrypt(bytes(program))[0x80001:0x80201:2]):
        table[shown] = value
    if len(set(table)) != 256:
        raise ValueError('the Pang! 3 program has no inverse')
    return bytes(table)


def _kabuki_inverse(data: bytes, keys: dict) -> bytes:
    """The sound ROM whose data view (cps1_kabuki.decode) is `data`: each byte's steps in the other order. The four numbers are MAME's, in the
    catalogue; no file of the player is a key here."""
    from .cps1_kabuki import _rol, _swap1, _swap2
    right = bytes(next(value for value in range(256) if _rol(value) == shown) for shown in range(256))
    one, two, mask = keys['swap_key1'], keys['swap_key2'], keys['xor_key']
    rom = bytearray(data)
    for offset in range(min(keys['length'], len(rom))):
        select = ((offset + keys['base'] ^ 0x1fc0) + keys['addr_key'] + 1) & 0xffff
        value = right[_swap1(rom[offset], two >> 16, select >> 8)]
        value = right[_swap2(value, two & 0xffff, select >> 8)] ^ mask
        rom[offset] = _swap1(right[_swap2(value, one >> 16, select & 0xff)], one & 0xffff, select & 0xff)
    return bytes(rom)


def _capcom(game: dict, pack: dict, size: Callable, kept: dict) -> dict[str, Region]:
    from . import cps1_kabuki
    regions = {tag: whole(data) for tag, data in pack.items() if tag not in ('board.txt', 'qsound_dsp')}       # the DSP's ROM is a firmware
    if game['init'] == 'init_pang3':
        program = regions['maincpu'].data
        program[0x80001:0x100000:2] = program[0x80001:0x100000:2].translate(_pang3_inverse())
    if game['machine'] != 'cps2' and (keys := cps1_kabuki.keys_for(game)):
        regions['audiocpu'] = whole(_kabuki_inverse(pack['audiocpu'], keys))
    return regions


def _mitchell(game: dict, pack: dict, size: Callable, kept: dict) -> dict[str, Region]:
    from .mitchell_board import segments
    regions = _same_names()(game, {tag: data for tag, data in pack.items() if tag not in ('program', 'opcodes')}, size, kept)
    if game['kabuki'] is None:                                  # the dump holds the two views, the data first
        return {**regions, 'maincpu': whole(pack['program'] + pack['opcodes'])}
    program = bytearray(pack['program'])
    for place, base, length in segments():
        program[place:place + length] = _kabuki_inverse(program[place:place + length], {**game['kabuki'], 'base': base, 'length': length})
    return {**regions, 'maincpu': whole(program)}


def _words(data: bytes) -> array:
    words = array('I', data)
    if sys.byteorder == 'big':
        words.byteswap()
    return words


def _bits_back(wire: Callable[[bytes], bytes], data: bytes) -> bytes:
    """`data` before `wire`, which moves the bits of each 32-bit word: where each one goes is asked of `wire` itself."""
    moved = _words(wire(b''.join((1 << bit).to_bytes(4, 'little') for bit in range(32))))
    came_from = {to.bit_length() - 1: bit for bit, to in enumerate(moved)}
    tables = [[sum(1 << came_from[8 * lane + bit] for bit in range(8) if value >> bit & 1) for value in range(256)] for lane in range(4)]
    words = array('I', [a | b | c | d for a, b, c, d in zip(*(map(table.__getitem__, data[lane::4]) for lane, table in enumerate(tables)))])
    if sys.byteorder == 'big':
        words.byteswap()
    return words.tobytes()


def _words_back(wire: Callable[[bytes], bytes], data: bytes) -> bytes:
    """`data` before `wire`, which moves whole 32-bit words: each one's place is read on an image that says its own places."""
    shown = _words(data)
    back = array('I', bytes(len(data)))
    for place, value in zip(_words(wire(b''.join(number.to_bytes(4, 'little') for number in range(len(shown))))), shown):
        back[place] = value
    if sys.byteorder == 'big':
        back.byteswap()
    return back.tobytes()


def _konami(game: dict, pack: dict, size: Callable, kept: dict) -> dict[str, Region]:
    from .konami_machine import unit_of
    unit = unit_of(game['board'])
    pack = dict(pack)
    if game['board'] in ('mia', 'tmnt'):                        # these two boards swap the lines of their graphics ROMs (konami_base.wire)
        from . import arcade_regions, konami_base
        pack['tiles'] = _bits_back(konami_base.chunky_to_planar, pack['tiles'])
        sprites = konami_base.mia_sprites
        if game['board'] == 'tmnt':                             # by a PROM the board's model keeps nothing else of
            proms = [region for region in game['regions'] if region['tag'] == 'proms']
            try:
                prom = arcade_regions.assemble({**game, 'regions': proms}, kept, 'Konami')['proms']
            except KeyError:
                prom = None
            sprites = None if prom is None else partial(konami_base.tmnt_sprites, prom=prom)
        if sprites is None:
            del pack['sprites']
        else:
            pack['sprites'] = _bits_back(konami_base.chunky_to_planar, _words_back(sprites, pack['sprites']))
    regions = {tag: whole(pack[name], size(tag)) for tag, name in unit.regions.items() if name in pack and size(tag)}
    if 'eeprom' in pack:
        regions['eeprom'] = whole(pack['eeprom'])
    return regions


def _same_names(*, rest_is_empty: bool = False, renamed: dict[str, str] | None = None) -> Callable:
    """The regions a game packs under their own names, or under `renamed`'s. `rest_is_empty`: the converter refused a set with anything in the
    part it leaves out."""
    def undo(game: dict, pack: dict, size: Callable, kept: dict) -> dict[str, Region]:
        names = {**{name: name for name in pack}, **{name: tag for name, tag in (renamed or {}).items() if name in pack}}
        return {tag: whole(pack[name], size(tag), rest_is_empty=rest_is_empty) for name, tag in names.items() if size(tag)}
    return undo


def _system16(game: dict, pack: dict, size: Callable, kept: dict) -> dict[str, Region]:
    renamed = {'i8751_program': 'mcu', 'speech_program': 'upd7751', 'speech_data': 'upd7751data'}
    if game['driver'] == 'segas16a':
        renamed['tiles'] = 'gfx1'
    regions = _same_names(renamed=renamed)(game, pack, size, kept)
    if game['mapper'] in ('fd1089a', 'fd1089b'):                # the program as the encrypted processor reads it: only its key gives the ROM
        regions.pop('maincpu', None)
    if game['mapper'] == 'mc8123' and 'soundcpu' in regions:
        regions['soundcpu'].known[:0x8000] = bytes(0x8000)
    return regions


def _system32(game: dict, pack: dict, size: Callable, kept: dict) -> dict[str, Region]:
    from . import sys32_board
    regions = _same_names()(game, pack, size, kept)
    for offset, _ in sys32_board.PATCHES.get(game['init'], ()):
        regions['maincpu'].known[offset:offset + 2] = bytes(2)
    if 'v25_program' in pack:
        places = [0] * 0x10000
        for bit, line in enumerate(sys32_board.V25_LINES):
            for address in range(0x10000):
                if address >> line & 1:
                    places[address] |= 1 << bit
        chip = bytearray(0x10000)
        for address, value in zip(places, pack['v25_program']):
            chip[address] = value
        regions['mcu'] = whole(chip)
    return regions


@dataclass(frozen=True)
class Board:
    catalogue: str                  # the module of the machine's catalogue
    undo: Callable[[dict, dict, Callable, dict], dict]      # (set, pack, size of a region, files kept beside the game) -> the regions as the loader left them


UNDO = {'cps1': Board('cps1_catalogue', _capcom), 'cps2': Board('cps2_catalogue', _capcom), 'konami': Board('konami_catalogue', _konami),
        'gx400': Board('gx400_catalogue', _same_names()), 'mitchell': Board('mitchell_catalogue', _mitchell), 'sys16': Board('sys16_catalogue', _system16), 'sys18': Board('sys18_catalogue', _system16),
        'sys24': Board('sys24_catalogue', _same_names(rest_is_empty=True)), 'sys32': Board('sys32_catalogue', _system32),
        'xboard': Board('xboard_catalogue', _same_names(rest_is_empty=True)), 'yboard': Board('yboard_catalogue', _same_names())}


def catalogue(system: str):
    return import_module('.' + UNDO[system].catalogue, __package__)


def key_files(game: dict) -> list[dict]:
    """The key files of a set as the catalogue knows them: never their contents."""
    return [load for region in game['regions'] if is_key(region['tag']) for load in region['loads'] if load.get('name')]


def decrypted(system: str, game: dict, pack: dict[str, bytes]) -> tuple[dict, set]:
    """What the decryption gave the conversion of an encrypted set, as its game holds it: ({(kind, address, bytes of the program): the answer
    the decryption gives, in sega_decrypt's and cps2_crypt's forms}, the regions whose files the processor reads only through it). Read
    from the board modules' packs: an FD1094's table of states is the end of the board's description (sys16_project, sys24_board, xboard_board)."""
    mapper = game.get('mapper') or ''
    if system == 'cps2':
        return {('cps2', 0, len(pack['maincpu'])): pack['maincpu-op']}, set()
    if mapper.startswith('fd1094'):
        program = pack['loaded'] if system == 'sys24' else pack['maincpu']
        count = len(pack['opcodes']) // len(program)
        if not 2 <= count <= 255 or count * len(program) != len(pack['opcodes']) or len(pack['board']) < 2 * count:
            return {}, set()
        return {('fd1094', 0, len(program)): bytes([count]) + pack['board'][-2 * count:] + pack['opcodes']}, set()
    if mapper in ('fd1089a', 'fd1089b'):
        from .sys16_board import board
        size = len(pack['maincpu'])
        split, address = board(game).second_rom.get(game['board'], (0, 0))
        parts = ((0, split, 0), (split, size, address)) if split else ((0, size, 0),)
        return {(mapper, where, end - start): pack['opcodes'][start:end] + pack['maincpu'][start:end] for start, end, where in parts}, {'maincpu'}
    if mapper == 'mc8123':
        return {('mc8123', 0, 0x8000): pack['soundopcodes'] + pack['soundcpu'][:0x8000]}, {'soundcpu'}
    return {}, set()


def keyed(system: str) -> bool:
    """Whether a machine converts sets that carry a key, which ask for their archive again."""
    module = catalogue(system)
    return any(key_files(game) for game in module.games() if module.supported(game))


def sets_of(system: str, pack: dict[str, bytes], name: str | None) -> Iterator[dict]:
    """The set of a game: the one its report names, the one its board's description names, or (a lost report) each set whose smallest region
    gives its files; the caller proves it."""
    module = catalogue(system)
    rows = module.by_set()
    text = pack.get('board.txt') or pack.get('board') or b''
    described = next((line[4:] for line in text.decode('latin-1').splitlines() if line.startswith('set ')), None)
    if row := rows.get(name) or rows.get(described):
        yield row
        return
    for row in module.games():
        sizes = {region['tag']: region['bytes'] for region in row['regions']}
        try:
            regions = {tag: region for tag, region in UNDO[system].undo(row, pack, lambda tag: sizes.get(tag, 0), {}).items() if all(region.known)}
            if module.supported(row) and regions:
                tag = min(regions, key=lambda tag: len(regions[tag].data))
                part = {**row, 'regions': [region for region in row['regions'] if region['tag'] == tag]}
                if files_of(system, part, pack)[1] == []:
                    yield row
        except (KeyError, ValueError, IndexError):
            continue


def files_of(system: str, game: dict, pack: dict[str, bytes], kept: dict[str, bytes] | None = None,
             cuts: dict | None = None) -> tuple[dict[str, bytes], list[dict]]:
    """(the files of a set proved from its game's `pack` (unpack) and what was `kept` beside it, {name: bytes}; the catalogue's rows of the files
    neither gives). `cuts` is given what the game says of each file, whole or not."""
    from .capcom_catalogue import files as catalogue_files
    wanted = catalogue_files(game, system)
    sizes = {region['tag']: region['bytes'] for region in game['regions']}
    kept = {item['name']: kept[item['name']] for item in wanted if item['name'] in (kept or {})
            and not is_key(item['region']) and hashlib.sha1(kept[item['name']]).hexdigest() == item['sha1']}
    regions = UNDO[system].undo(game, pack, lambda tag: sizes.get(tag, 0), kept)
    cut_files = cut(game['regions'], regions, {item['name']: item['bytes'] for item in wanted if not is_key(item['region'])})
    if cuts is not None:
        cuts.update(cut_files)
    found, missing = {}, []
    for item in wanted:
        data = kept.get(item['name']) or (proved(cut_files[item['name']], item) if item['name'] in cut_files else None)
        if data is None:
            missing.append(item)
        else:
            found[item['name']] = data
    return found, missing
