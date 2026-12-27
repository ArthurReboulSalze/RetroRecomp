"""Convert an authored WHDLoad install on the Amiga's core in development (RR-Chips) and compare it with vAmiga: no game, no ROM, no Kickstart.

    python -B tools/amiga_chips_selftest.py [--frames 1500] [--ntsc | --a1200] [--chips-only] [--work .build/amiga-chips-selftest]

The install is the slave of tools/amiga_rollback_selftest.py, whose blits fall on the picture here: a copper list, blits of a size that follows
the frame count, a sprite over the bitplane that leaves BPLCON2 as the machine starts with it, a sample on an audio channel, five kinds of
interrupts, resload's LoadFile and SaveFile, and CIA-A's PA0, the ROM overlay's line, turned round at each loop. `amiga_chips.trial` converts it as a player's game and plays its two routes on both machines. Exit status 0 when the
pictures, the RAM, the registers and the resload calls are the same in every frame and no instruction was interpreted. The first run builds vAmiga's
reference, ten minutes or more; the next ones take a minute. `--chips-only` builds and runs the chips' own tests
(native/amiga_chips/tests) and nothing else, in seconds. A developer check, never part of a conversion.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / 'tools'):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import amiga_rollback_selftest as authored  # noqa: E402
from tests.test_amiga_lha import level1  # noqa: E402

BLIT_IN_THE_PICTURE = authored.PLANE + 0x1000


def with_a_sprite(program: bytes) -> bytes:
    """The program, which first puts sprite 0 on every line of the picture and never writes BPLCON2: whether the sprite is in front of the bitplane is
    what the machine started with."""
    before = authored.Program(authored.PROGRAM + len(program))
    for register, value in ((0x140, 0x2C80), (0x142, 0x2D00), (0x146, 0x0F0F), (0x144, 0xFFFF), (0x1A2, 0x0F0F), (0x1A4, 0x00FF), (0x1A6, 0x0FF0)):
        before.move_w_imm_abs(value, authored.CUSTOM + register)
    before.jmp_abs(authored.PROGRAM + 2 + int.from_bytes(program[2:4]))     # where the program's own first bra.w went
    return program[:2] + (len(program) - 2).to_bytes(2) + program[4:] + before.data()


def install() -> bytes:
    """The archive of the authored install."""
    before, authored.BLIT_TO = authored.BLIT_TO, BLIT_IN_THE_PICTURE
    try:
        slave = authored.slave(with_a_sprite(authored.program()))
    finally:
        authored.BLIT_TO = before
    return level1('Authored/Authored.Slave', slave) + level1('Authored/data/score', bytes(range(64))) + b'\x00'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--frames', type=int, default=1500, help='frames of each route (1,000 at least)')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'amiga-chips-selftest')
    parser.add_argument('--ntsc', action='store_true', help='the same install on the 60 Hz machine; RR_ECS=1 gives either the ECS Denise')
    parser.add_argument('--a1200', action='store_true', help='the same install on the Amiga 1200')
    parser.add_argument('--chips-only', action='store_true', help="only the chips' own tests: no conversion, no vAmiga")
    arguments = parser.parse_args()
    if arguments.ntsc and arguments.a1200:
        parser.error('RR-Chips has no 60 Hz Amiga 1200 yet')
    from retrorecomp import amiga_chips
    if arguments.chips_only:
        return subprocess.run([amiga_chips.chips_tests(arguments.work.resolve() / 'chips')]).returncode
    arguments.work.mkdir(parents=True, exist_ok=True)
    path = arguments.work.resolve() / ('Authored_NTSC.lha' if arguments.ntsc else 'Authored.lha')
    path.write_bytes(install())
    done = amiga_chips.trial(path, title='Authored', frames=arguments.frames, system=amiga_chips.A1200 if arguments.a1200 else 'amiga')
    print(json.dumps(done['routes'], indent=1))
    passed = done['followed_the_reference'] and not any(row['interpreted_opcodes'] for row in done['routes'])
    print('Check passed' if passed else 'Check FAILED')
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
