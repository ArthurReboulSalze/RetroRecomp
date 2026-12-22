/* The Amiga CD32 as sold: vAmiga's 68EC020, AGA and 2 MiB of chip RAM, the player's Kickstart and extended ROM, and Akiko (akiko.h)
 * plugged into the Core's port (retrorecomp/amiga_cd32_vamiga.py). No floppy drive, no hard disk, no clock. Original Retro-Recomp code,
 * MIT; the Core it links is MPL-2.0.
 *
 * It is the CD32's own beginning, kept apart from native/amiga_machine/amiga_session.cpp while that one learns to start from a
 * Kickstart (the floppy games): the two share the pad's bits and the sound's rate (amiga_session.h) and are meant to become one session. */
#ifndef RR_CD32_MACHINE_H
#define RR_CD32_MACHINE_H
#include "akiko.h"
#include "cd32_code.h"
#include "../amiga_machine/amiga_session.h"

#include <memory>
#include <string>
#include <vector>

namespace rr_cd32 {

constexpr size_t ROM_BYTES = 0x80000;                   /* each of the two */
/* The picture: hires pixels, 360 lores pixels wide. Wider than the Amiga's (amiga_session.h, 352): the console's own screen opens 358 of
 * them, further left than a game does, and 283 lines in PAL. WinUAE shows the same 358 (compared on 22 December 2026). */
constexpr int PICTURE_WIDTH = 720, PICTURE_LINES_PAL = 284, PICTURE_LINES_NTSC = 236;

class Machine {
public:
    /* One per process (the Core's port is one). Throws std::exception with the reason. The ROM images are copied. */
    Machine(const std::vector<uint8_t> &kickstart, const std::vector<uint8_t> &extended, bool ntsc);
    ~Machine();
    Machine(const Machine &) = delete;
    Machine &operator=(const Machine &) = delete;

    /* The disc in the drive, the caller's to keep; null: the tray is empty. */
    void insert(Disc *disc);
    void frame();
    uint64_t frames() const;
    /* The pad of the first player (port 2), RR_AMIGA_JOY_* bits. */
    void pad(unsigned bits);
    /* The last picture, 0xAARRGGBB, PICTURE_WIDTH by picture_lines(). While the screen is interlaced, as the
     * console's own is, the picture holds twice the lines: this frame's field between the lines of the one before. */
    const std::vector<uint32_t> &picture() const;
    int picture_lines() const;
    /* The sound of the last frame: interleaved stereo at RR_AMIGA_AUDIO_RATE. */
    const std::vector<int16_t> &sound() const;
    uint32_t pc() const;

    /* The code it runs: native or interpreted, observed and counted (cd32_code.h). */
    Code &code();
    void write_memory(const std::string &path) const;   /* the chip RAM, for the generator: the start, the size, the bytes */
    /* The frame in one number: picture, sound, memory, the processor's registers and the memory of the saves. */
    uint64_t digest() const;
    Akiko &akiko();

private:
    struct Parts;
    std::unique_ptr<Parts> parts;
};

}
#endif
