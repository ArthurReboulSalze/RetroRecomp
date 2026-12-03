/* The instructions a board's 68000 ran without a native step, gathered for the next pass of a conversion. MIT, Retro-Recomp.
 *
 * A board keeps one store per CPU and calls rr_board_observe from its note_interpreted hook. The store is bounded and needs no allocation: the caller
 * gives the rows. What does not fit is counted, never forgotten silently; so is code the board places nowhere. */
#ifndef RR_M68000_BOARD_OBSERVE_H
#define RR_M68000_BOARD_OBSERVE_H
#include <stdio.h>
#include "m68000_board_instance.h"
#ifdef __cplusplus
extern "C" {
#endif
#define RR_OBSERVED_WORDS 5             /* the longest instruction of the 68000 */
typedef struct {
    uint32_t region,offset;             /* region 0: a free row */
    uint16_t words[RR_OBSERVED_WORDS];
    uint8_t count;
    uint64_t times;
} RrObservedRow;
typedef struct {
    RrObservedRow *rows;
    unsigned capacity,used;             /* capacity: a power of two; at most three quarters are used */
    uint64_t not_kept;                  /* runs of instructions the full store has no row for */
    uint64_t nowhere;                   /* runs of instructions code_location does not know */
} RrObserved;

void rr_observed_init(RrObserved *store,RrObservedRow *rows,unsigned capacity);
/* The two functions are the instance's own (rr_bd0_code_location, rr_bd0_live_word). */
void rr_board_observe(RrObserved *store,uint32_t pc,int (*location)(uint32_t,RrBoardCode*),int (*live_word)(uint32_t,uint16_t*));
/* One JSON object: {"rows":[{"region":n,"offset":n,"words":"4e71","times":n},...],"not_kept":n,"nowhere":n}, rows sorted by region, offset and words:
 * the document retrorecomp.m68000_boards.observed_rows reads. */
void rr_observed_write(const RrObserved *store,FILE *file);
/* Every row of the regions first to last, in the store's own order: its words as bytes, high byte first (2 to 10). */
void rr_observed_each(const RrObserved *store,uint32_t first,uint32_t last,void (*row)(void *context,uint32_t region,uint32_t offset,const uint8_t *bytes,unsigned length),void *context);
#ifdef __cplusplus
}
#endif
#endif
