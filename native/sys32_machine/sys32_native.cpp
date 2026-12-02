/* See sys32_native.h. The splits are those of emu.h's address_space, the board's functions named instead of pointed at.
 * Original RetroRecomp code: MIT. */
#include "sys32_native.h"

#include "sys32_board.h"

namespace {
struct Board : Sys32Split<Board> {
    static uint16_t rd(uint32_t a, uint16_t mask) { return sys32_read16(nullptr, a, mask); }
    static void wr(uint32_t a, uint16_t d, uint16_t mask) { sys32_write16(nullptr, a, d, mask); }
};
}

uint8_t Sys32Memory::read_byte(uint32_t a) { return Board().read_byte(a); }
uint16_t Sys32Memory::read_word_unaligned(uint32_t a) { return Board().read_word_unaligned(a); }
uint32_t Sys32Memory::read_dword_unaligned(uint32_t a) { return Board().read_dword_unaligned(a); }
uint64_t Sys32Memory::read_qword_unaligned(uint32_t a) { return Board().read_qword_unaligned(a); }
void Sys32Memory::write_byte(uint32_t a, uint8_t d) { Board().write_byte(a, d); }
void Sys32Memory::write_word_unaligned(uint32_t a, uint16_t d) { Board().write_word_unaligned(a, d); }
void Sys32Memory::write_dword_unaligned(uint32_t a, uint32_t d) { Board().write_dword_unaligned(a, d); }
void Sys32Memory::write_qword_unaligned(uint32_t a, uint64_t d) { Board().write_qword_unaligned(a, d); }
