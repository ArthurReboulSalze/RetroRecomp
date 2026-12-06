/* The Konami 68000 boards of the Teenage Mutant Ninja Turtles family, X-Men and Run and Gun: a 68000, a sound Z80 and Konami's chips.
 *
 * The memory maps, the interrupts, the wiring of the chips and the mix of the sound follow MAME's src/mame/konami/tmnt.cpp, tmnt2.cpp and xmen.cpp
 * (BSD-3-Clause, copyright-holders: Nicola Salmoria) and rungun.cpp (BSD-3-Clause, copyright-holders: R. Belmont) at the revision of the Konami catalogue;
 * see licenses/konami-machine.md.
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

/* Input ports, by MAME's names; a board reads some of them. */
enum { KONAMI_COINS, KONAMI_P1, KONAMI_P2, KONAMI_P3, KONAMI_P4, KONAMI_DSW1, KONAMI_DSW2, KONAMI_DSW3,
       KONAMI_EEPROM, KONAMI_DSW1_DSW2, KONAMI_COINS_DSW3, KONAMI_P1_P2, KONAMI_P3_P4, KONAMI_P1_COINS, KONAMI_P2_EEPROM, KONAMI_P1_P3, KONAMI_P2_P4,
       KONAMI_SYSTEM, KONAMI_DSW, KONAMI_PORTS };

typedef struct {
    char set[32], board[16];
    int rotation, players;
    uint16_t port_default[KONAMI_PORTS];
} konami_config;

typedef struct {
    const uint8_t *maincpu; size_t maincpu_size;
    const uint8_t *audiocpu; size_t audiocpu_size;
    const uint8_t *tiles; size_t tiles_size;            /* as the 051962 receives them (retrorecomp/konami_board.py) */
    const uint8_t *sprites; size_t sprites_size;        /* as the 051937 receives them */
    const uint8_t *k007232; size_t k007232_size;
    const uint8_t *upd; size_t upd_size;
    const uint8_t *title; size_t title_size;
    const uint8_t *k053260; size_t k053260_size;
    const uint8_t *k054539; size_t k054539_size;
    const uint8_t *eeprom; size_t eeprom_size;          /* the starting contents, when the romset has them */
    const uint8_t *roz; size_t roz_size;                /* Run and Gun: the tiles of the 053936's layer, as MAME's region */
    const uint8_t *text; size_t text_size;              /* Run and Gun: the tiles of the text layer */
} konami_regions;

/* The board description written by retrorecomp/konami_board.py. */
int konami_config_parse(konami_config *config, const char *text, char *error, size_t error_size);
int konami_port(const char *name);                      /* -1: no such port */

int konami_init(const konami_config *config, const konami_regions *regions);      /* 0: refused */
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
uint64_t konami_ram_hash(void);                         /* the memories of both processors, the tile, sprite and palette RAM */
uint32_t konami_main_pc(void);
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
