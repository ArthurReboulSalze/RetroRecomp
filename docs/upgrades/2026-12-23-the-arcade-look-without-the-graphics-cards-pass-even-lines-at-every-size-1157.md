## The Arcade look without the graphics card's pass: even lines at every size (1.15.7)

With **Variable refresh** (Direct3D 12) the CRT looks are drawn without the graphics card's shader. In the **Arcade** style, in a full
screen that is not a whole multiple of the picture (**Fit**), darker bands crossed the picture every few lines: the style's mask had
a dark row of its own, fixed to the screen, that drifted against the game's lines. The mask's shade is now even, and the lines are
too, at every size. The total light is unchanged. Arcade machines start in that style, so the Neo Geo showed it first; any machine
at the same settings had it. The curved looks drawn this way use the same mask and are a little more even. With the graphics
card's shader (Direct3D 11, OpenGL) nothing changes ([HOST_KIT D35](HOST_KIT.md#d35)).

**What moves**: the host stamps of every machine on the player shell and of Adventure (ScummVM), whose runtime copies the same
file (`tests/stamp_moves.json`). No game stamp: games are upgraded, not converted again.
