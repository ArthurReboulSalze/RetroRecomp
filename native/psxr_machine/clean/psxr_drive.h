/* Three rules of the PlayStation's disc drive, as functions without state.
 * Source: PSX-SPX only (the page and section are named at each rule). What is our choice, and not the
 * document's, is marked "Our choice". The reasons: docs/UPSTREAMS.md. */
#ifndef RR_DRIVE_RULES_H
#define RR_DRIVE_RULES_H

#include <stdint.h>

/* ---- 1. How long after the acknowledge the next waiting sector is told ----------------------------
 * cdromdrive.md, "CDROM Incoming Data / Buffer Overrun Timings": there is "a small delay between the
 * acknowledge and the next interrupt". No length is given.
 * Our choice, not a measured figure: the time of the instructions between the acknowledge and the start
 * of the copy, at the slowest cost the document gives, and a quarter more.
 *
 * Instructions: the register accesses listed in cdromdrive.md, "ReadN" ("After receiving INT1, the Kernel
 * does"), from the bank select to the DMA start, each written without sharing an address or a value:
 *   11 stores of 5 (address 2, value 2, store)                       55
 *    4 loads of 4 (address 2, load, load delay)                      16
 *   the masks of the two DMA registers read and written back          5
 *   one look at DRQSTS (address 2, load, delay, and, branch, delay)   7 */
#define RR_DRIVE_COPY_INSTRUCTIONS (55 + 16 + 5 + 7)
#define RR_DRIVE_COPY_ACCESSES (11 + 4 + 1)
/* One instruction from the BIOS ROM, 8 bits wide (memorycontrol.md: DEV2 = 0013243Fh, COM_DELAY's formula):
 * 9 cycles for the first byte, 8 for each of the three others. From uncached RAM it would be 7
 * (dmachannels.md, "DRAM Hyper Page mode"). */
#define RR_DRIVE_FETCH_CYCLES (9 + 3 * 8)
/* One byte of a drive register (DEV5 = 00020943h, COM_DELAY = 0000132Ch): 17, and up to 4 from uncached code.
 * The same is counted for the DMA registers, whose cost is not given. */
#define RR_DRIVE_ACCESS_CYCLES (17 + 4)
#define RR_DRIVE_COPY_CYCLES \
    (RR_DRIVE_COPY_INSTRUCTIONS * RR_DRIVE_FETCH_CYCLES + RR_DRIVE_COPY_ACCESSES * RR_DRIVE_ACCESS_CYCLES)

/* Processor cycles from the acknowledge of an INT1 to the INT1 of a sector that already waits. */
static inline uint32_t rr_drive_next_sector_delay(void)
{
    return (uint32_t)(RR_DRIVE_COPY_CYCLES + RR_DRIVE_COPY_CYCLES / 4);
}

/* ---- 2. ReadN or ReadS while the drive already reads -----------------------------------------------
 * `next` is, when the game sends the command, the first sector whose INT1 it has not acknowledged: the one of
 * an INT1 still pending, or else the oldest in the buffer not told yet, or else the next one off the disc.
 * Both numbers count sectors from the same origin.
 * 1: leave the buffer and the pace as they are. 0: start the read anew.
 * Either way the Setloc is processed once the Read is taken: the caller clears `target_set`. */
static inline int rr_drive_read_goes_on(int reading, int target_set, int32_t target, int32_t next)
{
    /* cdromdrive.md, "Setloc, Read, Pause": nothing to continue when no read is in progress. */
    if (!reading)
        return 0;
    /* Same section: without an unprocessed Setloc "it just continues reading". */
    if (!target_set)
        return 1;
    /* Same section: an unprocessed Setloc makes the Read seek. Our choice: a seek to the sector that comes
     * next has no distance to cover. The read would go on from that sector, as it already does. */
    return target == next;
}

/* ---- 3. A new command while the second answer of another is still to come ---------------------------
 * One bit for each command 00h..1Fh. */
#define RR_DRIVE_BIT(command) (UINT32_C(1) << (command))
/* cdromdrive.md, "Second Responses": the commands that give an INT2. */
#define RR_DRIVE_SECOND_ANSWER                                                                             \
    (RR_DRIVE_BIT(0x07) | RR_DRIVE_BIT(0x08) | RR_DRIVE_BIT(0x09) | RR_DRIVE_BIT(0x0A) | RR_DRIVE_BIT(0x12) \
     | RR_DRIVE_BIT(0x15) | RR_DRIVE_BIT(0x16) | RR_DRIVE_BIT(0x1A) | RR_DRIVE_BIT(0x1D) | RR_DRIVE_BIT(0x1E))
/* cdromdrive.md, "Data/Report Responses": the commands that give INT1s. */
#define RR_DRIVE_DATA_ANSWERS                                                                              \
    (RR_DRIVE_BIT(0x03) | RR_DRIVE_BIT(0x04) | RR_DRIVE_BIT(0x05) | RR_DRIVE_BIT(0x06) | RR_DRIVE_BIT(0x1B))
/* cdromdrive.md, "Reset": the controller starts again; it has no INT2 of its own. */
#define RR_DRIVE_RESET RR_DRIVE_BIT(0x1C)

static inline int rr_drive_in_set(uint32_t set, uint8_t command)
{
    return command < 0x20 && ((set >> command) & 1u) != 0;
}

/* 1: the INT2 of `waiting` is never given. 0: it comes at its time.
 * For a command the drive accepts: one it refuses (INT5) puts nothing in the place of the earlier one.
 * An answer that still comes only tells the end of its own command. What a later command has set stays: a Setloc
 * sent while a seek lasts is for the next command, and the end of the seek does not process it.
 * What the runtime does otherwise: it asks before it knows whether the command is accepted, so a refused one drops
 * the answer too, and it holds one late answer, so of a Pause then a Stop the second one's alone is given. */
static inline int rr_drive_drops_answer(uint8_t waiting, uint8_t command)
{
    if (!rr_drive_in_set(RR_DRIVE_SECOND_ANSWER, waiting))
        return 0; /* no second answer to drop */

    /* cdromdrive.md, "BUSYSTS flag": after a Pause, "Will not drop any of the two commands". */
    if (waiting == 0x09 && (command == 0x08 || command == 0x09 || command == 0x15))
        return 0;
    /* Same section: Setmode or Pause after a Stop "Will drop the second response of Stop()".
     * (The Pause falls under the rule below.) */
    if (waiting == 0x08 && command == 0x0E)
        return 1;
    /* "Init": a new Init is "silently dropped" while one is in progress; the first goes on. */
    if (waiting == 0x0A && command == 0x0A)
        return 0;

    /* Our choice for all the rest: a command with answers of its own after the INT3 (INT2 or INT1s) takes the
     * place of the earlier one, whose late INT2 would pass for an answer to the new one. A command that ends
     * with its INT3 leaves the earlier answer to come. */
    return rr_drive_in_set(RR_DRIVE_SECOND_ANSWER | RR_DRIVE_DATA_ANSWERS | RR_DRIVE_RESET, command);
}

#endif
