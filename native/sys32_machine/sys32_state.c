/* See sys32_state.h. Original RetroRecomp code: MIT. */
#include "sys32_state.h"

#include <stdlib.h>
#include <string.h>

#include "sys32_board.h"
#include "sys32_video.h"

#define B sys32_board

static uint64_t take(const uint8_t *at, size_t size) {
    uint64_t value = 0;
    for (size_t i = 0; i < size; ++i) value |= (uint64_t)at[i] << 8 * i;
    return value;
}

static uint64_t host_value(const void *values, size_t size, size_t index) {
    switch (size) {
    case 1: return ((const uint8_t *)values)[index];
    case 2: return ((const uint16_t *)values)[index];
    case 4: return ((const uint32_t *)values)[index];
    default: return ((const uint64_t *)values)[index];
    }
}

void sys32_state_values(Sys32StateWalk *w, void *values, size_t size, size_t count) {
    size_t bytes = size * count;
    if (w->mode == SYS32_STATE_SAVE) {
        for (size_t i = 0; i < count; ++i) {
            uint64_t value = host_value(values, size, i);
            for (size_t n = 0; n < size; ++n) *w->at++ = (uint8_t)(value >> 8 * n);
        }
    } else if (w->mode == SYS32_STATE_LOAD) {
        for (size_t i = 0; i < count; ++i, w->at += size) {
            uint64_t value = take(w->at, size);
            switch (size) {
            case 1: ((uint8_t *)values)[i] = (uint8_t)value; break;
            case 2: ((uint16_t *)values)[i] = (uint16_t)value; break;
            case 4: ((uint32_t *)values)[i] = (uint32_t)value; break;
            default: ((uint64_t *)values)[i] = value; break;
            }
        }
    } else if (w->mode == SYS32_STATE_HASH) {
        /* Eight bytes at a time: the values are joined, so the result does not depend on the host. */
        uint64_t joined = 0;
        size_t filled = 0;
        for (size_t i = 0; i < count; ++i) {
            joined |= host_value(values, size, i) << 8 * filled;
            filled += size;
            if (filled < 8 && i + 1 < count) continue;
            w->hash = (w->hash ^ joined) * 1099511628211u;
            w->hash ^= w->hash >> 29;
            joined = 0;
            filled = 0;
        }
    }
    w->bytes += bytes;
}

void sys32_state_small(Sys32StateWalk *w, int *value, int limit) {
    uint32_t v = (uint32_t)*value;
    SYS32_STATE(w, v);
    if (w->mode != SYS32_STATE_LOAD) return;
    if (v > (uint32_t)limit) w->good = false;
    else *value = (int)v;
}

static void walk_cpus(Sys32StateWalk *w) {
    sys32_v60_walk(w);
    sys32_sound_cpu_walk(w);
    sys32_v25_walk(w);
    sys32_sched_walk(w);
    SYS32_STATE(w, B.frame);
    SYS32_STATE_ARRAY(w, B.irq_control);
    SYS32_STATE_ARRAY(w, B.sound_irq_control);
    SYS32_STATE(w, B.sound_irq_input);
    SYS32_STATE(w, B.sound_irq_vector);
    SYS32_STATE(w, B.v60_line);
    SYS32_STATE(w, B.z80_line);
    SYS32_STATE(w, B.z80_reset);
}

static void walk_memories(Sys32StateWalk *w) {
    SYS32_STATE_ARRAY(w, B.workram);
    SYS32_STATE_ARRAY(w, B.videoram);
    SYS32_STATE_ARRAY(w, B.spriteram);
    SYS32_STATE_ARRAY(w, B.paletteram);
    SYS32_STATE_ARRAY(w, B.mixer);
    SYS32_STATE_ARRAY(w, B.shared);
    sys32_state_values(w, sys32_sprite_frame, 2, sizeof(sys32_sprite_frame) / 2);
    SYS32_STATE(w, B.sound_dummy);
    SYS32_STATE(w, B.sound_bank);
    SYS32_STATE_ARRAY(w, B.sprite_control);
    SYS32_STATE_ARRAY(w, B.sprite_latched);
    /* The count goes below zero in the sprite chip's manual mode: kept as it is. */
    uint32_t count = (uint32_t)B.sprite_render_count;
    SYS32_STATE(w, count);
    B.sprite_render_count = (int)count;
    sys32_state_small(w, &B.sprite_buffer, 1);
    SYS32_STATE(w, B.tilebank_external);
    SYS32_STATE(w, B.display_enable);
    uint8_t io[SEGA_IO_5296_STATE_BYTES];
    sega_io_5296_state_get(&B.io, io);
    SYS32_STATE_ARRAY(w, io);
    if (w->mode == SYS32_STATE_LOAD) sega_io_5296_state_set(&B.io, io);
    SYS32_STATE_ARRAY(w, B.comm_shared);
    SYS32_STATE(w, B.comm_cn);
    SYS32_STATE(w, B.comm_fg);
    SYS32_STATE(w, B.random_seed);
    SYS32_STATE(w, B.extra.adc_shift);
    SYS32_STATE_ARRAY(w, B.extra.counter);
    SYS32_STATE_ARRAY(w, B.extra.counter_start);
    sys32_eeprom_walk(w);
    sys32_sound_walk(w);
}

static const uint32_t MAGIC = 0x32335953;       /* "SY32" */

static void walk_all(Sys32StateWalk *w) {
    uint32_t magic = MAGIC, version = SYS32_STATE_VERSION, kind = (uint32_t)(B.kind | B.extra.module << 8);
    SYS32_STATE(w, magic);
    SYS32_STATE(w, version);
    SYS32_STATE(w, kind);
    if (magic != MAGIC || version != SYS32_STATE_VERSION || kind != (uint32_t)(B.kind | B.extra.module << 8)) w->good = false;
    if (!w->good) return;
    walk_cpus(w);
    walk_memories(w);
}

size_t sys32_state_bytes(void) {
    static size_t bytes;
    if (!bytes) {
        Sys32StateWalk w = {SYS32_STATE_COUNT, NULL, 0, 0, true};
        walk_all(&w);
        bytes = w.bytes;
    }
    return bytes;
}

void sys32_state_save(uint8_t *block) {
    Sys32StateWalk w = {SYS32_STATE_SAVE, block, 0, 0, true};
    walk_all(&w);
}

bool sys32_state_load(const uint8_t *block, size_t size) {
    static uint8_t *before;                     /* made once, at the first load */
    if (size != sys32_state_bytes() || (!before && !(before = malloc(size)))) return false;
    sys32_state_save(before);
    Sys32StateWalk w = {SYS32_STATE_LOAD, (uint8_t *)(uintptr_t)block, 0, 0, true};
    walk_all(&w);
    if (w.good) return true;
    w = (Sys32StateWalk){SYS32_STATE_LOAD, before, 0, 0, true};
    walk_all(&w);
    return false;
}

static uint64_t hash(void (*walk)(Sys32StateWalk *)) {
    Sys32StateWalk w = {SYS32_STATE_HASH, NULL, 0, 14695981039346656037u, true};
    walk(&w);
    return w.hash;
}

uint64_t sys32_state_cpu_hash(void) { return hash(walk_cpus); }
uint64_t sys32_state_ram_hash(void) { return hash(walk_memories); }
