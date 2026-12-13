/* YM3812 wrapper over ymfm; see ym_opl.h. The state is written by retrorecomp/ym_opl.py's staged copy of ymfm, whose save keeps the running values. */
#include "ym_opl.h"
#include "ymfm_opl.h"

#include <cstring>
#include <new>
#include <vector>

namespace {

class interface_t : public ymfm::ymfm_interface {
public:
    uint64_t now = 0, busy_end = 0, due[2] = {0, 0};
    bool running[2] = {false, false};

    void ymfm_set_timer(uint32_t which, int32_t clocks) override
    {
        running[which & 1] = clocks >= 0;
        due[which & 1] = clocks >= 0 ? now + (uint32_t)clocks : 0;
    }
    void ymfm_set_busy_end(uint32_t clocks) override { busy_end = now + clocks; }
    bool ymfm_is_busy() override { return now < busy_end; }
    /* The timers up to the clock of an access, each at its own clock: one that starts again does so from there. Counted by whole samples, a timer that the program
     * starts again at every beat gained half a sample a beat on average: Kitten Kaboodle's music was 0.26 % too fast (13 December 2026). */
    void run(uint64_t to)
    {
        for (;;) {
            int next = -1;
            for (int n = 0; n < 2; ++n) if (running[n] && due[n] <= to && (next < 0 || due[n] < due[next])) next = n;
            if (next < 0) break;
            now = due[next];
            running[next] = false;
            m_engine->engine_timer_expired((uint32_t)next);
        }
        now = to;
    }
};

const size_t OWN = 8 + 2 * (8 + 1);               /* busy_end, the two timers */
void put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) at[n] = (uint8_t)(value >> (8 * n)); }
uint64_t take(const uint8_t *at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)at[n] << (8 * n); return value; }

}  // namespace

struct ym_opl {
    interface_t intf;
    ymfm::ym3812 chip;
    std::vector<uint8_t> scratch;                 /* keeps its capacity */
    ym_opl() : chip(intf) {}
    void save() { scratch.clear(); ymfm::ymfm_saved_state state(scratch, true); chip.save_restore(state); }
};

extern "C" {

ym_opl *ym_opl_create(void)
{
    ym_opl *chip = new (std::nothrow) ym_opl();
    if (chip) chip->chip.reset();
    return chip;
}
void ym_opl_destroy(ym_opl *chip) { delete chip; }
void ym_opl_reset(ym_opl *chip)
{
    for (int n = 0; n < 2; ++n) { chip->intf.running[n] = false; chip->intf.due[n] = 0; }
    chip->intf.now = chip->intf.busy_end = 0;
    chip->chip.reset();
}
uint8_t ym_opl_read(ym_opl *chip, unsigned offset, uint64_t now) { chip->intf.run(now); return chip->chip.read(offset & 1); }
void ym_opl_write(ym_opl *chip, unsigned offset, uint8_t data, uint64_t now) { chip->intf.run(now); chip->chip.write(offset & 1, data); }
int32_t ym_opl_generate(ym_opl *chip)
{
    ymfm::ym3812::output_data output;
    chip->chip.generate(&output, 1);
    return output.data[0];
}

size_t ym_opl_state_bytes(ym_opl *chip) { chip->save(); return OWN + chip->scratch.size(); }
void ym_opl_state_get(ym_opl *chip, uint8_t *block)
{
    chip->save();
    put(block, chip->intf.busy_end, 8);
    for (int n = 0; n < 2; ++n) { put(block + 8 + 9 * n, chip->intf.due[n], 8); put(block + 16 + 9 * n, chip->intf.running[n], 1); }
    std::memcpy(block + OWN, chip->scratch.data(), chip->scratch.size());
}
int ym_opl_state_set(ym_opl *chip, const uint8_t *block, size_t bytes)
{
    if (bytes != ym_opl_state_bytes(chip)) return 0;
    if (block[16] > 1 || block[25] > 1) return 0;
    chip->intf.busy_end = take(block, 8);
    for (int n = 0; n < 2; ++n) { chip->intf.due[n] = take(block + 8 + 9 * n, 8); chip->intf.running[n] = block[16 + 9 * n] != 0; }
    chip->scratch.assign(block + OWN, block + bytes);
    ymfm::ymfm_saved_state state(chip->scratch, false);
    chip->chip.save_restore(state);
    return 1;
}

}  // extern "C"
