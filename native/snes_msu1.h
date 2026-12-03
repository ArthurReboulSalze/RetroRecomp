/* The MSU-1 of a Super Nintendo game (music and data streamed from the player's own pack). Original RetroRecomp code: MIT.
 * snes_msu1.c stands in for the pinned engine's own file and answers the same calls (snes/msu1.h); this header is what the
 * backend, and the DMA unit, add to them. Without a pack nothing answers: $2000-$2007 are open bus, as on a plain cartridge. */
#ifndef RR_SNES_MSU1_H
#define RR_SNES_MSU1_H
#include <stdbool.h>
#include <stdint.h>
#include <wchar.h>

/* $00-$3F and $80-$BF, $2000-$2007. */
static inline bool rr_msu1_window(uint32_t address) { return (address & 0x40fff8u) == 0x2000u; }

/* The pack of `folder`: the prefix that has the most "<prefix>-<number>.pcm" files, or a "<prefix>.msu". False: there is none, the
 * chip stays absent. `streamed`: the music is read ahead by a small thread (the player's game); else when it is needed (checks). */
bool rr_msu1_open(const wchar_t *folder, bool streamed);
void rr_msu1_close(void);
/* Power-on and restart: nothing plays, nothing is selected; the chip is there when a pack is open and no match took it out. */
void rr_msu1_reset(void);
/* A match: the chip is absent on every seat until the game closes, whatever pack each player has. */
void rr_msu1_leave_out(void);

/* The chip in a quick state: registers and positions, never a sample or a path. Little-endian, always the same size. */
enum { RR_MSU1_STATE_BYTES = 64 };
void rr_msu1_state_save(uint8_t out[RR_MSU1_STATE_BYTES]);
bool rr_msu1_state_valid(const uint8_t in[RR_MSU1_STATE_BYTES]);
void rr_msu1_state_load(const uint8_t in[RR_MSU1_STATE_BYTES]);

/* Sound blocks that were not read in time and were left silent (the game's own timing never depends on them). */
uint64_t rr_msu1_late_blocks(void);
#endif
