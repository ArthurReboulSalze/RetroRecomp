# The Amiga's OCS and ECS chips in C++ (RR-Chips)

The Amiga's second core, in development and offered to no player (`retrorecomp/machine_cores.py`, [AMIGA.md](../../docs/AMIGA.md)). One small MIT library of our own in C++20, no
dependency, with a C interface (`include/rr_amiga_chipset.h`): Agnus (OCS/ECS, PAL and NTSC) with its Copper and its Blitter, Denise (OCS/ECS), Paula with the Amiga 500's two filters, the two
CIAs, the keyboard and the control ports, and `machine`, which joins them with the memory map and the CPU's bus. Written with an AI (Claude) for Lorenzo Castelletta.

One call moves the machine by one colour clock; another is a word or byte the CPU reads or writes, which answers with the data and the clocks the CPU had to wait. The states are plain
values: a copy is a snapshot. The CPU is the caller's: a random program's in `check`, a game that Retro-Recomp has translated in `session`.

`session/session.cpp` takes the place of `native/amiga_machine/amiga_session.cpp` behind the same `amiga_session.h`. Retro-Recomp's player, its resload layer and the routines it
generated for the game are compiled unchanged. No file of vAmiga is, apart from Moira (MIT): the translated routines call its bus functions, and its interpreter is the counted fallback.

These chips are emulated, clock by clock, in our own code: they are not a translated program, and no figure here says hardware fidelity or latency.

## Try it

- `python -B tools/amiga_chips_selftest.py --chips-only` (from Retro-Recomp's root): the chips' own tests, fifty-eight short ones, with nothing but CMake and a compiler.
- The same without `--chips-only`: an authored WHDLoad install, no game and no ROM, converted and played on both machines.
- `python -B check/run.py --rr <Retro-Recomp source folder>`: each chip and the whole machine against vAmiga (Retro-Recomp's pinned one) on random scenes and programs. It writes
  only in `--work`. `--scenes` and `--first` choose how many scenes, and which. The numbers name the same scenes with clang only: GCC works out a call's arguments in another order.
- `python -B check/games.py --rr <Retro-Recomp source folder> vAmiga=<player> chips=<player>`: what a frame costs, in nine authored scenes made like games.
- A game: set `RETRO_RECOMP_AMIGA_CHIPS=1` and convert it with `--amiga-core chips`. It is measured and not published. An install whose name says NTSC gets the 60 Hz machine; `RR_ECS=1` gives any of them the ECS Denise.
- `RR_CLOCK_BY_CLOCK=1` makes such a game run its machine clock by clock instead of in stretches (`rr_machine_by_clock`): the same picture, sound and RAM, much slower. When a game goes wrong, it tells a fault of the stretches from one of the chips.

## Two versions, one behaviour

The chips were first written in Rust (24 to 26 December 2026) and compared with vAmiga and with games in that form. Then they were rewritten in C++, so that a game needs no other compiler than the one Retro-Recomp ships,
and the Rust version, which is no longer here, was the reference: the same random programs on both, 26 December 2026, Linux, clang. After every one of them, and while it ran, the bus, what the CPU read and waited, the registers, interrupts, collisions,
picture, sound samples and the RAM had to be the same.

| What | Programs | Values compared | Differ |
|---|---|---|---|
| The plain translation | 12,750 | 7.8 billion | 0 |
| The first faster one, on which the games below were played | 6,800 | 4.1 billion | 0 |
| The one that is here, run in stretches (`rr_machine_run`, `rr_machine_ahead`) and clock by clock | 6,800 | 3.7 billion | 3 |

The three are programs of the comparison that no Amiga can run: with more than sixteen register writes in one colour clock the list where Denise keeps those not yet due is full, and what falls out of it is not the same, because
the bitplanes' words no longer wait in it. With a place kept for them there the three are equal too. In three more of the second row the comparison was cut short: with a programmed beam and bitplanes in every slot the CPU can wait for the bus for longer than the test allows, in Rust as in C++.
Against vAmiga, 6,400 new random programs and scenes of the machine, Agnus and Denise, OCS and ECS, gave the same answer with both versions, line for line: 14 differ from vAmiga, of the rare kinds below.
With the version that is here 8,204 more, Paula and the CIAs included: 7 differ from vAmiga, and the first faster version gives the same answer on those 7.
The authored install was equal to vAmiga's again, 3,000 frames on each of the four machines (OCS or ECS, 50 or 60 Hz), no instruction interpreted.

A second comparison with the Rust version, by another session of the AI: 30,300 more programs, no difference, and 3,400 under the compiler's address and undefined behaviour checks, no report.

**The six Amiga 500 games below, converted again with the version that is here** by Retro-Recomp 1.15.7 (`--amiga-core chips`), 26 December 2026, Linux: 14,400 frames against the conversion's vAmiga reference and 108,000 of random play against today's game (vAmiga).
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
  clocks after its DMA came on in one; sprite fetches before line 25 after a DMACON change; the mouse button's pin and POTGOR's lines, which a program cannot drive low; a keyboard that starts
  again and loses a code nobody answered; one that remembers nine keys and does not say when there were more. A game that polls such a thing takes another path, or the same one a clock later, and nothing after
  it could be compared. As shipped, the pictures of `main` and `explore` were all the same too.
- **The sound is not the same sample for sample**, and cannot be: the filters and the mixing are different code. For Rick Dangerous, over 3.46 million samples a route, the correlation is 0.997 or more, with
  one gain, one delay and the sides exchanged. It comes 3.2 ms earlier; channels 0 and 3 are left, 1 and 2 right, while today's games have them the other way round; a side does not leak into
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
- The sound of seven of them (all but Crime Wave), 168,000 frames, follows vAmiga's with a correlation of 0.979 to 0.999 a side, with one gain, one delay and the sides exchanged.
- The Windows executables gave the same frames as the Linux ones under Wine (24,000 frames), and Lorenzo played all eight on Windows and found them good. For that play test the WHDLoad slaves of two of them were corrected in a private copy, below.
- The picture's window equals the reference's on one route of each game but Apidya's, which opens wider on one side only.
- No game found so far uses super high resolution or a programmed beam: those rest on the scenes and on Amiberry. After Burner writes KILLEHB's bit, FaceOff BEAMCON0.

**Apidya and Crime Wave misbehave with vAmiga and with these chips alike**, so equality hides it. It comes from their WHDLoad slaves, written for faster Amigas; nothing here changes them. Apidya's walks the whole Copper list at each change of picture, about 50 lines at 7 MHz: the change misses the vertical blank, and
sprites vanish or are cut. Crime Wave's reads a word at an odd address, which a 68000 answers with an address error: black screen after the manual page.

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

CIAs and keyboard:

- `port_b_quirks`: vAmiga leaves port B's bit 6 high when CRA is written, for pulses, in the tick timer B runs out: it asks the other timer's pulse. The bit is then not compared.
- Sending a second byte with timer A running out every other tick is left out: vAmiga is one turn of the clock short there.
- A key nobody answers: here, as published, the keyboard says $F9 and sends it again. vAmiga starts anew ($FD, $FE) and loses it. More than ten keys waiting: $FA, vAmiga is silent. Caps Lock:
  here the keyboard has its light and reports presses only.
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
- No disk (DMA, controller, its interrupts), no serial port, no paddles (POTxDAT). A write to VPOSW sets LOF and does not move the beam; VHPOSW does nothing.
- No Kickstart has run on the machine. Not there either: Amiga 1200, multiplayer, CD32 pads, a faster CPU.
  An install that gets CD32 pads today is refused, like a floppy game or one that needs a Kickstart.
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

Where it comes from. The chips run clock by clock only where something happens; between two such places:

- **Agnus** knows how far nobody but the bitplanes and the Blitter wants the bus and no comparator finds anything, and does those clocks in one go. The CIAs, the keyboard, Paula and the sound stand still until one of them has something to do; the filters' work on a steady input is one matrix.
- **Denise** draws a line, or what lies between two register writes, in one go: the planes' words become a byte a pixel, then colours; sprites and collisions only where there are any.
- **The CPU** tells the machine of its clocks only when it has to: `rr_machine_run` says how long the interrupt level cannot change, and `rr_machine_ahead` answers a read or a write on a predictable bus without running the machine up to it (`rr_machine_word_ahead` a word of RAM, the usual case). A CPU that waits for the bitplanes waits in one go.

What each clock does is unchanged, and so is the way to ask for it: `rr_machine_clock` still runs one.

## Origin

Written from the published hardware description (DMA slots, fetch units, sprites, the Copper's instructions, the Blitter; parallel to serial converters, scroll,
priorities, collisions; the sound channels' state diagram), then settled by observing vAmiga from outside. vAmiga's Copper, Blitter, sequencer, Denise, pixel engine, Paula, CIA and keyboard code was not read, only class
headers, the event dispatch of the Blitter and the first lines of its DMA and register files; the check drives it through its class interface. Rules that come from
observation alone are marked "Observed on vAmiga" in the source.
