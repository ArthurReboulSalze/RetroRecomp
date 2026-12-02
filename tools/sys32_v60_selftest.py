"""The staged V60 core of the Sega System 32, one instruction at a time (needs a C++ compiler; no ROM).

    python -B tools/sys32_v60_selftest.py [cases]

Three checks on MAME's pinned core as retrorecomp/sys32_mame.py stages it:

* the decoder (retrorecomp/sys32_v60.py) against the executor on random encodings of every opcode: the length it reads is what the core
  adds to the PC, and what it calls invalid is what the core stops on;
* the fences: the cases C leaves undefined or a PC's processor refuses give the fixed result;
* the native steps (retrorecomp/sys32_codegen.py): every form of the random encodings is compiled and runs against the core with random
  registers and flags. Every register, the flags and each bus cycle in its order are compared.

This says that our reading of the core, its edits and its native form hold. It is no evidence about a real V60: the core is MAME's (docs/SYSTEM32.md).
"""
from __future__ import annotations

from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import sys32_codegen, sys32_mame, sys32_v60  # noqa: E402
from retrorecomp.core import run, toolchain  # noqa: E402
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args  # noqa: E402

# Runs of each random encoding on its native step, with other registers each time.
SEEDS = 8
# Handlers that may stop, or go elsewhere, for a reason that is not their encoding (a level, a privileged register, a trap).
NOT_ENCODING = frozenset(('CHLVL', 'LDPR', 'STPR', 'TRAPFL', 'TRAP', 'BRKV', 'LDTASK', 'STTASK'))
# (bytes, registers, {register: value after}): authored cases. The operand « f4 » is an immediate of the operand's size.
FENCES = (
    ('REM.W of 80000000 by -1 is 0', '5421f4ffffffff', 'r1=80000000', {1: 0}),
    ('REM.W by 0 keeps the destination', '5421f400000000', 'r1=12345678', {1: 0x12345678}),
    ('DIVX by 0 keeps the destination', 'a622f400000000', 'r2=12345678 r3=9', {2: 0x12345678, 3: 9}),
    ('DIVUX by 0 keeps the destination', 'b622f400000000', 'r2=12345678 r3=9', {2: 0x12345678, 3: 9}),
    ('DIVX of the most negative number by -1 keeps the destination', 'a622f4ffffffff', 'r2=0 r3=80000000', {2: 0, 3: 0x80000000}),
    ('DIVX whose quotient does not fit keeps the destination', 'a622f402000000', 'r2=0 r3=12345678', {2: 0, 3: 0x12345678}),
    ('DIVUX whose quotient does not fit keeps the destination', 'b622f402000000', 'r2=0 r3=2', {2: 0, 3: 2}),
    ('DIVX 100000007 / 16', 'a622f410000000', 'r2=7 r3=1', {2: 0x10000000, 3: 7}),
    ('SHL.W by 32 shifts by 0, as x86 does', 'ad21f420', 'r1=1', {1: 1}),
    ('SHL.W by 4', 'ad21f404', 'r1=1', {1: 16}),
    ('SHL.W by -4', 'ad21f4fc', 'r1=80', {1: 8}),
    ('SHA.W by -4 keeps the sign', 'bd21f4fc', 'r1=80000000', {1: 0xf8000000}),
    ('SET1 of bit 33 is bit 1', '9721f421000000', 'r1=0', {1: 2}),
)


def build(project: Path, forms: list) -> Path:
    project.mkdir(parents=True, exist_ok=True)
    sys32_mame.stage(project / 'v60')
    steps = sys32_codegen.write_steps(project / 'steps', forms, [], 0, project / 'v60')
    native = (ROOT / 'native' / 'sys32_machine').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroSys32V60 C CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks "{native}/sys32_v60_checks.cpp" "{native}/sys32_v60.cpp" "{native}/sys32_native.cpp" "{native}/sys32_walk.c" v60/v60.cpp
  {" ".join("steps/" + name for name in steps["files"])})
target_include_directories(checks PRIVATE "{native}/mame" "{native}" "{native}/../sega_arcade" v60)
target_compile_definitions(checks PRIVATE NDEBUG)
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=900)
    return build_executable(project / 'build', 'checks')


def answers(program: Path, lines: list[str]) -> list[str]:
    result = subprocess.run([str(program)], input='\n'.join(lines) + '\n', capture_output=True, text=True, timeout=900)
    found = result.stdout.splitlines()
    if len(found) != len(lines):
        raise SystemExit(f'the core ended early: {len(found)} answers for {len(lines)} cases (exit code {result.returncode})')
    return found


def random_cases(count: int) -> list[bytes]:
    """Each opcode in turn, random bytes after it; the lengths of strings and bit fields are immediate (a register's could be millions)."""
    rng, cases = random.Random(60), []
    plain = sorted(sys32_v60.OPCODES) + sorted(sys32_v60.DECREMENT_BRANCHES)
    prefixed = sorted(sys32_v60.SUB_OPCODES)
    absent = [opcode for opcode in range(256) if opcode not in plain and all(opcode != first for first, _ in prefixed)]
    while len(cases) < count:
        for first, second in [(opcode, None) for opcode in plain + absent] + prefixed:
            data = bytearray(rng.randbytes(32))
            data[0] = first
            if second is not None:
                data[1] = data[1] & 0xe0 | second
            cases.append(bytes(data))
    return cases[:count]


def length_registers(data: bytes) -> int:
    """A mask of the registers that give the length of a string or of a bit field."""
    instruction, mask = sys32_v60.decode(data), 0
    if instruction.kind in ('f7a', 'f7b', 'f7c'):
        one, two = (operand.length for operand in instruction.operands)
        places = {'f7a': (2 + one, 3 + one + two), 'f7b': (2 + one,), 'f7c': (2 + one + two,)}[instruction.kind]
        for place in places:
            if data[place] & 0x80:
                mask |= 1 << (data[place] & 31)
    return mask


def run_checks(project: Path | None = None, count: int = 12000) -> dict:
    cases = random_cases(count)
    forms = {}
    for data in cases:
        key = sys32_codegen.form(data, 0)
        if key:
            forms.setdefault(key, len(forms) + 1)
    program = build(project or ROOT / '.build' / 'sys32-v60-selftest', list(forms))
    failures, checked, invalid = [], 0, 0
    kept = []
    for data in cases:
        try:
            instruction = sys32_v60.decode(data)
        except sys32_v60.Invalid as reason:
            # An immediate of a double and the eighth mode as an address: the core reads on without defining them.
            if str(reason) not in ('immediate of this size', 'left to the core'):
                kept.append((data, None))
            continue
        if 'reg' not in instruction.extra:
            kept.append((data, instruction))
    for (data, instruction), answer in zip(kept, answers(program, [data.hex() for data, _ in kept])):
        name = instruction.name if instruction else 'invalid'
        if instruction is None:
            invalid += 1
            good = answer.startswith('stop')
        elif name in NOT_ENCODING or instruction.flow in ('jump', 'call'):
            good = True
        elif instruction.flow == 'branch':
            good = answer.startswith('ok') and int(answer.split()[1]) in (instruction.length, instruction.target)
        else:
            good = answer.startswith('ok') and int(answer.split()[1]) == instruction.length
        checked += 1
        if not good:
            failures.append(f'{data[:22].hex()} {name} {instruction.length if instruction else "-"}: {answer}')
    for (what, data, registers, expected), answer in zip(FENCES, answers(program, [f'{case[1]} {case[2]}' for case in FENCES])):
        checked += 1
        words = answer.split()
        if words[0] != 'ok' or any(int(words[2 + register], 16) != value for register, value in expected.items()):
            failures.append(f'{what}: {answer}')
    native = [(data, forms[key]) for data in cases for key in (sys32_codegen.form(data, 0),)
              if key for _ in range(SEEDS)]
    lines = [f'{data.hex()} seed={number + 1:x} lengths={length_registers(data):x} step={form:x}' for number, (data, form) in enumerate(native)]
    for (data, _), answer in zip(native, answers(program, lines)):
        if not answer.startswith('same'):
            failures.append(f'native {data[:22].hex()} {sys32_v60.decode(data).name}: {answer}')
    return {'checked': checked, 'invalid': invalid, 'native': len(native), 'forms': len(forms), 'failures': failures}


def main() -> int:
    result = run_checks(count=int(sys.argv[1]) if len(sys.argv) > 1 else 12000)
    print(f"{result['checked']} cases ({result['invalid']} invalid encodings), {result['native']} native cases of {result['forms']} forms against the core, "
          f"{len(result['failures'])} failed")
    for line in result['failures'][:30]:
        print(' ', line)
    return 1 if result['failures'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
