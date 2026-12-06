/* Konami's GX400 family of boards: a 68000, a sound Z80, two tilemaps and zoomed sprites with their shapes in RAM.
 *
 * The memory maps, the interrupts, the wiring of the chips and the mix of the sound follow MAME's src/mame/konami/nemesis.cpp and nemesis.h (BSD-3-Clause,
 * copyright-holders: Bryan McPhail) at the revision of the GX400 catalogue; see licenses/konami-gx400.md.
 *
 * The two processors are kept in step as on the Konami boards (docs/KONAMI.md): the 68000 runs on the shared piece of the arcade boards, the Z80 behind it, brought
 * up to it at every 68000 access to something the two share. One machine a process. */
#ifndef RR_GX400_BOARD_H
#define RR_GX400_BOARD_H
#include "gx400_video.h"
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

/* Input ports, by MAME's names. */
enum { GX400_IN0, GX400_IN1, GX400_IN2, GX400_IN3, GX400_DSW0, GX400_DSW1, GX400_TEST, GX400_WHEEL, GX400_ACCEL, GX400_PORTS };

typedef struct {
    char set[32], board[16];
    int rotation, players;
    uint16_t port_default[GX400_PORTS];
} gx400_config;

typedef struct {
    const uint8_t *maincpu; size_t maincpu_size;
    const uint8_t *maindata; size_t maindata_size;      /* the second ROM of the boards that have one */
    const uint8_t *audiocpu; size_t audiocpu_size;
    const uint8_t *k007232; size_t k007232_size;        /* 128 KiB, or banks of as much */
    const uint8_t *vlm; size_t vlm_size;
    const uint8_t *k005289; size_t k005289_size;        /* its waveforms */
} gx400_regions;

/* The board description written by retrorecomp/gx400_board.py. */
int gx400_config_parse(gx400_config *config, const char *text, char *error, size_t error_size);
int gx400_port(const char *name);                       /* -1: no such port */

int gx400_init(const gx400_config *config, const gx400_regions *regions);         /* 0: refused */
void gx400_reset(void);
void gx400_shutdown(void);
void gx400_set_port(int port, uint16_t value);          /* as the board reads it; GX400_WHEEL and GX400_ACCEL: the wheel and the pedal */

/* Runs to the next start of VBLANK, where the frame is drawn; its sound is queued. */
void gx400_run_frame(void);
const uint32_t *gx400_framebuffer(void);                /* GX400_WIDTH x GX400_HEIGHT, 0x00RRGGBB */
const int16_t *gx400_audio(size_t *samples);            /* pairs (left, right), one a sample of the YM2151 */
uint64_t gx400_ram_hash(void);
uint32_t gx400_main_pc(void);

/* A state at a frame's end: one block of a fixed size, the same bytes on every system and whatever path (native or interpreted) led there, no allocation.
 * The load is refused whole (0), and the board is then as it was. */
size_t gx400_state_bytes(void);
void gx400_state_save(uint8_t *out);
int gx400_state_load(const uint8_t *in, size_t size);
void gx400_hashes(uint64_t *machine, uint64_t *memories);       /* of the state: the processors and the chips; the memories */

/* The two processors, counted apart, since the start of the process. */
typedef struct { uint64_t native_68k, interpreted_68k, native_z80, interpreted_z80; uint32_t pc, z80_pc; } gx400_counters;
void gx400_get_counters(gx400_counters *out);
void gx400_force_reference(int on);                     /* every instruction interpreted */
void gx400_observe(int on);                             /* keep where interpreted instructions run, for the next pass of a conversion */
/* The same rows, for the player's own hints (arcade_board.h, each_observed): those a conversion reads back. */
void gx400_each_observed(void (*place)(void *context, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length), void (*sound_rom)(uint32_t offset),
                          void (*sound_ram)(uint16_t address, const uint8_t bytes[4]));
void gx400_write_observed(FILE *file);                  /* {"m68k": ..., "z80": ...} */
#endif
