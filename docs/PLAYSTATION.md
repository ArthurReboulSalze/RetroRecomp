# Sony PlayStation

The PlayStation profile is **supported** since 1.7.6, on the owner's decision of 15 November 2026 after his play test (open as
experimental in 1.7.1; [section 8](#8-the-exit-from-the-experimental-status-15-november-2026-supported-from-176)). A conversion
makes a playable game whose R3000A code, as far as the conversion saw it run, is **native steps**; the rest runs on the machine's
interpreter and is counted and reported. This page says what it converts, how, and what it does not claim. The five measures
stay separate: native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency.

**What "native" means here.** The game runs on a complete emulator core inside the executable, Beetle PSX, with its machine, its chips and their timing. Only the R3000A
instructions that the conversion saw running become native steps, and each step holds the core's own instruction handlers, expanded with the word fixed, behind a guard: it is not a standalone translation of the
game. The GTE, the GPU, the SPU and the CD-ROM controller stay the core's own code. So the native share below measures how much CPU code avoids the core's interpreter; it cannot be
compared with the figures of a machine whose game code is translated, and it says nothing about hardware fidelity. See [ARCHITECTURE.md](ARCHITECTURE.md#machines-that-run-on-an-emulator-core).

## 1. What is converted

- **Discs as the player gives them**, read in place and never changed: a PS1 Classics EBOOT (`.pbp`, one to five discs), a CUE
  sheet with its BIN files (one file for the disc or one per track), a CloneCD image (`.ccd` + `.img` + `.sub`), a CHD image
  (`.chd`, see below), a bare raw image (`.bin`, `.img`) or an ISO (`.iso`, 2,048-byte sectors: such a dump holds the file system
  only, so a game's films, XA sound and CD audio are missing from it, and the log and the report say so; until 1.20.0 such a dump opened the console's CD player and never
  started the game). A multi-disc game is one EBOOT holding its discs (an `.m3u` playlist of discs is read too: it goes to the PlayStation by its first file, see [FORMATS.md](FORMATS.md)).
  Since 1.20.0 the discs of one game kept as separate files are one game too: files of one folder named with the same title and a disc number
  (« (Disc 1) », « (Disc 1 of 2) », « (CD 1) », « (Disque 1) », « (1 of 2) », or « - Disc 1 », « CD1 » at the end of the name), each a CUE sheet,
  a CloneCD sheet, a CHD, an image, an EBOOT of one disc or a ZIP of one disc, become one row, a playlist written under `datas/psx-sets`
  (`rom_sources.disk_sets`, the profile's `disk_set`). It holds every disc and has the identity of the same discs in a player's own playlist, which
  wins when it is there. Every disc is checked first (`psx.claims_set`): one that is not a PlayStation disc, an EBOOT of several discs, or discs of
  two regions leave each file on its own row, as before. A region or a version in the name (« (USA) », « (Rev 1) ») is part of the title, so two
  editions side by side are two games. A missing disc is said in one log line and the discs found are converted. A disc dropped alone brings the
  others of its folder; a queue saved by 1.15.6 with the discs as separate rows comes back as one (`ui_bridge.regrouped`). A signed EBOOT from the PlayStation Store is refused (decrypting it would
  circumvent its protection).
- **A game converted one exe per disc before 1.20.0** (« Game.exe », « Game (2).exe »): its discs grouped are a new game, and the earlier exes are
  found by their reports (each disc alone has the identity the report's `rom.disc_games` lists; `earlier_exports.py`). The row's menu offers
  « Old exes, one per disc » › Keep both (default: the new game gets a name of its own) or Replace disc 1's exe: that exe, its report folder and its
  settings are removed (to the Recycle Bin, for good on a network or removable drive, which the log says) once the new game is in place
  under its name (a publication that fails gives disc 1 its name back); when the exe is being played or not the converter's own, the new game
  keeps a name of its own and the log says why. The choice stays in the saved queue. Remove keeps Delete game's guards (no line, update or
  scan running, the game not being played). After the line, the disc exes still there are asked about once: Remove or Keep (default); Remove works like Delete game (to the
  Recycle Bin, for good on a network or removable drive, which the question says). Saves are
  never removed. The new game's memory card is made from the disc exes' cards at its first delivery (`psx_cards.carry`: a save on both cards goes in
  once, the newer copy wins, what does not fit stays in its old card and the log names it); the old cards are only read, and a card the new game
  already has is never written over. In Compiled Games and the gamelist a disc exe beside its whole game reads « (Disc 2 of 2) ». In a multiplayer
  room, discs grouped otherwise on the two sides give « other version » (identity rules); when the host has the whole game and the guest only the
  disc exes, that is found by the machine, the title and a numbered disc name, because no disc identity travels in the room (lobby 8).
- **An EBOOT made by a PSP tool** may carry a table of contents of its own, the same on every disc (one data track, lead-out 27:19:22): since
  1.20.0 the game gets the whole image the EBOOT holds, and the log and the report say « the disc's table of contents was shorter than its data:
  the data was used ». Before, the disc was cut there and the game stopped after the PlayStation logo (Arthur's French Command & Conquer).
  Such a table lists no music track either: when the EBOOT holds CD audio after its data (six of the test library's European EBOOTs, WipEout
  2097 and Ridge Racer among them), the game finds none and that music is not heard. Since 1.20.0 the log and the report say so (« the EBOOT
  holds CD audio after its data, but its table of contents … lists no music track »; `psx_pack.unlisted_audio`: 64 sectors sampled over the
  data, CD audio has no sector sync and is not zeros; on the NAS's fifteen discs with that table, 0 against 49 to 62 of 64). A CUE/BIN or CHD
  of the same disc has the tracks. Rebuilding them from the audio the EBOOT holds was studied, not done: the boundaries need a reference.
- **CHD images** (since 1.10.0): MAME's compressed CD images, versions 4 and 5, with any of their codecs (LZMA, Deflate, FLAC for
  the audio tracks, Zstandard). The track table and the identity are read by the pure-Python CHD reader shared with the PC Engine CD
  (`retrorecomp/cd_chd.py`); the whole disc is decoded by libchdr (BSD-3-Clause, the PC Engine CD's pinned revision), built once with
  the converter's own toolchain (`native/chd_sectors/chd_sectors.c`, `retrorecomp/chd_native.py`). The raw sectors go into the
  game's disc pack behind a CUE sheet of the disc's own geometry, exactly as for a CUE/BIN set: the game holds no CHD code and reads
  the same sectors. A CHD and the CUE/BIN set it was made from are therefore **the same game**: the same identity, the same digest
  (the game key: duplicates, the library, shared paths, a multiplayer session), the same sheet for the core and, named like that
  set's sheet, the same exported file byte for byte (docs/UPGRADES.md). The cost is the size: the game holds the decoded disc (as
  large as the BIN files), not the CHD. A CHD with a parent, a GD-ROM, a DVD or a track mode other than raw Mode 1, raw Mode 2 and
  audio is refused with its reason; a CHD of another machine's disc (the PC Engine CD's) is left to that machine. A CHD holds one
  disc: a game of several discs is given as an `.m3u` playlist of its CHDs or CUE sheets. Sub-channel data a CHD may hold is not read. Since 1.20.0 a
  LibCrypt record (`<name>.sbi`) kept beside a disc's sheet, CHD or image goes into the game, where the machine reads it (a protected PAL disc
  without it may stop early). Nothing warns when one is missing in 1.20.0: the list of LibCrypt discs would come from Redump's public pages,
  which could not be read when this was written (21 December 2026).
- **The BIOS's region is the disc's** (its licence text, else its serial); a disc that says neither runs as an NTSC-U disc, as the machine
  runs it, with an NTSC-U BIOS (1.20.0: before, any region's BIOS could be taken, and a BIOS of another region stops a game after its logo).
- **NTSC-U, NTSC-J and PAL discs**, two players, the first memory card (kept beside the game; the second port is off).
- **Light guns** (1.11.0): a game that reads a gun gets Beetle's GunCon or Justifier on its port, aimed with the player's
  mouse. The left button is the trigger, the right one the gun's A (the Justifier's Aux), the middle one its B (the Justifier's
  Start); a shot off the picture is an off-screen shot, the reload of most games. The host kit draws the reticle (F2's pointer
  page: shape, size, colour); the core's own cursor is off. Both guns read how bright the console's own line is under their
  aim; Beetle gives them that line with its software renderer only, so until 1.15.0 no shot counted with the graphics card, the default
  (Maximum Force, Arthur, 13 December 2026: the clip never emptied). The line is now read from the software copy of video memory, kept beside the card: a gun sees
  the same with both renderers (`retrorecomp/psx_beetle.py`), in a 480-line picture too (read only: no gun scene in 480 lines was met).
  Where a shot lands (13 December 2026): Beetle scaled an aim over a fixed window and reported the beam of the cropped line, so a game
  whose display range is its own was shot beside the reticle; the aim now follows the picture's own window and the beam is the console's
  (Die Hard Trilogy: 6 to 8 columns of 512 too far left before, within 2 after; its shots land 6 lines of 234 below the aim, 3
  before, which is left as it is: the game's own offset). Maximum Force, whose range is the standard one, runs the same to the byte.
  Die Hard Trilogy 2 reads a GunCon 40 columns of 512 to the right and 7 lines high until it is **calibrated**, as a game may on the
  console: Options, Controls, Calibrate Gun, one shot at the centre of the target (then Save Settings); after it the shots land within
  about 10 columns and 2 lines. Checked with the graphics card at 1x and 2x and at 16:9; on both games RAM, CPU, sound and video
  memory are the same with both renderers on every frame at 1x. Which device each port holds is a reviewed table keyed by the disc's
  serial (`retrorecomp/psx_guns.py`; the rows are data in `gun_rows.py`), since a gun cannot be detected from a disc; a game not in it keeps the DualShock. Maximum Force
  (USA) is **tested**: on 28 November 2026 its conversion passed every check (0 interpreted), and scripted shots aimed at the
  menu's Mission 1 panel started Mission 1, at its Mission 2 panel Mission 2 (with the GunCon instead, Mission 2 was never
  selected: the game reads the Justifier). Die Hard Trilogy (USA) is **tested** too (3 December 2026): with the Justifier the game
  starts its Die Hard 2 part, with the pad its Die Hard part. The other rows are **listed**, not tested: 87 serials in all, the US, European and
  Japanese editions in Beetle's disc catalogue. From the games' packaging: Time Crisis 1 and Project Titan, Point Blank 1 to 3,
  Elemental Gearbolt, Lethal Enforcers, Crypt Killer, Die Hard Trilogy. Die Hard Trilogy 2 (USA) is **tested** with its gun in port 2
  (3 and 4 December 2026): with a GunCon in port 1 the disc does not start (« Unsupported controller in controller port 1 »); with the
  pad in port 1 and the GunCon in port 2, player 1 holds both, as on the console: the pad plays the game, the mouse aims the gun, and in
  practice mode's shooting range the port 2 gun's shots knock the boards down and empty the clip, and a shot off the picture reloads. From two reviewed lists (named in the table), in the
  1.15.0: Area 51, Project Horned Owl and Mighty Hits (Justifier); Resident Evil Survivor (Europe and Japan; the US edition has
  no gun), Ghoul Panic, Rescue Shot, Judge Dredd, Gunfighter (its GunCon in port 2), Mighty Hits Special, Moorhuhn 2, Moorhen 3, Moorhuhn X and The
  Gun Shooting 2 (GunCon). A game that takes either gun gets the GunCon, Maximum Force aside. A game
  that the gun serves only in part (Die Hard Trilogy, Star Wars Rebel Assault II, Extreme Ghostbusters, Gunbare! Game Tengoku 2, Puffy no
  P.S. I Love You, Cellophanes) has a **« Port 1 » row** on F2's options page, the gun or the pad (`psx_guns.CHOICE`): the pad first, kept per game, plugged
  at once between two frames as on the console. A game whose one gun sits in port 2 beside the pad (Die Hard Trilogy 2, Gunfighter) has a
  **« Port 2 » row** instead, the gun first (the pad there serves a player without a mouse); while the gun is plugged, port 2's pad is not
  read and player 1's pointer aims it. In a match it is the host's, on every PC before the first frame; when the host changes it the match starts again, as for the other
  settings that change the run. A quick state holds the
  device of each port and plugs it again. A conversion's routes run with the default, and its input check reads both devices. The cover
  icon of a gun game carries the « shooting » badge (unless icon badges are off). The gun's state is in
  the core's own quick state. The conversion's input check tests a gun port as a gun (each button, the middle of the picture, a
  shot off it). A two-gun game (Point Blank 1 to 3: a GunCon on each port) gives player 2 a gun aimed with pad 2's stick or a second
  mouse (the kit's per-player pointer). In a multiplayer match each player aims with
  their own mouse or pad ([MULTIPLAYER.md](MULTIPLAYER.md)). Not yet: the second Justifier (it plugs into the first).
- **The DualShock pad** of each player: the d-pad, the four face buttons, L1, R1, L2 and R2 (the gamepad's triggers), L3, R3,
  Start, Select, both sticks and vibration. It powers on in digital mode, as the console's pad does (a game reads its d-pad);
  the **Analog** action (F, or the gamepad's extra button) switches it to analog mode, and a game that wants analog mode
  switches it itself. A stick pushed to its very edge is held at the edge of libretro's range (since 1.7.6: a gamepad whose
  stick read -32768 straight left was read by the core as full right; Ape Escape). While a pad is digital, the gamepad's left
  stick also works as the d-pad. A game the core's database knows
  as digital-only gets a standard pad on that port (Crash Bandicoot). A multi-disc game has a **Change disc** action (N), which opens the lid, swaps the disc and closes it. On a pad (1.20.0): **Select + R1 held half a
  second** (a fixed combination of the PlayStation, out of the menus, never in a match).
  **Restart** keeps the disc that is in the drive, as the console does: a game whose second disc is a game of its own (Command & Conquer's Nod
  campaign, Resident Evil 2's Claire) starts by Change disc, then Restart. Until 1.20.0 the swap never worked: the core was given
  the first disc only, so the lid closed on an empty drive (Arthur, 18 December 2026). Checked on 20 December 2026 with scripted runs of the
  player's USA discs: Abe's Exoddus asks for disc 2, takes it, plays a level of it and saves there, and that save loaded with disc 1 in asks for disc 2 again; Final
  Fantasy VII and Metal Gear Solid ask for disc 1 when started on disc 2, take it and start; Command & Conquer, Red Alert and Resident Evil 2 start their disc 2. These last
  three never ask: a disc changed while they load leaves them waiting, and Restart starts the new disc;
  a quick state taken during a swap and loaded by another process gives the same run on every frame. **Each conversion now checks it:** every disc
  after the first has a route of its own (`disc-2`, `disc-3`...), which changes to that disc, restarts, and must find it in the core's drive (else
  the conversion is refused: the change is ours), give the interpreter's run on every frame, and take a quick state that a process started on disc 1
  loads. Whether that disc then starts by itself, shows a notice or waits is the game's: the report says it (`disc.changes`), it never refuses. A disc
  with a program of its own (Resident Evil 2) is played as long as the first one, so its code becomes native steps too: each further disc adds
  about 20 to 40 seconds to a conversion.
- **Automatic disc change** (1.20.0, on unless turned off: the options' « Automatic disc change » row of a game of several discs, or `--auto-disc 0`).
  A game that asks for another disc stops the drive (Stop) and then only asks for its status (GetStat), waiting for the lid to open. Two
  seconds of that, the lid closed and no change going on, and the next disc goes in, as Change disc puts it, with the notice « Disc 2/3 (automatic) »;
  a wrong disc makes the game ask again, and the next one goes in. Never in a multiplayer match (the host's Change disc changes everyone's disc).
  Final Fantasy VII started on disc 2 asks for disc 1 and gets it (discs 3 then 1) and starts; Metal Gear Solid asks for disc 1 and gets it. Abe's
  Exoddus waits for its disc with Pause, exactly as it waits in its own menu, so it is left to Change disc and no notice is shown. No Stop in
  26 routes of the 13 games of several discs of the player's library and none in the panel's 14 routes, whose traces stay identical
  (`.build/psx-auto/`, CD command logs; the routes press Start and Cross for minutes: not every game reached a game over or a save).
- **Aspect ratio.** "Corrected", the default, shows the console's own pixel shape: with the overscan cropped (the default) that is
  1.22 wide for 1 high for most games (the part of a 4:3 line the game draws), so a fullscreen picture keeps black bars at its
  sides. "4:3" fills a 4:3 area instead and stretches the picture about 9 % wider than the console's signal; "Uncorrected" shows
  square pixels. None of them changes a pixel of the picture or a check.
- **The graphics card draws the picture** (1.7.7, the owner's decision of 15 November 2026: Beetle's Vulkan renderer). The first
  graphics row (F2, Options, Graphics; F3 opened these rows until 1.15, it walks the looks since HOST_KIT D67), **Renderer**, chooses between the graphics card (the default) and the CPU (Beetle's software renderer, the reference of the
  conversion's checks, which never open the card). With the card the machine stays the checked one: beside it the software
  renderer keeps its own copy of the console's VRAM at 1x, and on Ape Escape the RAM, the CPU state, the sound and that VRAM equal
  the CPU renderer's at 1x on every one of 3,300 frames, with the card drawing at 1x or at 8x; only the picture is the card's own.
  A computer with no usable card (no Vulkan loader, no device, a device the renderer cannot run on) opens the game on the CPU and
  says so; nothing fails. Changing the row in play opens the machine again on the other renderer and gives it back as a quick
  state (a state saved with one renderer loads with the other: checked both ways, 600 frames equal). The Vulkan headers come from
  Khronos, and the shader layout and the HDR pieces the renderer asks for are our own files ([licence](../licenses/beetle-psx.md)).
- **Anti-aliasing and texture filtering** (1.7.7, on the owner's questions: « il me semble pas avoir vu d'options
  d'anti-aliasing pour la PlayStation », then « juste au moins pouvoir activer ou pas le filtrage des textures »). Two graphics rows,
  the graphics card only (marked « (GPU) »), both **Off** by default. « Anti-aliasing »: MSAA 2x, 4x or 8x (several samples per pixel on the
  polygons' edges, at the internal resolution), or Supersampling as on the Nintendo 64 (the owner, 16 November 2026: « quand on
  se met en mode 2x, il calcule en 4x et il donne scale en 2x, mais il descend pas à 1x »): the card draws at twice the internal
  resolution and the session reduces each frame by two as it reads it back (each pixel the exact mean of a 2x2 block), so the
  picture keeps the size the resolution row gives; at 8x there is nothing larger to draw, it does nothing and says so. Beetle's
  own supersampling, which reduces to the console's size (a 4x drawing shown as 1x), is not used. The reduction is done on the
  processor in the copy that already reads every pixel of the card's frame: an exact mean whatever the driver, and the Vulkan
  frontend shared with the Nintendo 64 is untouched; its transfer is the one of the next resolution up (4x with Supersampling
  reads an 8x frame). A change takes effect with the first frame the core draws at the new size, so no frame has the wrong size. They are values of one row
  because both together only add cost. « Texture filtering »: the console's nearest texel, bilinear, or 3-point (the Nintendo
  64's own filter). Beetle's xBR, SABR and JINC2 texture upscalers, its adaptive smoothing, its MDEC chroma filter and texture
  replacement are not offered, and there is no mipmapping (the console has none and Beetle adds none). Both rows act on the card's
  drawing alone: on Ape Escape (3,300 frames) with MSAA 8x, with Supersampling at 4x, with bilinear and with 3-point plus MSAA 4x
  at 4x, the RAM, the CPU state, the sound and the VRAM equal the run with both Off on every frame, at 0 interpreted
  instructions (Supersampling: at 4x from the start, and turned on and off in play at 2x; the picture's size equal to the run
  without it on every frame); with the CPU drawing the rows change nothing (every column equal, picture included) and the game
  says so once.
  Their cost is the card's: MSAA multiplies the samples drawn, Supersampling draws the internal resolution in full. MSAA
  changed in play opens the session again with the machine carried as a quick state and the new multisampling set before the
  renderer is built: Beetle's own rebuild in place kept the programs of the old sample count, and the picture broke at the game's
  next display mode change (half of it squeezed, the other half an old frame: the owner's report of 15 November 2026, a check of
  the machine's columns could not see it). The proof now compares the picture too: R4 at 4x with MSAA changed five times in
  14,000 frames, and Ape Escape changed twice in 3,300, keep the machine columns and the picture's size equal to the run without
  MSAA and its content over the whole width (each half's brightness, every 250 and 100 frames).
- **Geometry precision (PGXP)** (1.7.7, on the owner's question: « Est-ce qu'on peut, nous aussi, utiliser comme Beetle PGXP ? »).
  Two graphics rows: « Geometry precision (PGXP) » keeps the GTE's results with sub-pixel precision and carries them through memory to
  the GPU, so 3D models stop wobbling (Beetle's "memory only" mode); « Perspective-correct textures » draws textures with
  perspective. Both are **On** by default for the player since the owner tried them (« C'est impeccable. Il faut l'activer par
  défaut »); a choice a player saved is kept, and a player who never touched the rows gets On. Perspective-correct textures need
  PGXP: with PGXP Off the second row is held off and says so. Both change in play, on the card and on the CPU. **The run a player
  sees by default is therefore not the checked run.** PGXP changes the emulated run slightly, as a raised resolution does on the
  CPU: on Ape Escape (3,300 frames) the RAM differs on about 450 frames and the CPU state on about 380, then comes back. The
  conversion's checks always run with both rows Off, and no fidelity is claimed for the run with them On. It still runs at 0 interpreted instructions (the native steps carry PGXP's own calls). Not
  offered: Beetle's "memory + CPU" mode (marked « Buggy » upstream), its PGXP primitive culling (known to lock some games) and its
  vertex cache; the core's game database still turns PGXP off for the games it knows break with it.
- **The graphics rows** also have the internal resolution (1x, 2x, 4x, and 8x on the card only: asked for on the CPU it draws 4x and says so),
  dithering, aspect ratio and overscan crop. Dithering, aspect ratio and overscan crop change only the picture. On the CPU a
  raised internal resolution also changes the emulated drawing time, so the game runs slightly differently from the checked 1x
  (measured on Ape Escape: at 2x, RAM and CPU differ from frame 96 on); on the card it does not (the comparison above). The
  conversion's checks use the CPU at 1x and the core's own settings. Since 1.7.6 there is no deinterlacing row: the picture is
  always progressive.
- **Looks** (1.11.1, [VIDEO.md](VIDEO.md#crt-and-lcd-looks)): the Filter row offers sharp pixels, light and strong scanlines, and the CRT look,
  flat or curved; Scale2x and xBR smooth, pixel-art filters, are no longer offered (a saved one reads as sharp pixels). Scanlines draw no
  dark lines on a 480-line picture. On the card, the CRT looks keep the internal resolution, and the **CRT picture** row
  chooses Internal resolution (the default) or Console resolution, the picture first reduced to the console's lines.
- **Screen format: 4:3 / 16:9** on the options page (since 1.7.6, kept per game): for a game that has its own widescreen option and
  draws a squeezed picture for a 16:9 television, 16:9 shows that picture 16 wide for 9 high. It changes only the rectangle the
  picture is shown in (the Aspect ratio graphics row is not read then); a game without such an option is simply stretched. Checked
  on a game without a widescreen mode (a synthetic check: the saved choice gives a 1708 x 960 rectangle on a full-HD screen where
  4:3 gives 1228 x 960); no game's own widescreen mode has been tried.
- **On the CPU renderer, a raised internal resolution has a real cost**: it works on one thread. In combat in Tobal No. 1 on
  a Ryzen 9 3900X (informal, a busy PC), 2x holds the console's speed and 4x does not (about 18 % too slow, the sound breaks
  up). The game says so with a notice when a raised resolution stays behind; 1x and 2x are the settings to try first.
- **Interlaced pictures** (480 lines, Tobal No. 1's) are shown **progressive** by default: the GPU draws both fields of the
  displayed frame, so the picture is whole, without combing (the console itself draws one field per frame there; its drawing
  time is kept).
- **The gaps of CD-audio tracks** are given back to their tracks when a CUE sheet lists only each audio track's INDEX 01 while the
  image keeps its gap before it as digital silence (from one second, at most two): the core then sees the track boundary where
  the disc has it. A game that seeks to a track's start, known in whole seconds, can land in that gap; without it, it lands in the
  track before and the auto-pause stops the sound at once. Tobal No. 1 did this for ever and its fights had no music. The player's
  files are not changed, only the sheet the game holds, and the disc keeps its identity.
- **Rows a wrapping display reads and the game cannot draw are shown black.** A game can place its display so that it runs past
  the end of VRAM and wraps. Tobal No. 1 in combat starts at row 493 and draws in rows 12 to 463, so the top of its picture shows
  VRAM rows 510 and 511, whatever is stored there. The console sends them too, in the top overscan; a screen that shows every line
  shows coloured noise. Such a row keeps its place and is black, only when the display wraps, the row comes before the wrap and
  it lies outside the game's drawing area, in a 16-bit picture. Nothing is cropped and the machine is untouched: this changes the
  picture only, so hardware fidelity does not cover it. A picture loaded there rather than drawn, without a polygon, would be hidden
  too; none is known.
- **Frame pacing** follows the console: 59.826 frames a second with a progressive picture, 59.94 with an interlaced one (PAL
  49.761 and 50), so its 44,100 Hz sound reaches the device at the rate it is played.
- A disc is recognised by what it holds (an ISO 9660 volume of system `PLAYSTATION` and its boot executable named by `SYSTEM.CNF`),
  never by its extension: `.bin`, `.img` and `.iso` are shared with other machines. The image files that a sheet names are part
  of that sheet's disc and are not converted on their own.

## 2. How

- **The machine** is Beetle PSX (libretro, derived from Mednafen), pinned at one revision and driven frame by frame inside the
  game, with its software renderer. It is GPL-2.0: the game executable is GPL-2.0 as a whole, carries the licence text and a
  source offer, and holds no code under noncommercial terms. Beetle's own EBOOT reader, its dynamic recompiler and its hardware
  renderers are not compiled in.
- **The BIOS** is the player's own, identified by its hash (a file or a folder in the options; the image of the disc's region is
  chosen) and embedded in the game. Without one, the game runs on OpenBIOS (PCSX-Redux, MIT), and the report says "free BIOS"
  under hardware fidelity. No BIOS is downloaded or supplied, and none is reimplemented by high-level emulation.
- **The disc** is appended to the game executable and read in place, as the adventure games are packed. The runtime finds it
  from the file's last bytes, so nothing may follow it: since 1.11.1 a PlayStation export carries no identity trailer (1.11.0
  appended one, and its exports stopped on « holds no PlayStation pack »), and a chosen cover is applied by setting the disc
  apart and appending it again byte for byte ([BOXART.md](BOXART.md#applying-a-cover-to-an-exported-game)).
- **Native code**: the conversion first plays its routes on an observing build of the machine (the interpreter alone, recording
  each instruction word it runs in main RAM or the BIOS). Each run of consecutive instructions becomes a native step: C code in
  which each instruction is the core's own handler with its word fixed, so it is decoded once, at conversion time. The core's
  timing stays the core's: before each instruction a step does what the interpreter's loop does (the event check, the fetch
  through the instruction cache with its cycles, the load-delay tick). Its guard is the word the CPU really fetched: when it is
  not the word the step was made for (code loaded later from the disc, an overlay, self-modifying code) or an interrupt is
  pending, the interpreter runs that instruction, counted. A step is entered at any address of its run and leaves at a taken
  branch or a timing event. Code the routes never ran stays interpreted, counted.

### Static discovery (an option, off by default)

By default a PlayStation game's native code is made of what its conversion saw run (and of F12 hints and shared paths); the rest
is interpreted and counted. The option « Static discovery » (the PlayStation's Options page, `--psx-static-discovery`; next
release) also makes native steps for code found on the disc before any route runs it (`retrorecomp/psx_static.py`):

- the boot executable, every file of at most 8 MB and each gzip member inside one (Gran Turismo 2 keeps its overlays gzipped in
  `GT2.OVL`) are code images; each is placed at the address the conversion's own observed words agree on (an image no route
  touched is left out); no per-game table;
- in each placed image a walk follows the R3000A's control flow from the observed addresses and from pointers to a function
  prologue, and takes the function after each `jr $ra`;
- every candidate is guarded by the word the CPU fetches, like any step, so a candidate that is not code there never runs; the
  candidates are added after the conversion's own observations were copied, so they are **never recorded or shared**, and the
  report keeps them apart (`static_discovery`, `native_steps.static_candidates_added`). The native and interpreted counts stay
  counts of instructions run;
- the cost: the game is 55 to 80 MB bigger and the conversion a few minutes longer (without the disc: Gran Turismo 2 38.6 to
  117.1 MB, Ape Escape 40.5 to 96.9 MB; conversion 238 to 393 s and 237 to 329 s, one at a time on a PC in use). A disc the pass
  cannot read is said, and the conversion goes on without;
- **fewer interpreted instructions is not a faster game here**: timed on Gran Turismo 2's B-1 walk (29 November 2026, quiet PC,
  one core), the game with the option costs about 11 % more per frame over the walk and 15 to 20 % more while driving than
  without it, after the choice among overlaid words was made constant-time (it was 23 % and 29 % before, in one pass). The cause
  of the rest is not established.

Measured on 28 November 2026 on walks their conversions did not use, every frame identical to the interpreter, the F8/F9 check
passed: Gran Turismo 2's B-1 licence drive (9,500 frames) 614.4 M interpreted (25 %) without, 0.54 M with; Ape Escape's long
route (18,000 frames) 924.1 M without, 36.2 M with. What the walk cannot find stays interpreted:
code a game decompresses with its own method or builds in RAM, and computed jumps it does not follow.

## 3. What a conversion checks, and what it does not claim

A conversion plays its routes headless twice: on the observing build (the interpreter alone: the reference) and on the
executable that is published (the disc inside it, its native steps): an attract route without input and a play route (Start and
Cross through the title screens, then a deterministic walk), plus long routes at the higher scan levels. It requires a picture
that changes and, on every frame of every route, the same picture, sound and RAM in both processes; it checks F8/F9 in a fresh
process and, since 1.20.0, that twenty damaged states are refused and left as they were and that loading a missing state creates
nothing (`conversion_gates.check_quick_states`, the PC Engine's check; `retrorecomp/console16_states.py`). It also checks the controls of the published game: each one, pressed alone on
each player's pad, must reach exactly its own button of the console, and no pad may be in analog mode at power-on.
The game is published as built (not compressed: the disc follows the program).

Native code: the share of the routes' instructions run by native steps, and the interpreted remainder, are in the report per
route; outside the routes the game shows its own counter. The fetches that run no instruction (an interrupt being taken, or
the CPU held while a DMA transfer runs, when the core fetches the same instruction again each cycle) are counted apart, in
neither figure. CPU fidelity: what the core's interpreter does (each route's native steps are compared with it). Separately,
`tools/psx_vector_selftest.py` runs independent vectors on both paths, without a game: see below. Hardware fidelity: not measured;
with the free BIOS the report says so. Gameplay validation: only the conversion's routes. Physical latency: not measured.

Test options of a delivered game (1.15.0, off unless asked; headless or not). `--disc-at FRAME:N` does what Change disc does, for disc N, and `--reset-at FRAME` what Restart does (1.20.0, headless). `--tty FILE` writes what the program prints
through the BIOS, each character of `std_out_putchar` (B3Dh, which the BIOS's printf, puts and putchar end in), as a console's serial
TTY shows it; the native steps at the vectors A0h and B0h call the same hook as the interpreter, so a native run and the observing
build print the same. `--vram FILE [--vram-at FRAME]` writes the console's VRAM after that frame (the last by default): 1024 x 512
halfwords, little-endian, row by row (at a raised resolution of the CPU's renderer, the first sample of each block). Test programs
(JaCzekanski's ps1-tests, AmiDog's) print their verdicts on the TTY or are compared with a console's VRAM: a delivered conversion of
such a program is read with these two options, natively and on its observing build. They say what the test measures, the CPU and
the chips on named behaviours, nothing about a game.

## 4. Where it stands (15 November 2026)

Each line is one measure; none says anything about the others. The record is in
[QUALIFICATION.md](QUALIFICATION.md#sony-playstation-evidence-behind-its-column-15-november-2026).

- **Native code**: on the 24 routes of the eight panel discs (attract, play and an 18,000-frame route each), no instruction ran on
  the interpreter: 54.5 billion native instructions. This covers those routes only: code a game reaches later starts on the
  interpreter, counted, shown in the window title, and becomes native at the next conversion with the player's F12 hints (Gran
  Turismo 2's licence drive: 24 % interpreted before the owner's hints were taken, 2.2 % after).
- **CPU fidelity**: every frame of every route equals the core's interpreter in RAM, picture, sound and CPU state (registers, COP0,
  GTE). Independently of any game, 55,000 R3000A vectors pass on the interpreter and on the native steps, and 1,150 GTE vectors
  pass on the GTE; since 1.20.0 (21 December 2026) the GTE vectors also pass as COP2 instructions through the interpreter and the
  native steps (1,100 commands, and 50 register tests moved by MTC2/CTC2/MFC2/CFC2). The CPU vectors come from ares's model, not
  from a console, and hold no COP0 or GTE instruction: this is agreement with a model, not proof against the silicon; the GTE's
  values were recorded on a console by their author, and ps1-tests' cpu/cop passes 19 of 19 on the delivered game.
- **Hardware fidelity**: Beetle's. Measured on named behaviours only (`tools/psx_hardware_selftest.py`, 15 November 2026): the GPU
  tests of ps1-tests, booted through the BIOS like a game, draw what a console drew on 9 of 11 to the pixel, the CLUT cache and line
  ends apart; the timer, DMA and CD-ROM tests print cycle counts that differ from the console's ([QUALIFICATION.md](QUALIFICATION.md)).
- **Gameplay validation**: scripted routes; the long route reaches play on six of the eight discs, the two others are named with
  their reason in the report (Metal Gear Solid returns to its title, Gran Turismo 2 stays in its credits). The owner played Gran
  Turismo 2 on 15 November 2026 ("c'est fonctionnel"); the panel's play test (G14) is his.
- **Physical latency**: not measured. The frame cost was measured once on a quiet PC (15 November 2026, Gran Turismo 2 driving,
  an off-screen window with the sound device): 6.5 ms a frame at 1x, 7.6 ms at 2x, 11.7 ms at 4x with frames up to 33 ms, and no
  sample missing on that drive; 4x is labelled heavy and is too heavy for 3D racing on that PC (a stated limit).
- **Linux**: Ape Escape (EBOOT) and WipEout 2097 (CUE/BIN, PAL), converted on a Debian 13 PC with GCC, give the same values as
  Windows on all three routes. No game played on Linux.

## 5. What each gate meant here (written before the exit)

The PlayStation is, like the Amiga and the Atari ST, an emulator core with native code. Beetle PSX runs the machine, and the
conversion turns the R3000A code its routes ran into native steps. The gates of [STANDARDS.md](STANDARDS.md#supported-checklist)
are read for it as they were for those two machines, which left the experimental status in 1.7.5. A gate is `Y` only when what
is written here is shown. Anything less is `P`, with what is missing named. No gate says hardware fidelity, gameplay coverage or
latency.

- **Native code (G3).** Native: the R3000A instructions in main RAM and in the BIOS that the routes ran, as guarded steps holding
  the interpreter's own handler bodies. Not native, and not counted as such: the GPU, SPU, CD-ROM controller, MDEC, DMA and
  timers, which Beetle emulates (as vAmiga emulates the Amiga's chips), and the GTE's arithmetic, which a COP2 step calls in
  Beetle's GTE code. **Met:** on every final route of every panel disc, either no instruction runs on the interpreter, or each
  one that does is listed in the report by address, with its count and its reason (`final_checks[].interpreted_by_address`).
  The reasons are a word beyond the four kept for one address, code the observation did not hold, code outside main RAM and
  the BIOS, or a word a step holds but was reached from the step of another word at the address before it. None may be left
  unexplained: the game's own count must equal the sum of the list. An interrupt pending is not a reason: the fetch then runs
  no instruction (it is counted apart), except a COP2 instruction, which Beetle runs before taking the interrupt and which a
  step therefore holds too. Code past the routes runs on the counted interpreter, as on every machine: no whole-game claim.
- **CPU fidelity, the reference (G4).** The reference is a fresh run of the same machine with every instruction on Beetle's
  interpreter: the observing build, which records the code it runs and does not change the machine. **Met:** on every frame of
  every final route of every panel disc, the delivered executable equals that reference in RAM, picture and sound, as today,
  and in the CPU's own state. That state is the 32 registers, HI and LO, the PC, the COP0 registers a game sees (SR, CAUSE,
  EPC) and the GTE's registers. Today's per-frame trace holds RAM, picture and sound only, so the CPU state is the part to add
  (the Amiga's trace carries its registers). This is agreement with Beetle's interpreter, not with a real R3000A.
- **CPU fidelity, independent (G10).** The corpus: SingleStepTests/r3000 (55,000 vectors, made from ares's interpreter), run
  on Beetle's interpreter and on the native steps, and the GTE vectors of JaCzekanski/ps1-tests (1,150, recorded on a console
  according to their author). **Met for `Y`:** every vector passes on both paths with none unexplained, the check of the check
  sees a corrupted vector, and the GTE vectors also pass through native COP2 steps, not only on the GTE directly. The R3000A
  vectors hold no COP0 or GTE instruction and come from a model, not silicon; that stays written beside the letter. Without the
  COP2 path, G10 stays `P`, as it was for the Amiga, the Atari ST and the X68000 when they left.

The other gates are read as on the Amiga and the Atari ST:

- **Saves (G7):** two games save to the first memory card on their route. A fresh process of the delivered file reads the card
  back, and a card file of another size is set aside and never blocks the game. One that cannot be read when the game starts (another program holds it) is left
  alone for the run, and the player is told (1.20.0).
- **Liveness and depth (G8, G9):** each panel disc's long route gets past its loading screens and cut-scenes into play, and its
  pictures are read. A route that cannot do so (a protection, a peripheral the game requires) is named in the report with its
  reason, and is never forced past it by a patch.
- **Hardware evidence (G11):** ps1-tests' GPU, timer and CD-ROM tests run on the machine and their results are recorded. This is
  `P` on every machine: named behaviours, not the chips.
- **Panel and platforms (G12, G13):** 7 or 8 discs with written reasons, none dropped for failing, and at least four of them as
  risk cases in `tools/campaign-risk-cases.json`. One or two discs on a Debian 13 PC give the same route hashes as on Windows.
- **Owner acceptance (G14):** the owner plays the delivered discs and decides. No tool or agent fills this gate.
- **Honesty (G15):** the interface, the exported game's window and its report are read for claims.
- **Shared knowledge (G16):** a supported machine either shares its paths or is declined on its panel's measured evidence that
  received paths would add no native instruction and save no conversion pass (the owner's rule of 14 November 2026). Measured:
  received paths add native code beyond the receiver's own routes, so the PlayStation shares them (section 6).

### Test programs (4 December 2026)

JaCzekanski's ps1-tests (release `build-158`) and AmiDog's PSX tests were each put on a small disc and converted like a player's disc, with the
player's own BIOS, then run headless with native code and on the interpreter (Beetle PSX `b76bfc5`, converter tree `4b717435` with the `--tty` and
`--vram` test options of `4025a996`; one run each). The two print the same TTY and leave the same VRAM on all 31 programs.
- **ps1-tests:** 12 of the 27 programs give the console's output. The GTE passes all 1,150 checks, and 9 of the 11 pictures equal the console's to the
  pixel.
- **The differences from the console** belong to the machine (Beetle PSX), not to the translation. Five programs differ in timing (access times, DMA
  chains, timers). Eight differ in named behaviours: the DMA master enable, SWC2 with COP2 disabled, GPUSTAT bit 15, code run from the scratchpad,
  I/O read widths and the MDEC's DMA readout. The two remaining pictures are above 99.6 % of the console's.
- **Three fixed in 1.20.0** (`psx_beetle.py`, one replacement each, offered upstream on Arthur's word): SWC2 with COP2 disabled raises Coprocessor
  Unusable (cpu/cop 19 of 19), a GP0(E1h) write clears GPUSTAT bit 15 when texture disable may not change (gpu/gp0-e1 12 of 12), and a DMA channel
  waits while its DPCR enable bit is off (dma/dpcr 15 of 15). Measured again on the 1.20.0 code (21 December 2026): the 27 other programs print what
  they printed, and six games give the same trace, frame by frame, on an attract route and a play route with and without them. The DMA master enable
  and the others above stay as they are.
- **AmiDog's tests:** `psxtest_cpu` shows every test OK; `psxtest_cpx` and `psxtest_gte` show errors; `psxtest_gpu` was not read, its screen
  stayed black for the 180-second run. They have no stated licence: they are run privately and never shipped.

Interpreter fallback is counted: 0.0016 % of the instructions in the runs without input, nearly all from code that `code-in-io` places in I/O space.

## 6. Shared paths (the experimental tier of the base, from 1.7.6)

The owner decided on 14 November 2026 that the PlayStation shares its paths (« Oui, elle partage »), after this measure on Ape
Escape: a receiver converting at the standard level (its attract and play routes, 48,809 observed words) and given the
observations of another player's long route (36,024 words more) runs the first level, which its own routes never reach, with no
instruction on the interpreter instead of 924,083,036 (19 % of 4.86 billion); no conversion pass is saved (a PlayStation
conversion is always one pass).

**What travels** (`retrorecomp/psx_knowledge.py`, on the common `path_records`): numbers about the player's own disc and BIOS,
never their bytes. A run of R3000A code a conversion observed whose words are found, as they are, in a file of the disc becomes a
span `[address, offset, length]`; the offset counts the user data of the disc's ISO 9660 volume, so a CUE/BIN and an EBOOT of the
same dump read the same words. Code run from the BIOS ROM, or from the kernel the BIOS copies into low RAM, becomes a row of the
player's BIOS, used only by a player whose BIOS has the same SHA-256. The record is keyed by the discs' digests. Words found in
neither stay private, counted: code a game decompresses or builds in RAM never travels.
A record is made only from a conversion's own observations once every check passed; what a player received is not shared again
until his own conversion observes it. Received words become native steps behind the same guard as observed ones (the word the
CPU fetches), ranked after every observed word of their address, so a received word that does not fit runs on the interpreter,
counted. The whole sharing is withdrawn with one line (`path_profiles.EXPERIMENTAL_SHARED`).

**The proof** (14 and 15 November 2026, Windows, one conversion at a time, each player with an empty library of its own; tree of
`4f70b43c`): player A converts at the extended level and exports a version 3 file; player B imports it and converts at the standard
level; player C converts at the standard level with nothing imported; then A's 18,000-frame route is played by B's and C's games.

| Disc | A's record | B received | B's and C's checks | Long route: interpreted, C → B | Picture at the end |
|---|---|---|---|---|---|
| Ape Escape | 60,269 words in the disc, 6,988 in the BIOS, 17,576 private (of 84,833) | 67,257 words, 31,890 new | all pass, 0 interpreted on their routes, B's own record equal to C's | 924,083,036 → 220,036,709 (−76 %) | the same |
| Metal Gear Solid (2 discs) | 43,313 in the discs, 7,857 in the BIOS, 13,543 private (of 64,713) | 51,170 words, 3 new | all pass, 0 interpreted, B's record equal to C's | 594 → 0 | the same |

Ape Escape's remaining 220 million were then taken to be code it decompresses. **Corrected on 28 November 2026:** of the same
route's 924 million interpreted instructions, 99.99 % are words of the boot executable `SCUS_944.23`, as they are on the disc
(the static pass of section 2 covers them); why the record had left part of them out is not yet found. Metal Gear Solid's
routes stay at its title screen (section 4), so its long route runs almost nothing its standard routes did not. A record whose
spans were moved to random places of the disc (player D, Ape Escape) changes nothing a conversion checks: every check passes, 0
interpreted on the routes, the same picture at the end of the long route (886,115,939 interpreted there: random places that hold
zeros give the R3000A's NOP, which real code holds too).

## 7. Not in this first scope

Mouse, multitap, a second light gun, the hardware renderers, LibCrypt and other sub-channel protections, the PSP-derived BIOS. (CHD
images were here until 1.10.0: section 1.)

### A second core: PSXRecomp (experimental, on Windows, from 1.20.0)

Beetle PSX is the PlayStation's core and what « Automatic » gives a new game. A second one is offered beside it, on Arthur's word of 29 December 2026: PSXRecomp
(RetroPortingToolKit, mstan), which translates a disc's boot program and the BIOS to C ahead of time. Options › Sony PlayStation › Core chooses it, or
`--psx-core psxrecomp`. It is declared in `machine_cores.py`, has stamps of its own (`psx/psxrecomp`) and changes nothing of the other core's games. It is
**experimental**: few games were tried, no route is compared with another emulator nor with a console, and section 5's gates are the other core's
([QUALIFICATION.md](QUALIFICATION.md) has this one's state). It is built on Windows only, for 64-bit Intel and AMD: elsewhere it is not offered, and asking for it says why.

Its licence is noncommercial and Beetle PSX's is the GPL, so one game is made by one core. The engine's author has given this project a written permission for it (30 December 2026: [text](../licenses/psxrecomp-saturnllr-permission.md)): both cores in one application, never in one game, and games that stay free of charge. Some of the engine's runtime still follows Beetle PSX's source, as
its authors say; they are replacing it ([licenses/psxrecomp.md](../licenses/psxrecomp.md)). What they say follows DuckStation is not in our games: it is taken out when a game is built, and six small pieces were written
again from the public hardware documentation ([UPSTREAMS.md](UPSTREAMS.md#playstation-second-core-what-is-taken-out-of-psxrecomp-and-written-again)).

What it cannot make is said before anything is built: a game played with Konami's light gun alone, the Justifier, goes to Beetle PSX, with the reason in the log, and so does a set of discs where another one than the first has a program of its own
(more than 5 % of its 4 KB pages differ), because this core would interpret those pages. Measured on Resident Evil 2 (70 % of the pages): its second disc runs 91 % interpreted, at 51.5 frames a second where a console gives 60
(29 December 2026, one hidden run at low priority, not an official timing). Driver 2 (99 %) and Grand Theft Auto (100 %) are refused by the same rule, not by a measure. Abe's Exoddus, one page of 144, is taken: 0.0005 % interpreted on its second disc, at the speed of the first (30 December 2026); a BIOS that is not a version 3.0
stops the conversion with the three it knows. A game that answers the processor's BREAK instruction with a handler of its own plays (F1 2000), when that handler comes back just after the BREAK; any other use of it is refused when a route comes to it, and so is a game that shows no picture and plays no sound on any route that starts on one of its discs: Beetle PSX is named.
A further disc has one route, 26 seconds long when it holds the first disc's program and 51 when it holds another one that is taken: a set may be refused for it although its first disc plays, for Beetle PSX makes the game and a player stopped at disc 2 is worse. The engine is fetched at the first conversion (about 100 MB), at the pinned revision.

What it reads: every container of this machine, zipped or not, but a CloneCD image (our reader writes each disc as BIN/CUE for it), one disc or
several,
with the version 3.0 BIOS of each region, or OpenBIOS. Without a BIOS of the player's the game opens on OpenBIOS's turning cube (or a grey screen, on a PAL disc) instead of the console's logo, and there is
no console menu for the memory cards behind it: a game's own menus read and write the card as usual. Tried without a BIOS on 30 December 2026, as finished games, and no others: Tomba!, Tekken 3 and Legend of Mana (NTSC-U),
WipEout 2097 (PAL; a save written by the game and read back after another start), R4 (Japan) and both discs of Abe's Exoddus (NTSC-U). Every conversion starts its finished game, so one that OpenBIOS does not start is refused. The boot program is translated from its entry and its JAL targets, nothing written for
one title; the code a game loads later from the disc is seen on our routes, translated too and linked, and what is left runs on the engine's
interpreter, counted. The routes skip the BIOS's introduction; one more run plays it, checks that the game is reached and counts it apart. The program of
that introduction, the BIOS's shell, is translated at each conversion from the player's own BIOS (`psxr_conversion.shell_record`): the engine has no
translation of it for these three BIOS versions. Like the code of a disc, that translation runs only while the RAM holds the words it was made from.
Our corrections to the engine are listed in [UPSTREAMS.md](UPSTREAMS.md). A player's game always starts through
that introduction and keeps the BIOS's own code for its services, where the routes start at the game on the engine's services: it may interpret more than
they do. Tomba!: 8,496 instructions in its first 3,360 frames and 40,892 in 4,460, of 1.7 billion, against 94 on its route. The report has these counts beside theirs
(`player_start`).

One clock for translated and interpreted code: by default the engine gives its translated code an approximate clock, one cycle an instruction and nothing
for the instruction cache, while its interpreter counts them. The same code then took another time once translated. Our builds switch that off
(`PSX_NATIVE_CPU_SPANS`), so both count the same way: the way the engine's authors transcribed from Beetle PSX, not measured on a console. What is left
between the two is where an interrupt is taken: at the end of a run of instructions in translated code, at any instruction in the interpreter.

Its game opens in Retro-Recomp's own window (`native/psxr_machine/psxr_main.c` over the host kit; the engine's front end never opens): the picture and its
graphics rows (below), two pads with their sticks and rumble, sound, the kit's menus, and the memory card of port 1 as a raw `.mcr` file. That file is in
`datas/psxrecomp/saves` beside the game, never in the other core's `datas/saves`: neither core writes in the other's card. Both are raw images of a card: when
a game changes core, the newest card that holds a save goes on: it is copied for the new core, whose own older card first gets a dated name beside it
(`psxr_cards.py`, [the rules](COMPILED_GAMES.md#another-core-for-one-game)). No card is deleted.
The engine's own files (its notes, settings and mods) are in a folder of the disc under `datas/psxrecomp`, and beside the game it looks for
nothing outside `datas`. The game is one file, which can be anywhere: its program, the player's BIOS in it, and its discs after it in the pack of the other
core's games (`psx_pack.py`), an EBOOT's blocks still compressed. The engine opens a disc by its path with the C++ library's file stream; a header of ours forced into
its files (`native/psxr_machine/psxr_pack.hpp`) gives that name to a stream that reads an image out of the game. So nothing of a disc is copied at a start:
what is written in the engine's own folder is the BIOS (512 KB), each sheet, an empty file under the name of each image, and the engine's description
of the game (`game.toml`) with the paths of the moment; a file there with a disc's name that the game no longer gives, such as a protection record
(`.sbi`) taken away, is removed. A game whose file is cut short, whose folder cannot be written, or that the
engine refuses to start, says so in a box and ends. **A byte altered in the middle of a disc is not noticed**: the game reads it as it is, since a digest of
hundreds of megabytes at each start would be slow. `tools/psxr_pack_selftest.py` checks that reader on authored discs.

**The game's file is not to be shared: it holds the player's own disc and BIOS** (made without a BIOS, the disc and the free OpenBIOS). Nor is the folder `datas/psxrecomp`, where a copy of the BIOS (`bios.bin`)
stays after the game ends: to give someone a save, give the file in `saves` alone. The report (`holds`), the log and the notices in the game say so too.
To move a game, move `datas` with it, or it starts with an empty card. A trial made before 26 December 2026 kept its discs and the BIOS in a folder `disc`
beside the program: the new game does not read it, and it can be deleted.

Beside that description the
engine also reads `game_options.toml` and a `translations` folder when there are any, and it makes the `cards` folder the description names. The engine starts as it was checked, by its own `main()`, and our window changes none of its
sources: seven names of its `main.cpp`, one of its `boot_state.c` and one of its `savestate.c` are given to our file when it is compiled
(`retrorecomp/psxr_window.py`; our corrections are in [UPSTREAMS.md](UPSTREAMS.md)). It is built twice from the same sources: the checks run a build with
the engine's diagnostics and no window; the game a player opens is built in the engine's release mode, without its debug server and its
diagnostic rings, and a conversion stops if the build says otherwise (`psxr_engine.check_player_build`). A conversion plays every route in both and stops unless
both did the same, by a digest of the RAM at every frame, of every picture and of every sample of sound, and by their instruction counts
(`same_console`). A checked run waits at its first frame for its route, then plays sixty frames at a time and waits again: what is asked of it, the code that came from the disc
above all, is asked at the same frames whatever the PC's pace. The engine's sampler of guest time is off in the checked one: it moves the moments at which the devices are looked
at. The report also says by which frame the route's presses changed the run, or that this was not shown (the quick scan level plays no
route without a press to compare with). Multiplayer: section 10. The second port has no memory card, as on the other core.

Its **light gun** is the GunCon (`native/psxr_machine/psxr_gun.inc`, 1 January 2027): the same games and the same ports as on Beetle PSX (`psx_guns.py`), the same page and « Port 1 » or
« Port 2 » row, the same buttons, mouse and pad. An aim is taken from the picture shown, in any shape and with or without the television's edges, to the place of the console's own, and the
engine counts there the clocks and the lines that the gun of a console counts. The engine has no Justifier: a game that reads that one beside a pad is played with the pad, and a game of it
alone is not made by this core. Die Hard Trilogy 2 (USA) is **tested** with its gun in port 2: the shots empty the clip, one off the picture fills it, and before the game's own calibration they land about
23 points of 320 to the right and 12 rows high; after it (Options, Controls, Calibrate Gun) seven shots out of seven landed where they were aimed, within 2 points for those whose flash
could be measured, and the four aimed at a board knocked it down. A gun in port 1 and two guns were checked without a game (`tools/psxr_controls_selftest.py`): no disc of one was at hand. On a
route of a conversion the word given to player 1's pad fires the gun too, at nine places in turn. Two things are not as on a console: this gun never looks at how bright the picture is, so a shot
counts on a dark place too, and a match carries no gun of this core yet: every seat holds pads there, and the room offers the game as a pad game. The table's GunCon games can all be
played with a pad, by what is published of them (psxdatacenter.com's « Compatible Controllers », Wikipedia; read on 2 January 2027, none tried here). The port's choice is kept in the
other core's file (`datas/ports`), so it holds for both cores. A quick state does not bring its device back, as it does
on Beetle PSX: the port keeps what is plugged, and the row shows it. A calibration made in the game on one core may not suit the other (not tried): calibrate again there.

Its graphics rows (F2, Options, Graphics) are the other core's, with the same words and starting values (`native/psxr_machine/psxr_video.c`):
Renderer (the graphics card, by the engine's OpenGL renderer, or the CPU), Internal resolution (1x to 8x; 4x at most on the CPU), Anti-aliasing (Supersampling: the
card draws at twice the internal resolution and gives the picture reduced by two, each point the rounded mean of four; MSAA 2x, 4x or 8x: several samples a point at the internal
resolution, which smooths the polygons' edges and leaves everything else as it is; a card without the memory for it gives fewer; a dark point can stay here and there where two
polygons meet), Texture filtering
(Off, Bilinear, 3-point), Geometry precision (PGXP) with Perspective-correct textures, Dithering, Aspect ratio and Overscan crop. The console is the same whatever they say: the engine's
CPU renderer always draws the console's own video memory, at 1x and without any enhancement, and that is what the game reads back and what a quick
state keeps. The rows add a second picture that is only shown. So they change between two frames without a restart, and a state saved with the CPU
loads with the card at 4x. That is unlike the other core, where a raised resolution on the CPU and PGXP change the run a little; the price is that the
CPU draws the 1x picture beside the card's. So on a weak graphics chip the card is slower than the CPU at 1x: choose the CPU there (heard by the owner on a laptop of 2012, 30 December 2026; not timed). The checks of a conversion use the CPU at 1x without PGXP. A film is shown at the console's own points
whatever the resolution. Without a usable card (no OpenGL 3.3), or when it is lost
while the game plays (OpenGL is asked at each frame, where the driver can tell), the CPU draws, the game says so and goes on; `tools/psxr_controls_selftest.py` checks both with a
stand-in for the card. A real loss, a driver that starts again, was not provoked. What the card shows is compared with the console's memory by
`tools/psxr_card_selftest.py`. The choices are kept in `Retro-Recomp.ini` under the other core's names, on purpose: a player has one set of
graphics choices for the PlayStation, so a game of each core in the same folder shares them. Texture filtering, PGXP and dithering act on the card's picture only, and the game says so. Aspect ratio and
Overscan crop are worked out from the console's own timings (`native/psxr_machine/psxr_display.h`): a television shows about 2,800 clocks of a line and 240 rows, or 288 in PAL, in 4:3; the picture is
2,560 of those clocks, so Corrected, the starting value, is 1.22 wide for 1 high in most games, as on the other core. The crop's other values show black edges where a television does.

F8 and F9 work, and Change disc (N) on a game of several discs. Restart keeps the disc that is in the drive, as on the other core: a second disc that
is a game of its own starts by Change disc, then Restart. Change disc waits for the game: a lid that opens under the BIOS's introduction stops it for
good, so the key only says so there. A disc changed while a game reads its code can still lose the game (Metal Gear Solid, at one moment of its
start: the engine ends the program, which then says that it stopped); whether a console does the same is not known. A state is the engine's own snapshot with one line of ours behind it: the disc
that was in the drive, which is put back with it, and a digest. It is a file for this disc in `datas/psxrecomp/states`; a state of the other core,
one the engine says it cannot read, a damaged one, or one of a game built with another engine or other settings (its end names them: `state_build`) is refused and the game goes on. The memory card is not in it. The engine takes and gives back a
state only at a point where its translated code can start again, near the frame asked and not at the very cycle.

A conversion of a game of several discs checks each disc after the first (`disc_check`): in the game a player opens, the key of Change disc puts it in the
drive in the first seconds; a start on it, as Restart makes one, then plays a route and must do what the checked build did on the same route. The code that disc
loads is seen, translated and counted as the first one's. The boot program is translated from the first disc alone: another disc that holds another program
runs what differs on the interpreter, counted.

A conversion checks two things of every load, twice in one run and once in another process (`state_check`), and stops if either is false. At the instant
the console is back, before one instruction runs, each of its parts is the one that was saved: the RAM and the video RAM, read where the engine keeps
them, and every part its snapshot holds (processor, timers, picture and sound chips, sound memory, disc drive, pads and the rest). Then the 300 frames
that follow are those of the console that went on after F8, RAM and picture. A part the engine no longer gives stops the conversion too, and so does a
console that stands still. What this does not see, but for what those 300 frames show of it: the sound that comes out. A state is not saved
while the drive is empty, after a disc change that failed. A release build of the engine leaves three parts out of its snapshot (the memory control
registers, the timing of the interrupts and the return task of the scheduler); ours has them, by the engine's own setting. Before 26 December 2026 the check only compared the loads with one another,
so a state that came back wrong the same way each time passed. It had let one difference through: the engine shortens every wait of the disc drive for
180 pictures after a load, and Resident Evil: Director's Cut then ran otherwise than the console that was saved (another RAM from the first
frame, 134 pictures of 300). Our games leave that out: the drive goes on as it was saved, so a load asked in the middle of a read waits as long as the
game would have. The same day it stopped Metal Gear Solid: when an interrupt was already waiting at the save, the engine went on after the load without
the block of code it had been saved at. That is the third correction we carry.

Its controls are the other core's: one table, `native/psx_controls.h` (names, default keys and buttons, the left stick as the d-pad of a pad
in digital mode), which `rrhk_psx.c` and `psxr_main.c` both include, saved under the same section of `Retro-Recomp.ini`. A conversion gives the game a player opens each of its 31 default keys, for both pads, as Windows gives a key to a window, and stops unless each
reaches its own button of the pad the engine reads, and no other, and unless Analog's changes the mode of that pad (`--input-check`, the report's
`input_check`); the routes cannot see that, because their script gives the pad's word in the keyboard's place. The keys are posted to a hidden window by
their place, so the letters printed on the keyboard do not matter: **the focus is not checked**. `tools/psxr_controls_selftest.py` runs the same check
without a ROM or the engine. `controls.txt`, in the engine's folder, says of a run whether and when its window was in front, how many keys it
was given, and how long the keyboard, the gamepad's buttons, its stick and the engine's own pad each held a control. It is started with the game and says so
while the run has not ended; the run before is in `controls-before.txt`. Restart starts the program again (the engine starts a console once), made
while the first window is still there, so that Windows lets the new one come to the front. On both cores Tomba! reads no direction once the
pad is in analog mode (the Analog button, F on the keyboard), as the game was made for the digital pad; F again gives the arrows back.

Known differences of its console, declared in every report (`known_hardware_differences`); neither core was measured against a console:

- **Frames:** PAL is 49.75 frames a second whatever the picture, where a console gives 50 when it is interlaced: what such a game counts in
  frames goes 0.5 % slow. (NTSC is 59.82, or 59.93 interlaced, as a console is within 0.02 %, since the pin of 26 December 2026; it was a round 60.) Our
  window gives the host kit's clock the engine's own length, frame by frame.
- **Loads** end sooner than Beetle PSX's: after its film, WipEout 2097's title screen comes in 5 seconds here and in 8 there. How long a console
  takes was not measured; the engine's seek times come from public documents, whose page says a measurement would win over them.
- **Loudness:** 1.2 to 1.5 times Beetle PSX's by scene. Most of it is explained: Beetle PSX takes its final mix down to three quarters. The CD music of
  Tomb Raider II, compared with the samples on the disc, comes out at 0.781 here and 0.586 there, 1.33 times. What remains by scene is not explained.
- **Dithering:** the console mixes neighbouring points where it shades; the engine's CPU renderer, which draws the console's own video memory, never
  does. The graphics card's picture has it (the Dithering row), but the game does not read that one back.
- **Light gun:** a console's gun needs light where it is aimed; this one sees everywhere in the picture, on a black scene too, where a GunCon may see none (Beetle PSX reads how bright the
  line is).

## 8. The exit from the experimental status (15 November 2026, supported from 1.7.6)

The owner played the delivered exports on 15 November 2026 (said of the Nintendo 64 and the PlayStation together):
« Je viens de tester la Nintendo 64 et la PlayStation sur plusieurs jeux. Donc, le comportement du jeu en lui-même, ça me paraît plutôt solide et plutôt réactif. Je n'ai pas eu de bug graphique. J'ai pu aussi faire une sauvegarde sur Gran Turismo 2 qui a fonctionné. » Asked whether to take the PlayStation out of the experimental status: « Oui, sors-la ».

What the exit rests on ([QUALIFICATION.md](QUALIFICATION.md#sony-playstation-evidence-behind-its-column-15-november-2026)): eight discs at 0
interpreted instructions on all 24 routes, every frame equal to the interpreter including the CPU state, F9 in a fresh process on all eight, the
same values on a Debian 13 PC, two games' saves read back in a fresh process, the routes read into play or named with their stop, the ps1-tests
GPU programs drawing what a console drew, and shared paths.

**Limits, written:**
- **Resolution, on the CPU renderer** (the graphics card draws by default since 1.7.7). It works on one thread. On the owner's PC 1x and 2x hold speed and 4x falls behind (« Le 2x tient
  très bien. […] le 4x, ça commence à ralentir et le 8x, c'est injouable »; frames up to 33 ms at 4x on one licence drive of Gran Turismo 2,
  a full race heavier). 8x is no longer offered. 2x is the advised raised resolution.
- **Native code** is the code the routes ran: code a game reaches later runs on the counted interpreter, shown in the window title, and becomes
  native at the next conversion with the player's F12 hints. What a game decompresses stays private in the shared paths.
- **Route depth.** Metal Gear Solid's routes go back to its title after the level select; Gran Turismo 2's stay in its credits (its races were
  driven by the owner and on a licence route).
- No hardware-fidelity claim, no latency measure, no game validated as played through.

## 9. The graphics card (1.7.7): what it rests on

- **The eight discs.** Each panel disc converted from the 1.7.7 tree, then its three routes (24 routes, 204,000 frames) played again
  with the graphics card (`--gfx renderer=0`): the RAM, the CPU state, the sound and the VRAM equal, on every frame, the CPU
  renderer's traces the conversion itself recorded (Windows, an NVIDIA GeForce RTX 3090). No run fell back to the CPU.
- **A real Linux driver.** Ape Escape converted on a Debian 13 PC with an Intel HD Graphics 520 (Mesa's ANV driver): its three
  routes (25,500 frames) with the card, the same four columns equal to the CPU renderer's, the picture the card's own. Linux tests
  now run in WSL Debian on the Windows PC, where Vulkan goes through Microsoft's D3D12 layer or Mesa's llvmpipe: that Debian PC
  stays the evidence for a Linux GPU driver.
- **No card.** In WSL the only Vulkan device is Mesa's llvmpipe (a device emulated on the CPU): the game refuses it, draws with
  its own CPU renderer and says so, and its trace equals the CPU renderer's on every column, picture included (Ape Escape, 3,900
  frames). `RETRORECOMP_TEST_VULKAN=none|device` gives the same fallback on any computer.
- **Switching in play.** Card to CPU and CPU to card from the graphics rows, while the machine waits in the menu, under each of the four filters,
  in a hidden window of the real Windows video driver (Direct3D 11): the game continues. The first 1.7.7 build closed there under
  xBR and Scale2x (the session opened again had no picture yet and those filters read it); the session now always gives a picture,
  the last one until the next frame (the owner's report of 15 November 2026: « dès que je switch de moteur […] le jeu se ferme
  tout de suite »).

## 10. Multiplayer: the digest and the host's settings (1.9.0, delay tier)

On the multiplayer branch (`spec/psx-mp-digest`). The PlayStation gives the host kit a **digest** (`rr_psx_digest`,
`psx_session.c`): FNV-1a 64 over, in this order, the R3000A's state and the GTE's 64 registers (each word little-endian), the 2 MiB
of RAM, the 1 KiB scratchpad, the 512 KiB of sound RAM (halfwords little-endian; read through one anchored line of Beetle's
`spu.c`) and the memory card of slot 1. No VRAM: the CPU renderer's copy grows with its internal resolution. It plays on the
**delay tier** (no in-process snapshot); the sticks travel with the pads (session ABI 7: four values per player, the
DualShock's own 8-bit precision), and the profile answers a session (`netplay_session`).

**What a match makes the same on every seat.**
- **The memory card: the host's.** The host's card travels to every seat before the boot digest (session ABI 8, `session_save` and
  `session_save_put`): every seat plays on it in memory, and no seat writes a card file during the match, the host included. When
  the match ends cleanly, the host's card, with what was saved together, is written back to the host's own card file
  (`session_save_commit`; the owner, 19 November 2026: « Oui, réécris la carte de l'hôte à la fin »), atomically, the file it
  replaces kept as `<card>.bak`; never after a desync, a refused boot or a lost connection, and never a guest's. No seat reads its
  card file again during the match; the host's restart carries the card as it is at that frame, the same on every seat, into the
  machine started again.
- **The host's settings that change the run**, sent before frame 0; a guest's graphics rows refuse them during the match (« Set by the
  host in multiplayer »), the host changes them (session ABI 9: its choice is kept as alone and not applied in this match; the kit
  sees its options differ before the next frame and the match starts again for everyone with them, its renderer included, a
  power-on as a restart): `pgxp` and `pgxp_texture` (the owner, 17 November 2026: PGXP is not turned off, the host sets it for everyone);
  `cpu_resolution` (1, 2 or 4: the CPU renderer's internal resolution changes the emulated drawing time; the host sends 1 when its
  card draws, and a seat whose card draws switches to the CPU when the host's is more); `renderer` (card or CPU), sent only when
  the host's PGXP is On, and always by a light-gun game; `aspect` and `crop`, a light-gun game only: an aim is a place in the picture
  shown, so its shape and its crop decide where the console's gun points. A host that sends nothing: the export's defaults on every seat
  (PGXP and its textures On, the CPU at 1x).
- **Not during a match**: switching the renderer on a guest, or the multisampling on any seat (both open the core again through
  a quick state; the host's renderer starts the match again instead, above), and the Analog button (it is not in the pad words a
  session carries).
- **Each seat's own**: the card's resolution, anti-aliasing and texture filtering, dithering, aspect and crop (these two the host's in a
  light-gun game). The card's resolution does not move a gun: an aim travels as a fraction of the picture (13 December 2026; before,
  Die Hard Trilogy with one seat at 1x and the other at 2x left step at its first shots, frame 6,899; after, 7,740 frames equal, also
  with another crop and aspect on the guest's PC).

**What it rests on** (17 November 2026, Ape Escape, 3,300 frames headless, a digest every 60 frames as the session takes them,
`--match` playing as a match does):
- The same run twice: 56 of 56 digests equal, PGXP Off and PGXP On.
- With PGXP Off, a card seat at 4x with MSAA 4x and a CPU seat at 1x: equal. Dithering Off and the native dithering on the CPU:
  equal.
- Measured as changing the run, and therefore set by the host: PGXP (9 of 56 digests differ, from frame 2,520), the CPU at 2x
  (53 of 56, from frame 180), and with PGXP On the renderer (card against CPU, 9 of 56, from frame 2,460; card seats at 1x, 4x and
  4x with MSAA 4x equal among themselves).
- Each setting pushed reaches the run of the seat it would otherwise differ from: a card seat sent the CPU at 2x, a CPU seat sent
  `renderer=card` and a card seat sent `renderer=cpu` with PGXP On, each 56 of 56 digests equal.
- The card is in the digest: played alone, a card file of other bytes gives other digests from the first one.
- The host's card through the session (19 November 2026, Gran Turismo 2 with the owner's own card, which holds his save; delay 2,
  3,000 frames, the host's restart at frame 600): PASS, both seats boot on the same digest, which differs from the boot without a
  card; only the host's folder holds a card file, and the owner's card is unchanged (its hash before and after).
- The write-back (19 November 2026, WipEout 2097, the save route of gate G7 played by the host through the session: OPTIONS,
  LOAD AND SAVE, SAVE; delay 2, 5,400 frames, the owner's empty formatted card as the host's): PASS, the host's card file after
  the match equals the card a solo run of the same route writes, its `.bak` equals the card it started from, the guest's folder
  holds no card file, and the owner's card is unchanged.
- Windows against Linux: Ape Escape converted in WSL Debian with GCC and played as a match on the CPU renderer gives the same 56
  digests as the Windows build (llvm-mingw), with PGXP On and with PGXP Off (PGXP's floating-point arithmetic included).
- Two copies through the session (`tools/netplay_game_smoke.py`, delay 2, 3,000 frames, scripted pads, the host's values on
  both seats): PASS with PGXP On and the card, PGXP On and the CPU, and PGXP Off; boot digests and the 50 digests equal on both
  seats every time, and the three runs' digests differ from one another (the host's values reach the run).
- The sticks (session ABI 8, `--sticks`: the scripted pads move four int8 values): PASS over 3,000 and 7,200 frames with PGXP On
  and the card. A temporary probe of the adapter (not kept) showed the same sticks and pad words reaching the machine on both
  seats. Ape Escape's run over those frames did not depend on them (its digests equal the run without sticks), while the
  scripted buttons did change it (32 of 50 digests differ from a run with no input): the pad was in digital mode there.
- 0 interpreted instructions in every match run.
Not shown yet: two PCs, a stretch of play whose run depends on the sticks, and a Linux graphics card with PGXP On (WSL has none
the game accepts).

### The other core, PSXRecomp (experimental, 29 December 2026)

The same tier and the same kit; the engine's own network play is not in the build. `native/psxr_machine/psxr_match.inc` holds all of it.

- **The digest:** the processor's registers and clock, the GTE's, the RAM, the scratchpad, the sound RAM, the picture's memory, the pads' mode, the disc in the drive, the
  memory card, the timers, the disc drive and the sound's voices and main registers. The picture's memory is in it, unlike Beetle PSX's: the CPU draws it at the console's own size whatever the rows say. The film decoder, the DMA
  channels' and the pads' own waits are not; what they do shows in the rest.
- **No option is the host's.** The rows change the card's picture only. PGXP did reach the console's memory at one place: the engine draws a straight textured quad as a rectangle, and
  with PGXP as two triangles, whose points take other texels. The digest showed it. The CPU is now given the rectangle it draws without PGXP ([UPSTREAMS.md](UPSTREAMS.md)).
- **The memory card** is the host's, in memory, as on the other core. In a match no seat makes nor writes a card file; the host's is written once at a clean end, its former one kept as `.bak`.
  A host's card that is in use, or that cannot be opened, leaves the match a blank one, and the game says so.
- **A protection's record** (`.sbi`) beside a disc is part of what the game runs: the room refuses two copies when one has it and the other not, and says so (« Disc protection files (.sbi) »,
  with how many each side has). The one without it puts the file beside the disc and converts again.
- **Refused in a match:** Restart (it starts the program again), Analog and Change disc (they are not in what a match carries), and joining under way.
- **Shown on one PC**, Tekken 3: 3,000 frames with the same input give the same 50 digests, on the CPU at 1x and at 4x and on the card at 1x, 2x, 4x and 8x, with PGXP, MSAA 8x, Supersampling and each filter;
  with the digest off, the same instructions, RAM, sound and picture; with other input, 39 digests of 50 differ. Two copies in a match (`tools/netplay_game_smoke.py`): 4,900 frames, the
  second player joining a fight and both fighting, 82 digests equal, and again with 60 ms and 15 ms of jitter between them; both seats drew with the CPU there. The host's card, no card, and two
  different cards: the guest's file is unchanged. `tools/psxr_controls_selftest.py` plays two such matches without a ROM.
- **Two conversions of one game are one version.** Until 29 December 2026 the code that comes from the disc was written down at moments of the PC's clock: 16 pictures of it one time, 17 the next, so
  other sources and a refusal by the room. Tekken 3 converted twice since, from two folders, the second with nothing made before: every generated file, every trace and the identity the same, and the
  same 42 digests. Two players who convert with other routes (another scan level) still have two versions.
- **A slower PC sees the same code.** The checked build played 1,980 frames with the program interpreted: as usual (61 s), on one core (60 s) and on one core with two busy loops beside it (175 s).
  The 27 pictures of code, every trace and the counts are the same. The translation of the disc's code gives the same C with 3 and with 6 jobs.
- **A graphics card on one side:** the host on the card at 4x with MSAA 4x, 3-point and PGXP, the guest on the CPU: 4,900 frames, 82 digests equal (one PC, an RTX 3090).
- **Not shown yet:** two PCs, conversions made on two PCs, Linux (this core is built on Windows only), and other games.
