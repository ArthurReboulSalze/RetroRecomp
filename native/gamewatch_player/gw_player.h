/* The Game & Watch player: what its parts give each other. MIT, Retro-Recomp.
 *
 * A game is a player's own .mgw file: a simulation of an LCD handheld, written in Lua, with its pictures and sounds. The engine that
 * runs it is gw-libretro at its pin (zlib; docs/GAME_AND_WATCH.md): its script library, timers, pictures and sounds (gwlua), its sound
 * mixer and its random numbers (retroluxury), Lua 5.3 and bzip2. Three of its parts are replaced by files of this folder that keep its
 * interfaces:
 *   gw_archive.c   gwrom.h and bsreader.h: the file, read within its bounds (the .mgw is a stranger's file)
 *   gw_picture.c   rl_image.h, rl_backgrnd.h and rl_sprite.h: the drawing, in 32 bits with its transparency
 * and its libretro layer is not used: gw_engine.c starts the script, keeps it in its limits, feeds its keys and its pointer and knows where
 * its buttons are. gw_window.c is the window with no frame; gw_main.c the program. Nothing is recompiled here: 0 % native. */
#ifndef GW_PLAYER_H
#define GW_PLAYER_H
#include <stddef.h>
#include <stdint.h>

/* --- gw_archive.c ------------------------------------------------------------------------------------------------------------ */
/* The start script that takes the place of the file's own main.bs (plain Lua), NULL for none. It must outlive the game. */
void gw_archive_start_script(const void *text, size_t size);

/* --- gw_picture.c ------------------------------------------------------------------------------------------------------------ */
/* The console as it is now: premultiplied ARGB, `stride` pixels a row. The body is the rectangle its background picture takes. */
typedef struct { const uint32_t *pixels; int stride, width, height; } GwPicture;
/* Draws the sprites on the background; 1 when the picture changed since the last call. */
int gw_picture_draw(GwPicture *out);
void gw_picture_reset(void);                /* frees everything drawn: between two starts of a game */
int gw_picture_left(void);                  /* where the body begins in the engine's own screen (it centres narrow bodies in 480) */

/* --- gw_engine.c ------------------------------------------------------------------------------------------------------------- */
enum { GW_UP, GW_DOWN, GW_LEFT, GW_RIGHT, GW_A, GW_B, GW_X, GW_Y, GW_L1, GW_R1, GW_L2, GW_R2, GW_KEYS };
#define GW_CONTROLS 24
typedef struct {
    char label[24];
    int x, y, w, h;                         /* its place on the body; w = 0: none drawn */
    int key[2];                             /* the engine's key of player 1 and 2 that works it, -1 for none */
} GwControl;
typedef struct { const void *game; size_t game_size; const void *start; size_t start_size; int fixed_clock; } GwGame;
int gw_engine_start(const GwGame *game);    /* 0 when the game cannot run: gw_engine_error says why */
void gw_engine_stop(void);
/* One sixtieth of a second. 0: the script failed for good, the game is over; 2, once: it fails again and again, and goes on. */
int gw_engine_frame(void);
const int16_t *gw_engine_sound(int *frames);/* the sound of that frame: 44,100 Hz, two channels */
const char *gw_engine_error(void);          /* the script's first failure, "" for none */
long gw_engine_memory(void);                /* the most it has held since its start, in KB */
void gw_engine_key(int player, int key, int down);
void gw_engine_pointer(int x, int y, int down);     /* on the body */
int gw_engine_controls(const GwControl **list);
int gw_engine_control_at(int x, int y);     /* the button drawn there; -1: none, so the body is being held */
/* The game's scores and settings, kept by the program (gw_main.c). `type` is the engine's (gwlua.h). */
const char *gw_store_read(const char *key, int *type);
void gw_store_write(const char *key, const char *value, int type);

/* --- gw_window.c ------------------------------------------------------------------------------------------------------------- */
struct SDL_Window;
/* Before the window is made, and right after. 1: the clear parts are clear and let the mouse through; 0: an ordinary window. */
void gw_window_prepare(void);
int gw_window_adopt(struct SDL_Window *window);
/* Shows `pixels` (premultiplied ARGB, w x h) as the whole window, at x, y on the desktop. */
int gw_window_show(struct SDL_Window *window, const uint32_t *pixels, int w, int h, int x, int y);
/* The desktop itself moved the window (a drag with Alt, Windows+Shift+arrow, a screen unplugged): 1, and where it is now. */
int gw_window_moved(struct SDL_Window *window, int *x, int *y);
void gw_window_close(void);
/* The four channels of a premultiplied pixel times `part` / 255, rounded. */
static inline uint32_t gw_scaled(uint32_t pixel, uint32_t part) {
    uint32_t low = (pixel & 0xFF00FF) * part + 0x800080, high = (pixel >> 8 & 0xFF00FF) * part + 0x800080;
    low = (low + (low >> 8 & 0xFF00FF)) >> 8 & 0xFF00FF;
    high = (high + (high >> 8 & 0xFF00FF)) & 0xFF00FF00;
    return high | low;
}
/* One picture resized, both premultiplied: averaged when smaller, interpolated when larger. */
void gw_resize(const uint32_t *from, int stride, int w, int h, uint32_t *to, int to_stride, int to_w, int to_h);
#endif
