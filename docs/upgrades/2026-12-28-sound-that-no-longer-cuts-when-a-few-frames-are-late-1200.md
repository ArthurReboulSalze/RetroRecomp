## Sound that no longer cuts when a few frames are late (1.20.0)

In a game locked to the screen (« Sync to display »), a frame that took a little too long lost a whole refresh and the game never caught up: the sound, which the game makes, ran out and cut. On the PlayStation, the Nintendo 64 and every other machine, the frames that follow now win that time back. A game that is never late plays exactly as before.

- When cuts do come one after the other, the sound's reserve now grows three times faster (15 ms at a time instead of 5, still 60 ms at most). It is a delay the player adds only after a cut, and it goes away slowly, as before.
- A game that is too heavy for the PC all the time still cuts: it needs less work (a lower internal resolution), not more reserve.
- Counted on a made-up screen and sound card (`tools/hostkit_late_frames_selftest.py`): one frame of 25 ms in thirty cut the sound about twenty times a minute, now never. Physical latency is not measured.

**What moves:** the host stamps of every machine: a game made before keeps playing, and has the change once it is upgraded or made again. No game stamp.
