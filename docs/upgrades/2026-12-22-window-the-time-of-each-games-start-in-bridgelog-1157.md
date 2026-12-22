## Window: the time of each game's start in bridge.log (1.15.7)

A player reported that a game started from the front-end sometimes freezes a moment before it opens, and no log said where the time went.
Each game started from the window (the front-end or Compiled Games) now leaves one line in `datas/logs/bridge.log`:

`2026-12-22 21:04:10 [game start] Game.exe: shared devices 12 ms, custom settings and logs 5 ms, process creation 1300 ms`

The first time is the reading of the other consoles' settings files (a wheel or a light gun set up there), the second the game's custom
settings and its new log, the third the creation of the process by the system. The line holds the game's file name, never its folder, and is
written after the game is started. The bundle of `doctor` already takes this file; the log panel and the online report are unchanged.

- **What moves:** no stamp.
