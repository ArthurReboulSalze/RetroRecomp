/* What Retro-Recomp adds to the pinned CD-i engine (our own code, MIT): included by the engine files the converter adapts
 * (retrorecomp/cdi_engine.py) and by the game. */
#ifndef RR_CDI_MACHINE_H
#define RR_CDI_MACHINE_H

#include <stddef.h>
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
/* Instructions run in a translated region, by a native step, and by the interpreter. */
void rr_cdi_counts(const struct cdi *m, unsigned long long *translated, unsigned long long *native, unsigned long long *interpreted);
/* The machine's time, in its own clocks (15 MHz). */
long long rr_cdi_clock(const struct cdi *m);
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

/* The whole machine between two fields, in a fixed order of members and without a pointer (little-endian hosts): the same bytes on Windows and Linux. */
/* A game on several discs (cdi_disc.c): how many it holds, the one in the drive (from 0), and putting another one there (0: there is none). */
struct disc;
int rr_cdi_disc_count(const struct disc *d);
int rr_cdi_disc_current(const struct disc *d);
int rr_cdi_disc_select(struct disc *d, int index);

/* The drive's tray (cdi_access.inc), for a change of disc as a hand does it. SLAVE_TRAY_... (slave.h); moving it is the machine's own command, which the software sees;
 * 0: the slave is in the middle of another command, ask again next field. While the tray goes out nothing can be read. */
int rr_cdi_tray(const struct cdi *m);
int rr_cdi_tray_move(struct cdi *m, int out);
/* The disc the drive reads, without a word to the slave: after a state is loaded (the slave's side is in the state). */
void rr_cdi_disc_attach(struct cdi *m, struct disc *d);

size_t rr_cdi_state_size(void);
/* 0: the Digital Video cartridge could not take its part (a stream over its room, a damaged state). */
int rr_cdi_state_save(const struct cdi *m, uint8_t *out);
int rr_cdi_state_load(struct cdi *m, const uint8_t *in);
/* The same members hashed, the picture left out. */
uint64_t rr_cdi_digest(const struct cdi *m);

#endif
