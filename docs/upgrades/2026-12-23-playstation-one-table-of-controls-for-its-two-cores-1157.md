## PlayStation: one table of controls for its two cores (1.15.7)

Nothing changes for a player: the names, the default keys and buttons, and the left stick that drives the d-pad of a digital pad are the same.
They are now written once, in `native/psx_controls.h`, for Beetle PSX and for the core in development ([PLAYSTATION.md](PLAYSTATION.md)), so
the two can never differ.

- A conversion on the core in development now gives the finished game every default key of both pads, as Windows gives a key to a window, and stops if one
  does not reach its button of the pad its engine reads, or if Analog does not change that pad's mode. `tools/psxr_controls_selftest.py` does it without a
  ROM, on a keyboard with no Latin letter too. The focus of the window is not checked.
- On that core, Restart gives the new window the right to come to the front, and `controls.txt` says what a run's controls did, its window's focus included.

**What moves:** the PlayStation's game and host stamps, which already move in 1.15.7. No other machine's.
