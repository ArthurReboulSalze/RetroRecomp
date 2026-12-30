/* Amiga CD32 adapter: the machine contract of the host kit over the CD32 game (native/amiga_cd32/cd32_game.cpp). Two pads of seven buttons and,
 * as on the console's own ports, a mouse and a keyboard. What it shares with the CDTV is in rrhk_amiga_cd.inc: the window answers as an
 * Amiga 1200's. The sound is 48 kHz stereo, already mixed with the disc's. Original Retro-Recomp code, MIT. */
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
#include "hostkit/words/cd32.inc"   /* its own game-menu words (rr_words_add) */

/* The rows, keys and buttons of the CD32 pad on the Amiga 1200 (rrhk_amiga.inc), in its order. */
#define PADS(button) {button, button}
#define KEY(scancode) {scancode, SDL_SCANCODE_UNKNOWN}
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
enum { UP, DOWN, LEFT, RIGHT, FIRE, FIRE2, START, PAUSE, YELLOW, GREEN, FORWARD, REVERSE, KEY1, ACTIONS = KEY1 + 4 };
_Static_assert(ACTIONS <= 16, "the actions must fit the kit's 16-bit pad word");
/* The pad by place (D73): red at the bottom, blue right, green left, yellow top, as on the console's own (AMIGA_CD32.md). */
static const RrhkAction cd_actions[ACTIONS] = {
    {"Up", L"Up", 1u << UP, RRHK_DIR, 0, KEY(SDL_SCANCODE_UP), PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", 1u << DOWN, RRHK_DIR, 0, KEY(SDL_SCANCODE_DOWN), PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", 1u << LEFT, RRHK_DIR, 0, KEY(SDL_SCANCODE_LEFT), PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", 1u << RIGHT, RRHK_DIR, 0, KEY(SDL_SCANCODE_RIGHT), PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)},
    {"Red", L"Red", 1u << FIRE, RRHK_FACE, 0, KEY(SDL_SCANCODE_S), PADS(SDL_CONTROLLER_BUTTON_A)},
    {"Blue", L"Blue", 1u << FIRE2, RRHK_FACE, 0, KEY(SDL_SCANCODE_D), PADS(SDL_CONTROLLER_BUTTON_B)},
    {"Play", L"Play", 1u << START, RRHK_SYSTEM, 0, KEY(SDL_SCANCODE_RETURN), PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Pause", L"Pause", 1u << PAUSE, RRHK_SYSTEM, 0, KEY(SDL_SCANCODE_UNKNOWN), PADS(NO_PAD)},
    {"Yellow", L"Yellow", 1u << YELLOW, RRHK_FACE, 0, KEY(SDL_SCANCODE_A), PADS(SDL_CONTROLLER_BUTTON_Y), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_X)},
    {"Green", L"Green", 1u << GREEN, RRHK_FACE, 0, KEY(SDL_SCANCODE_W), PADS(SDL_CONTROLLER_BUTTON_X), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_Y)},
    {"Forward", L"Forward", 1u << FORWARD, RRHK_FACE, 0, KEY(SDL_SCANCODE_E), PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)},
    {"Reverse", L"Reverse", 1u << REVERSE, RRHK_FACE, 0, KEY(SDL_SCANCODE_Q), PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    RRHK_KEY_ROW_(1, KEY1, SDL_CONTROLLER_BUTTON_INVALID), RRHK_KEY_ROW_(2, KEY1, SDL_CONTROLLER_BUTTON_INVALID),
    RRHK_KEY_ROW_(3, KEY1, SDL_CONTROLLER_BUTTON_INVALID), RRHK_KEY_ROW_(4, KEY1, SDL_CONTROLLER_BUTTON_INVALID)};
static const uint16_t cd_joy[ACTIONS] = {
    [UP] = RR_AMIGA_JOY_UP, [DOWN] = RR_AMIGA_JOY_DOWN, [LEFT] = RR_AMIGA_JOY_LEFT, [RIGHT] = RR_AMIGA_JOY_RIGHT,
    [FIRE] = RR_AMIGA_JOY_FIRE, [FIRE2] = RR_AMIGA_JOY_FIRE2, [START] = RR_AMIGA_JOY_PLAY, [YELLOW] = RR_AMIGA_JOY_YELLOW,
    [GREEN] = RR_AMIGA_JOY_GREEN, [FORWARD] = RR_AMIGA_JOY_FORWARD, [REVERSE] = RR_AMIGA_JOY_REVERSE};
#define CD_START_NAME ""
#define CD_START_KEY 0          /* Start is the pad's own Play button */

#define CD_INI_SECTION L"AmigaCD32"
#define CD_CONSOLE_NAME "Amiga CD32"
#define CD_FOLDER "cd32"
#define CD_WORDS RR_WORDS_CD32_ROWS
#define CD_WORD_COUNT RR_WORDS_CD32_COUNT
#include "hostkit/adapters/rrhk_amiga_cd.inc"
