## Nintendo NES: a save of another size is set aside, and the game starts (1.15.7)

A NES game whose save file had not its cartridge's size (cut short by a copy, or taken from another emulator) did not start: it closed at once,
without a window or a message, until the file was moved by hand. The file itself was never touched.

- **Now** the file is set aside whole beside its place, as `<file>.unusable-1`, `-2`..., the game starts with a blank cartridge, says « Save unreadable: set aside »,
  and saves again. The Datach's own save follows the same rule. It is the rule of the other machines.
- **A file that cannot be set aside** (another program has it open) is left alone for the run: « Save file in use elsewhere: nothing is saved ».
- **A sound save is read as before.** The size a cartridge keeps is computed as in 1.15.6, the 1 KB cartridges included, and the file has the same bytes.

**What moves:** the **game stamp** and the **host stamp** of the NES, which already move in this release: no game is converted again for this alone.

**Quick states:** kept.

**Proof:** `tests/test_nes_held_save.py` runs the save code of an exported game on an empty, a short and a long file, on one that cannot be moved, and on
a sound file of each of fourteen sizes from 128 bytes to 64 KB, none of which is set aside.
Zoda's Revenge - StarTropics II (a 1 KB save) converted with the change: with a file of 0, 300 or 8,192 bytes it starts, sets the file aside, says so on its picture (drawn
without a window) and saves; the game of before closed at once. Its save made by the game of before is read as it is.
