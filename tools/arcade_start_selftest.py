"""The pad's Start on an arcade cabinet without a Start button, checked without a ROM and without a window.

    python -B tools/arcade_start_selftest.py

The rule is compiled from the adapter's own text (native/hostkit/adapters/rrhk_arcade.c, between its two marks), never from a copy.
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

    fresh(); press(COIN); press(START); press(RIGHT); press(COIN);
    expect("a coin in the middle of a game makes Start ready, as at the continue screen", press(START), 6);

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


def rule() -> str:
    text = ADAPTER.read_text(encoding='utf-8')
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise ValueError('The marks of the Start rule are gone from rrhk_arcade.c.')
    return text.split(BEGIN)[1].split(END)[0]


def run_checks(project: Path) -> str:
    project.mkdir(parents=True, exist_ok=True)
    (project / 'start_checks.c').write_text(CHECKS.replace('@RULE@', rule()), encoding='utf-8', newline='\n')
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroArcadeStart C)
set(CMAKE_C_STANDARD 11)
add_executable(checks start_checks.c)
target_include_directories(checks PRIVATE "{(ROOT / 'native/arcade_player').as_posix()}")
target_compile_options(checks PRIVATE -Wall -Wextra)
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    return run([build_executable(project / 'build', 'checks')], timeout=60)       # a failure raises, with the checks' own lines


def main() -> int:
    output = run_checks(ROOT / '.build/arcade-start-selftest')
    print(output)
    return 0 if output.rstrip().endswith('PASS') else 1


if __name__ == '__main__':
    sys.exit(main())
