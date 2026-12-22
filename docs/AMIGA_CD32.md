# Amiga CD32

In development, developer only (`cd32`, from 22 December 2026): the converter's code recognises the discs and a
developer's run plays them, with the CD's sound; **nothing is converted yet**, no installation offers the machine and no date is promised. WHDLoad installs of CD32 games are another road and already convert, for the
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

## 2. The machine

`native/amiga_cd32` is the console in a run without a window (`tools/amiga_cd32_reference.py`, with `--disc` for a disc in the drive):

- **vAmiga's Amiga 1200**: 68EC020, AGA, 2 MiB of chip RAM, with the extended ROM at `$E00000`, no floppy drive and no clock.
  `retrorecomp/amiga_cd32_vamiga.py` gives a copy of the Core one port at `$B80000`; the Core of the Amiga 500 and 1200 has none of it. The copy differs in three more
  things games showed: the ROM stays hidden once the Kickstart has hidden it (the bit that maps it on an Amiga 500 mutes the CD here), the
  blitter is busy from the write that starts it, and the internal floppy drive is really absent, which leaves its memory to the game.
- **Akiko** (`akiko.h`, `akiko.cpp`): the identifier, the chunky-to-planar converter, the 1 KiB memory of the saves and the drive with
  its controller: the table of contents, seeks, reading at one and two times the speed, the transfer of sectors, the subcode, and the play
  of a sound track with its pauses and its position. Rewritten from CopperScreen (MIT, [notice](../licenses/copperscreen.md)).
- **The CD's sound** (`cd32_sound.h`, `cd32_sound.cpp`): the disc's 44,100 samples a second follow the console's clock and are brought to
  the Amiga's 48,000 with a 64-tap low-pass, then added to Paula's. The mute is the first bit of CIA-A's port.
- **The disc** (`cd32_disc.h`, `cd32_disc.cpp`): the converter's common disc pack. The drive reads whole sectors of 2,352 bytes; what a
  2,048-byte dump has left out (sync, address, error codes) is made again.
- **The player's two ROMs**, Kickstart 3.1 (40.60, CRC-32 `1E62D4A5`) and extended ROM (40.60, CRC-32 `87746BE2`), 512 KiB each: told by
  their SHA-1, in two files or one, never supplied (`retrorecomp/amiga_cd32_rom.py`).

On 22 December 2026, with real ROMs, it started to the console's animation and music in PAL and in NTSC (the picture up after 500 frames
in PAL). The pad opened the console's own save manager and left it, and the ROM wrote its 1 KiB of saves. Two runs gave the same pictures
and the same sound. The console's screen has the place and the width WinUAE gives it (358 lores
pixels, from a picture of it); it is interlaced, and the run's pictures weave its two fields. Nothing was compared with a real console; the times of the drive and
of Akiko's transfers are the ones to check first.

**With a disc**, the same day, about 25 commercial discs were started, with some presses of the pad:

- Ultimate Super Skidmarks (CHD) goes through its menu and its choice of track, and a race was driven. Its menu takes about 36 seconds:
  it reads the disc some 90 times, with a seek each time.
- One disc of each container reaches play: Super Skidmarks (CHD), Exile (CUE and BIN), Pinball Prelude (ISO).
- Cannon Fodder reaches its first mission; Alien Breed 3D its question for the manual's code; Superfrog and Super Stardust their introduction.
- **Apidya** (an unofficial disc) stops at the AmigaDOS prompt: its program asks for more memory than the console has.

A run is a start and a few presses, not a game played through.

**The CD's sound**, on 23 December 2026: what the run gave was compared with the samples of the track on the disc. In Shadow Fighter,
Super Stardust, The Chaos Engine, Pinball Fantasies, Exile, Banshee, Zool and Super Street Fighter II Turbo it is the track asked for, on its two
sides, at a constant level, and what differs is 50 to 73 dB below it wherever Paula is silent. In Shadow Fighter a fight was started too, with its own track under the effects.
Two things are choices, not measures: a
disc at full scale is as loud as two of Paula's channels at their loudest, and the head takes the same time to reach a track of sound as to reach data.

`native/amiga_cd32` starts the machine by itself because the Amiga's session starts WHDLoad installs only. The two are meant to become
one when that session starts from a Kickstart.

## 3. What is missing

- Discs without the trademark file of section 1 (Jim Power in Mutant Planet, Metro Siege), refused today.
- The time-of-day clock of CIA-A follows the picture; on the console Akiko drives it.
- The conversion, the player, quick states, the saves of a game, a panel of games.

Not planned: the Digital Video (FMV) module and CDTV discs.

## 4. The five measures

Native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency: none is measured, since no game is converted yet.
