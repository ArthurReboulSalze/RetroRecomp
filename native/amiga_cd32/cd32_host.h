/* What a CD32 or CDTV game (cd32_game.cpp) and its window (hostkit/adapters/rrhk_cd32.c, rrhk_cdtv.c) share. Original Retro-Recomp code, MIT. */
#ifndef RR_CD32_HOST_H
#define RR_CD32_HOST_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* What player 1's pad is (« Acts as »): the joystick, the mouse, or both. RR_CD_PAD_UNSURE: the disc answered neither on its routes. */
enum { RR_CD_PAD_JOYSTICK, RR_CD_PAD_MOUSE, RR_CD_PAD_BOTH, RR_CD_PAD_UNSURE = 4 };
int rr_cd32_pad_mode(void);                                          /* at first, as the conversion found it */

bool rr_cd32_frame(unsigned pad, unsigned second);                   /* one frame with the two pads held (RR_AMIGA_JOY_*); false: the machine stopped */
void rr_cd32_mouse(int dx, int dy, unsigned buttons);                /* before the frame: port 1's (1 left, 2 right) */
void rr_cd32_key(unsigned code, bool down);                          /* a raw code of the keyboard */
void rr_cd32_port1(int mode);                                         /* RR_AMIGA_PORT1_*: the device used last, or one kept there */
int rr_cd32_port1_device(void);                                      /* 0 the mouse, 1 the second pad */
void rr_cd32_restart(void);
unsigned rr_cd32_frame_index(void);
bool rr_cd32_ntsc(void);
/* What of the picture is shown (cd32_view.h), which may change from a frame to the next: rr_cd32_width() hires pixels of rows that are
 * rr_cd32_full_width() apart. */
const uint32_t *rr_cd32_picture(void);
int rr_cd32_width(void);
int rr_cd32_rows(void);                                              /* of the last picture: twice the lines while it is interlaced */
int rr_cd32_lines(void);                                             /* of the screen */
int rr_cd32_full_width(void);                                        /* the most either can be */
int rr_cd32_full_rows(void);
double rr_cd32_frame_seconds(void);                                  /* how long a frame lasts, the last second's (cd32_beat.h) */
size_t rr_cd32_take_audio(int16_t *out, size_t capacity);            /* the last frame's samples, left and right, once */
uint64_t rr_cd32_interpreted(void);
size_t rr_cd32_session_save(void *out, size_t capacity);             /* the memory of the saves as it is now, read only; `out` NULL: its size */
unsigned rr_cd32_save_notice(void);                                  /* what became of the save file at this start (RrhkMachine.save_notice) */
bool rr_cd32_resume_save(uint64_t *saves);                           /* RrhkMachine.resume_save */
bool rr_cd32_state_path(wchar_t *path, size_t capacity);             /* the quick states of this disc on this core */

int rr_cd32_window(const char *title);                               /* the adapter's: the game in its window, until it is closed */

#ifdef __cplusplus
}
#endif
#endif
