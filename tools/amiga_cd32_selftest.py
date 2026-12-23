"""The whole conversion of an Amiga CD32 disc without a ROM: an authored program in place of the console's, and an authored disc.

    python -B tools/amiga_cd32_selftest.py [--work FOLDER]

The program changes the background colour, reads the pad's port and plays a sample, in chip RAM. What is checked is the conversion's own: the native build and the
interpreted one agree on every frame, the delivered file holds its disc, quick states and saves survive a fresh process, damaged ones are refused. It needs a
compiler and builds vAmiga's Core the first time (about ten minutes). Nothing is written outside `--work` and .build/cd32.
"""
import argparse
import json
import struct
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PROGRAM_AT = 0x40000
PROGRAM = bytes.fromhex('5240'            # again: addq.w #1,d0
                        '33c000dff180'    #        move.w d0,COLOR00
                        '123900bfe001'    #        move.b CIAAPRA,d1
                        '33c100050000'    #        move.w d1,$50000
                        '60ea4e71')       #        bra again


def console() -> bytes:
    """512 KiB at $F80000: the overlay off, the program copied to chip RAM, a sound started, the program."""
    def long(value: int, address: int) -> bytes:
        return struct.pack('>HII', 0x23FC, value, address)

    def word(value: int, address: int) -> bytes:
        return struct.pack('>HHI', 0x33FC, value, address)
    code = struct.pack('>HHIHHI', 0x13FC, 3, 0xBFE201, 0x13FC, 2, 0xBFE001)
    for at in range(0, len(PROGRAM), 4):
        code += long(int.from_bytes(PROGRAM[at:at + 4], 'big'), PROGRAM_AT + at)
    code += long(PROGRAM_AT, 0xDFF0A0) + word(12, 0xDFF0A4) + word(200, 0xDFF0A6) + word(64, 0xDFF0A8) + word(0x8201, 0xDFF096)
    code += struct.pack('>HI', 0x4EF9, PROGRAM_AT)
    return (struct.pack('>IIQ', 0x100000, 0xF80010, 0) + code).ljust(512 * 1024, b'\0')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'amiga-cd32-selftest')
    args = parser.parse_args()
    from retrorecomp import amiga_cd32_conversion, amiga_cd32_rom
    from tests.test_amiga_cd32_disc import user_sectors
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    disc = work / 'Authored.iso'
    disc.write_bytes(b''.join(user_sectors()).ljust(2048 * 400, b'\0'))
    roms = amiga_cd32_rom.Roms(console(), bytes(512 * 1024))
    with mock.patch.object(amiga_cd32_rom, 'find', lambda paths: roms), mock.patch.object(amiga_cd32_conversion, 'PLAY_FRAMES', 1500):
        game = amiga_cd32_conversion.convert(disc, output=work / 'report', use_cover=False, online_cover=False, frames=1500)
    report = json.loads((work / 'report/conversion-report.json').read_text(encoding='utf-8'))
    for row in report['final_checks']:
        print(f"{row['name']}: {row['native_entries']} native and {row['interpreted_opcodes']} interpreted instructions, {row['liveness']}")
        if row['interpreted_opcodes'] or not row['liveness']['audible_frames'] or row['liveness']['distinct_pictures'] < 100:
            print('The authored program did not run natively, seen and heard.', file=sys.stderr)
            return 1
    print(f'{game}: every check passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
