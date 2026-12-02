# Mega-CD / Sega CD

**Experimental and in development** (`megacd`, from 2 December 2026): the profile identifies discs and BIOS files and writes report skeletons. **Nothing is
converted yet**, and no installation lists the machine. This page says what the machine will convert, by which route, what the engine gate showed and what is
not decided. Licences: [segacdrecomp.md](../licenses/segacdrecomp.md).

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

## 4. Saves

The CD unit keeps 8 KiB of backup memory, which a game refuses when it is not formatted. The machine **formats it itself** (to do): a blank file must never stop a
player. Quick states, the state keys and the multiplayer snapshot come with the player.

## 5. Status

| Item | State |
|---|---|
| Profile, disc and BIOS identification, report skeleton | done (stage 1a) |
| Engine staged with its corrections, halting faults turned into behaviour or a clear refusal | next |
| Disc held by the game (the common disc pack of the machines that join it, `disc_pack`), first exported game | after it |
| Native Z80, formatted backup memory, sound checked against MAME | after it |
| Player shell, states, pads, multiplayer, the features the other machines have | after it |

**The five measures, kept apart.** Native code: measured on one game of the gate only. CPU fidelity: equality with the same engine's interpreter, not
exactness; independent vectors to run. Hardware fidelity: MAME and ares compared on the points above. Gameplay: nobody has played a converted game. Physical
latency: not measured.
