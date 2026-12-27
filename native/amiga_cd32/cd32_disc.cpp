// The disc of a CD32 game (see cd32_disc.h). Original Retro-Recomp code, MIT.
#include "cd32_disc.h"

#include <cstring>
#include <stdexcept>
#include <string>

namespace rr_cd32 {

PackDisc::PackDisc(const char *path, int index) : disc(index) {
    char error[256] = "";
    pack.reset(rr_disc_pack_open(path, error, sizeof error));
    if (!pack) throw std::runtime_error(error);
    if (index < 0 || index >= rr_disc_pack_discs(pack.get())) throw std::runtime_error("the pack does not hold this disc");
    for (int i = 0; i < rr_disc_pack_tracks(pack.get(), disc); i++) {
        const RrDiscTrack &track = *rr_disc_pack_track(pack.get(), disc, i);
        list.push_back({(int)track.number, track.index0, track.start, track.kind == RR_DISC_AUDIO});
    }
    if (list.empty()) throw std::runtime_error("the disc has no track");
    end = rr_disc_pack_leadout(pack.get(), disc);
}

bool PackDisc::read(int32_t sector, uint8_t *raw) {
    const RrDiscTrack *track = nullptr;
    const int size = rr_disc_pack_read(pack.get(), disc, sector, raw, &track);
    if (size < 0) return false;
    if (size == RAW) return true;
    // The dump holds less than the whole sector: what the disc has beside is made again. A pregap it left out is empty.
    if (!size) {
        std::memset(raw, 0, RAW);
        if (track_of(sector).audio) return true;
        rr_disc_pack_mode1(raw, sector);
        return true;
    }
    if (size == 2048) {
        std::memmove(raw + 16, raw, 2048);
        rr_disc_pack_mode1(raw, sector);
        return true;
    }
    uint8_t whole[RAW] = {};                            // 2,336 bytes: a Mode 2 sector without its sync and its header
    rr_disc_pack_mode1(whole, sector);
    whole[15] = 2;
    std::memcpy(whole + 16, raw, 2336);
    std::memcpy(raw, whole, RAW);
    return true;
}

}
