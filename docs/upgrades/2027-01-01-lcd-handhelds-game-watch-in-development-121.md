## LCD handhelds (Game & Watch), in development (1.21)

A new machine, `gamewatch`, offered in no installation yet: a player's own `.mgw` file becomes one executable that shows the whole console in a window of
its shape, clear around it. Emulated, 0 % native by nature, beside Adventure (ScummVM) ([GAME_AND_WATCH.md](GAME_AND_WATCH.md)). Players see nothing of
it for now but a line of the README.

- **What moves:** no stamp of another machine. The new one has a player of its own (`native/gamewatch_player`); the host kit's shell is not touched.
  `native/platform_io.c` and `native/embedded_resources.h` have one more owner, with the same bytes.
