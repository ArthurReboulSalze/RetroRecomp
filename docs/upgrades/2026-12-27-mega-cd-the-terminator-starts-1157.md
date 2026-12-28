## Mega-CD: The Terminator starts (1.15.7)

The conversion of The Terminator stopped on "the native machine did not start". The message named a consequence. The game itself went wrong in our machine,
interpreted or native, on two points where the console does something else:

- **The program counter has 32 bits.** The 68000 shows 24 of them on its bus, and our engine kept only those. The game runs at `$FFFF0600`, takes an address
  from the program counter and clears its memory until it meets another address, written in full: the two never met, and the loop erased the table of
  interrupts the BIOS keeps in memory. The upper byte is now kept, on both processors, wherever a program can see it.
- **The sound processor's bus is not granted while that processor is held in reset.** The game waits for this answer, and waited for ever on a black screen
  (measured on MAME 0.289 with a small cartridge of our own).

A third correction keeps such an accident from hiding its cause: one instruction read past the last address of the memory is left to the interpreter,
counted, where it made the whole native program refuse to start.

**What moves:** the **game stamp** of the Mega-CD, which already moves in this release. Its shared paths wait for a new confirmation: the engine that uses them is another one.

**Quick states:** those a Mega-CD game made in 1.15.6 are refused once the game is converted again, as other changes of this release already do. **Saves are kept.**

**Proof:** `tools/megacd_machine_selftest.py` (the two answers with their positive controls, and the instruction at the last address) and
`tools/megacd_m68000_vectors.py` (6,791 vectors, none differs). The American disc was
converted: nothing interpreted on the two routes (2 x 7,200 frames), native and interpreted runs equal. Played by a script into the first level (9,000 frames),
5 instructions were interpreted and every frame is the same. Sonic CD (USA) converts
as before, nothing interpreted on its two routes. Not checked: the European disc, a play by hand, Linux.
