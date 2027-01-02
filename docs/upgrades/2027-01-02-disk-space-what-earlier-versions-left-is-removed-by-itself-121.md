## Disk space: what earlier versions left is removed by itself (1.21)

Up to 1.15.6, Retro-Recomp kept the work folder of every Amiga 1200 game it converted, 300 MB each: on a library of 2,092 games, 53 GB.
An installation now cleans up after its earlier versions, without a question: once after the update, then every week, in the
background and never during a conversion, a game or a match.

- **What goes:** the work folders of finished conversions; those of failed or stopped conversions nobody touched for 30 days; the
  engines of former versions (Amiga, Atari ST, Commodore 64, Nintendo 64, X68000), after 30 days too; the check traces (`vdp.csv`) in
  the reports of the Master System and the Game Gear; four old copies of the converter's own lists.
- **What stays:** everything else. Games, saves, memory cards, quick states, last sessions, settings, play records, reports, covers,
  BIOS files and what your conversions learned are not in the list, and the clean-up looks at nothing that is not in it. It follows no link.
- **Only work folders it can prove finished go at once:** the game is there, and every file of the folder is older than it.
- The log says it in two lines, one at the start, one at the end: « 53.3 GB freed: work folders of finished conversions (179). »
  Options › Disk space shows the last one under its button, which still works as before.
- `--keep-build` and a source tree are left alone.
- **What moves:** no stamp, no game to convert again.

The rules in full: [BUILDING.md](BUILDING.md#build-folders).
