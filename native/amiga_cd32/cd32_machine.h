/* Commodore's CD machines as sold: vAmiga's chips, the player's Kickstart and extended ROM, and the console's own board (cd_board.h) plugged
 * into the Core's port (retrorecomp/amiga_cd32_vamiga.py). The Amiga CD32 is a 68EC020, AGA and 2 MiB of chip RAM with Akiko (akiko.h); the
 * CDTV a 68000, the older chips and 1 MiB of chip RAM with the board of native/amiga_cdtv. No floppy drive, no hard disk, no clock. Original
 * Retro-Recomp code, MIT; the Core it links is MPL-2.0.
 *
 * It is their own beginning, kept apart from native/amiga_machine/amiga_session.cpp while that one learns to start from a
 * Kickstart (the floppy games): the two share the pad's bits and the sound's rate (amiga_session.h) and are meant to become one session. */
#ifndef RR_CD32_MACHINE_H
#define RR_CD32_MACHINE_H
#include "cd_board.h"
#include "cd32_code.h"
#include "../amiga_machine/amiga_session.h"

#include "cd32_view.h"

#include <memory>
#include <string>
#include <vector>

namespace rr_cd32 {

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
    /* The pads, RR_AMIGA_JOY_* bits: the first player's is in port 2; the second's takes port 1 the first time it is used. */
    void pad(unsigned bits, unsigned second = 0);
    /* The mouse of port 1 (relative motion; buttons: 1 left, 2 right), which takes the port back from a second pad when it is used. */
    void mouse(int dx, int dy, unsigned buttons);
    /* What port 1 holds (RR_AMIGA_PORT1_*): the device used last (0), or the mouse (1) or the second pad (2) whatever is used: the player's choice,
     * in no state. `port1_device`: what it holds now, 0 the mouse, 1 the pad. */
    void port1(int mode);
    int port1_device() const;
    /* A key of the keyboard, by its raw code (0 to 127), pressed or let go. A CDTV's remote control types too: the digits, Enter and Escape
     * of the keypad, and 0x6C to 0x6F for play, stop, forward and back. */
    void key(unsigned code, bool down);
    /* The last picture, 0xAARRGGBB, PICTURE_WIDTH by picture_lines(). While the screen is interlaced, as the
     * console's own is, the picture holds twice the lines: this frame's field between the lines of the one before. */
    const std::vector<uint32_t> &picture() const;
    int picture_lines() const;
    /* The part of it a player is shown, in pixels and lines of the screen (cd32_view.h); no state holds it. */
    const Rect &shown() const;
    /* The sound of the last frame: interleaved stereo at RR_AMIGA_AUDIO_RATE. */
    const std::vector<int16_t> &sound() const;
    uint32_t pc() const;

    /* The code it runs: native or interpreted, observed and counted (cd32_code.h). */
    Code &code();
    void write_memory(const std::string &path) const;   /* the chip RAM, for the generator: the start, the size, the bytes */
    /* The last frame as numbers: the processor's registers with the clock and the memory of the saves; the chip RAM; the picture; its sound. */
    struct Hashes { uint64_t cpu, ram, image, sound; };
    Hashes hashes() const;

    /* The whole machine between two frames, as bytes of this build (a quick state): `save` gives the bytes written, 0 when they do not
     * fit; `load` false: refused, and the machine is to be started again (its parts were checked by the file's own checksum before). */
    size_t state_bound() const;
    size_t save(uint8_t *out, size_t capacity) const;
    bool load(const uint8_t *in, size_t size);
    /* The power off and on again: the disc stays in the drive and the saves in their memory. */
    void restart();
    Board &board();

private:
    struct Parts;
    std::unique_ptr<Parts> parts;
};

}
#endif
