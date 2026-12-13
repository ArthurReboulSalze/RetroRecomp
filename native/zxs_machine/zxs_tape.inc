/* The ZX Spectrum's tape on the reference runner: a tape loaded on the machine, then the machine saved as the converter's image
 * (« load, then snapshot », docs/ZX_SPECTRUM.md, section 8). MIT, Retro-Recomp; our own code, written from the ROM's documented
 * LD-BYTES routine (0556h: A the flag, IX the address, DE the length, carry set to load), the standard tape timing (pilot pulses
 * of 2,168 T-states, 8,063 of them before a header and 3,223 before data, sync pulses of 667 and 735, two pulses of 855 for a 0
 * bit and of 1,710 for a 1) and the public .tzx specification (1.20). Included once by zxs_reference_main.c; never built into a
 * game.
 *
 * The tape is a list of segments. --tape reads a .tap: standard data blocks, a second of pause after each. --tape-program reads
 * the converter's own list made from a .tzx (retrorecomp/zxs_tzx.py): data blocks of any timing, pure tones, pulse sequences,
 * pauses, « stop the tape » and signal levels.
 *
 * Two ways a block reaches the machine, so that a game's own loader works too:
 * - the flash load: when the ROM's LD-BYTES is entered (its bytes checked at 0556h, in the ROM paged there) and the next data
 *   block is of standard timing, the block is copied at once as the routine would have read it (the flag, the bytes, the
 *   parity), the registers and flags it returns with are set, the border it restores is written, interrupts are enabled again
 *   (its exit through 053Fh), and it returns to its caller;
 * - the signal: when a loader (code outside the ROM, or the ROM's own tape routines) reads port FEh while the tape is stopped,
 *   the tape plays from there as EAR edges on bit 6. The ROM's keyboard scan neither starts nor feeds the tape.
 *
 * A block heard through the signal counts as read only if the loader followed it: in the data, no two edges may pass between two
 * of its reads (a real loader would lose the bit), except in the last 16 bits. A block not followed, or left for more than two
 * frames, plays again from its pilot at the next read. A program that resets the machine or raises the ROM's « R Tape loading
 * error » after the first block ends the load as failed.
 *
 * The run ends `settle` frames after the tape's last block was read, at the first interrupt accepted then (the CPU at its
 * handler: neither halted nor just after EI, which the image does not hold), or after `settle` + 250 frames at the first
 * boundary that is neither. The image (--image-out) is the converter's layout (retrorecomp/zxs_build.py, zxs_image); bytes 4-6
 * and 31 (the model, the 16K flag, the joystick, the Fuller box) are kept from the image the run started from.
 *
 * Options: --tape FILE or --tape-program FILE, --image-out FILE, --tape-settle N (frames, 50 by default), --tape-stall N (frames
 * without any block read before the run gives up, 3,000 by default). The report gains "tape": the data blocks, how many were
 * read, flash loaded and played, the frame the last one was read at and the frame the image was taken at (or null), and why a
 * load stopped. */

enum { TAPE_PILOT = 2168, TAPE_SYNC1 = 667, TAPE_SYNC2 = 735, TAPE_ZERO = 855, TAPE_ONE = 1710,
       TAPE_HEADER_PULSES = 8063, TAPE_DATA_PULSES = 3223, TAPE_PAUSE = 3500000, TAPE_MAX_SEGMENTS = 4096,
       TAPE_EDGE_HOLD = 3500,              /* a .tzx pause: a millisecond at the opposite level, then low */
       TAPE_GAP = 140000,                  /* about two frames without a read: nobody is listening to the block */
       TAPE_TAIL = 16 };                   /* the last bits of a block a loader may leave unread */
enum { SEG_DATA, SEG_TONE, SEG_PULSES, SEG_PAUSE, SEG_STOP, SEG_LEVEL };
enum { TAPE_STOPPED, TAPE_PILOT_PHASE, TAPE_SYNC1_PHASE, TAPE_SYNC2_PHASE, TAPE_DATA_PHASE, TAPE_TONE_PHASE,
       TAPE_PULSES_PHASE, TAPE_HOLD_PHASE, TAPE_PAUSE_PHASE };

typedef struct {
    uint8_t kind, flash;                   /* flash: a block of standard timing, the ROM's loader takes it at once */
    uint32_t pilot, pilots, sync1, sync2, zero, one, used, pause, length, count;
    const uint8_t *data;                   /* SEG_DATA: its bytes; SEG_PULSES: `count` 32-bit little-endian lengths */
} TapeSegment;

static const char *tape_file, *tape_program_file, *image_out;
static unsigned long tape_settle = 50, tape_stall = 3000;
static uint8_t *tape_data;
static long tape_size;
static TapeSegment tape_seg[TAPE_MAX_SEGMENTS];
static unsigned tape_segs, tape_next, tape_mark;      /* the segment playing or next; where a lost block plays from again */
static unsigned tape_data_total, tape_data_read, tape_flashed, tape_played;
static int tape_phase = TAPE_STOPPED, tape_level;
static int tape_low_pause;                  /* a .tzx: a pause goes low after TAPE_EDGE_HOLD */
static int tape_own_pause;                  /* the pause playing is a segment of its own, not a block's */
static int tape_missed;                     /* the loader let two edges pass in a block's data */
static uint64_t tape_edge;                  /* the cycle of the signal's next edge */
static uint32_t tape_pulses, tape_bit, tape_pause_left;
static int tape_half;                       /* 0: the bit's first pulse next, 1: its second */
static long tape_done_frame = -1, tape_image_frame = -1;
static int tape_wants_more;                 /* the ROM's loader was entered after the last block */
static uint64_t tape_progress;              /* the frame a block was last read or followed */
static const char *tape_stop = "";
static uint16_t tape_step_pc;               /* the PC of the instruction running (the reference main sets it) */
static uint64_t tape_read_at;               /* the cycle of the signal's last read */

/* The LD-BYTES routine's first bytes (0556h: INC D, EX AF,AF', DEC D, DI, LD A,0Fh, OUT (FEh),A, LD HL,053Fh, PUSH HL). */
static const uint8_t tape_ld_bytes[] = { 0x14, 0x08, 0x15, 0xF3, 0x3E, 0x0F, 0xD3, 0xFE, 0x21, 0x3F, 0x05, 0xE5 };

static int tape_option(const char *a, const char *v)
{
    if (!strcmp(a, "--tape")) tape_file = v;
    else if (!strcmp(a, "--tape-program")) tape_program_file = v;
    else if (!strcmp(a, "--image-out")) image_out = v;
    else if (!strcmp(a, "--tape-settle")) tape_settle = strtoul(v, NULL, 10);
    else if (!strcmp(a, "--tape-stall")) tape_stall = strtoul(v, NULL, 10);
    else return 0;
    return 1;
}

static void tape_bad(const char *name, const char *what, long at)
{
    fprintf(stderr, "%s: %s at byte %ld\n", name, what, at);
    exit(2);
}

static uint32_t tape_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static TapeSegment *tape_add(const char *name, long at, uint8_t kind)
{
    if (tape_segs == TAPE_MAX_SEGMENTS) tape_bad(name, "too many segments", at);
    TapeSegment *s = &tape_seg[tape_segs++];
    memset(s, 0, sizeof *s);
    s->kind = kind;
    return s;
}

/* A .tap: blocks of a 16-bit length and that many bytes (the flag, the data, the parity). */
static void tape_read_tap(const char *name)
{
    for (long at = 0; at < tape_size;) {
        uint32_t length = at + 2 <= tape_size ? (uint32_t)(tape_data[at] | tape_data[at + 1] << 8) : 0;
        if (!length || at + 2 + (long)length > tape_size) tape_bad(name, "a damaged block", at);
        TapeSegment *s = tape_add(name, at, SEG_DATA);
        s->flash = 1;
        s->pilot = TAPE_PILOT;
        s->pilots = tape_data[at + 2] < 0x80 ? TAPE_HEADER_PULSES : TAPE_DATA_PULSES;
        s->sync1 = TAPE_SYNC1; s->sync2 = TAPE_SYNC2; s->zero = TAPE_ZERO; s->one = TAPE_ONE; s->used = 8;
        s->pause = TAPE_PAUSE; s->length = length; s->data = tape_data + at + 2;
        ++tape_data_total;
        at += 2 + (long)length;
    }
}

/* The converter's segment list: "ZXTP", a 32-bit count, then each segment (a kind byte and its 32-bit fields; a data block's
 * fields are flash, pilot, pilots, sync1, sync2, zero, one, used bits, pause, length, then its bytes). */
static void tape_read_program(const char *name)
{
    if (tape_size < 8 || memcmp(tape_data, "ZXTP", 4)) tape_bad(name, "not a segment list", 0);
    uint32_t count = tape_u32(tape_data + 4);
    long at = 8;
#define TAPE_NEED(n) do { if ((long)(n) < 0 || at + (long)(n) > tape_size) tape_bad(name, "a cut segment", at); } while (0)
    for (uint32_t i = 0; i < count; ++i) {
        TAPE_NEED(1);
        TapeSegment *s = tape_add(name, at, tape_data[at]);
        ++at;
        switch (s->kind) {
        case SEG_DATA: {
            TAPE_NEED(40);
            const uint8_t *f = tape_data + at;
            s->flash = (uint8_t)tape_u32(f); s->pilot = tape_u32(f + 4); s->pilots = tape_u32(f + 8);
            s->sync1 = tape_u32(f + 12); s->sync2 = tape_u32(f + 16); s->zero = tape_u32(f + 20); s->one = tape_u32(f + 24);
            s->used = tape_u32(f + 28); s->pause = tape_u32(f + 32); s->length = tape_u32(f + 36);
            at += 40;
            TAPE_NEED(s->length);
            if (!s->length || s->used < 1 || s->used > 8 || !s->zero || !s->one || (s->pilots && !s->pilot))
                tape_bad(name, "a bad data segment", at);
            s->data = tape_data + at;
            at += (long)s->length;
            ++tape_data_total;
            break;
        }
        case SEG_TONE:
            TAPE_NEED(8);
            s->pilot = tape_u32(tape_data + at); s->count = tape_u32(tape_data + at + 4);
            if (!s->pilot || !s->count) tape_bad(name, "a bad tone", at);
            at += 8;
            break;
        case SEG_PULSES:
            TAPE_NEED(4);
            s->count = tape_u32(tape_data + at);
            at += 4;
            if (!s->count || s->count > 0x10000) tape_bad(name, "a bad pulse sequence", at);
            TAPE_NEED(4 * s->count);
            s->data = tape_data + at;
            at += 4 * (long)s->count;
            break;
        case SEG_PAUSE:
            TAPE_NEED(4);
            s->pause = tape_u32(tape_data + at);
            at += 4;
            break;
        case SEG_STOP:
            break;
        case SEG_LEVEL:
            TAPE_NEED(4);
            s->used = tape_u32(tape_data + at) & 1;
            at += 4;
            break;
        default:
            tape_bad(name, "an unknown segment", at);
        }
    }
#undef TAPE_NEED
    tape_low_pause = 1;
}

/* Reads the tape named by the options. Exits 2 on a damaged file. */
static void tape_open(void)
{
    const char *name = tape_program_file ? tape_program_file : tape_file;
    if (!name) return;
    FILE *f = fopen(name, "rb");
    if (!f) { fprintf(stderr, "cannot open %s\n", name); exit(2); }
    fseek(f, 0, SEEK_END);
    tape_size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (tape_size <= 0 || tape_size > 0x1000000 || !(tape_data = (uint8_t *)malloc((size_t)tape_size))
        || fread(tape_data, 1, (size_t)tape_size, f) != (size_t)tape_size) {
        fprintf(stderr, "%s is not a tape this runner reads\n", name); exit(2);
    }
    fclose(f);
    if (tape_program_file) tape_read_program(name);
    else tape_read_tap(name);
    if (!tape_data_total) { fprintf(stderr, "%s holds no data block\n", name); exit(2); }
}

static inline uint64_t tape_now(void) { return machine.cycles + (uint64_t)g_hz.cyc; }

/* The bits of the data block being played, and the length of the pulses of its bit `tape_bit`. */
static inline uint32_t tape_bits(const TapeSegment *s) { return (s->length - 1) * 8 + s->used; }

static inline uint32_t tape_bit_pulse(void)
{
    const TapeSegment *s = &tape_seg[tape_next];
    return (s->data[tape_bit / 8] >> (7 - tape_bit % 8)) & 1 ? s->one : s->zero;
}

static inline uint32_t tape_pulse_at(const TapeSegment *s, uint32_t i) { return tape_u32(s->data + 4 * i); }

/* Stopped at the segment `tape_next`, waiting for a loader. */
static void tape_halt(void)
{
    tape_phase = TAPE_STOPPED;
    tape_missed = 0;
}

/* The signal of the pause of `length` cycles from `at`. */
static void tape_start_pause(uint32_t length, int own, uint64_t at)
{
    tape_own_pause = own;
    if (tape_low_pause && length > TAPE_EDGE_HOLD) {
        tape_phase = TAPE_HOLD_PHASE;
        tape_pause_left = length - TAPE_EDGE_HOLD;
        tape_edge = at + TAPE_EDGE_HOLD;
    } else {
        tape_phase = TAPE_PAUSE_PHASE;
        tape_edge = at + length;
    }
}

/* The segment `tape_next` starts playing at cycle `at` (levels set and « stop » taken on the way). */
static void tape_play(uint64_t at)
{
    while (tape_next < tape_segs) {
        const TapeSegment *s = &tape_seg[tape_next];
        tape_bit = 0; tape_half = 0; tape_missed = 0;
        switch (s->kind) {
        case SEG_LEVEL: tape_level = (int)s->used; tape_mark = ++tape_next; continue;
        case SEG_STOP: tape_mark = ++tape_next; tape_halt(); return;
        case SEG_PAUSE: tape_start_pause(s->pause, 1, at); return;
        case SEG_TONE: tape_phase = TAPE_TONE_PHASE; tape_pulses = s->count; tape_edge = at + s->pilot; return;
        case SEG_PULSES: tape_phase = TAPE_PULSES_PHASE; tape_pulses = 0; tape_edge = at + tape_pulse_at(s, 0); return;
        default:
            if (s->pilots) { tape_phase = TAPE_PILOT_PHASE; tape_pulses = s->pilots; tape_edge = at + s->pilot; }
            else if (s->sync1) { tape_phase = TAPE_SYNC1_PHASE; tape_edge = at + s->sync1; }
            else if (s->sync2) { tape_phase = TAPE_SYNC2_PHASE; tape_edge = at + s->sync2; }
            else { tape_phase = TAPE_DATA_PHASE; tape_edge = at + tape_bit_pulse(); }
            return;
        }
    }
    tape_halt();
}

/* One data block read (by the signal or at once): on to what follows it. */
static void tape_block_read(void)
{
    ++tape_data_read;
    tape_mark = ++tape_next;
    tape_progress = machine.frames;
    if (tape_data_read == tape_data_total) tape_done_frame = (long)machine.frames;
}

/* A block's data is over at cycle `at`: its pause, or the next segment. */
static void tape_data_end(uint64_t at)
{
    uint32_t pause = tape_seg[tape_next].pause;
    ++tape_played;
    tape_block_read();
    if (pause) tape_start_pause(pause, 0, at);
    else tape_play(at);
}

/* Whether the block playing was followed up to its last bits. */
static int tape_in_tail(void)
{
    return tape_phase == TAPE_DATA_PHASE && !tape_missed && tape_bit + TAPE_TAIL >= tape_bits(&tape_seg[tape_next]);
}

/* The signal advanced to `now`: each edge passed toggles the level; the phases follow one another. Two edges of a block's data
 * passed between two reads mean the loader lost a bit. */
static void tape_advance(uint64_t now)
{
    unsigned data_edges = 0;
    while (tape_phase != TAPE_STOPPED && tape_edge <= now) {
        uint64_t edge = tape_edge;
        const TapeSegment *s = &tape_seg[tape_next];
        if (tape_phase < TAPE_HOLD_PHASE) tape_level ^= 1;
        switch (tape_phase) {
        case TAPE_PILOT_PHASE:
            if (--tape_pulses) tape_edge = edge + s->pilot;
            else if (s->sync1) { tape_phase = TAPE_SYNC1_PHASE; tape_edge = edge + s->sync1; }
            else if (s->sync2) { tape_phase = TAPE_SYNC2_PHASE; tape_edge = edge + s->sync2; }
            else { tape_phase = TAPE_DATA_PHASE; tape_edge = edge + tape_bit_pulse(); }
            break;
        case TAPE_SYNC1_PHASE:
            if (s->sync2) { tape_phase = TAPE_SYNC2_PHASE; tape_edge = edge + s->sync2; }
            else { tape_phase = TAPE_DATA_PHASE; tape_edge = edge + tape_bit_pulse(); }
            break;
        case TAPE_SYNC2_PHASE: tape_phase = TAPE_DATA_PHASE; tape_edge = edge + tape_bit_pulse(); break;
        case TAPE_DATA_PHASE:
            if (++data_edges > 1 && tape_bit + TAPE_TAIL < tape_bits(s)) tape_missed = 1;
            if (!tape_half) { tape_half = 1; tape_edge = edge + tape_bit_pulse(); break; }
            tape_half = 0;
            if (++tape_bit < tape_bits(s)) tape_edge = edge + tape_bit_pulse();
            else if (!tape_missed) tape_data_end(edge);
            else { tape_next = tape_mark; tape_halt(); }   /* lost: it plays again from its pilot */
            break;
        case TAPE_TONE_PHASE:
            if (--tape_pulses) tape_edge = edge + s->pilot;
            else { ++tape_next; tape_play(edge); }
            break;
        case TAPE_PULSES_PHASE:
            if (++tape_pulses < s->count) tape_edge = edge + tape_pulse_at(s, tape_pulses);
            else { ++tape_next; tape_play(edge); }
            break;
        case TAPE_HOLD_PHASE:
            tape_level = 0;
            tape_phase = TAPE_PAUSE_PHASE;
            tape_edge = edge + tape_pause_left;
            break;
        case TAPE_PAUSE_PHASE:
            tape_progress = machine.frames;
            if (tape_own_pause) tape_mark = ++tape_next;
            tape_play(edge);
            break;
        }
    }
    if (tape_phase == TAPE_DATA_PHASE && data_edges == 1 && !tape_missed) tape_progress = machine.frames;
}

/* Port FEh read by the CPU: with the tape playing, bit 6 is the signal's level. A read by a loader while the tape waits starts
 * it. A signal nobody read for TAPE_GAP is wound back to the block it had reached. The ROM's keyboard scan changes nothing. */
static uint8_t tape_ear(uint16_t port, uint8_t value)
{
    if (!tape_data || (port & 1)) return value;
    if (!(tape_step_pc >= 0x4000 || (tape_step_pc >= 0x0556 && tape_step_pc < 0x0605))) return value;
    uint64_t now = tape_now();
    if (tape_phase != TAPE_STOPPED && now - tape_read_at > TAPE_GAP) {
        if (tape_in_tail()) tape_block_read();
        else tape_next = tape_mark;
        tape_halt();
    }
    if (tape_phase == TAPE_STOPPED && tape_next < tape_segs) tape_play(now);
    if (tape_phase == TAPE_STOPPED) return value;
    tape_read_at = now;
    tape_advance(now);
    if (tape_phase == TAPE_DATA_PHASE && tape_missed) {   /* too late for this block: from its pilot at the next read */
        tape_next = tape_mark;
        tape_halt();
    }
    return (uint8_t)((value & ~0x40) | (tape_level ? 0x40 : 0));
}

/* The flags of CP 1 on `a` (the routine's last instruction: carry set when the parity is 0). */
static void tape_cp1(z80 *z, uint8_t a)
{
    uint8_t result = (uint8_t)(a - 1);
    z->sf = result >> 7; z->zf = result == 0; z->yf = 0; z->xf = 0;
    z->hf = (a & 0x0F) < 1; z->pf = a == 0x80; z->nf = 1; z->cf = a < 1;
}

/* A byte of the ROM paged at 0000h is the 48K BASIC's (the LD-BYTES routine is there). */
static int tape_basic_rom(void)
{
    for (unsigned i = 0; i < sizeof tape_ld_bytes; ++i)
        if (zxs_read(&machine, (uint16_t)(0x0556 + i)) != tape_ld_bytes[i]) return 0;
    return 1;
}

/* At an instruction boundary, before the step: a load that failed (the program reset the machine, or the ROM reports « R Tape
 * loading error »); the flash load when the ROM's LD-BYTES is entered and the next data block is of standard timing. */
static void tape_trap(void)
{
    z80 *z = &g_hz;
    if (!tape_data) return;
    if (tape_data_read && tape_image_frame < 0 && !tape_stop[0]) {
        if (z->pc == 0x0000) tape_stop = "reset";
        else if (z->pc == 0x0008 && tape_basic_rom()) {
            uint16_t at = (uint16_t)(zxs_read(&machine, z->sp) | zxs_read(&machine, (uint16_t)(z->sp + 1)) << 8);
            if (zxs_read(&machine, at) == 0x1A) tape_stop = "load error";
        }
    }
    if (z->pc != 0x0556 || !tape_basic_rom()) return;
    unsigned i = tape_mark;
    while (i < tape_segs && tape_seg[i].kind != SEG_DATA) ++i;
    if (i == tape_segs) { tape_wants_more = 1; return; }
    const TapeSegment *s = &tape_seg[i];
    if (!s->flash) return;                           /* the routine listens to the signal */
    tape_next = i;
    tape_halt();
    const uint8_t *block = s->data;
    uint32_t length = s->length, read = 0;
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
    tape_block_read();
    /* The exit through 053Fh: the border from BORDCR, interrupts enabled, then the return to the routine's caller. */
    zxs_out(&machine, 0x00FE, (uint8_t)((zxs_read(&machine, 0x5C48) & 0x38) >> 3));
    z->iff1 = 1; z->iff2 = 1;
    z->pc = (uint16_t)(zxs_read(&machine, z->sp) | zxs_read(&machine, (uint16_t)(z->sp + 1)) << 8);
    z->sp = (uint16_t)(z->sp + 2);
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
    if (tape_stop[0]) return 1;                      /* failed at a step boundary */
    if (tape_wants_more) { tape_stop = "more blocks asked"; return 1; }
    if (tape_in_tail() && tape_now() - tape_read_at > TAPE_GAP) {    /* the loader went on without the block's last bits */
        tape_block_read();
        tape_halt();
    }
    if (tape_done_frame < 0) {
        if (machine.frames - tape_progress > tape_stall) {
            tape_stop = "stalled";                   /* no block read or followed for too long */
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
            "\"image_frame\": %ld, \"stop\": \"%s\"}, ", tape_data_total, tape_data_read, tape_flashed, tape_played,
            tape_done_frame, tape_image_frame, tape_stop);
}
