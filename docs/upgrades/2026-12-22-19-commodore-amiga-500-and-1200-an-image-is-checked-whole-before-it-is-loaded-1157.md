## Commodore Amiga 500 and 1200: an image is checked whole before it is loaded (1.15.7)

A quick state read from a file and the image of a match are checked before any part of them is loaded, and refused whole otherwise, the
game staying where it was: the sizes of every part, the match's saves entry by entry (the same check as the saves the host sends), the
state of the install's layer (what the install fixed is this game's own, its texts end, the Kickstart is the player's), the inputs, the sound, and the
machine's shape (its memory sizes, its drives, the parts of the emulated machine no game uses). An image no longer holds addresses of the
process that wrote it.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`native/amiga_machine/amiga_session.cpp`, `amiga_savefile.h`). A game converted
before is unchanged until it is converted again. What a game does is the same: ten installs on the interpreted machine (both routes, a quick
state each) give the same whole traces as before. Two seats of one match need the same build of the game, as always.

**Proof:** `tools/amiga_rollback_selftest.py` (both models): about 690 authored images and quick states refused with the machine's digest unchanged, 73
accepted ones run, and a real one loads and plays the same; `--sanitize` runs it all under the toolchain's AddressSanitizer. **Not covered:** the values inside
vAmiga's own state are its own to judge; `--mutations` counts what random bytes there do, and proves nothing.
