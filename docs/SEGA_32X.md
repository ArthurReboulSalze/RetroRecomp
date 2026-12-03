# Sega 32X

**Status: in development (experimental, developer only).** The profile `s32x` reads a Sega 32X cartridge and converts nothing yet;
it is offered in no installation. This page says what is in the repository, what is planned and what is left out. No game is claimed to run.

## 1. Scope

| Planned first | Left out of the first version |
|---|---|
| Cartridges (`.32x`, or a ZIP holding one), up to 4 MiB, NTSC and PAL, with battery RAM and serial EEPROM, three- and six-button pads | 32X discs (they also need the Mega-CD), the analogue stick of After Burner, cartridges that use the serial link between the two SH-2 |

The machine is a Mega Drive with an adapter: two SH-2 (SH7604) at 23 MHz with their cache, 256 KiB of SDRAM, two frame buffers and a video
chip that mixes its picture with the Mega Drive's pixel by pixel, PWM sound, and communication registers shared with the 68000.

### How a cartridge is recognised

By two headers, never by its name: the Mega Drive header at `$100`, then the module header at `$3C0`, which tells the adapter's boot where
the SH-2 program is in the cartridge, where it goes in SDRAM, its length, and the entry point and vector base of each SH-2. Each address must be possible.
The name in front of the module header is not checked: some cartridges write their title there. A `.32x` file without these headers is refused.

## 2. The planned route

- **The Mega Drive half** is the Mega Drive's own adapted runtime, used as it is.
- **The SH-2** are translated ahead of time to guarded native runs, with a counted interpreter fallback (section 3).
- **The 32X half** (registers, video chip, PWM, the order between the processors) is written here, after permissively licensed references (section 4).
- **The boot ROMs** of the adapter: a replacement written for this project, driven by the module header, is the default, so that no file is asked of the player. The player's own three files
  may be used later, checked by their hash; none is shipped or downloaded.

## 3. The SH-2 chain

In the repository since 2 December 2026 and used by no conversion yet. It knows no machine: a board gives its memory and a device function.

- **The core.** The operations, the interpreter and the models of the cache and on-chip registers come from the pinned
  [mstan/sh2-recomp-core](https://github.com/mstan/sh2-recomp-core) (MIT). Our edits, in `retrorecomp/sh2_core.py`, follow the Hitachi SH-1/SH-2 Programming Manual:
  five instructions it does not decode, the entry of an exception, the `MACH` bit that an overflowing `MAC.W` sets with the S bit, a `RTE` that can wait, and `TAS.B`, which
  reads around the cache (SH7604 Hardware Manual, 8.4.4).
- **On the chip** (`native/sh2_chain/sh2_onchip.c`, from the hardware manual). The interrupt controller with its priorities and vectors; the DMA controller with its two
  channels, every unit size, both bus modes and requests by level or edge; the free-running timer, the watchdog and interval timer, the refresh timer and the divider with their
  interrupts; the address errors of a wrong access size. An access to a register that nothing models is counted. Not modelled: NMI, user breaks, external interrupt vectors,
  receiving or interrupting through the serial interface, single address DMA. During a burst the CPU waits, where a real one may go on from its cache.
- **Native runs.** A run is a straight sequence of instructions, entered at any of them. The bytes the CPU really fetches, through the cache model, are compared with the
  words the run was made from, a cache line at a time; when they differ the interpreter takes the instruction and counts it. Code run from the cartridge or SDRAM,
  through the cache or around it, and from the cache's data array can have native runs; each view has its own. Around the cache they run one instruction at a time.
- **Waits.** A device may ask the CPU to wait, so that two processors can be ordered without a thread. The instruction keeps its word and what it has already read.

`tools/sh2_chain_selftest.py` runs random programs in the interpreter and in the native runs, with and without waits, and compares registers, states, the cache, memory, device
accesses and counts after every slice, the on-chip modules at work; with `--defects` it puts known defects back on a copy and must see each of them. **It shows that the native code does what the interpreter does, not that
either is a real SH-2**: both expand the same operations. The directed checks of the on-chip modules (`native/sh2_chain/sh2_onchip_checks.c`) are the part whose answers come from
the manual. Vectors from other models and measured timing are still to come; the wait states and refill times in it are placeholders.

A replay on seven cartridges, read in place (2 December 2026): their SH-2 routines, called one by one with made-up arguments, in the interpreter and in the native runs. **No game
is running there, and no interrupt is taken.** The runs were made from what the first 6,000 calls reached, then 12,000 calls were compared, the first 6,000 among them: no difference, with and without waits.
102.4 million instructions were native and 134,388 interpreted (0.13 %): 127,934 in Doom, 3,559 in Virtua Fighter, 2,895 in Metal Head, none in the four others. 102,324 of Doom's were at
addresses whose word was no longer the one the run was made from. The native code takes 181.2 bytes an instruction over 50,793 instructions, just above the 180 set as the limit; the largest cartridge is Virtua Fighter with
216.4 (a cartridge above 220 is to be reported).

## 4. The adapter

In the repository since 2 December 2026, joined to no Mega Drive and used by no conversion yet: `native/s32x_machine/s32x_board.c` and the boot of `retrorecomp/s32x_board.py`,
written after [ares (ISC), MAME's `mega32x.cpp` (BSD-3-Clause) and ChaotixRecompiled (MIT)](../licenses/s32x-machine.md).

- **Order.** Time is the SH-2's clock. The 68000 leads; each of its accesses first runs the two SH-2 up to it. An access of a SH-2 to a register, the palette or the frame buffer is applied
  only when no access of the other SH-2 and no event of the picture or the PWM can come before it. The result does not depend on how often the 68000 stops to run them (checked). Memory
  in SDRAM is ordered to 16 states only.
- **The boot** is two small SH-2 programs and a 68000 vector table, real code that our SH-2 run. The master sets the bus registers, clears SDRAM, copies the program the module header names, writes
  the cartridge's sum and `M_OK` to the communication ports, turns the cache on and starts; the slave answers `S_OK`.
- **The boot beside the player's own files.** On 2 December 2026 the three known files (CRC `5c12eae8`, `dd9c46b8`, `bfda1fe5`) were run on this board, read from outside the project, and only their effects
  were looked at: on the 33 cartridges tried, the two boots leave the same stacks, status, GBR, vector base,
  R14, bus and on-chip registers, communication ports, frame buffers and SDRAM when the master enters the cartridge's program (one more access counted on one cartridge, whose header names a source outside the cartridge).
  Two things we had wrong came from it: the stacks are fixed, not those of the vector tables, and a reset of the 68000 goes to the cartridge's table too. The sum is the one of the cartridge (from `$200` to the end in its header, nothing when the header's word is 0), not the header's word. Not compared: the refresh timer's own register, whose flag depends on the time. Not the same: the other general registers
  and PR, what the cache holds, the security check (the real master answers `SQER` and stops when the cartridge's start code is not the expected one; ours does not look), the 68000 code at `$C0`
  (ours is a plain return), and the time: the real start takes 4 to 38 million states with our placeholder waits, ours under 3 million. Both ran on our board with no 68000 program: this
  says that the two boots agree here, not that a real machine does the same.
- **The picture** gives each line in the three modes (packed, direct, run-length) and mixes it with a Mega Drive line, by the through bit, the priority bit and the backdrop.
- **The PWM** keeps one pair of samples a period, for the player to resample.

`tools/s32x_board_selftest.py` checks it on a cartridge written there; `--defects` puts six mistakes back on a copy and must see each. The answers are those of the references: **they do not prove a real 32X.**

Where the references disagree or say nothing, the choice made, to be settled by games or hardware:

| Question | Here | Otherwise |
|---|---|---|
| The screen shift register | the packed mode only, as ares | all three modes in MAME |
| The 68000's data port | two blocks of four words, as MAME; a word too many is lost and counted | one queue of eight in ares |
| The vertical interrupt of a SH-2 that did not clear it | ends with the blanking, as ares | kept in MAME |
| A frame buffer access while a swap waits, or by the side that does not own it | no effect, counted | not known |
| SDRAM, cartridge and frame buffer times, the palette's and the DRAM refresh's effect on `FEN` | a fixed cost, refresh left out | to be measured |
| The ROM-to-VRAM bit (`RV`) | both SH-2 wait | a real one goes on from its SDRAM and cache |
| The time of the start | a few hundred thousand states to 3 million | longer on the real one, not measured on hardware |

## 5. The five measures

| Measure | Today |
|---|---|
| Native code | none: nothing is converted |
| CPU fidelity | not measured in this repository |
| Hardware fidelity | not measured |
| Gameplay validation | none |
| Physical latency | not measured |

The interpreter fallback will be counted per processor: the 68000, the master SH-2, the slave SH-2 and the sound Z80, never added together.

## 6. In the project

| Area | Files |
|---|---|
| Profile | `retrorecomp/systems/sega_32x.py` |
| Cartridge reader | `retrorecomp/s32x.py` |
| SH-2 chain | `retrorecomp/sh2_core.py` (the pinned core), `retrorecomp/sh2_decode.py` (the instruction set as data), `retrorecomp/sh2_chain.py` (the native runs), `native/sh2_chain/` |
| The adapter | `native/s32x_machine/` (the board), `retrorecomp/s32x_board.py` (the boot) |
| Tests (no ROM) | `tests/test_s32x_profile.py`, `tests/test_sh2_chain.py`, `tests/test_s32x_board.py`, `tools/sh2_chain_selftest.py`, `tools/s32x_board_selftest.py` |
