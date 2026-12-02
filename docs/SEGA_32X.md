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
- **The 32X half** (registers, video chip, PWM, the order between the processors) is to be written here, from permissively licensed references.
- **The boot ROMs** of the adapter: a replacement written for this project is planned as the default, driven by the module header, so that no file is
  asked of the player. The player's own three files may be used later, checked by their hash; none is shipped or downloaded.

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

## 4. The five measures

| Measure | Today |
|---|---|
| Native code | none: nothing is converted |
| CPU fidelity | not measured in this repository |
| Hardware fidelity | not measured |
| Gameplay validation | none |
| Physical latency | not measured |

The interpreter fallback will be counted per processor: the 68000, the master SH-2, the slave SH-2 and the sound Z80, never added together.

## 5. In the project

| Area | Files |
|---|---|
| Profile | `retrorecomp/systems/sega_32x.py` |
| Cartridge reader | `retrorecomp/s32x.py` |
| SH-2 chain | `retrorecomp/sh2_core.py` (the pinned core), `retrorecomp/sh2_decode.py` (the instruction set as data), `retrorecomp/sh2_chain.py` (the native runs), `native/sh2_chain/` |
| Tests (no ROM) | `tests/test_s32x_profile.py`, `tests/test_sh2_chain.py`, `tools/sh2_chain_selftest.py` |
