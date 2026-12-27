## Arcade, Neo Geo and ZX Spectrum games give their original back (1.15.7, no stamp moves)

A reconversion or an update of these games no longer asks for a file that has left the PC, for the games already converted as for new ones
([the whole table](#reconvert-or-update-a-game-without-its-original)). Nothing has to be converted again for it.

- **Arcade boards** (`retrorecomp/romset_from_export.py`). The game holds the board's memory; every byte of it came from a place of a file the
  catalogue names. The same load operations are walked from the last to the first, after what the board does on top of them (Pang! 3's
  program, the Kabuki's data view, the V25's program, the two boards of M.I.A. and Turtles). Bytes the converter replaced (four, in Jurassic
  Park) are solved from the file's CRC-32 and proved by its SHA-1. One reader for the nine machines, driven by their catalogues.
- **Neo Geo** (`native/neogeo_unprepare.c`, built once on the PC). No board has its inverse written: the pinned loader is run on made-up files
  whose contents say where each byte is, and the image it gives says where each one went. `tools/neogeo_unprepare_selftest.py` checks it
  without a ROM: 250 sets of 282 come back whole whatever their files hold, and King of Fighters '98 does with its own. A romset's identity covers every file of its archive, other versions included; the game holds its own
  version only. So the ZIP rebuilt from a merged archive is converted under the game's recorded identity (`recovered.py`): the report, the
  library, the saves and the cover are the same, while the marker inside the program is the one of the set alone.
- **ZX Spectrum** (`retrorecomp/zxs_from_export.py`). The snapshot is written again from the machine the game starts with, trying the few values
  programs give the bits a conversion does not read, until the SHA-256 is the game's. On 371 snapshots of the maintainer's library, 332.
- **What a game does not hold is kept beside it** (`retrorecomp/kept_original.py`), for conversions from 1.15.7 on: the Spectrum file, the
  files of the arcade and Neo Geo sets named there. It is compressed after the published program and before its identity trailer, so
  the program is the bytes the conversion replayed, and reads nothing of it. A Spectrum game grows by the size of its file (10 to 120 KB);
  every other game stays as it was. The report counts it (`kept_original`).

On Linux, a packed game of any machine now gives its original back too: UPX does not recognise a packed Linux program followed by data, and the
identity trailer is such data since 1.11.0, so the converter asked for the file.

A key file is never kept nor given back. **Moves: nothing**, neither a game, a host nor a build stamp.
