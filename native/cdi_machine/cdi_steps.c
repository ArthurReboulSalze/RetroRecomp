/* The search of the native steps by their words, and the record of the instructions that have none (Retro-Recomp's own code, MIT; cdi_steps.h).
 *
 * The length of a 68000 instruction is given by its opcode, so one table says how many words to compare; the words then select a slot of an open
 * table. A step is only returned when every word in memory is its own at this moment: the guard is here, per instruction. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cdi_steps.h"

#define SLOTS (1 << 19)
static const rr_cdi_step *slot[SLOTS];
static uint8_t length[65536];                /* of the opcodes that have a step */

static uint32_t mix(const uint16_t *word, int words) {
    uint32_t hash = word[0] * 0x9e3779b1u;
    for (int i = 1; i < words; i++) hash = (hash ^ word[i]) * 0x85ebca6bu, hash ^= hash >> 15;
    return (hash ^ hash >> 13) & (SLOTS - 1);
}

void rr_cdi_steps_start(void) {
    static int done;
    if (done) return;
    done = 1;
    for (const rr_cdi_group *group = rr_cdi_groups; group->steps; group++)
        for (int i = 0; i < group->count; i++) {
            const rr_cdi_step *step = &group->steps[i];
            uint32_t at = mix(step->word, step->words);
            while (slot[at]) at = (at + 1) & (SLOTS - 1);
            slot[at] = step;
            length[step->word[0]] = step->words;
        }
}

static void seen(const m68k *c, const uint8_t *code);
static int interpreted_only;

void rr_cdi_reference(void) { interpreted_only = 1; }
int rr_cdi_interpreted_only(void) { return interpreted_only; }

const rr_cdi_step *rr_cdi_find(const m68k *c) {
    const uint8_t *code = rr_cdi_code(c->bus.ctx, c->ipc);
    const int words = interpreted_only ? 0 : length[c->ir];
    if (code && words) {
        uint16_t word[5] = {c->ir};
        for (int i = 1; i < words; i++) word[i] = (uint16_t)(code[2 * i] << 8 | code[2 * i + 1]);
        for (uint32_t at = mix(word, words); slot[at]; at = (at + 1) & (SLOTS - 1))
            if (slot[at]->words == words && !memcmp(slot[at]->word, word, (size_t)words * 2)) return slot[at];
    }
    seen(c, code);
    return NULL;
}

/* ---- the player's own hints ---- */

void (*rr_cdi_recorder)(const uint8_t *code, unsigned size);

/* After the instruction ran: the words it fetched. One whose code is no longer there (it wrote over itself) is not told. */
void rr_cdi_record(const m68k *c, int words) {
    const uint8_t *code = rr_cdi_code(c->bus.ctx, c->ipc);
    if (code && words > 0 && words <= 5 && (code[0] << 8 | code[1]) == c->ir) rr_cdi_recorder(code, (unsigned)words * 2);
}

/* ---- the record ---- */

#define RECORD (1 << 18)
typedef struct { uint16_t word[5]; uint8_t used; } record_row;
static record_row *record;
static int record_count;

int rr_cdi_observe_write(FILE *f) {
    if (!record) return 0;
    for (int i = 0; i < RECORD; i++)
        if (record[i].used)
            fprintf(f, "%04x %04x %04x %04x %04x\n", record[i].word[0], record[i].word[1], record[i].word[2], record[i].word[3], record[i].word[4]);
    return !ferror(f);
}

/* The places: found again by their first 16 bytes. The table is full long before the list of a real route. */
#define PLACES (1 << 15)
typedef struct { uint8_t code[RR_PLACE]; } place_row;
static place_row *place;
static int *place_slot, place_count;

void rr_cdi_observe(void) {
    record = calloc(RECORD, sizeof *record);
    place = calloc(PLACES, sizeof *place);
    place_slot = calloc(4 * PLACES, sizeof *place_slot);
}

int rr_cdi_places_write(FILE *f) {
    return place && fwrite(place, sizeof *place, (size_t)place_count, f) == (size_t)place_count;
}

static void arrived(const m68k *c, const uint8_t *code) {
    static uint32_t before;
    static int run;
    const uint32_t step = c->ipc - before;
    before = c->ipc;
    if (step >= 2 && step <= 10 && ++run < RR_PLACE_EVERY) return;
    run = 0;
    if (!place || !place_slot || place_count == PLACES) return;
    uint64_t half[2];
    const uint32_t room = rr_cdi_code_room(c->ipc);
    if (room < sizeof half) return;
    memcpy(half, code, sizeof half);
    uint32_t at = (uint32_t)((half[0] ^ half[1] * 0xc2b2ae3d27d4eb4full) * 0x9e3779b97f4a7c15ull >> 47) & (4 * PLACES - 1);
    for (; place_slot[at]; at = (at + 1) & (4 * PLACES - 1))
        if (!memcmp(place[place_slot[at] - 1].code, code, sizeof half)) return;
    memcpy(place[place_count].code, code, room < RR_PLACE ? room : RR_PLACE);
    place_slot[at] = ++place_count;
}

/* All five words are kept: the converter, which knows the length, cuts them. */
static void seen(const m68k *c, const uint8_t *code) {
    if (!record || !code) return;
    arrived(c, code);
    if (record_count > RECORD / 2) return;
    uint16_t word[5] = {c->ir};
    for (int i = 1; i < 5; i++) word[i] = (uint16_t)(code[2 * i] << 8 | code[2 * i + 1]);
    uint32_t at = mix(word, 5) & (RECORD - 1);
    while (record[at].used) {
        if (!memcmp(record[at].word, word, sizeof word)) return;
        at = (at + 1) & (RECORD - 1);
    }
    memcpy(record[at].word, word, sizeof word);
    record[at].used = 1;
    record_count++;
}
