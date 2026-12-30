# Bundles (« Coffret »)

A bundle is one executable that holds several games of one small machine, already converted and checked, with a small launcher
in front of them. It opens on a screen of the games' covers, the last game played selected; the same screen, from the « Switch
game » tile of the F2 menu, ends the running game and starts another one of the bundle. Players asked for it as « one exe with a group of games, like a multi-cart » (feedback register R24, December 2026).
The plan and the decisions are Arthur's (6 December 2026, way C of the plan U16; resumed 24 December 2026 for the very small
machines).

Status: in development, in no release yet. SG-1000, ColecoVision, Commodore 64 and ZX Spectrum. A machine
joins once every file its games keep per game was checked (`bundle_home`, below). A bundle is made from the window or the command
line; the front-end does not show bundles yet.

## What a bundle is

```
[launcher][game 1's executable][game 2's executable]...[covers][manifest][footer]
```

- **The games are stored byte for byte**: each one is the executable its conversion published and replayed, proved by its
  receipt (`export_receipt.sha256`) when the batch wrote one, else by its replay chain: the program the conversion replayed
  (`packed_candidate_sha256`) and the identity trailer appended to it name the published bytes
  (`freshness.published_was_replayed`; the SG-1000 and the ColecoVision record no run feedback, so their reports carry no
  receipt). A failed validation never goes in. Nothing is converted or rebuilt to make a bundle, so no stamp moves: each game
  keeps its stamps, its report, its interpreter fallback counts per CPU and per device, its simulation identity and its
  multiplayer checks. The single executables stay where they are: the games are copied, never moved.
- **The covers** follow the games, in their order: for each game that has one, a small BMP (24 bits, at most 240 x 336 pixels,
  its own proportions, 256 KiB at most) that SDL reads without an image library. It is made when the bundle is assembled, from
  the box art the game's conversion embedded, else from the game's own icon (a cover applied since is in the icon only); a game
  with neither has none and the screen draws a label (the machine's name and the title). A changed cover makes the bundle damaged
  for `--bundle-check` and the assembly's check; at a start the launcher only leaves it out (the label is drawn).
- **The manifest** (JSON, schema 2, `retrorecomp/bundle_format.py`) names the bundle, its machine, its target and its folder, the
  launcher's size, SHA-256 and stamp, and for each game its title, file name, place, size and SHA-256, its cover's place, size and
  SHA-256 when it has one, with the fields of its report the freshness check and the lists need (`GAME_REPORT_KEYS`; never the
  path of a picture on the player's PC). A game is named by its dump's SHA-256. Schema 1 (no covers) was in no release.
- **The footer** is 64 bytes at the very end: SHA-256 of the manifest, its offset and size, the number of games, the format
  version (1) and the magic `RRBUNDL1`. Every offset counts from the start of the file, the launcher's size included: changing
  the launcher (its icon) rewrites the manifest and the footer. Two small reads find the manifest without running anything.
- **A bundle is never one game**: it never ends with a game's identity trailer, it carries several games' markers, and the
  batch and Compiled Games never take it for a game's export, even where an old report names its file
  (`batch._export_records`, `compiled_games`).

One machine per bundle, two games at least, never the same dump twice, all in the folder of the machine's games (the bundle is
written there, beside them). A stored game's file name has at most 200 bytes of UTF-8 and is none of the names the bundle's
folder keeps for itself (`bundle_format.RESERVED`).

## How it plays

The launcher (`native/bundle/bundle_launcher.c`, no window of its own) reads its manifest, chooses the game (the one asked with
`--bundle-game <id>`, else the last game played, else the first), writes it once into `datas/bundles/<folder>/<its own file
name>` (checked against its SHA-256; a copy that differs is written again), each cover into `covers/<id>.bmp` there (the same
way), and starts the game with these variables:

| Variable | Value |
|---|---|
| `RETRO_RECOMP_HOME` | the bundle's folder: the game uses its `datas` (settings, custom settings, saves, quick states, save slots) |
| `RETRO_RECOMP_BUNDLE` | the menu file the launcher writes: `RRBUNDLE-MENU 1`, the bundle's name, then `<id>\t<title>` per game |
| `RETRO_RECOMP_BUNDLE_GAME` | the running game's id |
| `RETRO_RECOMP_BUNDLE_START` | `1` on the first game of a start the player made (no `--bundle-game`): the screen of covers opens |
| `RETRO_RECOMP_BUNDLE_RAISE` | `1` on a game started after a switch: its window comes to the front once |
| `RETRO_RECOMP_BUNDLE_LAUNCHER` | the launcher's process id (on Windows, the game that ends for a switch lets it take the foreground) |

The kit reads `START` and `RAISE` once and takes them out of its environment, so a game that starts itself again (a machine
changing mode) does not take them for its own.

Because the stored game keeps its own file name and takes the bundle's folder as its home, **its saves are those of the same
game converted alone**, placed beside the bundle: a player goes from the single executable to the bundle and back without losing
a game. Every other argument goes to the game unchanged (`--headless` and the replay options compare a stored game with its
single executable).

- **One launcher per bundle folder at a time.** A second start while the bundle is open goes away quietly (exit 94): the first
  start shows its game.
- **The game ends with the launcher.** On Windows the game runs in a job closed with the launcher, and the launcher waits until
  no process of the game is left (a machine that starts itself again stays in it). On Linux the game gets a SIGTERM when the
  launcher dies, and the launcher passes on SIGTERM, SIGINT and SIGHUP.
- **A drive's root** is a folder like any other (`E:\`, `/`).

**The screen of covers** (`native/hostkit/shell/rrhk_bundle.inc`, Arthur's preview of 24 December 2026) is drawn on the kit's
panel over the darkened game: the covers in a row, the selected one large in the middle with its name under it, its neighbours
smaller and dimmed; dots under them up to ten games, a counter (« 7 / 20 ») beyond; one row of keys, the pad's words when player 1
has a pad. Left and Right (Up and Down too) move from game to game and stop at the first and the last, as the arrows show; Page Up
and Page Down move by five, Home and End go to the ends. Enter and A act when they are let go. It is offered on a game started by a
bundle only: never in a multiplayer match, a hidden-window test run or an unattended run.

- **At the start** it opens by itself once the window is open, on the last game played, which is the game the launcher started;
  the game behind does not go on until the player chooses (a machine that runs its own loop, as the SG-1000 and the ColecoVision,
  has drawn its first frame). Nothing else of the game's menus acts meanwhile, nor under the « Quit? » asked from there: no function
  key, no pad combination, no quick save; F4 and the window's close do. Enter on the game shown plays it; Enter on another switches; Esc and B ask « Quit? », whose No
  comes back to the covers.
- **From F2**, the « Switch game » tile, just before Restart, opens it on the running game, marked « (playing) »; Enter on another
  game switches; Enter on the running one, Esc and B come back to the tiles.

A switch writes the chosen id beside the menu file (`menu.txt.choice`) and ends the game the normal way, as Quit's Yes does
(cartridge save written, « Resume last session » kept; a last session still waiting to load at the start is left as it is). Custom
settings asked for the first game (`RETRO_RECOMP_SETTINGS`) are not carried to the next one. A choice that cannot be written is
said on the screen, which stays.

**The window after a switch.** The new game is a new process, and a desktop may keep a window of a process the player did not just
use behind the others.
- On Windows, a right given to another process is lost at the player's next input that is not its own, so the choice is made
  when Enter or A is let go. The game the player leaves, which still has the foreground, then lets the launcher take it on
  (`AllowSetForegroundWindow`), and once more just before its window closes; the launcher lets the new game do so as soon as it has begun,
  and the new game brings its window to the front once it is shown (`SDL_RaiseWindow`). Each refusal is written in the log. No
  simulated keys, no attached input, no always-on-top. Full screen takes the same way.
- On Linux the new game raises its window once (`SDL_RaiseWindow`). On X11 that is a raise and a `_NET_ACTIVE_WINDOW` request with
  SDL's own user time, which a window manager that prevents focus stealing may refuse. On Wayland SDL 2.32 asks for activation
  without an input serial, which compositors usually ignore; SDL does use an `XDG_ACTIVATION_TOKEN` given to the new game, but
  getting one from the game the player leaves needs protocol code of our own (not done: the window may come up behind).

`--bundle-check` checks the manifest, the launcher and every stored game and prints one line per game, starting nothing.
The launcher's own exit codes: 90 not a bundle or a damaged one, 91 a stored game damaged, 92 a game cannot be written or
started, 93 a bad option, 94 the bundle is open already; otherwise the game's own exit code (a game may end with any code, so a
caller that must tell them apart reads the launcher's error line).

## Making one

In the window, Play's list: choose the games, right click, « Make a bundle… ». The entry is greyed with its reason where a bundle is
not possible (a machine that has none yet, games of two machines, fewer than two games); which machines have them is the profile's
`bundle_home`, never a list in the window. The card gives a free name, the icon as it will be, the games in their order (the first
is in front and opens first) and those left out with their reason, before anything is made. From the command line:

```
python RetroRecomp.py bundle "My games" "Game one" "Game two" "Game three"
```

Games by title or by executable (docs/COMMAND_LINE.md). A game that cannot go in is left out, and the result says why
(`bundle.REFUSALS`): no readable report, not the file its conversion checked, converted before bundles (convert it again), a machine
whose games are not ready yet, another machine, another folder, the same dump twice, or a bundle itself. With fewer than two games
left, no bundle is made. Before the new file replaces anything, its own launcher checks it (`--bundle-check`): a bundle it would
call damaged is never put in place. A file of the bundle's name is replaced only when it is a bundle. The icon is three of the
games' icons stacked (any trouble with it keeps the launcher's own icon and is said); it cannot be changed afterwards yet. A game
without a cover goes in all the same, and the result names it.

## In the window

`retrorecomp/bundle_files.py` finds the bundles (beside the listed games and in the folders the games go to, only where a
`datas/bundles` exists; a file is read again only when its size or date changed), `ui_bridge_bundles.py` answers the window, and
`gui/src/bundle.rs` and `bundle_app.rs` are its cards. A bundle is a row of the list with its own mark and « Bundle · 3 games »: it is not
counted as a game, has no star, level or hints, and is found by its games' names too. Its menu:

- **Play.** Settings and saves are those of the single games; one bundle or game at a time, like any game.
- **Rename.** The file takes the name too: the bundle is written again beside the old one with the new name in its manifest, checked
  by its launcher, put in place, and its folder follows. Refused while it is open, or where the name is used.
- **Delete.** The file and its folder in `datas/bundles` go to the Recycle Bin; the single games and their saves stay. Deleting a
  single game with its saves says which bundles use them.

Nothing else replaces or removes a bundle: reconverting, scanning again and deleting games leave it alone. Made again under the same
name, it is replaced, and the card says so first.

## Its folder

`datas/bundles/<folder>/` holds `bundle.json` (the manifest and the games left out), the games' reports and, once played, the
stored games, `covers/`, `menu.txt`, `last.txt` and `launcher.lock`.

## A machine joins

A machine's profile says `bundle_home = True` once every file its games keep per game follows `RETRO_RECOMP_HOME`. The kit's part
is `native/hostkit/hostkit_home.h` (`rr_home_directory`, `rr_home_base_utf8`): the kit's settings path and `game_options.h` use
it, and so do the players of the machines that joined. The variable is ignored unless it names an existing folder by an absolute
path, and always in a hidden-window test run (a conversion's runs never read a player's datas). The batch then records
`bundle_home` in each report; a game converted before that is refused until it is converted again. Not yet through the helper:
`native/runtime_feedback.c` (the SG-1000, the ColecoVision, the Commodore 64 and the ZX Spectrum never record) and the files of `platform_io.h`
(`rr_game_data_file`): a machine that uses them changes them when it joins. A machine that records fallback hints (F12) would
write them under the stored copy's own folder, `datas/bundles/<folder>/datas/fallbacks`, where the converter does not look yet: none
of the machines that joined records them.

## Checks

- `tests/test_bundle.py`: the format and its covers, its refusals, the assembly from published games (proofs, refusals by
  reason, writer errors, the launcher's check before the replace, the covers and the games without one), the icon, the profiles,
  a bundle never taken for a game.
- `tests/test_bridge_bundles.py`: the window's requests (found, planned, made, replaced, renamed, deleted, played), with a stand-in
  launcher; `gui/src/bundle_tests.rs` (`cargo test bundle`): the menu, the cards and the list, in every language and at the
  smallest and upright sizes, and the same scenes as pictures.
- `tools/bundle_selftest.py`: the launcher with three authored programs as its games (start, last game, switch, exit code,
  arguments, the covers written and written again, the screen asked for a start the player made only, the window raised after a
  switch only, a file name beyond ASCII, copy written again, one launcher at a time, a game that starts itself again, damaged
  bundles refused, a damaged cover included), run by `tests/test_bundle.py` when a C compiler is available.
- `tools/hostkit_bundle_selftest.py` (`tests/test_hostkit_bundle.py`): the screen of covers through the kit's real loop, from F2
  and at the start (covers, a label, the keys, a switch with no frame run, Enter to play, Esc to « Quit? »), the choice written
  and the game ended, the five game languages and their rows of keys, the settings file in the bundle's folder; no tile and no
  screen for a single executable or a menu file the kit refuses; the window raised for a bundle's game only; where a game keeps its
  files (`checks home`). These run hidden: whether a window really comes to the front is tried by hand on a desktop.
