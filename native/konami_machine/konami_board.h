/* Konami's 68000 arcade boards: a 68000, a sound Z80 and Konami's chips.
 *
 * The memory maps, the interrupts, the wiring of the chips and the mix of the sound follow MAME's drivers of src/mame/konami (BSD-3-Clause), at the revision of the Konami
 * catalogue: each family's file names its own and its copyright holders; see licenses/konami-machine.md.
 *
 * The 68000 runs on the shared piece of the arcade boards (m68000_board_sched.h). The Z80 runs behind it and is brought up to it at
 * every 68000 access to something the two share (docs/KONAMI.md, "How the two processors are kept in step"). One machine a process. */
#ifndef RR_KONAMI_BOARD_H
#define RR_KONAMI_BOARD_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define KONAMI_MAX_WIDTH 416
#define KONAMI_HEIGHT 224

enum { KONAMI_PORT_DEFAULTS = 24 };

typedef struct {
    char set[32], board[16];
    int rotation, players;
    uint16_t port_default[KONAMI_PORT_DEFAULTS];        /* by the number `konami_port` gives */
} konami_config;

/* A region of the game's ROMs, by the name retrorecomp/konami_board.py gives it. « maincpu » and « audiocpu » are every board's, the others its family's. */
typedef struct { const char *name; const uint8_t *data; size_t size; } konami_region;
enum { KONAMI_REGIONS = 24 };

/* The board description written by retrorecomp/konami_board.py. */
int konami_config_parse(konami_config *config, const char *text, char *error, size_t error_size);
int konami_port(const char *name);                      /* an input port by MAME's name; -1: the family has none of that name */

int konami_init(const konami_config *config, const konami_region *regions, int count);      /* 0: refused */
void konami_reset(void);
void konami_shutdown(void);
void konami_set_port(int port, uint16_t value);         /* as the board reads it: active low */
uint16_t konami_port_default(int port);

/* Runs to the next start of VBLANK, where the frame is drawn and coloured; its sound is queued. */
void konami_run_frame(void);
const uint32_t *konami_framebuffer(void);               /* konami_width() x KONAMI_HEIGHT, 0x00RRGGBB */
int konami_width(void);
const int16_t *konami_audio(size_t *samples);           /* pairs (left, right), one a sample of the YM2151; a mono board gives the same on both */
uint32_t konami_audio_clock(void);                      /* the YM2151's clock: 64 times the rate of the sound */
uint64_t konami_ram_hash(void);                         /* the memories of both processors and of the chips */
uint32_t konami_main_pc(void);
enum { KONAMI_EEPROM_BYTES = 128 };
int konami_has_eeprom(void);                            /* the 128 bytes the cabinet keeps */
void konami_eeprom_get(uint8_t *out);
void konami_eeprom_put(const uint8_t *in);

/* A state at a frame's end: one block of a fixed size, the same bytes on every system and whatever path (native or interpreted) led there, no allocation.
 * The load is refused whole (0), and the board is then as it was. */
size_t konami_state_bytes(void);
void konami_state_save(uint8_t *out);
int konami_state_load(const uint8_t *in, size_t size);
void konami_hashes(uint64_t *machine, uint64_t *memories);      /* of the state: the processors and the chips; the memories */

/* The two processors, counted apart, since the start of the process. */
typedef struct { uint64_t native_68k, interpreted_68k, native_z80, interpreted_z80; uint32_t pc, z80_pc; } konami_counters;
void konami_get_counters(konami_counters *out);
void konami_force_reference(int on);                    /* every instruction interpreted */
void konami_observe(int on);                            /* keep where interpreted instructions run, for the next pass of a conversion */
/* The same rows, for the player's own hints (arcade_board.h, each_observed): those a conversion reads back. */
void konami_each_observed(void (*place)(void *context, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length), void (*sound_rom)(uint32_t offset),
                          void (*sound_ram)(uint16_t address, const uint8_t bytes[4]));
void konami_write_observed(FILE *file);                 /* {"m68k": ..., "z80": ...} */
#endif
