/* D47: a pad's gyro and touchpad (native/hostkit/shell/rrhk_motion.inc) through the kit's real loop, included by checks.c.
 *
 * SDL 2.32's virtual pads have no gyro, no touchpad and no touchpad button, so the kit asks a pad's through rrhk_motion_device and this
 * file stands in for it (which pad has what, the gyro turned on and off with a count of the calls, the touchpad pressed); SDL's own
 * sensor and touchpad events are pushed for the virtual pads' ids, in the loop, as SDL gives them. What this proves: the integration
 * on the pad's clock, the rest taken off after half a second still, invert, the hold button, recentre, precision, the touchpad's
 * movement (none when a finger is put down) and its clicks, a touchpad button bound to the game, the gyro unused but left on at a menu, off with its row
 * off, and its pad unplugged and plugged back or changed in the middle of a game, two pads with a gyro each, the page's rows, the
 * pad's aim turned on and given back (a game whose gun is an option), the Bluetooth hint only on the player's word, and the mouse of a
 * mouse game (rrhk_motion_mouse, the « Pointer » page). It does not prove that SDL turns a real sensor on, nor the signs of a real
 * pad's axes or how it feels: that is a hand's.
 *   - "gyro": one gun (a GunCon), pad 1.
 *   - "gyro2": two guns, a pad each, then exchanged from a menu: their gyros stay on, asked nothing, and go off with the row. Then exchanged by
 *     the Gamepad row of player 1 (rrhk_pad_next), which closes a pad and opens it again: SDL turns its gyro off, the kit on again.
 *   - "optional": a gun that is an option: the gyro row turns the pad's aim on and gives Off back.
 *   - "bluetooth": a Sony pad still in Bluetooth's simple mode.
 *   - "pointer": a game with a mouse and no gun.
 *   - "pictures": the gun page's motion rows and the Pointer page, in French, saved as BMP files beside the executable. */

static bool motion_two, motion_optional, bluetooth, mouse_case, pictures, lone;   /* motion_case: checks.c */
static int enables[2], enabled_on[2], enables_before_menu;
static bool fake_simple, clicked[2];
static Uint64 pad_clock[2];
static int sx, sy, mouse_sum_x, mouse_sum_y;
static unsigned mouse_buttons_seen;
static int calibrations_logged, replugged;

static int pad_slot(SDL_GameController *p) { return p && p == pad[0] ? 0 : p && p == pad[1] ? 1 : -1; }
static bool fake_has_gyro(SDL_GameController *p) { return pad_slot(p) >= 0 && !fake_simple; }
static bool fake_has_touchpad(SDL_GameController *p) { return pad_slot(p) >= 0 && !fake_simple; }
static bool fake_simple_mode(SDL_GameController *p) { return pad_slot(p) >= 0 && fake_simple; }
static int fake_enable(SDL_GameController *p, bool on) {
    const int k = pad_slot(p);
    if (k < 0) return -1;
    ++enables[k]; enabled_on[k] = on;
    return 0;
}
static bool fake_gyro_on(SDL_GameController *p) { const int k = pad_slot(p); return k >= 0 && enabled_on[k] == 1; }
/* A pad closed for good has its gyro off, as in SDL (a pad opened again under the same number is a new one): the linker brings the kit's
 * calls here, and every handle on a pad of plug() is counted. */
#ifdef _MSC_VER
#define CLOSES_SEEN 0                /* that linker has no --wrap */
#else
#define CLOSES_SEEN 1
static SDL_GameController *opened[2];
static int handles[2], closed_for_good[2];
SDL_GameController *__real_SDL_GameControllerOpen(int index);
SDL_GameController *__wrap_SDL_GameControllerOpen(int index) {
    SDL_GameController *p = __real_SDL_GameControllerOpen(index);
    const int k = p ? (int)SDL_GameControllerGetVendor(p) - 0x2222 : -1;
    if (k < 0 || k > 1 || !motion_two) return p;
    if (handles[k] && opened[k] == p) { ++handles[k]; return p; }
    opened[k] = pad[k] = p; stick[k] = SDL_GameControllerGetJoystick(p); handles[k] = 1; enabled_on[k] = 0;
    return p;
}
void __real_SDL_GameControllerClose(SDL_GameController *p);
void __wrap_SDL_GameControllerClose(SDL_GameController *p) {
    for (int k = 0; k < 2; ++k) if (handles[k] && opened[k] == p && --handles[k] == 0) {
        ++closed_for_good[k]; enabled_on[k] = 0; opened[k] = pad[k] = NULL; stick[k] = NULL;
    }
    __real_SDL_GameControllerClose(p);
}
#endif
static bool fake_pressed(SDL_GameController *p) { const int k = pad_slot(p); return k >= 0 && clicked[k]; }
static bool fake_focused(void) { return true; }

static SDL_JoystickID pad_id(int k) { return stick[k] ? SDL_JoystickInstanceID(stick[k]) : -1; }
/* n readings of 4 ms on pad k (radians a second: pitch, yaw, roll), on the pad's own clock. */
static void gyro(int k, float pitch, float yaw, float roll, int n) {
    for (int i = 0; i < n; ++i) {
        SDL_Event e;
        SDL_zero(e);
        e.type = SDL_CONTROLLERSENSORUPDATE; e.csensor.which = pad_id(k); e.csensor.sensor = SDL_SENSOR_GYRO;
        e.csensor.data[0] = pitch; e.csensor.data[1] = yaw; e.csensor.data[2] = roll;
        pad_clock[k] += 4000; e.csensor.timestamp_us = pad_clock[k];
        CHECK(SDL_PushEvent(&e) == 1);
    }
}
static void finger(int k, int f, Uint32 type, float x, float y) {
    SDL_Event e;
    SDL_zero(e);
    e.type = type; e.ctouchpad.which = pad_id(k); e.ctouchpad.touchpad = 0; e.ctouchpad.finger = f;
    e.ctouchpad.x = x; e.ctouchpad.y = y; e.ctouchpad.pressure = type == SDL_CONTROLLERTOUCHPADUP ? 0.0f : 1.0f;
    CHECK(SDL_PushEvent(&e) == 1);
}
/* The rest of pad k (a small bias, as a real gyro has), long enough to be taken as the rest. */
#define BIAS_PITCH 0.010f
#define BIAS_YAW 0.020f
#define BIAS_ROLL 0.005f
static void rest(int k, int n) { gyro(k, BIAS_PITCH, BIAS_YAW, BIAS_ROLL, n); }
/* 5 degrees to the right (22 readings of 4 ms at 1 rad/s): at speed 5 a quarter of the picture's width, 64 of 256. */
static void turn_right(int k) { gyro(k, BIAS_PITCH, BIAS_YAW - 1.0f, BIAS_ROLL, 22); }
static void tilt_up(int k) { gyro(k, BIAS_PITCH + 0.5f, BIAS_YAW, BIAS_ROLL, 22); }       /* 2.5 degrees up: 32 pixels */

static int waited;
static int touch_half = -1;        /* case 15: the crosshair's move on the first frame after a swipe */
static void aim_tile_check(const RrhkPage *expected);   /* the Controls sub-page's tile of the gun or pointer page, below */
static bool wait_frames(int n) { if (++waited < n) return false; waited = 0; return true; }

/* Unplugged: the virtual pad k goes; plugged back: a new one, put in the kit's slot of player `player`. */
static void detach(int k) {
    const SDL_JoystickID id = pad_id(k);
    for (int i = 0; i < SDL_NumJoysticks(); ++i)
        if (SDL_JoystickIsVirtual(i) && SDL_JoystickGetDeviceInstanceID(i) == id) { SDL_JoystickDetachVirtual(i); break; }
    if (pad[k]) SDL_GameControllerClose(pad[k]);
    pad[k] = NULL; stick[k] = NULL;
}

static void gyro_script(void) {
    RrhkUi *ui = rrhk_ui();
    const RrhkPointer g = ui->gun[0];
    switch (step) {
    case 0: ui->pads[0] = pad[0]; ui->pads[1] = NULL; start_frame = frames; ++step; break;
    case 1:   /* the row off: the gyro is never turned on */
        if (!wait_frames(4)) break;
        CHECK(enables[0] == 0 && ui->gyro == 0 && ui->touchpad == 5);
        {   /* D49: a turn of the mouse's wheel arms a shot off the screen on a gun game, not at a menu; the next sample spends it (here,
             * the hidden window having no focus, it is dropped: a turn made outside the game is no shot) */
            SDL_Event wheel;
            SDL_zero(wheel); wheel.type = SDL_MOUSEWHEEL; wheel.wheel.y = -1;
            ui->menu = RRHK_MENU_QUIT; rrhk_pointer_event(&wheel); CHECK(rrhk_pointer_wheel_shot() == 0);
            ui->menu = 0; rrhk_pointer_event(&wheel); CHECK(rrhk_pointer_wheel_shot() == 6);
            SDL_PushEvent(&wheel);
        }
        ui->gyro = 5; ++step; break;
    case 2:
        if (!wait_frames(2)) break;
        CHECK(enables[0] == 1 && enabled_on[0] == 1);
        CHECK(rrhk_pointer_wheel_shot() == 0);                                   /* spent or dropped by the samples since */
        rest(0, 150); ++step; break;                                             /* 0.6 s still */
    case 3:
        if (!wait_frames(2)) break;
        sx = g.x; sy = g.y; rest(0, 100); ++step; break;
    case 4:   /* the rest is taken off: the bias moves nothing */
        if (!wait_frames(2)) break;
        CHECK(abs(g.x - sx) <= 1 && abs(g.y - sy) <= 1);
        sx = g.x; sy = g.y; turn_right(0); ++step; break;
    case 5:
        if (!wait_frames(2)) break;
        CHECK(g.x - sx >= 60 && g.x - sx <= 69); CHECK(abs(g.y - sy) <= 1);
        if (!mouse_case && !bluetooth) {        /* G11: the F1 page's words, pad 1 aiming gun 1 with its gyro on */
            RrhkSpecialNow now;
            rrhk_special_now(&now);
            CHECK(now.guns >= 1 && now.gun_aim[0] == RRHK_AIM_PAD && now.gun_gyro[0] && now.gun_touchpad[0]);
            CHECK(!now.wheel_game && !now.wheel_in_use && !now.pedals_in_use);
        }
        sx = g.x; sy = g.y; tilt_up(0); ++step; break;
    case 6:   /* tilted up: up the picture */
        if (!wait_frames(2)) break;
        CHECK(sy - g.y >= 29 && sy - g.y <= 35); CHECK(abs(g.x - sx) <= 1);
        sx = g.x; sy = g.y; ui->gyro_invert = 1; tilt_up(0); ++step; break;
    case 7:   /* inverted: down */
        if (!wait_frames(2)) break;
        CHECK(g.y - sy >= 29 && g.y - sy <= 35);
        ui->gyro_invert = 0; sx = g.x; button(0, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true); ++step; break;
    case 8: sx = g.x; gyro(0, BIAS_PITCH, BIAS_YAW + 1.0f, BIAS_ROLL, 22); ++step; break;    /* left, the precision button held */
    case 9:
        if (!wait_frames(2)) break;
        CHECK(sx - g.x >= 17 && sx - g.x <= 21);
        button(0, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false); ui->gyro_hold = SDL_CONTROLLER_BUTTON_RIGHTSHOULDER;
        sx = g.x; turn_right(0); ++step; break;
    case 10:  /* while held: not held, nothing */
        if (!wait_frames(2)) break;
        CHECK(g.x == sx);
        button(0, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, true); ++step; break;
    case 11: turn_right(0); ++step; break;
    case 12:
        if (!wait_frames(2)) break;
        CHECK(g.x - sx >= 60); CHECK(rrhk_gun_button(0, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER));
        button(0, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, false); ui->gyro_hold = -1;
        ui->gyro_recentre = SDL_CONTROLLER_BUTTON_RIGHTSTICK; button(0, SDL_CONTROLLER_BUTTON_RIGHTSTICK, true); ++step; break;
    case 13:  /* recentre */
        if (!wait_frames(2)) break;
        CHECK(g.x == W / 2 && g.y == H / 2);
        button(0, SDL_CONTROLLER_BUTTON_RIGHTSTICK, false); ui->gyro_recentre = -1;
        sx = g.x; sy = g.y; finger(0, 0, SDL_CONTROLLERTOUCHPADDOWN, 0.5f, 0.5f); ++step; break;
    case 14:  /* a finger put down moves nothing; slid a fifth of the pad: a quarter of the picture (TOUCH_PICTURE 1.25), over two frames */
        if (!wait_frames(2)) break;
        CHECK(g.x == sx && g.y == sy);
        finger(0, 0, SDL_CONTROLLERTOUCHPADMOTION, 0.7f, 0.5f); ++step; break;
    case 15:  /* the swipe came between two frames: half on the first, the rest on the next, never all at once (7 December 2026) */
        if (!wait_frames(2)) { touch_half = g.x - sx; break; }
        CHECK(touch_half >= 31 && touch_half <= 33);
        CHECK(g.x - sx >= 63 && g.x - sx <= 65); CHECK(g.y == sy);
        sx = g.x; finger(0, 0, SDL_CONTROLLERTOUCHPADUP, 0.7f, 0.5f); finger(0, 0, SDL_CONTROLLERTOUCHPADDOWN, 0.1f, 0.5f); ++step; break;
    case 16:  /* lifted and put down elsewhere: no jump; a click with one finger is the trigger */
        if (!wait_frames(2)) break;
        CHECK(g.x == sx);
        clicked[0] = true; ++step; break;
    case 17:
        if (!wait_frames(2)) break;
        CHECK(seen[0].fire && !seen[0].aux);
        clicked[0] = false; finger(0, 1, SDL_CONTROLLERTOUCHPADDOWN, 0.6f, 0.5f); ++step; break;
    case 18: clicked[0] = true; ++step; break;
    case 19:  /* with two fingers: the second button */
        if (!wait_frames(2)) break;
        CHECK(seen[0].aux && !seen[0].fire);
        clicked[0] = false; finger(0, 1, SDL_CONTROLLERTOUCHPADUP, 0.6f, 0.5f);
        ui->buttons[0][A_FIRE] = SDL_CONTROLLER_BUTTON_TOUCHPAD; ++step; break;
    case 20: clicked[0] = true; ++step; break;
    case 21:  /* the touchpad button is one of the game's controls: it stays that */
        if (!wait_frames(2)) break;
        CHECK(!seen[0].fire && !seen[0].aux);
        clicked[0] = false; ui->buttons[0][A_FIRE] = SDL_CONTROLLER_BUTTON_A; finger(0, 0, SDL_CONTROLLERTOUCHPADUP, 0.1f, 0.5f);
        sx = g.x; enables_before_menu = enables[0]; ui->menu = RRHK_MENU_QUIT; ++step; break;
    /* 22 and 23: a menu is up, no frame runs: motion_present goes on */
    case 24:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1); CHECK(g.x == sx);
        CHECK(enables[0] == enables_before_menu);      /* back from the menu: the pad is asked nothing */
        ui->gyro = 0; ++step; break;
    case 25:  /* its row off: off */
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 0);
        if (!mouse_case && !bluetooth) { RrhkSpecialNow now; rrhk_special_now(&now); CHECK(!now.gun_gyro[0]); }   /* G11: its row off */
        sx = g.x; turn_right(0); ++step; break;
    case 26:
        if (!wait_frames(2)) break;
        CHECK(g.x == sx);
        ui->gyro = 5; ui->pads[0] = NULL; detach(0); ++step; break;
    case 27:  /* unplugged, then plugged back: a new pad in the same place, its gyro on again, calibrated again */
        if (!wait_frames(3)) break;
        plug(0); replugged = enables[0]; ++step; break;
    case 28: ui->pads[0] = pad[0]; ui->pads[1] = NULL; ++step; break;
    case 29:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1 && enables[0] > replugged);
        rest(0, 150); ++step; break;
    case 30:
        if (!wait_frames(2)) break;
        sx = g.x; turn_right(0); ++step; break;
    case 31:
        if (!wait_frames(2)) break;
        CHECK(g.x - sx >= 60);
        plug(1); ++step; break;
    case 32: ui->pads[0] = pad[1]; ++step; break;                               /* another pad in the middle of the game */
    case 33:
        if (!wait_frames(2)) break;
        CHECK(enables[1] >= 1 && enabled_on[1] == 1);
        rest(1, 150); ++step; break;
    case 34:
        if (!wait_frames(2)) break;
        sx = g.x; turn_right(0); ++step; break;                                  /* the former pad turns nothing */
    case 35:
        if (!wait_frames(2)) break;
        CHECK(g.x == sx);
        gyro(1, BIAS_PITCH, BIAS_YAW + 1.0f, BIAS_ROLL, 22); ++step; break;
    case 36:
        if (!wait_frames(2)) break;
        CHECK(sx - g.x >= 60);
        sx = g.x; sy = g.y; gyro(1, BIAS_PITCH, BIAS_YAW, BIAS_ROLL - 1.0f, 22); ++step; break;      /* tilted to the right (roll) */
    case 37:  /* 7 December 2026: a tilt to a side moves across as far as a turn (SDL: a tilt to the right is a negative roll) */
        if (!wait_frames(2)) break;
        CHECK(g.x - sx >= 60 && g.x - sx <= 69); CHECK(abs(g.y - sy) <= 1);
        ++step; break;
    default: break;
    }
}

/* D49, two-gun games: one mouse remembered on gun 2 while gun 1 has no mouse and no name takes gun 1 (Arthur's Alien3); a device without a name
 * takes no gun by its click. The base file's [Mice] then says so. */
static void lone_script(void) {
    switch (step) {
    case 0:
        CHECK(rrhk_base_write_ready());
        rr_ini_set(L"Mice", L"gun1", L"", rrhk_base_file());
        rr_ini_set(L"Mice", L"gun2", L"Mouse L", rrhk_base_file());
        ++step; break;
    case 1: rrhk_mice_event(301, "Mouse L", 1, 0, 0, 0); ++step; break;     /* its first report, a motion */
    case 2: rrhk_mice_event(302, "", 0, 0, 1, 0); rrhk_mice_event(302, NULL, 0, 0, 0, 1); ++step; break;   /* a click without a name */
    case 3: ++step; break;
    default: break;
    }
}

/* Two guns, a pad each with its own gyro: each turns its own gun only. */
static void gyro2_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0: ui->pads[0] = pad[0]; ui->pads[1] = pad[1]; ui->gyro = 5; ++step; break;
    case 1:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1 && enabled_on[1] == 1);
        rest(0, 150); rest(1, 150); ++step; break;
    case 2:
        if (!wait_frames(2)) break;
        sx = ui->gun[0].x; sy = ui->gun[1].x; turn_right(1); ++step; break;
    case 3:
        if (!wait_frames(2)) break;
        CHECK(ui->gun[0].x == sx); CHECK(ui->gun[1].x - sy >= 60);
        sx = ui->gun[0].x; sy = ui->gun[1].x; turn_right(0); ++step; break;
    case 4:
        if (!wait_frames(2)) break;
        CHECK(ui->gun[0].x - sx >= 60); CHECK(ui->gun[1].x == sy);
        ui->menu = RRHK_MENU_CONTROLS; ++step; break;
    /* 5 and 6: a menu is up, no frame runs: motion_present goes on */
    case 7:   /* back in the game: neither pad was asked anything, each turns the other gun */
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1 && enabled_on[1] == 1 && enables[0] == 1 && enables[1] == 1);
        rest(0, 150); rest(1, 150); ++step; break;
    case 8:
        if (!wait_frames(2)) break;
        sx = ui->gun[0].x; sy = ui->gun[1].x; gyro(0, BIAS_PITCH, BIAS_YAW + 1.0f, BIAS_ROLL, 22); ++step; break;
    case 9:
        if (!wait_frames(2)) break;
        CHECK(ui->gun[0].x == sx); CHECK(sy - ui->gun[1].x >= 60);
        ui->menu = RRHK_MENU_CONTROLS; ++step; break;
    /* 10 to 12: a menu again */
#if CLOSES_SEEN
    case 13: ui->gyro = 5; ++step; break;
    case 14:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1 && enabled_on[1] == 1 && enables[0] == 3 && enables[1] == 3);
        for (int k = 0; k < 2; ++k) while (handles[k] > 1) SDL_GameControllerClose(pad[k]);      /* the kit's handle only */
        ui->menu = RRHK_MENU_CONTROLS; ++step; break;
    /* 15 and 16: the Gamepad row of player 1 takes player 2's pad */
    case 17:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1 && enabled_on[1] == 1 && enables[0] == 4 && enables[1] == 3);   /* the pad opened again is asked, the other not */
        rest(0, 150); rest(1, 150); ++step; break;
    case 18:
        if (!wait_frames(2)) break;
        sx = ui->gun[0].x; sy = ui->gun[1].x; turn_right(0); ++step; break;
    case 19:
        if (!wait_frames(2)) break;
        CHECK(ui->gun[0].x == sx); CHECK(ui->gun[1].x - sy >= 60);
        rrhk_pad_automatic(0); ++step; break;
#endif
    default: break;
    }
}

/* The gun page's rows, by its keys: Up from the first row reaches the last ones (the motion rows). */
static void page_to_last(int up) { RrhkUi *ui = rrhk_ui(); ui->menu = RRHK_MENU_PAGE; rrhk_page_at = 0; ui->row = 0; for (int i = 0; i < up; ++i) rrhk_pointer_page.key(ui, SDL_SCANCODE_UP); }

/* A gun that is an option (pad aim Off): the Gyro row turns the pad's aim on at its usual speed, and gives Off back. */
static void optional_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0: ui->pads[0] = pad[0]; ++step; break;
    case 1:
        if (!wait_frames(2)) break;
        CHECK(ui->pointer_speed == 0);
        page_to_last(2);                                                          /* the touchpad's row, then the gyro's */
        rrhk_pointer_page.key(ui, SDL_SCANCODE_RETURN);
        CHECK(ui->gyro == 1 && ui->pointer_speed == 5 && ui->gyro_speed_before == 0);
        ui->menu = 0; ++step; break;
    case 2:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1);
        page_to_last(5);                                                          /* touchpad, recentre, vertical, while, gyro */
        rrhk_pointer_page.key(ui, SDL_SCANCODE_MINUS);
        CHECK(ui->gyro == 0 && ui->pointer_speed == 0 && ui->gyro_speed_before == -1);
        ui->menu = 0; ++step; break;
    case 3:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 0);
        ++step; break;
    default: break;
    }
}

/* A Sony pad still in Bluetooth's simple mode: both rows show, the touchpad Off; the player's Enter asks for the full mode (SDL's
 * hint), the pad then shows both; with both rows off the hint goes. */
static void bluetooth_script(void) {
    RrhkUi *ui = rrhk_ui();
    const char *hint;
    switch (step) {
    case 0: ui->pads[0] = pad[0]; fake_simple = true; ++step; break;
    case 1:
        if (!wait_frames(2)) break;
        CHECK(!SDL_GetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE) && ui->full_mode == 0);
        page_to_last(1);                                                          /* the touchpad's row, shown Off */
        rrhk_pointer_page.key(ui, SDL_SCANCODE_RETURN);                           /* the player's word: the full mode, no other change */
        CHECK(ui->full_mode == 1 && ui->touchpad == 5);
        ui->menu = 0; ++step; break;
    case 2:
        if (!wait_frames(2)) break;
        hint = SDL_GetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE);
        CHECK(hint && !strcmp(hint, "1"));
        hint = SDL_GetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5_RUMBLE);
        CHECK(hint && !strcmp(hint, "1"));
        fake_simple = false;                                                      /* the pad now shows its gyro and touchpad */
        page_to_last(1);
        for (int i = 0; i < 5; ++i) rrhk_pointer_page.key(ui, SDL_SCANCODE_MINUS);
        CHECK(ui->touchpad == 0 && ui->full_mode == 0);
        ui->menu = 0; ++step; break;
    case 3:
        if (!wait_frames(2)) break;
        CHECK(!SDL_GetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE) && !SDL_GetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5_RUMBLE));
        ++step; break;
    default: break;
    }
}

/* A game with a mouse and no gun: the « Pointer » page is offered, and rrhk_motion_mouse gives counts and the touchpad's buttons. */
static bool fake_session_mouse(RrhkPointer *mouse) { (void)mouse; return false; }
static void mouse_script(void) {
    RrhkUi *ui = rrhk_ui();
    int dx, dy;
    unsigned buttons;
    if (rrhk_motion_mouse(0, &dx, &dy, &buttons)) { mouse_sum_x += dx; mouse_sum_y += dy; mouse_buttons_seen |= buttons; }
    switch (step) {
    case 0: ui->pads[0] = pad[0]; ++step; break;
    case 1:
        if (!wait_frames(2)) break;
        CHECK(rrhk_machine_page(0) == &rrhk_motion_page && !rrhk_machine_page(1));
        aim_tile_check(&rrhk_motion_page);                                       /* its tile on the Controls sub-page */
        ui->menu = RRHK_MENU_PAGE; ui->row = 0;
        rrhk_motion_page.key(ui, SDL_SCANCODE_RETURN);                            /* the Gyro row: 1 */
        CHECK(ui->gyro == 1);
        ui->gyro = 5; ui->menu = 0; ++step; break;
    case 2:
        if (!wait_frames(2)) break;
        CHECK(enabled_on[0] == 1);
        rest(0, 150); ++step; break;
    case 3: if (!wait_frames(2)) break; mouse_sum_x = mouse_sum_y = 0; turn_right(0); ++step; break;
    case 4:   /* 5 degrees: 50 counts at speed 5 */
        if (!wait_frames(2)) break;
        CHECK(mouse_sum_x >= 47 && mouse_sum_x <= 53); CHECK(abs(mouse_sum_y) <= 1);
        mouse_sum_x = 0; finger(0, 0, SDL_CONTROLLERTOUCHPADDOWN, 0.2f, 0.5f); finger(0, 0, SDL_CONTROLLERTOUCHPADMOTION, 0.45f, 0.5f); ++step; break;
    case 5:   /* a quarter of the touchpad: 80 counts */
        if (!wait_frames(2)) break;
        CHECK(mouse_sum_x >= 79 && mouse_sum_x <= 81);
        clicked[0] = true; ++step; break;
    case 6:
        if (!wait_frames(2)) break;
        CHECK(mouse_buttons_seen == 1);
        clicked[0] = false; finger(0, 1, SDL_CONTROLLERTOUCHPADDOWN, 0.6f, 0.5f); ++step; break;
    case 7: clicked[0] = true; ++step; break;
    case 8:
        if (!wait_frames(2)) break;
        CHECK(mouse_buttons_seen == 3);
        clicked[0] = false; enables_before_menu = enables[0]; ui->menu = RRHK_MENU_QUIT; ++step; break;
    /* 9: a menu is up, no frame runs: motion_present goes on */
    default: break;
    }
}

/* While a menu is up no frame runs: the steps of a menu go on here, before each picture is shown. A menu leaves the gyro on
 * (turning it on again asks the pad for its calibration), and what it turns meanwhile is not the gun's (nor the mouse's). */
static void motion_present(void) {
    RrhkUi *ui = rrhk_ui();
    int dx, dy;
    unsigned buttons;
    if (!ui->menu) return;
    if (mouse_case && step == 9) {
        if (!wait_frames(2)) return;
        CHECK(enabled_on[0] == 1 && enables[0] == enables_before_menu && !rrhk_motion_mouse(0, &dx, &dy, &buttons));
        ui->menu = 0; ++step;
    } else if (motion_two && (step == 5 || step == 10)) {       /* the Gamepad row gives each player the other's pad */
        SDL_GameController *first = ui->pads[0];
        ui->pads[0] = ui->pads[1]; ui->pads[1] = first; ++step;
    } else if (motion_two && step == 6) {
        if (!wait_frames(2)) return;
        ui->menu = 0; ++step;
    } else if (motion_two && step == 11) {      /* the row turned off in the same menu: both go off, whoever has them now */
        if (!wait_frames(2)) return;
        CHECK(enabled_on[0] == 1 && enabled_on[1] == 1);
        ui->gyro = 0; ++step;
    } else if (motion_two && step == 12) {
        if (!wait_frames(2)) return;
        CHECK(enabled_on[0] == 0 && enabled_on[1] == 0 && enables[0] == 2 && enables[1] == 2);
        ui->menu = 0; ++step;
#if CLOSES_SEEN
    } else if (motion_two && step == 15) {
        const SDL_JoystickID wanted = pad_id(1);
        for (int i = 0; i < 3 && (!ui->pads[0] || SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(ui->pads[0])) != wanted); ++i) rrhk_pad_next(0);
        CHECK(pad[0] && pad[1] && ui->pads[0] == pad[1] && ui->pads[1] == pad[0]);
        CHECK(closed_for_good[0] == 1 && closed_for_good[1] == 0 && enabled_on[0] == 0 && enabled_on[1] == 1);
        ++step;
    } else if (motion_two && step == 16) {
        if (!wait_frames(2)) return;
        ui->menu = 0; ++step;
#endif
    } else if (!mouse_case && !motion_two && !motion_optional && !bluetooth && step == 22) {
        if (!wait_frames(2)) return;
        CHECK(enabled_on[0] == 1 && enables[0] == enables_before_menu);
        turn_right(0); ++step;
    } else if (!mouse_case && !motion_two && !motion_optional && !bluetooth && step == 23) {
        if (!wait_frames(2)) return;
        ui->menu = 0; ++step;
    }
}

/* The F2 Controls sub-page's tile of the gun or pointer page (Arthur, 4 December 2026): after the players' four tiles, it opens that page,
 * and Esc comes back to it. The hub is driven here by its own functions, between two frames. */
static void aim_tile_check(const RrhkPage *expected) {
    RrhkUi *ui = rrhk_ui();
    ui->menu = RRHK_MENU_HUB;
    rrhk_hub_key(SDL_SCANCODE_RETURN);                                  /* Controls */
    CHECK(rrhk_hub_in_controls() && rrhk_hub_selected() == 0);
    rrhk_hub_key(SDL_SCANCODE_LEFT);                                    /* from the first tile: the last one */
    CHECK(rrhk_hub_selected() == 4);
    rrhk_hub_key(SDL_SCANCODE_RETURN);
    CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_machine_page(rrhk_page_at) == expected);
    rrhk_close_menu();                                                  /* Esc: back on the Controls tiles, the same one */
    CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_in_controls() && rrhk_hub_selected() == 4);
    rrhk_close_menu(); rrhk_close_menu();                               /* the main page, then the game */
    CHECK(ui->menu == 0 && !rrhk_hub_in_controls());
}

/* The pictures for the review, in French: the Controls tiles of a gun game, its gun page's motion rows, then the Controls tiles of a
 * mouse game and its Pointer page. */
static void save_picture(SDL_Renderer *renderer, const char *name) {
    int w, h;
    SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *shot = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    if (shot && SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, shot->pixels, shot->pitch) == 0) CHECK(SDL_SaveBMP(shot, name) == 0);
    else CHECK(!"read the picture");
    SDL_FreeSurface(shot);
}
/* A key pressed and let go through SDL's queue, so the kit's own event path reads it (the ring's turns). */
static void push_key(SDL_Scancode code) {
    SDL_Event e;
    SDL_zero(e);
    e.type = SDL_KEYDOWN; e.key.state = SDL_PRESSED; e.key.keysym.scancode = code;
    CHECK(SDL_PushEvent(&e) == 1);
    e.type = SDL_KEYUP; e.key.state = SDL_RELEASED;
    CHECK(SDL_PushEvent(&e) == 1);
}
/* A graphics page for the pictures: the ring reaches it from the gun page (4 December 2026). */
static const char *const picture_dither[] = {"Off", "On"};
static const RrhkGfxOption picture_options[] = {{"Dithering", L"dither", picture_dither, 2, 0}};
static void picture_gfx_apply(int option, int value) { (void)option; (void)value; }
static void pictures_tick(SDL_Renderer *renderer) {
    RrhkUi *ui = rrhk_ui();
    if (!pictures) return;
    switch (step) {
    case 0:
        ui->pads[0] = pad[0]; rr_language_set(1); ui->language = 1;
        ui->gyro = 5; ui->gyro_hold = SDL_CONTROLLER_BUTTON_RIGHTSHOULDER; ui->gyro_recentre = SDL_CONTROLLER_BUTTON_RIGHTSTICK;
        aim_tile_check(&rrhk_pointer_page);
        machine.wheel = RRHK_WHEEL_GAME;                                /* the wheel's tile too: the line of four wraps */
        machine.gfx_options = picture_options; machine.gfx_option_count = 1; machine.gfx_apply = picture_gfx_apply;
        ui->menu = RRHK_MENU_HUB;                                       /* the main page, Controls selected */
        ++step; break;
    case 2:
        save_picture(renderer, "hub-main-fr.bmp");
        rrhk_hub_key(SDL_SCANCODE_RETURN); rrhk_hub_key(SDL_SCANCODE_LEFT);   /* the gun's tile selected */
        CHECK(rrhk_hub_selected() == 5);
        ++step; break;
    case 4:
        save_picture(renderer, "hub-gun-fr.bmp");
        rrhk_hub_key(SDL_SCANCODE_RETURN);                              /* the gun page */
        CHECK(ui->menu == RRHK_MENU_PAGE);
        push_key(SDL_SCANCODE_RIGHT);                                   /* the ring's next page: the options (D57: the graphics rows in them) */
        ++step; break;
    case 6: CHECK(ui->menu == RRHK_MENU_OPTIONS); save_picture(renderer, "ring-options-fr.bmp"); push_key(SDL_SCANCODE_RIGHT); ++step; break;
    case 8: save_picture(renderer, "ring-again-fr.bmp"); page_to_last(1); ++step; break;   /* the last row: every motion row in view */
    case 10:
        save_picture(renderer, "gun-page-fr.bmp");
        /* a mouse game: its Pointer page has the tile instead */
        machine.pointer = RRHK_POINTER_NONE; machine.page = NULL; machine.session_mouse = fake_session_mouse;
        ui->menu = RRHK_MENU_HUB;                                       /* still on the Controls tiles, the last one selected */
        CHECK(rrhk_hub_in_controls() && rrhk_hub_selected() == 5);
        ++step; break;
    case 12: save_picture(renderer, "hub-mouse-fr.bmp"); ui->menu = RRHK_MENU_PAGE; rrhk_page_at = 0; ui->row = 0; ++step; break;
    case 14: save_picture(renderer, "pointer-page-fr.bmp"); rrhk_close_menu(); rrhk_close_menu(); rrhk_close_menu(); ++step; break;
    case 1: case 3: case 5: case 7: case 9: case 11: case 13: ++step; break;   /* a frame drawn first */
    default: ui->menu = 0; break;
    }
}
