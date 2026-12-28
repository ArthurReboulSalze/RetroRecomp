## In-game menus answer at once on a screen locked to the game (1.20.0)

In a game locked to the screen (« Sync to display »: always so for a 50 Hz game with « Real full screen » on), the menus answered late: one and a half to three pictures after the press, up to 60 ms at 50 Hz. They now answer in less than half of that on Windows, from a gamepad and from the keyboard alike. On Linux it is so in every game, locked or not. In every game, locked or not, a press no longer waits for the end of the menu's own pause between two pictures either: it is read within a millisecond or two instead of 8 on average.

Two things about a direction held in a menu: it repeats at the same pace on every screen, and a keyboard that sends a held arrow as a release and a press again, thirty times a second, no longer races through the pages. An ordinary keyboard and quick presses are as before, and nothing of it acts in play.

The game itself is paced as before; on Linux, an X11 desktop without a compositor may show a torn line in a menu.

These are times from the press as the PC gives it to the picture handed to the screen, computed on a made-up screen (`tools/hostkit_menu_pace_selftest.py`, `tools/hostkit_menu_held_selftest.py`); physical latency is not measured.

**What moves:** the host stamps of every machine: a game made before keeps playing, and has the change once it is upgraded or made again. No game stamp.
