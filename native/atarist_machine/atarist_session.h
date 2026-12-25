/* Retro-Recomp Atari ST session: one game (its floppy images) running on Hatari, driven frame by frame. Original Retro-Recomp
 * code, MIT; it is linked with Hatari (GPL-2.0, licenses/hatari.md), so a program built with it is distributed under the GPL.
 *
 * A C interface over Hatari's libretro core, so that the player (with the host kit) and the conversion's tools share one session:
 * the reference run, the native run and the windowed game all go through these functions. The session is the libretro frontend:
 * it answers Hatari's environment calls itself and serves the TOS image and the floppy images from memory through a libretro
 * virtual file system, so no game or firmware byte is written to a file and nothing of the host (configuration, clock) leaks into
 * the machine. Hatari keeps its state in globals: there is one session per process. */
#ifndef RR_ATARIST_SESSION_H
#define RR_ATARIST_SESSION_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RR_ST_MAX_DISKS 8
/* The blank save disk every game has beside its own: a formatted, empty 720 KiB floppy built in memory, for the games that save to a
 * separate disk. It has an index of its own (no game disk can take it), so what is written to it stays with it whatever the number of
 * disks of the export. Nothing of it reaches the machine until the player inserts it (rr_st_insert_disk). */
#define RR_ST_SAVE_DISK RR_ST_MAX_DISKS
#define RR_ST_PICTURE_MAX_WIDTH 832
#define RR_ST_PICTURE_MAX_HEIGHT 620

/* Joystick bits of a port. */
enum { RR_ST_JOY_UP = 1, RR_ST_JOY_DOWN = 2, RR_ST_JOY_LEFT = 4, RR_ST_JOY_RIGHT = 8, RR_ST_JOY_FIRE = 16 };

typedef struct RrStDisk { const char *name; const uint8_t *data; uint32_t size; } RrStDisk;   /* name: its extension tells the format */

typedef struct RrStGame {
    const RrStDisk *disks; unsigned disk_count;   /* in order; disk 0 is in drive A at start */
    const uint8_t *tos; uint32_t tos_size;         /* the TOS image the machine boots (the player's own, or EmuTOS) */
    const char *machine;                           /* "st", "megast" or "ste" */
    unsigned memory_kb;                            /* ST RAM: 512, 1024, 2048 or 4096 */
    void (*log)(const char *line);                 /* Hatari's messages, for diagnostics; NULL: quiet */
    /* The program the desktop starts once GEM is up ("A:\\NAME.PRG"), through the TOS's own autostart line (#Z) of a
     * desktop file Hatari serves in memory (its inffile.c; TOS 1.04 and EmuTOS); NULL: none. */
    const char *autostart;
    /* The resolution the desktop starts in ("low", "med" or "high"), through the same desktop file (TOS 1.04 and EmuTOS); NULL:
     * the TOS's own. A game that asks for more than the low resolution has it from its reviewed table (retrorecomp/atarist_notes.py). */
    const char *resolution;
    /* The MFP's timer D: 0 runs Hatari's patch of it (the TOS's own start of the timer is slowed down), 1 the machine as it is
     * (docs/ATARI_ST.md, known limits). A game's mode is chosen by the conversion and fixed in the exported game. */
    int timer_d_exact;
} RrStGame;

typedef struct RrStSession RrStSession;

/* Opens the machine with its first disk in drive A. NULL with a reason in `error` when it cannot run. */
RrStSession *rr_st_open(const RrStGame *game, char *error, size_t error_size);

/* Inputs of the next frame: a joystick (port 0 is the mouse port, port 1 the joystick port), the mouse (relative motion), a key
 * (a libretro key code, pressed or released). */
void rr_st_joystick(RrStSession *s, unsigned port, unsigned bits);
/* What the machine was last given on a joystick port (the numbering of rr_st_joystick), for the live input check. */
unsigned rr_st_joystick_bits(const RrStSession *s, unsigned port);
void rr_st_mouse(RrStSession *s, int dx, int dy, int left, int right);
/* The movement given that Hatari has not polled yet. A frame can end without a poll (the IKBD polls on its own timer, 150,000 cycles, longer than a frame at 60 Hz or in
 * monochrome), so a snapshot carries it. */
void rr_st_mouse_pending(const RrStSession *s, int *dx, int *dy);
void rr_st_mouse_set_pending(RrStSession *s, int dx, int dy);
void rr_st_key(RrStSession *s, unsigned retrok, int down);

/* Changes the disk in drive A (index into the game's disks). 0: done. */
int rr_st_insert_disk(RrStSession *s, unsigned index);
unsigned rr_st_disk_index(const RrStSession *s);
unsigned rr_st_disk_count(const RrStSession *s);

/* The 68000 instructions the machine ran on Hatari's interpreter (every instruction of a build without native steps) and the
 * observation of the instructions run from RAM, the TOS ROM or the cartridge area: lines "pc words" (the instruction's own bytes). */
uint64_t rr_st_interpreted_count(const RrStSession *s);
/* Where the interpreted instructions ran (gate G3 of the qualification: each one listed with its count): once on, every instruction run on Hatari's
 * interpreter is counted by (pc, opcode) in a table of 65,536 sites; the instructions of a site beyond the table are counted apart (unlisted). Off by
 * default: the delivered game does not keep the table unless the run asks for it (--interpreted-sites). */
typedef struct RrStSite { uint32_t pc, opcode; uint64_t count; } RrStSite;
int rr_st_set_site_count(RrStSession *s, int enabled);
/* A copy of the sites, the most run first (then by address), at most `max`; the number of sites kept, the distinct ones seen by the table, the instructions not listed. */
size_t rr_st_site_list(const RrStSession *s, RrStSite *out, size_t max);
uint64_t rr_st_site_distinct(const RrStSession *s);
uint64_t rr_st_site_unlisted(const RrStSession *s);
uint64_t rr_st_native_count(const RrStSession *s);
/* How many times the 68000 loop entered native code: the native count over this is the mean length of a chain. */
uint64_t rr_st_chain_entries(const RrStSession *s);
/* Of the native instructions, those a player's own record brought: learned (they ran there on the interpreter) and walked (found by walking a recorded window). */
uint64_t rr_st_learned_count(const RrStSession *s);
uint64_t rr_st_walked_count(const RrStSession *s);
/* Of the native instructions, those a sweep over images of memory taken at the end of the conversion's routes reached. */
uint64_t rr_st_swept_count(const RrStSession *s);
/* The player's own record: note(pc, 16 bytes, 16) at each instruction that runs on the interpreter and is not in the window told just before. NULL: none. */
void rr_st_set_recorder(RrStSession *s, void (*note)(uint32_t pc, const uint8_t *bytes, unsigned size));
/* 1 once the TOS opened the desktop file that carries the autostart line: the boot reached the desktop. */
int rr_st_desktop_started(const RrStSession *s);
/* Whether Hatari's timer D patch is on in this machine, as Hatari has it set. */
int rr_st_timer_d_patched(const RrStSession *s);
/* The signs that code outside the TOS depends on timer D as the TOS leaves it (observation only, in either mode): the count, the
 * session's frame (1 is the first) and the pc of the first of each. A: a read of TDDR. B: timer D's interrupt left enabled and
 * unmasked without the code ever writing TDDR or starting the timer. C: TCDCR written with timer D's bits not zero before any write
 * of TDDR. D: a read of TCDCR (counted, never a sign alone). */
typedef struct RrStTimerDSign { uint64_t count, frame; uint32_t pc; } RrStTimerDSign;
void rr_st_timer_d_signs(const RrStSession *s, RrStTimerDSign signs[4]);
void rr_st_set_observe(RrStSession *s, int enabled);
/* The instruction length of every opcode in 16-bit words (the 68000 decoder's table, 65,536 bytes): what an observation keeps. */
void rr_st_set_opcode_lengths(RrStSession *s, const uint8_t words[65536]);
/* Native steps (only in a build with RR_ST_NATIVE): 1 when the request is honoured (a build without steps honours only "off"). */
int rr_st_set_native(RrStSession *s, int enabled);
/* The opcode -> handler table of Hatari's cycle-exact 68000 (the conversion's step generator reads it); 1: written. */
int rr_st_write_opcode_map(const RrStSession *s, FILE *out);
int rr_st_write_observations(const RrStSession *s, FILE *out);   /* 1: written */
size_t rr_st_observation_count(const RrStSession *s);

/* Runs one frame (one VBL of the machine). 0: the frame ran; -1: the machine stopped (rr_st_error). */
int rr_st_frame(RrStSession *s);
const char *rr_st_error(const RrStSession *s);

/* The game is loading and its picture stands still: a host may run the frames unpaced (nothing changes in the machine). And how many did.
 * moved: the machine went to another moment of the game by another way than rr_st_state_restore. */
int rr_st_loading(const RrStSession *s);
uint64_t rr_st_loading_frames(const RrStSession *s);
void rr_st_moved(RrStSession *s);

/* The picture of the last frame, 0x00RRGGBB, `stride` pixels per row. */
const uint32_t *rr_st_picture(const RrStSession *s, int *width, int *height, int *stride);
/* The video rate of the machine now (50, 60 or 71 Hz, from the GLUE's sync mode). */
int rr_st_refresh_rate(const RrStSession *s);
/* The sound of the last frame: interleaved stereo int16 at rr_st_audio_rate; returns frames copied. */
size_t rr_st_audio(RrStSession *s, int16_t *pcm, size_t capacity_frames);
unsigned rr_st_audio_rate(const RrStSession *s);

/* Evidence of the last frame for the trace (deterministic: no clock, no host state). */
typedef struct RrStFrameInfo {
    uint64_t frame, video, pcm, ram;   /* FNV-1a 64 of the picture, of this frame's samples, of the ST RAM */
    uint32_t pc, sr, d[8], a[8];
    uint32_t samples;                  /* stereo frames of sound this frame */
    int nonblack, audible;
} RrStFrameInfo;
void rr_st_frame_info(const RrStSession *s, RrStFrameInfo *info);
/* The ST RAM (for development dumps). */
const uint8_t *rr_st_ram(const RrStSession *s, size_t *size);

/* What the game wrote to its disks, sector by sector, whatever the disk's format (the image itself never changes). The table is
 * also part of a quick state. serialize: malloc'd bytes (the file form, versioned, with a checksum). restore: 0 done, 3 invalid
 * (the table stays as it was). refused: what restore would answer, and the table is not touched. pending: 1 once when the table changed and no sector was written for `quiet` frames. */
size_t rr_st_writes_serialize(const RrStSession *s, uint8_t **out);
int rr_st_writes_restore(RrStSession *s, const uint8_t *data, size_t size);
int rr_st_writes_refused(const RrStSession *s, const uint8_t *data, size_t size);
int rr_st_writes_pending(RrStSession *s, unsigned quiet);
unsigned rr_st_writes_count(const RrStSession *s);

/* Quick states (F8/F9): the whole machine, with the session's frame and disk, in memory (the caller writes the file); refused
 * between builds (`abi`). capture: 0 done (*out malloc'd), 4 failed. restore: 0 done; 2 another build or game; 3 invalid. */
int rr_st_state_capture(RrStSession *s, const char *abi, uint8_t **out, size_t *size);
int rr_st_state_restore(RrStSession *s, const char *abi, const uint8_t *data, size_t size);

/* The machine's log (Hatari's messages), for the conversion's diagnostics: NULL to keep it quiet. */
void rr_st_set_log(RrStSession *s, void (*log)(const char *line));

#ifdef __cplusplus
}
#endif
#endif
