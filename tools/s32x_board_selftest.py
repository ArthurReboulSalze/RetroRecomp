"""The Sega 32X board without a ROM: our boot, the registers, the picture, the data port, the PWM and the order of the processors, on a cartridge
written here (needs a C compiler).

    python -B tools/s32x_board_selftest.py
    python -B tools/s32x_board_selftest.py --defects       mistakes put back on a copy, one at a time: the checks must see each

The answers are those of the sources the board follows (licenses/s32x-machine.md). They show that the board does what was meant; a comparison with another
implementation and real games are elsewhere (docs/SEGA_32X.md).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import s32x_board, sh2_core  # noqa: E402
from retrorecomp.core import run, toolchain  # noqa: E402
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args  # noqa: E402

IMAGE, LENGTH = 0x10000, 0x1000         # where the cartridge holds its SH-2 program, and how long it is
PROGRAMS = (0x0600_0400, 0x0600_0800)   # the entries
HANDLERS = (0x0600_0C00, 0x0600_0E00)


def handler(clear: int, counter: int) -> list:
    """Counts in SDRAM, takes the request away, returns."""
    return [0x2F06, 0x2F16, ('lit', 1, counter), 0x6012, 0x7001, 0x2102, ('lit', 1, clear), 0xE000, 0x2101, 0x6011, 0x61F6, 0x60F6, 0x002B, 0x0009]


def program(cpu: int) -> list:
    """Every interrupt of the adapter on, then SLEEP; when the last port is written, the two CPUs answer each other through two others: each
    mixes what it reads, the picture's status too, into R3, and waits by it, so that another order of the accesses shows. Both also take and give back one word of SDRAM
    without asking: who wins it is the order of memory. And each takes a lock to add to a count they share."""
    mine, other = (5, 6) if cpu == 0 else (6, 5)
    return [('lit', 0, 0x20004000), 0xE10F, 0x2011,                             # MOV.W R1,@R0: the mask
            0xE100, 0x411E, 0x410E,                                             # GBR = 0 ; SR = 0
            ('lit', 8, s32x_board.PORTS),
            'sleep', 0x001B, 0x8587, 0x2008, ('bt', 'sleep'),                   # MOV.W @(14,R8),R0
            ('lit', 9, 0x2000410A), ('lit', 10, 0x26025000), ('lit', 11, 0x26025010), 0xEC00, 0xE301 + 0x24 * cpu,                        # not the same start, nor the same pace: in step, no order would show
            'talk', 0x8580 | other, 0x230A, 0x4304, 0x7001, 0x8180 | mine,      # MOV.W @(port,R8),R0 ; XOR R0,R3 ; ROTL R3 ; ADD #1,R0 ; MOV.W R0,@(port,R8)
            0x61A2, 0x331C, 0x2A32,                                             # MOV.L @R10,R1 ; ADD R1,R3 ; MOV.L R3,@R10
            'lock', 0x4B1B, ('bf', 'lock'), 0x51B1, 0x7101, 0x1B11, 0x7C01, 0xE000, 0x2B00,     # TAS.B @R11 ; the count they share at 4(R11), and its own in R12 ; let go
            0x6191, 0x331C, 0x6033, 0xC907 + 6 * cpu, 0x7001, 0x6203,                     # MOV.W @R9,R1 ; ADD R1,R3 ; R2 = (R3 & 7 or 13) + 1
            'rest', 0x4210, ('bf', 'rest'), ('bra', 'talk'), 0x0009]


def cartridge() -> bytes:
    """512 KiB: the headers, a vector table and a program for each CPU, the rest counted bytes."""
    rom = bytearray((i * 7 + (i >> 8)) & 0xFF for i in range(0x80000))
    rom[0x100:0x110] = b'SEGA 32X        '
    rom[0x18E:0x190] = b'\x12\x34'                                          # not the sum: the start gives the one it finds
    rom[0x1A4:0x1A8] = (0x7FFFF).to_bytes(4, 'big')
    rom[0x3C0:0x3D0] = b'MARS CHECK MODE '
    fields = (0, IMAGE, 0, LENGTH, *PROGRAMS, 0x06000000, 0x06000200)
    for index, value in enumerate(fields):
        rom[0x3D0 + 4 * index:0x3D4 + 4 * index] = value.to_bytes(4, 'big')
    image = bytearray(LENGTH)
    for cpu in range(2):
        levels = {70: (0, 0x16), 69: (1, 0x18), 68: (2, 0x1A), 67: (3, 0x1C)}
        table = [PROGRAMS[cpu], 0x0603F000 - 0x1000 * cpu] + [PROGRAMS[cpu]] * 126
        at = HANDLERS[cpu]
        for vector, (which, register) in levels.items():
            code = s32x_board._assemble(at, handler(0x20004000 + register, 0x26020000 + 0x100 * cpu + 4 * which))
            image[at & 0xFFFF:(at & 0xFFFF) + len(code)] = code
            table[vector] = at
            at += len(code) + 3 & ~3
        for index, value in enumerate(table[:128]):
            image[0x200 * cpu + 4 * index:0x200 * cpu + 4 * index + 4] = value.to_bytes(4, 'big')
        code = s32x_board._assemble(PROGRAMS[cpu], program(cpu))
        image[PROGRAMS[cpu] & 0xFFFF:(PROGRAMS[cpu] & 0xFFFF) + len(code)] = code
    rom[IMAGE:IMAGE + LENGTH] = image
    return bytes(rom)


def run_checks(project: Path, board: Path | None = None) -> tuple[int, list[str]]:
    """Builds and runs the checks: how many answers, and the wrong ones. `board`: a copy of native/s32x_machine, with one of native/sh2_chain beside it."""
    board = board or ROOT / 'native/s32x_machine'
    chain = board.parent / 'sh2_chain'
    sh2_core.stage(project / 'core')
    for name, data in (('rom.bin', cartridge()), ('master.bin', s32x_board.master(cartridge())), ('slave.bin', s32x_board.slave()), ('vectors.bin', s32x_board.vectors())):
        (project / name).write_bytes(data)
    sources = [chain / 'sh2_runtime.c', chain / 'sh2_onchip.c', board / 's32x_board.c', board / 's32x_board_checks.c',
               *sorted((project / 'core/src').glob('*.c'))]
    (project / 'CMakeLists.txt').write_text('\n'.join((
        'cmake_minimum_required(VERSION 3.20)', 'project(S32xBoardChecks C)', 'set(CMAKE_C_STANDARD 11)',
        'add_executable(board ' + ' '.join(f'"{source.as_posix()}"' for source in sources) + ')',
        f'target_include_directories(board PRIVATE core/include core/src "{chain.as_posix()}" "{board.as_posix()}")')) + '\n',
        encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, '-DCMAKE_BUILD_TYPE=Release', *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=900)
    try:
        result = subprocess.run([str(build_executable(project / 'build', 'board')), str(project)], capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 0, ['the checks never ended']
    text = result.stdout.splitlines()
    if not text or not text[-1].startswith('32X board: '):
        return 0, [*text, f'the checks stopped with code {result.returncode}']
    return int(text[-1].split()[2]), text[:-1]


# (what, the text of s32x_board.c, the text with the mistake)
DEFECTS = (
    ('the accesses of the two SH-2 are not ordered', '    if (!held && !sh2c_in_order(c) && !order(c, write, a)) return SH2_BUS_WAIT;\n', ''),
    ('TAS.B lets the other in between its read and its write', 'c->shared && !(write && c->locked) && c->wpage', 'c->shared && c->wpage'),
    ('memory is not ordered, only the registers', 'c->shared = !RR_S32X_TURNS;', 'c->shared = 0;'),
    ('an access does not wait for the events before it', 'if (!held && ((b->events && b->event[0].time <= now) || b->pwm_next <= now)) return SH2_BUS_WAIT;', ''),
    ('an access past the end of its run is made when the other SH-2 is ahead', '    if (sh2c_late(c)) return false; ', '    '),
    ('a turn in which the CPU stood still gives its length to the next ones', 'c->core.state.cycles = to; ++c->idle.other;', 'c->core.state.cycles = to;'),
    ('a turn that changed MACL is taken for a wait', ' && !memcmp(w->rest, &s->pr, sizeof w->rest)', ''),
    ('the data port asks once a block', 'if (channel) sh2c_dreq(c, 1, false); else dreq_lines(c->board);', 'if (channel) sh2c_dreq(c, 1, false);'),
    ('the swap does not wait for the blanking', 'if (b->vblank || !(b->mode_now & 3)) b->fs = b->fs_asked;', 'b->fs = b->fs_asked;'),
    ('the frame buffer is refused while a swap waits', 'if (b->fm != (who < 2)) { ++b->fb_refused; if (!write)', 'if (b->fm != (who < 2) || swap_waits(b)) { ++b->fb_refused; if (!write)'),
    ('a surplus word is counted as a loss', '++b->fifo_surplus; return;', '++b->fifo_lost; return;'),
    ('a zero byte is written', 'if (byte) p[i] = byte;', 'p[i] = byte;'),
    ('a state keeps where the old board was', ' X(core.bus) X(core.user)', ''),
    ('a state forgets the ports', '    const bool native = b->native, jump = b->jump;\n    memcpy(live, b->cpu, sizeof live);\n    memcpy(b, in, sizeof *b);\n',
     '    const bool native = b->native, jump = b->jump;\n    memcpy(live, b->cpu, sizeof live);\n    uint16_t ports[8];\n    memcpy(ports, b->comm, 16);\n    memcpy(b, in, sizeof *b);\n    memcpy(b->comm, ports, 16);\n'),
    ('a PWM request does not end with its unit', 'if (channel) sh2c_dreq(c, 1, false); else', 'if (!channel)'),
)


def check_defects(folder: Path) -> list[str]:
    """The mistakes the checks did not see."""
    missed, files = [], ('s32x_machine/s32x_board.c', 'sh2_chain/sh2_runtime.c')
    for index, (what, good, bad) in enumerate(DEFECTS):
        found = [(name, text) for name in files if (text := (ROOT / 'native' / name).read_text(encoding='utf-8')).count(good)]
        if len(found) != 1 or found[0][1].count(good) != 1:
            raise SystemExit(f'the text of « {what} » is found in {len(found)} files')
        board = folder / f'defect{index}'
        for part in ('s32x_machine', 'sh2_chain'):
            shutil.copytree(ROOT / 'native' / part, board / 'native' / part)
        (board / 'native' / found[0][0]).write_text(found[0][1].replace(good, bad), encoding='utf-8', newline='\n')
        _, wrong = run_checks(board, board / 'native/s32x_machine')
        print(f'  {what}: {len(wrong)} wrong answer(s)', flush=True)
        if not wrong:
            missed.append(what)
    return missed


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        if '--defects' in sys.argv[1:]:
            missed = check_defects(Path(folder))
            print(f'{len(DEFECTS) - len(missed)} of {len(DEFECTS)} defects seen' + (f'; NOT SEEN: {missed}' if missed else ''))
            return 1 if missed else 0
        answers, wrong = run_checks(Path(folder))
    print(f'32X board: {answers} answers, {len(wrong)} wrong')
    for line in wrong:
        print(' ', line)
    return 1 if wrong or not answers else 0


if __name__ == '__main__':
    raise SystemExit(main())
