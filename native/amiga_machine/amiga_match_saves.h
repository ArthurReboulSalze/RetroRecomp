/* The saves of a multiplayer match, in the memory of each seat's Amiga session. Original Retro-Recomp code, MIT.
 *
 * Every seat starts from the install's own files; what the game saves stays here, part of the in-process snapshot (a rollback takes it back),
 * never written to a disk before the match's clean end. The host's travel to every seat before frame 0, so what comes from outside is checked
 * whole before a byte is kept. Shared by the sessions of both cores (amiga_session.cpp, amiga_chips/session/session.cpp).
 *
 * The bytes are entries, appended, the last one of a name wins: the name's length (2 bytes, little-endian), the name (lower case), 1 when the
 * file was removed, the size (4 bytes) and the bytes. 2 MiB hold a WHDLoad install's high-score files and a saved disk image (880 KiB) twice;
 * a save that still does not fit once the older entries of each name are dropped is told the disk is full, the same on every seat. */
#pragma once
#include <cstdint>
#include <cstring>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>
#include "amiga_savefile.h"

namespace rr_amiga_savefile {

struct MatchSaves {
    static constexpr size_t CAPACITY = 2u << 20;
    std::vector<uint8_t> bytes;      // CAPACITY of them once a match is on (`start`), `used` hold entries; empty: no match
    size_t used = 0;

    void start() { bytes.assign(CAPACITY, 0); used = 0; }

    // The entry at `at`, when it is whole inside the `used` bytes: the length of its name and the size of its bytes. false: it is not.
    static bool entry(const uint8_t *p, size_t used, size_t at, size_t &length, uint32_t &size) {
        if (at > used || used - at < 7) return false;
        length = (size_t)p[at] | (size_t)p[at + 1] << 8;
        if (used - at - 7 < length) return false;
        const uint8_t *n = p + at + 3 + length;
        size = (uint32_t)n[0] | (uint32_t)n[1] << 8 | (uint32_t)n[2] << 16 | (uint32_t)n[3] << 24;
        return used - at - 7 - length >= size;
    }

    // Each entry in order: its name, removed, bytes, size. It stops at an entry that is not whole.
    template <class F> void walk(F &&f) const {
        const uint8_t *p = bytes.data();
        size_t length = 0;
        uint32_t size = 0;
        for (size_t at = 0; entry(p, used, at, length, size); at += 7 + length + size)
            f(std::string((const char *)p + at + 2, length), p[at + 2 + length] != 0, p + at + 7 + length, size);
    }

    // Saves that come from outside (the host's, or those of a state image): whole entries only, to the last byte, each a name the save
    // folder could hold, and no more than the session's memory holds. Checked before a byte is kept; no allocation (a rollback loads too).
    bool valid(const uint8_t *p, size_t n) const {
        if (n > bytes.size()) return false;
        size_t at = 0, length = 0;
        uint32_t size = 0;
        while (at < n) {
            if (!entry(p, n, at, length, size) || p[at + 2 + length] > 1) return false;
            if (!inside_folder(std::string_view((const char *)p + at + 2, length))) return false;
            at += 7 + length + size;
        }
        return true;
    }
    // The entries of an image `valid` took.
    void load(const uint8_t *p, size_t n) { if (n) memcpy(bytes.data(), p, n); used = n; }

    // The last entry of `key`: -1 none, 0 removed, 1 there (its bytes in `data`, `size`).
    int find(const std::string &key, const uint8_t **data, uint32_t *size) const {
        int found = -1;
        walk([&](const std::string &name, bool removed, const uint8_t *at, uint32_t n) {
            if (name != key) return;
            found = removed ? 0 : 1; *data = at; *size = n;
        });
        return found;
    }

    // Appends an entry; when it does not fit, the older entries of each name go first. false: the disk is full.
    bool put(const std::string &key, const uint8_t *data, uint32_t size, bool removed) {
        const size_t need = 7 + key.size() + size;
        if (key.size() > 0xFFFF) return false;
        if (used + need > bytes.size()) {
            std::map<std::string, std::vector<uint8_t>> last;
            walk([&](const std::string &name, bool gone, const uint8_t *at, uint32_t n) {
                std::vector<uint8_t> kept;
                kept.push_back((uint8_t)name.size()); kept.push_back((uint8_t)(name.size() >> 8));
                kept.insert(kept.end(), name.begin(), name.end());
                kept.push_back(gone ? 1 : 0);
                for (int b = 0; b < 4; b++) kept.push_back((uint8_t)(n >> (8 * b)));
                kept.insert(kept.end(), at, at + n);
                last[name] = std::move(kept);
            });
            last.erase(key);
            size_t at = 0;
            for (auto &e : last) { memcpy(bytes.data() + at, e.second.data(), e.second.size()); at += e.second.size(); }
            used = at;
            if (at + need > bytes.size()) return false;
        }
        uint8_t *p = bytes.data() + used;
        p[0] = (uint8_t)key.size(); p[1] = (uint8_t)(key.size() >> 8);
        memcpy(p + 2, key.data(), key.size());
        p[2 + key.size()] = removed ? 1 : 0;
        for (int b = 0; b < 4; b++) p[3 + key.size() + b] = (uint8_t)(size >> (8 * b));
        if (size) memcpy(p + 7 + key.size(), data, size);
        used += need;
        return true;
    }

    // As one image for the other seats: "RRSV", then the entries. Never empty, so a host without saves still sends one, and a guest then
    // plays without its own. `out` NULL: its size; 0: no room.
    static constexpr uint8_t MAGIC[4] = {'R', 'R', 'S', 'V'};
    size_t image(void *out, size_t capacity) const {
        const size_t need = sizeof MAGIC + used;
        if (!out) return need;
        if (capacity < need) return 0;
        memcpy(out, MAGIC, sizeof MAGIC);
        if (used) memcpy((uint8_t *)out + sizeof MAGIC, bytes.data(), used);
        return need;
    }
    // The host's image in the place of this seat's saves; false, and nothing changed, when it is not one.
    bool take(const void *in, size_t size) {
        const uint8_t *p = (const uint8_t *)in;
        if (!in || size < sizeof MAGIC || memcmp(p, MAGIC, sizeof MAGIC) || !valid(p + sizeof MAGIC, size - sizeof MAGIC)) return false;
        load(p + sizeof MAGIC, size - sizeof MAGIC);
        return true;
    }

    // The host's written back at the match's clean end: the last entry of every name, to the save folder, the previous files kept in
    // "<save folder>.bak" (commit_folder). `held`: files another program held at the start: the match began without them, so their saves are not these.
    template <class Names> bool commit(const std::filesystem::path &folder, const Names &held, bool *changed) const {
        std::map<std::string, std::optional<std::vector<uint8_t>>> last;
        walk([&](const std::string &name, bool removed, const uint8_t *at, uint32_t n) {
            if (removed) last[name] = std::nullopt;
            else last[name] = std::vector<uint8_t>(at, at + n);
        });
        std::filesystem::path backup = folder;
        backup += ".bak";
        size_t left = 0;
        for (const std::string &name : held) left += last.erase(name);
        return commit_folder(folder, backup, last, changed) && !left;
    }
};

}  // namespace rr_amiga_savefile
