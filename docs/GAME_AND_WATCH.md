# LCD handhelds (Game & Watch)

**Supported from 1.21.** A `.mgw` file of yours becomes one executable: the little console, whole, on your desktop. What « supported » means for it is written
[below](#what-supported-means-here), and so is what was not checked.

**Purpose.** Each game is its own little console: drawn whole, in a window of its shape, with its buttons. It stands beside
[Adventure (ScummVM)](SCUMMVM.md): **emulated, 0 % native code**, and it stays so (the owner's decision of 1 January 2027).

« Game & Watch » is Nintendo's name for its own handhelds of 1980 to 1991. Other makers' LCD games are taken too. Nintendo's models of 2020 and 2021 are
not, and never will be.

## What a .mgw file is

A simulation of the console written in Lua, with its pictures and sounds. Luca « MADrigal » Antignano wrote these simulations by watching the real
consoles; Andre Leiradella converted them for his engine, gw-libretro. No program of the console is inside, so **nothing can be recompiled** and no
processor or hardware fidelity is claimed. The files are the player's own: none is kept, published or downloaded by Retro-Recomp.

**Credits.** The simulations are the work of **Luca « MADrigal » Antignano** ([madrigaldesign.it](https://www.madrigaldesign.it/sim/)). The engine,
[gw-libretro](https://github.com/libretro/gw-libretro), is the work of **Andre Leiradella**, who converted them for it. The credits of the converter's window name both, and
so does the notice every executable carries. Neither takes part in Retro-Recomp, nor answers for it.

The author publishes his simulators' sources under the Creative Commons Attribution-NonCommercial-ShareAlike licence, calls the version for libretro an
official one, and keeps the distribution of the games to his own site (madrigaldesign.it, read on 1 January 2027).

## What the converter does

1. **It reads the file** (`retrorecomp/gamewatch_rom.py`), alone or in a ZIP that holds no other game: a bzip2 archive around a tar whose checksums are often wrong. Sizes and names
   are checked; a damaged file is refused with the reason.
2. **It builds the game**: the engine at its pin, our own player around it (`native/gamewatch_player`), and the file, unchanged, inside one executable.
3. **It chooses the start script.** The files in circulation are older than the engine: some stop its clock, and the drawn cross and action buttons of most
   do not answer the mouse. The engine's author rewrote these scripts; the 54 games listed in `retrorecomp/gamewatch_start.py` start with his, any other
   with its own. Eight of the 54 have a repair in that table: seven game scripts lose a step at a slip of theirs (a look past the end of a table, and a
   misspelt name in one of them), and one has older names than the rewritten start.
4. **It plays the game without a window**, every button in turn for 30 seconds, then again in the delivered file: same pictures, same sound. A game that
   stops is refused. One whose script fails at a step and goes on is delivered: the log says so, and the report keeps the failure (`script_failure`).
5. **It gives the game its cover**: a picture of the console itself, asked of libretro's collection by the file's name. Several consoles can have one title (three Donkey Kong
   Jr.): a picture that names another console is never taken, and a game without its own gets the machine's icon. The 54 covers were looked at, each beside the console its game draws
   (2 January 2027).

## The game

| | |
|---|---|
| Move | hold the console's body and drag |
| Buttons | click them, or use the keyboard or a controller (the Keys page lists them) |
| Keyboard | the arrows and Space; 1 Game A, 2 Game B, then the other buttons of the console. Two buttons for each hand (Egg's four corners, Mario Bros.): E and D, then the up and down arrows (or P and L). Every letter used is at the same place on AZERTY, QWERTY and QWERTZ keyboards |
| Controller | the cross or the left stick, A; L1 Game A, R1 Game B. Two buttons for each hand: the cross up and down, then Y and A, or the two sticks |
| Size | the mouse wheel, or the menu: 30 to 400 %, by 10 |
| Menu | right click, Esc, F2, or Start on a controller: size, always on top, sound, keys, language, restart, quit. The game waits meanwhile |
| Keys page | F1 |

* The clear parts of the window are clear, and a click there reaches what is behind. A body drawn on white paper (one of the 54) has its corners cleared too.
* After a start many consoles show all their segments at once, as the real ones do: press Time, or Game A once or twice. The table tops have a power switch, and some a Start.
* In the consoles with two buttons for each hand, the button pressed last is the one that counts: one hand may press before the other has let go. The engine alone
  lost that press (Egg, Mario Bros., the wide Mickey Mouse, Banana, Sleep Walker); ours is changed there.
* The game goes on when another window has the focus: these consoles are clocks too, and read the PC's time.
* When a screen is unplugged, or Windows moves the window itself, the console stays where it can be seen. An open console lets the PC's screen sleep; a
  controller in use keeps it on.
* Place, size, sound and the game's scores are kept in `datas/games/<name>-<id>/console.ini`; the menu's language is the common one of
  `datas/Retro-Recomp.ini`.
* No quick states, no picture effects, no multiplayer, and no « Custom settings »: each game keeps its own already.

### On Linux

**What was really seen there: hidden screens in WSL, no real Linux desktop** ([what was tried](#what-is-tested)).

The same game and the same menu. The window depends on the desktop:

| Desktop | The window |
|---|---|
| X11 with a compositor, and Wayland through XWayland (SDL takes it first when it is there) | the console's shape, soft edges, clicks pass through the clear parts |
| X11 without a compositor, or without a visual that carries transparency | the same shape with a hard edge |
| Wayland with no XWayland | an ordinary window with no frame, black around the console; the desktop moves it when its body is held |
| No desktop answers | the game says so and stops |

« Always on top » and the kept place are requests to the desktop: a tiling one, or a Wayland one, may place the window where it likes. Under plain Wayland there is
neither. The game asks X11 desktops not to switch their compositor off, as SDL otherwise does for games.

### What the script may do

A `.mgw` is a program from a stranger, and is treated as one.

* It opens no file, loads no module and no compiled code, and writes nothing but its scores (64 short values, in the game's own folder).
* **Its memory** is bounded to 256 MB, its pictures, its sounds and the screen included; the 54 games take 4 to 12. The file itself, unpacked, is apart (64 MB at most).
* **Its work** is bounded twice. 200 million instructions in one frame end the game, even when the script catches the error. Two things pass this count:
  coroutines made one after another, and an instruction that is endless work by itself (a search for a hard pattern). Those end after ten seconds: the game
  closes, and says why. Below these bounds a script may be as slow as it likes.
* **The objects the engine lends it** are checked at each use, and the interpreter is Lua 5.3.6, not the 5.3.0 the engine carries, in which a plain `for` line
  could write outside its memory. `tools/gamewatch_selftest.py` tries these attacks with an address sanitizer.
* **An error in the script** ends that step of the game, and the game goes on. Ten in ten seconds are told once; thirty frames in a row that fail end the
  game, with the reason. The first error is kept in `console.ini` (`[Errors]`), to be sent with a report.

These are the faults that were looked for and found; nobody has proved that no other is left.

## The five measures

| Measure | |
|---|---|
| Native code | 0 %, by nature |
| CPU fidelity | not applicable: no processor of the console is in the file |
| Hardware fidelity | not applicable: an imitation, by its author's eye |
| Gameplay | the owner tried them on Windows and says they work (2 January 2027); every button of every game was pressed by scripts only |
| Physical latency | not measured |

## What is tested

**On Windows 11**, 1 January 2027, with one collection of 54 files (16 Nintendo, 24 VTech, 14 of other makers):

* each game starts, moves and is heard; each button changes the game, and the mouse, the keyboard and a controller give the same game;
* each was played at random, started again and again, for more than an hour of its own time, with no script error left;
* after the repairs of the review (the same day), ten more minutes of each, and the shorter plays, gave the same pictures and the same sound as before;
* the window itself was driven on a desktop nobody sees, with Donkey Kong: clear corners, the menu, always on top, place and size kept; and moved by another program, as Windows does, it stays there. No screen was unplugged for real.

These are runs by scripts: they say that the games do not stop, not that they play as the real consoles did. `tools/gamewatch_selftest.py` and
`tests/test_gamewatch.py` need no game: they use a small one of their own.

**On Linux** x86-64 (Debian 13 in WSL, 1 and 2 January 2027), on screens nobody sees. Proved there:

* the 54 files convert, and each gives the same pictures and sound as on Windows in its check; Donkey Kong, Egg and Pac Man also over 20,000 frames of
  the same play, menu and sizes included;
* Donkey Kong's window was driven by mouse under Xvfb: Openbox with a compositor (xcompmgr), without one, with no window manager, without the Composite
  extension, and in 16 bits: clear corners, Game A, drag, menu, always on top, size, place kept, a move by the desktop itself; Egg by keyboard, French layout;
* under a Wayland compositor with no screen (Weston 14): the console's shape through XWayland, the black window without it. Neither was driven by mouse;
* on 2 January, with the keys of today: Donkey Kong, Egg and Pac Man converted again and the same 20,000 frames as on Windows; Donkey Kong's window by mouse under Openbox, with
  and without a compositor, and shown by Weston both ways; Egg's E, D and arrows on a French layout.

**A first conversion on a new installation**, 2 January 2027, with Egg: on Windows with an empty folder of tools, and on Linux with Retro-Anvil alone, every compiler of the
system hidden. Both fetch the engine and Lua (« Downloading gw-libretro… », « Downloading lua… »), and the two games give the same pictures and sound.

**Not proved: no real Linux desktop was looked at.** Not GNOME, KDE, Cinnamon nor Steam Deck, no real graphics card, no sound heard, and nobody has played there.
Dragging by hand, several screens, screen scaling and the icon in the task bar are to be seen there. If you try one, tell us which desktop, and whether it is X11 or Wayland.

**On Android** ([ANDROID.md](ANDROID.md)), 2 January 2027, on a Galaxy A70 with Android 15, by touches sent from the PC: Egg, Donkey Kong and Pac Man start, and give Windows' pictures and sound
over 600 frames. The console fills the screen, upright or on its side; its drawn buttons take several fingers; a sign, or Back, opens the menu. Egg was played, two buttons held; Home and back. For
Donkey Kong and Pac Man only the start of a game was seen. Not proved: a real finger, the sound heard, another phone. `tools/gamewatch_phone_selftest.py` plays that screen on a computer.

Not done: ARM Linux.

## What "supported" means here

[STANDARDS.md](STANDARDS.md) asks for written criteria for "supported". The matrix of [QUALIFICATION.md](QUALIFICATION.md) is made for recompiled machines and does not
apply to an emulated category: as for [ScummVM](SCUMMVM.md#what-supported-means-here), these are the criteria of this one, each with what was seen.

1. **A file is read or refused with its reason.** No game is named in the code but by the digest of its script, in the table of start scripts. Met.
2. **Every file of the collection tried makes a game**, and in each game every button answers, by mouse, keyboard and controller, with no script error left. Met on 54 of
   54, by scripts; a file outside these 54 was never tried.
3. **The window is the console**: clear corners, drag, menu, size, always on top, place kept. Met on Windows and under X11, on screens nobody sees.
4. **The owner has played them.** Met on Windows: he tried them, said on 2 January 2027 that they work, and opened the machine. Which games, and for how long, was not
   written down. He could not try Linux.
5. **Windows is built and Linux is witnessed.** Met, on hidden screens: the 54 convert on both and give the same pictures and sound. No real Linux desktop was looked at.
6. **A stranger's script stays in its limits** ([above](#what-the-script-may-do)). Met for the attacks that were looked for.
7. **The licences are kept**: every notice is in the executable, and no game file is hosted, linked or downloaded. Met.
8. **The report says what it is**: emulated, 0 % native, no CPU; the five measures stay apart. Met.

It does **not** mean that a game plays as the real console did, that every `.mgw` in circulation works, or that anything was measured on a real handheld.

## Licences

gw-libretro and its retroluxury parts are under the zlib licence (its own `LICENSE` file at our pin, the same since its author added it on 7 April 2015; not the GPL), Lua 5.3.6 under MIT, bzip2 under its own ([licenses/gw-libretro.md](../licenses/gw-libretro.md),
[UPSTREAMS.md](UPSTREAMS.md)). The player is ours, under MIT. An executable holds the player's own file: it is for that player, free, and is neither sold nor shared.
