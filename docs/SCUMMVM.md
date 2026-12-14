# Adventure games (ScummVM)

**Purpose.** "Adventure (ScummVM)" is a category of its own: **emulated, 0 % native code**, and it stays so. There is no
native-code goal, no recompilation plan and no native-share target. What Retro-Recomp adds is the packaging: one simple
executable per game, holding the whole game, to click and play, with its saves and settings in `datas/`, on Windows and Linux.

**Supported (since 1.7.1).** An adventure game made of data files and script bytecode (LucasArts SCUMM, Sierra
SCI, Westwood Kyrandia, Revolution, Coktel and the other engines ScummVM runs) becomes one executable: ScummVM with the
player's own game files appended to it. Nothing is recompiled: ScummVM interprets the game, so the measures of native code and
CPU fidelity do not apply, and none is claimed. Gameplay is validated game by game; physical latency is not measured. What
"supported" means for this category is written [below](#what-supported-means-here).

## What the converter does

One method for every game; no game is named in the code.

1. **Detection by ScummVM itself.** The converter starts ScummVM's detection (a separate program) on the folder the player
   gives. It answers with the game id, the engine, the language, the platform and the edition. A folder that matches several
   editions (for example data shared by several languages) asks the player to choose; the choice is stored in the executable.
2. **One runtime per engine family.** The engine ScummVM reports picks the build family (`retrorecomp/scummvm_build.py`,
   `FAMILY_OF_ENGINE`); an engine missing from the table is its own family.
3. **The pack.** The game's files are appended to a copy of that runtime, byte for byte and uncompressed. The executable reads
   them from inside itself; nothing is extracted. Executables of 1 to 2 GB are normal for CD games.
4. **Name, id and cover.** The executable is named after the detected title, as the other machines name theirs. Its id is a
   digest of the folder's file names and sizes. The cover comes from the converter's cover pipeline, by title (images of the
   game folder first, then the configured sources), and becomes the executable's icon; when nothing is found, the
   converter's own picture is used. A cover the player chooses always wins. The reviewed cover references of the other
   machines (keyed by a ROM file's hash) are not looked up for a game folder.

The window and the `batch` command line share one discovery (`registry.discover_games`): the game folders ScummVM
recognises, and the cartridge files beside them. The files inside a recognised game folder are that game's data and are
never queued as cartridges (a `.bin` of an adventure's data is not a ROM), in the Automatic mode and in the
Adventure (ScummVM) selection alike. A folder that no game is recognised in adds no row, and the window says so when the
detection itself could not run (tools missing, or its build failed).

The detection runtime is built the first time a folder is scanned, in `.deps` beside the converter (the project's `.deps`
when the exe is in `Export/`), and kept. The window says so as soon as that build really starts, in its status line and its
log. The paths of the build come from `retrorecomp/paths.py`, never from a module's own file: a packaged exe runs its modules
from a temporary folder removed when it closes (`PackagedExe` in `tests/test_scummvm_export.py`).

**Archives.** A game folder may be given in a `.zip` (the only archive the converter opens; for CD images see below): the game at its root or in a
sub-folder. ScummVM reads folders, so the ZIP is unpacked into a temporary folder under `.build` to ask what it holds, then
again into the game's build folder to pack it, and both are removed; nothing is written beside the ZIP. The identity is
that of the game folder, so the ZIP and the folder give the same export and the same saves. A ZIP is never unpacked when its
directory shows it cannot be a game (cartridge files, only ROMs, fewer than two files besides notes and pictures, unsafe
names, encryption, more than 8 GB, half its files or more sized in powers of two as chip dumps are), and every machine that
reads a ZIP itself (romsets, disks) is asked first. ScummVM's interactive-fiction engine (Glk) names a story by its extension
alone, so it is never taken from a ZIP. Several games in one
ZIP, or a compression Python cannot read (Deflate64), is an error on the row that says to unpack it. 7z and RAR archives are
not opened, nor a CD image inside a ZIP.

**CD images.** A game's CD may be given as an ISO or as BIN files with their CUE sheet (`retrorecomp/scummvm_disc.py`), and is
taken the way a ZIP is: its files are copied out under `.build` to ask what it holds, then into the game's build folder.
The sectors are read by the disc reader of the PlayStation and PC Engine CD (`psx_disc`), with the long (Joliet) names of
Windows-era discs. Each audio track becomes a WAV file in the game folder, uncompressed (up to some 700 MB more in the
executable), named the way ScummVM looks for it: its own CD code plays the disc's track N+1 when an engine asks for track N,
so CD track 2, the first after the data, is `track1.wav`. A track the disc already holds as a file is not written. A game
whose files are the same as a copied folder has that folder's identity, so the same export and saves.
The machines that have discs are asked first (a PlayStation or PC Engine CD disc is theirs, even when ScummVM knows the
game), and a disc that is nobody's is refused with the reason: unreadable image, or no adventure game recognised. The
`.bin` of a sheet says to convert the sheet. One image is one disc: a game on several CDs is copied into one folder, as
ScummVM asks, and the folder is added. Not read: CHD, CloneCD (`.ccd`), Mac HFS discs, a disc whose first track is audio.

**The pack.** In Options, the page of Adventure (ScummVM) (the list at the top right) has a button (an `OptionKey` of kind `action`, `run_option_action`
of this profile) that makes ahead of time what a first use would: the build tools if they are missing, the pinned sources of
ScummVM, FreeType and SDL, FreeType and SDL built, and the detection runtime. It runs off the window's thread, and it says so
when the pack is already there. The runtime of an engine family is not part of it: the first conversion with that family builds it.

**When a build stops.** A failed download says to check the connection, a failed build says where its log is, and a missing
program says the tools are missing; the raw output of the tools stays in `.deps/scummvm-build/<family>.log`. These sentences are
raised in English and shown in the window's language by `i18n.log_text`.

## Custom settings per game

Retro-Recomp can give one adventure its own settings (docs/HOST_KIT.md D36): it starts the exe with
`RETRO_RECOMP_SETTINGS=<file name>`, looked up in `datas/profiles/` (patch `0005-retrorecomp-game-profiles.patch`; the name test
is the host kit's own, cut from `rrhk_input.c` at build time).

* With a profile, the shared settings (full screen, scaling, aspect, volumes, mute, picture effect, CRT) come from its
  `[Adventure]` section and are written back to it, when the options page or a hotkey changes them and when the game ends. A
  key it lacks takes ScummVM's default. `datas/Retro-Recomp.ini` only takes the menu language, which stays common.
* The game's `datas/games/<Name>-<id>/scummvm.ini` keeps its own lines for those settings: they are noted beside it
  (`scummvm.ini.rr-profile`) for the run and put back afterwards, or at the next start after a run that was killed, so a
  profile's value never reaches the other adventures.
* A profile that is missing or whose name is refused: the common settings, and « Custom settings not found: default settings ».
  One that cannot be written: « Config unavailable », and nothing is written elsewhere. One deleted while the game runs is not
  made again. A valid one says « Custom settings » for three seconds at start. A multiplayer session ignores the variable.
* **Switched in the game (3 December 2026).** The first row of the Retro-Recomp page is « Settings: Shared / This game » (patch
  `0008-retrorecomp-settings-switch-row.patch`; the work is in patch 0005, `rr-profile.c`). The profile's header `[Retro-Recomp.Profile]` has one key,
  `enabled` (exactly 1 is on), written by the game, the front-end and Compiled Games. A game started without the variable looks for
  `datas/profiles/<executable name without .exe>.ini` and uses it when it is enabled; the variable, when set, still wins; with
  `RETRO_RECOMP_SETTINGS_SHARED` it uses the base file. On: the profile is made from the values in use (the host kit's own first copy,
  cut from `rrhk_profile_switch.inc` like the name test) and used; off: `enabled=0`, the profile kept, the base file's values back.
  Both act at once and close the options; a key the profile lacks stays until the next start. No row to use in a multiplayer session.
  Tested without ScummVM (`tests/test_scummvm_export.py`, `SettingsSwitchInGame`: rr-profile.c compiled from the patch and driven).
* Without the variable nothing changes. Checked on 28 November 2026 with Monkey Island on a private desktop, no sound: the three
  ini files equal, byte for byte, those of a runtime without the patch; with a profile, `Retro-Recomp.ini` unchanged through a
  hotkey, the options page and ScummVM's own dialog, with an accented and Japanese profile name, read-only, missing, refused,
  session and killed runs.

**The menus.** `0003-retrorecomp-theme-colours.patch` recolours ScummVM's default theme (`scummremastered`) in the colours of the
converter (`retrorecomp/branding.py`), dark and gold. ScummVM's theme engine applies to its whole interface and cannot be limited to
some tabs, so every menu of the game takes these colours. Only the palette, the colours written in the theme and those of four check
box and radio button icons change: no font, layout or file is added. The sources carry the theme already zipped, so
`scummvm_build._pack_theme` makes that zip again from the patched folder, with the same 53 members. The ScummVM logo of the main
menu and the red pointer stay as they are. Checked with the real dialogs on Sam & Max, 8 November 2026: main menu, Audio, keys,
Retro-Recomp, Help and Load pages, and an open list.

**A build folder belongs to one configuration.** `_configure` records the CMake command and the compilers it resolved in
`build/.retrorecomp-configure`, and removes a folder made any other way. Without that, a bare `clang` that resolves to another
folder makes CMake delete its cache and go on without the `-D` values of its command line: `SDL2_DIR` is lost and
`find_package(SDL2)` stops the build. Sam & Max met this in the packaged exe on 8 November 2026.

## The exported game

Started with no argument, `<Game>.exe` runs its game. Next to it, `datas/` has the same structure as for every machine:
`datas/Retro-Recomp.ini` (common settings) and `datas/games/<Game>-<id>/` (ScummVM's configuration of the game, its log and its
saves). Nothing is written anywhere else.

* **Menu**: **Ctrl+F2** opens the options dialog on the Retro-Recomp page and **Ctrl+F1** on its Help tab, from anywhere in a game, as
  F2 and F1 do on the other machines; Ctrl+F5, or Start on a pad, opens ScummVM's own menu (save, load, options, quit) as in every
  ScummVM. A message "Help: Ctrl+F1 · Menu: Ctrl+F2" (menu language, Retro-Recomp's dark and gold colours) is shown over the game for
  three seconds as soon as the game is running. Alt+Enter switches to full screen, Ctrl+U mutes, Ctrl+Z or Alt+F4 quits on Windows (Ctrl+Q on Linux). **Ctrl+F4** switches
  full screen with integer (pixel-perfect) scaling on and off, and **Ctrl+F3** walks the looks of the host kit's F3, in its order
  (patch 0009, Arthur's of 6 December 2026): sharp pixels, Scale2x, HQ2x, light scanlines, strong scanlines, then CRT flat and CRT
  curved in each style (light, soft, sharp, arcade: patch 0010, Arthur's order of 7 December 2026), a CRT look setting its style; the Retro-Recomp page's CRT style list is in the same order. The first three are ScummVM's own software scalers (no OpenGL); the scanlines and
  the CRT looks are the host kit's (see "The CRT looks" below), drawn from the finished picture, never over the menus. Both are remembered. The plain host shortcuts of the other machines (F1 to F4, F8, F9, Tab, backquote)
  do not exist here (the Ctrl+ keys above stand in for them): F1 to F12, Esc and Tab belong to the games, and typing reaches text parsers.
* **Languages**: the five game-menu languages (English, French, Italian, Spanish, German). The interface language of
  `datas/Retro-Recomp.ini` sets ScummVM's menu language at every start; another value gives English. The game's own language
  comes from its data and is never changed.
* **Retro-Recomp page**: the in-game options (Ctrl+F5, then Options) have a "Retro-Recomp" tab in place of ScummVM's empty
  "Backend" tab: the menu language (the five languages, from the next start), full screen, scaling, keep the aspect ratio,
  the screen effect and the CRT style, the music, effects and speech volumes, "mute all", and a "Keys and pad..." button that opens
  ScummVM's keymaps tab. The **screen effect** row (patch 0006) offers the effects Ctrl+F3 goes through (the CRT looks once each, their style on the next row), with the same names and order, applied
  when the page is confirmed and kept the same way (custom settings included); Ctrl+F3 pressed while the page is open moves the row.
  The CRT style is greyed unless a CRT effect is chosen. The scaling list is in the menus' language (ScummVM's own translations). A "Help" tab
  ("Aide", "Hilfe", "Ayuda", "Aiuto") lists the shortcuts. The values are ScummVM's own keys (`fullscreen`, `stretch_mode`,
  `aspect_ratio`, `scaler`, `scale_factor`, the volumes and `mute`). When a run ends they are copied to `datas/Retro-Recomp.ini` (section `[Adventure]`, and `[Interface]` for the
  language) and applied again at the start of every adventure executable of the folder, so a choice made in one game holds for all
  of them. Screenshots go to `datas/games/<Game>-<id>/screenshots`. The host kit's own overlay (F1 menu, F2 mapping, the F3
  graphics page, F12, pause, GLSL shaders) is not wired: the host F-keys belong to the games.
* **Errors**: an executable never opens a window of the system. A fatal error of ScummVM or of the game's engine ("Error running game",
  missing data) is written to `scummvm.log` and the program ends with exit code 1; a crash, an abort or an uncaught exception
  writes one line to `crash.log` beside it. ScummVM's launcher never appears: the program ends with its game. Dialogs the engines
  draw inside the game window (saving, loading, the game's own prompts) stay.
* **Music**: without an MT-32 ROM, the default AdLib or General MIDI music, with no error.
* **Pad**: the left stick moves the pointer, A clicks, B right-clicks, Start opens the menu (ScummVM's defaults, editable in its
  options). A pad plugged in after the start is taken as soon as it appears, one unplugged and plugged in again works again, and a
  second pad takes over when the first one goes (patch 0004; checked with SDL's virtual controllers, see "Pause and pads").
* **Pause**: when the window loses the focus or is minimized the game stops and goes on when the window is back. The wait is in the poll
  of the events and in the delays of the **main thread only** (the thread of the first poll; another thread that delays, an engine's
  worker, carries on, and the timer thread never waits), so every engine that polls or delays stops. The sounds already playing are paused
  (not if the engine's own menu had paused them). The engine itself is **not** paused (pausing it at start crashed Lure, which is not understood yet): `getMillis` and the timer thread go on.
  The play time the engine reports is put back as it was when the wait began (`getTotalPlayTime` / `setTotalPlayTime`), so what reads it does
  not see the absence: SCI's `GetTime` and the saves' play time (checked on Leisure Suit Larry 7: after about 10 seconds away the play
  time had advanced only by the seconds played, 8616 to 13090 ms instead of about 26,000). SCUMM advances per loop and has no jump. **Known
  limit:** an engine that counts time by the clock itself, Kyra's timers for one, still sees the whole absence on its return; that needs a
  local engine pause, which first needs the Lure crash understood. The other engines were not examined one by one.
  While waiting, one pass over the whole event queue (`SDL_FilterEvents`) notes a focus gained, a window close and a quit and drops mouse,
  wheel, pad buttons and axes and the pointer's ENTER and LEAVE (SDL posts a pair at every visit and never merges them), so nothing the
  player does over the window can hide the events that end the wait (checked: 600 motion events, then 100 ENTER/LEAVE pairs twice while
  away, then focus back; a window close while away ended the run, a quit too).
* **Direct3D 11**: every adventure exe on Windows now asks SDL for Direct3D 11 first, looks off included (as the other machines' exes do);
  a `SDL_RENDER_DRIVER` set by the player wins, and SDL goes on to its other renderers if Direct3D 11 can not be made. Before, SDL's own
  order chose (Direct3D 9 on the PC that made the checks).

## The CRT looks, pause and pads (patch 0004)

`0004-retrorecomp-crt-looks.patch` gives the adventure exes the host kit's CRT looks. The look is **off by default**; Ctrl+F3 reaches
**CRT flat** and **CRT curved** (as does the page's screen effect row), and the Retro-Recomp page has a **CRT style** row (light, soft, sharp, arcade; light comes from `0007-retrorecomp-crt-light.patch`: the kit's names and numbers,
`native/scanlines.h`, kept as `rr_crt` and `rr_crt_style` in the `[Adventure]` section of `datas/Retro-Recomp.ini`). There are no LCD
looks: no adventure game was made for a handheld LCD.

* **One source.** The look code is the kit's own: `native/scanlines.h`, `native/scanline_sdl.h`, `native/hostkit/shell/rrhk_crts.inc` and
  `rrhk_crt_shader.inc` are put beside the patched ScummVM at build time (`scummvm_build.copy_kit`, into
  `backends/graphics/surfacesdl/rr-crt/kit/`, never into the repository) and a small C file of the patch (`rr-crt.c`) includes them. The
  patch carries no copy of the look code. CRTS (Timothy Lottes, Unlicense) is in the exes' notices.
* **Stages.** As in the kit: on Windows the graphics card draws the look by Direct3D 11 (the exes ask for Direct3D 11 first, as the
  other machines' exes do; a `SDL_RENDER_DRIVER` of the player wins), on Linux by OpenGL; when that pass is not available or fails
  (a CPU rasterizer, a refused shader, another renderer) the stage-1 look is drawn with SDL's renderer only, and when SDL's software
  renderer is in use the look is flat. Nothing else changes: the menus and the options never get the look (it is drawn only while the
  game's own picture is shown), the cursor is part of the picture and gets it, and a look on keeps ScummVM's "normal" software
  scaler (HQ2x and Scale2x are not combined with a look).
* **Beams are the game's real rows.** ScummVM stretches a 320x200 game to 240 rows by the CPU when the aspect ratio is kept. The look takes the
  200 rows back from that picture and shows them in the 4:3 rectangle, so 320x200 games have 200 beams and a 640x480 game 480 lines
  (above the kit's 300-line limit, the look has no dark gaps there, as on the other machines).
* **Pause and pads.** The focus pause is in the SDL events and in the polls of the main thread (no timer thread). Pads were already
  opened when plugged in at the index in `joystick_num`; now a pad is also taken when none is in use, and when the pad in use is
  unplugged another one that is still plugged in is opened. Checked with SDL's virtual controllers (`SDL_JoystickAttachVirtual`).
* **Checks that open no window.** `RR_TEST_SCRIPT` has the steps `rshot` (a readback of the renderer's frame, `render-NNN.bmp`: the
  CPU screenshots of `shot` and Alt+S do not show a look, which lives in the renderer), `effect`, `crtstyle N`, `report`, `focus 0|1`,
  `padplug`, `padunplug`, `padaxis`; `RR_TEST_HIDDEN_WINDOW` creates the window hidden (Direct3D 11 runs on it, nothing is shown);
  `RR_TEST_CRT_PASS=0` skips the graphics card's pass and `=fail` makes it fail once, as a refused shader.

## The audio decoders

The runtime of every engine family (not the detection runtime, which plays nothing) decodes **Ogg Vorbis, FLAC and MP3**: CD tracks that
a collection keeps as `.ogg` or `.flac` files, speech and music that a game stores compressed (Sam & Max's `MONSTER.SOG`), MP3 rips.
`scummvm_build` builds the libraries once, static, into `.deps/scummvm-build/codecs-install`: libogg 1.3.5, libvorbis 1.3.7 and libFLAC 1.4.3
(CMake, the library only: no flac programs, no Ogg container in libFLAC) from their pinned tags, libmad 0.15.1b from its pinned tarball
(size and SHA-256 checked, compiled file by file with its own configuration; its autotools are not run). They are BSD-3-Clause, except
libmad (GPL-2.0-or-later: fine inside the GPL-3 runtime, never in MIT code); the notices travel with every executable
([licenses/audio-decoders.md](../licenses/audio-decoders.md)) and the source archive holds their sources. The ScummVM pack button builds them
with the rest. Their include and library folders are given to ScummVM's generated CMake as flags (no pkg-config), and the libraries are
named once more at the end of the link line in the order a static link needs.

**libmad's known reports, fixed.** libmad 0.15.1b, the last release, has three reports of 2017, found with crafted MP3 files (memory
over-reads and writes, assertion failures): CVE-2017-8374 (`mad_bit_skip`, `bit.c`), CVE-2017-8373 and CVE-2017-8372 (`mad_layer_III`,
`layer3.c`). Since 28 November 2026 (Arthur's yes) the decoder carries Debian's two fixes of DSA-4192-1 / DLA-1380-1 (libmad
0.15.1b-8+deb9u1): `md_size.diff` checks that the main data of a Layer III frame fits the buffer, and `length-check.patch` checks the
size before every read in `bit.c`, `frame.c`, `layer12.c` and `layer3.c`. They are kept byte for byte in `native/scummvm/libmad/`, pinned
by size and SHA-256 (`scummvm_build.LIBMAD_PATCHES`, listed in [licenses/audio-decoders.md](../licenses/audio-decoders.md)), and applied
exactly (no fuzz) to a copy of the checked tarball's sources; the unpacked tarball itself is never changed. A test without any ROM
(`tests/test_scummvm_export.py`, `LibmadSecurityPatches`) compiles libmad with and without them and decodes authored MP3 frames (Layer I
with sound, Layer II and III, and a frame asking for a reservoir the stream does not have): the samples and the errors are the same.

Not decoded: MPEG-2 video (Broken Sword's cutscenes), Theora, AAC, Musepack, A52, speech synthesis: a game that needs them says so
inside its window, as before. Checks that need no window and make no sound: `SDL_AUDIODRIVER=dummy` and `RR_TEST_AUDIO_DUMP=<file>` (patch 0004 writes what the mixer
produced, raw 16-bit stereo, the rate said in the log). Measured on 27 November 2026 with a control runtime built exactly as the SCUMM family
but without the decoders (what 1.10.0 had), 41 seconds of the start of each game: **Sam & Max Hit the Road** (`MONSTER.SOG`, speech and
music in Ogg Vorbis): 21 seconds with sound, loudest second RMS 4833 of 32767, against 0 seconds; **The Secret of Monkey Island** (CD edition,
its CD tracks as `track*.ogg`): 35 seconds with sound, RMS 5363, against 0. FLAC and MP3 have no game in the panel: their decoders are linked
(the log's feature line says `Vorbis FLAC MP3`) and nothing more is claimed of them.

## Licences

ScummVM is under the GNU General Public License version 3 or later. Retro-Recomp's patch of it lives in
[native/scummvm](../native/scummvm/README.md) under the same licence, separate from Retro-Recomp's own MIT code; ScummVM and
FreeType themselves are fetched at build time at the pins of [UPSTREAMS.md](UPSTREAMS.md). Every executable carries the GPL text
and a written offer of the corresponding source ([licenses/scummvm.md](../licenses/scummvm.md)); each release publishes that source
as an archive. The game files are the player's own and stay private: an executable that holds them is not to be shared.

## What "supported" means here

[STANDARDS.md](STANDARDS.md) asks for written criteria for "supported". The matrix of [QUALIFICATION.md](QUALIFICATION.md) (native code, CPU and
hardware fidelity, gates G1 to G16) is made for recompiled machines and does not apply to an emulated category, so these are the criteria of this one.
Adventure (ScummVM) is supported since 1.7.1, on the owner's decision of 7 November 2026, when all of the following hold:

1. **Detection is ScummVM's own.** A folder is accepted only when ScummVM's detection names its game; the engine picks one build family; several
   editions ask the player to choose; no game is named in the code, and a folder ScummVM does not recognise is refused with the reason.
2. **The packaging has been played.** The owner played ten executables of the prototype (ten games of eight engine families, from 55 MB to
   2.1 GB) on 6 November 2026, and played the executable the converter made of Lure of the Temptress several times on 7 November 2026, with the options
   page, the keys and the picture effects. That is a play trial, not a measurement: nothing is claimed beyond what was played, and which games run is
   ScummVM's own compatibility, not a list kept here.
3. **Windows is built and Linux is witnessed.** The runtimes are built by the converter from the pinned sources with its own tools; on a Debian 13 PC one
   small game (Lure of the Temptress) was converted by the packaged converter and started from its executable, alone, offscreen, with an empty home folder
   (6 November 2026). No other engine family has been run on Linux.
4. **No window of the system, no launcher.** An error is written to `scummvm.log`, a crash to `crash.log`, and the program ends; nothing is
   written outside `datas/` (checked on an empty home folder and on the Windows profile).
5. **The settings page exists and holds.** The Retro-Recomp page and its Help in the game's options (Ctrl+F2, Ctrl+F1), the picture effects and the
   pixel-perfect full screen (Ctrl+F3, Ctrl+F4), and the settings shared through `datas/Retro-Recomp.ini`, in the five game-menu languages.
6. **The licence is kept.** ScummVM and Retro-Recomp's patch of it stay GPL, apart from the MIT converter; every executable carries the GPL text and the
   written offer of the corresponding source, and each release publishes that source.
7. **The report says what it is.** "Emulated, 0 % native", no CPU, no native share, never presented as a gap or a goal; the five measures stay separate
   and only the game's play, as far as it was played, is a statement.

It does **not** mean: a list of compatible games, a native share, CPU or hardware fidelity, a measured latency, or that every game ScummVM can run
works in an executable (an engine whose family is not built here, a game that needs a decoder this build does not have, or data ScummVM does not
recognise is refused or does not start). The known limits below stay in force.

## Limits

* Linux is witnessed on one small game only (see the evidence below): no big game and no other engine family has been built or run there.
  The runtime is built with the system's GCC; it links the C and C++ runtime libraries dynamically, so an exe needs the libstdc++ of the
  distribution that runs it.
* Ogg Vorbis, FLAC and MP3 are decoded (libogg, libvorbis, libFLAC and libmad, built static by `scummvm_build` at the pins of `docs/UPSTREAMS.md`; see "The audio decoders"). No MPEG-2 video (libmpeg2), no Theora, no AAC, no speech synthesis: a game that needs one of these shows ScummVM's own message inside its window (Broken Sword's cutscenes are MPEG-2).
* A folder ScummVM does not recognise (a renamed file, a missing file) is refused with the reason.
* CD images: checked on 28 November 2026 with Monkey Island on an ISO written by Windows (IMAPI2, Joliet) and on a BIN/CUE
  made from it with two authored audio tracks: the game's files inside the executable are those of the folder, byte for byte.
  The CD music itself has not been heard from a real mixed-mode disc, and no such executable has been played.
* No splash. No LCD looks (adventure games have no handheld LCD).
* No [multiplayer](MULTIPLAYER.md): an adventure has one player.

## Evidence so far

Linux witness of 6 November 2026 (a Debian 13 PC, GCC 14.2, the tree of the branch merged with main): the converter built the
detection runtime and the Lure runtime with the system's GCC, CMake and Ninja, the pinned static SDL and the fetched FreeType, detected
the folder of Lure of the Temptress (4.4 MB, DOS/French) and wrote a 40 MB executable. Started alone in an empty folder, offscreen
(dummy video and audio drivers, hard kill after 25 s), with an empty `HOME`: it read the game from inside itself, created only `datas/`
beside itself (`Retro-Recomp.ini`, `games/<Game>-<id>/` with its config, log and `saves/`), logged the game start without a warning
about missing GUI files, and left the home folder empty. This witnesses the packaging on Linux for one small game and one engine; it
does not play the game, and it is not a qualification.

Prototype of 6 November 2026 (ScummVM v2026.4.0 and Retro-Recomp's patch): ten games of eight engine families, from 55 MB to
2.1 GB, ran from their own executable, offscreen, with nothing extracted and nothing written outside `datas/`; an authored test
covers the pack's file semantics (negative and end-relative seeks). The owner played the ten executables on 6 November 2026
("ça marche parfaitement"). This is a play trial of prototypes, not a qualification.
