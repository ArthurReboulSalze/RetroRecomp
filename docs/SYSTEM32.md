# Sega System 32

**Status: in development (experimental, developer only).** The profile `sys32` recognises Sega System 32 arcade romsets and
converts nothing yet; it is offered in no installation and no game is converted. This page says what is in the repository, what is
planned and what is left out. No game is claimed to run.

## 1. Scope

| Planned first | Left out of this profile |
|---|---|
| The single-board System 32 games: 39 sets (15 parents) of the 63 the driver lists (24 parents), read from the player's own MAME romset ZIPs | the games on two linked boards (`f1en`, `arescue`), the quiz boards with a CD-ROM drive and a printer, the sets MAME marks as not working, the Multi 32 |

The board is a NEC V60 main CPU, a sound Z80, two YM3438 and an RF5C68, tilemaps, zoomed sprites and a mixer with blending, and a
93C46 EEPROM for the settings and the scores. The V60 runs on a pinned copy of MAME's own core (BSD-3-Clause), the reference and the
counted fallback; native code is planned as one guarded step per instruction and does not exist yet.

### What is left out, and why

| Left out | Reason |
|---|---|
| Air Rescue and F1 Exhaust Note (`arescue`, `f1en`: 6 sets) | F1 Exhaust Note runs on two linked System 32 boards, and Air Rescue on two boards with a uPD77P25 DSP that MAME answers by a simulation: a game that needs two machines, or a chip, is out of the first scope |
| Soreike Kokology and its second volume (3 sets), the AS-1 controller (4 sets) | The CD-ROM and printer boards, two of them not working in MAME; the AS-1 (laserdisc) is not working in MAME either. The converter has no model of those peripherals |
| The Multi 32 (11 sets: Title Fight, OutRunners, Stadium Cross, Hard Dunk) | Another main CPU (V70), another sound chip (MultiPCM) and two screens: a machine of its own, to come later on its own profile and its own qualification |

Also outside this profile: the link between two cabinets, the motors and lamps of a cabinet.

### Protections, by kind

| Kind | Games | For the converter |
|---|---|---|
| none | Alien3: The Gun, Holosseum, Jurassic Park, Rad Mobile, Rad Rally, Slip Stream, Spider-Man: The Videogame, the SegaSonic prototype, F1 Super Lap (unprotected set) | nothing; the two-word ROM patch Jurassic Park needs for its missing drive board would be reviewed data keyed by the dump |
| a NEC V25 running an encrypted program | Golden Axe: The Revenge of Death Adder, Arabian Fight (3 sets each) | MAME's NEC core as a counted device interpreter, named emulated and kept apart from the V60 and Z80 counters; the decryption is done at conversion |
| FD1149 module (its program never read out) | Burning Rival, Dark Edge, Dragon Ball Z: V.R. V.S., F1 Super Lap, SegaSonic The Hedgehog, The J.League 1994 | the small handlers MAME gives, as reviewed data keyed by the dump, named « simulated after MAME », never as hardware fidelity |
| uPD77P25 DSP | Air Rescue | out (see above) |

The Super Visual Football sets run with nothing installed in that slot.

## 2. What is built (2 December 2026)

| Piece | Where | Checked by |
|---|---|---|
| The ROM-free catalogue of 63 sets: ROM layouts, board kinds, inputs and the reason of each refusal, adapted from MAME's driver at a pinned revision (never a ROM byte) | `assets/sys32-catalogue.json`, `retrorecomp/sys32_catalogue.py`, `tools/build_sys32_catalogue.py` | `tests/test_sys32_profile.py` (the pinned hash, 63 sets, 39 in scope) |
| The romset reader: members found by CRC and size, checked against the SHA-1; a split clone reads its parent's ZIP beside it; the former name `spidey` stands for `spidman` | `retrorecomp/sys32.py` | `tests/test_sys32_profile.py` (ZIPs built by the test) |
| The profile: it claims a romset ZIP and refuses it « in development » | `retrorecomp/systems/sega_system32.py` | `tests/test_sys32_profile.py`, `tests/test_machine_registry.py` |

| The V60: MAME's core fetched file by file at the pinned revision, staged with anchored edits (what C leaves undefined is fixed to what MAME's x86-64 build gives; what would crash the program is fenced), compiled behind a stand-in for `emu.h` | `retrorecomp/sys32_mame.py`, `native/sys32_machine/mame/`, `sys32_v60.*` | `tools/sys32_v60_selftest.py`: 10,955 cases of random and authored encodings, 0 failed; and 6,000 single instructions (110 handlers, register and immediate operands) run in the MAME 0.289 program itself, one difference: `SHL.B` by -128, undefined in C, where its compiler made a flag that does not match the byte |
| The V60 decoder, its tables read from the executor's own handlers | `retrorecomp/sys32_v60.py` | the same self-test (each length is what the core adds to the PC; what it calls invalid is what the core stops on), `tests/test_sys32_v60.py` |
| The board without its sound and its picture: memory maps, interrupt controller, timers, I/O chip, EEPROM, and the order of the processors and timers after MAME's scheduler | `native/sys32_machine/sys32_board.*`, `sys32_sched.*`, `sys32_eeprom.c` | `tools/sys32_probe.py`, below |
| The assembly of a set's memory regions from the player's archives | `retrorecomp/sys32_board.py` | `tests/test_sys32_v60.py` (authored bytes) |

### The reference against MAME 0.289 (2 December 2026, Windows)

`tools/sys32_probe.py` runs a set headless on the staged core; MAME 0.289 runs the same set with the same port values. Compared at the start
of every blanking: the V60's PC and a checksum of the work RAM, the video RAM and the sprite RAM.

| Set | Run | Result |
|---|---|---|
| `spidman` | the first 60 frames, every instruction (PC, R0, R1, SP) | 2,013,494 of 2,013,494 instructions equal |
| `spidman` | attract, 3,600 frames | all equal |
| `spidman` | a credited play route of two players, 6,000 frames | all equal; the route differs from the attract run from frame 401 on |
| `holo` | the same route file, 4,800 frames | all equal |
| `svf` | the same route file, 4,800 frames | parts at frame 427: the V60 reads a command the sound Z80 has answered in MAME (shared RAM 700700), and the sound board is not there yet |

What this says: on those runs our staged V60, its interrupts and the order of events agree with MAME. The V60 **is** MAME's core, so it is no
independent evidence of a V60, and nothing here was compared with a board. A V60 instruction costs MAME's average of 8 clocks, whatever it
is: no timing of the processor is claimed. Nothing is native yet, no picture and no sound exist.

## 3. The five measures

Native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency are separate measures. None is claimed
for the Sega System 32: no game is converted. What exists is an agreement with MAME on a few runs (section 2).

## 4. Licences and upstreams

MAME's driver (BSD-3-Clause) is the source of the catalogue and of the board model; its V60 core, `src/devices/cpu/v60`, is staged and
compiled. The pin and the files to watch are in [UPSTREAMS.md](UPSTREAMS.md); the notice is
[`licenses/sys32-mame.md`](../licenses/sys32-mame.md). No firmware is needed and none is shipped.
