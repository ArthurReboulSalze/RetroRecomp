// PC Engine machine: a bridge from the C host of a Retro-Recomp game to the pinned pcenginerecomp runtime.
// It sets up the HuCard reset recipe the engine's own headless host uses (continuous video, interrupts, PSG,
// pads, queued VDC accesses, deterministic power-on), runs whole frames under one execution policy, and hands
// out the picture, the PCM, the counters and in-memory checkpoints. Eight engine files are our own copies (native/pce_engine/, docs/UPSTREAMS.md); nothing else of the engine is patched.
// Original RetroRecomp code: MIT. The engine keeps its own MIT terms (licenses/pcenginerecomp.md).
#include "pce_machine.h"
#include "pce_machine_internal.hpp"
#ifdef RR_PCE_DISC
#include "pcecd_disc.h"
#endif

#include "pce/cartridge.hpp"
#include "pce/checkpoint.hpp"
#include "pce/code_capture.hpp"
#include "pce/runtime.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <unordered_set>
#include <vector>

namespace {
constexpr std::uint64_t kFrameTicks = 1365ull * 262ull;   // one NTSC HuC6260 frame in master ticks
constexpr std::uint64_t kFnvBasis = 14695981039346656037ull, kFnvPrime = 1099511628211ull;

// pce::step of the engine, without its bus-trace scope. The scope is a no-op unless a trace is attached to the thread, and this
// host never attaches one, yet it was built and torn down for every retired instruction (about 4 % of a frame). The policy
// handling is the engine's own: the generated entry, a counted guard miss, and the interpreter on a miss under the hybrid policy.
inline pce::Exit step_untraced(pce::Bus &bus, pce::Cpu &cpu, std::uint64_t deadline, pce::ExecutionPolicy policy) {
    if (policy == pce::ExecutionPolicy::interpreter_only) return pce::interpret_step(bus, cpu, deadline);
    const auto result = pce::generated_step(bus, cpu, deadline);
    if (result == pce::Exit::miss) {
        ++cpu.guard_misses;
        if (policy == pce::ExecutionPolicy::hybrid) return pce::interpret_step(bus, cpu, deadline);
    }
    return result;
}

struct Machine {
    pce::Bus bus;
    pce::Cpu cpu;
};

struct Recipe {
    std::vector<std::uint8_t> file;
    pce::HuCardHeader header = pce::HuCardHeader::none;
    pce::HuCardEncoding encoding = pce::HuCardEncoding::linear;
    pce::HuCardProfile profile = pce::HuCardProfile::base;
    unsigned buttons = 2;
    bool multitap = false;
    std::array<std::uint8_t, PCE_BACKUP_BYTES> backup{};
    // The PC Engine CD (RR_PCE_DISC, docs/PC_ENGINE_CD.md): the System Card replaces the HuCard, and the disc is read through the engine's drive.
    bool disc = false, super_ram = true, japan = false;
    int unknown_status = PCE_UNKNOWN_FAULT;
    std::vector<std::uint8_t> card;
    std::string disc_path, disc_sha256;
    std::uint64_t disc_offset = 0, disc_length = 0;
};

constexpr std::uint32_t kBackupBank = 0xF7, kBankBytes = 0x2000;

Recipe recipe;
std::unique_ptr<Machine> machine;
std::unique_ptr<pce::CodeCapture> capture;
pce::ExecutionPolicy policy = pce::ExecutionPolicy::hybrid;
std::uint16_t pads[PCE_PADS];
std::uint32_t pixels[PCE_MAX_WIDTH * PCE_MAX_HEIGHT];
unsigned picture_width, picture_height;
std::uint64_t last_sequence, frames, cropped_frames;
std::vector<std::int16_t> audio;
std::uint64_t capture_first_drop_frame;

// The player's own record (kind 20 of native/runtime_feedback.c): each instruction of the card that the interpreter ran, so that the next conversion can
// declare it as a root. The engine's roots are single instructions, never walked, so every one is noted, once for each pc and set of the eight bank
// registers (the identity the emitted code guards on). Off unless the host registers a note function; the host's recorder bounds the file.
void (*record_note)(std::uint32_t, const std::uint8_t *, unsigned);
int (*record_active)(void);
std::unordered_set<std::string> recorded;
constexpr std::size_t kRecordedLimit = 16384;
// The length of an instruction by its opcode, the table of the engine's own capture (code_capture.hpp, MIT), for the 256 opcodes of the HuC6280.
constexpr std::array<std::uint8_t, 256> kLengths{2,2,1,2,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,2,2,2,2,2,1,3,1,1,3,3,3,3,3,2,1,2,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,1,2,2,2,2,1,3,1,1,3,3,3,3,1,2,1,2,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,2,1,2,2,2,1,3,1,1,1,3,3,3,1,2,1,1,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,7,2,2,2,2,1,3,1,1,3,3,3,3,2,2,1,3,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,4,2,2,2,2,1,3,1,1,3,3,3,3,2,2,2,3,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,4,2,2,2,2,1,3,1,1,3,3,3,3,2,2,1,7,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,7,1,2,2,2,1,3,1,1,1,3,3,3,2,2,1,7,2,2,2,2,1,2,1,1,3,3,3,3,2,2,2,7,1,2,2,2,1,3,1,1,1,3,3,3};

// One instruction the interpreter ran from `pc` under `mpr` (the state before the step). A card's bank only: code in work RAM, in the Backup RAM or
// behind an I/O bank is not on the card and does not travel. The note is the eight bank registers and the instruction's bytes (at most 15 bytes).
void note_interpreted(const pce::Bus &bus, std::uint16_t pc, const std::array<std::uint8_t, 8> &mpr) {
    const std::uint32_t physical = (std::uint32_t(mpr[pc >> 13]) << 13) | (pc & 0x1FFFu);
    if ((physical >> 13) >= 0x80) return;
    char key[10];
    key[0] = char(pc & 0xFF);
    key[1] = char(pc >> 8);
    std::memcpy(key + 2, mpr.data(), 8);
    if (recorded.size() >= kRecordedLimit || !recorded.emplace(key, sizeof key).second) return;
    const auto opcode = bus.peek(physical);
    if (!opcode) return;
    std::uint8_t note[16];
    std::copy(mpr.begin(), mpr.end(), note);
    const unsigned length = kLengths[*opcode];
    note[8] = *opcode;
    for (unsigned i = 1; i < length; ++i) {
        const std::uint16_t logical = static_cast<std::uint16_t>(pc + i);
        const auto byte = bus.peek((std::uint32_t(mpr[logical >> 13]) << 13) | (logical & 0x1FFFu));
        if (!byte) return;
        note[8 + i] = *byte;
    }
    record_note(pc, note, 8 + length);
}

// The engine's capture reports its totals as JSON text only: read one named number from it.
std::uint64_t summary_number(const std::string &json, const char *key) {
    const auto at = json.find(std::string("\"") + key + "\":");
    return at == std::string::npos ? 0 : std::strtoull(json.c_str() + at + std::strlen(key) + 3, nullptr, 10);
}

void message(char *error, std::size_t size, const char *text) {
    if (error && size) std::snprintf(error, size, "%s", text);
}

std::uint64_t fnv(std::uint64_t hash, const void *data, std::size_t size) {
    const auto *bytes = static_cast<const std::uint8_t *>(data);
    for (std::size_t n = 0; n < size; ++n) hash = (hash ^ bytes[n]) * kFnvPrime;
    return hash;
}

#ifdef RR_PCE_DISC
// The engine's own recipe for a System Card reset boot (runtime/src/headless.cpp: --system-card-reset with --disc and a continuous picture), the same
// deterministic power-on as a HuCard's. The backup memory is the card's own device (2 KiB at bank $F7, locked until a game asks), seeded from the
// player's file. Nothing of the engine changes; the card is never patched and no service is made up.
std::unique_ptr<Machine> build_disc() {
    auto fresh = std::make_unique<Machine>();
    auto &bus = fresh->bus;
    bus.configure_system_card(recipe.super_ram ? pce::SystemCardProfile::super : pce::SystemCardProfile::standard, recipe.card);
    bus.enable_cd_transport();
    bus.enable_continuous_video();
    bus.enable_interrupts();
    bus.enable_psg();
    bus.enable_adpcm();
    if (recipe.unknown_status != PCE_UNKNOWN_FAULT)
        bus.cd.unknown_policy = recipe.unknown_status == PCE_UNKNOWN_GEAR_GOOD ? pce::CdUnknownPolicy::gear_good : pce::CdUnknownPolicy::nec_invalid;
    bus.cd.set_sector_provider(pcecd::open_disc(recipe.disc_path, recipe.disc_offset, recipe.disc_length, recipe.disc_sha256));
    if (!bus.cd.enabled) bus.enable_cd_control();
    bus.load(std::uint32_t(kBackupBank) << 13, recipe.backup.data(), recipe.backup.size());
    if (bus.vdc.raster.enabled) bus.vdc.queued_cpu_accesses = true;
    bus.enable_joypad(recipe.japan, bus.cd.enabled);
    bus.joypad.set_multitap(recipe.multitap);
    for (unsigned slot = 0; slot < PCE_PADS; ++slot) {
        bus.joypad.set_type(slot, recipe.buttons);
        bus.joypad.set_pressed(slot, 0);
    }
    bus.power_on_cpu(fresh->cpu);
    bus.enable_audio_output(pce::AudioProfile::raw, PCE_AUDIO_RATE, pce::AudioTiming::gear);
    return fresh;
}
#endif

std::unique_ptr<Machine> build() {
    pce::rr_forget_sync();
#ifdef RR_PCE_DISC
    if (recipe.disc) return build_disc();
#endif
    auto fresh = std::make_unique<Machine>();
    auto &bus = fresh->bus;
    const auto decoded = pce::decode_hucard(recipe.file, recipe.header, recipe.encoding, recipe.profile);
    bus.configure_hucard(recipe.profile, decoded.rom);
    // The Backup RAM of a console with a backup unit. The engine attaches none to a HuCard: its own model needs the CD hardware it
    // refuses there, and $1800 and up answer $FF. So the bank is plain RAM, set by this host as the engine's own host sets its
    // payload banks: no lock, like Beetle on a HuCard, and 8 KiB where the chip has 2 (the rest reads $FF until a game writes
    // it, which pce_machine_backup_beyond reports). Nothing of the engine changes.
    bus.kind[kBackupBank] = pce::BankKind::ram;
    bus.generation[kBackupBank] = 1;
    auto *backup = bus.bytes->data() + (kBackupBank << 13);
    std::fill_n(backup, kBankBytes, std::uint8_t(0xFF));
    std::copy(recipe.backup.begin(), recipe.backup.end(), backup);
    bus.enable_continuous_video();
    bus.enable_interrupts();
    bus.enable_psg();
    if (bus.vdc.raster.enabled) bus.vdc.queued_cpu_accesses = true;     // the engine host's default profile
    bus.enable_joypad(false, false);                                     // the engine host's default region (usa)
    bus.joypad.set_multitap(recipe.multitap);
    for (unsigned slot = 0; slot < PCE_PADS; ++slot) {
        bus.joypad.set_type(slot, recipe.buttons);
        bus.joypad.set_pressed(slot, 0);
    }
    bus.power_on_cpu(fresh->cpu);
    bus.enable_audio_output(pce::AudioProfile::raw, PCE_AUDIO_RATE, pce::AudioTiming::gear);
    return fresh;
}

void publish() {
    const auto &frame = machine->bus.vdc.video.completed();
    unsigned width = frame.width, height = frame.height;
    if (width > PCE_MAX_WIDTH || height > PCE_MAX_HEIGHT) {
        ++cropped_frames;
        width = std::min<unsigned>(width, PCE_MAX_WIDTH);
        height = std::min<unsigned>(height, PCE_MAX_HEIGHT);
    }
    if (frame.rgb.size() < std::size_t(frame.width) * frame.height * 3) width = height = 0;
    for (unsigned y = 0; y < height; ++y)
        for (unsigned x = 0; x < width; ++x) {
            const std::uint8_t *rgb = &frame.rgb[(std::size_t(y) * frame.width + x) * 3];
            pixels[y * PCE_MAX_WIDTH + x] = 0xFF000000u | (std::uint32_t(rgb[0]) << 16) | (std::uint32_t(rgb[1]) << 8) | rgb[2];
        }
    picture_width = width;
    picture_height = height;
}

void drain() {
    if (!machine->bus.pcm.enabled) return;
    const auto samples = machine->bus.pcm.drain();
    audio.insert(audio.end(), samples.begin(), samples.end());
    // A host that never reads (headless without PCM) keeps at most one second.
    const std::size_t keep = PCE_AUDIO_RATE * 2;
    if (audio.size() > keep) audio.erase(audio.begin(), audio.end() - keep);
}

template <class Body> int guarded(char *error, std::size_t size, Body body) {
    try {
        body();
        return 1;
    } catch (const std::exception &failure) {
        message(error, size, failure.what());
    } catch (...) {
        message(error, size, "unknown engine failure");
    }
    return 0;
}

// The memory a game finds without a save, on a HuCard and on a disc alike: formatted as Beetle and MAME start it, the file system header and nothing stored. A
// real unit starts as it was left; a game may refuse an unformatted one and send the player to the System Card's own screen (Dungeon Explorer II does).
void format_backup() {
    static constexpr std::uint8_t kFormatted[8] = {'H', 'U', 'B', 'M', 0x00, 0x88, 0x10, 0x80};
    recipe.backup.fill(0);
    std::copy(std::begin(kFormatted), std::end(kFormatted), recipe.backup.begin());
}
}  // namespace

extern "C" {

int pce_machine_init(const uint8_t *file, size_t size, int copier_header, int bit_reversed, int board,
                     int pad_buttons, int multitap, char *error, size_t error_size) {
    return guarded(error, error_size, [&] {
        if (!file || !size) throw pce::Fault("no HuCard image");
        if (pad_buttons != 2 && pad_buttons != 6) throw pce::Fault("pads have two or six buttons");
        recipe.file.assign(file, file + size);
        recipe.header = copier_header ? pce::HuCardHeader::copier512 : pce::HuCardHeader::none;
        recipe.encoding = bit_reversed ? pce::HuCardEncoding::bit_reversed : pce::HuCardEncoding::linear;
        recipe.profile = board == PCE_BOARD_SF2 ? pce::HuCardProfile::sf2 : pce::HuCardProfile::base;
        recipe.buttons = unsigned(pad_buttons);
        recipe.multitap = multitap != 0;
        format_backup();
        machine = build();
        last_sequence = machine->bus.vdc.video.sequence();
        frames = cropped_frames = 0;
        picture_width = picture_height = 0;
        audio.clear();
        std::memset(pads, 0, sizeof pads);
    });
}

#ifdef RR_PCE_DISC
int pce_machine_init_disc(const PceDiscRecipe *given, char *error, size_t error_size) {
    return guarded(error, error_size, [&] {
        if (!given || !given->card || given->card_size != PCE_CARD_BYTES || !given->disc_path || !given->disc_sha256) throw pce::Fault("incomplete disc recipe");
        if (given->pad_buttons != 2 && given->pad_buttons != 6) throw pce::Fault("pads have two or six buttons");
        recipe = Recipe{};
        recipe.disc = true;
        recipe.card.assign(given->card, given->card + given->card_size);
        recipe.disc_path = given->disc_path;
        recipe.disc_sha256 = given->disc_sha256;
        recipe.disc_offset = given->disc_offset;
        recipe.disc_length = given->disc_length;
        recipe.super_ram = given->super_ram != 0;
        recipe.japan = given->region_japan != 0;
        recipe.unknown_status = given->unknown_status;
        recipe.buttons = unsigned(given->pad_buttons);
        recipe.multitap = given->multitap != 0;
        format_backup();
        machine = build();
        last_sequence = machine->bus.vdc.video.sequence();
        frames = cropped_frames = 0;
        picture_width = picture_height = 0;
        audio.clear();
        std::memset(pads, 0, sizeof pads);
    });
}
#else
int pce_machine_init_disc(const PceDiscRecipe *, char *error, size_t error_size) {
    message(error, error_size, "this game was not built for a disc");
    return 0;
}
#endif

int pce_machine_reset(char *error, size_t error_size) {
    return guarded(error, error_size, [&] {
        if (recipe.file.empty() && !recipe.disc) throw pce::Fault("the machine was never started");
        // The reset button leaves a backup unit's memory as it is.
        if (machine) std::copy_n(pce_machine_backup(), recipe.backup.size(), recipe.backup.begin());
        machine = build();
        last_sequence = machine->bus.vdc.video.sequence();
        audio.clear();
        std::memset(pads, 0, sizeof pads);
    });
}

void pce_machine_set_recorder(void (*note)(uint32_t pc, const uint8_t *bytes, unsigned size), int (*active)(void)) {
    record_note = note;
    record_active = active;
    recorded.clear();
}

void pce_machine_plug_multitap(int plugged) {
    recipe.multitap = plugged != 0;
    if (machine) machine->bus.joypad.set_multitap(recipe.multitap);
}

void pce_machine_policy(int value) {
    policy = value == PCE_POLICY_REFERENCE ? pce::ExecutionPolicy::interpreter_only
           : value == PCE_POLICY_NATIVE_ONLY ? pce::ExecutionPolicy::native_only : pce::ExecutionPolicy::hybrid;
}

void pce_machine_set_pads(const uint16_t masks[PCE_PADS]) {
    for (unsigned slot = 0; slot < PCE_PADS; ++slot) pads[slot] = masks[slot] & 0x0FFF;
}

int pce_machine_run_frame(char *error, size_t error_size) {
    return guarded(error, error_size, [&] {
        if (!machine) throw pce::Fault("the machine was never started");
        auto &bus = machine->bus;
        auto &cpu = machine->cpu;
        for (unsigned slot = 0; slot < PCE_PADS; ++slot) bus.joypad.set_pressed(slot, pads[slot]);
        const std::uint64_t deadline = cpu.ticks + 8 * kFrameTicks;
        // The player's record: the hybrid policy on a standard board, while the host's recorder is on (F12), outside a code capture.
        const bool recording = record_note && !capture && policy == pce::ExecutionPolicy::hybrid && !recipe.disc &&
                               recipe.profile == pce::HuCardProfile::base && record_active && record_active();
        while (bus.vdc.video.sequence() == last_sequence) {
            if (cpu.ticks >= deadline) throw pce::Fault("no picture was published within eight frames");
            std::optional<pce::CodeCapture::Pending> pending;
            if (capture) pending = capture->before(bus, cpu);
            std::uint16_t before_pc = 0;
            std::array<std::uint8_t, 8> before_mpr;
            std::uint64_t before_interpreted = 0;
            if (recording) {
                before_pc = cpu.pc;
                before_mpr = cpu.mpr;
                before_interpreted = cpu.interpreter_steps;
            }
            const auto status = step_untraced(bus, cpu, deadline, policy);
            if (recording && cpu.interpreter_steps != before_interpreted)
                note_interpreted(bus, before_pc, before_mpr);
            if (capture) capture->after(*pending, cpu);
            if (status == pce::Exit::miss || status == pce::Exit::unsupported) {
                char text[160];
                std::snprintf(text, sizeof text, "%s at pc $%04X (mpr %02X %02X %02X %02X %02X %02X %02X %02X)",
                              pce::exit_name(status), cpu.pc, cpu.mpr[0], cpu.mpr[1], cpu.mpr[2], cpu.mpr[3],
                              cpu.mpr[4], cpu.mpr[5], cpu.mpr[6], cpu.mpr[7]);
                throw pce::Fault(text);
            }
        }
        last_sequence = bus.vdc.video.sequence();
        ++frames;
        if (capture && !capture_first_drop_frame && summary_number(capture->summary_json(), "dropped_instructions"))
            capture_first_drop_frame = frames;
        publish();
        drain();
    });
}

const uint32_t *pce_machine_pixels(unsigned *width, unsigned *height) {
    if (width) *width = picture_width;
    if (height) *height = picture_height;
    return pixels;
}

unsigned pce_machine_dot_clock(void) { return machine ? machine->bus.vce.control & 3u : 0u; }

size_t pce_machine_audio(int16_t *out, size_t capacity) {
    const std::size_t count = std::min(capacity & ~std::size_t(1), audio.size());
    if (count) {
        std::copy(audio.begin(), audio.begin() + std::ptrdiff_t(count), out);
        audio.erase(audio.begin(), audio.begin() + std::ptrdiff_t(count));
    }
    return count;
}

void pce_machine_counters(PceCounters *counters) {
    if (!counters) return;
    *counters = PceCounters{};
    if (!machine) return;
    const auto &cpu = machine->cpu;
    *counters = PceCounters{cpu.native_steps, cpu.interpreter_steps, cpu.guard_misses, cpu.irq_entries,
                            frames, cropped_frames};
}

uint64_t pce_machine_cpu_hash(void) {
    if (!machine) return 0;
    const auto &cpu = machine->cpu;
    std::uint8_t registers[8] = {cpu.a, cpu.x, cpu.y, cpu.sp, cpu.p, std::uint8_t(cpu.pc), std::uint8_t(cpu.pc >> 8),
                                 cpu.mpr_latch};
    std::uint64_t hash = fnv(kFnvBasis, registers, sizeof registers);
    hash = fnv(hash, cpu.mpr.data(), cpu.mpr.size());
    hash = fnv(hash, &cpu.ticks, sizeof cpu.ticks);
    return fnv(hash, &cpu.cycles, sizeof cpu.cycles);
}

uint64_t pce_machine_ram_hash(void) {
    if (!machine) return 0;
    const auto *bytes = machine->bus.bytes->data();
    return fnv(fnv(kFnvBasis, bytes + 0xF8 * kBankBytes, kBankBytes), bytes + kBackupBank * kBankBytes, kBankBytes);
}

const uint8_t *pce_machine_backup(void) {
    return machine ? machine->bus.bytes->data() + kBackupBank * kBankBytes : nullptr;
}

void pce_machine_set_backup(const uint8_t data[PCE_BACKUP_BYTES]) {
    std::copy_n(data, recipe.backup.size(), recipe.backup.begin());
    if (machine) std::copy_n(data, recipe.backup.size(), machine->bus.bytes->data() + kBackupBank * kBankBytes);
}

unsigned pce_machine_backup_beyond(void) {
    if (!machine || recipe.disc) return 0;          // the System Card's own memory answers $FF past its 2 KiB: nothing to notice
    const auto *bank = machine->bus.bytes->data() + kBackupBank * kBankBytes;
    return unsigned(std::count_if(bank + PCE_BACKUP_BYTES, bank + kBankBytes, [](std::uint8_t byte) { return byte != 0xFF; }));
}

uint8_t *pce_machine_state_save(size_t *size) {
    if (!machine || !size) return nullptr;
    try {
        pce::settle_silent_cd_source(machine->bus);
        const auto encoded = pce::encode_checkpoint(machine->bus, machine->cpu);
        auto *copy = static_cast<std::uint8_t *>(std::malloc(encoded.size()));
        if (!copy) return nullptr;
        std::memcpy(copy, encoded.data(), encoded.size());
        *size = encoded.size();
        return copy;
    } catch (...) {
        return nullptr;
    }
}

int pce_machine_state_load(const uint8_t *data, size_t size) {
    if (!machine || !data || !size) return 0;
    try {
        pce::rr_forget_sync();
        pce::restore_checkpoint(machine->bus, machine->cpu, std::span<const std::uint8_t>(data, size));
        last_sequence = machine->bus.vdc.video.sequence();
        audio.clear();
        return 1;
    } catch (...) {
        return 0;
    }
}

void pce_machine_free(void *data) { std::free(data); }

int pce_machine_capture_begin(const char *path, unsigned capacity, int extended, char *error, size_t error_size) {
    return guarded(error, error_size, [&] {
        if (capture) throw pce::Fault("code capture already started");
        capture_first_drop_frame = 0;
        const auto name = std::filesystem::path(std::u8string(reinterpret_cast<const char8_t *>(path)));
        capture = std::make_unique<pce::CodeCapture>(name, capacity, extended ? pce::CodeCapture::Profile::extended : pce::CodeCapture::Profile::legacy);
    });
}

void pce_machine_capture_status(uint64_t *identities, uint64_t *dropped, uint64_t *first_drop_frame) {
    const std::string json = capture ? capture->summary_json() : std::string();
    if (identities) *identities = summary_number(json, "identity_count");
    if (dropped) *dropped = summary_number(json, "dropped_instructions");
    if (first_drop_frame) *first_drop_frame = capture_first_drop_frame;
}

int pce_machine_capture_finish(char *error, size_t error_size) {
    return guarded(error, error_size, [&] {
        if (!capture) return;
        capture->finish();
        capture.reset();
    });
}

void pce_machine_shutdown(void) {
    capture.reset();
    machine.reset();
    recipe = Recipe{};
    audio.clear();
}

}  // extern "C"

// The snapshot's view of the machine (pce_machine_internal.hpp, native/pce_snapshot.cpp).
namespace pce_bridge {
pce::Bus *bus() { return machine ? &machine->bus : nullptr; }
pce::Cpu *cpu() { return machine ? &machine->cpu : nullptr; }
std::uint64_t &frame_count() { return frames; }
std::uint64_t &cropped_count() { return cropped_frames; }
void published_sequence_is(std::uint64_t value) { last_sequence = value; }
void drop_audio() { audio.clear(); }
}  // namespace pce_bridge
