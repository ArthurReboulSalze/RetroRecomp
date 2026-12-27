## Commodore Amiga 500 and 1200: the host's mouse works in a match (1.15.7)

In a multiplayer match the host's mouse was sent to every PC, and the game never saw it: port 1 held player 2's joystick for the whole
match. A mouse game such as Arkanoid could not be played with the mouse. It can now, the same on every PC.

- **Who has port 1 in a match.** The mouse, until player 2's gamepad is used; from then on player 2, as in a two-player game such as
  Lotus 2. Only a click of the host's mouse, while player 2's gamepad is at rest, gives the port back to the mouse: a mouse that is only
  nudged never takes it from player 2. A CD32 install starts with player 2's pad. Each player's own **Mouse port** row does not count in a match.
- **After a rollback**, a mouse button or a gamepad's second button could stay as the frames taken back had left it, and the PCs then no
  longer played the same game. Both now start afresh from what was held at that frame. A quick state gains the same.
- **Checked** on Arkanoid with two copies on one PC (the game's memory and picture, the mouse moved and clicked against left still; both
  the delay and the rollback tiers), and on an authored program for both Amigas. Not yet tried on two PCs.
- **On a CD32 install**, each of the pad's seven buttons takes the port from the mouse; before, yellow, green, forward, reverse and Play did not.
  Letting one of those five go does not take the port, so a click made in that very frame is seen.
- **When « Mouse port » changes**, playing alone, a button held at that moment no longer stays pressed in the game.
  The same when a quick state or a rewind goes back to a moment saved under another choice: the row chosen now holds, and a button of the
  other device that was held in the state is not pressed.
- **What does not change:** a match played on two gamepads while the host's mouse is not captured, the mouse alone, and the game's own
  saves. Once the host has clicked in the window, the port is the mouse's until player 2's gamepad is next used, and a joystick game can
  read that mouse's movement as a direction. Quick states keep their format, but as with every update a game converted again refuses its
  older ones. A guest's own mouse is still not carried.
- **What moves:** the **host and game stamps of the Amiga 500 and the Amiga 1200**. No build stamp, and no other machine's.
