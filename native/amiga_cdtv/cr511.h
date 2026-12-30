/* The CDTV's drive, a Matsushita CR-511-B: commands of up to seven bytes on an eight-bit port, answers one byte at a time, sectors of data
 * at one speed, the play of the tracks of sound.
 *
 * Its commands, its answers and its status bits are rewritten from MAME's cr511b.cpp (Dirk Best, BSD-3-Clause: licenses/mame-cdtv.md), and
 * checked against what the CDTV's own cdtv.device asks for. A stop is not MAME's: it is told twice (cr511.cpp, play). Its times are not known: an answer takes four lines, the head the time of a
 * CD32's (cd_board.h, travel). Original Retro-Recomp code, MIT, that notice apart. */
#ifndef RR_CDTV_CR511_H
#define RR_CDTV_CR511_H
#include "../amiga_cd32/cd32_sound.h"
#include "../amiga_cd32/cd_board.h"

#include <array>

namespace rr_cdtv {

using rr_cd32::Disc;
using rr_cd32::NEVER;

class Cr511 {
public:
    Cr511(int64_t clock_hz, int64_t line_clocks) : sound(clock_hz), second(clock_hz), line(line_clocks) {}

    void reset(int64_t now);
    void mount(Disc *disc, int64_t now);
    Disc *mounted() const { return disc; }
    void advance(int64_t now);                          /* once per line */

    /* The two lines the console drives, true while pulled low: the drive answers at all, and it is spoken to (else its data is read). */
    void select(bool enable, bool command);
    uint8_t read(int64_t now);
    void write(uint8_t value, int64_t now);

    /* Its own lines. `status_changed` and `answer_ready` are true while pulled low. */
    bool status_changed() const { return told; }
    bool answer_ready() const { return answering; }
    bool data_ready() const { return data_at < data_size; }
    bool giving() const { return enabled && !commanding && data_ready(); }      /* the next byte read is the disc's, not an answer's */
    bool frame() { const bool one = ticked; ticked = false; return one; }    /* a sector went by since the last call (the subcode's sync) */

    void volume(int level) { loudness = level; }        /* the converter's attenuator, 0 to CdSound::FULL: the console's, not the drive's */
    bool heard() const { return (status & PLAYING) && !paused && sounding && loudness; }

    rr_cd32::CdSound sound;
    rr_cd32::Board::Trace trace = nullptr;
    void *trace_self = nullptr;

private:
    friend class CdtvBoard;
    static constexpr uint8_t MEDIA = 0x40, MOTOR = 0x20, FAILED = 0x10, DONE = 0x08, PLAYING = 0x04, READY = 0x01;
    static constexpr int LAST_TRACK = 0xAA;
    void execute(int64_t now);
    void change(uint8_t next, int64_t now);
    void answer_with(int length, int64_t now);
    void play(int32_t from, int32_t to, int64_t now);
    void stop_play();
    void contents(int64_t now);
    void place(int64_t now);
    void sector_due(int64_t now);
    void sound_due(int64_t now);
    int32_t start_of(int track) const;                  /* track 1 is the first; past the last one: the lead-out */
    int last_track() const { return (int)disc->tracks().size(); }
    uint8_t kind_of(int track) const { return disc->tracks()[(size_t)(track - 1)].audio ? 0x10 : 0x14; }
    int64_t after(int32_t from, int64_t now) const;

    int64_t second, line;
    Disc *disc = nullptr;
    std::array<uint8_t, 7> command{};
    std::array<uint8_t, 16> answer{};
    std::array<uint8_t, Disc::RAW> data{}, music{};
    int64_t answer_at = NEVER, tick_at = NEVER, sector_at = NEVER, sound_at = NEVER, still_at = NEVER;    /* when the next of each is due */
    int32_t sector = 0, left = 0, last_sector = 0, sound_sector = 0, sound_end = 0;
    int received = 0, answer_length = 0, answer_index = 0, data_at = 0, data_size = 0, sector_size = 2048, loudness = 0;
    uint8_t status = READY, error = 0, play_state = 0x15;       /* 0x11 playing, 0x12 paused, 0x13 ended, 0x15 nothing */
    bool enabled = false, commanding = false, told = false, answering = false, ticked = false, paused = false, sounding = false, turning = false;   /* turning: a command wants the motor on after the stop under way */
};

}
#endif
