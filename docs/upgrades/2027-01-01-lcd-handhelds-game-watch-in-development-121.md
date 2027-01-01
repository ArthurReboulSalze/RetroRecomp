## LCD handhelds (Game & Watch), in development (1.21)

A new machine, `gnw`, offered in no installation yet: a player's own `.mgw` file becomes one executable that shows the whole console in a window of
its shape, clear around it. Emulated, 0 % native by nature, beside Adventure (ScummVM) ([GAME_AND_WATCH.md](GAME_AND_WATCH.md)). Players see nothing of
it for now but a line of the README.

The lists of machines call the last family « Emulated » in the place of « Adventure » (the owner's choice of 1 January 2027), in eight languages: ScummVM is in it, and
Game & Watch will be beside it.

On Linux x86-64 too: the console's shape on X11 and through XWayland, a plain black window under Wayland alone. Tried on hidden screens only, on no real desktop.

A `.mgw` is a stranger's program, and its limits were reviewed before the machine opens: every object the engine lends to a script is checked, sounds and
pictures are in the memory budget, a script that never ends closes the game with the reason, and a script error no longer stops a game for good (that fault was
the engine's: one failed step, and the game's own step was never called again). Lua is 5.3.6, in the place of the 5.3.0 the engine carries.

A game with no cover takes the Game & Watch icon of the owner's set, as on every machine.

- **What moves:** no stamp of another machine. The new one has a player of its own (`native/gamewatch_player`); the host kit's shell is not touched.
  `native/platform_io.c` and `native/embedded_resources.h` have one more owner, with the same bytes.
