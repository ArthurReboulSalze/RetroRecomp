/* The discs of a game on PSXRecomp, read where they are: in the game's own file, after its program (retrorecomp/psx_pack.py writes them there, as
 * for the other core). The engine opens an image by its path, with std::ifstream. This header, forced into every C++ file of a game's build, gives
 * that name to a stream of ours: an image of the pack is read out of the game, an EBOOT's blocks inflated as they are read, and every other file as
 * before. Nothing is copied out but the few names and sheets of rr_pack_open. */
#pragma once
#include <filesystem>
#include <fstream>
#include <istream>
#include <memory>

extern "C" {
/* Takes the pack at the end of `program` and writes in `folder` what the engine reads of it as files: each sheet, and an empty file under the
 * name of each image; a file with such a name that the pack does not give is removed. 1: opened. 0: no pack, or a damaged one. -1: the folder
 * cannot be written. Paths in UTF-8. */
int rr_pack_open(const char *program, const char *folder);
}

namespace rr_psxr {
std::unique_ptr<std::streambuf> pack_image(const std::filesystem::path &path);       /* null: not an image of the pack */

class Stream : public std::istream {
    std::unique_ptr<std::filebuf> file = std::make_unique<std::filebuf>();      /* never null: a caller may give it its buffer before it opens */
    std::unique_ptr<std::streambuf> image;
    std::streambuf *used() const { return image ? image.get() : file.get(); }
public:
    Stream() : std::istream(nullptr) { rdbuf(file.get()); }
    template <class Path> explicit Stream(const Path &path, std::ios_base::openmode mode = std::ios_base::in) : Stream() { open(path, mode); }
    Stream(Stream &&other) : std::istream(std::move(other)), file(std::move(other.file)), image(std::move(other.image)) { set_rdbuf(used()); }
    void open(const std::filesystem::path &path, std::ios_base::openmode mode = std::ios_base::in) {
        image = pack_image(path);
        if (image && (mode & std::ios_base::ate)) image->pubseekoff(0, std::ios_base::end, std::ios_base::in);
        const bool opened = image || file->open(path, mode | std::ios_base::in);
        rdbuf(used());                          /* and clears the state */
        if (!opened) setstate(std::ios_base::failbit);
    }
    bool is_open() const { return image || (file && file->is_open()); }
    void close() {
        if (!image && !file->close()) setstate(std::ios_base::failbit);
        image.reset();
        set_rdbuf(file.get());
    }
};
}
namespace std { using rr_psxr_stream = rr_psxr::Stream; }
#define ifstream rr_psxr_stream
