"""ROM-free check of the CD-i's CPU core (the pinned engine's `m68k.c`, as the conversion adapts it) against the pinned SingleStepTests/m68000 fixtures of the
repository (`tests/fixtures`, MIT, generated with MAME, not recorded from hardware). This core is the interpreter every CD-i check compares with, and the
translated code is checked against its handlers (`tools/cdi_translate_selftest.py`).

The core runs each vector twice: as a 68000 (every vector, exceptions included) and as the SCC68070, what the games run. The SCC68070 stacks a format word on every
exception (and a longer frame for an address error), so the vectors that end in one are counted apart for it, never as passes. Cycle counts are not compared: the
vectors count a 68000's, the machine counts the SCC68070's from Philips' tables.

    python -B tools/cdi_vector_selftest.py

It builds C (a few minutes) and needs the pinned engine (fetched as a conversion does), no ROM and no disc. It says nothing about a real SCC68070.
Nothing is written outside .build/cdi-vector-selftest."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import cdi_engine  # noqa: E402
from retrorecomp.core import run  # noqa: E402
from tools import cps1_vector_selftest as vectors  # noqa: E402
from tools.m68000_boards_selftest import build  # noqa: E402

WORK = ROOT / '.build/cdi-vector-selftest'
FIXTURES = ('m68k-shifts', 'md-prefetch', 'md-exceptions', 'm68k-groups')

CHECKS = r'''#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "m68k.h"
#include "cdi_steps.h"

/* No native step and no recorder: the core takes every instruction through its own handlers. */
void (*rr_cdi_recorder)(const uint8_t *code, unsigned size) = NULL;
const rr_cdi_step *rr_cdi_find(const m68k *c) { (void)c; return NULL; }
void rr_cdi_record(const m68k *c, int words) { (void)c; (void)words; }

typedef struct { uint32_t address; uint8_t value; } BytePair;
typedef struct {
    const char *name;
    uint32_t initial[19], final[19];
    const BytePair *before; unsigned before_count;
    const BytePair *after; unsigned after_count;
    unsigned cycles, sr_mask, authored;
} CorpusCase;
#include "vector_fixture.h"

#define BUS_BYTES 0x1000000u
#define DIRTY_MAX 8192u
static uint8_t bus[BUS_BYTES];
static uint32_t dirty[DIRTY_MAX];
static unsigned dirty_count;
static void poke(uint32_t a, uint8_t v) {
    a &= 0xffffffu;
    if (dirty_count >= DIRTY_MAX) { fprintf(stderr, "dirty list full\n"); exit(2); }
    dirty[dirty_count++] = a;
    bus[a] = v;
}
static uint8_t read8(void *x, uint32_t a, int fc) { (void)x; (void)fc; return bus[a & 0xffffffu]; }
static uint16_t read16(void *x, uint32_t a, int fc) { (void)x; (void)fc; a &= 0xffffffu; return (uint16_t)(bus[a] << 8 | bus[(a + 1) & 0xffffffu]); }
static void write8(void *x, uint32_t a, uint8_t v, int fc) { (void)x; (void)fc; poke(a, v); }
static void write16(void *x, uint32_t a, uint16_t v, int fc) { (void)x; (void)fc; poke(a, (uint8_t)(v >> 8)); poke(a + 1, (uint8_t)v); }

static int state_matches(const CorpusCase *t, const m68k *c, const char **bad) {
    static const char *names[19] = {"d0","d1","d2","d3","d4","d5","d6","d7","a0","a1","a2","a3","a4","a5","a6","usp","ssp","sr","pc"};
    uint32_t reg[19];
    for (int i = 0; i < 8; ++i) reg[i] = c->d[i];
    for (int i = 0; i < 7; ++i) reg[8 + i] = c->a[i];
    reg[15] = c->sr & 0x2000 ? c->usp : c->a[7];
    reg[16] = c->sr & 0x2000 ? c->a[7] : c->ssp;
    reg[17] = c->sr;
    reg[18] = c->pc & 0xffffffu;
    for (int i = 0; i < 19; ++i) {
        const uint32_t mask = i == 17 ? t->sr_mask : 0xffffffffu;
        if ((reg[i] & mask) != (t->final[i] & mask)) { *bad = names[i]; return 0; }
    }
    for (unsigned i = 0; i < t->after_count; ++i)
        if (bus[t->after[i].address & 0xffffffu] != t->after[i].value) { *bad = "memory"; return 0; }
    for (unsigned i = 0; i < dirty_count; ++i) {
        const uint32_t a = dirty[i];
        int known = 0;
        for (unsigned k = 0; k < t->after_count && !known; ++k) known = (t->after[k].address & 0xffffffu) == a;
        if (known) continue;
        uint8_t initial = 0;
        for (unsigned k = 0; k < t->before_count; ++k) if ((t->before[k].address & 0xffffffu) == a) initial = t->before[k].value;
        if (bus[a] != initial) { *bad = "memory"; return 0; }
    }
    return 1;
}

/* One vector on the core as `variant`: 1 when its final state and memory are the vector's. `*excepted`: the instruction took an exception. */
static int run_case(const CorpusCase *t, int variant, int *excepted, const char **bad) {
    static const m68k_bus hooks = {.read8 = read8, .read16 = read16, .write8 = write8, .write16 = write16};
    m68k c;
    for (unsigned i = 0; i < dirty_count; ++i) bus[dirty[i]] = 0;
    dirty_count = 0;
    for (unsigned i = 0; i < t->before_count; ++i) poke(t->before[i].address, t->before[i].value);
    memset(&c, 0, sizeof c);
    m68k_init(&c, variant, &hooks);
    for (int i = 0; i < 8; ++i) c.d[i] = t->initial[i];
    for (int i = 0; i < 7; ++i) c.a[i] = t->initial[8 + i];
    c.sr = (uint16_t)t->initial[17];
    const int supervisor = (c.sr & 0x2000) != 0;
    c.a[7] = t->initial[supervisor ? 16 : 15];
    c.usp = t->initial[15];
    c.ssp = t->initial[16];
    c.pc = t->initial[18];
    m68k_step(&c);
    *excepted = c.t_exc != 0;
    if (state_matches(t, &c, bad)) return 1;
    if (c.trace_pending) { m68k_step(&c); *excepted = 1; return state_matches(t, &c, bad); }
    return 0;
}

int main(void) {
    const unsigned count = (unsigned)(sizeof corpus_cases / sizeof *corpus_cases);
    unsigned pass[2] = {0}, fail[2] = {0}, apart = 0, apart_pass = 0, rte = 0, shown = 0;
    for (unsigned n = 0; n < count; ++n) {
        const CorpusCase *t = &corpus_cases[n];
        for (int k = 0; k < 2; ++k) {
            int excepted = 0;
            const char *bad = "";
            const int ok = run_case(t, k ? M68K_SCC68070 : M68K_68000, &excepted, &bad);
            if (k && excepted) { ++apart; apart_pass += (unsigned)ok; continue; }
            /* The SCC68070's RTE takes a format word too: a 68000 vector then ends 2 bytes higher, everything else equal. */
            if (k && !ok && !strncmp(t->name, "RTE", 3)) {
                CorpusCase longer = *t;
                longer.final[16] += 2;
                if (run_case(&longer, M68K_SCC68070, &excepted, &bad)) { ++rte; continue; }
                run_case(t, M68K_SCC68070, &excepted, &bad);
            }
            if (ok) ++pass[k];
            else { ++fail[k]; if (shown++ < 40) fprintf(stderr, "FAIL %s %s: %s\n", k ? "scc68070" : "68000", t->name, bad); }
        }
    }
    printf("{\"cases\":%u,\"68000\":{\"pass\":%u,\"fail\":%u},\"scc68070\":{\"pass\":%u,\"fail\":%u,\"exception_apart\":%u,\"exception_equal\":%u,\"rte_format_word\":%u}}\n",
           count, pass[0], fail[0], pass[1], fail[1], apart, apart_pass, rte);
    return 0;
}
'''


def check(name: str, engine: Path) -> dict:
    project = WORK / name
    project.mkdir(parents=True, exist_ok=True)
    header, _program, fixture = vectors.cases_header(name)
    (project / 'vector_fixture.h').write_text(header, encoding='utf-8')
    (project / 'checks.c').write_text(CHECKS, encoding='utf-8')
    (project / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(CdiVectors C)\nset(CMAKE_C_STANDARD 11)\n'
                                            f'add_executable(checks checks.c "{(engine / "m68k.c").as_posix()}")\n'
                                            f'target_include_directories(checks PRIVATE . "{engine.as_posix()}")\n', encoding='utf-8')
    output = run([build(project, 'checks')])
    lines = output.splitlines()
    result = json.loads(next(line for line in lines if line.startswith('{')))
    result.update(fixture=name, source=fixture['source'], revision=fixture['revision'], failures=[line for line in lines if line.startswith('FAIL')])
    (project / 'results.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def main() -> int:
    engine = cdi_engine.stage(cdi_engine.source(), WORK / 'engine')
    wrong = 0
    for name in FIXTURES:
        result = check(name, engine)
        print(name, json.dumps({k: result[k] for k in ('cases', '68000', 'scc68070')}))
        for line in result['failures']:
            print('  ' + line)
        wrong += result['68000']['fail'] + result['scc68070']['fail']
    return 1 if wrong else 0


if __name__ == '__main__':
    raise SystemExit(main())
