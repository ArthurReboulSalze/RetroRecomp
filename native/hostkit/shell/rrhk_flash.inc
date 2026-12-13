/* ---- HOST_KIT D64 (Arthur, 13 December 2026): the flash of a light gun, hidden from the player ----
 * Included by rrhk_video.c. A light gun game finds where the gun points by what it sees: at each shot the game shows a white picture, or a
 * black one with a white box per target, for a frame or a few, and reads the gun. The machine must draw it; the player need not see it.
 *
 * Shown instead: the last normal picture, again. The machine's own picture is read and never written, so what its gun sees, its states, its
 * replays and every digest are what they were; the choice is this PC's and nothing of it enters a match.
 *
 * When (measured on Operation Wolf, Duck Hunt, Lethal Enforcers and Maximum Force, docs/HOST_KIT.md D64):
 *   - only near a shot: from a trigger pressed until FLASH_AFTER frames after it is let go. Duck Hunt shoots at the release. A white
 *     explosion or a black screen away from a shot is never touched;
 *   - only a picture of a gun's flash: nearly all white, or nearly all black but for white boxes (rrhk_flash_picture);
 *   - unless the scene itself is so when the shot starts (Assault City's results, white words on black): that is the normal picture then;
 *   - and the way back from a black one: a NES game shows its background's one colour for a frame, then a picture not yet whole (Hogan's
 *     Alley's people come back one by one, Gumshoe's box is still there): those two too;
 *   - never longer than FLASH_HELD frames after the last normal picture: a white or black picture that lasts (an explosion, a cut to a
 *     black screen when the shot chose a menu's line) is shown from there on, an eighth of a second late at most.
 * The normal pictures are kept only near a shot, so a game whose trigger rests copies nothing. */
enum { FLASH_AFTER = 12, FLASH_HELD = 8, FLASH_STEP = 4 };
static struct {
    uint32_t *pixels;             /* the last normal picture, in the machine's own rows */
    size_t room;
    int width, height, pitch;
    uint64_t frame;
    bool valid;
    bool held[RRHK_GUNS], shot;   /* the triggers; one moved since the last picture */
    bool near_shot;
    uint64_t until;               /* near a shot up to this frame */
    int scene;                    /* the kind the game's own scene is (rrhk_flash_picture), from the picture the shot started on */
    bool back;                    /* a black one was just hidden: the game's picture is coming back */
} flash;

/* Each time a gun's pointer reaches the machine (rrhk_pointer_apply): alone, in a match, from a test's script. */
void rrhk_flash_trigger(int gun, bool fire) {
    if (gun < 0 || gun >= RRHK_GUNS) return;
    if (fire || flash.held[gun]) flash.shot = true;
    flash.held[gun] = fire;
}

/* 0 the game's own picture, 1 a white flash, 2 a black one. One pixel in sixteen. White is any light grey: Space Gun, Assault City and
 * Rescue Mission flash the Master System's grey, 170 of 255. */
int rrhk_flash_picture(const uint32_t *pixels, int width, int height, int pitch) {
    int white = 0, black = 0, all = 0;
    for (int y = FLASH_STEP / 2; y < height; y += FLASH_STEP) {
        const uint32_t *row = pixels + (size_t)y * pitch;
        for (int x = FLASH_STEP / 2; x < width; x += FLASH_STEP, ++all) {
            const int r = (int)(row[x] >> 16 & 255), g = (int)(row[x] >> 8 & 255), b = (int)(row[x] & 255);
            const int high = SDL_max(r, SDL_max(g, b)), low = SDL_min(r, SDL_min(g, b));
            white += low >= 160 && high - low <= 40;
            black += high <= 40;
        }
    }
    if (!all || (white + black) * 100 < all * 95) return 0;        /* a colour somewhere: the game's own picture */
    return white * 100 >= all * 60 ? 1 : black * 100 >= all * 90 ? 2 : 0;
}

/* One colour all over, as the same pixels show it. */
static bool flash_plain(const uint32_t *pixels, int width, int height, int pitch) {
    const uint32_t first = pixels[(size_t)(FLASH_STEP / 2) * pitch + FLASH_STEP / 2] & 0xFFFFFF;
    int other = 0, all = 0;
    for (int y = FLASH_STEP / 2; y < height; y += FLASH_STEP)
        for (int x = FLASH_STEP / 2; x < width; x += FLASH_STEP, ++all) other += (pixels[(size_t)y * pitch + x] & 0xFFFFFF) != first;
    return other * 100 < all * 2;
}

/* The picture to show for this frame: the machine's, or the last normal one while a shot's flash is up. */
static const uint32_t *flash_shown(const RrhkRun *run, const uint32_t *pixels, int width, int height, int pitch) {
    if (!rrhk.hide_flash || !rrhk_gun_plugged()) { flash.valid = flash.near_shot = flash.shot = false; return pixels; }
    const uint64_t frame = run->frame;
    if (frame < flash.frame) { flash.valid = flash.near_shot = flash.back = false; flash.frame = 0; }        /* the machine started again */
    const bool starts = flash.shot && !flash.near_shot;
    if (flash.shot) { flash.shot = false; flash.near_shot = true; flash.until = frame + FLASH_AFTER; }
    if (!flash.near_shot) return pixels;
    if (frame > flash.until || frame + FLASH_AFTER < flash.until) { flash.near_shot = flash.valid = flash.back = false; return pixels; }   /* over, or a state loaded */
    const bool same = flash.valid && flash.width == width && flash.height == height && flash.pitch == pitch &&
                      frame >= flash.frame && frame - flash.frame <= FLASH_HELD;
    const int kind = rrhk_flash_picture(pixels, width, height, pitch);
    if (starts || !kind) flash.scene = kind;
    if (kind != flash.scene) {
        flash.back = same && kind == 2;
        return same ? flash.pixels : pixels;
    }
    if (same && flash.back) { flash.back = flash_plain(pixels, width, height, pitch); return flash.pixels; }
    flash.back = false;
    if (same && frame == flash.frame) return pixels;               /* a menu over the game: the same picture drawn again, kept already */
    /* as many rows as the machine's own buffer: Scale2x reads all of it, past the visible part (rrhk_scale2x) */
    const size_t need = (size_t)pitch * SDL_max(height, run->machine->max_height);
    if (need > flash.room) {
        uint32_t *grown = (uint32_t *)calloc(need, sizeof *grown);
        if (!grown) { flash.valid = false; return pixels; }
        free(flash.pixels);
        flash.pixels = grown; flash.room = need;
    }
    for (int y = 0; y < height; ++y) memcpy(flash.pixels + (size_t)y * pitch, pixels + (size_t)y * pitch, (size_t)width * sizeof *pixels);
    flash.width = width; flash.height = height; flash.pitch = pitch; flash.frame = frame; flash.valid = true;
    return pixels;
}
