/* Retro-Recomp Amiga session: one WHDLoad install running on vAmiga's Core, without WHDLoad and without a Kickstart.
 * Original Retro-Recomp code, MIT. The machine it drives (vAmiga Core) is MPL-2.0 (licenses/vamiga.md).
 *
 * A C interface over the C++ machine, so that the player (C, with the host kit) and the conversion's tools share one
 * session: the reference run, the native run and the windowed game all go through these functions. The host drives the
 * machine frame by frame (no emulator thread) and answers the slave's resload calls itself (native/amiga_whdload). */
#ifndef RR_AMIGA_SESSION_H
#define RR_AMIGA_SESSION_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The picture handed to the player: hires pixels (two texels of vAmiga's super-hires texture each), 352 lores pixels of
 * overscan wide, one row per line (the host shows each line twice as tall: its scanline filter needs the real lines).
 * PAL shows 280 lines, NTSC 236. */
#define RR_AMIGA_PICTURE_WIDTH 704
#define RR_AMIGA_PICTURE_LINES_PAL 280
#define RR_AMIGA_PICTURE_LINES_NTSC 236
#define RR_AMIGA_PICTURE_MAX_HEIGHT RR_AMIGA_PICTURE_LINES_PAL
/* An interlaced screen (LACE set) is shown woven: its two fields, one row per line each, give twice the rows. */
#define RR_AMIGA_PICTURE_MAX_ROWS (2 * RR_AMIGA_PICTURE_MAX_HEIGHT)
#define RR_AMIGA_AUDIO_RATE 48000u

/* Joystick bits of port 2 (the game port). Fire is the CD32 pad's red button, Fire 2 its blue one; the five after them exist only
 * on a CD32 pad (rr_amiga_cd32_pad). */
enum { RR_AMIGA_JOY_UP = 1, RR_AMIGA_JOY_DOWN = 2, RR_AMIGA_JOY_LEFT = 4, RR_AMIGA_JOY_RIGHT = 8, RR_AMIGA_JOY_FIRE = 16,
       RR_AMIGA_JOY_FIRE2 = 32, RR_AMIGA_JOY_YELLOW = 64, RR_AMIGA_JOY_GREEN = 128, RR_AMIGA_JOY_FORWARD = 256,
       RR_AMIGA_JOY_REVERSE = 512, RR_AMIGA_JOY_PLAY = 1024 };
#define RR_AMIGA_JOY_CD32 (RR_AMIGA_JOY_YELLOW | RR_AMIGA_JOY_GREEN | RR_AMIGA_JOY_FORWARD | RR_AMIGA_JOY_REVERSE | RR_AMIGA_JOY_PLAY)

typedef struct RrAmigaFile { const char *name; const uint8_t *data; uint32_t size; } RrAmigaFile;

typedef struct RrAmigaDisk { const uint8_t *data; uint32_t size; } RrAmigaDisk;
#define RR_AMIGA_MAX_DISKS 16
#define RR_AMIGA_MAX_DISK_CUES 8
/* A request for a disk: the address of the loop the game waits in, or (`picture`) the digest of its screen; the disk; whether fire answers. */
typedef struct { int picture; uint64_t value; unsigned disk; int press; } RrAmigaDiskCue;

typedef struct RrAmigaGame {
    const uint8_t *slave; uint32_t slave_size;
    const RrAmigaFile *files; unsigned file_count;     /* the install's data files, names relative to its data folder */
    const char *save_dir;     /* UTF-8 folder where resload_SaveFile writes (and whose files replace the install's), NULL: none */
    int ntsc;
    /* The player's own Kickstart image (normalised, 256 KiB), for the installs that ask for one; NULL: none. The session copies
     * it to ExpMem when the slave's request (size, CRC-16) matches it; it is never written anywhere else. */
    const uint8_t *kickstart; uint32_t kickstart_size;
    /* CUSTOM1..5 as the install's own icon sets them (its ToolTypes), what resload_Control's CUSTOMn_GET answer. */
    uint32_t custom[5];
    /* The machine: RR_AMIGA_MODEL_A500 (68000, ECS, 0 the default) or RR_AMIGA_MODEL_A1200 (68EC020 with its instruction
     * cache, AGA, 2 MiB of chip RAM on a 32-bit bus: vAmiga's own A1200 scheme with the A1200 bank map). */
    int model;
    /* 1: a multiplayer session (native/hostkit/hostkit_session.h: every seat runs the same machine). The install's files on every seat, with this player's
     * saves (save_dir, read once, not written during the match) in the session's memory until the host's replace them
     * (rr_amiga_session_save_put); the host writes them back at the match's clean end (rr_amiga_session_save_commit);
     * what the game saves stays in that memory, carried by the in-process snapshot (rr_amiga_snap_*). */
    int session;
    /* A floppy game: its disks in their order, sectors in AmigaDOS order (80 to 84 cylinders, double density); none: a WHDLoad install.
     * The machine then starts as the real one does: `kickstart` is its ROM (required), it boots from `start_disk`, in df0, and there is
     * no slave and no resload call. `slave`, `files` and `custom` are not read. What the game writes on a disk goes to `save_dir`
     * ("disk1.rrdisk", "disk2.rrdisk"..., amiga_disksave.h), never into these images, which must stay readable while the session lives. */
    RrAmigaDisk disks[RR_AMIGA_MAX_DISKS]; unsigned disk_count;
    /* The other disks go in by themselves when the game waits for one (amiga_disk_wait.h), unless `manual_disks`. `disk_cues`: how
     * this game's requests look, found by the conversion. */
    RrAmigaDiskCue disk_cues[RR_AMIGA_MAX_DISK_CUES]; unsigned disk_cue_count;
    int manual_disks;
    unsigned start_disk;                 /* the disk in df0 as the machine is switched on, from 0 */
} RrAmigaGame;

enum { RR_AMIGA_MODEL_A500 = 0, RR_AMIGA_MODEL_A1200 = 1 };

typedef struct RrAmigaSession RrAmigaSession;

/* Opens the machine and enters the slave's ws_GameLoader. NULL with a reason in `error` when the install cannot run. */
RrAmigaSession *rr_amiga_open(const RrAmigaGame *game, char *error, size_t error_size);

/* Inputs of the next frame: the joystick of port 2, the mouse of port 1 (relative motion), the Amiga raw keys held. */
void rr_amiga_joystick(RrAmigaSession *s, unsigned bits);
void rr_amiga_mouse(RrAmigaSession *s, int dx, int dy, int left, int right);
/* The second joystick, plugged into port 1 (the mouse port), as for two-player games on a real Amiga. What port 1 holds:
 * RR_AMIGA_PORT1_FOLLOW (the default) gives it to the device used last, as vAmiga's own ports do (a joystick action plugs the
 * joystick, a mouse motion or button plugs the mouse back); MOUSE and JOYSTICK keep it there whatever is used. The device
 * plugged now is rr_amiga_port1_device (0 the mouse, 1 the joystick); it is part of a quick state, which a mode that keeps
 * one device does not follow. */
enum { RR_AMIGA_PORT1_FOLLOW = 0, RR_AMIGA_PORT1_MOUSE = 1, RR_AMIGA_PORT1_JOYSTICK = 2 };
void rr_amiga_joystick2(RrAmigaSession *s, unsigned bits);
void rr_amiga_port1_mode(RrAmigaSession *s, int mode);
int rr_amiga_port1_device(RrAmigaSession *s);
/* 1: both joysticks are CD32 pads (seven buttons, read one by one through pin 5, 6 and 9 as lowlevel.library does: vAmiga's
 * joystick with the changes of retrorecomp/amiga_vamiga_ports.py); 0, the default: two-button joysticks, as before. Set once,
 * before the first frame; a quick state does not carry it (the game's build decides it). */
void rr_amiga_cd32_pad(RrAmigaSession *s, int on);
void rr_amiga_keys(RrAmigaSession *s, const uint8_t held[128]);
/* The CPU's speed, the player's option (as an accelerator card would give): 1, the model's own clock (the default, and what every
 * check, route and state proof of a conversion runs at), 2 or 4 times it. vAmiga runs the CPU's own cycles that much faster;
 * chip-bus and CIA accesses keep the chipset's pace, as on a real accelerated Amiga. Any other value is taken as 1. A quick state
 * carries the factor it was saved with: the load sets the session's own again. */
void rr_amiga_cpu_factor(RrAmigaSession *s, int factor);

/* Runs one frame (resload calls answered on the way). 0: the frame ran; -1: the install stopped (resload refused, Abort, or
 * the CPU left the resload table at a breakpoint); the reason is rr_amiga_error. */
int rr_amiga_frame(RrAmigaSession *s);
/* 1 when the install stopped because it ended itself normally (resload_Abort with TDREASON_OK), 0 for any other stop. */
int rr_amiga_quit(const RrAmigaSession *s);
/* The end of a run: what a floppy game wrote on its disks and is not in its save folder yet is written there, two seconds being left to a program that
 * holds a file. Nothing for an install. */
void rr_amiga_finish(RrAmigaSession *s);
/* How many times a save (a floppy game's disk, an install's file) was refused because its file was held by another program when the game started (one at the start, one more
 * for each save since): the file is never written over in that run, and the player is told. */
unsigned rr_amiga_saves_refused(const RrAmigaSession *s);
/* How many times what a floppy game wrote on a disk could not reach its save file for five seconds or more, another program holding it since the start: it is
 * tried again until the end, and only the disk in the drive goes into a state. Told apart from the above, which sets a last session aside. */
unsigned rr_amiga_saves_late(const RrAmigaSession *s);
/* What the save folder holds as this run knows it (read at the start, written since; what a floppy game wrote on its disks goes to their files first), in one
 * number: another one at the next start says that something else saved meanwhile. 0: not known, since another program holds one of them. */
int rr_amiga_saves_mark(RrAmigaSession *s, uint64_t *mark);
/* The disk in df0, between two frames: the one there goes out, `index` goes in two seconds later, as a hand does it. 0: done or under way;
 * -1: no such disk, or a change is still under way. A quick state cannot be saved during the change. */
int rr_amiga_insert_disk(RrAmigaSession *s, unsigned index);
unsigned rr_amiga_disk_index(const RrAmigaSession *s);    /* the disk in the drive, or the one going in */
int rr_amiga_disk_changing(const RrAmigaSession *s);      /* 1 while the drive is empty */
unsigned rr_amiga_disk_count(const RrAmigaSession *s);    /* 0 for an install */
/* Called now and then during a trial, which runs many frames inside one rr_amiga_frame: a window stays alive with it. */
void rr_amiga_set_alive(RrAmigaSession *s, void (*alive)(void));
/* A floppy game is loading and its picture stands still: a host may run the frames unpaced (nothing changes in the machine). And how many did. */
int rr_amiga_loading(const RrAmigaSession *s);
unsigned long long rr_amiga_loading_frames(const RrAmigaSession *s);
/* The changes the session made by itself: their number, and the frame and the disk of change `n`, and whether it pressed fire. */
unsigned rr_amiga_disk_auto_refused(const RrAmigaSession *s, int cued);      /* the trials that changed nothing: after a poll, after a cue */
unsigned rr_amiga_disk_auto_change(const RrAmigaSession *s, unsigned n, uint64_t *frame, unsigned *index, int *press);
/* The cylinder df0 is on with its motor running, -1 with the motor off or no disk: what tells a game that loads from one that waits. */
int rr_amiga_drive_cylinder(const RrAmigaSession *s);
/* A floppy game's disks as they are now: 1, the tracks that differ from the originals and the digest of every track; 0 for an install. */
int rr_amiga_disk(const RrAmigaSession *s, unsigned *changed_tracks, uint64_t *digest);
uint64_t rr_amiga_kickstart_native_count(const RrAmigaSession *s);
const char *rr_amiga_error(const RrAmigaSession *s);

/* The picture of the last frame, 0xAARRGGBB, RR_AMIGA_PICTURE_WIDTH per row: one row per line (`height` the lines), or, while the screen
 * is interlaced, two (`height` twice the lines: the long field's line y on row 2y, the short field's on row 2y + 1). */
const uint32_t *rr_amiga_picture(const RrAmigaSession *s, int *width, int *height);
/* The union of the display windows the game opened so far (DIWSTRT/DIWSTOP, from vAmiga's viewport tracking), in picture
 * columns and rows: what the player shows instead of the whole overscan picture. 0 while no window was opened. */
int rr_amiga_viewport(const RrAmigaSession *s, int *x, int *y, int *w, int *h);
/* The Kickstart the install runs with: 1 and its size and CRC-16 once loaded (slave header or resload_LoadKick), else 0. Its
 * instructions run on the interpreter (counted apart: rr_amiga_kickstart_interpreted_count, included in the total). */
int rr_amiga_kickstart(const RrAmigaSession *s, uint32_t *size, uint16_t *crc16);
uint64_t rr_amiga_kickstart_interpreted_count(const RrAmigaSession *s);
/* The sound of the last frame: interleaved stereo int16 at RR_AMIGA_AUDIO_RATE; returns frames copied. */
size_t rr_amiga_audio(RrAmigaSession *s, int16_t *pcm, size_t capacity_frames);

/* Evidence of the last frame for the trace (deterministic: no clock, no host state). */
typedef struct RrAmigaFrameInfo {
    uint64_t frame, video, pcm, ram;   /* FNV-1a 64 of the whole texture, of this frame's samples, of chip + slow + fast RAM */
    uint32_t pc, sr, d[8], a[8];
    uint32_t samples;                  /* stereo frames of sound this frame */
    int nonblack, audible;
} RrAmigaFrameInfo;
void rr_amiga_frame_info(const RrAmigaSession *s, RrAmigaFrameInfo *info);
/* The same without the three hashes (video, pcm and ram left 0), which cost a byte-by-byte pass over the picture and every RAM:
 * a headless run that writes no trace and runs no rollback check needs only the rest. rr_amiga_frame_count: the frame alone. */
void rr_amiga_frame_seen(const RrAmigaSession *s, RrAmigaFrameInfo *info);
uint64_t rr_amiga_frame_count(const RrAmigaSession *s);

/* Native steps (only in a build with RR_AMIGA_NATIVE) and the observation of executed RAM instructions. */
int rr_amiga_set_native(RrAmigaSession *s, int enabled);   /* 0: this build has no native steps */
void rr_amiga_set_observe(RrAmigaSession *s, int enabled);
int rr_amiga_write_observations(const RrAmigaSession *s, const char *path);   /* lines "pc words" (12 bytes; 16 on the A1200) */
uint64_t rr_amiga_native_count(const RrAmigaSession *s);
/* Of those, the instructions whose form is translated C; the others are Moira's code specialised. */
uint64_t rr_amiga_translated_count(const RrAmigaSession *s);
/* Of the native instructions, those a sweep reached and no route had seen. */
uint64_t rr_amiga_swept_count(const RrAmigaSession *s);
/* Of the native instructions, those learned from a player's own record: an instruction the player's session ran (learned), or one reached by walking the window it noted (walked: not known to have run). */
uint64_t rr_amiga_learned_count(const RrAmigaSession *s);
uint64_t rr_amiga_walked_count(const RrAmigaSession *s);
/* The player's own record: told the 16 bytes at an interpreted instruction of game RAM, unless the window it was told just before holds that instruction. Never the Kickstart. It reads memory without touching the machine. */
void rr_amiga_set_recorder(RrAmigaSession *s, void (*note)(uint32_t pc, const uint8_t *bytes, unsigned size));
int rr_amiga_write_memory(const RrAmigaSession *s, const char *path);
uint64_t rr_amiga_interpreted_count(const RrAmigaSession *s);
/* The Blitter's counters as JSON: blits that changed shape under a routine, then by shape [BLTCON0, BLTCON1 (without the shift fields), has a routine,
 * native blits, native words, interpreted blits, interpreted words or line steps]. Native is a specialised routine, interpreted is vAmiga's microprogram. */
void rr_amiga_write_blitter(const RrAmigaSession *s, FILE *out);
/* Agnus's and Denise's counters as JSON (both stay emulated): bitplane_lines [batched, on vAmiga's events, batched then given back midway],
 * bitplane_words [batched, on events], line_pass [visible lines passed in one loop, on vAmiga's line pass], disk_idle [idle disk controller's
 * catch-ups, run at their event, run at a barrier, disk events held back] and sprite_slots_left_out (idle sprite slot events). */
void rr_amiga_write_display(const RrAmigaSession *s, FILE *out);
long rr_amiga_resload_calls(const RrAmigaSession *s);
int rr_amiga_write_resload_log(const RrAmigaSession *s, const char *path);

/* Quick states (F8/F9): the whole machine, the resload state and the inputs; refused between builds (`abi`) and installs
 * (`identity`, the install's SHA-256), and when a byte changed (a checksum of the whole file). 0: done; 1: no state; 2: another
 * build or install; 3: invalid (cut, changed, longer); 4: input/output error. A refused load leaves the machine as it was. */
int rr_amiga_state_save(RrAmigaSession *s, const char *path, const char *abi, const char *identity);
int rr_amiga_state_load(RrAmigaSession *s, const char *path, const char *abi, const char *identity);

/* Multiplayer (the host kit's RrhkMachine snap_*, digest, side_effects; native/hostkit/hostkit.h). The in-process snapshot: the
 * whole machine (vAmiga's state without its checksums, the sound path), the resload state, the inputs held and a session's saves,
 * between two frames, in memory only, never a file. snap_bound is the most it takes; snap_save writes into the caller's buffer (no
 * allocation) and returns the bytes, 0 when they do not fit; snap_load takes only the exact bytes a save of this process wrote
 * (another size: 0, the machine untouched) and is complete at once (a digest or a save may follow before any frame). The held
 * interlaced field is the picture's, not the machine's: a load starts the next interlaced frame alone. */
size_t rr_amiga_snap_bound(RrAmigaSession *s);
size_t rr_amiga_snap_save(RrAmigaSession *s, void *buffer, size_t capacity);
int rr_amiga_snap_load(RrAmigaSession *s, const void *buffer, size_t size);
/* The machine's state as named fields in a fixed byte order: the frame, the inputs held, the device port 1 holds, the Kickstart's place,
 * vAmiga's serialised state (its own fixed big-endian fields, every component) and a session's saves; the same on Windows and Linux. */
uint64_t rr_amiga_digest(RrAmigaSession *s);
/* Side effects off (a silent frame, a guest): the player's record (rr_amiga_set_recorder) notes nothing. */
void rr_amiga_side_effects(RrAmigaSession *s, int allowed);
/* A session's saves (RrhkMachine.session_save / session_save_put): this player's own save files, read at the start into the session's
 * memory, as one image (out NULL: its size; 0: no session or no room); and the host's image, which a guest plays on instead (0:
 * refused, nothing changed). Never written to a disk. */
size_t rr_amiga_session_save(RrAmigaSession *s, void *out, size_t capacity);
int rr_amiga_session_save_put(RrAmigaSession *s, const void *in, size_t size);
/* The host, at a match's clean end (RrhkMachine.session_save_commit): the session's saves as they are now in memory written back to
 * this player's save folder, once, only the files that changed, each atomically (amiga_savefile.h) after its previous bytes were kept
 * at the same name in "<save folder>.bak". 1: every change reached the disk; 0: not a session, no save folder, or a write refused. */
int rr_amiga_session_save_commit(RrAmigaSession *s, int *changed);

#ifdef __cplusplus
}
#endif
#endif
