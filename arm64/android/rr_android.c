/* rr_android.c: linked into every game built for Android (game.cmake, ld's --wrap). MIT, Retro-Recomp.
 * There the running program is the system's own (app_process) and SDL has no base folder, so « where am I? » is answered with the game's own file, given by the app
 * (start.c, RR_ANDROID_GAME): settings, saves and disc data are then found beside it, as on a computer.
 * And the app gives the game its room on the screen: a game cannot size or move its window, but SDL would believe it did and draw at the size asked for. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

bool rr_save_no_backup;      /* native/save_read.h */

ssize_t __real_readlink(const char *path, char *out, size_t cap);
ssize_t __real___readlink_chk(const char *path, char *out, size_t cap, size_t room);
FILE *__real_fopen(const char *path, const char *mode);
void *SDL_malloc(size_t size);

static const char *own_file(const char *path) {
    const char *own = path && !strcmp(path, "/proc/self/exe") ? getenv("RR_ANDROID_GAME") : NULL;
    return own && own[0] == '/' ? own : NULL;
}
static ssize_t copied(const char *own, char *out, size_t cap) {
    size_t n = strlen(own);
    if (n > cap) n = cap;
    memcpy(out, own, n);      /* no end mark, as readlink */
    return (ssize_t)n;
}
ssize_t __wrap_readlink(const char *path, char *out, size_t cap) {
    const char *own = own_file(path);
    return own ? copied(own, out, cap) : __real_readlink(path, out, cap);
}
ssize_t __wrap___readlink_chk(const char *path, char *out, size_t cap, size_t room) {
    const char *own = own_file(path);
    return own && cap <= room ? copied(own, out, cap) : __real___readlink_chk(path, out, cap, room);
}
FILE *__wrap_fopen(const char *path, const char *mode) {
    const char *own = own_file(path);
    return __real_fopen(own ? own : path, mode);
}
char *__wrap_SDL_GetBasePath(void) {
    const char *own = own_file("/proc/self/exe"), *end = own ? strrchr(own, '/') : NULL;
    size_t n = end ? (size_t)(end - own) + 1 : 0;
    char *out = n ? SDL_malloc(n + 1) : NULL;
    if (out) { memcpy(out, own, n); out[n] = 0; }
    return out;
}
void __wrap_SDL_SetWindowSize(void *window, int w, int h) { (void)window; (void)w; (void)h; }
void __wrap_SDL_SetWindowMinimumSize(void *window, int w, int h) { (void)window; (void)w; (void)h; }
void __wrap_SDL_SetWindowPosition(void *window, int x, int y) { (void)window; (void)x; (void)y; }
/* start.c asks and tells, for the pad and the keyboard on the screen. */
int rrhk_menu_state(void);
void rrhk_screen_key(int scan, bool down);
int rrhk_look_light(void);
bool rrhk_touch_stick(void);
__attribute__((visibility("default"))) int rr_android_menu(void) { return rrhk_menu_state(); }
__attribute__((visibility("default"))) int rr_android_light(void) { return rrhk_look_light(); }
__attribute__((visibility("default"))) int rr_android_stick(void) { return rrhk_touch_stick(); }
__attribute__((visibility("default"))) void rr_android_key(int scan, int down) { rrhk_screen_key(scan, down != 0); }
/* A restart quits SDL and starts it again, and SDL's Android side then forgets every pad (its Java half believes they are known). The pads stay; the process ends with the game. */
unsigned SDL_WasInit(unsigned flags);
void SDL_QuitSubSystem(unsigned flags);
void __wrap_SDL_Quit(void) { SDL_QuitSubSystem(SDL_WasInit(0) & ~(0x200u | 0x1000u | 0x2000u | 0x4000u)); }      /* joystick, haptic, game controller, events */
