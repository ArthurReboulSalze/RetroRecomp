/* YM3438 wrapper over ymfm; see ym_opn.h. The state is written by retrorecomp/ym_opn.py's staged copy of ymfm, whose save keeps the running values. */
#include "ym_opn.h"
#include "ymfm_opn.h"

#include <cstring>
#include <new>
#include <vector>

namespace {

class interface_t : public ymfm::ymfm_interface {
public:
    ym_opn_board board = {};
    uint64_t now = 0, busy_end = 0;
    bool cpu_access = false;                      /* inside a read or a write of a CPU: what MAME puts off */

    void ymfm_sync_mode_write(uint8_t data) override
    {
        if (board.sync && cpu_access) board.sync(board.context, YM_OPN_MODE_WRITE, data);
        else m_engine->engine_mode_write(data);
    }
    void ymfm_sync_check_interrupts() override
    {
        if (board.sync && cpu_access) board.sync(board.context, YM_OPN_CHECK_INTERRUPTS, 0);
        else m_engine->engine_check_interrupts();
    }
    void ymfm_set_timer(uint32_t which, int32_t clocks) override
    {
        if (board.set_timer) board.set_timer(board.context, which & 1, clocks);
    }
    void ymfm_set_busy_end(uint32_t clocks) override { busy_end = now + clocks; }
    bool ymfm_is_busy() override { return now < busy_end; }
    void ymfm_update_irq(bool asserted) override
    {
        if (board.irq) board.irq(board.context, asserted ? 1 : 0);
    }
    void timer_expired(unsigned which) { m_engine->engine_timer_expired(which); }
    void mode_write(uint8_t data) { m_engine->engine_mode_write(data); }
    void check_interrupts() { m_engine->engine_check_interrupts(); }
};

const uint32_t STATE_MAGIC = 0x31504f59u;         /* "YOP1" */

void put(uint8_t *at, uint64_t value, unsigned bytes)
{
    for (unsigned n = 0; n < bytes; ++n) at[n] = (uint8_t)(value >> (8 * n));
}
uint64_t take(const uint8_t *at, unsigned bytes)
{
    uint64_t value = 0;
    for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)at[n] << (8 * n);
    return value;
}
const size_t HEADER = 4 + 8 + 8;

}  // namespace

struct ym_opn {
    interface_t intf;
    ymfm::ym3438 chip;
    std::vector<uint8_t> scratch;                 /* keeps its capacity: a save or a load allocates nothing once the first has run */
    ym_opn() : chip(intf) {}
};

extern "C" {

ym_opn *ym_opn_create(const ym_opn_board *board)
{
    ym_opn *chip = new (std::nothrow) ym_opn();
    if (!chip) return nullptr;
    chip->intf.board = *board;
    chip->chip.reset();
    return chip;
}

void ym_opn_destroy(ym_opn *chip) { delete chip; }

void ym_opn_reset(ym_opn *chip)
{
    chip->intf.busy_end = 0;
    chip->chip.reset();
}

uint8_t ym_opn_read(ym_opn *chip, unsigned offset, uint64_t now)
{
    chip->intf.now = now;
    chip->intf.cpu_access = true;
    const uint8_t value = chip->chip.read(offset & 3);
    chip->intf.cpu_access = false;
    return value;
}

void ym_opn_write(ym_opn *chip, unsigned offset, uint8_t data, uint64_t now)
{
    chip->intf.now = now;
    chip->intf.cpu_access = true;
    chip->chip.write(offset & 3, data);
    chip->intf.cpu_access = false;
}

void ym_opn_timer(ym_opn *chip, unsigned which, uint64_t now)
{
    chip->intf.now = now;
    chip->intf.timer_expired(which & 1);
}

void ym_opn_sync(ym_opn *chip, int kind, uint8_t data)
{
    if (kind == YM_OPN_MODE_WRITE) chip->intf.mode_write(data);
    else chip->intf.check_interrupts();
}

void ym_opn_generate(ym_opn *chip, int32_t *left, int32_t *right)
{
    ymfm::ym3438::output_data output;
    chip->chip.generate(&output, 1);
    *left = output.data[0];
    *right = output.data[1];
}

static void save(ym_opn *chip)
{
    chip->scratch.clear();
    ymfm::ymfm_saved_state state(chip->scratch, true);
    chip->chip.save_restore(state);
}

size_t ym_opn_state_bytes(ym_opn *chip)
{
    save(chip);
    return HEADER + chip->scratch.size();
}

void ym_opn_state_get(ym_opn *chip, uint8_t *block)
{
    save(chip);
    put(block, STATE_MAGIC, 4);
    put(block + 4, chip->intf.now, 8);
    put(block + 12, chip->intf.busy_end, 8);
    std::memcpy(block + HEADER, chip->scratch.data(), chip->scratch.size());
}

int ym_opn_state_set(ym_opn *chip, const uint8_t *block, size_t bytes)
{
    if (bytes != ym_opn_state_bytes(chip) || take(block, 4) != STATE_MAGIC) return 0;
    chip->intf.now = take(block + 4, 8);
    chip->intf.busy_end = take(block + 12, 8);
    chip->scratch.assign(block + HEADER, block + bytes);
    ymfm::ymfm_saved_state state(chip->scratch, false);
    chip->chip.save_restore(state);
    return 1;
}

void ym_opn_timers_set(ym_opn_timers *timers, unsigned which, int32_t clocks, uint64_t now)
{
    which &= 1;
    timers->running[which] = clocks >= 0;
    timers->due[which] = clocks >= 0 ? now + (uint32_t)clocks : 0;
}

void ym_opn_timers_run(ym_opn_timers *timers, ym_opn *chip, uint64_t now, uint64_t *current)
{
    for (;;) {
        int next = -1;
        for (int which = 0; which < 2; ++which)
            if (timers->running[which] && timers->due[which] <= now && (next < 0 || timers->due[which] < timers->due[next])) next = which;
        if (next < 0) break;
        *current = timers->due[next];             /* the clock the board's set_timer callback reads */
        timers->running[next] = 0;
        ym_opn_timer(chip, (unsigned)next, *current);
    }
    *current = now;
}

}  // extern "C"
