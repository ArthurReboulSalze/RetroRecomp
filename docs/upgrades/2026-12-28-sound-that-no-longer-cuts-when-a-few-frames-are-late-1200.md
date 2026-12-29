## Sound that no longer cuts when a few frames are late (1.20.0)

In a game locked to the screen (« Sync to display »), a frame that took a little too long could lose a whole refresh, and the game never caught up: the sound, which the game makes, ran out and cut. On the PlayStation, the Nintendo 64 and every other machine, the frames that follow now win that time back. A game that is never late plays exactly as before.

How much changes depends on the screen's driver:

- **A screen that makes each picture wait its turn:** one frame of 25 ms in thirty cut the sound more than twenty times a minute, now once at most.
- **Windows, as Direct3D presents (one picture in advance):** a single late frame already cost nothing. What cut was several in a row, or a long one: about twelve cuts a minute, now a few in the first minute and then rarely.
- **OpenGL with two or three pictures in advance, and Wayland:** a late frame alone already cost nothing, and still does. On Wayland several in a row cut the sound less (on the made-up screen, three late frames in a row for 40 seconds: 2 cuts instead of 10).

- When cuts do come one after the other, the sound's reserve now grows three times faster (15 ms at a time instead of 5, still 60 ms at most). It is a delay the player adds only after a cut, and it goes away slowly, as before.
- A game that is too heavy for the PC all the time still cuts: it needs less work (a lower internal resolution), not more reserve.
- Master System, Game Gear, SG-1000, ColecoVision, MSX, Amstrad CPC and ZX Spectrum keep a shorter reserve: a first late frame can still cut once, then no more.
- All of this is counted on made-up screens and a made-up sound card (`tools/hostkit_late_frames_selftest.py`), not on real ones. Physical latency is not measured.

**What moves:** the host stamps of every machine: a game made before keeps playing, and has the change once it is upgraded or made again. No game stamp.
