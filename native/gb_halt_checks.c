/* Authored scenarios: the halted fast-forward of the converter's runtime against its exact reference, four cycles at a time
 * (gameboy_runtime.adapt_halt_four_cycles). No original cartridge bytes or assets.
 *
 * A program that waits in HALT (`EI` or `DI`, then `HALT ; NOP ; clear IF ; JR` back to the HALT) runs in short slices of random length
 * (gb_run_cycles with a budget) on random video memory, sprites, scroll, window and palettes, with an interrupt source that wakes the CPU
 * on a different PPU event in each variant: vertical blank, the HBlank source (the end of mode 3, the event the bound must not skip), the
 * OAM source, and LYC. After every slice a digest of the whole state is written to the trace file given as the argument: the context, the
 * memory blocks, the whole PPU and the sound unit's registers (not the lazy bookkeeping of its scheduling), and, in two further columns, the
 * count and the hash of the samples handed out so far.
 *
 * tools/gameboy_halt_selftest.py builds the runtime twice, with the fast-forward and as the reference, runs this on both and compares the
 * traces line by line: the state must be the same after every slice. ppu_tick is wrapped (the link option --wrap=ppu_tick) to count the long
 * steps, which the reference never takes, and to see the dot at which an interrupt is requested (lyc_checks). */
#include "gb_state_compare.h"

static uint8_t rom_image[0x8000];

/* The interpreter runs the one instruction of the program, as the debug step of the runtime does. */
void gb_dispatch(GBContext* ctx, uint16_t addr) {
    const uint8_t saved = ctx->single_step_mode;
    ctx->single_step_mode = 1;
    gb_interpret(ctx, addr);
    ctx->single_step_mode = saved;
}

static GBContext* counted;
static unsigned long long mode3_long_steps, mode3_dots_in_long_steps, other_long_steps;
static GBContext* lyc_watched;                        /* lyc_checks: the console whose STAT interrupt is watched */
static unsigned lyc_line, lyc_requests, lyc_wakes;
static int lyc_awaits_wake;
void __real_ppu_tick(GBPPU* ppu, GBContext* ctx, uint32_t cycles);
void __wrap_ppu_tick(GBPPU* ppu, GBContext* ctx, uint32_t cycles) {
    if (ctx == counted && cycles > 24u) {            /* longer than any instruction or interrupt dispatch: a halted step */
        if (ppu->mode == PPU_MODE_DRAW) { ++mode3_long_steps; mode3_dots_in_long_steps += cycles; }
        else ++other_long_steps;
    }
    if (ctx != lyc_watched) { __real_ppu_tick(ppu, ctx, cycles); return; }
    if (lyc_awaits_wake) {                           /* the first step after the request: the CPU already runs, still at that dot */
        assert(!ctx->halted && ppu->scanline == lyc_line && ppu->mode_cycles >= 4u && ppu->mode_cycles < 8u);
        lyc_awaits_wake = 0; ++lyc_wakes;
    }
    const unsigned before = ctx->io[0x0F] & 0x02u;
    __real_ppu_tick(ppu, ctx, cycles);
    if (!before && (ctx->io[0x0F] & 0x02u)) {
        assert(ppu->scanline == lyc_line && ppu->ly == lyc_line);
        assert(ppu->mode == PPU_MODE_OAM && ppu->visible_mode == PPU_MODE_OAM);
        assert(ppu->mode_cycles >= 4u && ppu->mode_cycles < 8u);      /* dot 4, seen at the end of a four-cycle step */
        assert(ppu->stat & 0x04u);                                    /* and the equality shows in STAT */
        assert(ctx->halted);
        lyc_awaits_wake = 1; ++lyc_requests;
    }
}

static void build_rom(unsigned ime) {
    memset(rom_image, 0, sizeof rom_image);
    rom_image[0x40] = 0xD9; rom_image[0x48] = 0xD9;                       /* RETI at the vertical blank and STAT vectors */
    const uint8_t program[] = {ime ? 0xFB : 0xF3, 0x76, 0x00, 0xAF, 0xE0, 0x0F, 0x18, 0xF9};   /* EI/DI ; HALT ; NOP ; XOR A ; LDH (IF),A ; JR HALT */
    memcpy(rom_image + 0x150, program, sizeof program);
}

/* The video setup of a variant: it only depends on the variant number. */
static GBContext* make(unsigned variant) {
    seed = 0x2468ace1u + variant * 7919u;
    const unsigned ime = (variant >> 3) & 1u;
    build_rom(ime);
    GBContext* ctx = gb_context_create(NULL);
    assert(ctx && gb_context_load_rom(ctx, rom_image, sizeof rom_image));
    ctx->callbacks.on_audio_sample = on_audio;
    audio_owner[0] = ctx;
    static const struct { uint16_t reg; uint8_t value; } sound[] = {{0xFF26, 0x80}, {0xFF24, 0x77}, {0xFF25, 0xFF}, {0xFF12, 0xF3}, {0xFF17, 0xB3}};
    for (unsigned i = 0; i < sizeof sound / sizeof *sound; ++i) gb_write8(ctx, sound[i].reg, sound[i].value);
    gb_write8(ctx, 0xFF13, (uint8_t)rnd()); gb_write8(ctx, 0xFF14, 0x80 | (rnd() & 7u));   /* a square channel playing */
    gb_write8(ctx, 0xFF40, 0x00);                                          /* screen off while video memory is filled */
    for (unsigned i = 0; i < 0x2000; ++i) ctx->vram[i] = (uint8_t)rnd();
    for (unsigned i = 0; i < 40; ++i) {
        ctx->oam[i * 4 + 0] = (uint8_t)(16 + rnd() % 150);                 /* Y: mostly visible lines */
        ctx->oam[i * 4 + 1] = (uint8_t)(rnd() % 168);                      /* X */
        ctx->oam[i * 4 + 2] = (uint8_t)rnd();
        ctx->oam[i * 4 + 3] = (uint8_t)(rnd() & 0xF0u);
    }
    gb_write8(ctx, 0xFF42, (uint8_t)rnd()); gb_write8(ctx, 0xFF43, (uint8_t)rnd());
    gb_write8(ctx, 0xFF4A, (uint8_t)(rnd() % 144)); gb_write8(ctx, 0xFF4B, (uint8_t)(rnd() % 167));
    gb_write8(ctx, 0xFF47, (uint8_t)rnd()); gb_write8(ctx, 0xFF48, (uint8_t)rnd()); gb_write8(ctx, 0xFF49, (uint8_t)rnd());
    gb_write8(ctx, 0xFF45, (uint8_t)(rnd() % 154));                        /* LYC */
    static const uint8_t stat_sources[] = {0x00, 0x08, 0x20, 0x40, 0x48, 0x60};
    gb_write8(ctx, 0xFF41, stat_sources[variant % 6u]);
    gb_write8(ctx, 0xFFFF, (variant % 6u) ? 0x03 : 0x01);                  /* vertical blank, and STAT for the sources */
    gb_write8(ctx, 0xFF40, (uint8_t)(0x80u | (rnd() & 0x7Fu)));            /* screen on, random layers, sizes and maps */
    gb_write8(ctx, 0xFF0F, 0x00);
    gb_tick(ctx, 4u * (rnd() % 114u));                                     /* a random place on the line, on a machine-cycle boundary */
    ctx->pc = 0x150;
    ctx->halted = 0; ctx->ime = 0; ctx->ime_pending = 0;
    return ctx;
}

static uint64_t fnv(uint64_t hash, const void* data, size_t size) {
    const unsigned char* bytes = (const unsigned char*)data;
    for (size_t i = 0; i < size; ++i) hash = (hash ^ bytes[i]) * 1099511628211ull;
    return hash;
}

/* A digest of everything that is the state of the console: the context without its allocation addresses and the lazy audio bookkeeping,
 * the memory blocks, the PPU, and the registers of the sound unit. */
static uint64_t digest(GBContext* ctx) {
    GBContext copy;
    memcpy(&copy, ctx, sizeof copy);
    copy.ppu = NULL; copy.apu = NULL; copy.wram = NULL; copy.vram = NULL; copy.oam = NULL; copy.hram = NULL; copy.io = NULL;
    copy.rom = NULL; copy.eram = NULL; copy.data_mod_state = NULL;
    /* Addresses of this process, not state (the two builds are two programs). */
    memset(&copy.callbacks, 0, sizeof copy.callbacks);
    copy.port_state = NULL; copy.host_configuration_path = NULL;
    memset(&copy.host_configuration_contract, 0, sizeof copy.host_configuration_contract);
    copy.audio_pending_cpu_cycles = 0; copy.audio_cycles_until_event = 0; copy.audio_pending_old_div = 0;
    copy.audio_pending_system_cycle_remainder = 0; copy.audio_pending_double_speed = 0;
    uint64_t hash = 1469598103934665603ull;
    hash = fnv(hash, &copy, sizeof copy);
    hash = fnv(hash, ctx->wram, 0x1000u * 8u);
    hash = fnv(hash, ctx->vram, 0x2000u * 2u);
    hash = fnv(hash, ctx->oam, 0xA0u);
    hash = fnv(hash, ctx->hram, 0x7Fu);
    hash = fnv(hash, ctx->io, 0x80u + 1u);
    hash = fnv(hash, ctx->ppu, sizeof(GBPPU));
    for (uint16_t reg = 0xFF10; reg <= 0xFF3F; ++reg) { const uint8_t value = gb_read8(ctx, reg); hash = fnv(hash, &value, 1); }
    return hash;
}

/* EI and the interrupt dispatch (the delayed EI of 1.6.7, found by the review of the change):
 *  1. EI executed while IME was already on, with an interrupt pending at once: the flag it armed must not switch IME back on in the middle of
 *     the dispatch (a nested interrupt inside the handler); on the console that EI does nothing.
 *  2. EI ; HALT with an interrupt already pending and IME off before the EI: not the HALT bug. The interrupt is taken once, after the HALT, the
 *     handler runs once and the stack is balanced. With the HALT bug the first instruction of the handler runs twice and a handler that begins
 *     with PUSH AF unbalances the stack.
 * Counted in the summary; any failure stops the program. */
static void interrupt_rom(void) {
    memset(rom_image, 0, sizeof rom_image);
    static const uint8_t handler[] = {0xF5, 0xFA, 0x00, 0xC1, 0x3C, 0xEA, 0x00, 0xC1, 0xF1, 0xD9};   /* PUSH AF ; LD A,(C100) ; INC A ; LD (C100),A ; POP AF ; RETI */
    memcpy(rom_image + 0x40, handler, sizeof handler);
    static const uint8_t program[] = {0xFB, 0x76, 0x00, 0x18, 0xFE};   /* EI ; HALT ; NOP ; JR $ */
    memcpy(rom_image + 0x150, program, sizeof program);
}

static GBContext* interrupt_context(void) {
    interrupt_rom();
    GBContext* ctx = gb_context_create(NULL);
    assert(ctx && gb_context_load_rom(ctx, rom_image, sizeof rom_image));
    gb_write8(ctx, 0xFF40, 0x00);                          /* screen off: nothing else raises a flag */
    gb_write8(ctx, 0xFFFF, 0x01);                          /* vertical blank */
    gb_write8(ctx, 0xFF0F, 0x01);                          /* and it is already pending */
    gb_write8(ctx, 0xC100, 0x00);
    ctx->sp = 0xFFFE; ctx->pc = 0x150;
    ctx->ime = 0; ctx->ime_pending = 0; ctx->halted = 0; ctx->halt_bug = 0;
    return ctx;
}

static unsigned ei_and_halt_checks(void) {
    unsigned done = 0;
    {   /* 1. the dispatch clears the armed flag together with IME */
        GBContext* ctx = interrupt_context();
        ctx->ime = 1; ctx->ime_pending = 2;
        gb_handle_interrupts(ctx);
        assert(ctx->ime == 0 && ctx->ime_pending == 0);
        assert(ctx->pc == 0x40 && ctx->sp == 0xFFFC);
        gb_context_destroy(ctx); ++done;
    }
    {   /* 2. EI ; HALT, the interrupt already pending */
        GBContext* ctx = interrupt_context();
        gb_run_cycles(ctx, 600);
        assert(ctx->halt_bug == 0);
        assert(gb_read8(ctx, 0xC100) == 1);                 /* the handler ran once */
        assert(ctx->sp == 0xFFFE);                          /* and left the stack as it found it */
        assert(ctx->ime == 1);                              /* RETI */
        assert(ctx->pc >= 0x152 && ctx->pc <= 0x155);       /* back after the HALT, in the NOP / JR loop */
        gb_context_destroy(ctx); ++done;
    }
    {   /* the same with IME already on before the EI: the interrupt is taken right away and once */
        GBContext* ctx = interrupt_context();
        ctx->ime = 1;
        gb_run_cycles(ctx, 600);
        assert(gb_read8(ctx, 0xC100) == 1 && ctx->sp == 0xFFFE && ctx->halt_bug == 0);
        gb_context_destroy(ctx); ++done;
    }
    return done;
}

/* The LY=LYC interrupt of a visible line (gameboy_hardware.adapt_lyc_interrupt, gameboy_runtime.adapt_halt_line_start): requested at dot 4 of the
 * line, in mode 2, once a frame, and it wakes a CPU that waits in HALT there and not later. With IME (the handler is a RETI) and without, the
 * program started after four different delays. The checks are in __wrap_ppu_tick. Returns the interrupts seen. */
static unsigned lyc_checks(void) {
    static const uint8_t lines[] = {1, 2, 15, 88, 142, 143};
    unsigned seen = 0;
    for (unsigned i = 0; i < sizeof lines; ++i) {
        for (unsigned ime = 0; ime < 2; ++ime) {
            for (unsigned offset = 0; offset < 4; ++offset) {
                const unsigned frames = 3;
                build_rom(ime);
                GBContext* ctx = gb_context_create(NULL);
                assert(ctx && gb_context_load_rom(ctx, rom_image, sizeof rom_image));
                gb_write8(ctx, 0xFF40, 0x00);
                gb_write8(ctx, 0xFF45, lines[i]);
                gb_write8(ctx, 0xFF41, 0x40);                      /* the LY=LYC source alone */
                gb_write8(ctx, 0xFFFF, 0x02);                      /* and STAT alone wakes the CPU */
                gb_write8(ctx, 0xFF40, 0x91);
                gb_tick(ctx, 4u * offset);
                gb_write8(ctx, 0xFF0F, 0x00);
                ctx->pc = 0x150; ctx->halted = 0; ctx->ime = 0; ctx->ime_pending = 0;
                lyc_watched = ctx; lyc_line = lines[i]; lyc_requests = lyc_wakes = 0; lyc_awaits_wake = 0;
                for (unsigned frame = 0; frame < frames;) {        /* from the start of the picture to the third vertical blank */
                    gb_run_cycles(ctx, 4096);
                    if (ctx->frame_done) { gb_reset_frame(ctx); ++frame; }
                }
                assert(lyc_requests == frames && lyc_wakes == frames);
                seen += lyc_requests;
                lyc_watched = NULL;
                gb_context_destroy(ctx);
            }
        }
    }
    return seen;
}

int main(int argc, char** argv) {
    const unsigned interrupt_checks = ei_and_halt_checks();
    const unsigned lyc_interrupts = lyc_checks();
    FILE* trace = argc > 1 ? fopen(argv[1], "w") : NULL;
    assert(trace);
    const unsigned variants = 48, frames = 6;
    unsigned long long slices = 0, halted_slices = 0;
    for (unsigned variant = 0; variant < variants; ++variant) {
        audio_hash[0] = 1469598103934665603ull;
        audio_samples[0] = 0;
        GBContext* ctx = make(variant);
        counted = ctx;
        /* Slices of random length, a multiple of four cycles: a wake-up that comes a few cycles late shows at the next slice. */
        for (unsigned long long run = 0; run < (unsigned long long)frames * 70224ull;) {
            const uint32_t slice = 4u * (1u + rnd() % 150u);
            const uint32_t before = ctx->cycles;
            gb_run_cycles(ctx, slice);
            run += ctx->cycles - before;
            const int frame_end = ctx->frame_done != 0;
            gbrt_audio_sync(ctx);
            fprintf(trace, "%u %llu %u %d %016llx %llu %016llx\n", variant, slices, ctx->cycles, frame_end,
                    (unsigned long long)digest(ctx), (unsigned long long)audio_samples[0], (unsigned long long)audio_hash[0]);
            ++slices;
            halted_slices += ctx->halted != 0;
            if (frame_end) gb_reset_frame(ctx);
        }
        counted = NULL;                                                    /* the next console may get this address */
        gb_context_destroy(ctx);
    }
    fclose(trace);
    printf("{\"variants\":%u,\"frames_each\":%u,\"slices\":%llu,\"slices_that_ended_halted\":%llu,"
           "\"long_steps_inside_mode3\":%llu,\"dots_in_those_steps\":%llu,\"long_steps_elsewhere\":%llu,\"ei_and_halt_checks\":%u,\"lyc_interrupts_at_dot_4\":%u}\n",
           variants, frames, slices, halted_slices, mode3_long_steps, mode3_dots_in_long_steps, other_long_steps, interrupt_checks, lyc_interrupts);
    return 0;
}
