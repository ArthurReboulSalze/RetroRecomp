## Commodore Amiga 500 and 1200: WHDLoad installs on a hard-disk image (.hdf) (1.15.7)

Many players keep their WHDLoad installs as `.hdf` files: one AmigaDOS volume per game, the install inside as it sits in its folder.
They were refused as « hard-disk images are not read ». They are now read like the install's `.lha`.

- **The reader.** `amiga_hdf.py` reads one volume on the Original File System (`DOS\0`), without a partition table, and lists its files
  as `<volume name>/<path>`. Every block is checked; a wrong one refuses the image with the file's name. The Fast File System, a
  partitioned disk (RDB) and links are refused with their name.
- **One place chooses the reader.** `amiga_media.py` tells a volume from an archive by its bytes, and every Amiga module asks it in place
  of `amiga_lha` (`amiga.py`, `amiga_whdload.py`, `amiga_conversion.py`, `amiga_kickstart.py`, `amiga_knowledge.py`): the slave's choice,
  its icon, the data folder, the Kickstart and the paths are the same code for both.
- **The slave's name.** These images call the main slave `game.slave`. It takes back the name an icon of its folder gives (`SLAVE=`) and
  the volume lacks, when exactly one exists: the slave's icon (`CUSTOM`, `DATA`) is found, and where `game.slave` is an intro (3D Pool,
  Lemmings 2, Walker) the game's own slave is chosen, as in the archive.
- The identity is the SHA-256 of the `.hdf`; the report's `rom.format` is `whdload-hdf`.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (two modules join them). A game converted from an `.lha` is unchanged
until it is converted again, and reads the same files.

**Proof:** `tests/test_amiga_hdf.py` and `tests/test_amiga_media.py` on volumes written by the tests; read-only on a player's 1,825
images: 1,778 read, 44 refused for one wrong data block, 2 on the Fast File System, 1 truncated.
