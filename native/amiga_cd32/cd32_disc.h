/* The disc of a CD32 game, read from the converter's disc pack (native/disc_pack.h) and given to the drive (cd_board.h) as the raw sectors
 * its head sees. Original Retro-Recomp code, MIT. */
#ifndef RR_CD32_DISC_H
#define RR_CD32_DISC_H
#include "cd_board.h"
#include "../disc_pack.h"

#include <memory>

namespace rr_cd32 {

class PackDisc final : public Disc {
public:
    /* The pack at the end of the file at `path`, or of the running program when null. Throws std::runtime_error with the reason. */
    explicit PackDisc(const char *path, int disc = 0);
    const std::vector<Track> &tracks() const override { return list; }
    int32_t sectors() const override { return end; }
    bool read(int32_t sector, uint8_t *raw) override;

private:
    struct Close { void operator()(RrDiscPack *pack) const { rr_disc_pack_close(pack); } };
    std::unique_ptr<RrDiscPack, Close> pack;
    std::vector<Track> list;
    int disc;
    int32_t end = 0;
};

}
#endif
