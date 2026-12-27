## Atari ST: the gamepad can be the mouse (1.15.7)

Some Atari ST games read the mouse and never the joystick: Captain Blood, for one, where a gamepad did nothing useful. A new row at the
top of player 1's gamepad page, **Acts as**, says what the gamepad is for this game: **Joystick** (the default, as before) or **Mouse**.

As the mouse, the left stick and the directions move the pointer, Button A is the left click, Button B the right click and Start stays
the Return key. A control you gave a key of the Atari keeps that key. The PC's own mouse still works, captured on a click.

- **In a match**, the row is each player's own and is never sent: what travels is the mouse's movement and clicks, the same on every PC.
  With one controller per player the computer's mouse is the host's, so a guest's gamepad stays a joystick; with shared controls, whoever
  plays can use it.
- **What does not change:** a game left on Joystick, player 2's gamepad, saves and quick states. The row is kept per game, in
  `pad-mode.cfg` beside its `player.cfg`.
- **Changing the disk** still needs the keyboard (Ctrl+Alt+Page Down for the next one).
- **What moves:** the **host stamp of the Atari ST** only. No game or build stamp, and no other machine's.
