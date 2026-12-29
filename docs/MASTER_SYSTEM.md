# Master System

Status: **supported** (Windows and Linux x64 games from your own `.sms` cartridges). One Z80, one scanline VDP model, the
engine and most of the code are shared with the [Game Gear](GAME_GEAR.md). Passing the project's own checks does not
establish hardware fidelity, complete gameplay or physical latency.

## Contents

1. [At a glance](#at-a-glance)
2. [Structure of the machine](#structure-of-the-machine)
3. [Engine and upstream](#engine-and-upstream)
4. [In the project](#in-the-project)
5. [Controls and options](#controls-and-options)
6. [States and saves](#states-and-saves)
7. [Qualification](#qualification)
8. [Known limits](#known-limits)
9. [History](#history)

## At a glance

| | |
|---|---|
| Profile | `sms` (`retrorecomp/systems/master_system.py`), the stable id of the oldest profile |
| Input | `.sms`, a ZIP holding exactly one cartridge, and `.bin` / `.rom` dumps whose header says Master System. 8 KiB to 4 MiB, a multiple of 8 KiB; a 512-byte copier header is removed. The original file is read, never modified |
| Console recognition | The `TMR SEGA` header (at `$7FF0`, `$3FF0` or `$1FF0`) tells the two Sega consoles apart by its region nibble (3 or 4 Master System, 5 to 7 Game Gear) and beats a misleading extension, also inside ZIPs. A headerless file keeps its extension |
| Written to | `Export/Games/Master System`, one executable per game with the ROM embedded; reports under `datas/reports` |
| Firmware | None. No BIOS is read or needed |
| Video timing | `ntsc` (262 lines, about 3.580 MHz) or `pal` (313 lines, about 3.547 MHz), chosen per ROM (see below) |
| Players | Two pads; a Light Phaser on port 1 for the games of an explicit catalogue |
| Library | The compilation library of the Master System sits directly in `datas/library` (the other machines have a subfolder) |
| Linux | The same sources build a Linux x86-64 game ([LINUX.md](LINUX.md)); `tools/linux_sms_selftest.py` is the bounded native check |

**Video standard.** The cartridge header region says Japan or export, not 50 or 60 Hz, so it is never used for timing. A
filename labelled Europe alone proposes PAL; anything else proposes NTSC. Each ROM can be set to Auto, PAL or NTSC in the
converter list, on the command line (`--video-standard`) or in a profile (`[video] standard`). The choice is stored by ROM
SHA-256 and survives a new engine revision. See [SYSTEM_PROFILES.md](SYSTEM_PROFILES.md) and [VIDEO.md](VIDEO.md).

**Scan levels.** Standard runs the "demo" and "play" scripted routes; Extended adds one reproducible pseudo-random route of
18,000 frames, Thorough two (same rule as the other machines, `retrorecomp/scan_levels.py`). Routes press host pad input only
and are compared with the reference CPU before anything is learned.

**Start state.** A game starts with the stack pointer at `$DFF0`, where the console's boot ROM leaves it, and AF at `$FFFF`. Until 1.12.1 the stack started at `$FFFF`: a game that calls a
routine before it sets its own stack wrote over the mapper's registers.

**Build.** With the portable compiler, the five runtime files every Master System and Game Gear game shares are built with a profile recorded once (`native/sms_runtime.profdata`,
[UPGRADES.md](UPGRADES.md#master-system-and-game-gear-the-runtime-is-built-with-a-profile-1150)); the game's own code is not. Same results, less processor time.

## Structure of the machine

| Part | Handled by | How Retro-Recomp handles it |
|---|---|---|
| **Z80**, about 3.58 MHz NTSC / 3.55 MHz PAL (main and only CPU) | [CPU_Z80.md](CPU_Z80.md) | **Native code**: every ROM position of every bank is translated to C at conversion (banked engine). **Reference machine**: a separate Z80 interpreter (`superzazu/z80`, MIT, corrected locally) that runs the same game in lockstep during conversion and is compared register by register. **Counted interpreter**: that same interpreter executes the instructions native code cannot know (unseen RAM code), counted in cycles |
| **ROM and mapper** | Sega mapper, three 16 KiB bank slots (`g_bank[0..2]`, banks seen are tracked) | Bank numbers are part of every translated entry; calls and jumps check the bank in place. The Codemasters mapper (after 1.10.0) is chosen by the cartridge's header, tried on one game only; cartridge RAM saves are **not modelled** |
| **RAM** 8 KiB | runtime | Code run from RAM is matched by a table of exact byte encodings, re-read at each visit (byte guards); an unseen variant goes to the counted fallback, its four bytes are observed and the next conversion generates a native body for it |
| **VDP** (Mode 4, 192 lines) | `native/video_mode4.inc`, original code | Scanline renderer: palette, scroll and display controls are taken at each line; eight sprites per line with zoom, wrap, priority, collision and overflow flags; left-column blanking; H-INT and V-INT (V-INT from line 193) at their counters. Pixel-clock effects are not modelled. Both CPU paths share this model |
| **PSG** (SN76489, stereo ports are Game Gear only) | `native/psg_runs.inc`, `psg_state.inc` | Synthesised from guest CPU cycles; the host output (`native/audio_output.inc`) is a separate stage with a 256-tap sinc converter to the device rate |
| **FM sound unit** (Japanese consoles) | none | Not emulated, not validated |
| **Pause button / NMI** | host | The pause of the player (keyboard or pad) suspends execution and audio in the host. A real Pause/NMI interrupt is not implemented |
| **Pads** | adapter | Two controllers, two buttons each; the Master System has no Start button on its pad |
| **Light Phaser** | `native/lightphaser.c`, [LIGHT_PHASER.md](LIGHT_PHASER.md) | Virtual gun on port 1 driven by the mouse; sensor timing taken on the cycle; chosen from a cartridge catalogue, never by scanning the Z80 code |

### The two engines

Both engines read the same ROM and share the VDP, PSG, memory and input runtime. They differ in how Z80 code becomes C.

- **Banked (default, `banked-aot-v3`).** The converter walks every instruction position of every ROM bank, including bytes
  that are used as data, and writes a C body for each, specialised for its bytes, constants and offsets (identical encodings
  share one body). The game picks the precompiled body for the current PC and the three mapped banks; there is no decoder and
  no JIT at run time. The Z80 PC and stack stay explicit, so CALL, RET, computed jumps and a bank change in the middle of a
  routine never use the C stack as a stand-in for the console stack. Redundant DD/FD prefixes, EI delay, HALT and interrupt
  acceptance follow the reference CPU. Details and checks are in the local maintainer notes `NATIVE_COVERAGE.md` (in French).
- **Functions (optional).** The pinned upstream generator finds functions by a static walk and emits one C function per
  routine, with direct calls between them, plus our patches (below). It is the older, smaller output. It has no quick states
  and ignores the hints other players imported (its function entries are matched by address, so a hint from the wrong bank
  could replace real code outside the tested routes). Since 1.6.4 it must also pass the same reference gate as the banked
  engine: a divergence fails the conversion and the previous export stays.

Since 1.15.2 the two engines are the two **cores** of the Master System and of the Game Gear (`retrorecomp/machine_cores.py`):
the **Core** choice on each machine's options page is « Automatic » (recommended: a new game gets RR-Banked, a game already made keeps its core), « RR-Banked » (the primary core) or
« Functions (smsggrecomp, mstan) » (experimental, kept as the reference), and
`--sms-core` / `--gg-core` on the command line. The checkbox **Extended native coverage - Sega profiles** is gone; where no
core was chosen yet, its saved value decides until the page is saved once (and `--backend`; `--backend banked` is the default). A game converted with « Functions » has stamps of its own
(`sms/functions`, `gg/functions`) and its own library folder (`core-functions` below the machine's), apart from RR-Banked's. From an empty learning state the functions engine passes its reference check on the 15 games of the 1.6.4 batch (1.6.6; 9 in
1.6.4, 12 in 1.6.5). That is the project's own reference on the routes run, not a claim for any other game; a game that fails keeps converting
with the banked engine. The last pass of each of the 15 games is at 5 % interpreter (cycles) or less.

## Engine and upstream

Pinned repositories, recorded in [UPSTREAMS.md](UPSTREAMS.md) and `retrorecomp/upstreams.py`:

| Repository | Pin | Role here | Licence |
|---|---|---|---|
| [mstan/smsggrecomp](https://github.com/mstan/smsggrecomp) | `224d5bb` (`core.ENGINE_REV`) | Z80 recompiler and runner (the "functions" generator, the glue, the VDP, PSG and reference CPU we rebuild from) | No licence declared; noncommercial permission reported by the project owner |
| [mstan/z80-recomp-core](https://github.com/mstan/z80-recomp-core) | `0e6606a` (submodule) | Shared Z80 headers and sources, also used by the Mega Drive | PolyForm Noncommercial 1.0.0 |
| [SingleStepTests/z80](https://github.com/SingleStepTests/z80) | `ebe1875` | Independent Z80 vectors, development tests only, fetched on demand | MIT |

Review of 29 October 2026: smsggrecomp is one commit ahead of the pin (its change, direct calls to paged addresses, is
already our own patch since 1.6.3) and the shared core is identical to `main`; both pins were kept. The pinned checkout is
never edited: our changes are applied to the staged copy.

Our patches on that copy (all CPU-fidelity changes; the pin does not move):

| Patch | Release | Where | Affects |
|---|---|---|---|
| No direct C call to an address at or above `$0400`: the call goes through the dispatch that checks the mapped bank | 1.6.3 | `core.patched_generator_source` | functions engine only |
| HALT: the interrupt that ends it pushes the address after the HALT, and a handler that drops the halted frame ends the function | 1.6.4 | `core.patched_generator_source` | functions engine only |
| Interrupt acceptance: /INT sampled at one instruction boundary and accepted at the next; a VDP port access that changes /INT brings the next sync to the next instruction; a `RET` that unwinds every generated frame continues at the popped address | 1.6.4 | `core.prepare_functions_irq` on the pinned `runner/glue.c` | functions engine only |
| Repeating block instructions that go on: X and Y from the high byte of the instruction address, H and P from B for the input and output groups (the flags an interrupt between two iterations pushes) | 1.6.5 | `core.patched_generator_source` | functions engine only |
| `RET` that pops an address the function pushed itself, and tail jumps whose callee returns below the function's own return slot: continue at the popped address as a nested call (entry SP kept per function, bounded nesting) | 1.6.5 | `core.patched_generator_source` | functions engine only |
| Jumps that cross a 16 KiB slot inside one generated function go through the bank-checking dispatch instead of a `goto` (the bank of the other slot may have changed since the static walk) | 1.6.5 | `core.patched_generator_source` | functions engine only |
| WZ kept in the generated code (`BIT n,(HL)` takes X and Y from it, as the Z80 and the banked engine do) | 1.6.6 | `core.patched_generator_source` | functions engine only |
| Word bus reads: low byte, then high byte, in two statements (`sms_read16` of the staged header) | 1.6.6 | `cpu.prepare_cpu_headers` | both engines |
| Learning: the targets of the CALL, RST and JP (HL)/(IX)/(IY) run by the counted interpreter are recorded in the same pass (ROM, once per address and slot bank, 4096 per run at most) | 1.6.6 | `core.prepare_functions_irq` | functions engine only |
| A repeating block instruction syncs the VDP and the interrupt line before its first iteration like any other instruction (`sms_tick(0)`) | 1.6.6 | `core.patched_generator_source` | functions engine only |
| Local copies of the reference CPU and the shared headers: WZ and Q latches, SCF/CCF X/Y flags, `BIT (HL)` without write-back, IM/RETI aliases, OTDR timing, IM0 IRQ, H-counter reads at CPU time | 0.10.0 and later | `retrorecomp/cpu.py` (`prepare_cpu_headers`, `prepare_reference`) | both engines |
| Mode-4 scanline renderer in place of the end-of-frame snapshot | 0.10.9 | `native/video_mode4.inc` (via `prepare_runtime`) | both engines, new conversions |

The banked engine generates the same sources before and after the 1.6.3 and 1.6.4 functions patches (checked on Bank
Panic). Release effects on existing exports are in [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#master-system-and-game-gear-the-functions-engine-164-lot-f).
How the Z80 is recompiled, the path shape and the CPU tests are described in [CPU_Z80.md](CPU_Z80.md); this page does
not repeat them.

## In the project

| Area | Files |
|---|---|
| Profile | `retrorecomp/systems/master_system.py` (identity, header detection `sega_profile`, PAL/NTSC default, `convert_checked`), shared with `systems/game_gear.py` |
| Converter | `retrorecomp/core.py`: `read_rom`, `convert`, `prepare_runtime`, `patched_generator_source`, `prepare_reference_irq`, `prepare_functions_irq`, `probe`, `default_config`, `ENGINE_REV`. The SDL pin, toolchain and dependency helpers in the same file belong to every machine. `retrorecomp/cpu.py` (CPU corrections), `retrorecomp/validation.py`, `profiles/example.sms.toml` (an example profile), `assets/profiles/` (a known-game profile) |
| Paths | `PathSpec` of the profile: section `z80/sms`, shapes `sega5` (a ROM entry: PC, three bank numbers and a checksum; up to 65,536) and `window4` (four-byte RAM patterns; up to 4,096 per ROM), through `retrorecomp/path_profiles.py` |
| Native, engine side | `native/banked_runtime.inc`, `banked_emitter.inc`, `banked_dispatch.c`, `banked_vectors.c`, `banked_cpu_checks.c`, `gamestate.inc`/`.h`, `video_mode4.inc`, `video_frame.h`, `psg_runs.inc`, `psg_state.inc`, `lightphaser.c`/`.h`, `sms_sprite_probe.c`, `audio_output.inc` |
| Host kit adapter | `native/hostkit/adapters/rrhk_sms.c`, one adapter for both Sega consoles (`RETRO_GAME_GEAR` builds the Game Gear). It keeps: the action table, the French legacy preference keys, the guest-driven pad refresh, the Light Phaser mapping, the sprite-flicker option (F5), the Pause menu text, the picture crop and placement rule, and the quick-state requests ([HOST_KIT.md](HOST_KIT.md#phase-4-the-master-system-and-the-game-gear-163)) |
| Self-tests (no commercial ROM) | `tools/banked_selftest.py` (authored ROMs: paging, cross-bank instructions, returns), `banked_cpu_selftest.py` (native bodies against the reference on ROM positions), `banked_vector_selftest.py` (independent Z80 vectors through the production emitter), `fetch_z80_vectors.py`, `gamestate_selftest.py`, `lightphaser_selftest.py`, `frame_stop_selftest.py`, `video_selftest.py`, `native/video_checks.c`, `native/frame_stop_checks.c`, `linux_sms_selftest.py` |
| Tools with a game | `tools/banked_verify.py` (strict native/reference audit of existing exports to 18,000 frames), `sms_sprite_selftest.py` |
| Unit tests | `tests/test_game_gear.py` (both consoles' ROM reading, ZIP and header cases, icons, the generator patches), `tests/test_sega_functions_gate.py` (the reference gate of the functions engine) |

## Controls and options

Defaults (full tables and the shared shortcuts are in [CONTROLS.md](CONTROLS.md)):

| Player | Directions | Buttons | Menu |
|---|---|---|---|
| 1, keyboard | Arrows | S / D | Enter (the console's Pause button is on the console, not on the pad) |
| 2, keyboard | Keypad 5 / 2 / 1 / 3 | Keypad 8 / 9 | Keypad 7 |
| Each gamepad | D-pad / left stick | A / B | Start / Menu |

Since 1.7.6 player 1's buttons sit on keys at the same place on QWERTY, AZERTY and QWERTZ; a saved key still on the former default (W X) moves to the new one by itself, and a key you chose in F2 is kept.

- **F2** pages: player 1 keyboard and gamepad, player 2 keyboard and gamepad, then the options; a **Light Phaser** page sits
  after the control pages. Each gamepad page ends with a *Gamepad* row (Automatic, a connected controller, or None). Shift+F1
  or the held restart combination restarts; the second player has no gun of its own. Pause is on the pad's Start: a tap pauses at
  once, but a Start that belongs to Start+Select (held to restart, half a second since 1.15) never opens the Pause menu.
- **F5, sprite flicker reduction** (Master System and, since 1.6.5, Game Gear). Off by default, which keeps the console's eight sprites per line. When
  on, sprites beyond the eighth are drawn and confirmed rapid sprite-list reversals are stabilised (at least 75 % of sprite
  identities matching, 95 % of pairwise priorities agreeing, two reversals within four frames). Collision and overflow flags
  still use the original eight. It changes presentation only, no ROM patch, no frame blending, and can change which character is
  in front; it cannot restore sprites a game leaves out. Saved in `[MasterSystem.Video] reduce_sprite_flicker`. Details and
  the Double Dragon observation: [VIDEO.md](VIDEO.md).
- **Light Phaser.** Mouse aims, left click shoots, right click shoots off-screen; the cursor is hidden over the picture. The
  reticle (cross or dot, size 1 to 5, red, white or green) is an F2 page and an overlay only: it never changes shot
  coordinates or the framebuffer. A red target tag is added to the icon of games that support the gun. See
  [LIGHT_PHASER.md](LIGHT_PHASER.md).
- **Display.** Whole-pixel scaling, centred; F3 cycles sharp pixels, Scale2x, xBR smooth, light and strong scanlines, then the CRT styles ([VIDEO.md](VIDEO.md#crt-and-lcd-looks)); F4 the display mode.
  When a game blanks the left 8 columns the view crops them but keeps the scale of the full picture so the image does not
  jump (`game_rect` in the adapter). The picture is 256 × 192.
- **Audio.** Stereo ring with 256-tap sinc conversion to the device rate; volume, mute and device choice are the host kit's.
  See [AUDIO.md](AUDIO.md).
- **Preferences.** `datas/Retro-Recomp.ini` under `[MasterSystem.*]`; the French sections of releases before 1.6.3 and
  `SMSRecomp.ini` are still read where the new key is absent and never deleted.

## States and saves

- **Quick state**: F8 saves one slot, F9 loads it; the request waits for a safe banked-instruction boundary. The file holds
  the ROM SHA-256, the state schema and the hardware model (machine id 1 NTSC, 2 PAL, 3 Game Gear) and resumes from the saved
  guest PC and stack. Only the banked engine supports states. Presentation preferences and sprite-flicker history are not part
  of the state. See [GAME_STATES.md](GAME_STATES.md).
- **Saves menu** (1.15.7): F2 › **Saves** adds ten slots with their pictures, Undo and Redo, as on the other machines; the states are
  packed, and an F8 file saved before still loads. Banked engine only.
- **Across releases**: the Master System has no state key of the kind the 16-bit consoles have. A state of an export of 1.6.2
  loads in an export of 1.6.3 and the reverse, and the 1.6.4 changes add no field to a state. Not run across every release.
- **Cartridge saves** (after 1.10.0): the Sega mapper's cartridge RAM is kept in `datas/saves/<game>-<cartridge>.rrsram`, written
  when the game changed it and has left it alone for two seconds, and when the game closes. A run without a window never reads or
  writes it. A file that cannot be used is renamed `.unusable-N`, never overwritten.

## Qualification

Status from [QUALIFICATION.md](QUALIFICATION.md) (matrix of 27 October 2026, the 1.6.9 evidence of 5 November; `Y` met, `P` partial, `?` unknown, `-` not applicable):

| G1 | G2 | G3 | G4 | G5 | G6 | G7 | G8 | G9 | G10 | G11 | G12 | G13 | G14 | G15 | G16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Y | Y | Y | Y | Y | Y | - | Y | Y | Y | P | Y | Y | Y | Y | Y |

G11 stays partial (authored chip fixtures only, no external comparison). G14 is met on the owner's own play test of 5 November 2026 (recorded by the lead in
[QUALIFICATION.md](QUALIFICATION.md#owner-acceptance), not by this page). The evidence of every gate is in the table *The sixteen gates, with their evidence (1.6.9)* below.

The five measures, kept apart:

| Measure | Evidence |
|---|---|
| Native code | Both final scenarios at zero fallback on the tested routes for the 258 qualified cartridges; the fallback is always counted per CPU and shown in the window title and the report |
| CPU fidelity | 51,328 independent Z80 vector cases (1,604 families, MIT corpus generated by JSMoo, not console captures) pass for the native bodies and the corrected reference CPU; 524,192 positions of Bubble Bobble's banks compared with all registers; the conversion compares CPU, RAM, VDP traces, per-frame pixel hashes and the final picture with the reference, and refuses the export on a difference |
| Hardware fidelity | Not independently verified: the VDP, PSG and memory model is shared by the native and the reference path, authored chip fixtures check the numeric rules |
| Gameplay validation | Scripted routes (demo, play, optional pseudo-random) only; no full playthrough, no physical two-player session |
| Physical latency | Not measured; no result claims zero latency |

Campaigns: the 9 October 2026 campaign qualified 256 distinct cartridges plus two gun editions (258), with up to six passes
and 7,200 frames per route, strict execution and eight conversions at a time. Five early games (Alex Kidd in Miracle World,
Bomber Raid, Bubble Bobble, Buggy Run, Galaxy Force) passed ten 18,000-frame routes at zero fallback in 0.10.0. The shared
knowledge holds 258 exact Master System identities and 101 verified ROM entry hints (about 12 KiB compressed; the 2,970 RAM
variants without a verified ROM source stay local, because embedding their bytes would break the ROM-free format).

Reference games and risk cases (`tools/campaign-risk-cases.json`): Alex Kidd in Miracle World (regression baseline),
Operation Wolf (Light Phaser), Phantasy Star (cartridge save), Galaxy Force (regression baseline). The 1.6.4 release candidate
uses Bank Panic (Europe). Factory Panic and OutRun belong to the compilation library.

### The panel of twelve games (1.6.9, gates G2, G5, G6, G8, G9)

Twelve cartridges chosen for a reason each, six per console, read in place from the player's folder and converted at the extended level
(demo, play and one pseudo-random route of 18,000 frames) with the banked engine, two conversions at a time, from an empty private library,
on the tree of the branch `spec/smsgg-169` (`tools/sega_campaign.py`). The delivered executable is then replayed on the three routes, with the
per-frame trace and captures spread over the play and the pseudo-random routes, put on one sheet a game that a person looks at. The sheets
were looked at by the specialist agent, not by the owner. "Pictures" is the number of distinct pictures of the route, "last" the frame of the
last picture change.

| Game | Why it was chosen | Mapper (report) | What the sheet shows | Long route: pictures, last change |
|---|---|---|---|---|
| Alex Kidd in Miracle World (SMS) | regression baseline of every release | sega | the first level; the player reaches a first screen and stays there | 297, frame 3,187 |
| Operation Wolf (SMS, PAL) | Light Phaser catalogue; a Europe label, so PAL timing | sega | mission map, briefings and title; the gun is not driven by the pad routes | 1,397, frame 17,980 |
| Phantasy Star (SMS) | battery cartridge RAM (not modelled); menu-driven | sega | story screens, then the first-person view with its command menu | 514, frame 17,993 |
| Micro Machines (SMS, PAL) | Codemasters header | **codemasters** (not modelled) | a plain purple screen on every route: the game does not start | 3, frame 7 |
| Sonic The Hedgehog (SMS) | line interrupts, palette changes mid-frame, fast scrolling | sega | Green Hill; Sonic stands where the routes leave him while the timer runs | 2,605, frame 18,000 |
| Space Harrier (SMS) | many sprites per line | sega | title, stage 1 played, game over and the ranking | 3,589, frame 17,998 |
| Sonic The Hedgehog (GG) | Game Gear baseline | sega | title, Green Hill, the title again | 131, frame 18,000 |
| Factory Panic (GG) | compilation-library reference | sega | title, play, the pause status screen | 851, frame 17,996 |
| Streets of Rage (GG) | beat-em-up, scrolling and many sprites on a small window | sega | story text, name entry, title, then the fight with enemies | 6,955, frame 18,000 |
| Gunstar Heroes (GG) | dense sprites, Japanese-region cartridge | sega | cut scenes and title on the play route; the game's own "ERROR TR MULT 0003" screen on the pseudo-random route (unexplained, below) | 1,451, frame 3,394 |
| Shining Force II (GG) | battery cartridge RAM (not modelled) | sega | a plain purple screen on every route: the game does not start | 3, frame 118 |
| Sonic Spinball (GG) | the game that exposed a general defect of the functions engine | sega | title, then the pinball tables | 1,901, frame 17,998 |

What the panel says. All twelve convert, with no interpreter cycle on any of the three final routes (36 routes), a compressed copy that matches
the fresh reference on every route (`packed_reference_match`), a fresh-process quick state that resumes (below), and a report with the mapper,
the video chip and the sound chip as devices. Ten reach a screen of the game beyond its first seconds; **two never start**: Micro Machines, whose
Codemasters registers the runtime does not model (the switch of the pinned runner stays off), and Shining Force II, which needs the cartridge RAM
the runtime does not model either. Both are converted and compared with the reference like any other (the reference runs the same runtime), so the
comparison cannot show that a game does not play; the conversion now says so in `route_warnings` of the report when the picture of a route stops
changing in the first tenth of its frames. The pseudo-random routes press pad buttons only: they do not drive the Light Phaser, and several games
stop making progress after a few screens (Alex Kidd, Sonic on the Master System). They show liveness and a first depth, not full games. On
Gunstar Heroes the pseudo-random route ends on the game's own error screen after frame 3,394, the same in the native run and in the interpreted
reference (so not a translation difference); its cause was not investigated (a mapper or a chip behaviour the runtime does not model is one
possibility, an input the random route should not have given another).

### The sixteen gates, with their evidence (1.6.9)

The letters are in [QUALIFICATION.md](QUALIFICATION.md); this table says where each piece of evidence is and what it leaves out. The Game Gear
shares the engine, the runtime and the adapter, so the evidence below is for both consoles; the panel above has six cartridges of each, and
[GAME_GEAR.md](GAME_GEAR.md#the-sixteen-gates-with-their-evidence-169) gives the Game Gear's own lines.

| Gate | Evidence | What it leaves out |
|---|---|---|
| G1 Status | `supported` in the profile, in this page, in [GAME_GEAR.md](GAME_GEAR.md), in the README table and in [COMPATIBILITY.md](COMPATIBILITY.md); the perimeter (what `supported` does not cover) is the same list in this page, in the Game Gear's and in COMPATIBILITY.md: cartridge RAM, the FM unit and the Pause/NMI are not modelled (the Codemasters registers are modelled after 1.10.0); `tools/status_lint.py` shows no contradiction for the two consoles | the lint reads statuses, not every sentence |
| G2 Report | Schema 2: the Z80 as the main CPU (per route: interpreter cycles and share, dispatch misses, and for the banked engine the native instruction count and the halted steps), the mapper, the video chip and the sound chip as three devices that run no program (`mode: c_model` or `not_modelled`, `hardware_fidelity_validated: false`, no counter: not zero), the mapper of a Codemasters header named, `route_warnings`; read back on the reports of the twelve banked and the eight functions conversions of the panel (`retrorecomp/sega_evidence.py`, `tests/test_sega_evidence.py`, `tests/test_report_schema.py`) | the interpreter is counted in Z80 cycles, never in instructions; the functions engine counts no native instructions; there is no audio CPU to count |
| G3 Native code | no interpreter cycle on any of the 36 final routes of the panel (banked); the fallback is counted per route in the report | tested routes only; the functions engine interprets part of the pseudo-random route of Factory Panic (7.1 percent of its cycles) |
| G4 CPU fidelity | the conversion compares the native run with the interpreter (CPU, RAM, picture, sound, per-frame traces) on every route and refuses a difference; 720 interrupt-acceptance states and 51,328 independent vectors (1.6.7) | agreement of two executions of one machine model; the vectors are not console captures |
| G5 Delivered file | the compressed copy is replayed on every route and matches the fresh reference: 12 of 12 games on the banked engine (`packed_reference_match`); the "functions" engine replays it against the final pass of its own build (`packed_replay`): 8 of 8 exported games | the functions engine has no per-route reference of its own; four panel games are not exported by it (below) |
| G6 States | `tools/sega_states_selftest.py` on the harness build of each of the twelve games: F8 writes one state, a fresh process loads it with F9 and presents the same pictures as the first process after its save, three damaged states (one byte, truncated, another cartridge) are refused and left as they were, F9 with nothing saved creates nothing: 12 of 12 | judged on the presented pictures: on the two games whose picture never moves the comparison cannot show a restore; the "functions" engine has no quick states and is not claimed |
| G7 Saves | after 1.10.0: the save file written and left alone by a headless run, a damaged one set aside (Shining Force II, 28 November 2026, hidden window, Windows) | a save made by playing, then read back by a person, was not done |
| G8 Liveness | `final_checks[].liveness` on every route; a conversion is refused when its play route never changes the picture, and a route whose picture stops early is named in `route_warnings`; the panel above | counts of changes, not proof of good play; two of twelve games never start |
| G9 Route depth | the pseudo-random route of the extended level replayed on the delivered file, with captures that a person looks at: ten of twelve games reach a screen of the game | no authored route; not full games; the pictures were looked at by the specialist agent, not by the owner |
| G10 Independent CPU | 51,328 SingleStepTests/z80 vectors and the 720 interrupt states ([CPU_Z80.md](CPU_Z80.md)) | the vectors are an emulator's, not hardware captures |
| G11 Independent hardware | authored chip fixtures only | no external emulator or hardware comparison of the video chip or the PSG |
| G12 Panel | 258 cartridges of the 9 October 2026 campaign, and the twelve above | the cartridge-RAM cartridges are converted but may not start (the Codemasters ones of the panel did too, until their mapper was modelled after 1.10.0) |
| G13 Cross-OS | Windows and a Debian 13 PC convert the twelve panel games from the same tree (`e84167e`, extended level, empty library) and give equal per-frame traces (picture, sound, RAM, VDP hashes), equal final RAM and final CPU on 36 of 36 routes, 302,400 frames per system (`tools/sega_cross_os.py`); `tools/linux_sms_selftest.py` is the bounded native check | twelve of 258 cartridges; the banked engine only; pad routes; no interactive play on Linux; the generated sources were not compared |
| G14 Owner | the owner's play test of 5 November 2026 (Sonic The Hedgehog and Wonder Boy III, banked engine), recorded in [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance) | two cartridges of the Master System, not the panel |
| G15 Honesty | `hardware_accuracy`, `full_game` and `physical_latency_measured` are false in the report; the audit of 5 November 2026 of the two pages, [COMPATIBILITY.md](COMPATIBILITY.md), the README and the strings of the report and of the games found no claim of exactness, zero latency or hardware fidelity, and corrected three sentences | a search of the words of exactness, accuracy and completeness with the matches read, not a reading of every page |
| G16 Shared knowledge | hints are numbers about a ROM, rechecked on the exact ROM, and the conversion retries without them on failure | a hint qualifies a path only after another player's conversion reaches it |

## Sega Card dumps (`.sc`)

Some sets name the dumps of Sega Cards (the Master System's card slot) `.sc`. They are read by their header, as a `.bin` file:
a `TMR SEGA` header says the console; one without a header is converted only when the Master System is chosen (the name is also
that of SC-3000 programs, the home computer, which is not a machine of the converter). Six were tried on 28 November 2026
(Windows, headless, 0 instructions interpreted on the two routes of each):

| Dump | Seen on the play route |
|---|---|
| Ghost House, Kung Fu Kid, Teddy Boy | play |
| Great Baseball (Japan), Spy vs. Spy | the game's menu (the route does not leave it) |
| F-16 Fighting Falcon (USA), no header: Master System chosen | **a garbled picture**: the game draws in a legacy TMS9918 mode (register 0 = `02`), which this profile does not draw. It converts and is not playable |

## Dumps whose header names the Game Gear

The two consoles share a cartridge format; the region nibble of the `TMR SEGA` header says which one a file is for (3-4 Master
System, 5-7 Game Gear). A few dumps carry the wrong one. They are listed by their SHA-256 in `retrorecomp/sega_dumps.py`, after
a conversion for the right console was seen in play; for those the review wins over the nibble, and the report still records the
nibble as read.

| Dump | Console | Seen |
|---|---|---|
| Prince of Persia (Europe), CRC32 `BA6344FC`, nibble 7 | Master System | 28 November 2026, Windows, headless: title, options, first level; 0 instructions interpreted on the two routes |

Another dump with the same defect is still taken as Game Gear.

## Known limits

- The **Codemasters mapper** is modelled after 1.10.0, chosen by the cartridge's header (registers at `$0000`, `$4000`, `$8000`,
  banks 0, 1, 0 at power on; banked engine). Tried on one game: Micro Machines (Europe, PAL), 28 November 2026, Windows, headless:
  0 instructions interpreted on the two routes, the logo, the game choice and the driver choice answer. A race was not reached,
  no outside emulator was compared, and the on-cartridge RAM of a few Codemasters games is not modelled.
- **Cartridge RAM** is modelled after 1.10.0 (`$FFFC`, two 16 KiB banks at `$8000`). Tried on 28 November 2026 (Windows,
  headless): Phantasy Star, 0 instructions interpreted on the two routes; Shining Force II, which showed a plain screen before,
  plays its opening, with about 5 % of its cycles interpreted because it runs a routine from the cartridge RAM. A two-process
  session with a quick state saved and loaded and rollback gave equal digests (Phantasy Star).
- FM sound and a hardware Pause/NMI are not modelled, so neither validated nor supported. A cartridge that needs
  one converts and is compared with the reference like any other, and may not start. The report lists, from 1.6.9, in `route_warnings` the routes whose picture stopped changing in the first tenth of their frames.
- The legacy TMS9918 display modes (register 0 bit 2 clear), which a few early games use, are not drawn: the game converts and
  its picture is garbled (F-16 Fighting Falcon).
- The video model works on scanlines, not VDP pixel clocks: mid-line palette changes are quantised to a line; CRAM dots,
  VRAM-access contention while drawing, SMS1 zoom quirks, other display modes and full PAL hardware fidelity are not
  validated. A region label is a default timing choice, not proof of the console a cartridge was played on.
- RAM code beyond what the converter has seen still runs in the counted interpreter. The RAM windows learned per ROM have no
  bound (4,096 until 1.10.0); a shared record and a multiplayer recipe carry at most 4,096, the rest stay in your library (a
  recipe is then refused, and says why). Zero fallback is a result on tested routes, never a general promise. A strict conversion refuses any fallback.
- The functions engine meets the reference check on the 15 games of the 1.6.4 batch since 1.6.7 and on eight of the twelve games of the 1.6.9 panel.
  It refuses four of them: Micro Machines, Streets of Rage and Gunstar Heroes differ from the interpreter from frame 1,493, 7 and 569, and Shining Force II from frame 15
  (the scroll registers). Since 1.6.9 the last one builds (the generator wrote `sms_write8(ea, ...)` for a `DD 76` or `FD 76` it decoded in data, with no `ea`) and
  its first RAM difference, a register left by a routine that reads inline data after an `RST`, is gone; what is left is not explained.
  The banked engine, the default, converts all twelve. The functions engine is the optional one; do not rely on it for a cartridge outside the lists above.
- Sprite flicker reduction is a display enhancement, not console behaviour.
- The stereo audio ring of the Master System and Game Gear is the one duplicate of the host kit's ring still left; merging
  needs its own measurement ([HOST_KIT.md](HOST_KIT.md)).
- Not run: a Light Phaser game through the kit adapter on a real display, a PAL Game Gear, a Master System game that blanks
  the left column with the kit's placement, physical controllers and latency.

## History

| Release | What changed for the Master System |
|---|---|
| 0.10.0 | Banked engine `banked-aot-v3` becomes the default; native prefixes, WZ/Q, 51,328 vector cases |
| 0.10.6 / 0.10.8 | Light Phaser; automatic icon tag |
| 0.10.9 / 0.10.10 | Scanline mode-4 renderer; frame limits and host stops wait for the end of a CPU step |
| 0.10.12 / 0.10.15 | F8/F9 quick states; PAL scanline, clock and V-counter timing |
| 9 Oct 2026 | Campaign of 258 cartridges |
| 1.6.3 | Player shell moves to the host kit (phase 4); "functions" engine no longer calls paged addresses directly; Master System game stamp moves, existing exports are upgraded ([UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#master-system-and-game-gear-exports-in-163-host-kit-phase-4)) |
| 1.6.4 | "Functions" engine: HALT, interrupt acceptance and top-level return fixed; Alex Kidd in Miracle World and Factory Panic convert with it |

The fuller dated records stay in [COMPATIBILITY.md](COMPATIBILITY.md), [COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md) and
[RELEASE_NOTES.md](RELEASE_NOTES.md).
