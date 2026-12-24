## Bundles: several games of a small machine in one executable (1.15.7)

A bundle (« Coffret ») is one executable that holds several games of one small machine, already converted and checked, with a
small launcher in front of them ([BUNDLES.md](BUNDLES.md)). It opens on the last game played, and the F2 menu's « Switch game » tile
ends that game and starts another one of the bundle. The SG-1000 and the ColecoVision come first. Making one is a command for
now: `retro-recomp bundle NAME GAME GAME ...` ([COMMAND_LINE.md](COMMAND_LINE.md#bundle)).

- **No game is converted again to make a bundle.** Each game goes in as the very file its conversion published and checked, byte
  for byte; its report, its interpreter figures, its multiplayer identity and its stamps stay its own.
- **A game keeps one set of saves.** Started from a bundle, it keeps its settings, its custom settings, its quick states and its
  save slots in the folder of the bundle, beside the same game converted alone: a player goes from one to the other without losing
  a game.
- **A bundle is never taken for a game.** It has its own signature at its end; the batch and the games list never list it, set it
  aside or write a conversion over it, even where an old report names its file.
- **Games converted before this release are refused** by the command (« converted before bundles: convert it again »): their
  machine did not yet keep their files where a bundle says.

**What moves:** the **host stamps** of every machine: the kit's « Switch game » tile and its list, and where a game keeps its
files (`native/hostkit/hostkit_home.h`, read by the kit's settings and options). The **game stamps** of the SG-1000 and the
ColecoVision: their players take that folder too, and their profile says their games may go into a bundle. All of them already
move in this release: no game is converted again for this alone. Without a bundle nothing of it shows: the tile appears only on a
game a bundle started, never in a multiplayer match.

**Quick states:** not concerned (their format, names and place are the same).
