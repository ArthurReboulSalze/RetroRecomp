## Commodore Amiga 500 and 1200: a key no longer quits a game (1.15.7)

Some installs ended the game a moment after the first key was pressed, as if the player had asked to quit: Project X SE, Unreal and the
Turtles' coin-op game among them. Their own keyboard handling reads code 0 right after a key, and the install took 0 for its debug key.
The real WHDLoad always replaces that key with one no keyboard sends; the converted games now do the same. A game made earlier needs one new
conversion.

- **Quick saves made before are refused** with « No compatible quick state to load », and the file is left as it is: the state's key
  includes the machine's code that changed.
- **What moves:** the **game stamps of the Amiga 500 and the Amiga 1200**. No other machine's.
