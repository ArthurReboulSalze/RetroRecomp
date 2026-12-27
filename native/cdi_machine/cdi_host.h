/* What the CD-i game (cdi_game.c) and its window (hostkit/adapters/rrhk_cdi.c) share. Original RetroRecomp code: MIT. */
#ifndef RR_CDI_HOST_H
#define RR_CDI_HOST_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { RR_CDI_BUTTON_1 = 1, RR_CDI_BUTTON_2 = 2, RR_CDI_UP = 4, RR_CDI_DOWN = 8, RR_CDI_LEFT = 16, RR_CDI_RIGHT = 32 };

/* The hands of one field: the pad's word, its stick (-32767..32767) and the mouse's movement, in units of the machine's pointer (768 across). */
typedef struct { uint16_t pad; int stick_x, stick_y, mouse_x, mouse_y; } RrCdiInput;

int rr_cdi_host_frame(const RrCdiInput *in);                          /* one field; 0: the machine stopped */
void rr_cdi_restart(void);
unsigned rr_cdi_frame_index(void);
const uint32_t *rr_cdi_pixels(int *width, int *height);               /* rows of CDI_SCREEN_W pixels */
size_t rr_cdi_take_audio(int16_t *out, size_t capacity);              /* the last field's samples, left and right, once */
uint64_t rr_cdi_interpreted(void);
/* The discs of the game, and the change of the one in the drive (it takes the two seconds of the tray going out and in). */
int rr_cdi_media_count(void);
int rr_cdi_media_current(void);                                        /* from 0: the one in the drive, or on its way there */
bool rr_cdi_media_select(int index);
void rr_cdi_pointed(int moved[4]);                                  /* the last field's pointer: where the hand took it from (x, y) and to */

/* Multiplayer (hostkit_session.h). */
size_t rr_cdi_snap_bound(void);
size_t rr_cdi_snap_save(void *buffer, size_t capacity);
bool rr_cdi_snap_load(const void *buffer, size_t size);
uint64_t rr_cdi_session_digest(void);
void rr_cdi_side_effects(bool allowed);
void rr_cdi_session_begin(uint64_t clock);
size_t rr_cdi_session_save(void *out, size_t capacity);
bool rr_cdi_session_save_put(const void *in, size_t size);
bool rr_cdi_session_save_commit(void);
unsigned rr_cdi_save_notice(void);        /* hostkit.h save_notice */

int rr_cdi_sdl_main(const char *title, int scale);
#endif
