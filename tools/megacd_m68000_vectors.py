"""The Mega-CD's 68000 interpreter against independent vectors (gate G10: evidence only; no ROM, no BIOS, no window).

    python -B tools/megacd_m68000_vectors.py [--engine CHECKOUT] [--work FOLDER] [--write FILE]

The vectors are the repository's own: selections of SingleStepTests/m68000 (MIT, made with MAME's microcoded 68000: 85 instruction groups, the shifts, the exceptions, the
variable multiplications and divisions) and a few authored ones (`FIXTURES`). Each runs once through `segacd_m68k_floor_step` of the pinned engine, with the project's corrections, on a flat 24-bit memory. Three things are compared
and counted apart:

* **state**: the registers, both stacks, the flags the manual defines (the fixture's mask), the next program counter and every byte the vector names;
* **clocks**: the instruction's own total;
* **writes**: the bytes written anywhere else than where the vector says.

What it shows: the interpreter both 68000 of a Mega-CD game fall back to, and from whose text the native steps are made (`megacd_build.step_body`; the conversions compare
those with it at every frame). What it does not: the order and the clock of the bus transactions, the prefetch queue, the exceptions of an odd address
(the project's own, checked by `megacd_machine_selftest.py`) and silicon: the vectors are a software model.

The exit code is 0 when the differences are exactly the ones `KNOWN` names.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# group -> (vectors whose state differs, vectors whose clocks differ): what the pinned engine is known to do, with its reason in docs/MEGACD.md.
KNOWN: dict[str, tuple[int, int]] = {}
FIXTURES = ('m68k-groups/cases.json', 'm68k-shifts/cases.json', 'md-prefetch/cases.json', 'md-prefetch/authored.json', 'md-exceptions/cases.json')
REGISTERS = [f'd{n}' for n in range(8)] + [f'a{n}' for n in range(7)]
HARNESS = r'''/* One vector a line: the state before, the bytes of memory; the state after comes back, then every byte written. */
#include "m68k_floor.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint8_t memory[1u << 24];
static struct { uint32_t at; uint8_t before; } wrote[256];
static unsigned writes;
static void put(uint32_t a, uint8_t v) {
    a &= 0xffffff;
    if (writes < 256) { wrote[writes].at = a; wrote[writes++].before = memory[a]; }
    memory[a] = v;
}
static M68kStepBusResult read8(void *u, uint32_t a, uint8_t *v) { (void)u; *v = memory[a & 0xffffff]; return M68K_BUS_OK; }
static M68kStepBusResult read16(void *u, uint32_t a, uint16_t *v) {
    (void)u; a &= 0xfffffe; *v = (uint16_t)(memory[a] << 8 | memory[a + 1]); return M68K_BUS_OK;
}
static M68kStepBusResult write8(void *u, uint32_t a, uint8_t v) { (void)u; put(a, v); return M68K_BUS_OK; }
static M68kStepBusResult write16(void *u, uint32_t a, uint16_t v) { (void)u; put(a, (uint8_t)(v >> 8)); put(a + 1, (uint8_t)v); return M68K_BUS_OK; }
static int wait_bus(void *u, uint32_t a, int w) { (void)u; (void)a; (void)w; return 0; }
static void nothing(void *u) { (void)u; }
static uint32_t next(void) { unsigned v; if (scanf("%u", &v) != 1) exit(3); return v; }
int main(void) {
    static struct { uint32_t at; uint8_t before; } loaded[256];
    for (unsigned count = next(); count; --count) {
        M68kStepContext c;
        M68kStepBus bus = {read8, read16, write8, write16, read16, wait_bus, 0, nothing};
        m68k_step_init(&c, &bus, 0);
        for (int n = 0; n < 8; ++n) c.state.regs.D[n] = next();
        for (int n = 0; n < 7; ++n) c.state.regs.A[n] = next();
        const uint32_t usp = next(), ssp = next(), sr = next(), pc = next();
        unsigned bytes = next();
        if (bytes > 256) return 4;
        for (unsigned n = 0; n < bytes; ++n) { uint32_t at = next(), v = next(); loaded[n].at = at; loaded[n].before = memory[at]; memory[at] = (uint8_t)v; }
        c.state.regs.SR = (uint16_t)sr; c.state.regs.USP = usp; c.state.ssp = ssp;
        c.state.regs.A[7] = sr & 0x2000 ? ssp : usp;
        c.state.regs.PC = pc;
        writes = 0;
        const int result = (int)segacd_m68k_floor_step(&c);
        const int supervisor = (c.state.regs.SR & 0x2000) != 0;
        printf("%d", result);
        for (int n = 0; n < 8; ++n) printf(" %u", (unsigned)c.state.regs.D[n]);
        for (int n = 0; n < 7; ++n) printf(" %u", (unsigned)c.state.regs.A[n]);
        printf(" %u %u %u %u %u %u", (unsigned)(supervisor ? c.state.regs.USP : c.state.regs.A[7]), (unsigned)(supervisor ? c.state.regs.A[7] : c.state.ssp),
               (unsigned)c.state.regs.SR, (unsigned)c.state.regs.PC, (unsigned)c.state.cycles, writes);
        for (unsigned n = 0; n < writes; ++n) printf(" %u %u", (unsigned)wrote[n].at, (unsigned)memory[wrote[n].at]);
        putchar('\n');
        while (writes) { --writes; memory[wrote[writes].at] = wrote[writes].before; }
        while (bytes) { --bytes; memory[loaded[bytes].at] = loaded[bytes].before; }
    }
    return 0;
}
'''


def line(test: dict) -> str:
    """The vector's `pc` is two words past the instruction: the prefetch queue is full."""
    start = test['initial']
    numbers = [start[name] for name in REGISTERS] + [start['usp'], start['ssp'], start['sr'], (start['pc'] - 4) & 0xFFFFFF, len(start['ram'])]
    return ' '.join(str(n) for n in numbers + [value for pair in start['ram'] for value in pair])


def compare(test: dict, got: list[int]) -> list[str]:
    """What differs: 'state', 'clocks', 'writes'."""
    want, differences = test['final'], []
    registers = got[1:16]
    usp, ssp, sr, pc, clocks, count = got[16:22]
    writes = {got[22 + 2 * n]: got[23 + 2 * n] for n in range(count)}
    mask = test.get('sr_mask', 0xFFFF)
    # A STOP that stops has fetched nothing ahead: the vector's program counter is already the next instruction's.
    ahead = 0 if test['group'].endswith(' STOP') and test['initial']['sr'] & 0x2000 else 4
    memory = {at: value for at, value in test['initial']['ram']} | writes
    if (got[0] != 0 or registers != [want[name] for name in REGISTERS] or (usp, ssp) != (want['usp'], want['ssp']) or (sr ^ want['sr']) & mask or
            pc & 0xFFFFFF != (want['pc'] - ahead) & 0xFFFFFF or any(memory.get(at, 0) != value for at, value in want['ram'])):
        differences.append('state')
    if clocks != test.get('length', test.get('cycles')):
        differences.append('clocks')
    if set(writes) - {at for at, _value in want['ram']}:
        differences.append('writes')
    return differences


def build(engine: Path, work: Path) -> Path:
    from retrorecomp import megacd_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args
    copy = megacd_engine.stage(engine, work)
    (work / 'vectors.c').write_text(HARNESS, encoding='utf-8', newline='\n')
    sources = ' '.join(f'"{(copy / name).as_posix()}"' for name in (
        'runner/cd/m68k_floor.c', f'{megacd_engine.GENESIS}/recompiler/src/rom_parser.c', *(f'{megacd_engine.M68K}/{name}' for name in (
        'runtime/m68k_step.c', 'common/m68k_decoder.c', 'common/m68k_validator.c', 'common/m68k_timing.c'))))
    includes = ' '.join(f'"{(copy / name).as_posix()}"' for name in megacd_engine.INCLUDES)
    (work / 'CMakeLists.txt').write_text(f'cmake_minimum_required(VERSION 3.20)\nproject(MegaCdVectors C)\nset(CMAKE_C_STANDARD 11)\nadd_executable(vectors vectors.c {sources})\n'
                                         f'target_include_directories(vectors PRIVATE {includes})\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', work, '-B', work / 'build', '-G', generator, '-DCMAKE_BUILD_TYPE=Release', *cmake_target_args()], log=work / 'build.log')
    run([cmake, '--build', work / 'build', '--config', 'Release', '--parallel', build_jobs()], log=work / 'build.log')
    return build_executable(work / 'build', 'vectors')


def main() -> int:
    from retrorecomp import megacd_engine
    from retrorecomp.core import run_process
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', type=Path, default=megacd_engine.checkout_path())
    parser.add_argument('--work', type=Path, default=ROOT / '.build/megacd-m68000-vectors')
    parser.add_argument('--write', type=Path, help='the counts and every differing vector, as JSON')
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    tests = []
    for name in FIXTURES:
        rows = json.loads((ROOT / 'tests/fixtures' / name).read_text(encoding='utf-8'))['tests']
        tests += [test | {'group': f'{name.partition("/")[0]} {test["group"]}'} for test in rows]
    program = build(args.engine, args.work)
    given = args.work / 'vectors.txt'
    given.write_text(' '.join([str(len(tests)), *map(line, tests)]), encoding='ascii')
    with given.open('rb') as stream:
        done = run_process([str(program)], stdin=stream, capture_output=True, text=True, timeout=600)
    rows = [[int(word) for word in text.split()] for text in done.stdout.splitlines()]
    if done.returncode or len(rows) != len(tests):
        print(f'the harness stopped: {done.returncode}, {len(rows)} of {len(tests)} answers')
        return 2
    by_group, listed = collections.defaultdict(collections.Counter), []
    for test, got in zip(tests, rows):
        differences = compare(test, got)
        by_group[test['group']]['vectors'] += 1
        for name in differences:
            by_group[test['group']][name] += 1
        if differences:
            listed.append({'name': test['name'], 'group': test['group'], 'differences': differences, 'result': got[0], 'clocks': [got[20], test.get('length', test.get('cycles'))],
                           'sr': [got[18], test['final']['sr'], test.get('sr_mask', 0xFFFF)]})
    total = {name: sum(counts[name] for counts in by_group.values()) for name in ('state', 'clocks', 'writes')}
    print(f'{len(tests)} vectors, {len(by_group)} groups: {total["state"]} differ in the state, {total["clocks"]} in the clocks, {total["writes"]} write somewhere else')
    found = {}
    for group, counts in sorted(by_group.items()):
        if counts['state'] or counts['clocks'] or counts['writes']:
            found[group] = (counts['state'], counts['clocks'])
            print(f'  {group:36} {counts["vectors"]:3} vectors: state {counts["state"]}, clocks {counts["clocks"]}, writes {counts["writes"]}')
    if args.write:
        args.write.write_text(json.dumps({'total': total, 'differences': listed}, indent=1) + '\n', encoding='utf-8', newline='\n')
    same = found == KNOWN and not total['writes']
    print('as known' if same else 'NOT the known differences')
    return 0 if same else 1


if __name__ == '__main__':
    raise SystemExit(main())
