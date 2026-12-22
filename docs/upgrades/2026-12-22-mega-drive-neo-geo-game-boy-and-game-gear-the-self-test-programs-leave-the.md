## Mega Drive, Neo Geo, Game Boy and Game Gear: the self-test programs leave the stamps (1.15.7)

46 C files of `native/` are self-test programs: `tools/*_selftest.py` builds them, no game does. The newer ones were in no stamp already; these older
ones were counted as inputs of every game, so that one more test case converted a console's games again and, on the Mega Drive, refused the players'
quick states. They are now declared in no stamp (`stamp_exclusions.py`): 22 of the Mega Drive and the 32X, 10 of the Neo Geo, 13 of the Game Boy and
the Game Boy Color, 1 of the Game Gear. The generated games are the same.

The self-test programs of the Super Nintendo and the NES, those the light guns and the 68000 machines share, the Master System's and the X68000's stay
inputs for now: their stamps or keys would move for this alone, or a build still names them.

**What moves:** the **game stamp** of the Mega Drive, 32X, Neo Geo, Game Boy, Game Boy Color and Game Gear, each already converted again in 1.15.7 for
another reason. The Mega Drive's quick-state key, refused in 1.15.7 already for
[the 68000 change](#the-shared-68000-what-the-review-of-22-december-settled-1157). This change moves no other quick-state key: those of the 32X, the Mega-CD
and the Neo Geo differ from 1.15.6's because of that same 68000 change, not of this one. No host or build stamp moves.
