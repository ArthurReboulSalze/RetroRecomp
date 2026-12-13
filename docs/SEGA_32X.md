# Sega 32X

**Status: in development (experimental, developer only).** A developer can convert a cartridge (section 5);
the machine is offered in no installation. This page says what is in the repository, what is planned and what is left out. Nobody has played a converted game, and none is claimed to work.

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

- **The Mega Drive half** is the Mega Drive's own adapted runtime: its files are staged by its own modules and the copies of this one game are edited (section 5). No file of the Mega Drive changes.
- **The SH-2** are translated ahead of time to guarded native runs, with a counted interpreter fallback (section 3).
- **The 32X half** (registers, video chip, PWM, the order between the processors) is written here, after permissively licensed references (section 4).
- **The boot ROMs** of the adapter: a replacement written for this project, driven by the module header, is the default, so that no file is asked of the player. The player's own three files
  may be used later, checked by their hash; none is shipped or downloaded.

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
  ahead waits for the other. `TAS.B`, the lock the two share, keeps the bus from its read to its write: nothing of the other comes between. The result does not depend on how often the 68000 stops to run them (checked, with a word of SDRAM that both take without asking).
  **Until 13 December 2026** the two took turns of 16 clocks, and SDRAM was ordered to that only; `RETRO_RECOMP_S32X_TURNS=16` builds a game that way again, until the release.
  **Not modelled**: the bus the two share. An access costs its clocks whether or not the other is on the bus at that moment, and the order of two accesses at one clock is ours. Looser than the rest: the fetch
  of code from SDRAM is not ordered, and what one SH-2 does to the other's request lines is seen by it at its next such access, or at the end of the slice.
- **Waits are jumped.** The two SH-2 spend most of their time waiting: 41 to 91 % of the instructions of one SH-2 on the routes of three games. A loop that only counts a register down is done at once, as far as the next event; a program
  that came back to the same place with the same registers, wrote nothing and read at most one shared word goes to the next event, or stops until the other SH-2 is about to write that word. The clocks, the counts and what is read are those of the loop run
  turn by turn: the interpreters run every turn, and every conversion compares the two. `RR_S32X_PLAIN=1` runs every turn with the native code too.
- **The boot** is two small SH-2 programs and a 68000 vector table, real code that our SH-2 run. The master sets the bus registers, clears SDRAM, copies the program the module header names, writes
  the cartridge's sum and `M_OK` to the communication ports, turns the cache on and starts; the slave answers `S_OK`.
  The two programs never share an address, so that each has its own native code.
- **The boot beside the player's own files.** On 2 December 2026 the three known files (CRC `5c12eae8`, `dd9c46b8`, `bfda1fe5`) were run on this board, read from outside the project, and only their effects
  were looked at: on the 33 cartridges tried, the two boots leave the same stacks, status, GBR, vector base,
  R14, bus and on-chip registers, communication ports, frame buffers and SDRAM when the master enters the cartridge's program (one more access counted on one cartridge, whose header names a source outside the cartridge).
  Two things we had wrong came from it: the stacks are fixed, not those of the vector tables, and a reset of the 68000 goes to the cartridge's table too. The sum is the one of the cartridge (from `$200` to the end in its header, nothing when the header's word is 0), not the header's word. Not compared: the refresh timer's own register, whose flag depends on the time. Not the same: the other general registers
  and PR, what the cache holds, the security check (the real master answers `SQER` and stops when the cartridge's start code is not the expected one; ours does not look), the 68000 code at `$C0`
  (ours is a plain return), and the time: the real start takes 4 to 38 million states with our placeholder waits, ours under 3 million. Both ran on our board with no 68000 program: this
  says that the two boots agree here, not that a real machine does the same.
- **The picture** gives each line in the three modes (packed, direct, run-length) and mixes it with a Mega Drive line, by the through bit, the priority bit and the backdrop.
- **The PWM** keeps one pair of samples a period, for the player to resample.

`tools/s32x_board_selftest.py` checks it on a cartridge written there; `--defects` puts ten mistakes back on a copy and must see each. The answers are those of the references: **they do not prove a real 32X.**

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
| The time of the start | a few hundred thousand states to 3 million | longer on the real one, not measured on hardware |

## 5. The joined machine

In the repository since 3 December 2026, offered nowhere: `retrorecomp/s32x_build.py` has the Mega Drive's modules stage its half for the cartridge, `retrorecomp/s32x_patch.py` edits those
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
- **Quick states** hold the Mega Drive's state and the whole board; their key names this machine, the cartridge and every file the layout comes from. A state of another build is refused.
- **Multiplayer**: in the delay mode, two to four pads: [below](#multiplayer).
- **Saves**: battery RAM is the Mega Drive's. The serial EEPROM of NBA Jam Tournament Edition and NFL Quarterback Club is not known: the conversion says so, quick states work.
- **Our own `RTS` at `$C0`** (the adapter's vector ROM, where the start code calls) runs as the native step of an RTS of the cartridge, guarded by the word that is there: nothing of the boot is interpreted.
- **What the player is told**: the window's title and the F1 page say « interpreter fallback » as soon as the 68000 or one of the two SH-2 interpreted an instruction.
- **Player feedback** is off: its rows would be the Mega Drive's.
- **The PWM** holds each sample until the next. Its constant part is filtered out and half its full scale is added to the FM samples, both as in ares; the FM of the two programs may not have the same
  scale. Nothing is measured on a real 32X and no one has listened to it.

`tools/s32x_join_selftest.py` runs it on a cartridge written there, without a ROM: the three programs start by our boot, talk through the ports and draw a picture whose every point is compared with the one
that was computed by hand; the interpreted machine and the native one must give the same frames, sound and memories; a run that is taken back and replayed must be the same too. `--defects` puts eight mistakes back and must see each.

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

Seven more ran for 900 to 2,000 frames on the interpreted machine alone, without a fault, and show their logos, introductions or first scenes: WWF Raw, Pitfall, Mortal Kombat II, Tempo, Space Harrier,
Cosmic Carnage and Blackthorne. They were not converted. The other cartridges were not tried.

**The player's own BIOS in a running game** (3 December 2026, the three files read in place at power on by a local copy of the program, interpreted, no input). Knuckles' Chaotix and Kolibri start with them and
show the same pictures as with our boot, 73 frames later: 1,424 and 1,425 of 1,427 frames compared are equal at that shift. The time is the real start's on our board; its length on hardware is not known.

**Sound, measured and not heard.** The sound of every frame, FM, PSG and PWM mixed, and the hash of all PWM samples are the same in the native game and in the reference on each route of the table, and the PWM moves
in each game (27,996 to 655,760 changes of a sample on the routes without input). The mix never clipped on these routes. In Doom, after the first ten seconds, the PWM reaches 12,851 of 32,767 and the FM 3,396.

This compares our native code with our interpreters in one model of the machine. **It is no comparison with a real 32X nor with another implementation.**

### Multiplayer

State of 3 December 2026, commit `54d91a71` (the code; later commits of the branch only touch pages). The machine is in development and offered in no installation.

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
  of NBA Jam Tournament Edition and NFL Quarterback Club has none to carry.

Matches on one PC (hidden copies, `tools/netplay_game_smoke.py --machine s32x`, quick-level exports of that commit by the batch command, 3,000 frames, digest every 60 frames, one controller per player; 0 difference on every seat; the shared controls are the kit's and were not run here):

| Game | Seats | Delay 2, no lag | Delay, 30 ms one way, 10 ms jitter, 2 % loss, save at 600, load at 1500, restart at 2200 | The same with the rollback driver asked for by hand |
|---|---|---|---|---|
| Knuckles' Chaotix | 2 | 50 digests, equal | equal, save, load and restart at the same frames | equal, 132 and 125 corrections a seat |
| Virtua Racing Deluxe | 2 | 50 digests, equal | equal, the same | equal, 129 and 146 corrections |
| WWF Raw | 4 | 50 digests, equal | equal, the same | equal, 330 to 384 corrections |

The game's log of WWF Raw says that it identifies the Team Player and reads players 3 and 4 through it. Knuckles' Chaotix was also played with the host's battery file: equal on both seats, written back to the host's file only.
Doom (one player) passed the rollback run on an earlier build only. Two Chaotix conversions at the same level, in two folders, gave the same 48 compared files.

**Two PCs** (3 December 2026, the multiplayer specialist's tool, a laptop as the host and a desktop PC, both on Windows; both on the same tree, `54d91a71` with the netplay change that makes « automatic » follow the profile; the same exports
by SHA-256; 3,000 frames, save at 600, load at 1500, restart at 2200). Knuckles' Chaotix and Virtua Racing Deluxe with two seats, WWF Raw with four, three of them on one PC: « automatic », which took the delay mode, then the rollback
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
| Hardware fidelity | the directed checks of section 4; not compared with another implementation in a game, nor with a real machine |
| Gameplay validation | none: nobody has played |
| Physical latency | not measured |

The interpreter is counted per processor: the 68000, the master SH-2, the slave SH-2 and the sound Z80, never added together.

## 7. In the project

| Area | Files |
|---|---|
| Profile | `retrorecomp/systems/sega_32x.py` |
| Cartridge reader | `retrorecomp/s32x.py` |
| SH-2 chain | `retrorecomp/sh2_core.py` (the pinned core), `retrorecomp/sh2_decode.py` (the instruction set as data), `retrorecomp/sh2_chain.py` (the native runs), `native/sh2_chain/` |
| The adapter | `native/s32x_machine/` (the board, and what the Mega Drive half calls), `retrorecomp/s32x_board.py` (the boot) |
| The joined machine | `retrorecomp/s32x_conversion.py` (the loop and the report), `retrorecomp/s32x_build.py` (the project), `retrorecomp/s32x_patch.py` (the edits), `retrorecomp/s32x_sh2.py` (from what the SH-2 were seen to run to their native runs) |
| Tests (no ROM) | `tests/test_s32x_profile.py`, `tests/test_sh2_chain.py`, `tests/test_s32x_board.py`, `tests/test_s32x_join.py`, `tools/sh2_chain_selftest.py`, `tools/s32x_board_selftest.py`, `tools/s32x_join_selftest.py` (with the pinned engine) |
