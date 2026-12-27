## The Arcade look without the graphics card's pass: even lines at every size (1.15.7)

With **Variable refresh** (Direct3D 12) the CRT looks are drawn without the graphics card's shader. In the **Arcade** style, darker
bands could cross the picture every few lines: the style's mask had a dark row of its own, fixed to the screen, that drifted
against the game's lines. It showed most in a full screen that fits the picture to the screen (**Fit to screen**), but also in a
window and at some whole multiples (240 lines on 1200 rows). The mask's shade is now even, and so are the lines, at every size;
the light is the same on average. Arcade machines start in that style, so the Neo Geo showed it first; any machine at the same
settings had it. The curved looks of the Soft, Sharp and Light styles drawn this way use the same mask: they lose its fine dark
rows. With the graphics card's shader (Direct3D 11, OpenGL) nothing changes ([HOST_KIT D35](HOST_KIT.md#d35)).

**What moves**: the host stamps of every machine on the player shell and of Adventure (ScummVM), whose runtime copies the same
file (`tests/stamp_moves.json`). No game stamp: games are upgraded, not converted again.
