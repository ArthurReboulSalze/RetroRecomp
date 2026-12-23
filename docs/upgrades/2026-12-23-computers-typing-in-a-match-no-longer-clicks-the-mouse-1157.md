## Computers: typing in a match no longer clicks the mouse (1.15.7)

In a multiplayer match, a host whose gamepad stands for the mouse and who typed on the computer's keyboard (Ctrl+Alt+K) also moved and
clicked that mouse: with the default keys, S was a left click, D a right click and the arrows moved the pointer, on top of the letters. While
the host types, or holds Ctrl+Alt, only the gamepad moves and clicks now. Every PC of the match already played the same thing, and still does.
No released version had this: it came with **Acts as**, new in 1.15.7, and the X68000 is still in development.

- **Where it could happen:** the Amiga 500 and 1200 and the Atari ST with **Acts as: Mouse**, and the X68000's mouse games.
- **Playing alone, nothing changes, on any of the computers.** On the Amiga, the Atari ST and the X68000, the keys bound to the controls
  move and click the mouse of a mouse game, and stop doing so while the whole keyboard is the computer's (Ctrl+Alt+K) or while Ctrl+Alt is
  held, as before. The Commodore 64, the Amstrad CPC, the MSX, MSX2 and MSX2+ and the ZX Spectrum give their games no mouse: they only
  share the file, and nothing changes there in a match either.
- **Checked** without a game, on the real code of each computer's controls: the answer is the former one with the default settings, a
  gamepad button that the menu or a shortcut keeps from the game stays kept, and a player alone gets the same mouse. The adapters of the
  Amiga (with and without a CD32 pad), the Atari ST, the Commodore 64, the CPC, the MSX and the ZX Spectrum were compiled in
  `tools/hostkit_padkeys_selftest.py`, and the X68000's inside its own player in `tests/test_x68000_controls.py`. Not tried on two PCs.
- **What moves:** the **host stamps** of the Amiga 500, the Amiga 1200, the Atari ST, the Commodore 64, the Amstrad CPC, the MSX, the MSX2,
  the MSX2+, the X68000 and the ZX Spectrum. No game or build stamp, and no other machine's.
