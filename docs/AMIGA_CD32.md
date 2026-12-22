# Amiga CD32

In development, developer only (`cd32`, from 22 December 2026): the converter's code recognises the discs, **nothing is converted yet**, no
installation offers the machine and no date is promised. WHDLoad installs of CD32 games are another road and already convert, for the
Amiga 1200 ([AMIGA.md](AMIGA.md#1-what-is-converted-and-what-is-not)).

## 1. The discs

| Container | Read |
|---|---|
| CHD (version 4 or 5) | yes, sectors of 2,048 bytes included (`MODE1` tracks, as a CHD made from an ISO holds) |
| CUE sheet with its BIN files (one or several) | yes |
| ISO of 2,048-byte sectors | yes; such a dump has lost the disc's audio tracks |
| A single raw BIN without its sheet | yes, its data track only |

The readers are the converter's common ones (`psx_disc`, `cd_chd`); `retrorecomp/amiga_cd32_disc.py` adds the `MODE1` track of a CHD, which
the common reader refuses. It is added there because the common reader is part of every disc machine's stamps.

**What makes a disc a CD32's.** What it holds, never its name or extension:

1. its ISO 9660 volume names the system `CDTV` (or `CD32`): the CD32 discs read so far all say `CDTV`;
2. the volume descriptor holds the options of the mastering tool (ISOCD), and the `TM` one gives the size and the sector of a trademark file;
3. that file is one of Commodore's.

A disc that passes 1 but not the others is refused with that reason. Six CD32 discs were read on 22 December 2026, all recognised:

| Disc | Tracks | Trademark file |
|---|---|---|
| Alien Breed 3D (Europe) | data, 5 audio | the CDTV's, 1990 |
| Beneath a Steel Sky (Europe) | data | the CD32's, 1993 |
| Cannon Fodder (Europe) | data, 1 of Mode 2 (played by the disc's `cdmpeg` program) | the CDTV's, 1990 |
| Shadow Fighter (Europe) | data, 14 audio | the CD32's, 1993 |
| Ultimate Super Skidmarks | data, 2,048-byte sectors | the CD32's, 1993 |
| Worms (Europe) | data, 7 audio | the CD32's, 1993 |

**Known limit:** a CDTV title is taken too. CD32 games hold the CDTV's file, and the dates on the discs are no help (one says 1978), so
nothing found yet tells the two apart. No CDTV disc has been read. The identity keeps which file was found (`trademark`).

A game's identity is the digest of the disc's tracks: a CHD and the CUE and BIN set it was made from are one game. A 2,048-byte dump
and a raw dump of the same disc are two, since the first has left out what the second keeps.

## 2. What is missing

- The machine: vAmiga, the core of the Amiga profiles, has the 68EC020, AGA and an extended ROM, but no Akiko chip (CD controller, battery
  memory, chunky-to-planar), no CD drive and no CD audio.
- The start from the player's own Kickstart 3.1 (40.60, CRC-32 `1E62D4A5`) and CD32 extended ROM (40.60, CRC-32 `87746BE2`), 512 KiB
  each, checked by their hashes and never supplied.
- The conversion, the player, the saves, a panel of games.

Not planned: the Digital Video (FMV) module and CDTV discs.

## 3. The five measures

Native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency: none is measured, since nothing runs yet.
