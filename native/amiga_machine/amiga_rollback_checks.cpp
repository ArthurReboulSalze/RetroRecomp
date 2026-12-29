// The in-process snapshot of an Amiga multiplayer session (rollback: amiga_session.h, rr_amiga_snap_*), checked without a game.
// Original Retro-Recomp code, MIT. tools/amiga_rollback_selftest.py authors a slave (its own 68000 program: copper, one bitplane,
// blits, audio DMA, VBL / copper / blitter / CIA-A / audio interrupts, a save and two loads through resload) and runs this program
// on it, once per model. A check, never part of a game.
//
//   amiga_rollback_checks SLAVE SCORE MODEL WARM FRAMES     (MODEL 0: the Amiga 500, 1: the Amiga 1200)
//   amiga_rollback_checks SLAVE SCORE MODEL commit FOLDER host|guest     (the saves at a match's clean end: commit_check)
//   amiga_rollback_checks SLAVE SCORE MODEL sixty FOLDER VBL     (a program that goes to 60 Hz at that VBL: sixty_check)
//   amiga_rollback_checks SLAVE SCORE MODEL images FOLDER N[@SEED]      (images and quick states of authored bytes: images_check)
//
// Prints one JSON line; exit status 0 only when every check holds:
//   neutral    a snapshot taken after every frame changes nothing the machine does (registers, RAM, picture, sound of every frame);
//   same_bytes two saves of one state, over buffers of other bytes, are the same bytes;
//   replay     a load at frame k, then the same frames: the same frames as the first time, and the same digests;
//   at_once    right after a load, before any frame: its digest and a new save are those of the saved frame;
//   leftover   a load in the middle of what a frame left to do (no snapshot since): its digest too, nothing of the timeline left runs on;
//   refused    a load of another size or of foreign bytes is refused and the machine left as it was;
//   saves      the game's save went to the session's memory, and a load before it takes it back (the digest holds the saves);
//   boot       the image taken before the first frame, which a match's restart goes back to, still loads at the end, at any CPU speed;
//   no_alloc   no allocation inside snap_save or snap_load.
#include "amiga_session.h"
#include "rr_resload.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <functional>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>
#include <string>
#include <vector>

// Every allocation of the process is counted (the session's and vAmiga's): a snapshot call must make none.
static std::atomic<unsigned long long> allocations{0};
void *operator new(std::size_t n) {
    allocations++;
    if (void *p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void *operator new[](std::size_t n) { return operator new(n); }
void operator delete(void *p) noexcept { std::free(p); }
void operator delete[](void *p) noexcept { std::free(p); }
void operator delete(void *p, std::size_t) noexcept { std::free(p); }
void operator delete[](void *p, std::size_t) noexcept { std::free(p); }

static std::vector<uint8_t> read_file(const char *path) {
    std::vector<uint8_t> out;
    FILE *f = fopen(path, "rb");
    if (!f) return out;
    uint8_t buffer[65536];
    size_t n;
    while ((n = fread(buffer, 1, sizeof buffer, f)) > 0) out.insert(out.end(), buffer, buffer + n);
    fclose(f);
    return out;
}

// What a frame did, read without touching the machine: registers, RAM, picture and sound.
struct Print {
    uint64_t ram, video, pcm;
    uint32_t pc, sr, d[8], a[8];
    bool operator==(const Print &o) const {
        return ram == o.ram && video == o.video && pcm == o.pcm && pc == o.pc && sr == o.sr && !memcmp(d, o.d, sizeof d) && !memcmp(a, o.a, sizeof a);
    }
};

static Print print_of(const RrAmigaSession *s) {
    RrAmigaFrameInfo info;
    rr_amiga_frame_info(s, &info);
    Print p;
    p.ram = info.ram; p.video = info.video; p.pcm = info.pcm; p.pc = info.pc; p.sr = info.sr;
    memcpy(p.d, info.d, sizeof p.d); memcpy(p.a, info.a, sizeof p.a);
    return p;
}

static std::string failures;
static void fail_check(const char *what, long at) {
    if (!failures.empty()) failures += ",";
    failures += "\"" + std::string(what) + "@" + std::to_string(at) + "\"";
}

static bool exists(const std::string &path) {
    FILE *f = fopen(path.c_str(), "rb");
    if (f) fclose(f);
    return f != nullptr;
}

// The saves at a match's clean end (RrhkMachine.session_save_commit), one seat per run (the process holds one session). FOLDER/saves
// is the seat's save folder, prepared by the tool: "score" (64 bytes of 0x11), "keep" ("keep"), and an older backup
// FOLDER/saves.bak/score ("older"). The program reads "score" at its VBL 40 and saves it at 120 (tools/amiga_rollback_selftest.py).
//   host   plays on its own saves; after 170 frames the commit writes "score" as the session's memory holds it, the previous bytes
//          (0x11) kept in saves.bak/score, "keep" left alone (unchanged: no backup), no temporary left; a second commit moves nothing;
//   guest  plays on the host's image (session_save_put), never commits (the kit calls the hook on the host only): its folder after
//          the match is byte for byte what it was.
static int commit_check(const std::vector<uint8_t> &slave, const std::vector<uint8_t> &score, int model, const std::string &folder, bool host) {
    RrAmigaFile file = {"score", score.data(), (uint32_t)score.size()};
    const std::string saves = folder + "/saves", backup = folder + "/saves.bak";
    RrAmigaGame game;
    memset(&game, 0, sizeof game);
    game.slave = slave.data(); game.slave_size = (uint32_t)slave.size();
    game.files = &file; game.file_count = 1;
    game.model = model;
    game.session = 1;
    game.save_dir = saves.c_str();
    const std::vector<uint8_t> before_score = read_file((saves + "/score").c_str()), before_keep = read_file((saves + "/keep").c_str()),
                               before_backup = read_file((backup + "/score").c_str());
    if (before_score != std::vector<uint8_t>(64, 0x11) || before_keep.size() != 4 || before_backup.size() != 5) fail_check("commit_folder_prepared", 0);
    char error[512] = {0};
    RrAmigaSession *s = rr_amiga_open(&game, error, sizeof error);
    if (!s) { fprintf(stderr, "open: %s\n", error); return 2; }
    if (!host) {
        std::vector<uint8_t> image = {'R', 'R', 'S', 'V', 5, 0, 's', 'c', 'o', 'r', 'e', 0, 64, 0, 0, 0};
        for (int k = 0; k < 64; k++) image.push_back((uint8_t)(0xC0 ^ k));
        if (!rr_amiga_session_save_put(s, image.data(), image.size())) fail_check("commit_guest_put", 0);
    }
    for (long at = 0; at < 170; at++) {
        rr_amiga_side_effects(s, 0);            // as the kit holds every seat from SETUP to the end
        if (rr_amiga_frame(s) != 0) { fprintf(stderr, "frame %ld: %s\n", at, rr_amiga_error(s)); return 2; }
    }
    // Nothing reached a disk during the match, on either seat.
    if (read_file((saves + "/score").c_str()) != before_score || read_file((backup + "/score").c_str()) != before_backup)
        fail_check("commit_quiet_match", 0);
    // The session's memory: the last entry of each name.
    std::vector<uint8_t> image(rr_amiga_session_save(s, nullptr, 0));
    if (image.size() < 4 || rr_amiga_session_save(s, image.data(), image.size()) != image.size()) fail_check("commit_image", 0);
    std::vector<std::pair<std::string, std::vector<uint8_t>>> last;
    for (size_t at = 4; at + 7 <= image.size();) {
        const size_t length = image[at] | image[at + 1] << 8;
        const uint32_t n = image[at + 3 + length] | image[at + 4 + length] << 8 | image[at + 5 + length] << 16 | (uint32_t)image[at + 6 + length] << 24;
        const std::string name((const char *)image.data() + at + 2, length);
        last.erase(std::remove_if(last.begin(), last.end(), [&](auto &e) { return e.first == name; }), last.end());
        if (!image[at + 2 + length]) last.emplace_back(name, std::vector<uint8_t>(image.begin() + at + 7 + length, image.begin() + at + 7 + length + n));
        at += 7 + length + n;
    }
    const auto final_score = std::find_if(last.begin(), last.end(), [](auto &e) { return e.first == "score"; });
    if (final_score == last.end() || final_score->second.size() != 64 || final_score->second == before_score) fail_check("commit_game_saved", 0);
    if (host) {
        int changed = 0;
        if (!rr_amiga_session_save_commit(s, &changed) || !changed) fail_check("commit_written", 0);
        for (auto &e : last)
            if (read_file((saves + "/" + e.first).c_str()) != e.second) fail_check(("commit_file_" + e.first).c_str(), 0);
        if (read_file((backup + "/score").c_str()) != before_score) fail_check("commit_backup", 0);
        if (read_file((saves + "/keep").c_str()) != before_keep || exists(backup + "/keep")) fail_check("commit_unchanged_left", 0);
        if (exists(saves + "/score.tmp") || exists(backup + "/score.tmp")) fail_check("commit_temporary", 0);
        changed = 0;
        if (!rr_amiga_session_save_commit(s, &changed) || changed || read_file((backup + "/score").c_str()) != before_score) fail_check("commit_again", 0);
    } else {
        if (read_file((saves + "/score").c_str()) != before_score || read_file((saves + "/keep").c_str()) != before_keep ||
            read_file((backup + "/score").c_str()) != before_backup || exists(saves + "/score.tmp"))
            fail_check("commit_guest_untouched", 0);
    }
    printf("{\"model\": %d, \"role\": \"%s\", \"files\": %zu, \"failures\": [%s], \"passed\": %s}\n", model, host ? "host" : "guest",
           last.size(), failures.c_str(), failures.empty() ? "true" : "false");
    fflush(stdout);
    _Exit(failures.empty() ? 0 : 1);
}

// What an image may hold: a real one of this program, then bodies of authored bytes. Each is either refused, and the machine is then where
// it was (its digest), or taken, and the machine runs. The parts of an image (amiga_session.cpp, SnapHead): magic, the sizes of the
// machine, the sound, the saves, the rows; the inputs and the keys; the resload state; then the four parts.
struct Parts {
    std::vector<uint8_t> head, machine, audio, saves, rows;
    RrResload rl;
    static constexpr size_t HEAD = 312;
    explicit Parts(const std::vector<uint8_t> &image) {
        uint32_t size[4];
        memcpy(size, image.data(), sizeof size);
        const uint8_t *p = image.data();
        head.assign(p, p + HEAD); p += HEAD;
        memcpy(&rl, p, sizeof rl); p += sizeof rl;
        machine.assign(p, p + size[1]); p += size[1];
        audio.assign(p, p + size[2]); p += size[2];
        saves.assign(p, p + size[3]); p += size[3];
        rows.assign(p, image.data() + image.size());
    }
    std::vector<uint8_t> image() const {
        std::vector<uint8_t> out = head;
        const uint32_t size[3] = {(uint32_t)machine.size(), (uint32_t)audio.size(), (uint32_t)saves.size()};
        memcpy(out.data() + 4, size, sizeof size);
        out.insert(out.end(), (const uint8_t *)&rl, (const uint8_t *)&rl + sizeof rl);
        for (auto *part : {&machine, &audio, &saves, &rows}) out.insert(out.end(), part->begin(), part->end());
        return out;
    }
};

static std::vector<uint8_t> entry(const std::string &name, uint8_t removed, uint32_t size, size_t bytes) {
    std::vector<uint8_t> out = {(uint8_t)name.size(), (uint8_t)(name.size() >> 8)};
    out.insert(out.end(), name.begin(), name.end());
    out.push_back(removed);
    for (int b = 0; b < 4; b++) out.push_back((uint8_t)(size >> (8 * b)));
    out.insert(out.end(), bytes, 0x5A);
    return out;
}

static uint64_t fnv(const std::vector<uint8_t> &data) {
    uint64_t h = 14695981039346656037ull;
    for (uint8_t v : data) { h ^= v; h *= 1099511628211ull; }
    return h;
}

static uint64_t be64_at(const std::vector<uint8_t> &data, size_t at) { uint64_t v = 0; for (int k = 0; k < 8; k++) v = v << 8 | data[at + k]; return v; }
static void put_be64(std::vector<uint8_t> &data, size_t at, uint64_t v) { for (int k = 0; k < 8; k++) data[at + k] = (uint8_t)(v >> (56 - 8 * k)); }

static int images_check(const std::vector<uint8_t> &slave, const std::vector<uint8_t> &score, int model, const std::string &folder, int mutations, uint64_t seed) {
    RrAmigaFile file = {"score", score.data(), (uint32_t)score.size()};
    RrAmigaGame game;
    memset(&game, 0, sizeof game);
    game.slave = slave.data(); game.slave_size = (uint32_t)slave.size();
    game.files = &file; game.file_count = 1;
    game.model = model;
    game.session = 1;
    char error[512] = {0};
    RrAmigaSession *s = rr_amiga_open(&game, error, sizeof error);
    if (!s) { fprintf(stderr, "open: %s\n", error); return 2; }
    auto run = [&](int frames) { for (int n = 0; n < frames; n++) if (rr_amiga_frame(s) != 0) return false; return true; };
    if (!run(130)) { fprintf(stderr, "warm: %s\n", rr_amiga_error(s)); return 2; }       // past the save at 120, before the load at 160
    std::vector<uint8_t> real(rr_amiga_snap_bound(s));
    real.resize(rr_amiga_snap_save(s, real.data(), real.size()));
    if (real.empty()) { fail_check("save", 0); return 1; }
    const uint64_t here = rr_amiga_digest(s);
    const std::string state = folder + "/real.rrstate", crafted = folder + "/crafted.rrstate";
    if (rr_amiga_state_save(s, state.c_str(), "abi", "identity")) fail_check("state_save", 0);
    const uint64_t at_state = rr_amiga_digest(s);
    std::vector<Print> plain;
    for (int n = 0; n < 45; n++) { if (!run(1)) fail_check("plain", n); plain.push_back(print_of(s)); }

    const Parts whole(real);
    if (whole.image() != real || whole.saves.empty()) fail_check("parts", 0);
    for (size_t i = 0; i < sizeof whole.rl.host; i++)
        if (((const uint8_t *)&whole.rl)[i]) { fail_check("host_addresses_left_out", (long)i); break; }
    long refusals = 0, taken = 0;
    auto back = [&] { if (!rr_amiga_snap_load(s, real.data(), real.size()) || rr_amiga_digest(s) != here) fail_check("back", refusals + taken); };
    back();
    auto refused = [&](const char *what, long index, const std::vector<uint8_t> &image) {
        // A buffer of exactly the image's size: a read past its end is a read past the allocation.
        std::vector<uint8_t> body(image);
        body.shrink_to_fit();
        if (rr_amiga_snap_load(s, body.data(), body.size())) { fail_check(what, index); run(40); back(); return; }
        refusals++;
        if (rr_amiga_digest(s) != here) { fail_check((std::string(what) + "_untouched").c_str(), index); back(); }
    };
    auto accepted = [&](const char *what, long index, const std::vector<uint8_t> &image) {
        if (!rr_amiga_snap_load(s, image.data(), image.size()) || !run(40)) fail_check(what, index); else taken++;
        back();
    };
    auto with = [&](const std::function<void(Parts &)> &change) { Parts parts = whole; change(parts); return parts.image(); };
    auto saves = [&](const std::vector<uint8_t> &bytes) { return with([&](Parts &p) { p.saves = bytes; }); };

    // The saves. Entries cut at every byte, lengths and sizes past the end, names the folder could not hold.
    const std::vector<uint8_t> good = entry("score", 0, 64, 64);
    for (size_t n = 1; n < good.size(); n++) refused("saves_cut", (long)n, saves(std::vector<uint8_t>(good.begin(), good.begin() + n)));
    for (size_t n = 1; n < 8; n++) { auto two = good; two.insert(two.end(), n, 0); if (n != 7) refused("saves_tail", (long)n, saves(two)); }
    long index = 0;
    for (uint32_t size : {65u, 66u, 0x10000u, 0x200000u, 0x7FFFFFFFu, 0x80000000u, 0xFFFFFFF4u, 0xFFFFFFFFu})
        refused("saves_size", index++, saves(entry("score", 0, size, 64)));
    for (uint16_t length : {6, 12, 70, 0x7FFF, 0xFFFF}) {
        auto bytes = good;
        bytes[0] = (uint8_t)length; bytes[1] = (uint8_t)(length >> 8);
        for (size_t k = 7; k < bytes.size(); k++) bytes[k] = 0xFF;
        refused("saves_name_length", length, saves(bytes));
    }
    index = 0;
    for (const std::string &name : {std::string(), std::string(".."), std::string("../x"), std::string("a/../b"), std::string("/a"), std::string("a/"),
                                    std::string("c:x"), std::string("a\\b"), std::string("a\0b", 3), std::string("a//b"), std::string(".")})
        refused("saves_name", index++, saves(entry(name, 0, 4, 4)));
    refused("saves_removed_flag", 0, saves(entry("score", 2, 4, 4)));
    refused("saves_too_large", 0, saves(entry("big", 0, (2u << 20) - 9, (2u << 20) - 9)));
    accepted("saves_none", 0, saves({}));
    accepted("saves_full", 0, saves(entry("big", 0, (2u << 20) - 10, (2u << 20) - 10)));   // then the game saves again: compaction
    { auto two = good; auto more = entry("a long name, longer than what a string holds by itself", 1, 0, 0); two.insert(two.end(), more.begin(), more.end());
      accepted("saves_two", 0, saves(two)); }

    // The resload state. What the install fixed, at its extremes; strings without an end; slots; a Kickstart this game does not have.
    struct Field { const char *name; size_t at, size; };
#define F(field) {#field, offsetof(RrResload, field), sizeof(((RrResload *)nullptr)->field)}
    const Field fixed[] = {F(slave_base), F(slave_version), F(slave_flags), F(custom), F(button_wait), F(attn_flags), F(chip_rev), F(eclock), F(monitor),
                           F(exp_mem_size), F(exp_mem), F(keytrans), F(scratch), F(time_days), F(time_mins), F(time_ticks)};
    const Field texts[] = {F(message), F(kick_name), F(kick_wanted_name)};
    const Field open[] = {F(cbswitch), F(cbaf), F(io_error), F(unknown_tags), F(calls), F(refused_offset), F(abort_reason), F(kick_size), F(kick_crc),
                          F(kick_wanted_size), F(kick_wanted_crc), F(kick_wanted_count), F(scan_generation)};
#undef F
    auto field = [&](const Field &f, uint8_t value) { return with([&](Parts &p) { memset((uint8_t *)&p.rl + f.at, value, f.size); }); };
    for (const Field &f : fixed)
        for (uint8_t value : {0x00, 0x01, 0x7F, 0x80, 0xFF}) {
            std::vector<uint8_t> bytes(f.size, value);
            if (memcmp((const uint8_t *)&whole.rl + f.at, bytes.data(), f.size)) refused(f.name, value, field(f, value));
        }
    for (const Field &f : texts) refused(f.name, 0, field(f, 0xFF));
    for (const Field &f : open) for (uint8_t value : {0x00, 0x7F, 0x80, 0xFF}) accepted(f.name, value, field(f, value));
    for (int slot = 0; slot < RR_SCAN_SLOTS; slot++) {
        refused("scan_dir", slot, with([&](Parts &p) { memset(p.rl.scans[slot].dir, 'a', sizeof p.rl.scans[slot].dir); }));
        refused("scan_slot", slot, with([&](Parts &p) { p.rl.scans[slot].token = (uint16_t)(0x10 | ((slot + 1) & 15)); }));
        accepted("scan_good", slot, with([&](Parts &p) { p.rl.scans[slot].token = (uint16_t)(0xFFF0 | slot); memset(p.rl.scans[slot].dir, 'a', 255); p.rl.scans[slot].dir[255] = 0; }));
    }
    for (uint32_t size : {0u, 1u, 0x40000u, 0x80000u, 0xFFFFFFFFu}) refused("kick_loaded", (long)size, with([&](Parts &p) { p.rl.kick_loaded = 1; p.rl.kick_size = size; }));
    refused("kick_loaded_flag", 0, with([&](Parts &p) { p.rl.kick_loaded = 2; }));
    accepted("host_addresses", 0, with([&](Parts &p) { memset(&p.rl.host, 0xFF, sizeof p.rl.host); }));      // never taken from an image

    // The head: the magic, the rows, the inputs (32: two joysticks, two buttons, port 1), the keys (52 and 180).
    for (int at : {0, 16}) refused("head", at, with([&](Parts &p) { memset(p.head.data() + at, 0xFF, 4); }));
    for (int at : {32, 36, 40, 44, 48}) refused("head", at, with([&](Parts &p) { memset(p.head.data() + at, 0xFF, 4); }));
    for (int at : {52, 179, 180, 307}) refused("head", at, with([&](Parts &p) { p.head[at] = 2; }));
    accepted("frame", 0, with([&](Parts &p) { memset(p.head.data() + 24, 0x7F, 8); }));
    for (int part = 0; part < 4; part++)
        for (uint32_t size : {0u, 1u, 0x7FFFFFFFu, 0xFFFFFFFFu}) {
            if (part == 3 && !size) continue;
            auto image = real;
            uint32_t was;
            memcpy(&was, image.data() + 4 * part + 4, 4);
            if (was == size) continue;
            memcpy(image.data() + 4 * part + 4, &size, 4);
            refused("part_size", part, image);
        }
    for (size_t n = 1; n <= 64; n++) refused("cut", (long)n, std::vector<uint8_t>(real.begin(), real.begin() + real.size() * n / 65));
    refused("empty", 0, {});

    // The sound: each sampler's count (the first one is at 0), one byte less, one more.
    for (int64_t count : {(int64_t)-1, INT64_MIN, INT64_MAX, (int64_t)1 << 32, (int64_t)100000}) refused("sound_count", (long)(count >> 8), with([&](Parts &p) { memcpy(p.audio.data(), &count, 8); }));
    refused("sound_less", 0, with([&](Parts &p) { p.audio.pop_back(); }));
    refused("sound_more", 0, with([&](Parts &p) { p.audio.push_back(0); }));

    // The machine: each component's size, then the lengths its reader takes from the data. The memory is the largest component: its six sizes
    // stand before its bytes. The last byte of a floppy drive says a disk is inserted (4), and the state of the parts no game uses is this
    // machine's own (15, the diagnostic board's being empty): 18 components refuse a change of their last byte.
    std::vector<std::pair<size_t, size_t>> components;
    for (size_t at = 0; at + 16 <= whole.machine.size(); at += (size_t)be64_at(whole.machine, at)) components.emplace_back(at, (size_t)be64_at(whole.machine, at));
    const auto memory = *std::max_element(components.begin(), components.end(), [](auto &a, auto &b) { return a.second < b.second; });
    auto sizes_at = [&](const std::vector<uint8_t> &data, std::pair<size_t, size_t> c) -> size_t {
        for (size_t at = c.first + 16; at + 48 < c.first + std::min<size_t>(c.second, 65536); at++) {          // the six sizes that end exactly at the component's end
            uint64_t sum = 48;
            for (int k = 0; k < 6; k++) { const uint64_t v = be64_at(data, at + 8 * k); if (v > (16u << 20)) { sum = 0; break; } sum += v; }
            if (sum > 0x80000 && at + sum == c.first + c.second) return at;
        }
        return 0;
    };
    const size_t sizes = sizes_at(whole.machine, memory);
    if (!sizes) fail_check("memory_sizes_found", 0);
    const uint64_t wrong[] = {1, 0x200000, 0x7FFFFFFF, 0x80000000ull, 0xFFFFFFFFull, 0xFFFFFFFFFFFFFFFFull, 0xFFFFFFFFFFF80000ull};
    for (int k = 0; k < 6 && sizes; k++)
        for (uint64_t value : wrong)
            if (value != be64_at(whole.machine, sizes + 8 * k)) refused("memory_size", k, with([&](Parts &p) { put_be64(p.machine, sizes + 8 * k, value); }));
    for (size_t c = 0; c < components.size(); c++)
        for (uint64_t value : {(uint64_t)0, (uint64_t)16, components[c].second + 1, ~(uint64_t)0})
            if (value != components[c].second) refused("component_size", (long)c, with([&](Parts &p) { put_be64(p.machine, components[c].first, value); }));
    long shape = 0;
    for (auto &c : components) {
        if (c == memory || c.second <= 16) continue;
        const auto image = with([&](Parts &p) { p.machine[c.first + c.second - 1] ^= 1; });
        if (!rr_amiga_snap_load(s, image.data(), image.size())) shape++;
        back();
    }
    if (shape != 18) fail_check("parts_refused", shape);

    // The quick state of the same moment, read from a file: its checksum made again, so only the checks stand between the bytes and the machine.
    const std::vector<uint8_t> saved = read_file(state.c_str());
    if (rr_amiga_state_load(s, state.c_str(), "abi", "identity") || rr_amiga_digest(s) != at_state) fail_check("state_back", 0);
    back();
    const size_t rl_at = 200, keys_at = rl_at + sizeof(RrResload), snapshot_at = keys_at + 128;
    auto state_refused = [&](const char *what, long at, const std::function<void(std::vector<uint8_t> &)> &change) {
        std::vector<uint8_t> data = saved;
        change(data);
        if (data.size() >= 200) {
            memset(data.data() + 192, 0, 8);
            const uint64_t sum = fnv(data);
            memcpy(data.data() + 192, &sum, 8);
        }
        FILE *f = fopen(crafted.c_str(), "wb");
        if (!f || fwrite(data.data(), 1, data.size(), f) != data.size()) fail_check("crafted_written", at);
        if (f) fclose(f);
        if (rr_amiga_state_load(s, crafted.c_str(), "abi", "identity") != 3) { fail_check(what, at); run(40); back(); return; }
        refusals++;
        if (rr_amiga_digest(s) != here) { fail_check((std::string(what) + "_untouched").c_str(), at); back(); }
    };
    auto fill = [](size_t at, size_t n, uint8_t v) { return [=](std::vector<uint8_t> &d) { memset(d.data() + at, v, n); }; };
    for (const Field &f : fixed) state_refused("state_fixed", (long)f.at, fill(rl_at + f.at, f.size, 0xA5));
    for (const Field &f : texts) state_refused("state_text", (long)f.at, fill(rl_at + f.at, f.size, 0xFF));
    state_refused("state_scan", 0, fill(rl_at + offsetof(RrResload, scans), sizeof(RrScan), 0x41));
    state_refused("state_kick", 0, [&](std::vector<uint8_t> &d) { d[rl_at + offsetof(RrResload, kick_loaded)] = 1; });
    for (size_t at : {168, 172, 176, 188}) state_refused("state_inputs", (long)at, fill(at, 4, 0xFF));          // joy, the mouse's buttons, port 1
    state_refused("state_keys", 0, fill(keys_at, 128, 0xFF));
    {
        uint32_t snapshot_size;
        memcpy(&snapshot_size, saved.data() + 180, 4);
        const size_t header = snapshot_size - whole.machine.size(), machine = snapshot_at + header;      // the same walk after the file's header
        for (int k = 0; k < 6 && sizes; k++) for (uint64_t value : {(uint64_t)0x1000, (uint64_t)0xFFFFFFFFFFF80000ull})
            state_refused("state_memory", k, [&](std::vector<uint8_t> &d) { put_be64(d, machine + sizes + 8 * k, value); });
        state_refused("state_compressed", 0, [&](std::vector<uint8_t> &d) { d[snapshot_at + 10] = 2; });
        state_refused("state_magic", 0, [&](std::vector<uint8_t> &d) { d[snapshot_at] ^= 0xFF; });
        const size_t sound = snapshot_at + snapshot_size;
        state_refused("state_sound", 0, fill(sound, 8, 0xFF));
    }
    for (size_t n = 0; n <= 32; n++) state_refused("state_cut", (long)n, [&](std::vector<uint8_t> &d) { d.resize(200 + (d.size() - 200) * n / 33); });
    state_refused("state_more", 0, [](std::vector<uint8_t> &d) { d.push_back(0); });

    // The real image still loads and plays the same, after all this.
    back();
    for (int n = 0; n < 45; n++) if (!run(1) || !(print_of(s) == plain[n])) { fail_check("plays_the_same", n); break; }

    // A campaign, off by default (N 0): bytes of the real image changed at random anywhere, and the frames after it. A count, never a proof.
    long loaded = 0;
    uint64_t random = 0x9E3779B97F4A7C15ull ^ (uint64_t)model ^ seed << 8;
    auto next = [&] { random ^= random << 13; random ^= random >> 7; random ^= random << 17; return random; };
    for (int n = 0; n < mutations; n++) {
        auto image = real;
        for (int k = (int)(next() % 8) + 1; k > 0; k--) {
            const auto &c = components[next() % components.size()];            // a component first: most bytes are RAM
            const size_t at = Parts::HEAD + sizeof(RrResload) + c.first + 16 + next() % std::max<size_t>(1, std::min<size_t>(c.second - 16, 8192));
            if (at < image.size()) image[at] = (uint8_t)next();
        }
        fprintf(stderr, "mutation %d\n", n);
        if (rr_amiga_snap_load(s, image.data(), image.size())) { loaded++; run(3); }
        rr_amiga_snap_load(s, real.data(), real.size());
    }
    printf("{\"model\": %d, \"role\": \"images\", \"refused\": %ld, \"taken\": %ld, \"components\": %zu, \"mutations\": %d, \"mutations_loaded\": %ld, \"failures\": [%s], \"passed\": %s}\n",
           model, refusals, taken, components.size(), mutations, loaded, failures.c_str(), failures.empty() ? "true" : "false");
    fflush(stdout);
    _Exit(failures.empty() ? 0 : 1);
}

// A program that goes to 60 Hz: a long frame has 263 lines, so the picture's rows from FIRST_UNDRAWN on (row 0 is line 32) are not drawn. They are
// black, in all of vAmiga's textures, and a quick state (a load clears the textures, as a new process) shows the pictures of the timeline that went on.
static int sixty_check(const std::vector<uint8_t> &slave, const std::vector<uint8_t> &score, int model, const std::string &folder, int at) {
    static constexpr int LAST_BEFORE = 24, AFTER = 24, FIRST_UNDRAWN = 263 - 32;
    RrAmigaFile file = {"score", score.data(), (uint32_t)score.size()};
    RrAmigaGame game;
    memset(&game, 0, sizeof game);
    game.slave = slave.data(); game.slave_size = (uint32_t)slave.size();
    game.files = &file; game.file_count = 1;
    game.model = model;
    char error[512] = {0};
    RrAmigaSession *s = rr_amiga_open(&game, error, sizeof error);
    if (!s) { fprintf(stderr, "open: %s\n", error); return 2; }
    int drawn_before = 0, drawn_after = 0, height = 0;
    long samples = 0;
    // The lit rows from FIRST_UNDRAWN on, of one picture.
    auto lit = [&] {
        int width = 0, rows = 0;
        const uint32_t *px = rr_amiga_picture(s, &width, &height);
        for (int y = FIRST_UNDRAWN; y < height; y++)
            for (int x = 0; x < width; x++) if (px[(size_t)y * width + x] & 0xFFFFFFu) { rows++; break; }
        return rows;
    };
    auto step = [&](long n) {
        if (rr_amiga_frame(s) != 0) { fprintf(stderr, "frame %ld: %s\n", n, rr_amiga_error(s)); _Exit(2); }
        RrAmigaFrameInfo info;
        rr_amiga_frame_info(s, &info);
        samples = info.samples;
        return print_of(s);
    };
    long samples_before = 0, samples_after = 0;
    for (int n = 0; n < at + 40; n++) {
        step(n);
        if (n >= at - LAST_BEFORE && n < at - 8) { drawn_before = std::max(drawn_before, lit()); samples_before += samples; }
        if (n >= at + 8 && n < at + 32) drawn_after = std::max(drawn_after, lit());
        if (n >= at + 8 && n < at + 24) samples_after += samples;
    }
    if (height != RR_AMIGA_PICTURE_LINES_PAL) fail_check("height", height);
    if (!drawn_before) fail_check("lit_at_50_hz", 0);              // the control: these rows show something while the frame draws them
    if (drawn_after) fail_check("undrawn_rows_black", drawn_after);
    const std::string state = folder + "/sixty.rrstate";
    if (rr_amiga_state_save(s, state.c_str(), "abi", "identity")) fail_check("state_save", 0);
    std::vector<Print> plain;
    for (int n = 0; n < AFTER; n++) plain.push_back(step(n));
    if (rr_amiga_state_load(s, state.c_str(), "abi", "identity")) { fail_check("state_load", 0); return 1; }
    for (int n = 0; n < AFTER; n++) if (!(step(n) == plain[n])) { fail_check("state_continues", n); break; }
    printf("{\"model\": %d, \"role\": \"sixty\", \"rows_lit_at_50_hz\": %d, \"rows_lit_at_60_hz\": %d, \"samples_16_frames\": [%ld, %ld], \"failures\": [%s], \"passed\": %s}\n",
           model, drawn_before, drawn_after, samples_before, samples_after, failures.c_str(), failures.empty() ? "true" : "false");
    fflush(stdout);
    _Exit(failures.empty() ? 0 : 1);
}

// A program that plays Paula's channels one at a time, 0 to 3, with a silence before each: channels 0 and 3 are the left side's and 1 and 2 the
// right one's, as an Amiga 500 and an Amiga 1200 are wired, both as the machine starts and after a quick state was loaded; the other side has the
// little vAmiga's panning leaves it, the same for each.
static int sides_check(const std::vector<uint8_t> &slave, const std::vector<uint8_t> &score, int model, const std::string &folder) {
    static constexpr double LOUD = 1000, LEAK = 0.146447 / 0.853553;       // the loudest a silence never is; sin(45 degrees) on either side of a half
    RrAmigaFile file = {"score", score.data(), (uint32_t)score.size()};
    RrAmigaGame game;
    memset(&game, 0, sizeof game);
    game.slave = slave.data(); game.slave_size = (uint32_t)slave.size();
    game.files = &file; game.file_count = 1;
    game.model = model;
    char error[512] = {0};
    RrAmigaSession *s = rr_amiga_open(&game, error, sizeof error);
    if (!s) { fprintf(stderr, "open: %s\n", error); return 2; }
    // The sides' loudness in each frame, then the middle frame of each stretch of sound: one channel each.
    std::string told;
    auto listen = [&](const char *when) {
        std::vector<std::array<double, 2>> stretch;
        int channel = 0;
        for (int n = 0; n < 1000 && channel < 4; n++) {
            if (rr_amiga_frame(s) != 0) { fprintf(stderr, "frame %d: %s\n", n, rr_amiga_error(s)); _Exit(2); }
            int16_t pcm[2 * 4096];
            const size_t count = rr_amiga_audio(s, pcm, 4096);
            std::array<double, 2> level{};
            for (size_t i = 0; i < 2 * count; i++) level[i % 2] += (double)pcm[i] * pcm[i];
            for (double &v : level) v = std::sqrt(v / (double)std::max<size_t>(1, count));
            if (std::max(level[0], level[1]) > LOUD) { stretch.push_back(level); continue; }
            if (stretch.empty()) continue;
            const std::array<double, 2> &middle = stretch[stretch.size() / 2];
            const int loud = channel == 1 || channel == 2;
            if (!(middle[loud] > middle[!loud])) fail_check((std::string(when) + "_side_of_channel").c_str(), channel);
            if (std::fabs(middle[!loud] / middle[loud] - LEAK) > 0.02) fail_check((std::string(when) + "_width_of_channel").c_str(), channel);
            char text[96];
            snprintf(text, sizeof text, "%s[%.0f, %.0f]", told.empty() ? "" : ", ", middle[0], middle[1]);
            told += text;
            stretch.clear();
            channel++;
        }
        if (channel != 4) fail_check((std::string(when) + "_channels_heard").c_str(), channel);
    };
    const std::string state = folder + "/sides.rrstate";
    if (rr_amiga_state_save(s, state.c_str(), "abi", "identity")) fail_check("state_save", 0);
    listen("start");
    if (rr_amiga_state_load(s, state.c_str(), "abi", "identity")) fail_check("state_load", 0);
    listen("state");
    printf("{\"model\": %d, \"role\": \"sides\", \"left_right\": [%s], \"failures\": [%s], \"passed\": %s}\n", model, told.c_str(), failures.c_str(), failures.empty() ? "true" : "false");
    fflush(stdout);
    _Exit(failures.empty() ? 0 : 1);
}

int main(int argc, char **argv) {
    if (argc == 6 && !strcmp(argv[4], "sides"))
        return sides_check(read_file(argv[1]), read_file(argv[2]), atoi(argv[3]), argv[5]);
    if (argc == 7 && !strcmp(argv[4], "sixty"))
        return sixty_check(read_file(argv[1]), read_file(argv[2]), atoi(argv[3]), argv[5], atoi(argv[6]));
    if (argc == 7 && !strcmp(argv[4], "images"))
        return images_check(read_file(argv[1]), read_file(argv[2]), atoi(argv[3]), argv[5], atoi(argv[6]), strchr(argv[6], '@') ? strtoull(strchr(argv[6], '@') + 1, nullptr, 10) : 0);
    if (argc == 7 && !strcmp(argv[4], "commit"))
        return commit_check(read_file(argv[1]), read_file(argv[2]), atoi(argv[3]), argv[5], !strcmp(argv[6], "host"));
    if (argc != 6) { fprintf(stderr, "usage: amiga_rollback_checks SLAVE SCORE MODEL WARM FRAMES\n"); return 2; }
    const std::vector<uint8_t> slave = read_file(argv[1]), score = read_file(argv[2]);
    const int model = atoi(argv[3]), warm = atoi(argv[4]), frames = atoi(argv[5]);
    if (slave.empty() || score.empty() || warm < 1 || frames < 100) { fprintf(stderr, "bad arguments\n"); return 2; }
    RrAmigaFile file = {"score", score.data(), (uint32_t)score.size()};
    RrAmigaGame game;
    memset(&game, 0, sizeof game);
    game.slave = slave.data(); game.slave_size = (uint32_t)slave.size();
    game.files = &file; game.file_count = 1;
    game.model = model;
    game.session = 1;
    char error[512] = {0};
    RrAmigaSession *s = rr_amiga_open(&game, error, sizeof error);
    if (!s) { fprintf(stderr, "open: %s\n", error); return 2; }
    // ws_keydebug as WHDLoad leaves it, $78, whatever the slave held (this one holds 0, and the frames below press keys): the slave in
    // memory, found by its "WHDLOADS" mark, has it 26 bytes further. ws_keyexit, the byte after it, holds the same: no key quits.
    {
        const std::string dump = std::string(argv[2]) + ".memory";
        if (!rr_amiga_write_memory(s, dump.c_str())) fail_check("memory_written", 0);
        const std::vector<uint8_t> memory = read_file(dump.c_str());
        remove(dump.c_str());
        static const char mark[] = "WHDLOADS";
        int found = 0;
        for (size_t at = 0; at + 28 <= memory.size(); at++)
            if (!memcmp(&memory[at], mark, 8)) { found++; if (memory[at + 26] != 0x78) fail_check("debug_key", memory[at + 26]); if (memory[at + 27] != 0x78) fail_check("quit_key", memory[at + 27]); }
        if (found != 1) fail_check("debug_key_slave", found);
    }
    // Each frame's inputs follow its number (the same on every timeline): the two joysticks and the Return key, held for a few frames,
    // and port 1 in turn the second joystick's and the mouse's for twenty frames, its buttons clicked for one or two (vAmiga shows a
    // button for two frames at least, by its own clock: a frame run again must not read a click of the frames taken back).
    auto frame = [&](long at, bool still = false) {
        uint8_t held[128] = {0};
        const bool mouse = !still && (at / 20) % 2;
        held[0x44] = (at / 7) % 2;
        rr_amiga_joystick(s, (unsigned)((at / 5) * 0x9E37u >> 4) & 0x3Fu);
        rr_amiga_mouse(s, mouse ? (int)(at % 11) - 5 : 0, mouse ? (int)(at % 7) - 3 : 0, mouse && at % 5 < 2, mouse && at % 3 == 0);
        rr_amiga_joystick2(s, (at / 20) % 2 ? 0 : (unsigned)((at / 3) * 0x7F4Bu >> 5) & 0x3Fu);
        rr_amiga_keys(s, held);
        if (rr_amiga_frame(s) != 0) { fprintf(stderr, "frame %ld: %s\n", at, rr_amiga_error(s)); exit(2); }
    };
    // The host's saves, as a guest receives them before frame 0: "score" of other bytes than the install's (the program's first load,
    // at its VBL 40, reads it). Malformed images are refused and change nothing; the image given back is the one put.
    {
        std::vector<uint8_t> host = {'R', 'R', 'S', 'V', 5, 0, 's', 'c', 'o', 'r', 'e', 0, 64, 0, 0, 0};
        for (int k = 0; k < 64; k++) host.push_back((uint8_t)(0xC0 ^ k));
        std::vector<uint8_t> bad = host;
        bad[0] = 'X';
        std::vector<uint8_t> cut(host.begin(), host.end() - 1);
        std::vector<uint8_t> outside = {'R', 'R', 'S', 'V', 5, 0, '.', '.', '/', 'x', 'y', 0, 0, 0, 0, 0};
        const size_t own = rr_amiga_session_save(s, nullptr, 0);
        if (own != 4) fail_check("own_saves", (long)own);
        if (rr_amiga_session_save_put(s, bad.data(), bad.size()) || rr_amiga_session_save_put(s, cut.data(), cut.size()) ||
            rr_amiga_session_save_put(s, outside.data(), outside.size()))
            fail_check("saves_refused", 0);
        if (rr_amiga_session_save(s, nullptr, 0) != 4) fail_check("saves_untouched", 0);
        if (!rr_amiga_session_save_put(s, host.data(), host.size())) fail_check("saves_put", 0);
        std::vector<uint8_t> back(host.size() + 8, 0);
        if (rr_amiga_session_save(s, back.data(), back.size()) != host.size() || memcmp(back.data(), host.data(), host.size()))
            fail_check("saves_back", 0);
    }
    std::vector<uint8_t> boot(rr_amiga_snap_bound(s));
    boot.resize(rr_amiga_snap_save(s, boot.data(), boot.size()));
    const uint64_t digest_boot = rr_amiga_digest(s);
    if (boot.empty()) fail_check("boot_save", 0);
    for (int n = 0; n < warm; n++) frame(n);

    const size_t bound = rr_amiga_snap_bound(s);
    std::vector<uint8_t> a(bound, 0xA5), b(bound, 0x5A), scratch(bound, 0x33);
    const unsigned long long before_save = allocations;
    const size_t size = rr_amiga_snap_save(s, a.data(), a.size());
    const size_t size_b = rr_amiga_snap_save(s, b.data(), b.size());
    unsigned long long snap_allocations = allocations - before_save;
    const unsigned long long snap_allocations_first = snap_allocations;
    if (!size || size != size_b || memcmp(a.data(), b.data(), size)) fail_check("same_bytes", 0);
    const uint64_t digest_a = rr_amiga_digest(s);

    // The first timeline: no snapshot, no digest, only what each frame did.
    std::vector<Print> plain;
    for (int n = 0; n < frames; n++) { frame(warm + n); plain.push_back(print_of(s)); }
    const uint64_t digest_plain = rr_amiga_digest(s);

    // Back to the first state from one frame after it, then from two, and so on, none of them saved: a frame may end with work put off.
    for (int k = 1; k <= 12; k++) {
        for (int n = 0; n < k; n++) frame(warm + n);
        if (!rr_amiga_snap_load(s, a.data(), size) || rr_amiga_digest(s) != digest_a) { fail_check("leftover", k); break; }
    }

    // The same frames from the first state, a snapshot after each one (the rollback tier's ring) and a digest of each.
    unsigned long long before_load = allocations;
    if (!rr_amiga_snap_load(s, a.data(), size)) fail_check("load", 0);
    snap_allocations += allocations - before_load;
    const unsigned long long load_allocations = allocations - before_load;
    if (rr_amiga_digest(s) != digest_a) {
        fail_check("at_once", 0);
        // Where a save right after the load differs from the save it loaded: the component (vAmiga's walk order) and the offset in it.
        const size_t again = rr_amiga_snap_save(s, scratch.data(), scratch.size());
        uint32_t parts[4];
        memcpy(parts, a.data(), sizeof parts);
        const size_t machine = size - parts[1] - parts[2] - parts[3];
        {   // the components' sizes, before and after, where they differ
            uint32_t later[4];
            memcpy(later, scratch.data(), sizeof later);
            size_t p = machine, q = again - later[1] - later[2] - later[3];
            for (int index = 0; p < machine + parts[1] && index < 400; index++) {
                uint64_t n = 0, m = 0;
                for (int k = 0; k < 8; k++) { n = n << 8 | a[p + k]; m = m << 8 | scratch[q + k]; }
                if (n != m) fprintf(stderr, "component %d: %llu -> %llu bytes\n", index, (unsigned long long)n, (unsigned long long)m);
                if (!n || !m) break;
                p += (size_t)n; q += (size_t)m;
            }
        }
        for (size_t at = 0; at < std::min(again, size); at++) {
            if (a[at] == scratch[at]) continue;
            long component = -1, inside = (long)at;
            if (at >= machine && at < machine + parts[1]) {
                size_t walk = machine;
                component = 0;
                while (walk < machine + parts[1]) {
                    uint64_t n = 0;
                    for (int k = 0; k < 8; k++) n = n << 8 | a[walk + k];
                    if (at < walk + n) { inside = (long)(at - walk); break; }
                    walk += (size_t)n; component++;
                }
            }
            fprintf(stderr, "first difference at %zu (machine from %zu): component %ld, byte %ld, %02x -> %02x\n", at, machine, component, inside, a[at], scratch[at]);
            break;
        }
    }
    const int marks[3] = {7, 40, frames - 19};
    std::vector<std::vector<uint8_t>> kept(3, std::vector<uint8_t>(bound, 0xC3));
    std::vector<size_t> kept_size(3, 0);
    std::vector<uint64_t> digests;
    for (int n = 0; n < frames; n++) {
        frame(warm + n);
        const unsigned long long before = allocations;
        const size_t written = rr_amiga_snap_save(s, scratch.data(), scratch.size());
        snap_allocations += allocations - before;
        if (!written) fail_check("save", n);
        if (!(print_of(s) == plain[n])) fail_check("neutral", n);
        digests.push_back(rr_amiga_digest(s));
        for (int m = 0; m < 3; m++)
            if (n == marks[m]) kept_size[m] = rr_amiga_snap_save(s, kept[m].data(), kept[m].size());
    }
    if (digests.back() != digest_plain) fail_check("neutral_digest", frames);

    // A load at each mark: at once its digest and its bytes, then the same frames as the first time.
    for (int m = 0; m < 3; m++) {
        before_load = allocations;
        if (!rr_amiga_snap_load(s, kept[m].data(), kept_size[m])) { fail_check("load", marks[m]); continue; }
        snap_allocations += allocations - before_load;
        if (rr_amiga_digest(s) != digests[marks[m]]) fail_check("at_once", marks[m]);
        std::fill(scratch.begin(), scratch.end(), 0x77);
        const size_t again = rr_amiga_snap_save(s, scratch.data(), scratch.size());
        if (again != kept_size[m] || memcmp(scratch.data(), kept[m].data(), again)) fail_check("at_once_bytes", marks[m]);
        for (int n = marks[m] + 1; n < frames; n++) {
            frame(warm + n);
            if (!(print_of(s) == plain[n])) { fail_check("replay", n); break; }
            if (rr_amiga_digest(s) != digests[n]) { fail_check("replay_digest", n); break; }
        }
    }

    // The mouse of a match reaches the program: it keeps what it reads of port 1 in its RAM, so the same frames with the mouse still differ.
    if (!rr_amiga_snap_load(s, kept[0].data(), kept_size[0])) fail_check("load", marks[0]);
    for (int n = marks[0] + 1; n < marks[0] + 6; n++) frame(warm + n, true);
    if (print_of(s).ram == plain[marks[0] + 5].ram) fail_check("mouse_read", marks[0] + 5);

    // Refused loads: one byte short, one byte more, foreign bytes. The machine stays at the frame it was.
    const uint64_t here = rr_amiga_digest(s);
    std::vector<uint8_t> longer(a.begin(), a.begin() + size);
    longer.push_back(0);
    std::vector<uint8_t> foreign(size, 0xEE);
    if (rr_amiga_snap_load(s, a.data(), size - 1) || rr_amiga_snap_load(s, longer.data(), longer.size()) ||
        rr_amiga_snap_load(s, foreign.data(), foreign.size()))
        fail_check("refused", 0);
    if (rr_amiga_digest(s) != here) fail_check("refused_untouched", 0);

    // The match's restart: the machine as it was before the first frame, with the CPU at the speed the host's choice gives.
    std::vector<Print> first;
    if (!rr_amiga_snap_load(s, boot.data(), boot.size()) || rr_amiga_digest(s) != digest_boot) fail_check("boot", 0);
    for (int n = 0; n < 12; n++) { frame(n); first.push_back(print_of(s)); }
    if (!rr_amiga_snap_load(s, boot.data(), boot.size()) || rr_amiga_digest(s) != digest_boot) fail_check("boot_again", 0);
    for (int n = 0; n < 12; n++) { frame(n); if (!(print_of(s) == first[n])) { fail_check("boot_replay", n); break; } }
    for (int factor : {4, 2, 1}) {
        rr_amiga_cpu_factor(s, factor);
        if (!rr_amiga_snap_load(s, boot.data(), boot.size())) fail_check("boot_at_speed", factor);
        for (int n = 0; n < 3; n++) frame(n);
        std::vector<uint8_t> fast(rr_amiga_snap_bound(s));
        fast.resize(rr_amiga_snap_save(s, fast.data(), fast.size()));
        const uint64_t digest_fast = rr_amiga_digest(s);
        for (int n = 0; n < 3; n++) frame(n);
        if (!rr_amiga_snap_load(s, fast.data(), fast.size()) || rr_amiga_digest(s) != digest_fast) fail_check("speed", factor);
    }

    // The game's save: the program saves once at its VBL 120 and reads the file back at 160 (tools/amiga_rollback_selftest.py), so the
    // first mark is before the save and the others after it. The replay from the first mark saved again: its same digests (which hold
    // the session's saves) show the load took the first save back, and the same RAM after 160 that the saved bytes were read.
    if (!(warm + marks[0] < 120 && warm + marks[1] > 125 && warm + marks[1] < 160 && warm + frames > 170)) fail_check("saves_window", warm);
    printf("{\"model\": %d, \"bound\": %zu, \"size\": %zu, \"frames\": %d, \"save_allocations\": %llu, \"load_allocations\": %llu, \"snap_allocations\": %llu, \"digests\": [\"%016llx\", \"%016llx\"], \"failures\": [%s], \"passed\": %s}\n",
           model, bound, size, frames, snap_allocations_first, load_allocations, snap_allocations, (unsigned long long)digest_boot, (unsigned long long)digest_plain, failures.c_str(), failures.empty() && snap_allocations == 0 ? "true" : "false");
    fflush(stdout);
    _Exit(failures.empty() && snap_allocations == 0 ? 0 : 1);
}
