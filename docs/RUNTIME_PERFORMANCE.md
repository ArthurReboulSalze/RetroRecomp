# Runtime performance without changing the output

## NES on Windows: a profile trained on each game (6 December 2026, next release)

On Windows the NES machine core is now built with a clang profile taken on the game being converted, the way the Super Nintendo and
the Mega Drive are (`retrorecomp/nes_optimization.py`, [NES.md](NES.md#runtime-performance-the-linux-and-windows-builds)). The
profile-guided build is kept only when it gives the plain build's per-frame hashes and cycle counts; these are **development figures
on a busy PC, three runs each, never published ones** (the performance specialist's quiet-PC timings are the official ones).

Headless, 2,400 frames, one fresh copy of each executable, each pair run in turn, median of three. A is the walk the training used (it
flatters the profile); B is another walk that the training never saw. "Before" is the executable of the code before this change.

| Game | Mapper | Input | Before | Profile-guided | Change |
|---|---|---|---|---|---|
| Super Mario Bros. 3 | MMC3 | A | 14.51 s | 10.12 s | -30 % |
| Super Mario Bros. 3 | MMC3 | B | 13.44 s | 10.37 s | -23 % |
| Kirby's Adventure | MMC3 | A | 13.36 s | 11.03 s | -17 % |
| Kirby's Adventure | MMC3 | B | 15.06 s | 11.95 s | -21 % |
| Mega Man 2 | MMC1 | A | 6.78 s | 5.76 s | -15 % |
| Mega Man 2 | MMC1 | B | 6.44 s | 6.15 s | -4.5 % |

Mega Man 2 is a light game and one of its six runs is an outlier: read its row as "a few percent", not as a figure. The per-frame hash
files of the two executables are the same line for line on both inputs for the three games (2,400 lines each), and the cycle counts
(total, native, interpreted) are the same. This is host time only: it says nothing of native code (unchanged), CPU or hardware
fidelity, gameplay or physical latency.

**Cost at conversion time**, from the report of each conversion: the training run (1,800 frames) took 11.4 s for Super Mario Bros. 3,
17.1 s for Kirby and 5.7 s for Mega Man 2; the comparison with the plain build (1,200 frames, both side by side) took 7.5, 10.4 and 3.0 s,
and it is made again in every pass of the discovery (Kirby has two passes: 7.0 s more, the second pass reusing the profile without
training). The instrumented build and the second build of the machine core add to the compile phase (8.7 s before and 18.9 s now for
Super Mario Bros. 3; 8.9 and 20.5 s for Kirby; 13.1 and 16.8 s for Mega Man 2, whose first figure was taken on a busier PC). In all,
about 29 s (Super Mario Bros. 3), 46 s (Kirby, two passes) and 12 s (Mega Man 2) more than a conversion without the profile, from the
phase times of the reports of the two proofs (the totals of the two proofs ran at different loads and are not compared). A reconversion of the same game does not train again: it reads the profile
recorded under the key of the machine core, the cartridge and the toolchain (Super Mario Bros. 3: 93 s against 118 s with the
training; the executable is the same to the byte).

## Measured on 8 November 2026 — 1.7.0 against 1.7.1 (Amiga, Super Nintendo)

The Amiga's game code moved in 1.7.1, and the Super Nintendo stands for the machines where only shared strings and kit calls that run
outside the frame loop moved. One pinned core of a Ryzen 9 3900X, best of two, A and B interleaved after one dropped warm-up each,
1,500 frames headless from boot, the owner's word that the PC was quiet (about five minutes). A is the published 1.7.0
`Retro-Recomp.exe`, B a 1.7.1 candidate (`68c9a559`); each converted the games in its own folder with the portable tools, an empty library,
no shared base and no online cover. The Amiga runs from boot without input; the Super Nintendo uses its built-in play route.

| Machine | Game | Frames | 1.7.0 | 1.7.1 | 1.7.1 / 1.7.0 |
|---|---|---|---|---|---|
| Commodore Amiga | Rick Dangerous | 1,500 | 9.413 ms | 9.552 ms | 1.015 |
| Super Nintendo | Secret of Mana | 1,500 | 5.228 ms | 5.248 ms | 1.004 |

The Amiga's raw runs overlap (9.41 and 9.65 ms against 9.58 and 9.55 ms): within the noise of two runs. **The Game Boy Advance is not a
measurement of cost:** Advance Wars gave 18.00 and 17.97 ms per frame, but this run follows the frame clock (59.65 of 59.73 frames per
second over 300 frames, `video_clock_only`), start-up included, so it says only that this route keeps real time on both. This is host time
only, on Windows, and it says nothing of native code, CPU or hardware fidelity, gameplay or latency.

## Measured on 6 November 2026 — 1.6.9 against 1.7.0 (CPS-1, CPS-2, X68000)

Only the machines whose game code moved in 1.7.0 beyond the lines every console shares were measured: the CPS-1 and CPS-2
(the board, the EEPROM writer, QSound) and the X68000. The other nine machines of 1.6.9 only share the recorder and freshness lines,
which run once per recorded miss and never in the frame loop. Same method as below: one pinned core of a Ryzen 9 3900X, best of
five, A and B interleaved after one dropped warm-up each, headless from boot with the machine's play route (the CPS boards: the
credited `play` route of `cps1_conversion.routes`). This time both sides are the packaged converters a player runs: A is the
published 1.6.9 `Retro-Recomp.exe`, B the 1.7.0 one (`ac214ec6`). Each converted the three games in its own folder with the
portable tools, an empty library, no shared base and no online cover (`.build/release-1.7.0/bench_prepare_170.py` and
`bench_timing.py`, results in `bench_results.json` there). No compiler, conversion or game ran during the timing (processes sampled
every 2 seconds).

| Machine | Game | Frames | 1.6.9 | 1.7.0 | 1.7.0 / 1.6.9 |
|---|---|---|---|---|---|
| Capcom CPS-1 | Final Fight | 3,600 | 1.043 ms | 1.048 ms | 1.00 |
| Capcom CPS-2 | 19XX: The War Against Destiny | 3,600 | 1.265 ms | 1.250 ms | 0.99 |
| Sharp X68000 | R-Type | 4,000 | 0.670 ms | 0.670 ms | 1.00 |

The three games move by -1.2 to +0.4 %, within the noise of the method (the five runs of each side overlap). The branch per bus
access that the CPS-1 family gained in 1.6.9 is on both sides and is not measured here. Windows only: the 1.7.0 Linux build was not
timed. This measures host time only: nothing about the native code share, CPU fidelity, hardware fidelity, gameplay validation or
physical latency.

## Measured on 5 November 2026 — 1.6.8 against 1.6.9

Same method as below: one pinned core of a Ryzen 9 3900X, a quiet PC (every agent stopped), best of three, A and B interleaved
after one dropped warm-up each, headless from boot with the machine's play route. A is the 1.6.8 executable built for the previous
comparison; B is the same cartridge converted by the 1.6.9 tree (`main` at `d9546f9b`, every 1.6.9 change merged), an empty library,
no shared base. Both are packed with LZMA; the figures are the whole process divided by the frames, start-up included
(`.build/release-1.6.9/bench_timing.py`, results in `bench_results.json` there).

| Machine | Game | Frames | 1.6.8 | 1.6.9 | 1.6.9 / 1.6.8 |
|---|---|---|---|---|---|
| NES | Metroid | 2,400 | 2.374 ms | 2.358 ms | 0.99 |
| NES (PAL) | Mr. Gimmick | 2,400 | 6.649 ms | 6.706 ms | 1.01 |
| Super Nintendo | Secret of Mana | 2,400 | 5.367 ms | 5.311 ms | 0.99 |
| Game Boy | Super Mario Land | 2,400 | 0.550 ms | 0.550 ms | 1.00 |
| Neo Geo | Puzzle De Pon! R | 7,200 | 1.482 ms | 1.479 ms | 1.00 |
| Sharp X68000 | R-Type | 4,000 | 0.654 ms | 0.671 ms | **1.03** |
| Mega Drive | Sonic The Hedgehog | 2,400 | 2.650 ms | 2.551 ms | 0.96 |
| Master System | Sonic The Hedgehog | 2,400 | 0.203 ms | 0.202 ms | 0.99 |
| Game Gear | Sonic The Hedgehog | 2,400 | 0.204 ms | 0.205 ms | 1.01 |

Eight games move by -4 to +1 %, within the noise of the method (the 1.6.8 Mega Drive figure has one slow run of three). R-Type is
3 % slower over 4,000 frames, and again over five runs (0.653 against 0.670 ms). Over 8,000 frames the two sides differ by 0.536
against 0.546 ms: the whole-process difference stays near 70 ms whatever the length (68 ms over 4,000 frames, 80 ms over 8,000), so it
is a longer start of the X68000 game, not a cost per frame (the per-frame share is about 0.003 ms, under 1 %). Its cause is not found
yet; the X68000 changes of 1.6.9 are the shared generator (byte-identical generated files on three games), the shared computer part
of the adapter and the F2 keyboard row. The CPS-1 and CPS-2 boards were not part of this panel. This measures host time only: nothing
about the native code share, CPU fidelity, hardware fidelity, gameplay validation or physical latency.

## Measured on 4 November 2026 — 1.6.7 against 1.6.8

Same method as below: one pinned core of a Ryzen 9 3900X, a quiet PC (every agent stopped), best of three, A and B interleaved
after one dropped warm-up each, headless from boot with the machine's play route. A is the 1.6.7 executable built for the previous
comparison; B is the same cartridge converted by the 1.6.8 tree (`main` with the X68000 and Super Nintendo changes merged), an
empty library, no shared base. Both are packed with LZMA, so the start is the same kind on both sides and is left in: the figures
are the whole process divided by the frames (`.build/release-1.6.8/bench_timing.py`, results in `bench_results.json` there).

| Machine | Game | Frames | 1.6.7 | 1.6.8 | 1.6.8 / 1.6.7 |
|---|---|---|---|---|---|
| NES | Metroid | 2,400 | 2.369 ms | 2.347 ms | 0.99 |
| NES (PAL) | Mr. Gimmick | 2,400 | 6.592 ms | 6.582 ms | 1.00 |
| Super Nintendo | Secret of Mana | 2,400 | 6.064 ms | 5.282 ms | **0.87** |
| Game Boy | Super Mario Land | 2,400 | 0.558 ms | 0.552 ms | 0.99 |
| Neo Geo | Puzzle De Pon! R | 7,200 | 1.479 ms | 1.476 ms | 1.00 |
| Sharp X68000 | R-Type | 4,000 | 0.684 ms | 0.651 ms | **0.95** |
| Mega Drive | Sonic The Hedgehog | 2,400 | 2.578 ms | 2.598 ms | 1.01 |
| Master System | Sonic The Hedgehog | 2,400 | 0.207 ms | 0.211 ms | 1.02 |
| Game Gear | Sonic The Hedgehog | 2,400 | 0.203 ms | 0.203 ms | 1.00 |

The two costs of 1.6.7 are gone. Secret of Mana is 13 % faster than in 1.6.7 (-0.78 ms a frame), which also puts it ahead of 1.6.6
(5.76 ms whole process): the ROM read without a division and the move to `snesrecomp` `fb8cf15` both landed in 1.6.8, and their
shares were not separated. R-Type is 5 % faster (-0.03 ms a frame), the cost the colour conversion had added. The seven others move
by -1 to +2 %, within the noise of the method; Sonic on the Master System (+2 %) is 0.004 ms a frame and its game code did not change
in 1.6.8. This measures host time per frame only: nothing about the native code share, CPU fidelity, hardware fidelity, gameplay
validation or physical latency.

## Measured on 3 November 2026 — 1.6.6 against 1.6.7

Same method as below: one pinned core of a Ryzen 9 3900X, a quiet PC, best of three, A and B interleaved. A is the 1.6.6
executable built for the previous comparison. B is the same cartridge converted by the 1.6.7 tree, an empty library, no shared
base. The 1.6.7 Windows games are packed with LZMA, which makes the start longer. So each pair was also run for two frames,
best of five, and that time was taken out: per frame = (time for N frames - time for 2 frames) / (N - 2).

| Machine | Game | Frames | Whole process 1.6.6 / 1.6.7 | Start (2 frames) 1.6.6 / 1.6.7 | Per frame 1.6.6 | Per frame 1.6.7 | 1.6.7 / 1.6.6 |
|---|---|---|---|---|---|---|---|
| NES | Metroid | 2,400 | 2.25 / 2.33 ms | 57 / 155 ms | 2.23 ms | 2.27 ms | 1.02 |
| NES (PAL) | Mr. Gimmick | 2,400 | 6.46 / 6.51 ms | 78 / 219 ms | 6.43 ms | 6.42 ms | 1.00 |
| Super Nintendo | Secret of Mana | 2,400 | 5.76 / 6.04 ms | 95 / 220 ms | 5.72 ms | 5.95 ms | **1.04** |
| Game Boy | Super Mario Land | 2,400 | 0.54 / 0.56 ms | 42 / 93 ms | 0.52 ms | 0.52 ms | 1.00 |
| Neo Geo | Puzzle De Pon! R | 7,200 | 1.45 / 1.47 ms | 137 / 178 ms | 1.43 ms | 1.45 ms | 1.01 |
| Sharp X68000 | R-Type | 4,000 | 0.62 / 0.68 ms | 105 / 237 ms | 0.59 ms | 0.62 ms | **1.05** |
| Mega Drive | Sonic The Hedgehog | 2,400 | 2.50 / 2.53 ms | not measured | — | — | 1.01 (start included) |
| Master System | Sonic The Hedgehog | 2,400 | 0.18 / 0.20 ms | 46 / 109 ms | 0.156 ms | 0.157 ms | 1.01 |
| Game Gear | Sonic The Hedgehog | 2,400 | 0.17 / 0.20 ms | 46 / 110 ms | 0.153 ms | 0.153 ms | 1.00 |

Most of the difference in the whole-process figures comes from the start, which LZMA makes 41 to 140 ms longer here. This matches
the start-up table of the LZMA section in [UPGRADES.md](UPGRADES.md).

Once the start is taken out, two games are slower than the noise of the method, which is 1 to 2 % here:

- Secret of Mana is 4 % slower, +0.23 ms per frame.
- R-Type is 5 % slower, +0.03 ms per frame.

The Super Nintendo declared 1.6.7 changes on its hot path without timing them. They are the emulation-flag tests in `RTI`, `TCS`,
`TXS`, the page-crossing branch and indexed direct-page addressing. Others are the image-size comparison in `cart_getRomPtr` on the
HiROM path (Secret of Mana is HiROM) and the direct call for RAM code. The X68000 cost is found: the colour conversion of the picture, moved in 1.6.7 from the window kit into the machine, ran on every frame even in a headless run that reads no picture; from 1.6.8 it runs only when the host reads the picture ([UPGRADES.md](UPGRADES.md#sharp-x68000-the-picture-is-converted-only-when-the-host-reads-it-168-frame-cost)).
The Super Nintendo cost was found in the ROM read (a division per byte, now a mask). Both were confirmed on a quiet PC on 4 November 2026 (above). A speed-up ships only with identical outputs.

Sonic (Mega Drive) has no start figure. Windows Defender quarantined the temporary copy of the **1.6.6** executable during the two-frame
run (`Program:Win32/Contebrew.A!ml`, a false positive, the same name as in earlier runs). Its whole-process difference (+84 ms over
2,400 frames) is the size of its LZMA start in the UPGRADES table (+82 ms). These are host costs on the measured routes, not gameplay
qualification, hardware fidelity or latency. Results: `.build/release-1.6.7/bench_results.json` and `bench_startup.json`, kept locally.

## Measured on 1 November 2026 — 1.6.5 against 1.6.6

Same method as the 1.6.4 / 1.6.5 comparison below (one pinned core, best of three, interleaved, whole process divided by
the frames). A is the 1.6.5 executable built for that comparison, B the same cartridge converted by the 1.6.6 tree.

| Machine | Game | Frames | 1.6.5 | 1.6.6 | 1.6.6 / 1.6.5 |
|---|---|---|---|---|---|
| Super Nintendo | Secret of Mana | 2,400 | 6.00 ms | 5.79 ms | 0.96 |
| Master System | Sonic The Hedgehog | 2,400 | 0.18 ms | 0.18 ms | 0.98 |
| Game Gear | Sonic The Hedgehog | 2,400 | 0.18 ms | 0.18 ms | 0.99 |
| Game Boy | Super Mario Land | 2,400 | 0.53 ms | 0.54 ms | 1.00 |
| Neo Geo | Puzzle De Pon! R | 7,200 | 1.44 ms | 1.44 ms | 1.00 |
| NES | Metroid | 2,400 | 2.25 ms | 2.26 ms | 1.01 |
| NES (PAL) | Mr. Gimmick | 2,400 | 6.43 ms | 6.50 ms | 1.01 |

No regression beyond the noise of the method. R-Type (X68000) and Sonic The Hedgehog (Mega Drive) were not measured:
Windows Defender quarantined the 1.6.6 copies while the run started them (`Program:Win32/Contebrew.A!ml`, a false
positive; see the "Compress games" option of 1.6.6). The SA-1 titles have no 1.6.5 counterpart (refused before 1.6.6).

## Measured on 30 October 2026 — 1.6.4 against 1.6.5

Host cost per frame on a Ryzen 9 3900X, one pinned core, a quiet PC: the same cartridge converted by the converter of
1.6.4 and by the tree of 1.6.5, each executable copied alone, run headless from boot on its conversion's play route, one
warm-up run dropped, then best of three with the two versions interleaved. The figure is the wall time of the whole process
divided by the frames, start-up included.

| Machine | Game | Frames | 1.6.4 | 1.6.5 | 1.6.5 / 1.6.4 |
|---|---|---|---|---|---|
| NES | Metroid | 2,400 | 2.74 ms | 2.24 ms | 0.82 |
| NES (PAL) | Mr. Gimmick | 2,400 | 6.98 ms | 6.42 ms | 0.92 |
| Super Nintendo | Secret of Mana | 2,400 | 6.21 ms | 6.02 ms | 0.97 |
| Game Boy | Super Mario Land | 2,400 | 0.62 ms | 0.53 ms | 0.85 |
| Mega Drive | Sonic The Hedgehog | 2,400 | 4.32 ms | 2.47 ms | 0.57 |
| Sharp X68000 | R-Type | 4,000 | 0.61 ms | 0.62 ms | 1.00 (no change measured) |
| Neo Geo | Puzzle De Pon! R | 7,200 | 1.79 ms | 1.49 ms | 0.83 |
| Master System | Sonic The Hedgehog | 2,400 | 0.18 ms | 0.18 ms | 0.99 (no change measured) |
| Game Gear | Sonic The Hedgehog | 2,400 | 0.18 ms | 0.18 ms | 1.00 (no change measured) |

The Neo Geo, Master System and Game Gear pairs were measured the same day in a second run (Windows Defender, which had
quarantined the first Neo Geo 1.6.4 executable as `Program:Win32/Contebrew.A!ml`, a false positive, was off for it); the
Master System and Game Gear rows check that the shared Mode 4 renderer change of 1.6.5 costs nothing. The Mega Drive figure keeps its ThinLTO and clang profile build for the release. These are host costs on
the measured routes, not gameplay qualification, hardware fidelity or latency; every pair was also compared for identical
outputs when the change was made (sections below).

## Mega Drive on Windows — 1.6.5

The Mega Drive on Windows now gets the build the Super Nintendo got on 26 October: the engine's own sources (not the generated
cartridge code) are compiled with ThinLTO and a clang profile taken from a private 1,800-frame `--play` run, on the portable
llvm-mingw tools (`retrorecomp/console16_optimization.py`, `CLANG_PROFILE_CONSOLES`; `RETRO_RECOMP_PGO=0` switches it off). The
Linux build of the Mega Drive was already profile-guided with GCC. It is a compiler change: the C code, the guest clocks and the
outputs are the same, checked by identical frame, audio and state hashes and report fields between the previous converter and
this one. **No gain is claimed**: it has not been timed, and it does not address the open slowdown reported on the low-power Debian
machine, which already ran the GCC profile build.

## NES — 1.6.5

Three changes to the NES runtime, none of them timed: the host cost is for the maintainer to measure on a quiet machine, and
none is claimed here as a gain.

- **MMC1: the bank tables are rebuilt on a change of PPU address line A12 only when the change can matter** (4 KiB CHR mode
  with registers 0 and 1 differing in bits 2 to 4). It was a rebuild at every change, several times per scanline. The same
  condition was taken upstream later; here it is carried on the pinned revision ([UPSTREAMS.md](UPSTREAMS.md)).
- **The cartridge's mapper number is a compile-time constant on every toolchain** (it was for GNU C on Linux only), so the
  per-cycle mapper tests fold on Windows too.
- **The deferred PPU clock also runs in PAL** (the boards that defer in NTSC, without the Zapper: NROM, UxROM, CNROM, AxROM,
  MMC1 up to 256 KiB and the like; the FME-7 of Mr. Gimmick keeps the direct clock because of its CPU-clocked IRQ counter). PAL
  dots and half dots fall at phases 0 and 2 of a 5-tick period over 16 ticks per CPU cycle; the edges are counted, in three
  runs per phase around the two sampling ticks (/NMI at 6, /IRQ at 9), and executed in order before anything can observe them,
  as in NTSC.

Checks: `tools/nes_mmc1_selftest.py` (13 boards), `tools/nes_static_mapper_selftest.py` (constant against run-time mapper, eight
mappers, NTSC and PAL) and `tools/nes_ppu_selftest.py`, which now has a PAL configuration without the Zapper, asserts which mappers
run the deferred clock, hashes the CPU and follows four vblanks from each alignment (it fails when /NMI is sampled on the wrong side
of the vblank dot, which the 2,800 earlier checkpoints did not catch). Real conversions with `tools/ab_conversion.py`, the tree
before the change against the tree after it with the same empty library: identical generated sources, reports and evidence (frame,
audio and state hashes): for the MMC1 change, The Legend of Zelda, Metroid, Dragon Warrior IV (up to its packing step) and
Balloon Fight (mapper 0, control); for the constant mapper, Metroid (MMC1) and Kirby's Adventure (MMC3); for the PAL deferral,
Asterix (UxROM), Elite (MMC1) and Mr. Gimmick (FME-7, direct clock) with Balloon Fight as the NTSC witness. Only the changed
sources and, for PAL and the constant mapper, the compressed size differ.

## Local follow-up — 26 October 2026

Super Nintendo on Windows: three changes, one of them for every game. Per-frame host cost on a
Ryzen 9 3900X, one pinned core, executables built by the previous and by the new converter
(`--play` from boot, 2,400 frames, best of three, runs interleaved):

| Game | Before | After |
|---|---|---|
| Super Mario World | 10.46 ms | 5.72 ms |
| Super Mario World 2: Yoshi's Island (Super FX) | 10.37 ms | 5.73 ms |
| Star Fox (Super FX) | 10.69 ms | 5.90 ms |
| Chrono Trigger | 8.62 ms | 3.88 ms |
| Super Metroid | 10.72 ms | 5.66 ms |
| Axelay | 9.10 ms | 4.32 ms |
| Secret of Mana | 11.75 ms | 6.26 ms |

Gameplay states of the Super FX games that were close to their frame budget:
Vortex 15.42 to 6.49 ms (budget 16.64), Doom 11.73 to 6.20 ms, details and checks in
[SNES_SUPERFX.md](SNES_SUPERFX.md#host-cost-26-october-2026).

- **ThinLTO and a clang profile** for the Super Nintendo hardware code on the portable llvm-mingw
  tools: the converter builds the game with instrumentation, runs 1,800 frames of the `--play` route,
  then rebuilds with the profile (the Linux build was already profile-guided). Where the training run fails
  the game is built without it; `RETRO_RECOMP_PGO=0` forces that. It is 45 % of the gain in Vortex,
  77 % in Doom and 94 % in F-Zero; the conversion takes as long as before because its validation runs on
  the faster executable.
- **The line renderer** decodes a background once per line in 8-dot runs, reads the offset-per-tile
  words once per column, tests windows once per line and drops layer priorities that have nothing to
  show; **the Super FX catch-up** is inline when it cannot start an instruction or the GSU is stopped.
  Each was checked against the previous code: 35 M random-scene comparisons of the dot walk (including
  widescreen margins) and 3,706 sliced-clock runs of the GSU cases; the identical outputs follow.

Checks: for Vortex, Doom and F-Zero every field of the report (frame, CPU, WRAM, VRAM, CGRAM, OAM, APU,
PCM, SRAM and cycle counters, GSU state) and the per-frame frame and audio hashes are identical to the
previous converter's over demo and `--play` runs of 1,500 and 3,000 frames (and a 5,000-frame authored
mission for Vortex); the same holds for demo and `--play` runs of the seven games in the table.
The converter's internal native/reference comparison matches. These are host costs on the measured routes,
not gameplay qualification, hardware fidelity or latency.

## Local follow-up — 22 October 2026

The NES PPU can now run late without changing what the CPU observes. On NTSC
boards without a PPU-address IRQ counter, a CPU-clocked cartridge device,
MMC5 or the Zapper, PPU edges are counted and executed afterwards in their
original order. This covers NROM, UxROM, CNROM, AxROM, MMC2/MMC4, Color Dreams
and similar boards, plus MMC1 with up to 256 KiB of PRG ROM. The edges run just
before anything can observe them:

- a PPU register or cartridge access;
- the dot that sets or clears vblank (/NMI);
- the next dot after a `$2002` read that clears vblank;
- the end of a frame, a quick-state save or a state hash.

MMC1's A12 hook still runs on every deferred dot, and its RAM bank is
synchronized before RAM accesses and RAM-code guards.

Deferred runs take unrolled 8-dot background tiles, sprite-slot fetches and
prefetch tiles. When no sprite unit can output during a tile, they use a
background-only pixel. The Zapper and the other boards keep the eager
clock but share the visible-scanline dot pair; PAL defers since 1.6.5 (below). MSVC builds apply link-time code
generation to the small machine core only, not to the generated 6502 code.

Checks:

- `tools/nes_ppu_selftest.py` adds an NTSC configuration without the Zapper,
  in which mappers 0 and 2 use the deferred clock. It now covers 67,200
  checkpoints in three configurations.
- The previous converter and the new one built 18 existing cartridge
  projects. These span 13 mapper identities, PAL, the Zapper and
  battery-saved boards, with saves cleared before each run. Every project
  produced byte-identical per-frame CPU, memory and hidden-hardware hashes and
  PCM on two 600-frame input routes and a boot run, both natively and with
  `--interp-only`.

Measured host time, with identical traces:

| Game | Machine and build | Before | After |
|---|---|---|---|
| Battletoads, deferred clock | Windows, Ryzen 9 3900X, one pinned core, 1,500 frames with audio | 14.07 s | 5.06 s |
| Kirby's Adventure, MMC3, eager clock | same | 11.53 s | 9.71 s |
| Super Mario Bros. | Debian AMD A4-5000, GCC LTO and PGO export build, 1,200 frames with audio | 19.45 s | 11.16 s |

These are host costs on the measured routes. They are not gameplay
qualification, hardware-fidelity evidence or a physical latency result. NES
quick states from earlier builds are rejected because the state ABI changed.
MMC3 and the other PPU-watching boards would need IRQ-time prediction to use
the deferred clock.

Master System and Game Gear received three changes:

- **Mode-4 line renderer.** It keeps its 32 host colors until CRAM or the
  palette format changes. Whole background tiles are decoded through
  256-entry plane tables, one for each horizontal flip, and their eight
  pixels and priority flags are stored at once. The sprite coverage arrays
  are cleared only on lines that have sprites.
- **PSG.** It now renders lazily: the same frames are produced from the same
  register values, in the same order. It catches up to the guest time the
  previous timeline had reached before each PSG write, before the line steps
  that drain it at the end of a frame, and before a quick state. Between
  channel events, a run computes only the low-pass recurrence.
- **Banked CPU loop.** It marks bank coverage only when the banks change, and
  advances the measured guest time inline when no line is crossed.

Checks:

- The 30,475,712-pixel corpus still matches the original renderer, including
  the status and collision flags.
- The previous converter and the new one built 15 existing projects: 12
  Master System (6 of them PAL) and 3 Game Gear. Per-frame VDP traces
  (pixels, VRAM, CRAM, registers, RAM) and the PSG WAV were byte-identical
  over 1,800 frames, both natively and with the reference interpreter.
- Persistent-state resume (NTSC and PAL) and the frame-stop I/O checks pass.

Alex Kidd in Miracle World, identical traces:

| Machine and build | Run | Before | After |
|---|---|---|---|
| Windows, one pinned core | 18,000 frames, PSG written to a WAV | 8.32 s | 4.26 s |
| Windows, one pinned core | 18,000 frames, without audio | 5.12 s | 2.94 s |
| Debian A4-5000 | 7,200 frames, with audio | 13.97 s | 6.99 s |
| Debian A4-5000 | 7,200 frames, without audio | 10.26 s | 5.94 s |

The Game Boy runtime was profiled as well. It already runs at about five
times real time on the A4-5000, and link-time code generation gave no gain,
so it is unchanged.

## Local follow-up — 18 October 2026

NES now selects the first ready opaque sprite from the existing byte-local
mask, removing the second eight-unit scalar search. A 262,144-case selection
corpus checks the scalar result and absence of state mutation; the full
44,800-checkpoint PPU/APU/video/bus/PCM comparison remains required.

A proposed 68000 prefetch-cache shortcut was rejected: its small MSVC gain
reversed on GCC on the same authored instruction corpus. No such shortcut is
retained, and no full-game speed improvement is claimed for it. The Debian
user reports Sonic is improved but not fully fluid and accepts this level for
now; further Sonic-specific work is paused in favor of global improvements.

Build throughput is separate from runtime speed. Compiler budgets are local
to concurrent game workers, and Game Boy hashes incremental generated files
with bounded buffers. Translation entries, native optimization and validation
budgets are unchanged. Matching source content alone restores its timestamp;
it never reuses an old qualification result.

Windows and Linux use the same runtime sources. The current optimizations
reduce repeated host work while retaining guest clocks, bus events, sprite
limits selected by the player, PCM samples and filter results.

- **Mega Drive:** prepare immutable 68000 bus plans during generation, avoid
  redundant Z80 scheduler transitions and batch VDP tile spans. Live fetches,
  RAM guards, bus waits and raster events remain in order. Audio recovery uses
  exact integer correlation, and the mixer/resampler avoids repeated divisions
  without changing its output. See the [Linux runtime notes](LINUX.md).
- **Master System and Game Gear:** decode a background tile row once per
  visible span, and a sprite row once per sprite. Scroll-lock boundaries,
  flips, palettes, priority and hardware collision/overflow flags are retained.
  No decoded row is reused across raster writes.
- **NES:** update the eight sprite counters and shifters together using
  byte-local integer operations. Every PPU dot still runs. Idle units, skipped
  dots and disabled rendering retain their original behavior.
- **Super Nintendo:** decode the bitplanes of each cached background row
  together. The existing per-line invalidation, main/subscreen selection,
  windows, mosaic, color math and special display modes remain in their callers.
- **All seven profiles:** share the same Scale2x implementation. SSE2 handles
  four input pixels at a time on x86-64; borders, partial viewports and padding
  retain the scalar result. Other architectures keep a scalar path.
- **Host audio:** the Sega 256-tap resampler retains its coefficients, ordered
  float products, double sums, rounding and sample timeline. SSE2 can process
  the two channels together. Game Boy and NES callbacks walk contiguous FIFO
  spans, retaining volume, mute, startup deadlines and recovery rules.

These are software cost reductions. They do not increase emulated CPU speed,
skip frames or samples, simplify an audio filter, or introduce an approximation
to the console state. They complement the existing xBR cache and Mega Drive
CPU/bus optimizations.

## Reproducible checks

Run these with the native Windows Python or Linux virtual environment:

```
python tools/pixel_optimization_selftest.py
python tools/snes_ppu_cache_selftest.py
python tools/nes_ppu_selftest.py
python tools/audio_selftest.py
python tools/nes_audio_selftest.py
python tools/gameboy_latency_selftest.py
python tools/frame_stop_selftest.py
```

The pixel corpus compares 30,475,712 pixels, 2,097,152 plane extractions,
65,536 exact FIR channel sums and 262,144 sprite-shifter states against scalar
implementations. The original Master System line renderer is retained under
`tests/fixtures/presentation` as the comparison oracle. The separate SNES
corpus checks 16,777,216 tile pixels and 7,864,320 resolved pixels. NES checks
67,200 hidden-state/video/audio/bus checkpoints over eight mapper identities,
four CPU alignments, PAL/NTSC and the deferred PPU clock. Audio schedule checks retain their full
timelines; small machines receive a longer test timeout rather than less work.

On the tested x86-64 machines, the isolated Master System row workload takes
about half its previous time, and Scale2x takes roughly one third to one half.
These are workload measurements, not whole-game framerate claims. The SNES
and callback changes have output-equivalence checks; no separate full-game
speed gain is claimed for them.

CPU/reference agreement, hardware fidelity, gameplay, desktop frame cadence
and physical audio/input latency remain separate evidence. Authored synthetic
checks do not establish universal cartridge compatibility or physical latency.
Linux ARM64 and legacy operating systems still require their own qualification.
The reported Mega Drive slowdown on the low-power Debian machine remains open.
No new full-speed gameplay result is established by these isolated workloads.

## Receiving the changes

Regenerate a game with the updated converter to include the new runtime.
The converter's source fingerprint detects these runtime changes even during
development at the same displayed version. Existing exports are unchanged until
regenerated. Ordinary cartridge saves and preferences remain separate from the
executable; quick states remain bound to their qualified runtime ABI.

These host optimizations add no cartridge observations to the shared knowledge
snapshot. Exact-ROM knowledge and fresh conversion checks retain their normal
roles; synthetic rendering results must not be promoted as game qualification.
