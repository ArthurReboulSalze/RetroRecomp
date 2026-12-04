/* One Mega-CD over the pinned engine (Retro-Recomp's own code, MIT): what the conversion's probe and the game's player use of it. The machine lives on
 * emulated time only; one machine per process (the engine's own limit). The zone's video standard is compiled in (RR_MEGACD_PAL). */
#ifndef RR_MEGACD_MACHINE_H
#define RR_MEGACD_MACHINE_H
#include <stdint.h>
#include "machine.h"

#ifdef __cplusplus
extern "C" {
#endif

enum { RR_MEGACD_BIOS = SEGACD_BIOS_BYTES, RR_MEGACD_BACKUP = SEGACD_BACKUP_BYTES };
/* The region register the programs read (bit 5 clear: the CD unit is there). */
enum { RR_MEGACD_JP = 0x00, RR_MEGACD_US = 0x80, RR_MEGACD_EU = 0xC0 };

/* Every instruction run so far, native and interpreted, per processor: never added together. */
typedef struct {
    uint64_t native[3], interpreted[3];              /* main 68000, the CD unit's 68000, the sound Z80 */
    uint64_t open_bus[2], address_errors[2];         /* accesses nothing answers, words at odd addresses: both 68000 */
    uint32_t cdda_faults;                            /* CD audio sectors or samples that were not played */
    uint8_t unknown_command;                         /* the last drive command the machine does not know, or 0 */
} RrMegaCdCounts;

/* The native code of a game (generated); RR_NO_STEPS for a machine that interprets everything. */
extern const SegaCDNativeProgram rr_megacd_program;

typedef struct {
    void (*pcm)(void *user, uint64_t clock, int16_t left, int16_t right);        /* RF5C164, 12.5 MHz clock */
    void (*cdda)(void *user, uint64_t clock, int16_t left, int16_t right);
    void (*chip)(void *user, uint64_t clock, uint8_t port, uint8_t value);       /* YM2612 and PSG writes, as the engine numbers the ports */
    void *user;
} RrMegaCdSound;

/* The machine of one zone, powered on with the player's BIOS and the 8 KiB of backup memory (NULL: blank, which games refuse). 0 when it cannot start. */
int rr_megacd_start(const uint8_t bios[RR_MEGACD_BIOS], uint8_t zone, const uint8_t *backup, const RrMegaCdSound *sound);
void rr_megacd_stop(void);
/* The disc (megacd_disc.h fills both). 0 when its table is not one the drive can mount. */
int rr_megacd_insert(const SegaCDTOC *toc, SegaCDReadSector read, void *user);
/* The pads plugged in both ports: three buttons (0) or six. Before the first frame. */
void rr_megacd_pads(int six_buttons);
/* One frame with the pads held as given (bits 0-11: up down left right B C A start Z Y X mode). 0, or the reason the machine stopped for good. */
int rr_megacd_frame(uint16_t pad1, uint16_t pad2);
/* What stopped it, in words, with the program counters; empty while it runs. */
void rr_megacd_fault(char *text, size_t size);
void rr_megacd_counts(RrMegaCdCounts *counts);
/* Digest of what the game computes: both 68000, the memories, the VDP, the Z80, the drive, the picture and every sound event since the start. */
uint64_t rr_megacd_hash(void);
/* The digest of a match: that one, and what it leaves out because it shows only later (the sample chip, the CD controller, the rotation chip, the drive's dates, the gate array,
 * the gun). Named fields, never a structure's padding: the same on Windows and Linux. */
uint64_t rr_megacd_session_hash(void);
SegaCDMachine *rr_megacd(void);
/* The digest of every sound event since the start; `value`: continue from that one (a state loaded). */
uint64_t rr_megacd_sound_digest(const uint64_t *value);
/* The state between two frames (megacd_state.c), for this build and this disc only. The load changes nothing when it returns 0. */
size_t rr_megacd_state_bytes(void);
void rr_megacd_state_save(uint8_t *out);
int rr_megacd_state_load(const uint8_t *in, size_t size);
const uint8_t *rr_megacd_backup(void);
/* 1 when a program wrote the backup memory since the start. */
int rr_megacd_backup_changed(void);
/* The clock (12.5 MHz) up to which every sound event of the machine has been given. */
uint64_t rr_megacd_clock(void);

/* Records every distinct instruction the interpreter runs (processor, address, words), for the native steps of a conversion; 0 when the file cannot be written. */
void rr_megacd_observe(void);
/* Stops keeping them (what was kept stays), and walks what was kept: the words of each 68000 instruction, four bytes at each Z80 address. */
void rr_megacd_observe_pause(void);
void rr_megacd_each_observed(void (*m68k)(unsigned cpu, uint32_t pc, const uint16_t *words, unsigned count), void (*z80)(uint16_t address, const uint8_t bytes[4]));
int rr_megacd_observed(const char *path, uint32_t *count);

#ifdef __cplusplus
}
#endif
#endif
