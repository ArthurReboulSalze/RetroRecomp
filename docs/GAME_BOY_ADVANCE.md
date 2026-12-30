# Game Boy Advance (supported since 1.7.6, open as experimental in 1.7.0)

Status: **supported** (since 1.7.6, on the owner's decision of 14 November 2026: [the exit record](#the-exit-from-the-experimental-status-14-november-2026-supported-from-176); it opened as experimental in 1.7.0). The converter turns a `.gba` cartridge (or a ZIP holding exactly one) into a standalone Windows game (a Linux one on a Debian 13 PC, see the
witness below) with emibios, a free BIOS that comes with the converter, or your own: native code from what the game was seen to run, a counted interpreter for the rest, saves, quick states and the host kit's menus. The
machine is listed by an installation that carries its native files (`GAME_BOY_ADVANCE.available()`), like the PC Engine; there is no
developer switch. The sections below keep their dates: those written before 14 November 2026 speak of the experimental status, which is the one the machine had then.

The five measures stay separate here as everywhere: **native code** (how much of the game runs as generated code, with the
interpreter fallback counted per CPU), **CPU fidelity**, **hardware fidelity**, **gameplay validation** and **physical latency**.
The comparisons below are against the engine's own interpreter, not against hardware or an independent emulator, and "exact" and
"zero latency" are never written without proof. The owner played the delivered exports on 5 and 6 November 2026 and wrote that they work
perfectly; that was a play trial of those files, recorded in [QUALIFICATION.md](QUALIFICATION.md), not yet a decision to leave the experimental status; the decision came on 14 November 2026 (below).

## Scope of the first profile

Converted:

* a `.gba` cartridge, or a ZIP holding exactly one, for one player;
* the ARM7TDMI in ARM and Thumb states, as generated code with a counted interpreter fallback, including routines copied at
  run time from the cartridge into IWRAM or EWRAM;
* the picture (modes 0 to 5, affine layers, windows, blending, mosaic), the four DMA channels, the four timers, the interrupt
  controller, the two Direct Sound channels and the four tone and noise channels, and the keypad;
* cartridge saves of the three families (SRAM, Flash 64 KiB and 128 KiB, EEPROM) and the real-time clock of the cartridges that
  carry one, kept in the converter's own versioned battery format.

Left out of the first profile, and named so (the link cable joined a multiplayer match on 20 November 2026: see "The link cable in a match"): link cable and wireless adapter, multiboot, e-Reader, the Game Boy Player, and the
cartridge sensors (gyro, tilt, rumble, solar light), which come later as host inputs named in the profile. The Game Boy Color is
a Game Boy profile matter, not this one.

## The BIOS

No BIOS file is needed since 1.20.0: a new game is made with **emibios**, a free BIOS that comes with Retro-Recomp. A player who prefers
the original chooses **My own BIOS** in **Options > Machines > Game Boy Advance** and gives their `gba_bios.bin`, which is checked by its
SHA-1 and never supplied or published. Either way the BIOS is translated to native code like the cartridge, and the game holds it: it is the player's
own, with its cartridge, not to be passed on. No high-level emulation of the BIOS calls is used.

[emibios](https://github.com/coolbho3k/emibios) 0.2.2 is by coolbho3k and contributors, under the LGPL 3 or later
([notice, licences and source](../licenses/emibios.md)).

* **Which BIOS a game takes** follows the Neo Geo's rule ([NEOGEO.md](NEOGEO.md#neofree-bios), `retrorecomp/bios_choice.py`): emibios for a game never
  made, whatever is set; a game made with the player's own BIOS keeps it until they choose, on a card that asks once or in Options; the command line never
  asks (`--gba-bios FILE`, or `--gba-bios emibios`). The report and the game's card name its BIOS.
* **What a player sees.** For about four and a half seconds a game starts on emibios's own screen, which shows the cartridge's title and code.
* **Saves** are the same file whatever the BIOS. **Quick states** belong to one BIOS, since a state is often taken inside its code: one of another BIOS
  is refused, the game says why and goes on. One made before 1.20.0 counts as made with the original. **In a match** both players need the same BIOS: the
  room says so, and which choice to make.
* **A changed emibios** is accepted as the player's own file (`gba_bios.layout` tells it by how it is laid out). The report says that it is
  neither the original nor the one that comes with us, with its SHA-256. Any other file is refused.
* **Where it comes from.** Its author says that it is not meant to hold or use the original's code: it matches what the original was seen to do,
  started from the BIOS of Cult-of-GBA, and was written in part by AI models kept away from the original. We compared the two files by a program that
  shows lengths only: 642 of the 16,384 bytes are the same at the same place, and five runs of 24 bytes or more are common, the longest being a table
  of sines (519 bytes) and the arc tangent routine (137 bytes: a short formula whose 34 instructions are the same, as they already are in Cult-of-GBA's).
* **What was checked** (30 December 2026, our engine, on Windows unless said). emibios's own test program, whose expected results, registers and timings are those of the
  original: 531 of 531 with each of the two BIOSes. jsmolka's BIOS test: passed with each. Metroid Fusion over 27,000 frames of one route, against the
  same game with the original BIOS: after the start-up, the same pictures but seven, the same save file, and the notes as close as two runs on the same BIOS.
  Three games of one test program (the original, emibios, an emibios changed and built from the source we ship): each loads its own quick state and refuses
  the two others, two seats of the same one pass over the link cable and on a shared console, and the room tells any two of them apart.
  On a Debian 13 PC, Metroid Fusion made with emibios gives the same picture and the same sound as on Windows on each of 9,000 frames, 0 instructions
  interpreted. The owner played both copies of Metroid Fusion and saw no notable difference. emibios's author reports the whole commercial library tried, not each game to its end.
* **Known limit: the BIOS's sound driver** (calls 0x1A to 0x1E, 0x28 and 0x29), which plays the music of about ten games that emibios's author lists. We have
  run no game that uses it, and emibios's test program covers the two other sound calls only (note frequency and sound bias). Of the 206 cartridges we
  could read, none calls 0x1A to 0x1E where we looked (the library's own call stubs); five hold a call to 0x28 or 0x29: Ninja Five-0, Kirby - Nightmare
  in Dream Land (0x28 only), and Teenage Mutant Ninja Turtles, Battle Nexus and the Double Pack of the two. A player who hears wrong music in such a game
  can choose their own BIOS.

## The engine

The recompiler and the machine runtime are `mstan/gbarecomp` (PolyForm Noncommercial 1.0.0; the maintainer holds the author's
permission, recorded in `THIRD_PARTY_NOTICES.md` like the other mstan engines), pinned by commit in
`retrorecomp/gba_conversion.py` (`ENGINE_REV`) and downloaded at that revision on the first conversion, never copied into this
repository. Its CPU core is the engine's own submodule `arm-recomp-core` (MIT), kept at the revision the engine records.
Our fixes are carried as anchored patches on a staged copy ([UPSTREAMS.md](UPSTREAMS.md)), not as a fork. The engine's netplay,
mod, upscaling and launcher parts are not used. The two engine files derived from mGBA (MPL-2.0, the optional high-level
BIOS) are not used either.

What a trial on 5 November 2026 established (a development measurement, not a qualification, on one revision of the engine):

* **CPU, one instruction at a time.** Against the public SingleStepTests ARM7TDMI vectors (45 files of 50,000, MIT, generated
  from a model, not from hardware): the engine's interpreter agrees on 93.96 % of all of them (2,250,000), and its generated code on
  91.08 % of an evenly spaced sample of 45,000 (figures of 5 November 2026, with the 30 patches of that day). What disagrees is the three coprocessor families (not implemented in generated code),
  encodings with R15 as an operand and other architecturally unpredictable cases, the carry flag after a multiply, and a tail that
  is now explained (below). Generated code agrees on every sampled branch, exchange, shift, load and store family, and on
  software interrupt entry in all seven modes.
* **Unseen cartridges, no per-game file.** Four commercial cartridges the engine had never been given ran headless with its
  default analysis: one ran its scripted generic input to the end with no interpreted instruction, two reached gameplay scenes
  with a few dozen distinct addresses on the interpreter, one stopped on a generated call-stack overflow. This is native code
  coverage only: the scripted input is not play and validates no gameplay.
* **Authored hardware tests** (jsmolka's gba-tests, MIT): the ARM, Thumb and BIOS tests pass; the VRAM mirror test, the three
  save tests (halfword stores to the save bus) and the no-save read test fail.

The gaps this trial found are closed as general fixes on the staged copy, anchored like the other machines' patches and listed in
[UPSTREAMS.md](UPSTREAMS.md) (stage 3 of the plan): the generated call-stack overflow seen on one cartridge (a general cause:
an interrupt handler left its call-return entries behind), Thumb `CMP PC, Rm` lowered as an exception return, the 32 KiB VRAM
mirror, halfword and word stores to the 8-bit save bus, reads of the save window of a cartridge with no save chip, the FIQ
register bank on interrupt entry. With them the authored ARM, Thumb, BIOS, memory and save tests all pass, and the call-stack
fix leaves three of the four cartridges bit for bit unchanged. What stays open: about 250 single-instruction vector failures
not explained (the coprocessor families, unpredictable encodings and the multiply carry among them), which the independent
evidence of stage 5 is for.

## What the conversion loop did on the four cartridges (5 November 2026)

Each cartridge went through `gba_conversion.convert` (two passes, a 600-frame boot scenario with no key and a 1,200-frame scripted
scenario, the player's BIOS, a headless host, nothing from the cartridge kept in the repository). A development measurement of
**native code coverage and of agreement between our generated code and the engine's own interpreter**; it is not CPU fidelity,
hardware fidelity or gameplay validation, and the interpreter is the engine's, not an independent oracle.

| Cartridge (by what it exposed) | Interpreted after the loop | Generated code against the engine's interpreter |
| --- | --- | --- |
| An authored ARM test | none | same picture, same cycles on both scenarios |
| One with a generated call stack overflow before the fix (a routine of 864 bytes the cartridge holds twice) | none (19 entries learned, the two copies read as one source) | boot same; the scripted scenario ended in the same scene with 135 pixels of a title animation different at frame 400, which came from where the two runs stopped, not from the machine (see the correction below): equal at 400 frames now |
| One that reaches menus quickly | none (21 entries learned) | same picture, same cycle count (228,998,554) on both scenarios |
| Two large action cartridges | none (the first needed no entry learned, the second 26) | same picture, same cycles |

Two causes had made the cycle counts of the generated code and of the interpreter drift on the third cartridge, and both were
the harness's or the engine's accounting, not the CPU: a store to WAITCNT charged the opcode fetch of that instruction with the
new wait states in the interpreter and with the old ones in the generated code (the hardware had fetched it already: the
interpreter follows the generated code now), and a scripted key word was applied between two dispatches, at different cycles in
the two modes (it is applied inside the VBlank tick now). A one-cycle offset at the end of a run is how the engine stops; the
report tolerates two cycles and says so.

**Correction of 5 November 2026 (the panel of stage 6).** Three things in this table were weaker than they read. (1) The "same cycles"
were the engine's `cycles=` of its final line, which is the cycles of its idle pump (the waits in HALT): it stops growing after the first
seconds and read 62,191,750 on three different cartridges, so it never compared anything. (2) A cartridge with a clock (Pokémon
Emerald) read the host's wall clock, and the interpreter replay lasts a hundred times longer than the native run, so the two saw different
seconds; every check now starts the clock from a fixed time and advances it with the guest's cycles, and a person playing keeps the host's
clock. (3) The interpreter left a bounded run as the frame counter changed, the generated code at the first VBlank unwind after it: on an animated
screen the final pictures differed by one step with equal CPU state (Emerald at frames 288, 290 and 600; the 135 pixels of the second
cartridge). The interpreter alone now waits for the same VBlank (two more anchored patches, `docs/UPSTREAMS.md`). What is compared now, for
each scenario, is the final picture, the guest's cycle count at the first VBlank after the frame limit (the same machine cycle in both
modes) and a hash of work RAM, IWRAM, VRAM, OAM, palette and I/O registers and one of the CPU registers taken there. Emerald agrees
on all of it at 600 frames (168,734,720 cycles, equal hashes); the cartridges of this table were replayed with the stronger check
on 6 November 2026 (next section).

## The panel of stage 6 (5 and 6 November 2026)

Six cartridges through the whole conversion (`convert`, the player included), one at a time, on a Windows PC, with the engine of the last section
of `docs/UPSTREAMS.md` (47 patches; 44 at the 1.7.0 panel). Scenarios: `boot` (600 frames, no key) and `generic` (3,600 frames, a script that presses A, Start, then Right and taps A
and B; it reaches menus and first scenes and proves nothing about gameplay). For each scenario the generated code and the engine's own interpreter run
alone and are compared on the final picture, the guest's cycle count at the first VBlank after the frame limit, a hash of work RAM, IWRAM, VRAM, OAM, palette
and I/O registers and a hash of the CPU registers. The clock of a cartridge that has one starts from a fixed time and follows the guest's cycles in every
check. The interpreter is the engine's, not an independent oracle.

| Cartridge | Save (header, engine) | Native = interpreter, 2 scenarios | Interpreted instructions (boot, generic) | Conversion | Packed player |
|---|---|---|---|---|---|
| Pokémon Emerald (BPEE, 16 MB) | Flash 128 KB, Flash 128 KB | yes | 0, 0 | 1,382 s | 37.9 MB |
| Mario Kart Super Circuit (AMKE, 4 MB) | Flash 64 KB, Flash 64 KB | yes | 0, 0 | 677 s | 13.1 MB |
| The Legend of Zelda: The Minish Cap (BZME, 16 MB) | EEPROM, EEPROM | yes | 0, 0 | 594 s | 23.0 MB |
| Pokémon Mystery Dungeon: Red Rescue Team (B24E, 32 MB) | Flash 128 KB, Flash 128 KB | yes | 0, 0 | 767 s | 47.3 MB |
| Super Mario Advance 2 (AA2E, 4 MB) | EEPROM, EEPROM | yes | 0, 0 | 1,173 s | 16.5 MB |
| Golden Sun (AGSE, 8 MB) | Flash 64 KB, Flash 64 KB | yes | 36,339, 17,740,494 | 546 s | 15.9 MB |

The packed player of each runs 600 frames hidden and silent with return code 0 and a non-empty picture and sound; that is a smoke test of the player, not
gameplay. Golden Sun draws a single colour at frame 600 (its own slow start, the same picture in both modes) and a scene of the village at frame 3,600. The five
first rows have no instruction left to interpret on the tested scenarios; that is a coverage of those scenarios, not of the game.

What the panel found, in the order it happened (each one is a patch of the engine, `docs/UPSTREAMS.md`, found by the comparison and by no other check):

1. **The clock.** A cartridge with a clock read the host's wall clock; the interpreter replay lasts a hundred times longer than the native run, so the two saw
   different seconds. The checks start the clock from a fixed time and advance it with the guest's cycles; a person playing keeps the host's clock.
2. **The end of a run.** Three different ways of ending a bounded run in the two modes gave pictures one step apart (Emerald), a frame later (Golden Sun) or no
   state at all (Mario Kart at 600 frames). Both modes now end on the VBlank where the state was taken.
3. **The engine's `cycles=` line.** It is the cycles of the idle pump (waits in HALT), constant at 62,191,750 on three cartridges; it compared nothing. It was
   replaced by the guest's cycle count and the two hashes.
4. **HALT inside a bridge.** A game whose own loop runs from RAM is interpreted through a bridge. The bridge did not wait in HALT as the runner does, so the game went
   on while the machine should have waited for its interrupt: native and interpreter parted at frame 290 to 300 of Golden Sun, with equal cycle counts at the
   limit. This touches every game that has a bridge; the cartridges above were replayed after the change.
5. **The bridge's length and its yield.** The engine stops a bridge after 200 million interpreted instructions, which killed Golden Sun (a working game, its main
   loop is a bridge). The count now restarts when the work RAM changes at a VBlank; a bridge whose work RAM never changes is still stopped and named (checked
   with a program of our own: exit code 3 after 15 s). The bridge also leaves at the VBlank yield point of the generated code, as the player's frame step needs:
   without it the packed player of Golden Sun never returned from its first frame (test killed after 900 s).

### Golden Sun

Its main loop and part of its code run from work RAM. Of the 37 RAM addresses the engine had to interpret on the first run, 21 resolve to a copy in the
cartridge once the probe records the bytes found at the time of the miss (the RAM at the end of a run is another routine's), and the report says why the others stay
interpreted (`unresolved_reasons`). The remaining ones have no copy in the cartridge: 15 Thumb routines in `0x02008030..0x02008436` and an ARM routine in IWRAM at
`0x03000828` (326,128 bridges in 3,600 frames) are code the game decompresses or writes at run time. The interpreter counted them (17.7 million instructions in
3,600 frames, 62 million before the changes above). They are native since 7 November 2026 (section "Code the cartridge does not hold", below).

What this table does not say: gameplay validation (none), hardware fidelity beyond what the authored test ROMs check, physical latency, the Linux player (built by the
witness below, never played) and any cartridge outside the six.

## Multi-language cartridges: the in-game language and the save (6 November 2026)

The language of a game is the game's own, chosen in its own menus; the converter does not touch it (the interface language of Retro-Recomp is another thing,
`F7` in the player). Two European or multi-language cartridges were converted and driven with the player itself (the delivered executable, hidden and silent,
with a key script and a scratch data folder; the last picture of each run was looked at).

| Cartridge | Conversion | Interpreted (boot, generic) | What was seen |
|---|---|---|---|
| Sonic Advance 2 (USA; En, Ja, Fr, De, Es, It; Flash 64 KB, 16 MB) | 1,045 s, 30.7 MB packed | 0, 0 | With no save the game asks "SELECT A LANGUAGE" (six choices). Choosing Deutsch gives the German name screen (NAMEN REG.); after the name is registered the game writes its 64 KB save. Started again with that save and no key: no language screen, the German title ("START DRÜCKEN") at 1,500 and 2,000 frames, the save file unchanged. The same executable with no save shows the language screen again. |
| Alien Hominid (Europe; En, Fr, De, Es, It; EEPROM, 8 MB) | 629 s, 11.8 MB packed | 0, 20.6 million | The language screen works (Italiano gives "PREMI START" and the Italian menu). This game does not keep the language: the 512-byte save is identical after choosing English and Italian, and the game asks again at the next start, so it proves the choice but not its persistence. |

What this shows: the cartridge save written by the player carries the game's own language setting across a restart, for the cartridge that stores it (Sonic Advance 2),
and a cartridge that does not store it writes the same bytes whatever was chosen (the player adds nothing). It does not show every language of every cartridge, the Japanese
text of any game, or that a save from real hardware is read back: the saves here were written by the player. On the restarted Sonic Advance 2 the demo that
follows the title ran 1.09 million instructions on the interpreter in 3,000 frames (code that the two scenarios of the conversion never reached; counted, reported, and
learned by the next conversion).

## The Linux witness of the six cartridges (6 November 2026)

One pass, on a Debian 13 PC (Python 3.13, GCC 14, Ninja), of the six cartridges of the panel through `batch` from the tree to merge: the files
of the commit `31e39aee`, taken with `git archive` (no leftover of earlier runs), with `linux = 'witnessed'` as the only change (the gate of
`platforms.require_backend` refuses a conversion on Linux while the profile says `pending`). The commit after it changes this page only, so the merged
tree equals the witnessed one except for that flag and this page. The run started from an empty library of observed entries, with three passes at most, and
took 316 minutes for the six, one at a time.

| Cartridge | Native = interpreter, boot and generic | Picture hash and guest cycles equal to the Windows run | Interpreted instructions, boot / generic (Debian) | Windows panel |
|---|---|---|---|---|
| Pokémon Emerald | yes | yes, both scenarios | 0 / 0 | 0 / 0 |
| Mario Kart Super Circuit | yes | yes, both | 0 / 0 | 0 / 0 |
| The Minish Cap | yes | yes, both | 972 / 1,450,569 | 0 / 0 |
| Pokémon Mystery Dungeon Red | yes | yes, both | 0 / 0 | 0 / 0 |
| Super Mario Advance 2 | yes | yes, both | 0 / 0 | 0 / 0 |
| Golden Sun | yes | yes, both | 43,087 / 38,805,055 | 36,339 / 17,740,494 |

What it says: on a second operating system, a second compiler and the Linux linker, the generated code of six cartridges equals the engine's own
interpreter on the final picture, the guest's cycle count and the state hashes at the first VBlank after the limit, and the final picture hash and the
cycle count equal the Windows ones in the 12 scenario runs. Two things were found on the way: GNU ld needs the engine's four mutually recursive static
archives in one `--start-group` (both CMake templates now have it, for non-Windows builds only; the Windows build is unchanged), and the gate above.

What it does not say. The interpreted counts of the Minish Cap and Golden Sun differ from the Windows panel: the Windows runs started from entries observed in
earlier runs, the Debian pass from none and stopped after three passes, so the two counts are not a comparison of the platforms and are not proven to be
anything else either; the checks above hold with them (the interpreter is counted, as always). The Linux player was built and packed by the same pass but
nobody played it and nothing was timed: gameplay validation, hardware fidelity and physical latency are untouched by this witness.

## Code the cartridge does not hold: guarded native RAM code (7 November 2026)

Some games build code in work RAM that no stretch of the cartridge holds (a decompressed overlay, a routine written word by word by another one). Until then
such a routine was interpreted, counted, and left in the report as "no copy". Now the converter makes it native under a guard, in four steps, all in the
Game Boy Advance files (`gba_analysis.py`, `gba_conversion.py`, three patches of the engine in `gba_patches.py`):

1. **The probe records the bytes** found at a RAM address when the game first reaches it with no generated function, once per *version*: a new sample is kept when
   it differs from the recorded ones outside the words that have already taken eight different values (up to 256 versions an address). Before, eight whole-hash
   versions were used up by one routine whose caller rewrites two arguments in its literal pool, and the routines that followed in the same place were never seen.
2. **The converter keeps them in memory only** (`RamCode`). They are derived from the cartridge, so they are not paths: the paths library still holds numbers
   about the cartridge and nothing else, and the bytes of a version reach the generated code of the player's own game (which holds the cartridge anyway) and no
   file of the repository or the library. The generator is given the cartridge followed by those bytes (`generator_image`, each block aligned like its RAM address,
   a zero gap after it, at most the 32 MiB window of the bus; beyond that the routine stays interpreted, reported as RAM code still reached by the interpreter).
3. **The versions are told apart.** The generator keeps one function per address, so the first version of a routine keeps its address and the next ones are named
   at the mirrors of the work RAM (IWRAM repeats every 32 KB, EWRAM every 256 KB); the guard of the generated code compares bytes and uses the live address, so the
   mirror is only a name. The same rule now applies to copies from the cartridge: two overlays swapped into the same IWRAM address from different cartridge offsets
   used to collapse into one native function.
4. **Arguments are not code.** A word that took eight or more values across the versions of a routine is an argument its caller writes into the routine's
   literal pool (read by the routine from the live RAM). It is declared to the generator as a data range and the guard of the fragment does not compare it
   (an engine patch; the generator refuses a control flow that enters a declared data range, so an instruction word taken for an argument stops the conversion
   instead of being compiled stale). One version per code shape is built.

What the guard still is: a fragment of at most 64 bytes is entered only if the live bytes equal the bytes seen (outside the argument words), and a routine whose bytes
are none of the versions seen goes to the interpreter, counted, as before. The report names the numbers (`native_coverage.ram_code`: addresses, versions, entries,
argument words, bytes added to the image) and the reasons that remain.

Measured on 7 November 2026 on a Windows PC (the same probe scenarios as the panel, three passes asked and up to two settling ones (four since, see the Linux section below), native equals the engine's interpreter in
both scenarios, final picture hash and guest cycle count identical to the 1.7.0 panel):

| Cartridge | Interpreted instructions, boot / generic, 1.7.0 | Now |
|---|---|---|
| Golden Sun | 36,339 / 17,740,494 | 0 / 32,394 |
| The Minish Cap | 0 / 0 (Debian witness: 972 / 1,450,569, see above) | 0 / 0 |
| Pokémon Emerald | 0 / 0 | 0 / 0 |

Golden Sun's 40,656 calls of the IWRAM routine (three code shapes, three argument words) are native; what is left is two Thumb routines of EWRAM seen on the last
pass. The packed players of Golden Sun and the Minish Cap run 600 frames hidden with return code 0, sound and no interpreted instruction. The Minish Cap now
reaches 0 / 0 in the first pass because its paths are in the library of the machine that converted it; the Debian witness above started from an empty library.
Played: the owner played the delivered Golden Sun and Minish Cap of this stage on 7 November 2026 and wrote that they work perfectly (a play trial of the exports, not a measure of gameplay validation and not a decision to leave the experimental status). Not measured: gameplay validation (no route of ours), the Linux player with this code, a cartridge whose RAM code does not fit the 32 MiB window.

## The wider panel (7 November 2026)

Four more cartridges chosen by the owner, through the whole conversion (`batch`, online covers on, the player included), one at a time, on a Windows PC, with the tree of
7 November 2026: a second Flash 64 KB cartridge, three SRAM ones, and one (Metroid Fusion) whose code the engine finds entirely by itself. Scenarios: `boot` (600 frames) and `generic` (3,600 frames), compared with the engine's own interpreter as in the panel above.

| Cartridge | Save (header) | Native = interpreter, 2 scenarios | Interpreted instructions (boot, generic) | Paths learned (ROM roots, RAM copies) | Packed player |
|---|---|---|---|---|---|
| Advance Wars (USA, Rev 1) | Flash 64 KB | yes | 0, 0 | 528, 3 | 9.6 MB |
| Castlevania: Aria of Sorrow | SRAM | yes | 0, 0 | 26, 5 | 21.2 MB |
| Metroid Fusion | SRAM | yes | 0, 0 | 0, 0 | 20.8 MB |
| Wario Land 4 | SRAM | yes | 0, 0 | 26, 0 | 19.5 MB |

Every report names `FULLY_STATIC` for both scenarios and an embedded libretro cover; none needed RAM code. The packed players run 600 frames hidden with return code 0,
sound and no interpreted instruction. Nothing was found that needed a change: the four were converted by the tree of the previous stage as it stands. What this
adds is breadth of cartridges and save types (ten cartridges in all); it is not gameplay validation, and nobody of ours played these four.

### The Linux player played by script (7 November 2026)

The witness above converted on Linux but never ran the Linux player. On 7 November 2026 two cartridges were converted on a Debian 13 PC (GCC 14, Python 3.13,
Ninja, an empty library) from the tree of the same day and their Linux players were run under Xvfb, with the window, the OpenGL renderer and vsync on, the
sound device replaced by SDL's dummy driver, and the same key script as the Windows players (`generic`: A, Start, Right, taps of A and B), for 1,800 frames.

| Cartridge | Conversion on Debian | Native = interpreter (2 scenarios) | Picture at frame 1,800 | Sound counts (samples, non-zero, peak) |
|---|---|---|---|---|
| Golden Sun | 34 min 29 s, five passes | yes | SHA-256 equal to the Windows player's (`2904e7e6…`) | 987,391, 622,846, 21,408: equal |
| Metroid Fusion | 21 min 15 s, one pass | yes | SHA-256 equal to the Windows player's (`1a1ae4f4…`) | 987,911, 852,299, 32,767: equal |

The pictures and the sound counts are those of the Windows players, to the last bit, and the final picture hash and the guest's cycle count of both scenarios in the
reports equal the Windows ones. The window ran at the display's rate (about 31 s for 1,800 frames). This is a scripted run, not a person playing; the owner decided on
7 November 2026 that it counts as the cross-OS witness of gate G13. The sound counts are counts: the sound itself was not heard, nor recorded.

One thing the pass showed about the converter, not about Linux: Golden Sun converted from an **empty library** ends its passes with millions of interpreted
instructions on the generic scenario (boot: 0), where a machine whose library already held the paths of earlier runs ends at 32 thousand. With two settling passes
(five in all) the Debian pass ended at 5.3 million. With **four** (`SETTLING_PASSES`, seven in all, only while the last pass still taught something) a conversion
from an empty library on a Windows PC took 16 min 23 s in all, the player included, and ended at **3.9 million** (passes 5 to 7: 5.35, 4.17, 3.86 million); the
report counts no unresolved miss at the end, the last three addresses having been turned into paths by the last pass. The picture and the cycle count are the same as
with the full library. So every pass peels one layer (a routine reached only once the one before is native) and seven are not enough for this cartridge from
nothing; what is not found when the passes stop is interpreted, counted, and kept (the paths are saved before the long replay), so a second conversion of the same
cartridge continues from there. The figure of the table above (32 thousand) is that of a converted-again cartridge; the page does not promise it for a first conversion.

## The verdict is enforced, and a first conversion converges faster (12 November 2026, 1.7.3)

**A conversion that differs from the interpreter fails.** `validation_failures` (`gba_conversion.py`) reads the native runs against the engine's own
interpreter, and `convert` raises `ConversionError` when a native run errored, when a scenario was not replayed, or when the picture, the guest cycle count,
the memory hash or the CPU hash differ. Before, a native run that errored did not count as a difference and a mismatch did not stop the conversion. Proved on an
authored cartridge with a forced mismatch (`induced.py` of the maintainer's scratch folder): the conversion is refused, no report and no game are written. A batch
that fails with received rows converts the cartridge once more without them (see *Paths*).

**The bridge proposes its callees.** When the engine reaches a routine with no generated function it interprets it *with its whole call subtree*, and until now the
callees of that subtree became visible one layer per pass: each pass found the next layer of calls and the conversion needed as many passes. A patch of the
probe host (`rr_bridge_callee`, in `gba_patches.py`, 52 patches in all) records, while the bridge interprets, every `BL`/`BLX` target and every computed
non-return jump (`BX`, `MOV PC`, `LDR PC`) as a miss with count 0 ("bridged x0"); the next pass has them as roots. It does not propose a return (a transfer that
closes a call the bridge opened, an exception return, the stop address), only exact work-RAM windows, one target once, and it saves the proposals once every 32
new targets and at the end. Native equals the engine's interpreter on every scenario of every cartridge below; a proposed address the generator cannot use is
refused as before and the conversion fails visibly. It is the recorder, not the generated code, that changed: the paths the first pass learns are numbers about the
cartridge, like all others.

Measured on 12 November 2026 on a Windows PC, four cartridges from an **empty** library (a scratch one), three passes asked, `--jobs 1`, the PC being used for
other work (the times are not a benchmark):

| Cartridge | Interpreted, pass 1 (boot / generic) | Passes to 0 / 0 | Total time |
|---|---|---|---|
| Advance Wars (USA, Rev 1) | 2,044,548 / 60,656,952 | 2 | 49 min |
| Golden Sun | 2,581,873 / 72,238,564 | 5 (3 asked, 2 settling) | 22 min |
| The Minish Cap | 1,636,808 / 19,684,139 | 3 | 18 min |
| Pokémon Emerald | 106,192 / 3,782,142 | 2 | 41 min |

Most of the time is the long replay of the scenarios with the interpreter alone (Advance Wars, 45 minutes of the 49), not the passes. Golden Sun from an empty library
took seven passes and ended with 3.86 million interpreted instructions in generic before the patch; with the first version of the patch it took four passes (19.6 minutes) and 0;
the version with the guards above takes five, one more settling pass, and reaches the same 0 / 0. Not measured: a Linux conversion with the patch (asked of the Debian slot), cartridges outside these four.

## Thumb blocks with an empty register list, and the loads left (12 November 2026)

ARM7TDMI stores the program counter plus six (not plus four) when a Thumb `STMIA` or `PUSH` has an empty register list, and transfers sixteen words
(the register base moves by 0x40). Two engine patches (`interpreter.cpp` and `arm_codegen.cpp`) give the interpreter and the generated code that stored value.
`tools/gba_vector_selftest.py` on the SingleStepTests/ARM7TDMI vectors (a model's behaviour, not hardware): the `thumb_empty_list` class falls from 138 to 76 of the
interpreter's vectors and from 4 to 2 of the generated code's (two stores of the class are now agreed; the overall agreement is 93.96 % and 91.08 % as before,
the class was a few vectors out of 2.25 million). What is left in the class is the **loads** (`LDMIA`/`POP` with an empty list), a hardware behaviour the engine does not model; the
class is narrowed to them, a store that still fails would be counted as `other`, and `other` is 0. The patch moves the Game Boy Advance game stamp with the others.

## The silent caps are counted (12 November 2026)

Four limits of the guarded RAM code were silent: the report now counts them in `native_coverage.ram_code.caps`:
`versions_refused_by_the_converter` (the converter keeps at most 256 versions of an address), `addresses_capped_in_the_probe` (the probe's own bound; it writes
`CAPPED address n` into the miss-bytes file the converter reads), `versions_without_a_mirror` (a version that cannot be named at a work-RAM mirror) and
`image_over_the_cartridge_window` (the RAM code that does not fit the 32 MiB bus window and stays interpreted). A figure above zero is a reason a routine is
interpreted, shown beside the instruction counts; it is not a defect by itself.

## The fresh process: states, saves and route depth (12 November 2026)

The checks were made in one process. `tools/gba_fresh_process.py` (`state`, `save` and `keys` subcommands; 34 tests that need no ROM) runs the **delivered**
executable in separate processes and compares what comes out. The player has a test switch for it, `RETRORECOMP_GBA_STATE=save@N,load@K=N`, read by
`native/gba_machine.cpp` (saves the quick state at guest frame N, or loads it at frame K, in a hidden player; the switch is the one thing that moves the Game Boy
Advance game stamp in this item, together with the engine patches).

* **G6, states.** Metroid Fusion: a state saved at frame 1500 of a run, then a *new* process started from the cartridge and loaded at frame 2: 200 frames later the
  picture's SHA-256 is the first process's (a control run that does not load differs). The second route (no key, saved at frame 600, loaded at frame 5, 300 frames
  later) is equal too. Both players ran with 0 interpreted instructions. The state file is 586,348 bytes.
* **G7, saves.** Sonic Advance 2 (a 64 KB Flash chip): process A, from no save, picks the language and enters a name (`sonic_advance_2_save_write.keys`) and the
  cartridge writes the file (8,140 bytes differ from the erased fill, 29 distinct values: not trivial); process B, with that file and no key, shows the saved game
  (Sega logo, title) where a control with no save asks for the language; the file is identical after process B. One cartridge, one chip family; EEPROM and SRAM
  were not exercised this way.
* **G9, route depth.** Four scripted routes in `tools/gba_routes/`, run on the delivered players at several lengths and in several processes, 0 interpreted
  instructions on every run (`FULLY_STATIC`, no miss): Advance Wars from the title to Nell's lesson on the first Field Training map (about frame 5,000, 10,000
  frames run), Wario Land 4 from the title to Entry Passage with Wario in play (about frame 4,200, 10,000 frames), Metroid Fusion from the title through the long
  opening story to Samus under control in the Navigation Room (about frame 24,000, 30,000 frames run) and the Sonic Advance 2 pair above. They are what the player
  sees in the first minutes of play, not a level or a boss. No bug was found by these runs.

All of this is native code coverage and a comparison of one executable with itself in another process. It says nothing about gameplay validation or hardware fidelity.

## The cost of a frame (12 November 2026)

`tools/gba_frame_cost.py` (12 tests, no ROM) measures the host time of the same frames of a cartridge in the probe host, native and with the interpreter alone,
interleaved A/B, the best of N, with a banner that asks for a quiet PC. It states **host time**; it is not a latency, not a cost on the player's machine and not a
comparison with a real console. Its plumbing was exercised on a normal PC on 12 November 2026 (2.3 ms a frame on a busy machine, which is not a figure); the quiet-PC pass is not
done and no figure is claimed here.

## Independent evidence (stage 5)

Two tools are in the repository, both outside the converter's path and run on demand; the test material is downloaded by the
player and stays outside the repository (hashes and counts only are written here).

* `tools/gba_hardware_selftest.py` converts the authored hardware tests (jsmolka's gba-tests, MIT) through the converter's own
  probe and judges the final picture against the suites' passing screen. The eight self-checking suites (ARM, Thumb, memory, BIOS and
  the four save variants) **pass**, all with the same picture, none with an instruction on the interpreter once the observations of
  a first run are learned; the three picture tests are not judged and are never counted as passed.
* `tools/gba_vector_selftest.py` (with `tools/fetch_gba_vectors.py`, pinned to revision `e3097d88`, 45 files of 50,000) stages the
  patched engine and runs SingleStepTests/ARM7TDMI (MIT, generated from NanoBoyAdvance: a model, not hardware) against the engine's
  interpreter (all 2,250,000 vectors) and the generated code (a sample of 45,000). On 5 November 2026 with the 30 patches: the
  interpreter agrees on **93.96 %** (the 136,000 failures are 75,516 coprocessor instructions, 11,554 multiply carries, 48,476
  encodings with R15 as an operand and unpredictable cases, and **385 other**, of them 247 `LDM`/`STM`, 88 Thumb `LDM`/`STM` and 50
  `PUSH`/`POP`); the generated code agrees on **91.08 %** (3,000 coprocessor, 230 multiply carry, 774 R15, **11 other**). The patches
  moved the interpreter by about 18,000 vectors (the FIQ bank on interrupt entry among them) and the generated code by 12. The
  coprocessor instructions are not implemented in generated code, by the engine's design, and the multiply carry and R15 cases are
  where the model and the architecture's unpredictable results meet. This is CPU fidelity against a model, not against hardware.

  **The tail, explained on 7 November 2026** (the raw log of that run decoded, no new run; `tools/gba_vector_selftest.py report` now names two more
  classes and the unexplained count is 0 in both checks). Of the 385: 247 are ARM `LDM`/`STM` with the S bit (user bank) **and write-back** in a banked mode
  (FIQ, IRQ, supervisor, abort, undefined), an encoding the architecture leaves unpredictable and for which the model chooses one base register and one set
  of written-back registers; and 138 (88 Thumb `LDMIA`/`STMIA`, 50 `PUSH`/`POP`) are Thumb block transfers with an **empty register list**, where the
  ARM7TDMI transfers R15 and moves the base by `0x40`. The model has that behaviour; the engine's interpreter and its generated code do not. The 11 of
  the generated code are the same two classes (7 and 4). So nothing in the tail is a defect in the transfers of real registers; the Thumb empty list is a
  known hardware behaviour that is not modelled (hardware fidelity), not seen in the games of the panel, and not worth an engine patch before a game needs it.

### jsmolka's gba-tests (4 December 2026)

jsmolka's gba-tests (commit `a7113b67`) were converted like a player's game on tree `4b717435` (1.12.1) and run headless. Eight of the nine self-checking ROMs pass, with native
code and with the game forced onto the interpreter alike, and with no interpreted instruction in the native runs. `nes.gba` fails its check 001 on both: it overwrites two
instructions the processor has already fetched, and the engine's interpreter does not model that prefetch. That code runs from VRAM, so even the native game runs it on the
counted interpreter fallback (15.4 million instructions in 600 frames). The nine hold 345 checks; 343 are reached and pass. Engine `c1a5fda3` with our 76 patches (`13c0fa17`), 600 frames,
the final picture read.

## The player (stage 4)

The exported game is a Windows executable that links the engine's runtime, the cartridge's generated code, the code generated
from its BIOS, the host kit's shell and `native/hostkit/adapters/rrhk_gba.c`, and carries the cartridge and the
system ROM as resources (it stays private to its player). The engine's window loop is not used: `native/gba_driver.h` is the seam
(a driver installed before `run_game()`, called once the machine is built, instead of the loop), `native/gba_machine.cpp` is the
driver and the machine's side of the adapter. The machine steps one frame from VBlank to VBlank; the kit does the window, the
pacing, the controls, the menus, the quick state and the sound.

| | |
| --- | --- |
| Picture | 240 x 160, the engine's latched frame (RGB888) turned into the kit's 0xAARRGGBB |
| Sound | the engine's mono blocks at 32,768 Hz times a power of two, averaged down to 32,768 Hz, into the kit's ring |
| Controls | ten buttons (A, B, L, R, Select, Start, the pad), one player; the kit's bindings, autofire and controllers |
| Quick state | F8 / F9, and ten slots in F2 › Saves: the engine's own container (magic, version, ROM SHA-1), 0.6 MB before it is packed, in `datas/states` |
| Battery | SRAM, Flash or EEPROM, the engine's raw file in `datas/saves`, written at most every two seconds when it changed and at exit; a file that another program holds at the start is tried for two seconds, then left alone for the whole run, and the player is told (`native/save_read.h`, 1.15.7) |
| Reset | a power cycle: the machine is built again in the same process (the window is created again) |
| Honesty | the interpreter's instruction count and the engine's coverage report (with the addresses it ran), in `datas/learning` |
| Not yet | the cartridge sensors, the box-art icon on a first conversion without the network, the gameplay feedback record (its number, 21, is reserved and nothing is recorded); Linux: the conversion is witnessed (below), the Linux player was never played |

Checked on the first game (a hidden window, no sound device, development measurements): the player's picture at frame 300 is
pixel for pixel the probe host's; a quick state saved at frame 200 and loaded at frame 260 gives the same picture 60 frames later;
the machine produces sound (a peak of 19,200 on a 16-bit scale after a few seconds); a power cycle builds the machine again and
runs on; the pacing is 59.7275 Hz. None of this is a gameplay validation.

## Paths

A path is a number about a cartridge, never bytes of it. The machine's schema 3 section is keyed by CPU and map:
`arm7tdmi` on `gba`. The function roots are `phys` entries, a cartridge offset whose lowest bit says Thumb (an ARM root is word
aligned, so the bit is free); the routines copied into IWRAM (`0x03000000` to `0x03008000`) or EWRAM (`0x02000000` to
`0x02040000`) are `span` rows (RAM address, cartridge offset, length). Both shapes already exist in the schema, so adding the
machine moves no other machine's stamp. The jump-table and dispatch-target shapes come with the conversion. Paths a conversion learns stay in the player's own library;
bytes derived from the cartridge never go there.

### Sharing the paths, stage A (12 November 2026, 1.7.3; experimental tier, not yet deployed)

The machine can send and receive its paths in the experimental tier of the base (`retrorecomp/gba_knowledge.py`, `SharedKnowledge('experimental', withdrawable=True,
quick_check_from_shared=False, module='gba_knowledge')`), on the pattern of the PC Engine: a schema 3 record with an **empty layout**, so `path_profiles.py`, which
every machine's game stamp hashes, is not edited and only the Game Boy Advance game stamp moves.

* **What travels.** The ROM roots (`phys`, offset and Thumb bit) and the RAM copies (`span`: RAM address and Thumb bit, cartridge offset, length) of one exact cartridge
  (`gba:<SHA-256 of the cartridge>`), numbers only. An ARM root and an ARM copy are word aligned in the cartridge and in RAM; a received record holds at most
  262,144 roots and 4,096 copies (`PATH_CAPS`), and at most 8 versions of one RAM address.
* **What never travels.** The bytes of a RAM routine, their versions and argument words, anything derived from the BIOS. A record is made only from rows **this**
  conversion's own runs executed, after both scenarios were equal to the engine's interpreter. A row it received and did not itself reach is not in the record it makes:
  `qualified_by_this_converter` is always 0 and no received row is saved in the player's library.
* **How a received row is used.** As a hint: a *pending* root (not yet qualified) is given to the generator as a declared root, in a deterministic order of a hash of
  the cartridge and the offset (not the lowest offsets, so low-offset junk cannot crowd out the rest), at most 16,384 per cartridge; what the cap leaves out is counted
  (`left_out_by_the_cap`). A row is *qualified* only when a window of a conversion executed it, and the key of a record is the engine pin and our revision of its use
  (`cores` = SHA-1 of `gba:<PATH_REVISION>:<ENGINE_REV>:<ARM_CORE_REV>`), not our game stamp; a test pins the recompiler-side patches and the probe's recorders so that a
  patch a path could notice raises the revision by hand.
* **When it fails.** If the conversion with received rows fails (the generator refuses a root, or the generated code differs from the interpreter), `convert` converts the
  cartridge once more without them and says so in the report (`set_aside_after_a_failure`). The report's `shared_paths` block counts received, used, left out and qualified.
* **Audit.** `tools/gba_bogus_rows_audit.py` invents 2,000 valid-but-meaningless roots and RAM copies and converts a cartridge with them as the imported bank of a
  scratch library; it requires `bogus_rows_in_players_paths` and `bogus_rows_in_promoted_record` to be 0 and the conversion to pass. Result on the Minish Cap (12 November 2026, scratch
  library, nothing shared): with 2,000 bogus roots and 2,000 bogus RAM copies, then with 150 roots and 20 roots, **the generator of the pinned recompiler did not end** (see
  the next bullet), the conversion was stopped, converted again without the received rows, and passed with native equal to the interpreter on both scenarios, 0 interpreted
  instructions and the same 16,335 functions as the clean conversion; no bogus row reached the player's paths or the record the conversion promotes (both counters 0).
  With `--max-root-offset 0x1D0000` (230 roots inside the code area of the cartridge, plus 2,000 RAM copies) the generator accepted every row: 68,500 functions instead of
  16,335, pass 3 with 0 interpreted instructions, native equal to the interpreter on both scenarios, `received_rows_used` 2,230, 0 qualified, both counters 0.
* **A finding about the pinned generator.** `gba_recompile.exe` can loop forever on a wrong ARM or Thumb root inside cartridge data (one root of the Minish Cap was enough;
  20 random roots hung it in 3 of 4 seeds; 2,000 random RAM copies alone are fine, 45 s). A poisoned record could therefore make a conversion hang. The converter now stops
  the generator after 300 seconds when rows were received (900 seconds otherwise), turns that into a conversion error, and the conversion is converted again without **all**
  received rows (qualified ones too: a row that hangs the generator is not a hint worth keeping). It is for the maintainer to report upstream. Since 1.15.7, when
  it does not end on a pass after one that ran, the conversion first goes back to that pass, once (tested with a simulated hang).
* **Not done.** The site's limits for the `gba` machine are not regenerated or deployed, no record was uploaded, and the Linux witness is not run: sharing is code and tests
  in the tree, switched on only with the release and the maintainer's seeding. The local carry-over of paths at a pin bump is for later.

## The panel of four, eight more cartridges, the delivered file, the refusals and the routes (13 November 2026, 1.7.4)

The qualification panel is **four** cartridges (the maintainer's decision of 13 November 2026: a Game Boy Advance conversion is long, and a panel is at most eight): Golden Sun (Flash 64 KB, code run from RAM, five
passes), Mario Kart Super Circuit (Flash 64 KB, affine layers), The Minish Cap (EEPROM, 16 MB) and Crazy Taxi (EEPROM, a software 3D game, bitmap modes). The panel covers two of the four save chips; **Flash 128 KB with the clock and the SRAM
chip are covered only by the extra evidence**: eight more cartridges converted and routed the same day, which are not panel members: Pokémon Emerald and Pokémon Ruby (Flash 128 KB, the clock), Metroid Fusion, Mega Man Zero 3 and Wario Land 4
(SRAM), Sonic Advance 2 (Flash 64 KB, the save route), Advance Wars and Mario & Luigi. All twelve (all four save chips, 4 to 16 MB, two clock
cartridges, a software 3D game, a role-playing game of 16 MB) were converted from an **empty** scratch library on a Windows PC, two conversions at a time (`batch --jobs 2`, the PC in use for other work: the times are not a benchmark), three passes asked and up to four settling ones,
with the tree of `spec/gba-174`. None was dropped. Each ran the two scenarios (`boot` 600 frames, `generic` 3,600 frames) natively and with the engine's interpreter alone;
on all twelve the final picture, the guest's cycle count, the memory hash and the CPU hash are equal.

| Cartridge | Size, save chip | Passes (3 asked, up to 4 settling) | Interpreted at pass 1, boot / generic | Interpreted at the end | Time (Windows, two conversions at once) |
|---|---|---|---|---|---|
| Golden Sun | 8 MB, flash64 | 5 | 2,581,873 / 72,238,564 | 0 / 0 | 21 min |
| Advance Wars (Rev 1) | 4 MB, flash64 | 2 | 2,044,548 / 60,656,952 | 0 / 0 | 27 min |
| The Minish Cap | 16 MB, eeprom | 3 | 1,636,808 / 19,684,139 | 0 / 0 | 19 min |
| Pokémon Emerald | 16 MB, flash128 | 2 | 106,192 / 3,782,142 | 0 / 0 | 44 min |
| Pokémon Ruby (Rev 2) | 16 MB, flash128 | 2 | 50,811 / 802,234 | 0 / 0 | 24 min |
| Metroid Fusion | 8 MB, sram | 1 | 0 / 0 | 0 / 0 | 14 min |
| Wario Land 4 | 8 MB, sram | 2 | 1,422 / 37,051 | 0 / 0 | 21 min |
| Sonic Advance 2 | 16 MB, flash64 | 2 | 97,066 / 4,432,092 | 0 / 0 | 24 min |
| Mario Kart Super Circuit | 4 MB, flash64 | 2 | 3,230 / 332,875 | 0 / 0 | 23 min |
| Mario & Luigi Superstar Saga | 16 MB, eeprom | 3 | 1,765,387 / 153,260,822 | 0 / 0 | 28 min |
| Mega Man Zero 3 | 8 MB, sram | 2 | 63,873 / 658,163 | 0 / 0 | 29 min |
| Crazy Taxi Catch a Ride | 8 MB, eeprom | 2 | 1,128,263 / 60,667,828 | 0 / 0 | 31 min |

Pokémon Ruby, Mario & Luigi, Mega Man Zero 3 and Crazy Taxi are new on this page; the other eight were converted before (the first-pass counts of Golden Sun, Advance Wars,
The Minish Cap and Pokémon Emerald are the ones of [the 12 November pass](#the-verdict-is-enforced-and-a-first-conversion-converges-faster-12-november-2026-173)).
This is native code coverage on two bounded scripted scenarios and the comparison with the engine's own interpreter, which is not an independent oracle; it says nothing about
gameplay or hardware fidelity.

### The delivered file: gates G5 and G8

The exported player writes one text line per frame when it is started with `RETRORECOMP_GBA_ROWS` (a test switch, never read in play): the frame, the hash of the picture,
the hash of the sound of that frame and whether a sample was not zero. After the player is built, the conversion runs it hidden on both scenarios, then runs the **compressed
copy it is going to deliver** the same way, and refuses to publish unless the compressed copy ends at the same frame with the same last picture and **the same row for every
frame** (`delivery_evidence`, the helper the other machines use; the copy is replayed on the unpacked build if the compression fails on the system, as for them). The rows are
also the liveness record of the report: how many different pictures and sound blocks, the last frame at which the picture changed, how many frames carried a sample. A
generic scenario whose picture never changes refuses the conversion.

On the twelve: the compressed copy matched on both scenarios of every cartridge (`packed_reference_match` true), the picture changed in every scenario (1,028 to 2,905 different pictures in the generic scenario of 3,600 frames, 203 to 454 in the boot scenario of 600), and 2,514 to 3,433 of the 3,600 frames of the generic scenario and 201 to 504 of the 600 frames of the boot scenario carried a
sample. Nobody listened to those samples: the rows show that the sound changes, not that it is right.

### Quick states and the files they are read from: gate G6

`tools/gba_fresh_process.py refusals` saves a state in one process, then damages the file in eight ways (emptied, cut in half, last byte missing, grown by 64 bytes, the first 16
bytes inverted, the cartridge identity inverted, noise of the same size, one byte inverted in the middle) and tries to load each in a fresh process, then tries to load none.
On the delivered Golden Sun, **seven of seven** forms that break the container are refused with a message (superseded on 14 November 2026: the player now wraps the state in a checksum and refuses all eight, see [below](#g6-the-quick-state-is-checked-by-a-checksum)) (`quick state refused`), the game goes on as a run that never loaded a
state (same picture and frame count as the control, exit code 0), and the missing state creates no file. The eighth, one byte inverted in the middle of the memory, is
**accepted**: a state of memory has no checksum (the engine checks the magic, the version, the cartridge's SHA-1 and the structure of the sections), so a flipped byte of
memory is the game's own business; the check reports it and does not require it. The fresh-process state check itself (a state saved by one process and loaded by another gives the
same picture, a control that never loads gives another) passes on Golden Sun and Metroid Fusion with 0 interpreted instructions in every process.

### Saves: gate G7

The save of one process read back by a fresh one, with a control with no file, to the picture (`gba_fresh_process.py save`): Sonic Advance 2 (a Flash chip of 64 KB, the
language screen to the name), Pokémon Emerald (a **128 KB Flash** file written by the Start menu's SAVE, 131,072 bytes, 148 distinct values, and the title shows CONTINUE in
the second process) and The Minish Cap (the **8 KB EEPROM** written when the file is made, the file select shows it in the second process). The file is identical after the
second process. Not shown on 13 November (shown on 14 November with F-Zero: Maximum Velocity, see [G7](#g7-saves-on-all-four-chips)): the **SRAM** family. Mega Man Zero 3 was tried: on its route the game rewrites only the 192 header bytes of its 32 KB file and the title does not
change, because the route never reaches one of its save points; a route to a save point of an SRAM cartridge is still to be made. Saves from real hardware are not read.

### Routes into play: gate G9

One key script per panel cartridge, in `tools/gba_routes/` (numbers only: a frame and the buttons held), run on the delivered players:

| Route (`tools/gba_routes/`) | Frames | Instructions the interpreter ran on the route | Last picture, SHA-256 (first 16 digits) |
|---|---|---|---|
| Golden Sun: the title, the intro, the rainy Vale scene | 4,500 | 34 | `5582b59b2f2de25e` |
| Advance Wars: Nell's lesson on the first Field Training map | 10,000 | 0 | `0d5dcf35394cdac6` |
| The Minish Cap: a new file, the intro, Link's house | 10,000 | 13,910,846 | `56161e0fd97184d0` |
| Pokémon Emerald: the intro, the moving van, the player's house | 9,600 | 9,733,707 | `a8f5fb98324d3d1c` |
| Metroid Fusion: the opening story, Samus in the Navigation Room | 30,000 | 0 | `6ad2598f42b38b2c` |
| Wario Land 4: Entry Passage, Wario in play | 10,000 | 0 | `070e11ca1c241eb3` |
| Sonic Advance 2: the language screen to the save (the G7 route) | 1,500 | 0 | `962bbf2fd78b72e1` |
| Mario Kart Super Circuit: a race | 4,500 | 0 | `c329fb2241850849` |
| Pokémon Ruby: the same, on the clock cartridge | 9,400 | 8,373,178 | `b40b81a019ea61d7` |
| Mario & Luigi: the castle scenes, a Toad walks a house | 6,500 | 14,268 | `a85a84f3dee937a2` |
| Mega Man Zero 3: the intro and the briefing, Zero in a snowy stage | 20,000 | 59,017,036 | `49092f3d0637eac9` |
| Crazy Taxi: the taxi driving in the city | 4,200 | 0 | `acd8986b69a00232` |

Every route reaches play: the pictures at several frames were read one by one (a title, a menu or an opening story is not play; these are: the player's character in a house or
a village, a kart in a race, a taxi in the city, Zero in a stage, Samus under control). They are the **first minutes**, not a level won, a boss or a save point.
Seven routes run with 0 instructions interpreted or a few (34 for Golden Sun, 14,268 for Mario & Luigi). Four routes run **millions** of interpreted instructions (The Minish Cap, Pokémon
Emerald and Ruby, Mega Man Zero 3): they walk through code that the two scenarios of the conversion never reach, so the generated code does not contain it and the
interpreter runs it, correctly and counted. These routes are not part of the discovery: a route as a third scenario would learn that code, but its replay with the interpreter
alone, which the verdict needs, is too slow (a run of 3,000 frames of Pokémon Emerald with the engine's interpreter alone had not ended after 15 minutes, where the native player takes
one and a half), so it is a decision for the maintainer, not a thing done here. No route was compared with an interpreter run: a route says how deep the player goes and
that it still draws and plays sound, not that the picture is the right one.

The last-picture hashes above are those of the final players. The eight routes made on 13 November gave the same hashes on the players converted before the delivered file's evidence
was added (the rows are written beside the picture and change nothing of what is drawn).

Eight cartridges (the four of the panel, Pokémon Emerald, Metroid Fusion, Mega Man Zero 3 and Sonic Advance 2) were converted once more on the merged tree (main with the new in-game interface), from an empty library, with online covers on (the libretro thumbnail of each, embedded in the
player's icon and menu art), and delivered to the maintainer's `Export` folder: 8 of 8 ready, native equal to the interpreter, 0 / 0 interpreted, the compressed copy equal to the build, and the eight routes above gave the same
last-picture hashes and interpreted counts on the delivered files.

### The Linux witness of the same tree (gate G13)

Golden Sun, Mario Kart Super Circuit, Pokémon Emerald and The Minish Cap were converted from an empty library on a Debian 13 PC (the tree of `spec/gba-174` as of the delivered file's evidence, one job
at a time, the PC shared with other conversions: 50, 36, 72 and 19 minutes, the times of a busy machine; the player of that tree hashed the sound of every frame, a later commit only does it when the rows are asked) and their delivered players run hidden under SDL's dummy drivers with the same
key scripts:

| Cartridge | Conversion on Debian | Route | Last picture (first 16 digits) | Interpreted on the route |
|---|---|---|---|---|
| Golden Sun | five passes, 0 / 0 at the end, native = interpreter | the Vale scene, 4,500 frames | `5582b59b2f2de25e`, **equal to Windows** | 34, equal |
| Mario Kart Super Circuit | two passes, 0 / 0, native = interpreter | a race, 4,500 frames | `c329fb2241850849`, **equal** | 0, equal |
| Pokémon Emerald | two passes, 0 / 0, native = interpreter | the player's house, 9,600 frames | `a8f5fb98324d3d1c`, **equal** | 9,733,707, equal |
| The Minish Cap | three passes, 0 / 0, native = interpreter | Link's house, 10,000 frames | `56161e0fd97184d0`, **equal** | 13,910,846, equal |

The functions generated per pass and the interpreted counts per pass of Golden Sun equal the Windows ones (13,600, 15,695, 15,768, 15,771 and 15,776 functions; one instruction apart in
the first pass of the generic scenario, 72,238,563 against 72,238,564, an intermediate count that changes nothing). The compressed copy matched the player as built on both scenarios on Linux too (`packed_reference_match` true on the four). On Linux the Pokémon Emerald save check passes too: the 131,072-byte Flash file written by the route has the same size, the same 148 distinct values and the same SHA-256 as the Windows one (`5e02f098866d5198…`),
the fresh process shows CONTINUE with the same picture hash as Windows, and the file is unchanged after it (The Minish Cap's save on Linux was not run). On the Golden Sun player, the fresh-process state check
passes (same picture as the process that saved, the control differs, both pictures equal the Windows ones) and so does the refusals check (seven of seven forms refused, a missing state
creates nothing, the byte flipped in the middle accepted, as on Windows).


### The "NOT_STATIC" label on Linux

On the Debian 13 PC the passes of Golden Sun and of Mario Kart printed `NOT_STATIC` even with 0 interpreted instructions, where the Windows passes printed `FULLY_STATIC` (Pokémon Emerald's printed
`FULLY_STATIC` on Linux too). The engine calls a run fully static only when no address was bridged **and nothing was healed**; on Linux the engine reported 1 heal in the boot scenario and 12 in the
generic one of Golden Sun (the 12 addresses the second pass had learned) and 1 in Mario Kart's, on Windows 0. It is a label and a count: the interpreted instructions, the pictures and the verdicts are equal on both systems. The log and the rows
of the report now carry the number of heals (`healed_native`), so that the label can be read with its reason. The cause (a warm miss cache read back on Linux, as the engine's comment says,
or something else) was not looked for.

### What this does not show

Gameplay beyond the first minutes of twelve cartridges, the SRAM family's save, an independent oracle of the CPU (the interpreter is the engine's own), hardware fidelity (no
external emulator was compared), the sound itself (counts and hashes, not listening) and physical latency (not measured; `tools/gba_frame_cost.py` is ready and waits for a quiet PC).


## The exit from the experimental status (14 November 2026, supported from 1.7.6)

**The decision.** The owner played the six exports of the checklist (Golden Sun, Mario Kart Super Circuit, The Minish Cap, Crazy Taxi: Catch a Ride, F-Zero: Maximum Velocity, Pokémon Emerald, delivered to
`Export\Games\Game Boy Advance`, converted from the final tree of `spec/gba-175` from an empty library, online covers on) and wrote: « Moi, je viens de tester les jeux Game Boy Advance. Donc ça marche parfaitement. Ils se comportent de manière parfaite. » Asked "Je sors la GBA de l'expérimental pour la 1.7.6 ?",
he answered « Oui, sors-la ». The Game Boy Advance is therefore **supported from 1.7.6**: the release 1.7.5 was frozen on what was ready that morning, and this machine leaves with the next one. Gate G14 is `Y`
(the owner-acceptance table of [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)); the matrix stands at 13 `Y` and 3 `P` (G10, G11 and G16), 91 %.

**What "supported" covers.** A `.gba` cartridge (or a ZIP holding exactly one) converted with the player's own BIOS, for one player, to a Windows executable (and a Linux one, witnessed on a Debian 13 PC on four
cartridges and on the Golden Sun of the final tree): the ARM7TDMI as generated code from what the game was seen to run, the engine's interpreter, counted and reported, for the rest; the four save chips
(SRAM, Flash 64 KB, Flash 128 KB, EEPROM) and the real-time clock; quick states in the shared checksum envelope; the host kit's menus. The proof it rests on is the section below
(*what 1.7.5 adds*): twelve cartridges converted from an empty library to the same picture, cycle count, memory, CPU and sound as the engine's interpreter on two scenarios of 600 and 3,600 frames, the delivered file equal to
the player as built, eight authored routes of 4,200 to 12,000 frames read picture by picture and equal on Debian, and the owner's play of the six exports above.

**What it does not say.** The five measures stay separate and none of the open ones is closed by the exit:

* **native code:** the engine does not count the instructions it runs as native code, so the report shows the interpreted ones only (`native` stays unset); 0 interpreted at the end of every panel conversion, three
  authored routes run millions of interpreted instructions on code the two scenarios never reach, counted;
* **CPU fidelity:** native against the engine's own interpreter, not an independent oracle; the independent vectors agree on 94 % of the interpreter's, the rest being coprocessor, unpredictable and modelling classes (G10 `P`);
* **hardware fidelity:** authored hardware tests only, no external emulator comparison (G11 `P`); the picture and sound units are the engine's C models;
* **gameplay validation:** the first minutes and long runs of four cartridges, the owner's play of six games; **no level won**, no boss, no complete game, and not the pseudo-random 18,000-frame level of the other machines;
* **physical latency:** not measured (`tools/gba_frame_cost.py` has made no quiet-PC pass); nothing here says zero latency.

Also out of scope, as before: the link cable outside a multiplayer match (see "The link cable in a match" below), wireless adapter, multiboot, e-Reader, the Game Boy Player, the cartridge sensors (tilt, gyroscope, solar), saves written by real hardware. A converted game still holds code
derived from the player's own BIOS and stays private to that player; supported does not change that. The shared paths stay in the experimental tier of the base (`EXPERIMENTAL_SHARED`, G16 `P`), the site's limits do not move.

**What changed in the code.** `retrorecomp/systems/gba.py` (status `supported`), the report's `status` (read from the profile), the Options note in the eight languages (no "experimental"), the credits (the machine is no longer listed among the
experimental ones) and five tests; nothing a conversion does. The Game Boy Advance **game** stamp moves once more (`e6e3909337ce` on `spec/gba-175` to `c336150515fd`; the status is a game input); the host and build stamps and every other machine's
are unchanged ([UPGRADES.md](UPGRADES.md)). The six exports of the checklist predate the flip and are not converted again for it.

## Leaving the experimental status: what 1.7.5 adds (14 November 2026)

The maintainer asked for the Game Boy Advance to be prepared to leave `experimental` in 1.7.5. The status was **not** changed by this work: the flip and gate G14 were his alone, and he took them the same evening (the exit record above). This section is
the evidence of the tree of `spec/gba-175`, gate by gate, with what each one does not show. The panel is the four cartridges of 13 November (Golden Sun, Mario Kart Super Circuit,
The Minish Cap, Crazy Taxi), converted again on this tree with F-Zero: Maximum Velocity and Pokémon Emerald as extra evidence (the maintainer's rule: a panel of four to eight).
Every conversion started from an **empty** scratch library, with online covers on, two at a time, on a Windows PC in use for other work (the times are not a benchmark).

| Cartridge | Size, save chip | Passes | Interpreted at pass 1, boot / generic | At the end | Time | Cover |
|---|---|---|---|---|---|---|
| Golden Sun | 8 MB, Flash 64 KB | 5 | 2,581,873 / 72,238,564 | 0 / 0 | 23 min | libretro, in the icon and the menu art |
| Mario Kart Super Circuit | 4 MB, Flash 64 KB | 2 | 3,230 / 332,875 | 0 / 0 | 24 min | libretro |
| The Minish Cap | 16 MB, EEPROM | 3 | 1,636,808 / 19,684,139 | 0 / 0 | 23 min | libretro |
| Crazy Taxi: Catch a Ride | 8 MB, EEPROM | 2 | 1,128,263 / 60,667,828 | 0 / 0 | 41 min | libretro |
| F-Zero: Maximum Velocity (extra) | 4 MB, SRAM | 2 | 1,498 / 1,060,764 | 0 / 0 | 37 min | libretro |
| Pokémon Emerald (extra) | 16 MB, Flash 128 KB, clock | 2 | 106,192 / 3,782,142 | 0 / 0 | 42 min | libretro |

### G2, the report

The report was read through the common reader (`report_schema.read_report`) against the checklist. What was missing and is now written by the conversion: the two units of the machine that are not
the processor, named as hardware devices (the picture processing unit, `video_unit`, and the sound unit, `audio_unit`, both C models of the pinned engine, with no counter of their own:
the ARM core's instruction counts do not include them), `route_warnings` (the common rule: a route whose picture stops changing early is said in words; none here) and the qualification
scope with `universal_zero_fallback_claim` false. The ARM7TDMI's counts per scenario, the five measures kept apart and the `honesty` block were there. **Not counted:** the instructions run
as native code (the engine does not count them: `native` stays unset, never zero); the report shows what the interpreter ran.

### G4, the sound is compared too

The probe's snapshot line, taken at the first VBlank after the frame limit of each scenario, gains a hash of every sample the sound mixer produced (the 16-bit value, in order) and how many there
were (three anchored patches of the engine, `docs/UPSTREAMS.md`; none of them touches what a path names). A conversion's verdict is the picture, the guest's cycle count, a hash of the memories and
device registers, a hash of the CPU registers **and the sound**, native against the engine's interpreter, on `boot` (600 frames) and `generic` (3,600 frames); a probe that hashes no sound, or a
sound that differs by one sample, is no agreement. On the six conversions above every scenario agrees (for example Golden Sun: 655,306 samples in `boot`, 3,947,054 in `generic`, the same
hash in both modes). This is a comparison with the engine's own interpreter, not an independent oracle, and it says nothing about what the sound is like (the report's `sound_routes` and the
liveness counts say that it changes).

### G6, the quick state is checked by a checksum

The engine's state file has no checksum of the memory it holds: a byte inverted in the middle was accepted (the fresh-process check of 13 November reported it as the one form it did not require). The
player now writes the state inside the envelope the Z80 machines and the MSX share (`native/state_envelope.h`: a magic, a schema, the game's SHA-256, the length and a CRC-32 of the engine's bytes) and refuses, before the engine sees it, a state of another game or a file that was
cut, grown or damaged anywhere; a state of an earlier build, without the envelope, is refused cleanly too (quick states may break between releases). `gba_fresh_process.py refusals` on the delivered
Golden Sun: **eight of eight** damaged forms (emptied, cut in half, last byte missing, grown by 64 bytes, the first 16 bytes inverted, the identity inverted, noise of the same size, one byte inverted
in the middle) are refused with a message, the game goes on as a run that never loaded a state, and a missing state creates no file; the fresh-process state check (saved by one process, loaded by another,
a control that never loads differs) passes on Golden Sun, on Windows and on Debian.

### G7, saves on all four chips

| Chip | Cartridge | Evidence |
|---|---|---|
| Flash 64 KB | Sonic Advance 2 (13 November) | the language and name written by one process are shown by the next |
| Flash 128 KB | Pokémon Emerald | Start menu, SAVE: the 131,072-byte file is written, the title offers CONTINUE in a fresh process (Windows, and Debian on 13 November) |
| EEPROM | The Minish Cap | the file made by the route is listed by the file select of a fresh process (Windows and Debian) |
| **SRAM** | **F-Zero: Maximum Velocity** | the route registers a pilot and starts a race; a fresh process lists the pilot where a run with no save shows an empty list (the file is identical after) |

`gba_fresh_process.py damaged-saves` damages the save file five ways (emptied, cut in half, grown by 64 bytes, noise of the same size, one byte inverted) and starts the game with each. It found a
**bug of the player**: a save file larger than the chip made the engine stop at its start (exit code 1, "save file too large") and the game never opened. The player now sets such a file aside whole
(`<file>.unusable-1`, `.damaged` before 1.15.7) and starts without a save, as the other machines do. Since 1.15.7 so is a shorter one (an EEPROM's file has 512 bytes or 8 KB, both are its own):
the engine read what there was of it, and its next write went over the file; the player is told « Save unreadable: set aside ». What follows was seen before that rule. On the delivered F-Zero and The Minish Cap, every form starts the game; the large one is set aside and the game starts as
with no save; an emptied file or noise gives a fresh start; a file cut in half or with one byte inverted keeps the profile (the game's own checks and the first half of the file); nothing crashes or
blocks. Saves written by real hardware are not read.

### G9, the routes are read

`tools/gba_route_captures.py` runs a route once on the delivered player with the test switch `RETRORECOMP_GBA_SHOTS` and writes the picture of twelve frames spread over it, a contact sheet and a report
(the hash of each picture, how many differ, the interpreted count); the sheet is read by a person, and the report says it is not read by itself. The other machines reached `Y` by the same means: play
reached on long routes, twelve pictures of each replayed on the delivered file and read, "not full games". The Game Boy Advance gives **authored routes** (key scripts, numbers only) of 4,200 to 12,000
frames, not the pseudo-random 18,000-frame level of the others: a route as a conversion scenario would need an interpreter replay of the same length (hours, see 13 November), so it is a route
of the delivered file, not a scenario. What each sheet showed (read on 14 November 2026):

| Route (`tools/gba_routes/`) | Frames | What the twelve pictures show | Interpreted on the route | Debian equal |
|---|---|---|---|---|
| `golden_sun_vale_walk` | 6,500 | the name screen, Isaac's house and the dialogues, the village of Vale in the rain, Isaac walking among the villagers, then his menu open | 643,447 | picture and the twelve hashes |
| `mario_kart_super_circuit_long_race` | 9,000 | the start of a race, then the kart accelerating through the grass for two minutes of timer (no steering: it leaves the track) | 0 | picture and the twelve hashes |
| `minish_cap_walk_in_the_house` | 12,000 | the name written ("Saving file…"), the stained glass, the field, Zelda and the smith, Link woken in his bed, Link walking about his house with the hearts and the rupees | 27,347,380 | picture and the twelve hashes |
| `crazy_taxi_catch_a_ride_long_drive` | 9,000 | the logos, the mode choice, loading, the taxi driving in the city while the clock runs out, the result (no customer), the next game starts | 0 | picture and the twelve hashes |
| `f_zero_maximum_velocity_save_write` (extra) | 6,000 | the logo, the machine and class, "GO!", the race with the rank changing, a pause menu | 0 | not run |
| `pokemon_emerald_new_game_house` (extra) | 9,600 | Birch's talk, the boy, the moving van, Littleroot Town with Mom, the living room | 9,733,707 | not run (Windows and Debian equal on 13 November) |

The four first routes of the panel (`golden_sun_new_game_vale`, `mario_kart_super_circuit_first_race`, `minish_cap_new_file_home`, `crazy_taxi_catch_a_ride_driving`, 4,200 to 10,000 frames) were read too,
and their pictures are the same on Debian. They are the first minutes, not a level won, a boss or a whole race. Three of the routes run millions of interpreted instructions (counted, correct, code the two
scenarios never reach). If the criterion asks for a game finished or a pseudo-random long scenario, that is not shown.

### G13, Debian

Golden Sun, Mario Kart Super Circuit, The Minish Cap and Crazy Taxi were converted again on a Debian 13 PC (one job at a time through the machine's job slots, from an empty library): the verdict
(picture, cycles, memories, CPU, **sound**) agrees on both scenarios, the compressed copy equals the player as built, and on **all eight routes above** the last picture, the interpreted count **and the
twelve pictures along the route** are the same as on Windows. On the Debian players the Golden Sun state and refusals checks pass, the Minish Cap save and its damaged forms pass. After the quick state moved to the shared envelope, Golden Sun was converted once more on the Debian PC from the final tree: the verdict (sound included) and the compressed copy agree, the long route gives the same picture and the same twelve pictures as Windows, and the state and refusals checks pass.

### G1 and G15, the pages read

Read on 14 November 2026: this page, `docs/COMPATIBILITY.md`, the README line, `docs/UPSTREAMS.md`, the options and scan notes in eight languages, the profile, the report and the credits line. Corrected: the compatibility
paragraph (six cartridges of the first panel became the twelve cartridges of today, with the sound and the delivered file), the count of patches (55) and the row of the sound patch in `docs/UPSTREAMS.md`, the comment
of the Debian witness in the profile, and the three statements of this page that this section supersedes (the seven forms of the refusals, the state that has no checksum, the SRAM family not shown). Everything states
`experimental`; no sentence says "exact", "zero latency" or a fidelity that was not measured.

### Risk cases and what the flip would touch

Five Game Boy Advance risk cases are in `tools/campaign-risk-cases.json` (Golden Sun, The Minish Cap, Pokémon Emerald, Crazy Taxi, Mario & Luigi), on their own lines; `campaign.py select` matches them against the
ROM folder (one case was unmatched because of "Legend of Zelda, The" and was renamed). A scratch run with the status set to `supported` (not committed): `registry_problems` finds nothing; `tools/status_lint.py` finds
four contradictions (the README, `docs/COMPATIBILITY.md`, the latest release notes and the interface strings still say `experimental`); seven tests assert it (the profile, the sharing report block and five of the gauge
and README tests). What a flip would touch, from the MSX's exit: `retrorecomp/systems/gba.py`, the interface strings in the eight languages, README, INDEX, AGENTS_GUIDE, STANDARDS, COMPATIBILITY, ROADMAP, this page, QUALIFICATION,
UPGRADES, the release notes and `tests/test_machine_registry.py`. The shared paths stay in the experimental tier of the base (`EXPERIMENTAL_SHARED`) until the maintainer decides otherwise. G10 stays `P` (the independent vectors agree
on 93.96 % of the interpreter's, the rest being coprocessor, unpredictable and modelling classes, none explained away) and G11 stays `P` (authored hardware tests only, no external emulator): nothing here claims a
fidelity to the hardware.

## Multiplayer (17 November 2026, delay tier)

A handheld plays a session in input sharing only (profile `netplay_shared_only`: one pad, the seats' buttons merged). The machine answers a session since the multiplayer branch: its host-kit adapter gives a digest (`rrgba_digest`: the engine's
state container read section by section, without the sound section and the cartridge clock chip's block, plus a running hash of the mixed samples), a guest never writes the cartridge save and the cartridge's clock starts from the session's clock. There is **no
snapshot**: the engine's state container allocates per call, so the machine plays on the delay tier, not on rollback, and the host's F8 / F9 for everyone is not offered. What was shown and what was not: [UPGRADES.md](UPGRADES.md#game-boy-advance-multiplayer-on-the-delay-tier-190).

## The link cable in a match (20 November 2026, delay tier)

Arthur's word of 19 and 20 November 2026: the handhelds' link cable joins the multiplayer release. A match can run **the consoles of a cable** (one Game Boy Advance per seat, joined by the cable) instead of one console with every seat's buttons merged. The study that led to it is `.build/gba-link-study.md` (architecture, modes, costs); this section is what was built and what it shows.

**How it works.** Every PC runs all the consoles of the cable, in the one process, on one shared timeline: the engine's own `GbaMultiplayerSession` and its cable hub (`GbaLinkHub`: normal 8 and 32-bit and multiplayer 16-bit transfers, two to four ports). Only the seats' button words travel on the network, exactly as for every other machine of the kit; each PC shows and plays the sound of its own seat's console and drops the others'. The engine's own network layer (recomp-net, rbengine) is **not** used (licence rule of this work); the session and the hub are. The engine's own product runner builds its session the same way (`multiplayer_runner.cpp`), minus its window and its transport; our player takes the engine's netplay branch of `run_game()` with its own `run` (`link_run` in `native/gba_machine.cpp`), so the engine is **not patched** (the build stamp does not move) and the single-machine player is untouched. The consoles run with the engine's native batching between device events (its product setting).

**What the kit sees.** `players()` is the number of consoles; port k is console k's pad (`run_frame(p1, p2)`); the picture and the sound are those of `rrhk_session_seat()`'s console (only that console is drawn: the consoles run with the rasterizer off and the engine's presentation mirror draws the watched one, `RETRORECOMP_GBA_LINK_RASTER=1` draws every console as the first version did, for a comparison; the picture and the sound of every frame are identical, checked on the route's 4,845 frames for both seats); the digest is the FNV-1a of the engine's canonical session state; a restart for everyone rebuilds all the consoles from power-on on the match's cartridge chip; the host's save travels as the **chip's bytes** (`session_save`; `session_save_put` loads them into every console) and is written back by the host at a clean end with the previous file kept as `.bak` (`session_save_commit`). Quick states (F8 / F9 outside a session) are refused on the cable. In the room's contract (LINK_CONTRACT of the multiplayer notes, session ABI 9): the machine declares `link_consoles` (2 for every cartridge, whether or not it has a reviewed row), so the kit says `RRHK_CAP_LINK` in HELLO and the worker refuses a link launch to a game without it (an export made before the cable) ("this export cannot play over the link cable (convert it again)"); the profile says `netplay_link_seats = 2`, so the lobby offers « Câble link » for the machine; the worker puts `RETRORECOMP_NETPLAY_LINK=<consoles>` in the game's environment for a link match, because this engine builds its consoles before HELLO (SETUP's ports say how many are in play). `RETRORECOMP_GBA_LINK=<2..4>` is the same switch for a run on its own.

**Which games.** **Every cartridge** may have the cable (two consoles). Inside a session an address with no generated function used to **stop the match** (the engine does not interpret there: the consoles take turns, so a whole function cannot be run to its return as a single player's run does); a single-player run never reaches the code a game runs only while linked, so the converter's own observation does not find it. The first build (1.9.0, the night of 20 November) therefore listed per cartridge the entries a two-console run found missing and refused the cable without a row; Arthur's play test then closed a Mario Kart match a few seconds into a race on two circuits the route had never run (`the link cable stopped: multiplayer native dispatch entry is missing: 0805a060`). **The fix is a counted interpreter fallback in the session**: our engine patch (docs/UPSTREAMS.md) resumes the address from the session's own loop, as the engine already does for a RAM callback, and the reference interpreter runs it **one instruction at a time**, the cycles charged to the console like any instruction's, the next dispatch looking for a generated entry again. It is on in every cable match (the player sets it when it builds the consoles; there is no setting; a single-player run never builds a session). `retrorecomp/gba_link.py` still holds reviewed data keyed by the cartridge's SHA-256 (never a condition on a game in code), but a row now only **raises the native share**: its roots are added to every conversion of that cartridge (not written to the player's paths nor shared: the player did not observe them), the exported game says how many consoles were reviewed (`RR_GBA_LINK_SEATS` in `gba_game.h`: 0 without a row) and the report carries `coverage.link_cable`: `ready` with its evidence, or `fallback` ("the link cable is available through the counted interpreter fallback"). A cartridge with no row says so in the game's log when it starts (`link cable: no reviewed link roots for this game`) and a match ends with the counters: `link cable coverage: native entries missed N (D distinct), interpreted instructions M, reviewed roots K console(s)`, apart from every fidelity and validation figure. More than two consoles still need a reviewed row that ran them (`RETRORECOMP_GBA_LINK_FORCE` lifts the cap for a maintainer's run). Today one row: **Mario Kart: Super Circuit (USA)**, thirty-two Thumb roots: the eight of the author's route (`0802DB5C`, `0805F80C`, `0805A790`, `0805A758`, `0805A79C`, `0805A7AC`, `080503B4`, `080505D8`; the first is the serial callback the engine's author seeded too, its descriptor pointer is at `080DE1B4`) and twenty-four found on VS-mode routes (the race code of the first cup's tracks: `08050794`, `0805A060`, `0805A0FC` and twenty-one more listed in the table).

**How a row is made (minutes of waiting, not a conversion).** The generated code of the cartridge (`gba_recompile`, three seconds) is built into the engine's own two-console probe (`gba_link_probe`, `GBARECOMP_LINK_PROBE_GENERATED`), run on a route, and each "native dispatch entry is missing" becomes a root until the route ends with no miss and no interpreted instruction. A discovery build of the probe that bridges through the interpreter instead of stopping lists the misses of a whole run at once; a final strict run (the engine's own probe, unchanged) confirms zero. The discovery build is a local copy of the staged engine (`.deps/gbarecomp-stage-*/engine`, never shipped) with one edit in `src/armv4t/runtime_arm.cpp`, `dispatch_resolve`: where a resumable context (a session) throws "multiplayer native dispatch entry is missing", it prints `LINKMISS <address> <thumb|arm>` and calls `runtime_dispatch_miss(target_pc)` (the ordinary bridge through the interpreter) instead, so that the run goes on; the probe is run with `GBA_LINK_PROBE_SLICES=1` and `GBA_LINK_PROBE_INPUTS=<route>`. The run is made on the code of a **fresh conversion** (its own observed roots plus the link roots, nothing else: a first check on a project that had kept more observed roots missed one), and on **thirteen timings** of the route (as is, both seats late by 1 to 5 and 7 frames, one seat late by 1 to 3: the delay tier and the network make the same words reach the consoles at other frames than a plain run): 0 misses and 0 interpreted instructions on all thirteen. The route is the engine author's own input file (`tests/link/scenarios/mksc-multicart-race.inputs` of the pinned engine: cold boot, Multi-Pak link, 50cc Mario GP, Toad and Yoshi, Mushroom Cup, about twenty seconds of the race, empty Flash512 chips): controller words only, kept in the engine's tree, not copied here.

**What was shown (Mario Kart: Super Circuit, two consoles).**
- The engine's probe on the generated code reaches the end of the route (4,845 frames) with **0 dispatch misses and 0 interpreted instructions**, and ends on guest cycle **1,360,941,120**: the figure the engine's author documents for his own build of the game.
- Our player on the same route, twice in two processes: the digest is equal at every checkpoint (every 500 frames), and the picture and sound hash of **every frame** are equal; 0 interpreted. The last picture is a race (lap 1 of 9, time 0'13"70).
- Through the kit on one PC (`tools/netplay_game_smoke.py ... --seats 2 --delay 2 --frames 4845 --route`, two worker processes, `--sharing per_player`): PASS, 17 digests equal on both seats, 4,845 frames. The same on the **delivered, compressed file of a fresh conversion** (library empty, 8 link roots, report `coverage.link_cable` = ready, 2 seats, 8 roots) with `--delay 3 --latency 30 --jitter 10`: PASS, 17 digests equal, 245 and 230 late frames of 4,845 (this PC ran the four consoles of the two copies at once, with the rest of its work: a count of this test, not a measure of play); seat 1 shows Toad (8th) and seat 2 shows Yoshi (7th) in the same race at the same time. With `--restart-at 600` (restart before frame 602), 15 digests equal; with the host's save and a change to it at frame 300 (with and without a restart): the host's file differs from the image in exactly the changed byte, `.bak` is the original, the guest's folder holds no save; a guest handed another image is refused (`boot_mismatch`, negative control).
- In a **real LAN room on one PC** (`netplay_lan_acceptance.py side host` and `side guest`, a `rr1:lan` invitation, the lobby, two workers, real sockets, `--sharing link --route`, the delivered, compressed file of a fresh conversion of the final tree): the host launched the match with the link flag (`[session] started ... 2 ports` on both seats), 4,845 frames, the delay the room chose (2 in the last run, 4 in an earlier one), the **same history digest on both seats**, 0 waits, 0 late frames; the last pictures are the two karts of the same race (Toad 8th, Yoshi 7th, 0'12"96).

**The race routes of 20 November (the counted fallback, Mario Kart: Super Circuit, two consoles).** Arthur's two-PC play test closed the match a few seconds into a race. The author's route reaches only the first course (Mushroom Cup, Peach Circuit, twenty seconds of race), and with an empty save the Mario GP offers only that cup, so the other circuits were reached in **VS mode** (Right at "Choose a game", Down to pick the track; routes of ours, numbers only, kept in `.build/conv/routes`; screenshots read on every one). - The build of main (eight roots, no fallback) **reproduces the close**: it stops at frame 3,812 on Shy Guy Beach (`0805a060`) and Riverside Park (`0805a0fc`), and at frame 5,099 on Peach Circuit past the author's route (`08050794`), exit 1. - With the fallback and **every root removed** it runs the author's route (4,845 frames), Peach Circuit to 5,200 frames, and Shy Guy Beach and Riverside Park to 5,600 frames (about 1,500 frames of race), exit 0, counters from 320 thousand to 690 thousand interpreted instructions a route (80 to 130 a frame), 200 to 2,100 distinct entries. - The digests at 1,200, 2,400, 3,600 and 4,800 of that build are **identical** to the native build with the roots on the author's route, Shy Guy Beach and Riverside Park. - Two worker processes through the kit (`netplay_game_smoke.py --seats 2 --delay 3 --digest-every 300 --route`), 5,600 frames: **PASS** with the roots (0 missed, 0 interpreted), PASS with none (882 distinct entries, 451 thousand interpreted instructions, equal counters on both seats). - The thirty-two roots (the first eight, three found on the first VS routes, twenty-one more) give **0 entries missed and 0 interpreted instructions** on Peach Circuit (Mario GP and VS), Shy Guy Beach, Riverside Park and the fourth track of the first cup (Bowser Castle 1 by the list's order; its picture was not looked at), 5,200 to 5,600 frames each (the build's own run, fresh conversion). Other circuits and cups, and a longer race, are untried: they run interpreted where a root is missing.

**A second cartridge with no reviewed data: Tetris Worlds (USA).** Bomberman Tournament was tried first and does not fit two consoles on one image: its link mode is a Single-Pak sender ("Group", one cartridge sends the game to a console that has none), see the limits below. Tetris Worlds converts (status supported, link `fallback`: 331 observed entries, 11,083 generated functions, no unresolved miss) and its main menu reaches "VS. TETRIS", a two-player battle through the cable: Start to skip the logos, Down four times to the entry, A on both consoles ("Player 1" and "Player 2" show on the two pictures; one console alone says "waiting for opponent"), A again, then play. The route is ours (controller words only), 6,050 frames, the pictures of both consoles read: both play a stacking field, with their own piece sequences and the opponent's small field. With no reviewed root: one process, two consoles, **exit 0**, 2,656 entries missed (44 distinct), 35,112 interpreted instructions, no "the link cable stopped" anywhere; two worker processes through the kit (delay 3, digest every 300): **PASS**, 6,000 frames, 20 digests equal on both seats, counters equal on both seats (32,734 entries missed, 24 distinct, 439,324 interpreted instructions: more than the single process's counters, not investigated yet; the pad words differ between the two runs' timings). The game polls the link code from its first menu (162 entries missed before the VS menu).

**What is not shown, and the limits.**
- **Same game on every console**: every seat converts its own dump of the same cartridge ("same game" is the room's rule already); nothing else is linked. Cross-version links (Pokemon Ruby with Emerald) are out.
- **Saves are not per seat**: every console plays on the host's chip; two players cannot trade between two different saves (a Pokemon trade needs per-seat saves: a per-seat save in the kit's SAVE_OUT / SAVE_IN, later).
- **Seats**: two consoles were run. Three and four are supported by the engine and by the code here but no route has been run on them: `gba_link.seats()` says 2.
- **Delay tier only** (no snapshot, no rollback): the engine's `load_state` costs 38 to 40 ms a correction; a rollback needs an in-place load, an engine patch offered upstream first.
- **Cost**: two consoles take about 8.5 to 9.5 ms a frame here (the probe, unthrottled, 105 to 117 frames a second, p95 16 to 18 ms) against the 16.7 ms budget; it was **not measured on a quiet PC and not on the ThinkPad**. Three or four consoles are tight or over the budget by the engine's own figures (about 5 ms a console).
- **Cable model only**: multiplayer and normal modes; no UART, no JOY bus, no wireless adapter, no multiboot (Single-Pak: one cartridge for several consoles).
- **Offered for every Game Boy Advance game, linked for every one**: the profile's `netplay_link_seats` is per machine and the game accepts the cable whatever its row says. What a game without a row costs is stated, not guessed: its cable-only code is interpreted (the counters above), and **how fast that is** was measured only on Mario Kart with every reviewed root removed (about 80 to 130 interpreted instructions a frame on the routes below, no visible cost; a game whose link wait loop spins inside an interpreted function for a whole frame could cost far more: unmeasured). **Single-Pak (multiboot) link modes are not supported yet**: a cartridge that sends its game to consoles that have none (Bomberman Tournament's Group mode, Mario Kart's one-cartridge race) needs consoles built with no cartridge that boot the received image from EWRAM; it is on the list after the release (`.build/gba-link-study.md`, section 4). **Two PCs** have not been run for the fallback; the proof is on one PC (hidden processes, the real session protocol). `RETRORECOMP_GBA_LINK_FALLBACK=0` is a maintainer's test switch that brings the engine's own stop back (to list the roots a route needs); it is on by default and never a player's setting.

The five measures, kept apart: **native code** is counted at match time (entries missed, interpreted instructions) and on the routes below, and 100 % native is claimed only where both are 0 (code a route never reached is unverified, and runs interpreted); **CPU fidelity** is the engine's own link model and its interpreter, compared with mGBA by its author and not again here (on the author's route and on two VS-mode routes the digests of the build with every root removed equal those of the build with the roots: the interpreter charges what the generated code charges; this is a result of those routes, not a proof for every game); **hardware fidelity** is a model of the cable only, cable timing and errors unverified (an interpreted function runs as one block, so the other console's serial events can land up to that function's length late, identically on every PC); **gameplay validation** is routes that reach races, plus Arthur's play test still to come; **physical latency** is unmeasured (the delay tier says "delay", never "zero").

## Games refused at the check (27 December 2026)

One player's report of 1.15.6 named 28 games that stopped with exit code 3 and no message, and 11 whose call-return stack overflowed. Donkey Kong Country failed
the same way here with an empty library and no received path, so the cause was in the engine. The faults found, each corrected by anchored patches
(`gba_patches.py`, [UPSTREAMS.md](UPSTREAMS.md)):

| Fault | Seen in | Now |
| --- | --- | --- |
| A jump to ARM code kept bit 1 of its address (`bx pc` at an address that is 2 modulo 4), so shifted words ran | Donkey Kong Country, Golden Sun - The Lost Age, Mario Golf - Advance Tour | the address is aligned to a word, in the generated code, the interpreter and the finder |
| A loop closed by a Thumb `bl` it never returns through filled the 1,024-entry call-return stack before the VBlank | Banjo-Kazooie - Grunty's Revenge | a full stack unwinds the host frames and drops the entries; its size stays 1,024 |
| An interrupt handler that returns to another thread: R0-R3 and R12 were put back to the old thread's and the old code went on | The Ant Bully | the registers are what the BIOS restores, and the new thread runs |
| An MSR that clears the mode field left a mode 0, in which the per-VBlank yield never came | Banjo-Kazooie - Grunty's Revenge | bit 4 of the CPSR is always 1 (user mode) |

**Result.** The five games convert: on both scenarios (600 and 3,600 frames) the native run and the engine's interpreter agree on the picture, the cycles, the memory,
the processor and the sound, with 0 interpreted instructions except 1,437 on the longer run of Mario Golf (three addresses of one work-RAM routine). These are bounded scripted runs; nobody has played them. The Minish Cap, which
converted before, gives the same picture, cycles, memory, processor and sound on both scenarios with and without the new patches. Matches of
two seats on one PC (link cable, then one shared console, 1,600 frames) pass for it, Banjo-Kazooie and The Ant Bully.

**Checks without a ROM.** `tools/gba_dispatch_selftest.py` runs an authored cartridge in both modes: nine jumps and mode writes, two loops of calls (one in an interrupt
handler) and eight thread switches, each instruction equal in cycle, PC, status and registers. `--without <rule>` removes one fix and must fail. On five of the
45 vector files (BX in Thumb and ARM, LDM/STM, LDR/STR, MSR) nothing fails outside the classes already described; those are not the full set, and the model is not the console. The
generated half of that check had not linked since the interrupt patches of 30 November; it does again. In ARM state it no longer compares the two low bits of
R15, which the architecture leaves undefined and the model keeps.

**Not shown.** The other games of the reports were not converted: no dump here. Whether they share these causes will be known when their players convert them again.
Mega Man Battle Network 3, 4 and 6, whose generator does not end, are in that case; their cause is not known.

## Static candidates: a trial switch, off

The engine's analysis starts from the entry point and our learned roots; its **pointer-table scan** (`[program] aot_scan_start` / `aot_scan_end`) is not set by the converter. `RETRO_RECOMP_GBA_STATIC_SCAN=1` sets it over the cartridge and lifts the generator's cap (`--max-functions`, 4,096 by default for speculative walks). What it adds is **static candidates**: compiled with the rest, never counted as run or qualified until a route runs them; code the scan does not name stays interpreted and counted. The report says `native_coverage.static_scan`.

One trial (28 November 2026, Alien Hominid, one conversion, engine identical): functions 4,795 to 6,027, conversion 919 to 1,007 s, executable 13.1 to 13.6 MB packed; native equals the interpreter on both scenarios, pictures, cycles and sound identical to before; two unused walks (key words of ours): 2,402,071 to 265,907 interpreted instructions on one (the rest is four work-RAM routines), 3,315,814 to 3,245,561 on the other (56 cartridge addresses the scan does not name). One game; no decision to turn it on.

## What exists today

| Piece | File |
| --- | --- |
| Profile (supported since 1.7.6, listed with its files) | `retrorecomp/systems/gba.py` |
| Cartridge reader: header, checksum, hash, save chip by library identification strings, BIOS hash | `retrorecomp/gba.py` |
| Engine pin, the conversion loop (observe, learn paths, rebuild), the player export, the delivered file's evidence, the report | `retrorecomp/gba_conversion.py` |
| The player: the project of the executable, its resources, the kit | `retrorecomp/gba_player.py`, `native/gba_machine.cpp`, `native/gba_machine.h`, `native/gba_driver.h`, `native/hostkit/adapters/rrhk_gba.c` |
| Checkout of the pinned engine and the staged, patched copy | `retrorecomp/gba_engine.py`, `retrorecomp/gba_patches.py` |
| Misses to roots and RAM routines, the engine's configuration | `retrorecomp/gba_analysis.py` |
| Shared paths (the record, the limits, the received rows' use) | `retrorecomp/gba_knowledge.py`, `tests/test_gba_knowledge.py`, `tools/gba_bogus_rows_audit.py` |
| Fresh-process checks (state, refusals, save, damaged saves, route), the key-script routes and the save scripts, the pictures along a route, cost of a frame | `tools/gba_fresh_process.py`, `tools/gba_route_captures.py`, `tools/gba_routes/`, `tools/gba_frame_cost.py` |
| Recompiler, BIOS and game generation, the headless probe host, the key scripts | `retrorecomp/gba_build.py` |
| The generated code against the interpreter on an authored cartridge: jumps, loops of calls, thread switches (no ROM, no BIOS) | `tools/gba_dispatch_selftest.py`, `tests/test_gba_dispatch_selftest.py` |
| Tests, with a synthetic cartridge and a faked toolchain (no ROM, no BIOS) | `tests/test_gba_profile.py`, `tests/test_gba_conversion.py`, `tests/test_gba_player.py` |

The report is written by the common builder (`report_schema.write_report`) with the status read from the profile and the five
measures unclaimed; interpreted instructions are counted per CPU, in one unit.

## Plan

| Stage | Content | Gate reached |
| --- | --- | --- |
| 1. Engine gate | pin, build, vectors, unseen cartridges, authored tests, licence audit (done, development measurement above) | route chosen on data |
| 2. Profile | this page, the reader, the report, the path section, translations, registry, stamps, upstreams (done; listed since the 1.7.0 preparation) | G1 |
| 3. Conversion | staged copy and anchored patches, analysis with code copies and roots from our paths, observation at conversion, sharded build, counters per CPU, the report writer | G2, G3, G4 |
| 4. Host | the machine's player on the common host kit: pad, picture, sound, quick states, saves, counters | G5, G6, G7 |
| 5. Independent evidence | vector self-test and authored hardware tests (done, see above); comparison with an independent emulator (not done) | G10, G11 |
| 6. Panel and fixes | a small panel chosen by risk, general fixes only | G8, G9, G12 |
| 7. Release candidate | documents, release check, Linux witness (the Debian pass of the tree to merge, see [the section](#the-linux-witness-of-the-six-cartridges-6-november-2026)) | G13 (`P`, done 6 November 2026) |

The machine left the experimental status on 14 November 2026 ([the record](#the-exit-from-the-experimental-status-14-november-2026-supported-from-176)).
