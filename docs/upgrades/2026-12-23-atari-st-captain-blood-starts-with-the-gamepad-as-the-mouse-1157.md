## Atari ST: Captain Blood starts with the gamepad as the mouse (1.15.7)

Captain Blood reads the mouse and never the joystick. A game converted by this version starts with player 1's gamepad as the mouse, so it
can be played with the stick without opening a menu first. **Acts as**, at the top of player 1's gamepad page, puts it back to Joystick, and
a choice made there is kept for the game, as before.

- **Where it comes from:** a small reviewed list (`PAD_MOUSE` in `retrorecomp/atarist_notes.py`), keyed by the SHA-256 of the game's disk
  images, whatever file holds them. Only the exact disks that were tried are in it, one set today; every other game starts on Joystick.
- **The report names it:** `pad_acts_as` says which device the gamepad starts as, and why.
- **What does not change:** the PC's own mouse is still captured on a click, not at launch. A game already converted keeps what it has.
- **What moves:** the **game and host stamps of the Atari ST**, both already moved by this version. No other machine's.
