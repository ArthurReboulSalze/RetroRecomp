# Bundles (« Coffret »)

A bundle is one executable that holds several games of one small machine, already converted and checked, with a small launcher
in front of them. It starts on the last game played; the « Switch game » tile of the F2 menu ends that game and starts another one
of the bundle. Players asked for it as « one exe with a group of games, like a multi-cart » (feedback register R24, December 2026).
The plan and the decisions are Arthur's (6 December 2026, way C of the plan U16; resumed 24 December 2026 for the very small
machines).

Status: in development, in no release yet. SG-1000 and ColecoVision first; the Commodore 64 and the ZX Spectrum next. A machine
joins once every file its games keep per game was checked (`bundle_home`, below). Making a bundle is a command of the command line
for now; the window's entry, the bundle's row in Compiled Games and a screen of covers to choose a game come later.

## What a bundle is

```
[launcher][game 1's executable][game 2's executable]...[manifest][footer]
```

- **The games are stored byte for byte**: each one is the executable its conversion published and replayed, proved by its
  receipt (`export_receipt.sha256`) when the batch wrote one, else by its replay chain: the program the conversion replayed
  (`packed_candidate_sha256`) and the identity trailer appended to it name the published bytes
  (`freshness.published_was_replayed`; the SG-1000 and the ColecoVision record no run feedback, so their reports carry no
  receipt). A failed validation never goes in. Nothing is converted or rebuilt to make a bundle, so no stamp moves: each game
  keeps its stamps, its report, its interpreter fallback counts per CPU and per device, its simulation identity and its
  multiplayer checks. The single executables stay where they are: the games are copied, never moved.
- **The manifest** (JSON, schema 1, `retrorecomp/bundle_format.py`) names the bundle, its machine, its target and its folder, the
  launcher's size, SHA-256 and stamp, and for each game its title, file name, place, size and SHA-256, with the fields of its
  report the freshness check and the lists need (`GAME_REPORT_KEYS`). A game is named by its dump's SHA-256.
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
name>` (checked against its SHA-256; a copy that differs is written again) and starts it with three variables:

| Variable | Value |
|---|---|
| `RETRO_RECOMP_HOME` | the bundle's folder: the game uses its `datas` (settings, custom settings, saves, quick states, save slots) |
| `RETRO_RECOMP_BUNDLE` | the menu file the launcher writes: `RRBUNDLE-MENU 1`, the bundle's name, then `<id>\t<title>` per game |
| `RETRO_RECOMP_BUNDLE_GAME` | the running game's id |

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

« Switch game » is a tile of the F2 menu, just before Restart, on a game started by a bundle only: never in a multiplayer match,
a hidden-window test run or an unattended run (`native/hostkit/shell/rrhk_bundle.inc`). It opens the bundle's list, the running
game marked and selected; Enter on another game writes its id beside the menu file (`menu.txt.choice`) and ends the game the
normal way, as Quit's Yes does (cartridge save written, « Resume last session » kept); Enter on the running game, Esc and B come
back to the tiles. Custom settings asked for the first game (`RETRO_RECOMP_SETTINGS`) are not carried to the next one.

`--bundle-check` checks the manifest, the launcher and every stored game and prints one line per game, starting nothing.
The launcher's own exit codes: 90 not a bundle or a damaged one, 91 a stored game damaged, 92 a game cannot be written or
started, 93 a bad option, 94 the bundle is open already; otherwise the game's own exit code (a game may end with any code, so a
caller that must tell them apart reads the launcher's error line).

## Making one

```
python RetroRecomp.py bundle "My games" "Game one" "Game two" "Game three"
```

Games by title or by executable (docs/COMMAND_LINE.md). A game that cannot go in is left out, and the result says why
(`bundle.REFUSALS`): no readable report, not the file its conversion checked, converted before bundles (reconvert it), a machine
whose games are not ready yet, another machine, another folder, the same dump twice, or a bundle itself. With fewer than two games
left, no bundle is made. Before the new file replaces anything, its own launcher checks it (`--bundle-check`): a bundle it would
call damaged is never put in place. A file of the bundle's name is replaced only when it is a bundle. The icon is three of the
games' icons stacked (any trouble with it keeps the launcher's own icon and is said); it cannot be changed afterwards yet.

`datas/bundles/<folder>/` holds `bundle.json` (the manifest and the games left out), the games' reports and, once played, the
stored games, `menu.txt`, `last.txt` and `launcher.lock`.

## A machine joins

A machine's profile says `bundle_home = True` once every file its games keep per game follows `RETRO_RECOMP_HOME`. The kit's part
is `native/hostkit/hostkit_home.h` (`rr_home_directory`, `rr_home_base_utf8`): the kit's settings path and `game_options.h` use
it, and so do the players of the machines that joined. The variable is ignored unless it names an existing folder by an absolute
path, and always in a hidden-window test run (a conversion's runs never read a player's datas). The batch then records
`bundle_home` in each report; a game converted before that is refused until it is converted again. Not yet through the helper:
`native/runtime_feedback.c` (the SG-1000 and the ColecoVision never record) and the files of `platform_io.h`
(`rr_game_data_file`): a machine that uses them changes them when it joins.

## Checks

- `tests/test_bundle.py`: the format, its refusals, the assembly from published games (proofs, refusals by reason, writer errors,
  the launcher's check before the replace), the icon, the profiles, a bundle never taken for a game.
- `tools/bundle_selftest.py`: the launcher with three authored programs as its games (start, last game, switch, exit code,
  arguments, a file name beyond ASCII, copy written again, one launcher at a time, a game that starts itself again, damaged
  bundles refused), run by `tests/test_bundle.py` when a C compiler is available.
- `tools/hostkit_bundle_selftest.py` (`tests/test_hostkit_bundle.py`): the tile and its list through the kit's real loop, the
  choice written and the game ended, the five game languages, the settings file in the bundle's folder; no tile for a single
  executable or a menu file the kit refuses; where a game keeps its files (`checks home`).
