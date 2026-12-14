#ifndef RETRO_RECOMP_KEYBOARD_H
#define RETRO_RECOMP_KEYBOARD_H

#include <SDL.h>
#include <stdbool.h>

/* Scancodes remain physical bindings in memory and on disk. Only their menu
 * labels and unsaved letter defaults follow SDL's active keyboard layout. */
static inline const char *rr_keyboard_sign(SDL_Scancode scan) {
    SDL_Keycode key = SDL_GetKeyFromScancode(scan);
    const char *name = key != SDLK_UNKNOWN ? SDL_GetKeyName(key) : NULL;
    return name && name[0] ? name : SDL_GetScancodeName(scan);
}
/* The same, said with what the games' font draws (ASCII, and a Latin-1 letter without its accent). The key under Esc is named by its place when
 * its sign is not ASCII (AZERTY's is a superscript two); a key of the digit row that types another sign by its digit, printed on it too
 * (AZERTY), unless another key types that digit; any other sign the font has not by the US sign. English: the caller translates. */
static inline const char *rr_keyboard_name(SDL_Scancode scan) {
    const char *name = rr_keyboard_sign(scan);
    if (scan >= SDL_SCANCODE_1 && scan <= SDL_SCANCODE_0) {
        const SDL_Keycode digit = scan == SDL_SCANCODE_0 ? SDLK_0 : SDLK_1 + (scan - SDL_SCANCODE_1);
        if (SDL_GetScancodeFromKey(digit) == SDL_SCANCODE_UNKNOWN) return SDL_GetScancodeName(scan);
    }
    for (const unsigned char *c = (const unsigned char *)name; *c; ++c) {
        if (*c < 0x80) continue;
        if (scan == SDL_SCANCODE_GRAVE) return "Under Esc";
        if (*c != 0xC3 || !c[1]) return SDL_GetScancodeName(scan);      /* not U+00C0 to U+00FF */
        ++c;
    }
    return name;
}

static inline SDL_Scancode rr_keyboard_letter(SDL_Keycode key, SDL_Scancode fallback) {
    SDL_Scancode scan = SDL_GetScancodeFromKey(key);
    return scan != SDL_SCANCODE_UNKNOWN ? scan : fallback;
}

/* Shift means either Shift key: a binding on one of them also answers to the
 * other, unless that other key has a binding of its own in the same table
 * (every player's keys). Nothing else is aliased. */
static inline SDL_Scancode rr_keyboard_shift_twin(SDL_Scancode scan) {
    return scan == SDL_SCANCODE_LSHIFT ? SDL_SCANCODE_RSHIFT : scan == SDL_SCANCODE_RSHIFT ? SDL_SCANCODE_LSHIFT : SDL_SCANCODE_UNKNOWN;
}

static inline bool rr_keyboard_held(const Uint8 *state, SDL_Scancode scan, const SDL_Scancode *bound, int count) {
    if (scan <= SDL_SCANCODE_UNKNOWN || scan >= SDL_NUM_SCANCODES) return false;
    if (state[scan]) return true;
    SDL_Scancode twin = rr_keyboard_shift_twin(scan);
    if (twin == SDL_SCANCODE_UNKNOWN || !state[twin]) return false;
    for (int i = 0; i < count; ++i) if (bound[i] == twin) return false;
    return true;
}

#endif
