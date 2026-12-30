# Mega-CD / Sega CD

**Supported** (`megacd`, in development from 2 December 2026, supported from 13 December 2026): your own disc and your own BIOS become one Windows or Linux
program. The owner played five converted discs and accepted the machine: that is an impression, not a measured validation of a whole game. This page says what
the machine converts, by which route, what was checked and what [« supported » means here](#8-what-supported-means-here). Licences:
[segacdrecomp.md](../licenses/segacdrecomp.md).

## 1. What is converted and what is not

Accepted: a Mega-CD disc as the player gives it, a CHD, a CUE sheet with its BIN files (also kept together in one ZIP), a bare raw `.bin`/`.img` or an ISO. It is recognised by the `SEGADISCSYSTEM` of its first
sector, never by its extension; a disc of another machine in the same container is left to it. The game's identity is the digest of its raw sectors, so a
CHD and the CUE/BIN set it was made from are the same game.

**Every zone** is in scope: US and Japan at 60 Hz, Europe at 50 Hz. The zone comes from the disc's security code (byte `0x20B`), not from the header's region
field, which says "J" on US discs (Snatcher, Super Strike Trilogy).

| Zone | Mark | Evidence | BIOS | Video |
|---|---|---|---|---|
| US | `7A` | the 64 US discs of the maintainer's library | US | NTSC |
| Europe | `64` | three European discs as CUE/BIN (Sonic CD, Final Fight CD, Batman Returns); the security block inside the European BIOS 1.00 | European | PAL |
| Japan | `A1` | one Japanese disc (Final Fight CD, CHD), and the emulators' documentation | Japanese | NTSC |

A disc whose mark is none of these is refused with the mark. The BIOS is the player's own 128 KiB file, checked by its SHA-1 against the table of
`megacd_bios.py` (the values of MAME 0.289), and it must be of the disc's own zone: a disc whose zone has no BIOS given is refused with that sentence. A BIOS of
another zone is never used in its place, and there is no region bypass: the BIOS itself refuses a console of another zone.

You choose it in **Options**, on the Mega-CD's page: a file, or a folder that holds several, from which the converter takes the one of the disc's zone (a ZIP is not opened). « Find firmware in a folder… »
finds them too. It is the machine's only option: the disc's zone decides NTSC or PAL.

Not in the first version: the RAM cartridge, a Mega Drive cartridge with a disc, CD+G, the mouse, 32X discs, changing discs during play.

**Known limits** (13 December 2026).

- A Japanese disc takes a Mega-CD 2 BIOS (2.00 or later) or a first-model one seen starting discs, the 1.00P, 1.11 or 1.00c (it starts the disc from its control panel: press A on CD-ROM); another first-model Japanese BIOS alone is refused with a sentence (§4).
- Corpse Killer plays with pads only: its gun is held back (§4, light guns).
- A route goes as far as it goes: a game played further meets code no run observed, which the game runs on its counted interpreter, on any of the three processors. On some discs that is most of the instructions until the disc is converted again with what play recorded (§4, F12).
- Nobody has listened to the sound against a console, no route reaches the end of a game, and the speed has not been measured on a quiet PC.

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
| the Z80's bus asked for while the Z80 is held in reset | not granted, since 1.15.7 (The Terminator waits for it; MAME 0.289 answers the same) |
| an instruction whose words go past `$FFFFFF` | left to the interpreter, counted, since 1.15.7; one of them made the native machine refuse to start |

`TAS` on memory loses its write on the console's 68000 and keeps it on the CD unit's, since 1.15.7 ([CPU_68000.md](CPU_68000.md) names the sources); the self-test
checks both processors, on RAM and on a register.

The 68000's program counter keeps its upper byte since 1.15.7 (`megacd_patches.py`, `COUNTER`), as in [CPU_68000.md](CPU_68000.md#semantics-and-timing): The Terminator
compares an address taken from it with a sign-extended one. The code is still found by its 24 bits, and the carry of a program that runs past `$FFFFFF` is not kept.

What still stops a game, with the reason and the program counters: an unreadable sector, a program that runs out of the memory, an instruction the interpreter
does not know, a memory wait nobody ends, an odd stack during such an exception. `tools/megacd_machine_selftest.py` checks these on authored programs, native
code included, with two positive controls.

## 4. A conversion

`megacd_conversion.convert`: the routes (no input; Start through the titles, then a deterministic walk) run on the machine that
interprets everything and records the distinct instructions of both 68000; these become native steps; the same routes must then give, at every frame, the same
digest of the three processors, the memories, the VDP, the picture and every sound event, first on a probe without a window, then on the delivered executable. The
Z80 is the piece the arcade boards share (`z80_boards`): its code lives in its 8 KiB of RAM, each step is guarded by the live bytes. The executable holds the program, the player's BIOS and the disc's sectors (the common pack: blocks of eight sectors, each compressed on its own, the data with zstd 1.5.7 and the CD audio in FLAC; of a raw Mode 1 sector, the 2,048 bytes of data alone when the other 304 follow from them, and the game makes them again: Sonic CD 601 to 340 MB, Final Fight CD 448 to 257 MB).
Each block is checked when it is decoded, and the last four are kept, outside the machine's state: a state gives the same bytes after a load. A damaged block is an unreadable sector, which
stops the game with that reason, or is silence in a CD audio track, which the game says once.

2 December 2026, the maintainer's discs, Windows, portable toolchain, four compiler jobs:

| What | Result |
|---|---|
| The gate's eight US discs through the project's own modules, 9,000 frames each, Start at the title | 8 of 8 without a stop; native = interpreted at every frame; 8,144 to 10,248 steps; no interpreted instruction of the two 68000 on these routes |
| Final Fight CD converted (quick level: one route of 7,200 frames) | a real executable; the route starts a game and fights in the first street; 18,089 steps; both 68000 100 % native **on that route**, the Z80 0 % (52 million interpreted) |
| Sonic CD converted the same way | executable built and equal to the reference on its route; no interpreted instruction of the two 68000 on it |
| Sonic CD, its executable in a hidden window (software renderer, no sound device) | 600 frames, the loop runs to its end |
| The three BIOS, without a disc | the European one at 50 Hz, the Japanese and the US one at 60 Hz, each to its player screen |

The same eight US discs **with the native Z80** (2 to 3 December 2026, probes only, 9,000 frames each, one press of Start at the title): no stop, the native machine equals the interpreted one at every frame,
and **no instruction is interpreted on any of the three processors on these routes** (400 million of the Z80, 5.3 to 122.8 per disc). With one press of Start they show title screens,
introductions and demonstrations, not play. The table above dates from before the native Z80. **Snatcher** was then converted (quick level, 7,200 frames): the route starts a new game and reaches
the Junker headquarters, the delivered executable equals the reference, and nothing is interpreted on the three processors **on that route**.

**Eternal Champions: Challenge from the Dark Side**, with its six-button pads (same day, quick level, 7,200 frames): the route reaches the choice of the fighters; nothing interpreted on the three
processors on it; the quick state written at frame 3,600 gives the reference's machine in a fresh process for the 3,600 frames left; the snapshot probe passes over 300 frames (1.5 MB), and
the sound after a loaded state is the same, sample by sample, as that of a run that never saved.

**The panel of real conversions** (3 December 2026, Windows, `spec/megacd-5` at e6d1a271). Eleven discs, eleven executables. On every route **nothing is interpreted on the three processors**, the native probe and the delivered file equal the
interpreted reference at every frame, a quick state written at frame 3,600 continues in a fresh process and thirteen damaged ones are refused. Extended level: 7,200 frames without input, 7,200 and 18,000 of Start and walk (32,400 in all); standard:
the first two. What the captures show of the route that plays (looked at; nobody has listened or played):

| Disc | Level | Where the route goes |
|---|---|---|
| Sonic CD (US) | extended | the first zone |
| Final Fight CD (US) | extended | the first street, then the warehouse |
| Batman Returns (US) | extended | the first road, until the time is up, then again |
| Sewer Shark (US) | extended | the tunnels, its video behind the cockpit |
| Snatcher (US) | extended | the Junker headquarters |
| AH-3 Thunderstrike (US) | extended | **no play**: its options, which answer |
| Lunar: Eternal Blue (US) | extended | **no play**: its save menu, which answers |
| Silpheed (US) | extended | **no play**: its title. With four slower presses of Start the interpreting machine starts the game and plays stage 1: the route is the limit |
| Sonic CD (Europe) | extended | the first zone |
| Final Fight CD (Europe) | standard | the first street |
| Final Fight CD (Japan) | standard, quick | first stage on the BIOS 1.00P through its control panel (15 December 2026, below); starts with a Mega-CD 2 JP BIOS (2.11) |

The two European ones were made before the YM2612's timers were corrected at 50 Hz (below), then **converted again with the correction** (6c29e63c, same day, same levels: Sonic CD 32,400 frames, Final Fight CD 14,400): nothing
interpreted on the three processors, every route equal to its reference, the quick states pass, and the captures show the same places. Their sound was not heard. **Reaching play, counted (7 December 2026):** 8 of the 11 discs of the panel reach play by themselves. AH-3 Thunderstrike (its pilot's notebook), Lunar: Eternal Blue (its save slots) and Silpheed (its title) stop at a menu or title on today's 7,200-frame walk too (`megacd_routes.walk`). What they would run beyond is not converted ahead: it stays counted interpreter fallback in play, as on every machine. **Reviewed routes (13 December 2026).** These three discs now have their way into play written down by disc identity (`megacd_routes.REVIEWED`), played after the others: AH-3 Thunderstrike flies and fires in its first mission, Silpheed plays stage 1 (both from the standard level), Lunar: Eternal Blue reaches the first dungeon (39,000 frames, from the extended level: at the standard one it took a conversion to 44 minutes). Converted with them on Windows, nothing is interpreted on the routes played and every route equals its reference. A game played further still meets code no run observed.

**Linux on the head of the branch** (7 December 2026, WSL Debian, the same archive as on Windows, Sonic CD (US) at the standard level): the same simulation identity, and 79 of the 80 counts, hashes and digests of the report equal to Windows' (instruction counts of the three processors, sound, pictures, snapshots); the one apart is the packed file. On that Linux the disc went into the export without FLAC (disc pack version 1, 615 MB against 351 MB): a packing difference to look at, not a difference of the run.

**Linux** (WSL, Debian, same day): the self-test passes, and the same disc converts with the same route to the same instruction counts of the three processors, the same sound
digest over 7,200 frames and the same 300 snapshot digests as on Windows. Headless only.

**The 68000 against independent vectors** (3 December 2026, `tools/megacd_m68000_vectors.py`): the interpreter both 68000 fall back to, from whose text the native steps are made, runs the
repository's 6,791 vectors (SingleStepTests selections of 85 instruction groups, the shifts, 864 exceptions, the variable multiplications and divisions, and 109 authored ones) with no difference in the
final state, the clocks of the instruction or the bytes written. Before the corrections 33 of the first 2,895 differed in the state (`LINK` and `UNLK` on A7, `NEGX` when the result is zero,
decimal instructions on bytes that are not digits) and 10 in the clocks (bit instructions); of the others, `CHK`'s flags and every multiplication and division, which cost a fixed
number of clocks, whatever the operands. The corrections are the rules and the functions the project's other 68000 machines already use (`m68000_state_rules`, `native/md_prefetch.inc`); the clocks
of the bit instructions and `CHK` are written for this engine. Not compared: the order of the bus transactions and the prefetch queue, which this engine does not model. The vectors were
made with a software model (MAME), not silicon.

**The track jump** (3 December 2026). Final Fight CD (Europe) showed a black introduction after its credits, with its music, where MAME shows the pictures: the BIOS 1.00 (European and Japanese) sends
a track jump before each seek, the engine moved the head turn by turn (1.1 s) and then counted the same distance again in the seek, and the game's script read a time of before the jump. The jump now
moves nothing, as in ares and Genesis Plus GX. Every frame of the native run had been equal to the interpreted one: that comparison cannot see a fault both share.

**The first model's Japanese BIOS: the VRAM fill** (15 December 2026). The cause of the limit below is found, and the 1.00P now starts
Japanese discs from its control panel. When the panel opens, the BIOS clears the whole VRAM with a 64 KiB fill and waits on the VDP's
busy flag, then writes its first mailbox word into word RAM (`$200400`, at `$3F5E`), after a wait on `$A12003` bit 0. On a console the
fill takes about a frame (204 bytes a line with the display off, in H40): meanwhile the CD unit finishes its graphics operation and
returns word RAM, the wait holds until the CD unit has switched word RAM to 1M mode, and the word lands in the main CPU's bank, clean.
The engine's VDP, like MAME's, ended the fill at once: the word was written while the CD unit still held word RAM in 2M mode and was
lost, the bank kept a word of the title picture (`8888`), its high bits never cleared, and the panel read a key held forever. Genesis
Plus GX, run as a black box (the libretro core, nothing of it read or copied), keeps the word clean whatever the frame of the press;
MAME shows the cursor when only the fill's duration is added (a Lua tap on the status port). The fill now takes its time in the engine
(`megacd_patches.FILL`: 17 bytes in a displayed line, 204 in the blanking or with the display off, in H40; 15 and 166 in H32, the
per-frame totals of the MegaDrive wiki's VDP page; the plain Mega Drive's own VDP already times its fills, `native/md_vdp_dma.inc`); its
bytes still land at once, and the 68000 is not halted, as on the console. The fill that ends at once stays the reference build
(`RR_MEGACD_INSTANT_FILL=1`); the five US discs of the panel gave the same picture and sound at every one of 3,600 frames with both. The
files seen starting discs are listed (`megacd_bios.PANEL_STARTS`): with the 1.00P, Final Fight CD (Japan) reaches its first stage through
the panel (press A on CD-ROM), AX-101 its cockpit, Battle Fantasy a fight and Aisle Lord its first room; the 1.11 and the 1.00c start
Final Fight CD (Japan) to its introduction. A Mega-CD 2 BIOS stays preferred when both are given (it starts the disc from its title); another first-model
file keeps the sentence below until it has been run.

**Japanese discs need a Mega-CD 2 BIOS: a stated limit** (7 December 2026; lifted for the 1.00P, 1.11 and 1.00c on 15 December, above). With the first Mega-CD's Japanese BIOS, the 1.00P (the
file RetroArch asks for) and the 1.11, the title comes, then Start opens the control panel. That is normal on this console, but here
the panel has no hand-shaped cursor and takes no button. The disc is not the cause: the CD unit takes it as a game (header,
zone and security block pass). The same happens on four Japanese discs (Final Fight CD, AX-101, Aisle Lord, Battle Fantasy):
the picture stops at frame 542 on each, in this engine and in MAME 0.289, with an empty or a formatted backup memory, and with
the pad or the mouse. With a Mega-CD 2-generation Japanese BIOS (the Aiwa CSD-G1M's 2.11), the discs start from the title:
Final Fight CD (Japan) reaches its own title, AX-101 its licence screen. So the converter takes a Japanese BIOS of 2.00 or later
for a Japanese disc. Given only a first-model one, it refuses the disc with « Japanese discs need a Mega-CD 2 BIOS (2.00 or
later). », said in the player's language. Why the first model's panel takes no input stays open. On 3 December, a word of
word RAM (`$200400`) put to zero by hand brought the cursor back, but no word is forced, and MAME fails with that word at zero.

**What your own game teaches the next conversion** (F12, on by default in play; 3 December 2026). The game keeps where an instruction was interpreted and writes it once, when it closes, in
`datas/fallbacks/megacd-<disc>.rrfb`: the address and the words of a 68000 instruction in RAM, four bytes at a Z80 address, and for the BIOS the address and the length only, no byte. The numbers are the Mega Drive's (5, 6, 7), in
this machine's own file. The next conversion of the disc makes those places native and checks its result as always; a row that is not one of ours is left out. Measured on Final Fight CD (USA): a game converted from a route
of 900 frames played a 4,200-frame session with 36.2 and 53.1 million interpreted instructions of the two 68000; converted again with the record of that session, the same session has none on the three processors and the
same machine at every frame. The record stays on your PC. A multiplayer match records nothing.

**Shared paths** (13 December 2026, `megacd_knowledge.py`). The Mega-CD shares its paths in the experimental tier of the base, like the Amiga and the
PlayStation, and one line withdraws it (`path_profiles.EXPERIMENTAL_SHARED`). A path is a number about the player's own images, never a byte of them: an
instruction's address, its length and where its bytes lie in the data track of the disc (user data from its first sector) or in the BIOS, in the section of its
68000 (`m68k` for the console's, `m68k-sub` for the CD unit's, each checked against its own windows). A record names the disc by its digest, which is
also the game's key, and the BIOS by its SHA-256; rows of two BIOS never mix. It is made only from the fresh reference runs of a conversion that passed every
check and from the instructions your game ran in play (F12) that this conversion made native, and written into your library (`compilation.json`); received
paths (the qualified base for its engine revision, an imported file, your library) are rebuilt from your own disc and BIOS and only tell the build where to
make native code, checked like the rest. The search is bounded: the first 256 MiB of the data track, at most 128 searches, 32 in a row that find nothing end it
(about 0.1 s each on a 256 MiB image, measured). The CD unit's BIOS (unpacked into its program RAM) and the Z80's places stay private, counted. A path is
qualified for the engine revision that validated it (`GENERATOR_REVISION`, pinned in `tests/megacd_generator_pins.json`).

**The clocks that turn over** (3 December 2026, after the 32X froze on a 32-bit count of master clocks, 80 s into a game). Read: every absolute time of this machine has 64 bits (the two 68000, the Z80, the drive, the CD controller,
the PCM, the CD audio, the sound output); the bus's 32-bit stamps begin again at each frame. Run: the self-test begins a machine's clocks just before they turn over, and 1,200 frames are those of a machine begun at zero;
Final Fight CD (USA), interpreted, gives the same 7,200 frames from zero and from 59,736 s, the master clock turning over at frames 1,032 and 5,826 and the CD unit's at 2,993. A master clock cut to 32 bits is seen (positive control).
From zero, the games of Sonic CD and Final Fight CD (USA) ran 26,000 frames each (434 s), without input and with a walk: pictures and sound go on past 80, 160, 240 and 344 s. Final Fight CD is silent on its title and its
profiles, the same at both rounds of its demonstration; that silence was not compared with MAME. Those runs go further than the conversions' routes: up to 98.8 million instructions were interpreted, and counted. The sound was measured as a whole, not heard.

**The YM2612's timers at 50 Hz** (same day, found by that reading): the engine rebuilt their time from the number of the frame with 262 lines, so it went back at each frame of 313 and the timers ran 16 % slow. An authored
program polls timer A: 2,782 overflows in 100 frames where 3,318 are due, and now 3,318. European games made before this correction have the fault.

A data word sent to the VDP under a read or undefined command changes no memory (13 December 2026, after ares and MAME 0.289; Knuckles' Chaotix showed the fault on the
32X, the same chip). The address still steps, as in ares; MAME 0.289 does not step it. Open: no test on a console or test ROM here settles that step.

The VDP's window and sprite tables use the address bits of each width, as on the Mega Drive side (registers 3 and 5; found with Rolling Thunder 2 on the Mega Drive,
3 December 2026). This engine's own shadow/highlight, newer than the Mega Drive's pin, gives the 256 cases of the authored grid
(`tools/megadrive_shadow_selftest.py`'s pattern), in its batched and its scalar rows: nothing to carry.

The line of the Z80's vertical interrupt now rises at every blanking and falls one line later, as ares does: the engine raised it only when the VDP's register
allowed the main 68000's, and kept it until taken. An authored program showed it (the self-test).

**The routes run side by side** (3 December 2026): the references, the native runs, the replays of the delivered file, then the quick states beside the backup memory, with the common `delivery_evidence.replay_routes` and
the conversion's share of the PC (`core_budget.workers`, 64 MB counted for a run; 35 MB measured for the interpreting probe, 22 MB for a delivered game). What the runs observed is read afterwards in the order of the routes. Sonic CD (US)
at the extended level, converted in the same folder one route after the other, then side by side: **the same executable byte for byte**, the same 25 files of the checks (traces, observations, reports of the runs), the same
generated code and the same conversion report but for its durations. The two conversions' files differ by 155 objects, logs and caches of the compiler. The longest route bounds the gain.

## 5. Saves

The CD unit keeps 8 KiB of backup memory, which a game refuses when it is not formatted. The machine **formats it itself** (`megacd_format.c`), and Sonic CD wrote its
own save in a memory formatted that way. One file per game, `datas/saves/<game>-<disc>.rrsram`, survives a rebuild of the game; an unusable file is set aside,
never deleted. Each conversion checks it in fresh processes: a valid file reaches the game, eleven damaged ones are set aside whole, and what the route wrote is there the next time.

**Quick states** (F8, F9, "Resume last session") hold the whole machine between two frames: both 68000, the Z80, the memories, the CD unit's devices and the place on the disc, the
VDP, the picture and the sound under construction, the backup memory included (`megacd_state.c`). A state belongs to one disc and one build: any other is refused and
nothing changes. Each conversion checks one: the delivered game writes a state at half of its first route, a fresh process loads it and must give the reference's machine at every
remaining frame; thirteen damaged copies and a missing file must be refused. The **multiplayer snapshot** is the same bytes in memory; `--snap-probe AT:N` takes one, runs N frames, loads it and compares the digest and the sound of
every frame.

**Multiplayer** (3 December 2026, automatic runs on one PC). The session is on, in the **delay tier** (« Standard synchronised »), two players, as on the PlayStation and the Nintendo 64. The choice is a figure: a frame of Sonic CD costs 7.8 to 8.2 ms and
of Final Fight CD 6.9 to 7.2 ms, headless, **indicative, loaded PC**. A correction runs up to four frames at that cost (the rollback tier lowers its own number of guesses), about 30 ms against 16.7 ms: late on this PC, more on a slower one. The delay tier is the prudent
start; a measure on a quiet PC, the silent frame and the snapshot apart, decides whether it stays. The snapshot itself is right: Final Fight CD played 1,500 frames with at most five predicted, 98 and 32 corrections and equal digests.

| What travels or is compared | How |
|---|---|
| Disc, zone, pads, gun | the disc's hash and the generated sources of the game (`simulation_sources`, which named a folder this machine does not have until now: an export had no identity to compare) |
| BIOS | the report's `bios` record (its SHA-256): a player with another BIOS is refused with the reason « firmware ». Nobody's BIOS or disc is ever sent |
| Backup memory | the host's, in memory for the match, written back to the host's file once when the match ends cleanly |
| The drive | its place, its seek and the CD audio's are in the snapshot, on the machine's own clock: no wall clock is read by the machine |
| Settings | none changes how the game runs: the zone, the pads and the gun are compiled in. There is no RAM cartridge |
| Light gun | the kit's rules: a one-gun game in turns. Snatcher played 2,700 frames with two aims and a change of turn |

| Two processes on one PC (30 ms, 10 ms of jitter, 2 % of packets lost) | Frames | What was asked in the match | Result |
|---|---|---|---|
| Final Fight CD (US), two pads, delay | 2,400 | the host's save, load and restart | 40 digests of 40 equal |
| Sonic CD (US), two pads, delay | 2,400 | the same | 40 of 40 |
| Snatcher (US), gun in turns, delay | 2,700 | save, load, the turn passed | 45 of 45 |
| Final Fight CD (US), rollback of five | 1,500 | | 25 of 25 |
| Snatcher (US), with the wider digest, gun in turns, delay of 2, no loss | 2,400 | the turn passed | 40 of 40 |
| the same, 30 ms, 10 ms, 2 % | 3,000 | save, load, restart, turn passed | 50 of 50 |
| the same, rollback of five | 2,400 | the turn passed | 40 of 40, 202 and 232 corrections, 3 frames at the deepest |
| **Exports made by the batch** (standard level, their identity in the report): Final Fight CD, delay of 2, no loss | 2,400 | | 40 of 40 |
| the same, 30 ms, 10 ms, 2 % | 3,000 | save, load, restart | 50 of 50 |
| the same, rollback of five | 2,400 | | 40 of 40, 104 and 146 corrections, 3 frames at the deepest |
| Sonic CD, the host's backup memory (written by a first match) handed to the guest, 30 ms, 10 ms, 2 % | 3,000 | save, load, restart | 50 of 50; the guest wrote no file, the host's was written back |
| Snatcher, gun in turns, delay of 2 | 2,400 | the turn passed | 40 of 40 |
| Mad Dog McCree II (US), gun in turns, 30 ms, 10 ms, 2 % | 3,000 | save, load, restart, turn passed | 50 of 50 |

The digest of a match holds more than the conversion's: the sample chip, the CD controller, the rotation chip, the drive's dates, the gate array and the gun as well, as named fields. The first four runs of this table
are of the digest before that widening, the others of the new one.

**The snapshot at many points** (`--snap-probe 300:20:60`): Snatcher, pads and an aim that leaves the picture and comes back, 41 snapshots from frame 300 to 3,500, each loaded and its 20 frames run again: the same digests and the same sound. **What a load leaves behind**, read in the whole writable memory of the interpreting probe (Final Fight CD, Sonic CD, Batman Returns
and Snatcher with its gun, six points, 40 to 90 frames later): the copy of `.data` and `.bss` taken with the state is compared after the load, and every place that is not back is named. Only these: the counters of instructions and
interrupts, the engine's journal of drive commands and of VDP events, its code lookup, the clocks' working copies that each step sets again, and the sprite line's colours, which a mask cleared at each line hides. No field of the machine.

**The snapshot with the compressed disc** (4 December 2026, disc pack 2: zstd blocks, FLAC for the CD's tracks, a cache of decoded blocks kept outside the machine's state). Sonic CD as delivered (extended level, 352.5 MB), its three routes of the conversion played headless with `--snap-probe 300:20:60` (attract and play, 7,200 frames each) and `300:20:150` (long-1, 18,000 frames): 279 snapshots, every one PASS, the same digests and the same sound after each load; no CD audio fault, no open bus, no address error. These routes go through the opening video and the title, where the CD's music plays, but the probe does not tell the CD's tracks from the other sound: that each snapshot fell on CD audio is not shown. Past 3,600 frames the play route left the converted path: 17 instructions interpreted, counted.

**Learned paths.** What a player's own game taught the next conversion (F12) changes the generated code, so two players whose games learned different things are refused (« learned paths »), as on the other machines without
`netplay_portable`; that stays false here: the mixed-build gate does not know this machine.

**Two PCs on a home network** (3 December 2026, the multiplayer step; the host on Wi-Fi). The same exports on both PCs (code f672af72, the converter's tree 49a8a826: this branch with « automatic » following
the profile), scripted pads, every seat on « 2 ports »:

| Two PCs | Frames | What was asked in the match | Result |
|---|---|---|---|
| Final Fight CD, two pads, « automatic » | 10,000 | save, load, restart | the delay tier by itself, delay 2; no desync, the last 65 digests equal |
| Final Fight CD, rollback asked | 3,000 | save, load, restart | no desync, 50 digests equal |
| Sonic CD, no save on either PC | 3,000 | save, load, restart | no desync, 50 equal; the host's backup memory written |
| Sonic CD, the host's save and none on the guest | 3,000 | save, load, restart | no desync, 50 equal; the same state at the start on both PCs, not that of a blank memory; the guest wrote no file |

One launch of the last run stopped at once (code 2) before a room opened, and was started again.

The pads were scripted and no one has played. **Not done: the Internet, Windows with Linux, the gun games on two PCs, Lethal Enforcers' two guns (no disc here).** When two machines' digests differ, the kit stops the match and says so, as on every machine.

**Keys.** Player 1: S, D and F are A, B and C, Enter is Start, the arrows move; player 2 has the numeric keypad (8, 9, 6; 7; 5, 2, 1, 3). With a six-button disc, E, R and T are X, Y and Z and the
right Shift is Mode (keypad 0, the dot, Enter and 4). On a pad, by place since 1.20.0: A left, B bottom, C right; X on L1, Y top, Z on R1; Back is Mode ([by place](CONTROLS.md#pad-buttons-by-place)). F2 moves them all ([CONTROLS.md](CONTROLS.md)).

**Pads.** A disc whose header names the six-button pad (`6` at `0x190`: ten of the 64 US disc images, Eternal Champions among them) gets six-button pads in both ports, as our Mega Drive games; every other
disc gets three-button ones. The header's `M` (mouse) is read and not used yet.
A six-button pad answers like an ordinary one past its fourth TH pulse, as on the Mega Drive. Open: its sequence restarts at each frame here, not after 1.5 ms of rest as in our Mega Drive games.

**Light guns** (3 December 2026, interpreting machine, headless, with a scripted aim). Which disc reads which gun is reviewed data keyed by the number in the header (`guns16.MEGACD`): the header's own
list never says which gun, and is not complete. Read on the 68 discs of the maintainer's library: `G` on Corpse Killer, Mad Dog McCree, Mad Dog II and Who Shot Johnny Rock?, **not on Snatcher**, which has a gun in its options;
Ground Zero Texas and Double Switch have none in their header nor in MAME's list. The device of each is that of MAME 0.289's list. A header that names a gun on a disc the list does not know is said, and the game has two pads.
The gun is the Mega Drive's own model (`native/gun16.c`, unchanged) on port 2: the console's port, the level 2 interrupt and the HV counter, with six edits of the engine's copy. It is off the pad's way: all of
these games also play with the pad (the gun is optional in the gun page of F2).

| Disc | Gun | What was seen |
|---|---|---|
| Mad Dog II (US) | Menacer | its menu says "Menacer" with the gun and "Control Pad / Mouse" without; its shots fall on the aim (the measure below). A real conversion (quick level, with a walk that aims and fires): nothing interpreted, equal to its reference, the quick state passes |
| Who Shot Johnny Rock? (US) | Menacer | in "1 Player Gun/Mouse" nine shots of nine are taken; they fall on the aim (below) |
| Snatcher (US) | Justifier | its options offer "JOYPAD & GUN" and "GUN ADJUST"; after its own calibration two shots fall at the calibrated offset, to the dot. The game starts on "JOYPAD ONLY" |
| Corpse Killer (US) | Menacer | **left out** (`guns16.MEGACD_HELD`): it finds the gun and reads it, then stops answering (frame 3,096 when the trigger skips a film, near frame 5,700 without a shot). The CD unit's 68000 waits for the word RAM the main one keeps, and the frame never ends. With two pads it ran 7,500 frames. Letting the clock go on while the Z80 stands still did not help |
| Mad Dog McCree (US) | Menacer | its menu says "1 Player Menacer"; its shots fall on the aim but for the last 48 dots on the right (below) |
| Lethal Enforcers I and II, Crime Patrol | Justifier (two), Menacer | listed, no disc here: their header numbers are MAME's box numbers, not read on a disc |

**The H counter** (same day). Mad Dog McCree stayed black after the Sega screen, with and without the gun: before it writes its colours it waits for a place in the line on the H counter, which the engine
gave as 0 or 128. The HV counter is now the beam's place at the time of the bus access (`native/md_timing.h`, the Mega Drive's own file). The horizontal blanking bit of the status still changes at each read, as the
engine has it. Colours that this game writes in mid-line come out a line at a time, so short coloured dashes show in its pictures.

Nobody has aimed with a mouse, and nothing was compared with a console. **The second Justifier was tried on no disc**: only Lethal Enforcers I and II read two, and neither is here.

**The sensor's numbers are measured here** (3 December 2026, same machine). Two runs of the same frames, one that fires and one that does not: what differs is the game's own hit mark (eight dots wide; in Johnny Rock, where a shot
changes the film, it is found by its shape). Aims on a grid, first with no offset and no scale; the place of the marks gives the numbers, which a second run checks at other places.

| Disc | H offset, lines, dots of 320 | What is left, in the checking run |
|---|---|---|
| Mad Dog McCree (256 dots) | 48, 0, 320 | x 0.5, y 0.5, read from 16 to 192; **8 to 10 dots too far right at 208 and 244** |
| Mad Dog II (320 dots) | 70, 20, 301 | x 0.5 up to 232, 2.5 from 256 to 312; y 0.5 |
| Who Shot Johnny Rock? (320 dots) | 57, 30, 320 | x 0.5 up to 216, 2.5 at 264 and 300; y 0.5 |
| Snatcher | none | it calibrates itself |
| Corpse Killer, Crime Patrol, Lethal Enforcers I and II | **none: not measured** | the first is held back, the others are not here. Without an offset a Menacer's shot may fall far from the aim (Mad Dog II: 150 dots) |

The numbers hold for our machine's own answer (the H counter's rule of `native/gun16.h`, a line at a time); nothing says that a console has the same. The error on the right is where the counter jumps.

**What had been read, for facts only**, and is no longer used for the numbers. Genesis Plus GX (noncommercial terms, not a free licence): `core/loadrom.c` (which title reads which gun and its offsets, the numbers this table had on
its first day) and `core/input_hw/lightgun.c`; `core/input_hw/input.c` was fetched and not opened. MAME's list `hash/megacd.xml` (CC0), of which MAME 0.289 has its own copy: the box numbers and the guns. **No code was copied**, no file of
either is in the repository or in a game, the fetched copies are deleted, and the offsets and the scale are now the measured ones. Not done: the mouse, the second Justifier on a disc, a converter's offer of "Justifier or Menacer" where MAME says both (the Menacer is plugged).

## 6. Sound

`megacd_sound.cpp` mixes four sources on the CD unit's clock into 44.1 kHz stereo, in integers: the YM2612 (ymfm, BSD-3-Clause, as the Genesis engine carries it), a PSG of
our own, the RF5C164 and the CD audio. The CD audio's fader is applied, de-emphasis is not.

**Each source against MAME 0.289** (2 December 2026; its device outputs tapped before its own mixing, ours before our gains, the same disc, BIOS and Start press):

| Source | Where | Level against MAME |
|---|---|---:|
| YM2612 | an authored voice; the console's start-up and what five games play in their first 75 s | 0.00 dB; -0.11 to -0.13 dB |
| PSG | an authored program: a tone at three levels, a high tone, four noises | -0.2 to +0.2 dB in each half-second, the same pitch |
| RF5C164 | the console's start-up, Sonic CD, Lunar Eternal Blue | -0.01 dB; -0.2 to -0.45 dB over the two games' voices |
| CD audio, fader open | Batman Returns, Final Fight CD | -0.01 and -0.02 dB |

Sonic CD turns the CD fader down (0x310 of 0x400, -2.3 dB, then a fade-out): MAME's fader register does nothing, ours does. Our CD audio starts 1.9 to 2.5 s later than
MAME's, whose drive has no seek time. These are levels over time, not a comparison sample by sample. No sample of the mix clips on these six runs (peak 16,763 of 32,767).

**The proportions between the sources** are a choice, because the references differ. The table gives each source's full scale when one FM channel at its loudest is 8,192.

| | PSG channel | RF5C164 | CD audio |
|---|---:|---:|---:|
| MAME 0.289 ("TODO: accurate volume balance" in its source) | 6,242 | 49,930 | 49,930 |
| Genesis Plus GX, its defaults | 4,200 | 32,768 | 32,768 |
| ares | 5,120 | 8,192 | 16,384 |
| Retro-Recomp | 4,094 | 32,768 | 32,768 |

The FM and the PSG leave as in our Mega Drive games (same gains, same first-order low-pass at about 2.84 kHz), and the CD unit's two sources come in beside them as Genesis Plus GX has them, the
middle value of the three. **No real console was measured and nobody has listened to it**: an ear, or a recording of a console, may still move them.

## 7. Status

| Item | State |
|---|---|
| Profile, disc and BIOS identification, report skeleton | done (stage 1a) |
| Engine staged with its corrections, halting faults turned into behaviour or a clear refusal | done |
| Disc held by the game (the common disc pack, `disc_pack`), first exported game, formatted backup memory | done, US and European discs |
| A European and a Japanese disc | three European discs converted; Japanese discs start with a Mega-CD 2 JP BIOS or the first model's 1.00P, 1.11 or 1.00c (above) |
| Native Z80 | done; one game exported with it (Snatcher, US) |
| Each sound source compared with MAME; proportions chosen | done; the owner heard the discs played (7 December 2026), no console was measured |
| Quick states, multiplayer snapshot and digest, six-button pad | done; matches run automatically, none played by people |
| Speed measured | next, on a quiet PC |
| Light guns | done on the discs listed in §4; nobody has aimed with a mouse |
| Reset keeping the disc's state, mouse, RAM cartridge, per-game profiles | after it |
| Linux | built and checked on one game under WSL Debian (below); nothing played there, no other distribution |

**The five measures, kept apart.** Native code: measured on the routes above only; a route that goes further meets code no run observed, which is interpreted and counted. CPU fidelity: equality with the same engine's interpreter, not
exactness; 6,791 independent 68000 vectors with no difference (§4). Hardware fidelity: MAME and ares compared on the points above. Gameplay: the owner played converted discs (7 December 2026), an impression only; no route reaches the end of a game. Physical
latency: not measured.

## 8. What "supported" means here

A Mega-CD disc that you own, with your own BIOS of its zone, becomes one Windows or Linux program that holds the disc. The conversion translates what its routes
reach of both 68000 and of the Z80, and compares every route with a fully interpreted run. It does not promise more than that. Known limits:

- **The BIOS is yours and is needed.** It must be of the disc's zone; it is never downloaded or supplied. **A Japanese disc needs a Mega-CD 2 BIOS** (2.00 or later) **or the first model's 1.00P, 1.11 or 1.00c**, which start it from their control panel (press A on CD-ROM).
- **Code the routes never reached** is interpreted and counted when you play it, on any of the three processors. F12 records it, and converting again translates
  it. On some discs that is most of the instructions until then.
- **Not converted:** the RAM cartridge, a Mega Drive cartridge played with a disc, CD+G, the mouse, 32X discs, changing discs during play. Corpse Killer plays
  with pads only.
- **Multiplayer** is in the delay tier, two players; its matches ran automatically, none was played by people.
- **Light guns:** on the discs listed in section 4; nobody has aimed with a mouse.
- The pictures, the sound and the drive are compared with MAME 0.289 and ares, emulators, not with a console. No route reaches the end of a game. Frame cost and
  physical latency are not measured.
- **Qualification**: the `megacd` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list). Partial there: the CPU vectors (G10), the hardware proof (G11) and the panel (G12).

## 9. Where the code is

| File | Role |
|---|---|
| `retrorecomp/systems/mega_cd.py` | the profile |
| `retrorecomp/megacd.py`, `megacd_disc.py`, `megacd_bios.py` | the input and its identity; the disc's header and zone; the table of BIOS |
| `retrorecomp/megacd_engine.py`, `megacd_patches.py` | the pinned engine and the corrections of its copy |
| `retrorecomp/megacd_build.py`, `megacd_conversion.py`, `megacd_routes.py`, `megacd_player.py` | the project of a game; the routes, the checks, the report; the reviewed routes; the player |
| `retrorecomp/megacd_knowledge.py` | the shared paths |
| `native/megacd_machine/`, `native/hostkit/adapters/rrhk_megacd.c` | the machine; the machine on the common player shell |
| `tests/test_megacd*.py`, `tools/megacd_machine_selftest.py`, `tools/megacd_m68000_vectors.py` | checks without a disc |

The pins are in [UPSTREAMS.md](UPSTREAMS.md#the-pins).
