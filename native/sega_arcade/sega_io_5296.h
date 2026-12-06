/* Sega 315-5296 I/O chip, adapted from MAME's src/mame/sega/315_5296.cpp (license:BSD-3-Clause, copyright-holders: hap, thanks to Charles MacDonald;
 * licenses/sega-arcade.md). Eight two-way ports, the identification bytes, three output pins. Shared by the Sega arcade boards that have it.
 *
 * Not modelled, as in MAME: the clock outputs of the CNT register. The unused addresses read FF here: a board that answers its own bus there
 * (the System 16 family) tests sega_io_5296_used first. */
#ifndef SEGA_IO_5296_H
#define SEGA_IO_5296_H
#include <stdint.h>

#define SEGA_IO_5296_STATE_BYTES 11u

typedef struct {
    void *context;
    uint8_t (*port_in)(void *context, unsigned port);                 /* NULL: FF */
    void (*port_out)(void *context, unsigned port, uint8_t data);     /* NULL: nothing */
    void (*cnt)(void *context, unsigned pin, int level);              /* pins 0 to 2, given at every write; NULL: nothing */
} sega_io_5296_board;
typedef struct {
    sega_io_5296_board board;
    uint8_t latch[8], direction, control;
    uint8_t read_direction;                 /* the ports that may read back their latch (FF; MAME's override, set by the board at its creation) */
} sega_io_5296;

void sega_io_5296_init(sega_io_5296 *chip, const sega_io_5296_board *board);   /* no callback is called */
void sega_io_5296_reset(sega_io_5296 *chip);                                   /* ports as inputs; every port and pin is written 0 */
uint8_t sega_io_5296_read(sega_io_5296 *chip, unsigned offset);
void sega_io_5296_write(sega_io_5296 *chip, unsigned offset, uint8_t data);
int sega_io_5296_used(unsigned offset);                                        /* offsets 00-0F of the 64 */
/* The state: the latches, the direction and the control. The board keeps what the pins drive. */
void sega_io_5296_state_get(const sega_io_5296 *chip, uint8_t *block);
void sega_io_5296_state_set(sega_io_5296 *chip, const uint8_t *block);         /* no callback is called */
#endif
