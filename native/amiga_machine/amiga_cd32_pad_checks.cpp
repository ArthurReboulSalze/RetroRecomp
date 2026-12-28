// The CD32 pad (rr_amiga_cd32_pad, retrorecomp/amiga_vamiga_ports.py), checked without a game. Original Retro-Recomp code, MIT.
// tools/amiga_cd32_pad_selftest.py authors a slave (its own 68000 program, no ROM) that reads both ports over and over as
// lowlevel.library reads a CD32 pad: pin 6 an output of CIA-A, pin 5 driven low through POTGO, nine reads of pin 9 through POTGOR,
// one clock between two reads; then each port as a joystick (CIA-A's port A, POTGOR). It stores what it read at RESULT. A check,
// never part of a game.
//
//   amiga_cd32_pad_checks SLAVE MODEL PAD MEMORY     (MODEL 0: the Amiga 500, 1: the Amiga 1200; PAD 1: CD32 pads, 0: joysticks;
//                                                    MEMORY: a scratch file for the machine's RAM)
//
// Prints one JSON line; exit status 0 only when every check holds:
//   serial    each port's nine reads: with pads, the seven buttons (blue, red, yellow, green, forward, reverse, play; pressed
//             low), then a high bit and a low bit; with joysticks, nine times the blue button's line (Fire 2), as before;
//   joystick  each port read as a joystick between two serial reads: red on CIA-A's port A (pin 6), blue on POTGOR (pin 9);
//   ports     the two ports hold different buttons and each reads its own;
//   port 1    in the mode that follows the device used last: with pads, each of the five buttons a joystick has not takes the port from the
//             mouse as red does; a button held while the mode changes never stays down, and one still held afterwards is pressed; a state
//             loaded under a mode that keeps one device leaves the port to it, and a button let go never takes the port;
//   replay    with pads, a load of a snapshot taken between two frames (a read may be under way) gives the same reads and digests.
#include "amiga_session.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static const uint32_t RESULT = 0x60000;   // +0 reads done (long), +4 port 2's nine bits, +6 port 1's, +8 CIA-A's port A, +10 POTGOR

static std::vector<uint8_t> read_file(const char *path) {
    std::vector<uint8_t> out;
    FILE *f = fopen(path, "rb");
    if (!f) return out;
    uint8_t buffer[65536];
    size_t n;
    while ((n = fread(buffer, 1, sizeof buffer, f)) > 0) out.insert(out.end(), buffer, buffer + n);
    fclose(f);
    return out;
}

static std::string failures;
static int checked = 0;
static void fail_check(const char *what, long at) {
    if (failures.size() > 2000) return;
    if (!failures.empty()) failures += ",";
    failures += "\"" + std::string(what) + "@" + std::to_string(at) + "\"";
}

struct Reads { uint32_t count; uint16_t port2, port1; uint8_t pra; uint16_t potgor; };

static Reads reads(RrAmigaSession *s, const char *memory) {
    Reads r = {};
    if (!rr_amiga_write_memory(s, memory)) { fprintf(stderr, "memory dump refused\n"); exit(2); }
    const std::vector<uint8_t> ram = read_file(memory);       // chip RAM first: its start and size, then its bytes
    const size_t at = 8 + RESULT;
    if (ram.size() < at + 12) { fprintf(stderr, "short memory dump\n"); exit(2); }
    const uint8_t *p = ram.data() + at;
    r.count = (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3];
    r.port2 = (uint16_t)(p[4] << 8 | p[5]);
    r.port1 = (uint16_t)(p[6] << 8 | p[7]);
    r.pra = p[8];
    r.potgor = (uint16_t)(p[10] << 8 | p[11]);
    return r;
}

// The session's bits of the seven buttons, in the order the pad sends them.
static const unsigned ORDER[7] = {RR_AMIGA_JOY_FIRE2, RR_AMIGA_JOY_FIRE, RR_AMIGA_JOY_YELLOW, RR_AMIGA_JOY_GREEN, RR_AMIGA_JOY_FORWARD,
                                  RR_AMIGA_JOY_REVERSE, RR_AMIGA_JOY_PLAY};

// What the nine reads give: bit i is pin 9's level at read i (1 high).
static uint16_t expected_serial(unsigned bits, bool pad) {
    if (!pad) return (bits & RR_AMIGA_JOY_FIRE2) ? 0 : 0x1FF;
    uint16_t out = 1u << 7;                                   // the high bit after the buttons; the bit after it is low
    for (int i = 0; i < 7; i++)
        if (!(bits & ORDER[i])) out |= (uint16_t)(1u << i);
    return out;
}

// The buttons of pattern k: none, each alone, all, then mixed ones (directions held too: they change nothing here).
static unsigned pattern(int k) {
    if (k == 0) return 0;
    if (k <= 7) return ORDER[k - 1];
    if (k == 8) return 0x7F0 | RR_AMIGA_JOY_FIRE | RR_AMIGA_JOY_FIRE2;
    unsigned x = (unsigned)k * 0x9E3779B1u;
    x ^= x >> 13;
    return (x & 0x7F0) | (x >> 7 & 0x30) | (x >> 20 & 0x0F);
}

int main(int argc, char **argv) {
    if (argc != 5) { fprintf(stderr, "usage: amiga_cd32_pad_checks SLAVE MODEL PAD MEMORY\n"); return 2; }
    const std::vector<uint8_t> slave = read_file(argv[1]);
    const int model = atoi(argv[2]);
    const bool pad = atoi(argv[3]) != 0;
    const char *memory = argv[4];
    if (slave.empty()) { fprintf(stderr, "no slave\n"); return 2; }
    RrAmigaGame game;
    memset(&game, 0, sizeof game);
    game.slave = slave.data(); game.slave_size = (uint32_t)slave.size();
    game.model = model;
#ifndef RR_NO_SESSION     // RR-Chips has no multiplayer; a snapshot is whole there without one
    game.session = 1;
#endif
    char error[512] = {0};
    RrAmigaSession *s = rr_amiga_open(&game, error, sizeof error);
    if (!s) { fprintf(stderr, "open: %s\n", error); return 2; }
    rr_amiga_cd32_pad(s, pad ? 1 : 0);
    rr_amiga_port1_mode(s, RR_AMIGA_PORT1_JOYSTICK);
    auto frames = [&](int n, long at) {
        for (int i = 0; i < n; i++)
            if (rr_amiga_frame(s) != 0) { fprintf(stderr, "frame at pattern %ld: %s\n", at, rr_amiga_error(s)); exit(2); }
    };
    frames(30, -1);                                           // the slave starts and its loop runs
    const int patterns = 40;
    uint32_t last_count = 0;
    for (int k = 0; k < patterns; k++) {
        const unsigned bits2 = pattern(k), bits1 = pattern(patterns - k) ^ 0x7F0;
        rr_amiga_joystick(s, bits2);
        rr_amiga_joystick2(s, bits1);
        frames(2, k);                                         // every read of the second frame began with these buttons held
        const Reads r = reads(s, memory);
        checked++;
        if (r.count <= last_count) fail_check("loop_stopped", k);
        last_count = r.count;
        if ((r.port2 & 0x1FF) != expected_serial(bits2, pad)) fail_check("serial_port2", k);
        if ((r.port1 & 0x1FF) != expected_serial(bits1, pad)) fail_check("serial_port1", k);
        if (!(r.pra & 0x80) != !!(bits2 & RR_AMIGA_JOY_FIRE)) fail_check("joystick_red_port2", k);
        if (!(r.pra & 0x40) != !!(bits1 & RR_AMIGA_JOY_FIRE)) fail_check("joystick_red_port1", k);
        if (!(r.potgor & 0x4000) != !!(bits2 & RR_AMIGA_JOY_FIRE2)) fail_check("joystick_blue_port2", k);
        if (!(r.potgor & 0x0400) != !!(bits1 & RR_AMIGA_JOY_FIRE2)) fail_check("joystick_blue_port1", k);
    }
    // A snapshot between two frames, while the program may be inside a read: the same reads and digests after its load.
    if (pad) {
        rr_amiga_joystick(s, pattern(11));
        rr_amiga_joystick2(s, pattern(12));
        frames(1, 100);
        std::vector<uint8_t> snap(rr_amiga_snap_bound(s));
        const size_t n = rr_amiga_snap_save(s, snap.data(), snap.size());
        if (!n) fail_check("snap_save", 0);
        std::vector<uint64_t> first;
        std::vector<Reads> seen;
        for (int i = 0; i < 4; i++) {
            rr_amiga_joystick(s, pattern(13 + i));
            frames(1, 101 + i);
            first.push_back(rr_amiga_digest(s));
            seen.push_back(reads(s, memory));
        }
        if (!rr_amiga_snap_load(s, snap.data(), n)) fail_check("snap_load", 0);
        for (int i = 0; i < 4; i++) {
            rr_amiga_joystick(s, pattern(13 + i));
            frames(1, 201 + i);
            const Reads r = reads(s, memory);
            if (rr_amiga_digest(s) != first[i]) fail_check("replay_digest", i);
            const Reads &w = seen[i];
            if (r.count != w.count || r.port2 != w.port2 || r.port1 != w.port1 || r.pra != w.pra || r.potgor != w.potgor)
                fail_check("replay_reads", i);
        }
    }
    // Port 1 between the mouse and the second joystick, as the player's « Mouse port » row and a match change it.
    auto port1 = [&](int left, unsigned bits, long at) {
        rr_amiga_mouse(s, 0, 0, left, 0);
        rr_amiga_joystick2(s, bits);
        frames(4, at);                                        // vAmiga shows a mouse button for some frames at least
        return reads(s, memory);
    };
    const auto pressed = [](const Reads &r) { return !(r.pra & 0x40); };       // pin 6: the mouse's left button, the joystick's red
    rr_amiga_joystick(s, 0);
    port1(0, 0, 300);
    rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);
    for (int i = 2; pad && i < 7; i++) {                      // yellow, green, forward, reverse, play: pressed alone after a click
        if (!pressed(port1(1, 0, 310 + i)) || rr_amiga_port1_device(s) != 0) fail_check("click_takes_port1", i);
        port1(0, 0, 320 + i);
        const Reads r = port1(0, ORDER[i], 330 + i);
        if (rr_amiga_port1_device(s) != 1 || (r.port1 & 0x1FF) != expected_serial(ORDER[i], true)) fail_check("cd32_button_takes_port1", i);
        port1(0, 0, 340 + i);
    }
    if (!pressed(port1(1, 0, 400))) fail_check("mouse_button", 0);
    rr_amiga_port1_mode(s, RR_AMIGA_PORT1_JOYSTICK);          // held as the mode changes, let go before the next frame
    if (pressed(port1(0, 0, 401))) fail_check("mouse_button_stays", 1);
    rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);
    rr_amiga_mouse(s, 3, 0, 0, 0);
    if (pressed(port1(0, 0, 402)) || rr_amiga_port1_device(s) != 0) fail_check("mouse_button_stays", 2);
    if (!pressed(port1(0, RR_AMIGA_JOY_FIRE, 403))) fail_check("joystick_button", 0);
    rr_amiga_port1_mode(s, RR_AMIGA_PORT1_MOUSE);
    if (pressed(port1(0, 0, 404))) fail_check("joystick_button_stays", 1);
    rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);
    if (rr_amiga_port1_device(s) != 0) fail_check("follow_keeps_the_device", 0);
    if (pressed(port1(0, RR_AMIGA_JOY_LEFT, 405)) || rr_amiga_port1_device(s) != 1) fail_check("joystick_button_stays", 2);
    port1(0, 0, 406);
    port1(1, 0, 407);
    rr_amiga_port1_mode(s, RR_AMIGA_PORT1_MOUSE);             // still held: pressed for the mode chosen
    if (!pressed(port1(1, 0, 408))) fail_check("held_button_lost", 0);
    // A state loaded under another « Mouse port » than the one it was saved with: the row holds, and nothing stays pressed behind it.
    const std::string state = std::string(memory) + ".state";
    for (int i = 0; i < 4; i++) {                             // the second joystick's red, the mouse's left; a quick state, a rewind's image
        const bool mouse = i & 1, image = i & 2;
        const unsigned red = mouse ? 0 : RR_AMIGA_JOY_FIRE;
        const int kept = mouse ? RR_AMIGA_PORT1_JOYSTICK : RR_AMIGA_PORT1_MOUSE, at = 500 + 10 * i;
        std::vector<uint8_t> snap(rr_amiga_snap_bound(s));
        size_t n = 0;
        auto load = [&] {
            if (image ? !rr_amiga_snap_load(s, snap.data(), n) : rr_amiga_state_load(s, state.c_str(), "abi", "identity")) fail_check("state_load", at);
        };
        rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);
        port1(0, 0, at);
        if (!pressed(port1(mouse, red, at + 1))) fail_check("state_button", at);
        if (image ? !(n = rr_amiga_snap_save(s, snap.data(), snap.size())) : rr_amiga_state_save(s, state.c_str(), "abi", "identity"))
            fail_check("state_save", at);
        port1(0, 0, at + 2);
        load();                                               // under the same row: as it was saved
        if (rr_amiga_port1_device(s) != !mouse || !pressed(port1(mouse, red, at + 3))) fail_check("state_follow", at);
        port1(0, 0, at + 4);
        rr_amiga_port1_mode(s, kept);
        load();
        if (rr_amiga_port1_device(s) != mouse) fail_check("state_takes_port1", at);
        if (pressed(port1(0, 0, at + 5))) fail_check("state_button_stays", at);
        rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);
        if (pressed(port1(0, 0, at + 6)) || rr_amiga_port1_device(s) != mouse) fail_check("state_button_stays", at + 1);
        rr_amiga_port1_mode(s, kept);
        load();
        if (pressed(port1(mouse, red, at + 7))) fail_check("state_button_kept_out", at);
        rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);        // still held when the row lets its device in again: pressed
        if (!pressed(port1(mouse, red, at + 8))) fail_check("state_button_lost", at);
    }
    remove(state.c_str());
    if (pad) {
        rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);
        port1(0, 0, 600);
        port1(0, RR_AMIGA_JOY_PLAY, 601);
        std::vector<uint8_t> snap(rr_amiga_snap_bound(s));
        const size_t n = rr_amiga_snap_save(s, snap.data(), snap.size());
        port1(0, 0, 602);
        rr_amiga_port1_mode(s, RR_AMIGA_PORT1_MOUSE);
        if (!n || !rr_amiga_snap_load(s, snap.data(), n)) fail_check("state_load", 600);
        port1(0, 0, 603);
        rr_amiga_port1_mode(s, RR_AMIGA_PORT1_JOYSTICK);
        if ((port1(0, 0, 604).port1 & 0x1FF) != expected_serial(0, true)) fail_check("state_play_stays", 600);
        // Play let go in the very frame of a click: the port is the mouse's, and the click is seen while it is held.
        rr_amiga_port1_mode(s, RR_AMIGA_PORT1_FOLLOW);
        port1(0, RR_AMIGA_JOY_PLAY, 610);
        if (!pressed(port1(1, 0, 611)) || rr_amiga_port1_device(s) != 0) fail_check("release_takes_port1", 610);
        port1(0, 0, 612);
    }
    printf("{\"model\": %d, \"pad\": %s, \"patterns\": %d, \"reads\": %u, \"failures\": [%s], \"passed\": %s}\n", model,
           pad ? "true" : "false", checked, last_count, failures.c_str(), failures.empty() ? "true" : "false");
    fflush(stdout);
    _Exit(failures.empty() ? 0 : 1);
}
