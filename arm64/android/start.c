/* start.c: starts a converted game inside the Android app (librrstart.so), or from a shell for trials (rr_run). MIT, Retro-Recomp.
 *   rr_start <the game's file> [its arguments]
 * A game is a library with one name, main (game.map). It is told where it is (rr_android.h), its settings and saves stay in the folder it is in (`datas`, as on a
 * computer), and what it prints goes to `logs/last-game.log` of the app's folder. */
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef RR_SHELL
#define SAY(...) fprintf(stderr, __VA_ARGS__)
#else
#include <android/log.h>
#include <jni.h>
#define SAY(...) __android_log_print(ANDROID_LOG_ERROR, "Retro-Recomp", __VA_ARGS__)
#endif

typedef int (*Main)(int, char **);

__attribute__((visibility("default"))) int rr_start(int argc, char **argv) {
    char folder[4096];
    if (argc < 2 || snprintf(folder, sizeof folder, "%s", argv[1]) >= (int)sizeof folder || folder[0] != '/') { SAY("no game given"); return 2; }
    *strrchr(folder, '/') = 0;
    setenv("RR_ANDROID_GAME", argv[1], 1);
    setenv("RETRO_RECOMP_HOME", folder, 1);
    if (chdir(folder)) SAY("%s: %s", folder, strerror(errno));
#ifndef RR_SHELL
    const char *log = getenv("RR_ANDROID_LOG");
    if (log && freopen(log, "w", stderr)) { setvbuf(stderr, NULL, _IOLBF, 1024); dup2(fileno(stderr), 1); }
#endif
    void *game = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!game) { const char *why = dlerror(); SAY("%s", why); fprintf(stderr, "[android] %s\n", why); return 3; }
    Main start = (Main)dlsym(game, "main");
    if (!start) { SAY("%s: not a game of this app", argv[1]); return 3; }
    int code = start(argc - 1, argv + 1);
    fprintf(stderr, "[android] the game ended, code %d\n", code);
    fflush(NULL);
    return code;
}
#ifndef RR_SHELL
/* Pad.java: whether the game holds the pad on the screen. Before that SDL makes keys of its buttons, and a key pressed then would never be let go. */
JNIEXPORT jboolean JNICALL Java_com_retrorecomp_app_Pad_opened(JNIEnv *env, jclass pad, jstring wanted) {
    static int (*count)(void);
    static int32_t (*id_of)(int);
    static const char *(*name_of)(int);
    static void *(*from_id)(int32_t);
    (void)pad;
    if (!from_id) {
        void *sdl = dlopen("libSDL2.so", RTLD_NOW | RTLD_NOLOAD);
        if (!sdl) return JNI_FALSE;
        count = (int (*)(void))dlsym(sdl, "SDL_NumJoysticks");
        id_of = (int32_t (*)(int))dlsym(sdl, "SDL_JoystickGetDeviceInstanceID");
        name_of = (const char *(*)(int))dlsym(sdl, "SDL_JoystickNameForIndex");
        from_id = (void *(*)(int32_t))dlsym(sdl, "SDL_JoystickFromInstanceID");
        if (!count || !id_of || !name_of || !from_id) { from_id = NULL; return JNI_FALSE; }
    }
    const char *name = (*env)->GetStringUTFChars(env, wanted, NULL);
    jboolean held = JNI_FALSE;
    for (int i = 0; name && i < count() && !held; ++i) {
        const char *one = name_of(i);
        if (one && !strcmp(one, name)) held = from_id(id_of(i)) != NULL;
    }
    if (name) (*env)->ReleaseStringUTFChars(env, wanted, name);
    return held;
}
#endif
#ifdef RR_SHELL
int main(int argc, char **argv) { return rr_start(argc, argv); }
#endif
