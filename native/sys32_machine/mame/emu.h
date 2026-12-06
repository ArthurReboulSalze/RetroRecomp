/* The stand-in for MAME's emu.h behind which MAME's V60 core is compiled alone: just the types and calls that v60.cpp and its .hxx
 * files use. The bus, the interrupt acknowledge and the stop are C callbacks of sys32_v60.h. Original RetroRecomp code: MIT; the
 * core itself keeps MAME's BSD-3-Clause terms (licenses/sys32-mame.md).
 *
 * Unaligned and 32-bit accesses are split here, once for every user of the bus, as MAME's memory system splits them on a 16-bit bus:
 * lowest address first, one 16-bit cycle with its byte lanes at a time. */
#pragma once

#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "sys32_v60.h"

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int8_t s8;
typedef int16_t s16;
typedef int32_t s32;
typedef int64_t s64;
typedef uint32_t offs_t;

#define ATTR_COLD
#define NAME(x) x
enum { CLEAR_LINE = 0, ASSERT_LINE = 1 };
enum { INPUT_LINE_NMI = 32 };
enum { AS_PROGRAM = 0, AS_IO = 1 };
enum { STATE_GENPC = -1, STATE_GENPCBASE = -2, STATE_GENFLAGS = -3 };
enum endianness_t { ENDIANNESS_LITTLE, ENDIANNESS_BIG };

/* MAME stops the emulation on what its core cannot run (an unassigned opcode or addressing mode). So do we, by name. */
template <typename... Args> [[noreturn]] inline void fatalerror(const char *format, Args... args) {
    char message[160];
    if constexpr (sizeof...(args) == 0) std::snprintf(message, sizeof(message), "%s", format);
    else std::snprintf(message, sizeof(message), format, args...);
    sys32_v60_stopped(message);
}
template <typename... Args> inline void osd_printf_debug(const char *, Args...) {}

/* eminline.h, eminline's generic versions (the x86-64 build of MAME has no others for these). */
inline int64_t mul_32x32(int32_t a, int32_t b) { return int64_t(a) * int64_t(b); }
inline uint64_t mulu_32x32(uint32_t a, uint32_t b) { return uint64_t(a) * uint64_t(b); }
inline uint32_t swapendian_int32(uint32_t v) {
    return (v >> 24) | ((v >> 8) & 0xff00) | ((v << 8) & 0xff0000) | (v << 24);
}
template <int Bits, typename T, typename... Positions> inline T bitswap(T value, Positions... positions) {
    static_assert(sizeof...(positions) == Bits, "bitswap: one position a bit");
    T result = 0;
    for (int position : {int(positions)...}) result = T((result << 1) | ((value >> position) & 1));
    return result;
}

/* What C leaves undefined in the core, fixed to what the x86-64 machine code of MAME 0.289 does: a 32-bit shift takes its count
 * modulo 32. sys32_mame.py replaces the open shifts of the staged core by these. */
inline uint32_t x86_shl(uint32_t v, uint32_t n) { return v << (n & 31); }
inline uint32_t x86_shr(uint32_t v, uint32_t n) { return v >> (n & 31); }
inline int32_t x86_sar(int32_t v, uint32_t n) { return v >> (n & 31); }

/* The 64 by 32 bit divisions of x86 (idiv, div): false where the processor refuses them (by zero, or a quotient that does not fit). */
inline bool x86_div_64x32(int64_t a, int32_t b, int32_t &quotient, int32_t &remainder) {
    if (!b || (b == -1 && a == INT64_MIN)) return false;
    int64_t whole = a / b;
    if (whole != int32_t(whole)) return false;
    quotient = int32_t(whole);
    remainder = int32_t(a - whole * b);
    return true;
}
inline bool x86_divu_64x32(uint64_t a, uint32_t b, uint32_t &quotient, uint32_t &remainder) {
    if (!b || a / b > 0xffffffffu) return false;
    quotient = uint32_t(a / b);
    remainder = uint32_t(a % b);
    return true;
}

/* A float out of the range of a 64-bit integer (or not a number) converts to the most negative one, as cvttss2si does. */
inline int64_t x86_float_to_int64(float v) {
    return v >= -9223372036854775808.0f && v < 9223372036854775808.0f ? int64_t(v) : INT64_MIN;
}

/* The splits of an access, once for every user of the bus: Bus gives the 16-bit cycles `rd` and `wr`. */
template <class Bus> class Sys32Split {
    u16 rd(offs_t a, u16 mask) const { return static_cast<const Bus *>(this)->rd(a, mask); }
    void wr(offs_t a, u16 d, u16 mask) const { static_cast<const Bus *>(this)->wr(a, d, mask); }

public:
    u8 read_byte(offs_t a) const {
        unsigned shift = (a & 1) * 8;
        return u8(rd(a & ~1u, u16(0xff << shift)) >> shift);
    }
    u16 read_word_unaligned(offs_t a) const {
        if (!(a & 1)) return rd(a, 0xffff);
        u16 low = u16(rd(a - 1, 0xff00) >> 8);
        return u16(low | (rd(a + 1, 0x00ff) << 8));
    }
    u32 read_dword_unaligned(offs_t a) const {
        if (!(a & 1)) {
            u32 low = rd(a, 0xffff);
            return low | (u32(rd(a + 2, 0xffff)) << 16);
        }
        u32 value = rd(a - 1, 0xff00) >> 8;
        value |= u32(rd(a + 1, 0xffff)) << 8;
        return value | (u32(rd(a + 3, 0x00ff) & 0xff) << 24);
    }
    u32 read_dword(offs_t a) const { return read_dword_unaligned(a); }
    u64 read_qword_unaligned(offs_t a) const {
        u64 low = read_dword_unaligned(a);
        return low | (u64(read_dword_unaligned(a + 4)) << 32);
    }
    void write_byte(offs_t a, u8 d) const {
        unsigned shift = (a & 1) * 8;
        wr(a & ~1u, u16(d << shift), u16(0xff << shift));
    }
    void write_word_unaligned(offs_t a, u16 d) const {
        if (!(a & 1)) { wr(a, d, 0xffff); return; }
        wr(a - 1, u16(d << 8), 0xff00);
        wr(a + 1, u16(d >> 8), 0x00ff);
    }
    void write_dword_unaligned(offs_t a, u32 d) const {
        if (!(a & 1)) {
            wr(a, u16(d), 0xffff);
            wr(a + 2, u16(d >> 16), 0xffff);
            return;
        }
        wr(a - 1, u16(d << 8), 0xff00);
        wr(a + 1, u16(d >> 8), 0xffff);
        wr(a + 3, u16(d >> 24), 0x00ff);
    }
    void write_qword_unaligned(offs_t a, u64 d) const {
        write_dword_unaligned(a, u32(d));
        write_dword_unaligned(a + 4, u32(d >> 32));
    }
};

class address_space : public Sys32Split<address_space> {
public:
    const Sys32V60Bus *bus = nullptr;
    bool io = false;
    int data_width() const { return 16; }
    u16 rd(offs_t a, u16 mask) const { return io ? bus->io_read16(bus->context, a, mask) : bus->read16(bus->context, a, mask); }
    void wr(offs_t a, u16 d, u16 mask) const {
        if (io) bus->io_write16(bus->context, a, d, mask);
        else bus->write16(bus->context, a, d, mask);
    }
    template <typename Cache> void cache(Cache &c) const { c.space = this; }
};

/* Instruction fetches: they go through MAME's cache, which reads memory and no device. */
template <int, int, int, endianness_t> struct memory_access {
    struct cache {
        const address_space *space = nullptr;
        u16 at(offs_t a) const { return space->bus->fetch16(space->bus->context, a); }
        u8 read_byte(offs_t a) const { return u8(at(a & ~1u) >> ((a & 1) * 8)); }
        u16 read_word_unaligned(offs_t a) const {
            return (a & 1) ? u16((at(a - 1) >> 8) | (at(a + 1) << 8)) : at(a);
        }
        u32 read_dword_unaligned(offs_t a) const { return read_word_unaligned(a) | (u32(read_word_unaligned(a + 2)) << 16); }
    };
};

struct address_space_config {
    address_space_config(const char *, endianness_t, int, int, int) {}
};
struct device_memory_interface {
    typedef std::vector<std::pair<int, const address_space_config *>> space_config_vector;
};
struct machine_config {};
struct device_t {};
typedef const char *device_type;
#define DECLARE_DEVICE_TYPE(Type, Class) extern const device_type Type;
#define DEFINE_DEVICE_TYPE(Type, Class, ShortName, FullName) const device_type Type = ShortName;

namespace util { struct disasm_interface { virtual ~disasm_interface() {} }; }

/* The debugger's and the save states' registrations: nothing here needs them. */
class device_state_entry {
public:
    device_state_entry &formatstr(const char *) { return *this; }
    device_state_entry &callimport() { return *this; }
    device_state_entry &callexport() { return *this; }
    device_state_entry &noshow() { return *this; }
    int index() const { return 0; }
};
template <typename... Args> inline std::string string_format(const char *, Args...) { return std::string(); }

class cpu_device : public device_memory_interface {
public:
    cpu_device(const machine_config &, device_type, const char *, device_t *, uint32_t) {}
    virtual ~cpu_device() {}
    virtual void device_start() = 0;
    virtual void device_reset() = 0;
    virtual uint32_t execute_min_cycles() const noexcept { return 1; }
    virtual uint32_t execute_max_cycles() const noexcept { return 1; }
    virtual bool execute_input_edge_triggered(int) const noexcept { return false; }
    virtual void execute_run() = 0;
    virtual void execute_set_input(int, int) {}
    virtual space_config_vector memory_space_config() const = 0;
    virtual void state_import(const device_state_entry &) {}
    virtual void state_export(const device_state_entry &) {}
    virtual void state_string_export(const device_state_entry &, std::string &) const {}
    virtual std::unique_ptr<util::disasm_interface> create_disassembler() { return nullptr; }

    address_space program, ports;
    address_space &space(int which) { return which == AS_PROGRAM ? program : ports; }
    int *icount = nullptr;
    void set_icountptr(int &counter) { icount = &counter; }
    template <typename T> void save_item(T &) {}
    template <typename T> device_state_entry &state_add(int, const char *, T &) { return m_entry; }
    template <typename... Args> void logerror(const char *, Args...) const {}
    int standard_irq_callback(int, offs_t) { return 0; }
    void debugger_instruction_hook(offs_t pc) { if (program.bus->before_instruction) program.bus->before_instruction(program.bus->context, pc); }

private:
    device_state_entry m_entry;
};

/* The interrupt controller's answer to the acknowledge cycle. */
class devcb_read8 {
public:
    devcb_read8(cpu_device &device, u8) : m_device(device) {}
    int bind() { return 0; }
    u8 operator()() const { return m_device.program.bus->irq_acknowledge(m_device.program.bus->context); }

private:
    cpu_device &m_device;
};
