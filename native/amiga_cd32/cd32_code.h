/* What the CD32's processor runs, instruction by instruction and blit by blit: the native code made for a game
 * (retrorecomp/amiga_codegen.py, the Amiga's generator), what is left to the interpreter, and the observation the first is made from.
 * Original Retro-Recomp code, MIT. */
#ifndef RR_CD32_CODE_H
#define RR_CD32_CODE_H
#include <array>
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <utility>

namespace vamiga { class Amiga; }

namespace rr_cd32 {

/* `game`: from the memory; `rom`: from the two ROMs. Swept and translated are parts of the native ones. */
struct Counts { uint64_t game_native = 0, game_interpreted = 0, rom_native = 0, rom_interpreted = 0, swept = 0, translated = 0; };

class Code {
public:
    explicit Code(vamiga::Amiga &machine);              /* one per process, as the machine it belongs to */
    ~Code();
    Code(const Code &) = delete;
    Code &operator=(const Code &) = delete;

    bool native(bool on);                               /* false: this build holds none (RR_CD32_NATIVE) */
    void observe(bool on);
    Counts counts() const;
    void write_observations(const std::string &path) const;     /* lines "pc words", 16 bytes: the player's own, never kept or shared */
    void write_blitter(const std::string &path) const;

    /* Told once the 16 bytes at each instruction of the game (never of a ROM) that ran on the interpreter: the player's own record. */
    void (*recorder)(uint32_t pc, const uint8_t *bytes, unsigned size) = nullptr;

    /* The two hooks of the Core. */
    bool instruction(void *cpu, uint32_t pc, uint16_t opcode);
    void (*blit(uint16_t con0, uint16_t con1, uint32_t size))(void *);

private:
    struct Shape { void (*run)(void *) = nullptr; uint64_t native_blits = 0, native_words = 0, blits = 0, words = 0; };
    void update();
    vamiga::Amiga &amiga;
    bool is_native = false, observing = false;
    uint64_t game = 0, rom = 0;                         /* on the interpreter */
    std::set<std::pair<uint32_t, std::array<uint8_t, 16>>> seen;
    std::set<uint64_t> told;
    std::map<uint32_t, Shape> shapes;                   /* by BLTCON0 and BLTCON1 without their shift fields */
};

}
#endif
