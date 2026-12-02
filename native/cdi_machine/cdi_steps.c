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

const rr_cdi_step *rr_cdi_find(const m68k *c) {
    const uint8_t *code = rr_cdi_code(c->bus.ctx, c->ipc);
    const int words = length[c->ir];
    if (code && words) {
        uint16_t word[5] = {c->ir};
        for (int i = 1; i < words; i++) word[i] = (uint16_t)(code[2 * i] << 8 | code[2 * i + 1]);
        for (uint32_t at = mix(word, words); slot[at]; at = (at + 1) & (SLOTS - 1))
            if (slot[at]->words == words && !memcmp(slot[at]->word, word, (size_t)words * 2)) return slot[at];
    }
    seen(c, code);
    return NULL;
}

/* ---- the record ---- */

#define RECORD (1 << 18)
typedef struct { uint16_t word[5]; uint8_t used; } record_row;
static record_row *record;
static int record_count;
static char record_path[1024];

static void write_record(void) {
    FILE *f = fopen(record_path, "wb");
    if (!f) return;
    for (int i = 0; i < RECORD; i++)
        if (record[i].used)
            fprintf(f, "%04x %04x %04x %04x %04x\n", record[i].word[0], record[i].word[1], record[i].word[2], record[i].word[3], record[i].word[4]);
    fclose(f);
}

void rr_cdi_observe(const char *path) {
    snprintf(record_path, sizeof record_path, "%s", path);
    record = calloc(RECORD, sizeof *record);
    if (record) atexit(write_record);
}

int rr_cdi_observed(void) { return record_count; }

/* All five words are kept: the converter, which knows the length, cuts them. */
static void seen(const m68k *c, const uint8_t *code) {
    if (!record || !code || record_count > RECORD / 2) return;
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
