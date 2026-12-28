// What the published hardware description says of the Blitter, on small blits (MIT). The comparison with vAmiga is check/blitter.cpp.
#include "test.h"

#include "../src/blitter.h"

using namespace rr_chips;

namespace {

struct Blit {
    Bytes ram = Bytes(0x1000);
    Blitter blitter;

    Slot slot(bool granted = true) { return blitter.slot({ram.data(), ram.size()}, granted); }
    void start(const RrBlitRegisters &registers) { blitter.registers = registers, blitter.start(); }
    // To the blit's end: the slots it took.
    int run() {
        int slots = 0;
        for (; blitter.running(); slots++) slot();
        return slots;
    }
};

RrBlitRegisters copy_a_to_d() {
    RrBlitRegisters r{};
    r.con0 = 0x09f0, r.first_mask = r.last_mask = 0xffff;
    r.pointer[0] = 0x100, r.pointer[3] = 0x200;
    r.width = r.height = 2;
    return r;
}

}  // namespace

TEST(blitter_copies_words_and_moves_the_pointers) {
    Blit blit;
    put(blit.ram, 0x100, {0x1234, 0x5678, 0x9abc, 0xdef0});
    blit.start(copy_a_to_d());
    // Two slots a word, and two for the last write.
    SAME(blit.run(), 10);
    for (uint32_t at = 0; at < 8; at++) SAME(blit.ram[0x200 + at], blit.ram[0x100 + at]);
    SAME(blit.blitter.registers.pointer[0], 0x108);
    SAME(blit.blitter.registers.pointer[3], 0x208);
    CHECK(!blit.blitter.zero());
}

TEST(blitter_shift_carries_bits_into_the_next_word_and_the_masks_cut_the_edges) {
    Blit blit;
    put(blit.ram, 0x100, {0xffff, 0xffff});
    RrBlitRegisters r = copy_a_to_d();
    r.con0 = 0x49f0, r.first_mask = 0x0fff, r.last_mask = 0xff00, r.height = 1;
    blit.start(r), blit.run();
    SAME(word(blit.ram, 0x200), 0x00ff);
    SAME(word(blit.ram, 0x202), 0xfff0);
}

TEST(blitter_fills_between_two_dots_in_the_last_word_too_with_four_channels) {
    for (const uint16_t con0 : {0x09f0, 0x0ff0})
        for (const bool exclusive : {false, true}) {
            Blit blit;
            put(blit.ram, 0x100, Words(4, 0x0110));
            RrBlitRegisters r = copy_a_to_d();
            r.con0 = con0, r.con1 = exclusive ? 0x12 : 0x0a;
            r.pointer[0] = 0x106, r.pointer[1] = 0x300, r.pointer[2] = 0x400, r.pointer[3] = 0x206;
            r.width = 4, r.height = 1;
            blit.start(r), blit.run();
            for (uint32_t n = 0; n < 4; n++) SAME(word(blit.ram, 0x200 + 2 * n), exclusive ? 0x00f0 : 0x01f0);
        }
}

TEST(blitter_copy_of_the_state_resumes_the_same_blit) {
    Blit blit;
    for (uint32_t n = 0; n < blit.ram.size(); n++) blit.ram[n] = static_cast<uint8_t>(n * 37 >> 3);
    RrBlitRegisters r = copy_a_to_d();
    r.con0 = 0x3fca, r.con1 = 0x500a, r.width = 5, r.height = 6;
    for (int n = 0; n < 4; n++) r.pointer[n] = 0x180 + 0x100 * static_cast<uint32_t>(n);
    r.modulo[0] = 4, r.modulo[1] = 6, r.modulo[2] = 8, r.modulo[3] = 2;
    blit.start(r);
    for (int n = 0; n < 37; n++) blit.slot();
    Blit other = blit;
    while (blit.blitter.running()) {
        const Slot one = blit.slot(), two = other.slot();
        CHECK(one.kind == two.kind && one.address == two.address && one.data == two.data);
    }
    CHECK(!other.blitter.running() && blit.ram == other.ram);
}

TEST(blitter_waits_for_a_busy_bus) {
    Blit blit;
    blit.start(copy_a_to_d());
    SAME(blit.slot(false).kind, RR_BLIT_WAITING);
    const Slot slot = blit.slot();
    SAME(slot.kind, RR_BLIT_READ);
    SAME(slot.address, 0x100);
}
