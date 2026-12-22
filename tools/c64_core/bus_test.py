"""The two processors of the Commodore 64 machine together, without a ROM: authored programs for both, and wrong versions of what couples them.

Run by tools/c64_cpu_selftest.py. The benches there compare the generated code of each processor alone; this one builds the staged core itself, with programs of
our own where the KERNAL and the drive's DOS would be. The C64 moves its port of the serial bus at random times, by every kind of write, and folds each thing it
reads there into its RAM; the drive does the same on its side, from its ROM and from code it copied to its RAM, reads its timers and the bytes of a turning disk.
So one cycle too early or too late, once, changes every later frame. Every frame of a run on generated code (picture, sound, RAM, registers, and the bytes of the
whole saved state) must be that of a run on Peddle alone (tools/c64_cpu/machine_bench.cpp), and the counters must add up and say what the table knows. Then each
wrong version (WRONG) is built and must fail: the drive caught up after the port is read, a line seen one cycle early, the disk's logic left behind...

What this is: the coupling and the counting of the generated drive code against the same machine on its interpreter. Not a game, and not the hardware.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tools.c64_core.fast_loader import assemble, next_value, nops

ROOT = Path(__file__).resolve().parents[2]
LOW = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)

SEED, SUM, COUNT, SAVE = 0x02, 0x04, 0x06, 0x08
START_1541 = 0xEAA0 - 0xC000              # the core starts a 1541 there, whatever its vector says


def random_byte(tag: str) -> list:
    """A sixteen-bit shift register, one step: A is its low byte."""
    return [('LSR', 'zp', SEED + 1), ('ROR', 'zp', SEED), ('BCC', 'rel', tag), ('LDA', 'zp', SEED + 1), ('EOR', 'imm', 0xB4), ('STA', 'zp', SEED + 1), tag, ('LDA', 'zp', SEED)]


def fold(tag: str) -> list:
    """A into the running sum: every bit ever read stays in it."""
    return [('EOR', 'zp', SUM), ('ASL', 'acc'), ('BCC', 'rel', tag), ('EOR', 'imm', 0x1D), tag, ('ADC', 'zp', SUM + 1), ('STA', 'zp', SUM), ('INC', 'zp', SUM + 1)]


def pause(tag: str, mask: int) -> list:
    return [*random_byte(tag + '_r'), ('AND', 'imm', mask), ('TAX', 'imp'), tag, ('DEX', 'imp'), ('BPL', 'rel', tag)]


def seeded(value: int) -> list:
    return [('LDA', 'imm', value & 255), ('STA', 'zp', SEED), ('LDA', 'imm', value >> 8), ('STA', 'zp', SEED + 1), ('LDA', 'imm', 0), ('STA', 'zp', SUM), ('STA', 'zp', SUM + 1),
            ('STA', 'zp', COUNT)]


def kernal() -> bytes:
    """8 KiB at $E000: the C64's side. Port A of CIA 2 is the serial bus, port B the parallel cable (nothing answers there without one)."""
    port, direction, cable = 0xDD00, 0xDD02, 0xDD01
    code = ['reset', ('SEI', 'imp'), ('CLD', 'imp'), ('LDX', 'imm', 0xFF), ('TXS', 'imp'), *seeded(0x1D2B),
            ('LDA', 'imm', 0x3F), ('STA', 'abs', direction), ('LDA', 'imm', 0x1B), ('STA', 'abs', 0xD011),
            # Interrupts at a rate of their own, whose routine touches the bus too.
            ('LDA', 'imm', 0x7F), ('STA', 'abs', 0xDC0D), ('LDA', 'imm', 0x81), ('STA', 'abs', 0xDC0D), ('LDA', 'imm', 0x51), ('STA', 'abs', 0xDC04),
            ('LDA', 'imm', 0x05), ('STA', 'abs', 0xDC05), ('LDA', 'imm', 0x11), ('STA', 'abs', 0xDC0E), ('CLI', 'imp'),
            'loop', *random_byte('r1'), ('AND', 'imm', 0x38), ('ORA', 'imm', 0x07), ('STA', 'abs', port), ('LDA', 'abs', port), *fold('f1'),
            *pause('p1', 0x0F), ('LDA', 'abs', port), ('LDY', 'abs', port), ('STY', 'zp', SAVE), *fold('f2'), ('LDA', 'zp', SAVE), *fold('f3'),
            # A read-modify-write writes the port twice in a row; then the port's direction, which moves the lines as well.
            ('ASL', 'abs', port), ('LDA', 'abs', port), *fold('f4'), *random_byte('r2'), ('AND', 'imm', 0x38), ('ORA', 'imm', 0x03), ('STA', 'abs', direction),
            ('BIT', 'abs', port), ('LDA', 'abs', port), *fold('f5'), ('LDA', 'imm', 0x3F), ('STA', 'abs', direction),
            # Eight looks in a row, four cycles apart: where in them a line moves is the other side's clock.
            *[line for n in range(8) for line in (('LDA', 'abs', port), ('STA', 'zp', 0x10 + n))],
            ('LDX', 'imm', 7), 'all', ('LDA', 'zpx', 0x10), *fold('f6'), ('DEX', 'imp'), ('BPL', 'rel', 'all'),
            ('INC', 'zp', COUNT), ('LDA', 'zp', COUNT), ('STA', 'abs', cable), ('LDA', 'abs', cable), *fold('f7'), ('LDA', 'zp', SUM), ('STA', 'abs', 0xD020),
            ('LDY', 'zp', COUNT), ('STA', 'aby', 0x0400), ('LDA', 'zp', COUNT), ('BNE', 'rel', 'on'), b'\x02',              # one JAM in 256 turns
            'on', ('JMPA', 'abs', 'loop'),
            'irq', ('PHA', 'imp'), ('LDA', 'abs', 0xDC0D), ('LDA', 'abs', port), ('STA', 'abs', 0x0500), ('EOR', 'imm', 0x10), ('STA', 'abs', port), ('PLA', 'imp'), 'nmi', ('RTI', 'imp')]
    return _rom(0xE000, 0x2000, code)


def drive_ram(variant: int) -> list:
    """The code the drive runs from its RAM, at $0300. The second program is the first one moved by 16 bytes: other code at the
    same places, where a quarter of the opcodes happen to be those of the first one."""
    bus = 0x1800
    return [*nops(16 * variant), *random_byte('r1'), ('AND', 'imm', 0x1A), ('STA', 'abs', bus), ('LDA', 'abs', bus), *fold('f1'), *pause('p1', 0x07),
            ('LDA', 'abs', bus), *fold('f2'), ('LDA', 'abs', 0x1804), *fold('f3'),
            # A line that moves every eleven cycles, so that it moves in every place where a group of the drive's cycles can end.
            ('LDY', 'imm', 0x20), 'quick', ('EOR', 'imm', 0x0A), ('STA', 'abs', bus), ('DEY', 'imp'), ('BNE', 'rel', 'quick'),
            # A byte of the disk, when it comes; the SYNC line; an opcode nobody generates (LXA), the same on both sides.
            ('CLV', 'imp'), ('LDX', 'imm', 0x14), 'wait', ('BVS', 'rel', 'byte'), ('DEX', 'imp'), ('BNE', 'rel', 'wait'), 'byte', ('LDA', 'abs', 0x1C01), *fold('f4'),
            ('LDA', 'abs', 0x1C00), *fold('f5'), b'\xAB\x5A', ('RTS', 'imp')]


def dos(variant: int) -> bytes:
    """16 KiB at $C000: the drive's side. VIA 1 is the bus and the parallel cable, VIA 2 the disk."""
    bus, cable = 0x1800, 0x1801
    ram = assemble(0x0300, drive_ram(variant))
    code = ['reset', ('SEI', 'imp'), ('CLD', 'imp'), ('LDX', 'imm', 0xFF), ('TXS', 'imp'), *seeded(0x5A71),
            ('LDA', 'imm', 0x1A), ('STA', 'abs', 0x1802), ('LDA', 'imm', 0x0F), ('STA', 'abs', 0x1803), ('LDA', 'imm', 0x01), ('STA', 'abs', 0x180C),
            ('LDA', 'imm', 0x82), ('STA', 'abs', 0x180E),                                                        # an interrupt at each fall of ATN
            ('LDA', 'imm', 0x6F), ('STA', 'abs', 0x1C02), ('LDA', 'imm', 0x6C), ('STA', 'abs', 0x1C00), ('LDA', 'imm', 0x00), ('STA', 'abs', 0x1C03),
            ('LDA', 'imm', 0xEE), ('STA', 'abs', 0x1C0C), ('LDA', 'imm', 0xC0), ('STA', 'abs', 0x1C0E), ('LDA', 'imm', 0x40), ('STA', 'abs', 0x1C0B),
            ('LDA', 'imm', 0x33), ('STA', 'abs', 0x1C04), ('LDA', 'imm', 0x07), ('STA', 'abs', 0x1C05),          # and at the timer of VIA 2
            ('LDX', 'imm', 0), 'copy', ('LDA', 'abx', 'ram'), ('STA', 'abx', 0x0300), ('INX', 'imp'), ('BNE', 'rel', 'copy'), ('CLI', 'imp'),
            'loop', ('JSR', 'abs', 0x0300), *random_byte('r1'), ('AND', 'imm', 0x1A), ('STA', 'abs', bus), *pause('p1', 0x0F), ('INC', 'abs', bus), ('LDA', 'abs', bus), *fold('f1'),
            # The device number is on two pins of the port: a second drive with this ROM goes its own way.
            ('LDA', 'abs', bus), ('AND', 'imm', 0x20), ('BEQ', 'rel', 'eight'), *pause('p2', 0x1F), 'eight',
            ('INC', 'zp', COUNT), ('LDA', 'zp', COUNT), ('STA', 'abs', cable), ('LDA', 'abs', cable), *fold('f2'), ('LDA', 'zp', COUNT), ('BNE', 'rel', 'on'), b'\x02',
            'on', ('JMPA', 'abs', 'loop'),
            'irq', ('PHA', 'imp'), ('LDA', 'abs', cable), ('LDA', 'abs', 0x1C04), ('LDA', 'abs', bus), ('STA', 'zp', SAVE), ('INC', 'zp', SAVE + 1), ('PLA', 'imp'), 'nmi', ('RTI', 'imp'),
            'ram', ram + bytes(256 - len(ram))]
    rom = bytearray(_rom(0xC000, 0x4000, code))
    rom[START_1541:START_1541 + 3] = assemble(0, [('JMPA', 'abs', 0xC000)])
    return bytes(rom)


def _rom(origin: int, size: int, code: list) -> bytes:
    labels, at = {}, origin
    for n in range(len(code)):                                  # where the vectors point: the length of what stands before
        if code[n] in ('reset', 'nmi', 'irq'):
            labels[code[n]] = origin + len(assemble(origin, [line if isinstance(line, (bytes, str)) else (*line[:2], 0 if len(line) == 3 else None) for line in code[:n]]))
    body = assemble(origin, code)
    assert len(body) <= size - 6
    return body + bytes(size - 6 - len(body)) + b''.join(labels[name].to_bytes(2, 'little') for name in ('nmi', 'reset', 'irq'))


# (what is wrong, the file of the staged core, the text, what replaces it). `session` is our own session, everything else the core's.
DRIVE_INC, C64_CPP, CIA_CPP, SESSION = 'rr_native/RRDrive.inc', 'Components/C64.cpp', 'Components/CIA/CIA.cpp', 'session'
WRONG = [
    # (Only the order of the two lines is no mistake: a drive that moves a line has the port computed again. What was read before must be what is kept.)
    ('the C64 reads the port as it was before the drive caught up', CIA_CPP, 'c64.rrDriveSync();\n    PA = computePA();',
     'u8 before = computePA();\n    c64.rrDriveSync();\n    PA = before;'),
    ('the drive catches up after the C64 has written the port', CIA_CPP, 'c64.rrDriveSync();\n    CIA::pokePRA(value);', 'CIA::pokePRA(value);\n    c64.rrDriveSync();'),
    ('the drive catches up after the port has changed direction', CIA_CPP, 'c64.rrDriveSync();\n    CIA::pokeDDRA(value);', 'CIA::pokeDDRA(value);\n    c64.rrDriveSync();'),
    ('the bus sees a line of the drive one cycle early', DRIVE_INC, '/ rrSlice + 1) * rrSlice', '/ rrSlice) * rrSlice'),
    ('an update of the bus asks for a second one', DRIVE_INC, 'if (rrUpdate || rrAtEdge) return;\n    rrUpdate = true;\n    rrEdge = ', 'if (rrUpdate) return;\n    rrUpdate = true;\n    if (rrAtEdge) rrEdge += rrSlice; else rrEdge = '),
    ('the logic of the disk is not run before a cycle', DRIVE_INC, 'while (d.nextCarry < d.nextClock) carry();', ''),
    ('the logic of the disk is not run where the drive stops', DRIVE_INC, 'while (d.nextCarry < d.rrLimit) carry();', ''),
    ('a second drive does not send the first one back to Peddle', C64_CPP, ' && !drive9.connectedAndOn()', ''),
    ('a parallel cable does not send the drive back to Peddle', C64_CPP, ' && !drive8.hasParCable()', ''),
    ('an opcode left to Peddle is counted nowhere', DRIVE_INC, 'if (!rrdrive::GENERATED[op]) { d.rrInstructions++; return; }', 'if (!rrdrive::GENERATED[op]) return;'),
    ('code the table does not know counts as native', DRIVE_INC, 'if (rom) d.rrRomUnlisted++; else d.rrRamUnlisted++;', 'if (rom) d.rrRomNative++; else d.rrNativeObserved++;'),
    ('code the table knew as another program counts as native', DRIVE_INC, 'else d.rrNativeReused++;', 'else d.rrNativeObserved++;'),
    ('a state is loaded on top of cycles the drive had not run', SESSION, 'c64.rrDriveTime = 0;', ''),
]


def include_folders(core: Path) -> list[Path]:
    """Those of native/c64_machine/core/folders.cmake."""
    named = [core, *(core / name for name in ('rr_stubs', 'utlib/include', 'utlib/thirdparty', 'rvlib', 'rvlib/Images/Encoders', 'rvlib/FileSystems/CBM', 'rvlib/Images'))]
    found = {path.parent for part in ('Components', 'Infrastructure', 'Media', 'Misc', 'Peripherals', 'Ports') for path in (core / part).rglob('*.h')}
    return named + sorted(path for path in found if path.name != 'resid')


def check(work: Path, core: Path, compiler: str) -> list[str]:
    """The machine as it is, then each of its wrong versions; what failed."""
    from retrorecomp import c64_core
    library = core.parent / 'build/librr_c64_core.a'
    if core.parent.name != 'core-' + c64_core.adaptation_digest()[:12] or not library.is_file():
        return [f'the staged core ({core.parent.name}) is not the one of this version: convert any Commodore 64 game once, then run this again']
    folder = work / 'machine'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'kernal.bin').write_bytes(kernal())
    for variant in (0, 1):
        (folder / f'dos{variant}.bin').write_bytes(dos(variant))
    flags = [compiler, '-std=c++20', '-O2', '-DNDEBUG', '-D_USE_MATH_DEFINES', '-w']

    def compiled(source: Path, out: Path, first: Path) -> Path | str:
        done = subprocess.run([*flags, *[arg for path in (first, ROOT / 'native/c64_machine', *include_folders(core)) for arg in ('-I', str(path))], '-c', str(source), '-o', str(out)],
                              capture_output=True, text=True, creationflags=LOW)
        return out if done.returncode == 0 else done.stderr[-3000:]

    def bench(name: str, objects: list[Path]) -> tuple[int, str]:
        """An object that comes before the library takes the place of the same file in it."""
        exe = folder / (name + ('.exe' if os.name == 'nt' else ''))
        done = subprocess.run([compiler, *(['-static'] if os.name == 'nt' else []), *map(str, objects), str(library), '-lpthread', '-o', str(exe)], capture_output=True, text=True, creationflags=LOW)
        if done.returncode:
            return -1, 'it does not link:\n' + done.stderr[-3000:]
        ran = subprocess.run([str(exe), str(folder / 'kernal.bin'), str(folder / 'dos0.bin'), str(folder / 'dos1.bin')], capture_output=True, text=True, creationflags=LOW, timeout=1800)
        return ran.returncode, ran.stdout.strip()

    source = ROOT / 'tools/c64_cpu/machine_bench.cpp'
    base = compiled(source, folder / 'bench.o', folder)
    if isinstance(base, str):
        return [f'the bench of the machine does not build:\n{base}']
    code, output = bench('machine', [base])
    print('two processors together: ' + (output.splitlines()[-1] if output else 'no output'))
    if code:
        print(output[-3000:])
        return ['the two processors together']
    failed = []
    for number, (name, where, old, new) in enumerate(WRONG):
        text = (ROOT / 'native/c64_machine/c64_session.cpp' if where == SESSION else core / where).read_text(encoding='utf-8')
        if text.count(old) != 1:
            failed.append(f'machine control {name}: the text to change is there {text.count(old)} times')
            continue
        own = folder / f'wrong{number}'
        changed = own / ('c64_session.cpp' if where == SESSION else where)
        changed.parent.mkdir(parents=True, exist_ok=True)
        changed.write_text(text.replace(old, new), encoding='utf-8', newline='\n')
        built = compiled({SESSION: source, DRIVE_INC: core / 'Peripherals/Drive/Drive.cpp'}.get(where, changed), own / 'wrong.o', own)
        if isinstance(built, str):
            failed.append(f'machine control {name} does not build:\n{built}')
            continue
        code, output = bench(f'wrong{number}/bench', [built] if where == SESSION else [base, built])
        said = next((line for line in output.splitlines() if line.startswith('FAILED')), '')
        print(f'machine control, {name}: ' + (f'caught ({said[7:120]})' if code == 1 and said else 'NOT CAUGHT' if code == 0 else f'NO RESULT ({code}) {output[-300:]}'))
        if code != 1 or not said:
            failed.append(f'machine control {name} was not caught')
    return failed
