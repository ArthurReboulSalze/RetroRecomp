/* MSX cartridges: plain ROM placement, the Konami, Konami SCC, ASCII 8 KB, ASCII 16 KB and R-Type mappers, and the Konami SCC
 * sound chip. MIT, Retro-Recomp. Written from the documented behaviour of these mappers and of the SCC (MSX Resource
 * Center wiki, the published measurements of the SCC by Jon De Schrijder and NYYRIKKI); details they leave open were
 * checked against openMSX 22.0 run as a separate program (private comparisons; none of its code or tables is here).
 *
 * Banks: a block number past the end of the image wraps with a mask (the image size in blocks minus one; 31 for the
 * Konami chip, which decodes 256 KB) and gives FFh when it is still past the end. Mirrors outside 4000h-BFFFh: Konami
 * repeats 4000h-7FFFh at 0000h and 8000h-BFFFh at C000h; Konami SCC the other way round; the ASCII mappers leave pages
 * 0 and 3 empty. The SCC: a channel steps through its 32 samples once every period + 1 CPU cycles (so a tone of
 * 3,579,545 / (32 x (period + 1)) Hz); a period below 9 stops it; writing a period restarts the current sample; a
 * new volume is taken at the next sample; a channel's output is sample x volume with its low four bits dropped. The
 * deformation register (E0h-FFh) is not modelled. A channel's output is latched: a wave-RAM write at the sample being
 * played sounds from the next step, a volume from the next step or the next period write.
 * Battery SRAM (the same wiki, "MegaROM Mappers"): on an ASCII 8 KB or 16 KB cartridge a bit of the bank value above the
 * bank number selects the SRAM instead of a ROM bank; which bit depends on the cartridge's wiring (bit 5 on Xanadu, bit 7
 * on Royal Blood, bit 4 on Hydlide 2), so the conversion finds it from the values the game writes (`bank_high`). SRAM is
 * written only in 8000h-BFFFh. Sizes taken: 8 KB on ASCII 8, 2 KB repeated over the page on ASCII 16; the 2 KB and 32 KB
 * ASCII 8 and the 8 KB ASCII 16 variants are not told apart.
 * R-Type (Irem's own board, the same wiki): 16 KB banks; 4000h-7FFFh fixed to bank 0Fh, where its header sits (3C000h of the
 * image); a write anywhere in 7000h-7FFFh selects the bank of 8000h-BFFFh, its value read as bank 00h-0Fh when bit 4 is clear and
 * 10h-17h (bits 0-2) when it is set; pages 0 and 3 empty, no SRAM. */
#include "msx_machine.h"

#include <string.h>

static int blocks8(const MsxDevice *d) { return (int)(d->size / 0x2000u); }
static void scci_map(MsxDevice *d);                /* the Sound Cartridge's banks (below) */

static int16_t resolve(int count, int mask, int block)
{
    if (block >= count)
        block &= mask;
    return block < count ? (int16_t)block : (int16_t)-1;
}

static void set8(MsxDevice *d, int region, int block, int mask)
{
    d->block[region] = resolve(blocks8(d), mask, block);
}

static void konami_switch(MsxDevice *d, int region, int block)
{
    int mask = d->mapper == MSX_MAPPER_KONAMI ? 31 : blocks8(d) - 1;
    set8(d, region, block, mask);
    int mirror = d->mapper == MSX_MAPPER_KONAMI ? (region < 4 ? region - 2 : region + 2)
                                                : (region < 4 ? region + 4 : region - 4);
    d->block[mirror] = d->block[region];
}

static int sram_selected(MsxDevice *d, int value, int count)
{
    if (value >= count)
        d->bank_high |= (uint8_t)value;
    return d->sram && d->sram_bit && (value & d->sram_bit);
}

static void ascii8_switch(MsxDevice *d, int region, int block)
{
    if (sram_selected(d, block, blocks8(d)))
        d->block[region] = MSX_BLOCK_SRAM;
    else
        set8(d, region, block, blocks8(d) - 1);
}

static void ascii16_switch(MsxDevice *d, int page, int block)
{
    int count = (int)((d->size + 0x3FFFu) / 0x4000u);    /* a last half bank reads the padding */
    if (sram_selected(d, block, count)) {
        d->block[page * 2] = d->block[page * 2 + 1] = MSX_BLOCK_SRAM;
        return;
    }
    int16_t b = resolve(count, count - 1, block);
    d->block[page * 2] = b < 0 ? -1 : (int16_t)(b * 2);
    d->block[page * 2 + 1] = b < 0 ? -1 : (int16_t)(b * 2 + 1);
}

/* R-Type's bank value: bit 4 picks the upper half of its 384 KB, whose eight banks the low three bits number. */
static int rtype_bank(uint8_t value) { return (value & 0x10) ? (value & 0x17) : (value & 0x0F); }

void msx_cart_reset(MsxDevice *d)
{
    for (int i = 0; i < 8; ++i)
        d->block[i] = -1;
    d->scc_on = 0;
    memset(&d->scc, 0, sizeof d->scc);
    d->scc.own5 = d->mapper == MSX_MAPPER_SCCPLUS;
    for (int c = 0; c < 5; ++c)
        d->scc.volume[c] = d->scc.volume_now[c] = 15;          /* wave RAM 0, so every latched output is 0 */
    switch (d->mapper) {
    case MSX_MAPPER_PLAIN: {
        unsigned first = d->base / 0x2000u, count = d->size / 0x2000u;
        for (unsigned region = 0; region < 8; ++region) {
            unsigned block = region - first;      /* wraps below the base: then only the mirror can map it */
            if (block < count)
                d->block[region] = (int16_t)block;
            else if (d->mirrored && count)
                d->block[region] = (int16_t)(block & (count - 1));
        }
        break;
    }
    case MSX_MAPPER_KONAMI:
    case MSX_MAPPER_KONAMI_SCC:
        for (int region = 2; region < 6; ++region)
            konami_switch(d, region, region - 2);
        break;
    case MSX_MAPPER_ASCII8:
        for (int region = 2; region < 6; ++region)
            set8(d, region, 0, blocks8(d) - 1);
        d->bank_high = 0;
        break;
    case MSX_MAPPER_ASCII16:
        ascii16_switch(d, 1, 0);
        ascii16_switch(d, 2, 0);
        d->bank_high = 0;
        break;
    case MSX_MAPPER_RTYPE:
        ascii16_switch(d, 1, 0x0F);
        ascii16_switch(d, 2, 0);
        break;
    case MSX_MAPPER_SCCPLUS:                      /* mode 00h (bank select, SCC mode), banks 0-3 */
        d->scci_mode = 0;
        for (int k = 0; k < 4; ++k)
            d->scci_bank[k] = (uint8_t)k;
        scci_map(d);
        break;
    case MSX_MAPPER_DISK:                         /* the disk ROM in page 1; page 2 has only the registers' mirror */
        d->block[2] = 0;
        d->block[3] = 1;
        if (d->fdc)
            msx_fdc_reset(d->fdc);
        break;
    default:
        break;
    }
}

/* The sample a channel plays now: channels 4 and 5 share channel 4's waveform unless the chip has a fifth of its own. */
static int8_t scc_sample(const MsxScc *s, int c)
{
    return c == 4 && s->own5 ? s->wave5[s->pos[4]] : s->wave[c < 4 ? c : 3][s->pos[c]];
}

/* The registers common to both decodes: `r` 0-9 the five periods, 10-14 the volumes, 15 the channels' switches. */
static void scc_register(MsxScc *s, unsigned r, uint8_t value)
{
    if (r < 10) {
        unsigned c = r >> 1;
        s->period[c] = (uint16_t)((r & 1) ? ((s->period[c] & 0x0FF) | ((value & 0x0F) << 8))
                                          : ((s->period[c] & 0xF00) | value));
        s->count[c] = 0;                          /* a period write restarts the current sample, at the new volume */
        s->volume_now[c] = s->volume[c];
        s->out[c] = (int16_t)((scc_sample(s, (int)c) * s->volume_now[c]) >> 4);
    } else if (r < 15) {
        s->volume[r - 10] = value & 15;
    } else {
        s->enable = value & 0x1F;
    }
}

static void scc_write(MsxScc *s, uint8_t address, uint8_t value)
{
    if (address < 0x80) {
        s->wave[address >> 5][address & 31] = (int8_t)value;
        if (s->own5 && address >> 5 == 3)
            s->wave5[address & 31] = (int8_t)value;   /* the SCC's mode: a write to channel 4's waveform reaches channel 5's too */
        return;
    }
    if (address >= 0xA0)
        return;                                   /* A0h-DFh nothing; E0h-FFh deformation: not modelled */
    scc_register(s, address & 0x0F, value);
}

/* The SCC+ decode (B800h-BFDFh of the Sound Cartridge): five waveforms of their own at +00h, the registers from +A0h (periods, +AAh
 * volumes, +AFh switches, mirrored at +B0h), the test register at +C0h not modelled. */
static void sccplus_write(MsxScc *s, uint8_t address, uint8_t value)
{
    if (address < 0xA0) {
        if (address >> 5 == 4)
            s->wave5[address & 31] = (int8_t)value;
        else
            s->wave[address >> 5][address & 31] = (int8_t)value;
        return;
    }
    if (address < 0xC0)
        scc_register(s, address & 0x0F, value);
}

/* Konami's Sound Cartridge (SCC-I, "SCC+"), from BiFi's description of the cartridge (the MSX Resource Center's copy), and from what SD
 * Snatcher does with it (traced on the reference); the corners the description leaves open are listed in docs/MSX.md. Four 8 KB banks at
 * 4000h-BFFFh whose registers are written anywhere in 5000h-57FFh, 7000h-77FFh, 9000h-97FFh and B000h-B7FFh; a bank value's low four bits
 * pick one of sixteen 8 KB areas of a 128 KB space of which the 64 KB of RAM fills one half (`scci_layout`). The memory behaves as a
 * ROM until the mode register (BFFEh/BFFFh, write only, a read gives the memory) says otherwise: it is written only in a bank that is
 * "RAM" - every bank with bit 4, or bank 1, 2 or 3 with bits 0-2 (bank 3's only with bit 5) - and the register of a bank that is
 * RAM stops answering (its write is data; the bank keeps the area it showed). Bit 5 moves the sound chip: an SCC at 9800h-9FDFh (bank 3's value xx111111) when clear, an SCC+
 * at B800h-BFDFh (bank 4's value with bit 7 set) when set. In a RAM bank the chip's registers read but a write goes to the RAM. */
static int scci_writable(const MsxDevice *d, int bank)
{
    uint8_t m = d->scci_mode;
    if (m & 0x10)
        return 1;
    if (bank < 2)
        return (m >> bank) & 1;
    return bank == 2 && (m & 4) && (m & 0x20);
}

static void scci_map(MsxDevice *d)
{
    for (int i = 0; i < 8; ++i)
        d->block[i] = -1;
    for (int bank = 0; bank < 4; ++bank) {
        int area = d->scci_bank[bank] & 15;
        d->block[bank + 2] = (int16_t)(d->scci_layout == MSX_SCCI_LOW ? (area < 8 ? area : -1) : (area >= 8 ? area - 8 : -1));
    }
}

int msx_scci_window(const MsxDevice *d, int plus)
{
    if (plus)
        return (d->scci_mode & 0x20) && (d->scci_bank[3] & 0x80);
    return !(d->scci_mode & 0x20) && (d->scci_bank[2] & 0x3F) == 0x3F;
}

static int scci_write(MsxDevice *d, uint16_t address, uint8_t value)
{
    if (address < 0x4000 || address >= 0xC000)
        return 0;
    int bank = (address - 0x4000) >> 13, changed = 0;
    if (address >= 0xBFFE) {                      /* the mode register: the RAM under it cannot be changed */
        d->scci_mode = value;
        scci_map(d);
        return 1;
    }
    int writable = scci_writable(d, bank);
    if (!writable) {                              /* a RAM bank only reads the sound chip's registers */
        if (address >= 0x9800 && address < 0x9FE0 && msx_scci_window(d, 0)) { scc_write(&d->scc, (uint8_t)address, value); return 0; }
        if (address >= 0xB800 && address < 0xBFE0 && msx_scci_window(d, 1)) { sccplus_write(&d->scc, (uint8_t)address, value); return 0; }
    }
    int16_t block = d->block[address >> 13];
    if (writable && block >= 0)
        d->ram[(uint32_t)block * 0x2000u + (address & 0x1FFF)] = value;
    if (!writable && (address & 0x1800) == 0x1000) {                 /* a bank that is RAM takes the write as data: its register stays */
        d->scci_bank[bank] = value;
        scci_map(d);
        changed = 1;
    }
    return changed;
}

static uint8_t scci_read(const MsxDevice *d, uint16_t address)
{
    if (address >= 0x9800 && address < 0x9FE0 && msx_scci_window(d, 0)) {
        uint8_t a = (uint8_t)address;
        return a < 0x80 ? (uint8_t)d->scc.wave[a >> 5][a & 31] : a >= 0xA0 && a < 0xC0 ? (uint8_t)d->scc.wave5[a & 31] : 0xFF;
    }
    if (address >= 0xB800 && address < 0xBFE0 && msx_scci_window(d, 1)) {
        uint8_t a = (uint8_t)address;
        return a < 0xA0 ? (a >> 5 == 4 ? (uint8_t)d->scc.wave5[a & 31] : (uint8_t)d->scc.wave[a >> 5][a & 31]) : 0xFF;
    }
    int16_t block = address >= 0x4000 && address < 0xC000 ? d->block[address >> 13] : -1;
    return block < 0 ? 0xFF : d->ram[(uint32_t)block * 0x2000u + (address & 0x1FFF)];
}

int msx_cart_write(MsxDevice *d, uint16_t address, uint8_t value)
{
    switch (d->mapper) {
    case MSX_MAPPER_DISK:
        if (d->fdc && (address & 0x3FFC) == 0x3FF8 && address >= 0x4000 && address < 0xC000)
            msx_fdc_write(d->fdc, address & 3, value);
        return 0;
    case MSX_MAPPER_SCCPLUS:
        return scci_write(d, address, value);
    case MSX_MAPPER_KONAMI:
        if (address >= 0x6000 && address < 0xC000) {
            konami_switch(d, address >> 13, value);
            return 1;
        }
        return 0;
    case MSX_MAPPER_KONAMI_SCC: {
        if (address < 0x5000 || address >= 0xC000)
            return 0;
        if (d->scc_on && address >= 0x9800 && address < 0xA000) {
            scc_write(&d->scc, (uint8_t)address, value);
            return 0;
        }
        int changed = 0;
        if ((address & 0xF800) == 0x9000) {
            uint8_t on = (value & 0x3F) == 0x3F;
            changed = on != d->scc_on;
            d->scc_on = on;
        }
        if ((address & 0x1800) == 0x1000) {
            konami_switch(d, address >> 13, value);
            changed = 1;
        }
        return changed;
    }
    case MSX_MAPPER_ASCII8:
        if (address >= 0x6000 && address < 0x8000) {
            ascii8_switch(d, ((address >> 11) & 3) + 2, value);
            return 1;
        }
        if (address >= 0x8000 && address < 0xC000 && d->block[address >> 13] == MSX_BLOCK_SRAM)
            d->sram[address & (d->sram_size - 1u)] = value;
        return 0;
    case MSX_MAPPER_ASCII16:
        if (address >= 0x6000 && address < 0x7800 && !(address & 0x0800)) {
            ascii16_switch(d, ((address >> 12) & 1) + 1, value);
            return 1;
        }
        if (address >= 0x8000 && address < 0xC000 && d->block[address >> 13] == MSX_BLOCK_SRAM)
            d->sram[address & (d->sram_size - 1u)] = value;
        return 0;
    case MSX_MAPPER_RTYPE:
        if (address >= 0x7000 && address < 0x8000) {
            ascii16_switch(d, 2, rtype_bank(value));
            return 1;
        }
        return 0;
    default:
        return 0;
    }
}

uint8_t msx_cart_read(const MsxDevice *d, uint16_t address)
{
    if (d->mapper == MSX_MAPPER_SCCPLUS)
        return scci_read(d, address);
    if (d->mapper == MSX_MAPPER_DISK && d->fdc && (address & 0x3FFC) == 0x3FF8 && address >= 0x4000 && address < 0xC000)
        return msx_fdc_read(d->fdc, address & 3);
    if (d->mapper == MSX_MAPPER_KONAMI_SCC && d->scc_on && address >= 0x9800 && address < 0xA000) {
        uint8_t a = (uint8_t)address;
        return a < 0x80 ? (uint8_t)d->scc.wave[a >> 5][a & 31] : 0xFF;
    }
    int16_t block = d->block[address >> 13];
    if (block == MSX_BLOCK_SRAM)
        return d->sram[address & (d->sram_size - 1u)];
    return block < 0 ? 0xFF : d->rom[(uint32_t)block * 0x2000u + (address & 0x1FFF)];
}

int msx_scc_step(MsxScc *s, unsigned cycles)
{
    int sum = 0;
    for (int c = 0; c < 5; ++c) {
        unsigned period = s->period[c];
        if (period >= 9) {                        /* below 9 the channel does not move */
            s->count[c] = (uint16_t)(s->count[c] + cycles);
            int stepped = 0;
            while (s->count[c] > period) {
                s->count[c] = (uint16_t)(s->count[c] - (period + 1));
                s->pos[c] = (uint8_t)((s->pos[c] + 1) & 31);
                stepped = 1;
            }
            if (stepped) {                        /* the sample and the volume are taken when the channel steps */
                s->volume_now[c] = s->volume[c];
                s->out[c] = (int16_t)((scc_sample(s, c) * s->volume_now[c]) >> 4);
            }
        }
        if (s->enable & (1u << c))
            sum += s->out[c];                     /* sample x volume, low four bits dropped (arithmetic shift: floor) */
    }
    return sum;                                   /* -600 to +595 */
}
