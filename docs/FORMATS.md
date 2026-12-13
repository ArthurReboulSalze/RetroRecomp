# Accepted file formats

What each machine reads, and the formats Retro-Recomp knows by name and does not read (with the sentence it says). The decisions live in
`retrorecomp/format_routing.py`; each machine's page has the detail.

## Playlists and shared names

- **`.m3u` playlists** go to the machine of their first listed file: PlayStation discs (all the discs are read), Sega Saturn discs
  (developer only; the first disc is converted), MSX2+ and X68000 disk sets. A playlist of a Mega-CD, PC Engine CD or CD-i disc is said
  not to be read yet. A listed file that is not there is named.
- **`.dsk`**: an Amstrad CPC disk by its signature; otherwise an MSX2+ disk when it is 360 or 720 KiB with a FAT12 boot sector or media
  byte; anything else is said to be neither. `.di1` and `.di2` are the same raw MSX disk.
- **`.sna`** (a CPC snapshot or a ZX Spectrum one), **`.tap`** (C64 or ZX Spectrum), **`.dim`** (Atari ST or X68000), **`.st`** (Sufami
  Turbo or Atari ST), **`.ipf`** (Amiga or Atari ST, by the platform in its header): the bytes decide; the unread kind is named.

## Added aliases and readers

`.swc` (SNES, same 512-byte header as `.smc`; loose files, not inside a ZIP), `.lzh` (Amiga, same as `.lha`), `.di1`/`.di2` (MSX2+), a Nintendo 64 cartridge in a ZIP
(read in memory: nothing is written when it is recognised; its conversion writes the image into the data folder and removes it at the end; same game as the loose file), raw Sega Saturn `.bin`/`.img`/`.ccd` and Mega-CD
`.bin`/`.img` (recognised by the first sector, developer-only machines). PC Engine CD raw `.bin` is not added.

## Formats not read

One sentence per format, in the eight interface languages, in a single drop, a folder drop (one line per format with a count), a scan and
the command line: `.fds`; `.adf`, `.adz`, `.dms`, Amiga `.ipf` (only WHDLoad `.lha`/`.lzh` are read); `.hdf`; `.d64`, `.t64`, `.g64`, `.crt`,
C64 `.tap`; `.7z`, `.rar`; `.mds`, `.mdf`, `.nrg`; `.cdt`; `.cas`; `.ndd`; `.sgx`; a CPC `.sna`; an Atari ST `.dim`; a Sufami Turbo `.st`.
A machine that later lists one of these extensions in its profile is asked first, and the sentence is no longer said.
