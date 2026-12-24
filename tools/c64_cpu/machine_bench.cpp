// The whole machine on generated code against the same machine on Peddle, with the authored programs of tools/c64_core/bus_test.py in the place of the ROMs: every
// frame of every run (picture, sound, RAM, the drive's RAM, the registers, and every byte of the saved state) and what the counters say. No ROM, no game.
//   machine_bench KERNAL.bin DOS0.bin DOS1.bin            0 when everything is the same, 1 with a line "FAILED ..." for each case that is not
#include "c64_session.cpp"

#include <fstream>
#include <iterator>

namespace {

constexpr int FRAMES = 240, STATE_EVERY = 1;
std::vector<u8> kernal, dos[2];
int failures = 0;

struct Setup { const char *name; bool ntsc = false, cable = false, second = false; int program = 0; };

std::unique_ptr<RrC64Session> machine(const Setup &setup, bool native)
{
    auto s = std::make_unique<RrC64Session>();
    auto &c64 = s->c64;
    auto &emulator = s->emulator;
    emulator.initialize();
    emulator.set(setup.ntsc ? ConfigScheme::NTSC : ConfigScheme::PAL);
    emulator.set(Opt::AUD_ASR, false);
    emulator.set(Opt::DRV_CONNECT, false, { DRIVE9 });
    emulator.set(Opt::DRV_AUTO_CONFIG, false, { DRIVE8 });
    emulator.set(Opt::DRV_AUTO_CONFIG, false, { DRIVE9 });
    // The authored programs, where the ROMs would be. The characters and BASIC's place hold a pattern: nothing runs there.
    for (int i = 0; i < 0x2000; i++) c64.mem.rom[0xA000 + i] = u8(i * 7 + 1);
    for (int i = 0; i < 0x1000; i++) c64.mem.rom[0xD000 + i] = u8(i * 5 + 3);
    memcpy(c64.mem.rom + 0xE000, kernal.data(), 0x2000);
    for (auto *drive : { &c64.drive8, &c64.drive9 }) {
        memcpy(drive->mem.rom, dos[setup.program].data(), 0x4000);
        memcpy(drive->mem.rom + 0x4000, dos[setup.program].data(), 0x4000);
        drive->mem.updateBankMap();
    }
    emulator.set(Opt::DRV_CONNECT, true, { DRIVE8 });
    if (setup.second) emulator.set(Opt::DRV_CONNECT, true, { DRIVE9 });
    if (setup.cable) emulator.set(Opt::DRV_PARCABLE, i64(ParCableType::STANDARD), { DRIVE8 });
    s->pristine[RR_C64_SAVE_DISK] = std::make_unique<FloppyDisk>(FSFormat::CBM, PETName<16>("SAVES"));
    emulator.rrPowerOn();
    c64.setHeadless(false);
    c64.rrNative = c64.rrNativeDrive = native;
    c64.rrDispatch();
    s->emptySound();
    s->capture();
    return s;
}

bool step(RrC64Session &s, int number)
{
    if (number == 5) s.insert(RR_C64_SAVE_DISK);
    return rr_c64_frame(&s) == 0;
}

bool same(const RrC64FrameInfo &a, const RrC64FrameInfo &b)
{
    return a.video == b.video && a.pcm == b.pcm && a.ram == b.ram && a.drive == b.drive && a.pc == b.pc && a.a == b.a && a.x == b.x && a.y == b.y && a.sp == b.sp && a.p == b.p;
}

/* The whole machine as bytes. Between two instructions Peddle leaves the 6510's latches as the last one had them and the generated code does not use them: dead
   values, put to nothing on both sides (the frames that follow prove them dead). Those of the drive are compared: it may stand in the middle of an instruction. */
std::vector<u8> state(RrC64Session &s)
{
    auto &r = s.c64.cpu.reg;
    r.adl = r.adh = r.idl = r.d = 0;
    r.ovl = 0;
    return s.save();
}

void fail(const char *setup, const std::string &what) { printf("FAILED %s: %s\n", setup, what.c_str()); failures++; }

u64 drivesOwn(const Drive &d) { return d.rrNativeObserved + d.rrNativeSwept; }
u64 driveCounted(const Drive &d) { return d.rrRomNative + d.rrRomUnlisted + drivesOwn(d) + d.rrNativeReused + d.rrRamUnlisted + d.rrNativeEntries + d.rrInstructions; }
u64 mainCounted(const C64 &m)
{
    return m.rrNativeObserved + m.rrNativeSwept + m.rrNativeReused + m.rrFastGame + m.rrRomNative + m.rrRomInterpreted + m.rrNativeEntries + m.rrInstructions;
}

/* One run on each side, frame by frame; `table` (when given) is loaded in the generated one. The reference stays for the caller. */
std::unique_ptr<RrC64Session> compare(const Setup &setup, const std::vector<u8> *table, std::unique_ptr<RrC64Session> *reference = nullptr, std::vector<u8> *taught = nullptr)
{
    auto peddle = machine(setup, false), native = machine(setup, true);
    if (taught) rr_c64_shapes_teach(peddle.get(), 1);
    if (table && !rr_c64_shapes_load(native.get(), table->data(), table->size())) fail(setup.name, "the table is refused");
    for (int number = 0; number < FRAMES; number++) {
        if (!step(*peddle, number) || !step(*native, number)) { fail(setup.name, "the machine stopped at frame " + std::to_string(number)); break; }
        RrC64FrameInfo a, b;
        peddle->hashes(a); native->hashes(b);
        if (!same(a, b)) { fail(setup.name, "another frame " + std::to_string(number)); break; }
        if (number % STATE_EVERY == 0 && state(*peddle) != state(*native)) { fail(setup.name, "another state after frame " + std::to_string(number)); break; }
    }
    auto &d = native->c64.drive8, &p = peddle->c64.drive8;
    if (driveCounted(d) != p.rrInstructions) fail(setup.name, "the drive's counters hold " + std::to_string(driveCounted(d)) + ", Peddle ran " + std::to_string(p.rrInstructions));
    if (mainCounted(native->c64) != peddle->c64.rrInstructions)
        fail(setup.name, "the 6510's counters hold " + std::to_string(mainCounted(native->c64)) + ", Peddle ran " + std::to_string(peddle->c64.rrInstructions));
    if (rr_c64_jams(native.get()) != rr_c64_jams(peddle.get()) || rr_c64_drive_jams(native.get()) != rr_c64_drive_jams(peddle.get())) fail(setup.name, "another number of JAMs");
    if (taught) { u8 *data; size_t size = rr_c64_shapes_save(peddle.get(), &data); taught->assign(data, data + size); free(data); }
    if (reference) *reference = std::move(peddle);
    return native;
}

std::vector<u8> file(const char *name)
{
    std::ifstream in(name, std::ios::binary);
    return { std::istreambuf_iterator<char>(in), { } };
}

}

int main(int argc, char **argv)
{
    if (argc < 4 || (kernal = file(argv[1])).size() != 0x2000 || (dos[0] = file(argv[2])).size() != 0x4000 || (dos[1] = file(argv[3])).size() != 0x4000) {
        printf("machine_bench KERNAL.bin DOS0.bin DOS1.bin\n");
        return 2;
    }
    std::vector<u8> table;
    std::unique_ptr<RrC64Session> peddle;

    // No table: the generated code runs, and none of it counts as native.
    auto native = compare({ "PAL" }, nullptr, &peddle, &table);
    auto &d = native->c64.drive8;
    if (drivesOwn(d) || d.rrRomNative || d.rrNativeReused || !d.rrRamUnlisted || !d.rrRomUnlisted) fail("PAL", "without a table something counts as native");
    if (!d.rrInstructions || !d.rrNativeEntries || !native->c64.rrNativeEntries || !rr_c64_jams(native.get()) || !rr_c64_drive_jams(native.get()) || !d.isRotating())
        fail("PAL", "the programs do not reach what they are there for");
    const u64 ran = driveCounted(d);

    // A machine that failed in the middle of a frame may have cycles its drive has not run: a state loaded there must not get them.
    auto state = peddle->save();
    auto loaded = machine({ "load" }, true);
    for (int number = 0; number < 9; number++) step(*loaded, number);
    loaded->c64.rrDriveTime = 977;
    if (!loaded->load(state.data(), state.size())) fail("load", "the state of the other side is refused");
    for (int number = 0; number < 30; number++) {
        RrC64FrameInfo a, b;
        rr_c64_frame(peddle.get()); rr_c64_frame(loaded.get());
        peddle->hashes(a); loaded->hashes(b);
        if (!same(a, b)) { fail("load", "another frame " + std::to_string(number) + " after a load"); break; }
    }

    // Its own table: all of it known, the ROM and the RAM apart. The table of the other program: nothing of the RAM is what it saw.
    native = compare({ "taught" }, &table);
    auto &t = native->c64.drive8;
    if (!drivesOwn(t) || !t.rrRomNative || t.rrRamUnlisted || t.rrRomUnlisted || t.rrNativeReused) fail("taught", "the table does not know the run that taught it");
    Setup moving { "other program" };
    moving.program = 1;
    native = compare(moving, &table);
    auto &o = native->c64.drive8;
    if (drivesOwn(o) || !o.rrNativeReused || !o.rrRamUnlisted) fail("other program", "code the table did not see counts as native (" + std::to_string(drivesOwn(o)) + ")");

    compare({ "NTSC", true }, nullptr);
    // What the two machines share is more than the bus here: the drive must be back on Peddle, and say so.
    for (Setup setup : { Setup { "second drive", false, false, true }, Setup { "parallel cable", false, true } }) {
        native = compare(setup, nullptr);
        auto &back = native->c64.drive8;
        if (driveCounted(back) != back.rrInstructions) fail(setup.name, "the drive runs on generated code");
    }
    if (!failures)
        printf("6 runs of %d frames, the same as on Peddle, states included; a state loaded over pending cycles goes on the same; %llu instructions of the drive in the first run, each in one counter\n",
               FRAMES, (unsigned long long)ran);
    return failures ? 1 : 0;
}
