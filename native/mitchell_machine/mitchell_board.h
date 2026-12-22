/* Mitchell's Kabuki board (Pang, Super Pang, Block Block and Capcom's quiz games on the same board): one Z80 that runs the game and its sound, a YM2413, an
 * MSM6295, a 93C46.
 *
 * The memory and port maps, the interrupts, the wiring of the chips and the mix of the sound follow MAME's src/mame/capcom/mitchell.cpp (BSD-3-Clause,
 * copyright-holders: Nicola Salmoria) at the revision of the Mitchell catalogue; see licenses/mitchell.md. The Kabuki itself is undone by the conversion: the
 * board is given the two views of the program, what an instruction fetch reads and what a data read does. One machine a process. */
#ifndef RR_MITCHELL_BOARD_H
#define RR_MITCHELL_BOARD_H
#include "mitchell_video.h"
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

/* Input ports, by MAME's names. */
enum { MITCHELL_SYS0, MITCHELL_IN0, MITCHELL_IN1, MITCHELL_IN2, MITCHELL_DIAL1, MITCHELL_DIAL2, MITCHELL_PORTS };
enum { MITCHELL_PROGRAM_BYTES = 0x50000, MITCHELL_WORK_BYTES = 0x2000, MITCHELL_EEPROM_BYTES = 128,
       MITCHELL_FRAMES_NUMERATOR = 5742, MITCHELL_FRAMES_DENOMINATOR = 100,     /* measured on a board (MAME) */
       MITCHELL_AUDIO_CLOCK = 4000000, MITCHELL_AUDIO_DIVIDER = 72 };           /* one sample of the YM2413 */

typedef struct {
    char set[32];
    int battery;                        /* the work RAM keeps its contents without power */
    int dials;                          /* the players' ports go through the dial counters */
    /* Two games open on a menu of the operator. `menu`: the FNV-1a of the tile numbers while it is shown (0: the game has none), `menu_port` and `menu_mask`: the button that leaves
     * it. The board presses it once after each start; the test switch brings the menu back, and it then stays. */
    uint32_t menu;
    int menu_port;
    uint8_t menu_mask;
    uint8_t port_default[MITCHELL_PORTS];
} mitchell_config;

typedef struct {
    const uint8_t *program; size_t program_size;        /* as a data read sees it: 32 KiB, a hole of as much, 16 banks of 16 KiB */
    const uint8_t *opcodes; size_t opcodes_size;        /* the same places as an instruction fetch sees them */
    const uint8_t *chars; size_t chars_size;
    const uint8_t *sprites; size_t sprites_size;
    const uint8_t *oki; size_t oki_size;                /* two banks of 256 KiB */
    const uint8_t *eeprom; size_t eeprom_size;          /* its first contents; none: a blank chip */
} mitchell_regions;

/* The board description written by retrorecomp/mitchell_board.py. */
int mitchell_config_parse(mitchell_config *config, const char *text, char *error, size_t error_size);
int mitchell_port(const char *name);                    /* -1: no such port */

int mitchell_init(const mitchell_config *config, const mitchell_regions *regions);       /* 0: refused */
void mitchell_reset(void);                              /* power off and on: the EEPROM and a battery's RAM keep what they hold */
void mitchell_shutdown(void);
void mitchell_set_port(int port, uint8_t value);        /* as the board reads it; a dial: its counter */

/* Runs to the next start of the vertical blank, where the frame is drawn. */
void mitchell_run_frame(void);
const uint32_t *mitchell_framebuffer(void);             /* MITCHELL_WIDTH x MITCHELL_HEIGHT, 0x00RRGGBB */
const int16_t *mitchell_audio(size_t *samples);         /* one channel */

/* What the board keeps without power. */
void mitchell_eeprom_get(uint8_t *out);
void mitchell_eeprom_put(const uint8_t *in);
void mitchell_work_get(uint8_t *out);
void mitchell_work_put(const uint8_t *in);

/* A state at a frame's end: one block of a fixed size, the same bytes on every system and whatever path (native or interpreted) led there, no allocation.
 * The load is refused whole (0), and the board is then as it was. */
size_t mitchell_state_bytes(void);
void mitchell_state_save(uint8_t *out);
int mitchell_state_load(const uint8_t *in, size_t size);
void mitchell_hashes(uint64_t *machine, uint64_t *memories);    /* of the state: the processor and the chips; the memories */

typedef struct { uint64_t native, interpreted; uint32_t pc; } mitchell_counters;
void mitchell_get_counters(mitchell_counters *out);
/* The frames the menu's button went down and up since the start of the process, -1: never. Not state. */
void mitchell_menu_frames(int64_t *down, int64_t *up);
void mitchell_force_reference(int on);                  /* every instruction interpreted */
void mitchell_observe(int on);                          /* keep where interpreted instructions run, for the next pass of a conversion */
void mitchell_each_observed(void (*rom)(uint32_t offset), void (*ram)(uint16_t address, const uint8_t bytes[4]));
void mitchell_write_observed(FILE *file);               /* {"z80": ...} */
#endif
