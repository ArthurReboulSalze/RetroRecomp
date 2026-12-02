/* tools/cdi_translate_selftest.py (Retro-Recomp's own code, MIT; never in a game): included after the machine's private structure. Every region of the program is one
 * instruction; each is run on many random states of the machine, through the dispatch of a game, and checked by cdi_regions_check.inc. */

static uint64_t rr_seed;
static uint32_t rr_random(void) {
    rr_seed ^= rr_seed << 13;
    rr_seed ^= rr_seed >> 7;
    rr_seed ^= rr_seed << 17;
    return (uint32_t)(rr_seed >> 16);
}

/* Addresses as programs have them, and as they do not: at the ends of a bank, odd, of a device, of the chip's own registers, beyond the 24 bits. */
static uint32_t rr_random_address(void) {
    static const uint32_t banks[4] = {0, 0x200000, 0x400000, 0x200000};
    const uint32_t r = rr_random(), bank = banks[r & 3];
    if (r & 0x1f00) return bank + 0x4000 + (rr_random() & 0x6fffe);
    switch (r >> 13 & 7) {
    case 0: return bank + (rr_random() & 0x7ffff);
    case 1: return bank + 0x7ffe0 + (rr_random() & 0x3f);
    case 2: return bank + (rr_random() & 0x1f) - 8;
    case 3: return 0x300000 + (rr_random() & 0x3fff);
    case 4: return 0x80000000u + (rr_random() & 0xfffff);
    case 5: return rr_random();
    case 6: return 0x01000000u + (rr_random() & 0xfffff);
    default: return bank + 0x1001 + 2 * (rr_random() & 0xfff);
    }
}

/* For each region: how many of its states ran it. Returns the regions that never ran. */
int rr_cdi_translate_check(cdi *m, int states, uint16_t *ran) {
    m68k *const c = &m->cpu;
    int never = 0;
    rr_seed = 0x1234567890abcdefull;
    for (int bank = 0; bank < 2; bank++)
        for (int i = 0; i < RAM_SIZE; i++) m->ram[bank][i] = (uint8_t)(rr_random() >> 5);
    m->boot_reads = 0;
    const m68k start = *c;
    for (int n = 0; n < rr_region_count; n++) {
        const rr_region_code *r = &rr_region_codes[n];
        ran[n] = 0;
        for (int s = 0; s < states; s++) {
            *c = start;
            c->stopped = c->halted = c->trace_pending = c->ipl = c->nmi_pending = 0;
            for (int i = 0; i < 8; i++) {
                const uint32_t v = rr_random();
                /* Small numbers for what indexes, the limits of each size, anything. */
                c->d[i] = v & 3 ? (uint32_t)(int32_t)(int8_t)(v >> 8) : v & 4 ? rr_random() : (v & 8 ? 0x7fffffffu : 0x80000000u) >> (v >> 4 & 3) * 8;
                c->a[i] = rr_random_address();
            }
            c->usp = rr_random_address();
            c->ssp = rr_random_address();
            c->sr = (uint16_t)((rr_random() & 1 ? 0x2000 : 0) | 0x700 | (rr_random() & 31));
            c->pc = (rr_random() & 1 ? 0x200000 : 0) + 0x2000 + (rr_random() & 0x1ffe);
            uint8_t *code = (c->pc < 0x80000 ? m->ram[0] : m->ram[1] - 0x200000) + c->pc, kept[32];
            memcpy(kept, code, sizeof kept);
            memcpy(code, r->bytes, r->size);
            m->vdsc.dcr[0] = (uint16_t)(rr_random() & 1 ? 0x8000 : 0);
            m->vdsc.line = m->vdsc.blank_lines + (int)(rr_random() & 127);
            m->line_clock = 0;
            m->scc.t0 = 0;
            m->scc.prescale = m->scc.tx_busy = m->scc.rx_wait = 0;
            const unsigned long long before = rr_check_regions;
            rr_last[((c->pc >> 1) ^ (c->pc >> 17)) & (RR_HEADS - 1)].pc = 1;
            rr_regions_run(m, m->clock + LINE_CLOCKS);
            ran[n] += rr_check_regions != before;
            memcpy(code, kept, sizeof kept);
        }
        never += !ran[n];
    }
    return never;
}
