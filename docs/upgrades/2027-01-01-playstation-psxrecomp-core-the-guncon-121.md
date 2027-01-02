## PlayStation, PSXRecomp core: the GunCon (1.21)

A game that reads Namco's light gun can now be made with the PSXRecomp core: Point Blank, Time Crisis, Die Hard Trilogy 2 and the others of the table that Beetle PSX already
uses. The mouse or the pad aims, as on that core, with the same page (shape, size and colour of the crosshair) and the same buttons: the trigger, A and B, and a shot off the picture to reload.
A game that the pad plays too has the same « Port 1 » or « Port 2 » row. Die Hard Trilogy 2 asks for its own calibration first: Options, Controls, Calibrate Gun; do it again after a
change of core, where the gun may not read the same.

Konami's gun, the Justifier, is not in this core: its games stay with Beetle PSX, or are played with the pad where the pad plays them. In a multiplayer match every player has a pad; every game of the table can be played with one.
The « Port 1 » or « Port 2 » choice is the one made on the other core, and the other way round.

Hardware fidelity: this gun sees light wherever it is aimed in the picture, on a black scene too, where a console's GunCon may see none and the shot not count.
The choice « Automatic » is unchanged.

- **What moves:** the game stamp of the PlayStation's PSXRecomp core alone: its games are offered an update, and nothing changes in a game without a gun. The games of Beetle PSX do not move.
- **Proof:** `tools/psxr_controls_selftest.py` (the aim in three shapes of the picture, each button, a shot off it, one gun, two guns, a gun beside a pad), and Die Hard Trilogy 2 in its shooting range.
