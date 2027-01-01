## LCD handhelds (Game & Watch), in development (1.21)

A new machine, `gnw`, offered in no installation yet: a player's own `.mgw` file becomes one executable that shows the whole console in a window of
its shape, clear around it. Emulated, 0 % native by nature, beside Adventure (ScummVM) ([GAME_AND_WATCH.md](GAME_AND_WATCH.md)). Players see nothing of
it for now but a line of the README.

The lists of machines call the last family « Emulated » in the place of « Adventure » (the owner's choice of 1 January 2027), in eight languages: ScummVM is in it, and
Game & Watch will be beside it.

On Linux x86-64 too: the console's shape on X11 and through XWayland, a plain black window under Wayland alone. Tried on hidden screens only, on no real desktop.

- **What moves:** no stamp of another machine. The new one has a player of its own (`native/gamewatch_player`); the host kit's shell is not touched.
  `native/platform_io.c` and `native/embedded_resources.h` have one more owner, with the same bytes.
