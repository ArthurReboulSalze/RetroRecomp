/* start.c: starts a converted game inside the Android app (librrstart.so), or from a shell for trials (rr_run). MIT, Retro-Recomp.
 *   rr_start <the game's file> [its arguments]
 * A game is a library with one name, main (game.map). It is told where it is (rr_android.h), its settings and saves stay in the folder it is in (`datas`, as on a
 * computer), and what it prints goes to `logs/last-game.log` of the app's folder. */
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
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
static int (*volatile menu_state)(void), (*volatile look_light)(void), (*volatile touch_ways)(void);
static void (*volatile screen_key)(int, int);

__attribute__((visibility("default"))) int rr_start(int argc, char **argv) {
    char folder[4096];
    if (argc < 2 || snprintf(folder, sizeof folder, "%s", argv[1]) >= (int)sizeof folder || folder[0] != '/') { SAY("no game given"); return 2; }
    *strrchr(folder, '/') = 0;
    setenv("RR_ANDROID_GAME", argv[1], 1);
    setenv("RETRO_RECOMP_HOME", folder, 1);
    if (chdir(folder)) SAY("%s: %s", folder, strerror(errno));
#ifndef RR_SHELL
    const char *log = getenv("RR_ANDROID_LOG");
    if (log && freopen(log, "w", stderr)) { setvbuf(stderr, NULL, _IONBF, 0); /* the system may end the app at any time */ dup2(fileno(stderr), 1); }
#endif
    /* A match: the two pipes of its worker (retrorecomp/netplay) are files with a name here, since another process holds it. Each side opens « in » first, then « out ». */
    const char *match = getenv("RR_ANDROID_MATCH");
    if (match) {
        char name[4200], both[32];
        snprintf(name, sizeof name, "%s/in", match); int in = open(name, O_RDONLY);
        snprintf(name, sizeof name, "%s/out", match); int out = in < 0 ? -1 : open(name, O_WRONLY);
        if (out < 0) { SAY("%s: %s", name, strerror(errno)); return 4; }
        snprintf(both, sizeof both, "%d,%d", in, out); setenv("RETRORECOMP_NETPLAY_PIPE", both, 1);
    }
    void *game = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!game) { const char *why = dlerror(); SAY("%s", why); fprintf(stderr, "[android] %s\n", why); return 3; }
    Main start = (Main)dlsym(game, "main");
    if (!start) { SAY("%s: not a game of this app", argv[1]); return 3; }
    menu_state = (int (*)(void))dlsym(game, "rr_android_menu");
    look_light = (int (*)(void))dlsym(game, "rr_android_light");
    touch_ways = (int (*)(void))dlsym(game, "rr_android_ways");
    screen_key = (void (*)(int, int))dlsym(game, "rr_android_key");
#ifdef RR_SHELL
    void *sdl = dlopen("libSDL2.so", RTLD_NOW | RTLD_NOLOAD);                       /* the app's Java side does this one: without it SDL refuses to start */
    void (*ready)(void) = sdl ? (void (*)(void))dlsym(sdl, "SDL_SetMainReady") : NULL;
    if (ready) ready();
#endif
    int code = start(argc - 1, argv + 1);
    fprintf(stderr, "[android] the game ended, code %d\n", code);
    fflush(NULL);
    return code;
}
#ifndef RR_SHELL
/* Pad.java: 0 the game plays, 1 one of its menus reads the pad, 2 a menu waits for a button to give to an action. And a key of the keyboard on the screen, by SDL's scancode. */
JNIEXPORT jint JNICALL Java_com_retrorecomp_app_Pad_menu(JNIEnv *env, jclass pad) { (void)env; (void)pad; return menu_state ? menu_state() : 0; }
JNIEXPORT void JNICALL Java_com_retrorecomp_app_Pad_key(JNIEnv *env, jclass pad, jint scan, jboolean down) { (void)env; (void)pad; if (screen_key) screen_key(scan, down); }
/* Pad.java: the directions the player chose: 0 the cross, 1 the stick that comes where the thumb lands, 2 nothing (a finger aims a gun). */
JNIEXPORT jint JNICALL Java_com_retrorecomp_app_Pad_ways(JNIEnv *env, jclass pad) { (void)env; (void)pad; return touch_ways ? touch_ways() : 0; }
/* Play.java: about how much of the picture's light the look keeps, of 100. */
JNIEXPORT jint JNICALL Java_com_retrorecomp_app_Play_light(JNIEnv *env, jclass play) { (void)env; (void)play; return look_light ? look_light() : 100; }
/* Pad.java: whether the game holds the pad on the screen. Before that SDL makes keys of its buttons, and a key pressed then would never be let go. */
JNIEXPORT jboolean JNICALL Java_com_retrorecomp_app_Pad_opened(JNIEnv *env, jclass pad, jstring wanted) {
    static int (*count)(void);
    static int32_t (*id_of)(int);
    static const char *(*name_of)(int);
    static void *(*from_id)(int32_t);
    static char *(*mapping_of)(int);
    static int (*add_mapping)(const char *);
    static void (*let_go)(void *);
    static int whole;
    (void)pad;
    if (!from_id) {
        void *sdl = dlopen("libSDL2.so", RTLD_NOW | RTLD_NOLOAD);
        if (!sdl) return JNI_FALSE;
        count = (int (*)(void))dlsym(sdl, "SDL_NumJoysticks");
        id_of = (int32_t (*)(int))dlsym(sdl, "SDL_JoystickGetDeviceInstanceID");
        name_of = (const char *(*)(int))dlsym(sdl, "SDL_JoystickNameForIndex");
        mapping_of = (char *(*)(int))dlsym(sdl, "SDL_GameControllerMappingForDeviceIndex");
        add_mapping = (int (*)(const char *))dlsym(sdl, "SDL_GameControllerAddMapping");
        let_go = (void (*)(void *))dlsym(sdl, "SDL_free");
        from_id = (void *(*)(int32_t))dlsym(sdl, "SDL_JoystickFromInstanceID");
        if (!count || !id_of || !name_of || !from_id) { from_id = NULL; return JNI_FALSE; }
    }
    const char *name = (*env)->GetStringUTFChars(env, wanted, NULL);
    jboolean held = JNI_FALSE;
    for (int i = 0; name && i < count() && !held; ++i) {
        const char *one = name_of(i);
        if (!one || strcmp(one, name)) continue;
        held = from_id(id_of(i)) != NULL;
        /* Before Android 11 SDL leaves every pad's guide button out (« generally isn't functional »): ours opens the game's menu. */
        if (held && !whole && mapping_of && add_mapping && let_go) {
            char *now = mapping_of(i), more[1200];
            if (now && *now && !strstr(now, "guide:") && (size_t)snprintf(more, sizeof(more), "%s%sguide:b5,", now, now[strlen(now) - 1] == ',' ? "" : ",") < sizeof(more)) add_mapping(more);
            if (now) { let_go(now); whole = 1; }
        }
    }
    if (name) (*env)->ReleaseStringUTFChars(env, wanted, name);
    return held;
}
#endif
#ifdef RR_SHELL
int main(int argc, char **argv) { return rr_start(argc, argv); }
#endif
