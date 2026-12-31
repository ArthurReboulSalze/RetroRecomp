# The Amiga's OCS, ECS and AGA chips in C++ (RR-Chips)

The second core of the Amiga 500 and of the Amiga 1200, supported, and the one a new game gets; of the Amiga CD32 and of the CDTV too, experimental and the player's to choose ([AMIGA_CD32.md](../../docs/AMIGA_CD32.md#a-second-core-rr-chips), [AMIGA_CDTV.md](../../docs/AMIGA_CDTV.md#a-second-core-rr-chips)) (`retrorecomp/machine_cores.py`, [AMIGA.md](../../docs/AMIGA.md#a-second-core-rr-chips), which says what stays on vAmiga). One small MIT library of our own in C++20, no
dependency, with a C interface (`include/rr_amiga_chipset.h`): Agnus (OCS/ECS) or the Amiga 1200's Alice, PAL and NTSC, with their Copper and their Blitter, Denise (OCS/ECS) or Lisa, Paula with the Amiga 500's two filters, the two
CIAs, the floppy drive with its controller, the keyboard and the control ports, and `machine`, which joins them with the memory map and the CPU's bus. Written with an AI (Claude) for Lorenzo Castelletta.

One call moves the machine by one colour clock; another is a word or byte the CPU reads or writes, which answers with the data and the clocks the CPU had to wait. The states are plain
values: a copy is a snapshot. The CPU is the caller's: a random program's in `check`, a game that Retro-Recomp has translated in `session`.
There the player may have it run at twice or four times its speed (`session/game_cpu`, `rr_amiga_cpu_factor`): only the CPU's cycles are shorter, and it meets the bus as the 68EC020 does, on a whole colour clock each time. The chips are not told of it.

`session/session.cpp` takes the place of `native/amiga_machine/amiga_session.cpp` behind the same `amiga_session.h`. Retro-Recomp's player, its resload layer and the routines it
generated for the game are compiled unchanged. A snapshot of it (a multiplayer match keeps one a frame) is checked before it is loaded: `src/fits.cpp` says, chip by chip, which indices, counts and times may be run. No byte of it lies unnamed between two fields (`src/bus.h`, `ALL_NAMED`): the same machine is the same bytes, whatever compiler made the game. `session/floppy.cpp` is its part for a game on floppy disks. No file of vAmiga is compiled, apart from Moira (MIT): the translated routines call its bus functions, and its interpreter is the counted fallback.

These chips are emulated, clock by clock, in our own code: they are not a translated program, and no figure here says hardware fidelity or latency.

**Another board beside the chips** (`RrBoard`, in `RrMemory`): the Amiga CD32's Akiko and its drive are one, in `native/amiga_cd32`. The chips ask it for what is at its addresses (32 KiB at a time, words or longs) and read its ROM; they tell it of every line, with bit 0 of CIA A's port A,
and of the 68000's RESET, and hear its level 2 interrupt on CIA A's line. Its state is its owner's. With it the machine may have no floppy drive, and a ROM that leaves address 0 for good. Without a board nothing of this is asked.

## Try it

- `python -B tools/amiga_chips_selftest.py --chips-only` (from Retro-Recomp's root): the chips' own tests, a hundred and nineteen short ones, with nothing but CMake and a compiler.
- The same without `--chips-only`: an authored WHDLoad install, no game and no ROM, converted and played on both machines; `--a1200` for the Amiga 1200, `--ntsc` for 60 Hz.
- `python -B tools/amiga_rollback_selftest.py --chips`: what a multiplayer match asks of the session, on an authored install, then with the compiler's guards what an image may hold: crafted ones, and machines bent field by field (`check/images.cpp`, `check/bent.h`); `--all-images` damages each byte in turn too, most of an hour.
- `python -B check/run.py --rr <Retro-Recomp source folder>`: each chip and the whole machine against vAmiga (Retro-Recomp's pinned one) on random scenes and programs. It writes
  only in `--work`. `--scenes` and `--first` choose how many scenes, and which. The numbers name the same scenes with clang only: GCC works out a call's arguments in another order.
- `python -B check/games.py --rr <Retro-Recomp source folder> vAmiga=<player> chips=<player>`: what a frame costs, in scenes made like games: nine for the Amiga 500, and with `--a1200` fifteen for the Amiga 1200.
- `python -B check/floppy.py <folder> vAmiga=<player> chips=<player>`: a game on two floppy disks written for the purpose, with a boot ROM of its own in the place of a Kickstart, on both players; `--a1200` for the Amiga 1200.
- A game: convert it with `--amiga-core chips`. An install whose name says NTSC gets the 60 Hz machine, an Amiga 1200's too; `RR_ECS=1` gives any of them the ECS Denise. For an Amiga 1200 install: `--a1200-core chips`.
- A game on floppy disks: the same, with the player's Kickstart (`--amiga-kickstart FILE`, or `--a1200-kickstart FILE` with a 3.1). `amiga_chips.convert` measures one and publishes nothing.
- `RR_CLOCK_BY_CLOCK=1` makes such a game run its machine clock by clock instead of in stretches (`rr_machine_by_clock`): the same picture, sound and RAM, much slower. When a game goes wrong, it tells a fault of the stretches from one of the chips.

## Two versions, one behaviour

The chips were first written in Rust (24 to 26 December 2026) and compared with vAmiga and with games in that form. Then they were rewritten in C++, so that a game needs no other compiler than the one Retro-Recomp ships,
and the Rust version, which is no longer here, was the reference: the same random programs on both, 26 December 2026, Linux, clang. After every one of them, and while it ran, the bus, what the CPU read and waited, the registers, interrupts, collisions,
picture, sound samples and the RAM had to be the same.

| What | Programs | Values compared | Differ |
|---|---|---|---|
| The plain translation | 12,750 | 7.8 billion | 0 |
| The first faster one, on which the games below were played | 6,800 | 4.1 billion | 0 |
| The one that is here, run in stretches (`rr_machine_run`, `rr_machine_access`) and clock by clock | 6,800 | 3.7 billion | 3 |

The three are programs of the comparison that no Amiga can run: with more than sixteen register writes in one colour clock the list where Denise keeps those not yet due is full, and what falls out of it is not the same, because
the bitplanes' words no longer wait in it. With a place kept for them there the three are equal too. In three more of the second row the comparison was cut short: with a programmed beam and bitplanes in every slot the CPU can wait for the bus for longer than the test allows, in Rust as in C++.
Against vAmiga, 6,400 new random programs and scenes of the machine, Agnus and Denise, OCS and ECS, gave the same answer with both versions, line for line: 14 differ from vAmiga, of the rare kinds below.
With the version that is here 8,204 more, Paula and the CIAs included: 7 differ from vAmiga, and the first faster version gives the same answer on those 7.
The authored install was equal to vAmiga's again, 3,000 frames on each of the four machines (OCS or ECS, 50 or 60 Hz), no instruction interpreted.

A second comparison with the Rust version, by another session of the AI: 30,300 more programs, no difference, and 3,400 under the compiler's address and undefined behaviour checks, no report.

**The six Amiga 500 games below, converted again with the version that is here** by Retro-Recomp 1.20.0 (`--amiga-core chips`), 26 December 2026, Linux: 14,400 frames against the conversion's vAmiga reference and 108,000 of random play against today's game (vAmiga).
Picture, registers and resload calls equal in all of them, and the RAM in all but 264 frames of Turrican II: there the game blits from a pointer two bytes below address 0, on a machine with 512 KB of chip RAM. Our RAM repeats there, vAmiga gives another word. Six bytes, nothing on the screen;
the first C++ version and the Rust one do the same. In random play 0 to 32 % of the instructions were interpreted, past what the short conversion had seen. Shadow of the Beast gets CD32 pads and is refused as shipped: it was let through for this comparison only.
The Windows executables were last checked with the first C++ version: the same frames as the Linux ones under Wine, sound included (21,600 frames).

The other figures below that name games, the ECS ones too, were taken with the Rust version.

## What was compared

All with vAmiga, on Linux with clang, 24 December 2026, on scenes never run before; each run was repeated in part on Windows 11 with Retro-Recomp's compiler.

| What | Run | Differ | Compared at every |
|---|---|---|---|
| Agnus, six kinds of scenes | 3,000 | 0 | clock: who has the bus, address, word |
| Denise, six kinds of scenes, and collisions | 4,000 | 2 | pixel; line, for the collisions |
| Paula, six kinds of scenes | 12,000 | 0 | clock: converters, INTREQ, INTENA, ADKCON, level, bus |
| A CIA alone, seven kinds; both in the machine | 56,000; 4,000 | 0 | tick |
| Keyboard with answers of every length; control ports | 1,000; 100,000 readings | 0 | bit |
| The whole machine: random 68000 programs, seven kinds | 28,000 | 5 | instruction: registers, status, prefetch, clock; who has the bus; pixel; the RAM at the end |

- The scenes that differ are rare cases of bitplane DMA turned on in mid-line, Copper writes in the clock something else looks, and the left edge of the visible picture. Faults planted on our
  side were noticed: 20 programs of 20, 12 to 20 scenes of 20 by kind.
- **Games** (the player's own installs, nothing of them is here): Rick Dangerous, Lotus Turbo Challenge 2, Shadow of the Beast, Turrican II, Pinball Dreams and Stunt Car Racer, converted by
  Retro-Recomp 1.15.6. Picture, RAM and registers of every frame, and the resload calls, equal to the conversion's vAmiga reference: 187,200 frames with the translated game, 180,000 with the
  interpreted CPU. Then on Windows 11, 43,200 frames, the same as on Linux. Lorenzo played all six there and found them good (25 December 2026).
- Those comparisons ran « like vAmiga » (`RR_LIKE_VAMIGA=1`, `rr_machine_like_vamiga`, off by default). In five places vAmiga does what the published hardware does not: a Copper that works in odd
  clocks after its DMA came on in one, until it finds one taken; sprite fetches before line 25 after a DMACON change; the mouse button's pin and POTGOR's lines, which a program cannot drive low; a keyboard that starts
  again and loses a code nobody answered; one that remembers nine keys and does not say when there were more.
  In a sixth the two differ and which is right is not known: a key pressed while the computer holds the line for one more answer than the idle keyboard waits for (Super Stardust, 29 December 2026; below). A game that polls such a thing takes another path, or the same one a clock later, and nothing after
  it could be compared. As shipped, the pictures of `main` and `explore` were all the same too.
- **The sound is not the same sample for sample**, and cannot be: the filters and the mixing are different code. For Rick Dangerous, over 3.46 million samples a route, the correlation is 0.997 or more, with
  one gain, one delay and the sides exchanged. It comes 3.2 ms earlier; channels 0 and 3 are left, 1 and 2 right, while the games of that day had them the other way round (corrected on 27 December 2026: the sides now agree); a side does not leak into
  the other (6 of 35 parts in today's games). The other games' sound was heard, not compared.
- Interpreted instructions were 0 to 16 % in the short scripts and up to 59 % in a long one, past what the conversion had seen: it is the translation's coverage, the same with either machine.
- The picture's window: the box around the display windows of a frame (`rr_machine_take_window`) equals the reference's on one route of each game. When a window wider on one side is
  shown with the same margin on both is Retro-Recomp's choice (`display_window`, `rrhk_amiga.inc`), the same for both cores.

**A game that goes to 60 Hz by itself** on the PAL machine draws fewer lines; the rows of the picture it no longer reaches are black, as with vAmiga. Compared on an authored program with today's vAmiga player: the frames in which the
screen changes over differ, and after it two rows of every second frame, in a few pixels at the right edge, because a machine that started at 50 Hz does not draw the 228th clock of a long line. An install whose name says NTSC has neither.

## The ECS

`rr_machine_model` chooses the machine before the first clock: the ECS Denise, 60 Hz, or both. Without it the machine is the PAL Amiga 500, unchanged: five games, 3,000 frames each, gave the same trace, sound included, with the package before and after the ECS.
All of it is written from the published hardware description:

- Agnus: BEAMCON0; 60 Hz (lines of 227 and 228 clocks in turn, 262 and 263 lines); a programmed beam (VARBEAMEN with HTOTAL and VTOTAL, LOLDIS, VARVBEN); HARDDIS; DIWHIGH; the tenth bit of the sprites' lines; 2 MB of chip RAM.
- Denise: super high resolution, 1280 dots a line; sprites placed by quarters of a low resolution dot; BRDRBLNK, the black border; KILLEHB; DIWHIGH; DENISEID.

**References.** vAmiga 5.1 with its 2 MB ECS Agnus and ECS Denise, clock by clock; and Amiberry 8.6.0, looked at from outside (registers, memory, screenshots), where vAmiga and the published description disagree or vAmiga has nothing: which bits a colour register gives to which
super high resolution dot, the colours of sprites there (16 to 31), KILLEHB (the sixth plane is ignored), the border, and the whole programmed beam (a line has HTOTAL + 1 clocks, a frame VTOTAL + 1 lines). No emulator's code was used.

Random scenes and programs, « like vAmiga », never run before, Linux, 25 December 2026, 400 of each kind (`check`: kinds 10 and up are the ECS, 20 and up at 60 Hz, 30 and up the 60 Hz OCS machine):

| What | Run | Differ |
|---|---|---|
| Agnus: scenes | 7,200 | 5 |
| Denise: scenes | 7,200 | 28 |
| The whole machine, after every instruction: programs | 11,200 | 6 |

- Those that differ are registers written within a few clocks of the place where they count (the window's edges, sprites, the end of a line). Not compared: lines in which super high resolution begins or ends, the low bits of its colours, lines whose window's start moves to the far right or back.
- **Games** (the player's own installs, plain Amiga 500 games, on the ECS machine): Apidya, FaceOff, Crime Wave, James Pond, First Samurai (50 Hz), After Burner, OutRun, Qix (60 Hz), converted by Retro-Recomp 1.15.6. Four input scripts each, 192,000 frames with the interpreted CPU and
  192,000 with the translated game. The reference is Retro-Recomp's, in a private copy that chooses vAmiga's ECS Denise. Picture, RAM and registers were equal but for:
  the first 21 frames of After Burner and OutRun, RAM or registers in 1 and 11 of them (the 60 Hz machine began four clocks too early; corrected since, and 1,500 frames of `main` of the three 60 Hz games are all equal); After Burner, two pixels in one frame and RAM in two, where the game reads COPJMP1 and gets whatever was left on the bus. Crime Wave stopped at its manual page in those scripts, so little of it was compared there.
- The authored install of `tools/amiga_chips_selftest.py` (`--ntsc` for 60 Hz, `RR_ECS=1` for the ECS Denise): 3,000 frames on each of the four machines, picture, RAM, registers and resload calls equal, no instruction interpreted.
- The sound of seven of them (all but Crime Wave), 168,000 frames, follows vAmiga's with a correlation of 0.979 to 0.999 a side, with one gain, one delay and the sides exchanged (as above).
- The Windows executables gave the same frames as the Linux ones under Wine (24,000 frames), and Lorenzo played all eight on Windows and found them good. For that play test the WHDLoad slaves of two of them were corrected in a private copy, below.
- The picture's window equals the reference's on one route of each game but Apidya's, which opens wider on one side only.
- No game found so far uses super high resolution or a programmed beam: those rest on the scenes and on Amiberry. After Burner writes KILLEHB's bit, FaceOff BEAMCON0.

**Apidya and Crime Wave misbehave with vAmiga and with these chips alike**, so equality hides it. It comes from their WHDLoad slaves, written for faster Amigas; nothing here changes them. Apidya's walks the whole Copper list at each change of picture, about 50 lines at 7 MHz: the change misses the vertical blank, and
sprites vanish or are cut. Crime Wave's reads a word at an odd address, which a 68000 answers with an address error: black screen after the manual page.

## The floppy drive

`src/disk` is df0 and Paula's disk side: DSKLEN, DSKBYTR, DSKSYNC, the two interrupts, the three words her buffer holds; the motor, the head and its steps, the two sides, the index pulse, the sign of a changed disk. Agnus gives the
disk its three slots a line. `src/mfm.cpp` lays an ADF image out as MFM tracks. Written from the published descriptions of the chips and of AmigaDOS's track format; the mechanics' times were settled by observing vAmiga from outside. No emulator's code was used.

- **The drive keeps its real speed**: 300 turns a minute, a byte every 56 clocks, 380 ms for the motor, 11.8 ms before the head hears something useful after a step. There is no faster mode; Retro-Recomp runs a loading that shows nothing unpaced from outside, as with vAmiga.
- **Nothing is spent while the motor is off**: where the disk stands is worked out from the time when somebody asks. The nine scenes of `check/games.py` give the same frames as before, and two of them took 0.4 % more instructions, which is within what a change of layout does.
- `session/floppy.cpp` starts an Amiga 500 (512 KB of chip RAM, 512 KB of slow RAM) with the player's Kickstart as its ROM, or a stock Amiga 1200 (2 MB of chip RAM and nothing else) with a Kickstart of 512 KB. What a game writes, the change of disk by hand or by itself, and quick states work as in Retro-Recomp's session, with the same files: a disk saved with one core is read with the other.

Compared with vAmiga on Linux, 27 December 2026, « like vAmiga »:

| What | Run | Differ |
|---|---|---|
| The tracks made from a random image | 160 | 0 |
| Random programs that use the drive, reading and writing, after every instruction (`check`, kind 7) | 500 | 2 |
| The same on the ECS and at 60 Hz (17, 27, 37) | 300 | 3 |
| The authored game of `check/floppy.py`: loads, writes two tracks, gets its second disk by itself, loads again | 1,500 frames | 0 |
| Kickstart 1.3 and Lemmings 2 (three disks changed by themselves, a position saved on a fourth): picture, RAM, registers | 9,600 frames | 0; the saved file is the same |
| Kickstart 1.3 and Gods (two disks changed by themselves), with the exploration route | 9,000 frames | picture, RAM and CPU state at the end of each frame: 0 |
| Kickstart 1.3 and Speedball 2 | 4,500 frames | 0 |
| Gods converted by Retro-Recomp, with its translated code: the two routes of the conversion | 24,000 frames | 0; 0 instructions interpreted |
| Amiga 1200: random 68EC020 programs that use the drive (kinds 7 and 17 of `aga_machine`) | 300 | 20 |
| Amiga 1200: the authored game (`--a1200`) | 1,500 frames | 0 but for the place in the program at the end of 5 frames |
| Kickstart 3.1 and Hoi Remix, Frontier, Tinyus, Fire & Ice, Lotus III, Final Fight Enhanced, with random input, and the disks of the last three changed by hand: picture, RAM, registers | 7,000 frames each | the registers of the fourth frame, in every one: the end of that frame is seen an instruction earlier or later. Hoi Remix's saved file is the same |
| Fire & Ice converted by Retro-Recomp, with its translated code: the two routes of the conversion | 24,000 frames | the same frame's registers; 0 instructions interpreted |

The sound is not in these comparisons of whole games: the two resample it in their own way. The programs that differ see an interrupt of the disk a clock earlier or later, where the CPU uses the bus in the very clock of the disk's event. On the Amiga 1200 most of
them read the paddles' counters in the eight lines in which a start empties them. The six floppy games of the Amiga 1200, interpreted, took 78 to 97 % of vAmiga's time (1,500 frames, median of three runs, Linux). Of the six only Hoi Remix wrote on its disk.
No floppy game of the Amiga 1200 was played by a person yet. Three of the Amiga 500 were, by Arthur on Windows, 29 December 2026: Traps 'n' Treasures, Devious Designs and Gravity Force, and all three play well.
## The Amiga 1200

`rr_machine_init_1200` (`Machine::make_1200`) makes the other machine: Alice (`agnus.cpp`, `copper.cpp`, `blitter.cpp`: fetches of one, two and four words, eight planes, scan doubling), Lisa (`lisa.cpp`: 256 colours of 24 bits, HAM8, the extended scroll and window, wide
sprites, super high resolution), the same Paula and CIAs, and the bus as a 68EC020 at 14 MHz sees it. PAL, or 60 Hz with `rr_machine_model`: Alice's beam and Paula's clock are the Amiga 500's NTSC ones. The CPU is Moira's 68EC020 with its instruction cache.

**References.** vAmiga, whose own manual calls its AGA part incomplete; and Amiberry 8.6.0, looked at from outside with programs of our own, where vAmiga leaves something out or the two disagree: BPLCON4, half-brite, HAM6 and dual playfields with AGA's banks, late sprite words, the Blitter's
busy flag. There we follow Amiberry; `rr_lisa_habits` gives vAmiga's ways back for the comparisons.

Random scenes and programs, « like vAmiga », in this repository, Linux, 26 December 2026, 60 of each kind (`check/run.py --scenes 60`):

| What | Run | Differ | Compared at every |
|---|---|---|---|
| Alice: scenes, six kinds | 360 | 0 | clock |
| Lisa: scenes, six kinds | 360 | 5 | pixel |
| The whole Amiga 1200: random 68EC020 programs, seven kinds | 420 | 1 | instruction |

At 60 Hz, 27 December 2026, the same, 60 of each kind (kinds 10 and up): Alice 0 of 360, Lisa 4 of 360, the whole machine 3 of 420; and 100 more of each kind of program or scene differ as rarely as at 50 Hz. One clock near the end of a long
line, which vAmiga blocks after a jump of the Copper, is passed over, as on the Amiga 500. 60 Hz in stretches and clock by clock: 1,470 programs, no difference.

**Games at 60 Hz.** We know of no Amiga 1200 install made for NTSC, so European ones were started on the 60 Hz machine, on both cores: 2,400 frames a game, translated. RAM and registers are equal after every frame in Zool 2 and Slam Tilt, which stay at 60 Hz, and in Super Stardust and Alien Breed 3D,
which go back to 50 Hz by themselves within their first frames. The pictures are equal in Zool 2; elsewhere one frame a run differs, in rows that were not drawn (black here, vAmiga's own pattern there), and the right border of Super Stardust and Alien Breed 3D as at 50 Hz.
The Chaos Engine shows no picture at 60 Hz, on either core (4,000 frames, equal). No instruction interpreted. Alien Breed 3D found a fault, on every machine here: a program that goes to 50 Hz in the middle of a long line now ends that line after 227 clocks, as vAmiga does. Bitplanes with such changes at any clock
(kinds 6 and 16 of Alice's check): 5 of 480 scenes differ, by the one clock of a change written in the line's last ones.

The reference is Retro-Recomp's vAmiga since pull requests 36 and 37. Its programs now also start small blits in a loop the 68EC020 holds in its cache and ask at once whether the Blitter is busy: with the flag raised as
vAmiga did before, 125 of 180 programs differ. A line started again by its size alone, its registers not written again, leaves other words than vAmiga's; the programs do not do it, and it was not worked out.

Before that change, on 1,140 others, the Rust version and this one gave the same answer, line for line: 4 differ (GCC; the numbers name other scenes with clang).

**This version and the Rust one**, the same random programs and scenes on both, 26 December 2026, Linux, clang: 10,800 of the Amiga 1200 (Alice and Lisa alone and together, the seven kinds of 68EC020 programs, any register at any clock), 5.4 billion values compared
(the bus, what the CPU read and waited, registers, collisions, every pixel, sound, RAM), no difference; and 8,500 of the other machines, 5.2 billion values, no difference. In 94 of them the CPU never got the bus, on both sides. Under the compiler's address and undefined behaviour checks, 108 of them, no report.
One correction of the reference for that comparison: at 60 Hz, « like vAmiga », the Rust version of the Amiga 1200's branch let the Copper lose its odd clocks at the end of a long line, which the Amiga 500's versions do not.

**In stretches**, 27 December 2026, this version against the C++ one before it (which ran the Amiga 1200 clock by clock and is the one compared above), Linux, clang: 2,700 random programs and scenes of the Amiga 1200 asked clock by clock, 1,050 programs of its 68EC020 with
the accesses answered ahead as a game's session has them (picture, sound, RAM, registers, window), and 840 of the Amiga 500 in the same way, OCS and ECS, 50 and 60 Hz: no difference. 3,400 of the other machines clock by clock: 5 differ, all five with more than sixteen writes to Denise in one colour clock, as above.
28 programs in stretches under the address and undefined behaviour checks: no report. The five games above that need no Kickstart, translated, 2,400 frames each (Slam Tilt 3,400), against vAmiga's translated player: RAM and registers equal after every frame, the picture in all but 319 frames of Super Stardust (sprites in the hidden right border).

- Those that differ are of the kinds where registers are written at any moment. Longer runs of the Rust version, 2,400 scenes each: 3 for Alice, 17 for Lisa; about 2,000 programs for the machine, one kind among them with differences. The first differences were not worked out one by one.
- **Games** (the player's own installs, nothing of them is here), converted by Retro-Recomp 1.15.6 on 25 December 2026, before the chips were moved here: The Chaos Engine, Slam Tilt, Super Stardust, Zool 2, Alien Breed 3D: picture, RAM and registers equal to the reference after every frame, 82,567 frames with the
  interpreted CPU (three random scripts) and 50,000 with the translated game. Banshee, Pinball Illusions and Roadkill need the player's Kickstart 3.1: up to 18,000 frames a game, the first two equal; Roadkill's picture differs in one frame a script, its RAM in 0 to 187 frames of 8,000, by a byte in the one looked at: a sprite
  collision that vAmiga misses, most likely from a line whose video mode changes halfway. Not proven.
- **In this repository, the Rust version**, 26 December 2026, 2,400 frames a game with the translated game: Super Stardust, The Chaos Engine, Zool 2 and Banshee (the last with the Kickstart): picture, RAM and registers equal to today's Retro-Recomp after every frame. Interpreted: one instruction a script in Banshee, none in the others.
- **In this repository, this C++ version**, 26 December 2026, the same eight games converted by Retro-Recomp, 2,400 frames a game with the translated game (`convert --system a1200 --a1200-core chips`): Super Stardust, The Chaos Engine, Zool 2, Slam Tilt, Banshee and Pinball Illusions: picture, RAM and registers equal to the reference after every frame. Roadkill: RAM and registers equal, one frame a script with another picture. Interpreted: one instruction a script in the three games with a Kickstart, none in the others.
  Alien Breed 3D: RAM and registers equal; its picture differs in 1,432 frames of 2,400, and in the last frame of each script only in the last 18 columns of the full picture (686 to 703, a sprite in the right border, outside the window a player sees). In these two games the Rust version gives the same picture, sound, RAM and registers as this one after every frame.
  Those eight are from before pull requests 36 and 37 (the reference ran without the cache). Again with them, 2,400 frames each: Banshee: picture, RAM and registers equal after every frame. Super Stardust, which now runs with the cache on both sides: RAM and registers equal in every frame, the picture in all but 393 frames of one script; in the three of them looked at, 15 to 19 pixels in the last 18 columns differ, sprites in the right border as in Alien Breed 3D.
- This version's Windows executables of the eight games gave the same picture, sound, RAM and registers as the Linux ones under Wine (900 to 1,500 frames each, one random run). Not played by a person yet.
- The Rust version's Windows executables gave the same picture, sound, RAM and registers as the Linux ones under Wine (500 to 1,200 frames each).
- Lorenzo played Super Stardust, The Chaos Engine and Banshee on Windows. What he found, now corrected: the first two points below, and a picture that shrank for a moment when a game opened a larger window.

What the player gets and vAmiga's machine does not do, switched off in the « like vAmiga » comparisons:

- **The Kickstart's bus.** vAmiga, as Retro-Recomp uses it, reads the ROM of a 1200 over 16 bits; here it has 32.
- A blit started by BLTSIZH, and the Copper after an odd clock at a line's end.

Two more were found here first and are Retro-Recomp's own since pull request 37, so both cores do them, « like vAmiga » too:

- **The instruction cache.** WHDLoad starts a game with the 68EC020's cache off and a slave turns it on with `resload_SetCPU` (bit 8 of its modes), as seven of these eight games do. Without it Super Stardust has no time to count the bonus at the end of a level and stays there.
- **The Blitter's busy flag.** With the cache on, that game reads DMACONR a few clocks after BLTSIZE, before the blit begins. Amiberry shows the flag at the first read, always (2,000 blits for each of 8 delays, with 0, 4 and 8 planes). Alice has it from the write that starts the blit.

The window shown follows the game, DIWHIGH's quarters of a pixel and lines past 255 included (`rr_machine_take_window`, in super high resolution pixels for every machine). A window open for a single frame does not count.
In one script of Alien Breed 3D a sprite stands in the last 18 pixels of the picture, past the window shown, where vAmiga never draws one (`lines_past_the_end`).

Not covered: the serial port's input, a fast RAM card's own timing, HAM and dual playfield changes in mid-line.

## Where we leave vAmiga on purpose

The check stops the scene there, or sets the lines aside, and counts them. None of these was checked on a real Amiga.

Agnus:

- `stopped_odd_copper`: after bitplane DMA goes off, or Copper DMA comes on, in the middle of a line, vAmiga's Copper can go on in odd clocks. The published
  hardware gives it even clocks only.
- `stopped_outside_window`: with bitplane DMA off, or outside the vertical window, vAmiga can still fetch bitplanes, or keep sprites out, after
  a register write in mid-line.
- `stopped_early_sprite`: sprite fetches before line 25 after a DMACON write.

Denise:

- `lines_two_modes`: when BPLCON0 is written several times in a line and dual playfield or hold and modify changes, vAmiga draws everything after the first
  write in the mode of the last one. Here every write counts from its own place on.
- `stopped_sprite_tie`: a sprite's control word written up to five clocks before Agnus fetches the sprite's data. In vAmiga the control word can win over the data
  that came later. Here the later one wins.
- `lines_window_early`: DIWSTRT written at the start of a line (clocks $10 to $26). vAmiga decides early for windows that open left of the visible picture.
- `lines_past_the_end`: sprites at the far right, where the horizontal counter has started again: vAmiga never draws them. Lines are counted here when they differ there and nowhere else.
- Collisions: lines with attached sprites are not compared (vAmiga finds their collisions by colour and priority, the published rule by the sprites' bits). In
  dual playfield the four bits "odd planes with sprites" are not compared: vAmiga wants the even planes to match too where playfield 1 is in front.

Paula:

- `vamiga_skips`: vAmiga's output leaves out a byte when no new word came since the last byte of the same half, a guard its own header calls experimental. It
  is meant for very short periods, but with a normal one (124 or more) it also drops the low byte of a word when the next word comes late in it: 4 % of the bytes in
  the steady scenes. The published diagram plays them, and so does this Paula. The check applies vAmiga's rule to its own states and finds every output of vAmiga's
  (`unexplained_outputs` 0), so this is the only difference in what is heard.
- `stopped_odd_copper`: as for Agnus.
- POTGOR: a line driven low reads 0 here. In vAmiga the mouse's port reads 1 (not compared).

Disk (as shipped; the comparisons ran vAmiga's way):

- With WORDSYNC every sync word sets where the words begin. In vAmiga only the one a transfer waits for does.
- Cylinders 80 to 83, which no ADF has, hold noise in both, but not the same: a game that reads there (Lemmings 2, asking for a disk that is not in) finds other bytes.
- The disk turns as long as the motor is on. In vAmiga it stands still while the drive is not selected, or while a transfer to it has no word to write yet, and jumps ahead after a write.

CIAs and keyboard:

- `port_b_quirks`: vAmiga leaves port B's bit 6 high when CRA is written, for pulses, in the tick timer B runs out: it asks the other timer's pulse. The bit is then not compared.
- Sending a second byte with timer A running out every other tick is left out: vAmiga is one turn of the clock short there.
- A key nobody answers: here, as published, the keyboard says $F9 and sends it again. vAmiga starts anew ($FD, $FE) and loses it. More than ten keys waiting: $FA, vAmiga is silent. Caps Lock:
  here the keyboard has its light and reports presses only. An answer in the middle of a code: vAmiga takes it for the answer to that code, which is lost; here the code goes out again (what the keyboard's own program does then is not published).
- A key pressed while the computer holds the line of a keyboard that is idle and waits for no answer: vAmiga sends the code at once and takes the line's release for the answer to it, so the key is lost; here it waits and goes out when the line is
  free. Which of the two a real keyboard does is not known: we have no document and no measurement for it.
- An alarm that matches a number the counter never shows (the lower twelve bits are back to 0, the upper not yet moved) rings, as in vAmiga. How long a pulse takes to reach a reading (20 ticks in CIA A, 43 in CIA B)
  is vAmiga's too: we have no document for it.

## Not covered

- Equality with vAmiga is not equality with the hardware.
- Known differences left in Agnus, with the kind and number of a scene that shows each (the built `agnus KIND 1 NUMBER` runs it alone):
  - the vertical window opened by a write in mid-line while bitplane DMA comes on (5: 70185);
  - a CPU write to COPJMP close to one of the Copper's own fetches (5: 30145, 50498);
  - a bitplane pointer written in a line's last clocks (5: 30155);
  - a sprite's pointer at the first line of sprite DMA (3: 50494).
  The causes are our reading of the traces, not proven one by one.
- Left out of Agnus's random scenes because they differ or were not worked out: DDFSTRT at $d8 or above, and DDFSTOP below $18; two writes to BPLCON0 less than about
  six clocks apart; a DMACON write two clocks after a BPLCON0 write; two writes to the same sprite register three clocks apart (a 68000 does not do that).
- The Blitter's one difference of the first step (four channels and fill: vAmiga leaves the last word unfilled) is left out of the scenes.
- The ECS Denise has no genlock bits. The half-brite pixel is given as a colour and a mark.
- Denise, open: with DIWSTRT's horizontal part below the counter's first position and DIWSTOP's beyond its last, neither comparator ever meets, and the window stays as it was. vAmiga shows
  the picture again on the first line of the next frame, we keep the border (5: 11000158). We do not know which the hardware does.
- The first line with bitplanes of each scene is not compared: vAmiga's window starts open after a reset.
- Two illegal modes follow vAmiga without a document to support them: hold and modify in high resolution is ignored, and which of the two high resolution pixels
  counts for a sprite's collision.
- The two ports take CD32 pads instead of joysticks (`rr_machine_pad`): the buttons one by one on the second button's line, a place for each pulse the program gives on the fire line. `tools/amiga_cd32_pad_selftest.py --chips` checks them.
- One drive, df0, for double-density disks. An image is laid out as AmigaDOS does, so a protection that is not in the image is not there. The speed of the motor does not vary. Nothing is connected to the serial port. Nothing is ever attached to the paddles' pins: POTxDAT counts lines from a start on, for ever. A write to VPOSW sets LOF and does not move the beam; VHPOSW does nothing.
- After the 68000's RESET instruction the beam goes on: the CIAs start again, the interrupts and the DMA are off, the screen is empty. vAmiga's starts a new frame with every chip as when the power comes on. With the chips « like vAmiga » (`Machine::from_the_top`) they do too, but for the buttons held, which vAmiga forgets.
- The Amiga 500 runs a Kickstart for games on floppy disks only: an install that needs one is refused there.
- A program can keep the beam from the place where a frame ends (lines of 18 clocks or fewer: BEAMCON0, HTOTAL). The caller then gets its frame after the longest one a beam can make, 2,049 lines of 257 clocks, so that a game's window goes on answering; it shows nothing new. No game known does it.
- The two filters follow the circuit's component values and are tested against its formula, within 3 %. They were not compared with vAmiga's or with a real Amiga. The change of rate is
  an average of the clocks of each sample.

## Speed

Milliseconds a frame, 26 December 2026, one Linux cloud machine; a PAL frame lasts 20 ms. Whole players without a window, run at the same time, a core each; medians. Both built as a player's game is: clang, ThinLTO.
vAmiga's has the first Denise in every row, as today's games do. The percentage is the median of the runs' own ratios to vAmiga.

| What | vAmiga | These chips | With the ECS Denise |
|---|---|---|---|
| The authored install, translated code, 9 runs of 1,500 frames | 2.14 | 2.10 (98 %) | 2.11 (103 %) |
| Action, 5 planes | 2.32 | 1.95 (84 %) | 2.13 (85 %) |
| Sport, 4 planes, 20 bobs | 1.81 | 1.61 (88 %) | 1.77 (97 %) |
| Two playfields | 2.26 | 1.87 (83 %) | 1.97 (88 %) |
| High resolution, 4 planes | 1.56 | 1.30 (84 %) | 1.45 (94 %) |
| Lines, 3 planes, a busy CPU | 1.36 | 1.38 (100 %) | 1.53 (111 %) |
| Hold and modify, still | 3.86 | 1.64 (42 %) | 1.80 (47 %) |
| Still picture with music | 1.20 | 0.99 (83 %) | 1.11 (91 %) |
| 64 colours, 8 sprites | 2.25 | 1.96 (87 %) | 2.11 (93 %) |
| Action at 60 Hz | 2.01 | 1.72 (88 %) | 1.79 (88 %) |

The scenes are `check/games.py`'s, 15 runs of 500 frames each, everything on the interpreter on both sides; every scene's last picture was the same.

Six real games, 27 December 2026, the same machine and compilers: translated code, random play (keys, joystick and mouse), 12 runs of 3,000 frames, processor time instead of time on the clock:

| Game | vAmiga | These chips | With the ECS Denise |
|---|---|---|---|
| Rick Dangerous | 1.28 | 1.22 (94 %) | 1.32 (104 %) |
| Lotus Turbo Challenge 2 | 1.56 | 1.52 (97 %) | 1.68 (108 %) |
| Stunt Car Racer | 1.32 | 1.14 (89 %) | 1.28 (96 %) |
| Shadow of the Beast | 1.25 | 1.22 (97 %) | 1.33 (106 %) |
| Pinball Dreams | 1.93 | 1.24 (65 %) | 1.38 (73 %) |
| Turrican II | 1.56 | 1.41 (90 %) | 1.53 (97 %) |

An earlier set of 8 runs gave 102 to 105 % for Rick Dangerous, Lotus 2 and Shadow of the Beast, and 67 to 84 % for the others: call the first three level with vAmiga. The machine is noisy (one run's ratio can be 25 points off), so a few per cent mean nothing.
The Blitter alone is still slower than vAmiga's: 18 to 21 ns a slot against 12 to 14 (GCC).

**On Windows**, Arthur Reboul Salze's PC, 27 December 2026, the version of that day (main ff126f6), processor time against vAmiga: Turrican II 93 to 97 % (ECS Denise: 104 to 106 %), Pinball Dreams 85 to 92 % (91 to 100 %), Lotus Turbo Challenge 2 110 to 114 % (121 to 122 %).

Lotus 2 was then looked into. Its 68000 reads memory about 26,000 times a frame, and each read asked for more than a word of RAM on a known bus needs; `rr_machine_word_ahead` answers that one alone.
A frame went from 15.7 to 14.4 million instructions (vAmiga: 15.6). Processor time against vAmiga, before and after, the same frames, side by side on one cloud machine:

| Lotus Turbo Challenge 2 | Before | Now |
|---|---|---|
| Linux program, 8 runs of 2,000 frames | 89 % | 86 % |
| Windows program (clang, mingw-w64) under Wine, 6 runs | 96 % | 92 % |
| The same with the ECS Denise | 105 % | 100 % |

It has not been timed again on a Windows PC, where the figures above were higher from the start.

**After the AGA chips** the Amiga 500 got slower again: on Arthur's PC Lotus 2 took 11 to 16 % longer, Turrican II about 5 % (27 December 2026). 28 December 2026, on one Linux cloud machine, translated code, the same random play, 14 runs of
1,500 frames after the first 100, processor time of the quickest run against the version before the AGA chips (80a5cdd):

| Game | With the AGA chips | Now | Instructions a frame: before, with the AGA chips, now |
|---|---|---|---|
| Lotus Turbo Challenge 2 | 107 % | 101 % | 14.9, 15.6, 14.6 million |
| Turrican II | 104 % | 100 % | 13.3, 13.7, 13.0 million |

Two causes. Questions only an Amiga 1200 has to ask (FMODE's fetches, the clock its CPU still holds) were asked at every word: now the session asks once where it must stop, and FMODE's own loop is another one. And what runs at every line no longer
fitted in a processor's first cache for instructions, where each kind of access had its own copy of the machine's part: with one copy for the 68000, and the rare clocks apart from the usual ones, 81,000 misses a frame instead of 108,000
(47,500 before the AGA chips; `cachegrind`, 32 KiB). The Amiga 1200's scenes take 95 to 100 % of the instructions they took. On Windows, joined to a player built for its one Amiga, 29 December 2026, a tendency only, the PC in use (48 runs of 900 frames each, in turn; the quickest and the best eighth, against the same without this):
Lotus Turbo Challenge 2 92 and 100 %, Turrican II 96 and 95 %. On the Amiga 1200 the same calls cost Super Stardust 3 to 5 %, so a game built for it keeps its copies (`RR_APART_500`, `bus.h`): Super Stardust 99 and 99 %, Zool 2 99 and 100 %.

### The Amiga 1200

27 December 2026, one Linux cloud machine, clang with ThinLTO on both sides, the two players at the same time, a core each. Milliseconds a frame; the percentage is the median of each run's own ratio to vAmiga. "Before" is this library before it ran the Amiga 1200 in stretches (57c3903), measured the same morning in the same way.

Five real games, translated code, random play, 12 runs of 3,000 frames, processor time:

| Game | vAmiga | These chips | | Before |
|---|---|---|---|---|
| Zool 2 | 3.20 | 1.79 | 57 % | 185 % |
| Alien Breed 3D | 2.04 | 1.67 | 83 % | 155 % |
| Super Stardust | 2.86 | 2.42 | 86 % | 188 % |
| The Chaos Engine | 1.88 | 1.73 | 94 % | 212 % |
| Slam Tilt (another random play, the first one ends the game) | 2.19 | 2.20 | 106 % | 198 % |

At 60 Hz, 5 runs of 3,000 frames in the evening of the same day: Zool 2 2.44 against 1.36, 56 %. The authored scene « action at 60 Hz », 2 runs: 94 %.

Authored scenes, interpreted CPU on both sides, 9 runs of 500 frames (`check/games.py --a1200`), and the authored install, translated, 12 runs of 3,000 frames:

| Scene | vAmiga | These chips | | Before |
|---|---|---|---|---|
| The authored install | 2.24 | 2.42 | 108 % | 172 % |
| Action, 5 planes | 2.66 | 2.37 | 89 % | 197 % |
| Sport, 4 planes, 20 bobs | 2.01 | 1.68 | 83 % | 214 % |
| Two playfields | 2.65 | 2.27 | 85 % | 220 % |
| High resolution, 4 planes | 1.88 | 1.62 | 87 % | 251 % |
| Lines, 3 planes, a busy CPU | 2.08 | 2.18 | 106 % | 224 % |
| Hold and modify, still | 3.68 | 1.96 | 53 % | 128 % |
| Still picture with music | 1.51 | 1.02 | 68 % | 263 % |
| 64 colours, 8 sprites | 2.58 | 2.49 | 97 % | 236 % |
| 256 colours, 8 sprites | 2.57 | 2.38 | 95 % | 177 % |
| 256 colours, 20 bobs | 2.19 | 1.88 | 87 % | 182 % |
| Two playfields of 16 colours | 2.61 | 2.29 | 88 % | 213 % |
| HAM8, still | 3.51 | 1.81 | 51 % | 113 % |
| High resolution, 256 colours | 2.67 | 2.35 | 89 % | 168 % |
| Sprites 64 pixels wide | 2.39 | 2.34 | 97 % | 183 % |

The machine is noisy: single runs of a game went from 50 to 162 %. An earlier set of the same day, with nearly this code, gave Zool 2 64 %, Alien Breed 3D 86 %, Super Stardust 98 %, The Chaos Engine 100 % and Slam Tilt 111 %. What is slower than vAmiga is a CPU at work in chip RAM
while the Blitter runs: each access there is looked at one by one. The last pictures are the same but for hold and modify, where vAmiga clears four low bits. None of this was timed on Windows.

Where it comes from. The chips run clock by clock only where something happens; between two such places:

- **Agnus** knows how far nobody but the bitplanes and the Blitter wants the bus and no comparator finds anything, and does those clocks in one go. The CIAs, the keyboard, Paula and the sound stand still until one of them has something to do; the filters' work on a steady input is one matrix.
- **Denise** draws a line, or what lies between two register writes, in one go: the planes' words become a byte a pixel, then colours; sprites and collisions only where there are any.
- **The CPU** tells the machine of its clocks only when it has to: `rr_machine_run` says how long the interrupt level cannot change, and `rr_machine_access` answers a read or a write on a predictable bus without running the machine up to it (`rr_machine_word_ahead` a 68000's word of RAM, the usual case). A CPU that waits for the bitplanes waits in one go.
- **Lisa** does as Denise does, over any stretch of a line in which nothing but the planes' words is written, with 64 bits of each plane at a time.
- **The Blitter** passes its slots in a row where nothing else happens, and each word reaches the RAM in its slot. It could also owe the words of a copy or a fill and pay them in a row later (`RR_CHIPS_OWED_WORDS`): in most games the program looks too soon for that to pay, so it is off since 28 December 2026. Measured on Windows that day, on a PC in use, a frame of nine games against the version before, with the player built for one Amiga and this: Lotus 2 87 %, Turrican 2 and Pinball Dreams 90 to 92 %, Slam Tilt, Banshee and Zool 2 93 to 94 %, Alien Breed 3D 90 and 96 %, The Chaos Engine 96 and 97 %, Super Stardust 99 and 102 % (without this 98 and 97 %: it is the one game that owing helped).
- **A game's player** is built for one Amiga (`RR_CHIPS_MODEL`, 500 or 1200): what only the other does is left out. The tests, `check/` and the reference player are built for both.
- **The Amiga 1200's CPU** has its accesses answered in the same way, over 32 bits; one that finds the Blitter in its way waits in one go with it.

What each clock does is unchanged, and so is the way to ask for it: `rr_machine_clock` still runs one.

## Origin

Written from the published hardware description (DMA slots, fetch units, sprites, the Copper's instructions, the Blitter; parallel to serial converters, scroll,
priorities, collisions; the sound channels' state diagram), then settled by observing vAmiga from outside. vAmiga's Copper, Blitter, sequencer, Denise, pixel engine, Paula, CIA and keyboard code was not read, only class
headers, the event dispatch of the Blitter and the first lines of its DMA and register files; the check drives it through its class interface. Rules that come from
observation alone are marked "Observed on vAmiga" in the source.
