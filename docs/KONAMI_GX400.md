# Konami GX400 arcade boards

**Supported from 13 December 2026**, on the owner's play test (`gx400`, in development from 2 December 2026). The ten board types in scope convert through the shared arcade player
([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). This page says what is converted and what was measured; what "supported" covers and what it does not is in [section 8](#8-what-supported-means-here). Sources and licences: [konami-gx400.md](../licenses/konami-gx400.md).

## At a glance

| | |
|---|---|
| What you give | a MAME or FBNeo romset ZIP. No firmware |
| Controls | a joystick and buttons, or a wheel and pedals on the driving games ([CONTROLS.md](CONTROLS.md#konami-gx400)) |
| Switches, test menu, quick states | F2's DIP switches page, the cabinet's Test (key 0) and Service (key 9), F8, F9 and F2 › Saves: [what the arcade boards of 1.15.0 share](CONTROLS.md#the-arcade-boards-of-1150) |
| What the cabinet keeps | nothing: these boards have no battery and no EEPROM. A quick state is the only way to go on later |
| Players | two, one on the driving games, in the advanced mode; played by the owner between two PCs (Salamander, 30 December 2026; [MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Qualification | the `gx400` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list); partial: the hardware proof (G11) |
| Sources | the pins of MAME's driver, of the 68000 and Z80 translation and of the sound chips are in [UPSTREAMS.md](UPSTREAMS.md#the-pins) |

## 1. What is converted and what is not

The boards of MAME's `nemesis.cpp`: the GX400 itself, whose games load their code in RAM, and the boards that came before and after it. All have a 68000, a sound Z80, two
tilemaps that scroll by line and by column, and zoomed sprites whose shapes the game writes in RAM; 256 x 224 at 60.6 Hz. Accepted: MAME or FBNeo romset ZIPs,
recognised by the CRC of their program ROMs, never by name, then checked file by file against the catalogue's SHA-1. No firmware file is needed beside the romset.

| Board type | Sets | Games | 68000 | Z80 | Sound | State |
|---|---|---|---|---|---|---|
| `salamand` | 5 | Salamander, Life Force | 9.216 MHz | 3.58 MHz | YM2151, K007232, VLM5030 | converts |
| `blkpnthr` | 1 | Black Panther | 9.216 MHz | 3.58 MHz | YM2151, K007232 | converts |
| `nemesis` | 2 | Nemesis | 9.216 MHz | 1.79 MHz | two AY-3-8910, K005289, RC filters | converts |
| `gx400`, `gradius` | 3 | TwinBee, Galactic Warriors, Gradius | 9.216 MHz, code in RAM | 1.79 MHz | the same, VLM5030 | convert |
| `konamigt`, `rf2_gx400` | 2 | Konami GT, Red Fighter | 9.216 MHz | 1.79 MHz | the same, VLM5030 on the second | convert; a steering wheel |
| `hcrash` | 2 | Hyper Crash | 6.144 MHz | 3.58 MHz | YM2151, K007232, VLM5030 | converts; a wheel and a pedal |
| `citybomb`, `nyanpani` | 4 | City Bomber, Kitten Kaboodle | 9.216 MHz | 3.58 MHz | YM3812, K007232, K051649 | convert; City Bomber with its joysticks, not its wheel |

That is 19 of the 24 sets of the driver; all 19 are on a board the model has. The five sets of the Bubble System (`bubsys`, `bs_gradius`, `bs_gwarrior`, `bs_rf2`, `bs_twinbee`) are identified and refused:
MAME only simulates the controller of their bubble memory and marks them so.

## 2. Route

The same as the Konami 68000 boards' ([KONAMI.md](KONAMI.md)): our own board model in C after MAME's BSD-3-Clause files, the shared 68000 (`m68000_boards`) and sound Z80
(`z80_boards`) with their native steps, ymfm's YM2151. The K007232 and the walk of the quick state are the Konami boards' own files. The two processors are kept in step by the rule of
KONAMI.md, section 3: the Z80 runs up to the start of the 68000's instruction before any access to something they share.

Four things are particular to these boards:

* The whole picture is drawn at the start of the vertical blank from what the RAMs hold then, as MAME does. Nothing cuts it in the middle.
* The interrupts are levels the picture raises when the game's latch allows them, and the game drops them by writing the latch. Salamander's board and Nemesis' have level 1 at the vertical
  blank, Black Panther's level 2; the GX400 has level 1 at every second vertical blank, level 2 at line 0 and level 4 at line 120, and the Z80's NMI at the vertical blank.
* The older boards' sound is two AY-3-8910, whose counters are the project's own neutral chip (`native/ay38910`, unchanged) and whose output levels, filters and ports follow MAME, and the K005289. Their colours
  go through a resistor network: 32 levels, MAME's numbers.
* The VLM5030 makes 8,135 samples a second and the YM2151 55,930: straight lines join the first ones, in integers. The noise of its unvoiced frames comes from a shift register
  of ours where MAME takes a random number, so a voice is not MAME's sample for sample.
* The watchdog never bites and the lamps and coin locks are not shown.

**Wheels and pedals.** Konami GT and Red Fighter read the wheel (a dial) and two buttons, the accelerator and the brake, in one word. Hyper Crash and City Bomber read a wheel and a pedal through an ADC0804, one at a time.
The catalogue takes the controls of the cabinet that the switches' defaults choose: on Hyper Crash the WEC Le Mans 24 one. **A limit of Hyper Crash:** the two Konami GT cabinets, which the same switches name, have a dial and a button instead, and this machine does not give them: leave « Cabinet » on WEC Le Mans 24, its default. A held direction takes
Hyper Crash's wheel to its end in 16 frames, the rule of the Sega cabinets (MAME's step: 26). City Bomber has joysticks too, and its « Device Type » switch is on Joystick by default: there the player has the joystick and three buttons, and no wheel. With that switch on « Handle » nothing turns the
wheel here. The other three sets' routes are those of the Sega cabinets (`sega_cabinets.py`).
Konami GT's gear lever keeps its place: off at power-on it is the low gear, on the high one (read from the dials on the model, 6 December 2026: about 45 km/h for a thousand turns of the engine against about 30), and the window says « Gear: High » or « Gear: Low » when it moves.

**YM3812 and K051649.** The YM3812 is ymfm's, behind a wrapper of its own (`native/ym_opl`); it makes 49,716 samples a second and straight lines join them. Its two timers run on the chip's clock, not from sample to sample: until 13 December 2026
they did the second, and the music of Kitten Kaboodle, whose program starts its timer again at every beat, was 0.26 % too fast (section 3.1). The K051649 is a neutral module after MAME (`native/k051649`): the MSX's SCC
is a part of its cartridges and stays as it is.

**Code in RAM.** The GX400 copies its game from a ROM at 0x080000 to RAM at 0x010000 and runs it there; its loader runs in the RAM of the shapes (TwinBee), and the sound program in the RAM the two processors
share. A first pass interprets all of it and notes every place. Where the instructions seen in a page of the RAM are found in the ROM at one distance, the page is a copy of that part of the ROM, and the
second pass translates every instruction position of the copy, not only those a route visited. Each such step is guarded by the live words: code that was rewritten is interpreted, and counted.

## 3. The comparison with MAME

Against MAME 0.289 (a local copy, `tools/konami_mame_compare.py`), which is older than the pinned source. 3,600 frames, one picture in ten, the interpreted probe, the night of 3 December 2026, main `f27bca80` (the play route of `rf2`
again at `dd586839`: its coin fell in the self-test before, and the comparison showed the attract mode twice):

| Set | Route | Pictures identical | Last different picture | Sound windows | Level, median and worst | Spectrum cosine |
|---|---|---|---|---|---|---|
| `nemesis` | attract | 356 of 360 | 109 | 42 | +0.16 and +0.5 dB | 0.985 |
| `nemesis` | play, two players | 356 of 360 | 109 | 36 | -0.01 and +0.6 dB | 0.996 |
| `gradius` | attract | 358 of 360 | 39 | 43 | +0.09 and -13.4 dB | 0.986 |
| `gradius` | play, two players | 358 of 360 | 39 | 53 | +0.01 and -13.4 dB | 0.998 |
| `twinbee` | attract | 246 of 360 | 1149 | 33 | +0.06 and -13.4 dB | 0.996 |
| `twinbee` | play, two players | 246 of 360 | 1149 | 55 | +0.09 and -13.4 dB | 0.990 |
| `gwarrior` | attract | 351 of 360 | 99 | 42 | +0.08 and -13.4 dB | 0.986 |
| `gwarrior` | play, two players | 351 of 360 | 99 | 56 | +0.01 and -13.4 dB | 0.996 |
| `salamand` | attract | 356 of 360 | 109 | 28 | -0.00 and -0.3 dB | 0.992 |
| `salamand` | play, two players | 356 of 360 | 109 | 50 | +0.00 and -0.6 dB | 0.998 |
| `blkpnthr` | attract | 360 of 360 | none | 34 | -0.00 and +0.1 dB | 0.997 |
| `blkpnthr` | play, two players | 360 of 360 | none | 50 | -0.00 and +0.2 dB | 0.998 |
| `konamigt` | attract | 358 of 360 | 29 | 9 | +0.03 and -1.1 dB | 0.972 |
| `konamigt` | play, the wheel turned | 358 of 360 | 29 | 50 | +0.02 and +2.9 dB | 0.999 |
| `rf2` | attract | 360 of 360 | none | 19 | +0.03 and -9.0 dB | 0.996 |
| `rf2` | play, the wheel turned | 360 of 360 | none | 52 | -0.00 and -9.0 dB | 0.999 |
| `hcrash` | attract | 360 of 360 | none | 31 | +0.03 and +0.5 dB | 0.996 |
| `hcrash` | play, the wheel and the pedal moved | 113 of 360 | 3599 | 40 | +0.00 and +18.9 dB | 0.993 |
| `citybomb` | attract | 360 of 360 | none | 12 | +0.02 and -0.3 dB | 0.989 |
| `citybomb` | play, the wheel and the pedal moved | 360 of 360 | none | 49 | +0.00 and +0.5 dB | 0.994 |
| `kittenk` | attract | 360 of 360 | none | 32 | +0.01 and -0.1 dB | 0.992 |
| `kittenk` | play, two players | 360 of 360 | none | 50 | -0.00 and +0.9 dB | 0.992 |

**One failure: the play route of `hcrash`.** It is identical to frame 1129. The two 68000 part in frame 1123, at a DIVS of 144 clocks: the interrupt of line 0 rises 95 clocks before its end, and MAME takes it one instruction later than
ours. It is the limit of KONAMI.md, section 4, on one more instruction: MAME samples its lines at a place of its own for each instruction, the shared 68000 of the arcade boards at one distance from the end for all. A driving game does not
come back from one such slip.

On the other routes every different picture is early, and every different pixel of it is a colour the game has not written yet: MAME shows its own default colours there (each channel 0 or 255), ours are black. What the RAM of
a real board shows then is not known.

**The warm-up.** TwinBee, Gradius, Galactic Warriors and Red Fighter open on their own « WARMING UP NOW » screen, with « PRESENTED BY KONAMI » and a counter from 99 to 0, for about 20 seconds (1,270 frames on Gradius),
then their ROM and RAM check. The player sees it, the same as in MAME picture for picture but for the colour of the text on TwinBee, and on Gradius hears the music the board plays meanwhile. No coin counts before the end. It is the game's program that waits: nothing
is hidden, and nothing is skipped.

The worst sound level of the GX400 games is in the first second, where nothing plays yet and each side only settles at its resting level.
One sound window of Konami GT (both routes) and one of the play route of `hcrash` sounds on one side only.
The tool also checks that every input port rests at the same value on both sides. On every set the pictures of the play route leave those of the attract mode at the first coin, or shortly after it.
It is agreement with MAME, whose source this model was written from, not a measure of the boards themselves.

The chips' own checks, on authored data: `tools/gx400_chips_selftest.py` (57 checks of the VLM5030, of the older sound chips, of the K051649, of the picture and of the tempo of the YM3812's timers).

### 3.1 The sound of the converted games

13 December 2026, branch `spec/konami-exit`: the converted executables themselves against MAME 0.289, 6,000 frames of play with the same controls, every player in play. The earlier figures compared one-second levels and one averaged
spectrum, both sides mixed. Here each side has its own level, the spectrum is cut in 220 bands of pitch and 1,800 moments, and the delay between the two sounds is followed along the route. A cell of that picture counts when it is within 60 dB of the loudest.
Nobody's ear is in these figures.

| Set | Pictures identical, 1 in 60 | Level against MAME, left and right | Cells off by 10 dB or more | Delay along the route | Long route: loudness of the median second, peak |
|---|---|---|---|---|---|
| `salamand` | 100 of 100 | +0.02 and +0.02 dB | 1.3 % | -2 to +2 ms, no drift | 1,756, 24,695 |
| `gradius` | 100 of 100 | +0.01 dB (mono) | 2.3 % | -3 to +1 ms | 3,904, 16,992 |
| `twinbee` | 81 of 100 | -0.01 dB (mono) | 2.8 % | -3 to +2 ms | 1,505, 32,767 |
| `kittenk`, before its correction | 100 of 100 | -0.01 dB (mono) | 15.7 % | **63 ms ahead after 24 seconds** | |
| `kittenk`, corrected | 100 of 100 | -0.01 dB (mono) | 0.8 % | -1 to +1 ms | 1,659, 21,051 |

**A fault found this way and corrected:** the music of Kitten Kaboodle was 0.26 % too fast. Levels and averaged spectra do not show it (section 3 had it at 0.992); the pictures were identical. Its program starts a timer of the YM3812 again at every
beat, and our wrapper counted that timer by whole samples, so that each beat lost half a sample on average. City Bomber has the same chip. The check on authored data (`tempo` in `gx400_chip_checks.c`) fails on the old code.
The 19 pictures of `twinbee` that differ are the warm-up's, whose text is white here and MAME's default colour there. Above 13 kHz ours is 2 to 5 dB louder: straight lines between the samples of the older chips, where MAME filters them.

## 4. The conversions

Scan level Extended, Windows x64, 3 December 2026, commit `bb17f9ad` for the eight stick games and main `f27bca80` for the three with a wheel (`konamigt`, `rf2`, `hcrash`), whose routes did not change since: an attract route and a scripted play
route of 3,600 frames each, and a long route of 18,000. On the long routes of the stick games all the coins fall first, then the players start from the last to the first, so that both seats join the first game
(the attract and play routes are those of the earlier panel of `f9e39755`, whose MAME comparisons stand). One set of each board type and more, eleven of eleven converted, none dropped.
The reference is our own board model with every instruction interpreted. `tools/release_check.py` passes the report's gates (conversion, native against the reference, fallback, delivered file, states) on the eleven.

| Set | 68000 native / interpreted, three routes | Z80 native / interpreted | Native and compressed game against the fresh reference | Quick state in a fresh process | Multiplayer snapshot checks | Last change of the picture on the long route |
|---|---|---|---|---|---|---|
| `nemesis` | 313,224,379 / 0 | 76,659,666 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `gradius` | 301,686,269 / 0 | 78,100,302 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 17,873 |
| `twinbee` | 316,898,854 / 0 | 76,767,622 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `gwarrior` | 328,445,941 / 0 | 71,151,450 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `salamand` | 310,279,972 / 0 | 136,081,853 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `blkpnthr` | 362,653,105 / 0 | 145,227,870 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `konamigt` | 333,098,959 / 0 | 68,700,334 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 17,998 |
| `rf2` | 326,790,053 / 0 | 71,092,766 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 17,996 |
| `hcrash` | 206,342,592 / 0 | 137,780,216 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `citybomb` | 320,287,107 / 0 | 145,224,193 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `kittenk` | 329,810,522 / 0 | 146,128,598 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |

Looked at: the pictures of the eleven play routes, and one picture in 600 of the eleven long routes: every one is played to its end, with the game overs, the continues and the new games that the route asks for every 1,200 frames. None goes far: the first
stage or two of each game, and the cars of `konamigt` and `rf2` drive slowly. The second player is seen on the eight stick games: with the players started from the last one, `nemesis`, `twinbee`, `blkpnthr`, `salamand`, `kittenk` and `gwarrior`
show both playing, the second player's score of `gradius` rises in each game (the players take turns), and on `citybomb` the second player drives its own turn to « PLAYER TWO GAME OVER » (its score stays at 0, as the first player's does).
On the panel before (`f9e39755`) the long routes of `nemesis`, `gradius`, `twinbee` and `blkpnthr` began games for one, and City Bomber's second seat was not seen. The first panel (`f27bca80`) had two faults of the scripted routes, corrected since: the
long routes of `twinbee` and `kittenk` sat on the title after the game over, and City Bomber
was driven by a wheel its switches do not choose, so its car stood still.

The sample check of 13 December 2026, branch `spec/konami-exit`: `salamand`, `gradius`, `twinbee` and `kittenk` converted again from an empty library on the code of that day, extended level: the same counts of native instructions
as in the table, 0 interpreted, the same gates passed (`kittenk` again after the correction of its timers, with its own counts: section 3.1).

Damaged quick states, `salamand`, `twinbee`, `hcrash`, `citybomb`, `kittenk` and `konamigt`: seventeen bad ones (cut, lengthened, flipped bits, zeros, another game's) and a missing one are refused, the good one is taken, and no file is made.

Sets with the monitor on its side: `twinbee` (ROT90), `citybomb` and `citybombj` (ROT270); `twinbee` and `citybomb` were looked at in the window and stand upright. No set of the driver is turned over (ROT180 or mirrored) and the 24 entries of the catalogue agree with MAME's.

### 4.1 Linux

In WSL (Debian 13), 3 December 2026: the eleven sets of the table convert at the extended level with nothing interpreted on their routes, and the traces of the three routes of each one (registers, memories, picture
and sound of every frame: 3,600, 3,600 and 18,000) are equal to those of Windows, line ends apart. The eight stick games ran from `bb17f9ad` as on Windows, 24 of 24, the corrected long routes and City Bomber's controls included; the three with a wheel
ran from main `f27bca80`, 9 of 9, whose routes are those of the table.
`kittenk` again on 13 December, from `spec/konami-exit`, with the corrected timers of its YM3812: 3 of 3.
The chips' 57 checks and the 23 of the save files pass there too. No real Linux window was opened and the WSL has no display of its own.

### 4.2 Matches on one PC

`tools/netplay_game_smoke.py`, two copies of the Windows game on this PC, the play route, 2,400 frames, a digest every 60 frames, equal on both seats in each run:

| Set | Link simulated | Asked of the host | Result |
|---|---|---|---|
| `salamand` | none, delay tier | nothing | pass |
| `salamand` | 30 ms, 10 ms of jitter, 2 % lost, rollback of 5 frames at most | a restart, a save, a load | pass |
| `twinbee` | the same | a save, a load | pass |

`gradius`, 13 December 2026, 3,000 frames, the same link, a save and a load: pass.

Not tried then: two PCs, two people, the other sets. The owner played Salamander between two PCs on 30 December 2026.

### 4.3 What a play teaches (F12)

The board gives the recorder its places in RAM, in the second ROM and in the Z80's RAM ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). Shown on 3 December 2026 on `twinbee`, whose game runs in RAM, with the translation cut on purpose since
nothing is left to the interpreter otherwise: the rule of the copied pages was off and the conversion played the attract mode only. A scripted play of 3,600 frames then ran 278,794 instructions of the 68000 and 854,334 of the Z80
interpreted. One game was played in a window on SDL's offscreen driver, with keys pressed by a program, and closed normally: 1,538 places. The next conversion took them in, and the same play left 23,117 and 33,042. Its trace is the
same before, after, and against the fresh reference. No person played it.

On 13 December 2026 the owner played `gradius` for a while, the record of F12 on as it is by default: it named five places of one small routine of the sound program in RAM that no route had reached. The next conversion took them in (the routes'
pictures, sound and counts unchanged). `salamand` left no record: nothing of it was interpreted in his play.

## 5. Known limits

* Hyper Crash is for the WEC Le Mans 24 cabinet, the default of its switch: the two Konami GT cabinets of the same switch have a dial and a button that this machine does not give. Its play route also parts from MAME after 18 seconds (section 3).
* City Bomber is for the joystick cabinet, the default of its switch: nothing turns the wheel of the other one.
* The memories of a board are 0 at power-on and the picture's palette black; MAME's are 0 and its palette a default one.
* MAME samples the interrupts earlier in a branch not taken, in SUBQ to an address register and in DIVS: the limit of KONAMI.md, section 4, applies.
* The bus waits between the 68000 and the video RAMs are not modelled, as in MAME.
* « Flip screen » and the cocktail cabinet follow MAME's drawing; no game was played so.

## 6. The five measures

* **Native code:** the figures of section 4, on the routes played. The interpreter fallback is counted per processor in each report.
* **CPU fidelity:** native steps against our own interpreted reference, equal frame by frame on those routes. No independent oracle for the whole board.
* **Hardware fidelity:** not validated. Agreement with MAME on eleven sets within the limits of section 3 (the play route of `hcrash` parts from it), no comparison with a board.
* **Gameplay validation:** the owner played Salamander on 7 December 2026 and Gradius on 13 December 2026, and reported no fault: an impression, not a measure, and two games.
* **Physical latency:** not measured.

## 7. In the project

`retrorecomp/systems/konami_gx400.py` (profile), `retrorecomp/gx400.py` (romsets), `gx400_catalogue.py` with `assets/gx400-catalogue.json` (made by
`tools/build_gx400_catalogue.py`), `gx400_board.py` (the arcade machine), `konami_routes.py` (the scripted routes, shared with the Konami 68000 boards), `native/gx400_machine/`. Tests: `tests/test_gx400.py`.
Comparison: `tools/konami_mame_compare.py`, with `native/konami_machine/konami_probe.c` built with `GX400`.

## 8. What "supported" means here

A romset of these boards that you own becomes one Windows or Linux program: the 68000 and the Z80 are translated to native code, the code a GX400 game loads in RAM is learned by the conversion itself (a first pass runs it, a second one translates it), and every
route played is compared with a fully interpreted run. It does not promise more than that. Known limits:

- **19 of the 24 sets** convert; the five games of the Bubble System are refused, since MAME only simulates the controller of their memory.
- **The warm-up.** TwinBee, Gradius, Galactic Warriors and Red Fighter count down for about 20 seconds on their own « WARMING UP NOW » screen before they take a coin, as the board did (section 3).
- **Hyper Crash and City Bomber** are for one cabinet each, the default of their switch: WEC Le Mans 24 for the first (the two Konami GT cabinets of the switch have a dial and a button that this machine does not give), the joystick for the second.
- **Code the routes never reached** is interpreted and counted when you play it (F12 records it, and converting again translates it).
- **Controls**: keyboard and pad, a steering wheel for the driving games; nobody has tried a real wheel.
- **Multiplayer** was played by the owner between two PCs on a home network (Salamander, 30 December 2026), never over the Internet. Through a room on 127.0.0.1, 13 December 2026: `gradius`, two exports converted apart, 3,000 frames, a save, a load and a restart, 50 digests equal.
- **Two players convert the four games that load their code in RAM (`twinbee`, `gwarrior`, `gradius`, `rf2`) at the same scan level.** `gradius` has one identity when converted twice at the extended level, another at the standard one, which translates less of that code: the window's room then says « learned paths » and refuses.
  The two exports do play the same match, the digests equal, when the room is opened by hand. The fifteen others translate their program ROM alone, so one identity is expected of them; that was not tried.
- The pictures and the sound are compared with MAME 0.289, an emulator, not with a board. Full-game coverage and physical latency are not claimed.
