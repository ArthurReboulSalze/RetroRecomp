## PlayStation: PSXRecomp in development, less work for each picture (1.15.7), no stamp moves

Nothing changes for a player: Beetle PSX stays the PlayStation's core and the only one offered, and no game of PSXRecomp is published
([PLAYSTATION.md](PLAYSTATION.md)). For a developer who names a checkout of it:

- The CPU's picture is drawn a row at a time instead of a point at a time (`native/psxr_machine/psxr_rows.h`), with the same points: the video
  memory is the same to the bit on random primitives (`tools/psxr_rows_selftest.py`), and the console's memory, sound and picture are the same on a race of
  WipEout 2097 and a fight of Tekken 3.
- With `RETRO_RECOMP_PSXR_REFERENCE=1`, a game is made with the engine's own way of everything made quicker here, to compare the two.

**What moves:** no stamp a player has; only `psx/psxrecomp`, which is in no release. Quick states of a PSXRecomp game made before this are refused.
