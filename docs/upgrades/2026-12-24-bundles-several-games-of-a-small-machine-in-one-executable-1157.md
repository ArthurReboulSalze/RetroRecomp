## Bundles: several games of a small machine in one executable (1.15.7)

A bundle (« Coffret ») is one executable that holds several games of one small machine, already converted and checked, with a
small launcher in front of them ([BUNDLES.md](BUNDLES.md)). It opens on a screen of the games' covers, the last game played
selected: Enter plays it, or another one. The same screen, from the F2 menu's « Switch game » tile, ends the running game and starts
another one of the bundle; the new game's window comes to the front (on Linux, a desktop may still keep it behind). The SG-1000, the ColecoVision, the Commodore 64 and the ZX Spectrum come first. To make one,
choose the games in Play's list, right click, « Make a bundle… »; or `retro-recomp bundle NAME GAME GAME ...`
([COMMAND_LINE.md](COMMAND_LINE.md#bundle)).

- **In the window.** The card shows the name, the icon, the games in the order you give them, and any game left out with its reason.
  The bundle then has its own row, with Play, Rename, Open folder and Delete. Deleting it keeps the single games and their saves.
  The front-end does not show bundles yet.
- **The icon Windows shows is the one the list shows.** A game whose cover was put in after its build (an adventure game, a new
  cover) could show the build's own icon in its card; so did a bundle.
- **No game is converted again to make a bundle.** Each game goes in as the very file its conversion published and checked, byte
  for byte; its report, its interpreter figures, its multiplayer identity and its stamps stay its own.
- **A game keeps one set of saves.** Started from a bundle, it keeps its settings, its custom settings, its quick states and its
  save slots in the folder of the bundle, beside the same game converted alone: a player goes from one to the other without losing
  a game.
- **A bundle is never taken for a game.** It has its own signature at its end; the batch and the scans never read it as one, set it
  aside or write a conversion over it, even where an old report names its file.
- **Games converted before this release are refused** (« converted before bundles, convert it again »): their
  machine did not yet keep their files where a bundle says.

**What moves:** the **host stamps** of every machine: the kit's screen of covers and its « Switch game » tile, the window brought to
the front after a switch, their words in the five game languages, and where a game keeps its files (`native/hostkit/hostkit_home.h`,
read by the kit's settings and options). The **game stamps** of the SG-1000, the ColecoVision, the Commodore 64 and the ZX Spectrum: their players
take that folder too (the Commodore 64's now makes its folders only below it, so a game on a network share starts), and their
profile says their games may go into a bundle. A ZX Spectrum game goes in with the snapshot or tape it keeps at its end, so the
copy a bundle writes out gives its original back as the game alone does. All of them already
move in this release: no game is converted again for this alone. Without a bundle nothing of it shows: the screen and the tile
appear only on a game a bundle started, never in a multiplayer match.

**Quick states:** not concerned (their format, names and place are the same).
