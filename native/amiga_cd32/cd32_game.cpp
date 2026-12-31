/* An Amiga CD32 or CDTV game: the player's own disc (the pack this executable holds) and the two ROMs of the player's console (resources 103 and 104)
 * on the machine of cd32_machine.h, native code with every interpreted instruction counted. Windowed play goes through the host kit
 * (hostkit/adapters/rrhk_cd32.c, rrhk_cdtv.c); the converter's checks run the same executable without a window. No file is written unless the command
 * line asks for it, except, in a window, the memory of the saves beside the game. Original Retro-Recomp code, MIT. */
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
extern "C" {
#include "platform_io.h"
#include "embedded_resources.h"
#include "cart_save.h"
#include "console16_state.h"
#include "runtime_feedback.h"
#include "retro16_state_config.h"
#include "retro_menu.h"
}
#ifdef _WIN32
#include <shellapi.h>
#endif
#include <SDL.h>

#include "cd32_beat.h"
#include "cd32_disc.h"
#include "cd32_game_config.h"
#include "cd32_pad_config.h"
#include "cd32_host.h"
#include "cd32_machine.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <memory>
#include <string>
#include <vector>

using rr_cd32::Machine;

static std::unique_ptr<rr_cd32::PackDisc> disc;
static std::unique_ptr<Machine> machine;
static std::string fault;
static bool headless, reference, save_failed;
static size_t audio_taken;
static rr_cd32::Beat beat(RR_CD32_NTSC != 0, RR_AMIGA_AUDIO_RATE);

static std::wstring wide(const std::string &text) {
    std::vector<wchar_t> out(text.size() + 1);
    if (!rr_from_utf8(text.c_str(), out.data(), out.size())) throw std::runtime_error("a path cannot be read: " + text);
    return out.data();
}
struct Close { void operator()(std::FILE *file) const { std::fclose(file); } };
using File = std::unique_ptr<std::FILE, Close>;
static File create(const std::string &path) {
    File file(rr_fopen(wide(path).c_str(), L"wb"));
    if (!file) throw std::runtime_error("cannot write " + path);
    return file;
}

/* ------------------------------------------------------------ the memory of the saves (cart_save.c: the rules) */

static const size_t &SAVES = rr_cd32::model.saves_bytes;
static uint8_t kept[2048], seen[2048], memory[2048];
static RrCartSaveFormat save_format = {{}, RR_CART_SAVE_SET_ASIDE, 0, 0, 16};      /* the rest in saves_open */
static_assert(sizeof RR_CD32_SAVES_MAGIC == sizeof save_format.magic + 1);
static RrCartSave save = {&save_format, kept, seen, {}, false, 0, 0, 0, 0};

static const uint8_t *saves_now() {
    const std::vector<uint8_t> image = machine->board().saves();
    std::copy(image.begin(), image.end(), memory);
    return memory;
}
static const uint8_t *install(void *, const uint8_t *payload) {
    if (payload) machine->board().load_saves(payload);
    return saves_now();
}
static void saves_open(const char *path) {
    static wchar_t beside[32768];
    if (SAVES > sizeof kept) throw std::runtime_error("the console's memory for saves is larger than this program's");
    std::memcpy(save_format.magic, RR_CD32_SAVES_MAGIC, sizeof save_format.magic);
    save_format.capacity = SAVES;
    if (path) rr_cart_save_open(&save, wide(path).c_str(), SAVES, nullptr, install, nullptr);
    else if (!headless && rr_cart_save_path(beside, sizeof beside / sizeof *beside)) rr_cart_save_open(&save, beside, SAVES, nullptr, install, nullptr);
}
static void saves_flush(bool force) {
    if (!rr_cart_save_active(&save) || rr_cart_save_flush(&save, saves_now(), SAVES, nullptr, SDL_GetTicks64(), force) || !force) return;
    std::fprintf(stderr, "[game] the save file could not be written: it keeps the save it had\n");
}
static uint64_t saves_hash(const uint8_t *bytes) {
    uint64_t hash = 14695981039346656037ull;
    for (size_t at = 0; at < SAVES; at++) hash = (hash ^ bytes[at]) * 1099511628211ull;
    return hash;
}

/* ------------------------------------------------------------ what the window asks */

bool rr_cd32_frame(unsigned pad, unsigned second) {
    try {
        machine->pad(pad, second);
        machine->frame();
    } catch (const std::exception &e) {
        fault = e.what();
        return false;
    }
    audio_taken = 0;
    beat.frame(machine->sound().size() / 2);
    if (!headless) saves_flush(false);
    return true;
}
void rr_cd32_mouse(int dx, int dy, unsigned buttons) { machine->mouse(dx, dy, buttons); }
void rr_cd32_key(unsigned code, bool down) { machine->key(code, down); }
void rr_cd32_port1(int mode) { machine->port1(mode); }
int rr_cd32_port1_device(void) { return machine->port1_device(); }
void rr_cd32_restart(void) { machine->restart(); audio_taken = machine->sound().size(); }
unsigned rr_cd32_frame_index(void) { return (unsigned)machine->frames(); }
double rr_cd32_frame_seconds(void) { return beat.seconds(); }
bool rr_cd32_ntsc(void) { return RR_CD32_NTSC != 0; }
int rr_cd32_pad_mode(void) { return RR_CD_PAD_MODE; }
static const int full_lines = RR_CD32_NTSC ? rr_cd32::PICTURE_LINES_NTSC : rr_cd32::PICTURE_LINES_PAL;
static int fields(void) { return machine->picture_lines() / full_lines; }
const uint32_t *rr_cd32_picture(void) {
    const rr_cd32::Rect &shown = machine->shown();
    return machine->picture().data() + (size_t)(shown.y * fields()) * rr_cd32::PICTURE_WIDTH + shown.x;
}
int rr_cd32_width(void) { return machine->shown().w; }
int rr_cd32_rows(void) { return machine->shown().h * fields(); }
int rr_cd32_lines(void) { return machine->shown().h; }
int rr_cd32_full_width(void) { return rr_cd32::PICTURE_WIDTH; }
int rr_cd32_full_rows(void) { return 2 * full_lines; }
size_t rr_cd32_take_audio(int16_t *out, size_t capacity) {
    const std::vector<int16_t> &sound = machine->sound();
    const size_t count = std::min(sound.size() - std::min(audio_taken, sound.size()), capacity & ~(size_t)1);
    std::copy_n(sound.data() + audio_taken, count, out);
    audio_taken += count;
    return count;
}
static uint64_t interpreted() {
    const rr_cd32::Counts counts = machine->code().counts();
    return counts.game_interpreted + counts.rom_interpreted;
}
/* « Resume last session » compares it with the save a later start finds, so that an older session never goes over a newer save. */
size_t rr_cd32_session_save(void *out, size_t capacity) {
    if (!out) return SAVES;
    if (capacity < SAVES) return 0;
    std::memcpy(out, saves_now(), SAVES);
    return SAVES;
}
unsigned rr_cd32_save_notice(void) { return save.notice; }
/* The other core's game of the same disc writes the same file: a last session goes with the saves this run knows, written first. Not known when the file
 * could not be used. Where the file refuses to be written, it is what the file holds that the next start will find: the session, which has the newer
 * saves in it, is then still the one that goes with it, and the start that loads it writes them. */
bool rr_cd32_resume_save(uint64_t *saves) {
    if (save.notice >= RR_CART_SAVE_NOTICE_OFF && save.notice != RR_CART_SAVE_NOTICE_FAILED) return false;
    saves_flush(true);
    *saves = saves_hash(rr_cart_save_active(&save) ? save.saved : saves_now());
    return true;
}
uint64_t rr_cd32_interpreted(void) { return interpreted(); }

/* ------------------------------------------------------------ states (console16_state.c) */

/* A disc may be made on two cores (retrorecomp/machine_cores.py), which cannot read each other's states: a file for each. The saves are the same file. */
#ifdef RR_CD32_CHIPS
static const char STATE_FILE[] = "-rr-chips.rrstate";
#else
static const char STATE_FILE[] = ".rrstate";
#endif
bool rr_cd32_state_path(wchar_t *path, size_t capacity) { return rr_game_data_file(path, capacity, "states", RR16_STATE_NAME, RR16_STATE_ROM, STATE_FILE); }
bool rr16_state_ready(void) { return true; }            /* a frame ends between two instructions */
uint8_t *rr16_state_capture(size_t *size) {
    const size_t bound = machine->state_bound();
    uint8_t *data = (uint8_t *)std::malloc(bound);
    if (data && !(*size = machine->save(data, bound))) { std::free(data); data = nullptr; }
    return data;
}
bool rr16_state_restore(const uint8_t *data, size_t size) {
    if (!machine->load(data, size)) return false;
    audio_taken = machine->sound().size();              /* the sound of the frame before is another time's */
    return true;
}

/* ------------------------------------------------------------ the command line */

struct Press { unsigned frame, pad, second; bool more; int dx, dy; unsigned buttons; int key; };
/* "frame pad second": the buttons held from that frame on (RR_AMIGA_JOY_* bits), frames counted by the machine. A console with a mouse and keys adds
 * "dx dy buttons key": the mouse's motion on each frame and its buttons, the raw code of the key held (-1: none). */
static std::vector<Press> read_script(const std::string &path) {
    File file(rr_fopen(wide(path).c_str(), L"rb"));
    if (!file) throw std::runtime_error("cannot read " + path);
    std::vector<Press> rows;
    char line[128];
    while (std::fgets(line, sizeof line, file.get())) {
        Press row{};
        const int fields = std::sscanf(line, "%u %u %u %d %d %u %d", &row.frame, &row.pad, &row.second, &row.dx, &row.dy, &row.buttons, &row.key);
        row.more = fields == 7;
        if ((fields != 3 && !row.more) || row.pad > 2047 || row.second > 2047 || std::abs(row.dx) > 127 || std::abs(row.dy) > 127 || row.buttons > 3 ||
            row.key < -1 || row.key > 127 ||
            (!rows.empty() && row.frame < rows.back().frame)) throw std::runtime_error("invalid script: " + path);
        rows.push_back(row);
    }
    return rows;
}

static void write_picture(const std::string &folder) {
    char name[32];
    std::snprintf(name, sizeof name, "/frame-%06u.ppm", rr_cd32_frame_index());
    File file = create(folder + name);
    std::fprintf(file.get(), "P6\n%d %d\n255\n", rr_cd32::PICTURE_WIDTH, machine->picture_lines());
    std::vector<uint8_t> bytes;
    for (uint32_t pixel : machine->picture()) for (int shift : {16, 8, 0}) bytes.push_back((uint8_t)(pixel >> shift));
    if (std::fwrite(bytes.data(), 1, bytes.size(), file.get()) != bytes.size()) throw std::runtime_error("cannot write a picture");
}

static std::vector<uint8_t> rom(unsigned id) {
    size_t size = 0;
    const uint8_t *data = (const uint8_t *)rr_resource(id, &size);
    if (!data || size != rr_cd32::model.rom_bytes) throw std::runtime_error("this executable does not hold the console's ROMs");
    return {data, data + size};
}

/* The player's own hints (F12): the instructions of the game the interpreter ran, for the next conversion. */
static void record(uint32_t pc, const uint8_t *bytes, unsigned size) { if (rr_feedback_enabled()) rr_feedback_note(RR_FB_AMIGA, pc, 0, bytes, size); }

static int run(int argc, char **argv) {
    std::string script, trace, report, save_to, load_from, observe, memory_to, blitter, capture, disc_path;
    const char *nvram = nullptr;
    unsigned frames = 0, save_at = 0, capture_every = 500, restart_at = 0;
    for (int i = 1; i < argc; i++) {
        const std::string word = argv[i];
        if (word == "--headless") { headless = true; continue; }
        if (word == "--reference") { reference = true; continue; }
        if (++i >= argc) return 2;
        const char *value = argv[i];
        if (word == "--frames") frames = (unsigned)std::strtoul(value, nullptr, 10);
        else if (word == "--script") script = value;
        else if (word == "--trace") trace = value;
        else if (word == "--report") report = value;
        else if (word == "--save-state") save_to = value;
        else if (word == "--save-at") save_at = (unsigned)std::strtoul(value, nullptr, 10);
        else if (word == "--load-state") load_from = value;
        else if (word == "--nvram") nvram = value;
        else if (word == "--observe") observe = value;
        else if (word == "--memory") memory_to = value;
        else if (word == "--blitter") blitter = value;
        else if (word == "--capture") capture = value;
        else if (word == "--capture-every") capture_every = (unsigned)std::strtoul(value, nullptr, 10);
        else if (word == "--restart-at") restart_at = (unsigned)std::strtoul(value, nullptr, 10);
        else if (word == "--disc") disc_path = value;
        else return 2;
    }
    if (frames > 1000000 || (headless && !frames) || !capture_every) return 2;
    if (SDL_Init(SDL_INIT_TIMER)) throw std::runtime_error(SDL_GetError());
    disc = std::make_unique<rr_cd32::PackDisc>(disc_path.empty() ? nullptr : disc_path.c_str());
    machine = std::make_unique<Machine>(rom(103), rom(104), RR_CD32_NTSC != 0);
    machine->insert(disc.get());
    if (!reference && !machine->code().native(true)) throw std::runtime_error("this build holds no native code");
    machine->code().observe(!observe.empty());
    saves_open(nvram);
    const uint64_t saves_start = saves_hash(saves_now());
    const std::vector<Press> presses = script.empty() ? std::vector<Press>{} : read_script(script);
    File rows;
    if (!trace.empty()) {
        rows = create(trace);
        std::fputs("frame,cpu,ram,image,sound,audible\n", rows.get());
    }
    if (!load_from.empty() && !rr16_state_file(wide(load_from).c_str(), true)) return 4;
    rr_feedback_start(!headless);                       /* without a window: only with RETRO_RECOMP_FEEDBACK=1 */
    if (!reference && observe.empty() && (!headless || rr_feedback_enabled())) machine->code().recorder = record;

    int result = 0;
    unsigned lit = 0, audible = 0;
    if (!headless) {
        result = rr_cd32_window(RR_CD32_TITLE);
    } else {
        size_t next = 0;
        Press held{};
        int typed = -2;                                 /* the key held; -2: whatever a loaded state holds */
        for (unsigned n = 0; n < frames && fault.empty(); n++) {
            const unsigned frame = rr_cd32_frame_index();
            for (; next < presses.size() && presses[next].frame <= frame; next++) held = presses[next];
            if (restart_at && n == restart_at) { rr_cd32_restart(); next = 0; held = {}; typed = -2; }
            if (held.more) {
                rr_cd32_mouse(held.dx, held.dy, held.buttons);
                if (typed != held.key) for (int key = 0; key < 128; key++) if (typed == -2 || key == typed || key == held.key) rr_cd32_key((unsigned)key, key == held.key);
                typed = held.key;
            }
            if (!rr_cd32_frame(held.pad, held.second)) break;
            const std::vector<uint32_t> &picture = machine->picture();
            lit += std::any_of(picture.begin(), picture.end(), [&](uint32_t pixel) { return pixel != picture[0]; });
            const std::vector<int16_t> &sound = machine->sound();
            const bool heard = std::any_of(sound.begin(), sound.end(), [](int16_t sample) { return sample != 0; });
            audible += heard;
            if (rows) {
                const Machine::Hashes h = machine->hashes();
                std::fprintf(rows.get(), "%u,%016llx,%016llx,%016llx,%016llx,%d\n", rr_cd32_frame_index(), (unsigned long long)h.cpu, (unsigned long long)h.ram,
                             (unsigned long long)h.image, (unsigned long long)h.sound, heard);
            }
            if (!save_to.empty() && save_at == rr_cd32_frame_index()) save_failed |= !rr16_state_file(wide(save_to).c_str(), false);
            if (!capture.empty() && rr_cd32_frame_index() % capture_every == 0) write_picture(capture);
        }
    }
    saves_flush(true);
    if (rows && std::fclose(rows.release())) throw std::runtime_error("cannot write the trace");
    if (!observe.empty()) machine->code().write_observations(observe);
    if (!memory_to.empty()) machine->write_memory(memory_to);
    if (!blitter.empty()) machine->code().write_blitter(blitter);
    if (!report.empty()) {
        const rr_cd32::Counts c = machine->code().counts();
        File file = create(report);
        std::fprintf(file.get(), "{\"stage\":\"cd32\",\"frames\":%u,\"reference\":%s,\"game_native\":%llu,\"game_interpreted\":%llu,\"rom_native\":%llu,\"rom_interpreted\":%llu,"
                     "\"translated\":%llu,\"swept\":%llu,\"lit_frames\":%u,\"audible_frames\":%u,\"save_failed\":%s,\"nvram_start_hash\":\"%016llx\",\"nvram_hash\":\"%016llx\","
                     "\"nvram_notice\":%u,\"shown\":[%d,%d,%d,%d]}\n", rr_cd32_frame_index(), reference ? "true" : "false", (unsigned long long)c.game_native, (unsigned long long)c.game_interpreted,
                     (unsigned long long)c.rom_native, (unsigned long long)c.rom_interpreted, (unsigned long long)c.translated, (unsigned long long)c.swept, lit, audible,
                     save_failed ? "true" : "false", (unsigned long long)saves_start, (unsigned long long)saves_hash(saves_now()), save.notice,
                     machine->shown().x, machine->shown().y, machine->shown().w, machine->shown().h);
        if (std::fclose(file.release())) throw std::runtime_error("cannot write the report");
    }
    rr_feedback_finish();
    if (!fault.empty()) throw std::runtime_error(fault);
    return result || save_failed ? 3 : 0;
}

static int start(int argc, char **argv) {
    int result = 3;
    try {
        result = run(argc, argv);
    } catch (const std::exception &e) {
        fault = e.what();
        std::fprintf(stderr, "%s\n", e.what());
        if (argc == 1) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, RR_CD32_TITLE, e.what(), nullptr);
    }
    std::fflush(stdout);
    std::fflush(stderr);
    std::_Exit(result);                                 /* the Core's destructor waits for a thread this program never starts */
}

#ifdef _WIN32
int main(void) {
    int argc = 0;
    wchar_t **given = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!given) return 3;
    std::vector<std::string> words;
    for (int i = 0; i < argc; i++) {
        std::string word((size_t)WideCharToMultiByte(CP_UTF8, 0, given[i], -1, nullptr, 0, nullptr, nullptr), 0);
        WideCharToMultiByte(CP_UTF8, 0, given[i], -1, word.data(), (int)word.size(), nullptr, nullptr);
        words.push_back(word);
    }
    std::vector<char *> argv;
    for (std::string &word : words) argv.push_back(word.data());
    argv.push_back(nullptr);
    return start(argc, argv.data());
}
#else
int main(int argc, char **argv) { return start(argc, argv); }
#endif
