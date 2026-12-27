# Accepted file formats

What each machine reads, and the formats Retro-Recomp knows by name and does not read (with the sentence it says). The decisions live in
`retrorecomp/format_routing.py`; each machine's page has the detail.

## Playlists and shared names

- **`.m3u` playlists** go to the machine of their first listed file: PlayStation discs (all the discs are read), Commodore 64 disks, MSX2+ and X68000
  disk sets. Of a Saturn playlist only the first disc is converted. A playlist of a Mega-CD, PC Engine CD or CD-i disc is said
  not to be read yet. A listed file that is not there is named.
- **A disc is one row.** In a folder, a CUE sheet stands for the disc: the BIN tracks it names, and the `.img` beside a `.ccd`, are not listed as games. A file you
  drop by itself is still read.
- **A disc kept as a ZIP** that holds one `.cue` and the BIN files it names is read as the same disc unzipped, on the PlayStation, the PC Engine CD, the Mega-CD, the Saturn and the
  CD-i. It is unpacked in `datas/unzipped-discs`, never beside your file; a ZIP with several sheets or a missing track is refused with the reason.
- **`.dsk`**: an Amstrad CPC disk by its signature (a Spectrum +3 disk has the same one: it is told apart and refused with its own sentence); otherwise an MSX2+ disk
  when it is 360 or 720 KiB, whatever its first sectors hold; anything else is said to be neither. `.di1` and `.di2` are the same raw MSX disk.
- **`.sna`** (a CPC snapshot or a ZX Spectrum one), **`.tap`** (C64 or ZX Spectrum), **`.dim`** (Atari ST or X68000), **`.st`** (Sufami
  Turbo or Atari ST), **`.ipf`** (Amiga or Atari ST, by the platform in its header): the bytes decide; the unread kind is named.

## Added aliases and readers

`.szx` snapshots and `.tzx` tapes (ZX Spectrum, beside `.z80`, `.sna` and `.tap`), `.swc` (SNES, same 512-byte header as `.smc`; loose files, not inside a ZIP), `.lzh` (Amiga, same as `.lha`), `.di1`/`.di2` (MSX2+), a Nintendo 64 cartridge in a ZIP
(read in memory: nothing is written when it is recognised; its conversion writes the image into the data folder and removes it at the end; same game as the loose file), raw Mega-CD `.bin`/`.img`
(recognised by the first sector). PC Engine CD raw `.bin` is not added.

A Super Nintendo ROM patched for the **MSU-1** takes your pack with it: `<name of the ROM>.msu` and `<name of the ROM>-<number>.pcm`, beside the ROM or its ZIP, not inside
([SNES.md](SNES.md#msu-1-the-players-own-pack)).

## Formats not read

One sentence per format, in the eight interface languages, in a single drop, a folder drop (one line per format with a count), a scan and
the command line: `.fds`; Amiga `.ipf` (WHDLoad installs, `.lha`, `.lzh` or `.hdf`, and `.adf`, `.adz`, `.dms` disks are read, several in a `.zip` or an `.m3u`); C64 `.crt` and
`.tap` (the `.d64`, `.g64`, `.prg` and `.t64` files are the Commodore 64's); the Spectrum's `.trd`, `.scl` and +3 disks; `.7z`, `.rar`; `.mds`, `.mdf`, `.nrg`; `.cdt`; `.cas`; `.ndd`; `.sgx`; a CPC `.sna`; an Atari ST `.dim`; a Sufami Turbo `.st`.
A machine that later lists one of these extensions in its profile is asked first, and the sentence is no longer said.

## Patches (hacks and translations)

**Apply a hack / translation…** reads `.ips`, `.ups`, `.bps`, `.ppf` (versions 1 to 3) and `.xdelta` or `.vcdiff` (without secondary compression)
([COMMAND_LINE.md](COMMAND_LINE.md#converting-unchanged) has the rules). UPS, BPS, xdelta and a PPF with its check block say whether the patch is made for your dump; an IPS
carries no check. Discs in a CHD or an EBOOT, WHDLoad archives, flux disk images and game folders are not patched yet.
