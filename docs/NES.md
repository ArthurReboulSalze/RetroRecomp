# Nintendo NES

**Status: supported within the validated cartridge and peripheral scope.**
The profile is no longer labelled experimental. Compatibility remains specific
to cartridge layouts and tested paths; this is not a whole-catalogue guarantee
or a claim that every game runs without interpreter fallback.

The dated qualification journal (October 2026 campaigns, matrices, per-cartridge
numbers) is in [NES_LOG.md](NES_LOG.md). The processor is described in
[CPU_6502.md](CPU_6502.md).

## Contents

1. [At a glance](#1-at-a-glance)
2. [Structure of the machine](#2-structure-of-the-machine)
3. [Engine and upstream](#3-engine-and-upstream)
4. [In the project](#4-in-the-project)
5. [Controls and options](#5-controls-and-options)
6. [States and saves](#6-states-and-saves)
7. [Qualification](#7-qualification)
8. [Known limits](#8-known-limits)
9. [History](#9-history)

## 1. At a glance

| | |
|---|---|
| Status | Supported within the validated cartridge and peripheral scope (see above) |
| Accepted files | `.nes`, headered `.bin`/`.rom`, and single-ROM ZIP files |
| Output | A standalone Windows game in `Games/Nintendo NES`, with no change to the source ROM; a native Linux development port shares the same compiler and cartridge observations ([building](BUILDING.md)) |
| Firmware | None: the machine is a cartridge only |
| Library | The converter keeps its ROM entry library under `datas/library/nes` |
| Regions | NTSC and PAL, chosen per ROM; Dendy is not supported |
| Peripherals | Two standard controllers, four through the Four Score on the games written for it; one Zapper on port 2 |
| Fallback recording | Optional: hints are collected in memory and written only when the game closes; F12 toggles recording ([runtime feedback](RUNTIME_FEEDBACK.md)) |

The converter release contains no NES ROM or generated commercial game
executable. Generated games embed the component notices as Windows resources or
embedded Linux data.

The five measures stay separate on this page and in every report: native
code, CPU fidelity, hardware fidelity, gameplay validation and physical latency.
Interpreter fallback is always counted and shown. No claim of exact hardware
behaviour or zero latency is made.

## 2. Structure of the machine

| Part | Hardware modelled | How Retro-Recomp handles it |
|---|---|---|
| Main CPU | 6502 core of the 2A03 ([CPU_6502.md](CPU_6502.md)) | Ahead-of-time native bodies for every physical PRG ROM byte; guarded native bodies for observed RAM entries; the engine's own interpreter as counted fallback and as the reference |
| Video | PPU, 256 × 240 picture, NTSC (2C02) and PAL (2C07) timing | Native clocked C runtime from the staged engine; every pixel, latch transition and mapper event is clocked; an optimized path is checked against the original one |
| Sound | APU, 48 kHz mono PCM in the host; mapper audio including VRC6 and VRC7 | Native runtime; generated and interpreted execution must produce byte-identical PCM in conversion checks |
| Cartridge | PRG ROM with bank switching, CHR ROM/RAM, work RAM, battery RAM, mapper IRQs | Mapper state is part of the machine; lower ROM aliases and protected cartridge RAM are handled by live bus reads; battery RAM is saved beside the game |
| Peripherals | Two controllers; Four Score (four controllers); Zapper (light gun) | Host kit for the pads; the Zapper is an optical approximation fed by the pixels the PPU emits |
| Host | Window, audio, menus, quick states | The NES adapter of the shared [host kit](HOST_KIT.md) |

Mappers named in this page with recorded evidence: 0 (NROM), 1 (MMC1/MMC1A),
2 (UxROM), 3 (CNROM), 4 (MMC3, and its submappers 1 MMC6, 2 wired mirroring and 3 MC-ACC), 5 (MMC5), 7 (AxROM), 9 (MMC2), 11 (Color
Dreams), 16, 21/22/23/25 (VRC2/VRC4), 26 (VRC6), 40, 66 (GxROM), 69 (FME-7),
10 (MMC4), 19 (Namco 163), 64 (Tengen RAMBO-1), 71 (Camerica), 78, 80/207 (Taito X1-005), 82/552 (Taito X1-017),
118 (TxSROM), 153 and 155.
The pinned engine models more boards than have been qualified here; only the
cases listed in [Qualification](#7-qualification) and in [NES_LOG.md](NES_LOG.md) carry evidence.

### Native coverage and fallback

The compiler prepares a native entry for **every physical PRG ROM byte**,
including cartridges with bank switching. Each position runs the compiled
body of its opcode (one body per opcode the cartridge holds, 256 at most); the
operands are read from the live bus with their own cycles. Dispatch uses the
cartridge's current 4 KiB bank mapping. Observed hot blocks, with their
operands as constants, remain available alongside these smaller native bodies.
This is ahead-of-time generated code, with no opcode interpreter inside the
new dispatch path.

The runtime checks the mapped memory before selecting compiled code. Observed
internal/cartridge RAM entries can use guarded AOT bodies with live operands.
PPU-dependent MMC1/MMC1A and mapper-153 PRG windows use a separate fetch-time
path: the native body is selected from the bank actually read after any DMA
stall. Open bus, unobserved RAM opcodes and unsupported memory windows retain
reported interpreter fallback. Translating every ROM position does not mean
that all positions are code or that every game executes without fallback.

### Guarded RAM and lower ROM aliases

- **Guarded RAM.** Native instruction bodies exist for observed RAM
  entry/opcode pairs, tied to the exact cartridge. The current opcode is
  checked before execution; operands retain their individual live bus reads, so
  changing an operand needs no new variant. Changing an opcode or jumping to an
  unobserved entry retains visible fallback. No runtime compiler, ROM patch,
  opcode interpreter or pixel correction is added to the guarded path. Guards
  use side-effect-free memory probes and never read PPU/APU registers or a
  cartridge register to inspect an entry. Only the converter's explicit probe
  can write its bounded entry journal; ordinary exported-game launches create no
  learning log.
- **Entries reached, not only executed (1.6.5).** At the end of each test run the converter completes the journal by
  following every recorded RAM routine through the RAM image: the next instruction, a branch target, a `JSR` or
  `JMP` target, over the documented opcodes only; an illegal opcode, an indirect jump, a return, an unconditional jump
  and a window edge end a path. So a path the run did not take (the branch never taken, the code after a call) is
  already a guarded entry when the game reaches it in play. This adds permissions only: the guard still checks the
  opcode in RAM, the operands stay live, and an entry whose opcode the cartridge's native bodies do not contain stays
  a counted fallback. `observed_ram_guards` in the report counts the executed entries and the ones reached. Of the
  games checked, the routines in internal RAM were already complete (Battletoads, Minelvaton, Wizards & Warriors,
  Kirby); the cartridge RAM routines gain entries (Batman 485 to 519 compiled guards, Zelda 186 to 230).
  `tools/nes_ram_sweep_selftest.py` checks it on authored routines in both windows.
- **Eligible windows.** Internal RAM and modelled plain cartridge RAM, including
  the enabled work RAM of MMC4 (10), Namco 163 and 175 (19, 210), Sunsoft-4 (68), VRC3 (73) and VRC7 (85), added after
  1.10.0 (before, code run there stayed on the counted interpreter; no game was seen doing it),
  MMC5 mapped RAM, the enabled FME-7 work-RAM window, mapper 153's ordinary RAM
  mode, and accessible VRC2/VRC4 (21, 22, 23, 25), Taito X1-005 (80, 207) and
  X1-017 (82, 552) boards. Excluded: FME-7 ROM/open-bus selections and disabled
  RAM, mapper 153's SDA contention, VRC2 protection latches without RAM, disabled
  VRC4 RAM, the 2 KiB VRC4 hole at `$7000+`, Taito lock values, register windows
  and unmapped holes.
- **PPU-dependent banks.** For PPU-dependent MMC1/MMC1A and mapper 153, the
  opcode's physical bank is latched at the real bus access, after DMA stalls.
  Every operand remains live, and dispatch rechecks the mapping after each
  instruction. If that fetch has no matching compiled body, the interpreter
  continues the already-fetched instruction exactly once; those cycles remain
  in the fallback counters.
- **Lower ROM aliases.** Native dispatch includes cartridge ROM mapped at
  `$6000-$7FFF` by mappers 40 and 69. The mapper's current selection determines
  the physical PRG byte; opcode and operands use individual live bus reads,
  including across `$7000` and `$8000`, and FME-7 ROM/RAM selection is checked
  anew at each fetch. These aliases do not enter the upstream seed format, whose
  address slots start at `$8000`; dense native coverage makes those ambiguous
  seeds unnecessary.

An observed entry/opcode guard is always required; operands are never learned or
folded. This extends recompilation coverage rather than adding new mapper
hardware (the X1-017 IRQ circuitry is still unmodelled). The shared hints are
bound to each exact ROM and reference an opcode byte in the original PRG ROM:
they contain neither an executable RAM dump nor a generated game image. See the
[shared compilation library](COMPILATION_LIBRARY.md). The dated campaigns that
introduced these mechanisms are in [NES_LOG.md](NES_LOG.md).

### Old dumps with a text in their header

The iNES header first used bytes 4 to 6 only, and old dumping tools signed the rest (« DiskDude! » from byte 7 is the best known). Read as
a board, that « D » adds 64 to the mapper. One rule, `nes.board_header`, reads bytes 7 to 15 as zero, so that byte 6 alone names the
mapper, when the header is not NES 2.0 and:

- byte 7 has bit 2 or 3 set, which no iNES header has; or
- byte 8 counts more than 128 KiB of work RAM, which no board has; or
- byte 7 names a cabinet (Vs., PlayChoice) and bytes 12 to 15, unused, are not zero.

The reader and the image given to the engine (`nes.engine_image`) both use it, and the log says it. The player's file is not changed, and
its SHA-256 stays the game's identity. A clean header of any mapper and every NES 2.0 header read as they are written. A text that starts
later (« Ni03 » at byte 10) leaves byte 7 as it is. If the signature covered the high half of a real mapper above 15, that half is
lost: such a dump needs a corrected header.

### PAL and NTSC timing

NES 2.0 timing metadata takes priority. A clean legacy iNES PAL flag is also
accepted; otherwise regional filename tags provide a hint. Unlabelled and
mixed-region legacy files default to NTSC. Multi-region NES 2.0 files default
to NTSC and can be overridden. Select **PAL** or **NTSC** per ROM when needed;
Dendy remains unsupported. Filename hints are not a verified cartridge database.

PAL uses 312 scanlines, a 16:5 CPU/PPU master-clock ratio (NTSC 12:4), no NTSC
odd-frame dot skip, and regional APU frame-counter, noise and DMC periods. Audio
sampling and host pacing follow the selected clock. The adapter also handles the
PAL OAM write restriction and red/green emphasis-bit order. The framebuffer is
256 × 240 in both modes.

Authored tests check frame durations, rational clock phase through PPU
register accesses and DMA, audio sample counts, APU IRQ/DMC periods and the
OAM write window. Fine 2C07 register races, complete OAM-refresh circuitry and
analogue PAL colour reproduction have not been independently validated.
The palette remains an approximation. Timing references:
[NESdev cycle chart](https://www.nesdev.org/wiki/Cycle_reference_chart),
[PPU variants](https://www.nesdev.org/wiki/PPU_variants),
[APU frame counter](https://www.nesdev.org/wiki/APU_Frame_Counter).

**PAL constants checked against NESdev (1 November 2026).** Our own reading of the NESdev pages (cycle reference chart, APU
frame counter, DMC, noise, CPU variants, PPU OAM, PPU registers, CPU interrupts), compared with what the engine's later PAL
commit states; nothing copied. Agrees: the 16:5 ratio, 312 lines of 341 dots and no odd-frame skip; the master clock
(26.601712 MHz on the NESdev page; the half hertz of a derivation from the PAL subcarrier is inside its tolerance and is
not worth moving the audio samples); the frame-counter steps (CPU cycles 8313, 16627, 24939, 33252 to 33254 for the 4-step
frame interrupt, 41565 and 41566 for the 5-step sequence); the sixteen DMC and the sixteen noise periods; the OAM refresh
from line 265 to 310; the swapped red and green emphasis bits; the register-read completion tick (9). One difference found
and changed: **/NMI is sampled at tick 6 of the 16-tick CPU cycle**, not 5. The 2A07's M2 duty cycle is 19/32 against the
2A03's 15/24, so M2 stays low 6.5 master clocks instead of 4.5, and both interrupt lines are polled during phi2; the IRQ
sample had been moved by the same two clocks (tick 7 to 9), the NMI sample had only been scaled (4 x 16/12 = 5.33, taken
as 5). In the authored vblank sweep of `tools/nes_ppu_selftest.py` this changes 2 of the 16 alignment and vblank cases (the
NMI is seen one CPU cycle later), and nothing on three PAL games over their scenarios (Asterix, Mr. Gimmick, Parodius: frame,
audio and state evidence identical). It is derived from the documented duty cycle, not measured on a console. Not settled by
any source we have: the 2A07's DMA details (NESdev says only that it "fixes" the extra controller reads, and that the
mechanism is not understood; ours removes the DMC halt-cycle re-reads on $4016/$4017), the PAL vblank-clear timing (NESdev
lists it as unconfirmed on a PAL NES) and fine 2C07 register races.

### Runtime performance: the Linux and Windows builds

The settled PPU path caches only conditions invalidated by register accesses.
Adjacent dot/half-dot calls are paired only when no CPU, APU or NMI event falls
between them. Every pixel, latch transition and mapper event remains clocked;
there is no frame skipping or simplified PPU mode.

A game is compiled for one cartridge, and the loader refuses any other mapper number, so the engine
reads that number as a constant (`RR_NES_STATIC_MAPPER`) on every toolchain, GNU C and clang, MSVC
included; before 1.6.5 only the Linux GNU build did. The per-cycle mapper tests then fold at compile
time. `tools/nes_static_mapper_selftest.py` compares the constant and the run-time number on the PPU,
APU and bus checkpoints of eight mappers, NTSC and PAL. The gain is not measured yet.

GNU builds profile the hardware through a private native runner, then
link the native game with profile-guided optimization and interprocedural
optimization when available. Training covers 240 boot frames and 600 input
frames with PCM production. The instrumented runner is never exported;
temporary compiler counters and audio are removed. These profiles are compiler
data, not shared cartridge knowledge. Normal fresh native/reference checks
still run on the final game.

**Windows (the portable llvm-mingw tools): a clang profile trained on the game being converted.** The machine core (`nes_hardware`: the
PPU, the APU, the bus, the mapper; not the generated 6502 code) is built with a clang instrumentation profile, the way the Super
Nintendo and the Mega Drive already are (`retrorecomp/nes_optimization.py`, `_build_game_clang`). The conversion makes the plain build
first and keeps it; then it builds an instrumented copy, runs it for 1,800 frames of a fixed generated input in a private folder (a copy
of the instrumented executable: nothing of the cartridge but its own run, never a player's save), merges the counters and builds again
with the profile. The profile-guided build is exported only when it gives the plain build's per-frame hashes (CPU trace, memory,
registers, hardware state, picture, sound) and the same cycle counts over the first 1,200 frames of that input, both side by side;
otherwise the plain build is exported and the reason is in the log and in the report (`profile_note`). A failed training run, merge,
build or comparison never fails a conversion. `RETRO_RECOMP_PGO=0` turns it off (that conversion builds as before). The profile is a file
named by its content, kept for the later passes of the same conversion, and recorded under a key made of the staged machine core, the
cartridge and the toolchain: a reconversion of the same game does not train again. It only chooses code layout and inlining, never what
the machine computes. It is a compiler change, so the fresh native/reference checks of the conversion still run on the final game as before.

`tools/nes_ppu_selftest.py` compares the optimized PPU with the original staged
path over 44,800 checkpoints: eight mapper configurations, PAL/NTSC and all four
CPU/PPU alignments. Hidden PPU fields, framebuffer, bus/memory state and PCM
are checked, alongside the separate clock/APU/Zapper/quick-state fixtures.
This internal comparison is not an independent physical-hardware proof. (The
recorded figure is kept as written; the tool now runs four configurations and
more modes, see [Self-tests](#self-tests).)

**1.9.0 optimisations.** Four paths of the native runtime were shortened, each compared with the path it replaces on
authored activity before it was kept: the APU's quiet cycles run together (`native/nes_apu_batch.inc`), the background
tile and the empty or visible sprite slots of the deferred PPU run in registers, the sprite evaluation of a tile does too
(`native/nes_ppu_lazy.inc`), and the usual CPU cycle takes a short path (`nes_machine.py`). The notes and their limits
are in [UPGRADES.md](UPGRADES.md); no speed figure is claimed here.

**MMC3 on the deferred clock (1.15.0).** Mapper 4 now defers its PPU dots like mappers 0, 1 and 2. Its scanline
counter listens to the PPU's address line 12, so every pending dot keeps the CPU cycle it belongs to, and while the
counter's interrupt is enabled the CPU is never let past the earliest cycle that could raise it
(`native/nes_ppu_lazy.inc`). `--exact` keeps the tick by tick clock. The other boards that watch that line (118, 119 and
the rest) are unchanged.

**MC-ACC (mapper 4, submapper 3; 1.15.0).** Acclaim's MMC3 counts the falls of address line 12 through a
divide-by-8 counter that a write to $C001 restarts, without the MMC3's filter; banking is the MMC3's. It stays on the
tick by tick clock. The model follows krikzz's published measurements (also Mesen2's); no comparison with hardware was
made here.

**MMC6 and wired mirroring (mapper 4, submappers 1 and 2; 1.15.1).** MMC6 (StarTropics, StarTropics II) has 1 KiB of
work RAM at $7000-$73FF, mirrored up to $7FFF, in two halves of 512 bytes: $8000 bit 5 is the master enable, $A001 bits 5 and 4
enable the read and the write of the first half, bits 7 and 6 those of the second; a write needs its half readable, neither half
readable leaves the bus open, one readable makes the other read zero (nesdev wiki). The interrupt counter is the MMC3's.
Submapper 2 has its mirroring wired on the board: $A000 does not switch it, the header's stays. Both are checked by authored
register programs on the reference and the fast machine (`tools/nes_ppu_selftest.py`, modes `mmc6` and `wired`), and StarTropics II
(the exact image a player sent, rebuilt from a dump of the same payload) converts with 0 interpreted ROM cycles and passes the
comparison with the reference interpreter; nobody has played it here. Submappers 4 (NEC's early counter) and 5 (T9552) stay refused.

### The reference machine: `--exact`

Every fast path of the machine can be put back to the engine's own code (rule 13 of the project's standards), so that a game has an
oracle of its own and a fast path that misleads can be set aside for one game. Three ways, the same code in the end:

- **At run time**, `Game.exe --exact` (set before the machine powers on; a headless run takes it like `--interp-only`). The deferred PPU clock
  (`rr_ppu_lazy`), the settled-dot path (`rr_ppu_can_steady`), the batched APU cycles (`rr_apu_horizon` is 0, so every cycle goes through
  `apu_cycle()`), the cached mix level and the MMC1 A12 shortcut give way to the engine's per-cycle code. The game starts and plays the
  same; it is slower, and no speed figure is kept for that mode.
- **In the player's options**, the row **Precision mode** (F2, first of Optimisations; G10 and [D57](HOST_KIT.md#d57) of the host kit, added on 7 December
  2026) is the same switch with the game running. A toggle applies at once and loses nothing: `rrhk_nes.c` saves the machine's in-process snapshot
  (the one a rewind and a multiplayer rollback use; the pending PPU and APU cycles run first), flips `rr_nes_exact`, and loads the snapshot back,
  which sets the machine up for the new mode (`rr_ppu_lazy_reset`, the batched APU cycles restart at zero). The game goes on from the same state:
  no reset. A snapshot that cannot be made or is refused leaves the machine and the setting as they were. The choice is kept with the game's
  settings (`[NES.Machine] precision_mode`); a game started with `--exact` stays exact whatever the setting says. The kit's value for a match (`precision(2)` and `precision(3)`, the host's) applies at once and is never kept. The F5 extra sprites are a row
  of their own and stay as the player left them in both modes. In a multiplayer match no seat changes it (the shell's rule). In a reference
  conversion (below) every shortcut is already absent, so the row changes nothing there.
  `tools/nes_precision_selftest.py` proves the switch: the machine digest and the sound are the same, frame by frame, in a run that switches
  in the middle (normal to exact to normal, exact to normal to exact, and at the very first frame) as in the runs that do not, and the deferred PPU
  clock is off after a switch to exact; a mutant of the switch (the flag flips, the snapshot is not loaded back) is caught.
- **At conversion time**, the environment variable `RETRO_RECOMP_NES_EXACT=1` converts the game on a machine built without any of them
  (`prepare_machine(..., fast_ppu=False, fast_audio=False, fast_mmc1=False, fast_apu=False)`, the oracle `tools/nes_ppu_selftest.py`
  already used), in its own project folder (`nes_..._exact`). It is a diagnostic build, never what a player is given.

What `--exact` does not switch: the sprite lane packs (`nes_sprite_shift.h`) and the cartridge's mapper number as a constant
(`RR_NES_STATIC_MAPPER`) are build-time choices, so only the conversion option removes them. That option also leaves out the player shell's
"extra sprites" display option (F5), which is a feature of the fast machine and not engine code: in the reference build the key does nothing. The state key moves with the native files, as
with any edit of them: a quick state of an earlier export is refused cleanly.

### Discovery levels and incremental builds

**Options → Machines → Nintendo NES → Discovery scan** offers four levels; *Standard* is
the default. *Extended* (the former advanced scan, `--nes-advanced-scan`) adds three
deterministic paths to boot/right/left: released menu/dialogue confirmations,
Select and separate player-2 input, and varied movement/jump/button releases.
Each path respects the configured frame budget; Start is pulsed once per
controller to avoid repeatedly pausing a game. These bounded scripts do not
guarantee every menu, level or a complete playthrough. *Thorough* adds two
reproducible pseudo-random routes of 18,000 frames seeded from the exact ROM
(`retrorecomp/random_routes.py`), compared with the reference like the authored
replays; *Quick* keeps boot and the right-hand play run for a single pass. The
report records the level and each scenario's frame budget under `advanced_scan`.

Every advanced path compares all its frames with the internal interpreter and
exact PCM **before the next learning pass**. The fresh final-pass evidence is
bound to the current EXE hash; it is not reused from another build. Failed
comparisons still block export and shared promotion. The recorded results of
this level are in [NES_LOG.md](NES_LOG.md#discovery-levels-evidence-and-cross-checks).

The converter materialises selected generated C files at stable paths. An
exact ROM/compiler/ROM-entry receipt and source hashes validate raw output;
RAM observations adapt only the selected umbrella. Byte-identical sources
retain timestamps, and staged native headers keep stable include paths across
separate one-file converter launches. Changed inputs and corrupted caches
are regenerated. No previous qualification report is used as a shortcut. The
measurement of this mechanism is in
[NES_LOG.md](NES_LOG.md#incremental-build-measurement).

## 3. Engine and upstream

The backend is pinned to
[`mstan/nesrecomp` revision `1b0c621`](https://github.com/mstan/nesrecomp/tree/1b0c621a927db17afa9723bf456a89ad15809907)
(`nes.ENGINE_REV`). Its [PolyForm Noncommercial 1.0.0 license](../licenses/nesrecomp.md) applies
separately from RetroRecomp's original MIT code. The pinned engine checkout
is unchanged: compiler and machine adapters are staged in private build folders,
where the converter transforms the engine's sources (PAL clocking, the deferred
PPU edges, the Zapper, quick states, extra sprites, folding of the cartridge's
mapper identity, RAM guards and interpreter hooks). Each transformation fails the
conversion if the engine source no longer matches, so a bump of the pin is a
deliberate act. The pins, the review record and the fixes carried as our own
patches are tracked in [UPSTREAMS.md](UPSTREAMS.md); no CPU fix to the NES
engine is carried at present, and one cartridge fix is (after 1.10.0): an MMC1
with more than 64 KiB of CHR ROM no longer splits its work RAM as the graphics
banks change. Cartridge observations from other players join the
[shared compilation library](COMPILATION_LIBRARY.md).

## 4. In the project

| Kind | Paths |
|---|---|
| Profile | `retrorecomp/systems/nes.py` |
| Converter | `retrorecomp/nes.py` (conversion, ROM reading, probes, report), `nes_codegen.py` (private compiler), `nes_machine.py` (staged machine adapter and state ABI), `nes_runtime.py` (private host adapter), `nes_build.py` (exact-input generation and stable build paths), `nes_ram.py` (RAM entry/opcode guards), `nes_checks.py` (route liveness and fresh-process state check), `nes_state_layout.py` (quick-state serialisers), `nes_optimization.py` (Linux profile-guided build), `nes_catalog.py` (Zapper and Four Score catalogue) |
| Native | `native/nes_state.c`, `nes_machine_state.inc`, `nes_mapper_state.inc` (quick states), `nes_ppu_fast.inc`, `nes_ppu_lazy.inc`, `nes_sprite_shift.h`, `nes_sprite_extra.inc` (PPU), `nes_apu_batch.inc` (APU), `nes_dense_codegen.inc`, `nes_live_codegen.inc`, `nes_ram.inc` (dispatch and guards), `nes_open.h` (files by their UTF-8 path), `native/retro_nes.h` |
| Checks compiled into tests | `native/nes_*_checks.c` (audio, dense, guarded, machine, MMC1, PPU, RAM sweep, lower-ROM windows) |
| Host-kit adapter | `native/hostkit/adapters/rrhk_nes.c` |
| Tools | `tools/nes_native_selftest.py`, `nes_guarded_selftest.py`, `nes_windows_selftest.py`, `nes_machine_selftest.py`, `nes_ppu_selftest.py`, `nes_audio_selftest.py`, `nes_static_mapper_selftest.py`, `nes_ram_sweep_selftest.py`, `nes_mmc1_selftest.py`, `nes_saves_check.py`, `nes_state_selftest.py`, `nes_state_prg_check.py`, `nes_state_cross.py` |
| Tests | `tests/test_nes.py`, `test_nes_build.py`, `test_nes_checks.py`, `test_nes_ram.py`, `test_nes_state_layout.py`, `test_nes_held_save.py`, `test_nes_accent_save.py` |

Roles and owners of the native files are declared in
`retrorecomp/stamp_inputs.py`; editing a NES game file moves the NES game stamp
and may affect existing exports ([UPGRADES.md](UPGRADES.md)).

## 5. Controls and options

The NES host is the NES adapter of the shared host kit ([HOST_KIT.md](HOST_KIT.md))
and uses the shared RetroRecomp menu canvas. Player 1 uses arrows,
S/D, Enter for Start and Shift for Select (left by default, either Shift
works since 1.5.0). Player 2 uses keypad
5/2/1/3, 8/9, 7 for Start and 4 for Select. Gamepads use D-pad/left stick,
the right button for A, the bottom one for B ([by place](CONTROLS.md#pad-buttons-by-place), since 1.20.0; buttons you chose in F2 are kept) and Start/Back. Since 1.7.6 player 1's buttons sit on keys at the same place on QWERTY, AZERTY and QWERTZ; a saved key still on the former default (W X) moves to the new one by itself, and a key you chose in F2 is kept. F2 edits per-player bindings; the pad defaults for quit
(L3+R3 held) and restart (Start+Select) are the host kit's, described in
[CONTROLS.md](CONTROLS.md).

F1 opens help, Shift+F1 restarts, Enter (Start) pauses the game itself, F3 cycles sharp pixels, Scale2x, xBR smooth, scanlines, CRT,
F4 cycles window/integer fullscreen/fit fullscreen/stretched fullscreen, F6 toggles gamepad
autofire, and F7 changes language. Autofire is sampled once per guest frame;
the game's own input sampling determines its effective rate.

On every NES game, **F5** toggles the optional extra sprites described in
[controls](CONTROLS.md); it no longer opens the Zapper page. The
choice is saved in `[NES.Video] reduce_sprite_flicker`; off by default.

**Rewind** (F2 › Options, off by default, 1.15.0): hold Backspace to go back, up to a minute and never further than the game's own last save; not in a match.

### Zapper

Known single-Zapper games automatically use mouse aim and left-click fire on
port 2, with right-click for an off-screen shot. Identification uses NES 2.0
device metadata (default expansion device 8) and exact title aliases: the games that need the
Zapper, those that support it as an option, and two unlicensed ones, named as the compatible-games
list of the Wikipedia article on the NES Zapper names them (facts only), plus the aliases the converter
already carried (`retrorecomp/nes_catalog.py`; the titles are data in `nes_rows.py`). No database is imported: before 1.6.7 the catalogue also
held 122 payload CRCs from MesenNesDB, a file of the GPL-3 Mesen2 repository, and they were removed. On
the 1,063 files of the maintainer's NES library the same 19 games are recognised before and after
(Adventures of Bayou Billy, Baby Boomer, Barker Bill's Trick Shooting, Chiller, Day Dreamin' Davey,
Duck Hunt, Freedom Force, Gotcha! The Sport!, Gumshoe, Hogan's Alley, Laser Invasion, The Lone Ranger,
Mad City (translated), Mechanized Attack, Operation Wolf, Shooting Range, To the Earth, Track & Field II
and Wild Gunman); a revision, hack or translation outside the library whose file name is not one of
the titles and whose header does not name the Zapper is no longer recognised and runs with two controllers.
The default reticle is a small red cross. The Zapper page of F2, after the four
control pages, selects cross/dot, size and red/white/green. Intentional game flashes are kept.
The sensor uses pixels as the PPU emits them, with bounded light persistence,
following the [Zapper interface](https://www.nesdev.org/wiki/Zapper).
This is an approximate optical response; dual guns are not implemented.

### Four Score

A game written for the Four Score (the NES Four Score / Satellite adapter) gets players 3 and 4, alone and in a
multiplayer session. The converter recognises it by its NES 2.0 header (default expansion device 2) or by the exact title
of a game known to use it (`retrorecomp/nes_catalog.py`); a Zapper game never is one. The report says `input_players` 4.
Not covered: the Famicom's own four-player adapter, and the catalogue's titles were not all run on a dump. Other special
controllers are not implemented.

### Picture edges

The NES output preserves the full 256 × 240 picture. Super Mario Bros. 3 can
briefly expose tile/attribute updates at the right edge while scrolling,
even when the stationary picture looks correct. This is a documented effect
of the original game's nametable layout, not by itself evidence of a native
CPU translation fault. See [NESdev's attribute-table explanation](https://www.nesdev.org/wiki/PPU_attribute_tables).
No automatic crop or game-specific masking is applied.

A local 1,200-frame scripted comparison of the packed Mario 3 export against
the separate TriCNES-derived oracle matched CPU state and memory/framebuffer
hashes at every frame. The final framebuffer also matched pixel for pixel,
including the rightmost 16 columns. This is bounded software-reference
evidence; it does not certify every gameplay path or host display timing.

## 6. States and saves

**F8 saves and F9 loads**, including after closing and reopening the game.
The quick state lives in `datas/states/<game-slug>-<rom-sha12>.rrstate`; F2 › **Saves** adds ten numbered slots beside it (1.15.0,
[GAME_STATES.md](GAME_STATES.md#storage-and-compatibility)). The state is around
266–270 KiB for the checked configurations (the header says `RRNESST2`), about 5 KB once packed on disk. It captures CPU, RAM, PPU,
mapper, CHR RAM, APU and mapper audio, including VRC7, and Zapper sensor state.
The format binds the exact ROM, video mode and runtime ABI, with CRC32
corruption checks. It excludes ROM, native addresses and host pointers.
Every structure is written field by field, one after the other, in little-endian
order and with fixed-size types, so no compiler padding reaches the file and every
byte of it is defined by construction. `retrorecomp/nes_state_layout.py` writes
these serialisers from the struct definitions of the staged engine (CPU, bus,
cartridge, PPU, APU, audio and the VRC7 chip): a pointer, a bit-field or a type
whose size depends on the compiler stops the staging instead of being copied,
and the few members left out (host pointers, the queued host audio) are listed
there with the reason. The ABI key is a hash of the staged engine, the state
sources and these serialisers; it does not depend on the folder the game is
built in, so two builds of the same game in different folders have the same key.
Compatible recompilation can retain a slot; changed machine code/layout may
invalidate it. A failed or incompatible load leaves the running state intact.
Queued host audio is discarded; fallback counters remain cumulative.

States written before 1.6.5 (`RRNESST1`, a raw copy of the structures) are
refused cleanly, not misread: the layout and the key both changed.

Since 1.6.6 every conversion also checks F8/F9 in a fresh process on the file it delivers, and says so in its report
(`game_states.fresh_process_verified` and `validation`): a start and a missing load create no file, two saves of one run are
identical, a state loaded in another process continues with the same CPU, memory, hardware, picture and sound for 180 frames, and
six damaged states are refused without touching either file. A cartridge whose first frames change its battery RAM may leave its
battery file after a start (the one file a start may create); the check removes it between processes so that each starts from a
new cartridge. The report's `ordinary_saves` says whether the cartridge has a battery and where the game keeps it; that the file
is written, read back and kept across a launch and a rebuild is checked on an authored cartridge by `tools/nes_saves_check.py`.

Invalid magic, ABI, ROM identity, region, payload and truncated states are
rejected without rewriting the valid or rejected file. Opening/closing a game or
attempting F9 with no state creates no directory. Only edited settings, F8, or
changed cartridge battery RAM write to `datas`. Battery saves remain separate
in `datas/games`, written beside their file and then put in its place. One that another program holds at the start is tried for
two seconds (`native/save_read.h`); still held, the game plays without it, says so, and never writes over it in that run (1.15.7,
`tests/test_nes_held_save.py`). A file of another size is set aside whole as `<file>.unusable-1`, `-2`...
(`native/save_set_aside.h`): the game starts without it, says so, and saves again; before 1.15.7 it did not start. The folder of the game may have a name in any alphabet
(`native/nes_open.h`, `tests/test_nes_accent_save.py`; on Windows a folder with an accent kept no save before 1.15.7). The general rules and the compatibility between releases are in
[GAME_STATES.md](GAME_STATES.md) (the NES line is described in its first sections).

Existing executables gain these features only when regenerated.

## 7. Qualification

The per-gate status of the NES is in [QUALIFICATION.md](QUALIFICATION.md). Native
coverage, CPU differential, hardware fidelity, gameplay and physical latency
remain separate evidence areas. Broader mapper/peripheral tests and real
gameplay remain necessary before treating the whole NES catalogue as validated.

### What a conversion verifies

Conversion runs boot and two sustained input scenarios, counts native and
interpreted cycles separately, then compares generated execution with the
**same engine's internal interpreter**. At the standard level it compares 120 boot frames and up to 600 frames of each
input path; it compares each path's whole frame budget instead when the game has compiled RAM guards or is an MMC1 or
mapper-153 cartridge over 256 KiB of PRG ROM, and at the extended and thorough levels on every cartridge. Reset cycles outside instruction dispatch are
reported separately. Each invocation runs a private copy of the standalone
EXE, so it starts with fresh cartridge memory. Its temporary battery save is
discarded after the test; existing player saves are never loaded or changed.
This also gives the native and reference runs identical starting conditions.
This detects compiler divergence, not complete gameplay
or independently certified hardware fidelity.

The same comparisons enable the APU and require byte-identical 48 kHz mono
PCM from generated and interpreted execution, in addition to the frame-state
hashes. Missing/invalid audio also blocks export. Reports retain sample counts
and hashes; successful temporary WAV captures are deleted. This strengthens
translation validation without hiding fallback or claiming an independent
hardware oracle. See [NES audio delivery and checks](AUDIO.md#nes-output-continuity)
for the separate host-buffer correction addressing small sound discontinuities.

The runs that learn are made one after the other, because each one adds to the same journal of entries. The reference
runs and the replays of the delivered file learn nothing: they run side by side, as many as the conversion's share of the
PC allows (`retrorecomp/core_budget.py`). At the extended and thorough levels the reference is run once the passes are
over, against the final build (before, it ran in every pass); a difference still stops the export.

The wider tests exposed a validation isolation bug: a native run could save
battery RAM that the next reference run would then load. CPU registers and
bus traces could match while the initial memory hash differed. Every probe
now starts a separate private EXE copy with fresh battery memory. Existing
player saves are preserved, and genuine comparison differences still block
the export. This changes the converter's tests, not normal in-game persistence.

### Self-tests

None of these needs a ROM except where the argument says so. The native ones build C code
and need a compiler ([BUILDING.md](BUILDING.md)). They compare software behaviour with the
same engine's internal CPU and bus; they do not certify physical hardware.

| Tool | What it checks |
|---|---|
| `python tools/nes_native_selftest.py` | All 256 opcodes of authored fixtures across CPU slots, mapper modes (default 0, 1, 2, 3, 4, 5, 7, 9, 11, 26, 66, 69, 71, 78: fourteen families), PAL and NTSC, flag/alignment variants, page crossings, boundary operands, wrapping PC, NMI and IRQ |
| `python tools/nes_guarded_selftest.py` | Authored RAM guards and PPU-driven mapper fetch comparisons (mappers 0, 5, 69, 1, 153, 155): all 256 opcodes, changed operands, RAM mirrors, RAM/ROM and RAM/register boundaries, NMI/IRQ, OAM and DMC DMA, pending reset, changed-opcode rejection |
| `python tools/nes_windows_selftest.py` | Lower-ROM selection, protected cartridge RAM (mappers 40, 69, 10, 19, 21, 22, 23, 25, 68, 73, 80, 207, 82, 85, 210, 552), bank boundaries, DMC/OAM DMA, pending IRQ/NMI/reset; altered ROM fetches must keep visible fallback and must not pollute upper-address ROM seeds |
| `python tools/nes_ppu_selftest.py` | Optimized PPU and APU clocks against the original staged path on authored activity: four configurations (NTSC and PAL, each with and without the Zapper; the PAL one without it runs the deferred clock), then modes for the APU alone over long runs (`apu`), sprites on every line (`sprites`) and which boards run the deferred clock (`engaged`); the CPU's interrupt state, and four vblanks from each alignment (where the NMI is sampled), mappers 0, 1, 2, 4, 5, 69, 85 and 153, 2,800 checkpoints each, plus the extra-sprite check; hidden PPU fields, framebuffer, bus/memory state and PCM. For MC-ACC (`acc`), the count of A12 falls, on both machines. For the MMC3 (`irq`, both alone with `--irq`), an authored 6502 program arms the scanline interrupt while it moves the pattern tables, 8x16 sprites, rendering and A12: every rise of the interrupt on the same CPU cycle with the same CPU trace as the original, NTSC and PAL; a build whose catch-up deadline is one cycle late must differ and must stop the debug check |
| `python tools/nes_static_mapper_selftest.py` | The machine with the cartridge's mapper number as a compile-time constant against the run-time number, 2,800 checkpoints for each of eight mappers, NTSC without the Zapper and PAL with it; also checks that a constant-mapper build refuses another mapper |
| `python tools/nes_ram_sweep_selftest.py` | The end-of-run completion of RAM routines on authored code in internal RAM and in cartridge RAM: executed entries, the fall-through past a taken branch, a never-taken branch, `JSR`/`JMP` targets, and what must not be added (data after a jump or a return, an illegal opcode, an address outside the windows); a second sweep changes nothing |
| `python tools/nes_mmc1_selftest.py` | The MMC1 with the PPU A12 table rebuild skipped against the original, step by step on 13 authored boards (bank tables, mirroring, work RAM bank and enables after each of 15,165 register writes and A12 changes) |
| `python tools/nes_machine_selftest.py` | Authored NTSC/PAL fixtures: clock/APU behaviour, beam-driven Zapper detection, snapshot round trips (the multiplayer snapshot too: saved in one process, loaded in a fresh one), mapper audio, corrupted-state rejection without mutation |
| `python tools/nes_audio_selftest.py` | The host kit's callback-ring output and authored PCM timelines, silently |
| `python tools/nes_saves_check.py` | Battery saves on an authored cartridge (MMC1, battery RAM, a program that counts its launches): the first launch saves 1, the second 2, a second conversion over the same export keeps the file, the new build saves 3; the conversion's probes leave no file beside the export |
| `python tools/nes_owner_trial.py --roms FOLDER` | Converts six games for the owner's play test (G14) under `.build/nes-owner-trial/`, one at a time, with a picture of each and a `TRIAL.md` checklist; the checklist itself is in [QUALIFICATION.md](QUALIFICATION.md#checklist-for-arthur-nintendo-nes-play-test-g14) |
| `python tools/nes_route_captures.py ROM EXE` | The last picture of each route of a converted game (the routes are written again from the ROM at the same scan level), to see whether a route reached play; headless |
| `python tools/nes_state_selftest.py <game.exe>` | The check a conversion runs on the file it delivers (`retrorecomp/nes_checks.py`). Needs a generated game. Saves, closes, relaunches and compares continued CPU/memory/video/hardware hashes and PCM; checks lazy file creation; opens no game window. `--save-after 1800 --frames 180 --input <schedule.input>` resumes a held two-player input schedule in a fresh process |
| `python tools/nes_state_prg_check.py` | Authored cartridges for four boards that keep their PRG bank in the cartridge's `m.prg` register (MMC1, VRC6, Bandai, MMC2): the program selects bank 3 once and shows the first byte of the switchable window every frame. Each is converted (the conversion runs the fresh-process state check) and checked again at two save points; a writer that drops the register is refused. With the 1.6.6 source all four are refused, with 1.6.7 all four pass; `--root` runs it on an older source |
| `python tools/nes_cross_os.py trace ROM EXE --out DIR` / `compare A B` | Gate G13: the routes of a conversion replayed on one executable keep the per-frame trace and the sound hash; two folders (Windows and Debian, each built with the same engine revision and native sources) are compared route by route, with the first frame and column that differ |
| `python tools/nes_state_cross.py A.exe B.exe` | Needs two builds of one game. A quick state written by one build must continue identically in the other (for example Visual Studio and portable-toolchain builds) |

The Python suite (`tests/test_nes*.py` and the rest of `python -B -m unittest discover -s tests -q`)
needs no ROM. Recorded matrix sizes and test counts of each campaign are in [NES_LOG.md](NES_LOG.md).

### Broader cartridge validation

The 8 October 2026 qualification expands generation beyond the earlier Mario
and Mega Man examples. All eight cartridges below build and pass the conversion
checks. Each has three 3,600-frame coverage scenarios: boot and two sustained
input scripts. The table records the highest interpreted-cycle proportion
across those paths, including RAM and cartridge RAM execution.

| Cartridge | Mapper | Timing | Maximum fallback |
| --- | --- | --- | --- |
| Excitebike (Japan, USA) | 0 / NROM | NTSC | 0% |
| DuckTales (USA) | 2 / UxROM | NTSC | 0% |
| The Legend of Zelda (USA) | 1 / MMC1 | NTSC | 2.91% |
| Kirby's Adventure (USA) | 4 / MMC3 | NTSC | < 0.05% |
| Battletoads (USA) | 7 / AxROM | NTSC | 0% |
| Mike Tyson's Punch-Out!! (Japan, USA) | 9 / MMC2 | NTSC | 0% |
| Castlevania III: Dracula's Curse (USA) | 5 / MMC5 | NTSC | 0% |
| Mr. Gimmick (Europe) | 69 / FME-7 | PAL | 0% |

For this qualification, native/reference comparisons were extended to the full
3,600 frames of each scenario: **86,400 matching frame pairs** across the eight
games, including CPU state, memory, bus trace and hardware/framebuffer hashes.
All eight also passed save/close/relaunch checks with 180 resumed frames,
matching continued machine state and PCM, rejection of corrupt states, and
no files created on ordinary one-frame startup or a missing-state load.
The four added mapper families pass 266,240 authored instruction cases; the
Python regression suite passes 173 tests.

These are scripted startup/input paths, not complete playthroughs. The source
ROMs remain unchanged and are not distributed. Kirby's remaining fallback is
in internal RAM; Zelda's is in the cartridge address range below `$8000`.
Those historical gaps are addressed by the guarded-RAM follow-up in
[NES_LOG.md](NES_LOG.md#guarded-ram-and-unstable-mapper-follow-up--12-october-2026).

### Ten further cartridge cases — 9 October 2026

Ten additional NTSC cartridges build successfully. Each passed full internal
native/reference comparisons on three 3,600-frame scenarios: **108,000 matching
frame pairs**. Save/close/relaunch checks also matched state and PCM over 180
resumed frames, including lazy file creation and corrupt-state rejection.

| Cartridge | Mapper | Maximum fallback on those paths |
| --- | --- | --- |
| Contra | 2 | 0% |
| Super C | 4 | 0% |
| Metroid | 1 | 0% |
| Gradius | 3 | 0% |
| Wizards & Warriors | 7 | < 0.49% — RAM execution |
| Crystal Mines | 11 | 0% |
| Holy Diver | 78 | 0% |
| Micro Machines | 71 | < 0.011% — RAM execution |
| Gumshoe | 66 | 0% |
| Esper Dream 2 | 26 | 0% |

These broaden the tested cartridge cases; they do not establish full gameplay
or independently validate the shared hardware runtime. Gumshoe uses the Zapper;
its aiming and visual review still require user testing. Useful ROM entries join
the [shared compilation library](COMPILATION_LIBRARY.md).

### Later campaigns

The 12 October 2026 campaigns and the work that followed are recorded in
[NES_LOG.md](NES_LOG.md); their headline results, as written there:

| Campaign | Cartridges | Result recorded |
|---|---|---|
| Guarded RAM and unstable mapper follow-up (12 October 2026) | Zelda, Kirby's Adventure, Wizards & Warriors, Micro Machines, Dragon Warrior III and IV (512 KiB MMC1) | Zero interpreted cycles on three 3,600-frame scenarios, 64,800 matching frame pairs; 274 verified RAM guards retained in the shared resource |
| Lower ROM aliases and protected cartridge RAM | Eight targeted conversions on mappers 23, 25, 80, 82, 4 (PAL) and 69 | No interpreted cycles on the tested paths; 86,400 matching frame pairs on the final EXEs; 2,421,760 lower-ROM matrix comparisons; no mapper-40 retail qualification |
| RAM-board, DMA and restart qualification (12 October 2026) | Batman: Return of the Joker, Mr. Gimmick, Ufouria, Dragon Ball Z III (supplied translation), Castlevania III, Ninja Gaiden II, Battletoads, Contra | Zero interpreted cycles; 86,400 frame pairs; fresh-process state continuations after 720 and 1,800 input frames |

### Panel of mapper families (3 November 2026)

Ten games chosen on 2 November 2026, each for a mapper family the earlier campaigns did not cover, validated by the lead session
before the run. Each was converted at the thorough level (eight routes, 57,600 frames compared against the fresh reference, the
delivered file replayed, fresh-process state continuation, saves in the report), one at a time, with `tools/campaign.py` on the
maintainer's Windows PC:

| Game | Board | Why it is in the panel | Result | Conversion |
|---|---|---|---|---|
| Mike Tyson's Punch-Out!! (Japan, USA) | Mapper 9 (MMC2) | CHR latches that switch banks as the PPU reads tiles | Pass, no interpreted cycles | 1,036 s |
| Fire Emblem (Japan, translated) | Mapper 10 (MMC4) | The same latches with a 16 KiB PRG window, battery RAM; a translated release | Pass, no interpreted cycles | 988 s |
| Final Lap (Japan) | Mapper 19 (Namco 163) | Wavetable sound channels and a CHR/nametable mapping of its own | Pass, no interpreted cycles | 2,375 s |
| Rolling Thunder (USA, unlicensed) | Mapper 64 (Tengen RAMBO-1) | A scanline IRQ with its own counter rules and CHR banking modes | Pass, no interpreted cycles | 1,250 s |
| Ys III: Wanderers from Ys (Japan, translated) | Mapper 118 (TxSROM) | An MMC3 whose CHR bank bits drive the nametables | Pass, no interpreted cycles | 1,356 s |
| Akumajou Special: Boku Dracula-kun (Japan, translated) | Mapper 23 (Konami VRC2/VRC4 family) | The address-line wiring variants of the VRC boards | Pass, no interpreted cycles | 1,320 s |
| Dragon Ball Z III: Ressen Jinzou Ningen (Japan, translated) | Mapper 16 (Bandai FCG) | A cycle-counted IRQ and a serial EEPROM for saves | Pass, no interpreted cycles | 1,386 s |
| Dragon Warrior IV (USA) | Mapper 1 at 512 KiB (SUROM) | A second outer PRG bank register; the conversion that was set aside on 29 October 2026 | Pass, no interpreted cycles | 1,355 s |
| Asterix (Europe) | Mapper 2, PAL | The PAL deferred clock on a mapper without an IRQ | Pass, no interpreted cycles | 770 s |
| Batman: Return of the Joker (USA) | Mapper 69 (FME-7) with the Sunsoft 5B channels | A second cartridge with those channels, beside Mr. Gimmick | Pass, no interpreted cycles | 1,340 s |

Ten of ten pass, none dropped. The verdict is the one of `tools/release_check.py` on each conversion's report: the conversion, the
agreement of the native code with the project's own reference on the routes played, the interpreter limit and the replay gates. It
says nothing about hardware fidelity, a whole game played or physical latency, and the routes are first minutes of play only; the
pictures of these ten games were not looked at one by one.

One thing about how the run was made. The first six games (to Akumajou Special) were converted with the quick-state writer of 1.6.6
and the last four with the corrected one ([UPGRADES.md](UPGRADES.md)): the writer was fixed while the campaign was running from the same
checkout, which the specialist's own notes forbid. The six were therefore converted again with the corrected writer at the standard
level: all six succeed, including the check of states in a fresh process.

### Independent comparisons

A separate TriCNES-derived software oracle (pinned, not part of the repository) was run on NTSC
exports over scripted frames, comparing bus traces, CPU state and memory/framebuffer hashes, in
several campaigns (four to seven NTSC exports per run, 1,200 to 3,600 frames per path); it does not include PAL or PCM. An
exploratory [FCEUmm](https://github.com/libretro/libretro-fceumm) comparison matches NMI
counts but not a strict CPU-work counter: that check is **not qualified** and production
timing is unchanged ([NES_LOG.md](NES_LOG.md#discovery-levels-evidence-and-cross-checks)). Neither
establishes exact PAL CPU/video/audio fidelity, gameplay or physical latency.

### AccuracyCoin (3 December 2026)

[AccuracyCoin](https://github.com/100thCoin/AccuracyCoin) (MIT, by 100thCoin) is a test ROM for NES emulators: it runs
its tests on the machine and keeps a PASS or FAIL byte for each. It was converted like a player's game (`batch`, standard
scan level, an empty private library and data folder, sharing off) and run headless, with no window, using the engine's
driver: it waits for the menu, presses Start on « run every test » and reads the ROM's own result table. The driver and the
cycle-accurate core it tests are mstan's [nesrecomp](https://github.com/mstan/nesrecomp) (pinned `1b0c621a`, PolyForm
Noncommercial, [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)); Retro-Recomp's part is the conversion around it. Whoever repeats the
run downloads the ROM from the AccuracyCoin project; it is not in this repository. The recipe is in [To repeat it](#to-repeat-it-without-the-rom-in-the-repository).

| | |
|---|---|
| ROM | commit `fa5e1346` of the project above, 40,976 bytes, NROM, SHA-256 `76081aeafa8e0df857eb7cace90a826cb562282aabed3b42123d5b8bd9a9d622` |
| Tests of this version | 147 scored, plus 5 draw-only tests (page « Power On State ») that the driver does not score. The 144 of the pinned upstream's README is for an earlier date of the ROM |
| Timing | NTSC only. Nothing here covers PAL |

| CPU/PPU alignment | Converted game, native code | Converted game, interpreter only | Pinned upstream's cycle mode, native and interpreter | Failing tests |
|---|---|---|---|---|
| 0 (the game's own) | **147 / 147** | 147 / 147 | 147 / 147 | none |
| 1 | 146 / 147 | 146 / 147 | 146 / 147 | Frozen OAM2 Increment |
| 2 | 144 / 147 | 144 / 147 | 144 / 147 | `$2002` flag timing, OAM Corruption, Frozen OAM2 Increment |
| 3 | 146 / 147 | 146 / 147 | 146 / 147 | `$2002` flag timing |

- **Same result everywhere.** At every alignment the converted game on native code, the converted game on the interpreter, and
  the unpatched pinned upstream (nesrecomp `1b0c621a`, built from a copy of its checkout) pass and fail the same tests. At
  alignment 0 the per-frame hashes of the CPU trace, CPU memory and PPU/APU registers, and the CPU registers and cycle count, are
  identical over all 4,297 frames in the four runs. What this project adds to the engine (dense bodies, guarded RAM entries,
  paired PPU edges, sampling ticks) is not seen by this ROM. The failures at alignments 1 to 3 are the engine's model's, not ours; the
  upstream's README records the same failures for its own TriCNES oracle on the earlier date of the ROM. That oracle was not run for
  this version.
- **Fallback is counted, not zero.** In the 4,297 frames (127,964,928 CPU cycles) 1,709 cycles ran on the interpreter, all of them
  in `$2000-$7FFF` (code a test runs from the register area); none in ROM, none in RAM. 99.9987 % of the cycles were native. All 32,768
  PRG positions have a native body and 347 guarded RAM entries are compiled. The unpatched upstream shows the same 1,709 cycles in
  `$2000-$7FFF` (and, with its own seed file, 18,163 ROM and 26,026 RAM cycles more).
- **What it measures.** The CPU and hardware model of our NES on one test ROM at one power-on state. It is not gameplay validation and not
  physical latency, it is not hardware fidelity (the ROM is a test written from the author's knowledge of the console; no console was
  used here), nothing is said for PAL, and a good score is not a claim of an exact machine. The five measures stay separate: this
  page speaks of the CPU model and the chips on one test ROM only, and says nothing about other emulators.

#### To repeat it, without the ROM in the repository

1. Download `AccuracyCoin.nes` from the [AccuracyCoin project](https://github.com/100thCoin/AccuracyCoin) at commit `fa5e1346` (a later
   version has other tests and other counts) and check its SHA-256 against the table above. Keep it outside the repository.
2. Convert it like any game, with no window and nothing shared:

```powershell
python -B RetroRecomp.py batch AccuracyCoin.nes --output out --scan-level standard --no-online-cover --no-shared-base
```

3. Run the delivered file headless. `--acccoin` drives the ROM's menu and prints the score (`AccuracyCoin: 147/147 passed`) together with
   the counted native and interpreted cycles; `--align 0..3` sets the CPU/PPU alignment, `--interp-only` never runs the recompiled code, and
   `--hash-out file` writes the per-frame hashes (CPU trace, memory, registers, picture, sound) used for the comparison with the upstream:

```powershell
$env:SDL_VIDEODRIVER = 'dummy'; $env:SDL_AUDIODRIVER = 'dummy'
.\AccuracyCoin.exe --acccoin --align 0 --hash-out native.txt
.\AccuracyCoin.exe --acccoin --align 0 --interp-only --hash-out interp.txt
```

4. For the upstream's own cycle mode, build `runner/cyc/tests/accuracycoin` from a checkout of nesrecomp at the pinned revision (its
   TriCNES oracle target does not build with clang here and is not needed) and run it with the same options.

The two hash files must be equal line for line for the CPU trace, memory and register fields. A run that differs is a result to report, not to hide.

### Reference games and risk cases

The risk cases that campaigns should always include (`tools/campaign-risk-cases.json`):

| Game | Why |
|---|---|
| Castlevania III: Dracula's Curse | Mapper 5 (MMC5) with mapped RAM |
| The Legend of Zelda | MMC1; routines in cartridge RAM below `$8000` (2.91 % interpreted before the guarded-RAM work of 12 October, zero after it) |
| Mr. Gimmick | Mapper 69 (FME-7) on a PAL cartridge |
| Esper Dream 2 | Mapper 26 (VRC6) with extra mapper audio (translated dump) |
| Gumshoe | Mapper 66 and Zapper input (mouse aim) |

## 8. Known limits

- Dendy timing is not supported; select NTSC or PAL. (It needs 312 lines at three dots per CPU cycle, which neither the NTSC nor
  the PAL clock of this machine is, and an APU table nobody here has verified.)
- Boards a player has met and this version does not run, said as a sentence by `retrorecomp/nes_refusal.py` (the engine's
  « unsupported mapper N » or « unsupported cartridge metadata », with the header's own numbers for a refused combination):
  mapper 15 (K-1029), 30 (UNROM 512), 37 (MMC3 with an outer register), 105 (Nintendo World Championships 1990), 188 (Bandai Karaoke
  Studio), 268 (a large MMC3 multicart), 547 (no documentation), mapper 68 submapper 1 (Nantettatte!! Baseball's second ROM) and
  mapper 4 submappers 4 and 5.
- A game whose picture never changes on the main route is refused as stuck, unless the reference interpreter shows the same still
  picture over the whole route (a Family BASIC cartridge waiting for its keyboard): then it is delivered and the log says it,
  `still_picture` in the report's `final_checks`, and a route warning; nobody has played the game.
- Mappers 6, 8 and 17 (dumps made by a Front Fareast « Magic Card » copier, often with a 512-byte trainer) are refused, in an iNES or a NES 2.0
  header, and the refusal says why. They are a copier's images, not the cartridge's board; a dump of the cartridge itself is the one to use.
- Only one Zapper is implemented, as an approximate optical response; dual guns, the Famicom's four-player adapter and
  other special controllers are not (the Four Score is).
- Fine 2C07 register races, complete OAM-refresh circuitry, analogue PAL colour reproduction and
  the palette are not independently validated; the palette is an approximation.
- AccuracyCoin ([above](#accuracycoin-3-december-2026)) passes 147 of 147 at CPU/PPU alignment 0 and 146, 144 and 146 at
  alignments 1 to 3 (Frozen OAM2 Increment, `$2002` flag timing, OAM Corruption fail); NTSC only, nothing measured for PAL.
- The strict CPU-work counter against the exploratory FCEUmm test is not qualified (different
  startup and frame phases); the tolerance is not widened.
- Open bus, unobserved RAM opcodes and unsupported memory windows retain counted interpreter
  fallback.
- Mapper 40 has no retail qualification; the X1-017 IRQ circuitry is not modelled.
- A quick state is tied to the ABI key of the build that wrote it (one quick save per game, and ten slots in F2 › Saves):
  a game rebuilt with changed machine code or layout refuses the old slot (cleanly, nothing is
  misread). States of releases before 1.6.5 (`RRNESST1`) are always refused.
- The quick state does not carry the queued host audio or any host pointer; the audio output
  restarts empty after a load.
- Famicom Disk System images are not supported.
- All scripted paths are startup and input scripts, not complete playthroughs. Native coverage,
  CPU differential, hardware fidelity, gameplay and physical latency remain separate evidence
  areas; no zero-latency or exact-fidelity claim is made.

## 9. History

The profile is no longer labelled experimental. The October 2026
campaigns (8 October: eight cartridges; 9 October: ten more and the fourteen-family opcode matrix;
12 October: guarded RAM, unstable mappers and DMA; lower ROM aliases and protected RAM boards) are
detailed in [NES_LOG.md](NES_LOG.md). Release-level changes are in
[RELEASE_NOTES.md](RELEASE_NOTES.md) and [UPGRADES.md](UPGRADES.md).
