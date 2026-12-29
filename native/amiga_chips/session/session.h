// A game session on our machine (MIT, ours): what session.cpp and floppy.cpp share.
#pragma once
#include "floppy.h"
#include "game_cpu.h"
extern "C" {
#include "rr_resload.h"
}
#include "amiga_image_fits.h"
#include "amiga_match_saves.h"
#include "amiga_session.h"
#include "wide_digest.h"

#include <filesystem>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

// The last two fields of an interlaced screen: which frames they were, and which of the two fields (1: the long one; -1: none held).
struct RrFields { uint64_t held_frame = 0, prior_frame = 0; int32_t held = -1, prior = -1; };

struct RrAmigaSession {
    std::vector<uint64_t> machine_bytes; // aligned for the machine
    std::vector<uint64_t> image_bytes;   // the same room for the one of an image, looked at before it is loaded
    RrMachine *machine = nullptr;
    RrMemory memory{};
    std::vector<uint8_t> chip, slow, fast, rom;
    std::vector<uint16_t> raster;
    std::vector<uint32_t> wide; // the Amiga 1200's, in place of `raster`
    bool a1200 = false;
    uint32_t model = 0;
    size_t line = 0; // pixels of a line of `raster` or `wide`
    int lines = RR_AMIGA_PICTURE_LINES_PAL;
    std::unique_ptr<RrGameCpu> cpu;
    std::map<std::string, std::vector<uint8_t>> files; // lower-case name -> bytes
    std::map<std::string, std::string> display;        // lower-case name -> the name as the install spells it
    std::vector<std::pair<std::string, uint32_t>> listing;
    std::filesystem::path save_dir;
    rr_amiga_savefile::Known known;          // what the save folder holds, as this run knows it
    rr_amiga_savefile::MatchSaves match;     // a multiplayer match (`session`): what the game saves stays here, in the snapshot, and the folder is left alone
    bool session = false;
    bool saves = false, folder_gone = false; // the saves' drive did not answer at the start: every name is held
    std::set<std::string> held_files;       // saves another program held at the start, never written over in this run
    unsigned held_refused = 0;              // the times the player is to be told of them
    RrResloadHost host{};
    RrResload rl{};
    uint32_t resload_table = 0;
    uint64_t frame = 0;
    long calls = 0;
    std::string error, log;
    int opened[4] = {}; // the box around the last frame's display windows, in the picture
    int view[4] = {}; // the box around the display windows opened so far: left, top, right, bottom, in the picture; all 0: none
    bool quit = false, no_keyboard = false;
    unsigned joy = 0, joy2 = 0;
    int mouse_left = 0, mouse_right = 0, port1_mode = 0, port1_joystick = 0;
    bool cd32_pad = false;      // CD32 pads in the ports in place of the joysticks
    uint8_t keys[128] = {};
    std::vector<int16_t> samples, pcm; // the machine's room, and the last frame's sound
    std::vector<uint32_t> picture;
    int rows = RR_AMIGA_PICTURE_LINES_PAL;
    std::vector<uint32_t> field, held, prior;
    RrFields fields;
    bool native = false, observing = false, effects = true;
    std::set<std::pair<uint32_t, std::string>> observed, kick_observed; // the Kickstart's instructions apart
    uint64_t interpreted = 0, kick_interpreted = 0;
    std::vector<uint8_t> kick;              // the player's Kickstart
    uint32_t kick_base = 0, kick_size = 0;  // where it is: a floppy game's is `rom`, an install's a copy in ExpMem, once loaded; 0: none
    std::unique_ptr<RrFloppy> floppy;        // a game on its own disks; NULL: a WHDLoad install
    void (*recorder)(uint32_t, const uint8_t *, unsigned) = nullptr;
};

// A path as the player gives it, in UTF-8.
inline std::filesystem::path upath(const std::string &s) { return std::filesystem::path(std::u8string(s.begin(), s.end())); }
