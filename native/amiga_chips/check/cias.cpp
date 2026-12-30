// The two CIAs in the machine: their clock, the pulses their event counters get from the beam, their lines into Paula, against vAmiga (MIT);
// and the keyboard and the control ports. vAmiga is only driven and observed.
#include "../src/keyboard.h" // before vAmiga's, whose Windows headers make a macro of NO_ADDRESS
#include "oracle.h"
#include "rr_amiga_chipset.h"
using namespace vamiga;
struct Rnd {
    uint64_t s;
    uint32_t operator()() {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        return (uint32_t)(s >> 16);
    }
    uint32_t operator()(uint32_t n) { return (*this)() % n; }
};
struct Access {
    uint64_t at;
    int chip, reg; // chip 2: a custom register; 3: a key
    bool write;
    uint16_t value;
};
constexpr size_t RAM = 1024 * 1024;
static Oracle o;
static RrAgnus *agnus;
static RrPaula *paula;
static RrCia *cia[2];
static RrKeyboard *keyboard;
static std::vector<u8> ram(RAM);
static uint64_t clocks, reads, interrupts, pulses, bits;
static bool verbose, fault;

static std::string run(const std::vector<Access> &list, uint64_t length) {
    CIA *theirs[2] = {&o.amiga->ciaA, &o.amiga->ciaB};
    Paula &p = o.amiga->paula;
    size_t n = 0;
    std::string moves;
    char s[400];
    u16 before = 0;
    int phase = -1;
    bool first = true;
    for (uint64_t t = 0; t < length; t++) {
        const Cycle was = theirs[0]->getClock();
        o.clock();
        clocks++;
        RrBus m;
        rr_agnus_clock(agnus, ram.data(), RAM, &m);
        const uint32_t beam = rr_agnus_beam(agnus);
        const int h = beam & 0xffff, line = beam >> 16;
        // The E clock: where it starts is taken from vAmiga, once.
        if (phase < 0 && theirs[0]->getClock() != was) phase = (int)(t % 5);
        if ((int)(t % 5) == phase) rr_cia_tick(cia[0]), rr_cia_tick(cia[1]);
        // The frame's pulse is ordered when a frame begins: the one vAmiga is switched on in has none.
        first &= line != 0 || h != 0 || t < 10;
        if (h == 0x54 && line == 5 && !first) rr_cia_count_event(cia[0]), pulses++;
        if (h == (fault ? 0x60 : 0x66)) rr_cia_count_event(cia[1]), pulses++;
        const int bit = rr_keyboard_clock(keyboard, rr_cia_lines(cia[0]) >> 1 & 1);
        if (bit >= 0) rr_cia_serial_bit(cia[0], bit), bits++;
        const uint16_t raised = (rr_cia_lines(cia[0]) & 1) << 3 | (rr_cia_lines(cia[1]) & 1) << 13;
        rr_paula_clock(paula, (uint16_t)h, m.reg, m.data, rr_agnus_interrupts(agnus) | raised);
        const char *bad = nullptr;
        for (int c = 0; c < 2 && !bad; c++) {
            if (theirs[c]->getIrq() == (rr_cia_lines(cia[c]) & 1)) bad = c ? "CIA B's line" : "CIA A's line";
            for (int r = 4; r < 16 && !bad; r++)
                if ((r < 8 || r > 11) && theirs[c]->spypeek((u16)r) != rr_cia_look(cia[c], (u8)r)) bad = c ? "CIA B's register" : "CIA A's register";
        }
        const u16 intreq = rr_paula_read(paula, 0x1e);
        const int level = (int)rr_paula_interrupt_level(paula);
        if (!bad && p.intreq != intreq) bad = "INTREQ";
        if (!bad && o.amiga->cpu.getIPL() != level) bad = "interrupt level";
        interrupts += __builtin_popcount(p.intreq & ~before & 0x2008);
        before = p.intreq;
        auto where = [&](const char *what) {
            snprintf(s, sizeof s, "%s at clock %llu, line %d h %x (%d %x): vAmiga icr %02x %02x irq %04x ipl %d, rr %02x %02x %04x %d", what, (unsigned long long)t,
                     (int)o.agnus->pos.v, (int)o.agnus->pos.h, line, h, theirs[0]->spypeek(13), theirs[1]->spypeek(13), p.intreq, o.amiga->cpu.getIPL(),
                     rr_cia_look(cia[0], 13), rr_cia_look(cia[1], 13), intreq, level);
            return s + (verbose ? "\n   " + moves : "");
        };
        if (bad) return where(bad);
        for (; n < list.size() && list[n].at <= t; n++) {
            const Access &q = list[n];
            if (verbose) {
                snprintf(s, sizeof s, " %llu:%d:%x %s %d.%x %04x", (unsigned long long)t, line, h, q.write ? "write" : "read", q.chip, q.reg, q.value);
                moves += s;
                if (moves.size() > 60000) moves = moves.substr(moves.size() - 60000);
            }
            if (q.chip == 3) {
                q.value ? o.amiga->keyboard.press(KeyCode(q.reg)) : o.amiga->keyboard.release(KeyCode(q.reg));
                rr_keyboard_key(keyboard, (uint8_t)q.reg, q.value);
            } else if (q.chip == 2) {
                o.poke((u32)q.reg, q.value);
                rr_paula_write(paula, (uint16_t)q.reg, q.value);
            } else if (q.write) {
                theirs[q.chip]->poke((u16)q.reg, (u8)q.value);
                rr_cia_write(cia[q.chip], (uint8_t)q.reg, (uint8_t)q.value);
            } else {
                const u8 a = theirs[q.chip]->peek((u16)q.reg), b = rr_cia_read(cia[q.chip], (uint8_t)q.reg);
                reads++;
                if (a != b) {
                    snprintf(s, sizeof s, "read of %d.%x gives %02x, and %02x", q.chip, q.reg, a, b);
                    return where(std::string(s).c_str());
                }
            }
        }
    }
    return "";
}
static std::vector<Access> scene(Rnd &r, uint64_t &length) {
    std::vector<Access> list;
    uint64_t t = 1 + r(3000);
    auto put = [&](int chip, int reg, bool write, int value) {
        list.push_back({t, chip, reg, write, (uint16_t)value});
        t += 5 + r(40); // the 68000 meets a CIA once a tick at most
    };
    put(2, 0x9a, true, 0xc000 | r(0x4000));
    for (int c = 0; c < 2; c++) {
        put(c, 13, true, 0x80 | r(32));
        for (int k = 4; k < 8; k += 2) {
            put(c, k, true, r(256));
            put(c, k + 1, true, r(3) ? r(4) : r(256));
        }
        put(c, 14, true, 1 | r(2) << 3 | 0x10);
        put(c, 15, true, 1 | r(2) << 3 | 0x10 | r(2) << 6);
        const int now = r(4) ? r(0x100) << 16 | 0xf00 | r(256) : r(0x1000000);
        for (int k = 10; k >= 8; k--) put(c, k, true, now >> (k - 8) * 8);
        put(c, 15, true, 0x80);
        const int alarm = now + (c ? 1 + r(300) : 1);
        for (int k = 10; k >= 8; k--) put(c, k, true, alarm >> (k - 8) * 8);
        put(c, 15, true, 1 | r(2) << 3 | 0x10 | r(2) << 6);
    }
    const int n = 40 + r(120);
    for (int k = 0; k < n; k++) {
        t += r(r(4) ? 200 : 4000);
        const int c = r(2), g = r(12);
        if (g < 3) put(c, 13, false, 0);
        else if (g < 6) put(2, 0x9c, true, r(3) ? 0x2008 : r(0x4000));
        else if (g == 6) put(2, 0x9a, true, r(2) << 15 | r(2) << 14 | r(0x4000));
        else if (g == 7) put(c, 13, true, r(2) << 7 | r(32));
        else if (g == 8) put(c, 8 + r(3), false, 0);
        else if (g == 9) put(c, 14 + r(2), true, 1 | r(2) << 3);
        else if (g == 10) put(c, 4 + r(4), false, 0);
        else put(c, 5 + 2 * r(2), true, r(4));
    }
    length = t + 2000 + r(80000);
    return list;
}
// Keys, with a program that answers each code, sooner or later, for longer or shorter.
static std::vector<Access> typing(Rnd &r, uint64_t &length, bool awake) {
    std::vector<Access> list;
    uint64_t t = 1 + r(3000);
    auto put = [&](int chip, int reg, bool write, int value) {
        list.push_back({t, chip, reg, write, (uint16_t)value});
        t += 5 + r(20);
    };
    put(0, 6, true, 0xff);
    put(0, 7, true, 0xff);
    put(0, 15, true, 0x21); // timer B counts the bits
    put(0, 13, true, 0x88);
    int keys[3], n = awake ? 6 + r(20) : 2;
    if (!awake) t = 7100000 + r(100000);
    for (int k = 0; k < n; k++) {
        const int group = awake ? 1 + r(3) : 0;
        for (int g = 0; g < group; g++)
            put(3, keys[g] = r(0x60), true, 1);
        t += 1800 + r(300) + (awake ? 0 : 700);
        for (int g = 0; g < group * 2 || g < 1; g++) {
            put(0, 13, false, 0);
            put(0, 14, true, 0x40);
            t += r(3) ? r(400) : 0;
            put(0, 14, true, 0);
            if (group > 0 && g == group - 1)
                for (int u = 0; u < group; u++)
                    put(3, keys[u], true, 0);
            t += 1900 + r(300);
        }
        t += r(4000);
    }
    length = t + 3000;
    return list;
}
// Keys one at a time, down and up, some of them while an idle keyboard gets an answer it did not ask for: ours « like vAmiga », which loses those.
static std::vector<Access> unasked(Rnd &r, uint64_t &length) {
    std::vector<Access> list;
    uint64_t t = 1 + r(3000);
    auto put = [&](int chip, int reg, bool write, int value) {
        list.push_back({t, chip, reg, write, (uint16_t)value});
        t += 5 + r(20);
    };
    put(0, 6, true, 0xff);
    put(0, 7, true, 0xff);
    put(0, 15, true, 0x21); // timer B counts the bits
    put(0, 13, true, 0x88);
    const int keys = 4 + r(8);
    for (int k = 0; k < 2 * keys; k++) {
        const uint64_t over = t + 20 + r(r(3) ? 3000 : 300), pressed = r(3) ? t + 10 + r((uint32_t)(over - t)) : over + 10 + r(3000);
        put(0, 14, true, 0x40);
        if (pressed > over) t = over, put(0, 14, true, 0);
        t = std::max(t, pressed);
        put(3, 5 + k / 2, true, !(k & 1));
        if (pressed <= over) t = std::max(t, over), put(0, 14, true, 0);
        t += 4000 + r(1000);
        put(0, 13, false, 0);
        put(0, 14, true, 0x40);
        t += r(400);
        put(0, 14, true, 0);
        t += 3000 + r(2000);
    }
    length = t + 3000;
    return list;
}
// The ports: a stick held in every way, its button, and JOYTEST on a mouse at rest. How many readings differ.
static uint64_t ports(uint64_t n, Rnd &r) {
    uint64_t differ = 0;
    ControlPort *port[2] = {&o.amiga->controlPort1, &o.amiga->controlPort2};
    RrPort ours[2] = {};
    rr_cia_init(cia[0], 0);
    for (uint64_t i = 0; i < n; i++) {
        const bool stick = r(4) != 0;
        uint8_t fire = 0;
        for (int k = 0; k < 2; k++) {
            port[k]->setDevice(stick ? ControlPortDevice::JOYSTICK : ControlPortDevice::MOUSE);
            if (!stick) continue;
            Joystick &j = port[k]->joystick;
            const int x = (int)r(3), y = (int)r(3), f = (int)r(2);
            j.trigger(x == 0 ? GamePadAction::RELEASE_X : x == 1 ? GamePadAction::PULL_LEFT : GamePadAction::PULL_RIGHT);
            j.trigger(y == 0 ? GamePadAction::RELEASE_Y : y == 1 ? GamePadAction::PULL_UP : GamePadAction::PULL_DOWN);
            j.trigger(f ? GamePadAction::PRESS_FIRE : GamePadAction::RELEASE_FIRE);
            rr_port_stick(&ours[k], (uint8_t)(y | x << 2));
            fire |= (uint8_t)(f << (6 + k));
        }
        if (!stick) {
            const uint16_t preset = (uint16_t)r(0x10000);
            o.poke(0x36, preset);
            for (int k = 0; k < 2; k++)
                rr_port_stick(&ours[k], 0), rr_port_preset(&ours[k], preset);
        }
        rr_cia_outside(cia[0], (uint8_t)(0xff ^ fire), 0xff);
        const u16 a = o.amiga->denise.peekJOY0DATR(), b = o.amiga->denise.peekJOY1DATR();
        const u8 pins = o.amiga->ciaA.peek(0);
        if (a != rr_port_read(&ours[0]) || b != rr_port_read(&ours[1]) || (stick && ((pins ^ rr_cia_read(cia[0], 0)) & 0xc0))) {
            if (differ++ < 8)
                printf("%llu: JOYxDAT %04x %04x port A %02x, rr %04x %04x %02x\n", (unsigned long long)i, a, b, pins, rr_port_read(&ours[0]), rr_port_read(&ours[1]),
                       rr_cia_read(cia[0], 0));
        }
        reads += 3;
        for (int k = 0; k < 40; k++)
            o.clock();
    }
    return differ;
}
int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0; // 0: both CIAs; 1: the keyboard in use; 2: its start; 3: the ports; 4: keys in the middle of an answer
    const uint64_t n = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    verbose = getenv("V") != nullptr;
    fault = argc > 4; // any fourth argument: CIA B gets her pulses six clocks early, to see that the check notices
    o.start();
    o.emu.set(Opt::CIA_IDLE_SLEEP, false);
    o.emu.set(Opt::CIA_ECLOCK_SYNCING, false);
    agnus = (RrAgnus *)calloc(1, rr_agnus_size());
    paula = (RrPaula *)calloc(1, rr_paula_size());
    cia[0] = (RrCia *)calloc(1, rr_cia_size()), cia[1] = (RrCia *)calloc(1, rr_cia_size());
    o.emu.set(Opt::KBD_ACCURACY, true);
    keyboard = (RrKeyboard *)calloc(1, rr_keyboard_size());
    uint64_t differ = 0;
    if (kind == 3) {
        Rnd r{(first + 1) * 0x9e3779b97f4a7c15ull};
        differ = ports(n, r);
    }
    for (uint64_t i = first; i < first + n && kind != 3; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull};
        for (int k = 0; k < 4; k++)
            r();
        o.restart();
        rr_agnus_init(agnus, (uint16_t)o.agnus->pos.v, (uint16_t)o.agnus->pos.h);
        rr_paula_init(paula);
        if (kind != 2) o.amiga->keyboard.rrHandshakeOver();
        rr_keyboard_init(keyboard, kind != 2);
        reinterpret_cast<rr_chips::Keyboard *>(keyboard)->like_vamiga = kind == 4;
        rr_cia_init(cia[0], 0), rr_cia_init(cia[1], 1);
        uint64_t length = 0;
        const auto list = kind == 4 ? unasked(r, length) : kind ? typing(r, length, kind == 1) : scene(r, length);
        const std::string bad = run(list, length);
        if (!bad.empty() && differ++ < 8) printf("%llu: %s\n", (unsigned long long)i, bad.c_str());
    }
    printf("{\"scenes\":%llu,\"differ\":%llu,\"clocks\":%llu,\"reads\":%llu,\"interrupts\":%llu,\"pulses\":%llu,\"key_bits\":%llu}\n", (unsigned long long)n, (unsigned long long)differ,
           (unsigned long long)clocks, (unsigned long long)reads, (unsigned long long)interrupts, (unsigned long long)pulses, (unsigned long long)bits);
    fflush(stdout);
    std::_Exit(differ ? 1 : 0);
}
