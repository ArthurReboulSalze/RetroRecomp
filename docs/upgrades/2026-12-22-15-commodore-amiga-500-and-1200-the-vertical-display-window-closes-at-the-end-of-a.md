## Commodore Amiga 500 and 1200: the vertical display window closes at the end of a short frame too (1.15.7)

Contributed by Lorenzo Castelletta (GitHub pull request 24).

vAmiga closed the vertical display window on its stop line or on line 312 (PAL) or 262 (NTSC), the last line of a long frame only. Once an
interlaced screen ends on a short frame, the long-frame bit stays 0 and every frame is short: a window whose stop line lies past the frame never
closed, bitplane DMA ran through the vertical blank and the Copper lost most of its slots. Alien Breed: Tower Assault (AGA) sets its title's 256
colours before its bitplane pointers; they came about 38 lines late and the title and the menu began 18 lines low over stale data. The window
now closes on the last line of every frame, as vAmiga's own earlier line did (`Sequencer::eolHandler`, `amiga_vamiga.py`; the shadow bus model in
`native/amiga_machine/amiga_bus.cpp` follows). A long frame's last line is the same line as before; only short frames, and NTSC long frames of
263 lines, can behave differently.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_vamiga.py`, `amiga_knowledge.py`, `native/amiga_machine/amiga_bus.cpp`),
in the same `GENERATOR_REVISION` 4 as the section above. A game converted before is unchanged until it is converted again. Every Amiga state of
an earlier build is refused, as between any two Amiga builds.

**Proof:** 18 installs (8 Amiga 1200, 10 Amiga 500), both routes, 3,600 frames, whole traces (registers, memory, picture and sound of every
frame) with and without this change: 17 equal; Alien Breed: Tower Assault's title, broken on 1.15.6's layout, is drawn whole. vAmiga made
the line a long frame's on purpose with its NTSC overscan fix of 29 December 2024 (its issue 852, which says nothing of this line);
a screen that keeps its window open across the end of a short frame into the next one's first lines would now lose those lines. None
of the 18 does.
