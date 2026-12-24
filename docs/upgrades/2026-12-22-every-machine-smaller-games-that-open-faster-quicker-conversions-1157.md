## Every machine: smaller games that open faster, quicker conversions (1.15.7)

Nothing is removed from a game: the same pictures, menus and options, and the same frame states and speed as before.
The times and percentages below are development measurements: one Linux PC, a few games, during the work. They are not a qualification, and
another PC gives others.

- **Smaller games.** The linker leaves out the functions and tables nothing refers to, on Windows as on Linux. On Linux a game written in
  C only no longer carries unwind tables (`native/cmake/build_common.cmake`), and a game built with the system's compiler is stripped, as the
  kit's are. The menu's pages are compiled for size. Published sizes: Super Mario Bros. 1,147,291 to 1,112,015 bytes, Actraiser 2
  2,341,487 to 2,292,923 (Retro-Anvil, Linux); a Master System program 1,666,550 to 1,483,470 with the system's GCC.
- **Smaller still on Linux, and without loss.** The window's icon (256 x 256) is stored in less room and every pixel comes back
  as it was; it is unpacked beside the opening of the window, in about 5 ms of another core. A Game Boy game's C files carry no unwind
  tables either: no exception crosses them. Free programs, before and after: 240p Test Suite 1,090,887 to 1,071,979 bytes (NES) and
  1,545,018 to 1,495,454 (Game Boy), uCity 2,775,603 to 2,706,191 (Game Boy Color), Super Boss Gaiden 1,434,160 to 1,417,488 (Super
  Nintendo), Bomb on Basic City 3,409,433 to 3,392,493 (Mega Drive).
- **The icon's decoder is our own code** (`native/hostkit/shell/rrhk_icon.inc`, MIT): no library is added to a game. Applying a cover to a
  converted game knows the new form and the earlier one; the room left for the icon is zeros, which UPX packs to next to nothing.
- **The Z80 machines, on Windows as on Linux.** A game no longer carries the table of the instruction at each position of its ROM, nor the
  sorted list its RAM code is looked up in: a position finds its instruction the first time it runs and keeps it, through a search table
  built at the start. Silver Valley (Master System) 1,844,026 to 1,539,222 bytes, Inkfall (ZX Spectrum) 1,170,150 to 1,104,306. The step
  reads its bank without going through memory: about 2 % less time for the same frames.
- **Games open faster on Linux.** The search for the pads (about 0.1 s) runs beside the opening of the window, the graphics card and the
  sound, and is over before the first frame. A run of one frame, from start to exit: 238 to 159 ms (NES) and 268 to 191 ms (Super
  Nintendo) on Wayland. On Windows SDL ties that search to the thread that reads the events: unchanged. So is
  Linux on another processor than x86-64: SDL's list of hints has no lock, and the search counts on writes seen in their order (`rrhk_main.c`).
- **No flash at the opening on Linux.** SDL replaces the window it is given when it opens OpenGL, and the first one was seen for an
  instant (in full screen, the picture went full screen twice). The window now opens hidden and is shown once, when it is ready.
- **UPX 5.3.1.** The bundled packer is the official 5.3.1, for Windows and Linux, in place of 5.3.0. With 5.3.0, about one Linux game in 370
  could not start once compressed, by where its code ended in memory (upx/upx#18967): the replay of the delivered file caught it and the
  game was published uncompressed, about three times larger. Such a game is now compressed like the others.
- **Quicker conversions.** The NES plays its test routes side by side (19 s to 7 s of a 54 s conversion); a route that comes after new
  code found in RAM is run again in order, so what is learned is the same. The compiled-code cache shares the player shell's objects
  between games ([BUILDING.md](BUILDING.md#compiled-code-cache)); a build with it still gives the same bytes as one without.
- **Checked:** conversions on Linux with Retro-Anvil and with GCC (NES, Super Nintendo, Master System). For Windows, an NES game
  cross-built with clang and lld and run under Wine gave the same frame states before and after; no conversion was run on Windows itself.
- **What moves:** the **build, host and game stamps of every machine** (the icon belongs to every game). The quick states of 1.15.6 keep
  loading as far as this change goes: it moves no quick-state key. An
  existing export stays playable; converting it again gives it the new size and opening.
