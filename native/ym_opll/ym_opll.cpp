/* YM2413 wrapper over ymfm; see ym_opll.h. The state is written by retrorecomp/ym_opll.py's staged copy of ymfm, whose save keeps the running values. */
#include "ym_opll.h"
#include "ymfm_opl.h"

#include <cstring>
#include <new>
#include <vector>

struct ym_opll {
    ymfm::ymfm_interface intf;                    /* no timer, no interrupt, no memory: the defaults */
    ymfm::ym2413 chip;
    std::vector<uint8_t> scratch;                 /* keeps its capacity */
    std::vector<uint8_t> fresh;                   /* the chip as it starts */
    ym_opll() : chip(intf) {}
    void save() { scratch.clear(); ymfm::ymfm_saved_state state(scratch, true); chip.save_restore(state); }
};

extern "C" {

ym_opll *ym_opll_create(void)
{
    ym_opll *chip = new (std::nothrow) ym_opll();
    if (!chip) return nullptr;
    chip->chip.reset();
    chip->chip.write_address(0);
    chip->save();
    chip->fresh = chip->scratch;
    return chip;
}
void ym_opll_destroy(ym_opll *chip) { delete chip; }
/* ymfm's own reset leaves the phases and the envelope's counter where they were: a machine switched off and on would not start twice the same. */
void ym_opll_reset(ym_opll *chip) { ym_opll_state_set(chip, chip->fresh.data(), chip->fresh.size()); }
void ym_opll_write(ym_opll *chip, unsigned offset, uint8_t data) { chip->chip.write(offset & 1, data); }
void ym_opll_generate(ym_opll *chip, int32_t *melody, int32_t *rhythm)
{
    ymfm::ym2413::output_data output;
    chip->chip.generate(&output, 1);
    *melody = output.data[0];
    *rhythm = output.data[1];
}

size_t ym_opll_state_bytes(ym_opll *chip) { chip->save(); return chip->scratch.size(); }
void ym_opll_state_get(ym_opll *chip, uint8_t *block)
{
    chip->save();
    std::memcpy(block, chip->scratch.data(), chip->scratch.size());
}
int ym_opll_state_set(ym_opll *chip, const uint8_t *block, size_t bytes)
{
    if (bytes != ym_opll_state_bytes(chip)) return 0;
    chip->scratch.assign(block, block + bytes);
    ymfm::ymfm_saved_state state(chip->scratch, false);
    chip->chip.save_restore(state);
    return 1;
}

}  // extern "C"
