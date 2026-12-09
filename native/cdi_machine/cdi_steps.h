/* The native steps of a CD-i game (Retro-Recomp's own code, MIT; written by retrorecomp/cdi_codegen.py): what the adapted m68k.c, the files of steps
 * and the search share. */
#ifndef RR_CDI_STEPS_H
#define RR_CDI_STEPS_H

#include <stdint.h>
#include <stdio.h>

#include "m68k.h"

/* The words of the instruction being run. `fixed`: they are the constants of a step (its guard compared them with the memory before it ran); the fetch
 * still makes its bus access, whose wait states are part of the time. */
typedef struct {
    uint16_t word[5];
    int at;
    int fixed;
} rr_insn;

typedef struct {
    int (*run)(m68k *c);                /* the clocks it took, wait states apart */
    uint8_t words;
    uint16_t word[5];
} rr_cdi_step;

typedef struct {
    const rr_cdi_step *steps;
    int count;
} rr_cdi_group;
extern const rr_cdi_group rr_cdi_groups[];          /* ends with a null group */

/* The step of the instruction at c->ipc whose opcode is in c->ir, when its words in memory are those of a step; NULL: the interpreter runs it. */
const rr_cdi_step *rr_cdi_find(const m68k *c);
/* Build the search table (once, before the first instruction). */
void rr_cdi_steps_start(void);
/* 10 bytes of code at an address of the RAM or the ROM as they are now, without a bus access; NULL elsewhere. */
const uint8_t *rr_cdi_code(void *machine, uint32_t address);
/* The bytes of that memory from there to its end. */
uint32_t rr_cdi_code_room(uint32_t address);

/* Every instruction on the interpreter from now on: the reference run of a conversion. */
void rr_cdi_reference(void);
int rr_cdi_interpreted_only(void);
/* The instructions that had no step, for the conversion: kept from the first call, written by the second as lines of hexadecimal words (0: not written). */
void rr_cdi_observe(void);
int rr_cdi_observe_write(FILE *f);
/* The code a reference run came to by a jump, a call, a return or an interrupt, and every RR_PLACE_EVERY instructions of a straight run, as it was the first time:
 * RR_PLACE bytes from there, for the translated regions (cdi_translate.py). Kept with the instructions; 0: not written. */
#define RR_PLACE 216
#define RR_PLACE_EVERY 16
int rr_cdi_places_write(FILE *f);
/* The player's own hints (F12): called with the words of each instruction the interpreter ran, as bytes in the CPU's order (2 to 10). NULL: nothing is told. */
extern void (*rr_cdi_recorder)(const uint8_t *code, unsigned size);
void rr_cdi_record(const m68k *c, int words);
/* The handler of an opcode, in the adapted m68k.c. */
const char *rr_cdi_handler(int op);

#endif
