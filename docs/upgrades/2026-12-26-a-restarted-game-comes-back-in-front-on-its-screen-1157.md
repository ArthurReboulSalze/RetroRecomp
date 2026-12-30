## A restarted game comes back in front, on its screen (1.15.7)

After a restart, some games came back behind another window, and in the middle of the first screen. Those are the games that open a new window
to restart: the Amiga's games on both cores, the Atari ST and the Nintendo 64, the PlayStation's on PSXRecomp, a Neo Geo changing between Arcade and Home or console (F11), the
Master System and the Game Gear. The other machines restart in the window they have.

- **In front, once.** The new window takes the place of the old one: same screen, same position and size, full screen or maximized as
  before. If that screen has been unplugged, the window opens as on a first start.
- **One window at a time.** The new run starts only when the old window is closed and the saves are written.
- **What is still held does nothing.** A key or a pad's combination held through the restart acts again only once it is let go: F11 held
  does not change the mode twice, Start+Back held does not restart twice. A keyboard that repeats a held key as a release and a press is
  understood too.
- **A restart that fails is said.** The game shows « The game could not restart » and goes on. On Linux, where the old run is already
  closed by then, a message box says it.
- **Linux: Restart restarts.** On the Amiga, the Atari ST and the Nintendo 64 it only closed the game. It now starts again in the same
  process, so a bundle, Steam or a terminal still follows it. A desktop may still keep the window behind another one, and under Wayland it
  chooses the place.
- **In a multiplayer match** nothing changes.
- **On Android** (games in test there) the app opens the game again, for every machine that needs it and not the Neo Geo alone.

**What moves:** the **host stamps** of every machine (the kit's window and its restart, `native/hostkit/shell/rrhk_restart.inc`) and the
**game stamps** of the machines whose own program asks for it: the Amiga, the Amiga 1200, the Atari ST, the Nintendo 64, the Neo Geo and the PlayStation. All of them already move in this release:
no game is converted again for this alone. No game computes anything differently.

**Quick states:** not concerned.
