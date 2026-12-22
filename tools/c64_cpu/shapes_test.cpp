// The table of shapes (retrorecomp/c64_shapes.py, RRShapes.h) on a fake memory: what it teaches, what it calls reused, what a walk reaches, what a saved copy gives back.
// Built and run by tools/c64_cpu_selftest.py; prints one line per check and exits 1 on the first that fails.
#include <cstdio>
#include <cstdlib>
#include "RRShapes.h"

struct Mem {
    uint8_t ram[65536] = {};
    uint8_t kind = 1;                                   // what the banking maps everywhere, for the test
    uint8_t peek(uint16_t a) { return ram[a]; }
    uint8_t source(uint16_t) { return kind; }
    void put(uint16_t a, std::initializer_list<uint8_t> bytes) { for (uint8_t b : bytes) ram[a++] = b; }
};

static int failures = 0;
#define CHECK(condition, what) do { bool ok_ = (condition); printf("%s: %s\n", ok_ ? "ok" : "FAILED", what); if (!ok_) failures++; } while (0)
using namespace rrshapes;

// the machine's pokes mark the page of an address the table holds
static void poke(Table &t, Mem &m, uint16_t a, uint8_t v) { m.ram[a] = v; if (t.opAt[a]) t.dirty[a >> 8] = 1; }

int main() {
    Mem m;
    Table t;
    // program A at $C000: LDA #$01 ; STA $D020 ; JMP $C000
    m.put(0xC000, {0xA9, 0x01, 0x8D, 0x20, 0xD0, 0x4C, 0x00, 0xC0});
    t.record(0xC000, 0xA9, m); t.record(0xC002, 0x8D, m); t.record(0xC005, 0x4C, m);
    CHECK(t.classify(0xC000, 0xA9, m) == OBSERVED, "an instruction the run taught is observed");
    CHECK(t.classify(0xC003, 0xD0, m) == UNKNOWN, "an address the run never reached is unknown");
    CHECK(t.classify(0xC000, 0xA5, m) == UNKNOWN, "a known address with another opcode is unknown");
    t.record(0xC000, 0x02, m);
    CHECK(t.classify(0xC000, 0x02, m) == UNKNOWN, "an opcode the generator does not write is never taught");

    // a program loaded over it: same first opcode, the rest different
    m.put(0xC000, {0xA9, 0x07, 0xA2, 0x03, 0xCA, 0xD0, 0xFD});
    for (int a : {0xC000, 0xC001, 0xC002, 0xC003, 0xC004, 0xC005, 0xC006}) poke(t, m, (uint16_t)a, m.ram[a]);
    CHECK(t.classify(0xC000, 0xA9, m) == REUSED, "code loaded where another ran is reused, even when one opcode agrees");
    CHECK(t.classify(0xC002, 0xA2, m) == UNKNOWN, "and what it holds that was never seen is unknown");

    // the new program is taught: a second generation; both are known; memory decides
    t.record(0xC000, 0xA9, m); t.record(0xC002, 0xA2, m); t.record(0xC004, 0xCA, m); t.record(0xC005, 0xD0, m);
    CHECK(t.classify(0xC004, 0xCA, m) == OBSERVED, "the second program is observed");
    CHECK(t.classify(0xC000, 0xA9, m) == OBSERVED, "the first opcode belongs to both generations");
    m.put(0xC000, {0xA9, 0x01, 0x8D, 0x20, 0xD0, 0x4C, 0x00, 0xC0});
    for (int a = 0xC000; a < 0xC008; a++) poke(t, m, (uint16_t)a, m.ram[a]);
    CHECK(t.classify(0xC005, 0x4C, m) == OBSERVED, "the first program is back in memory and observed again");
    CHECK(t.classify(0xC004, 0xCA, m) == UNKNOWN || t.classify(0xC004, 0xCA, m) == REUSED, "the second program's opcode no longer counts there");

    // without the mark the cache is stale: the contract is that the machine marks every write to an address of the table
    uint8_t before = (uint8_t)t.classify(0xC005, 0x4C, m);
    m.ram[0xC005] = 0x60;                               // an RTS, written without the mark
    CHECK(t.classify(0xC005, 0x4C, m) == before, "the check waits for the mark (the machine's pokes give it)");
    t.dirty[0xC0] = 1;
    CHECK(t.classify(0xC005, 0x4C, m) == REUSED, "after the mark the page is checked again and no generation holds");
    m.ram[0xC005] = 0x4C; t.dirty[0xC0] = 1;

    // the banking decides what is there: the same page under a ROM is another source
    m.kind = 2;
    CHECK(t.classify(0xC005, 0x4C, m) == OBSERVED, "a change of banking makes the page be checked again, and it still holds");
    m.kind = 1;

    // a program that patches a few of its own opcodes is still the same program: nine places, one patched
    Table p;
    Mem q;
    for (int i = 0; i < 9; i++) q.ram[0x3000 + i * 2] = 0xEA;       // nine NOPs, one every other byte
    for (int i = 0; i < 9; i++) p.record((uint16_t)(0x3000 + i * 2), 0xEA, q);
    q.ram[0x3004] = 0xE8; p.dirty[0x30] = 1;                       // one of them patched to INX
    CHECK(p.classify(0x3000, 0xEA, q) == OBSERVED, "one place in eight patched: still the program the run taught");
    q.ram[0x3006] = 0xE8; p.dirty[0x30] = 1;
    CHECK(p.classify(0x3000, 0xEA, q) == REUSED, "two patched in nine: another program");

    // eight generations at most: the ninth is dropped, counted
    Table full;
    Mem n;
    for (int g = 0; g < 10; g++) {
        n.put(0x1000, {0xA9, (uint8_t)(g + 1)});
        n.ram[0x1010] = (uint8_t)(0xA0 + g);                      // one byte of the page differs in every program
        for (int a : {0x1000, 0x1001, 0x1010}) poke(full, n, (uint16_t)a, n.ram[a]);
        full.record(0x1000, 0xA9, n);
        full.record(0x1010, n.ram[0x1010], n);
    }
    CHECK(full.dropped > 0, "a page that holds more than eight generations drops the rest and counts it");

    // a walk: LDX #$05 ; DEX ; BNE -3 ; JSR $2100 ; RTS  and a subroutine LDA #0 ; RTS ; data after the RTS is not followed
    Table w;
    Mem k;
    k.put(0x2000, {0xA2, 0x05, 0xCA, 0xD0, 0xFD, 0x20, 0x00, 0x21, 0x60, 0xFF, 0xFF});
    k.put(0x2100, {0xA9, 0x00, 0x60, 0xEA, 0xEA});
    w.record(0x2000, 0xA2, k); w.record(0x2100, 0xA9, k);
    w.sweep(k);
    CHECK(w.classify(0x2000, 0xA2, k) == OBSERVED, "what the run taught stays observed after the walk");
    CHECK(w.classify(0x2002, 0xCA, k) == SWEPT, "the walk reaches the next instruction");
    CHECK(w.classify(0x2005, 0x20, k) == SWEPT, "through a branch");
    CHECK(w.classify(0x2008, 0x60, k) == SWEPT, "and past a call");
    CHECK(w.classify(0x2102, 0x60, k) == SWEPT, "and into the subroutine");
    CHECK(w.classify(0x2103, 0xEA, k) == UNKNOWN, "it stops at a return");
    CHECK(w.classify(0x2009, 0xFF, k) == UNKNOWN, "and does not walk into the data after one");

    // saved and loaded back: the same answers
    std::vector<uint8_t> blob = w.save();
    Table back;
    CHECK(back.load(blob.data(), blob.size()), "a saved table loads");
    CHECK(back.classify(0x2002, 0xCA, k) == SWEPT && back.classify(0x2000, 0xA2, k) == OBSERVED && back.classify(0x2103, 0xEA, k) == UNKNOWN, "and answers as the first did");
    std::vector<uint8_t> two = blob;                       // the file of a game holds two tables, one after the other
    two.insert(two.end(), blob.begin(), blob.end());
    CHECK(Table::sizeOf(two.data(), two.size()) == blob.size() && Table::sizeOf(blob.data(), blob.size() - 1) == 0 && Table::sizeOf(blob.data(), 15) == 0, "the first of two tables is found");
    std::vector<uint8_t> broken = blob; broken[3] ^= 1;
    Table refused;
    CHECK(!refused.load(broken.data(), broken.size()), "a table with another magic is refused");
    blob.pop_back();
    CHECK(!refused.load(blob.data(), blob.size()), "a truncated table is refused");
    printf(failures ? "FAILED: %d\n" : "all passed\n", failures);
    return failures ? 1 : 0;
}
