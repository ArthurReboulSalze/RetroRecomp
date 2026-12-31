# SH-2 (Hitachi SH7604)

The SH-2 is a 32-bit RISC processor with 16-bit instructions, a delay slot after its branches, a 4 KiB cache and a set of on-chip
modules: interrupt controller, DMA controller, timers and a divider. This page holds what the project knows about it across the
machines that use it, each point with the file, test or commit that shows it. What one machine does with it stays on that machine's page.

## Contents

1. [Used by](#1-used-by)
2. [Core and upstream](#2-core-and-upstream)
3. [How code is found and translated](#3-how-code-is-found-and-translated)
4. [What stays interpreted, and why](#4-what-stays-interpreted-and-why)
5. [Semantics and timing](#5-semantics-and-timing)
6. [Tests and what they show](#6-tests-and-what-they-show)

## 1. Used by

| Machine | SH-2 | Status | Page |
|---|---|---|---|
| Sega 32X | two SH7604 (master and slave) sharing memory | supported | [SEGA_32X.md](SEGA_32X.md) |
| Sega Saturn | two SH7604 | experimental, from 1.20.0 | [SEGA_SATURN.md](SEGA_SATURN.md) |

The chain knows no machine: a board gives it its memory and a device function.

## 2. Core and upstream

- **The core** is [mstan/sh2-recomp-core](https://github.com/mstan/sh2-recomp-core) (MIT), fetched file by file at a pinned
  revision, each file checked by size and SHA-256, then staged with our anchored edits (`retrorecomp/sh2_core.py`,
  [licenses/sh2-recomp-core.md](../licenses/sh2-recomp-core.md)). It gives the decoder, the operations of each instruction, the
  interpreter and the models of the cache and the on-chip registers. An edit whose text has moved upstream refuses the source.
- **Not taken from it:** its DMA transfers (ours are in `native/sh2_chain/sh2_onchip.c`, with the 16-byte units) and its two code
  generators. The native runs are written by our chain, `retrorecomp/sh2_chain.py`, with its runtime in
  `native/sh2_chain/sh2_runtime.c`. All of it entered the repository on 2 December 2026 (`e2298b34`).

## 3. How code is found and translated

- **A native run** is a straight sequence of instructions that can be entered at any of them.
- **Fetch check:** the bytes the CPU really fetches through the cache model are compared, a cache line at a time, with the words the run
  was made from.
- **Where runs live:** code run from the cartridge or the SDRAM, through the cache or around it, and from the cache's data array can
  have native runs, one set for each view. Around the cache, a run takes one instruction at a time.
- **Code that changes:** an address may hold several runs. When the words in place are not those of the run that was entered, the run
  whose words fill the line is taken, else the interpreter.
- **Waits:** a device may ask the CPU to wait, so that two processors are ordered without a thread. The instruction keeps its word and
  what it has already read.

## 4. What stays interpreted, and why

- **Changed words:** an instruction whose fetched words differ from every run made for its address goes to the interpreter, and is
  counted.
- **A branch in a delay slot** is left to the interpreter
  (`tests/test_sh2_chain.py`, `test_a_branch_in_a_slot_is_left_to_the_interpreter`).

How much a machine interprets, per game, is on its own page.

## 5. Semantics and timing

**Our edits to the core** follow the Hitachi SH-1/SH-2 Programming Manual (3 September 1996) and the SH7604 Hardware Manual (revision
4.0), as written in `retrorecomp/sh2_core.py`:

- the five instructions the pinned core does not decode (`CMP/STR`, `ADDV`, `SUBV`, `NEGC`, `TRAPA`) and the entry of an exception;
- `MAC.W` with the S bit: an overflow also sets the lowest bit of `MACH` (Programming Manual, 6.31). This one is our reading of the
  manual: no other model and no console have checked it;
- `MAC.L` with the S bit is left as the core has it, which keeps the lower 48 bits of the accumulator, as the manual says;
- `RTE` keeps its first long when the second one has to wait, as `MAC` does;
- `TAS.B` reads around the cache and refuses what is not memory (Hardware Manual, 8.4.4 and table 4.6): a semaphore shared by two CPUs
  needs it.

**On the chip** (`native/sh2_chain/sh2_onchip.c`, from the hardware manual, `30b99cc7`):

- **Modelled:**
  - the interrupt controller with its priorities and vectors;
  - the DMA controller: two channels, every unit size, both bus modes, requests by level or by edge;
  - the free-running timer, the watchdog and interval timer, the refresh timer and the divider, with their interrupts;
  - the address errors of a wrong access size;
  - the user break controller's registers, which keep their words as storage, as the manual says (`785c13e6`). No break is made.
  - An access to a register that nothing models is counted.
  - During a DMA burst the CPU waits, where a real one may go on from its cache.
- **Not modelled:** NMI, user breaks, external interrupt vectors, receiving or interrupting through the serial interface, and
  single-address DMA.

**Two points settled on the Saturn's engine** (it uses the core's own DMA controller; patches 30 to 32 of `native/saturn_machine/patches`, `ca562173a`, each with a test
that fails without it):

- **16-byte DMA units** (`CHCR` TS 3): four long reads then four long writes, the count in longs, the source going up whatever its mode says, and a last unit with fewer
  than four longs left writes only those (Hardware Manual, 9.2.3, 9.2.4 and figure 9.52). Radiant Silvergun copies this way as soon as its addresses and length allow it.
- **Standby** (`SBYCR` bit 7, then `SLEEP`) initializes the free-running timer, the two DMA channel controls, the DMA operation register and the serial unit; the interrupt
  controller keeps its registers (Hardware Manual, table 14.3). The Saturn's firmware changes the clock this way: a timer capture kept from before came back as an endless interrupt.

**Timing:** the wait states and the cache refill times are placeholders. No SH-2 timing has been measured.

### Two SH-2 that share memory

- **Order.** An access to shared memory is made in the order of its own clock, the first CPU before the second at the same one; the CPU that
  is ahead waits (`bbacb749`). Only what really leaves the CPU counts: a read that hits the cache is nobody else's business. The result then does not depend on
  how the two are cut into slices (`tools/s32x_board_selftest.py`: a word that both take without asking).
- **`TAS.B` holds the bus from its read to its write** (Hardware Manual). Let the other CPU in between and both take the lock: Doom on the 32X stopped for good, while native
  code and interpreters, which shared the mistake, agreed on every frame. MAME's pictures showed it. The self-test now counts what two CPUs add under one lock.
- **Not modelled:** the bus itself. An access costs the same whether or not the other CPU is on the bus.

**Their caches are not coherent, and games rely on it.** Both processors of Virtua Fighter Remix (Saturn) keep their matrix stack at the same addresses at the same time, each behind its cache. An engine whose native code reads the memory without the
cache mixes the two: a whole fighter went off the screen, about one picture in a hundred. Shown on 29 December 2026: the engine's interpreter, with the caches, loses none on 4,401 drawing lists, and 5 on 1,314 with the data cache taken out.
MAME 0.289, looked at from outside, loses them too. The Saturn gives the second processor its own copy of the words, by game (`56-own-words.patch`, `retrorecomp/saturn_words.py`, test `tests/shared_words.c` in the patch).
Keeping one line, or the data lines alone, in a model of the cache was tried and is worse: code and data share its lines, and what leaves it, and when, matters. The way to find such words: count, in an interpreter with the caches, the reads whose
answer is not the memory's.

### Waiting is most of the work

On routes of 3,600 frames of three 32X games, 41 to 91 % of the instructions of one SH-2 are waits. They take four forms: a register counted down (`DT` and `BF`, or `TST`, `BF/S` and
`ADD #-1`), a branch to itself until an interrupt, a loop that reads one shared word until it changes, and the same with a cached word. `e36d3135` jumps them
with the clocks, counts and reads of the loop run turn by turn:

- a count-down goes straight to the next event, once one whole turn has shown that its code costs nothing more than its instructions;
- a program that comes back to the same branch with the same registers, has written nothing and has read at most one shared word since, will do the same again: it goes to the next event, or is parked until the other CPU is
  about to write that word. A turn may be a small loop or a larger one around it: what is compared is the whole turn, never the shape of the code.

Traps, each kept as a known mistake in `tools/s32x_join_selftest.py` or `tools/s32x_board_selftest.py`:

- the other CPU may write the word while the waiting one is ahead of it in time;
- when a slice ends between the read and the branch, the word may have changed before the jump;
- an instruction that began before the end of a slice may reach its access after it. That access waits for the next slice, whatever the other CPU does: if it is made when the other is parked and left when it is not, what the
  board does between two slices comes before it or after it (`68343a21`; NBA Jam Tournament Edition, whose 68000 takes the bus just there, was refused by its conversion);
- the turn just made must be worth the next ones (`06c90830`): not when it fetched one of its code lines, as in a loop entered in its middle; not when the CPU stood still in it; and what is compared is every register, PR, GBR, VBR, MACH and MACL too.

## 6. Tests and what they show

**`tools/sh2_chain_selftest.py`** runs random programs side by side: in the interpreter, in the native runs, in both with a device that
answers WAIT at random, and once more with the state saved and loaded at each stop. After every slice it compares registers, states,
the cache with its replacement order, memory, the device accesses with their times, and the counts.
- **What the programs do:** rewrite their own code through both views of the cache, run code from the data array and around the cache,
  sleep, trap, take interrupts and address errors, and drive the DMA controller, the timers and the divider.
- **Two CPUs** that only talk through registers: the trace must not depend on how they are interleaved.
- **Needs a C compiler**, so the public CI does not run it. `tests/test_sh2_chain.py` checks the instruction table, the planner and the
  generated runs, and runs the short level when a toolchain is present. It does not run `--defects`.

**Known defects, kept as checks.** `--defects` puts each defect of the `DEFECTS` table back on a copy of the sources, and fails if
the checks miss one.

| # | Defect | Fixed in |
|---|---|---|
| 1 | an interrupt held over a retried (waiting) instruction is forgotten | `e2298b34` (the prototype was fixed before its first commit) |
| 2 | a held interrupt survives the jump to the next run | `e2298b34` |
| 3 | an instruction the interpreter began is finished by the native code of the old word | `e2298b34` |
| 4 | an entry no run knows is taken for a fault | `e2298b34` |
| 5 | `RTE` reads its first long twice | `e2298b34` |
| 6 | the slot of a rewritten branch leaves to the old target | `e2298b34` |
| 7 | a divider interrupt that was withdrawn is taken | between `30b99cc7` and `b11e0760` |
| 8 | `TAS.B` reads its byte in the cache | between `30b99cc7` and `b11e0760` |
| 9 | a version of the data array is taken without looking at its words | between `30b99cc7` and `b11e0760` |
| 10 | a version that waited is finished by another | between `30b99cc7` and `b11e0760` |
| 11 | a DMA unit that waited begins again | between `30b99cc7` and `b11e0760` |
| 12 | a loop that counts down is jumped one turn too far | `e36d3135` |
| 13 | the first turn of a loop is taken for a settled one | `e36d3135` |
| 14 | a jump goes past the next event | `e36d3135` |

Defects 1 to 6 were found by the SH-2 gate on 2 December 2026, 7 to 11 with the on-chip modules and the cache; 12 to 14 were written with the jumped waits, as mistakes the checks must see. A local run saw 14
of 14 at `e36d3135`; its log is not in the repository.

**The on-chip modules** have directed checks whose answers come from the hardware manual (`native/sh2_chain/sh2_onchip_checks.c`,
`30b99cc7`, extended in `785c13e6`). They cover:
- the interrupt priorities and vectors;
- the DMA controller;
- the free-running, watchdog, interval and refresh timers;
- the divider;
- the address errors;
- the user break registers kept as storage.

**What this shows, and what it does not.** The random programs show that the native code does what the interpreter does, not that
either is a real SH-2: both expand the same pinned operations. The directed checks follow the manual. Two independent sources were
planned and have **not run**, so no case count exists: another model's instruction bodies, and the SingleStepTests vectors. These cases
have been read and never run, so they stay open:
- `MAC.W` and `MAC.L` with the S bit;
- `BT/S` and `BF/S` not taken;
- `DIV1` with the same register as source and destination;
- the PC saved by `TRAPA` and by an illegal slot.

What a machine has run on real code (for the 32X, a replay of seven cartridges and the conversions' comparisons with their reference)
is on that machine's page.
