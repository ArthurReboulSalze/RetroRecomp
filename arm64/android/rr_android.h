/* rr_android.h: put before every C and C++ file of a game built for Android (game.cmake). MIT, Retro-Recomp.
 * The game's entry keeps its own name and is the one name seen outside its library: SDL.h would rename it on Android (SDL_main.h), and only for some machines. */
#ifndef RR_ANDROID_H
#define RR_ANDROID_H
#ifndef __ASSEMBLER__
#define SDL_MAIN_HANDLED 1
#ifdef __cplusplus
extern "C"
#endif
__attribute__((visibility("default"))) int main(int argc, char **argv);
#endif
#endif
