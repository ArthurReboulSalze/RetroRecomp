/* The checks of the SH-2 chain (tools/sh2_chain_selftest.py). Test only.

   play <folder> <slices> <cache control> [corrupt]: one program on five machines, the same after every slice:
       the interpreter, the native runs, both with a device that answers WAIT at random, and the native runs with their state saved and loaded
       over a dirtied machine at every stop.
   two <folder>: two CPUs that talk through registers, at several interleavings, interpreted and native: one trace. */
#include "sh2_runtime.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void sh2c_install(Sh7604 *c);

static uint64_t mix(uint64_t h, uint64_t v) { h ^= v; h *= 1099511628211ull; return h ^ h >> 29; }
static uint32_t next_random(uint32_t *s) { *s ^= *s << 13; *s ^= *s >> 17; *s ^= *s << 5; return *s; }

/* ---- one program */
typedef struct {
    uint8_t ram[0x40000];
    uint64_t trace, accesses;           /* every applied device access: its time, kind, address, value */
    uint32_t wait_seed;                 /* 0: never waits */
    unsigned wait_one_in, value;
    uint8_t kept[256];                  /* a device at 0x4100 that gives back what it was given */
} Board;

static uint8_t seen[65536], reached[0x20000];
static unsigned long long array_run, array_left;        /* instructions in the cache data array: all, and left to the interpreter beside native runs */
static void observe(Sh7604 *c, uint32_t pc, uint16_t word, bool slot) { (void)c; (void)slot; seen[word] = 1; if (pc >> 24 == 6) reached[(pc & 0x3ffff) >> 1] = 1; array_run += pc >> 24 == 0xc0; }
/* What the native machine leaves to the interpreter. */
static void observe_native(Sh7604 *c, uint32_t pc, uint16_t word, bool slot) { (void)c; (void)word; (void)slot; array_left += pc >> 24 == 0xc0; }

static Sh2BusResult device(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v, unsigned *cost)
{
    Board *b = c->board;
    if (b->wait_seed && next_random(&b->wait_seed) % b->wait_one_in == 0) return SH2_BUS_WAIT;
    *cost = 5;
    if (a >= 0x4100 && a + n <= 0x4200) { if (write) sh2c_store(b->kept + (a - 0x4100), n, *v); else *v = sh2c_load(b->kept + (a - 0x4100), n); }
    else if (!write) {                  /* a read with a side effect: a second one would be seen */
        b->value = b->value * 1103515245u + 12345u;
        *v = b->value >> 7 & (n == 4 ? ~0u : (1u << 8 * n) - 1);
    }
    b->trace = mix(mix(mix(b->trace, c->core.state.cycles), (uint64_t)write << 40 | a), *v);
    ++b->accesses;
    return SH2_BUS_OK;
}

static void map_ram(Sh7604 *c, uint8_t *ram)
{
    c->rpage[0x06000000 >> PAGE_SHIFT] = c->wpage[0x06000000 >> PAGE_SHIFT] = ram;
    c->pcost[0x06000000 >> PAGE_SHIFT] = 8;
    c->wcost[0x06000000 >> PAGE_SHIFT] = 2;
}

static Sh7604 *make(const uint8_t *image, uint32_t start, uint32_t ccr)
{
    Sh7604 *c = calloc(1, sizeof *c);
    Board *b = calloc(1, sizeof *b);
    memcpy(b->ram, image, sizeof b->ram);
    b->value = 7;
    sh2c_init(c);
    c->board = b;
    c->device = device;
    map_ram(c, b->ram);
    Sh2State *s = &c->core.state;
    s->pc = start; s->r[15] = 0x06030000; s->vbr = 0x06000000; s->gbr = 0x06020800;
    c->sys.cache_control = (uint8_t)ccr;
    sh2c_install(c);
    return c;
}

/* Everything a later instruction can see, and the counts. */
static uint64_t digest(const Sh7604 *c)
{
    const Board *b = c->board;
    const Sh2State *s = &c->core.state;
    uint64_t h = 1469598103934665603ull;
    for (int i = 0; i < 16; ++i) h = mix(h, s->r[i]);
    const uint64_t rest[] = {s->pc, s->pr, s->sr, s->gbr, s->vbr, s->mach, s->macl, s->cycles, s->delay_pending, s->delay_pending ? s->delay_target : 0, s->sleeping,
                             c->exceptions, c->interrupts, c->native + c->interpreted, b->trace, b->accesses};
    for (size_t i = 0; i < sizeof rest / sizeof *rest; ++i) h = mix(h, rest[i]);
    for (int i = 0; i < 64; ++i) {
        const Sh7604CacheSet *e = &c->cache.set[i];
        h = mix(h, e->lru | e->valid << 8);
        for (int w = 0; w < 4; ++w) {                                           /* the bytes of an invalid way too: the data array is code */
            uint64_t x[2];
            memcpy(x, e->line[w], 16);
            h = mix(mix(h, x[0]), x[1]);
            if (e->valid >> w & 1) h = mix(h, e->tag[w]);
        }
    }
    for (size_t i = 0; i < sizeof b->ram; i += 8) {
        uint64_t v;
        memcpy(&v, b->ram + i, 8);
        if (v) h = mix(h, v ^ i);
    }
    return h;
}

/* A program may turn in a corner: every RESTART slices all the machines, equal then, go on from another of its blocks. */
enum { RESTART = 50 };
static uint32_t starts[4096];
static int start_count;

static void restart(Sh7604 *c, uint32_t pc)
{
    Sh2State *s = &c->core.state;
    s->pc = pc; s->r[15] = 0x06030000; s->vbr = 0x06000000; s->gbr = 0x06020800; s->sr = 0;
    s->delay_pending = s->sleeping = s->irq_inhibit = false;
    c->core.interrupt_stage = c->core.exception_stage = 0;
    c->core.mac_opcode = c->core.byte_write_opcode = 0;
    c->fault = c->started = c->irq_level = 0;
    sh2c_after_load(c);
}

static int play(const uint8_t *image, uint32_t start, int slices, uint32_t ccr, bool corrupt)
{
    enum { MACHINES = 5, RELOADED = 4 };
    static const char *const name[MACHINES] = {"interpreter", "native", "interpreter and waits", "native and waits", "native, waits and reloads"};
    Sh7604 *c[MACHINES];
    for (int i = 0; i < MACHINES; ++i) c[i] = make(image, start, ccr);
    c[0]->observe = observe;
    c[1]->observe = observe_native;
    ((Board *)c[2]->board)->wait_seed = 77; ((Board *)c[2]->board)->wait_one_in = 2;
    ((Board *)c[3]->board)->wait_seed = 99; ((Board *)c[3]->board)->wait_one_in = 3;
    uint32_t s = 1234567;
    uint64_t t = 0;
    for (int k = 0; k < slices; ++k) {
        t += 37 + next_random(&s) % 1500;
        const uint32_t irq = next_random(&s) % 4 ? 0 : 1 + next_random(&s) % 15;
        if (k % RESTART == 0) for (int i = 0; i < MACHINES; ++i) restart(c[i], starts[k / RESTART % start_count]);
        for (int i = 0; i < MACHINES; ++i) {
            if (irq) { c[i]->irq_level = (uint8_t)irq; c[i]->irq_vector = (uint8_t)(64 + irq / 2); }
            if (i != RELOADED) {
                while (sh2c_run(c[i], t, i == 1 || i == 3) == SH2_STEP_WAIT) {}
                continue;
            }
            ((Board *)c[i]->board)->wait_seed = s | 1;
            ((Board *)c[i]->board)->wait_one_in = 5;
            for (;;) {
                const Sh2StepResult r = sh2c_run(c[i], t, true);
                const Sh7604 saved = *c[i];
                memset(&c[i]->cache, 0x5a, sizeof c[i]->cache);
                memset(c[i]->core.state.r, 0x5a, sizeof c[i]->core.state.r);
                c[i]->fl_addr = 0x5a5a5a50;
                *c[i] = saved;
                sh2c_after_load(c[i]);
                if (r != SH2_STEP_WAIT) break;
            }
        }
        if (corrupt && k == slices / 2) c[1]->core.state.r[3] ^= 1;
        const uint64_t want = digest(c[0]);
        for (int i = 1; i < MACHINES; ++i) {
            const Sh2State *a = &c[0]->core.state, *b = &c[i]->core.state;
            if (digest(c[i]) == want) continue;
            printf("slice %d: %s differs from the interpreter: pc %08x/%08x states %llu/%llu\n", k, name[i], a->pc, b->pc, (unsigned long long)a->cycles, (unsigned long long)b->cycles);
            return 1;
        }
    }
    printf("same after %d slices, %llu states%s\n", slices, (unsigned long long)c[0]->core.state.cycles, c[0]->core.state.cycles + 10 >= t ? ", whole" : ", stopped early");
    printf("native %llu interpreted %llu\n", (unsigned long long)c[1]->native, (unsigned long long)c[1]->interpreted);
    unsigned addresses = 0;
    for (unsigned i = 0x400; i < 0x20000; ++i) addresses += reached[i];
    printf("addresses %u\n", addresses);
    printf("array %llu %llu\n", array_run, array_left);
    for (unsigned w = 0; w < 65536; ++w) if (seen[w]) printf("word %04x\n", w);
    return 0;
}

/* ---- two CPUs */
typedef struct {
    uint8_t ram[0x40000];
    Sh7604 *cpu[2];
    uint16_t comm[8];
    uint64_t trace;
} Pair;
enum { END = 3000000, COMPARED = END - 10000 };

/* An access is applied when no access of the other CPU can come before it: by time, then by CPU number. */
static Sh2BusResult registers(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v, unsigned *cost)
{
    Pair *p = c->board;
    const int id = c == p->cpu[1];
    const uint64_t t = c->core.state.cycles, other = p->cpu[!id]->core.state.cycles;
    if (id ? other <= t : other < t) return SH2_BUS_WAIT;
    if ((a & ~15u) != 0x4020 || n != 2) return SH2_BUS_FAULT;
    uint16_t *r = &p->comm[(a & 15) >> 1];
    *cost = 3;
    if (write) *r = (uint16_t)*v; else *v = *r;
    if (t < COMPARED) p->trace = mix(mix(mix(p->trace, t), (uint64_t)id << 33 | (uint64_t)write << 32 | a), *v);
    return SH2_BUS_OK;
}

static int two(const uint8_t *image)
{
    static const unsigned quanta[] = {1, 2, 5, 10, 16, 33, 64, 200, 1000};
    uint64_t want = 0;
    unsigned runs = 0;
    for (int native = 0; native < 2; ++native) for (size_t k = 0; k < sizeof quanta / sizeof *quanta; ++k) {
        Pair *p = calloc(1, sizeof *p);
        memcpy(p->ram, image, sizeof p->ram);
        for (int i = 0; i < 2; ++i) {
            Sh7604 *c = p->cpu[i] = calloc(1, sizeof *c);
            sh2c_init(c);
            c->board = p;
            c->device = registers;
            map_ram(c, p->ram);
            c->core.state.pc = i ? 0x06001000 : 0x06000800;
            c->core.state.r[15] = 0x06030000 + i * 0x1000;
            c->core.state.sr = 0xf0;
            c->sys.cache_control = 1;
            sh2c_install(c);
        }
        while (p->cpu[0]->core.state.cycles < END || p->cpu[1]->core.state.cycles < END) {
            Sh7604 *x = p->cpu[p->cpu[0]->core.state.cycles > p->cpu[1]->core.state.cycles], *y = p->cpu[x == p->cpu[0]];
            if (sh2c_run(x, y->core.state.cycles + quanta[k], native) == SH2_STEP_WAIT && x->core.state.cycles <= y->core.state.cycles)
                sh2c_run(y, x->core.state.cycles + 1, native);
        }
        if (!runs++) want = p->trace;
        if (p->trace != want) {
            printf("the trace depends on the interleaving: quantum %u, %s\n", quanta[k], native ? "native" : "interpreted");
            return 1;
        }
        if (native && p->cpu[0]->interpreted + p->cpu[1]->interpreted) { printf("native run with %llu interpreted\n", (unsigned long long)(p->cpu[0]->interpreted + p->cpu[1]->interpreted)); return 1; }
    }
    printf("two CPUs: one trace over %u runs\n", runs);
    return 0;
}

int main(int argc, char **argv)
{
    char path[1024];
    uint32_t start = 0;
    uint8_t *image = malloc(0x40000);
    if (argc < 3) return 2;
    snprintf(path, sizeof path, "%s/image.bin", argv[2]);
    FILE *f = fopen(path, "rb");
    if (!f || fread(image, 1, 0x40000, f) != 0x40000) return 2;
    fclose(f);
    if (!strcmp(argv[1], "two")) return two(image);
    snprintf(path, sizeof path, "%s/start.txt", argv[2]);
    f = fopen(path, "r");
    if (!f) return 2;
    while (start_count < 4096 && fscanf(f, "%x", &starts[start_count]) == 1) ++start_count;
    fclose(f);
    if (!start_count) return 2;
    start = starts[0];
    return play(image, start, atoi(argv[3]), (uint32_t)strtoul(argv[4], NULL, 16), argc > 5);
}
