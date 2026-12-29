## PlayStation: PSXRecomp in development, less work for each picture (1.20.0), no stamp moves

Nothing changes for a player: Beetle PSX stays the PlayStation's core and the only one offered, and no game of PSXRecomp is published
([PLAYSTATION.md](PLAYSTATION.md)). For a developer who names a checkout of it:

- The CPU's picture is drawn a row at a time instead of a point at a time (`native/psxr_machine/psxr_rows.h`), with the same points: the video
  memory is the same to the bit on random primitives (`tools/psxr_speed_selftest.py`), and the console's memory, sound and picture are the same on a race of
  WipEout 2097 and a fight of Tekken 3.
- Translated code adds to the console's clock without asking at every instruction who is to have it (`native/psxr_machine/psxr_translated.h`): in a
  translated function the answer never changes. The builds of a conversion's checks still ask, and stop if it does.
- With PGXP off, translated code no longer calls its functions to be told so.
- An instruction found in the instruction cache is seen to be there without a call.
- The count of translated instructions no longer needs a locked addition each time; the counts are the same.
- The engine's own direct calls are on: a function goes to the next one without a return to the dispatcher, and its code is compared with the RAM
  again only after a write to its pages.
- The engine and the translated code are optimised together when they are linked (Clang's thin LTO).
- The picture at the console's own size is handed to the window a row at a time (`psxr_video.c`), with the same colours.
- With `RETRO_RECOMP_PSXR_REFERENCE=1`, a game is made with the engine's own way of everything made quicker here, to compare the two.

**What moves:** no stamp a player has; only `psx/psxrecomp`, which is in no release. Quick states of a PSXRecomp game made before this are refused.
