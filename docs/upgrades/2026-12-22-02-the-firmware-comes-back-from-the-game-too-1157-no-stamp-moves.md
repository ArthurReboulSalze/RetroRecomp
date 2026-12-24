## The firmware comes back from the game too (1.15.7, no stamp moves)

« Comme pour les ROM » (Arthur, 21 December 2026): a converted game carries the firmware it was converted with, whole (the PlayStation, Mega-CD,
PC Engine CD and CD-i BIOS, the Game Boy Advance, ColecoVision, MSX and X68000 ROMs, the Commodore 64's four ROMs, the Amiga Kickstart, a
player's TOS, the Neo Geo BIOS members). At a reconversion, a firmware option that is empty, or names a file that is gone, is given those bytes
(`retrorecomp/firmware_back.py`): written in the reconversion's scratch folder, for that conversion only, never into the player's BIOS folder.

- Each one is proved by the converter's own recogniser of the option (`firmware_search.RECOGNISERS`), or, for a firmware nothing recognises by its
  digest (the MSX2+ kanji ROM, a player's TOS), by the SHA-256 the report recorded. An option the player emptied for the free replacement
  (`bios_free`) stays empty.
- A firmware the game holds but that cannot be proved is said in the queue: the game is converted again without it, with the free replacement where there is one
  (`firmware_free_replacement`) instead of silently.
- The QSound DSP: a game holds only the chip's first 8 KiB, so a CPS-1.5 or CPS-2 game converted from 1.15.7 on keeps the whole dump beside its
  program (`kept_original`, about 10 KB compressed); an older one asks for it once.
- Not here: the ZX Spectrum's and the CPC's ROMs, which the converter fetches itself, and the Saturn, whose BIOS is beside its game, not in it.

The rule « a BIOS never comes back » (since `37e5703e7`) is withdrawn: the FAQ and this page say what is true instead.
