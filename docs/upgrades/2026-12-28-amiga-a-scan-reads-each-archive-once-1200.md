## Amiga: a scan reads each archive once (1.20.0)

- **Adding Amiga games to the list is faster, above all from a NAS.** Each question a scan asks of a file (its machine, its games, its identity, its title) opened the archive again,
  between four and five times. It is now opened once and every answer comes from that reading. On 150 archives of a NAS (160 MB): 690 MB read before, 160 now; 13 to 18 seconds before for a first scan, 6 to 9
  now; 10 before for a second one, 4 now (development figures, the PC in use).
- **The same rows**: machine, title, identity, size and reason of a refusal are the same on 683 archives of the Amiga 500, the Amiga 1200 and the CD32, and on damaged, empty and over-large files.
- Games on floppy disks (ADF, ZIP) are read once too. What was read of a file is forgotten with it: a scan of thousands holds one archive in memory at a time, as before.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga.py`, `amiga_floppy.py`, `amiga_whdload.py`), which move in this release already. What a conversion reads and makes does not change.
