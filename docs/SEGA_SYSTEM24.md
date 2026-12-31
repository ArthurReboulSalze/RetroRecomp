# Sega System 24

**Supported from 13 December 2026** (machine id `sys24`; in development from 2 December): the arcade board of Hot Rod, Scramble Spirits, Gain Ground, Crack Down,
Bonanza Bros. and others (1988 to 1994). Arthur played Hot Rod and Bonanza Bros. with a PS4 pad on 12 and 13 December 2026 and gave the yes. What "supported" covers
and what it does not is in [section 5](#5-what-supported-means-here). Hardware fidelity, full-game coverage and physical latency are not claimed; what was measured is
below, and equal to MAME means equal to an emulator.

Sources and licences: [sega-system24.md](../licenses/sega-system24.md).

## At a glance

| | |
|---|---|
| What you give | a MAME romset ZIP with, for a disk game, its disk image, and for an encrypted set its key file. No firmware |
| Controls | a joystick and buttons; a wheel and pedals on Hot Rod and Rough Racer ([section 4](#4-controls)) |
| Switches, test menu, quick states | F2's DIP switches page, the cabinet's Test (key 0) and Service (key 9), F8, F9 and F2 › Saves: [what the arcade boards of 1.15.0 share](CONTROLS.md#the-arcade-boards-of-1150) |
| What the cabinet keeps | the disk's first two tracks |
| Players | the set's own number, up to four, in the advanced mode; played by the owner between two PCs (Bonanza Bros, 30 December 2026; [MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Native code | 0 interpreted instructions of the two 68000 on the routes of the sets converted ([section 3](#3-where-the-work-stands)); an encrypted word that changed is counted |
| CPU fidelity | the native run equals a fresh interpreted one at every frame; the shared 68000 passes its vectors |
| Hardware fidelity | none claimed: 16 sets compared with MAME 0.289, the sound on three |
| Gameplay validation | the owner played Hot Rod and Bonanza Bros., an impression and not a measure |
| Physical latency | not measured |
| Qualification | the `sys24` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list); partial: the hardware proof (G11, MAME 0.289 only) |
| Sources | the pins of MAME's driver, of the 68000 and Z80 translation and of the sound chips are in [UPSTREAMS.md](UPSTREAMS.md#the-pins) |

## 1. Scope

The romsets of MAME's `segas24.cpp`: 26 sets of 27 (`sspirtfc` does not work in MAME), of which 24 convert: the two mahjong games are refused, their panel is not done. Their media:

| Medium | Sets |
|---|---|
| a floppy disk of 80 tracks and two sides, 11,520 or 12,032 bytes a track | 20 |
| a ROM board with a protection latch | 9, two of them with a disk too (Bonanza Bros.) |

**Romsets.** The disk images changed names and contents in MAME: an archive of an older layout (`bb-disk.bin`, `ss-dump.bin`...) is refused as incomplete, with the name
of the missing file. FBNeo holds none of these games.

**Keys.** In 12 sets the second 68000 is encrypted (FD1094). Its key is a file of **the player's own romset** (`317-0058-03d.key`): the converter reads it from that
archive and never supplies, embeds or downloads one. The key never enters an exported game.

**How an encrypted program is converted.** It comes from the disk and runs from RAM. At the conversion a small interpreted program lets the main 68000 read the disk and
keeps the second one's RAM at the moment it is let go; that image is decrypted for each state the program can reach. The game carries the image, its decrypted versions
and the disk. An instruction is executed from them only while the RAM still holds the very words they were made from. A word that changed, or a state without an image, is
counted, and the conversion refuses a set that meets one on its routes. MAME decrypts at the same moment, once, and works with it.

## 2. The board

| Part | What |
|---|---|
| Two 68000 | 10 MHz, 256 KiB of RAM each; the second one is let go by the first |
| Media | a floppy disk read a track at a time, or a ROM board of 4 MiB seen by windows of 256 KiB, with a protection latch |
| Picture | 496 x 384 at 57.5 pictures a second; four tilemaps in two pairs with a window mask, sprites in a linked list with zoom and clipping, a mixer of twelve levels, 8,192 colours; all of it drawn from RAM |
| Interrupts | a 12-bit timer (lines or 8 MHz), lines 0 and 384, the YM2151, a free counter |
| Sound | a YM2151 and an 8-bit DAC that the 68000 drive themselves |
| Save | the disk's first two tracks, which the games write (MAME keeps them too); writes elsewhere are counted and dropped |

**Gain Ground's speed check.** The game counts its loops on the timer and forces the free play when it finds itself too fast. MAME slows the second 68000 for two seconds. Here an access of
the second 68000 to the timer costs eight clocks and not four while the main one runs, as Charles MacDonald measured on a board (told in MAME's source), and the check passes by itself.
The other accesses of the second one to the main one's bus surely cost the same, and are left alone: nobody told. The refresh of the RAM is not modelled.

## 3. Where the work stands

| Stage | State |
|---|---|
| 1. Profile, catalogue, romset reader, registries | done: 26 sets of 27, the 16 of the library read |
| 2. The board model, compared with MAME | done on 16 sets, see below |
| 3. Conversions through the shared arcade player and loop | done: 24 sets convert |

### What was measured (3 December 2026, Windows)

**The board against MAME 0.289**, attract mode without inputs, pixel for pixel. MAME's first notice comes one picture after our first one: the comparison is moved by it.

| Set | pictures | equal | different pictures seen |
|---|---|---|---|
| Bonanza Bros. | 1,499 | 1,499 | 270 |
| Scramble Spirits | 899 | 899 | 43 |
| Hot Rod | 899 | 898 | 4 |
| Quiz Ghost Hunter | 899 | 895 | 61 |
| Quiz Mekurumeku Story | 899 | 899 | 2 |
| Quiz Rouka Ni Tattenasai | 899 | 888 | 379 |
| Tokoro San no MahMahjan | 899 | 899 | 267 |
| Tokoro San no MahMahjan 2 | 899 | 899 | 198 |
| Dynamic Country Club | 899 | 895 | 39 |
| Crack Down (FD1094) | 1,199 | 1,198 | 6 |
| Crack Down, US (FD1094) | 999 | 998 | 6 |
| Gain Ground (FD1094) | 1,199 | 1,191 | 3 |
| Super Masters Golf (FD1094) | 999 | 999 | 78 |
| Super Masters Golf, the other set (FD1094) | 999 | 999 | 78 |
| Quiz Syukudai wo Wasuremashita (FD1094) | 999 | 998 | 50 |
| Rough Racer (FD1094) | 999 | 999 | 4 |

A disk takes ten to thirty seconds to load: where few pictures differ from each other, little of the game was compared. Gain Ground's eight come from the two seconds MAME slows it. On Bonanza Bros.
the 512 KiB of RAM were equal byte for byte on 897 of 1,200 pictures looked at. In its first 1,200 pictures no set read an unknown word or asked for a state without an image. The
sound was heard once: the tone of the power-on test, the only sound of these runs, has the same wave as MAME's (correlation 1.000, same level) in Bonanza Bros., Scramble Spirits and Super
Masters Golf. Music, effects and samples were not compared.

**Played routes against MAME** (3 December 2026: coins, Start, then a direction and a button that change every 25 frames, the same for both). Bonanza Bros., 2,699 pictures: 2,698 are equal, 792 different ones
seen. Crack Down, 3,299 pictures: 3,000 equal; the others differ by a few pixels in the paint spray of its attract mode, whose grains depend on the exact timing of the processors, and from picture 2,134 by what
follows. Gain Ground parts from picture 1,191, MAME's slowdown, and its pictures come at other moments after it: nothing was compared there. **The sound of these routes**: the same level
(ratio 1.00 to 1.01 in nearly every second). In Crack Down, most blocks of 1,000 samples have the very wave of MAME's (correlation above 0.99 in 63 to 100 % of the blocks of each second, 35 % in one second). In Bonanza Bros. it is
53 to 100 % for 14 of the 17 seconds with sound; in three it is not (0 to 47 %, the spectra 0.61 to 0.91), and that was not explained: the noise of the YM2151, whose phase depends on the sample of
its first write, is the first suspect. Nobody listened.

**Conversions through the shared loop** (scan level quick, one scripted route of 3,600 frames): every set of the player's romsets but the two
mahjong games, 14 of 16. Bonanza Bros., Crack Down (FD1094), Hot Rod, Gain Ground (FD1094), Rough Racer (FD1094), Dynamic Country Club, Crack Down US (FD1094), Scramble Spirits, both Super Masters Golf sets (FD1094),
Quiz Syukudai wo Wasuremashita (FD1094), Quiz Ghost Hunter, Quiz Rouka Ni Tattenasai and Quiz Mekurumeku Story. A first pass sees the code the disks put in RAM, the second one translates
it; then no instruction was interpreted on that route. Native and reference runs have the same trace, a quick state continues in a fresh process, and the multiplayer snapshot check passes
(36 of 36). The route waits for the disk before its coin; it showed, in that order, 1,460, 1,886, 981, 1,817, 1,181, 1,594, 1,887, 2,221, 1,554, 1,997, 924, 765, 1,042 and 1,234 different pictures, and the games played sound on it. A longer game, or another
route, may reach code that this one did not see: it is then interpreted and counted.

**What a play teaches (F12, 3 December 2026)**, with code in RAM on real games. The proof, on each game: a conversion whose only route is the attract mode, a scripted session recorded by the game itself (3,600 frames: coins, Start,
directions and buttons), the conversion again, the same session.

| Game | interpreted in the session, main and sub 68000 | after the second conversion | places kept |
|---|---|---|---|
| Hot Rod | 6,124 and 365,850 | 0 and 0 | 1,719 |
| Crack Down (FD1094) | 1,722,620 and 808,715 | 0 and 0 | 2,923 |
| Bonanza Bros. | 455,723 and 228,131 | 0 and 0 | 2,870 |

In the three games the trace of the session (processors, RAM, picture, sound at every frame) is the same before, after and with every instruction interpreted. The file beside the game holds the instruction's bytes for code in a RAM,
and its place only, without a byte, for code of a decrypted image or of the ROM board: the conversion reads the words again in the player's romset (no game was seen to run
code of the ROM board: that case has its test only). In Crack Down
a session of 9,000 frames went from 11,926,547 interpreted instructions to 0 with 3,403 places, its trace equal again; a file holds up to 65,536 places on this machine, since a game can have many more than the usual 4,096.
A session covers what it plays and no more.

**The directions**, read from pictures with a control moved by a script: Hot Rod's wheel (a dial) and its pedal go the right way. No real pad was used.

**The coin slots of Quiz Rouka Ni Tattenasai** depend on its switch « Coin Chute », the only control of the three drivers (System 24, X Board, Y Board) with a MAME PORT_CONDITION. Until 3 December 2026 the catalogue gave every
slot at once: with « Common », the factory setting, the credits were right, but with « Separate » the coin of player 1 also paid player 4, and player 2's also player 3. `sys24_board.CHUTES` says the condition. Tried in the game with
both settings and the coins of players 1 and 2: each credits its own chute now. The slots of players 3 and 4 are read from the driver; their coin was not pressed.

**Matches on one PC** (`tools/netplay_game_smoke.py`, hidden copies, random buttons, 2,000 to 2,400 frames, the digests of every seat equal every 60 frames): Bonanza Bros. with rollback; Crack Down with rollback
and a state saved and loaded; Hot Rod and Gain Ground (FD1094) with three seats, rollback and a restart. Its World sets are cabinets for three: MAME
gives them the four places of the Japanese ones, so a match offers a fourth seat that those sets may not use. No two PCs, no person, no Internet in those runs; the owner played Bonanza Bros between two PCs on 30 December 2026.

**The save** (3 December 2026). Until that day the board told the player that it keeps nothing, since its table was filled before the disk was known: a game in the window saved nothing. Corrected. Hot Rod
started five times with the window's loop on SDL's offscreen driver (1,500 frames each): its own counter on the two kept tracks reads 225 after the third start, 300 after the fourth, 375 after the fifth, 75 more at
each, with its two checksums renewed. In longer scripted runs Bonanza Bros., Crack Down and Hot Rod write the same tracks (coins, times).

**Saves, states and Linux** (21 December 2026). Three starts of the window, without F8/F9: Hot Rod and Bonanza Bros. (a coin and Start) and Gain Ground (in its attract mode) each take their two tracks back and
rewrite them; a start with the save removed writes what the first one wrote. Gain Ground writes them only at the end of a cycle: in a played game nothing had changed at frame 16,000, and had by frame 30,000. A missing
state is refused and creates nothing, and fifteen damaged states are refused and left as they were, on Windows and Linux (`tools/arcade_states_check.py`). Hot Rod, Gain Ground and Bonanza Bros. converted in Debian 13
(WSL) give the same frame traces as on Windows, and a window opens there on SDL's offscreen driver.

**Not done**: the two mahjong games (their panel), a high score followed from one start to the next, a Linux PC with a real display, the time a picture costs.

In the project: the profile `retrorecomp/systems/sega_system24.py`; the catalogue `assets/sys24-catalogue.json` (`tools/build_sys24_catalogue.py`, `retrorecomp/sys24_catalogue.py`); the romsets
`retrorecomp/sys24.py`; the machine `retrorecomp/sys24_board.py` and `native/sys24_board.c`, `sys24_machine.c`, `sys24_loader.c`; the tests `tests/test_sys24.py`.

## 4. Controls

With the shared arcade player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). Hot Rod and Rough Racer have a wheel that turns without end: the left stick or the directions. Hot Rod's race starts with the
pedal. The golf games' club is a pedal, pressed for the swing.

What a player finds and what is left out, for the three boards: [SEGA_XBOARD.md](SEGA_XBOARD.md#5-what-a-player-finds-on-the-three-boards).

## 5. What "supported" means here

A System 24 romset you own becomes one Windows or Linux program: the two 68000 are translated to native code, the code a floppy disk puts in RAM is learned by the
conversion itself (a first pass runs it, a second one translates it), and every route played is compared with a fully interpreted run. It does not promise more
than that. Known limits:

- **Not converted**: the two mahjong games (their panel) and `sspirtfc`, which does not work in MAME either. Older MAME disk layouts are refused as incomplete.
- **The key** of an encrypted set is a file of your own archive; without it the set is refused. It never enters the program.
- **Code the routes never reached** is interpreted and counted when you play it (F12 records it, and converting again translates it).
- **Controls**: keyboard and pad. Hot Rod's and Rough Racer's endless wheels follow the left stick or the directions; no real wheel is driven.
- **Netplay**: played by the owner between two PCs on a home network (Bonanza Bros, 30 December 2026), never over the Internet.
- A high score was not followed from one start to the next (the disk's counters were). Nobody listened through the sound; the picture was compared with MAME on a part of the games only.

