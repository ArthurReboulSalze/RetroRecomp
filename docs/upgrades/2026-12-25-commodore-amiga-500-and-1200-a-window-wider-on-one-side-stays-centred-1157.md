## Commodore Amiga 500 and 1200: a window wider on one side stays centred (1.15.7)

A game shows the union of the display windows it opens. Pinball Dreams opens the standard window (320 lores pixels) for its tables and one 16
pixels wider, on the right only, for its menu: the tables were shown against the left edge, with the 16 pixels empty on their right. The
conversion now looks at where the full screens of its reference routes are drawn, and gives such a union the same margin on both sides when more
of them are nearer the middle that way. A game drawn off the middle (Sensible Soccer fills its wider window) keeps its window, and nothing is cut.
In play, a window wider on one side than a centred picture widens both sides.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_conversion.py`, `amiga_player.c`) and their host stamps
(`rrhk_amiga.inc`). The machine is untouched: same instructions, picture, sound and states. A game converted before keeps its picture until it
is converted again.
