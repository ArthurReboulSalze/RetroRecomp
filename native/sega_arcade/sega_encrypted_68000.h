/* Which image of its program ROM an encrypted 68000 executes, for a board that runs one (retrorecomp/sega_decrypt.py made the images; no key is here or in a game). The rules of
 * the FD1094's state are MAME's, src/mame/sega/fd1094.cpp (license:BSD-3-Clause, copyright-holders:Nicola Salmoria, Andreas Naive, Charles MacDonald; licenses/sega-arcade.md).
 *
 * One image: an FD1089, which always executes the same. More: an FD1094, whose image 0 is the state of a reset and image 1 the interrupts'. 0: a plain 68000. The board keeps
 * one of these a processor, calls the functions from the hooks of RR_BOARD_CPU_ENCRYPTED (m68000_board_instance.h) and saves `state` and `interrupt`. Data reads are the ROM
 * as it is, and so is what is executed outside the ROM. */
#ifndef SEGA_ENCRYPTED_68000_H
#define SEGA_ENCRYPTED_68000_H
#include <stddef.h>
#include <stdint.h>
typedef struct {
    const uint8_t *opcodes, *states;            /* the images one after the other; two bytes an image: whether the program can ask for it, and the state it asks for */
    unsigned images;
    size_t bytes;                               /* of one image: the program ROM's size */
    uint8_t state, interrupt;                   /* the image the program chose; whether an interrupt is being served */
    uint64_t unknown;                           /* states asked for that have no image: 0, or the game is lost */
} sega_encrypted_68000;

static inline unsigned sega_encrypted_image(const sega_encrypted_68000 *cpu) { return cpu->interrupt ? 1 : cpu->state; }
/* What the processor executes at offset 0 of the ROM; `rom` for a plain one. */
static inline const uint8_t *sega_encrypted_executed(const sega_encrypted_68000 *cpu, const uint8_t *rom)
{
    return cpu->images ? cpu->opcodes + (size_t)sega_encrypted_image(cpu) * cpu->bytes : rom;
}
/* The first four words of an FD1094's image were read as the reset vectors, by another rule than instructions: no native step may start there. */
static inline int sega_encrypted_vector(const sega_encrypted_68000 *cpu, size_t offset) { return cpu->images > 1 && offset < 8; }

/* CMPI.L #xxyyFFFF,D0 is the command. xx 0: state yy; 1: the same, and out of the interrupt state; 2: in; 3: out. */
static inline void sega_encrypted_compare(sega_encrypted_68000 *cpu, unsigned value, unsigned reg)
{
    if (cpu->images < 2 || reg || (value & 0xffff) != 0xffff) return;
    const unsigned command = value >> 24 & 0xff, asked = value >> 16 & 0xff;
    if (command == 2 || command == 3) { cpu->interrupt = command == 2; return; }
    if (command > 3) return;
    for (unsigned n = 0; n < cpu->images; ++n)
        if (cpu->states[2 * n] && cpu->states[2 * n + 1] == asked) { cpu->state = (uint8_t)n; if (command) cpu->interrupt = 0; return; }
    ++cpu->unknown;
}
static inline void sega_encrypted_interrupt(sega_encrypted_68000 *cpu) { cpu->interrupt = cpu->images > 1; }    /* at the acknowledge */
static inline void sega_encrypted_rte(sega_encrypted_68000 *cpu) { cpu->interrupt = 0; }
static inline void sega_encrypted_reset(sega_encrypted_68000 *cpu) { cpu->state = cpu->interrupt = 0; }
/* Whether two saved bytes can be taken back. */
static inline int sega_encrypted_check(const sega_encrypted_68000 *cpu, uint8_t state, uint8_t interrupt)
{
    return state < (cpu->images ? cpu->images : 1) && interrupt <= (cpu->images > 1);
}
#endif
