# Konami 68000 arcade boards

**Supported from 13 December 2026**, on the owner's play test (`konami`, in development from 2 December 2026). All ten board types convert through the shared arcade player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). This page says what the machine converts,
by which route and what was measured; what "supported" covers and what it does not is in [section 9](#9-what-supported-means-here).
Sources and licences: [konami-machine.md](../licenses/konami-machine.md).

## At a glance

| | |
|---|---|
| What you give | a MAME or FBNeo romset ZIP; six games need their EEPROM file too, which recent romsets hold ([below](#1-what-is-converted-and-what-is-not)). No firmware |
| Controls | a joystick and two or three buttons ([CONTROLS.md](CONTROLS.md#konami-68000): cabinets without a Start button, Run and Gun's number of players) |
| Switches, test menu, quick states | F2's DIP switches page, the cabinet's Test (key 0) and Service (key 9), F8, F9 and F2 › Saves: [what the arcade boards of 1.15.0 share](CONTROLS.md#the-arcade-boards-of-1150) |
| What the cabinet keeps | the EEPROM of the six boards that have one; the others keep nothing |
| Players | up to four, in the advanced mode; automatic runs on one PC and between two ([MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Qualification | the `konami` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list); partial: the hardware proof (G11) |
| Sources | the pins of MAME's driver, of the 68000 and Z80 translation and of the sound chips are in [UPSTREAMS.md](UPSTREAMS.md#the-pins) |

## 1. What is converted and what is not

The boards of four MAME drivers, `tmnt.cpp`, `tmnt2.cpp`, `xmen.cpp` and `rungun.cpp`: a 68000 and a sound Z80 around Konami's tile, sprite, priority and sample chips.
Accepted: MAME or FBNeo romset ZIPs, recognised by the CRC of their program ROMs, never by name, then checked file by file against the catalogue's
SHA-1. A merged archive gives the set of its name, or the parent; a split clone needs its parent ZIP in the same folder.

| Board type | Sets | Games | 68000 | Z80 | Sprites | Samples | More |
|---|---|---|---|---|---|---|---|
| `tmnt` | 14 | Teenage Mutant Ninja Turtles | 8 MHz | 3.58 MHz | K051960 | K007232, uPD7759, a title-music ROM | |
| `mia` | 2 | M.I.A. | 8 MHz | 3.58 MHz | K051960 | K007232 | two work RAMs |
| `punkshot` | 5 | Punk Shot | 12 MHz | 3.58 MHz | K051960 | K053260 | K053251 |
| `thndrx2` | 3 | Thunder Cross II | 12 MHz | 3.58 MHz | K051960 | K053260 | K053251, K054000, EEPROM |
| `lgtnfght` | 4 | Lightning Fighters, Trigon | 12 MHz | 3.58 MHz | K053245 | K053260 | K053251, vertical |
| `blswhstl` | 3 | Bells & Whistles, Detana!! Twin Bee | 16 MHz | 3.58 MHz | K053245 | K053260 | K053251, K054000, EEPROM, vertical |
| `ssriders` | 13 | Sunset Riders | 16 MHz | 8 MHz | K053245 | K053260 | K053251, EEPROM, a protection |
| `tmnt2` | 8 | Turtles in Time, Quiz Gakumon no Susume | 16 MHz | 8 MHz | K053245 | K053260 | K053251, EEPROM, K053990 |
| `xmen` | 11 | X-Men, for two and for four players | 16 MHz | 8 MHz | K053246, K053247 | K054539 | K053251, EEPROM, K054321 |
| `rng` | 5 | Run and Gun, Slam Dunk, on one screen | 16 MHz | 8 MHz | K055673 | two K054539 | K053936 with its line RAM, a text layer, EEPROM, K054321, K053252 |

That is 68 of the 87 sets of the four drivers. All but `rng` have K052109 and K051962 tilemaps and a YM2151; Run and Gun has neither: a zooming layer, a text layer and two K054539. The others are identified and refused with their reason:

| Sets | Reason |
|---|---|
| `cuebrick` | a board without a sound processor |
| `prmrsocr`, `prmrsocrj` | a rotating layer and another sound chip |
| `glfgreat` and its two clones | MAME marks them as not working, so there is nothing to check them against |
| `tmntucbl`, `ssridersb`, `ssriders2`, `xmenabl` | bootlegs |
| `xmen6p`, `xmen6pu` | the six-player X-Men: two screens, and more players than the host kit seats |
| `rungund`, `rungunad`, `rungunbd`, `rungunubad`, `slmdunkjd` | Run and Gun or Slam Dunk on two screens: the same ROMs convert as the one-screen set of the same version |
| `rungunuabd`, `rungunuaad` | US versions dumped only for the two-screen cabinet: no one-screen set of theirs |

Not here: the boards of the GX400 family (Nemesis, Salamander...), which have [their own profile](KONAMI_GX400.md), Konami's other 68000 boards (Twin16, Gradius III), which are not planned, and the
games on Konami's own 6809-type processor (Vendetta, The Simpsons, Aliens). The Japanese M.I.A. is a Twin16 game.

`punkshot2a` is in scope with its mark: MAME calls it « Punk Shot (Asia 2 Players, hacked?) », possibly a hack of an original version that was never
dumped (the copyright year is replaced by « SRS »). The catalogue keeps MAME's name for it.

No firmware is needed. The six boards with an EEPROM (`thndrx2`, `blswhstl`, `ssriders`, `tmnt2`, `xmen`, `rng`) start from the contents file of the romset, which recent MAME and FBNeo
romsets carry: it is the player's own file, never supplied. With a blank chip, one set of each of the first five stops at its memory test and shows the EEPROM as bad (seen on the model on
2 December 2026, 2,400 frames, 3,000 for `xmen`). So the conversion of an archive without that file is refused with the file's name, where it was accepted before. On `xmen`, holding the Test
switch at power-on writes the contents and the game then starts, as the cabinet's operator would do; the converter does not do it by itself.

## 2. Route

The CPS-1 method ([CPS1.md](CPS1.md)): a board model in our own C after MAME's BSD-3-Clause drivers and chips, ymfm for the YM2151, Musashi and the pinned
Z80 core as the interpreted reference, the project's 68000 and Z80 translation above them, every interpreted instruction counted per processor. No GPL
part goes into a game. The 68000 and the Z80 run on the modules shared by the arcade machines started in December 2026 (`m68000_boards`, `z80_boards`).

| Item | State |
|---|---|
| Profile, catalogue, identification, report skeleton | done (stage 1) |
| Board model on the reference processors: M.I.A. and Teenage Mutant Ninja Turtles | runs (stage 2), on the shared 68000 and Z80 modules and the shared uPD7759 |
| The six boards of `tmnt2.cpp` with the K053260, the protections of Sunset Riders and Turtles in Time simulated after MAME | run (stage 4), sections 4 and 5 |
| X-Men: the K053246/K053247 sprites, the K054539, the K054321 | runs (stage 5), sections 4 and 5 |
| Run and Gun: the K053936 and its line RAM, the K055673, the text layer, two K054539 and the timer of the first, the K053252 kept as written | runs (stage 6), section 4 |
| Native code and player, on the shared arcade player | all ten board types convert (stages 3 to 6), section 5 |
| Linux, matches on one PC | sections 5.1 and 5.2 |
| A match between two PCs | Turtles in Time, 1,500 frames of random buttons, digests equal, 30 December 2026; nobody has played one |
| A person's play test | the owner played Run and Gun, X-Men and Turtles in Time on 7 December 2026 and reported no fault, then the five games of 13 December 2026: « Konami, les cinq jeux marchent parfaitement » (G14, [QUALIFICATION.md](QUALIFICATION.md)) |

## 3. How the two processors are kept in step

One rule, in integers, the same on every system and whatever the way the run is cut:

* The clock of a 68000 access is the start of its instruction. Before a 68000 access to something the Z80 shares (the sound latch, the line that
  interrupts it), the Z80 runs whole instructions up to the same instant: `floor(clock * f_z80 / f_68000)`.
* The sound chips follow the Z80's clock. A Z80 access to a chip first makes the samples due up to it. How far a catch-up went never shows.
* The picture is drawn at the start of VBLANK, line 240 of 264: first the picture, then the chips take their copies (sprite RAM), then the 68000 is
  interrupted if the game allows it. The tilemap scroll of the next picture is taken at line 16, the end of VBLANK. This is MAME's order.
* The 68000's interrupt entry waits for the E clock, and it sees a line raised at VBLANK only if 3 clocks or more are left of its instruction, as
  MAME's microcoded 68000 does for most instructions (section 4).

A 68000 write acts at the start of its instruction, where MAME's acts a few clocks later, in its bus cycle. This could show for a write that falls within
one instruction of a drawing moment.

## 4. The comparison with MAME

`tools/konami_mame_compare.py` runs the probe and MAME 0.289 with the same inputs and compares the pictures pixel for pixel, and the levels and
spectra of the sound. MAME 0.289 is older than the pinned revision, with no difference in the files of these two boards. The model is written from MAME's
source: agreement says that it was read well, not what the boards do.

| Set | Route, 6,000 frames | Pictures identical (one in ten) | Sound windows | Level, median and worst | Spectrum cosine |
|---|---|---|---|---|---|
| `mia` | attract | 598 of 600 | 65 | 0.04 and -1.6 dB | 0.993 |
| `mia` | play, two players | 598 of 600 | 74 | 0.04 and 1.1 dB | 0.996 |
| `tmnt` | attract | 600 of 600 | 74 | 0.07 and 0.6 dB | 0.992 |
| `tmnt` | play, four players | 550 of 600 | 91 | 0.05 and 0.5 dB | 0.997 |

Measured on 2 December 2026 with the interpreted probe on the shared 68000 and Z80 modules and the shared uPD7759. A sound window is one second that sounds on both sides;
none sounded on one side only.

The six boards of `tmnt2.cpp`, 6,000 frames, one picture in twenty, the probe frozen on 2 December 2026 and run in the night of the 2nd to the 3rd:

| Set | Route | Pictures identical | Sound windows | Level, median and worst | Spectrum cosine |
|---|---|---|---|---|---|
| `punkshot` | attract | 300 of 300 | 77 | -0.04 and +0.23 dB | 0.999 |
| `punkshot` | play | 300 of 300 | 91 | -0.04 and +0.36 dB | 1.000 |
| `thndrx2` | attract | 300 of 300 | 82 | -0.01 and -0.18 dB | 0.999 |
| `thndrx2` | play | 300 of 300 | 83 | -0.01 and -0.24 dB | 1.000 |
| `lgtnfght` | attract | 299 of 300 | 91 | -0.02 and +0.14 dB | 0.999 |
| `lgtnfght` | play | 299 of 300 | 96 | -0.03 and -0.14 dB | 0.999 |
| `blswhstl` | attract | 299 of 300 | 89 | -0.01 and -0.09 dB | 1.000 |
| `blswhstl` | play | 299 of 300 | 95 | -0.01 and -0.36 dB | 1.000 |
| `ssriders` | attract | 300 of 300 | 83 | -0.01 and -0.15 dB | 1.000 |
| `ssriders` | play | 300 of 300 | 97 | -0.03 and -0.12 dB | 0.999 |
| `tmnt2` | attract | 300 of 300 | 85 | -0.05 and -0.07 dB | 1.000 |
| `tmnt2` | play | 300 of 300 | 92 | -0.03 and -0.80 dB | 0.999 |

The different picture of `blswhstl` is MAME's default palette again, at frame 19. The two of `lgtnfght` are one line each: 11 pixels of line 89 at frame 1899 of the attract mode, 36 of line 117 at frame 3119 of
the play route. Shorter runs the same day (attract 1,800 frames, play 3,000) had shown one of that kind on `tmnt2`: eight pixels of one line at frame 509, a row of one tile written while the picture was being
drawn, which falls on the other side of the line (our write is at the start of its instruction). That the two of `lgtnfght` have the same cause is likely, not proven. MAME 0.289's `k053260`, `k054000` and
`eepromser` are older than the pinned ones we follow. Thunder Cross II gives the EEPROM's lines of MAME to MAME.

X-Men, 6,000 frames, one picture in ten, the interpreted probe, 2 December 2026:

| Set | Route | Pictures identical | Sound windows | Level, median and worst | Spectrum cosine |
|---|---|---|---|---|---|
| `xmen` | attract | 586 of 600 | 83 | -0.03 and -1.1 dB | 1.000 |
| `xmen` | play, four players | 586 of 600 | 86 | -0.02 and -0.24 dB | 1.000 |

The 14 different pictures are the same on both routes: one colour on the whole screen, frames 9 to 139, before the game writes the palette. MAME's default colour 1 is red, ours is black.
The K054539 makes 48,000 samples a second and the YM2151 62,500: ours joins the first ones with straight lines in integers where MAME has a resampler of its own, so the sound is compared by
its levels and spectra, never sample for sample.

Run and Gun, 6,000 frames, one picture in ten, the interpreted probe, 6 December 2026 (`rungun`, read in place from the player's archive):

| Set | Route | Pictures identical | Sound windows | Level, median and worst | Spectrum cosine |
|---|---|---|---|---|---|
| `rungun` | attract | 596 of 600 | 67 | 0.01 and 0.85 dB | 1.000 |
| `rungun` | play, two players | 596 of 600 | 81 | 0.02 and 0.41 dB | 0.999 |

The four different pictures are the same on both routes, frames 9 to 89, the memory test before the game writes the palette: MAME shows its default colours, ours is black.
On the play route the players choose their teams and play a match; its first coin comes at frame 1,400, after the memory test and the version screen, which take none.
The left edge of the picture is MAME's as measured (section 6, the K053252). Over both routes the program reads the K053252 never and writes it in its third frame only.

On the play route of `tmnt` a block of the flames shows another step of its
animation from frame 4497 and stays so for the 500 frames of the continue screen; the pictures are identical before and after. The
68000 traces first part at frame 965, in the game's waiting loop: MAME's 68000 samples its interrupt lines earlier in a branch not taken (and in SUBQ to
an address register) than in most instructions, and ours has one sampling point for all, as on the CPS-1. That this moves the flames is likely, not proven.

The frames that differ on M.I.A. are in the memory test of the first second: before the game writes the palette, MAME shows default colours and ours is
black. `screen:pixels()` is not used: after MAME's flip it returns the picture before, under the palette of now.

A measure of the 68000 alone: over the 5.16 million instructions of the first 400 frames of M.I.A., the sequence and every duration equal MAME's, interrupt
entries included.

15 of the 16 sets of the two board types start on the model and show a moving picture; the sixteenth (`tmntua`) was incomplete in the library read.

### 4.1 The sound of the converted games

13 December 2026, branch `spec/konami-exit`: the converted executables themselves against MAME 0.289, 6,000 frames of play with the same controls, every player in play. The earlier figures compared one-second levels and one averaged
spectrum, both sides mixed. Here each side has its own level, the spectrum is cut in 220 bands of pitch and 1,800 moments, and the delay between the two sounds is followed along the route. A cell of that picture counts when it is within 60 dB of the loudest.
Nobody's ear is in these figures.

| Set | Pictures identical, 1 in 60 | Level against MAME, left and right | Cells off by 10 dB or more | Delay along the route | Long route: loudness of the median second, peak |
|---|---|---|---|---|---|
| `tmnt` | 100 of 100 | +0.02 dB (mono) | 1.4 % | -4 to +1 ms, no drift | 2,163, 27,972 |
| `ssriders` | 100 of 100 | -0.02 dB (mono) | 0.2 % | 0 to +1 ms | 3,587, 26,658 |
| `tmnt2` | 100 of 100 | -0.04 dB (mono) | 0.0 % | 0 to +1 ms | 4,436, 32,768 |
| `xmen` | 98 of 100 | -0.02 and -0.02 dB | 0.0 % | +8 ms from end to end | 2,587, 22,683 |
| `rungun` | 99 of 100 | +0.01 and 0.00 dB, its 12 dB taken off | 1.1 % | +7 to +9 ms, no drift | 1,450, 11,818 |

So every note, sample and voice of MAME's sound is in ours at the same moment and the same level, on these routes; the two sides of X-Men and of Run and Gun are the right way round. The pictures that differ are MAME's default colours before the
game writes its own. Turtles in Time reaches the end of the scale in its loudest moments (722 samples in five minutes), as it does in MAME (17 samples on the short route on both sides). What is left of the differences is a few milliseconds of
jitter between a voice and the next: the 68000's write acts at the start of its instruction (section 3).

**Run and Gun's level is ours, not MAME's** (section 6). At the factory the game's own volume is at 15 of 30 (test menu, Sound Options), X-Men's at 24 of 30.

## 5. The conversions

One set of each board type, on 3 December 2026, commit `bb17f9ad`, at the extended scan level: an attract route and a scripted play route of 3,600 frames each, and a long route of 18,000. On the play
routes every player of the cabinet puts a coin in and moves. On the long routes all the coins fall first, then the players start from the last to the first, so that every seat joins the first game
(the attract and play routes are those of the earlier panel of `f9e39755`, whose MAME comparisons stand). Nine of nine converted, none dropped; `tools/release_check.py` passes the report's gates (conversion, native against the reference, fallback, delivered file, states) on the nine.

| Set | 68000 native / interpreted, three routes | Z80 native / interpreted | Native and compressed game against the fresh reference | Quick state in a fresh process | Multiplayer snapshot checks | Last change of the picture on the long route |
|---|---|---|---|---|---|---|
| `tmnt` | 271,491,825 / 0 | 141,397,399 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `mia` | 305,078,542 / 0 | 146,375,751 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `punkshot` | 483,908,117 / 0 | 141,124,279 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `thndrx2` | 470,724,699 / 0 | 133,647,111 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `lgtnfght` | 429,115,568 / 0 | 150,400,817 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `blswhstl` | 554,321,015 / 0 | 167,131,445 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `ssriders` | 572,089,064 / 0 | 329,735,622 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `tmnt2` | 541,881,760 / 0 | 332,159,712 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |
| `xmen` | 584,386,184 / 0 | 306,377,285 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |

The pictures of the nine play routes were looked at: each game is played. On `mia` only the first player is seen playing (the second stays at « PRESS START »). `lgtnfght`, `thndrx2` and `mia` reach the game over before the end of their play route. One
picture in 600 of the nine long
routes was looked at too: each game is played to its end, with the game overs, the continues and the new games that the route asks for every 1,200 frames; none goes far (the first stages). Every seat is seen playing, the second player of `mia` included.
On the first panel the second player of `lgtnfght` pressed Start too late; with the players started from the last one, both play its first game, and it gets past its first stage.
The `xmen` row is from `c80589e7` (4 December 2026), converted again alone: its long route now presses each Start of a new game alone. On the earlier long route the text of
the game's I/O check (« I/O CHECK », « TEST SWITCH ») lay over the play from frame 4,020 to 10,860, the game going on under it. That is the game's own doing: when two players
join in the same frame, its Start handler (0x2f2a) seats the first and queues a command for the second built from a register it has reloaded for the first; with players 1 and 3
that command is the drawer of the I/O check's text. MAME 0.289 does the same with two Starts in one frame, and nothing with the Starts 30 frames apart. With the Starts
apart, no picture of the 300 taken (one in 60) shows the text, the four players play, and they reach the second stage; the earlier script played on the same executable
gives the earlier trace again and the text at the same frames. Its attract and play routes did not move (same traces); only the long routes of the four-player sets
change. Its Linux trace was not taken again: the Linux sentence below is about the earlier long route.
The orange sky that `mia` shows for a moment there is in its attract mode too, where the pictures are MAME's (section 4).

Run and Gun, 6 December 2026, commit `44acde89`, at the extended level, `rungun` read in place from the player's archive, the same three routes; its first coin at frame 1,400 (section 4):

| Set | 68000 native / interpreted, three routes | Z80 native / interpreted | Native and compressed game against the fresh reference | Quick state in a fresh process | Multiplayer snapshot checks | Last change of the picture on the long route |
|---|---|---|---|---|---|---|
| `rungun` | 541,933,442 / 0 | 325,639,455 / 0 | identical | identical, the cut state refused | 36 of 36 | frame 18,000 |

`tools/release_check.py` passes its gates on it. One picture in 600 of the long route was looked at: the players choose their teams and play two quarters, with a replay, then a new match starts.
The only other set among the player's archives, `slmdunkj` (an archive of 2020), has no contents file for its EEPROM and is refused as section 1 says; on the probe, with Test held at power-on, the
game writes it, then shows its attract mode and a match. `runguna`, `rungunb` and `rungunuba` were not at hand.

**What the EEPROM keeps**, 13 December 2026, on `tmnt2`, `ssriders`, `xmen` and `rungun`, hidden windows and scripted keys: the cabinet's Test button opens the game's menu, a setting is changed (the lives, Run and Gun's difficulty) and saved, the game
is closed. The save file appears then and not before; a second start shows the changed setting and leaves the file as it is; a file with one damaged byte is set aside under another name and the game starts with the factory's settings.
`thndrx2` and `blswhstl` have the same chip and were not tried.

Damaged quick states, `xmen`, `tmnt2`, `tmnt` and `mia`: seventeen bad ones and a missing one are refused, the good one is taken, and no file is made.

Sets with the monitor on its side: the seven of Lightning Fighters and Bells & Whistles (ROT90); `lgtnfght` and `blswhstl` were looked at and stand upright. No set is turned over (ROT180 or mirrored) and the 75 entries of the catalogue agree with MAME's.

The sound program of X-Men has 128 KiB behind a bank: the first 32 KiB are translated at every byte, the banks only where a reference run executes code. None did on these routes. The first
coin of its play route comes at frame 1,100 (600 on the others): its self-test takes none before.

The sample check of 13 December 2026, branch `spec/konami-exit`: `tmnt`, `ssriders`, `tmnt2`, `xmen` and `rungun` converted again from an empty library on the code of that day, extended level: the same counts of native
instructions as in the two tables, 0 interpreted, the same gates passed.

The reference is our own board model with every instruction interpreted: this says that the native code does what the model does, on these routes. No person has played,
no match was made between two PCs and no speed was measured. The window of `tmnt` was looked at on SDL's offscreen driver only: the picture
and the DIP page are right, real key events changed the Difficulty, and the value was kept in the preferences. The four-player cabinet has no Start: the pad's Start stands for Button 1, in the window only, from a coin until the player has joined and plays (`rrhk_arcade.c`, checked by `tools/arcade_start_selftest.py`).

### 5.1 Linux

In WSL (Debian 13), 3 December 2026, from `bb17f9ad` as on Windows: the nine sets of the table convert at the extended level with nothing interpreted on their routes. The traces of their delivered executables (processors, memories, picture and
sound of every frame of the three routes: 3,600, 3,600 and 18,000) are equal to those of the Windows ones, 27 of 27, line ends apart: the routes of the table above, the corrected long routes included. The chips' 89 checks and the saves' 23 pass there too.
Run and Gun the same way on 6 December 2026, from `44acde89`, `rungun` read in place from the Windows disk: converted with nothing interpreted, and the traces of its three routes equal to the Windows ones, 3 of 3; again on 13 December, from `spec/konami-exit`, with its new level, 3 of 3. After the cut into families (section 8), the same day: `xmen`, `tmnt` and `ssriders` converted there too, 9 traces of 9 equal to the Windows ones.
No window was opened: the display and the sound device are SDL's dummy drivers.

### 5.2 Matches on one PC

`tools/netplay_game_smoke.py`, one copy of the converted game a seat, one controller per player, the connection simulated, hidden windows. Every digest agreed on every seat.

| Game | Seats | Frames | Connection | Asked during the match |
|---|---|---|---|---|
| `tmnt2` | 4 | 3,000 | none simulated, delay tier | nothing |
| `tmnt2` | 4 | 3,000 | 30 ms, 10 ms of jitter, 2 % lost, rollback of 5 frames at most | a restart, a save, a load |
| `ssriders`, `punkshot`, `tmnt` | 4 | 2,400 | the same | a save, a load |
| `mia` | 2 | 2,400 | the same | a save, a load |
| `rungun` | 4 | 3,000 | 30 ms, 10 ms of jitter, 2 % lost, rollback of 5 frames at most | a save, a load |
| `xmen` | 4 | 2,400 | none simulated, delay tier | nothing |
| `xmen` | 4 | 2,400 | 30 ms, 10 ms of jitter, 2 % lost, rollback of 5 frames at most | a restart, a save, a load |

Until 13 December 2026 a game converted by the window had no multiplayer identity (the profile named a folder nobody writes), so a room would have refused it: found by a conversion through the player's own command, corrected for this machine and the
GX400, with a test. The runs of the table do not go through a room. The profile declares a session of four seats on this evidence. `rungun` is of 13 December 2026, two of its four seats playing as its switch has it. Not tried then: two PCs (section 1 names the later run), the EEPROM of the host carried to guests by a real game (the writer's checks cover its bytes),
and the other sets.

**Through a room**, 13 December 2026: two exports converted apart, the room on 127.0.0.1 with its key, hidden games, scripted pads, 3,000 frames, the rollback tier, 50 digests equal on every seat and the same history.

| Match | Connection | Asked during the match |
|---|---|---|
| `xmen`, 2 seats | the PC's own | a save, a load, a restart |
| `xmen`, 4 seats | 30 ms, 10 ms of jitter | nothing |
| `rungun`, 4 seats (copies of one export) | 30 ms, 10 ms of jitter | nothing |

- **Same identity**: `xmen` converted three times, in separate data folders, at the extended and the standard level and in three languages, has one identity, and even one executable to the byte.
- **What the rooms found**: the host's DIP switches travel as `port:value`, and the launch refused the colon. No board of the shared arcade player that has switches could start a match; `xmen` has none, so it passed. Corrected in the converter (`retrorecomp/netplay/launch.py`): the games are not converted again for it. A test now tries the longest answer of every set of the eight arcade machines.
- `xmen` against `rungun` by hand (the room command compares no identity): refused before the first frame, the two games do not start from the same state.

### 5.3 What a play teaches (F12)

The program ROM is translated whole, so a play can teach code in RAM and places of the sound ROM's banks ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). Shown on 3 December 2026 on `tmnt2`, with the translation cut on purpose since nothing is
left to the interpreter otherwise: the sound program on its first 1 KiB only, and a conversion that played the attract mode only. A scripted play of 3,600 frames ran 1,008,780 instructions of the Z80 interpreted. A window on SDL's
offscreen driver, with keys pressed by a program, recorded 687 places; after the next conversion the same play left 17,020. Its trace is the same before, after, and against the fresh reference. No person played it.

## 6. Known limits of the route

* The protections of Sunset Riders and Turtles in Time are simulated in MAME, not known: a model after MAME's inherits its approximations.
* Punk Shot reads an address MAME answers with a random number. Ours answers with a generator that belongs to the machine's state.
* X-Men's interrupt of level 5, the end of the sprites' copy, comes at line 0 as in MAME: the moment on the board is not known here.
* Bus waits between the 68000 and the video chips are in no model read so far.
* Four-player cabinets have no Start button: a coin, then an attack button.
* Run and Gun's K053252 (CCU) is not modelled: no source of it was used (MAME's is LGPL). The program writes its sixteen registers once, in its third frame, and never reads them (seen on
  6,000 frames of attract mode and of play). What those writes do to MAME's picture was measured on MAME's pictures: its 416 columns start at 72, not at the 88 of the driver's screen, and the
  model shows the same columns. A set that wrote other values would not move our picture.
* Run and Gun plays four times (12 dB) louder than in MAME, on purpose. At MAME's level its loudest sample in five minutes of play is 2,955 of 32,767, 14 dB or more under the other boards: a player would have to turn the
  volume up for this game alone. How loud a cabinet plays is the setting of its amplifier, which no source gives.
* Run and Gun on two screens is refused: the board shows the two monitors' pictures in turn, one field each, and the host kit has one window.

## 7. The five measures

| Measure | Today |
|---|---|
| Native code | no interpreted instruction on the three routes of each of the ten converted sets (section 5), each processor counted apart; not a statement about a whole game |
| CPU fidelity | the native code agrees with the interpreted reference (Musashi, the pinned Z80) on those routes; the shared 68000 passes its independent vectors and the Z80 agrees with them on 51,272 of 51,340 states ([QUALIFICATION.md](QUALIFICATION.md), G10) |
| Hardware fidelity | not measured against a board; section 4 gives the agreement with MAME, which is not a proof about the boards. One difference is chosen: Run and Gun is four times louder than in MAME (section 6) |
| Gameplay validation | the owner's play of Run and Gun, X-Men and Turtles in Time (7 and 13 December 2026), an impression and not a measure |
| Physical latency | not measured |

## 8. In the project

| Part | Files |
|---|---|
| Profile | `retrorecomp/systems/konami.py` |
| Catalogue | `assets/konami-catalogue.json`, built by `tools/build_konami_catalogue.py` from pinned MAME sources; read by `retrorecomp/konami_catalogue.py` |
| Romsets | `retrorecomp/konami_sets.py`, on the arcade reader shared with the Capcom boards (`capcom_sets.py`) |
| Machine on the shared arcade player | `retrorecomp/konami_machine.py`, `native/konami_machine/konami_arcade.c`; what a family declares: `retrorecomp/konami_unit.py` |
| Memory regions and board description | `retrorecomp/konami_board.py`, on the loader of the arcade machines (`arcade_regions.py`) |
| Board model | `native/konami_machine/`: `konami_board.c` (the trunk: the frame, the processors, the mix, the state), one file a family and one a chip, `konami_layers.c` (the layers and the colours two families share), `konami_probe.c` (headless runner) |
| Checks | `tools/konami_chips_selftest.py` (compiler, no ROM), `tools/konami_mame_compare.py` (MAME and ROMs of your own) |
| Tests | `tests/test_konami.py`, `tests/test_konami_board.py`, `tests/test_konami_mame_compare.py`, `tests/test_stamp_growth.py` (the families' stamps) |

**The four families.** A game is built with the trunk and the files of its own board's family, never with another's. Each family is a stamp unit ([UPGRADES.md](UPGRADES.md), « Arcade families »): an edit of its files converts its games again, and
a new family is new files, which move no other game.

| Unit | Boards | Module, model | Its chips |
|---|---|---|---|
| `konami/base` | `mia`, `tmnt` | `konami_base.py`, `konami_board1.c` | K052109, K051960, K007232, uPD7759 |
| `konami/tmnt2` | `punkshot`, `lgtnfght`, `blswhstl`, `ssriders`, `tmnt2`, `thndrx2` | `konami_tmnt2.py`, `konami_board2.c` | K052109, K051960, K053245, K053260, K054000, ER5911 |
| `konami/xmen` | `xmen` | `konami_xmen.py`, `konami_board3.c` | K052109, K053247, K054539, K054321, ER5911 |
| `konami/rungun` | `rng` | `konami_rungun.py`, `konami_board4.c` | K055673, K053936, K054539, K054321, ER5911 |

A new family takes: its module and its model file, the chips no other has, its boards in `retrorecomp/stamp_units.py`, its owners in `retrorecomp/stamp_inputs.py`, and a licence page of its own (`Unit.notices`) if it follows other sources.
The trunk names no family (a test says so). The boards refused today have a unit already, so that their sets are refused with the catalogue's reason.

The cut of 13 December 2026 moved code and changed nothing else: on `tmnt`, `ssriders`, `tmnt2`, `xmen` and `rungun`, the three routes of 3,600, 3,600 and 18,000 frames, every picture and every sound sample is the one of the games built before it, and so are the
counts of instructions. The quick states keep the chips of the board alone, in another order, so their hashes are not the old ones: a witness, the sources of before with the same fields hashed in the new order beside its own, gives the old hashes and, frame by
frame, those of the new code. The five other boards (`mia`, `punkshot`, `lgtnfght`, `blswhstl`, `thndrx2`) convert with the counts of section 5.

## 9. What "supported" means here

A romset of these boards that you own becomes one Windows or Linux program: the whole program of the 68000 and of the Z80 is translated to native code, and every route played by the conversion is compared with a fully interpreted run. It does
not promise more than that. Known limits:

- **68 of the 87 sets** of the four drivers convert; the others are refused with their reason (section 1): bootlegs, the two-screen cabinets, Premier Soccer, Golfing Greats, Cue Brick.
- **The EEPROM's file.** Thunder Cross II, Bells & Whistles, Sunset Riders, Turtles in Time, X-Men and Run and Gun need the starting contents of their EEPROM (a small `.nv` file of the romset). Romsets of 2020 lack it and are refused with its name; recent MAME and FBNeo
  romsets have it. It is never supplied.
- **Code the routes never reached** is interpreted and counted when you play it (F12 records it, and converting again translates it).
- **Run and Gun** is four times louder than in MAME, on purpose (section 6), starts as a game for two (a switch makes it four) and takes no coin in its first 23 seconds.
- **Multiplayer** was tried by scripts only: hidden copies on one PC, and Turtles in Time between two PCs on a home network (30 December 2026). No person has played a match, and none went over the Internet.
- The protections of Sunset Riders and Turtles in Time are simulated after MAME. The pictures and the sound are compared with MAME 0.289, an emulator, not with a board. Full-game coverage and physical latency are not claimed.
