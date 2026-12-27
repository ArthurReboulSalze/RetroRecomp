/* What Commodore's CD machines put beside an Amiga: the disc in the drive, and the board that reads it. The CD32's is Akiko (akiko.h), the
 * CDTV's a DMAC, a 6525 and a CR-511-B (native/amiga_cdtv). The machine around it (cd32_machine.h) knows only this file. A program links
 * the board of one console, `model`. Original Retro-Recomp code, MIT. */
#ifndef RR_CD_BOARD_H
#define RR_CD_BOARD_H
#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>

namespace rr_cd32 {

class CdSound;
constexpr int64_t NEVER = INT64_MAX;

/* The chip RAM, which the drive's controller reads and writes by itself. */
struct Memory {
    void *self = nullptr;
    uint8_t (*read)(void *self, uint32_t address) = nullptr;
    void (*write)(void *self, uint32_t address, uint8_t value) = nullptr;
};

/* A disc, as the drive sees it. Sectors count from 0, which is 00:02:00. */
class Disc {
public:
    static constexpr int RAW = 2352;
    struct Track { int number; int32_t index0, start; bool audio; };
    virtual ~Disc() = default;
    virtual const std::vector<Track> &tracks() const = 0;       /* at least one, in order */
    virtual int32_t sectors() const = 0;                        /* the lead-out's place */
    /* The RAW bytes of a sector, a data one with its sync and its header; false when it cannot be read. */
    virtual bool read(int32_t sector, uint8_t *raw) = 0;

    /* The last one that begins before it, its pregap included. */
    const Track &track_of(int32_t sector) const {
        const auto &all = tracks();
        size_t at = all.size() - 1;
        while (at && all[at].index0 > sector) at--;
        return all[at];
    }
    bool holds(int32_t sector, bool audio) const { return sector >= 0 && sector < sectors() && track_of(sector).audio == audio; }
};

/* How many sectors go by, at `rate` a second, while the head travels over `distance` of them: CopperScreen's table (licenses/copperscreen.md),
 * from the times of a real CD32's drive. No time of the CDTV's drive was found: it is given the same. */
inline int travel(int distance, int rate) {
    struct Leg { int from, to, ms, to_ms; };
    constexpr Leg LEGS[] = {{100, 500, 67, 240}, {500, 1000, 240, 354}, {1000, 10000, 354, 566}, {10000, 100000, 566, 1010}, {100000, 200000, 1010, 1352}};
    if (distance < 100) return 1;
    int ms = 1352;
    for (const Leg &leg : LEGS)
        if (distance < leg.to) { ms = leg.ms + (int)((int64_t)(distance - leg.from) * (leg.to_ms - leg.ms) / (leg.to - leg.from)); break; }
    return (ms * rate + 500) / 1000;
}

/* `now` is always the machine's time, in clocks of the crystal given to `Model::board`. */
class Board {
public:
    virtual ~Board() = default;
    /* An access of the CPU in the banks the model claims: `size` is 1, 2 or 4 bytes. With `strobe` false a read only looks: it changes nothing. */
    virtual uint32_t read(uint32_t address, int size, int64_t now, bool strobe) = 0;
    virtual void write(uint32_t address, int size, uint32_t value, int64_t now) = 0;
    virtual void line(int64_t now, bool heard) = 0;             /* once per line; heard: the first bit of CIA-A's port */
    virtual bool irq() const = 0;                               /* the level 2 interrupt, held while true */
    virtual void reset(int64_t now) = 0;                        /* the CPU's RESET instruction */
    virtual void insert(Disc *disc, int64_t now) = 0;           /* the caller's to keep; null: the tray is empty */
    virtual bool mounted() const = 0;
    virtual CdSound &sound() = 0;
    virtual bool playing() const = 0;                           /* a track of sound is under the head, and heard */

    /* The memory a battery keeps: `Model::saves_bytes` of it. */
    virtual std::vector<uint8_t> saves() const = 0;
    virtual void load_saves(const uint8_t *bytes) = 0;

    /* The whole state as bytes of this build, for a quick state. What is the host's (the disc, the memory, the trace) is left out of a
     * save and kept by a load; `mounted` says whether the saved drive held the disc. */
    virtual size_t state_size() const = 0;
    virtual void save(uint8_t *out) const = 0;
    virtual void load(const uint8_t *in, bool mounted, Disc *disc) = 0;

    /* For the reference run: every command to the drive and every answer. */
    typedef void (*Trace)(void *self, bool from_drive, const uint8_t *bytes, int count);
    virtual void trace(void *self, Trace each) = 0;
};

struct Model {
    const char *name;
    bool cd32;                                                  /* an Amiga 1200's chips under the console; false: an Amiga 500's */
    size_t rom_bytes;                                           /* of each of its two ROMs */
    uint32_t extended;                                          /* where the second one is */
    size_t saves_bytes;
    std::vector<std::pair<uint32_t, uint32_t>> claims;          /* the addresses that are the board's: first, end; whole banks of 32 KiB */
    std::unique_ptr<Board> (*board)(int64_t clock_hz, int64_t line_clocks, Memory memory);
};
extern const Model model;                                       /* cd32_board.cpp or native/amiga_cdtv/cdtv_board.cpp */

}
#endif
