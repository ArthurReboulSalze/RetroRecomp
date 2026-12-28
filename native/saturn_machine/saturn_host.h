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

/* Set by the game's main before it calls the runner: the window instead of the runner's own frame loop. */
extern bool rr_saturn_host_mode;

/* The name that stands for what the game holds itself (saturn_disc.c), given to the runner in place of a file: the BIOS, the disc. */
#define RR_SATURN_HELD "?held"
bool saturn_external_firmware(const char *path, uint8_t *bytes, size_t size);
/* Why the game's own BIOS or disc could not be read, in English; NULL as long as all could. */
const char *rr_saturn_media_fault(void);

bool saturn_external_host_requested(void);
int saturn_external_host(SaturnMachine *machine, const char *battery_path);

bool rr_saturn_frame(uint16_t pad1, uint16_t pad2);
const uint32_t *rr_saturn_pixels(int *width, int *height);
size_t rr_saturn_take_audio(int16_t *pcm, size_t capacity);
uint64_t rr_saturn_interpreted(void);
uint64_t rr_saturn_audio_interpreted(void);
void rr_saturn_restart(void);
bool rr_saturn_state_path(wchar_t *path, size_t capacity);
bool rr_saturn_state_file(const wchar_t *path, bool load);
int rr_saturn_sdl_main(const char *title);
/* The picture on several threads (saturn_bands.c). */
void rr_saturn_bands_start(void);
