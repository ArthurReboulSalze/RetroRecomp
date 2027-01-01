/* The script engine, started, limited and fed. MIT, Retro-Recomp.
 *
 * What this file adds to gwlua: the values it asks its host for (memory, scores, log); limits, because a .mgw runs a stranger's script (no
 * files, no modules, no debug library, no compiled Lua, no finalizer of its own, MAX_MEMORY bytes with its pictures and sounds, MAX_STEPS
 * instructions a frame; gw_main.c watches the time); and the list of the
 * game's buttons, read from what the game's start script hands to system.init, so that a press on a button plays and a press anywhere else on
 * the body moves the window. The engine's own zoom is left out: the whole console is always shown. */
#include <gwlua.h>
#include <gwrom.h>
#include <lauxlib.h>
#include <rl_backgrnd.h>
#include <rl_rand.h>
#include <rl_sound.h>
#include <rl_sprite.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gw_player.h"

#define MAX_MEMORY (256u * 1024 * 1024)     /* the script, its pictures, its sounds and the screen; the 54 games tried take 4 to 12 MB */
#define STEPS 100000                        /* instructions between two looks at the count */
#define MAX_STEPS 2000                      /* looks: 200 million instructions, far above any game's start */
#define ROW 30                              /* frames in a row whose step fails: the game is stopped */
#define WINDOW 600                          /* frames; OFTEN failures in them are told to the player, once, and the game goes on */
#define OFTEN 10
#define FIXED_CLOCK 1609504440              /* a checked run's clock starts on 1 January 2021 at 12:34:00 */

static gwlua_t state;
static gwrom_t rom;
static int running, fixed_clock, failures, steps, endless;
static int in_a_row, often, told;
static long long window_end;
static long long frames_run;
static size_t memory_used, memory_most;
static char error_text[1024];
static GwControl controls[GW_CONTROLS];
static int control_count, old_form, body_ref = LUA_NOREF;

/* --- what gwlua asks of its host ---------------------------------------------------------------------------------------------- */

typedef union { size_t size; char room[16]; } Header;

void *gwlua_realloc(void *pointer, size_t size) {
    Header *old = pointer ? (Header *)pointer - 1 : NULL;
    const size_t before = old ? old->size : 0;
    if (size > MAX_MEMORY || memory_used - before + size > MAX_MEMORY) return NULL;
    Header *block = realloc(old, sizeof *block + size);
    if (!block) return NULL;
    memory_used += size - before;
    if (memory_used > memory_most) memory_most = memory_used;
    block->size = size;
    return block + 1;
}
void *gwlua_malloc(size_t size) { return gwlua_realloc(NULL, size); }
void gwlua_free(void *pointer) { if (pointer) { Header *block = (Header *)pointer - 1; memory_used -= block->size; free(block); } }

const char *gwlua_load_value(gwlua_t *game, const char *key, int *type) { (void)game; return gw_store_read(key, type); }
void gwlua_save_value(gwlua_t *game, const char *key, const char *value, int type) { (void)game; gw_store_write(key, value ? value : "", type); }
int gwlua_set_fb(unsigned width, unsigned height) { (void)width; (void)height; return 0; }
void gwlua_zoom(gwlua_t *game, int x, int y, int width, int height) { (void)game; (void)x; (void)y; (void)width; (void)height; }

void gwlua_vlog(const char *format, va_list args) {
    if (format[0] != '\n') return;          /* a script's own line; its failures begin with a new line (gwlua.c, l_pcall) */
    ++failures;
    if (!error_text[0]) vsnprintf(error_text, sizeof error_text, format, args);
}

static const char *const ENDLESS = "the game's script does not end";

/* --- the limits ---------------------------------------------------------------------------------------------------------------- */

/* Past the limit every instruction fails, so that a script which catches its errors ends too: the coroutine that runs, and the one that began. */
static void count_steps(lua_State *L, lua_Debug *where) {
    (void)where;
    if (!endless && ++steps <= MAX_STEPS) return;
    endless = 1;
    lua_sethook(L, count_steps, LUA_MASKCOUNT, 1);
    if (L != state.L) lua_sethook(state.L, count_steps, LUA_MASKCOUNT, 1);
    luaL_error(L, "%s", ENDLESS);
}

/* setmetatable: a finalizer written in Lua would run inside the collector, where no instruction is counted. */
static int set_metatable(lua_State *L) {
    if (lua_istable(L, 2)) {
        lua_pushliteral(L, "__gc");
        if (lua_rawget(L, 2) != LUA_TNIL) return luaL_error(L, "no finalizer in a game's script");
        lua_pop(L, 1);
    }
    lua_settop(L, 2);
    lua_pushvalue(L, lua_upvalueindex(1));
    lua_insert(L, 1);
    lua_call(L, 2, 1);
    return 1;
}

/* load: source text only. A compiled chunk could be made to break the interpreter. */
static int load_text(lua_State *L) {
    const int count = lua_gettop(L) < 4 ? 3 : 4;
    lua_settop(L, count);
    lua_pushliteral(L, "t");
    lua_replace(L, 3);
    lua_pushvalue(L, lua_upvalueindex(1));
    lua_insert(L, 1);
    lua_call(L, count, LUA_MULTRET);
    return lua_gettop(L);
}

/* require: the libraries that are open already, which one of the engine's units asks for by name; no file is ever looked for. */
static int open_library(lua_State *L) {
    static const char *const open[] = {"math", "string", "table", "utf8", "coroutine"};
    const char *name = luaL_checkstring(L, 1);
    for (size_t i = 0; i < sizeof open / sizeof *open; ++i) if (!strcmp(name, open[i])) { lua_getglobal(L, name); return 1; }
    return luaL_error(L, "no library %s", name);
}

static int fixed_now(lua_State *L) { lua_pushinteger(L, FIXED_CLOCK + frames_run / 60); return 1; }
static int fixed_random(lua_State *L) { (void)L; rl_srand(1); return 0; }
static int fixed_split(lua_State *L) {
    const lua_Integer t = luaL_checkinteger(L, 1);
    const int parts[7] = {(int)(t / 3600 % 24), (int)(t / 60 % 60), (int)(t % 60), 0, 1, 1, 2021};
    for (int i = 0; i < 7; ++i) lua_pushinteger(L, parts[i]);
    return 7;
}

/* --- the buttons --------------------------------------------------------------------------------------------------------------- */

static const char *const names[GW_KEYS] = {"up", "down", "left", "right", "a", "b", "x", "y", "l1", "r1", "l2", "r2"};
static int key_of(const char *name, int *player) {
    const char *slash = strchr(name, '/');
    const size_t length = slash ? (size_t)(slash - name) : strlen(name);
    *player = slash != NULL;
    for (int i = 0; i < GW_KEYS; ++i) if (strlen(names[i]) == length && !strncmp(names[i], name, length)) return i;
    return -1;
}

static int number(lua_State *L, int index, const char *field) {
    lua_getfield(L, index, field);
    const int value = (int)lua_tointeger(L, -1);
    lua_pop(L, 1);
    return value;
}

static GwControl *new_control(const char *label) {
    if (control_count == GW_CONTROLS) return NULL;
    GwControl *control = &controls[control_count++];
    memset(control, 0, sizeof *control);
    control->key[0] = control->key[1] = -1;
    snprintf(control->label, sizeof control->label, "%s", label ? label : "");
    if (label && strlen(label) >= sizeof control->label) {          /* cut between two letters, not inside one */
        size_t end = sizeof control->label - 1;
        while (end && (label[end] & 0xC0) == 0x80) --end;
        control->label[end] = 0;
    }
    return control;
}

/* system.init{ controls = { { button = place, label = text, keys = { up = true } }, ... } } */
static void read_controls(lua_State *L, int options) {
    lua_getfield(L, options, "controls");
    for (lua_Integer i = 1; lua_istable(L, -1); ++i) {
        if (lua_geti(L, -1, i) != LUA_TTABLE) { lua_pop(L, 1); break; }
        const int entry = lua_gettop(L);
        lua_getfield(L, entry, "label");
        GwControl *control = new_control(lua_tostring(L, -1));
        if (!control) { lua_settop(L, entry - 1); break; }
        if (lua_getfield(L, entry, "button") == LUA_TTABLE || lua_isuserdata(L, -1)) {
            const int place = lua_gettop(L);
            control->x = number(L, place, "left"); control->y = number(L, place, "top");
            control->w = number(L, place, "width"); control->h = number(L, place, "height");
        }
        if (lua_getfield(L, entry, "keys") == LUA_TTABLE)
            for (lua_pushnil(L); lua_next(L, -2); lua_pop(L, 1))
                if (lua_type(L, -2) == LUA_TSTRING) {
                    int player;
                    const int key = key_of(lua_tostring(L, -2), &player);
                    /* of several, the first of the list above: Lua goes through a table in an order of its own, another one at each start */
                    if (key >= 0 && (control->key[player] < 0 || key < control->key[player])) control->key[player] = key;
                }
        lua_settop(L, entry - 1);
    }
    lua_pop(L, 1);
}

/* The older system.init( body, { up = { codes..., label }, ... }, ... ): labels and keys; the places are found at each press (old_press). */
static void read_keymap(lua_State *L, int keymap) {
    if (!lua_istable(L, keymap)) return;
    for (int i = 0; i < 2 * GW_KEYS; ++i) {
        const int player = i / GW_KEYS, key = i % GW_KEYS;
        char name[8];
        snprintf(name, sizeof name, player ? "%s/2" : "%s", names[key]);
        if (lua_getfield(L, keymap, name) == LUA_TTABLE) {
            lua_geti(L, -1, luaL_len(L, -1));
            GwControl *control = new_control(lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "");
            if (control) control->key[player] = key;
            lua_pop(L, 1);
        }
        lua_pop(L, 1);
    }
}

static int start_game(lua_State *L) {
    const int count = lua_gettop(L);
    control_count = 0;
    old_form = count > 0 && !lua_istable(L, 1);
    if (old_form) {
        lua_pushvalue(L, 1);
        body_ref = luaL_ref(L, LUA_REGISTRYINDEX);
        read_keymap(L, 2);
        if (count >= 6) { lua_pushnil(L); lua_replace(L, 6); }
    } else if (count > 0) {
        read_controls(L, 1);
        lua_pushnil(L); lua_setfield(L, 1, "zoom");
    }
    lua_pushvalue(L, lua_upvalueindex(1));
    lua_insert(L, 1);
    lua_call(L, count, LUA_MULTRET);
    return lua_gettop(L);
}

/* Called by the staged gwlua.c (retrorecomp/gamewatch_build.py) before any script: the engine's units keep what they find in their turn. */
void gw_engine_limits(lua_State *L) {
    static const char *const gone[] = {"package", "debug", "dofile", "loadfile"};
    for (size_t i = 0; i < sizeof gone / sizeof *gone; ++i) { lua_pushnil(L); lua_setglobal(L, gone[i]); }
    lua_pushcfunction(L, open_library); lua_setglobal(L, "require");
    lua_getglobal(L, "load"); lua_pushcclosure(L, load_text, 1); lua_setglobal(L, "load");
    lua_getglobal(L, "string"); lua_pushnil(L); lua_setfield(L, -2, "dump"); lua_pop(L, 1);
    lua_getglobal(L, "setmetatable"); lua_pushcclosure(L, set_metatable, 1); lua_setglobal(L, "setmetatable");
}

/* And when the engine's library is ready, before the game's script. */
void gw_engine_script_ready(lua_State *L) {
    lua_getglobal(L, "system");
    lua_getfield(L, -1, "init"); lua_pushcclosure(L, start_game, 1); lua_setfield(L, -2, "init");
    if (fixed_clock) {
        lua_pushcfunction(L, fixed_now); lua_setfield(L, -2, "now");
        lua_pushcfunction(L, fixed_split); lua_setfield(L, -2, "splittime");
        lua_pushcfunction(L, fixed_random); lua_setfield(L, -2, "randomize");
    }
    lua_pop(L, 1);
    lua_sethook(L, count_steps, LUA_MASKCOUNT, STEPS);
}

/* --- the program's side -------------------------------------------------------------------------------------------------------- */

int gw_engine_start(const GwGame *game) {
    error_text[0] = 0; failures = steps = endless = in_a_row = often = told = control_count = old_form = 0; frames_run = window_end = 0; body_ref = LUA_NOREF;
    memory_most = memory_used;
    fixed_clock = game->fixed_clock;
    memset(&state, 0, sizeof state);
    gw_archive_start_script(game->start, game->start_size);
    const int result = gwrom_init(&rom, (void *)game->game, game->game_size, 0);
    if (result != GWROM_OK) { snprintf(error_text, sizeof error_text, "%s", gwrom_error_message(result)); return 0; }
    rl_sprite_init(); rl_sound_init(); rl_srand(1);
    running = 1;
    if (gwlua_create(&state, &rom) || !gw_picture_left()) {
        GwPicture picture;                  /* a body as wide as the screen begins at 0: it is there if it can be drawn */
        gw_picture_draw(&picture);
        if (!state.L || !picture.pixels) {
            if (!error_text[0]) snprintf(error_text, sizeof error_text, "the game's script shows no console");
            gw_engine_stop();
            return 0;
        }
    }
    return 1;
}

void gw_engine_stop(void) {
    if (!running) return;
    running = 0;
    rl_sound_stop_all();                    /* before the script's end frees the sounds */
    gwlua_destroy(&state);
    gw_picture_reset();
    gwrom_destroy(&rom);
}

int gw_engine_frame(void) {
    const int64_t before = state.now;
    const int failed = failures;
    steps = 0;
    gwlua_tick(&state);
    /* The start scripts of older files return nothing, and the engine then takes the game for paused: here it never is. */
    if (state.now == before) state.now += 16666;
    ++frames_run;
    if (endless) { snprintf(error_text, sizeof error_text, "%s", ENDLESS); return 0; }
    if (failures != failed) {
        if (frames_run > window_end) { window_end = frames_run + WINDOW; often = 0; }
        ++often;
        return ++in_a_row < ROW;
    }
    in_a_row = 0;
    if (often < OFTEN || told) return 1;
    told = 1;
    return 2;
}

const int16_t *gw_engine_sound(int *frames) { *frames = RL_SAMPLES_PER_FRAME; return rl_sound_mix(); }
const char *gw_engine_error(void) { return error_text; }
long gw_engine_memory(void) { return (long)(memory_most / 1024); }
void gw_engine_key(int player, int key, int down) { if (key >= 0 && key < GW_KEYS) gwlua_set_button(&state, player & 1, GWLUA_UP + key, down); }
int gw_engine_controls(const GwControl **list) { *list = controls; return control_count; }

/* The engine reads the pointer as libretro gives it, -32767 to 32767 over its whole screen: the number it turns back into this very pixel. */
static int pointer_value(int pixel, int size) { return size > 0 ? (int)(((long long)pixel * 65534 + size - 1) / size) - 32767 : 0; }
void gw_engine_pointer(int x, int y, int down) {
    gwlua_set_pointer(&state, pointer_value(x + gw_picture_left(), state.width), pointer_value(y, state.height), down);
}

/* The older form: which image takes the press is the engine's own rule (compatinit.lua: the newest one there with a mouse handler). One that
 * shares the body's handler is the body: the original program was dragged by it. */
static int old_press(lua_State *L) {
    const int x = (int)lua_tointeger(L, 1), y = (int)lua_tointeger(L, 2);
    lua_settop(L, 0);
    lua_rawgeti(L, LUA_REGISTRYINDEX, body_ref);                            /* 1: the body */
    lua_getfield(L, 1, "onmousedown");                                      /* 2: its handler */
    lua_getglobal(L, "system"); lua_getfield(L, -1, "loadunit"); lua_pushliteral(L, "extctrls"); lua_call(L, 1, 1);
    lua_getfield(L, -1, "images");
    lua_replace(L, 3); lua_settop(L, 3);                                    /* 3: every image */
    for (lua_Integer i = luaL_len(L, 3); i > 0; --i) {
        lua_settop(L, 3);
        lua_geti(L, 3, i);
        lua_getfield(L, 4, "visible"); lua_getfield(L, 4, "haspicture");
        if (!lua_toboolean(L, 5) && lua_toboolean(L, 6)) continue;
        lua_getfield(L, 4, "onmousedown"); lua_getfield(L, 4, "onclick");
        if (!lua_toboolean(L, 7) && !lua_toboolean(L, 8)) continue;
        const int left = number(L, 4, "left"), top = number(L, 4, "top");
        if (x < left || y < top || x >= left + number(L, 4, "width") || y >= top + number(L, 4, "height")) continue;
        lua_pushboolean(L, !lua_rawequal(L, 4, 1) && !(lua_rawequal(L, 7, 2) && !lua_toboolean(L, 8)));
        return 1;
    }
    lua_pushboolean(L, 0);
    return 1;
}

int gw_engine_control_at(int x, int y) {
    if (old_form) {
        lua_State *L = state.L;
        int hit = 0;
        steps = 0;
        lua_pushcfunction(L, old_press); lua_pushinteger(L, x); lua_pushinteger(L, y);
        if (lua_pcall(L, 2, 1, 0) == LUA_OK) hit = lua_toboolean(L, -1);
        lua_pop(L, 1);
        return hit ? GW_CONTROLS : -1;
    }
    for (int i = 0; i < control_count; ++i)
        if (x >= controls[i].x && y >= controls[i].y && x < controls[i].x + controls[i].w && y < controls[i].y + controls[i].h) return i;
    return -1;
}
