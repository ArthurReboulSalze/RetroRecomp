# Sega System 24

**Experimental, for developers only, and in development since 2 December 2026** (machine id `sys24`): the arcade board of Hot Rod, Scramble Spirits, Gain
Ground, Crack Down, Bonanza Bros. and others (1988 to 1994). The profile recognises romsets and refuses them with that reason. **Nothing converts and nothing
runs**: no romset of the current layout was at hand, so no code of this board was written without a game to check it on. Native code, CPU fidelity, hardware
fidelity, gameplay validation and physical latency are all unmeasured.

Sources and licences: [sega-system24.md](../licenses/sega-system24.md).

## 1. Scope

The romsets of MAME's `segas24.cpp`: 26 sets of 27 (`sspirtfc` does not work in MAME). Their media:

| Medium | Sets |
|---|---|
| a floppy disk of 80 tracks and two sides, 11,520 or 12,032 bytes a track | 20 |
| a ROM board with a protection latch | 9, two of them with a disk too (Bonanza Bros.) |

**Romsets.** The disk images changed names and contents in MAME: an archive of an older layout (`bb-disk.bin`, `ss-dump.bin`...) is refused as incomplete, with the name
of the missing file. FBNeo holds none of these games.

**Keys.** In 12 sets the second 68000 is encrypted (FD1094). Its key is a file of **the player's own romset** (`317-0058-03d.key`): the converter reads it from that
archive and never supplies, embeds or downloads one. The decrypted program will be compared with the raw words of the RAM at run time, since a disk's program
runs from RAM; the key never enters an exported game.

## 2. The board (after MAME; nothing is modelled here yet)

Two 68000 at 10 MHz, 256 KiB RAM each, a disk controller, tilemaps (315-5292), sprites (315-5293), a mixer, a 12-bit timer and its interrupts, a YM2151, an
8-bit DAC, a 315-5296, and dials, pedals, golf or mahjong panels by cabinet. There is no sound processor: the two 68000 drive the sound.

Known beforehand: MAME slows the second 68000 for two seconds in Gain Ground, so that a speed check passes; the real board loses that time to the two
processors sharing a bus.

## 3. Where the work stands

| Stage | State |
|---|---|
| 1. Profile, catalogue, romset reader, registries | done, checked on made-up archives only |
| 2. The board model | not started: it waits for a romset of the current layout |

## 4. Controls

There are no keys to list.
