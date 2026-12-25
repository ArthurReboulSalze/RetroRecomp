# Amstrad CPC

**Status: supported (since 1.10.0, on the owner's G14 of 27 November 2026).** The profile `cpc` converts Amstrad CPC
6128 disk games on the CPC 6128's firmware, in every installation, through the converter window and `RetroRecomp.py batch
--system cpc` as the other machines do. The panel's eight games convert with 0 interpreted instructions on their routes, equal
to the reference interpreter frame by frame, the same on Windows and Linux ([section 5](#5-panel-22-november-2026-taken-again-on-27-november-with-the-routes-fire-on-the-sticks-default-line)); the owner
played three of them and found them working, inputs included (« CPC bien », 27 November 2026). This page says what is built, what
is measured and what is left out ([section 10](#10-known-limits)). « Supported » is the project's written checklist
([QUALIFICATION.md](QUALIFICATION.md)), not a claim that every CPC game runs, nor that the machine is reproduced exactly: the
routes are short, scripted runs, and hardware fidelity and latency are not measured.

Before 27 November 2026 the CPC was experimental and offered to developers only (a development tree converted it, the packaged
converter did not list it).

## 1. Scope

| Converted | On the same board | Left out of this profile |
|---|---|---|
| CPC 6128 disk games: a `.dsk` image (standard or extended) or a ZIP holding one, started from BASIC by the command its catalogue gives | the CPC 664's firmware on the 6128's board (accepted), CRTC types 0 and 2 for a game whose reviewed data asks for one | tapes (`.cdt`), snapshots (`.sna`), the CPC 464's firmware, the Plus range and the GX4000 (their ASIC and `.cpr` cartridges), IPF and flux images, light guns, the AMX mouse |

The Z80 runs on the shared banked Z80 chain of the Master System and the MSX, its time rounded to the Gate Array's
microsecond; the code a disk loads into RAM is learned with byte guards and kept as offsets in the disk, as the MSX2+'s
disks are. What is not native runs on the reference interpreter, counted and shown. Disk protections that decrypt themselves in
RAM may stay interpreted, counted and shown.

## 2. What is built (21 November 2026)

| Piece | Where | Checked by |
|---|---|---|
| Disk reader: DSK and EXTENDED DSK, sector IDs and recorded status, weak sectors in several copies, unformatted tracks; the AMSDOS catalogue and the start command | `retrorecomp/cpc_disk.py` | `tests/test_cpc_disk.py` (images built by the test) |
| The same reader for the runtime, and the uPD765 floppy controller (machine-neutral) | `native/upd765/` | `tools/upd765_selftest.py` |
| I/O decoding and memory map (ROMs, the 6128's RAM configurations), CRTC 6845 (types 0, 1, 2), Gate Array (pens, 27 colours, modes 0-3, 300 Hz interrupt, the 6128's RAM banking, the picture), PPI 8255 with the keyboard matrix and two joysticks | `native/cpc_machine/` | `tools/cpc_hardware_selftest.py` |
| The Z80's costs on a CPC, in microseconds, for every opcode of the seven tables (taken branches and repeating block instructions apart): the Gate Array puts every bus access on one phase of its 1 MHz clock, applied to the SingleStepTests bus traces; HALT and the interrupt acceptance derived with the same rule, not yet checked against a CPC | `retrorecomp/cpc_timing.py`, `tools/cpc_timing_table.py` | `tests/test_cpc_timing.py` (57 documented costs, and the table against its derivation) |
| The 6128 board: 128 KiB of RAM and the ROMs behind the Gate Array's map, the devices on the 16-bit ports, the time in T-states (one character a microsecond), the interrupt and its acknowledge; its glue on the shared banked Z80 chain (four 16 KiB regions, the system ROM and AMSDOS as sources) | `native/cpc_machine/cpc_machine.c`, `cpc_glue.inc`, the profile's `Z80Machine` | `tools/cpc_hardware_selftest.py` (the board through its bus); the glue waits for the chain's 16-bit ports |
| The reference Z80 interpreter on the board (the counted fallback's copy, with the CPC's costs and 16-bit ports), run by authored programs as the system ROM: the costs in microseconds, 300 Hz interrupts, the drawn picture, a sector read as AMSDOS reads it | `native/cpc_machine/cpc_reference_main.c`, `tools/cpc_reference.py` | `tests/test_cpc_reference.py` |
| Native code: the same authored programs translated by the CPC's own generator on the banked Z80 chain, run headless through `cpc_glue.inc` and compared with the reference field by field (CPU, time, interrupts, RAM, picture, Gate Array, AY, controller): equal on all three, 0 interpreted steps; code built in RAM interpreted and counted (600 steps), then native with byte guards once learned (0) | `native/cpc_machine/cpc_native_main.c`, `tools/cpc_native.py` | `tests/test_cpc_native.py` |
| Firmware recognition (the player's system ROM and AMSDOS ROM, by their public SHA-1) | `retrorecomp/cpc_firmware.py` | `tests/test_cpc_profile.py` |
| The game: the board with the disk in drive A, the host kit's window through the CPC adapter (`rrhk_cpc.inc` on the computers' adapter), the start command typed from the machine's frame count; quick states (Ctrl+F8 and Ctrl+F9) and the multiplayer snapshots and digest on the chain's shared state files (`z80_chain_state.inc`, `state_file.h`) | `native/cpc_machine/cpc_player.c`, `cpc_state_file.inc`, `retrorecomp/cpc_build.py` | `tests/test_cpc_build.py`; a state saved at frame 40 continued by a fresh process equals the uninterrupted run, the snapshot probe passes |
| One headless run shared by the reference runner, the native check and the game (options, the frame's sound, a row per frame, the report, the boot keys), so the three are compared field by field and row by row | `native/cpc_machine/cpc_headless.inc`, `cpc_boot_input.h` | `tools/cpc_native.py` (every row equal) |
| The conversion: the start command written, the firmware translated and the code run from RAM learned (`learn_passes`), the native run against the reference on every field and every row (a difference refuses it), the game built, the delivered (compressed) file replayed against both, quick states in a fresh process (13 damaged states refused), the report | `retrorecomp/cpc_conversion.py` | `tests/test_cpc_conversion.py` (the refusals); run end to end on an authored disk and authored programs in place of the firmware: 0 interpreted on its boot route |

These checks are tests of our chips and of the chain against their documented behaviour, on images, screens and programs the
checks build: they say nothing about a game. What was measured on games is in [section 5](#5-panel-22-november-2026-taken-again-on-27-november-with-the-routes-fire-on-the-sticks-default-line).

### The start command

A CPC disk game is started from BASIC by typing a command. The converter reads the disk's AMSDOS catalogue and proposes one, in
this order: a program named DISC (`RUN"DISC`); the one command the programs give; the one BASIC program among those the catalogue
shows (the loader of the others); the one name every other program's name starts with; the start of a numbered series of parts
(the one name without a number when the others are that name, or that name cut by one character, followed by a number:
`FIRELORD` with `FIRELOR2` to `FIRELOR4`, `OLYMPIAD` with `OLYMPID2`; or the lowest of one base numbered: `SUPSTAR1` before
`SUPSTAR2`); the one BASIC program when no file has a program's extension, named with its extension (`RUN"GARFIELD.II`); `|CPM`
for a disk in the system format with no file. A disk whose catalogue does not decide has candidates, which the conversion then
tries (below).

Some disks need a person to decide. `REVIEWED_START` in `retrorecomp/cpc_disk.py` gives their command, keyed by the image's
SHA-256, and wins over the catalogue's rules. Each row was reviewed by the start check: every candidate typed on the reference
runner with the pinned firmware, and the picture 3,000 frames later looked at. On 28 November 2026 the owner's library of 212
disks had 13 undecided; the series rules and the BASIC rule decide 7 of them, and the table holds the other 6 (2112 AD, Animal
Vegetable Mineral, Freddy Hardest, GFL Championship Football, Skatin' USA, Tai-Pan). All 212 now have a command, and the 199
decided before kept theirs.

**When the catalogue does not decide** (13 December 2026, from players' reports: other releases of the same games), the
conversion chooses from the names and a trial (`cpc_disk.start_candidates`, `cpc_conversion.choose_start`). Cheat programs
(`POKE…`, `CHEAT…`, `TRAIN…`) are left out. The strongest name goes first: the title of the disk's file (`ACE2` for Ace 2);
then a name made from it (initials `AVTAK` and `BJ`, a word `GURIANOS`, two words `VIEWKILL`, one letter short `GUERILLA`);
then `MENU`, `GAME`, `LOADER`. Each candidate is typed on the reference runner for 1,500 frames with nothing pressed; one that
comes back to BASIC's « Ready » prompt is dropped, a moving picture is preferred to a still one among names of the same
strength. With no name to go by, a program is taken only when it is the single one that reaches a picture. The log names what
was tried, and the report's `run_command_source` says how the command was chosen (`catalogue`, `reviewed`, `trial` or
`player`). On the owner's disks, the trial alone finds the reviewed command of all 6 table disks, and a name-matched or
equivalent menu program on 8 disks that have four programs or more.

**The player can say it**: a text file beside the disk, named like the disk and ending in `.start.txt` (`Ace 2 (UK).dsk` and
`Ace 2 (UK).start.txt`), with one line such as `RUN"ACE2`, `ACE2` or `|CPM`. It wins over everything else, and the export is
reconverted when it changes. When the conversion cannot choose, the refusal names this file and lists the programs. A disk
with no program at all (often side B of a two-disk game) is refused with that sentence instead.

### Runs side by side

The conversion's headless runs that do not depend on each other run together, as many as its share of the PC allows
(`z80_chain_build.run_workers`, the chain machines' share of `retrorecomp/core_budget.py`): the routes of a learning pass, the
native run and the reference of every route, and the replays of the delivered file. Each writes its own files, and the results
are read in the order of the routes. The budget counts 128 MB per run; one CPC run takes 15 MB at its peak. The learning passes
themselves, the quick-state check and the disk-copy check stay one after the other.

### Long routes at the extended levels

At the standard level (and quick) a conversion learns and compares two routes of 3,600 frames, boot and play. At the
**extended** level it adds `long-1`, the play route carried on to 18,000 frames (five minutes: the joystick, and a start key
again every 600 frames); at **thorough**, `long-2` too, another seed of the same shape (`cpc_routes.long_routes`). They are
learned, compared with the reference and replayed in the delivered file like the two others, and the report lists each one.
Measured on one game (Gryzor, 28 November 2026, from empty learned patterns): the standard export, run on the `long-1` script,
interprets 13,927 instructions; the extended export interprets 0, with the same RAM, picture and sound hashes at the end, and
equals the reference on that route, field by field and frame by frame. The extended conversion takes longer (not timed on a
quiet PC). These are random routes, not played games: what they never reach still runs on the counted interpreter.

### The uPD765

The controller finds a sector by its ID on the track under the head, from the drive's rotational position, so a track's order,
its odd IDs, its missing sectors, its deleted marks and the error status an extended image recorded are what a program reads. A
weak sector gives its copies in turn, as part of the state (two runs of one input read the same bytes). The CPC leaves the
terminal count line unconnected: a transfer ends after its last sector with « end of cylinder », which AMSDOS takes as the
normal end. Every operation completes at once (no rotation or step time, no overrun): a protection that measures time on the
disk is not answered. The SCAN commands and a FORMAT the image cannot hold in place are refused and counted.

### The picture

768 x 272 pixels: the window a monitor shows of the firmware's screen with its border. The monitor's beam returns at each CRTC
HSYNC and VSYNC, so a program that moves them moves the picture; the window's offsets are an approximation of a monitor, not a
measure of one. The window is blanked when the beam enters it, so a line a short frame never reaches is black, not what an
earlier frame left: the picture depends on the current frame alone, and a quick state, which holds no picture, continues the
same frames (13 December 2026: four reported games, among them Feud, failed the fresh-process quick-state check on this).

## 3. Firmware

No free CPC firmware exists. A converted game runs on the CPC 6128's system ROM (the OS and Locomotive BASIC, 32 KiB) and the
AMSDOS ROM (16 KiB), which come from one of two places:

* **Fetched** (the default, the maintainer's choice of 21 November 2026, as for the ZX Spectrum's ROMs): on first use the
  converter fetches `cpc6128.rom` and `amsdos.rom` from the `rom/` folder of the Caprice32 project at one pinned commit, under
  Amstrad's 1999 permission for emulators ([amstrad-cpc-roms.md](../licenses/amstrad-cpc-roms.md); Locomotive BASIC is not named
  in it). Each file is checked by its size, its Git blob SHA-1 at that commit, the SHA-1 MAME 0.289 lists for it and its pinned
  SHA-256 (`retrorecomp/cpc_roms.py`); a file that fails any check is refused with a sentence. Nothing of them is in this
  repository or the installer; every converted game holds them with their notice. Amstrad have kindly given their permission for the redistribution of their
  copyrighted material but retain that copyright.
* **The player's own**, chosen in Options or found by « Find firmware in a folder »: a CPC 6128 (English, French or Spanish) or
  664 system ROM and the AMSDOS ROM, recognised by the SHA-1 MAME 0.289 lists for them. The system ROM may also be its two 16 KiB
  halves in one folder, the OS and BASIC files of Clock Signal and most CPC emulators (`os6128.rom` and `basic6128.rom`,
  `os664.rom` and `basic664.rom`, `amsdos.rom` beside them): the OS half is chosen, and is recognised when it and a 16 KiB
  neighbour together are a system ROM of that list, whatever their names. Each option the player fills replaces the fetched file.

## 4. The five measures

Native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency are separate measures.

* **Native code** (measured, per conversion): the Z80 instructions run natively and on the counted interpreter, per route. The
  panel's routes run 0 interpreted instructions once the code the games load into RAM is learned (two passes).
* **CPU fidelity** (measured against the project's own reference, and against independent vectors): the native run and the
  reference interpreter on the same board agree on every compared field and every frame's row (CPU, RAM, picture, sound, chips).
  The 51,328 SingleStepTests/z80 vectors (an emulator's, MIT, not hardware captures) pass through the CPC's own generator,
  registers, flags, memory, the whole 16-bit port and each vector's microseconds as the Gate Array's bus rule gives them for its
  own trace (`tools/banked_vector_selftest.py --machine cpc`, 22 November 2026). The interrupt acceptance and HALT costs come from
  the same rule on the Z80 data sheet's cycle shapes and are not in the vectors.
* **Hardware fidelity**: not measured on a CPC. The chips are our own C, checked against their documented behaviour, and compared
  with MAME 0.289's `cpc6128` driver as a private oracle (27 November 2026): the firmware's boot writes, the interrupt rate, the
  ports' write sequences, the « Ready » screen, instruction timing and a disk load agree; the differences are listed in
  [QUALIFICATION.md](QUALIFICATION.md) (G11): the interrupts' phase from reset, port B's printer bits, the disk's speed (no
  rotation here), the ID a read returns at a track's end, and 1 us in the IM 1 acceptance, which waits for a hardware test.
* **Gameplay validation**: the owner's play test (G14, 27 November 2026): Bomb Jack, Gryzor and Head over Heels played on his PC
  and found working, inputs included. Three games and one person's impression, not a measure; the conversion's own routes are
  3,600 frames each, scripted.
* **Physical latency**: not measured, never claimed.

## 5. Panel (22 November 2026; taken again on 27 November with the routes' fire on the stick's default line)

Eight games of the owner's library (DSK and EXTENDED DSK images, read from the NAS, never copied into the repository), converted on
the pinned CPC 6128 firmware from an empty scratch library, two conversions at a time; each has two routes of 3,600 frames:
**boot** (the start command typed, then nothing) and **play** (the trainers' questions and title-screen keys first, keys only, then
the joystick at random, seeded by the disk; `retrorecomp/cpc_routes.py`). The routes' fire is the stick's default button (pin 6,
bit 4) since 27 November 2026: it was bit 5, which Gryzor does not read, and every figure below was taken again with it.

| Game | Start | Learning (interpreted steps, pass 1 → 2) | Interpreted on boot / play | Play route reaches | Audible frames (play) |
|---|---|---|---|---|---|
| Bomb Jack | `RUN"BOMB` | 3,657,542 → 0 | 0 / 0 | the first level (the pyramids), after its trainer and control menu | 1,038 |
| Gryzor | `RUN"GRYZOR` | 13,606,247 → 0 | 0 / 0 | the first level (the jungle), firing (a score of 200) | 522 |
| Head over Heels | `RUN"HEAD` | 336,120 → 0 | 0 / 0 | its main menu, after a trainer's « (o/n)? » questions | 190 |
| Match Day II | `RUN"MATCHDAY` | 6,088,720 → 0 | 0 / 0 | its match menu | 2,698 |
| Super Hang-On | `RUN"DISC` | 7,514,067 → 0 | 0 / 0 | the race (Africa) | 2,344 |
| Robocop | `RUN"M` | 1,268,142 → 0 | 0 / 0 | the first street | 2,247 |
| Castle Master | `RUN"CASTLE` | 7,331,265 → 0 | 0 / 0 | the castle, in 3D | 311 |
| Dizzy - The Ultimate Cartoon Adventure | `RUN"DIZZYFL` | 5,042,617 → 0 | 0 / 0 | the first room, in play | 2,932 |

For every game: the native run equals the reference interpreter on both routes, every field and every frame's row; the delivered
(compressed) file replayed headless equals both; a quick state saved near the play route's end continues in a fresh process for
600 frames, 13 kinds of damaged state and a missing one are refused; `tools/release_check.py`'s conversion, native_reference,
fallback, packed and states gates pass. The pictures at frames 2,400 and 3,600 of each play route were looked at, and the sound
written as WAV. **Linux** (G13, 27 November 2026): Bomb Jack, Gryzor, Head over Heels, Match Day II and Robocop converted in WSL
(Debian 13) and on Windows from one commit, each from an empty library, give the same learning, the same final checks on both
routes (native, reference and delivered file, every frame's row) and the same multiplayer snapshot digests. No Linux PC with a
real display was used.

**Long routes** (22 November 2026, taken again on 27 November with the routes' new fire): the eight games played 18,000 frames (five minutes: the play route's 3,600, then the joystick
and a start key every 600 frames, so a game that ended goes back into play; the 3,600-frame scripts are unchanged) with the programs
each conversion built. Native equals the reference on every field, drive A's digest included, and every frame's row; the code first
run after frame 3,600 runs on the counted interpreter (0 to 2,565,973 steps), since learning sees the 3,600-frame routes. At frames
6,000, 12,000 and 18,000: Castle Master, Gryzor (scoring) and Robocop in play; Dizzy in its first room; Bomb Jack on its pyramids, then game
over, then its menu; Super Hang-On racing, then its tables and title; Match Day II in a match at the end; Head over Heels stays on
its menu. Random routes, not played games.

**Written disks**: what a game writes on drive A goes to a copy beside it (`datas/games/cpc-<identity>/disk-1.dsk`), read back at the
next start. Every conversion checks it in fresh processes of the delivered file (`--disk-copies`, the report's `disk_writes`): a
copy exactly when the game wrote, a new process starting from it, a copy of the wrong size not read and set aside whole (since 1.15.7; before,
the next write went over it): `disk-1.dsk.unusable-1`, `-2`..., the game starts from its own disk and says « Save unreadable: set aside ». So is a copy
that is no DSK image any more. A copy that another program holds at the start is left alone for the whole run, and the game says that nothing is saved (`native/save_read.h`). No panel
game writes its disk on its routes; an authored program that writes a sector as AMSDOS does (`tools/cpc_reference.py`) shows the
whole path: native equal to the reference with the disk's digest compared, the copy equal to the disk with that sector written, a
fresh process starting from it. A real game too (27 November 2026): **Sport of Kings** saves a meeting through its own SAVE option
(its cassette calls, which AMSDOS sends to drive A): the copy is written, a fresh process starts from it, and the game's « load a
saved game? » brings the meeting back, while on the embedded disk the same keys wait for a tape. Castle Master and Rigel's Revenge
were looked at first: no key writes in the first, the second saves to tape through its own routine.

**Beyond the panel** (27 November 2026, on main `dce6c18d`): three more disks, each for a reason the panel did not cover, converted
from an empty scratch library: **Carrier Command** (code it rewrites in RAM, 7,391 learned windows: the case that showed the chain's
silent bound of 4,096 learned windows, lifted on main), **Dark Side** (the Freescape 3D engine of Castle Master's makers, on another
disk) and **Rigel's Revenge** (a text adventure, its parser and its SAVE to tape). Each converts with 0 interpreted instructions on
both routes and passes every `release_check` gate, with the routes' new fire too.

**Would shared paths help (G16)?** Measured on those three: converted from an empty library, a game learns on a first pass
(Carrier Command 3,962,944 interpreted steps, Dark Side 3,111,544, Rigel's Revenge 284,663) and runs 0 on the second; converted again
with the patterns it learned (what a received path would bring), it runs 0 from the first pass. The native code at the end is the
same (the same native steps, 0 interpreted either way): received paths would add no native instruction, and would save one learning
pass, 12 to 15 s of 60 to 95 s here (a PC busy with other work, not a timed measure). The CPC therefore does not share its paths
(27 November 2026, under the owner's rule of 14 November: sharing that adds nothing useful is declined): a path received from
another conversion would give the player no native instruction and no picture, sound or input that a conversion without it lacks,
only a conversion about 15 s shorter, once per game. What sharing could bring one day is the code a game first runs beyond its
conversion's routes (on the long routes, 0 to 2,565,973 interpreted steps after frame 3,600), but only if played games recorded it
and sent it back; that is not measured, and the CPC's games record nothing from play (its kind, 31, is reserved only). It is recorded in `DECLINED['path_sharing']`
(`tests/test_machine_registry.py`) with G16 `-`; the measure can be taken again if that changes.

Bomb Jack, Gryzor and Head over Heels are delivered for the owner's play test, with a short checklist (G14); he played the copies
converted through the batch (main `aeafa681`) and found them working, inputs included (27 November 2026). `tools/cpc_panel.py`
reads a folder of disks and writes numbers about each one (format, odd tracks, weak and error sectors, the start command), never
their bytes.

**Found on the way**: the native side acknowledged the Gate Array's interrupt after running the acceptance's microseconds, the
reference before; an HSYNC inside them moved the next interrupt, and Bomb Jack lost one while AMSDOS loaded (now acknowledged at
the start of the acceptance, as the machine does). Most CPC games were written for the built-in mono speaker: the sound is mono by
default, the headphone jack's stereo an option (Ctrl+F2).

## 6. Multiplayer

Two seats in rollback (the game's own snapshots: the CPU, the board and, once the game has written it, drive A's disk): joystick 1
on keyboard row 9, joystick 2 on row 6 as the machine wires it, the host typing for everyone. The host's disk A is the match's save:
it travels to every seat and is played in memory; a guest plays the host's disk or, if none comes, the embedded one, never its own
copy; nobody writes a copy during the match, the host writes its own once at a clean end (the previous one kept as `.bak`). The
report's top-level `firmware` record (the system ROM and AMSDOS) makes a room refuse two seats on different firmware. Proved on an
authored game (`tools/netplay_game_smoke.py`: two seats, rollback, latency, loss, a save and load and a restart for everyone, equal
digests), then on the panel's games (22 November 2026, taken again on 27 November with the routes' new fire and the pad's fix):

* the snapshots on all eight (`--snap-probe 2400:300` on the play route of the delivered game): saved twice the same, a snapshot of
  the wrong size refused, and after loading the one of frame 2,400 the next 300 frames give the same digests and pictures again;
* five games on Windows and in WSL (Debian 13), converted from the same commit (Bomb Jack, Gryzor, Head over Heels, Match Day
  II, Robocop; 27 November 2026): the same folded digest of those 301 frames on both systems for each (Bomb Jack's
  `75a8746ce9ab3afb`) and the same final hashes on both routes;
* `tools/netplay_game_smoke.py` on real games, one PC: Bomb Jack, two seats in rollback with 30 ms latency, 10 ms jitter and 2 %
  loss and a restart for everyone at frame 1,500 (61 corrections, at most 8 frames deep, digests equal on every 60th frame of
  3,000); Gryzor with the host's save at frame 1,800 and load at 2,400 for everyone (equal digests).

Two PCs on a home network (27 November 2026, the multiplayer specialist's harness, the same commit on both PCs): Bomb Jack passed at two seats on both passes, in rollback:
3,000 frames, 50 digests equal, the save, the load and the restart on the same frames, « 2 ports » on each side. It took an input delay of 10 frames there; the cause was in how the delay
was measured, and after its correction (`75e6a89c`) the same match between the two PCs took 2. Not done: a match between two people on two PCs.

## 7. G14 checklist for the owner's play test (22 November 2026)

About three minutes a game, on Bomb Jack, Gryzor and Head over Heels as delivered:

1. **Start**: the CPC's screen (« Amstrad 128K Microcomputer », BASIC 1.1, « Ready »), then the start command typed by itself and
   the disk loading (about ten seconds). The three disks carry trainers: Bomb Jack asks « Unlimited Lives (Y/N) ? » then shows a
   control menu (J: joystick, 1: one player); Head over Heels asks three « (o/n)? » questions (N and RETURN each time).
2. **Picture**: colours, centring, no tearing; a border of another colour than the paper is the machine's.
3. **Sound**: mono by default (the built-in speaker); F2's « Sound » row gives the headphone jack's stereo (A left, C right, B in the
   middle), kept per game. Bomb Jack is loud: say if it clips.
4. **Controls**: the pad is joystick 1 (A the fire, as a one-button stick's, B the second fire, Start SPACE, Select RETURN); the keyboard at the CPC's positions,
   Ctrl+Alt+K for the full keyboard. Reactivity is the owner's impression, never a latency figure.
5. **Quick states**: Ctrl+F8, play on, Ctrl+F9; then Ctrl+F1 (help), pause and the restart (Ctrl+Shift+F1). F1 to F9 and F10 go to the game as its f1 to f9 and f0.
   **Ctrl+F5 held is fast loading**: no pacing, no sound, a few pictures a second; not in a multiplayer match. A pad button can press a key of the machine, for a game played at the keyboard ([how](CONTROLS.md#a-key-of-the-computer-on-the-pad)).

**Result (27 November 2026)**: the owner played the three, re-delivered through the batch from main `e6bc5eec` with the pad's fire
fix, and found them working, inputs included (« CPC bien »), then gave G14 (« Ok, je valide le G14 »). His impression of the
games as he saw and heard them; no latency figure, nothing claimed about the hardware.

## 8. Optimisation plan (step 4, 22 November 2026)

Read from the code, not measured: what a CPC frame costs on the player's path and what could cost less. Each change is proved on
its own before any timing (the same pictures, sound and state hashes on the panel's routes, every frame's row, and the snapshot
probe), then timed in one slot on the quiet PC with the maintainer's go ([NEW_MACHINE.md](NEW_MACHINE.md#step-4-optimisation-pass)).

A frame is 19,968 microseconds. For each one the board steps the CRTC and the Gate Array once (`cpc_advance`), and the Gate Array
draws the 16 pixels of that microsecond when it is in the picture (`draw`: 48 x 272 = 13,056 of them). A game runs about 7,000 to
9,000 instructions a frame, each at least one microsecond, so the glue catches the board up after nearly every instruction
(`cpc_next_event` is the next microsecond).

| # | Change | Why | Proof of identical output | Risk |
|---|---|---|---|---|
| 1 | The pens of a byte from a table (`cpc_byte_pens`: four modes x 256 bytes, built once) and each ink's colour kept when the ink is set (`cpc_colour` per pen today) | 13,056 draws a frame, each decoding two bytes bit by bit and looking up three levels per pen | pure functions of the same inputs: every row of the panel's routes and the authored picture checks equal | low |
| 2 | A frame run again after a multiplayer correction draws nothing (the board's `picture` NULL on a silent frame, as its sound) | rollback runs up to 8 frames again; their pictures are never shown | the shown frames' pictures and every digest equal (smoke and snapshot probe with pictures) | low to medium: the frame after the corrections must be drawn whole |
| 3 | Memory reads through a pointer per 16 KiB window, set when the map changes (`cpc_read` switches on the source today) | every read of every instruction | every row equal | low |
| 4 | The board caught up at its next event (the end of the next HSYNC, where an interrupt can be raised, or the frame's end) instead of every microsecond, the bus still catching it up before a port or a write to the screen page | about 7,000 catch-ups a frame become about 312, one a line | every row and the interrupt counts equal on the panel and the authored interrupt and timing programs; native equal to the reference | **medium: for the maintainer's list**: a read that depends on the board's time without going through a port would see it late |
| 5 | The AY's levels mixed without a 64-bit multiply and divide per tick | small | the sound hashes equal | low |

Headless only, not the player's path: the frame rows' hashes (rows are written by the checks, not the game).

**Where it stands (22 November 2026, still not timed).** 1 and 3 are done, each in its own commit, each proved on the eight panel
games converted before and after: every route's final hashes, the 21,600 frame rows of each game (native, reference and delivered
file on both routes), the snapshot probe's digests and every `release_check` gate equal, the hardware self-test 115/115. 5 is
dropped: the division is by a constant, which the compiler already turns into a multiplication, so there is nothing to gain.
2 goes on the maintainer's list instead of being merged: counted on the panel's routes, four games have one frame in 3,600 that
draws fewer than the 13,056 positions (Gryzor 12,870, Robocop 12,968, Head over Heels and Super Hang-On none, a frame the CRTC
ends early); such a frame shown right after a correction would keep pixels of an older frame than without the correction, so the
change could alter what is shown, if only for that frame. 4 is on the same list. Both stay out of the release that makes the CPC
supported (27 November 2026). The timed pass is to come, on the quiet PC with the maintainer's go.

## 9. References

Written from the chips' data sheets and the CPC's documented behaviour; floooh/chips (zlib) and Clock Signal (MIT) read as
documentation, nothing of them copied. No GPL code: the Z80 chain carries a noncommercial licence, so no GPL part may share a CPC
game's executable.

## 10. Known limits

What a player of the supported CPC should know, each one measured or read from the code, none hidden by the word « supported »:

* **Media**: CPC 6128 disk games only (DSK and EXTENDED DSK, or a ZIP holding one). No tapes (`.cdt`), snapshots (`.sna`), CPC
  464 firmware, Plus range or GX4000, IPF or flux images, light guns or AMX mouse.
* **Start command**: read from the disk's catalogue, else chosen from the program names and a trial (« The start command »);
  a disk where neither decides is refused with its candidates and the file that names the program. The trial only sees whether
  a command leaves BASIC: it can pick another part or menu of the same disk, which the player corrects with that file.
* **Disk timing**: the uPD765 completes every operation at once (no rotation, no step time, no overrun); a protection that
  measures time on the disk is not answered, and loading is not slowed as a real drive would.
* **Picture**: one CRTC type (type 1, the 6128's commonest); the monitor window's offsets approximate a monitor.
* **Code beyond the routes**: what a game first runs outside its conversion's routes (3,600 frames each; 18,000 more at the
  extended level) runs on the counted interpreter, shown per route; on the 18,000-frame routes, the panel's standard exports ran
  0 to 2,565,973 interpreted steps after frame 3,600.
* **Runtime feedback**: its runtime-feedback kind is 31 (reserved); the Z80 chain records nothing from play, so its games record
  nothing, so F2 has no row of the fallback hints. What a conversion learns comes from its own routes, as on the MSX; its paths are not shared
  (G16).
* **Measured against an emulator, not a CPC**: the comparison with MAME's `cpc6128` lists five differences (section 4 and
  [QUALIFICATION.md](QUALIFICATION.md), G11), among them the interrupts' phase from reset and 1 µs in the IM 1 acceptance.
* **Written disks**: a game's writes go to a copy beside it, read back at the next start; a second save over a file and a full
  disk are not exercised.
* **Multiplayer**: two seats in rollback, proven by automatic runs on one PC, between Windows and WSL, and between two PCs (section 6); not by
  two people playing.
* **Firmware**: fetched from a pinned source under Amstrad's 1999 permission for emulators (Locomotive BASIC is not named in it),
  or the player's own; nothing is in the installer.
