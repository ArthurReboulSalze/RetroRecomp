/* Appended to the engine's dvc.c (Retro-Recomp's own code, MIT): the cartridge's registers, RAM, streams, pictures and sound.
 * The structure is copied whole and its pointers cleared: what they point to follows, each in a room of a fixed size. The ROM is the
 * player's file, the same after a load. */
#include "cdi_dvc_state.h"

typedef struct {
    uint32_t vin_len, ain_len, has_shown, queue_size;
} rr_dvc_tail;

#define RR_DVC_SHOWN (RR_DVC_MAX_MB_W * 16u * RR_DVC_MAX_MB_H * 16u * 4u)

size_t rr_dvc_state_size(void) {
    return sizeof(dvc) + sizeof(rr_dvc_tail) + RR_DVC_RAM + DVC_FRAMES * (size_t)RR_DVC_PICTURE_I420 + RR_DVC_SHOWN + 2 * (size_t)RR_DVC_SPLIT +
           rr_mpeg1v_state_size() + rr_mpeg1a_state_size();
}

int rr_dvc_state_save(const dvc *d, uint8_t *out) {
    rr_dvc_tail tail;
    const size_t queued = d->width > 0 && d->height > 0 ? (size_t)d->width * d->height * 3 / 2 : 0;
    const size_t shown = d->shown ? (size_t)d->shown_w * d->shown_h * 4 : 0;
    if (!d->rom || d->vin.len > RR_DVC_SPLIT || d->ain.len > RR_DVC_SPLIT || queued > RR_DVC_PICTURE_I420 || shown > RR_DVC_SHOWN) return 0;
    memset(out, 0, rr_dvc_state_size());
    {
        dvc copy;
        memcpy(&copy, d, sizeof copy);
        copy.ram = NULL; copy.rom = NULL; copy.vdec = NULL; copy.adec = NULL; copy.shown = NULL; copy.log = 0;
        memset(&copy.vin, 0, sizeof copy.vin);
        memset(&copy.ain, 0, sizeof copy.ain);
        memset(copy.queue, 0, sizeof copy.queue);
        memcpy(out, &copy, sizeof copy);
    }
    out += sizeof(dvc);
    tail.vin_len = (uint32_t)d->vin.len; tail.ain_len = (uint32_t)d->ain.len; tail.has_shown = shown != 0; tail.queue_size = (uint32_t)queued;
    memcpy(out, &tail, sizeof tail);
    out += sizeof tail;
    memcpy(out, d->ram, RR_DVC_RAM);
    out += RR_DVC_RAM;
    /* only the pictures waiting: what an empty place holds is never read */
    for (int i = 0; i < DVC_FRAMES; i++, out += RR_DVC_PICTURE_I420)
        if (i < d->queued && d->queue[i]) memcpy(out, d->queue[i], queued);
    if (shown) memcpy(out, d->shown, shown);
    out += RR_DVC_SHOWN;
    if (d->vin.len) memcpy(out, d->vin.buf, d->vin.len);
    out += RR_DVC_SPLIT;
    if (d->ain.len) memcpy(out, d->ain.buf, d->ain.len);
    out += RR_DVC_SPLIT;
    if (!rr_mpeg1v_state_save(d->vdec, out)) return 0;
    return rr_mpeg1a_state_save(d->adec, out + rr_mpeg1v_state_size());
}

static uint64_t mix(uint64_t hash, const uint8_t *at, size_t left) {
    for (uint64_t word; left >= 8; left -= 8, at += 8) {
        memcpy(&word, at, 8);
        hash = (hash ^ word) * 0x100000001b3ull;
        hash ^= hash >> 32;
    }
    for (; left; left--, at++) hash = (hash ^ *at) * 0x100000001b3ull;
    return hash;
}

uint64_t rr_dvc_digest(const dvc *d, uint64_t hash) {
    dvc copy;
    memcpy(&copy, d, sizeof copy);
    copy.ram = NULL; copy.rom = NULL; copy.vdec = NULL; copy.adec = NULL; copy.shown = NULL; copy.log = 0;
    copy.vin.buf = NULL; copy.vin.cap = 0; copy.ain.buf = NULL; copy.ain.cap = 0;
    memset(copy.queue, 0, sizeof copy.queue);
    hash = mix(hash, (const uint8_t *)&copy, sizeof copy);
    return d->ram ? mix(hash, d->ram, RR_DVC_RAM) : hash;
}

int rr_dvc_state_load(dvc *d, const uint8_t *in) {
    rr_dvc_tail tail;
    dvc next;
    if (!d->rom) return 0;
    memcpy(&next, in, sizeof next);
    memcpy(&tail, in + sizeof(dvc), sizeof tail);
    if (tail.vin_len > RR_DVC_SPLIT || tail.ain_len > RR_DVC_SPLIT || tail.queue_size > RR_DVC_PICTURE_I420 || next.queued < 0 || next.queued > DVC_FRAMES ||
        next.out_count < 0 || next.out_count > DVC_AUDIO || next.out_head < 0 || next.out_head >= DVC_AUDIO ||
        (tail.has_shown && (next.shown_w <= 0 || next.shown_h <= 0 || (size_t)next.shown_w * next.shown_h * 4 > RR_DVC_SHOWN)))
        return 0;
    next.ram = d->ram; next.rom = d->rom; next.vdec = d->vdec; next.adec = d->adec; next.shown = d->shown; next.log = d->log;
    next.vin = d->vin; next.ain = d->ain;
    memcpy(next.queue, d->queue, sizeof next.queue);
    /* The pictures' room follows the stream's size: given again when the size differs. */
    if (next.width != d->width || next.height != d->height || (tail.queue_size && !next.queue[0])) {
        for (int i = 0; i < DVC_FRAMES; i++) {
            free(next.queue[i]);
            next.queue[i] = tail.queue_size ? malloc(tail.queue_size) : NULL;
        }
    }
    free(next.shown);
    next.shown = NULL;
    if (tail.has_shown && !(next.shown = malloc((size_t)next.shown_w * next.shown_h * 4))) return 0;
    memcpy(d, &next, sizeof *d);
    in += sizeof(dvc) + sizeof tail;
    memcpy(d->ram, in, RR_DVC_RAM);
    in += RR_DVC_RAM;
    for (int i = 0; i < DVC_FRAMES; i++, in += RR_DVC_PICTURE_I420)
        if (i < d->queued && d->queue[i]) memcpy(d->queue[i], in, tail.queue_size);
    if (tail.has_shown) memcpy(d->shown, in, (size_t)d->shown_w * d->shown_h * 4);
    in += RR_DVC_SHOWN;
    d->vin.len = 0;
    if (tail.vin_len && !put(&d->vin, in, tail.vin_len)) return 0;
    in += RR_DVC_SPLIT;
    d->ain.len = 0;
    if (tail.ain_len && !put(&d->ain, in, tail.ain_len)) return 0;
    in += RR_DVC_SPLIT;
    if (!rr_mpeg1v_state_load(d->vdec, in)) return 0;
    return rr_mpeg1a_state_load(d->adec, in + rr_mpeg1v_state_size());
}
