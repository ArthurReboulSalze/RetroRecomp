/* The Sega Saturn's player shell side: the engine's runner sets the machine up, then hands it to this host, which the
 * host kit drives frame by frame (native/hostkit/adapters/rrhk_saturn.c). */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <wchar.h>

#include "saturnllr/machine.h"

#define RR_SATURN_MAX_WIDTH 704     /* high resolution */
#define RR_SATURN_MAX_HEIGHT 512    /* interlace, PAL */
#define RR_SATURN_PITCH 1408        /* the rows of rr_saturn_pixels: 352 dots of 4 points */
#define RR_SATURN_ROWS 960

/* Set by the game's main before it calls the runner: the window instead of the runner's own frame loop. */
extern bool rr_saturn_host_mode;
/* In a game started for a match: this seat's save file, which the engine's runner is not given (it would stop on a damaged one). NULL otherwise. */
extern const char *rr_saturn_session_battery;
/* How far the start went: the machine was handed over (the disc, the BIOS and, alone, the save were read); a match then stopped on this seat's save. */
const char *rr_saturn_save_sentence(void);                 /* rrhk_saturn.c: what the player reads then, in the language set */
extern bool rr_saturn_handed_over, rr_saturn_save_stopped;

/* The name that stands for what the game holds itself (saturn_disc.c), given to the runner in place of a file: the BIOS, the disc. */
#define RR_SATURN_HELD "?held"
bool saturn_external_firmware(const char *path, uint8_t *bytes, size_t size);
/* Why the game's own BIOS or disc could not be read, in English; NULL as long as all could. */
const char *rr_saturn_media_fault(void);

bool saturn_external_host_requested(void);
int saturn_external_host(SaturnMachine *machine, const char *battery_path);

bool rr_saturn_frame(uint16_t pad1, uint16_t pad2);
/* For a game that takes a light gun only: one in the port (0 or 1) in place of its pad from the next frame on, or the pad again (`connected` false). */
void rr_saturn_gun(int port, SaturnGun gun);
/* What this game's ports hold, kept beside its saves (datas/ports): 1 the guns, 0 the pads, -1 nothing kept. */
int rr_saturn_ports_kept(void);
bool rr_saturn_keep_ports(bool guns);
const uint32_t *rr_saturn_pixels(int *width, int *height);
/* The finer picture (45-fine-picture.patch): what is drawn and shown from the next frame on, for the eye only. */
bool rr_saturn_fine_picture(SaturnFinePicture picture);
int rr_saturn_picture_scale(void);  /* the shown picture's size against the console's: 1, 2 or 4 */
size_t rr_saturn_take_audio(int16_t *pcm, size_t capacity);
uint64_t rr_saturn_interpreted(void);
uint64_t rr_saturn_audio_interpreted(void);
void rr_saturn_restart(void);
bool rr_saturn_save_failed(void);         /* the last write of the battery failed: its file is as it was (RrhkMachine.save_notice) */
/* A match: the machine's state in one number; this seat's battery record, the host's put on it, written once at a clean end. */
uint64_t rr_saturn_digest(void);
void rr_saturn_saves_allowed(bool allowed);
size_t rr_saturn_battery_image(void *out, size_t capacity);
bool rr_saturn_battery_put(const void *in, size_t size);
bool rr_saturn_battery_commit(void);
bool rr_saturn_state_path(wchar_t *path, size_t capacity);
bool rr_saturn_state_file(const wchar_t *path, bool load);
int rr_saturn_sdl_main(const char *title);
bool rr_saturn_gfx_assign(const char *assignment);
/* The picture on several threads (saturn_bands.c), and the finer picture's own, started when it is first asked for. */
void rr_saturn_bands_start(void);
void rr_saturn_fine_threads(void);
