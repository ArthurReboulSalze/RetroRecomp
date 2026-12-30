/* When the disc drive tells a sector that had to wait.
 *
 * PSX-SPX, cdromdrive.md:
 * - "0x1f801803 (read, banks 1 and 3): HINTSTS": the interrupt type is one value, and the next interrupt is not delivered
 *   until the one that is there is acknowledged.
 * - "CDROM Incoming Data / Buffer Overrun Timings": a small delay separates the acknowledge from the next interrupt; a Data
 *   Request made in it still belongs to the old one.
 *
 * *planned is the cycle from which the waiting sector may be told; 0: nothing planned. A plan holds only while no interrupt is
 * there: one that comes will need an acknowledge of its own, and the delay runs again from that one. So the plan is dropped
 * when an interrupt is seen, and made anew by the acknowledge that clears it. The sector itself stays in `waiting`, which the
 * runtime keeps: dropping a plan never loses it.
 */
#ifndef PSXR_NOTICE_H
#define PSXR_NOTICE_H

#include <stdint.h>

/* After each write of the game to the acknowledge register. `pending`: what the write left. */
static inline void rr_notice_acknowledged(uint64_t *planned, uint64_t now, uint32_t delay, int waiting, int pending)
{
    if (waiting && !pending)
        *planned = now + delay; /* counted from the last write, also when a plan was there */
    else
        *planned = 0; /* no sector, or an interrupt still there: its own acknowledge comes here again */
}

/* Cycles until the runtime has to come back. 0: now, or late. UINT32_MAX: nothing planned. */
static inline uint32_t rr_notice_wait(uint64_t planned, uint64_t now)
{
    uint64_t left;

    if (planned == 0)
        return UINT32_MAX;
    if (planned <= now)
        return 0;
    left = planned - now;
    return left < UINT32_MAX ? (uint32_t)left : UINT32_MAX - 1u;
}

/* 1: tell the waiting sector now, and it is no longer planned. 0: not now. */
static inline int rr_notice_due(uint64_t *planned, uint64_t now, int waiting, int pending)
{
    if (*planned == 0)
        return 0;
    if (!waiting || pending) {
        /* Nothing to tell, or not before another acknowledge. A plan left here would soon be late, and rr_notice_wait
         * would answer 0 again and again while nothing can be told. */
        *planned = 0;
        return 0;
    }
    if (now < *planned)
        return 0;
    *planned = 0;
    return 1;
}

#endif
