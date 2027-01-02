## Disk space: what earlier versions left is removed by itself (1.21)

Up to 1.15.6, Retro-Recomp kept the work folder of every Amiga 1200 game it converted, 300 MB each: on a library of 2,092 games, 53 GB.
An installation now cleans up after its earlier versions, without a question: once after the update, then every week, in the
background and never during a conversion (the command line's too), an update, a game or a match. It also waits while a list
is scanned and while the first start moves the covers, so that they do not share the disk.

- **What goes:** the work folders of finished conversions; those of failed or stopped conversions nobody touched for 30 days; the
  engines of former versions (Amiga, Atari ST, Commodore 64, Nintendo 64, X68000), after 30 days too; the check traces (`vdp.csv`) in
  the reports of the Master System and the Game Gear; four old copies of the converter's own lists.
- **What stays:** everything else. Games, saves, memory cards, quick states, last sessions, settings, play records, reports, covers,
  BIOS files and what your conversions learned are not in the list, and the clean-up looks at nothing that is not in it. It follows no link.
- **Only work folders it can prove finished go at once:** the game is there, and every file of the folder is older than the game and than
  its report. A work folder in which you put your games stays, whole.
- The log says so: when it begins to look (once a version; measuring the folders can take minutes), when it begins to remove,
  and at the end: « 53.3 GB freed: work folders of finished conversions (179). » Options › Disk space shows that last line
  under its button, which still works as before.
- A source tree is left alone. `--keep-build` keeps a folder after its conversion, not for ever: the next clean-up of an installation
  takes it as any other, unless its window is started with `RETRO_RECOMP_KEEP_BUILD=1`.
- **What moves:** no stamp, no game to convert again.

The rules in full: [BUILDING.md](BUILDING.md#build-folders).
