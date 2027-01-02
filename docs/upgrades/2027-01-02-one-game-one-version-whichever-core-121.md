## One game, one version, whichever core (1.21)

When you name another core for a machine (in Options, with « Reconvert with… », or by `--core`) and convert a game again, you now end with one
version of it: the new one. This holds for every machine with several cores.

- The new game replaces the one made with the former core and keeps its file name, even one you gave it, at its next conversions too.
  Before, a renamed game was left as it was (« same ROM ») or went back to its title.
- **Amiga:** the same install packed again (another collection, an `.hdf` of an `.lha`) counts as the same game. Before, it was built
  beside the first as « Game (2).exe ». Your saves, the pad, mouse port and CPU speed settings, the cover, the name given in the list, the
  favourite and the last date played go to the new version. Quick states, the last session and the play record (F12) do not.
- Renamed copies made with the former core are removed without a question, to the Recycle Bin where the drive has one. Copies made with
  the same core are still asked about, and a PAL copy beside an NTSC game stays.
- Nothing is removed before the new game is in place. If the conversion fails or is stopped, the former version stays as it was, its
  report included. A version that is running stays too, and the log says so: convert the game again once it is closed.
- The log says it in one line: « Lotus 2: the vAmiga version was replaced by the RR-Chips one. »
- « Automatic » changes nothing: a game already made keeps its core, and its copies stay.
- Two files of one Amiga game in the same batch: the second is no longer built when the first is finished.

The rules in full: [COMPILED_GAMES.md](COMPILED_GAMES.md#another-core-for-one-game).

- **What moves:** no stamp.
