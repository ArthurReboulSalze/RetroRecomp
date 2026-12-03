"""The joined 32X without a ROM: a cartridge written here, its 68000 program at the cartridge's start and then in the adapter's window, its two SH-2 programs, built
like a game and run without a window (needs the pinned Mega Drive engine, its compiler, SDL and a C compiler).

    python -B tools/s32x_join_selftest.py --engine <segagenesisrecomp> --compiler <GenesisRecomp> --sdl <install folder> [--defects]

What it shows: our boot starts the three programs, the 68000 runs from the cartridge and from the window, the three processors talk through the ports, the
SH-2 clock is 3/7 of the master's, each point of the picture is the one the program drew; and a machine that interprets everything and one that runs native
code give the same frames, sound and memories. `--defects` puts mistakes back on the staged files and must see each. It does not show what a real 32X does.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import s32x_board, s32x_build, s32x_patch, s32x_sh2  # noqa: E402
from retrorecomp.cartridge16 import Cartridge16  # noqa: E402
from retrorecomp.core import run, toolchain  # noqa: E402
from retrorecomp.megadrive_runtime import timing_vdp  # noqa: E402
from retrorecomp.platforms import build_executable, cmake_target_args  # noqa: E402

FRAMES = 60
IMAGE, LENGTH = 0x10000, 0x1000         # where the cartridge holds its SH-2 program, and how long it is
PROGRAMS = (0x0600_0400, 0x0600_0800)
WINDOW = 0x420                          # the 68000's second program: run at $880420
ROUNDS = 0x1800


def _words(*values: int) -> bytes:
    return b''.join(value.to_bytes(2, 'big') for value in values)


def main_programs() -> tuple[bytes, bytes]:
    """The 68000's: the adapter on and the jump to its window; then the two answers of the boot, and a talk with both SH-2 through the ports."""
    first = _words(0x46FC, 0x2700,                                      # MOVE #$2700,SR
                   0x4BF9, 0x00A1, 0x5100,                              # LEA $A15100,A5
                   0x0CB9, 0x4D41, 0x5253, 0x00A1, 0x30EC, 0x66FE,      # CMPI.L #'MARS',$A130EC ; BNE here
                   0x1B7C, 0x0001, 0x0001,                              # MOVE.B #1,1(A5)
                   0x4EF9, 0x0088, WINDOW)                              # JMP $880420
    second = _words(0x1B7C, 0x0003, 0x0001,                             # MOVE.B #3,1(A5): the SH-2 leave their reset
                    0x0CAD, 0x4D5F, 0x4F4B, 0x0020, 0x66F6,             # CMPI.L #'M_OK',$20(A5) ; BNE
                    0x0CAD, 0x535F, 0x4F4B, 0x0024, 0x66F6,             # CMPI.L #'S_OK',$24(A5) ; BNE
                    0x4EB9, 0x0000, 0x00C0,                             # JSR $C0: the adapter's own code
                    0x426D, 0x002C, 0x42AD, 0x0020,                     # CLR.W $2C(A5) ; CLR.L $20(A5): go
                    0x7000, 0x7200,                                     # MOVEQ #0,D0 ; MOVEQ #0,D1
                    0x5240, 0x3B40, 0x0028,                             # ADDQ.W #1,D0 ; MOVE.W D0,$28(A5)
                    0xD26D, 0x002A, 0x342D, 0x002E, 0xB541, 0xE359,     # ADD.W $2A(A5),D1 ; MOVE.W $2E(A5),D2 ; EOR.W D2,D1 ; ROL.W #1,D1
                    0x0C40, ROUNDS, 0x66E8,                             # CMPI.W #ROUNDS,D0 ; BNE
                    0x3B41, 0x002C, 0x60FE, 0x4E75)                             # MOVE.W D1,$2C(A5) ; BRA here
    return first, second


def sub_program(cpu: int) -> list:
    """Waits for the 68000's go. The master first gives the picture: the packed mode, every line at word $100, its points $01 to $FF in turn, a palette; then each
    mixes the 68000's port and the picture's status and writes its own port."""
    lines = [('lit', 8, s32x_board.PORTS), 'wait', 0x6082, 0x2008, ('bf', 'wait')]                      # MOV.L @R8,R0 ; TST R0,R0
    if cpu == 0:
        lines += [('lit', 1, 0x20004000), 0xE080, 0x2100,                                             # MOV.B R0,@R1: the video side is the SH-2's
                  ('lit', 2, 0x24000000), ('lit', 0, 0x0100), 0xE370, 0x4308, 0x4300,                 # R3 = $70 << 2 << 1 = 896: the table and more
                  'lines', 0x2201, 0x4310, 0x7202, ('bf', 'lines'),                                   # MOV.W R0,@R2 ; DT R3 ; ADD #2,R2
                  ('lit', 2, 0x24000200), ('lit', 3, 320), 0xE001,
                  'points', 0x2200, 0x4310, 0x7201, 0x7001, ('bf', 'points'),                         # MOV.B R0,@R2 ; DT R3 ; ADD #1,R2 ; ADD #1,R0
                  ('lit', 2, 0x20004200), ('lit', 3, 256), 0xE000,
                  'colours', 0x2201, 0x4310, 0x7202, 0x7055, ('bf', 'colours'),                       # MOV.W R0,@R2 ; DT R3 ; ADD #2,R2 ; ADD #$55,R0
                  ('lit', 1, 0x20004100), 0xE001, 0x8110,                                             # MOV.W R0,@(0,R1): the packed mode
                  0xE001, 0x801B]                                                                     # MOV.B R0,@($B,R1): the other buffer
    port = 5 if cpu == 0 else 7
    return lines + [('lit', 9, 0x2000410A), 0xE301 + 0x24 * cpu,
                    'talk', 0x8584, 0x230A, 0x4304, 0x6191, 0x331C, 0x6033, 0x8180 | port,            # MOV.W @(8,R8),R0 ; XOR R0,R3 ; ROTL R3 ; MOV.W @R9,R1 ; ADD R1,R3 ; MOV R3,R0 ; MOV.W R0,@(port,R8)
                    0xE203 + 4 * cpu, 'rest', 0x4210, ('bf', 'rest'), ('bra', 'talk'), 0x0009]


def cartridge() -> bytes:
    rom = bytearray(0x80000)
    first, second = main_programs()
    for index in range(64):
        rom[4 * index:4 * index + 4] = (0x3F0).to_bytes(4, 'big')
    rom[0:4] = (0x01000000).to_bytes(4, 'big')
    rom[0x100:0x110] = b'SEGA 32X        '
    rom[0x150:0x180] = b'RETRO-RECOMP 32X SELF-TEST'.ljust(48)
    rom[0x18E:0x190] = b'\x12\x34'
    rom[0x1A4:0x1A8] = (0x7FFFF).to_bytes(4, 'big')
    rom[0x1B0:0x1BC] = b' ' * 12
    rom[0x1F0:0x200] = b'U'.ljust(16)
    for index in range(47):                                             # the adapter's jump table: every vector stops here
        rom[0x200 + 6 * index:0x206 + 6 * index] = _words(0x4EF9, 0x0088, 0x0200 + 6 * index)
    rom[0x3C0:0x3D0] = b'MARS CHECK MODE '
    for index, value in enumerate((0, IMAGE, 0, LENGTH, *PROGRAMS, 0x06000000, 0x06000200)):
        rom[0x3D0 + 4 * index:0x3D4 + 4 * index] = value.to_bytes(4, 'big')
    rom[0x3F0:0x3F0 + len(first)] = first
    rom[WINDOW:WINDOW + len(second)] = second
    for cpu in range(2):
        for index in range(128):
            at = IMAGE + 0x200 * cpu + 4 * index
            rom[at:at + 4] = (0x0603F000 - 0x1000 * cpu if index == 1 else PROGRAMS[cpu]).to_bytes(4, 'big')
        code = s32x_board._assemble(PROGRAMS[cpu], sub_program(cpu))
        at = IMAGE + (PROGRAMS[cpu] & 0xFFFF)
        rom[at:at + len(code)] = code
    return bytes(rom)


def picture() -> bytes:
    """The line the program drew, as RGB: point x holds index (x + 1) & 255, whose colour is $55 times the index."""
    line = bytearray()
    for x in range(320):
        colour = 0x55 * (x + 1 & 255)
        line += bytes((part << 3 | part >> 2) for part in (colour & 31, colour >> 5 & 31, colour >> 10 & 31))
    return bytes(line)


class ProbeStopped(Exception):
    pass


def probe(executable: Path, folder: Path, name: str, *options: str, **more: str) -> tuple[dict, list[dict]]:
    environment = {**os.environ, 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy', **more}
    result = subprocess.run([str(executable), '--frames', str(FRAMES), '--report', str(folder / f'{name}.json'), '--trace', str(folder / f'{name}.csv'),
                             '--frame-image', str(folder / f'{name}.ppm'), *options],
                            cwd=folder, env=environment, capture_output=True, text=True, timeout=600)
    if result.returncode:
        raise ProbeStopped(f'{name}: the probe stopped with code {result.returncode} {result.stderr[-300:].strip()}')
    with open(folder / f'{name}.csv', encoding='utf-8', newline='') as file:
        return json.loads((folder / f'{name}.json').read_text(encoding='utf-8')), list(csv.DictReader(file))


def differences(one: tuple[dict, list[dict]], other: tuple[dict, list[dict]]) -> list[str]:
    """What two runs do not have in common, the counts of native and interpreted instructions left out."""
    (a, rows), (b, more) = one, other
    found = [f'frame {i + 1} {key}' for i, (x, y) in enumerate(zip(rows, more, strict=True)) for key in x if key not in ('native', 'interpreted') and x[key] != y[key]]
    counts = ('native', 'interpreted', 'observed')
    for key, value in a['s32x'].items():
        if isinstance(value, dict):
            found += [f'{key} {name}' for name in value if name not in counts and value[name] != b['s32x'][key][name]]
        elif key not in counts and value != b['s32x'][key]:
            found.append(key)
    return found + [key for key in ('ram_hash', 'vram_hash', 'cpu_hash', 'fm_hash', 'psg_hash') if a[key] != b[key]]


def picture_chip(engine: Path, folder: Path, edit=s32x_patch.tables) -> list[str]:
    """The tables of the staged picture chip, alone: the wrong answers."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'vdp.c').write_text(edit(timing_vdp((engine / 'runner/video/genesis_vdp.c').read_text(encoding='utf-8'))), encoding='utf-8', newline='\n')
    (folder / 'retro_md_game.h').write_text('/* authored */\n', encoding='ascii')
    (folder / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(S32xVdpChecks C)\nset(CMAKE_C_STANDARD 11)\n'
                                           f'add_executable(checks "{(ROOT / "native/s32x_machine/s32x_vdp_checks.c").as_posix()}" vdp.c)\n'
                                           f'target_include_directories(checks PRIVATE . "{(ROOT / "native").as_posix()}" "{(engine / "runner").as_posix()}" "{(engine / "runner/video").as_posix()}")\n',
                                           encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', folder, '-B', folder / 'build', '-G', generator, *cmake_target_args()], log=folder / 'build.log')
    run([cmake, '--build', folder / 'build', '--config', 'Release', '--parallel', '2'], log=folder / 'build.log')
    lines = subprocess.run([str(build_executable(folder / 'build', 'checks'))], capture_output=True, text=True, timeout=60).stdout.splitlines()
    print(lines[-1] if lines else 'the picture chip gave no answer')
    return lines[:-1] if lines else ['the picture chip gave no answer']


def check(engine: Path, compiler: Path, sdl: Path, folder: Path, defect=None) -> list[str]:
    path = folder / 'selftest.32x'
    path.write_bytes(cartridge())
    rom = Cartridge16(path, cartridge(), 's32x', 'RETRO-RECOMP 32X SELF-TEST', 'ntsc', 'linear')
    project = folder / 'project'
    project.mkdir(parents=True, exist_ok=True)
    s32x_build.stage(project, rom, engine, compiler)
    seen = folder / 'seen.txt'
    learned = probe(s32x_build.build(project, sdl), folder, 'learned', RR_S32X_OBSERVE=str(seen))
    s32x_build.stage(project, rom, engine, compiler, entries=learned[0]['rom_entries'], ram_variants=learned[0]['ram_variants'], sh2_rows=s32x_sh2.read_rows(seen))
    if defect:
        _, pattern, good, bad = defect
        changed = 0
        for path in sorted(project.glob(pattern)):
            text = path.read_text(encoding='utf-8')
            if good in text:
                path.write_text(text.replace(good, bad), encoding='utf-8', newline='\n')
                changed += 1
        if not changed:
            raise SystemExit(f'the text of the defect is in no file of {pattern}')
    game = s32x_build.build(project, sdl)
    reference, native = probe(game, folder, 'reference', GENESIS_FORCE_INTERP='1'), probe(game, folder, 'native')
    wrong = [f'the reference and the native run differ: {item}' for item in differences(reference, native)[:8]]
    wrong += [f'a game without native code and the reference differ: {item}' for item in differences(learned, reference)[:8]]
    try:
        back = probe(game, folder, 'rollback', '--rollback-check')
        wrong += [f'a run that is taken back and replayed: {item}' for item in differences(back, reference) if item.startswith('frame ')][:8]
    except ProbeStopped as stop:
        wrong.append(str(stop))
    report = native[0]
    board = report['s32x']
    # The engine counts its master clocks in 32 bits: the same program, begun shortly before they turn over, must not see it (a game meets that after 80 seconds).
    backend = project / 'md_backend.c'
    text = backend.read_text(encoding='utf-8')
    begun = text.replace('machine_init(); rr16_md_ym_reset();', 'machine_init(); g_machine.master_cycle = 4294000000u; rr16_md_ym_reset();')
    if begun == text:
        raise SystemExit('the place where the engine begins moved')
    backend.write_text(begun, encoding='utf-8', newline='\n')
    turned = probe(s32x_build.build(project, sdl), folder, 'turned')
    wrong += [f"the engine's clock turned over: {item}" for item in [f'frame {i + 1}' for i, (x, y) in enumerate(zip(turned[1], native[1], strict=True)) if (x['frame_hash'], x['pc']) != (y['frame_hash'], y['pc'])][:3]
              + [key for key, value in board.items() if turned[0]['s32x'][key] != value]]
    result = int(board['ports'][24:28], 16)
    print(f"the 68000's result {result:04x}; 68000 native {report['native_entries']}, interpreted {report['interpreted_opcodes']}; "
          f"master {board['master']['native']} native, {board['master']['interpreted']} interpreted; slave {board['slave']['native']}, {board['slave']['interpreted']}")
    image = (folder / 'native.ppm').read_bytes()
    for what, good in (('each point of the picture is the one drawn', image == b'P6\n320 224\n255\n' + picture() * 224),
                       ('no access of the 68000 far behind the SH-2', board['late_most'] < 600), ('the SH-2 clock', board['time'] == FRAMES * 262 * 3420 * 3 // 7), ('the adapter is on and the SH-2 run', board['adapter'] and board['running']), ('the 68000 finished its talk', board['ports'][16:20] == f'{ROUNDS:04x}'),
                       ('no 68000 instruction was interpreted', report['interpreted_opcodes'] == 0), ('no fault', not report['execution_fault']),
                       ('no exception', not board['master']['exceptions'] + board['slave']['exceptions']), ('the picture is 320 wide and the packed mode', board['mode'] & 3 == 1 and report['visible_width'] == 320),
                       ('most of the SH-2 work is native', all(board[name]['native'] > 20 * board[name]['interpreted'] for name in ('master', 'slave')))):
        if not good:
            wrong.append('not true: ' + what)
    return wrong


# (what, the staged files, the text, the text with the mistake)
DEFECTS = (
    ('a native SH-2 instruction loads the wrong constant', 'sh2/runs*.c', 'immediate = 7, displacement = 0, OP_SLOT = 0, OP_WORD = 0xe207,', 'immediate = 6, displacement = 0, OP_SLOT = 0, OP_WORD = 0xe207,'),
    ('a native 68000 instruction adds one too many', 'steps/md_step_part*.c', 'uint32_t q = (1) ? (1) : 8u;', 'uint32_t q = (1) ? (2) : 8u;'),
    ("the Mega Drive's backdrop stays over the 32X picture", 's32x_md.c', 's32x_over(&board, over[x], backdrop[m])', 's32x_over(&board, over[x], false)'),
    ('the snapshot of a match forgets the adapter', 's32x_md.c', '    rr_s32x_state_load(buffer);\n    return true;\n', '    return true;\n'),
    ("the 68000's time comes from the engine's 32-bit clock", 's32x_md.c', '    const uint64_t t = clock32(line_start + machine_vdp_phase());', '    extern uint64_t machine_cart_stamp(void); const uint64_t t = clock32(machine_cart_stamp());'),
    ('the SH-2 run at 2/7 of the master clock', 's32x_md.c', 'return master * 3 / 7;', 'return master * 2 / 7;'),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    for name in ('engine', 'compiler', 'sdl'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--defects', action='store_true')
    parser.add_argument('--keep', type=Path, help='a folder for what is built, instead of a temporary one')
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = arguments.keep or Path(temporary)
        folder.mkdir(parents=True, exist_ok=True)
        if arguments.defects:
            missed = [] if picture_chip(arguments.engine, folder / 'chip-as-pinned', lambda text: text) else ['the tables as the pinned engine has them']
            for index, defect in enumerate(DEFECTS):
                place = folder / f'defect{index}'
                place.mkdir(exist_ok=True)
                wrong = check(arguments.engine, arguments.compiler, arguments.sdl, place, defect)
                print(f'  {defect[0]}: {len(wrong)} wrong; first: {wrong[0] if wrong else None}', flush=True)
                missed += [] if wrong else [defect[0]]
            print(f'{len(DEFECTS) + 1 - len(missed)} of {len(DEFECTS) + 1} defects seen' + (f'; NOT SEEN: {missed}' if missed else ''))
            return 1 if missed else 0
        wrong = picture_chip(arguments.engine, folder / 'chip') + check(arguments.engine, arguments.compiler, arguments.sdl, folder)
    for line in wrong:
        print(' ', line)
    print('joined 32X: ' + (f'{len(wrong)} wrong' if wrong else 'OK'))
    return 1 if wrong else 0


if __name__ == '__main__':
    raise SystemExit(main())
