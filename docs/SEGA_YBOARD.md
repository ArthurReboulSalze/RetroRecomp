# Sega Y Board

**Supported from 13 December 2026** (machine id `yboard`; in development from 2 December): the arcade board of Galaxy Force 2, G-LOC, Power Drift, Rail Chase
and Strike Fighter (1988 to 1991). Arthur played Power Drift and Galaxy Force 2 on 12 and 13 December 2026 and gave the yes. What "supported" covers and what it
does not is in [the last section](#what-supported-means-here). Hardware fidelity, full-game coverage and physical latency are not claimed; what was measured is
below, and equal to MAME means equal to an emulator.

Sources and licences: [sega-yboard.md](../licenses/sega-yboard.md). The machine is a board model of our own after MAME's BSD-3-Clause files, the shared
68000 translation for the three 68000, and a counted interpreter for the rest. Much of it is shared with the [X Board](SEGA_XBOARD.md).

## At a glance

| | |
|---|---|
| What you give | a MAME or FBNeo romset ZIP. No firmware, no key: no set is encrypted |
| Controls | flight stick, wheel, pedals, a gear lever, or guns, on a pad ([section 4](#4-controls)) |
| Switches, test menu, quick states | F2's DIP switches page, the cabinet's Test (key 0) and Service (key 9), F8, F9 and F2 › Saves: [what the arcade boards of 1.15.0 share](CONTROLS.md#the-arcade-boards-of-1150) |
| What the cabinet keeps | 16 KiB of RAM with a battery |
| Players | one or two, one-player games in turns, in the advanced mode; played by the owner between two PCs (Rail Chase, 30 December 2026; [MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Native code | 0 interpreted instructions of the three 68000 and of the Z80 in the five games ([section 3](#3-where-the-work-stands)) |
| CPU fidelity | the native run equals a fresh interpreted one at every frame; the shared 68000 passes its vectors |
| Hardware fidelity | none claimed: compared with MAME 0.289, which runs this board on an older 68000 core with other timings |
| Gameplay validation | the owner played Power Drift and Galaxy Force 2, an impression and not a measure |
| Physical latency | not measured |
| Qualification | the `yboard` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list); partial: the hardware proof (G11, MAME 0.289 only) |
| Sources | the pins of MAME's driver, of the 68000 and Z80 translation and of the sound chips are in [UPSTREAMS.md](UPSTREAMS.md#the-pins) |

## 1. Scope

| In | Out |
|---|---|
| the romsets of MAME's `segaybd.cpp`: 20 sets of 21 | the link version of Power Drift (`pdriftl`), whose network board nothing emulates |

The program of a cabinet's drive board (`epr-11830.ic37`, `epr-11485.ic27`) and the R360's motion computer are not asked for: nothing runs them, and FBNeo's
archives do not hold them. No set is encrypted. The twin of an archive that FBNeo merges (a clone inside its parent's file) is read from it.

## 2. The board

| Part | What |
|---|---|
| Main, X and Y 68000 | 12.5 MHz each; 64 KiB shared RAM; 64 KiB for the main one and for Y, 32 KiB for X, of which 16 KiB with a battery |
| Maths | a 315-5248 multiplier and a 315-5249 divider for each |
| Sound | a Z80 at 4.03 MHz, a YM2151, a 315-5218 (SegaPCM) |
| Picture | zoomed sprites drawn in a plane of 512 x 512, read along slanted lines (the rotation); the sprites of the System 16B over it; 8,192 colours |
| Inputs | a 315-5296 and an MSM6253 converter whose fourth input is multiplexed |
| Interrupts | one « timer » interrupt (level 2) on line 170, the vertical blank (level 4) on line 223, both together 6, to the three 68000, for one line each |

The rate is MAME's: 60 pictures a second, « to be verified » in its source (the X Board's is 59.637). The place of the timer interrupt was found by trial in
MAME. Neither was measured on a board.

## 3. Where the work stands

| Stage | State |
|---|---|
| 1. Profile, catalogue, romset reader, registries | done: 20 sets of 21 |
| 2. The board model, compared with MAME | done on the five games of the board, see below |
| 3. Conversions through the shared arcade player and loop | done: the five games convert; Arthur played two |

### What was measured (2 December 2026, Windows)

**The board against MAME 0.289**, attract mode without inputs, 1,800 frames, pixel for pixel. MAME needs the drive board's ROM to start G-LOC and Power Drift and never runs
it: a file of zeros took its place there.

| Game | pictures equal at the same frame | equal to MAME's, up to 3 frames before |
|---|---|---|
| Galaxy Force 2 | 1,798 | |
| G-LOC Air Battle | 1,747 | 1,747 |
| Strike Fighter | 1,714 | 1,714 |
| Rail Chase | 778 | 1,370 |
| Power Drift | 341 | 1,141 |

Two things differ on purpose. MAME lets each 68000 run ahead of the others; here the three follow the exact order of their clocks. And MAME runs this board on its older 68000 core
(« lock up issues » of Power Drift with the newer one, says its source), whose figures are not the manual's: a checksum loop of 56 turns takes 2,460 clocks there and 2,572 here, where the
68000 manual's figures make 2,464 the least it can take. The X processor of Power Drift ends its self-test about 1,800 clocks apart in the two, and the game then runs one frame later
here. Rail Chase is one frame apart on every second picture; its cause was not traced to the end. Power Drift did not lock up here in 3,600 frames. The sound was not compared.

**The board against itself** (Galaxy Force 2 and Power Drift, attract mode, 1,800 frames: picture, the four RAMs, sound, two PCs): native equals interpreted, and equals a run whose state is
saved and loaded at every frame. No instruction of the three 68000 or of the Z80 was without a native step in the five games.

**Conversions through the shared loop** (scan level quick, one scripted route of 3,600 frames): Galaxy Force 2, Power Drift and, on 3 December 2026, G-LOC, Rail Chase
and Strike Fighter: the five games of the board. No instruction was interpreted on that route, a quick state
continues in a fresh process, and the multiplayer snapshot check passes (36 of 36). The window's loop of Galaxy Force 2 ran 300 frames on SDL's offscreen driver. The last three showed 3,160, 2,962 and 3,312 different pictures on their route; their own controls (throttles, guns) were not looked into.

**The directions**, read from pictures with one control held by a script: Galaxy Force 2, the stick moves the ship the right way on both axes; its throttle is fast at the LOW value, unlike
After Burner II's, so the player's row is turned for that cabinet (`yboard_board.FAST_IS_LOW`). Power Drift: the wheel, the accelerator, the brake and the gear lever (one press: 212 km/h at the first bend, none or two: about 165). G-LOC (the stick on the choice of the course; the throttle does
something on the medium and expert courses only) and Strike Fighter: both fly faster at the high value, as After Burner II does. No real pad was used.

**Rail Chase's guns** (3 December 2026). They sit on potentiometers, and the game shows the values 0 to 255 at the columns 10 to 307 and the rows 40 to 210 of its picture. With the values
spread over the whole picture, as the default is, the marker fell up to 32 rows from the place aimed at. The converter now turns the aim into the values of that place (`yboard_board.AIM`): at eight of the
fourteen places aimed at by a script, inside what the game can reach, the marker is within a pixel, or it touches the top strip and the bottom guns where no marker can be read. Above row 40 and below row 210
the shot falls on the nearest row the game has. The game ignores the values below 4 and above 251 and
shoots at the last place it took, so the aim stops there: the columns 0 to 14 shoot at the 15th, those after 302 at the 302nd. Its own gun setting in the test menu was not tried.

**Matches on one PC** (`tools/netplay_game_smoke.py`, two hidden copies, random buttons and sticks, 2,000 to 2,400 frames, the digests of both seats equal every 60 frames): Galaxy Force 2
on the delay tier with a state saved and loaded; Power Drift with rollback (40 ms, jitter, 2 % loss), also with a state saved and loaded and the gear lever pressed at random, and in turns with a restart. Rail Chase (3 December 2026) with rollback and two guns that aim at random. No two PCs, no person, no Internet in those runs; the owner played Rail Chase between two PCs on 30 December 2026.

The battery RAM goes to the save file of the shared player, and the games use it: in three
starts of 700 frames with the window's loop on SDL's offscreen driver, each of the five games went on from the operating counters of the start before (3 December 2026). A high score was not followed from one start to the next.

In the project: the profile `retrorecomp/systems/sega_yboard.py`; the catalogue `assets/yboard-catalogue.json` (`tools/build_yboard_catalogue.py`, `retrorecomp/yboard_catalogue.py`); the romsets
`retrorecomp/yboard.py`; the machine `retrorecomp/yboard_board.py` and `native/yboard_board.c`, `yboard_machine.c`; the checks `tools/yboard_chips_selftest.py`, `tests/test_yboard.py`.

## 4. Controls

With the shared arcade player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)): the left stick or the directions move the flight stick or the wheel (pulling back climbs, as on the
cabinet); the right stick's height moves the throttle, which comes back to the middle speed when it is let go ([SEGA_XBOARD.md](SEGA_XBOARD.md#4-controls)), or the
pedals; so do the first buttons of the pad that the game does not read. Rail Chase has two guns. Power Drift's gear lever keeps its place, as on the cabinet: each press of Button 3 moves it. The game's screen does not show where it is, so the window says « Gear: High » or « Gear: Low » at each change (MAME's « Gear Shift », `yboard_board.TOGGLE_NAMES`; moved from its power-on place it is the high gear).

What a player finds and what is left out, for the three boards: [SEGA_XBOARD.md](SEGA_XBOARD.md#5-what-a-player-finds-on-the-three-boards).

## What "supported" means here

A Y Board romset you own becomes one Windows or Linux program: the three 68000 and the sound Z80 are translated to native code, and every route played is compared
with a fully interpreted run. It does not promise more than that. Known limits:

- **Not converted**: the link version of Power Drift (its network board is emulated nowhere).
- **Code the routes never reached** is interpreted and counted when you play it.
- **Controls**: flight sticks, wheels, pedals and the gear lever play on a pad (a held direction goes by steps, [SEGA_XBOARD.md](SEGA_XBOARD.md#4-controls)), Rail
  Chase's guns with the mouse or the pad's pointer. No real wheel is driven; the moving cabinets' motors and force feedback are left out.
- **Netplay**: played by the owner between two PCs on a home network (Rail Chase, 30 December 2026), never over the Internet.
- Not every set was played: Arthur played two games; the others were checked by conversions and captures. Nobody listened through the sound.
