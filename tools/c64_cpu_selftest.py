"""Self-test of the Commodore 64's generated 6510 code (stage 1d) against Peddle, the CPU the machine is built on.

    python -B tools/c64_cpu_selftest.py [--runs N] [--seed N] [--cycles N] [--core FOLDER] [--work FOLDER]

It writes the helpers and `exec_op` from retrorecomp/c64_cpu_forms.py, builds tools/c64_cpu/peddle_bench.cpp with Peddle's own sources from the staged core (a
conversion of any Commodore 64 game stages it; `--core` names another one) and runs it: the same 64 KiB, the same registers and the same random schedule of
RDY, IRQ and NMI line changes go to Peddle alone and to the generated code, and every bus access with its clock plus the registers at the end of every
instruction are compared. Then a few deliberately wrong versions of the generated code must each be caught: a test that finds nothing proves something only
when it can find something.

What this is: CPU fidelity of the generated code against Peddle, with the 6510's port. What it is not: a game, a frame, the hardware (the hardware's cycles are
checked apart, against the published SingleStepTests vectors, with `generate(peddle=False)`), or any latency.

The 1541's own 6502 (retrorecomp/c64_drive_forms.py) has a bench of its own, tools/c64_cpu/drive_bench.cpp: its code can stop before any cycle, so it is
stopped at random and its whole state must be Peddle's there, with the same bus accesses; its own wrong versions must be caught too.

The two processors are then run together, in the staged core itself, on authored programs in the place of the ROMs (tools/c64_core/bus_test.py): every frame and
every state against the same machine on Peddle, the counters, and wrong versions of what couples the two, each of which must be caught. That part needs the core
of this very version, built.

It needs a compiler (the portable llvm-mingw of the converter) and no ROM. Below normal priority.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from retrorecomp import c64_cpu_forms, c64_drive_forms, c64_shapes, toolchain          # noqa: E402
from tools.c64_core import bus_test          # noqa: E402

LOW = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)

# The wrong versions: (name, the text of the generated code, what replaces it). Peddle polls the interrupt lines in places the hardware's description does
# not say; each of these puts one of them where one would naturally write it.
CONTROLS = [
    ('CLI polls once, not at every attempt of its read',
     'for (;;) { b.begin(); b.poll(); r.sr.i = 0; if (!b.rdy()) { b.rd(r.pc); b.end(); break; } b.end(); }',
     'b.begin(); b.poll(); r.sr.i = 0; while (b.rdy()) { b.end(); b.begin(); } b.rd(r.pc); b.end();'),
    ('a taken branch that crosses a page does not poll again', 'b.poll_again();', ''),
    ('PLP polls after P is pulled, not before',
     'set_p(r, b.read_poll((uint16_t)(0x100 | r.sp)));', 'set_p(r, b.read((uint16_t)(0x100 | r.sp))); b.poll();'),
    ('BRK does not look for the NMI edge in the cycle that pushes the low byte of PC',
     'bool nmi = b.write_hijack((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc);', 'b.write((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc); bool nmi = false;'),
    ('BRK leaves the NMI it has polled when it took the IRQ vector', 'if (!nmi) b.clear_nmi();', ''),
    ('an IRQ entry does not look for the NMI edge', 'else nmi = b.write_hijack((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc);', 'else b.write((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc);'),
    ('an interrupt entry pushes the B flag', 'b.write((uint16_t)(0x100 | r.sp--), get_p(r));', 'b.write((uint16_t)(0x100 | r.sp--), (uint8_t)(get_p(r) | 0x10));'),
    ('SEI polls the IRQ line again after its read', 'b.rd(r.pc); b.poll_nmi(); b.end();', 'b.rd(r.pc); b.poll_nmi(); b.poll_irq(); b.end();'),
]

# The same for the drive's code: each is a mistake that only a stop in the middle of an instruction, an interrupt or a page crossing shows.
DRIVE_CONTROLS = [
    ('a stopped LDA (zp),Y goes on one step too early', 'next = LDA_ind_y_3; return; }', 'next = LDA_ind_y_2; return; }'),
    ('a latch that Peddle keeps (d) is not kept by a store', 'r.d = r.a; m.wr(r.adl, r.d);', 'm.wr(r.adl, r.a);'),
    ('a taken branch that crosses a page does not poll again', 'm.rd((uint16_t)(r.pc + 0x100)); m.poll_again();', 'm.rd((uint16_t)(r.pc + 0x100));'),
    ('PLP polls after P is pulled, not before', 'm.poll(); set_p(r, m.rd((uint16_t)(0x100 | r.sp)));', 'set_p(r, m.rd((uint16_t)(0x100 | r.sp))); m.poll();'),
    ('an IRQ entry does not look for the NMI edge', 'if (m.hijack()) { m.close(); goto at_nmi_5; }', ''),
    ('an interrupt entry pushes the B flag', '(uint8_t)(m.p() & 0xEF)', 'm.p()'),
    ('BRK leaves the NMI it has polled', 'm.poll(); m.drop_nmi();', 'm.poll();'),
]


def staged_core(asked: str | None) -> Path:
    if asked:
        return Path(asked)
    found = sorted((ROOT / '.build' / 'c64').glob('*/core-*/core'), key=lambda path: path.stat().st_mtime)
    if not found:
        raise SystemExit('No staged Commodore 64 core: convert any Commodore 64 game once, or name one with --core.')
    return found[-1]


def compiler() -> str:
    toolchain.select()                                   # puts the portable tools on the PATH
    found = shutil.which('clang++')
    if not found:
        raise SystemExit('No clang++: the converter offers to install its build tools when a conversion starts.')
    return found


def build(work: Path, core: Path, ops_text: str, name: str, bench: str = 'peddle_bench', ops: str = 'ops.inc') -> Path:
    folder = work / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'helpers.inc').write_text(c64_cpu_forms.HELPERS, encoding='utf-8', newline='\n')
    (folder / ops).write_text(ops_text, encoding='utf-8', newline='\n')
    peddle = core / 'Components/CPU/Peddle'
    out = folder / ('bench.exe' if os.name == 'nt' else 'bench')
    sources = [ROOT / f'tools/c64_cpu/{bench}.cpp', *(peddle / f'{n}.cpp' for n in ('Peddle', 'PeddleDebugger', 'PeddleDisassembler', 'StrWriter', 'SymbolTable'))]
    command = [compiler(), '-std=c++20', '-O2', '-Wno-everything', '-I', str(folder), '-I', str(ROOT / 'tools/c64_cpu/stub'),
               *[arg for path in (core / 'Infrastructure', peddle, core / 'utlib/include', core / 'rvlib', core, core / 'Components/CPU') for arg in ('-I', str(path))],
               *([] if os.name != 'nt' else ['-static']), *map(str, sources), '-o', str(out)]
    done = subprocess.run(command, capture_output=True, text=True, creationflags=LOW)
    if done.returncode:
        raise SystemExit(f'the bench does not build ({name}):\n{done.stderr[-3000:]}')
    return out


def shapes_check(work: Path) -> list[str]:
    """The table of shapes on a fake memory (tools/c64_cpu/shapes_test.cpp): taught, reused, walked, saved and loaded back."""
    folder = work / 'shapes'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'RRShapes.h').write_text(c64_shapes.header_text(), encoding='utf-8', newline='\n')
    exe = folder / ('shapes.exe' if os.name == 'nt' else 'shapes')
    done = subprocess.run([compiler(), '-std=c++20', '-O1', '-Wall', '-Wno-unused-variable', '-I', str(folder), str(ROOT / 'tools/c64_cpu/shapes_test.cpp'), '-o', str(exe)],
                          capture_output=True, text=True, creationflags=LOW)
    if done.returncode:
        return [f'the table of shapes does not build:\n{done.stderr[-3000:]}']
    ran = subprocess.run([str(exe)], capture_output=True, text=True, creationflags=LOW)
    lines = ran.stdout.strip().splitlines()
    print(f'table of shapes: {sum(line.startswith("ok") for line in lines)} checks ok, ' + (lines[-1] if lines else 'no output'))
    return [] if ran.returncode == 0 else [line for line in lines if line.startswith('FAILED')] or ['the table of shapes test failed']


def run(exe: Path, runs: int, cycles: int, seed: int, mode: int, focus: int) -> tuple[int, str]:
    done = subprocess.run([str(exe), str(runs), str(cycles), str(seed), str(mode), str(focus)], capture_output=True, text=True, creationflags=LOW)
    text = done.stdout.strip()
    return done.returncode, text


def drive_check(work: Path, core: Path, runs: int, seed: int) -> list[str]:
    """The drive's 6502 against Peddle, stopped at random, then its deliberately wrong versions."""
    def bench(exe: Path, *arguments) -> tuple[int, str]:
        done = subprocess.run([str(exe), *map(str, arguments)], capture_output=True, text=True, creationflags=LOW)
        return done.returncode, done.stdout.strip()

    failed = []
    text = c64_drive_forms.generate()
    exe = build(work, core, text, 'drive', 'drive_bench', 'drive_ops.inc')
    for label, arguments in (('focused', (runs, 40, seed, 1)), ('free-running', (300, 20000, seed + 100, 0))):
        code, output = bench(exe, *arguments)
        print(f'drive 6502, {label}: {output.splitlines()[-1] if output else "no output"}')
        if code:
            failed.append(f'drive 6502, {label}')
            print(output[-3000:])
    for number, (name, old, new) in enumerate(DRIVE_CONTROLS):
        if old not in text:
            failed.append(f'drive control {name}: the text to change is not in the generated code any more')
            continue
        code, _ = bench(build(work, core, text.replace(old, new), f'drive-control{number}', 'drive_bench', 'drive_ops.inc'), runs, 40, seed, 1)
        print(f'drive control, {name}: {"caught" if code else "NOT CAUGHT"}')
        if not code:
            failed.append(f'drive control {name} was not caught')
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--runs', type=int, default=25600, help='focused runs (all 256 opcodes in turn); default 25,600')
    parser.add_argument('--free', type=int, default=300, help='free-running random programs of --cycles cycles')
    parser.add_argument('--cycles', type=int, default=4000)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--core', help='a staged core folder (default: the newest under .build/c64)')
    parser.add_argument('--work', help='a folder for the builds (default: a temporary one, removed afterwards)')
    args = parser.parse_args()
    core = staged_core(args.core)
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix='rr-c64-cpu-'))
    failed = []
    try:
        failed += shapes_check(work)
        print(f'core: {core}')
        print(f'differences from the hardware that the generated code keeps on purpose (Peddle\'s): {len(c64_cpu_forms.PEDDLE_DIFFERENCES)}')
        for line in c64_cpu_forms.PEDDLE_DIFFERENCES:
            print(f'  - {line}')
        text = c64_cpu_forms.generate(True)
        exe = build(work, core, text, 'real')
        for mode, label in ((3, 'no lines'), (2, 'RDY only'), (1, 'IRQ and NMI only'), (0, 'RDY, IRQ and NMI')):
            code, output = run(exe, args.runs, 90, args.seed, mode, 1)
            print(f'focused, {label}: {output.splitlines()[-1] if output else "no output"}')
            if code:
                failed.append(f'focused, {label}')
                print(output[-3000:])
        code, output = run(exe, args.free, args.cycles, args.seed + 100, 0, 0)
        print(f'free-running, RDY, IRQ and NMI: {output.splitlines()[-1] if output else "no output"}')
        if code:
            failed.append('free-running')
            print(output[-3000:])
        for number, (name, old, new) in enumerate(CONTROLS):
            if text.count(old) < 1:
                failed.append(f'control {name}: the text to change is not in the generated code any more')
                print(f'control FAILED, the text to change is gone: {name}')
                continue
            wrong = build(work, core, text.replace(old, new), f'control{number}')
            # One instruction at a time, then whole programs: an interrupt's entry comes after the first instruction.
            caught = run(wrong, args.runs, 90, args.seed, 0, 1)[0] != 0 or run(wrong, args.free, args.cycles, args.seed + 100, 0, 0)[0] != 0
            print(f'control, {name}: {"caught" if caught else "NOT CAUGHT"}')
            if not caught:
                failed.append(f'control {name} was not caught')
        failed += drive_check(work, core, args.runs, args.seed)
        failed += bus_test.check(work, core, compiler())
    finally:
        if not args.work:
            shutil.rmtree(work, ignore_errors=True)
    if failed:
        print('FAILED: ' + '; '.join(failed))
        return 1
    print('PASSED: the generated code (the 6510 and the drive\'s 6502) and Peddle make the same bus accesses at the same clocks and end every instruction in the same state, with the lines at random; '
          'the two together make the same frames and the same states.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
