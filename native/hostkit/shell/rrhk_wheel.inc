/* Wheels and pedals (Arthur's go of 2 December 2026, docs/HOST_KIT.md D40), included by rrhk_input.c: any wheel SDL sees as a
 * joystick, and a gamepad's triggers as pedals, learned by moving them on the « Wheel and pedals » page of F2 (no list of models,
 * no degrees: the PC does not know them). Nothing here runs for a player whose device has no set-up.
 *
 * What is learned is three axes: the wheel, the accelerator and the brake. Each is (device, axis, rest, end): the value is
 * (now - rest) / (end - rest), so one formula covers a pedal resting at either end, an inverted one, two pedals sharing one axis
 * (the same rest, opposite ends) and pedals plugged beside the wheel (each axis names its device). The wheel's end is where the
 * player stopped turning: the full lock they want. The set-up belongs to the device and to this PC: [Wheel.<device>] in the base
 * file. A wheel SDL has no gamepad mapping for gets a plain one of its buttons and hat, so that it joins the players' list
 * (the Gamepad row) and F2 binds its buttons as a pad's; that mapping is only added for a device that was set up.
 *
 * Where it goes: the left stick's X of a machine that reads sticks, left and right on a digital pad (pulses, or a threshold); the
 * pedals are the analogue words 2 and 3 of a machine with pedals (RrhkMachine.pedals), the right stick when the player chose it,
 * else two buttons of the game. All of it is made on this PC before the pad word and the sticks: a session carries the result. */

#define WHEEL_TRAVEL 4000            /* learning: the least movement of the wheel's axis (a lock of 55 degrees on a 900-degree wheel) */
#define PEDAL_TRAVEL 12000           /* and of a pedal's */
#define PEDAL_EDGE 3                 /* percent at each end of a pedal's travel that count as released and as pressed */
#define PEDAL_BUTTON 9830            /* a pedal as a button: pressed past 30 %, released under half of that */
#define STEER_FULL 80                /* pulses: percent of the lock from which the direction is simply held */
#define STEER_SLOT 2                 /* pulses: frames a pulse or a gap lasts at least */
#define STEER_THRESHOLD 3276         /* threshold: the direction is held past 10 % of the lock, released under 7 % */
#define STEER_RELEASE 2293
#define WHEEL_WAIT_MS 300            /* learning: a button pressed sooner is the one that ended the step before */

enum { WHEEL_STEER, WHEEL_ACCELERATOR, WHEEL_BRAKE, WHEEL_ROLES };
typedef struct {
    bool set;
    char guid[GUID_SIZE];            /* the device, its GUID without the CRC of its name */
    int axis, rest, end;
    /* while it plays */
    SDL_Joystick *stick;
    bool seen, moved;                /* a pedal is released until its axis has moved once: SDL may not know its real rest before */
    int first;
} WheelAxis;
typedef struct {
    char guid[GUID_SIZE];            /* the device the player holds; "" none */
    bool on;                         /* it was set up */
    WheelAxis role[WHEEL_ROLES];
    int sensitivity, dead, threshold, right_stick;       /* percent, percent, 0 pulses 1 threshold, 0 buttons 1 right stick */
    /* the digital steering of the frame: the same answer however often the word is sampled in it */
    uint64_t frame;
    int direction, rest, slot;
    bool held, sampled, down[2];
} Wheel;
static Wheel wheels[RRHK_MAX_PLAYERS];
static int wheel_action[2] = {-1, -1};          /* the game's buttons the two pedals press: rows of RrhkMachine.actions, -1 none */
static SDL_Joystick *wheel_beside[4];           /* devices the axes need and no player holds (pedals plugged apart) */

static const wchar_t *const wheel_role_key[WHEEL_ROLES] = {L"steer", L"accelerator", L"brake"};

/* A device's GUID without the CRC of its name: Windows renames devices, the axes stay. Another driver of SDL's numbers the axes
 * its own way and stays another device (same_model would not do here). */
static void wheel_guid(SDL_JoystickGUID guid, char out[GUID_SIZE]) {
    guid.data[2] = guid.data[3] = 0;
    SDL_JoystickGetGUIDString(guid, out, GUID_SIZE);
}
static void wheel_section(wchar_t out[64], const char *guid) {
    wchar_t wide[GUID_SIZE];
    if (!rr_from_utf8(guid, wide, GUID_SIZE)) wide[0] = 0;
    swprintf(out, 64, L"Wheel.%ls", wide);
}
static bool wheel_known(const char *guid) {
    wchar_t sec[64];
    if (!guid[0] || !base_read[0]) return false;
    wheel_section(sec, guid);
    return rr_ini_int(sec, L"on", 0, base_read) == 1;
}

static bool wheel_load(Wheel *w, const char *guid) {
    wchar_t sec[64], wide[120];
    char text[160];
    memset(w, 0, sizeof *w);
    snprintf(w->guid, sizeof w->guid, "%s", guid);
    w->sensitivity = 100; w->dead = 2;
    if (!wheel_known(guid)) return false;
    wheel_section(sec, guid);
    for (int r = 0; r < WHEEL_ROLES; ++r) {
        WheelAxis *a = &w->role[r];
        rr_ini_get(sec, wheel_role_key[r], L"", wide, 120, base_read);
        a->set = rr_to_utf8(wide, text, sizeof text) && sscanf(text, "%39s %d %d %d", a->guid, &a->axis, &a->rest, &a->end) == 4 &&
                 strlen(a->guid) == 32 && a->axis >= 0 && a->axis < 256 && a->rest != a->end &&
                 a->rest >= -32768 && a->rest <= 32767 && a->end >= -32768 && a->end <= 32767;
        if (!a->set) memset(a, 0, sizeof *a);
        w->on = w->on || a->set;
    }
    const int sensitivity = rr_ini_int(sec, L"sensitivity", 100, base_read), dead = rr_ini_int(sec, L"deadzone", 2, base_read);
    w->sensitivity = sensitivity >= 50 && sensitivity <= 200 ? sensitivity : 100;
    w->dead = dead >= 0 && dead <= 20 ? dead : 2;
    w->threshold = rr_ini_int(sec, L"threshold", 0, base_read) == 1;
    w->right_stick = rr_ini_int(sec, L"right_stick", 0, base_read) == 1;
    return w->on;
}
static void wheel_store(const Wheel *w) {
    wchar_t sec[64], wide[120];
    char text[160];
    if (!rrhk_base_write_ready()) { snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable")); return; }
    wheel_section(sec, w->guid);
    bool ok = true;
    for (int r = 0; r < WHEEL_ROLES; ++r) {
        const WheelAxis *a = &w->role[r];
        if (a->set) snprintf(text, sizeof text, "%s %d %d %d", a->guid, a->axis, a->rest, a->end); else text[0] = 0;
        ok = rr_from_utf8(text, wide, 120) && rr_ini_set(sec, wheel_role_key[r], wide, base_file) && ok;
    }
    const struct { const wchar_t *key; int value; } numbers[] = {{L"sensitivity", w->sensitivity}, {L"deadzone", w->dead},
        {L"threshold", w->threshold}, {L"right_stick", w->right_stick}, {L"on", w->on ? 1 : 0}};
    for (int i = 0; i < (int)(sizeof numbers / sizeof numbers[0]); ++i) {
        swprintf(wide, 120, L"%d", numbers[i].value);
        ok = rr_ini_set(sec, numbers[i].key, wide, base_file) && ok;
    }
    if (!ok) snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

/* ---- a device without a gamepad mapping: its buttons in their order, its hat as the d-pad (no axis: those are learned) ----
 * Never Select, Start, L3, R3 or Guide: the Quit, Restart and Options combinations hold them, and which button of a wheel they would be is
 * chance (a paddle held in a bend would restart the game). Twelve buttons are left, which F2 binds to anything. */
static bool wheel_map(int index) {
    static const char *const names[] = {"a", "b", "x", "y", "leftshoulder", "rightshoulder", "paddle1", "paddle2", "paddle3", "paddle4",
                                        "touchpad", "misc1"};
    if (SDL_IsGameController(index)) return true;
    SDL_Joystick *stick = SDL_JoystickOpen(index);
    if (!stick) return false;
    char guid[GUID_SIZE], name[64], text[640];
    SDL_JoystickGetGUIDString(SDL_JoystickGetGUID(stick), guid, sizeof guid);
    plain_name(SDL_JoystickName(stick), name, sizeof name);
    for (char *c = name; *c; ++c) if (*c == ',') *c = ' ';
    int at = snprintf(text, sizeof text, "%s,%s,", guid, name[0] ? name : "Wheel");
    const int buttons = SDL_JoystickNumButtons(stick);
    for (int b = 0; b < buttons && b < (int)(sizeof names / sizeof names[0]); ++b)
        at += snprintf(text + at, sizeof text - (size_t)at, "%s:b%d,", names[b], b);
    if (SDL_JoystickNumHats(stick) > 0)
        snprintf(text + at, sizeof text - (size_t)at, "dpup:h0.1,dpright:h0.2,dpdown:h0.4,dpleft:h0.8,");
    SDL_JoystickClose(stick);
    return SDL_GameControllerAddMapping(text) >= 0 && SDL_IsGameController(index);
}
/* Before the pads are dealt: the wheels set up before are pads too. */
static void wheel_map_known(void) {
    char guid[GUID_SIZE];
    for (int i = 0; i < SDL_NumJoysticks(); ++i) if (!SDL_IsGameController(i)) {
        wheel_guid(SDL_JoystickGetDeviceGUID(i), guid);
        if (wheel_known(guid)) wheel_map(i);
    }
}
/* A joystick that just appeared is a wheel set up before, or pedals of their own that a set-up in use reads: the pads are dealt again (SDL
 * says nothing of an unmapped one). */
bool rrhk_wheel_plugged(int index) {
    char guid[GUID_SIZE];
    if (index < 0 || index >= SDL_NumJoysticks() || SDL_IsGameController(index)) return false;
    wheel_guid(SDL_JoystickGetDeviceGUID(index), guid);
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) for (int r = 0; r < WHEEL_ROLES; ++r)
        if (wheels[p].on && wheels[p].role[r].set && !strcmp(wheels[p].role[r].guid, guid)) return true;
    return wheel_known(guid);
}

static void wheel_close(void) {
    for (int i = 0; i < (int)(sizeof wheel_beside / sizeof wheel_beside[0]); ++i) if (wheel_beside[i]) {
        SDL_JoystickClose(wheel_beside[i]);
        wheel_beside[i] = NULL;
    }
    memset(wheels, 0, sizeof wheels);
}
/* After the pads were dealt: each player's set-up, by the device they hold now, and the devices its axes are read from. */
static void wheel_follow(void) {
    const RrhkMachine *m = rrhk.machine;
    for (int i = 0; i < (int)(sizeof wheel_beside / sizeof wheel_beside[0]); ++i) if (wheel_beside[i]) {
        SDL_JoystickClose(wheel_beside[i]);
        wheel_beside[i] = NULL;
    }
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) {
        Wheel *w = &wheels[p];
        char guid[GUID_SIZE] = "";
        SDL_Joystick *own = p < m->table_players && rrhk.pads[p] ? SDL_GameControllerGetJoystick(rrhk.pads[p]) : NULL;
        if (own) wheel_guid(SDL_JoystickGetGUID(own), guid);
        if (strcmp(guid, w->guid)) wheel_load(w, guid);
        if (!w->on) continue;
        for (int r = 0; r < WHEEL_ROLES; ++r) {
            WheelAxis *a = &w->role[r];
            SDL_Joystick *before = a->stick;
            a->stick = NULL;
            if (!a->set) continue;
            if (!strcmp(a->guid, guid)) a->stick = own;
            for (int i = 0; i < SDL_NumJoysticks() && !a->stick; ++i) {
                char other[GUID_SIZE];
                wheel_guid(SDL_JoystickGetDeviceGUID(i), other);
                if (strcmp(other, a->guid)) continue;
                for (int k = 0; k < (int)(sizeof wheel_beside / sizeof wheel_beside[0]) && !a->stick; ++k) {
                    if (!wheel_beside[k]) wheel_beside[k] = SDL_JoystickOpen(i);
                    if (wheel_beside[k] && SDL_JoystickInstanceID(wheel_beside[k]) == SDL_JoystickGetDeviceInstanceID(i)) a->stick = wheel_beside[k];
                }
            }
            if (a->stick && a->axis >= SDL_JoystickNumAxes(a->stick)) a->stick = NULL;      /* a damaged file: no such axis */
            if (a->stick != before || a->stick != own) a->seen = a->moved = false;          /* one beside was just opened again */
        }
    }
}

/* ---- the values ---- */
static bool wheel_live(int p, int role) {
    return p >= 0 && p < RRHK_MAX_PLAYERS && wheels[p].on && wheels[p].role[role].set && wheels[p].role[role].stick &&
           SDL_JoystickGetAttached(wheels[p].role[role].stick);
}
/* The wheel, -32767 (full left) to 32767 (full right) of the lock the player chose. */
static int wheel_steer(int p) {
    if (!wheel_live(p, WHEEL_STEER)) return 0;
    const Wheel *w = &wheels[p];
    const WheelAxis *a = &w->role[WHEEL_STEER];
    int64_t value = (int64_t)(SDL_JoystickGetAxis(a->stick, a->axis) - a->rest) * 32767 / (a->end - a->rest);
    const int sign = value < 0 ? -1 : 1;
    value = value * sign * w->sensitivity / 100;
    const int dead = 32767 * w->dead / 100;
    if (value <= dead) return 0;
    value = (value - dead) * 32767 / (32767 - dead);
    return sign * (int)(value > 32767 ? 32767 : value);
}
/* A pedal, 0 released to 32767 pressed. */
static int wheel_pedal(int p, int role) {
    if (!wheel_live(p, role)) return 0;
    WheelAxis *a = &wheels[p].role[role];
    const int now = SDL_JoystickGetAxis(a->stick, a->axis);
    if (!a->seen) { a->seen = true; a->first = now; }
    if (!a->moved && SDL_abs(now - a->first) < 1500) return 0;
    a->moved = true;
    const int64_t share = (int64_t)(now - a->rest) * 32767 / (a->end - a->rest);
    const int edge = 32767 * PEDAL_EDGE / 100;
    if (share <= edge) return 0;
    const int64_t value = (share - edge) * 32767 / (32767 - 2 * edge);
    return (int)(value > 32767 ? 32767 : value);
}
/* G11: player's wheel and pedals set up and plugged now (a pad's triggers learned as pedals count as pedals). */
void rrhk_wheel_now(int player, bool *wheel, bool *pedals) {
    *wheel = wheel_live(player, WHEEL_STEER);
    *pedals = wheel_live(player, WHEEL_ACCELERATOR) || wheel_live(player, WHEEL_BRAKE);
}
/* A pad's trigger that this player uses as a pedal: 0 right, 1 left. */
static bool wheel_trigger(int p, int side) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS || !wheels[p].on || !rrhk.pads[p]) return false;
    const SDL_GameControllerButtonBind bind = SDL_GameControllerGetBindForAxis(rrhk.pads[p],
        side ? SDL_CONTROLLER_AXIS_TRIGGERLEFT : SDL_CONTROLLER_AXIS_TRIGGERRIGHT);
    if (bind.bindType != SDL_CONTROLLER_BINDTYPE_AXIS) return false;
    for (int r = WHEEL_ACCELERATOR; r <= WHEEL_BRAKE; ++r)
        if (wheel_live(p, r) && wheels[p].role[r].stick == SDL_GameControllerGetJoystick(rrhk.pads[p]) &&
            wheels[p].role[r].axis == bind.value.axis) return true;
    return false;
}
/* A learned pedal (`role`) that is one of the pad's own triggers. */
static bool role_on_pad_trigger(int p, int role) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS || !rrhk.pads[p] || !wheel_live(p, role)) return false;
    for (int side = 0; side < 2; ++side) {
        const SDL_GameControllerButtonBind bind = SDL_GameControllerGetBindForAxis(rrhk.pads[p],
            side ? SDL_CONTROLLER_AXIS_TRIGGERLEFT : SDL_CONTROLLER_AXIS_TRIGGERRIGHT);
        if (bind.bindType == SDL_CONTROLLER_BINDTYPE_AXIS && wheels[p].role[role].stick == SDL_GameControllerGetJoystick(rrhk.pads[p]) &&
            wheels[p].role[role].axis == bind.value.axis) return true;
    }
    return false;
}
/* A pedal's value now: a pad trigger still pulled from « Fit the picture » is no pedal until let go (third review of 15 December 2026, 1),
 * each pedal on its own (a learned trigger brake leaves a real wheel's accelerator alone). */
static int pedal_now(int p, int role) {
    return rrhk_fit_kept(p) && role_on_pad_trigger(p, role) ? 0 : wheel_pedal(p, role);
}
static bool wheel_button(int p, int button) {
    return (button == (int)RRHK_PAD_RIGHT_TRIGGER && wheel_trigger(p, 0)) || (button == (int)RRHK_PAD_LEFT_TRIGGER && wheel_trigger(p, 1));
}

/* The wheel on a digital pad, for this frame: -1 left, 0, 1 right. Pulses: the direction is held during a share of the frames
 * equal to the turn, by a remainder carried from slot to slot (STEER_SLOT frames each), all the time past STEER_FULL; the first
 * pulse comes at once. Threshold: held past a tenth of the lock. */
static int wheel_digital(int p, uint64_t frame) {
    Wheel *w = &wheels[p];
    if (!wheel_live(p, WHEEL_STEER)) return 0;
    if (w->sampled && w->frame == frame) return w->held ? w->direction : 0;
    const bool next = w->sampled && frame == w->frame + 1;
    const int steer = wheel_steer(p), turn = SDL_abs(steer), direction = steer < 0 ? -1 : steer > 0 ? 1 : 0;
    w->sampled = true; w->frame = frame;
    if (w->threshold) {
        w->held = turn > (w->held && direction == w->direction ? STEER_RELEASE : STEER_THRESHOLD);
        w->direction = direction;
        return w->held ? direction : 0;
    }
    if (!next || direction != w->direction) { w->direction = direction; w->slot = 0; w->rest = 32767; w->held = false; }
    if (!direction) return 0;
    if (turn >= 32767 * STEER_FULL / 100) { w->held = true; w->slot = 0; return direction; }
    if (w->slot <= 0) {
        w->rest += turn * 100 / STEER_FULL;
        w->held = w->rest >= 32767;
        if (w->held) w->rest -= 32767;
        w->slot = STEER_SLOT;
    }
    --w->slot;
    return w->held ? direction : 0;
}

/* Where the pedals go on this machine: 0 the machine's own pedals, 1 the right stick, 2 the game's buttons. */
enum { PEDALS_WORDS, PEDALS_STICK, PEDALS_BUTTONS };
static int wheel_pedals_to(const Wheel *w) {
    const RrhkMachine *m = rrhk.machine;
    return m->pedals ? PEDALS_WORDS : m->analog_sticks >= 2 && w->right_stick ? PEDALS_STICK : PEDALS_BUTTONS;
}
/* The pedals as buttons, with the hysteresis of a trigger. */
static bool wheel_pressed(int p, int action) {
    Wheel *w = &wheels[p];
    if (!w->on || wheel_pedals_to(w) != PEDALS_BUTTONS) return false;
    for (int k = 0; k < 2; ++k) if (wheel_action[k] == action && wheel_live(p, WHEEL_ACCELERATOR + k)) {
        const int value = pedal_now(p, WHEEL_ACCELERATOR + k);
        if ((w->down[k] = value > (w->down[k] ? PEDAL_BUTTON / 2 : PEDAL_BUTTON))) return true;
    }
    return false;
}

/* A machine with pedals: the accelerator and the brake are a word each, 0 released to 32767 pressed. Without learned pedals the right
 * stick is both: pushed up the accelerator, pulled down the brake. */
static void pedals_of_stick(int16_t axes[RRHK_AXES]) {
    const int y = axes[RRHK_AXIS_RY];
    axes[RRHK_AXIS_RX] = (int16_t)(y < 0 ? -y : 0);
    axes[RRHK_AXIS_RY] = (int16_t)(y > 0 ? y : 0);
}
/* D52 (Arthur's P1 choice B, 6 December 2026): on a machine with pedals, a player who learned none drives them with the pad's triggers too,
 * R2 the accelerator and L2 the brake, in proportion, as in a racing game of today; a trigger the player bound to a control of the game
 * stays that control. The right stick still works; the stronger of the two wins. 0 right, 1 left. */
static bool trigger_pedal(int p, int side) {
    const RrhkMachine *m = rrhk.machine;
    if (!m || !m->pedals || p < 0 || p >= RRHK_MAX_PLAYERS || !rrhk.pads[p]) return false;
    if (wheel_live(p, WHEEL_ACCELERATOR) || wheel_live(p, WHEEL_BRAKE)) return false;      /* learned pedals are the pedals */
    const SDL_GameControllerButton trigger = side ? RRHK_PAD_LEFT_TRIGGER : RRHK_PAD_RIGHT_TRIGGER;
    for (int a = 0; a < m->action_count; ++a) if (rrhk.buttons[p][a] == trigger) return false;
    return true;
}
static void pedals_of_triggers(int p, int16_t axes[RRHK_AXES]) {
    for (int side = 0; side < 2; ++side) if (trigger_pedal(p, side)) {
        const int value = SDL_GameControllerGetAxis(rrhk.pads[p], side ? SDL_CONTROLLER_AXIS_TRIGGERLEFT : SDL_CONTROLLER_AXIS_TRIGGERRIGHT);
        int16_t *word = &axes[side ? RRHK_AXIS_RY : RRHK_AXIS_RX];
        if (value > *word) *word = (int16_t)(value > 32767 ? 32767 : value);
    }
}
/* The sticks of a player with the wheel in them, after the dead zone of the pad's own. In a session `p` is this PC's player 1, and its
 * sticks reach the port of its seat: that port's pad says whether it is digital. */
static void wheel_axes(int p, uint64_t frame, int16_t axes[RRHK_AXES]) {
    const RrhkMachine *m = rrhk.machine;
    if (wheel_live(p, WHEEL_STEER))
        axes[RRHK_AXIS_LX] = (int16_t)(m->digital_pad && m->digital_pad(rrhk_session_on ? rrhk_session_own_port() : p) ?
                                       32767 * wheel_digital(p, frame) : wheel_steer(p));
    const bool pedals = wheel_live(p, WHEEL_ACCELERATOR) || wheel_live(p, WHEEL_BRAKE);
    /* the bar of « Fit the picture » left with a trigger still pulled: a pad's trigger is no pedal until let go (second and third reviews
     * of 15 December 2026), learned as a pedal (pedal_now, each on its own) or the cabinet's by default */
    const int accelerator = pedal_now(p, WHEEL_ACCELERATOR), brake = pedal_now(p, WHEEL_BRAKE);
    const bool kept = rrhk_fit_kept(p);
    if (m->pedals && !pedals) { pedals_of_stick(axes); if (!kept) pedals_of_triggers(p, axes); }
    else if (m->pedals) { axes[RRHK_AXIS_RX] = (int16_t)accelerator; axes[RRHK_AXIS_RY] = (int16_t)brake; }
    else if (pedals && wheel_pedals_to(&wheels[p]) == PEDALS_STICK) axes[RRHK_AXIS_RY] = (int16_t)(brake - accelerator);
}

/* ---- the two buttons the pedals press: [<Console>.Wheel] accelerator, brake = the action's own key ---- */
static bool wheel_can_press(int action) {
    const RrhkMachine *m = rrhk.machine;
    return action >= 0 && action < m->action_count && m->actions[action].bit && m->actions[action].group != RRHK_DIR && action != m->start;
}
static void wheel_load_actions(void) {
    const RrhkMachine *m = rrhk.machine;
    static const wchar_t *const keys[2] = {L"accelerator", L"brake"};
    wchar_t sec[64], wide[48];
    int face = 0;
    wheel_action[0] = wheel_action[1] = -1;
    for (int a = 0; a < m->action_count && face < 2; ++a) if (m->actions[a].group == RRHK_FACE && wheel_can_press(a)) wheel_action[face++] = a;
    swprintf(sec, 64, L"%ls.Wheel", m->ini_section);
    for (int k = 0; k < 2; ++k) {
        rr_ini_get(sec, keys[k], L"", wide, 48, rrhk.read_file);
        if (!wcscmp(wide, L"-")) wheel_action[k] = -1;
        for (int a = 0; a < m->action_count; ++a) if (wide[0] && wheel_can_press(a) && !wcscmp(wide, m->actions[a].ini_key)) wheel_action[k] = a;
    }
}
static void wheel_next_action(int k, int step) {
    const RrhkMachine *m = rrhk.machine;
    static const wchar_t *const keys[2] = {L"accelerator", L"brake"};
    wchar_t sec[64];
    int a = wheel_action[k];
    do a = (a + 1 + step + m->action_count + 1) % (m->action_count + 1) - 1; while (a >= 0 && !wheel_can_press(a));
    wheel_action[k] = a;
    swprintf(sec, 64, L"%ls.Wheel", m->ini_section);
    if (!rrhk_write_ready() || !rr_ini_set(sec, keys[k], a < 0 ? L"-" : m->actions[a].ini_key, rrhk.ini_file))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

/* ---- learning ----
 * Four steps: at rest, the wheel turned right, the accelerator pressed, the brake pressed, each ended by Enter or by any button of
 * any joystick. The axis that moved most since the rest is the one; a control that did not move is left out (a gamepad player
 * leaves the wheel out and keeps the stick). Esc drops everything. */
enum { LEARN_DEVICES = 16, LEARN_AXES = 24 };
static struct {
    int step;                        /* 0 not learning, 1 at rest, 2 the wheel, 3 the accelerator, 4 the brake */
    Uint64 since;
    int count;
    SDL_Joystick *stick[LEARN_DEVICES];
    int rest[LEARN_DEVICES][LEARN_AXES];
    bool known[LEARN_DEVICES][LEARN_AXES];    /* SDL had a value of the axis then; else 0 stood for it */
    WheelAxis role[WHEEL_ROLES];
    int device[WHEEL_ROLES];
} learn;
static int wheel_player, wheel_row;

static void learn_close(void) {
    for (int i = 0; i < learn.count; ++i) SDL_JoystickClose(learn.stick[i]);
    memset(&learn, 0, sizeof learn);
}
static void learn_begin(void) {
    learn_close();
    for (int i = 0; i < SDL_NumJoysticks() && learn.count < LEARN_DEVICES; ++i) {
        const char *name = SDL_JoystickNameForIndex(i);
        if (name && strstr(name, "Motion Sensors")) continue;      /* Linux: a pad's gyroscope, never still */
        SDL_Joystick *stick = SDL_JoystickOpen(i);
        if (stick) learn.stick[learn.count++] = stick;
    }
    rrhk.status[0] = 0;
    if (!learn.count) { snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("No wheel or gamepad found")); return; }
    learn.step = 1; learn.since = SDL_GetTicks64();
}
static int learn_axes(int device) { return SDL_min(SDL_JoystickNumAxes(learn.stick[device]), LEARN_AXES); }
static bool learn_same(const WheelAxis *a, int role, int device, int axis) { return a->set && learn.device[role] == device && a->axis == axis; }

/* The axis that moved most since the rest, when it moved enough for this role. A pedal is never the wheel's axis; the brake may be
 * the accelerator's only the other way (two pedals on one axis). */
static void learn_take(int role) {
    const WheelAxis *steer = &learn.role[WHEEL_STEER], *accelerator = &learn.role[WHEEL_ACCELERATOR];
    int best = role == WHEEL_STEER ? WHEEL_TRAVEL : PEDAL_TRAVEL, device = -1, axis = -1;
    if (role == WHEEL_BRAKE && accelerator->set) {
        /* the accelerator is free now: where it rests really, if SDL did not know it at the first step */
        const int now = SDL_JoystickGetAxis(learn.stick[learn.device[WHEEL_ACCELERATOR]], accelerator->axis);
        const int travel = SDL_abs(accelerator->end - accelerator->rest);
        const bool beyond = accelerator->end > accelerator->rest ? now < accelerator->rest : now > accelerator->rest;
        if (beyond && !learn.known[learn.device[WHEEL_ACCELERATOR]][accelerator->axis] && SDL_abs(now - accelerator->rest) > travel / 2)
            learn.role[WHEEL_ACCELERATOR].rest = learn.rest[learn.device[WHEEL_ACCELERATOR]][accelerator->axis] = now;
    }
    for (int d = 0; d < learn.count; ++d) for (int a = 0; a < learn_axes(d); ++a) {
        const int now = SDL_JoystickGetAxis(learn.stick[d], a), moved = SDL_abs(now - learn.rest[d][a]);
        if (moved < best || (role != WHEEL_STEER && learn_same(steer, WHEEL_STEER, d, a))) continue;
        if (role == WHEEL_BRAKE && learn_same(accelerator, WHEEL_ACCELERATOR, d, a) &&
            (now > learn.rest[d][a]) == (accelerator->end > accelerator->rest)) continue;
        best = moved; device = d; axis = a;
    }
    if (device < 0) return;
    WheelAxis *role_axis = &learn.role[role];
    role_axis->set = true; role_axis->axis = axis;
    role_axis->rest = learn.rest[device][axis]; role_axis->end = SDL_JoystickGetAxis(learn.stick[device], axis);
    learn.device[role] = device;
    wheel_guid(SDL_JoystickGetGUID(learn.stick[device]), role_axis->guid);
}
static int learn_index(int device) {
    for (int i = 0; i < SDL_NumJoysticks(); ++i)
        if (SDL_JoystickGetDeviceInstanceID(i) == SDL_JoystickInstanceID(learn.stick[device])) return i;
    return -1;
}
/* The end: the set-up belongs to the wheel's device, else to the pad the player holds, else to the accelerator's; that device becomes
 * the player's. */
static void learn_finish(void) {
    const int p = wheel_player;
    const bool steer = learn.role[WHEEL_STEER].set, accelerator = learn.role[WHEEL_ACCELERATOR].set, brake = learn.role[WHEEL_BRAKE].set;
    if (!steer && !accelerator && !brake) {
        learn_close();
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Nothing moved: nothing was set up"));
        return;
    }
    int device = steer ? learn.device[WHEEL_STEER] : -1;
    if (device < 0 && rrhk.pads[p]) for (int d = 0; d < learn.count; ++d)
        if (SDL_JoystickInstanceID(learn.stick[d]) == pad_id(rrhk.pads[p])) device = d;
    if (device < 0) device = learn.device[accelerator ? WHEEL_ACCELERATOR : WHEEL_BRAKE];
    const int index = learn_index(device);
    Wheel w;
    char guid[GUID_SIZE];
    wheel_guid(SDL_JoystickGetGUID(learn.stick[device]), guid);
    wheel_load(&w, guid);            /* the device's earlier rows (sensitivity...) stay */
    memcpy(w.role, learn.role, sizeof w.role);
    w.on = true;
    if (index < 0 || !wheel_map(index)) {
        learn_close();
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("This device cannot be used"));
        return;
    }
    wheel_store(&w);
    PadInfo list[PAD_MAX];
    const int count = list_pads(list);
    const SDL_JoystickID id = SDL_JoystickInstanceID(learn.stick[device]);
    for (int i = 0; i < count; ++i) if (list[i].id == id && (!rrhk.pads[p] || pad_id(rrhk.pads[p]) != id)) { pin_pad(p, &list[i]); store_choice(p); }
    learn_close();
    memset(wheels, 0, sizeof wheels);              /* read again from the file */
    rrhk_open_pads();
    snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Set up: move it to check the bars"));
    fprintf(stderr, "[host] wheel and pedals of player %d:%s%s%s\n", p + 1, steer ? " wheel" : "", accelerator ? " accelerator" : "", brake ? " brake" : "");
}
static void learn_next(void) {
    if (learn.step == 1) for (int d = 0; d < learn.count; ++d) for (int a = 0; a < learn_axes(d); ++a) {
        Sint16 first;
        learn.rest[d][a] = SDL_JoystickGetAxis(learn.stick[d], a);
        learn.known[d][a] = SDL_JoystickGetAxisInitialState(learn.stick[d], a, &first) == SDL_TRUE;
    } else learn_take(learn.step - 2);
    learn.since = SDL_GetTicks64();
    if (++learn.step > 4) learn_finish();
}
/* Before every other reader of the event, only while learning: true when the event is the page's. Releases go on, so that nothing
 * stays held elsewhere. */
bool rrhk_wheel_event(const SDL_Event *event) {
    if (!learn.step) return false;
    if (rrhk.menu != RRHK_MENU_WHEEL) { learn_close(); return false; }
    if (event->type == SDL_JOYDEVICEREMOVED) { learn_close(); return false; }
    if (event->type == SDL_JOYBUTTONDOWN) {
        if (SDL_GetTicks64() - learn.since >= WHEEL_WAIT_MS) learn_next();
        return true;
    }
    if (event->type == SDL_KEYDOWN) {
        const SDL_Scancode key = event->key.keysym.scancode;
        if (event->key.repeat) return true;
        if (key == SDL_SCANCODE_ESCAPE) learn_close();
        else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER) learn_next();
        return true;
    }
    return event->type == SDL_CONTROLLERBUTTONDOWN;
}

/* ---- the page ---- */
enum { WHEEL_ROW_PLAYER, WHEEL_ROW_SETUP, WHEEL_ROW_CENTRE, WHEEL_ROW_SENSITIVITY, WHEEL_ROW_DEAD, WHEEL_ROW_DIGITAL, WHEEL_ROW_PEDALS,
       WHEEL_ROW_ACCELERATOR, WHEEL_ROW_BRAKE, WHEEL_ROW_FORGET, WHEEL_ROWS };
static int wheel_rows(int kinds[WHEEL_ROWS]) {
    const RrhkMachine *m = rrhk.machine;
    const Wheel *w = &wheels[wheel_player];
    const bool pedals = w->on && (w->role[WHEEL_ACCELERATOR].set || w->role[WHEEL_BRAKE].set);
    int n = 0;
    if (m->players() > 1) kinds[n++] = WHEEL_ROW_PLAYER;
    kinds[n++] = WHEEL_ROW_SETUP;
    if (w->on && w->role[WHEEL_STEER].set) {
        kinds[n++] = WHEEL_ROW_CENTRE; kinds[n++] = WHEEL_ROW_SENSITIVITY; kinds[n++] = WHEEL_ROW_DEAD;
        if (!m->analog_sticks || m->digital_pad) kinds[n++] = WHEEL_ROW_DIGITAL;
    }
    if (pedals && !m->pedals && m->analog_sticks >= 2) kinds[n++] = WHEEL_ROW_PEDALS;
    if (pedals && wheel_pedals_to(w) == PEDALS_BUTTONS) { kinds[n++] = WHEEL_ROW_ACCELERATOR; kinds[n++] = WHEEL_ROW_BRAKE; }
    if (w->on) kinds[n++] = WHEEL_ROW_FORGET;
    return n;
}
bool rrhk_wheel_offered(void) {
    const int wheel = rrhk.machine->wheel;
    if (wheel != RRHK_WHEEL_PLUGGED) return wheel == RRHK_WHEEL_GAME;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) if (wheels[p].on) return true;
    for (int i = 0; i < SDL_NumJoysticks(); ++i) if (SDL_JoystickGetDeviceType(i) == SDL_JOYSTICK_TYPE_WHEEL) return true;
    return false;
}
/* Setting a wheel up takes every button in turn: the ring does not turn meanwhile. */
bool rrhk_wheel_learning(void) { return learn.step != 0; }
void rrhk_wheel_open(void) {
    rrhk.menu = RRHK_MENU_WHEEL; rrhk.parent_menu = 0; rrhk.status[0] = 0;
    wheel_row = 0; rrhk.on_title = false;
    if (wheel_player >= rrhk.machine->players()) wheel_player = 0;
}
void rrhk_wheel_key(SDL_Scancode key) {
    const RrhkMachine *m = rrhk.machine;
    int kinds[WHEEL_ROWS];
    const int rows = wheel_rows(kinds);
    Wheel *w = &wheels[wheel_player];
    if (wheel_row >= rows) wheel_row = rows - 1;
    if (key == SDL_SCANCODE_UP) { wheel_row = (wheel_row + rows - 1) % rows; return; }
    if (key == SDL_SCANCODE_DOWN) { wheel_row = (wheel_row + 1) % rows; return; }
    const bool enter = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER;
    const bool back = key == SDL_SCANCODE_LEFT || key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS;
    const bool next = enter || key == SDL_SCANCODE_RIGHT || key == SDL_SCANCODE_EQUALS || key == SDL_SCANCODE_KP_PLUS;
    if (!back && !next) return;
    const int step = back ? -1 : 1;
    rrhk.status[0] = 0;
    switch (kinds[wheel_row]) {
    case WHEEL_ROW_PLAYER: wheel_player = (wheel_player + step + m->players()) % m->players(); wheel_row = 0; return;
    case WHEEL_ROW_SETUP: if (enter) learn_begin(); return;
    case WHEEL_ROW_CENTRE:
        /* the wheel as it stands is straight: the lock keeps its size */
        if (enter && wheel_live(wheel_player, WHEEL_STEER)) {
            WheelAxis *a = &w->role[WHEEL_STEER];
            const int travel = a->end - a->rest;
            a->rest = SDL_JoystickGetAxis(a->stick, a->axis);
            a->end = SDL_clamp(a->rest + travel, -32768, 32767);
            if (a->end == a->rest) { wheel_load(w, w->guid); wheel_follow(); return; }
            break;
        }
        return;
    case WHEEL_ROW_SENSITIVITY: w->sensitivity = w->sensitivity + 10 * step > 200 ? 50 : w->sensitivity + 10 * step < 50 ? 200 : w->sensitivity + 10 * step; break;
    case WHEEL_ROW_DEAD: w->dead = (w->dead + step + 21) % 21; break;
    case WHEEL_ROW_DIGITAL: w->threshold = !w->threshold; break;
    case WHEEL_ROW_PEDALS: w->right_stick = !w->right_stick; break;
    case WHEEL_ROW_ACCELERATOR: wheel_next_action(0, step); return;
    case WHEEL_ROW_BRAKE: wheel_next_action(1, step); return;
    default:
        if (!enter) return;
        w->on = false;
        wheel_store(w);
        memset(wheels, 0, sizeof wheels);
        wheel_follow();
        wheel_row = 0;
        return;
    }
    wheel_store(w);
}

static void wheel_bar(const RrhkMenuCtx *c, int y, const char *label, int value, bool both) {
    enum { X = 104, WIDTH = 136 };
    rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 14, y, X - 18, label, RR_MENU_GOLD);
    rr_menu_box(c->renderer, c->ox, c->oy, c->unit, X, y, WIDTH, 8, RR_MENU_SHADE, 255);
    const int middle = X + WIDTH / 2, length = both ? value * (WIDTH / 2) / 32767 : value * WIDTH / 32767;
    if (both && length < 0) rr_menu_box(c->renderer, c->ox, c->oy, c->unit, middle + length, y, -length, 8, RR_MENU_ACCENT, 255);
    else if (length > 0) rr_menu_box(c->renderer, c->ox, c->oy, c->unit, both ? middle : X, y, length, 8, RR_MENU_ACCENT, 255);
    if (both) rr_menu_box(c->renderer, c->ox, c->oy, c->unit, middle, y - 1, 1, 10, RR_MENU_GOLD, 255);
}
void rrhk_wheel_draw(const RrhkMenuCtx *c) {
    const RrhkMachine *m = rrhk.machine;
    const Wheel *w = &wheels[wheel_player];
    char line[120], pad[80];
    rr_menu_header_compact(c->renderer, c->ox, c->oy, c->unit, rr_tr("Wheel and pedals"), RR_ICON_GAMEPAD_SMALL);
    if (!learn.step) rrhk_title_marks(c);
    if (learn.step) {
        static const char *const asked[] = {"Wheel straight, pedals free", "Turn right as far as you want, hold", "Press the accelerator, hold", "Press the brake, hold"};
        snprintf(line, sizeof line, "%d / 4", learn.step);
        rr_menu_text(c->renderer, c->ox, c->oy, c->unit, 14, 60, line, RR_MENU_HINT);
        rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 14, 76, 228, rr_tr(asked[learn.step - 1]), RR_MENU_ACCENT);
        if (learn.step > 1) rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 14, 92, 228, rr_tr("Not moved: left out"), RR_MENU_HINT);
        rr_menu_hints(c->renderer, c->ox, c->oy, c->unit, 14, RR_MENU_LAST_LINE, 228, rr_tr("Enter or a button: next | Esc: cancel"), RR_MENU_HINT);
        return;
    }
    int kinds[WHEEL_ROWS];
    const int rows = wheel_rows(kinds);
    if (wheel_row >= rows) wheel_row = rows - 1;
    for (int i = 0; i < rows; ++i) {
        const int y = RR_MENU_FIRST_LINE + 2 + i * RR_MENU_LINE;
        char value[32];
        switch (kinds[i]) {
        case WHEEL_ROW_PLAYER: snprintf(line, sizeof line, rr_tr("Player: %d"), wheel_player + 1); break;
        case WHEEL_ROW_SETUP: snprintf(line, sizeof line, "%s", rr_tr("Set up: move each control")); break;
        case WHEEL_ROW_CENTRE: snprintf(line, sizeof line, "%s", rr_tr("The wheel is straight now")); break;
        case WHEEL_ROW_SENSITIVITY: snprintf(value, sizeof value, "%d%%", w->sensitivity); snprintf(line, sizeof line, rr_tr("Sensitivity: %s"), value); break;
        case WHEEL_ROW_DEAD: snprintf(value, sizeof value, "%d%%", w->dead); snprintf(line, sizeof line, rr_tr("Wheel dead zone: %s"), value); break;
        case WHEEL_ROW_DIGITAL: snprintf(line, sizeof line, rr_tr("On a digital pad: %s"), rr_tr(w->threshold ? "Threshold" : "Pulses")); break;
        case WHEEL_ROW_PEDALS: snprintf(line, sizeof line, rr_tr("Pedals: %s"), rr_tr(w->right_stick ? "Right stick" : "Buttons")); break;
        case WHEEL_ROW_ACCELERATOR: case WHEEL_ROW_BRAKE: {
            const int action = wheel_action[kinds[i] == WHEEL_ROW_BRAKE];
            snprintf(line, sizeof line, rr_tr(kinds[i] == WHEEL_ROW_BRAKE ? "Brake presses: %s" : "Accelerator presses: %s"),
                     rr_tr(action < 0 ? "None" : m->actions[action].name));
            break;
        }
        default: snprintf(line, sizeof line, "%s", rr_tr("Forget this set-up")); break;
        }
        rr_menu_hot(c->ox, c->oy, c->unit, 12, y, 232, RR_MENU_LINE, &wheel_row, i, SDL_SCANCODE_RETURN);
        rr_menu_hot_flag(&rrhk.on_title, false);
        if (i == wheel_row && !rrhk.on_title) {
            rr_menu_box(c->renderer, c->ox, c->oy, c->unit, 12, y, 232, RR_MENU_LINE, RR_MENU_SELECT, 255);
            rr_menu_text(c->renderer, c->ox, c->oy, c->unit, 14, y, ">", RR_MENU_ACCENT);
        }
        rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 24, y, 216, line, RR_MENU_GOLD);
    }
    if (w->on) {
        wheel_bar(c, 132, rr_tr("Wheel"), wheel_steer(wheel_player), true);
        wheel_bar(c, 142, rr_tr("Accelerator"), wheel_pedal(wheel_player, WHEEL_ACCELERATOR), false);
        wheel_bar(c, 152, rr_tr("Brake"), wheel_pedal(wheel_player, WHEEL_BRAKE), false);
    }
    rrhk_pad_value(pad, sizeof pad, wheel_player);
    if (w->on && (wheel_trigger(wheel_player, 0) || wheel_trigger(wheel_player, 1)))
        snprintf(line, sizeof line, "%s", rr_tr("A trigger used as a pedal is no speed key"));
    else snprintf(line, sizeof line, "%s: %s", rr_tr("Gamepad"), pad);
    rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 14, RR_MENU_HINT_LINE, 228, line, RR_MENU_HINT);
    if (rrhk.status[0]) rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 14, RR_MENU_LAST_LINE, 228, rrhk.status, RR_MENU_GOLD);
    else rr_menu_hints(c->renderer, c->ox, c->oy, c->unit, 14, RR_MENU_LAST_LINE, 228,
                       rr_tr(rrhk.on_title ? "Left/Right: page | Esc: close" : "Up/Down: row | Left/Right: change"), RR_MENU_HINT);
}
