"""Mitchell's Kabuki board (native/mitchell_machine) and its YM2413 module (native/ym_opll) on authored data (needs a C compiler, no ROM).

    python -B tools/mitchell_board_selftest.py

1. The board on a processor that runs nothing (`mitchell_board_checks.c` alone): the EEPROM's three lines raised with 0x01, 0x80, 0xFF and 0x02, the memory and port
   maps, the blanking and the two interrupts, the dials, the picture, the states and the ones refused. It needs nothing but the compiler, and it compiles the board's side of the
   arcade player too.
2. Where the pinned Geolith (its Z80) and ymfm are in .deps: the board on the real Z80, its steps written by `z80_boards` for a small authored program whose
   instruction fetches and data reads have two different views. Native, through a state and interpreted: the same board.

The numbers expected are those of MAME's mitchell.cpp, read, not run: nothing here is a measure of a real board. Whole games are compared with MAME by tools/mitchell_mame_compare.py.
"""
from __future__ import annotations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import mitchell_board, ym_opll, z80_boards
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args

WRONG_VIEW = 0xc7                       # RST 0: what the other view holds at a byte's place
NATIVE = ('mitchell_machine/mitchell_board.c', 'mitchell_machine/mitchell_video.c', 'mitchell_machine/mitchell_board_checks.c', 'cps1_oki.c', 'cps1_eeprom.c')


def program() -> tuple[bytes, bytes]:
    """(what a data read sees, what an instruction fetch sees) of an authored program: an interrupt handler that writes the video RAMs and plays samples, a start that plays a
    note and writes 0x1234 in the EEPROM's word 5, and a loop that changes the bank, reads it and calls into it."""
    views = [bytearray([WRONG_VIEW]) * mitchell_board.PROGRAM_BYTES for _ in range(2)]

    def code(at: int, *instructions: str) -> int:
        """Each « opcode bytes / operand bytes », in hexadecimal; gives the address after them."""
        for text in instructions:
            for view, part in ((1, text.split('/')[0]), (0, (text + '/').split('/')[1])):
                for byte in bytes.fromhex(part):
                    views[view][at] = byte
                    at += 1
        return at

    def data(at: int, content: bytes) -> None:
        views[0][at:at + len(content)] = content

    notes = bytes((0x30, 0x10, 0x10, 0x80, 0x20, 0x19, 0x31, 0x30, 0x11, 0x20, 0x21, 0x17))      # two voices of the YM2413: register, value
    data(0x600, notes)
    code(0, 'f3', 'ed56', '31/f0ff', 'c3/0001')                                                 # DI; IM 1; LD SP,FFF0; JP 0100
    code(0x38, 'c3/0002')                                                                       # JP 0200
    code(0x300, '29', '3e/00', 'ce/00', 'd3/18', '3e/80', 'd3/10', 'af', 'd3/10', '10/f0', 'c9')   # B bits of HL to the EEPROM, its clock raised with 0x80
    at = code(0x100, 'af', '21/00e0', '11/01e0', '01/ff0f', '77', 'edb0',                       # clears E000 to EFFF
              '21/0006', f'06/{len(notes) // 2:02x}', '7e', 'd3/04', '23', '7e', 'd3/03', '23', '10/f6')
    for value, count in ((0x130 << 7, 9), (0x145 << 7, 9), (0x1234, 16)):                       # writes allowed; write word 5; the word
        first, last = value != 0x1234, count == 16 or value == 0x130 << 7
        at = code(at, *(('3e/ff', 'd3/08') if first else ()), f'21/{value.to_bytes(2, "little").hex()}', f'06/{count:02x}', 'cd/0003', *(('af', 'd3/08') if last else ()))
    at = code(at, 'fb')                                                                         # EI
    loop = at
    code(at, '3a/01e0', 'c6/07', '32/01e0', 'e6/0f', 'd3/02',                                   # the next bank
         '3a/0080', '21/20e0', '86', '77', 'cd/0081',                                           # adds its first byte to (E020), calls its 8100
         'db/01', '07', '32/21e0', '79', '32/22e0', f'c3/{loop.to_bytes(2, "little").hex()}')
    code(0x200, 'f5', 'c5', 'e5', 'db/05', 'e6/09', '21/10e0', '86', '77',                      # what port 5 says, added up
         '21/00e0', '34', '7e', '6f', '26/d0', '77', '26/c8', '77', '26/c0', '77',              # a tile, its colour and a colour of the palette
         'e6/1f', '20/08', '3e/81', 'd3/05', '3e/10', 'd3/05', 'e1', 'c1', 'f1', 'fb', 'c9')    # a sample one time in 32
    for bank in range(16):
        place = mitchell_board.BANKS + bank * mitchell_board.BANK
        data(place, bytes([bank * 5 + 1]))
        code(place + 0x100, '0c' if bank & 1 else '0d', 'c9')                                   # INC C or DEC C; RET
    return bytes(views[0]), bytes(views[1])


def build(project: Path, z80: bool, geolith: Path, ymfm: Path) -> Path:
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    extra = ''
    if ymfm.is_dir():
        ym_opll.stage(project, ymfm)
        extra += f'target_sources(checks PRIVATE {" ".join(ym_opll.SOURCES)})\ntarget_compile_definitions(checks PRIVATE WITH_YM)\ntarget_include_directories(checks PRIVATE . ymfm)\n'
    if z80:
        data, opcodes = program()
        (project / 'program.bin').write_bytes(data + opcodes)
        z80_boards.stage(project, (mitchell_board.CPU,), geolith)
        z80_boards.generate(project, mitchell_board.CPU, geolith, data, None, opcodes)
        extra += 'target_compile_definitions(checks PRIVATE WITH_Z80)\ntarget_link_libraries(checks PRIVATE z80_cpu0)\n'
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroMitchellBoard C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
{z80_boards.cmake((mitchell_board.CPU,)) if z80 else ''}add_executable(checks {' '.join(f'"{native}/{name}"' for name in NATIVE)})
target_include_directories(checks PRIVATE "{native}" "{native}/mitchell_machine")
{extra}# The board as the shared player sees it: compiled, never linked (the player is not here).
add_library(player_side OBJECT "{native}/mitchell_machine/mitchell_arcade.c")
target_include_directories(player_side PRIVATE "{native}" "{native}/mitchell_machine")
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=900)
    return build_executable(project / 'build', 'checks')


def run_checks(project: Path | None = None, dependencies: Path | None = None) -> dict:
    """{'parts': ..., 'passed': ..., 'failed': ..., 'failures': [...]}: the parts say what ran, since the second one needs the pinned sources."""
    project, dependencies = project or ROOT / '.build' / 'mitchell-board-selftest', dependencies or ROOT / '.deps'
    geolith, ymfm = dependencies / 'geolith-libretro', dependencies / 'ymfm'
    result = {'parts': [], 'passed': 0, 'failed': 0, 'failures': []}
    parts = [('the board alone', False)] + [('the board on its Z80', True)] * (geolith.is_dir() and ymfm.is_dir())
    for name, z80 in parts:
        folder = project / ('z80' if z80 else 'board')
        output = run([build(folder, z80, geolith, ymfm), *([folder / 'program.bin'] if z80 else [])], timeout=120).splitlines()
        counts = json.loads(next(line for line in output if line.startswith('{')))
        result['parts'].append(name)
        for key in ('passed', 'failed'):
            result[key] += counts[key]
        result['failures'] += [f'{name}: {line[7:]}' for line in output if line.startswith('FAILED ')]
    return result


def main() -> int:
    result = run_checks()
    print(f'{result["passed"]} checks passed, {result["failed"]} failed ({", ".join(result["parts"])})', *result['failures'], sep='\n')
    return 0 if not result['failed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
