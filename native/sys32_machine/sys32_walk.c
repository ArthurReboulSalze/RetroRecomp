/* The walk of a state over its values (sys32_state.h): what each field goes through. Original RetroRecomp code: MIT. */
#include "sys32_state.h"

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
