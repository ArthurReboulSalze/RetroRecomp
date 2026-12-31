# Philips CD-i

Status: **supported** from 13 December 2026, on the owner's acceptance; in development since 2 December 2026. The converter makes a game from a CD-i disc and the player's own
player ROM, with its window, saves, quick states, multiplayer and report. What is proved and what is not is in section 6.

## What "supported" means here

- **What converts**: a base-player CD-i disc (CHD, or CUE with BIN, raw sectors) with a CD-i 220 F2 or CD-i 200 player ROM. Eight discs were converted, none dropped.
- **Played by a person**: Hotel Mario (France) and Lemmings (Europe), by the owner, on pad, stick and mouse.
- **Reach play on scripted routes, not played by a person**: CD-i Pinball, Link: The Faces of Evil, Rise of the Robots, Tetris, Zelda's Adventure, Burn:Cycle. They may still have faults only a player sees.
- **Discs with films**: a disc that needs the Digital Video cartridge asks for the player's own cartridge ROM (section 3); two such discs were tried with it, and their films play. Without it, the disc shows its own message and stops; the conversion says so when it reads the disc.
- **Not accepted**: CD-i Ready discs, CD-i Bridge discs (Video CD, Photo CD) and plain ISO dumps.
- **Games on several discs**: one row, one game holding **every disc**; « Change disc » (N, or the in-game menu) puts the next one in, and a reset starts the disc then in (section 2). The 7th Guest, on two discs, also needs the Digital Video cartridge; it was not tried with one.
- **Known limits**: one player's pointer (a two-player game that needs the second controller cannot be played by two); no keyboard; NTSC runs about 0.7 % slow; code not seen on the conversion's routes
  runs on the counted interpreter (0.00 to 1.39 % on another route of 9,000 fields); no path sharing; speed and latency are not measured. On Linux, three discs were converted on
  Debian 13 (WSL) with the traces of Windows; no game was played there.
- **Qualification**: the `cdi` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list): every gate is met but the hardware proof (G11, partial: MAME only); no path is
  shared (G16).

## 1. The machine

- **A base Mono-I player** (Philips CD-i 220 F2, Magnavox CD-i 200): the SCC68070, its on-chip devices, the MCD212 video, the CDIC (the drive, the
  ADPCM sound), the slave processor (the pointer, the panel) and 8 KiB of battery memory with a clock. It is
  [cdiPC](https://github.com/vs-sr-dev/cdipc) (MIT, Samuele Voltan) at the revision pinned in `retrorecomp/cdi_engine.py`, fetched when it is needed
  and compiled from an adapted copy ([licence](../licenses/cdipc.md)). Our replacements take the host's clock and the floating-point mixing out
  of it; each must find its text exactly once, or the conversion stops.
- **Your own player ROM**, checked by its hash and never shipped (`retrorecomp/cdi_rom.py`). It holds CD-RTOS, the CD-i's operating system, and no free
  replacement is known. A file, a folder or a ZIP such as `cdimono1.zip` is accepted; a ZIP is searched by the hash of its members.
- **Nothing of CD-RTOS is replaced.** The player's own system boots, its menu appears, and the disc is started by a press on its PLAY CD-I button
  (`cdi_conversion.PLAY`), the same for every disc and both ROMs. That press belongs to the conversion's routes; a player sees the real menu and presses PLAY CD-I.
- **The sound decoder says when it is idle** (bit 0 of the CD interface's audio control register). The pinned engine never did, so CD-RTOS started every
  sound effect by its fallback, with a 20 ms timer that the first interrupt deletes. When that interrupt fell while the kernel was putting the timer back, its list of
  timers closed on itself and the player stopped for good: Zelda's Adventure after 49 seconds and Pinball after 81, on a scripted route. The replacement is ours; the
  fact is from MAME's `cdicdic.cpp`, and the driver in the 220 F2 ROM reads that bit before each sound map.
- **A stopped read takes its interrupt back.** The CD driver looks at the « sector in » register only while the data buffer register says that a read is on. The pinned
  engine kept the interrupt of the last sector when the driver stopped the read, so the processor served it for ever: in Link: The Faces of Evil a press in the first 90 fields of a
  film froze the player. The replacement is ours; the fact is from MAME's `cdicdic.cpp`. The conversion now names a route whose picture and sound both end long before it.
- **When a title ends, the player resets itself** and its menu comes back, as CD-RTOS asks the slave processor (command 8A). The pinned engine ignored
  that command and the machine stopped for good after a game over; the replacement is ours, the fact is from MAME's `cdislavehle.cpp`.
- **A change of disc while the game runs** (the tray out and in again, by the game's own eject or by « Change disc »). The disc status (B0) now carries bit 6 of
  its disc byte from the first tray closing on, which makes the CD driver ask for the disc base (B1) as the 220 F2's own driver does (42d41c to 42d42e); without
  it the driver waited for ever for a base it had never asked for. And the first read after a change starts on the data buffer after the last sector's, as the
  drive's own alternation does: the driver reads the other buffer when two sectors in a row have the same turn, and the file system refused the new disc's label
  (E$BTyp). The replacements are ours; the driver's side of both is read in the driver's own code, and MAME's `cdislavehle.cpp` and `cdicdic.cpp` do neither (MAME
  models no tray and no change of disc). A game that never changes disc runs as before.
  **The drawer a game opens** (Creature Shock opens it itself when it asks for disc 2) is pushed back by the player's next press, with the disc still in:
  « Change disc » puts the other one in first. Without it, Play on the prompt left the game waiting for the drawer for ever (a black screen); now the game finds
  the wrong disc and asks again. Only for a game of several discs. While the drawer closes, its status stays « open » (the driver took « busy » for ready).
  **Known limit**: a disc changed while the game is loading leaves it on its loading screen; change it when the game asks.

| Player ROM (512 KiB) | SHA-1 | |
|---|---|---|
| Philips CD-i 220 F2 (PAL) | `53360a1f21ddac952e95306ced64186a3fc0b93e` | accepted; the eight discs of section 6 |
| Magnavox CD-i 200 (NTSC) | `d961de803c89b3d1902d656ceb9ce7c02dccb40a` | accepted; Hotel Mario's introduction |
| Philips CD-i 220, an image with no player menu | `5d757ab46b8c8fc36361555d978d7af768342d47` | refused |
| Philips CD-i 490 (two images) | `c9bf3c4c7e4fe5cbec3fe3fc993c77a4522ca547`, `f71be031a5dfa837de225081b2ddc8dcb74a0552` | refused: a player with other chips |

## 2. Discs

Read in place and never changed: a **CHD**, or a **CUE sheet** with its BIN files (also kept together in one ZIP, unpacked into `datas/unzipped-discs`), in raw 2,352-byte sectors. A disc is recognised by what it holds, never
by its extension: the label in sector 16 (`CD-I `, system `CD-RTOS`), which names the application the player starts. `retrorecomp/cdi_disc.py` reads the
label and the directories of the Green Book on top of the converter's common disc readers (`psx_disc`, `cd_chd`).

A sheet that names its tracks `CDI/2352` (Redump's CD-i sheets do) is read as the Mode 2 sectors it holds.

**Games on several discs.** Discs of one folder named « (Disc 1) », « (Disc 2) » (or « (Disc 1 of 2) ») are one entry when the game on them is a CD-i
game: a playlist written under `datas/cdi-sets` (the files stay where they are). A player's own M3U of CD-i discs is read the same way.

- **Every disc goes into the game.** It starts with disc 1 in the drive. « Change disc » (N, or the in-game menu, the same way as on the other disc
  machines) opens the tray, puts the next disc in and closes it; a reset then boots the disc that is in. A second disc that is another game (a
  two-game set) is played that way, and so is a soundtrack disc, which the player's own menu plays as a music CD. In a multiplayer match the disc is
  not changed.
- **What the conversion checks.** Each further disc that is a CD-i disc has a route of its own, started with it in the drive. On the finished program,
  for every further disc, the tray goes out and in with that disc, then a reset gives, field for field, the run started with it (nothing is pressed
  before the reset, and the check blanks the battery memory there). **What it does not check**: a game that asks for disc 2 while it runs. No such
  disc that runs without the Digital Video cartridge has been in hand.
- **One set, one edition**: a group in parentheses after the disc number (a region, a revision) is part of the name, so two editions are never merged;
  in square brackets only a dump code (`[a]`, `[h]`...) is, not what TOSEC writes there about each disc. A lone « I » is read as a Roman numeral, not
  as a ninth disc; a label naming the disc, such as « (Game Disc) », does not split a set.
- **The first disc decides**: the game starts from it. A later disc that cannot be read (a missing BIN, a dump without its sub-headers) is left out of
  the game, and named with the reason in the queue, the conversion's log and its report (`disc.set.left_out`). If the first disc cannot be converted
  and no other can, the set is one refused row with its reason.
- **Each file stays its own row** when a disc of the set is another machine's (it holds data and no CD-i program), or when the first disc is one the
  player cannot start from (a music CD, or a CD-i disc that cannot be converted while a later one can).
- A player's own M3U of **another machine's** CUE or CHD files takes nothing out of the queue: those discs are listed as before.

**An audio CD** (audio tracks only, no data) that is no part of a game is listed as « Audio CD », with no game on it and not converted, never as
an unknown system. This is the same for every disc machine.

Refused, with the reason, on a row that says « Philips CD-i » (never « Unknown system »):

- a dump of 2,048-byte sectors (a plain ISO): the CD-i interleaves sound, pictures and data, told apart by the sub-header of each sector, which such a
  dump has lost;
- a CD-i Bridge disc (Video CD, Photo CD): its CD-i program only plays the film or the pictures;
- a CD-i Ready disc (the program in the pregap of the first audio track), recognised by the label in that pregap. Tried on an authored disc only;
- a disc with the CD-i's label and another system name than CD-RTOS: none has been in hand.

## 3. What is left out, and why

- **The Digital Video cartridge** (MPEG films): built, tried on two real discs so far (below). A game whose disc holds MPEG video is built with the
  engine's model of the cartridge and its MPEG-1 decoders (`retrorecomp/cdi_dvc.py`) when the player's own cartridge ROM (`vmpega.rom` or MAME's
  `cdi490a.zip`, 128 KiB of drivers, never shipped) is set in Options (« Find firmware in a folder… » and the BIOS tree find it by its
  checksum) or lies beside the player ROM; without it, as before. Adding it converts again only the games whose discs hold MPEG video
  (read whole once per disc to know it, remembered in `datas/cdi-video.json`). A disc that
  needs it starts and shows its own message. Nothing in the label says so, but the sectors do (Form 2 MPEG video or sound): the conversion reads them,
  says it in its log and lists the discs in its report (`digital_video_discs`), and converts anyway. The report also names the missing hardware
  (`missing_hardware`), which the window says on the game's row (« Ready · needs Digital Video ») and in « My games ».
  **Creature Shock** (Europe, two discs, the player's own dumps, the real cartridge ROM) converts: its Philips logos, loading screen, introduction
  films with their sound, title menu, options, mission screen and the action level play; every route matches the interpreted reference (code run
  from the cartridge's own RAM and ROM is translated like the player's; the share still interpreted was 14 % in the first 3,800 fields and 1 to 3 %
  after, per CPU in the report); a quick state taken during a film loads in a new process to the same pictures, sound and memory; « Resume last
  session » brings the game back where it was. The mission that asks for disc 2 from disc 1 goes on: the game opens the tray, « Change disc » puts disc 2 in,
  Play on its prompt starts the disc 2 films (the freeze of this step was in the player's change of disc, above; the interpreted reference had it too).
  **Playboy's Complete Massage**: its films stopped after a second and the disc's own « your disc is dirty or damaged » showed. It starts a film, stops
  it and starts it again; the engine kept the four pictures decoded and never shown, its decoder took nothing more and the CD play ended. A play after a
  stop now drops them (`cdi_dvc.py`); the introduction and a chapter's film then play. No MAME reference: MAME 0.289 emulates no Digital Video cartridge.
  A conversion's checks do not catch such a case: they compare the game with the interpreted machine, which fails the same way.
  This says nothing about gameplay validation, hardware fidelity (the decoders are ours, not the chips' microcode) or physical latency. The
  warning above stays until a game is proved from its first disc to the end.
- **CD-i Ready** discs are refused (section 2): none has been in hand. No disc with CD audio was read.
- The second controller, the keyboard, audio CDs in the player's menu and the other player boards.

## 4. The game

| | |
|---|---|
| Controls | one player: the pointer and its two buttons. The mouse (captured while the game plays, a middle click releases it), the arrows or a pad's directions (the stick pushed to the end: 14 units of 768 a field from the first one, so that a game reading the pointer's travel, as Hotel Mario's menu does at one step per 50 units, answers them as it answers the stick) and the left stick (nothing inside the threshold every machine uses, half its travel: a stick at rest never moves the pointer; then up to 14 as far as it is pushed) all move the same pointer; S and D, or A and B of a pad, are buttons 1 and 2, as the mouse's left and right buttons. A pad's gyro or touchpad can move it too, once turned on in F2. A disc whose controls cannot be guessed has two lines of its own on the F1 page (`cdi_build.HELP`, keyed by the disc's digest: Hotel Mario, button 1 jumps, button 2 shuts a door, up takes a lift) |
| Where the pointer is | the machine keeps it: some games put it back in the middle, so a hand's movement is added to where it is |
| Saves | the player's 8 KiB of battery memory, beside the game (`datas/saves`), without the clock's eight registers: the clock starts from the PC's local date. It holds the player's own settings too, so each game has its own player |
| Quick states | F8 and F9, the 16-bit family's file (machine number 13): the same discs, player ROM, engine and machine sources; the disc that was in comes back with the state |
| Picture | up to 768 x 560 (two pixels per line of a field); PAL pixels are shown square (they are within 2 %), NTSC ones 13/16 as wide as tall |
| Sound | 44.1 kHz stereo; the CD interface gives samples only while it plays, the silence between is added so that the stream is continuous |
| PAL or NTSC | PAL by default, NTSC on request (`standard_override`); the engine runs both from the PAL crystal, so NTSC is about 0.7 % slow (section 7) |
| Options | in the converter's Options, page Philips CD-i: **your player ROM** (a file, a ZIP or a folder), which « Find firmware in a folder… » finds too; without it the conversion stops and says so. Optionally your **Digital Video cartridge ROM** (section 3). PAL or NTSC is the video timing of the conversion list. Nothing else |
| The disc | every disc of the game, held after its program (the neutral disc pack, `retrorecomp/disc_pack.py`), in blocks of eight sectors each compressed with zstd, decoded as the drive reads them; the program itself is published as built, uncompressed |

The rest is the common shell: filters and CRT looks, speed and fast forward, display sync, autofire on the two buttons, per-game preferences, cover and icon.

**Multiplayer**: shared controls, up to four seats on the one pointer, together or in turns, on the rollback tier. The adapter gives its snapshots (the whole
machine, about 2.9 MB), a digest that has no host-dependent part, the battery memory of the host and the pointer of the match; the host's mouse moves it for
everyone. Proved on 2 December 2026 on one PC, hidden, with `tools/netplay_game_smoke.py` and Hotel Mario (an interpreted build of the machine): two seats over 5,000 fields (30 ms,
10 ms of jitter, 2 % of packets lost, 58 corrections, the controls handed over at field 2,500), four seats over 2,400 fields, the delay tier, the match's state saved and
loaded back, and a restart for everyone. Every digest was equal, and pictures taken in both copies show the game being played. The converted Hotel Mario then passed the
first of these matches too (5,000 fields, 65 corrections). Not played on two PCs. The second controller of
a real player is not modelled, so a two-player game that needs it is not playable by two.

**The player's own hints** (F12): while the recorder is on, the game keeps the instructions its interpreter ran, at most 4,096 different ones, and writes them beside itself when it
ends. The next conversion of the same disc builds a native step for each. An instruction is known by its words and never by an address, since CD-RTOS loads code wherever it has room; the record
has the Amiga's number 22 in this machine's own files, which no other machine reads. They are build hints only: never counted as seen by a route, never shared, and a row that is not one whole
instruction is left out. They make no translated region: a region needs more code than a record holds. Proved on 3 December 2026 with Lemmings on a route of 9,000 fields the game was not made from:
143 instructions interpreted (35 different) before, none after the next conversion, the trace equal to the interpreted run both times; a damaged file, a cut one, another machine's and another
disc's are refused. Nothing is recorded in frames a match runs again.

**When a pad does not move the pointer as it should**, start the game with the environment variable `RETRORECOMP_INPUT_LOG=<file>`: for its first 90 seconds it writes there what the pad gives, what
reaches the pointer and where the pointer went. Nothing is written without it, nor in a match.

**Left out today**: path sharing (what a disc's players would exchange is code of the disc, and no measure says what it would save); light guns (the CD-i's Peacekeeper is a pointer none of
the panel uses).

## 5. The native code

Two tiers and a fallback, **counted apart in the report and never added to make one figure of translation**.

**1. Translated regions** (`retrorecomp/cdi_translate.py`, `native/cdi_machine/cdi_regions.*`). The code of the game and of CD-RTOS that the conversion's routes came to, written in C from the
pinned machine's own semantics (cdiPC, MIT) and the clock table it holds: our own generator, no file of another machine, no code of another project. A region is a run of at most 48 words: flags
in C locals that the compiler drops when nothing reads them, direct branches as gotos, loops inside the region.

- **Found by content, never by address**, and compared whole with the memory each time it is entered: code loaded elsewhere, loaded later or changed runs its own region or none.
- **Between two events only**: a region runs when the next video line, timer, serial byte or end of the slice is far enough for it to finish its stretch, so the clock is the machine's at
  each event. A region is left, before the instruction, when the next stretch might not fit, when an operand is not plain RAM or ROM, and when the machine would fault; after it,
  when a store changed the region's own bytes.
- **Not translated**: what changes the status register's high byte, TRAP, RTE, STOP, RESET, CHK, MOVE USP, MOVEP, TRAPV, RTR, the decimal instructions, and the code no route came to.
- **Each translated opcode is compared with the machine's own handler** by `tools/cdi_translate_selftest.py`, without a ROM: 42,686 opcodes on 2,167,947 random states (registers, flags, modes,
  operands at the ends of a bank, odd, in a device), 0 different in registers, flags, program counter, clocks or bytes written. It first makes four translations wrong on purpose and must find
  them. A game built with the same check undid and replayed 39 million instructions of Hotel Mario's two routes one at a time: no difference.

**2. Native steps**: one C function for one distinct instruction, cdiPC's **own handler of that instruction, specialised**, with all its words fixed, as the PlayStation's steps hold its core's
handlers. They run what a region leaves, one instruction at a time, guarded by the words in memory at that moment. Two sources: the instructions the routes ran, and **static
candidates** (`retrorecomp/cdi_static.py`), the code of the OS-9 modules of the ROM and of the disc followed from their entry points. Nothing ran a candidate; a wrong one is a step that never runs.
`retrorecomp/cdi_codegen.py` makes the handlers' text from the pinned `m68k.c` by counted replacements.

**3. The engine's interpreter**, for an instruction that has neither: counted, and shown.

The chips stay the engine's C code. None of this says anything about a real SCC68070: the reference is the machine's interpreter, and speed is not measured yet.

**Five rules of the search for code.** Four come from the scc68070 profile of mstan/m68k-recomp-core at `e6673d7` (MIT, [notice](../licenses/m68k-recomp-core-scc68070.md)), written again on our
walk: the callback registered with F$IRQ, the place an OS-9 library call comes back to, the call through a constant in a register, the run of branches behind an indexed jump.
The fifth, the table of offsets behind an indexed jump, is ours. On seven discs they add 551 to 1,671 distinct instructions each, of which a route ran 87 to 308.

**What the static candidates change**, on Hotel Mario and a route of 8,300 fields the steps were not made from: with the instructions of a 1,800-field
route alone, 4,107,924 of 55,047,566 instructions were interpreted (7.5 %); with the candidates, 678,332 (1.2 %). What remains is code the game loads from
real-time sectors, outside any module (compiled sprites), which only a route that reaches it can show.

## 6. The five measures, and what was checked on 2 December 2026

Kept apart, as everywhere. **Native code**: the shares below, on scripted routes only. **CPU fidelity**, **hardware fidelity**, **gameplay validation** and
**physical latency**: not measured. The checks say that the machine runs, repeats itself and gives the same run with and without its native steps, not that it
equals a player. The engine's public history is one week long, and its wait states are its author's estimates.

**What every conversion does.** Two routes of 3,600 fields (PLAY CD-I then nothing; PLAY CD-I then a pointer walk whose seed is the disc's) run first with every
instruction interpreted, then on the native build, then on the delivered file. CPU, RAM, picture and sound must be equal on every field. A machine whose memory no longer changes at the end of a route is refused: it has stopped for good, and the reference
stops at the same place, so equality cannot show it. F8 in one process
and F9 in a new one must continue the same timeline, thirteen damaged states are refused, and the battery memory survives a process while damaged files are set aside.

**The panel of eight**, each converted from an empty library at the standard level (PAL, 220 F2 ROM, 3 December 2026), all eight kept, none refused. On the two routes of each game nothing was
interpreted and every field equalled the interpreted run. Three counts, never added:

| Disc | Program | Regions | Native steps | `attract`: translated + specialised steps | `play`: translated + specialised steps | Interpreted |
|---|---:|---:|---:|---:|---:|---:|
| Burn:Cycle | 18.1 MB | 3,492 | 22,582 | 23,492,114 + 5,675,682 | 20,226,457 + 4,575,333 | 0 |
| CD-i Pinball (World) | 20.4 MB | 3,123 | 30,681 | 18,997,106 + 4,461,554 | 17,367,724 + 3,786,378 | 0 |
| Hotel Mario (France) | 19.1 MB | 3,593 | 24,397 | 19,846,328 + 4,635,208 | 18,318,494 + 3,845,892 | 0 |
| Lemmings (Europe) | 16.4 MB | 2,595 | 23,621 | 22,722,458 + 5,238,144 | 26,475,462 + 4,928,850 | 0 |
| Link: The Faces of Evil (France) | 19.3 MB | 4,262 | 23,075 | 21,006,576 + 5,359,596 | 22,047,365 + 5,437,138 | 0 |
| Rise of the Robots (Europe) | 14.4 MB | 2,220 | 20,486 | 22,979,319 + 5,508,543 | 20,694,174 + 5,707,786 | 0 |
| Tetris (USA, Europe) | 16.2 MB | 2,977 | 21,022 | 23,499,060 + 4,673,258 | 24,794,398 + 5,078,071 | 0 |
| Zelda's Adventure (Europe) | 18.9 MB | 3,271 | 23,803 | 7,313,559 + 1,686,247 | 19,565,811 + 4,254,692 | 0 |

The program is the executable without its disc. The target of 20 MB was set for Hotel Mario; Pinball is above it, the only one.

Then each delivered file played **a route of 9,000 fields it was not made from** (another seed), again equal to its interpreted run on every field:

| Disc | Translated | Specialised steps | Interpreted | What the pictures show |
|---|---:|---:|---:|---|
| Burn:Cycle | 63,093,205 (81.8 %) | 14,022,245 (18.2 %) | 13,412 (0.02 %) | title, new game, a game over, the credits, the player's menu and back, the film |
| CD-i Pinball (World) | 53,131,021 (79.8 %) | 13,388,566 (20.1 %) | 31,159 (0.05 %) | the Cyber table: balls launched, played and lost, the high scores, a second game |
| Hotel Mario (France) | 55,714,454 (81.7 %) | 12,333,041 (18.1 %) | 113,547 (0.17 %) | the first stage played, all lives lost, a second game |
| Lemmings (Europe) | 40,075,702 (82.0 %) | 8,789,563 (18.0 %) | 143 (0.00 %) | the title only, then the player's own menu: the walk left the game |
| Link: The Faces of Evil (France) | 58,301,304 (77.1 %) | 16,274,935 (21.5 %) | 1,049,581 (1.39 %) | two places played, fights and deaths, the map |
| Rise of the Robots (Europe) | 58,491,091 (74.6 %) | 19,833,309 (25.3 %) | 41,840 (0.05 %) | two rounds fought and lost, a pause, the end film |
| Tetris (USA, Europe) | 68,683,698 (82.6 %) | 14,248,649 (17.1 %) | 182,768 (0.22 %) | a whole game, the high scores, a second game |
| Zelda's Adventure (Europe) | 33,267,506 (82.1 %) | 7,255,925 (17.9 %) | 0 (0.00 %) | 12,000 fields with its opening: a game created and entered, its first screen and the inventory; the walk hardly moves |

These shares describe one random walk each and nothing else: a walk that leaves the game early says little about it (Lemmings). What is left in Link was, when it was looked at on 2 December, code in real-time sectors, outside any module.
The walk holds a button for 70 to 140 fields one time in eight, which launches Pinball's balls. Zelda's Adventure has an opening of nine presses that creates a game and enters it: the conversion's
routes use it, and so does its row here, since the same walk without it stays on the page that asks for a name (9,000 fields, nothing interpreted, which says nothing).

**The disc inside the game** (3 December 2026). Every sector is kept, in blocks of eight compressed on their own (zstd 1.5.7, level 12; FLAC for a CD audio track); a block that does not get smaller is held as it is. Hotel Mario 367 to 132 MB, Burn:Cycle 730 to 511 MB, Lemmings 137 to 37 MB. The game
keeps its last four decoded blocks, outside the machine's state, and checks each block when it decodes it. At the drive's speed a field reads 1.5 sectors, so a block is decoded every five or six fields:
a count, not a timing. A damaged block makes its sectors unreadable and the game says once that its file is damaged; a run without a window fails with that reason. A game whose file is cut does not start, and says
why. A conversion stopped while it writes leaves only a `.partial` file in its own build folder, removed when it starts again. The converter needs the free space of the whole disc before it starts writing. The converter takes that release from its Python (3.14, Windows) or, on Linux where it is built with 3.13, from the libzstd of Pillow's wheel or of the system: a disc gives the same file on both (13 December 2026). Where neither has it, the disc is held as it is and the conversion's messages and report say so; the game reads both forms.

**Runs side by side.** The routes of a phase need nothing from each other: the reference runs, the native runs and the replays of the delivered file start together, as many as the PC's common
budget gives (`delivery_evidence.replay_routes`, `core_budget.workers`), and so do the quick-state and battery-memory checks. What they learned is folded in the order of the routes afterwards.
Rise of the Robots converted at the standard level by the serial converter and by this one, in the same folder emptied in between (3 December 2026, Windows, one pass, two routes): the 214 files kept
(sources, traces, counters, states, program, game with its disc) have the same bytes, and the report differs only by its dates and durations. No timing in quiet was made.

**No machine stops any more.** On 2 December seven discs (all but Burn:Cycle), fully interpreted, played three more routes of 9,000 fields (21 runs): the memory was still changing on the last field of each, and was never
still for more than two fields. Before the sound decoder's idle bit (section 1), two of seven had stopped on one such route.

**Debian 13 (WSL, headless, GCC)**: the self-test of the translated opcodes gives the same counts as on Windows (42,686 opcodes, 2,167,947 states, 0 different, four wrong translations
found), and Hotel Mario, Zelda's Adventure and Pinball converted there give the same traces as on Windows, byte for byte, on both routes. No game was played there.

**The window**, hidden and with a software renderer: 1,500 fields in 29.95 seconds, 50.08 a second. At the time no one had played a game at a window (the owner has since); no frame cost was measured.

**Before the conversion loop existed**, a probe without a window ran seven discs of the maintainer's library (Hotel Mario, Link: The Faces of Evil, Zelda's Adventure, Tetris,
Lemmings, Pinball, Rise of the Robots) for 4,500 or 6,000 fields each: 224 million instructions ran natively and none was interpreted, with steps made from the same
runs, and every field equalled the interpreted run. The count can count: Hotel Mario's steps alone, on 1,500 fields of Zelda's Adventure, left 477,024 of 5,693,990
instructions to the interpreter, the run still equal. A step made wrong on purpose changes the trace.

- **None of the seven asked for the Digital Video cartridge**. MAME's list says Rise of the Robots needs it; its menus, introduction and fights ran without it. Playboy's Complete Massage needs it: without the cartridge's ROM it shows its own message and stops there.
- The clock chip's calendar equals Python's on 67,101 dates from 1970 to 2099.
- The readers: of ten CHD discs, nine are recognised and the tenth, a Video CD, is refused with its reason; Burn:Cycle's CUE sheet is read too. All eleven have one track.

**The CPU against independent vectors** (13 December 2026, `tools/cdi_vector_selftest.py`, no ROM): the core the conversion compiles ran the 6,764 pinned SingleStepTests/m68000
vectors of the repository (MIT, generated with MAME, not recorded from hardware: shifts, prefetch, exceptions and instruction groups). As a 68000 it passes all 6,764. As the SCC68070, what
the games run, 5,452 are identical, 48 RTE end 2 bytes higher (the SCC68070 also takes a format word), and 1,264 that end in an exception are counted apart, because it stacks a format word
and, for an address error, a longer frame than a 68000: those frames are **not** covered by vectors. Cycle counts are not compared (the machine counts the SCC68070's from Philips' tables).

**The machine against MAME 0.289** (13 December 2026, `cdimono1` with the same 220 F2 ROM, as a private reference, no disc; MAME is not shipped or linked). The RAM writes from reset, byte by byte and
grouped per instruction, agree for the first 1,275 writing instructions (11,764 bytes). Then they part on purpose of the ROM's own test: it jumps to an odd address and measures the frame the address
error stacked to tell the processor. Ours stacks the 34 bytes of the SCC68070's long frame and the ROM answers « 70 »; MAME stacks 28 bytes and the ROM takes another path, so the comparison stops
there. The player's menu screen is identical pixel for pixel (99.25 %) except the pointer and the two buttons that show a disc, which MAME's drive reports and ours, without a disc, does not.
This is another emulator, not a CD-i: **no hardware was used** (gate G11 stays partial).

## 7. Known gaps of the machine

Each needs its own replacement with its evidence, and none has one yet: the NTSC crystal (30.2098 MHz; the engine uses 30 MHz for both standards); sectors that are not
Mode 2 given to a read that asks for Mode 2; the table of contents type of a CD-i Ready disc; the priority of the mattes; commands of the slave processor that get no
answer; and the ranges of addresses that raise a bus error, the riskiest.

## 8. Where the code is

The engine's pin and those of the other sources are in [UPSTREAMS.md](UPSTREAMS.md#the-pins). Licences: [cdiPC](../licenses/cdipc.md) (MIT), the disc's
[zstd and FLAC decoders](../licenses/disc-decoders.md), and the [SCC68070 profile](../licenses/m68k-recomp-core-scc68070.md) whose rules the search for code follows. Nothing of MAME is in a game.

| File | Role |
|---|---|
| `retrorecomp/systems/philips_cdi.py` | the profile |
| `retrorecomp/cdi_disc.py`, `cdi_rom.py`, `cdi.py` | the disc label and directories; the table of player ROMs; the input and its identity |
| `retrorecomp/cdi_engine.py`, `cdi_dvc.py` | the pinned engine and the replacements of its copy; the Digital Video cartridge's files |
| `retrorecomp/cdi_translate.py`, `cdi_codegen.py`, `cdi_static.py` | the translated regions; the native steps; the candidates of the OS-9 modules |
| `retrorecomp/cdi_build.py`, `cdi_conversion.py` | the project of a game; the routes, the comparison with the reference, the checks, the report |
| `retrorecomp/disc_pack.py`, `native/disc_pack.c` | the discs a game holds, a format shared with the machines that join it |
| `native/cdi_machine/` | the dispatch of the regions (`cdi_regions.*`), the game's program (`cdi_game.c`), our disc provider, the empty cartridge slot or the cartridge's states (`cdi_dvc_*`), the clock, the gain table, the search of the steps, the machine's state |
| `native/hostkit/adapters/rrhk_cdi.c` | the machine on the common player shell |
| `tests/test_cdi_*.py`, `tests/test_disc_pack.py`, `tools/disc_pack_selftest.py`, `tools/cdi_translate_selftest.py` | authored discs, ROM tables, routes, modules and packs; no commercial byte |

The game's identity is the digest of the disc's raw sectors, so a CHD and the CUE/BIN set it was made from are one game; a game on several discs has a digest of all of theirs, in order. The player ROM is part of what an
export depends on (its hash), not of the game.
