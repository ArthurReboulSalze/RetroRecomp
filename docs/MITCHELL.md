# Mitchell's Kabuki board: Pang and its family

**Supported from 1.20.0** (`mitchell`), on the owner's acceptance of 23 December 2026. The board converts through the shared arcade player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). This page says what converts, what was
measured and what is not known. The owner played three of its games, Pang, Quiz Tonosama no Yabou and, in a match between two PCs, Super Pang; the others were run by scripts only. Sources and licences: [mitchell.md](../licenses/mitchell.md).

## At a glance

| | |
|---|---|
| What you give | a MAME or FBNeo romset ZIP. No firmware |
| Controls | a joystick and one or two buttons; four answer buttons on the quiz games; a dial on three sets of Block Block ([CONTROLS.md](CONTROLS.md#mitchell)) |
| Settings | in the game's own test menu (key 0), kept by the board's EEPROM; no DIP switches |
| What the cabinet keeps | the EEPROM, and the battery RAM on the Super Pang and Block Block boards |
| Players | two, on one PC or by [multiplayer](MULTIPLAYER.md#machines) |
| Qualification | the `mitchell` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list) |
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

That is 20 of the driver's 39 sets, and 18 were converted, each checked against its own fully interpreted run. **Two were never converted**, for want of a complete romset: `pompingw` (Pomping World, 2 files missing) and
`dokaben2` (Dokaben 2, 9 files missing). They share their board's code, which is a reason to expect them to work and no proof.
Pang! 3 runs on a CPS-1 board and belongs to [CPS1.md](CPS1.md).

## 2. Route

* **The Kabuki** decodes each byte in two ways, one for the instruction fetches and one for the data, from its address and four numbers per game. The conversion undoes it once, with the code of the CPS-1.5
  boards: the game holds the two decoded views, and neither the numbers nor the encrypted ROM. Ten games' numbers cover sixteen sets; the four bootlegs need none. A romset can be given back from an export:
  the encryption is done again and checked against the catalogue.
* **The Z80** runs on native steps translated at every byte of its program ROM (`z80_boards`). Code in the work RAM (Super Pang copies some there) is learned in a first pass and guarded by its live bytes.
* **The picture** is drawn once, at the start of the vertical blank, as MAME does. The Z80 gets two interrupts a frame, at lines 240 and 0, and tells them apart by a bit of port 5.
* **The sound** is ymfm's YM2413 and the CPS-1's MSM6295, in mono.
* **The dials** of three Block Block sets (`blockr2`, `blockj`, `blockbl`) turn with the left and right directions or the left stick; the mouse does not turn them. Scripted
  games were played with the directions, and MAME reads the same turns (section 3); nobody has tried a stick or a real dial. `block` and `blockr1` are played with a joystick.
* **At power-on**, what the palette RAM holds on a real board is not known. The model starts with MAME's colours, because Quiz Tonosama no Yabou shows its first menu before it writes any.

**The two quizzes of 1991.** On the board, Quiz Tonosama no Yabou and Quiz Sangokushi open on a silent menu for the operator (game information, analyser, test program) and wait there; the game passes it by itself after
each start, by pressing the second player's Start once when the menu is on the screen, and the test switch (key 0) brings the menu back during the game. The board recognises the menu by the tile numbers the
game shows, not by a time, and the press is part of the emulated board: it is the same on every PC and in every saved state. The game's own code is not changed. For development,
`RETRO_RECOMP_OPERATOR_MENU=1` keeps the start-up of the board.

## 3. The comparison with MAME

The converted executables against MAME 0.289, 22 and 23 December 2026: 3,600 frames, one picture in four, the same controls on both sides. The tool is `tools/mitchell_mame_compare.py`; it needs a MAME of your own, the
romset and the converted game. **The reference is not a plain MAME**: the YM2413 holds a table of 144 bytes, its instruments, which MAME reads from the device romset `ym2413.zip`, a dump of a chip. Our games have
ymfm's free table, which differs from it in 24 bytes. The tool writes a `ym2413.zip` from the pinned ymfm's source (BSD-3-Clause) and gives it to MAME, so that both sides play the same instruments. With
`--voices own` MAME keeps the `ym2413.zip` of the player's own romset folder; this project neither holds that file nor points to it.

| Set | Route | Pictures identical | Level, median and worst second | Spectrum cosine | What is left of a second, median and worst | Of it, above 4 kHz |
|---|---|---|---|---|---|---|
| `block` | attract | 896 of 899 | -0.44 and -0.82 dB | 0.995 | -6.7 and -2.7 dB | 19 % |
| `block` | play | 899 of 899 | -0.45 and -1.24 dB | 0.994 | -4.6 and -1.3 dB | 21 % |
| `blockr1` | play | 898 of 899 | -0.54 and -1.34 dB | 0.992 | -4.9 and -0.7 dB | 20 % |
| `blockr2` | attract | 893 of 899 | -0.46 and -0.83 dB | 0.994 | -6.4 and -2.2 dB | 20 % |
| `blockr2` | play, dials | 899 of 899 | -0.48 and -1.16 dB | 0.993 | -5.0 and -1.3 dB | 28 % |
| `blockj` | play, dials | 899 of 899 | -0.45 and -1.35 dB | 0.994 | -5.4 and -0.3 dB | 22 % |
| `blockbl` | play, dials | 899 of 899 | -0.38 and -0.72 dB | 0.994 | -5.0 and -0.5 dB | 25 % |
| `pang` | attract | 898 of 899 | -0.34 and -0.40 dB | 0.999 | -22.7 and -7.9 dB | 14 % |
| `pang` | play | 899 of 899 | +0.06 and +0.62 dB | 0.993 | -11.7 and -2.5 dB | 77 % |
| `bbros` | attract | 898 of 899 | -0.34 and -0.41 dB | 0.999 | -22.4 and -12.2 dB | 13 % |
| `bbros` | play | 898 of 899 | +0.07 and +0.59 dB | 0.994 | -11.2 and -3.2 dB | 80 % |
| `pangb` | attract | 898 of 899 | silent on both sides | | | |
| `pangb` | play | 899 of 899 | +0.08 and +0.49 dB | 0.994 | -10.7 and -1.1 dB | 81 % |
| `pangbold` | attract | 899 of 899 | silent on both sides | | | |
| `pangbold` | play | 898 of 899 | +0.08 and +0.91 dB | 0.992 | -10.6 and -0.5 dB | 80 % |
| `pangb2` | attract | 898 of 899 | -0.34 and -0.40 dB | 0.999 | -22.7 and -7.9 dB | 14 % |
| `pangb2` | play | 898 of 899 | +0.04 and +0.57 dB | 0.996 | -12.2 and -3.4 dB | 68 % |
| `sbbros` | attract | 898 of 899 | -0.06 and +1.21 dB | 0.980 | -16.1 and +0.5 dB | 45 % |
| `sbbros` | play | 898 of 899 | +0.07 and +0.60 dB | 0.993 | -6.9 and -0.2 dB | 79 % |
| `spangj` | attract | 898 of 899 | -0.04 and +1.17 dB | 0.979 | -11.2 and +0.8 dB | 46 % |
| `spangj` | play | 899 of 899 | +0.13 and +0.61 dB | 0.989 | -5.5 and -0.2 dB | 80 % |
| `spang` | attract | 899 of 899 | -0.02 and +1.16 dB | 0.979 | -11.2 and +0.7 dB | 43 % |
| `spang` | play | 898 of 899 | +0.10 and +0.60 dB | 0.992 | -6.5 and -0.5 dB | 80 % |
| `dokaben` | attract | 899 of 899 | -0.03 and -0.64 dB | 0.998 | -10.5 and -0.8 dB | 25 % |
| `dokaben` | play | 899 of 899 | -0.05 and -0.62 dB | 0.998 | -8.6 and +0.5 dB | 17 % |
| `cworld` | attract | 899 of 899 | silent on both sides | | | |
| `cworld` | play | 899 of 899 | +0.06 and -0.42 dB | 0.997 | -8.4 and -4.3 dB | 78 % |
| `hatena` | attract | 899 of 899 | silent on both sides | | | |
| `hatena` | play | 899 of 899 | -0.03 and -0.35 dB | 0.999 | -14.2 and -3.5 dB | 38 % |
| `qtono1` | attract | 877 of 899; from the game on 876 of 877 | silent on both sides | | | |
| `qtono1` | play | 878 of 899; from the game on 877 of 877 | +0.03 and -0.20 dB | 0.996 | -8.2 and -2.4 dB | 66 % |
| `qsangoku` | attract | 878 of 899; from the game on 876 of 876 | silent on both sides | | | |
| `qsangoku` | play | 878 of 899; from the game on 876 of 876 | +0.04 and -0.59 dB | 0.995 | -7.9 and -3.7 dB | 52 % |

The pictures that differ:

* one tile of 8 x 8, or 64 points at most, in ten pictures of Block Block's sets and in one of Quiz Tonosama no Yabou: the game is probably writing it at the moment the picture is drawn, where a few clocks decide;
* the start of some games (picture 4 of Pang, of Super Pang and of their variants, the first 84 frames of the two quizzes of 1991, the messages of the RAM test): **MAME itself gives two start-ups** from one launch to the next, and
  ours is one of them. In eight launches each, MAME's start-up was ours twice for `qtono1` and five times for `qsangoku`; the table keeps the launch it was made with. Why MAME has two is not known.

Two of Pang's bootlegs, `pangb` and `pangbold`, play no sound in attract mode, where Pang does: MAME is silent on them too, so it is the bootlegs' own program. Their games have sound.

The two quizzes leave their operator's menu by themselves here (section 2). MAME is given the second player's Start at the frames our game pressed it, and « from the game on » counts what follows.

« What is left » is the difference of the two sounds once laid on each other, against MAME's own level: -10 dB is a third of it, 0 dB as loud as the sound. The levels and the spectra agree; the samples do not. In
the worst second the difference is as loud as the sound (Dokaben's play route, +0.5 dB) or louder (Super Pang's attract mode, +0.7 dB, and `spangj`'s, +0.8 dB). Where it sits depends on the route: 13 to 81 % of it is above 4 kHz.
Its cause is not established; the two programs join the chips' samples differently, and that was not isolated.

**The dials.** On `blockr2`, `blockj` and `blockbl` the tool turns MAME's own dials to the place ours have at the start of each frame. The games read a count that had moved 90 to 107 times for each player,
and MAME never held another place when they did. That says the counters answer as MAME's do for turns given frame by frame, not how a real dial feels.

Two more were done once during the development, with scripts that are not in the repository, and are given as that: on Pang all 17,900 writes to the YM2413 were the same, in the same order; and with a real chip's
instrument table in MAME, the cosine of Pang's play route went from 0.993 to 0.989.

In the same way, on Pang, Hatena and Dokaben every port access of the first 300 frames was compared (57,000 to 206,000 a game): the same order, the same values and the same time within 30 Z80 clocks, but for the bit below.
It is agreement with MAME, whose source this model was written from, not a measure of the board itself.

Without any ROM, `tools/mitchell_board_selftest.py` compiles the board, its picture and the YM2413 and checks them on authored data: the EEPROM's lines, the maps, the dials' counters, the operator's menu, the states,
and a small program run on native steps, through a state and interpreted.

## 4. The five measures

* **Native code**: on the 18 sets converted, every instruction of the conversion's own routes (1,200 frames of attract mode, 1,800 of play) ran on native steps; on nine sets a random route of 18,000 frames too, and
  on Super Pang a script of 18,000 frames its conversion had never seen. The counted interpreter remains for the rest, and every report gives its share.
* **CPU fidelity**: the Z80 is the shared core, checked at every conversion against a fully interpreted run (registers, RAM, picture and sound). Its own evidence is in [CPU_Z80.md](CPU_Z80.md).
* **Hardware fidelity**: after MAME, not checked against a board. Not known: the length of the vertical blank (MAME's own source says its 2.5 ms are « not accurate »), what port 5 answers before the first
  interrupt (MAME gives 0 or 1 from one run to the next), the RAM at power-on. The YM2413's built-in instruments are ymfm's free table, which differs from the table read out of a real chip in 24 of 144 bytes: some voices
  sound slightly different. The levels are MAME's, with no analogue filter. One difference is on purpose: the two quizzes of 1991 pass their operator's menu by themselves (section 2).
* **Gameplay validation**: the owner played Pang and Quiz Tonosama no Yabou and accepted them ([QUALIFICATION.md](QUALIFICATION.md#owner-acceptance-mitchells-board-23-december-2026)). The pictures of the scripted play routes
  were looked at on twelve sets: each reaches its game, with two players on `block` and `blockr1` and one on the ten others, whose board has one coin slot (section 5). On the 18,000-frame routes, looked at on nine sets, both
  sides play on every one; `blockj` and `blockbl` have no such route, so no picture shows a second player there. Nobody listened to those, and no game was played to its end.
* **Physical latency**: not measured. The cost of a frame is not measured either.

## 5. States, saves, multiplayer, Linux

* **Quick states** (F8 and F9): every conversion checks that a fresh process goes on from a state as the run that saved it. On eight sets, 15 damaged or cut states were refused and left the game as it was, and a missing
  state creates nothing (`tools/arcade_states_check.py`).
* **What the cabinet keeps**: the EEPROM of every game (a level set in Pang's test menu is there at the next start), and the 8 KiB of battery RAM of Super Pang and Block Block. That RAM is written to the save and read back:
  after a played run and a restart, 647 of its bytes on Super Pang are still the played run's and not a first start's, 9 on Block Block. Nothing a player would see in them, a table of scores for example, was shown to survive.
* **Multiplayer** was tried on one PC first, two hidden copies of the same export: Pang, Super Pang, Block Block (`blockr2`) and Quiz Tonosama no Yabou, 3,000 frames each, on the delay tier and on the rollback tier with 60 ms of
  latency, 10 ms of jitter and 2 % of loss: 50 digests of 50 equal every time. The same again on those four with a save, a load and a restart during the match, and on Pang and Super Pang with a save of the host's that the guest does not have
  (a level set in the test menu, a battery RAM that has played): both start from it. One of these first failed on `blockr2`: the board refused a right snapshot, taken when an instruction at the very end of a frame had
  written to the sound chip. The check was corrected on 23 December 2026, before the first release; a quick state taken at such a moment would have been refused too. The owner played Super Pang between two PCs on 30 December 2026.
* **One coin slot** on every set but `block` and `blockr1`, as MAME gives the board: player 2's coin does nothing, player 1 inserts the coins for both, and each player presses their own Start.
* **Linux**: the same eight sets, converted from the same commit on Debian 13 (WSL), give the hashes of Windows on the 24 routes (attract mode, play, 18,000 random frames: picture, sound, RAM, registers and the count of
  native steps), 0 interpreted, and refuse the same damaged states. Two were opened in a window without a screen, which draws their picture. Nobody has played them on Linux by hand.
* **Shared paths**: not shared, on the owner's decision of 23 December 2026 (« Oui, sans partage »). The program is translated whole, so there is nothing to learn on most sets; Super Pang copies code to its work RAM, which its conversion learns in a first pass. With that already
  known, a standard conversion took one pass and 16.6 s in place of two and 23.5 s, for the same game: the same hashes and 0 interpreted instructions either way.

## 6. What "supported" means here

A romset of this board that you own becomes one Windows or Linux program: the Z80 is translated to native code, what a game copies to its RAM is learned by the conversion itself, and every route played is compared
with a fully interpreted run. It does not promise more than that. Known limits:

- **20 of the 39 sets** are in scope, 18 were converted. The mahjong and poker games, the bootlegs on another board and the sets MAME marks as not working are refused.
- **Code the routes never reached** is interpreted and counted when you play it (F12 records it, and converting again translates it).
- **Three of its games were played by a person**, Pang, Quiz Tonosama no Yabou and Super Pang (in a match, below); the others by scripts only.
- **Multiplayer** was played by the owner between two PCs on a home network (Super Pang, 30 December 2026), never over the Internet.
- **The battery RAM** of Super Pang and Block Block is kept, but nothing a player would see in it, a table of scores for example, was shown to survive.
- The pictures and the sound are compared with MAME 0.289, an emulator, not with a board. The samples of the two sounds differ (section 3), and the cause is not established.
- The player's own YM2413 instrument table cannot be used. Full-game coverage and physical latency are not claimed.
