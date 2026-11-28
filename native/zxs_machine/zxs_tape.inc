/* The ZX Spectrum's tape on the reference runner: a `.tap` loaded on the machine, then the machine saved as the converter's image
 * (« load, then snapshot », docs/ZX_SPECTRUM.md, section 8). MIT, Retro-Recomp; our own code, written from the ROM's documented
 * LD-BYTES routine (0556h: A the flag, IX the address, DE the length, carry set to load) and the standard tape timing (pilot
 * pulses of 2,168 T-states, 8,063 of them before a header and 3,223 before data, sync pulses of 667 and 735, two pulses of
 * 855 for a 0 bit and of 1,710 for a 1). Included once by zxs_reference_main.c; never built into a game.
 *
 * Two ways a block reaches the machine, so that a game's own loader works too:
 * - the flash load: when the ROM's LD-BYTES is entered (its bytes checked at 0556h, in the ROM paged there) and the tape is at a
 *   block's start, the block is copied at once as the routine would have read it (the flag, the bytes, the parity), the
 *   registers and flags it returns with are set, the border it restores is written, interrupts are enabled again (its exit
 *   through 053Fh), and it returns to its caller;
 * - the signal: when code outside the ROM reads port FEh while the tape is stopped at a block, the tape starts playing that
 *   block and the ones after it as EAR edges (bit 6 of port FEh) at the standard timing, with a pause of one second after each
 *   block, until a flash load takes the tape over again or the tape ends.
 *
 * The run ends `settle` frames after the tape's last block was read, at the first interrupt accepted then (the CPU at its
 * handler: neither halted nor just after EI, which the image does not hold), or after `settle` + 250 frames at the first
 * boundary that is neither. The image (--image-out) is the converter's layout (retrorecomp/zxs_build.py, zxs_image); bytes 4-6
 * and 31 (the model, the 16K flag, the joystick, the Fuller box) are kept from the image the run started from.
 *
 * Options: --tape FILE (the .tap's bytes), --image-out FILE, --tape-settle N (frames, 50 by default), --tape-stall N (frames the
 * tape may stay stopped at a block before the run gives up, 3,000 by default). The report gains "tape": the blocks, how many
 * were flash loaded and played, the frame the last one was read at and the frame the image was taken at (or null), and why a
 * load stopped. */

enum { TAPE_PILOT = 2168, TAPE_SYNC1 = 667, TAPE_SYNC2 = 735, TAPE_ZERO = 855, TAPE_ONE = 1710,
       TAPE_HEADER_PULSES = 8063, TAPE_DATA_PULSES = 3223, TAPE_PAUSE = 3500000, TAPE_MAX_BLOCKS = 4096,
       TAPE_GAP = 140000 };                /* about two frames without a read: nobody is listening to the block */
enum { TAPE_STOPPED, TAPE_PILOT_PHASE, TAPE_SYNC1_PHASE, TAPE_SYNC2_PHASE, TAPE_DATA_PHASE, TAPE_PAUSE_PHASE };

static const char *tape_file, *image_out;
static unsigned long tape_settle = 50, tape_stall = 3000;
static uint8_t *tape_data;
static long tape_size;
static uint32_t tape_offset[TAPE_MAX_BLOCKS], tape_length[TAPE_MAX_BLOCKS];
static unsigned tape_blocks, tape_next, tape_flashed, tape_played;
static int tape_phase = TAPE_STOPPED, tape_level;
static uint64_t tape_edge;                  /* the cycle of the signal's next edge */
static uint32_t tape_pulses, tape_bit;      /* pilot pulses left; the data bit being played (byte * 8 + bit), two pulses each */
static int tape_half;                       /* 0: the bit's first pulse next, 1: its second */
static long tape_done_frame = -1, tape_image_frame = -1;
static int tape_wants_more;                 /* the ROM's loader was entered after the last block */
static int tape_waiting = 1;                /* stopped at a block (from the start, and after each flash load) */
static uint64_t tape_wait_from;
static const char *tape_stop = "";
static uint16_t tape_step_pc;               /* the PC of the instruction running (the reference main sets it) */
static uint64_t tape_read_at;               /* the cycle of the signal's last read */

/* The LD-BYTES routine's first bytes (0556h: INC D, EX AF,AF', DEC D, DI, LD A,0Fh, OUT (FEh),A, LD HL,053Fh, PUSH HL). */
static const uint8_t tape_ld_bytes[] = { 0x14, 0x08, 0x15, 0xF3, 0x3E, 0x0F, 0xD3, 0xFE, 0x21, 0x3F, 0x05, 0xE5 };

static int tape_option(const char *a, const char *v)
{
    if (!strcmp(a, "--tape")) tape_file = v;
    else if (!strcmp(a, "--image-out")) image_out = v;
    else if (!strcmp(a, "--tape-settle")) tape_settle = strtoul(v, NULL, 10);
    else if (!strcmp(a, "--tape-stall")) tape_stall = strtoul(v, NULL, 10);
    else return 0;
    return 1;
}

/* Reads the .tap: blocks of a 16-bit length and that many bytes (the flag, the data, the parity). Exits 2 on a damaged file. */
static void tape_open(void)
{
    if (!tape_file) return;
    FILE *f = fopen(tape_file, "rb");
    if (!f) { fprintf(stderr, "cannot open %s\n", tape_file); exit(2); }
    fseek(f, 0, SEEK_END);
    tape_size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (tape_size <= 0 || tape_size > 0x400000 || !(tape_data = (uint8_t *)malloc((size_t)tape_size))
        || fread(tape_data, 1, (size_t)tape_size, f) != (size_t)tape_size) {
        fprintf(stderr, "%s is not a tape this runner reads\n", tape_file); exit(2);
    }
    fclose(f);
    for (long at = 0; at < tape_size;) {
        uint32_t length = at + 2 <= tape_size ? (uint32_t)(tape_data[at] | tape_data[at + 1] << 8) : 0;
        if (!length || at + 2 + (long)length > tape_size || tape_blocks == TAPE_MAX_BLOCKS) {
            fprintf(stderr, "%s: a damaged block at byte %ld\n", tape_file, at); exit(2);
        }
        tape_offset[tape_blocks] = (uint32_t)(at + 2); tape_length[tape_blocks++] = length;
        at += 2 + (long)length;
    }
}

static inline uint64_t tape_now(void) { return machine.cycles + (uint64_t)g_hz.cyc; }

/* The block `n`'s signal from its pilot, starting at cycle `at`. */
static void tape_play(unsigned n, uint64_t at)
{
    tape_phase = TAPE_PILOT_PHASE;
    tape_pulses = tape_data[tape_offset[n]] < 0x80 ? TAPE_HEADER_PULSES : TAPE_DATA_PULSES;
    tape_edge = at + TAPE_PILOT;
    tape_bit = 0; tape_half = 0;
}

/* The pulse length of the data bit being played. */
static inline unsigned tape_bit_pulse(void)
{
    uint8_t byte = tape_data[tape_offset[tape_next] + tape_bit / 8];
    return (byte >> (7 - tape_bit % 8)) & 1 ? TAPE_ONE : TAPE_ZERO;
}

/* The signal advanced to `now`: each edge passed toggles the level; the phases follow one another; after a block's pause the
 * next block plays, and after the last one the tape stops. */
static void tape_advance(uint64_t now)
{
    while (tape_phase != TAPE_STOPPED && tape_edge <= now) {
        uint64_t edge = tape_edge;
        if (tape_phase != TAPE_PAUSE_PHASE) tape_level ^= 1;
        switch (tape_phase) {
        case TAPE_PILOT_PHASE:
            if (--tape_pulses) tape_edge = edge + TAPE_PILOT;
            else { tape_phase = TAPE_SYNC1_PHASE; tape_edge = edge + TAPE_SYNC1; }
            break;
        case TAPE_SYNC1_PHASE: tape_phase = TAPE_SYNC2_PHASE; tape_edge = edge + TAPE_SYNC2; break;
        case TAPE_SYNC2_PHASE: tape_phase = TAPE_DATA_PHASE; tape_bit = 0; tape_half = 0; tape_edge = edge + tape_bit_pulse(); break;
        case TAPE_DATA_PHASE:
            if (!tape_half) { tape_half = 1; tape_edge = edge + tape_bit_pulse(); break; }
            tape_half = 0;
            if (++tape_bit < tape_length[tape_next] * 8) { tape_edge = edge + tape_bit_pulse(); break; }
            ++tape_played;
            if (++tape_next == tape_blocks) tape_done_frame = (long)machine.frames;
            tape_phase = TAPE_PAUSE_PHASE; tape_edge = edge + TAPE_PAUSE;
            break;
        case TAPE_PAUSE_PHASE:
            if (tape_next < tape_blocks) tape_play(tape_next, edge);
            else tape_phase = TAPE_STOPPED;
            break;
        }
    }
}

/* Port FEh read by the CPU: with the tape playing, bit 6 is the signal's level; a read from outside the ROM while the tape waits
 * at a block starts it (a game's own loader listening). A signal nobody read for TAPE_GAP is wound back: the block it had
 * reached plays again from its pilot at the next such read. */
static uint8_t tape_ear(uint16_t port, uint8_t value)
{
    if (!tape_data || (port & 1)) return value;
    uint64_t now = tape_now();
    if (tape_phase != TAPE_STOPPED && now - tape_read_at > TAPE_GAP) {
        tape_phase = TAPE_STOPPED;
        tape_waiting = 1; tape_wait_from = machine.frames;
    }
    if (tape_phase == TAPE_STOPPED && tape_next < tape_blocks && tape_step_pc >= 0x4000) {
        tape_play(tape_next, now);
        tape_waiting = 0;
    }
    if (tape_phase == TAPE_STOPPED) return value;
    tape_read_at = now;
    tape_advance(now);
    return (uint8_t)((value & ~0x40) | (tape_level ? 0x40 : 0));
}

/* The flags of CP 1 on `a` (the routine's last instruction: carry set when the parity is 0). */
static void tape_cp1(z80 *z, uint8_t a)
{
    uint8_t result = (uint8_t)(a - 1);
    z->sf = result >> 7; z->zf = result == 0; z->yf = 0; z->xf = 0;
    z->hf = (a & 0x0F) < 1; z->pf = a == 0x80; z->nf = 1; z->cf = a < 1;
}

/* At an instruction boundary, before the step: the flash load when the ROM's LD-BYTES is entered with blocks left (a block the
 * signal was playing is read whole). */
static void tape_trap(void)
{
    z80 *z = &g_hz;
    if (!tape_data || z->pc != 0x0556)
        return;
    for (unsigned i = 0; i < sizeof tape_ld_bytes; ++i)
        if (zxs_read(&machine, (uint16_t)(0x0556 + i)) != tape_ld_bytes[i]) return;
    if (tape_next >= tape_blocks) { tape_wants_more = 1; return; }
    tape_phase = TAPE_STOPPED;
    const uint8_t *block = tape_data + tape_offset[tape_next];
    uint32_t length = tape_length[tape_next], read = 0;
    int load = z->cf;
    uint8_t parity = block[0], last = block[0];
    int ok = 0;
    if (block[0] == z->a) {                          /* the flag matches: the bytes follow, then the parity byte */
        uint16_t want = (uint16_t)(z->d << 8 | z->e);
        int verify_failed = 0;
        while (read < want && read + 1 < length) {
            uint8_t byte = block[1 + read];
            if (load) zxs_write(&machine, z->ix, byte);
            else if (zxs_read(&machine, z->ix) != byte) { verify_failed = 1; break; }
            parity ^= byte; last = byte; ++read; ++z->ix;
        }
        want = (uint16_t)(want - read);
        z->d = (uint8_t)(want >> 8); z->e = (uint8_t)want;
        if (!verify_failed && !want && read + 1 < length) {
            last = block[1 + read];
            parity ^= last;
            ok = parity == 0;
        }
        z->h = parity; z->l = last;
        z->a = parity;
        tape_cp1(z, parity);
        if (!ok) z->cf = 0;
    } else {                                         /* another flag: the routine returns with carry clear */
        z->a = (uint8_t)(block[0] ^ z->a);
        z->zf = 0; z->cf = 0;
    }
    ++tape_flashed;
    if (++tape_next == tape_blocks) tape_done_frame = (long)machine.frames;
    /* The exit through 053Fh: the border from BORDCR, interrupts enabled, then the return to the routine's caller. */
    zxs_out(&machine, 0x00FE, (uint8_t)((zxs_read(&machine, 0x5C48) & 0x38) >> 3));
    z->iff1 = 1; z->iff2 = 1;
    z->pc = (uint16_t)(zxs_read(&machine, z->sp) | zxs_read(&machine, (uint16_t)(z->sp + 1)) << 8);
    z->sp = (uint16_t)(z->sp + 2);
    tape_waiting = 1; tape_wait_from = machine.frames;
}

static void tape_put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }

/* The machine now as the converter's image, the header's bytes 4-6 and 31 kept from `start`. */
static int tape_write_image(const uint8_t *start)
{
    static uint8_t image[ZXS_IMAGE_BYTES];
    const z80 *z = &g_hz;
    memset(image, 0, ZXS_IMAGE_HEADER);
    memcpy(image, "ZXS1", 4);
    image[4] = start[4]; image[5] = start[5]; image[6] = start[6]; image[31] = start[31];
    image[7] = machine.border & 7;
    image[8] = machine.model == ZXS_128K ? machine.port_7ffd : 0;
    image[9] = machine.ay_latch & 15;
    memcpy(image + 10, machine.ay_regs, 16);
    image[26] = z->interrupt_mode & 3; image[27] = z->iff1; image[28] = z->iff2; image[29] = z->i; image[30] = z->r;
    const uint16_t regs[12] = {
        (uint16_t)(z->a << 8 | banked_pack_f(z)), (uint16_t)(z->b << 8 | z->c), (uint16_t)(z->d << 8 | z->e),
        (uint16_t)(z->h << 8 | z->l), (uint16_t)(z->a_ << 8 | z->f_), (uint16_t)(z->b_ << 8 | z->c_),
        (uint16_t)(z->d_ << 8 | z->e_), (uint16_t)(z->h_ << 8 | z->l_), z->ix, z->iy, z->sp, z->pc };
    for (int i = 0; i < 12; ++i) tape_put16(image + 32 + 2 * i, regs[i]);
    uint32_t t = (uint32_t)((machine.cycles - machine.frame_start) % machine.t_frame);
    image[56] = (uint8_t)t; image[57] = (uint8_t)(t >> 8); image[58] = (uint8_t)(t >> 16); image[59] = (uint8_t)(t >> 24);
    memcpy(image + ZXS_IMAGE_HEADER, machine.ram, sizeof machine.ram);
    FILE *f = fopen(image_out, "wb");
    if (!f || fwrite(image, 1, sizeof image, f) != sizeof image) { if (f) fclose(f); return -1; }
    return fclose(f);
}

/* At the service point: 1 when the run is over for the tape (the image written, or the load given up). `accepted_now`: an
 * interrupt was accepted by this instruction. */
static int tape_service(int accepted_now, const uint8_t *start)
{
    if (!tape_data) return 0;
    if (tape_wants_more) { tape_stop = "more blocks asked"; return 1; }
    if (tape_done_frame < 0) {
        if (tape_phase == TAPE_STOPPED && tape_waiting && machine.frames - tape_wait_from > tape_stall) {
            tape_stop = "stalled";                  /* the tape waits at a block nothing reads */
            return 1;
        }
        return 0;
    }
    unsigned long after = (unsigned long)(machine.frames - (uint64_t)tape_done_frame);
    if (after < tape_settle) return 0;
    const z80 *z = &g_hz;
    int quiet = !z->halted && !z->iff_delay;
    if (!(accepted_now && quiet) && !(after >= tape_settle + 250 && quiet)) return 0;
    if (image_out && tape_write_image(start)) { tape_stop = "image not written"; return 1; }
    tape_image_frame = (long)machine.frames;
    tape_stop = "loaded";
    return 1;
}

static void tape_report(FILE *out)
{
    if (!tape_data) { fprintf(out, "\"tape\": null, "); return; }
    fprintf(out, "\"tape\": {\"blocks\": %u, \"read\": %u, \"flash_loaded\": %u, \"played\": %u, \"last_block_frame\": %ld, "
            "\"image_frame\": %ld, \"stop\": \"%s\"}, ", tape_blocks, tape_next, tape_flashed, tape_played, tape_done_frame,
            tape_image_frame, tape_stop);
}
