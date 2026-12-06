/* license:BSD-3-Clause
 * copyright-holders:Nicola Salmoria, David Widel
 * Adapted to C from MAME's src/devices/cpu/z80/mc8123.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see mc8123.h. The decryption tables were provided by
 * David Widel, the algorithm is by Nicola Salmoria. */
#include "mc8123.h"

#define BIT(value, n) ((uint8_t)((value) >> (n) & 1))
#define AT(v, from, to) ((unsigned)((v) >> (from) & 1) << (to))
#define SWAP8(v, a, b, c, d, e, f, g, h) \
    ((uint8_t)(AT(v, a, 7) | AT(v, b, 6) | AT(v, c, 5) | AT(v, d, 4) | AT(v, e, 3) | AT(v, f, 2) | AT(v, g, 1) | AT(v, h, 0)))

static uint8_t decrypt_type0(uint8_t val, uint8_t param, unsigned swap)
{
    if (swap == 0) val = SWAP8(val,7,5,3,1,2,0,6,4);
    if (swap == 1) val = SWAP8(val,5,3,7,2,1,0,4,6);
    if (swap == 2) val = SWAP8(val,0,3,4,6,7,1,5,2);
    if (swap == 3) val = SWAP8(val,0,7,3,2,6,4,1,5);

    if (BIT(param,3) && BIT(val,7))
        val ^= 0x29;

    if (BIT(param,2) && BIT(val,6))
        val ^= 0x86;

    if (BIT(val,6)) val ^= 0x80;

    if (BIT(param,1) && BIT(val,7))
        val ^= 0x40;

    if (BIT(val,2)) val ^= 0x21;

    val ^= 0x1a;

    if (BIT(param,2)) val ^= 0x25;
    if (BIT(param,1)) val ^= 0xc0;
    if (BIT(param,0)) val ^= 0x21;

    if (BIT(param,0)) val = SWAP8(val,7,6,5,1,4,3,2,0);

    return val;
}

static uint8_t decrypt_type1a(uint8_t val, uint8_t param, unsigned swap)
{
    if (swap == 0) val = SWAP8(val,4,2,6,5,3,7,1,0);
    if (swap == 1) val = SWAP8(val,6,0,5,4,3,2,1,7);
    if (swap == 2) val = SWAP8(val,2,3,6,1,4,0,7,5);
    if (swap == 3) val = SWAP8(val,6,5,1,3,2,7,0,4);

    if (BIT(param,2)) val = SWAP8(val,7,6,1,5,3,2,4,0);

    if (BIT(val,1)) val ^= 0x01;
    if (BIT(val,6)) val ^= 0x08;
    if (BIT(val,7)) val ^= 0x48;
    if (BIT(val,2)) val ^= 0x4a;
    if (BIT(val,4)) val ^= 0xc4;

    if (BIT(val,7) ^ BIT(val,2))
        val ^= 0x10;

    val ^= 0x4b;

    if (BIT(param,3)) val ^= 0x84;
    if (BIT(param,1)) val ^= 0x48;

    if (BIT(param,0)) val = SWAP8(val,7,6,1,4,3,2,5,0);

    return val;
}

static uint8_t decrypt_type1b(uint8_t val, uint8_t param, unsigned swap)
{
    if (swap == 0) val = SWAP8(val,1,0,3,2,5,6,4,7);
    if (swap == 1) val = SWAP8(val,2,0,5,1,7,4,6,3);
    if (swap == 2) val = SWAP8(val,6,4,7,2,0,5,1,3);
    if (swap == 3) val = SWAP8(val,7,1,3,6,0,2,5,4);

    if (BIT(val,2) && BIT(val,0))
        val ^= 0x90;

    if (BIT(val,7)) val ^= 0x04;
    if (BIT(val,5)) val ^= 0x84;
    if (BIT(val,1)) val ^= 0x20;
    if (BIT(val,6)) val ^= 0x02;
    if (BIT(val,4)) val ^= 0x60;
    if (BIT(val,0)) val ^= 0x46;
    if (BIT(val,3)) val ^= 0xc7;

    val ^= 0x51;

    if (BIT(param,3)) val ^= 0x12;
    if (BIT(param,2)) val ^= 0xc9;
    if (BIT(param,1)) val ^= 0x18;
    if (BIT(param,0)) val ^= 0x47;

    return val;
}

static uint8_t decrypt_type2a(uint8_t val, uint8_t param, unsigned swap)
{
    if (swap == 0) val = SWAP8(val,0,1,4,3,5,6,2,7);
    if (swap == 1) val = SWAP8(val,6,3,0,5,7,4,1,2);
    if (swap == 2) val = SWAP8(val,1,6,4,5,0,3,7,2);
    if (swap == 3) val = SWAP8(val,4,6,7,5,2,3,1,0);

    if (BIT(val,3) || (BIT(param,1) && BIT(val,2)))
        val = SWAP8(val,6,0,7,4,3,2,1,5);

    if (BIT(val,5)) val ^= 0x80;
    if (BIT(val,6)) val ^= 0x20;
    if (BIT(val,0)) val ^= 0x40;
    if (BIT(val,4)) val ^= 0x09;
    if (BIT(val,1)) val ^= 0x04;

    val ^= 0xf2;

    if (BIT(param,2)) val ^= 0x1f;

    if (BIT(param,3))
    {
        if (BIT(param,0))
            val = SWAP8(val,7,6,5,3,4,1,2,0);
        else
            val = SWAP8(val,7,6,5,1,2,4,3,0);
    }
    else if (BIT(param,0))
    {
        val = SWAP8(val,7,6,5,2,1,3,4,0);
    }

    return val;
}

static uint8_t decrypt_type2b(uint8_t val, uint8_t param, unsigned swap)
{
    // only 0x20 possible encryptions for this method - all others have 0x40
    // this happens because BIT(param,2) cancels the other three

    if (swap == 0) val = SWAP8(val,1,3,4,6,5,7,0,2);
    if (swap == 1) val = SWAP8(val,0,1,5,4,7,3,2,6);
    if (swap == 2) val = SWAP8(val,3,5,4,1,6,2,0,7);
    if (swap == 3) val = SWAP8(val,5,2,3,0,4,7,6,1);

    if (BIT(val,7) && BIT(val,3))
        val ^= 0x51;

    if (BIT(val,7)) val ^= 0x04;
    if (BIT(val,5)) val ^= 0x88;
    if (BIT(val,1)) val ^= 0x20;
    if (BIT(val,4)) val ^= 0xaa;

    if (BIT(val,7) && BIT(val,5))
        val ^= 0x11;

    if (BIT(val,5) && BIT(val,1))
        val ^= 0x11;

    if (BIT(val,6)) val ^= 0xa0;
    if (BIT(val,3)) val ^= 0xe2;
    if (BIT(val,2)) val ^= 0x0a;

    val ^= 0x8e;

    if (BIT(param,3)) val ^= 0x4a;
    if (BIT(param,2)) val ^= 0xee; // same as the other three combined
    if (BIT(param,1)) val ^= 0x80;
    if (BIT(param,0)) val ^= 0x24;

    return val;
}

static uint8_t decrypt_type3a(uint8_t val, uint8_t param, unsigned swap)
{
    if (swap == 0) val = SWAP8(val,5,3,1,7,0,2,6,4);
    if (swap == 1) val = SWAP8(val,3,1,2,5,4,7,0,6);
    if (swap == 2) val = SWAP8(val,5,6,1,2,7,0,4,3);
    if (swap == 3) val = SWAP8(val,5,6,7,0,4,2,1,3);

    if (BIT(val,2)) val ^= 0xb0;
    if (BIT(val,3)) val ^= 0x01;

    if (BIT(param,0)) val = SWAP8(val,7,2,5,4,3,1,0,6);

    if (BIT(val,1)) val ^= 0x41;
    if (BIT(val,3)) val ^= 0x16;

    if (BIT(param,3)) val ^= 0x18;

    if (BIT(val,3)) val = SWAP8(val,5,6,7,4,3,2,1,0);

    if (BIT(val,5)) val ^= 0x06;

    val ^= 0x78;

    if (BIT(param,2)) val ^= 0x80;
    if (BIT(param,1)) val ^= 0x10;
    if (BIT(param,0)) val ^= 0x01;

    return val;
}

static uint8_t decrypt_type3b(uint8_t val, uint8_t param, unsigned swap)
{
    if (swap == 0) val = SWAP8(val,3,7,5,4,0,6,2,1);
    if (swap == 1) val = SWAP8(val,7,5,4,6,1,2,0,3);
    if (swap == 2) val = SWAP8(val,7,4,3,0,5,1,6,2);
    if (swap == 3) val = SWAP8(val,2,6,4,1,3,7,0,5);

    if (BIT(val,2)) val ^= 0x80;

    if (BIT(val,7)) val = SWAP8(val,7,6,3,4,5,2,1,0);

    if (BIT(param,3)) val ^= 0x80;

    if (BIT(val,4)) val ^= 0x40;
    if (BIT(val,1)) val ^= 0x54;

    if (BIT(val,7) && BIT(val,6))
        val ^= 0x02;

    if (BIT(val,7)) val ^= 0x02;

    if (BIT(param,3)) val ^= 0x80;
    if (BIT(param,2)) val ^= 0x01;

    if (BIT(param,3)) val = SWAP8(val,4,6,3,2,5,0,1,7);

    if (BIT(val,4)) val ^= 0x02;
    if (BIT(val,5)) val ^= 0x10;
    if (BIT(val,7)) val ^= 0x04;

    val ^= 0x2c;

    if (BIT(param,1)) val ^= 0x80;
    if (BIT(param,0)) val ^= 0x08;

    return val;
}

static uint8_t decrypt_internal(uint8_t val, uint8_t key, int opcode)
{
    unsigned type = 0;
    unsigned swap = 0;
    uint8_t param = 0;

    key ^= 0xff;

    // no encryption
    if (key == 0x00)
        return val;

    type ^= BIT(key,0) << 0;
    type ^= BIT(key,2) << 0;
    type ^= BIT(key,0) << 1;
    type ^= BIT(key,1) << 1;
    type ^= BIT(key,2) << 1;
    type ^= BIT(key,4) << 1;
    type ^= BIT(key,4) << 2;
    type ^= BIT(key,5) << 2;

    swap ^= BIT(key,0) << 0;
    swap ^= BIT(key,1) << 0;
    swap ^= BIT(key,2) << 1;
    swap ^= BIT(key,3) << 1;

    param ^= BIT(key,0) << 0;
    param ^= BIT(key,0) << 1;
    param ^= BIT(key,2) << 1;
    param ^= BIT(key,3) << 1;
    param ^= BIT(key,0) << 2;
    param ^= BIT(key,1) << 2;
    param ^= BIT(key,6) << 2;
    param ^= BIT(key,1) << 3;
    param ^= BIT(key,6) << 3;
    param ^= BIT(key,7) << 3;

    if (!opcode)
    {
        param ^= 0x01;
        type ^= 0x01;
    }

    switch (type)
    {
        default:
        case 0: return decrypt_type0(val, param, swap);
        case 1: return decrypt_type0(val, param, swap);
        case 2: return decrypt_type1a(val, param, swap);
        case 3: return decrypt_type1b(val, param, swap);
        case 4: return decrypt_type2a(val, param, swap);
        case 5: return decrypt_type2b(val, param, swap);
        case 6: return decrypt_type3a(val, param, swap);
        case 7: return decrypt_type3b(val, param, swap);
    }
}

static uint8_t decrypt(const uint8_t *key, uint32_t addr, uint8_t val, int opcode)
{
    // pick the translation table from bits fd57 of the address
    const unsigned tbl_num = (addr >> 10 & 63) << 6 | (addr >> 8 & 1) << 5 | (addr >> 6 & 1) << 4 | (addr >> 4 & 1) << 3 | (addr & 7);

    return decrypt_internal(val, key[tbl_num | (opcode ? 0x0000 : 0x1000)], opcode);
}

void mc8123_decrypt(const uint8_t key[MC8123_KEY_BYTES], const uint8_t *rom, size_t bytes, uint8_t *opcodes, uint8_t *data)
{
    for (size_t n = 0; n < bytes; ++n) {
        const uint8_t value = rom[n];
        opcodes[n] = decrypt(key, (uint32_t)n, value, 1);
        data[n] = decrypt(key, (uint32_t)n, value, 0);
    }
}
