/* See arcade_hints.h. MIT, Retro-Recomp. Nothing is noted during a frame: the board keeps its rows, and one walk at the end gives them to the recorder. */
#include "arcade_hints.h"
#include "arcade_core.h"
#include "runtime_feedback.h"

_Static_assert(ARCADE_HINT_ROM == RR_FB_CPS1_ROM && ARCADE_HINT_PLACE == RR_FB_CPS1_RAM && ARCADE_HINT_SOUND_RAM == RR_FB_CPS1_Z80, "the arcade places keep their numbers");

static bool always, allowed = true, on;

static void follow(void)
{
    const ArcadeBoard *board = arcade_machine();
    const bool wanted = always || (allowed && board->each_observed && rr_feedback_enabled());
    if (wanted == on) return;
    on = wanted;
    if (board->observe) board->observe(on);
}
void arcade_hints_begin(bool diagnostics)
{
    const ArcadeBoard *board = arcade_machine();
    always = diagnostics; allowed = true; on = false;
    if (board->observe) board->observe(false);          /* a board starts observing or not: both begin from here */
    follow();
}
void arcade_hints_frame(void) { follow(); }
void arcade_hints_side_effects(bool allow) { allowed = allow; follow(); }

static void note(int processor, int kind, uint32_t address, uint32_t region, const uint8_t *bytes, unsigned length)
{
    if (processor < 0 || processor >= ARCADE_CPUS || region > 0xffffff) return;
    rr_feedback_note((unsigned)kind, address, (uint32_t)processor << 24 | region, bytes, length);
}
void arcade_hints_keep(void)
{
    const ArcadeBoard *board = arcade_machine();
    if (board->each_observed && rr_feedback_enabled()) board->each_observed(note);
}
