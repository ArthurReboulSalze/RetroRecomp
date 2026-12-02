/* Checks of native/ym_opn, built by tools/ym_opn_selftest.py. Not part of any game. MIT, Retro-Recomp.
 *
 * 1. The same random register writes give the same samples as the ymfm class driven directly.
 * 2. A chip saved at random times and loaded in a fresh one goes on identically (samples, status, interrupts), and a damaged state is refused.
 * 3. Timers: the periods of the data sheet (A: 144 x (1024 - n) clocks, B: 2304 x (256 - n)), through the callbacks and the counting helper.
 * 4. The put off accesses: nothing happens before ym_opn_sync, the same thing after it. */
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "ym_opn.h"
#include "ymfm_opn.h"

static uint32_t random_state = 2463534242u;
static uint32_t next_random() { random_state ^= random_state << 13; random_state ^= random_state >> 17; return random_state ^= random_state << 5; }

struct Board {
    ym_opn *chip = nullptr;
    ym_opn_timers timers = {{0, 0}, {0, 0}};
    uint64_t current = 0;
    int line = 0;
    std::vector<uint64_t> edges;                  /* clock x 2 + level */
    std::vector<std::pair<int, uint8_t>> deferred;
};
static void on_irq(void *context, int asserted) { Board *b = (Board *)context; b->line = asserted; b->edges.push_back(b->current * 2 + asserted); }
static void on_timer(void *context, unsigned which, int32_t clocks) { Board *b = (Board *)context; ym_opn_timers_set(&b->timers, which, clocks, b->current); }
static void on_sync(void *context, int kind, uint8_t data) { ((Board *)context)->deferred.push_back({kind, data}); }
static ym_opn *create(Board *b, bool deferred) { const ym_opn_board board = {b, on_irq, on_timer, deferred ? on_sync : nullptr}; return b->chip = ym_opn_create(&board); }
static int failures;
static void check(bool right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }

class Plain : public ymfm::ymfm_interface {};
struct Write { unsigned port; uint8_t address, data; };
static Write random_write()
{
    static const uint8_t control[] = {0x22, 0x28, 0x2a, 0x2b, 0x2c};
    const uint32_t r = next_random();
    const unsigned port = r >> 20 & 1;
    const uint8_t address = !port && !(r & 7) ? control[(r >> 4) % 5] : (uint8_t)(0x30 + (r >> 8) % 0x87);
    return {port * 2, address, (uint8_t)(r >> 12)};
}

static void samples_equal()
{
    Plain intf;
    ymfm::ym3438 plain(intf);
    Board b;
    ym_opn *chip = create(&b, false);
    plain.reset();
    long different = 0, audible = 0;
    for (int n = 0; n < 60000; ++n) {
        if (!(next_random() & 3)) {
            const Write w = random_write();
            plain.write(w.port, w.address); plain.write(w.port + 1, w.data);
            ym_opn_write(chip, w.port, w.address, b.current); ym_opn_write(chip, w.port + 1, w.data, b.current);
        }
        ymfm::ym3438::output_data expected;
        plain.generate(&expected, 1);
        int32_t left, right;
        ym_opn_generate(chip, &left, &right);
        b.current += YM_OPN_CLOCKS_PER_SAMPLE;
        different += left != expected.data[0] || right != expected.data[1];
        audible += left != 0;
    }
    printf("samples: %ld different of 60000, %ld audible\n", different, audible);
    check(!different, "the samples are the ymfm class's");
    check(audible > 1000, "the random writes make a sound (control)");
    ym_opn_destroy(chip);
}

static void states()
{
    Board a;
    ym_opn *chip = create(&a, false);
    const size_t bytes = ym_opn_state_bytes(chip);
    std::vector<uint8_t> block(bytes), again(bytes);
    long different = 0, control = 0;
    for (int round = 0; round < 200; ++round) {
        for (int n = 0; n < 100; ++n) {
            if (next_random() & 1) { const Write w = random_write(); ym_opn_write(chip, w.port, w.address, a.current); ym_opn_write(chip, w.port + 1, w.data, a.current); }
            if (!(next_random() & 15)) { ym_opn_write(chip, 0, (uint8_t)(0x24 + next_random() % 4), a.current); ym_opn_write(chip, 1, (uint8_t)next_random(), a.current); }
            int32_t l, r; ym_opn_generate(chip, &l, &r); a.current += YM_OPN_CLOCKS_PER_SAMPLE; ym_opn_timers_run(&a.timers, chip, a.current, &a.current);
        }
        ym_opn_state_get(chip, block.data());
        Board b;
        ym_opn *copy = create(&b, false);
        check(ym_opn_state_set(copy, block.data(), bytes) == 1, "a state is accepted");
        b.timers = a.timers; b.current = a.current; b.line = a.line;
        ym_opn_state_get(copy, again.data());
        check(block == again, "a loaded state is the saved one");
        a.edges.clear();
        for (int n = 0; n < 400; ++n) {
            if (next_random() & 1) {
                const Write w = random_write();
                for (Board *x : {&a, &b}) { ym_opn_write(x->chip, w.port, w.address, x->current); ym_opn_write(x->chip, w.port + 1, w.data, x->current); }
            }
            int32_t l[2], r[2], i = 0;
            for (Board *x : {&a, &b}) {
                ym_opn_generate(x->chip, &l[i], &r[i]); x->current += YM_OPN_CLOCKS_PER_SAMPLE; ym_opn_timers_run(&x->timers, x->chip, x->current, &x->current);
                ++i;
            }
            different += l[0] != l[1] || r[0] != r[1] || ym_opn_read(a.chip, 0, a.current) != ym_opn_read(b.chip, 0, b.current);
        }
        check(a.edges == b.edges && a.line == b.line, "the interrupts go on the same");
        control += a.edges.size();
        ym_opn_destroy(copy);
    }
    printf("states: %zu bytes, %ld different samples after a load, %ld interrupt edges\n", bytes, different, control);
    check(!different, "a loaded chip goes on like the saved one");
    check(control > 10, "the timers raised interrupts (control)");
    block[0] ^= 1;
    check(!ym_opn_state_set(chip, block.data(), bytes), "a damaged state is refused");
    check(!ym_opn_state_set(chip, again.data(), bytes - 1), "a short state is refused");
    ym_opn_destroy(chip);
}

static void timers()
{
    const struct { bool b; unsigned value; } cases[] = {{false, 1023}, {false, 0}, {false, 517}, {true, 255}, {true, 0}, {true, 99}};
    for (const auto &c : cases) {
        Board board;
        ym_opn *chip = create(&board, false);
        auto set = [&](uint8_t address, uint8_t data) { ym_opn_write(chip, 0, address, board.current); ym_opn_write(chip, 1, data, board.current); };
        if (c.b) set(0x26, (uint8_t)c.value);
        else { set(0x24, (uint8_t)(c.value >> 2)); set(0x25, (uint8_t)(c.value & 3)); }
        set(0x27, c.b ? 0x0a : 0x05);                                    /* load and enable the flag */
        const uint64_t period = c.b ? 2304ull * (256 - c.value) : 144ull * (1024 - c.value);
        ym_opn_timers_run(&board.timers, chip, period - 1, &board.current);
        check(!board.line, "no interrupt before the period");
        ym_opn_timers_run(&board.timers, chip, period, &board.current);
        check(board.line && board.edges.back() == period * 2 + 1, "the interrupt at the period");
        check((ym_opn_read(chip, 0, period + 100000) & 3) == (c.b ? 2 : 1), "the timer's flag is in the status");
        set(0x27, c.b ? 0x2a : 0x15);                                    /* clear the flag, keep it running */
        check(!board.line, "the flag cleared drops the line");
        ym_opn_timers_run(&board.timers, chip, period * 2, &board.current);
        check(board.line && board.edges.back() == period * 4 + 1, "the second interrupt one period later");
        set(0x27, 0x00);
        check(!board.timers.running[c.b], "a stopped timer is cancelled");
        ym_opn_destroy(chip);
    }
}

static void deferred()
{
    Board b;
    ym_opn *chip = create(&b, true);
    auto set = [&](uint8_t address, uint8_t data) { ym_opn_write(chip, 0, address, b.current); ym_opn_write(chip, 1, data, b.current); };
    set(0x24, 0xff); set(0x25, 3);
    set(0x27, 0x05);
    check(!b.timers.running[0] && b.deferred.size() == 1 && b.deferred[0] == std::make_pair(int(YM_OPN_MODE_WRITE), uint8_t(5)), "a mode write waits for its synchronisation");
    ym_opn_sync(chip, b.deferred[0].first, b.deferred[0].second);
    check(b.timers.running[0] == 1, "the mode write acts when the board says so");
    ym_opn_timers_run(&b.timers, chip, 144, &b.current);
    check(b.line == 1, "a timer is not put off");
    ym_opn_destroy(chip);
}

int main()
{
    samples_equal();
    states();
    timers();
    deferred();
    printf(failures ? "FAIL %d\n" : "PASS\n", failures);
    return failures ? 1 : 0;
}
