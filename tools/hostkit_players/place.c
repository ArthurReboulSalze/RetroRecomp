/* The pad's default buttons by place, and the player's own left alone (HOST_KIT D73; tools/hostkit_players_selftest.py).
 *
 * The kit's shell around two made-up machines: one whose defaults moved (the Super Nintendo's table, with its former one) and one whose
 * defaults did not (a six-button row's first four); then the CPS-1 adapter's own page for a six-button game, whose shoulders move too. The pads are SDL virtual controllers whose raw buttons are known by PLACE (0 bottom,
 * 1 right, 2 left, 3 top): an Xbox pad, a Nintendo pad that SDL names by its letters (a mapping with the hint, as the gamepad database
 * writes it) and the pad drawn on a phone. It checks
 *   - untouched, both machines answer by place on the Xbox and on the Nintendo pad, for players 1 and 2, and the page shows the letter
 *     printed on the pad in hand; nothing is written at a start;
 *   - for every way of having bound one to four face buttons before, each place of each pad does what it did (compared with the rule of
 *     the versions before, written here apart);
 *   - one button bound now keeps the other three where they stand, at the next start too; « Restore defaults » gives the page back;
 *   - the gun's buttons follow the same rules; the drawn pad keeps the former letters;
 *   - on a computer, a « Key » row whose default a combination or another control uses stays dropped when the pads open, are plugged again or
 *     change hands (D48), by the letters of the pad in hand, and one the player bound stays;
 *   - the two gamepad pages of the CPS games (six buttons, or fewer): a change, a clear or Restore defaults on one never reaches the other,
 *     and a six-button game keeps what was chosen before it had a page of its own;
 *   - which pads are named by letters (rrhk_pad_letters_of), from their GUIDs;
 *   - a PlayStation pad's buttons are named by their signs, on its player's page only, and a keyboard's letter stays a letter.
 * Given a folder, it also draws a gamepad page there at three sizes with a PlayStation pad in hand (to look at).
 * No ROM, no visible window, no sound device. Original RetroRecomp code: MIT. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>
#include "retro_console16.h"
#include "console16_state.h"
#include "platform_io.h"
#include "retro_keyboard.h"
#include "retro_menu.h"
#include "hostkit/hostkit_internal.h"

static int failures;
#define CHECK(condition) do { if (!(condition)) { if (++failures < 40) fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); } } while (0)
#include "cps1_stub.h"
bool rr16_frame(uint16_t p1, uint16_t p2) { (void)p1; (void)p2; return false; }

enum { BOTTOM, RIGHT, LEFT, TOP, PLACES };
enum { XBOX, NINTENDO, DRAWN, FILLER, FILLER_2, SONY, PADS_MADE };
enum { MISSING = -1000000 };
static SDL_Joystick *handle[PADS_MADE];

#define BOTH(button) {SDL_CONTROLLER_BUTTON_##button, SDL_CONTROLLER_BUTTON_##button}
#define REST {"L", L"L", 16, RRHK_SYSTEM, 0, {0}, BOTH(LEFTSHOULDER)}, {"Start", L"Start", 32, RRHK_SYSTEM, 0, {0}, BOTH(START)}, \
    {"Up", L"Up", 64, RRHK_DIR, 0, {0}, BOTH(DPAD_UP)}, {"Down", L"Down", 128, RRHK_DIR, 0, {0}, BOTH(DPAD_DOWN)}, \
    {"Left", L"Left", 256, RRHK_DIR, 0, {0}, BOTH(DPAD_LEFT)}, {"Right", L"Right", 512, RRHK_DIR, 0, {0}, BOTH(DPAD_RIGHT)}
enum { A, B, X, Y, L, ACTIONS = 10 };
static const RrhkAction moved[ACTIONS] = {
    {"A", L"A", 1, RRHK_FACE, 0, {0}, BOTH(B), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_A)},
    {"B", L"B", 2, RRHK_FACE, 0, {0}, BOTH(A), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_B)},
    {"X", L"X", 4, RRHK_FACE, 0, {0}, BOTH(Y), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_X)},
    {"Y", L"Y", 8, RRHK_FACE, 0, {0}, BOTH(X), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_Y)}, REST};
static const RrhkAction kept[ACTIONS] = {
    {"1", L"A", 1, RRHK_FACE, 0, {0}, BOTH(A)}, {"2", L"B", 2, RRHK_FACE, 0, {0}, BOTH(B)},
    {"3", L"X", 4, RRHK_FACE, 0, {0}, BOTH(X)}, {"4", L"Y", 8, RRHK_FACE, 0, {0}, BOTH(Y)}, REST};
enum { MOVED, KEPT, SIX, FEW, MACHINES };
static RrhkMachine machine[MACHINES];
static int playing;
static const wchar_t *const page[2] = {L"Placed.Gamepad.Player1", L"Placed.Gamepad.Player2"};

static void plug(int k) {
    static const char *const names[PADS_MADE] = {"Pad with Xbox letters", "Nintendo Switch Pro Controller", "Retro-Recomp touch pad", "Filler", "Second filler", "Wireless Controller"};
    SDL_VirtualJoystickDesc desc;
    SDL_zero(desc);
    desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    desc.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    desc.naxes = SDL_CONTROLLER_AXIS_MAX; desc.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
    desc.vendor_id = (Uint16)(k == NINTENDO ? 0x057e : 0x1111 * (k + 1)); desc.product_id = (Uint16)(k == NINTENDO ? 0x2009 : k + 1);
    if (k == SONY) { desc.vendor_id = 0x054c; desc.product_id = 0x09cc; }
    desc.name = names[k];
    const int index = SDL_JoystickAttachVirtualEx(&desc);
    CHECK(index >= 0);
    if (index < 0) return;
    if (k == NINTENDO) {        /* as the database's two lines: by letter with the hint, by place without it */
        static const char *const line[2] = {"a:b1,b:b0,x:b3,y:b2", "a:b0,b:b1,x:b2,y:b3"};
        char guid[40], text[500];
        SDL_JoystickGetGUIDString(SDL_JoystickGetDeviceGUID(index), guid, sizeof guid);
        for (int i = 0; i < 2; ++i) {
            snprintf(text, sizeof text, "%s,%s,%s,back:b4,start:b6,leftshoulder:b9,rightshoulder:b10,dpup:b11,dpdown:b12,dpleft:b13,dpright:b14,"
                     "hint:%sSDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,", guid, names[k], line[i], i ? "!" : "");
            CHECK(SDL_GameControllerAddMapping(text) >= 0);
        }
    }
    handle[k] = SDL_JoystickOpen(index);
    CHECK(handle[k] != NULL);
}
static void unplug(int k) {
    const SDL_JoystickID id = SDL_JoystickInstanceID(handle[k]);
    SDL_JoystickClose(handle[k]); handle[k] = NULL;
    for (int i = 0; i < SDL_NumJoysticks(); ++i) if (SDL_JoystickGetDeviceInstanceID(i) == id) { SDL_JoystickDetachVirtual(i); return; }
}
/* The players hold these pads (-1: none), as after a plug. A pad that comes back takes the player it left: two others come and go first. */
static void deal(int first, int second) {
    for (int k = 0; k < PADS_MADE; ++k) if (handle[k]) unplug(k);
    rrhk_open_pads();
    plug(FILLER); plug(FILLER_2); rrhk_open_pads();
    unplug(FILLER); unplug(FILLER_2); rrhk_open_pads();
    if (first >= 0) plug(first);
    rrhk_open_pads();
    if (second >= 0) plug(second);
    rrhk_open_pads();
    SDL_FlushEvents(SDL_FIRSTEVENT, SDL_LASTEVENT);
    CHECK((rrhk_ui()->pads[0] != NULL) == (first >= 0) && (rrhk_ui()->pads[1] != NULL) == (second >= 0));
}

/* The actions a place of the player's pad presses, as bits. */
static unsigned pressed(int k, int p, int at) {
    unsigned bits = 0;
    SDL_JoystickSetVirtualButton(handle[k], at, 1); SDL_GameControllerUpdate();
    for (int a = 0; a < machine[playing].action_count; ++a) if (rrhk_action_held(p, a)) bits |= machine[playing].actions[a].bit;
    SDL_JoystickSetVirtualButton(handle[k], at, 0); SDL_GameControllerUpdate();
    return bits;
}
static bool places_are(int k, int p, unsigned bottom, unsigned right, unsigned left, unsigned top) {
    const unsigned want[PLACES] = {bottom, right, left, top};
    bool same = true;
    for (int at = 0; at < PLACES; ++at) {
        const unsigned got = pressed(k, p, at);
        if (got != want[at]) { same = false; if (failures < 40) fprintf(stderr, "  pad %d, player %d, place %d: %x, expected %x\n", k, p + 1, at, got, want[at]); }
    }
    return same;
}
static int saved(int p, const wchar_t *key) { return rr_ini_int(page[p], key, MISSING, rrhk_ui()->read_file); }
static void put(int p, const wchar_t *key, int value) {
    wchar_t text[16];
    swprintf(text, 16, L"%d", value);
    CHECK(rrhk_write_ready() && rr_ini_set(page[p], key, text, rrhk_ui()->ini_file));
}
static void forget(void) {
    for (int p = 0; p < 2; ++p) for (int a = 0; a <= L; ++a) put(p, moved[a].ini_key, MISSING);
}
static void start(int m) { playing = m; rrhk_bind(&machine[m]); rrhk_load_bindings(); }

static void untouched(void) {
    RrhkUi *ui = rrhk_ui();
    for (int m = 0; m < 2; ++m) {
        start(m);
        /* pads after the preferences (a start), then the preferences again with the pads in hand (F2's « This game ») */
        for (int round = 0; round < 2; ++round) {
            if (!round) deal(XBOX, NINTENDO); else start(m);
            for (int p = 0; p < 2; ++p) CHECK(m ? places_are(p, p, 1, 2, 4, 8) : places_are(p, p, 2, 1, 8, 4));
        }
        CHECK(!strcmp(rrhk_pad_binding_name(ui->buttons[0][A]), m ? "A" : "B"));       /* the letters printed on the pad in hand */
        CHECK(!strcmp(rrhk_pad_binding_name(ui->buttons[1][A]), m ? "B" : "A"));
        CHECK(!strcmp(rrhk_pad_binding_name(ui->buttons[1][X]), m ? "Y" : "X"));
        deal(NINTENDO, XBOX);         /* the pads change hands: the places stay */
        for (int p = 0; p < 2; ++p) CHECK(m ? places_are(!p, p, 1, 2, 4, 8) : places_are(!p, p, 2, 1, 8, 4));
        for (int p = 0; p < 2; ++p) for (int a = 0; a < ACTIONS; ++a) CHECK(saved(p, moved[a].ini_key) == MISSING);
    }
    /* SDL asked for places (a player's own setting of the system): its answer is the place already */
    SDL_SetHint(SDL_HINT_GAMECONTROLLER_USE_BUTTON_LABELS, "0");
    start(0); deal(NINTENDO, -1);
    CHECK(places_are(NINTENDO, 0, 2, 1, 8, 4));
    SDL_SetHint(SDL_HINT_GAMECONTROLLER_USE_BUTTON_LABELS, "1");
}

/* The rule of 1.15.6 and before: SDL's letters, the table of before, the saved entries over it. */
static unsigned before(int m, int k, int at, const int file[4]) {
    static const int nintendo[PLACES] = {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_Y, SDL_CONTROLLER_BUTTON_X};
    const int letter = k == NINTENDO ? nintendo[at] : at;
    unsigned bits = 0;
    (void)m;            /* both tables were A, B, X, Y on SDL's A, B, X, Y */
    for (int a = A; a <= Y; ++a) if ((file[a] == MISSING ? a : file[a]) == letter) bits |= 1u << a;
    return bits;
}
static void bound_before(void) {
    int cases = 0;
    for (int m = 0; m < 2; ++m) {
        start(m); deal(XBOX, NINTENDO);
        /* each face button: not in the file, one of the four letters, or cleared */
        for (int code = 1; code < 6 * 6 * 6 * 6; ++code) {
            int file[4], n = code, twice = 0;
            for (int a = 0; a < 4; ++a, n /= 6) file[a] = n % 6 == 0 ? MISSING : n % 6 == 5 ? -1 : n % 6 - 1;
            for (int a = 0; a < 4; ++a) for (int b = 0; b < a; ++b) if (file[a] >= 0 && file[a] == file[b]) twice = 1;
            if (twice || (code % 7 && cases > 100)) continue;       /* F2 never saves one button twice; a sample is enough */
            for (int p = 0; p < 2; ++p) for (int a = 0; a < 4; ++a) put(p, moved[a].ini_key, file[a]);
            start(m);
            for (int p = 0; p < 2; ++p) for (int at = 0; at < PLACES; ++at) CHECK(pressed(p, p, at) == before(m, p, at, file));
            for (int p = 0; p < 2; ++p) for (int a = 0; a < 4; ++a) CHECK(saved(p, moved[a].ini_key) == file[a]);      /* and the file is as it was */
            ++cases;
        }
        forget();
    }
    CHECK(cases > 200);
    printf("place: %d saved pages compared with the former rule\n", cases);
    /* a trigger on a face button's control is a choice of the page too; a shoulder alone is not */
    put(0, L"A", (int)RRHK_PAD_LEFT_TRIGGER); start(0); deal(XBOX, -1);
    CHECK(places_are(XBOX, 0, 0, 2, 4, 8));
    forget(); put(0, L"L", (int)RRHK_PAD_LEFT_TRIGGER); start(0);
    CHECK(places_are(XBOX, 0, 2, 1, 8, 4) && (int)rrhk_ui()->buttons[0][L] == (int)RRHK_PAD_LEFT_TRIGGER);
    forget();
}

/* The CPS pages in the file. */
static const int inputs[6] = {BOTTOM, RIGHT, LEFT, TOP, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER};
static void cps_entry(int p, bool second, int a, const wchar_t *value) {
    wchar_t key[48];
    swprintf(key, 48, L"%ls%ls", second ? machine[SIX].second_pad_page : L"", machine[SIX].actions[a].ini_key);
#ifndef _WIN32
    if (!value) value = L"";          /* read as an entry that is not there */
#endif
    CHECK(rr_ini_set(page[p], key, value, rrhk_ui()->ini_file));
}
static void erase_cps(void) {
    CHECK(rrhk_write_ready());
    for (int p = 0; p < 2; ++p) for (int a = 0; a < machine[SIX].action_count; ++a) for (int second = 0; second < 2; ++second) cps_entry(p, second, a, NULL);
}
static bool cps_saved(int p) {
    for (int a = 0; a < machine[SIX].action_count; ++a) for (int second = 0; second < 2; ++second) {
        wchar_t key[48];
        swprintf(key, 48, L"%ls%ls", second ? machine[SIX].second_pad_page : L"", machine[SIX].actions[a].ini_key);
        if (rr_ini_int(page[p], key, 77777, rrhk_ui()->read_file) != 77777) return true;
    }
    return false;
}
static void old_swap(int p) { cps_entry(p, false, 0, L"1"); cps_entry(p, false, 1, L"0"); }
/* A start of the game, then what each place of the player's pad presses. The player looked at has the Xbox pad (the old file's letters). */
static bool cps_are(int m, int p, const unsigned want[6]) {
    start(m);
    const int k = rrhk_ui()->pads[p] && SDL_GameControllerGetVendor(rrhk_ui()->pads[p]) == 0x057e ? NINTENDO : XBOX;
    bool same = true;
    for (int i = 0; i < 6; ++i) {
        const unsigned got = pressed(k, p, inputs[i]);
        if (got != want[i]) { same = false; if (failures < 40) fprintf(stderr, "  game %d, player %d, place %d: %x, expected %x\n", m, p + 1, i, got, want[i]); }
    }
    return same;
}
static void swap(int p, int a, int b) { rrhk_assign(p, a, true, rrhk_ui()->buttons[p][b]); }
static void restore(int p) { rrhk_ui()->player = p; rrhk_ui()->gamepad_page = 1; rrhk_restore_page(); }

/* A six-button game (the CPS-1 adapter's page): untouched, by place; with any of its first five buttons in the file, as before. */
static void six(void) {
    static const int at[6] = {BOTTOM, RIGHT, LEFT, TOP, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER};      /* also the letters of before, in order */
    static const unsigned placed[6] = {8, 16, 1, 2, 4, 32};      /* kicks bottom, right; punches left, top, L1; the third kick R1 */
    static const wchar_t *const sections[2] = {L"Placed.Gamepad.Player1", L"Placed.Gamepad.Player2"};
    CHECK(machine[SIX].actions[0].former_pad && machine[SIX].action_count == 12);
    start(SIX); deal(XBOX, NINTENDO);
    for (int p = 0; p < 2; ++p) for (int i = 0; i < 6; ++i) CHECK(pressed(p, p, at[i]) == placed[i]);
    deal(DRAWN, -1);
    for (int i = 0; i < 6; ++i) CHECK(pressed(DRAWN, 0, at[i]) == 1u << i);
    deal(XBOX, NINTENDO);
    unsigned dice = 1;
    int cases = 0;
    for (int round = 0; round < 160; ++round) {
        int file[6], letters[6];
        bool theirs = false;
        for (int a = 0; a < 6; ++a) letters[a] = at[a];
        for (int a = 5; a > 0; --a) { dice = dice * 1103515245u + 12345u; const int b = (int)(dice >> 16) % (a + 1), t = letters[a]; letters[a] = letters[b]; letters[b] = t; }
        dice = dice * 1103515245u + 12345u;
        for (int a = 0; a < 6; ++a) {
            const int kind = (int)(dice >> (14 + 2 * a)) & 3;
            file[a] = kind < 2 ? MISSING : kind == 2 ? letters[a] : a & 1 ? letters[a] : -1;
            if (file[a] != MISSING && (a < 5 || (file[a] >= 0 && file[a] < 4))) theirs = true;
        }
        if (!theirs) continue;
        for (int p = 0; p < 2; ++p) for (int a = 0; a < 6; ++a) {
            wchar_t text[16];
            swprintf(text, 16, L"%d", file[a]);
            CHECK(rr_ini_set(sections[p], machine[SIX].actions[a].ini_key, text, rrhk_ui()->ini_file));
        }
        start(SIX);
        for (int p = 0; p < 2; ++p) for (int i = 0; i < 6; ++i) {
            const int letter = p == NINTENDO && at[i] < 4 ? at[i] ^ 1 : at[i];
            unsigned want = 0;
            for (int a = 0; a < 6; ++a) if ((file[a] == MISSING ? at[a] : file[a]) == letter) want |= 1u << a;
            CHECK(pressed(p, p, at[i]) == want);
        }
        ++cases;
    }
    CHECK(cases > 120);
    printf("place: %d saved six-button pages compared with the former rule\n", cases);
    /* Restore defaults, then one button bound: the shoulder that moved is written with the others */
    RrhkUi *ui = rrhk_ui();
    ui->player = 0; ui->gamepad_page = 1;
    rrhk_restore_page(); start(SIX);
    for (int i = 0; i < 6; ++i) CHECK(pressed(XBOX, 0, at[i]) == placed[i]);
    rrhk_assign(0, 0, true, SDL_CONTROLLER_BUTTON_Y);      /* the first two punches change places */
    start(SIX);
    for (int i = 0; i < 6; ++i) CHECK(pressed(XBOX, 0, at[i]) == (i == 2 ? 2u : i == 3 ? 1u : placed[i]));
    erase_cps();
}

/* Final Fight and Street Fighter II in the same file: the CPS-1 adapter's own two kinds of page. */
static void cps_pages(void) {
    static const unsigned plain_places[6] = {1, 2, 4, 8, 16, 32}, six_places[6] = {8, 16, 1, 2, 4, 32}, plain_swap[6] = {2, 1, 4, 8, 16, 32};
    static const unsigned six_swap[6] = {8, 16, 2, 1, 4, 32}, plain_other[6] = {2, 1, 8, 4, 16, 32};
    static RrhkAction few[RRHK_MAX_ACTIONS];
    RrhkUi *ui = rrhk_ui();
    /* a game with fewer buttons has the same rows, each at its former place, and nothing that moved */
    machine[FEW] = machine[SIX];
    memcpy(few, machine[SIX].actions, (size_t)machine[SIX].action_count * sizeof few[0]);
    for (int a = 0; a < 6; ++a) if (few[a].former_pad) { for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) few[a].pad[p] = (SDL_GameControllerButton)(few[a].former_pad - 1); few[a].former_pad = 0; }
    machine[FEW].actions = few; machine[FEW].on_second_pad_page = false;
    CHECK(machine[SIX].on_second_pad_page && machine[SIX].second_pad_page);
    for (int p = 0; p < 2; ++p) {
        if (p) deal(NINTENDO, XBOX); else deal(XBOX, NINTENDO);
        ui->player = p;
        /* a new player: one swap in Final Fight, then Street Fighter II; the other player's page is still the kit's */
        erase_cps();
        CHECK(cps_are(FEW, p, plain_places) && cps_are(SIX, p, six_places) && !cps_saved(p));
        start(FEW); swap(p, 0, 1);
        CHECK(cps_are(FEW, p, plain_swap) && cps_are(SIX, p, six_places) && cps_are(FEW, !p, plain_places) && cps_are(SIX, !p, six_places));
        /* and the reverse */
        erase_cps();
        start(SIX); swap(p, 0, 1);
        CHECK(cps_are(SIX, p, six_swap) && cps_are(FEW, p, plain_places));
        start(FEW); swap(p, 0, 1); start(FEW); swap(p, 2, 3);
        CHECK(cps_are(FEW, p, plain_other) && cps_are(SIX, p, six_swap));
        /* a new player's Restore defaults in Final Fight (review P1), and in Street Fighter II */
        for (int m = FEW; m >= SIX; --m) {
            erase_cps(); start(m); restore(p);
            CHECK(cps_are(FEW, p, plain_places) && cps_are(SIX, p, six_places));
        }
        /* a file of an earlier version with one swap: both kinds read it, as that version did; then a change of one never reaches the other */
        for (int side = 0; side < 4; ++side) {
            erase_cps(); old_swap(p);
            CHECK(cps_are(FEW, p, plain_swap) && cps_are(SIX, p, plain_swap));
            start(side & 1 ? SIX : FEW);
            if (side < 2) swap(p, 2, 3); else restore(p);
            const unsigned *changed = side < 2 ? plain_other : side & 1 ? six_places : plain_places;
            for (int again = 0; again < 2; ++again) CHECK(cps_are(FEW, p, side & 1 ? plain_swap : changed) && cps_are(SIX, p, side & 1 ? changed : plain_swap));
        }
        /* cleared on one side: empty there only */
        erase_cps(); start(SIX); ui->gamepad_page = 1; ui->row = 5; rrhk_clear_binding();
        CHECK(cps_are(FEW, p, plain_places) && cps_are(SIX, p, (const unsigned[6]){8, 16, 1, 2, 4, 0}));
    }
    ui->player = 0;
    erase_cps();
}

/* The signs of a PlayStation pad, on its player's page only; the folder's pictures. */
static void sony_signs(const char *folder) {
    RrhkUi *ui = rrhk_ui();
    char value[64];
    start(MOVED); deal(SONY, XBOX);
    CHECK(places_are(SONY, 0, 2, 1, 8, 4));
    static const char *const sign[4] = {"\1", "\2", "\3", "\4"};
    for (int b = 0; b < 4; ++b) CHECK(!strcmp(rrhk_pad_binding_name(b), sign[b]));
    CHECK(!strcmp(rrhk_pad_binding_name(SDL_CONTROLLER_BUTTON_LEFTSHOULDER), "L1"));
    rrhk_pad_names(value, sizeof value, 1u << SDL_CONTROLLER_BUTTON_X | 1u << SDL_CONTROLLER_BUTTON_BACK);
    CHECK(!strcmp(value, "\3 + Select") && rr_menu_text_width("\3") == rr_menu_text_width("X"));
    rrhk_pad_signs(1); CHECK(!strcmp(rrhk_pad_binding_name(0), "A")); rrhk_pad_signs(0);
    if (folder) for (int unit = 1; unit <= 3; ++unit) {
        SDL_Surface *surface = SDL_CreateRGBSurfaceWithFormat(0, 256 * unit, 192 * unit, 32, SDL_PIXELFORMAT_ARGB8888);
        SDL_Renderer *renderer = SDL_CreateSoftwareRenderer(surface);
        char path[512];
        rr_menu_init(renderer);
        ui->menu = RRHK_MENU_CONTROLS; ui->player = 0; ui->gamepad_page = 1; ui->row = 1;
        SDL_SetRenderDrawColor(renderer, 40, 60, 90, 255); SDL_RenderClear(renderer);
        rrhk_menu_draw(renderer); SDL_RenderPresent(renderer);
        snprintf(path, sizeof path, "%s/signs-%dx.bmp", folder, unit);
        CHECK(!SDL_SaveBMP(surface, path));
        rr_menu_shutdown(); SDL_DestroyRenderer(renderer); SDL_FreeSurface(surface);
        ui->menu = 0;
    }
    deal(XBOX, SONY);
    CHECK(!strcmp(rrhk_pad_binding_name(0), "A"));
    rrhk_pad_signs(1); CHECK(!strcmp(rrhk_pad_binding_name(0), "\1")); rrhk_pad_signs(0);
}

static void bound_now(void) {
    RrhkUi *ui = rrhk_ui();
    for (int k = XBOX; k <= NINTENDO; ++k) {
        start(0); deal(k, -1);
        rrhk_assign(0, L, true, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER);       /* no face button: the page stays the kit's */
        CHECK(saved(0, L"A") == MISSING && saved(0, L"L") == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER);
        rrhk_assign(0, A, true, ui->buttons[0][B]);                         /* A and B swap places */
        for (int round = 0; round < 2; ++round) {
            CHECK(places_are(k, 0, 1, 2, 8, 4));
            /* the two that moved are in the file; the others too, unless the next start gives them anyway (its former letter) */
            for (int a = A; a <= Y; ++a) CHECK(saved(0, moved[a].ini_key) == (int)ui->buttons[0][a] || (a > B && saved(0, moved[a].ini_key) == MISSING && (int)ui->buttons[0][a] == a));
            CHECK(saved(1, L"A") == MISSING);                               /* player 2's page is still the kit's */
            start(0);
        }
        /* cleared: the others stay */
        ui->player = 0; ui->gamepad_page = 1; ui->row = X;
        rrhk_clear_binding(); start(0);
        CHECK(places_are(k, 0, 1, 2, 8, 0));
        /* Restore defaults: by place, on this pad and on another, and the file says « the default » */
        ui->player = 0; ui->gamepad_page = 1;
        rrhk_restore_page();
        CHECK(places_are(k, 0, 2, 1, 8, 4) && saved(0, L"A") == MISSING && saved(0, L"L") == MISSING);      /* every row: a shoulder of this page may be a layout row of another (review P1) */
        start(0);
        CHECK(places_are(k, 0, 2, 1, 8, 4));
        deal(k == XBOX ? NINTENDO : XBOX, -1);
        CHECK(places_are(k == XBOX ? NINTENDO : XBOX, 0, 2, 1, 8, 4));
        forget();
    }
    /* a page never touched, cleared by its first row: the three others are written as they stand */
    start(0); deal(NINTENDO, -1);
    ui->player = 0; ui->gamepad_page = 1; ui->row = B;
    rrhk_clear_binding(); start(0);
    CHECK(places_are(NINTENDO, 0, 0, 1, 8, 4));
    forget();
}

static void drawn_pad(void) {
    start(0); deal(DRAWN, XBOX);
    CHECK(places_are(DRAWN, 0, 1, 2, 4, 8));       /* its « A » sends SDL's A, and is A */
    CHECK(places_are(XBOX, 1, 2, 1, 8, 4));
    start(1);
    CHECK(places_are(DRAWN, 0, 1, 2, 4, 8));
}

static void gun(void) {
    RrhkUi *ui = rrhk_ui();
    const wchar_t *gun_page = L"Placed.Gun";
    start(0); deal(XBOX, NINTENDO);
    CHECK(rrhk_gun_role_button(0, RRHK_GUN_PAD_FIRE) == SDL_CONTROLLER_BUTTON_A && rrhk_gun_role_button(1, RRHK_GUN_PAD_FIRE) == SDL_CONTROLLER_BUTTON_B);
    CHECK(rrhk_gun_role_button(1, RRHK_GUN_PAD_AUX) == SDL_CONTROLLER_BUTTON_A && rrhk_gun_role_button(1, RRHK_GUN_PAD_RELOAD) == SDL_CONTROLLER_BUTTON_X);
    CHECK(rrhk_gun_role_button(1, RRHK_GUN_PAD_PRECISE) == SDL_CONTROLLER_BUTTON_LEFTSHOULDER);
    CHECK(rr_ini_set(gun_page, L"pad_aux", L"10", ui->ini_file));      /* bound before: every gun button is as it was */
    start(0);
    CHECK(rrhk_gun_role_button(1, RRHK_GUN_PAD_FIRE) == SDL_CONTROLLER_BUTTON_A && rrhk_gun_role_button(1, RRHK_GUN_PAD_AUX) == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER);
    CHECK(rr_ini_set(gun_page, L"pad_aux", L"-1000000", ui->ini_file));
    start(0); deal(NINTENDO, XBOX);
    CHECK(rrhk_gun_buttons_theirs() == ((1u << RRHK_GUN_PAD_FIRE) | (1u << RRHK_GUN_PAD_AUX) | (1u << RRHK_GUN_PAD_SECONDARY) | (1u << RRHK_GUN_PAD_RELOAD)));
    CHECK(ui->pointer_pad[RRHK_GUN_PAD_FIRE] == SDL_CONTROLLER_BUTTON_B && rrhk_gun_role_button(1, RRHK_GUN_PAD_FIRE) == SDL_CONTROLLER_BUTTON_B);
}

static int named(int vendor, int product, char driver, int data, SDL_GameControllerType type, const char *mapping, bool labels) {
    SDL_JoystickGUID guid;
    SDL_zero(guid);
    guid.data[0] = 3; guid.data[4] = (Uint8)vendor; guid.data[5] = (Uint8)(vendor >> 8); guid.data[8] = (Uint8)product; guid.data[9] = (Uint8)(product >> 8);
    guid.data[14] = (Uint8)driver; guid.data[15] = (Uint8)data;
    return rrhk_pad_letters_of(guid, type, "a pad", mapping, labels);
}
static void which_pads(void) {
    const SDL_GameControllerType pro = SDL_CONTROLLER_TYPE_NINTENDO_SWITCH_PRO, none = SDL_CONTROLLER_TYPE_UNKNOWN;
    const char *plain = "03,*,a:b0,b:b1,", *by_letter = "03,8BitDo SN30 Pro,a:b0,hint:SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,",
               *by_place = "03,8BitDo SN30 Pro,a:b1,hint:!SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,";
    CHECK(named(0x057e, 0x2009, 'h', 3, pro, plain, true) == RRHK_LETTERS_NINTENDO && named(0x057e, 0x2009, 'h', 3, pro, plain, false) == RRHK_LETTERS_XBOX);
    CHECK(named(0x0f0d, 0x00c1, 'h', 0, pro, plain, true) == RRHK_LETTERS_NINTENDO);                       /* another maker's Switch pad */
    CHECK(named(0x057e, 0x2008, 'h', 0, SDL_CONTROLLER_TYPE_NINTENDO_SWITCH_JOYCON_PAIR, plain, true) == RRHK_LETTERS_NINTENDO);
    CHECK(named(0x057e, 0x2017, 'h', 11, none, plain, true) == RRHK_LETTERS_NINTENDO);                     /* the online Super Nintendo pad */
    CHECK(named(0x057e, 0x2007, 'h', 9, none, plain, false) == RRHK_LETTERS_NINTENDO);                     /* the NES's: whatever the hint says */
    CHECK(named(0x057e, 0x2019, 'h', 12, none, plain, true) == RRHK_LETTERS_XBOX && named(0x057e, 0x201e, 'h', 13, none, plain, true) == RRHK_LETTERS_XBOX);
    CHECK(named(0x057e, 0x0330, 'h', 131, none, plain, true) == RRHK_LETTERS_NINTENDO && named(0x057e, 0x0306, 'h', 128, none, plain, true) == RRHK_LETTERS_XBOX);
    CHECK(named(0x057e, 0x0337, 'h', 0, none, plain, true) == RRHK_LETTERS_GAMECUBE);
    CHECK(named(0x054c, 0x09cc, 'h', 0, SDL_CONTROLLER_TYPE_PS4, plain, true) == RRHK_LETTERS_XBOX);
    CHECK(named(0x045e, 0x0b12, 'r', 0, SDL_CONTROLLER_TYPE_XBOXONE, plain, true) == RRHK_LETTERS_XBOX);
    CHECK(named(0x2dc8, 0x6101, 0, 0, none, by_letter, true) == RRHK_LETTERS_NINTENDO && named(0x2dc8, 0x6101, 0, 0, none, by_place, false) == RRHK_LETTERS_XBOX);
    CHECK(named(0x2dc8, 0x0650, 0, 0, none, "03,8BitDo M30 Gamepad,a:b0,hint:SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,", true) == RRHK_LETTERS_XBOX);
    CHECK(named(0x0079, 0x1843, 0, 0, none, "03,Nintendo GameCube Controller,a:b1,hint:SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,", true) == RRHK_LETTERS_GAMECUBE);
    CHECK(rrhk_letter_at(RRHK_LETTERS_GAMECUBE, SDL_CONTROLLER_BUTTON_B) == SDL_CONTROLLER_BUTTON_X && rrhk_letter_at(RRHK_LETTERS_GAMECUBE, SDL_CONTROLLER_BUTTON_Y) == SDL_CONTROLLER_BUTTON_Y);
    CHECK(rrhk_letter_at(RRHK_LETTERS_NINTENDO, SDL_CONTROLLER_BUTTON_START) == SDL_CONTROLLER_BUTTON_START && rrhk_letter_at(RRHK_LETTERS_NINTENDO, -1) == -1);
}

/* The start of a game on a computer, in the order of rrhk_main: the preferences, the combinations, the « Key » rows, then the pads. */
enum { KEY_1 = 8, KEY_2, KEY_3, KEY_4, COMPUTER_ACTIONS };
static void computer_start(const RrhkMachine *m, int first, int second) {
    rrhk_bind(m); rrhk_load_bindings(); rrhk_options_init(m->ini_section); rrhk_key_rows_settle();
    deal(first, second);
}
static void key_rows(void) {
    static const RrhkAction table[COMPUTER_ACTIONS] = {
        {"Fire", L"A", 1, RRHK_FACE, 0, {0}, BOTH(A)}, {"Fire 2", L"B", 2, RRHK_FACE, 0, {0}, BOTH(B)}, REST,
        RRHK_KEY_ROW_(1, KEY_1, SDL_CONTROLLER_BUTTON_X), RRHK_KEY_ROW_(2, KEY_1, SDL_CONTROLLER_BUTTON_Y),
        RRHK_KEY_ROW_(3, KEY_1, SDL_CONTROLLER_BUTTON_LEFTSHOULDER), RRHK_KEY_ROW_(4, KEY_1, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)};
    RrhkUi *ui = rrhk_ui();
    RrhkMachine computer = machine[0];
    computer.ini_section = L"PlacedPC";
    computer.actions = table; computer.action_count = COMPUTER_ACTIONS; computer.key_rows = KEY_1 + 1;
    computer.start = 3; computer.up = 4; computer.down = 5; computer.left = 6; computer.right = 7;
    computer_start(&computer, XBOX, NINTENDO);
    CHECK((int)ui->buttons[0][KEY_1] == SDL_CONTROLLER_BUTTON_X && (int)ui->buttons[0][KEY_2] == SDL_CONTROLLER_BUTTON_Y);
    CHECK((int)ui->buttons[0][KEY_3] == -1 && (int)ui->buttons[0][KEY_4] == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER);      /* L1 is a control of the machine */
    CHECK((int)ui->buttons[1][KEY_1] == SDL_CONTROLLER_BUTTON_Y && (int)ui->buttons[1][KEY_2] == SDL_CONTROLLER_BUTTON_X);
    /* quick save on Select + X: the row that stands on the letter X of the pad in hand has no button, the other keeps its own */
    wchar_t value[16];
    swprintf(value, 16, L"%d", 1 << SDL_CONTROLLER_BUTTON_BACK | 1 << SDL_CONTROLLER_BUTTON_X);
    CHECK(rr_ini_set(L"PlacedPC.Options", L"quick_save_pad", value, ui->ini_file));
    computer_start(&computer, XBOX, -1);
    CHECK(rrhk_combo_buttons() >> SDL_CONTROLLER_BUTTON_X & 1u);
    CHECK((int)ui->buttons[0][KEY_1] == -1 && (int)ui->buttons[0][KEY_2] == SDL_CONTROLLER_BUTTON_Y);
    deal(XBOX, -1);                                         /* plugged again */
    CHECK((int)ui->buttons[0][KEY_1] == -1);
    deal(NINTENDO, XBOX);                                   /* another pad in hand: its letter X is at the top, the place of « Key 2 » */
    CHECK((int)ui->buttons[0][KEY_1] == SDL_CONTROLLER_BUTTON_Y && (int)ui->buttons[0][KEY_2] == -1);
    CHECK((int)ui->buttons[1][KEY_1] == SDL_CONTROLLER_BUTTON_X);      /* the combinations are player 1's */
    computer_start(&computer, NINTENDO, -1);
    CHECK((int)ui->buttons[0][KEY_1] == SDL_CONTROLLER_BUTTON_Y && (int)ui->buttons[0][KEY_2] == -1);
    /* a fire button moved: the page is the player's, and a row that was dropped is not written as the player's choice */
    computer_start(&computer, XBOX, -1);
    rrhk_assign(0, 0, true, SDL_CONTROLLER_BUTTON_B);
    CHECK(rr_ini_int(L"PlacedPC.Gamepad.Player1", L"Key1", MISSING, ui->ini_file) == MISSING && rr_ini_int(L"PlacedPC.Gamepad.Player1", L"Key2", MISSING, ui->ini_file) == MISSING);
    computer_start(&computer, XBOX, -1);
    CHECK((int)ui->buttons[0][KEY_1] == -1 && (int)ui->buttons[0][KEY_2] == SDL_CONTROLLER_BUTTON_Y);
    /* what the player binds there stays, in this run already */
    rrhk_assign(0, KEY_1, true, SDL_CONTROLLER_BUTTON_X);
    deal(XBOX, -1);
    CHECK((int)ui->buttons[0][KEY_1] == SDL_CONTROLLER_BUTTON_X);
    computer_start(&computer, XBOX, -1);
    CHECK((int)ui->buttons[0][KEY_1] == SDL_CONTROLLER_BUTTON_X);
    /* Restore defaults brings the combinations back too: nothing uses X any more */
    ui->player = 0; ui->gamepad_page = 1;
    rrhk_restore_page();
    CHECK((int)ui->buttons[0][KEY_1] == SDL_CONTROLLER_BUTTON_X);
}

int main(int argc, char **argv) {
    SDL_SetMainReady();
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMECONTROLLER) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
    for (int m = 0; m <= SIX; ++m) {
        machine[m] = *rrhk_adapter();
        machine[m].ini_section = L"Placed";
        if (m == SIX) continue;
        machine[m].second_pad_page = NULL; machine[m].on_second_pad_page = false;
        machine[m].actions = m ? kept : moved; machine[m].action_count = ACTIONS;
        machine[m].start = 5; machine[m].up = 6; machine[m].down = 7; machine[m].left = 8; machine[m].right = 9;
        machine[m].host_pause = machine[m].host_media = 0; machine[m].combo_actions = 0;
    }
    untouched(); bound_before(); bound_now(); drawn_pad(); six(); cps_pages(); key_rows(); sony_signs(argc > 1 ? argv[1] : NULL); gun(); which_pads();
    rrhk_close_pads();
    for (int k = 0; k < PADS_MADE; ++k) if (handle[k]) SDL_JoystickClose(handle[k]);
    SDL_Quit();
    printf("%s: buttons by place, %d failure(s)\n", failures ? "FAIL" : "PASS", failures);
    return failures ? 1 : 0;
}
