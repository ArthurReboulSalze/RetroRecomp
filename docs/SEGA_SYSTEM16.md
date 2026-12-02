# Sega System 16 and System 18

**Experimental, for developers only, and in development since 2 December 2026** (machine ids `sys16` and `sys18`): Sega's arcade boards
of 1985 to 1992. Today the two profiles recognise romsets and **convert nothing**. No game has been converted, so the five measures of every
machine (native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency) are all unknown here, and none is claimed.

Sources and licences: [sega-system16.md](../licenses/sega-system16.md) and [sega-arcade.md](../licenses/sega-arcade.md). The machine is planned as the CPS-1's twin ([CPS1.md](CPS1.md)): a
board model of our own after MAME's BSD-3-Clause drivers, the shared 68000 and Z80 translation, and a counted interpreter for the rest.

## 1. What is converted and what is not

The first version aims at the boards and sets below. « In the scope » means that the catalogue describes the set, not that a game was converted.

| Board | In the scope | Out of it, with the reason the converter gives |
|---|---|---|
| System 16A (`sys16`) | 25 sets: plain, FD1094, FD1089 and dumped-MCU sets with a joystick and buttons | trackballs and other special controls; the 315-5177 sound processor; bootlegs; undumped MCU programs |
| System 16B (`sys16`) | 68 sets, on the ROM boards 171-5358, 5358 small, 5521, 5704 and 5797 | the same, the System 16C, the Korean boards |
| System 18 (`sys18`) | 23 sets, on the ROM boards 171-5873, 5874, 5987 and 837-7525 | Laser Ghost (light guns), Wally wo Sagase! (trackballs), sets that do not work in the reference |

**Keys and microcontroller programs.** Many sets use an encrypted 68000 (FD1094 or FD1089) or an encrypted Z80 (MC-8123), and some a
microcontroller (i8751). Their key and program are files of **the player's own romset** (`317-0130.key`, `317-0078.c2`): the converter
reads them from that archive and never supplies, embeds or downloads one. A set whose file is missing is refused by name. FBNeo romsets hold the FD1094
files and not those of the FD1089. The key files never appear in a report, not even by name or hash.

**No firmware** is needed. A romset is a MAME or FBNeo ZIP, recognised by the CRC of its program ROMs and checked by SHA-1, never by its name.
A merged ZIP converts the set that carries the ZIP's name: `shinobi.zip` is the System 16A game.

## 2. The boards

| | System 16A | System 16B | System 18 |
|---|---|---|---|
| Main processor | 68000, 10 MHz | 68000, 10 MHz | 68000, 10 MHz |
| Sound processor | Z80, 4 MHz | Z80, 5 MHz | Z80, 8 MHz |
| Sound | YM2151, and a uPD7751 with a DAC on some sets | YM2151 and uPD7759 | two YM3438 and an RF5C68 |
| Memory map | fixed | 315-5195 mapper, programmed by the game | 315-5195 mapper |
| Picture | 320 x 224, two scrolling layers, a text layer, 128 sprites | the same, with zoomed sprites | the same, and the Mega Drive's video chip between the layers |

Figures from MAME's drivers (revision `61a2229`), not measured on hardware. The System 16A's timing and the System 18's video clock are
called unverified or guessed there.

## 3. Where the work stands

| Stage | State |
|---|---|
| 1. Profiles, catalogues, romset reader, registries | done: romsets are recognised, nothing is converted |
| 2. The System 16B board model, interpreted, compared with MAME | not started |
| 3. Native 68000 and Z80, a first game | not started |
| 4. Encrypted processors | not started |
| 5. Microcontrollers, the maths chips of the 171-5797 board | not started |
| 6. System 16A | not started |
| 7. System 18 | not started |

The catalogues (`assets/sys16-catalogue.json`, `assets/sys18-catalogue.json`) are written by `tools/build_sys16_catalogue.py` from the
pinned drivers. They hold no ROM data, no key and no MCU program: only names, sizes, hashes, layouts and input descriptions.

### The shared chips

Four modules that know nothing of a machine, so that every board that has the chip uses the same copy. No game runs on them yet.

| Module | Chip | Checked today by |
|---|---|---|
| `native/upd7759/` | NEC uPD7759, with its ROM or fed by the processor | `tools/upd7759_selftest.py`: delays and values worked out by hand, runs cut in slices and through saved states |
| `native/ym_opn/` | YM3438, over the pinned ymfm | `tools/ym_opn_selftest.py`: the same sound as ymfm alone, states that go on identically |
| `native/rf5c68/` | Ricoh RF5C68 | `tools/sega_chips_selftest.py`: values worked out by hand, states that go on identically |
| `native/sega_arcade/sega_io_5296` | Sega 315-5296 | the same tool |

They follow MAME's model and are not yet compared with its output or with real chips. The uPD7759's slave mode has one known limit: a step shorter
than the 21 clocks of its request (a rate under 6) ends with the request.

## 4. Controls

In development: there are no keys to list. The boards have a joystick, up to three buttons, coins and Start for each player. Two
players play most sets, three or four some of them (D. D. Crew, Michael Jackson's Moonwalker, Alien Storm, Passing Shot, Quartet).
