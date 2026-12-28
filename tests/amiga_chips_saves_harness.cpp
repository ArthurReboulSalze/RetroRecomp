// A floppy game on RR-Chips and the number of its save folder (tests/test_amiga_chips_saves.py), on the real session (native/amiga_chips/session).
//   saves RUN INSTALL SAVES FRAMES   the mark at the start and at the end, after FRAMES frames
//   saves NEWER INSTALL SAVES        disk1.rrdisk saved again by something else: one byte of what is on the disk is another
#include "amiga_disksave.h"
extern "C" {
#include "amiga_session.h"
}
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace fs = std::filesystem;
using Bytes = std::vector<uint8_t>;

static Bytes read(const fs::path &file) {
    std::ifstream in(file, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), {}};
}
static int fail(const char *what) { return std::fprintf(stderr, "%s\n", what), 1; }

int main(int argc, char **argv) {
    if (argc < 4) return fail("usage");
    const fs::path install = argv[2], saves = argv[3];
    const Bytes kick = read(install / "kick.rom"), one = read(install / "disk1.adf"), two = read(install / "disk2.adf");
    if (!std::strcmp(argv[1], "NEWER")) {
        const uint64_t original = rr_amiga_disksave::digest(one.data(), one.size());
        rr_amiga_disksave::File tracks;
        if (!rr_amiga_disksave::unpack(read(saves / "disk1.rrdisk"), original, tracks) || tracks.empty()) return fail("no saved disk");
        tracks.begin()->second.bytes[100] ^= 1;
        return rr_amiga_savefile::replace_file(saves / "disk1.rrdisk", rr_amiga_disksave::pack(original, tracks)) ? 0 : fail("not written");
    }
    const std::string folder = saves.string();
    RrAmigaGame game{};
    game.save_dir = folder.c_str();
    game.kickstart = kick.data(), game.kickstart_size = static_cast<uint32_t>(kick.size());
    game.disks[0] = {one.data(), static_cast<uint32_t>(one.size())}, game.disks[1] = {two.data(), static_cast<uint32_t>(two.size())};
    game.disk_count = 2;
    char error[256] = "";
    RrAmigaSession *session = rr_amiga_open(&game, error, sizeof error);
    if (!session) return fail(error);
    const auto mark = [session](const char *when) {
        uint64_t number = 0;
        const int known = rr_amiga_saves_mark(session, &number);
        std::printf("%s %d %016llx\n", when, known, static_cast<unsigned long long>(known ? number : 0));
    };
    mark("start");
    for (int frame = std::atoi(argv[4]); frame > 0; frame--)
        if (rr_amiga_frame(session)) return fail(rr_amiga_error(session));
    mark("end");
    rr_amiga_finish(session); // as the player when it closes, after it left the last session with its mark
    return 0;
}
