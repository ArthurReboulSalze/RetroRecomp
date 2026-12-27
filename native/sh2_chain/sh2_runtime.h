/* One SH7604 of the SH-2 chain (docs/SEGA_32X.md): the pinned core's operations and cache, the board's accesses, one event deadline,
   and accesses that can wait. Nothing here knows the 32X: a board gives its memory pages and a device function.

   An instruction begins once: its fetch, its states and its turn in the cache are taken then. When a device answers WAIT the CPU keeps the
   word and the halves already done, and the retry does only what is missing, so a wait changes no register, count or cache byte. */
#pragma once
#include "sh2_recomp/operations.h"
#include "sh2_recomp/interpreter.h"
#include "sh2_recomp/sh7604_cache.h"
#include "sh2_recomp/sh7604_divu.h"
#include "sh2_recomp/sh7604_frt.h"
#include "sh2_recomp/sh7604_bsc.h"
#include "sh2_recomp/sh7604_dmac.h"
#include <string.h>

typedef struct Sh7604 Sh7604;
typedef Sh2StepResult (*Sh2Run)(Sh7604 *c);
typedef struct { uint32_t line; uint32_t pad; uint64_t w0, w1, m0, m1; } Sh2Line;   /* a code line as the run was made from it */
/* Code loaded over other code, or that rewrites itself: the versions of an address (with bit 0: of the delay slot there), by the words of their line. */
typedef struct { uint32_t at; Sh2Run run; const Sh2Line *line; } Sh2Version;
typedef struct { uint16_t first[4097]; Sh2Version *item; } Sh2Versions;             /* the items of `at & 0xfff` begin at first[at & 0xfff] */

/* How a run jumps the waits of a program (sh2c_idle, COUNT): the turn of the loop under way, as it was at its last branch back. Speed only: the clocks, the counts and
   what the program reads are those of the loop run turn by turn. Never part of a state. */
typedef struct {
    uint32_t r[16], rest[6], pc;        /* the registers at the branch back to pc; rest: PR, SR, GBR, VBR, MACH, MACL */
    uint64_t at, odd, made;             /* its time; what else had happened to the CPU by then: interrupts, exceptions, DMA units; the instructions made by then */
    uint32_t reads, seen, other, known; /* reads of shared memory so far, and at `at`; writes, code lines fetched and other accesses that cannot be jumped so far, and at `at` */
    uint32_t address;                   /* of the last shared read: physical, the long word that holds it */
    uint64_t time;                      /* and when */
    uint32_t slice, read_in;            /* slices begun; the one of that read: between two, the peer may have written the word */
    uint64_t period, deadline;          /* parked: the clocks of a turn, and the time no turn may begin at */
    uint64_t count;                     /* instructions of a turn */
    uint8_t parked;                     /* the loop reads one word again and again: it goes on when the peer is about to write it, or at the end of the slice */
} Sh2Idle;

#define SH2C_NO_LINE 0xffffffffu
#define PAGE_SHIFT 18
enum { PAGES = 0x08000000 >> PAGE_SHIFT, RUN_PAGES = 2 * (0x08000000 >> 12) };     /* the code seen through the cache, then around it */

struct Sh7604 {
    Sh2Context core;                 /* first: the operations take it */
    uint64_t deadline;               /* a run leaves at the first instruction head at or past it */
    uint64_t until;                  /* where sh2c_run ends; a board may bring it nearer meanwhile: sh2c_shorten */
    uint64_t native, interpreted, exceptions, interrupts, waits;
    uint64_t refused;                /* accesses to on-chip registers that nothing here models, and other things asked in vain */
    uint32_t fl_addr;                /* the code line verified last (SH2C_NO_LINE: none) */
    uint8_t fl_mask, fl_val;
    uint8_t *fl_lru;                 /* its turn in the replacement order (a byte of no use for the data array) */
    uint8_t fl_none;
    uint8_t fl_set, fl_way;
    uint8_t started;                 /* the instruction at PC was fetched (word): 1 waits, any path; 2 waits, the interpreter's; 3 handed over by a run */
    uint16_t word;
    int32_t mcost;
    uint8_t fault;                   /* exception vector to enter: 0 none */
    uint32_t fault_pc;
    uint8_t irq_level, irq_vector;   /* what the interrupt controller asks: sh2c_onchip */
    uint8_t *rpage[PAGES], *wpage[PAGES];
    uint8_t pcost[PAGES], wcost[PAGES];
    uint8_t *low;                    /* 16 KiB read at address 0, when the page there is not memory: a boot ROM beside registers */
    Sh2Run **runs;                   /* RUN_PAGES pages of 2048 entries: the cartridge and SDRAM, in each view */
    const Sh2Versions *versions;     /* NULL: no address has several codes */
    Sh2Run *array_runs;              /* 2048 entries: code run from the cache data array (0xC0000000) */
    Sh2BusResult (*device)(Sh7604 *c, bool write, uint32_t address, unsigned size, uint32_t *value, unsigned *cost);
    /* Called by the interpreter for each instruction it begins, when set: what a conversion observes. */
    void (*observe)(Sh7604 *c, uint32_t pc, uint16_t word, bool slot);
    void (*accepted)(Sh7604 *c, unsigned level, unsigned vector);    /* an interrupt was taken, when set: some boards drop their line */
    void (*dma_taken)(Sh7604 *c, unsigned channel);                  /* a DMA unit is done, when set */
    void *board;
    /* The other CPU of the board when they share the memory of their writable pages: each access to it is made in the order of its own time, the first CPU before the second
       at the same time. `order` is called when the peer is behind: true when the access may be made now, false to wait. NULL: alone. */
    Sh7604 *peer;
    bool (*order)(Sh7604 *c, bool write, uint32_t address);
    uint8_t second;                     /* 1: the second of the two */
    uint8_t shared;                     /* 1: their memory is ordered so; 0: only what the board orders itself */
    uint8_t locked;                     /* TAS.B holds the bus from its read to its write: the write is made in the read's turn, whatever the peer's time */
    uint8_t jump;                       /* waits are jumped; 0: every turn is run (the plain path, the same results) */
    uint64_t jumped;                    /* instructions counted in jumped turns; they are in `native` too */
    Sh2Idle idle;
    Sh7604Cache cache;
    Sh7604System sys;
    Sh7604Divu divu;
    Sh7604Frt frt;
    Sh7604Bsc bsc;
    Sh7604Dmac dma;
    uint64_t onchip_next;            /* the on-chip modules are looked at again at this time (0: at the next instruction) */
    uint64_t bsc_clock, dma_next, dma_units;
    uint32_t dma_data[4];
    uint8_t dma_unit, dma_done;      /* the channel of the unit under way, plus 1, and its accesses done */
    uint8_t dma_held;                /* channels whose burst an edge started */
    uint8_t dma_due;
    uint8_t irl, dreq;               /* the board's lines: sh2c_irl, sh2c_dreq */
    uint8_t breaks[0x3a];            /* the user break controller's registers, FFFFFF40 to FFFFFF79: they keep what is written, no break is made */
    uint8_t reset_request;           /* the watchdog's (Sh7604WatchdogEvent): the board's to take */
};

extern const uint8_t sh2c_lru_keep[4], sh2c_lru_set[4];

void sh2c_init(Sh7604 *c, bool slave);
/* The reset line: the CPU and its modules as at power on, at time `now`; the board, the runs and the counts stay. The caller gives PC and R15. */
void sh2c_reset(Sh7604 *c, bool slave, uint64_t now);
/* Runs until `until` states (never stopping between a delayed branch and its slot). WAIT: a device access must be retried. */
Sh2StepResult sh2c_run(Sh7604 *c, uint64_t until, bool use_native);
Sh2StepResult sh2c_read(Sh7604 *c, uint32_t a, unsigned n, uint32_t *v);
Sh2StepResult sh2c_write(Sh7604 *c, uint32_t a, unsigned n, uint32_t v);
/* The fetch of a native run: the states it costs, or -1 (c->mcost, c->word set) when the words are not the run's. */
int sh2c_fetch_line(Sh7604 *c, const Sh2Line *g, uint32_t pc);
int sh2c_fetch_word(Sh7604 *c, uint32_t pc, uint32_t word);
void sh2c_kick(Sh7604 *c);
static inline void sh2c_shorten(Sh7604 *c, uint64_t until) { if (c->until > until) c->until = until; if (c->deadline > until) c->deadline = until; }
/* At a taken branch back to pc, `made` instructions into the program: the instructions of the turns that were jumped (the states are advanced), 0 when the program is not known to wait.
   A turn is whatever the CPU did since it last was there: the small loop, or a larger one around it. */
uint64_t sh2c_idle(Sh7604 *c, uint32_t pc, uint64_t made);
/* A parked loop goes on: its turns whose read comes before `time` are made, and it runs again. */
void sh2c_unpark(Sh7604 *c, uint64_t time);
/* The peer is past this CPU's time. */
static inline bool sh2c_passed(const Sh7604 *c) { return c->second ? c->peer->core.state.cycles > c->core.state.cycles : c->peer->core.state.cycles >= c->core.state.cycles; }
/* Past the end of the run: the instruction under way went over it. The access waits for the next run, wherever the peer is: what the board does in between comes before it. */
static inline bool sh2c_late(const Sh7604 *c) { return c->shared && c->core.state.cycles >= c->until; }
/* Nothing to look at before an access: the peer is past it, and not parked in a loop that reads what this access may change. */
static inline bool sh2c_in_order(const Sh7604 *c) { return !c->peer->idle.parked && sh2c_passed(c) && !sh2c_late(c); }
/* The board's interrupt line (0: none) and DMA requests, held until it changes them (an edge request is taken by its transfer). */
void sh2c_irl(Sh7604 *c, unsigned level);
void sh2c_dreq(Sh7604 *c, unsigned channel, bool on);
/* Memory or a device, never the cache. */
Sh2StepResult sh2c_external(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v);
/* sh2_onchip.c */
void sh2c_onchip_power_on(Sh7604 *c, bool slave);
void sh2c_attention(Sh7604 *c);
void sh2c_onchip(Sh7604 *c);
Sh2StepResult sh2c_dma(Sh7604 *c);
Sh2StepResult sh2c_onchip_read(Sh7604 *c, uint32_t a, unsigned n, uint32_t *v);
Sh2StepResult sh2c_onchip_write(Sh7604 *c, uint32_t a, unsigned n, uint32_t v);
void sh2c_after_load(Sh7604 *c);       /* a state was written over the struct */
/* The modules that advance only when they are looked at, brought to the CPU's own time. For a copy that is compared: when they were last looked at is no state. */
void sh2c_settle(Sh7604 *copy);

static inline uint32_t sh2c_load(const uint8_t *p, unsigned n)
{
    if (n == 4) { uint32_t v; memcpy(&v, p, 4); return __builtin_bswap32(v); }
    if (n == 2) { uint16_t v; memcpy(&v, p, 2); return __builtin_bswap16(v); }
    return *p;
}
static inline void sh2c_store(uint8_t *p, unsigned n, uint32_t v)
{
    if (n == 4) { v = __builtin_bswap32(v); memcpy(p, &v, 4); }
    else if (n == 2) { uint16_t h = __builtin_bswap16((uint16_t)v); memcpy(p, &h, 2); }
    else *p = (uint8_t)v;
}

#if defined(__SSE2__) || defined(_M_X64)
#include <emmintrin.h>
#endif
static inline int sh2c_way(const Sh7604CacheSet *set, uint32_t address)
{
#if defined(__SSE2__) || defined(_M_X64)
    const __m128i tags = _mm_loadu_si128((const __m128i *)set->tag);
    const unsigned hit = (unsigned)_mm_movemask_ps(_mm_castsi128_ps(_mm_cmpeq_epi32(tags, _mm_set1_epi32((int)(address >> 10))))) & set->valid;
    return hit ? __builtin_ctz(hit) : -1;
#else       /* ARM64: the same four compares without a branch, which the compiler may turn into vector code */
    const uint32_t tag = address >> 10;
    const unsigned hit = ((set->tag[0] == tag) | (set->tag[1] == tag) << 1 | (set->tag[2] == tag) << 2
                          | (set->tag[3] == tag) << 3) & set->valid;
    return hit ? __builtin_ctz(hit) : -1;
#endif
}

static inline bool sh2c_cached(const Sh7604 *c) { return (c->sys.cache_control & 0x09) == SH7604_CACHE_ENABLE; }   /* four-way, enabled */

/* A cached read that hits: no states, no call. Anything else goes to sh2c_read. */
static inline __attribute__((always_inline)) bool sh2c_fast_read(Sh7604 *c, uint32_t a, unsigned n, uint32_t *v)
{
    if (a >> 29 || !sh2c_cached(c)) return false;
    Sh7604CacheSet *set = &c->cache.set[(a >> 4) & 63];
    const int way = sh2c_way(set, a);
    if (way < 0) return false;
    set->lru = (uint8_t)((set->lru & sh2c_lru_keep[way]) | sh2c_lru_set[way]);
    *v = sh2c_load(set->line[way] + (a & 15), n);
    return true;
}

static inline Sh2Run sh2c_lookup(const Sh7604 *c, uint32_t pc)
{
    if (pc >= 0xc0000000u && pc < 0xc0001000u) return c->array_runs && !(pc & 1) ? c->array_runs[(pc & 0xfff) >> 1] : NULL;
    if (pc & 0xd8000001u) return NULL;
    Sh2Run *page = c->runs[(pc & 0x07ffffffu) >> 12 | (pc >> 29) << 15];
    return page ? page[(pc & 0xfff) >> 1] : NULL;
}
