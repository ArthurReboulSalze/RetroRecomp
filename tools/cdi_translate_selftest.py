"""ROM-free check of the translated CD-i code (retrorecomp/cdi_translate.py): every opcode it translates against the pinned machine's own handler.

Each opcode becomes a region of one instruction, with extension words drawn from a fixed seed, and runs on many random states of the machine (registers, flags, supervisor or user,
operands in RAM, in ROM, at the ends of a bank, odd, in a device, beyond the 24 bits; the display on or off), through the dispatch a game has. The region is then undone and
the machine runs the same instruction: registers, flags, program counter, clocks with their wait states and every byte written must be equal, and a region that
was left must have changed nothing (native/cdi_machine/cdi_regions_check.inc).

It also proves that it can fail: four translations made wrong on purpose must each be found.

    python tools/cdi_translate_selftest.py [--states 48] [--variants 2] [--every 1]

It needs the pinned engine (fetched as a conversion does) and a compiler, no ROM and no disc. It says nothing about a real SCC68070: the reference is the machine's interpreter.
Nothing is written outside .build/cdi-translate-selftest."""
from __future__ import annotations

import argparse
import collections
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORK = ROOT / '.build/cdi-translate-selftest'
FILLER = b'\x4a\xfc' * 12              # ILLEGAL: a region stops before it
TURNS = 6                           # an opcode whose operands never were plain memory is drawn again
# (what is made wrong, the opcodes, the text, the wrong text).
WRONG = (('the extend flag of ADD', (0xD041,), 'C = X =', 'C ='), ('the clocks of MOVE', (0x3001,), 'u += 1793', 'u += 2049'),
         ('the carry of a shift', (0xE248,), 'C = X = h1 >> 0 & 1;', 'C = X = h1 >> 1 & 1;'), ('a missing store', (0x3081,), 'rr_put2(', '(void)('))

MAIN = '''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cdi.h"
#include "cdi_machine.h"
#include "cdi_steps.h"
#include "cdi_regions.h"
int rr_cdi_translate_check(cdi *m, int states, uint16_t *ran);
extern unsigned long long rr_check_regions, rr_check_different;
int main(int argc, char **argv) {
    if (argc == 3 && !strcmp(argv[1], "--handlers")) {
        FILE *f = fopen(argv[2], "wb");
        for (int op = 0; f && op < 65536; op++) fprintf(f, "%s\\n", rr_cdi_handler(op));
        return !f || fclose(f);
    }
    static uint8_t rom[0x80000];
    for (int i = 0; i < 0x80000; i++) rom[i] = (uint8_t)(i * 2654435761u >> 24);
    memcpy(rom, "\\0\\0\\x40\\0\\0\\x40\\x20\\0", 8);
    cdi *m = cdi_create(rom, sizeof rom);
    if (!m) return 8;
    rr_cdi_start(m, 0);
    cdi_reset(m);
    uint16_t *ran = calloc((size_t)rr_region_count + 1, sizeof *ran);
    const int never = rr_cdi_translate_check(m, atoi(argv[1]), ran);
    for (int n = 0; n < rr_region_count; n++) printf("ran %d %u\\n", n, ran[n]);
    printf("regions %d, never ran %d, compared %llu, different %llu\\n", rr_region_count, never, rr_check_regions, rr_check_different);
    return rr_check_different != 0;
}
'''


def extension(draw: random.Random) -> int:
    """A word after an opcode: often the half of an address in memory or a small displacement, sometimes anything."""
    return draw.choice((draw.randrange(0, 8), draw.randrange(0x20, 0x28), 2 * draw.randrange(0x800, 0x3F00), 2 * draw.randrange(0, 32),
                        draw.randrange(0, 0x10000) & 0xF87E, draw.randrange(0, 0x10000)))


def regions(handlers: list[str], variants: int, every: int, only=None, turn: int = 0):
    """(the regions, the handler of each, the opcodes that are the machine's by handler), for the opcodes of `only` when there is one. The words of an opcode depend on its
    number and on the turn only."""
    from retrorecomp.cdi_codegen import words_of
    from retrorecomp.cdi_translate import Region
    found, names, left = [], [], collections.Counter()
    for opcode in range(65536):
        if handlers[opcode] == 'op_illegal' or opcode * 40503 % 65536 * every >= 65536:            # one in N, over all the modes and registers
            continue
        if only is not None and opcode not in only:
            continue
        draw, done = random.Random(opcode + 65536 * turn), 0
        for _ in range(8 * variants):
            count = words_of(opcode, handlers[opcode])
            code = b''.join(word.to_bytes(2, 'big') for word in (opcode, *(extension(draw) for _ in range(count - 1)))) + FILLER
            region = Region(code, 0, handlers)
            if len(region.instructions) == 1:
                found.append(region)
                names.append(handlers[opcode])
                done += 1
                if done == variants or count == 1:
                    break
        if not done:
            left[handlers[opcode]] += 1
    return found, names, left


def prepare(project: Path) -> None:
    """The adapted engine and the checks, in a project of their own."""
    from retrorecomp import cdi_codegen, cdi_engine
    from retrorecomp.conversion_common import write_if_changed
    machine = project / 'machine'
    cdi_engine.stage(cdi_engine.source(), machine)
    for name in ('native/cdi_machine/cdi_regions_check.inc', 'native/cdi_translate_checks.inc', 'native/disc_pack.c', 'native/disc_pack.h'):
        write_if_changed(machine / Path(name).name, (ROOT / name).read_bytes())
    from retrorecomp import disc_pack
    disc_pack.stage_decoder(machine)
    text = (machine / 'cdi.c').read_text(encoding='utf-8')
    write_if_changed(machine / 'cdi_checked.c', (text + '\n#include "cdi_translate_checks.inc"\n').encode('utf-8'))
    (project / 'g').mkdir(exist_ok=True)
    cdi_codegen.write_steps(project / 'g', (), [''] * 65536)
    write_if_changed(project / 'main.c', MAIN.encode('ascii'))
    sources = ' '.join(f'machine/{name}' for name in (*(n for n in cdi_engine.SOURCES if n != 'cdi.c'), *cdi_engine.OWN_SOURCES)) + ' machine/cdi_checked.c machine/disc_pack.c machine/zstddeclib.c'
    write_if_changed(project / 'CMakeLists.txt', f'''cmake_minimum_required(VERSION 3.16)
project(cdi_translate_checks C)
set(CMAKE_C_STANDARD 11)
file(GLOB RR_G CONFIGURE_DEPENDS "${{CMAKE_CURRENT_SOURCE_DIR}}/g/*.c")
add_executable(checks main.c {sources} ${{RR_G}})
target_include_directories(checks PRIVATE machine)
target_compile_definitions(checks PRIVATE RR_CDI_CHECK)
target_compile_options(checks PRIVATE -O1 -w)
if(NOT WIN32)
  target_link_libraries(checks PRIVATE m)
endif()
'''.encode('ascii'))


def build(project: Path) -> Path:
    from retrorecomp import core
    from retrorecomp.platforms import build_executable, cmake_target_args
    cmake, generator = core.toolchain()
    core.run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    core.run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', core.build_jobs()], log=project / 'build.log', timeout=3600)
    return build_executable(project / 'build', 'checks')


def check(exe: Path, states: int) -> tuple[int, list[int], list[str]]:
    result = subprocess.run([str(exe), str(states)], capture_output=True, text=True)
    lines = result.stdout.splitlines()
    return result.returncode, [int(line.split()[2]) for line in lines if line.startswith('ran ')], [line for line in lines if not line.startswith('ran ')]


def main() -> int:
    from retrorecomp import cdi_codegen, cdi_translate
    from retrorecomp.toolchain import suffix
    options = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    options.add_argument('--states', type=int, default=48)
    options.add_argument('--variants', type=int, default=2)
    options.add_argument('--every', type=int, default=1, help='one opcode in N (a shorter check)')
    options = options.parse_args()
    project = WORK / ('p' + suffix())
    project.mkdir(parents=True, exist_ok=True)
    prepare(project)
    cdi_translate.write_regions(project / 'g', ())
    table = project / 'handlers.txt'
    subprocess.run([str(build(project)), '--handlers', str(table)], check=True)
    handlers = cdi_codegen.read_handlers(table)
    # First the translations made wrong on purpose: each must be found, and the same ones right must pass.
    draws, _, _ = regions(handlers, 1, 1)
    chosen = [region for region in draws if int.from_bytes(region.raw[:2], 'big') in {opcode for _, opcodes, _, _ in WRONG for opcode in opcodes}]
    cdi_translate.write_regions(project / 'g', chosen)
    code, ran, told = check(build(project), options.states)
    if code or len(ran) != len(WRONG) or not all(ran):
        print('FAIL: the four opcodes of the control do not pass when they are right', told)
        return 1
    source = project / 'g/rr_cdi_regions0.c'
    right = source.read_text(encoding='ascii')
    for what, _, old, new in WRONG:
        if old not in right:
            print(f'FAIL: the control « {what} » no longer finds its text')
            return 1
        source.write_text(right.replace(old, new), encoding='ascii', newline='\n')
        code, _, told = check(build(project), options.states)
        if code != 1:
            print(f'FAIL: a wrong translation was not found: {what}', told)
            return 1
        print(f'control: {what}, made wrong, is found')
    states, per_handler, waiting = collections.Counter(), collections.Counter(), None
    for turn in range(TURNS):
        found, names, left = regions(handlers, options.variants * (1 + 3 * bool(turn)), options.every, waiting, turn)
        unique = {}
        for region, name in zip(found, names):
            unique.setdefault(region.raw, (region, name))
        if not turn:
            everything = sum(left.values()) + len({region.raw[:2] for region in found})
            print(f'{everything} opcodes; left to the machine: {dict(left)}', flush=True)
        cdi_translate.write_regions(project / 'g', found)
        code, ran, told = check(build(project), options.states)
        print('\n'.join(told), flush=True)
        if code or len(ran) != len(unique):
            print('FAIL')
            return 1
        for (region, name), count in zip(unique.values(), ran):
            states[int.from_bytes(region.raw[:2], 'big')] += count
            per_handler[name] += count
        waiting = {opcode for opcode, count in states.items() if not count}
        if not waiting:
            break
    print(f'{len(states)} opcodes translated, {sum(states.values())} states compared, by handler: {dict(per_handler)}')
    if waiting:
        print('FAIL: translated opcodes no state ran:', [(f'{opcode:04x}', handlers[opcode]) for opcode in sorted(waiting)][:40])
        return 1
    print('PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
