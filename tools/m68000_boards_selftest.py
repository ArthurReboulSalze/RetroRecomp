"""Checks of the shared 68000 piece of the arcade boards (`retrorecomp/m68000_boards.py`), no ROM. It builds C: a few minutes.

    python -B tools/m68000_boards_selftest.py [generator] [vectors] [symbols] [order] [interpreted] [forms]        (default: all)

- generator: with the CPS-1's names and memory map, it writes the CPS-1's own files (`cps1_codegen.generate_m68k`), byte for byte, work-RAM and
  graphics-RAM variants included; with an encrypted CPU, the helpers of the CPS-2.
- vectors: the pinned SingleStepTests fixtures (MIT, generated with MAME, not recorded from hardware) through an instance, plain and
  encrypted with one view, native and interpreted, by the harness of the CPS-1 (`native/cps1_vector_checks.c`). The data accesses of the two
  paths are compared too: their order and number, which the CPS-1's harness does not see.
- symbols: every external symbol of every instance, defined or used, carries the instance's name or is a C library function.
- order: random authored programs on three CPUs (`native/m68000_board_checks.c`) against a model written apart.
- interpreted: the same programs on instances built without any generated step, and their symbols.
- forms: every instruction form of Musashi's 68000 table from random states, native against interpreted (`native/m68000_board_forms_checks.c`).

What it shows: CPU behaviour against an oracle made with MAME, and that the scheduler keeps its own rule. It says nothing about a real
board, its bus waits, or a game.
"""
from __future__ import annotations

import json
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import cps1_codegen, m68000_boards as boards  # noqa: E402
from retrorecomp.conversion_common import replace_counted  # noqa: E402
from retrorecomp.core import run, toolchain  # noqa: E402
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args  # noqa: E402
from tools import cps1_vector_selftest as vectors  # noqa: E402

WORK = ROOT / '.build' / 'm68000-boards-selftest'
CMAKE = '''cmake_minimum_required(VERSION 3.20)
project(M68000Boards C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
'''


def build(project: Path, target: str) -> Path:
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--target', target, '--parallel', build_jobs()],
        log=project / 'build.log', timeout=3600)
    return build_executable(project / 'build', target)


# ---------------------------------------------------------------- generator

CPS1_REGIONS = (boards.CodeRegion('rom', 1, 0x400000, swept=True),
                boards.CodeRegion('ram', 3, 0x10000, base=0xff0000),
                boards.CodeRegion('gfx', 4, 0x30000, base=0x900000, dense=False))
CPS1_NAMING = boards.Naming('rr_cps1', 'RrCps1NativeStep', 'cps1_native.h', 'cps1', swept_constant='RR_CPS1_CODE_ROM', dispatcher=False)


def cps1_bodies(source: str) -> dict:
    """The CPS-1's one override: RESET is unconnected there, so its body has no hook."""
    bodies = boards.instruction_bodies(source, 'rr_cps1', corrected=False)
    bodies['MN_RESET'] = bodies['MN_RESET'].replace('        rr_cps1_reset_instruction();\n', '')
    return bodies


def generator_check() -> list[str]:
    """The files the two generators write from the same code: the vectors' program and observed RAM code of every kind."""
    problems = []
    _, program, fixture = vectors.cases_header('md-exceptions')
    program = program[:0x40000]
    rng = random.Random(68000)
    records = {'ram': [], 'gfx': []}
    for test in fixture['tests'] + json.loads((ROOT / 'tests/fixtures/m68k-groups/cases.json').read_text(encoding='utf-8'))['tests'][:600]:
        memory = dict(test['initial']['ram'])
        pc = test['initial']['pc'] - 4
        data = bytes(memory.get(pc + i, 0) for i in range(rng.choice((2, 4, 8, 16))))
        records['ram'].append({'offset': rng.randrange(0, 0x7ff0) * 2, 'words': data.hex()})
        records['gfx'].append({'offset': rng.randrange(0, 0x17ff0) * 2, 'words': data.hex()})
    # Relative branches and an absolute call, whose targets depend on the address.
    for offset, words in ((0xfff0, '6010'), (0x100, '6100fff0'), (0x102, '51cffffa'), (0x104, '66fe'), (0x106, '4eb900ff0200'), (0x108, '4eba0010'),
                          (0x10a, '41fa0020'), (0x10c, '6600'), (0x10e, 'ffff')):
        records['ram'].append({'offset': offset, 'words': words})
        records['gfx'].append({'offset': offset, 'words': words})
    for kind in ('cps1', 'cps2'):
        mine, theirs = WORK / 'generator' / f'{kind}-boards', WORK / 'generator' / f'{kind}-codegen'
        for folder in (mine, theirs):
            folder.mkdir(parents=True, exist_ok=True)
        if kind == 'cps2':
            (theirs / 'board').mkdir(exist_ok=True)
            (theirs / 'board' / 'board.txt').write_text('cps1-board 1\nmachine cps2\n', encoding='ascii', newline='\n')
        expected = cps1_codegen.generate_m68k(theirs, program, records['ram'], records['gfx'])
        got = boards.generate_steps(mine, CPS1_NAMING, CPS1_REGIONS, {'rom': program}, records, limit=4096,
                                    encrypted=kind == 'cps2', bodies_of=cps1_bodies)
        names = sorted(p.relative_to(theirs).as_posix() for p in (*theirs.glob('steps/*.c'), *theirs.glob('cps1_*'), theirs / 'm68k_decoder.h', theirs / 'rom_parser.h'))
        if len(names) < 20:
            problems.append(f'{kind}: only {len(names)} files to compare')
        for name in names:
            if not (mine / name).is_file() or (mine / name).read_bytes() != (theirs / name).read_bytes():
                problems.append(f'{kind}: {name} differs from the CPS-1 generator')
        counts = (got['guarded_variants']['ram'], got['guarded_variants']['gfx'], got['unique_descriptors'], got['structural_bodies'])
        if counts != (expected['guarded_ram_variants'], expected['guarded_gfx_variants'], expected['unique_descriptors'], expected['structural_bodies']):
            problems.append(f'{kind}: the counts differ ({counts})')
        if min(counts) < 100:
            problems.append(f'{kind}: too little RAM code was compared ({counts})')
        print(f'generator {kind}: {len(names)} files compared, {counts[0]} + {counts[1]} RAM variants, {counts[2]} descriptors, {counts[3]} forms')
    return problems


# ---------------------------------------------------------------- vectors

SHIM = '''/* The CPS-1's vector harness on an instance of m68000_boards: the same checks, another runner. Generated by tools/m68000_boards_selftest.py. */
#pragma once
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "m68000_board_instance.h"
RR_BOARD_CPU_ENCRYPTED(0)
#define NULL_CONTEXT 0
typedef enum { M68K_REG_D0=0, M68K_REG_A0=8, M68K_REG_USP=16, M68K_REG_ISP=17, M68K_REG_SR=18, M68K_REG_PC=19 } m68k_register_t;
#define M68K_INT_ACK_AUTOVECTOR RR_BOARD_AUTOVECTOR
#define RR_CPS1_CODE_ROM 1u
#define M68K_CPU_TYPE_68000 1
#define rr_cps1_native_instructions (*rr_bd0_ops.native_instructions)
#define rr_cps1_force_reference (*rr_bd0_ops.force_reference)
#define m68k_init rr_bd0_ops.init
#define m68k_set_cpu_type(x) ((void)0)
#define m68k_pulse_reset rr_bd0_ops.reset
#define m68k_set_reg(r,v) rr_bd0_ops.set_reg((unsigned)(r),(v))
#define m68k_get_reg(c,r) rr_bd0_ops.reg((unsigned)(r))
int shim_execute(int budget);
#define m68k_execute shim_execute
'''
SHIM_SOURCE = '''#include "m68k.h"
#undef m68k_execute
unsigned m68k_read_memory_8(unsigned),m68k_read_memory_16(unsigned);
void m68k_write_memory_8(unsigned,unsigned),m68k_write_memory_16(unsigned,unsigned);
const uint8_t *rr_cps1_code_bytes(uint32_t,uint32_t*,uint32_t*,unsigned*);
int rr_cps1_code_word(uint32_t,uint16_t*);
int cps1_m68k_int_ack(int);
void rr_cps1_note_instruction(uint32_t,int);
/* The data accesses of the last run of each path (0 native, 1 interpreted). The interpreter reads its instruction stream through the same
 * bus when the CPU is plain: those reads are told apart by their address, the instruction's own words. */
typedef struct {uint32_t address,value;char kind;} Access;
static Access logs[2][64];static unsigned counts[2];static uint32_t code_start;static unsigned differences,compared,shown;static int logging;
static void note(char kind,uint32_t a,uint32_t v) {
    const int path=rr_cps1_force_reference;
    if(!logging)return;
    if((kind=='r') && a>=code_start && a<code_start+10u)return;
    if(counts[path]<64)logs[path][counts[path]]=(Access){a,v,kind};
    ++counts[path];
}
uint8_t rr_bd0_bus_read8(uint32_t a) {uint8_t v=(uint8_t)m68k_read_memory_8(a);note('b',a,v);return v;}
uint16_t rr_bd0_bus_read16(uint32_t a) {uint16_t v=(uint16_t)m68k_read_memory_16(a);note('r',a,v);return v;}
void rr_bd0_bus_write8(uint32_t a,uint8_t v) {note('B',a,v);m68k_write_memory_8(a,v);}
void rr_bd0_bus_write16(uint32_t a,uint16_t v) {note('W',a,v);m68k_write_memory_16(a,v);}
int rr_bd0_code_location(uint32_t a,RrBoardCode *c) {return (c->bytes=rr_cps1_code_bytes(a,&c->region,&c->offset,&c->available))!=NULL;}
int rr_bd0_live_word(uint32_t a,uint16_t *w) {return rr_cps1_code_word(a,w);}
int rr_bd0_int_ack(int level) {return cps1_m68k_int_ack(level);}
void rr_bd0_reset_instruction(void) {}
void rr_bd0_note_interpreted(uint32_t pc) {rr_cps1_note_instruction(pc,0);}
#if ENCRYPTED
uint16_t rr_bd0_fetch16(uint32_t a) {return (uint16_t)m68k_read_memory_16(a);}
uint8_t rr_bd0_fetch_relative8(uint32_t a) {return (uint8_t)m68k_read_memory_8(a);}
uint16_t rr_bd0_fetch_relative16(uint32_t a) {return (uint16_t)m68k_read_memory_16(a);}
void rr_bd0_state_compare(unsigned v,unsigned r) {(void)v;(void)r;}
void rr_bd0_state_rte(void) {}
void rr_bd0_state_reset(void) {}
#endif
static void report(void) {fflush(stdout);fprintf(stderr,"ACCESSES compared %u different %u\\n",compared,differences);}
int shim_execute(int budget) {
    static int registered,calls;
    if(!(calls++&1))return rr_bd0_ops.run(budget);      /* the harness spends the clocks of a reset before each vector */
    const int path=rr_cps1_force_reference;
    if(!registered) {registered=1;atexit(report);}
    const uint32_t pc=m68k_get_reg(0,M68K_REG_PC)&0xffffffu;
    code_start=pc;counts[path]=0;
    const unsigned word=m68k_read_memory_16(pc);
    logging=1;
    const int clocks=rr_bd0_ops.run(budget);
    logging=0;
    if(!path)return clocks;
    ++compared;
    int equal=counts[0]==counts[1] && counts[0]<=64;
    for(unsigned i=0;equal && i<counts[0];++i)
        equal=logs[0][i].kind==logs[1][i].kind && logs[0][i].address==logs[1][i].address && logs[0][i].value==logs[1][i].value;
    if(!equal) {
        ++differences;
        if(shown++<4000) {
            fprintf(stderr,"ACCESS %04x native",word);
            for(unsigned i=0;i<counts[0] && i<64;++i)fprintf(stderr," %c%06x",logs[0][i].kind,logs[0][i].address);
            fprintf(stderr," | interpreted");
            for(unsigned i=0;i<counts[1] && i<64;++i)fprintf(stderr," %c%06x",logs[1][i].kind,logs[1][i].address);
            fprintf(stderr,"\\n");
        }
    }
    return clocks;
}
'''


def vectors_check(names=vectors.FIXTURES + (vectors.GROUPS,)) -> list[str]:
    problems = []
    harness = (ROOT / 'native/cps1_vector_checks.c').read_text(encoding='utf-8')
    error = lambda missing: ValueError('native/cps1_vector_checks.c changed: ' + missing)      # noqa: E731
    harness = replace_counted(harness, 'extern uint64_t rr_cps1_native_instructions;\n', '', error=error)
    for encrypted in (False, True):
        for name in names:
            header, program, fixture = vectors.cases_header(name)
            project = WORK / 'vectors' / (name + ('-encrypted' if encrypted else ''))
            (project / 'shim').mkdir(parents=True, exist_ok=True)
            cpu = (boards.BoardCpu(0, (boards.CodeRegion('rom', 1, len(program), swept=True),), encrypted=encrypted),)
            boards.stage(project, cpu)
            boards.generate(project, cpu, {0: {'rom': program}})
            for file, text in (('shim/m68k.h', SHIM), ('shim/cps1_native.h', '#pragma once\n#include "m68k.h"\n'), ('shim/vector_fixture.h', header),
                               ('shim/shim.c', f'#define ENCRYPTED {int(encrypted)}\n' + SHIM_SOURCE), ('shim/checks.c', harness)):
                boards.write_changed(project / file, text)
            boards.write_changed(project / 'CMakeLists.txt', CMAKE + boards.cmake(cpu) +
                                 'add_executable(checks shim/checks.c shim/shim.c)\ntarget_include_directories(checks PRIVATE shim .)\n'
                                 'target_link_libraries(checks PRIVATE m68000_cpu0)\n')
            output = run([build(project, 'checks')])
            result = json.loads(next(line for line in output.splitlines() if line.startswith('{')))
            result.update(fixture=name, source=fixture['source'], revision=fixture['revision'], scope=fixture['scope'], excluded=fixture['excluded'])
            accesses = re.search(r'ACCESSES compared (\d+) different (\d+)', output)
            compared, different = map(int, accesses.groups()) if accesses else (0, -1)
            label = 'encrypted ' if encrypted else 'plain '
            print(label + vectors.summary(result) + f'; data accesses compared {compared}, different {different}')
            problems += [f'{label}{name}: {text}' for text in vectors.machine_problems(result)]
            if compared < result['cases'] or different:
                problems.append(f'{label}{name}: the two paths make different data accesses on {different} vectors of {compared} compared')
                problems += [line for line in output.splitlines() if line.startswith('ACCESS ')][:12]
    return problems


# ---------------------------------------------------------------- symbols

# Outside an instance: the C library and what the compiler itself calls.
LIBRARY = re.compile(r'(__imp_)?_{0,2}(setjmp|longjmp|sigsetjmp|exit|abort|fprintf|fflush|fwrite|printf|memcpy|memset|memmove|sqrt|acrt_iob_func|stderr|'
                     r'chkstk|chkstk_ms|stack_chk_fail|stack_chk_guard)(_chk)?(@.*)?$|^__mingw|^_GLOBAL_OFFSET_TABLE_$')


def audit(symbols: list[tuple[str, str]], index: int, prefix: str = 'rr_bd') -> list[str]:
    """The external symbols (letter, name) of one instance that another instance could share."""
    prefix = f'{prefix}{index}_'
    wrong = []
    for letter, name in symbols:
        bare = name.removeprefix('.refptr.').removeprefix('__imp_')
        if not letter.isupper() or bare.startswith(prefix) or (letter == 'U' and LIBRARY.match(name)):
            continue
        if letter in 'VWR' and (LIBRARY.match(bare) or name.startswith('.refptr.') and LIBRARY.match(bare)):
            continue
        wrong.append(f'{letter} {name}')
    return sorted(set(wrong))


def nm_tool() -> Path | str:
    from retrorecomp.toolchain import tools_directory
    for name in ('llvm-nm.exe', 'llvm-nm'):
        path = tools_directory() / 'llvm-mingw/bin' / name
        if path.is_file():
            return path
    import shutil
    found = shutil.which('llvm-nm') or shutil.which('nm')
    if not found:
        raise SystemExit('No nm to audit the symbols with.')
    return found


def symbols_check(project: Path | None = None) -> list[str]:
    project = project or order_project()
    build(project, 'checks')
    problems = []
    for index in range(3):
        library = next((project / 'build').rglob(f'libm68000_cpu{index}.a'))
        symbols = []
        for line in run([nm_tool(), '--format=posix', library]).splitlines():
            fields = line.split()
            if len(fields) >= 2 and len(fields[1]) == 1:
                symbols.append((fields[1], fields[0]))
        if len(symbols) < 200:
            problems.append(f'CPU {index}: only {len(symbols)} symbols read')
        common = [name for letter, name in symbols if letter == 'C']
        if common:
            problems.append(f'CPU {index}: tentative definitions left: {common}')
        wrong = audit(symbols, index)
        if wrong:
            problems.append(f'CPU {index}: external names without the instance prefix: ' + ', '.join(wrong))
        print(f'symbols of CPU {index}: {len(symbols)} read, {len(wrong)} unprefixed')
    return problems


# ---------------------------------------------------------------- order

CASES, CPUS, PROGRAM_BYTES, CASE_BYTES, CASE_BASE = 60, 3, 0x10000, 0x400, 0x400
HANDLERS, SMALL = 0x200, 0x300
ROUTINE = (0x5240, 0x5268, 0x0180, 0x4e75)          # ADDQ.W #1,D0 ; ADDQ.W #1,$180(A0) ; RTS, copied to the RAM at $38000
KEYS = (0x0000, 0x1357, 0x5a3c)                     # the toy cipher of CPU 2: native/m68000_board_checks.c
COMPARE_1, COMPARE_0 = (0x0c80, 0x0001, 0xffff), (0x0c80, 0x0000, 0xffff)      # CMPI.L #$0001FFFF,D0 / #$0000FFFF,D0


def random_body(rng: random.Random, cpu: int) -> list[tuple[int, ...]]:
    """Authored instructions, each a tuple of words. A0: the shared RAM, A1: the private one, A2: the board's registers."""
    n, m = (lambda: rng.randrange(7)), (lambda: rng.randrange(0, 0x80) * 2)
    choices = (
        (8, lambda: (0x3140 | n(), m())),                            # MOVE.W Dn,d(A0)
        (8, lambda: (0x3028 | n() << 9, m())),                       # MOVE.W d(A0),Dn
        (5, lambda: (0xd068 | n() << 9, m())),                       # ADD.W d(A0),Dn
        (5, lambda: (0x5268, m())),                                  # ADDQ.W #1,d(A0)
        (4, lambda: (0x4ae8, m())),                                  # TAS d(A0)
        (3, lambda: (0x42a8, m())), (3, lambda: (0x50e8, m())),      # CLR.L, ST
        (3, lambda: (0x48e9, 0x000f, m())), (3, lambda: (0x4ce8, 0x000f, m())),      # MOVEM.L D0-D3,d(A1) / d(A0),D0-D3
        (3, lambda: (0x2368, m(), m())),                             # MOVE.L d(A0),d(A1)
        (3, lambda: (0xc0c0 | n() << 9 | n(),)), (3, lambda: (0xe758 | n(),)), (2, lambda: (0x4840 | n(),)),       # MULU, ROL.W, SWAP
        (4, lambda: (0x7000 | n() << 9 | rng.randrange(256),)), (3, lambda: (0x4e71,)),       # MOVEQ, NOP
        (3, lambda: (0x7e00 | rng.randrange(1, 9), 0x5268, m(), 0x51cf, 0xfffa)),             # a DBF loop over a shared word
        (5, lambda: (0x302a | n() << 9, rng.choice((0x30, 0x32, 0x34)))),                     # MOVE.W of the clock, a counting or a waiting register
        (2, lambda: (0x202a | n() << 9, 0x34)),                      # MOVE.L: the wait, then a second read whose clock must not have moved
        (2, lambda: (0x426a, 0x32)),                                 # CLR.W of the counting register: its read counts
        (5, lambda: (0x357c, rng.choice((2, 4, 6, 7)), 2 * rng.randrange(CPUS))),                # an interrupt on a CPU, itself included
        (2, lambda: (0x357c, 1, 0x10 + 2 * rng.randrange(CPUS))),    # a halt
        (1, lambda: (0x357c, 1, 0x20 + 2 * rng.randrange(CPUS))),    # a reset pulse
        (1, lambda: (0x357c, 1, 0x50 + 2 * rng.randrange(CPUS))),    # a reset line held until the board's event releases it
        (1, lambda: (0x4e70,)), (3, lambda: (0x4e72, 0x2000)),       # RESET, STOP #$2000
        (2, lambda: (0x46fc, 0x2700, 0x357c, 4, 2 * cpu, 0x4e72, 0x2000)),      # STOP with a pending interrupt it unmasks
        (2, lambda: (0x4481, 0x4080)), (1, lambda: (0x4240, 0x003c, 0x0010, 0x4040)),         # NEG.L D1 ; NEGX.L D0, and NEGX of zero with X set
        (1, lambda: (0x7c00, 0x80c6)), (1, lambda: (0x7c00, 0x81c6)), (1, lambda: (0x7c01, 0x4186)),      # divides by zero, CHK
        (2, lambda: (0x46fc, 0x2700, 0x5268, m(), 0x46fc, 0x2000)),  # a section without interrupts
        (2, lambda: (0x46fc, 0x0000, 0x5268, m(), 0x4e42)),          # user mode, and back through TRAP #2
        (2, lambda: (0x4e41,)), (3, lambda: (0x4eb9, 0x0003, 0x8000)),       # TRAP #1, JSR to the RAM routine
        (2, lambda: (0x303a, 0x0008)),                               # MOVE.W d(PC),D0
    )
    weights = [weight for weight, _ in choices]
    body = []
    for _ in range(45):
        body.append(rng.choices([make for _, make in choices], weights)[0]())
        if cpu == 2 and rng.random() < 0.08:
            body.append(('state',))
    return body


def order_programs() -> tuple[list[bytes], list[list[int]]]:
    """(the program ROM of each CPU, the start of each case for each CPU)."""
    roms = [bytearray(b'\x4e\x71' * (PROGRAM_BYTES // 2)) for _ in range(CPUS)]
    zone = [0] * (PROGRAM_BYTES // 2)
    starts = []

    def put(cpu: int, address: int, words, state: int = 0) -> int:
        for word in words:
            roms[cpu][address:address + 2] = word.to_bytes(2, 'big')
            if cpu == 2:
                zone[address >> 1] = state
            address += 2
        return address

    for cpu in range(CPUS):
        for vector in range(2, 64):
            put(cpu, vector * 4, (0, HANDLERS + 0x60))
        put(cpu, 64 * 4, (0, HANDLERS + 0x40))                       # level 6 answers vector 64: the handler of level 6
        for vector in (5, 6):                                        # divide by zero, CHK: RTE
            put(cpu, vector * 4, (0, HANDLERS + 0xa0))
        put(cpu, HANDLERS + 0xa0, (0x4e73,), 0)
        for level in (2, 4, 6, 7):
            handler = HANDLERS + (level - 2) * 0x10
            put(cpu, (24 + level) * 4, (0, handler))
            # The interrupt handler of a level: a shared counter, then the line off (the board's register), RTE.
            put(cpu, handler, (0x5279, 0x0002, 0x0200 + 2 * level, 0x33fc, 0x0000, 0x0004, 0x0040, 0x4e73), 2)
        put(cpu, 33 * 4, (0, HANDLERS + 0x80))                       # TRAP #1
        # TRAP is not an interrupt: CPU 2 executes its handler in the state it was in, so the handler is entered in state 0 only.
        put(cpu, HANDLERS + 0x80, (0x5279, 0x0002, 0x0220, 0x4e73), 0)
        put(cpu, 34 * 4, (0, HANDLERS + 0x90))                       # TRAP #2: ORI.W #$2000,(A7) ; RTE, back in supervisor mode
        put(cpu, HANDLERS + 0x90, (0x0057, 0x2000, 0x4e73), 0)
        put(cpu, HANDLERS + 0x60, (0x60fe,), 0)
        put(cpu, SMALL, (0x46fc, 0x2000, 0x4e72, 0x2000, 0x5240, 0x60f8))      # the STOP program: back to STOP
        put(cpu, SMALL + 0x40, (0x46fc, 0x2000) + (0x4e71,) * 60 + (0x6086,))  # 60 NOPs and a branch back to them
    for case in range(CASES):
        base = CASE_BASE + case * CASE_BYTES
        starts.append([base] * CPUS)
        for cpu in range(CPUS):
            rng = random.Random(f'{case}:{cpu}')
            at = put(cpu, base, (0x41f9, 0x0002, 0x0000, 0x43f9, 0x0003, 0x0100, 0x45f9, 0x0004, 0x0000, 0x46fc, 0x2000))
            loop, state = at, 0
            for item in random_body(rng, cpu):
                if item == ('state',):
                    at = put(cpu, at, COMPARE_0 if state else COMPARE_1, state)
                    state ^= 1
                elif state and (item[-1] in (0x4e41, 0x4e42, 0x4e70) or item[0] in (0x7c00, 0x7c01)):
                    continue                                         # no TRAP (nor RESET of a neighbour) from state 1
                else:
                    at = put(cpu, at, item, state)
            if state:
                at = put(cpu, at, COMPARE_0, 1)
            at = put(cpu, at, (0x6000, (loop - at - 2) & 0xffff))
            assert at <= base + CASE_BYTES, (case, cpu, hex(at))
    starts += [[SMALL] * CPUS, [SMALL + 0x40] * CPUS, [HANDLERS + 0x60] * CPUS]
    # CPU 2's ROM holds the words encrypted with the key of the state they are executed in; the vectors are data, in the clear.
    for index, state in enumerate(zone):
        word = int.from_bytes(roms[2][index * 2:index * 2 + 2], 'big')
        if index * 2 >= 0x100:
            roms[2][index * 2:index * 2 + 2] = (word ^ KEYS[state]).to_bytes(2, 'big')
    return [bytes(rom) for rom in roms], starts


def decrypted(rom: bytes, state: int) -> bytes:
    """What CPU 2 fetches from its ROM in one state (native/m68000_board_checks.c, `fetch`)."""
    return b''.join((int.from_bytes(rom[at:at + 2], 'big') ^ KEYS[state]).to_bytes(2, 'big') for at in range(0, len(rom), 2))


def order_cpus() -> tuple:
    rom = boards.CodeRegion('rom', 1, PROGRAM_BYTES, swept=True)
    ram = boards.CodeRegion('routine', 9, 0x1000, base=0x38000)
    states = tuple(boards.CodeRegion(f'state{n}', n + 1, PROGRAM_BYTES, swept=True) for n in range(3))
    cpus = (boards.BoardCpu(0, (rom, ram)), boards.BoardCpu(1, (rom, boards.CodeRegion('routine', 9, 0x1000, base=0x38000, dense=False))),
            boards.BoardCpu(2, states + (ram,), encrypted=True))
    return cpus


def order_project(native: bool = True) -> Path:
    project = WORK / ('order' if native else 'order-interpreted')
    project.mkdir(parents=True, exist_ok=True)
    roms, starts = order_programs()
    cpus = order_cpus() if native else tuple(boards.BoardCpu(cpu.index, encrypted=cpu.encrypted, native=False) for cpu in order_cpus())
    routine = [{'offset': offset, 'words': ''.join(f'{w:04x}' for w in ROUTINE[offset // 2:])} for offset in (0, 2, 6)]
    observed = {cpu.index: {'routine': routine} for cpu in cpus}
    images = {0: {'rom': roms[0]}, 1: {'rom': roms[1]}, 2: {f'state{n}': decrypted(roms[2], n) for n in range(3)}}
    boards.stage(project, cpus)
    boards.generate(project, cpus, images, observed)

    def array(name: str, kind: str, values) -> str:
        return f'static const {kind} {name}={{' + ','.join(map(str, values)) + '};\n'
    text = (f'#define PROGRAM_BYTES {PROGRAM_BYTES}u\n#define CASES {CASES}u\n#define CPUS {CPUS}\n#define HANDLER_OTHER {HANDLERS + 0x60}u\n' +
            f'static const uint16_t case_pc[{CASES + 3}][{CPUS}]={{' + ','.join('{' + ','.join(map(str, row)) + '}' for row in starts) + '};\n' +
            f'static const uint8_t rom[{CPUS}][{PROGRAM_BYTES}]={{' + ','.join('{' + ','.join(map(str, data)) + '}' for data in roms) + '};\n' +
            array('RAM_ROUTINE[]', 'uint8_t', [byte for word in ROUTINE for byte in word.to_bytes(2, 'big')]))
    boards.write_changed(project / 'checks_programs.h', text)
    boards.write_changed(project / 'checks.c', (ROOT / 'native/m68000_board_checks.c').read_text(encoding='utf-8'))
    boards.write_changed(project / 'CMakeLists.txt', CMAKE + boards.cmake(cpus) +
                         ''.join(f'target_compile_definitions(m68000_cpu{index} PRIVATE RR_BD_VERIFY_GUARDS=1)\n' for index in range(CPUS)) +
                         'add_executable(checks checks.c)\ntarget_link_libraries(checks PRIVATE m68000_sched m68000_cpu0 m68000_cpu1 m68000_cpu2)\n')
    return project


def order_check() -> list[str]:
    try:
        output = run([build(order_project(), 'checks')], timeout=1800)
    except Exception as exc:              # noqa: BLE001 - the harness exits with 1 and prints its failures
        return ['order: ' + str(exc)[-3000:]]
    result = json.loads(output[output.index('{"reached"'):])
    observed, reached = result.pop('observed'), result['reached']
    print('order:', json.dumps(result))
    problems = [f'order: the programs never reach {name}' for name, count in reached.items() if count < 100]
    # CPU 0's changed routine (a word no step was made for) is gathered, with the words it runs; the others miss nothing.
    rows = boards.observed_rows(order_cpus()[0], observed[0])
    if [row['words'][:4] for row in rows['routine']] != ['5242'] or any(document['rows'] for document in observed[1:]):
        problems.append(f'order: the observations are not the expected ones: {observed}')
    if result['failures'] or result['cases'] != CASES:
        problems.append(f'order: {result}')
    if result['native'] < 50 * result['interpreted'] or result['accesses'] < 10000 or not result['changed_ram_words_interpreted']:
        problems.append(f'order: the programs do not exercise what they are for: {result}')
    return problems


def interpreted_check() -> list[str]:
    """The instances without steps: what a board is written against before its games have any."""
    project = order_project(native=False)
    try:
        output = run([build(project, 'checks')], timeout=1800)
    except Exception as exc:              # noqa: BLE001 - the harness exits with 1 and prints its failures
        return ['interpreted: ' + str(exc)[-3000:]]
    result = json.loads(output[output.index('{"reached"'):])
    observed = result.pop('observed')
    print('interpreted:', json.dumps(result))
    problems = symbols_check(project)
    if result['failures'] or result['native'] or result['interpreted'] < 100000:
        problems.append(f'interpreted: {result}')
    if not all(document['rows'] for document in observed) or any((project / f'cpu{index}').exists() for index in range(CPUS)):
        problems.append('interpreted: the observations are empty, or something was generated')
    return problems


FORM_SLOT, FORM_RAM, FORM_RAM_BYTES, FORM_ROM_BYTES, FORM_ROUNDS = 32, 0x400000, 0x80000, 0x2000, 8


def form_tests(musashi: str) -> list[tuple[int, list[int], str, int]]:
    """(first word, four extension words, handler, weight): up to three first words of every handler the 68000 has, twice each, the instructions
    with traps, system state or several accesses more often."""
    legal = boards.legal_words(musashi)
    handlers: dict[str, list[int]] = {}
    covered = {}
    for name, mask, match, _ in re.findall(r'\{m68k_op_(\w+)\s*, 0x([0-9a-f]{4}), 0x([0-9a-f]{4}), \{\s*(\d+),', musashi):
        covered[name] = (int(mask, 16), int(match, 16))
    owner = [''] * 0x10000
    for name, (mask, match) in covered.items():          # the table goes from the widest pattern to the most precise one, as Musashi reads it
        for word in legal:
            if word & mask == match:
                owner[word] = name
    for word in sorted(legal):
        handlers.setdefault(owner[word], []).append(word)
    rng = random.Random(68000)
    tests = []
    for name in sorted(handlers):
        members = handlers[name]
        heavy = any(key in name for key in ('tos', 'stop', 'rte', 'reset', 'trap', 'chk', 'div', 'tas', 'frs', 'tou', 'fru', 'movem', 'movep', 'negx', 'bcd'))
        for word in members if len(members) <= 3 else rng.sample(members, 6 if name in ('1010', '1111') else 3):
            for variant in range(2):
                ext = [rng.getrandbits(16) & (0xffff if variant else 0xfeff) for _ in range(4)]
                if 'stop' in name or 'tos' in name:
                    ext[0] = rng.choice((0x2000, 0x2700, 0x2300, 0x0000, 0x2500, 0xa71f & rng.getrandbits(16)))
                tests.append((word, ext, name, 4 if heavy else 1))
    return tests


# The bank check of `forms`: the caller in ROM, and one routine in two banks whose constants differ (native/m68000_board_forms_checks.c says what the window does).
BANK_PROGRAM = 0x0c00
BANK_CALLER = ('41f900b00000 43f900b10000 7414'                         # LEA $B00000,A0 ; LEA $B10000,A1 ; MOVEQ #20,D2
               ' 33fc000000d00000 4e90 33fc000100d00000 4e91 4eb900b10000'    # window at the first place, call ; at the second, call twice
               ' 5382 66e2 4e722700')                                   # SUBQ.L #1,D2 ; BNE ; STOP


def bank(first: int, second: int, third: int, data: int) -> bytes:
    """MOVE.W data(PC),D0 ; ADD.W D0,D3 ; BSR.W sub ; ADDQ.W D4 ; MOVE.W D5,$D00002 (the other bank from the next word on) ; ADDQ.W D6 or ROL.W D6 ; RTS ; sub: ADDQ.W D5 ;
    BRA.S ; RTS ; the data."""
    return bytes.fromhex(f'303a001e d640 6100000e {first:04x} 33c500d00002 {second:04x} 4e75 {third:04x} 6002 4e71 4e75 4e71 {data:04x}' + '4e71' * 15)


BANKS = (bank(0x5244, 0x5246, 0x5645, 0x1234), bank(0x5444, 0xe35e, 0x5a45, 0x4321))


def forms_check() -> list[str]:
    project = WORK / 'forms'
    project.mkdir(parents=True, exist_ok=True)
    tests = form_tests((boards._geolith() / 'src/m68k/m68kops.c').read_text(encoding='utf-8'))
    assert len(tests) * FORM_SLOT <= FORM_RAM_BYTES
    ram, records = bytearray(FORM_RAM_BYTES), []
    for index, (word, ext, _, _) in enumerate(tests):
        data = b''.join(value.to_bytes(2, 'big') for value in (word, *ext))
        ram[index * FORM_SLOT:(index + 1) * FORM_SLOT] = data + b'\x4e\x71' * ((FORM_SLOT - len(data)) // 2)
        records.append({'offset': index * FORM_SLOT, 'words': data.hex()})
    rom = bytearray(b'\x4e\x71' * (FORM_ROM_BYTES // 2))
    for vector in range(256):
        rom[vector * 4:vector * 4 + 4] = (0x1000 + 2 * vector).to_bytes(4, 'big')
    rom[0:8] = (0x806000).to_bytes(4, 'big') + (0x1800).to_bytes(4, 'big')
    caller = bytes.fromhex(BANK_CALLER)
    rom[BANK_PROGRAM:BANK_PROGRAM + len(caller)] = caller
    regions = (boards.CodeRegion('rom', 1, FORM_ROM_BYTES, swept=True), boards.CodeRegion('ram', 2, FORM_RAM_BYTES, base=FORM_RAM))
    banked = tuple(boards.CodeRegion(f'bank{n}', 3 + n, 64, base=0x500000, swept=True) for n in range(2))
    cpus = (boards.BoardCpu(0, regions + banked, next_pc=True), boards.BoardCpu(1, regions, encrypted=True, next_pc=True))
    boards.stage(project, cpus)
    boards.generate(project, cpus, {0: {'rom': bytes(rom), 'bank0': BANKS[0], 'bank1': BANKS[1]}, 1: {'rom': bytes(rom)}}, {0: {'ram': records}, 1: {'ram': records}})

    def array(name: str, data: bytes) -> str:
        return f'static const uint8_t {name}[{len(data)}]={{' + ','.join(map(str, data)) + '};\n'
    boards.write_changed(project / 'forms_tests.h', f'#define SLOT {FORM_SLOT}u\n#define RAM_BASE {FORM_RAM}u\n#define RAM_BYTES {FORM_RAM_BYTES}u\n#define ROM_BYTES {FORM_ROM_BYTES}u\n'
                         f'#define TESTS {len(tests)}u\n' + array('rom_image', rom) + array('ram_image', ram) +
                         f'#define BANK_PROGRAM {BANK_PROGRAM}u\n#define BANK_BYTES 64u\nstatic const uint8_t bank_images[2][64]={{{{{",".join(map(str, BANKS[0]))}}},{{{",".join(map(str, BANKS[1]))}}}}};\n' +
                         'static const struct {uint16_t op;uint8_t weight;const char *name;} tests[TESTS]={' +
                         ','.join(f'{{{word},{weight},"{name}"}}' for word, _, name, weight in tests) + '};\n')
    boards.write_changed(project / 'forms.c', (ROOT / 'native/m68000_board_forms_checks.c').read_text(encoding='utf-8'))
    boards.write_changed(project / 'CMakeLists.txt', CMAKE + boards.cmake(cpus) +
                         'add_executable(forms forms.c)\ntarget_link_libraries(forms PRIVATE m68000_cpu0 m68000_cpu1)\n')
    try:
        output = run([build(project, 'forms'), str(FORM_ROUNDS), '1'], timeout=3600)
    except Exception as exc:              # noqa: BLE001 - the harness exits with 1 and prints its differences
        return ['forms: ' + str(exc)[-3000:]]
    for line in output.splitlines():
        if line.startswith(('CPU', 'TOTAL', 'native runs', 'banks', 'next_pc')):
            print('forms:', line)
    found = re.search(r'TOTAL runs (\d+) native (\d+) .*differ (\d+); code_word asked above 24 bits (\d+)', output)
    if not found or int(found[1]) < 100000 or int(found[3]) or int(found[4]) or int(found[2]) < int(found[1]) // 2:
        return ['forms: ' + (found[0] if found else output[-500:])]
    return []


CHECKS = {'generator': generator_check, 'vectors': vectors_check, 'symbols': symbols_check, 'order': order_check, 'interpreted': interpreted_check, 'forms': forms_check}


def main(names=()) -> int:
    problems = []
    for name in names or CHECKS:
        problems += CHECKS[name]()
    for text in problems:
        print('PROBLEM', text)
    print('m68000 boards: ' + (f'{len(problems)} problem(s)' if problems else 'OK'))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
