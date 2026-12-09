/* ---- HOST_KIT D61 (7 December 2026, Arthur): the light of a pad that has one ----
 * A DualShock 4's light bar, a DualSense's: « Pad light: Dim orange (the default) / Off / Leave as it is », one choice for this PC.
 * SDL only, no state: the games' kit (rrhk_input.c, at each pad it opens) and the converter's controller bridge
 * (native/player_gamepad.c, the front-end and the converted-games list) include this one file.
 * - Set once, when a pad opens (and when the choice changes), never each frame. « Leave as it is » never calls SDL at all.
 * - Nothing is given back on exit: SDL cannot read a pad's colour, so the one that was there is unknown. The pad keeps ours until it
 *   is switched off or unplugged, or until another program sets its own.
 * - Bluetooth: SDL lights a DualShock 4 only in its full mode, the D47 hint (SDL_JOYSTICK_HIDAPI_PS4_RUMBLE, _PS5_RUMBLE): asked
 *   here unless the choice is « Leave as it is ». SDL keeps the colour asked before and gives it as the mode turns on; a DualSense on
 *   Bluetooth gets it once its own connection animation is over (SDL waits). Same cost as D47's: the pad stays in its full mode,
 *   lost to the programs that read it through DirectInput, until it reconnects.
 * - A pad behind Steam Input is Steam's virtual pad to SDL (vendor 0x28DE, a Steam Deck's or Steam Controller's too): no light of ours,
 *   and the log says so (never an error); a pad behind DS4Windows' Xbox mode shows no light at all, and a pad without one is not logged. */

#if defined(__GNUC__) || defined(__clang__)
#define RR_PAD_LIGHT_SHARED __attribute__((unused))     /* each includer uses its own part */
#else
#define RR_PAD_LIGHT_SHARED
#endif
enum { RR_PAD_LIGHT_ORANGE, RR_PAD_LIGHT_OFF, RR_PAD_LIGHT_LEAVE, RR_PAD_LIGHT_MODES };
/* Very dim: about 5 % of full (13 of 255), red over green as 3.25 to 1 for orange. Arthur, 7 December 2026, on his DualShock 4: the hue of
 * 32, 10, 0 was right but it shone like the PS4's own light; « barely visible, about 5 %, 10 % at most ». The lowest values that still
 * keep the hue: 13, 4 (a green of 3 would be 4.3 to 1, redder; the pad's rounding at such values is unmeasured). */
enum { RR_PAD_LIGHT_RED = 13, RR_PAD_LIGHT_GREEN = 4, RR_PAD_LIGHT_BLUE = 0 };
/* What happened to one pad, for the log. */
enum { RR_LIGHT_LEFT, RR_LIGHT_SET, RR_LIGHT_WAITING, RR_LIGHT_STEAM, RR_LIGHT_NONE };
#define RR_PAD_LIGHT_STEAM_VENDOR 0x28DE

RR_PAD_LIGHT_SHARED static const char *const rr_pad_light_keys[RR_PAD_LIGHT_MODES] = {"orange", "off", "leave"};

/* The key kept in the settings ([Manettes] pad_light): orange, off or leave; anything else is the default. */
RR_PAD_LIGHT_SHARED static int rr_pad_light_mode(const char *text) {
    for (int i = 0; i < RR_PAD_LIGHT_MODES; ++i) if (text && !SDL_strcasecmp(text, rr_pad_light_keys[i])) return i;
    return RR_PAD_LIGHT_ORANGE;
}

/* Before a Sony pad on Bluetooth opens (or after: SDL turns an open pad's full mode on when the hint comes). */
RR_PAD_LIGHT_SHARED static void rr_pad_light_hint(int mode) {
    if (mode == RR_PAD_LIGHT_LEAVE) return;
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5_RUMBLE, "1");
}

RR_PAD_LIGHT_SHARED static int rr_pad_light_apply(SDL_GameController *pad, int mode) {
    if (!pad || mode < 0 || mode >= RR_PAD_LIGHT_LEAVE) return RR_LIGHT_LEFT;
    if (SDL_GameControllerGetVendor(pad) == RR_PAD_LIGHT_STEAM_VENDOR) return RR_LIGHT_STEAM;
    const SDL_GameControllerType type = SDL_GameControllerGetType(pad);
    const bool sony = type == SDL_CONTROLLER_TYPE_PS4 || type == SDL_CONTROLLER_TYPE_PS5;
    /* a DualShock 4 on Bluetooth says it has no light until its full mode is on: asked all the same, SDL keeps the colour */
    if (!sony && !SDL_GameControllerHasLED(pad)) return RR_LIGHT_NONE;
    const bool on = mode == RR_PAD_LIGHT_ORANGE;
    if (SDL_GameControllerSetLED(pad, on ? RR_PAD_LIGHT_RED : 0, on ? RR_PAD_LIGHT_GREEN : 0, on ? RR_PAD_LIGHT_BLUE : 0) == 0)
        return RR_LIGHT_SET;
    return sony ? RR_LIGHT_WAITING : RR_LIGHT_NONE;
}

RR_PAD_LIGHT_SHARED static const char *rr_pad_light_said(int outcome) {
    switch (outcome) {
    case RR_LIGHT_SET: return "set";
    case RR_LIGHT_WAITING: return "asked, waits for the pad's full mode (Bluetooth)";
    case RR_LIGHT_STEAM: return "not ours: a Steam pad, or Steam Input holds it";
    case RR_LIGHT_NONE: return "none SDL can set";
    default: return "left as it is";
    }
}
