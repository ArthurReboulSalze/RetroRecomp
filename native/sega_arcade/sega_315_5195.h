/* Sega 315-5195 memory mapper, adapted from MAME's src/mame/sega/315_5195.cpp (license:BSD-3-Clause, copyright-holders: Aaron Giles;
 * licenses/sega-arcade.md). Shared by the System 16B, the System 18 and the boards that have it.
 *
 * Eight regions of the 68000's 16 MiB, each with a base and a size the program writes. The board says what lies in each region as a list of
 * windows; the module keeps a page table of what an address reaches. What no window covers is the mapper itself, on the low byte of every word,
 * mirrored over the whole space: a write there can move the map again, so a board must ask the table at every access.
 *
 * Nothing is called but the board's callbacks, from sega_5195_write and sega_5195_reset only. A saved state is the registers and the two latches. */
#ifndef SEGA_315_5195_H
#define SEGA_315_5195_H
#include <stdint.h>

#define SEGA_5195_PAGE_BITS 11                          /* 2 KiB: the sprite RAM, the smallest window of a board */
#define SEGA_5195_PAGES (1u << (24 - SEGA_5195_PAGE_BITS))
#define SEGA_5195_STATE_BYTES 38u

/* What lies in a region. `read` and `write` are the board's own numbers; SEGA_5195_BELOW leaves what is there without this window, and
 * SEGA_5195_NOTHING answers nothing. A later window of a region covers an earlier one; region 0 covers region 1, and so on to 7. */
enum { SEGA_5195_MAPPER = 0, SEGA_5195_NOTHING = 1, SEGA_5195_FIRST_KIND = 2, SEGA_5195_BELOW = 255 };
typedef struct {
    uint8_t region, read, write;
    uint32_t offset, length, mirror;                    /* as MAME's: `mirror` holds the address bits the window ignores, inside its region */
    uint32_t base;                                      /* added to the offset the board receives */
} sega_5195_window;

typedef struct {
    void *context;
    void (*cpu_reset)(void *context, int held);         /* register 2: the 68000's reset line, on a change */
    void (*to_sound)(void *context, uint8_t data);      /* register 3: MAME puts it off to the next synchronisation, then calls sega_5195_sound_arrived */
    void (*irq)(void *context, unsigned level);         /* register 4: this line is held until it is accepted, the seven others are cleared */
    uint16_t (*read_word)(void *context, uint32_t address);              /* register 5: an access of the mapper on the 68000's bus */
    void (*write_word)(void *context, uint32_t address, uint16_t data);
    void (*sound_line)(void *context, int asserted);    /* the interrupt of the sound CPU: a byte waits */
    void (*mcu_line)(void *context, int asserted);      /* the interrupt of the microcontroller: a byte of the sound CPU waits; may be NULL */
} sega_5195_board;

typedef struct { uint8_t kind; uint32_t base; } sega_5195_page;
typedef struct {
    const sega_5195_board *board;
    const sega_5195_window *windows;
    unsigned window_count;
    uint8_t regs[32], to_sound, from_sound;
    uint32_t generation;                                /* raised at each new map, for a board that keeps something derived from it */
    sega_5195_page read[SEGA_5195_PAGES], write[SEGA_5195_PAGES];
} sega_315_5195;

/* 0 when a window is not on the grid of pages: the board is wrong. */
int sega_5195_init(sega_315_5195 *chip, const sega_5195_board *board, const sega_5195_window *windows, unsigned count);
/* Registers and latches cleared, the map made again, the 68000 reset. */
void sega_5195_reset(sega_315_5195 *chip);
void sega_5195_configure(sega_315_5195 *chip, const uint8_t map[16]);    /* the map a microcontroller would have written */

/* What a 24-bit address reaches: the board's number, and the offset in it. */
static inline uint8_t sega_5195_read_kind(const sega_315_5195 *chip, uint32_t address, uint32_t *offset)
{
    const sega_5195_page *page = &chip->read[(address & 0xffffff) >> SEGA_5195_PAGE_BITS];
    *offset = page->base + (address & ((1u << SEGA_5195_PAGE_BITS) - 1));
    return page->kind;
}
static inline uint8_t sega_5195_write_kind(const sega_315_5195 *chip, uint32_t address, uint32_t *offset)
{
    const sega_5195_page *page = &chip->write[(address & 0xffffff) >> SEGA_5195_PAGE_BITS];
    *offset = page->base + (address & ((1u << SEGA_5195_PAGE_BITS) - 1));
    return page->kind;
}

/* The registers, by number (the low five bits). *open is set when the register answers nothing: the 68000 then reads its open bus, the MCU 0xff. */
uint8_t sega_5195_read(sega_315_5195 *chip, unsigned reg, int *open);
void sega_5195_write(sega_315_5195 *chip, unsigned reg, uint8_t data);

void sega_5195_sound_arrived(sega_315_5195 *chip, uint8_t data);         /* the byte of register 3 reaches the sound side */
uint8_t sega_5195_sound_read(sega_315_5195 *chip);                       /* the sound CPU takes it */
void sega_5195_sound_written(sega_315_5195 *chip, uint8_t data);         /* the sound CPU's answer, at its synchronisation */

void sega_5195_state_get(const sega_315_5195 *chip, uint8_t *block);
int sega_5195_state_set(sega_315_5195 *chip, const uint8_t *block);      /* 0: refused, nothing changed. The map is made again, no callback. */
#endif
