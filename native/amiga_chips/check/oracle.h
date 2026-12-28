// vAmiga's Agnus driven from outside, one colour clock at a time, with no CPU (MIT, ours).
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
#include <vector>
namespace vamiga {
struct RrBlitChecks {
    Emulator emu;
    Amiga *amiga;
    Agnus *agnus;
    std::unique_ptr<Snapshot> zero;
    // `code`: what the 68000 runs from the ROM, for the check of the whole machine; the others never run it.
    std::vector<u8> rom;
    // The ECS machine (Agnus 8375, Denise 8373, 2 MiB of chip RAM) in place of the A500's; its 60 Hz picture.
    bool ecs = false, ntsc = false;
    void start(const std::vector<u8> &code = {0x60, 0xfe}, int slow = 0) {
        Agnus::rrBplBatching = false;
        Denise::rrQuiet = false;
        DiskController::rrLazyOn = false;
        Agnus::rrSprSkip = false;
        emu.initialize();
        emu.set(ConfigScheme::A500_ECS_1MB);
        emu.set(Opt::AMIGA_VIDEO_FORMAT, (i64)(ntsc ? TV::NTSC : TV::PAL));
        emu.set(Opt::MEM_CHIP_RAM, ecs ? 2048 : 1024);
        if (ecs) {
            emu.set(Opt::AGNUS_REVISION, (i64)AgnusRevision::ECS_2MB);
            emu.set(Opt::DENISE_REVISION, (i64)DeniseRev::ECS);
            emu.set(Opt::DENISE_SHRES_BLEND, 0);
            emu.set(Opt::MON_PALETTE, (i64)Palette::RGB);
        }
        emu.set(Opt::MEM_SLOW_RAM, slow);
        emu.set(Opt::LA_CONNECT, 0);
        emu.set(Opt::MEM_RAM_INIT_PATTERN, (i64)RamInitPattern::ALL_ZEROES);
        amiga = &emu.rrMain();
        agnus = &amiga->agnus;
        rom.assign(256 * 1024, 0); // an authored ROM
        const u8 head[] = {0x11, 0x11, 0x4e, 0xf9, 0x00, 0xfc, 0x00, 0x08};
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
