## Windows: a game on a network share keeps its saves (1.20.0)

A game started from a network path (`\\server\share\...`, not a drive letter) made the folders of its save one after the other and gave up on the
first two, which are no folders to make: Windows refuses to create a server's name or a share's root without saying « already there ». Most cartridge,
console and arcade games then kept no save and did not say so, F8 said « Cannot save game state », and the Nintendo 64, Amiga and Atari ST games did not
start. It was so in 1.15.6 and before; a mapped drive (`Z:\...`) was never concerned.

- **What happens now.** The folders are made, and the save is written like on a local disk (`rr_mkdir`, `native/platform_io.h`, for every machine).
- **Checked:** `tests/test_held_saves.py` saves and reads back a cartridge's file through paths of that shape, which failed before; no real NAS was used.

**What moves:** the host stamps of every machine, already moved in this release, and the quick-state keys that hold this file, moved too.
