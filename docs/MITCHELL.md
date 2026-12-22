# Mitchell's Kabuki board: Pang and its family

**In development from 22 December 2026** (`mitchell`): experimental, developer-only, offered in no installation. The board converts through the shared arcade player
([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). This page says what converts, what was measured and what is not known yet. Nobody has played these games here yet. Sources and licences:
[mitchell.md](../licenses/mitchell.md).

## At a glance

| | |
|---|---|
| What you give | a MAME or FBNeo romset ZIP. No firmware |
| Controls | a joystick and one or two buttons; four answer buttons on the quiz games; a dial on Block Block |
| Settings | in the game's own test menu (key 0), kept by the board's EEPROM; no DIP switches |
| What the cabinet keeps | the EEPROM, and the battery RAM on the Super Pang and Block Block boards |
| Players | two |
| Qualification | the `mitchell` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list): nothing is claimed yet |
| Sources | the pins of MAME's driver, of the Z80 core and of ymfm are in [UPSTREAMS.md](UPSTREAMS.md#the-pins) |

## 1. What is converted and what is not

The board of MAME's `mitchell.cpp`: one Z80 at 8 MHz, in a package that hides a decryption (the Kabuki), one tilemap, one layer of sprites, a YM2413 and an MSM6295;
384 x 240 at 57.42 Hz. Romsets are recognised by the CRC of their program ROMs, never by name, then checked file by file against the catalogue's SHA-1.

| Sets | Games | State |
|---|---|---|
| 6 | Pang, Buster Bros., Pomping World, and three bootlegs on the same board | convert |
| 3 | Super Pang, Super Buster Bros. | convert |
| 5 | Block Block, and one bootleg | convert |
| 2 | Dokaben, Dokaben 2 | convert |
| 4 | Capcom World, Adventure Quiz 2: Hatena? no Daibouken, Quiz Tonosama no Yabou, Quiz Sangokushi | convert |
| 8 | Mahjong Gakuen, Poker Ladies, Super Marukin-Ban and their variants | refused: played on a mahjong or poker panel |
| 6 | the other Pang and Super Pang bootlegs, Monsters World | refused: another board, with a second processor and other sound chips |
| 5 | five more bootlegs | refused: MAME marks them as not working, so nothing could be checked |

That is 20 of the driver's 39 sets. « Convert » is proven on eight of them (section 3); the twelve others are clones, or Dokaben 2, which share their board's code and were not converted yet.
Pang! 3 runs on a CPS-1 board and belongs to [CPS1.md](CPS1.md).

## 2. Route

* **The Kabuki** decodes each byte in two ways, one for the instruction fetches and one for the data, from its address and four numbers per game. The conversion undoes it once, with the code of the CPS-1.5
  boards: the game holds the two decoded views, and neither the numbers nor the encrypted ROM. Ten games' numbers cover sixteen sets; the four bootlegs need none. A romset can be given back from an export:
  the encryption is done again and checked against the catalogue.
* **The Z80** runs on native steps translated at every byte of its program ROM (`z80_boards`). Code in the work RAM (Super Pang copies some there) is learned in a first pass and guarded by its live bytes.
* **The picture** is drawn once, at the start of the vertical blank, as MAME does. The Z80 gets two interrupts a frame, at lines 240 and 0, and tells them apart by a bit of port 5.
* **The sound** is ymfm's YM2413 and the CPS-1's MSM6295, in mono.
* **The dials** of Block Block turn with the left and right directions, the mouse or a stick.
* **At power-on**, what the palette RAM holds on a real board is not known. The model starts with MAME's colours, because Quiz Tonosama no Yabou shows its first menu before it writes any.

**The two quizzes of 1991.** Quiz Tonosama no Yabou and Quiz Sangokushi open on a silent menu for the operator (game information, analyser, test program). The **second player's Start** begins the game; MAME
does the same. The converter's routes press it.

## 3. The comparison with MAME

The converted executables against MAME 0.289 (a local copy, `tools/mitchell_mame_compare.py`), 22 December 2026: 3,600 frames, one picture in four, the same controls on both sides. In MAME the ymfm table of the
YM2413's instruments stands in for the chip's own, so that both sides play the same notes with the same voices.

| Set | Route | Pictures identical | Level, median and worst second | Spectrum cosine | What is left of a second, median |
|---|---|---|---|---|---|
| `block` | attract | 896 of 899 | -0.44 and -0.82 dB | 0.995 | -6.7 dB |
| `pang` | attract | 898 of 899 | -0.34 and -0.40 dB | 0.999 | -22.7 dB |
| `pang` | play | 898 of 899 | +0.06 and +0.62 dB | 0.993 | -11.7 dB |
| `spang` | attract | 898 of 899 | -0.02 and +1.16 dB | 0.979 | -11.2 dB |
| `spang` | play | 898 of 899 | +0.10 and +0.60 dB | 0.992 | -6.5 dB |
| `dokaben` | attract | 899 of 899 | -0.03 and -0.64 dB | 0.998 | -10.5 dB |
| `dokaben` | play | 899 of 899 | -0.05 and -0.62 dB | 0.998 | -8.6 dB |
| `cworld` | attract | 899 of 899 | silent on both sides | |  |
| `cworld` | play | 899 of 899 | +0.06 and -0.42 dB | 0.997 | -8.4 dB |
| `hatena` | attract | 899 of 899 | silent on both sides | |  |
| `hatena` | play | 899 of 899 | -0.03 and -0.35 dB | 0.999 | -14.2 dB |
| `qtono1` | attract | 899 of 899 | silent on both sides | |  |
| `qtono1` | play | 878 of 899 | +0.04 and -0.21 dB | 0.996 | -8.3 dB |
| `qsangoku` | attract | 878 of 899 | silent on both sides | |  |
| `qsangoku` | play | 878 of 899 | +0.04 and -0.59 dB | 0.995 | -7.7 dB |

The pictures that differ:

* one at the start of Pang and of Super Pang (picture 4), and three of Block Block (one tile of 8 x 8): the game is writing the picture at the moment it is drawn, and a few clocks decide;
* 21 at the start of the two quizzes of 1991 (the first 84 frames, the messages of the RAM test): MAME itself gives two different start-ups from one launch to the next, ours is one of them. From there on every picture is the same.

The last column is the difference of the two sounds once laid on each other, against MAME's own level: -10 dB is a third of it. The notes, their levels and their timbre agree; the rest is mostly above 4 kHz, where the two
programs join the chips' samples differently. On Pang, all 17,900 writes to the YM2413 were the same, in the same order. With the real chip's instrument table in MAME instead of ymfm's, Pang's cosine goes from 0.993 to 0.989.
The play route of Block Block is not compared: the board counts the turns of its dials, which the tool cannot give to MAME.

On Pang, Hatena and Dokaben every port access of the first 300 frames was compared too (57,000 to 206,000 a game): the same order, the same values and the same time within 30 Z80 clocks, but for the bit below.
It is agreement with MAME, whose source this model was written from, not a measure of the board itself.

## 4. The five measures

* **Native code**: on the eight sets converted, every instruction of the conversion's own routes (1,200 frames of attract mode, 1,800 of play) ran on native steps; the counted interpreter remains for the rest, and
  every report gives its share. Past those routes nothing was measured.
* **CPU fidelity**: the Z80 is the shared core, checked at every conversion against a fully interpreted run (registers, RAM, picture and sound). Its own evidence is in [CPU_Z80.md](CPU_Z80.md).
* **Hardware fidelity**: after MAME, not checked against a board. Not known: the length of the vertical blank (MAME's own source says its 2.5 ms are « not accurate »), what port 5 answers before the first
  interrupt (MAME gives 0 or 1 from one run to the next), the RAM at power-on. The YM2413's built-in instruments are ymfm's free table, which differs from the table read out of a real chip in 24 of 144 bytes: some voices
  sound slightly different. The levels are MAME's, with no analogue filter.
* **Gameplay validation**: scripted routes only. Nobody has played yet.
* **Physical latency**: not measured.

## 5. Not done yet

A person's play test, the twelve sets never converted, Linux, longer routes, the frame cost, a match between two PCs, the dials against MAME (only Block Block's attract mode is compared), and the player's own YM2413 table.
