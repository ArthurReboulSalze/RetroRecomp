"""A game on its floppy disks, written here (MIT, ours): a boot ROM in the place of a Kickstart, and two disks with sectors of noise.

It loads twelve cylinders of the first disk, writes one track in AmigaDOS's way and one in its own, reads both back, stops the motor, and
then asks for the second disk as most games do: it reads the same track again and again until it is that disk's, and loads ten cylinders
from it. Sums of what it read are in RAM and in the background's colour, so the traces of two machines show where they part.

    python -B floppy.py FOLDER [--a1200] [vAmiga=PLAYER chips=PLAYER]

writes it as an install that Retro-Recomp's development players run (--install FOLDER), for the Amiga 500 or the Amiga 1200; with players, runs it on them too and compares every
frame with the first one's: picture, RAM, registers, the frame at which the second disk goes in, and the file of what the game wrote.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

SECTORS, SECTOR, TRACKS = 11, 512, 160
ROM_BASE, ROM_SIZE = 0xFC0000, 0x40000
CUSTOM, CIA_A, CIA_B = 0xDFF000, 0xBFE001, 0xBFD100
READ, WRITE, SUMS, DONE, STAGE = 0x20000, 0x30000, 0x1000, 0x900, 0x902
READ_WORDS, WRITE_WORDS = 6400, 6250
MOTOR, NO_STEP, OUTWARDS, LOWER = 0x70, 1, 2, 4         # CIA B's port B with the motor on and df0 selected


def track_words(number: int, sectors: bytes) -> bytes:
    """A track as AmigaDOS writes it: eleven sectors, each with its two sync words, its header and their sums."""
    def halves(data: bytes) -> bytes:
        odd = bytes(b >> 1 & 0x55 for b in data)
        return odd + bytes(b & 0x55 for b in data)

    def total(bits: bytes) -> bytes:
        out = 0
        for (long,) in struct.iter_unpack('>I', bits):
            out ^= long
        return halves(struct.pack('>I', out))
    out = b''
    for sector in range(SECTORS):
        head = halves(bytes([0xFF, number, sector, SECTORS - sector])) + bytes(32)
        data = halves(sectors[sector * SECTOR:(sector + 1) * SECTOR])
        out += b'\0\0\0\0' + b'\x44\x89\x44\x89' + head + total(head) + total(data) + data
    # The clock bits: one between two noughts.
    cells = bytearray(out)
    previous = 0
    for n, byte in enumerate(cells):
        if n % 1088 not in range(4, 8):
            for bit in range(7, 0, -2):
                before = previous if bit == 7 else byte >> bit + 1 & 1
                if not before and not byte >> bit - 1 & 1:
                    byte |= 1 << bit
            cells[n] = byte
        previous = byte & 1
    return bytes(cells)


class Code:
    """Words of a program, with names for places in it."""
    def __init__(self, base: int, a1200: bool):
        self.waits = 4 if a1200 else 1                  # her CPU is that much quicker, and more
        self.base, self.words, self.places, self.jumps = base, [], {}, []

    def __call__(self, *words: int):
        self.words += words

    def at(self, name: str):
        self.places[name] = len(self.words)

    def branch(self, opcode: int, name: str):
        self.words += [opcode, 0]
        self.jumps.append((len(self.words) - 1, name))

    def long(self, value: int):
        self(value >> 16, value & 0xFFFF)

    def move_w(self, value: int, address: int):
        self(0x33FC, value), self.long(address)

    def move_b(self, value: int, address: int):
        self(0x13FC, value), self.long(address)

    def custom(self, register: int, value: int):
        self.move_w(value, CUSTOM + register)

    def wait(self, loops: int):
        self(*(0x303C, loops, 0x51C8, 0xFFFE) * self.waits)     # move.w #loops,d0; dbf d0,*

    def bytes(self) -> bytes:
        for place, name in self.jumps:
            self.words[place] = 2 * (self.places[name] - place) & 0xFFFF
        return struct.pack(f'>{len(self.words)}H', *self.words)


def step(c: Code, direction: int):
    c.move_b(MOTOR | LOWER | direction, CIA_B), c.move_b(MOTOR | LOWER | direction | NO_STEP, CIA_B)
    c.wait(14000)                                       # the head comes to rest: 20 ms


def transfer(c: Code, address: int, length: int):
    """A transfer, and the wait for its interrupt."""
    c.move_w(0, DONE)
    c.custom(0x24, 0x4000)
    c(0x23FC), c.long(address), c.long(CUSTOM + 0x20)   # DSKPT
    c.custom(0x24, length), c.custom(0x24, length)
    c(0x4A79), c.long(DONE), c(0x67F8)                  # tst.w DONE; beq there
    c.custom(0x24, 0x4000)


def read(c: Code):
    transfer(c, READ, 0x8000 | READ_WORDS)
    c.branch(0x6100, 'sum')


def both_sides(c: Code):
    for side in (LOWER, 0):
        c.move_b(MOTOR | side | OUTWARDS | NO_STEP, CIA_B)
        c.wait(200)
        read(c)


def cylinders(c: Code, count: int, name: str):
    c(0x3C3C, count - 1)                                # move.w #count-1,d6
    c.at(name)
    both_sides(c)
    step(c, 0)
    c.branch(0x51CE, name)                              # dbf d6


def program(tracks: list[bytes], a1200: bool) -> bytes:
    """The ROM: its vectors, the program, and the tracks it writes."""
    data = 0x10000
    c = Code(ROM_BASE + 0x100, a1200)
    c.move_b(3, CIA_A + 0x200), c.move_b(2, CIA_A)      # RAM at 0
    c.move_b(0xFF, CIA_B), c.move_b(0xFF, CIA_B + 0x200)
    c(0x23FC), c.long(ROM_BASE + 0x80), c.long(0x64)    # the level 1 interrupt
    c.custom(0x9A, 0xC002), c.custom(0x96, 0x8210)
    c.custom(0x7E, 0x4489), c.custom(0x9E, 0x7F00), c.custom(0x9E, 0x9500)
    c(0x45F9), c.long(SUMS), c(0x7400)                  # lea SUMS,a2; moveq #0,d2
    c(0x46FC, 0x2000)
    c.move_b(MOTOR | LOWER | OUTWARDS | NO_STEP | 8, CIA_B), c.move_b(MOTOR | LOWER | OUTWARDS | NO_STEP, CIA_B)
    c(0x0839, 5), c.long(CIA_A), c(0x66F6)              # until the drive is ready
    c.at('home')
    c(0x0839, 4), c.long(CIA_A)
    c.branch(0x6700, 'there')
    step(c, OUTWARDS)
    c.branch(0x6000, 'home')
    c.at('there')
    cylinders(c, 12, 'first')
    c.move_w(1, STAGE)
    for n in range(len(tracks)):
        c(0x41F9), c.long(ROM_BASE + data + n * 0x4000), c(0x43F9), c.long(WRITE)
        c(0x303C, WRITE_WORDS - 1, 0x32D8, 0x51C8, 0xFFFC)                              # the track into chip RAM
        c.move_b(MOTOR | (0 if n else LOWER) | OUTWARDS | NO_STEP, CIA_B), c.wait(200)
        c.custom(0x9E, 0x0400)                                                          # a write waits for no sync word
        transfer(c, WRITE, 0xC000 | WRITE_WORDS)
        c.custom(0x9E, 0x8400), c.wait(3000)
    both_sides(c)
    c.move_w(2, STAGE)
    c.move_b(0xFF, CIA_B), c.move_b(0xF7, CIA_B), c.move_b(0xFF, CIA_B)                 # the motor off
    c.wait(60000), c.wait(60000)
    # Another disk is asked for: the first track, until it is the second disk's.
    c.move_b(MOTOR | LOWER | OUTWARDS | NO_STEP | 8, CIA_B), c.move_b(MOTOR | LOWER | OUTWARDS | NO_STEP, CIA_B)
    c.wait(60000)
    for _ in range(12):
        step(c, OUTWARDS)
    c.at('ask')
    step(c, 0), step(c, OUTWARDS)                       # what clears the sign of a changed disk
    c.wait(60000)
    c(0x0839, 2), c.long(CIA_A)
    c.branch(0x6700, 'ask')
    transfer(c, READ, 0x8000 | READ_WORDS)
    c.branch(0x6100, 'find')
    c(0x0C80), c.long(0xD15C0002)                       # cmpi.l #,d0
    c.branch(0x6600, 'ask')
    c.move_w(3, STAGE)
    cylinders(c, 10, 'second')
    c.move_w(4, STAGE)
    c.move_b(0xFF, CIA_B), c.move_b(0xF7, CIA_B), c.move_b(0xFF, CIA_B)
    c.at('end')
    c.branch(0x6000, 'end')
    # The sum of the track read, into the next place of SUMS and the colour.
    c.at('sum')
    c(0x41F9), c.long(READ), c(0x303C, READ_WORDS - 1)
    c.at('add')
    c(0x3218, 0xE39A, 0xD441)                           # move.w (a0)+,d1; rol.l #1,d2; add.w d1,d2
    c.branch(0x51C8, 'add')
    c(0x24C2, 0x33C2), c.long(CUSTOM + 0x180)           # move.l d2,(a2)+; move.w d2,COLOR00
    c(0x4E75)
    # The first long of sector 0, in d0.
    c.at('find')
    c(0x41F9), c.long(READ), c(0x323C, READ_WORDS - 300)
    c.at('look')
    c(0x0C98), c.long(0x44894489)                       # cmpi.l #,(a0)+
    c.branch(0x6700, 'mark')
    c(0x5588)                                           # subq.l #2,a0
    c.branch(0x51C9, 'look')
    c(0x7000, 0x4E75)
    c.at('mark')
    # The transfer began after the first sync word, so any sector may be the first here: its number is in the header's low bits.
    for reg, places in ((0x2028, 0), (0x2228, 4)):      # move.l d16(a0),d0 / d1
        c(reg, places)
    c(0x0280), c.long(0x55555555), c(0x0281), c.long(0x55555555), c(0xE388, 0x8081)     # and, and, lsl.l #1,d0, or.l d1,d0
    c(0x0280), c.long(0x0000FF00)
    c.branch(0x6600, 'look')
    c(0x2028, 56), c(0x2228, 56 + SECTOR)
    c(0x0280), c.long(0x55555555), c(0x0281), c.long(0x55555555), c(0xE388, 0x8081)
    c(0x4E75)
    code = c.bytes()
    rom = bytearray(ROM_SIZE)
    rom[0:8] = struct.pack('>II', 0x7FFF0, ROM_BASE + 0x100)
    rom[0x80:0x80 + 16] = struct.pack('>HHIHHI', 0x33FC, 1, DONE, 0x33FC, 2, CUSTOM + 0x9C)
    rom[0x90:0x92] = b'\x4E\x73'
    assert len(code) < data - 0x100
    rom[0x100:0x100 + len(code)] = code
    for n, track in enumerate(tracks):
        rom[data + n * 0x4000:data + n * 0x4000 + len(track)] = track
    # An Amiga 1200's ROM has 512 KiB: she finds the vectors in the first half, and the program where it is.
    return bytes(rom) * (2 if a1200 else 1)


def install(folder: Path, a1200: bool = False) -> Path:
    noise = random.Random(1985)
    folder.mkdir(parents=True, exist_ok=True)
    for number in (1, 2):
        image = bytearray(noise.randbytes(TRACKS * SECTORS * SECTOR))
        image[0:4] = struct.pack('>I', 0xD15C0000 | number)
        (folder / f'disk{number}.adf').write_bytes(image)
    # On cylinder 12: new sectors, and sectors that say they are another track's, which AmigaDOS would not take.
    tracks = [track_words(24, noise.randbytes(SECTORS * SECTOR)), track_words(99, noise.randbytes(SECTORS * SECTOR))]
    (folder / 'kick.rom').write_bytes(program(tracks, a1200))
    (folder / 'install.txt').write_text(('model 1200\n' if a1200 else '') + 'kickstart kick.rom\nntsc 0\ndisk disk1.adf\ndisk disk2.adf\n', encoding='ascii', newline='\n')
    return folder


def play(player: Path, game: Path, work: Path, frames: int) -> dict:
    """What a player's run leaves: its trace by columns, its changes of disk, and its save files."""
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run([player, '--headless', '--reference-cpu', '--install', game, '--saves', work / 'saves', '--frames', str(frames), '--trace', work / 'trace.tsv',
                    '--report', work / 'report.json'], cwd=work, check=True, capture_output=True, timeout=600,
                   env={**os.environ, 'SDL_AUDIODRIVER': 'dummy', 'RR_LIKE_VAMIGA': '1'})
    rows = [line.split('\t') for line in (work / 'trace.tsv').read_text(encoding='ascii').splitlines()]
    seen = dict(zip(rows[0], zip(*rows[1:])))
    seen.pop('pcm')                                     # two mixers never give the same samples
    report = json.loads((work / 'report.json').read_text(encoding='utf-8'))
    return {**seen, 'changes of disk': report['drive']['changed'], 'saves': {file.name: file.read_bytes() for file in (work / 'saves').iterdir()}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('folder', type=Path)
    parser.add_argument('players', nargs='*', metavar='NAME=PLAYER')
    parser.add_argument('--a1200', action='store_true')
    parser.add_argument('--frames', type=int, default=1500)
    arguments = parser.parse_args()
    folder = arguments.folder.resolve()
    game = install(folder, arguments.a1200)
    players = {name: Path(path).resolve() for name, path in (one.split('=', 1) for one in arguments.players)}
    if not players:
        print(game)
        return 0
    with TemporaryDirectory(dir=folder) as work, ThreadPoolExecutor(len(players)) as pool:
        runs = list(pool.map(lambda name: play(players[name], game, Path(work) / name, arguments.frames), players))
    first, different = next(iter(players)), 0
    for name, run in list(zip(players, runs))[1:]:
        parts = [part for part in runs[0] if run.get(part) != runs[0][part]]
        different += bool(parts)
        print(f'{name}: {arguments.frames} frames, ' + (f'not as {first} in: {", ".join(parts)}' if parts else f'all as {first}; changes of disk {run["changes of disk"]}, files {sorted(run["saves"])}'))
    return 1 if different else 0


if __name__ == '__main__':
    raise SystemExit(main())
