/* Test of rr_drive_rules.h: exits with 0 when all is right, prints what is wrong. */
#include "psxr_drive.h"

#include <stdio.h>
#include <string.h>

static int failures;

static void check(int right, const char *what)
{
    if (!right) {
        printf("WRONG: %s\n", what);
        failures++;
    }
}

/* ---- A small drive of the test's own ---------------------------------------------------------------
 * A buffer of eight, a sector every 225,792 cycles, one INT1 at a time. The INT3 of commands is not modelled.
 * The time of a seek is any figure: only its being there matters. */
#define PERIOD 225792
#define SEEK (3 * PERIOD)
#define SLOTS 8
#define NEVER INT64_MAX

/* What stands in for a rule, to see that the test notices when it is missing. */
enum { OURS, ALWAYS_ANEW, NO_DELAY };

typedef struct {
    int without;
    int64_t now, sector_at, tell_at, acked_at;
    int reading, target_set, interrupt, have_told;
    int32_t target, told, last_received, from_disc;
    int32_t waiting[SLOTS];
    int count;               /* sectors in `waiting`, not told yet */
    int lost, restarts, most;
    int64_t told_at;
} Drive;

static void drive_init(Drive *d, int without)
{
    memset(d, 0, sizeof *d);
    d->without = without;
    d->sector_at = d->tell_at = NEVER;
    d->acked_at = -PERIOD;
}

static int64_t delay_of(const Drive *d)
{
    return d->without == NO_DELAY ? 0 : (int64_t)rr_drive_next_sector_delay();
}

static void drive_plan_tell(Drive *d)
{
    if (d->interrupt || d->count == 0 || d->tell_at != NEVER)
        return;
    d->tell_at = d->acked_at + delay_of(d);
    if (d->tell_at < d->now)
        d->tell_at = d->now;
}

static void drive_drop_oldest(Drive *d)
{
    d->count--;
    memmove(d->waiting, d->waiting + 1, (size_t)d->count * sizeof d->waiting[0]);
}

static void drive_run_to(Drive *d, int64_t until)
{
    for (;;) {
        int64_t at = d->sector_at < d->tell_at ? d->sector_at : d->tell_at;
        if (at > until)
            break;
        d->now = at;
        if (at == d->tell_at) {
            d->tell_at = NEVER;
            d->told = d->waiting[0];
            d->told_at = at;
            d->have_told = d->interrupt = 1;
            drive_drop_oldest(d);
        } else {
            if (d->count + d->have_told == SLOTS) {
                drive_drop_oldest(d);
                d->lost++;
            }
            d->waiting[d->count++] = d->from_disc;
            if (d->count + d->have_told > d->most)
                d->most = d->count + d->have_told;
            d->last_received = d->from_disc++;
            d->sector_at += PERIOD;
            drive_plan_tell(d);
        }
    }
    d->now = until;
}

static void spend(Drive *d, int64_t cycles) { drive_run_to(d, d->now + cycles); }

/* 0 when no interrupt comes. */
static int wait_sector(Drive *d)
{
    int64_t limit = d->now + SEEK + 20 * (int64_t)PERIOD;
    while (!d->interrupt) {
        int64_t at = d->sector_at < d->tell_at ? d->sector_at : d->tell_at;
        if (at > limit)
            return 0;
        drive_run_to(d, at);
    }
    return 1;
}

static void acknowledge(Drive *d)
{
    d->interrupt = 0;
    d->acked_at = d->now;
    drive_plan_tell(d);
}

/* BFRD: the sector of the last INT1, or -1 when the buffer no longer has it. */
static int32_t request(const Drive *d) { return d->have_told ? d->told : -1; }

static void setloc(Drive *d, int32_t sector)
{
    d->target = sector;
    d->target_set = 1;
}

static void readn(Drive *d)
{
    int32_t next = d->interrupt ? d->told : d->count ? d->waiting[0] : d->from_disc;
    int goes_on = rr_drive_read_goes_on(d->reading, d->target_set, d->target, next);
    if (d->without == ALWAYS_ANEW && d->target_set)
        goes_on = 0;
    if (!goes_on) {
        d->from_disc = d->target_set ? d->target : d->last_received;
        d->count = d->have_told = d->interrupt = 0;
        d->tell_at = NEVER;
        d->sector_at = d->now + SEEK + PERIOD;
        d->reading = 1;
        d->restarts++;
    }
    d->target_set = 0;
}

static void pause_drive(Drive *d)
{
    d->reading = 0;
    d->sector_at = d->tell_at = NEVER;
    d->count = d->interrupt = 0;
}

/* ---- Programs that read a file ---------------------------------------------------------------------- */
#define FILE_AT 1000
#define FILE_SECTORS 200
#define COPY (512 * 40) /* a sector by DMA, dmachannels.md "DMA Transfer Rates" */

typedef struct {
    int each;    /* Setloc of the next one and ReadN again for every sector */
    int before;  /* those two are sent before the data is asked for */
    int late;    /* every 20th sector, the game is busy for five periods and a half */
} Way;

/* One sector the way a game takes it: acknowledge, and only then the request and the copy. */
static int32_t take(Drive *d, const Way *w, int32_t following)
{
    int32_t got;
    if (!wait_sector(d))
        return -2;
    spend(d, 500);
    acknowledge(d);
    if (w->each && w->before) {
        setloc(d, following);
        readn(d);
    }
    spend(d, RR_DRIVE_COPY_CYCLES); /* the slowest run of rule 1 */
    got = request(d);
    spend(d, COPY);
    if (w->each && !w->before) {
        spend(d, 4000);
        setloc(d, following);
        readn(d);
    }
    return got;
}

typedef struct {
    int right, restarts, lost, most;
    int64_t last_told;
} Outcome;

static Outcome read_file(Way w, int without)
{
    Drive d;
    Outcome o;
    int i;
    drive_init(&d, without);
    o.right = 0;
    setloc(&d, FILE_AT);
    readn(&d);
    for (i = 0; i < FILE_SECTORS; i++) {
        o.right += take(&d, &w, FILE_AT + i + 1) == FILE_AT + i;
        if (w.late && i % 20 == 10)
            spend(&d, 5 * PERIOD + PERIOD / 2);
    }
    o.restarts = d.restarts;
    o.lost = d.lost;
    o.most = d.most;
    o.last_told = d.told_at;
    return o;
}

static int as_plain(Outcome o, Outcome plain)
{
    return o.right == FILE_SECTORS && o.lost == 0 && o.restarts == 1 && o.last_told <= plain.last_told;
}

static void test_delay(void)
{
    const int64_t delay = rr_drive_next_sector_delay();
    const Way late = { 0, 0, 1 };
    Outcome o;
    printf("rule 1: %d instructions, %d accesses, %d cycles from ROM, %d from RAM; the delay is %d\n",
           RR_DRIVE_COPY_INSTRUCTIONS, RR_DRIVE_COPY_ACCESSES, RR_DRIVE_COPY_CYCLES,
           RR_DRIVE_COPY_INSTRUCTIONS * 7 + RR_DRIVE_COPY_ACCESSES * RR_DRIVE_ACCESS_CYCLES, (int)delay);
    check(delay > RR_DRIVE_COPY_CYCLES, "the delay covers the slowest run up to the copy");
    check(delay * 50 < PERIOD, "the delay is under a fiftieth of a double speed sector");
    o = read_file(late, OURS);
    check(o.most >= 5, "the late game leaves sectors waiting");
    check(o.right == FILE_SECTORS && o.lost == 0, "a late game copies each sector once, in order");
    o = read_file(late, NO_DELAY);
    check(o.right < FILE_SECTORS, "control: without the delay a late game copies a wrong sector");
}

static void test_read(void)
{
    static const Way ways[] = { { 1, 0, 0 }, { 1, 1, 0 }, { 1, 0, 1 }, { 1, 1, 1 }, { 0, 0, 1 } };
    static const char *const names[] = {
        "Setloc and ReadN after each copy", "Setloc and ReadN before each copy",
        "the same after each copy, late", "the same before each copy, late", "one ReadN, late",
    };
    const Way plain_way = { 0, 0, 0 };
    const Way once = { 0, 0, 0 };
    const Outcome plain = read_file(plain_way, OURS);
    Drive d;
    int i;

    check(plain.right == FILE_SECTORS && plain.restarts == 1, "a plain read");
    for (i = 0; i < 5; i++) {
        const Outcome o = read_file(ways[i], OURS);
        printf("rule 2: %s: %d right of %d, starts: %d, last told at %+d cycles of a plain read\n", names[i],
               o.right, FILE_SECTORS, o.restarts, (int)(o.last_told - plain.last_told));
        check(as_plain(o, plain), names[i]);
    }
    check(!as_plain(read_file(ways[0], ALWAYS_ANEW), plain), "control: always anew, after the copy, is slower");
    check(read_file(ways[1], ALWAYS_ANEW).right < FILE_SECTORS, "control: always anew, before the copy, loses");

    /* A jump elsewhere, then back to a sector already read, then to the one just told. */
    drive_init(&d, OURS);
    setloc(&d, 50);
    readn(&d);
    for (i = 0; i < 10; i++)
        check(take(&d, &once, 0) == 50 + i, "the sectors before the jump");
    setloc(&d, 5000);
    check(take(&d, &once, 0) == 60, "a Setloc alone does not redirect the read");
    readn(&d);
    check(d.restarts == 2 && d.count == 0, "a jump elsewhere starts anew, buffer emptied");
    for (i = 0; i < 10; i++)
        check(take(&d, &once, 0) == 5000 + i, "the sectors after the jump elsewhere");
    spend(&d, 3 * PERIOD); /* with sectors waiting: none of them may be told after the jump */
    setloc(&d, 5003);
    readn(&d);
    check(d.restarts == 3, "a jump back starts anew");
    for (i = 0; i < 10; i++)
        check(take(&d, &once, 0) == 5003 + i, "the sectors after the jump back");
    setloc(&d, 5012);
    readn(&d);
    check(d.restarts == 4 && take(&d, &once, 0) == 5012, "the sector just told, asked again, comes again");

    /* A jump to a sector that waits in the buffer behind the next one is a jump. */
    spend(&d, 3 * PERIOD);
    acknowledge(&d);
    setloc(&d, 5015);
    readn(&d);
    check(d.restarts == 5 && take(&d, &once, 0) == 5015, "a jump over a waiting sector starts anew");

    /* ReadN alone goes on, and the Setloc processed before does not count again. */
    readn(&d);
    check(d.restarts == 5 && take(&d, &once, 0) == 5016, "ReadN without a Setloc goes on");

    /* No read going on: always anew, even at the place where the drive stopped. */
    pause_drive(&d);
    setloc(&d, 5017);
    readn(&d);
    check(d.restarts == 6 && take(&d, &once, 0) == 5017, "a Setloc of the next one after a Pause starts anew");
    pause_drive(&d);
    readn(&d);
    check(d.restarts == 7 && take(&d, &once, 0) == 5017, "ReadN after a Pause gives the last sector again");
    /* The same target asked twice while the drive still seeks: one seek. */
    setloc(&d, 300);
    readn(&d);
    spend(&d, PERIOD);
    setloc(&d, 300);
    readn(&d);
    check(d.restarts == 8 && take(&d, &once, 0) == 300, "the same target asked during its seek");

    check(rr_drive_read_goes_on(0, 0, 7, 7) == 0 && rr_drive_read_goes_on(0, 1, 7, 7) == 0
              && rr_drive_read_goes_on(1, 0, 7, 8) == 1 && rr_drive_read_goes_on(1, 1, 7, 8) == 0
              && rr_drive_read_goes_on(1, 1, 9, 8) == 0 && rr_drive_read_goes_on(1, 1, 8, 8) == 1
              && rr_drive_read_goes_on(2, 4, -150, -150) == 1,
          "the answers of rule 2, one by one");
}

/* The table of psxr_drive.h, written out by hand: a column for each command 00h..1Fh.
 * D dropped and K kept by the document; d dropped and k kept by our rule. */
static const struct { uint8_t waiting; const char *answers; } TABLE[] = {
    /*        0123456789ABCDEF0123456789ABCDEF */
    { 0x07, "kkkdddddddDkkkkkkkdkkddkkkdddddk" },
    { 0x08, "kkkddddddDDkkkDkkkdkkddkkkdddddk" },
    { 0x09, "kkkdddddKKDkkkKkkkdkkKdkkkdddddk" },
    { 0x0A, "kkkdddddddKkkkkkkkdkkddkkkdddddk" },
    { 0x12, "kkkdddddddDkkkkkkkdkkddkkkdddddk" },
    { 0x15, "kkkdddddddDkkkkkkkdkkddkkkdddddk" },
    { 0x16, "kkkdddddddDkkkkkkkdkkddkkkdddddk" },
    { 0x1A, "kkkdddddddDkkkkkkkdkkddkkkdddddk" },
    { 0x1D, "kkkdddddddDkkkkkkkdkkddkkkdddddk" },
    { 0x1E, "kkkdddddddDkkkkkkkdkkddkkkdddddk" },
};
#define ROWS ((int)(sizeof TABLE / sizeof TABLE[0]))

static void test_answers(void)
{
    int waiting, command, row, settled = 0;
    for (waiting = 0; waiting < 256; waiting++) {
        const char *answers = NULL;
        for (row = 0; row < ROWS; row++)
            if (TABLE[row].waiting == waiting)
                answers = TABLE[row].answers;
        check(!answers || strlen(answers) == 32, "a row of the table has 32 columns");
        for (command = 0; command < 256; command++) {
            const char c = answers && command < 32 ? answers[command] : 'k';
            const int expected = c == 'D' || c == 'd';
            settled += c == 'D' || c == 'K';
            if (rr_drive_drops_answer((uint8_t)waiting, (uint8_t)command) != expected) {
                printf("WRONG: waiting %02Xh, command %02Xh: not %d\n", waiting, command, expected);
                failures++;
            }
        }
    }
    printf("rule 3: 65536 pairs, %d of them settled by the document\n", settled);

    /* The need: Pause, then Setmode, Setloc and ReadN without waiting for its INT2. */
    check(!rr_drive_drops_answer(0x09, 0x0E) && !rr_drive_drops_answer(0x09, 0x02)
              && rr_drive_drops_answer(0x09, 0x06) && rr_drive_drops_answer(0x09, 0x1B),
          "the Pause's answer is dropped by the read that follows");
}

int main(void)
{
    test_delay();
    test_read();
    test_answers();
    if (failures)
        printf("%d wrong\n", failures);
    else
        printf("all right\n");
    return failures != 0;
}
