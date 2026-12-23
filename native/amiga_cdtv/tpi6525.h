/* The 6525 of the CDTV: three ports of eight lines, the third one used as five interrupt inputs. What a CDTV uses of it and no more: no
 * handshake on CA and CB. Its registers and the order of its interrupts are checked against MAME's 6525tpi.cpp (Peter Trauner,
 * BSD-3-Clause: licenses/mame-cdtv.md). Original Retro-Recomp code, MIT, that notice apart. */
#ifndef RR_CDTV_TPI6525_H
#define RR_CDTV_TPI6525_H
#include <cstdint>

namespace rr_cdtv {

class Tpi6525 {
public:
    enum { PA, PB, PC, DDRA, DDRB, DDRC, CR, AIR };

    void reset() { *this = Tpi6525(); }
    uint8_t peek(int reg) const {
        switch (reg & 7) {
            case PA: return (uint8_t)((out[0] & out[DDRA]) | (in_a & ~out[DDRA]));
            case PB: return port_b();
            case PC: return interrupts() ? (uint8_t)(latch | (irq() ? 0x20 : 0) | 0xC0) : (uint8_t)((out[2] & out[DDRC]) | (in_c & ~out[DDRC]));
            case AIR: return active();
            default: return out[reg & 7];
        }
    }
    uint8_t read(int reg) {
        const uint8_t value = peek(reg);
        if ((reg & 7) == AIR) latch &= (uint8_t)~value;                 /* what was read is served */
        return value;
    }
    void write(int reg, uint8_t value) {
        if ((reg & 7) == PC && interrupts()) latch &= value;            /* a zero takes a request back */
        else if ((reg & 7) != AIR) out[reg & 7] = value;
    }
    uint8_t port_b() const { return (uint8_t)((out[1] & out[DDRB]) | ~out[DDRB]); }

    /* A line of port C, 0 to 4. The first three ask when they fall, the last two on the edge the control register names. */
    void line(int number, bool high) {
        const uint8_t bit = (uint8_t)(1 << number);
        if (high == ((in_c & bit) != 0)) return;
        in_c ^= bit;
        const bool rising = number >= 3 && (out[CR] >> (number - 1) & 1);
        if (interrupts() && high == rising) latch |= bit;
    }
    bool irq() const { return interrupts() && (latch & out[DDRC] & 0x1F); }

private:
    bool interrupts() const { return out[CR] & 1; }
    uint8_t active() const {
        const uint8_t asking = interrupts() ? latch & out[DDRC] & 0x1F : 0;
        if (out[CR] & 2) for (int bit = 0x10; bit; bit >>= 1) if (asking & bit) return (uint8_t)bit;
        return asking;
    }
    uint8_t out[8] = {}, in_a = 0xFF, in_c = 0xFF, latch = 0;
};

}
#endif
