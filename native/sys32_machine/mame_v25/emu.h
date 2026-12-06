/* The stand-in for MAME's emu.h behind which MAME's V25 (src/devices/cpu/nec) is compiled alone: just the types and calls its files use.
 * Memory, time and the stop are C callbacks of sys32_v25.h. Original RetroRecomp code: MIT; the core itself keeps MAME's BSD-3-Clause terms
 * (licenses/sys32-mame.md).
 *
 * The V60's stand-in is another file (../mame/emu.h): the two cores use different parts of MAME and are never compiled together. */
#pragma once

#include <array>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

#include "sys32_v25.h"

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
#define FUNC(x) &x
enum { CLEAR_LINE = 0, ASSERT_LINE = 1 };
enum { INPUT_LINE_NMI = 32 };
enum { AS_PROGRAM = 0, AS_DATA = 1, AS_IO = 2 };
enum { STATE_GENPC = -1, STATE_GENPCBASE = -2, STATE_GENFLAGS = -3 };
enum { TR_READ, TR_WRITE, TR_FETCH };
enum endianness_t { ENDIANNESS_LITTLE, ENDIANNESS_BIG };

template <typename T> constexpr T BIT(T x, unsigned n) { return T((x >> n) & 1); }
template <typename T> constexpr T BIT(T x, unsigned n, unsigned width) { return T((x >> n) & ((1u << width) - 1)); }
template <typename T> constexpr T make_bitmask(unsigned n) { return T((uint64_t(1) << n) - 1); }

/* A time, in clocks of the V25's own input (10 MHz): the core only makes times out of clocks. */
struct attotime {
    uint64_t clocks = 0;
    bool endless = false;
    static const attotime never;
    attotime operator*(unsigned n) const { return {clocks * n, endless}; }
    attotime operator/(unsigned n) const { return {clocks / n, endless}; }
};
inline const attotime attotime::never = {0, true};

#define TIMER_CALLBACK_MEMBER(name) void name(s32 param)

class emu_timer {
public:
    int id = 0;
    std::function<void(s32)> fire;
    uint64_t set_at = 0;
    void adjust(const attotime &delay, s32 param = 0, const attotime &period = attotime::never) {
        set_at = sys32_v25_now();
        sys32_v25_arm(id, delay.endless ? -1 : int64_t(delay.clocks), period.endless ? 0 : int64_t(period.clocks), param);
    }
    attotime elapsed() const { return {sys32_v25_now() - set_at, false}; }
};

/* --- the pins: nothing is wired to them on the System 32 --- */

template <typename T, int Default> struct open_read {
    T value;
    template <typename Device> open_read(Device &, T open = T(Default)) : value(open) {}
    open_read &bind() { return *this; }
    template <typename... Args> T operator()(Args...) const { return value; }
    template <unsigned N> struct array {
        open_read item;
        template <typename Device> array(Device &device, T open = T(Default)) : item(device, open) {}
        open_read &operator[](size_t) { return item; }
    };
};
struct open_write_array;
struct open_write {
    template <typename Device> open_write(Device &) {}
    open_write &bind() { return *this; }
    template <typename... Args> void operator()(Args...) const {}
    template <unsigned> using array = open_write_array;
};
struct open_write_array {
    open_write item;
    template <typename Device> open_write_array(Device &device) : item(device) {}
    open_write &operator[](size_t) { return item; }
};
typedef open_read<u8, 0> devcb_read8;
typedef open_read<u16, 0> devcb_read16;
typedef open_write devcb_write8, devcb_write16, devcb_write_line;

template <typename T> class required_shared_ptr {
public:
    template <typename Device> required_shared_ptr(Device &, const char *) {}
    T &operator[](size_t i) { return m_words[i]; }
    const T &operator[](size_t i) const { return m_words[i]; }
    u8 *bytes() { return reinterpret_cast<u8 *>(m_words.data()); }

private:
    std::array<T, 0x80> m_words{};
};

/* --- the map of the internal data area: 512 bytes of registers behind handlers, the internal RAM below them --- */

struct map_entry {
    offs_t first = 0, last = 0;
    bool internal_ram = false;
    unsigned read_bytes = 0, write_bytes = 0;
    std::function<u16(offs_t)> read;
    std::function<void(offs_t, u16, u16)> write;
    void *device = nullptr;

    map_entry &ram() { internal_ram = true; return *this; }
    void share(const char *) {}
    template <class C, typename T> map_entry &r(T (C::*f)()) {
        read_bytes = sizeof(T);
        read = [d = static_cast<C *>(device), f](offs_t) -> u16 { return (d->*f)(); };
        return *this;
    }
    template <class C, typename T> map_entry &r(T (C::*f)(offs_t)) {
        read_bytes = sizeof(T);
        read = [d = static_cast<C *>(device), f](offs_t a) -> u16 { return (d->*f)(a); };
        return *this;
    }
    template <class C, typename T> map_entry &w(void (C::*f)(T)) {
        write_bytes = sizeof(T);
        write = [d = static_cast<C *>(device), f](offs_t, u16 v, u16) { (d->*f)(T(v)); };
        return *this;
    }
    template <class C, typename T> map_entry &w(void (C::*f)(offs_t, T)) {
        write_bytes = sizeof(T);
        write = [d = static_cast<C *>(device), f](offs_t a, u16 v, u16) { (d->*f)(a, T(v)); };
        return *this;
    }
    template <class C> map_entry &w(void (C::*f)(offs_t, u16, u16)) {
        write_bytes = 2;
        write = [d = static_cast<C *>(device), f](offs_t a, u16 v, u16 m) { (d->*f)(a, v, m); };
        return *this;
    }
    template <typename R, typename W> map_entry &rw(R read_function, W write_function) { return r(read_function).w(write_function); }
};

class address_map {
public:
    void *device = nullptr;
    std::vector<map_entry> entries;
    map_entry &operator()(offs_t first, offs_t last) {
        entries.emplace_back();
        entries.back().first = first;
        entries.back().last = last;
        entries.back().device = device;
        return entries.back();
    }
};

struct address_map_constructor {
    std::function<void(address_map &)> build;
    address_map_constructor() = default;
    template <class C> address_map_constructor(void (C::*f)(address_map &), C *device) {
        build = [f, device](address_map &map) { map.device = device; (device->*f)(map); };
    }
};
struct address_space_config {
    address_map_constructor map;
    address_space_config(const char *, endianness_t, int, int, int, address_map_constructor m = {}) : map(std::move(m)) {}
};
struct device_memory_interface {
    typedef std::vector<std::pair<int, const address_space_config *>> space_config_vector;
};

class address_space {
public:
    int which = AS_PROGRAM;
    address_map map;
    std::array<int, 0x200> entry_of{};          /* the entry of each address of the internal area, from 1 */
    u8 *internal_ram = nullptr;

    int data_width() const { return which == AS_DATA ? 16 : 8; }
    int addr_width() const { return which == AS_PROGRAM ? 20 : 16; }

    void build() {
        for (size_t n = 0; n < map.entries.size(); ++n)
            for (offs_t a = map.entries[n].first; a <= map.entries[n].last; ++a) entry_of[a & 0x1ff] = int(n) + 1;
    }
    u8 read_byte(offs_t a) const {
        if (which == AS_PROGRAM) return sys32_v25_read(a & 0xfffff);
        if (which == AS_IO) return 0;
        const map_entry *e = at(a);
        if (!e) return 0;
        if (e->internal_ram) return internal_ram[a & 0xff];
        if (!e->read) return 0;
        if (e->read_bytes == 2) return u8(e->read((a - e->first) >> 1) >> (a & 1) * 8);
        return u8(e->read(a - e->first));
    }
    void write_byte(offs_t a, u8 d) const {
        if (which == AS_PROGRAM) { sys32_v25_write(a & 0xfffff, d); return; }
        if (which == AS_IO) return;
        const map_entry *e = at(a);
        if (!e) return;
        unsigned shift = (a & 1) * 8;
        if (e->internal_ram) internal_ram[a & 0xff] = d;
        else if (!e->write) return;
        else if (e->write_bytes == 2) e->write((a - e->first) >> 1, u16(d << shift), u16(0xff << shift));
        else e->write(a - e->first, d, 0xff);
    }
    u16 read_word(offs_t a) const {
        const map_entry *e = which == AS_DATA ? at(a) : nullptr;
        if (e && e->read && e->read_bytes == 2) return e->read((a - e->first) >> 1);
        u16 low = read_byte(a);
        return u16(low | read_byte(a + 1) << 8);
    }
    void write_word(offs_t a, u16 d) const {
        const map_entry *e = which == AS_DATA ? at(a) : nullptr;
        if (e && e->write && e->write_bytes == 2) { e->write((a - e->first) >> 1, d, 0xffff); return; }
        write_byte(a, u8(d));
        write_byte(a + 1, u8(d >> 8));
    }
    template <typename Cache> void cache(Cache &c) const { c.view = this; }
    template <typename Specific> void specific(Specific &s) { s.view = this; }

private:
    const map_entry *at(offs_t a) const { int n = entry_of[a & 0x1ff]; return n ? &map.entries[size_t(n - 1)] : nullptr; }
};

template <int, int, int, endianness_t> struct memory_access {
    struct cache {
        const address_space *view = nullptr;
        u8 read_byte(offs_t a) const { return view->read_byte(a); }
    };
    struct specific {
        address_space *view = nullptr;
        u8 read_byte(offs_t a) const { return view->read_byte(a); }
        u16 read_word(offs_t a) const { return view->read_word(a); }
        void write_byte(offs_t a, u8 d) const { view->write_byte(a, d); }
        void write_word(offs_t a, u16 d) const { view->write_word(a, d); }
        address_space &space() const { return *view; }
    };
};

struct machine_config {};
struct device_t {};
typedef const char *device_type;
#define DECLARE_DEVICE_TYPE(Type, Class) extern const device_type Type;
#define DEFINE_DEVICE_TYPE(Type, Class, ShortName, FullName) const device_type Type = ShortName;
namespace util { struct disasm_interface { virtual ~disasm_interface() {} }; }
template <typename... Args> inline std::string string_format(const char *, Args...) { return std::string(); }

class device_state_entry {
public:
    device_state_entry &formatstr(const char *) { return *this; }
    device_state_entry &callimport() { return *this; }
    device_state_entry &callexport() { return *this; }
    device_state_entry &noshow() { return *this; }
    device_state_entry &mask(u64) { return *this; }
    int index() const { return 0; }
};

struct running_machine { bool side_effects_disabled() const { return false; } };

class cpu_device : public device_memory_interface {
public:
    cpu_device(const machine_config &, device_type, const char *, device_t *, uint32_t) {}
    virtual ~cpu_device() {}
    virtual void device_start() = 0;
    virtual void device_reset() = 0;
    virtual void device_post_load() {}
    virtual uint64_t execute_clocks_to_cycles(uint64_t clocks) const noexcept { return clocks; }
    virtual uint64_t execute_cycles_to_clocks(uint64_t cycles) const noexcept { return cycles; }
    virtual uint32_t execute_min_cycles() const noexcept { return 1; }
    virtual uint32_t execute_max_cycles() const noexcept { return 1; }
    virtual uint32_t execute_default_irq_vector(int) const noexcept { return 0; }
    virtual bool execute_input_edge_triggered(int) const noexcept { return false; }
    virtual void execute_run() = 0;
    virtual void execute_set_input(int, int) {}
    virtual space_config_vector memory_space_config() const = 0;
    virtual bool memory_translate(int, int, offs_t &, address_space *&) { return true; }
    virtual void state_import(const device_state_entry &) {}
    virtual void state_export(const device_state_entry &) {}
    virtual void state_string_export(const device_state_entry &, std::string &) const {}
    virtual std::unique_ptr<util::disasm_interface> create_disassembler() { return nullptr; }

    address_space spaces[3];
    address_space &space(int which) { return spaces[which]; }
    void build_spaces() {
        for (const auto &[which, config] : memory_space_config()) {
            spaces[which].which = which;
            if (config->map.build) config->map.build(spaces[which].map);
            spaces[which].build();
        }
    }
    int *icount = nullptr;
    void set_icountptr(int &counter) { icount = &counter; }
    std::vector<std::unique_ptr<emu_timer>> timers;
    template <class C> emu_timer *timer_alloc(void (C::*f)(s32), C *device) {
        timers.push_back(std::make_unique<emu_timer>());
        timers.back()->id = int(timers.size()) - 1;
        timers.back()->fire = [f, device](s32 param) { (device->*f)(param); };
        return timers.back().get();
    }
    running_machine &machine() { return m_machine; }
    attotime clocks_to_attotime(uint64_t clocks) const { return {clocks, false}; }
    uint64_t attotime_to_clocks(const attotime &t) const { return t.clocks; }
    void notify_clock_changed() { sys32_v25_clock_changed(int(execute_cycles_to_clocks(1))); }
    bool access_to_be_redone() { return false; }
    bool access_to_be_redone_noclear() { return false; }
    /* MAME's own list of what decides the next instruction: each field with the size of its elements. */
    struct saved_field { void *data; size_t size, count; };
    std::vector<saved_field> saved;
    template <typename T> void save_item(T &field) {
        typedef std::remove_all_extents_t<T> element;
        saved.push_back({&field, sizeof(element), sizeof(T) / sizeof(element)});
    }
    template <typename T = void, typename... Args> device_state_entry &state_add(Args &&...) { return m_entry; }
    template <typename... Args> void logerror(const char *, Args...) const {}
    int standard_irq_callback(int, offs_t) { return 0xff; }
    void debugger_instruction_hook(offs_t) { ++sys32_v25_instructions; }
    void debugger_exception_hook(int) {}
    void debugger_wait_hook() {}

private:
    device_state_entry m_entry;
    running_machine m_machine;
};
