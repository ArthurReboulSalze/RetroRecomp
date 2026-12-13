/* The adapter beside the Mega Drive's adapted runtime (retrorecomp/s32x_patch.py puts the calls in its staged files; docs/SEGA_32X.md, section 4). */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

enum { RR_S32X_WIDTH = 320 };

/* Power on: the cartridge stays the caller's. */
void rr_s32x_power(const uint8_t *cartridge, size_t size);

/* An access of the 68000, the Z80's window or the VDP's DMA, 1 or 2 bytes, at the machine's own time; false when the adapter does not answer there. */
bool rr_s32x_access(bool write, uint32_t address, unsigned size, unsigned *value);
/* What an instruction fetch or a guard would read there, without an effect: the vectors and the windows on the cartridge only. */
bool rr_s32x_peek(uint32_t address, unsigned size, unsigned *value);
/* The place in the cartridge a 68000 address shows now, or UINT32_MAX. */
uint32_t rr_s32x_place(uint32_t pc);

/* A line of the Mega Drive begins: the blanking of this one and the next is told to the board. `height`: the lines shown. */
void rr_s32x_line_begin(unsigned line, unsigned height);
/* It has run: the two SH-2 join it. */
void rr_s32x_line_end(void);
/* A row of 256 or 320 points, and which of them nothing covers: mixed in place into 320 points. Returns how many there are then. */
int rr_s32x_row(int line, uint32_t *row, const uint8_t *backdrop, int width);
/* True from the line the adapter is on: the picture is 320 points wide. */
bool rr_s32x_wide(void);

/* The waits of the 68000 (s32x_wait68.inc, in the staged glue.c): whether they are jumped, how many instructions were (counted as run as well), the start of a frame, an instruction that no wait
   has, and a write to main RAM by another than the 68000. */
bool rr_s32x_jumps(void);
extern uint64_t rr_s32x_main_jumped;
void rr_s32x_main_frame(void);
void rr_s32x_main_busy(void);
void rr_s32x_main_wake(void);

/* In the staged fiber_compat.c: what the paused processors left below their stacks is cleared. A snapshot holds the slots of their frames that nothing reads: so that a replay fills them as the first run did. */
void rr_s32x_stacks_clean(void);
/* In the staged glue.c and genesis_machine.c: whether a byte of the Mega Drive half's snapshot is in the image of a paused processor's stack. */
bool rr_s32x_in_a_stack(const void *half, size_t at);
size_t rr_s32x_bus_stack(const uint8_t *part);

/* The PWM of the frame that ended, added to its FM samples (stereo). */
void rr_s32x_sound(int16_t *fm, size_t frames);

/* What a quick state adds to the Mega Drive's. `valid` before anything is changed, then `load`. */
size_t rr_s32x_state_size(void);
void rr_s32x_state_save(void *out);
bool rr_s32x_state_valid(const void *in);
void rr_s32x_state_load(const void *in);

/* What the player's title and menu ask: the 68000's interpreted instructions, else those of the two SH-2. Never added: the report has each apart. */
uint64_t rr_s32x_interpreted(void);

/* Multiplayer: the Mega Drive half's in-process snapshot and digest (md_backend.c, glue.c), with the adapter's. */
size_t rr_s32x_snap_bound(void);
size_t rr_s32x_snap_save(void *buffer, size_t capacity);
bool rr_s32x_snap_load(const void *buffer, size_t size);
uint64_t rr_s32x_digest(void);
/* Some frames, back, the same frames, back: false when they were not the same. The machine is left as it was. */
bool rr_s32x_rollback(uint16_t p1, uint16_t p2);

/* One JSON fragment, beginning with a comma. */
void rr_s32x_report(FILE *file);
