# Sega 32X

**Status: supported** (from 1.15.0, on the owner's play test). This page says what "supported" covers, what was measured and what is left out.

### What "supported" means here

- **What is offered.** Cartridges (`.32x`, or a ZIP holding one) from the player's own dumps, NTSC or PAL. The 68000, both SH-2 and the sound Z80 run as native code made from what the conversion's routes ran; the rest is
  interpreted and counted for each processor. Battery and serial EEPROM saves, quick states, up to four pads, the shared menus and looks, multiplayer in the standard (synchronised) mode. **No BIOS is needed**: the boot is ours.
- **What backs it.** On every conversion, the native game equals a fresh run of our own interpreters, frame by frame, for the delivered file too; on two games, MAME 0.289's pictures and sound (section 5). It is not hardware fidelity: nothing was
  compared with a real 32X.
- **Known limits.**
  - A conversion learns from short routes. On play it never saw, the interpreter ran up to 11.8 % of a processor's instructions on NBA Jam Tournament Edition, 7.4 % on Doom, 4.9 % on Virtua Racing Deluxe, 2.3 % on
    T-Mek, 1.8 % on Star Wars Arcade, and under 0.5 % on ten other games (section 5). Interpreted code is slower. A longer scan level plays longer routes.
  - A frame asks for much more than a Mega Drive's: four processors run. 9 to 12 ms were measured on a loaded PC; a slow PC may not hold full speed. No figure of a quiet PC exists yet.
  - Twenty-five cartridges of the 33 looked at were converted, all with success (section 5). The others were not: Brutal Unleashed, FIFA Soccer '96, Golf Magazine 36 Great Holes, RBI Baseball '95, Star Trek
    Starfleet Academy, Toughman Contest, World Series Baseball and WWF WrestleMania.
  - No one has played a game through; the multiplayer was played by scripts only, and with the two cartridges that have a serial memory not at all.
  - 32X discs, the analogue stick of After Burner and cartridges that use the serial link between the two SH-2 are left out. A 256-point Mega Drive picture is widened in place.
  - Player feedback and path sharing are off.
- **Qualification**: the `s32x` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list). Partial there: the CPU vectors (G10: none exists for the SH-2) and the hardware proof (G11).

## 1. Scope

| Included | Left out |
|---|---|
| Cartridges (`.32x`, or a ZIP holding one), up to 4 MiB, NTSC and PAL, with battery RAM and the serial EEPROM of two cartridges, three- and six-button pads, four pads | 32X discs (they also need the Mega-CD), the analogue stick of After Burner, cartridges that use the serial link between the two SH-2 |

**What you give:** the cartridge's file, nothing else. The machine has no option of its own: NTSC or PAL comes from the header (a cartridge for Europe only runs in PAL), and the video timing of the conversion
list overrides it. **The keys and pads** are the Mega Drive's ([MEGADRIVE.md](MEGADRIVE.md#controls-and-options)).

The machine is a Mega Drive with an adapter: two SH-2 (SH7604) at 23 MHz with their cache, 256 KiB of SDRAM, two frame buffers and a video
chip that mixes its picture with the Mega Drive's pixel by pixel, PWM sound, and communication registers shared with the 68000.

### How a cartridge is recognised

By two headers, never by its name: the Mega Drive header at `$100`, then the module header at `$3C0`, which tells the adapter's boot where
the SH-2 program is in the cartridge, where it goes in SDRAM, its length, and the entry point and vector base of each SH-2. Each address must be possible.
The name in front of the module header is not checked: some cartridges write their title there. A `.32x` file without these headers is refused, and so is one of an odd size or over 4 MiB.

Two facts a header does not give come from a short table by product number (`retrorecomp/s32x.py`, read in ares, ISC): the serial memory of NBA Jam Tournament Edition (24C04) and of NFL Quarterback Club (24C02), whose headers only say
that there is one; and the regions of Shadow Squadron, whose lone `E` is the hexadecimal mask of America and Europe, not the letter of Europe, so it starts in NTSC.

## 2. The route

- **The Mega Drive half** is the Mega Drive's own adapted runtime: its files are staged by its own modules and the copies of this one game are edited (section 5). No file of the Mega Drive changes.
- **The SH-2** are translated ahead of time to guarded native runs, with a counted interpreter fallback (section 3).
- **The 32X half** (registers, video chip, PWM, the order between the processors) is written here, after permissively licensed references (section 4).
- **The boot ROMs** of the adapter: a replacement written for this project, driven by the module header, is the default, so that no file is asked of the player. The player's own three files
  are not used; none is shipped or downloaded.

## 3. The SH-2 chain

In the repository since 2 December 2026. The chain is the project's SH-2, shared with any machine that uses the processor: its core and
our edits, the on-chip modules, the native runs, code that changes, the waits and its self-test are described on
[CPU_SH2.md](CPU_SH2.md). What is the 32X's own:

- **The user break registers** keep their words and make no break: After Burner uses them as storage.
- **Code that changes.** Games load small routines over each other, in the cache's data array above all, and some code rewrites itself.
  Virtua Fighter interpreted 15.1 M SH-2 instructions on its first route before, none since.

A replay on seven cartridges, read in place (2 December 2026): their SH-2 routines, called one by one with made-up arguments, in the interpreter and in the native runs. **No game
is running there, and no interrupt is taken.** The runs were made from what the first 6,000 calls reached, then 12,000 calls were compared, the first 6,000 among them: no difference, with and without waits.
102.4 million instructions were native and 134,388 interpreted (0.13 %): 127,934 in Doom, 3,559 in Virtua Fighter, 2,895 in Metal Head, none in the four others. 102,324 of Doom's were at
addresses whose word was no longer the one the run was made from. The native code takes 181.2 bytes an instruction over 50,793 instructions, just above the 180 set as the limit; the largest cartridge is Virtua Fighter with
216.4 (a cartridge above 220 is to be reported).

## 4. The adapter

In the repository since 2 December 2026: `native/s32x_machine/s32x_board.c` and the boot of `retrorecomp/s32x_board.py`,
written after [ares (ISC), MAME's `mega32x.cpp` (BSD-3-Clause) and ChaotixRecompiled (MIT)](../licenses/s32x-machine.md).

- **Order.** Time is the SH-2's clock. The 68000 leads; each of its accesses first runs the two SH-2 up to it. An access of a SH-2 to a register, the palette, the frame buffer or SDRAM is applied
  only when no access of the other SH-2 can come before it, nor, for the registers and the frame buffer, an event of the picture or the PWM; at the same clock the master comes first. The SH-2 that is
  ahead waits for the other. `TAS.B`, the lock the two share, keeps the bus from its read to its write: nothing of the other comes between. An instruction
  that began before the 68000's access and reaches its own after it waits too: the 68000 may be taking the cartridge's bus just there (`68343a21`). The result does not depend on how often the 68000 stops to run them (checked, with a word of SDRAM that both take without asking).
  **Until 13 December 2026** the two took turns of 16 clocks, and SDRAM was ordered to that only.
  **Not modelled**: the bus the two share. An access costs its clocks whether or not the other is on the bus at that moment, and the order of two accesses at one clock is ours. Looser than the rest: the fetch
  of code from SDRAM is not ordered, and what one SH-2 does to the other's request lines is seen by it at its next such access, or at the end of the slice.
- **Waits are jumped.** The two SH-2 spend most of their time waiting: 41 to 91 % of the instructions of one SH-2 on the routes of three games. A loop that only counts a register down is done at once, as far as the next event; a program
  that came back to the same place with the same registers, wrote nothing and read at most one shared word goes to the next event, or stops until the other SH-2 is about to write that word. The clocks, the counts and what is read are those of the loop run
  turn by turn: the interpreters run every turn, and every conversion compares the two. `RR_S32X_PLAIN=1` runs every turn with the native code too.
  **NBA Jam Tournament Edition was refused by that comparison** (14 December 2026): one SH-2 read a register just past the moment the 68000 took the bus, at once when the other was in a jumped wait and after the pause otherwise,
  and the slave ended three instructions apart. The rule above is the fix. Looking for its like, three more turns that say nothing of the next ones were found and closed (`06c90830`): one that fetches its code into the cache, one in which the
  CPU stood still, and one that changes only PR, GBR, VBR, MACH or MACL.
- **The boot** is two small SH-2 programs and a 68000 vector table, real code that our SH-2 run. The master sets the bus registers, clears SDRAM, copies the program the module header names, writes
  the cartridge's sum and `M_OK` to the communication ports, turns the cache on and starts; the slave answers `S_OK`.
  The two programs never share an address, so that each has its own native code.
- **The boot beside the player's own files.** On 2 December 2026 the three known files (CRC `5c12eae8`, `dd9c46b8`, `bfda1fe5`) were run on this board, read from outside the project, and only their effects
  were looked at: on the 33 cartridges tried, the two boots leave the same stacks, status, GBR, vector base,
  R14, bus and on-chip registers, communication ports, frame buffers and SDRAM when the master enters the cartridge's program (one more access counted on one cartridge, whose header names a source outside the cartridge).
  Two things we had wrong came from it: the stacks are fixed, not those of the vector tables, and a reset of the 68000 goes to the cartridge's table too. The sum is the one of the cartridge (from `$200` to the end in its header, nothing when the header's word is 0), not the header's word. Not compared: the refresh timer's own register, whose flag depends on the time. Not the same: the other general registers
  and PR, what the cache holds, the security check (the real master answers `SQER` and stops when the cartridge's start code is not the expected one; ours does not look), the 68000 code at `$C0`
  (ours is a plain return), and the time: that day the real start took 4 to 38 million states with our placeholder waits and ours under 3 million; ours adds up the cartridge since 13 December (section 5). Both ran on our board with no 68000 program: this
  says that the two boots agree here, not that a real machine does the same.
- **The picture** gives each line in the three modes (packed, direct, run-length) and mixes it with a Mega Drive line, by the through bit, the priority bit and the backdrop.
- **The PWM** keeps one pair of samples a period, for the player to resample.

`tools/s32x_board_selftest.py` checks it on a cartridge written there; `--defects` puts its table of mistakes back on a copy and must see each. The answers are those of the references: **they do not prove a real 32X.**

Where the references disagree or say nothing, the choice made, to be settled by games or hardware:

| Question | Here | Otherwise |
|---|---|---|
| The screen shift register | the packed mode only, as ares | all three modes in MAME |
| The 68000's data port | two blocks of four words, as MAME. A word into a full port is a loss and counted; one after the declared length is a surplus, counted apart: Virtua Racing Deluxe writes 65 words for a length of `$41`, which the register makes 64, and its SH-2 asks for 64 | one queue of eight in ares |
| The vertical interrupt of a SH-2 that did not clear it | ends with the blanking, as ares | kept in MAME |
| A frame buffer access while a swap waits | the buffer in use answers, as MAME. Doom keeps its data behind the picture and stopped with a bus error (its own message) when it was refused | no effect in ares, which doubts it |
| A frame buffer access by the side that does not own it | no effect, counted | not known |
| `FEN` and the frame buffer's refresh | raised for 40 clocks at the start of each horizontal blanking, the figure ares quotes from the official manual; an access then waits. Metal Head waits for it to rise | ares raises it with the Mega Drive's own refresh slots; MAME in the vertical blanking only |
| SDRAM, cartridge and frame buffer times, the palette's effect on an access | a fixed cost | to be measured |
| The ROM-to-VRAM bit (`RV`) | both SH-2 wait | a real one goes on from its SDRAM and cache |
| The time of the start | adds up the cartridge, about a second; shorter than the player's own files on this board by 13 and 16 frames on two games | longer on the real one, not measured on hardware |

## 5. The joined machine

In the repository since 3 December 2026: `retrorecomp/s32x_build.py` has the Mega Drive's modules stage its half for the cartridge, `retrorecomp/s32x_patch.py` edits those
copies by anchors (it stops when one moved), `native/s32x_machine/s32x_md.c` holds what they call.

- **One scheduler, one thread.** The Mega Drive's raster driver leads, with its own rendezvous of the 68000, the Z80 and the video chip. Each access of the 68000, of the Z80's window or of the
  VDP's DMA to the adapter first brings the two SH-2 to that moment; each line ends with them at its end. The blanking edges of the next line are told ahead. The SH-2 clock is 3/7 of the master's.
  **Its cost is an open measure**: a 68000 that polls a port pays one rendezvous with the two SH-2 for each read, and so does each word of a DMA from the frame buffer. No time of its own was taken; on the routes of three games it is not what costs most.
  **Its clock** is the board's own, in 64 bits: the engine's count of master clocks has 32 and turns over after 80 seconds, which froze Virtua Racing Deluxe until 3 December 2026.
  **Its limit**: the order between a SH-2 and the 68000 follows the time of each bus access of the 68000, to three SH-2 clocks (one of the 68000's); inside one instruction of the 68000 its several accesses have
  the times the Mega Drive's bus model gives them, and two accesses closer than that clock have our order, which a real machine may not have.
- **The 68000 waits too**, and those waits are jumped (`native/s32x_machine/s32x_wait68.inc`): about two thirds of its instructions on routes of three games, a program that reads a word of its RAM until
  an interrupt changes it. It must come back to the same branch with the same registers and the same prefetched words, having written nothing and read nothing but main RAM and the cartridge. The machine then sees only its
  clock: the bus cycles and internal clocks of one turn are noted, and each slice of time the Mega Drive's scheduler gives walks that list with the same stops, without the program. The program is put back
  where it stands before an interrupt, before the Z80 writes main RAM, and before the last line of a frame, so that no state holds a sleeping 68000. A loop that polls a port of the adapter is run. The same switch,
  `RR_S32X_PLAIN=1`, runs everything; so do the interpreters and the Precision mode.
- **The 68000's code** is keyed by its place in the cartridge, since it runs at `$000000`, `$880000` and `$900000`; each native step keeps the guard of its words. The interrupt vectors are read on the bus.
- **The SH-2 code** is what the routes of the conversion ran, and what it leads to: the other side of its branches, what follows, the calls whose address is loaded just before (`s32x_sh2.followed`), in the cartridge and in the part of it
  that the boot copies to SDRAM. That part never ran: a run compares the words in place before it is used, whoever found them. On two routes of 12,000 frames that no conversion had seen (13 December 2026, standard level), Doom interpreted
  nothing, where 5.9 and 6.5 % of its master's instructions were before; Virtua Racing Deluxe still 4.5 and 5.8 %: about a third of that is code outside the cartridge and that
  copy, the rest is in them, at places no branch or loaded address of the code seen leads to. The routes of a conversion changed in between too.
- **The picture chip** is the Mega Drive's staged text, the address bits of its window and sprite tables included (the fix for Rolling Thunder 2, checked by `tools/megadrive_raster_selftest.py`). A conversion stops
  when that text is not the one expected.
- **The picture** is mixed line by line at 320 points. A 256-point Mega Drive line keeps 256 of its points spread over 320: the player's shell is to do better.
- **Quick states** hold the Mega Drive's state, the whole board and the four-player adapters; their key names this machine, the cartridge and every file the layout comes from. A state of another build is refused.
- **Multiplayer**: in the standard (synchronised) mode, two to four pads: [below](#multiplayer).
- **Saves**: battery RAM and the serial EEPROM are the Mega Drive's own code and file format, beside the game in `datas/saves`, without F8 or F9.
- **Our own `RTS` at `$C0`** (the adapter's vector ROM, where the start code calls) runs as the native step of an RTS of the cartridge, guarded by the word that is there: nothing of the boot is interpreted.
- **What the player is told**: the window's title says « Interpreter fallback » as soon as the 68000, one of the two SH-2 or the sound Z80 interpreted an instruction;
  the F1 page says it for the sound Z80 only.
- **Player feedback** is off: its rows would be the Mega Drive's, and a record of SH-2 code needs a format of its own. The recorder is not started (`s32x_patch.probe`): F12 is dim on F1,
  and F2 has no row for it.
- **The PWM** holds each sample until the next. Its constant part is filtered out and half its full scale is added to the FM samples, both as in ares; the FM of the two programs may not have the same
  scale. Nothing is measured on a real 32X; the balance against MAME's is below.

`tools/s32x_join_selftest.py` runs it on a cartridge written there, without a ROM: the three programs start by our boot, talk through the ports and draw a picture whose every point is compared with the one
that was computed by hand; the interpreted machine and the native one must give the same frames, sound and memories; a run that is taken back and replayed must be the same too, and a quick state taken while the 68000 reads the four-player
adapter must go on in a fresh process as the run it came from. Its 68000 also runs `TAS` on two communication ports, on the DREQ length and on work RAM, and `NEGX` of zero with X set, each
against a written value: both paths share the instruction's body, so comparing them would not show a mistake there ([CPU_68000.md](CPU_68000.md)); a wait on `TAS` is compared like the rest. `--defects` puts its table of mistakes back and must see each.

**Conversions** (3 December 2026, cartridges read in place, no window, sound not heard). A conversion plays a route without input and one that presses Start and then moves, on the machine that interprets
everything, then on the native one: picture, sound, registers and memories must be the same, frame by frame, for the file a player would receive too. That file then saves a quick state and a fresh process goes on
from it; and 900 frames are played with a rewind of eight frames every half second (the snapshot a match needs): digests, pictures, sound and the whole snapshot must be the same. The runs of one phase go side by side, as many as the PC's cores and memory allow
(`core_budget`, 84 MB at most for a run of Doom); what they show is put together in the order of the routes. Each route of the report has a liveness record (`final_checks[].liveness`:
pictures, their last change, the ones that are not all black; no audible frame is claimed), and `route_warnings` names a route whose picture stops for good before two thirds of it.
All of it passed on these:

| Cartridge | Frames | 68000 interpreted | Master SH-2 interpreted | Slave SH-2 interpreted | Z80 interpreted |
|---|---|---|---|---|---|
| Doom | 1800 + 1800 | 0 of 35.6 M | 0 of 939.3 M | 0 of 881.1 M | 0 of 17.5 M |
| Star Wars Arcade | 1200 + 1200 | 0 of 28.1 M | 0 of 659.1 M | 0 of 626.7 M | 0 of 13.4 M |
| Knuckles' Chaotix | 1200 + 1200 | 2 of 26.0 M | 0 of 523.0 M | 0 of 502.0 M | 0 of 21.0 M |
| Virtua Fighter | 1200 + 1200 | 0 of 26.6 M | 0 of 725.0 M | 0 of 559.8 M | 0 of 11.5 M |
| Virtua Racing Deluxe | 1200 + 1200 | 2 of 27.1 M | 0 of 523.9 M | 0 of 567.8 M | 0 of 15.8 M |
| Metal Head | 1200 + 1200 | 0 of 20.5 M | 1 of 639.6 M | 0 of 488.5 M | 0 of 16.8 M |
| After Burner Complete | 1200 + 1200 | 0 of 23.3 M | 2,452 of 521.8 M | 0 of 718.8 M | 0 of 18.1 M |
| Kolibri | 1200 + 1200 | 0 of 21.1 M | 0 of 328.8 M | 0 of 345.7 M | 0 of 8.5 M |

The one instruction of the 68000 on a route of Knuckles' Chaotix and of Virtua Racing Deluxe was our own boot's `RTS` at `$C0`, native since. After Burner and Metal Head keep a little code that rewrites itself.
The routes are short: 20 to 30 seconds of titles, attract scenes and first menus, some of them little changed by the key presses. A longer play meets code nobody has seen, which the interpreters run and count.
After these eight runs only the level of the PWM was changed (next line); Kolibri was converted once more with it, with the same result.

**The panel of 14 December 2026** (the code of commit `06c90830`, the standard level, read in place, no window). Twenty-five cartridges, all converted; sixteen of them had been the day before too, from `401ea28e`. Each played three routes of 3,600 frames, a minute each: no input; a way through
the menus (Start every two seconds with a button in between, then a direction and a button); and pseudo-random pads made from the exact dump. The checks are those above: native and delivered file equal to the
interpreted machine on every frame, a quick state continued in a fresh process, thirty rewinds. Instructions interpreted, of all those run on the three routes:

| Cartridge | 68000 | Master SH-2 | Slave SH-2 | Z80 |
|---|---|---|---|---|
| After Burner | 0 of 102.4 M | 100,759 of 2,276.5 M | 0 of 3,232.0 M | 0 of 78.2 M |
| Amazing Spider-Man, The - Web of Fire | 0 of 110.9 M | 0 of 1,826.5 M | 0 of 2,711.0 M | 0 of 50.0 M |
| BC Racers | 0 of 110.8 M | 0 of 1,620.3 M | 0 of 2,147.7 M | 0 of 67.0 M |
| Blackthorne | 0 of 92.0 M | 0 of 1,924.0 M | 0 of 3,235.9 M | 0 of 49.1 M |
| Cosmic Carnage | 0 of 116.9 M | 147,604 of 2,277.3 M | 0 of 2,743.8 M | 0 of 71.9 M |
| Darxide | 0 of 131.1 M | 0 of 3,057.8 M | 0 of 3,432.6 M | 0 of 101.7 M |
| Doom | 0 of 105.5 M | 0 of 2,829.9 M | 0 of 2,641.5 M | 0 of 57.4 M |
| Knuckles' Chaotix | 0 of 123.8 M | 0 of 2,250.4 M | 0 of 2,263.9 M | 0 of 90.9 M |
| Kolibri | 0 of 100.3 M | 0 of 1,856.0 M | 0 of 1,470.7 M | 0 of 39.1 M |
| Metal Head | 0 of 93.1 M | 24,304 of 2,688.0 M | 0 of 2,223.0 M | 0 of 74.5 M |
| Mortal Kombat II | 0 of 119.9 M | 0 of 2,322.8 M | 0 of 2,376.6 M | 0 of 81.8 M |
| Motocross Championship | 0 of 122.7 M | 0 of 2,694.9 M | 0 of 449.7 M | 0 of 66.4 M |
| NBA Jam Tournament Edition | 0 of 114.0 M | 7,938 of 1,404.6 M | 12 of 2,054.0 M | 0 of 62.6 M |
| NFL Quarterback Club | 0 of 144.2 M | 0 of 1,926.5 M | 0 of 1,870.3 M | 0 of 64.8 M |
| Pitfall: The Mayan Adventure | 0 of 106.1 M | 0 of 2,289.4 M | 0 of 865.7 M | 0 of 79.6 M |
| Primal Rage | 0 of 123.3 M | 0 of 2,358.4 M | 0 of 2,146.3 M | 0 of 52.4 M |
| Shadow Squadron | 0 of 110.7 M | 0 of 3,151.0 M | 0 of 2,944.8 M | 0 of 73.5 M |
| Space Harrier | 0 of 125.3 M | 0 of 1,856.8 M | 0 of 3,147.3 M | 0 of 59.1 M |
| Star Wars Arcade | 0 of 124.4 M | 0 of 2,791.0 M | 0 of 2,796.6 M | 0 of 59.9 M |
| T-Mek | 0 of 119.2 M | 0 of 2,167.8 M | 0 of 3,122.3 M | 0 of 51.2 M |
| Tempo | 0 of 105.4 M | 0 of 2,302.7 M | 0 of 2,754.1 M | 0 of 71.3 M |
| Virtua Fighter | 0 of 126.6 M | 0 of 3,113.8 M | 0 of 2,488.5 M | 0 of 50.1 M |
| Virtua Racing Deluxe | 0 of 121.4 M | 0 of 2,272.2 M | 0 of 2,554.6 M | 0 of 70.6 M |
| WWF Raw | 0 of 95.5 M | 0 of 2,104.2 M | 0 of 3,474.0 M | 0 of 64.0 M |
| Zaxxon's Motherbase 2000 | 0 of 114.6 M | 0 of 2,420.5 M | 0 of 2,751.8 M | 0 of 69.8 M |

NBA Jam runs its SH-2 code from memory it fills itself; those instructions are still interpreted after the second pass. After Burner, Metal Head and Cosmic Carnage keep a little interpreted code too. The PWM of BC Racers, Cosmic Carnage,
NFL Quarterback Club, Pitfall, Shadow Squadron and Zaxxon's Motherbase 2000 does not move on these routes. The pictures of the two played routes were looked at, at six moments, on the sixteen games of 13 December; not on the other nine
(BC Racers, Blackthorne, Cosmic Carnage, Mortal Kombat II, Pitfall, Space Harrier, Tempo, WWF Raw, Zaxxon's Motherbase 2000), of which is only known that the picture changes until the end of each route or close to it. Of the sixteen, twelve are being played: Doom, Spider-Man, Knuckles' Chaotix, Motocross
Championship, Virtua Racing Deluxe, Darxide, Primal Rage, After Burner, Star Wars Arcade, T-Mek, Shadow Squadron and Metal Head (the last three are left paused for half of the way through the menus). NBA Jam stays
in its attract mode; NFL Quarterback Club (which reads no button for its first 40 seconds) and Kolibri in their menus. Virtua Fighter ignored the pads on 13 December: it detects them a second time just after a six-button read, and our pad kept answering its last
phase. The Mega Drive's pad is an ordinary one again after its fourth pulse since `6c863243`; converted again with it (14 December 2026), the game opens its menu, fights a round and pauses on Start.

- **Found by this panel, and fixed.** Motocross Championship stopped at its logo: our start answered at once, where the machine's first adds up the cartridge, and the game counts on that time. The start now really adds it up.
  NBA Jam Tournament Edition went on differently from a quick state, which left out the four-player adapter it was reading.
- **The routes.** The Mega Drive's short play, used until then, presses Start while a 32X game still shows its logos: on three of nine cartridges its pictures were those of the route without input.
- **Play a conversion never saw**: two pseudo-random routes of 6,000 frames with another seed on each of these games, the highest share of each processor's instructions that was interpreted. Under 0.5 % on every
  processor: ten other games (Virtua Fighter, which ignored the pads then, is not counted). The extended level adds a route of 18,000 frames and a longer one without input: with it, Virtua Racing Deluxe goes from 4.9 to
  0.2 % at most on the same measure. On three games the same measure, on longer routes, was also made with the former routes: Virtua Racing Deluxe goes from 12.6 to 5.8 % at most, Knuckles' Chaotix from 4.6 to under
  0.01 %, Doom hardly changes (from 6.5 to 6.0 %: its short random route missed the code that unseen play needs).

| Cartridge | 68000 | Master SH-2 | Slave SH-2 | Z80 |
|---|---|---|---|---|
| NBA Jam Tournament Edition | 2.5 % | 0.0 % | 11.8 % | 0.0 % |
| Doom | 0.0 % | 7.4 % | 0.0 % | 0.0 % |
| Virtua Racing Deluxe | 3.7 % | 4.9 % | 2.2 % | 0.0 % |
| T-Mek | 0.0 % | 2.3 % | 0.0 % | 0.0 % |
| Star Wars Arcade | 1.8 % | 0.0 % | 0.0 % | 0.0 % |

- **Beside MAME 0.289**, with the player's own start files, no input, one picture in thirty over a minute. Doom: 114 of the 116 pictures that are not black equal one of ours in 99 % of their points or more, and ours
  comes 0 to 79 frames later; that delay grows from 55 to 79 frames in the last scenes: ours runs a little slower there. Knuckles' Chaotix: its first logos are the same; the scenes after them come at other moments,
  and 24 of 114 pictures find their equal within two seconds. The envelope of the sound follows MAME's (correlation 0.94 and 0.94). In MAME the PWM is 2 to 4 dB lower against the FM than here, where the share is the
  one of ares; which is right is not known.
  MAME is another program, not the machine.
- **Saves.** The battery file of Knuckles' Chaotix and the serial memory of NBA Jam Tournament Edition are written beside the game without F8 or F9, and a second start reads them: NBA Jam repairs the bytes that were
  damaged on purpose and keeps the others; Chaotix keeps two copies, and formats its memory only when both are damaged. In NFL Quarterback Club, a season saved from the game's own menu is offered by a second start
  (« 1994 week 1, 49ers ») and is not when the file is absent.
- **Quick states.** On Knuckles' Chaotix and NBA Jam Tournament Edition, a missing state, an empty one, two cut ones, a longer one and nine altered ones are refused, and a missing one creates no file.
- **Linux.** Knuckles' Chaotix, NBA Jam Tournament Edition and Doom, converted again from the same tree on Debian 13 in WSL: the seventeen check files of each (every frame's picture, sound and registers, what the
  SH-2 were seen to run) and the results in the report are those of Windows. No window was opened there.

The eight cartridges of the 33 that were not converted were not refused: the panel was stopped before them, Star Trek Starfleet Academy and WWF WrestleMania while their conversion was under way.

**The player's own BIOS in a running game** (13 December 2026, the three files read in place at power on by a local copy of the program, no input). Knuckles' Chaotix and Motocross Championship start with them and
show the same pictures as with our boot, 16 and 13 frames later: 1,481 of 1,484 and 480 of 480 pictures compared are equal at that shift (73 frames before our start added up the cartridge, on Knuckles' Chaotix and Kolibri). The time is the real start's on our board; its length on hardware is not known.

**Sound, measured.** The sound of every frame, FM, PSG and PWM mixed, and the hash of all PWM samples are the same in the native game and in the reference on each route of the table, and the PWM moves
in each game (27,996 to 655,760 changes of a sample on the routes without input). The mix never clipped on these routes. In Doom, after the first ten seconds, the PWM reaches 12,851 of 32,767 and the FM 3,396.

The conversions compare our native code with our interpreters in one model of the machine. **Nothing is compared with a real 32X.**

### Multiplayer

State of 3 December 2026, commit `54d91a71` (the code; later commits of the branch only touch pages). The machine was then in development.

- **Mode: delay.** Every PC waits for every pad (`netplay_rollback = False`). The machine has an in-process snapshot, which the host's F8 and F9 use for everyone and which rollback would need, but one frame runs
  four processors: between 7 and 11 ms of processor time a frame on three games, on a **loaded PC, an indication only**. The five frames that the smooth mode may run again, and the live one, do not fit in 16.7 ms.
  On the same loaded PC, the parts taken apart (medians): a frame 9.3 ms for Knuckles' Chaotix and 12.4 ms for Virtua Racing Deluxe, a save 0.2 ms, a load 0.1 ms: the frame is the cost, not the snapshot.
  Since then the order by access, the jumped waits and the recorded compiler profile took off about 62 to 68 % of the processor time of a frame on the same three games (13 December 2026, the same routes run in turn on one core of a loaded PC:
  a ratio, no timing). A measure on a quiet PC (a live frame, a save, a load, each apart) waits for its moment; it may change the choice.
- **The rollback check** replays eight frames from a snapshot every half second of a route: the digest, the picture and the sound of each, then the whole snapshot after them, byte for byte. One exception: the stack of a paused processor
  has slots no code reads, where the compiler leaves what a register held. Bytes that differ there only pass when both snapshots, loaded in turn, go on alike for eight frames more.
- **What is the machine's state in a match.** Both SH-2 with their caches, timers, divider, DMA and interrupts, SDRAM, both frame buffers, palette, the ports, the FIFO, the PWM, the board's 64-bit clock and the events it
  has been told of, then the Mega Drive half as its own games keep it. Read in the code of the board and of the SH-2 chain: no floating point, no address or clock of the host, one thread. The Mega Drive half is the Mega Drive's, proved by its own page. A frame may end with the 68000 inside an
  access, or with a SH-2 waiting for one: both are in the snapshot.
- **What two PCs compare** (`rr_s32x_digest`) is made of named fields in one order, not of structures. The modules that advance only when they are looked at (timers, watchdog, bus refresh) are first brought to the CPU's own time,
  in a copy: the moment they were last looked at is no state, and it differed between a run and its replay while everything else was equal.
- **How the snapshot is checked.** Every conversion plays 900 frames and, every half second, eight frames, takes them back and plays them again. Before each load, one byte of 22 parts of the live machine is changed, and the digest must
  come back; a steady program had hidden a snapshot that forgot the caches. Once, a scratch copy of Knuckles' Chaotix also compared all its static memory before the save and after the load, at four points:
  in the 32X's own files it named one forgotten value, the start of the line under way, saved since. What is left there only counts, or is looked at again after a load.
  The heap was not covered, and the Mega Drive half's list was read only for names. The digest, the picture and the sound of each frame and, byte for byte, the snapshot after the eight must be the same.
- **Seats.** Two pads. Four for a cartridge that declares the Team Player: FIFA Soccer '96, Golf Magazine 36 Great Holes, NBA Jam Tournament Edition, NFL Quarterback Club and WWF Raw. No cartridge of the 33 looked at is in the gun list.
- **Settings and identity.** The region and the pad are built into the game. No firmware is compared, because none is used: our boot is in the sources the room compares. The host's battery memory is the match's save; the serial EEPROM
  of NBA Jam Tournament Edition and NFL Quarterback Club goes the same way since 13 December 2026; no match was played with it.

Matches on one PC (hidden copies, `tools/netplay_game_smoke.py --machine s32x`, quick-level exports of that commit by the batch command, 3,000 frames, digest every 60 frames, one controller per player; 0 difference on every seat; the shared controls are the kit's and were not run here):

| Game | Seats | Delay 2, no lag | Delay, 30 ms one way, 10 ms jitter, 2 % loss, save at 600, load at 1500, restart at 2200 | The same with the rollback driver asked for by hand |
|---|---|---|---|---|
| Knuckles' Chaotix | 2 | 50 digests, equal | equal, save, load and restart at the same frames | equal, 132 and 125 corrections a seat |
| Virtua Racing Deluxe | 2 | 50 digests, equal | equal, the same | equal, 129 and 146 corrections |
| WWF Raw | 4 | 50 digests, equal | equal, the same | equal, 330 to 384 corrections |

The game's log of WWF Raw says that it identifies the Team Player and reads players 3 and 4 through it. Knuckles' Chaotix was also played with the host's battery file: equal on both seats, written back to the host's file only.
Doom (one player) passed the rollback run on an earlier build only. Two Chaotix conversions at the same level, in two folders, gave the same 48 compared files.

**Two PCs** (3 December 2026, the multiplayer specialist's tool, a laptop as the host and a desktop PC, both on Windows; both on the same tree, `54d91a71` with the netplay change that makes « automatic » follow the profile; the same exports
by SHA-256; 3,000 frames, save at 600, load at 1500, restart at 2200). Knuckles' Chaotix and Virtua Racing Deluxe with two seats, WWF Raw with four, three of them on one PC: « automatic », which took the standard (synchronised) mode, then the rollback
driver asked for by hand. Seven runs of eight passed: 50 digests equal on every seat and all different, the restart, the save and the load on the same frames, and each game's log says how many ports it read (2 or 4).
In a Chaotix run where only the host had a battery file, the boot digests were equal and only the host's file was written. **The eighth, the first try of Chaotix with rollback, never joined**: « no answer » on the guest's side,
no connection in the host's room log, so no game started. The same sequence run again passed. The cause is not known (the laptop is on Wi-Fi); it says nothing of the 32X.

**Not shown:** Windows against Linux, the Internet, a match played by a person, the cost on a quiet PC, a conversion at another scan level meeting this one (the lobby may refuse two players whose games learned different things: no
mixed-build gate was run, `netplay_portable` is false).

## 6. The five measures

| Measure | Today |
|---|---|
| Native code | on the paths of the table in section 5, the counts are there; elsewhere the interpreters take over and are counted |
| CPU fidelity | the SH-2: the checks of section 3; the native code gives what the interpreters give |
| Hardware fidelity | the directed checks of section 4, and MAME's pictures and sound on two games (section 5); never compared with a real machine |
| Gameplay validation | the owner's play test ([QUALIFICATION.md](QUALIFICATION.md)); no game was played through |
| Physical latency | not measured |

The interpreter is counted per processor: the 68000, the master SH-2, the slave SH-2 and the sound Z80, never added together.

## 7. In the project

The pins (the SH-2 core, the references) are in [UPSTREAMS.md](UPSTREAMS.md#the-pins). The Mega Drive half keeps its engine's terms, PolyForm Noncommercial
([notice](../licenses/segagenesisrecomp.md)); the SH-2 core is MIT ([notice](../licenses/sh2-recomp-core.md)); the adapter is ours ([s32x-machine.md](../licenses/s32x-machine.md)).

| Area | Files |
|---|---|
| Profile | `retrorecomp/systems/sega_32x.py` |
| Cartridge reader | `retrorecomp/s32x.py` |
| SH-2 chain | `retrorecomp/sh2_core.py` (the pinned core), `retrorecomp/sh2_decode.py` (the instruction set as data), `retrorecomp/sh2_chain.py` (the native runs), `native/sh2_chain/` |
| The adapter | `native/s32x_machine/` (the board, and what the Mega Drive half calls), `retrorecomp/s32x_board.py` (the boot) |
| The joined machine | `retrorecomp/s32x_conversion.py` (the loop and the report), `retrorecomp/s32x_build.py` (the project), `retrorecomp/s32x_patch.py` (the edits), `retrorecomp/s32x_sh2.py` (from what the SH-2 were seen to run to their native runs) |
| Tests (no ROM) | `tests/test_s32x_profile.py`, `tests/test_sh2_chain.py`, `tests/test_s32x_board.py`, `tests/test_s32x_join.py`, `tools/sh2_chain_selftest.py`, `tools/s32x_board_selftest.py`, `tools/s32x_join_selftest.py` (with the pinned engine) |
