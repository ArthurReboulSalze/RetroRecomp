"""Authored SPC700 opcode, mutable-code, IPL and bus checks. No game ROMs."""
from __future__ import annotations
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.platforms import build_executable, cmake_target_args
from retrorecomp.core import run, toolchain
from retrorecomp import snes_spc
from retrorecomp.feedback import stage
from retrorecomp.console16 import snes_ppu_header
from tools.snes_cpu_vector_selftest import build_spc700, write_spc700

# The differential checks cannot see a wrong flag: the compiled and the reference step share their bodies. These cases have
# their expected values from the SPC700 manual: opcode (ADDW $7A, SUBW $9A), YA, the word at dp $10, YA after, PSW before
# and after (C=$01, H=$08). Neither instruction takes a carry in; H is the carry out of bit 11 (clear: a borrow, for SUBW).
WORD_CASES = (
    (0x7a, 0x0800, 0x07ff, 0x0fff, 0x09, 0x00),   # the low 12 bits sum to $FFF: no carry out of bit 11
    (0x7a, 0x0800, 0x0800, 0x1000, 0x00, 0x08),
    (0x7a, 0x00ff, 0x0001, 0x0100, 0x09, 0x00),   # the low byte's carry stays below bit 11
    (0x9a, 0x1000, 0x0001, 0x0fff, 0x08, 0x01),
    (0x9a, 0x1000, 0x0000, 0x1000, 0x00, 0x09),
)


def word_cases():
    """WORD_CASES in the shape of a SingleStepTests case, for the vector harness (compiled and reference step)."""
    cases = []
    for opcode, ya, word, result, before, after in WORD_CASES:
        ram = [[0x6000, opcode], [0x6001, 0x10], [0x10, word & 255], [0x11, word >> 8]]
        state = {'x': 0, 'sp': 0xef, 'ram': ram}
        cases.append({'initial': dict(state, pc=0x6000, a=ya & 255, y=ya >> 8, psw=before),
                      'final': dict(state, pc=0x6002, a=result & 255, y=result >> 8, psw=after),
                      'cycles': [[0x6000, opcode, 'read'], [0x6001, 0x10, 'read'], [0x10, word & 255, 'read'],
                                 [None, None, 'wait'], [0x11, word >> 8, 'read']]})
    return cases


def check_words(project):
    """Run WORD_CASES in `project` through the vector harness; every case must pass on both steps."""
    project.mkdir(parents=True, exist_ok=True)
    write_spc700(word_cases(), project / 'cases.txt')
    build_spc700(project)
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', '4'], log=project / 'build.log')
    lines = run([build_executable(project / 'build', 'vectors'), str(project / 'cases.txt')]).strip().splitlines()
    result = json.loads(lines[-1])
    for step in ('interpreted', 'compiled'):
        if result['cases'] != len(WORD_CASES) or result[step]['passed'] != len(WORD_CASES):
            raise SystemExit('SPC700 word arithmetic differs from the manual:\n' + '\n'.join(lines))
    return len(WORD_CASES)


def main():
    project = ROOT / '.build/snes-spc-selftest'
    project.mkdir(parents=True, exist_ok=True)
    engine = ROOT / '.deps/snesrecomp'
    staged = project / 'engine/runner'
    shutil.copytree(engine / 'runner', staged, dirs_exist_ok=True)
    ppu = staged / 'src/snes/ppu.h'
    ppu.write_text(snes_ppu_header(ppu.read_text(encoding='utf-8')), encoding='utf-8')
    source = (engine / 'runner/src/snes/spc.c').read_text(encoding='utf-8')
    masks = bytearray(snes_spc.MASK_BYTES)
    for opcode in range(256):
        for pc in (0x2000 + opcode * 8, 0xffff):
            masks[pc * 32 + opcode // 8] |= 1 << (opcode & 7)
    for pc, opcode in ((0xe000, 0xe8), (0xe100, 0xd0), (0xe200, 0xe4)):
        masks[pc * 32 + opcode // 8] |= 1 << (opcode & 7)
    boot = bytes([0] * 62 + [0xc0, 0xff])  # authored reset-vector fixture
    (project / 'fixture_data.h').write_text('static const uint8_t fixture_boot[64] = {' +
        ','.join(map(str, boot)) + '};\n', encoding='ascii')
    code, guarded = snes_spc.native_source(source, boot, masks)
    (project / 'snes_spc_ops.inc').write_text(code, encoding='utf-8')
    (project / 'spc.c').write_text(snes_spc.adapt_core(source), encoding='utf-8')
    for name in ('snes_spc_native.h', 'snes_spc_runtime.c'):
        shutil.copy2(ROOT / 'native' / name, project / name)
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroSnesSpcChecks C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks "{ROOT.as_posix()}/native/snes_spc_checks.c" spc.c snes_spc_runtime.c)
target_include_directories(checks PRIVATE . "{staged.as_posix()}/src" "{staged.as_posix()}/src/snes")
target_compile_options(checks PRIVATE "$<$<C_COMPILER_ID:MSVC>:/utf-8;/wd4996>")
''', encoding='utf-8')
    stage(project, 'snes', '0' * 64, target='checks')   # snes_spc_runtime.c notes its fallbacks for the player's feedback
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', '4'], log=project / 'build.log')
    result = json.loads(run([build_executable(project / 'build', 'checks')]))
    result['guarded_variants'] = guarded
    result['authored_word_cases'] = check_words(project / 'words')
    (project / 'results.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
