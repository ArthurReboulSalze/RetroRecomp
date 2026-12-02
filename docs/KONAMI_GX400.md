# Konami GX400 arcade boards

**Experimental and in development** (`gx400`, from 2 December 2026). Two of the ten board types, Salamander's and Black Panther's, convert through the shared arcade
player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)), **for development only**: no installation lists the machine. This page says what is converted, what was measured and
what is not decided. Sources and licences: [konami-gx400.md](../licenses/konami-gx400.md).

## 1. What is converted and what is not

The boards of MAME's `nemesis.cpp`: the GX400 itself, whose games load their code in RAM, and the boards that came before and after it. All have a 68000, a sound Z80, two
tilemaps that scroll by line and by column, and zoomed sprites whose shapes the game writes in RAM; 256 x 224 at 60.6 Hz. Accepted: MAME or FBNeo romset ZIPs,
recognised by the CRC of their program ROMs, never by name, then checked file by file against the catalogue's SHA-1. No firmware file is needed beside the romset.

| Board type | Sets | Games | 68000 | Z80 | Sound | State |
|---|---|---|---|---|---|---|
| `salamand` | 5 | Salamander, Life Force | 9.216 MHz | 3.58 MHz | YM2151, K007232, VLM5030 | converts for development |
| `blkpnthr` | 1 | Black Panther | 9.216 MHz | 3.58 MHz | YM2151, K007232 | converts for development |
| `nemesis` | 2 | Nemesis | 9.216 MHz | 1.79 MHz | two AY-3-8910, K005289, RC filters | next |
| `gx400`, `gradius` | 3 | TwinBee, Galactic Warriors, Gradius | 9.216 MHz, code in RAM | 1.79 MHz | the same, VLM5030 | after it |
| `konamigt`, `rf2_gx400` | 2 | Konami GT, Red Fighter | 9.216 MHz | 1.79 MHz | the same | a steering wheel |
| `hcrash` | 2 | Hyper Crash | 6.144 MHz | 3.58 MHz | YM2151, K007232, VLM5030 | a wheel and a pedal |
| `citybomb`, `nyanpani` | 4 | City Bomber, Kitten Kaboodle | 9.216 MHz | 3.58 MHz | YM3812, K007232, K051649 | last |

That is 19 of the 24 sets of the driver; 6 of them convert today. The five sets of the Bubble System (`bubsys`, `bs_gradius`, `bs_gwarrior`, `bs_rf2`, `bs_twinbee`) are identified and refused:
MAME only simulates the controller of their bubble memory and marks them so.

## 2. Route

The same as the Konami 68000 boards' ([KONAMI.md](KONAMI.md)): our own board model in C after MAME's BSD-3-Clause files, the shared 68000 (`m68000_boards`) and sound Z80
(`z80_boards`) with their native steps, ymfm's YM2151. The K007232 and the walk of the quick state are the Konami boards' own files. The two processors are kept in step by the rule of
KONAMI.md, section 3: the Z80 runs up to the start of the 68000's instruction before any access to something they share.

Four things are particular to these boards:

* The whole picture is drawn at the start of the vertical blank from what the RAMs hold then, as MAME does. Nothing cuts it in the middle.
* The interrupt is a level the vertical blank raises when the game's latch allows it, level 1 on Salamander's board and level 2 on Black Panther's; the game drops it by writing the latch.
* The VLM5030 makes 8,135 samples a second and the YM2151 55,930: straight lines join the first ones, in integers. The noise of its unvoiced frames comes from a shift register
  of ours where MAME takes a random number, so a voice is not MAME's sample for sample.
* The watchdog never bites and the lamps and coin locks are not shown.

## 3. The comparison with MAME

Against MAME 0.289 (a local copy, `tools/konami_mame_compare.py`), which is older than the pinned source. 3,600 frames, one picture in ten, the interpreted probe, 2 December 2026:

| Set | Route | Pictures identical | Sound windows | Level, median and worst | Spectrum cosine |
|---|---|---|---|---|---|
| `salamand` | attract | 356 of 360 | 28 | 0.00 and -0.33 dB | 0.992 |
| `salamand` | play, two players | 356 of 360 | 50 | 0.00 and -0.58 dB | 0.998 |
| `blkpnthr` | attract | 360 of 360 | 34 | 0.00 and 0.06 dB | 0.997 |
| `blkpnthr` | play, two players | 360 of 360 | 50 | 0.00 and 0.25 dB | 0.998 |

The four different pictures of `salamand` are the same on both routes, frames 79 to 109: the game tests its RAM before it writes its palette. MAME shows its own default colours there, ours is black.
It is agreement with MAME, whose source this model was written from, not a measure of the boards themselves.

The chips' own checks, on authored data: `tools/gx400_chips_selftest.py` (30 checks of the VLM5030 and of the picture).

## 4. The first conversions

Scan level Standard, Windows x64, 2 December 2026, two routes of 3,600 frames each. The reference is our own board model with every instruction interpreted.

| Set | 68000, native / interpreted | Z80, native / interpreted | Replay of the compressed game | Quick state in a fresh process | Snapshot checks |
|---|---|---|---|---|---|
| `salamand` | 92,147,567 / 0 | 39,343,566 / 0 | identical | identical, the cut state refused | 36 of 36 |
| `blkpnthr` | 109,551,252 / 0 | 41,154,806 / 0 | identical | identical, the cut state refused | 36 of 36 |

## 5. Known limits

* The memories of a board are 0 at power-on and the picture's palette black; MAME's are 0 and its palette a default one.
* MAME samples the interrupts earlier in a branch not taken and in SUBQ to an address register: the limit of KONAMI.md, section 4, applies.
* The bus waits between the 68000 and the video RAMs are not modelled, as in MAME.
* « Flip screen » and the cocktail cabinet follow MAME's drawing; no game was played so.

## 6. The five measures

* **Native code:** the figures of section 4, on the routes played. The interpreter fallback is counted per processor in each report.
* **CPU fidelity:** native steps against our own interpreted reference, equal frame by frame on those routes. No independent oracle for the whole board.
* **Hardware fidelity:** not validated. Agreement with MAME on two sets, no comparison with a board.
* **Gameplay validation:** none. No person has played a converted game of this machine yet.
* **Physical latency:** not measured.

## 7. In the project

`retrorecomp/systems/konami_gx400.py` (profile), `retrorecomp/gx400.py` (romsets), `gx400_catalogue.py` with `assets/gx400-catalogue.json` (made by
`tools/build_gx400_catalogue.py`), `gx400_board.py` (the arcade machine), `native/gx400_machine/`. Tests: `tests/test_gx400.py`.
Comparison: `tools/konami_mame_compare.py`, with `native/konami_machine/konami_probe.c` built with `GX400`.
