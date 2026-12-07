/* The PC key that stands for an X68000 sign. Original Retro-Recomp code, MIT.
 *
 * The X68000 reads its keys by libretro id, and the host finds the PC key of a sign through the player's layout, so a French
 * player types « ; » where it is printed. A sign the layout cannot type without Shift has no key that way: « / » and « . » on a
 * French AZERTY keyboard, « - » and « ' » when the digit row stays digits. Such a sign is read where a US keyboard has it, the
 * place the X68000's own keyboard has it too, unless the key there types something the X68000 already reads through the layout
 * (a letter, a digit or one of these signs). Pinball Pinball's right flipper is « / » (Arthur's play test, 7 December 2026).
 * Header only, so that a test can give it a layout of its own (tests/x68000_controls_harness.c). */
#ifndef RR_X68000_KEY_PLACES_H
#define RR_X68000_KEY_PLACES_H

#include <SDL_scancode.h>
#include <SDL_keycode.h>
#include <libretro.h>

typedef SDL_Scancode (*RrX68kScanOfKey)(SDL_Keycode key);
typedef SDL_Keycode (*RrX68kKeyOfScan)(SDL_Scancode scan);

static const struct { unsigned id; SDL_Scancode scan; } rr_x68k_sign_places[] = {
   {RETROK_MINUS, SDL_SCANCODE_MINUS}, {RETROK_EQUALS, SDL_SCANCODE_EQUALS}, {RETROK_BACKSLASH, SDL_SCANCODE_BACKSLASH},
   {RETROK_BACKQUOTE, SDL_SCANCODE_GRAVE}, {RETROK_LEFTBRACKET, SDL_SCANCODE_LEFTBRACKET}, {RETROK_RIGHTBRACKET, SDL_SCANCODE_RIGHTBRACKET},
   {RETROK_SEMICOLON, SDL_SCANCODE_SEMICOLON}, {RETROK_QUOTE, SDL_SCANCODE_APOSTROPHE}, {RETROK_COMMA, SDL_SCANCODE_COMMA},
   {RETROK_PERIOD, SDL_SCANCODE_PERIOD}, {RETROK_SLASH, SDL_SCANCODE_SLASH}};

/* Whether the layout already gives this key to the X68000: a letter, a digit or one of its signs. */
static int rr_x68k_read_by_layout(SDL_Keycode key) {
   unsigned n;
   if ((key >= 'a' && key <= 'z') || (key >= '0' && key <= '9')) return 1;
   for (n = 0; n < sizeof rr_x68k_sign_places / sizeof rr_x68k_sign_places[0]; n++) if ((SDL_Keycode)rr_x68k_sign_places[n].id == key) return 1;
   return 0;
}

/* The PC key of a printable libretro id (below 128): the layout's, else the sign's US place when that key is free. */
static SDL_Scancode rr_x68k_printable_scan(unsigned id, RrX68kScanOfKey scan_of, RrX68kKeyOfScan key_of) {
   unsigned n;
   SDL_Scancode scan = scan_of((SDL_Keycode)id);
   if (scan != SDL_SCANCODE_UNKNOWN) return scan;
   for (n = 0; n < sizeof rr_x68k_sign_places / sizeof rr_x68k_sign_places[0]; n++)
      if (rr_x68k_sign_places[n].id == id) return rr_x68k_read_by_layout(key_of(rr_x68k_sign_places[n].scan)) ? SDL_SCANCODE_UNKNOWN : rr_x68k_sign_places[n].scan;
   return SDL_SCANCODE_UNKNOWN;
}

/* A US layout of our own, the same on every PC: in a multiplayer session the keys travel as the places a US keyboard would press
 * (the X68000's own keyboard has its keys there too), so every seat reads the same X68000 keys whatever its own layout. The seat
 * that presses turns its layout into these places; the others read them as they are (rrhk_x68k.inc, reference_host.c). */
static SDL_Scancode rr_x68k_us_scan_of(SDL_Keycode key) {
   unsigned n;
   if (key >= 'a' && key <= 'z') return (SDL_Scancode)(SDL_SCANCODE_A + (key - 'a'));
   if (key >= '1' && key <= '9') return (SDL_Scancode)(SDL_SCANCODE_1 + (key - '1'));
   if (key == '0') return SDL_SCANCODE_0;
   for (n = 0; n < sizeof rr_x68k_sign_places / sizeof rr_x68k_sign_places[0]; n++)
      if ((SDL_Keycode)rr_x68k_sign_places[n].id == key) return rr_x68k_sign_places[n].scan;
   switch (key) {
   case SDLK_RETURN: return SDL_SCANCODE_RETURN; case SDLK_ESCAPE: return SDL_SCANCODE_ESCAPE;
   case SDLK_BACKSPACE: return SDL_SCANCODE_BACKSPACE; case SDLK_TAB: return SDL_SCANCODE_TAB; case SDLK_SPACE: return SDL_SCANCODE_SPACE;
   default: return SDL_SCANCODE_UNKNOWN;
   }
}
static SDL_Keycode rr_x68k_us_key_of(SDL_Scancode scan) {
   unsigned n;
   if (scan >= SDL_SCANCODE_A && scan <= SDL_SCANCODE_Z) return 'a' + (scan - SDL_SCANCODE_A);
   if (scan >= SDL_SCANCODE_1 && scan <= SDL_SCANCODE_9) return '1' + (scan - SDL_SCANCODE_1);
   if (scan == SDL_SCANCODE_0) return '0';
   for (n = 0; n < sizeof rr_x68k_sign_places / sizeof rr_x68k_sign_places[0]; n++)
      if (rr_x68k_sign_places[n].scan == scan) return (SDL_Keycode)rr_x68k_sign_places[n].id;
   return SDLK_UNKNOWN;
}

#endif
