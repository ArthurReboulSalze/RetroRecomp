## Sega Saturn: a slow Sonic 3D Blast and fighters that vanished (1.20.0)

- **Sonic 3D Blast ran at about a third of its speed and its sound cut** from the end of its opening film on: its second SH-2 waits there in a loop that only its cache still holds, and the interpreter played that loop to the end. It now takes
  at once the turns that cannot find the signal (patch 55). The game's state is the same to the clock, field by field; a field took 47 ms on the development PC and takes about 8.
- **A fighter of Virtua Fighter Remix, or a side of the ring, went off the screen** for a picture, about once in a hundred. Both SH-2 keep their 3D matrices at the same addresses, each safe behind its cache, which native code does not have.
  The second one now has its own copy of those words, read again when the game empties its cache (patch 56): none lost on 7,592 pictures of three scripted fights. It is close to the console, not the same, so it is a list by game
  (`retrorecomp/saturn_words.py`), with this game only for now, and the report names it (`hardware_assumptions`, `sh2_own_words`).
- **The SH-2's 16-byte DMA copies** (Radiant Silvergun) are written again from Hitachi's manual alone (patch 30), as offered to sh2-recomp-core: a fixed destination now takes the four longwords at one address, and a longword boundary is enough, two points the manual leaves open. No game tried here is known to depend on them.
- **Discs the engine refused** (patches 57 to 65, one for each cause). Two are mstan's own, from later revisions of saturnllr: byte accesses to the interrupt status and addresses that repeat (NiGHTS into Dreams, Gex). The others were written
  from Sega's and Hitachi's manuals: the first stacks of a disc's header (Shining the Holy Ark), a write to the firmware's ROM (V.R. Virtua Racing), a sound processor started on an empty memory (Tomb Raider), code run from the picture
  memory (Virtua Cop 2; always by the interpreter, counted), transparency chosen by character or by dot (Gex), 16-bit sprites on a 640-dot screen and a rotated frame buffer (Sonic Jam).
- **The report names four more points no manual settles**, each counted (`hardware_assumptions`): `sound_68000_lost`, `vdp2_byte_writes`, `vdp2_byte_reads`, and `vdp2_code`, which says how many instructions ran from the picture memory.
- **What moves:** the Sega Saturn's stamp only. Its games ask to be converted again; quick states of the earlier files are refused, saves are kept.
