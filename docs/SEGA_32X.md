# Sega 32X

**Status: in development (experimental, developer only).** The profile `s32x` reads a Sega 32X cartridge and converts nothing yet;
it is offered in no installation. This page says what is in the repository, what is planned and what is left out. No game is claimed to run.

## 1. Scope

| Planned first | Left out of the first version |
|---|---|
| Cartridges (`.32x`, or a ZIP holding one), up to 4 MiB, NTSC and PAL, with battery RAM and serial EEPROM, three- and six-button pads | 32X discs (they also need the Mega-CD), the analogue stick of After Burner, cartridges that use the serial link between the two SH-2 |

The machine is a Mega Drive with an adapter: two SH-2 (SH7604) at 23 MHz with their cache, 256 KiB of SDRAM, two frame buffers and a video
chip that mixes its picture with the Mega Drive's pixel by pixel, PWM sound, and communication registers shared with the 68000.

### How a cartridge is recognised

By two headers, never by its name: the Mega Drive header at `$100`, then the module header at `$3C0`, which tells the adapter's boot where
the SH-2 program is in the cartridge, where it goes in SDRAM, its length, and the entry point and vector base of each SH-2. Each address must be possible.
The name in front of the module header is not checked: some cartridges write their title there. A `.32x` file without these headers is refused.

## 2. The planned route

- **The Mega Drive half** is the Mega Drive's own adapted runtime, used as it is.
- **The SH-2** are translated ahead of time to guarded native steps, with a counted interpreter fallback. The decoder, the operations and the cache come
  from the pinned [mstan/sh2-recomp-core](https://github.com/mstan/sh2-recomp-core) (MIT). Nothing of it is in the repository yet.
- **The 32X half** (registers, video chip, PWM, the order between the processors) is to be written here, from permissively licensed references.
- **The boot ROMs** of the adapter: a replacement written for this project is planned as the default, driven by the module header, so that no file is
  asked of the player. The player's own three files may be used later, checked by their hash; none is shipped or downloaded.

## 3. The five measures

| Measure | Today |
|---|---|
| Native code | none: nothing is converted |
| CPU fidelity | not measured in this repository |
| Hardware fidelity | not measured |
| Gameplay validation | none |
| Physical latency | not measured |

The interpreter fallback will be counted per processor: the 68000, the master SH-2, the slave SH-2 and the sound Z80, never added together.

## 4. In the project

| Area | Files |
|---|---|
| Profile | `retrorecomp/systems/sega_32x.py` |
| Cartridge reader | `retrorecomp/s32x.py` |
| Tests (no ROM) | `tests/test_s32x_profile.py` |
