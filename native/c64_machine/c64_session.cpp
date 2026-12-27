/* Retro-Recomp Commodore 64 session (c64_session.h): the staged VirtualC64 core driven frame by frame, in one thread. Original Retro-Recomp
 * code, MIT; linked with VirtualC64 (MPL-2.0), Peddle (MIT) and reSID (GPL-2.0-or-later). */
#include "vcconfig.h"
#include "Emulator.h"
#include "C64.h"
#include "Images/D64/D64File.h"
#include "G64File.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <new>
#include <string>
#include <vector>

#include "c64_session.h"
#include "c64_start.h"
#include "../disk_loading.h"
#include "../wide_digest.h"

using namespace vc64;
using retro::vault::D64File;

namespace {

constexpr u64 HASH_START = 0xcbf29ce484222325ull;
constexpr int TYPING_FROM = 160;            // BASIC is at READY by then (its RAM test takes about two seconds)
constexpr int INSERT_AT = 30;               // the first disk goes in while the machine starts
constexpr int START_GIVES_UP = 15000;       // five minutes: no program is that long to load, the player has the machine back
constexpr int READY_FRAMES = 25;            // BASIC waits for a line this long: the load is over; or a BASIC program runs this long with the drive stopped
constexpr int DISKS = RR_C64_MAX_DISKS + 1; // the game's, then the blank save disk

u64 mix(u64 hash, const void *data, size_t size)
{
    auto *p = (const u8 *)data;
    for (; size >= 8; p += 8, size -= 8) { u64 w; memcpy(&w, p, 8); hash = (hash ^ w) * 0x100000001b3ull; hash ^= hash >> 29; }
    while (size--) hash = (hash ^ *p++) * 0x100000001b3ull;
    return hash;
}

/* Bytes written in order, little-endian whatever the host, and read back with every length checked. */
struct Writer {
    std::vector<u8> out;
    void bytes(const void *data, size_t size) { auto *p = (const u8 *)data; out.insert(out.end(), p, p + size); }
    void number(u64 value, int size) { for (int i = 0; i < size; i++) out.push_back(u8(value >> (8 * i))); }
};
struct Reader {
    const u8 *at, *end;
    bool good = true;
    const u8 *bytes(size_t size) { if (size_t(end - at) < size) { good = false; return nullptr; } auto *p = at; at += size; return p; }
    u64 number(int size) { auto *p = bytes(size_t(size)); u64 v = 0; if (p) for (int i = 0; i < size; i++) v |= u64(p[i]) << (8 * i); return v; }
};

/* ST2: the disk in the drive is a delta against the image it started from (its half-tracks that differ), not a copy of the whole disk. ST1 states are refused. */
constexpr char STATE_MAGIC[8] = { 'R', 'R', 'C', '6', '4', 'S', 'T', '2' };
constexpr char WRITES_MAGIC[8] = { 'R', 'R', 'C', '6', '4', 'D', 'W', '1' };
constexpr int HALFTRACKS = 84;
static_assert(RR_C64_PICTURE_WIDTH == PAL::VISIBLE_PIXELS && RR_C64_PICTURE_WIDTH == NTSC::VISIBLE_PIXELS);

}

struct RrC64Session {

    Emulator emulator;
    C64 &c64 = emulator.rrMain();
    std::string error, start;
    u64 identity = HASH_START;              // the game, its ROMs and its model: a state of another one is refused
    unsigned diskCount = 0;

    // The images as the game has them, and the disks taken out of the drive after the game wrote to them
    std::unique_ptr<FloppyDisk> pristine[DISKS], written[DISKS];

    // Between two frames: the start script, the disk and what the player holds. Part of a state.
    struct Host {
        i64 frame = 0, runFrame = -1, readyFor = 0;      // readyFor: frames in a row at READY, or below 0 those of a BASIC program that runs
        i32 disk = 0;                       // the disk in the drive or going in
        i32 started = 0;                    // the frame the first program started at, 0 before
        u8 stick[2] = { 0, 0 };
        u8 keys[RR_C64_KEYS] = { };         // held in the machine
    } host;
    u8 wanted[RR_C64_KEYS] = { };           // held by the player

    // What the last frame left
    std::vector<u32> picture = std::vector<u32>(size_t(RR_C64_PICTURE_WIDTH) * RR_C64_PICTURE_MAX_HEIGHT);
    std::vector<i16> sound;
    size_t soundTaken = 0;
    RrC64FrameInfo info = { };
    bool wasTurning = false, pending = false;
    RrDiskLoading loading = { };            // of the host alone: in no state, read by nothing of the machine

    int lines() const { return c64.vic.pal() ? 284 : 234; }

    void open(const RrC64Game &game)
    {
        emulator.initialize();
        emulator.set(game.ntsc ? ConfigScheme::NTSC : ConfigScheme::PAL);
        // The breadbox machine and a plain 1541, and nothing that looks at this PC's clock.
        emulator.set(Opt::VICII_REVISION, game.ntsc ? i64(VICIIRev::NTSC_6567) : i64(VICIIRev::PAL_6569_R3));
        emulator.set(Opt::SID_REV, i64(SIDRevision::MOS_6581));
        emulator.set(Opt::SID_FILTER, true);
        emulator.set(Opt::AUD_ASR, false);
        emulator.set(Opt::DRV_TYPE, i64(DriveType::VC1541), { DRIVE8 });
        emulator.set(Opt::DRV_CONNECT, false, { DRIVE9 });
        emulator.set(Opt::DRV_AUTO_CONFIG, false, { DRIVE8 });
        for (auto *rom : { &game.kernal, &game.basic, &game.characters, &game.drive }) {
            if (!rom->data || !rom->size) throw std::runtime_error("A ROM of the Commodore 64 is missing");
            c64.loadRom(RomFile(rom->data, isize(rom->size)));
            identity = mix(identity, rom->data, rom->size);
        }
        emulator.set(Opt::DRV_CONNECT, true, { DRIVE8 });       // refused before its ROM is there
        c64.checkReady();
        diskCount = game.disk_count;
        for (unsigned i = 0; i < diskCount; i++) {
            auto &disk = game.disks[i];
            std::string name = disk.name ? disk.name : "";
            auto dot = name.find_last_of('.');
            std::string suffix = dot == std::string::npos ? "" : name.substr(dot + 1);
            std::transform(suffix.begin(), suffix.end(), suffix.begin(), [](unsigned char c) { return char(std::tolower(c)); });
            if (suffix == "d64") pristine[i] = std::make_unique<FloppyDisk>(D64File(disk.data, isize(disk.size)));
            else if (suffix == "g64") pristine[i] = std::make_unique<FloppyDisk>(G64File(disk.data, isize(disk.size)));
            else throw std::runtime_error("A disk image is neither a D64 nor a G64: " + name);
            identity = mix(identity, disk.data, disk.size);
        }
        pristine[RR_C64_SAVE_DISK] = std::make_unique<FloppyDisk>(FSFormat::CBM, PETName<16>("SAVES"));
        start = game.start ? game.start : "";
        identity = mix(identity, start.data(), start.size());
        identity = mix(identity, &game.ntsc, sizeof game.ntsc);
        emulator.rrPowerOn();
        c64.setHeadless(false);
        c64.rrDispatch();
        emptySound();
        capture();
    }

    void emptySound() { auto &stream = c64.audioPort.stream; while (!stream.isEmpty()) stream.read(); }

    // ------------------------------------------------------------------------------------------------------------ inputs

    void stick(int port, unsigned bits)
    {
        auto &joystick = (port == 0 ? c64.port1 : c64.port2).joystick;
        unsigned changed = bits ^ host.stick[port];
        if (changed & RR_C64_JOY_FIRE) joystick.trigger(bits & RR_C64_JOY_FIRE ? GamePadAction::PRESS_FIRE : GamePadAction::RELEASE_FIRE);
        if (changed & (RR_C64_JOY_UP | RR_C64_JOY_DOWN))
            joystick.trigger(bits & RR_C64_JOY_UP ? GamePadAction::PULL_UP : bits & RR_C64_JOY_DOWN ? GamePadAction::PULL_DOWN : GamePadAction::RELEASE_Y);
        if (changed & (RR_C64_JOY_LEFT | RR_C64_JOY_RIGHT))
            joystick.trigger(bits & RR_C64_JOY_LEFT ? GamePadAction::PULL_LEFT : bits & RR_C64_JOY_RIGHT ? GamePadAction::PULL_RIGHT : GamePadAction::RELEASE_X);
        host.stick[port] = u8(bits);
    }

    static C64Key keyOf(int code) { return code == RR_C64_KEY_RESTORE ? C64Key::restore : C64Key(isize(code / 8), isize(code % 8)); }

    /* One character each six frames: down for three, up for three. */
    static void typed(const std::string &text, i64 at, u8 held[RR_C64_KEYS])
    {
        if (at < 0 || at / 6 >= i64(text.size()) || at % 6 >= 3) return;
        for (auto &key : C64Key::translate(text[size_t(at / 6)])) if (key.row >= 0 && key.row < 8) held[key.row * 8 + key.col] = 1;
    }

    RrC64Moment moment() const
    {
        return { c64.cpu.getPC0(), u8(c64.cpu.reg.sp), u8(c64.cpu.readPort()), c64.drive8.isRotating(), c64.mem.ram };
    }

    /* Before a frame: the first disk, the start command, RUN at the next READY, then the player's own hands. While the script types, the
       keyboard is its own; the joysticks are the player's from the first frame. */
    void inputs()
    {
        u8 held[RR_C64_KEYS] = { };
        i64 typedBy = TYPING_FROM + 6 * i64(start.size() + 1);
        bool typing = false;
        if (host.frame == INSERT_AT && diskCount) insert(0);
        if (!start.empty()) {
            if (host.frame >= TYPING_FROM && host.frame < typedBy) { typed(start + "\n", host.frame - TYPING_FROM, held); typing = true; }
            else if (host.runFrame >= 0 && host.frame < host.runFrame + 24) { typed("run\n", host.frame - host.runFrame, held); typing = true; }
            else if (!host.started && host.frame >= START_GIVES_UP) host.started = i32(host.frame);
            else if (!host.started && host.frame >= typedBy + 60) {
                auto now = moment();
                auto doing = rr_c64_doing(&now);
                host.readyFor = doing == RR_C64_AT_READY ? std::max<i64>(host.readyFor, 0) + 1 : doing == RR_C64_IN_BASIC ? std::min<i64>(host.readyFor, 0) - 1 : 0;
                if (host.runFrame >= 0) host.started = i32(host.frame);
                else if (host.readyFor == READY_FRAMES) host.runFrame = host.frame + 1;
                else if (doing == RR_C64_IN_RAM || host.readyFor == -READY_FRAMES) host.started = i32(host.frame);      // a program that starts itself
            }
        }
        if (!typing) memcpy(held, wanted, sizeof held);
        for (int code = 0; code < RR_C64_KEYS; code++)
            if (held[code] != host.keys[code]) {
                held[code] ? c64.keyboard.press(keyOf(code)) : c64.keyboard.release(keyOf(code));
                host.keys[code] = held[code];
            }
    }

    // ------------------------------------------------------------------------------------------------------------- disks

    const FloppyDisk *content(int index) const
    {
        if (index == host.disk && c64.drive8.hasDisk() && !c64.drive8.diskToInsert) return c64.drive8.disk.get();
        return written[index] ? written[index].get() : pristine[index].get();
    }

    /* The disk in the drive as the game left it, kept before it goes out. */
    void keepDisk()
    {
        auto &drive = c64.drive8;
        if (drive.hasDisk() && drive.hasModifiedDisk()) {
            if (!written[host.disk]) written[host.disk] = std::make_unique<FloppyDisk>();
            *written[host.disk] = *drive.disk;
        }
    }

    bool insert(int index)
    {
        if (index < 0 || index >= DISKS || !pristine[index] || c64.drive8.diskToInsert) return false;
        keepDisk();
        auto disk = std::make_unique<FloppyDisk>();
        *disk = written[index] ? *written[index] : *pristine[index];
        c64.drive8.insertDisk(std::move(disk));
        host.disk = index;
        return true;
    }

    static bool sameTrack(const FloppyDisk &a, const FloppyDisk &b, int ht)
    {
        return a.length.halftrack[ht] == b.length.halftrack[ht] && !memcmp(a.data.halftrack[ht], b.data.halftrack[ht], sizeof a.data.halftrack[ht]);
    }

    template <class Visit> void writes(Visit visit) const
    {
        for (int index = 0; index < DISKS; index++) {
            if (!pristine[index]) continue;
            auto *now = content(index);
            if (now == pristine[index].get() || !now->isModified()) continue;
            for (int ht = 1; ht <= HALFTRACKS; ht++) if (!sameTrack(*now, *pristine[index], ht)) visit(index, ht, *now);
        }
    }

    // ------------------------------------------------------------------------------------------------------------ a frame

    bool frame()
    {
        inputs();
        u64 target = c64.frame + 1;
        c64.rrDispatch();
        for (;;) {
            try { c64.rrRunFrame(target); break; }
            catch (StateChangeException &) { c64.rrDispatch(); }
        }
        host.frame++;
        capture();
        bool turning = c64.drive8.isRotating();
        if (wasTurning && !turning && c64.drive8.hasModifiedDisk()) pending = true;
        wasTurning = turning;
        // The drive reads for the machine when it turns and the bus between them moved lately (the core counts its idle frames). The motor alone says nothing: a game may leave it on.
        if (rr_loading_busy(&loading, u64(host.frame), turning && c64.iec.metrics.idle < 2))
            rr_loading_note(&loading, rr_wide_digest(0, picture.data(), size_t(lines()) * RR_C64_PICTURE_WIDTH * 4),
                            rr_loading_sounds(sound.data() + sound.size() - 2 * info.samples, 2 * info.samples));
        return true;
    }

    void capture()
    {
        auto &texture = c64.videoPort.getTexture();
        int height = lines();
        info = { };
        for (int y = 0; y < height; y++) {
            auto *from = texture.pixels.ptr + (isize(y) + PAL::FIRST_VISIBLE_LINE) * Texture::width + PAL::FIRST_VISIBLE_PIXEL;
            auto *to = picture.data() + size_t(y) * RR_C64_PICTURE_WIDTH;
            for (int x = 0; x < RR_C64_PICTURE_WIDTH; x++) {
                u32 p = from[x];
                to[x] = (p & 0xFF) << 16 | (p & 0xFF00) | (p >> 16 & 0xFF);
            }
        }
        auto &stream = c64.audioPort.stream;
        if (soundTaken) { sound.erase(sound.begin(), sound.begin() + isize(soundTaken)); soundTaken = 0; }
        if (sound.size() > 2 * RR_C64_AUDIO_RATE) sound.clear();        // nobody reads it
        size_t before = sound.size();
        /* Twice what the core mixes: it puts its one SID « in the middle » by halving it on each side, and its master volume only fades in while its own
           thread runs, which is never here. Measured on IK+: a peak of -13 dBFS before, -7 after; the SID's full scale still cannot clip. */
        auto sample = [](float v) { return i16(std::lrintf(std::clamp(v * 2.0f, -1.0f, 1.0f) * 32767.0f)); };
        while (!stream.isEmpty()) { auto pair = stream.read(); sound.push_back(sample(pair.l)); sound.push_back(sample(pair.r)); }
        info.samples = u32((sound.size() - before) / 2);
        info.pcm = mix(HASH_START, sound.data() + before, (sound.size() - before) * 2);
        for (size_t i = before; i < sound.size(); i++) if (std::abs(sound[i] - sound[before]) > 64) { info.audible = 1; break; }
        registers();
    }

    /* The frame number and the 6510's registers as the machine has them now: after a frame, and after a load (a digest asked right after it is the state's). */
    void registers()
    {
        info.frame = u64(host.frame);
        info.pc = c64.cpu.getPC0(); info.a = c64.cpu.reg.a; info.x = c64.cpu.reg.x; info.y = c64.cpu.reg.y;
        info.sp = u8(c64.cpu.reg.sp); info.p = c64.cpu.getP();
    }

    void hashes(RrC64FrameInfo &out) const
    {
        size_t pixels = size_t(lines()) * RR_C64_PICTURE_WIDTH;
        out = info;
        out.video = mix(HASH_START, picture.data(), pixels * 4);
        out.nonblack = std::any_of(picture.begin(), picture.begin() + isize(pixels), [&](u32 p) { return p != picture[0]; });
        out.ram = mix(HASH_START, c64.mem.ram, 65536);
        out.drive = mix(HASH_START, c64.drive8.mem.ram, sizeof c64.drive8.mem.ram);
        u16 cpu[4] = { c64.drive8.cpu.getPC0(), u16(c64.drive8.cpu.reg.a), u16(c64.drive8.cpu.reg.x), u16(c64.drive8.getHalftrack()) };
        out.drive = mix(out.drive, cpu, sizeof cpu);
    }

    // ------------------------------------------------------------------------------------------------------------ states

    /* What the core keeps outside its own snapshot between two frames: the samples the SID made since the end of the picture. */
    void pendingSamples(Writer &to) const
    {
        auto &stream = c64.sidBridge.sid[0].stream;
        to.number(u64(stream.count()), 4);
        for (isize i = stream.begin(); i != stream.end(); i = stream.next(i)) to.number(u16(stream.elements[i]), 2);
    }

    std::vector<u8> save() const
    {
        Writer to;
        to.bytes(STATE_MAGIC, 8);
        to.number(identity, 8);
        to.number(u64(host.frame), 8); to.number(u64(host.runFrame), 8); to.number(u64(host.readyFor), 8);
        to.number(u32(host.disk), 4); to.number(u32(host.started), 4);
        to.bytes(host.stick, 2); to.bytes(host.keys, RR_C64_KEYS);
        pendingSamples(to);
        // The disks written and taken out: their half-tracks that differ from the images
        Writer tracks; u32 count = 0;
        for (int index = 0; index < DISKS; index++)
            if (written[index])
                for (int ht = 1; ht <= HALFTRACKS; ht++)
                    if (!sameTrack(*written[index], *pristine[index], ht)) { track(tracks, index, ht, *written[index]); count++; }
        to.number(count, 4);
        to.bytes(tracks.out.data(), tracks.out.size());
        auto &machine = const_cast<C64 &>(c64);
        // The disk in the drive: its half-tracks that differ from the image it started from, and the machine's state without it (the whole disk is most of a
        // state, and a rollback saves and loads one every frame). A disk going out or in is kept whole by the core as before.
        auto &drive = machine.drive8;
        const bool lean = drive.hasDisk() && !drive.diskToInsert && host.disk >= 0 && host.disk < DISKS && pristine[host.disk];
        to.number(lean ? 1 : 0, 1);
        struct Lean {
            Drive &drive;
            ~Lean() { drive.rrLean = false; }
        } held { drive };
        if (lean) {
            Writer delta; u32 changed = 0;
            for (int ht = 1; ht <= HALFTRACKS; ht++)
                if (!sameTrack(*drive.disk, *pristine[host.disk], ht)) { track(delta, host.disk, ht, *drive.disk); changed++; }
            to.number(drive.disk->isModified() ? 1 : 0, 1);
            to.number(changed, 4);
            to.bytes(delta.out.data(), delta.out.size());
            drive.rrLean = true;
        }
        size_t size = size_t(machine.size()), at = to.out.size() + 8;
        to.number(size, 8);
        to.out.resize(at + size);
        machine.save(to.out.data() + at);
        return std::move(to.out);
    }

    static void track(Writer &to, int index, int ht, const FloppyDisk &disk)
    {
        to.number(u64(index), 1); to.number(u64(ht), 1);
        to.number(u64(disk.length.halftrack[ht]), 4);
        to.bytes(disk.data.halftrack[ht], sizeof disk.data.halftrack[ht]);
    }

    struct Track { int index, ht; isize length; const u8 *data; };
    bool tracks(Reader &from, u32 count, std::vector<Track> &out) const
    {
        constexpr size_t bytes = sizeof(FloppyDisk().data.halftrack[0]);
        for (u32 i = 0; i < count; i++) {
            Track t;
            t.index = int(from.number(1)); t.ht = int(from.number(1)); t.length = isize(from.number(4)); t.data = from.bytes(bytes);
            if (!from.good || t.index >= DISKS || !pristine[t.index] || t.ht < 1 || t.ht > HALFTRACKS || t.length < 0 || t.length > isize(bytes * 8)) return false;
            out.push_back(t);
        }
        return true;
    }

    void apply(const std::vector<Track> &all)
    {
        for (auto &disk : written) disk = nullptr;
        for (auto &t : all) {
            auto &disk = written[t.index];
            if (!disk) { disk = std::make_unique<FloppyDisk>(); *disk = *pristine[t.index]; }
            disk->length.halftrack[t.ht] = t.length;
            memcpy(disk->data.halftrack[t.ht], t.data, sizeof disk->data.halftrack[t.ht]);
            disk->setModified(true);
        }
    }

    bool load(const u8 *data, size_t size)
    {
        Reader from { data, data + size };
        auto *magic = from.bytes(8);
        if (!magic || memcmp(magic, STATE_MAGIC, 8) || from.number(8) != identity) return false;
        Host then;
        then.frame = i64(from.number(8)); then.runFrame = i64(from.number(8)); then.readyFor = i64(from.number(8));
        then.disk = i32(from.number(4)); then.started = i32(from.number(4));
        auto *sticks = from.bytes(2), *keys = from.bytes(RR_C64_KEYS);
        u64 samples = from.number(4);
        auto *waiting = samples < 2048 ? from.bytes(size_t(samples) * 2) : nullptr;
        u32 count = u32(from.number(4));
        std::vector<Track> out;
        if (!from.good || !waiting || count > u32(DISKS * HALFTRACKS) || then.disk < 0 || then.disk >= DISKS || !pristine[then.disk]) return false;
        if (!tracks(from, count, out)) return false;
        const bool lean = from.number(1) == 1;
        bool modified = false;
        std::vector<Track> inDrive;
        if (lean) {
            modified = from.number(1) != 0;
            u32 changed = u32(from.number(4));
            if (!from.good || changed > u32(HALFTRACKS) || !tracks(from, changed, inDrive)) return false;
            for (auto &t : inDrive) if (t.index != then.disk) return false;
        }
        u64 bytes = from.number(8);
        if (!from.good || size_t(from.end - from.at) != bytes) return false;

        struct Lean {
            Drive &drive;
            ~Lean() { drive.rrLean = false; }
        } held { c64.drive8 };
        c64.drive8.rrLean = lean;
        c64.rrDriveTime = 0;            // a frame that failed may have left cycles of the machine that goes away
        c64.load(from.at);
        c64.drive8.rrLean = false;
        apply(out);
        if (lean) {
            auto disk = std::make_unique<FloppyDisk>();
            *disk = *pristine[then.disk];
            for (auto &t : inDrive) {
                disk->length.halftrack[t.ht] = t.length;
                memcpy(disk->data.halftrack[t.ht], t.data, sizeof disk->data.halftrack[t.ht]);
            }
            disk->setModified(modified);
            c64.drive8.disk = std::move(disk);
        }
        auto &stream = c64.sidBridge.sid[0].stream;
        stream.clear();
        for (u64 i = 0; i < samples; i++) stream.write(i16(waiting[2 * i] | waiting[2 * i + 1] << 8));
        emptySound();
        // The load let go of the joysticks (they are the host's, not the machine's): held again as the state had them. The keys are in it.
        host = then;
        memcpy(host.keys, keys, RR_C64_KEYS);
        host.stick[0] = host.stick[1] = 0;
        stick(0, sticks[0]); stick(1, sticks[1]);
        c64.setHeadless(false);
        c64.rrDispatch();
        sound.clear(); soundTaken = 0;
        wasTurning = c64.drive8.isRotating();
        rr_loading_moved(&loading);
        registers();
        return true;
    }
};

// ---------------------------------------------------------------------------------------------------------------------- the C interface

RrC64Session *rr_c64_open(const RrC64Game *game, char *error, size_t error_size)
{
    std::unique_ptr<RrC64Session> session;
    std::string reason;
    try {
        if (game->disk_count > RR_C64_MAX_DISKS) throw std::runtime_error("Too many disks");
        session = std::make_unique<RrC64Session>();
        session->open(*game);
        return session.release();
    } catch (const std::exception &problem) { reason = problem.what(); }
    catch (...) { reason = "the core refused this game"; }
    if (error && error_size) snprintf(error, error_size, "The Commodore 64 cannot start: %s", reason.c_str());
    return nullptr;
}
void rr_c64_close(RrC64Session *s) { delete s; }

void rr_c64_joystick(RrC64Session *s, unsigned port, unsigned bits) { if (port == 1 || port == 2) s->stick(int(port) - 1, bits & 31); }
unsigned rr_c64_joystick_bits(const RrC64Session *s, unsigned port) { return port == 1 || port == 2 ? s->host.stick[port - 1] : 0; }
void rr_c64_keys(RrC64Session *s, const uint8_t held[RR_C64_KEYS]) { for (int i = 0; i < RR_C64_KEYS; i++) s->wanted[i] = held[i] != 0; }

int rr_c64_frame(RrC64Session *s)
{
    try { return s->frame() ? 0 : -1; }
    catch (const std::exception &problem) { s->error = problem.what(); }
    catch (...) { s->error = "the core stopped"; }
    return -1;
}
const char *rr_c64_error(const RrC64Session *s) { return s->error.c_str(); }
uint64_t rr_c64_frame_number(const RrC64Session *s) { return u64(s->host.frame); }
uint64_t rr_c64_jams(const RrC64Session *s) { return s->c64.cpu.rrJams; }
uint64_t rr_c64_drive_jams(const RrC64Session *s) { return s->c64.drive8.cpu.rrJams; }
int rr_c64_starting(const RrC64Session *s) { return !s->start.empty() && !s->host.started; }
uint64_t rr_c64_started_frame(const RrC64Session *s) { return u64(s->host.started); }
int rr_c64_basic_line(const RrC64Session *s) { return rr_c64_line_of(s->c64.mem.ram); }

const uint32_t *rr_c64_picture(const RrC64Session *s) { return s->picture.data(); }
int rr_c64_picture_height(const RrC64Session *s) { return s->lines(); }
double rr_c64_aspect(const RrC64Session *s) { return (s->c64.vic.pal() ? 0.9365 : 0.75) * RR_C64_PICTURE_WIDTH / s->lines(); }
double rr_c64_refresh_rate(const RrC64Session *s) { return s->c64.vic.pal() ? 985248.0 / (63 * 312) : 1022727.0 / (65 * 263); }
size_t rr_c64_audio(RrC64Session *s, int16_t *pcm, size_t capacity)
{
    size_t frames = std::min(capacity, (s->sound.size() - s->soundTaken) / 2);
    memcpy(pcm, s->sound.data() + s->soundTaken, frames * 4);
    s->soundTaken += frames * 2;
    return frames;
}

int rr_c64_insert_disk(RrC64Session *s, unsigned index) { return (index < s->diskCount || index == RR_C64_SAVE_DISK) && s->insert(int(index)) ? 0 : -1; }
unsigned rr_c64_disk_index(const RrC64Session *s) { return unsigned(s->host.disk); }
unsigned rr_c64_disk_count(const RrC64Session *s) { return s->diskCount; }
int rr_c64_drive_turning(const RrC64Session *s) { return s->c64.drive8.isRotating(); }
double rr_c64_drive_track(const RrC64Session *s) { return (double(s->c64.drive8.getHalftrack()) + 1) / 2; }
int rr_c64_loading(const RrC64Session *s) { return s->loading.now; }
uint64_t rr_c64_loading_frames(const RrC64Session *s) { return s->loading.count; }

uint64_t rr_c64_interpreted(const RrC64Session *s) { return s->c64.rrInstructions; }
uint64_t rr_c64_drive_interpreted(const RrC64Session *s) { return s->c64.drive8.rrInstructions; }
void rr_c64_set_native(RrC64Session *s, int on) { s->c64.rrNative = on != 0; }
void rr_c64_set_native_drive(RrC64Session *s, int on) { s->c64.rrNativeDrive = on != 0; }
void rr_c64_drive_counts(const RrC64Session *s, uint64_t out[7])
{
    auto &d = s->c64.drive8;
    out[0] = d.rrRomNative; out[1] = d.rrRomUnlisted; out[2] = d.rrNativeObserved; out[3] = d.rrNativeSwept; out[4] = d.rrNativeReused; out[5] = d.rrRamUnlisted;
    out[6] = d.rrNativeEntries;
}
uint64_t rr_c64_native(const RrC64Session *s) { return s->c64.rrNativeInstructions; }
void rr_c64_shapes_teach(RrC64Session *s, int on)
{
    if (on) s->c64.rrShapesAttach();
    s->c64.rrTeach = s->c64.drive8.rrTeach = on != 0;
}
size_t rr_c64_shapes_save(RrC64Session *s, uint8_t **out)
{
    auto table = s->c64.rrShapesSave();
    *out = nullptr;
    if (table.empty() || !(*out = (uint8_t *)malloc(table.size()))) return 0;
    memcpy(*out, table.data(), table.size());
    return table.size();
}
int rr_c64_shapes_load(RrC64Session *s, const void *data, size_t size) { return s->c64.rrShapesLoad((const u8 *)data, size); }
void rr_c64_peddle_counts(const RrC64Session *s, uint64_t out[3], uint64_t ops[256])
{
    out[0] = s->c64.rrEntries; out[1] = s->c64.rrFlagged; out[2] = s->c64.rrNativeEntries;
    for (int i = 0; i < 256; i++) ops[i] = s->c64.rrPeddleOps[i];
}
void rr_c64_shapes_counts(const RrC64Session *s, uint64_t out[6])
{
    const C64 &m = s->c64;
    out[0] = m.rrNativeObserved; out[1] = m.rrNativeSwept; out[2] = m.rrNativeReused; out[3] = m.rrRomNative; out[4] = m.rrRomInterpreted; out[5] = m.rrFastGame;
}

void rr_c64_frame_info(const RrC64Session *s, RrC64FrameInfo *info) { s->hashes(*info); }
const uint8_t *rr_c64_ram(const RrC64Session *s) { return s->c64.mem.ram; }

size_t rr_c64_writes_serialize(const RrC64Session *s, uint8_t **out)
{
    Writer tracks, to;
    u32 count = 0;
    s->writes([&](int index, int ht, const FloppyDisk &disk) { RrC64Session::track(tracks, index, ht, disk); count++; });
    *out = nullptr;
    if (!count) return 0;
    to.bytes(WRITES_MAGIC, 8);
    to.number(count, 4);
    to.bytes(tracks.out.data(), tracks.out.size());
    to.number(mix(HASH_START, to.out.data(), to.out.size()), 8);
    if (!(*out = (uint8_t *)malloc(to.out.size()))) return 0;
    memcpy(*out, to.out.data(), to.out.size());
    return to.out.size();
}

/* The half-tracks of the file form into `all`. 0, or 3 for anything but a whole one. */
static int writes_read(RrC64Session *s, const uint8_t *data, size_t size, std::vector<RrC64Session::Track> &all)
{
    if (size < 20) return 3;
    Reader from { data, data + size - 8 }, sum { data + size - 8, data + size };
    auto *magic = from.bytes(8);
    if (memcmp(magic, WRITES_MAGIC, 8) || sum.number(8) != mix(HASH_START, data, size - 8)) return 3;
    u32 count = u32(from.number(4));
    return count > u32(DISKS * HALFTRACKS) || !s->tracks(from, count, all) || from.at != from.end ? 3 : 0;
}
int rr_c64_writes_refused(RrC64Session *s, const uint8_t *data, size_t size)
{
    std::vector<RrC64Session::Track> all;
    return writes_read(s, data, size, all);
}
int rr_c64_writes_restore(RrC64Session *s, const uint8_t *data, size_t size)
{
    std::vector<RrC64Session::Track> all;
    if (s->c64.drive8.diskToInsert || writes_read(s, data, size, all)) return 3;
    s->apply(all);
    /* A machine that already holds its disk (the state an exported game starts from, a restart) has the old tracks in the drive: the written ones go in. */
    auto &drive = s->c64.drive8;
    if (drive.hasDisk())
        for (auto &t : all)
            if (t.index == s->host.disk) {
                drive.disk->length.halftrack[t.ht] = t.length;
                memcpy(drive.disk->data.halftrack[t.ht], t.data, sizeof drive.disk->data.halftrack[t.ht]);
                drive.disk->setModified(true);
            }
    return 0;
}
int rr_c64_writes_pending(RrC64Session *s) { bool now = s->pending; s->pending = false; return now; }
unsigned rr_c64_writes_count(const RrC64Session *s) { unsigned n = 0; s->writes([&](int, int, const FloppyDisk &) { n++; }); return n; }

size_t rr_c64_state_bound(const RrC64Session *s)
{
    // The machine with a second disk waiting, every sample waiting, and the half-tracks of the written disks
    size_t disk = sizeof(FloppyDisk().data) + sizeof(FloppyDisk().length) + 64, kept = 0;
    for (auto &w : s->written) if (w) kept += HALFTRACKS * (sizeof(FloppyDisk().data.halftrack[0]) + 6);
    return size_t(const_cast<C64 &>(s->c64).size()) + 2 * disk + 8192 + kept;
}
size_t rr_c64_state_save(const RrC64Session *s, void *buffer, size_t capacity)
{
    auto state = s->save();
    if (state.size() > capacity) return 0;
    memcpy(buffer, state.data(), state.size());
    return state.size();
}
int rr_c64_state_load(RrC64Session *s, const void *buffer, size_t size)
{
    try { int loaded = s->load((const u8 *)buffer, size); if (loaded && s->c64.rrShapes) s->c64.rrShapesAttach(); return loaded; }
    catch (const std::exception &problem) { s->error = problem.what(); }
    catch (...) { s->error = "the core refused the state"; }
    return 0;
}
