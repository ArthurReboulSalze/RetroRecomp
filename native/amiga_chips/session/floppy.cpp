// A game on its floppy disks: see floppy.h (MIT, ours).
#include "session.h"

#include <algorithm>
#include <cstring>

namespace fs = std::filesystem;
using namespace rr_amiga_disksave;
using rr_amiga_diskwait::Watch;

namespace {

constexpr uint32_t CYLINDER_BYTES = 2 * SECTORS_BYTES, LEAST_CYLINDERS = 80, MOST_CYLINDERS = 84;
constexpr int SWAP_FRAMES = 100;                       // the drive stays empty two seconds: every loader sees the change
constexpr uint64_t FIRE_AFTER = 150, FIRE_FRAMES = 10; // from the change: the press that answers a request
constexpr uint64_t KEEP_AFTER = 250;                   // frames before a disk is saved whose motor never stops
constexpr uint64_t QUIET = 500;                        // frames for the game to see a change that was just made

// ---- the drive
struct Drive {
    uint32_t bits;
    explicit Drive(const RrAmigaSession *s) : bits(rr_machine_drive(s->machine)) {}
    bool motor() const { return bits & 1; }
    bool written() const { return bits & 4; }
    bool reads() const { return bits & 8; }
    bool writes() const { return bits & 16; }
    int side() const { return static_cast<int>(bits >> 5 & 1); }
    int cylinder() const { return static_cast<int>(bits >> 8); }
};

std::vector<uint8_t> track_of(const RrDisk &disk, size_t t) { return {disk.track[t], disk.track[t] + disk.length[t]}; }

// The tracks of a disk that are not its original's: read from the drive for the one in it, kept since it went out for the others.
Tracks changed_tracks(const RrAmigaSession *s, size_t index) {
    const RrFloppy &f = *s->floppy;
    const RrFloppy::Side &disk = f.disks[index];
    if (index != f.at || f.wait) return disk.changed;
    Tracks changed;
    if (!disk.touched && !Drive(s).written()) return changed;
    for (size_t t = 0; t < disk.original.size(); t++)
        if (memcmp(f.drive->track[t], disk.original[t].data(), disk.original[t].size())) changed[static_cast<uint32_t>(t)] = track_of(*f.drive, t);
    return changed;
}

// The disk as it is now, in the drive's place: its original with these tracks on it.
void put_together(RrFloppy &f, RrFloppy::Side &disk, const Tracks &changed) {
    for (size_t t = 0; t < disk.original.size(); t++) {
        const auto found = changed.find(static_cast<uint32_t>(t));
        const std::vector<uint8_t> &now = found == changed.end() ? disk.original[t] : found->second;
        f.drive->length[t] = static_cast<uint32_t>(now.size());
        std::copy(now.begin(), now.end(), f.drive->track[t]);
    }
    disk.touched = disk.touched || !changed.empty();
}

// ---- the save files

// disk1.rrdisk, disk2.rrdisk...
std::string save_name(size_t index) { return "disk" + std::to_string(index + 1) + ".rrdisk"; }
fs::path save_file(const RrAmigaSession *s, size_t index) { return s->save_dir / save_name(index); }

// The changed tracks as the save file holds them: an AmigaDOS track as its sectors, left out when they are the image's own again.
File to_save(const RrFloppy::Side &disk, const Tracks &tracks) {
    File out;
    for (const auto &[t, mfm] : tracks) {
        std::vector<uint8_t> sectors;
        if (!sectors_of(mfm, t, sectors)) {
            out[t] = {true, mfm};
            continue;
        }
        const size_t at = size_t{t} * SECTORS_BYTES;
        if (at + SECTORS_BYTES > disk.size || memcmp(disk.image + at, sectors.data(), SECTORS_BYTES)) out[t] = {false, std::move(sectors)};
    }
    return out;
}

// And back: the sectors laid out as the image's are. A track kept as MFM takes this machine's length, cut or padded with empty cells.
Tracks from_save(const RrFloppy::Side &disk, const File &file) {
    std::vector<uint8_t> image(MOST_CYLINDERS * CYLINDER_BYTES);
    std::copy(disk.image, disk.image + disk.size, image.begin());
    for (const auto &[t, saved] : file)
        if (!saved.mfm) std::copy(saved.bytes.begin(), saved.bytes.end(), image.begin() + static_cast<ptrdiff_t>(t * SECTORS_BYTES));
    const auto laid_out = std::make_unique<RrDisk>();
    rr_disk_from_adf(laid_out.get(), image.data(), image.size());
    Tracks out;
    for (const auto &[t, saved] : file) {
        if (t >= disk.original.size()) continue;
        std::vector<uint8_t> track = saved.mfm ? saved.bytes : track_of(*laid_out, t);
        track.resize(disk.original[t].size(), 0xAA);
        if (track != disk.original[t]) out[t] = std::move(track);
    }
    return out;
}

// False when it is to be tried again (Slot::write).
bool write_disk(RrAmigaSession *s, size_t index) {
    RrFloppy::Side &disk = s->floppy->disks[index];
    if (!disk.slot.write(save_file(s, index), disk.digest, to_save(disk, changed_tracks(s, index)))) return false;
    if (!disk.slot.held) s->known.files[save_name(index)] = disk.slot.written;
    return true;
}

// What the game wrote goes to the disk's save file once the drive's motor stops (its save is over), or after five seconds for a game that
// never stops it.
void keep_disk(RrAmigaSession *s, bool now) {
    RrFloppy &f = *s->floppy;
    const Drive drive(s);
    const bool in = !f.wait, written = in && drive.written();
    if (s->saves && (now || s->frame % KEEP_AFTER == 0)) // a disk that went out while its file refused the write
        for (size_t n = 0; n < f.disks.size(); n++)
            if (f.disks[n].slot.unsaved && (n != f.at || !written)) write_disk(s, n);
    if (s->saves && !now && s->frame % KEEP_AFTER == 0)
        for (RrFloppy::Side &disk : f.disks) f.late += disk.slot.late();
    if (!written) {
        f.dirty = 0;
        return;
    }
    f.disks[f.at].touched = true;
    if (!f.dirty) f.dirty = s->frame;
    if (!now && (drive.writes() || (drive.motor() && s->frame - f.dirty < KEEP_AFTER))) return;
    if (s->saves && !write_disk(s, f.at)) {
        f.dirty = s->frame; // tried again later
        return;
    }
    rr_machine_disk_saved(s->machine);
    f.dirty = 0;
}

// ---- changes of disk

void go_in(RrAmigaSession *s) {
    RrFloppy &f = *s->floppy;
    f.wait = 0;
    put_together(f, f.disks[f.at], f.disks[f.at].changed);
    rr_machine_insert_disk(s->machine, &s->memory, 1, 0);
}
void finish_swap(RrAmigaSession *s) {
    if (s->floppy->wait) go_in(s);
}
void begin_swap(RrAmigaSession *s, size_t index) {
    RrFloppy &f = *s->floppy;
    rr_floppy_leave(s);
    rr_machine_insert_disk(s->machine, &s->memory, 0, 0);
    f.dirty = 0, f.at = index, f.wait = SWAP_FRAMES;
}

// The volume name of an AmigaDOS disk in lower case, from its root block (block 880 of a double-density disk), or empty.
std::string volume_name(const uint8_t *image, uint32_t size) {
    if (size < 881 * SECTOR_BYTES) return "";
    const uint8_t *root = image + 880 * SECTOR_BYTES;
    static constexpr uint8_t type[4] = {0, 0, 0, 2}, kind[4] = {0, 0, 0, 1};
    if (memcmp(root, type, 4) || memcmp(root + 508, kind, 4) || !root[432] || root[432] > 30) return "";
    std::string name(reinterpret_cast<const char *>(root) + 433, root[432]);
    std::transform(name.begin(), name.end(), name.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return name;
}

// The digest of the picture shown, as the trace gives it (rr_amiga_frame_info).
uint64_t picture_digest(const RrAmigaSession *s) {
    return rr_wide_digest(1469598103934665603ull, s->picture.data(), static_cast<size_t>(RR_AMIGA_PICTURE_WIDTH) * s->rows * sizeof(uint32_t));
}

// ---- the disk a game waits for, put in without the player
//
// As in RR's session (amiga_session.cpp, disk_auto), number for number: a wait is proved before the drive is touched. The machine is kept, the
// frames to come are run with another disk (and a fire press, for a game that waits for one), and taken back. The disk is the right one when
// the game goes on to read many more cylinders with it than with the disk already there. Only then does it go in, for good.

// Frames of a trial: without any reading (an AmigaDOS that idles looks at once), for a disk hardly read, for one the game began to read.
constexpr int TRIAL_NONE = 500, TRIAL_CALM = 300, TRIAL_FRAMES = 700, TRIAL_LONG = 1500;
constexpr int TRIAL_QUIET = 300, TRIAL_LEFT = 150;    // frames since the last reading that end it: of a disk being read, of one hardly read
constexpr size_t TRIAL_LOADS = 8, TRIAL_BEGUN = 3;    // cylinders read: a trial ends early; the least for a right disk
constexpr int TRIAL_WRITES = 11;                      // sectors a game may change on a disk it is tried with: a track's worth

// What the game does with a disk: the cylinders it reads (-1 when it stopped, or wrote more than TRIAL_WRITES), the frames run, those since its
// last reading, and whether it wrote.
struct Trial {
    int cylinders = -1, frames = 0, quiet = 0;
    bool wrote = false;
};

}  // namespace

#ifdef RR_AMIGA_NATIVE
extern "C" uint64_t rr_amiga_native_total, rr_amiga_translated_total, rr_amiga_swept_total, rr_amiga_learned_total, rr_amiga_walked_total, rr_amiga_kick_total;
#endif

namespace {

// The counters of the report: a trial's frames are taken back, so what they counted is too.
std::vector<uint64_t *> counters(RrAmigaSession *s) {
    return {&s->interpreted, &s->kick_interpreted,
#ifdef RR_AMIGA_NATIVE
            &rr_amiga_native_total, &rr_amiga_translated_total, &rr_amiga_swept_total, &rr_amiga_learned_total, &rr_amiga_walked_total, &rr_amiga_kick_total,
#endif
    };
}

// The game run for `frames` frames with the disk `index` in the drive (0: as long as it tells something). The session is as before afterwards.
// `calm`: AmigaDOS idles, and looks at a disk as soon as it is in the drive.
Trial disk_trial(RrAmigaSession *s, size_t index, bool fire, int frames, bool calm = false) {
    RrFloppy &f = *s->floppy;
    std::vector<uint8_t> image(rr_amiga_snap_bound(s));
    const size_t size = rr_amiga_snap_save(s, image.data(), image.size());
    if (!size) return {};
    const std::vector<int16_t> pcm = s->pcm;
    std::vector<std::pair<Tracks, bool>> written;
    for (const auto &disk : f.disks) written.push_back({disk.changed, disk.touched});
    const bool saves = s->saves, effects = s->effects;
    std::vector<uint64_t> counted;
    for (const uint64_t *one : counters(s)) counted.push_back(*one);
    f.trial = true, s->saves = false, s->effects = false;
    uint16_t *const picture = s->memory.picture;
    s->memory.picture = nullptr; // no line is drawn: several times faster

    const uint64_t start = s->frame;
    const size_t home = f.at;
    std::set<int> cylinders;
    bool sound = true;
    if (index != f.at) begin_swap(s, index);
    const Tracks before = f.disks[index].changed;
    f.press_at = fire ? start + FIRE_AFTER : 0;
    if (fire) { // what the player holds now is let go before the press
        static constexpr uint8_t none[128] = {};
        rr_amiga_joystick(s, 0);
        if (s->joy2) rr_amiga_joystick2(s, 0);
        if (s->mouse_left || s->mouse_right) rr_amiga_mouse(s, 0, 0, 0, 0);
        rr_amiga_keys(s, none);
    }
    uint64_t last = start;
    const auto on = [&] {
        const auto ran = static_cast<int>(s->frame - start), quiet = static_cast<int>(s->frame - last);
        if (Drive(s).writes() && ran < TRIAL_LONG) return true; // a track is judged once it is whole
        if (frames) return ran < frames;
        if (cylinders.empty()) return ran < (calm ? TRIAL_CALM : TRIAL_NONE);
        if (cylinders.size() < TRIAL_BEGUN) return ran < TRIAL_FRAMES && quiet < TRIAL_LEFT;
        return cylinders.size() < TRIAL_LOADS && ran < TRIAL_LONG && quiet < TRIAL_QUIET;
    };
    while (sound && on()) {
        sound = rr_amiga_frame(s) == 0;
        if (f.alive && !((s->frame - start) % 25)) f.alive();
        const Drive drive(s);
        if (sound && drive.reads()) cylinders.insert(drive.cylinder()), last = s->frame;
    }
    Trial result;
    result.frames = static_cast<int>(s->frame - start), result.quiet = static_cast<int>(s->frame - last);
    if (sound && !f.wait && index != home) {
        const Tracks after = changed_tracks(s, index);
        result.wrote = after != before;
        const int sectors = result.wrote ? sectors_written(f.disks[index].original, before, after) : 0;
        if (sectors < 0 || sectors > TRIAL_WRITES) sound = false;
    }

    s->memory.picture = picture;
    const bool back = rr_amiga_snap_load(s, image.data(), size) != 0;
    size_t n = 0;
    for (uint64_t *one : counters(s)) *one = counted[n++];
    f.trial = false, s->saves = saves, s->effects = effects;
    for (n = 0; n < f.disks.size(); n++) f.disks[n].changed = std::move(written[n].first), f.disks[n].touched = written[n].second;
    s->pcm = pcm;
    if (!back) {
        s->error = "The machine could not be put back after a disk was tried.";
        return {};
    }
    if (sound) result.cylinders = static_cast<int>(cylinders.size());
    return result;
}

void disk_auto(RrAmigaSession *s) {
    using namespace rr_amiga_diskwait;
    RrFloppy &f = *s->floppy;
    if (f.wait || f.press_at) return;
    const Drive drive(s);
    unsigned cue = 0;
    const bool idles = !drive.motor() && (s->cpu->getPC() & 0xFFFFFFu) >= s->kick_base;
    const uint64_t picture = f.cue_pictures || (idles && f.watch.loaded) ? picture_digest(s) : 0;
    Wait wait = f.watch.note(s->frame, drive.reads(), drive.cylinder() * 2 + drive.side(), drive.motor(), s->cpu->getPC(), picture, f.cues, cue);
    int asked_for = -1;
    if (f.watch.look(s->frame, idles)) {
        for (size_t n = 0; n < f.disks.size() && asked_for < 0; n++) {
            const std::string &volume = f.disks[n].volume;
            if (n == f.at || volume.empty()) continue;
            const int64_t places = asked(s->chip.data(), s->chip.size(), volume) ^ asked(s->slow.data(), s->slow.size(), volume) >> 1;
            if (f.watch.worth(n, places)) asked_for = static_cast<int>(n);
        }
        if (asked_for >= 0) wait = ASKED;
    }
    if (f.watch.calm(s->frame, idles ? picture : 0) && idles && wait == NONE) wait = CALM;
    if (wait == NONE || drive.writes() || drive.written()) return;
    // One trial at a time, in turn: each other disk, alone and with a fire press; a request seen by the conversion starts with its own answer.
    const size_t count = f.disks.size(), others = count - 1;
    size_t index;
    bool fire = false, known = false;
    if (wait == ASKED) { // by its name: that disk, and no fire (a requester closes by itself)
        index = static_cast<size_t>(asked_for), known = true;
    } else if (wait == CALM) {
        index = (f.at + 1 + f.watch.turn) % count;
    } else if (wait == CUED && !f.watch.tried && f.cues[cue].disk != f.at) {
        index = f.cues[cue].disk, fire = f.cues[cue].press, known = true;
    } else {
        index = (f.at + 1 + f.try_next / 2) % count, fire = f.try_next % 2 != 0;
        f.try_next = (f.try_next + 1) % (2 * others);
    }
    const Trial with = disk_trial(s, index, fire, 0, wait == CALM);
    const auto loads = static_cast<int>(TRIAL_LOADS), begun = static_cast<int>(TRIAL_BEGUN);
    // Without it: the frames the drive had with it, the two seconds it stood empty apart. A disk that is not clearly right gets them all.
    const int rest = with.cylinders >= loads ? with.frames - SWAP_FRAMES : with.frames;
    bool right = false;
    if (known && with.cylinders >= loads) {
        right = true;
    } else if (wait == CALM) {
        right = with.cylinders >= loads && disk_trial(s, f.at, false, rest).cylinders < begun;
    } else if (wait == ASKED) {
        right = with.cylinders >= begun && with.cylinders > disk_trial(s, f.at, false, rest).cylinders;
    } else if (with.cylinders >= begun) {
        const Trial without = disk_trial(s, f.at, fire, rest);
        right = with.cylinders >= loads ? without.cylinders * 2 <= with.cylinders
                                        : with.quiet >= TRIAL_QUIET && without.cylinders < with.cylinders && without.quiet < without.frames - SWAP_FRAMES;
    }
    // It wrote on it: the right disk is the only one the game loads from, whatever told of the request.
    if (right && with.wrote) {
        right = with.cylinders >= loads;
        for (size_t n = 0; right && n < count; n++)
            if (n != index) right = disk_trial(s, n, fire, n == f.at ? rest : with.frames).cylinders * 2 <= with.cylinders;
    }
    if (!s->error.empty()) return;
    if (!right) {
        f.refused[wait == CUED]++;
        if (wait == ASKED) f.watch.unasked(s->frame, index);
        else if (wait == CALM) f.watch.unmoved(s->frame, static_cast<unsigned>(others));
        else f.watch.refused(s->frame, static_cast<unsigned>(2 * others));
        return;
    }
    if (rr_amiga_insert_disk(s, static_cast<unsigned>(index))) return;
    f.try_next = 0;
    f.changes.push_back({s->frame, static_cast<unsigned>(index), fire});
    if (fire) f.press_at = s->frame + FIRE_AFTER;
}

// Whether this frame was one of a loading that shows nothing (rr_amiga_loading).
void note_loading(RrAmigaSession *s) {
    RrFloppy &f = *s->floppy;
    if (rr_loading_busy(&f.loading, s->frame, f.wait || Drive(s).reads()))
        rr_loading_note(&f.loading, picture_digest(s), rr_loading_sounds(s->pcm.data(), s->pcm.size()));
}

}  // namespace

// ---- what the session calls ------------------------------------------------------------------------------------------------------
const char *rr_floppy_refused(const RrAmigaGame *game) {
    if (game->model == RR_AMIGA_MODEL_A1200 && (!game->kickstart || game->kickstart_size != 0x80000)) return "A floppy game of the Amiga 1200 needs a Kickstart image of 512 KiB.";
    if (!game->kickstart || (game->kickstart_size != 0x40000 && game->kickstart_size != 0x80000)) return "A floppy game needs a Kickstart image (256 or 512 KiB).";
    if (game->disk_count > RR_AMIGA_MAX_DISKS || game->start_disk >= game->disk_count) return "The game has too many disks.";
    for (unsigned n = 0; n < game->disk_count; n++) {
        const uint32_t size = game->disks[n].size;
        if (!game->disks[n].data || size % CYLINDER_BYTES || size < LEAST_CYLINDERS * CYLINDER_BYTES || size > MOST_CYLINDERS * CYLINDER_BYTES)
            return "The disk image does not have the size of an Amiga double-density disk.";
    }
    return nullptr;
}

void rr_floppy_open(RrAmigaSession *s, const RrAmigaGame *game) {
    s->floppy = std::make_unique<RrFloppy>();
    RrFloppy &f = *s->floppy;
    for (unsigned n = 0; n < game->disk_cue_count && n < RR_AMIGA_MAX_DISK_CUES; n++) {
        const RrAmigaDiskCue &cue = game->disk_cues[n];
        if (cue.disk < game->disk_count) f.cues.push_back({cue.picture != 0, cue.value, cue.disk, cue.press != 0, 0});
        f.cue_pictures = f.cue_pictures || cue.picture;
    }
    f.automatic = game->disk_count > 1 && !game->manual_disks;
    unsigned tries = RR_SAVE_TRIES; // for all the disks together
    f.disks.resize(game->disk_count);
    for (unsigned n = 0; n < game->disk_count; n++) {
        RrFloppy::Side &disk = f.disks[n];
        disk.image = game->disks[n].data, disk.size = game->disks[n].size;
        disk.digest = digest(disk.image, disk.size);
        disk.volume = volume_name(disk.image, disk.size);
        rr_disk_from_adf(f.drive.get(), disk.image, disk.size);
        for (size_t t = 0; t < RR_DISK_TRACKS; t++) disk.original.push_back(track_of(*f.drive, t));
        if (!s->saves) continue;
        File saved;
        switch (disk.slot.start(save_file(s, n), disk.digest, saved, tries)) {
        case Start::NONE: break;
        case Start::READ: disk.changed = from_save(disk, saved); break;
        case Start::ASIDE: s->known.drop(save_name(n)), s->log += "a saved disk is damaged or another disk's: set aside\n"; break;
        case Start::HELD: s->log += "a saved disk is held by another program: the game starts from its original disk and saves nothing on it\n"; break;
        }
    }
    // A name two disks share says nothing of which one is asked for.
    std::vector<std::string> names;
    for (const auto &disk : f.disks) names.push_back(disk.volume);
    for (auto &disk : f.disks)
        if (std::count(names.begin(), names.end(), disk.volume) > 1) disk.volume.clear();
    f.at = game->start_disk;
    s->memory.disk = f.drive.get();
    go_in(s);
}

void rr_floppy_before(RrAmigaSession *s) {
    RrFloppy &f = *s->floppy;
    if (!f.press_at || s->frame < f.press_at) return; // the answer to a request that waits for fire
    if (s->frame < f.press_at + FIRE_FRAMES) {
        rr_amiga_joystick(s, s->joy | RR_AMIGA_JOY_FIRE);
    } else {
        if (f.trial) rr_amiga_joystick(s, s->joy & ~static_cast<unsigned>(RR_AMIGA_JOY_FIRE));
        f.press_at = 0;
    }
}
bool rr_floppy_after(RrAmigaSession *s) {
    RrFloppy &f = *s->floppy;
    keep_disk(s, false);
    if (f.wait == 1) finish_swap(s);
    else if (f.wait) f.wait--;
    return !f.trial;
}
void rr_floppy_shown(RrAmigaSession *s) {
    note_loading(s);
    if (s->floppy->automatic) disk_auto(s);
}
void rr_floppy_leave(RrAmigaSession *s) {
    RrFloppy &f = *s->floppy;
    finish_swap(s);
    keep_disk(s, true);
    f.disks[f.at].changed = changed_tracks(s, f.at);
}
void rr_floppy_keep(RrAmigaSession *s) { keep_disk(s, true); }
bool rr_floppy_held(const RrAmigaSession *s) {
    return std::any_of(s->floppy->disks.begin(), s->floppy->disks.end(), [](const RrFloppy::Side &disk) { return disk.slot.held; });
}
unsigned rr_floppy_saves_refused(const RrAmigaSession *s) {
    unsigned refused = 0;
    for (const auto &disk : s->floppy->disks) refused += disk.slot.refused;
    return refused;
}

// ---- snapshots
namespace {
struct SnapDisk {
    uint32_t at, tracks;
    uint64_t dirty, try_next, press_at;
    int64_t watch[Watch::ALL];
};
struct SnapTrack { uint32_t track, size; };
}  // namespace

size_t rr_floppy_snap_bound(const RrAmigaSession *) { return sizeof(SnapDisk) + RR_DISK_TRACKS * (sizeof(SnapTrack) + RR_TRACK_ROOM); }
size_t rr_floppy_snap_save(RrAmigaSession *s, uint8_t *out) {
    const RrFloppy &f = *s->floppy;
    const Tracks changed = changed_tracks(s, f.at);
    SnapDisk head{static_cast<uint32_t>(f.at), static_cast<uint32_t>(changed.size()), f.dirty, f.try_next, f.press_at, {}};
    f.watch.save(head.watch, f.cues);
    size_t n = sizeof head;
    memcpy(out, &head, n);
    for (const auto &[t, bytes] : changed) {
        const SnapTrack track{t, static_cast<uint32_t>(bytes.size())};
        memcpy(out + n, &track, sizeof track), n += sizeof track;
        memcpy(out + n, bytes.data(), bytes.size()), n += bytes.size();
    }
    return n;
}
bool rr_floppy_snap_fits(const RrAmigaSession *s, const uint8_t *in, size_t size) {
    const RrFloppy &f = *s->floppy;
    SnapDisk head;
    if (size < sizeof head) return false;
    memcpy(&head, in, sizeof head);
    if (head.at >= f.disks.size() || head.tracks > RR_DISK_TRACKS || head.try_next >= 2 * f.disks.size()) return false;
    size_t n = sizeof head;
    for (uint32_t k = 0; k < head.tracks; k++) {
        SnapTrack track;
        if (size - n < sizeof track) return false;
        memcpy(&track, in + n, sizeof track), n += sizeof track;
        if (track.track >= RR_DISK_TRACKS || track.size != f.disks[head.at].original[track.track].size() || track.size > size - n) return false;
        n += track.size;
    }
    return n == size;
}
void rr_floppy_snap_load(RrAmigaSession *s, const uint8_t *in) {
    RrFloppy &f = *s->floppy;
    SnapDisk head;
    memcpy(&head, in, sizeof head), in += sizeof head;
    Tracks changed;
    for (uint32_t k = 0; k < head.tracks; k++) {
        SnapTrack track;
        memcpy(&track, in, sizeof track), in += sizeof track;
        changed[track.track].assign(in, in + track.size), in += track.size;
    }
    f.at = head.at, f.wait = 0, f.dirty = head.dirty, f.try_next = static_cast<size_t>(head.try_next), f.press_at = head.press_at;
    put_together(f, f.disks[f.at], changed);
    if (!f.watch.load(head.watch, s->frame, f.cues)) f.watch.restart(s->frame, 0);
    rr_loading_moved(&f.loading);
}

// ---- RR's session interface ------------------------------------------------------------------------------------------------------------
extern "C" void rr_amiga_finish(RrAmigaSession *s) {
    if (!s->floppy) return;
    const auto &disks = s->floppy->disks;
    const auto waits = [s, &disks] { return s->saves && std::any_of(disks.begin(), disks.end(), [](const RrFloppy::Side &disk) { return disk.slot.unsaved; }); };
    unsigned tries = RR_SAVE_TRIES;
    do keep_disk(s, true);
    while (waits() && rr_save_again(&tries));
    if (waits()) fprintf(stderr, "What the game wrote on a disk could not be saved: another program holds its file.\n");
}
extern "C" unsigned rr_amiga_saves_late(const RrAmigaSession *s) { return s->floppy ? s->floppy->late : 0; }
extern "C" int rr_amiga_insert_disk(RrAmigaSession *s, unsigned index) {
    if (!s->floppy || index >= s->floppy->disks.size() || s->floppy->wait) return -1;
    if (index == s->floppy->at) return 0;
    begin_swap(s, index);
    s->floppy->watch.restart(s->frame, QUIET);
    return 0;
}
extern "C" unsigned rr_amiga_disk_index(const RrAmigaSession *s) { return s->floppy ? static_cast<unsigned>(s->floppy->at) : 0; }
extern "C" int rr_amiga_disk_changing(const RrAmigaSession *s) { return s->floppy && s->floppy->wait; }
extern "C" unsigned rr_amiga_disk_count(const RrAmigaSession *s) { return s->floppy ? static_cast<unsigned>(s->floppy->disks.size()) : 0; }
extern "C" void rr_amiga_set_alive(RrAmigaSession *s, void (*alive)(void)) {
    if (s->floppy) s->floppy->alive = alive;
}
extern "C" int rr_amiga_loading(const RrAmigaSession *s) { return s->floppy ? s->floppy->loading.now : 0; }
extern "C" unsigned long long rr_amiga_loading_frames(const RrAmigaSession *s) { return s->floppy ? s->floppy->loading.count : 0; }
extern "C" unsigned rr_amiga_disk_auto_refused(const RrAmigaSession *s, int cued) { return s->floppy ? s->floppy->refused[cued != 0] : 0; }
extern "C" unsigned rr_amiga_disk_auto_change(const RrAmigaSession *s, unsigned n, uint64_t *frame, unsigned *index, int *press) {
    if (!s->floppy) return 0;
    const auto &changes = s->floppy->changes;
    if (n < changes.size()) *frame = changes[n].frame, *index = changes[n].disk, *press = changes[n].press;
    return static_cast<unsigned>(changes.size());
}
extern "C" int rr_amiga_drive_cylinder(const RrAmigaSession *s) {
    const Drive drive(s);
    return s->floppy && !s->floppy->wait && drive.motor() ? drive.cylinder() : -1;
}
extern "C" int rr_amiga_disk(const RrAmigaSession *s, unsigned *changed, uint64_t *sum) {
    if (!s->floppy) return 0;
    *changed = 0, *sum = digest(nullptr, 0);
    for (size_t n = 0; n < s->floppy->disks.size(); n++) {
        const Tracks tracks = changed_tracks(s, n);
        *changed += static_cast<unsigned>(tracks.size());
        const auto &original = s->floppy->disks[n].original;
        for (size_t t = 0; t < original.size(); t++) {
            const auto written = tracks.find(static_cast<uint32_t>(t));
            const auto &now = written == tracks.end() ? original[t] : written->second;
            *sum = digest(now.data(), now.size(), *sum);
        }
    }
    return 1;
}
