## Commodore Amiga 500 and 1200: the gamepad can be the mouse (1.15.7)

Many Amiga games read the mouse and never the joystick, so a gamepad did nothing in them. As on the Atari ST, a new row at the top of
player 1's gamepad page, **Acts as**, says what the gamepad is for this game: **Joystick** (the default, as before) or **Mouse**.

As the mouse, the left stick and the directions move the pointer, Button A is the left click, Button B the right click and Start stays
the Return key. A control you gave a key of the Amiga keeps that key. The PC's own mouse still works, captured on a click.

- **With « Mouse port »** (player 2's gamepad page): on **Pad 2** the game never reads a mouse, so choosing **Acts as: Mouse** puts it
  back to **Auto**. Player 2's gamepad still takes the port when it is used.
- **In a match**, the row is each player's own and is never sent: what travels is the mouse's movement and clicks, the same on every PC.
  With one controller per player the computer's mouse is the host's, so a guest's gamepad stays a joystick; with shared controls, whoever
  plays can use it.
- **No such row on a CD32 install** for now: as the mouse, its gamepad would lose the CD32's other buttons, Play included.
- **What does not change:** a game left on Joystick, player 2's gamepad, the game's own saves, and the Atari ST, whose code the two
  machines now share. Quick states keep their format, but as with every update a game converted again refuses its older ones. The row is kept per game, in `pad-mode.cfg` beside its `player.cfg`.
- **Checked** on Arkanoid through a virtual gamepad, alone and with two copies in a match on one PC (both tiers). Not yet tried on two PCs.
- **What moves:** the **host stamps of the Amiga 500, the Amiga 1200 and the Atari ST**. No game or build stamp, and no other machine's.
