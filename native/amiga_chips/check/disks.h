// The same disk, of random bytes, in the drive of both machines (MIT, ours): for the programs that use it. After oracle.h and programs.h.
#pragma once
#include "../src/amiga.h"
#include "FloppyDisk.h"
#include "ADFFile.h"

#include <memory>

static std::unique_ptr<RrDisk> disk;

// The first track that is not the same any more, or -1.
static int other_track(Oracle &o) {
    for (int n = 0; n < 160; n++) {
        const auto track = o.amiga->df0.disk->byteView(n);
        if (track.size() != disk->length[n] || memcmp(&track[0], disk->track[n], disk->length[n])) return n;
    }
    return -1;
}

// Both at the same clock, for the bytes of the disk to pass at the same time. Returns what `other_track` does.
static int put_disk(Oracle &o, RrMachine *machine, RrMemory &held) {
    std::vector<u8> bytes(901120);
    Rnd r{0x4489};
    for (u8 &byte : bytes) byte = (u8)r();
    const retro::vault::ADFFile image(bytes.data(), (isize)bytes.size());
    disk = std::make_unique<RrDisk>();
    rr_disk_from_adf(disk.get(), bytes.data(), bytes.size());
    held.disk = disk.get();
    auto &ours = *reinterpret_cast<rr_chips::Machine *>(machine);
    ours.agnus.now = (uint64_t)o.agnus->clock / 8;
    for (int n = 0; n < 4; n++) ours.paula.pot[n] = (uint8_t)(o.amiga->mem.peekCustom16(n < 2 ? 0xdff012 : 0xdff014) >> 8 * (n & 1));
    o.amiga->df0.insertDisk(std::make_unique<FloppyDisk>(image), 0);
    rr_machine_insert_disk(machine, &held, 1, 0);
    return other_track(o);
}
