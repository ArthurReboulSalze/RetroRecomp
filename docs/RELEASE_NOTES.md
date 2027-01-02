# RetroRecomp v1.21.0 — Game & Watch on your desktop, a scan that tells you what it does, one version of each game

**Most of your games stay as they are.** Only some arcade games (Konami, Mitchell, Sega System 16, 18, 24 and 32, X Board, Y Board) and the PlayStation
games made with PSXRecomp are offered for an update. On these arcade boards, only the games without a Start button change. For multiplayer, both players still need the same version of the game.

### New: Game & Watch and other LCD handhelds

- **The whole little console on your desktop,** in a window of its own shape. Drop a `.mgw` file of yours: it becomes one program. Nintendo's Game & Watch
  and other makers' LCD games; the 54 files we have all convert. The first conversion downloads the engine.
- Play with the keyboard, a controller, or by clicking its buttons. F1 shows the keys. Drag it, resize it with the wheel, right-click for the menu.
- **These games are emulated, not recompiled:** a `.mgw` is a simulation of the console, written by Luca « MADrigal » Antignano, and it runs on Andre
  Leiradella's gw-libretro. Retro-Recomp brings no game.
- Windows and Linux. On Linux we only saw them on hidden test screens, never on a real desktop: tell us how they look on yours. Not on Android yet.

### Compiled Games

- **Scan one machine.** Pick it at the left and the button scans that machine alone. « All » beside it still scans everything.
- **You see what happens:** the file being read, a real progress bar, the games found, and Stop. At the end, a sentence says what was added and which files
  were not recognised, and why. The log says it all too.
- **Much faster on a hard disk:** reading a folder of 33 games again went from 60 seconds to 1.5 on ours (one folder, development figure).
- A grey button now says why it is grey.
- **One game, one version.** Choose another core and convert a game again: the new one replaces the old one and keeps its name. Renamed copies made with the
  old core go too, to the Recycle Bin where the drive has one. Your newest save goes on, and an older one is kept beside it with its date. Quick states stay
  with the old core, so save inside the game first. If the conversion fails, your game stays.

### Multiplayer

- **A room sees a game you convert again,** by itself, on a PC with 1.21. You no longer have to leave the room and come back. The chat tells the others.
- Stopping a match while a game was starting could block the room. It no longer does.

### PlayStation

- **Namco's light gun (GunCon) works with PSXRecomp,** the experimental core on Windows. One game was tried, by a script: Die Hard Trilogy 2. Calibrate the gun in
  the game first. Konami's gun stays with Beetle PSX. In a match these games use the pad.
- F1 2000 starts on PSXRecomp and reaches a race, played by a script. In its time trial and race weekend about a tenth of the game is interpreted, and we have
  not played it from start to end.

### Arcade

- **Cabinets without a Start button,** such as the 4-player Teenage Mutant Ninja Turtles: Start lets you join, and no
  longer makes you jump while you play, once the game is updated. Checked by our test program, not by hand yet.

### On your disk

- **Old work folders are removed by themselves,** in the background, a minute after the start. Earlier versions left up to 300 MB for each Amiga 1200 game: 53 GB on our own PC. Your games, saves, settings
  and covers are never touched.
- **Covers for front-ends** now go to an `Artwork` folder, one folder for each machine, instead of `Games/media`. The ones Retro-Recomp wrote move by themselves at
  the first start; pictures you added or changed stay where they are. `gamelist.xml` names them for Batocera and RetroBat the next time it is written, when your
  games are on the same disk as Retro-Recomp. If ES-DE was set to `Games/media`, set it to `Artwork`. We have not tried it in a real front-end yet.
- **Folder icons are off** unless you ask for them, and the ones 1.20.0 placed are taken away.
- New icons for the Commodore 64, the Amiga CD32 and the CDTV.

Thanks to sanviler and Daxr1der, who found many of these.

---

# RetroRecomp v1.20.0 — the Sega Saturn (experimental), an Android beta, Amiga games on floppy disks, free BIOSes built in

**Convert your games again, once.** Every game you made before is offered for a new, full conversion, on every machine. What it had already learned is
kept, and so are your saves, settings and covers. A game you leave as it is keeps working, without the fixes below. Quick states (F8) made before are
refused on many machines once the game is converted again, so save inside the game first. For multiplayer, every PC needs 1.20.0 and a game converted with it.

You need your ROM or disc less often: arcade, Neo Geo and ZX Spectrum games can give theirs back too, and a game gives back the BIOS it was made with. A
few older games still ask for their file once.

### New machines

- **Sega Saturn, experimental,** on Windows and Linux, with your own BIOS. North American and Japanese discs, as CUE/BIN, CHD or CloneCD. Sixteen discs
  were converted and played by a script through their first scenes, among them Guardian Heroes and Panzer Dragoon II Zwei. We played a few by hand, such as
  Sega Rally, Virtua Cop 2 and Virtua Fighter Remix. Nobody has finished a game. Expect other discs to stop or to lose pictures. F3 offers a finer picture. Two players can meet over the network, and Virtua Cop 2 has its light gun.
- **What the Saturn does not do:** European discs, plain ISO files and games that need a cartridge. Of a game on several discs, only the first is used. The
  converter refuses a game that stays black. A slow PC may not hold full speed, and in a match it breaks the sound of both players. Sonic World, in
  Sonic Jam, is far too slow to play. A conversion took 25 to 67 minutes on our PC (development figure).
- **Amiga CD32 and Commodore CDTV, supported,** both brought by sanviler. Your own discs (CHD, CUE/BIN, ISO) and your own two ROMs for each. We played
  seven discs by hand, and nobody has finished a game. An ISO has no CD music. No match over the network, no video module.
- **Mitchell's arcade board, supported:** Pang, Super Pang, Block Block, Dokaben and four quiz games. The mahjong and poker games are refused.

### Your games on an Android phone (beta)

- **A separate app, free:** your PC makes the games, your phone plays them, on Android 10 or newer with a 64-bit ARM processor. Click the phone at the top of the window: it gives the app, then
  the phone gets its games over your home network. Nothing goes through the Internet.
- **Twelve machines for now:** NES, Game Boy, Game Boy Color, Master System, Game Gear, SG-1000, ColecoVision, MSX, MSX2, ZX Spectrum, Amstrad CPC and PC Engine cards. More will come.
- A pad is drawn on the screen, and a controller works: we played with a PS4 pad and a Mocute. Light-gun games are aimed with a finger.
- **Your saves in one file:** the app copies them out and brings them back. Do it before you remove the app or change phones.
- **A beta because** it was tried on three phones only (Android 10, 15 and the newest), and no game was played there from start to end. No match with a friend yet. The app is not on
  Google Play, so Android asks you once to allow its installation. [How it works](ANDROID.md).

### No BIOS file to find

- **Neo Geo:** NeoFree BIOS, our own free one, is built in. F11 changes between Arcade and Home.
- **Game Boy Advance:** emibios, a free BIOS by coolbho3k, is built in. About ten games play their music through the BIOS, and we could try none of
  them: if one sounds wrong, choose your own BIOS.
- New games use the free BIOS, even if you had set yours. « My own BIOS » in Options › Machines brings yours back. For a game made with your BIOS, a card
  asks once whether to keep it.

### Amiga

- **Games on floppy disks** (ADF, ADZ, DMS) convert with your own Kickstart. A game of several disks is one game, and it changes disks by itself. ADZ and DMS
  were tried only on files we made ourselves. IPF images are refused, and these games have no multiplayer yet. WHDLoad installs kept as `.hdf` images are read too.
- **RR-Chips, a second core for the Amiga 500 and 1200,** written by sanviler. It is supported, and new games use it. Your older games keep vAmiga, and
  you can change the core of one game at a time. Amiga 500 WHDLoad installs that need a Kickstart stay on vAmiga. On the CD32 and the CDTV it is an experimental choice.
- **Games repaired:** Street Rod 2, Leisure Suit Larry 5, Pinball Fantasies (Amiga 1200), Alpha-1, Super Stardust, Cannon Fodder's load
  menu, and Berlin 1948, which may still stop later on a fault of its own.
- The left and the right of the sound were swapped. A key pressed by mistake no longer quits a game.
- **The pad can be the mouse,** here and on the Atari ST: Ctrl+Alt+J. On the Amiga, the host's mouse works in a match too.

### PlayStation

- **PSXRecomp, a second core, experimental, on Windows only:** mstan's engine, which translates the game ahead of time. Beetle PSX stays the usual one.
  Few games were tried. It has no light guns, it needs a version 3.0 BIOS or none, and some games on several discs stay with Beetle PSX.
- **Changing discs works.** Before, the drive closed empty. A game that asks for its next disc gets it by itself, and the discs
  you keep as separate files make one game. The games you made one disc at a time stay, with their saves.
- Plain ISO files start, without their films and part of their sound. Some EBOOT games that stopped on a black screen after the logo play.

### The converter's window

- **A second style, Modern:** a bar at the left, thin icons, round corners. The window you know, Retro, stays until you choose.
- **A first start in a few panels:** language, colours, style, ROM folder, BIOS. They open once after this update too; « Keep my settings » closes them.
- **Options** is a list on the left with one part at a time. The queue shows each game's file and folder, and you choose the columns. Compiled Games has a new **Core** column: the engine each game runs on, with the names of the people whose work is in it. You can sort and search by it.
- **Your own copies of a game are kept.** Before, a new conversion deleted them without asking.
- A game you deleted leaves the lists by itself. The games folders show each machine's icon.
- An update of the shared base that stayed stuck repairs itself.
- **« Other », in the front-end,** starts any program of your PC with the pad.
- **Bundles:** several SG-1000, ColecoVision, Commodore 64 or ZX Spectrum games in one file, with a screen of covers.
- **Covers** are found for the Commodore 64 and the CD-i. Many boxes that existed were never found, on several machines: they are now.
- The question before the first conversion gives the size of the download. A lost connection is said, and the conversion can go on later.
- Going back to 1.15.6 is not supported: it would open with empty settings and lists.

### In the game

- **Pad buttons by place:** on the Super Nintendo, the NES, the Mega Drive family and the six-button CPS games, a button sits where the original pad had it.
  Pages you had changed stay as they were. PlayStation pads show their own signs.
- **Picture shape:** square pixels, or as wide as on a television, on six consoles. **Curved screen** is a row of its own.
- **Menus** answer to the mouse, and sooner to the pad. Rewind says when it is off, instead of doing nothing.
- **Fewer cuts in the sound** when a few pictures come late. A game too heavy for the PC still cuts.
- **CRT mask:** its stripes follow the screen's pixels, as before, or the game's.
- A restarted game comes back in front, on its own screen.
- Games are a little smaller, and open faster on Linux.
- With two light guns, player 2 has a Start key without a pad.
- **Master System and Game Gear** have the save menu with pictures.

### Your saves are safer

- **A save that a backup or an antivirus holds** when the game starts is never written over. The game tries again, then says that nothing is saved.
- A save cut short is set aside, and the game starts. A last session never replaces a newer save.
- **A game started from a network folder** (`\\NAS\...`) keeps its saves. Most kept none, without a word; a drive letter was never concerned.
- **A save that cannot be written** (disk full, folder read-only) is said once, on most machines.
- **On Windows, folders with an accent** or another alphabet work. On the NES the save was not kept there. On the three Game Boys
  it went to a second folder, and the game finds it again.

### Multiplayer

- **More ways in:** a room also listens on IPv6 and on the VPN address you type. IPv6 has not been tried on a real box yet.
- **The installer's firewall rule** did nothing since 1.15.0. To repair it, run the installer once and tick multiplayer.
- One pause of the network no longer slows the controls for a whole match. The host can remove a player.
- Line of Fire and Alien3 no longer close at the first match.
- A room in the online list no longer offers a place to watch.

### The other machines

- **Mega Drive:** seven refused cartridges convert, Home Alone among them. Gargoyles no longer skips its first level, and
  Ex-Mutants has its missing objects back. Four more games use six buttons. On a Chinese, Japanese or Korean Windows, games convert again.
- **Game Boy Advance:** many refused games convert, such as Donkey Kong Country and Golden Sun: The Lost Age.
- **Neo Geo:** Blazing Star no longer closes by itself, and its music no longer goes missing.
- **Commodore 64:** the disk drive's processor runs native code too, and some disks that were refused convert. The machine list now marks it as running on
  an emulator core, like the Amiga: its picture and sound come from VirtualC64.
- **Commodore 64 and Atari ST:** loading is sped up by itself, never in a match.
- **Atari ST:** a 50 Hz game no longer runs too fast on a 60 Hz screen. The Pawn saves, Trinity starts, and the disks of one game go together.
- **Arcade:** Street Fighter II World 910228 converts. Some System 32 pictures are corrected, and Turtles loses the bar at its left edge.
- **Mega-CD:** The Terminator starts.
- **CD-i:** discs with films can be tried with your own Digital Video ROM. Creature Shock's disc change works.
- **NES:** old dumps with a text in their header are read.
- **MSX2 and MSX2+:** Vampire Killer has its picture back, and a quick state puts its own disk back.
- **Linux:** the Amiga, the Atari ST and the Nintendo 64 convert with the build tools we install. The folder buttons always open something.

Thank you to sanviler and popcar2 for their code, to mstan and coolbho3k for their projects, and to everyone who sent a report.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted and shown per CPU and
per device.

---

# RetroRecomp v1.15.6 — a library that agrees with itself, and scans twice as fast

**Every export of 1.15.5 is kept:** no game, host or build stamp moves, so nothing is converted again or refreshed. Saves, settings and covers stay.

### Your library

- **One answer to « is this game converted, and where is it? »** for the queue and for a batch of conversions. The converter's own lists (games,
  folders, executables) are only copies now: a missing, damaged or outdated one is rebuilt, and it never wins over the files on the disk.
- **A full scan is about twice as fast:** 9.3 s instead of 17.5 s on a real library of 2,099 games (a development timing, not an official figure).
- **Fixed: a game could leave the list** when its executable was held for a moment by an antivirus or a network drive during a scan.
- **Fixed: one damaged row could stop the whole queue from coming back** at start.
- **Fixed: Nintendo 64 games lost their version and figures** when their conversion report was very large. They get them back at the first scan.
- **An unexpected error leaves a trace** in `datas/logs/bridge.log` instead of passing in silence.

### The window

- **A « Tips » checkbox,** in Options under « Internet warning », hides the tips at the bottom left of the window.
- **Help › Multiplayer:** the three ways to share the controls are laid out like the rest of the page, each with its explanation.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted and shown per CPU and
per device.

---

# RetroRecomp v1.15.5 — a big queue comes back at once, and can always be cleared

**Every export of 1.15.4 is kept:** no game, host or build stamp moves, so nothing is converted again or refreshed. Saves, settings and covers stay.

- **The queue comes back at start without reading your ROMs again:** what was learned about each file is kept with the queue, and a file that did
  not change is not opened. A queue of thousands of games on a NAS is back in seconds.
- **« Clear list » works at any time,** even while a scan or the start restore runs, and the next start shows nothing.
- **A new option, « Restore the queue at start »** (on by default), beside « Load the ROMS folder at start ».
- **No row is lost:** closing during a first scan keeps the files not read yet, and the queue is saved every few seconds while a scan runs.
- **The time of each line in the log is now off by default** (Options › Appearance).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted and shown per CPU and
per device.

---

# RetroRecomp v1.15.4 — a solid library: one identity per game, a queue that stays, batches that start at once

**Every export of 1.15.3 is kept:** no game, host or build stamp moves, so nothing is converted again or refreshed
([UPGRADES.md](UPGRADES.md#exports-of-1153-in-1154)). Saves, settings and covers stay.

### Your library

- **One identity per game, everywhere:** the queue, the front-end and the scans find a converted game by its ROM's SHA-256, whatever its title,
  its report folder's name or where you moved its exe. A ROM dropped again says « already converted ».
- **Duplicate report folders** (a game renamed between two conversions had two) are merged on the first scan: the extra ones go to
  `datas/reports-merged`, nothing is deleted or converted again, and 1.15.3 still sees every game. A game is never left out of the list because two
  reports disagree.
- **The queue stays as you left it:** it is saved when it changes and when you close, and comes back at start, with the ROMS folder's games added once
  when that option is on. A row whose file is offline (a NAS) waits until it is back.
- **« Convert all » starts at once:** the Kickstart, X68000 and CPS-1 checks that read every file before the batch now run per game, during its
  conversion; a missing firmware stops that game only.

### Neo Geo

- **A ZIP holding one `.neo`** (NeoSD files) and **the loose files of a homebrew cartridge outside the MAME catalogue** (Gladmort) are converted. The
  log says the set was assembled from its files, without a MAME check.

### The window

- **The time of each line in the log,** an option on by default.
- **A « Corners » slider** replaces « Rounded corners »: from square to pills.
- **The front-end's search tab** opens its text field when you click it.

### Fixes

- A test could write the player's own settings when started in some ways; the guard now recognises every test run.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted and shown per CPU and
per device.

---

# RetroRecomp v1.15.3 — games found from their exe alone, a BIOS folder tree, gamelist.xml

**Every export of 1.15.2 is kept:** no game, host or build stamp moves, so nothing is converted again or refreshed
([UPGRADES.md](UPGRADES.md#exports-of-1152-in-1153)). Saves, settings and covers stay.

### Your games and your ROMS folder

- **A converted game is found from its exe alone,** without its report: a small index travels in the `datas` of each machine folder, so a machine folder
  you moved is found again at once.
- **The front-end refreshes only the machine shown,** from a cache kept per folder. A machine it has never shown is scanned once, in the background, and
  it never opens on « All machines ». In a development timing on 6,000 synthetic games, refreshing one machine of 1,333 games took 1.6 s, against 168 s
  for everything before (a dev timing, not an official figure).
- **« Load the ROMS folder at start »** is an option, on by default.
- **After you add games,** the converter offers to remove the ones that are already converted from the list (« Remove them » or « Keep them »).

### BIOS

- **A BIOS folder tree** (`datas/bios`) laid out like the machine menu: family, maker, machine. Drop a BIOS in its folder and a conversion whose
  firmware field is empty finds it.
- **The search starts from the folders beside your ROMS** (Batocera's and RetroArch's `bios` and `system`), and firmware already set shows as set.
- **« Fetch the BIOS »** copies the ticked files into the tree and points the settings at the copies. Your originals are untouched, your own picks are
  kept and the free replacements are respected. The command line looks in the tree too.

### gamelist.xml

- **Written beside the converted games, ES-DE style:** metadata only, with the covers in `Games/media/<machine>/covers`. What is already in the file,
  yours or a scraper's, is merged and never overwritten.
- **A scraped gamelist beside the source ROM** (Batocera, Skraper) fills the game cards, and its picture is copied once into the cover.
- **An option, on by default,** and a « Write gamelist.xml now » button under the front-end options.

### The window

- **The update dialog** has two columns: the update actions on the left, « Release notes » and « Later » on the right. « Release notes » shows the notes
  in the window, and every button fits its card in all eight languages.
- **The credits' music line** opens ChipLoom, and the logo in Help is smaller.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted and shown per CPU and
per device.

---

# RetroRecomp v1.15.2 — the Commodore 64, selectable cores, the pad in the window

**Most systems' games are only refreshed,** quickly, from the paths they already know. **Converted again, once,** by your next batch: Master System,
Game Gear, SG-1000, ColecoVision, MSX, MSX2, MSX2+, 32X, Game Boy Advance, Amstrad CPC, ZX Spectrum, CD-i, Neo Geo, CPS-1 and CPS-2, and on Linux
the Mega Drive, the Super Nintendo and the NES. Each game keeps what it had already learned ([UPGRADES.md](UPGRADES.md#exports-of-1151-in-1152)).

Saves, settings and covers stay. Quick states (F8) of 1.15.1 may be refused: save inside the game first. For multiplayer, every PC needs 1.15.2.

**The window takes its new look once,** at the first start: a theme chosen before is not kept, pick it again in Options › Appearance.

### Commodore 64

- **Supported,** on the owner's play test of 16 December 2026: games on 1541 disks (D64 or G64, also in a ZIP, an M3U or numbered files) and single
  programs (`.prg`, `.t64`), with your own four ROMs ([COMMODORE_64.md](COMMODORE_64.md)).
- **The 6510 runs on code generated from our own tables,** on VirtualC64's core with the whole 1541 drive: PAL or NTSC, two players, quick states. Your
  disk images are never changed. Exported games are under the GPL.
- Not yet: tapes, cartridges, a second drive, the SID 8580, the Commodore 128. Native code, CPU fidelity, hardware fidelity, validation and latency are
  given apart ([section 5](COMMODORE_64.md#5-the-five-measures)).

### The window

- **The pad drives it:** the list, the front-end and the dialogs. L3+R3 held asks to quit. Help (**?**) lists the buttons.
- **Your own theme:** two colours, kept under a name. Square corners by default. A new app icon.
- **Systems by maker** inside each family, names without the maker, numbers in order; the Neo Geo sits under SNK.
- **Rename a game** (right-click): the list shows and sorts the new name.
- **Downloads in one strip** of the toolbar while they run (paths database, build kit, update), each with its Cancel.
- **Options:** Appearance, the Retro-Recomp account and the box art head the middle column; the covers kept on disk have a size limit.
- **A button opens your ROM folder.** The window comes back at its size and place, and the log pane is a little lower.
- **Status messages go to the log,** under the welcome block. The progress card gives true figures before a run.
- **A click on the header's lettering goes home.** A settings file that cannot be read is never written over.

### In the game

- **Previous look:** Shift+F3, and a pad combination you can assign.
- **Your keys, on consoles and handhelds:** every row's keys can be moved (Quick save, Fast forward, Rewind...). A key already in use asks before it moves;
  Home, or the pad's Y, puts one row back. Computers and arcade boards keep theirs fixed, except Quit, Restart and Screenshot.
- **New looks:** Hyllian in the CRT styles, between sharp and arcade; on handhelds, SameBoy and Authentic GBC, drawn by the graphics card.

### Selectable cores

- **The Master System and the Game Gear offer a choice of core** in their Options page: « RR-Banked » (default, recommended) and « Functions
  (smsggrecomp, mstan) », kept as the reference engine. Each core keeps what it learns apart. The « Extended native coverage » box is gone.
- **Command line:** `--core`, `--sms-core`, `--gg-core`; `games --json` is now schema 3.

### Retro-Anvil and Linux

- **Retro-Anvil, our own build kit.** On Linux, no system package to install: the converter offers one archive (about 67 MB, 560 MB installed) with Zig,
  CMake, Ninja and SDL2. Its games ask for glibc 2.28 (the converter itself for 2.38). It is meant for SteamOS and Bazzite too (issue 18); we have not
  tested a Steam Deck.
- **From the command line on Linux,** `setup`, `convert` and `batch` install the kit too ([COMMAND_LINE.md](COMMAND_LINE.md)).
- **On Windows,** the kit brings a ready-built SDL2. Each install step shows its progress.
- **Linux games are now built by the kit's clang** instead of gcc ([BUILDING.md](BUILDING.md#retro-anvil)).
- **ROMs can be dropped on the window on Wayland desktops:** it opens through X11 (XWayland) when it can; `RETRO_RECOMP_WAYLAND=1` keeps Wayland.

### Discs

- **Much quicker to scan:** a disc seen before is not read again, a CHD's map is decoded once, and the tracks of a dropped CUE are no rows of their own.
  In a development timing, reopening 10 CD-i CHDs on a NAS went from 4.3 s to 0.6 s (not an official figure).
- **CD-i games on several discs** are one row and one program with every disc: « Change disc » (N or the in-game menu), then reset. TOSEC names are read.
  A game that asks for its second disc while it runs was not tried.
- **Audio CDs** are listed as « Audio CD », on every disc system.
- **Missing hardware is said on the row:** « Ready · needs Digital Video » for a CD-i game that needs that cartridge, which is not emulated yet.

### Fixes

- **Arcade box art:** a set no longer takes its sequel's box.
- **Final Fight** in Test mode with other than 2 lives stayed on a black screen: a native STOP now waits for its interrupt (CPS-1, CPS-2, Neo Geo).
- **The pad** moves the list of converted games again.
- **System 24** games that load from disk convert at « quick » too.
- **At start**, the games of the ROMS folder that are already converted are no longer queued again.
- **An update** no longer seems frozen: a paths database already there is not downloaded again, and the download has a bar and a Cancel.

### Speed and documents

- **A short check on a quiet Windows PC** against 1.15.1 (one game per system) found about the same cost per frame: Super Nintendo +0.4 %, Mega Drive
  +0.3 %, Master System +0.8 %, PlayStation +2.3 %. The timing rows of 1.15.1 are kept. Linux was not measured.
- **Which systems still need your original files** to convert again is now said precisely ([FAQ](FAQ.md#do-i-need-my-rom-to-update-a-game)).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted and shown per CPU and
per device.

---

# RetroRecomp v1.15.1 — Japanese Mega-CD discs on the first model's BIOS, systems by family, quicker in-game menus

**Converted again, once:** the games of six machines, the Mega Drive, the 32X, the Mega-CD, the NES, the Amiga and the Amiga 1200. Each keeps what it had
already learned.

**Every other game is only rebuilt,** quickly, from the paths it already knows: its in-game menus changed, not the game
([UPGRADES.md](UPGRADES.md#exports-of-1150-in-1151)).

Saves, settings and covers stay. Quick states (F8) of 1.15.0 may be refused: save inside the game first. For multiplayer, every PC needs 1.15.1.

### Mega-CD

- **Japanese discs start on the first Mega-CD's BIOS** too, the 1.00p, the 1.11 or the 1.00c: press A on CD-ROM in its control panel. A Mega-CD 2 BIOS
  stays preferred when you have both ([MEGACD.md](MEGACD.md)).
- **A VRAM fill takes its time,** the documented one, instead of ending at once: that is what the first Japanese BIOS waited for. Five US discs gave
  the same picture and sound at every one of 3,600 frames with and without it.
- **Options** say which BIOS each zone holds, and the Japanese line accepts a 1.00p.
- **Faster disc scans:** a CHD's digest is computed on several threads (about ten times sooner, the same value) and remembered between scans, on the
  Mega-CD, the PlayStation and the CD-i. Discs are read four at a time: a Mega-CD folder on a NAS takes about 1.3 s a disc instead of 3 to 6.

### The window

- **Systems, not consoles:** the list holds arcade boards and computers too, so the window says « system » in all eight languages.
- **By family:** every list of systems (the system menu, Compiled Games' filter, Options, Game memory) shows the home consoles, handhelds, arcade,
  computers and adventure under their headings. The front-end has a shelf per family.
- **Each BIOS field in Options** says what it holds, zone by zone for the PlayStation and the Mega-CD. « Find firmware in a folder » gathers the
  files it finds one zone per folder into one folder.
- **Columns** resize by their edges again.
- **Games already compiled** that you add are asked about once: convert them again, or leave them out.
- **A press outside closes** the report form (it keeps what you typed), the release notes, every question, the file picker, ROM folders, Game memory
  and the leaderboard.
- **The batch as a card** on the left: done, a bar, one line per outcome and the time left. The status sentences go to the log and to the foot of
  Compiled Games.
- **Convert and Convert all** wear the band's own picture, which plays under the pointer.
- **A ROM folders button** in both views.
- **The podium** follows the site's order. The covers and the front-end's strip can be held and dragged.
- **Themes:** a random one at each start until you pick one, and a soft black and white theme instead of High contrast.
- **Failed games' reports** go several at once, without a message, and a thin R marks the games already reported. The converter asks the site less
  often.
- **One option** (Options › Retro-Recomp account) sends your discoveries and the number of games you recompiled per machine, never which ones; 1.15.0
  had a box of its own for the counts. The log says so once before the first number leaves ([what is sent](COMPILATION_LIBRARY.md#the-conversion-counts)).

### In the game

- **Shorter holds on the pad:** Quit, Restart and Quick load half a second, Quick save a quarter ([HOST_KIT D67](HOST_KIT.md#d67)).
- **F3 and F4 on the pad:** two new combinations, Picture (the next look, at a press) and Display (the next screen mode). F3 walks the looks on the
  PlayStation and the Nintendo 64 too.
- **Keyboard Quit and Restart** act at their press and hold Ctrl or Alt with a key. A 1.15.0 setting that does not is left unassigned, and said once.
- **F1:** the pad's part lists its combinations only, and Left and Right turn the pages.
- **Fit the picture** gains a Scale row that keeps the ratio, and the pad's right stick and triggers. The Display tile opens it (Space or X).
- **Frame on this screen in one press:** Ctrl+F4 (Ctrl+Shift+F4 on a computer whose F keys are its own, Ctrl+Alt+C on the ZX Spectrum), a Frame row on
  the pad, or Y on the Display tile. The frame is kept for that game only ([HOST_KIT D68](HOST_KIT.md#d68)).

### NES

- **MMC6 cartridges** (StarTropics II) and boards with wired mirroring (mapper 4, submappers 1 and 2) convert.
- **A game whose main route shows one still picture** is delivered, and said, when the reference interpreter shows the same picture over the whole
  route. It was refused as stuck.
- **A board the engine refuses** is told in a sentence, with the header's numbers.

### Mega Drive and 32X

- **A cartridge header that names nothing usable** for its RAM or its region is a note in the report, no longer a refusal. A region nobody recognises
  runs as NTSC 60 Hz, or at the standard you pick. Of 1,014 games of a large library, 12 that were refused convert, and the others convert the same.

### Amiga

From your reports ([AMIGA.md](AMIGA.md#4-known-limits)):

- **Ambermoon (DE):** the debugging aids of a patch list no longer stop the install.
- **Armageddon Man** is no longer refused: the observation bound counts instructions.
- **Treasure Trap** makes its save disk: every WHDLoad call sets the DOS error.
- **Roadwar Europa** no longer stops on « Unsupported Kickstart address »; that code stays interpreted and counted.
- **ExpMem** starts filled as WHDLoad fills it.
- **An Amiga 1200 conversion without a picture** names the Amiga 500 when the game asks for neither a 68020 nor AGA (Alpha-1).

### Documents

- « Machine » for the whole list, « console » only for a real console, and the README's table cut by family.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted and shown per CPU and
per device.

---

# RetroRecomp v1.15.0 — Eleven new machines, a new window, saves with pictures, and games that convert again without their ROM

**Convert your games again, once.** Every game, whatever the machine, is converted again in full, one time. On most machines the converter takes the
original back from the game itself, so you don't have to look for it ([the list](#convert-a-game-again-without-its-original)). Your saves, settings and
covers stay where they are.

**You had the beta?** Install this version over it. The games you made with the beta are converted again too, and their saves are kept.

### Eleven new machines, each with multiplayer

- **Philips CD-i** ([CDI.md](CDI.md)): discs as a CHD, or a CUE sheet with its BIN files, with your own player ROM (CD-i 220 F2 or CD-i 200). Not converted:
  discs that need the Digital Video cartridge, CD-i Ready, Video CD and plain ISO dumps.
- **Mega-CD / Sega CD** ([MEGACD.md](MEGACD.md)): discs of every zone as a CHD, a CUE sheet with its BIN files, or an ISO, with your own BIOS of the disc's zone. A
  Japanese disc needs a Mega-CD 2 BIOS (2.00 or later). Not converted: games that change discs, 32X discs, the RAM cartridge, CD+G and the mouse.
- **Sega 32X** ([SEGA_32X.md](SEGA_32X.md)): cartridges (`.32x`, or a ZIP holding one), with no BIOS to find. Twenty-five were converted so far. Not converted: 32X discs
  and After Burner's analogue stick.
- **Sega System 16 and System 18** ([SEGA_SYSTEM16.md](SEGA_SYSTEM16.md)): 119 romsets of the System 16A, 16B and 18, encrypted ones included. Laser Ghost takes
  up to three guns.
- **Sega System 24** ([SEGA_SYSTEM24.md](SEGA_SYSTEM24.md)): 24 romsets, the floppy-disk games included (Hot Rod, Bonanza Bros., Gain Ground). Not converted: the two
  mahjong games.
- **Sega System 32** ([SYSTEM32.md](SYSTEM32.md)): the single-board games, on a NEC V60 translated to native code. Not converted: Rad Rally, Air Rescue, F1 Exhaust
  Note and the Multi 32 games.
- **Sega X Board** ([SEGA_XBOARD.md](SEGA_XBOARD.md)): 22 romsets, among them After Burner II, Super Monaco GP, Thunder Blade and Line of Fire. Not converted: Last
  Survivor.
- **Sega Y Board** ([SEGA_YBOARD.md](SEGA_YBOARD.md)): 20 romsets, among them Power Drift, Galaxy Force 2, G-LOC and Rail Chase.
- **Konami 68000 boards** ([KONAMI.md](KONAMI.md)): 68 romsets, among them Teenage Mutant Ninja Turtles, Turtles in Time, Sunset Riders, X-Men and Run and Gun. Not
  converted: the six-player X-Men.
- **Konami GX400** ([KONAMI_GX400.md](KONAMI_GX400.md)): 19 romsets, among them Salamander, Nemesis, Gradius, TwinBee and Konami GT. Not converted: the Bubble System
  games.

What to know about them:

- **What you need for the boards:** recent MAME romset ZIPs (FBNeo's too on most of them), no firmware. The key file of an encrypted
  board and the EEPROM file of six Konami games (Sunset Riders, X-Men...) are part of the romset.
- **The disc is inside the game,** compressed, on the CD-i and the Mega-CD.
- **Native code:** a part of a game that the conversion did not reach runs on the counted interpreter. On some Mega-CD discs that is most of
  the game at first: convert it again after you played, and it learns from your session. On the 32X, a longer scan level reaches further, and a slow PC may not hold full
  speed.
- **Multiplayer:** two to four players on most of them, and turns for the one-player games. On the CD-i, everyone moves the same pointer. Only automatic matches were run
  so far: between two PCs for the Mega-CD and the 32X, on one PC for the others. Tell us how yours go.
- **What was checked:** the maintainer played a few games of each machine and accepted it. The comparisons were made with emulators (MAME
  0.289 above all), never with a real machine. Each page says what is left out.

### A new window

popcar2 rewrote the converter's window in Rust. It opens faster and stays responsive while games convert. Your settings, your games and your account are
read where they were, and the download is still one file.

On that base, the whole interface was then reworked and fine-tuned by RetroRecomp, screen by screen, so that everything is easier to reach and to read: the
tiles at the top and their drawings, the list of games and its panes, Options, Help, the front-end and its menus, the account's corner and the leaderboard, in
every theme and all eight languages.

- **Four tiles at the top** lead to the pages: the queue, your compiled games, the front-end and multiplayer. Point at one: its picture moves once, and its
  name appears.
- **Your name's style** from the site's shop is drawn in the window too, all eleven of them, beside your name and in the leaderboard. Those that move do so
  under the pointer.
- **Multiplayer beside your games:** it opens under the list, where you choose the game to host. The cover can be made narrower, or hidden.
- **ROM folders,** in Options: choose one main folder and, if you like, the way your front-end names its folders (Batocera, Recalbox, RetroPie, ES-DE, EmuDeck, RetroBat). The
  converter then adds a machine's games in one click and finds a missing ROM by itself ([INSTALLING.md](INSTALLING.md#rom-folders)).
- **Pause** the running conversions and go on later. A game that fails no longer stops the line, and you can add games while one converts.
- **Hacks and translations:** right-click a game and apply your own patch (IPS, UPS, BPS, PPF, xdelta). The ROM is only read; the patched copy becomes a game of
  its own.
- **The log** can be selected, copied and hidden, and every conversion keeps its own.
- **Covers:** readable titles, a search by the title you type, and your machine's icon for a game with no cover. « Remove the box art » takes one away, and no search brings
  it back by itself.
- **Beta versions, if you want them:** « Test versions (beta) » in Options, off by default, offers you the betas we publish between two releases. It never takes you back to
  an older version ([INSTALLING.md](INSTALLING.md#beta-versions)).
- **The program repairs itself:** if an antivirus removes one of its files, the next start puts it back.
- **Your games count, if you want them to:** a box in Options › Retro-Recomp account, off at first, sends how many games you recompile per machine, never
  which ones; they count for your score and can earn RR coins ([what is sent](COMPILATION_LIBRARY.md#the-conversion-counts)).
- **On Linux,** the window needs `libxkbcommon-x11`, which most desktops have. If it is missing, a message says how to install it ([LINUX.md](LINUX.md)).
- **The front-end** has « All machines » and, for light-gun games, « Shoot ». It opens where you left it, can host the game you chose, and can
  delete a game after a question (the saves stay).
- **The shared base of paths** stays in one file, about 320 MB today; before, it was unpacked and took much more. A download that is cut goes on where
  it stopped.

### Convert a game again without its original

When the ROM, the disk or the disc is no longer on your PC, the converter takes it back from the converted game. It is used only when its digest proves that it is
the same one.

- **From the games you already have:** Master System, Game Gear, SG-1000, ColecoVision, Game Boy, Game Boy Color, NES, Mega Drive, Super Nintendo, Game Boy
  Advance, Nintendo 64, PC Engine, PC Engine CD (made from a CHD or an ISO), MSX cartridges, MSX2+ disks, Amstrad CPC, Sharp X68000, PlayStation and Atari ST.
- **The original is asked for one last time, then no more:** the Amiga and the Amiga 1200 (the WHDLoad archive), PC Engine CD games made from a CUE sheet, and
  adventure games (their folder).
- **Always needs the file:** the arcade boards, the Neo Geo and the ZX Spectrum.

A disc needs its own size free in the temporary folder, plus 512 MB. A BIOS, a TOS or a Kickstart still comes from your own files. All this was checked on games
converted on Windows; on a game converted on Linux it has not been tried yet.

### In the game

- **Saves with pictures:** F2 › Saves shows ten slots and the quick save, each with the picture of the moment, with undo and redo. Made by popcar2. Not on the Master
  System and the Game Gear, which keep F8 and F9.
- **Rewind:** hold Backspace to go back, up to a minute. Off by default, and never further than the game's own last save. On the NES, the Super Nintendo, the Mega
  Drive, the PC Engine, the CPS-1 and the CPS-2.
- **Clearer menus:** smaller, with all the options in one list. F1 shows the keys from F1 to F12 at a glance, then your gamepad and this game's controls.
  F2 has a Help tile that opens it. A direction you hold repeats.
- **Real full screen:** an option that puts the screen at the game's own rate, 50 Hz for a PAL game, when the screen offers it.
- **Fit the picture:** F2 › Options › Graphics sets its width and height, one size for the window and one for full screen. « Frame on this screen » takes off
  the black borders.
- **Looks:** a lighter CRT style, light scanlines, and a soft LCD screen for the handhelds.
- **F10** takes a screenshot as you see it, and Alt+Enter switches to full screen.
- **« Shared / This game »** at the top of the options: settings for one game only, without leaving it.
- **Computers:** F1 to F10 now go to the game, and the shortcuts of Retro-Recomp move under Ctrl. F12 opens the menu too. A pad's button can press a key of the
  machine's keyboard.
- **Precision mode** turns our speed shortcuts off, on the NES, the Game Boy, the Game Boy Color, the Super Nintendo and the Mega Drive. The picture and the sound were
  the same with and without it in our checks.

### Light guns, wheels and pads

- **Steering wheels and pedals** have their own page in F2. A pad's triggers are the pedals of a racing cabinet.
- **Real light guns** that point like a mouse, with the white border a camera gun needs. Two guns aim separately.
- **Aim with a PlayStation pad:** its gyro or its touchpad aims a gun and moves the mouse of the computers and the CD-i.
- **More PlayStation gun games:** 87 editions known instead of 41, among them Die Hard Trilogy 2 with its gun in port 2. Most of the new ones were not tried on a disc.
- **Arcade guns:** Alien3, Laser Ghost and Line of Fire start with their guns already set.
- A turn of the mouse wheel reloads a gun, on every machine.
- **The light of a PlayStation pad** is a dim orange in the games and the front-end. F2 › Options turns it off, or leaves it as it is.
- **No more flash at each shot:** the white or black flash is hidden. One option brings it back, for a real gun on a tube television.
- **PlayStation light guns** now hit their target with the graphics card too. Before, no shot counted.

### Multiplayer

- **Online games:** publish your room, and players find it in the converter. You accept who enters. Publishing is off by default, and your address stays hidden unless you
  choose « Public ».
- **Nearby:** the PCs of your home that choose to be visible appear by themselves, and one call starts the game.
- **Join or watch a match that runs,** on fifteen machines ([MULTIPLAYER.md](MULTIPLAYER.md#hosting-and-joining)).
- **When two games differ, the room says why** (« Video standard: PAL here, NTSC on the host ») and converts yours again in one click.
- Every PC needs version 1.15.0.

### The other machines

- **Super Nintendo:** MSU-1 music with your own pack. Games that stopped now convert (Battle Grand Prix, the Batman: Revenge of the Joker prototype).
- **Amiga:** archives that hold several games, Kickstart 1.2 installs, CD32 installs with the seven-button pad, and many archives that were refused by mistake.
- **MSX2+:** SD Snatcher, with its sound cartridge.
- **Nintendo 64:** the C buttons, L and R reach the game again (they had not since 1.7.6). CPU speed ×2 or ×4 as an option. PAL games that time themselves keep the right time.
- **Neo Geo:** Street Hoop and Blazing Star keep their sound in enhanced mode. The Test button opens the system menu.
- **Mega Drive:** NBA Jam and the other cartridges of its kind save again. Rolling Thunder 2 shows its status bar.
- **Sharp X68000:** the right flippers of Pinball Pinball have a key, and « / », « . », « - » and « ' » can be typed on a French keyboard.
- **CPS-1:** Forgotten Worlds, Pang! 3 and the CPS Changer cartridges convert, as experimental games that nobody has played yet.
- **Smaller games:** NES games are two to five times smaller (four measured), and Super Nintendo ones shrink too. That is popcar2's work again, on three machines.

### Formats

- A disc kept as a ZIP with its CUE and BIN files, for the PlayStation, the PC Engine CD, the Mega-CD and the CD-i.
- `.m3u` playlists for the PlayStation, `.szx` and `.tzx` for the ZX Spectrum, a Nintendo 64 cartridge in a ZIP, `.swc`, `.lzh`, `.di1` and `.di2`.
- A format we don't read is now named with the reason, in your language ([FORMATS.md](FORMATS.md)).

### Fixed from your reports

Thank you for the reports: more than 130 of them were about faults this version fixes.

- **Game Boy Advance, MSX, MSX2, MSX2+, ZX Spectrum, Amstrad CPC, SG-1000 and ColecoVision:** a game already converted is no longer converted again each time you convert its folder.
- **Master System and Game Gear:** 22 good games were refused as frozen.
- **Amiga:** 40 archives were refused by mistake, and two more packers are read.
- **Amiga:** 28 games that stopped on a black picture or at the quick-state check get past it. Thirteen were converted from start to end; the others were only checked
  without building the game. Street Rod 2 and Leisure Suit Larry 5 still fail.
- **PC Engine CD:** nine discs stopped because our drive refused what they asked. Two were checked again; the others share the cause.
- **Amstrad CPC:** start programs that were not found.
- **Nintendo 64:** Banjo-Kazooie, Blast Corps, Donkey Kong 64 and Wetrix convert.
- **Mega Drive:** Zombies Ate My Neighbors and the homebrew Bonk's Revenge answer the pad, and Micro Machines Military and Micro Machines Turbo Tournament
  96 are no longer refused. A six-button pad read many times in a row is no longer taken for no pad (seen on a 32X game so far).
- **MSX2+:** the automatic disk change could take out a disk the game had just accepted. On SD Snatcher, a save could then land on a
  game disk ([how to mend it](UPGRADES.md#msx2-a-disk-the-game-took-is-no-longer-changed-under-it-1150)).
- **Super Nintendo:** the European Yoshi's Island was refused on its language screen. It should convert now; we could not check that very version.
- **NES:** the two WWF cartridges convert.
- **Game Boy Advance:** a conversion that hung on a late pass goes back to the last good one, and a game that saves no longer fails the last check.
- **« Cannot be reached »:** on some Windows PCs the converter could not reach our service while a browser could. The certificates it needs now come with it.
- **Options:** « Find firmware › Use », and the Check and Browse buttons of the Neo Geo BIOS, the QSound ROM and the Kickstarts, had done nothing since 1.11.0.
- **Clearer refusals:** a SuperGrafx game, a data disk or a wrong dump is said so at once.

What still fails is in [the list](KNOWN_FAILURES.md#the-list).

### Adventure games on Linux

On Linux, versions 1.11.0 to 1.12.1 could not convert a single adventure game. One of our own ScummVM patches had Windows line ends, and the build stopped there. It
is fixed, and a test now watches for it. Sorry about that.

### Your exports and quick states

- **Every game is converted again, once, in full.** What it had already learned is kept and used ([UPGRADES.md](UPGRADES.md#exports-of-1121-in-1150)).
- **Kept:** cartridge saves, memory cards, the disks games write to, settings, covers.
- **Quick states** (F8) of an older version may be refused. Save inside the game before you convert it again.
- A game you don't convert again keeps working as it was.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still
counted and shown per CPU and per device.

---

# RetroRecomp v1.12.1 — Big batches: clear progress while the shared paths load, and a fraction of the memory

### Big batches

- **Progress while a batch prepares:** the status line and the log say where the shared paths stand, with counts (« Shared
  paths: asking the server 640 / 1300 », then the import and the save), and the log keeps one line with its time for each
  step that took a second or more. Before, one unchanged line stayed for minutes on a large batch.
- **Other players' paths kept one file per game** on the player's PC (`datas/knowledge/imported/`), taken in as the server
  sends them: a batch of 1,300 Super Nintendo games takes all of them at a 315 MB memory peak (1.1 to 1.7 GB before).
  A full bank keeps what fits in queue order and takes the rest at the next batch, instead of dropping the whole fetch.
- **What the player downloads does not change:** one Retro-Recomp-base.zip, in the same format. The first launch moves the
  existing bank into the new layout once (about 30 s for a full bank; the former files are kept as `.migrated`).

### Your exports and quick states

1.12.1 changes every machine's game fingerprint once, because the file that reads the shared paths is a game input of every
machine; host and build fingerprints do not move, and no game changes what it does: each game reads the same paths, hints
and knowledge stamp as before (compared on 967 real games). Every export of 1.12.0, on all 27 machines, takes the quick
upgrade from the paths it already learned. Quick states of 1.12.0 are refused cleanly on most machines; cartridge saves,
disk copies, backup memory, memory cards and adventure saves are kept. Exports of 1.11.2 convert again in full
([UPGRADES.md](UPGRADES.md#exports-of-1120-in-1121)).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still
counted and shown per CPU and per device.

---

# RetroRecomp v1.12.0 — Faster conversions with a compiled-code cache, a cheaper PC Engine frame, one machine's change moves only its own games

### Faster conversions

- **A compiled-code cache** (ccache, pinned): a game converted again, or upgraded, reuses the code it already compiled. On a
  quiet PC, one conversion at a time, the second conversion of the same game took Sonic 2 (Mega Drive) 118 → 84 s (−29 %),
  R4 (PlayStation) 220 → 159 s (−28 %) and Zelda: A Link to the Past (Super Nintendo) 157 → 119 s (−24 %); the Mega Drive
  and Super Nintendo also skip their profile training. Each game gave the same executable, byte for byte, with the cache off,
  empty or full. Options › Common › Disk space: on or off, its size (5 GB by default, the player's choice, no upper limit),
  what it holds, « Clear the cache ».
- **Super Nintendo builds are reproducible:** the same game converted twice gives the same executable (the linker no longer
  reorders functions from the profile); frame time within noise on Zelda and Mega Man X2.

### PC Engine and PC Engine CD ([PERFORMANCE.md](PERFORMANCE.md))

- **A cheaper frame:** five patches to the engine's per-instruction bookkeeping (CD drive clock, synchronisation, timer, CD
  audio cursor, bus trace), with every output byte-equal (CPU state, picture, sound, quick states). Host CPU time per frame on
  a quiet PC: Blazing Lazers 3.75 → 3.31 ms (−12 %), Dracula X 5.70 → 4.63 ms (−19 %), Lords of Thunder 6.02 → 4.62 ms
  (−23 %). Not a latency figure. Three of them were offered upstream.

### Upgrades

- **One machine's change now moves only its own games:** each converter file counts only for the machines that use it, the
  code that decides and schedules is kept out of the games' fingerprints, and a machine's own code lives in its own files
  (inputs shared by every machine: 64 → 11). Four old gaps were closed on the way (files a machine used without them
  counting for it).
- **The X68000 takes the quick upgrade** like the other machines.
- **In a game, the mouse cursor hides** after 2 s without movement, and comes back at the first move and over the menus (not
  in light-gun games, which keep their crosshair).

**A word about this upgrade.** Sorry for one more round of upgrades: this release changes the fingerprint of every machine at
once. It is the price of the rework that ends this for good: until now, a fix to one console could touch the fingerprints of
all the others, so a small correction somewhere meant every game in your library got checked again. That came from how the
project grew, one machine after another on shared code. From 1.12.0 on, a change to one machine only touches that machine's
games. This time your games just take the quick upgrade, from what they already learned. Thanks for your patience!

**Your exports and quick states.** 1.12.0 changes every machine's fingerprint once, without changing what a game does: every
export of 1.11.2 (and 1.11.1), on all 27 machines, the X68000 included, takes the quick upgrade from the paths it already
learned. Quick states of 1.11.2 are refused cleanly on most machines (one key per machine changed with the fingerprints);
cartridge saves, disk copies, backup memory, memory cards and adventure saves are kept ([UPGRADES.md](UPGRADES.md#exports-of-1112-in-1120)).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used.

---

# RetroRecomp v1.11.2 — Reconvert from the front-end works again, a ring shows the recompilations running

### Fixes

- **Reconvert from the front-end:** in a window that opened straight on the front-end, Actions › Reconvert locked the whole
  converter (greyed buttons, no Stop, the window would not close) and converted nothing. The ROM search now runs and the
  window unlocks as from Compiled Games.

### The front-end

- **A ring at the top right** turns round the number of recompilations running (the converter's own counter); a green tick
  shows for 3 s once they are all done, and nothing is drawn otherwise.

**Your exports.** 1.11.2 changes only the converter's window: no game, host or build stamp moves.

- **Games made by 1.11.1**, on every machine, are shown as compatible with 1.11.2 at once; nothing is rebuilt.
- **Games made by 1.11.0** of twenty-two machines take the quick upgrade, as from 1.11.1: rebuilt from the paths they
  already learned, with no new discovery. Those of the Mega Drive, the PlayStation, the PC Engine CD and the Game Boy
  Advance are converted again in full once, unless 1.11.1 did it already; the X68000 as in every release
  ([UPGRADES.md](UPGRADES.md#exports-of-1111-and-1110-in-1112)).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used.

---

# RetroRecomp v1.11.1 — PlayStation and PC Engine CD games start again, Game Boy Advance games convert, more Mega Drive cartridges, cleaner looks on the 3D machines

### Fixes

- **PlayStation and PC Engine CD:** the games converted by 1.11.0 stopped at start (« holds no PlayStation pack »): 1.11.0
  wrote its identity record after the disc the game reads from the end of its file. These exports no longer carry it, and
  the update publishes them again. Without that record, a copy made without its report folder needs that folder again for a
  multiplayer match.
- **Game Boy Advance:** several commercial games (four of five player reports: Zapper, Zatchbell! Electric Arena,
  Yu-Gi-Oh! The Eternal Duelist Soul, Zoids Legacy) reached zero interpreted instructions, then failed the final check and
  were not built. The generated return from an interrupt, and from a BIOS call, took an interrupt already pending one
  instruction late; the ARM7TDMI and the reference take it at once. It is now taken right after the return, in a loop that
  never nests. Those four games and Aero the Acro-Bat now pass the final check (CPU fidelity of the generated code, against
  the reference). The defect is in the engine's code and was offered upstream.

### Mega Drive ([MEGADRIVE.md](MEGADRIVE.md))

- A header that starts after one space (` SEGA`, as the console's boot check allows) is recognised: Phelios and Target Earth
  convert. Two headerless Accolade dumps listed by their SHA-256 convert too (Ishido, Onslaught).
- Realtec cartridges (their mapper is not emulated) and two headerless prototypes (Frog Dude, Zombie High) are refused with
  their own message instead of a generic one.

### Looks on the 3D machines ([VIDEO.md](VIDEO.md#crt-and-lcd-looks))

- **PlayStation and Nintendo 64:** Scale2x and xBR smooth, pixel-art filters, are no longer offered on the graphics page; a
  saved one reads as sharp pixels.
- **Every machine:** Scanlines draw no dark lines on a picture of more than 300 lines (the 480-line pictures of the
  PlayStation and the Nintendo 64, the X68000's high resolution, Amiga interlace, the Atari ST's mono screen, ScummVM's
  640 x 480 games), as the CRT looks already did. Up to 300 lines nothing changes.
- **The CRT looks keep the internal resolution** of the PlayStation and the Nintendo 64 (2x, 4x, 8x) instead of a picture
  rebuilt at the console's size; a new **CRT picture** row chooses Internal resolution (the default) or Console resolution,
  a television picture. At 1x and on every 2D machine the picture is unchanged.

### The converter

- **The queue sorts by any column:** click a caption to sort, again to reverse; Console groups the machines. Convert follows
  the order shown; games that join a running conversion go behind it.
- **A chosen cover is applied to PlayStation and PC Engine CD games too:** the disc is set apart and appended again byte for
  byte, every disc file read back identical ([BOXART.md](BOXART.md#applying-a-cover-to-an-exported-game)).

### README

- The three videos open on the website, in the chosen language.

**Your exports and quick states.** 1.11.0 exports of twenty-two machines are upgraded without a new discovery (their game
side does not change; the new host, with the 3D looks on the Nintendo 64, comes with it). The Mega Drive, the PlayStation, the
PC Engine CD and the Game Boy Advance are converted again in full once, and the X68000 as in every release. Which 1.11.0 quick
states still load was not established for each machine: one the new export does not accept is refused cleanly
([UPGRADES.md](UPGRADES.md#exports-of-1110-in-1111)). Cartridge saves, disk copies, backup
memory, memory cards and the saves of adventure games are kept.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used.

**Windows security warning.** RetroRecomp is not signed with a paid code-signing certificate yet: "Windows protected your PC"
means *unknown publisher*, not *virus found* (**More info → Run anyway**). `SHA256SUMS.txt` lists every file of the release.
Converted games are built on your PC and cannot be signed: with Smart App Control on, Windows may block them. An antivirus
alert on RetroRecomp files is a false positive: please report it.

---

# RetroRecomp v1.11.0 — Light guns on the pad and in multiplayer, your last session resumed, ten colour themes, conversions that use the whole PC

### Faster conversions

- **A conversion now uses the whole PC:** Sonic 2 (Mega Drive) converts in 142.9 s instead of 228.2 s (−37 %), Mega Man X2
  (Super Nintendo) in 208.7 s instead of 284.8 s (−27 %), with the same generated code; a batch of 4 large games takes 16 % less
  time, a batch of 12 small ones 11 %, Bomb Jack (Atari ST) 10 %. Each measured once on a quiet PC, before and after these
  changes.
- **No fixed ceiling of eight at once.** « Automatic » (the new default) runs one game per processor core, a game waits for free
  memory by machine (the log says so), and one CPU budget shares the cores between the conversions running, read again at
  each phase. A lone conversion gets the whole PC; the batch's time estimate counts the memory limit.
- Super Nintendo and Mega Drive runs of a pass go side by side and reuse the reference runs of an earlier pass; most machines run
  their routes side by side within the budget (Amiga, Atari ST, X68000, Game Boy Advance, Nintendo 64, NES, CPC, CPS, MSX family).
- Options has « Convert at low priority » (off by default): processor priority only.
- Games added while a conversion runs join it, with a counter; « Stop now » is no longer undone by games joining the queue.
- After a batch, counting the discoveries costs only what changed, and the log says why games are counted again.
- An upstream source that an earlier release downloaded is brought to this release's revision by itself instead of being
  refused; one with local changes is still refused.
- The delivered file is the replayed file: publication no longer compresses a second time.

### Light guns ([HOST_KIT D37](HOST_KIT.md#d37), [GUNS_16BIT.md](GUNS_16BIT.md))

- **Aimed with the pad as well as the mouse**, on every gun (Light Phaser, Zapper, Menacer, Super Scope, Justifier, the
  PlayStation's GunCon and Justifier): the left stick or the d-pad moves the crosshair, A fires, B or Y shoots off the screen to
  reload, L1 held aims slowly. One gun per player; with two mice (Windows, X11) each mouse aims its own gun, and on X11 a slow
  mouse movement is no longer cut to whole pixels.
- A game where the gun is only an option (Operation Wolf and Bayou Billy on the NES, T2 and others) starts with pad aiming off,
  so the pad plays the game; F2 turns it on.
- **Super Nintendo:** one or two Konami Justifiers (Lethal Enforcers, which stopped on « Unsupported console gun »); the Super
  Scope's sight now sits on the pointer in a game that does not calibrate (T2 - The Arcade Game, checked by the owner by hand).
- **Mega Drive:** a second Justifier, on the second pad's stick or a second mouse.
- **PlayStation:** Beetle's GunCon and Justifier on the mouse or the pad, from a reviewed table of 41 serials (US, European and
  Japanese editions); Maximum Force (USA) tested, 0 interpreted on its conversion, the others listed, not tested.
- **In a multiplayer match:** one gun turn by turn (the default), a gun and a pad (Duck Hunt), or two guns (Lethal Enforcers);
  the lobby offers only the modes the game can play and says why. Your own crosshair is drawn at your own aim (display only;
  no latency figure is claimed). The owner played the gun games between two PCs on 29 November 2026 and found them working:
  a play impression, not a measure.

### Resume last session ([HOST_KIT D38](HOST_KIT.md#d38))

- A per-game row of F2, off by default: closing the game normally writes its last session, and the next start loads it once.
  Not a periodic save: a crash or a kill saves nothing, and the F8 slot is never touched.
- Never in a multiplayer match or a restart; a last session from another version is set aside and the game starts fresh.
- On every machine of the host kit, the Sharp X68000 included (its disks are checked first); not on the Nintendo 64, the
  PlayStation or Adventure (ScummVM). Checked by the converter's resume check on real conversions (saved, then resumed on the
  same state digest).

### The converter's window

- **Ten colour themes** in Options › Common (Retro, Daylight, High contrast, Ocean, Forest, Lava, Polar, Psychedelic, Green
  phosphor, Neon night), applied at restart, each kept at a contrast of at least 4.5:1; the games' own menus keep their colours.
- **« Save and restart Retro-Recomp »** in Options, offered once the theme changed.
- The header draws the Retro-Recomp name live, without the RR badge; help and credits show it too, and the credits lose their
  bouncing balls.
- Every scene follows the theme: dark scenes keep readable text on light themes, and the credits' decorations, the welcome logo
  and the multiplayer Internet warning take the theme's colours.
- Every pictogram redrawn smooth (drawn large, snapped to the pixel grid, then reduced); the toolbar's mode switch shows where
  a click leads, and Convert is a cartridge with a gear; Play and Add ROMs are drawn at their neighbours' size, and the
  front-end's pad buttons (A, B, X, Y, LB, RB…) are drawn in their colours.
- **Options › Common in two columns**, filling the window's width (one column again below 900 px); its lists are sized to
  their longest value in every language; the box-art password fields are masked with real bullets.
- Options opens faster the first time (692 to 423 ms, one indicative measure on a loaded PC).
- The log and the welcome logo use RetroRecomp Mono (Share Tech Mono, OFL), also spaced right on Debian's Tk 8.6.
- Tooltips appear in one piece; the rounded-corner option applies at once to every open window.
- Versions are sorted as numbers (1.10.0 no longer lands under 1.8); the converter's bar moves during any conversion, a
  reconversion from the games list included.
- The Multiplayer window redraws its cards when it changes size, its Local / Internet row no longer stretches, and a closed
  window is freed at once.
- The Knowledge menu's first, highlighted entry syncs the shared base of paths.
- The credits thank the AIs and agents in one general sentence, without model or company names.

### Custom settings per game ([HOST_KIT D36](HOST_KIT.md#d36))

- Right-click a game in the front-end or Compiled Games: « Custom settings » gives it its own settings file, copied from the
  console's; « Reset custom settings » makes the copy again. Interface language, which pad is which player, the audio device,
  F12 and the Neo Geo AES/MVS key stay common to the console.
- Used for every start by Retro-Recomp, never in a multiplayer match; a double-click keeps the console's settings. Adventure
  (ScummVM) reads it too.
- **Delete game…** now removes the game's custom settings with it.

### A game copied without its report folder

- **Found again by itself:** the next « Scan games » recreates a minimal report from the executable, marked as rebuilt. Its
  version and measures stay unknown, never invented; a reconversion replaces it.
- **Still joins a match:** from 1.11.0 every export ends with the record the multiplayer lobby compares (Adventure (ScummVM)
  excepted), so a game whose report was rebuilt plays together like any other. An older export, or one whose report cannot
  be written, gets a message saying what to copy instead of « not found ».
- **Delete game** accepts the Master System, Game Gear, Game Boy and Game Boy Color exports again: it refused them since 1.10.0
  because their executables carried no marker. An executable without the marker is accepted when it is exactly the file its
  report describes.

### The front-end

- The Actions menu fits the screen, with shorter labels in every language: a wheel around the chosen row (the default) or the whole list, chosen in Options; Home/End,
  PgUp/PgDn, LB/RB, the mouse wheel and clicks on its arrows move in it; what does not fit scrolls, with the selection in view.
- « Quit the application », below « Leave the front-end », with a Yes/No for the pad; the closing card and the stop question
  are driven with the pad too; Full screen sits left of Discord.
- « Open folder » leaves full screen first, so the file manager is not hidden behind it.
- A cover chosen in the front-end is applied to the converted games by rewriting their icon only, with no reconversion, a start
  check, a backup and an undo (not for PlayStation and PC Engine CD games, whose disc follows the program).
- Box-art searches ask as the game the dump is (its hashes, else its name), skip a server that stops answering for 10 minutes,
  and say when GitHub's hourly limit is reached; PC Engine CD games are looked up on IGDB too, and thumbnails.libretro.com,
  which answered « not found » to everything, is no longer asked.
- Box-art searches asked one after another wait in a queue, one at a time, and the details line shows how many wait.

### Command line ([COMMAND_LINE.md](COMMAND_LINE.md))

- `games`, `play`, `covers`, `sync`, `profile` and `doctor`, with `--json`, `--low-priority` and documented exit codes, on the
  window's own code paths; a section on driving it with an AI agent. `doctor` shows the memory and the conversions run at once.

### Machines

- **PC Engine and PC Engine CD:** Carl's current pcenginerecomp (`14098c9`) with our patch; its shared layout builds Street
  Fighter II's board in 48 s instead of 688 s (17.6 MB instead of 88.3 MB unpacked); its static discovery on standard HuCards
  (Blazing Lazers: 733,921 interpreted instructions to 150,675 on the same walk). Panel re-qualified: 7 discs and 15 HuCards,
  0 interpreted on their routes.
- **Master System and Game Gear:** cartridge RAM and its saves (Shining Force II starts); the Codemasters mapper (Micro
  Machines); no bound on the RAM windows learned; Sega Card `.sc` dumps; Prince of Persia (Europe) taken as a Master System game.
  New exports carry the ROM identity marker, so Compiled Games, the multiplayer lobby and Delete game know them without
  their report folder.
- **Game Boy and Game Boy Color:** new exports carry the ROM identity marker too, on Windows and Linux.
- **NES:** code in cartridge RAM compiled on six more boards; MMC1 work RAM no longer split on large CHR ROMs (Zelda II).
- **Mega Drive:** interleaved `.smd` files read; the Mega-CD boot ROM refused as firmware.
- **Super Nintendo:** the SPC700's `ADDW` half-carry fixed (carried from snesrecomp).
- **Game Boy Advance:** `SRAM_F_V` cartridges save, semi-transparent sprites stay blended in windows, HALT wakes on a masked
  interrupt; code without a generated function now makes its accesses through the bus (a CPU-fidelity fix).
- **MSX family:** R-Type's mapper; MSX-MUSIC (FM) for cartridges that name it, on the MSX and MSX2 too (emu2413 1.6.4); the
  mapper choice confirmed over 1,800 frames (5 of 139 cartridges corrected, 5 refused with a sentence); the firmware search ticks
  one machine's whole set and replaces C-BIOS entries; the MSX options name the usual BIOS files and their sizes (openMSX and
  blueMSX names; a file is still read by its content); an MSX2+ disk game with C-BIOS is refused before the build, and a
  refusal under C-BIOS points to « Find firmware in a folder… ».
- **ZX Spectrum:** `.tap` tapes.
- **Amstrad CPC:** 13 more of the owner's 212 disks get a start command; the extended and thorough levels add long routes.
- **CPS-1.5 and CPS-2:** the QSound boards' test menu (service switch, in F2); Eco Fighters, Puzz Loop 2 and `mvscjsing`
  (spinner and paddle) convert, and their mouse travels in a match.
- **Amiga 500 and 1200:** vAmiga v5.1 (our four fixes upstream); its Core built once and linked into each game; five games give
  the same replay files byte for byte.
- **Atari ST:** Hatari `36a8acf`; a blank save disk beside each game (The Lurking Horror saves and restores); the mouse's state
  under rollback.
- **Sharp X68000:** a blank disk for your saves (`user.xdf`), inserted by you only; the first byte of an ADPCM voice kept.
- **Amiga, Atari ST and X68000 in a match:** the host's mouse moves the computer's mouse for everyone.
- **Nintendo 64:** a Controller pak row per pad (memory pak, Rumble Pak, none).
- **PlayStation:** Beetle PSX `b76bfc5` (our GTE fix now upstream; GPU timing no longer depends on the renderer or the
  resolution); a **static discovery** option, off by default: on Gran
  Turismo 2's B-1 licence drive, never run by the conversion, 614.4 million interpreted instructions drop to 0.54 million, but
  the game takes about 15 to 20 % more time per frame while driving, and its program is three times larger; the Options tip says so.
- **Adventure (ScummVM):** games in a ZIP and PC CD images (ISO, BIN/CUE) convert; Ogg Vorbis, FLAC and MP3 sound (Sam & Max
  and Monkey Island CD now have theirs), libmad with Debian's security fixes; the CRT looks and their style; a pause while the
  window is not in use; a pad plugged in later; custom settings per game.
- **Adventure (ScummVM) options:** a « Screen effect » row above « CRT style », in step with Ctrl+F3, and the scaling list
  translated; a folder that is not a game, or a 7z or RAR archive, gets a clear message; Reconvert finds a game converted from
  a folder; the Spanish menu-language label fits its column.

### Linux ([LINUX.md](LINUX.md))

- Tested in WSL2 on Debian 13 and Fedora 45 on 29 November 2026: the full test suite under a virtual X server, graphical tests
  included, the window's smoke test, two real conversions on each, the last session resumed headless
  ([QUALIFICATION.md](QUALIFICATION.md#linux-in-wsl-29-november-2026)). No Linux graphics driver, sound or gamepad proof there.
- Fedora containers (Distrobox): fontconfig and Xft in the package lists, the OpenGL ES check by its headers, the `sudo` command
  when `pkexec` is missing, and no endless « Prepare them now? ».
- A game window that cannot be drawn says why in the game's log, falls back to the software renderer, and tries X11 once after
  Wayland.
- The window's busy pulse no longer flickers on Tk 9; rounded corners start off under XWayland for a new install.

### Evidence ([QUALIFICATION.md](QUALIFICATION.md#spot-check-across-machines-21-games-converted-from-main-29-november-2026))

- 21 games of 21 machines converted from main on 29 November 2026: 20 report 0 interpreted on the routes played, Bomb Jack on
  the Atari ST 1 opcode of 33,157,408. Not a random sample, and not a measure of hardware fidelity or gameplay.

**Your exports and quick states.** 1.11.0 moves the game, host and build stamps of all 27 profiles of 1.10.0, so no export of
1.10.0 stays current. On the first batch after you update, the exports of the Game Boy, Game Boy Color, SG-1000, ColecoVision,
ZX Spectrum, Mega Drive, Neo Geo and Nintendo 64 are **upgraded** from the paths they already learned; every other machine's
are **converted again in full once**, because this release changes what their games do or learn (the Sharp X68000's as in every
release, Adventure games for their new runtime). An F8 / F9 quick state of 1.10.0 is refused cleanly, with a message, except on
the Game Boy, Game Boy Color, SG-1000, ColecoVision, ZX Spectrum and Amstrad CPC, where its key did not move and it is expected to
load (read from the code, not tested); on the Game Boy Advance it was not established. Cartridge saves, disk copies, backup
memory, memory cards and the saves of adventure games are kept ([UPGRADES.md](UPGRADES.md#exports-of-1100-in-1110)).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used, in a match as alone.

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.10.0 — Six new machines, CRT and LCD looks, and a faster window

### Six new machines, each with multiplayer

- **ZX Spectrum**, supported ([ZX_SPECTRUM.md](ZX_SPECTRUM.md)): 16K, 48K and 128K snapshots (`.z80` versions 1 to 3, `.sna`, or a
  ZIP holding one). The Spectrum's own ROM is fetched once from a pinned source under Amstrad's permission, or is your own. Not
  converted: tapes, the +2A, the +3, disks.
  - The ULA's memory and I/O contention, and the floating bus sampled at the end of the I/O cycle, from published timings:
    Arkanoid, which syncs on it, runs at its speed.
  - The pad is the joystick of the snapshot's header (cursor keys, Kempston, Interface 2), or reviewed data when the game's own
    menu uses another (Head over Heels on Interface 2, Match Day II on its Kempston); a game that polls the Fuller port reads an
    idle box (Match Day II's menu cursor does not drift). Ctrl+Alt+K gives the keyboard to the game. Reviewed start presses let the
    conversion's routes reach play on three games.
  - Arkanoid's paddle is faster towards the ball than away from it (so faster to the right while the ball rests on it), and the
    ball leaves by itself after about four seconds: both are the game's own code, the same in MAME 0.289.
  - Limits: a snapshot is a game already loaded, so a game that loads its next level from tape stops there; a few frames show a
    one-line tear where a game redraws under the beam; its paths are not shared between players.
- **SG-1000**, supported ([SG1000.md](SG1000.md)): SG-1000 and SG-1000 II cartridges, 2 to 48 KiB, NTSC or PAL, no firmware
  needed; Pause is Enter or the pad's Start; its ports and Pause agree with MAME 0.289 (an emulator). Not converted: the SC-3000's keyboard, BASIC and cassette,
  cartridges with their own RAM.
- **ColecoVision**, supported ([COLECOVISION.md](COLECOVISION.md)): cartridges of 4 to 32 KiB with your own BIOS (8 KiB, checked by
  its hash, never shipped; the converted game holds your BIOS, so it is for you only); the keypad on the digit keys, or on screen with the pad's Y; one M1 wait state, the wait of each sound write and the
  controller bytes as MAME 0.289 has them. Not converted: the Super Action Controller, the roller and driving modules, the Super Game
  Module, MegaCart and other homebrew boards, the ADAM.
- **Amstrad CPC 6128**, supported ([AMSTRAD_CPC.md](AMSTRAD_CPC.md)): DSK and EXTENDED DSK disk games, on your own firmware or on
  the 6128's system ROM and AMSDOS fetched once from a pinned source (Caprice32, under Amstrad's permission for emulators) when you
  choose none; the start command is typed by itself.
  - What a game writes on its disk is kept in a copy beside it and read back at the next start (Sport of Kings' save).
  - The pad's main button is the stick's default fire (pin 6), the second button the other fire. Mono sound by default, the
    headphone jack's stereo in F2.
  - Beyond the panel, Carrier Command, Dark Side and Rigel's Revenge convert with 0 interpreted instructions on their routes.
  - Two optimisations of its picture and memory reads, proven to give the same output (not timed).
  - Limits: disks load faster than on a real CPC (no rotation or step time), so a protection that measures disk timing is not
    answered; tapes (.cdt), snapshots (.sna), the CPC 464's firmware, the Plus range and the GX4000 are not converted; its paths
    are not shared.
- **Game Boy Color**, supported ([GAME_BOY_COLOR.md](GAME_BOY_COLOR.md)): `.gbc` cartridges, and Color-only cartridges in a `.gb` or
  a single-ROM ZIP (a Color-enhanced cartridge kept as a `.gb` stays with the Game Boy), on the Game Boy's engine with the colour
  hardware; MBC1, MBC3 with its clock, MBC5, battery saves, no boot ROM needed. Not
  converted: infrared, the tilt sensor, the Printer, the Camera, Super Game Boy borders; a rumble cartridge converts, but the pad
  does not vibrate.
  - Eight fixes of the engine for the Color only (the double-speed sound order among them), 417 colour-hardware checks; 115 of 116
    public Mooneye and blargg test ROMs pass (`cgb-acid2` differs on 40 of 23,040 pixels). The Color's fixes leave the Game Boy's
    engine untouched.
  - Shared controls, or two Color consoles of the same game on the link cable (not with a Game Boy). Its paths are shared, in
    the base's experimental tier.
- **PC Engine CD / TurboGrafx-CD**, supported ([PC_ENGINE_CD.md](PC_ENGINE_CD.md)): CD-ROM² and Super CD-ROM² discs, with your own
  System Card 3.0 (checked by its hash, never shipped; measured with the Japanese card only). Not converted: the Arcade Card,
  SuperGrafx, multi-disc games.
  - Discs from a CHD (version 4 or 5, read by our own provider on libchdr), a CUE sheet with its BIN files (packed into the game) or
    an ISO; one executable holds the disc and the card. A disc without a save starts with a formatted backup memory, in
    `datas/saves` (without it Dungeon Explorer II refused to save).
  - The multitap per disc, from a reviewed table: Dungeon Explorer II plays at three and four.
  - Every disc of the panel of nine has a route that reaches play; the long route is built segment by segment: Dracula X types a
    name on its file screen, starts and reaches its first fight.
  - The HuC6280 vectors run again on this machine: the translated code differs from the interpreter in none of 56,767 cases.
  - Its drive, CD audio, ADPCM and backup memory were compared with MAME 0.289 on three discs.
  - Limits: no real CUE or ISO converted yet (only authored discs), the USA System Card not tried; a disc game records no player's
    record (F12 has no effect) and shares no paths.
- **Native code and checks, on their panels**: every panel game reports 0 interpreted instructions on its conversion routes,
  and the native run equals the reference interpreter frame by frame there; code no route reached runs on the counted
  interpreter. Windows and Debian 13 (in WSL) gave the same results on the games compared, the SG-1000 and ColecoVision ones taken
  again on the release candidate, without a screen. The four Z80 machines pass the 51,328 SingleStepTests vectors through their own generators. Hardware
  was compared with MAME 0.289 only, never with a real console. Elite's Spectrum snapshot halts in its own decryption, in MAME too,
  and its report says so.
- **Multiplayer**: two seats with rollback on the six, four on Dungeon Explorer II; the host types on the CPC's keyboard; the
  SG-1000's Pause and the ColecoVision's keypad per player. Proven by the automatic runs on two PCs (12 matches of 12, then 11 of
  11: every state digest equal, save, load and restart on the same frames), and the Game Boy Color's cable by one scripted two-PC
  match of Tetris DX (65 digests equal); not by the owner's own play on two PCs.
- **The owner's play test**: on 27 November 2026 he tried the games delivered for him (three a machine, six on the Spectrum)
  and accepted each machine. A play impression, not a measure.

### The shared Z80 chain (Master System, Game Gear, MSX family and the four new Z80 machines)

- **No bound on the code learned from RAM.** The chain kept at most 4,096 learned windows, and silently dropped the rest: Carrier
  Command's routes (CPC) go from about 1.7 million interpreted steps each to 0. Every machine of the chain gains it, the MSX family included;
  a game under the old bound generates the same files.
- **A game's resources are rebuilt when an embedded file changes** (its ROM, picture or icon), on the ZX Spectrum, SG-1000,
  ColecoVision, MSX family and CPC: a work folder converted again no longer links the old ones.
- **Shared pieces, written once**: the AY-3-8910 (MSX, ZX Spectrum, CPC) and the TMS9918A (MSX, SG-1000, ColecoVision) as shared
  chips, with the MSX's output unchanged; the sound chips' levels to samples (`audio_box`); the copies of written disks (lifted from
  the MSX's code, used first by the CPC); the on-screen keypad and the five-language text rows of the adapters.
- The chain gains 16-bit I/O ports, the /NMI pin, per-instruction cost tables and a bus-cycle model for memory contention, the
  cost tables and bus cycles checked against the SingleStepTests vectors, the others by ROM-free checks against the reference CPU; the Master System, Game Gear and MSX generate the same code.
- Runtime-feedback kinds 28 to 31 are reserved for the ZX Spectrum, SG-1000, ColecoVision and CPC; as on the MSX, nothing is
  recorded from play on them yet.

### CRT and LCD looks, in F3 ([VIDEO.md](VIDEO.md#crt-and-lcd-looks))

- F3 continues after xBR smooth with **CRT flat** and **CRT curved**, and **LCD screen** on the Game Boy, Game Boy Color, Game
  Boy Advance and Game Gear; on the 3D machines they are values of the graphics page's Filter row.
- Stage 1, on every graphics driver: beams, a phosphor mask, glow and a vignette drawn with SDL alone (about 4 KB per packed game).
- Stage 2, with a graphics card: the CRT looks drawn by CRTS (Timothy Lottes' crt-lottes-fast, public domain) on Direct3D 11 on
  Windows and OpenGL elsewhere (OpenGL proven on a Windows driver; a Linux graphics card is not measured yet); stage 1 when there is
  no card, under Variable refresh, or if the driver refuses the shader. About 6 KB more per packed game; all the looks together
  about 13 KB.
- A style per look, kept per console on the options page (about 3 KB more per packed game): **CRT style** Soft, Sharp or Arcade
  (the arcade boards start in Arcade); **LCD style** Real screen (the handheld's own panel, with its short trail) or Grid.
- Presentation only: nothing enters the game, its states or the multiplayer digest, and each player of a match keeps their own
  look. F3's notice names every filter in the five game languages.
- Cost, a light measure on a busy PC (medians): the CRT pass takes 0.13 to 0.46 ms of graphics-card time a frame from 1080p to
  4K, under 0.65 ms of CPU, with no queued frame added. Frame cost only; physical latency is not measured. On Direct3D 11 the pass
  is compiled once a run, 0.1 to 0.2 s: before the first frame when the game opens on a CRT look, otherwise at the first switch to
  one. Stage 1's first CRT frame takes 20 to 70 ms up to 1440p and up to 0.2 s at 4K (the mask built once).

### In the game

- A pad plugged in during play, or moved to another USB port, reaches the game: an unplugged pad frees its player (no phantom pad
  stays waiting), a new pad takes the first free player, player 1 first, and a pad that comes back takes its old player again if
  that player is still free. A pad you chose or remapped keeps its settings when it comes back, matched by its vendor and product;
  while it is away a stand-in plays, shown « X (in place of Y) » on the pad page. In multiplayer your seat follows the new pad.
- Sprite flicker reduction: F5 on the SG-1000 and the ColecoVision, as on the Master System; a row of F2's options page on the
  MSX, MSX2 and MSX2+, where F5 stays fast loading. Picture only, off by default.

### Multiplayer

- The delay is measured again once a guest's game has booted, so a slow start no longer inflates it (Bomb Jack on the CPC: 10
  frames before, 2 after, on two PCs).
- A guest that finds the games out of step tells the host before it leaves: the match ends as « desync », not as a departure
  (tested with both arrival orders).
- A room whose port, or the UDP twin of its port, falls in a block Windows reserves (Hyper-V or WSL, for example) tries the asked
  port first, then random ports in the dynamic range, instead of failing to open.
- The rooms accept the six new machines' games: each conversion carries the identity the room checks.

### The converter

- **A batch no longer freezes the window.** The log's lines are written in batches and the panel keeps the last 5,000 (the whole
  session stays available for problem reports): 3,000 lines arriving together held the window 2.8 s, now 59 ms.
- **Options opens at once**: a machine's page is built the first time it is chosen, no longer the 27 pages at every opening
  (2.2 s to 0.9 s).
- **Compiled Games opens about twice as fast** with a large collection (1.75 s to 0.81 s with 1,322 games); the quiet refresh
  yields to the window and reads the games' files again at most every 20 seconds.
- **Favourites are instant**: marking 100 games saves the collection once (10 s before, 0.2 s now).
- **A deleted game leaves Compiled Games** at the next scan, Rescan or return to the window; it stays greyed only while its
  drive or network share cannot be reached.
- **Compiled Games: Delete game…** (right-click, or the Delete key): the executables and conversion reports of the selected
  games, after a dialog that lists them, into the Recycle Bin or the trash where there is one; the saves stay unless « Also
  delete the saves » is ticked. The ROM, the library and the shared paths are never touched; only files the game's report and
  executable show to be Retro-Recomp's own, inside the output folders. On a network or removable drive the deletion is final, and
  the dialog says so. Refused while a conversion, an update or a scan runs, and for the game that is running. Not offered in the
  front-end.
- **Options > Common > Rounded corners**: off for plain rectangles drawn without pictures, from the next start (Options then opens
  in about 0.4 s).
- Closed windows no longer leave memory and handles behind, and a rare abort when a window was freed from a background thread
  is fixed.
- The ZX Spectrum and the CPC convert through the batch and the window like every machine.

The window's figures are medians on a loaded PC with a collection of 1,322 games, before and after each change, not a quiet-PC
timing.

### Automatic detection ([UPGRADES.md](UPGRADES.md))

Audited on a player's library of 12,347 files and a frontend's firmware folder of 1,503:
- **MSX**: 76 more MSX1 cartridges are recognised by their content when nothing else names the machine; the MSX system ROMs (disk,
  MSX-MUSIC, BASIC extensions and others) are refused as firmware. R-Type is still not converted: its mapper is not supported
  ([KNOWN_FAILURES.md](KNOWN_FAILURES.md)).
- **Mega Drive**: the Mega-CD boot ROM is refused as firmware.
- **Super Nintendo**: the BS-X BIOS, the Super Game Boy cartridges and the Sufami Turbo base are refused as firmware; Sufami Turbo games are
  refused as unsupported.
- **PC Engine**: a System Card dropped as a `.pce` is refused as firmware, and an older System Card or a Games Express card gets
  its own sentence; the firmware search still finds the card.
- **Sharp X68000**: an X1, PC-88 or PC-98 `.d88` is no longer taken for an X68000 disk, while a raw 2HD image named `.d88` is still
  read; a playlist is the X68000's only when it lists X68000 floppy images and nothing else, and a playlist of discs, a mixed one
  or an empty one is refused with its reason.
- **Amiga 500 and 1200**: the install's slave is chosen as the conversion chooses it: an archive with the game's slave beside an
  intro, an editor or a save-disk maker, or with the same slave also kept in its data folder, is no longer refused (29 of the 40
  multi-slave archives of a 4,788-archive library); an archive of several games is still refused, and now says it holds several
  slaves, in eight languages.
- **Amstrad CPC**: the disks of a game named « (Disk 1 of 2) » are queued one by one, no longer grouped into an MSX2+ playlist.

### Linux ([LINUX.md](LINUX.md))

- Tested by us on Debian 13, Ubuntu 26.04 and Fedora 45 (WSL2: converted and ran headless; no GPU, sound or gamepad proof
  there); works on Bazzite by a player's report, Internet fixed in this version.
- On Fedora, Bazzite, Arch, openSUSE and Alpine the converter now finds the system's certificates: covers, the shared base,
  updates and sources download there. Before, every request failed and showed as « no connection ».
- On Fedora and Bazzite the build packages are checked with dnf, and the missing ones are named.
- The progress lines are in the player's language.

### The shared base of paths

- 1.9.1 refuses a full shared base above 1 GiB unpacked, so a player without a local base got a full discovery, longer. This
  version reads it again (a ceiling of 8 GiB against a hostile archive, the disk's room checked first, a base too large named
  as such), and the server now publishes a slimmer base.

### PlayStation: CHD discs ([PLAYSTATION.md](PLAYSTATION.md))

- CHD discs (versions 4 and 5, every codec: LZMA, Deflate, FLAC audio, Zstandard) convert like the CUE/BIN set they were made from:
  the same game key, routes, states and multiplayer identity, and the same exported game byte for byte. The game holds the decoded
  disc, not the CHD. Not covered: a CHD with a parent, GD-ROM or DVD CHDs, a multi-disc set of CHDs, sub-channel data (LibCrypt).
- One CHD reader, shared with the PC Engine CD and decoded by libchdr in the converter, never in a game; the PC Engine CD's output
  is unchanged. Discs of other machines (Saturn, Sega CD, Neo Geo CD, Dreamcast) are refused by their content instead of being
  labelled PlayStation or PC Engine CD.

**Your exports and quick states.** 1.10.0 moves the game, host and build stamps of every machine of 1.9.1, so on the first batch
after you update the exports of the Master System, Game Gear, Game Boy, NES, Mega Drive, Super Nintendo, Neo Geo, CPS-1, CPS-2, PC
Engine, Game Boy Advance, Nintendo 64, PlayStation, Atari ST, the two Amigas and Adventure (ScummVM) are **upgraded** from the paths
they already learned, the Sharp X68000's are converted again once, and the MSX family's are upgraded too (the A/B of v1.9.1 against the release head gave the same generated code on Nemesis, Aleste and Family Stadium Professional Baseball).
An F8 / F9 quick state made in 1.9.1 is refused cleanly, with a message, on the Mega Drive, the Super Nintendo, the PC Engine, the
two Amigas, the Atari ST, the Nintendo 64 and the Sharp X68000. A Game Boy state of 1.9.1 loads (checked on one game); on the other
machines nothing their state's key or layout depends on changed, so it should load (read from the code, not tried with a state).
Cartridge saves, disk copies, backup memory and memory cards are kept ([UPGRADES.md](UPGRADES.md#exports-of-191-in-1100)).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used, in a match as alone.

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.9.1 — Sharing fix, the podium's shop items and a Discord button

- **Shared base: the automatic sending works again.** In 1.9.0 it stopped with « 'int' object is not iterable » once a
  Game Boy Advance conversion had found new paths (a root is one number, the sending expected a list); the discoveries
  stayed pending and now leave with the next send. Nothing is converted again.
- **Leaderboard: the podium shows what its players bought.** The frame and the portrait animation each of the first three
  equipped in the shop (« shine » once when the pointer arrives, « spin » while it stays), as on the site. Players without
  a photo show the portrait the site generates for them.
- **A Discord button** in the toolbar, left of Knowledge, opens the RetroRecomp Discord server.

**Your exports and quick states.** No stamp moves: exports and quick states of 1.9.0 stay as they are.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still
counted and shown per CPU and per device wherever it is used.

---

# RetroRecomp v1.9.0 — Multiplayer: play your converted games together, on the local network or over the Internet

### Multiplayer, on every machine ([MULTIPLAYER.md](MULTIPLAYER.md))

- Rooms on the local network or over the Internet, joined with an encrypted invitation key; nobody joins without it.
- Internet: the box opens the port (UPnP, then NAT-PMP), or IPv6; three warnings first; the window says what to try when the
  host cannot be reached; an optional firewall rule in the Windows installer.
- Up to four players (NES Four Score, Mega Drive Team Player, 4 Way Play and J-Cart, Super Nintendo and PC Engine multitaps, CPS
  boards, Nintendo 64), two on the others.
- Three play modes: one controller per player, everyone at once, or turns with F2's Pass and Give the controller.
- Rollback on the 2D consoles, arcade boards and computers; a frame or two of delay on the PlayStation, Nintendo 64 and Game Boy
  Advance.
- The handhelds' link cable: Game Boy, Game Gear and every Game Boy Advance game (counted interpreter where the cable code was not
  seen), each PC drawing its own console; played on two PCs by the owner on 21 November; multi-pak only, no multiboot yet.
- The host leads: Restart, and F8 / F9 quick saves for everyone, kept in memory for the match.
- The host's game saves for everyone, written back to the host's file at a clean end.
- The host's settings for everyone (PGXP, Amiga CPU speed, Neo Geo boost and machine, CPS DIP switches…), changed in a match with a
  restart for all.
- The host types on the computers' keyboard (Amiga, Atari ST, X68000, MSX).
- In-game chat (Y, or R3 + Select) with ready-made phrases or free text.
- A state check against the host every second; a match stops with a reason rather than drifting.
- Game logs in `datas/logs/games`, with how each match ended; a Multiplayer card in Help; the Amiga's F1 says how two play.
- Not carried yet: mouse, light guns, a guest's keyboard; no restart in a Nintendo 64 match, no disc change in a PlayStation match.

### In the game

- F2's main page, MENU: one Controls tile for the players' keyboard and pad pages, a Display mode tile (window, pixel perfect, fit,
  stretched, as F4), a redrawn Restart tile, Quit the game as the last tile.
- The pad opens F2: a new Options control, the Guide button by default.
- Sound without crackles on the NES, Game Boy, PC Engine, Game Boy Advance, Nintendo 64 and PlayStation (pitch moves at most
  0.5 %, usually about 0.01 %).
- A one-time notice when a game falls back to SDL's software renderer.
- PC Engine: the second pad works in a local two-player game.

### The converter

- A new toolbar, a new Convert button, and the Multiplayer window.
- The front-end opens in the window, with a Full screen button; the mouse wheel and Ctrl+Left / Ctrl+Right change console; covers
  no longer blurred, and Refresh on a cover; the front-end opens on Linux too.
- Covers found more often: ScreenScraper by the dump's identity, arcade sets by their exact edition, every machine's services.
- The leaderboard « Marches », with the podium's real portraits.
- Compiled Games: Play and Convert stand out, and the newest release an export is still up to date with.
- Windows fit the screen they open on; scrollbars have a thumb again; the Stop dialog can no longer be answered by itself.
- A link to the RetroRecomp Discord server.

### Speed

CPU time per frame on the player's path, change by change, each against its own base on a quiet PC, with identical output (not
one combined figure): the shared sound converter (Master System −30 %, MSX2 −23 %), PC Engine −30 %, the MSX picture (−23 %,
−20 %), Nintendo 64 −19 %, NES up to −13 %, Game Boy Advance link match −13.5 %, PlayStation −10 %, MSX-MUSIC −10 %, Neo Geo
−6 %. The Amiga's and the Nintendo 64's evidence gains speed up only the headless checks. What 1.9.0 adds: the Gear-to-Gear
cable costs a solo Game Gear 7 % more engine time, and a linked Game Boy match about 50 % more per seat. The rows of
[PERFORMANCE.md](PERFORMANCE.md) and the README's column were timed before these changes. Host CPU costs on one PC, not latency.

### Packaging

- Windows games packed with UPX NRV again, as on Linux: they start sooner and are 4 to 23 % larger.

**Your exports and quick states.** 1.9.0 moves the game, host and build stamps of every machine, so **every export of 1.8.0 is
converted again once** on the first batch after you update, from the paths it already learned. A quick state of 1.8.0 is refused
cleanly, with a message, on the Mega Drive, the Super Nintendo, the Neo Geo, the CPS-1, CPS-1.5 and CPS-2, the PC Engine, the
PlayStation, the NES, the X68000, the Nintendo 64, the two Amigas and the Atari ST; it loads on the Master System, the Game Gear, the
Game Boy, the Game Boy Advance and the MSX family. Cartridge saves, memory cards and the copies of written disks are kept
([UPGRADES.md](UPGRADES.md#exports-of-180-in-190)).

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used, in a match as alone.

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.8.0 — The Front-end: your games as a wall of box art, played with the gamepad

- **Every machine: a build left half done no longer blocks the next conversion.** A packaged converter unpacks itself into a new
  temporary folder at each launch. A machine build it left unfinished (the window closed during a conversion) still named the old
  folder, and CMake refused it at every later launch (« does not match the source … used to generate cache »: seen on the
  Amiga 1200 with 1869; the Atari ST and the Nintendo 64 build the same way). Such a folder is now deleted before the build
  starts again, so the conversion rebuilds it and goes on.
- **The converter: no silent close during a batch.** A window variable or picture released while a conversion ran in the
  background could make Tk abort the whole converter with no message (« Tcl_AsyncDelete »). Such objects are now always
  released by the window's own thread.
- **The converter: a Front-end mode, for playing from the sofa.** A new **Front-end** button, left of Knowledge, turns the window
  into a wall of box art: your compiled games, one console at a time, with each game's name under its cover. It opens in full
  screen (X on the gamepad, F11 or the button at the top right bring the window back). The console you are on stays in the
  middle of the top strip and the others slide under it (LB / RB); next to them, the star shows your favourites and the
  magnifier searches a title, both over every console (an on-screen keyboard lets you type with the gamepad). Each console
  keeps its own number of covers per row, from 4 to 12 (L2 / R2, or the − and + buttons), so square boxes, tall boxes and wide
  ones each get the size that suits them; covers are never stretched. A plays, Y opens the actions (choose or search the box
  art, favourite, sort by last played, name or conversion date, open the folder, reconvert), and Back asks before leaving
  the front-end. With the mouse, Ctrl + click and Shift + click choose several games, and the right-click acts on all of
  them (for example, search the box art of a whole series online). While a game you launched is running, the front-end
  behind it ignores the gamepad. A game whose box art is not saved yet shows its name on a plain card: the front-end
  never digs a picture out of the executables, so even a long list opens at once, and **Search the missing box art
  online** (in the actions) fetches them for the front-end only: the games themselves and their icons do not change.
  **Options › Common** can start Retro-Recomp straight in the front-end, and then in full screen. The front-end is another
  view of Compiled Games: the same games, covers and launch, nothing converted again.
  The converter's controller bridge now also reads the L2 and R2 triggers.

**Speed.** Not measured again for 1.8.0, on the owner's word: nothing the games run while they play changed (the window, the choice of the build tools and the converter's controller bridge only); the frame cost of 1.7.9 stands.

**Your exports and quick states.** No game stamp moves in 1.8.0, so no game is converted again. The build and host parts move for
every machine (the build tools' choice and the controller bridge), so each export of 1.7.9 is rebuilt once and checked again on
its quick routes, from its learned paths. Quick states keep working on every machine except where a machine's state key hashes
all its inputs (the Amiga, the Amiga 1200, the Atari ST and the Nintendo 64), where they are refused cleanly; cartridge saves and
memory cards are kept.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used.

---

# RetroRecomp v1.7.9 — What you play on the Amiga is shared; conversion times; the developer's message; players' reports fixed

- **Commodore Amiga 500 and 1200: what you play is shared.** The code your game ran on the interpreter while you played (F12, on by
  default) now joins the paths you share once a conversion has made it native, so other players get it native too, even when their own
  conversion's routes never reach it. The Amiga 1200 shares its paths like the Amiga 500, in the experimental tier of the base, on the
  owner's decision of 16 November 2026 ([AMIGA.md](AMIGA.md#shared-paths-179)). Numbers only: positions in your own install and Kickstart,
  never a byte of them. Amiga 500 and Amiga 1200 exports of 1.7.8 are converted again in full (their game stamp moves).
- **The converter: how long a conversion usually takes.** The window now gives an order of magnitude per console, as a rounded
  range measured on a reference PC (a Ryzen 9 3900X under Windows, three games at once): under the queue for the whole queue, in
  Options next to each machine's scan level for one game at that level (an Amiga 1200 game at Standard: usually 10 to 20 minutes
  there), and during a batch as a clock under the status and in each running game's row, with a reminder that a step can show
  nothing new for several minutes. The Stop dialog, which closing the window also opens, says how long the batch has run against
  its usual time. A short note says that other players' paths can make a conversion shorter on the consoles where received paths
  replace the discovery with a quick check, and that they make more of the game native everywhere they are shared (on the Amiga,
  the Atari ST or the PlayStation the conversion still runs its full discovery: no time saving is promised there). The first use
  is stated apart: building the shared pieces once (about 3 minutes there) and the downloads, whose time depends on your
  connection; the build tools window says why the first conversion takes longer. These are estimates on that PC, never a promise.
  The figures come only from conversions already made on that PC, no conversion was run to time them
  ([assets/conversion-times.json](../assets/conversion-times.json), read with `tools/conversion_times.py`); a level not measured
  for a machine is worked out from its Standard time and said so. No game stamp moves.
- **The converter: a welcome in the log panel, and the developer's message.** Before anything is written to the log panel,
  a small ASCII terminal types the Retro-Recomp logo in gold, followed by the version and the usual invite, in English
  whatever the interface language; the first conversion, or any real log line, clears it and the panel works as before. When
  the site has a short message for every player (English, plain text, at most 200 characters), it is typed in under the logo
  after « Message from the developer: ». Without an Internet connection one calm line says « Not connected to the
  Internet. », never an error; when the site has no message, nothing is added. The message is read once when the window
  opens, only while **Options › Common › Check for updates at startup** is on: a plain request to retro-recomp.com that sends
  nothing about you or your games and needs no account. Interface modules only (`gui_welcome.py`, `announcement.py`): no
  stamp moves.
- **The converter: small polish.** The window's side margins are narrower (12 pixels instead of 24) and the same everywhere,
  so the panels line up with the status bar, whose green dot and two gold squares now sit in the bottom corners. The Knowledge
  button has its own picture, a shared network (three linked circles), like the gear of Options. In the leaderboard, the first
  place's crown is drawn whole again: its points were cut off under the text above the podium.
- **Players' reports, fixed.** Thank you for sending them from the converter:
  - **Nintendo NES:** European dumps with a NES 2.0 header (Super Mario Bros. 3, Mega Man 2, Chip 'n Dale) stopped at the first
    pass with « unsupported cartridge metadata »: the engine refused the PAL timing that our converter already handles. Every PAL
    NES 2.0 dump now converts (Dendy dumps stay refused, with a message).
  - **Mega Drive:** in shadow and highlight mode the picture now follows the chip's rules, as MAME and Genesis Plus GX do (Puyo Puyo
    Tsuu's pieces were dark unless they rested on another). An authored grid of 256 cases gives the same answer as MAME on all of
    them (1.7.8: 112 wrong).

**Speed.** On a quiet PC against 1.7.8 (one pinned core, 2,400 frames, one warm-up then the best of three): Sonic The Hedgehog 2
(Mega Drive) 0.99 of its 1.7.8 time per frame (2.741 ms against 2.757 ms), Vectorman (Mega Drive, shadow and highlight) 1.01 (2.459 ms
against 2.444 ms). Host cost per frame, not latency; Windows only.

**Your exports and quick states.** 1.7.9 moves the game stamp of the Amiga, the Amiga 1200, the Mega Drive and the NES: those exports
of 1.7.8 are converted again once, from their learned paths; the other machines' exports are kept as they are. Quick states of 1.7.8
are refused cleanly on the Amiga, the Amiga 1200 and the Mega Drive (and on the NES for a converter run from a source checkout whose
files had Windows line ends); cartridge saves and memory cards are kept.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used.

---

# RetroRecomp v1.7.8 — The Amiga 1200 is supported; drop a cover when none is found; no Visual Studio needed

- **Commodore Amiga 1200: supported.** The Amiga 1200 is supported and no longer experimental, on the owner's play test of eight
  installs (Slam Tilt, Pinball Illusions, Alien Breed 3D, Fears, Banshee, Super Stardust, Chaos Engine, All New World of Lemmings) and his decision of 16 November 2026
  ([AMIGA.md](AMIGA.md#leaving-the-experimental-status-16-november-2026)). Amiga 1200 WHDLoad installs on the A1200 model (68EC020, AGA),
  with your own Kickstart 3.1 when one asks for it. Its paths are not shared for now, on his decision; a measure with and without received paths comes later. The five measures stay apart: native code
  and CPU agreement are measured on a panel of nine installs, hardware fidelity and latency are not claimed, AGA super-hires is shown at
  half its detail. Amiga 500 and Amiga 1200 exports of 1.7.7 are converted again in full (their game stamp moves).

- **The converter: a window for missing box art.** When a conversion finds no cover for a game (or only a title screen stood
  in for one), a window opens where you drop an image or choose a file; the exported game gets it at once, by rebuilding only its
  icon and menus (about 30 seconds, the game itself is not converted again). In a batch, one window lists every game that ends
  without a cover, and the batch never waits for you. On by default (Options > Box art, or « Don't ask again » in the window). The
  same window now serves the queue's « Choose box art… » (several games at once) and the Compiled Games card and right-click, where
  the image now reaches the exported game without a manual reconversion. Command-line conversions never open it.
- **The converter: no Visual Studio needed, ever.** A player who had Visual Studio installed and not the converter's own build tools
  was never offered them: the converter built with Visual Studio, a toolchain none of our checks runs with, and the Game Boy Advance
  recompiler came out in the wrong configuration (« The Game Boy Advance recompiler was not built », GitHub issue 1). Now the
  converter only builds with its own tools (llvm-mingw, CMake, Ninja, downloaded once, about 245 MB, no administrator rights) and
  offers them even when Visual Studio is installed; Visual Studio is used only when a developer asks for it by name
  (`RETRO_RECOMP_TOOLCHAIN=msvc`). Every build of every machine also names its Release configuration (the Game Boy Advance, the
  Atari ST and the Nintendo 64 did not), and a test keeps it so ([BUILDING.md](BUILDING.md#windows-x64-prerequisites)).
- **The converter:** Find firmware in a folder recognises a firmware path written in its Windows short form (`PROGRA~1`) as the one
  already set.

**Your exports and quick states.** 1.7.8 moves the game stamp of the Amiga, the Amiga 1200, the Atari ST, the Game Boy Advance and
the Nintendo 64: those exports of 1.7.7 are converted again once, from their learned paths. The choice of the build tools moved
too, so every other export is rebuilt and checked again on its quick routes (an upgrade, not a new conversion). Quick states of
1.7.7 are refused cleanly on the Amiga, the Amiga 1200, the Atari ST and the Nintendo 64; cartridge saves and memory cards are kept.

None of this is a measure of hardware fidelity, complete gameplay or physical latency; the interpreter fallback is still counted
and shown per CPU and per device wherever it is used.

---

# RetroRecomp v1.7.7 — The PlayStation draws with the graphics card; Sync to display on every machine; your firmware found in a folder; Pinball Illusions and Alien Breed 3D on the Amiga 1200

- **Sony PlayStation: the graphics card draws the picture.** A PlayStation game now draws with the graphics card by default (Vulkan,
  Beetle PSX's own renderer) and falls back to the processor when no card can be used, saying so once; the first row of F3, **Renderer**,
  switches between the two in play ([PLAYSTATION.md](PLAYSTATION.md#9-the-graphics-card-177-what-it-rests-on)).
  - **The machine stays the checked one.** The conversion's checks still draw with the processor at 1x. On Ape Escape, with the card at
    1x and at 8x, the RAM, the CPU state, the sound and the VRAM equal the processor renderer's on every frame; only the picture is the
    card's. On the final tree, the eight panel discs on their three routes each (204,000 frames) give the same RAM, CPU, sound and VRAM with the graphics card as with the processor, on every frame. The checks' trace now records the VRAM, which is what is
    compared when the card draws.
  - **New rows in F3**, for the card: **8x** internal resolution; **Anti-aliasing (GPU)**, MSAA 2x, 4x or 8x, or **Supersampling** as on
    the Nintendo 64 (drawn at twice the internal resolution and reduced by two, so the picture keeps its size; nothing at 8x); **Texture
    filtering (GPU)**, bilinear or 3-point. Off by default; Off, every frame is what it was.
  - **Geometry precision (PGXP)** and **Perspective-correct textures**, which keep 3D models and textures from wobbling, are **On by
    default** for players (a choice you saved is kept). They change the emulated run slightly (on Ape Escape the RAM and the CPU state
    differ on some frames, then meet again): what you play by default is **not the checked run**. The conversion's checks run with
    them Off, and no fidelity is claimed with them On.
  - Changing the renderer or the anti-aliasing in play opens the session again through a quick state (a short pause); the game no longer
    closes when the renderer is switched under the xBR or Scale2x filter, and MSAA turned on in play no longer breaks the picture at the
    next display-mode change.
  - On Linux the card is used through Mesa; a Vulkan device emulated on the processor (Mesa's llvmpipe, as WSL offers) is refused and
    the processor draws. Not measured: the cost of Supersampling at 4x (an 8x frame read back each frame), and latency.
- **Every machine: Sync to display.** A new row of the options page, kept per machine
  ([CONTROLS.md](CONTROLS.md#sync-to-display-177), [HOST_KIT.md](HOST_KIT.md#d30), decision D30):
  - **Auto** (the default) measures the screen's refresh when the game opens. A game whose own rate is within 1 % of it (most consoles
    on a 60 Hz screen) is **locked** to the screen: each frame is shown for exactly one refresh, with no hitch every few seconds. It then
    runs at the screen's rate (60.00 Hz instead of 59.92, 0.13 % faster) and its sound is resampled by the same fraction, on every machine,
    the Mega Drive's own sound bridge included. Otherwise (a 144 Hz screen, a PAL game on a 60 Hz screen) the game runs on its own clock
    as in 1.7.6. The row says which: **Auto (locked)** or **Auto (free)**.
  - **Locked** goes up to 3 % (the Neo Geo's 59.19 Hz on a 60 Hz screen); **Free** is the game's own clock with vsync off, on Linux too
    (1.7.6 always asked vsync there); **Variable refresh** is for FreeSync, G-Sync and HDMI VRR screens (on Windows through the Direct3D 12
    renderer, from the next start). A game cannot detect a variable-refresh screen, so Auto never picks it.
  - Menus, pause, fast forward and the other speeds are never locked, and neither are the conversion's own checks: their runs and
    stamps are unchanged. The lock aligns frames with the refresh; it is not a latency figure, and physical latency is still not
    measured. Checked by the kit's self-tests (the lock's decision, the sound factor, a ten-minute closed loop, the Mega Drive bridge
    over 300 simulated seconds), on Windows and on a Debian 13 PC (headless); the smoothness itself is judged by eye on a real screen.
- **The converter: find your firmware in a folder.** **Options > Consoles > Find firmware in a folder…** looks through a folder and its
  subfolders once (a Batocera `bios` folder, files in bulk) and proposes, machine by machine and option by option, the files that fill
  the firmware paths: the Neo Geo BIOS, the QSound ROM, the Game Boy Advance and PlayStation BIOS, the Amiga Kickstarts, the Atari ST
  TOS, the X68000 ROMs and the MSX family's BIOS files ([INSTALLING.md](INSTALLING.md#finding-firmware-in-a-folder)). A file is
  recognised by its content, with the checks the converter already makes, never by its name. Nothing changes before you confirm, a
  path you already set is left unticked, and your files are only read: never copied, moved, changed or sent.
- **The converter: shorter names in the console menu.** The menu at the top right of the window shows Amiga 500, Amiga 1200, PC
  Engine, PlayStation and ScummVM, and its field and list are as wide as their longest entry, so no name is cut. The machines'
  names in reports, folders and covers are unchanged.
- **Every machine: no crash when a machine has no picture yet.** Under the xBR or Scale2x filter, a machine whose picture was missing
  for a moment (a session reopened under a menu, as a PlayStation renderer switch does) closed the game; the game's area is now black until the next picture, under every
  filter.
- **Amiga 1200: Pinball Illusions' title shows.** In 1.7.6 its table-selection screen stayed black with the music playing (F1 to F4
  still chose a table). The game was running: its title is an eight-plane dual playfield with both priorities at 7, which AGA's Lisa
  draws and OCS and ECS Denise leave transparent; vAmiga applied the OCS rule on every chipset. The adapted core now keeps it for OCS
  and ECS only ([AMIGA.md](AMIGA.md#7-the-amiga-1200-a1200)), and the fix is offered upstream to vAmiga. On 5,600 frames of the game,
  sound, memory and CPU are the same before and after; only the pictures change, from the title's first frame on. The Amiga 500 is not
  concerned.
- **Amiga: interlaced screens that move no longer comb.** Since 1.7.6 an interlaced screen is woven from its two fields; where the
  picture moved, the fields, 1/50 s apart, doubled every moving edge (Pinball Illusions' whole-table view while it scrolls). The weave
  now follows the motion: a still screen is the 1.7.6 weave byte for byte, a moving area shows this frame's field. A display change
  only, on both models: sound, memory and CPU are equal on every frame of the games measured.
- **Amiga 1200: a player's record read with the 68EC020's lengths.** A player's own record (F12) is now walked with the 68EC020's
  instruction lengths, extension words included: five of the owner's six Amiga 1200 records give different, more useful entries. The
  Amiga 500's and the Atari ST's walks give the same output as before.
- **Amiga 1200: more evidence, still experimental.** Game saves are exercised (G7: Super Stardust writes its preferences, they are kept,
  read back, not rolled back by a quick state, and a damaged copy still starts). Its 68EC020 is compared with an independent model
  (G10: 200,000 random instructions of Moira against Musashi, 192,264 equal, every other one in a written family, 87 of them still to
  referee; Musashi is a model, not the silicon). Its qualification column goes from 56 % to 66 %
  ([QUALIFICATION.md](QUALIFICATION.md#commodore-amiga-1200-evidence-behind-its-column-15-november-2026)).
- **Amiga 1200: Alien Breed 3D starts.** It stayed black in 1.7.6. The list of segments our WHDLoad layer builds, as AmigaDOS's LoadSeg
  does, stored each segment's size padded to 8 bytes where AmigaDOS stores the exact size plus 8, so the slave's patches to the game's
  third segment landed 8 bytes early. With the exact size it shows its title and its music, converted at the standard level with every
  check passed and 0 interpreted instructions; the game itself was not played beyond its menu. Fourteen other installs give the same
  traces before and after ([AMIGA.md](AMIGA.md#7-the-amiga-1200-a1200)).
- **Amiga: more installs convert.** A slave that hands its Kickstart to WHDLoad in registers now gets the image it names (its size,
  checksum and name are read from the slave's own code; the version choice of before stays as the fallback): All New World of
  Lemmings converts, and on 500 installs of the owner's collection 46 of the 47 that load their Kickstart this way are read so.
  Installs packed with Imploder are unpacked by our own code, written from the format as Teemu Suutari's ancient library describes
  it (credited in the notices): Alien Breed 2 and Body Blows Galactic convert with 0 interpreted instructions. On a Debian 13 PC
  and on Windows, three Amiga 1200 installs give the same reports, trace digests included.
- **Amiga: no battery clock.** vAmiga gave both models a clock that read the PC's time, which neither a stock Amiga 500 nor a stock
  Amiga 1200 has, and which would make two runs of the same game differ. It is removed; six games give the same traces.
- **Amiga 1200: the display's shortcuts under AGA.** The four shortcuts of the Amiga 500's display (one pass for both parities of a line,
  a line's bitplane slots in a batch, the quiet line, the idle sprites) now work under AGA too, each replayed against vAmiga's own path
  by the display self-test (12 AGA scenarios, which found and fixed one difference: a wide fetch leaves its last word on the data bus).
  Eleven games give the same traces, pictures included; on Fears, 936,000 of 939,000 lines take the batch. The gain per frame is not
  measured yet.

**Speed.** On a quiet PC against 1.7.6 (one pinned core, 2,400 frames, one warm-up then the best of three): Lotus 2 (Amiga) 1.00 of its 1.7.6 time per frame (6.69 ms against 6.66 ms), Sonic The Hedgehog 2 (Mega Drive) 1.00 (2.66 ms against 2.67 ms). The Amiga 1200's display shortcuts are not in this comparison (an Amiga 500 game). Host cost per frame, not latency; Windows only.

These are a new renderer for the PlayStation, changes to the timing and the menus of every game, to the converter's window and to the
Amiga's machine and picture, each on the evidence above; none of them is a measure of hardware fidelity, complete gameplay or physical latency, and the interpreter fallback
is still counted and shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.7.7 moves the game stamp of the Amiga, the Amiga 1200, the Atari ST, the Nintendo 64 and the
PlayStation, so **every export of 1.7.6 on those machines is converted again once** on the first batch after you update, from the
paths it already learned; the shared paths of the base stay qualified (the Amiga's generator revision does not move). The host stamp
of every machine moves with Sync to display: exports of the other machines are only **upgraded**, rebuilt from their learned paths with
no rediscovery. No build stamp moves. A quick state of 1.7.6 is refused cleanly, with a message, on the Amiga, the Amiga 1200, the
Atari ST and the Nintendo 64 (their key takes every input of the machine, the host's included) and on the PlayStation (its key holds
the renderer's tree); it loads on the other machines, the Mega Drive and the Super Nintendo included. Cartridge saves, memory cards
and the copies of written disks are kept. The details are in [UPGRADES.md](UPGRADES.md#exports-of-176-in-177).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.7.6 — The Game Boy Advance, the MSX2+, the Nintendo 64 and the PlayStation are supported; the Amiga 1200 opens

- **Game Boy Advance (supported).** On the owner's decision of 14 November 2026, after his play test of six cartridges, the Game Boy
  Advance is supported ([GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md)):
  `.gba` cartridges with your own BIOS, for one player, on Windows and Linux; the four save chips and the clock; quick states.
  - **The sound is part of the verdict.** A conversion now compares the sound of its native run with the engine's interpreter, next to
    the picture, the cycles, the memory and the CPU.
  - **Quick states have a checksum.** A damaged state file is refused; a state of 1.7.5 is refused cleanly, with a message.
  - **A save file larger than the cartridge's chip** is set aside as `.damaged` and the game opens without it; before, the game did not open.
  - **The report** names the picture and sound units and warns about a route whose picture stops changing early.
  - Twelve cartridges converted from an empty library equal the engine's interpreter on two scenarios (picture, cycles, memory, CPU,
    sound), and eight scripted routes give the same pictures on a Debian 13 PC. Gameplay rests on the owner's play of six games, not on
    complete playthroughs; hardware fidelity and latency are not claimed.
- **MSX2+ (supported).** On the owner's decision of 14 November 2026, after his play test of six games, the MSX2+ is supported
  ([MSX.md](MSX.md#9-the-msx2-msx2plus)): MSX2+ cartridges, and disk games with your own MSX2+ firmware.
  - **MSX-MUSIC.** The YM2413 every MSX2+ has (emu2413, MIT), with C-BIOS's music ROM or your own; its level against the PSG set to
    openMSX's balance.
  - **Your own kanji font**, as an option, never shipped.
  - **Disk requests.** A game of several disks gets the next disk when it asks for one; Page Up / Page Down stay yours.
  - **Shared paths.** The RAM code a conversion learns, as offsets in your cartridge or your disks, shared as the experimental tier of
    the base: a second player's first conversion of the same disks has far less to learn (Quinpl: 7,076 interpreted instructions in its
    first pass instead of 8.7 million). It saves time; it does not make a game better.
  - **Mapper probe.** Konami SCC cartridges that play SCC music are no longer taken for ASCII 8 (The Goonies R Good Enough).
  - A panel of nine converts at 0 interpreted instructions on every route, equal on Windows and on a Debian 13 PC; no game is validated as
    played through, and hardware fidelity and latency are not claimed. MSX, MSX2 and MSX2+ quick states of 1.7.5 are refused cleanly.
- **Nintendo 64 (supported).** On the owner's decision of 15 November 2026, after his play test of eight games, the Nintendo 64 is
  supported ([NINTENDO_64.md](NINTENDO_64.md#supported-from-176-15-november-2026)): PAL and NTSC cartridges on
  Mupen64Plus-Next with the ParaLLEl renderer (a Vulkan 1.1 graphics card), with every save kind (EEPROM, SRAM, Flash, controller pak).
  More of each game's code is native (the code a game maps through the TLB, as GoldenEye 007 does, and loops that wait on the clock);
  a quick state now continues the sound too, and states of 1.7.5 are refused cleanly. A panel of eight is equal on Windows and on a
  Debian 13 PC; no game is validated as played through, and hardware fidelity and latency are not claimed. Its paths are not shared:
  the gain was judged too small.
- **Nintendo 64: a simpler graphics page, and supersampling.** F3 keeps five rows: Internal resolution, Edge smoothing (console), Smooth
  scaling (console), Dither smoothing and Overscan crop. The others are fixed at the settings every check uses (Bob deinterlacing:
  the N64 has no progressive mode for an interlaced picture). A changed value of a removed row, such as Weave, goes back to the default.
  A new **Supersampling** row (Off by default) draws at twice the internal resolution and reduces the picture by two: smoother edges and
  less shimmer on fine textures, at the same picture size, for four times the graphics card's drawing (at 4x, a powerful card). The
  resolution row gains **8x**, which is heavy: on an RTX 3090 it does not hold full speed (its picture is too large to read back each
  frame); 4x with Supersampling is the better choice. A weak or integrated graphics card may not hold either.
- **Nintendo 64: the C buttons on the right stick's bindings, and 16:9.** The four C buttons are the right stick's directions as kit
  bindings, rebindable in F2 (Y and B are free); the left stick is unchanged. The Screen format row offers 16:9 for games with their own
  widescreen option, such as GoldenEye 007's Ratio 16:9.
- **Nintendo 64: the picture without its blank border.** The Overscan crop row is **Picture area (auto)** by default: the picture is
  cut to the area the game shows, so the black border a television hid is gone and the picture is larger, without being stretched.
  **Off** shows the console's whole picture, borders included. Nintendo 64 games are converted again in full at their next conversion.
- **Sony PlayStation (supported).** On the owner's decision of 15 November 2026, after his play test, the PlayStation is supported
  (section 8 of [PLAYSTATION.md](PLAYSTATION.md)): discs as EBOOT, CUE/BIN,
  CloneCD or ISO, NTSC and PAL, with your own BIOS or the free OpenBIOS.
  - **The CPU state is compared** on every frame of every route (registers, COP0, GTE), and every instruction left to the interpreter is
    listed with its reason; a panel of eight discs converts at 0 interpreted instructions on every route, equal on Windows and on a Debian
    13 PC.
  - **Quick states.** Two defects of the core's GTE state were fixed: a state loaded no longer keeps some GTE registers of before.
  - **Memory card.** A card file the game cannot use is set aside whole and the game starts with an empty card; the window says so.
  - **Shared paths.** The code a conversion saw run, as places in your own disc and BIOS, shared as the experimental tier of the base.
  - **Resolution.** The picture is drawn in software: 1x and 2x hold speed; 4x falls behind in 3D scenes, and 8x is no longer
    offered (never in time on one thread). The graphics page (F3) loses its deinterlacing row: the picture is always progressive. A raised resolution on this renderer also changes the emulated drawing time: the game runs slightly differently from the checked 1x (the checks always run at 1x).
  No game is validated as played through, and hardware fidelity and latency are not claimed. PlayStation quick states of 1.7.5 are refused
  cleanly.
- **Every machine: "Quit the game" in the options.** The last row of the Options page (the page the pad's menu button opens) asks the
  same "Quit? No / Yes" as Esc; No comes back to the page. The Options page fits without scrolling.
- **Every machine: new keyboard defaults.** Player 1's buttons sit on **S D F** (buttons 1-3) and **E R T** (4-6) on the machines with
  few buttons and the computers' joystick, at the same place on QWERTY, AZERTY and QWERTZ; the PlayStation and the Nintendo 64 keep
  theirs. A saved key still on the former default (W X C, A S D) moves by itself; a key you chose is kept. Players 3 and 4 of the
  four-player boards move to I K J L + U O N and G B V H + C X 9. A stick direction can now be bound to any control.
- **Every machine: the pad's speed controls** (Fast forward, Max speed) are rows you can bind or clear like the others, and the graphics
  page opens from F2 and from the pad.
- **A 16:9 screen format** for games that have a widescreen mode of their own, kept per game, on the machines whose adapter offers it;
  scanlines follow the console's lines.
- **Every machine: the machines' own rows have their icons.** The Game Boy's palette, the NES's and the Master System's sprite flicker,
  the Neo Geo's rows, the CPS-1's DIP switch page and the computers' Ctrl+Alt+H page get their own icons.
- **Shared paths, under the hood.** The bookkeeping of path records is one module for the X68000, the Amiga, the Atari ST and the
  MSX2+; the records keep their format and nothing a conversion does changes.
- **Commodore Amiga 1200 (experimental).** A profile of its own beside the Amiga 500 ([AMIGA.md](AMIGA.md#7-the-amiga-1200-a1200)):
  AGA WHDLoad installs with your own Kickstart 3.x, on the vAmiga A1200 model (68EC020, AGA chipset). A panel of eight converts with 0 or
  1 interpreted instruction per route; the owner played it. Known failures: Pinball Illusions stays on a black screen with music after
  its intro, and Alien Breed 3D does not start; the AGA super-hires picture is shown at half width. It stays experimental.
- **Amiga: interlaced screens shown whole.** A screen in interlace (Banshee's and Fears's first pictures) was shown one field a frame
  and shook on a flat screen; both fields are now woven into one picture, on both models, whatever the game. The machine is unchanged.
- **Amiga: Crunch-Mania.** Installs packed with Crunch-Mania are unpacked by our own code, written from the format as Teemu Suutari's
  ancient library describes it (credited in the notices).
- **Every machine: a stick pushed to its very edge stays there.** A pad's stick at its extreme left or top gave a value the
  PlayStation read as the opposite edge (Ape Escape: full left went right; in every PlayStation export since 1.7.1) and the
  Nintendo 64 read as centred in the up-left corner. The value is now held at the edge on every machine.
- **Linux: a moved game keeps working.** The game file is no longer hidden behind its launcher (GNOME Files does not start a
  launcher outside the menus), and a game started from a new folder rewrites its own launcher, cover included, so a game
  folder copied to another PC or a USB key works again after one start. Adventure (ScummVM) launchers are refreshed by
  the converter.
- **Every machine: clear a binding, restore the defaults.** Any control of any page can be left unbound (Delete, or the pad gesture
  the page shows) and stays so; each control page ends with Restore defaults.
- **Amiga: a CPU speed choice, Normal / ×2 / ×4**, like an accelerator card, in F2's options of both models; Normal by default and
  kept per game; games are converted and checked at Normal ([AMIGA.md](AMIGA.md#2-how-the-conversion-works)). A slow 3D game such as
  Fears draws more pictures a second at ×2 and ×4 without running faster; a game whose music or delays count CPU cycles may not
  like it, and Normal is one press away.

**Speed.** On a quiet PC against 1.7.5 (one pinned core, 2,400 frames, one warm-up then the best of three): Lotus 2 (Amiga) 1.00 of its 1.7.5 time per frame (6.85 ms against 6.86 ms), Sonic The Hedgehog 2 (Mega Drive) 0.99 (2.90 ms against 2.94 ms). The per-frame additions (stick directions as inputs, the interlace weave on the Amiga) cost nothing measurable here. Host cost per frame, not latency; Windows only.

These are four machines leaving the experimental status, on the owner's decision after his play tests, and changes to the controls
and menus of every game, each on the evidence above; none of them is a measure of hardware fidelity, complete gameplay or physical
latency, and the interpreter fallback is still counted and shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.7.6 moves the game stamp of the Game Boy Advance, the MSX, the MSX2, the MSX2+, the Nintendo 64,
the PlayStation, the X68000, the Amiga and the Atari ST, so **every export of 1.7.5 on those machines is converted again once** when you
update, at the quick level, from its learned paths, and the window offers it; the shared paths of the base are kept. The host stamp of
every machine moves with the menus: exports of the Master System, Game Gear, Game Boy, NES, Mega Drive, Super Nintendo, Neo Geo, CPS-1,
CPS-2, PC Engine and Adventure (ScummVM) are only **upgraded**, rebuilt from their learned paths with no rediscovery. No build stamp
moves. A quick state of 1.7.5 is refused cleanly, with a message, on the MSX, MSX2 and MSX2+ (a new state layout), the Game Boy
Advance (the checksum), the Nintendo 64 and the PlayStation (their new state formats) and the Amiga and the Atari ST (their key takes
every input of the machine); nothing is lost but the state. It loads on the other machines, the Mega Drive and the Super Nintendo
included. Cartridge saves, memory cards and the copies of written disks are kept; a save the new export cannot use is set aside and never
crashes or blocks the game. The details are in
[UPGRADES.md](UPGRADES.md#exports-of-175-in-176).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.7.5 — The MSX, the MSX2, the Commodore Amiga and the Atari ST are supported

- **Commodore Amiga (supported).** On the owner's decision of 14 November 2026, after a play test of six installs, the Amiga is
  supported ([AMIGA.md](AMIGA.md#6-where-it-stands-in-the-qualification)): Amiga 500 WHDLoad installs, with your own Kickstart 1.x for
  those that ask for one; its paths are shared with other players. Kickstart 3.x installs, ADF disks and the Amiga 1200 are not converted yet.
- **Atari ST (supported).** On the owner's decision of 14 November 2026, after a play test of seven games, the Atari ST is supported
  ([ATARI_ST.md](ATARI_ST.md#7-where-it-stands-in-the-qualification)): ST, STF and Mega ST floppy games (IPF, STX, MSA, ST) on Hatari, with EmuTOS 1.4 or your own TOS 1.00 to 1.04; its paths are
  shared with other players. The STE, the Mega STE, the TT, the Falcon, hard disks and the monochrome monitor are not converted, a track a game formats on an IPF disk is not kept, and a copy
  protection is never answered or skipped. A key held when you save a state and let go before you load it no longer stays down.
- **MSX and MSX2 (supported).** On the owner's decision of 14 November 2026, after his play test, the MSX and the MSX2 are
  supported ([MSX.md](MSX.md#7-where-it-stands-in-the-qualification)). The MSX2+ stays experimental. A panel of eight
  cartridges per machine converts at 0 interpreted instructions on every route, equal on Windows and on a Debian 13 PC; no game is
  validated as played through, and hardware fidelity and latency are not claimed. Path sharing is declined for them, as it would serve
  no purpose: the only code these games run from RAM is BIOS hooks with no source in the cartridge.
  - **Battery-backed boards.** The mapper probe now recognises ASCII cartridges with 2 KiB of battery SRAM (Deep Dungeon, Super
    Daisenryaku), which it read with the wrong mapper before.
  - **Known C-BIOS failure.** Heroes of the Lance shows its Japanese text with the wrong characters under C-BIOS; the game runs.
- **Every machine: Quick save and Quick load on the gamepad.** Player 1's gamepad page has two more rows, **Quick save** and
  **Quick load**, unassigned until you bind them: hold the button 0.5 s to save, 1 s to load. F8 and F9 do not change.
- **Every machine: L2 and R2 as buttons.** The triggers can be bound to every control on every machine, the game's buttons
  included; until 1.7.4 only the PlayStation and the Nintendo 64 took them. A trigger bound to a control is no longer a speed
  control; an unbound one still is.
- **Every machine: icons in the menus.** Each row of the control, options and graphics pages has a pixel icon.
- **Commodore Amiga: a second joystick on the mouse port.** Port 1 follows the device used last, as on the machine: player 2's
  pad plugs a joystick in, a move or a click of the mouse plugs the mouse back, and a plate says which. A **Mouse port** row on
  player 2's pad page (Auto, Mouse, Pad 2) keeps one device for a game that needs it. Lotus 2 races in split screen with two
  pads; its two-player route equals the fresh reference on every frame. An older flaw is fixed: a button held when a quick state
  was saved came back released after loading it.
- **Amiga and Atari ST: paths shared with other players**, in the base's first tier, where a machine's paths start. A path is numbers about your
  own disks, install, TOS or Kickstart, never their bytes; a path you receive is checked again by your own conversion, and a
  conversion that fails with received paths is made again without them.
  - **Atari ST:** on Turrican II, a route the receiving conversion did not play went from 30.5 million interpreted instructions
    to 2.9 million with the paths received (about 90 % fewer); the routes it plays do not change, no conversion pass is saved,
    and the speed is not measured.
  - **Amiga:** the same mechanism; on Lotus 2, Lemmings and Another World the receiver passed in one pass with the same
    interpreted counts on its routes; the gain beyond them is not measured.
  - A machine where sharing would serve no purpose does not share (the rule of 14 November): the MSX and the MSX2.
- **Mega Drive and Super Nintendo: quick states survive an interface change.** Their key now hashes only the files that fix the
  state's layout, so a quick state of 1.7.4 loads in 1.7.5 (the 1.7.4 keys of Windows and Linux are accepted; on Windows, a 1.7.4
  state of Sonic The Hedgehog 2 and of Super Mario World continues with the same hashes for 300 frames). A change of the menus no
  longer refuses them.
- **The converter window on Linux is faster.** The hover hints added a handler to the window each time the options opened; there
  is now one per window. On a 4-core Debian 13 PC, choosing a console took 0.6 to 2.6 s and now takes about 45 ms, and closing
  the options took up to 3.6 s and now takes about 170 ms. Every system gets the fix.

**Speed.** On a quiet PC against 1.7.4 (one pinned core, 1,200 frames, one warm-up then the best of three): Lotus 2 (Amiga) 1.00 of its 1.7.4 time per frame (6.88 ms against 6.86 ms), Sonic The Hedgehog 2 (Mega Drive) 1.00 (2.45 ms against 2.45 ms). The only per-frame addition is the gamepad combinations for quick save and quick load. Host cost per frame, not latency; Windows only.

These are four machines leaving the experimental status, on the owner's decision after his play tests, new controls on every
machine and paths shared on two of them, each on the evidence above; none of them is a measure of hardware fidelity, complete
gameplay or physical latency, and the interpreter fallback is still counted and shown per CPU and per device wherever it is
used.

**Your exports and quick states.** 1.7.5 moves the game stamp of the Mega Drive, Super Nintendo, Neo Geo, CPS-1, CPS-2, PC
Engine, PlayStation, X68000, Amiga, Atari ST, MSX, MSX2 and MSX2+, so **every export of 1.7.4 on those machines is converted
again once** when you update, at the quick level, from its learned paths, and the window offers it; the shared paths of the base
are kept. The host stamp of every machine moves with the menus: exports of the Master System, Game Gear, Game Boy, NES, Game Boy
Advance, Nintendo 64 and Adventure (ScummVM) are only **upgraded**, rebuilt from their learned paths with no rediscovery. No build
stamp moves. A quick state of 1.7.4 is refused cleanly on the Amiga (a new state format) and on the Atari ST and the Nintendo 64
(their key takes every input of the machine), with a message (nothing is lost but the state). It loads on the other machines, the
Mega Drive and the Super Nintendo included; on the MSX, a cartridge whose mapper the probe now reads differently (Deep Dungeon,
Super Daisenryaku) refuses its old states. A Game Boy Advance quick state is the engine's own file, with no key of ours. Cartridge
saves are kept; a save the new export cannot use is set aside and never crashes or blocks the game. The details are in
[UPGRADES.md](UPGRADES.md#exports-of-174-in-175).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.7.4 — The MSX2+ opens as an experimental machine, with cartridges and disks; a new in-game interface on every machine; the MSX, the Atari ST and the Mega Drive move up the qualification list

- **MSX2+ (experimental, new).** A third profile of the MSX family, `msx2plus`: the MSX2's board with
  the V9958 in place of the V9938 ([MSX.md](MSX.md#9-the-msx2-msx2plus)).
  - **Cartridges.** The same cartridges, mappers and battery SRAM as the MSX2, on the V9958 as we
    model it: YJK and YJK with YAE in Graphic 7, the horizontal scroll (with the border mask and two
    pages side by side), the command engine in every screen mode, and the port F4h. The firmware is
    C-BIOS 0.29a's MSX2+ images, from the same pinned archive, or your own MSX2+ BIOS pair, chosen in
    Options and never shipped.
  - **Disks.** A `.dsk` (720 or 360 KiB), or a set of up to ten grouped like the Atari ST's and the
    X68000's, converts as an MSX2+ disk game. It needs your own MSX2+ BIOS pair and your own disk
    ROM (Options → MSX2+ disk ROM): C-BIOS has no disk ROM, and none is shipped. The disk
    controller (a TC8566AF) is Retro-Recomp's own code. The disks are embedded in the game; what the
    game writes goes to a copy beside its settings and is read back next time, and the embedded disks
    never change. Page Up and Page Down change the disk, and quick states hold the controller and the
    disk in the drive. A `.dsk` always goes to the MSX2+, MSX1 and MSX2 disk games included.
  - **MSX2 or MSX2+.** Choosing MSX2 or MSX2+ in the console list, or an `msx2` or `msx2+` folder,
    decides. A `.mx2` with nothing saying which goes to the MSX2+, which runs nearly every MSX2 game,
    and the conversion says in one line which hint decided.
  - **Measured on the disk panel of 13 November 2026** (Windows, extended level, eight games, one
    disk or several): 0 interpreted Z80 instructions on attract, play and the long route of each,
    every route equal to a fresh run of our reference and to the delivered file, and quick states
    passing in a fresh process. The routes reach play in six of the eight (Sonyc then waits on its
    password screen); Golvellius II stays in its intro, and Xak III asks for a disk the routes do not
    insert. No panel game writes to its disk on its routes: writing was proven on a small authored
    disk of our own, where exactly the sector written differs. A first comparison with openMSX
    shows the same horizontal scroll on one title, and one register difference whose cause is not
    proven.
  - **Not yet:** MSX-MUSIC, the kanji ROM, cassettes, Linux. Nothing is claimed of hardware
    fidelity, complete gameplay or latency.
- **MSX and MSX2 (experimental), now at 77 % of the qualification list.**
  - **The battery SRAM of ASCII 8 KiB and ASCII 16 KiB cartridges is kept** beside the game in
    `datas/saves`, loaded at start and written a few seconds after the game last wrote it and when
    it closes; a file the game cannot use is set aside, never deleted. Each such conversion checks
    the SRAM on the delivered file in new processes (Dragon Slayer II - Xanadu: 0 interpreted
    instructions, the checks pass).
  - **The report has its counts.** The common report now gives the MSX's native entries,
    interpreted opcodes and interpreter cycles, names the mapper and the video and sound chips, and
    warns about a route whose picture stops changing early.
  - **Z80 vectors through the MSX's own generator,** and the panel converted again at the thorough
    level. This is agreement with our own reference interpreter and with the vectors, not with a
    real MSX.
  - **Salamander under C-BIOS.** The 1.7.3 notes said its stage stays black under C-BIOS. On the
    panel of the 1.7.3 release tree it is drawn under C-BIOS on all three routes, as with the owner's
    own MSX BIOS; why the earlier run differed is not established ([MSX.md](MSX.md#5-known-c-bios-failures)).
- **Atari ST (experimental), now at 83 % of the qualification list.**
  - **The root of a disk is read as the TOS reads it,** after two FATs whatever the disk declares.
    Of 275 first disks of the library tried, three change: Battle Probe and Trailblazer now find
    their program, and Pharaoh III starts its menu with your own TOS 1.04.
  - **"music" and "editor" are utilities** for the desktop's choice of a program: Conquests of
    Camelot starts `SIERRA.PRG` and Trailblazer starts `TRAIL.PRG`. The rule is still a guess by
    name, and you can open another program from the desktop.
  - **The report says more:** where the interpreted instructions ran (by address, most run first),
    the chips as devices, a warning when a route's picture stops changing early, and, for the games
    of the panel that stop on a protection or an EmuTOS case, why they stop. No protection is
    answered, skipped or patched.
  - **Proof:** the panel of eight, converted one at a time from an empty library on Windows: on all
    25 routes the native game and its compressed copy equal the fresh interpreted reference, frame by
    frame, and quick states continue in a fresh process on eight of eight. The same eight converted on
    a Debian 13 PC give the same trace on all 24 of their routes there as on Windows.
  - **A licence note.** The author of m68k-recomp-core gave the project a written permission for
    the Atari ST, kept in `licenses/` and named in the third-party notices. It is personal to the
    project's owner and does not pass to forks; no game embeds it.
- **Mega Drive (supported), now at 97 % of the qualification list.**
  - **The report says what the conversion knows,** and no more: the scope of its native figures,
    the main and sound CPUs' word over every route, the saves, the players and their pads or gun,
    and a closing "ready" line that says whether the routes played used the interpreter. A field that
    would claim a tool's proof stays empty unless this conversion ran that tool. The Super Nintendo
    shares the writer and gains the same scope field.
  - **The same routes on Windows and Linux:** eight cartridges chosen by risk give 46 of 46
    identical routes on Windows and on a Debian 13 PC.
  - The window's fallback line says "on the tested routes, at most" and "hardware unverified".
- **68000 machines: the decimal instructions on any operand.** `ABCD`, `SBCD` and `NBCD` on a
  value that is not a decimal digit are left undefined by the manual. The Mega Drive, the Neo Geo,
  the CPS-1, the CPS-2 and the X68000 now give Moira's answer (the 68000 of vAmiga), result and
  five flags, from our own code: 0 differences over every operand pair against a real run of Moira,
  and 2,895 of 2,895 instruction vectors whole on four of those machines. A valid decimal operand
  gives the same result as before. The vectors come from MAME and Moira is a software model:
  neither is the chip.
- **Every machine: a new in-game interface.** F2 opens a menu of tiles; Esc in play, and the Quit
  combination on a gamepad, ask "Quit? No / Yes"; notices are plates; each game shows its keys for
  a few seconds when it opens, which **Start-up reminders** in the options page turns off; the menus
  get icons, block letters and key caps, and gamepad buttons are named as printed on a pad. **F4**
  gains a fourth mode, **stretched** fullscreen, after fit, and names each mode. The pictures the
  machines produce, the routes and the function keys do not change; Adventure (ScummVM) games keep
  ScummVM's own menus. The cost per frame of the plates and of an open menu is not measured; once
  the plates are gone and no menu is open, nothing more is drawn.
- **The converter window on Linux:** a context menu now closes when you click elsewhere.
- **Commodore Amiga (experimental), now at 90 % of the qualification list.**
  - **Quick states carry a checksum and the install's identity.** A damaged state, or one of
    another build or install, is refused and left as it was; loading a missing one creates nothing.
    **States saved with 1.7.3 are refused** (another build), as between any two Amiga builds.
  - **Games that save keep their files beside the game.** Panza Kick Boxing saves its boxers when
    you choose OPTIONS, the save row, then MAINTENANT; its default, SI PROGRES, saves only after
    progress. The files survive a restart and a new conversion, and a damaged one never stops the game.
  - **Monkey Island 2 and Another World answer their protection** on the conversion's routes, as you
    would: the recipe digits for one, the code wheel with the joystick for the other. Lemmings' routes
    click 1 PLAYER. Nothing is patched or skipped. Monkey Island 2's long route still ends in its
    opening, and its report says so.
  - **Proof:** a panel of eight installs and Panza, converted one at a time from an empty library on
    Windows: on every route the native game and its compressed copy equal the fresh interpreted
    reference, frame by frame, and no instruction outside your Kickstart is interpreted. Quick states
    continue for 600 frames in a fresh process and 17 damaged ones are refused. On a Debian 13 PC, the
    installs run there give the same trace on every route as on Windows. The reference is the
    machine's own interpreter, not the chips.
- **Game Boy Advance (experimental), 47 % to 69 % of its checklist.** A conversion now runs the player it
  built on both scenarios, then the compressed copy it delivers, and publishes only if the last picture
  and every frame's picture and sound hash are equal; the report counts the frames that carried a sound
  and the heals the engine did. The panel of four (Golden Sun, Mario Kart Super Circuit, The Minish Cap,
  Crazy Taxi) and eight more cartridges were converted from an empty library: native equal to the
  engine's interpreter and 0 interpreted instructions on the two scenarios. Twelve key-script routes
  reach play (the first minutes, not a level won), and on four cartridges a Debian 13 PC gives the
  same last pictures as Windows. A damaged quick state is refused and a missing one creates nothing;
  Flash 64 KB, Flash 128 KB and EEPROM saves are read back by a fresh process (the SRAM chip is not
  shown yet). Four routes run millions of interpreted instructions, counted. None of this is a measure
  of gameplay, hardware fidelity or physical latency.
- **Sharp X68000: games open from a linked folder, and a game that asks for its system disk again
  gets it.** An X68000 game refused to start when the folder above it was reached through a link (a
  symbolic link or a junction, as when a library is moved to another drive and linked back): it now
  refuses a link only inside its own data, and its other checks stay. And when a game ejects its
  disk and refuses every other disk of the set, the disk it ejected is now offered back last: Lagoon,
  whose system disk is asked for again with a "user disk" message, now gets it back and plays on with
  no key. No list of games is involved; Metal Sight and Power Unit change disks as before.

**Speed.** Measured on a quiet PC against 1.7.3, one pinned core, one warm-up then the best of two
runs of 1,200 frames, start-up included: Lotus 2 (Amiga) 0.99 of its 1.7.3 time per frame, Bomb Jack
(Atari ST) 0.99, Nemesis (MSX) 1.02 and Sonic The Hedgehog 2 (Mega Drive) 1.00, with Mega Man X2
(Super Nintendo) at 1.00 as the witness ([RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md)). Every
figure stays within two per cent: the new interface and the changes of this release cost no measurable
time per frame (Nemesis takes 0.27 ms per frame, where two per cent is five microseconds). These are
host costs per frame, not latency. Windows only; the MSX2+ is new and has no release to compare with,
and the Game Boy Advance has no frame-cost measure yet.

These are a new experimental machine with cartridges and disks, a new interface in the games of
every machine, and qualification evidence on four machines, each on the evidence above; none of
them is a measure of hardware fidelity, complete gameplay or physical latency, and the interpreter
fallback is still counted and shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.7.4 moves the game stamp of every machine but Adventure (ScummVM), so **every export of 1.7.3
on those machines, the Game Boy Advance included, is converted again once** when you update, at the quick level, from its learned paths, and the window offers it; the
shared paths of the base are kept. The host stamp of every machine moves with the new interface: a
ScummVM export is only **upgraded**, rebuilt from its learned paths with no
rediscovery (ScummVM's games look the same afterwards). No build stamp moves. The Mega Drive and
Super Nintendo quick-state keys hash the interface's files, and the Amiga, Atari ST, Nintendo 64
and X68000 bind their states to their build, so a quick state of 1.7.3 is refused cleanly on those
six machines, with a message (nothing is lost but the state). The MSX and MSX2 states now hold the
SRAM, so theirs are refused too. The states of the Master System, Game Gear, Game Boy, NES, Neo
Geo, CPS-1, CPS-2, PC Engine and PlayStation still load; a Game Boy Advance quick state is the
engine's own file, with no key of ours. Cartridge saves are kept; a save the new export cannot use
is set aside and never crashes or blocks the game. A game of 1.7.3 that reads the stretched F4
mode saved by 1.7.4 opens in a window. The MSX2+ is new: no export of it exists before 1.7.4. The
details are in [UPGRADES.md](UPGRADES.md#exports-of-173-in-174).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.7.3 — The MSX and the MSX2 open as experimental machines; the Amiga's chips do the same work in less machine time; more of the code a game met becomes native on the Mega Drive, the PC Engine and the Atari ST

- **MSX and MSX2 (experimental, new).** Two profiles of one family: `msx` for MSX1 cartridges,
  `msx2` for MSX2 ones ([MSX.md](MSX.md)).
  - **What is converted.** MSX1 and MSX2 cartridges (a `.rom`, `.mx1`, `.mx2` or a ZIP holding
    one): plain cartridges and the Konami, Konami SCC, ASCII 8 KiB and ASCII 16 KiB mappers. The
    Z80 code is translated ahead of time by the shared Z80 chain of Sega's 8-bit machines, with a
    counted interpreter for the rest. The TMS9918A, the V9938 and its command engine (its
    timing approximated), the AY-3-8910, the Konami SCC, the slots and mappers, and the MSX2's
    memory mapper and clock are Retro-Recomp's own code, not an emulator core. Quick states with
    F8 and F9. Linux: one MSX1 and one MSX2 game converted headless on a Debian 13 PC, with the
    same results as on Windows; no windowed play there yet.
  - **Firmware.** C-BIOS 0.29a, a free BIOS, fetched on first use and pinned, or your own MSX BIOS
    (for the MSX2, its main ROM and sub-ROM), chosen in Options and never shipped. C-BIOS has no
    MSX-BASIC, no disk and no cassette, and Salamander's stage stays black under it: choose your
    own BIOS for that game.
  - **Measured on the Windows panel of 12 November 2026** (extended level): six MSX1 cartridges
    (Road Fighter, Knightmare, Space Invaders, Nemesis, Salamander, Spy vs Spy II) and four MSX2
    cartridges (Metal Gear, Space Manbow, Aleste, Hydlide 3) end at 0 interpreted instructions on
    every route, equal to our own reference Z80 interpreter frame by frame and on the delivered
    file. That is agreement with our reference, not with a real MSX.
  - **Not yet:** disks, cassettes, FM-PAC, cartridge SRAM, MSX2+ and the turbo R, windowed play on
    Linux. Nothing is claimed of hardware fidelity, complete gameplay or latency.
- **Commodore Amiga (experimental).**
  - **Agnus and Denise do the same work in fewer steps.** Denise's line work is done by table
    and by word, a line's bitplane slots are taken in a batch, a quiet line is drawn in one loop,
    and the machine is built with ThinLTO. Then the idle disk controller's events are caught up
    together, and the slots of sprites that show nothing are left out of their lines. These are
    hand optimisations of vAmiga's own work, behind a guard where the change needs one: Agnus, Denise
    and Paula stay emulated, and nothing is specialised from a game.
  - **Proof.** The display self-test compares every instruction's and every frame's record with
    vAmiga's own path, and each rule broken on purpose is seen. First-read conversions with the
    real command line, Lotus 2, Pinball Dreams (NTSC) and Shadow of the Beast after the bitplane
    batch, then Lotus 2, Rick Dangerous, Lemmings and Civilization after the idle disk and sprite
    slots: every frame of two routes of 3,600 frames equals the fresh reference, with 0
    instructions interpreted except Civilization's 19 Kickstart instructions, as in 1.7.2.
  - **Machine time per frame**, on a quiet PC (Windows, one core, the native game, 2,400 frames of
    each game's route, the median of three runs): 2.53 ms before these changes, 1.75 ms with the line work and
    ThinLTO, 1.52 ms with the idle disk and sprite slots. On Rick Dangerous, 2.16 ms, then
    1.37 ms, then 1.36 ms (that last step is inside the spread of its runs). One PC and two
    games: this is the cost of a frame, not a latency.
  - **Tried and reverted:** serving the Blitter alone on its colour clock timed 2 to 3 % slower
    on both games; nothing of it remains.
  - **A bus model of our own, in shadow.** It can run beside vAmiga to compare its slots and CPU
    waits, for the self-test and private reference players only. It is never in an export: the
    option is off and its hooks are not compiled.
  - **Quick states on a frame cut short** (VPOSW or BEAMCON0) run the held-back disk events
    before the state is taken, and a load clears what was derived from the timeline it left.
    The conversion report counts what the idle disk and sprite slots did.
  - **Colours in fewer steps.** Three more hand optimisations of vAmiga's display work: a
    border of one colour is written four entries at a time, a chunk inside the display window
    takes one colour lookup per pair of entries when the pair holds one pixel (a super-hires line
    keeps one lookup per entry), and the picture is packed in the host's colour order once instead
    of swapping red and blue in every pixel of every frame. Denise stays emulated. The display
    self-test's 60 scenarios equal vAmiga's own work row for row, each fault planted on purpose is
    seen, and Lotus 2, Rick Dangerous, Lemmings and Civilization give the same routes as before,
    hash for hash. Their cost was not timed alone: with the Agnus/Denise steps and stage 7 below,
    Lotus 2 takes 0.89 of its 1.7.2 time per frame (Speed, at the end).
  - **The sweep shares its bound.** The sweep past the routes keeps at most 150,000 instructions.
    When it reaches more, the bound is now shared between each memory image and phase instead of
    the first one taking it all, and the report counts what is left out; under the bound nothing
    changes. On Cyber Games at the extended level, an unseen route of 18,000 frames goes from
    790,198 to 96,625 interpreted instructions.
  - **Routes that press 1 and 2, and Monkey Island 2's protection.** The main route of every game
    now taps 1 and 2, which Civilization's first screen waits for, and Monkey Island 2's route
    answers its copy protection: both main routes now reach the game's sound. The twelve delivered
    games other than Another World were converted again: all pass, with 0 instructions
    interpreted outside the Kickstart. A route is a script, not a validation of gameplay.
- **Amiga, Atari ST and X68000: the click that captures the mouse stays the window's.** A left
  click in the window captures the mouse; it also reached the game as a left click the player
  never meant. It is now consumed, and every later click is the game's, as before. On Another
  World this stray click locked the protection screen; a deliberate click or C there still does,
  so answer that screen with the joystick ([AMIGA.md](AMIGA.md)).
- **The converter window, on every machine: a step that runs out of time.** A conversion step
  that reaches its time limit is now named in the converter window in your language (eight
  languages): which step stopped, the limit, the likely causes and what to send, instead of
  Python's raw text. And a build or generation step (CMake, the compilers, the recompilers) that
  is still writing now goes past its limit, as long as its last line is younger than the limit,
  up to four times the limit. A step that writes nothing for a whole limit is stopped as before,
  Stop still stops it at once, and replays and probes keep their fixed limit. This came from a
  player whose small PC needed more than 30 minutes to compile Kirby's Adventure (NES); the
  slowness itself was not reproduced here.
- **The console menu no longer refuses a cartridge.** With a console or Adventure (ScummVM)
  chosen in the menu at the top of the window, a cartridge recognised as another machine's was
  listed as "Other console · ignored" and never converted; the menu's choice is kept between
  sessions, so a converter left on Adventure refused every cartridge. A recognised cartridge is
  now converted for its own machine, whatever the menu says, and the log says so in one line in
  your language. The menu still decides for a file nothing recognises (a dump without a header).
- **The question about games already compiled is clearer.** When added games are already
  compiled, the window now asks "Reconvert them?" and says what each answer does: Yes keeps them
  in the list to be converted again, No removes them from the list and leaves their executables
  as they are.
- **Disk space: the build folders of the newer machines are removed too.** After publication,
  Retro-Recomp removes a game's build folder; on the Amiga, the Atari ST, the Nintendo 64, the
  CPS-2, the PlayStation and the MSX it did not, and Options → Common → Disk space did not list
  those folders, so each conversion left a few hundred MB in `.build`. They are now removed like
  the others, and the ones earlier versions left appear in Disk space.
- **The game report** lists the five languages a generated game ships (`ui_languages`); it listed
  the converter's eight.
- **Capcom CPS-1 and CPS-2.** A set ready with no interpreter on its routes now says "no
  interpreter on the routes played", as the PC Engine does.
- **Master System and Game Gear: preparation for a future machine.** The banked Z80 chain now
  reads its memory map from one description per machine instead of the Sega mapper's constants,
  ready for a second Z80 machine. No machine is added and nothing changes for players: on the
  three games compared (two Sonic The Hedgehog, Alex Kidd in Miracle World), the generated code
  and the delivered executables are the same bytes as before.
- **Code left out by a limit is now counted, wherever a limit applied.** The tables of learned
  code have limits: the Mega Drive's work-RAM and Z80 variants, the Neo Geo's reference runs, the
  Super Nintendo's RAM-code rows, the Master System and Game Gear's compiled RAM windows. What
  went past a limit was left out without a trace; it is now counted in the conversion report and
  named in the conversion log. What is kept and generated does not change, and code left out
  still runs on the interpreter fallback, counted as before. No game read for this release
  reaches a limit; an authored Mega Drive cartridge does, and is counted. An import of shared
  paths also counts the rows its limits leave out.
- **Shared paths: what a sync or an import left out is said.** After a sync or an import of
  shared paths, the converter window says in one line, in your language, how many valid rows a
  limit of your local base could not keep and how many rows were refused as invalid. Rows you
  already had stay quiet.
- **Mega Drive: more of the code met past the routes becomes native.**
  - **A larger record.** The record a game keeps of the code that ran on the interpreter (F12)
    now holds 65,536 notes on the Mega Drive instead of 4,096; Ultimate Mortal Kombat 3 met
    13,871 unknown entries in one session and filled the old one. The other machines keep 4,096
    notes, and a record of 4,096 notes or fewer is the same file as in 1.7.2.
  - **Code found from the tables it already reached.** The conversion reads the pointer and jump
    tables of code it has already reached and adds their targets, never a scan of the ROM; a
    target runs as native code only when the CPU really gets there, and every refusal is counted
    in the report. On Ultimate Mortal Kombat 3's first conversion, a scripted walk of 36,000
    frames with a seed no conversion used ran 2.40 % of its instructions on the interpreter
    before, and 0.31 % and 0.28 % on two walks now. After two recorded walks and one more
    conversion, the recorded walk runs 0 interpreted and a new seed 0.30 %. The price is a larger
    game and a longer code generation (up to 3.2 times the native instructions on a first
    conversion).
  - **One more learning pass when the last one still used the interpreter** (Mega Drive and Super
    Nintendo): it learns what that pass recorded and generates the code again, once at most. On
    Sonic The Hedgehog 2 from shared paths, the sound CPU's 8,604 interpreted opcodes on its
    routes became 0.
  - Scripted walks, not a person's play; the machine time of the larger record is not measured
    yet.
- **PC Engine / TurboGrafx-16.**
  - **The player's own record**, promised in the 1.7.2 notes. A game now records, in a window,
    the code of the card that ran on the interpreter (F12 switches it), and the next conversion
    makes it native, read back against your own ROM; the record stays on your PC. The report's
    `recording_default` was true in 1.7.2 while no game recorded; it is now true because they do,
    and false on the Street Fighter II board, which does not record. On one scripted walk of
    Blazing Lazers (18,000 frames), 733,921 interpreted instructions became 0 after one recording
    and one conversion, equal to the fresh reference on every frame. One card and one walk, not a
    person's play.
  - **A start with I after Run.** The conversion also tries the start presses followed by a tap
    of I and keeps the best variant: Military Madness now reaches further into its game.
  - **The panel of this release:** the fifteen cards run 0 interpreted instructions and 0 guard
    misses on every route, on Windows. A checkout with no `.deps` fetched the engine at its pin by
    itself and converted Blazing Lazers.
- **Atari ST (experimental).**
  - **What ran on the interpreter becomes native at the next conversion.** An exported game keeps
    the player's own record (F12) of the code that ran on the interpreter, and the conversion
    sweeps the memory left at the end of its routes. The next conversion compiles both, behind the
    same guard on the latched opcode, counted apart from the observed code. On one scripted
    session of Turrican II played past its routes, native code goes from 6.9 % to 73 % with the
    sweep alone; native and interpreted traces of every frame stay byte-identical.
  - **Games start by themselves more often.** Disks are taken in the order their names mean, and
    the desktop starts the program a clear rule picks among several: of the eighteen games of the
    library that stopped on the desktop, six now start their program.
  - **Hatari's timer D patch is chosen per game**: Options → "Atari ST: timer D", auto, patched or
    exact. On auto, The Seven Gates of Jambala runs without the patch; an exact game costs more
    host time than the same game patched (an estimate, not a timing).
- **Game Boy Advance (experimental).**
  - **A first conversion reaches native code in fewer passes.** While the conversion's own runs
    interpret a routine, they now also note the routines it calls, so the next pass compiles them
    too instead of finding them one layer of calls at a time. From an empty library, Golden Sun
    took seven passes and still left 3.86 million instructions on the interpreter; it now takes
    five and leaves 0. Advance Wars and Pokémon Emerald reach 0 in two passes, The Minish Cap in
    three, with native code equal to the engine's interpreter on both scenarios of each.
  - **A conversion that differs from the interpreter fails.** A native run that errored, or whose
    picture, cycle count or memory differs from the engine's interpreter, now stops the
    conversion instead of passing.
  - **A Thumb store with an empty register list** writes the value the ARM7TDMI writes, in the
    interpreter and in the generated code; the loads of that kind are still not modelled. The
    limits of the code a game builds in RAM are counted in the report, never silent.
  - **Checked in a new process.** A quick state saved by one run and loaded by a new one gives the
    same picture (Metroid Fusion); a Flash save written by one run is read by the next (Sonic
    Advance 2); four scripted routes reach play with 0 interpreted instructions (Advance Wars,
    Wario Land 4, Metroid Fusion, Sonic Advance 2). The first minutes of each, not a level, and
    one cartridge each for states and saves.
  - **Shared paths, in the experimental tier.** The machine shares its paths as numbers about one
    exact cartridge, never its bytes. A row received from another player is a hint your own
    conversion checks again, and it is never saved or passed on; a conversion that fails with
    received rows, or whose code generator does not end on one, is made again without them.
  - The machine time of a frame has its own tool now; its quiet-PC pass is not done, so no figure
    is given.
- **Every machine: a game carries the notices of its own components.** Each converted game now
  embeds the licence notices of what is compiled into it, and no other machine's. This filled real
  gaps: X68000 games carried no notice at all and now carry theirs, the Neo Geo's native route
  carries GenesisRecomp's terms, and every game names its menu fonts. The Noto notice is gone
  from games, which hold no Noto glyph. A new machine's notice no longer touches the other
  machines' exports.

**Speed.** Measured on a quiet PC against 1.7.2, one pinned core, one warm-up then the best of two
runs of 1,200 frames, start-up included: Lotus 2 (Amiga) 0.89 of its 1.7.2 time per frame, Bomb
Jack (Atari ST) 1.01, Blazing Lazers (PC Engine) 1.02 and Sonic The Hedgehog 2 (Mega Drive) 1.01,
with Mega Man X2 (Super Nintendo) at 0.99 as the witness ([RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md)).
Apart from the Amiga, every figure stays within two per cent. These are host costs per frame, not
latency. Windows only; the MSX and the MSX2 are new and have no release to compare with, and the
Game Boy Advance has no frame-cost measure yet.

These are two new experimental machines, less machine time on the Amiga, native-code coverage on
four machines and limits that are now counted, each on the evidence above; none of them is a
measure of hardware fidelity, complete gameplay or physical latency, and the interpreter fallback
is still counted and shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.7.3 moves the game stamp of every machine (the converter's
own build steps are inputs of each), so **every export of 1.7.2, on every machine, is converted
again once** when you update, at the quick level, from its learned paths, and the window offers
it; the shared paths of the base are kept. The host stamp of every machine moves too, once, with
the notices each game now embeds; that adds nothing to the conversion. No build stamp moves. The
Amiga, Atari ST, Nintendo 64, Mega Drive, Super Nintendo, PC Engine and Neo Geo quick-state keys
move, so a quick state of 1.7.2 is refused cleanly on those seven machines, with a message
(nothing is lost but the state);
the states of the other machines with a key still load. Cartridge saves are kept; a save the new export cannot
use is set aside and never crashes or blocks the game. The Mega Drive, Super Nintendo and PC
Engine now write their saves through one shared file of code, with the same bytes on disk as
before. A Mega Drive game of 1.7.2 that exits beside a record of more than 4,096 notes does not
read it and writes its own session over it; the converter keeps its own copy. A Game Boy Advance
quick state is the engine's own file, with no key of ours: one made by a game converted before may
be refused. The MSX and the MSX2 are new: no export of theirs exists before 1.7.3. The details are in
[UPGRADES.md](UPGRADES.md#exports-of-172-in-173).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.7.2 — The PC Engine / TurboGrafx-16 is supported; the Amiga learns from the player's own play and the Atari ST's native code is specialised per opcode

- **PC Engine / TurboGrafx-16: supported.** The owner decided on 10 November 2026 that the
  machine is no longer experimental, after playing the fifteen exports of the release tree
  ([QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)).
  - **The engine pin** `6bb848e8` brings a larger capture format: a card that needs more than
    65,536 instruction identities now gets up to 1,048,576 (past that, left out and counted).
    Street Fighter II' Champion Edition runs 0 interpreted instructions on its three routes,
    where it ran 19.3 %, 33.5 % and 74.7 % interpreted.
  - **Shared paths:** a conversion that receives paths gives them to the engine as declared
    roots, never as captures (numbers only, in the experimental tier of the shared base). Where
    the play walk left a game paused, one more Run press is kept if the game answers.
  - **Backup RAM beside the game:** a game keeps the 2 KiB of the backup unit in
    `datas/saves/<game>-<card>.rrsram`; with no file it starts formatted, and a damaged file is
    set aside and never blocks the game. Boxyboy now starts and saves.
  - **The panel:** fifteen cards, each at 0 interpreted instructions on the routes it was
    converted with, every route equal to its reference, on Windows and on a Debian 13 PC.
  - **The limits, said plainly.** Native code covers what the conversion's own routes ran,
    not the whole game: code past them runs on the interpreter, counted and shown in the game.
    The routes are thinnest on Boxyboy, Military Madness, Space Harrier and Santatlantean. A
    PC Engine game keeps no player's record yet, and the report's
    `runtime_feedback.recording_default` wrongly reads `true`; both are corrected in 1.7.3.
    Frame cost, on a quiet PC against games built with the 1.7.1 pin (no published 1.7.1
    PC Engine export exists): 1.09x on Blazing Lazers and 1.04x on Street Fighter II' CE, whose
    start goes from 0.21 to 1.40 s (its 25 MB game unpacks to about 120 MB); the new pin's bus
    observer is ruled out, and the cause is not found. A large card converts slowly: Street
    Fighter II' CE took about 48 minutes on the owner's PC.
- **Commodore Amiga (experimental).**
  - **Your own play becomes native.** An exported game records the 68000 code it ran on the
    interpreter in RAM (F12 switches the record off), and the next conversion beside it makes
    that code native behind the same guard. It is counted apart in the report, never shared and
    never put in the library; proved on Windows and on a Debian 13 PC with scripted keys.
  - **Recompilation stages 1 to 4 and 6.** A debugging recorder off and the resload traps
    without breakpoints; Moira's 68000 code specialised per opcode and chained, with the latched
    opcode as the guard; the forms of 50 handlers translated to C (99.0 to 99.9 % of the
    instructions executed on two routes of four games); a sweep beyond the routes, counted apart when
    it runs; and the Blitter's copy blits through routines specialised by shape. The Copper stays
    emulated, as do Agnus, Denise, Paula and the CIAs. Every frame of the four panel games equals
    the fresh interpreted reference, and the processor vectors equal Moira's handlers: that is
    equality with Moira, not with the hardware.
  - **Routes and keys.** A long route of 18,000 frames at the extended level; a key now reaches a
    game that never enables its keyboard interrupt (Pinball Dreams), and F1 to F4 pick its tables.
  - **Installs.** The icon's `DATA` ToolType names the data folder (Drakkhen boots); a save
    reaches the disk whole or not at all; an archive with an intro or editor slave beside the game
    converts; Twylyte and California Games boot.
  - Saves (G7), route depth (G9), the panel (G12) and the honesty audit (G15) moved forward.
- **Atari ST (experimental).**
  - **Hatari's timer D patch is on**, on the owner's decision: TOS starts that timer far
    slower, so a game that uses it as TOS left it sees another rhythm. No fidelity is claimed for
    it, and Hatari names three games that need it off; none of the panel games relies on it.
  - **Hatari's code specialised per opcode, and chained.** The native code is now faster than
    the interpreter on four of the five games estimated (on a loaded PC, not a timing), and every
    frame of the forty panel routes equals the fresh reference.
  - **Saves and states:** a write after a seek without verify finds its sector (The Lurking
    Horror saves on EmuTOS), and quick states continue with their sound.
  - The panel is witnessed on a Debian 13 PC (G13); Atari ST paths are not shared for now, on the
    owner's decision (G16 not applicable).
- **Computers.** Full guest typing (Ctrl+Alt+K) now gives F1 to the computer too, and the help
  page names Ctrl+Alt+K and what it does to F1 to F10.
- **Sony PlayStation and PC Engine.** Fetching the engine goes through the
  shared setup gate, so two games converted at once on a fresh `.deps` no longer fetch it
  together.
- **Tests** no longer write the player's real `Export/datas`.
- **Known failures.** The Linux start crash of a compressed game is UPX 5.3.0's own,
  [upx/upx#18967](https://github.com/upx/upx/issues/18967) ([KNOWN_FAILURES.md](KNOWN_FAILURES.md)).

**Speed.** Measured on a quiet PC against 1.7.1, one pinned core, three runs of 1,200 frames:
Lotus 2 (Amiga) 0.80 and Bomb Jack (Atari ST) 0.86 of their 1.7.1 time per frame, with Mega Man X2
(Super Nintendo, code unchanged) at 1.00 as the witness ([RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md)).
These are host costs per frame, not latency. Windows only; the PC Engine has no speed figure
comparing it with a release.

These are one machine leaving the experimental status and native-code coverage on two
experimental machines, each on the evidence above; none of them is a measure of hardware
fidelity, complete gameplay or physical latency, and the interpreter fallback is still counted
and shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.7.2 moves the game stamps of the PC Engine, the Amiga, the
Atari ST and the PlayStation, so **their exports of 1.7.1 are converted again** from their
qualified paths, once, and the window offers it when you update. An X68000 export is upgraded
without rediscovery (its host stamp alone moves); the other machines' exports are not touched.
The PC Engine, Amiga and Atari ST quick-state keys move, so a quick state of 1.7.1 is refused
cleanly on those three machines, with a message (nothing is lost but the state); PlayStation
states still load. Cartridge saves are kept; a save the new export cannot use is set aside and
never crashes or blocks the game. The details are in
[UPGRADES.md](UPGRADES.md#exports-of-171-in-172).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.7.1 — The Atari ST, the Nintendo 64 and the PlayStation open as experimental machines; Adventure games (ScummVM) are supported; the Amiga and the Game Boy Advance run more of their code natively

- **Atari ST (experimental).** An Atari ST, STF or Mega ST floppy game (one disk image in
  IPF, STX, MSA or ST format, or a ZIP of up to eight disks played in the order of their
  names) becomes a standalone Windows or Linux executable that runs the game on Hatari,
  with native steps for the 68000 instructions its reference run saw executing and Hatari's
  interpreter, counted, for the others. EmuTOS 1.4 (free, fetched once with its source) is
  the default; you can choose your own TOS 1.00, 1.02 or 1.04 in Options, and some games need
  it (Turrican II does not run on EmuTOS). On the panel of ten games every route equals its
  fresh interpreted reference frame by frame (picture, sound, RAM, CPU registers), the
  compressed copy too, with a handful of interpreted instructions per route on most games
  (4 to 6 with EmuTOS) and 75 to 1,065 on the two that the desktop starts (Hatari's GEMDOS
  traps). Kick Off 2 stops on "Master file not present or damaged": a known limit, cause not
  found. Three games were converted and validated on a Debian 13 PC; none was played there. The
  owner tried the controls of nine games on 7 November (the gamepad works): a trial of the
  controls, not gameplay validation. Hardware fidelity is not claimed and latency is not
  measured. The STE, TT and Falcon, hard-disk images and CD-style media are out of scope.
- **Nintendo 64 (experimental).** A cartridge image (`.z64`, `.v64` or `.n64`, NTSC or PAL)
  becomes a standalone Windows executable that runs the game on Mupen64Plus-Next with the
  ParaLLEl renderer on Vulkan, with guarded native blocks for the VR4300 code its reference
  run saw and the core's interpreter, counted, for the rest. Super Mario 64 and Ocarina of
  Time (PAL) converted with 5.6 to 6.0 % of the instructions interpreted on the routes, 0 guard
  misses, and every frame equal (picture, sound, RDRAM, CPU registers) to a fresh reference
  on the core's interpreter. The owner played Super Mario 64, Ocarina of Time and Mario Kart 64
  (PAL) on 8 November and gave his go for an experimental opening, while finding Super Mario
  64's text unreadable; that was corrected afterwards, so the games he played predate the fix.
  Linux is witnessed on two games, headless; none was played there. A game's speed depends on
  the graphics card (integrated graphics are unverified) and no speed or real-time claim is
  made; frame pacing is uneven on Ocarina of Time, a game whose code moves under the TLB keeps
  that code interpreted, and the 64DD, the Transfer Pak and the Voice Recognition Unit are out.
  No independent processor vectors have been run and hardware fidelity is not claimed.
- **Sony PlayStation (experimental).** A disc as you have it (a PS1 Classics EBOOT, a CUE sheet
  with its BIN files, a CloneCD image, a bare image or an ISO, whose XA sound and CD audio are
  missing, and the report says so) becomes a standalone game on Beetle PSX, with native steps
  for the R3000A code the conversion saw run and the core's interpreter, counted, for the rest.
  NTSC-U, NTSC-J and PAL discs, two DualShock pads (analog mode, vibration), the first memory
  card, a disc-change action and the F3 graphics page. The BIOS is your own, embedded in the
  game; without one the game runs on OpenBIOS and the report says "free BIOS". On the ten
  panel discs, at most 0.0003 to 0.0131 % of the instructions ran on the interpreter on the two
  routes of each, and every route equals the core's interpreter frame by frame; 55,000 R3000A
  vectors and 1,150 GTE vectors pass (a model's behaviour, from ares, not a console). Ape
  Escape converted on a Debian 13 PC gives the same hashes as Windows. **Nobody has played the
  panel**; Ape Escape's play route stops at a dark screen after its "DUALSHOCK required" notice.
  Hardware fidelity is Beetle's, not measured here, and latency is not measured. The game
  executable is GPL-2.0 as a whole, carrying its licence text. Multitap, light guns, the
  hardware renderers, LibCrypt and CHD images are not supported. Off the panel, Tobal No. 1,
  which the owner played: rows a wrapping display reads and the game cannot draw are shown black,
  and a CUE sheet that leaves each CD-audio track's silent gap to the track before it is
  corrected in the sheet the game holds (your files do not change), which brought back its
  fight music. Other discs with such a sheet were not converted again.
- **What "native" means on four machines.** The PlayStation, the Nintendo 64, the Atari ST
  and the Amiga are not fully recompiled systems, and their window title now says **"Native
  CPU, emulated hardware"** where the others say "Native code". Each game runs on a complete emulator
  core inside the executable (Beetle PSX; Mupen64Plus-Next with ParaLLEl-RSP and
  ParaLLEl-RDP; Hatari; vAmiga with the Moira 68000), with its machine, its chips and their
  timing. Only the main CPU's instructions seen running during the conversion become native
  code, and that code is the core's own instruction handlers behind guards; the other
  chips stay the core's. The native share of these machines therefore measures how much CPU
  code avoids the core's interpreter: it cannot be compared with the figures of machines whose
  game code is translated, and it says nothing about hardware fidelity
  ([ARCHITECTURE.md](ARCHITECTURE.md#machines-that-run-on-an-emulator-core)).
- **Adventure games (ScummVM): supported.** The owner decided on 7 November 2026 that the
  category is no longer experimental. The profile says `supported`, the report and the window
  say it, in the eight languages, and the display still says **"emulated, 0 % native"**:
  ScummVM interprets the game, nothing is recompiled, and that never becomes a goal or a
  gap. The qualification matrix is made for recompiled machines, so the criteria are written
  in [SCUMMVM.md](SCUMMVM.md#what-supported-means-here): ScummVM's own detection, the owner's
  play trial (ten prototype executables of eight engine families on 6 November 2026, and the
  converter's own Lure of the Temptress played several times on 7 November), Windows built and
  a Linux witness on one small game, no window of the system, the options page, the written
  offer of the GPL source, and the limits (no Ogg Vorbis, FLAC or MP3 decoder yet). Nothing is
  claimed beyond what was played: no list of compatible games, no CPU or hardware fidelity, no
  measured latency.
  - **In the game.** Ctrl+F2 opens ScummVM's options on a Retro-Recomp page (menu language in
    the five game-menu languages, full screen, scaling, aspect ratio, volumes, mute), Ctrl+F1
    its Help tab, which lists every key; Ctrl+F5 stays ScummVM's own menu. Ctrl+F3 cycles the
    picture effects in the order of the host kit's F3 (sharp pixels, HQ2x, Scale2x, and the
    host kit's own scanlines), Ctrl+F4 switches pixel-perfect full screen. What you choose is
    kept in `datas/Retro-Recomp.ini` and applies to every adventure executable of the folder.
    On Windows ScummVM quits with Ctrl+Z or Alt+F4 (Ctrl+Q on Linux).
  - **Folders in the window.** Adding a game folder from the window (Add folder, or a drop) works
    for every adventure game, in Automatic and in Adventure (ScummVM): the files inside a game
    folder that ScummVM recognises are that game's data, not cartridges. **In the published
    1.7.0, selecting a game folder from the window finds nothing**: a game whose data has `.bin`
    files left the queue empty or filled it with one error row per data file. A folder that adds
    nothing now says so in the log, a reader that fails is one row in error, and the command
    line `batch` uses the same discovery.
  - **ScummVM in the packaged converter.** Retro-Recomp.exe looked for ScummVM's build in its own
    temporary folder, removed when it closes, so dropping a game folder fetched and compiled
    ScummVM again at every launch with nothing on screen (1.7.0 too). The build now lives in
    `.deps` beside the converter and is made once; its first time takes several minutes, and the
    window says so.
  - **ScummVM pack.** Options, Consoles, Adventure (ScummVM) has a button that fetches and compiles
    what adventure games need before their first conversion, in the background. It shows each step
    and the result, says when the pack is already there, and says to check the connection when there
    is no network (eight languages). A conversion still fetches what is missing by itself.
  - **A CMake error on a conversion.** Rebuilding an engine's runtime in a build folder made with the
    compiler at another place (the converter moved, or another copy of it made the build) stopped on
    CMake's search for SDL2. That folder now starts again. A build that stops says what is missing and
    what to do; the tool's own output stays in the log. Without Git, the window now says the tools are
    missing instead of failing.
  - **ScummVM's menus in Retro-Recomp's colours.** Every menu of an adventure game (the main menu, the
    options with the Retro-Recomp and Help pages, loading and saving) is dark and gold. Only colours
    change: the same fonts, layouts and files.
- **Commodore Amiga (experimental).**
  - Installs that load their files through the slave's own operating-system emulation (about
    1,180 of the 2,967 Amiga 500 installs of the maintainer's library that the profile reads)
    stopped at boot with "not enough memory": `Examine` and `ExNext` overwrote the memory behind
    a FileInfoBlock. They no longer do.
  - A wider Kickstart route: the icon's CUSTOM1 to 5, names with accents, a larger ExpMem and
    BaseMem, a registered WHDLoad, and a route that the game ends itself.
  - **The Kickstart's code runs as guarded native steps, written from your own image.** It used to
    be 81 to 98 % of the instructions of a Kickstart install (Might & Magic 3, Civilization,
    Skidmarks), all interpreted. The conversion keeps the addresses only, never a byte, in the
    private memory of that image; the generated steps and the game exist only in your own work
    folder and export, and the live-word guard sends a patched word back to the counted
    interpreter.
  - A quick state now continues the sound sample for sample (checked on three games, 200 frames
    each); a state of an earlier Amiga build is refused. The chipset's collision detection is on
    (it was off, so a game that reads it never saw a collision), CIA-B enters the slave as the
    system leaves it (Blood Money played noise from its first tune), and the window says so when
    a whole run is interpreted.
  - **Known limit:** Apidya's bee flickers, and is whole, cut to a thin strip or missing from
    frame to frame, because the game draws it with the blitter while the screen is scanned; a
    comparison with another emulator running the real WHDLoad shows the same character. Nothing
    here claims hardware fidelity, and no game was checked end to end.
- **Game Boy Advance (experimental).** Code that a game builds in work RAM and that no stretch of
  the cartridge holds (a decompressed overlay, a routine written word by word) is now native
  under a guard that compares the live bytes with the bytes seen; the routines whose bytes match
  none of the versions seen go to the interpreter, counted. On Golden Sun the interpreted
  instructions of the generic scenario fall from 17,740,494 to 32,394. The owner played the
  delivered Golden Sun and Minish Cap on 7 November and they work: a play trial, not an exit
  from the experimental status.

**Speed.** Measured on a quiet PC against 1.7.0, one pinned core: Rick Dangerous (Amiga) 1.015
and Secret of Mana (Super Nintendo) 1.00 of their 1.7.0 time per frame, within the noise of the
method ([RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md)). The Game Boy Advance run follows the
frame clock, so it shows only that Advance Wars keeps real time, not a cost. Windows only; none
of the new machines has a speed figure comparing it with a release.

These are three new experimental machines, one category of emulated games becoming supported,
and native-code coverage and window fixes on two machines, each on the evidence above; none of
them is a measure of hardware fidelity, complete gameplay or physical latency, and the
interpreter fallback is still counted and shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.7.1 moves the game stamp and the host stamp of every
machine of 1.7.0, so **every export of 1.7.0, on every machine, is converted again** from its
qualified paths, once, and the window offers it when you update; it is not a quick host-only
rebuild. The Mega Drive and Super Nintendo quick-state keys move, so a quick state of 1.7.0 is
refused cleanly on those two machines, with a message (nothing is lost but the state); the Amiga's
state of an earlier build is refused too, and the other machines' states still load. Cartridge
saves (battery SRAM, EEPROM, memory cards) are kept; a save the new export cannot use is set
aside and never crashes or blocks the game. The Atari ST, the Nintendo 64 and the PlayStation are
new: no export of theirs exists before 1.7.1. The details are in
[UPGRADES.md](UPGRADES.md#exports-of-170-in-171).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.7.0 — Capcom CPS-2 is supported; the Game Boy Advance, the Commodore Amiga and the adventure games of ScummVM open as experimental, and the host kit gains analog sticks and rumble

- **Capcom CPS-2: supported.** The owner played the eight panel games on 5 November
  2026 and the 17 sets of the final pass on 6 November, and decided that the machine
  is no longer experimental. The profile says `supported`, the report says `completed`
  and `board_tier: supported`, and the window says `supported`, in the
  eight languages. It stands on 17 sets of the 236 of its first scope (the standard
  boards): the owner's panel of eight, five sets drawn at random and the four sets whose
  files differ from the catalogue's. Each converts with 0 interpreted 68000 and Z80
  instructions on every route (the attract loop, a credited play route and one
  18,000-frame pseudo-random route; three sets also at the thorough level), the
  compressed copy equal to the fresh reference, a quick state resumed in a fresh
  process, and its EEPROM written at the first run and read at the second. A Debian 13 PC
  gives the same CPU, RAM, picture and sound hashes as Windows on all 51 routes. Against
  MAME 0.289, the pictures agree on 360 of 360 on six sets and on eight of nine more
  (one picture differs on two sets and a title animation runs one frame ahead on a
  third: named, not explained) and the sound is within 0.057 dB; MAME is not hardware,
  and the QSound DSP16 is still a high-level model. Games need the key file of your own
  romset (never supplied) and your own QSound DSP ROM. Not claimed: exact hardware,
  complete games (the routes are pseudo-random), physical latency, the other sets of
  the 236, the spinner and paddle sets, or a game played interactively on Linux. Its
  paths are shared like the CPS-1's and none is qualified yet, because none of the sets
  observes a path.
- **Game Boy Advance (experimental).** `.gba` cartridges (or a ZIP holding one) become a
  standalone Windows game with your own BIOS (`gba_bios.bin`): native code from what the
  game was seen to run, a counted interpreter for the rest, battery saves and the
  cartridge clock. Six cartridges (Pokémon Emerald, Mario Kart Super Circuit, The Minish
  Cap, Pokémon Mystery Dungeon Red, Super Mario Advance 2 and Golden Sun) were checked on
  Windows and on a Debian 13 PC against the engine's own interpreter, on the final
  picture, the guest's cycle count and hashes of the memory and the CPU registers over 600
  and 3,600 frames (12 scenario runs of 12 equal on Linux): five have 0 interpreted
  instructions on those scenarios, and Golden Sun runs 17.7 million instructions of its
  own code that has no copy in the cartridge, counted and reported. That interpreter is
  the engine's, not an independent oracle: no gameplay validation, no hardware fidelity
  claim. The owner played the delivered cartridges on 5 and 6 November 2026 and they work;
  that is a play trial, not an exit from the experimental status. The language chosen in
  Sonic Advance 2's menus is kept by its cartridge save across a restart (a cartridge that
  does not store it, such as Alien Hominid, asks again). The Linux player was not played;
  no link cable, e-Reader or cartridge sensors.
- **Commodore Amiga 500 (experimental).** WHDLoad installs (one `.lha` holding exactly one
  `.Slave` and the game's files or `Disk.N` images) become a standalone Windows game on the
  vAmiga core and Moira's 68000, with guarded native code for the 68000 code the game runs
  from RAM and a counted interpreter for everything else; the joystick, the mouse, the
  keyboard, quick states and the files an install saves are there. Installs that need no
  Kickstart run no code from Commodore's firmware. Installs that ask for a **Kickstart 1.3**
  convert with **your own image**, chosen in Options (one file or a folder of images,
  recognised by content): it goes only into the conversion's private work folder and your own
  export, never into the repository, the library or a shared record, and Retro-Recomp supplies
  none. Its code is interpreted and counted apart (`kickstart_interpreted` in the report), so
  these games are not native-only: on five installs (Black Tiger, Flying Shark, North & South,
  Dungeon Master, Hostages) the game's own code is native and 1.6 to 7.7 million Kickstart
  instructions are interpreted on the main route. Kickstart 1.2 and 3.x installs, ADF and IPF
  images, hard-disk images, the Amiga 1200, the CD32 and the CDTV are not supported. The ten
  installs of the first panel (Rick Dangerous, Lemmings, Elite, Pinball Dreams, Speedball 2,
  Turrican 2, Shadow of the Beast, Lotus 2, Cannon Fodder, Prince of Persia) converted with 0
  interpreted instructions on their two routes of 3,000 frames; on Rick Dangerous the trace of
  every frame (picture, sound, RAM, CPU registers) equals the interpreted reference machine's,
  and one conversion on a Debian 13 PC validated on both routes (not played there; the
  Kickstart installs were not run on Linux). The owner played the ten and they work: a play
  trial, not an exit from the experimental status, and it does not cover the five Kickstart
  installs. Hardware fidelity is not claimed (private comparisons with another emulator match
  most reference frames of some installs and fewer of others), no game was checked end to end,
  and physical latency is not measured. After a quick state is loaded, the sound samples are
  not bit-identical to an unbroken run. The box-art lookup also tries a game's own name, so
  Lotus 2 and Speedball 2 find their boxes. Known limit: installs that load their files
  through the slave's own system emulation (Another World and 4D Sports Boxing among
  them) stop with "not enough memory"; the message names the file and the AmigaDOS error.
- **PC Engine / TurboGrafx-16: US cards and a Linux build.** The machine is named PC
  Engine / TurboGrafx-16 where it is listed (the export folder stays `PC Engine`). The
  reader tells the two bit orders of a dump apart by the first instruction at the reset
  vector when the vector is plausible both ways (4 of the 91 US cards of the
  maintainer's library), so a bit-reversed dump is read as such. Twelve conversions of eleven US cards
  converted with 0 interpreted instructions and 0 guard misses on the routes played, the
  native run equal to the interpreted reference frame by frame, the compressed copy equal
  and a quick state resumed in a fresh process; the owner has not played any of these eleven cards,
  and no real bit-reversed dump exists in his library (two copies made for the test).
  A Linux build now converts HuCards: 9 of the 11 cards chosen (6 of the first panel, 3 US cards) give the CPU, RAM,
  picture and sound hashes of Windows (two were not run there). The processor is compared
  with 640,000 independent HuC6280 vectors: 563,514 of the 572,519 comparable agree on the
  interpreter, three differences are known, and 9,097 native cases show no difference with
  the interpreter; the oracle is an emulator, not silicon. The machine stays experimental.
- **Adventure games (ScummVM), a category of its own (experimental).** A folder of a
  point-and-click adventure that ScummVM's own detection recognises becomes one
  executable holding ScummVM and your own game files, to click and play; its settings
  and saves are in `datas/` beside it, and nothing is extracted. **It is emulated and 0 %
  native, and stays so**: ScummVM interprets the game, so the measures of native code and
  CPU fidelity do not apply and none is claimed (the five measures do not apply the same
  way here as to the consoles; it is not part of the qualification matrix). Gameplay is
  checked game by game: the owner played ten executables of eight engine families on
  6 November 2026 (a play trial of prototypes), and physical latency is not measured. The
  game data is yours and stays private; an executable that holds it is not to be shared.
  ScummVM and Retro-Recomp's patch of it are under the GPL (version 3 or later), apart from
  the MIT code, and each executable carries the licence text and a written offer of the
  source (the release publishes the source archive). The menus come in five languages
  (English, French, Italian, Spanish, German); the music needs no MT-32 ROM. Windows is
  built; Linux is witnessed on one small game (Lure of the Temptress) only. Games that
  need Ogg Vorbis, FLAC or MP3 decoders (CD audio rips, compressed speech) are not
  supported yet. The engine is fetched (pinned sources) and built on your PC with the
  portable tools on the first conversion; a game never opens an error window (a fatal
  error goes to `scummvm.log`, a crash to `crash.log`), and a folder search before the
  tools are installed says so instead of failing.

- **Box art for the CPS family.** The CPS-1, the CPS-1.5 and the CPS-2 find their
  covers from the MAME thumbnails of libretro, and from ScreenScraper and TheGamesDB:
  the set's catalogue title is tried, then its parent's, so a clone shows its parent's
  box. A repository that files one box under two spellings no longer makes the choice
  ambiguous for these machines; no choice of another machine changes. Existing exports
  get their icon on the next conversion.
- **The EEPROM is saved off the frame.** A CPS-1.5 or CPS-2 game changes its cells one
  after another at start and on a coin, and each change wrote the file at once, with a
  flush that can wait long on a busy disk (a frame log of `ssf2` showed single frames of
  several seconds). A worker thread now writes the last contents about a second after the
  EEPROM has been stable, and the end of play writes at once; a stop of the program within
  that second loses that last change.
- **The host kit: analog sticks, rumble, a graphics page, larger pictures, disc change
  and twenty controls.** Five capabilities of the player shell, written for every machine
  and off for a machine that does not declare them: a stick dead zone row, a Vibration row,
  the F3 graphics page, a picture that grows past its opening size, a Change disc action,
  and up to twenty controls per machine, with an F2 page that scrolls past fifteen rows and
  triggers bindable as buttons. **No machine of 1.6.9 declares any of them**: on the eleven
  consoles the menus, the input, the bindings, the preferences and the pictures are
  unchanged (the X68000 and a three-player CPS-1 game give identical pictures, traces,
  audio pushes, states and preferences with and without the change). Not measured: a real
  gamepad (stick values and rumble go through SDL's virtual controller only), a real
  display, and Linux.
- **Interpreter hints of the newest machines.** A game keeps the interpreter misses it
  meets as hints for the next recompilation. The recorder dropped every kind above the
  CPS-1's, so the CPS-2, PC Engine, Game Boy Advance and Amiga hints were never recorded;
  it now accepts every machine's. This moves the game stamp of every machine, which is
  why every 1.6.9 export is converted again in 1.7.0.
- **Computers.** A press of the middle mouse button (the wheel) releases a captured
  mouse, as Ctrl+Alt+M does; the button never reaches the game.
- **The converter window.** The options are two tabs, Common and Consoles, with a list at
  the top of Consoles to choose the machine (fourteen tabs no longer fitted); the ROM
  picker offers every machine's own files, the Amiga's `.lha` included. The CPS boards
  convert again with the Visual Studio fallback (the new EEPROM writer did not compile
  there).

**Speed.** Measured on a quiet PC against 1.6.9, one pinned core, on the machines whose
game code moved: Final Fight (CPS-1) 1.00, 19XX (CPS-2) 0.99 and R-Type (X68000) 1.00
of their 1.6.9 time per frame, within the noise of the method
([RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md)). The other machines only gained lines
that run once per recorded miss. Windows only; none of the new machines (nor the ScummVM
games) has a speed figure.

These are three new experimental machines and a category of emulated adventure games, one machine leaving the experimental tier,
and input, covers and recorder changes, each on the evidence above; none of them is a measure of hardware
fidelity, complete gameplay or physical latency, and the interpreter fallback is still
counted and shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.7.0 moves the game stamp and the host stamp of all
eleven earlier consoles (no build stamp), so every export of 1.6.9 is converted again,
with its discovery routes and from its qualified paths, once, when it is upgraded: it is
not the quick host-only rebuild of a smaller update. Only the Mega Drive and Super Nintendo quick-state keys move (the new strings are
in their catalogue): a quick state of 1.6.9 is refused cleanly there, with a message
(nothing is lost but the state); the states of the NES, Neo Geo, CPS-1, CPS-2, PC Engine
and X68000 still load, and the Master System, Game Gear and Game Boy have none to
refuse. The Game Boy Advance, the Amiga and the ScummVM games are new: no export of theirs exists before 1.7.0. Cartridge saves (battery SRAM, EEPROM, memory cards) are kept; a save the new
export cannot use is set aside and never crashes or blocks the game. Exports older than
1.6.9 are converted in full. The details and the evidence are in
[UPGRADES.md](UPGRADES.md#exports-of-169-in-170).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.6.9 — The Sharp X68000 and the QSound boards are supported; Capcom CPS-2 and the PC Engine open as experimental machines

- **Sharp X68000: supported.** On 5 November 2026 the owner played five more
  converted games (Double Target, Fancy Qix, Twins, Danger Area and Pac-Land,
  drawn at random from his collection) and decided that it is no longer
  experimental. The profile says `supported`, the conversion report writes it, and
  the window (the options note, the credits line and the scope of the sharing) no
  longer calls the machine experimental, in the eight languages. It stands on a
  panel of 21 named games converted on Windows and on a Debian 13 PC with the same
  CPU, memory, picture and sound hashes, no interpreted instruction on the routes
  run, the compressed copy matching the fresh reference, and a quick state resumed
  in a fresh process. It does not say exact hardware, complete gameplay or physical
  latency: the independent CPU evidence and the hardware evidence stay partial (22
  vectors of undefined decimal arithmetic out of 2,895; MAME compared on five
  games, the sound not compared), as they do for the other supported machines.
  Scope: floppy games (DIM, XDF, a standard D88 and sets of up to ten disks), no
  hard-disk images; the few games that play only through an external Roland MIDI
  module run silent and the report says so; the screen contrast of the system port
  is a known difference with MAME.
- **The X68000 shares its paths, in both directions.** What a conversion
  discovers is sent as numbers about your own disks and your own IPL (never a byte
  of either), and the paths other players found are taken as hints before the first
  pass, as the CPS-1 does: the base's withdrawable development tier, a path
  qualified only for the engine revision that validated it, the whole sharing
  withdrawn by one line. On the proof game, 34,740 received instructions guide the
  first pass, and the CPU, RAM, picture and sound hashes of the three routes are the
  same as without them. The X68000 keeps its full scan when paths exist (it finds
  its mouse and keyboard routes by replaying them), so the base does not shorten a
  conversion. A game of an IPL that differs from the sender's keeps the disk paths
  and ignores the IPL ones.
- **The QSound boards of the CPS-1 (CPS-1.5) are supported.** On 5 November 2026
  the owner played The Punisher, Cadillacs and Dinosaurs and Warriors of Fate
  and took the 18 sets out of the tier they were in since 1.6.7. A report says `completed` and
  `board_tier: supported`; the code, the pictures and the sound of an export of 1.6.8
  do not change. They still need your own QSound DSP ROM (`dl-1425.bin`, or the
  `qsound.zip` that holds it) chosen in Options → Capcom CPS-1, and the DSP16 is
  still a high-level model after MAME's, not a run of the DSP16 program.
- **Capcom CPS-2 opens as an experimental machine.** It is the 1993 to 2004 arcade
  board (a 16 MHz 68000 with an encrypted program, an object chip of its own and the
  QSound sound board), converted by the pipeline of its elder board. Its games need the key file of your
  own romset (`ssf2.key`, never supplied) and your own QSound DSP ROM; a set
  without its key is refused by name, and the key never appears in a report. Eight
  sets of the panel convert in 100 to 145 seconds, with executables of 17.8 to
  29.8 MiB: 0 interpreted 68000 and Z80 instructions on both routes, the compressed
  copy equal to the reference, a quick state continued in a fresh process. The
  owner played the eight and they work; that is a play trial and not a decision to
  leave the experimental status. The board runs at the speed MAME models (slowed by
  0.7375 for waitstates MAME does not emulate), which is a working model and not a
  measurement of the hardware. It takes no path from the shared base and gives none.
- **The PC Engine (TurboGrafx-16) opens as an experimental machine.** HuCard dumps
  (`.pce`, or a ZIP holding one) become a standalone Windows game on the
  pcenginerecomp engine, with two players, quick states and the host kit's window and
  controls. On a first panel of ten real HuCards, played on two routes of 3,600
  frames each: eight run native on the routes played (0 interpreted instructions,
  0 guard misses, per-frame CPU, RAM, picture and sound traces equal to the
  interpreted reference, the compressed copy equal, a quick state resumed in a
  fresh process); Street Fighter II' Champion Edition is partly native (71.7
  million instructions native against 28.6 million interpreted on its attract
  route, counted in the report, because it reaches the engine's bound of 65,536
  instruction identities); a SuperGrafx game is refused because its picture never
  appears. "Native" here means every instruction that ran, on the routes played;
  code the routes did not reach stays interpreted and counted. The owner played
  eight HuCards and they work (the exports played came from a slightly older tree
  than the released one): a play trial, not an exit from the experimental status.
- **Master System and Game Gear.** Two defects of the optional "functions" engine
  found by a panel of twelve games are fixed: a `HALT` behind a `DD` or `FD` prefix
  (it made the C build of Shining Force II fail), and a routine that reads the data
  after its `CALL` and returns through another address than the one pushed (each
  call site now checks it, at the cost of one more call per site). The 15 games of
  the 1.6.4 batch give the same reference match as in 1.6.7. Shining Force II now
  builds but still differs from the reference from frame 15, and one divergence of
  Streets of Rage (a `RET` across a chain of tail jumps) is not solved; the default
  banked engine is untouched. The report names the mapper, the video chip and the
  sound chip as devices (none runs a program, none claims hardware fidelity) and the
  routes whose picture stops changing early. The owner played Sonic The Hedgehog and
  Wonder Boy III on the Master System, and Sonic The Hedgehog and Super Columns on the
  Game Gear.
- **Game Boy and Super Nintendo.** The owner played Link's Awakening and Kirby's
  Dream Land, and Super Mario World and A Link to the Past, on 5 November 2026
  (0 interpreted instructions on the tested routes). On the Game Boy, the line that
  counts the instructions run one by one now names the `0xFF00-0xFF7F` range (the
  hardware registers) instead of "high memory", in the eight languages; the
  count itself does not change.
- **Players 3 and 4, and the keyboard of a computer.** Gamepad Quit and Restart,
  and the trigger speed controls, are watched on player 1's pad only: on a
  two-player console too, player 2 holding Start and Select no longer restarts or
  quits the game. A player whose pad column an adapter leaves empty gets player 1's
  buttons, and players 3 and 4 of a board that has them get keys of their own
  ([CONTROLS.md](CONTROLS.md#players-3-and-4)). On a computer, a row of the F2 page,
  **Keyboard (Ctrl+Alt+K): game controls / computer only**, hands the whole keyboard
  to the computer, kept per game.
- **Smaller uploads.** An upload to your account now sends only the paths the local
  base does not already hold for the same ROM; a game with nothing new sends no
  record.
- **Credits.** The credits page names the projects the CPS-2 and the PC Engine
  build on (marked experimental), and already those of the Commodore Amiga
  (vAmiga and its 68000 core Moira, by Dirk W. Hoffmann) and the Game Boy Advance
  (gbarecomp and arm-recomp-core), marked as in preparation: neither machine is in
  the converter yet.
- **Under the hood.** The generator of native code that the X68000 used for
  the 68000 instructions it runs from RAM is a shared module, so another computer can
  reuse it; on three games the 120 generated files are byte for byte the same.

**Speed.** Measured on a quiet PC against 1.6.8, one pinned core, nine games:
eight between 0.96 and 1.01 of their 1.6.8 time per frame, within the noise of the
method; R-Type on the X68000 at 1.03, which a run twice as long shows to be a start
about 70 ms longer, not a cost per frame (cause not found yet;
[RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md)). Host time only. The CPS-1 and
the QSound boards now test the board kind on every bus access and the CPS-2's
priority plane on every drawn tile pixel; the pictures and sounds are identical and
the cost was not measured.

These are native-code and CPU-fidelity changes, new experimental machines and
play trials by the owner; none of them is a measure of hardware fidelity, complete
gameplay or physical latency, and the interpreter fallback is still counted and
shown per CPU and per device wherever it is used.

**Your exports and quick states.** 1.6.9 moves the game stamp and the host stamp of
all nine earlier consoles (no build stamp), so every export of 1.6.8 is converted
again once when it is upgraded; a game the shared base knows still starts from its
qualified paths with the quick check. Only the quick-state keys of the CPS-1 and the
QSound boards move: their F8/F9 states of 1.6.8 are refused cleanly, with a message
(nothing is lost but the state). The Mega Drive, Super Nintendo, Neo Geo, NES and
X68000 states of 1.6.8 still load. Cartridge saves (battery SRAM, EEPROM, memory
cards) are kept; a save the new export cannot use is set aside and never crashes or
blocks the game. Exports older than 1.6.8 are converted in full. The details and the
evidence are in [UPGRADES.md](UPGRADES.md).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.6.8 — An older library follows the pinned sources again, the Mega Drive 68000 and the Game Boy start closer to the console, the Super Nintendo ROM read loses its division

- **An older library no longer refuses every conversion.** Every conversion first
  prepares the shared sources in `.deps`: the engine of the Master System and
  Game Gear and SDL2. Up to 1.6.7, a checkout of another revision than the pin
  was refused ("unexpected SDL version"), and nothing converted: a library whose
  `.deps` an old release had made did that from 1.6.4 on, when SDL moved from
  2.32.8 to 2.32.10 (found on 3 November 2026, reusing an old workspace).
  Now a clean checkout of another revision fetches the pinned one, checks it out
  and rebuilds what depends on it, once ("Updating SDL to the pinned
  revision…", in the eight languages of the window). The conversion still stops,
  and leaves the folder as it is, with a message of its own for each case:
  tracked files carry local edits, the folder is not a git checkout, or the
  pinned revision cannot be fetched (offline). Untracked files, such as the SDL
  build and install folders, are not edits. No game changes for this: the pins do
  not move.
- **Mega Drive.** The 452 test vectors for which the 68000's bus layout was still
  wrong are corrected: the order of the accesses of a long read-modify-write to
  memory, of `ADDX.L` and `SUBX.L` on two predecrement operands, of the internal
  clocks before the first read, of `ANDI`, `ORI`, `EORI` and `MOVE` to the
  condition code register, and of `LINK` and `MOVEP`. 2,873 of the 2,895
  independent vectors now agree on every check; the 22 left are `ABCD`, `SBCD`
  and `NBCD` on operands that are not decimal digits, which the manual leaves
  undefined. The total clocks of an instruction do not change, only where its
  accesses fall, so a frame-timed effect can still shift (on the eleven-game
  campaign, 21 of 22 routes are identical to 1.6.7; on the play route of Shinobi
  III the 68000 and the Z80 meet at the scheduler's rendezvous on the other side
  of a few clocks, and the frame ends five instructions apart, which is the
  approximation between the two processors and not a bug of one of them). The
  report's Z80 hash is now taken field by field, so the same Z80 gives the same
  value on Windows and on Linux; **a report of 1.6.7 and one of 1.6.8 are no
  longer comparable on that one field.** The liveness of each route is recorded
  (gate G8). A Debian 13 PC gives identical hashes on 6 of 6 routes of three games
  (Sonic The Hedgehog 2, NBA Jam Tournament Edition, Streets of Rage 2). A first
  comparison with MAME 0.289 on eleven games, no input on either side, matches 78
  of the 80 still pictures of MAME in shape and in the level of every colour
  channel; the two emulators write the eight levels of a channel with different
  tables (at most 3 of 255 apart), which was not changed, and sound is not
  compared. MAME is not hardware. The cost of the corrected layout on the
  translated steps is small and not measured. **Mega Drive quick states of 1.6.7
  are refused cleanly.**
- **Game Boy.** The state right after the boot ROM is closer to the console: the
  sound unit starts with channel 1 on at volume 0 (`$FF26` reads `$F1`), the LCD
  starts where the common console (the DMG ABC) leaves it, in vertical blank with
  LY reading 0, and a serial transfer with the internal clock ends on the phase
  of the divider. The sound unit also follows the power switch, the length
  counters and the sweep calculation as the test ROMs expect. On the 152 test ROMs
  of blargg and Mooneye run on the delivered files, 144 pass (128 in 1.6.7): all 94
  of Mooneye, and 18 of the 24 `dmg_sound` tests. The eight left are listed in
  [KNOWN_FAILURES.md](KNOWN_FAILURES.md): six `dmg_sound` tests on the wave
  channel read, trigger and write while it plays, and the two `oam_bug`
  `7-timing_effect` ROMs, for which the cause of the difference between the
  generated code and the interpreter was found and not corrected. **The LCD
  starts nine lines later in the frame, so a game of 1.6.7 that is converted
  again no longer replays frame for frame what it did:** on twelve games the
  program counter and the work RAM at the end of a frame differ from the first
  frames on most of them (Tetris deals other pieces on its long route), and all
  twelve stay alive. The sound rules alone change no picture, no work RAM and no
  program counter on any of the 48 routes. A Windows and a Debian 13 build give
  identical per-frame traces on those 48 routes. This was not heard against a
  console.
- **Super Nintendo.** The pinned engine ended every ROM byte read in a 32-bit
  division. It is now a mask when the image size is a power of two (every image
  the loader pads) and stays the division for any other size, so the address is the
  same in every case. This is the cause found, by reading the code and counting
  calls, of the 4 % that Secret of Mana cost more in 1.6.7. On a quiet PC
  Secret of Mana now takes 13 % less host time per frame than in 1.6.7 (with the
  engine move below; the two were not separated). The
  engine moves to `snesrecomp` `fb8cf15`: on eight games, one per board, the 21
  hash fields of the six probe files are the same at the old and at the new pin,
  and the twelve games of the panel convert with 0 interpreted 65816 and SPC700
  opcodes. In emulation mode the 65816 stack instructions (`PEA`, `PEI`, `PER`,
  `PHD`, `PLD`, `JSL`, `RTL` and `JSR (a,x)`) step the stack pointer as the
  independent vectors expect, and `PEA` loses a hack of the pinned engine that
  zeroed Y for the operand `$C2AE` (six cartridges that hold those bytes convert
  with identical hashes on the standard routes). The SPC700 `EI` and `DI` take 3
  cycles, not 2: only Chrono Trigger's sound driver runs them among the games
  compared, and its conversion keeps the same pictures in the demo with another
  sound hash. Every final check records its audible frames, and the report says
  that no independent CPU oracle backs the reference. A Linux build gives the same
  per-frame traces as Windows on four games and twelve routes. Quick states of
  1.6.7 are refused cleanly on the Super Nintendo.
- **Sharp X68000 (experimental).** The 5 % that R-Type cost more in 1.6.7 comes
  from the colour correction of that release: the conversion of the picture to
  32-bit pixels, which until 1.6.6 lived in the window kit and so never ran in a
  headless run, moved into the machine and ran on every frame, even when nothing
  reads the picture (65,536 pixels a frame on R-Type). The machine now converts
  only when the host reads the picture (libretro's video-enabled bit; the
  reference host answers from what it does with it: a trace, a report, a capture
  or a window). Counted on R-Type over 900 frames: 0 frames converted without a
  report, 899 with one; a state saved at frame 800 is the same file either way,
  and the hashes of a conversion of R-Type and of Bubble Bobble are unchanged. In a
  window nothing changes for the player. On a quiet PC R-Type takes 5 % less
  host time per frame than in 1.6.7 (headless). Quick states of 1.6.7 are
  refused cleanly on the X68000.

**Speed.** Measured on a quiet PC against 1.6.7, one pinned core, nine games:
Secret of Mana 0.87 and R-Type 0.95 of their 1.6.7 time per frame, the seven
others between 0.99 and 1.02, within the noise of the method
([RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md)). Host time only: it says
nothing about fidelity, gameplay or latency.

These are native-code and CPU-fidelity changes, independent evidence and
start-state corrections; none of them is a measure of hardware fidelity,
gameplay validation or physical latency, and the interpreter fallback is still
counted and shown per CPU wherever it is used.

**Documentation and notices.** The qualification matrix reads with symbols, and
a progress bar per console (the share of the gates met, approximate and not a
quality score) sits in [QUALIFICATION.md](QUALIFICATION.md) and the README,
written from the matrix by a tool and checked by a test. The notices now credit
SameBoy (Expat licence, Lior Halphon) for the colour compatibility palette
tables of the Game Boy runtime, which every Game Boy export carries, and no
longer call the Mega Drive, Super Nintendo, Neo Geo and CPS-1 experimental.

**Your exports and quick states.** 1.6.8 moves the game stamp of every console
(the library fix is in the shared `core`) and the host stamp of every console
(the notices), no build stamp, so every export of 1.6.7 is rebuilt once on its
next conversion; a game the shared base
knows still starts from its qualified paths with the quick check. F8/F9 quick
states written by 1.6.7 are refused cleanly, with a message, on the Mega Drive,
the Super Nintendo and the Sharp X68000, where the state's key moved (nothing is lost but that
state); the other consoles keep theirs. Cartridge saves (battery SRAM, EEPROM,
memory cards) are kept; a save the new export cannot use is set aside and never
crashes or blocks the game. Exports older than 1.6.7 are converted in full. The
details and the evidence are in [UPGRADES.md](UPGRADES.md).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.6.7 — QSound boards join in a tier of their own, Star Ocean and ExHiROM Super Nintendo games convert, smaller reproducible Windows games, independent CPU evidence on more machines

- **Games that did not convert and now do.** Each was investigated, its cause
  found and fixed in the converter, and taken off the
  [KNOWN_FAILURES.md](KNOWN_FAILURES.md) list. "Converts" means the conversion
  and its checks against the reference pass, with the interpreter counts the
  report shows; it says nothing about gameplay.
  - Super Nintendo: Star Ocean (S-DD1, 6 MiB, both translations of the library):
    the cartridge's RAM was served in banks that are the chip's ROM windows, so
    the game read save RAM instead of its data; the S-DD1 board now has its own
    clause, and S-DD1 cartridges may be up to 8 MiB. Dragon Quest III and Tales of
    Phantasia (ExHiROM, 6 MiB, the English translations): the ExHiROM map is now
    in the bus and the loader. Four cartridges whose header checksum was never
    filled in (Power Drive Europe, Fireteam Rogue, Steven Seagal Is The Final
    Option, Wile E Coyote's Revenge) are accepted when the rest of the header is
    credible. All of them convert with the compressed copy equal to the
    reference; only what their routes reach is claimed. The Japanese-translated
    file of Tales of Phantasia has a header the converter cannot validate and
    stays refused.
  The other entries of that page stay open, with what was tried; it also lists,
  for the first time, the games delivered unpacked (Choujin on Debian).
- **The QSound boards.** The 18 sets that used them (Warriors of Fate, Cadillacs
  and Dinosaurs, The Punisher, Saturday Night Slam Masters, Muscle Bomber and
  their clones) are no longer refused with the reason `qsound`: they form the
  CPS-1.5 tier. The tier is experimental.
  They need your own QSound DSP ROM (`dl-1425.bin`, or the `qsound.zip`
  that holds it) chosen in Options → Capcom CPS-1. The Z80 program is decrypted
  (Kabuki; checked byte for byte against MAME 0.289 on six sets) and the DSP16 is
  a high-level model after MAME's, not a run of the DSP16 program: the report
  says so (`audio_model.dsp16`, `executed: false`). The five sets of the test
  collection convert at the Standard level (5 of 5; 0 interpreted 68000 and Z80
  instructions on both routes, the compressed copy replayed, a quick state
  resumed in a fresh process), and against MAME 0.289 their pictures are
  identical on all but one of the pictures compared (3,599 of 3,600) and their sound is within 0.003 to
  0.011 dB (median level, each channel). That compares this port of the model
  with MAME's, not with hardware. These sets say their tier in their reports and
  stay out of the evidence behind the profile, which keeps its status; a CPS
  Changer cartridge set stays refused.
- **Super Nintendo.** Code that lives in RAM and that no scan has seen executing
  (Secret of Mana's game logic, most sound drivers) no longer goes to the counted
  interpreter: it runs through the compiled body of its opcode and is counted
  apart, as `compiled_unobserved`, a third figure per CPU taken out of the
  native count (the fallback is never folded into it). The independent 65816
  and SPC700 vectors found five defects of the pinned cores, corrected in our
  copy: the emulation-mode `RTI`, `TCS` and `TXS`, a taken branch that crosses a
  page, the direct-page wrap, and the SPC700 `DIV`. Every conversion now
  replays the compressed copy on every route against the fresh reference and
  records the liveness of each route (a frozen `play` route is refused). A save
  file the game cannot use is set aside as `<name>.unusable-N` (never deleted)
  instead of being kept in place with saving silently off, with a short notice.
  The cost of the RAM-code change per frame was not measured.
- **Game Boy.** `EI` now enables interrupts one instruction later, as on the
  console (the same rule in every path, with the `EI ; HALT` case checked); a
  game waiting in `HALT` steps through the pixel transfer in longer steps, with
  the wake-up on the same cycle; the unwired bits of the I/O registers read 1;
  the comparison with the reference interpreter now covers the whole length of
  every route from the extended level on; and the guarded helpers that take over
  recognised routines of writable code are counted apart. Against the 404,358
  independent SM83 vectors that touch plain memory, 402,589 match. The public
  test ROMs of blargg and Mooneye run on the delivered files: of 152 applicable
  DMG tests, 128 pass, 20 fail and 4 give no verdict (the failures are listed in
  [KNOWN_FAILURES.md](KNOWN_FAILURES.md) with the probable causes, none
  corrected here). A campaign of twelve games at the extended level converted
  all twelve with no interpreter cycle on any final route; a Debian 13 PC gave
  identical hashes on 15 of 15 routes of three games. Nothing here is a
  gameplay measure beyond the routes run.
- **NES.** The quick state of 1.6.5 and 1.6.6 left out the cartridge's PRG
  register on the boards that keep their PRG bank in it (MMC1, MMC2 and MMC4,
  the VRC boards, VRC6, Bandai, Sunsoft and a few others): after F9 it came back
  as 0 until the game wrote it again, so a game that does not write it at once ran
  on bank 0. Found on Esper Dream 2, whose delivered-file check now passes; how
  much a played game suffered is not measured. Converting a game again with
  1.6.7 corrects it. The Zapper catalogue no longer carries 122 CRCs taken from a
  GPL-3 database: the same 19 games of the maintainer's library get the Zapper,
  from the cartridge header or the exact title. A panel of ten games of other
  mapper families converted at the thorough level (10 of 10), and the same hashes
  came out on Windows and on a Debian 13 PC.
- **Master System and Game Gear.** The acceptance of an interrupt by the banked
  engine, including inside a repeating block instruction, is proved against the
  reference CPU on 720 states (it was already right: the proof was missing). The
  "functions" engine now replays the compressed copy (compared with the final
  pass of the same build, since its `play` route has no fresh reference) and starts
  from the documented reset state (`AF` and `SP` at `$FFFF`).
- **Mega Drive.** The instruction rules found by the independent 68000 vectors
  are applied: `RTR`, `NEGX` on a zero result, the clocks of the long `ADD`,
  `SUB`, `AND`, `OR`, `EOR`, `ADDA` and `SUBA`, `CMPA.W`, `BCHG`, `BCLR` and `BSET`
  by bit number, `Scc Dn`, `BTST Dn,#imm`, and `LINK A7` and `UNLK A7`. Of the
  2,895 vectors 2,421 agree now (2,315 before); the rest are decimal arithmetic on
  non-decimal digits and the layout of bus transactions. A game that runs one of
  these instructions sees slightly different clocks, so frame-timed effects can
  shift by them. Three games compared A/B and eleven in a campaign all convert
  with 0 interpreted 68000 and Z80 instructions. The data-dependent rules add a
  branch on `Scc Dn` and on the bit instructions by number: that cost is declared,
  not measured.
- **Neo Geo, Capcom CPS-1 and Sharp X68000: the 68000 reference.** Geolith's
  Musashi is corrected on the points where the independent vectors and the
  translated steps agree and Musashi did not: the flags of a divide overflow,
  `DIVS` of `$80000000` by -1, `CHK`, `MOVE16` (a 68040 instruction, no longer
  decoded as a 68000 one) and `LINK A7`; `UNLK A7` and `NEGX` on a zero result
  now follow the vectors too. 2,873 of 2,895 vectors agree on the translated steps
  and 2,889 on Musashi. On the games compared (NAM-1975, Puzzle De Pon!, 1941,
  R-Type, Bubble Bobble) the pictures, sound and states are identical before and
  after: no route ran a case that differs. The Neo Geo also records the liveness of
  every route and refuses a game whose picture never changes.
- **Sharp X68000 (experimental).** The palette's intensity bit now lifts red,
  green and blue together, not green alone: colours move by at most 4 of 255 and,
  on twelve pictures of Bubble Bobble, 97.03 % of the pixels equal MAME's
  (93.55 % before). That compares one game's pictures with another emulator, not
  with hardware. The report states that no universal zero-fallback claim is made. A
  panel of 21 named games converts on Windows, and the owner's play
  test of the 1.6.7 executables passed on 3 November 2026; the X68000 stays
  experimental, and leaving that status remains the owner's explicit decision
  once every gate is proved.
- **Windows games, smaller and reproducible.** Windows games are compressed with
  LZMA: 9 to 24 % smaller than the same games with UPX's default method, on the builds measured. The cost is a start
  that decompresses a little longer: 48 to 282 ms on a usual start (the largest, a
  43 MB game, +0.28 s) and up to about half a second on the first launch after a
  conversion, where the antivirus scan dominates. LZMA is a size choice, not a
  Defender measure; Linux keeps its method. UPX's call filter is kept when the
  code leaves it no spare byte value (Super Mario Land 17 % smaller). The link
  carries no timestamp and SDL is built with a path map, in an install folder
  named after the build settings, so two players get the same bytes: **the first
  conversion after the update builds SDL again (about two minutes)**. Every game
  carries a standard application manifest. When UPX's output is removed by
  Windows Defender, the same command is retried once; a second failure publishes
  the game unpacked. A compressed copy that fails its replay twice while the
  build passes every route is delivered unpacked too, with the reason in the
  report. None of the build changes (reproducible link, manifest) has a shown
  effect on Defender.

**Speed.** Host time per frame of 1.6.7 against 1.6.6 on a quiet PC (one
pinned core of a Ryzen 9 3900X, best of three, the same cartridge converted by
each, the start of the process measured apart and taken out): Mr. Gimmick (PAL),
Super Mario Land and Sonic (Game Gear) 1.00, Sonic (Master System) and Puzzle De
Pon! R 1.01, Metroid 1.02, **Secret of Mana 1.04 (+0.23 ms per frame) and R-Type
(X68000) 1.05 (+0.03 ms per frame)**. These two are small regressions beyond the
noise of the method. The Super Nintendo and X68000 corrections of this release
added tests on their hot paths. They are being looked into for the next
release. Sonic (Mega Drive) is 1.01 with its start included; its start was not
measured apart, because Windows Defender quarantined the 1.6.6 copy during that
run (`Program:Win32/Contebrew.A!ml`, a false positive). LZMA makes each start
41 to 140 ms longer on these games. Details in
[RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md).

These are native-code and CPU-fidelity changes, independent evidence, evidence
about the delivered file, and a size and packaging change; none of them is a
measure of hardware fidelity, gameplay validation or physical latency, and the
interpreter fallback is still counted and shown per CPU wherever it is used.

**Your exports and quick states.** 1.6.7 moves the game, host and build stamps
of every console, so every export of 1.6.6 is rebuilt once on its next
conversion and comes out smaller; a game the shared base knows still starts from
its qualified paths with the quick check. F8/F9 quick states written by 1.6.6
are refused cleanly, with a message, on the Mega Drive, Super Nintendo, Neo Geo,
CPS-1, NES and X68000, wherever the state's key moved (nothing is lost but that
state); the Master System, Game Gear and Game Boy have no such key. Cartridge
saves (battery SRAM, EEPROM, memory cards) are kept; a save the new export cannot
use is set aside and never crashes or blocks the game. Exports older than 1.6.6
are converted in full. The details and the evidence are in
[UPGRADES_HISTORY.md](UPGRADES_HISTORY.md#exports-of-166-in-167).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it. A
converted game is compressed to save space; if an antivirus removes the
compressor's temporary file, the compression is retried once and, if it fails
again, the game is delivered unpacked: larger, and the same program (and
**Options → Common → Compress games** turns the compression off).

---

# RetroRecomp v1.6.6 — Capcom CPS-1 is supported, SA-1 Super Nintendo games and the Wisdom Tree Game Boy cartridges convert, the delivered file is replayed on more machines

- **Games that did not convert and now do.** Each was investigated, its cause
  found and fixed in the converter, and taken off the
  [KNOWN_FAILURES.md](KNOWN_FAILURES.md) list. "Converts" means the conversion
  and its checks against the reference pass, with the interpreter counts the
  report shows; it says nothing about gameplay.
  - Game Boy: the five Wisdom Tree cartridges (Spiritual Warfare, Exodus,
    Joshua & the Battle of Jericho, the King James Bible, the NIV Bible & the 20
    Lost Levels of Joshua). Their header says "ROM only", so their other banks
    were never seen; the converter now models their bank latch (see Game Boy
    below).
  - Super Nintendo: the SA-1 cartridges (map `$23`, chip type `$34` or `$35`, up
    to 4 MiB) and Street Fighter Alpha 2, whose S-DD1 chip (map `$32`, type
    `$43` or `$45`, up to 4 MiB) was refused. Only three SA-1 cartridges have
    been played (Super Mario RPG, Kirby Super Star, Super Bomberman: Panic Bomber
    W); the others are recognised, not proved. Star Ocean (6 MiB) stays refused:
    it converts, then stays on a blank screen, for a reason not yet understood.
  The other entries of that page stay open, with what was tried.
- **Capcom CPS-1 is supported.** It is no longer experimental, on the
  owner's decision of 1 November 2026, taken on the evidence of
  [QUALIFICATION.md](QUALIFICATION.md). Gate G12 (criterion 1): every set of the
  perimeter that he owns is converted and validated, 26 of 26 (the perimeter has
  129 sets). Gate G14 is partial: the owner has accepted the change of status;
  his own play trial of the 1.6.6 executable is still to do. A CPS-1
  report is `completed` when its final routes interpreted no 68000 and no Z80
  instruction, as on the SNK board. The Options note and the Knowledge pop-up say
  it is supported, in the eight languages. The Linux converter no
  longer refuses it: three sets (Final Fight, Street Fighter II' Champion
  Edition, 1941) give the same CPU, RAM, image, sound and trace hashes on
  Windows and on Debian 13 (interactive play, sound and pads on Linux were not
  witnessed). The shared base does not change: CPS-1 paths stay in their own tier
  and can still be withdrawn. Nothing here says hardware fidelity, gameplay
  coverage or latency.
- **One helper for the delivered-file evidence (gates G5 and G8).**
  `retrorecomp/delivery_evidence.py` gives every machine that uses it the same
  two records: the replay of the compressed copy that is delivered against the
  fresh reference (`native_validation.packed_reference_match` and
  `packed_candidate_sha256`), and a liveness record per route
  (`final_checks[].liveness`: pictures, picture changes, audible frames, distinct
  sound blocks, RAM states and program counters; a figure a machine cannot give
  is `null`, never 0). A conversion whose main route never changes its picture is
  refused and keeps the previous export. The Neo Geo, the CPS-1 and the X68000
  already used it; the Mega Drive, the Game Boy, the NES and the Master System
  and Game Gear join in this release. This is evidence that the picture and the
  sound change and that the delivered file is the one tested; it is not gameplay
  validation.
- **Master System and Game Gear.** Every conversion records the liveness of each
  route and refuses a game whose main route never changes its picture; with the
  default banked engine it also replays the compressed copy on both routes (the
  optional "functions" engine records liveness only). The "functions" engine
  keeps the Z80's internal WZ register, learns the targets of the calls it
  interprets and starts a repeating block instruction with the same sync as the
  other instructions: from an empty learning state the 15 games of the 1.6.4
  batch all pass the comparison with the reference CPU (12 in 1.6.5, 9 in
  1.6.4), and the last pass of each interprets 5 % of its cycles or less. A word
  read of the runtime header is now two ordered statements, in both engines.
  The default engine's generated sources are otherwise the same.
- **Game Boy.** The five Wisdom Tree cartridges run their other banks. The
  report lists the cartridge's mapper and the sound unit as devices (with no
  counter: they are not translated code). Every conversion now replays the
  compressed copy against the reference, records the liveness of each route
  (refusing a game whose `varied` route never changes its picture) and checks
  the quick states in a fresh process. Two developer tools prove the saves and
  the states of a delivered file on authored cartridges.
- **NES.** In PAL, /NMI is now sampled at tick 6, not 5, of the 16-tick CPU
  cycle, from the 2A07's documented M2 duty cycle (derived, not measured on a
  console): on authored vblank sweeps 2 of 16 alignment cases see the interrupt
  one CPU cycle later, and Asterix, Mr. Gimmick and Parodius give identical frame,
  audio and state evidence on their routes. Every conversion replays the
  compressed copy on every route against the fresh reference, records the liveness
  of each route (refusing a game whose main route never changes its picture),
  checks F8/F9 in a fresh process on the delivered file, and says in the report
  what the cartridge saves. A campaign of eight games at the thorough level
  (Castlevania III, The Legend of Zelda, Mr. Gimmick, Esper Dream 2, Gumshoe,
  Kirby's Adventure, Front Line, Commando) ran with 0 interpreted cycles on all 64
  routes, 460,800 frame pairs equal; all eight reached play on at least one route
  (first stages, not full games). Conversions take a few seconds more at the
  default level and more at the thorough one.
- **Mega Drive.** The delivered file is replayed on every route and each route
  records its liveness (a frozen `play` route is refused). 2,895 more independent
  68000 vectors from 85 instruction groups are replayed through the generator:
  2,315 agree and 580 differ in the ways [CPU_68000.md](CPU_68000.md) lists. No
  export changes for the vectors.
- **Super Nintendo.** SA-1 and S-DD1 cartridges convert (see above). The SA-1
  program is a counted interpreted device, like the Super FX GSU: its
  instructions are never in the 65816 percentage, and its battery RAM is the
  save file and part of the quick state. Three SA-1 titles replayed on two
  pseudo-random routes of 6,000 frames each interpret no 65816 or SPC700
  instruction after one learning pass, with about 35,000 to 155,000 SA-1 instructions interpreted per
  frame (host time was not measured). Three defects of the pinned engine's SA-1
  are fixed in our copy: the S-CPU reaches the coprocessor at the clock of its own
  bus cycle, its IRQ request follows its flags, and its NMI is an edge. Two
  fast-forwards that the pinned engine carries for single cartridges (a Super
  Mario RPG battle wait loop, a vblank wait of Star Ocean and Super Mario RPG)
  are off in every build: that battle loop now runs instruction by instruction,
  with the same cycle count. Hardware fidelity of the SA-1 and the S-DD1, and
  the other 12 SA-1 cartridges, are not proved.
- **Neo Geo and CPS-1: the sound CPU.** The Z80 of the converter's copy of
  Geolith is corrected (`IN r,(C)`, the flags of `LD A,I`, `LD A,R` and of the
  repeating block instructions, `OUTI`/`OUTD`, IFF1 after `RETI`, undocumented
  `ED` encodings). Against 51,328 independent vectors, 51,260 states and all
  clocks agree now (50,429 states and 51,200 clocks before). On four Neo Geo and
  CPS-1 games the pictures and the sound are identical before and after.
- **The 68000 decoding rules of the original chip.** `MOVEC`, `BKPT` and the
  non-control addressing modes of `JMP`, `JSR`, `LEA` and `PEA` (390 opcode
  words) are now the illegal instruction, and a `$6xFF` branch is one word, in
  the decoding tools of the Mega Drive, Neo Geo, CPS-1 and X68000. The generated
  code differs only where data was read as code.
- **Sharp X68000 (experimental).** The converter takes D88 floppy images and
  recognises DIM, XDF and D88 by their content; a D88 of a standard disk has the
  identity of its XDF. The report records more of what the conversion checked.
- **Conversion on Windows.** If UPX cannot compress and test a game's
  executable, the game is now published unpacked, exactly as built and
  validated (a larger file, the same program), with the reason in the conversion
  log and the report (`packing.unpacked_reason`), instead of the whole
  conversion failing, as Linux has done since 1.6.0. Windows Defender's
  machine-learning detection (`Program:Win32/Contebrew.A!ml`, a false positive)
  had removed UPX's temporary file while it packed freshly built Neo Geo and NES
  games. A missing or altered UPX is still an error; games that pack and pass are
  byte for byte what they were.
- **Compress games (option).** **Options > Common > Compress games** (on by
  default) and `--no-compress` on `convert` and `batch` publish the games
  without UPX compression: 3 to 4 times larger, the same program. It exists
  because Windows Defender sometimes mistakes a freshly built compressed game
  for a threat (a false positive). The log and the report say the game was
  published uncompressed and why; the packed replay of Neo Geo, CPS-1 and the
  X68000 then replays the unpacked file.

**Speed.** No regression: host time per frame of 1.6.6 against 1.6.5 on a quiet PC (one pinned core of a Ryzen 9
3900X, best of three, the same cartridge converted by each): Secret of Mana 0.96, Sonic (Master System) 0.98, Sonic
(Game Gear) 0.99, Super Mario Land and Puzzle De Pon! R 1.00, Metroid 1.01, Mr. Gimmick (PAL) 1.01. R-Type and Sonic
(Mega Drive) were not measured (Windows Defender quarantined the 1.6.6 copies during the run, a false positive), and
the host time of the SA-1 titles was not measured. Details in [RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md).

These are native-code and CPU-fidelity changes, evidence about the delivered
file, and evidence for the "supported" gates; none of them is a measure of
hardware fidelity, gameplay validation or physical latency.

**Your exports and quick states.** 1.6.6 moves the game stamp of every console
(the shared `core` that the Master System and Game Gear change belongs to all
nine), so every export of 1.6.5 is rebuilt once on its next conversion; a game
the shared base knows still starts from its qualified paths with the quick
check. No host stamp moves; the build stamp of every console moves with the
packing change. Quick states are refused cleanly, with a message, where the key
moved: a Neo Geo and a Super Nintendo state of 1.6.5 are refused; a CPS-1 state
of 1.6.5 still loads (nothing is lost but the state). The other sections of
[UPGRADES.md](UPGRADES.md) state no change of key. Cartridge saves (battery
SRAM, EEPROM, memory cards) are kept; a save the new export cannot use is set
aside and never crashes or blocks the game. Exports older than 1.6.5 are
converted in full. The details and the evidence are in
[UPGRADES_HISTORY.md](UPGRADES_HISTORY.md#exports-of-165-in-166).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it.
If an antivirus removes the temporary file of the executable compressor (UPX)
while a game is being converted, that game is delivered unpacked: larger, and the
same program.

---

# RetroRecomp v1.6.5 — More games convert, stricter CPS-1 and X68000 checks, speed-ups with identical outputs

- **Games that did not convert and now do.** Each was investigated, its cause
  found and fixed in the converter, and taken off the new
  [KNOWN_FAILURES.md](KNOWN_FAILURES.md) list. "Converts" means the conversion
  and its checks against the reference pass, with the interpreter counts the
  report shows; it says nothing about gameplay.
  - NES: Dragon Warrior IV. The conversion itself already passed; the time
    allowed to the executable packer (a fixed 120 seconds) ran out on its large
    executable while other conversions shared the CPUs. The limit now grows with
    the file (10 seconds per MB, never below 300), on Windows and on Linux.
  - Super Nintendo: Duel: Test Drive II and the Popeye translation (a LoROM
    header with map mode `$32` and no chip is an ordinary LoROM); the seven
    DSP-1 HiROM cartridges (map mode `$31`, chip type `$03`: Lock On, Super Air
    Diver 2, Suzuka 8 Hours and others, now recognised like Super Mario Kart's
    board; Lock On was converted as proof); and Mario no Super Picross, because
    `.fig` copier dumps (Pro Fighter, 512-byte header) are now read.
    Interleaved images are refused with their own message.
  - Mega Drive: Boxing Legends of the Ring and Dragon's Revenge, which execute
    the 68000 `RESET` instruction early, and Barkley Shut Up and Jam!, which
    tests the sound CPU's bus grant once (see Mega Drive below).
  - Neo Geo: Last Hope, whose 64 KiB fixed-graphics ROM is now repeated to
    128 KiB when the cartridge is assembled, as the chip does.
  - Sharp X68000: Tetris v5 and TF4G v0.3A09 (the reference crashed on a first
    start when the game reprogrammed the CRTC during a machine line), and
    Pensan CD (it was refused for having no sound on its routes).
  - Game Boy: Paperboy 2 converts alone in 152 seconds with zero interpreter
    cycles (replayed on this release; the October campaign had hit a probe
    time limit); The Ren & Stimpy Show: Veediots!, which turns the screen off
    and waits (see Game Boy below).
  The other entries of that page stay open, with what was tried.
- **Master System and Game Gear.** The optional "functions" engine gets three
  repairs: a repeating block instruction (`LDIR`, `OTIR` and the others) leaves
  the Z80 repeat-cycle flags between iterations; a `RET` that pops an address
  the routine pushed itself continues there; a jump across a 16 KiB slot goes
  through the bank-checking dispatch. 12 of the 15 games tried pass its
  reference check from an empty learning state (9 in 1.6.4); three still fail
  (Alex Kidd: The Lost Stars, Sonic Spinball, Aladdin). The default engine
  generates the same sources as before. The **Game Gear** gains **F5**, the
  sprite flicker reduction the Master System has had since 0.25.0 (off by
  default, presentation only); until now F5 answered "Config unavailable" there.
- **Mega Drive.** The 68000 `RESET` instruction is executed (program counter
  and its 132 clocks, nothing else; the pulse on the cartridge port is not
  modelled) instead of halting the conversion. Shifts and rotates with the count
  in a register are charged the manual's time (`6 + 2n` clocks for a byte or a
  word, `8 + 2n` for a long) instead of the estimate for a count of four, so a
  game that uses them sees its interrupts fall at different instants. On
  Windows the engine is now built with ThinLTO and a clang profile, as the Super
  Nintendo has been since 1.6.4: outputs identical, 43 % less host time per frame on Sonic. The sound
  CPU's bus grant (BUSACK) is now dated at the end of the Z80's current machine
  cycle instead of up to one slice later, and the latest cycle ends travel with a
  quick state; a 13-game A/B shows every change as a grant seen earlier, bounded by
  that cycle end. It stays a model of the arbiter, not a hardware measurement.
- **Super Nintendo.** The cartridge is checked once when it is bound and code in
  work RAM is found through a direct table: outputs identical on four games, 3 %
  less host time per frame on Secret of Mana. The conversion log says when a run goes past the 16,384-variant
  limit of RAM code observations. A survey of 36 exports found no unexplained
  65816 or SPC700 fallback (RAM code is counted by design).
- **NES.** Three speed-ups with identical generated sources and evidence on the
  games compared (18 % less host time per frame on Metroid, 8 % on Mr. Gimmick in PAL): the MMC1 bank tables are rebuilt on a change
  of PPU address line A12 only when it can matter; the cartridge's mapper number
  is a compile-time constant on every toolchain (it was on Linux GNU C only); the
  deferred PPU clock also runs in PAL. At the end of a run the converter now
  completes the RAM routines it saw by following them through the RAM image, so a
  path the run did not take is already a guarded entry (the guard still checks the
  opcode live; an entry that is not translated stays a counted fallback). The
  quick state is written field by field (`RRNESST2`).
- **Game Boy.** The one-by-one executor of writable-memory code now runs the `CB`
  prefix (rotates, shifts, `BIT`, `RES`, `SET`): on Wario Land II the interpreter
  instructions fall to zero in the probes recorded. Those instructions are **not**
  native code and stay counted as one-by-one instructions (the window line now
  reads "RAM and high-memory instructions executed one by one", in the eight
  languages). The ordinary case of the per-tick clock function now runs inline in
  the runtime: outputs identical on Tetris, Super Mario Land and Wario Land II
  (reports, counters and final state files), 15 % less host time per frame on Super Mario Land. While the LCD is
  off, a frame now ends after 70,224 cycles: a host frame only (the emulated LY,
  STAT, interrupts, timers and sound are untouched); frame counts and the frames
  of scripted routes move a little at boot, nothing becomes interpreted.
- **Neo Geo.** Every cartridge replays one more route, an attract mode of at
  least 7,200 frames that reaches the BIOS restart. Six exports measured on a long
  route ran 2,319 instructions of that routine in the counted interpreter; the
  conversion now observes and translates them. One set, Twinkle Star Sprites,
  still runs about 0.4 % of a long route in the interpreter (cause not fixed). On
  Windows the native game is built with ThinLTO and a clang profile (identical
  outputs on three games; a conversion takes about a minute longer), and the
  probes of a conversion run side by side. The AES help line lists only Start.
- **Capcom CPS-1 (experimental).** More evidence, no change of status. The panel
  of 26 sets was converted again on this tree: 0 interpreted 68000 and Z80
  instructions on both routes, every check passed. The report records, per route,
  the number of different pictures and audible frames, and a conversion refuses a
  route whose picture never changes. The Z80 `IM 0` supplied opcode is counted as
  interpreted, as already done on the SNK board. Independent vectors are replayed through the
  CPS-1 generator (3,787 68000 vectors, native steps agree; 51,328 Z80 vectors,
  native and interpreted identical, 98.2 % of the state agreeing with the oracle;
  the differences of the Z80 core are named). Against MAME, 24 of 26 sets are
  comparable and 23 give an identical picture on the credited play route (MAME is
  not hardware). Gates G3, G8 and G9 of [QUALIFICATION.md](QUALIFICATION.md) move
  to `Y`; the play routes were inspected by the specialist agent, not by the
  owner.
- **Sharp X68000 (experimental).** Every conversion now replays the compressed
  player that is delivered against the reference (as the arcade boards already do), and
  the report records the liveness of each route. A disk that cannot be the
  game's, or a changed host copy, is set aside (`<name>.unusable-N`, never
  deleted) and rewritten, so the game always starts; a game's written disk is
  kept across restarts and across a second conversion (shown on Cybermission). A
  silent main route is accepted and reported (`sound_heard: false`) instead of
  refused, and the sound is looked for on every route the conversion replays.
  Two fixes of the machine base (a DMA start on a busy channel restarts it; a
  moved sprite marks the lines it covers) and two redraw speed-ups (exact redraw
  marks for the background and the sprites; the text line copied in runs) with
  identical frame, audio and state outputs on R-Type and Puyo Puyo, gain not
  measured. Gates G3, G5, G7, G8 and G9 of its column move; it stays
  experimental, and the games reached on authored routes (Lemmings' first level,
  Super Hang-On's first stage) are evidence for those gates, not gameplay
  validation.
- **Conversion on Windows.** A game converted alone compiles with up to eight
  jobs (its share of the CPUs) instead of four; a batch keeps its per-game budget
  and Linux keeps two. Compiler parallelism only, outputs unchanged.
- **Packing record.** `packing.compared_on` in the report says when a packed
  copy was replayed against the reference (Neo Geo, CPS-1, X68000) instead of
  always "unpacked build executable".
- **A/B conversion tool.** `tools/ab_conversion.py`, which compares two trees on a
  real game, now gives each tree its own `.deps`, so the two never share a
  patched translator source or a build cache.
- **Documentation.** [KNOWN_FAILURES.md](KNOWN_FAILURES.md) lists the games that
  do not convert, are set aside or are refused by design, with what was tried.
  The documents are reorganised along two axes, processors and machines: five
  menus in [INDEX.md](INDEX.md), one page per processor family, one page per
  machine on a common template with its dated journal in a `*_LOG` companion. The
  README is shorter.

**Measured speed.** Host time per frame, 1.6.4 against 1.6.5, on a quiet PC (one pinned core of a Ryzen 9 3900X,
best of three, the same cartridge converted by each): Mega Drive Sonic 0.57, NES Metroid 0.82 and Mr. Gimmick 0.92,
Game Boy Super Mario Land 0.85, Super Nintendo Secret of Mana 0.97, X68000 R-Type unchanged, Neo Geo Puzzle De Pon! R
0.83, Master System and Game Gear Sonic unchanged. Details in [RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md).

These are native-code and CPU-fidelity changes, speed changes with identical
outputs, and evidence for the "supported" gates; none of them is a measure of
hardware fidelity, gameplay validation or physical latency.

**Your exports and quick states.** 1.6.5 moves the game stamp of every console,
so every export of 1.6.4, on Windows and on Linux, is converted in full once; a
game the shared base knows still starts from its qualified paths with the quick
check. F8/F9 quick states written by an earlier release are no longer kept compatible:
from 1.6.5 no compatibility key is carried, so a quick state of 1.6.4 is refused
cleanly, with a message, wherever the state's key moved (nothing is lost but that
state). Cartridge saves (battery SRAM, EEPROM, memory cards)
are kept; a save the new export cannot use is set aside and never crashes or
blocks the game. Exports older than 1.6.4 are converted in full. The details and
the evidence are in [UPGRADES.md](UPGRADES.md).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it.

---

# RetroRecomp v1.6.4 — Less interpreter on four games, a new machine no longer touches the others, SDL 2.32.10

- **Less interpreter use, and every bit of it counted.**
  - Street Fighter II' Champion Edition (CPS-1): a routine the game copies
    into graphics memory used to run in the interpreter (75,546 68000
    instructions on the play route). It is now observed on the first pass and
    translated on the second, guarded against its live words: 0 interpreted
    instructions on both processors, traces equal to the reference.
  - Donkey Kong Land (Game Boy): small routines the game copies into RAM
    opened an interpreter session that went on interpreting the cartridge code
    behind them. Those RAM instructions now run one at a time and the
    cartridge code goes back to native code: the interpreter is no longer
    used on the tested routes. The one-by-one RAM instructions are **not**
    native code and are counted as such, as is the small RAM executor of the
    Game Boy recompiler, which was never counted before: some Game Boy games
    that read "native code only" will now show a small count of RAM
    instructions run one by one.
  - Alex Kidd in Miracle World and Factory Panic (Master System, Game Gear):
    the optional "functions" engine converts them now (interrupts accepted at
    the same instruction boundary as the reference CPU, HALT and stack
    unwinding fixed); 9 of 15 games tried pass its reference check, none did
    before. The default engine generates the same code as before.
  These are native-code and CPU-fidelity changes; they say nothing new about
  hardware fidelity, gameplay validation or latency.
- **Deterministic quick states on NES and CPS-1.** Every byte of an F8 state
  is now defined (some padding bytes were zero only by chance). A state saved
  twice from the same moment is byte for byte the same.
- **CPS-1 games reconvert again.** A CPS-1 conversion that looked for box art
  online, with no saved image yet, stopped with an internal error, so older
  CPS-1 exports could not be reconverted. It now goes on without a cover.
- **No more coloured band on the edges of some Neo Geo games.** A few games
  leave the coloured edge mask of the BIOS on screen, meant to sit in the
  arcade monitor's overscan (2020 Super Baseball, Joy Joy Kid, Puzzle
  Bobble 2, Ghostlop). It is now shown black, as most games already do. The
  picture stays 320 columns wide and no game is cropped; only the display
  changes, the checks against the reference are the same. The rule reads the
  video chip, not a list of games, and was judged on a sample of 118 games.
- **Long folders on Windows.** A Sharp X68000 game placed in a folder deeper
  than 260 characters now prepares its data instead of failing.
- **SDL 2.32.10.** The window, sound and controller library linked into every
  game moves from 2.32.8 to 2.32.10 (Switch Pro stick calibration, PipeWire
  device formats on Linux, platform fixes). Not measured on physical devices.
- **Under the hood: adding a machine no longer touches the others.** The
  stamp lists, host adapters and path shapes are read from each machine's
  profile. A trial tenth machine (Atari ST) now needs 26 files instead of 41,
  no test edit, and moves no stamp of the nine existing consoles.

**Your exports and quick states.** 1.6.4 moves the game stamp of every
console, so every export of 1.6.3, on Windows and on Linux, is converted in
full once; a game the shared base knows still starts from its qualified paths
with the quick check (the base is keyed by the recompiler revisions, which did
not move). F8/F9 quick states of 1.6.3 load as before on the Mega Drive and
Super Nintendo, and on the Neo Geo on Windows (its 1.6.3 key is listed);
Master System, Game Gear and Game Boy states load as before; NES and CPS-1
states of 1.6.3, and Neo Geo states written by a Linux 1.6.3 export, are
refused cleanly; no compatibility is promised for Sharp X68000 states. Exports
older than 1.6.3 are converted in full.
The details and the evidence are in [UPGRADES.md](UPGRADES.md).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it.

---

# RetroRecomp v1.6.3 — Every console on the common host kit, fast-forward and sound controls everywhere, three CPU fixes

- **Every console on the common host kit.** The Sharp X68000, the Master
  System, the Game Gear and the Game Boy now open their window, menus, options,
  sound output and gamepad pages from the same host kit as the other consoles,
  each with one small adapter. The same rules apply everywhere: the Gamepad row
  per player (Automatic, a chosen controller, or None), "Press a control" taking
  the selected player's pad only, the Quit and Restart pad combinations captured
  the same way, and the short "Autofire ON/OFF" notice. What the games run is
  unchanged: A/B comparisons on Columns, Bank Panic, Kirby's Block Ball and
  Super Mario Land gave identical results except the decided differences.
- **Fast-forward and sound controls on every console.** What only the Game Boy
  had is now offered by every export: hold **Tab** (or the right trigger) to
  play at 250%, press **`** (or the left trigger) to toggle the maximum speed
  (500%), press **M** to mute. F2 gains **Volume** (0 to 200%), **Sound** and
  **Output device** rows. An unplugged output device is replaced by the default
  one. A key you bound to a game control keeps that control. Only the pacing
  changes, never the game: quick states and autofire count game frames. On the
  Mega Drive, the F2 **Audio filter** row now really filters (it was offered
  but did nothing).
- **Three CPU fixes, written from the processor manuals.** A review of the
  projects RetroRecomp builds on found three defects, now repaired as our own
  patches on the same pinned revisions, so the shared base of paths stays
  valid:
  - 68000 (Mega Drive, Neo Geo, CPS-1, Sharp X68000): ROXL and ROXR with a
    register count of zero now load the carry from X, and ASL.L by 31 no longer
    sets the overflow flag wrongly; checked against Musashi and against 834
    independent test vectors.
  - 65816 (Super Nintendo): BRK takes 8 cycles in native mode, and COP follows
    the processor mode (stack, cycles, vector).
  - Z80 (Master System, Game Gear, "functions" engine only): a call into a
    banked area always checks which bank is mapped. The default engine was not
    affected and generates the same code.
  These are CPU fidelity fixes; they say nothing new about hardware fidelity,
  gameplay validation or latency.
- **Sharp X68000 quick states are deterministic.** A state written twice from
  the same moment is now byte for byte the same (a sound chip's memory was
  left uninitialised).
- **Under the hood.** The tables of every machine (paths, routes, reports,
  options, command-line flags, catalogues) are derived from one profile per
  machine, and the converters share their common steps instead of keeping
  copies, with identical results on real conversions. The upstream projects
  are tracked in a new document, [UPSTREAMS.md](UPSTREAMS.md), with a tool that
  shows how far each pinned revision is behind.

**Your exports and quick states.** 1.6.3 moves the game stamp of every console.
Master System, Game Gear, Game Boy and NES exports of 1.6.2, on Windows and on
Linux, are upgraded: rebuilt from their learned paths and rechecked on the
quick routes, without a new discovery; an upgrade is not a replay of the long
routes. Mega Drive, Super Nintendo, Neo Geo and CPS-1 exports are converted in
full once, because the CPU fixes change what a game does there; a game the
shared base knows still starts from its qualified paths with the quick check.
Sharp X68000 exports are converted in full once, as always. F8/F9 quick states
written by a 1.6.2 Mega Drive, Super Nintendo, Neo Geo or CPS-1 export on
Windows are accepted by the 1.6.3 export (their keys are listed); Master
System, Game Gear and Game Boy states load as before; Sharp X68000 states of
1.6.2 and states written by a Linux 1.6.2 export are refused cleanly. Exports
older than 1.6.2 are converted in full. The details and the evidence are in
[UPGRADES.md](UPGRADES.md).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it.

---

# RetroRecomp v1.6.2 — A gamepad choice per player, the NES on the common host kit, UPX 5.3.0

- **A gamepad choice per player (Mega Drive, Super Nintendo, Neo Geo, CPS-1
  and NES).** On each player's gamepad page in F2, a new **Gamepad** row
  cycles Automatic, each connected controller, and None. Automatic is the
  default and behaves as before: pads go to the players in plug order, so an
  export you never touch plays as it did. A chosen controller is pinned to its
  player by model; None leaves the player on the keyboard, so a lone pad can
  drive player 2 while player 1 plays on the keyboard. A pinned controller that
  is unplugged leaves its player without a pad until it is plugged in again,
  and the F2 binding says "No gamepad for player N".
- **F2 capture and autofire, the same everywhere.** "Press a control" accepts
  the selected player's gamepad only; the NES used to take any connected pad.
  F6 shows one short notice, "Autofire ON" or "Autofire OFF", in the eight
  interface languages on every one of these consoles; the NES was silent.
- **The NES on the common host kit.** The NES window, menus, options, sound
  output and Zapper page now come from the host kit that the 16-bit consoles
  already share, with one adapter for the machine. What the game itself runs
  is unchanged; an A/B comparison on Donkey Kong gave identical results before
  and after the move.
- **The command line takes the shared base too.** `batch` now applies the
  shared base like the window does, so a game the base already knows takes the
  quick check instead of a full discovery. `--shared-base` and `--no-shared-base`
  override the saved option. Art Alive (Mega Drive), known to the base, took
  33 seconds from the command line.
- **Where a conversion spends its time.** Every conversion report now carries
  its `timings`, the time of each phase, and the batch log prints one `times:`
  line per game. The measurements change nothing a conversion does or checks.
- **UPX 5.3.0.** The bundled packer is the unmodified official 5.3.0 build,
  checked by SHA-256, with its source archive in the repository. It contains
  the fix of upx/upx issue 18937, the "compressed data violation" that made a
  large Linux game such as Neo Geo Metal Slug 3 publish unpacked. Converted on
  Debian 13 with this release, Metal Slug 3 is now published packed (45 MB
  instead of 78 MB), passes UPX's own test and replays the reference routes
  packed. If UPX still rejects a game, it is published unpacked, as built and
  validated, and the log says so.
- **Under the hood.** The window's code is split by responsibility into twelve
  modules, with no change of behaviour.

**Your exports and quick states.** 1.6.2 moves every console's build stamp (the
packer changed). Master System, Game Gear, Game Boy, NES, Mega Drive, Super
Nintendo, Neo Geo and CPS-1 exports of 1.6.1, on Windows and on Linux, are
upgraded: rebuilt from their learned paths, packed by UPX 5.3.0 and rechecked on
the quick routes, without a new discovery; an upgrade is not a replay of the
long routes. Sharp X68000 exports are converted in full once. F8/F9 quick
states written by a 1.6.1 Mega Drive, Super Nintendo, Neo Geo or CPS-1 export
on Windows are accepted by the 1.6.2 export (their keys are listed); states of
1.6.0 and states written by a Linux 1.6.1 export are refused cleanly. Exports older than 1.6.1 are converted in full. The details and the
evidence are in [UPGRADES.md](UPGRADES.md).

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it.

---

# RetroRecomp v1.6.1 — Super Street Fighter II converts again, one shared base, the previous release only

- **Super Street Fighter II (Mega Drive) converts again.** Its conversion was
  refused for many releases: a few sound writes came 18 cycles late from frame
  1,927 of the demo. The deferred sound CPU answered a bus request one step too
  late when the request ended a grouped catch-up; it now answers at once, still
  deferred, so no speed is lost. The game passes the native/reference comparison
  over 3,600 frames with 0 interpreted 68000 and Z80 opcodes; Sonic the
  Hedgehog and Gunstar Heroes give exactly the same final checks as before, and
  a ROM-free sweep of 32,768 cases guards the fix.
- **One shared base.** The base of paths travels in one line, CPU-keyed
  (format 3). Converters from 1.6.0 keep receiving it; a player far behind
  catches up from the newest complete base without reinstalling.
- **The previous release only.** Exports, F8/F9 quick states and bases of
  1.6.0 carry into 1.6.1: exports are rebuilt from their learned paths and
  rechecked, Mega Drive, Neo Geo and CPS-1 states load (Windows), and the
  Super Nintendo state key did not change. Support for releases before 1.6.0
  is removed: their exports are converted in full, their states are refused,
  and converters before 1.6.0 are asked to update instead of receiving the
  base or sending discoveries.
- **Linux: an unpacked game is said in the window.** When UPX cannot compress
  a large Linux game (upx/upx issue 18937), the conversion log now says so, and
  the Neo Geo validation file names the unpacked file that was validated.

**Windows security warning.** RetroRecomp is not signed with a paid
code-signing certificate yet. On first launch Windows may show "Windows
protected your PC": it means *unknown publisher*, not *virus found*; choose
**More info → Run anyway**. The source is public and `SHA256SUMS.txt` lists
every file of the release. Converted games are built on your PC and cannot be
signed: with Smart App Control on (Windows 11), Windows may block them. An
antivirus alert on RetroRecomp files is a false positive: please report it.

---

# RetroRecomp v1.6.0 — One standard for every console: paths per processor, one report, one host for 16-bit games, CPS-1 in the shared base

- **Paths per processor, in a second line of the shared base.** The native
  paths a conversion learns are now kept per processor (schema 3), so a
  console with a sound CPU or two main CPUs records each one apart. The shared
  base of retro-recomp.com travels in two lines: line 2, read by earlier
  converters, and line 3, the CPU-keyed one. 1.6.0 reads both and falls back to
  line 2 when the service does not publish line 3.
- **Capcom CPS-1 joins the shared base.** Its learned paths are numbers about
  the game (addresses and positions, never ROM bytes), checked against fresh
  reference runs, and travel in line 3 only. CPS-1 stays experimental.
- **One report for every console.** Every conversion writes the same report
  format (version 2) beside its console's own details: native code, CPU
  fidelity, hardware fidelity, gameplay validation and physical latency stay
  separate, and the interpreter fallback is counted per processor and per
  device.
- **One host for the 16-bit games.** Mega Drive, Super Nintendo, Neo Geo and
  CPS-1 exports share one host kit for their window, menus, options and quick
  states, with one adapter per machine. What the game itself runs is unchanged.
- **Linux: the F2 options page is readable again.** Built with GCC, the options
  page of exported games showed garbled text: its rows pointed into memory that
  was already gone. Windows builds were not affected.
- **Linux: large games no longer fail at compression.** UPX 5.2.1 rejects some
  valid compressions of large Linux games when it tests them (upx/upx issue
  18937). Neo Geo Metal Slug 3 never converted on Linux because of it, 1.5.6
  included. Such a game is now published uncompressed, exactly as built and
  validated, and the report says why. Windows is unchanged.
- **Sharp X68000 (experimental): one key per game.** The library, the
  observations and the runtime feedback of an X68000 game are now filed under
  its disk set, with the machine below it; the files of earlier releases are
  copied to the new place, never erased. What the converter remembers of the
  IPL no longer stores IPL words: only where IPL code starts, reread from your
  own IPL.
- **Interrupted batches resume with X68000 and CPS-1 games too**, and the
  X68000 result line counts interpreted 68000 opcodes like the other consoles.
- **Super Nintendo:** Stunt Race FX has a two-player Battle Trax route, learned
  with 0 interpreted 65816 and SPC700 opcodes.

**Your exports and quick states.** 1.6.0 moves every console's build stamp once.
Master System, Game Gear, Game Boy, NES, Mega Drive and CPS-1 exports of 1.5.6
are upgraded: rebuilt from their learned paths and rechecked, without a new
discovery. Super Nintendo, Neo Geo and X68000 exports are converted in full
once. F8/F9 quick states written by a 1.5.6 Mega Drive, Neo Geo or CPS-1 export
on Windows load in the 1.6.0 export; Super Nintendo states and states written
by a Linux 1.5.6 export are refused cleanly.

---

# RetroRecomp v1.5.6 — Extended and Thorough conversions counted on Mega Drive, Super Nintendo and NES

- **Your deeper conversions count again.** Mega Drive, Super Nintendo and NES
  reports keep their scan level in a place 1.5.2 to 1.5.5 did not read: their
  games converted at the Extended or Thorough level showed one star in
  **Compiled games** and were declared as Standard to retro-recomp.com, so the
  depth coins (20 for Extended, 40 more for Thorough) were not paid. The level
  is now read where these reports keep it; the collection reads those games'
  reports once more and shows their stars.
- **The coins that were missed are sent back.** Signed in, the next send of
  your discoveries declares once more the Mega Drive, Super Nintendo and NES
  games you completed deeper; the site keeps each game's deepest level and pays
  only what was missing. An export upgraded without rediscovery may still show
  Standard until its next conversion. Games converted by 1.5.4 or 1.5.5 stay
  current: nothing that generates a game changed.

---

# RetroRecomp v1.5.5 — Neo Geo converts again, conversions per console, one ROM folder for missing ROMs

- **Neo Geo converts again from the window.** In 1.5.4 every Neo Geo conversion
  started from the queue or from Compiled games stopped at once with
  `_convert() got an unexpected keyword argument 'discoveries_waiting'`: a
  setting of the interface (discoveries waiting to be sent) was passed to the
  converter, and the Neo Geo converter refuses unknown settings. Interface
  settings are now dropped before every conversion, from one list a test checks.
  Games converted by 1.5.4 stay current: nothing that generates a game changed.
- **Games converted at once, per console.** Each console's tab in Options has
  its own number of concurrent conversions beside its scan level, passes and
  frames; empty follows the shared value, which stays the default and the
  overall limit. A mixed queue still runs as one batch, with one Stop, one
  summary and one end notice.
- **One ROM folder instead of one ROM at a time.** When Reconvert cannot find a
  game's original ROM, Retro-Recomp asks once for the folder holding that
  console's ROMs and searches it (subfolders and ZIPs included, exact ROM
  identity) for every missing ROM of that console in the selection. The folder
  is kept in Options. For ROMs still missing it asks once more: another folder,
  skip those games, or stop.
- **Counting your discoveries: shown, and only once.** While Retro-Recomp
  counts what your games add before a send or an export, the gold spinner at
  the bottom left turns and says how far it is (the ROMs it looks for, then the
  games counted). Each game's count was kept only for one converter version, so
  the first send after an update recounted every game (a minute or two for a
  large collection); it now stays valid until the engines change. Updating to
  1.5.5 recounts once. **Options › Common › Disk space** can empty that cache
  if a count ever looks wrong: nothing is lost.

---

# RetroRecomp v1.5.4 — Super FX games, one base of paths beside the converter, rewards for every conversion

- **Super FX cartridges convert.** Star Fox, Star Fox 2, Stunt Race FX,
  Vortex, Yoshi's Island, Doom, Dirt Trax FX and Dirt Racer are qualified at
  the Extended level: native 65816 and SPC700 code on the final routes, the
  GSU chip itself running as a counted interpreted device, shown on its own
  line like the CX4. Their paths are qualified in the base shipped beside the
  converter, so these nine cartridges are rebuilt from them with the quick
  check. Known limits: battery saves are proven in play for Star Fox 2 only, Doom's frame pacing differs from MAME's, and Stunt Race FX's
  two-player mode still meets some interpreted code. Nothing was checked on a
  real console.
- **One base of paths, beside the converter.** Retro-Recomp.exe no longer
  contains any path. The base sits beside it as `Retro-Recomp-base.zip`, laid
  down by the installer and the built-in update, and is kept current by small
  differences downloaded before a conversion (at most once a day) or on demand
  (**Knowledge › Sync with the shared base**, which also sends your
  discoveries once signed in). It works without an account; sending your
  discoveries still needs one. Without a base and without a
  connection, the converter discovers everything itself, as before, and says so.
- **Qualified and pending paths.** A path is qualified once a successful
  conversion by another player received it, reached it and matched the
  reference; the qualification holds for one engine revision. The maintainer's
  campaigns are qualified from the start. Pending paths still guide
  conversions, and every conversion checks them. A game whose paths are
  qualified is rebuilt with the quick check, as before. Players' discoveries
  reach other players within a day, without waiting for a release.
- **Neo Geo joins the shared base.** Discoveries made with a given cartridge
  and BIOS travel to players with the same pair. They guide the conversion,
  which is still checked against the reference and converts again without them
  if they make it fail. Neo Geo games also show in **Compiled games** and
  **Games to explore**.
- **Update check at startup.** An option in **Options › Common**, on by
  default, looks at most every 6 hours for a new version or a new base,
  without downloading anything, and puts a dot on the update button. A click
  offers what changed: the software, the base, or both.
- **Faster and fixed Super Nintendo games.** Frames take 44 to 58 % less
  time to compute. The controller strobe is delivered to the ports (Star Fox 2
  prototype, Madden NFL 95, Bill Walsh College Football). SNES conversions take
  3 to 35 % longer (profile-guided build).
- **SNES exports are converted again.** The SNES engine changes what games do
  (controller strobe, Super FX bus), so SNES games converted by 1.4.1, 1.5.1 or
  1.5.2 are converted again in full (a game whose paths are qualified in the
  base starts from them with the quick check). Games converted by 1.5.2 on the Master
  System, Game Gear, Game Boy, NES, Mega Drive, Neo Geo and CPS-1 are only
  rebuilt with the current tools and rechecked; X68000 exports are converted
  again once. F8/F9 quick states saved by 1.5.2 Mega Drive and Super Nintendo
  games are refused; those of the other consoles keep loading.
- **CPS-1 and X68000 convert again at the Standard level.** In 1.5.2 the
  check that looks a game up in the bundled knowledge, run before every
  Standard conversion, stopped every CPS-1 and X68000 game before it started
  (`KeyError`). These two machines have no shared knowledge yet: the check
  now simply finds nothing.
- **Safer shared paths.** A path offered by other players still guides your
  conversion, but your library keeps it, and your uploads send it, only once
  your own conversion has reached it. A Game Boy path that pointed into
  padding could become an empty native block that froze the game: such a
  block now runs `RST 38` on `0xFF` or goes through the interpreter. A Mega
  Drive path listed twice no longer makes the build fail, and one bad shared
  row is set aside alone. With the plain (not Extended) Master System and Game
  Gear backend, a divergence from the reference now fails the conversion
  instead of passing unnoticed.
- **Rewards for converting.** The first conversion of a game the shared base
  already knows earns 10 RR coins (once per game, when your upload is
  checked); finishing it at the Extended level earns 20 more, Thorough 40 more,
  and the first player to finish a game at Thorough earns 60. Beyond 50 games a
  day, rewards arrive on the following days. Free titles mark collections
  (Collector at 10 games, Archivist 50, Curator 100, Living Museum 500) and
  depth (Caver at 10 Thorough games, Abyssal 50, Deep Cartographer 200).
  **Compiled games** shows one to three stars per game, **Go further** in its
  right-click menu, and a **Games to explore** filter.
- **Rewards for reports.** A problem report the maintainer marks useful earns
  150 RR coins, one that leads to a fix 400, and the first fixed report the
  free title Bug Hunter.
- **A pseudonym from the start.** Signing in from the converter (or the site)
  asks for a pseudonym, with an editable suggestion; accounts without one get
  a generated name until they choose.
- **Your corner follows the site.** What you buy or equip on retro-recomp.com
  shows in the converter within minutes (when its window comes back to the
  front), with your console badge (the n°1 player of a console wears its badge
  by default). **Manage my items** opens your account page.
- **Discoveries leave every 15 minutes**, also between short batches; a send
  still waiting leaves when the window closes or at the next start.
- **A tidier leaderboard and credits.** The podium shows the three gems in
  fixed columns; the credits window is smaller and gains a **Made by
  Retro-Recomp** part. A duplicate ROM now names the file that was converted.
- **The players' discoveries are in the base.** The base shipped with 1.5.4
  holds 275 more games sent by players, each rechecked here first (native
  code compared with the reference CPU on the quick routes): 236 Super
  Nintendo, 20 NES, 16 Mega Drive and 3 Game Boy games, 19.8 million paths.
  The fallback interpreter ran no sound-CPU opcode in any of them, and no
  main-CPU opcode except about a thousand in Exertainment Mountain Bike Rally,
  Al Unser Jr.'s Road to the Top and Bebe's Kids. Games whose exact ROM could
  not be checked yet wait for a later release; their players keep their
  points.
- **On retro-recomp.com:** the site in the converter's eight languages, a
  leaderboard computed in the background every 15 minutes (pages never wait),
  player cards, and the rewards above. The shop page shows its items as
  compact cards coloured by price, and a fitting room tries them on your own
  portrait before you buy (a preview: nothing is bought or equipped).

---

# RetroRecomp v1.5.2 — Mega Drive and Super Nintendo fixed on Windows, a shop for your coins, problem reports

- **Mega Drive and Super Nintendo convert again on Windows.** In 1.5.1 the
  Windows converter stopped every Mega Drive and Super Nintendo game before
  its first check (`name 'subprocess' is not defined`). Linux was not
  affected. Games that failed this way are converted normally by 1.5.2.
- **Your 1.5.1 exports are kept.** Games converted by 1.5.1 (Master System,
  Game Gear, Game Boy, NES, Neo Geo, CPS-1) are rebuilt with the current
  tools and rechecked on the quick routes instead of being converted again;
  1.4.1 exports stay upgradable too.
- **The players' discoveries are in the converter.** The bundled knowledge
  now holds the paths players sent to the shared base: 33 games, each
  rechecked here first (native code compared with the reference CPU on the
  quick routes; the fallback interpreter ran 576 main-CPU opcodes in
  *Ball Bullet Gun*, none in the 32 others). 27 Super Nintendo games
  (BASS Masters Classic to Bazooka Blitzkrieg), 3-D WorldRunner and The
  Addams Family on the NES are new to it; Battletoads, Menacer, Shining
  Force and Super Mario Land gain paths. The players keep their points,
  coins and the record of what they found.
- **The RR coin shop.** Coins now buy more than titles: a name style (gold,
  gradient, sparkle), console badges, a trophy pin, a header theme for the
  converter (neon, night, gold) and portrait frames (gold, platinum,
  diamond). Buy and equip them on your account page at retro-recomp.com;
  the converter shows what you equipped: the frame around your portrait,
  your name style and pin in the header, badges and pins on its leaderboard.
  **Options › Common › Account › Shop on the site** opens the shop.
- **Fairer points.** Per game, points now grow like a square root of the
  paths' value (5 × √): the first paths of a game count most, every further
  path still adds, and a console whose conversions yield thousands of finer
  paths no longer outweighs the others. A game the shared knowledge already
  had counts ×2 (was ×3). The leaderboard is recomputed with the new rule.
- **No rediscovery of a known game.** At the Standard level, a game the
  bundled knowledge already holds is rebuilt from its paths with the quick
  check (a failed check discovers it in full); Extended and Thorough still
  search further. During a long batch, new discoveries are also sent every
  15 minutes, with a small turning circle in the status line while they
  travel.
- **Report a problem.** Right-click a game that failed (in the queue or in
  Compiled games) and choose **Report this problem**, or use **Report a
  problem** in the help window to write freely. The error and the end of the
  game's log are attached; your folders, user name and e-mail addresses are
  masked first, and you see everything before it is sent.
- **Stop, your way.** The Stop button (now a plain square) asks: stop now
  (the running conversions are interrupted, earlier exports kept) or wait for
  the running games (no new game starts).
- **Lighter screens.** A new start-up picture: the logo alone with its
  outline, gold segments for each step and the version. The credits page has
  a thinner header (logo left, credits right, a small sound icon) and a
  one-line footer; the help window takes the credits' darker look. Big
  numbers read 110.9K and 1.2M on the leaderboard and in the header.
  Clicking your portrait opens your account page. Signing out stays in the
  header and Options (no longer in the Knowledge menu).
- **Uninstall cleans up if you want.** The Windows uninstaller and the
  Linux `.run` uninstaller offer to remove the build tools and compiler
  caches as well (games, settings and discoveries are always kept).
  **Options › Common › Disk space** can remove them too (the way for `.deb`
  users before removing the package); the next conversion reinstalls what
  it needs.
- **On retro-recomp.com:** the shop, an animated background of 0s and 1s, a
  news page with a summary column, and lighter images.

---

# RetroRecomp v1.5.1 — the shared base syncs, points at once, no more Visual Studio

- **The shared base works both ways.** Signed in, before each batch
  RetroRecomp fetches, in one request, the paths other players already found
  for the games of the batch, even if nobody confirmed them yet. They only
  guide the conversion, which always rechecks them (a failure retries
  without them and sets them aside). When they come from a scan at least as
  thorough as yours, the game is rebuilt from them with a quick check
  instead of a new discovery. After each batch, your new discoveries are
  sent automatically. Both are on by default and can be turned off in
  **Options › Common › Account**.
- **Points at once, coins on confirmation.** The first player to send a path
  the base did not have earns its points immediately, all of them (no more
  decreasing value on big games). When another player finds it again, it is
  confirmed: its class may rise (Platinum, Diamond), the first finder earns
  RR coins, and the confirming player earns a few too. A path nobody
  confirmed keeps its points. Coins unlock **titles** on your account page;
  the chosen title shows under your name, in the header and on the
  leaderboard, beside your coins.
- **No more Visual Studio on Windows.** Before the first conversion,
  RetroRecomp now installs a portable compiler beside itself: llvm-mingw,
  CMake and Ninja, pinned and SHA-256-checked, about 245 MB to download and
  380 MB on disk, **without administrator rights**. Visual Studio is still used
  if it is already installed and the portable tools are not. Games built with
  the portable tools need Windows 10 or later.
- **Same games, measured.** Sixteen games of the nine profiles were converted
  with both compilers from the same source: native, CPU, RAM, video and image
  proofs are identical, with no extra interpreted cycle or opcode. Host time
  per frame (same PC, one pinned core, no window) is 0.75× to 1.01× that of the
  Visual Studio builds. This measures host cost only, not gameplay or latency.
- **Your 1.4.1 games are upgraded, not converted again.** Their game code is
  unchanged, so each export of Master System, Game Gear, Game Boy, NES, Mega
  Drive, Super Nintendo, Neo Geo and CPS-1 is rebuilt with the current tools
  and rechecked on the quick routes, without rediscovery; if that check does
  not pass, the game is converted in full and the earlier export stays until
  a new one passes. Quick states (F8/F9) of Mega Drive, Super Nintendo, Neo
  Geo and CPS-1 games keep working; Master System, Game Gear and Game Boy
  states are unchanged; NES states work in the same work folder, as before.
  Super Nintendo games redo their ROM analysis once (a few minutes, no
  rediscovery). **X68000** exports are converted again in full once, and their
  earlier quick states are refused (its state key includes the compiler).
- **Smaller Linux games.** Linux exports are now compressed with the same
  UPX 5.2.1 as Windows, after their validation: about a third of their
  size or less (Super Nintendo ActRaiser 36.4 → 7.5 MB, X68000 Active Shoot
  14.8 → 3.8 MB), measured on all nine profiles on Debian 13 with native
  validation passed and no interpreted instruction before or after; quick
  states load across raw and compressed builds. A compressed
  Linux game moved without its `datas` folder is no longer recognized from
  its file alone (it is kept, never overwritten), as on Windows.
- **No build leftovers.** Once a game is converted and published, its build
  project (generated C, object files, raw executables, checks; 20 to 100 MB
  or more per game) is deleted, on Windows and Linux; a failed or stopped
  conversion keeps it for diagnosis. **Options › Common › Disk space** shows
  how much earlier conversions left behind and frees it, keeping the shared
  caches every conversion reuses. A reconversion then rebuilds from scratch.
- **Linux starts again, and installs with a double-click.** Linux releases
  1.3.1 to 1.4.1 could stop at startup ("invalid command name
  PyImagingPhoto"): download 1.5.1 again, since those versions cannot open
  their updater. Debian and Ubuntu also get a **`.deb` package**: double-click
  it, and RetroRecomp appears in the applications menu; each user keeps a
  private copy where settings, games and in-app updates work without a
  password. The `.run` installer remains for other distributions.
- **A lighter header.** A more compact banner; your portrait with
  **Leaderboard** and **Sign in / Sign out** beside it; help (**?**) moved to
  the toolbar; Options › Common gathers your RetroRecomp account and box art.
  The help page and the leaderboard open only once, however often you click.
  The status line at the bottom is about half as tall. Every Options tab
  scrolls when the window is short: a light scrollbar appears, and the wheel
  scrolls anywhere on the page (no longer changing a list under the
  pointer). Signing out asks for confirmation.
- **Stop means stop.** The Stop button now interrupts the running conversions
  at once (their compiler and validation processes are killed) instead of
  waiting for them to finish; it asks first, and earlier exports are kept
  since nothing is published before a conversion ends. Stopped rows are
  marked as such, and a **Retry** button converts the failed or stopped games
  again, in one more batch. During a batch, the compiled games, the help, the
  leaderboard and the credits stay open.
- **Right-click in the queue.** The ROM list has the same kind of menu as the
  compiled games: play, convert the selection, retry, box art, video
  standard, open the ROM or game folder, remove from the list (the ROM files
  stay on disk; Delete does the same), clear, select all. The remove button
  left the toolbar.
- **Enter is Start, Shift is Select.** On every console whose pad has Start
  (Game Gear, Game Boy, NES, Mega Drive, Super Nintendo, Neo Geo, CPS-1),
  the keyboard default is Enter = Start and either Shift = Select (Coin on
  arcade, Mode on the six-button Mega Drive pad). On Game Gear, the game
  menu moves from Enter to P, as on Game Boy. Master System keeps Enter as
  Pause, since its pad has no Start. Saved bindings are kept; only defaults
  changed. Default pad buttons were checked on every console.
- **Starting feels like starting.** A small picture with the logo shows
  while the converter unpacks; on Linux the desktop's starting cursor
  follows it. Clicking the launcher again brings the open window to the
  front instead of opening a second converter.
- **Ready before the first game.** Right after the build tools, the shared
  pieces every conversion needs (engine sources, Z80 → C translator, a
  static SDL2) are downloaded and compiled once behind the same progress
  window, so the first conversion starts at once.
- **Credits on small computers.** The credits page measures its frame rate:
  below 20 fps it drops the spheres and boxes, below 15 the stars and
  curves too, and remembers it; a faster computer gets the effects back.
  On Windows it also no longer stalls at 21 fps because of the system
  timer.
  Your portrait and score come from a local cache, refreshed at most every 30
  minutes, instead of a request at every start.
- **What counts on the leaderboard.** Only Master System, Game Gear, Game Boy,
  NES, Mega Drive and Super Nintendo discoveries are shared and counted; Neo
  Geo and the experimental CPS-1 and X68000 count for nothing until they join
  the shared base. The sending cards now say so.
- **Credits.** Capcom CPS-1 has its own credits (MAME, ymfm, Geolith,
  m68k-recomp-core); the unused Super Mario World notice is gone; the portable
  compiler's runtime licences ship with the converter and in every exported
  game.

Measured on Windows; Linux remains qualified on Debian 13 / glibc 2.41 (GCC,
unchanged toolchain).

---

# RetroRecomp v1.4.1 — build tools installed for you, friendlier on small PCs

- **Build tools, installed for you.** Converting a game compiles it on your
  computer, so your ROMs never leave it; playing needs nothing. Before the
  first conversion, RetroRecomp now checks what is missing and, with your
  consent, installs only that, behind a progress window:
  - **Windows:** a portable Git (40 MB, beside RetroRecomp) and Microsoft's
    C++ build tools limited to the compiler, the Windows SDK and CMake (about
    3 GB instead of a full Visual Studio). The installer must carry a valid
    Microsoft signature; Windows asks for administrator rights.
  - **Debian / Ubuntu:** the missing packages only, through your desktop's
    password prompt (`pkexec apt-get --no-install-recommends`).
  Every console uses the same tools.
- **No more Rust.** Super Mario World is now converted like every other Super
  Nintendo cartridge, by the generic analysis (measured: 0 interpreted main
  or sound CPU opcodes on its routes, reference comparison identical). No
  console needs Rust any more.
- **Importing big folders shows its progress.** Folders, and drops or picks of
  many files, are read in the background: the progress bar counts the files
  found, then the games read, and Stop interrupts. A slow computer no longer
  looks frozen.
- **Small screens.** The help page, credits and license windows fit 1280×720
  and 1366×768 screens; the help page scrolls when needed.

Super Nintendo exports are converted in full once (Super Mario World's
profile changed); games of the other consoles stay current. Measured on
Windows; Linux remains qualified on Debian 13 / glibc 2.41.

---

# RetroRecomp v1.4.0 — the shared base opens: accounts, leaderboard, retro-recomp.com

- **retro-recomp.com is open.** RetroRecomp now has its own website, with
  downloads, release news, the leaderboard and your account page.
- **Sign in from the converter.** **Sign in** in the header asks for your
  e-mail address and sends a 6-digit code; the converter then keeps a
  revocable token for this installation. No password is stored by the
  converter, and your address is never shown to others.
- **Send your discoveries.** **Knowledge → Send my discoveries to the shared
  base**, or **Send and close** on the closing card, uploads the same ROM-free
  file as an export, only for games whose discoveries changed since your last
  send. A large first send leaves as several files and resumes where it
  stopped if interrupted. Every upload is rechecked before it can help a
  future version; nothing enters the bundled knowledge without a qualified
  conversion.
- **Your corner of the header.** Your portrait (from the site), pseudonym,
  points, rank and paths awaiting confirmation sit at the right of the header,
  beside the console format and language fields. Signed out, a pixel-art
  question mark invites you to sign in.
- **The leaderboard.** A window with the trophy, a podium whose steps rise with
  the three best players and their crowns, Gold, Platinum and Diamond counts
  per player, all time or this month, your own line in gold.
- **A help page.** The **?** button explains how RetroRecomp works in five
  steps (add, convert, play, learn while playing, share) and lists the keys
  every game shares.
- **A new header.** "Rediscover your games."; the version and platform now sit
  at the bottom right.
- **Safer by default.** The service is reached over HTTPS only, the converter
  never follows a redirect with its token, and on Windows the token file is
  readable by your account only.

Because one shared conversion input changed (the list of converter-only
modules), the next batch converts each exported game in full once. Measured
on Windows; Linux remains qualified on Debian 13 / glibc 2.41.

---

# RetroRecomp v1.3.1 — what's new before you update, no more sorting by hand

- **What's new, before you download.** When **Check for updates** finds a
  newer version, the dialog shows the published release notes of every
  version newer than yours, up to the one offered, newest first, before you
  choose **Download and restart** or **Later**. The notes are shown in
  English, as published. The Windows installer shows the same notes before
  installing.
- **Already compiled games, asked once.** When the ROMs you add to the queue
  (files, a folder or a mixed drop) include games that already have an export
  in the output folder, the queue asks once whether to keep them for a
  reconversion. **No** leaves them out and keeps only the games not compiled
  yet, and the log says how many were left out. Nothing is asked for ROMs
  given on the command line before the window opens.

No conversion input changes: games converted with 1.3.0 stay current. Measured
on Windows; Linux remains qualified on Debian 13 / glibc 2.41.

---

# RetroRecomp v1.3.0 — the Neo Geo library completed, CPS-1 drawn like MAME

- **The whole convertible Neo Geo library.** Of the 135 archives in the test
  collection, **134 exact identities** are qualified: nine more than 1.2.9
  (the four World Heroes, Zed Blade, Zupapa!, Tecmo World Soccer '96, Mutation
  Nation and Voltage Fighter Gowcaizer), with no observed 68000 or Z80 fallback
  on the qualified routes. Fight Fever stays out (incomplete archive). Full-game
  validation and physical latency are not measured.
- **A Mega Drive collection campaign.** 132 more exact identities are qualified
  (214 in all); three keep some 68000 fallback (Brian Lara Cricket, Brian Lara
  Cricket 96, Clay Fighter). Two timing corrections: the interpreted reference
  keeps the immediate Z80 rendezvous, and the Z80 no longer runs ahead while
  the VDP's Z80 interrupt changes. Known limits: the SVP chip (Virtua Racing),
  the RESET instruction (Boxing Legends, Dragon's Revenge), an undecodable
  opcode reached in the header (Barkley).
- **CPS-1 drawn like MAME.** Overlapping sprites follow MAME's order (Final
  Fight's characters pass behind objects), and a tile renderer cuts drawing
  time by ten (5.2 → 0.5 ms per frame on Windows). Three- and four-player boards
  take the third and fourth controllers (Captain Commando, The King of Dragons,
  Knights of the Round, Mercs). A **DIP switches** page on F2 sets each board's
  switches with MAME's names, kept per game. **26 parent sets** are qualified at
  the Standard level, 25 without fallback; Street Fighter II': Champion Edition
  runs 0.06 % of its code from graphics RAM, interpreted and reported. Quick
  states now keep the sound chip's noise table (F9 on U.N. Squadron and
  Willow), and file names carry subtitles like the other consoles. Hardware
  fidelity means conformance with MAME 0.289, not with the real board.
- **A 32-bit program counter after flagged pointer jumps**, shared by Neo
  Geo, CPS-1 and X68000 native code (Voltage Fighter Gowcaizer needed it).
- **X68000 sets and mice.** The disks of one game, named `(Disk 1 of 2)`,
  `(Disk 2)`, `(Disk B)` in one folder, are queued once as an ordered playlist
  written under `datas/x68000-sets`, nothing beside the disks. Mouse controls
  come from a reviewed list of 84 collection sets (70 with a mouse) and,
  elsewhere, from the code a game executes (IOCS mouse calls or its own SCC
  driver, 1,000 reads on fresh routes). A short campaign of eight games ran
  without interpreted opcodes on the main, mouse and keyboard routes.
- **Shared knowledge.** The snapshot holds **1,305 exact identities** (1,164
  in 1.2.9, all byte-identical): 606 Game Boy, 258 Master System, 214 Mega
  Drive, 134 Neo Geo, 44 Super Nintendo, 36 NES, 13 Game Gear. Its decompressed
  bound rises from 64 to 128 MiB; loading it takes about 7 s once per process
  (4 s before).
- **A renamed package.** The converter's Python package is now `retrorecomp`
  (it was `smsrecomp`, the project's Master System name). Nothing changes for
  players or exported games; the C runtime keeps its internal names.

Because shared conversion inputs changed (the knowledge bound, a CPS-1 route
step, Mega Drive Z80 timing and the shared 68000 form), the next batch
converts every exported game in full once; later converter updates that only
touch the player shell upgrade games without rediscovery. Measured on Windows;
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need
testing.

---

# RetroRecomp v1.2.9 — a collection that keeps itself current

- **No rescan needed.** The collection remembers the sizes and dates of each
  game's files. When a game launched with **Play** closes, its new
  discoveries appear at once; when the window comes back, only games whose
  files changed are read again (about 0.2 s for 1,068 unchanged games).
  **Scan games** remains for new folders and moved games.
- **New paths (N).** One toolbar button, in both views, recompiles only the
  games whose play found new paths since their last conversion, upgrading
  them without rediscovery when nothing else changed. Games whose ROM cannot
  be found are left for later.
- **Before closing.** When games on Master System, Game Gear, Game Boy, NES,
  Mega Drive or Super Nintendo have new paths, an animated card offers to
  recompile them before closing. **Send and close**, and **Send to the shared
  Retro-Recomp base** in the Knowledge menu, are visible but disabled: sending
  arrives with the connection to the Retro-Recomp web server and database.
- **Raw observations travel too.** Exports now include gameplay observations
  not yet turned into hints by a conversion, as ROM positions: the recorded
  bytes are replaced by where they appear in your own ROM, and code a game
  builds in RAM stays on your computer. Whoever imports them rebuilds the
  bytes from their own ROM, under the same checks as their own observations,
  and a conversion they make fail sets them aside. A reconverted game shares
  qualified hints instead. Knowledge files are now version 2; version 1 files
  still import.
- **Faster exports.** Each game's contribution is cached, so an export only
  revisits games that changed: 20 s the first time on a 1,068-game
  collection, 0.1 s afterwards.
- **A lighter toolbar.** Add ROM folder, Remove, Clear list, Scan games, Add
  exe folder and Stop are pictures whose hover hint names them; the ROM and
  executable folders have distinct pictures. The switch no longer cuts its
  Russian caption, nor the Options close button its German one.
- **A new README and website.** A summary of what RetroRecomp does, with
  fresh screenshots in five languages.

Because the way conversions read gameplay hints changed, the next batch
converts each game in full once; later converter updates that only touch
the player shell upgrade games without rediscovery. Measured on Windows;
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need
testing.

---

# RetroRecomp v1.2.8 — upgrading games without rediscovery

- **Upgrades without rediscovery.** When a converter update only changes the
  player shell (menus, options, on-screen text, filters, sound output,
  artwork, notices) and a game has nothing new to learn, its export is rebuilt
  from the paths already learned instead of replaying discovery. The native
  code is still compared with the reference CPU on the quick routes, and any
  interpreter fallback is still reported. The report keeps the original
  discovery, and the collection still flags the fallback it met.
- **When a full conversion still happens.** A change to anything that can
  alter which code runs, how it is translated or how it is validated; new
  gameplay hints (F12) or imported knowledge for that cartridge; different
  scan settings; or a forced conversion from the queue. **Reconvert** in the
  collection upgrades when it can.
- **One classification for every machine.** Each converter input is either
  host (the interactive shell) or game. The same menu core, text, filters and
  sound output files are host on every console, plus one shell per machine
  family. Anything unclassified counts as game, so it triggers a full
  conversion. See
  [upgrading exports](https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/UPGRADES.md).
- **Game Boy cleanup.** The Game Boy shell patches now live apart from the
  machine patches; the generated project is byte-identical.

Measured on Windows with real conversions: Bubble Bobble (Game Gear) took
23 s in full and 13 s as an upgrade; Columns (Mega Drive) 96 s and 51 s; an
unchanged game is recognised as current in 0.1 s. The saving grows with the
Extended and Thorough scan levels, whose routes are not replayed. The first
batch after updating to 1.2.8 still converts each game once in full: older
receipts do not record the game part. An upgrade is not a fidelity or latency
measurement. Linux remains qualified on Debian 13 / glibc 2.41; other
baselines need testing.

---

# RetroRecomp v1.2.7 — Capcom CPS-1 (experimental) and counted discoveries

- **Capcom CPS-1, experimental.** MAME or FBNeo ZIP romsets of the standard
  CPS-1 boards (no QSound, CPS-1.5 or CPS-2) are recognised by their ROM CRCs
  and converted to native 68000 and Z80 code. A split clone needs its parent
  ZIP beside it; no BIOS is needed. Each conversion compares the native code
  with an interpreted reference in the same build, frame by frame, and checks
  F8/F9 in a fresh process. Games use the shared 16-bit menus, two players
  with up to six buttons, and vertical games are shown rotated. Final Fight
  and 1941 converted without interpreter fallback on the tested routes. Known
  limits: sprite/tile priority can be wrong in places (in Final Fight the
  player sometimes appears behind objects), players 3-4 and DIP switches are
  not available, and conversion on Linux has not been checked yet. See the
  [CPS-1 guide](https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/CPS1.md).
- **Discoveries, counted.** Exporting first counts your discoveries and shows
  them on a small "achievement unlocked" card before asking where to save;
  with nothing new, no file is offered. Importing first checks the file and
  shows how many of its hints you do not know yet; with none, nothing is
  imported.
- **Hints from every converter version.** Imported hints are kept and used
  whatever compiler revision found them. Since they may be wrong for another
  revision, a conversion that fails with imported hints is run once more
  without them; if that succeeds, those hints are set aside and logged in
  `datas/knowledge/imported-rejected.json`.
- **Old exports reconvert.** Games exported by 0.2x versions, which carry
  neither an export receipt nor an embedded marker, can be converted again
  from the collection's right-click menu, as the conversion queue already
  allowed. Their old quick states may not carry over.
- **Game Gear pause.** Enter is the default Pause/Menu key and P is free, as
  on the Master System. Existing Game Gear games keep P until regenerated.
- **A smaller header.** Logo, wordmark and console artwork take less room.
- **Fix.** The Options window no longer fails on its new Capcom CPS-1 page.

Because conversion inputs changed, a conversion batch rebuilds games it
previously considered current, once. The converter was checked with 765
automated tests and an interface test in eight languages; an old Master System
export was reconverted on a copy and a Game Gear game converted with the new
pause key. None of this measures physical input latency or certifies hardware
fidelity. Linux remains qualified on Debian 13 / glibc 2.41; other baselines
need testing.

---

# RetroRecomp v1.2.6 — a steadier converter window and shared discoveries

- **A switch that stays put.** The Compiled Games button is now the first
  toolbar button and keeps its place and width. In the collection it reads
  **Conversion queue** and leads back. The buttons of the visible view follow
  it: Add ROMs, Add folder, Remove and Clear list in the queue; Play, Scan
  games, Add a games folder and Stop in the collection.
- **More room for the collection.** The title band and the second row of
  buttons are gone, and the game count moves to the filter row. While games
  are being reconverted, the converter's last two lines appear quietly under
  the progress bar.
- **A lighter game card.** Under the cover, the summary is small, light text
  without a frame or scrollbar. The mouse wheel scrolls it; left alone, it
  scrolls by itself and returns to the top.
- **Shared discoveries.** The **Knowledge** menu, beside Options in both
  views, exports one ROM-free `.rrknowledge` file for several games and
  consoles. It holds only the hints your qualified conversions added beyond
  the knowledge shipped with this version, with no ROM byte, path or
  artwork. Importing someone else's file adds to yours without touching the
  bundled snapshot or your library. Imported hints only guide discovery:
  every conversion still checks native code against the reference CPU and
  reports any interpreter fallback. Master System, Game Gear, Game Boy, NES,
  Mega Drive and Super Nintendo are covered; Neo Geo and Sharp X68000 keep
  their own knowledge. The export finds ROMs like Reconvert does, so setting
  each console's ROM folder in Options lets it include more games.
- **A toolbar that fits every language.** Toolbar buttons take their natural
  width, and updates and credits become icons with hover hints. All eight
  languages now fit at the default window size, and the version number shows
  again.

Generated games are unchanged and keep working as they are. Because the
converter's knowledge code changed, a conversion batch rebuilds games it
previously considered current, once. The window was checked with an
automated interface test in eight languages and captured screens; the export
was run read-only on a real 1,064-game collection. Linux remains qualified on
Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.2.5 — every setting in F2, on every console

- **F2 gathers every setting.** On all seven consoles, F2 opens pages turned
  with Left/Right (or Tab, LB/RB, the D-pad), with small squares at the top
  right showing how many pages there are and which one is open: each player's
  keyboard and gamepad controls, the gun page of recognised Light Phaser,
  Zapper, Menacer and Super Scope games, then **Options**. The options page
  lists the function-key settings with their current value (filter, display,
  sprite reduction, palette or enhanced Neo Geo, autofire, language, MVS/AES,
  fallback recording; Enter runs the same shortcut) and the audio filter. The
  quit and restart combinations close player 1's keyboard and gamepad pages.
- **Freed keys.** F10, G and the Mega Drive / SNES gun F5 no longer open
  anything; the controller Guide button opens F2 on its options page. The
  Master System pauses with Enter, its default Start/Menu key, and P is free.
  On Mega Drive, SNES, NES and Neo Geo, P no longer pauses: Enter, the
  cartridge Start, pauses the game itself, and P can be bound to a game action.
- **Smaller menu text.** Menus use 5 x 10 cells: help lists one function key
  per line, and every control of a page is shown at once, without scrolling.
- **Computer function keys.** On the Sharp X68000, an option on the last F2
  page hands F1–F10 to the computer; Ctrl+F1 to Ctrl+F12 then reach
  Retro-Recomp (Ctrl+F2 opens F2, Ctrl+F8/F9 save and load). It is off by
  default.
- **Sharp X68000 disk changes.** Every set of two or more disks now changes
  disks automatically when a game ejects one and asks for another, instead of
  rules written for three titles.

Existing games keep their menus until they are regenerated; settings, quick
states, libraries and cartridge saves are unaffected. Saved bindings and
options are kept, including a Master System pause key explicitly saved as P;
only the default changes. The menus were checked with synthetic SDL events, virtual
controllers and captured screens; they do not measure physical input latency
or certify hardware fidelity. Linux remains qualified on Debian 13 / glibc
2.41; other baselines need testing.

---

# RetroRecomp v1.2.4 — scan levels per console and options in the main window

- **Discovery scan levels.** Every console tab in Options now sets how long
  discovery runs: **Quick** (one short pass to check a setting), **Standard**
  (the qualified default, unchanged from before), **Extended** and
  **Thorough**, which add one or two reproducible pseudo-random play routes of
  18,000 frames seeded from the exact ROM and compared with the reference
  before any learning. Each tab also offers its own passes and frames (empty
  fields follow the shared values) and a short note on what is recommended and
  why. On Mega Drive and Super Nintendo, Extended runs a 12,000-frame attract
  test with one route and Thorough the former advanced scan; on NES, Extended
  is the former advanced scan and Thorough adds the routes; Master System,
  Game Gear, Game Boy and Neo Geo gain the routes for the first time. On the
  command line, `--scan-level` applies to a whole run; the former switches keep
  their meaning.
- **Sharp X68000.** The default scan is now Standard: main route plus mouse
  and keyboard exploration. Thorough keeps the three 36,000-frame routes that
  qualified the library, and the exploration routes now replay side by side
  within the game's share of the processor: two games converted together in
  6 minutes instead of 21 on the test machine.
- **Options in the main window.** The Options button no longer opens a second
  window: the tabs take the place of the queue, like the compiled-games view,
  and close with "Save and close the options".
- **Finished means finished.** When a batch ends, the log shows a framed
  "RECOMPILATION FINISHED" line with the totals and the elapsed time, the
  window rings and changes its title for twenty seconds, the status line
  starts with "Finished", and the command line prints the same summary.

The generated games do not change: regenerating is not needed, and quick
states, settings, libraries and cartridge saves are unaffected. Because the
converter code changed for every console, it may report existing games as made
by an earlier converter; regenerating them produces the same executables. The
pseudo-random routes broaden the tested paths of the first level; they do not
explore whole games, and none of the levels certifies hardware fidelity.
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.2.3 — longer discovery routes on Mega Drive and Super Nintendo

- **Advanced 16-bit scan.** The *Advanced Mega Drive scan* option becomes the
  **Advanced 16-bit scan** and now applies to Super Nintendo cartridges too. On
  both consoles it runs the attract sequence for 24,000 frames and adds two
  **reproducible pseudo-random play routes** of 18,000 frames each: long
  movement phases that often hold a button, short taps, paired Start presses
  that pause and resume, occasional Select and player-two input, and neutral
  pauses between phases. The routes are ordinary controller input seeded from
  the exact ROM, so every conversion of the same cartridge replays the same
  routes and the reference run receives the same script; the report records
  each route's seed and index. Mega Drive keeps its authored varied-input,
  early-start and menu replays. Measured with an empty library on Donkey Kong
  Country, the routes exercised 59 SPC700 opcode variants that the existing
  scenarios did not reach; on Sonic the Hedgehog they added one Z80 driver
  image. Neither game reached a later level this way, so the option broadens
  the tested first-level paths rather than exploring whole games.
- **Documentation index and link check.** `docs/INDEX.md` lists every public
  document by theme, and `tools/check_doc_links.py` verifies the relative links
  of the documentation; it runs in the test suite.

The generated games do not change: regenerating is not needed, and quick
states, settings, libraries and cartridge saves are unaffected. Because the
16-bit compiler code changed, the converter may report Mega Drive and Super
Nintendo games as made by an earlier converter; regenerating them produces the
same executables. With the option enabled, a conversion takes about eight times
longer than the standard scan (16 minutes for Sonic the Hedgehog on the test
machine). The option stays off by default.
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.2.2 — the same shortcuts everywhere and finer menu text

- **F1 for help, Shift+F1 to restart, on every console.** The H key is gone:
  F1 opens help and Shift+F1 restarts the game at once, without a confirmation
  screen (the Sharp X68000 used to ask). The Master System and the Sharp
  X68000 no longer have their own restart row in F2; they restart like every
  other console. Earlier restart entries in the INI are simply ignored.
- **Restart and quit from the controller.** By default, holding
  **Start+Select** for one second restarts the game and holding **L3+R3** for
  one second quits it. The game options (F10, or O / Y from a menu) gain
  keyboard and gamepad rows for the restart combination; both can be changed
  or cleared, like the quit rows. A held restart fires once, then waits for the
  buttons to be released.
- **Help in order.** Every help screen lists the function keys from F1 to F12,
  then the console's own controls. The Master System, Game Gear and Game Boy
  help now mention F10.
- **Finer menu text.** Menus use the public-domain X.Org Misc Fixed 10x20
  bitmap, drawn for the window's size: strokes are half as thick as before,
  solid pixels stay solid and only the edges are smoothed. Windows and Linux
  now draw the same letters (Windows used Consolas). The font adds 3.8 KB to a
  game; a 256x192 window keeps the previous 6x10 font.
- **Plain letters only.** In-game menus no longer draw accented characters:
  ñ becomes n, ó becomes o and German umlauts become ae/oe/ue. Games no longer
  carry a glyph table.

Regenerate games to receive these changes. Your compilation library, fallback
hints, settings and cartridge saves are kept. F8/F9 quick states made with
1.2.1 Mega Drive, Super Nintendo and Neo Geo executables are not loaded by
regenerated games, because their state identity covers the runtime sources;
make a new one after regenerating. NES, Master System, Game Gear, Game Boy and
Sharp X68000 quick states are unaffected. The converter's own interface keeps
its accents and its eight languages. Text rendering was checked on generated
screenshots, not on every display.
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.2.1 — steadier sound, cleaner menus and more sprites

- **Adaptive sound reserve on every console.** Games now watch their own sound
  output. When the sound device runs dry while the game is still producing
  audio, or stalls and forces old audio to be dropped, the output reserve grows
  by 5 ms (up to +60 ms). It shrinks again after a clean period of twice the
  interval between the last two gaps, four seconds at least. A machine with
  headroom stays at +0 ms, so its latency is unchanged; a small machine keeps
  the reserve it needs instead of crackling. Pauses and menus never count. The
  cost is a few integer operations per audio callback.
- **Sharp X68000 music.** The X68000 player started its sound with a single
  frame queued and no margin, so continuous music could break up on a small
  machine while short sound effects survived. Playback now starts with about
  40 ms queued, plus the adaptive reserve. On the Debian test machine (AMD
  A4-5000), two minutes of R-Type played without a gap.
- **Super Nintendo: Donkey Kong Country background colours.** Light, brick-like
  tiles could appear in the jungle backgrounds and spread as you walked back
  and forth. When the CPU stopped on its wait instruction exactly as a raster
  palette transfer was due, the transfer was performed a line late, mid-picture,
  and landed in the background palettes. A waiting CPU now gives the bus to the
  transfer at once. The issue dated back to 1.0.0; quick states saved before
  this release keep the damaged colours until the game reloads its palettes.
- **More sprites on screen: NES and Game Gear (F5).** On every NES game, F5 now
  draws the objects the console drops beyond eight per line, behind the
  original ones and without changing what the game sees (overflow flag,
  sprite-zero hit and cartridge counters are untouched; MMC5 keeps the original
  limit). Zapper options are now a page of F2 (press Tab). Game Gear gets the
  Master System's existing F5 sprite option.
- **One look for every in-game menu.** All consoles now use the converter's
  identity: near-black panels and gold lettering. Only colours changed; games
  carry no new image or font.
- **Quit with a single key or button.** In the in-game options (F10, or O / Y
  from a menu), the quit binding now accepts one key or one controller button as
  well as a combination. Holding it for one second quits, as before.
- **Lighter games: five in-game languages.** Generated games now include
  English, French, Italian, Spanish and German. The converter keeps Chinese,
  Japanese and Russian for its own interface; games made from it in those
  languages start in English. Each game drops about 38 KB of glyph tables.

Regenerate games to receive these changes. Your compilation library, fallback
hints, settings and cartridge saves are kept. F8/F9 quick states made with
earlier NES, Mega Drive, Super Nintendo and Neo Geo executables are not loaded
by regenerated games; make a new one after regenerating. Master System, Game
Gear, Game Boy and Sharp X68000 quick states are unaffected. Sound figures come
from host-side counters on the test machines; they are not physical latency or
listening qualification.
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.2.0 — a performance milestone and the next machines

- **Faster runtimes for seven profiles, with identical traces.** Every change
  was checked against the previous runtime on comparison routes: CPU, memory,
  picture and sound traces stay byte-identical, natively and with the reference
  interpreter where one exists.
  - **NES:** on boards whose cartridge cannot observe the picture processor
    between CPU accesses (NROM, UxROM, CNROM, AxROM, MMC2/MMC4, Color Dreams
    and similar boards, and MMC1 up to 256 KiB of program ROM), it now runs late
    and catches up just before anything could observe it, rendering whole
    tiles at a time. MMC3, MMC5, VRC and other boards keep the eager clock and
    share part of the gain.
  - **Master System and Game Gear:** faster mode-4 lines, a lazily rendered
    sound chip and a lighter CPU loop.
  - **Mega Drive:** Z80 cycles that touch only the sound CPU's own memory no
    longer stop at every 68000 rendezvous; they are settled in order before
    any shared access.
  - **Super Nintendo:** picture work that is constant for a whole line is
    prepared once per line instead of once per pixel.
  - **Neo Geo:** the native 68000 path shares its registers and no longer reads
    program words twice.
  - **Sharp X68000:** wider native coverage and a faster native CPU path.
  - **Game Boy:** profiled and left unchanged; its runtime was already
    optimized in earlier releases.
- **Measured examples** (host time for the same frames, identical traces):

  | Game | Machine | Before | After |
  | --- | --- | --- | --- |
  | Battletoads (NES), 1,500 frames with audio | Windows, one pinned core | 14.07 s | 5.06 s |
  | Super Mario Bros. (NES), 1,200 frames with audio | Debian, AMD A4-5000 | 19.45 s | 11.16 s |
  | Alex Kidd in Miracle World (Master System), 7,200 frames with audio | Debian, AMD A4-5000 | 13.97 s | 6.99 s |
  | R-Type (X68000), 4,000 frames | Debian, AMD A4-5000 | 31.2 s | 14.0 s |
  | Donkey Kong Country (Super Nintendo), 600 frames | Debian, AMD A4-5000 | 18.0 s | 15.8 s |
  | Sonic the Hedgehog (Mega Drive), 1,000 frames | Debian, AMD A4-5000 | 15.4 s | 13.5 s |

  These are host costs on the measured routes. They are not complete-game,
  exact-hardware or latency qualification. See the
  [performance notes](RUNTIME_PERFORMANCE.md).
- **Stable runtimes, a growing library.** Apart from the experimental Sharp
  X68000, the runtime code of the current consoles is now stable and already
  highly optimized on Windows and Linux; further speed gains on them should be
  modest. For these consoles, the main ongoing work is the number of titles:
  the shared compilation library will gain verified entries step by step.
- **The next machines.** The technical groundwork has been reviewed for Capcom
  CPS-1/CPS-2, PC Engine/TurboGrafx-16, Game Boy Advance, Atari ST, Amiga 500
  (WHDLoad-based), Amiga 1200 AGA (WHDLoad-based), Nintendo 64 and PlayStation.
  If development goes as planned, they will join in that order, each in its own
  experimental phase. See the [roadmap](ROADMAP.md).

Regenerate games to receive the faster runtimes. Your compilation library,
fallback hints, settings and cartridge saves (battery, SRAM, memory card) are
kept and need no rebuilding. F8/F9 quick states made with earlier NES, Mega
Drive, Super Nintendo, Neo Geo and X68000 executables are not loaded by
regenerated games; make a new one after regenerating. Master System, Game Gear
and Game Boy quick states are unaffected.
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.1.10 — Sharp X68000 conversion fix

- **Fixed:** converting an X68000 game again in a later session of the packaged
  converter could stop with a CMake error. The X68000 sources are now copied to
  a stable folder beside your games' build cache, and build folders created by
  1.1.9 are reconfigured automatically.
- Everything else is unchanged from 1.1.9: see below for the experimental Sharp
  X68000 profile, its notices and the expanded credits.

X68000 games made with 1.1.9 are listed as outdated because the X68000
converter files changed; regenerating them is optional. Other games are current.

---

# RetroRecomp v1.1.9 — Sharp X68000 (experimental) and expanded credits

- **Sharp X68000 is now available as an experimental profile.** Convert DIM/XDF
  disks and ordered M3U sets into standalone Windows and Linux games. Select your
  own IPL and font ROM in Options → Sharp X68000. Exports include shared menus,
  quick states, W/X controls, mouse support, autofire and initial multi-disk
  handling.
- **Measured on 19 game sets, Windows and Debian.** Each export matches a fresh
  reference run (CPU, memory, picture, sound and clock traces) on bounded
  joystick, mouse and keyboard routes and resumes identically after a saved
  state. No fallback interpreter use was observed on those routes. This is not
  complete-game, exact-hardware or latency qualification.
- **A new machine runtime without GPL code.** The X68000 machine is built from
  hissorii's PX68k (WinX68k by Kenjo, xkeropi by NONAKA Kimihiro, FMGEN by cisc)
  with Retro-Recomp's own host code and snapshots and the Musashi CPU core. The
  first conversion fetches these sources at their pinned revisions. Notices:
  [X68000 status](X68000.md).
- **Updated in-app credits.** The X68000 cell names the authors behind its machine
  code, in all eight interface languages. The Master System and Game Gear cells
  acknowledge the author's permission to use SMS/GGrecomp for this noncommercial
  project. The Musashi notice is now included for Neo Geo as well.
- **More machines ahead.** More consoles and classic computers are planned,
  with each new profile introduced and qualified in its own experimental phase.
- The public compilation library retains **1,164 verified identities**. No
  private X68000 RAM observations, disks, firmware, states or game executables
  are included. Windows and Linux use the same public snapshot.

Existing seven-console games do not need regeneration for this release.
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.1.8 — Neo Geo fixes, player controls and audio options

Existing exports need regeneration for game-side changes. Updating the converter
preserves your games, settings, covers, favorites and private learning data.

- **Controller browsing:** navigate Compiled Games with the D-pad or left stick;
  A launches the selected game. Held buttons cannot relaunch a game when returning
  to the converter. Navigation is inactive behind games, dialogs and other apps.
- **Optional audio tone controls:** Off, Light and Soft in each game's Options
  panel. Off is the default and preserves the PCM samples; enabled modes reduce
  high frequencies without introducing another queue or changing the sound CPU.
- **Configurable quit combinations:** keyboard or gamepad, unassigned by default.
  Hold the combination for one second; normal saves and fallback recording finish
  during the usual shutdown. Settings are remembered by console in datas.
- **Neo Geo machine selection:** arcade-only cartridges show "Arcade Only" on
  F11, without restarting. Conversion checks the supported machine modes instead
  of failing on an impossible AES run. Required MVS and compatible AES checks
  stay active, and native failures retain their useful error message.
- **Native link-board code:** LINKABLE cartridge program ROM can use the guarded
  native path while serial status reads keep their real device behavior.
- **Cleaner Neo Geo startup:** the host covers the early firmware color test
  until the monochrome intro. Back/Coin no longer drives AES firmware Select
  lines and accidentally opens its menu. Raw hardware tests stay unchanged.
- **Reviewed box art:** Super Sidekicks 3 uses its approved front cover and reuses
  the download cache. Only the online reference is included in the converter.
- **Expanded shared knowledge:** 31 additional exact Neo Geo cartridge/BIOS
  identities bring the verified library to **1,164 records**, including **125
  Neo Geo**, compressed to **8.6 MiB**. Previous observations and the six other
  console banks are preserved; no ROM, BIOS or private raw library is bundled.
- Windows and Linux share these implementations. Physical controller/listening
  validation remains separate from the automated numeric and virtual-pad checks.

Riding Hero and League Bowling now pass their sampled native/reference, packed,
quick-state and ordinary-save checks without observed 68000 or Z80 fallback.
Irritating Maze passes its MVS checks; its trackball controls remain unqualified.
The four targeted exports pass 26 fresh-reference/packed routes. This is bounded
coverage, not a complete playthrough or independent hardware-fidelity claim.
Windows x64 and Linux x86-64 installers and portable downloads are included.
Linux remains qualified on Debian 13 / glibc 2.41; other baselines need testing.

---

# RetroRecomp v1.1.7 — Fast autofire and safer controller defaults

- **Autofire for keyboard and gamepad.** F6 now pulses held, mapped fire buttons
  on all seven consoles. Previously keyboard buttons stayed continuously held,
  so enabling autofire had no effect on them.
- **Fast, regular pulses.** One guest frame pressed, one released replaces the
  earlier 40 Hz timer, which could be poorly sampled by games. This produces
  about 30 pulses/second at 60 Hz, 25 in PAL and 29.6 on Neo Geo. New presses
  respond immediately; repeated reads, pause and state rewinds stay consistent.
  Game-specific firing limits still apply.
- **Free stick clicks.** L3/R3 no longer force pause or reset. They have no default
  game binding and remain manually assignable in F2; saved custom bindings are
  preserved. P pauses and F1 restarts.
- **More shared Neo Geo knowledge.** 28 new exact cartridge/BIOS identities bring
  the verified library to **1,133 records**, including **94 Neo Geo**, compressed
  to **8.5 MiB**. Earlier observations and the six other console banks are kept.
  Failed or interpreter-dependent qualifications are excluded.

**Regenerate existing games to receive these runtime changes.** Updating the
converter preserves games, settings, favorites, covers and private learning data.
Windows x64 and Linux x86-64 installers and portable downloads are included.
Use **Check for updates** to download the matching native converter.
Linux support remains qualified on **Debian 13 / glibc 2.41**.

Validation includes the real input readers for all seven consoles on Windows and
Debian, keyboard state and SDL virtual gamepads, plus Ghost Pilots native/reference,
packed-executable, F8/F9, ordinary-save and shared-menu checks. The new knowledge
passes 196 reference/packed routes and 56 AES state replays. This is bounded
native-coverage/integration evidence, not full-game, independent hardware or
physical-latency certification. No ROM, BIOS, downloaded cover or raw private
library is included in the packages.

---

# RetroRecomp v1.1.6 — Move your collection without broken paths

- **Portable collection paths.** Move Retro-Recomp together with `Games` and
  `datas`. Its own game/report paths and scan folders follow the app. External
  libraries and ROM folders retain their locations.
- **Repair older copied collections.** Opening Compiled Games repairs known
  local paths in a background task, using exact console/cartridge matches and
  copied reports. Old aliases merge into their local entries, keeping favorites.
  A backup of the original inventory is retained.
- **Scans clean up the list.** A completed scan also checks previously saved
  games and removes entries whose files are confirmed missing. Unavailable
  drives and unreadable folders stay listed; cancelled or incomplete scans do
  not prune entries. Two actual copies in separate folders remain distinct.

Tested against a copied collection with **1,968 entries for 984 games**: migration
leaves **984 valid paths**, retains both favorites, and two subsequent scans
produce no duplicate rows. No game is executed during these collection checks.

The verified compilation library is unchanged: **1,105 exact cartridge
identities**, **8.3 MiB** compressed. No game runtime, cartridge qualification,
graphics, audio or gameplay change is included. **Games need no regeneration.**

Windows x64 and Linux x86-64 installers and portable downloads are provided.
Linux remains checked on **Debian 13 / glibc 2.41**. Use **Check for updates** in
the installed 1.1.5 app to download the matching native converter, keeping your
data and shortcuts. See the [installation guide](INSTALLING.md) and
[collection guide](COMPILED_GAMES.md). ROMs, BIOS files, downloaded artwork and
private data are excluded from packages.

---

# RetroRecomp v1.1.5 — Your compiled collection, favorites and game cards

This update brings a persistent game collection and a more compact interface
to Windows and Linux.

- **Compiled Games.** Switch between conversion and your collection. Scan export
  folders when needed, sort and filter games, launch them, or right-click to
  rescan and regenerate. The list is restored on reopening the app.
- **Persistent favorites.** Click the star, sort by favorites or show only your
  favorites. Your choices survive rescans and regeneration.
- **Covers and short game summaries.** The side panel reuses local artwork first,
  with exported icons as a fallback. Choose or search for a front cover and
  regenerate to update the executable's icon. Existing online summaries are
  fetched only on request, for one game or a right-click selection. Cards retain
  their text, language and source locally for offline use.
- **Find original ROMs again.** Set a ROM folder for each console. Regeneration
  searches remembered locations and that folder's subfolders, checking the exact
  cartridge identity before conversion. New reports retain the source path.
- **Faster Game Memory.** Open one console at a time and reuse small cached
  summaries, including consistent console labels for older Master System records.
- **A tidier interface.** Smaller controls and rows, a fully visible Options
  Close button, and compact credits with a speaker icon. Credits pause while
  you use links or the scrollbar, then resume and reverse at either end.

The goal remains native execution from the first export. If fallback is observed,
saved hints can help a later regeneration cover those additional paths. Collection
statuses distinguish saved hints from fallback in earlier conversion checks;
absence of a saved hint is not proof of complete gameplay coverage.

The verified library remains at **1,105 exact cartridge identities** (**8.3 MiB**
compressed), unchanged from 1.1.4. This release updates the converter and its
collection workflow; it adds no new cartridge qualification or game-runtime
performance claim. ROMs, BIOS files, downloaded covers, cards, private observations
and saves are excluded from the release packages.

The 555-test suite passes on Windows and Debian, with platform-specific checks
skipped where unavailable. Eight-language layout checks pass on both systems.
Public metadata lookup was exercised across
all seven consoles; credentialed services still depend on the user's API access.
The project owner approved the interface before publication.

**Installers added:** Windows setup and a Linux per-user `.run` installer now add
application shortcuts and an uninstaller. In-app updates use the same verified
native binaries; games and private data are kept during updates and uninstall.
See the [installation guide](INSTALLING.md). The converter binaries and verified
compilation snapshot are unchanged.

Download **Retro-Recomp-1.1.5-windows-x64-setup.exe** for Windows or
**Retro-Recomp-1.1.5-linux-x86_64-install.run** for Linux. Portable downloads remain
available: **Retro-Recomp.exe** for Windows and
**Retro-Recomp-1.1.5-linux-x86_64.tar.gz** for Linux. The separate Linux executable
is also available for updates. Linux x86-64 is qualified on **Debian 13 / glibc
2.41**; other distribution baselines and ARM64 remain separate work.

---

# RetroRecomp v1.1.4 — Animated credits and ChipLoom music

The credits become a small demoscene presentation in RetroRecomp's charcoal,
white and gold colors, on both Windows and Linux.

- **An animated credits screen.** Fast approaching stars, moving waves, a
  perspective floor and rotating cubes surround the scrolling credits.
  Two checker spheres bounce on the music's kick and snare, with a small
  response to hi-hats. The scrollbar, mouse wheel and keyboard let you take
  over the scrolling; automatic scrolling can be resumed at any time.
- **Real four-channel MOD playback.** Three original tracks created with
  [ChipLoom](https://github.com/ArthurReboulSalze/ChipLoom) are replayed directly
  by a small native player. Reopening credits chooses a different track, never
  the same one twice in a row. A mute button remembers your preference.
- **A centered Options dialog.** Options now open centered over the converter,
  matching the credits window's behavior.

The user has approved the Windows presentation and music. Automated checks
cover scrolling, track selection, mute and close/reopen behavior across eight
languages on Windows and Debian. Three minutes of each module produce identical
PCM to the full reference decoder and matching percussion counts on both OSes.
The player is embedded in the converter only; no extra player installation is
required. See [credits implementation and checks](CREDITS.md).

The verified compilation library remains at **1,105 exact cartridge identities**
(**8.3 MiB** compressed). No cartridge campaign or game-runtime change is part of
this update. **Existing games do not need regeneration.** ROMs, BIOS files,
downloaded covers, private observations and saves are excluded from the release.

Download **Retro-Recomp.exe** for Windows or
**Retro-Recomp-1.1.4-linux-x86_64.tar.gz** for Linux. The separate Linux executable
is available for manual updates. **Check for updates** selects the matching
native executable. Linux remains qualified on Debian 13 / glibc 2.41; broader
distribution support and ARM64 remain future work.

---

# RetroRecomp v1.1.3 — Safer batches and a richer, smaller knowledge library

This release improves conversion reliability across all seven console profiles
on Windows and Linux, with a refreshed interface screenshot and a verified
knowledge library covering **1,105 exact cartridge identities**.

- **Resume interrupted batches.** Unfinished rows return to the list when the
  converter reopens. Resume the whole batch or only the selected games.
- **Keep useful exports.** Freshness checks follow each console's compiler,
  settings and exact-game hints. Interface-only updates no longer force
  recompilation; relevant runtime changes still do.
- **Safer parallel work.** Game Boy and NES merge new observations without
  overwriting discoveries from another conversion. Interrupted Game Boy writes
  recover the previous verified trace. Compiler tasks share the available CPUs.
- **Less temporary memory.** Large export checks and incremental source hashing
  use bounded buffers. Long Unicode titles no longer risk a filename-collision
  loop, and busy library locks have a timeout on both systems.
- **Compiler and runtime refinements.** Stable source/packaged code identities
  avoid unnecessary cache invalidations. NES sprite selection avoids repeated
  work, and Mega Drive rejects invalid banked feedback offsets safely.
- **More verified knowledge, smaller download.** Twelve new Game Gear identities
  and one newly qualified Neo Geo identity bring the library to 1,105 records.
  Lossless SNES reference compaction reduces it to **8.3 MiB**, about 40% smaller
  than 1.1.2, while retaining all earlier observations and all 606 Game Boy records.

The 519-test Python suite passes on Windows and Debian, with 1 and 14 skips.
Native feedback, NES output comparisons and targeted compiler checks pass;
source and packaged identities are checked separately. These checks do not
establish complete gameplay coverage or physical-hardware accuracy.

Linux x86-64 is qualified on Debian 13 / glibc 2.41. The reported Mega Drive
slowdown on the low-power Debian machine has improved but is not fully resolved;
other distributions and ARM64 still need qualification.

Download **Retro-Recomp.exe** for Windows or the **Linux x86-64 tar.gz** for Linux.
The separate Linux executable is also provided for manual updates. Regenerate
existing games to receive runtime changes. ROMs, BIOS files, downloaded artwork,
private observations and save files are excluded from these packages.

---

# RetroRecomp v1.1.2 — Conversion fixes and a tidier header

This update improves conversion startup and window behavior, with the same fixes
and header layout on Windows and Linux.

- **Faster preparation in large export folders.** Converting a small selection
  no longer opens every unrelated game executable already covered by an export
  report. Exact ROM identities, conflicting revisions and unknown exports keep
  their overwrite protections.
- **Clearer progress and closing.** The log announces export checking before
  compilation starts. Stop during preparation prevents new conversions; closing
  the app during a batch finishes active conversions, then exits automatically.
- **A tidier header.** Console format sits beside Language. The Windows/Linux
  version label moves below, next to the gold squares. The banner keeps its
  height, with alignment checked across all eight languages and smaller windows.

The Windows recompilation reported as blocked in 1.1.1 has been retested
successfully by the user with this fix. ROM-free regression checks cover scoped
export inspection, revision conflicts, cancellation and shutdown. The verified
knowledge snapshot remains at **1,092 exact cartridge records**; this update
adds no new cartridge qualifications or game-runtime changes.

Download **Retro-Recomp.exe** for Windows or
**Retro-Recomp-1.1.2-linux-x86_64.tar.gz** for Linux. **Check for updates** selects
the matching executable. Existing games do not need regeneration for these
converter-only fixes. Games, settings, downloaded covers and local knowledge
remain in their existing folders.

Linux is built and checked on **Debian 13/glibc 2.41**; other distributions and
ARM64 remain unqualified. The earlier reported Mega Drive slowdown on the
low-power Debian test machine is still a separate, unresolved issue.
These interface and conversion checks do not establish full-game compatibility,
hardware fidelity, physical latency or whole-game framerate.

No ROMs, BIOS, generated games, downloaded covers or private feedback are included.
Notices are embedded. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.1.2/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v1.1.1 — Shared runtime optimizations for Windows and Linux

This release reduces repeated graphics, audio and CPU-scheduling work in the
generated games. Windows and Linux receive the same runtime changes; regenerate
existing games to include them.

- **Lighter graphics processing.** Master System/Game Gear tile rows, NES sprite
  updates and Super Nintendo background decoding avoid repeated calculations.
  All seven console profiles share an optimized Scale2x filter.
- **Less audio overhead.** Sega filtering and mixing, Mega Drive recovery and
  Game Boy/NES output callbacks retain the same samples on the comparison
  tests while doing less host work. Guest audio and console clocks stay active.
- **Mega Drive engine improvements.** Precomputed 68000 preparation plans,
  fewer redundant Z80 scheduler transitions and batched VDP rendering preserve
  live fetch guards, bus transactions and raster events on the tested cases.
- **Native Linux build improvements.** GCC can optimize the 16-bit hardware
  helpers across source files using a private profiling pass. The final build
  still receives the normal validation; training counters are not exported.
- **Clearer documentation.** The README and new
  [performance notes](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.1.1/docs/RUNTIME_PERFORMANCE.md)
  describe the scope, reproducible checks and remaining Linux performance work.

ROM-free comparisons pass on Windows x64 and Debian 13 x86-64: over 30 million
pixel comparisons in the shared optimization corpus, separate SNES rendering
checks, 44,800 NES state/video/audio/bus checkpoints per platform, full audio
schedule tests and Mega Drive CPU/bus/VDP regressions. Both optimized and scalar
paths are checked. These bounded checks establish agreement on the tested
cases, not universal hardware fidelity, full-game compatibility or physical latency.

**The reported Mega Drive slowdown on the low-power Debian test machine remains
unresolved.** Isolated routine speedups are not whole-game framerate gains.
Gameplay, listening and desktop performance tests remain separate. Linux still
targets **Debian 13/glibc 2.41**; other distributions and ARM64 are not qualified.

The verified knowledge snapshot remains at **1,092 exact cartridge records**;
this optimization release adds no new cartridge qualifications. Your games,
settings, cover cache and local knowledge are preserved when updating the app.
Quick states remain tied to their qualified runtime ABI; retain ordinary saves
before regenerating games.

Download **Retro-Recomp.exe** for Windows or
**Retro-Recomp-1.1.1-linux-x86_64.tar.gz** for Linux. **Check for updates** selects
the matching Windows EXE or Linux executable asset. Conversion needs the native
build toolchain; playing generated games does not. See the
[Linux guide](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.1.1/docs/LINUX.md).

No ROMs, BIOS, generated games, downloaded covers or private feedback are included.
Notices are embedded. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.1.1/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v1.1.0 — Windows and Linux, eight languages

RetroRecomp now has a native Linux x86-64 package alongside the Windows app.
Both use the same console implementations, reviewed cover references and
verified compilation knowledge.

- **Native Linux conversion.** First exports for all seven console profiles
  pass their bounded generation checks on Debian 13. Linux games have cover
  launchers, shared menus, controls, saved settings and fallback feedback.
  ARM64, older glibc versions and other distributions remain to be qualified.
- **Eight languages.** English, French, Italian, Spanish, German, Chinese,
  Japanese and Russian in the converter and generated-game menus. F7 cycles
  the game language. Windows retains its original Segoe UI for Latin/Cyrillic;
  compact CJK/Cyrillic game glyphs avoid oversized text.
- **A more flexible interface.** Larger decorative console artwork within the
  original-height banner; the ROM list and log can shrink for smaller screens.
  The redundant platform selector becomes a Windows/Linux version label.
- **Linux drag-and-drop and covers.** Drop files or folders into the app. The
  existing cover cache and reviewed links are shared across platforms. Optional
  Linux API accounts use the desktop keyring, with no plaintext fallback.
- **Manual updates on both systems.** The button selects the matching GitHub
  asset, checks its integrity, replaces the converter and restarts it. Games,
  downloaded covers, settings and local knowledge are preserved.
- **Shared knowledge and cover fixes.** The verified snapshot now contains
  1,092 exact cartridge records, including 65 Neo Geo cartridge/BIOS identities.
  Reviewed front-cover links for Bang Bead and Voltage Fighter Gowcaizer replace
  misleading flyers. ROM-free knowledge remains separate from private feedback.
- **Linux NES optimization.** Lower PPU overhead and profile-guided compilation
  improve the native build while retaining fresh CPU, image and audio checks.

Download **Retro-Recomp.exe** for Windows or the **linux-x86_64.tar.gz** archive
for Linux. The Linux build requires Debian 13/glibc 2.41 compatibility; see the
[Linux guide](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.1.0/docs/LINUX.md).
Conversion requires the native toolchain; playing exported games does not.
Existing exports need regeneration to receive runtime/menu changes.

Compilation checks are bounded and do not establish full-game compatibility,
physical latency or framerate on every machine. Gameplay and display validation
on the target Linux machine remain separate from native/reference agreement.

No ROMs, BIOS, generated games, downloaded covers or private feedback are included.
Notices are embedded. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.1.0/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v1.0.3 — Stronger Neo Geo coverage and corrected covers

This update brings the latest Neo Geo discoveries and reviewed front covers
into the converter, ready for your next generation.

- **More shared knowledge.** Verified hints now cover **1,069 exact cartridge
  revisions**, including **42 Neo Geo cartridge/BIOS identities**. Eight new
  Neo Geo records add about **331 KiB** compressed while preserving every
  earlier record and the existing validation checks.
- **Better Neo Geo coverage.** An additional enhanced-mode route discovers
  banked code missed by the standard routes. On the tested Twinkle Star Sprites
  sequence, the regenerated export drops from 3,195 interpreted 68000
  instructions to zero, with matching reference results.
- **Complete clone archives load correctly.** A self-contained Neo Geo revision
  no longer incorrectly requires a separate parent archive. Split archives
  still check for the components they actually need.
- **Corrected front covers.** The approved Art of Fighting 3 and Rage of the
  Dragons covers replace misleading flyers. Downloads are cached and reused.
  A changed reviewed cover reference makes an automatic-artwork export eligible
  for regeneration; a manually chosen cover keeps priority.

Eight Neo Geo exports pass 49 fresh reference/packed comparisons, MVS/AES quick
states and ordinary-save checks. All eight also pass enhanced-mode comparisons
without observed main or sound CPU fallback. These checks cover retained
gameplay paths, rather than complete playthroughs or physical hardware fidelity.

Download **Retro-Recomp.exe** below, or use **Check for updates** in the app.
Regenerate affected games to receive the new coverage and icons. Updating the
converter preserves games, settings, downloaded covers and your local knowledge.

No ROMs, BIOS, generated games, downloaded covers or private feedback are included.
Notices are embedded. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.0.3/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v1.0.2 — Seven supported consoles, smarter regeneration

**Neo Geo leaves experimental status**, following further gameplay tests.
This release makes everyday conversion more selective and reduces repeated
Neo Geo validation work while keeping checks on the delivered executable.

- **Keep games that are already up to date.** An unchanged converter/runtime,
  ROM, options, BIOS and fallback hints no longer trigger another conversion.
  The existing EXE is checked by SHA-256. Changed inputs or new hints regenerate
  normally; Options can force regeneration, and overwrite protection still works.
- **Convert selected games.** Select one or several ROM rows and use the new
  button; the full-list conversion remains available.
- **Enhanced Neo Geo is on by default.** More virtual 68000 capacity and a higher
  sprite limit help with busy scenes. F5 restores the original limits; saved
  preferences remain respected.
- **F11 switches Neo Geo arcade MVS / console AES with a clean restart.** This
  requires the supported AES firmware in your own selected BIOS archive.
  Each mode keeps separate quick states, ordinary saves and fallback hints.
- **Less repeated work.** Independent checks can run in parallel within the
  batch's resource budget. Every reference route is compared on the final packed
  EXE; the duplicate uncompressed replay is removed. Multiple save checkpoints
  share one continuous run, and unchanged compressed cartridge data is reused
  after verifying its hash. Reference, save, malformed-state and persistence
  checks remain mandatory.
- The README now explains the optional Master System sprite flicker reduction
  and Neo Geo enhancements, with their limits and shortcuts.
- Refreshed verified Neo Geo observations are included in the shared library,
  which retains 1,061 exact identities across the seven consoles.

Download **Retro-Recomp.exe** below, or use **Check for updates**.
Regenerate Neo Geo games to receive F11 and the enhanced default. Old exports
without a freshness receipt are regenerated once; future unchanged exports can
then be skipped. A new export is not a guarantee of zero fallback on every path.

No ROMs, BIOS, generated games, downloaded covers or private feedback are included.
Notices are embedded. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.0.2/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v1.0.1 — Play. Learn. Recompile.

**Your play sessions can now help improve your next export.** This release also
introduces Neo Geo as an **experimental** seventh console profile.

- Games collect small, deduplicated fallback hints in memory and save them when
  you close the game. There are no feedback writes during play. **F12** toggles
  recording; it is enabled by default. A brief message appears in the existing
  game window while hints are saved.
- **Options → console → Import fallback hints** recovers observations from the
  normal export folder or another folder you choose. They remain in the
  converter's local library even if the original game folder is moved or deleted.
  No ROM selection or recompilation is needed to import them.
- The next generation rechecks those hints against the exact game and uses them
  to improve supported native code coverage. Each feedback file is capped at
  about **128 KiB**. This does not automatically fix graphics or hardware issues.
- **Neo Geo MVS Europe is experimental.** It includes shared controls, filters,
  fullscreen, F8/F9, scores and memory-card saves, with a user-selected BIOS.
  Visual artifacts remain under investigation. An optional F5 enhanced mode
  increases virtual CPU capacity and sprite limits.
- The verified shared bank now contains **1,061 exact revisions**, including
  **34 Neo Geo cartridge/BIOS identities**. Private gameplay feedback is kept
  separate from this verified shared snapshot.
- Shared xBR rendering reuses unchanged image regions without changing the
  filter's output. The README adds a transparent illustration of the learning
  cycle and clearly separates the six supported consoles from experimental Neo Geo.

Download **Retro-Recomp.exe** below, or use **Check for updates** in the app.
**Regenerate existing games to receive F12 and the shutdown feedback recorder.**
Updating the converter preserves your games, settings, local knowledge and
downloaded covers.

No ROMs, BIOS, generated games, downloaded covers or private feedback are included.
Notices are embedded in the executable. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/v1.0.1/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v1.0.0 — Super Nintendo standard profile is now supported

**The standard Super Nintendo profile leaves experimental status.** All six
console profiles are supported within their documented cartridge scope.

- Super Nintendo supports ordinary LoROM/HiROM cartridges in PAL/NTSC, quick
  states, battery saves and Super Scope. DSP-1 and CX4 boards are also qualified;
  CX4 device interpretation remains visible. Other enhancement chips and
  extended cartridge layouts require separate integration.
- SNES audio, display modes, sprite rendering, cartridge decoding, DMA/HDMA and
  interrupt handling have been improved and checked on a wider cartridge set.
  Guarded RAM code keeps changing operands live, reducing unnecessary fallback.
- The verified ROM-free bank now includes **1,027 exact revisions**, with
  **44 SNES records**. Repeated sound-CPU references use a lossless compact
  encoding; existing discoveries are preserved and each new game is validated.
- Drag ROMs, ZIPs or folders directly into the converter. Mixed-console batches
  still use automatic detection and the selected parallel conversion count.
- NES native coverage has further guard and memory-window improvements.

Circuit qualification includes eight packed SNES exports, four longer device
routes, fresh-process states and independent authored DSP arithmetic checks.
Native coverage, hardware checks and sampled gameplay remain separate evidence;
complete playthroughs, every cartridge circuit and physical latency are not claimed.

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
**Regenerate SNES and NES exports to receive the runtime improvements.** Updates
preserve games, settings, local knowledge and downloaded covers. Older quick
states with incompatible runtime signatures are rejected without being rewritten.
The next major development target is **Neo Geo**, a larger integration stage.
This release does not include Neo Geo support.

No ROMs, downloaded artwork, generated games, firmware or private settings are
included. Legal notices are inside the executable.

[UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/e522cbde7ca6e7e6eccc0c901389a4178492e6d7/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v0.26.0 — stronger NES recompilation and shared knowledge

- NES recompilation now handles more code executed from RAM and cartridges
  whose active ROM bank changes during rendering. Observed routines use
  protected native bodies with live operands; unknown cases retain visible
  interpreter fallback.
- Fourteen targeted cartridge cases were qualified across the two NES
  development blocks. The eight latest compressed exports have zero
  interpreted cycles on their 24 retained paths, with 86,400 matching
  CPU/memory/frame/audio comparisons. Six NTSC revisions also match a separate
  software oracle on 7,200 scripted frames.
- PAL/NTSC tests extend DMA audio/sprite transfers, pending interrupts/reset
  and save-state continuation. The expanded native matrix passes over
  1.26 million instruction cases; the ROM-free Python suite passes 337 tests.
- The converter bundles verified, ROM-free hints for **991 exact cartridge
  revisions**, including **29 NES records and 759 guarded NES RAM entries**.
  The compressed knowledge snapshot is about 9 MiB. Its other-console records
  are preserved, and new games still undergo their own analysis and validation.
- Interrupted NES discoveries can be reused locally on a retry. Only successful
  qualified observations enter the shared snapshot, and build receipts preserve
  the compiled RAM guards during configuration.

Master System, Game Gear, Game Boy, NES and the Mega Drive standard-cartridge
profile remain supported within their documented scope. **Super Nintendo
remains experimental.** These checks cover retained scenarios, not complete
playthroughs, every cartridge circuit or physical latency.

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
Updates preserve games, settings, local knowledge and downloaded covers.
**Regenerate NES exports to receive these improvements.** Quick states from
older NES runtimes may be incompatible; rejected files are never overwritten.
No ROMs, downloaded artwork, generated games or private settings are included.

Legal notices are included in the EXE. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/e522cbde7ca6e7e6eccc0c901389a4178492e6d7/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v0.25.0 — Mega Drive is now supported

**Mega Drive leaves experimental status. Super Nintendo remains experimental.**
Master System, Game Gear, Game Boy, NES and the Mega Drive standard-cartridge
profile are supported within their documented scope.

- Mega Drive supports PAL/NTSC, three/six-button controllers, quick states,
  SRAM, qualified EEPROM and Sega bank mapping, plus Menacer input.
- A 32-cartridge qualification panel passes its retained scenarios without
  interpreted main or sound CPU instructions. The actual compressed exports
  also pass reference comparisons, state reloads and corrupt-state rejection.
  Five selected routes extend to 36,000 frames.
- Shared Mega Drive rendering, bus, interrupt and instruction handling have
  been refined. Advanced conversion now tests at least 24,000 demo frames to
  discover later execution paths before normal reference validation.
- The converter bundles verified, ROM-free hints for 985 exact cartridge
  revisions across all six consoles, including 82 Mega Drive records. The
  compressed snapshot occupies about 9 MiB; new games still receive their own
  analysis and validation.
- Generated games show their compilation version in **H** help. **F3** adds
  xBR contour smoothing as the last filter, alongside sharp pixels, Scale2x
  and proportional scanlines. Game Boy **F5** switches its palette directly;
  Master System **F5** toggles optional sprite flicker reduction.
- Audio buffering has been refined for Master System, Game Boy and NES to
  reduce avoidable delay while preserving stable sound output.

This qualification covers the documented standard cartridge profile, rather
than every cartridge or a complete playthrough. Native coverage, CPU agreement,
hardware fidelity, gameplay and physical latency remain separate measures.
See [compatibility and evidence](COMPATIBILITY.md) for the scope and remaining work.

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
Updates preserve games, settings, local compilation knowledge and downloaded
covers. Regenerate games to receive the compiler/runtime changes. No ROMs,
downloaded artwork, generated games or private settings are included.

Legal notices are included in the EXE. [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/e522cbde7ca6e7e6eccc0c901389a4178492e6d7/licenses/upx-5.2.1-src.tar.xz).

---

# RetroRecomp v0.24.0 — broader native coverage and smarter cover searches

- Game Boy uses more efficient generated C and reuses byte-identical build
  files, preserving native discovery, optimization and CPU validation. Bank
  boundaries, shared native entry selection and additional guarded RAM helpers
  improve previously failing conversions. Fourteen targeted cartridges now
  pass their checks; thirteen have no fallback on the tested paths.
- Mega Drive learns native instructions at the end of work RAM and tests
  early-start gameplay paths. The latest 20-cartridge batch passes all four
  scenarios per cartridge without main or sound CPU fallback, including
  internal CPU/memory/video/PCM comparisons.
- Cartridge identification accepts additional valid Mega Drive region headers
  and Japanese Super Nintendo header titles, without guessing another game's
  profile or accepting unsupported cartridge hardware.
- Shared cover searches handle articles, punctuation, abbreviations, Roman
  numerals, subtitles and small typos across all six consoles. Sequels, years
  and special editions stay distinct; ambiguous results are not guessed.
- The converter includes 34 reviewed front-cover references and verified,
  ROM-free compilation hints for 954 exact cartridge revisions. The compressed
  knowledge snapshot occupies about 7.4 MiB. No cover images are bundled.
- Game Boy's unused debug layout no longer writes an `imgui.ini` beside games.
  Existing game settings remain in `datas`, as on the other profiles.

**Mega Drive and Super Nintendo remain experimental.** Standard eligible
cartridges are analyzed automatically, with no fixed game allowlist. Broader
native coverage does not certify unusual cartridge hardware, all display/audio
modes or complete gameplay. See [16-bit support and remaining work](CONSOLES_16BIT.md).
Native coverage, CPU agreement, hardware fidelity, gameplay and physical latency
remain separate measures. Game Boy build timings distinguish cold builds from
repeat conversions; the validation scope has not been reduced.

Validation passes 282 ROM-free Python tests, 8,064 authored Mega Drive
instruction/state comparisons, 47,104 Game Boy bank-boundary comparisons,
65,536 native-entry selector checks and 28,277 guarded RAM-helper checks.

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
Updates preserve games, settings, local compilation knowledge and downloaded
covers. Regenerate affected games to receive compiler/runtime changes. No ROMs,
downloaded artwork, generated games or private settings are included.

---

# RetroRecomp v0.23.0 — a new look and stronger conversion support

- New charcoal-and-gold identity, cartridge logo, outlined console artwork
  and refreshed English/French interface. The ROM list has a clear empty state,
  and the log panel includes its own scrollbar.
- Parallel batches keep available workers busy when duplicate inputs are waiting.
- Cartridge headers improve Master System/Game Gear detection, including
  renamed files and ZIP archives.
- Eligible Mega Drive and Super Nintendo cartridges can be analyzed even when
  absent from the regression catalogue. Unsupported cartridge hardware is still
  reported, and both profiles remain experimental.
- The bundled compilation library now includes verified Master System hints
  for 258 exact cartridges, with 338 cartridge identities across all six consoles.
  Reference CPU bus/interrupt fixes and long-path support improve new conversions.
- Game Boy adds guarded native support for a common sprite-DMA helper.
- Twelve reviewed front-cover references improve artwork selection and replace
  known incorrect cached images. Only public links and metadata are bundled.

The Master System qualification scenarios used 7,200 frames each for demo and
scripted play, with strict native and reference comparisons. Native coverage,
CPU agreement, hardware fidelity, gameplay and physical latency remain separate
measures. These checks do not guarantee complete compatibility with every game.

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
Updates preserve your games, settings, compilation library and downloaded covers.
Regenerate a game to receive runtime changes. No ROMs, downloaded artwork,
generated games or private settings are included in this release.

---

# RetroRecomp v0.22.0 — remembered display and 16-bit quick states

- Generated games remember their last display mode and filter, including
  pixel-perfect and aspect-fit fullscreen. Settings remain shared per console.
- F8/F9 quick states now work on qualified Mega Drive and Super Nintendo
  profiles, including after closing the game. Missing loads create no folders.
- The same proportional scanline mask is used across all six consoles.
- Window execution-status text stays in English with either menu language.
- A compact compilation-knowledge library is included in the converter, with
  verified hints for 327 exact cartridge revisions across all six consoles.
  It contains no ROM bytes, artwork or personal settings. New discoveries stay
  local and normal validation remains enabled.
- Broader cartridge checks and guarded RAM execution improve Game Boy, NES and
  16-bit support. Mega Drive now covers 27 qualified revisions and Super Nintendo
  12, including selected PAL revisions. Both 16-bit profiles remain experimental.

234 ROM-free Python tests pass in the development checkout. Fresh-process
quick-state replay matches the uninterrupted image, sound and machine state on
eight tested Mega Drive/SNES games. Display persistence and fractional scanline
geometry are checked separately. These checks do not establish complete gameplay,
independent hardware fidelity or physical latency.

Regenerate games to receive these runtime changes. State compatibility requires
the same ROM, video standard and compatible runtime ABI. See
[state formats and validation](GAME_STATES.md).

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
Updating the converter preserves your existing games, settings and cached artwork.
Original component notices remain embedded; their own licensing terms apply.

---

# RetroRecomp v0.21.0 — saved covers and expanded 16-bit support

## Your artwork, ready for regeneration

Downloaded covers are saved in `datas/BoxArt` beside the converter, separated by
console. Regenerating a game reuses its validated image without another network
request, including after a ROM rename or a change of export folder. Front and
three-quarter versions are retained separately, and existing downloads are reused.
Changing API credentials keeps your artwork. Title-screen and screenshot fallbacks
are retained too. Missing or damaged images use the normal search.

## More 16-bit coverage and smoother audio

Mega Drive now includes twenty-two qualified NTSC revisions and an optional
advanced scan. Both its 68000 and sound Z80, and the Super Nintendo's 65816 and
SPC700, use guarded native paths. Super Nintendo adds four qualified revisions
for six in total, with improvements to interrupt scheduling and audio delivery.
See the [current compatibility limits](CONSOLES_16BIT.md).

Box-art searches prefer Internet front covers by default, with alternate public
hosts and fallback images when a box is unavailable. The SNES audio host now keeps
a reserve suited to the output device and initializes its audio clock from boot.

## Update

Use **Check for updates** or download the single Windows x64 **Retro-Recomp.exe**.
Your games, settings, learning library and downloaded artwork stay local and are
preserved by an update. Regenerate games to receive runtime improvements.
No ROMs, downloaded artwork, generated games or private settings are bundled.
Component notices are embedded; the matching [UPX sources](https://github.com/ArthurReboulSalze/RetroRecomp/blob/e522cbde7ca6e7e6eccc0c901389a4178492e6d7/licenses/upx-5.2.1-src.tar.xz)
remain available in the repository.

Native coverage, agreement with the internal reference, hardware fidelity,
gameplay validation and physical latency remain separate measures. Mega Drive
and Super Nintendo remain experimental; the other four console profiles are supported.

---

# RetroRecomp v0.20.0 — lightguns across more consoles

## Play with the mouse

Mega Drive now supports Menacer aiming in **Menacer 6-Game Cartridge** and
**T2 - The Arcade Game**. Super Nintendo adds **Super Scope 6**. Move the mouse
to aim, left-click to fire, and use **F5** to choose the cross or dot, size and
color. The default red cross has thicker strokes for better visibility.
Original controller-selection and calibration screens remain intact.

T2's gun detection and CPU/audio scheduling have been corrected. Gun input in
all three games has been confirmed by the user after the fix.

## One app, six consoles

The README is shorter and focuses on the multiconsole experience: mixed-folder
batches, compact standalone games and shared menus. Master System, Game Gear
and original Game Boy are supported. NES, Mega Drive and Super Nintendo remain
experimental; the 16-bit profiles accept six qualified Mega Drive revisions
and two Super Nintendo revisions. See the [current game list](CONSOLES_16BIT.md)
and [gun controls](GUNS_16BIT.md). Other gun games are not automatically enabled.
PAL execution and F8/F9 states are still unavailable on the 16-bit profiles.

## Validation

168 ROM-free Python tests and 127 authored native gun checks pass. Each new gun
cartridge passes 3,600-frame demo and scripted-play comparisons with the internal
reference, with zero interpreted main-CPU instructions on those tested paths.
The sound processors remain interpreted. CPU agreement, hardware fidelity,
complete gameplay and physical latency are separate measures; these checks do
not establish complete hardware accuracy or zero latency.

## Update

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
Regenerate the affected games to receive the gun improvements. Updating the
converter preserves existing games and settings. No ROMs, downloaded covers,
generated games, personal settings or compilation library are bundled.
Component notices remain embedded in the EXE; their own licensing terms apply.
The matching [UPX source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/e522cbde7ca6e7e6eccc0c901389a4178492e6d7/licenses/upx-5.2.1-src.tar.xz) is in the repository.

---

# RetroRecomp v0.19.0 — more native 16-bit execution and refined scanlines

## Mega Drive

Sonic the Hedgehog now uses the same instruction-AOT path as Columns,
Golden Axe and Castle of Illusion, preserving the real 68000 PC, stack and
interrupt frames. The earlier Sonic-specific callbacks are no longer used
on this path. After learning four missing ROM entries, demo and scripted-play
checks of 3,600 frames each completed with zero interpreted main-CPU opcodes.
Their complete visible-frame sequences and final CPU, memory and VDP state
match the internal reference. Golden Axe also passes the same full-length
regression check. The sound Z80 remains interpreted.

## Super Nintendo

Super Mario World now has a compiled 65816 operation map for every physical
ROM byte, with live LoROM mapping, real PC/stack control flow, timed operand
reads and register-width handling. Conversion tests learn RAM helpers in
a library scoped to the exact cartridge hash; each native helper verifies
its PC and four live bytes before running. Modified or unknown code keeps
the reported fallback. Games never write this learning library themselves.

The first ROM-only pass reported 372,060 interpreted instructions in demo and
100,750 in play. Learning 130 RAM variants reduced both to zero over the next
two 3,600-frame checks, about 49 million retired instructions per scenario.
Visible-frame sequences, final CPU/memory state and CPU/master/APU clocks
match the internal reference. The earlier reference divergence is resolved
on these tested paths. Authored fixtures pass 16,544 instruction/state/bus
comparisons, including register widths and changed-code guards.
The SPC700 sound processor remains interpreted.

## Scanlines and validation

Mega Drive and SNES scanlines now draw a fine translucent gap for each guest
raster row instead of darkening every other game row. A cached mask follows
the actual display height, including fractional fullscreen scaling and HiDPI;
below 2x, the effect stays off to preserve readability. Framebuffers and guest
timing are unchanged. Numeric presentation checks pass, and both compressed
test exports launch with the filter active without creating files or folders.

Both 16-bit converters compare native and reference execution over the full
requested demo/play length. Missing diagnostics or differences reject the
candidate and preserve the previous export. The memory command also reports
the MD/SNES converter's ROM entries, guarded RAM variants and library size.
162 ROM-free Python tests pass. Native/reference agreement uses shared engine
semantics; independent hardware fidelity, complete gameplay and physical
latency remain separate evidence.

## Scope and update

Mega Drive and SNES remain experimental. Compatibility is still restricted
to the four exact qualified NTSC Mega Drive revisions and the qualified USA
revision of Super Mario World. Other games, PAL execution and F8/F9 states
are not enabled for these profiles; SNES cartridge-save persistence is also
unfinished. SNES conversion needs installed stable Rust >= 1.85.
See [qualified cartridges and evidence](CONSOLES_16BIT.md).

Download the single Windows x64 **Retro-Recomp.exe**, or use **Check for updates**.
Regenerate games to receive the new execution paths and scanlines; updating
the converter preserves existing game exports and settings. No ROMs, downloaded
covers, generated games, settings or personal compilation library are bundled.
Component terms and notices remain in the EXE, including the imported
frameworks' PolyForm Noncommercial licences. The matching
[UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/e522cbde7ca6e7e6eccc0c901389a4178492e6d7/licenses/upx-5.2.1-src.tar.xz) remains in the repository.

# RetroRecomp v0.18.0 — Mega Drive expansion and broader NES support

The Windows converter now includes **six console profiles**. Master System,
Game Gear and original Game Boy remain supported for everyday use. NES,
Mega Drive and Super Nintendo are experimental, with explicit compatibility
limits and separate native, reference-CPU, hardware, gameplay and latency evidence.

## Mega Drive and Super Nintendo

Mega Drive accepts exact qualified NTSC revisions of **Sonic the Hedgehog,
Columns, Golden Axe and Castle of Illusion**. A new instruction-level compiler
for the latter three follows the real 68000 PC, stack and interrupt frames.
Conversion passes learn missing ROM entries and RAM instruction variants;
native RAM code checks every instruction byte before running. Changed or
unknown code uses the reported fallback. Failed reference comparison preserves
the previous export.

With an empty converter library, each of those three games reached zero
interpreted 68000 opcodes in two passes, on demo and scripted-play tests of
3,600 frames each. The complete visible-frame sequences and final CPU/memory/
VDP state matched the internal reference. Cold conversions took about 65–78
seconds per title with two concurrent jobs on the development machine;
these are local measurements, not a speed guarantee. Authored fixtures passed
6,208 instruction/state comparisons, plus stack and modified-RAM guard checks.
The VDP's H32/H40 mode selects the correct 256/320-pixel display width.

The Mega Drive sound Z80 remains interpreted. Sonic retains its earlier
compiler route and reference divergence. The experimental Super Nintendo
profile accepts only the qualified USA revision of **Super Mario World**;
it retains substantial 65816 fallback, interpreted SPC700 sound and reference
divergence. Both profiles share RetroRecomp's menus, controls, filters,
fullscreen, cover icons and compressed exports. PAL and F8/F9 are not enabled
for either profile; persistent SNES cartridge saves are also not implemented.
SNES conversion additionally needs an installed stable Rust toolchain >= 1.85.
See [qualified cartridges, dependencies and evidence](CONSOLES_16BIT.md).

## NES

Native coverage now prepares every physical PRG ROM entry, including
bank-switched cartridges, with dispatch following live mappings and operands
read from the live bus at bank boundaries. RAM execution and unstable mappings
keep their fallback safeguards. Authored NROM/MMC1/UxROM/CNROM/MMC3 checks passed
332,800 instruction cases across NTSC and PAL. Targeted Super Mario Bros. 3,
Mega Man 2 and Mega Man probes reached zero fallback on three 1,800-frame paths.

The NES profile adds selectable PAL timing, persistent F8/F9 quick states and
mouse Zapper input for known gun games, with a configurable red cross by
default. States verify ROM identity, timing, ABI and corruption before loading;
failed loads leave the running game intact. Normal launch/quit and loading a
missing state create no data folder. The full 256 × 240 NES picture remains
visible. See [NES scope and limits](NES.md).

## Controls and update

Key labels and letter defaults follow the active keyboard layout, including
AZERTY, in the Master System, Game Gear, NES and new 16-bit menus. Saved custom
mappings retain their physical key positions; Game Boy already handled this.

Download the standalone Windows x64 **Retro-Recomp.exe**, or use the manual
**Check for updates** button. Regenerate a game to apply runtime changes;
updating the converter preserves existing game executables and settings.
No ROMs, downloaded covers, generated games, settings or personal compilation
library are included. Third-party terms and notices are retained, including
the 16-bit engines' PolyForm Noncommercial licences.

Native/reference agreement is bounded software evidence using shared engine
semantics, not an independent hardware oracle or a full-game playthrough.
Physical latency has not been measured. Gameplay review remains separate.

# RetroRecomp v0.17.0 — improved Sega audio and better box-art icons

Master System and Game Gear exports now use an audio path with shorter
sample-rate conversion staging and a bounded output buffer. It accepts the
Windows device's actual callback period and primes playback to accommodate
PAL/NTSC frame delivery. Pause, restart and state load clear queued sound.
Console clocks, input handling and PSG sound synthesis are unchanged.

ROM-free numeric checks passed for PAL/NTSC timing, stereo separation, filter
response, buffer bounds and callback scheduling. Silent WASAPI output checks
also passed. On the local Alex Kidd cartridge, two 600-frame scenarios kept
identical raw PSG sound, VDP traces and final CPU states before/after the change,
with matching reference CPU states and zero fallback. These are bounded
technical checks; total physical audio latency has not been measured.
See [audio details](AUDIO.md).

**Options → Box art** adds user-configured ScreenScraper, TheGamesDB and IGDB
access. API credentials are stored separately with Windows account protection;
ordinary website accounts alone are not enough for these services. Local
artwork remains first priority, with the public Libretro library as a no-key
fallback. ArcadeItalia is listed for reference; its MAME API does not serve
the current console profiles.

Real three-quarter box images are preferred. When one is unavailable, the
front cover stays flat: no artificial spine or perspective is added. Original
or HD sources are requested when available, and all nine ICO sizes, up to
256 × 256, are rendered directly from the source. Older API thumbnail caches
can be checked again for a better source. Portable Game Boy and NES builds
also locate their bundled licensing notices correctly. See [box-art setup](BOXART.md).

Install the standalone Windows x64 `Retro-Recomp.exe`, or use the manual
**Check for updates** button. **Regenerate a game to apply the new audio path
or icons**; installing the converter does not rewrite existing games.
Master System, Game Gear and original Game Boy remain supported profiles;
NES remains experimental. Authenticated artwork APIs have fixture coverage
but still need live validation with user-supplied developer credentials.
The download contains no ROMs, cover downloads, generated game executables,
settings or personal compilation library. Licensing and upstream attributions
are unchanged.

# RetroRecomp v0.16.0 — broader native NES coverage

The experimental NES profile now compiles every NROM (mapper 0) ROM position
that can begin a complete instruction, including targets not found by scripted
exploration. An instruction crossing `$FFFF` still uses the reported fallback;
bank-switching mappers retain their existing discovery-based compilation. The
upstream NESRecomp checkout is unchanged: RetroRecomp stages a private compiler
adapter during conversion.

On the local Super Mario Bros. cartridge, 32,767 of 32,768 potential CPU ROM
entry positions were compiled. Boot and two scripted input runs of 3,600 frames
each used zero interpreter cycles. The generated game matched the **same
engine's internal interpreter** for 120 boot frames and 600 frames of each
input run; an additional 3,600-frame gameplay comparison also matched. One
private first conversion took about 2 minutes 44 seconds, and the packed Mario
game grew from about 1.33 MB to 2.42 MB. These are measurements of one cartridge
and bounded paths, not proof of complete-game or independent hardware fidelity.
Physical input latency was not measured. The NES profile remains experimental.

NES game windows now show only the game name and `Native code` or `Interpreter
fallback`, matching the compact status used by other profiles. Any ROM, RAM or
other CPU fallback keeps the fallback status visible until the game closes.
Gameplay probes also keep exercising inputs beyond the first 300 frames, and
the in-app fallback footer is shorter. Only Super Mario Bros. was regenerated
locally; other games were not rebuilt for this release.

The Windows x64 download is a standalone `Retro-Recomp.exe`. Existing installs
can use the manual **Check for updates** button. The release contains no ROMs,
covers, generated game executables, settings or personal observation library.
The original RetroRecomp code remains MIT; the NES backend retains its PolyForm
Noncommercial terms and attribution. See the [NES profile](NES.md) and
[third-party notices](../THIRD_PARTY_NOTICES.md).

# RetroRecomp v0.15.0 — faster Game Boy conversion and a cleaner workspace

Original Game Boy is now a supported everyday-use profile rather than an alpha
feature. Deep reference CPU validation is enabled by default, including once
for existing GUI preferences; it can still be disabled under Options → Game Boy
or with `--no-gb-deep-validation`. This changes the depth of CPU checks, not
native ROM discovery or the interpreter fallback policy.

The converter's Options window groups shared export, artwork, batch and
overwrite settings under Common, with separate Master System, Game Gear,
Game Boy and NES tabs for console-specific settings. The Credits and Check for
updates buttons have exchanged places. The ROM list uses the space freed by
removing conversion settings from the main window.

Game Boy now compares matching CPU memory blocks efficiently, builds generated
C code with bounded MSVC parallelism, and runs independent deep comparison
scenarios concurrently. On one local Super Mario Land conversion with a
populated entry library, deep validation took 55.8 seconds; a historical deep
run took about 750 seconds, over 10× longer. Those runs had different cache
and implementation conditions, so this is not a controlled across-game
speedup. An empty-library deep run under the new code took 84.5 seconds.
All three final 3600-frame probes reported zero fallback cycles and the
requested CPU comparisons matched the internal reference. These results do
not establish complete-game compatibility, independent hardware fidelity,
gameplay quality or physical latency. Existing games were not regenerated.
NES remains experimental and Game Boy Color-only cartridges remain unsupported.

# RetroRecomp v0.14.5 — edition names and optional regeneration

Batch conversion now distinguishes different ROM revisions with source-derived
region/revision labels, or stable version A/B labels when the filenames do not
identify the difference. Roman numerals and sequel numbers in titles remain
part of the game name. Identical ROM bytes under different filenames are
reported with the existing game's name; they cannot produce a different game.
The new **Overwrite existing executables** option is on by default. Turning it off
skips already exported games while converting missing ones, including in mixed
console batches. No game was regenerated for this converter change.

The local converter library was audited after a large Master System batch:
6,893,562 bytes in 581 files, but only 101 ROM entries were verified for
reuse, all for one Alex Kidd cartridge (2,631 bytes in a compact JSON pack).
The remaining observations are RAM-related and cannot be shared as verified
ROM entries. The library stays local; no personal paths, ROM-derived code
patterns or conversion histories are bundled into this build.

# RetroRecomp v0.14.4 — concurrent batch conversion (included in v0.14.5)

Mixed-console batches can now convert up to eight different games in parallel.
The GUI and `batch` command default to three concurrent games; choose one for
the previous sequential behavior or adjust the setting for available CPU and
memory. Export names are reserved before builds begin, so editions with the
same title keep separate executables and per-ROM reports. Stopping a batch
allows active conversions to finish without starting more games. Shared
dependency setup is serialized. This changes conversion throughput only;
runtime responsiveness and game validation have not been remeasured.

# RetroRecomp v0.14.3 — clearer update errors (included in v0.14.5)

Connection and firewall failures during the manual update check or download
now show a short English or French message instead of the raw network exception.
HTTP service errors use a separate retry-later message. Download checks and
rollback behavior remain unchanged.

# RetroRecomp v0.14.2 — standalone converter download

The Windows converter is now distributed as one `Retro-Recomp.exe`. Its Credits
window displays the bundled project license and complete third-party notices,
with a link to the matching [UPX 5.2.1 source archive](https://github.com/ArthurReboulSalze/RetroRecomp/blob/e522cbde7ca6e7e6eccc0c901389a4178492e6d7/licenses/upx-5.2.1-src.tar.xz).
The download does not place license folders or source archives beside the EXE.

The manual updater now downloads and verifies that single EXE, replaces the
converter after it closes, and restarts it. Versions through v0.14.1 need one
manual replacement to adopt the new update format. Games and user settings are
preserved. No game executable was regenerated for this packaging change.

# RetroRecomp v0.14.1 — visible upstream credits

The converter now has a **Credits** button. It explains that RetroRecomp
combines several independent console-specific recompilers and runtimes in one
application, credits creator and integrator Arthur Reboul Salze, and links the
upstream repositories used for Master System, Game Gear, Game Boy and NES.
The console list scrolls to accommodate future profiles. Licensing notices
remain available from the same window. The main toolbar also shows the
installed RetroRecomp version beside the Credits and update controls.

The v0.14.0 converter can install this version through its manual **Check for
updates** button. The release includes only the converter and legal notices;
it does not regenerate games or bundle ROMs, covers, settings or game data.
The NES profile remains experimental.

# RetroRecomp v0.14.0 — manual in-app updates

The Windows converter now has a **Check for updates** button. It makes no
update request on startup. A click checks this project's GitHub releases,
including previews, and offers a newer Windows x64 package. On acceptance it
downloads and verifies the ZIP, then uses a temporary helper to replace the
converter after it closes and restart the updated version. A failed file
replacement restores the previous converter. Existing games, preferences,
saved states and compilation memory are left in place. Earlier versions need
one manual installation of v0.14.0 to gain this updater.

The release contains the converter and legal notices only. Master System,
Game Gear and original Game Boy remain the playable profiles; NES remains
experimental. This release does not regenerate any game executables.

# RetroRecomp v0.13.0 — multi-console Windows x64 preview

The Windows converter now includes four profiles in one interface. It accepts
mixed ROM folders, detects recognized formats, and exports games into separate
Master System, Game Gear, Game Boy and Nintendo NES folders. Master System,
Game Gear and original Game Boy are playable; the new NES profile remains
experimental.
Only the converter and legal notices are in the release ZIP: no ROMs, covers,
generated games or personal conversion library are included.

Game Gear keeps the native 160 × 144 LCD crop, 12-bit palette and one-player
controls. Original Game Boy uses a separate SM83 recompiler, DMG presentation
and an optional deep CPU validation mode. Game Boy Color-only cartridges are
unsupported. Generated games are compacted before export. Fallback remains
measured and reported; native coverage alone does not prove CPU, hardware or
gameplay fidelity, nor physical input latency.

An experimental Nintendo NES profile now identifies `.nes` and single-ROM
ZIP cartridges, recompiles observed 6502 paths with pinned NESRecomp, and
exports standalone Windows games under `Games/Nintendo NES`. The converter
keeps ROM-specific entry observations, reports exact native/interpreted CPU
cycles and compares short frame hashes with the same engine's interpreter.
The generated game embeds its ROM and legal notices. Its menu uses the shared
RetroRecomp canvas with two players and the main display shortcuts. NES is
NTSC-only for now; F8/F9 states, broad mapper/gameplay validation and
independent hardware comparison remain open. The NES engine is licensed
PolyForm Noncommercial 1.0.0. Review [third-party notices](../THIRD_PARTY_NOTICES.md)
before redistribution.

# RetroRecomp v0.12.0 — source development build, no release ZIP

Original Game Boy `.gb` and single-ROM ZIP inputs now use a separate pinned
SM83 recompiler and Game Boy runtime. Converted games go into
`Export/Games/Game Boy`, support one player and native 160 × 144 output,
and keep settings and saves lazy in `datas`. The report counts fallback
instructions/cycles without inventing a native percentage. The initial local
Tetris, MBC1 Super Mario Land and battery-backed MBC2 Lazlos' Leap boot tests
ran 120 frames with zero fallback cycles in their final exports; a 30-frame
generated/reference CPU comparison matched for each. Super Mario Land first had 76 fallback cycles; reusing its
observed entry trace removed them on this boot path. Unchanged battery RAM
does not create a data folder on launch/quit. This is not independent hardware
or whole-game validation. This historical source development build was not
packaged as a GitHub release; Game Boy is included in v0.13.0.

Game Boy also seeds short ROM branches and learns from boot plus two scripted
play paths. The default CPU validation keeps a short mandatory boot check;
**Deep Game Boy validation (slow)** optionally adds the much longer per-play
comparisons. Native discovery and coverage tests stay the same in both modes.
Reports now identify validation scope and time spent on each conversion stage.

# RetroRecomp v0.11.0 — source development build, no release ZIP

Game Gear cartridge conversion was first introduced as a console
profile. `.gg` and single-ROM ZIP inputs use Game Gear colors, Start, stereo
port, one-player controls and separate game exports. The original 160 × 144 LCD
view is the only presentation mode. No ROM patch or expanded view is used.
Factory Panic passed targeted
120-frame native/reference checks; whole-game and visual verification remain
open. This historical development build was not published as a GitHub release;
Game Gear is included in v0.13.0.

# RetroRecomp v0.10.17 — Master System for Windows x64

Convert your own Master System ROMs into standalone Windows games. This preview
release brings the supported Sega-mapper backend to a practical, playable
state: add a ROM or a folder, convert, and launch each result directly. The
converter performs more CPU work ahead of time to reduce interpreter fallback
while keeping any fallback use visible.

## What's new since v0.10.4

- Scanline-aware Mode 4 video, PAL/NTSC timing choices and corrected interrupt
  boundaries. A chosen timing is remembered for the exact ROM across converter
  engine updates.
- Mouse Light Phaser support for known gun games, with a configurable reticle
  and optional shooting badges on generated cover icons.
- Two fullscreen sizes, gamepad autofire, and persistent F8/F9 quick states
  for newly generated games.
- Cleaner game folders: normal launch creates no data directory or diagnostic
  log. Settings and states are written when needed; converter learning stays
  in the converter's own library.
- Generated games carry their title, console, required controls and
  RetroRecomp version in standard Windows executable metadata.

## Validation and limits

66 ROM-free Python tests pass. Authored native checks cover CPU-step stopping,
video timing, input and game states. Locally tested titles have reached zero
fallback cycles in specified demo and scripted-play scenarios and passed
native/reference CPU and VDP comparisons. These checks do not establish
whole-game coverage or exact hardware fidelity. Physical input latency and
comparative FPS have not been measured.

The ZIP contains the converter and legal notices only: no ROMs, generated
games, separate box art, settings or compilation library. Git and Visual
Studio C++ Build Tools are needed to convert games; neither Python nor a
development toolchain is needed to play a generated game. See the
[README](https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/README.md),
[compatibility notes](https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/COMPATIBILITY.md)
and [third-party licensing notices](https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/THIRD_PARTY_NOTICES.md).
