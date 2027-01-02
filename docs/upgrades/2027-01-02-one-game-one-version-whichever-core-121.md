## One game, one version, whichever core (1.21)

When you name another core for a machine (in Options, with « Reconvert with… », or by `--core`) and convert a game again, the new game now
replaces the version made with the former core. When it is not certain that a file is that version, both stay and the log says why.

- The new game keeps the former one's file name, even one you gave it, at its next conversions too. Before, a renamed game was left as it was
  (« same ROM ») or went back to its title.
- **Amiga:** the same install packed again (another collection, an `.hdf` of an `.lha`) counts as the same game. Before, it was built
  beside the first as « Game (2).exe ». Your saves, the pad, mouse port and CPU speed settings, the cover, the name given in the list, the
  favourite and the last date played go to the new version. Quick states, the last session and the play record (F12) do not.
- **Amiga:** two archives of one game in the same line are no longer converted at the same time, and the second is not built when the first
  gave the game already.
- **Master System, Game Gear, PlayStation, CD32, CDTV:** the save follows when the same ROM or disc is converted under another file name. It is
  copied, never over a save.
- Renamed copies made with the former core are removed without a question, to the Recycle Bin where the drive has one. Copies made with the
  same core are still asked about. A PAL copy beside an NTSC game stays.
- **PlayStation, CD32 and CDTV:** the exes do not say their core, only the conversion report does: a renamed game or a copy that no report
  names stays.
- Nothing is removed before the new game is in place and the saves are copied. If the conversion fails or is stopped, the former version stays
  as it was, its report included. If something cuts the work halfway, the next conversion of that game ends it. A version that is running stays
  too: convert the game again once it is closed.
- Whatever the core, a conversion no longer writes over an exe that holds another game, nor removes one made in another video standard.
- The log says it in one line: « Lotus 2: the vAmiga version was replaced by the RR-Chips one. »
- « Automatic » replaces nothing: a game already made keeps its core, and its copies stay.

The rules in full: [COMPILED_GAMES.md](COMPILED_GAMES.md#another-core-for-one-game).

- **What moves:** no stamp.
