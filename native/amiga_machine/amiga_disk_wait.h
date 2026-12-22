/* A floppy game that waits for another of its disks (docs/AMIGA.md, 2d): what df0 does tells it, with nothing known about the game.
 * Original Retro-Recomp code, MIT.
 *
 * A game that asks for a disk mostly polls: it reads the same few tracks again and again until they are the right disk's. No screen says
 * so in a way a machine can read, but a game that loads always goes on to a track it had not just read. Some games do not poll: they wait
 * for the fire button with the drive off. The conversion finds how such a request looks (`Cue`): the loop the CPU runs, or the picture.
 * AmigaDOS itself says which disk it wants, by its name: `asked` finds it in RAM while the machine idles. A game that runs on the system may
 * also ask in its own words, with nothing to read there: once a loading is over and the machine idles on a still picture, each other disk is
 * tried once (`calm`), and not again before the next loading.
 * A wait seen here is only a suspicion: the session proves it before it touches the drive (disk_trial in amiga_session.cpp). */
#ifndef RR_AMIGA_DISK_WAIT_H
#define RR_AMIGA_DISK_WAIT_H

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace rr_amiga_diskwait {

enum Wait { NONE = 0, POLL = 1, CUED = 2, ASKED = 3, CALM = 4 };

/* A request the conversion saw: the address of the loop (or the digest of the picture), the disk it was for, whether fire answers it. */
struct Cue { bool picture; uint64_t value; unsigned disk; bool press; unsigned hits; };

/* Where `ram` holds a volume's name as AmigaDOS keeps it while it looks for that disk (its « Please insert volume » requester, or the path
 * it is cutting for a game that shows its own request): the name alone, ended by a zero, after the words « volume » of the requester or
 * after a return address of the Kickstart, at the start of a buffer on the stack. A name kept anywhere else (a window's title, the list of
 * the disks it knows) asks nothing. The digest of those addresses, 48 bits; 0: nowhere. `name` in lower case. */
inline int64_t asked(const uint8_t *ram, size_t size, const std::string &name) {
    const auto low = [](uint8_t c) { return c >= 'A' && c <= 'Z' ? (uint8_t)(c + 32) : c; };
    const size_t length = name.size();
    uint64_t found = 0;
    if (!length) return 0;
    for (size_t at = 8; at + length < size; at++) {
        const uint8_t *here = (const uint8_t *)memchr(ram + at + length, 0, size - at - length);       // a zero, and the name before it
        if (!here) break;
        at = (size_t)(here - ram) - length;
        size_t same = 0;
        while (same < length && low(ram[at + same]) == (uint8_t)name[same]) same++;
        if (same < length || (memcmp(ram + at - 7, "volume", 7) && (ram[at - 4] || ram[at - 3] < 0xF8 || at % 2))) continue;
        found = (found ^ at) * 1099511628211ull + 1;
    }
    return found ? (int64_t)(found >> 16 | 1) : 0;
}

struct Watch {
    static constexpr unsigned TRACKS = 4;                   // a poll reads no more than these
    static constexpr uint64_t LONG = 250, SHORT = 100;      // frames on them: with one new reading of a track, with REPEATS
    static constexpr unsigned REPEATS = 4;
    static constexpr unsigned HELD = 50, MOST = 45, BLINK = 20;     // of 50 frames, those that end in a loop, or show a picture that may blink
    static constexpr uint64_t PAUSE = 150, LONGEST = 15000; // after a refused trial; doubled once every disk was tried

    int tracks[TRACKS] = {};
    unsigned known = 0, repeats = 0;
    bool reading = false;
    int track = -1;
    uint64_t since = 0, quiet_until = 0, pause = PAUSE;
    static constexpr unsigned IDLE = 100, LOOK = 50;        // frames of an idle machine before its RAM is read for a request, and between two
    static constexpr unsigned DISKS = 10, TWICE = 2;        // trials of a name found at the same places: it may be there for nothing
    unsigned idle = 0;                                      // frames in a row the CPU ended in the Kickstart with the drive off
    int64_t places[DISKS] = {};                             // of each disk: where its name was (`asked`), and the trials that changed nothing
    unsigned vain[DISKS] = {};
    static constexpr unsigned STILL = 50;                   // frames of the same picture
    bool loaded = false;                                    // a loading ended, and not every other disk was tried since
    unsigned still = 0, turn = 0;
    int64_t shown = 0;
    unsigned held = 0;                                      // frames counted for the cues
    unsigned tried = 0;                                     // trials of this wait

    void restart(uint64_t frame, uint64_t quiet) { *this = Watch(); since = frame; quiet_until = frame + quiet; }

    void refused(uint64_t frame, unsigned all) {
        quiet_until = frame + pause;
        if (++tried >= all && pause < LONGEST) pause *= 2;
        held = 0;
    }

    /* Whether the machine has idled long enough, on this frame, for `asked`. */
    bool look(uint64_t frame, bool idles) {
        idle = idles ? idle + 1 : 0;
        if (idle < IDLE) return false;
        idle -= LOOK;
        return frame >= quiet_until;
    }

    /* Whether the disk `n`, whose name is at these places, is worth a trial. */
    bool worth(size_t n, int64_t at) {
        if (places[n] != at) { places[n] = at; vain[n] = 0; }
        return at && vain[n] < TWICE;
    }
    void unasked(uint64_t frame, size_t n) { quiet_until = frame + PAUSE; vain[n]++; }

    /* Whether, on this frame that shows `picture`, the next of the other disks is worth its one trial after a loading. */
    bool calm(uint64_t frame, uint64_t picture) {
        const int64_t now = (int64_t)(picture >> 16);
        still = now == shown ? still + (still < STILL) : 0;
        shown = now;
        return loaded && still >= STILL && idle >= IDLE - LOOK && frame >= quiet_until;
    }
    void unmoved(uint64_t frame, unsigned others) { quiet_until = frame + LOOK; if (++turn >= others) loaded = false; }

    /* One frame that ran: whether df0 is being read, on which track, whether its motor runs, the CPU's address and the picture's digest. */
    Wait note(uint64_t frame, bool reads, int at, bool motor, uint32_t pc, uint64_t picture, std::vector<Cue> &cues, unsigned &cue) {
        if (reads) { loaded = true; turn = 0; }
        if (reads && (!reading || at != track)) {
            bool again = false;
            for (unsigned n = 0; n < known; n++) again = again || tracks[n] == at;
            if (again) repeats++;
            else {
                if (known == TRACKS) known = 0;
                tracks[known++] = at;
                repeats = 0; since = frame; pause = PAUSE; tried = 0;
            }
            track = at;
        }
        const bool polled = reading && !reads && repeats;       // a reading of a track it knows has just ended: a game that reads nothing asks nothing
        reading = reads;
        int seen = -1;
        if (!held++) for (auto &c : cues) c.hits = 0;
        for (auto &c : cues) c.hits += c.picture ? c.value == picture : !motor && c.value == pc;       // a loop waits with the drive off
        if (held == HELD) {
            for (unsigned n = 0; n < cues.size() && seen < 0; n++) if (cues[n].hits >= (cues[n].picture ? BLINK : MOST)) seen = (int)n;
            held = 0;
        }
        if (frame < quiet_until) return NONE;
        if (seen >= 0) { cue = (unsigned)seen; return CUED; }
        if (!polled) return NONE;
        return frame - since >= (repeats >= REPEATS ? SHORT : LONG) ? POLL : NONE;
    }

    /* The watch in a quick state: a game loaded while it waits goes on as if it had not been saved. */
    static constexpr unsigned FIELDS = 14, CUES = 8, NAMES = 2 * DISKS, REST = 4, ALL = FIELDS + CUES + NAMES + REST;
    void save(int64_t out[ALL], const std::vector<Cue> &cues) const {
        const int64_t all[FIELDS] = {tracks[0], tracks[1], tracks[2], tracks[3], known, repeats, reading, track, (int64_t)since,
                                     (int64_t)quiet_until, (int64_t)pause, held, tried, idle};
        for (unsigned n = 0; n < FIELDS; n++) out[n] = all[n];
        for (unsigned n = 0; n < CUES; n++) out[FIELDS + n] = n < cues.size() ? cues[n].hits : 0;
        for (unsigned n = 0; n < DISKS; n++) { out[FIELDS + CUES + 2 * n] = places[n]; out[FIELDS + CUES + 2 * n + 1] = vain[n]; }
        const int64_t rest[REST] = {loaded, still, turn, shown};
        for (unsigned n = 0; n < REST; n++) out[ALL - REST + n] = rest[n];
    }
    bool load(const int64_t in[ALL], uint64_t frame, std::vector<Cue> &cues) {
        for (unsigned n = 0; n < ALL; n++) if (in[n] < (n == 7 ? -1 : 0) || in[n] > (int64_t)1 << 48) return false;
        for (unsigned n = 0; n < TRACKS; n++) if (in[n] > 200) return false;
        if (in[4] > TRACKS || in[5] > (int64_t)1 << 30 || in[6] > 1 || in[7] > 200 || (uint64_t)in[8] > frame || (uint64_t)in[9] > frame + 2 * LONGEST ||
            !in[10] || (uint64_t)in[10] > 2 * LONGEST || in[11] >= HELD || in[12] > (int64_t)1 << 30 || in[13] >= IDLE) return false;
        for (unsigned n = 0; n < DISKS; n++) if (in[FIELDS + CUES + 2 * n + 1] > TWICE) return false;
        if (in[ALL - 4] > 1 || in[ALL - 3] > STILL || in[ALL - 2] > DISKS) return false;
        for (unsigned n = 0; n < TRACKS; n++) tracks[n] = (int)in[n];
        known = (unsigned)in[4]; repeats = (unsigned)in[5]; reading = in[6] != 0; track = (int)in[7]; since = (uint64_t)in[8];
        quiet_until = (uint64_t)in[9]; pause = (uint64_t)in[10]; held = (unsigned)in[11]; tried = (unsigned)in[12]; idle = (unsigned)in[13];
        for (unsigned n = 0; n < CUES && n < cues.size(); n++) cues[n].hits = (unsigned)in[FIELDS + n];
        for (unsigned n = 0; n < DISKS; n++) { places[n] = in[FIELDS + CUES + 2 * n]; vain[n] = (unsigned)in[FIELDS + CUES + 2 * n + 1]; }
        loaded = in[ALL - 4] != 0; still = (unsigned)in[ALL - 3]; turn = (unsigned)in[ALL - 2]; shown = in[ALL - 1];
        return true;
    }
};

/* Whether a game is loading and shows nothing meanwhile: the drive reads, or did a moment ago, and the picture stands still. The host may then
 * run the frames as fast as it can (« fast loading », never a change to the machine). A game that plays on while it reads moves its picture.
 * A sound is not cut for a short reading: the picture must have been still for longer. */
struct Loading {
    static constexpr uint64_t LATELY = 50, START = 500;     // frames since the last reading; those a machine takes at most to its first one
    static constexpr unsigned STILL = 5, SOUNDING = 50;     // frames of the same picture: in silence, and with a sound
    uint64_t picture = 0, read_at = 0, count = 0;
    unsigned still = 0, silent = SOUNDING;
    bool now = false;

    /* Whether the picture of this frame matters: it is only looked at while the drive is at work. */
    bool busy(uint64_t frame, bool reads) {
        if (reads) read_at = frame;
        const bool works = read_at ? frame >= read_at && frame - read_at <= LATELY : frame < START;
        if (!works) { still = 0; now = false; }
        return works;
    }
    void note(uint64_t shown, bool sounds) {
        still = shown == picture ? still + (still < SOUNDING) : 0;
        picture = shown;
        silent = sounds ? 0 : silent + (silent < SOUNDING);
        now = still >= (silent < SOUNDING ? SOUNDING : STILL);
        count += now;
    }
    void moved() { still = 0; now = false; read_at = 0; }   // a quick state or a rewind: another moment of the game
};

}

#endif
