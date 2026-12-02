/* What Retro-Recomp adds to the pinned CD-i engine (our own code, MIT): included by the engine files the converter adapts
 * (retrorecomp/cdi_engine.py) and by the probe. */
#ifndef RR_CDI_MACHINE_H
#define RR_CDI_MACHINE_H

#include <stdint.h>

/* The player's clock: seconds since 1970-01-01 00:00:00 as the date and time the clock chip holds (second, minute, hour, day of the week 1-7,
 * day, month, year in the century), and back. No host clock and no time zone: the machine's time is its start date and its own clock. */
void rr_cdi_civil(int64_t seconds, int out[7]);
int64_t rr_cdi_seconds(int year, int month, int day, int hour, int minute, int second);

/* The gain of an attenuation of the player's volume control, in 1/32768: the engine's own formula (decibels), as a table of integers so that
 * Windows and Linux mix the same samples. 0 is full, 127 the last step before silence. */
extern const uint16_t rr_cdi_gain[128];

/* The machine's private state (cdi_access.inc, compiled at the end of the engine's cdi.c). */
struct cdi;
/* Before the reset: the date the player's clock starts from. */
void rr_cdi_start(struct cdi *m, int64_t start);
/* Instructions run by a native step, and by the interpreter. */
void rr_cdi_counts(const struct cdi *m, unsigned long long *native, unsigned long long *interpreted);
/* The press that starts the disc from the player's own menu, by field since the reset: 1 and the pointer when the script sets it on this field.
 * The place is the PLAY CD-I button of the 220 F2's menu, which is up after about 3 seconds. */
int rr_cdi_play(int field, int *x, int *y, int *buttons);
/* The 8 KiB of battery memory; its last eight bytes are the clock's registers, never part of a save. */
uint8_t *rr_cdi_nvram(struct cdi *m);
#define RR_CDI_NVRAM_BYTES 0x1ff8

typedef struct {
    uint64_t ram, cpu, picture;
    long long clock;
    uint32_t pc;
    int halted;
} RrCdiHashes;
void rr_cdi_hashes(const struct cdi *m, RrCdiHashes *out);

#endif
