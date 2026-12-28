/* Retro-Recomp Commodore 64 session: one game (its disk images) running on the staged VirtualC64 core, driven frame by frame.
 * Original Retro-Recomp code, MIT. The core it is linked with is MPL-2.0 (VirtualC64), MIT (its CPU Peddle) and GPL-2.0-or-later (reSID,
 * the sound chip), so a program built with it is distributed under the GPL (licenses/virtualc64.md).
 *
 * A C interface, so that the player (with the host kit) and the conversion's headless runs share one session. Everything the host does
 * happens between two calls of rr_c64_frame, where the machine stands at an instruction boundary of its 6510, a few cycles after the end
 * of the picture (this loop is the core's own, bit for bit): the inputs, the disk
 * changes, the saves and the loads. Nothing of this PC (its clock, its files, its speed) reaches the machine.
 *
 * The start is the player's own gesture, scripted: the first disk goes in the drive, the start command is typed at BASIC's READY, then RUN
 * at the next one. The script is part of the machine's state. */
#ifndef RR_C64_SESSION_H
#define RR_C64_SESSION_H
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RR_C64_MAX_DISKS 8
/* The blank, formatted disk every game has beside its own, for a game that saves to a separate disk; an index no game disk can take. */
#define RR_C64_SAVE_DISK RR_C64_MAX_DISKS
#define RR_C64_PICTURE_WIDTH 384                       /* the 320 of the screen and 32 of border on each side */
#define RR_C64_PICTURE_MAX_HEIGHT 284
#define RR_C64_AUDIO_RATE 44100

enum { RR_C64_JOY_UP = 1, RR_C64_JOY_DOWN = 2, RR_C64_JOY_LEFT = 4, RR_C64_JOY_RIGHT = 8, RR_C64_JOY_FIRE = 16 };

/* The keys: the 64 crossings of the keyboard's matrix (row * 8 + column, as the CIA reads them) and RESTORE, which is not in it. */
#define RR_C64_KEY(row, column) ((row) * 8 + (column))
#define RR_C64_KEY_RESTORE 64
#define RR_C64_KEYS 65

typedef struct RrC64Disk { const char *name; const uint8_t *data; uint32_t size; } RrC64Disk;       /* name: its extension tells the format (.d64, .g64) */
typedef struct RrC64Rom { const uint8_t *data; uint32_t size; } RrC64Rom;

typedef struct RrC64Game {
    const RrC64Disk *disks; unsigned disk_count;        /* in order; disk 0 goes in drive 8 */
    RrC64Rom kernal, basic, characters, drive;          /* the player's own: 8, 8, 4 and 16 KiB */
    const char *start;                                  /* what is typed at READY, without the Return: load"name",8,1 */
    int ntsc;
} RrC64Game;

typedef struct RrC64Session RrC64Session;

/* Opens the machine, powered on. NULL with a reason in `error` when it cannot run. One session per process is used. */
RrC64Session *rr_c64_open(const RrC64Game *game, char *error, size_t error_size);
void rr_c64_close(RrC64Session *s);

/* What the player holds, from the next frame on: control port 1 or 2 (games for one player read port 2), and every key. */
void rr_c64_joystick(RrC64Session *s, unsigned port, unsigned bits);
unsigned rr_c64_joystick_bits(const RrC64Session *s, unsigned port);
void rr_c64_keys(RrC64Session *s, const uint8_t held[RR_C64_KEYS]);

/* Runs one frame. 0: it ran; -1: the core failed (rr_c64_error). A JAM opcode is not a failure: the core goes on with the next
 * instruction, where a real 6510 stops until a reset (a known limit, docs/COMMODORE_64.md; rr_c64_jams counts the JAMs run). */
int rr_c64_frame(RrC64Session *s);
const char *rr_c64_error(const RrC64Session *s);
uint64_t rr_c64_frame_number(const RrC64Session *s);
uint64_t rr_c64_jams(const RrC64Session *s);
uint64_t rr_c64_drive_jams(const RrC64Session *s);        /* the same of the disk drive's own 6502 */

/* The start script: 1 until the first program is loaded and started (what a player would wait for); the frame it started at (RUN was typed, or it
 * started by itself), 0 before. */
int rr_c64_starting(const RrC64Session *s);
uint64_t rr_c64_started_frame(const RrC64Session *s);
int rr_c64_basic_line(const RrC64Session *s);             /* the line of the BASIC program that runs, -1 when none does */

/* The picture of the last frame, 0x00RRGGBB, RR_C64_PICTURE_WIDTH pixels a row; its height is the model's (PAL 284, NTSC 234). */
const uint32_t *rr_c64_picture(const RrC64Session *s);
int rr_c64_picture_height(const RrC64Session *s);
double rr_c64_aspect(const RrC64Session *s);             /* width over height as a television shows it (its pixels are narrower than square) */
double rr_c64_refresh_rate(const RrC64Session *s);       /* 50.125 (PAL), 59.826 (NTSC) */
/* The sound of the last frame, interleaved stereo int16 at RR_C64_AUDIO_RATE; returns the frames copied. Once read it is gone. */
size_t rr_c64_audio(RrC64Session *s, int16_t *pcm, size_t capacity_frames);

/* Drive 8. Changing a disk takes the machine what it takes a hand: the old one out, the light barrier seen, the new one in (about two seconds).
 * 0: started; -1: no such disk, or a change is still under way. */
int rr_c64_insert_disk(RrC64Session *s, unsigned index);
unsigned rr_c64_disk_index(const RrC64Session *s);       /* the disk in the drive, or the one going in */
unsigned rr_c64_disk_count(const RrC64Session *s);
int rr_c64_drive_turning(const RrC64Session *s);
double rr_c64_drive_track(const RrC64Session *s);        /* where its head is, 1 to 42 by halves */
/* The game is loading and its picture stands still: a host may run the frames unpaced (nothing changes in the machine). And how many did. */
int rr_c64_loading(const RrC64Session *s);
uint64_t rr_c64_loading_frames(const RrC64Session *s);

/* The instructions run on the core's interpreters since the start, per CPU and in their own unit, never added: the C64's 6510 and the drive's 6502
 * (an interrupt's entry counts as one). */
uint64_t rr_c64_interpreted(const RrC64Session *s);
uint64_t rr_c64_drive_interpreted(const RrC64Session *s);

/* Stage 1d, the native 6510: the instructions of the C64's 6510 that the generated code runs instead of Peddle (rr_native/RRNative.inc), counted apart and never
 * in the interpreted figure. Off after rr_c64_open: the host chooses (the player's --native-cpu and --peddle-cpu). Either way the frames are the same: that is the gate. */
void rr_c64_set_native(RrC64Session *s, int on);
uint64_t rr_c64_native(const RrC64Session *s);
/* The same for the disk drive's own 6502 (rr_native/RRDrive.inc), apart: off after rr_c64_open (the player's --native-drive and --peddle-drive). What the
 * generated code ran, by the drive's own table of shapes: instructions of its ROM (listed, not listed), of its RAM, where a game's loader sends code (observed,
 * swept, reused, not listed), and interrupt entries; the others are rr_c64_drive_interpreted. The frames are the same either way. */
void rr_c64_set_native_drive(RrC64Session *s, int on);
void rr_c64_drive_counts(const RrC64Session *s, uint64_t out[7]);
/* The table of shapes (retrorecomp/c64_shapes.py): what of the generated code's work counts as native. `teach` makes the machine record every instruction it runs (on
 * Peddle or on the generated code); `save` walks what the code left in memory and gives the table (malloc'd, freed by the caller); `load` takes one (0: refused, nothing is
 * counted as native). `counts` gives observed, swept, reused, rom_native, rom_interpreted and the game's instructions that the table does not know. */
void rr_c64_shapes_teach(RrC64Session *s, int on);
size_t rr_c64_shapes_save(RrC64Session *s, uint8_t **out);
int rr_c64_shapes_load(RrC64Session *s, const void *data, size_t size);
void rr_c64_shapes_counts(const RrC64Session *s, uint64_t out[6]);
/* What stayed on Peddle while the generated code runs: out[0] interrupt entries and out[1] instructions taken with a flag pending, ops[op] the opcodes it does not
 * write; out[2], the interrupt entries the generated code ran. */
void rr_c64_peddle_counts(const RrC64Session *s, uint64_t out[3], uint64_t ops[256]);

/* Evidence of the last frame for a trace (no clock, nothing of the host). */
typedef struct RrC64FrameInfo {
    uint64_t frame, video, pcm, ram, drive;             /* hashes of the picture, of this frame's samples, of the 64 KiB, of the drive's RAM and its CPU */
    uint16_t pc; uint8_t a, x, y, sp, p;
    uint32_t samples;
    int nonblack, audible;
} RrC64FrameInfo;
void rr_c64_frame_info(const RrC64Session *s, RrC64FrameInfo *info);
const uint8_t *rr_c64_ram(const RrC64Session *s);       /* the 64 KiB, for the conversion's reads */

/* What the game wrote to its disks: the half-tracks (the disk's own GCR bits) that differ from the images, whatever the format; the images never
 * change. serialize: malloc'd bytes (versioned, with a checksum), 0 when nothing was written. restore: before the first frame; 0 done, 3 not valid
 * (nothing is changed). refused: whether these bytes are not valid, 0 or 3; the machine is not touched. pending: 1 once each time the drive stops after it wrote. */
size_t rr_c64_writes_serialize(const RrC64Session *s, uint8_t **out);
int rr_c64_writes_restore(RrC64Session *s, const uint8_t *data, size_t size);
int rr_c64_writes_refused(RrC64Session *s, const uint8_t *data, size_t size);
int rr_c64_writes_pending(RrC64Session *s);
unsigned rr_c64_writes_count(const RrC64Session *s);    /* half-tracks that differ */

/* The whole machine between two frames: the C64, the drive, the disk in it, the disks written and taken out, the start script and the inputs held.
 * state_size is the most rr_c64_state_save writes now. save: the bytes written (0: it does not fit). load: 1 done, 0 refused (another game, another
 * size, damaged), the machine unchanged when the refusal comes before anything is read. */
size_t rr_c64_state_bound(const RrC64Session *s);
size_t rr_c64_state_save(const RrC64Session *s, void *buffer, size_t capacity);
int rr_c64_state_load(RrC64Session *s, const void *buffer, size_t size);

#ifdef __cplusplus
}
#endif
#endif
