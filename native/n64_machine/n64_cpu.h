/* Retro-Recomp Nintendo 64: the native blocks and the observation of the VR4300 (n64_cpu.c). Original Retro-Recomp code, MIT. */
#ifndef RR_N64_CPU_H
#define RR_N64_CPU_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

struct r4300_core;

/* One generated block: its address, its words (delay slot included), the function that runs it (returns the instructions it
 * ran, counted as the interpreter's loop counts them: a jump and its delay slot are one). */
typedef struct RrN64Block {
    uint32_t pc, len;
    int (*run)(struct r4300_core *r4300, const uint32_t *live);
    const uint32_t *words;
} RrN64Block;
extern const RrN64Block rr_n64_blocks[];
extern const uint32_t rr_n64_block_count;

/* 0: the core's cached interpreter (nothing here); 1: pure interpreter with observation; 2: native blocks, the pure interpreter
 * for the rest. Set before the game starts. */
extern int rr_n64_cpu_mode;
/* Instructions run by the interpreters (both count), by native blocks; block entries; guard misses (a block's words were not
 * the live ones: the interpreter ran instead). */
extern uint64_t rr_n64_interpreted, rr_n64_native, rr_n64_block_entries, rr_n64_guard_misses;

int rr_n64_set_observe(int enabled);   /* 1: ready (allocates the table) */
size_t rr_n64_observation_count(void);
int rr_n64_observation_overflow(void); /* 1: the table filled up and later leaders were not kept */
int rr_n64_write_observations(FILE *out);

/* The player's runtime hints (F12), mode 2 only: while recording, the straight runs the interpreter starts because no block holds them are
 * observed as mode 1 does. 1: the table is ready. rr_n64_each_hot_run calls `note` for the runs that make nearly all of what
 * was interpreted, the most run first. */
int rr_n64_set_recording(int enabled);
void rr_n64_each_hot_run(void (*note)(uint32_t pc, const uint32_t *words, uint32_t len));

/* Where the interpreter ran in mode 2 (gate G3), kept only when enabled: distinct (pc, word, reason) entries, instructions beyond
 * the table (counted without a site), and the entries as JSON rows [pc, word, "reason", count] separated by commas. */
int rr_n64_set_sites(int enabled);
size_t rr_n64_site_distinct(void);
uint64_t rr_n64_site_unlisted(void);
int rr_n64_write_sites(FILE *out);

/* What the core's own state leaves out and a quick state keeps: an RSP task waiting to go on, and the CPU's unsafe flags. */
size_t rr_n64_core_extra_size(void);
void rr_n64_core_extra(void *out, const void *in);

/* The CPU's speed, a player's option: the Count register, which every device of the core is clocked by, advances 2^divider times less per
 * instruction. Between two frames; in no quick state. */
void rr_n64_cpu_count_divider(unsigned divider);

int rr_n64_is_flow(uint32_t op);
int rr_n64_has_delay(uint32_t op);

/* FNV-1a 64 of the general registers, HI/LO, the PC and the COP0 registers. */
uint64_t rr_n64_cpu_state_hash(void);
uint32_t rr_n64_cpu_pc(void);
/* The frame buffer the VI shows now, as the game drew it (RDRAM, before the VI's filters and its dither noise, which changes every field): a
 * hash to tell a still picture from a moving one; 0 when the VI shows none. */
uint64_t rr_n64_shown_hash(void);

/* Multiplayer: the machine's deterministic state as named fields (VR4300, RSP memory and registers, RDP, MI/VI/AI/PI/RI/SI, PIF
 * RAM, the whole RDRAM, then the given save memory), folded as values in a fixed order; and the cartridge clock set to a
 * session's (`clock` seconds since 1970, then `*frames` / `fps` emulated seconds), the same date on every seat. */
uint64_t rr_n64_cpu_digest(const uint8_t *saves, size_t saves_size);
void rr_n64_cpu_session_clock(uint64_t clock, const uint64_t *frames, double fps);
void rr_n64_cpu_session_clock_keep(void);   /* after each frame: puts the session's clock back once the core has set up its devices */

#ifdef __cplusplus
}
#endif
#endif
