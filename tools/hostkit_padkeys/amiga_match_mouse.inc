/* The Amiga's port 1 in a match (rrhk_amiga.inc, a_session_port1): the match's mouse or player 2's pad. Included by adapters.c, inside the
 * Amiga's program: the real adapter; the machine's port 1 follows amiga_session.cpp's rules (adapters.c), so a mouse that a mode keeps out of
 * the port is seen as such: `port1` holds what the guest reads, never only what the adapter sent. Original Retro-Recomp code, MIT. */
#define MM_CHECK(condition) do { if (!(condition)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); ++failures; } } while (0)

static void mm_run(uint16_t p2, int x, int y, bool left, bool right) {
    port1.dx = port1.dy = 0;
    run_pointer = (RrhkPointer){.x = x, .y = y, .fire = left, .aux = right};
    frame(0, p2);
}
static void mm_begin(void) {      /* a match begins: the machine as a new session leaves it, whatever this player's own « Mouse port » */
    memset(&port1, 0, sizeof port1);
    in_session = true;
    a_session_begin(0);
}

static void match_mouse_checks(void) {
    a_boot_used = 1;              /* the match's restart image is not this check's */
    guest_keyboard = mouse_grab = mouse_game = false; input_focus = true; rrhk_ui()->menu = 0;
#ifndef PADKEYS_CD32
    /* the host's mouse is the Amiga's from its first movement, buttons included */
    mm_begin();
    mm_run(0, 3, -2, false, false);
    MM_CHECK(!port1.joystick && port1.dx == 3 && port1.dy == -2);
    mm_run(0, 0, 0, true, false); MM_CHECK(!port1.joystick && port1.left && !port1.right);
    mm_run(0, 0, 0, false, true); MM_CHECK(!port1.joystick && !port1.left && port1.right);
    /* player 2's pad takes the port, even from a held button, and a mouse that moves or clicks meanwhile does not take it back */
    mm_run(1u << A_LEFT, 5, 5, false, true);
    MM_CHECK(port1.joystick && port1.bits == RR_AMIGA_JOY_LEFT && !port1.right && !port1.dx);
    mm_run(1u << A_LEFT, 5, 5, true, false); MM_CHECK(port1.joystick && port1.bits == RR_AMIGA_JOY_LEFT && !port1.left);
#else
    /* a CD32 install starts with player 2's pad in the port: its game may look for it once, at its start */
    mm_begin();
    mm_run(0, 0, 0, false, false); MM_CHECK(port1.joystick);
    mm_run(1u << A_LEFT, 0, 0, false, false);
#endif
    /* the pad at rest keeps the port from a mouse that only moves: two players on pads, the host's mouse nudged */
    mm_run(0, 5, 5, false, false); MM_CHECK(port1.joystick && !port1.bits && !port1.dx);
    mm_run(0, -5, 0, false, false); MM_CHECK(port1.joystick && !port1.dx);
    /* a click gives it back to the mouse, and the pad's next use takes it again */
    mm_run(0, 0, 0, true, false); MM_CHECK(!port1.joystick && port1.left);
    mm_run(0, 2, 0, false, false); MM_CHECK(!port1.joystick && !port1.left && port1.dx == 2);
    mm_run(1u << A_FIRE, 0, 0, false, false); MM_CHECK(port1.joystick && port1.bits == RR_AMIGA_JOY_FIRE);
    mm_run(0, 0, 0, false, false); MM_CHECK(port1.joystick && !port1.bits);
#ifdef PADKEYS_CD32
    /* the CD32 pad's own buttons take it too, each alone after a click of the mouse */
    static const int own[5] = {A_YELLOW, A_GREEN, A_FORWARD, A_REVERSE, A_START};
    for (int i = 0; i < 5; ++i) {
        mm_run(0, 0, 0, true, false); mm_run(0, 0, 0, false, false); MM_CHECK(!port1.joystick);
        mm_run(1u << own[i], 0, 0, false, false); MM_CHECK(port1.joystick && port1.bits);
        /* let go in the very frame of a click: the port is the mouse's, and the click is not lost */
        mm_run(0, 0, 0, true, false); MM_CHECK(!port1.joystick && port1.left);
        mm_run(0, 0, 0, false, false);
    }
#endif
    /* nothing of this PC counts: its own choice of the port, its captured mouse, its role */
    for (int way = 0; way < 8; ++way) {
        a_port1_choice = way & 1 ? RR_AMIGA_PORT1_JOYSTICK : RR_AMIGA_PORT1_FOLLOW;
        mouse_grab = (way & 2) != 0; harness_buttons = way & 2 ? SDL_BUTTON_LMASK : 0; is_guest = (way & 4) != 0;
        mm_begin();
        mm_run(1u << A_UP, 0, 0, false, false); mm_run(0, 4, 0, false, false);
        MM_CHECK(port1.joystick && !port1.dx && !port1.left);
        mm_run(0, 4, 0, true, false); MM_CHECK(!port1.joystick && port1.dx == 4 && port1.left);
    }
    a_port1_choice = RR_AMIGA_PORT1_FOLLOW; mouse_grab = in_session = is_guest = false; harness_buttons = 0;
    run_pointer = (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    memset(&port1, 0, sizeof port1); a_boot_used = 0;
    frame(0, 0);
}
