## Arcade cabinets without a Start button: Start joins, it no longer plays (1.21)

The four-player cabinets of Teenage Mutant Ninja Turtles, Turtles in Time, Sunset Riders and Punk Shot have no Start button: an attack button joins, and the pad's
Start stood for it all the time, so that Start made a turtle jump in the middle of a game. Now a coin makes Start ready, to join or to continue, and once the player has
moved it does nothing until his next coin. With no coin put in, as on free play, it works as before.

- **What to know:** a coin put in during a game makes Start ready at once, so Start pressed before the continue screen still plays Button 1, until the next move.
  Sunset Riders keeps the credits of several coins: the ones after the first are used with an attack button.
  After a quick state is loaded, Start is ready until the player's first move.
- **Also:** Laser Ghost (System 18), whose trigger starts the game, follows the same rule. The games with a Start button do not change.
- **What moves:** the host stamps of the machines on the arcade player (Konami 68000, Konami GX400, Mitchell, System 16, 18, 24 and 32, X Board, Y Board), whose window file
  this is. No game stamp moves and no quick state is refused. In multiplayer, a game without a Start button made before this change and one made after it do not play together.
- **Proof:** `tools/arcade_start_selftest.py` (the rule's own text, no ROM).
