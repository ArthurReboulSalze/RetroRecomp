## Commodore Amiga 500 and 1200: the picture no longer shrinks for a moment (1.15.7)

When a game opened a display window larger than the one the conversion had measured, the picture grew in that frame and the window half a
second later. Meanwhile the larger picture did not fit at its scale and was drawn one whole scale smaller (at 2x in a window of 3x), then
jumped back. The window now grows in the same frame, at the same scale, and stays on the screen (`rrhk_amiga.inc`). In full screen, in a maximised window and where the
screen has no room for the larger size, nothing changes.

**What moves:** the game and host stamps of the Amiga and the Amiga 1200. No game computes anything differently.
