# The front-end's « Other » category

Any program of the player's own, a game or not, with a name and a picture, started from the front-end (Arthur, 27 December 2026). None is made by
Retro-Recomp: they are not in Compiled Games, the queue or the statistics. This page has what the category does, how a program is started and followed, and
the file it is kept in, which the PC and the Android front end share.

Code: `retrorecomp/other_programs.py` (the file and its rules), `other_shortcuts.py` (what the player chose: a program or its shortcut, and its icon),
`other_start.py` (the start and the end), `other_covers.py` (a cover by its name), `ui_bridge_programs.py` (the window's requests); `gui/src/other.rs` and
`other_card.rs` (the category and its card). Tests: `tests/test_other_programs.py`, `gui/src/other_tests.rs`.

## What the player sees

- « Other » stands beside Favorites, always there. Its last tile adds a program; empty, it is the only one.
- Its programs are found by the front-end's search, and a favorite one shows in Favorites among the games. They are not in « All machines ».
- **Add**: a file window opens at once, then the card is filled: the program, its name, its own icon. Under the picture: choose a file, find a cover online.
  Edit is the same card.
- **Remove from the list** takes the tile and the two pictures kept for it. The program itself is never changed or deleted. A cover found online also stays
  among the covers downloaded (`BoxArt/other`), as every game's does.
- **Gone or moved**: the tile stays, « Not found », and offers to find it again or to remove it. Its drive is asked from a thread: one that sleeps
  keeps nobody waiting.
- With the gamepad, files are chosen in the window's own picker (up and down, right to enter a folder, left for the one above, LB and RB for another
  place, A to choose), since the system's dialog does not hear the pad. The name is typed with the keyboard.

## What can be chosen

| System | Taken | How |
|---|---|---|
| Windows | `.exe`, `.com` | as it is |
| Windows | `.bat`, `.cmd` | run by `cmd.exe`, which reads the words a shortcut gives them, `&` included, as it does when Explorer starts it |
| Windows | `.lnk` | read once: its program, arguments, folder and icon are copied, `%NAME%` replaced as Windows does; one with no program file behind it (a Microsoft Store app) is refused |
| Windows | `.url` | a game launcher's address only: Steam, Epic, Ubisoft, EA, Amazon, Battle.net, and only the start of one game, without a command line for it. Never a web page |
| Linux | an executable file (a program, an AppImage, a script) | it must have the right to run; Retro-Recomp does not give it |
| Linux | `.desktop` | read once: the first word of `Exec` is found in `PATH` and written as a full path, its codes (`%U`, `%f`…) are dropped |

For `flatpak run …` the program is flatpak itself: « Not found » cannot tell that the application behind it is gone.

## The start and the end

- One at a time, and never while a game of ours runs, from the press on: while Windows asks for administrator rights nothing else starts. What the gamepad
  does is ignored by the front-end meanwhile; it stays open there, as it does while a game of ours runs.
- **Followed to its end, with what it started**: on Windows in a job object of its own, on Linux by its session and a mark in its environment (a child that leaves both is not followed). A launcher that starts
  its game and leaves is followed to the game's end. Closing Retro-Recomp ends none of them.
- **Not followed**: a program that hands over to one already running (Steam open), and a launcher's address. The front-end takes them as ended after a few
  seconds. It stays quiet all the same while another window is in front, as it always does.
- **A launcher that keeps running** after its game, or a program left open: the player who comes back to the front-end and stays there three seconds has
  it again.
- One that asks for administrator rights is started through the shell, where Windows asks the player; its own process is followed, not what it starts.
- It is given the system's environment, without Retro-Recomp's own variables, its build tools or its packaged libraries. A launcher's address is
  opened from a process that has the same.

## Safety

- A path to run comes from one place: the file the player chose in a file window of this device. The window never sends the converter a path to save.
- Nothing is sent. The name alone goes to the box-art services, when the player asks for a cover.
- No downloaded or shared file, bundle, report or match is read for a program.
- The file is refused as a whole when it is damaged, and put aside at the next change under a name of its own (`front-end-other.unreadable-<date>.json`), never
  over an earlier one. One that another program holds is not damaged: nothing is written, and it is read again. It is read before each change, so that
  two windows on one folder keep what the other added. An entry that breaks a rule is not
  shown, never repaired by guess, and stays in the file as it is.

## The file: `front-end-other.json`, format 1

It is in the front end's data folder (on a PC, `datas`; on the phone, beside `player.json`), with a folder `front-end-other` for the pictures.

```json
{"format": 1,
 "programs": [
  {"id": "64 hexadecimal digits, drawn at random when it is added",
   "name": "OutRun",
   "platform": "windows",
   "kind": "file",
   "target": "D:\\Games\\OutRun\\OutRun.exe",
   "picture": "own",
   "added": 1798380000}]}
```

| Field | Rule |
|---|---|
| `id` | names the entry in what the front-end remembers (`other:<id>`: when it was last started), so today's memory reads it without a change |
| `name` | what the tile says. Empty with `app` only: the app's own name, asked of the system each time |
| `platform` | `windows`, `linux` (any processor: the file never leaves its device) or `android`; an entry of another platform is kept in the file and not shown |
| `kind` | `file`: a program; `link`: a launcher's address (Windows); `app`: an installed Android app. A kind unknown here: kept in the file, not shown |
| `target` | `file`: its full path; `link`: the address; `app`: the package's name |
| `activity` | `app` only, and only when the app has several start screens: its full class name. Gone after an update: the app's main screen starts; « Not found » is for a package gone or disabled |
| `arguments`, `folder` | not on the card: copied from a shortcut that has them, else left out (none, and the program's own folder). Never with `app`. How `arguments` is cut: below |
| `picture` | `own`: the program's icon; `chosen`: `front-end-other/<id>.png`, at most 1024 px a side, never a path to the player's own file |
| `favorite` | `true`: it is a favorite; else left out or `false` |
| `added` | seconds since 1970 |

**`arguments`.** Windows: one line, given as it is. Linux: cut as Python's `shlex.split` does (quotes and backslashes), then given as a list; no shell is
started, and `$VAR`, `~`, `*` are not expanded. A text that does not cut is refused when the shortcut is read, with a sentence.

**The own icon goes with its program**, and the « Not found » tile still shows it: a copy is kept in `front-end-other/<id>.icon.png`, written when the entry
is added or its program chosen again. It is a cache and no field: missing, the tile shows a plain sign. Removing an entry removes both pictures.

Order of the tiles: the front-end's (last played, title, added). Unknown fields are kept when the file is written again; a higher `format` is read by nobody
older, and never overwritten.

## On Android

One device's list: never carried from the PC to the phone. The program is chosen in a list of the installed apps (icon, name, search), a screen of the
phone's own; the icon and the name are the system's until the player chooses. Started and nothing more: no pad, look, save or match of ours. On its card,
« Program » and its path become « App », with the icon and the name. The phone's games are keyed by console folder: `other:<id>` never meets one.
