# Sega Saturn

Status: **experimental**, from 1.15.7, on Windows and Linux. Some discs play well, others stop or lose pictures, and few were tried. This page says which, what you need, and what nobody has checked yet.

### What "experimental" means here

- **What is offered.** North American and Japanese discs, converted to a game that holds its disc and your BIOS. Both SH-2 processors and the sound 68000 run as native code made from what the conversion's
  route ran; the rest is interpreted, and counted for each processor. Digital pad for two players, the console's battery memory, quick states and the shared menus.
- **What to expect.** The discs of [section 1](#1-the-discs-tried) were tried. Another one may play, stop, or keep one picture on the screen while its sound goes on. The converter plays each game before it gives it to
  you: it refuses one that stays black, and warns about pictures the engine cannot draw.
- **Why it is not « supported ».** A part of the [qualification list](QUALIFICATION.md#sega-saturn-evidence-behind-its-column-29-december-2026) is met, not all: its table gives the proof and the gap for each gate. The list of games is
  short, nobody finished a game on it, and nothing was compared with a real console.
- **If a disc does not work,** [tell us which one](../README.md#community): its name, its product number and what you saw. Never send the disc or the BIOS.

## 1. The discs tried

| Disc | What happens |
|---|---|
| Guardian Heroes (USA) | plays: the story, the first fights and the street |
| PowerSlave (USA) | plays: the opening, a new game and the start of the first level |
| Quake (USA) | plays: the title and the first level, walking and firing |
| Radiant Silvergun (Japan) | plays: the first stage, as far as its boss |
| Sega Rally Championship (USA) | plays: the demo, then races |
| Sonic R (USA) | plays: the menus and a race |
| Street Fighter Alpha 2 (USA) | plays: the opening movie, the menus and fights |
| Virtua Fighter Remix (USA) | plays: the demo and a whole fight; hits and pushes from far away are corrected in a game converted from 1.20.0 on; from a lone image, so its music tracks are a guess |
| Virtual On: Cyber Troopers (USA) | plays: the title, the machine select and the first fight; from a lone image too. About 3 % of its main processor's code is interpreted |
| Panzer Dragoon II Zwei (USA) | plays: the opening movie, the title, a new game and the first stage; from a lone image, so its music tracks are a guess |
| Die Hard Arcade (USA) | plays: the opening, the first fight, to its game over; from a lone image too |
| Road Rash (USA) | plays: the movies, the menus and the start of a race; from a lone image too |
| Sonic 3D Blast (USA) | plays: the movie, the map and Green Grove act 1; from a lone image too |
| Gex (USA) | plays: The Dome and the start of the cemetery |
| Virtua Cop 2 (USA) | plays: the first shoot-out, with the pad; the light gun is new and is looked at once the game is converted again |
| Sonic Jam (USA) | plays: Sonic 1, Sonic 2, Sonic 3 and Sonic & Knuckles, each at full speed for one player in its first level. **Sonic World is far too slow to play**; other parts slow down ([below](#sonic-jam-what-is-slow)) |

**Tried on the engine's interpreter for 70 seconds of play, not converted yet** (North American discs, 29 December 2026; one picture a second looked at, all drawn where nothing else is said): Shining the Holy Ark to its
first scene, Tomb Raider into its first level, played with a script. V.R. Virtua Racing into its race. Christmas NiGHTS into its dream (NiGHTS into Dreams is another disc, never tried), Clockwork Knight 2 into its first room, Mega Man X4 to its first briefing.
Bug Too! goes through its menus. Golden Axe: The Duel and The House of the Dead stop in
their first seconds: the first reads the pads straight from the ports, which the engine does for a light gun only, and the second writes to registers that can only be read, which the engine refuses. Virtua Cop goes with the gun as far as its stage select. A game that stops is refused, with its reason, and so is one with more than half of its pictures missing; with fewer missing it is converted, and the log and the report say how many.

« Plays » means that a script reached the parts named here and that their pictures were looked at. The owner played some of the games made in December 2026 for a while and named one fault, a slowdown in
PowerSlave that did not end; it is corrected, and he has not played the corrected game yet. No game was played to its end.

### Sonic Jam: what is slow

Full speed asks for less than 16.7 ms a field. Medians of a field's cost, 30 December 2026, on the development PC (Ryzen 9 3900X) **while it was busy with other work**: they say what is slow, not how fast a quiet PC is.

| Part | Cost of a field | What you see |
|---|---|---|
| Sonic 2, Sonic 3, Sonic & Knuckles, one player | 6 to 9 ms | full speed. Sonic 1, timed beside Sonic 2 later, costs less than it |
| Sonic 3, the scene with Knuckles before the first level | about 30 ms | slows down for a few seconds |
| Sonic 2, the screen shared by two players (its demo too) | 33 ms | about half speed |
| Sonic & Knuckles, a pause while the level's title is shown | 52 ms | a slow menu |
| Sonic World | about 150 ms | about nine times too slow: 59 % of the main SH-2's instructions and 44 % of the second's are native there, the rest is interpreted |

Two pictures (1/30 of a second) are not drawn between the choice of a game and its menu, in each of the four games. The last picture stays, white, between white pictures: nothing shows.

## 2. What you need

- **A North American or Japanese disc**, in raw sectors of 2,352 bytes: a CUE sheet with its BIN files (one, or one per track), also kept together in one ZIP; a CHD; a CloneCD set (`.ccd` with its `.img`). A lone `.bin`
  or `.img` is read too: its music tracks are then worked out from the image, and the converter says that they are a guess. Of an `.m3u` list, only the first disc is converted, and the log says so.
- **Your own BIOS**, a file of 512 KiB, recognised by its content and never by its name: MPR-17933 (the North American 1.01) for a North American disc, the Japanese 1.00 or 1.01 for a Japanese one. Choose the file in
  **Options**, or a folder that holds both. [Find firmware in a folder…](INSTALLING.md#finding-firmware-in-a-folder) finds them.
- **Windows or Linux.** On Debian 13 (under WSL), Sega Rally Championship and PowerSlave were converted and compared with the Windows games on fixed routes, without a window: the same pictures (one in four), the same whole
  sound and the same instruction counts. Nobody has played one in a window on Linux yet.
- **Time.** Six games converted one after another on the development PC (Ryzen 9 3900X, Windows, beside other work, 27 December 2026) took 25 to 67 minutes, 41 for the median: PowerSlave the shortest, Guardian Heroes the longest. PowerSlave took 16 in two other runs, its
  disc on a local drive, and 23 on Linux. The game weighs 30 to 400 MB, plus its disc, compressed.

### What is refused

| File | Why |
|---|---|
| A disc for another region only (Europe) | it needs the console's 50 Hz clocks, which the engine does not have |
| A plain ISO (sectors of 2,048 bytes) | the audio tracks and a part of each sector are missing: dump the disc again as CUE and BIN |
| Another BIOS, or none | the message names the BIOS this disc needs |
| A game that never shows a picture, or most of whose pictures the engine cannot draw | nothing is delivered, and the reason is given |

The region is read in the disc's header, not in its name: a disc made for several regions is accepted when North America or Japan is one of them.

### Left out

The cartridges (RAM, ROM) and the games that ask for one; the 3D Control Pad, the wheel and the multitap; games on several discs. No path sharing, no internal resolution above 2x, no finer picture in high resolution. They have no date ([ROADMAP.md](ROADMAP.md#next-machines-order-of-1-december-2026)).

## 3. The game you get

One executable: your disc is at its end, compressed without loss, and your BIOS is inside. Keep it for yourself, since it holds both. Your saves and settings are beside it in `datas`. The disc can be
[taken back from the game](COMPILED_GAMES.md), and so can the BIOS.

| Control | Keyboard, player 1 | Gamepad |
|---|---|---|
| Directions | arrows | D-pad |
| A, B, C | S, D, F | left, bottom, right button ([by place](CONTROLS.md#pad-buttons-by-place)) |
| X, Y, Z | E, R, T | left shoulder, top button, right shoulder |
| L, R | Q, W | left trigger, right trigger |
| Start | Enter | Start |

Every control can be changed in the game (F2); the other keys are [those of every machine](CONTROLS.md#keys-of-every-game).

**The light gun.** A game whose disc names Sega's Virtua Gun (the Stunner in North America) has one in each port: Virtua Cop 2 here; Virtua Cop, The House of the Dead and Crypt Killer name it too. The mouse aims, or a pad's stick, or a real gun that acts as a mouse; the first button is the
trigger, the second one a shot beside the picture, which reloads. Player 2 has the second gun, from pad 2 or a second mouse. The F2 page has the aim's settings, and its row **Ports** gives the pads back to the game; the choice is kept for that game. Those four start with the guns, and only Virtua Cop 2, seen to play with the pads too, has that row. Any other game whose disc names the gun starts with the pads, since it may use the gun in a part of it only, and the row plugs the guns. In Virtua Cop and Virtua Cop 2 the delay each
game expects from the gun was read in its memory, so that a shot lands on the crosshair; another game may need its own page to adjust the aim. A real gun sees nothing where the picture is dark, and ours does. In a match the host's choice, guns or pads, is everyone's; changed during the match, it starts it again.

- **Saves.** The console's 32 KiB of battery memory is written to `datas/saves` soon after the game changes it, and again when you quit. Read back by a new start of the game (Sonic R).
- **Quick states.** F8 keeps and F9 loads the whole machine. A state belongs to the very game it was made with: after a new conversion the old ones are refused, with a message. Keep using the game's own saves.
- **Picture.** Shown at 4:3, whatever the size the game draws. The looks and the screen filters are the shared ones.
- **Graphics page (F3).** Three choices, all off at first: **Internal resolution** (1x, 2x), **Supersampling** (the picture is drawn twice as fine, then reduced: softer edges, same size) and **Texture filtering** (bilinear or 3-point,
  for textures and planes that are stretched or turned). They change what you see only: the console's own picture is still made, with its own timing, and the quick states are the same. All is drawn by the processor.
  **On a busy or slow PC, 2x with Supersampling may not hold full speed**: the game then slows down and its sound with it, and Texture filtering costs more again. 2x alone is light. If the game slows down, turn Supersampling off first.
  What is shown dot for dot (menus, gauges, most 2D games) stays sharp whatever the choice; a 2D figure that the game enlarges is smoothed too. The outline of a cut-out texture keeps its steps, and a mesh stays a mesh. A picture in
  high resolution (640 or 704 dots: Virtua Fighter Remix's fights, some menus) or interlaced is shown as the console makes it.
- **Speed.** The games tried held full speed on the development PC in short runs. No official figure exists yet, and a slow PC may not hold it.

**The console's clock.** While neither the BIOS nor a game has set it, it takes your PC's date and time each time the game starts; once set, it is kept with the save, and stands still while the game is closed. A game started through the console's own firmware (Radiant Silvergun) has it set at its first start. In a match, everyone plays with the host's.

### Two players over the network

A game converted with this version can be played by two people, each on their own PC, as on the other machines ([MULTIPLAYER.md](MULTIPLAYER.md)). It is the **standard mode**: every PC waits for both players' buttons. The mode that runs a guess again is out of
reach, since one frame of a 3D game takes most of the time a frame has. The two games are compared once a second.

- **The host's save is the match's**, with the console's clock and language, which change how a game runs. It is written back once, when the match ends well, and the file before it is kept beside it as `.bak`. Your friend's own save is not used and never written; even a damaged one does not stop them. A damaged save on the host's side stops the host's game, as when they play alone: a message names the file to move away, and the game leaves it as it is.
- **Both need the same disc and the same BIOS**, and a game converted by the same version. The picture settings (F3) are each player's own.
- A friend who arrives during a match plays from the next start. F8 and F9 are off during a match.
- **Tried so far** by scripts, on one PC, on one conversion of each game (29 December 2026): fights in Virtua Fighter Remix and a two-player race in Sega Rally Championship, up to 7,800 frames, with the room's own check (same disc, same BIOS, same build): the host's save, a save on each side with a restart, a damaged save at the guest's. By the room command, which checks no game: a save at the guest's only, and a line held back by up to 120 ms. The two games stayed the same at every comparison. A room refused another BIOS, another engine and a missing game (the first two were imitated). Between two PCs over Wi-Fi, the same day: ten matches of up to 10,000 frames, five of each game, by the room command, in step to the end; seven had stopped at a first try, very likely on a real pad seen by the hidden game, and passed when played again. Their speed was not judged. No person has played one yet.

## 4. The engine

The machine is [saturnllr](https://github.com/mstan/saturnllr), by mstan: a whole Saturn written for recompiled games, with both SH-2, the SCU and its DSP, the two video chips (VDP1 and VDP2), the SCSP and its DSP, the
SMPC and the CD block. The three processors run as native code; the hardware around them is emulated by the engine.

The converter fetches it at a pinned revision when a conversion needs it and applies the patches of `native/saturn_machine/patches`. Its terms are noncommercial, used with its author's written permission ([30 December 2026](../licenses/psxrecomp-saturnllr-permission.md): for this project alone, in games that stay free of charge); those of each part are in
[saturn-engine.md](../licenses/saturn-engine.md), which goes with each game.

**Assumptions about the hardware.** Where neither a manual nor a console settles a point, the engine takes one answer, counts each use, and the report names it (`hardware_assumptions`): a drawing asked for in the first line
after the vertical blank waits for the change of picture; a processor that reads an address the SH-2 reserves gets 0; a sound 68000 that meets an address nobody answers stands still until the game resets it (Tomb Raider starts it too early);
and a single byte written to a VDP2 register, which Sega's manual forbids, changes that half of it (Virtua Cop 2). Code a game runs from the VDP2's memory is always interpreted, and its instructions are counted apart (`vdp2_code`).
The light gun sees the beam in the dark places of the picture too, where a real one sees nothing (`light_gun_light`).
**A sound the engine cannot make never stops a game:** a voice with settings Sega's manual forbids stays silent, a copy by the sound chip's own DMA is not made, an address of the chip without a register reads 0. Each is counted
and named too, each under its own name (`sound_silent_voices`, `sound_dma_not_made`, `sound_unknown_registers`). What a player would hear: a silent voice is one instrument or effect missing; a copy not made leaves the voices or the echo with
their earlier settings, so a note, an effect or the echo may be missing or wrong until the game writes them itself; the rest of the sound goes on. None of the ten games played again for this asks for any of the three.
**Five answers in the picture are ours too**, where Sega's manual leaves a word out; they are not counted: the table of a window with its own edges on each line begins at the first line of the screen; an edge that starts past its end empties that line only;
a line colour read once a line holds for the whole line; a background with many colours, or one that may be reduced, takes the place of others only while it is on; and a reduction to a quarter with 256 colours, which
the manual forbids, takes it as one with 16 colours does. In Christmas NiGHTS and Clockwork Knight 2 a coloured column one dot wide shows at the left edge: both games write a window from 0 to 0, which is one dot.
**Not done, and used by none of the twenty-two discs looked at** (their first 73 seconds, one picture in 40): a background that may be reduced to a quarter has a map twice as tall on the console, its lower half made of another background's planes (VDP2 manual, 4.8, page 85). Here its own planes repeat from row 1,024 down.
The rule that a reduction hides another background (page 130) is done; none of those discs shows it at work either: Guardian Heroes and Bug Too! allow a reduction and turn those backgrounds off themselves.
**What can still freeze:** a game that waits for an answer of a sound 68000 that stands still keeps one picture on the screen. The report then has `sound_68000_lost` with `started_again: false`, and the log says that the game had NOT started it again; with `true`, the game took it up again and the cause
is elsewhere. The chip's noise is played as mstan wrote it: the manual gives its properties, not its generator.
One more is not counted, because every game meets it: **the time the CD drive takes to get to its place** before a data read, about 9 milliseconds (250,000 clocks). It is our choice, between the limits of two games; no manual read
here gives one and no console was measured. The data that follow come at once, much faster than a real drive's: loadings are shorter than on the console.
Another is **when the pads' state reaches the game**: from the end of the vertical blank on, as Sega's SMPC manual says, about 1 millisecond later. That millisecond is the engine's (the manual gives none), and the later moment
of a console that spaces the collections out (its `OPE` bit left at 0), close to the next blank, is not done.

**Corrected in 1.20.0: hits from far away in Virtua Fighter Remix.** The game works out its collisions in a program of the SCU's DSP, which writes the address of its next transfer while the one before still moves; the engine wiped that address at the end of the transfer. A body part was then
compared with another one's place, or with the middle of the ring. On three scripted fights 18 of 19 parts said to be touched were not, and 10 real touches were missed; after the correction (`76-dsp-next-address.patch`) 185 are touched, none wrongly, none missed, against the same geometry worked out
outside the engine. This is inferred: Sega's manual is silent about such a write, and what speaks for it is the game's own program and that geometry. Of the other games made so far only Sonic R and Quake use that processor on their route, and the programs they load there do not do this; those they may load later were not seen.

**A known difference: the caches of the two SH-2.** Native code reads the memory itself, where each processor of the console goes on with what its cache holds. It shows only where both use the same words at the same time. Virtua Fighter Remix does
(its 3D matrices), and a fighter vanished now and then; its second SH-2 has its own copy of those words, each line read again at its first use after the game empties it. That is close to the console, not the same, so it is a list by game (`retrorecomp/saturn_words.py`), and the
report of such a game names it (`sh2_own_words`). Eleven other games were counted with the interpreter, which has the caches: six have no such word; two have one or two reads; in Quake and PowerSlave the copy changed nothing worth it; Panzer Dragoon II Zwei
has one, in its drawing lists, and is on the list too: on 4,000 fields of the interpreter 936 differ without the cache, none with the copy.

Among the patches, four are mstan's own work (and in `71-line-windows.patch` the reading of the edges, `d855909a8` and `12d7712`), taken from later revisions of saturnllr with his permission: sprites whose corners lie past the range Sega documents (`47-vertex-range.patch`, his commit `48541a8`), byte accesses to the SCU's interrupt
registers (`57-byte-accesses.patch`, `e3d5988`), addresses that repeat every 128 MB (`58-address-mirrors.patch`, `ac88e78`), and the sound chip's noise with voices kept while their slot is programmed
(`69-noise-voices.patch`, `2699465` and `7c3205a`).

## 5. A conversion

1. The disc's header gives the first program and its address. The disc's other program files are placed where the game loads them.
2. A preparation run plays 6,400 fields (about 107 seconds of the console): the demo, then Start several times, then every button and direction in turn. It records the code the three processors execute.
   A disc whose menus that never passes may have a route of its own, reviewed by hand (`retrorecomp/saturn_routes.py`; Tomb Raider so far); the report names it.
3. That code is translated to C and compiled, with the player shell.
4. The game plays the same route again, without a window. Each address where it could not go back to native code is added, and the game is built again: three passes. **Up to four more passes** follow while a processor
   runs less than 99 % native, and each one only if the last pass gained at least 0.1 point on one of the two SH-2
   (on Radiant Silvergun the three passes this leaves out took about six minutes each and gained nothing). **Passes** set to 7 in Options, or `--passes 7`, asks for all of them.
5. A run in a hidden window checks that there is a picture, and that a quick state kept and loaded gives the same picture back.
6. The disc is put at the end of the game, and the finished file plays the route once more from it. It is refused when a processor counts another number of instructions than before, or when the pictures looked at (one in 16) or the sound are not the same.

What the route never reached is interpreted during play, and counted, and the native functions that called it wait for it (patch 41). The game comes back to native code at the next function it knows, at the head of a loop
that lasts (patch 40), or when the unknown code returns. The cases of a `switch` are compiled whole, also those the route never took, where the program's table has a bound the converter can read (patch 42).

**Interpreted instructions on that route**, by processor. Conversions of 25 to 29 December 2026; two of them, not marked « all 6,400 fields », by a version that checked the first 3,600 only:

| Game | Main SH-2 | Second SH-2 | Sound 68000 |
|---|---|---|---|
| Guardian Heroes (all 6,400 fields) | 0.04 % | 6 instructions | 0.23 % |
| Panzer Dragoon II Zwei (all 6,400 fields) | 0.03 % | 4 instructions | 0.02 % |
| Die Hard Arcade (all 6,400 fields) | 3 instructions | 0 | all of it: 90 million instructions (its driver is compiled since) |
| PowerSlave (all 6,400 fields) | 0.06 % | 0 | all of it: 342,280 instructions |
| Quake (all 6,400 fields) | 0.02 % | 0 | 0: an idle loop (below) |
| Radiant Silvergun | 14.5 % | 152 instructions | 0.27 % |
| Road Rash (all 6,400 fields) | 0.01 % | not used | 0 |
| Sega Rally Championship (all 6,400 fields) | 0.01 % | 0 | 0.01 % |
| Sonic R (all 6,400 fields) | 0.11 % | 0 | 0.02 % |
| Street Fighter Alpha 2 | 0.05 % | 20 instructions | 0.54 % |
| Virtua Fighter Remix (all 6,400 fields) | 15 instructions | 262 instructions | 0 |
| Virtual On: Cyber Troopers (all 6,400 fields) | 2.98 % | 20 instructions | 0 |

Sonic 3D Blast is not in the table: it has no conversion report yet.

These shares are of the route only: another level, or another character, can meet code the route never saw. The two DSPs are counted apart. Radiant Silvergun's first SH-2 stays at about 85 % native
whatever the number of passes; the cause is not known yet. Quake leaves the 68000 in a loop of two instructions that does nothing:
47.9 million instructions on the route, native in the conversion of 27 December.

## 6. The five measures

| Measure | What is known |
|---|---|
| Native code | the table above, on the conversion's own route; nothing is known of a whole game |
| CPU fidelity | not established. Both SH-2 agree with the engine's own interpreter wherever they were compared, stretch by stretch, on nine games (6 to 7 % of each route in a separate check, all of it on PowerSlave; a conversion compares less, and its report gives the share of each processor); the sound 68000 was held to its interpreter one instruction at a time on six, and that interpreter has no independent test vectors here ([CPU_SH2.md](CPU_SH2.md)). The figures are in the [qualification record](QUALIFICATION.md#sega-saturn-evidence-behind-its-column-29-december-2026) |
| Hardware fidelity | not established. Some scenes were compared with MAME 0.289; nothing was compared with a real Saturn, and the assumptions of section 4 are counted |
| Gameplay validation | the parts named in section 1, by scripts, and short play tests by the owner; no game to its end |
| Physical latency | not measured |

## 7. In the project

`retrorecomp/systems/sega_saturn.py` (the profile), `saturn.py`, `saturn_disc.py` and `saturn_tracks.py` (discs), `saturn_bios.py`, `saturn_engine.py` (the pinned engine and our patches), `saturn_title.py`,
`saturn_files.py` and `saturn_learned.py` (what is compiled), `saturn_build.py` and `saturn_conversion.py`; `native/saturn_machine/` (the player shell, the disc the game holds, the patches) and
`native/hostkit/adapters/rrhk_saturn.c`. Tests: `tests/test_saturn_*.py`; `tools/saturn_disc_selftest.py` holds our disc reader against the engine's;
`tools/saturn_engine_selftest.py` builds the engine with our patches and runs its own tests, those the patches add among them.
