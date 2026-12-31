# Sega System 16 and System 18

**Supported from 13 December 2026**, on the owner's play test (machine ids `sys16` and `sys18`): Sega's arcade boards of 1985 to 1992. Opened on 2 December 2026
as an experimental machine. System 16A, 16B and System 18 sets convert through the shared arcade player. The owner played three sets of each machine
(section 6); nobody else has, and physical latency and hardware fidelity are not established.

Sources and licences: [sega-system16.md](../licenses/sega-system16.md) and [sega-arcade.md](../licenses/sega-arcade.md). The machine is the CPS-1's twin ([CPS1.md](CPS1.md)): a
board model of our own after MAME's BSD-3-Clause drivers, the shared 68000 and Z80 translation, and a counted interpreter for the rest.

## At a glance

| | |
|---|---|
| What you give | a MAME or FBNeo romset ZIP; the key file of an encrypted set is in it. No firmware |
| Controls | a joystick and up to three buttons; Laser Ghost's guns with the mouse or a pad ([section 4](#4-controls)) |
| Switches, test menu, quick states | F2's DIP switches page, the cabinet's Test (key 0) and Service (key 9), F8, F9 and F2 › Saves: [what the arcade boards of 1.15.0 share](CONTROLS.md#the-arcade-boards-of-1150) |
| What the cabinet keeps | the 16 KiB of work RAM, as MAME keeps them; no game was shown to keep its scores there |
| Players | the set's own number, up to four, in the advanced mode; played by the owner between two PCs (Altered Beast, Alien Storm, 30 December 2026; [MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Native code | 0 interpreted instructions of the 68000 and the Z80 on the final routes ([section 3](#3-where-the-work-stands)); the i8751 and the uPD7751 are emulated and counted apart |
| CPU fidelity | the native run equals a fresh interpreted one at every frame; the shared 68000 and Z80 pass their vectors |
| Hardware fidelity | none claimed: compared with MAME 0.289, an emulator, whose own timing of the 16A is « to be verified » |
| Gameplay validation | the owner played three sets of each machine on 13 December 2026, an impression and not a measure |
| Physical latency | not measured |
| Qualification | the `sys16` and `sys18` columns of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list); partial: the hardware proof (G11), and the saves of the System 16 (G7) |
| Sources | the pins of MAME's driver, of the 68000 and Z80 translation and of the sound chips are in [UPSTREAMS.md](UPSTREAMS.md#the-pins) |

## 1. What is converted and what is not

The first version aims at the boards and sets below. « In the scope » means that the catalogue describes the set, not that a game was converted.

| Board | In the scope | Out of it, with the reason the converter gives |
|---|---|---|
| System 16A (`sys16`) | 25 sets: plain, FD1094, FD1089 and dumped-MCU sets with a joystick and buttons | trackballs and other special controls; the 315-5177 sound processor; bootlegs; undumped MCU programs |
| System 16B (`sys16`) | 68 sets, on the ROM boards 171-5358, 5358 small, 5521, 5704 and 5797 | the same, the System 16C, the Korean boards |
| System 18 (`sys18`) | 26 sets, on the ROM boards 171-5873, 5874, 5987 and 837-7525; Laser Ghost with its light guns | 21 bootlegs and decrypted sets, Wally wo Sagase! (trackballs, 3), Pontoon (does not work in the reference, 2) |

**Keys and microcontroller programs.** Many sets use an encrypted 68000 (FD1094 or FD1089) or an encrypted Z80 (MC-8123), and some a
microcontroller (i8751). Their key and program are files of **the player's own romset** (`317-0130.key`, `317-0078.c2`): the converter
reads them from that archive and never supplies or downloads one. A set whose file is missing is refused by name. FBNeo romsets hold the FD1094
files and not those of the FD1089. **A key is used at the conversion only**: the game carries what it decrypts, never the key. **The program of an i8751 or of a uPD7751 goes
in the game**, with the player's other ROMs: the game cannot run without it, as the V25's on the System 32. The key files never appear in a report, not even by name or hash.

**No firmware** is needed. A romset is a MAME or FBNeo ZIP, recognised by the CRC of its program ROMs and checked by SHA-1, never by its name.
A merged ZIP converts the set that carries the ZIP's name: `shinobi.zip` is the System 16A game.

## 2. The boards

| | System 16A | System 16B | System 18 |
|---|---|---|---|
| Main processor | 68000, 10 MHz | 68000, 10 MHz | 68000, 10 MHz |
| Sound processor | Z80, 4 MHz | Z80, 5 MHz | Z80, 8 MHz |
| Sound | YM2151, and a uPD7751 with a DAC on some sets | YM2151 and uPD7759 | two YM3438 and an RF5C68 |
| Memory map | fixed | 315-5195 mapper, programmed by the game | 315-5195 mapper |
| Picture | 320 x 224, two scrolling layers, a text layer, 128 sprites | the same, with zoomed sprites | the same, and the Mega Drive's video chip between the layers |

Figures from MAME's drivers (revision `61a2229`), not measured on hardware. The System 16A's timing and the System 18's video clock are
called unverified or guessed there.

## 3. Where the work stands

| Stage | State |
|---|---|
| 1. Profiles, catalogues, romset reader, registries | done |
| 2. The System 16B board model, compared with MAME | done for its five ROM boards |
| 3. Native 68000 and Z80, a first game | done: games convert through the shared arcade player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)) |
| 4. Encrypted processors | FD1094 and MC-8123 done and compared on real sets. FD1089A and FD1089B too since the evening of 3 December: the decrypted programs of four sets are MAME's, and 6,000 played pictures of each |
| 5. Microcontrollers, the maths chips of the 171-5797 board | done |
| 6. System 16A | done: the board, the uPD7751, the i8751; compared with MAME |
| 7. System 18 | done: the board and its VDP, compared with MAME on the eight games the library holds |
| 8. Linux, matches on one PC | done: three games with the same final checks on both systems (again on 3 December), five games in matches |

The catalogues (`assets/sys16-catalogue.json`, `assets/sys18-catalogue.json`) are written by `tools/build_sys16_catalogue.py` from the
pinned drivers. They hold no ROM data, no key and no MCU program: only names, sizes, hashes, layouts and input descriptions.

### What stage 2 measured (2 December 2026)

`native/sys16b_machine.c` is the board: the 68000 of `m68000_boards`, the Z80 of `z80_boards`, the mapper, the picture, the YM2151 and the uPD7759.
`tools/sys16_probe.py` builds it for one romset and runs it without a window. `tools/sys16_mame_compare.py` compares each picture, pixel by pixel, and the
work RAM at each frame with MAME 0.289, from power-on. **MAME is an emulator: equal means equal to MAME, not to a board.**

| Set | ROM board | Route | Pictures equal | Sound: median correlation |
|---|---|---|---|---|
| Alien Syndrome (`aliensyn`) | 171-5358 small | attract mode, 1,800 frames | 1,800 | 0.994 |
| | | played, 2,400 frames | 2,400 | 0.995 |
| Shinobi (`shinobi5`) | 171-5358 | attract mode, 1,800 frames | 1,800 | 0.988 |
| | | played, 2,400 frames | 2,399 (16 pixels differ in one) | 0.994 |
| Shinobi (`shinobi6`) | 171-5521 | attract mode, 1,800 frames | 1,799 (24 pixels differ in one) | 0.988 |
| Aurail (`aurail`) | 171-5704 | attract mode, 1,800 frames | 1,800 | 0.986 |
| | | played, 2,400 frames | 2,400 | 0.996 |
| Riot City (`riotcity`) | 171-5704 | attract mode, 1,800 frames | 1,800 | 0.997 |
| | | played, 2,400 frames | 2,400 | 0.992 |

« Played » is a credit, a start and less than a minute of scripted moves and shots: no game was finished, and no person has played one.

- **Native code:** on these routes every instruction of both processors ran as a native step: 0 interpreted. Only what a route reaches is measured.
- **Two paths:** on three played routes of 1,500 frames, the native run, the interpreted run and a run through a state saved and loaded at every frame gave
  the same pictures, work RAM, video RAMs, program counter and sound.
- **What still differs from MAME:** on part of the frames (6 to 1,400 of 1,800, by set) a few bytes of the work RAM differ. Those looked at are
  old return addresses on the stack: an interrupt falls some clocks away. The two frames above are probably the same cause, not proven.
- **Sound:** the stage between the chips and the amplifier is the board's circuit as linear filters (component values from MAME's netlist). Its
  operational amplifiers never saturate here. The first second after power-on differs (MAME's circuit settles).
- MAME asks for the file of a logic array (`315-5298.b9`) that the library's romsets do not hold. MAME emulates none, so a blank file stood for it
  in the comparison. The converter does not need it.

### What stage 3 measured (2 December 2026)

Three sets were converted through the shared loop, at the standard scan level, in scratch folders. Each had two routes of 1,800 frames (attract and a scripted play).

| Set | Interpreted 68000 / Z80 instructions | Native trace against the fresh reference | Quick state in a fresh process | Multiplayer snapshot checks |
|---|---|---|---|---|
| `aliensyn`, `aurail`, `riotcity` | 0 / 0 on both routes | identical, and again after the compression | identical | 36 of 36 |

Later sets through the same loop (standard level, two routes of 1,800 frames each, 0 interpreted on both processors, quick states and snapshots good): `altbeast` and
`goldnaxe` (i8751), `eswat` (FD1094, on the 5797), `shinobi` (System 16A) and `bodyslam` (System 16A, i8751). `eswat` is a 28.7 MB executable: its program is translated once for
each of its five images. The others are 6.7 to 10.1 MB.

The windowed loop ran 300 frames of `aliensyn` on SDL's offscreen driver. No person has looked at the window or played, no network match was made, and no Linux build
exists. The cabinet's test and service buttons are keys (0 and 9): on `aliensyn` the first opened the input test and the second moved its sound code, in a scripted run.

The work RAM (16 KiB) is kept between two runs, as in MAME, and written once a minute and when the game closes; whether a real board had a battery was not checked. **It does not mean that a game keeps its scores**, and none is
shown to. A pattern put in the work RAM before a start, then 300 frames of attract mode, left this much of it untouched (our board, native):

| Set | Bytes of 16,384 still holding the pattern |
|---|---|
| `aliensyn` | 0: it clears everything, so it can keep nothing |
| `shinobi5`, `shinobi6` | 366 |
| `aurail` | 926 |
| `riotcity` | 15,825 |

An untouched byte may be one the game never uses.

### What stages 4 to 6 measured (2 December 2026)

Pictures equal to MAME 0.289's, pixel by pixel, from power-on. « Attract » is 1,800 frames without a touch, « played » 2,400 frames with a credit, a start and scripted moves. In every row
**0 instruction of the 68000 and of the Z80 was interpreted**. A set not named here was not run.

| Set | What it has | Route | Pictures equal |
|---|---|---|---|
| `toryumon` | 171-5797 and its maths chips | attract | 1,799 (64 pixels in one) |
| `timescan` | the older tile format | attract | 1,800 |
| `shinobi2` | FD1094 | attract | 1,798 (45 pixels at most) |
| `passshtj` | FD1094, four players | attract | 1,800 |
| `altbeast5` | FD1094 | attract | 1,800 |
| `shinobi3` | MC-8123 | attract | 1,800 |
| `altbeast` | i8751 | attract | 1,799 (59 pixels in one) |
| `goldnaxe` | i8751, 171-5797 | attract | 1,800 |
| `tturfu` | i8751 | attract | 1,800 |
| `fantzone`, `alexkidd` | System 16A | attract and played | 1,800 and 2,400 |
| `shinobi` | System 16A, uPD7751 | attract, played | 1,800, 2,398 (16 pixels at most) |
| `bodyslam` | System 16A, i8751, uPD7751 | played | 2,400 |
| `tetris`, `passsht16a` | System 16A, FD1094 | played | 2,400 |

- **FD1094.** The chip reads each instruction word through a key and a state the program changes as it runs. The conversion closes the set of states from the decrypted images
  (three to seven by set here) and translates every image whole. Whole images were measured before anything finer was tried: for `shinobi2`, six images give 4 times the
  descriptors and 2.4 times the bodies of one, and the translated part builds in 27 s instead of 12 s with four jobs, on a busy PC. Reachable code only would give smaller games. A state the program asks for
  and no image was made for is counted in the report (`unknown_states`), 0 so far.
- **i8751.** An 8051 after MAME, counted apart as an emulated device and never native. On the 16B it leads and the 68000 runs up to each access it makes; on the 16A the two take turns, as the
  68000 also interrupts it. MAME holds the 68000 for 2 ms at each write of its port 1 on the 16B, « probably a hack » in its own words: the same rule is here, under that name.
- **uPD7751.** An 8048 after MAME with its port expander, also an emulated device. The converter's value is taken with each FM sample.
- **Sound of the 16A:** the level is MAME's. Over a second the waves correlate from 0.56 to 0.99: notes start a sample (16 microseconds) apart, as a Z80 port write is dated at the start of its
  instruction here. Moving that date by 8 clocks brought one second from 0.86 to 0.999 and changed others less; the common rule of the Z80 boards was kept. The 16B's filters hide the same thing.
- **The 16A's timing** (60 Hz, 262 lines) is « to be verified » in MAME, and is copied as it is.

### A panel of twenty-five sets (3 December 2026)

Attract mode, 1,800 frames, against MAME 0.289; four of them were measured before and gave the same pictures again. **0 instruction of the 68000 and of the Z80 was interpreted in every set that ran.** No person has played one.

| Result | Sets |
|---|---|
| 1,800 pictures equal (21) | `wb31`, `wb32`, `bullet`, `ddux`, `cotton`, `goldnaxe1`, `goldnaxe2`, `eswat`, `wrestwar2`, `bayroute`, `fpoint`, `mvp`, `sonicbom`, `aliensyn`, `aliensyn7`, `altbeast4`, `quartet2`, `aurail`, `riotcity`, and after the two corrections below `tetris1`, `ryukyua` |
| some pictures differ (3) | `wrestwar` 1,793, `shinobi1` 1,799 (16 pixels at most), `toryumon` 1,799 (64 pixels) |
| refused (1) | `ddux1`: its i8751 program is not in the romset of the library |

- **`tetris1` first had 768 equal pictures**: its sprite ROMs are half a bank, and the board drew nothing from a ROM smaller than a bank. It now draws what is there. No other set of the scope has such ROMs.
- **`ryukyu` was asked for, and the library holds the older `ryukyua`**: the set was rightly not recognised, and `ryukyua` was run in its place.
- In the pictures of `wrestwar` that were looked at, a few pixels of the first line differ. The probable cause is the clocks between the two interrupts, as above; not proven.
- **`cotton`, `bayroute` and `ryukyua` map their work RAM elsewhere** than where the tool reads it in MAME: their work RAM was not compared.
- **Sound** (median correlation): 0.92 to 0.998 for eighteen sets and 0.73 for `quartet2` (System 16A, see above); `wb31`, `wb32`, `mvp` and `sonicbom` made no sound long enough to compare. **`cotton` has 0.17**: its
  music starts about 52 ms after MAME's. The cause was followed on a log of the Z80's ports and of the command line in both (3 December 2026). The sound program starts the YM2151's timers again at each tick;
  in 0.37 s our ticks had gained 0.5 ms on MAME's. The 68000 gives its music command at 0.36657 s in both. MAME's Z80 is then still in the moment where it takes a command, and reads it 60 microseconds later;
  ours has just left it, reads it 10 ms later, and has just missed the tick of 52.2 ms where the music starts. **Why the ticks gain**: a timer started inside a sample counts that sample whole here, so it ends 0
  to 16 microseconds early; MAME counts from the write. Which one the chip does is not known: its prescaler runs all the time, which would also make a first tick short, and ymfm says so of timer B. So this is a
  difference with MAME, not a fault shown. The wrapper belongs to published machines and was left as it is. The delay grows to about 57 ms by the thirteenth second.
  A log of every YM2151 write over 14 s: of MAME's 3,477 writes outside the timers, 3,476 come here with the same values in the same order. The delay stays at 52.0 ms for five seconds, then moves by steps
  (54.5, 55, 56, 57 ms), while our timers' restarts come 0.3 to 0.5 % closer together than MAME's: it does not follow them. That part was left there.

### What stages 7 and 8 measured (2 December 2026)

**The System 18**, attract mode, 1,800 frames, against MAME 0.289. 0 interpreted instruction of the 68000 and of the Z80 in every row.

| Set | What it has | Pictures equal | Sound: median correlation |
|---|---|---|---|
| Shadow Dancer (`shdancer`) | 171-5873, no encryption | 1,799 (13 pixels in one) | 0.995 |
| Alien Storm (`astorm`) | 171-5874, FD1094 | 1,800 | 0.969 |
| Moonwalker (`mwalk`) | 171-5874, FD1094 and i8751 | 1,800 | 0.991 |
| Bloxeed (`bloxeed`) | 171-5874, FD1094 | 1,798 (8 pixels at most) | 0.999 |
| Clutch Hitter (`cltchitr`) | 171-5987, FD1094 | 1,800 | 0.993 |
| D. D. Crew (`ddcrew`) | 171-5987, FD1094 | 1,799 (see below) | 0.964 |
| Desert Breaker (`desertbr`) | 171-5987, FD1094, 2 MB, vertical | 1,800 | 0.997 |
| Hamaway (`hamaway`) | 837-7525 | 1,794 (8 pixels at most) | 0.996 |

- **The VDP is our adaptation of MAME's**, not the Mega Drive's of our own machine. The question was left for this stage: the games write its registers, its memory and DMAs, and a comparison with MAME needs
  MAME's status and counters, which the other file does not have. No PolyForm file is added. MAME calls two of its mixes unseen and its clock « a complete guess »: equal to MAME is no proof of a board.
- **One frame of D. D. Crew** differs whole: MAME's own screen is 256 pixels wide for that frame. The same would happen to any game whose VDP is still in its 32-cell mode.
- Not modelled, as in MAME's picture: the grey levels a control bit asks for, the VDP's shadow and highlight, its interlaced modes (counted), its sound and its interrupts.
- A sprite's shadow over a VDP pixel is black here; MAME reads past its palette there.

**The conversion loop** (standard level): `shdancer` (12.4 MB), `ddcrew` (39.6 MB), `mwalk` (34.6 MB) and `astorm` (54.4 MB), 0 interpreted on their two routes, quick states and multiplayer snapshots good.
The size is the price of whole images: one translation of the program for each state of the FD1094.

**Linux** (Debian 13 under WSL, the real converter): `shinobi`, `altbeast` and `mwalk` ran 1,500 frames with a scripted play on Windows and on Linux. The picture, the work RAM, the video RAMs, the program
counter and the sound are the same bytes at every frame. The three then converted there at the standard level, 0 interpreted. No window was opened: SDL's dummy drivers.

**Matches on one PC** (`tools/netplay_game_smoke.py`: hidden copies, random buttons, 2,000 frames, the digests of every seat equal every 60 frames):

| Game | What |
|---|---|
| Altered Beast (`altbeast`) | delay tier; rollback with 40 ms, jitter and 2 % loss (166 rollbacks, 3 frames at most) |
| Body Slam (System 16A) | rollback with the same link and a restart for everyone |
| Moonwalker | three seats, rollback with the same link |
| Alien Storm | delay tier, the match's state saved at frame 700 and loaded at 1,100 |
| Shadow Dancer | rollback with the same link and a restart for everyone |

No two PCs, no person, no Internet in those runs; the owner played Altered Beast and Alien Storm between two PCs on 30 December 2026.

### Twelve sets at the extended level (3 December 2026)

The real batch, in a process where the two machines are made available, one set at a time, from one tree (`4f8b95d8`), with an empty scratch library: **12 of 12 converted**. Three routes each (attract and play of 3,600 frames, a
pseudo-random play of 18,000): 36 routes, 302,400 frames, **0 interpreted instruction of the 68000 and of the Z80**. Native, delivered file and fresh interpreted reference equal on every frame, a quick state continued in a
fresh process, 36 of 36 multiplayer snapshots, `release_check.check_report` without a problem, nothing learned for a second pass. A second batch on two of them found both « up to date ».

| Machine | Sets (board, protection) |
|---|---|
| System 16 | `shinobi`, `fantzone` (16A), `tetris` (16A, FD1094), `bodyslam` (16A, i8751), `altbeast` (5521, i8751), `aurail` (5704), `eswat` (5797, FD1094), `goldnaxe` (5797, i8751) |
| System 18 | `shdancer` (5873), `astorm` (5874, FD1094), `mwalk` (5874, FD1094 and i8751), `ddcrew` (5987, FD1094) |

- Six pictures of each play route and ten of each long one were looked at: eleven games are played, some as far as a game over, a second credit or a name entry. Nobody has listened and nobody has played.
- **D. D. Crew was the twelfth: its routes never started a game, and its trace was attract's to the last register.** MAME gives player 1's coin to bit 7 of the service port, and the game ignores that bit with the cabinet's own
  setting of « Coin Chute » (Common), in MAME as here. Each slot was tried with both settings: « Common » takes bits 0 and 1; « Individual » gives bit 7 to player 1, bit 1 to player 2, bit 0 to player 3. So a player's coin key did
  nothing. The key now follows the switch (`sys18_board.CHUTES`, also for `mwalk` and `mwalku`, where MAME says it itself and « Individual » credited two players at once). Converted again with the fix, `ddcrew` is played on both
  routes and `mwalk` gives the same numbers as before. `astorm3` and `desertbr` take all their slots; player 3's in `bullet` gives nothing with the cabinet's setting, and was left as MAME has it.
- The loop had said nothing. A route whose trace equals attract's is now named in the report (`route_warnings`) and in the log, for every machine of the arcade player. On the traces of this panel it names `ddcrew` and no other.

**Six more sets for the boards these twelve had not** (the same day, tree `7176ed67`, the same batch and level): **6 of 6 converted**, 18 routes, 151,200 frames, with the same results on every point: 0 interpreted, native, delivered file and
reference equal, the state continued, 36 of 36 snapshots, no problem for `release_check.check_report`, nothing learned, no `route_warnings`.

| Machine | Sets (board, protection, MAME's rotation) |
|---|---|
| System 16 | `sonicbom` (5358, FD1094, ROT270), `cencourt` (5358, MC-8123, ROT270), `bullet` (5358 small, FD1094), `afightera` (16A, ROT270) |
| System 18 | `hamaway` (837-7525, ROT90), `desertbr` (5987, FD1094, ROT270) |

The captures of their play and long routes, turned upright for the look, show the six games played. `sonicbom` is silent in attract, and `afightera` after its first 490 frames. With them every ROM board of the scope has been through the batch. **The FD1089 had not**: no romset at hand held
its key then, so `afighter.zip` gave the unprotected set. Its own part is below.

### Nine sets on Windows and on Linux (3 December 2026)

The real batch at the extended level, from one commit (`ecf69857`), one set at a time, on Windows and in WSL (Debian 13), each system with its own empty scratch library: `shinobi` (16A, uPD7751), `cencourt` (5358, MC-8123),
`bullet` (5358 small, FD1094), `altbeast` (5521, i8751), `aurail` (5704), `eswat` (5797, FD1094); on the System 18 `mwalk` (5874, FD1094 and i8751), `ddcrew` and `lghost` (5987, FD1094). **9 of 9 on both.** 27 routes, 226,800 frames a
system, 0 interpreted instruction of the 68000 and of the Z80. **The 819 values of the final checks are equal, 0 different**: the hashes of the registers, RAM, picture and sound, the counters, the liveness, and the SHA-256 of each trace (a line a frame) and script.
`release_check.check_report` has no problem with the 18 reports; 36 of 36 snapshots each; no `route_warnings`. Eighteen pictures of Laser Ghost's long route were looked at: three guns finish the first mission and go into the
next. No Linux window was opened and no Linux PC with a real display was used. Not in it: the System 18's boards 5873 and 837-7525, the baseball games, and the FD1089; all but the baseball games were run the same evening (the FD1089's part, below).

### The FD1089 on four real sets (3 December 2026, evening)

The maintainer found romsets with keys. Each key has the CRC that MAME's source gives, and MAME says itself which are not plain readings of the chip:

| Set | Board | Chip, key | MAME's note on the key |
|---|---|---|---|
| `alexkidd1` | 16A | FD1089A, 317-0021 | `BAD_DUMP`, no reason given |
| `wb35` | 16A | FD1089A, 317-0086 | `BAD_DUMP`: a software decryption, a hardware dump is still needed |
| `aurail1` | 16B, 171-5704 | FD1089B, 317-0168 | none |
| `aurailj` | 16B, 171-5704 | FD1089A, 317-0167 (the same bytes as 317-0168) | none |

So both chips are covered on the 16B, and only the FD1089A on the 16A: `aliensyn5` and `fantzonee`, its FD1089B, were not found, nor any set of the 171-5358 small.

- **Identification**, on the player's path: a split clone beside its parent, and the merged `wb3.zip` under its own name (`wb3`, the 16B set) and under `wb35.zip` (the FD1089 set). The right titles, and no key in what a report takes from the set.
- **The program against MAME 0.289**, read in its instruction and data spaces while it runs: all the words of both images are equal on the four sets (131,072 words an image on the 16A, 262,144 on the 171-5704).
  **The address matters**: bits 16 to 23 of what the 68000 asks are in the chip's rule, and Aurail maps its second ROMs at 80000, not at their offset. The first version gave that half another instruction image than MAME's (its data and the program's own half were right).
  The conversion now undoes each ROM for its place, and the board looks at the map at each vertical blank: a game that puts a ROM elsewhere is counted (`unknown_states`) and refused. With a wrong place written on purpose, the count is not 0.
  The places of the 171-5358 small are its offsets, an assumption no set at hand can confirm.
- **The program against the decrypted bootlegs** (`wb35d`, `aurail1d`, `aurailjd`), which have one image where the chip has two: each of their words is our instruction or our data at that address, but for 2 of 131,072 on each Aurail (3fff0 and 3fff2, close to the end of the encrypted ROMs) and 18 of
  131,072 on `wb35` (most are a jump to an added routine and that routine). At all 22 the bits that the chip never changes differ too: the bootlegs have other ROM contents there, so the keys are not the cause, the `BAD_DUMP` of `wb35` included. `alexkidd1` has no decrypted set at hand.
- **Pictures**: 6,000 frames with coins, Start and random moves and buttons, the same script for the four: **24,000 of 24,000 equal**, 0 instruction interpreted. The work RAM is equal on 5,867 to 5,973 of the 6,000 frames of three sets, and differs by a few bytes on the others. On `wb35` it differs on all but 67 frames, by a few bytes: on an attract
  run of 1,800 frames these are 12 addresses, ten of them in its last 200 bytes, probably the stack, and `wb31`, the same game with an FD1094, differs in the same way (264 frames equal of 1,800).
  Sound: median correlation 0.99 on the two Aurail; on the 16A 0.95 and 0.88, medians in the range given above for that board, with a lowest second of 0.32 on `wb35`. `wb31`, the same game with an FD1094, gives nearly the same figures (0.904 against 0.901 over 4,000 frames).
- **Conversion**: `aurail1` through the real batch at the standard level (tree `eb6dfdf9`): attract and play of 3,600 frames, 0 interpreted, no problem for `release_check.check_report`, and six pictures of the play route show the game played.
  The key was looked for by its varied 16-byte pieces in 285 files (the game, its report, its build folder, the scratch folders): not found. That search left out the batch's log, and its files over 40 MB were
  read for 40 pieces only; the run below was searched without those limits. The chip's number is in MAME's title of the set, and so in the report.
- **The extended level, on Windows and on Linux** (tree `7fb66c24`): the four sets and, for the System 18, `shdancer` (171-5873) and `hamaway` (837-7525), one set at a time, each system with its own empty
  scratch library. **6 of 6 on both**: 18 routes, 151,200 frames a system, 0 interpreted instruction of the 68000 and of the Z80. **The 534 values of the final checks are equal, 0 different**, 36 of 36
  snapshots each, no `route_warnings`, and `release_check.check_report` has no problem with the 12 reports. Six pictures of each play route were looked at for the five sets not seen before: the games are
  played. The four keys, raw and as hex text, were looked for by every varied 16-byte piece in all the files of the run (2,153 files, 1 GB, the build folders, the reports of both systems and the batch's log):
  not found.
- **Not done**: a person; matches; the FD1089B on a 16A board and the 171-5358 small with an FD1089.

### Laser Ghost's guns (3 December 2026)

Three sets are accepted (`lghost`, `lghostu`, `lghostj`); the two decrypted bootlegs stay out. `lghost` was run and converted; `lghostu` is recognised in the library and was not run; the Japanese files are not at hand.

- **The cabinet**: an MSM6253 converter at `3010` of the I/O space reads the guns' potentiometers, and the bit at `3020` gives its last two channels to player 2 or to player 3. Two buttons a player, no Start: the trigger starts.
  The recoil motors are not carried.
- **With a blank memory the game asks for « GUN ADJUSTMENT »**, in MAME too: pull the trigger, shoot at the two circles (top left, bottom right), then press Button 2 (the special weapon) of **any two players together**. With no gun
  set, that press does nothing. One player with a mouse could not leave (the owner, 13 December 2026), so the converted game **starts adjusted**: when the work RAM holds no setting, at power on or in a loaded save,
  `set_guns` of `native/sys16_board.c` writes what the adjustment itself writes for guns aimed at the two circles (two copies of 12 bytes and the game's check word for them at `de`; at power on the game empties a memory whose check word does not fit). A setting already there is left alone, and
  a save made by an earlier export that stayed on that screen is completed the same way.
- **A calibration on purpose** is the game's own and needs one gun: the test menu (key 0), Service (key 9) moves to GUN ADJUSTMENT, Test runs it; trigger, the two circles, and **the test button alone leaves**.
- **The aim**: MAME corrects players 1 and 3 with lines fitted by hand that it calls « not perfect yet ». They are in the probe only, where they let the game be compared (`native/sys16_probe_guns.h`, equal to MAME's
  functions on all 65,536 places of each gun). The converted game has a table of our own (`native/sys18_guns.h`): 1,195 shots read back from the game's sights in its work RAM, 590 used, a third-degree fit at 9 x 8 places a gun. On those 590 the median error
  is 1.4 to 1.8 units of 255 (MAME's lines: 3 to 5) and the worst 12 (33). Near the top and the bottom the game itself saturates or moves by steps of 8 lines. In the converted game, set by the route, the sights of the three guns were seen on
  the places aimed at in twelve pictures.
- **Against MAME 0.289**, 6,000 frames with the three guns set, three coins and random shots: the work RAM below the stack is equal on every frame, 5,790 pictures are equal, 209 others differ by 24 pixels at most, and frame 6 whole (MAME's
  screen is 256 pixels wide there). 0 interpreted. Sound: median correlation 0.985.
- **The conversion** (standard level, tree `6636bc6d`): attract and play of 3,600 frames, 0 interpreted, native, delivered file and reference equal, the state continued, 36 of 36 snapshots, no problem for `release_check.check_report`.
  The routes of that tree set the guns first; today's board starts set and its routes begin with the coins.
- **The save file of the window** keeps the adjustment: hidden runs of the window's own loop, the adjustment brought in by a quick state, the file written at the close, and a new start that goes to the presentation; without the file the same start stays on the
  adjustment screen.
- **A match:** three seats, 2,000 frames, random aims, equal digests (a match carries two guns: player 3 shoots and does not aim); two seats with rollback and off-picture aims, digests compared every two frames.
- **Not done**: the window with a mouse, a pad or a real gun (the kit gives the third gun to pad 3, [HOST_KIT D37](HOST_KIT.md#d37), checked on a stand-in and not on this game); the extended level; Linux.

### Three baseball games (3 December 2026)

**The catalogue still refuses them** (`mjleague`, `exctleag`, `suprleag`): their boards and controls are written, and the maintainer has to try the bat by hand first. They were converted in a process that lifts the refusal.

| | Major League (16A, vertical) | Excite League, Super League (5358, FD1094) |
|---|---|---|
| Ball | two trackballs, X or Y by a bit of the video control | two trackballs at `3000` of the I/O space; player 1's X is reversed |
| Bat | one place from 0 to 255, at rest in the middle; moved below it, the batter swings. Moved above it, nothing was seen | a lever with three notches after the rest: the game wants all of them one after the other, at any speed from one a frame to one in six; put straight on the last, the batter does not move |
| Besides | four « stance » buttons, the last pressed counts. What each does was not seen | the bat's height (five places, low to high) and the bunt (five places, other angles of the bat) |

- What each switch is was read in the cabinets' own input tests and in pictures of the batter. At rest the bat's height is the middle here, 0 (no contact) in MAME.
- **On a pad**, a proposal: the left stick or the cross rolls the ball; the right stick swings to the right, bunts to the left (Excite and Super League) and gives the height up and down. Excite and Super League: Button 4 swings, Buttons 5 and 6 lower
  and raise the bat, the bunt has no button. Major League: Button 6 swings. The ball turns by 8 counts a frame (MAME's keys: 5 at 75 %). No mouse yet.
- **Against MAME 0.289**, 6,000 frames with balls, bats, bunts, heights and buttons at random: Excite League and Super League, **6,000 pictures equal each**; Major League, 5,867, the 133 others in the memory test at power-on (frames 111 to 356), where MAME shows its default
  palette before the game writes one. 0 interpreted. The scripts of the comparison replace what the program reads at P1 and P2 on the two first: MAME 0.289 does not set those switches from a script as the cabinet would.
- **Conversions** (standard level, tree `69e3c78b`): attract and play of 7,200 frames each, 0 interpreted, native, delivered file and reference equal, the state continued, 36 of 36 snapshots, no problem for `release_check.check_report` on the three.
  Nine pictures of each play route were looked at: pitches, swings, balls in the field, changes of players.
- **Not done**: a person, a match, the extended level, Linux, the mouse.

**The other sets refused for their controls.** « Complete » is for the maintainer's library; how long each would take is an estimate nobody has tested.

| Sets | What is missing | In the library |
|---|---|---|
| Where's Wally (`wwallyj`, `wwallyja`; `wwallyja3p`) | two or three trackballs (uPD4701 counters) | two complete, one absent |
| SDI, Defense (`sdi`, `sdia`, `sdib`, `defense`) | two trackballs, and the FD1089 key | no key |
| Dunk Shot (3 sets) | eight trackball axes of a four-player cabinet, and the FD1089 key | no key |
| Action Fighter, analogue (`afighterb`; `afighterd`, `afightere`, `afighterf`) | a paddle and an accelerator | one complete |
| Heavyweight Champ (`hwchamp`, `hwchampj`; `hwchampa`) | five converter channels: the monitor that turns and two handles that are pushed | two complete |
| Ace Attacker (`aceattac`, `aceattaca`) | a hand device, trackballs, a ten-place dial, read through counters or a multiplexer: the longest of the list | both complete |
| Sukeban Jansi Ryuko (`sjryuko`, `sjryuko1`) | a mahjong panel, and the FD1089 key | no key |
| the sets MAME marks « not working » (`dddoor`, `wfishing`, `wwthomas`, `pontoon`, `pontoona`) | the game itself in the reference | not looked at |

### The shared chips

Modules that know nothing of a machine, so that every board that has the chip uses the same copy.

| Module | Chip | Checked today by |
|---|---|---|
| `native/upd7759/` | NEC uPD7759, with its ROM or fed by the processor | `tools/upd7759_selftest.py`: delays and values worked out by hand, runs cut in slices and through saved states |
| `native/ym_opn/` | YM3438, over the pinned ymfm | `tools/ym_opn_selftest.py`: the same sound as ymfm alone, states that go on identically |
| `native/rf5c68/` | Ricoh RF5C68 | `tools/sega_chips_selftest.py`: values worked out by hand, states that go on identically |
| `native/sega_arcade/sega_io_5296` | Sega 315-5296 | the same tool |

| `native/sega_arcade/fd1094`, `fd1089`, `mc8123` | the encrypted processors, at the conversion only | `tools/sega_protection_selftest.py`, with invented keys: two words never read the same, pinned sums |
| `native/mcs51/`, `native/mcs48/` | Intel 8051 (i8751) and 8048 (uPD7751) | the same tool: small programs written by hand, states that go on identically |

They follow MAME's model and are not compared with real chips. The uPD7759's slave mode has one known limit: a step shorter
than the 21 clocks of its request (a rate under 6) ends with the request.

## 4. Controls

The keys are the arcade player's, those of the CPS-1 ([CONTROLS.md](CONTROLS.md#sega-system-16-and-system-18)). The boards have a joystick, up to three buttons, coins and Start for each player, Laser Ghost a light gun (the mouse or the pad's pointer) and no Start. Two
players play most sets, three or four some of them (D. D. Crew, Michael Jackson's Moonwalker, Alien Storm, Passing Shot, Quartet).

## 5. What only a person can check

Each line needs a person, the window, or hardware. The owner did part of the first two on 12 and 13 December 2026 (Aurail, Wonder Boy III and Golden Axe; Shadow Dancer, Moonwalker and
D. D. Crew); no 16A set, Alien Storm nor Clutch Hitter. The others were not done.

1. Play each kind of game for a few minutes in a real window, with a real pad: a plain 16B set, an FD1094 one, an i8751 one (Golden Axe, where the 2 ms rule matters most), a 16A one.
2. Play the System 18: Shadow Dancer, Alien Storm (its first-person stages use the VDP), Moonwalker with three, Clutch Hitter, and look at what passes in front of what.
3. Listen: the balance of the music and the voices on the 16B (filters from the circuit) and on the 16A (MAME's gains), and clicks over a long time.
4. The vertical games (`wrestwar`, `passsht`, `desertbr`, `hamaway`): the rotated picture on the screen it will be played on.
5. A match over the Internet, and Passing Shot or D. D. Crew with four players.
6. Whether a real board kept its work RAM without power.
7. A real board beside the game, for the speed and the timing MAME calls unverified.

## 6. What "supported" means here

**Proved** (the gates and their evidence are in [QUALIFICATION.md](QUALIFICATION.md)): games of the four ROM boards of the System 18 and of the five of the
System 16B, and System 16A sets, convert from an empty library with 0 interpreted instructions on the 68000 and Z80 on the final routes; the same final checks
on Windows and in WSL (Debian 13) on fifteen sets; comparisons with MAME 0.289, an emulator, not a board. **Owner's play test (13 December 2026)**: Aurail,
Wonder Boy III - Monster Lair and Golden Axe (System 16), Shadow Dancer, Michael Jackson's Moonwalker and D. D. Crew (System 18), resuming in the game included:
« c'est le oui final de la G14 ».

**Known limits:**

- Romsets only, identified by their ROM CRCs. Encrypted sets need the key file of the player's own romset. Sets out of scope (trackball and other special
  controls, bootlegs, undumped microcontrollers, the 315-5177 sound processor, System 16C and the Korean boards) are refused by name (section 1).
- The baseball sets (bat controls) are converted and refused until the owner has tried the bat; Heavyweight Champ is not done.
- Laser Ghost starts with its guns set (above); the light-gun aim has only been judged by the owner's earlier tries.
- The work RAM is kept between runs; no game has been shown to keep its scores in it, and whether a real board kept it is unknown.
- No set at hand holds the FD1089B on a 16A board nor the small 171-5358 ROM board with an FD1089: both are built and not run.
- Some pictures differ from MAME's by 1 to 7 frames on several sets (section 3); sound on the 16A has MAME's level, the 16B's filters are worked out from the circuit.
- No player's record beyond the owner's, no Linux PC with a real display, no received paths (G16: nothing is learned to share).
