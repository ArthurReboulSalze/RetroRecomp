/* Commodore CDTV adapter: the machine contract of the host kit over the CDTV game (native/amiga_cd32/cd32_game.cpp, built with the board of
 * native/amiga_cdtv). What it shares with the CD32 is in rrhk_amiga_cd.inc. The CDTV is played as the Amiga 500 it is built on: the same
 * controls, the joystick of port 2, the mouse or a second joystick in port 1, the keyboard. Of the console's remote control only Enter is on the pad
 * (Start): the games need no more, and the keypad has its digits; the machine takes its other keys too (cd32_machine.h). Sound: 48 kHz stereo, already mixed with the
 * disc's. Original Retro-Recomp code, MIT. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "retro_menu.h"
#include "amiga_machine/amiga_session.h"
#include "amiga_cd32/cd32_host.h"
#include "hostkit/hostkit.h"
#include "runtime_i18n.h"
#include "hostkit/words/cdtv.inc"   /* its own game-menu words (rr_words_add) */

/* The rows, keys and buttons of the Amiga 500 (rrhk_amiga.inc), in its order. */
#define PADS(button) {button, button}
#define KEY(scancode) {scancode, SDL_SCANCODE_UNKNOWN}
enum { UP, DOWN, LEFT, RIGHT, FIRE, FIRE2, START, PAUSE, KEY1, ACTIONS = KEY1 + RRHK_KEY_ROWS };
static const RrhkAction cd_actions[ACTIONS] = {
    {"Up", L"Up", 1u << UP, RRHK_DIR, 0, KEY(SDL_SCANCODE_UP), PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", 1u << DOWN, RRHK_DIR, 0, KEY(SDL_SCANCODE_DOWN), PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", 1u << LEFT, RRHK_DIR, 0, KEY(SDL_SCANCODE_LEFT), PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", 1u << RIGHT, RRHK_DIR, 0, KEY(SDL_SCANCODE_RIGHT), PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)},
    {"Button A", L"Button A", 1u << FIRE, RRHK_FACE, 0, KEY(SDL_SCANCODE_S), PADS(SDL_CONTROLLER_BUTTON_A)},
    {"Button B", L"Button B", 1u << FIRE2, RRHK_FACE, 0, KEY(SDL_SCANCODE_D), PADS(SDL_CONTROLLER_BUTTON_B)},
    {"Start", L"Start", 1u << START, RRHK_SYSTEM, 0, KEY(SDL_SCANCODE_RETURN), PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Pause", L"Pause", 1u << PAUSE, RRHK_SYSTEM, 0, KEY(SDL_SCANCODE_UNKNOWN), PADS((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)},
    RRHK_KEY_ACTIONS(KEY1)};
static const uint16_t cd_joy[ACTIONS] = {
    [UP] = RR_AMIGA_JOY_UP, [DOWN] = RR_AMIGA_JOY_DOWN, [LEFT] = RR_AMIGA_JOY_LEFT, [RIGHT] = RR_AMIGA_JOY_RIGHT,
    [FIRE] = RR_AMIGA_JOY_FIRE, [FIRE2] = RR_AMIGA_JOY_FIRE2};
#define CD_START_KEY 0x43       /* Start is the remote control's Enter, which is the keypad's: a CDTV title knows it, as sold it had no keyboard */
#define CD_START_NAME "KEYPAD ENTER"

#define CD_INI_SECTION L"AmigaCDTV"
#define CD_CONSOLE_NAME "Commodore CDTV"
#define CD_FOLDER "cdtv"
#define CD_WORDS RR_WORDS_CDTV_ROWS
#define CD_WORD_COUNT RR_WORDS_CDTV_COUNT
#include "hostkit/adapters/rrhk_amiga_cd.inc"
