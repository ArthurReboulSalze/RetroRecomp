# Mega-CD / Sega CD

**Experimental and in development** (`megacd`, from 2 December 2026): discs and BIOS files are identified, and a **developer** can convert a disc into an
executable that plays in a window. **No installation lists the machine**, and nobody has played a converted game yet. This page says what the machine
converts, by which route, what was checked and what is not decided. Licences: [segacdrecomp.md](../licenses/segacdrecomp.md).

## 1. What is converted and what is not

Accepted: a Mega-CD disc as the player gives it, a CHD, a CUE sheet with its BIN files or an ISO. It is recognised by the `SEGADISCSYSTEM` of its first
sector, never by its extension; a disc of another machine in the same container is left to it. The game's identity is the digest of its raw sectors, so a
CHD and the CUE/BIN set it was made from are the same game.

**Every zone** is in scope: US and Japan at 60 Hz, Europe at 50 Hz. The zone comes from the disc's security code (byte `0x20B`), not from the header's region
field, which says "J" on US discs (Snatcher, Super Strike Trilogy).

| Zone | Mark | Evidence | BIOS | Video |
|---|---|---|---|---|
| US | `7A` | the 64 US discs of the maintainer's library | US | NTSC |
| Europe | `64` | the security block inside the European BIOS 1.00; no European disc tried yet | European | PAL |
| Japan | `A1` | known from emulators' documentation; **no Japanese disc seen yet** | Japanese | NTSC |

A disc whose mark is none of these is refused with the mark. The BIOS is the player's own 128 KiB file, checked by its SHA-1 against the table of
`megacd_bios.py` (the values of MAME 0.289), and it must be of the disc's own zone: a disc whose zone has no BIOS given is refused with that sentence. A BIOS of
another zone is never used in its place, and there is no region bypass: the BIOS itself refuses a console of another zone.

Not in the first version: the RAM cartridge, a Mega Drive cartridge with a disc, CD+G, the light guns and the mouse, 32X discs, changing discs during play.

## 2. Route

[mstan/segacdrecomp](https://github.com/mstan/segacdrecomp) at `73c9508`: the CD unit's devices, the scheduler of the two 68000 and the interpreter, with the
Genesis engine it pins (`767e17d`) and the 68000 core with contexts (`6326f4f`), in a checkout of its own. The machine file, the native code and the player
are ours; the Mega Drive's files and its pin are not touched. PolyForm Noncommercial, as the Mega Drive, with parts of ares under ISC; **no GPL part goes into a
game**. ares (ISC) stays the fallback. The pins change only on a review, never by themselves.

Native code: the code both 68000 run is loaded from the disc into RAM, so it is observed on a fresh interpreted run, and each observed instruction becomes a step
that compares the live memory words before it runs. Anything else goes to the interpreter, counted per processor (`main`, `sub` for the CD unit's 68000,
`sound` for the Z80) and never added.

## 3. The engine gate (2 December 2026)

An all-interpreted build of the pinned engine, headless, on the maintainer's discs and BIOS files, then the first native code. None of these numbers is a
measure of gameplay, of sound or of speed.

| Question | Result |
|---|---|
| US BIOS 2.00 to the CD player screen | yes |
| Japanese 1.00 and European 1.00 (50 Hz) BIOS to their player screens | yes |
| Eight US discs to their title or introduction, 9,000 frames each | 8 of 8, no stop |
| Native code equal to the interpreted run (Sonic CD, 5,400 frames, both CPUs, memories, VDP, picture) | identical; 8,925 instructions, both 68000 100 % native on that run; the Z80 still interpreted |
| Route never observed | falls to the counted interpreter, still identical over 6,000 frames |
| Pictures against MAME 0.289, on pictures rich enough to compare | 91 of 111 equal (Batman Returns, Final Fight CD); Sonic CD 14 of 14, Snatcher 14 of 17, Lunar Eternal Blue 14 of 14 (without backup memory on both sides); the three video games less |

Faults of the engine that the panel showed, corrected by anchored edits of a private copy, each with the game that showed it:

| Game | Fault | Correction |
|---|---|---|
| Lunar Eternal Blue | the main 68000 waits for word RAM it does not own, then the run stops | open bus on a read, a write ignored |
| Batman Returns | the CD controller's interrupt held as a level: its handler re-enters until it overwrites its stack | latched on an event, cleared on acknowledge, only while enabled |
| Snatcher | the vertical interrupt arrives with the blanking flag, which the game never sees | 588 master clocks later |
| Final Fight CD | a track jump of 2 s and the old position reported while seeking | radial distance (integers), target and code F from the start |

50 Hz costs 15 anchored replacements in four files (master clock, 313 lines, the clocks of the main 68000 and the Z80, one status bit); the scheduler is not
redone. Not checked: any PAL or Japanese disc, the 240-line mode, the VDP's approximate line counter, the seek time against a real drive, sound, speed.

### Since the gate: what stopped the game

The corrections are now anchored patches of the project (`retrorecomp/megacd_patches.py`), each with what showed it. The cases where the engine stopped the run
without any game of the gate needing them became behaviours, after the Mega-CD of ares (ISC); they are counted and reported when the conversion must see them:

| Case | Now |
|---|---|
| a register or an address nothing answers | open bus on a read, nothing on a write, counted per processor |
| the priority mode the manual forbids | the write is ignored |
| a mode 2 sector | reaches the CD controller like another |
| an odd byte count of a CD transfer, or a destination that is no memory | the last word is whole; no transfer |
| a drive command it does not know | the drive's error answer, noted |
| CD audio that cannot be played, de-emphasis, double speed | silence, counted; played plainly |
| a word at an odd address | the 68000's exception (vector 3); its frame always says "read" and holds the address of the next instruction |
| the Z80's I/O instructions | open bus, nothing |

What still stops a game, with the reason and the program counters: an unreadable sector, a program that runs out of the memory, an instruction the interpreter
does not know, a memory wait nobody ends, an odd stack during such an exception. `tools/megacd_machine_selftest.py` checks these on authored programs, native
code included, with two positive controls.

## 4. A conversion

`megacd_conversion.convert`, started by a developer: the routes (no input; Start through the titles, then a deterministic walk) run on the machine that
interprets everything and records the distinct instructions of both 68000; these become native steps; the same routes must then give, at every frame, the same
digest of the three processors, the memories, the VDP, the picture and every sound event, first on a probe without a window, then on the delivered executable. The
Z80 is the piece the arcade boards share (`z80_boards`): its code lives in its 8 KiB of RAM, each step is guarded by the live bytes. The executable holds the program, the player's BIOS and the disc's sectors (the common pack: about 600 MB for a full disc).

2 December 2026, the maintainer's discs, Windows, portable toolchain, four compiler jobs:

| What | Result |
|---|---|
| The gate's eight US discs through the project's own modules, 9,000 frames each, Start at the title | 8 of 8 without a stop; native = interpreted at every frame; 8,144 to 10,248 steps; no interpreted instruction of the two 68000 on these routes |
| Final Fight CD converted (quick level: one route of 7,200 frames) | a real executable; the route starts a game and fights in the first street; 18,089 steps; both 68000 100 % native **on that route**, the Z80 0 % (52 million interpreted) |
| Sonic CD converted the same way | executable built and equal to the reference on its route; no interpreted instruction of the two 68000 on it |
| Sonic CD, its executable in a hidden window (software renderer, no sound device) | 600 frames, the loop runs to its end |
| The three BIOS, without a disc | the European one at 50 Hz, the Japanese and the US one at 60 Hz, each to its player screen |

With the native Z80 (same day, probes only, 2,400 frames, Start at the title): Sonic CD and Batman Returns equal their interpreted runs at every frame with **no
interpreted instruction on any of the three processors** (12.6 and 25.0 million Z80 instructions). The table above dates from before it. **Snatcher** was then converted (quick level, 7,200 frames): the route starts a new game and reaches
the Junker headquarters, the delivered executable equals the reference, and nothing is interpreted on the three processors **on that route**.

The line of the Z80's vertical interrupt now rises at every blanking and falls one line later, as ares does: the engine raised it only when the VDP's register
allowed the main 68000's, and kept it until taken. An authored program showed it (the self-test).

## 5. Saves

The CD unit keeps 8 KiB of backup memory, which a game refuses when it is not formatted. The machine **formats it itself** (`megacd_format.c`), and Sonic CD wrote its
own save in a memory formatted that way. One file per game, `datas/saves/<game>-<disc>.rrsram`, survives a rebuild of the game; an unusable file is set aside,
never deleted. **Quick states and the multiplayer snapshot are not there yet**: F8 is refused.

## 6. Sound

`megacd_sound.cpp` mixes four sources on the CD unit's clock into 44.1 kHz stereo, in integers: the YM2612 (ymfm, BSD-3-Clause, as the Genesis engine carries it), a PSG of
our own, the RF5C164 and the CD audio. The **levels between them are not compared** with MAME nor with a console; nobody has listened to it.

## 7. Status

| Item | State |
|---|---|
| Profile, disc and BIOS identification, report skeleton | done (stage 1a) |
| Engine staged with its corrections, halting faults turned into behaviour or a clear refusal | done |
| Disc held by the game (the common disc pack, `disc_pack`), first exported game, formatted backup memory | done, US discs only |
| A European and a Japanese disc | none in hand |
| Native Z80 | done; one game exported with it (Snatcher, US) |
| Sound checked against MAME, speed measured | next |
| Quick states, six-button pad, reset keeping the disc's state, multiplayer, light guns, per-game profiles, the features the other machines have | after it |
| Linux | not built yet |

**The five measures, kept apart.** Native code: measured on the routes above only; a route that goes further meets code no run observed, which is interpreted and counted. CPU fidelity: equality with the same engine's interpreter, not
exactness; independent vectors to run. Hardware fidelity: MAME and ares compared on the points above. Gameplay: nobody has played a converted game. Physical
latency: not measured.
