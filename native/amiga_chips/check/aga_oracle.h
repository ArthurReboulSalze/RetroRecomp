// vAmiga's Amiga 1200 driven from outside, one colour clock at a time (MIT, ours).
#pragma once
// vAmiga's headers need this order.
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"
#include "Snapshot.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>
namespace vamiga {
struct RrBlitChecks {
    Emulator emu;
    Amiga *amiga;
    Agnus *agnus;
    std::unique_ptr<Snapshot> zero;
    // `code`: what the 68EC020 runs from the ROM, for the check of the whole machine; the others never run it.
    std::vector<u8> rom;
    bool ntsc = false; // its 60 Hz picture
    void start(const std::vector<u8> &code = {0x60, 0xfe}, int slow = 0) {
        Agnus::rrBplBatching = false;
        Denise::rrQuiet = false;
        DiskController::rrLazyOn = false;
        Agnus::rrSprSkip = false;
        emu.initialize();
        emu.set(ConfigScheme::A1200_2MB);
        emu.set(Opt::AMIGA_VIDEO_FORMAT, (i64)(ntsc ? TV::NTSC : TV::PAL));
        emu.set(Opt::MEM_SLOW_RAM, slow);
        emu.set(Opt::LA_CONNECT, 0);
        emu.set(Opt::MEM_RAM_INIT_PATTERN, (i64)RamInitPattern::ALL_ZEROES);
        amiga = &emu.rrMain();
        agnus = &amiga->agnus;
        rom.assign(512 * 1024, 0); // an authored ROM
        const u8 head[] = {0x11, 0x14, 0x4e, 0xf9, 0x00, 0xf8, 0x00, 0x08};
        memcpy(rom.data(), head, sizeof head);
        memcpy(rom.data() + sizeof head, code.data(), code.size());
        amiga->mem.loadRom(rom.data(), (isize)rom.size());
        amiga->powerOn();
        // As in a game: what is in a port pulls its lines up.
        amiga->controlPort1.setDevice(ControlPortDevice::MOUSE);
        amiga->controlPort2.setDevice(ControlPortDevice::JOYSTICK);
        zero = amiga->takeSnapshot(utl::Compressor::NONE);
    }
    void restart() { amiga->loadSnapshot(*zero); }
    void poke(u32 reg, u16 value) { amiga->mem.pokeCustom16<Accessor::CPU>(0xdff000 + reg, value); }
    u8 *ram() { return amiga->mem.chip; }
    void clock() { agnus->execute(); }
};
} // namespace vamiga
typedef vamiga::RrBlitChecks Oracle;
