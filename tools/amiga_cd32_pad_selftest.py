"""Check the Amiga's CD32 pad (seven buttons, read one by one) without a game.

    python -B tools/amiga_cd32_pad_selftest.py [--work .build/amiga-cd32-pad-selftest] [--vamiga PATH] [--chips]

Authors a WHDLoad slave of its own (no game, no ROM, no Kickstart): its 68000 program reads both control ports over and over as
lowlevel.library's ReadJoyPort reads a CD32 pad (pin 6 made an output of CIA-A and held low, pin 5 driven low through POTGO, then
nine reads of pin 9 through POTGOR with one clock, high then low, after each), puts pin 5 and pin 6 back as inputs and reads each
port as a joystick (CIA-A's port A and POTGOR), then stores what it read. Then builds native/amiga_machine/amiga_cd32_pad_checks.cpp
on the session (interpreted CPU) and runs it on the Amiga 500 and the Amiga 1200, with CD32 pads and with joysticks
(amiga_cd32_pad_checks.cpp says each check). `--chips`: the same on RR-Chips, the core in development (native/amiga_chips). Exit status 0 only when the four runs pass. A developer check, never part of a
conversion. The protocol and the changes to vAmiga: retrorecomp/amiga_vamiga_ports.py.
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

from amiga_rollback_selftest import PROGRAM, Program, slave  # noqa: E402

RESULT = 0x60000          # +0 reads done (long), +4 port 2's nine bits, +6 port 1's, +8 CIA-A's port A, +10 POTGOR
CIAA_PRA = 0xBFE001       # a0; its DDRA is 0x200 above
CUSTOM = 0xDFF000         # a1; POTGOR at +0x16, POTGO at +0x34
# Each port: CIA-A's bit of pin 6, POTGO's bits making pin 5 an output driven low, POTGOR's bit of pin 9.
PORTS = {2: (7, 0x2000, 14), 1: (6, 0x0200, 10)}


def read_serial(code: Program, port: int) -> None:
    """Nine reads of the port's pin 9, as lowlevel reads a CD32 pad; d1 bit i: the level at read i (1 high). Uses d0-d3."""
    clock, pin5, pin9 = PORTS[port]
    code.w(0x08E8, clock, 0x0200)                           # bset #clock,$200(a0): pin 6 an output (DDRA)
    code.w(0x0890, clock)                                   # bclr #clock,(a0): held low
    code.w(0x337C, pin5, 0x0034)                            # move.w #pin5,$34(a1): pin 5 an output, low (POTGO)
    code.w(0x7200, 0x7600, 0x7408)                          # moveq #0,d1 ; moveq #0,d3 ; moveq #8,d2
    top = code.here
    code.w(0x3029, 0x0016)                                  # move.w $16(a1),d0 (POTGOR)
    code.w(0x0800, pin9)                                    # btst #pin9,d0
    code.w(0x6702, 0x07C1)                                  # beq.s +2 ; bset d3,d1
    code.w(0x08D0, clock, 0x0890, clock)                    # bset #clock,(a0) ; bclr #clock,(a0): one clock, high then low
    code.w(0x5243)                                          # addq.w #1,d3
    code.dbra(2, top)
    code.w(0x337C, 0x0000, 0x0034)                          # move.w #0,$34(a1): every pot pin an input again
    code.w(0x08A8, clock, 0x0200)                           # bclr #clock,$200(a0): pin 6 an input again


def program() -> bytes:
    code = Program(PROGRAM)
    code.move_w_imm_abs(0x7FFF, CUSTOM + 0x09A)             # INTENA: no interrupt (the loop is all there is)
    code.lea_abs(CIAA_PRA, 0)
    code.lea_abs(CUSTOM, 1)
    loop = code.here
    read_serial(code, 2)
    code.move_w_d_abs(1, RESULT + 4)
    read_serial(code, 1)
    code.move_w_d_abs(1, RESULT + 6)
    code.w(0x13D0)
    code.l(RESULT + 8)                                      # move.b (a0),RESULT+8: CIA-A's port A (red: pin 6 of each port)
    code.w(0x33E9, 0x0016)
    code.l(RESULT + 10)                                     # move.w $16(a1),RESULT+10: POTGOR (blue: pin 9 of each port)
    code.addq_l_abs(RESULT)
    code.bra_w(loop)
    return code.data()


def build(work: Path, core: Path) -> Path:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args
    machine = (ROOT / 'native' / 'amiga_machine').as_posix()
    whdload = (ROOT / 'native' / 'amiga_whdload').as_posix()
    source = work / 'cmake'
    source.mkdir(parents=True, exist_ok=True)
    (source / 'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(RetroAmigaCd32Pad LANGUAGES C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_subdirectory("{core.as_posix()}" vacore)
foreach(RR_TARGET VACore rvlib utlib)
    if(TARGET ${{RR_TARGET}})
        set_property(TARGET ${{RR_TARGET}} PROPERTY INTERFACE_COMPILE_OPTIONS "")
    endif()
endforeach()
add_library(rr_amiga_session STATIC "{machine}/amiga_session.cpp" "{whdload}/rr_resload.c" "{whdload}/rr_decrunch.c")
target_include_directories(rr_amiga_session PUBLIC "{machine}" "{whdload}")
target_link_libraries(rr_amiga_session PUBLIC VACore)
add_executable(amiga_cd32_pad_checks "{machine}/amiga_cd32_pad_checks.cpp")
target_link_libraries(amiga_cd32_pad_checks PRIVATE rr_amiga_session)
if(WIN32)
    target_link_libraries(rr_amiga_session PUBLIC ws2_32)
endif()
""", encoding='utf-8', newline='\n')
    folder = work / 'build'
    cmake, generator = toolchain()
    run([cmake, '-S', source, '-B', folder, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=work / 'build.log', cwd=work)
    run([cmake, '--build', folder, '--parallel', build_jobs(), '--target', 'amiga_cd32_pad_checks'], log=work / 'build.log', timeout=7200, cwd=work)
    return build_executable(folder, 'amiga_cd32_pad_checks')


def build_chips(work: Path, core: Path) -> Path:
    """The same checks on RR-Chips' session."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args, sdl_install
    native = (ROOT / 'native').as_posix()
    source = work / 'cmake'
    source.mkdir(parents=True, exist_ok=True)
    (source / 'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(RrChipsCd32Pad LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
add_subdirectory("{native}/amiga_chips/session" session EXCLUDE_FROM_ALL)
add_executable(amiga_cd32_pad_checks "{native}/amiga_machine/amiga_cd32_pad_checks.cpp")
target_link_libraries(amiga_cd32_pad_checks PRIVATE session)
target_compile_definitions(amiga_cd32_pad_checks PRIVATE RR_NO_SESSION)
""", encoding='utf-8', newline='\n')
    folder = work / 'build'
    cmake, generator = toolchain()
    run([cmake, '-S', source, '-B', folder, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release', f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}',
         f'-DRR_NATIVE={native}', f'-DRR_MOIRA={(core / "Components/CPU/Moira").as_posix()}'], log=work / 'build.log', cwd=work)
    run([cmake, '--build', folder, '--parallel', build_jobs(), '--target', 'amiga_cd32_pad_checks'], log=work / 'build.log', timeout=7200, cwd=work)
    return build_executable(folder, 'amiga_cd32_pad_checks')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--work', type=Path, help='default: .build/amiga-cd32-pad-selftest, with -chips for --chips')
    parser.add_argument('--vamiga', type=Path, help='the pinned vAmiga checkout (default: the workspace .deps)')
    parser.add_argument('--chips', action='store_true', help='check RR-Chips, the core in development, in place of vAmiga')
    args = parser.parse_args()
    from retrorecomp import amiga_vamiga, amiga_vamiga_session
    work = (args.work or ROOT / '.build' / ('amiga-cd32-pad-selftest' + '-chips' * args.chips)).resolve()
    work.mkdir(parents=True, exist_ok=True)
    core = amiga_vamiga_session.adapt(args.vamiga or amiga_vamiga.source(), work / 'vamiga')
    checks = (build_chips if args.chips else build)(work, core)
    (work / 'cd32pad.slave').write_bytes(slave(program()))
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    results = []
    for model in (0, 1):
        for pad in (1, 0):
            done = subprocess.run([str(checks), str(work / 'cd32pad.slave'), str(model), str(pad), str(work / f'memory-{model}-{pad}.bin')],
                                  capture_output=True, text=True, timeout=1800, creationflags=flags)
            line = next((line for line in done.stdout.splitlines() if line.startswith('{')), None)
            result = json.loads(line) if line else {'model': model, 'pad': bool(pad), 'passed': False, 'error': done.stderr[-1500:]}
            result['exit'] = done.returncode
            if line and done.stderr.strip():
                result['notes'] = done.stderr.strip()[-1500:]
            results.append(result)
    passed = all(r.get('passed') and r['exit'] == 0 for r in results)
    print(json.dumps({'passed': passed, 'runs': results}, indent=1))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
