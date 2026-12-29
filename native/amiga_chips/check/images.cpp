// What an image of a session on RR-Chips may hold (src/fits.cpp, session.cpp's snap_fits), tried on damaged ones. Original code (MIT). A check, never
// part of a game: tools/amiga_rollback_selftest.py --chips builds it on the session, with the compiler's guards for --sanitize.
//
//   images SLAVE SCORE MODEL PROGRESS FROM PASSES [SEED [BENT]]      (MODEL 0: the Amiga 500, 1: the Amiga 1200)
//
// A real image is taken in the middle of a frame's worth of things to do, at three moments of a program that uses every chip. Pass 0 and 1 change each byte
// of the machine and of the head in turn, to all ones and by its lowest bit; the passes after them change a few bytes anywhere, by chance. BENT images
// more have many fields of the machine changed together, each to a value of its kind (bent.h). Each image is
// refused, and the machine is then where it was, or taken, and then the machine runs three frames. PROGRESS holds the number of the image being tried: a
// program that stopped there says which one it was, and goes on from FROM. One JSON line; exit status 0 when no image changed a machine that refused it,
// 3 when a frame did not end in 20 seconds. It begins with the images that have to be right each time: the real ones of 170 frames in a row are taken, the
// crafted ones of bent.h are refused, and one of lines too short to end a frame (Machine::frame_ends_by) runs on.
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <memory>
#include <numbers>
#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <thread>
#include <type_traits>
#include <utility>
#include <vector>
#define private public
#include "../src/amiga.h"
#undef private
#include "bent.h"
#include "session.h"

static std::vector<uint8_t> read_file(const char *path) {
    std::vector<uint8_t> out;
    if (FILE *f = fopen(path, "rb")) {
        uint8_t buffer[65536];
        for (size_t n; (n = fread(buffer, 1, sizeof buffer, f)) > 0;) out.insert(out.end(), buffer, buffer + n);
        fclose(f);
    }
    return out;
}

int main(int argc, char **argv) {
    if (argc < 7) return fprintf(stderr, "usage: images SLAVE SCORE MODEL PROGRESS FROM PASSES [SEED]\n"), 2;
    const std::vector<uint8_t> slave = read_file(argv[1]), score = read_file(argv[2]);
    const long from = atol(argv[5]), passes = atol(argv[6]);
    RrAmigaFile file = {"score", score.data(), (uint32_t)score.size()};
    RrAmigaGame game{};
    game.slave = slave.data(), game.slave_size = (uint32_t)slave.size();
    game.files = &file, game.file_count = 1, game.model = atoi(argv[3]), game.session = 1;
    char error[512] = {};
    RrAmigaSession *s = rr_amiga_open(&game, error, sizeof error);
    if (!s) return fprintf(stderr, "open: %s\n", error), 2;
    // Keys, both joysticks and the mouse, so that there is something in every chip.
    const auto frame = [&](long at) {
        uint8_t held[128] = {};
        held[0x44] = at / 3 % 2, held[0x20] = at / 2 % 2;
        rr_amiga_joystick(s, (unsigned)(at * 0x9E37u >> 4) & 0x3F), rr_amiga_mouse(s, at % 11 - 5, at % 7 - 3, at % 5 < 2, at % 3 == 0), rr_amiga_keys(s, held);
        return rr_amiga_frame(s) == 0;
    };
    std::vector<std::vector<uint8_t>> real;
    long now = 0;
    for (const long moment : {50, 127, 163}) {
        while (now < moment) if (!frame(now++)) return fprintf(stderr, "warm: %s\n", rr_amiga_error(s)), 2;
        real.emplace_back(rr_amiga_snap_bound(s));
        real.back().resize(rr_amiga_snap_save(s, real.back().data(), real.back().size()));
        if (real.back().empty() || !rr_amiga_snap_load(s, real.back().data(), real.back().size())) return fprintf(stderr, "its own image is refused\n"), 2;
    }
    // Everything but the memory, whose bytes are a program's to choose.
    const size_t head = real[0].size() - s->chip.size() - s->slow.size() - s->fast.size() - s->match.used, before = [&] {
        size_t n = 0; // where the memory begins: the machine and what is in front of it
        while (n < head && memcmp(real[2].data() + n, s->chip.data(), 4096)) n++;
        return n;
    }();
    uint64_t random = 0x9E3779B97F4A7C15ull ^ (argc > 7 ? strtoull(argv[7], nullptr, 10) << 8 : 0);
    const long bents = argc > 8 ? atol(argv[8]) : 0;
    const auto next = [&] { random ^= random << 13, random ^= random >> 7, random ^= random << 17; return random; };
    for (long k = 0; k < 170; k++) {
        if (!frame(now++)) return fprintf(stderr, "real: %s\n", rr_amiga_error(s)), 2;
        std::vector<uint8_t> own(rr_amiga_snap_bound(s));
        own.resize(rr_amiga_snap_save(s, own.data(), own.size()));
        if (!rr_amiga_snap_load(s, own.data(), own.size())) return fprintf(stderr, "the real image of frame %ld is refused\n", now), 1;
    }
    // Where the machine is in an image: its own bytes, found once.
    const size_t machine_at = [&] {
        if (!rr_amiga_snap_load(s, real[2].data(), real[2].size())) return (size_t)0;
        size_t n = 0;
        while (n + sizeof(rr_chips::Machine) < real[2].size() && memcmp(real[2].data() + n, s->machine, sizeof(rr_chips::Machine))) n++;
        return n;
    }();
    std::vector<max_align_t> room(sizeof(rr_chips::Machine) / sizeof(max_align_t) + 1);
    std::atomic<long> beats{1};
    std::thread([&beats] {
        for (long last = -1; ;) {
            std::this_thread::sleep_for(std::chrono::seconds(20));
            const long now_at = beats;
            if (now_at == last && now_at > 0) fprintf(stderr, "a frame does not end\n"), fflush(stderr), _Exit(3);
            last = now_at;
        }
    }).detach();
    const bool a1200 = game.model == RR_AMIGA_MODEL_A1200;
    const auto with = [&](auto &&change) {
        std::vector<uint8_t> image = real[2];
        auto &m = *reinterpret_cast<rr_chips::Machine *>(room.data());
        memcpy((void *)&m, image.data() + machine_at, sizeof m);
        change(m);
        memcpy(image.data() + machine_at, (const void *)&m, sizeof m);
        beats++;
        return rr_amiga_snap_load(s, image.data(), image.size()) != 0;
    };
    int crafted = 0;
    for (int n = 0; n < bent::CRAFTED; n++) {
        const char *name = nullptr;
        const bool loaded = with([&](rr_chips::Machine &m) { name = bent::craft(m, n, a1200); });
        if (name && loaded) return fprintf(stderr, "taken: %s\n", name), 1;
        crafted += name != nullptr;
    }
    if (!with([](rr_chips::Machine &m) { m.agnus.beamcon0 = 0x0080, m.agnus.htotal = 15; })) return fprintf(stderr, "short lines are refused\n"), 1;
    for (int n = 0; n < 3; n++) if (!frame(n)) return fprintf(stderr, "short lines: %s\n", rr_amiga_error(s)), 1;
    long tried = 0, taken = 0, stopped = 0, wrong = 0, slowest = 0;
    const long total = passes * (long)before + bents;
    std::vector<uint8_t> image;
    size_t there = 3; // which of the real images the machine is at, and its digest; 3: none
    uint64_t here = 0;
    for (long n = 0; n < total; n++) {
        const long pass = n / (long)before, place = n % (long)before;
        const size_t which = (size_t)(n / 64 % 3);
        const std::vector<uint8_t> &whole = real[which];
        size_t at[8], count = 1;
        uint8_t value[8];
        at[0] = (size_t)place, value[0] = pass == 0 ? 0xFF : (uint8_t)(whole[(size_t)place] ^ 1);
        const bool bend = n >= passes * (long)before;
        if (pass > 1 && !bend) {
            count = 1 + next() % 4;
            for (size_t k = 0; k < count; k++) {
                // Behind the memory: the rows of the picture, each after its number.
                const size_t rows = before + s->chip.size() + s->slow.size() + s->fast.size(), kind = next() % 16;
                at[k] = kind == 0 ? next() % whole.size() : kind == 1 ? rows + next() % 4 : next() % before;
                const uint64_t how = next();
                value[k] = how % 3 == 0 ? (uint8_t)(how >> 8) : how % 3 == 1 ? (uint8_t)(whole[at[k]] ^ 1 << (how >> 8 & 7)) : (uint8_t)(how >> 8 & 15);
            }
        }
        if (n < from) continue;
        image = whole;
        if (bend) {
            auto &m = *reinterpret_cast<rr_chips::Machine *>(room.data());
            memcpy((void *)&m, image.data() + machine_at, sizeof m);
            bent::R = ((uint64_t)n + (argc > 7 ? strtoull(argv[7], nullptr, 10) << 32 : 0)) * 0x9E3779B97F4A7C15ull | 1, bent::rnd();
            bent::change(m, a1200);
            memcpy(image.data() + machine_at, (const void *)&m, sizeof m);
        } else
            for (size_t k = 0; k < count; k++) image[at[k]] = value[k];
        image.shrink_to_fit();
        if (there != which && !rr_amiga_snap_load(s, whole.data(), whole.size())) return fprintf(stderr, "the real image is refused after %ld\n", n), 1;
        if (FILE *f = fopen(argv[4], "wb")) fprintf(f, "%ld\n", n), fclose(f);
        beats++;
        if (there != which) there = which, here = rr_amiga_digest(s);
        tried++;
        if (!rr_amiga_snap_load(s, image.data(), image.size())) {
            if (n % 8 < 3 && rr_amiga_digest(s) != here && ++wrong < 10) fprintf(stderr, "image %ld was refused and changed the machine\n", n);
            continue;
        }
        taken++, there = 3;
        const auto start = std::chrono::steady_clock::now();
        for (int k = 0; k < 3; k++) if (!frame(k)) { stopped++; break; }
        const long took = (long)std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count();
        if (took > slowest) slowest = took;
        if (took > 2000) fprintf(stderr, "image %ld (byte %zu to %02x, %zu bytes changed) took %ld ms\n", n, at[0], value[0], count, took);
    }
    printf("{\"images\": %ld, \"taken\": %ld, \"stopped\": %ld, \"slowest_ms\": %ld, \"refused_and_changed\": %ld, \"crafted_refused\": %d, \"passed\": %s}\n", tried, taken, stopped, slowest, wrong, crafted,
           wrong ? "false" : "true");
    fflush(stdout);
    _Exit(wrong ? 1 : 0);
}
