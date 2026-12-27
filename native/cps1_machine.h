/* Capcom CPS-1 board (standard 10/12 MHz A/B/C boards) and its QSound variant (CPS-1.5: Kabuki Z80 at 8 MHz, shared RAM,
 * serial EEPROM, QSound instead of the YM2151 and the OKI).
 *
 * Adapted from MAME's CPS-1 driver (src/mame/capcom/cps1.cpp, cps1_v.cpp,
 * BSD-3-Clause, copyright-holders: Paul Leaman) at revision
 * 61a222977fd29f22ce11fbea3f7c290fd7ced091; see licenses/cps1-machine.md.
 * The frame is rendered whole at the start of VBLANK, as MAME does for this
 * board; mid-frame register writes and 68000 bus waits are not modelled.
 */
#ifndef CPS1_MACHINE_H
#define CPS1_MACHINE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define CPS1_SCREEN_W 384
#define CPS1_SCREEN_H 224
#define CPS1_PALETTE_SIZE 0xc00
#define CPS1_MAX_RANGES 32
#define CPS1_YM_CLOCK 3579545u
#define CPS1_AUDIO_RATE (CPS1_YM_CLOCK / 64u)

enum { CPS1_IN0, CPS1_IN1, CPS1_IN2, CPS1_IN3, CPS1_DSWA, CPS1_DSWB, CPS1_DSWC, CPS1_PORTS };
/* The CPS-2 games with a turning control: Eco Fighters' spinners (12-bit counters) and Puzz Loop 2's paddles (8-bit). */
enum { CPS1_DIAL_NONE, CPS1_DIAL_SPINNER, CPS1_DIAL_PADDLE, CPS1_DIAL_UPD4701 };

typedef struct cps1_range { int type, start, end, bank; } cps1_range;

typedef struct cps1_board {
    char set[32];
    uint32_t cpu_clock;
    int id_address, id_value;
    int mult[4];              /* factor1, factor2, result_lo, result_hi */
    int layer_control, priority[4], palette_control, layer_enable[5];
    int bank_sizes[4];
    cps1_range ranges[CPS1_MAX_RANGES];
    int range_count;
    int ports[3];             /* in2, in3, out2 CPS-B offsets (0 = absent) */
    int kludge, rotation;
    int qsound;               /* 1: the QSound board (CPS-1.5), see cps1_machine.c; also set on the CPS-2 board, which has the same sound side */
    int cps2;                 /* 1: the CPS-2 board (encrypted 68000 opcodes, object chip, 16-bit EEPROM), see cps1_machine.c */
    uint32_t z80_clock;       /* sound CPU clock: CPS1_YM_CLOCK, or 8 MHz on the QSound board */
    int dial;                 /* CPS-2: CPS1_DIAL_SPINNER or CPS1_DIAL_PADDLE (cps1_cps2_board.inc); Forgotten Worlds: CPS1_DIAL_UPD4701,
                               * two 12-bit counters read through a uPD4701 (MAME's forgottn); 0 on every other board */
    int no_digital_volume;    /* CPS-2 single board: the volume register answers as a board without the slider */
    int serial_eeprom;        /* Pang! 3: a 93C46 (16-bit words) at 0x80017a, on a board without QSound */
    uint32_t cps_b_base;      /* the CPS-B window (64 bytes): 0x800140, or 0x8001c0 on SF2 World/USA 910228 (MAME's init_sf2ee, PAL IOB2) */
    uint16_t port_default[CPS1_PORTS];
    uint8_t port_present[CPS1_PORTS];
} cps1_board;

typedef struct cps1_regions {
    const uint8_t *maincpu; size_t maincpu_size;
    const uint8_t *audiocpu; size_t audiocpu_size;
    const uint8_t *gfx; size_t gfx_size;
    const uint8_t *oki; size_t oki_size;
    const uint8_t *stars; size_t stars_size;
    const uint8_t *audiocpu_op; size_t audiocpu_op_size;   /* Kabuki: the instruction-fetch view of audiocpu (NULL: none) */
    const uint8_t *qsound; size_t qsound_size;             /* QSound board: the sample ROM */
    const uint8_t *audiorom_raw; size_t audiorom_raw_size; /* QSound board (Slam Masters): sound ROM read by the 68000 at 0xf00000 */
    const uint8_t *dsp_rom; size_t dsp_rom_size;           /* QSound board: the DSP's internal ROM (dl-1425.bin), the player's own dump */
    const uint8_t *maincpu_op; size_t maincpu_op_size;     /* CPS-2: the instruction-fetch view of maincpu (decrypted opcodes); NULL: none */
} cps1_regions;

/* Parse the board.txt description written by smsrecomp/cps1_board.py. */
int cps1_board_parse(cps1_board *board, const char *text, char *error, size_t error_size);

/* One machine per process: Musashi keeps its CPU state in globals. */
int cps1_init(const cps1_board *board, const cps1_regions *regions);
void cps1_reset(void);
void cps1_shutdown(void);

/* The 93C46 EEPROM of the QSound board: its 128 bytes, loaded by the host before the first frame and read back when
 * `cps1_eeprom_changed` says they changed. Boards without one answer 0 / NULL. */
size_t cps1_eeprom_size(void);
const uint8_t *cps1_eeprom_data(void);
int cps1_eeprom_load(const uint8_t *data, size_t size);
int cps1_eeprom_changed(void);

/* Port values are raw (active low, as the board reads them). */
void cps1_set_port(int port, uint16_t value);
uint16_t cps1_port_default(int port);
/* Turns the spinner or paddle of player 0 or 1 by `delta` counts, between frames; nothing on a board without one. */
void cps1_dial_turn(int player, int delta);
int cps1_dial_kind(void);                       /* CPS1_DIAL_* of the running board */

/* Run through the next VBLANK to the end of it: the frame is drawn when
 * VBLANK starts and coloured when it ends; its audio is queued. */
void cps1_run_frame(void);
const uint32_t *cps1_framebuffer(void);         /* 384x224 0x00RRGGBB */
/* The frame's sound: `samples` counts 16-bit values, interleaved left and right when there are two channels. */
const int16_t *cps1_audio(size_t *samples);
unsigned cps1_audio_rate(void);                 /* CPS1_AUDIO_RATE (mono), or 24,038 Hz on the QSound board (stereo) */
unsigned cps1_audio_channels(void);
uint64_t cps1_frame_number(void);

typedef struct cps1_cpu_state {
    uint32_t m68k_pc, m68k_sr, m68k_d[8], m68k_a[8];
    uint16_t z80_pc, z80_sp, z80_af, z80_bc, z80_de, z80_hl;
} cps1_cpu_state;
void cps1_cpu_state_get(cps1_cpu_state *state);
uint64_t cps1_ram_hash(void);                   /* work RAM, GFX RAM, Z80 RAM */
uint64_t cps1_cpu_hash(void);                   /* 68000 context and Z80 registers */

/* Quick states between frames: same build only (the host checks the ABI).
 * Returns the bytes written (0 when the capacity is too small); NULL buffer
 * returns the size needed. */
size_t cps1_state_save(uint8_t *buffer, size_t capacity);
int cps1_state_load(const uint8_t *buffer, size_t size);
/* Multiplayer (hostkit_session.h): the state without the picture, into caller memory and allocation-free, and its digest. */
int cps1_is_cps2(void);                        /* 1: the running board is the CPS-2 (the host names its console after it) */
size_t cps1_snap_bound(void);
size_t cps1_snap_save(void *buffer, size_t capacity);
int cps1_snap_load(const void *buffer, size_t size);
uint64_t cps1_digest(void);
const uint8_t *cps1_work_ram(void);             /* 0xff0000-0xffffff, big-endian */

/* VPA/E-clock wait on interrupt acknowledge (on by default). */
void cps1_set_iack_model(int enabled, int offset, int base);

/* Board bus, shared by the reference CPU cores and future native code. */
uint8_t cps1_m68k_read8(uint32_t address);
uint16_t cps1_m68k_read16(uint32_t address);
void cps1_m68k_write8(uint32_t address, uint8_t value);
void cps1_m68k_write16(uint32_t address, uint16_t value);

#ifdef __cplusplus
}
#endif
#endif
