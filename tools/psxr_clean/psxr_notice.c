/* Test of psxr_notice.h: the table of inputs, then a small drive with a game. Exits with 0 when all is right.
 * Another header can be tried: -DRR_NOTICE_HEADER="\"spoiled/no_delay.h\"" */
#include <stdint.h>
#include <stdio.h>
#ifndef RR_NOTICE_HEADER
#define RR_NOTICE_HEADER "psxr_notice.h"
#endif
#include RR_NOTICE_HEADER

typedef unsigned long long ull;

static unsigned faults;

static int fault(void) { return ++faults <= 12; } /* the first ones are enough to read */

/* ---- 1. The table ---- */

static void table(void)
{
    static const uint64_t nows[] = { 1, 2, 40000, UINT64_C(0xFFFFFFFF), UINT64_C(0x100000000), UINT64_C(0x123456789ABC) };
    static const uint32_t delays[] = { 0, 1, 2000, 5000, UINT32_MAX };
    static const int flags[] = { 0, 1, 3, -1 }; /* any value but 0 means yes */
    static const int64_t offs[] = { -INT64_C(0x100000001), -5000, -1, 0, 1, 5000, INT64_C(0xFFFFFFFD), INT64_C(0xFFFFFFFE),
                                    INT64_C(0xFFFFFFFF), INT64_C(0x100000000), INT64_C(0x500000000) };
    const unsigned n_offs = sizeof offs / sizeof offs[0];
    unsigned n, d, o, w, p;

    for (n = 0; n < sizeof nows / sizeof nows[0]; n++)
        for (o = 0; o <= n_offs; o++) { /* the last turn: nothing planned */
            const uint64_t now = nows[n];
            const int none = o == n_offs;
            const int64_t off = none ? 0 : offs[o];
            uint64_t before, planned;
            uint32_t want, got;

            if (off < 0 && (uint64_t)-off >= now)
                continue; /* before the console started */
            before = none ? 0 : off < 0 ? now - (uint64_t)-off : now + (uint64_t)off;

            want = none ? 0xFFFFFFFFu : off <= 0 ? 0u : off > INT64_C(0xFFFFFFFE) ? 0xFFFFFFFEu : (uint32_t)off;
            got = rr_notice_wait(before, now);
            if (got != want && fault())
                printf("wait(planned %llu, now %llu) = %lu, not %lu\n", (ull)before, (ull)now, (unsigned long)got,
                       (unsigned long)want);

            for (w = 0; w < 4; w++)
                for (p = 0; p < 4; p++) {
                    const int waiting = flags[w], pending = flags[p];
                    const int tell = !none && off <= 0 && waiting != 0 && pending == 0;
                    const uint64_t after = (!none && off > 0 && waiting != 0 && pending == 0) ? before : 0;
                    int said;

                    planned = before;
                    said = rr_notice_due(&planned, now, waiting, pending);
                    if ((said != tell || planned != after) && fault())
                        printf("due(planned %llu, now %llu, waiting %d, pending %d) = %d, leaves %llu; not %d and %llu\n",
                               (ull)before, (ull)now, waiting, pending, said, (ull)planned, tell, (ull)after);

                    for (d = 0; d < sizeof delays / sizeof delays[0]; d++) {
                        const uint64_t plan = (waiting != 0 && pending == 0) ? now + delays[d] : 0;

                        planned = before;
                        rr_notice_acknowledged(&planned, now, delays[d], waiting, pending);
                        if (planned != plan && fault())
                            printf("acknowledged(planned %llu, now %llu, delay %lu, waiting %d, pending %d) leaves %llu, not "
                                   "%llu\n", (ull)before, (ull)now, (unsigned long)delays[d], waiting, pending, (ull)planned,
                                   (ull)plan);
                    }
                }
        }
}

/* ---- 2. The drive ---- */

#define PERIOD 225792u
#define SECTORS 60
#define NEVER UINT64_MAX

enum { ONCE, TWICE, PARTS, STYLES };                  /* how the game acknowledges */
enum { PROMPT, SOMETIMES_LATE, ALWAYS_LATE, HABITS }; /* and when */
enum { BY_WAIT, OFTEN, SLOW, PACES };                 /* when the runtime calls rr_notice_due */

static const char *const style_name[] = { "once", "twice", "in two parts" };
static const char *const habit_name[] = { "prompt", "sometimes late", "always late" };
static const char *const pace_name[] = { "by rr_notice_wait", "often", "slowly" };

static unsigned long seen_waited, seen_in_delay, seen_between_calls, seen_empty_writes, seen_overwritten;

static uint32_t seed; /* uneven steps: a multiplier of the form 4n+1 and an odd step go through all 32-bit values */
static uint32_t roll(uint32_t n)
{
    seed = seed * 12345677u + 1u;
    return (seed >> 8) % n;
}

static uint64_t least(uint64_t a, uint64_t b) { return a < b ? a : b; }

static void drive(int style, int habit, int pace, uint32_t delay, uint32_t answer_after)
{
    uint64_t now = 1, planned = 0;
    uint64_t next_sector = PERIOD, answer_at = PERIOD - 50, due_at = NEVER;
    uint64_t write_at[2] = { NEVER, NEVER };
    unsigned write_bits[2] = { 0, 0 };
    uint64_t last_write = 0, last_due = 0, answer_came = 0;
    const uint64_t end = (uint64_t)PERIOD * (SECTORS + 8);
    unsigned flag = 0; /* the interrupt type, HINTSTS bits 0-2 */
    int waiting = 0, waiting_id = 0, arrived = 0, last_told = 0;
    int answers_in_a_row = 0, data_interrupts = 0, i;
    int told[SECTORS + 1] = { 0 }, overwritten[SECTORS + 1] = { 0 };
    const unsigned faults_before = faults;

#define WHERE "  [acknowledges %s, %s; called %s; delay %lu; answer after %lu] at %llu: "
#define WHERE_ARGS style_name[style], habit_name[habit], pace_name[pace], (unsigned long)delay, (unsigned long)answer_after, \
                   (ull)now

    seed = 1;
    if (pace != BY_WAIT)
        due_at = 1;

    while (now < end) {
        /* The game's writes. Each clears the bits it names (HCLRCTL bits 0-2). */
        for (i = 0; i < 2; i++)
            if (write_at[i] == now) {
                write_at[i] = NEVER;
                if (flag == 0)
                    seen_empty_writes++;
                if (answer_came > last_due && planned != 0) {
                    seen_between_calls++; /* an answer came and went, and rr_notice_due never saw it */
                    answer_came = 0;
                }
                flag &= ~write_bits[i];
                last_write = now;
                rr_notice_acknowledged(&planned, now, delay, waiting, (int)flag);
                /* A command's answer in the delay; two in a row at most, commands take longer than that. */
                if (flag == 0 && waiting && answer_at == NEVER && answers_in_a_row < 2) {
                    answer_at = now + answer_after;
                    answers_in_a_row++;
                }
            }

        /* A command's answer: not before the flag is free. */
        if (answer_at <= now && flag == 0) {
            if (waiting && now - last_write < delay)
                seen_in_delay++;
            flag = 3;
            answer_at = NEVER;
            answer_came = now;
        }

        /* A sector arrives. One only can wait: a newer one takes its place ("Responses": one flag for INT1). */
        if (next_sector == now) {
            arrived++;
            if (flag == 0 && !waiting) {
                told[arrived]++;
                last_told = arrived;
                flag = 1;
                data_interrupts++;
            } else {
                if (waiting) {
                    overwritten[waiting_id]++;
                    seen_overwritten++;
                }
                waiting = 1;
                waiting_id = arrived;
            }
            next_sector = arrived < SECTORS ? now + PERIOD : NEVER;
            if (arrived % 4 == 0 && arrived < SECTORS && answer_at == NEVER)
                answer_at = next_sector - 50; /* so that a sector waits for a prompt game too */
        }

        /* The runtime asks. */
        if (pace == BY_WAIT) {
            const uint32_t w = rr_notice_wait(planned, now);
            due_at = w == UINT32_MAX ? NEVER : now + w;
        }
        if (due_at <= now) {
            const int may = waiting && flag == 0 && now - last_write >= delay;
            const int said = rr_notice_due(&planned, now, waiting, (int)flag);

            last_due = now;
            if (said) {
                if (!waiting) {
                    if (fault())
                        printf(WHERE "told, and no sector waits\n", WHERE_ARGS);
                } else {
                    if (flag != 0 && fault())
                        printf(WHERE "sector %d told on a pending INT%u\n", WHERE_ARGS, waiting_id, flag);
                    if (now - last_write < delay && fault())
                        printf(WHERE "sector %d told %llu cycles after the acknowledge\n", WHERE_ARGS, waiting_id,
                               (ull)(now - last_write));
                    if (waiting_id <= last_told && fault())
                        printf(WHERE "sector %d told after sector %d\n", WHERE_ARGS, waiting_id, last_told);
                    told[waiting_id]++;
                    last_told = waiting_id;
                    waiting = 0;
                    flag = 1;
                    data_interrupts++;
                    answers_in_a_row = 0;
                    seen_waited++;
                }
            } else {
                if (may && fault())
                    printf(WHERE "sector %d could be told and is not\n", WHERE_ARGS, waiting_id);
                if (rr_notice_wait(planned, now) == 0) {
                    if (fault())
                        printf(WHERE "not told, and asked to come back at once: turns in place\n", WHERE_ARGS);
                    return;
                }
            }
            due_at = pace == OFTEN ? now + 1 + roll(300) : pace == SLOW ? now + 1 + roll(3 * delay) : NEVER;
        }
        if (pace == BY_WAIT) {
            const uint32_t w = rr_notice_wait(planned, now);
            due_at = w == UINT32_MAX ? NEVER : now + w;
        }

        /* The game's routine starts, once the writes of the one before are done. */
        if (flag != 0 && write_at[0] == NEVER && write_at[1] == NEVER) {
            uint64_t at = now + 100;

            if (flag == 1 && habit == SOMETIMES_LATE && data_interrupts % 3 == 0)
                at = now + PERIOD + PERIOD / 4;
            if (flag == 1 && habit == ALWAYS_LATE)
                at = now + 2 * PERIOD + PERIOD / 2;
            write_at[0] = at;
            write_bits[0] = 7;
            if (style == TWICE) { /* the second one finds nothing, or an answer that has just come */
                write_at[1] = at + delay / 3;
                write_bits[1] = 7;
            } else if (style == PARTS) { /* INT3 goes through INT2; for INT1 the first part clears nothing */
                write_bits[0] = flag == 3 ? 1 : 6;
                write_at[1] = at + 40;
                write_bits[1] = 7;
            }
        }

        {
            uint64_t next = least(least(next_sector, due_at), least(write_at[0], write_at[1]));

            if (flag == 0)
                next = least(next, answer_at);
            now = next > now ? next : now + 1;
        }
    }

    now = end;
    for (i = 1; i <= SECTORS; i++) {
        if (told[i] + overwritten[i] != 1 && fault())
            printf(WHERE "sector %d told %d times, overwritten %d times\n", WHERE_ARGS, i, told[i], overwritten[i]);
        if (habit != ALWAYS_LATE && overwritten[i] && fault())
            printf(WHERE "sector %d overwritten, though the game keeps up\n", WHERE_ARGS, i);
    }
    if (told[SECTORS] != 1 && fault())
        printf(WHERE "the last sector was never told\n", WHERE_ARGS);
    if (faults != faults_before && faults <= 12)
        printf("  -- end of that drive --\n");
}

int main(void)
{
    static const uint32_t delays[] = { 1000, 2000, 5000, 12000 };
    unsigned in_table, drives = 0, d, a;
    int style, habit, pace;

    table();
    in_table = faults;
    faults = 0;

    for (d = 0; d < sizeof delays / sizeof delays[0]; d++) {
        const uint32_t answers[] = { 1, delays[d] / 4, delays[d] / 2, delays[d] - 1, delays[d], delays[d] + 1 };

        for (a = 0; a < sizeof answers / sizeof answers[0]; a++)
            for (style = 0; style < STYLES; style++)
                for (habit = 0; habit < HABITS; habit++)
                    for (pace = 0; pace < PACES; pace++) {
                        drive(style, habit, pace, delays[d], answers[a]);
                        drives++;
                    }
    }

    printf("%u drives: %lu sectors waited and were told, %lu answers came in the delay, %lu writes found another answer that "
           "came since the last call, %lu empty writes, %lu sectors overwritten by a newer one\n", drives, seen_waited,
           seen_in_delay, seen_between_calls, seen_empty_writes, seen_overwritten);
    /* A test that met none of these would prove nothing. */
    if (!seen_waited || !seen_in_delay || !seen_between_calls || !seen_empty_writes || !seen_overwritten) {
        printf("the drives missed a case they are there for\n");
        faults++;
    }
    printf("faults: %u in the table, %u in the drives\n", in_table, faults);
    return in_table + faults ? 1 : 0;
}
