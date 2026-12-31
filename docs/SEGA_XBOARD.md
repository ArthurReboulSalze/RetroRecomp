# Sega X Board

**Supported from 13 December 2026** (machine id `xboard`; in development from 2 December): the arcade board of After Burner II, Thunder Blade, Super Monaco GP,
Line of Fire and others (1987 to 1991). Arthur played After Burner II and Super Monaco GP on 12 and 13 December 2026 and gave the yes. What "supported" covers and
what it does not is in [section 6](#6-what-supported-means-here). Hardware fidelity, full-game coverage and physical latency are not claimed; what was measured is
below, and equal to MAME means equal to an emulator.

Sources and licences: [sega-xboard.md](../licenses/sega-xboard.md). The machine is a board model of our own after MAME's BSD-3-Clause files,
the shared 68000 translation for both 68000, and a counted interpreter for the rest.

## At a glance

| | |
|---|---|
| What you give | a MAME or FBNeo romset ZIP; the key file of an encrypted set is in it. No firmware |
| Controls | flight stick and throttle, wheel and pedals, or guns, on a pad ([section 4](#4-controls)) |
| Switches, test menu, quick states | F2's DIP switches page, the cabinet's Test (key 0) and Service (key 9), F8, F9 and F2 › Saves: [what the arcade boards of 1.15.0 share](CONTROLS.md#the-arcade-boards-of-1150) |
| What the cabinet keeps | the two 16 KiB work RAMs with a battery |
| Players | one or two, one-player games in turns, in the advanced mode; automatic runs on one PC and between two ([MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Native code | 0 interpreted instructions of the two 68000 and of the Z80 on the routes tried ([section 3](#3-where-the-work-stands)) |
| CPU fidelity | the native run equals a fresh interpreted one at every frame, also with a state saved and loaded at each; the shared 68000 passes its vectors |
| Hardware fidelity | none claimed: compared with MAME 0.289, which does not keep the two 68000 in the same order |
| Gameplay validation | the owner played After Burner II and Super Monaco GP, an impression and not a measure |
| Physical latency | not measured |
| Qualification | the `xboard` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list); partial: the hardware proof (G11, MAME 0.289 only) |
| Sources | the pins of MAME's driver, of the 68000 and Z80 translation and of the sound chips are in [UPSTREAMS.md](UPSTREAMS.md#the-pins) |

## 1. What is converted and what is not

« In the scope » means that the catalogue describes the set, not that a game was played: 23 of the 43 sets MAME lists. 22 of them convert; Last Survivor is
refused, for its eight-position knob ([section 6](#6-what-supported-means-here)).

| In the scope | Out of it, with the reason the converter gives |
|---|---|
| After Burner II (2 sets), After Burner version 1.31, Thunder Blade (2), Last Survivor, Line of Fire (3), Racing Hero, Super Monaco GP (8), A.B. Cop (2), GP Rider single cabinets (3) | After Burner version 1.32 (a ROM never dumped), the twin GP Rider cabinets (two linked boards, 3 sets), Royal Ascot (not working in the reference), the 15 bootleg sets whose programs were decrypted |

Also left out of the first version: the network between cabinets (Super Monaco GP and Last Survivor play alone), and the motors of the moving cabinets. The
reference does not emulate the network boards either, and the programs of those boards are not asked for.

**Keys.** Most sets use an encrypted main 68000 (FD1094). Its key is a file of **the player's own romset** (`317-0056.key`): the converter reads it from that
archive and never supplies, embeds or downloads one. A set whose file is missing is refused by name. The key file never appears in a report, not even by
name or hash. After Burner, After Burner II and one Thunder Blade set need none.

**No firmware** is needed. A romset is a MAME or FBNeo ZIP, recognised by the CRC of its program ROMs and checked by SHA-1, never by its name.

## 2. The board

| Part | What |
|---|---|
| Processors | main and sub 68000 at 12.5 MHz, sound Z80 at 4 MHz; a second sound Z80 in Super Monaco GP |
| Sound | YM2151 and SegaPCM (a second SegaPCM in Super Monaco GP) |
| Picture | 320 x 224: road layer, System 16B tilemaps, zoomed sprites in a frame buffer |
| Maths | a multiplier and a divider for each 68000, two compare timers |
| Inputs | two CXD1095 I/O chips and an ADC0804: sticks, wheels, pedals, throttle, light guns |
| Saved | two 16 KiB work RAMs with a battery |

Figures from MAME's driver (revision `61a2229`), not measured on hardware.

### Two 68000 in step

The two 68000 share memory and the main one resets the other, so their order matters. Each one is an instance of its own (the interpreter, the native
runner and its own translated steps), and the scheduler starts the instructions of all of them in the order of their start clock, with a fixed order on
equal clocks. It lives in the neutral files `retrorecomp/m68000_boards.py` and `native/m68000_board_*`, shared by the arcade machines added from December 2026.

`tools/m68000_boards_selftest.py` checks it without any ROM: the generator against the CPS-1's and CPS-2's step files, SingleStepTests vectors, random programs
on three instances against a model written apart, and every instruction form natively against the interpreter. That is agreement between our two paths
and with the vectors, not evidence about a board.

## 3. Where the work stands

| Stage | State |
|---|---|
| 1. Profile, catalogue, romset reader, registries; the 68000 instances and their scheduler | done |
| 2. The board model, compared with MAME | done on ten games or versions (`tools/sega_cabinet_probe.py`), see below |
| 3. Conversions through the shared arcade player and loop | done; Arthur played After Burner II and Super Monaco GP with a pad |
| 4. Encrypted processors | done: six games with an FD1094 compared with MAME, all six converted |

### What was measured (2 December 2026, Windows, attract mode without inputs, 1,800 frames)

| Check | After Burner II | Thunder Blade (deluxe) |
|---|---|---|
| native run against the interpreter: picture, four work RAMs, sound, both 68000 PCs | 1,800 of 1,800 | 1,800 of 1,800 |
| the same with a state saved and loaded at every frame | 1,800 of 1,800 | 1,800 of 1,800 |
| instructions without a native step, of both 68000 and the Z80 | 0 | 0 |
| pictures equal to MAME 0.289's, pixel for pixel | 1,052 | 1,748 |

MAME lets the main 68000 run up to a line ahead of the sub one, and four clocks ahead around an interrupt; here the two follow the exact order of their clocks. The first
picture of After Burner II that differs (frame 235) was traced to that: MAME's main processor reads an old value of a shared variable about a hundred clocks after the sub one
wrote the new one. The other differences were not traced. MAME is an emulator, not the board: equal means equal to MAME. The chips were also checked against values worked out
by hand (`tools/xboard_chips_selftest.py`, `tools/sega_math_selftest.py`).

**The encrypted sets** (2 December 2026, Windows, attract mode without inputs). The main 68000 executes images of its ROM decrypted at the conversion, one for each state its program can
reach (3 to 6 in the sets looked at). The key is read from the player's own romset and stays there: a search of the build folders of Super Monaco GP found none of its bytes.

| Game | frames | pictures equal to MAME 0.289's |
|---|---|---|
| Super Monaco GP (with its second sound board) | 1,500 | 1,500 |
| Line of Fire | 1,200 | 1,200 |
| GP Rider (single cabinet) | 1,200 | 1,200 |
| A.B. Cop | 1,200 | 1,200 |
| Racing Hero | 1,200 | 1,198 |
| Thunder Blade (FD1094) | 1,500 | 1,451 |

**The 49 pictures of Thunder Blade** (looked at on 3 December 2026, a bounded look). The encryption is not the cause: the plain deluxe set misses 49 of the same 1,500, 37 of them the same
ones. They are single pictures or short groups, the next ones are equal again. In a trial build that gives the two 68000 their turns roughly as MAME does (slices of 1/6000 s, the main one first),
the encrypted set misses 32 and the plain one 44, with 21 and 23 of the former ones still among them and others new. So the order of the two processors decides a good part of them, as traced in After Burner II; which of the two orders
is the board's is not known, and the 21 and 23 that stay were not traced to an instruction.

No instruction was without a native step in these runs, and no state without an image was asked for. Super Monaco GP (900 frames), A.B. Cop, Racing Hero and Line of Fire (1,200 each): native equals interpreted, and
a run whose state is saved and loaded at every frame. Super Monaco GP converts (scan level quick, one route of 3,600 frames, nothing interpreted on the two 68000 and the two Z80, quick state,
36 of 36 snapshots, a file of 28 MB); its wheel and its two pedals go the right way, read from pictures. A.B. Cop converts in the same way (3 December 2026, 2,241 different pictures). Thunder Blade (2,715), Racing Hero (2,591), GP Rider (2,316) and Line of Fire (726, its guns set first, below) followed
in the night of 3 December, so the six encrypted games of the board in the available romsets have each been converted once; no sound of an encrypted set was compared.
Super Monaco GP's rear speakers are added to the front ones.

**A played route** (After Burner II, 2,400 frames: coin, Start, take-off, flight with the guns and the missiles, the stick at rest): 2,285 pictures equal to MAME 0.289's. The registers of the
sound chips were compared over its first 1,300 frames: 31,913 writes to the SegaPCM and 43,586 to the YM2151, the same values in the same order, within about 0.1 ms. The sound itself has
the same level (ratio 1.006) but a median correlation of 0.86 a second only, and 0.26 at worst: MAME 0.289 ends each SegaPCM sample one page early, a regression MAME corrected on 6 August
2026 (`f5149345d9`), before the revision our chip is adapted from. Against a trial build that repeats that fault, the median is 0.977 and the lowest second 0.909. What is left has not been
explained second by second; our two sources are mixed with MAME's gains and no filter, and the SegaPCM's 31,250 Hz are held, not interpolated.

**Conversions through the shared loop** (2 December 2026, Windows, scan level quick, one scripted route of 3,600 frames with the stick and the throttle): After Burner II, its German version and
Thunder Blade (deluxe). Native and reference runs have the same trace (processors, memories, pictures, sound), no instruction of the two 68000 or of the Z80 was interpreted on that route, the
compressed file replays it, a quick state continues in a fresh process, and the multiplayer snapshot check passes (36 of 36). After Burner II and Thunder Blade were converted
again on the player that has the window's side; the German version was not. Thunder Blade (deluxe) was converted once more on 3 December, after the changes the System 24 brought to the loop.

**Line of Fire's guns.** The game stops at its first start on « GUN ADJUSTMENT », its battery being blank, in MAME too: pull the trigger, shoot at the two flashing points (top left,
bottom right), the same for the second gun, then both missile buttons together. Its battery keeps the setting. The scripted routes do this first; without it the conversion was refused, since no sound came. Once set,
the shots of gun 1 fall within 8 pixels of the two places aimed at. Start is the trigger.

A player with one mouse cannot leave that screen (it asks for both guns' missile buttons). In the window, a first start (no saved memory) therefore plays the adjustment unseen, the
picture dark under a notice, from the same rows as the routes (13 December 2026, the player's D49). Until it has run to its end nothing of the board is kept: a game closed
during it plays it again at the next start. Checked without a screen on the window's own start path: before, every start stayed on « GUN ADJUSTMENT »; after, the game starts.
A first start in a match closed it at the first frame (the owner, two PCs, 30 December 2026); the host's game now sets the guns before the match. Checked on one PC, neither game, the
host's only, the guest's only and both started before: 1,500 frames, equal digests.

**The window's loop, without a screen** (2 December 2026, SDL's offscreen driver, software renderer, real pads hidden, 300 frames each): both games end normally. Thunder Blade
writes its save file at the close (its two RAMs change all the time, so the two quiet seconds that write it earlier rarely come) and a second run reads it without a refusal.
**Neither game was seen to keep its scores**, here or in MAME 0.289: a table edited in the save comes back as the default one. Thunder Blade clears `$8100` to `$FFFF` and copies
its table from the ROM at every start, without a condition, so it keeps none. For After Burner II the program was not read, and a checksum that refuses the edit is not excluded; 1,982
bytes of its RAM do survive a start. Super Monaco GP and A.B. Cop do use the battery: in three starts of 700 frames their counters go on
from those of the start before (3 December 2026; a high score was not followed). **The directions**: each axis was held at either end in both games and the picture read: to the right banks right, pulling back
climbs, the throttle pushed up flies faster, given what the player's core sends for these movements. No real pad was used.

**Matches on one PC** (2 December 2026, `tools/netplay_game_smoke.py`: two hidden copies, random buttons and sticks, 2,000 to 2,400 frames, the digests of both seats equal every
60 frames):

| Game | What |
|---|---|
| After Burner II | delay tier; delay tier with the match's state saved at frame 700 and loaded at 1,100; rollback with 40 ms, jitter and 2 % loss |
| Thunder Blade (deluxe) | rollback with the same link and a restart for everyone; turns, the controls passed at frame 800 |
| Line of Fire (3 December 2026) | rollback (40 ms, 2 % loss), two guns that aim at random; the random shots may not have left the gun setting of the first start |
| GP Rider (3 December 2026) | in turns, the sticks moved, the controls passed at frame 900 |

No two PCs, no person, no Internet in those runs. Line of Fire ran between two PCs on 30 December 2026, 1,500 frames of random buttons, each side started alone before.

The catalogue (`assets/xboard-catalogue.json`) is written by `tools/build_xboard_catalogue.py` from the pinned driver. It holds no ROM data and no key: only
names, sizes, hashes, layouts, switches and the description of the controls.

## 4. Controls

The cabinets have a flight stick and a throttle, a wheel with pedals, or light guns. One player plays most games, two Line of Fire and
Last Survivor. With the shared arcade player, the left stick or the directions move the flight stick or the wheel (pulling back climbs, as on the cabinet); the right stick's
height moves the throttle, and so do the first two buttons of the pad that the game does not read (the second one pushes it up); let go, it comes back to the middle.
Last Survivor's eight-position knob is not there yet, so that set is refused.

**A held direction** moves the stick or the wheel by MAME's own step, 4 a frame, and lets it come back by the same step: After Burner II takes 24 frames to the side
and 16 up or down, Power Drift 24, Super Monaco GP 18. The widest controls would take 32 (Galaxy Force 2, Thunder Blade, G-LOC R360, GP Rider): they take 16
instead (13 December 2026, `sega_cabinets.key_step`), because the D-pad felt far slower than the stick. The stick is not touched: it says the position at once.

**The throttle comes back to the middle speed** (6 December 2026, `sega_cabinets.KINDS`: the arcade core's spring). Until then it stayed where it was put, the
right stick moved it up to 79 steps a frame (MAME's keyboard step), and nothing on the screen said where it was: a pad player could not find the middle again. The
middle is MAME's resting value, 128, and it is the middle speed: with the value held by a script from the start of a game, After Burner II's speed gauge shows
the slow end at 0, the middle at 128 and the fast end at 255, and Galaxy Force 2 (whose fast end is the low value) reaches the same places of its first mission
first at 1, then at 128, last at 255. So at rest the plane cruises, the stick pushed up boosts while it is held, pulled down slows. Through the window's own
rules (a played scene of the host kit on SDL's offscreen driver: the right stick pushed up for 750 frames, then let go), After Burner II's gauge reached the
afterburner mark and came back to the level of a run where nothing was touched, and Galaxy Force 2 met its first battleship 300 frames earlier than that run. MAME does the same when a gamepad's
axis drives the throttle. Arthur played After Burner II with it (12 and 13 December 2026); a real throttle lever has no place yet.

**What a pad gets by default on these boards**, and what is still the player's to set (6 December 2026, for Arthur's request that driving and flight games play
well with a stick): the steering is linear, the stick's place is the wheel's; the stick's dead zone is 15 % on these cabinets until the player changes it on F2's
gamepad page (HOST_KIT D51); a held direction or button wins over the stick, which steers only while nothing digital does (7 December 2026: a DualShock 4's
stick rests at about -643, and the D-pad and the pedal button did nothing before); the triggers are the pedals (HOST_KIT D52). The list of the special controls of every set, with these three points as proposals to the host kit's owners, went to the peripherals
specialist.

## 5. What a player finds, on the three boards

For the X Board, the [Y Board](SEGA_YBOARD.md) and the [System 24](SEGA_SYSTEM24.md), read on 3 December 2026 against what the other machines have. « Shared » means: it comes with the
arcade player and the host kit, which the [System 16](SEGA_SYSTEM16.md) uses too; here it was run by the checks named in the pages (Arthur has since played the games named in each page's header, 12 and 13 December 2026).

| Feature | State |
|---|---|
| Quick states, resume, fresh process | shared; checked in every conversion |
| What the cabinet keeps | the battery RAM (X and Y Board), the disk's two kept tracks (System 24), in one file; read back by the games named in each page |
| Pads, keyboard, autofire pages, looks, fast forward, display sync, per-game settings | shared, not tried on these boards one by one |
| Sticks, wheels, throttles, pedals, dials, gear lever | shared; directions read from pictures for the games named in each page. The pad's triggers are the pedals; no real wheel was tried. GP Rider's pedals are reversed, at rest at their high end: until 3 December the game received full gas and full brake with nothing touched |
| Guns | Line of Fire and Rail Chase, by the mouse or the pad's pointer; Line of Fire asks to be set first. A gun set has two pages in F2, the gun's and the switches' |
| Hints of a play (F12) | on the three boards. Shown on System 24 games ([SEGA_SYSTEM24.md](SEGA_SYSTEM24.md)); on the X and Y Board no set left anything to the interpreter, so only the rows and their reading are tested |
| DIP switches, test menu, service | shared |
| Multiplayer | rollback, delay and turns on one PC for the games named in each page; two PCs for Line of Fire only, by a script; not Internet |
| Box art, front-end, command line | shared; offered since 13 December 2026 |
| Windows and Linux | Bonanza Bros., Gain Ground, Power Drift, After Burner II and A.B. Cop were converted on both from one commit (standard level, Debian 13 in WSL, 3 December 2026): the frame traces of their ten routes are equal. The same five, Super Monaco GP, Galaxy Force 2 and Hot Rod at the extended level (three routes each, one of 18,000 frames): the 24 traces are equal too. On 21 December 2026 the traces of After Burner II, Super Monaco GP, Power Drift, Galaxy Force 2 and the three System 24 games were equal again (standard level), their states were refused when damaged or missing, and a window opened in WSL on SDL's offscreen driver. No Linux PC with a real display was used |

Left out, with the reason:

- **The mahjong panel** (Tokoro San no MahMahjan, two System 24 sets): fourteen keys and five calls that the shared player has no rows for. The board reads them.
- **Last Survivor's knob** (X Board): eight positions, which no control of the player gives.
- **The link between cabinets** (Power Drift's link version, twin GP Rider, Super Monaco GP, Last Survivor) and **the motors** of the moving cabinets.
- **Shared paths**: none at first, on the lead's word. Force feedback, lamps and the rumble of a gun: not carried by the shared player.

## 6. What "supported" means here

An X Board romset you own becomes one Windows or Linux program: the two 68000 and the sound Z80 are translated to native code, and every route played is compared
with a fully interpreted run. It does not promise more than that. Known limits:

- **Not converted**: the twin GP Rider cabinets (two linked boards), Last Survivor (its eight-position knob), Royal Ascot (not working in MAME either), After
  Burner version 1.32 (a ROM never dumped) and the bootleg sets.
- **The key** of an encrypted set is a file of your own archive; without it the set is refused. It never enters the program or a report.
- **Code the routes never reached** is interpreted and counted when you play it.
- **Controls**: flight sticks, wheels, throttles and pedals play on a pad (a held direction goes by steps, [section 4](#4-controls)), guns with the mouse or the pad's
  pointer. No real wheel is driven; the moving cabinets' motors, force feedback and the link between cabinets are left out.
- **Netplay**: tried by scripts only: on one PC, and Line of Fire between two PCs on a home network (30 December 2026). No person has played a match to its end, and none went over the Internet.
- Not every set was played: Arthur played two games; the others were checked by conversions and captures. Nobody listened through the sound.
