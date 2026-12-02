# Konami 68000 arcade boards

**Experimental and in development** (`konami`, from 2 December 2026): the profile identifies romsets and writes report skeletons. **Nothing is
converted yet**, and no installation lists the machine. This page says what the machine will convert, by which route, and what is not decided.
Sources and licences: [konami-machine.md](../licenses/konami-machine.md).

## 1. What is converted and what is not

The boards of two MAME drivers, `tmnt.cpp` and `tmnt2.cpp`: a 68000 and a sound Z80 around Konami's tile, sprite, priority and sample chips.
Accepted: MAME or FBNeo romset ZIPs, recognised by the CRC of their program ROMs, never by name, then checked file by file against the catalogue's
SHA-1. A merged archive gives the set of its name, or the parent; a split clone needs its parent ZIP in the same folder.

| Board type | Sets | Games | 68000 | Z80 | Sprites | Samples | More |
|---|---|---|---|---|---|---|---|
| `tmnt` | 14 | Teenage Mutant Ninja Turtles | 8 MHz | 3.58 MHz | K051960 | K007232, uPD7759, a title-music ROM | |
| `mia` | 2 | M.I.A. | 8 MHz | 3.58 MHz | K051960 | K007232 | two work RAMs |
| `punkshot` | 5 | Punk Shot | 12 MHz | 3.58 MHz | K051960 | K053260 | K053251 |
| `thndrx2` | 3 | Thunder Cross II | 12 MHz | 3.58 MHz | K051960 | K053260 | K053251, K054000, EEPROM |
| `lgtnfght` | 4 | Lightning Fighters, Trigon | 12 MHz | 3.58 MHz | K053245 | K053260 | K053251, vertical |
| `blswhstl` | 3 | Bells & Whistles, Detana!! Twin Bee | 16 MHz | 3.58 MHz | K053245 | K053260 | K053251, K054000, EEPROM, vertical |
| `ssriders` | 13 | Sunset Riders | 16 MHz | 8 MHz | K053245 | K053260 | K053251, EEPROM, a protection |
| `tmnt2` | 8 | Turtles in Time, Quiz Gakumon no Susume | 16 MHz | 8 MHz | K053245 | K053260 | K053251, EEPROM, K053990 |

That is 52 of the 61 sets of the two drivers. All have K052109 and K051962 tilemaps and a YM2151. The others are identified and refused with their reason:

| Sets | Reason |
|---|---|
| `cuebrick` | a board without a sound processor |
| `prmrsocr`, `prmrsocrj` | a rotating layer and another sound chip |
| `glfgreat` and its two clones | not working in MAME |
| `tmntucbl`, `ssridersb`, `ssriders2` | bootlegs |

Not here: Konami's other 68000 boards (GX400 with Nemesis and Salamander, X-Men, Twin16, Gradius III), which are later work or not planned, and the
games on Konami's own 6809-type processor (Vendetta, The Simpsons, Aliens). The Japanese M.I.A. is a Twin16 game.

No firmware is needed. The boards with an EEPROM start from the contents file of the romset when the archive carries it (recent MAME and FBNeo
romsets do): it is the player's own file, never supplied. How a game starts from a blank chip is to be checked when those boards run.

## 2. Route

The CPS-1 method ([CPS1.md](CPS1.md)): a board model in our own C after MAME's BSD-3-Clause drivers and chips, ymfm for the YM2151, Musashi and the pinned
Z80 core as the interpreted reference, the project's 68000 and Z80 translation above them, every interpreted instruction counted per processor. No GPL
part goes into a game. The 68000 runs on the piece shared by the arcade machines started in December 2026.

| Item | State |
|---|---|
| Profile, catalogue, identification, report skeleton | done (stage 1) |
| Board model on the reference processors (M.I.A., then Teenage Mutant Ninja Turtles) | next |
| The K053260 boards, the protections | after it |
| Native code, player, multiplayer | after it |

## 3. Known limits of the route, before any measure

* The protections of Sunset Riders and Turtles in Time are simulated in MAME, not known: a model after MAME's inherits its approximations.
* Punk Shot reads an address MAME answers with a random number. Ours will answer with a value that belongs to the machine's state.
* Bus waits between the 68000 and the video chips are in no model read so far.
* Four-player cabinets have no Start button: a coin, then an attack button.

## 4. The five measures

| Measure | Today |
|---|---|
| Native code | nothing is converted: not measured |
| CPU fidelity | not measured |
| Hardware fidelity | not measured; a later agreement with MAME will not be a proof about the boards |
| Gameplay validation | none |
| Physical latency | not measured |

## 5. In the project

| Part | Files |
|---|---|
| Profile | `retrorecomp/systems/konami.py` |
| Catalogue | `assets/konami-catalogue.json`, built by `tools/build_konami_catalogue.py` from pinned MAME sources; read by `retrorecomp/konami_catalogue.py` |
| Romsets | `retrorecomp/konami_sets.py`, on the arcade reader shared with the Capcom boards (`capcom_sets.py`) |
| Report skeleton | `retrorecomp/konami_conversion.py` |
| Tests | `tests/test_konami.py` |
