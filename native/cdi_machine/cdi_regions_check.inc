/* The checking build (Retro-Recomp's own code, MIT; RR_CDI_CHECK, never in a delivered game): each region that runs is undone and its instructions are run again one at a
 * time by the machine, then the registers, the flags, the program counter, the clocks and the bytes either of them wrote are compared. The machine keeps its own
 * result. tools/cdi_translate_selftest.py runs it on every translated opcode; a game built with it checks whole routes. */

static struct { uint8_t *p; int size; uint8_t old[4], now[4]; } rr_notes[1 << 16];
static int rr_note_count;
unsigned long long rr_check_regions, rr_check_instructions, rr_check_different;

void rr_region_note(uint8_t *p, int size) {
    if (rr_note_count == 1 << 16) { printf("the list of stores is full\n"); exit(9); }
    rr_notes[rr_note_count].p = p;
    rr_notes[rr_note_count].size = size;
    memcpy(rr_notes[rr_note_count++].old, p, (size_t)size);
}

/* What the machine writes while it runs the same instructions: each byte must be one the region wrote too. */
static int rr_unwritten;
static void rr_expect(cdi *m, uint32_t address) {
    const uint32_t a = address & 0xffffff;
    const uint8_t *p = a < 0x80000 ? m->ram[0] + a : a - 0x200000 < 0x80000 ? m->ram[1] + (a - 0x200000) : NULL;
    for (int i = 0; p && i < rr_note_count; i++)
        if (p >= rr_notes[i].p && p < rr_notes[i].p + rr_notes[i].size) return;
    rr_unwritten++;
}
static void rr_check_write8(void *machine, uint32_t address, uint8_t v, int fc) {
    rr_expect(machine, address);
    cpu_write8(machine, address, v, fc);
}
static void rr_check_write16(void *machine, uint32_t address, uint16_t v, int fc) {
    rr_expect(machine, address);
    rr_expect(machine, address + 1);
    cpu_write16(machine, address, v, fc);
}

static void rr_region_check(cdi *m, rr_region *k, const rr_region_code *r, int entry, uint32_t at, uint32_t pc) {
    m68k *const c = &m->cpu;
    const m68k before = *c;
    uint8_t code[256];
    memcpy(code, k->code, r->size < sizeof code ? r->size : sizeof code);
    rr_note_count = 0;
    r->run(k, pc - at, entry);
    const int count = k->spent % RR_CLOCK, spent = k->spent / RR_CLOCK;
    if (!count) {
        /* Left before its first instruction: nothing may have changed. */
        if (memcmp(c->d, before.d, 64) || c->pc != before.pc || c->sr != before.sr || spent || rr_note_count) {
            rr_check_different++;
            printf("DIFFERENT at %06x entry %d: left at once, but something changed\n", pc, (int)at);
        }
        return;
    }
    const m68k mine = *c;
    for (int i = 0; i < rr_note_count; i++) memcpy(rr_notes[i].now, rr_notes[i].p, (size_t)rr_notes[i].size);
    for (int i = rr_note_count - 1; i >= 0; i--) memcpy(rr_notes[i].p, rr_notes[i].old, (size_t)rr_notes[i].size);
    *c = before;
    c->bus.write8 = rr_check_write8;
    c->bus.write16 = rr_check_write16;
    int clocks = 0, faulted = 0;
    rr_unwritten = 0;
    for (int i = 0; i < count; i++) {
        m->wait = 0;
        clocks += m68k_step(c) + m->wait;
        faulted |= c->t_exc;
    }
    c->bus.write8 = before.bus.write8;
    c->bus.write16 = before.bus.write16;
    int bytes = rr_unwritten;
    for (int i = 0; i < rr_note_count; i++) bytes |= memcmp(rr_notes[i].now, rr_notes[i].p, (size_t)rr_notes[i].size) != 0;
    rr_check_regions++;
    rr_check_instructions += (unsigned)count;
    if (memcmp(c->d, mine.d, 64) || c->pc != mine.pc || c->sr != mine.sr || clocks != spent || bytes || faulted) {
        if (rr_check_different++ < 20) {
            printf("DIFFERENT at %06x entry %d: instructions %d, bytes %d, exception %d, clocks %d/%d, pc %06x/%06x, sr %04x/%04x\n", pc, (int)at, count, bytes, faulted,
                   spent, clocks, mine.pc, c->pc, mine.sr, c->sr);
            for (int i = 0; i < 16; i++)
                if (c->d[i] != mine.d[i]) printf("  %c%d %08x/%08x (was %08x)\n", i < 8 ? 'd' : 'a', i & 7, mine.d[i], c->d[i], before.d[i]);
            for (int i = (int)at; i < r->size && i < (int)at + 40; i += 2) printf(" %02x%02x", code[i], code[i + 1]);
            printf("\n");
        }
    }
}
