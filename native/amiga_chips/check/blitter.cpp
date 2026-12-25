// The Rust Blitter against vAmiga's, slot by slot, on random blits (MIT). vAmiga is only driven and observed.
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"
#include "rr_amiga_chipset.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
namespace vamiga {
struct RrBlitChecks {
  static constexpr size_t RAM = 512 * 1024;
  Emulator emu; Amiga *amiga; Agnus *agnus; Blitter *b; RrBlitter *rust;
  std::vector<u8> ram, base; uint64_t last_word = 0, slots = 0, blocked = 0;
  static uint32_t next(uint64_t &s) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)(s >> 16); }
  void start() {
    emu.initialize(); emu.set(ConfigScheme::A500_ECS_1MB); emu.set(Opt::MEM_CHIP_RAM, 512); emu.set(Opt::MEM_SLOW_RAM, 0);
    amiga = &emu.rrMain(); agnus = &amiga->agnus; b = &agnus->blitter;
    rust = (RrBlitter *)calloc(1, rr_blitter_size()); rr_blitter_init(rust);
    base.resize(RAM); uint64_t s = 99; for (auto &x : base) x = (u8)next(s);
    ram = base; memcpy(amiga->mem.chip, base.data(), RAM);
  }
  // 0: same. `fault`: a wrong word planted in the Rust side's RAM.
  const char *run(uint64_t seed, int kind, bool fault, char *why) {
    uint64_t s = seed * 0x9e3779b97f4a7c15ull + 0x1234567; for (int i = 0; i < 4; i++) next(s);
    RrBlitRegisters r{};
    r.con0 = (u16)next(s); r.con1 = (u16)(next(s) & 0xf000);
    if (kind == 0) r.con1 |= next(s) & 2;                               // copy
    if (kind == 1) r.con1 |= (next(s) & 6) | (1 + next(s) % 3) << 3;    // fill
    if (kind == 2) r.con1 |= 1 | (next(s) & 0x5e);                      // line
    for (auto &p : r.pointer) p = next(s) & (RAM - 1) & ~1u;
    const bool small = kind == 2 || next(s) & 1;
    for (auto &m : r.modulo) m = (i16)(small ? (int)(next(s) % 256) * 2 - 256 : (int)(next(s) & 0x3ffe) - 0x2000);
    // The pointers stay inside chip RAM: vAmiga does not wrap them, the chip's 19 to 21 address lines do.
    for (auto &p : r.pointer) p = 0x10000 + p % 0x60000 & ~1u;
    r.first_mask = (u16)next(s); r.last_mask = (u16)next(s);
    if (kind == 2 && next(s) & 1) r.first_mask = 0xffff;
    for (auto &d : r.data) d = (u16)next(s);
    if (kind == 2 && next(s) & 1) r.data[0] = 0x8000;
    r.width = kind == 2 ? 2 : (u16)(1 + next(s) % 9); r.height = (u16)(1 + next(s) % (kind == 2 ? 40 : 7));
    // Fills whose words are all 0, or a lone bit that the carry coming in cancels: the zero flag's edge cases.
    if (kind == 1 && next(s) % 8 == 0) { r.con0 = (u16)((r.con0 & 0x700) | 0xf0); r.data[0] = (u16)(next(s) & 1); r.first_mask = r.last_mask = 0xffff; if (next(s) & 1) r.con1 |= 4; if (next(s) & 1) r.width = 1; }
    b->bltcon0 = r.con0; b->bltcon1 = r.con1; b->bltapt = r.pointer[0]; b->bltbpt = r.pointer[1]; b->bltcpt = r.pointer[2]; b->bltdpt = r.pointer[3];
    b->bltamod = r.modulo[0]; b->bltbmod = r.modulo[1]; b->bltcmod = r.modulo[2]; b->bltdmod = r.modulo[3];
    b->bltafwm = r.first_mask; b->bltalwm = r.last_mask; b->bltsizeH = r.width; b->bltsizeV = r.height;
    // The data registers as a program writes them; the words of an earlier blit left in the shifters are not modelled (0).
    b->aold = b->bold = 0; b->bnew = 0;
    b->pokeBLTADAT(r.data[0]); b->pokeBLTBDAT(r.data[1]); b->pokeBLTCDAT(r.data[2]);
    agnus->dmacon = DMAEN | BLTEN; b->prepareBlit(); b->beginBlit(); rr_blitter_init(rust); rr_blitter_start(rust, &r);
    const char *bad = nullptr; u32 last = 0; u16 lastdata = 0;
    for (unsigned slot = 0; b->running && slot < 40000; slot++) {
      const uint32_t bus = next(s); const isize h = agnus->pos.h = bus % 226; const bool granted = (bus >> 16 & 3) != 0;
      agnus->busOwner[h] = granted ? BusOwner::NONE : BusOwner::REFRESH; agnus->busAddr[h] = 0; agnus->busData[h] = 0; agnus->setBLS(false);
      b->serviceEvent(agnus->id[SLOT_BLT]);
      RrBlitSlot o; rr_blitter_slot(rust, ram.data(), RAM, granted, &o); last = o.address; lastdata = o.data; slots++; blocked += !granted;
      const bool used = agnus->busOwner[h] == BusOwner::BLITTER, mine = o.kind >= RR_BLIT_TAKEN; const uint32_t f = rr_blitter_flags(rust);
      if (used != mine) bad = "bus"; else if (o.kind >= RR_BLIT_READ && (agnus->busAddr[h] & (RAM-1)) != (o.address & (RAM-1))) bad = "address";
      else if (o.kind >= RR_BLIT_READ && agnus->busData[h] != o.data) bad = "data"; else if (b->running != !!(f & 1)) bad = "running";
      else if (b->bbusy != !!(f & 2)) bad = "busy";
      if (bad) { snprintf(why, 300, "slot %u kind %u vA(%d %x %04x) rust(%x %04x) run %d%d busy %d%d", slot, o.kind, used, (unsigned)agnus->busAddr[h], agnus->busData[h], o.address, o.data, b->running, f & 1, b->bbusy, !!(f & 2)); break; }
    }
    if (fault) ram[seed % RAM] ^= 1;
    RrBlitRegisters e; rr_blitter_registers(rust, &e); const uint32_t f = rr_blitter_flags(rust); const u32 M = RAM - 1;
    if (!bad && b->bzero != !!(f & 4)) { bad = "zero"; snprintf(why, 300, "va %d", b->bzero); }
    if (!bad && (((b->bltapt ^ e.pointer[0]) | (b->bltbpt ^ e.pointer[1]) | (b->bltcpt ^ e.pointer[2]) | (b->bltdpt ^ e.pointer[3])) & M & ~1u)) { bad = "pointers";
      snprintf(why, 300, "a %x %x b %x %x c %x %x d %x %x", b->bltapt, e.pointer[0], b->bltbpt, e.pointer[1], b->bltcpt, e.pointer[2], b->bltdpt, e.pointer[3]); }
    // vAmiga's microprogram leaves the last word of a fill out when the four channels are on (its own fast blitter fills it): found here, counted apart.
    if (bad && !strcmp(bad, "data") && kind == 1 && (r.con0 & 0xf00) == 0xf00 && !b->running && !(f & 1)) {
      const u16 raw = (u16)(amiga->mem.chip[last & M] << 8 | amiga->mem.chip[(last & M) + 1]); u16 filled = 0; bool carry = r.width == 1 ? r.con1 >> 2 & 1 : false; bool ok = false;
      for (int c0 = 0; c0 < 2 && !ok; c0++) { carry = c0; filled = 0; for (int i = 0; i < 16; i++) { bool x = raw >> i & 1; filled |= (u16)((r.con1 & 16 ? carry ^ x : carry | x) << i); carry ^= x; } ok = filled == lastdata; }
      if (ok) { last_word++; ram[last & M] = amiga->mem.chip[last & M]; ram[(last & M) + 1] = amiga->mem.chip[(last & M) + 1]; bad = nullptr; }
    }
    if (memcmp(ram.data(), amiga->mem.chip, RAM)) { if (!bad) { bad = "memory"; *why = 0; } }
    if (bad) { size_t n = strlen(why); snprintf(why + n, 300, " | con0 %04x con1 %04x %dx%d", r.con0, r.con1, r.width, r.height); }
    if (bad || fault) { ram = base; memcpy(amiga->mem.chip, base.data(), RAM); }
    return bad;
  }
};}
int main(int argc, char **argv) {
  static vamiga::RrBlitChecks c; c.start(); const uint64_t n = argc > 1 ? strtoull(argv[1], 0, 10) : 20000, first = argc > 2 ? strtoull(argv[2], 0, 10) : 0;
  const char *names[] = {"copy", "fill", "line"}; uint64_t differ[3] = {}; char why[700];
  for (int k = 0; k < 3; k++) for (uint64_t i = 0; i < n; i++) { const char *bad = c.run(first + i * 3 + k, k, false, why); if (bad && differ[k]++ < 6) printf("%s %llu: %s, %s\n", names[k], (unsigned long long)i, bad, why); }
  unsigned seen = 0; for (int i = 0; i < 16; i++) seen += c.run(i * 7919 + 5, 0, true, why) != nullptr;
  printf("{\"blits_of_each_kind\":%llu,\"copy_differ\":%llu,\"fill_differ\":%llu,\"line_differ\":%llu,\"slots\":%llu,\"slots_without_bus\":%llu,\"vamiga_last_word_unfilled\":%llu,\"planted_faults_seen\":\"%u of 16\"}\n", (unsigned long long)n, (unsigned long long)differ[0], (unsigned long long)differ[1], (unsigned long long)differ[2], (unsigned long long)c.slots, (unsigned long long)c.blocked, (unsigned long long)c.last_word, seen);
  fflush(stdout); std::_Exit(differ[0] || differ[1] || differ[2] || seen != 16);
}
