/* The console on a phone: part of gw_main.c, for Android (or GW_PHONE, which builds the same on a computer for its tests). MIT, Retro-Recomp.
 *
 * The app gives the game the whole screen (arm64/android). The console is drawn in the middle of it, as large as it goes, and its drawn buttons take
 * the fingers, several at once. A sign in the corner, or the phone's Back, opens the menu.
 * RR_ANDROID_CLEAR=1: the app shows this screen above the home screen, and everything around the console is clear. There the console has the size and the
 * place its player gives it: a finger on its body moves it, two change its size, one that stays opens the menu. RR_ANDROID_AT=left,top,right,bottom:
 * where it was touched to be opened (a widget), in pixels of this screen: it stands there, in the middle.
 * The picture goes to the screen through SDL's renderer, premultiplied, and the graphics chip does the scaling. */
#define FINGERS 10
typedef struct { SDL_FingerID id; int used, control, player, key, pointer, body, leaving, frames; float x, y, from_x, from_y; Uint32 since; } Finger;
static Finger fingers[FINGERS];
static int key_fingers[2][GW_KEYS], see_through;
static SDL_Renderer *drawer;
static SDL_Texture *body_picture, *panel_picture, *sign_picture;
static int screen_w, screen_h, sign_x, sign_y, sign_r;  /* the sign: its middle and its radius */
static int middle_x = 500, middle_y = 500;              /* see-through: the body's middle, in thousandths of the screen */
static int given_place[4], place_given;                 /* RR_ANDROID_AT */
static float body_scale = 1, body_left, body_top;       /* a pixel of the body on the screen */
static float pinch_from;
static int pinch_size;
static Uint32 sign_until;

#ifndef __ANDROID__
extern const char *volatile gw_phone_shot;
const char *volatile gw_phone_shot;                     /* a test's: where the next picture goes, with its transparency */
#endif
#ifdef __ANDROID__
/* assets/android/rr_android.c asks these of every game; the other machines answer in native/hostkit/shell. */
int rrhk_menu_state(void);
int rrhk_look_light(void);
int rrhk_touch_ways(void);
void rrhk_screen_key(int scan, bool down);
int rrhk_menu_state(void) { return page != PAGE_NONE; }
int rrhk_look_light(void) { return 100; }
int rrhk_touch_ways(void) { return 2; }                 /* no pad of the app's own: the console is the pad */
void rrhk_screen_key(int scan, bool down) { (void)scan; (void)down; }
#endif

static float unit_of(void) { return SDL_min(screen_w, screen_h) / 1080.0f; }     /* the app's own measure: 1080 across the short side */

static void phone_layout(void) {
    const float unit = unit_of(), band = 150 * unit;
    if (!screen_w || !screen_h || !console.width || !console.height) return;
    if (!see_through) {                                 /* a band is kept for the sign, and the same one opposite: the console stays in the middle */
        const float w = screen_w > screen_h ? screen_w - 2 * band : screen_w - 24 * unit, h = screen_w > screen_h ? screen_h - 24 * unit : screen_h - 2 * band;
        body_scale = SDL_min(w / console.width, h / console.height);
        body_left = (screen_w - console.width * body_scale) / 2;
        body_top = (screen_h - console.height * body_scale) / 2;
        sign_r = (int)(48 * unit); sign_x = (int)(screen_w - 78 * unit); sign_y = (int)(87 * unit);
        return;
    }
    const float whole = SDL_min((float)screen_w / console.width, (float)screen_h / console.height);
    body_scale = whole * size / 100;
    const float w = console.width * body_scale, h = console.height * body_scale;
    body_left = SDL_clamp(screen_w * middle_x / 1000.0f - w / 2, 0, screen_w - w);
    body_top = SDL_clamp(screen_h * middle_y / 1000.0f - h / 2, 0, screen_h - h);
    sign_r = (int)(36 * unit);
    sign_x = (int)(body_left + w - sign_r);
    sign_y = (int)(body_top - sign_r * 1.4f);
    if (sign_y < sign_r) sign_y = (int)(body_top + h + sign_r * 1.4f);
    if (sign_y > screen_h - sign_r) { sign_y = (int)(body_top + sign_r * 1.2f); sign_x = (int)(body_left + w - sign_r * 1.2f); }
}
static int sign_shown(void) { return !page && (!see_through || (sign_until && !SDL_TICKS_PASSED(SDL_GetTicks(), sign_until))); }
static void show_sign(void) { sign_until = (SDL_GetTicks() + 3000) | 1; changed = 1; }

static void phone_resize(int percent) {
    percent = SDL_clamp(percent, 20, 100);
    if (percent == size) return;
    size = percent; changed = 1;
    phone_layout();
}
static void phone_save(void) {
    if (!see_through) return;
    save_number(L"Phone", L"size", size); save_number(L"Phone", L"x", middle_x); save_number(L"Phone", L"y", middle_y);
}

/* --- the fingers ------------------------------------------------------------------------------------------------------------------ */

/* The button under a point of the screen. A finger is wider than these small buttons: the nearest one within its width is meant, but for ACL, which
 * starts the console again and wants a true touch. An older game's buttons are known by its script alone: then GW_CONTROLS. */
static int button_near(float x, float y) {
    const GwControl *list;
    const int count = gw_engine_controls(&list);
    const float bx = (x - body_left) / body_scale, by = (y - body_top) / body_scale;
    const float reach = SDL_min(56 * unit_of() / body_scale, 0.07f * SDL_min(console.width, console.height));
    float best = reach * reach;
    int found = -1;
    for (int i = 0; i < count; ++i) {
        const GwControl *one = &list[i];
        if (one->w <= 0) continue;
        const float dx = SDL_max(SDL_max(one->x - bx, bx - (one->x + one->w)), 0), dy = SDL_max(SDL_max(one->y - by, by - (one->y + one->h)), 0), far_ = dx * dx + dy * dy;
        if (far_ <= 0) return i;
        if (far_ < best && strcmp(one->label, "ACL")) { best = far_; found = i; }
    }
    return found >= 0 ? found : control_at((int)bx, (int)by);
}
static void finger_press(Finger *finger, int control) {
    const GwControl *list;
    const int count = gw_engine_controls(&list);
    finger->control = control; finger->key = -1; finger->pointer = 0;
    if (control < 0) return;
    if (control < count && (list[control].key[0] >= 0 || list[control].key[1] >= 0)) {
        finger->player = list[control].key[0] < 0;
        finger->key = list[control].key[finger->player];
        if (!key_fingers[finger->player][finger->key]++) gw_engine_key(finger->player, finger->key, 1);
        return;
    }
    if (pressing || held >= 0) return;                  /* the engine has one pointer */
    pressing = finger->pointer = 1;
    if (control < count) gw_engine_pointer(list[control].x + list[control].w / 2, list[control].y + list[control].h / 2, 1);
    else gw_engine_pointer((int)((finger->x - body_left) / body_scale), (int)((finger->y - body_top) / body_scale), 1);
}
static void finger_release(Finger *finger) {
    if (finger->key >= 0 && key_fingers[finger->player][finger->key] > 0 && !--key_fingers[finger->player][finger->key]) gw_engine_key(finger->player, finger->key, 0);
    if (finger->pointer) { pressing = 0; gw_engine_pointer(0, 0, 0); }
    finger->control = finger->key = -1; finger->pointer = 0;
}
static void fingers_up(void) { memset(fingers, 0, sizeof fingers); memset(key_fingers, 0, sizeof key_fingers); pinch_from = 0; }
static int on_body(Finger **first, Finger **second) {
    int count = 0;
    for (int i = 0; i < FINGERS; ++i) if (fingers[i].used && fingers[i].body) { if (!count) *first = &fingers[i]; else if (count == 1) *second = &fingers[i]; ++count; }
    return count;
}
static float apart(const Finger *a, const Finger *b) { return SDL_sqrtf((a->x - b->x) * (a->x - b->x) + (a->y - b->y) * (a->y - b->y)); }

static void menu_touched(float x, float y) {
    int step = 0;
    const int px = (int)x - (screen_w - canvas_w) / 2, py = (int)y - (screen_h - canvas_h) / 2;      /* the panel in the middle of the screen */
    if (px < 0 || py < 0 || px >= canvas_w || py >= canvas_h) { open_page(PAGE_NONE); return; }
    if (page == PAGE_KEYS) { open_page(PAGE_MENU); return; }
    const int found = row_at(px, py, &step);
    if (found >= 0) { row = found; act(found, step); }
}
static void finger_down(SDL_FingerID id, float x, float y) {
    if (page) { menu_touched(x, y); return; }
    const float dx = x - sign_x, dy = y - sign_y, near_ = sign_r * 1.5f;
    if (sign_shown() && dx * dx + dy * dy < near_ * near_) { open_page(PAGE_MENU); return; }
    for (int i = 0; i < FINGERS; ++i) {
        Finger *finger = &fingers[i], *a = NULL, *b = NULL;
        if (finger->used) continue;
        memset(finger, 0, sizeof *finger);
        finger->used = 1; finger->id = id; finger->x = finger->from_x = x; finger->y = finger->from_y = y; finger->since = SDL_GetTicks();
        finger_press(finger, button_near(x, y));
        finger->body = finger->control < 0 && x >= body_left && y >= body_top && x < body_left + console.width * body_scale && y < body_top + console.height * body_scale;
        if (see_through && finger->body) show_sign();
        if (on_body(&a, &b) == 2) { pinch_from = SDL_max(apart(a, b), 1); pinch_size = size; }
        return;
    }
}
static void finger_moved(SDL_FingerID id, float x, float y) {
    for (int i = 0; i < FINGERS; ++i) {
        Finger *finger = &fingers[i], *a = NULL, *b = NULL;
        if (!finger->used || finger->id != id || finger->leaving) continue;
        const float dx = x - finger->x, dy = y - finger->y;
        if (!finger->body) {                            /* a thumb slides from one button to the next */
            finger->x = x; finger->y = y;
            const int now = button_near(x, y);
            if (now != finger->control) { finger_release(finger); finger_press(finger, now); }
            return;
        }
        if (!see_through) return;
        const int count = on_body(&a, &b);
        const float still = 18 * unit_of();
        if (finger->since && SDL_fabsf(x - finger->from_x) < still && SDL_fabsf(y - finger->from_y) < still && count < 2) return;      /* not moving yet */
        finger->x = x; finger->y = y;
        if (finger->since) { finger->since = 0; if (count < 2) return; }        /* it moves: from here on, with no jump */
        if (count >= 2) { phone_resize((int)(pinch_size * apart(a, b) / SDL_max(pinch_from, 1) + 0.5f)); return; }
        const float w = console.width * body_scale, h = console.height * body_scale;
        middle_x = (int)SDL_clamp((body_left + dx + w / 2) * 1000 / screen_w + 0.5f, 0, 1000);
        middle_y = (int)SDL_clamp((body_top + dy + h / 2) * 1000 / screen_h + 0.5f, 0, 1000);
        show_sign();
        phone_layout();
        return;
    }
}
static void finger_lifted(SDL_FingerID id) {
    for (int i = 0; i < FINGERS; ++i) {
        Finger *finger = &fingers[i];
        if (!finger->used || finger->id != id || finger->leaving) continue;
        if (finger->control >= 0 && finger->frames < 2) { finger->leaving = 1; continue; }     /* a touch shorter than that: the game has not seen it yet */
        finger_release(finger);
        if (finger->body) phone_save();
        finger->used = finger->body = 0;
    }
}
static void phone_frame(void) { for (int i = 0; i < FINGERS; ++i) if (fingers[i].used && fingers[i].frames < 2) ++fingers[i].frames; }
/* Between the events: a finger that stays on the body opens the menu; the sign goes away. */
static void phone_turn(void) {
    Finger *a = NULL, *b = NULL;
    for (int i = 0; i < FINGERS; ++i) if (fingers[i].used && fingers[i].leaving && fingers[i].frames >= 2) { fingers[i].leaving = 0; finger_lifted(fingers[i].id); }
    if (see_through && !page && on_body(&a, &b) == 1 && a->since && SDL_TICKS_PASSED(SDL_GetTicks(), a->since + 600)) open_page(PAGE_MENU);
    if (sign_until && SDL_TICKS_PASSED(SDL_GetTicks(), sign_until)) { sign_until = 0; changed = 1; }
}

/* --- the screen ------------------------------------------------------------------------------------------------------------------- */

static void drop_pictures(void) {
    if (body_picture) SDL_DestroyTexture(body_picture);
    if (panel_picture) SDL_DestroyTexture(panel_picture);
    if (sign_picture) SDL_DestroyTexture(sign_picture);
    body_picture = panel_picture = sign_picture = NULL;
}
static void phone_measure(void) {
    int w = 0, h = 0;
    if (SDL_GetRendererOutputSize(drawer, &w, &h) || w < 1 || h < 1) return;
    if (w != screen_w || h != screen_h) { let_go(); screen_w = w; screen_h = h; changed = 1; }
    phone_layout();
}
/* 1: the event was the phone's own. Keys, controllers and the end go the way of the other computers. */
static int phone_event(const SDL_Event *event) {
    switch (event->type) {
    case SDL_FINGERDOWN: finger_down(event->tfinger.fingerId, event->tfinger.x * screen_w, event->tfinger.y * screen_h); return 1;
    case SDL_FINGERMOTION: finger_moved(event->tfinger.fingerId, event->tfinger.x * screen_w, event->tfinger.y * screen_h); return 1;
    case SDL_FINGERUP: finger_lifted(event->tfinger.fingerId); return 1;
    case SDL_MOUSEBUTTONDOWN: if (event->button.button == SDL_BUTTON_LEFT) finger_down(-1, (float)event->button.x, (float)event->button.y); else open_page(page ? PAGE_NONE : PAGE_MENU); return 1;
    case SDL_MOUSEBUTTONUP: if (event->button.button == SDL_BUTTON_LEFT) finger_lifted(-1); return 1;
    case SDL_MOUSEMOTION: if (event->motion.state & SDL_BUTTON_LMASK) finger_moved(-1, (float)event->motion.x, (float)event->motion.y); return 1;
    case SDL_MOUSEWHEEL: case SDL_DISPLAYEVENT: return 1;
    case SDL_APP_WILLENTERBACKGROUND: case SDL_APP_DIDENTERBACKGROUND: let_go(); return 1;      /* SDL holds the game and its sound until the app is back */
    case SDL_APP_DIDENTERFOREGROUND: phone_measure(); changed = 1; return 1;
    case SDL_RENDER_DEVICE_RESET: case SDL_RENDER_TARGETS_RESET: drop_pictures(); changed = 1; return 1;
    case SDL_WINDOWEVENT:
        if (event->window.event == SDL_WINDOWEVENT_FOCUS_LOST) let_go();
        phone_measure(); changed = 1;
        return 1;
    }
    return 0;
}
static void phone_prepare(void) {
    const char *clear = SDL_getenv("RR_ANDROID_CLEAR"), *at = SDL_getenv("RR_ANDROID_AT");
    see_through = clear && !strcmp(clear, "1");
    place_given = at && sscanf(at, "%d,%d,%d,%d", &given_place[0], &given_place[1], &given_place[2], &given_place[3]) == 4;
    SDL_SetHint(SDL_HINT_TOUCH_MOUSE_EVENTS, "0");      /* the fingers as fingers, several at once */
    SDL_SetHint(SDL_HINT_MOUSE_TOUCH_EVENTS, "0");
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "linear");
}
static SDL_Window *phone_window(void) {
    if (see_through) {
        SDL_SetHint(SDL_HINT_VIDEO_EGL_ALLOW_TRANSPARENCY, "1");        /* else SDL tells Android that nothing of it is clear */
        SDL_GL_SetAttribute(SDL_GL_ALPHA_SIZE, 8);
    }
#ifdef __ANDROID__
    SDL_Window *made = SDL_CreateWindow(GW_TITLE, 0, 0, 1080, 1920, SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE);
#else
    const char *wanted = SDL_getenv("GW_PHONE_SCREEN");
    int w = 1080, h = 2400;
    if (wanted) sscanf(wanted, "%dx%d", &w, &h);
    SDL_Window *made = SDL_CreateWindow(GW_TITLE, 0, 0, w, h, SDL_WINDOW_BORDERLESS | SDL_WINDOW_HIDDEN);
#endif
    if (!made || !(drawer = SDL_CreateRenderer(made, -1, 0))) return NULL;
#ifdef __ANDROID__
    SDL_RendererInfo how;
    int alpha = -1;
    SDL_GL_GetAttribute(SDL_GL_ALPHA_SIZE, &alpha);
    fprintf(stderr, "[gamewatch] %s, clear background: %s, alpha bits: %d\n", SDL_GetRendererInfo(drawer, &how) ? "?" : how.name, see_through ? "asked" : "no", alpha);
#endif
    size = 100;
    if (see_through) {
        size = SDL_clamp(settings_file[0] ? rr_ini_int(L"Phone", L"size", 60, settings_file) : 60, 20, 100);
        if (settings_file[0]) { middle_x = SDL_clamp(rr_ini_int(L"Phone", L"x", 500, settings_file), 0, 1000); middle_y = SDL_clamp(rr_ini_int(L"Phone", L"y", 500, settings_file), 0, 1000); }
    }
    phone_measure();
    if (see_through && place_given && screen_w && screen_h) {
        middle_x = SDL_clamp((given_place[0] + given_place[2]) * 500 / screen_w, 0, 1000); middle_y = SDL_clamp((given_place[1] + given_place[3]) * 500 / screen_h, 0, 1000);
        phone_layout();
    }
    if (see_through) show_sign();
    return made;
}
static SDL_Texture *picture_of(SDL_Texture *old, const uint32_t *pixels, int stride, int w, int h) {
    int had_w = 0, had_h = 0;
    if (old) SDL_QueryTexture(old, NULL, NULL, &had_w, &had_h);
    if (!old || had_w != w || had_h != h) {
        if (old) SDL_DestroyTexture(old);
        old = SDL_CreateTexture(drawer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, w, h);
        if (!old) return NULL;
        const SDL_BlendMode over = SDL_ComposeCustomBlendMode(SDL_BLENDFACTOR_ONE, SDL_BLENDFACTOR_ONE_MINUS_SRC_ALPHA, SDL_BLENDOPERATION_ADD,
                                                              SDL_BLENDFACTOR_ONE, SDL_BLENDFACTOR_ONE_MINUS_SRC_ALPHA, SDL_BLENDOPERATION_ADD);
        if (SDL_SetTextureBlendMode(old, over)) SDL_SetTextureBlendMode(old, SDL_BLENDMODE_BLEND);
    }
    SDL_UpdateTexture(old, NULL, pixels, stride * 4);
    return old;
}
/* Three lines in a ring, light and see-through, as the app's own sign. */
static SDL_Texture *make_sign(void) {
    enum { SIDE = 128 };
    static uint32_t dots[SIDE * SIDE];
    for (int y = 0; y < SIDE; ++y) for (int x = 0; x < SIDE; ++x) {
        const float dx = x + 0.5f - SIDE / 2, dy = y + 0.5f - SIDE / 2, far_ = SDL_sqrtf(dx * dx + dy * dy), ring = SDL_fabsf(far_ - 58);
        float light = SDL_clamp(3.5f - ring, 0, 1);
        for (int line = -1; line <= 1; ++line) { const float ly = SDL_fabsf(dy - line * 16), lx = SDL_max(SDL_fabsf(dx) - 24, 0); light = SDL_max(light, SDL_clamp(4.5f - SDL_sqrtf(lx * lx + ly * ly), 0, 1)); }
        const float dark = far_ < 61 ? 0.45f : 0, white = light * 0.75f, alpha = white + dark * (1 - white);
        const uint32_t w = (uint32_t)(white * 255 + 0.5f), a = (uint32_t)(alpha * 255 + 0.5f);
        dots[y * SIDE + x] = a << 24 | w << 16 | w << 8 | w;
    }
    return picture_of(NULL, dots, SIDE, SIDE, SIDE);
}
static int phone_show(void) {
    phone_layout();
    if (see_through) SDL_SetRenderDrawColor(drawer, 0, 0, 0, 0); else SDL_SetRenderDrawColor(drawer, 0x17, 0x18, 0x1A, 255);
    SDL_SetRenderDrawBlendMode(drawer, SDL_BLENDMODE_NONE);
    SDL_RenderClear(drawer);
    body_picture = picture_of(body_picture, console.pixels, console.stride, console.width, console.height);
    if (!body_picture) return 0;
    const SDL_FRect body = {body_left, body_top, console.width * body_scale, console.height * body_scale};
    SDL_RenderCopyF(drawer, body_picture, NULL, &body);
    if (sign_shown()) {
        if (!sign_picture) sign_picture = make_sign();
        const SDL_Rect sign = {sign_x - sign_r, sign_y - sign_r, 2 * sign_r, 2 * sign_r};
        if (sign_picture) SDL_RenderCopy(drawer, sign_picture, NULL, &sign);
    }
    if (page) {
        if (!compose_panel(SDL_max(1, SDL_min((screen_w - 24) / 256, (screen_h - 24) / 192)))) return 0;
        panel_picture = picture_of(panel_picture, canvas, canvas_w, canvas_w, canvas_h);
        const SDL_Rect panel = {(screen_w - canvas_w) / 2, (screen_h - canvas_h) / 2, canvas_w, canvas_h};
        if (panel_picture) SDL_RenderCopy(drawer, panel_picture, NULL, &panel);
    }
#ifndef __ANDROID__
    SDL_Surface *seen = gw_phone_shot ? SDL_CreateRGBSurfaceWithFormat(0, screen_w, screen_h, 32, SDL_PIXELFORMAT_ARGB8888) : NULL;
    if (seen && !SDL_RenderReadPixels(drawer, NULL, SDL_PIXELFORMAT_ARGB8888, seen->pixels, seen->pitch)) SDL_SaveBMP(seen, gw_phone_shot);
    if (seen) gw_phone_shot = NULL;
    SDL_FreeSurface(seen);
#endif
    SDL_RenderPresent(drawer);
    return 1;
}
static void phone_close(void) { drop_pictures(); if (drawer) SDL_DestroyRenderer(drawer); drawer = NULL; }
