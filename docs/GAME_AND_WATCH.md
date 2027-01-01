# LCD handhelds (Game & Watch)

**In development, offered in no installation.** Target: 1.21. This page says what the converter does with a `.mgw` file today, and what it does not.

**Purpose.** Each game is its own little console: drawn whole, in a window of its shape, with its buttons. It stands beside
[Adventure (ScummVM)](SCUMMVM.md): **emulated, 0 % native code**, and it stays so (the owner's decision of 1 January 2027).

« Game & Watch » is Nintendo's name for its own handhelds of 1980 to 1991. Other makers' LCD games are taken too. Nintendo's models of 2020 and 2021 are
not, and never will be.

## What a .mgw file is

A simulation of the console written in Lua, with its pictures and sounds. Luca « MADrigal » Antignano wrote these simulations by watching the real
consoles; Andre Leiradella converted them for his engine, gw-libretro. No program of the console is inside, so **nothing can be recompiled** and no
processor or hardware fidelity is claimed. The files are the player's own: none is kept, published or downloaded by Retro-Recomp.

## What the converter does

1. **It reads the file** (`retrorecomp/gamewatch_rom.py`), alone or in a ZIP: a bzip2 archive around a tar whose checksums are often wrong. Sizes and names
   are checked; a damaged file is refused with the reason.
2. **It builds the game**: the engine at its pin, our own player around it (`native/gamewatch_player`), and the file, unchanged, inside one executable.
3. **It chooses the start script.** The files in circulation are older than the engine: some stop its clock, and the drawn cross and action buttons of most
   do not answer the mouse. The engine's author rewrote these scripts; a game listed in `retrorecomp/gamewatch_start.py` starts with his, any other
   with its own.
4. **It plays the game without a window**, every button in turn for 30 seconds, then again in the delivered file: same pictures, same sound.

## The game

| | |
|---|---|
| Move | hold the console's body and drag |
| Buttons | click them; the keyboard and a controller work too (the menu's Keys page lists them) |
| Size | the mouse wheel, or the menu: 30 to 400 %, by 10 |
| Menu | right click, Esc, F2, or Start on a controller: size, always on top, sound, keys, language, restart, quit. The game waits meanwhile |
| Keys page | F1 |

* The clear parts of the window are clear, and a click there reaches what is behind.
* The game goes on when another window has the focus: these consoles are clocks too, and read the PC's time.
* Place, size, sound and the game's scores are kept in `datas/games/<name>-<id>/console.ini`; the menu's language is the common one of
  `datas/Retro-Recomp.ini`.
* No quick states, no picture effects, no multiplayer.

**The script is limited**: it opens no file, loads no module or compiled code, and has a bound on its memory and on its work in one frame. A `.mgw` is a
program from a stranger, and is treated as one.

## The five measures

| Measure | |
|---|---|
| Native code | 0 %, by nature |
| CPU fidelity | not applicable: no processor of the console is in the file |
| Hardware fidelity | not applicable: an imitation, by its author's eye |
| Gameplay | not validated: no person has played a converted game yet |
| Physical latency | not measured |

## What is tested

Donkey Kong (Nintendo, Multi Screen), on Windows 11, 1 January 2027: 5,000 frames of a scripted game in which the score goes up, and the window itself on a
desktop nobody sees (clear corners, the menu, always on top, place and size kept). `tests/test_gamewatch.py` needs no game: it packs a small one of its own.

Not done: the other games, Linux, ARM and Android. On Linux the window would be an ordinary black one for now.

## Licences

gw-libretro and its retroluxury parts are under the zlib licence, Lua 5.3 under MIT, bzip2 under its own ([licenses/gw-libretro.md](../licenses/gw-libretro.md),
[UPSTREAMS.md](UPSTREAMS.md)). The player is ours, under MIT. An executable holds the player's own file and is not to be shared.
