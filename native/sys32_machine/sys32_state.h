/* The state of the System 32 board, between two frames: one walk over every field that decides the next frame, in a fixed order and byte order,
 * that saves, loads, hashes or counts. A field added to the board is added to the walk once. Original RetroRecomp code: MIT. */
#ifndef SYS32_STATE_H
#define SYS32_STATE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Raised when the walk changes: an older state is refused. */
enum { SYS32_STATE_VERSION = 2 };              /* 2: the sprite blend planes */

typedef enum { SYS32_STATE_COUNT, SYS32_STATE_SAVE, SYS32_STATE_LOAD, SYS32_STATE_HASH } Sys32StateMode;

typedef struct Sys32StateWalk {
    Sys32StateMode mode;
    uint8_t *at;                /* saving and loading */
    size_t bytes;               /* of what was walked */
    uint64_t hash;
    bool good;                  /* loading: false once something is out of its range */
} Sys32StateWalk;

/* One array of `count` values of `size` bytes (1, 2, 4 or 8) each, in the host's memory. */
void sys32_state_values(Sys32StateWalk *walk, void *values, size_t size, size_t count);
#define SYS32_STATE(walk, field) sys32_state_values(walk, &(field), sizeof(field), 1)
#define SYS32_STATE_ARRAY(walk, array) sys32_state_values(walk, (array), sizeof((array)[0]), sizeof(array) / sizeof((array)[0]))
/* A value of fewer than 32 bits kept as 32 (booleans, small numbers), refused above `limit` when loading. */
void sys32_state_small(Sys32StateWalk *walk, int *value, int limit);

/* The parts, each in the file that owns its variables. */
void sys32_sched_walk(Sys32StateWalk *walk);
void sys32_v60_walk(Sys32StateWalk *walk);
void sys32_sound_cpu_walk(Sys32StateWalk *walk);
void sys32_sound_walk(Sys32StateWalk *walk);
void sys32_v25_walk(Sys32StateWalk *walk);
void sys32_eeprom_walk(Sys32StateWalk *walk);

size_t sys32_state_bytes(void);
void sys32_state_save(uint8_t *block);
/* False: refused, the board is as it was (a state that turns out bad half way is put back). */
bool sys32_state_load(const uint8_t *block, size_t size);
/* Registers, clocks, lines and timers; and every memory. Together all that decides the next frame. */
uint64_t sys32_state_cpu_hash(void);
uint64_t sys32_state_ram_hash(void);

#ifdef __cplusplus
}
#endif
#endif
