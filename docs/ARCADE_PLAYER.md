# The shared arcade player and conversion loop

For maintainers who add an arcade machine. One program, one host-kit adapter and one conversion loop serve every arcade machine that joined after 1.12.1.
The Neo Geo, the CPS-1 and the CPS-2 keep their own files. The contract is in two files, and **they win over this page**:

- `native/arcade_player/arcade_board.h`: what a board gives to the player (`ArcadeBoard`) and what it receives (`ArcadeInputs`);
- `retrorecomp/arcade_machine.py`: what a machine declares to the loop (`ArcadeMachine`).

Eight machines run on it, all supported from 1.15.0: the Sega System 16 (the first one) and System 18, System 24, System 32, X Board and Y Board, and Konami's 68000 and GX400 boards.
A ninth, [Mitchell's Kabuki board](MITCHELL.md), is supported from 1.20.0.

## What is where

| File | What it does |
|---|---|
| `native/arcade_player/arcade_core.c` | controls and switches to ports, the frame, states, snapshots, digest; no window, no file |
| `native/arcade_player/arcade_main.c` | the program: ROMs out of the executable, headless runs, traces, report, quick states, snapshot check |
| `native/arcade_player/arcade_dip_page.c` | the page of the DIP switches |
| `native/arcade_player/arcade_saves.c` | what a cabinet keeps without power, in one file a set, over the cartridge machines' `cart_save.c` |
| `native/arcade_player/arcade_hints.c`, `retrorecomp/arcade_hints.py` | what a play teaches the next conversion (F12): the game's side and the converter's |
| `native/hostkit/adapters/rrhk_arcade.c` | the host kit's contract over the core ([HOST_KIT.md](HOST_KIT.md)) |
| `retrorecomp/arcade_game.py` | the set's tables (`arcade_game.c`), the ROM pack, the resources, the CMake text |
| `retrorecomp/arcade_conversion.py` | the loop and the report |
| `tools/arcade_player_selftest.py` | the core with a made-up set and a small board, without a ROM |
| `tools/arcade_start_selftest.py` | the pad's Start on a cabinet without a Start button, without a ROM |

## What a machine writes

1. `arcade_board()`: one table. A frame is a function of the state and of the inputs, and nothing else. The state is one block with its own mark, checked whole before
   anything changes.
2. One `ArcadeMachine`: read the set, refuse it or not, write the board's sources and a CMake library named `board`, merge what the runs observed.
3. Its own quick-state number, its path and feedback choices, its page.

The board receives MAME's port values, with the switches in them, and never a pad. The player owns the pads, the keys, the preferences and the
positions of wheels, throttles and dials. Those positions are in the states and in the digest, beside the board's.

## What a conversion proves

Every route runs twice in the same build: once with every processor that has native steps interpreted (the fresh reference), once native. Registers, RAM, pictures and
sound must be the same at every frame. The compressed file is replayed against the same reference. A quick state goes on in a fresh process, a
truncated one is refused, and the multiplayer snapshots replay 120 frames from four moments. A board that stops (`stopped`) fails the run with its reason.

Each processor has its own two counters, by role (main, sub, sound...), and they are never added. A device run by an emulator on purpose has the role `device`: the report
says « emulated » and it is in no native share. All this says nothing of hardware, of a whole game or of latency.

## What a play teaches (F12)

While « Record fallback hints » is on, the board keeps the places where a processor ran an instruction without a native step, as in a conversion's run. When the game closes, one walk
gives them to the recorder, which writes the private file beside the game (`datas/fallbacks`). Nothing is written during a frame, a game with nothing to say writes no
file, and a match teaches nothing. The next conversion takes the file in and gives its rows to the translation. It then checks the native code against its fresh reference as always.

- **The format is one for every board** (`arcade_hints.h`), in the numbers 14 to 16, which the CPS-1 uses in its own files with another meaning.
- **A board gives its rows in `each_observed`**, with `rr_observed_each` for a 68000 and `each_seen` for a Z80. It leaves out the ROM regions the conversion translates whole: they
  would teach nothing and put program bytes in a file, decrypted ones on an encrypted board. An offset in a banked sound ROM carries no byte of it. Code in RAM is kept as its instruction's bytes.
- **A machine names its reader in `ArcadeMachine.hints`** (`arcade_hints.document` for the common rows). Without `each_observed` a play teaches nothing and F12 stays off: today the System 16 and 18, the Konami 68000 boards, the GX400, the X Board, the Y Board, the System 24, the System 32 (its sound Z80 only) and Mitchell's board have both. The System 24 keeps the places of its encrypted program as numbers only
  ([SEGA_SYSTEM24.md](SEGA_SYSTEM24.md), section 3).
- **The rows have no provenance.** They serve the conversion that reads them. The library's observations do not receive them, and they are never shared.
- **Shown on one set (3 December 2026).** No set of the library leaves anything to the interpreter, so the sound program of Aurail was translated on its first 1 KiB only, and the conversions
  played the attract mode only. A played session of 1,800 frames ran 13,483,569 Z80 instructions interpreted. Recorded, it gave 944 offsets, and none after the next conversion, with the same trace as before and as the
  reference. A window closed normally (hidden, SDL's dummy drivers) also wrote its file. Rows of code in RAM are checked by `tools/arcade_player_selftest.py` and `tests/test_arcade_hints.py`, and by games: TwinBee ([KONAMI_GX400.md](KONAMI_GX400.md), section 4.3) and three of the System 24, whose whole program runs in RAM.
- A file of another machine or a damaged one gives nothing. A row for an unknown processor, or an impossible one, is left out. If the rows exceed a bound of the translation, the conversion goes on without them and says so.

## Command line of a game

`--headless --set-guns --frames N --script FILE --trace FILE --report FILE --reference --pcm FILE --save-state FILE --save-at N --load-state FILE --ignore-load-error --checkpoint N
FILE --capture FOLDER --capture-every N --performance-report FILE --measure-from N --snapshot-check --dips PORT:VALUE,...`

A script line is `frame p1 [p2 ... p6] [aSLOT=VALUE ...] [gN=X,Y | gN=off ...]`: pad words in hexadecimal, held until the next line. `--set-guns` first plays the
set's own gun adjustment (`ArcadeGame.gun_setting`, [HOST_KIT D49](HOST_KIT.md#d49)) unseen, then starts again from frame 0 with the memory it wrote, as the window does on a
first start. A trace line is
`frame,cpu,ram,image,pcm,values`.

## Limits

- The window reads four pads. Boards may have six players: the two last ones do nothing.
- Analogue controls move from the two sticks and the keys (the rules are in `arcade_core.h`). The accelerator and the brake are one analogue word each, and a session carries both
  (words 2 and 3 of the seat's four). The host kit makes them ([HOST_KIT.md](HOST_KIT.md#d40)): a wheel's pedals or a
  gamepad's triggers once set up on F2's « Wheel and pedals » page, else the right stick pushed up and pulled down, or a button the game
  itself does not read (the first free one: Button 3 on a game of two buttons); nothing on the screen says which. A
  mouse does not turn a dial or a trackball yet. The owner drove and flew five games with a pad; nobody has tried a real wheel.
- A gun set has two pages of its own in F2, the gun's and the DIP switches' ([HOST_KIT D46](HOST_KIT.md#d46)).
- The cabinet's inside buttons are the rows « Test » (key 0) and « Service » (key 9) of player 1, without a pad button until one is bound. Their names are the
  cabinet's and are not translated. A board that reads its test switch at power-on wants the key held through Shift+F1.
- Screen 0 only.
- **A spring** (`ARCADE_SPRING`: a bat, a handle that comes back): the right stick's X or Y says where it goes, or two buttons the game does not read, and it moves by `key_delta` a frame at most, so a
  lever whose notches the game counts passes every one. A set with pedals cannot have one (they use the same two words of a seat): the generator refuses it. Nobody has tried one by hand.
- **A gun off the picture keeps its place** and the board is told (`ArcadeGun.offscreen`). The place is the core's (`arcade_core.c`), in the quick states, the snapshots and, in a gun set,
  the digest: a frame that a match runs again gives the board the place it had. A quick state of an earlier development build is refused.
- **A gun in the window is a share of the picture** (`ArcadeGun.share`, `arcade_gun_x` and `arcade_gun_y` in a board), because the kit's units are a 4:3 picture's (299 across for 224 lines), not the
  board's pixels: until 3 December 2026 the shots fell short of the reticle, by 21 pixels at the right edge of a 320-pixel picture. Scripts give pixels (`g0=X,Y`).
- **A control that keeps its place** (a two-position gear lever, MAME's PORT_TOGGLE): the machine names it in `controls(game)['toggles']`, by port and mask. Each press changes it.
  Its place is in the states, the snapshots and the digest, and a restart puts it back at rest. Most games do not show where it is, so the window says it at each change when the
  machine gives the control MAME's name (`toggle_notices` in `arcade_game.py`): « Gear: High », « Gear: Low ».
- **A control that depends on a switch** (a coin slot, MAME's PORT_CONDITION): `controls(game)['when']`, with the switch's port, mask and value. The catalogues do not carry MAME's
  conditions on controls: a machine whose driver has some names them there.
- **A route the game does not answer** is in the report's `route_warnings` and in the log. It is not refused. Two cases have words of their own: the whole trace is attract's, or only its pictures
  are (many programs copy their input ports to RAM even when they ignore the player). The quick level has no attract route: nothing is compared there, and the report's
  `qualification_scope.routes` says so. A game that answers and then stays on a set-up screen (the old build of Line of Fire) escapes both: **only the pictures show it**.
- A cabinet's memory that changes at every frame is written once a minute and when the game closes: a crash loses up to a minute of it. Whether a game keeps its scores
  there is the game's own business (several rebuild their table at every start).
- Lamps, motors and rumble are not carried.
