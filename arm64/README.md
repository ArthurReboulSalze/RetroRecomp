# ARM64: the bench and the phone's tools

What Retro-Recomp needs to be tried on 64-bit ARM, and nothing a converter or a game uses. What serves every machine (compiler flags,
architecture names, the ARM64 job of the public CI) is in the common code; what belongs to ARM packaging or to a phone stays here.

**Role of every file: development tool.** No stamp hashes this folder, no conversion reads it and no executable embeds it.
`tests/test_arm64_tools.py` checks this, and that no address, account, key, built program or ROM comes in.

## Settings

Nothing of one computer or one phone is written in the scripts. Put it in `arm64/local.sh`, which git ignores, as `export NAME=value` lines.

| Name | What it is | Without it |
|---|---|---|
| `RR_ARM64_USER`, `RR_ARM64_WORK` | the bench's Linux user and folder, outside the repository | user 1000, `~/arm64` |
| `RR_ARM64_PYTHON` | the Python of the x86-64 tree, with Pillow | `python3` |
| `RR_ARM64_REPOSITORY` | the git repository the trees are taken from (from a worktree made on Windows: the main one) | this one |
| `RR_ARM64_SOURCES` | a `.deps` folder checked out on Linux, with the pinned engines; it is only read | asked for |
| `RR_ARM64_FIRMWARE` | a folder of your own BIOS files, shown read-only to the emulated root | none |
| `RR_PHONE`, `RR_PHONE_PORT`, `RR_PHONE_SSH` | `user@address` of the phone's Termux SSH server, by key only; more ssh options (`-o HostKeyAlias=...` when its address changes) | asked for, 8022, none |
| `RR_PHONE_SCREEN`, `RR_PHONE_SCALE`, `RR_PHONE_PACKAGE`, `RR_PHONE_DNS` | the screen's size, how large the window's words and icons are, the icon's package name, the DNS servers | 1280x720, 1.3, `com.retrorecomp.phone`, two public ones |
| `RR_PHONE_OTHER`, `_DISPLAY`, `_FOLDER` | another program of the phone that uses the same display app: its name, its display's process name, its folder with a `joue.sh ferme` that closes it | none |
| `RR_PHONE_OUT` | what is prepared for the phone | `.build/arm64-phone` |
| `RR_ANDROID`, `RR_ANDROID_NDK`, `RR_ANDROID_API` | for the Android app: where its games and libraries are made, Google's NDK (r28c), the oldest Android it starts on | `android` in the bench's folder, `ndk` in it, 29 (Android 10) |
| `RR_ANDROID_LIBS`, `RR_ANDROID_CLASSES`, `RR_ANDROID_ICONS`, `RR_ANDROID_BETA`, `RR_ANDROID_CODE`, `RR_ANDROID_LABEL`, `RR_ANDROID_DEBUG` | for the Android app: `android/build_app.sh` says what each one is | the first two are asked for |
| `RR_ANDROID_TOOLS`, `RR_ANDROID_JAR`, `RR_APK_KEY`, `RR_APK_KEY_PASSWORD`, `RR_PILLOW_PYTHON` | for the icon: `phone/build_app.sh` says what each one is | asked for |

Your own games go in `bench/programs.local.txt` (ignored) and, as files, in the bench's `roms` folder, outside the repository.

## `bench/`: ARM64 on an x86-64 PC

A Debian 13 ARM64 root under QEMU's user emulation, on Debian 13 x86-64 (WSL works; Linux 6.7 or later). Every program there is an ARM64
one, except the compiler, which is the PC's cross gcc of the same version. It proves that a game behaves the same; it says nothing of the
speed, the picture's timing or the latency of a real ARM computer.

| File | What it does |
|---|---|
| `rootfs.sh`, `apt.sh` | make the root, add packages to it |
| `mark_tools.sh`, `ns.sh`, `enter.sh`, `check_root.sh` | enter it, refusing every other x86-64 program as a real ARM computer does |
| `trees.sh` | the source trees at one branch |
| `authored_sms.py`, `authored_z80.py`, `authored_group2.py`, `programs.sh`, `programs.txt` | the authored programs, one or more per machine, and how each is converted |
| `convert.sh`, `run_converter.py`, `share.sh`, `share_msx.py` | a real conversion on either side; the x86-64 one's C compiled for ARM64 |
| `witness.sh`, `witness_sega.py`, `witness_z80.py`, `witness_frames.py`, `picture_digest.inc` | every picture, every sample, memory, counters, saves and states of a run, as digests |
| `compare.py`, `no_flags.py` | the two sides field by field; the controls that show a difference is seen |
| `sega_states.sh`, `selftests.sh`, `suite.sh`, `window_tests.sh`, `platform_checks.sh` | the repository's own checks on either side |
| `engines.sh`, `sweep.py`, `fused.py`, `flag_compare.sh`, `flag_compare.py` | what the ARM64 compiler says of an engine; that a flag change moves no x86-64 game |

As the bench's user, except `enter.sh`, which starts as root and gives its rights up:

```
bash arm64/bench/trees.sh main                                   # once: rootfs.sh as root
bash arm64/bench/programs.sh
bash arm64/bench/convert.sh x64 authzx && bash arm64/bench/witness.sh x64 authzx
bash arm64/bench/enter.sh bash "$PWD/arm64/bench/convert.sh" arm authzx      # root
bash arm64/bench/enter.sh bash "$PWD/arm64/bench/witness.sh" arm authzx      # root
RR_ARM64_WORK=~/arm64 python3 arm64/bench/compare.py authzx
```

## `android/`: converted games as an Android app (beta; for players: [ANDROID.md](../docs/ANDROID.md))

An app that holds no game: the covers of the games in its own folder, as in the PC's front-end, and each game drawn by the phone's graphics chip through SDL2, without Termux and
without X11. A game is one file, read by the app, with its settings and saves in `datas` beside it. It is built from the C of a conversion made
on a PC, unchanged. Nothing here is released, signed for others or offered to players; no ROM and no converted game belongs in it.

| File | What it does |
|---|---|
| `android.sh` | what the scripts share: the NDK, the folders, the number of compilers |
| `build_sdl.sh`, `build_start.sh`, `build_app.sh` | the pinned SDL2 for Android; the starter; the app |
| `build_game.sh` | a converted game's own project built for Android with Google's NDK, by hand; the converter does it by itself (below). What turns the project into a game of the app is in `assets/android/`, which the converter carries |
| `fetch_kit.sh`, `pack_kit.py` | the one archive a computer needs to do the same with its own compiler (`retrorecomp/android_kit.py`): Android's headers and libraries out of its public source repositories, the SDL2 of `build_sdl.sh`, and the terms of each. The same bytes each time |
| `check_link.py`, in `app/` | the app's own network code (`Calls.java`) run on a computer against the converter's: what a computer that was not paired can do, where a file can land. Needs a JDK and org.json |
| `check_saves.py`, in `app/` | the copy of the player's saves (`Saves.java`) run on a computer: there and back, under another title, a file that lies, a full phone, the app killed at each step. Needs a JDK and org.json |
| `check_screens.py`, in `app/` | the app's own first screen (`Games.java`) run and drawn on a computer, with no phone: the list of systems by finger, Back, a controller, the computer's theme and the readability of each, on a phone that is turned, in the eight languages. Needs a JDK and Robolectric |
| `start.c` | starts a game inside the app, or from a shell for a trial |
| `Games.java`, `Wall.java`, `Sheet.java` | the front-end: the machines in a strip, their covers, the panels (a game's actions, the menu, the questions) |
| `Link.java`, `FromPc.java` | the transfer from the computer: the phone's side of `retrorecomp/phone_link.py`; its page and the bar under the covers |
| `Library.java` | the games found, what the PC says of each one, and what belongs to the player: favourites, names, last played, order |
| `Saves.java` | the player's saves in one file, out of the app and back: a zip with a manifest and a digest for each file, read whole before anything is changed |
| `shared.py`, `Shared.java` | what the app takes from the converter as it is: the machines, the words in eight languages, the themes, the font; and the app's own words |
| `AndroidManifest.xml`, `Play.java`, `Clear.java`, `Consoles.java`, `Open.java` | the app; an LCD handheld on the whole screen, or alone over the home screen, where a widget is its sign (`Open.java`: the way from the one to the other); a game's screen, turned or upright, made brighter while a CRT or LCD look darkens the picture (nothing is written in the phone's settings) |
| (in `build_app.sh`) | one line added to SDL's `SDLControllerManager.java`, marked there: only what has a pad's buttons is a pad (`Play.isPad`). A Xiaomi's fingerprint reader says it is a joystick |
| `Bars.java` | the phone's own bars, asked for in the way of Android 10 or of the later ones |
| `Pad.java`, `Console.java`, `Keys.java` | the buttons on the screen, given to the game as a pad, hidden when a real pad is there; each console's own shapes and names; the computers' keyboards and the ColecoVision's keypad |

**The front-end.** A tap plays, a long press opens the game's actions, a slide to the left or to
the right brings the next machine, two fingers make the covers bigger or smaller. A pad or a keyboard has the PC's
buttons: L1 and R1 change the machine, Y opens the actions, Select searches, B goes back. In the app's own folder:

| Path | What it is |
|---|---|
| `Games/<console's folder of the PC>/<game>`, `datas` beside it | the game, one file; its settings and saves. Deleting a game leaves its saves |
| `Cards/<console>/<game>/card.json`, `cover.png`, `console.png` | what the PC knows of it, all optional: `system`, `identity` (the dump's SHA-256), `title`, `year`, `developer`, `gun`, `converted` (milliseconds), `made`, `sha256`, `saves` (how its saves begin), `contract` (what it asks of the app); its cover; an LCD handheld cut out, for the home screen |
| `saves-coming` | there only while a copy of the saves is checked or brought back: what comes, what it replaces, and the list with which an app closed in the middle puts everything back |
| `saves-renamed` | there only while a game takes another title: the same list, for its saves |
| `player.json` | the player's own choices; a game is known there by its machine and its dump's digest, never by a path |

**From the computer to the phone.** The phone fetches. The sync sign of the app opens « My PC » and only then does the phone listen, on the player's own network; the computer
calls it while its window is open and its switch is on. The first time the phone shows a number, typed once in the window (« My phone »); the word the two then share is
said that one time, and proved in every later call (`phone_link.py` has the requests). A phone's version of a game is made on the computer, with the PC's game from one
conversion (`also_build`) or alone (`retrorecomp/android_build.py`: the ordinary conversion again, from the dump, in a folder of its own, then built for Android), and kept
there (`retrorecomp/android_copies.py`): ahead of time, or when it is ticked. Each file is checked by its SHA-256 and put in place of the one before; a game is known by its
dump, so one of the same name goes beside it. The computer's own game is never touched. A game names its saves by the title it was converted under: the same game under another title has them renamed first (`Saves.java`, `follow`). Nothing is encrypted. The twelve machines tried so far are in `android_build.MACHINES`.
Some phones keep a new app from the network until its owner allows it (LineageOS): the app says so.

**The floating stick** (options, « Touch pad », kept for each machine; the cross is the default). It comes where the thumb lands on the left half of
the screen, under the picture when the phone stands upright, above the keyboard when it is out. A direction begins 0.9 mm from its middle, and the
middle follows a thumb that goes further than 3.7 mm: from right to left the thumb travels less than 5 mm, 15 mm on the cross. A game made for a
cross receives eight directions, a machine with a real stick how far it is pushed. A short press gives no direction, so the menus keep the cross.

The menus inside a game are the host kit's own, by finger as everywhere ([HOST_KIT.md](../docs/HOST_KIT.md)). On Android the window options and
« Sync to display » are left out, and a game's own save is also written when its player leaves it for another app.

## `phone/`: a rooted Android phone with Termux and Termux:X11

A trial installation, not a product: the same Linux converter in a private Debian root, its window shown by Termux:X11, its sound by
Termux's PulseAudio. It needs root (Magisk). Installing or starting anything on a phone is its owner's decision, each time.

| File | What it does |
|---|---|
| `make_root.sh`, `helpers.sh`, `source.sh`, `pack.sh` | the phone's root, our three helpers, the converter and its window, the archives |
| `partage.c` | shared memory for the pictures on a kernel without System V memory |
| `prises.c` | keeps a pad's second copy, sent by Android as keys, from acting twice |
| `manette.c`, `labels.py` (in `pad/`) | the pad on the touch screen, beside or under the game: the buttons of its console, given to the game as a real pad's; it goes when a real pad is there. A console missing from its table has none and needs a real pad. `manette picture <console> <width> <height>` draws one. The script makes its words from the program's font |
| `openbox.xml` | the window manager's settings |
| `prepare.sh`, `device/` | the scripts that live on the phone, with the settings above put in; their French names are the installed ones |
| `build_app.sh`, `app/` | the icon of the home screen: its source, our signatures of the few Android classes it uses, the signer |
| `phone.sh`, `install.sh`, `install_games.sh`, `update.sh`, `source_tar.sh` | put files on the phone; refused while its screen is on, or while Retro-Recomp is open. `update.sh` brings a phone to a new version in one go (`device/change.sh` keeps what the player has there) and `update.sh avant` takes the earlier one back |
| `trial.sh`, `trial_pack.py`, `trial.py`, `convert_there.sh`, `open_there.sh` | the bench's runs, a conversion, and the real window on the phone |
| `pc_screen.sh`, `tests/` | the phone's root on a hidden screen of the PC; the scripts, the update and the way back on a simulated phone (`scripts.sh`, `update.sh`, `change.sh`); the pad, two models (`pad_window.sh`, `read_pad.sh`, `arm_filter.sh`, `virtual_pad.py`, `pad_window.py`, `pad_trace.py`, `read_pad.py`); the pad on the screen and the window under fingers, the screen turned and a light-gun game aimed with a finger (`touch_pad.sh`, `touch_pad.py`, `touch_gun.py`, `touch_window.py`, `touch_screen.py`); `xwd.py` |

## Licences and origins

Everything in this folder was written for Retro-Recomp and is under the repository's MIT licence. `app/stubs/` holds signatures written by us
so that the icon compiles without Android's SDK: no Android code. `picture_digest.inc` is our own SHA-256, from the text of FIPS 180-4.

Used, never copied here: Debian packages; QEMU (GPL-2.0), the GNU cross compiler (GPL-3.0 with its runtime exception); R8 (BSD-3-Clause),
aapt2 and apksig (Apache-2.0) from Google's Maven repository; Termux and Termux:X11 (GPL-3.0) and Magisk (GPL-3.0), installed by the
phone's owner from their own projects. A package made for other people would need its own notices: none is made here.
