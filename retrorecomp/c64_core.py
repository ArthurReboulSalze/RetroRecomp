"""VirtualC64's core at its pin, reduced to our own explicit file list and adapted: the machine of the Commodore 64's games (MIT module).

The core (Dirk W. Hoffmann) is taken under the MPL-2.0, its CPU Peddle is MIT, reSID is GPL-2.0-or-later, so an exported Commodore 64 game
is distributed under the GPL. `native/c64_machine/core/core_files.txt` names every file that is copied; nothing else leaves the checkout.
Each edit below must find its pinned text exactly once, so another revision fails loudly. An edit of an MPL-2.0 file stays MPL-2.0.
`check_stage` refuses a staged tree that holds a file, or the text, of what must never be compiled in: the MEGA65 Open ROMs (LGPL-3), xdms,
zip and miniz, json, httplib, the Amiga, Atari ST and PC disk types, the shell and the network servers. The tree is read from the
checkout's git objects, so the state of its working files does not matter.
"""
from __future__ import annotations

import hashlib
import io
import os
import subprocess
import tarfile
from pathlib import Path

from . import c64_cpu_forms, c64_drive_forms, c64_shapes
from .paths import ASSETS, ROOT

REPOSITORY = 'https://github.com/dirkwhoffmann/virtualc64.git'
REVISION = '0e724e1ccf7610ad4bf363d2ea9549f3e9671b02'     # 25 November 2026
FOLDER = ASSETS / 'native/c64_machine/core'
FILE_LIST = FOLDER / 'core_files.txt'
STUBS = FOLDER / 'stubs'

HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
OURS = '// Retro-Recomp modification (under this file\'s own licence): '
TAKEN_OUT = OURS + 'lines taken out here.\n'            # what stands where an edit only removes (an empty text below)

# (file, pinned text, what replaces it)
EDITS = [
    # A host drives the machine frame by frame, without the emulator thread; no second machine for run-ahead.
    ('vcconfig.h', 'RUN_AHEAD_FRAMES   = 7;', 'RUN_AHEAD_FRAMES   = 0;   ' + OURS + 'was 7.'),
    ('Infrastructure/Emulator.h', '    friend class API;\n    friend class VirtualC64;\n',
     '    friend class API;\n    friend class VirtualC64;\n\npublic:\n\n'
     '    ' + OURS + 'a host without the emulator thread.\n'
     '    C64 &rrMain() { return main; }\n'
     '    void rrPowerOn() { state = ExecState::PAUSED; main.powerOn(); }\n'
     '    void rrFrame(bool headless) { main.computeFrame(headless); }\n'),
    # No Open ROMs (LGPL-3).
    ('Components/C64.cpp', '#include "OpenRoms.h"\n', ''),
    ('Components/C64.h', '    void installOpenRoms();\n', ''),
    ('Components/C64.h', '    void installOpenRom(RomType type);\n', ''),
    # No workspaces, no SVM (json.h): snapshots to a file or to memory stay.
    ('Components/C64.cpp', '#include "Script.h"\n', ''),
    ('Components/C64.cpp', '#include "SVMFile.h"\n', ''),
    ('Components/C64.h', '#include "RshServer.h"\n', ''),
    ('VirtualC64Types.h', '#include "RemoteServers/RemoteManagerTypes.h"\n#include "RemoteServers/RemoteServerTypes.h"\n'
     '#include "RetroShell/RetroShellTypes.h"\n', ''),
    # The file types kept: snapshots, CRT, T64, P00, PRG, G64, TAP and ROMs (a D64 is read by rvlib's own class).
    ('Media/AnyFile.cpp', '#include "VirtualC64.h"\n', ''),
    ('Media/AnyFile.cpp', '#include "Media/Script.h"\n', ''),
    ('Media/AnyFile.cpp', '#include "Workspace.h"\n', ''),
    ('Media/AnyFile.cpp', '    if (Workspace::isCompatible(path))  return FileType::WORKSPACE;\n', ''),
    ('Media/AnyFile.cpp', '    if (Script::isCompatible(path))     return FileType::SCRIPT;\n', ''),
    ('Media/AnyFile.cpp', '        case FileType::WORKSPACE:  return new Workspace(path);\n', ''),
    ('Media/AnyFile.cpp', '        case FileType::SCRIPT:     return new Script(path);\n', ''),
    ('Media/AnyFile.cpp', '        case FileType::SCRIPT:     return new Script(buf, len);\n', ''),
    ('Peripherals/Drive/Codecs.h', '#include "IMGFile.h"\n#include "STFile.h"\n#include "DMSFile.h"\n#include "EXEFile.h"\n', ''),
    ('Peripherals/Drive/FloppyDisk.cpp', '#include "ADFFile.h"\n', ''),
    ('rvlib/Roms/RomManager.cpp', '    registerAmigaRoms();\n', ''),
    ('rvlib/Devices/DeviceDescriptors.cpp', '#include "FileSystems/Amiga/FSTypes.h"\n', ''),
    ('Infrastructure/Option.cpp', '        case Opt::SRV_TRANSPORT:              return enumParser.template operator()<TransportProtocolEnum,TransportProtocol>();\n', ''),
    # reSID: its constructor leaves members unset, so the sound (and a saved state) depended on what the memory held before; and its own
    # State leaves out what a game can read back (osc3, the pipelines), the filter and the sampler. Zeroed memory and the whole object.
    ('Components/SID/resid/sid.h', '#include "pot.h"\n\nnamespace reSID\n',
     '#include "pot.h"\n' + OURS + 'for the whole object below.\n#include <cstdlib>\n#include <cstring>\n#include <new>\n\nnamespace reSID\n'),
    ('Components/SID/resid/sid.h', 'class SID\n{\npublic:\n  SID();\n  ~SID();\n',
     'class SID\n{\npublic:\n  SID();\n  ~SID();\n\n'
     '  // Retro-Recomp modification (GPL-2.0-or-later, like this file): the object starts from zeroed memory, and its whole content\n'
     '  // can be saved. The pointers stay those of the living object; the sample ring of SAMPLE_RESAMPLE is not in it.\n'
     '  static void* operator new(size_t size) { void* p = calloc(1, size); if (!p) throw std::bad_alloc(); return p; }\n'
     '  static void operator delete(void* p) { free(p); }\n'
     '  void rr_save(unsigned char* to) const\n  {\n'
     '    SID* copy = reinterpret_cast<SID*>(to);\n'
     '    memcpy(to, this, sizeof(SID));\n'
     '    for (int i = 0; i < 3; i++) {\n'
     '      copy->voice[i].wave.sync_source = 0; copy->voice[i].wave.sync_dest = 0; copy->voice[i].wave.wave = 0;\n    }\n'
     '    copy->sample = 0; copy->fir = 0;\n  }\n'
     '  void rr_load(const unsigned char* from)\n  {\n'
     '    const WaveformGenerator* source[3]; WaveformGenerator* dest[3]; short* kept_sample = sample; short* kept_fir = fir;\n'
     '    for (int i = 0; i < 3; i++) { source[i] = voice[i].wave.sync_source; dest[i] = voice[i].wave.sync_dest; }\n'
     '    memcpy(static_cast<void*>(this), from, sizeof(SID));\n'
     '    for (int i = 0; i < 3; i++) {\n'
     '      WaveformGenerator& w = voice[i].wave;\n'
     '      w.sync_source = source[i]; w.sync_dest = dest[i]; w.wave = WaveformGenerator::model_wave[w.sid_model][w.waveform & 0x7];\n    }\n'
     '    sample = kept_sample; fir = kept_fir;\n  }\n'),
    ('Components/SID/ReSID.h', '    reSID::SID::State st = { };\n',
     '    reSID::SID::State st = { };\n\n    ' + OURS + 'the whole reSID object.\n    alignas(16) u8 rrWhole[sizeof(reSID::SID)] = { };\n'),
    ('Components/SID/ReSID.h', '        << st.envelope_pipeline\n', '        << st.envelope_pipeline\n        ' + OURS + 'the whole reSID object.\n        << rrWhole\n'),
    ('Components/SID/ReSID.cpp', '    sid->write_state(st);\n', '    sid->write_state(st);\n    ' + OURS + 'the whole reSID object.\n    sid->rr_load(rrWhole);\n'),
    ('Components/SID/ReSID.cpp', '    st = sid->read_state();\n    serialize(worker);\n',
     '    st = sid->read_state();\n    ' + OURS + 'the whole reSID object.\n    sid->rr_save(rrWhole);\n    serialize(worker);\n'),
    # The samples the SID made since the end of the picture: in no snapshot of the core, so the session carries them itself.
    ('Components/SID/SID.h', '    // The audio stream\n    SampleStream stream;\n',
     'public:\n\n    ' + OURS + 'read by the session that saves the machine between two frames.\n'
     '    // The audio stream\n    SampleStream stream;\n\nprivate:\n'),
    # No PNG writer (miniz).
    ('Ports/VideoPort.cpp', '#include "utl/gfx/Images.h"\n', ''),
    ('Ports/VideoPort.cpp',
     '    auto format = static_cast<utl::TexelFormat>(host.getConfig().texFormat);\n\n'
     '    return utl::encodePNG(texture.pixels.ptr + y1 * stride + x1, x2 - x1, y2 - y1, stride, 1, format);\n',
     '    ' + OURS + 'no PNG writer in this build.\n    throw utl::Error(0, "No PNG writer in this build");\n'),
    # Only the C64's own image type.
    ('rvlib/Images/AnyImage.cpp', '#include "Images/SVM/SVMFile.h"\n', ''),
    ('rvlib/Images/AnyImage.cpp', '    if (auto info = SVMFile::about(url)) return info;\n', ''),
    ('rvlib/Images/AnyImage.cpp', '    if (SVMFile::about(path).has_value()) return std::make_unique<SVMFile>(path);\n', ''),
    *[('rvlib/Images/DiskImage.cpp', f'#include "Images/{kind}/{kind}File.h"\n', '')
      for kind in ('ADF', 'EADF', 'HDF', 'IMG', 'ST', 'DMS', 'EXE')],
    ('rvlib/Images/DiskImage.cpp', '    if (auto info = HardDiskImage::about(path)) return info;\n', ''),
    ('rvlib/Images/DiskImage.cpp', '    if (auto img = HardDiskImage::tryMake(path))   return img;\n', ''),
    *[('rvlib/Images/FloppyDiskImage.cpp', f'#include "Images/{kind}/{kind}File.h"\n', '')
      for kind in ('ADF', 'DMS', 'EADF', 'EXE', 'IMG', 'ST')],
    *[('rvlib/Images/FloppyDiskImage.cpp', f'    if (auto info = {kind}File::about(url)){pad}return info;\n', '')
      for kind, pad in (('ADF', '  '), ('EADF', ' '), ('IMG', '  '), ('ST', '   '), ('DMS', '  '), ('EXE', '  '))],
    *[('rvlib/Images/FloppyDiskImage.cpp',
       f'    if ({kind}File::about(path).has_value()){pad}return make_unique<{kind}File>(path);\n', '')
      for kind, pad in (('ADF', '  '), ('EADF', ' '), ('IMG', '  '), ('ST', '   '), ('DMS', '  '), ('EXE', '  '))],
    # Stage 1b: the inverted loop. The original loop (computeFrame, execute, executeCycle) is not touched (ORIGINAL_LOOP below); these
    # are copies of executeCycle's steps that the CPU side calls, and a hook that ends every frame, the same for both loops.
    ('Components/C64.h', '    void processFlags();\n',
     '    void processFlags();\n\npublic:\n\n'
     '    ' + OURS + 'stage 1b, the inverted loop.\n'
     '    // The host\'s end-of-frame hook: the last statement of endFrame, in both loops.\n'
     '    void (*rrHook)(void *) = nullptr;\n'
     '    void *rrHookData = nullptr;\n'
     '    // What the inverted loop runs after the CPU, chosen by rrDispatch (from the hook, after a load, after a throw).\n'
     '    bool rrDrive8 = false, rrDrive9 = false, rrExpansion = false;\n'
     '    void rrDispatch();\n'
     '    // executeCycle cut in three, same steps, same order: clock, events, VIC | the CPU | drives, expansion port | flags, raster.\n'
     '    void rrBefore();\n'
     '    void rrDrives();\n'
     '    void rrRest();\n'
     '    // Runs until frame reaches target, then on to the next instruction boundary.\n'
     '    void rrRunFrame(u64 target);\n'
     '    // The instructions (and interrupt entries) rrRunFrame ran on Peddle. The host\'s counter, not the machine\'s: in no snapshot.\n'
     '    u64 rrInstructions = 0;\n'
     '    // Stage 1d, the native 6510: instructions run by the generated code (rr_native/RRNative.inc) instead of Peddle. Off until the host turns it on.\n'
     '    bool rrNative = false;\n'
     '    u64 rrNativeInstructions = 0;\n'
     '    u64 rrFrameTarget = 0;     // the frame rrRunFrame runs to, for the fetch that waits for RDY (it ends the frame there, as the loop does)\n'
     '    bool rrNativeInstruction();\n'
     '    // The disk drive\'s own 6502 on generated code (rr_native/RRDrive.inc) instead of Peddle. Off until the host turns it on; rrDispatch says whether it can run\n'
     '    // (drive 8 alone, no parallel cable: the serial bus is all the two machines share).\n'
     '    bool rrNativeDrive = false, rrDriveOn = false;\n'
     '    // The drive\'s time is kept until somebody looks: rrDriveTime cycles of the C64 that it has not run yet. Everything the two sides share goes through the\n'
     '    // serial bus, so the drive catches up before the C64 reads or changes its port of the bus (CIA 2, port A), before a bus event, a disk change, the end of\n'
     '    // the frame and the end of rrRunFrame. A line the drive changed in the last of those cycles is due now, in the event being served, or at the next cycle.\n'
     '    enum class RRDue { now, event, later };\n'
     '    u64 rrDriveTime = 0;\n'
     '    void rrDriveRun(RRDue due);\n'
     '    void rrDriveSync(RRDue due = RRDue::now) { if (rrDriveTime) rrDriveRun(due); }\n'
     '    // The table of shapes (retrorecomp/c64_shapes.py): taught by a run (rrTeach) or loaded; the counters of what the generated code ran, by what the table says.\n'
     '    std::unique_ptr<rrshapes::Table> rrShapes;\n'
     '    bool rrTeach = false;\n'
     '    // The interrupt entries of the generated code; then what stayed on Peddle while it runs: interrupt entries and instructions taken with a flag or a break\n'
     '    // point pending, and the opcodes it does not write.\n'
     '    u64 rrNativeEntries = 0;\n'
     '    u64 rrEntries = 0, rrFlagged = 0, rrPeddleOps[256] = { };\n'
     '    u64 rrNativeObserved = 0, rrNativeSwept = 0, rrNativeReused = 0, rrRomNative = 0, rrRomInterpreted = 0, rrFastGame = 0;\n'
     '    void rrShapesAttach();\n'
     '    bool rrShapesLoad(const u8 *data, size_t size);\n'
     '    std::vector<u8> rrShapesSave();\n\n'
     'private:\n'),
    ('Components/C64.h', '#include "Memory.h"\n', '#include "Memory.h"\n' + OURS + 'the table of shapes.\n#include "rr_native/RRShapes.h"\n'),
    # The memory marks the pages of the table that are written (the generated code's writes and Peddle's alike come through these three).
    ('Components/Memory/Memory.h', '    // Indicates if watchpoints should be checked\n    bool checkWatchpoints = false;\n',
     '    // Indicates if watchpoints should be checked\n    bool checkWatchpoints = false;\n\n'
     '    ' + OURS + 'stage 1d, the table of shapes: where its marks are (set by the host), not part of any snapshot.\n'
     '    u8 *rrOpAt = nullptr;\n    u8 *rrDirty = nullptr;\n'),
    ('Components/Memory/Memory.cpp', 'Memory::poke(u16 addr, u8 value, MemType target)\n{\n    if (trace.enabled) trace.record(addr, true);\n',
     'Memory::poke(u16 addr, u8 value, MemType target)\n{\n    ' + OURS + 'a write marks its page of the table of shapes.\n    if (rrOpAt && rrOpAt[addr]) rrDirty[addr >> 8] = 1;\n    if (trace.enabled) trace.record(addr, true);\n'),
    ('Components/Memory/Memory.cpp', 'Memory::pokeZP(u8 addr, u8 value)\n{\n    if (trace.enabled) trace.record(addr, true);\n',
     'Memory::pokeZP(u8 addr, u8 value)\n{\n    ' + OURS + 'a write marks its page of the table of shapes.\n    if (rrOpAt && rrOpAt[addr]) rrDirty[0] = 1;\n    if (trace.enabled) trace.record(addr, true);\n'),
    ('Components/Memory/Memory.cpp', 'Memory::pokeStack(u8 sp, u8 value)\n{\n    if (trace.enabled) trace.record(0x100 + sp, true);\n',
     'Memory::pokeStack(u8 sp, u8 value)\n{\n    ' + OURS + 'a write marks its page of the table of shapes.\n    if (rrOpAt && rrOpAt[0x100 + sp]) rrDirty[1] = 1;\n    if (trace.enabled) trace.record(0x100 + sp, true);\n'),
    # Where the drive catches up when it runs on generated code (rrDriveSync does nothing otherwise).
    ('Components/C64.cpp', '        if (isDue<SLOT_SER>(cycle)) {\n', '        if (isDue<SLOT_SER>(cycle)) {\n            ' + OURS + 'the drive runs up to this cycle.\n            rrDriveSync(RRDue::event);\n'),
    ('Components/C64.cpp', '            if (isDue<SLOT_DC8>(cycle)) {\n', '            if (isDue<SLOT_DC8>(cycle)) {\n                ' + OURS + 'the drive runs up to this cycle.\n                rrDriveSync();\n'),
    ('Components/C64.cpp', '    sidBridge.endFrame();\n    iec.execute();\n', '    sidBridge.endFrame();\n    ' + OURS + 'the drive runs up to this cycle.\n    rrDriveSync(RRDue::later);\n    iec.execute();\n'),
    ('Components/CIA/CIA.cpp', 'CIA2::updatePA()\n{\n', 'CIA2::updatePA()\n{\n    ' + OURS + 'the drive runs up to this cycle before the port is read.\n    c64.rrDriveSync();\n'),
    ('Components/CIA/CIA.cpp', 'CIA2::pokePRA(u8 value)\n{\n', 'CIA2::pokePRA(u8 value)\n{\n    ' + OURS + 'the drive runs up to this cycle on the lines as they were.\n    c64.rrDriveSync();\n'),
    ('Components/CIA/CIA.cpp', 'CIA2::pokeDDRA(u8 value)\n{\n', 'CIA2::pokeDDRA(u8 value)\n{\n    ' + OURS + 'the drive runs up to this cycle on the lines as they were.\n    c64.rrDriveSync();\n'),
    ('Components/C64.cpp', '    drive8.vsyncHandler();\n    drive9.vsyncHandler();\n}\n',
     '    drive8.vsyncHandler();\n    drive9.vsyncHandler();\n\n'
     '    ' + OURS + 'the host\'s end-of-frame hook (stage 1b).\n'
     '    if (rrHook) rrHook(rrHookData);\n}\n'),
    ('Components/C64.cpp', 'void\nC64::processFlags()\n{\n',
     OURS + 'stage 1b, the inverted loop. Copies of executeCycle\'s steps,\n'
     '// in its order; the original loop above is left as it is and stays selectable.\n\n'
     'void\nC64::rrDispatch()\n{\n'
     '    rrDrive8 = drive8.isPoweredOn() && drive8.mem.hasRom();\n'
     '    rrDrive9 = drive9.isPoweredOn() && drive9.mem.hasRom();\n'
     '    rrExpansion = expansionport.needsAccurateEmulation();\n'
     '    rrDriveOn = rrNativeDrive && rrDrive8 && !drive9.connectedAndOn() && !drive8.hasParCable();\n}\n\n'
     'void\nC64::rrDriveRun(RRDue due)\n{\n'
     '    u64 cycles = rrDriveTime;\n'
     '    rrDriveTime = 0;\n'
     '    if (!drive8.rrRun(cycles, durationOfOneCycle)) return;\n'
     '    if (due == RRDue::now) iec.update(); else if (due == RRDue::later) iec.setNeedsUpdate();\n}\n\n'
     'alwaysinline void\nC64::rrBefore()\n{\n'
     '    Cycle cycle = ++cpu.clock;\n'
     '    if (nextTrigger <= cycle) processEvents(cycle);\n'
     '    (vic.*vic.vicfunc[rasterCycle])();\n}\n\n'
     'alwaysinline void\nC64::rrDrives()\n{\n'
     '    if (rrDriveOn) { rrDriveTime += drive8.needsEmulation; }\n'
     '    else if (rrDrive8) { if (drive8.needsEmulation) drive8.execute(durationOfOneCycle); }\n'
     '    if (rrDrive9) { if (drive9.needsEmulation) drive9.execute(durationOfOneCycle); }\n'
     '    if (rrExpansion) { expansionport.execute(); }\n}\n\n'
     'alwaysinline void\nC64::rrRest()\n{\n'
     '    if (flags) {\n'
     '        try { processFlags(); }\n'
     '        catch (StateChangeException &) {\n'
     '            // What the original loop\'s catch does: finish the raster step of this cycle\n'
     '            if (++rasterCycle > vic.getCyclesPerLine()) endScanline();\n'
     '            throw;\n'
     '        }\n'
     '    }\n'
     '    if (++rasterCycle > vic.getCyclesPerLine()) endScanline();\n}\n\n'
     '#include "rr_native/RRNative.inc"\n\n'
     'void\nC64::rrRunFrame(u64 target)\n{\n'
     '    rrFrameTarget = target;\n'
     '    while (frame < target || !cpu.inFetchPhase()) {\n'
     '        if (rrTeach && cpu.inFetchPhase() && !cpu.doIrq && !cpu.doNmi) { RRMem view{mem}; rrShapes->record(cpu.reg.pc, mem.spypeek(cpu.reg.pc), view); }\n'
     '        if (rrNative && cpu.inFetchPhase() && rrNativeInstruction()) continue;\n'
     '        rrBefore();\n'
     '        bool rrFetch = cpu.inFetchPhase();\n'
     '        bool rrEntry = rrFetch && (cpu.doIrq || cpu.doNmi);\n'
     '        cpu.execute<CPURevision::MOS_6510>();\n'
     '        if (rrFetch && !cpu.inFetchPhase()) { rrInstructions++; if (rrEntry) rrEntries++; else if (rrNative) rrFlagged++; }\n'
     '        rrDrives();\n'
     '        rrRest();\n'
     '    }\n'
     '    rrDriveSync(RRDue::later);\n}\n\n'
     'void\nC64::processFlags()\n{\n'),
    # The instructions of the drive's 6502, counted the same way.
    ('Peripherals/Drive/Drive.h', '    std::unique_ptr<FloppyDisk> diskToInsert;\n',
     '    std::unique_ptr<FloppyDisk> diskToInsert;\n\n'
     '    ' + OURS + 'the instructions this drive\'s 6502 ran. The host\'s counter: in no snapshot.\n'
     '    u64 rrInstructions = 0;\n\n'
     '    ' + OURS + 'this drive\'s 6502 on generated code (rr_native/RRDrive.inc). rrRun gives the drive so many cycles of the C64 (of `slice`\n'
     '    // each) at once; it stops where a line of the serial bus that the drive changed is due (rrBusChanged), and says whether one is due at its very end.\n'
     '    bool rrRun(u64 slices, u64 slice);\n'
     '    void rrBusChanged();\n'
     '    bool rrRunning = false;\n'
     '    // The drive\'s own table of shapes (retrorecomp/c64_shapes.py), taught and loaded with the 6510\'s, and what the generated code ran by what it says.\n'
     '    std::unique_ptr<rrshapes::Table> rrShapes;\n'
     '    bool rrTeach = false;\n'
     '    u64 rrRomNative = 0, rrRomUnlisted = 0, rrNativeObserved = 0, rrNativeSwept = 0, rrNativeReused = 0, rrRamUnlisted = 0, rrNativeEntries = 0;\n'
     '    void rrShapesAttach();\n'
     '    void rrShapesDrop();\n'
     '    void rrRecord(u16 pc, u8 op);\n'
     '    std::vector<u8> rrShapesSave();\n\n'
     'private:\n\n'
     '    i64 rrStart = 0, rrSlice = 0, rrLimit = 0, rrEdge = 0;         // of the run under way: nothing of it lives between two runs\n'
     '    bool rrUpdate = false, rrAtEdge = false;\n\n'
     'public:\n\n'
     '    ' + OURS + 'a state that carries the disk apart (as a delta against the image it started from): the snapshot, its size and its checksum leave the\n'
     '    // inserted disk out, and a load puts a blank one there for the host to fill. Set by the host around one save, one size or one load.\n'
     '    bool rrLean = false;\n'),
    ('Peripherals/Drive/Drive.h', '#include "DriveMemory.h"\n', '#include "DriveMemory.h"\n' + OURS + 'the table of shapes.\n#include "rr_native/RRShapes.h"\n'),
    # The drive's memory marks the pages of its table that are written, as the C64's does.
    ('Peripherals/Drive/DriveMemory.h', '    void pokeZP(u8 addr, u8 value) { ram[addr] = value; }\n    void pokeStack(u8 sp, u8 value) { ram[0x100 + sp] = value; }\n',
     '    ' + OURS + 'a write marks its page of the table of shapes.\n'
     '    void pokeZP(u8 addr, u8 value) { rrMark(addr); ram[addr] = value; }\n    void pokeStack(u8 sp, u8 value) { rrMark(u16(0x100 + sp)); ram[0x100 + sp] = value; }\n\n'
     '    ' + OURS + 'the table of shapes: where its marks are, not part of any snapshot.\n'
     '    u8 *rrOpAt = nullptr;\n    u8 *rrDirty = nullptr;\n'
     '    void rrMark(u16 addr) { if (rrOpAt && rrOpAt[addr]) rrDirty[addr >> 8] = 1; }\n'),
    ('Peripherals/Drive/DriveMemory.cpp', '            ram[addr & 0x07FF] = value;\n', '            ' + OURS + 'a write marks its page of the table of shapes.\n            rrMark(addr & 0x07FF);\n            ram[addr & 0x07FF] = value;\n'),
    ('Peripherals/Drive/Drive.cpp', '            cpu.execute<CPURevision::MOS_6502>();\n',
     '            ' + OURS + 'the instructions, counted, and what teaches the table of shapes.\n'
     '            bool rrFetch = cpu.inFetchPhase();\n'
     '            if (rrTeach && rrFetch && !cpu.doIrq && !cpu.doNmi) rrRecord(cpu.reg.pc, mem.spypeek(cpu.reg.pc));\n'
     '            cpu.execute<CPURevision::MOS_6502>();\n'
     '            if (rrFetch && !cpu.inFetchPhase()) rrInstructions++;\n'),
    ('Peripherals/Drive/Drive.cpp', '    // Terminate the disk change procedure\n    terminate();\n}\n\n}\n',
     '    // Terminate the disk change procedure\n    terminate();\n}\n\n' + OURS + 'the drive\'s 6502 on generated code.\n#include "rr_native/RRDrive.inc"\n\n}\n'),
    ('Components/CPU/CPU.h', '    friend class C64;\n\n    Descriptions',
     '    friend class C64;\n\n    ' + OURS + 'the drive runs its 6502 on generated code.\n    friend class Drive;\n\n    Descriptions'),
    # The JAMs run, by either way of running a processor: the exception that follows one says nothing of how many there were.
    ('Components/CPU/CPU.h', '    virtual void cpuDidJam() override;\n',
     '    virtual void cpuDidJam() override;\n\n    ' + OURS + 'the JAM opcodes this processor ran. The host\'s counter: in no snapshot.\n    u64 rrJams = 0;\n'),
    ('Components/CPU/CPU.cpp', 'CPU::cpuDidJam()\n{\n', 'CPU::cpuDidJam()\n{\n    ' + OURS + 'counted.\n    rrJams++;\n'),
    ('Ports/SerialPort.cpp', 'SerialPort::setNeedsUpdate()\n{\n',
     'SerialPort::setNeedsUpdate()\n{\n    ' + OURS + 'while the generated 6502 of the drive runs, it does this update itself, at the cycle it is due.\n'
     '    if (drive8.rrRunning) { drive8.rrBusChanged(); return; }\n'),
    # A snapshot taken while a disk change is under way: the checksum covers the disk waiting to go in, but the snapshot did not carry it, so
    # the load was refused (SNAP_CORRUPTED). It carries it now.
    ('Peripherals/Drive/DriveBase.cpp', '    if (hasDisk()) disk->serialize(worker);\n\n    // Add the ROM size\n',
     '    if (hasDisk() && !rrLean) disk->serialize(worker);\n\n'
     '    ' + OURS + 'the disk waiting to go in.\n'
     '    worker.count += sizeof(bool);\n    if (diskToInsert) diskToInsert->serialize(worker);\n\n    // Add the ROM size\n'),
    ('Peripherals/Drive/DriveBase.cpp', '    if (hasDisk()) disk->serialize(worker);\n    if (diskToInsert) diskToInsert->serialize(worker);\n',
     '    ' + OURS + 'not the disk of a state that carries it apart.\n    if (hasDisk() && !rrLean) disk->serialize(worker);\n    if (diskToInsert) diskToInsert->serialize(worker);\n'),
    ('Peripherals/Drive/DriveBase.cpp', '        disk = std::make_unique<FloppyDisk>(worker);\n',
     '        ' + OURS + 'a blank disk when the state carries it apart.\n        disk = rrLean ? std::make_unique<FloppyDisk>() : std::make_unique<FloppyDisk>(worker);\n'),
    ('Peripherals/Drive/DriveBase.cpp', '        disk = nullptr;\n    }\n\n    // Load the ROM if it is contained in the snapshot\n',
     '        disk = nullptr;\n    }\n\n'
     '    ' + OURS + 'the disk waiting to go in.\n'
     '    bool rrWaiting; worker << rrWaiting;\n'
     '    diskToInsert = rrWaiting ? std::make_unique<FloppyDisk>(worker) : nullptr;\n\n'
     '    // Load the ROM if it is contained in the snapshot\n'),
    ('Peripherals/Drive/DriveBase.cpp', '    if (hasDisk()) disk->serialize(worker);\n\n    // Save the ROM if applicable\n',
     '    if (hasDisk() && !rrLean) disk->serialize(worker);\n\n'
     '    ' + OURS + 'the disk waiting to go in.\n'
     '    worker << bool(diskToInsert);\n    if (diskToInsert) diskToInsert->serialize(worker);\n\n    // Save the ROM if applicable\n'),
]

# The original loop, which must stay byte for byte as pinned (the exact path, rule 13): from computeFrame(bool) to the end of executeCycle.
ORIGINAL_LOOP = ('Components/C64.cpp', 'void \nC64::computeFrame(bool headless)\n',
                 '    if constexpr (execExp) { expansionport.execute(); }\n}\n')


def original_loop(text: str) -> str:
    first, last = ORIGINAL_LOOP[1], ORIGINAL_LOOP[2]
    if text.count(first) != 1 or text.count(last) != 1:
        raise StageError('the original loop is not found exactly once')
    start = text.index(first)
    return text[start:text.index(last, start) + len(last)]

# (file, first pinned text, the pinned text it stops before, what replaces the stretch)
CUTS = [
    ('Infrastructure/Defaults.cpp', '    setFallback(Opt::SRV_ENABLE,                false,                  { (i64)ServerType::RSH });\n',
     '    setFallback(Opt::DBG_DEBUGCART,             0);\n', ''),
    ('Media/AnyFile.cpp', 'AnyFile *\nAnyFile::make(DriveAPI &drive, FileType type)\n', 'void\nAnyFile::init(isize capacity)\n', ''),
    ('Components/C64.cpp', 'void \nC64::installOpenRoms()\n', 'void\nC64::flash(const fs::path &path, isize item)\n', ''),
    ('Components/C64.cpp', 'void\nC64::loadWorkspace(const fs::path &path)\n', 'void\nC64::initWorkspace()\n', ''),
    ('Components/C64.cpp', '        case Cmd::HIBERNATE:\n        {\n', '        case Cmd::HARD_RESET:\n            \n            emulator.hardReset();\n', ''),
]

FORBIDDEN_NAMES = ('OpenRoms.h', 'miniz.h', 'zip.c', 'zip.h', 'ZipArchive.cpp', 'ZipArchive.h', 'ZipError.cpp', 'ZipError.h', 'json.h',
                   'json_fwd.h', 'httplib.h', 'Images.cpp', 'VirtualC64.cpp', 'VirtualC64.h', 'Headless.cpp', 'Headless.h')
FORBIDDEN_FOLDERS = ('xdms', 'ThirdParty', 'RemoteServers', 'RetroShell', 'RshServer', 'ADF', 'ADZ', 'DMS', 'EADF', 'EXE', 'HDF', 'IMG', 'ST',
                     'SVM', 'Amiga')
# The three arrays of OpenRoms.h, and the first line of other things that could be pasted elsewhere.
FORBIDDEN_TEXT = (b'basic_generic', b'kernel_generic', b'chargen_openroms', b'mz_zip_', b'nlohmann', b'namespace httplib',
                  b'PolyForm', b'noncommercial')


class StageError(ValueError):
    pass


def listed() -> list[str]:
    return [line for line in FILE_LIST.read_text(encoding='utf-8').splitlines() if line and not line.startswith('#')]


def replace_once(text: str, old: str, new: str, where: str) -> str:
    if text.count(old) != 1:
        raise StageError(f'{where}: the pinned text is there {text.count(old)} times, not once: {old[:70]!r}')
    return text.replace(old, new)


def adapt(files: dict[str, bytes]) -> dict[str, bytes]:
    """The files with our edits; the others are returned byte for byte."""
    texts = {name: files[name].decode('utf-8') for name in {edit[0] for edit in EDITS} | {cut[0] for cut in CUTS}}
    for name, first, stop, new in CUTS:
        text = texts[name]
        if text.count(first) != 1 or text.count(stop) != 1 or text.index(first) > text.index(stop):
            raise StageError(f'{name}: the stretch to cut is not found once: {first[:60]!r}')
        texts[name] = text[:text.index(first)] + (new or TAKEN_OUT) + text[text.index(stop):]
    for name, old, new in EDITS:
        texts[name] = replace_once(texts[name], old, new or TAKEN_OUT, name)
    pinned = ORIGINAL_LOOP[0]
    if original_loop(texts[pinned]) != original_loop(files[pinned].decode('utf-8')):
        raise StageError('the original loop was changed by an edit')
    return {**files, **{name: text.encode('utf-8') for name, text in texts.items()}}


def read_clone(clone: Path, names: list[str] | None = None) -> dict[str, bytes]:
    """The core's files at the pin, from the clone's objects (no checkout, no network)."""
    names = listed() if names is None else names
    done = subprocess.run(['git', '-c', 'core.autocrlf=false', '-C', str(clone), 'archive', '--format=tar', REVISION, 'VCCore'],
                          capture_output=True, env={**os.environ, 'GIT_NO_LAZY_FETCH': '1'}, creationflags=HIDDEN)
    if done.returncode:
        raise StageError(f'the clone cannot give {REVISION}: {done.stderr.decode(errors="replace").strip()}')
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
        tree = {m.name.removeprefix('VCCore/'): m for m in tar.getmembers() if m.isfile()}
        missing = [name for name in names if name not in tree]
        if missing:
            raise StageError(f'not in the pinned tree: {missing}')
        return {name: tar.extractfile(tree[name]).read() for name in names}


def check_stage(root: Path) -> list[str]:
    """What a staged tree holds and must not; empty when it is clean."""
    found = []
    for path in sorted(root.rglob('*')):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if path.name in FORBIDDEN_NAMES:
            found.append(f'{relative.as_posix()}: forbidden file')
        found += [f'{relative.as_posix()}: forbidden folder {part}' for part in relative.parts[:-1] if part in FORBIDDEN_FOLDERS]
        data = path.read_bytes()
        found += [f'{relative.as_posix()}: holds {text.decode()}' for text in FORBIDDEN_TEXT if text.lower() in data.lower()]
    return found


def stage(clone: Path, out: Path) -> str:
    """Write the adapted core into `out` (only what changed) and return its digest."""
    files = adapt(read_clone(clone))
    files.update({f'rr_stubs/{path.name}': path.read_bytes() for path in sorted(STUBS.iterdir())})
    files['rr_native/RRNative.inc'] = c64_cpu_forms.source().encode('utf-8')
    files['rr_native/RRDrive.inc'] = c64_drive_forms.source().encode('utf-8')
    files['rr_native/RRShapes.h'] = c64_shapes.header_text().encode('utf-8')
    out.mkdir(parents=True, exist_ok=True)
    for path in [p for p in out.rglob('*') if p.is_file() and p.relative_to(out).as_posix() not in files]:
        path.unlink()
    digest = hashlib.sha256()
    for name in sorted(files):
        path = out / name
        if not path.is_file() or path.read_bytes() != files[name]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[name])
        digest.update(name.encode() + b'\0' + hashlib.sha256(files[name]).digest())
    problems = check_stage(out)
    if problems:
        raise StageError('the staged core holds what it must not:\n' + '\n'.join(problems))
    return digest.hexdigest()


def adaptation_digest() -> str:
    """What the staged core depends on: the pin, the file list, the edits, the cuts and our stubs. Nothing of the checkout is read."""
    value = hashlib.sha256(b'c64-core-adaptation-v1\0' + REVISION.encode())
    for name in listed():
        value.update(b'\0' + name.encode())
    for rows in (EDITS, CUTS):
        for row in rows:
            value.update(b'\0\0' + b'\0'.join((part or TAKEN_OUT).encode() for part in row))
    value.update(b'\0\0rr_native\0' + c64_cpu_forms.source().encode('utf-8') + b'\0' + c64_drive_forms.source().encode('utf-8') + b'\0' + c64_shapes.header_text().encode('utf-8'))
    for path in sorted(STUBS.iterdir()):
        value.update(b'\0\0' + path.name.encode() + b'\0' + path.read_bytes().replace(b'\r\n', b'\n'))
    for name in ('CMakeLists.txt', 'folders.cmake'):
        value.update((FOLDER / name).read_bytes().replace(b'\r\n', b'\n'))
    return value.hexdigest()


def source(emit=print) -> Path:
    """A shallow repository of VirtualC64 under `.deps` that holds the pinned revision, fetched when it is not there (about 20 MB). Never
    checked out (some of its file names do not exist on Windows): the files are read from git's objects, so there is nothing to edit."""
    from .core import ConversionError, run
    target = ROOT / '.deps' / 'virtualc64'

    def git(*arguments):
        return run(['git', '-C', target, *arguments])

    if not (target / '.git').exists():
        target.mkdir(parents=True, exist_ok=True)
        git('init', '--quiet')
        git('remote', 'add', 'origin', REPOSITORY)
    try:
        git('cat-file', '-e', REVISION + '^{commit}')
    except ConversionError:
        emit('Commodore 64: fetching VirtualC64 at its pinned revision.')
        try:
            git('fetch', '--depth', '1', 'origin', REVISION)
        except ConversionError as error:
            raise ConversionError(f'VirtualC64: cannot fetch its pinned revision {REVISION[:12]}: check the connection, then run the '
                                  f'conversion again. ({error})') from error
    git('update-ref', '--no-deref', 'HEAD', REVISION)
    return target
