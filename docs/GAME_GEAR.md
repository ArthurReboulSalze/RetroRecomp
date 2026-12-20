# Game Gear

Status: **supported** (Windows and Linux x64 games from your own `.gg` cartridges). The Game Gear shares its Z80 engine,
runtime and host adapter with the [Master System](MASTER_SYSTEM.md); this page records what is specific to the handheld.
The project's own checks do not establish hardware fidelity, complete gameplay or physical latency.

## Contents

1. [At a glance](#at-a-glance)
2. [Structure of the machine](#structure-of-the-machine)
3. [Engine and upstream](#engine-and-upstream)
4. [In the project](#in-the-project)
5. [Controls and options](#controls-and-options)
6. [States and saves](#states-and-saves)
7. [Qualification](#qualification)
8. [Gear-to-Gear cable](#gear-to-gear-cable-190)
9. [Known limits](#known-limits)
10. [History](#history)

## At a glance

| | |
|---|---|
| Profile | `gg` (`retrorecomp/systems/game_gear.py`) |
| Input | `.gg` cartridges and ZIP files containing exactly one Game Gear cartridge. The original ROM is read without modification. The `TMR SEGA` header (region nibble 5, 6 or 7) beats a wrong extension, also inside ZIPs; a Master System header is refused |
| Written to | `Export/Games/Game Gear`, with a converter library (`library/gg`) and a save-state machine id (3) separate from the Master System |
| Firmware | None |
| Video timing | NTSC only (262 lines, about 3.58 MHz); a PAL choice is rejected |
| Players | One controller, with the cartridge Start input |
| Picture | Always the native **160 × 144 LCD window**, 12-bit CRAM colours, stereo port |

## Structure of the machine

| Part | Handled by | How Retro-Recomp handles it |
|---|---|---|
| **Z80**, about 3.58 MHz | [CPU_Z80.md](CPU_Z80.md) | Same as the Master System: native code (banked engine, or the optional "functions" engine), a reference interpreter in lockstep during conversion, and a counted interpreter fallback. See the [two engines](MASTER_SYSTEM.md#the-two-engines) |
| **ROM and mapper** | Sega mapper | Same mapper and path shapes as the Master System (`z80/sms` section, `sega5` and `window4`). Cartridge saves are not validated |
| **VDP** (Mode 4) | `native/video_mode4.inc` | The same scanline model, with 12-bit colour: CRAM holds two bytes per entry (64 bytes), each 4-bit channel is widened to 8 bits. The VDP works on a larger raster than the screen; the 160 × 144 window is cut from the 256 × 192 frame. The left-column blanking of the Master System is not applied |
| **PSG** with stereo port | `native/psg_runs.inc`, `audio_output.inc` | Port `$06` is the Game Gear stereo register (the PSG catches up to the guest clock before it is written); the host output is stereo |
| **Start button** | port `$00` | Read through the guest-driven pad refresh like the other ports |
| **Light Phaser** | none | Not on this console |
| **Sprite flicker reduction (F5)** | `native/hostkit/adapters/rrhk_sms.c` | Both Sega consoles since 1.6.5, off by default, saved in `[GameGear.Video] reduce_sprite_flicker`, F2 row, help line and pause page. Before 1.6.5 the option was never offered here: F5 answered "Config unavailable" (since 0.25.0, not a 1.6.3 regression) |

The wider internal raster is never revealed in this version, and games are not patched. That avoids incomplete graphics
at the borders and shows the handheld's visible area of 160 × 144 pixels. See the
[Game Gear VDP technical reference](https://www.smspower.org/Development/GGVDP) and
[Sega's hardware documentation](https://www.smspower.org/Development/GGOfficialDocs).

## Engine and upstream

The pins, licences and patches are the Master System's: `mstan/smsggrecomp` `224d5bb`, `mstan/z80-recomp-core` `0e6606a`
and the independent `SingleStepTests/z80` vectors, with the three patches of the "functions" engine (1.6.3 and 1.6.4).
See [MASTER_SYSTEM.md](MASTER_SYSTEM.md#engine-and-upstream) and [UPSTREAMS.md](UPSTREAMS.md). A change to shared Sega code
moves the game stamps of both consoles.

## In the project

| Area | Files |
|---|---|
| Profile | `retrorecomp/systems/game_gear.py` (identity, NTSC only, reading through `core.read_game_gear_rom`, conversion through `master_system.convert_checked`, with the header refinement `refine_by_header`) |
| Converter and native | Those of the Master System ([list](MASTER_SYSTEM.md#in-the-project)); the Game Gear branches live in `core.py` (`_read_rom`, the report `video_model` with `visible_pixels` 160 × 144, the Start step in the "play" route), `video_mode4.inc`, `gamestate.inc` (machine id) |
| Host kit adapter | `native/hostkit/adapters/rrhk_sms.c`, built with `RETRO_GAME_GEAR`: one player, a Pause/Menu row and a cartridge Start row, the 160 × 144 window cut inside the 256 × 192 frame |
| Tests | `tests/test_game_gear.py` (ZIP and header detection, icons, generator patches); the Master System self-tests of `tools/` cover the shared engine |

## Controls and options

| Input | Keyboard | Gamepad |
|---|---|---|
| Directions | Arrows | D-pad / left stick |
| Buttons 1 and 2 | S / D | A / B |
| Cartridge Start | Enter | Start |
| Pause / menu | P | Back |
| Help, restart | F1, Shift+F1 | held restart combination |

Since 1.7.6 player 1's buttons sit on keys at the same place on QWERTY, AZERTY and QWERTZ; a saved key still on the former default (W X) moves to the new one by itself, and a key you chose in F2 is kept.

- **F2** maps the single player's keys and buttons (one gamepad row to pin a controller); there is no second-player or Light
  Phaser page. Game Gear bindings have their own `[GameGear.*]` sections of `datas/Retro-Recomp.ini`, so they do not overwrite
  the Master System's. Before 1.5.0 the cartridge Start was S and the menu Enter; a saved Pause/Menu binding is kept, and a
  saved Enter there wins over the cartridge Start.
- **Display.** The 160 × 144 picture, whole-pixel scaling, F3 filters (the CRT looks and the LCD screen included, with their styles on the options page, [VIDEO.md](VIDEO.md#crt-and-lcd-looks)), F4 display modes as on the other machines
  ([CONTROLS.md](CONTROLS.md), [VIDEO.md](VIDEO.md)). Audio: [AUDIO.md](AUDIO.md).
- **F5** (sprite flicker reduction), new in 1.6.5 and off by default: it draws the sprites beyond the eighth of a line (the Game Gear
  VDP has the same limit) and stabilises confirmed rapid sprite-list reversals, in the same way as on the
  [Master System](MASTER_SYSTEM.md#controls-and-options); collision and overflow flags keep using the original eight. It changes
  the presentation only, never the ROM. Exports of 1.6.4 and before answered "Config unavailable" and show no F2 row until rebuilt.

## States and saves

F8 saves one quick state and F9 loads it, with the banked engine only; the state file carries the ROM identity, the schema
and the Game Gear machine id, and a state whose console flag differs from the running game is refused. A state of an export of 1.6.2 loads in an
export of 1.6.3 and the reverse. Since 1.15.7, F2 › **Saves** adds ten slots with their pictures, Undo and Redo (banked engine only, not
while two consoles are linked); the states are packed, and an F8 file saved before still loads. Cartridge saves (after 1.10.0) are those of the [Master System](MASTER_SYSTEM.md). See [GAME_STATES.md](GAME_STATES.md).

## Qualification

Status from [QUALIFICATION.md](QUALIFICATION.md) (matrix of 27 October 2026, the 1.6.9 evidence of 5 November 2026):

| G1 | G2 | G3 | G4 | G5 | G6 | G7 | G8 | G9 | G10 | G11 | G12 | G13 | G14 | G15 | G16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Y | Y | Y | Y | Y | Y | - | Y | Y | Y | P | P | Y | Y | Y | Y |

**The 18 October 2026 qualification, included in 1.1.3,** adds twelve exact cartridges: Sonic, Sonic 2, Tails Adventures, GG
Aleste, Gunstar Heroes, Dynamite Headdy, OutRun, Super Columns, Vampire / Master of Darkness, Wonder Boy: The Dragon's Trap,
Crystal Warriors and Streets of Rage II. Advanced conversions pass their strict CPU/VDP gates. Replaying both 3,600-frame
routes from every compressed export gives 86,400 native/reference frame pairs with matching CPU, RAM, VDP traces and final
images, with no fallback on these routes. Source archives are unchanged. Their numeric records extend the shared Game Gear
bank from one to thirteen exact revisions; they are not a cartridge allowlist.

Risk cases (`tools/campaign-risk-cases.json`): Sonic The Hedgehog 2, Gunstar Heroes, Phantasy Star Gaiden (cartridge save),
Streets of Rage II. The 1.6.4 release candidate uses Factory Panic (Europe); OutRun and Factory Panic are in the compilation
library.

The five measures, kept apart: **native code** (zero fallback on the routes above), **CPU fidelity** (agreement with the
reference CPU on those routes, and the Z80 vectors of the shared engine), **hardware fidelity** (not independently verified;
the VDP model is shared by both paths), **gameplay validation** (two scripted routes, the "play" route also presses Start) and
**physical latency** (not measured).

### The sixteen gates, with their evidence (1.6.9)

The letters are in [QUALIFICATION.md](QUALIFICATION.md). The Game Gear shares the engine, the runtime, the adapter and the checks of the
Master System; the table of [MASTER_SYSTEM.md](MASTER_SYSTEM.md#the-sixteen-gates-with-their-evidence-169) holds the evidence of every gate, and this
one says what the Game Gear's six cartridges of the 1.6.9 panel add to it. The panel, with the reason for each choice, is in
[MASTER_SYSTEM.md](MASTER_SYSTEM.md#the-panel-of-twelve-games-169-gates-g2-g5-g6-g8-g9).

| Gate | The Game Gear's evidence | What it leaves out |
|---|---|---|
| G1 Status | `supported` here, in the Master System page, the README table and COMPATIBILITY.md; the same perimeter (below) | |
| G2 Report | the reports of the six Game Gear conversions of the panel carry the mapper, the 160 x 144 video chip and the sound chip with stereo ports as devices | the same limits as the Master System's |
| G3 Native code | no interpreter cycle on the 18 final routes of the six cartridges (banked engine) | tested routes only |
| G5 Delivered file | the compressed copy matches the fresh reference on every route of the six (banked); the functions engine replays it against its own final pass on three of them (Sonic The Hedgehog, Factory Panic, Sonic Spinball) and does not export the other three (Streets of Rage and Gunstar Heroes differ from the interpreter, Shining Force II does not build) | |
| G6 States | the fresh-process check passes on the six harness builds | the picture of Shining Force II never moves, so its comparison shows nothing about a restore |
| G8 and G9 | Sonic The Hedgehog, Factory Panic, Streets of Rage, Gunstar Heroes and Sonic Spinball reach a screen of the game; Shining Force II does not start (cartridge RAM, not modelled); Gunstar Heroes shows the game's own error screen on its pseudo-random route (unexplained) | pad routes only, no full game; looked at by the specialist agent |
| G11, G12 | partial: no external comparison of the video chip or the PSG; the Game Gear panel is the twelve cartridges of 18 October and these six | |
| G13 Cross-OS | the six Game Gear cartridges of the panel give equal traces, final RAM and final CPU on Windows and on a Debian 13 PC (18 of 18 routes) | the same limits as the Master System's |
| G15 Honesty | the audit of 5 November 2026 (see the Master System table) corrected two sentences of this page: "faithful to the handheld's visible area" now says what is shown, and "exactly as" now says "in the same way" | |

## Gear-to-Gear cable (1.9.0)

The handheld's EXT port and its cable are modelled for two players, each on a Game Gear of their own. Every PC runs **both** consoles
(`native/gg_link.inc`); only the two controllers travel in a match, as on the NES, so the rollback and the host's F8 / F9 work for the pair.
This PC shows and plays the console of its seat; the other one runs, with its picture and its sound advanced and never shown. Seat *i*'s
controller drives console *i*. A game that does not run linked has the same EXT registers with no cable:
it reads a console with nothing plugged in (the transmitter free, no byte received). The cable changes nothing on the Master System.

| Part | What it does |
|---|---|
| EXT port (`native/gg_ext.h`) | `$01` the seven EXT pins, `$02` their direction and the PC6 NMI enable, `$03` / `$04` the serial transmit and receive data, `$05` the serial control and status (busy, receive ready, error, receive NMI enable, transmitter and receiver on, 4800 / 2400 / 1200 / 300 baud). A byte takes 10 bit times on the wire and reaches the other console at the centre of its stop bit (7,087 cycles at 4800 baud) |
| Interrupts | A received byte (with its enable set) and a falling edge of PC6 raise the Z80 **NMI**, not `/INT`: the NMI is taken after the instruction that follows the edge, like the processor's (return address pushed, `$0066`, IFF1 cleared, IFF2 kept) |
| Cable | Serial: a null modem (transmit to receive). Parallel: the pins cross (0 and 2, 1 and 3, 4 and 5 swap, PC6 straight); outputs of the two consoles on one pin are wired-AND, an undriven pin reads high |
| Two consoles | One set of globals, so the console that is not running is kept as a whole snapshot (the rollback snapshot) and the two are swapped every 24 video lines (5,472 cycles, less than the 7,087 a byte needs, so a byte sent in a slice is never due before the next slice of the other console). A frame goes to the host kit once both consoles have finished it, so every PC takes its digest and its snapshots at the same place of the two timelines. The digest and the snapshot hold both consoles in seat order and the cable |

How it is checked, and what it does not say:

- `tools/gg_ext_selftest.py`: the model alone, no ROM (55 checks: the timing of the busy flag, the receive flag and the NMI at four baud rates, a byte written while a frame is on the wire, a receiver that is off, the swapped parallel lines, the PC6 NMI, the state as named bytes).
  A byte delay changed by one half bit makes it fail.
- `tools/gg_link_selftest.py`: three authored programs (a serial exchange by polling, the same with the receive NMI and `RETN`, the parallel lines)
  converted and run linked in one process: both consoles run 160 frames, every byte crosses, the two runs are identical, the rollback of the pair
  (save, 40 frames, load, the same 40 frames) gives the same digests, no instruction is interpreted.
- A real cartridge, Super Columns (the player's own dump, read in place), plays its VERSUS mode between the two consoles in one process: the pin
  handshake, the version packets, the Versus settings screens (the master sets the matches and the level, the slave the difficulty) and a match
  with the falling columns on both boards, about 2,700 bytes in each direction in 3,000 frames, none dropped, no interpreted instruction.
  The digest is stable (two runs identical) and the rollback of the pair passes in the middle of the match (digest after the load equal to the saved one,
  the same 40 frames give the same digest). Scripted pads only (the master presses VERSUS alone: two players pressing it in the same frame deadlock in the game's own
  protocol, as on the handheld); no human played it.
- **Two seats through the session, on one PC** (`tools/netplay_game_smoke.py`, the link mode of the host kit's contract, scripted pads that bring Super Columns to its Versus mode): 3,000 frames,
  50 digests all equal on the two seats, about 2,700 bytes each way; on the rollback tier with 30 ms of latency and jitter, 17 corrections,
  3,004 snapshots saved and 37 loaded, and the host's F8 / F9 at frames 1,700 and 2,300: the same, digests equal. The session opens one frame after the guest started, so the pair
  begins at the next instruction boundary from the power-on state the runtime kept (a restart of the game for the match). The game's saves: this runtime has no cartridge RAM, so
  there is nothing to carry or to write back (phase 1 of the link saves contract; per-seat saves are phase 2). Two PCs over the network: the release's two-PC acceptance of 20 November 2026 ran this link with Super Columns ([MULTIPLAYER.md](MULTIPLAYER.md)).
  Which Game Gear cartridges use the cable is known only from a decoded census of the
  player's library (Super Columns, Sonic Drift 1 and 2, Streets of Rage 1 and 2, Bust-A-Move, OutRun, Mappy, Bubble Bobble and others show link code);
  Columns and Super Monaco GP are not in that library.
- Unverified on the handheld, kept as constants of the model and listed here: whether the transmit buffer is double (a write while a frame is on the wire is dropped here); what an unread byte becomes when another arrives (replaced here, no error flag);
  the arming rule of the PC6 NMI; what `$01` reads for the serial pins; the reset values of `$01` and `$04`; the power-on phase between the two consoles (zero here). Hardware fidelity is not claimed; gameplay validation is per cartridge and not yet given for any; physical latency is unmeasured.
- The host kit's quick states are refused while linked (the state of one console alone would break the pair); a match's rollback and the host's F8 / F9 take the pair.

## Known limits

These targeted automated checks do not establish complete game compatibility or hardware fidelity. Native code coverage, CPU
agreement, hardware fidelity, gameplay and physical latency remain separate measures.

- Off-screen pixels of the VDP raster are not shown and games are not patched.
- After 1.10.0 the Codemasters mapper and the cartridge RAM with its save file are modelled ([MASTER_SYSTEM.md](MASTER_SYSTEM.md)).
  The FM unit and the Pause/NMI are not modelled, so neither validated nor supported. Before that (Shining Force II, which needs
  the cartridge RAM, shows a plain screen on every route of the 1.6.9 panel); PAL Game Gear timing is not validated.
- The scanline model, the unvalidated pixel-clock effects and the functions-engine limits are those of the
  [Master System](MASTER_SYSTEM.md#known-limits).

## History

| Release | Change |
|---|---|
| 1.1.3 (18 Oct 2026) | Twelve cartridges qualified; shared bank from one to thirteen exact revisions |
| 1.5.0 | Cartridge Start on Enter, menu on P |
| 1.6.3 | Host kit move (phase 4), see [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#master-system-and-game-gear-exports-in-163-host-kit-phase-4) |
| 1.6.4 | "Functions" engine fixes; Factory Panic converts with it |
| 1.6.5 | F5 sprite flicker reduction on the Game Gear, off by default |
