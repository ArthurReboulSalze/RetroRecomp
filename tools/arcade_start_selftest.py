"""The pad's Start on an arcade cabinet without a Start button, checked without a ROM and without a window.

    python -B tools/arcade_start_selftest.py

Two programs, both from the adapter's own text (native/hostkit/adapters/rrhk_arcade.c), never from a copy:
  - checks: the rule alone, between its two marks, through the players' cases;
  - wiring: the whole adapter, around a stand-in of the kit and of the board, asked through the kit's own table (RrhkMachine). Each player's place must be in the
    snapshot and in the digest, go away at a restart, be set by a loaded state, and hear the guns' triggers. Needs SDL's headers and library (.deps).
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args

ADAPTER = ROOT / 'native/hostkit/adapters/rrhk_arcade.c'
BEGIN, END = '/* arcade start: begin */\n', '/* arcade start: end */\n'

CHECKS = r'''
#include <stdio.h>
#include "arcade_board.h"
@RULE@
enum { B1 = 1 << ARCADE_B1, B2 = 1 << ARCADE_B2, START = 1 << ARCADE_START, COIN = 1 << ARCADE_COIN, SERVICE = 1 << ARCADE_SERVICE, RIGHT = 1 << ARCADE_RIGHT, TEST = 1 << ARCADE_TEST };
static uint8_t seat;
static int failures;
/* A control held for some frames, then released: whether Button 1 reached the board, and for how many frames. */
static int press(int word)
{
    int seen = 0;
    for (int n = 0; n < 6; ++n) {
        const int out = coin_start_word(&seat, (uint16_t)word);
        if ((out | B1) != (word | B1) || (word & B1 && !(out & B1))) { printf("FAIL a control was lost or added: %x gave %x\n", word, out); ++failures; }
        seen += out & B1;
    }
    coin_start_word(&seat, 0);
    return seen;
}
static void play(int times) { for (int n = 0; n < times; ++n) { press(RIGHT); press(n % 3 ? B2 : B1 | RIGHT); } }
static void expect(const char *what, int got, int wanted) { if (got != wanted) { printf("FAIL %s: %d, not %d\n", what, got, wanted); ++failures; } }
static void fresh(void) { seat = 0; }

int main(void)
{
    expect("no coin yet: Start is Button 1", press(START), 6);
    press(RIGHT);
    expect("free play: and again at the next game", press(START), 6);

    fresh(); press(COIN);
    expect("a coin, then Start joins", press(START), 6);
    expect("not taken by the game: Start again", press(START), 6);
    press(RIGHT);
    expect("in the game: Start does nothing", press(START), 0);
    expect("in the game: still nothing", press(START | RIGHT), 0);
    expect("Button 1 is the player's own", press(B1), 6);
    expect("Button 1 with Start held", press(B1 | START), 6);
    press(COIN);
    expect("a coin at the continue screen: Start continues", press(START), 6);
    press(B2);
    expect("back in the game: nothing", press(START), 0);

    fresh(); press(COIN); press(COIN); press(COIN);
    expect("three coins for more lives, then Start", press(START), 6);
    press(RIGHT);
    expect("in the game: not a jump for each coin too many", press(START), 0);

    fresh(); press(COIN); press(B1); play(200);
    expect("joined with Button 1, then a long game: nothing", press(START), 0);
    press(COIN); press(B1); play(200);
    expect("continued with Button 1: nothing", press(START), 0);
    press(COIN);
    expect("and the next coin makes Start ready again", press(START), 6);
    fresh(); press(COIN); press(START); play(200); press(COIN); play(200);
    expect("a coin for more lives in the middle of a game, and he plays on: nothing", press(START), 0);
    press(COIN); press(B2);
    expect("the same with one attack that is not Button 1", press(START), 0);
    press(COIN); press(RIGHT);
    expect("the continue screen: the stick moved before Start does not take it away", press(START), 6);
    fresh(); press(COIN); press(B2); press(RIGHT); press(B2);
    expect("a first coin: a button that does not join leaves Start ready", press(START), 6);
    fresh(); press(B1); press(RIGHT);
    expect("free play, joined with Button 1: Start as before", press(START), 6);

    fresh(); press(SERVICE);
    expect("the free credit counts as a coin", press(START), 6);
    press(TEST);
    expect("the test button does not end it", press(START), 6);
    press(RIGHT);
    expect("a direction does", press(START), 0);

    fresh(); press(COIN);
    for (int n = 0; n < 600; ++n) coin_start_word(&seat, COIN);
    coin_start_word(&seat, 0);
    press(START); press(RIGHT);
    expect("a coin button held is one coin", press(START), 0);
    fresh(); coin_start_word(&seat, COIN); coin_start_word(&seat, COIN | START); coin_start_word(&seat, COIN | RIGHT); coin_start_word(&seat, 0);
    expect("Start and a move with the coin button still held", press(START), 0);

    seat = COIN_START_LOADED;
    expect("a state loaded at a continue screen: Start works", press(START), 6);
    seat = COIN_START_LOADED;
    press(RIGHT);
    expect("a state loaded in the middle of a game: once the player moves, nothing", press(START), 0);

    /* A match goes back: the words run again from a kept place give the same words and the same place. */
    uint32_t random = 1;
    uint16_t words[400], first[400];
    fresh();
    for (int n = 0; n < 400; ++n) { random = random * 1103515245u + 12345u; words[n] = (uint16_t)(random >> 16 & random >> 8); }
    for (int back = 0; back < 400; back += 7) {
        fresh();
        uint8_t kept = seat;
        for (int n = 0; n < 400; ++n) { if (n == back) kept = seat; first[n] = coin_start_word(&seat, words[n]); }
        const uint8_t end = seat;
        seat = kept;
        for (int n = back; n < 400; ++n) if (coin_start_word(&seat, words[n]) != first[n]) { printf("FAIL a frame run again differs\n"); ++failures; break; }
        if (seat != end) { printf("FAIL the place after the frames run again differs\n"); ++failures; }
    }
    puts(failures ? "FAIL" : "PASS");
    return failures != 0;
}
'''


WIRING = r'''
#include <SDL.h>
#include <stdio.h>
#include <string.h>
#include "arcade_window.h"
#include "arcade_dip_page.h"
#include "arcade_hints.h"
#include "arcade_saves.h"
#include "console16_state.h"
#include "hostkit/hostkit.h"
#include "hostkit/hostkit_session.h"
enum { B1 = 1 << ARCADE_B1, B2 = 1 << ARCADE_B2, START = 1 << ARCADE_START, COIN = 1 << ARCADE_COIN, RIGHT = 1 << ARCADE_RIGHT };

/* ---- the stand-in: a board that is one number, the frame; what the adapter gives it is kept in `given` */
#ifndef CABINET_HAS_START
#define CABINET_HAS_START 0
#endif
const ArcadeGame arcade_game = {.set = "made_up", .title = "Made up", .players = 4, .buttons = 2, .guns = 1, .start_is_button1 = !CABINET_HAS_START};
static ArcadeHeld given;
static uint32_t frame;
static uint16_t others[RRHK_MAX_PLAYERS];
static bool load_works = true;
static void picture(int screen, ArcadePicture *out) { static const uint32_t pixels[64]; (void)screen; *out = (ArcadePicture){pixels, 8, 8, 8}; }
static const ArcadeBoard board = {.name = "Made up", .ini_section = L"MadeUp", .frames_numerator = 60, .frames_denominator = 1, .max_width = 8, .max_height = 8,
                                  .audio_numerator = 48000, .audio_denominator = 1, .audio_channels = 1, .picture = picture};
const ArcadeBoard *arcade_machine(void) { return &board; }
void arcade_step(const ArcadeHeld *held) { given = *held; ++frame; }
void arcade_restart(void) { frame = 0; }
uint32_t arcade_frame_index(void) { return frame; }
size_t arcade_snap_bytes(void) { return sizeof frame; }
void arcade_snap_save(uint8_t *block) { memcpy(block, &frame, sizeof frame); }
bool arcade_snap_load(const uint8_t *block, size_t size) { if (size != sizeof frame) return false; memcpy(&frame, block, size); return true; }
uint64_t arcade_digest(void) { return 1; }                                      /* always the same: only the players' places can change the match's */
bool rr16_state_file(const wchar_t *path, bool load) { (void)path; (void)load; return load_works; }
uint16_t rrhk_pad_word(int player, uint64_t at) { (void)at; return others[player]; }
/* ---- what the adapter calls and nothing here looks at */
uint32_t arcade_toggles_kept(void) { return 0; }
const char *arcade_stopped(void) { return NULL; }
bool arcade_has_pedals(void) { return false; }
ArcadeGun arcade_gun_shown(int x, int y, int w, int h, int r) { (void)x; (void)y; (void)w; (void)h; (void)r; return (ArcadeGun){0, 0, 0, 1}; }
void arcade_dip_set(int index, int setting) { (void)index; (void)setting; }
int arcade_dip_setting(int index) { (void)index; return -1; }
bool arcade_dips_parse(const char *text) { (void)text; return true; }
size_t arcade_dips_text(char *out, size_t capacity) { (void)out; (void)capacity; return 0; }
bool arcade_set_guns_begin(const char *rows, unsigned settle) { (void)rows; (void)settle; return false; }
int arcade_set_guns_step(unsigned frames) { (void)frames; return -1; }
bool arcade_set_guns(const char *rows, unsigned settle) { (void)rows; (void)settle; return false; }
const RrhkPage arcade_dip_page, rrhk_pointer_page;
void arcade_hints_frame(void) {}
void arcade_hints_side_effects(bool allowed) { (void)allowed; }
void arcade_hints_keep(void) {}
bool arcade_saves_begin(const wchar_t *path) { (void)path; return true; }
bool arcade_saves_fresh(void) { return false; }
void arcade_saves_frame(uint64_t now) { (void)now; }
void arcade_saves_side_effects(bool allowed) { (void)allowed; }
size_t arcade_saves_session(void *out, size_t capacity) { (void)out; (void)capacity; return 0; }
bool arcade_saves_session_put(const void *in, size_t size) { (void)in; (void)size; return true; }
bool arcade_saves_commit(void) { return true; }
bool arcade_saves_close(void) { return true; }
unsigned arcade_saves_notice(void) { return 0; }
bool rr16_state_path(wchar_t *path, size_t capacity) { (void)path; (void)capacity; return false; }
bool rr16_state_ready(void) { return true; }
int rrhk_main(const RrhkMachine *machine, const char *title, int scale) { (void)machine; (void)title; (void)scale; return 0; }
RrhkUi *rrhk_ui(void) { static RrhkUi ui; return &ui; }
bool rrhk_pad_axes(int player, uint64_t at, int16_t axes[RRHK_AXES]) { (void)player; (void)at; memset(axes, 0, RRHK_AXES * sizeof *axes); return false; }
void rrhk_autofire_reset(void) {}
void rrhk_notice(const char *text, Uint64 milliseconds) { (void)text; (void)milliseconds; }
SDL_Window *rrhk_window(void) { return NULL; }
bool rrhk_write_ready(void) { return false; }
void rrhk_help_sound_note(RrhkHelp *help) { (void)help; }
bool rrhk_session_active(void) { return false; }
bool rrhk_session_silent(void) { return false; }
const char *rr_tr(const char *english) { return english; }

static int failures;
static void expect(const char *what, long long got, long long wanted) { if (got != wanted) { printf("FAIL %s: %lld, not %lld\n", what, got, wanted); ++failures; } }
static const RrhkMachine *m;
/* One control of one player for three frames, then nothing: did Button 1 reach the board for that player? */
static int press(int player, int word)
{
    int seen = 0;
    for (int n = 0; n < 6; ++n) {
        const uint16_t now = n < 3 ? (uint16_t)word : 0;
        others[2] = player == 2 ? now : 0; others[3] = player == 3 ? now : 0;
        m->run_frame(player == 0 ? now : 0, player == 1 ? now : 0);
        seen |= given.pad[player] & B1;
    }
    return seen;
}
static void trigger(bool fire, bool start) { RrhkPointer p; memset(&p, 0, sizeof p); p.fire = fire; p.start = start; m->pointer_input(0, p); }

int main(void)
{
    static uint8_t ready[64], spent[64];
    m = rrhk_adapter();
#if CABINET_HAS_START
    expect("a cabinet with a Start: its snapshot is the board's own", (long long)m->snap_bound(), sizeof frame);
    press(0, COIN);
    expect("a cabinet with a Start: Start is Start", press(0, START), 0);
    expect("a cabinet with a Start: its digest is the board's own", (long long)m->digest(), 1);
#else
    for (int player = 0; player < 4; ++player) {
        m->reset();
        const uint64_t none = m->digest();
        press(player, COIN);
        const uint64_t coin = m->digest();
        expect("the digest sees a coin", coin != none, 1);
        memset(ready, 0xa5, sizeof ready);
        const size_t size = m->snap_save(ready, sizeof ready);
        for (size_t n = size; n < sizeof ready; ++n) if (ready[n] != 0xa5) { expect("nothing is written after the snapshot's own size", (long long)n, -1); break; }
        expect("the snapshot is as long as it says", (long long)size, (long long)m->snap_bound());
        expect("a snapshot with no room is refused", (long long)m->snap_save(spent, size - 1), 0);
        expect("Start joins", press(player, START), B1);
        press(player, RIGHT);
        expect("the digest sees the join", m->digest() != coin, 1);
        expect("in the game Start does nothing", press(player, START), 0);
        expect("the same snapshot size in the game", (long long)m->snap_save(spent, sizeof spent), (long long)size);
        expect("back before the join", m->snap_load(ready, size), 1);
        expect("the digest goes back too", m->digest() == coin, 1);
        expect("back before the join: Start joins", press(player, START), B1);
        expect("forward again", m->snap_load(spent, size), 1);
        expect("forward again: Start does nothing", press(player, START), 0);
        expect("another size is refused", m->snap_load(ready, size - 1), 0);
        expect("and changes nothing", press(player, START), 0);
        load_works = false;
        expect("a state file that does not load", m->state_file(L"x", true), 0);
        expect("changes nothing", press(player, START), 0);
        load_works = true;
        expect("a state file written", m->state_file(L"x", false), 1);
        expect("changes nothing either", press(player, START), 0);
        expect("a state file loaded", m->state_file(L"x", true), 1);
        expect("makes Start ready", press(player, START), B1);
        press(player, RIGHT);
        expect("until the first move", press(player, START), 0);
        m->reset();
        expect("a restart forgets it all: the digest", m->digest() == none, 1);
        expect("a restart forgets it all: Start without a coin", press(player, START), B1);
    }
    m->reset();
    press(0, COIN);
    trigger(true, false); m->run_frame(0, 0); trigger(false, false); m->run_frame(0, 0);
    expect("a gun's trigger joins, so it uses the coin", press(0, START), 0);
    press(0, COIN);
    trigger(false, true); m->run_frame(0, 0);
    expect("a gun's own Start is a Start", given.pad[0] & B1, B1);
    trigger(false, false);
#endif
    puts(failures ? "FAIL" : "PASS");
    return failures != 0;
}
'''


def rule(adapter: Path = ADAPTER) -> str:
    text = adapter.read_text(encoding='utf-8')
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise ValueError('The marks of the Start rule are gone from rrhk_arcade.c.')
    return text.split(BEGIN)[1].split(END)[0]


def no_sdl() -> str | None:
    """Why the whole adapter cannot be compiled here, or None."""
    from retrorecomp.platforms import sdl_install_current
    return None if sdl_install_current() else 'the pinned static SDL2 is not built (.deps/SDL)'


def run_checks(project: Path, adapter: Path = ADAPTER) -> dict[str, str]:
    """What each program says, by its name; `wiring` and `with_start` are left out where SDL is missing (no_sdl)."""
    from retrorecomp.platforms import sdl_install
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'start_checks.c').write_text(CHECKS.replace('@RULE@', rule(adapter)), encoding='utf-8', newline='\n')
    (project / 'wiring_checks.c').write_text(WIRING, encoding='utf-8', newline='\n')
    names, prefix, text = ['checks'], [], f'''cmake_minimum_required(VERSION 3.20)
project(RetroArcadeStart C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks start_checks.c)
target_include_directories(checks PRIVATE "{native}/arcade_player")
target_compile_options(checks PRIVATE -Wall -Wextra)
'''
    if not no_sdl():
        names += ['wiring', 'with_start']
        prefix = [f'-DCMAKE_PREFIX_PATH={Path(sdl_install()).as_posix()}']
        text += f'''find_package(SDL2 CONFIG REQUIRED)
foreach(target wiring with_start)
  add_executable(${{target}} wiring_checks.c "{adapter.as_posix()}" "{native}/platform_io.c")
  target_include_directories(${{target}} PRIVATE "{native}" "{native}/arcade_player")
  target_compile_definitions(${{target}} PRIVATE SDL_MAIN_HANDLED)
  target_link_libraries(${{target}} PRIVATE SDL2::SDL2-static)
endforeach()
target_compile_definitions(with_start PRIVATE CABINET_HAS_START=1)
'''
    (project / 'CMakeLists.txt').write_text(text, encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(), *prefix], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    return {name: run([build_executable(project / 'build', name)], timeout=60).strip() for name in names}       # a failure raises, with the checks' own lines


def main() -> int:
    said = run_checks(ROOT / '.build/arcade-start-selftest')
    for name, words in said.items():
        print(f'{name}: {words}')
    if no_sdl():
        print(f'wiring: not checked, {no_sdl()}')
    return 0 if set(said.values()) == {'PASS'} else 1


if __name__ == '__main__':
    sys.exit(main())
