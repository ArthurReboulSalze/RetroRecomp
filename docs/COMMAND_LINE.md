# Command line

Everything the window does for your games can be driven from a terminal, by you or by an AI assistant: converting, listing and
starting games, box art, the shared base, per-game settings and a diagnostic bundle for bug reports. The commands call the same
functions the windows call.

Start it from the sources, or with the packaged program (the same commands, see [Packaged program](#packaged-program)):

| | Windows | Linux |
|---|---|---|
| Sources | `python RetroRecomp.py games` | `python3 RetroRecomp.py games` |
| Packaged | `start /wait Retro-Recomp.exe games` | `./Retro-Recomp games` |

Below, `retro-recomp` stands for either. `retro-recomp COMMAND --help` lists every option.

## Global switches

| Switch | Effect |
|---|---|
| `--json` | Print the answer as one JSON object on stdout (see [JSON](#json)). Progress lines go to stderr. Accepted before or after the command. |
| `--low-priority` | Run behind your own work: below-normal priority on Windows, `nice 10` elsewhere. The compilers and games it starts inherit it. The window has the same as an option (Options, « Convert at low priority »). |

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Commands

### Converting (unchanged)

```
retro-recomp convert ROM [--output DIR] [--language en|fr|...] [--no-cover] [--no-online-cover] ...
retro-recomp convert ROM --patch FILE [--patch-name NAME] [--patch-system ID] [--patch-on-file] ...
retro-recomp batch ROM... [--rom-dir DIR] [--output DIR] [--jobs N] [--no-overwrite] [--force] ...
retro-recomp inspect ROM
retro-recomp memory [ROM] [--import-manifest FILE]
retro-recomp recipe make|apply ...
retro-recomp setup
```

`convert --patch` applies your own patch (a ROM hack or a translation: IPS, UPS, BPS, PPF or xdelta) to a copy of the ROM, as the
window's right-click « Apply a hack / translation… » does, and converts that copy as a game of its own, « Title [hack] » (the name
comes from the patch file, or `--patch-name`). The ROM itself is only read; the copy is kept in `datas/patched`. A patch made for
another dump is refused before anything is converted (exit code 5); IPS carries no checksum, so an IPS patch is not checked.
`--patch-system` is for a patch that makes the game another machine's with the same processor (a Game Gear game made a
Master System one, « GG2SMS »): the copy takes that machine's extension and converts as its game. For a game on several
disks (its `.m3u`), repeat `--patch` once per disk: a checked patch (BPS, UPS, xdelta) finds its disk itself, an unchecked one
(IPS) needs the disk number in its file name (« Disk 2 »).
An IPS goes on the machine's own image when the file is that image in another form (an SNES or PC Engine copier header, an
N64 byte order, a Mega Drive `.smd`), the form patch authors use; `--patch-on-file` puts it on the file as it is instead, for an old
patch made on a headered dump.
An arcade set (a ZIP romset) takes `--patch` once per file of the set it changes: a checked patch finds its file, an
unchecked one is named after the file it is for (« 36.11f.ips »); the new set is identified by the machine's own reader.

**The Neo Geo's BIOS.** `--ng-bios FILE` takes your own archive, `--ng-bios neofree` the NeoFree BIOS that comes with Retro-Recomp (a file of
that name in the folder wins). Without it: the choice saved in Options, else NeoFree BIOS, even when a BIOS of your own is set. A game already
made with your own BIOS keeps it: with nothing chosen, it is made again with the BIOS set, and when none is set any more it is left as
it is ([below](#a-game-left-as-it-is)). With NeoFree BIOS chosen in Options, a folder leaves the games that are up to date with your own BIOS;
name a game's file, or add `--force`, to switch it. A shell that turns `*.zip` into file names names them all. While your archive cannot be read,
a folder leaves every game made with it.

**The Game Boy Advance's BIOS** follows the same rule: `--gba-bios FILE` takes your own `gba_bios.bin` (or an emibios you built), `--gba-bios emibios` the
free one that comes with Retro-Recomp, and without it the choice saved in Options, else emibios.

**Cores.** Some machines can be converted with more than one core (the Master System and the Game Gear: `banked`, shown
as RR-Banked, the default, and `functions`, shown as « Functions (smsggrecomp, mstan) », experimental; the Amiga 500 and the Amiga 1200:
`vamiga`, and `chips`, shown as RR-Chips, the default, [AMIGA.md](AMIGA.md#a-second-core-rr-chips); the Amiga CD32 and the CDTV: `vamiga`, the default, and `chips`, experimental; the PlayStation, on Windows:
`beetle`, the default, and `psxrecomp`, experimental, [PLAYSTATION.md](PLAYSTATION.md)). `convert` and `batch`
use what Options say, as the window does: « Automatic », unless you named a core there. **Automatic**: a game that is already there keeps its core, and a game never
made takes the machine's default. `--core NAME` asks for a core, by its id or its name, and the games are made again with it: each new game replaces the version
made with the former core, its renamed copies included where the files prove what they are ([the rules](COMPILED_GAMES.md#another-core-for-one-game)), unless `--no-overwrite` is given, and the log and the row (`versions_replaced`) say so; `--core automatic` asks for Automatic,
whatever Options say. In a mixed batch it
applies to the machines that have it, and a command none of whose games has it is refused (exit code 2). `--sms-core`,
`--gg-core`, `--amiga-core`, `--a1200-core`, `--cd32-core`, `--cdtv-core` and `--psx-core` take the same words for one machine and win over `--core`; `--backend banked|functions` is the former
name of `--core` for the first two machines, and says nothing to the others. For one game made already, `batch GAME --core NAME` makes it again with that core, as « Reconvert with… » does in the window, but for a game that core cannot run: the window leaves it as it is. A game the chosen core cannot run (RR-Chips: an Amiga 500 install that needs a Kickstart; PSXRecomp: a game of the Justifier light gun alone, a set of discs that holds two programs) is
converted with the primary one: the log says why, and the row (`core`, `core_instead`) and the report say it too. In a mixed batch, the note that `--core` is left aside for other machines is written on stderr only (not in
the `--json` envelope). `games` shows each game's core on every machine, with whose it is (« nesrecomp (mstan) »), none when its report names a core this version does
not have or, on a machine with several, cannot be read. In `--json`, `core` is what `--core` takes, null where the machine has one core here, and `core_name` is the name. `memory` reads the library of every core (`cores` for one ROM, and for each game of an Amiga install; `core_games` in the list);
`memory ROM --import-manifest FILE` writes into one of them: `--core`'s, else that of the export the manifest comes from (the
report beside it), else the core named in Options, else the machine's default; `memory --core` takes a core's name only, never `automatic`. A core saved in Options that this version no longer has never refuses a
command: it is read as Automatic, one line on stderr says so, and the next save of the Options page replaces it
(`--core` naming such a core is still refused). A recipe (`recipe make`) exists for RR-Banked exports only.

`batch --jobs 0`, the default, is automatic: one game per processor core, within the free memory. A number sets it by hand.

`inspect` identifies a ROM without touching it. `setup` prepares the compiler and the pinned sources. On Linux, `setup`, `convert`,
`batch` and `recipe apply` install Retro-Anvil, the converter's build kit, when it is missing (about 64 MB to download, no
password, no system package; [BUILDING.md](BUILDING.md#retro-anvil)), as the window does. `setup` installs at once. The others
first read their games and install only when one of them will be compiled: without a terminal (a script, an agent) or under
`--json` they install without asking; at a terminal they ask (`[Y/n]`, on stderr, in `--language`) only when the system's own compiler and
tools are not all there, and otherwise convert with those, without a question (« Converting with the system's build tools
(setup installs Retro-Anvil). »). Two commands at once share one install (the second says it waits for the first, an hour at
most). `recipe apply` checks the recipe and the dump before. Each step is said as in the window (preparing, downloading with its figures,
trying again, unpacking, checking), in `--language` when given: one line on stdout, or under `--json` one JSON object a line on
stderr and nothing else, `{"event": "tools_progress", "key": ..., "step": ...}` (`"done"` and `"total"` when counted, `"error"`
with the fallback) or `{"event": "tools_progress", "label": ..., "done": ..., "total": ...}` (bytes), whose envelope does not
change. A « no » (or Ctrl-D), or a kit that cannot be fetched, leaves the system's tools when they are all there (« Using the
system's build tools... »); otherwise the command stops with exit code 3 and names what is missing (the packages on Debian,
Ubuntu, Fedora and their relatives, the commands elsewhere). Ctrl-C at the question stops the command (exit code 130). `batch` writes its record
(`datas/Retro-Recomp-batch.json` in the output folder) and prints it. Without `--language` a machine folder keeps the language its
games already use. Machine options (BIOS files, RAM sizes...) are flags named after the Options window; `--help` lists them.
The shared base is brought up to date first, at most once a day; a first `batch` downloads all of it (over 400 MB). Its size is
said before the download, then its steps with their figures, on stderr, as `sync` does.
Each game converted (by `convert`, `batch` or the window) also leaves what it said in
`datas/logs/conversions/<title>-<date>.log`, with its outcome and, for a failure, the error's trace (the newest 20 are kept,
each cut to its last 64 KB); a failed game's log path is printed, and the batch record names it (`conversion_log`).

```
python RetroRecomp.py batch --rom-dir ~/roms/sms --output ~/Games --jobs 2 --low-priority
```

### games

List the compiled games of this PC (the Compiled Games list).

```
retro-recomp games [--system ID]... [--status STATUS]... [--scan]
```

`--system` takes the machine ids (`sms`, `gg`, `gb`, `md`, ...); `--status` one of `covered`, `fallback`, `no_hints`, `new_hints`,
`changed`, `missing`, `unreadable`, `unverified`, `unknown_core` (built with a core this version no longer has), `chip` (only the cartridge's own chip ran interpreted). `--scan` first runs the window's Scan games over the default folders and the
folders you added; an empty list is scanned once on its own. Each row: title, machine, core (for a machine with more than one), version, status, scan level, executable,
report path, and whether custom settings are on.

### play

Start a game as the games list does.

```
retro-recomp play GAME [--system ID] [--profile | --no-profile] [--headless] [--timeout SECONDS]
```

`GAME` is an executable path or a title (whole, or a part that only one game has; otherwise the command lists the matches and
refuses). The game starts on its custom-settings profile when its switch is on (the line ticked, or « Settings: This game » chosen
in the game's F2 Options) and the profile exists; `--profile` forces it, `--no-profile` refuses it (the game is told to use the
machine's settings, `RETRO_RECOMP_SETTINGS_SHARED=1`). A game is never started in a multiplayer session from here. The game's output goes to
`datas/logs/games/<title>-<date>.log` (the newest 20 are kept, each cut to 64 KB), whose path is printed.
`--headless` sets SDL's offscreen video and dummy audio (`SDL_VIDEODRIVER=offscreen`, `SDL_AUDIODRIVER=dummy`): no window and no
sound; the PC's gamepads are not read either, so that someone can play another game meanwhile. `--timeout` stops the game after that many seconds (exit code 124).

**The exit code of `play` is the game's own**, not one of the table below.

### bundle

Make a bundle (« Coffret », [BUNDLES.md](BUNDLES.md)): several compiled games of one machine in one executable, beside them.

```
retro-recomp bundle NAME GAME GAME [GAME...] [--system ID]
```

`NAME` is the bundle's file name (`.exe` added on Windows); each `GAME` is an executable path or a title, as for `play`. No game is
converted again: each one goes in as the file its conversion checked, and a game that cannot go in is left out and said, with
the reason's key and words (a report missing, not the file its conversion checked, converted before bundles, a machine whose games
are not ready yet, another machine or folder, the same dump twice, a bundle itself). With fewer than two games left, or when the
bundle's own launcher does not accept the new file, nothing is made or replaced (`REFUSED`, the reason's key in `result.reason`).
A file of that name is replaced only when it is a bundle. The JSON result: `bundle` (its path), `folder` (its `datas/bundles`
folder), `system`, `games` (the titles that went in), `refused` (`title`, `executable`, `reason`, `words`) and `warnings` (what went
less well without stopping it, such as the icon).

### covers

```
retro-recomp covers [GAME...] [--system ID]... [--all] [--limit N] [--dry-run]
retro-recomp covers apply [GAME...] [--system ID]... [--dry-run]
```

`covers` searches the box art of the games that have no saved cover (`--all`: every game again), one game at a time, as the
front-end's search does: the game's own identity, boxes only (never a title screen), the hosts' health table honoured, and
GitHub's hourly limit respected (when it is spent the remaining games are reported as `deferred` with the time it returns). A game whose
box art you removed in the window is left out, with `--all` too. Found covers become the game card's cover; no executable changes.

`covers apply` writes the saved covers into the executables' icons, without converting again (`retrorecomp/cover_apply.py`: the
file is checked, a start check runs hidden, the previous file is kept for the window's undo). `--dry-run` lists what would change
and writes nothing.

### sync

```
retro-recomp sync [--no-send]
```

The Knowledge menu's « Sync with the shared base »: the local base is updated, then, when you are signed in, new discoveries are
sent. It never asks anything. Signed out, only the base is updated and the answer says `sign_in_needed` (sign in from the window).
`--no-send` updates the base only. `base_error` is `room` when the disk has not got the room of a complete base: it is asked before
the download, and `base_needed_bytes` and `base_free_bytes` give both figures (null otherwise). It is `offline` when the Retro-Recomp service does not answer and `host`
when the host of the complete base's file (GitHub) does not, or cuts: `base_host` names the one that failed, `base_received_bytes` and `base_file_bytes` how far the file came. The next
update goes on from there. `base_store` is the same word as in `doctor`. Each step of the base's update is said as in the window (asking, downloading, checking and
unpacking, installing), with its figures: on stdout, or on stderr under `--json`, whose envelope does not change.

### profile

```
retro-recomp profile GAME enable|disable|reset|show [--system ID]
```

Per-game custom settings. `enable` makes the profile from the machine's settings (once) and ticks the line; `disable` unticks it
and keeps the profile; `reset` copies the machine's settings again over the profile; `show` changes nothing. Exports made by 1.10.0
or before cannot use profiles: the command refuses (exit 5).

### folder-icons

```
retro-recomp folder-icons [on|off] [--output DIR]
```

The icons of the games folders in your file manager ([Folder icons](BOXART.md#folder-icons)), off by default. Without a word: says the option. `on`
saves it and marks the games folder and each machine folder now; `off` saves it and removes ours, and nothing else. `--output` names the
games folder (default: the one of Options). `convert` and `batch` follow the saved option; `--no-folder-icons` skips it once.
After 1.20.0, the first of these three commands (or the window's start) switches the option off once and takes the icons away
([Folder icons](BOXART.md#folder-icons)).

### doctor

```
retro-recomp doctor [--output FILE.zip | FOLDER] [--logs N]
```

Writes one bundle to attach to a bug report (default `datas/doctor/retro-recomp-doctor-<date>.zip`): `doctor.json` and `doctor.txt`
(converter version and whether it is packaged, the Python version when run from sources, the operating system and Linux
distribution, the dependency check of the window, the toolchain, each `.deps` pin against its checkout, free disk, total and free memory, the
core budget's view (conversions running, share, compile jobs, and what "Automatic" and the maximum mean on this PC), the local path base
(`shared_base`: `version`; `store`, which is `copy` for the program's own copy read in place, `archive` for a complete base kept as downloaded, or `files`
for one a release before 1.15.0 unpacked; `files` and `bytes` in `datas/knowledge/base`; `copy_version`; `missing`, how many entries the base in use names and
no longer finds), the files that have a folder in `datas` and are still at its root (`loose_files`), and the newest `N` (default 5) logs: the converter's own, the games', the conversions', the shared-source setup log, and the last
batch record. **It redacts** the user name and the computer's name, the home folder and every absolute path (`<app>`, `<games>`,
`<datas>`, `<home>`, `<path>`), e-mail addresses, the account token and IP addresses; `doctor.json` lists what was redacted. It
reads no ROM, save, cover or account file and makes no network call. The exit code is 3 when the dependencies are not ready.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Exit codes

| Code | Name | Meaning |
|---|---|---|
| 0 | `ok` | Done. Also when a core in development measured the game and made none ([below](#a-game-measured-and-not-made)). |
| 1 | `failed` | Anything unexpected (a file that cannot be written). |
| 2 | `usage` | A wrong or missing option, or an empty path (a quoting mistake never scans the current folder). |
| 3 | `missing_dependency` | A compiler, a build tool or a pinned source is missing: run `setup`, or install what is named. |
| 4 | `conversion_failed` | A conversion failed, or a batch had at least one error. |
| 5 | `refused` | The input is refused: not a recognised ROM, no such file or game, an ambiguous title, a choice that is not offered. |
| 6 | `network_unavailable` | The service or the box-art hosts could not be reached. |
| 130 | (none) | Ctrl-C at the build kit's question (Linux, at a terminal, never under `--json`): nothing was installed. |

`play` returns the game's own code (124 after `--timeout`). Before this page, `batch` and a failed `convert` returned 1 for every
failure; scripts that test for 1 should test for non-zero.

### A game measured and not made

A core in development, offered in no installation, can build and measure a game without publishing one. That is neither a success nor a
failure: `convert` and `batch` say its sentence and return 0, the game's `status` is `measured` with that sentence in `message` and no
`executable`, and the batch record counts it in `measured`. No game, report, save or cover changed; the machine's folder is made if it was
not there, with its `datas/Retro-Recomp.ini`, and `datas/Retro-Recomp-batch.json` is written, as for any batch. A script that needs the
game reads `status`: `success` or `current`.

### A game left as it is

Some games are not converted on purpose, and nothing of them is touched: one made with a newer Retro-Recomp, and a Neo Geo or Game Boy Advance game made with your own BIOS
that this run would make again with the free one unasked, or whose BIOS cannot be read to tell whether the
game is up to date. Its `status` is `skipped`, with the reason in `message`. `batch` counts it in `skipped`, not as an error (exit code 0 when nothing else failed); `convert`, asked for that game, says the sentence and returns 4.

## JSON

`--json` prints one object on stdout, with the keys below in every command; a new key means a new `schema` number (3 since 1.15.2: `games` says
each game's core; 2 since 1.15.0: `sync` and `doctor` say how the shared base is kept). The record of `convert` and `batch`, and its rows,
may gain keys and statuses without a new number: read them by name, ignore a key you do not know, and take a `status` you do not know as
« no game made ».

```json
{"schema": 3, "command": "games", "ok": true, "exit_code": 0, "status": "ok", "result": {}, "error": null}
```

`status` is the name of the exit code (`game_exit` for a `play` whose game returned non-zero); `error` is `{"message": "..."}` when
`ok` is false. `result` by command:

| Command | `result` |
|---|---|
| `games` | `count`, `inventory`, `games[]`: `title system machine core core_name version compatible status level target executable report exists favorite identity hints custom_settings custom_settings_ticked custom_settings_profile custom_settings_supported` |
| `play` | `executable title exit_code timed_out headless custom_settings_profile log` |
| `covers` | `dry_run candidates found not_found unavailable deferred github_limit_returns_at games[]` (`title system identity result`) |
| `covers apply` | `dry_run would_change[] without_cover[] already_applied[] busy[] applied[] refused[]` |
| `sync` | `base_version base_previous base_downloaded_bytes base_error base_needed_bytes base_free_bytes base_host base_received_bytes base_file_bytes base_store signed_in sign_in_needed pending_games sent error` |
| `profile` | `title system executable action supported ticked profile_exists profile active` |
| `doctor` | the content of `doctor.json` (`converter system resources dependencies shared_base loose_files redacted files`) and `bundle` |
| `inspect`, `memory`, `recipe`, `convert`, `batch`, `setup` | what they print without `--json` (the ROM's metadata, the record of the batch...), inside `result` |

A file that holds several games (an Amiga archive of two WHDLoad installs: [variants](ARCHITECTURE.md#variants-one-file-several-games))
gives one game per install: `batch` lists each in its record, and `convert` converts each, its `result` being then the list of their
results (one game: its result, as before).

## Where things are

| What | Where |
|---|---|
| The converter's data folder | `datas/` beside the converter (`Export/datas` from sources); `RETRO_RECOMP_DATA_DIR` moves it. The first start of 1.20.0 puts the files of an older version in the two folders below, also there, but not while a window of the installation is open. With it set, the [covers for front-ends](BOXART.md#covers-for-front-ends) go to `Artwork` inside that folder, and older ones are not moved. Two installations, or two computers, that share one data folder do not see each other: close the older one first |
| Settings (`Retro-Recomp.json`), list of games, queue, front end, what is remembered of the ROM files | `datas/settings/` |
| Account, leaderboard, shop, reports sent, portraits and frames | `datas/online/` |
| The Android versions kept for a phone ([ANDROID.md](ANDROID.md)), one folder a game | `datas/android/` |
| The Android app's own file, once the window was asked for it | `datas/android-app/` |
| Compiled games | `Games/<console>/` in the games folder, each with `datas/reports/<game>/conversion-report.json` |
| Batch record | `<output>/datas/Retro-Recomp-batch.json` |
| Game logs | `datas/logs/games/` |
| Conversion logs | `datas/logs/conversions/` |
| What the window's helper printed, the failures nobody was told about (place, short trace), and where the time of each game's start from the window went (`[game start]`) | `datas/logs/bridge.log` |
| Doctor bundles | `datas/doctor/` |
| A game's saves, settings and profile | `datas/` beside the game's own executable; profiles in `datas/profiles/<name>.ini` |
| Covers kept per game | `datas/game-cards/<machine>/<identity>/` |

## Packaged program

The packaged `Retro-Recomp.exe` and the Linux build start from the same `RetroRecomp.py` as the sources, so they take the same
commands. On Linux nothing differs. On Windows the program is a windowed one (no console of its own); for a command it attaches to
the console that started it (or keeps a redirection you made: `> out.txt`, `| more`) and prints there. `cmd.exe` does not wait for
a windowed program, so use `start /wait Retro-Recomp.exe games` (the exit code is in `%ERRORLEVEL%`), or in PowerShell
`Start-Process -Wait -PassThru -NoNewWindow Retro-Recomp.exe -ArgumentList games` (or pipe it: `.\Retro-Recomp.exe games | Out-String`).
Started from Explorer, or with no command, it opens the window.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Driving Retro-Recomp with an AI agent

An assistant that can run commands can do all of the above: list the collection (`games --json`), convert (`batch`), start and
check a game (`play --headless --timeout 60`), fetch covers, sync, and collect a bug report (`doctor`). It reads the same files you
do; nothing here needs the window.

Safe defaults:

- **No visible window.** Use `play --headless` (or set `SDL_VIDEODRIVER=offscreen SDL_AUDIODRIVER=dummy` for any game started
  by hand, with the switches of `retrorecomp/hidden_runs.py`: without them such a game hears every press of the PC's pads) and always `--timeout`. Never open `gui` from an agent.
- **Low priority for heavy work.** `--low-priority`, and `batch --jobs 1` or `2` (the default is automatic and can use the whole PC) while someone is using the PC.
  Conversions compile C code and take minutes.
- **Never touch the player's real saves.** A game saves into `datas/` beside its executable. To test a game, copy the game
  folder to a scratch folder and run it there; point `RETRO_RECOMP_DATA_DIR` at a scratch folder for the converter's own data;
  use `batch --output SCRATCH` for test conversions.
- **No ROM leaves the PC.** The commands only read ROMs the player gives; the doctor bundle never includes one. Sending
  (`sync`) is the player's decision: run it only when asked.
- Read `exit_code` and `status`, not the text. Parse stdout only under `--json`; stderr carries progress.
- Ask before `covers apply` (it rewrites executables; `--dry-run` first) and before `profile reset`.

To collect a bug report: `retro-recomp doctor --output report.zip`, then attach `report.zip` to the issue. Check its
`doctor.json` first: it says what was redacted. A failed conversion also leaves its `conversion-report.json` beside the game; the
paths in it are the player's own, so read it before sharing.
