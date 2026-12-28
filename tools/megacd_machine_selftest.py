"""The Mega-CD machine on authored programs (no console BIOS, no disc of a game): what used to stop the pinned engine is now a behaviour, and what must stop still does.

    python -B tools/megacd_machine_selftest.py [--engine CHECKOUT] [--work FOLDER]

It needs a compiler and the pinned engine (fetched when absent). A main program starts the CD unit's 68000 on a program of its own through the window on its
memory; both touch registers nothing answers, then read a word at an odd address. The same program is then compiled to native steps and must run the same.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import disc_pack, megacd_build, megacd_disc, megacd_engine  # noqa: E402
from retrorecomp.core import run_process  # noqa: E402

BIOS_BYTES = 0x20000


def w(address: int, value: int) -> list[int]:                # move.w #value,(address).L
    return [0x33fc, value, address >> 16, address & 0xffff]


def b(address: int, value: int) -> list[int]:                # move.b #value,(address).L
    return [0x13fc, value, address >> 16, address & 0xffff]


def longs(address: int, words: list[int]) -> list[int]:      # move.l #...,(address).L, one after the other
    words = words + [0] * (len(words) % 2)
    code = []
    for n in range(0, len(words), 2):
        at = address + 2 * n
        code += [0x23fc, words[n], words[n + 1], at >> 16, at & 0xffff]
    return code


def read(address: int) -> list[int]:                         # move.w (address).L,d0
    return [0x3039, address >> 16, address & 0xffff]


def store(address: int) -> list[int]:                        # move.w d0,(address).L
    return [0x33c0, address >> 16, address & 0xffff]


LOOP = [0x60fe]                                              # bra.s to itself


def image(parts: dict[int, list[int]], size: int) -> bytes:
    data = bytearray(size)
    for at, words in parts.items():
        data[at:at + 2 * len(words)] = struct.pack(f'>{len(words)}H', *words)
    return bytes(data)


def tas_kept(address: int, register: int) -> list[int]:
    """TAS on a byte that holds $01, then one access nothing answers when bit 7 was written."""
    at = [address >> 16 & 0xffff, address & 0xffff]
    return [*b(address, 0x01), 0x4af9, *at, 0x0839, 0x0007, *at, 0x6706, *read(register)]


# The console's 68000 loses the write of TAS (nothing at $FF0020, and one access of the CD port, not two); the CD unit's keeps it (SUB_PROGRAM).
MAIN_TAS = [*tas_kept(0xff0020, 0xa12040), 0x4af9, 0x00a1, 0x2040]
SUB_PROGRAM = [
    *tas_kept(0x007100, 0xff80f0),
    *w(0x0ff8002, 0x001c), *w(0x080000, 0x1111),             # 1M mode with the forbidden priority, then a write through the dot window
    *read(0xff80f0), *store(0x0f0000),                       # a register and an address nothing answers
    *b(0xff8037, 4), *w(0xff8042, 0x0e00), *w(0xff8044, 0), *w(0xff8046, 0), *w(0xff8048, 0), *w(0xff804a, 0x0001),     # drive command 14
    *read(0x007001), *LOOP]                                  # a word at an odd address: vector 3
SUB_HANDLER = [*b(0xff800f, 0x5a), *LOOP]


# The Z80: interrupt mode 1, a counter that runs at 1000, and one at 1001 that the vertical interrupt moves.
SOUND = {0x00: '3100 20ed56fb21001034 18fd', 0x38: 'f53a01103c320110f1fbc9'}


def sound_program() -> list[int]:
    code = [*w(0xa11100, 0x0100), *w(0xa11200, 0x0100)]          # the bus taken, the reset released
    for at, text in SOUND.items():
        for n, value in enumerate(bytes.fromhex(text.replace(' ', ''))):
            code += b(0xa00000 + at + n, value)
    return [*code, *w(0xa11200, 0x0000), *w(0xa11200, 0x0100), *w(0xa11100, 0x0000)]


# A six-button pad on port 1: TH goes up and down three times, up once more, and the pad then gives Mode, X, Y, Z. With X held, one more access nothing answers.
PAD = [*b(0xa10009, 0x40), *[word for _ in range(3) for word in (*b(0xa10003, 0x40), *b(0xa10003, 0x00))], *b(0xa10003, 0x40),
       0x1039, 0x00a1, 0x0003, 0x0800, 0x0002, 0x6606, *read(0xa12040)]


# Timer A of the YM2612 every 32 of its ticks (32,256 master clocks), polled; each overflow reads a register nothing answers, which the probe counts.
TIMER = [*w(0xa11100, 0x0100), *w(0xa11200, 0x0100), *[word for register, value in ((0x24, 248), (0x25, 0), (0x27, 0x15)) for word in (*b(0xa04000, register), *b(0xa04001, value))],
         0x1039, 0x00a0, 0x4000, 0x0800, 0x0000, 0x67f4, *b(0xa04000, 0x27), *b(0xa04001, 0x15), *read(0xa12040), 0x60dc]


# Mad Dog McCree's wait: the H counter between $76 and $8F, then a register nothing answers, then the counter below $40, for ever. One access a line.
BEAM = [0x3039, 0x00c0, 0x0008, 0x0240, 0x00ff, 0x0c40, 0x0076, 0x6df0, 0x0c40, 0x0090, 0x6cea, *read(0xa12040),
        0x3039, 0x00c0, 0x0008, 0x0240, 0x00ff, 0x0c40, 0x0040, 0x6cf0, 0x60d2]


# The Z80's bus asked for while the Z80 is held in reset: not granted (bit 8 of $A11100 stays 1). Once the reset is released it is, and an access nothing answers says so.
GRANTED = [0x3039, 0x00a1, 0x1100, 0x0800, 0x0008, 0x6606, *read(0xa12040)]
BUS_IN_RESET = [*w(0xa11200, 0x0000), *w(0xa11100, 0x0100), *GRANTED]
BUS_RUNNING = [*BUS_IN_RESET, *w(0xa11200, 0x0100), *GRANTED]


def from_counter(top: int) -> list[int]:
    """A routine at $FF8100 that takes three addresses from the program counter (LEA, LEA with an index, the return address of BSR), each followed by an access
    nothing answers when its upper byte is not `top`'s: a program called at $FFFF8100 sees $FFFF there, called at $00FF8100 it sees $00FF."""
    at, code = 0x8100, [0x7200]                              # moveq #0,d1
    for words, compare, address in (([0x41fa, 0x0000], 0xb1fc, 2), ([0x43fb, 0x1000], 0xb3fc, 2), ([0x6100, 0x0002, 0x245f], 0xb5fc, 4)):
        code += [*words, compare, top, at + 2 * len(code) + address, 0x6706, *read(0xa12040)]
    return longs(0xff8100, [*code, 0x4e75])


HIGH_CALL, LOW_CALL = [0x4eb8, 0x8100], [0x4eb9, 0x00ff, 0x8100]    # jsr ($FFFF8100).w; jsr ($00FF8100).l
# An instruction whose second word is past the last address (ORI.B at $FFFFFE takes the word at 0), then an illegal one at 0: vector 4.
LAST_ADDRESS = [*w(0xfffffe, 0x0000), 0x4ef8, 0xfffe]


def bios(ending: list[int]) -> bytes:
    main = [*w(0xa12000, 0x0002),                            # the CD unit's 68000 off the bus: its program RAM is seen through the window
            *longs(0x020000, [0, 0x7000, 0, 0x0100, 0, 0x0180, 0, 0x0180]),
            *longs(0x020100, SUB_PROGRAM), *longs(0x020180, SUB_HANDLER), *w(0xa12000, 0x0001),
            *sound_program(),
            *read(0xa12040), *store(0xa12042),               # two accesses of the CD port that nothing answers
            *ending]
    vectors = [0, 0x1000] * 64
    for number, value in ((0, 0xfffff0), (1, 0x200), (2, 0x1000), (3, 0x1000)):
        vectors[2 * number:2 * number + 2] = [value >> 16, value & 0xffff]
    return image({0: vectors, 0x200: main, 0x1000: [*w(0xff0010, 0x1234), *LOOP]}, BIOS_BYTES)


def disc(work: Path) -> Path:
    """The pack of an authored disc: 30 sectors of data as 2,048 bytes, then 30 of CD audio after a pregap the dump leaves out."""
    boot = b'SEGADISCSYSTEM  '.ljust(2048, b'\0')
    (work / 'data.iso').write_bytes(boot + bytes(range(256)) * 8 * 29)
    (work / 'audio.bin').write_bytes(bytes(range(1, 148)) * 16 * 30)
    sheet = work / 'disc.cue'
    sheet.write_text('FILE "data.iso" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\nFILE "audio.bin" BINARY\n  TRACK 02 AUDIO\n'
                     '    PREGAP 00:02:00\n    INDEX 01 00:00:00\n', encoding='ascii')
    pack = work / 'disc.pack'
    disc_pack.write([megacd_disc.open_disc(sheet)], pack, compress=True)
    return pack


# Every clock of a 60 Hz machine begun at N times 59,736 seconds: there a line of the Mega Drive, a frame and a clock of the CD unit fall together, so the same
# program must give the same frames as from zero, whatever turns over on the way. The times are told to the hash less that origin.
CLOCKS, LINES = 'rr_origin() * 746700000000u', 'rr_origin() * 937840790u'
LATE = (
    ('engine/runner/cd/machine.c', '#include "machine.h"\n',
     '#include <stdlib.h>\nunsigned long long rr_origin(void){const char *t=getenv("RR_MEGACD_ORIGIN");return t?strtoull(t,0,10):0;}\n#include "machine.h"\n'),
    ('engine/runner/cd/machine.c', 'video_observer=NULL;video_user=NULL;observing_video=0;current=m;return 1;',
     f'uint64_t at={CLOCKS};m->line={LINES};'
     'm->devices.sub_cycles+=at;m->devices.stopwatch_origin+=at;m->devices.timer_origin+=at;m->devices.peripheral_ready+=at;m->devices.drive.cycles+=at;'
     'm->devices.cdda.clock_now+=at;m->devices.cdda.epoch_origin+=at;m->coordinator.device_time+=at;m->coordinator.time[0]+=at;m->coordinator.time[1]+=at;m->z80.time+=at;'
     'video_observer=NULL;video_user=NULL;observing_video=0;current=m;return 1;'),
    ('engine/runner/cd/machine.c', '        if(m->line) {\n', f'        if(m->line!={LINES}) {{\n'),
    ('engine/runner/cd/machine.c', 'if(!line&&m->line)', f'if(!line&&m->line!={LINES})'),
    ('megacd_machine.c', 'static void on_pcm(', 'unsigned long long rr_origin(void);\nstatic void on_pcm('),
    ('megacd_machine.c', 'mix64(sound_hash, clock)', f'mix64(sound_hash, clock - {CLOCKS})'),
    ('megacd_machine.c', 'mix64(h, machine.coordinator.time[n])', f'mix64(h, machine.coordinator.time[n] - {CLOCKS})'))


def late_machine(engine: Path, project: Path, geolith: Path | None) -> Path:
    """The interpreting machine of a 60 Hz console whose clocks begin where RR_MEGACD_ORIGIN says."""
    megacd_build.stage(engine, project, 'ntsc', geolith=geolith)
    for name, old, new in LATE:
        text = (project / name).read_text(encoding='utf-8')
        if old not in text:
            raise SystemExit(f'the place where the clocks begin moved: {name}, {old!r}')
        (project / name).write_text(text.replace(old, new), encoding='utf-8', newline='\n')
    return megacd_build.build(project, ('megacd_probe',))[0]


def probe(exe: Path, work: Path, data: bytes, *more: str) -> tuple[int, dict, str]:
    path = work / 'authored.bin'
    path.write_bytes(data)
    trace = work / 'trace.txt'
    done = run_process([str(exe), '--bios', str(path), '--zone', 'us', '--frames', '20', '--trace', str(trace), *more], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       encoding='utf-8', errors='replace', timeout=120, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
    if not done.stdout.strip():
        raise SystemExit(f'the probe said nothing: {done.stderr}')
    return done.returncode, json.loads(done.stdout), trace.read_text(encoding='ascii')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--geolith', type=Path)
    parser.add_argument('--work', type=Path)
    options = parser.parse_args()
    failures = []

    def check(what: str, found, wanted) -> None:
        print(('ok   ' if found == wanted else 'FAIL ') + what + ('' if found == wanted else f': {found!r}, not {wanted!r}'))
        if found != wanted:
            failures.append(what)

    engine = options.engine or megacd_engine.checkout()
    with tempfile.TemporaryDirectory() as folder:
        work = options.work or Path(folder)
        work.mkdir(parents=True, exist_ok=True)
        reference, generator = megacd_build.reference(engine, work / 'reference', 'ntsc', geolith=options.geolith)
        observed = work / 'observed.bin'
        program = bios([*MAIN_TAS, *from_counter(0xffff), *HIGH_CALL, *read(0xff0001), *LOOP])
        pack = ('--disc', str(disc(work)))
        code, report, trace = probe(reference, work, program, *pack, '--observe', str(observed), '--observe-z80', str(work / 'z80.json'))
        check('the program runs to its end', (code, report['frames'], report['fault']), (0, 20, ''))
        check('accesses nothing answers are counted, per processor; TAS writes on the CD unit\'s 68000 only', report['open_bus'], [3, 3])
        check('a word at an odd address takes vector 3, once each', report['address_errors'], [1, 1])
        check('an unknown drive command is an answer, and is noted', report['unknown_command'], 14)
        check('everything was interpreted', (report['native'], report['interpreted'][2] > 10000), ([0, 0, 0], True))
        sound = json.loads((work / 'z80.json').read_text(encoding='ascii'))
        places = {row['address'] for row in sound['ram']}
        check('the Z80 ran its loop and its interrupt handler', (0x0a in places, 0x38 in places, sound['truncated']), (True, True, 0))
        native, counted = megacd_build.native(engine, work / 'native', 'ntsc', generator, observed, megacd_build.merge_z80([sound]), geolith=options.geolith)
        code, fast, same = probe(native, work, program, *pack)
        check('the native steps run the same machine', (code, fast['hash'], same == trace), (0, report['hash'], True))
        check('and nothing is interpreted, the Z80 included', fast['interpreted'], [0, 0, 0])
        check('every observed instruction became a step', counted['interpreter'], 0)
        code, again, twice = probe(native, work, program, *pack, '--rewind', '8')
        rows = [row.split() for row in twice.splitlines()]
        check('a state taken, ten frames, the state back: the same ten frames again',
              (code, again['hash'], [row[0] for row in rows[8:18]], rows[8:18] == rows[18:28]), (0, report['hash'], [str(n) for n in range(8, 18)], True))
        script = work / 'pads.txt'
        script.write_text('0 100 0\n', encoding='ascii')
        for pads, wanted in (('6', 3), ('3', 2)):
            _code, pad, _trace = probe(reference, work, bios([*PAD, *LOOP]), '--input', str(script), '--pads', pads)
            check(f'X held on a {pads}-button pad is ' + ('read' if pads == '6' else 'not there (positive control)'), pad['open_bus'][0], wanted)
        for what, ending, wanted in (('an address taken from the program counter has its upper byte', [*from_counter(0xffff), *HIGH_CALL], 2),
                                     ('and only that of the address it was called at (positive control)', [*from_counter(0xffff), *LOW_CALL], 5),
                                     ("the Z80's bus is not granted while the Z80 is held in reset", BUS_IN_RESET, 2),
                                     ('and is once it runs (positive control)', BUS_RUNNING, 3)):
            _code, seen, _trace = probe(reference, work, bios([*ending, *LOOP]))
            check(what, seen['open_bus'][0], wanted)
        wrapped = bios(LAST_ADDRESS)
        _code, report, trace = probe(reference, work, wrapped, '--observe', str(observed))
        edge, counted = megacd_build.native(engine, work / 'edge', 'ntsc', generator, observed, megacd_build.merge_z80([sound]), geolith=options.geolith)
        code, fast, same = probe(edge, work, wrapped)
        check('an instruction past the last address stays with the interpreter (like the illegal one after it), and the native machine still starts',
              (code, fast['hash'], same == trace, counted['interpreter'], fast['interpreted'][0]), (0, report['hash'], True, 2, 2))
        late, frames, timer = late_machine(engine, work / 'late', options.geolith), ('--frames', '1200'), bios(TIMER)
        _code, zero, begun = probe(reference, work, timer, *pack, *frames)
        for origin, what in (('0', 'from zero, the copy is the same machine'), ('1', "the master clock's 32 bits turn over at frame 1,032"), ('1885', "the CD unit's 32 bits turn over at frame 11")):
            os.environ['RR_MEGACD_ORIGIN'] = origin
            code, then, rows = probe(late, work, timer, *pack, *frames)
            check(f'the same frames whenever the clocks begin: {what}', (code, then['hash'], rows == begun), (0, zero['hash'], True))
        del os.environ['RR_MEGACD_ORIGIN']
        pal, _generator = megacd_build.reference(engine, work / 'pal', 'pal', geolith=options.geolith)
        for exe, zone, lines in ((reference, 'us', 262), (pal, 'eu', 313)):
            _code, timed, _trace = probe(exe, work, timer, '--zone', zone, '--frames', '100')
            wanted = 100 * lines * 3420 / 32256
            check(f'timer A of the YM2612 keeps its pace, {lines} lines a frame', abs(timed['open_bus'][0] - 2 - wanted) < wanted / 200, True)
        for exe, zone, lines in ((reference, 'us', 262), (pal, 'eu', 313)):
            _code, seen, _trace = probe(exe, work, bios(BEAM), '--zone', zone, '--frames', '100')
            check(f'the H counter passes once a line, {lines} lines a frame', abs(seen['open_bus'][0] - 2 - 100 * lines) < lines, True)
        changed = bios([*read(0xff0001), 0x4e71, *LOOP]).replace(struct.pack('>H', 0x1234), struct.pack('>H', 0x4321))
        code, other, _trace = probe(native, work, changed)
        check('changed code falls to the interpreter, counted (positive control)', (code, other['interpreted'][0] > 0), (0, True))
        code, stopped, _trace = probe(reference, work, bios([0x4ef9, 0x0005, 0x0000]))
        check('a program that runs out of the memory still stops, with its reason', (code, 'outside the memory' in stopped['fault']), (3, True))
    print(f'{len(failures)} failure(s)')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
