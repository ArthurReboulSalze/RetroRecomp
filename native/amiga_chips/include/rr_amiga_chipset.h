/* The Amiga's OCS/ECS Agnus (with its Copper and Blitter), its OCS/ECS Denise, its Paula, and the Blitter alone (MIT). See src/. */
#ifndef RR_AMIGA_CHIPSET_H
#define RR_AMIGA_CHIPSET_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct RrBlitter RrBlitter;
typedef struct RrBlitRegisters {
    uint16_t con0, con1, first_mask, last_mask;
    uint32_t pointer[4];              /* A, B, C, D, in bytes */
    int16_t modulo[4];                /* A, B, C, D, in bytes */
    uint16_t data[3];                 /* A, B, C */
    uint16_t width, height;           /* words, lines */
    uint16_t unused;                  /* 0 */
} RrBlitRegisters;
enum { RR_BLIT_WAITING, RR_BLIT_IDLE, RR_BLIT_TAKEN, RR_BLIT_READ, RR_BLIT_WRITE };
typedef struct RrBlitSlot { uint32_t kind, address; uint16_t data; } RrBlitSlot;
enum { RR_BLIT_RUNNING = 1, RR_BLIT_BUSY = 2, RR_BLIT_ZERO = 4 };

size_t rr_blitter_size(void);                                 /* bytes to reserve, aligned to 8; a copy of them is a snapshot */
void rr_blitter_init(RrBlitter *at);
void rr_blitter_start(RrBlitter *b, const RrBlitRegisters *r);
/* One colour clock; `granted`: the Blitter may have the bus. `ram_size` is a power of two. */
void rr_blitter_slot(RrBlitter *b, uint8_t *ram, size_t ram_size, int granted, RrBlitSlot *out);
uint32_t rr_blitter_flags(const RrBlitter *b);
void rr_blitter_registers(const RrBlitter *b, RrBlitRegisters *out);

/* Agnus: the beam and the chip bus. Reserve rr_agnus_size() bytes aligned to 8; a copy of them is a snapshot. Owners: 0 nobody, 2 refresh, 3 disk, 4-7 audio, 8-13 bitplanes, 16-23 sprites, 24 Copper, 25 Blitter, 26 blocked. */
typedef struct RrAgnus RrAgnus;
/* `reg`: the custom register the word goes to (a fetch, or a Copper MOVE), 0x1fe if none. Denise listens to it. */
typedef struct RrBus { uint32_t owner, address; uint16_t data, reg, more[3], words; } RrBus; /* more, words: a wide fetch of Alice, the words after `data` and how many in all */
size_t rr_agnus_size(void);
void rr_agnus_init(RrAgnus *at, uint16_t v, uint16_t h);
void rr_alice_init(RrAgnus *at, uint16_t v, uint16_t h);                /* the Amiga 1200's, instead of rr_agnus_init */
void rr_agnus_write(RrAgnus *a, uint16_t reg, uint16_t value);          /* in the present colour clock */
void rr_agnus_clock(RrAgnus *a, uint8_t *ram, size_t ram_size, RrBus *out);
uint32_t rr_agnus_beam(const RrAgnus *a);                               /* line << 16 | colour clock */
uint32_t rr_agnus_flags(const RrAgnus *agnus); /* bit 0: the vertical display window is open; 1: bitplane DMA is on; 2: interlace is on; 3: the last frame was a long one */

/* Denise: fetched words and colours become pixels. One call draws a colour clock: four high resolution pixels, $0RGB; bit 15 marks a
   half-brite pixel, whose colour is then to be halved. A CPU write counts in the colour clock that has just passed, so a host draws a clock
   only when its CPU writes are known: rr_agnus_clock(h), rr_agnus_write and rr_denise_write, then rr_denise_clock(h). */
typedef struct RrDenise RrDenise;
size_t rr_denise_size(void);                                            /* bytes to reserve, aligned to 8; a copy of them is a snapshot */
void rr_denise_init(RrDenise *at);
void rr_denise_write(RrDenise *d, uint16_t reg, uint16_t value);        /* a CPU write */
void rr_denise_clock(RrDenise *d, uint16_t h, uint16_t reg, uint16_t value, uint16_t out[4]);
void rr_denise_clock_fine(RrDenise *d, uint16_t h, uint16_t reg, uint16_t value, uint16_t out[8]); /* the same clock in super high resolution pixels */
void rr_denise_kind(RrDenise *d, uint32_t kind);                        /* bit 0: the ECS's Denise; bit 1: for comparisons with vAmiga only, sprites in super high resolution take colours 0 to 15 */
uint16_t rr_denise_collisions(RrDenise *d);                             /* CLXDAT as a read gives it; the read clears it */

/* Lisa, the Amiga 1200's Denise: used like it, but it takes the whole bus record and gives eight super high resolution pixels, $00RRGGBB. */
typedef struct RrLisa RrLisa;
size_t rr_lisa_size(void);
void rr_lisa_init(RrLisa *at);
void rr_lisa_write(RrLisa *d, uint16_t reg, uint16_t value);
void rr_lisa_clock(RrLisa *d, uint16_t h, const RrBus *bus, uint32_t out[8]);
uint16_t rr_lisa_collisions(RrLisa *d);
void rr_lisa_habits(RrLisa *d, uint8_t habits);                           /* for the check against vAmiga only */

/* Paula: sound, interrupts. Her clock follows Agnus's at once: rr_agnus_clock, q = rr_paula_clock(h, bus.reg, bus.data, rr_agnus_interrupts),
   rr_agnus_sound_requests(q). A CPU write comes after the clock it belongs to: rr_agnus_write, and rr_agnus_sound_requests(rr_paula_write(..)). */
typedef struct RrPaula RrPaula;
size_t rr_paula_size(void);                                             /* bytes to reserve, aligned to 8; a copy of them is a snapshot */
void rr_paula_init(RrPaula *at);
uint32_t rr_paula_clock(RrPaula *p, uint16_t h, uint16_t reg, uint16_t value, uint16_t raised); /* `raised`: INTREQ bits of the other chips */
uint32_t rr_paula_write(RrPaula *p, uint16_t reg, uint16_t value);
uint16_t rr_paula_read(const RrPaula *p, uint16_t reg);                 /* ADKCONR, INTENAR, INTREQR, POTGOR */
uint32_t rr_paula_interrupt_level(const RrPaula *p);                    /* what the 68000 sees, 0 to 6 */
void rr_paula_sound(const RrPaula *p, int16_t out[4]);                  /* the four converters now: byte times volume */
void rr_paula_buttons(RrPaula *p, uint16_t held);                       /* POTGOR's lines pulled down: bit 10 is the mouse's right button */
uint16_t rr_agnus_interrupts(const RrAgnus *a);
void rr_agnus_sound_requests(RrAgnus *a, uint32_t requests);

/* A PC's stereo sound from rr_paula_sound's levels, one call per colour clock (PAL). `fixed_filter`: the Amiga 500's, absent in the 1200. */
typedef struct RrSound RrSound;
size_t rr_sound_size(void);
void rr_sound_init(RrSound *at, uint32_t rate, int32_t fixed_filter);
int32_t rr_sound_clock(RrSound *s, const int16_t levels[4], int32_t light_filter, int16_t out[2]); /* 1: `out` holds a sample, left and right */

/* A CIA (8520). One tick is one of the E clock, five colour clocks, both CIAs in the same clock; a CPU access comes after the tick it belongs to. After each colour clock
   the host gives rr_paula_clock their lines, as long as they are down: INTREQ bit 3 for CIA A, bit 13 for CIA B. Pulses of the event counters: CIA A at line 5, clock $54 of
   each frame, CIA B at clock $66 of each line. Port A of CIA A: bit 1 low is the bright light, and rr_sound_clock's `light_filter`; bits 6 and 7 are the fire buttons, low when held. */
typedef struct RrCia RrCia;
size_t rr_cia_size(void);                                               /* bytes to reserve, aligned to 8; a copy of them is a snapshot */
void rr_cia_init(RrCia *at, int32_t second);                            /* second: 0 for CIA A, 1 for CIA B */
int32_t rr_cia_tick(RrCia *c);                                          /* 1: the interrupt line goes down in this tick */
uint8_t rr_cia_read(RrCia *c, uint8_t reg);                             /* registers 0 to 15 */
uint8_t rr_cia_look(const RrCia *c, uint8_t reg);                       /* a read without its effects */
void rr_cia_write(RrCia *c, uint8_t reg, uint8_t value);
void rr_cia_outside(RrCia *c, uint8_t a, uint8_t b);                    /* what drives the pins from outside; 1 where nobody does */
uint8_t rr_cia_pins(const RrCia *c, uint32_t port);
uint32_t rr_cia_lines(const RrCia *c);                                  /* bit 0: interrupt line down; bit 1: the serial line is held */
void rr_cia_count_event(RrCia *c);                                      /* a pulse of the event counter ("time of day") */
void rr_cia_flag(RrCia *c);                                             /* a falling edge of FLAG */
void rr_cia_serial_bit(RrCia *c, int32_t bit);                          /* a bit from the keyboard, with CNT rising */

/* The keyboard: rr_keyboard_clock once per colour clock, its bits into CIA A's rr_cia_serial_bit. */
typedef struct RrKeyboard RrKeyboard;
size_t rr_keyboard_size(void);                                          /* bytes to reserve, aligned to 16; a copy of them is a snapshot */
void rr_keyboard_init(RrKeyboard *at, int32_t awake);                   /* awake 0: it gets power now, and says so after a second */
void rr_keyboard_key(RrKeyboard *k, uint8_t key, int32_t down);         /* raw codes, 0 to 0x77 */
int32_t rr_keyboard_clock(RrKeyboard *k, int32_t line_held);            /* -1, or a bit; line_held: bit 1 of CIA A's rr_cia_lines */
uint32_t rr_keyboard_lines(const RrKeyboard *k);                        /* bit 0: control and both Amiga keys, a reset; bit 1: Caps Lock's light */

/* A control port, for JOY0DAT or JOY1DAT; zeroes are its start. Fire buttons: CIA A's port A, bits 6 and 7, and rr_paula_buttons. */
typedef struct RrPort { uint8_t x, y; } RrPort;
void rr_port_stick(RrPort *p, uint8_t held);                            /* 1 up, 2 down, 4 left, 8 right */
void rr_port_mouse(RrPort *p, int8_t x, int8_t y);                      /* right and down count up */
void rr_port_preset(RrPort *p, uint16_t value);                         /* a write to JOYTEST, for both ports */
uint16_t rr_port_read(const RrPort *p);
/* The machine: all of the above on one clock, the memory map, and the bus as the 68000 sees it. The CPU is the caller's. Two CPU cycles are one colour clock:
   rr_machine_clock for each, then, where the CPU moves a word or a byte, rr_machine_read or rr_machine_write, which let the machine go on while the CPU has to wait
   and tell how many colour clocks that took. The sizes of chip RAM and of the ROM are powers of two, the others' any even number, or 0. A copy of the machine and of the RAM is a snapshot. */
typedef struct RrMachine RrMachine;
/* A floppy disk as the drive's head sees it: tracks of MFM bytes, two for each cylinder, its lower side first (the numbers of the sectors in an image). A track that
   is longer or shorter than a standard one passes in the same time. The machine writes on it where the program does. */
enum { RR_DISK_TRACKS = 168, RR_TRACK_BYTES = 12668, RR_TRACK_ROOM = 16384 };
typedef struct RrDisk { uint32_t length[RR_DISK_TRACKS]; uint8_t track[RR_DISK_TRACKS][RR_TRACK_ROOM]; } RrDisk; /* bytes, 1 to RR_TRACK_ROOM */
int32_t rr_disk_from_adf(RrDisk *disk, const uint8_t *image, size_t size); /* from a double-density image, 11 sectors a track, of up to 84 cylinders; 0: it is none */
/* What another board beside the chips answers: a CD drive's controller and its ROM. Its state is the caller's, who keeps it with a snapshot. The time is in
   colour clocks, counted from the machine's start; none of the calls may come back into the machine, but for a look at the RAM, which is up to date in each. */
typedef struct RrBoard {
    void *self;
    const uint8_t *rom;                                                 /* its own ROM, or NULL: it repeats over the 512 KiB from `rom_at` on */
    uint32_t rom_at, rom_size;                                          /* a power of two */
    uint8_t banks[512];                                                 /* 1: the board answers in these 32 KiB, and nothing else does. The CPU never waits there */
    int32_t wide;                                                       /* it takes 32 bits at once (kind 4 of rr_machine_access); else words */
    int32_t overlay_ends;                                               /* the ROM leaves 0 the first time CIA A's port says so, and comes back with a RESET only: the pin has another use then */
    int32_t no_drive;                                                   /* there is no floppy drive at all */
    uint32_t (*read)(void *self, uint32_t address, uint32_t bytes, uint64_t now);
    void (*write)(void *self, uint32_t address, uint32_t bytes, uint32_t value, uint64_t now);
    void (*line)(void *self, uint64_t now, int32_t pin);                /* in clock $12 of each line; `pin`: bit 0 of CIA A's port A */
    int32_t (*interrupt)(void *self);                                   /* 1: it holds the level 2 line, the CIA A's; asked after each of the others */
    void (*reset)(void *self, uint64_t now);                            /* the 68000's RESET instruction */
} RrBoard;
typedef struct RrMemory {
    uint8_t *chip, *slow, *fast;                                        /* at 0, $C00000, $200000; big-endian */
    const uint8_t *rom;                                                 /* at $F80000 to $FFFFFF, and at 0 until CIA A's port A turns that off */
    uint32_t chip_size, slow_size, fast_size, rom_size;
    uint16_t *picture;                                                  /* rr_machine_picture_width pixels by 313 lines, as Denise gives them, or NULL. A line is all there at clock $12 of the next */
    int16_t (*samples)[2];                                              /* room for sound, left and right, or NULL */
    uint32_t sample_room;
    uint32_t pictures;                                                  /* 2: `picture` has room for two, and takes the frames in turn; else one */
    RrDisk *disk;                                                       /* the disk in df0, or NULL. It stays there, and part of a snapshot, as long as it is in */
    uint32_t *wide;                                                     /* an Amiga 1200's picture in place of `picture`: 1816 pixels (1824 at 60 Hz) of $00RRGGBB by 313 lines, or NULL */
    const RrBoard *board;                                               /* or NULL */
} RrMemory;
size_t rr_machine_size(void);                                           /* bytes to reserve, aligned to 16 */
int32_t rr_machine_fits(const RrMachine *image, const RrMachine *m, const RrMemory *memory); /* a copy of a machine's bytes that comes from outside, aligned to 16: 1 when it may take the place of `m`, with this memory (src/fits.cpp). Taken when the machine owed nothing: after rr_machine_run with 0 clocks */
void rr_machine_init(RrMachine *at, uint16_t v, uint16_t h, uint32_t tick, uint32_t rate); /* the beam; colour clocks to the CIAs' first tick; samples a second, 0: no sound */
void rr_machine_model(RrMachine *m, uint32_t model);                    /* before the first clock: bit 0: the ECS Denise; bit 1: 60 Hz. Neither: a PAL Amiga 500. Agnus is always the ECS one. An Amiga 1200 only takes bit 1 */
uint32_t rr_machine_picture_width(const RrMachine *m);                  /* pixels of a line: 4 of high resolution a colour clock, 227 clocks (228 with a model), or 8 of super high with the ECS Denise or Lisa. With a model a row starts at clock $12 of its line */
void rr_machine_init_1200(RrMachine *at, uint16_t v, uint16_t h, uint32_t tick, uint32_t rate); /* the same with Alice and Lisa */
void rr_machine_insert_disk(RrMachine *m, const RrMemory *memory, int32_t in, int32_t read_only); /* `memory`'s `disk` goes into df0, or comes out of it: 0. A program sees a change of disk when it comes out, and goes on seeing it until it moves the head over the next one: leave the drive empty for a while */
uint32_t rr_machine_drive(const RrMachine *m);                          /* df0: bit 0: its motor is on; bit 1: the disk controller works; bit 2: the disk has been written on, since rr_machine_disk_saved; bit 3: a program reads it now; bit 4: one writes on it now; bit 5: the side its head is at; from bit 8 on: the cylinder its head is at */
void rr_machine_disk_saved(RrMachine *m);
void rr_machine_clock(RrMachine *m, const RrMemory *memory);
uint16_t rr_machine_read(RrMachine *m, const RrMemory *memory, uint32_t address, int32_t byte, uint32_t *waited);
uint32_t rr_machine_write(RrMachine *m, const RrMemory *memory, uint32_t address, uint16_t value, int32_t byte);
/* 32 bits in one clock of the bus, at an address divisible by four: the Amiga 1200's chip RAM, ROM and fast RAM. Its slow RAM and custom registers take words, its CIAs bytes. */
uint32_t rr_machine_read_long(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t *waited);
uint32_t rr_machine_write_long(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t value);
uint32_t rr_machine_run(RrMachine *m, const RrMemory *memory, uint32_t clocks); /* that many rr_machine_clock, then rr_machine_state, and from bit 8 on: how many clocks more its bits 0 to 3 stay as they are if the CPU keeps off the bus. A caller may let the machine run those later, but before its next access. The sound of the last clocks may still be missing from `samples`: with 0 `clocks` all of it is there */
typedef struct RrAccess {
    uint32_t value;                 /* read, or to write */
    uint32_t state;                 /* 0xffffffff: nothing was run, and the clocks waited are owed too now; or all of them were, and it is what rr_machine_run would return */
} RrAccess;
uint32_t rr_machine_access(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t clocks, uint32_t kind, RrAccess *access); /* for a caller that owes `clocks` clocks: the read (`kind`: 1, 2 or 4 bytes, 4 where rr_machine_read_long may; and 8 for a write) that comes after them. The clocks the CPU waits */
int32_t rr_machine_word_ahead(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t clocks); /* the same for a word read from chip or slow RAM at an even address, not on an Amiga 1200, and quicker: the clocks waited, which are owed too now, from bit 16 on, and the word; or -1: nothing was done */
uint32_t rr_machine_state(const RrMachine *m);                          /* the interrupt level; bit 3: a frame has ended since rr_machine_next_frame; bit 4: with two pictures, the last complete frame is in the second */
void rr_machine_next_frame(RrMachine *m);
void rr_machine_take_window(RrMachine *m, uint16_t window[4]);          /* the box around the display windows of the lines since the last call: left, top, right, bottom (the last two just outside), in super high resolution pixels, four to one that DIWSTRT counts, and in lines; right 65535: one was open to the end of its line; all 0: none was open */
void rr_machine_restart(RrMachine *m, const RrMemory *memory);           /* the 68000's RESET instruction: the chips and the CIAs start again, the beam, the keyboard and the drive go on */
uint32_t rr_machine_wait_for_cia(RrMachine *m, const RrMemory *mem);    /* the CPU waits as for an access to a CIA, and makes none: the colour clocks that took */
void rr_machine_end_overlay(RrMachine *m);                              /* the ROM never answers at 0 again, whatever CIA A's port says */
void rr_machine_like_vamiga(RrMachine *m, int32_t on, int32_t mouse); /* for comparisons with vAmiga only, both off at the start. `on`: 2: super high resolution's colours only; 1: those, a Copper whose DMA comes on in an odd clock works in odd clocks, and a program cannot drive POTGOR's lines low; `mouse`, there is one in port 1: nor its left button's pin */
/* A CD32 pad in port 1 or 2, or none: 1 blue, 2 red, 4 yellow, 8 green, 16 forward, 32 reverse, 64 play. It takes over the port's fire buttons: call it after rr_cia_outside and rr_paula_buttons. */
void rr_machine_pad(RrMachine *m, uint32_t second, int32_t there, uint8_t held);
void rr_machine_by_clock(RrMachine *m, int32_t on);                     /* for comparisons, off at the start: rr_machine_run goes clock by clock, all the chips in each, and rr_machine_access does nothing ahead. The same answers, much slower */
uint32_t rr_machine_interrupt_level(const RrMachine *m);
uint32_t rr_machine_owner(const RrMachine *m);                          /* who has the bus now: RrBus's `owner` */
uint16_t rr_machine_dmaconr(const RrMachine *m);                        /* DMACONR as it is now, without a read's wait */
const uint8_t *rr_machine_owners(const RrMachine *m);                    /* the same for the clocks of this line so far, 257 places; 1: the CPU */
uint32_t rr_machine_take_samples(RrMachine *m);                         /* how many are in `samples`; the next one goes to its start. After rr_machine_run, call rr_machine_run(.., 0) first: the last ones may not be there yet */
RrAgnus *rr_machine_agnus(RrMachine *m);                                /* the chips inside */
void rr_machine_video_write(RrMachine *m, uint16_t reg, uint16_t value); /* Denise's or Lisa's, from outside the bus: a machine's first state */
RrLisa *rr_machine_lisa(RrMachine *m);                                  /* NULL without one */
RrPaula *rr_machine_paula(RrMachine *m);
RrCia *rr_machine_cia(RrMachine *m, uint32_t second);
RrKeyboard *rr_machine_keyboard(RrMachine *m);
RrPort *rr_machine_port(RrMachine *m, uint32_t second);
#ifdef __cplusplus
}
#endif
#endif
