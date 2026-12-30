# Mega Drive and Super Nintendo lightguns

Release 0.20.0 adds mouse Menacer input on Mega Drive and mouse
Super Scope input on Super Nintendo. Recognition is based on an explicit
per-console catalogue. CPU conversion builds a separate profile for each ROM;
a familiar gun-game filename never selects a different cartridge's native code.
These additions opened as experimental in 0.20.0; the Menacer and the Super Scope
are qualified within their machine's scope (see [MEGADRIVE.md](MEGADRIVE.md),
[SNES.md](SNES.md)).

## Qualified test cartridges

| Console | Cartridge | CRC32 | Device |
| --- | --- | --- | --- |
| Mega Drive | Menacer 6-Game Cartridge | 936B85F7 | Menacer |
| Mega Drive | T2 - The Arcade Game | A1264F17 | Menacer |
| Super Nintendo | Super Scope 6, USA | B141EA99 | Super Scope |

All three were tested with NTSC profiles. PAL variants may be converted when
their hardware is supported, but are not covered by these three test results.
Menacer and T2 have separate native analysis and RAM observations. Super Scope
6 uses a generic per-ROM 65816 operation map and its own cartridge identity;
no Super Mario World function tree or game RAM aliases are used.

The catalogue also identifies Body Count and the two Mega Drive Lethal
Enforcers games, and SNES Scope titles such as Yoshi's Safari, Battle Clash,
Metal Combat, Bazooka Blitzkrieg, X Zone and Tin Star. Catalogue recognition
does not mean these additional ROMs have been gameplay-tested. Every gun sits on controller port 2; the standard
controller remains on port 1.

**Mega Drive Konami Justifier** (28 November 2026): checked on one cartridge, Lethal Enforcers (the European dump, CRC32 CA2BF99D, long called USA here), headless with a
scripted aim given to the core. The conversion is 100 % native on its demo and play routes. In "2 PLAYERS GUN & GUN" each gun's shot
lands on its aim to the pixel (two points each, from the game's own hit spark), each player scores, the native and
reference runs of the same two-gun script match, and a save state taken in the middle gives the same picture and counters.
The two-gun script goes past the conversion's routes (140
instructions interpreted in 3,300 frames). Nobody has played it by hand, and no other Justifier cartridge was tried.

**The second Justifier** is player 2's: the host reads two guns in a Justifier game and gives each its aim through one
entry (`pointer_input(player, ...)`, HOST_KIT D37), so alone it is the second pad's stick or a second mouse. The core has
no plug switch: a second gun that is never aimed answers exactly as an unplugged one (buttons released, no light). The
multiplayer wiring of the two guns belongs to the multiplayer work.

**Regional dumps** (3 December 2026). The Mega Drive catalogue knows a cartridge by its CRC32 under any file name: Lethal Enforcers (Europe, USA, Japan, a prototype), Lethal Enforcers II (Europe, USA), T2
(World, Japan, a prototype) and Body Count (Europe, Brazil, five prototypes), from MAME 0.289's list. Before, the dumps other than the one tried were known by their file name only.
Only the one that was tried is tried: the sensor's offsets of the others are taken to be the same. Gunfight 3 in 1 (Taiwan), Death Caliber and Deer Hunter (Russia) read a gun or a mouse nobody has described: no gun.

**The Menacer's scale and offset, measured** (3 December 2026, Menacer 6-Game Cartridge, CRC32 936B85F7, a real conversion with scripted aims, headless). In « Pest Control » a round light follows the gun. With
no scale at all (320 of 320) its centre was read for aims 2 dots apart across the picture, which gives the light's place for 120 places of the H counter; then every scale from 280 to 300 and every offset
from 70 to 95 was tried on aims from 40 to 280. The best pair is **289 of 320 and an offset of 82 (`$52`)**: mean error 0.0, 1.2 dots on the average (root mean square), 3 at worst, where the light moves by steps of one to
four dots. 288 cannot be told from it (1.2, worst 3, mean -0.5); 290, the notes' number, is a little worse (1.4, worst 4, mean +0.6). Down the picture the light is one line above the aim. So the code keeps 289,
now as our measure. The same sensor's answer was not compared with a console, and T2 and Body Count were not measured.

**Mega-CD**: the same model, by the disc's header number ([MEGACD.md](MEGACD.md)).

## Super Nintendo Konami Justifier (one or two guns)

The Super Nintendo Justifier is not the Mega Drive one: it is a serial device on
port 2. It is plugged only for the dumps listed in `guns16.SNES_JUSTIFIER`,
reviewed data keyed by the SHA-256 of the dump (never by a name or a condition
in the machine's code): today **Lethal Enforcers (USA)**, with two guns. Another
regional dump takes no gun until it is added with its own SHA-256.

- Data1 shifts out 32 bits, then ones: 12 zeros, `1110`, `01010101`, trigger of
  gun 1 and gun 2, Start of gun 1 and gun 2, the gun-select bit, three zeros. The
  automatic read leaves the identifier `$000E` in `$421A/B`.
- Every latch pulse (a `$4016` strobe, or the automatic read) hands the light
  sensor to the other gun, plugged or not. The gun-select bit is 1 when gun 1 held
  the sensor until that pulse. So each gun is read every other pulse.
- The sensor drives the port-2 latch line whenever it sees the beam, trigger or
  not: dot x+22 of line y+1 for the pixel (x, y) it points at, plus the entry's
  offsets. A gun aimed off the picture latches nothing, which is how a game reads
  an off-screen shot.
- A second gun that is absent and one that is idle look the same to the console,
  so there is no plug setting.
- Player 1 aims the first gun (mouse left button the trigger, Enter or the pad's
  Start the gun's Start), player 2 the chained one (its Start: pad 2's, or keypad 7 since 1.20.0): the host kit's one gun per
  player ([HOST_KIT.md](HOST_KIT.md), D37: a second mouse or pad 2).
- The two guns, the shift register and the sensing gun are part of quick states
  and rollback snapshots.

Checked on Lethal Enforcers (USA), headless with a scripted aim given to the core: the conversion's routes are 100 % native and
match the reference; both guns adjust on the game's own screen and every later shot lands on its aim to the pixel; in the
two-player shooting range player 1 scored 3 hits with 6 shots (3 aimed, 3 into the floor) and player 2 3 with 3; a shot off the
picture reloads. Nobody has played it by hand, and the window's mouse path was not driven for this cartridge.

## Controls

Move the mouse to aim and left-click to fire. A red cross is the default, the same size on the screen on every machine ([HOST_KIT D62](HOST_KIT.md#d62)).
The gun page of F2 › Controls holds the gun settings; F5
no longer opens them. Choose cross, dot or hidden, size 1–12, and red, white or pure
green (Enter/A or + next, - previous). A real light gun that acts as a mouse, its border and two such guns:
[CONTROLS.md](CONTROLS.md#real-light-guns). The overlay is drawn after
the game and scanlines, without changing the console framebuffer. Mouse
coordinates follow the actual game rectangle in windowed, integer fullscreen,
fractional fullscreen and HiDPI modes. Bars outside that rectangle are offscreen.
Opening a host menu or losing focus releases the gun buttons.

| Host input | Menacer | Super Scope |
| --- | --- | --- |
| Left mouse button | A / trigger | Fire |
| Right mouse button | B | Cursor |
| Middle mouse button | C | Scope Pause |
| Enter / mapped controller Start | Start | Scope Pause |

Scope Turbo is the last row of the same F2 gun page, on by default. It represents the
gun's physical turbo switch; F6 still controls gamepad autofire. Non-turbo
Scope Fire and Pause are edge-triggered; Cursor stays active while held.
Follow each game's original calibration and controller-selection screens.
The game still draws its flash at each shot, and the gun reads it; the player no longer sees it unless **Shot flash** is **Shown** ([HOST_KIT D64](HOST_KIT.md#d64)). P no longer pauses the RetroRecomp host; Start pauses the game independently
of a console gun's Pause button.

Only an explicit setting change creates `datas/Retro-Recomp.ini`. Gun settings
are shared per console, in `MegaDrive.Gun` or `SNES.Gun`. Normal launch and quit
create no log, learning files or data directory. Recognised gun exports receive
the existing shooting icon tag and the required gun in Windows metadata.

## Hardware model and verification limits

Menacer uses positive button bits; Justifier uses its own active-low bits and
identification sequence. CPU-driven port outputs are preserved. A sensor hit
drives TH, supplies the discontinuous H counter, and requests a level-2
interrupt when the game enables it. Menacer horizontal conversion and offsets
are game-specific. Menacer buttons are acquired by the receiver's long-reset
sequence on output pins PD4/PD5 and retained until the next acquisition.
TH-only device identification does not acquire the current buttons. This
keeps T2's gun detection valid when the host's mapped Start is held to confirm
the controller menu. A short counter reset retains the last button packet.
Video is still rendered by scanline: the horizontal value is an estimate,
not a dot-accurate IRQ delivery time.
For non-latching games it is supplied only during the gun interrupt.

The new gun cartridges deliver real 68000 exception frames through the normal
instruction fiber. Video and Z80 execution continue during an interrupt's
polling loops; bus polls cannot yield halfway through a guest instruction.
RTE restores the guest's PC and SR. Gun profiles interleave the 68000 and Z80
sixteen times per line within the existing 488/228 cycle budgets. CPU
instruction overshoot carries between slices, and Z80 audio stamps include
the slice offset. This prevents T2's brief BUSREQ releases from being missed
at every whole-line boundary, starving its audio CPU and leaving IRQ2 masked.
Legacy non-gun interrupt scheduling is unchanged.

Super Scope has serial and automatic controller reads, signature bits,
one-shot buttons, turbo and offscreen state. Sensor hits update the PPU H/V
counters on the beam timeline through WRIO's latch gate. WRIO powers up high;
SLHV and STAT78 respect its gate. Counter read phase is retained on a light
hit. Brightness sensitivity and infrared interference are not simulated.

**Where the Super Scope latches** (29 November 2026): for an aim (x, y) in the picture, dot x + 40 of line y + 1. The picture
starts at dot 22 of line 1 and the scope answers about 18 dots late (fullsnes gives X = OPHCT - 40, Y = OPVCT - 1, and snes9x
latches the same; other emulators differ). Until then it was dot x + 10 of line y - 3, and a game that does not calibrate drew
its sight about 30 pixels left of the pointer. A game that calibrates absorbs either. A cartridge whose own sight sits
elsewhere takes reviewed offsets keyed by its dump (`retrorecomp/gun_rows.py`, `SNES_SCOPE`): today **T2 - The Arcade Game
(USA)**, -3 dots and -8 lines.

Measured headless with a scripted aim: T2's sight sits on the aim at five positions (before: 27 pixels left, 4 below);
Battle Clash, calibrated on its bull's-eye, marks three test shots within about a pixel; Yoshi's Safari, Tin Star,
Lamborghini American Challenge, Battle Clash and Bazooka Blitzkrieg (USA dumps) all ask the player to calibrate (Bazooka with
the Cursor button held while firing), and the T2 run found no calibration screen. T2's offsets place its **sight**; where its
shots count was not measured apart from it. Not compared with a real console.

Authored fixtures check pins, output ownership, identification, counter
boundaries, serial/automatic reads, button edges, offscreen input and PPU
latching. Conversion compares native and interpreted main-CPU executions on
3,600-frame demo and scripted mouse-play scenarios, including CPU/memory,
visible-frame sequence and gun state. Both paths share hardware semantics;
agreement is not independent hardware validation or complete gameplay
validation. The sound CPUs (the Mega Drive's Z80, the Super Nintendo's SPC700)
run guarded native code with a counted interpreter fallback and are compared with
the reference like the main CPU; physical latency has not been measured.
Complete playthrough validation remains open.
The tested Menacer and Super Scope scenarios produce sensor captures. T2's
script now selects one-player Menacer through its original menu, without
changing guest RAM or ROM. Its 3,000-frame-or-longer gun test requires sensor
captures, delivered gun interrupts and acquired trigger packets. These are
also compared with the reference. The user has confirmed functional gun input
in all three cartridges, including T2 after its receiver and scheduling fixes.
This hands-on check does not establish complete gameplay or hardware fidelity.

## Original protocol references

The peripheral implementation is original RetroRecomp code. These primary
documentation and original implementation sources were consulted for protocol
facts; no external emulator gun implementation was copied:

- [Eke-Eke's Mega Drive lightgun hardware notes](https://gendev.spritesmind.net/mirrors/eke/gen_lightgun.pdf):
  Menacer/Justifier pins, supported games, counters and game offsets. **The Mega Drive catalogue's offsets are the ones these notes give** (H counter `$52` for the Menacer
  cartridge, `$84` for T2, `$44` for Body Count, `$18` for Lethal Enforcers II; 8 lines for T2, 16 for Body Count), looked up on 3 December 2026 in the history of release 0.20.0.
  The Menacer cartridge's is also measured by us (below); the other three are not.
- [fullsnes, SNES controllers: Konami Justifier](https://problemkaputt.de/fullsnes.htm) and the
  [Super Famicom controller documentation](https://wiki.superfamicom.org/controllers): the Super Nintendo Justifier's serial
  word, gun selection and latch line; [bsnes](https://github.com/bsnes-emu/bsnes) consulted for its behaviour only.
- [Genesis Plus GX lightgun implementation](https://github.com/ekeeke/Genesis-Plus-GX/blob/master/core/input_hw/lightgun.c):
  comparison of documented Menacer counter conversion, for facts only: its terms are noncommercial and no code was copied. One number was its own, the Menacer's 289 dots of 320 on the Mega Drive (the
  notes above say 290): **it is now our measure** (below). The Mega-CD's numbers are measured by us ([MEGACD.md](MEGACD.md)).
- [Super Famicom controller documentation](https://wiki.superfamicom.org/controllers):
  Scope serial data, auto-read, one-shot buttons and latch line.
- [Super Famicom register documentation](https://wiki.superfamicom.org/registers):
  WRIO power-up, SLHV, counter phase and STAT78 latch clearing.
- [fullsnes, SNES controllers](https://problemkaputt.de/fullsnes.htm) (lightgun coordinates) and
  [snes9x](https://github.com/snes9xgit/snes9x), consulted for the dot and line a Super Scope latches; no code copied.
  [bsnes](https://github.com/bsnes-emu/bsnes) and [Mesen2](https://github.com/SourMesen/Mesen2) latch other positions.

Run `python tools/gun16_selftest.py` with the pinned engines already available
for the ROM-free native fixtures, and `python -m unittest discover -s tests`
for the catalogue, identity and reference-gate tests.
