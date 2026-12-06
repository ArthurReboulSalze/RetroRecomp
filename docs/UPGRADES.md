# Upgrading exports without rediscovery

When a new converter version only changes the **player shell** (menus,
options, on-screen text, fonts, filters, sound output, icons, notices) and a
game has nothing new to learn, its export is **upgraded**: the executable is
rebuilt from the paths already learned, without replaying the exploration
routes. Anything that can change which code a game runs, how it is translated
or how it is validated still triggers a full conversion.

This page keeps the rules, the current release and the one before it, and still the sections of 1.7.x and 1.6.8. The detail of releases 1.8.0, 1.6.9, 1.6.7 and 1.6.6 is in
[UPGRADES_HISTORY.md](UPGRADES_HISTORY.md), and that of 1.6.5 and before in [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md) (the same text,
the same anchors).

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## When an export is upgraded

A conversion batch (or **Reconvert** in the collection) upgrades a game only
when all of the following hold:

- the previous export has a version 3 receipt (the only one this release
  writes and reads), and its executable is exactly the file that receipt names;
- the request's **game part** is unchanged: game-side converter inputs, scan
  level, passes, frames, video standard, BIOS or machine identity, target,
  ROM and the bundled or imported knowledge for that cartridge;
- no new gameplay hints (F12 feedback) were recorded since that export;
- the previous validation did not fail;
- only the **host part** changed: host inputs, title, language, artwork or
  icon tags.

Older receipts have no game part: the first batch after updating from a release
before 1.6.0 converts each game once in full. A forced conversion from the queue
always rediscovers; **Reconvert** in the collection always rebuilds, but
upgrades when the conditions above hold.

A third role, **build**, covers the choice of the C toolchain
(`retrorecomp/toolchain.py`): changing the compiler or its options also upgrades an
export, because the executable is recompiled and rechecked on the quick routes.
Exports of the **previous release** can be accepted the same way through an explicit list of
equivalent game stamps; see [Build inputs](COMPILATION_LIBRARY.md#build-inputs-and-exports-of-an-earlier-release-that-stay-upgradable-150).

## The rule: the previous release only

Backward compatibility is owed to the previous release and to nothing older (decision of 28 October 2026). For release
N it covers the exports, receipts, quick states and local files that release N-1 wrote, and nothing else:

- `LEGACY_GAME_STAMPS` (`retrorecomp/stamp_inputs.py`) lists the game stamps of release N-1, where its exports were
  shown to differ from release N only in how the game is built (none when the release changes what a game does). The
  release procedure replaces the entries, it never adds to those of an older release. The table was empty in the tree of
  1.6.0; the tree of 1.6.1 listed the stamps of 1.6.0 ([history](UPGRADES_HISTORY_OLDER.md#exports-of-160-in-161)); the tree of 1.6.2 listed those of
  1.6.1 ([history](UPGRADES_HISTORY_OLDER.md#exports-of-161-in-162)); the tree of 1.6.3 listed those of 1.6.2 ([history](UPGRADES_HISTORY_OLDER.md#exports-of-162-in-163)); the
  tree of 1.6.4 lists none, a full reconversion of every console ([below](UPGRADES_HISTORY_OLDER.md#exports-of-163-in-164)).
- Quick states are the exception: from 1.6.5 no compatibility key is written for any release or machine, and a quick state
  of another build is refused cleanly ([GAME_STATES.md](GAME_STATES.md#the-rule-the-previous-release-only), which also
  keeps the history of the keys listed before).
- A receipt of another schema than the current one (3) is never current, and a report is read in the places the current
  writers use (`scan_level`, `scan.level`), not in those of releases before 1.6.0.
- Nothing migrates the files of a release older than N-1 (collection inventories without a recorded base, the X68000
  observation pairs of the development stages, the library of the former name, default key bindings of old settings).

A player coming from an older release reconverts (or reinstalls); nothing is lost on disk, the old files are simply
not read.

## Exports a newer release leaves as they are: « compatible »

A release that changes only the converter (its window, its tools) moves no stamp of a console: an export of the release
before is current for it, nothing is rebuilt. The Compiled games list then shows that export with the newest version it
is compatible with, and its hint names both: « Converti avec 1.9.0 · compatible 1.9.1 ».

- It comes from the stamps only, never from a manual flag. Each release records its own role stamps (game, host and
  build) per console in `assets/release-stamps.json` (`python -B tools/release_stamps.py --write` at release time,
  `--check` to verify the published tree). An export is compatible when the stamps recorded for its release and console
  equal the running converter's, in every role (`retrorecomp/compatibility.py`).
- A release not recorded there, or a stamp that differs, stamps nothing: the export is upgraded or reconverted as before,
  and then carries the new version itself. A row that is missing, unreadable or changed since its receipt stamps nothing.
- Only the library's row is stamped (`compatible` in `compiled-games.json`), when the collection is scanned or refreshed.
  The conversion report keeps the version the export was made with, and **the game itself still shows the version it was
  compiled with** (`RR_RECOMP_VERSION`): no file of the export is written, no stamp moves.

## What an upgrade does

The console's normal conversion runs at the **quick** scan level: one pass on
the shortest routes of that console (see [scan levels](CONSOLES_16BIT.md#scan-levels)).
The compiler starts from the same learned paths (local library, bundled and
imported knowledge), so the same code is generated. Native code is still
compared with the reference CPU on those routes, quick states are still
checked where the console checks them, and any interpreter fallback is still
reported. Nothing is skipped silently: the report carries an `upgrade` block
with the reason, the check level and the original discovery (its version,
date, scan level and final checks), kept across successive upgrades. The
collection marks a game as using fallback if either the quick check or the
inherited discovery met it.

An upgrade does not claim more than it checked. It does not replay long or
pseudo-random routes, and it is not a fidelity or latency measurement.

## Roles

Every listed input has one role (`retrorecomp/stamp_inputs.py`, `compilation_inputs.role`), and a stamp hashes the inputs of
its role only:

- **game**: what a game's generated code, build, embedded data or runtime is made of. A change upgrades or reconverts the
  exports of the machines that own the input.
- **host**: the player shell (menus, text, fonts, filters, icons, notices, publication, the identity trailer appended to
  the published file: `export_identity`). A change rebuilds the exports, never rediscovers them.
- **build**: how a game is compiled (`toolchain`, `packing`, `platforms`: the local target, the CMake target arguments, the
  static SDL2's build). A change rebuilds the exports from the paths already learned.
- **judge** (since stamp algorithm v3): modules that decide, schedule, locate or record and put nothing into a game
  (`freshness`, `batch`, `scan_levels`, `random_routes`, `paths`; `stamp_inputs.JUDGE_MODULES` says why for each). Like the
  interface modules, no stamp hashes them. What they decide that shapes a conversion is in the request instead: the
  passes, frames and level the batch resolves, and the machine's discovery budget at that level (`scan_levels.budget`, named
  by the profile's `scan_budget`), so a budget change reconverts that machine's exports at that level only. Which routes
  are tried (`random_routes`) reaches existing exports at their next reconversion, never through a stamp. A module that
  did both was split first: what the batch publishes, and how, is in `publishing` (host).

  **The lever for a faulty judge.** A fix to a judge changes no stamp, so an export it judged « current » stays current.
  When a fix must overturn those verdicts (an export was judged current that was not), raise `freshness.JUDGE_REVISION`:
  it is in every request's game part, so every export converts again in full at its next batch or Reconvert. A plain
  change of a judge leaves it as it is.

  **A key added to the request.** A receipt of the previous release carries the game part as that release wrote it. When a
  release adds a key to the game part (`scan_budget` and `judge` after 1.11.2), the key is recorded in
  `freshness.GAME_KEYS_ADDED` with the last release that did not write it: a receipt whose game stamp `LEGACY_GAME_STAMPS`
  lists is then compared without that key (`freshness.legacy_shapes`), and still takes the quick upgrade. The comparison
  with a receipt of the running release stays strict. A key whose absence stood for a value (`judge`: revision 1) is left
  out only while today's value is that one, so raising `JUDGE_REVISION` still overturns the older receipts.
  `tests/test_legacy_request_shape.py` proves it against the real releases (`git archive v1.11.2` and `v1.11.0`, their own
  code computing their stamps and requests) and fails for a new key that is not recorded. Without this record, the receipts
  of 1.11.2, and those of 1.11.0 the table lists today, would all have been converted again in full.

**Owners.** An input is owned by the machines whose build compiles, includes, reads or runs it, and by no other: adding or
changing one machine moves that machine's stamps only (Arthur, 1 December 2026). A native file shared by several machines is
listed under the group or family that uses it (`family:shell` for the runtime every game on the common player shell links,
`shares:z80_main` for the banked Z80 chain, `('sms', 'gg')` for the Master System and Game Gear build...); the Master System
and Game Gear converter is its own module (`sega8_conversion`), the Mega Drive's and Super Nintendo's cartridge rules too
(`megadrive_rom`, `snes_rom`). `tests/test_stamp_isolation.py` derives each machine's use from its build lists, its
converter modules' file names and the includes, and fails both ways: a file a build uses that its machine does not own, a
shared file owned by a machine whose build never uses it.

**Profiles by value.** `retrorecomp/systems/__init__.py` and `systems/specs.py` declare data only; a stamp hashes, for each
machine, the values its own profile resolves (`stamp_inputs.VALUE_MODULES`): a field added to the base class with an empty
default (None, False, 0, an empty text or collection) moves no stamp, a value one machine sets moves that machine's only, a
default changed on the base class moves the machines that keep it. What a profile does is in `systems/hooks.py` and the
generic lookups in `systems/lookup.py`, both hashed as code. One limit, by construction: changing a default from one empty
value to another (None to an empty tuple) moves no stamp; the code that reads the field is where behaviour changes.

Eleven game inputs remain shared by every machine: `core`, `conversion_common`, `feedback`, `knowledge`, `library`,
`path_profiles`, `resources`, `systems.hooks`, `systems.lookup` as code, `systems` and `systems.specs` by value (64 before).
A converter module a machine's conversion imports is owned by that machine too (`tests/test_stamp_isolation.py` follows
the imports from each profile's convert hook; the per-machine branches of shared modules are listed there, reviewed).

## Every machine with the host kit: Rewind (next release)

F2 › Options gets a **Rewind** row (off by default; 30 s or 1 min) on the machines that proved it; held **Backspace** (or a pad combination you bind on the
gamepad page) goes back, no further than the game's own last save, never in a match (HOST_KIT D53).

- **What moves:** the host stamps of every machine (`native/hostkit/shell/rrhk_rewind.inc`, `rrhk_main.c`, `rrhk_events.c`, `rrhk_menu.c`, `rrhk_options.c`,
  `hostkit.h`, `hostkit_internal.h`, `native/game_options.h`, the runtime catalogue): every export is outdated once. The game stamps of the five
  machines that offer it move (the NES, the Super Nintendo, the Mega Drive, the PC Engine and the CPS boards: their adapters set `rewind`),
  and those of the PC Engine CD and the Sega 32X, whose adapter sources turn it off (`rrhk_pcecd.c`, `retrorecomp/s32x_patch.py`).
- **Gamepad page:** player 1's page has one more row, last of the combinations, only where rewind is offered; the other rows keep their places.

## Every machine with the host kit: Screen refresh (next release)

F2 › Options gets a **Screen refresh** row after F4 Display, « The desktop's » by default: « The game's » puts the screen, in full screen
only, at the game's rate (50 Hz for a PAL game) where the screen offers it (HOST_KIT D54).

- **What moves:** the host stamps of every machine (`native/hostkit/shell/rrhk_refresh.inc`, `rrhk_main.c`, `rrhk_events.c`,
  `rrhk_options.c`, `hostkit_internal.h`, the runtime catalogue): every export is outdated once. No game stamp moves.
- **Options page:** the rows after F4 Display move down by one; nothing saved changes place (`[Interface] screen_rate` is new).

## Every machine with the host kit: the F1 page (next release)

F1 lists each key as « Function [key] », two to a line, then **In this game** where the game has a gun, a wheel or pedals, coins
or a computer's keyboard, and ends with the build's version (« Retro-Recomp v1.15.0 ») at its foot (HOST_KIT D56).

- **What moves:** the host stamps of every machine (`native/hostkit/shell/rrhk_menu.c`, `hostkit_internal.h`, the runtime catalogue):
  every export is outdated once. No game stamp moves. The version line reads `RR_RECOMP_VERSION`, a define every export already
  compiles in and that no stamp hashes: no new build input.

## Every machine with the host kit: the menus at 66 %, the options in one list (next release)

The in-game menus are drawn at about 66 % of the window (60 to 75 % where a sharp whole scale lands there), the game visible around them; F2 › Options is one list in three parts, Graphics,
Misc and Optimisations, each row's key at its end; a 3D machine's graphics page became the list's first part (F3 opens it there)
(HOST_KIT D57).

- **What moves:** the host stamps of every machine (`native/retro_menu.c`, `retro_menu.h`, `native/hostkit/hostkit.h`,
  `hostkit_internal.h`, `shell/rrhk_options.c`, `rrhk_menu.c`, `rrhk_events.c`, the runtime catalogue): every export is outdated
  once. No game stamp moves (`RrhkMachine.precision` is new and no adapter sets it).
- **Options list:** rows changed places (the parts); nothing saved changes key or value. The MSX family's sprite row now runs
  its own option instead of the CRT style.
- **The F1 page** scrolls with Up/Down where it is taller than the panel (an arcade board, a computer, a gun game, a longer
  language); the Neo Geo adapter's new `coin_slot` hook (`rrhk_ng.c`) and the Master System adapter's help line (`rrhk_sms.c`, now
  drawn under the keys) are host files too: still no game stamp moves.

## Every machine with the host kit: the F1 page in the ring (next release)

Left/Right (LB/RB, the D-pad) turn from the options to the F1 page and on to player 1's controls, and from F1 to every page of
F2 (HOST_KIT D58).

- **What moves:** the host stamps of every machine (`native/hostkit/shell/rrhk_options.c`, `rrhk_menu.c`, `rrhk_events.c`,
  `hostkit_internal.h`): every export is outdated once. No game stamp moves.

## Every machine with the host kit: a small arrow on the lists that scroll (next release)

A list with more rows than it shows has a small arrow at its right edge, down while rows lie below, up while rows lie above
(HOST_KIT D59).

- **What moves:** the host stamps of every machine (`native/retro_menu.c`, `retro_menu.h`, `native/hostkit/shell/rrhk_menu.c`,
  `rrhk_options.c`, `rrhk_pointer.c`): every export is outdated once. No game stamp moves.

## The computers: F1 to F10 are the computer's (next release)

On the Amiga, the Atari ST, the Amstrad CPC, the MSX and the Sharp X68000, **F1 to F10 now go to the game** (the CPC's as its f1-f9 and f0, the MSX's F6-F10
as Shift+F1-F5; the ZX Spectrum has no function key and keeps its keys as they were), and every Retro-Recomp
shortcut is under Ctrl (Ctrl+F1 help, Ctrl+F2 the menu, Ctrl+F8 and Ctrl+F9 the quick states...); **F12 also opens the menu** (Arthur, 6 December 2026,
R26 choice D; HOST_KIT D55). The consoles and the arcade boards keep their keys.

- **What moves:** the host stamps of every machine (`native/game_options.h`, `rrhk_events.c`, `rrhk_menu.c`, `hostkit_internal.h`, and the computers'
  `rrhk_computer.inc` and adapters, which are host files): every export is outdated once, with the other host changes of this release. **No game
  stamp moves**: the keys are the player shell's, so a computer's export needs the upgrade path, not a reconversion (measured with
  `compilation_inputs.role_stamps` before and after: thirty-eight systems, `host` changed for each, `game` and `build` for none).
- **For a player:** the options row « F1-F10 keys » now reads « the computer » at the first start (the X68000, the Amiga, the Atari ST and the MSX
  offered it, off); a player who had chosen Retro-Recomp's keys keeps that choice, and the CPC and the MSX (F1-F10 and no longer F1-F5) offer the row too (the Spectrum does not: it has no function key, and its F keys stay Retro-Recomp's).
  A host shortcut no longer hands its F key to the game when Ctrl is let go first, and its Ctrl is not the game's Ctrl while it is held. A habit of F2 or F8/F9 on a computer needs Ctrl now, or F12 for the menu; the help and the start-up reminder say so.

## Super Nintendo: the first picture after a state load (next release)

Our PPU replays each field from a journal: the register file, palette, OAM, VRAM and ports at the field's start, then the writes made
during it. A state load (a quick state, a multiplayer rollback, Rewind) put the PPU back but not that journal, so the field being recorded
kept the start of the timeline the load left, and the first picture drawn after the load came from it. Later pictures were exact.
On A Link to the Past, a Rewind hold drew 6 of its pictures this way. The field being recorded now starts from the loaded PPU
(`rr_sn_raster_rebase`, called from `state_loaded`). The same Rewind hold now draws 0 pictures the plain run did not, and the run with Rewind
off or armed is the same frame for frame, picture and sound. The sprite-overflow flags the render walk writes ($213E) come from the right
field again.

- **What moves:** the `snes` game stamp and the quick-state key (`native/snes_backend.c`, `retrorecomp/snes_dma.py`); a Super Nintendo
  quick state of the earlier build is refused cleanly.

## Konami 68000: the board of Run and Gun (next release)

The machine (`konami`, in development, for developers only) gains a tenth board type, `rng` (Run and Gun and Slam Dunk on one screen, [KONAMI.md](KONAMI.md)).

- **What moves:** the **game** stamp of every Konami 68000 set: `konami_board.c` (the bank of the sound ROM may start past its first bytes, the board's work RAM may be larger,
  a board file may bring its own sound event, colours and saved state), `konami_board2.c`, `konami_board3.c`, `konami_internal.h`, `k053247.c`/`.h` (the 055673's layout, the order
  of its sort) and the new `konami_board4.c`. The catalogue grows from 75 entries to 87; the 75 earlier rows are unchanged. The GX400 machine's stamps do not move.
- **What a player sees:** nothing; no installation offers the machine. A developer's earlier Konami 68000 export is converted again in full.

## Covers: readable titles, and a title typed when the search misses (next release)

Two host modules change, `artwork.py` and `cover_sources.py`: the saved cover's record and the ScreenScraper answer carry the game's name
(a text field, never used to build a game). Their stamps move with the next release, which moves every host stamp anyway;
no game's code, runtime or data changes, and an export made before is not affected. New modules `game_titles.py`, `gui_titles.py` and
`gui_cover_search.py` are in no stamp (interface modules). See [BOXART.md](BOXART.md#readable-titles-and-a-title-typed-when-the-search-misses).

## Neo Geo: the Test button (next release)

The cabinet's Test button, which opens the BIOS system menu (soft DIP switches, calendar, memory management), was out of reach: the game always read it as
released. It is now the last row of each player's keyboard page of F2, **0** by default (the key of the arcade boards' Test), with no pad button until you bind
one; held, it opens the menu. A player's saved keys keep their place (the row is added after the ten others). Arcade MVS only: a console AES has no such
button and the row does nothing there. The menu's « clear backup RAM » erases the game's saves; the help says where the key is, not what to avoid, so
look before you press.

- **For tests:** a `--script` row takes an optional sixth column, 0 or 1, that holds the button; a script without it is read as before.
- **What moves:** the `ng` game and host stamps only (`native/neogeo_main.c`, `native/neogeo_input.h`, `native/hostkit/adapters/rrhk_ng.c`); an existing Neo Geo
  export is outdated at its next conversion and its quick states of the earlier build are refused cleanly. No other machine moves (checked with
  `.build/stamp-guard/stamps.py` against lead/wave3).
- **Also:** `tools/hostkit_shell_stubs.h` gets the no-op `rrhk_motion_load` the gyro merge left out; the controls self-test links again.

## Smaller lookup tables in the generated code (next release)

The maps a conversion writes from each ROM position to its native step or function are written by one shared helper, `retrorecomp/dense_tables.py`: the narrowest
unsigned type that holds every value, and pages written once where long runs are empty or repeat (an idea from popcar2's SNES pull request). Each machine's
generator moves to it on its own branch, with its own proof: the same native code, the same counted fallback, the same reference comparisons, a smaller
executable. The helper is in the game stamps of the machines whose generator uses it, twenty in all: CPS-1 and CPS-2, the Game Boy and Color, and the groups
of the Neo Geo code generator, the arcade 68000 boards and the Mega Drive Z80 generator (Neo Geo, X68000, Amiga 500 and 1200, Atari ST, Mega Drive,
Mega-CD, 32X, System 16, 18, 24 and 32, X Board, Y Board, Konami, GX400). Their exports are upgraded. The banked Z80 chain (Master System, Game Gear,
SG-1000, ColecoVision, MSX, CPC, ZX Spectrum) uses its C twin, `native/dense_table_emit.h`, which writes the same text. As with any move of a game stamp, a quick
state of an earlier export of these machines is refused cleanly (the Neo Geo's state key hashes its code generator); saves are kept. The CPS-1
generator's revision goes from 16 to 17, so the CPS-1 and CPS-2 paths learned before wait to be qualified again; the X68000's revision stays 2 (its
translated code does not change). The Mega Drive Z80 generator's guarded variants now name their body by a number into one table: the game code
changes for the Mega Drive, the Mega-CD and the 32X only, and the stamps of every machine that shares that generator move (the same group:
Neo Geo, CPS-1, CPS-2, the Sega and Konami boards); the CPS-1 generator's revision goes to 18 for it.

## Every machine: a game whose every test route is still or black is said so (next release)

A conversion compares the native game with the same machine interpreted, so a game that is black on both sides was delivered as validated (Impact
on the Amiga, a player's report). The report now says it, and so do the log and the status of the game in the window (« Ready · check the picture »), in the
eight languages; `--json` carries `route_verdict` on the game's row. It is a warning: the game is delivered as before and nothing is refused.

- **When.** Every route that can be judged (300 frames or more) is still (its picture last changed in the first tenth) or nearly all black (fewer
  than one non-black picture in twenty, on the machines that count them). One still route says nothing: a title or a menu may be real.
- **With it,** when half of the processor's work or more was interpreted, that share.
- **Measured** on the reports of the owner's PC ([retrorecomp/route_verdict.py](../retrorecomp/route_verdict.py) has the figures): no game known to play is named.
- **Where.** `batch.py`, the one place every machine's report passes. It needs `last_picture_change_frame` or `nonblack_frames` in the machine's
  liveness record. The adventures' reports have neither here; the Amigas, the X68000 and the Nintendo 64 have the second only.

**What moves:** no stamp (`route_verdict` and `batch` are judges, the window and the words are interface). An existing export says it at its next
conversion.

## Sharp X68000: the keys XF1 to XF5 and « _ », and the 0 key alone (next release)

`native/x68000_machine/input.c` gives XF1 to XF5 host keys of their own (`RETROK_F13`, `F14`, `F15`, `MODE`, `MENU`). They were
reachable only with COMPOSE, which stops every other key while held and which the player's host never sends. The 0 key sent two keys,
0 (`0x0b`) and « _ » (`0x34`), as specification 3.2 recorded it; it is now 0 alone, and « _ » has its own (`RETROK_UNDERSCORE`).
They are for the keys of the pad (HOST_KIT D48), whose table has them; a PC keyboard types them where it has F13 to F17, the JIS « _ » and F18 (the keypad's CLR).
The PC's numeric keypad now types the X68000's too.

The X68000's game stamp moves, and no other machine's. A quick state of an earlier export is refused cleanly.
`tests/test_x68000_keyboard.py` presses each host key alone and reads the codes the machine is sent; it fails on the former table.
**It was a real fault for anyone who typed on the X68000:** a 0 typed on the PC keyboard also typed « _ » in a name or a command.

## Sharp X68000: a route whose picture stopped is recorded (next release)

The warning about a game whose every test route is still or black (`route_verdict.py`) reads `last_picture_change_frame`, which an X68000 report did
not have. Each route's liveness record now carries it, read from the trace the conversion already compares (no change in the machine or the player).
A picture equal to the previous frame's or to the one before it is no change, so a still picture shown one field at a time is still.

Checked on the interpreted reference, 4,000 frames, on the owner's disks and on scratch copies made to branch to themselves in the game's code:

| Disk | Healthy: last change | Stuck copy: last change |
|---|---:|---:|
| Bosconian | 3,999 | 956 |
| Star Force | 3,999 | 1,317 |
| Quarth | 3,999 | 557 |
| Puzznick | 3,991 | 1,230 |
| Arkanoid Revenge of Doh | 3,969 | 3,977 |

- The picture has no noise of its own: after the first four hangs the hash never moved again.
- Two real conversions: Bosconian says 3,999 on its three routes; the stuck copy of Quarth says 557 on its three routes, and is converted as before
  (0 interpreted instructions on both).
- **Limits.** Arkanoid's stuck copy keeps the system's blinking cursor, and a disk whose files are gone can end at Human68k's prompt, where the route's
  keys write: both go on changing the picture, so they read as moving. And `route_verdict` calls a route still when its picture stopped in the first
  tenth, frame 400 of 4,000, while an X68000 game may still be loading then: a game that hangs later, like that copy of Quarth, is recorded, not warned about.

**What moves:** the X68000 game stamp only, with the section above. The silent-route rule does not change.

## Sharp X68000: the provenance page names its local sources (next release)

`native/x68000_machine/PROVENANCE.md`, a game-role file of the X68000, linked three maintainer documents that the public repository
does not hold; it now names them as plain text. No code changes. **What moves:** the X68000 game stamp, which the sections above
already move.

## Philips CD-i: the pad moves the pointer as a player expects (next release)

Arthur's first games (3 December 2026): the pointer crept up by itself, and the pad's directions felt as if they needed several presses.

- **The stick.** The pointer took the left stick as it was, so a stick at rest, never quite at 0, moved it. It now has the threshold every machine's
  stick has (`RRHK_STICK_THRESHOLD`, half its travel, round), then goes up to 14 units a field as far as it is pushed (`rrhk_cdi.c`).
- **The directions.** A press moved 3 units of 768 on its first field, then sped up over 0.6 s. Hotel Mario's title menu steps once the pointer has travelled
  about 50 units, so a short press did nothing while the stick worked. The directions are now the stick pushed to the end, 14 a field from the first one
  (`cdi_game.c`): in that menu they give the stick's steps, field for field.
- **A log of the controls.** `RETRORECOMP_INPUT_LOG=<file>` makes a CD-i game write, for 90 seconds, what player 1's pad gives SDL (raw axes, buttons, its
  driver), the keys' and mouse's share and the pointer's moves (`rrhk_cdi.c`): a player's own check, nothing written without it. The arrows and S/D reach the game the same way as the pad (checked under a virtual pad on a hidden window).
- **The F1 page.** A disc whose controls cannot be guessed has two lines of its own, keyed by its digest (`cdi_build.HELP`): Hotel Mario first.

**What moves:** the CD-i's game and host stamps (`cdi_game.c` is also in its quick states' key: a state made before is refused cleanly).

## Every machine: which games read a gun, a wheel or pedals (next release)

The converter knows which special controls each converted game reads (gun, wheel, pedals, flight stick, throttle, dial, trackball, swing
lever) from its report and its machine's catalogue: `retrorecomp/special_controls.py`, an interface module in no stamp, so existing
exports are recognised without a conversion. The F1 page can say which gun is aimed with what and whether a wheel or pedals are in use
([HOST_KIT D50](HOST_KIT.md#d50)): `rrhk_pointer.c`, `rrhk_wheel.inc` and `hostkit_internal.h`, **host stamps only** (one big release: allowed).
An arcade cabinet with analogue controls starts with a 15 % stick dead zone, MAME's default ([HOST_KIT D51](HOST_KIT.md#d51)); the consoles
keep 0. `hostkit.h`, `rrhk_input.c`, `rrhk_arcade.c`: host stamps; a dead zone the player saved is kept.
In a racing cabinet, a pad's R2 accelerates and L2 brakes, in proportion, and are no speed keys there ([HOST_KIT D52](HOST_KIT.md#d52));
`rrhk_wheel.inc`, `rrhk_input.c`: host stamps. A trigger the player bound to a control keeps it.

## Arcade boards: a gun game starts calibrated (next release)

On its first start, with no saved memory yet, a gun set whose own adjustment would stop a player alone plays it unseen ([HOST_KIT D49](HOST_KIT.md#d49)): Laser Ghost
(System 18) no longer asks for two players' buttons together, and Alien3 (System 32) sets the gun limits its blank EEPROM lacks. With the two-mice rule, one mouse
remembered on gun 2 takes gun 1 when gun 1 is nobody's, and a device without a name takes no gun (`rrhk_mice.inc`, host stamps). The rows are inputs only, carried in `arcade_game.c`. **What moves:** the game stamps of the arcade boards
(`arcade_board.h`, `arcade_main.c`, `arcade_saves.c`), none published yet, and the host stamp of the arcade adapter (`rrhk_arcade.c`). A saved memory made before is
kept as it is.

## Every machine on the kit: the mouse's wheel reloads a gun (next release)

A turn of the mouse's wheel is a gun's shot off the screen, the reload of the gun games, on every machine ([HOST_KIT D49](HOST_KIT.md#d49)): with a plain mouse, in a
window or a stretched picture, a clip could not be refilled (Maximum Force, Arthur, 4 December 2026). `rrhk_pointer.c` and `rrhk_events.c`: host stamps only.

## Every machine on the kit: a pad's gyro and touchpad aim a gun or move a mouse (next release)

A DualShock 4's or a DualSense's gyro and touchpad (any pad SDL gives a gyro) aim the guns with the stick and move the mouse of the Amiga, the Atari ST, the X68000 and the
CD-i, and turn the CPS-2 dials; touchpad click is the left button, with two fingers the right one ([HOST_KIT D47](HOST_KIT.md#d47)). Off by default for the gyro.

- **Every machine on the kit moves its host stamp** (one big release: allowed): the new `shell/rrhk_motion.inc`, `rrhk_pointer.c`, `rrhk_events.c`, `rrhk_input.c`,
  `rrhk_main.c`, `rrhk_options.c`, `rrhk_menu.c`, `hostkit.h`, `hostkit_internal.h`, the text catalogue, and the adapters of the computers, the CD-i and the CPS-1. No game or
  build stamp moves; no quick state, no session ABI.
- **F2's Controls tiles** have one more in a gun game (a pistol, the gun page) and in a mouse game whose pad has a gyro or a touchpad (a mouse, the Pointer
  page): before, the gun page was reached there only by turning the pages from a pad page; the main page no longer has a tile for that page (Arthur,
  4 December 2026).
- **Turning F2's pages with Left/Right no longer gets stuck** on the graphics page or the « Wheel and pedals » page: reached that way, they open on
  their title, where Left/Right go on turning; Down, Enter or A go into their rows (Arthur, 4 December 2026). Host stamps of every machine.
- **What a player sees without touching it:** on a pad with a touchpad, a finger on it moves a gun's crosshair or a game's mouse, and pressing it clicks (the touchpad's
  row, on at 5). A pad without a gyro or a touchpad sees nothing new. The gyro waits for its row.
- **The stick as a mouse on the computers** is read as a gun's is (`rrhk_stick_travel`): round instead of each axis on its own, and from nothing at the threshold up to the
  same five counts a frame (it jumped to two at once before): small pushes are slower, full pushes the same.
- **Settings:** `gyro`, `gyro_hold`, `gyro_invert`, `gyro_recentre`, `touchpad`, `full_mode` and `gyro_speed_before` in the pointer section (`[<Console>.Gun]`, the
  same in a mouse game); an earlier release ignores them.

## Every machine on the kit: wheels and pedals, real light guns, players' requests (next release)

A page of F2 sets up a steering wheel, its pedals or a gamepad's triggers; in a two-gun game a gun that reports where it points aims
there; the gun page gains a hidden reticle and the border a camera gun needs ([HOST_KIT D40](HOST_KIT.md#d40), [D41](HOST_KIT.md#d41)).
Three requests of players come with them: a combination already used asks to move it, the quick combinations say how long to hold ([D42](HOST_KIT.md#d42)),
and F10 takes a screenshot ([D43](HOST_KIT.md#d43)). Every host action of a pad takes a combination of buttons, and the longest one held wins ([D44](HOST_KIT.md#d44)).

- **Every published machine moves its host stamp, once** (decided by Arthur on 2 December 2026; Adventure (ScummVM) too, whose stamp lists the
  kit's files although its games are not on the kit: its runtime is not built again): `rrhk_input.c` and its new
  `rrhk_wheel.inc`, the new `rrhk_shot.inc`, `rrhk_options.c`, `game_options.h`, `rrhk_pointer.c`, `rrhk_mice.inc`, `rrhk_events.c`, `rrhk_menu.c`, `rrhk_video.c`, `rrhk_main.c`, `retro_menu.c`,
  the text catalogue and the adapters of the PlayStation, the ColecoVision, the Game Boy and the computers. No published game stamp moves: an export takes the quick upgrade, from the
  paths it already learned.
- **What a player sees without touching it:** the same game. One tile more on F2's Controls page (Wheel and pedals), and on a gun
  page the rows of the border and the shape « Hidden »; the rows Screenshot and Autofire on player 1's pages, and F10, free until then, writes a picture; a control page shows fourteen
  rows instead of fifteen, so that its last line stays in the panel. The buttons of a combination that acted (Start + Select after its second, a quick load) are kept
  from the game until they are up. On the Game Boy, Pause/Menu shows no pad button by default (it was Guide, which opens F2 since 1.9.0); a saved one stays. The bindings, the gamepads, the keyboard and the mouse are read as before.
- **Settings:** new sections `[Wheel.<device>]`, `[<Console>.Wheel]` and `[LightGun]`. `shape=2` is new in the gun sections: an earlier
  release reads it as the cross. `screenshot_key0` to `2`, `screenshot_pad` and `autofire_pad` are new in the options sections. A Pause, Change disc,
  Analog or keypad row on several buttons is a number an earlier release ignores: it keeps its default button. A quick state carries none of it.

## Every machine on the kit: the screenshot as you see it (next release)

F10 now writes the picture the player sees: the game's area of the window, at its size on the screen, with the F3 look (Arthur, G7;
[HOST_KIT D43](HOST_KIT.md#d43)). No menu, notice or reticle is in it. The machine's raw picture, as before, is the fallback when a driver cannot
read its frame back, and the only way in a build with `RRHK_SHOT_RAW`. `rrhk_shot.inc`, `rrhk_video.c` and `hostkit_internal.h` move the **host**
stamp of every machine on the kit.

## Every machine on the kit: light scanlines, and F3 in a new order (next release)

F3 gains **Light scanlines**, the scanlines at a third of their darkness (filter 7); the scanlines of before are named **Strong
scanlines**. F3 now goes: sharp, Scale2x, xBR, light scanlines, strong scanlines, then CRT flat and CRT curved in each style from
the lightest to the strongest (Light, Sharp, Soft, Arcade), then the LCD screen on a handheld (Arthur's order; [VIDEO.md](VIDEO.md#shared-f3-filters),
[HOST_KIT D35](HOST_KIT.md#d35)). Presentation only.

- **Saved settings keep their meaning:** `[<Console>.Video] filter` keeps its numbers; 7 is new, and an earlier export reads it as sharp
  pixels. A CRT look reached with F3 also writes `crt_style`, as the style row does.
- **Stamps:** `scanlines.h`, `scanline_sdl.h`, `display_settings.h`, `retro_menu.h`, `game_options.h`, the shell (`rrhk_events.c`,
  `rrhk_input.c`, `rrhk_main.c`, `rrhk_menu.c`, `rrhk_video.c`, `hostkit_internal.h`) and the game catalogue (`runtime_catalog.inc`)
  move the **host** stamp of every machine on the kit, and the **game** and **build** stamps of Adventure (ScummVM), whose runtime takes
  the kit's `scanlines.h` and `scanline_sdl.h` (measured against the previous branch point: 38 host, 1 game, 1 build).
- **Adventure (ScummVM)** follows with a ninth patch (`0009-retrorecomp-f3-looks.patch`): the same effects and Ctrl+F3 order, the light
  scanlines kept as `rr_scanlines_light`; its runtimes are built again. An adventure exported by an earlier release, sharing the same
  `datas/Retro-Recomp.ini`, shows the light scanlines as strong ones (it does not know the key). Leaving « This game », a shared setting
  that neither the shared file nor the game's own file holds goes back to ScummVM's default, instead of keeping the custom value.

## Every machine on the kit: a lighter CRT style (next release)

The CRT style row gains **Light**, beside Soft, Sharp and Arcade, for CRT flat and CRT curved: shallow gaps between the lines, a faint mask,
hardly any darkening toward the edges, almost the brightness of the plain picture (a player's request; [HOST_KIT D35](HOST_KIT.md#d35),
[VIDEO.md](VIDEO.md#crt-and-lcd-looks)). Presentation only, on the graphics card and without it.

- **Nothing moves for a player who does not choose it:** the defaults are the same (arcade boards Arcade, the rest Soft) and the pictures of the
  three first styles do not move (144 compared before and after, D35). `[<Console>.Video] crt_style` keeps its numbers; 3 is new. A 1.12.1 export that reads
  3 shows its machine's default style.
- **Adventure (ScummVM)** has the style too: a seventh patch (`0007-retrorecomp-crt-light.patch`); its runtimes are built again.
- **Stamps:** `scanlines.h`, `scanline_sdl.h`, `hostkit.h`, `rrhk_crts.inc`, `rrhk_options.c` and `rrhk_video.c` move the **host** stamp of every
  machine on the kit. The patch moves the **game** stamp of Adventure (ScummVM) only. No build stamp moves.

## Master System and Game Gear: the runtime saves and loads a state at a path it is given (next release)

`native/gamestate.h` gains `smsrecomp_request_state_file(path, load)`: the same quick save or load, at the same instruction boundary and
with the same checks, but of a file the caller names, written through a temporary file beside it. The Master System and Game Gear
adapter uses it for « Resume last session », so that the F8 file is never set aside, even for an instant (the host kit's `.hold` helpers
go; a file a 1.12.x crash left held is still recovered once). Nothing of the F8 key, the quick state file or its format moves.

- **Stamps:** `gamestate.h` and `gamestate.inc` are game inputs, so the **game** stamp moves for the Master System and Game Gear, and also
  for the machines that include `gamestate.h` (the MSX, MSX2, MSX2+, ZX Spectrum, SG-1000, ColecoVision, Amstrad CPC and Game Boy Advance), whose
  runtimes do not call the new function. No host stamp and no build stamp moves. Measured against the previous head with `role_stamps`.
- **What a game does:** nothing changes. A request through the old function behaves as before, byte for byte; the quick state's format and
  schema are the same.

## Every machine on the kit: the adapters' own words join the catalogue (next release)

Small debts kept since November so that no host stamp moved, paid with the section above, whose host stamps move anyway ([HOST_KIT](HOST_KIT.md), section 8):

- **The words of the on-screen keypad, the CPC's sound row, the MSX's sprite row and the Amiga's plates and rows** are in `assets/locales` and the game
  catalogue. `native/hostkit/adapters/rrhk_text.h`, its group and its test are gone; so is the Amiga's own table, the third copy of the lookup. What a
  player reads does not change, except two ColecoVision help lines: the keypad's names the button or combination bound to it (it said « Gamepad Y » even
  when the row had been moved), and player 2's line no longer names one.
- **Two fields of `RrhkMachine` that nothing read** (`bindings_clearable`, `trigger_buttons`) are gone.
- **One diagnostic tag**, `[host]` (a Game Boy line said `[SDL]`).
- **Gun and wheel pages only where they belong** ([HOST_KIT D46](HOST_KIT.md#d46)): the PlayStation's gun games gain the gun page, an arcade gun set keeps its DIP page beside it, and the
  « Wheel and pedals » tile shows only in a game driven with a wheel.
- **Alt+Enter** enters and leaves the fullscreen ([HOST_KIT D45](HOST_KIT.md#d45)); the new key `fullscreen_mode` is ignored by an earlier release.
- **The twelve points of the review** of the wheels, guns, screenshot and combinations (3 December 2026), on the host side only: a wheel's buttons are never Start, Select, L3, R3
  or Guide of their own, pedals plugged again are found again, the border of a camera gun shows only while a gun aims, a late Pause never opens over the F2 tiles, and smaller ones
  ([HOST_KIT D40](HOST_KIT.md#d40), [D41](HOST_KIT.md#d41), [D43](HOST_KIT.md#d43), [D44](HOST_KIT.md#d44)). No saved setting changes.
- **In a match, one controller per player, the pad of a seat that has no gun plays again** (the second player of « a gun and a pad », 1.11.0 to 1.12.1): its stick and its A went to a
  gun nobody read ([HOST_KIT D37](HOST_KIT.md#d37)).
- **The arcade boards' gun sets read player 2's pad** (its coin, its joystick, the buttons a gun does not have), alone and in a match, and their report says their guns, so the lobby offers
  « two guns » as for the consoles. A converted set is converted again to have both.
- **A third gun, alone** ([HOST_KIT D37](HOST_KIT.md#d37)): pad 3 aims the third gun of Laser Ghost (System 18). A match carries two.
- **What moves:** every host stamp, with the section above, and the **game stamp of the ColecoVision, the CPC, the MSX, MSX2 and MSX2+**, whose build modules staged
  `rrhk_text.h`, and the Neo Geo's (its controls check, `neogeo_controls_checks.c`, is one of its inputs; no game code of it changes). No quick state and no saved setting changes.

## The computers: a key of the machine on a control of the pad (next release)

F2's gamepad page of a computer says what each control presses, and a key of the machine's keyboard can take the joystick's place; six controls « Key 1 » to « Key 6 » are added
([HOST_KIT D48](HOST_KIT.md#d48), [CONTROLS](CONTROLS.md#a-key-of-the-computer-on-the-pad)).

- **What moves:** every **host** stamp, with the sections above (the shell and the text catalogue), and the X68000's **game** stamp: its frontend, `reference_host.c`, reads the keys. No build stamp. The X68000's liveness
  record came in the same branch: one line of the docstring of `delivery_evidence.py` says so, which moves the **game** stamp of every machine but Adventure (ScummVM); all of those
  published have already moved in this release.
- **What a player sees without touching it:** the same game. Without a chosen key the machine is given the same inputs, frame for frame: 200,000 pseudo-random frames of pads, keys, focus, menus and
  sessions gave the same inputs before and after, on the Spectrum, the CPC, the MSX, the Amiga and the ST; the X68000 has its own checks.
- **Settings:** a new file, `pad-keys.cfg`, in the game's folder of `datas`, only once a key was chosen. The new controls come after the old ones in the bindings (`p0_key<n>`, `p0_pad<n>`):
  every saved binding of 1.12.1 is where it was. An earlier release ignores both. A quick state carries none of it.
- **Multiplayer:** no change of the session's ABI. Two options more on a computer, `padkeys1` and `padkeys2` ([HOST_KIT D48](HOST_KIT.md#d48)).
  Shown on Manic Miner, two copies with two different files, rollback, a save, a load and a restart: equal digests; they part when each seat keeps its own map. The digests hold the
  keyboard's matrix, so this shows that the maps are equal, not that the game reads the key: the virtual pad on the game's own picture shows that.
- **Found on the way:** the keypad's `(` and `)` of the Amiga and of the Atari ST are read from a PC keyboard that has them.

## Every machine on the kit: this game's own settings, switched in the game (next release)

The F2 Options page starts with « Settings: Shared / This game »: the same choice as the front-end's and Compiled Games' « Custom settings », made in the game
([HOST_KIT D36](HOST_KIT.md#d36), amended 3 December 2026).

- **What moves:** every **host** stamp (the shell, `rrhk_profile_switch.inc`, the text catalogue). The computers' adapter (`rrhk_computer.inc`, host role) keeps the keyboard's owner when
  the settings are read again. No game or build stamp of the machines on the kit. Adventure (ScummVM) follows in its own patches, with its own stamp.
- **One state:** the key `enabled` (1 or 0) of the profile's header `[Retro-Recomp.Profile]`. The game, the front-end, Compiled Games and `RetroRecomp.py profile` all read and write it.
  A profile made by converter 1.12.1 has no such key: its tick in `compiled-games.json` stands for it, and the first start from the front-end writes the key. The tick is still written for
  converter 1.12.1, and never read once the header has the key.
- **What a player sees without touching it:** the same game. A game started by double-click or by its Linux launcher now follows its own switch: on, it reads
  `datas/profiles/<executable>.ini`; off or absent, the console's `datas/Retro-Recomp.ini`, as before.
- **Switched on:** a profile that does not exist yet is made in the game, as the converter makes it: the console's settings without the base-only keys, under the header. Unit for unit the same
  body, checked on four base files (CRLF with comments and emptied sections, LF, empty, UTF-16). **Switched off:** `enabled=0`, the console's values back at once, the profile kept.
  A value the game reads at power-on (DIP switches) follows at the next restart, as when it is changed by hand.
- **Multiplayer:** no row in a match, and no profile read there, as before. No change of the session's ABI. Quick states are unchanged.
- **A game of 1.12.1 beside it:** unchanged; it reads only the variable, which the front-end sets from the header.

## Adventure (ScummVM): this game's own settings, switched in the game (next release)

The Retro-Recomp page of the in-game options starts with « Settings: Shared / This game » (patch `0008-retrorecomp-settings-switch-row.patch`; the work is in
patch `0005`): the same choice as the front-end's and Compiled Games' « Custom settings », with the same header key as the other machines
([HOST_KIT D36](HOST_KIT.md#d36), amended 3 December 2026).

- **What moves:** ScummVM's own game and build stamps only (patches 0005 and 0008, and the two excerpts of the host kit that the runtime's identity now counts).
  Every adventure executable is rebuilt at the next conversion, as with any patch change.
- **Same state as everywhere:** `enabled` of the profile's header `[Retro-Recomp.Profile]`. A game started by double-click or by its Linux launcher, without the variable, looks for
  `datas/profiles/<executable name without .exe>.ini` and uses it when it says `enabled=1`; the variable, when set, still wins; `RETRO_RECOMP_SETTINGS_SHARED` (a launch that asks for the
  console's settings) keeps the base file. The name goes through the host kit's own test, the same function as before.
- **Switched on:** the values in use go to the base file's `[Adventure]` section, the profile is made from it when there is none (the host kit's own first copy, cut from its source
  at build time like the name test: the same bytes as the converter's copy, checked on the four base files of the kit's tests), `enabled=1` is written, the profile's values take the place of the shared
  ones and the game's own lines of those keys are noted as at a profile start. **Switched off:** `enabled=0`, the profile kept, the base file's values back. Both apply the values at once (full screen,
  scaling, aspect, picture effect, CRT, volumes) and close the options with a notice; a key the profile lacks stays until the next start. No row is active in a multiplayer session, or when the name is refused.

## Every machine on the kit: tools to time a game (next release)

For the timed passes before the release; nothing a player sees or runs ([HOST_KIT.md](HOST_KIT.md#24b-timing-a-game-the-report-and-a-played-scene)). The timing report
(`RETRORECOMP_TIMING_REPORT`) now gives the main thread's CPU time on Windows too, without the pacing's spin, and the spread of the frames'
work (median, 95th and 99th percentiles, longest, frames over the machine's period). A hidden-window test run can play a script of the controls
(`RETRORECOMP_HOST_TEST_INPUT`) instead of the attract mode. Without these variables, a game does one false test more each time
it reads a player's pad or sticks, and one more each frame: not timed, and no work else.

**Stamps:** the host stamp of every machine on the kit (`rrhk_timing.c`, `rrhk_input.c`, `rrhk_main.c`, `hostkit_internal.h`, the new `rrhk_script.inc`); no game or
build stamp. Quick states and preferences are unchanged.

## Neo Geo: the sound of Street Hoop and Blazing Star in enhanced mode (next release)

**What changes (enhanced mode only).** Enhanced mode doubles the 68000 clock, so the code between two writes of the sound command takes
half the time the Z80 sound driver was written for. In Street Hoop the pair 22, 2 came 38 us apart instead of 75 (original clock): the
driver never answered (no 0xFE reply), and the game stopped sending sound for the rest of the run (1.8.0 report 18, « no game
sound »). Blazing Star lost its music the same way: its commands 7 and 47 came 1.7 ms apart instead of 3.4, the Z80 never replied to 7,
and the attract was silent from about frame 1,200. When a command follows another of the same frame by less than 12 ms (code between
the writes, not a wait for the frame), the engine first runs the Z80 and the YM2610 until the command is twice as far from the previous
one as the 68000 left it, counted on the Z80's own clock from the previous delivery, so a whole burst keeps the spacing it has at the
original clock (`rr_ng_sound_write_hook`, in `retrorecomp/neogeo_enhanced_sound.py`, our patch of the engine copy). The history is
cleared at the start of each frame: a state, a rollback and a replay see the same, and the clocks it moves are already part of the saved
state. **Nothing changes at the original clock**: the standard audio of the six games below is byte-identical to the build before, and
native and reference agree in both modes.

**What it measured** (headless, 3,600 frames of attract from the same seed, non-zero samples of the PCM; the sound the engine produces,
not what a player hears on a device):

| Game | standard before = after | enhanced before | enhanced after |
|---|---|---|---|
| Street Hoop | 4,735,971 | 863,408 (silent from frame ~1,200) | 4,666,536 |
| Blazing Star | 5,762,966 | 792,143 (silent from frame ~1,200) | 6,041,291 |
| Metal Slug 3 | 4,700,560 | 4,739,752 | 4,739,780 |
| Garou: Mark of the Wolves | 5,366,667 | 5,655,202 | 5,655,227 |
| Samurai Shodown | 6,052,830 | 6,295,881 | 6,295,887 |
| Puzzle De Pon! | 5,950,273 | 6,104,420 | 6,104,413 |

Metal Slug 3, Garou, Samurai Shodown and Puzzle De Pon! already sounded in enhanced mode: the rule moves their audio by a few tens of
samples at most (a burst of commands at boot gets its original spacing), nothing else. Six games, one run each: another game with a
sound driver that is slower to answer could still meet a gap the rule does not model.

**Where it lives.** `neogeo_build.py` stages the Geolith engine for every machine that builds on it, and its text is in the stamps of
thirteen machines. So the patch is not in that file: `retrorecomp/neogeo_enhanced_sound.py` (Neo Geo only) wraps
`neogeo_build.prepare_project` from `neogeo_conversion`, as that module already names its steps without editing `neogeo_build`.
The stamp guard (`.build/stamp-guard/stamps.py`) shows `ng` / `game` as the only stamp that moves, with this change and the message
below.

**What moves:** the Neo Geo game stamp only; no host file, no other console. **Quick states:** a game stamp that moves refuses the
states of the earlier build cleanly (no compatibility key is written); the saved state itself gets no new field.

## Neo Geo: the message for a dump that differs from the catalogue's (next release)

Report 31 (Fight Fever). `fightfev.zip` is a merged archive whose `060-s1.s1` has CRC `7f012104`, not the catalogue's `d62a72e9`; the
converter read it as the clone and asked for « a separate fightfev.zip parent » although the archive was the parent. It now says a
component is in the archive with another CRC (another dump, or a damaged file) and that another dump is needed; when a parent really is
missing it says to put it in the same folder as the clone. The refusal itself is unchanged: no game starts to convert that did not.

**What moves:** the Neo Geo game stamp only (`neogeo.py`); no host file, no other console. Quick states: not concerned.

## Mega Drive: Rolling Thunder 2's status bar, and saves on a serial EEPROM (next release)

**What changes, the picture.** The video chip ignores some bits of its table registers, and how many depends on the width: in 40 columns bits 0-1 of register 3
(the window) and bit 0 of register 5 (the sprites), in 32 columns bit 0 of register 3. The pinned engine kept one bit more of each.
Rolling Thunder 2 writes `$36` in register 3 in 40 columns: its status bar, in the window at `$D000`, was read `$800` too high and did not show (GitHub
issue 9). MAME 0.289 shows the bar; MAME's and Genesis Plus GX's sources have the chip's rule (`megadrive_video.table_bases`, our patch of the engine copy).

**What changes, the saves.** The engine counts its master clocks in 32 bits, which turn over after 80 seconds of play. A cartridge with a serial EEPROM
got that count as its time and ignores a time that goes back: **from then on a write never ended**, the save was lost and the chip answered nothing more.
It now gets the time nearest to its last one (`megadrive_cart.CLOCK`). It concerns the cartridges the converter knows as `T-12046`, `T-12053`, `T-81033`, `T-081326`
and `T-81406` (Mega Man: The Wily Wars, NBA Jam, NBA Jam Tournament Edition and Blockbuster World Video Game Championship II among the dumps at hand).
A cartridge with battery RAM is not concerned.

**What it measured** (real conversions, played by script, headless):

| Game | Before | After |
|---|---|---|
| Rolling Thunder 2 (European ROM), frames 2,000 to 3,600 | no status bar, native and interpreted alike | the status bar, native and interpreted alike |
| NBA Jam (USA), one match with initials entered | the record's first write never ends (629 s into the run with a blank save, 644 s with a formatted one), the screen stays black (21,000 frames watched), the record is lost | its 64 writes are done in 22 frames, the records and the demonstration follow, a fresh process reads the save back and shows a record for the initials |

The other EEPROM games were not played. Eighteen other cartridges were watched in MAME for the window's bits: none uses the ignored ones. Four games keep the
ignored bit of the sprite table for a few seconds (Growl, Bonanza Bros., Arrow Flash, Chase H.Q. II); whether their picture changes was not looked at.

**What moves:** the Mega Drive game stamp only; no host file, no other published console (the Sega 32X, in development, takes the same text).
**Quick states and saves:** the states of 1.12.1 stay valid: no file of the quick-state key differs from that release's. With NBA Jam a state of the old game taken
in mid-match, and one taken on the black screen, load in the new one and go on (the chip is freed at the next frame). An `.rrsram` file of the old game is accepted as it is.
What the old game failed to write is not in it.

## Nintendo 64: a CPU speed row (next release)

A « CPU speed: Normal / x2 / x4 » row on F2's options page of the Nintendo 64 ([NINTENDO_64.md](NINTENDO_64.md), section 4), Normal by
default. It moves the Nintendo 64's **game** and **host** stamps and no other machine's (the row's words are in the adapter, so no catalogue
changes); its exports are converted again in full, and the quick states of an older export are refused. At Normal, a game's run is the same as before.

## Nintendo 64: the C buttons, L and R reach the game (next release)

A player's report (4 December 2026): « only C-Left seems to register », on the keyboard and on pads. Since 1.7.6 the game read **C-Left as
L, C-Right as R, and nothing for C-Up, C-Down and the N64's own L and R**, whatever the bindings: the session hands the core its pad in the
core's « Independent C-button Controls » table and never turned that option on, so the core read the other table. It is on now
(`n64_session.cpp`). The F2 bindings did not change and were never the fault.

**Checked** on Super Mario 64 (PAL), each button pressed alone, the pad word the game itself reads from the controller: before, L 0, R 0,
C-Up 0, C-Down 0, C-Left 0x0020 (L), C-Right 0x0010 (R); with the option, L 0x0020, R 0x0010, C-Up 0x0008, C-Down 0x0004, C-Left 0x0002,
C-Right 0x0001, the N64's own values; A, B, Z, Start and the d-pad as before. `tests/test_n64_native.py` checks that the session's pad bits
are the pinned core's table for that option and that the session turns it on. The host kit's own check (`tools/n64_sticks_selftest.py`)
already showed that the right stick and the keys set the right bits.

**What moves:** the Nintendo 64 game stamp (it moves in this release anyway). A conversion's scripted routes that press the C buttons, L or
R now press them for real, so their traces change. Exports of 1.7.6 to 1.12.1 keep the fault until they are converted again.

## Nintendo 64: a field lasts the console's Count (next release)

The core gave a VI field the VI's clock over the refresh rate in Count ticks, as if Count ran at the VI's clock: 992,836 on PAL and 811,092
on NTSC, where the console's Count, at 46,875,000 a second in every region, gives 937,122 and 781,110 (our patch on the pinned core,
[NINTENDO_64.md](NINTENDO_64.md), section 2). A game that times itself by Count ran ahead of its pictures and sound.

- **What changes in a game:** Perfect Dark (PAL) counts 100, 120 and 400 a second where it counted 105.8, 127.1 and 423.5, and its opening
  scene lasts 3,205 fields where it lasted 3,027; GoldenEye's clock moves the same way. Games that count fields (Super Mario 64, Ocarina of
  Time, Banjo-Kazooie, Mario Kart 64, Star Fox 64 in the panel) keep their pace, not their exact frames: Super Mario 64's main route
  shows the same scenes in the same order, some animations a few fields apart (684 of 3,600 pictures differ) and 0.3 % fewer sound samples.
- **What it costs:** a field gives the CPU 5.6 % less work at Normal, as on the console: CPU-heavy scenes show a few fewer pictures
  (GoldenEye's Dam 30.1 pictures a second where it showed 31.4). The CPU speed row more than makes up for it.
- **A correction, against independent figures:** with the VI registers every game writes (libdragon's presets: PAL 313 lines of 3,178 VI
  clocks with its leap line, NTSC 263 lines of 3,094) and ares' timing (Count at 46,875,000 a second, the VI clock 49,656,530 or 48,681,818),
  a console's field lasts 938,999 Count ticks on PAL and 783,521 on NTSC. The core gave 992,836 and 811,092 (+5.7 % and +3.5 %); it now
  gives 937,122 and 781,110 (-0.2 % and -0.3 %: the core times a field as 1/50 or 1/60 s, the console's are 1/49.92 and 1/59.83). The CPU's
  cycles a field move the same way. The sound's rate does not move: the DAC runs at the VI clock over the game's rate in both builds, as in
  ares. In steady play Super Mario 64 (the PAL cartridge, NSMP) now gives 882.3 samples a field at 44,100 Hz, where 44,100 over 50 fields
  is 882 (884.0 before).
- **Not shown:** no capture from a console; the figures are ares' and libdragon's, and the games' own clocks.

**What moves:** the Nintendo 64 game stamp (`n64_core.py`; it moves in this release anyway). Its exports are converted again; its quick states of
an earlier build are refused cleanly. No other machine.

## Sony PlayStation: the routes of a conversion run side by side (next release)

The reference routes (the observing build), then the routes of the native game, run as many at a time as the conversion's core budget and
the free memory allow (128 MB counted per run, 77 MB measured at most). A phase still waits for its last route; the results are kept, judged
and written in route order; a conversion given one core makes the same runs one after the other, as before. The quick level plays a single
route, so nothing changes there; from the standard level the two phases last about as long as their longest route, not as their sum.

**Checked** on 3 December 2026, with an emptied library and build folder each time: Strider (standard, 2 routes) converted by the code before
this change, by this code one route at a time, and side by side; Ape Escape (extended, 3 routes) one at a time and side by side, up to
3 games running together. The routes' traces, the observers' records, the lists of interpreted instructions, the generated sources, `game.exe`,
the published executable (byte for byte) and the conversion report outside its times and its receipt are the same. The PC was not quiet: no time is claimed.

**Stamps:** the PlayStation game stamp (`psx_conversion.py`); no host file, no other machine. The executable itself does not change.

## Sony PlayStation: two test options of a game, `--tty` and `--vram` (next release)

A delivered PlayStation game takes `--tty FILE` (what a program prints through the BIOS's `std_out_putchar`, B3Dh) and `--vram FILE
[--vram-at FRAME]` (the console's VRAM, 1 MiB), both off unless asked: a test program converted like a game (ps1-tests, AmiDog's
tests) is read with them, natively and on its observing build ([PLAYSTATION.md](PLAYSTATION.md#3-what-a-conversion-checks-and-what-it-does-not-claim)).
Off, the game runs as before: the interpreter tests one pointer that stays NULL at each instruction it runs, and a native step at A0h or
B0h tests the same pointer.

**Stamps:** the PlayStation game stamp (`psx_beetle.py`'s anchored change of cpu.c, `psx_native.py`, `psx_main.c`, `psx_session.c` and
`.h`); no host-kit file, no other machine. Exports of 1.12.1 and before are rebuilt at their next conversion, as for any stamp move;
nothing changes for the player.

## Game Boy Advance: every part of a conversion has its phase name (next release)

The report's `timings` booked most of a Game Boy Advance conversion as `other`: the routes run in pool threads, whose phases the recorder ignores, and
the player's build had no phase. The native runs, the interpreter's replay, the packed replays, the configures and the player's build now have
their names, opened in the thread that converts. Nothing else changes: the same runs in the same order.

**Checked** on 3 December 2026: Zapper and Zoids Legacy converted at 900 frames by the code before this change and by this code, with emptied
libraries and no compiled-code cache: the published executables are the same byte for byte, and every check matches its reference. `other` goes from
89 % and 56 % of the conversion to under 1 % on both. The PC was not quiet: shares only, no time is claimed.

**Stamps:** the Game Boy Advance game stamp (`gba_build.py`, `gba_conversion.py`); no host file, no other machine. The executable itself does not change.

## Game Boy Advance: the interpreter replay no longer asks the environment at every instruction (next release)

The interpreter's reference replay is most of a Game Boy Advance conversion (86 % on Zapper, 72 % on Zoids Legacy, 3 December 2026, PC not quiet: shares only).
The engine called `getenv` once per interpreted instruction for a switch no run of ours sets; one anchored patch reads it once ([UPSTREAMS.md](UPSTREAMS.md)).

**Checked:** Zapper, boot replay of 600 frames: 38,536,608 `getenv` calls before, 88 after, with the same 38,536,521 interpreted instructions. Its six runs of a
900-frame conversion (native and reference) end in the same state with the patch and without it: cycles, memory, CPU registers, sound and picture. No time is claimed before a quiet PC.

**What moves:** the Game Boy Advance game stamp only (`gba_patches.py`; it moves in this release anyway). The executable of every game changes (the engine is in it); what
it does is the same unless somebody sets `GBARECOMP_STRICT_STATIC` while it runs. The patches of the recompiler do not change, nor the shared paths (`PATH_REVISION`).
## Philips CD-i and Mega-CD: the disc inside the game is compressed (next release)

The disc pack these two machines share (`disc_pack`) has a version 2: the same sectors, cut in blocks of eight, each compressed on its own (the data with zstd, raw Mode 1 sectors without the 304 bytes that follow from their data, the CD audio in FLAC) and checked by its own CRC-32 when a game
decodes it. A block that does not get smaller is held as it is. Version 1 (the sectors as they are) is still written when the converter's Python has not the pinned zstd, still read by the games, and by the cover
change. The PlayStation and the PC Engine CD have formats of their own: theirs do not change.

The pack alone (no game) of eight discs of the maintainer's, 3 December 2026, MB, one column a step:

| Disc | Sectors | zstd | + CD audio in FLAC | + Mode 1 data alone |
|---|---:|---:|---:|---:|
| Hotel Mario (CD-i) | 367.2 | 131.9 | 131.9 | 131.9 |
| Zelda's Adventure (CD-i) | 517.2 | 201.7 | 201.7 | 201.7 |
| Burn:Cycle (CD-i, CUE) | 730.4 | 511.4 | 511.4 | 511.4 |
| Lemmings (CD-i) | 136.9 | 37.4 | 37.4 | 37.4 |
| Sonic CD (Mega-CD) | 601.3 | 474.6 | 357.1 | 340.0 |
| Final Fight CD (Mega-CD) | 448.1 | 384.4 | 259.0 | 257.4 |
| Batman Returns (Mega-CD, Europe, CUE) | 527.1 | 472.6 | 315.3 | 313.7 |
| Sewer Shark (Mega-CD) | 488.4 | 342.0 | 342.0 | 273.3 |

**Checked:** every sector of each of these packs, read by the games' own reader, has the SHA-256 of the raw disc's; the same disc gives the same file twice, with one thread or five. Lemmings and Final
Fight CD converted from start to end; the same program with the raw pack and with the compressed one gives the same digests in a two-seat match on the rollback tier (3,000 frames, 30 ms, 2 % of
packets lost, the match's state saved and loaded back). A damaged block of each kind and a cut file: the game says so and stops, or goes on with the sector unreadable, never a crash. The PC
was not quiet: no time is claimed; what a block costs a frame is in the quiet-PC list.

**Panel, 4 December 2026:** six discs converted from start to end twice in one folder, at the Standard level, the raw pack then the compressed one: Hotel Mario,
Zelda's Adventure and Burn:Cycle (CUE) on the CD-i, Sonic CD, Final Fight CD and Batman Returns (Europe, CUE) on the Mega-CD. Every sector of the six games, read
by the game's own reader, is equal; the two reports differ only by the pack's own fields and the digest of the game that holds it, and the work folders by the
pack, that game and the build tools' caches. The games, MB, raw then compressed: Hotel Mario 386.6 / 151.3, Zelda's Adventure 536.3 / 220.8, Burn:Cycle
748.7 / 529.7, Sonic CD 612.5 / 351.1, Final Fight CD 461.5 / 270.8, Batman Returns 541.7 / 328.3.

**Stamps:** the game stamps of the Philips CD-i and of the Mega-CD, which no release offers yet (`disc_pack.py`, `disc_pack.c`, the two decoders of the pinned libchdr, the encoder built around libFLAC 1.4.3); the zstd release, the level and the
size of a block are constants of `disc_pack.py`, so a change of one moves these stamps. No other machine's stamp. Quick states and saves are not concerned: the identity of a state is the machine's, not the pack's.

## Super Nintendo: the MSU-1, with the player's own pack (next release)

A Super Nintendo game plays the MSU-1 music and data of the player's own pack ([SNES.md](SNES.md#msu-1-the-players-own-pack)).

- **The Super Nintendo's game and host stamps move, no other machine's.** The feature is game code, so every Super Nintendo export is
  rebuilt once, with or without a pack. Without a pack the chip answers nothing and the game is as before.
- **Quick states of a Super Nintendo game made before are refused cleanly** (the state holds 64 more bytes). Battery saves are kept.
- **The variable `SNESRECOMP_MSU1`** of the pinned engine, which earlier exports still read although it was never supported, has no
  effect any more.
- A game that is up to date gets its pack too: run its conversion again with the pack beside the ROM, and only the files are placed.

## PC Engine: a patch made for the dump without its copier header (next release)

A HuCard dump with a 512-byte copier header now gives the patch code the cartridge as patch authors keep it: the file
without the header, in the dump's own bit order (`pce_rom.HuCard.data`). A checked patch made for the No-Intro file then
applies to a headered dump too. Converting a dump is unchanged; the PC Engine and PC Engine CD game stamps move, since `pce_rom.py` is in both.

## PC Engine and PC Engine CD: more of a conversion runs side by side (next release)

The routes on the reference and on the native build, the CD's exploration styles (fixed at two at a time before), the replays of the published executable, and the quick state and
Backup RAM checks now run side by side within the conversion's core budget (`retrorecomp/core_budget.py`) and the free memory. One run is counted as 64 MB, or 128 MB when it captures its code;
the peaks measured are 30 MB and 72 MB. A route whose capture does not fit the ordinary format sends the routes after it to the larger one, as before, so the result does not depend on how many run
at once. The report has one time, `state_and_backup_checks`, instead of `state_checks` and `backup_checks`.

Results are the same. Blazing Lazers and Akumajou Dracula X - Chi no Rondo were converted from an empty library at the extended level, before and after, at the same folder path: the published
executables are byte-identical, and so are the traces, captures, quick states and generated modules; the reports differ only in their times, dates and stamps. The two conversions took 11 min 7 s
then 9 min 23 s, and 24 min 56 s then 13 min 2 s, on a PC that was not kept quiet: an indication, not a measure.

Only the game stamps of the PC Engine and the PC Engine CD move: their exports are offered a reconversion, which gives the same game.

## Super Nintendo: two header rules (next release)

- **Batman: Revenge of the Joker** (prototype) stopped with « the picture never changed during the route », reported by the owner on
  1.11.2. It is a LoROM cartridge whose only title block sits at `$FFC0`: it was run as HiROM. The rule is narrow
  (`snes_rom.lorom_with_high_title`); no other of the 1,343 dumps checked matches it.
- A title padded with `$FF` bytes is read (the Mega Man 4 port with an MSU-1 was refused at its header); no other of the
  1,360 dumps checked changes.

**What moves:** the Super Nintendo game stamp only.

## Nintendo 64: a half-emptied core folder is made again (next release)

The converter keeps the adapted Mupen64Plus-Next tree in its build folder and trusted a small marker beside it. A cleaner that emptied the tree and left
the marker broke every Nintendo 64 conversion (30 November 2026: `n64_exec.h` missing). The tree's file list, with sizes, is now kept beside it (`files.json`)
and checked before the tree is used again; a missing or shortened file makes it again. Nothing changes in a game.

**What moves:** the Nintendo 64 game stamp only (`n64_core.py`).

## PlayStation and Nintendo 64: the renderer's picture converted a word at a time (next release)

`rr_vk_host_picture` (`native/libretro_vulkan_host.c`) turns the bytes read back from the GPU into the host's picture. It built each pixel from three bytes; it
now masks or swaps one 32-bit word, two plain loops the compiler can vectorise. The values are the same: `tests/test_vulkan_picture.py` compiles the
function alone and compares it with the byte rule on both byte orders, odd sizes and an unaligned source. The gain is not measured yet.

**What moves:** the PlayStation and Nintendo 64 game stamps. The file is in the Nintendo 64's quick-state key (an earlier build's states are refused cleanly), not in the
PlayStation's.

## Nintendo 64: the game records what its interpreter ran (F12) (next release)

Until now a Nintendo 64 game recorded nothing from play: F12's row said « Fallback hints unavailable » and what a player met outside the conversion's routes
stayed on the interpreter at every conversion. The exported game now starts the common recorder (kind 25, already reserved: neither the shared
header nor the shared recorder changes) and, on a normal exit, writes the straight runs of code its interpreter started, the most run first
([RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md)). The next conversion makes guarded native blocks of them, checked by the same replays against a fresh reference as
before; they are not written into the library's observations and never shared. A conversion's own headless runs record nothing, and in a match only the host's game does.

**What it measured** (Perfect Dark PAL, one scripted session of 4,800 frames: the menus, then the first mission; the conversion's routes stay in the menus; headless):

| | Interpreted VR4300 instructions | Native blocks | Executable before its compression | Trace against the pure interpreter |
|---|---|---|---|---|
| Converted without a record | 90,826,143 (5.688 %) | 8,269 | 44.5 MB | equal on the 4,800 frames, recorder off or on |
| Converted with that session's record (796,512 bytes, 13,089 runs) | 610,891 (0.038 %) | 21,358 | 50.0 MB | equal on the 4,800 frames |

Native code, and nothing else: the machine's fidelity and the latency are the same, and no host cost was measured (recording adds work where the interpreter runs).
It was the session that had been recorded; another one in the same mission meets other code. One game was converted twice.

**What it also changes:** the report carries the record's fingerprint, without which a batch writes no export receipt: an N64 export could never be read as
current; from this release it can.

**What moves:** the Nintendo 64 game stamp only. Its quick states of an earlier build are refused cleanly.

## Nintendo 64: a fetch from an unmapped page is no longer counted as a guard miss (next release)

GoldenEye 007 reported 494,307 guard misses on its main route, « a block's words were not the live ones ». Every one of them was a fetch at an address of
TLB-mapped code whose page the TLB did not map at that moment: the game pages its code in, the console takes a TLB exception there, and so does the
core's interpreter. No code differed and no block could have run. They now have their own class in the report (`tlb_unmapped`), still counted as interpreted,
and are not guard misses. GoldenEye's guard misses are 0 in the run below and on its two routes; F-Zero X, Banjo-Tooie, Majora's Mask and Ocarina of Time run KSEG0 code: theirs were not
looked at again.

| GoldenEye 007 (PAL), main route script, 4,800 frames, headless | Interpreted | Guard misses | Trace against the pure interpreter |
|---|---|---|---|
| Converted without a record, as before | 26,620,052 (1.863 %) | 844,774 | equal |
| Converted with that session's F12 record (12,534 records), and the new class | 984,205 (0.069 %), of which unmapped fetches 581,922 | 0 | equal |

**What moves:** the Nintendo 64 game stamp only, with the sections above.

## Nintendo 64: a route whose picture stopped is recorded (next release)

The warning about a game whose every test route is still or black (`route_verdict.py`) reads `last_picture_change_frame`, which a Nintendo 64 report did not
have. The trace's picture cannot give it: the video interface's dither noise changes it every field, a stuck game's too. The headless player also hashes the frame
buffer the VI shows, before that noise, and the report keeps the earlier of the two. Checked headless over 2,400 fields with the cached interpreter: the four games tried move to the
end (2,399 or 2,400); a copy of Super Mario 64 damaged on purpose, stuck on its picture, says 113 where the trace says 2,400; a black one is black. Nothing
changes in play: only a run that writes its evidence hashes it.

**What moves:** the Nintendo 64 game stamp only, with the sections above.

## Every machine: a complete path base is kept as its archive (next release)

The converter's own storage, no export concerned and **no stamp moved** (`kept_base.py` is an interface module). A complete base that is downloaded is no longer
unpacked: the archive stays as it is and is read in place (base 30: 209 MiB for one file, instead of 1,002 MiB in 6,515). Same archive, same service, same differences, same paths for a game.

- **The release before, on the same folder**: it does not know `base/v2/`. It uses the program's copy beside it, or downloads a base again, and removes nothing of this one. `tests/test_kept_base.py` runs
  the 1.12.1 tag's own code on the folder, then this version again.
- **A process that dies**: the same tests end the update just before each of its changes on the disk, in turn, for a complete base over an unpacked one, over a kept one, and for a difference: the earlier base or the new one is in use, whole. A
  power cut itself was not simulated.
- **An unpacked base of an earlier release** stays in use and takes its differences until the next complete base or the next program copy.
- **The system's proxy** (the manual one, or the `*_PROXY` variables) is read at each request of the converter instead of once when it opens: a VPN or a proxy program started afterwards is followed. Windows' automatic
  proxy (a setup script, WPAD) still is not.
- **No room**: the window, the batch and the command line say what is needed and what is free, before the download.
- **A line that cuts** (a player in Hong Kong, 3 December 2026; the cause at that player's is not established): the complete base goes on where it stopped, and the difference, a GET, is tried again. The message names the host that
  failed: the service, or GitHub's, where the complete base is. Before, any failure there said that the Retro-Recomp server could not be reached, and a difference cut in the middle could read as a file that had not passed its checks.
- **Command line**: `--json` is schema 2 (`sync` and `doctor` say how the base is kept; [COMMAND_LINE.md](COMMAND_LINE.md)).
- The time was not measured on a quiet PC (2 December, busy PC, three rounds: 22 s of writing files against about 3 s).

## Every machine: the damaged quick states may be refused side by side (next release)

The shared check of quick states (`conversion_gates.check_quick_states`) takes `workers`: how many of its refusals (the damaged copies and the missing state, one
short process each) run side by side. It is 1 by default, and a machine that does not pass it makes the same runs in the same order, with the same report. With more,
the result is the same and the first failure in the list's order is the one raised.

**What moves:** the game stamp of every machine that hashes the shared gates (all but ScummVM), no host and no build stamp. No shared path and no quick state changes.

## Every machine: the unpacked base goes when the program's copy holds it (next release)

The converter's own storage, no export concerned and **no stamp moved**. A complete path base that had been downloaded stayed unpacked in
`datas/knowledge/base/entries/` (base 30: 6,515 files, 1,002 MiB) after a program update had laid the same entries in the copy beside the program,
because only the entries no game names were removed. Now the entries the copy holds go too, once, when the copy is the base in use; each is read
from the copy and checked against its hash first. A copy with the downloaded base's own version and index takes over as well. The paths a game gets are the same. The
release before, on the same folder, reads the same copy; nothing it wrote is needed.

## Commodore Amiga 1200: WHDLoad installs of CD32 games (next release)

An install kept in a CD32 folder (`amigacd32`, `CD32`, `Amiga CD32`) is the Amiga 1200's, as one in an Amiga 1200 folder: the CD32 is
an Amiga 1200 with a CD drive, and 87 of the 211 CD32 installs of the maintainer's library carry no AGA or 68020 flag, so they went
to the Amiga 500. The console menu still decides when it names a machine. The CD32 pad (seven buttons) is not modelled yet: the
two-button joystick plays these games. None of the 211 asks for a Kickstart.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`systems/amiga.py`). No other machine.

**Proof:** `tests/test_amiga_profile.py` (`test_a_cd32_install_runs_on_the_amiga_1200`). Six installs converted through the
converter from the NAS folder: Chaos Engine, Banshee, Bubba'N'Stix and Arcade Pool validated on both routes (the interpreter at
0.15 % or less); Alien Breed Tower Assault stops at frame 430 (the slave's debug abort, reason 5) and Cannon Fodder gives no
usable picture: both open.

## Commodore Amiga 500 and 1200: the CD32 pad in the machine (next release)

The machine can now hold CD32 pads instead of joysticks (`rr_amiga_cd32_pad`): seven buttons that a program reads one by one, as
lowlevel.library's ReadJoyPort does (pin 5 driven low through POTGO, pin 6 clocked by CIA-A, pin 9 read through POTGOR). vAmiga's
joystick has three buttons: the pad is a new layer of changes to the adapted vAmiga, `retrorecomp/amiga_vamiga_ports.py`, kept
outside the generator pins (with the pad off, which is every game today, the machine does exactly what it did; the qualified paths
stay qualified). The quick state's second joystick now has room for the pad's buttons; vAmiga's state holds the pad's register (a
state of the release before is refused cleanly, as after any build change).

Which installs get it (`amiga_conversion.cd32_pad`): the slave names lowlevel.library or carries the word CD32, or the install sits
in a CD32 folder. In the maintainer's library: all 211 CD32 installs, 54 Amiga 1200 and 39 Amiga 500 ones (slaves that add CD32
pad support to a floppy game). In normal mode the pad is a two-button joystick, so such a game that never reads it plays as before.
The reference runs hold the same pads (`--cd32-pad`); the report says which (`whdload.pad`). The player of such a game gets the
CD32 table of controls (`rrhk_amiga.inc`, the interface specialist's choice: no shared change): red Button A, blue Button B, play
on Start (which then types no Return), yellow, green, forward and reverse on four new rows (pad X, Y, RB, LB as on the CD32 pad),
and four key rows instead of six. Every other game keeps its table. A game converted before keeps its joystick until reconverted.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_vamiga_ports.py`, `amiga_vamiga_session.py`,
`amiga_conversion.py`, `native/amiga_machine/`, `systems/amiga.py`); the host stamps of every machine (`native/runtime_catalog.inc`:
the four new button names Yellow, Forward, Reverse and Play, in the game menus' languages; and `rrhk_amiga.inc` for the Amiga's).

**Proof:** `tools/amiga_cd32_pad_selftest.py` (an authored slave that reads both ports as lowlevel does, 40 button patterns per run,
the Amiga 500 and 1200, pads and joysticks, and a snapshot taken mid-read that replays the same reads and digests: the four runs
pass); `tests/test_amiga_cd32_pad.py` (the layer touches the control ports only and nothing runs while the pad is off; which
installs get the pad); `tools/hostkit_padkeys_selftest.py` (`amiga_cd32`: each CD32 button of either player reaches the machine, play
types no Return, four key rows).

## Commodore Amiga 500 and 1200: archives with several slaves (next release)

A player's report (Discord, 4 December 2026): WHDLoad archives with two slaves, among them 3DPool and Bart vs. the Space Mutants,
showed « Unknown console · skipped ». The rule that picks the game's slave asked only the archive's first folder. It now finds the
install's folder anywhere above the slave, with its release cut from its name (`3DPool_v1.2_0621`, `Game (2 Disk)`). The archive's
file name never decides: slaves at the archive's root, with no folder to be named after, are several games, so a renamed copy is
the same install with the same identity. An archive of several games (Bloodwych & Extended Levels) is never guessed:
each of its slaves becomes a game of its own, one row each in the window and on the command line, with its own identity (the
SHA-256 of « archive SHA-256:slave »), title (the slave's name), report, library folder, box and export. An archive of one game keeps
the archive's SHA-256, so no existing export, report or shared path changes identity. The mechanism is generic: an optional
`variants(path)` hook on a machine's profile, whose contract is in [ARCHITECTURE.md](ARCHITECTURE.md#variants-one-file-several-games);
only the Amiga declares it, and a file is still recognised once (an archive of one game is read as often as before). The
collection's reconversion and upgrade, the recipe mode and the ROM lookup find each game again from the identity its report
recorded. An archive of several slaves none of which reads as a game names the Amiga and says « Several games · not converted » in
the eight languages. `RetroRecomp.py convert` of such an archive converts each game; with `--json` it prints the list of their
results (one game: its result, as before), and a failure names the games made beside it; `inspect` lists each game. The window
keeps each game's own choices (box, PAL/NTSC) and its place in an interrupted queue; a queue saved by an earlier version is still
restored. The window's Kickstart check reads the game's own slave.
`resload_GetCustom` now answers TRUE when the (empty) Custom string fits, as WHDLoad does: it always answered FALSE, and Bloodwych's
slaves (both games of the archive, and `Bloodwych.lha`) stopped at once with « CUSTOM parameter value is invalid ». An icon's
`Custom=` text is not read: the string stays empty (CUSTOM1 to CUSTOM5 are). The games of one archive share the folder of the files
the install saves (`datas/games/amiga-<archive SHA-256>/saves`), as the slaves of one WHDLoad folder do: Bloodwych - Extended Levels
transfers a Bloodwych position. Quick states and settings stay per game; an archive of one game keeps its folder. « Delete game… »
with its saves takes that shared folder only with the last game of the archive (the games of the archive deleted together take
it once); when another game of the archive may still use it (its report kept, unreadable or rebuilt by the scan) it stays, and
the dialog says so. `memory` lists each game of an archive (it failed on any Amiga archive before).

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_whdload.py`, `amiga.py`, `amiga_conversion.py`,
`amiga_kickstart.py`, `amiga_knowledge.py`, `systems/amiga.py`, `native/amiga_whdload/rr_resload.c`,
`native/amiga_machine/amiga_player.c`, and a comment in `native/amiga_machine/amiga_session.cpp`); `batch.py`, `gui_queue.py`,
`gui_conversion.py`, `gui_collection.py`, `gui_titles.py`, `game_details.py`, `game_removal.py`, `compiled_games_view.py`, `i18n.py`
and the locales, `rom_sources.py`, `queue_state.py`,
`netplay_recipe.py` and `RetroRecomp.py` are in no stamp. No other machine.

**Proof:** `tests/test_amiga_profile.py` (each packing, collections in every packing, an archive chosen before keeps its slave,
root slaves several games under any name; `SeveralGamesTests`: rows and identities, one recognition per file and no more reads
than before, a box per game, an archive of one game unchanged, reconversion and the ROM lookup from a report, the lobby, the
conversion given its game, the Kickstart of the chosen game (also the window's check), the Amiga 1200 per archive, the window's
rows, a restored queue and a reload per game, an older saved queue, the refused row, Delete game and the shared saves, `inspect`,
the readable-title lookup); `tests/amiga_resload_harness.c` (GetCustom). An independent review (6 December 2026) found the
recognition run twice, the box, queue and Kickstart-check keys and the archive-name rule; each is fixed with its test. On the 4,788 archives of the maintainer's library: 40 with several slaves, the same 29 chosen as
before, with or without the archive-name rule, none with several slaves at its root; the 11 others now give one game per slave.

## Commodore Amiga 500: Kickstart 1.2 and the 3.1 for the A500, A600 and A2000 (next release)

Installs that ask for Kickstart 1.2 convert (no code was needed), and six more installs that accept the Kickstart 3.1 for the A500, A600 and A2000 (40.063) are no longer refused; five of the six
start, Legion does not. The counts, the four 1.2 installs that stop by themselves and the reason are in
[AMIGA.md](AMIGA.md#2c-kickstart-12-and-the-31-for-the-a500-a600-and-a2000-next-release). The abort « reason 15 » has a sentence. The liveness record of both Amigas gains
`picture_changes` and `last_picture_change_frame`, which the warning about a still game reads.

**What moves:** the game stamps of the Amiga and the Amiga 1200; no host or build stamp.

**Proof:** seven native conversions through the converter (two Kickstart 1.2 installs, two on the 3.1 for the A500, A600 and A2000, Impact, Lotus 2, Super Stardust AGA). All are
ready and equal the interpreted reference on both routes, and so does the packed copy. The only interpreted instruction of each Kickstart route is the Kickstart's (AMIGA.md 2c).

## Commodore Amiga 500 and 1200: what the report says (next release)

- The conversion report names the slaves an archive holds beside the one used (`whdload.other_slaves`); it did not carry them.
- An Amiga 1200 game's report no longer says « Amiga 500-class (ECS, 68000) »: it names the AGA machine and its 68EC020, and so does the log's line.
- `amiga_session.cpp` no longer sets the A1200's bank map a second time: vAmiga's own scheme sets it since v5.1. Super Stardust AGA gives the same
  trace, byte for byte, over 3,000 frames, and Alien Breed 2 AGA the same picture, sound, RAM and registers.

**What moves:** the game stamps of the Amiga and the Amiga 1200; nothing a game does.

## Commodore Amiga 500 and 1200: the digest of a run reads eight bytes at a time (next release)

The digests a run's evidence is made of (the picture, the sound and the RAM of every frame of a validation run, and a machine's state in a
match) were computed byte by byte. They now use `native/wide_digest.h`, 64-bit words in four lanes, the text the Atari ST already had (its own
copy stays: that file is part of its engine identity, and an edit that changes no value would put its qualified paths back to waiting).

Nothing compares these values with those of another version. They are written in the conversion report (`trace_sha256` and the four route
digests), which only displays them; a conversion compares its own runs with each other; the quick state's checksum is not one of them and keeps
its format; and two seats whose converters differ are refused before a match, so their digests never meet. What the old digest told apart the
new one tells apart: on 19,500 frames of five games (Lotus 2, Superfrog, Super Stardust AGA, Impact, Sensible World of Soccer 96/97), each old value of the
picture, the sound and the RAM has exactly one new value and the reverse, and the other columns of the trace are the same.

**What moves:** the game stamps of the Amiga and the Amiga 1200; no host or build stamp, no other machine. Quick states of an earlier export are
refused cleanly, as after any game stamp. `GENERATOR_REVISION` stays 3 (no generator source is touched). No time is claimed: the PC was not quiet.

**Proof:** `tools/wide_digest_selftest.py` (every changed bit of a block changes the value, sizes, alignment, one value pinned for every host) and
`tools/amiga_rollback_selftest.py` on both models.

## Commodore Amiga 500 and 1200: the ROM overlay ends before the slave starts (next release)

A player's report on 1.12.1: Impact (1987) showed a black screen. Its slave turns CIA-A's PA0 into an input by mistake, vAmiga then maps the ROM
over the game's memory, and the game was gone ([AMIGA.md](AMIGA.md)). The overlay is now over once our boot ROM has cleared it.

**What moves:** the game stamps of the Amiga and the Amiga 1200; no host or build stamp, no other machine. Their exports are converted again in
full. A quick state of an earlier export is refused cleanly, as after any game stamp. `GENERATOR_REVISION` stays 3: no RAM path can notice the
change, so the qualified paths stay qualified; `tests/amiga_generator_pins.json` holds the new digest of `amiga_vamiga.py`.

**Proof:** on the reference machine (interpreted 68000), `Impact.lha` and `Impact 95.lha` show their title and play on the Amiga 500, and
`Impact.lha` on the Amiga 1200 (black from frame 132 before). Six installs give the same trace, picture, sound, RAM and registers at every frame, with
and without the change: Lotus 2, Superfrog, Turrican 2 and Sensible World of Soccer 96/97 on the Amiga 500, Alien Breed 2 and Super Stardust
on the Amiga 1200 (3,000 frames, 6,000 for Sensible World of Soccer). So do 60 installs drawn at random (600 frames each). States, rollback, the self-test, four native conversions and a two-seat match: AMIGA.md.

## Mega Drive: a gun cartridge keeps its gun under any file name (next release)

Lethal Enforcers I and II, T2 - The Arcade Game and Body Count were known by one CRC32 (the European dump) or by their file name. The other dumps of MAME 0.289's list are now known by their CRC32
too, so a renamed file keeps its gun. Nothing changes for a file that had its usual name. `retrorecomp/guns16.py` is read by the Mega Drive and the Super Nintendo: their game stamps move.

## Sony PlayStation: more light-gun games, and their icon badge (next release)

- **46 more serials** in the gun table, each with its sources in `retrorecomp/psx_guns.py`, none
  tested on a disc: Area 51, Project Horned Owl, Mighty Hits (Justifier); Resident Evil Survivor (Europe and Japan), Ghoul Panic, Rescue
  Shot, Judge Dredd, Gunfighter (port 2), Mighty Hits Special, Moorhuhn 2, Moorhen 3, Moorhuhn X, The Gun Shooting 2 (GunCon).
  An export of one of these games becomes a gun game when it is converted again: port 1 then holds the gun, not the pad.
- **Die Hard Trilogy 2: the gun in port 2** (five serials; 87 in all instead of 41 + 46), tested on the player's disc on 3 and
  4 December 2026. With a GunCon in port 1 it stops at « Unsupported controller in controller port 1 »: an export of 1.11.0 to 1.12.1
  shows that screen. Converted again, port 1 holds the pad and port 2 the GunCon, aimed with player 1's mouse (pad aiming off until F2
  turns it on); F2's « Port 2 » row puts the pad there instead. Gunfighter's GunCon moves from port 1 to port 2 (Batocera's light-gun
  list; no disc tested): a converted export follows at its next conversion. The report's `light_guns.gun_choice` names the port.
- **« Port 1: pad / gun » in F2** for games the gun serves only in part, 21 serials of six games, the pad first
  ([PLAYSTATION.md](PLAYSTATION.md#1-what-is-converted)). Until now a gun took port 1's pad away for the whole game. Die Hard
  Trilogy is one of them since its disc test (3 December 2026): with the Justifier it starts its Die Hard 2 part, with the pad its
  Die Hard part; a quick state saved with one device and loaded with the other continues frame for frame as the run it came from.
  A gun in port 2 beside the pad has the « Port 2 » row, the gun first; in a match the host's choice travels as `port2=gun|pad`
  and a gun in port 2 is played turn by turn.
- **The « shooting » badge** is drawn on the cover icon of a PlayStation gun game, as on the other machines.

**What moves:** the PlayStation game stamp (`psx_guns.py`, `psx_build.py`, `psx_conversion.py`, `psx_main.c`, `psx_session.c`,
`psx_session.h`) and host stamp (`rrhk_psx.c`). The quick-state key moves with the session's sources: a PlayStation quick state of
1.12.1 is refused cleanly; memory cards are kept.

## Super Nintendo: the learned RAM code is kept by address and opcode (next release)

The converter remembers where a game runs code from RAM (`datas/library/snes/<ROM>/native-ram.json`, 16,384 rows at most). A row was an
address and the four bytes found there, although the generated code guards only the address and the opcode and reads the operands live:
a self-modified operand took a row each time (Earthworm Jim: 81 rows at 2 addresses), could fill the table, and counted as something new,
which asked for another pass. A row is now one address and one opcode.

- **Old records are read, not lost:** the file keeps its format (schema 1); a record with a row per operand comes out reduced, every
  address and opcode kept, and the next thing learned writes it reduced. An older converter reads the new file too.
- **The game's own hints** (F12, `datas/fallbacks`) follow the same rule, so operands no longer fill them.
- **Nothing else in the game changes:** the guards compiled from a given record are the same as before.

**What moves:** the Super Nintendo game stamp only. Quick states: no new field.

## Super Nintendo: the sound's time advances the same way on Windows and Linux (next release)

The engine has two ways of moving the sound chip's clock: one clock at a time, or by spans from one SPC700 instruction, sample or port write
to the next. It chooses the spans on Windows x64 and the other way elsewhere, and we had left it the choice: since 1.6.8 a Windows game and a
Linux game of the same cartridge did not run the same code there. Both use the spans now (`snes_timing.build_choices`).

- **Windows games sound as before:** their choice does not change.
- **The two ways gave the same thing** wherever they were compared, 3,600 frames each of Super Mario World, Secret of Mana, Star Ocean (S-DD1)
  and Asterix (PAL): the picture and sound of every frame, and the multiplayer digest of a two-pad route with its seven parts; on Windows,
  on Linux (Debian 13 in WSL), and between the two. No Super FX, SA-1 or CX4 game was compared this time.
- **Matches:** a two-seat session on one PC (1,800 frames, Super Mario World and Secret of Mana) passes on each system and gives the same
  digests on both. No session was played between a Windows PC and a Linux PC with this change.
- Nothing was timed.

**What moves:** the Super Nintendo game stamp only. Quick states: no new field.

## Super Nintendo: the NTSC short line (next release)

**Battle Grand Prix** stopped with « the picture never changed during the route », reported by the owner on 1.11.2. It waits for the end
of vertical blank with two reads of `$4212` in a row. Our fields all lasted 357,368 clocks, so its loop stayed in step with them and the
second read never came after the edge. An NTSC console shortens line 240 of its odd fields by 4 clocks (not in interlace); so do we
now. Every NTSC game's timing moves by those 4 clocks every other field. PAL games do not change.

**What moves:** the Super Nintendo game stamp only.

## Super Nintendo: the ROM map holds bytes, not pointers (next release)

The generated ROM-PC map (`snes_codegen.native_source`) held one pointer per cartridge byte, to the compiled operation of the
opcode found there. On Linux the game is a position-independent executable, so each pointer also took a 24-byte relocation:
Actraiser 2 (1.5 MB cartridge) gave a 51.8 MB executable, of which 34 MB of relocations and 11 MB of pointers. The map now
keeps the opcode byte of each distinct 256-byte page and a 16-bit page index; the lookup returns `rr_sn_ops[opcode]`, the
same operation as before, after the same check of the live cartridge byte. Actraiser 2 is now 7.6 MB uncompressed, with 0
interpreted main CPU opcodes and the internal reference comparison passed. The Windows build had the same table (and
2 bytes of `.reloc` per pointer) and shrinks too.

Contributed by popcar2 (GitHub pull request 11). Checked on three cartridges converted by the code before and after, on
Windows and on Linux (Debian 13 in WSL), on a busy PC:

| Cartridge | Windows, unpacked | Windows, published | Linux, unpacked | Linux, published |
|---|---:|---:|---:|---:|
| ActRaiser 2 (1.5 MB) | 18.3 → 6.0 MB | 4.7 → 3.9 MB | 50.3 → 7.8 MB | 10.8 → 2.7 MB |
| Star Fox (Super FX, 1 MB) | 14.6 → 5.2 MB | 3.3 → 2.9 MB | 39.5 → 7.0 MB | 7.6 → 2.2 MB |
| Super Mario RPG (SA-1, 4 MB) | 48.1 → 11.4 MB | 9.9 → 8.1 MB | not built → 13.1 MB | not built → 6.9 MB |

- **The same game.** Every field of the conversion reports is the same apart from the times: the interpreted share, the
  fallbacks (Star Fox and Super Mario RPG keep theirs, which are not in this map), and the reference comparison, which
  passes. A 3,600-frame trace of each game, picture and sound per frame, is the same before and after, on both systems.
- **Faster to build.** On Linux the older Super Mario RPG did not finish compiling within the converter's 30 minutes;
  packing ActRaiser 2 took 117 s and takes 5 s now. Windows compiles 9 to 37 % faster.
- **Speed.** No difference to be seen in 3,600 headless frames on that busy PC; not timed on a quiet one.

`snes_codegen.py` is a game input of the Super Nintendo: its game stamp moves and its exports are reconverted. No other
machine's stamp moves. Quick states are not affected (the map keeps no state, and the state key does not include it).
## Mega Drive: smaller executables, same results (next release)

Sonic The Hedgehog 2 on Linux: 16.8 MB to 12.4 MB unpacked, 4.92 MB to 4.05 MB as published (UPX -9). The same routes
run with 0 interpreted opcodes on both CPUs, the internal reference comparison passes and the 16 state hashes of a
3,000-frame run are equal to the previous build's. Each change was timed alone on that run (CPU time, median of seven or
nine runs, the profile trained again by a full conversion when an engine file changed): none moved it beyond noise.
The conversion's compile time is unchanged (41 to 42 s).
On Windows, where the offset table and the unwind and alignment settings do not apply, the published executables are
0.3 to 1.2 % smaller (Sonic The Hedgehog 2 3,705,637 to 3,660,581 bytes, Super Street Fighter II 6,755,621 to 6,735,653,
Phantasy Star IV 7,482,149 to 7,399,717), with every frame hash of the conversion checks equal to the previous build's.

- **A table of relative offsets instead of a function pointer in each step** (`megadrive_codegen.execute_dispatch`,
  `native/md_native_steps.h`). `RrMdNativeStep` loses its `execute` pointer; `rr_md_native_execute(op, next_pc)` calls
  the body. On a position-independent ELF executable each pointer cost 8 bytes and a 24-byte relocation; with GCC or
  Clang on ELF the table holds 32-bit offsets from each slot to its body, which the static linker resolves (an assembler
  table: C cannot write that initialiser). Other toolchains keep a table of plain pointers. 0.9 MB on Sonic 2, and the
  entries move from relocated data to read-only data. A switch on the entry number gave the same size but cost 1.8 %
  of speed and, as one switch, ten times the compile time of the index file: not kept.
- **The steps' extension-word reader is always inlined** (`megadrive_codegen.inline_extension_reader`). Left to the
  compiler, `er_next` stayed out of line in about 12,000 of the 32,000 steps: each of those kept its reader on the stack
  (its address escaped, which also gave it a stack-protector canary on toolchains that enable one by default) and its
  `decoded` descriptor in `.rodata`. Inlined, the words and the address are constants of the step; the same reads happen
  in the same order. 0.7 MB less code and 0.8 MB less data on Sonic 2. Only the steps' header (`md_step_semantics.h`)
  changes, the interpreter keeps its own reader.
- **No unwind tables and no function alignment for the cartridge translation** (`megadrive_codegen.MACHINE_CMAKE`). The step functions
  (`steps/*.c`, and `generated/*.c` on the older function build) are compiled with `-fno-asynchronous-unwind-tables
  -fno-unwind-tables -falign-functions=1` on ELF systems with GCC or Clang. Nothing in the game catches a C++ exception
  and these functions are only called from C, so the tables were never read (1.2 MB); the 16-byte alignment padded the
  32,000 entries with 0.23 MB. Windows builds are unchanged (x64 SEH and `longjmp` need the unwind data).
  The Mega Drive's step generator writes these settings to `machine.cmake` in the project; the 16-bit `CMakeLists.txt`
  ends, for every machine, with `include(${CMAKE_CURRENT_LIST_DIR}/machine.cmake OPTIONAL)`. A machine whose generator
  writes no such file builds as before; later Mega Drive build settings go in that file and move only the stamps of the
  machines that own `megadrive_codegen.py`. The file is part of the reference identity (`console16.reference_identity`).
- **16-bit step slots** (`megadrive_codegen.py`). The ROM lookup's slots hold entry numbers in `unsigned short` when the
  translation has at most 65,535 instructions (`unsigned` otherwise): 164 KB on Sonic 2, same lookup.
- **The battery save record is zero-initialised** (`native/md_battery.c`). Its pointer initialiser put the whole record,
  a 128 KiB path buffer included, in `.data`; the pointers are now set when the save is opened, and every other entry
  point does nothing until then. 131 KB.

Stamps: `console16.py` gains one line for every 16-bit machine (the optional include) and is a game input of the 16-bit
family and of the Amiga, Atari ST and X68000 (it gives their setup and pins); `megadrive_codegen.py` is shared with the
machines that call its helpers (their `stamp_groups`); `md_battery.c`, `md_native_steps.h` and `md_mapper_checks.c` are the
Mega Drive's own. The game stamps that move: a1200, amiga, atarist, cdi, cps1, cps2, gx400, konami, md, megacd, ng, pce,
pcecd, psx, s32x, snes, sys16, sys18, sys24, sys32, x68, xboard and yboard; those exports are reconverted, although only the
Mega Drive's (and the 32X's Mega Drive side's) generated sources change. The include line moves the others once; later
Mega Drive build settings go in `machine.cmake` and move only the owners of `megadrive_codegen.py`. No pinned generator
source changes (`tests/cps1_generator_pins.json`, `tests/x68_generator_pins.json`).

## NES: a reference machine to compare with, `--exact` (next release)

A delivered NES game takes `--exact` (before the machine powers on) and a conversion takes `RETRO_RECOMP_NES_EXACT=1`: the fast paths of the
machine then give way to the engine's own per-cycle code, so a game has an oracle of its own and a fast path can be set aside for one game.
At run time `--exact` turns off the deferred PPU clock, the settled-dot path, the batched APU cycles, the cached mix level and the MMC1 A12
shortcut; the conversion option builds the machine without any of them, and also without the sprite lane packs, in its own project folder
(`nes_..._exact`), as a diagnostic build that a player is never given. The sprite lane packs and the cartridge's mapper number as a constant are
build-time choices that `--exact` does not switch. Without the option nothing changes in what a game computes.
([NES.md](NES.md#the-reference-machine---exact).) The reference build leaves out the player shell's "extra sprites" option (F5), which is a feature of
the fast machine and not engine code: the key does nothing there.

**Checked** on 6 December 2026 on five cartridges: Super Mario Bros. 3 and Kirby's Adventure (MMC3), Mega Man 2 and Zelda II (MMC1), Asterix (Europe,
PAL). Each ran 2,400 headless frames on a fixed input as the fast machine, as the same executable with `--exact`, as the executable converted with
`RETRO_RECOMP_NES_EXACT=1`, and with `--interp-only`: the per-frame hash lines (CPU trace, memory, registers, hardware state, picture, sound) and the
cycle counts are the same in all four, with no interpreted cycle in the three native runs. For the three games benched before this change (Super Mario
Bros. 3, Kirby, Mega Man 2) the default executable's hash file is also the one of the code before it. A quick state saved at frame 600 by the fast
machine and by the reference one has the same bytes (264,378 or 272,570), and each loads into both with the same following 600 frames.
`tools/nes_ppu_selftest.py` now takes each of its traces three times (the original machine, the optimized one, the optimized one with the switch set):
all three are equal on every checkpoint, APU run and sprite run, NTSC and PAL, and no board runs the deferred clock under the switch.
`--exact` is slower (about 1.3 to 3.5 times in single runs on a busy PC: no figure is kept). This is a comparison of the machine with itself, not a
proof against a physical NES; no player has played the reference mode, and no latency was measured.

**Stamps:** only the NES game stamp moves (`native/retro_nes.h`, `nes_ppu_lazy.inc`, `nes_ppu_fast.inc`, `nes_apu_batch.inc`, `nes_machine.py`,
`nes_runtime.py`; compared with the code before this change, for the 38 machines of the registry: no host or build stamp, no other machine). NES
exports are rebuilt at their next conversion, and the state key moves, so a quick state of an earlier NES export is refused cleanly.

## NES on Windows: a clang profile trained on each game, with a comparison against the plain build (next release)

The machine core of a NES game (the PPU, the APU, the bus and the mapper; not the generated 6502 code) is built on Windows with a clang
instrumentation profile taken on the game itself, the way the Super Nintendo and the Mega Drive are. The conversion builds the plain
game first and keeps it; it runs an instrumented copy for 1,800 frames of a fixed generated input in a private folder (never a
player's save), merges the counters, builds again with the profile, and exports that build **only if** it gives the plain build's
per-frame hashes (CPU trace, memory, registers, hardware state, picture, sound) and cycle counts over 1,200 frames of the same input.
Otherwise the plain build is exported and the reason is in the log and in the report (`profile_note` of the pass, `hardware-optimization.json`
of the project). A failed training run, merge, build or comparison never fails a conversion; `RETRO_RECOMP_PGO=0` turns the profile
off. The profile is a file named by its content, reused by the later passes of the conversion and recorded under the key of the staged
machine core, the cartridge and the toolchain, so that a reconversion of the same game does not train again. Linux keeps its GCC
profile. It chooses code layout and inlining only: no change in what the machine computes.
([NES.md](NES.md#runtime-performance-the-linux-and-windows-builds); figures in [RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md).)

**Checked** on 6 December 2026 with real conversions of three cartridges: Super Mario Bros. 3 and Kirby's Adventure (MMC3), Mega Man 2
(MMC1). For each, the executable ran 2,400 headless frames on two fixed inputs (the training's own walk and another one) next to the
executable of the code before this change: all 2,400 per-frame hash lines are the same on both inputs, the cycle counts are the same, and
for the first input the hash file is also the one of the earlier proof (`--exact`, same day). Reconverted, each game gives an executable
identical to the byte: with the profile of the project, and (Super Mario Bros. 3, project folder removed) with the recorded profile, which
trained nothing. Faults injected into a real conversion of Mega Man 2 (no profile to start from) each ended in a finished conversion
with the plain build and the reason: a training run that stops early, a failed `llvm-profdata merge`, and a comparison that reports a
difference (that one is also written down for the project, so the next pass does not train again). `RETRO_RECOMP_PGO=0` on a project that
had been configured with the profile gave a plain conversion (it failed before the fix of `-DRR_NES_CLANG_PGO=OFF`, found by this very check).
Host time on a busy PC: -30 and -23 % (Super Mario Bros. 3), -17 and -21 % (Kirby), -15 and -4.5 % (Mega Man 2), on the training's walk
and another one: a development figure, not a published one. The conversion takes about 12 to 46 s longer per game (29 s for Super Mario Bros. 3, 46 s for Kirby with its two passes, 12 s for Mega Man 2; phase times on a busy PC). This is a compiler
change: native code, CPU fidelity and hardware fidelity are unchanged and no gameplay or latency measure is added.

**Stamps:** only the NES game stamp moves (`retrorecomp/nes_runtime.py`, `retrorecomp/nes_optimization.py`; compared with the code before this
change for every machine of the registry: no host or build stamp, no other machine). NES exports are reconverted once.

## NES: smaller executables, same results (next release)

Super Mario Bros. on Linux: 9.35 MB to 4.05 MB unpacked, 3.01 MB to 1.45 MB as published (UPX -9). The tested routes
run with 0 interpreted CPU cycles, the internal CPU/visible-state/audio comparison passes and the state hash of a
3,600-frame run is equal to the previous build's; `tools/nes_native_selftest.py` (every opcode, 14 mappers, NTSC and PAL),
`nes_ppu_selftest.py` and `nes_machine_selftest.py` pass. The game runs a little faster (3,600 frames, median of nine:
6.40 s to 6.13 s of CPU) and the conversion's compile step falls from 64 s to about 20 s. No compiler or linker option
changes: the C that the NES compiler writes for the PRG ROM positions outside the hot blocks, the PPU's sprite slots, and
a strip of the symbol table after the link.

- **One body per opcode, not per byte of the cartridge** (`native/nes_dense_codegen.inc`). Every PRG position kept its
  own native body, specialised on its operand bytes: 12,614 bodies for Super Mario Bros.' 32,768 positions, 3.3 MB of
  code, although most positions are data that never runs (about 630 bodies ran in a 3,600-frame play, 1.35 % of the
  CPU time). A position now runs, after its opcode fetch, the body of its opcode with the operands read on the live bus
  with their own cycles: the body the live path (RAM entries, PPU-dependent windows) already had for that opcode, so
  each is written once (`game_cyc_live.c`, at most 256). Every position is still native; the hot blocks keep their
  operands as constants. The opcode comes from the byte the conversion read at the position, in the table `live_step`
  already had (`rr_nes_rom_opcodes`), which replaces the 16-bit position table. The compiler patches that folded the
  operands (`nes_codegen.py`) are removed: without folding they wrote the upstream live-operand text.
- **One shared copy of each bus cycle for these bodies** (`rr_nes_dense_*`, in `game_cyc_dense_000.c`): the same calls
  in the same order, measured a little faster than one inlined copy per access. The hot blocks keep theirs inlined:
  shared, they ran 1.5 % slower for 29 KB.
- **One sprite-slot function instead of eight** (`native/nes_ppu_lazy.inc`): `rr_ppu_slot_run` was inlined once per
  slot number (12.7 KB each); the slot is now an argument. 70 KB unpacked, no measurable speed change (6.15 s to 6.13 s).
- **The symbol table is stripped after the link** (`nes_runtime.py`: `strip --strip-all` on the game, every toolchain but
  MSVC, whose symbols are in a separate PDB already). Nothing reads it at run time: 4.41 MB to 4.05 MB unpacked, 1.55 MB
  to 1.45 MB published, the same code (state hash and speed unchanged).

Checked again on Windows (portable llvm-mingw), on four cartridges of three mappers converted by the code before and after,
at the standard scan level, on a busy PC:

| Cartridge | Unpacked | Published | Compile step | Generated C files |
|---|---:|---:|---:|---:|
| Super Mario Bros. (NROM) | 8.37 → 2.82 MB | 2.31 → 1.08 MB | 18.9 → 11.4 s | 30 → 6 |
| Super Mario Bros. 3 (MMC3) | 27.65 → 3.30 MB | 6.67 → 1.54 MB | 47.9 → 16.6 s | 109 → 4 |
| Mega Man 2 (MMC1) | 22.39 → 3.24 MB | 5.46 → 1.39 MB | 26.9 → 11.3 s | 96 → 16 |
| Kirby's Adventure (MMC3) | 43.67 → 3.90 MB | 10.43 → 2.11 MB | 57.2 → 10.9 s | 170 → 4 |

- **The same game.** 2,400 frames of one fixed input (Start twice, then a fixed walk through the buttons) give, for each
  cartridge, the same record before and after, frame by frame: the trace of executed instructions, the memory, the CPU's
  registers, the cycle count, the hardware state, the picture and the sound. The share of CPU cycles run as native code is
  the same (all of them but the 7 of the power-on sequence), and the interpreted ROM and RAM cycles are 0 on both sides.
  The new executable run interpreter-only gives the same record as its native run. The conversion's own boot and route
  checks (native, reference, packed) leave the same hash files, and every field of the conversion report is the same apart
  from what the generation itself counts (source files, objects rebuilt, sizes, program hash).
- **Speed.** Five interleaved pairs per game on one CPU: the same executable varies by up to two times from run to run on
  that PC (Super Mario Bros. 3: 6.0 to 14.6 ms per frame), so no difference can be read, in either direction. Not timed on a
  quiet PC; the Linux figures above are the contributor's.

`tools/nes_native_selftest.py` links `native/platform_io.c` again (the machine's `runtime_feedback.c` needs it; the
self-test no longer linked) and clears each fixture's `generated/` before the conversion (it linked the previous run's files). `nes_dense_codegen.inc`, `nes_live_codegen.inc`, `nes_ppu_lazy.inc`, `nes_codegen.py` and `nes_runtime.py` are
game inputs of the NES only: its game stamp moves and its exports are reconverted. No other machine's stamp moves.

## Every machine: other players' paths kept one file per game (1.12.1)

The imported banks move from two whole files (`imported.json.gz`, `imported-observations.json.gz`) to a store of one
file per game, `datas/knowledge/imported/` ([COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md), « The imported banks, one
file per game »). It is the converter's own storage on the player's PC; what the player downloads stays one file in
its format (`Retro-Recomp-base.zip`, the service's `knowledge/fetch`):

- **Every game stamp moves once, nothing else.** knowledge.py, a game input of every machine, now calls the store
  (`imported_store`, a judge module) with a plain import; its fingerprint is the only input that changes. Host and
  build stamps are unchanged. The 1.12.0 game stamps are listed as legacy: a 1.12.0 export takes the quick upgrade.
  A later change of the store alone moves no stamp (`tests/test_imported_store.py`, `tests/test_stamp_isolation.py`).
- **The same paths.** Every game reads the same record and rows from the store as from the former files.
  `tests/test_imported_store.py` compares them with the 1.12.0 readers, along with the merged hints and the knowledge
  stamp; copies of real former banks (up to 665 SNES games), read by 1.12.0's own knowledge.py, compared identically.
- **Migration, once.** At the first use the former files' games move into the store. The files are renamed
  `.migrated` (`.unreadable` for a damaged one), and the per-account cursors move with them.
- **The release before, on the same folder,** finds no imported bank and no cursor: it fetches its paths again. A
  bank it writes joins the store at this release's next use.

## Every machine: stamp algorithm v3, one machine moves its own stamps (1.12.0)

The stamps are computed differently (`STAMP_LABEL` v3, see "Roles" above): **every game stamp moves once**. No game changes:
the generated sources, builds and runtime of every machine are the same (moved code is byte for byte the same; a photograph
of the ROM-free outputs before and after differs only as listed below). The release procedure lists the previous release's
game stamps in `LEGACY_GAME_STAMPS` as usual, so the exports take the quick upgrade.

- **Mega Drive and Super Nintendo quick states:** their key hashes the top-level native files the machine owns
  (`console16_state.state_layout_files`); those no longer include the Master System's and the Z80 chain's files, so the key
  changes once and a quick state made before is refused cleanly ([GAME_STATES.md](GAME_STATES.md#the-rule-the-previous-release-only)).
  Battery saves are not affected.
- **Master System and Game Gear:** the compiler signature in the report (`compiler_signature`) no longer hashes four
  developer harnesses no game builds (now out of the stamps): it changes once. It is a record, not part of the game.
- **Every machine's simulation identity** (the report's `simulation_identity`, which the multiplayer lobby compares) changes
  once: its engine part hashes the machine's game-role files, and that list now holds the files the machine's build uses
  (it shrank for all 27 machines, and grew for those listed below). The identity trailer appended to each published
  executable carries it, so the trailer changes too. Two exports compare as the same only when both were made by this
  release (or both before it).
- **Every request** carries the machine's discovery budget at the level converted and the judge revision: every receipt
  of an earlier release differs in its game part, as the game stamps already do.
- **Owners that were missing** (an input a build used that its machine's stamp did not hash): `native/banked_reference_state.inc`
  (pasted into the step loop of the MSX family, the SG-1000, the ColecoVision, the ZX Spectrum and the CPC, it was declared
  out of the stamps), `native/md_prefetch.inc` and `md_prefetch.h` for the CPS-1 and CPS-2 (their `cps1_arithmetic.c` is cut
  from it), `native/x68000_native/decode.c` for the Atari ST (its decoder tool is built from it) and
  `native/neogeo_reference.h` for the X68000 (`neogeo_native.c` includes it). After the review of 1 December 2026, also:
  `native/pce_main.c`, `pce_conversion`, `pce_rom`, `pce_knowledge` and the PC Engine profile for the PC Engine CD (its
  games compile and hash `pce_main.c`); `native/neogeo_decode.c` and `md_decode_dump.c` for every machine that runs the
  decoder tools (CPS-1, CPS-2, X68000, Amiga, Atari ST); the Neo Geo joins `md_prefetch` (its `ng_arithmetic.c` is cut
  from `md_prefetch.inc`), `megadrive_codegen` and `megadrive_z80`; the Super Nintendo and the Game Boy Advance join the
  gates; the Amiga and the Atari ST the 68000 code generators they run; the CPS-1 the CPS-2 modules its converter imports;
  the Game Boy the Color's hardware module; the MSX and MSX2 the path records; the ColecoVision, SG-1000 and ZX Spectrum
  the shared route modules. A change to one of them now moves these machines' stamps too.

## Super Nintendo and Mega Drive: the same build gives the same executable (1.12.0)

On Windows the Super Nintendo and the Mega Drive are built with ThinLTO and a clang profile. The linker then ordered the
functions by the profile's call graph, and that order changed from one link to the next: Zelda (A Link to the Past), linked six
times from the same objects, gave four different executables of the same size, the same functions in another order. The
build now turns that ordering off (`/call-graph-profile-sort:no`); the functions stay grouped by the profile's hot and unlikely
sections. Ordinary objects (the cartridge translation) no longer carry their compile time in their header either. Three builds
of the same project from scratch now give one executable. Two whole conversions are not promised equal yet: each one measures
its own profile, and whether that profile repeats was not checked (the « about 152,000 bytes » of the Super Nintendo control
below mixed both causes).

The project's build text (`console16_optimization.py`) is in the game stamp of the Mega Drive, Super Nintendo, Neo Geo,
CPS-1, CPS-2, PC Engine, PC Engine CD and PlayStation, so those move and their exports are reconverted. Only the Super
Nintendo and the Mega Drive build differently, and the code is the same: only the place of the functions changes.

## Every machine on the kit: the mouse cursor hides while playing (1.12.0)

In a game without a gun the system cursor hides after 2 seconds without a mouse movement over the game, in a window and in
fullscreen, shows again at the first movement and stays shown over the kit's menus and the chat (`HOST_KIT.md`
[D39](HOST_KIT.md#d39)). Gun games and captured computer mice keep their rule. No option and no new string.

The shell changes (`rrhk_pointer.c`, `rrhk_main.c`, `hostkit_internal.h`), so the host stamps of every machine on the kit move
and their exports take the quick upgrade. No game stamp moves; ScummVM's runtimes are not rebuilt (none of these files is in
`scummvm_build.KIT_FILES`).
## Sharp X68000: the quick upgrade of an earlier release (1.12.0)

Until 1.11.2 an X68000 export was converted again in full at every release that moved its game stamp, even when only
equivalent game code moved. Its request carries an SDK stamp (`x68_sdk`) derived from the game stamp of the tree that wrote
it, and `LEGACY_GAME_STAMPS` only replaced the game stamp, so the request of an earlier release never matched.

Now the profile rebuilds that SDK stamp from the listed stamp too (`legacy_identity`, an optional method of the X68000 profile, called
by `freshness.request_parts` for each listed stamp; `x68000_conversion.sdk_stamp('game', game=...)`). An X68000 export whose
game stamp is listed takes the quick upgrade, like the other machines. It is rebuilt with today's SDK and player from the paths
it learned, then checked on the quick routes; a full conversion follows if those checks fail. No X68000 stamp is listed in
this tree: the maintainer lists one at a release whose X68000 game code is equivalent- **Stamps:** only the X68000's game stamp moves (`systems/x68000.py`, `x68000_conversion.py`). `freshness.py` is a judge, in
  no stamp, and the method is the X68000 profile's own rather than a base hook of `systems/hooks.py`, a game input of every
  machine. No host or build stamp moves. What a game does is unchanged: `sdk_stamp` gives the same value for today's stamp.
y.
- **Proof:** `tests/test_legacy_compat.py` (synthetic, no ROM). An X68000 export of a listed release is upgraded; one of an
  unlisted release is converted in full. The test fails without the hook. The X68000 also joins the test that drives every
  machine's listed stamp. On a real game (Bubble Bobble, one disk, scratch library), the game was first converted by the
  1.11.2 tree. The new tree, with that tree's X68000 game stamp listed, said « exported by Retro-Recomp 1.11.2; its game code is
  listed as equivalent ». It rebuilt the export at scan level quick and passed the checks (0 interpreted opcodes), in 88 s
  against 183 s for the full conversion. The published executable is byte for byte the 1.11.2 one: the game code is the same.

## Every machine: the compiled-code cache (1.12.0)

- An upgrade or a Reconvert takes back the C objects compiled the time before wherever their inputs did not change
  (ccache 4.14.3, pinned beside the portable compiler; [BUILDING.md](BUILDING.md#compiled-code-cache)). Options ›
  Common › Disk space: on, one size for the whole cache (5 GB by default, the player's choice), « Clear the cache ».
  Measured 1 December 2026 on main `ba7270f8`, quiet PC, one conversion at a time, normal priority, the converter's own
  -j (24), standard level, one run each: the whole conversion without the cache, then with it the first time (empty) and
  the second time (an upgrade of the same game):

  | Game | Without | First time | Second time | Compile phase (first pass), without → second time |
  |---|---|---|---|---|
  | Mega Drive, Sonic 2 | 118.0 s | 122.0 s | **84.0 s** (−29 %) | 14.8 s → 6.2 s, and the 11.2 s training run skipped |
  | PlayStation, R4 | 219.9 s | 221.2 s | **159.3 s** (−28 %) | 58.6 s → 7.4 s |
  | Super Nintendo, Zelda ALttP | 157.3 s | 180.6 s | **119.1 s** (−24 %) | 18.0 s → 7.8 s, and the 18.7 s training run skipped |

  The second learning pass of the Mega Drive and the Super Nintendo (its build and training) is in their `discovery`
  phase: 39.6 s → 25.3 s and 53.3 s → 32.4 s. Filling an empty cache costs 1 to 15 %. The games built are byte for byte
  those built without the cache, in all three runs of each game (and on the Master System and X68000, measured earlier
  the same day).
- Mega Drive and Super Nintendo: the clang profile a training run measured is kept under the key of the game code; a
  build of the same game code (an upgrade whose host alone changed) uses it and skips the instrumented build and the
  1,800-frame training run.
- The cache is hashed by no stamp. `console16_optimization` (the recorded profile) is a game input of the 16-bit family:
  the game stamps of the CPS-1, CPS-2, Mega Drive, Neo Geo, PC Engine, PC Engine CD, PlayStation and Super Nintendo
  move; no host or build stamp. The game code generated is unchanged (only the Mega Drive's and Super Nintendo's
  training is skipped when a profile of the same game code is kept), so these stamps can be listed as equivalent.
- Windows only for now; Linux builds go without the cache.

## PC Engine and PC Engine CD: a cheaper frame (1.12.0)

Five more of our patches of the pinned engine (`14098c9`, unchanged), from the frame-cost study of 1 December 2026: the CD drive's clock returns at once when
nothing is due and is not advanced twice to one time (patch 9, two new copies, `native/pce_engine/scsi.cpp` and `adpcm.cpp`), the sync at the start of an
instruction is not repeated when the last one ended at that time (patch 10), the timer's clock is moved in place when no timer edge is due (patch 11), the CD
audio cursor's no-change test is made before calling it (patch 12) and the engine's bus-trace observer is called only when a tool of ours asks for it
(patch 13). Each changes the cost of a frame, never what it computes: CPU state, picture, PSG, ADPCM and CD audio output and checkpoints are byte-equal with and
without each patch ([UPSTREAMS.md](UPSTREAMS.md#pc-engine-our-patches-of-the-pinned-engine-190)). Game files: `native/pce_engine/` (two new files, three edited),
`native/pce_machine.cpp`, `native/pce_machine_internal.hpp`, `native/pce_snapshot.cpp`, `retrorecomp/pce_build.py`.

So **the game stamps of `pce` and `pcecd` move, and no other stamp does** (checked with `compilation_inputs.role_stamps` against main `b6cbce02`).
**PC Engine and PC Engine CD exports are converted again once.**

- Cartridge backup memory and disc saves in `datas/saves` are kept. Quick states of older exports are refused cleanly, as at every change of the game.
- **Shared base:** nothing moves. The PC Engine's qualification key is the engine revision, which does not change; the PC Engine CD shares no path.
- **Site side:** nothing.

## Exports of 1.12.0 in 1.12.1

1.12.1 moves every machine's game stamp once (knowledge.py now imports the store of the imported banks, the section
above); no host or build stamp moves, and no change alters what a converted game does. `LEGACY_GAME_STAMPS` lists the
game stamps of 1.12.0 (Windows and Linux) for all 27 machines, the X68000 included: every 1.12.0 export takes the quick
upgrade from the paths it already learned. Measured with `git archive v1.12.0`, the Windows stamps equal to the 1.12.0
entry of `assets/release-stamps.json`, the Linux fingerprints equal to those of the published Linux converter of 1.12.0;
1.12.0 already wrote every game-part key of today (`tests/test_legacy_request_shape.py` reads the real 1.12.0 tree).

- **Quick states:** no compatibility key is written ([the rule](#the-rule-the-previous-release-only)); the keys that hash
  a machine's game inputs move with the fingerprints, so a 1.12.0 quick state is refused cleanly on most machines.
- **Kept beside every game:** cartridge saves, written disk copies, backup memory, memory cards and ScummVM saves.
- Exports of 1.11.2 (and 1.11.1) are no longer listed: they convert again in full.

## Exports of 1.11.2 in 1.12.0

1.12.0 moves every machine's game stamp once (stamp algorithm v3, the sections above) and every host stamp (the identity
record and the cursor); no change alters what a converted game does. `LEGACY_GAME_STAMPS` lists the game stamps of 1.11.2
(Windows and Linux) for all 27 machines, the X68000 included (its SDK stamp is derived from the listed stamp): every 1.11.2
export, and every 1.11.1 export (the same stamps), takes the quick upgrade from the paths it already learned. Measured with
`git archive v1.11.2`, the Windows stamps equal to the 1.11.2 entry of `assets/release-stamps.json`, the Linux fingerprints
equal to those of the published Linux converter; the request shape 1.11.2 wrote is accepted (`GAME_KEYS_ADDED`,
`tests/test_legacy_request_shape.py`, which reads the real 1.11.2 tree).

- **Quick states:** no compatibility key is written ([the rule](#the-rule-the-previous-release-only)). The keys that hash a
  machine's game inputs or engine stamp move with the fingerprints, so a 1.11.2 quick state is refused cleanly on most
  machines; which ones still load was not established machine by machine.
- **Kept beside every game:** cartridge saves, written disk copies, backup memory, memory cards and ScummVM saves.
- Exports of 1.11.0 are no longer listed: they convert again in full.

## Exports of 1.11.1 and 1.11.0 in 1.11.2

1.11.2 changes only the converter's window (`gui_collection`, `front_end_view`): the game, host and build stamps of every
machine equal those of 1.11.1 (`assets/release-stamps.json`).

- **1.11.1 exports:** compatible with 1.11.2 (`compatibility.compatible_version`), on every machine; nothing is rebuilt.
- **1.11.0 exports:** `LEGACY_GAME_STAMPS` keeps the 1.11.0 game stamps of the twenty-two machines of 1.11.1 (the previous
  release's game stamps are the current ones, so they are kept one release longer rather than listed again): those exports
  take the quick upgrade, as in 1.11.1. The Mega Drive, the PlayStation, the PC Engine CD and the Game Boy Advance convert
  again in full once, unless 1.11.1 did it; the X68000 is never listed.
- **Quick states:** a 1.11.1 quick state loads, since nothing of a game changes; for 1.11.0, see the section below.

## Exports of 1.11.0 in 1.11.1

1.11.1 is a fix release. Its changes and the stamps each moves are in the sections below: the PlayStation and PC Engine CD
exports start again, the Mega Drive recognises more cartridges (every console's game stamp moves through the shared reader),
the looks of the 3D machines change (every machine's host stamp moves, the ScummVM runtimes are built again), and the Game
Boy Advance's interrupt return is fixed.

- **Upgraded (listed in `LEGACY_GAME_STAMPS`, the 1.11.0 game stamps, Windows and Linux):** Amiga 500, Amiga 1200, Atari ST,
  ColecoVision, Amstrad CPC, CPS-1, CPS-2, Game Boy, Game Boy Color, Game Gear, MSX, MSX2, MSX2+, Nintendo 64, NES, Neo Geo,
  PC Engine, Adventure (ScummVM), SG-1000, Master System, Super Nintendo, ZX Spectrum. Their only changed game inputs are
  `cartridge16` (what another machine than the Mega Drive reads is unchanged) and `megadrive_codegen` (its new step runs with
  the Mega Drive rules only): a game converted by 1.11.0 does what it did. The export is rebuilt with the new host (the 3D
  looks, the scanline rule) from the paths it already learned. Measured with the stamps of `git archive v1.11.0` (Windows equal
  to the 1.11.0 entry of `assets/release-stamps.json`; Linux equal to the fingerprints of the published Linux converter).
- **Converted again in full once:** the Mega Drive (header cases), the PlayStation and the PC Engine CD (their 1.11.0 exports
  did not start), the Game Boy Advance (interrupt returns) and the Sharp X68000 (never listed).
- **Quick states:** no compatibility key is written ([the rule](#the-rule-the-previous-release-only)). Which 1.11.0 quick states
  load in 1.11.1 was not established machine by machine; a state the new export does not accept is refused cleanly, never
  loaded wrong.

**Kept beside the game on every console:** cartridge saves, the copies of written disks, backup memory, memory cards and
ScummVM's saves. A « Resume last session » file that the new version does not load is set aside as `.last.old`, and the
game starts fresh ([HOST_KIT D38](HOST_KIT.md#d38)).

## PlayStation and PC Engine CD: their exports start again (1.11.1)

A PlayStation or PC Engine CD export ends with its disc, which the runtime finds from the file's last bytes (`psx_pack`,
`psx_session.c`; `pcecd_build`, `pcecd_pack.c`). 1.11.0 appended the identity trailer after it (the section « an export
carries its own identity »), and these exports stopped at start with « holds no PlayStation pack » (Arthur, 30 November
2026). Their profiles now say `identity_trailer = False`, as ScummVM's: nothing follows the disc.

- A copy of such a game without its report folder is still found again by the scan, but its rebuilt report does not say its
  version, so the multiplayer lobby asks for the original report folder (`CHECK_REBUILT`).
- Apply cover now works on these games (the section on the identity trailer); a 1.11.0 export, with a trailer after its
  disc, is refused with that reason until it is upgraded or converted again.

## Game Boy Advance: the interrupt return (1.11.1)

Player reports of 30 November 2026: Zapper, Zatchbell! Electric Arena, Yu-Gi-Oh! The Eternal Duelist Soul and Zoids Legacy
(good dumps) reached zero interpreted instructions, then failed the final check and were not built; the generated return
from an interrupt took a pending interrupt one instruction late (the details are in the section on the interrupt pending at
the return of another, below). Fixed by eight anchored patches (`gba_patches.py`); the Game Boy Advance game stamp moves and
its exports are converted again in full once. The fix was offered upstream (mstan/gbarecomp#133).

## Mega Drive: more cartridges recognised (1.11.1)

The Mega Drive now takes a header that starts after one space (` SEGA`: Phelios, Target Earth) and two headerless
Accolade dumps listed by SHA-256 (Ishido, Onslaught), and refuses Realtec cartridges and two headerless prototypes with
their reason. The reader that changes (`retrorecomp/cartridge16.py`) is shared, so every console's game stamp moves
although only the Mega Drive behaves differently: the release lists the 1.11.0 game stamps of the unchanged consoles
(`LEGACY_GAME_STAMPS`), whose exports then take the quick upgrade instead of a full conversion.

## Every machine on the kit: the looks on the 3D machines (1.11.1)

The F3 filters of the PlayStation and the Nintendo 64 (their graphics page) are pruned to the looks that suit a picture
drawn at an internal resolution (the owner's decisions of 30 November 2026, `HOST_KIT.md` D35):

- Scale2x and xBR smooth are no longer offered there: they are pixel-art filters. A saved one reads as sharp pixels and the
  file keeps its value until the player changes the row. The 2D machines' F3 cycle is unchanged.
- **Every machine:** the Scanlines filter draws no dark lines on a picture of more than 300 lines, as the CRT looks' beams
  already did. Pictures that change: the PlayStation's and the Nintendo 64's 480-line pictures, the X68000's high
  resolution (512 lines), Amiga interlace, the Atari ST's mono screen (400) and ScummVM's 640 x 480 games. Up to 300 lines
  (every other machine and mode, the MSX2's 228 and the CPC's 272 included; the Mega Drive and the Super Nintendo count
  their interlaced modes as 224 or 240 lines) the scanlines are unchanged.

- **The CRT looks keep the internal resolution** of the PlayStation and the Nintendo 64 (2x, 4x, 8x) on the graphics card:
  before, the pass rebuilt the picture at the console's size and showed one drawn pixel in sixteen at 4x. At 1x and on every
  2D machine the picture is unchanged, byte for byte.
- **A « CRT picture » row** on the graphics page of the PlayStation and the Nintendo 64: Internal resolution (the default,
  above) or Console resolution (the picture reduced to the console's lines by a true average first). New key
  `[<Console>.Video] crt_picture`; an export of the previous release ignores it. Two new strings in the game languages
  (« CRT picture: %s », « Console resolution »).

The shell changes (`rrhk_input.c`, `rrhk_events.c`, `rrhk_menu.c`, `rrhk_video.c`, `hostkit_internal.h`,
`rrhk_crts.inc`, `rrhk_crt_shader.inc`) and `native/scanlines.h`, so the host stamps of every machine on the kit move; `scanlines.h`, `rrhk_crts.inc` and `rrhk_crt_shader.inc` are also inputs of the ScummVM runtime (`scummvm_build.KIT_FILES`),
whose runtimes are built again. No game stamp moves.

## Game Boy Advance: an interrupt pending at the return of another (1.11.1)

Five player reports of 30 November 2026 (Yu-Gi-Oh! The Eternal Duelist Soul, Zapper, Zatchbell! Electric Arena, Zidane Football Generation, Zoids
Legacy, good dumps by their No-Intro CRC32): every pass reached zero interpreted instructions, then the final check against the engine's interpreter
failed on `generic` and no game was built. Four of them on the owner's shelf, and Aero the Acro-Bat, fail the same way from 1.11.0.

- **Cause (CPU fidelity of generated code, every Game Boy Advance game):** the generated return from an interrupt charged its cycles while
  interrupts were still masked, then restored the CPSR. An interrupt already pending at that moment (a second source raised during the handler) was
  taken one instruction of the interrupted code later than on the ARM7TDMI and in the interpreter, which take it at once. From there the two runs stayed a
  cycle apart. The defect is in our native code, not in the reference; the engine's code involved is the same at the pin since the Game Boy Advance
  came in, so exports before 1.11.0 have it too. The return of a BIOS call (`movs pc, lr`) had the same delay; it runs as the same generated code in
  the reference replay, so it never failed the check, but it was late against the console too.
- **Fix:** a pending interrupt is taken right after the CPSR is restored, after an IRQ handler and after a BIOS call (eight anchored patches,
  `gba_patches.py`; `docs/UPSTREAMS.md`). After a handler it is taken in a loop at the same level, never a nested call, so an interrupt source that
  stays raised does not grow the host stack (the interpreter's own IRQ return nested a level per return before; it uses the loop too now).
- **Checked:** `tools/gba_irq_return_selftest.py`, without a ROM: authored handlers with a second pending source, a source raised for 4096 returns
  (one host level) and a BIOS call's return, each equal to the interpreter instruction for instruction; without the fix all three fail. Zapper,
  Zatchbell!, Yu-Gi-Oh! and Zoids Legacy (four of the five reports) and Aero the Acro-Bat now convert with the final check passing, the native
  run ending where the reference already ended before the fix. Not checked: Zidane, whose Game Boy Advance dump was not available; a real game's
  BIOS-call return against the console.
- **What moves:** the Game Boy Advance **game** stamp (`gba_patches.py`), which moves in 1.11.1 anyway (`cartridge16.py`); host and build stamps equal.
  Every GBA export is converted in full once, as already planned for 1.11.1.

## Exports of 1.10.0 in 1.11.0

1.11.0 is the release of the light guns on the pad and in multiplayer, « Resume last session », custom settings per game, the colour
themes and the shared CPU budget of conversions. Measured between the 1.10.0 entry of `assets/release-stamps.json` and main `c1b05100`
with `tools/release_stamps.py`'s `tree_stamps()` (Python 3.14, Windows): **the game, host and build stamps of all 27 profiles move**,
so no export of 1.10.0 is current and `assets/release-stamps.json` shows none as compatible with 1.11.0. `LEGACY_GAME_STAMPS`
(`retrorecomp/stamp_inputs.py`) lists the 1.10.0 game stamps of eight consoles, checked against the published 1.10.0 converters on
Windows and Linux: their exports are **upgraded**, rebuilt at the quick level from the paths already learned (a failed upgrade falls
back to a full conversion, the earlier export staying in place meanwhile). The other consoles change what a game does or learns, so
their exports are **converted again in full once**. The sections below give each change and the stamps it moves.

No compatibility key is written for any release ([the rule](#the-rule-the-previous-release-only)): a quick state of 1.10.0 loads only
where its key did not move. The quick-state lines below are read from each machine's key and its inputs against the `v1.10.0` tag; no
state was loaded.

- **Game Boy, Game Boy Color:** upgraded (listed): only the cores a conversion takes changed and the Windows export gains its
  ROM identity marker. A 1.10.0 quick state is expected to
  load (its format, engine and state files did not change; not tested).
- **SG-1000, ColecoVision:** upgraded (listed): only how a conversion runs its checks changed. A 1.10.0 quick state is expected to
  load (layouts `sg1000-state-2`, `coleco-state-1` unchanged; not tested).
- **ZX Spectrum:** upgraded (listed): a snapshot converts to the same game (Manic Miner byte-identical before and after the change of
  order); `.tap` is a new input. A 1.10.0 quick state is expected to load (`zxs-state-2`; not tested).
- **Mega Drive:** upgraded (listed): the generated code is the same, and the upgraded export gains the second Justifier (it answers as
  unplugged until aimed, and no conversion route aims it) and the new host. A 1.10.0 quick state is refused cleanly (the gun block of
  the state grew).
- **Neo Geo:** upgraded (listed): no generated or native file of a Neo Geo game changes. A 1.10.0 quick state is refused cleanly (the
  key follows the build module, which changed; the layout did not).
- **Nintendo 64:** upgraded (listed): the upgraded export gains the Controller pak row, whose default is the memory pak 1.10.0 had. A
  1.10.0 quick state is refused cleanly (its key carries the engine stamp, host files included).
- **Master System, Game Gear:** converted again in full once (cartridge RAM and its save file, no bound on learned RAM windows, the
  Codemasters mapper, the ROM identity marker). A 1.10.0 quick state is refused cleanly (schema 2).
- **NES:** converted again in full once (cartridge work RAM on six more boards, MMC1 save RAM). A 1.10.0 quick state is refused
  cleanly.
- **Super Nintendo:** converted again in full once (the Super Scope's latch, the Justifier, the sound CPU's half-carry). A 1.10.0
  quick state is refused cleanly.
- **CPS-1, CPS-1.5, CPS-2:** converted again in full once (board source, generator revision 16). A 1.10.0 quick state is refused
  cleanly.
- **PC Engine, PC Engine CD:** converted again in full once (engine `14098c9`). A 1.10.0 quick state is refused cleanly; backup memory
  and disc saves are kept.
- **PlayStation:** converted again in full once (Beetle PSX `b76bfc5`, light guns). A 1.10.0 quick state is refused cleanly; memory
  cards are kept.
- **Game Boy Advance:** converted again in full once (bridged code runs like the interpreter, `SRAM_F_V` saves). Whether a 1.10.0
  quick state loads was not established.
- **Amiga 500, Amiga 1200:** converted again in full once (vAmiga v5.1). A 1.10.0 quick state is refused cleanly.
- **Atari ST:** converted again in full once (Hatari `36a8acf`, the mouse under rollback). A 1.10.0 quick state is refused cleanly;
  disk saves are kept.
- **MSX, MSX2, MSX2+:** converted again in full once (mapper choice, MSX-MUSIC, emu2413 1.6.4). A 1.10.0 quick state is refused
  cleanly (`msx-state-7`).
- **Amstrad CPC:** converted again in full once (the extended and thorough levels now learn long routes; standard and quick build the
  same game). A 1.10.0 quick state is expected to load in the new export (`cpc-state-1`; not tested).
- **Sharp X68000:** converted again in full once, as in every release (it is never listed). A 1.10.0 quick state is refused cleanly.
- **Adventure (ScummVM):** converted again once (the runtime inside the export changes). It has no F8 / F9 state; ScummVM's own saves
  are kept.

A refused state gives the loader's message; nothing else is lost. « Resume last session » is new: no last session of 1.10.0 exists.
**Kept beside the game on every console:** cartridge saves (the Master System's and Game Gear's are new, `.rrsram`), the copies of
written disks, backup memory, memory cards, ScummVM's saves.

## Master System and Game Gear: the game file says which game it is (1.11.0)

Their exports now embed the marker every other machine embeds (`[Retro-Recomp]` and the ROM's SHA-256), so that Compiled Games,
the multiplayer lobby and Delete game know them even without their report folder; Delete game refused them, report or not. A game
converted before has no marker until it is converted again. Nothing a game does changes.

## Super Nintendo: the Super Scope aims where the pointer is (1.11.0)

A Super Scope game that does not calibrate drew its sight well left of the mouse pointer (T2 - The Arcade Game, about 30
picture pixels): the gun latched dot x + 10 of line y - 3. It now latches dot x + 40 of line y + 1, as the hardware references
give, and T2 (USA) takes offsets of its own so that its sight sits on the pointer ([GUNS_16BIT.md](GUNS_16BIT.md)).

- **Games that calibrate** (most of them) absorb either value; they ask again at each start as before.
- **To get it, convert the game again**: the latch is part of the machine, not of the host shell, so an upgrade of the host is
  not enough.
- **Stamps:** the game stamps of md, snes, ng, cps1, cps2, pce, pcecd and psx move (`native/gun16.c`, `gun16.h` and
  `guns16.py` are among their shared inputs); no host or build stamp moves. Only the Super Nintendo behaves differently.

## Every machine on the kit: « Resume last session » (1.11.0)

A per-game F2 row, off by default: closing the game writes its last session to a file of its own, and the next start loads it.
The F8 quick state is never touched. A last session from another version is set aside and the game starts fresh.

- **Where the row is:** every machine on the host kit. It is absent on the Nintendo 64 and the PlayStation, and in Adventure
  (ScummVM). Details: [GAME_STATES.md](GAME_STATES.md), [HOST_KIT.md D38](HOST_KIT.md#d38).
- **Stamps:** every profile's host stamp moves (the shell, its catalogue strings, the adapters, the X68000's host); no game
  stamp moves. An upgrade of the host gives an export the row.
- **Quick states:** nothing changes for F8/F9 files.
- **Saves:** a state carries the cartridge RAM, an X68000's disks, a computer's files. A last session is therefore used once and
  removed by any start that does not load it, so a resume never brings back older progress than the game's saves hold.

## Every machine: conversions share the PC, checks and packing (1.11.0)

- No ceiling of eight conversions at once any more. « Automatic » (the new default) takes one game per processor core, a game
  waits for free memory according to its machine, and a number saved earlier stays until « Automatic » is chosen.
- Inside a conversion the compiler jobs and the replay pools follow one CPU budget, bounded by free memory.
- CPS-1, CPS-1.5 and CPS-2 replays follow it too (each conversion started four processes whatever ran beside it). Same builds and
  checks; the CPS-1 and CPS-2 game stamps move.
- Super Nintendo and Mega Drive: the native, reference and packed runs of a pass go side by side, and a later pass with the same
  routes, inputs and reference build reuses the reference runs of the earlier one (the report says so). Same comparisons.
  A pass whose list of build files misses one every build has reuses nothing: the reference runs again, with a log line.
- The delivered file is the replayed file: publication writes the replayed bytes instead of compressing a second time.
- An export is reused only when its file is the one the conversion replayed, or that file with covers applied over it;
  any other file is converted again.
- Options has « Convert at low priority » (off by default): the conversions, their compilers and their check runs then let your
  other programs use the processor first; the window and the games you start meanwhile keep their priority. Processor only.
- « Stop now » is no longer undone by games that join the queue while it is being obeyed, and a stopped run of reconversions
  no longer leaves the next one stopped.
- Discoveries received for a game are no longer set aside when the failure was a step running out of time (a busy computer
  does that): the game is still converted once more without them, and they are kept.
- Every machine's game stamp and build stamp move (`batch`, `freshness`, `platforms`, `packing`); host stamps do not.

## Master System and Game Gear: cartridge RAM and saves (1.11.0)

The Sega mapper's cartridge RAM (two 16 KiB banks switched in by `$FFFC`) is modelled, and kept in a save file beside the game,
`datas/saves/<game>-<cartridge>.rrsram` (format `RRSMSC1`, 32 KiB). Games that needed it start now (Shining Force II showed a
plain screen); games that save keep their saves. Code a game runs from that RAM goes to the counted interpreter. What moves:

- **Saves.** 1.10.0 wrote no cartridge save for these two consoles, so there is nothing to convert.
- **Quick states** (schema 2): a state of an earlier export is refused with its message, and nothing else is lost.
- **Multiplayer**: the state now carries the cartridge RAM, and a session plays on the host's save, written back to the host's
  file when the match ends cleanly (not in a Gear-to-Gear link session). Two PCs need the same export, as always.
- `core.py`, the adapter and the state files move the Master System and Game Gear stamps: convert a game again to get it.

## CPS-1.5: the test menu of the QSound boards (1.11.0)

The F2 DIP page of the CPS-1.5 sets gains **Service switch (the game's test menu)**, so that coinage, difficulty and the number of players can
be changed ([CPS1.md](CPS1.md#the-games-settings-the-test-menu)). The CPS-1 and CPS-2 game stamps move (the board source, the build and the
generator, `GENERATOR_REVISION` 15 to 16): their exports are reconverted by the next batch, and their quick states of 1.10.0 are refused
cleanly. Game saves are unchanged.

## CPS-2: spinner and paddle games (1.11.0)

Eco Fighters (6 sets), Puzz Loop 2 (3 sets) and the single-board `mvscjsing` convert ([CPS2.md](CPS2.md#spinner-and-paddle-games)). Same
stamps as above (CPS-1 and CPS-2 game stamps, and their host stamps through the adapter). No earlier export of these sets exists.
Their mouse also travels in a multiplayer match.

## Mega Drive: interleaved `.smd` files are read (1.11.0)

The Super Magic Drive copier's interleaved file, alone or in a ZIP, is put back in order in memory and converts like the
plain dump (same SHA, CRC, covers, library entries and shared paths). Before, it was refused. Nothing changes for a
plain dump, and an existing export needs nothing; `cartridge16.py` moves the game stamps that hash it.

## Mega Drive: two Konami Justifiers (1.11.0)

A game with the Justifier now reads two guns: player 1's, and player 2's from the second pad's stick or a second mouse
(HOST_KIT D37). Until it is aimed the second gun answers exactly as an unplugged one, so a one-gun game behaves as
before. `gun16.c` is shared with the Super Nintendo (whose behaviour does not change): the Mega Drive and Super Nintendo
game stamps and quick-state keys move.

## Master System and Game Gear: no bound on learned RAM windows, a reviewed dump (1.11.0)

- **RAM windows.** The banked engine compiled at most 4,096 RAM windows per ROM; the rest ran on the counted interpreter. The
  bound is gone, as on the machines of the Z80 chain: the journal the game writes (`native/learning.c`, `learning_posix.c`), the
  library and the generator keep every window. The report keeps `window_limit` (now null) and `windows_over_limit` (0). A shared
  record still holds at most 4,096 windows of a game: the player's conversion uses them all, the record carries the first 4,096,
  and a multiplayer recipe of such a game is refused with its reason.
- **Prince of Persia (Europe)** (CRC32 `BA6344FC`): its header names the Game Gear, so it was converted as one. It is now taken
  as a Master System game (`retrorecomp/sega_dumps.py`, keyed by the dump's SHA-256). An export of it made before as a Game Gear
  game is not upgraded: convert it again.
- **Sega Card dumps** (`.sc`) are read by their header, as `.bin` files (they were an unknown console).
- **Codemasters cartridges** (Micro Machines and the others, recognised by their header) get their own mapper: they showed a plain
  screen before. An export of one made before needs a conversion. Cartridges with the Sega mapper generate the same code.

`core.py` and the learning sources move every game stamp.

## Game Boy Advance: engine fixes, upstream and our own (1.11.0)

As our patches on the pinned engine (`gba_patches.py`, `docs/UPSTREAMS.md`); the first three from the upstream tour of 27 November (`mstan/gbarecomp`, pin unchanged):
- **`SRAM_F_V` cartridges** now get their save chip (before: none in the export, so the game could not save);
- **semi-transparent sprites** stay blended inside a window that turns colour effects off;
- **HALT** ends on a masked interrupt too.

- **Interpreted code now runs like the interpreter** (a **CPU-fidelity fix of bridged code that touches I/O**, in **every Game Boy Advance export** made before): the engine's bridge, which runs
  any code with no generated function, made its data accesses on the raw bus, so a DMA started from it stole its cycles late. The picture of the walk that showed it was unchanged; the sound's
  timing and work RAM differed from the interpreter. Checked: `tools/gba_bridge_selftest.py` (without the fix it fails) and, on Alien Hominid, an unused walk now equal to the interpreter.
- **Checks side by side:** the scenarios of a pass, the reference replays and the player's runs run in parallel within the core budget (`core_budget`), their results folded in scenario order. Checked on Alien Hominid against the sequential conversion: the same final checks, every pass, report counts, learned paths, game.toml, player rows and the same executable bytes. The time saved is not claimed yet (a timed A/B on a quiet PC is pending).
- **A trial switch, off by default** (`RETRO_RECOMP_GBA_STATIC_SCAN=1`): the engine's pointer-table scan ([GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md#static-candidates-a-trial-switch-off)).

What moves: the Game Boy Advance **game** stamp only (`728412e7602d` to `3b16b9d98187`, read against main `504e3748`); host and build equal; every GBA
conversion builds its recompiler again once. An export made before keeps its behaviour: a `SRAM_F_V` game needs a new conversion to save. Checked without
a ROM by `tools/gba_upstream_fixes_selftest.py` (the engine's own hardware code compiled with the patches: pass; without them it fails on the three points).
Not checked: the HALT change through a converted game (only the predicate the runtime asks); hardware fidelity beyond these points.

## Game Boy and Game Boy Color: the export carries its ROM identity (1.11.0)

A Windows export of these two consoles did not hold the ROM identity every other export embeds: one resource line was
missing from the build (Linux exports already had it). So **Compiled Games' « Delete game… » refused them**, and an export
whose conversion report was gone was nobody's: not listed, not found by the multiplayer lobby.

- A game converted or upgraded by this release carries it. A 1.10.0 export holds none until then.
- The change is a data resource of the program; the game's code and behaviour are the same.
- **Stamps:** `retrorecomp/gameboy.py` moves the `gb` and `gbc` game stamps; the 1.10.0 ones stay listed for the upgrade.

## Amstrad CPC: disks that did not start, and checks side by side (1.11.0)

- **Start command:** disks whose catalogue did not decide the command were refused. Numbered part files, a lone BASIC
  program with another extension and a reviewed table keyed by the disk's SHA-256 now decide them (`docs/AMSTRAD_CPC.md`,
  « The start command »): 13 more of the owner's 212 disks, and the 199 decided before keep their command.
- **Side by side:** the learning routes, the four comparison runs and the delivered file's replays run together within the
  core budget (`z80_chain_build.run_workers`). They write separate files and are read in the same order as before.
- **Extended and thorough levels:** the conversion now adds one (extended) or two (thorough) routes of 18,000 frames, learned,
  compared with the reference and replayed in the delivered file. Before, those levels converted as standard. Standard and quick
  are unchanged. Checked on Gryzor: 13,927 instructions interpreted on the long route by the standard export, 0 by the extended
  one, same final hashes (`docs/AMSTRAD_CPC.md`).

What moves: the Amstrad CPC **game** stamp only; host and build equal. A CPC export made before is converted again by the
next batch; its saves are kept, and a quick state of 1.10.0 should load (its binding hashes the layout, the system ROM, AMSDOS, the CRTC and the disks, none of which changed: read from the code, not tried).

## PC Engine and PC Engine CD: a newer engine, shorter builds, code found ahead of play (1.11.0)

The engine pin moves from `6bb848e` to `14098c9` ([UPSTREAMS.md](UPSTREAMS.md); runtime ABI 29 unchanged), with our patches of six engine files, its
`shared` module layout and, on standard HuCards, its static discovery ([PC_ENGINE.md](PC_ENGINE.md#static-discovery)). Game files: `retrorecomp/pce_build.py`,
`pce_conversion.py`, `native/pce_engine/` (two new files), `native/pce_machine.cpp` (a comment).

So **the game stamps of `pce` and `pcecd` move, and no other game stamp does** (`compilation_inputs.role_stamps` against the 1.10.0 entry of
`assets/release-stamps.json`; no build stamp moves). Their host stamps move too, for the engine's licence page (`licenses/pcenginerecomp.md` names the new
revision). **PC Engine and PC Engine CD exports are converted again once.**

- Cartridge backup memory and disc saves in `datas/saves` are kept. Quick states of older exports are refused cleanly (the engine revision is part of their key).
- **Shared base:** the PC Engine's qualification key is the engine revision (`pce_knowledge.engine()`), so the paths qualified on `6bb848e` become paths to check
  again until a conversion on `14098c9` reaches them. Paths of the maintainer's own campaigns are qualified at once: a campaign on the new revision after the
  release brings the base back. The PC Engine CD shares no path.
- **Site side, on the maintainer's word:** nothing in the record's format changed. After the release, purge the paths released for the old revision as for every
  release; the site learns the new revision from the published converter.

## Every machine on the host kit: custom settings per game (1.11.0)

A game can run on its own settings file, `datas/profiles/<name>`, when Retro-Recomp starts it with
`RETRO_RECOMP_SETTINGS=<name>` (decision [D36](HOST_KIT.md#d36)). Host files only:
- the kit's shell (`rrhk_input.c`, `rrhk_events.c`, `rrhk_main.c`, `rrhk_options.c`), `hostkit.h` and `hostkit_internal.h`;
- `native/game_options.h` (and its self-test `native/game_options_checks.c`);
- `native/runtime_catalog.inc` (two notices: « Custom settings », « Custom settings not found: default settings »);
- the CPS-1 / CPS-2, NES, Neo Geo, Game Boy / Game Boy Color and computer adapters (`rrhk_cps1.c`, `rrhk_nes.c`,
  `rrhk_ng.c`, `rrhk_gb.inc`, `rrhk_computer.inc`: their writes ask the kit's write-ready step; the Neo Geo's `aes` key goes
  to the base file).

So the **host stamp of all 27 profiles moves and no game stamp moves** (measured with `compilation_inputs.role_stamps`
against the 1.10.0 entry of `assets/release-stamps.json`: every game and build stamp equal): exports of 1.10.0 are upgraded
(rebuilt from their learned paths), never rediscovered, and the 26 host-kit machines get the feature with that upgrade.
ScummVM's host stamp moves only because it owns the shared host files; its runtime does not read the variable yet (its menu
line stays greyed).

- Nothing on disk is migrated. The base `datas/Retro-Recomp.ini` is unchanged and still used by every stand-alone start
  (double-click, the Linux launcher) and by every multiplayer session, which ignores the variable.
- A profile is created by the converter only. With it every setting is read from and written to the profile, including
  the Quit and Restart combinations, except the **base-only keys**, which stay in the base file: the interface language,
  which gamepad is which player, the audio output device, F12 recording and the Neo Geo AES/MVS key.
- A key added by a later release is missing from an older profile: it takes the kit's default there, not the base file's
  value. Unknown keys are kept.
- A named profile that is missing: the base file and a short notice. A profile that cannot be written: « Config
  unavailable », and the base file is not written instead. The profile must be a regular file: a folder of that name counts
  as a missing profile (`rrhk_input.c`, the same host stamp move).
- An export of 1.10.0 not yet upgraded ignores the variable (its host predates D36): the converter greys the menu line for
  it until it is upgraded.
- **The converter's half** (`retrorecomp/game_profiles.py`, an interface module: no stamp moves). Right-click a game, in the
  front-end or in Compiled games: a tick line « Custom settings ». Ticking it the first time copies the console folder's
  settings (`datas/Retro-Recomp.ini`, or on the Master System and Game Gear the former `SMSRecomp.ini` while no base file
  exists) into `datas/profiles/<executable name>.ini` without the base-only keys, under a `[Retro-Recomp.Profile]` header the
  game ignores (schema, system, identity, converter version); the player then sets things in the running game. Unticking keeps
  the file and ticking again uses it as it was. « Reset custom settings », there once the game has a profile, makes the copy
  again after a question, and is refused while the game the converter started still runs. No mark on the cover, no option in
  Options.
- Every start by Retro-Recomp (front-end and Compiled games' Play, the queue's Play) passes `RETRO_RECOMP_SETTINGS=<name>`
  when the line is ticked and the profile exists, and removes any value the converter itself inherited; a multiplayer session
  never passes it (`NEVER_IN_A_SESSION`); a double-click is untouched. The name is the executable's, with the same test as the
  game's (`profile_name_ok`, run against the vectors of `tools/hostkit_profiles/checks.c` in `tests/test_game_profiles.py`);
  a name that test would refuse (an executable called `CON`) gets a safe name made from it, the same every time.
- The tick is kept per executable in the library (`compiled-games.json`, `custom_settings`, written only for a ticked game).
  The line is greyed, with a short hint, for an export made by 1.10.0 or before (until its upgrade). Adventure (ScummVM)
  reads the variable too (next section). **Delete game…** removes the game's profile with its executable and report (`retrorecomp/game_removal.py`, an interface module: no stamp moves).
- One change without the variable: on a machine with a former preferences file (`legacy_ini`, the Master System and Game
  Gear's `SMSRecomp.ini`) and no `datas/Retro-Recomp.ini` yet, the first change of a sound option or combination now copies
  the former file first, as every other write of the kit already did (before, that write made a base file of one key and the
  former file's other settings were no longer read).
- Start-up only: no frame cost, physical latency not affected and not measured.

## Sony PlayStation: Beetle PSX updated to b76bfc5 (1.11.0)

The upstream tour of 27 November 2026 (item 4). The PlayStation machine moves from `71ee81e` to `b76bfc5` (43 commits): our two GTE
quick-state fixes are upstream now (our `beetle-psx-libretro#1035`), so their five replacements go; one `cpu.c` anchor re-fitted;
`psx_native` reads the new opcode macro; two MIT files of `libretro-common` join the compiled list. Upstream's changes a game sees:
GPU drawing time no longer depends on the renderer or the internal resolution (it matters for multiplayer), a CD-ROM FIFO cleared
when allocated, faster software drawing (not measured here).

**Panel** (28 November 2026, the 8 discs of the 1.7.6 exit, standard level, one at a time, Windows): Ape Escape, WipEout 2097
(PAL), Final Fantasy VII (3 discs), Metal Gear Solid (2), Soul Reaver, Castlevania SotN, R4 (NTSC-J), Gran Turismo 2 (Simulation
Mode): 8 of 8 converted, **0 interpreted instructions on all 16 routes**, the F8/F9 check passed on each, route warnings only the
two known stops of 14 November. Not done: a Linux run, a multiplayer run, a frame-cost measure.

**Consequences.** The emulated GPU timing changed upstream, so a game's frames differ from 1.10.0's: routes run a slightly different
number of instructions for the same frames, F12 hints and PlayStation shared paths of the earlier pin lapse
([COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md)), and **a PlayStation quick state of 1.10.0 is refused** (the state key hashes the
adaptation, and upstream added GPU timing to the state). Memory cards are not touched. An installation that holds Beetle at the 1.10.0 pin is brought to `b76bfc5` by its next PlayStation
conversion (the shared move of `pinned_checkout`; proved 28 November 2026 on a clean partial clone left at `71ee81e`: the
line « PlayStation: bringing Beetle PSX to its pinned revision. », then Ape Escape converted with 0 interpreted).

**Stamps:** the PlayStation game stamp (`psx_beetle.py`, `psx_native.py`) and host stamp (its notice `licenses/beetle-psx.md`
names the pin). The Nintendo 64's do not move.
## Sony PlayStation: light guns on the mouse (1.11.0)

Arthur's wish of 28 November 2026 (every light-gun game playable with the mouse). Beetle's GunCon and Justifier are now given the
player's pointer ([PLAYSTATION.md](PLAYSTATION.md#1-what-is-converted)): `psx_session.c` answers libretro's light-gun queries and
plugs the device of each port, `psx_main.c` reads a gun from the window's pointer or a script's row (`frame p1 p2 x y buttons`),
`rrhk_psx.c` declares the pointer (the kit's reticle and page) and checks a gun port as a gun, and the converter writes each port's
device from a reviewed table by serial (`retrorecomp/psx_guns.py`). A game not in the table is converted as before. The table
holds 41 serials: the US editions, then (after the gun review of 29 November 2026, G7 a) the European and Japanese editions of the
same games from Beetle's disc catalogue (`database/psx_games.inc`, Redump), with the same devices, and Die Hard Trilogy 2 (five
editions, the GunCon; it takes either gun). All but Maximum Force (USA) are listed, not tested.

**Measured** (Maximum Force USA, 28 November 2026): conversion 0 interpreted, every check passed; aimed shots pick the menu's
Mission 1 or Mission 2 panel. Beetle's own cursor put at the aimed points lands on them to a pixel (five points of a 256 x 240
picture), so the position reaches the core unchanged; the game itself reads the Justifier, not the GunCon.

**Stamps:** the PlayStation game stamp (`psx_session.c`, `psx_session.h`, `psx_main.c`, `psx_beetle.py`'s input accessor,
`psx_build.py`, `psx_conversion.py`, `psx_guns.py`) and host stamp (`rrhk_psx.c`). The quick-state key moves (session sources and
the adaptation): a 1.10.0 PlayStation quick state is refused, as already said for the Beetle update.

## Sony PlayStation: static discovery, an option off by default (1.11.0)

Arthur's go of 28 November 2026 after the Gran Turismo 2 trial. `--psx-static-discovery` and a check box of the PlayStation's
Options page (eight languages, its cost said) add native steps for the disc's code no route ran (`retrorecomp/psx_static.py`,
[PLAYSTATION.md](PLAYSTATION.md#static-discovery-an-option-off-by-default)). Off by default: a conversion without it generates the
same native steps as before (11 generated files byte-identical on Gran Turismo 2). Candidates are guarded like any step, never
recorded or shared, and reported apart.

**Measured** with the updated engine, on walks the conversions did not use: Gran Turismo 2's B-1 licence drive (9,500 frames)
614.4 M interpreted without, 0.54 M with; Ape Escape's long route (18,000 frames) 924.1 M without, 36.2 M with. Frames identical to
the interpreter on both walks and on the routes; the F8/F9 check passed with the option on (both games). Program without the disc
38.6 to 117.1 MB and 40.5 to 96.9 MB; conversion 238 to 393 s and 237 to 329 s.

**Frame cost: the option was slower, a choice of step is fixed.** The performance specialist timed the two Gran Turismo 2 builds of
the B-1 walk (night of 28 to 29 November 2026, quiet PC, one core, best of 3, off and on interleaved): with the option the game
was **slower**, 5.18 to 6.69 ms per frame while driving (+29 %), 4.22 to 5.19 over the whole walk (+23 %), although 614 M fewer
instructions went to the interpreter. The cause, read in the generated code: the option places code images of the disc over the
overlays the routes ran, so 74,177 addresses have several words (774 without it), and every entry into a step at such an address
chose its word by a binary search of the whole variant table (about 190,000 rows); a step is entered at each taken branch. The
table now keeps, per address of main RAM and the BIOS, where its rows start (filled at start-up): the choice is one read and at most
four comparisons (`psx_native.py`, the generated `rr_psx_native_table.c`). It changes no frame and no count: both builds converted again
(29 November 2026), 0 interpreted on their routes, F8/F9 passed, and on the B-1 walk the same counts as before (on: 2,414.6 M
native, 0.54 M interpreted; off: 1,800.7 M and 614.4 M), frames identical to the interpreter's and to the earlier builds'.
**Timed again** (29 November 2026, the same method, the new and the old builds in one pass; ms per frame while driving / over the
whole walk): new on 6.47 to 6.60 driving, 4.92 over the walk; old on 6.69 to 7.31 driving across the night's runs, 5.19 to 5.39 over
the walk. Off, three alternating runs each: medians 5.52 / 4.42 old and 5.53 / 4.43 new, so **no change without the option**. The
constant-time choice makes the option's build faster than every old run (by about 2 to 11 %, not pinned down), but **with the
option the game is still slower than without** (about +15 to 20 % driving, +11 % over the walk): the search was only part of the
cost, the rest is not established (code three times the size, and overlaid code split into short steps at its variant ranks, are
the leads, not measured). The option stays off by default; [PLAYSTATION.md](PLAYSTATION.md#static-discovery-an-option-off-by-default)
and the Options page's tip say it costs frame time.
Two more variants were tried on 29 November 2026 and neither was kept: *no candidate at an address code ran at* sent 143.8 M instructions of the
B-1 walk back to the interpreter (0.54 M without it); *the most-run word's step installed directly* kept every count and frame but showed no measurable
difference in frame cost (6.26 against 6.23 ms driving, 4.82 against 4.84 over the walk) for a larger program.

**Stamps:** the PlayStation game stamp (`psx_conversion`, `psx_native`, `psx_static`, `systems/psx.py`), moved anyway by the Beetle
update of this version; the variant choice moves it again (`psx_native.py`), for builds with or without the option. No host or
build stamp, no quick-state key from this change, no shared-path revision (`psx_knowledge.GENERATOR_REVISION` stays 1: the
recorded words are the same).

## Every machine: box-art searches ask as the game the dump is (1.11.0)

The cover search is in host files of every profile (`artwork.py`, `cover_sources.py`; measured with `tools/release_stamps.py`
`tree_stamps()` against main `504e3748`: the host stamp of the 27 profiles moves, and no game or build stamp but the PC Engine CD's,
below). The image an export embeds changes only where a search now finds one.
- A search made from the front-end or a game card asks as the game it was converted from: the row's source, else the file its
  report names, when still on disk (ScreenScraper then knows it by its hashes); when gone, its name (an arcade board's MAME
  set, so ArcadeItalia and the exact MAME edition are asked). Before, 601 of Arthur's 606 Game Boy rows searched by title only.
  It takes the conversion's own search (`artwork.resolve_cover`, one code path) in a **boxes-only** mode: no title-screen or
  game-image catalogue or image is fetched to be thrown away.
- A host that does not answer twice in a row (timeout, connection, server error; a « not found » never counts) is skipped by
  every search of the converter for 10 minutes, so a queue pays two timeouts, not one per game.
- GitHub's hourly API limit (60 requests without an account) is remembered until the reset time GitHub gives: the libretro
  catalogues are not asked again, exact file names still are, the conversion log says until when, and the front-end's
  details line says « GitHub's hourly limit reached: search again after HH:MM » (8 languages) instead of silent misses.
- libretro's own thumbnail server (`thumbnails.libretro.com`), which answers « not found » to everything, is no longer asked.
- PC Engine CD: its IGDB platform is `turbografx-16-slash-pc-engine-cd` (IGDB's own page, read through its archive of
  6 November 2026); the profile said « none ». Its game stamp moves with the profile, as it already does with the PC Engine
  engine in this release.

## ZX Spectrum: `.tap` tapes, and a conversion that uses the PC's cores (1.11.0)

- **`.tap` tapes** (and a ZIP of one) are converted: loaded on the reference machine, then snapshotted
  ([ZX_SPECTRUM.md](ZX_SPECTRUM.md#8-tapes-tap)).
- **The order of a conversion:** the start choice, the comparison and the packed replay take their processes from the common
  CPU budget; the first generation runs beside the start choice, and the game is built beside the comparison. What is built
  does not change: Manic Miner's report checks and its executables, compressed or not, were byte-identical before and after.

**Stamps**: the ZX Spectrum's game stamp; nothing else. ZX Spectrum exports of 1.10.0 are **upgraded** (their game stamp is in
`LEGACY_GAME_STAMPS`: a snapshot converts to the same game).

## MSX family: the firmware search proposes one machine's set (1.11.0)

- **« Find firmware in a folder »** picks the MSX, MSX2 and MSX2+ BIOS files that belong to one machine (by SHA-1, MAME 0.289's lists)
  and ticks them, instead of leaving them all unticked when a folder holds several machines' files; a field that holds C-BIOS is replaced
  like an empty one ([MSX.md](MSX.md)). With a real BIOS filled in, MSX and MSX2 cartridges boot it instead of C-BIOS: clear the field to
  keep C-BIOS.
- **The MSX, MSX2 and MSX2+ fields of Options** name the usual files and their size, in the eight languages.
- **An MSX2+ disk game with C-BIOS chosen as your own BIOS** is refused before anything is built, and the refusal names the search.
- Stamps: the MSX, MSX2 and MSX2+ game stamps move (the refusal and the C-BIOS check); their games need no reconversion for this.

## Linux: Fedora and containers (1.11.0)

Three things a Bazzite player met in a Fedora 45 Distrobox. `fontconfig` and the Xft library are in the package lists of the
converter and of [LINUX.md](LINUX.md) (Debian and Ubuntu, Fedora); the OpenGL ES package is `libglvnd-devel` from Fedora 45
(`mesa-libGLES-devel` before, and on Rocky and Alma), and the check looks at the header files, not at the package name; without
`pkexec` (a container) the message prints the `sudo` command to run in a terminal. CMake installs on Linux now go to `lib/` (`-DCMAKE_INSTALL_LIBDIR=lib`):
the static SDL2 was in `lib64/` on Fedora, where the converter did not look, and « Prepare them now? » came back for ever; when
the check still fails after a build, the message names the missing file. A Debian or Windows install is unchanged and stays valid.

**What moves.** Only the build stamp of every console (`retrorecomp/toolchain.py`; the ScummVM FreeType install is in `lib/` too,
`scummvm_build.py`); no game stamp and no host stamp. No generated game changes.

## Every machine on the host kit: a game window that cannot be drawn says why (1.11.0)

On Linux in a container without the graphics card's user space (a Fedora Distrobox made without `--nvidia`), a game window
could open, stay unpainted and close without a word. The shell's start (`native/hostkit/shell/rrhk_main.c`, a host file)
now does three things:
- It writes each window, renderer and texture step to the game's log (`datas/logs/games/`): the video driver SDL chose, the
  renderer asked for, and SDL's error when the step gives nothing. The renderer line names the video driver.
- It tries SDL's software renderer when the graphics card's renderer is missing or gives no texture.
- When Wayland gives no picture at all, and the player set no `SDL_VIDEODRIVER`, it tries X11 once. The game then runs with
  the « Software rendering » notice instead of closing.

**The host stamp of every profile moves; no game or build stamp moves** (`compilation_inputs.role_stamps` on 9936665e and on
the branch). Exports of 1.10.0 are upgraded, never rediscovered. `tools/hostkit_renderer_selftest.py` checks it.

## Every machine on the host kit: light guns aim with the pad, one gun per player, two mice (1.11.0)

A light-gun game (the Light Phaser, the Zapper, the Super Scope, the Menacer, the Justifier) can now be aimed with a pad as
well as the mouse ([HOST_KIT.md D37](HOST_KIT.md#d37)):
- The left stick or the d-pad moves the crosshair. A fires, B shoots off the screen, and L1 held moves more slowly. The gun
  follows whichever of the mouse and the pad was used last.
- While the pad aims, its directions and gun buttons go to the gun, not to the game's pad. Speed Off on the F2 gun page gives
  the pad back.
- A two-gun game reads player 2's gun from pad 2. With two mice on Windows or X11, each mouse aims its own gun.
- The mouse alone plays as before.

Host files only (`native/hostkit/`, the shared catalogue `native/runtime_catalog.inc`), and the converter's list of base-only
keys gains `[Mice]`. **The host stamp of every profile moves; no game or build stamp moves.** Exports are upgraded, never
rediscovered. `tools/hostkit_guns_selftest.py` checks it with virtual pads and injected mice.

## Every machine on the host kit: a pad game keeps its pad, every gun shoots off the screen (1.11.0)

Two fixes from the review of the light guns ([HOST_KIT.md D37](HOST_KIT.md#d37)):
- A game where the gun is only an option (NES Operation Wolf, Bayou Billy, the Super Mario Bros. + Duck Hunt cartridges;
  T2, Body Count, Tin Star, Lamborghini American Challenge on the Mega Drive and the Super Nintendo) starts with pad aiming Off: the pad plays the game again, the mouse still aims, F2 turns pad aiming on.
- The pad and a second mouse can shoot off the screen on every gun, so the Justifier and the PlayStation guns reload: B (the
  right button) on a gun with a trigger only, Y (the mouse's side button) on the others.

Host files (`native/hostkit/`, `native/runtime_catalog.inc`): **the host stamp of every profile moves.** The NES catalogue's
new list moves the **NES game stamp** (`nes_catalog.py`, `nes.py`, `nes_runtime.py`); the 16-bit catalogue's field
(`guns16.py`) moves the Mega Drive and Super Nintendo game stamps. A setting saved on the F2 gun page is kept.

## Amiga, Atari ST and X68000: the host's mouse in a multiplayer match (1.11.0)

In a match the computer's mouse now moves for everyone with the host's mouse. Before, the mouse stood still in a match. The
host captures it with a click in the game window, as alone. Each frame's movement and both buttons travel as the host seat's
pointer (session ABI 10, the same field as the light guns), and every PC's computer reads that pointer, on frames run again
after a correction too. A guest's mouse moves nothing in one controller per player.

The change sits in host files:
- `native/hostkit/adapters/rrhk_computer.inc`: `x_session_mouse` for the LOCAL, and `player_mouse` in a session;
- the session branches of `rrhk_amiga.inc` and `rrhk_atarist.inc`;
- the X68000: `rrhk_x68k.inc` and `native/x68000_reference/reference_host.c`, whose `input_state` now answers the mouse in a
  session.

**The host stamps of the Amiga, the Amiga 1200, the Atari ST and the X68000 move. So do those of the MSX, the Amstrad CPC and
the ZX Spectrum, which include `rrhk_computer.inc` but read no mouse in a match. No game or build stamp moves, except the
Atari ST's (next section).** Exports are upgraded, never rediscovered. The X68000's quick-state key hashes `reference_host.c`, so it moves: an X68000 quick state of 1.10.0 is refused cleanly.

The proof uses `tools/netplay_game_smoke.py`: 2 seats, rollback, a scripted mouse, on Atari ST Battle Chess, Amiga Arkanoid
and X68000 Arkanoid Revenge of Doh. The seats stay equal. Changing the host's mouse changes the game; changing the guest's
changes nothing.

## Atari ST: the mouse under rollback (1.11.0)

Two parts of the mouse's state were outside the rollback snapshot, so two PCs could drift apart once the mouse moved in a
match: the movement Hatari had not polled yet (some frames have no poll at 60 Hz and in monochrome) and the remainder of
Hatari's halving of the vertical movement in medium resolution. Both are now saved, restored, part of the digest and empty
when a match begins. Alone, nothing changes.

The session (`atarist_session.c` and `.h`), `atarist_snapshot.h` and the adapted Hatari (`atarist_hatari_rollback.py`, one
change in `src/retro/gui_event.c`) change: **the Atari ST's stamps and its engine identity move**, and its qualified paths
wait again. `tools/atarist_snapshot_check.py` runs two authored programs for this, without a ROM (`mouse60`, `mousemed`):
both fail on the earlier code and pass with the change. One narrow case is left: a rollback across a switch between low and
medium resolution can halve one movement differently.

## Every machine on the host kit: light guns in a multiplayer match (1.11.0)

A light-gun game can now be played in a match (Arthur, 28 Nov 2026). Before, it was refused. The lobby picks how its guns
are played:
- **One gun, turn by turn.** This is the default for every gun game. Only the player whose turn it is aims, and the gun goes
  with the turn.
- **A gun and a pad at the same time.** Seat 1 aims, and seat 2 plays its pad (Duck Hunt).
- **Two guns at the same time.** Seat 1 aims gun 1, and seat 2 aims gun 2 (Lethal Enforcers I and II).

The modes other than turn by turn come from a reviewed table keyed by the dump's SHA-256 (`retrorecomp/netplay/gun_modes.py`).
The host can choose another mode in the lobby for a game the table does not know. Each seat's aim, from the mouse or the pad,
travels with its inputs and is the same on every PC, on frames run again after a correction too. A player's own menu never
changes it.

The pipe goes to **session ABI 10**: HELLO says how many guns, and LOCAL and RUN carry the pointers. The datagrams go to
**PROTO 4** (FLAG_POINTER), and the lobby to **version 5** (the pick's gun mode). A peer on an older release is refused at
the version check, as for every change of these versions. Files:
- the host kit: `hostkit.h`, `hostkit_session.h`, `shell/rrhk_session.inc` and `shell/rrhk_main.c`;
- two adapters: `adapters/rrhk_sms.c`, where in a session the Light Phaser ignores this PC's menu and takes the left border
  from the frame being run, and `adapters/rrhk_nes.c`, where in a session the Zapper ignores this PC's menu.

**The host stamp of every profile moves; those of the Master System, the Game Gear and the NES also move through their
adapters. No game or build stamp moves.** No conversion reads the netplay package. Exports are upgraded, never rediscovered. The checks are:
- `tools/hostkit_session_selftest.py`: one gun and two guns, a forged pointer, a correction, and a menu opened during a
  correction, with its positive control;
- `tests/test_netplay_guns.py`: the pipe, the wire, the mapper, the rollback driver and the lobby.
- gameplay, on two PCs (29 Nov 2026): Arthur hosted on his PC with a guest on a ThinkPad on the home network, with the
  test executable of commit 2fa2e63f. He played Shooting Gallery on the Master System (turn by turn), then the other gun
  games. His verdict: « fonctionnel en multi », « bien réactif ». That is his impression of the feel, not a latency figure;
  no latency was measured.

### The gun modes a game can play, from one count (after the review of 28 Nov 2026, G3 and G4)

- **One count of guns.** Before, the count had three sources, and they disagreed. A Mega Drive Justifier dump outside the
  table (Lethal Enforcers Europe or Japan, Gun Fighters Europe) was offered « turn by turn », and the launch then refused it
  because the game said two guns. Now `retrorecomp/guns16.py` gives the count for the Mega Drive and the Super Nintendo: the two
  Mega Drive Justifier games read two guns. The adapter reads it as `RR16_GUNS`, as the Super Nintendo's already did. The report
  writes it as `peripheral.guns`, and the lobby reads it from there, as it reads the PlayStation's `light_guns`. A two-gun game
  plays two guns, and nothing else. The reviewed table keeps only what no machine can know: a one-gun game whose second player
  plays a pad (Duck Hunt). Its three two-gun rows are gone, and every regional dump gets the right mode.
- **Only the modes a game can play.** Before, the host could choose « two guns » on a one-gun game, where seat 2's aim was
  dropped. The host could also choose « a gun and a pad » on the Mega Drive or the Super Nintendo, where the gun takes port 2,
  so seat 2's pad did nothing. Now the lobby offers only what the game can play (`gun_modes.choices`), with a line saying why the
  others are missing, and refuses the rest with a reason, all in the eight languages. « A gun and a pad » needs a machine that still
  reads port 2's pad beside its gun: the new profile field `netplay_gun_pad` (the Master System, the NES, the PlayStation). The
  game confirms it at launch: HELLO's new bit `RRHK_CAP_GUN_PAD`, from the adapter's `pointer_keeps_player2`, one gun only.
  `session_pipe.check_hello` refuses « one controller per player » for a one-gun game without that bit. Making T2 on the Mega
  Drive play seat 2's pad on console port 1 is a later item for the Mega Drive.
- **Session ABI stays 10** (not released yet): the bit uses a spare capability. An export converted before this change has no
  bit, so the launch refuses its « gun and pad » with that reason: convert it again.
- **Stamps.** The host stamp of every profile moves (`hostkit_session.h`, `shell/rrhk_session.inc`), and the Mega Drive's also
  moves through `adapters/rrhk_md.c`. The Mega Drive and Super Nintendo game stamps move through `guns16.py` and `console16.py`
  (the report's `peripheral.guns`; the generated `RR16_GUNS` of the two Mega Drive Justifier games is now 2, which the adapter
  already used). The same `guns16.py` change carries `GunGame.optional` and the generated `RR16_GUN_OPTIONAL`: a game that plays
  on the pad, the gun being an option (T2 and Body Count on the Mega Drive; T2, Tin Star and Lamborghini American Challenge on
  the Super Nintendo), which the Interface's G1 reads. No conversion reads the netplay package.
- **Checks.**
  - `tests/test_netplay_guns.py`: the count, the modes offered, the refusals, the HELLO net, and the profiles against the adapters.
  - `tests/test_multiplayer_view.py`: the host's choice shows only the modes offered, with its line, and a refusal says why.
  - `tools/hostkit_session_selftest.py`: `RRHK_CAP_GUN_PAD` with one gun, never with two, with its positive control.

### Your own reticle, a slow mouse on Linux and the gun page's language (after the review of 28 Nov 2026, G5, G8 and G13)

- **Your own reticle follows your hand (G5).** Before, in a match, the crosshair of the gun this seat holds was drawn where
  the RUN put it, so it trailed the mouse by the input delay. Now it is drawn at this PC's aim as last sent, and the other
  guns' reticles stay the RUN's. It is display only. The machine still gets the RUN's pointer, the shot lands where the RUN
  says, and nothing of it enters a state or a digest. A game that draws its own cursor (the Scope and Menacer titles) keeps
  it where the machine has it. This changes how the crosshair feels, not a measured latency: no figure is claimed.
- **A slow mouse on X11 (G8, part 2).** XInput2's raw values are fractional under libinput. Before, each event was cut to a
  whole pixel, so a slow high-DPI mouse could lose its movement in two-mice mode. Now each mouse carries the fraction to its
  next report. This has not been tried on a real X11 desktop yet: the loop check sends half-pixel reports through the same
  entry point the X11 layer calls. Parts 1 and 3 of G8 wait for Arthur's two-mice test.
- **« Scope turbo » is translated (G13)** in the game menus' five languages; the locales of the other three have it too.
- **Stamps.** The host stamp of every profile moves: `hostkit_internal.h`, `shell/rrhk_session.inc`, `shell/rrhk_pointer.c`,
  `shell/rrhk_mice.inc` and `native/runtime_catalog.inc`. No game stamp moves, and the session ABI does not change.
- **Checks.**
  - `tools/hostkit_guns_selftest.py`: half-pixel reports move a gun as far as whole ones (case « two »). A match's reticle is
    drawn at this seat's aim while the machine keeps the RUN's, and at the gun's own pointer again once a frame is played
    alone (case « reload »). Both have a positive control.
  - `tests/test_hostkit_guns.py`: the session draws only its own gun locally, the fraction is carried, and the gun page has
    no untranslated line.

**Fixed before the release: a gun match went out of step in the rollback tier.** A gun game never reads the pad word of port 2
(the gun is plugged there), but a frame run again after a correction was given the second seat's word. The Super Nintendo keeps
that word in its state, so the two PCs differed (Lethal Enforcers). A frame run live and a frame run again now follow one rule
(`shell/rrhk_main.c` `reads_port2`, used by `shell/rrhk_session.inc`). Host shell files only: **the host stamp of every profile
moves again; no game or build stamp moves.** Checked on Lethal Enforcers (USA) with `tools/netplay_game_smoke.py`, 1800 frames,
30 ms and 5 ms of jitter: one gun (three runs), both guns (two runs) and the delay tier (one run) stay in step. The session
self-test now sends a port 2 word to its two-gun game and fails on the old rule.

The same rule covers the other games that keep a gun on port 2: **Mega Drive** gun games and **PlayStation** games with two
guns. Their replayed frames were given the second seat's word too; neither was converted or run again for this fix. A Mega
Drive gun game had passed the rollback tier before it. Nothing was tried on two real PCs.

## Multiplayer: a game copied without its report is named, not « not found » (1.11.0)

On 29 Nov 2026, a guest's lobby said « Not found: this player must convert the game ». Yet the guest's PC had the game's
executable, byte-identical to the host's. Only the executable had been copied, without its `datas/reports/<game>` folder.

The collection now finds such an executable by the dump's marker it carries. It recreates a minimal report beside it,
marked `rebuilt` (that is the interface's part). An executable without the identity trailer (the next section), which means
any export made before it, says only two things:
- the dump's SHA-256;
- on most machines, its converter version, in the menu label.

For such an executable, the converter version as a field, the simulation identity (engine, run options, generated sources),
the firmware, the gun modes and the seats are only in the original report. The lobby never rests on the executable's own hash: exes built at two
folder paths differ, and the files a game reads beside it (firmware, discs) are not in it. So the lobby now says what is
wrong instead of « not found »:
- **A rebuilt report with no simulation identity** gets the new check « Report rebuilt from the exe, which does not say its
  version: this player must copy the original datas/reports folder or reconvert » (`mp_check_rebuilt`). It is never « same
  game ».
- **A rebuilt report that holds a whole identity** is compared like any other. Every 1.11.0 export embeds that identity in
  its trailer (next section), and the rebuild copies it.
- **An executable whose report is not there at all**, because the collection could not recreate it (a read-only folder, for
  example), gets « Report missing and could not be recreated: this player must copy the game's datas/reports folder »
  (`mp_check_no_report`).
- **A readable original report** beside them always decides.
- **Master System and Game Gear exports carry the marker since 45109af2; Game Boy and Game Boy Color exports are being given
  it.** An older export of those machines, without its report, cannot be identified, so its row is not listed and the check
  stays « not found ». The not-found text now reads « Not found: this player must convert the game, or copy it with its
  datas/reports folder ». Every export with an identity trailer also carries the dump's SHA-256 there.

Both new checks are in the eight interface languages. They block « I'm ready » like a missing game, and a launch is refused
as not owned.

- **The lobby goes to version 6:** the new statuses `CHECK_NO_REPORT` and `CHECK_REBUILT` of `retrorecomp/netplay/control.py`,
  in an answer and in the roster. Version 5 was never published, but a converter built from a commit before this change
  cannot join a room of one after it, either way: the version check refuses it.
- **No game, build or host stamp moves.** The netplay package, `multiplayer_view.py`, `i18n.py` and the locales are
  interface files.
- **The checks:** `tests/test_netplay_lobby.py` and `tests/test_multiplayer_view.py`:
  - a lone executable, a row with no machine and an unreadable report;
  - a minimal rebuilt report, then an original one beside it;
  - a rebuilt report with a whole identity (same game, then another converter version);
  - the wire round trip, and a status out of range refused.

  Their positive controls (the old answer) fail on `(4, 0, None) != (6, 0, None)` and `(3, 64, …) != (7, 0, None)`.

## Every machine: an export carries its own identity (1.11.0)

A datas folder that was not copied must repair itself (Arthur, 29 Nov 2026). Since 1.11.0, the batch appends to every published
executable the report fields the lobby compares: its **identity trailer**. The collection's rebuild of a lost report copies
them back, and the lobby then compares the rebuilt report like the original (the section above).

- **What it holds** (`retrorecomp/export_identity.py`): the report's own `version`, `system.id`, `rom.sha256`,
  `simulation_identity`, the firmware records (their SHA-256 only), the light-gun fields (`light_guns`, `zapper`,
  `peripheral` type, device and guns) and the player fields (`input_players`, `qualification_scope.controls`). Nothing else:
  no title, cover, path, date or stamp. The lobby compares the simulation identity, and a game stamp could not replace it,
  since it also hashes the cover and the title.
- **Where:** at the very end of the file, as `[Retro-Recomp-identity]`, NUL, the JSON's length, NUL, the JSON
  (`{"schema": 1, "report": {...}}`), NUL. The reader reads the last 64 KiB only, and a damaged or unknown trailer counts as
  none.
- **When:** after packing, so the bytes the conversion replayed stay exactly as they were, and before the receipt and the
  hashes are taken. The receipt and `packing.published` are the final file's. The report's `identity_trailer` gives the
  trailer's size, the hash of the file and the hash of the program without the trailer (`program_sha256`). The freshness
  check takes « the replayed file with its trailer » as the replayed file (`freshness.published_was_replayed`).
- **What else keeps it:**
  - Apply cover sets the trailer aside like ScummVM's pack, changes the program only, and puts the trailer back byte for byte.
  - The dump's marker is still found: the trailer's magic does not contain the byte string `[Retro-Recomp]`.
  - Delete game and the collection's checks accept such a file.
- **ScummVM gets no trailer** (profile `identity_trailer = False`). Its Game.exe ends with the pack of the game's files, which
  ScummVM finds from the file's last 24 bytes, so nothing may follow it. It is not a multiplayer machine either.
- **Apply cover on a disc game (1.11.1).** A PlayStation or PC Engine CD game holds its disc the same way (its runtime reads
  the file's last bytes) and now takes a cover: the disc is set apart and appended byte for byte after the rewritten program,
  its offsets moved, every disc file checked identical ([BOXART.md](BOXART.md#applying-a-cover-to-an-exported-game)).
  Exports of 1.11.0 of these two machines, with a trailer after their disc, are refused with that reason (they do not start);
  the upgrade publishes them again. `cover_apply.py` is an interface module: no stamp moves.
- **Exports made before it** carry no trailer. A report rebuilt for one of them stays « rebuilt, which does not say its
  version » (`CHECK_REBUILT`) until the game is upgraded or converted again.
- **Stamps:** the game stamp of every console moves (`batch.py`, `freshness.py`, `systems/__init__.py`, the new
  `export_identity.py`; `systems/scummvm.py` for ScummVM). Those stamps already move in 1.11.0, so it costs nothing more. No
  host or build stamp moves: the packer still runs through `publishing.compact_executable`, and `publishing.py` and
  `packing.py` are unchanged. Exports listed in `LEGACY_GAME_STAMPS` are upgraded as before, and the upgrade ends with the
  trailer. `cover_apply.py` and the netplay package are interface files.
- **The checks:**
  - `tests/test_export_identity.py`: the record and nothing more, read, split and the program's hash, damaged trailers, a
    report rebuilt from the trailer compared like the original, the freshness check, and the batch's publication (receipt,
    current at the next batch, a machine without a trailer);
  - `tests/test_cover_apply.py`: the trailer kept by a cover and by its undo.

  Three positive controls fail as they should, each with its part undone: freshness ignoring the trailer, Apply cover
  dropping it, and the batch appending nothing.
- **Real conversions** (29 Nov 2026), each with its trailer, its receipt equal to the final file's hash, and a hidden start of
  300 frames:
  - an NES game on Windows, packed and with « Compress games » off;
  - a Mega Drive game packed, with its packed replay; the next batch finds it current;
  - a Game Boy game, then the same export given the 1.10.0 game stamp, which takes the quick upgrade and ends with the trailer;
  - an NES game on Linux (WSL Debian 13), packed.

## Adventure (ScummVM): libmad's security fixes (1.11.0)

The MP3 decoder of the adventure runtime is built with Debian's two security fixes of libmad 0.15.1b (DSA-4192-1 / DLA-1380-1:
CVE-2017-8372, CVE-2017-8373, CVE-2017-8374), carried in `native/scummvm/libmad/` and pinned by SHA-256
([SCUMMVM.md](SCUMMVM.md#the-audio-decoders)). The decoders are built again once, then each family's runtime; authored MP3 frames decode
to the same samples as before. An existing adventure export gets them when it is converted again.

**What moves.** Against main `3351a19a`, only the Adventure (ScummVM) stamps: game (`947f653d933d` to `e297bc541bce`), build
(`b06dae7b8e0d` to `2af2d2dc6753`) and host (`80f4d75665dd` to `13f626339570`; the notices are host inputs). Every other machine's
stamps do not move.

## Adventure (ScummVM): the screen effect on the Retro-Recomp page (1.11.0)

The adventure runtime gets its sixth patch (`0006-retrorecomp-screen-effect-row.patch`): a « Screen effect » row with the effects of
Ctrl+F3, the CRT style greyed without a CRT effect, and the scaling list in the menus' language. The settings and their keys do not
change. It reaches an existing adventure export when it is converted again.

**What moves.** Against main `57f673a8`, only the Adventure (ScummVM) game stamp (`ebb1c61cf80d` to `d00a99b8a14c`); the host stamp and every other machine's
stamps do not.

The Spanish menu-language label of that page was cut off (« Idioma d...s menús: »); it is now « Idioma del menú: » (patch 0002,
text only). The Adventure (ScummVM) game stamp moves again (`46255e783856` to `947f653d933d`, against main `5b8dbc53`); nothing
else.

## Adventure (ScummVM): CD images of PC games (1.11.0)

An adventure's CD can be added as an ISO or as BIN and CUE: its files are taken from the image, its audio tracks become WAV
files, and a disc that no machine claims is refused with the reason instead of « Unknown console »
([SCUMMVM.md](SCUMMVM.md#what-the-converter-does)). Existing exports are not concerned. The Adventure (ScummVM) game stamp
moves (its numbers are in the next section, which counts both changes).

## Adventure (ScummVM): custom settings per game (1.11.0)

The adventure runtime gets its fifth patch (`0005-retrorecomp-game-profiles.patch`, docs/HOST_KIT.md D36): with
`RETRO_RECOMP_SETTINGS`, the `[Adventure]` settings are read from and written to `datas/profiles/<name>`; `Retro-Recomp.ini`
only ever takes the menu language, and the game's `scummvm.ini` keeps its own lines for those settings. Without the variable
nothing changes: checked byte for byte against a runtime without the patch. The converter's « Custom settings » line is no
longer greyed for adventure games exported from now on ([SCUMMVM.md](SCUMMVM.md#custom-settings-per-game)).

**What moves.** Against main `504e3748`, only the Adventure (ScummVM) game (`5fe724e2ede7` to `ebb1c61cf80d`) and build
(`da1e496eceb2` to `0f7aad579f33`) stamps; the host stamp and every other machine's stamps do not.

## Adventure (ScummVM): CRT looks, a pause when the window is not in use, pads, and the audio decoders (1.11.0)

**Audio decoders.** Ogg Vorbis, FLAC and MP3 are decoded now (libogg 1.3.5, libvorbis 1.3.7, libFLAC 1.4.3 from their pinned tags, libmad 0.15.1b from its pinned
tarball: `scummvm_build._build_codecs`, notices in `licenses/audio-decoders.md`, pins in `docs/UPSTREAMS.md`). Before, a game with CD tracks ripped to `.ogg` or
compressed speech (`MONSTER.SOG`) had no sound; checked with a control runtime without the decoders: Sam & Max 0 seconds of 41 with sound against 21, Monkey Island
(CD) 0 against 35 (`docs/SCUMMVM.md`, "The audio decoders"). The detection runtime has none (it plays nothing).

**What changes.** The ScummVM runtime of the adventure executables gets its fourth patch (`native/scummvm/patches/0004-retrorecomp-crt-looks.patch`):
the host kit's CRT flat and CRT curved looks (off unless the player chooses one with Ctrl+F3 or has the style stored), a **CRT style** row (soft, sharp,
arcade) on the Retro-Recomp page, the game's real rows as beams in the 4:3 rectangle, Direct3D 11 asked first on Windows, a pause while the window is
not in use, and a pad plugged in later (or left alone by an unplugged one) taken at once. No LCD look is offered. `docs/SCUMMVM.md`, "The CRT looks,
pause and pads", has the rules and the checks.

**Direct3D 11 for every adventure exe.** On Windows each adventure exe now asks SDL for Direct3D 11 first, looks off included, as the other machines' exes do (the CRT looks'
graphics-card pass draws on it). A `SDL_RENDER_DRIVER` set by the player wins and SDL falls back to its other renderers; before, SDL's default order was used (Direct3D 9 on
the PC that made the checks). Same pictures and menus; an old graphics driver may behave differently.

**The pause.** The game stops while its window has no focus (main thread only; mouse, wheel and pad axes are dropped meanwhile; focus back, a close and a quit end the
wait). The engine is not paused, but its play time is put back as it was (SCI's `GetTime` and the saves do not see the absence); an engine that counts time by the clock, Kyra's
timers, still does (`docs/SCUMMVM.md`).

**What moves.** `compilation_inputs.role_stamps` of the 26 machines, this branch merged with main `0fe376d8` against main alone: **only the Adventure (ScummVM) stamps**, and
no other machine's game, host or build stamp differs: game `62cde252a328` to `c098b04676be` (patch 0004, the profile, the build script), host `78d5e3abcc08` to `a0e027d44c65` (the two
new notices, CRTS and the audio decoders: a notice is a host input of the machine that embeds it) and build `4f15d57bb31e` to `da1e496eceb2` (`scummvm_build.py`). The kit's four CRT
files (`scanlines.h`, `scanline_sdl.h`, `rrhk_crts.inc`, `rrhk_crt_shader.inc`) are inputs of every machine already and are unchanged. (Against `assets/release-stamps.json` of 1.10.0 every
host stamp already differs on main; the numbers above are to be recomputed when this and other ScummVM work are merged together.)

**Exports.** An adventure executable of 1.10.0 is converted again once when its game stamp is checked (the runtime inside it has no CRT look, no pause and the
old pad rules); no other export is. The stamps of 1.10.0 are not listed as compatible for this machine. Saves are ScummVM's own, in `datas/`, and are kept.

## Commodore Amiga 500 and 1200: vAmiga v5.1; the Core built once, routes side by side (1.11.0)

**vAmiga v5.1.** The pin moves from `f51a6bf` to `6b213ea` (v5.1, 25 November 2026). Our pull requests #1036 to #1039 are in it, so two
carried fixes are dropped (`Texture::clear` writing past the picture on short PAL lines; AGA drawing a dual playfield of priority above
4 as transparent). The other 129 replacements apply unchanged, the generator is at revision 3 and the paths are qualified again (the pin
is the key). v5.1 adds an experimental MCP server inside the Core, off by default and never started by an export; its new gamma
settings leave the plain RGB palette we use unchanged. An installation keeps the vAmiga checkout of 1.10.0 in `.deps`: the first Amiga
conversion fetches v5.1 into it (a network connection, once); a checkout carrying edits is refused as before.

**The Core is compiled once.** The reference build exports its vAmiga libraries and each game links them: nothing of a game enters the
Core (the native steps, their defines and the quick-state key are the session's and the player's). The three phases of routes
(reference, native, packed copy) run side by side, as many as the conversion's core budget and the free memory allow (about 200 MiB
a route), with their results kept and judged in route order. The compiler's job count follows the same budget.

**Checked (v5.1).** Between the two pins the CPU, Paula, CIA, Agnus and memory sources do not change; the display changes are our own
two fixes. The display, Blitter, CPU-vector and rollback self-tests pass on v5.1. Five games converted at the standard level with
1.10.0 and with this change (Lotus 2, Superfrog, Turrican 2 on the Amiga 500; Pinball Illusions, Alien Breed 2 on the Amiga 1200)
give the same measures (native code, CPU fidelity, liveness, native entries; Pinball keeps the same small counted fallback) and the
same 21 replay files (traces, resload logs, frames) byte for byte.

**Checked (the Core once, routes side by side).** Lotus 2 and Pinball Illusions converted with and without it give the same measures
and the same 21 replay files byte for byte. A converted game rebuilt from the same generated code and payload with the Core linked
prebuilt, or compiled in its own tree, gives the same executable byte for byte (but for the build folder's name and the compile
date). A route run peaks at about 120 to 165 MiB; 200 MiB is counted. Conversion times are to be compared on a quiet PC.

**Stamps** (against main `ce76743d`): the Amiga 500 and Amiga 1200 game and host stamps (the host's is the vAmiga notice naming the new
pin). No other machine. Existing Amiga exports are converted again once; a quick state of an earlier build is refused cleanly (its key
follows the game stamp), and cartridge saves and files are kept.

## Atari ST: a blank save disk; routes side by side (1.11.0)

**A blank save disk.** Every exported ST game has a formatted, empty 720 KiB floppy beside its own disks, in drive A after
Ctrl+Alt+Page Up or Page Down, for the games that save to a separate disk. Its writes go to the game's `disk-writes.bin` under an
index of their own, so the file of an earlier export is read as before. Nothing of it reaches the machine until the player inserts it:
the routes of a conversion never do.

**Routes side by side.** The reference runs, the native runs and the replays of the packed copy run as many at a time as the
conversion's core budget and the free memory allow (200 MiB a route counted), their results kept and judged in route order. The rule
of the TOS autostart is unchanged: it is dropped on the first route whose boot never reaches the desktop, and that route and the ones
after it run again.

**Exports.** The Atari ST game and host stamps and the engine identity move (`atarist_session.c` is hashed): exports are converted
again once, every Atari ST qualified path waits for a new proof, and a quick state of an earlier build is refused cleanly. Disk saves
are kept.

## Nintendo 64: a Controller pak row; the routes side by side (1.11.0)

**The pak of each pad.** Each player's gamepad page of an exported game starts with a row **Controller pak** (memory pak, the
default; Rumble Pak; none), kept per game in `pak.cfg` and applied at once; a multiplayer match plays the host's four
([NINTENDO_64.md](NINTENDO_64.md#4-in-the-game)). Before, a player could not get a Rumble Pak at all. Headless runs never read
`pak.cfg`, so a conversion's checks run with the memory pak, as before.

**Side by side.** A conversion's reference runs, native runs and compressed-copy replays of its routes run side by side within
the core budget, the free memory (1.2 GB a run, measured on two games) and at most four game processes on the graphics card, and
the compression runs beside the native runs. Results are kept and judged in route order.

**Checked** (28 November 2026, Windows, llvm-mingw, an RTX 3090, a PC busy with other conversions). Super Mario 64 converted at the
Standard level with both routes side by side in each phase (their start and end times overlap): the conversion passes its own
comparisons (native runs, compressed copy and restart against the reference), and each reference route replayed alone afterwards on
the same reference player gives the same trace and observations byte for byte. The time gained is not measured yet; a timed
comparison on a quiet PC is to follow.

**What moves** (`compilation_inputs.role_stamps` of the 27 profiles against main `2c0d9fcf`): the **Nintendo 64 game stamp**
(`rrhk_n64.inc`, `n64_player.c`, `n64_conversion.py`), and **the host stamp of every machine** (the game catalogue and the locales
gain four strings). No build stamp. The Nintendo 64 quick-state key carries its engine stamp, host files included, so it moves with this host change: a 1.10.0 state is refused cleanly. Existing Nintendo 64 exports are **upgraded** (their 1.10.0 game stamp is in
`LEGACY_GAME_STAMPS`: the pak row's default is the memory pak 1.10.0 had, and headless runs never read `pak.cfg`); their saves are kept.

## Super Nintendo: the Konami Justifier, one or two guns (1.11.0)

Lethal Enforcers (USA) takes the Justifier ([GUNS_16BIT.md](GUNS_16BIT.md)); before, its conversion stopped on "Unsupported
console gun". The gun code is shared by the 16-bit machines (`native/gun16.*`, `retrorecomp/guns16.py`), so the game stamps of the
machines that hash the 16-bit converter (Mega Drive, Super Nintendo, Neo Geo, CPS-1, CPS-2, PC Engine and its CD,
PlayStation) and, through `metadata.py`, every host stamp move. The Mega Drive's and the Neo Geo's 1.10.0 game stamps are in
`LEGACY_GAME_STAMPS`, so their exports are upgraded; the others are converted again once with this release's other changes.
Quick states: see the summary at the top of this release; cartridge saves are unchanged.

## Atari ST: Hatari 36a8acf, the MFP's input lines (1.11.0)

The pin moves from `c453b85` to `36a8acf`, mainly for the upstream rework of the MFP's GPIP inputs (input bits follow the lines only
where the direction register says input; the FDC and HDC interrupt lines share bit 5; the blitter's line is cleared on reset). Our
replacements apply unchanged. The rollback snapshot now saves the hard disk controller's interrupt line, as Hatari's own snapshot does.

**Checked.** The saves, hardware (49 measurements agree, the same 2 recorded differences), snapshot, sweep-guard, CPU-vector and
prefetch checks pass. Eight games (Turrican II on TOS 1.04; Captain Blood, Lethal Xcess, Operation Stealth, Kick Off 2, The Lurking
Horror, Battle Probe and Bomb Jack on EmuTOS) converted with both pins: every one validates; picture and sound are identical on every
frame of every route, and so is the generated code. Turrican II's traces are byte for byte the same. On the seven EmuTOS games one bit
differs: GPIP bit 3 (the blitter's line, no blitter in this machine) now reads 1, EmuTOS reads it while booting and keeps it, so one
data register on some frames and four bytes of RAM differ. A two-seat rollback match on Bomb Jack (restart, state save and load)
keeps equal digests.

**Exports.** The Atari ST game stamp and engine identity move (converted again once, qualified paths pending again, quick states of an
earlier build refused). An installation's Hatari checkout in `.deps` is brought to the new pin on the next conversion (network, once).

## Super Nintendo: the half-carry of the sound CPU's 16-bit addition (1.11.0)

The SPC700's `ADDW YA,dp` set its half-carry flag one case too often: the pinned core adds 1 to the low 12 bits, so H was also
set when they sum to exactly $FFF. It is now the carry out of bit 11, with no carry in (`snes_spc.word_add_half_carry`, a patch of
the pinned body that fails closed; `SUBW` keeps its `+ 1`, which is the carry of the two's complement). Upstream corrected the same
line later (`e741bd4`); the pin does not move. The compiled and the interpreted step share the body, so the conversion's comparison
could not see it, and the sampled vectors hold no case on that boundary. `tools/snes_spc_selftest.py` now runs five word-arithmetic
cases with values from the manual on both steps (one fails without the patch); the 256-case sample of each SPC700 family still shows
no difference of semantics. That a game was affected was not observed; gameplay and sound were not compared.

**What moves** (`compilation_inputs.role_stamps` of the 27 profiles against main `504e3748`): **only the Super Nintendo game stamp**,
so each Super Nintendo export is converted again once. No host or build stamp, and this change does not move the quick-state key (the 16-bit gun changes of this release do, so a
1.10.0 state is refused: see the summary). The compiled
sound operations are part of the simulation identity, so a multiplayer session needs both players' games converted by the same
release. Cartridge saves are unchanged. Qualified paths of the base keep (the pinned revision is their key).

## Nintendo NES: cartridge work RAM on six more boards, MMC1 save RAM, checks side by side (1.11.0)

**Guarded cartridge RAM.** Code run from the work RAM at `$6000-$7FFF` of MMC4 (10), Namco 163 and 175 (19, 210),
Sunsoft-4 (68), VRC3 (73) and VRC7 (85) stayed on the counted interpreter: these boards were missing from the list of plain
RAM windows (`rr_nes_ram_peek`, `native/nes_ram.inc`). They are in it now, with their enable registers respected
(`tools/nes_windows_selftest.py`, 14 authored cases, NTSC and PAL; it fails without the change). No game was seen running
code there.

**MMC1 work RAM bank.** A cartridge with CHR ROM drives that ROM's address lines from the CHR registers. The pinned engine
also took bit 4 of them as the work RAM bank on any MMC1 whose header allows 16 KiB or more, and an old iNES 1.0 header
allows 32 KiB: with more than 64 KiB of CHR ROM the game's work RAM then split in two as the graphics banks changed. Seen on
Zelda II (USA): in a scripted run the engine wrote the same pages to two banks, where the cartridge has one 8 KiB chip. Only
CHR ROM up to 64 KiB (SZROM) takes bit 4 now (`nes_machine._mmc1_ram_bank`, our patch; `tools/nes_mmc1_selftest.py` has
seven authored cartridges for the geometry, and one fails without the patch). **Cartridge saves:** the `.sav` keeps its size
and its first 8 KiB, which is what these games now read; a save the old engine wrote into the second bank would not be seen
any more (none was observed: in the run, the pages from `$7000` up stayed in the first bank).

**Checks side by side.** A conversion's reference runs and the replays of the delivered file run together, within the
conversion's share of the PC (`core_budget`). The runs that learn stay one after the other. At the extended and thorough
levels the reference now runs once, on the final build, instead of in every pass. What is compared is unchanged.

**What moves:** the Nintendo NES game stamp (`nes.py`, `nes_machine.py`, `native/nes_ram.inc`), so each NES export is
converted again once, and **the NES quick-state key** (it hashes `nes_ram.inc` and the staged `hw_mapper.c`); an older quick
state is refused cleanly. No host or build stamp, no other machine.

## MSX family and the Z80 chain: R-Type's mapper, emu2413 1.6.4, run pools on the CPU budget (1.11.0)

- **R-Type (MSX).** Irem's own board is a sixth mapper (`rtype`): 16 KiB banks, 4000h-7FFFh fixed to bank 0Fh, a write in 7000h-7FFFh
  selects the bank of 8000h-BFFFh (bit 4 set: bits 0-2 of the upper half; clear: bits 0-3). An image is taken as that board only when it
  is larger than 256 KiB with an "AB" header at 3C000h and an INIT in 4000h-7FFFh (`msx_rom.rtype_header`), and the mapper probe tries
  `rtype` only then, so no other cartridge's choice can move. Written from the documented behaviour (MSX Resource Center wiki); ten
  fixtures in `msx_hardware_checks.c`. Audit of a player's library (every image over 256 KiB in ten console folders and the firmware
  folder): the layout matches R-Type and two Nowind DOS ROMs, which also have a header at 0 or 4000h, so their verdict does not change.
- **MSX-MUSIC (FM) on the MSX and MSX2**: a cartridge that names the YM2413's signature ("OPLL") gets the internal MSX-MUSIC, with
  C-BIOS's music ROM or the player's own 16 KiB MSX-MUSIC ROM (one setting for the three machines, found by the firmware search);
  a reviewed table can keep a game on the PSG, and is empty ([MSX.md](MSX.md#2-how-the-conversion-works)). Every other cartridge
  converts as before: the same BIOS source and programs without the chip. A game with FM embeds emu2413's notice.
- **emu2413 1.6.4** (commit `a1d5120`, was v1.5.9; the upstream branch is `develop`), vendored unmodified for the MSX2+'s MSX-MUSIC;
  `msx_opll_state.inc` is generated again (two new rate-converter fields). Its `OPLL_save_state` is a raw copy of the structure with its
  pointers, so the field-by-field copy stays. The quiet step passes `msx_music_checks` against the new `OPLL_calc`. The NES keeps its own
  v1.5.9 copy.
- **Run pools on the CPU budget** (MSX, MSX2, MSX2+, SG-1000, ColecoVision, CPC; the ZX Spectrum sizes its own, see its section): the fixed 2 to 4 runs side by side are now
  `z80_chain_build.run_workers`, the share of `core_budget` bounded by memory (128 MB counted per run, an estimate). The count changes how
  long a phase takes, not what it finds. No time was measured.

**FM checked** (28 November 2026): Aleste and Tetris convert with MSX-MUSIC (0 interpreted once learned, native, reference and packed
equal). Counted on the reference: 27,820 and 3,147 writes reach the chip in their attract, with key-ons, and the sound differs from the
same run without the FM ROM (the positive control). Penguin-kun Wars 2 converted with a real MSX-MUSIC ROM, but broken, the mapper
probe choosing `konami`: fixed by the confirmation run (next section). Converted again after it (`ascii16`, 0 interpreted once learned,
equal to the reference, packed and quick states), its stage map shows, and it writes nothing to the FM chip. The eight cartridges are listed in [MSX.md](MSX.md#2-how-the-conversion-works).

**Checked** (standard level, empty library, 28 November 2026): R-Type converts (the probe picks `rtype`; attract and play 0 interpreted,
equal to the reference and in the packed file, quick states pass; its play route shows level 1 being played). Family Stadium Professional
Baseball (MSX2+, MSX-MUSIC) converts, and the reference built with emu2413 1.5.9 gives the same sound and picture hashes as with 1.6.4
over 3,600 frames of attract and play; without the FM ROM the sound hash differs on both (a positive control). Flicky (SG-1000) converts.
No time was measured; gameplay and hardware fidelity are not claimed.

**What moves** (against main `4eaa8d39`): the **game** stamp of the seven chain machines. MSX, MSX2, MSX2+ and CPC exports are converted again once; SG-1000 and
ColecoVision exports are **upgraded** (their 1.10.0 game stamps are in `LEGACY_GAME_STAMPS`: only the run pools changed for them); the
**host** stamp of the MSX and the MSX2 (their notice list gains emu2413's, for a game with MSX-MUSIC). No build stamp. **Quick states:** the MSX family's layout is `msx-state-7` (the MSX2+'s chip image changed; the layout is shared), so
an MSX, MSX2 or MSX2+ quick state of 1.10.0 is refused cleanly, with a message. The SG-1000's, ColecoVision's, ZX Spectrum's and CPC's
state keys follow their own rules, unchanged by this. Cartridge saves and copies of written disks are kept.

## MSX family: the mapper choice confirmed by a longer run, and broken runs refused (1.11.0)

The mapper probe's 300 frames are little more than the BIOS's start-up, and a wrong mapper passed every check: the native bodies and the
reference interpreter run the same broken program, and the one liveness gate asked only that the picture changed once. Penguin-kun Wars 2
converted as `konami` into red stripes.

- **Confirmation** (`msx_build.confirm_mapper`): the probe's choice is played 1,800 frames with a play route's keys and joystick. It gives way
  only when it does not work: more than 5,000 unmapped reads (every working run of 139 cartridges stayed under 320), or never past
  the start-up (silent and ending on a picture the first 360 frames showed). Then the other mappers that wrote to a register of theirs are
  played the same way, and a working one is kept.
- **Gate** (`msx_conversion.check_game_runs`, mapper cartridges): a route with more than 20,000 unmapped reads, or no route past the start-up,
  refuses the game with a sentence.

**Checked** (reference interpreter, 139 mapper cartridges of a player's `msx1` and `msx2` folders): five change mapper (Animal Land, King
Knight, Girly Block, Andorogynus, Penguin-kun Wars 2), each from a black screen, the BIOS's screen or garbage to its own pictures; five
are refused, each on C-BIOS's « No cartridge found » or a black screen (Harryfox Yki No Maoh, Tumego 120, The Eidolon, Mirai, Super
Load Runner); every other choice is unchanged. A rule on silence alone was rejected: three games (Daiva Story 4, Haja no Fuin, Super
Laydock) wait silently on a correct menu where another mapper makes noise over garbage. Not shown: that a kept game plays to its end.

**What moves:** the game stamp of the MSX, MSX2 and MSX2+ only.

## Sharp X68000: replays side by side within the shared CPU budget (1.11.0)

The converter asks `core_budget` at each phase: for its compiler jobs, and for the replays it runs side by side (counted at 160 MiB
each; 32 MiB for the interpreted reference and 76 MiB for the compressed game were measured on one small disk set). Each main
native run now runs beside the exploration routes, and the compressed copy's replays get one worker per run (they were one short).
The runs, the comparisons and their order of judgement are unchanged. No conversion-time gain is claimed: nothing was timed.

## Sharp X68000: a blank disk for your saves (1.11.0)

Every export of up to nine disks carries `user.xdf` after the game's own disks: a blank Human68k 2HD floppy written by the
converter from the format's parameters, inserted only by the player (Ctrl+Alt+Page Up / Down), never at start and never by the
automatic disk changes. The game's identity, its recorded paths and its saves on its own disks are unchanged. The
X68000 game stamp moves, so exports are rebuilt; a quick state written by an earlier export of the same game is refused
(the disk set it records has one disk less).

## Sharp X68000: the first byte of an ADPCM voice (1.11.0)

A game that arms its ADPCM DMA channel before it starts the chip no longer loses the first byte of the voice (two samples, and
the decoder's starting step: some voices came out weak). Reference and native player share the machine, so the fix applies to
both; it changes the sound of such games, and the X68000 game stamp moves.

## Exports of 1.9.1 in 1.10.0

1.10.0 is the release of the six new machines (ZX Spectrum, SG-1000, ColecoVision, Amstrad CPC, Game Boy Color, PC Engine CD)
and of the CRT and LCD looks. Measured between the `v1.9.1` tag and rc-1100 `a31ff377` with `compilation_inputs.role_stamps`
(Python 3.14, and 3.13.5 for the Linux converter): **the game, host and build stamps of all 21 profiles of 1.9.1 move**, so no export
of 1.9.1 is current; six profiles are new and have no export of 1.9.1.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| Feedback kinds 28 to 31 reserved (`native/runtime_feedback.h`) | **all 21**: the header is a game input of every console | none | the Mega Drive and Super Nintendo keys move (they hash the header) |
| The storage check expects player 1's S key (`native/lazy_data_checks.c`, a self-test source) | all 21 (the check is in the `ALL` group; no game compiles it) | none | the Mega Drive and Super Nintendo keys move |
| The Z80 chain has no learn bound (`native/banked_emitter.inc`, `native/z80_learned_set.h`, `z80_chain_build`) | all 21 (the emitter is in the `ALL` group; only the Z80 chain machines read it); the generated files are equal for any game under the old 4,096-window bound | none | the Mega Drive and Super Nintendo keys move (`banked_emitter.inc`) |
| The Z80 chain: bus cycles, contention, NMI, costs, 16-bit ports; the TMS9918A and the AY-3-8910 as modules; shared glue and build helpers | sms, gg (`z80_chain`, `cpu`, `z80_timed`, `z80_timing`; the same rendered text), msx, msx2, msx2plus (also the modules and the glue) | none | MSX keys unchanged (`msx-state-6`) |
| Firmware and other machines' files refused, the MSX1 sniff (`cartridge16`, `msx_rom`, `systems/*`, `x68000_media`, `amiga`) | all 21 (`cartridge16`); the MSX family, x68, amiga, a1200, pce and gb for their own file | none | unchanged |
| The test-run data guard (`paths.py`, `toolchain.py`) | all 21 (`paths`) | the build stamp of all 21 (`toolchain`) | the Amiga, Atari ST and Nintendo 64 keys move (they hash the engine stamp, all roles), and the X68000's in a packaged converter |
| Game Boy: the variant of the engine for the Color (`gameboy*`, `systems/game_boy`) | gb | none | unchanged |
| PC Engine: the disc machine and its snapshot, compiled out of a HuCard (`pce_*`, `pce_build`, `pce_conversion`) | pce | none | **the PC Engine key moves** (it hashes `pce_machine.cpp`, `pce_main.c`); refused cleanly |
| PlayStation: CHD discs (`cd_chd`, `chd_native`, `psx_disc`, `psx_pack`) | psx | none | unchanged |
| Amiga: the detection chooses the install's slave (`amiga`, `amiga_whdload`) | amiga, a1200 | none | **the Amiga key moves** (it hashes the engine stamp) |
| Quick states: no compatibility key for any release (`console16_state`) | cps1, cps2, md, ng, pce, psx, snes | none | Mega Drive and Super Nintendo: the 1.7.4 key is gone |
| CRT and LCD looks, pad hot-plug, the sprite option's row | none | **the host stamp of all 21** (the shell, `scanlines.h`, `scanline_sdl.h`, `display_settings.h`, `game_options.h`, `retro_menu.h`, `runtime_catalog.inc`, the adapters, `licenses/crt-lottes.md`) | unchanged |

**Game stamps: the class of each console's change.**
- *Cannot change a generated game* ((a): a comment, a self-test, a refusal): feedback (comment), paths, lazy_data_checks, cartridge16, the
  Game Boy and Amiga detection, `systems/*`, `x68000_media`, `gbc_hardware_checks`, `neogeo_controls_checks`.
- *Changes how the game is built, not what it does* ((b)): `runtime_feedback.h` (two immediates of one range check), the Game Boy variant,
  the PC Engine disc path (compiled out of a HuCard), the PlayStation CHD reader, the Z80 chain refactor for sms and gg.
- *Changes what a game does or learns* ((c)): the Z80 chain learn bound for the MSX family (and the chain machines), the removal of the
  compatibility key (quick-state acceptance).

**Evidence:** `native/runtime_feedback.h`: the same game converted before and after, same folder path: sms, gb, pce and msx differ in the
two bytes of the guard, nes is identical, md differs in the guard and the key, snes is not reproducible run to run (its sources are equal).
Game Boy: Tetris and Super Mario Land identical, 133 and 136 files. PlayStation: Soul Blade, WipEout 2097 and Destruction Derby 2 give a
byte-identical game from their CHD and from their CUE/BIN set. Amiga: Lotus 2 replays seven traces byte for byte. Z80 chain: the emitter,
the step loop and the reference copy rendered for sms and gg have equal SHA-256 in both trees; Flicky and Actman generate equal files below
the old bound. This evidence was taken on earlier mains of the cycle, each for its own change; the head added tests, documents,
`console16_state`, the CHD files and the PlayStation merge since.

**What a 1.9.1 export becomes.**
- **Upgraded, not rediscovered** (the previous game stamp is listed in `LEGACY_GAME_STAMPS`): Master System, Game Gear, Game Boy, NES,
  Mega Drive, Super Nintendo, Neo Geo, CPS-1, CPS-2, PC Engine, Game Boy Advance, Nintendo 64, PlayStation, Atari ST, Amiga 500, Amiga
  1200, Adventure (ScummVM). Rebuilt at the quick level from the paths already learned; the generated code is the same; the host part is
  the new one (the CRT and LCD looks, a pad plugged in during play).
- **Upgraded, not rediscovered:** MSX, MSX2 and MSX2+ too (their 1.9.1 game stamps are listed in `LEGACY_GAME_STAMPS`): the A/B of
  v1.9.1 against the release head gives the same generated code, learned patterns and frame rows on Nemesis (MSX), Aleste (MSX2) and
  Family Stadium Professional Baseball (MSX2+); only the copied runtime and host-kit sources differ, as in every 1.10.0 build.
- **Converted again once:** the Sharp X68000 (its request carries an SDK stamp derived from the game stamp; the game's code does not
  change).
- **Quick states:** the Mega Drive, Super Nintendo, PC Engine, Amiga 500 and 1200, Atari ST, Nintendo 64 and X68000 states of 1.9.1 are
  refused cleanly (the X68000's in a packaged converter, whose key carries the engine stamp). A Game Boy state of 1.9.1 loads (checked on
  one game); the other consoles' keys do not move, so their states should load (not exercised on a real export). Cartridge saves, memory
  cards, backup memory and the copies of written disks are files beside the game and are kept.
- **No export of 1.9.1 stays « compatible »:** every profile of 1.9.1 moves all three role stamps, so `assets/release-stamps.json` shows no
  1.9.1 export as compatible with 1.10.0.

New in 1.10.0, no export of 1.9.1 to carry over: ZX Spectrum, SG-1000, ColecoVision, Amstrad CPC, Game Boy Color, PC Engine CD.

## Exports of 1.8.0 in 1.9.0

1.9.0 is the multiplayer release (in preparation). One line per change, with the stamps that change's section says it moves,
computed for its own change on the tree of its branch. Together, measured between the `v1.8.0` tag and main `206a41b4`: **the game,
host and build stamps of all 21 profiles move**, so every export of 1.8.0 is converted again once; the Mega Drive and Super Nintendo
state-layout keys move too, with the other keys the rows name.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Every machine: a Pause on a button of the restart combination waits for the combination (Master System: Start+Select)](#every-machine-a-pause-on-a-button-of-the-restart-combination-waits-for-the-combination-master-system-startselect-190) | none | **the host stamp of all 21 profiles** (the shell: `rrhk_events.c`, `rrhk_options.c`, `hostkit_internal.h`) | unchanged (host files are outside every state key) |
| [Every machine: the pad's Options button opens the F2 tiles, Quit is their last tile](#every-machine-the-pads-options-button-opens-the-f2-tiles-quit-is-their-last-tile-190) | none | **the host stamp of all 21 profiles** (the shell, `game_options.h`, `retro_menu.c`, the catalogue and the locales) | unchanged (host files are outside every state key) |
| Every machine, multiplayer in turns: the F2 tiles Pass / Give the controller and Everyone / Turns, the turn badge and its options row ([HOST_KIT D34](HOST_KIT.md#d34)) | none | **the host stamp of all 21 profiles** (`rrhk_menu.c`, `rrhk_events.c`, `rrhk_options.c`, `rrhk_main.c`, `rrhk_chat.inc`, `hostkit.h`, `hostkit_internal.h`, `retro_menu.c` and `.h`, the catalogue and the locales) | unchanged |
| [Every machine: the timing report and the [host] lines keep their decimal point](#every-machine-the-timing-report-and-the-host-lines-keep-their-decimal-point-190) | none | **the host stamp of all 21 profiles** (`rrhk_timing.c`, `rrhk_main.c`, `rrhk_video.c`, `hostkit_internal.h`) | unchanged |
| [Every machine: the graphics card first, the software renderer said when it is used, the visible picture alone uploaded](#every-machine-the-graphics-card-first-the-software-renderer-said-when-it-is-used-the-visible-picture-alone-uploaded-190) | none | **the host stamp of all 21 profiles** (`rrhk_main.c`, `rrhk_video.c`, `hostkit_internal.h`, `runtime_catalog.inc`) | unchanged |
| [Every machine: F2 groups the players behind one Controls tile and gains a Display mode tile](#every-machine-f2-groups-the-players-behind-one-controls-tile-and-gains-a-display-mode-tile-190) | none | **the host stamp of all 21 profiles** (`rrhk_menu.c`, `hostkit_internal.h`, `retro_menu.c` and `.h`, the catalogue and the locales) | unchanged (host files are outside every state key) |
| [Every machine: the Restart tile's icon redrawn, two arcs and their arrows](#every-machine-the-restart-tiles-icon-redrawn-two-arcs-and-their-arrows-190) | none | **the host stamp of all 21 profiles** (`retro_menu.c`, `retro_menu.h`) | unchanged (host files are outside every state key) |
| [Every machine: the sound's converter computes its outputs side by side, bit for bit the same](#every-machine-the-sounds-converter-computes-its-outputs-side-by-side-bit-for-bit-the-same-190) | **the game stamp of all 21 profiles** (`native/stereo_fir.h`) | **the host stamp of all 21 profiles** (`native/audio_output.inc`) | unchanged |
| [Windows: games are compressed with UPX's NRV method again, for a quicker start](#windows-games-are-compressed-with-upxs-nrv-method-again-for-a-quicker-start-190) | none | **the build stamp of every profile on Windows** (`retrorecomp/packing.py`, a build input) | unchanged |
| [Every machine: a Restart the game tile in F2](#every-machine-a-restart-the-game-tile-in-f2-190) | none | **the host stamp of all 21 profiles** (`rrhk_menu.c`, `rrhk_main.c`, `hostkit_internal.h`, `retro_menu.c` and `.h`, the catalogue and the locales) | unchanged (host files are outside every state key) |
| [NES, Game Boy, PC Engine, Game Boy Advance, Nintendo 64, PlayStation: the sound ring is always regulated](#nes-game-boy-pc-engine-game-boy-advance-nintendo-64-playstation-the-sound-ring-is-always-regulated-190) | none | **the host stamp of all 21 profiles** (`rrhk_ring.c`, `rrhk_audio.c`, `hostkit_internal.h`, `audio_cushion.h`; the sound changes only on the six ring machines) | unchanged |
| [Sony PlayStation: the host changes PGXP, the CPU's resolution and the renderer in a match](#sony-playstation-the-host-changes-pgxp-the-cpus-resolution-and-the-renderer-in-a-match-190) | none | the PlayStation's host stamp (`rrhk_psx.c`) | unchanged |
| [Every machine: the sound no longer crackles in multiplayer](#every-machine-the-sound-no-longer-crackles-in-multiplayer-190) | none | **the host stamp of all 21 profiles** (`rrhk_main.c`, `rrhk_audio.c`, `rrhk_ring.c`, `hostkit_internal.h`) | unchanged (host files are outside every state key) |
| [Sharp X68000: rollback and the host's F8 / F9 in multiplayer; the computers share only the pads in a session](#sharp-x68000-rollback-and-the-hosts-f8--f9-in-multiplayer-the-computers-share-only-the-pads-in-a-session-190) | **x68** | **the host stamp of x68, amiga, a1200, atarist, msx, msx2, msx2plus** (`rrhk_computer.inc`, `rrhk_x68k.inc`) | **X68000 only:** its key moves (the portable format does not) |
| [Nintendo 64: multiplayer on the delay tier, and a change of resolution in play keeps the renderer's memory](#nintendo-64-multiplayer-on-the-delay-tier-and-a-change-of-resolution-in-play-keeps-the-renderers-memory-190) | the Nintendo 64 (`n64_cpu.c`, `n64_session.cpp`, `n64_player.c`) | the Nintendo 64's host stamp (`rrhk_n64.inc`) | Nintendo 64 states of 1.8.0 refused (the state key hashes the session sources) |
| [Every machine: multiplayer, two to four players, Local or Internet](#every-machine-multiplayer-two-to-four-players-local-or-internet-190) | **the game stamp of all 21 profiles** (the simulation identity and the recipe mode in `retrorecomp.batch` and the profiles) | **the host stamp of every profile with the host kit** (the session code of the shell, `hostkit_session.h`, the chat, the catalogue and the locales) | unchanged on every machine (the session code is outside every state key) |
| Every machine, multiplayer: three control modes everywhere (One controller per player, Everyone, Turns); on the Game Boy, Game Gear and Game Boy Advance one controller per player is the link cable, said under it, never a fourth mode (`seat_map.effective`, the Multiplayer window, Help, the locales; Arthur, 20 Nov 2026) | none | none (converter modules only) | unchanged |
| Every machine: what a started game writes is kept in `datas/logs/games` (one file per launch, cut to 64 KB, 20 kept), and the room log, now in `datas/logs` for the host and the guest, says how each match ended with the game's exit code and its own reason line ([MULTIPLAYER.md](MULTIPLAYER.md#when-a-game-closes-by-itself); lead's GO, 20 Nov 2026) | none | none (converter modules only: `game_logs`, the room worker and log, the windows) | unchanged |
| [Super Nintendo: multiplayer, digest and rollback on the boards without a chip](#super-nintendo-multiplayer-digest-and-rollback-on-the-boards-without-a-chip-190) | **the game stamp of the Super Nintendo** (`console16.py`: the profile answers a session) | **the host stamp of the Super Nintendo** (`snes_backend.c`, `rrhk_snes.c`) | **the Super Nintendo quick-state key moves** (it hashes `snes_backend.c`); an older quick state is refused cleanly |
| [Super Nintendo: four players (Super Multitap) and the host's save in a session](#super-nintendo-four-players-super-multitap-and-the-hosts-cartridge-save-in-a-session-190) | **the Super Nintendo game stamp** (the multitap list and the report) | **the Super Nintendo host stamp** (`snes_backend.c`, `rrhk_snes.c`) | the Super Nintendo key moves (as above) |
| [MSX, MSX2, MSX2+: multiplayer on the rollback tier](#msx-msx2-msx2-multiplayer-on-the-rollback-tier-190) | **the MSX, MSX2 and MSX2+ game stamps** (`msx_snapshot.inc`, `msx_player.c`, `msx_state.c`, `msx_build.py`, `systems/msx.py`) | **the MSX, MSX2 and MSX2+ host stamps** (`rrhk_msx.inc`) | unchanged (the quick-state files keep their layout and the picture) |
| [MSX: a MegaROM with no direct mapper store is probed, not refused](#msx-a-megarom-with-no-direct-mapper-store-is-probed-not-refused-190) | **the MSX, MSX2 and MSX2+ game stamps** (`retrorecomp/msx_conversion.py`) | none | unchanged |
| [MSX, MSX2, MSX2+: the host's save travels in a session and is written back at its end](#msx-msx2-msx2-the-hosts-save-travels-in-a-session-and-is-written-back-at-its-end-190) | **the MSX, MSX2 and MSX2+ game stamps** (`msx_snapshot.inc`, `msx_player.c`) | **the MSX, MSX2 and MSX2+ host stamps** (`rrhk_msx.inc`) | unchanged (the quick-state files keep their layout) |
| [MSX2+: a silent MSX-MUSIC chip takes a short step](#msx2-a-silent-msx-music-chip-takes-a-short-step-190) | **the MSX2+ game stamp** (`msx_music.c`) | none | unchanged (the chip's image is the same; the new flags are not in it) |
| [MSX2, MSX2+: the picture is converted with a colour table](#msx2-msx2-the-picture-is-converted-with-a-colour-table-190) | none | **the MSX, MSX2 and MSX2+ host stamps** (`rrhk_msx.inc`; the MSX1 picture is unchanged) | unchanged (the picture is outside the state) |
| [Game Boy: rollback and the host's F8 / F9 for everyone](#game-boy-rollback-and-the-hosts-f8--f9-for-everyone-190) | **the Game Boy game stamp** (`gb`: the runtime part `native/gb_machine_state.h`, `gb_digest.h`, the patches of `gameboy_runtime.py` and `gameboy_hardware.py`) | **the Game Boy host stamp** (`rrhk_gb.inc`) | unchanged (the quick-state file format is not touched) |
| [NES: the Four Score, players 3 and 4 (multiplayer)](#nes-the-four-score-players-3-and-4-multiplayer-190) | **the NES game stamp** (`nes_machine.py`, `nes_runtime.py`, `nes_catalog.py`, `nes.py`, the profile) | **the NES host stamp** (`rrhk_nes.c`, `retro_nes.h`) | **the NES quick-state key moves** (`nes_machine.py` adds the Four Score register to the saved APU); an older quick state is refused cleanly |
| [NES: the host's save travels in a session](#nes-the-hosts-save-travels-in-a-session-190) | none | **the NES host stamp** (`rrhk_nes.c`, `retro_nes.h`) and the game stamp (`nes_runtime.py`: the save write of the program) | **the NES quick-state key moves again** (it hashes `nes_machine_state.inc`); an older quick state is refused cleanly |
| [NES: the APU's quiet cycles run together](#nes-the-apus-quiet-cycles-run-together-190) | **the NES game stamp** (`nes_machine.py`, new `native/nes_apu_batch.inc`) | none (host files unchanged) | **the NES quick-state key moves** (`nes_apu_batch.inc` is one of the files the key hashes); the saved bytes are the same, an older state is refused cleanly |
| [NES: the background tile of the deferred PPU runs in registers](#nes-the-background-tile-of-the-deferred-ppu-runs-in-registers-190) | **the NES game stamp** (`native/nes_ppu_lazy.inc`) | none (host files unchanged) | **the NES quick-state key moves** (`nes_ppu_lazy.inc` is one of the files the key hashes); the saved bytes are the same, an older state is refused cleanly |
| [NES: the sprite slots of the deferred PPU run in registers](#nes-the-sprite-slots-of-the-deferred-ppu-run-in-registers-190) | **the NES game stamp** (`native/nes_ppu_lazy.inc`, with the tile above) | none (host files unchanged) | **the NES quick-state key moves** with the tile's (the same file) |
| [NES: the usual CPU cycle takes a short path](#nes-the-usual-cpu-cycle-takes-a-short-path-190) | **the NES game stamp** (`nes_machine.py`) | none (host files unchanged) | **the NES quick-state key moves** (the staged `hw_machine.c` is one of the files the key hashes); the saved layout is unchanged, an older state is refused cleanly |
| [NES: the sprite evaluation of a tile runs in registers](#nes-the-sprite-evaluation-of-a-tile-runs-in-registers-190) | **the NES game stamp** (`native/nes_ppu_lazy.inc`, with the tile and the slots above) | none (host files unchanged) | **the NES quick-state key moves** with the tile's (the same file) |
| [Mega Drive: the rollback tier and the host's F8 / F9 for everyone](#mega-drive-the-rollback-tier-and-the-hosts-f8--f9-for-everyone-190) | **the Mega Drive game stamp and engine stamp** (`retrorecomp/megadrive_rollback.py`, new, and its hooks in `megadrive_audio`, `megadrive_bus`, `megadrive_memory`, `megadrive_runtime`) | **the Mega Drive host stamp** (`native/hostkit/adapters/rrhk_md.c`) | unchanged (no file of the Mega Drive key is touched; the quick-state format does not change) |
| [Mega Drive: four players with the Team Player, the 4 Way Play or the J-Cart](#mega-drive-four-players-with-the-team-player-the-4-way-play-or-the-j-cart-190) | **the Mega Drive game and engine stamps** (`retrorecomp/megadrive_multitap.py`, new, and its hooks); **the game stamps of the Super Nintendo, Neo Geo, CPS-1, CPS-2, PC Engine and PlayStation** (`console16.py`, the report's player count; their games do not change) | **the Mega Drive host stamp** (`rrhk_md.c`) | unchanged |
| [Mega Drive, Super Nintendo, PC Engine: the host's save written back at a match's clean end](#mega-drive-super-nintendo-pc-engine-the-hosts-save-written-back-at-a-matchs-clean-end-190) | **the game stamps of the Mega Drive, Super Nintendo, PC Engine, MSX, MSX2 and MSX2+** (`native/cart_save.c` and `.h`, which they share; `md_battery.c` and `.h`, `md_backend.c`) | **the Mega Drive host stamp** (`rrhk_md.c`) | **the quick-state keys of those six profiles move** (they hash `cart_save.c`; the Mega Drive's also `md_backend.c` and `md_battery.c`): older quick states are refused cleanly; the state and save formats do not change |
| [Mega Drive: the host's save written back at a match's clean end](#mega-drive-the-hosts-save-written-back-at-a-matchs-clean-end-190) | **the Mega Drive game stamp** (`md_battery.c` and `.h`, `md_backend.c`) | **the Mega Drive host stamp** (`rrhk_md.c`) | **the Mega Drive quick-state key moves** (it hashes `md_backend.c` and `md_battery.c`): an older quick state is refused cleanly; the state and save formats do not change |
| [Mega Drive: a lower frame cost, the same pictures and sound](#mega-drive-a-lower-frame-cost-the-same-pictures-and-sound-190) | **the Mega Drive game stamp** (`retrorecomp/megadrive_video.py`) | none | unchanged (no file of the Mega Drive key is touched) |
| [Sony PlayStation: longer native steps, a lower frame cost](#sony-playstation-longer-native-steps-a-lower-frame-cost-190) | **the PlayStation game stamp** (`retrorecomp/psx_native.py`) | none | unchanged (no file of the PlayStation key is touched) |
| [Nintendo 64: the FPU's rounding mode is set only when it changes](#nintendo-64-the-fpus-rounding-mode-is-set-only-when-it-changes-190) | **the Nintendo 64 game stamp** (`retrorecomp/n64_core.py`: the adaptation of `fpu.h`) | none | **the Nintendo 64 quick-state key moves** (it hashes the adapted core's `ready.json`); an earlier state is refused cleanly |
| [Nintendo 64: a headless run hashes each frame only for an output that reads it](#nintendo-64-a-headless-run-hashes-each-frame-only-for-an-output-that-reads-it-190) | **the Nintendo 64 game stamp** (`native/n64_machine/n64_player.c`) | none | unchanged (`n64_player.c` is outside the quick-state key) |
| [Sony PlayStation: multiplayer, the digest and the host's settings (delay tier)](#sony-playstation-multiplayer-the-digest-and-the-hosts-settings-delay-tier-190) | **the game stamp of the PlayStation** (`psx_session.c`, `psx_main.c`, `psx_session.h`; Beetle's adaptation: one line of `spu.c`) | **the host stamp of the PlayStation** (`rrhk_psx.c`) and **of every machine with the host kit** (one catalogue string in the eight locales, `runtime_catalog.inc`) | unchanged (the PlayStation's state key hashes none of these files; a state's format does not change) |
| [Neo Geo: rollback and the host's F8 / F9 for everyone in a match](#neo-geo-rollback-and-the-hosts-f8--f9-for-everyone-in-a-match-190) | **the Neo Geo game stamp** (`native/neogeo_state.c`, `neogeo_main.c`, `neogeo_persistence.c`, `neogeo_reference.c` and `.h`, `neogeo_host.h`, the profile) | **the Neo Geo host stamp** (`rrhk_ng.c`) | Neo Geo's key **does not move** (the F8 state is untouched; no quick-state file or key is edited) |
| [Neo Geo: the sprite scan resolved once per change of the sprite tables](#neo-geo-the-sprite-scan-resolved-once-per-change-of-the-sprite-tables-190) | **the Neo Geo game stamp** (`native/neogeo_sprite_scan.h`, new, and the patch step of `geo_lspc.c` in `neogeo_build.py`; the picture, the sound and the state are unchanged) | unchanged | Neo Geo's key **does not move** |
| [Game Boy: rollback and the host's F8 / F9 for everyone](#game-boy-rollback-and-the-hosts-f8--f9-for-everyone-190) | **the Game Boy game stamp** (`gb`: the runtime part `native/gb_machine_state.h`, `gb_digest.h`, the patches of `gameboy_runtime.py` and `gameboy_hardware.py`) | **the Game Boy host stamp** (`rrhk_gb.inc`) | unchanged (the quick-state file format is not touched) |
| [Game Boy Advance: multiplayer on the delay tier](#game-boy-advance-multiplayer-on-the-delay-tier-190) | the Game Boy Advance only (`586c1761d5bd` to `2ac1bcdddb63`) | the Game Boy Advance host stamp only (`d52501526302` to `fd6a26f3aada`); build unchanged | unchanged |
| [Game Boy Advance: the link cable in a match](#game-boy-advance-the-link-cable-in-a-match-190) | the Game Boy Advance only (`c295d2020e01` to `afb7f45c9271`; the stamps are read against `spec/multiplayer` `070aae86`) | the Game Boy Advance host stamp only (`0764780cbbfb` to `165f06c7bb4c`); build unchanged | unchanged |
| [Game Boy Advance: the link cable on every game](#game-boy-advance-the-link-cable-on-every-game-190) | the Game Boy Advance only (`edc281640275` to `1f50ac1c9f6a`; read against main at `894dcafd`) | none (the host stamp `712cff797f4c` and the build stamp `6c389c04d368` do not move); **every Game Boy Advance conversion builds its recompiler again once** (the staged engine gains four patches) | unchanged |
| [Game Boy Advance: multiplayer on the delay tier](#game-boy-advance-multiplayer-on-the-delay-tier-190) | the Game Boy Advance only (`586c1761d5bd` to `2ac1bcdddb63`) | the Game Boy Advance host stamp only (`d52501526302` to `fd6a26f3aada`); build unchanged | unchanged |
| [Commodore Amiga 500 and 1200: multiplayer on the rollback tier](#commodore-amiga-500-and-1200-multiplayer-on-the-rollback-tier-190) | **the Amiga 500 and Amiga 1200 game stamps** (`amiga_session.cpp`, `amiga_session.h`, `amiga_player.c`, the new `retrorecomp.amiga_vamiga_session`, `retrorecomp.amiga_conversion`, `systems/amiga.py`) | **the Amiga 500 and Amiga 1200 host stamps** (`rrhk_amiga.inc`) | **the Amiga quick-state key moves** (it hashes `amiga_session.cpp`, `amiga_session.h` and the adapted vAmiga): an older quick state is refused cleanly; the file's layout is unchanged |
| [Commodore Amiga 500 and 1200: the F1 help says how two players play](#commodore-amiga-500-and-1200-the-f1-help-says-how-two-players-play-190) | none | **the Amiga 500 and Amiga 1200 host stamps** (`rrhk_amiga.inc`) | unchanged |
| [Commodore Amiga 500 and 1200: the host writes its saves back at a match's clean end](#commodore-amiga-500-and-1200-the-host-writes-its-saves-back-at-a-matchs-clean-end-190) | **the Amiga 500 and Amiga 1200 game stamps** (`amiga_session.cpp`, `amiga_session.h`, `amiga_savefile.h`) | **the Amiga 500 and Amiga 1200 host stamps** (`rrhk_amiga.inc`) | **the Amiga quick-state key moves** (it hashes `amiga_session.cpp`, `amiga_session.h`): an older quick state is refused cleanly; the file's layout is unchanged |
| [Commodore Amiga 500 and 1200: a headless run hashes each frame once, and only for a trace or the rollback check](#commodore-amiga-500-and-1200-a-headless-run-hashes-each-frame-once-and-only-for-a-trace-or-the-rollback-check-190) | **the Amiga 500 and Amiga 1200 game stamps** (`amiga_player.c`, `amiga_session.cpp`, `amiga_session.h`) | none | **the Amiga quick-state key moves** (it hashes `amiga_session.cpp` and `amiga_session.h`): an older quick state is refused cleanly; the file's layout is unchanged |
| [Commodore Amiga 500 and 1200: an Imploder block whose checksum differs](#commodore-amiga-500-and-1200-an-imploder-block-whose-checksum-differs-190) | **the Amiga 500 and Amiga 1200 game stamps** (`native/amiga_whdload/rr_decrunch.c`) | none | unchanged (the quick-state key does not hash the unpacker) |
| [Windows packing: the call filter's last candidate](#windows-packing-the-call-filters-last-candidate-190) | none | **the build stamp of every profile** (`retrorecomp/packing.py` is a build input) | unchanged |
| [Game Gear: the Gear-to-Gear cable, two consoles in one process](#game-gear-the-gear-to-gear-cable-two-consoles-in-one-process-190) | **the Game Gear game stamp** (`gg_ext.h`, `gg_link.inc`), and every console's through `retrorecomp/core.py` | the Master System and Game Gear host stamp (`rrhk_sms.c`) | unchanged (the layouts do not move; quick states are refused while linked) |
| [Atari ST: multiplayer on the rollback tier](#atari-st-multiplayer-on-the-rollback-tier-190) | **the Atari ST game stamp** (`atarist_hatari_rollback.py`, `atarist_snapshot.h`) | the Atari ST host stamp (`rrhk_atarist.inc`) | the Atari ST key moves (it hashes every input) |
| [Atari ST: the conversion's validation hashes the picture and the RAM by 64-bit words](#atari-st-the-conversions-validation-hashes-the-picture-and-the-ram-by-64-bit-words-190) | **the Atari ST game stamp and engine identity** (`atarist_session.c`: the engine identity hashes it, so every qualified Atari ST path waits again) | none | the Atari ST quick-state key moves (it hashes the engine); an older state is refused |
| The Internet room is on in the converter (« Local » or « Internet » when you host; [MULTIPLAYER.md](MULTIPLAYER.md#playing-over-the-internet); no section of this page; commit `1414d571`) | none | none (`retrorecomp/netplay/` is the converter's, outside the stamps) | none |
| The converter's window: the toolbar, the Convert button, the Multiplayer window, the front-end's covers no longer blurred (no section of this page; merges `23c1a0aa`, `4c405e31`, `02ba7d2a`, `206a41b4`) | none | none (interface modules, outside the stamps) | none |
| [Master System and Game Gear: rollback snapshot and the frame handed over at an instruction boundary](#master-system-and-game-gear-rollback-snapshot-and-the-frame-handed-over-at-an-instruction-boundary-190) | **the game stamp of all nine consoles of the shared runtime** (`gamestate.inc`, `gamestate.h`, `state_io.h`, `psg_state.inc`; `video_mode4.inc` the pair's own) | the Master System and Game Gear host stamp | unchanged (format and keys) |
| [Capcom CPS-1, CPS-1.5 and CPS-2: the rollback tier and the host's F8 / F9 for everyone](#capcom-cps-1-cps-15-and-cps-2-the-rollback-tier-and-the-hosts-f8--f9-for-everyone-190) | **the CPS-1 and CPS-2 game stamps** (`cps1_machine.c`, `cps1_opm.cpp`, `cps1_main.c`) | the CPS-1 and CPS-2 host stamps (`cps1_host.c`, `cps1_persistence.c`, `rrhk_cps1.c`) | unchanged (format, key and magic) |
| [Capcom CPS-1, CPS-1.5 and CPS-2: two small changes to the frame cost, and the checks that go with them](#capcom-cps-1-cps-15-and-cps-2-two-small-changes-to-the-frame-cost-and-the-checks-that-go-with-them-190) | **the CPS-1 and CPS-2 game stamps** (`cps1_machine.c`, `cps1_native.c`; the CPS-1 generator revision 15) | none | unchanged |
| [PC Engine / TurboGrafx-16: rollback and the host's F8 / F9 for everyone](#pc-engine--turbografx-16-rollback-and-the-hosts-f8--f9-for-everyone-190) | **the PC Engine game stamp** (`pce_machine.cpp` and `.h`, the new snapshot files, `pce_main.c`, `pce_build.py`, the profile) | the PC Engine host stamp (`rrhk_pce.c`) | the format is unchanged; the PC Engine key hashes `pce_machine.cpp` and `pce_main.c` |
| [PC Engine / TurboGrafx-16: a cheaper frame](#pc-engine--turbografx-16-a-cheaper-frame-190) | **the PC Engine game stamp** (`pce_machine.cpp`, `pce_machine_internal.hpp`, `pce_snapshot.cpp`, the new `native/pce_engine/` files, `pce_build.py`) | none | refused cleanly (the PC Engine key hashes the patched file) |
| [PC Engine CD: the PC Engine's bridge learns a disc](#pc-engine-cd-the-pc-engines-bridge-learns-a-disc-1100) | **the PC Engine game stamp** (`pce_machine.cpp` and `.h`, `pce_main.c`, `pce_build.py`, `pce_conversion.py`) | none | the format is unchanged; the PC Engine key hashes `pce_machine.cpp` and `pce_main.c`, so quick states of existing exports are refused cleanly |
| [PC Engine CD: multiplayer on a disc](#pc-engine-cd-multiplayer-on-a-disc-1100) | **the PC Engine game stamp** and **the PC Engine CD game stamp** (`pce_snapshot.cpp`, `pce_machine_internal.hpp`, `pce_engine/pcm.cpp`: the same group as the disc path above, one release) | none | the snapshot of a HuCard machine is unchanged (A/B and self-test); a disc machine's snapshot is new |
| [PC Engine CD: deeper routes, CUE sheets, notices](#pc-engine-cd-deeper-routes-cue-sheets-notices-1100) | **the PC Engine host stamp** (the notice page); **the PC Engine CD game and host stamps** | none | PC Engine exports rebuilt once, same machine code; PC Engine CD quick states refused cleanly, backup memory kept |
| [PC Engine CD: the multitap discs](#pc-engine-cd-the-multitap-discs-1100) | **the PC Engine CD game stamp** (`pcecd.py`, `pcecd_conversion.py`) | none | a disc not listed converts as before; Dungeon Explorer II is rebuilt with four players |
| [Super Nintendo, Mega Drive, PC Engine: the host's save written back at the end of a match](#super-nintendo-mega-drive-pc-engine-the-hosts-save-written-back-at-the-end-of-a-match-190) | **the Super Nintendo, Mega Drive and PC Engine game stamps** (`native/cart_save.c` and `.h`) | their host stamps (`rrhk_snes.c`, `snes_backend.c`, `snes_battery.c` and the others the section names) | a key that hashes those files moves |
| [Every machine: the cover search finds the right edition, more No-Intro boxes, and no ArcadeItalia placeholder](#every-machine-the-cover-search-finds-the-right-edition-more-no-intro-boxes-and-no-arcadeitalia-placeholder-190) | **the CPS-1, CPS-2, Neo Geo, Amiga 500 and Amiga 1200 game stamps** (the profiles' `cover_sets` and `cover_fallback_titles`, `capcom_sets.py`, `cps1.py`, `cps2.py`; `retrorecomp/amiga.py`'s archive names; their games do not change) | **the host stamp of all 21 profiles** (`artwork.py`, `cover_sources.py`, `cover_titles.py`); build unchanged | unchanged (no native file) |
| [Game Boy: a line with sprites is drawn in runs, and the adapter's sound is a ring](#game-boy-a-line-with-sprites-is-drawn-in-runs-and-the-adapters-sound-is-a-ring-190) | **the Game Boy game stamp** (`native/gb_ppu_object_span.h`, `gameboy_hardware.py`, `gameboy_runtime.py`) | **the Game Boy host stamp** (`rrhk_gb.inc`); build unchanged | unchanged (the bytes of a state are the same) |

## Mega Drive: a lower frame cost, the same pictures and sound (1.9.0)

The 1.9.0 optimisation wave for the Mega Drive. Every change is a rewrite with the same output: on Sonic The Hedgehog 2,
Streets of Rage 2 and Gunstar Heroes (USA dumps), the picture, the audio, the CPU state and the counters of every frame
over 3,600 frames of the play route, and the final report, are identical before and after. Only the host CPU time per
frame changes; the five measures stay apart, and the time is measured by the performance pass, not here.

- **The plane rows are fetched in fewer, cheaper spans** (`retrorecomp/megadrive_video.py`, `spans`). Without 2-cell
  vertical scroll, a plane row is continuous across the 16-pixel columns, so one span runs to the screen edge or the
  window boundary instead of stopping at every column. Each tile row is stored as one fixed 8-byte write instead of a
  variable-length copy (the two row buffers gain an 8-byte margin). The VDP self-tests (scalar, batched and SSE2 rows
  equal over 32,768 rows; shadow/highlight; raster; interlace) pass unchanged.

**Measured** (the performance specialist, a quiet PC, runs interleaved, one core, median ms per frame, spread of the
first in brackets; main `e4f40699` then this change `c35bd496`): Sonic The Hedgehog 2, the engine alone 2.4330 (3.4 %)
to 2.3740, −2.4 %, and the whole play loop 1.7698 (1.4 %) to 1.7110, −3.3 %. A small gain, about the size of the spread;
no regression. These are costs of the host's code on one PC, not physical latency. A second item of the wave, the
Z80's slice end served on the sound fiber (16 % fewer fiber switches), measured no gain on top (engine −2.1 %, loop
−2.5 % with both) and was left out: it added machinery to the Z80 bus for no speed.

Stamps: the Mega Drive game stamp moves (an export of 1.8.0 is converted again once, as every machine's in 1.9.0). The
quick-state key and the state format do not change.

## Sony PlayStation: longer native steps, a lower frame cost (1.9.0)

The 1.9.0 optimisation wave for the PlayStation. **A run of native steps is no longer cut at an entered address**
(`psx_native.plan`). An interrupt returns to any address of a hot loop, so almost every address of one was marked as entered:
three quarters of the instructions ran in steps of one or two, each going back through Beetle's interpreter loop to find the
next (on Ape Escape that dispatch was about a quarter of the frame). A run is now cut only where the code stops being
consecutive; an entered address becomes a label inside its step. Every instruction keeps its own work, cycle count and order.

**Identical output.** Ape Escape on a kept build, both conversion routes (3,600 and 3,900 frames): the per-frame trace (RAM,
picture, sound, CPU state, VRAM) is byte-identical to main's game, with the same native instruction counts and nothing
interpreted. Gran Turismo 2, Tekken 3 and WipEout 2097 (PAL) converted by main and by the branch: every route and reference
trace identical, the F8/F9 check passed.

**Measured** (the performance specialist, a quiet PC, runs interleaved, one core, median ms per frame, spread of the first in
brackets; main `e4f40699` then this change): Ape Escape, the engine alone 3.257 (3.3 %) to 2.888, −11.3 %. The whole loop
on the graphics card was timed with the wave's five items together: 3.803 (4.8 %) to 3.413, −10.3 %, the engine's gain
carried into the loop. These are costs of the host's code on one PC, not physical latency. Four more items of the wave
measured no gain on top (engine −10.7 % to −11.7 % with them, the same as this one alone) and were left out, each a second
path for no speed: a step doing the interpreter loop's work to go on to the next step itself, a 2.5 MB table by address in
place of a short search, a copy of Beetle's instruction-cache hit in the loop head, and a word-at-a-time conversion of the
card's picture with its own byte-order branch.

Stamps: the PlayStation game stamp moves (an export of 1.8.0 is converted again once, as every machine's in 1.9.0). The
quick-state key and the state format do not change.

## Nintendo 64: the FPU's rounding mode is set only when it changes (1.9.0)

The first item of the Nintendo 64's 1.9.0 optimisation wave. Mupen64Plus sets the host's rounding mode before every
floating-point add, subtract, multiply, divide and square root, single and double, and before four conversions (`set_rounding`
in `fpu.h`, called with the guest's FCR31). With llvm-mingw `fesetround` rewrites the x87 control word and MXCSR every time:
about 13 % of the main thread of a Super Mario 64 frame in a sampling profile (20 November 2026). Our adaptation of `fpu.h`
(`n64_core.REPLACEMENTS`, x86-64 with GCC or Clang) reads both rounding fields first and returns when they already hold the
guest's mode; otherwise the original switch runs. Every operation, its order and its result are as before.

**Identical output.** Super Mario 64, The Legend of Zelda: Ocarina of Time and Mario Kart 64 converted by main `e4f40699` and
by this change (Quick): every evidence file of the conversion is byte-identical, 15 per game: the traces of the reference, the
packed game and the restart (picture, sound, RDRAM and CPU hashed on each of 11,200 frames per game), the final frames, the
observations, the interpreted sites and the results.

**Measured** (the performance specialist, a quiet PC, three games interleaved, one core, median ms per frame, spread in
brackets; main `e4f40699` then this change): Super Mario 64, the engine alone 7.193 (2.9 %) to 6.239 (3.6 %), −13.3 %; the
player's loop on the graphics card, the present excluded, 4.966 (16.4 %) to 4.021 (19.7 %), −19.0 %. The loop's spread comes
from its waits on the graphics card: right for a ratio, not for a published figure. These are costs of the host's code on one
PC, not physical latency. Native code, the interpreter's counts, CPU and hardware fidelity are unchanged.

Stamps: the Nintendo 64 game stamp moves (the adaptation digest), and with it the quick-state key, which hashes the adapted
core's `ready.json`: a state of an earlier build is refused cleanly. The patch is ours, recorded in
[UPSTREAMS.md](UPSTREAMS.md#nintendo-64-patches-carried-on-mupen64plus-next-190).

## Nintendo 64: a headless run hashes each frame only for an output that reads it (1.9.0)

The second item of the wave, for checks only: a player's game never did this work. A headless run waited for the graphics card
at the end of every frame, then hashed the picture, the 8 MB of RDRAM and the CPU state (about 9 % of a Super Mario 64 frame's
main thread), even when nothing read those hashes. It now does so only when an output reads them (`--trace`, `--digests`,
`--dump-rdram`, `--reload-at`). A conversion always passes `--trace`, so its evidence is the same as before.

**Identical output.** The three games' conversions as in the section above, Super Mario 64 again with this change: the same
evidence files. One game run headless over 3,600 frames of its main route, with and without `--trace`: the quick state saved
at frame 3,500 is equal apart from its checksum and the region of the core's own block that holds run-dependent addresses; the
final picture, the saves and the report's counters are equal.

**Measured** (the same slot, the FPU change on both sides): Super Mario 64, the engine alone headless 6.239 (3.6 %) to 4.972
(2.3 %) ms per frame, −20.3 %; the player's loop 4.021 to 4.069, the same within its spread, as expected. The gain is for
headless checks and campaigns, and it makes the engine figure of a timing what a player's game does. Costs of the host's code on
one PC, not physical latency.

Stamps: the Nintendo 64 game stamp moves (`n64_player.c`); the quick-state key does not.

## Every machine: the cover search finds the right edition, more No-Intro boxes, and no ArcadeItalia placeholder (1.9.0)

On top of the cover services reviewed per machine (merge `a5e9179f`), measured by dry matching over a copy of Arthur's 1,315
compiled games against the public catalogues (libretro thumbnails, ArcadeItalia; no image stored, his keys never used):
1.8.0's code found a box for 1,169, main `a5e9179f` for 1,257 (the libretro folder read: NES, PlayStation, MAME), this change
for **1,264**, and 21 of the 46 CPS-1 and CPS-2 games now take their own set's edition.

- **ArcadeItalia's placeholder is refused, and a clone asks its parent.** ArcadeItalia's image address answers every set,
  with MAME's logo (140 x 105) for a set it has no flyer for. Its API omitted the flyer address for those sets in Arthur's
  library (7 of 112 sets, none served the logo), so this is a guard: that image, or any picture under 200 pixels, is no
  cover. A set without a flyer then asks its parent's (the profiles' `cover_sets`: the set, then its parent; 19xxu, progearu
  and sf2hf have none of their own).
- **ArcadeItalia comes after the libretro boxes**, before any title screen: a Neo Geo AES box from libretro is not
  replaced by a flyer.
- **The set's own MAME description names the edition first**: Street Fighter II (World 910522), not the Japanese flyer
  that the title's regional fallback picked (21 of 46 CPS games).
- **No-Intro thumbnails with several names** (`Columns _ Shapes and Columns`) answer to their first name only, exactly,
  and below a file named after the game itself; the arcade boards keep their reviewed aliases. Master System 247 to 253.
- **WHDLoad archive names without a pack number** (`Turrican2_v1.4`) give the game's name too.
- **ScreenScraper by the file's identity**: `jeuInfos.php` gets the dump's name, size, CRC, **MD5** and SHA-1; the dump inside
  a ZIP of one file and the first disk of an `.m3u` playlist (X68000 sets), not the archive or the list. A file over 128 MiB,
  an arcade set's ZIP, a ZIP of several files or a game folder is looked up by name and size, never read whole. Not measured:
  it needs ScreenScraper developer credentials, which Retro-Recomp does not have.
- **An arcade parent without a box takes another official edition by its exact name**: megaman2 (USA) uses rockman2j's
  (Japan) box; only the maker's own editions, never a bootleg or a hack. CPS-2 16 to 17 of 17, all 1,265.

**Stamps** (against main `a5e9179f`): the host stamp of all 21 profiles; the game stamps of the CPS-1, CPS-2, Neo Geo and
both Amigas (`capcom_sets.py`, `cps1.py`, `cps2.py` and the profiles for the arcade boards); build stamps unchanged; no native file, so no quick-state key moves. Every stamp has already moved since 1.8.0.

## Game Boy Color: out of experimental, its paths shared (1.10.0)

Arthur's G14 of 27 November 2026 (branch `spec/gbc-supported` on main `847f17ed`). The profile is `supported`, Linux `witnessed`. It shares its paths as schema 3 records
(`retrorecomp/gbc_knowledge.py`, experimental tier of the base, withdrawable; no quick check from received paths): [GAME_BOY_COLOR.md](GAME_BOY_COLOR.md#shared-paths-g16).
The converter writes its own record of a verified conversion beside the game's library (`library/gbc/<sha256>/compilation.json`) and the report names it (`knowledge`).

**Stamps** (against main `847f17ed`, all 27 profiles compared): **the game stamps of the Game Boy (`6db20ea8` to `40bf7ffd`) and of the Game Boy Color (`4ae5f068` to
`c4b9ed90`) move**, because `gameboy.py` gained the reading of the shared banks; host and build stamps and every other machine unchanged. The Game Boy's stamps already
move this release, so no export is converted once more for it. Quick states and cartridge saves unchanged.

**The original Game Boy is unchanged:** an A/B conversion of Super Mario Land with `tools/ab_conversion.py` (main `9ce0f3a6` against the same change on it) is **identical**, 140 files compared.

**Before the release:** the online service must be told about `gbc` (its limits regenerated from this converter and deployed): a machine shared before the service names it
has its uploads refused whole.

## Every machine: feedback kinds 28 to 31 reserved for the ZX Spectrum, SG-1000, ColecoVision and Amstrad CPC (1.10.0)

`native/runtime_feedback.h` reserves `RR_FB_ZXS` 28, `RR_FB_SG1000` 29, `RR_FB_COLECO` 30 and `RR_FB_CPC` 31, and `RR_FB_MAX_KIND` goes
from 27 to 31. The four profiles declare them (`feedback_kinds`), so `retrorecomp/feedback.py` reads and writes them like the others, and
the registry no longer lists a machine waiting for its kind (`DECLINED['feedback_kind']` of `tests/test_machine_registry.py` is empty).
The four are reserved in one change so that this header moves every stamp once, not once per machine.

**A kind obliges no record.** None of the four games starts the recorder, as on the MSX, MSX2 and MSX2+ (kinds 26 and 27, supported
since 1.7.5 and 1.7.6 with nothing recorded): the F12 row stays OFF and no file is written. What these machines learn comes from the
conversion's own routes (`native.patterns`) and, where paths are shared, from the path record ([RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md)).

**What moves** (every profile compared, `compilation_inputs.role_stamps`, against main `9ce0f3a6`):
- **the game stamp of every machine** (the 27 profiles): `native/runtime_feedback.h` is a game input of every console (`ALL`), and the
  four profiles' files move theirs too;
- no host stamp and no build stamp.

**What a game's code gains.** The converter generates the same sources; the header is copied beside them. The only compiled change is the
guard of `rr_feedback_note` in `native/runtime_feedback.c`, the one user of `RR_FB_MAX_KIND`: the object of that file differs in two
immediates, the range check of the kind from 1-27 to 1-31 (clang `-O2`), nothing else. A game of an older machine notes only its own kinds,
all below 28, so the guard lets through and refuses exactly what it did: this change alone leaves an older machine's game
behaving the same, and its game stamp belongs in `LEGACY_GAME_STAMPS` at the release.

**Evidence: the same game converted before and after, at the same folder path** (one detached tree; `--scan-level quick`, an empty
library, no cover, `RETRO_RECOMP_TOOLCHAIN=llvm`; the header of `9ce0f3a6`, then the branch's; 27 November 2026). Every conversion
passed. The kept files of each build are equal, but `runtime_feedback.h` itself and, where noted, a measured file:
- Master System (Alex Kidd in Miracle World, banked), Game Boy (Nemesis), PC Engine (Alien Crush) and MSX (Nemesis): the game
  differs in **two bytes**, the two immediates of the guard; the MSX's check and reference programs are identical. The packed games
  differ in 9 bytes of the compressed stream, as two changed bytes must.
- NES (Super Mario Bros.): the game and the packed game are **identical**.
- Mega Drive (Sonic The Hedgehog): the two bytes of the guard, and the quick-state key (`RR16_STATE_ABI` in `retro16_state_config.h`,
  see below).
- Super Nintendo (F-Zero): no conclusion from the executable. Its build is guided by a profile measured during the conversion
  (`hardware-profile.profdata`), and a control converting it twice with the same header differs as much (about 152,000 bytes). Its
  sources are equal but the header, the measured files and the quick-state key.
- Not converted: the Neo Geo, CPS-1, CPS-2, X68000, Game Boy Advance, Amiga, Atari ST, Nintendo 64 and PlayStation. For them the
  object of `runtime_feedback.c` is the evidence: the header's other change is four new names, which no file of theirs uses.

**Quick states.** The Mega Drive's and the Super Nintendo's quick-state key hashes every non-host native file the console owns
(`console16_state.state_layout_files`), this header included, so it moves. It had already moved this release
(`native/banked_emitter.inc` changed since v1.9.1), so this change refuses no further state. The other machines' keys do not hash
this header. **Hot path:** unchanged (no new call).
## Sony PlayStation: CHD discs are read (1.10.0)

A player's question on Discord (« Is it possible to support the CHD format in the future? »), Arthur's go of 27 November 2026 for
this release. A PlayStation disc in a CHD image (MAME's compressed CD format, versions 4 and 5, any of its codecs: LZMA, Deflate,
FLAC for the audio tracks, Zstandard) converts like the CUE/BIN set it was made from ([PLAYSTATION.md](PLAYSTATION.md#1-what-is-converted)).

- **The converter decodes the disc; the game does not change.** The track table and the identity's first sectors are read by the
  pure-Python reader the PC Engine CD already had, moved to a shared module (`retrorecomp/cd_chd.py`, from `pcecd_chd.py`, with raw
  Mode 2 tracks and `layout()`, the one numbering of a CHD's sectors both machines use). A whole disc and any FLAC or Zstandard hunk
  are decoded by libchdr (BSD-3-Clause, the PC Engine CD's pinned revision), built once with the converter's own toolchain as a
  small helper (`native/chd_sectors/chd_sectors.c`, `retrorecomp/chd_native.py`) and never part of a game. The disc's raw sectors
  go into the game's disc pack behind a CUE sheet of its own geometry, as for a CUE/BIN set; the game holds the decoded disc (as
  large as the BIN files), not the CHD.
- **A CHD is claimed by what its disc holds.** `.chd` is shared with the PC Engine CD (identify order 60, then 61): a CHD without a
  PlayStation volume is left to it (its 42 CHDs on the test library are all still recognised as PC Engine CD discs).

**Same game whatever the container** (27 November 2026, CHDs made with MAME 0.289's chdman from five CUE/BIN sets of the test
library: Soul Blade, WipEout 2097, also with `-c cdzs`, Destruction Derby 2, Tomb Raider 2 with its 60 audio tracks):

- Every CHD gives its CUE/BIN set's identity, geometry, digest (the game key: duplicates, the library, shared paths, a multiplayer
  session) and CUE sheet for the core, on Windows and in WSL Debian 13 (the same digests on both).
- Converted (Windows, an empty library and work folder each, the CHD named like its sheet): Soul Blade, WipEout 2097 and Destruction
  Derby 2 give the same game key, routes (traces, native counts, 0 interpreted), reference traces, F8/F9 check, simulation identity,
  export receipts (game, host) and **a byte-identical exported game** (577, 752 and 685 MB). WSL: WipEout 2097 converted from its CUE/BIN copy and from its CHD gives the same key, routes (the same native
  counts as on Windows), reference traces, states, simulation identity, receipts and a byte-identical Linux game (757 MB).
- The PC Engine CD reads as before: `describe().metadata()` of its 42 CHDs (versions 4 and 5) identical before and after the move,
  `tests.test_pcecd_disc` and `tools/pcecd_disc_selftest.py` (Ys III, version 5; Dracula X, version 4) pass; reviewed by its
  specialist.

**Stamps:** the PlayStation game stamp (`psx_disc.py`, `psx_pack.py`, `systems/psx.py`, the new `chd_native.py`) and the PC
Engine CD game stamp (`psx_disc.py` and `cd_chd.py`, shared). The helper's source (`native/chd_sectors/chd_sectors.c`) is declared
out of the stamps: it runs in the converter only, and what it gives a game is in the game key and the packed bytes; so the
simulation identity of both machines (the multiplayer check) does not move. No game file changes: a
CUE/BIN, ISO or PBP disc is packed and keyed as before, and Soul Blade, WipEout 2097 and Destruction Derby 2 give the same
exported game from their CHD as from their CUE/BIN set. The PlayStation's 1.9.1 game stamp is listed in `LEGACY_GAME_STAMPS`, so
its exports of 1.9.1 are upgraded, not rediscovered. The PC Engine CD is new in 1.10.0 and has no earlier stamp. No host or build
stamp, no quick-state key moves.

## Every machine: the storage check expects player 1's S key (1.10.0)

`native/lazy_data_checks.c`, the check `tools/lazy_data_selftest.py` builds (never compiled into a game: the target
`smsrecomp_lazy_data_checks` exists only with `SMSRECOMP_LAZY_DATA_CHECKS=ON`), still expected player 1's first button on W; since the
keyboard defaults moved to S D F / E R T by position (1.7.6) it expects `SDL_SCANCODE_S`. The file is a game input of every console
(`ALL`), so **the game stamp of every machine** (the 27 profiles) moves, and the Mega Drive's and the Super Nintendo's quick-state keys
(they hash the console's non-host native files). Both already move this release (the feedback-kind header above), so no export is
converted once more and no further quick state is refused. A game's code is unchanged. Its alias `tools/data_selftest.py` is removed.
`native/neogeo_controls_checks.c` (a Neo Geo game input, never compiled into a game) is repaired the same way: S and D, the Neo Geo's
multiplayer hooks stubbed, and the shell around the input module from `tools/hostkit_shell_stubs.h`, one header shared with
`tools/autofire_selftest.py`. It moves the Neo Geo's game stamp, which already moves with every other this release.

## Game Boy Color: the F1 help offers no palette key (1.10.0)

A Color game keeps its own colours: its options window has no palette row and F5 only shows a notice, yet the F1 help still listed « F5 Monochrome / classic green ». It is listed
now only in a monochrome Game Boy game (`native/hostkit/adapters/rrhk_gb.inc`, `rr_gb_help_lines`, the same test as the options row; `tests/test_gameboy_color.py`). Because the adapter is shared,
**the Game Boy host stamp (`15e8fc20` to `55796f53`) and the Game Boy Color host stamp (`7784e231` to `5370911d`) move** (computed on the tree against main `e6bc5eec`, every machine compared;
game and build stamps and every other machine unchanged). The Game Boy's stamps already move this release, so no export is converted once more for it. Quick states unchanged. The
link-cable notes of the converter (the multiplayer note and the credits, eight languages) now name the Game Boy Color too; no stamp moves for them.

## PC Engine CD: the PC Engine's bridge learns a disc (1.10.0)

The PC Engine CD ([PC_ENGINE_CD.md](PC_ENGINE_CD.md)) is the PC Engine's machine with a disc and the player's System Card: it shares the bridge to the pinned engine, the
snapshot, the host-kit adapter and the build module, so that no second copy exists. The shared files gain a disc path that a HuCard game never compiles
(`RR_PCE_DISC`): `pce_machine.cpp` and `pce_machine.h` (`pce_machine_init_disc` and the disc boot of the machine), `pce_main.c` (the `--disc` arguments and the held disc), `pce_build.py`
(`game_cmake` and `state_config` take the disc's switches) and `pce_conversion.py` (`check_states`, `check_backup` and `complete_prefix` take extra arguments and the memory a game finds
without a save). Nothing a HuCard game computes changes: **only the PC Engine game stamp moves**, so each existing PC Engine export is rebuilt once at its next conversion or
reconversion; the host stamp (the adapter `rrhk_pce.c` is untouched: the CD machine's adapter includes it) and the build stamp do not move, and **no other machine's stamp moves** (measured
against the base commit, every machine). Quick states of an existing PC Engine export are refused cleanly after the rebuild, as at each change of the bridge.

## PC Engine CD: multiplayer on a disc (1.10.0)

The PC Engine CD joins the multiplayer sessions on the rollback tier ([PC_ENGINE_CD.md](PC_ENGINE_CD.md), "Multiplayer"). Files that a HuCard game also compiles change: `native/pce_snapshot.cpp` (a disc machine is a machine
the snapshot describes: the System Card's RAM and the drive's are RAM banks like the work RAM, the backup memory is bank $F7, the drive, the ADPCM unit and the CD audio are the engine's audio side, and the digest
adds the engine's own list of the drive and the ADPCM unit), `native/pce_machine_internal.hpp` and `native/pce_engine/pcm.cpp` (patch 7 of our carried patches, a function that writes the drive and the ADPCM unit as the checkpoint does,
declared in [UPSTREAMS.md](UPSTREAMS.md); no instruction path changes). **Only the PC Engine and PC Engine CD game stamps move** (the files are PC Engine group inputs, `stamp_inputs.py`), in the same release as the disc path above:
an existing PC Engine export is rebuilt once. The HuCard output is unchanged, proved by an A/B of two games (Alien Crush, Air Zonk: the picture, sound, CPU and RAM hashes of every route equal, the engine file's hash in the
simulation identity and the packed size being the only differences) and by the snapshot self-test on both boards (`tools/pce_snapshot_selftest.py`: 150 save points and 3,300 replayed frames each). The digest of a HuCard machine is the bytes it was.

## PC Engine CD: deeper routes, CUE sheets, notices (1.10.0)

The long route of an extended conversion is built segment by segment from the state reached so far ([PC_ENGINE_CD.md](PC_ENGINE_CD.md), section 5), a CUE sheet is packed with the engine's sector numbering and held by the game (`native/pcecd_disc.cpp` reads the pack), and the engine notice page names the pinned revision. Measured against `dce6c18d` (`compilation_inputs.role_stamps`, all 27 machines): **the PC Engine host stamp** (the notice page `licenses/pcenginerecomp.md` embedded in games) and **the PC Engine CD game and host stamps** move; no build stamp and no other machine's stamp. A PC Engine export is rebuilt once (its machine code unchanged); PC Engine CD exports (not yet released) are converted again, their quick states refused cleanly (the disc provider is part of their key), their backup memory kept.

## PC Engine CD: the multitap discs (1.10.0)

A reviewed table keyed by the disc's digest (`pcecd.MULTITAP_PLAYERS`, the rule of the HuCards') names the discs built for more than two players; the conversion passes the count to `prepare_game`. Dungeon Explorer II (USA) is listed (four players:
its pads 2, 3 and 4 change the game on its long route, `tools/pcecd_multitap_probe.py`); every other disc stays at two. **Only the PC Engine CD game stamp moves** (`pcecd.py` and `pcecd_conversion.py` are the machine's own converter modules, `stamp_inputs.py`): no host stamp and no other machine's moves. A disc that is not
listed converts as before with the same result; Dungeon Explorer II's export is rebuilt with four players (`RR_PCE_PLAYERS`). The proofs are on the machine's page (section 6): the snapshot probe on four pads (Windows and Debian 13 digests equal) and
`netplay_game_smoke --seats 4` and `--seats 3`.

## PC Engine / TurboGrafx-16: a cheaper frame (1.9.0)

A sampling profile of Blazing Lazers (main `4aafb3fd`, 32,800 retired instructions and about 150 ns each per frame, the recompiled code itself only 9 % of
it) showed where the engine's frame goes. Four changes, all with the output unchanged (the first wave, the owner's go of 20 November 2026):

- **The frame loop calls the engine's generated and interpreter entries directly** (`step_untraced` in `native/pce_machine.cpp`): `pce::step` built a bus-trace
  scope for every retired instruction, which does nothing unless a trace is attached and this host never attaches one (about 4 % of the frame).
- **Our patch of the engine's audio clock** (`native/pce_engine/pcm.cpp`, [UPSTREAMS.md](UPSTREAMS.md)): the CD audio fields a HuCard never reads are no
  longer brought up to date after every instruction but when a checkpoint is taken (about 25 to 30 % of the frame in the profile).
- **Three more small patches of the engine's picture and raster code** (`scanline.cpp`, `video.cpp`, `raster.cpp` in the same folder): the palette word of a dot read
  from a table, the background of a line fetched once per tile and not once per pixel, and the distance to the next dot without a division by a variable (about
  11 %, 12 % and a few percent of the frame in the profile).

**Checked, identical output**, on four cards (Blazing Lazers, Bomberman '93 with the multitap, Soldier Blade, R-Type; all USA), each built from one project with main's host files and
the pinned engine (A) against the host files and the four patched engine files of this change (B; for Blazing Lazers the first two changes were also checked alone): 4,800 play frames and 3,600 attract frames,
the per-frame picture / PCM / CPU / RAM hashes, the whole PCM stream (14 MB and 10 MB) and a quick state saved at frame 2,940 (2.6 MB, the engine's whole checkpoint,
so the settled CD fields included) are equal byte for byte; each build loads each build's state and continues 600 frames equal. The conversions of the three
cards, run with the patched engine, passed the converter's own checks (native code against the interpreter reference, 0 interpreted opcodes on the routes). The snapshot probe
(`tools/pce_snapshot_selftest.py`: every frame a save point against the engine's own checkpoint, on the base board and the Street Fighter II board) passes on the
patched engine. Without `settle_silent_cd_source` the engine refuses its own checkpoint (« CPU/CD source sample clock mismatch »), which is why the host calls it. Speed is measured
by the performance specialist, not here.

**Stamps**: the PC Engine game stamp (`native/pce_machine.cpp`, `native/pce_machine_internal.hpp`, `native/pce_snapshot.cpp`, the new
`native/pce_engine/pcm.cpp`, `scanline.cpp`, `video.cpp`, `raster.cpp`, `retrorecomp/pce_build.py`; the simulation identity of the PC Engine moves with them); no host stamp. Quick states: the PC Engine key hashes
`pce_machine.cpp`, `pce_main.c` and now the patched file, so a quick state of 1.8.0 is refused cleanly, as after any change of the bridge.

## Every machine: the timing report and the [host] lines keep their decimal point (1.9.0)

The performance specialist found an Atari ST export's timing report (`RETRORECOMP_TIMING_REPORT`) written with decimal commas on a
French Windows (`"guest_seconds":0,500000000`): an invalid JSON. Our own code sets no numeric locale (only the launcher's
`LC_CTYPE`); the Atari ST engine sets the player's, and every `%f` then followed it. The host kit now writes its numbers in the C
numeric locale and gives the engine's back afterwards (`rrhk_numeric_begin` / `rrhk_numeric_end`): the timing report, with the
machine's own part written inside it, the `[host] sync to display` line and the test run's JSON on stderr, and the Hz shown by the
Sync to display notice, the same figures on every machine. Cold code: written once at exit or when the sync changes, never per
frame. Checked by the host kit's capabilities self-test: with a decimal-comma locale in force, the report's numbers keep their point
and the locale is given back (758 checks pass; with the switch disabled, the two new checks fail).

**Stamps**: the host stamp of all 21 profiles; no game stamp, quick states unchanged.

## Every machine: the graphics card first, the software renderer said when it is used, the visible picture alone uploaded (1.9.0)

Arthur's rule (20 November 2026): what the graphics card can do goes through it. The game's window already asks for an accelerated
renderer (Direct3D 11 on Windows, Direct3D 12 in Variable refresh, OpenGL on Linux) and scales the picture with the graphics card
(one texture, `SDL_RenderCopy`): measured on a copy of a 1.8.0 Master System export, drawing 0.13 ms a frame on Direct3D 11 against
0.59 ms when SDL's software renderer is forced. The software scaler that the performance figures showed comes from the diagnostics'
`SDL_VIDEODRIVER=dummy`, whose only renderer is the software one.

- When no graphics card can be used at all (SDL creates no accelerated renderer), the window now says so once, when no other notice
  shows: « Software rendering: no graphics acceleration », in the five game languages, and the log adds a line. Never under the
  diagnostics' dummy driver.
- The plain path (no Scale2x, no xBR) uploads only the visible rectangle of the picture, the part the copy draws, not the whole store.
  The presented frame is the same: the host kit's capabilities self-test shows a picture smaller than its store with blue past it,
  checks its corners and that no blue reaches the window, and digests the whole frame; the digest is the same with the full upload
  and with the visible rectangle (`65f55465`, 766 checks).

Later, in an optimisation release: Scale2x and xBR on the graphics card (SDL2's renderer has no shaders), and telling a CPU
rasteriser that calls itself accelerated (Windows' WARP, Mesa's llvmpipe).

**Stamps**: the host stamp of all 21 profiles; no game stamp, quick states unchanged.

## Every machine: CRT and LCD looks in F3 (1.10.0)

The host kit's F3 gains **CRT flat**, **CRT curved** and, on the handhelds, **LCD grid** (decision
[D35](HOST_KIT.md#d35)). These are host files only:
- `native/scanlines.h` and `native/scanline_sdl.h`;
- `native/display_settings.h`, `native/retro_menu.h` and `native/game_options.h`;
- `native/runtime_catalog.inc` (three names);
- the kit's shell, `hostkit.h` and `hostkit_internal.h`;
- the Master System / Game Gear, Game Boy and Game Boy Advance adapters.

So the host stamp of every host-kit machine moves and its exports are upgraded (rebuilt), never rediscovered. The
game part is unchanged.

With a graphics card the two CRT looks are drawn by CRTS on Direct3D 11 or OpenGL (stage 2). That adds host files
`native/hostkit/shell/rrhk_crt_shader.inc` and `rrhk_crts.inc`, which `retrorecomp/hostkit.py` stages beside the shell,
and the notice `licenses/crt-lottes.md`, which every game on the host kit embeds.

F3's notice now names every filter in the game's language (it was English, except « Pixels nets » in French).

Preferences: `[<Console>.Video] filter` takes 4 (CRT flat), 5 (CRT curved) and 6 (LCD screen). An export of the
previous release reads those values as sharp pixels and keeps working.

Each look then gained a style (27 November 2026, after the players' first shots): `[<Console>.Video] crt_style` (soft,
sharp, arcade) and, on the handhelds, `lcd_style` (real screen, grid), rows of the options page (D35). Host files again:
`native/scanlines.h`, `native/scanline_sdl.h`, `native/game_options.h` (filter 6 is named « LCD screen »),
`native/runtime_catalog.inc` (seven strings), the shell with `rrhk_crts.inc` and `rrhk_crt_shader.inc`, `hostkit.h`,
`hostkit_internal.h`, and the CPS-1 / CPS-2, Neo Geo, Game Boy and Master System / Game Gear adapters (the arcade boards
start in the arcade style; the handhelds name their screen). Every host-kit machine's host stamp moves; exports are
upgraded, never rediscovered. The previous release ignores the two new keys.

## Every machine: a pad plugged in during play reaches the game; a missing pinned pad no longer blocks its player (1.10.0)

## Mega Drive and Super Nintendo: no compatibility key for quick states (1.10.0)

Builds of 1.7.6 to 1.9.1 still accepted a quick state of 1.7.4 (the key listed once for 1.7.5 stayed in the table), while
refusing a 1.9.1 one, although the state layout had changed since 1.7.4. The table (`console16_state.STATE_ABI_174`), the line
`write_config` wrote for it and the loader's list of accepted keys (`native/console16_state.c`) are removed: the loader compares
one key, the build's own. A state of any other build is refused (« No compatible quick state to load »; a headless run exits 7),
and nothing is loaded. Cartridge saves are not quick states and are untouched. The Neo Geo, CPS-1, CPS-2, PC Engine and
PlayStation never listed a key in 1.10.0; the X68000 has its own state code and none either.

- **Proof:** `tests/test_legacy_compat.py` builds the real loader with the header the converter writes (Mega Drive and Super
  Nintendo) and offers it the 1.7.4 keys, a key one character off and a foreign one: all refused, nothing restored; its own key
  loads. Sonic The Hedgehog and Super Mario World converted with this change: `tools/console16_state_selftest.py` passes (fresh
  process replay, 8 invalid files refused) and each refuses a state carrying the 1.7.4 key (exit 7).
- **Stamps** (`compilation_inputs.role_stamps`, against the tree before the change): the **game** stamps of the Mega Drive, the
  Super Nintendo, the Neo Geo, CPS-1, CPS-2, the PC Engine, the PC Engine CD and the PlayStation move (they share
  `console16_state.c`); all of them already move in this release. No host or build stamp moves.
- **Quick-state keys:** the Mega Drive's and the Super Nintendo's move (their key hashes `console16_state.c`; both had already
  moved since 1.9.1, so no further state of a release is refused). The Neo Geo, CPS-1 / CPS-2, PC Engine and PlayStation keys are
  unchanged. **Hot path:** none (the comparison is made when a state is loaded).

## PC Engine CD: a new memory starts formatted, and a disc records nothing (1.10.0)

Two changes in files the HuCard games also compile (`native/pce_machine.cpp`, `native/pce_main.c`, `retrorecomp/pce_conversion.py`):
- a disc game without a save file now finds a **formatted** backup memory (the file system header, nothing stored), as a HuCard game, Beetle and MAME do. A blank memory made Dungeon Explorer II refuse to
  create a save (« please initialize backup RAM »). One function (`format_backup`) now serves both;
- a disc game keeps **no player's record** (F12 is off): the code a player reaches past the routes is loaded from the disc and a disc conversion never used the record.

The PC Engine CD also becomes **supported** (its profile, [PC_ENGINE_CD.md](PC_ENGINE_CD.md) section 8). Measured against `0d782840` (`compilation_inputs.role_stamps`, all 27 machines): **the PC Engine game stamp** and
**the PC Engine CD game stamp** move; no host or build stamp and no other machine's stamp. A PC Engine export is converted again once with the same result (the HuCard's memory and record are unchanged). PC Engine CD
exports (none released) are converted again; their save files are read as before.

## Every machine: a pad plugged in during play reaches the game; a missing pinned pad no longer blocks its player (1.10.0)

Owner's report of 27 November 2026 (Alex Kidd in Miracle World): with player 1 pinned to his first pad on F2's Gamepad
row, another pad, or the same pad on another USB port, answered the menus but never the game. Player 1 waited for the
pinned pad, and the same pad came back under another GUID (another CRC of its name, another SDL driver), so it never
matched. The host kit now deals the pads again on every plug and unplug (decision
[D11](HOST_KIT.md#d11), hot-plug paragraph):
- an unplugged pad frees its player;
- a pad back takes the player it left when that player is still free;
- any other pad goes to the first free player, so player 1 first;
- a player whose pinned pad is missing takes a stand-in, shown « Pad (in place of pinned pad) », until the pinned pad
  returns and takes it back;
- a pinned pad is matched by vendor and product, not by the whole GUID;
- in a multiplayer session the local seat (player 1's slot) takes another plugged pad when its own is unplugged.

Host files only: `native/hostkit/shell/rrhk_input.c` and `native/runtime_catalog.inc` (one name, « %s (in place of %s) »).
So the host stamp of every host-kit machine moves and its exports are upgraded (rebuilt), never rediscovered. The
game part is unchanged. Preferences are unchanged: a `device=<GUID>` saved by the previous release still pins its pad.

## Linux: the full shared base is accepted, Fedora's packages are checked, progress lines follow the language (1.10.0)

Found on 27 November 2026 by converting five games on WSL Ubuntu 26.04 and Fedora 45 (published 1.9.1 as the control). What
changes for a player:
- **The full shared base is no longer refused.** A player with no local base (the Linux `.tar.gz`, the bare executable, a lost
  base) downloaded the 261 MB full base, no. 28 (1,218,222,201 bytes unpacked), and the converter refused it as an
  unreadable format because it bounded the unpacked size to 1 GiB; every conversion then did a full discovery. The bound is 8 GiB
  (`BASE_UNPACKED_LIMIT`, only an anti-zip-bomb ceiling: the server stays well below it, and below the ceiling of the oldest converter
  it serves, `knowledge_exchange.base_unpacked_ceiling(version)`, a pure function the site can mirror: 1 GiB up to 1.9.1), the full
  archive's size bound 1 GiB (`BASE_FULL_LIMIT`, was 512 MiB); before a base is unpacked the disk must hold its unpacked size plus
  256 MiB, else the update reports the existing `disk` error (`require_room_for`); the member bound (250,000) is far
  above the base's 5,370. An archive beyond a bound now says so (reason `too_large`, « the base archive is larger than this version
  accepts: update Retro-Recomp ») instead of « a format this version cannot read », in the window and on the command line.
  The batch line no longer prints the raw code (« Shared base: format The conversions go on... »): every error the base can return is
  named, in the eight languages (`shared_batch.base_problem`, shared by the window and `batch`).
- **Fedora and its relatives get the dependency check.** The build packages were checked with `dpkg-query` only, so on Fedora
  and Bazzite nothing was checked and a missing `-devel` header failed later in CMake. The distribution is read from
  `/etc/os-release` (`ID`, `ID_LIKE`); Fedora, RHEL-like systems are checked with `rpm -q` against the 27 dnf names (the apt list
  name for name) and installed with `pkexec dnf install`; `batch` appends the install command to its missing-tools error. An
  image-based system (rpm-ostree) is sent to a toolbox or distrobox with the command, and nothing is attempted on the system.
  [LINUX.md](LINUX.md) and [INSTALLING.md](INSTALLING.md) give the command. Bazzite itself has not been tested.
- **No French progress line in an English run.** `Compilation du traducteur Z80 → C…` had no English form, and the shared steps
  and the batch's own lines (`Niveau de scan…`, `Ancien exécutable conservé…`, ScummVM data) were printed untranslated by `batch`
  and the window's batch log. They now pass through `i18n.log_text`: the seven shared-step lines come out in the player's language
  in all eight (the window's own step names, `deps_step_*`), the others in English; French stays French.

**Stamps**: none moves. Only interface modules changed (`knowledge_exchange`, `online`, `shared_batch`, `updater`, `i18n`,
`gui_sharing`, `gui_conversion`) and `RetroRecomp.py`; `core.py` and `batch.py` are game inputs and were left alone on purpose, so
no export is rebuilt or rediscovered. The role stamps of all 27 machines were compared before and after: identical. Locale files
(`assets/locales`) gain one key, `base_error_toolarge`.

## Every machine: automatic console detection refuses firmware and other machines' files, and finds MSX1 games it missed (1.10.0)

Found on 27 November 2026 by running the detection of the window's drop and of `batch --system auto` over a player's whole library
(12,347 cartridge, disk and disc files) and over his frontend's bios folder (1,503 files). What changes for a player:
- **76 more MSX1 cartridges are recognised by content when nothing else says the machine.** A loose `.rom` (or the one `.rom` of a
  ZIP) is an MSX cartridge when the BIOS would take it: an "AB" header with an INIT pointer below C000h. The sniff used to want
  every routine pointer in range and the reserved bytes empty, so a file dropped from outside an `msx2` folder, or with the console
  on Automatic, said « Unknown console » for 77 of the 439 MSX1 zips of one library (Hydlide 3 and many others write text over those
  fields); 76 are recognised now. The path with the console chosen, or from an `msx2` folder (`read_cartridge`), was not affected
  (438 of 439 before and after). R-Type is not converted: its mapper is not supported (384 KiB, its 4000h page fixed to a late bank,
  its 8000h page switched by writes to 7000h-7FFFh), and its "AB" header, at 3C000h, is not where the BIOS looks.
- **Firmware is refused, with its reason, instead of converted as a game.** The Mega-CD boot ROM (Mega Drive header), the BS-X
  BIOS, the Super Game Boy cartridges and the Sufami Turbo base (Super Nintendo), the PC Engine CD System Card dropped as a `.pce`, and
  the MSX system ROMs (disk, MSX-MUSIC, BASIC and language extensions, RS-232C, machines' whole firmware) give a sentence that says
  what the file is. Nothing is converted from them; the firmware search still finds the System Card and the MSX BIOS as before.
- **Sufami Turbo games are refused as unsupported** (they need the Sufami Turbo base cartridge in the console), instead of being
  converted as plain Super Nintendo games.
- **A `.d88` of an X1, PC-88 or PC-98 (2D, 2DD, 1D, 1DD) and a `.m3u` of discs are no longer taken for X68000 disks**: the X68000
  claims a `.d88` only when its header says 2HD and a playlist only when it lists X68000 floppy images. The header test is the
  reader's own (`x68000_media.d88_media`), so a raw 2HD image named `.d88` whose first sector is zeros is still read as before.
- **An Amiga `.lha` with several WHDLoad slaves says so**: « holds several WHDLoad slaves (...): one install per archive is
  expected », in the eight languages, where it said it held none.
- The disks of an Amstrad CPC game named « (Disk 1 of 2) » are queued one by one: they were grouped into an MSX2+ playlist that failed.

**Stamps**: the game stamp of every machine moves (the shared `retrorecomp/cartridge16.py`, the Mega Drive and Super Nintendo
readers' firmware checks); this is on top of the 1.10.0 shared header, which moves them already. The MSX, MSX2 and MSX2+
game stamps (`msx_rom`, `systems/msx`), the Amiga 500 and 1200's (`amiga`, `systems/amiga`), the X68000's (`systems/x68000`, `x68000_media`), the PC
Engine's (`pce_rom`) and the PC Engine CD's (`pcecd_card`) move for their own file. Interface modules changed without a stamp:
`rom_sources` (the CPC disks), `i18n` and the locale files (`amiga_several_slaves`). Exports are upgraded (rebuilt), never
rediscovered; no learned path is lost.

## ZX Spectrum: supported, and listed in every installation (1.10.0)

The ZX Spectrum leaves the experimental status on the owner's decision of 27 November 2026, after his play test (G14).

- **What changes:** the profile's status is `supported` and it is no longer developer-only: the window, the batch and the Options
  tab list it in every installation. A report's `status` field follows the profile. The Options note and the scan note are
  rewritten in the eight languages. Path sharing is declined on its measure (`DECLINED['path_sharing']`, G16 `-`): at most 0.089 %
  of the instructions of a long route would become native. Five risk cases join `tools/campaign-risk-cases.json`.
- **What does not change:** the machine, its native code and its routes. A game converted before and after is the same game.
- **Known limits, unchanged:** snapshots only (no tapes, +2A, +3 or disks); lines drawn at their end; a snapshot without a frame
  position starts at the interrupt's end; the game records nothing of the code a player reaches past the routes (its
  runtime-feedback kind, 28, is reserved and the F12 row stays OFF) ([ZX_SPECTRUM.md](ZX_SPECTRUM.md), section 5).

**Stamps**: the ZX Spectrum's game stamp (its profile and its conversion module); nothing else. The machine was developer-only,
so the only exports are the maintainer's own: a new conversion rebuilds them.

## Commodore Amiga 500 and 1200: the detection chooses the install's slave as the conversion does (1.10.0)

Found while reviewing the section above: of a player's 4,788 WHDLoad archives, 40 hold several slaves, and the detection (the
window's drop, `batch --system auto`) refused all 40, while the conversion itself (`amiga_whdload.install`) already chose the
game's slave when one is named as the install's folder ("Superfrog/Superfrog.Slave" beside "Superfrog/SuperfrogIntro.Slave").
Both now ask one chooser, `amiga_whdload.slave_choice`, reading the archive's headers only:

- **The game beside its Intro, an editor, a save-disk maker or a memory variant converts**: 25 archives (Superfrog, Fuzzball,
  Entity, Golden Eagle, Jetstrike, Renegades and its editor, Legend and its save-disk maker, 3D Pool, Virocop...).
- **The same slave also kept in the data folder** (same size and stored CRC) takes the copy in the install's folder, the one its
  icon starts: 4 archives (Magicland Dizzy and Western Games). Different slaves of that name are still refused.
- **An archive of several games is still refused**, with the « several slaves » sentence: 11 archives (a game and its data disk or
  expansion, such as Populous 2 & Challenge Games or Vroom & Data Disk, two-disk collections, and Time Runners' 30 episodes). Each slave
  as its own export is a later item.

The folder scan of the 40 gives 29 accepted, 11 refused with that sentence. Renegades (an editor slave beside the game) and Superfrog
(its Intro), converted through `batch` with automatic detection at the standard level, choose the game's slave and reach the game: the
fresh same-machine reference agrees on both routes of 3,600 frames, with no interpreter fallback on the tested scenarios. An archive with
one slave is chosen as before: Lotus 2 converted before and after this change (same snapshot folder, standard level) gives the same
seven replay traces, results and frames byte for byte. Its two executables (28,445,184 bytes unpacked) differ only where the game stamp
is written: the build folder's name (15 times), the quick-state key (it hashes the game stamp) and vAmiga's compile date, a fresh build.

**Stamps**: the Amiga 500 and 1200 game stamps (`retrorecomp/amiga.py`, `retrorecomp/amiga_whdload.py`), already moved by the
section above and by 1.10.0, and with them the Amiga quick-state key, as for every game-stamp change. No host stamp; the play of an
archive that was accepted before does not change.

## ZX Spectrum: converted through batch and the window on a developer tree (1.10.0)

`zxs_conversion.developer_available()` is True, as the SG-1000 and the ColecoVision are available: `RetroRecomp.py batch --system zxs`
and the converter window convert the Spectrum, and batch writes the report's `simulation_identity`, without which the multiplayer
lobby refuses a game. The profile stays `developer_only`: no installation lists it for players. Proof: Manic Miner converted with
`batch --system zxs` from an empty scratch library: its report has the identity (engine pins, ROM, the top-level firmware record) and
`lobby_check.game_from_report` accepts it (two seats).

## ZX Spectrum: the floating bus is sampled at the I/O cycle's end (Arkanoid's speed) (1.10.0)

The owner found Arkanoid too fast and lopsided. Compared with MAME 0.289 (a private oracle) from the same snapshot with the same
inputs, our machine ran Arkanoid's game loop twice a frame: its raster loop reads the floating bus until four FFh in a row, and
sampled 3 T-states into the I/O cycle our reads landed on bitmap bytes where MAME's land on attributes, so the loop ended after
about 30 lines instead of the whole paper. The sample moves to the cycle's end, 4 T-states after its start and its contention
(`ZXS_FLOATING_SAMPLE`, as Clock Signal and MAME do). Proof: one keyboard read a frame as in MAME; the paddle's positions match
MAME's on every frame of four authored holds (ball resting and in flight, left and right), one frame earlier; three more machine
checks pin the cycle's end (112 in all). The resting-ball asymmetry (2 a frame left, accelerating to 13 right) is the game's, as in
MAME. The 128K's first fetch stays the guide's (unverified; no panel game reads the floating bus there).

**Stamps**: the ZX Spectrum's game stamp; nothing else. Exports of the machine (experimental, developers only) are rebuilt by a
new conversion. The panel of eight passes again (0 instructions interpreted, native = reference, packed copy and quick states;
Arkanoid plays to frame 2,037 with 303 distinct pictures); Manic Miner's single sweep of the ports ending in 1Fh reads screen
bytes either way and it plays on; Elite stops on its title as before.

## ZX Spectrum: a game that polls the Fuller port gets an idle Fuller box (Match Day II) (1.10.0)

Match Day II reads the Fuller joystick's port (7Fh) every frame, even with the Kempston chosen. Without a Fuller box that port floats,
and since the floating bus the screen bytes read there moved its menu's cursor with no key held (the key's release reached the
keyboard rows on its frame: an instrumented reference showed every row back to FFh). Reviewed data by its SHA-256
(`zxs_starts.FULLER_IDLE`, with the reason) gives the machine a Fuller box present and idle (port 7Fh reads FFh, image byte 31); the
floating bus itself stays the documented model. Proof: the menu route with a press and its release keeps the cursor still, native,
reference and the delivered game equal on every frame row; the panel's conversion still reaches the match; three more machine
checks (109 in all). The panel's reads of unattached ports were surveyed (docs/ZX_SPECTRUM.md, section 5). The quick state's layout
moves to `zxs-state-2` (the Fuller flag is checked): a quick state of the previous build is refused cleanly.

**Stamps**: the ZX Spectrum's game stamp; nothing else.

## ZX Spectrum: multiplayer, rollback on the game's own snapshots, two seats (1.10.0)

The Spectrum's games join the multiplayer session (`netplay_session`, two seats, rollback), offered nowhere while the machine is
developer only. The player (native/zxs_machine/zxs_player.c) gives the kit its snapshots (the quick state's body in memory, checked
whole, applied only then), a digest (FNV-1a 64 over the same bytes without the picture and the sound box), the match's start
(`session_begin`: the snapshot taken when the game opened) and nothing to gate in a silent frame; the adapter (`rrhk_zxs.inc`)
names them and carries the host's typing. Player 1 is on the snapshot's joystick interface, player 2 on the Interface 2 keys player 1
does not use. The report gains a top-level `firmware` record (the ROMs in bank order and each bank's SHA-256): a room refuses two PCs
on different ROMs before the match. `--snap-probe AT:N` checks the snapshots in one process.

- `--snap-probe` PASS on six panel games at two points each; Windows and WSL give the same digests on three; `netplay_game_smoke`
  PASS on Manic Miner (two seats, rollback 5, latency, jitter, loss, a save and load, a restart: 3,000 frames, 133 rollbacks).
- `tools/hostkit_session_selftest.py` (29 scenarios), `netplay_lockstep_selftest.py` (26) and `netplay_rollback_selftest.py` (15)
  unchanged and green.
- Not done yet: two PCs and the owner's play on them. Physical latency is not measured.

**Stamps**: the ZX Spectrum's game stamp (its player, adapter, headless file, profile, conversion); nothing else.

## ZX Spectrum: the ULA's memory contention is modelled (1.10.0)

The Spectrum turns the chain's contention on (`Z80Machine.contention`, below) with its own rule (`zxs_contend_memory`,
`zxs_contend_io`, native/zxs_machine/zxs_machine.c): 4000h-7FFFh, and the 128K's odd RAM banks paged at C000h, are held off by 6, 5,
4, 3, 2, 1, 0 or 0 T-states by the moment within the first 128 T-states of each of the 192 paper lines, from T-state 14335 of the
frame (48K, 224 a line) or 14361 (128K, 228 a line); an I/O cycle by the four documented cases of its high byte and bit 0. The rule
is checked against those documented numbers (32 more checks in tools/zxs_machine_selftest.py, 86 in all); the reference runner counts
each step from the machine's clock. Games run at the machine's speed rather than faster: with contention Manic Miner's play route
runs 19 % fewer instructions in its 2,100 frames, Head over Heels' 8 %.

- The panel of eight converts again with no instruction on the fallback, native equal to the reference on every route, the
  compressed copy equal and the quick states checked in a fresh process; seven reach play. Elite still halts in its own decryption,
  so contention is not its cause (its report says so).
- Not claimed: the pattern is the documented one, not measured on a real Spectrum here; the refresh cycles are not contended; the
  +2A/+3 are out of scope. Nothing claims exact timing.
- The floating bus: an unattached port reads the byte the ULA is fetching (bitmap, attribute, next bitmap, next attribute, then
  FFh, in each 8 T-states of the paper; first fetch at 14347 on the 48K, 14368 on the 128K, from Ramsoft's guide), sampled 3
  T-states into the I/O cycle the evaluator walked; 20 checks. Arkanoid now plays its first round (it froze after frame 1,409
  without it). Elite halts the same way with both: neither is its cause.
- Exports made before this change run without contention; the converter rebuilds them (the game stamp moves).

**Stamps**: the ZX Spectrum's game stamp (its machine, glue, reference runner, builder, profile and conversion); nothing else.

## Amstrad CPC: supported, in every installation (1.10.0)

The owner played the three delivered CPC games and gave G14 (27 November 2026), so the CPC leaves the experimental status
(`docs/AMSTRAD_CPC.md`): `AmstradCpcProfile` is `supported`, its Linux conversion witnessed (five panel games converted in WSL
from the same commit as on Windows, equal final checks and multiplayer digests), and no longer `developer_only`: the packaged
converter lists it, identifies its disks and converts them (`available()` is the default; `cpc_conversion.developer_available`
is gone). The Options note says what it converts in the eight languages; the report's `delivery_note` no longer says « developer
only, experimental »; five risk cases join `tools/campaign-risk-cases.json`; paths are not shared (`DECLINED['path_sharing']`,
G16 `-`: received paths add no native instruction and save one learning pass). The optimisations on the maintainer's list (no
picture on a silent rollback frame, the board caught up only at its events) stay out.

**Stamps** (`compilation_inputs.role_stamps`, 27 profiles, before and after): the CPC's game stamp only
(`systems/amstrad_cpc.py`, `cpc_conversion.py`); no host or build stamp, no other machine. Exports made by a development tree
before this change convert again under the new game stamp; no released export exists.

## ZX Spectrum, SG-1000, ColecoVision, MSX, MSX2, MSX2+, Amstrad CPC: the build tracks what a game's resources embed (1.10.0)

The resource compiler (llvm-rc) reads the files content.rc names (the ROM, the machine image, the notices, the icon through the
`.rc` file it includes) but reports none of them to the build, and neither does the assembler's `.incbin` in the Linux embedding. A
work folder converted again with other bytes under the same names linked the old resources. It was found on the ZX Spectrum on 22
November 2026: Match Day II's packed replay caught it; Head over Heels' stale joystick byte, which only the window reads, was not caught.
`retrorecomp/resource_rebuild.py` gives these machines' game projects machine-neutral CMake lines: when the project is configured,
they read content.rc (and the `.rc` files it includes) and `embedded_resources.S`, and name the files each embeds as its
`OBJECT_DEPENDS`; the files that list them are configure dependencies, so a change of names configures again. No file is touched by
hand (the Spectrum's touch of 4f7f1fef is gone), and an unchanged project still builds nothing.

- `tests/test_resource_rebuild.py` builds a small project with these lines on the portable toolchain (CMake, Ninja, llvm-mingw): a
  changed RCDATA file and a changed icon of an included `.rc` file each rebuild the resources and link the new bytes; a build with
  nothing changed does nothing. The same check of `.incbin` passed in WSL (Debian 13).
- The CPS-1, the PC Engine, the PC Engine CD and the PlayStation keep their own « touch content.rc », and the Game Boy Advance and
  the Neo Geo have none: they move to this helper on their owners' branches.

**Stamps**: the game stamps of the ZX Spectrum, the SG-1000, the ColecoVision, the MSX, the MSX2, the MSX2+ and the Amstrad CPC
(`shares:z80_chain_glue` gains `retrorecomp.resource_rebuild`; their builders' game CMake lines change); the compiled game is the
same; nothing else.

## MSX, MSX2, MSX2+: sprite flicker reduction, on the F2 options row (1.10.0)

The MSX family gets the option of the Master System, the SG-1000 and the ColecoVision, **off by default**, saved in `[MSX]
reduce_sprite_flicker` of `datas/Retro-Recomp.ini`. Its key is not F5: on the MSX, as on every computer, F5 held is « fast loading »
(`rrhk_computer.inc`), so the option lives on the F2 options row only. The shared piece `rrhk_sprite_option.inc` takes a row key for
that (`RR_SPRITE_OPTION_KEY`, here `RRHK_ROW_SPRITES`, a key past the scancodes that no keyboard sends) and the row's and the help's
words; the help line says « F2 Reduce sprite flicker (options) », in the five game languages. Turned on, both video chips also draw the
sprites past the line limit, behind the others: the MSX1's TMS9918A past the fourth (`tms9918_set_all_sprites`), the V9938 past the
fourth in sprite mode 1 and past the **eighth in sprite mode 2** (`msx_v9938_set_all_sprites`). It is a switch of the picture, not part of
either chip's state: the fifth- and ninth-sprite flags, the collision flag and its coordinates, the quick states and the multiplayer digest
are unchanged, and each player of a match chooses their own. Like the others, it can show a sprite a game meant the limit to hide.

- **Off is the old picture**: Nemesis (MSX1) and Aleste (MSX2, Graphic 4, sprite mode 2), each converted from e6bc5eec and from this
  branch, their delivered games replaying the conversion's play route: every one of the 3,599 frame rows (CPU, RAM, picture, sound, sample
  count, PC) of each game is equal to main's.
- **On changes only the picture**: with it on (the headless `--all-sprites 1`), CPU, RAM, sound and PC are equal on every row; the
  pictures differ on 163 frames of Nemesis (its ship's explosion and an enemy, missing on the line its four spinning enemies share, show
  whole) and 137 of Aleste (its explosions are drawn whole).
- **The Master System, Game Gear, SG-1000 and ColecoVision are byte-identical**: the shared piece with its default key (F5) compiles to
  the same machine code and the same strings as main's (its preprocessed text differs by one `(int)` cast, which C applies anyway); their
  adapters are untouched.
- Checks: 19 new V9938 fixtures in `msx2_checks_sprites.c` (sprite mode 2: the ninth and tenth drawn behind, S#0-S#6 the same with and
  without; sprite mode 1 on the V9938: the fifth and sixth drawn, S#0 the same), `tests/test_tms9918_sprites.py` (the MSX row key, both
  chips, nothing in the state). The game with the new adapter builds and runs windowed with the preference on and off (exit 0 at its frame
  limit); the F2 row itself was not pressed by a test (the host-kit A/B harness does not take an MSX project yet).

**Stamps** (measured with `compilation_inputs.role_stamps` against e6bc5eec): the game stamps of the MSX, the MSX2 and the MSX2+ move
(the V9938's drawing, the MSX header, the headless option and the MSX build, which stages `rrhk_text.h`); the host stamp of every machine
on the host kit moves (`hostkit.h` gains `RRHK_ROW_SPRITES`, the shared piece its row-key parameter, the MSX adapter its row, and the MSX
profiles now hash `shares:hostkit_sprite_option` and `shares:hostkit_text`); no build stamp moves; no quick state changes.

## SG-1000 and ColecoVision: sprite flicker reduction (F5), the Master System's option; one shared text (1.10.0)

The TMS9918A shows four sprites a line. The SG-1000 and the ColecoVision now have the Master System's **F5** option (off by default,
saved in `[SG1000.Video]` / `[ColecoVision.Video] reduce_sprite_flicker`, the same strings, menu row, icon and help line, from one new
piece `native/hostkit/adapters/rrhk_sprite_option.inc` that the Master System and Game Gear adapter uses too). Turned on, the chip also
draws the sprites past the fourth, behind the others (`tms9918_set_all_sprites`, `native/tms9918`): a switch of the picture, not part of
the chip's state, so the fifth-sprite and collision flags, the quick states and the multiplayer digest are unchanged, and each player of
a match chooses their own (the Master System keeps sealing its option for the session). It can show a sprite a game meant the limit to
hide (Bump 'N' Jump draws cars over its status line).

- **Off is the old picture**: every frame row of Bump 'N' Jump over 2,100 frames is equal to the old chip's; with it on, CPU, RAM, sound
  and PC are equal on every row and only the pictures differ (438 frames). During a jump every car is whole.
- **MSX untouched** (the shared line renderer; the V9938 never asks): the final checks of an MSX1 and an MSX2 game are equal to main's.
- **Master System and Game Gear**: behaviour and screens of the menus and help equal to main's (checked by building a game of each and
  driving the old and new adapter on probe copies); multiplayer sealing read in the code, not run.
- Checks: `tools/tms9918_sprite_selftest.py` (44), `tests/test_tms9918_sprites.py`, F5 in both player self-tests.

**Stamps** (measured with `compilation_inputs.role_stamps`): the host stamp of every machine on the host kit moves (`retrorecomp.hostkit`
stages the new piece); the game stamps of the SG-1000, the ColecoVision, the Master System, the Game Gear, the MSX, the MSX2 and the MSX2+
move (the video chip's files, `shares:tms9918`, and the option's); no quick state changes.

## SG-1000 and ColecoVision: supported (1.10.0)

Both profiles move from `experimental`, developer only, to **`supported`** (the owner's G14 of 27 November 2026, [QUALIFICATION.md](QUALIFICATION.md)):
every installation lists them, the Linux converter takes them (`linux = 'witnessed'`), and the interface notes, the scan note and the delivery note of a
report say so in the eight languages. What a conversion does is unchanged: the same translation, checks, player and routes.

- **Stamps:** only the **game stamps of `sg1000` and `coleco`** move (their profile and conversion modules); no host or build stamp, and no other
  machine's. No release carried these two machines, so no player's export is concerned; the maintainer's own exports reconvert once.
- Paths are not shared (G16 `-`). Their runtime-feedback kinds (29 and 30) are reserved by [the shared change](#every-machine-feedback-kinds-28-to-31-reserved-for-the-zx-spectrum-sg-1000-colecovision-and-amstrad-cpc-1100); nothing is recorded under them.
- `tools/campaign.py` reads the ColecoVision's ROM folder as `colecovision`, and `tools/campaign-risk-cases.json` lists four cases for each machine.

## Z80 chain (MSX family, SG-1000, ColecoVision, ZX Spectrum, Amstrad CPC): no bound on the code learned from RAM, and the reports count windows and bodies apart (1.10.0)

The chain kept at most 4,096 windows twice over, and kept none of it quietly. A headless run learned at most 4,096 windows
(`learned[4096]` in `native/z80_chain_glue.inc`, the rest dropped), and `native/banked_emitter.inc` read at most the first 4,096 lines of
`native.patterns`, which `learn_passes` writes **sorted**: past 4,096 words only the 4,096 lowest in hex order were translated and the
subset moved from one pass to the next. Carrier Command on the CPC (7,382 words) learned 3.96M, then 0.53M, then 3.43M interpreted
steps: the words learned by the last pass all sat past line 4,096. Found and diagnosed by the CPC specialist.

- **The emitter reads every window of the file**; its pool (the table of bodies) grows while the windows are interned. The guard tables
  are written sorted by key, so the size of the pool never shows in the output: **the generated files are byte for byte the same** for
  any game that was under the old cap (A/B on main 7c8b04ba and this branch, the SG-1000's Flicky and the MSX's Actman, with no
  `native.patterns`, 3,000 windows and 4,096 windows: every file of `generated/` equal; only `banked.sources` names the other work
  folder). The step loop and the reference copy of the nine machines of the chain render the same text (SHA-256, as for the
  contention); the emitter text itself changes.
- **The glue keeps every window a run learns** (`native/z80_learned_set.h`: a growing array in first-seen order and a hash table of
  indexes; the interpreter observes the windows of every step it runs, the old linear scan of a large set would have cost more). Staged
  for the five machines (`CHAIN_FILES`), included by the glue.
- **The reports** (`z80_chain_build.learning_record`, the five conversions of the chain) say three numbers apart: `learned_patterns`
  (the words of `native.patterns`, as before), `learned_pattern_bodies` (the native bodies the last generation made from them: a window
  whose instruction the ROM already holds, or that repeats another's, adds none), `learned_windows_loaded`, `learned_windows_unsupported`
  and `learned_windows_dropped` (words of the file the generator did not read: 0, never a bound). The generator also prints, for a
  game that learned, `learned: N windows read, M translated into new native bodies, K not translatable`.
- **Evidence**: `tools/z80_learn_cap_selftest.py` (builds from an authored cartridge, no ROM): the set keeps 200,000 windows once each in
  first-seen order; the emitter translates 3,000 and 6,000 windows into as many new bodies; a program that writes and runs 5,120
  routines from RAM learns them all and the passes go 5,120 then 0. On the old chain the same check fails on 5 of its 8 points (4,096
  windows loaded of 6,000; passes 5,120, 1,024, 1,024). `tests/test_z80_learn_cap.py` keeps the anchors without a compiler.
  **Carrier Command on the CPC** (the CPC specialist, 22 November 2026, this change at `ce2d503a`, an empty `native.patterns`, three
  passes, the 3,600-frame boot and play routes, the pinned 6128 firmware): the interpreted steps of the passes go 3,962,944 then 0
  (before: 3,962,944, 531,162, 3,428,853); 7,391 words learned, 5,922 translated into new native bodies, 7,391 windows loaded, 0
  unsupported, 0 dropped; the boot and play routes end at 0 interpreted steps (before: 1,657,977 and 1,770,876), native equals the
  reference, and the quick states pass in a fresh process.
- **Not changed, and not silent**: the Master System and the Game Gear keep their own, explicit limit of 4,096 windows a ROM
  (`library.PATTERN_LIMIT`, `native/learning.c`), the number of windows left out is counted and shown (`pattern_overflow`, the report's
  `windows_over_limit`); the shared records keep their own caps (`msx_knowledge.ROW_LIMIT`, reported as `truncated`).

**Stamps**: `native/banked_emitter.inc` is an input of every console's game stamp (the `ALL` group), so **every console's game stamp
moves**, though no generated byte changes for a game under the old cap; `native/z80_learned_set.h` joins the group of the seven machines
that share the glue. No quick state changes.

## Master System, Game Gear, MSX, MSX2, MSX2+, SG-1000, ColecoVision, ZX Spectrum, Amstrad CPC: the Z80 chain can model memory contention; no machine turns it on, no generated byte changes (1.10.0)

A machine whose bus holds the CPU off by the address and the moment of each bus cycle (the ZX Spectrum's ULA) now has a place on the
chain: `Z80Machine.contention` (`retrorecomp/z80_chain.py`, False by default). `retrorecomp/z80_timed.py` turns the bus-cycle table
(`z80_timing.py`, below) into one C evaluator (`banked_timed.h` and `banked_timed.c`, rendered, compiled once) and its Python model:
from the registers before an instruction and the T-state it starts at, each cycle asks the machine's rule (`rr_contend_memory`,
`rr_contend_io`, and `rr_contend_peek` for the operands) and every later cycle moves by the delay; the extra cycles of a taken branch
or a repeat are walked from where the base ends. For a machine with contention, each body captures its start state and adds the
delay to its count, the step loop adds it to a HALT cycle and to the acceptances (IM1 13 T, IM2 19 T with the vector at I:FFh, NMI
11 T, each acknowledge itself not passed to the rule), a redundant prefix is one M1 on its own address, and `cpu.prepare_reference`
gives the reference CPU of the counted fallback the same delays from the same text (its count from 0 plus `rr_timed_epoch`).
Contention needs the Z80's own counts (no cost table, no M1 wait states: a taken branch is told from them); both are refused.

- **One text, so native equals reference by construction**; the independent evidence stays the SingleStepTests check of the table,
  whose address resolution is now the evaluator's own (`tools/z80_timing_vectors.py` reads it through `z80_timed.address`: 59,072
  vectors, none differs).
- `tools/z80_timed_selftest.py`: the rendered C equals the Python walk on 14,376 cases (every encoding of the seven groups, taken
  and not, and the acceptances, under a Spectrum-shaped rule); a copy with HL read as BC differs on 56.
- `tools/z80_contention_selftest.py` (native/z80_contention_checks.c, the costs check's emitter): every encoding's body against the
  reference under an authored rule (not any machine's), in eight states with the code inside and outside the slow memory: with
  contention on both sides 14,248 runs agree; bodies with it against a reference without it differ on 6,469 (positive control);
  neither side, all agree; and each case's delay (bodies with less bodies without) equals the Python model on all 14,240 cases.
- **Identity**: the step loop, the emitter and the reference copy rendered for the Master System, the Game Gear, the MSX, MSX2,
  MSX2+, the SG-1000, the ColecoVision, the ZX Spectrum and the Amstrad CPC (its cost table included) have the same SHA-256 on this
  branch as on main d6cd0fa5 (27 files).
- The reference walks an instruction's base cycles before running it, as the bodies do (the extra cycles after): the rule and the
  operands it peeks are the machine as the instruction found it. Two authored cases of the self-test fail if it walks after: an
  OUT that pages the slow memory in under its own M1s (13 T against 23) and a store rewriting its own operand (13 T against 17).
- The step loop's contention lines (HALT, the acceptances in modes 1 and 2 and /NMI, the fallback's epoch) are compiled by
  `tools/z80_contention_loop_selftest.py` (`native/z80_contention_gate.c`, an authored rule that is no machine's), on the SG-1000's
  machine with `contention=True` made by `dataclasses.replace` (no machine of the converter turns it on) and an authored cartridge: one
  program in interrupt mode 1 and one in mode 2 (I = 03h, the vector at I:FFh), both with `EI; HALT` and 17 presses of Pause (/NMI).
  The native check equals the reference runner on every common field of the report and on every frame row (20 checks, 0 failed);
  the check with contention against a reference without it differs; and one mutation of the loop at a time (the HALT delay, the
  /NMI delay, the mode-1 delay, the mode-2 walk taken for mode 1) makes the check differ from the reference, while the mutation of
  the mode the program does not run changes nothing. A tool and its test (`tests/test_z80_contention_loop.py` keeps the mutations'
  anchors without a compiler); no stamp moves (the rule is declared outside the stamps).

**Stamps**: the game stamps of the Master System, the Game Gear, the MSX, the MSX2, the MSX2+, the SG-1000, the ColecoVision, the
ZX Spectrum and the Amstrad CPC (`shares:z80_main` gains `retrorecomp.z80_timed`; `retrorecomp.cpu`, `retrorecomp.z80_chain` and
`retrorecomp.z80_chain_build` change), with no change of any generated byte; nothing else.

## Master System, Game Gear, MSX, MSX2, MSX2+, SG-1000, ZX Spectrum: the Z80's bus cycles join the chain's shared module; no generated byte changes (1.10.0)

The ZX Spectrum's ULA holds the CPU off the bus by the address and the moment of each bus cycle (its memory contention, not modelled
yet). That needs, for every encoding, the ordered list of the cycles an instruction puts on the bus, not only its total.
`retrorecomp/z80_timing.py` is that list for the seven groups of the chain (unprefixed, CB, DD, FD, ED, DD CB, FD CB): each cycle an
opcode fetch, a memory read or write, an I/O read or write or internal T-states, with the address it carries read from the state
before the instruction, and the extra cycles of a taken branch or a repeating block instruction. Written from the Zilog manual with
Clock Signal (MIT) as a reference; Fuse's table (GPL) is not used. Nothing reads it yet: the evaluator, the emitter and the reference
CPU's copy come with the Spectrum's contention, which will turn it on for that machine only.

- **Checked independently, T-state by T-state**: `tools/z80_timing_vectors.py` expands the table's cycles into the address on the bus
  at every T-state from each SingleStepTests z80 vector's initial state and compares them with the vector's own: the cached sample
  (1,604 families, 32 vectors each: every unprefixed, CB, DD, FD, DD CB and FD CB encoding, the 80 defined EDs) and the whole files of
  the eight families whose branch or repetition the sample sees one way only, 59,072 vectors, none differs. The 71 families with a taken
  or repeating path are seen both ways, or (LDIR, LDDR, CPDR, OTDR, whose random states always repeat) end with exactly their single
  form's cycles, which that form's vectors check. Not in the corpus: the 12 prefix bytes (each counted as the M1 of what follows) and
  the 176 undefined EDs (two M1, 8 T). Positive controls: PUSH without its internal cycle differs on all its vectors, a refresh read
  after its increment on 1,560 of 1,604 families. `tests/test_z80_timing.py` also checks the totals the Z80 documents give.

**Stamps**: the game stamps of the Master System, the Game Gear, the MSX, the MSX2, the MSX2+, the SG-1000 and the ZX Spectrum (the
group `shares:z80_main` gains `retrorecomp.z80_timing`), with no change of any generated byte; nothing else.

## Master System, Game Gear, MSX, MSX2, MSX2+: the Z80 chain can pass 16-bit ports; their generated code, reference CPU and glue are unchanged (1.10.0)

The ZX Spectrum (its keyboard half-rows, the 128K's paging and AY) and the Amstrad CPC (every chip) decode the high byte of a port,
which the Z80 puts on the address bus: A for IN A,(n) and OUT (n),A, B for the others (after its decrement for OUTI and OUTD). The
chain passed the low byte only. `Z80Machine` (`retrorecomp/z80_chain.py`) gets `port_bits`, 8 (the default) or 16. A 16-bit machine's
generator re-spells the four shapes of I/O call the pinned emitter writes, in each file of bodies it has just written
(`banked_io16_file`; any other spelling is refused), and declares `sms_io_in16` / `sms_io_out16` in game_banked.h with
`SMSRECOMP_PORT16`; `cpu.prepare_reference(port16=True)` widens the reference CPU's port callbacks and passes the same addresses (the
interpreter decrements B after an OUTI's output: the copy gives the address the chip makes); native/z80_chain_glue.inc takes the
16-bit pair for such a machine. Its header says the includer defines exactly one pair, the 8-bit one by default, and the other pair is
poisoned after the include, so a wrong definition does not compile. No machine sets the field yet; the Spectrum and the CPC will.

- **Identical output, proved**: the emitter, the whole patched generator source, the step loop and the reference CPU's copy (plain,
  with the M1 count, with the NMI) have the same SHA-256 on main `b90ae9e6` and on this change for the Master System, the Game Gear
  and the three MSX profiles; native/z80_chain_glue.inc preprocessed for an 8-bit machine (`clang -E -P`) has the same SHA-256 before
  and after; the SG-1000's rendering by the SMS/GG specialist's tool gives its four reference values. `tests/test_z80_chain.py`
  checks that an 8-bit machine renders no byte of it.
- **The ports themselves, proved ROM-free**: `tools/z80_ports_selftest.py` builds the generator for a 16-bit machine, has it write and
  re-spell the bodies of the 28 I/O encodings (IN A,(n), OUT (n),A, both behind a prefix that does nothing, IN r,(C) and the
  undocumented IN (C), OUT (C),r and the undocumented OUT (C),0, INI, IND, INIR, INDR, OUTI, OUTD, OTIR, OTDR) and runs each against
  the 16-bit reference copy from five register states: the 140 runs agree on every access (direction, address, value), on PC, B, C and
  the cycles, and every first address is the one the Z80 puts on the bus (an independent rule in the check). Against the reference
  left at 8 bits, 132 of them differ (a positive control).
- In the same change, `Z80Machine.reset_registers` (default True): a machine whose program starts from a saved state (a ZX Spectrum
  snapshot) sets every register in its glue and the loop keeps them, instead of starting from the reset values of AF and SP; True
  renders the loop as it was.
- In the same change, `Z80Costs.repeat_compare`: a repeating CPIR or CPDR may cost its own count (the CPC's 8 T against 4 T for the
  other block instructions); by default the same as `repeat`, so a table that gives none keeps its text.

**Stamps**: the game stamps of the Master System, the Game Gear, the MSX, the MSX2 and the MSX2+ (`z80_chain.py`, `cpu.py`; the MSX
family also `z80_chain_glue.inc`), with no change of any generated byte; nothing else.

## Master System, Game Gear, MSX, MSX2, MSX2+: the Z80 chain can count a machine's own instruction costs; their generated code and reference CPU are unchanged (1.10.0)

A machine whose bus stretches the Z80's own T-states (the Amstrad CPC, whose gate array lets the CPU on the bus once per
microsecond, so that every instruction takes whole microseconds) needs its own count of each instruction on both sides of the
chain. `Z80Machine` (`retrorecomp/z80_chain.py`) gets a field `costs`, a `Z80Costs` or None (the default): a table of base
counts per encoding (no prefix, CB, DD, FD, ED, DD CB, FD CB), the extras of a taken JR cc, DJNZ, RET cc and CALL cc and of a
block instruction going round again (and, apart, of a repeating CPIR or CPDR: `repeat_compare`, the CPC's 8 T against 4 T for the
others; by default the same), the acceptances of /INT (modes 0 and 1, mode 2) and /NMI, one HALT cycle and a redundant
prefix. The emitter writes the table and a lookup in place of the Z80's own count, the step loop takes the HALT cycle and the
acceptances from it, and `cpu.prepare_reference(costs=...)` gives the reference CPU of the counted fallback the same table: it
applies the cost after each instruction, before the interrupts, telling a taken branch from its untaken form by the Z80's own
count. The CPC specialist fills the CPC's table; no machine sets the field yet. The ZX Spectrum does not use it (its ULA
contention is a delay per bus access, a later design).

- **Identical output, proved**: the emitter, the whole patched generator source, the step loop and the reference CPU's copy
  (plain, with the M1 count, with the NMI) have the same SHA-256 on main `f3fe139d` and on this change, for the Master System,
  the Game Gear and the three MSX profiles. `tests/test_z80_chain.py` checks that no costs, or the Z80's own, give the text
  byte for byte, and that a table renders its counts everywhere.
- **The costs themselves, proved ROM-free**: `tools/z80_costs_selftest.py` builds the generator patched for a machine with an
  authored table (a third of the encodings of every group, every extra changed; not a real machine's), has it write a body for
  each of 1,781 encodings, and runs every body against the reference CPU copied with the same table from four states (each
  branch taken and not, each block instruction ending and going round): 7,124 comparisons of the T-states and the PC, all
  agree. The same bodies against a reference copied without the table disagree in 2,424 (a positive control), and the Z80's own
  counts on both sides agree in all 7,124.

**Stamps**: the game stamps of the Master System, the Game Gear, the MSX, the MSX2 and the MSX2+ (`z80_chain.py` and `cpu.py` are in
the shared Z80 group), with no change of any generated byte; nothing else.

## Master System, Game Gear, MSX, MSX2, MSX2+: the Z80 chain can take an NMI; their generated code and reference CPU are unchanged (1.10.0)

The SG-1000 (its pause button) and the ColecoVision (its VDP's interrupt) have a /NMI pin that the banked Z80 chain did not know.
`Z80Machine` (`retrorecomp/z80_chain.py`) gets a field `nmi`, off by default; a machine that sets it gets, in the step loop, the
check of an edge of /NMI at the end of every instruction (`banked_nmi_edge()`, the machine's own) and the chain's single
`banked_accept_nmi`: the return address pushed, execution at $0066, IFF1 cleared and IFF2 kept, HALT ended, 11 T-states, never held
back by EI's one-instruction delay. `cpu.prepare_reference(nmi=True)` gives the reference CPU the same acceptance (the pinned
interpreter lets EI's delay hold an NMI back and keeps the Q and P latches); off, its copy is what it was.

- **Identical output, proved**: the step loop and the emitter the chain renders for the Master System, the Game Gear and the three
  MSX profiles have the same SHA-256 on main `e51658c5` and on this change, and so does the reference CPU's copy (plain and
  with the M1 count). `tests/test_z80_chain.py` pins it (the Sega mapper's loop is the file itself, and no machine without the pin
  renders a byte of the NMI).
- **The NMI itself, proved ROM-free**: `tools/z80_nmi_selftest.py` runs 28,800 register, flip-flop, HALT and EI-delay states through
  the chain's acceptance and the corrected reference; every one agrees. The same cases against the pinned interpreter fail in
  25,200 states (a positive control).
- The Game Gear's Gear-to-Gear link keeps its own `banked_accept_nmi` in `native/gg_link.inc` for now (its machine does not set
  the field); a later change can make it use the chain's.

**Stamps**: the game stamps of the Master System, the Game Gear, the MSX, the MSX2 and the MSX2+ (`z80_chain.py` and `cpu.py` are in
the shared Z80 group), with no change of any generated byte; nothing else.

## MSX, MSX2, MSX2+: the TMS9918A is a module of its own, the same pictures and sound (1.10.0)

The SG-1000 and the ColecoVision have the chip the MSX1 has. It leaves the MSX machine for `native/tms9918/`: `tms9918.h` (the state,
`Tms9918`, byte for byte the former `MsxVdp`; the port access; the interrupt level; `tms9918_line_end`, the per-line part of
`msx_advance`: draw the line, the sprite flags of the last visible line, the frame flag at line 192, the wrap at 262 or 313),
`tms9918.c` (the former `msx_video.c` and the port logic of `msx_machine.c`) and `tms_tiles.inc` (the former `msx_tiles.inc`, still
shared with the V9938; its names are the neutral `Tms*` / `tms_*`). The MSX keeps its PSG, frame trace and line hook around the call;
the ports 98h/99h and the PPI stay its own. The quick states and the rollback snapshot write the same bytes (layout `msx-state-6`).

- **Identical output, proved** (main `e51658c5` against this change): `tools/msx_reference.py` (the TMS9918A and AY-3-8910 fixtures,
  the BIOS and the authored cartridges) passes on both with the same JSON; one real conversion of an MSX1 game (Nemesis) and one of an
  MSX2 game (Aleste), from an empty scratch library, give the same conversion reports in every field but the engine's identity (one
  file more, so another hash): CPU, RAM, VRAM, picture and sound digests of every route, interpreted counts, native coverage.
- The shared module is compiled into every MSX program (`msx_build.SHARED_SOURCES`) and into the reference checks.

**Stamps** (measured with `compilation_inputs.role_stamps` on the 21 profiles, before and after): the game stamps of the MSX, the MSX2
and the MSX2+ move (new group `shares:tms9918`, the three files left the MSX group), nothing else: no host stamp, and the Master System,
the Game Gear and every other machine keep theirs.

## MSX, MSX2, MSX2+: the AY-3-8910 is a module of its own, the same sound (1.10.0)

The ZX Spectrum 128K and the Amstrad CPC have the sound chip the MSX has. It leaves the MSX machine for `native/ay38910/`:
`ay38910.h` (the chip's state, `Ay38910`: the tone, noise and envelope counters and the noise register, moved unchanged from
`msx_psg.c`; the tick, inline as it was there, which gives the three channel levels; the sixteen ayumi levels) and `ay38910.c` (the
reset and the restart of the envelope on a write to R13). `MsxPsgSynth` embeds the chip and keeps the MSX's own mixing (the key
click, the SCC, MSX-MUSIC) and resampling; the registers stay `MsxMachine.psg`. The quick states and the rollback snapshot write the
same fields in the same order (the struct's layout is unchanged: the chip at the place of the fields it replaces). Reviewed by the
MSX specialist.

- **Identical output, proved** (main `b90ae9e6` against this change): `tools/msx_reference.py` (the TMS9918A and AY-3-8910
  fixtures, a tone set through the BIOS and measured in the recorded sound, the authored cartridges) passes on both with the same
  JSON; one real conversion of an MSX1 game (Nemesis) and one of an MSX2 game (Aleste), from empty libraries
  (`tools/ab_conversion.py`), give the same conversion reports in every field but the engine's identity (two files more) and the
  executable's own bytes: the RAM, VRAM and PCM hashes of every route, the interpreted counts and the native coverage are equal.
- The tool says « FAILED » for an MSX conversion because it finds no build folder it knows for the MSX: both conversions of each
  game succeeded (their logs), and the reports are what it compares.

**Stamps** (measured input by input on the 21 profiles, before and after): the game stamps of the MSX, the MSX2 and the MSX2+ move
(new group `shares:ay38910`; `msx_psg.c`, `msx_machine.h`, `msx_state.c`, `msx_build` and the profile module changed), nothing else.

## MSX, MSX2, MSX2+: the glue and the build steps of the Z80 chain move to files every machine on the chain shares (1.10.0)

The SG-1000, the ColecoVision, the ZX Spectrum and the Amstrad CPC are the next machines on the banked Z80 chain. What was MSX only by
position in `msx_glue.inc` and `msx_build.py` becomes shared, so that there are not five copies:

- `native/z80_chain_glue.inc`: the names the generated bodies and the step loop link to, the instruction's start time, the wrappers that put
  the reference interpreter on the machine's bus, the fallback's accounting, the learning of code run from RAM, the dispatch miss and
  the catching up of the hardware after an instruction. Its header is the includer's contract (what to define before and after it; the
  optional `banked_nmi_edge`; a reserved name, `machine_instruction_cost`, for a machine whose video steals bus cycles). The MSX keeps its
  machine, its bus, its region map and the loop's include in `msx_glue.inc`.
- `retrorecomp/z80_chain_build.py`: the machine's own generator, the generated bodies (cartridge, further sources, `game.toml`, the reference
  interpreter's copy corrected for the machine, the rendered loop), the export of the reference's interrupt acceptance and the staging of
  files from a list of shared folders. `msx_build.py` keeps its `game.toml`, its media, its project and its runs; the shared modules it
  stages and compiles are one list, `SHARED_MODULES` (the TMS9918A today).

- **Identical output, proved** (main `f3fe139d` against this change): the generated files of one MSX cartridge and the C-BIOS (the bodies, the
  index, the layout, the rendered loop, `runtime_reference.c` and `.h`) are byte for byte equal (`banked.sources` only names another folder);
  `tools/msx_reference.py` gives the same JSON; one real conversion of an MSX1 game (Nemesis) gives the same conversion report in every field
  but the engine identity. `tests/test_z80_chain_glue.py` pins the contract (the names the rendered loop needs are in the glue or in its
  header, the MSX glue supplies what the header asks) and the build module.

**Stamps** (`compilation_inputs.role_stamps`, 21 profiles, before and after): the game stamps of the MSX, the MSX2 and the MSX2+ move (new
group `shares:z80_chain_glue`); nothing else.

## MSX, MSX2, MSX2+: the Z80 chain's build, run and learn helpers are in `z80_chain_build.py`, for every machine on the chain (1.10.0)

The machines that follow the MSX on the banked Z80 chain (the SG-1000, the ColecoVision, the Amstrad CPC, the ZX Spectrum) each needed the same
build steps; `retrorecomp/z80_chain_build.py` now has them once: `chain_project_cmake` (the CMake text of a machine's project: the reference runner,
the bodies, the native check, the machine's switches and player lines), `build_project`, `build_reference_runner`, `run_program` (one headless run and its
JSON report), `run_game`, `game_exit_code`, `frame_rows`, `differences` (the compared fields) and `learn_passes` (the learning loop). The MSX's builder
does not call them yet (a later change, with its identity proof); no generated byte of any machine changes.

**Stamps** (`compilation_inputs.role_stamps`, 23 profiles, before and after): the game stamps of the MSX, the MSX2 and the MSX2+ move (the file is in
their group `shares:z80_chain_glue`); nothing else.

## Z80 chain: the reference runner built alone writes the CPU headers a machine's reference main includes (1.10.0)

`z80_chain_build.build_reference_runner` built the corrected reference interpreter's copy but not the corrected CPU headers (`sms_runtime.h`, the
Q and P latches, the sequenced word reads): only the bodies' generation wrote them. A reference main that uses the translated register file
(`Z80Machine.reference_state`) therefore failed its first build when the runner was built before any body, and the ZX Spectrum worked around it in its
stage callback. The helper now writes the headers itself for such a machine, before the reference copy; a machine without `reference_state` is
untouched. No generated byte of any machine changes; the ZX Spectrum can drop its workaround.

**Stamps** (`compilation_inputs.role_stamps`, 26 profiles, before and after): the game stamps of the machines that own `z80_chain_build`
(the MSX, the MSX2, the MSX2+, the ZX Spectrum and the SG-1000) move because the file changed; nothing else.

## Z80 chain: the NMIs a machine takes are counted (`g_nmi_taken`), and the SG-1000's and the ColecoVision's reports print them as `nmi` (1.10.0)

The report of a machine run by /NMI showed `interrupts` 0, which counts /INT only and misled for the ColecoVision (its frame interrupt is /NMI).
The chain's NMI acceptance (`banked_accept_nmi`, rendered only for a machine with `Z80Machine.nmi`: the SG-1000 and the ColecoVision) now counts
what it accepts in `g_nmi_taken`, as `g_irq_taken` counts /INT; both machines' headless reports print it as `nmi` next to `interrupts`, their
reference runners count the NMIs they accept, and the field is compared between the native run and the reference like the others (and written in
each route's `final_checks`). The Master System, the Game Gear, the MSX family and the ZX Spectrum render exactly the same step-loop text as before
(checked by hashing it for each machine); only the SG-1000's and the ColecoVision's loops gain the counter.

**Stamps** (`compilation_inputs.role_stamps`): `retrorecomp/z80_chain.py` is a game input of every machine on the chain, so their game stamps
move with the file although no generated byte of theirs changes; the SG-1000's and the ColecoVision's move for the counter too.

## ColecoVision (experimental, developer only): a new machine on the Z80 chain, and the on-screen keypad is its own stamp group (1.10.0)

The ColecoVision enters as an experimental machine for developers (`docs/COLECOVISION.md`): its profile, the cartridge reader, the BIOS check (the
player's own 8 KiB image, never shipped), its machine (the BIOS, the console's RAM, the controllers' ports and the VDP's interrupt on /NMI), the
conversion on the banked Z80 chain with the BIOS as the second translated source, and the player on the host kit with the keypad's twelve keys as
action rows. Nothing is changed in the chain, the TMS9918A, the SN76489A, the state files or the keypad's own file: they are reused as they are.

The on-screen keypad of a gamepad player (`native/hostkit/adapters/rrhk_keypad.inc`) was declared out of every stamp while no machine used it.
It becomes the group `shares:hostkit_keypad` (host role), which only a machine whose adapter includes it names: the ColecoVision. The build of the
ColecoVision stages the file beside its adapter, as the MSX and the ZX Spectrum stage the computers' adapter file, so the kit's own stager
(`retrorecomp/hostkit.py`) is not touched.

**Stamps** (`compilation_inputs.role_stamps`, 25 profiles, before and after): no stamp of any other machine moves. The ColecoVision's are new.

## ColecoVision (developer only): the console's wait states and the controllers' bytes follow MAME 0.289 (1.10.0)

A private MAME 0.289 run (never part of the repository) showed three differences in the machine of the ColecoVision's first step, now corrected:
the console inserts **one wait state on every M1 cycle** (`COLECO_MACHINE.m1_wait` 1, and the reference runner counts them), **each write to the
SN76489A holds the CPU 28 more cycles** (`CV_PSG_WAIT`, added to the CPU's cycle count by the glue and by the reference runner), and the controllers'
bytes differ in two places (the keys `*` and `#` were swapped, and the unused bit 7 reads 0). With them the real BIOS's writes to the console's RAM
land at the same cycles as MAME's. No game file of any other machine changes.

**Stamps** (`compilation_inputs.role_stamps`): the ColecoVision's only.

## SG-1000 and ColecoVision (developer only): in-process snapshots, the digest, and multiplayer in rollback (1.10.0)

Both players now give the host kit an in-process snapshot (`snap_bound`, `snap_save`, `snap_load`) and a digest (FNV-1a 64 over a snapshot): a head
(a magic and the two seats' pad words) then the quick state's body without the picture, which the next frame draws again. The profiles say
`netplay_session = True` (two seats, rollback). The SG-1000's Pause becomes bit 6 of each seat's word (an ordinary action row): the machine raises
its /NMI once on the press edge, from a per-seat latch kept in its state, so a match carries it and the host no longer presses it for the seat; its
quick-state layout moves to `sg1000-state-2` (one byte more: the latch). The ColecoVision's report carries its BIOS at the top level
(`bios: {sha256, ...}`), where the lobby reads firmware.

**Proofs run** (the multiplayer specialist's checklist, in order): (1) `--snap-probe AT:N` in each delivered game, headless: a snapshot is the same
bytes twice, fits its bound, a buffer one byte short is refused and changes nothing, and after a load the same N frames give every digest and every
picture again. Run on an authored program (in the player self-tests, proof (d): 85 checks for the ColecoVision, 84 for the SG-1000 (97 with the pad-port proof (e) against MAME's bytes), NTSC and PAL, at two
frames) and on **eight real games** from the owner's library (Donkey Kong, Bump 'N' Jump, Ken Uston's Blackjack-Poker and Pitfall II; Flicky, Congo Bongo,
Sega-Galaga and Champion Baseball), two probes each, the keypad and Pause exercised by the routes: 16 of 16 pass. (Solo) the SG-1000's reference runner
on its authored program gives the same fields and the same per-frame rows before and after the Pause bit, NTSC and PAL. (2) **Windows and Linux (WSL
Debian 13) give the same digests on the same frames**: the probe prints every digest of a run folded in one number, and the six probes of the authored
programs and the four of two real games (Donkey Kong, Flicky; the Linux games converted in WSL from the same sources) give the same six and four
numbers on both. (3) `tools/netplay_game_smoke.py --seats 2 --rollback 5 --latency 30 --jitter 10 --loss 0.02 --save-at 600 --load-at 1500
--restart-at 2200` on the authored game of each machine and on the eight real ones: PASS (digests equal every 60 frames, restart before the same frame,
save and load for everyone). (4) `hostkit_session_selftest` 29, `netplay_lockstep_selftest` 26 and `netplay_rollback_selftest` 15 scenarios pass
unchanged, and the `tests/test_netplay_*` suite with the one word its machines list needed (`sg1000`, `coleco` in the session-capable set). **Still to
run**: the full suite on the merge, then the multiplayer specialist's two-PC acceptance and the owner's play.

**Stamps** (`compilation_inputs.role_stamps`): the SG-1000's and the ColecoVision's only (the host adapters and the state files are theirs).

## ColecoVision (developer only): the route's walk ends with a keypad tour (1.10.0)

A walk of directions and the two fire buttons never answered a game that asks for a number on the keypad and then for `*`: Ken Uston's Blackjack-Poker
stayed on « ENTER YOUR POT » (7 distinct pictures on its `play` route). `retrorecomp/coleco_routes.py` now adds, after the quiet part of the walk,
a **keypad tour** (`KEYPAD_TOUR`: each digit then `*`, the digits 1 2 5 3 4 6 7 8 9 0, then `#` and `*`; a 6-frame tap every 60 frames, never in the last 200
frames), with the twelve keys as the lines they pull (`KEY_LINES`, the machine's `CV_KEY_*`). Measured on the delivered games, same 3,600-frame route: Ken
Uston 7 → 56 distinct pictures (the game deals, hits and shows « YOU LOSE »); Donkey Kong unchanged (1,172 and 1,172); Bump 'N' Jump and Pitfall II keep
hundreds to a thousand (a few fewer, the tour taking time from the walk). Three conversions rerun end to end from an empty scratch library (Ken Uston, Donkey Kong and Alcazar, which went from 50 to 85 distinct pictures on the
start chosen, `fire1x2`, and 112 on the key 1 starts): native equals the reference on every route, 0 interpreted steps, the start of `play` chosen again by the same rule (Ken Uston `key1x1`, 30
distinct pictures, after the tour; Donkey Kong `key1x3`; the tour is not why Alcazar's number is still low: it is a maze game, its picture changes 2,600 times). **Stamps**: `retrorecomp.coleco_routes` is one of the ColecoVision's own converter inputs (`stamp_inputs.INPUTS`, `('coleco',)`), so the ColecoVision's stamps move and
no other machine's (a developer-only machine: there is no released export to upgrade); a ColecoVision reconverted by this version may learn from a different route.

## Amstrad CPC (experimental, developer only): a new machine on the Z80 chain, and the copies of written disks are a shared group (1.10.0)

The Amstrad CPC 6128 enters as an experimental machine for developers (`docs/AMSTRAD_CPC.md`): its profile (machine id `cpc`), the DSK and
EXTENDED DSK reader, the firmware check (the player's own system and AMSDOS ROMs, or the pinned caprice32 copies fetched on the player's
word, never shipped), its own MIT machine (the Gate Array and the CRTC's picture, the PPI's keyboard and joysticks, the uPD765, the AY-3-8910
module the MSX and the ZX Spectrum use), the conversion on the banked Z80 chain with its own instruction costs in microseconds and 16-bit
ports, the start command typed at boot, the quick states, and multiplayer on the rollback tier (two seats; a disk the game writes travels
in the session as the host's save). Mono is the default sound, as the built-in speaker; the headphone jack's stereo is an F2 option.

The copies of the disks a game writes, kept beside the game with a `.bak` of the last one, are one file every machine with written disks
can include (`native/disk_copies.inc`, its checks `native/disk_copies_checks.c` and `tools/disk_copies_selftest.py`): the group
`shares:disk_copies` (game role), which only a machine that includes it names. The CPC is the first; the MSX2+ may follow.

The conversion report's final checks add the native counters the release check reads (`halt_steps`, `guarded_steps`, `fallback_cycles`,
`fallback_at`, and `interpreter_cycles` per route), so `tools/release_check.py` reads a CPC report as it reads the others.

**Stamps** (`compilation_inputs.role_stamps`): no stamp of any other machine moves. The CPC's are new. A developer-only machine: there is no
released export to upgrade.

## Amstrad CPC (developer only): the pad's main button is the stick's default fire (1.10.0)

A CPC stick's one button is on pin 6, which the machine reads at bit 4 of its row and calls « fire 2 »; the second button of a
two-button stick is pin 7, bit 5, « fire 1 ». The pad's main button (A, the keyboard's D) pressed bit 5: a game that reads only the
default line saw no fire from it (Gryzor: a press of bit 4 alone moves it on, bit 5 alone does nothing; Bomb Jack and Head over Heels
read either). The main button now drives bit 4 and the second (B, S) bit 5 (`rrhk_cpc.inc`, `c_joystick`); its labels read « Fire »
and « Second fire ». Found by the comparison with MAME's `cpc6128`. The routes the conversion plays fire on bit 4 too
(`cpc_routes.FIRE`): every CPC play route's script changes in its fire bits (the same seed, events and frames), so a CPC conversion's
play route, its hashes and its learned code differ from before; the panel's evidence was taken again (all eight: 0 interpreted,
every `release_check` gate, the snapshot probe, the long routes, Bomb Jack on Windows equal to WSL, the session smoke tests).

**Stamps** (`compilation_inputs.role_stamps`): the CPC's host stamp (`rrhk_cpc.inc`) and game stamp (`cpc_routes.py`) only. A
developer-only machine: no released export.

## Amstrad CPC (developer only): the batch and the converter window convert it on a development tree, with its simulation identity (1.10.0)

`AmstradCpcProfile.available()` is `cpc_conversion.developer_available()`: True when the converter runs from its sources, False in
the packaged converter, so a development tree converts the CPC through `RetroRecomp.py batch --system cpc` and the window while no
player has it. `build_cleanup` reads the CPC's build folder as it is laid out, `cpc/<sha12>` (as the SG-1000's; it named
`<sha12>-<firmware8>`, which the CPC never wrote), so `report_project` finds it and the batch writes the report's
`simulation_identity` (it was null: « the report names no build project »), which the multiplayer lobby needs. Proof: Bomb Jack
converted by the batch into a scratch library: an identity of 39 generated sources, `lobby_check.game_from_report` gives a game
(2 seats, the firmware record), every `release_check` gate passes.

**Stamps** (`compilation_inputs.role_stamps`, 27 profiles, before and after): the CPC's game stamp only (`cpc_conversion.py`,
`systems/amstrad_cpc.py`); `build_cleanup.py` is in no stamp. No released export.

## Amstrad CPC (developer only): the Gate Array draws from tables, memory is read through a pointer per window (1.10.0)

Two changes of the optimisation plan ([AMSTRAD_CPC.md](AMSTRAD_CPC.md#8-optimisation-plan-step-4-22-november-2026-nothing-timed-yet)),
each its own commit and each proved to give the same output on the eight panel games (every route's hashes, every frame row of
the native, reference and delivered runs, the snapshot digests, every release_check gate): the pens of a screen byte and the
hardware colours come from tables built once from the same functions (`cpc_gate_array.c`), and a read goes through the window's
pointer that the map sets (`cpc_machine.c`, `cpc_machine.h`: a field outside the quick state). Not timed yet.

**Stamps** (`compilation_inputs.role_stamps`): the CPC's game stamp only. A developer-only machine: no released export.

## Amstrad CPC (developer only): the snapshot probe prints its digests folded in one value (1.10.0)

`game.exe --headless --snap-probe AT:N` ends its line with `digests` (every frame's snapshot digest, folded), as the SG-1000's does, so
two PCs compare one value. **Stamps**: the CPC's game stamp only (`cpc_player.c`); no released export.

## Amstrad CPC (developer only): a long route presses the start keys again past frame 3,600 (1.10.0)

`retrorecomp/cpc_routes.play_events` adds, past `LATER_FROM` (3,600 frames), a start key every `LATER_EVERY` (600) frames, so a long
route (the qualification's 18,000 frames) takes a game that ended back into play. A route of 3,600 frames or fewer, the conversion's,
is the same byte for byte (checked on 42 disks' seeds at 720, 1,800 and 3,600 frames): no conversion's script, report or game changes.

**Stamps** (`compilation_inputs.role_stamps`): the CPC's game stamp only (`cpc_routes.py`). A developer-only machine: no released
export to upgrade.

## Amstrad CPC (developer only): a written disk checked in fresh processes (1.10.0)

The CPC's headless report gives drive A's digest at the end (`disk_fnv`, compared between the native run, the reference and the
delivered file) and, in the game, at the start (`disk_start_fnv`, its copy read). `game.exe --headless --disk-copies DIR` keeps drive
A's copy in DIR, read at the start as in the window and written at the end when the game wrote. Each conversion checks it on the
play route (`cpc_conversion.check_disk_copies`, the report's `disk_writes`), as the MSX2+ does for its disks. `tools/cpc_reference.py`
and `tools/cpc_native.py` add an authored program that writes a sector and reads it back.

**Stamps** (`compilation_inputs.role_stamps`): the CPC's game stamp only (`cpc_player.c`, `cpc_headless.inc`, `cpc_build.py`,
`cpc_conversion.py`). A developer-only machine: no released export to upgrade.

## Amstrad CPC (developer only): the independent Z80 vectors through the CPC's generator (1.10.0)

`tools/banked_vector_selftest.py` takes `--machine cpc`. A profile may give `z80_vector_tstates`, a rule that turns one vector's
bus trace into T-states; the CPC's (`AmstradCpcProfile.z80_vector_tstates`, the Gate Array's rule of `cpc_timing.cpc_nops`) is
then what each vector is expected, in place of the vector's own count plus M1 wait states. A machine with 16-bit ports gets a copy
of the test bus written beside its build, with the two whole-address calls its bodies make (`native/banked_vectors.c` itself, a
game input of every machine, is not changed). A machine whose map reaches fewer banks of its first source than the corpus needs
(the CPC and the ZX Spectrum: two of 16 KiB) runs it in parts that fit, each generated, built and run alone; the other machines run
in one part, in the folder they always used (the MSX run again: 51,328 pass, as before).

**Stamps** (`compilation_inputs.role_stamps`, 27 profiles, before and after): the CPC's game stamp only (its profile file). The
tool is outside every stamp.

## Every machine: the sound's converter computes its outputs side by side, bit for bit the same (1.9.0)

The shared band-limited converter (`native/audio_output.inc`, `native/stereo_fir.h`: 256 taps, 128 phases), used when a
machine's sound rate is not the device's (the Master System and Game Gear PSG at about 223.7 kHz, the MSX family at 44.1 kHz
on a 48 kHz device), summed each output's 256 taps as one chain of dependent double additions. Arthur chose bit-identical
sound only (20 November 2026): each output keeps exactly its sequence (tap 0 the newest sample, the float product of the
sample and the coefficient, added to a double sum in tap order), and only independent outputs now run side by side. The
input goes through in chunks into a linear window (the 255 samples before the chunk, then the chunk); the outputs of a
chunk are computed together, four at a time in portable C or SSE2, eight at a time with AVX2 (chosen at start when the CPU
and the system have it, `SDL_HasAVX2`); the steps, phases, outputs and the pushes to the ring are those of before.

The two end taps are not skipped: the window's end weight is -1.39e-17 in double, so every phase's first and last
coefficients are tiny but not zero (about 3e-20); leaving them out could change a rounding.

**Proof** (`native/audio_checks.c`, `tools/audio_selftest.py`): 1.8.0's loop kept as the reference, replaying the steps the
converter wrote in its own input record; the portable C, SSE2 and AVX2 bodies compared bit for bit over the SMS / Game Gear
NTSC and PAL rates and the MSX 44.1 kHz, to 48 and 44.1 kHz, at odd call sizes, at locked rates, with tones, full-scale
squares that clamp, full-range noise and impulses: 859 269 outputs, identical. A game's own sound can be checked the same
way: an export run with `RETRORECOMP_AUDIO_INPUT_DUMP=<file>` records what it gives the converter (each call's count and
step, then its samples), and `audio_checks --replay <file>` converts it with 1.8.0's loop and with every body of the CPU.
The speed is the performance specialist's timed slot.

**Stamps**: the game stamp (`stereo_fir.h`) and the host stamp (`audio_output.inc`) of all 21 profiles; quick states unchanged.

## Windows: games are compressed with UPX's NRV method again, for a quicker start (1.9.0)

From 1.6.7 to 1.8.x, Windows games were compressed with UPX's LZMA method (`--lzma`); Linux games kept UPX's default NRV
method. 1.9.0 uses NRV on both systems (`packing.WINDOWS_METHOD`, Arthur, 20 November 2026). The game itself does not
change: UPX restores the same program in memory, so its speed once started and everything it shows and plays are the same.

Measured on the reference PC (Ryzen 9 3900X, quiet, 7 starts each from a fresh copy, start-up to the first frame, normal second
launch), size and start-up:

| Game | Not compressed | NRV (1.9.0) | LZMA (1.6.7 to 1.8.x) |
| --- | --- | --- | --- |
| Sonic the Hedgehog (Master System) | 6.19 MB, 22 ms | 1.87 MB, 59 ms | 1.45 MB, 119 ms |
| Mega Man X2 (Super Nintendo) | 19.7 MB, 32 ms | 4.40 MB, 95 ms | 3.57 MB, 196 ms |
| Pinball Illusions (Amiga 1200) | 40.0 MB, 117 ms | 11.6 MB, 212 ms | 9.61 MB, 474 ms |
| Super Mario 64 (Nintendo 64) | 16.2 MB, 448 ms | 10.99 MB, 524 ms | 10.51 MB, 604 ms |

A game is 4 % to 23 % larger than with LZMA and starts 60 to 260 ms sooner on this PC (more on a slower one). Packing takes a
little longer during a conversion. The method is not an antivirus measure: nothing shows that it changes a detection; the
option « Compress games » still delivers an uncompressed game. The PlayStation is not concerned (its games are never
compressed). The report's `packing.method` says `nrv`.

**Stamps:** `retrorecomp/packing.py` is a build input, so the build stamp of every profile moves on Windows; game and host stamps
do not move, and quick states are unchanged.

## Commodore Amiga 500 and 1200: the F1 help says how two players play (1.9.0)

Arthur did not find Alien Breed 2 (AGA)'s two-player mode (19 November 2026). An Amiga game chooses one or two players in its own menu
(Alien Breed 2: "Number Of Players" on its title screen, 1 by default), and its player 2 holds the joystick of port 1, where the mouse
usually is, which player 2's pad drives (alone, the « Mouse port » row on player 2's pad page, Auto by default; in a session, port 1 is
the joystick on every seat). The F1 help's second line under the keys now says so, in the five game languages (« 2 joueurs : menu du
jeu | manette 2 : port souris »), in place of the computers' Ctrl+Alt+K line: the panel holds two lines there (a third ran past its
edge in an offscreen capture), and Ctrl+Alt+K stays on the second page (Tab) as "full guest keyboard". `rrhk_amiga.inc` only
(`a_help_controls`; its five-language texts share one `a_language`); the Atari ST keeps the computers' two lines. Checked by an
offscreen capture of the help page of a converted game in the five languages: the line ends inside the panel.

**Stamps** (against `spec/multiplayer` `e83119c8`): the Amiga 500 and Amiga 1200 host stamps; no game stamp, quick states unchanged.

## Commodore Amiga 500 and 1200: a headless run hashes each frame once, and only for a trace or the rollback check (1.9.0)

A sampling profile of a headless Lotus 2 run (`--headless --frames 600`) put about 72 % of the main thread in `rr_amiga_frame_info`,
which hashes the picture and the chip, slow and fast RAM byte by byte (FNV-1a). The profile ran on a PC that was not quiet, so it shows
where the time goes, not a speed. `run_headless` (`amiga_player.c`) called that function:

- before every frame, only for the frame's number;
- after the frame, for the non-black and audible counts;
- a third time for each trace line, which every conversion replay writes.

Now:

- the number comes from `rr_amiga_frame_count`;
- the evidence after a frame comes from the new `rr_amiga_frame_seen`, which skips the hashes, unless a trace or the rollback check
  needs them; then they are taken once;
- the trace line takes the evidence already computed.

The values and the trace's bytes do not change. A player's window never called the function, so a game in play does not change. The
headless engine figure and every Amiga conversion's traced replays get cheaper.

Checked by A/B conversions against main `e4f40699` (`tools/ab_conversion.py`, then every file of the conversions' replay folders
compared byte for byte). On Lotus 2 (Amiga 500) and Pinball Illusions (Amiga 1200), each conversion's seven traced replays (22,200
frames per game: reference, native, packed copy, restart) have identical traces, results, resload logs and frames. Only the executables
differ, and the quick states, whose key moved. On both games, a 1200-frame headless run without a trace (the path that now skips the
hashes) gives the same report and the same last frame.

**Measured** (the performance specialist, a quiet PC, runs interleaved, one core, median ms per frame; main `e4f40699` then this
branch `bb5a40f2`; headless engine 1,200 frames × 5, play loop × 3): Lotus 2, the engine alone 6.9350 to 1.4862, −78.6 %, and the
play loop 1.1726 to 1.1716, −0.1 %; Pinball Illusions, engine 14.0215 to 2.5255, −82.0 %, and loop 2.1705 to 2.2460, +3.5 %, inside
the 14.6 % spread of the branch's runs (one slow run). The headless path loses the per-frame hashing; the player's path is unchanged,
as expected, since it never hashed. The Amiga's headless engine figure becomes comparable to the other machines'. These are costs of
the host's code on one PC, not physical latency. Conversions get faster too (Pinball Illusions about 35 to 18 minutes on a busy PC: a
hint, not a measure).

**Stamps** (against main `e4f40699`): the Amiga 500 and Amiga 1200 game stamps (`amiga_player.c`, `amiga_session.cpp`,
`amiga_session.h`), and with them the reports' `simulation_identity`, as for any change to the game's sources. The Amiga quick-state key
moves (it hashes `amiga_session.cpp` and `amiga_session.h`): an older quick state is refused cleanly. The host stamps do not move. The
engine identity (`amiga_knowledge.NATIVE_INPUTS`: `amiga_bus.cpp`, `amiga_bus.h`, `moira_map.cpp`) does not move, so no qualified path
goes back to pending.

## Sony PlayStation: the host changes PGXP, the CPU's resolution and the renderer in a match (1.9.0)

Session ABI 9 for the PlayStation (Arthur wants the host to change the run-changing options in a match). The host's F3 rows that
the match sends every seat (`pgxp`, `pgxp_texture`, the CPU renderer's resolution, the renderer when PGXP is On) are no longer refused
on the host: its choice is kept (saved as alone) and reported by `session_options`, never applied in this match (a renderer switch
in play opens the core again; the host's frames stop at once anyway). The kit sees the report differ once the menu is closed, sends
`RELAUNCH`, and the match starts again for everyone with the new values. A renderer the host asks for that this PC cannot draw with
(the card refused at start: no usable Vulkan device) is reported as the CPU, so it asks nothing. A guest's rows stay refused (« Set
by the host in multiplayer »); its F3 still shows its own values, not the host's (the kit's graphics page has no hook for that yet).
Multisampling stays refused on every seat in a match (picture only, it is not sent). Alone, nothing changes.

**Stamps** (against `spec/multiplayer` `8041b8e2`): the PlayStation's host stamp (`native/hostkit/adapters/rrhk_psx.c`); no game
stamp; quick states unchanged.

## NES, Game Boy, PC Engine, Game Boy Advance, Nintendo 64, PlayStation: the sound ring is always regulated (1.9.0)

Arthur's yes of 19 November 2026 (HOST_KIT [D33](HOST_KIT.md#d33)): the six machines on the kit's sound ring no longer play the
machine's PCM byte for byte when the game is not locked to the display. The ring resamples every block by D30's base and a correction
of at most 0.5 % from its fill, so it no longer drifts with the two clocks to a trim or a gap; it has 80 ms more room before a trim and
a trim no longer raises its reserve. For a player: no more crackle from the drift or from a burst after a hitch; the pitch moves by at
most 0.5 % (usually about 0.01 %); no latency added on average; the highest frequencies slightly softer (linear interpolation).
Physical latency unmeasured. In a multiplayer game the ring was already regulated by the change above; this one extends it to a game
alone. The queue model's machines are unchanged.

Measured (counters of the ring's closing line, the real sound device with the game muted, never by ear): Tekken 3 alone, 3,600
frames (60 s), on this PC (busy: one run, counts not a timing): before 1 gap, 2 trims; after 0 gaps, 0 trims. On the second PC (a
Windows 10 laptop on Wi-Fi), two runs each without a window (SDL's dummy video): before 0 / 0 and 0 / 1 trim, after 0 / 0 and 0 / 0;
two runs each with a real window and renderer (Direct3D 11) on a hidden desktop: 0 / 0 everywhere, before and after. The attract
mode of a run of 60 s does not show the laptop's crackle (Arthur heard it in play); a run on a quiet PC is recorded here when made.

**Stamps** (against `spec/psx-audio` `b3fb20ba`): the host stamp of all 21 profiles (`rrhk_ring.c`, `rrhk_audio.c`,
`hostkit_internal.h`, `audio_cushion.h`, a comment); no game stamp; quick states unchanged (host files are outside every state key).
An export's own sound changes only on the six ring machines.

## Game Boy: a line with sprites is drawn in runs, and the adapter's sound is a ring (1.9.0)

Branch `perf/190-gb-ppu` (Arthur's go of 20 November 2026 for the Game Boy frame-cost work; the figures come from the performance specialist's
slot). Same pictures, same sound, same program: the change is how much work the host does per frame.

- **A line with sprites in runs of dots** (`native/gb_ppu_object_span.h`, `retrorecomp/gameboy_hardware.py: adapt_ppu_object_spans`, DMG hardware
  only). The pinned PPU draws a sprite-free run of dots in one go and falls back to one dot at a time on every line that has a sprite. A run on a
  line with sprites is now drawn in one go too: the sprites of the line are read once, each pixel takes the one the dot path would give (DMG priority:
  further left, then lower OAM index; behind-the-background kept; the same palettes). A run stops before the dot where a sprite fetch starts, so the
  stalls and the mask of fetched sprites stay with the dot path. The colour hardware keeps the dot path.
- **The adapter's sound is a ring** (`native/hostkit/adapters/rrhk_gb.inc`): a preallocated ring of 16,384 frames in place of a vector with a
  push per sample and an erase per frame; same limit, same values in the same order. The picture copy is left as it was.

**Proof** (fidelity; no timing is claimed from it). `tools/ab_conversion.py`, main `e4f40699` against this branch, on Super Mario Land, Tetris,
Pokémon Red, Kirby's Dream Land, Link's Awakening and Metroid II: every evidence file (per-frame picture, sound, RAM and program counter, traces,
hashes, audio, state) identical; a 6,000-frame `--frame-trace` of Super Mario Land with a varied pad script, identical. `tools/gameboy_ppu_span_selftest.py`
(an authored program and a host writing the video memory, the sprite table and the video registers at random in the middle of lines; sprites at
every x, 8x8 and 8x16, flipped, behind the background, the window at every WX, scrolled, objects on and off): the new and the pinned drawing give
the same hash of every picture on five seeds (600 frames each), and a planted priority error is caught. The sound ring was checked against the vector
it replaces on 200,000 random push and take rounds (same values, same order, the limit reached). `tests/test_gameboy_perf.py` checks the text of the
patch without a ROM or a compiler. Counts, not times: the per-dot path is called 42 % less often and `ppu.c` runs 35 % fewer blocks on the sampled game.

**Measured** (the performance specialist, a quiet PC, runs interleaved, one core, median ms per frame, spread in brackets; main `e4f40699` then this
branch `f2bdd4eb`): Super Mario Land, the engine alone 0.6067 (1.3 %) to 0.5829 (1.9 %), −3.9 %, and the whole play loop 0.2731 (4.4 %) to 0.2532
(1.9 %), −7.3 %; Tetris, engine 0.6058 to 0.5983, −1.2 %, inside its 6-11 % spread, loop flat (0.6054 to 0.6057, few sprite lines). A gain
where sprites are drawn, none where there are few; no regression. These are costs of the host's code on one PC, not physical latency. Not touched:
the scheduling of the ticks (about half of the work) and the framebuffer copy.

**Stamps** (computed on the tree against main `e4f40699`, all 21 profiles compared): **the Game Boy game stamp** (`e6827073` to `277fb0e6`: the new
runtime header, the patch of `gameboy_hardware.py`, the copy list of `gameboy_runtime.py`) and **the Game Boy host stamp** (`c05b8312` to `24065247`:
`rrhk_gb.inc`); the build stamp and every other machine unchanged. Existing Game Boy exports are converted again to get the faster drawing. Quick
states unchanged (their layout and the bytes of a state are the same, no key moves), and so is a match: the digest of a frame is the same as before.

## Game Boy Color: an experimental profile, and the Game Boy modules take a variant (1.10.0)

Arthur's go of 21 November 2026 (study first, then the path of [NEW_MACHINE.md](NEW_MACHINE.md); branch `spec/gbc-profile`). The Game Boy Color is the second machine of the Game Boy
engine ([GAME_BOY_COLOR.md](GAME_BOY_COLOR.md)): `gbc`, experimental, in development, not offered in a release yet. **What changes for the Game Boy.**

- `retrorecomp/gameboy.py` gets `GameBoyVariant` (`DMG`, `COLOR`): the library, the feedback records, the box art and the notice text are keyed by the variant's id, the
  cartridge reader takes its file names and its Color-flag rule from it, the report says its id, name and model. `adapt_generated_project` takes the variant (the
  model the runtime starts in, the id that stages the host kit and the feedback), `gameboy_host` stages the kit for it, and the adapter (`rrhk_gb.inc`) names the machine
  and keeps its own settings section when built with `RR_GB_COLOR` (the Color only). The Game Boy is the default everywhere: its program is the same.
- The Game Boy profile's header test is a function of its own (`header_matches`) and it refuses a Color-only cartridge (flag `C0`); a `.gb` or a ZIP holding one goes
  to the Color through `refine_match`. Color-enhanced cartridges (flag `80`: Pokémon Yellow in the player's `gb` folder) stay with the Game Boy (Arthur, 21 November 2026).
- The stamp group `gameboy` replaces the Game Boy only list: both machines hash the same engine files; the Color's own is its profile module.

**Proof for the Game Boy** (nothing may change for it): `tools/ab_conversion.py`, main `e51658c5` against this branch, quick level, Tetris and Super Mario Land: 133 and 136 compared files (frames,
traces, hashes, audio, state, generated sources, the executable's reports); the only differences are the adapter's source text (the `RR_GB_COLOR` lines) and what is derived
from it: the export receipt's host hash and the simulation identity (its engine file count 63 to 64, which moves the identity a multiplayer room compares).

**Stamps** (computed on the tree against `e51658c5`, all machines compared): **the Game Boy game stamp** (`a150c491` to `dafbb4a6`) and **the Game Boy host stamp** (`0fdc380c` to `9219189b`);
the build stamp and every other machine unchanged; `gbc` is new. Existing Game Boy exports are converted again. Quick states unchanged for the Game Boy.

**The first Color evidence** (not a qualification): seven cartridges of the panel convert (quick level, two passes, 600 frames, scratch library) with the CPU comparison passing on the
boot route and the fallback counted per route (Tetris DX 17,440 interpreter cycles, Pokémon Gold 0, Wario Land 3 0 with 1,526 instructions run one by one, Shantae 473,680, Super Mario
Bros. Deluxe 36, Pokémon Pinball 0, Lufia 393,930 on the boot route; the play routes are in each report). `tools/gameboy_color_selftest.py`: 417 authored checks of the colour hardware against the register
pages of Pan Docs (banks, palettes, both HDMA modes, the speed switch): documentation, not a console.

## Game Boy and Game Boy Color: exports of 1.9.1 (1.10.0)

Measured on 27 November 2026 on the tree of main `dce6c18d` against the stamps recorded for 1.9.1
(`assets/release-stamps.json`, `compilation_inputs.role_stamps`), for these two profiles only; the release measures every
profile again on the tree it publishes.

| Profile | Game stamp | Host stamp | Build stamp |
| --- | --- | --- | --- |
| Game Boy (`gb`) | moves (`a150c491` to `28a0098f`) | moves (`0fdc380c` to `9219189b`) | unchanged (`a8208da9`) |
| Game Boy Color (`gbc`) | new (`0a11d439`) | new (`2f9bb2ba`) | new (`63d7fa20`) |

Every Game Boy export of 1.9.1 is converted again once. The Game Boy quick-state format and cartridge saves are not changed
by the Color's work (the two Color sections around this one). 1.9.1 has no Color export: a Color-only cartridge was refused, so there is
nothing of the Color's to keep from it.

## Game Boy Color: Color-only fixes of the runtime, the public tests, the link cable (1.10.0)

Steps 2 and 3 of [NEW_MACHINE.md](NEW_MACHINE.md) for the Game Boy Color (21 and 22 November 2026; branches `spec/gbc-qualify`, after `spec/gbc-profile`). **What changes for the Game Boy Color only:**
`retrorecomp/gameboy_color_hardware.py` holds eight fixes of the pinned runtime that the Color's build receives and the Game Boy's never does (a test pins that): the CPU's lock-out of OAM during a transfer, the timer's
disable edge, the sound unit's power-off, the wave channel's writes and timer, the registers a cartridge without the Color flag finds, and the 5-bit colour expansion. Each is named by the public test that showed it
([GAME_BOY_COLOR.md](GAME_BOY_COLOR.md)): in the Color build 115 of the 116 applicable Mooneye and blargg tests pass (108 before), each with the lock-step comparison equal. An eighth fix, in the same module and for the Color's build only, moves the point where a tick hands its cycles to the sound unit: before the picture unit is synchronised, not after.
In double speed the HDMA's stall tick nests inside that synchronisation and reached the sound unit before the cycles of the tick that caused it, so the generated code (which splits an
instruction's cycles around its memory access) and the interpreter (which does not) ended one system cycle apart for good: Shantae, frame 17 of its boot route, then a different sound sample at every
sample boundary and a stop of the lock-step comparison at frame 1,117. **The comparison itself is unchanged** (it compares the last audio sample, as for every machine); with the fix Shantae's 3,600 frames
compare equal over 54.7 million steps at the extended level (0 mismatches, one conversion, scratch library), and the 116 public tests give the same 115 passes.
The multiplayer: the profile sets the Game Boy's session and link flags (`netplay_session`, `netplay_link_seats = 2`), GBC with GBC only; the adapter and the link runtime are the Game Boy's and **did not change**.

**Proof for the Game Boy** (nothing may change for it): `tools/ab_conversion.py`, main `3ab496a6` against this branch, quick level, Tetris and Super Mario Land: **identical** (133 and 136 compared files, nothing differs, not even the adapter's text).

**Stamps** (computed on the tree of this branch against main `88ef5307`, the profiles gb, gbc, sms, gg, nes and md compared): **the Game Boy game stamp** (`3dd6195e` to `28a0098f`: the Color's variant argument in the shared conversion modules, the Color-only fixes being outside the Game Boy's lists) and **the Color's game stamp** (`47605ea1` to `0a11d439`: its fixes and the link checks); the host and build stamps of both and every other machine unchanged. Existing Game Boy exports are converted again (their generated sources are byte for byte the same: the A/B above). Quick states unchanged for the Game Boy.

**The link cable on the Color** (authored, no ROM bytes): `tools/gameboy_link_selftest.py --model cgb` runs `native/gbc_link_checks.c`: two Color consoles on one cable in the sixteen pairings of the master (console 0 or 1), normal or
double speed on each console, and the normal or the fast serial clock; the exchange of eight bytes each way, both serial interrupts, nothing left pending, and the replay of the pair from 660 snapshots (42 taken with a transfer in flight)
with equal digests; the slave takes its byte at the end of the master's transfer whatever its own speed. A real room (`tools/netplay_game_smoke.py --machine gbc --sharing link --rollback 5 --latency 30 --jitter 10 --loss 0.02`) on Tetris DX:
3,000 frames, 50 equal digests on both seats, rollback tier, a restart for everyone, a state saved and loaded: PASS. Windows and WSL (Debian 13) print the same 35 digest lines of the pair over 2,100 frames of a scripted route. **Not proved:** the two-player screen
of a real game (Tetris DX's menu was not reached by the script), two PCs, a Game Boy with a Color on one cable (not offered).

## Every machine: the sound no longer crackles in multiplayer (1.9.0)

Arthur, 19 November 2026, Tekken 3 together over his local network: the game stays fluid, the music crackles a lot (a little alone on
his PC, more on the ThinkPad). Cause, in the host kit's loop (`rrhk_main.c`, `end_frame`), for every machine: an iteration whose
frame had not come yet (the session waits for it up to three quarters of a frame, then shows the last picture and asks again) went
through `rrhk_audio_idle`, which **threw away the sound waiting** (the ring model: `rrhk_ring_clear`; the queue model: pause and
`SDL_ClearQueuedAudio`) and started it again after a reserve of silence. Now:

- an iteration that waits for its frame keeps the sound (only a session's pause clears it, as before);
- a multiplayer game's ring (the ring model: NES, Game Boy, PC Engine, Game Boy Advance, Nintendo 64, PlayStation) is always
  regulated (since the next change, a game alone too), with the resampling of D30 at the session's base (1.0 included), so its fill comes back to its target instead of drifting
  to a trim or a gap; its resampler is no longer restarted by a change of pace; its trim bound is 80 ms higher (a burst of frames
  after a wait no longer throws sound away) and a trim no longer raises its reserve;
- the ring's closing line counts what a player hears as a crackle: `cleared=` samples and `(gaps N, trims N, clears N)`, and the
  device period.

A game alone was unchanged by this one (see the change above for its ring).

Measured with counters, never by ear (`tools/netplay_game_smoke.py --real-audio PlayStation`: the system's own sound output, each seat
muted in its game options, so the device pulls the sound at its own pace; SDL's dummy driver sleeps whole milliseconds and its counts
mean nothing). Tekken 3, two seats on one PC, 3,600 frames (60 s), real device (period 441):

| Link | Kit | Seat 1: gaps / trims / clears | Seat 2: gaps / trims / clears |
| --- | --- | --- | --- |
| 5 ms, jitter 15 ms, delay 2 | before | 1 / 4 / 7 | 4 / 8 / 17 |
| 5 ms, jitter 15 ms, delay 2 | after | 1 / 0 / 0 | 1 / 0 / 0 |
| 20 ms, jitter 40 ms, delay 3 | before | 0 / 1 / 39 | 1 / 2 / 42 |
| 20 ms, jitter 40 ms, delay 3 | after | 11 / 0 / 0 | 11 / 0 / 0 |

The same game alone, same 60 s: 1 gap, 2 trims. What is left on the rough link: a waiting iteration still advances the schedule by a
whole period, never made up, so the sound waiting runs one frame short per wait. Keeping the schedule there (the frame runs when it
comes and the next ones catch up) brought that link to 1 gap and 1 trim per seat, but it changes what the time sync sees (the faster
seat of `tools/netplay_lockstep_selftest.py`'s drift check then waits on 359 of 900 frames, its bound is 225): it is left to the
multiplayer work, not in this change. The digests of every run stay equal (PASS). One run
each on a busy PC: counts, not a timing; physical latency unmeasured. The queue model (the other machines) gets the first change only;
its own regulation in a session is not measured here.

**Stamps** (against `spec/multiplayer` `ba3ff615`): the host stamp of all 21 profiles (`rrhk_main.c`, `rrhk_audio.c`, `rrhk_ring.c`,
`hostkit_internal.h`); no game stamp; quick states unchanged.

## Game Gear: the Gear-to-Gear cable, two consoles in one process (1.9.0)

The EXT port (`$01`-`$05`: the seven pins, their direction and the PC6 NMI, the serial transmit and receive data, the serial control and
status) and the cable between two Game Gears are modelled (`native/gg_ext.h`), and a Game Gear game can run **two consoles in one process**
(`native/gg_link.inc`): the console that runs owns the runtime's globals, the other one is kept as a whole snapshot, and the two swap every 24
video lines inside the banked loop; the received byte and the PC6 edge raise the Z80 NMI. A frame is handed to the host kit once both consoles
finished it; the snapshot and the digest hold both consoles in seat order and the cable; the adapter gives seat *i*'s controller to console *i*, shows and
plays the seat's console, and refuses the quick states while linked. This PC starts linked from the environment (`RETRO_RECOMP_GG_LINK=<seat>`,
a developer's switch) or from a link session of the host kit (`link_consoles = 2`, the pair begins at the first instruction boundary after SETUP; the game's profile says `netplay_link_seats = 2`: the lobby offers the link for the Game Gear). Details, checks and limits:
[GAME_GEAR.md](GAME_GEAR.md#gear-to-gear-cable-190).

**A game that does not link pays nothing per instruction** (performance rule, 20 Nov 2026: the first version tested the link three times per guest instruction and the Game Gear
engine measured +7 % per frame): the loop of a Game Gear game is the Master System's loop, byte for byte (compared), with one call at its start; the loop that runs the pair is a
copy with the hooks of the cable, entered when the link begins (from the environment at the start, or, when a session asks one frame in, through the request word the loop already
tests after every instruction, `smsrecomp_state_pending`, as the frame edge does); the EXT ports sit in the rarely taken branch of the system ports. Checked: the solo Game Gear
trace of 1,500 frames (VRAM, CRAM, registers, RAM, picture and sound hashes of every frame), its final CPU and its port counters are identical before and after; the EXT self-test, the three linked
probes and Super Columns on two seats (delay tier, and rollback tier with latency, jitter and F8 / F9) pass as before. Nothing timed here.

**The loop helpers stay inlined** (performance pass, 20 Nov 2026: the timed measure of the commit above showed the Game Gear solo engine slower, +11.8 % against +7.6 % before, because the
second copy of the loop gave `banked_after_step` a second call site and the compiler stopped inlining its hint, a real call per guest instruction). The Game Gear's generated text now
forces the inlining of `banked_after_step` and `banked_accept_irq` (`always_inline`, in `retrorecomp/core.py`; `banked_runtime.inc`, shared with the MSX family and in every stamp, is untouched).
Checked: `llvm-nm` on the Game Gear solo object no longer lists `banked_after_step` (it did); the solo trace of 1,500 frames, the CPU and the port counters are identical to the build before; the link proofs pass as before.
Timing is the performance specialist's.

**Stamps** (against `spec/multiplayer` `e0aa1abc`): the **Game Gear** game stamp moves (new `gg_ext.h`, `gg_link.inc`, `gg_ext_checks.c`, declared for `gg`
only; `retrorecomp/core.py`, which every console lists, patches the generated Game Gear runtime and so moves every console's stamp as any edit of it
does) and the Master System and Game Gear **host** stamp (`rrhk_sms.c`). **The Master System's generated runtime is byte for byte the previous
build's** (`runtime_glue.c`, `runtime_video.c`, `runtime_audio.c`, `runtime_main.c` hashed before and after), so its behaviour does not change; the
Game Gear's changes only by tests of a flag that is false unless the link is asked for. Quick-state layouts are unchanged. No timing measured.

## Commodore Amiga 500 and 1200: the host writes its saves back at a match's clean end (1.9.0)

The host kit's rule of 19 November 2026 (Arthur: « Oui, réécris la carte de l'hôte à la fin »): nobody writes a save file during a
match, the host included, and the host writes its saves back once when the match ends cleanly (it ended, the host closed the room or
quit its game; never after a desync, a refused boot or a lost connection). Both Amigas now give the kit's `session_save_commit`
(`rrhk_amiga.inc`, `rr_amiga_session_save_commit` in `amiga_session.cpp`): the session's saves as they are in memory at that moment (the
last entry of every name) go to the host's own save folder, `datas/games/amiga-<identity>/saves/`, the one the game reads alone. Only a
file that changed is written: its previous bytes are first kept at the same name in the folder beside it, `saves.bak/` (a one-step
backup: the backup of an earlier match goes), then the new bytes replace it through a temporary file and a rename
(`amiga_savefile.h`, `commit_folder`); a file the game removed during the match is kept in `saves.bak/` and then removed. A backup that
cannot be written leaves its file as it was, and the host is told « Sauvegarde non mise à jour ». The backups sit beside the save folder,
not in it, so the game never reads or lists them. A guest never writes. Before this, an Amiga host kept what the game saved during the
match in memory only. Proof (no ROM): `tools/amiga_rollback_selftest.py` now also runs, on both models, a host seat (its folder holds
the final saves of the session's memory after the commit, `saves.bak/score` holds the previous file, an unchanged file has no backup,
no temporary is left, a second commit moves nothing) and a guest seat (its folder byte for byte as before); the harness of
`tests/test_amiga_resload.py` checks `commit_folder` alone (changed, unchanged, new and removed files, a refused backup, a name outside).

**Stamps** (against `spec/multiplayer` `8b8477d4`): the Amiga 500 and Amiga 1200 game stamps (`amiga_session.cpp`, `amiga_session.h`,
`amiga_savefile.h`) and host stamps (`rrhk_amiga.inc`); the Amiga quick-state key moves (it hashes `amiga_session.cpp` and
`amiga_session.h`): an older quick state is refused cleanly, the file's layout is unchanged.

## Commodore Amiga 500 and 1200: an Imploder block whose checksum differs (1.9.0)

Body Blows (AGA) stopped at frame 459 of a two-player match on the Amiga 1200 ("Imploder checksum differs"), on every seat and
alone too once the game reaches that data: one of the 72 Imploder blocks of its install (on its third disk image) carries a stored
checksum that is not the sum of its words, and the game unpacks it through `resload_Decrunch`. The block unpacks whole: its stream
ends exactly where its output begins, as all 72 do. `rr_decrunch.c` now refuses an Imploder block for its checksum only when its
stream does not land exactly too (WHDLoad's autodoc: every unpacker checks that the decompression succeeded; this install runs under
WHDLoad). The authored Imploder stream of `tests/test_amiga_resload.py` now leaves the top byte of an odd stream unused, as the packer
does, so it lands exactly; the harness checks that a block with only its checksum changed unpacks to the same bytes and that one whose
size is wrong is still refused. Proof: every Imploder block of the install unpacks; Body Blows (AGA) converted again passes
`tools/netplay_game_smoke.py --rollback 5 --frames 3000 --hold 4 --latency 30 --jitter 10` (the run that stopped at frame 459: 3,000 frames, 521 corrections on the second seat, the digests equal).

**Stamps** (against `spec/multiplayer` `5af44e9d`): the Amiga 500 and Amiga 1200 game stamps; nothing else.

## Commodore Amiga 500 and 1200: multiplayer on the rollback tier (1.9.0)

Both Amigas answer a session (`netplay_session`) at the NES's level: rollback and the host's F8 / F9 for everyone. The game gives an
in-process snapshot (`rr_amiga_snap_*` in `native/amiga_machine/amiga_session.cpp`: vAmiga's state through its own serialiser without
the per-component checksums, the sound path, the resload state, the inputs held, the keyboard's held keys, and the session's saves) and
a digest (named session fields, then vAmiga's serialised state, then the saves). The changes to the adapted vAmiga are in a new
module, `retrorecomp/amiga_vamiga_session.py`, outside the generator's pinned sources as `amiga_vamiga_display` is (nothing it adds runs
unless a snapshot is saved or loaded, so no path can notice it): `amiga_vamiga.py` is not edited, `GENERATOR_REVISION` stays 2 and the
paths of the base keep their engine. They are `CoreComponent::rrSave` / `rrLoad`, walking the components by reference (no allocation per
call), the sound path's state into a buffer the session holds, and the keyboard's held keys (`Keyboard::keyDown`), which no vAmiga snapshot keeps: a load left those of the timeline left, and a Start (the
guest's Return) pressed again after a rollback could be lost on one seat (the first smoke desynchronised at frame 1199 for that). A
quick state also sets them again now, from the keys it holds. In a session the host's saves travel (session ABI 8: `session_save`,
`session_save_put`): every seat reads its own save files once into the session's memory, the host plays on its own, and a guest plays
on the host's image instead (an image is never empty, so a host without saves leaves a guest without its own too); what the game saves
then stays in that memory, inside the snapshot, never written to disk during the match (the host writes it back at a clean end: see
the section on `session_save_commit`); port 1 holds the joystick;
the CPU speed (x1, x2, x4) is a run-changing option: this PC's value goes in the host's HELLO (`session_options`, `cpu=N`), the host's
reaches every seat (`session_option`), and the F2 row is refused during the match. The host's restart takes every seat back to the
state the session started with (a snapshot), never the process restart a game alone does. Joystick games; the keyboard and the mouse
are not carried. Alone, nothing changes: the session code is reached only with the converter's pipes. Proofs: `tools/amiga_rollback_selftest.py`
(an authored slave: copper, a bitplane, blits, audio DMA, five interrupt sources, the keyboard with its handshake, a resload save and two
loads) passes on both models (a snapshot after every frame changes nothing, a load at any frame replays the same frames and digests, a
load is complete at once, wrong sizes refused, the session's saves taken back, no allocation); without the held-keys fix it fails. A
headless `--rollback-check 7` of the converted Lotus 2 (a 5-frame rollback every 7 frames for 3,000 frames on the native game, the
two-player route): every replayed frame identical. `tools/netplay_game_smoke.py --rollback 5 --latency 30 --jitter 10 --hold 4
--save-at 600 --load-at 1500` passes on Lotus 2 (Amiga 500: 521 corrections, up to 5 frames deep), the digests equal before the load
and different after, and `--restart-at 900` passes; the same `--rollback-check` and smoke pass on All New World of Lemmings (Amiga 1200,
its Kickstart 3.1: about 300 corrections per seat, up to 5 frames deep). On the Amiga 1200 the host waited at the prediction cap 51
times in 3,000 frames: replaying 5 frames of that machine fits less easily in a frame (its cost is not measured). Snapshots: about 2.2 MB (Amiga 500) and 3.7 MB (Amiga 1200), the constant boot ROM left out in a session (`MEM_SAVE_ROMS` off); their time is not measured yet (a quiet
PC, with the owner's agreement).

**Stamps** (against `spec/multiplayer` `a08bdd4e`): the Amiga 500 and Amiga 1200 game and host stamps, and their quick-state key; nothing else.

## MSX2+: a silent MSX-MUSIC chip takes a short step (1.9.0)

Frame cost (the 1.9.0 optimisation wave, Arthur's go of 20 November 2026). Every MSX2+ has MSX-MUSIC, and a game that never
writes it still paid emu2413's whole sample 49,716 times a second: about 10 % of Manbow 2's loop in a profile of the player's
path (991 samples a frame); on our C-BIOS MSX2+ that cartridge makes no write to ports 7Ch-7Dh in three minutes of its attract
mode, music included. `native/msx_machine/msx_music.c` now checks, after a reset, a write, a loaded state and every 4,096 full
samples, whether the chip is silent and still (`music_quiet`): no rhythm mode, test bit or rate converter; every slot in RELEASE
or SUSTAIN with F-number 0, and either silent (envelope at its mute level, outputs 0) or a modulator left sustained after its
note whose envelope rate is 0 and whose output is the fixed point of emu2413's own modulator formula, its carrier silent. In
that state a sample of emu2413 changes nothing in the slots or the channel outputs, so `music_calc_quiet` runs only what still
moves, with emu2413's own functions: `update_ampm`, `update_short_noise`, the envelope counter, `update_noise` (14, 2 and 2 steps)
and `mix_output`. The first write leaves the short step. emu2413 stays vendored unmodified (its file is included by
`msx_music.c`, as before); the two flags are not in the chip's image, so quick states keep their layout.

**Identical chip.** `native/msx_machine/msx_music_checks.c` (a fixture run by `tools/msx_reference.py`, and to be run after a
bump of emu2413) drives two chips, one through `OPLL_calc` at every sample as before, one through the new code, and compares
their whole images (the quick-state serialisation) and outputs after every sample: an untouched chip for 600,000 samples (599,999
on the short step), random register programs with machine resets, states loaded on a quiet chip and releases that end, and one
violin note keyed on then off, after which the chip comes back to the short step; it checks that the short step is taken, left
and taken again. A longer scratch run of the same comparison: 20 million untouched samples (360 million steps of the noise register, more
than its 2^23 states) and 300 programs, 123 million samples identical, 33 million of them on the short step, 136 writes made on it, 32 returns
to it; three broken variants (one noise step missing, the LFO step missing, a modulator accepted without its fixed point) fail it.
On converted games, main against this branch, headless runs of the machine's own command line: Manbow 2 (MSX2+ cartridge, MSX-MUSIC never written) over 9,000 frames and the authored FM cartridge (tools/msx_fm_cart.py, a scale on the YM2413) over 3,600 frames give the same final JSON (CPU, RAM, VRAM, picture and the sound digest of 7,885,193 and 2,649,411 samples); quick states saved at frames 3,000 and 1,000 are byte-identical (684,419 bytes); each side loads the other's state and runs on to the same machine state as the full run, the two loaded runs equal to each other, their sound digests included.

**Measured** (the performance specialist, a quiet PC, runs interleaved, one core, median ms per frame, spread in brackets; main
`a74490e4` then this change `dfe0d1e2`, the same code as after the rebase): Manbow 2, the engine alone 0.8993 (8.5 %) to 0.7952
(2.8 %), −11.6 %, and the whole play loop 1.0525 (5.4 %) to 0.9458 (2.0 %), −10.1 %. A game that writes MSX-MUSIC gains
nothing while its music plays (the predicate is then checked once every 4,096 samples).

**Stamps** (computed with `tools/release_stamps.py` against main `42f50356`): the MSX2+ game stamp only (`msx_music.c` is built
into an MSX2+ game only; the new fixture is a check, outside the stamps); quick states unchanged.

## MSX2, MSX2+: the picture is converted with a colour table (1.9.0)

Frame cost (the 1.9.0 optimisation wave, Arthur's go of 20 November 2026). A profile of the player's path found the host's
conversion of the V9938 / V9958 picture to the window's colours at about a third of the MSX2 loop: each of the 512 half-pixels of
212 lines went through `m_rgb9` (three products by 255 / 7), and the 544 x 228 view was first filled with the border, then
written again over the picture. `m_picture2` (`native/hostkit/adapters/rrhk_msx.inc`) now reads the 9-bit colours from a table of
`m_rgb9`'s own results, filled at the first picture; a YJK point of the V9958 (`MSX_COLOUR15`) is still computed, and each view
point is written once (the border around the picture, the picture's points inside). The MSX1's picture is unchanged.

**Identical picture.** `m_rgb9` reads only the bits `0x777` of a point that is not a YJK one, so the table indexed by those bits
gives the same value. Checked on a scratch harness that compiles main's conversion and this one side by side: the colour is the
same for all 65,536 point values, and the whole view is byte-identical on 3,000 random frames (random points of every code, YJK
included, random borders, every line adjust from -128 to 127, vertical adjusts from -16 to 15, 192 and 212 lines); two broken
variants (a wrong table index, a picture moved by two columns) fail it. On converted games, a scratch per-frame digest of the whole view (the same patch on both sides), main against this branch, 1,501 frames of the player's path: identical on Space Manbow (MSX2, 177 different pictures) and Manbow 2 (MSX2+ cartridge, 9 different pictures).

**Measured** (the performance specialist, a quiet PC, runs interleaved, one core, the play loop over 480 frames three times,
median ms per frame, spread in brackets; main `e4f40699` then this change `e5880cfe`, the same code as after the rebase): Space
Manbow (MSX2) 0.8296 (12.7 %) to 0.6423 (4.3 %), −22.6 %, and Manbow 2 (MSX2+) 1.1567 (13.2 %) to 0.9314 (11.0 %), −19.5 %.
An MSX1 game (TMS9918 picture) does not take this path.

**Stamps:** the MSX, MSX2 and MSX2+ host stamps (one adapter for the family); no game stamp; quick states unchanged.

## MSX, MSX2, MSX2+: the host's save travels in a session and is written back at its end (1.9.0)

The MSX family gives the kit `session_save` / `session_save_put` (session ABI 8, `native/msx_machine/msx_snapshot.inc`), so a
guest plays the match on the host's save instead of its own. The image, little-endian: `RMSXSAV1`, the cartridge's battery SRAM
(its size, then its bytes), then for a disk game each disk as the sectors that differ from the embedded disk (their number, then
each sector's index and its 512 bytes): a disk game's saves travel as a few sectors, not as its 720 KB disks, which would pass the
kit's 2 MB bound. A guest checks the whole image before it changes anything (magic, SRAM size, disk count, every sector index and
the exact length), then puts every disk back as embedded (its own copies never count) and the host's sectors over them. The guest's
loop runs its first frame before SETUP comes, on the seat's own saves (as the Game Boy found): in a session the game keeps the
machine at power-on (an in-process snapshot taken before the first instruction), and `session_begin` (SETUP) loads it on every
seat, then lays the match's image (the host's own bytes, or those handed to the guest), so a game that read its save in that
first frame still starts from the host's everywhere. The SRAM and the disk in drive A are in the digest. A host whose rewritten sectors would still pass the bound plays the embedded disks
for the match like every seat, keeps its copies untouched and is told. A guest writes **no save file**, its end included: the
SRAM file and the disk copies written at the process's end now wait for the side effects too, where before a guest's last
write would have put the host's bytes in its own file. The MSX2 clock keeps no file (it starts on the same date everywhere); a
for the match like every seat, keeps its copies untouched and is told. **Nobody writes a save file during a match, the host
included** (the kit holds every seat's side effects off from SETUP to the end, 8b8477d4): the SRAM file and the disk copies
written at the process's end now wait for the side effects too, where before a guest's last write would have put the host's
bytes in its own file. **At a clean end the host writes its save back once** (`session_save_commit`): the SRAM file when the
SRAM differs from what the host sent (msx_sram.c's atomic write), and the copy of each disk the game wrote (a staged file, then a
rename), each previous file kept first as `.bak` (a staged copy, then a rename); a file that could not be backed up is not
rewritten, and an SRAM file that was unreadable at the start stays as it is ("Save not updated"). A game with no save has no
hook. The MSX2 clock keeps no file (it starts on the same date everywhere); a
restart for everyone keeps the match's SRAM and disks, as the machine's reset does. Alone, a game reads and writes its saves as
before.

**Proofs** (`tools/netplay_game_smoke.py --seats 2 --rollback 5 --host-save ... --save-at 600 --load-at 1500 --restart-at 2200`,
3,000 frames, 30 ms with 10 ms of jitter, a scratch library, no window): Deep Dungeon (MSX) and Dragon Slayer II - Xanadu
(MSX2+) on the owner's own SRAM saves, and the authored disk that writes (`tools/msx_write_disk.py`, MSX2+, the owner's FS-A1WSX
BIOS) on the copy the game itself wrote alone (one sector, a 527-byte image): every seat boots on the same digest, the save,
load and restart fall on the same frames, every digest is equal, and only seat 1 holds the save file at the end; the boot
digests are those of the power-on state with the save (each differs from the end of the seat's own first frame). The image each
digests are those of the power-on state with the save (each differs from the end of the seat's own first frame). The
write-back (a clean end by STOP ended): the authored disk started from a blank copy, the game wrote its sector during the match,
and at the end the host's copy equals the in-memory disk (the hash its game printed), its `.bak` equals the blank copy; on the
copy the game had written alone the same sector was written again, so the file is the same and the `.bak` is the previous file;
on Deep Dungeon and Xanadu the scripted pads did not change the SRAM, so nothing was rewritten and no `.bak` was made. The
guests' folders hold no save file in every run. After a refused boot the host's file is untouched and no `.bak` is made. The image each
host game sent (its real SAVE_OUT, read through `session_game.py`) is byte for byte the one the guests were handed. Negative
controls: a guest handed the same image with a blank SRAM, or with no sector, is refused at boot ("does not start from the same
state as the host's").

**Stamps** (against `spec/multiplayer` `2d3cc8c1`): the MSX, MSX2 and MSX2+ game and host stamps; nothing else.
**Stamps** (against `spec/multiplayer` `8b8477d4`): the MSX, MSX2 and MSX2+ game and host stamps; nothing else.

## MSX: a MegaROM with no direct mapper store is probed, not refused (1.9.0)

A cartridge larger than the plain sizes whose bytes hold no `LD (nn),A` store to a mapper register (it reaches its registers through
computed addresses) was refused at conversion ("its mapper could not be recognised"). It now goes to the mapper probe, the short
reference runs under each mapper that already settle Aleste and the battery boards, and is refused only when no run is credible.
Bubble Bobble (MSX2, 128 KiB) converts as ASCII 8, with C-BIOS and with the player's own MSX2 BIOS: 0 interpreted, equal to the
reference, its title screen drawn. A cartridge the static guess already recognised takes the same path as before.

**Stamps:** the MSX, MSX2 and MSX2+ game stamps (`retrorecomp/msx_conversion.py`).

## MSX, MSX2, MSX2+: multiplayer on the rollback tier (1.9.0)

The MSX family answers a session (`netplay_session`) at the NES's level: rollback and the host's F8 / F9 for everyone, on the shared
shape of the driven machines (session ABI 5). The game gives an in-process snapshot (`native/msx_machine/msx_snapshot.inc`: the disk
in drive A, the other disks written so far, the drive's counters and the disk-request rule, the keyboard matrix and the joysticks, then
the quick state's body without the last picture, which the next frame draws again) and its digest (FNV-1a 64 over the same bytes); a
silent frame draws and plays nothing, and the SRAM file and the disk copies wait while side effects are off. Joystick games; the
keyboard is not carried in a session. Proofs: a headless `--snap-probe AT:N` (snapshot, N frames, load, the same N frames: every digest
and every picture equal; a save over other bytes identical; a wrong size refused) passes on an authored FM cartridge, an authored disk
that writes inside the window, Salamander, Metal Gear, Dragon Slayer II - Xanadu (SRAM) and Xak III across two requested disk changes;
`tools/netplay_game_smoke.py --rollback 5 --save-at 600 --load-at 1500` passes on Salamander (MSX), Metal Gear (MSX2) and The Goonies
R Good Enough (MSX2+), the digests equal before the load and different after. Snapshots: 85 KB to 417 KB for a cartridge, about 1.15
MB for a disk game; their time is not measured yet (a quiet PC, with the owner's agreement).

**Stamps** (against `spec/multiplayer` `ea1ac0ba`): the MSX, MSX2 and MSX2+ game and host stamps; nothing else.
| [PC Engine: rollback and the host's F8 / F9 for everyone](#pc-engine--turbografx-16-rollback-and-the-hosts-f8--f9-for-everyone-190) | **the PC Engine game stamp** (`native/pce_machine.cpp`, `pce_machine.h`, `pce_machine_internal.hpp`, `pce_snapshot.cpp`, `pce_snapshot.h`, `pce_main.c`, `retrorecomp/pce_build.py`, `systems/pc_engine.py`) | **the PC Engine host stamp** (the adapter `adapters/rrhk_pce.c`) | unchanged (the snapshot is a session's, not a quick state's) |

## Sharp X68000: rollback and the host's F8 / F9 in multiplayer; the computers share only the pads in a session (1.9.0)

[X68000.md](X68000.md). **The computers (`rrhk_computer.inc`, commit ca357e84):** while a session runs, only the two pad words
reach the guest on the X68000, Atari ST, Amiga and MSX family: no key or mouse of the PC (`player_poll` gives none), the guest
keyboard stays off (Ctrl+Alt+K and the F2 row say it is not shared), no function key, no local menu, focus or gamepad Start,
no disk or fast-loading key of one seat; Start stays the guest's Return of the first player, from the pad word. Alone, nothing
changes. **The X68000:** a session snapshot in memory (`state/snapshot.c`: `rr_x68k_snap_bound/save/load`, `rr_x68k_digest`) built
from the quick state's own visitors (`rr_state.h`: a fixed buffer, arrays copied as they are in memory, the 10 MB of RAM the bus
can write, the last presented picture size), without allocation. The presented picture is not in it: a load marks every line to
be drawn again, and the redraw marks and the line work buffers are stored empty, so seats that loaded at different frames keep
equal digests; the disks are journals (the 1 KiB blocks that differ from the
original, per disk of the set and per drive), bounded by 512 KiB. In a session every seat plays the export's own disks from
memory with a fresh SRAM and its peripheral clock at zero (the RTC reads 1 January 2000), and nothing reaches the host's files
(`base74/fileio.c`: the set's images are served from memory, any other write is swallowed; the disk choices are not saved at
the end). Silent frames show no picture and queue no sound; the seat's own disk keys and fast loading do nothing. The portable
quick-state format (RRX68MS1) does not change. **Proof (ROM-free in the kit's sense, on a real game):** `--rollback-probe`
(save, 600 frames, load, the same 600 frames: every digest equal; a second save over other bytes identical; a load one byte short
refused with no change; the digest of the loaded state equal; the presented picture of every replayed frame equal) passes at 25 save points of Bubble Bobble (Dempa), from the boot and
its disk loading to two-player play. **Stamps** (compared with spec/multiplayer 65cf35f3): the X68000 game stamp and host
stamp; the host stamp of the Amiga, Amiga 1200, Atari ST, MSX, MSX2 and MSX2+ (`rrhk_computer.inc`). The X68000 quick-state
key moves (`reference_host.c`, `rr_state.c`, `snapshot.c` are hashed): quick states of earlier X68000 exports are refused
cleanly. **Limits:** joystick games only (keyboard and mouse are not carried); both players need the same IPL and font ROM (they
are inside the executable); a session that writes more than 512 KiB of disk blocks ends with the reason.

**The host's save travels to every seat (session ABI 8).** An X68000 game saves on its own disks and in SRAM, so the host's save
image (`session_save`, `rrhk_x68k.inc`) is the 1 KiB blocks where the host's copies of the set's disks differ from the export's
originals, then its 16 KiB of SRAM (at most the kit's 2 MiB). Every seat, the host too, starts the match from the export's disks
with those blocks and that SRAM, in memory only; a guest's own files are never read or written. The snapshot and the digest
carry a hash of each disk the match started from, so a different start is refused at the boot digest. The host part of the
snapshot also keeps the frame rate (it follows the screen mode, which a restart changes) and takes the drives' poll counter
afresh after a load. **Proof:** `netplay_game_smoke --rollback 5 --host-save` (a written copy of Bubble Bobble's disk, only in
seat 1's folder) `--save-at 600 --load-at 1500 --restart-at 2200`: PASS, the same boot digest on both seats and a different one
without the save; the guest's copy stays the original. A restart alone on the rollback tier: PASS (it failed before the frame
rate was kept). The probe gains `--rollback-reset-at` (a restart in both timelines): snapshots 5 frames before to 50 after a
restart replay equal. **Stamps:** the X68000 game and host stamps.

**At a clean end of the match, the host writes its save back (session_save_commit, Arthur 19 Nov 2026).** Nobody writes during
the match (every write of a session stays in memory). When the match ends cleanly, the kit asks the host only: each disk of the
set whose final bytes (a drive's image as its eject writes it back, otherwise the session's image) differ from the host's file,
then `sram.dat` if the SRAM differs, is written atomically (`<name>.new`, then a replace) with the previous file kept as
`<name>.bak`; an unchanged file is left alone. **Proof:** `netplay_game_smoke --rollback 5 --host-save sram.dat` (a real SRAM
whose RAM-size field says 1 MiB; the machine writes its 2 MiB there every frame) `--save-at 600 --load-at 1500 --restart-at 2200`:
PASS; the host's `sram.dat` is the image the hook reports (same FNV), its `.bak` is the planted file, its disk is unchanged and
not rewritten; the guest holds no `sram.dat`, no backup, and its disk is the original. **Stamps:** the X68000 game and host stamps.

## Atari ST: multiplayer on the rollback tier (1.9.0)

The Atari ST answers a session (`netplay_session`), with the rollback tier and the host's F8 / F9 for everyone. The adapted Hatari gets a
lean in-memory snapshot of its own (`retrorecomp/atarist_hatari_rollback.py`, GPL-2.0 like Hatari; `native/atarist_machine/atarist_snapshot.h`,
outside the engine's native inputs, so the Atari ST's qualified paths stay valid: the engine identity is unchanged): it keeps what a game
changes (the 68000 with its prefetch, the RAM and the I/O area, the MFP, the YM2149, the keyboard controller, the WD1772 and the position in
an IPF track, the cycle and video counters, the generator) and leaves out what it does not (the TOS, the configuration, the images, the
flux), restores in place at once (a digest or a save right after a load is complete), and keeps the table of sectors a game wrote (up to 64
KB, a bigger table refuses the save). A game on STX, SCP or Kryoflux images has no snapshot and stays on the delay tier. The digest is named
fields in a fixed order (the same on Windows and Linux). In a match the host's written disk travels to every seat (session ABI 8: `session_save` gives the table of sectors its game wrote, the bytes of
its `disk-writes.bin`; a guest plays on it in memory through `session_save_put`; a guest with none from the host starts from the export's own
disks, and so does a host whose table is more than a snapshot carries, 64 KB, with a notice); no seat reads its own saved writes or writes the
file during the match (the writes stay in memory); when a match ends cleanly the host's table is written back once to its own `disk-writes.bin`
(`session_save_commit`: a temporary file, then a rename, the file it replaces kept as `.bak`; nothing is written when the match played on the
untouched disks because the saved table was too big), reads the session's clock (the board's real-time clock, when a model has one, runs on
UTC 1 January 2000), and a restart goes back in place to the machine after its first frame. The keyboard and the mouse are cut (joystick games
first), except Start's Return (the pad word of player 1) and the keys the host types (session ABI 9); in a match the two joysticks and those keys come from the
frame's words whatever this window's focus or menus (a seat whose window lost the focus ran neutral joysticks while the others ran the network's), and the adapter's
state of the held keys travels as one byte per key after each snapshot (a key is an edge, so a load without it would press or release them again: a first
version with Start's Return only desynchronised at frame 59); the disk change is off. Alone, a game runs as before.

**Proofs:** `tools/atarist_snapshot_check.py` (no ROM: authored 68000 programs on the timers, the picture, the PSG, the keyboard controller
with joysticks and the floppy controller, 19 runs: save, run, load, run again, every digest equal; a save right after a load byte for byte
the first; a damaged or wrong-size snapshot refused with the machine untouched; the table of writes restored; two restarts from different
moments give the same machine). `tools/netplay_game_smoke.py` on Bomb Jack converted by this branch: `--frames 3000 --rollback 5 --latency 30
--jitter 10 --hold 4 --save-at 600 --load-at 1500` PASS (tier rollback on both seats, 3,000 frames, 50 digests equal, the save and load at
the same frames); with `--save-digests`, with and without `--save-at 600 --load-at 1200`, the 20 digests before the load are equal and the
10 after it differ; `--restart-at 700` PASS (both seats restart before frame 702). A snapshot takes 1.44 MB (bound 1.51 MB with the table of
writes); its time is not measured yet (a quiet PC, with the owner's agreement). Not a claim of fidelity or of gameplay validation.

**Host's written disk:** `tools/netplay_game_smoke.py --seats 2 --frames 3000 --rollback 5 --latency 30 --jitter 10 --hold 4 --host-save <authored disk-writes file
of 3 sectors> --save-name datas/games/<game>/disk-writes.bin --save-at 600 --load-at 1500 --restart-at 2200` PASS on Bomb Jack (every seat boots on the same digest,
which differs from the untouched disk's; only seat 1 holds the file; 50 digests equal; the restart before frame 2202); a host table of 200 sectors (more than 64 KB)
with guests handed none: PASS on the untouched disk's digest. After a match (`--host-save` with the authored file, 1,500 frames): the host's `disk-writes.bin` equals the final table, its `.bak` equals the previous file, the
guest's folder holds no file; with the 200-sector table the file is left as it was and no `.bak` appears. The probe also checks the image given, a buffer too small refused, forgotten, put back and a damaged image refused.

**Stamps:** the Atari ST's game stamp (the adaptation of Hatari: `atarist_hatari_rollback.py`, `atarist_snapshot.h`) and host stamp (the
adapter `rrhk_atarist.inc`); nothing else. The Hatari adaptation digest moves: the machine core is built again once.

## Atari ST: the conversion's validation hashes the picture and the RAM by 64-bit words (1.9.0)

Every frame of a validation run (the fresh reference, the native game, the packed copy, the quick-state continuation) takes digests of the
picture (about 430 KB) and of the RAM (1 MiB) for its trace, byte by byte (FNV-1a). A sampling profile of a headless run put 74 % of its time
there. `rr_st_frame_info` now hashes them with four lanes of 64-bit words (little-endian, the same value on every host); the sound's digest,
which is small, stays byte by byte. The machine, the picture, the sound and the player's loop do not change: the hash lives only in the
headless path (no host kit, no rollback; the multiplayer digest is `rr_st_snapshot_digest`).

**Who compares these values:** only runs of one conversion, file against file (native against the fresh reference, the packed copy against
it, a resumed state against its timeline). `trace_digests` writes the sha256 of the columns into the report's `final_checks` as a record that
nothing reads back from another version; no test or tool pins a value; qualified paths and shared paths carry instruction words, not digests.

**What it costs, said plainly:** `atarist_session.c` is in the Atari ST engine identity (`NATIVE_INPUTS` of `atarist_knowledge.engine()`), so
the identity moves with this change (it had not moved since 1.8.0), and **every Atari ST path that was qualified goes back to pending until a
conversion that received it reaches it again and validates it against the reference** (the maintainer's campaigns qualify theirs on their own
conversions). Arthur accepted that move for 1.9.0 (20 November 2026: « Oui, dans la 1.9.0 »). The GENERATOR_REVISION is unchanged.

**Proof (pictures and registers, not hash values):** Bomb Jack, 3,600 frames of the delivered executables of main and of this branch, headless,
no input: the frame, sound digest, PC, SR, D0-D7 and A0-A7 of every one of the 3,600 rows are equal; the last picture (PPM) and the RAM dump
are byte for byte equal; the `video` and `ram` hash values differ on all 3,600 rows, as they must, and each repeats on the same frames as before.
The conversion itself then passed on the new hash: native against the fresh reference and the packed copy against it on both routes, and the
quick state saved and resumed in a fresh process (its continuation equal).

**Conversion time (Bomb Jack, one conversion each, the PC not quiet, so read the ratio, not the seconds):** the three validation phases went from
54.8 s (native runs), 59.7 s (reference runs) and 55.7 s (packed replays), 170 s together, to 15.3 s, 26.0 s and 21.8 s, 63 s together. The whole
conversion went from 307 s to 248 s although the engine rebuilt once on its new identity (compile 53 s to 101 s: paid once, not by the next conversion
on this engine). Nothing here is a speed figure of the game, and the player's loop is not touched.

**Stamps:** the Atari ST game stamp and engine identity; no host stamp; the Atari ST quick-state key moves.

## Game Boy Advance: multiplayer on the delay tier (1.9.0)

The profile answers a session (`netplay_session`, input sharing only: one pad, every seat's buttons merged). What moves, against `spec/multiplayer` at `87b3fe97` (`compilation_inputs.role_stamps`, every other machine equal): the Game Boy Advance **game** stamp
(`native/gba_machine.cpp`, `gba_machine.h` and the profile) and its **host** stamp (`rrhk_gba.c`: the digest, `side_effects`, `session_begin`); the build stamp and the engine's patch set (55 patches, no new recompiler build) do not change, so the shared paths and the site's limits do not either.
- **The digest** is read from the engine's own state container, section by section, and hashes the CPU registers (not the generated code's call stack), the memories and the bus words, the registers, the cartridge save and the picture processing unit, plus a running hash of every mixed sample. The sound section (it holds the host's output ring) and the cartridge clock chip's block (it writes the PC's own time even on a cartridge with no clock) are left out. The first version of the digest differed between two runs of the same inputs for that reason; the test switch `RETRORECOMP_GBA_DIGEST=<n>` prints it with each section's hash.
- **Session rules** (the multiplayer contract): the cartridge save is read as when playing alone and a guest never writes it (`side_effects`); the cartridge's clock starts from the session's clock (`RRHK_SESSION_CLOCK`, 1 January 2000 UTC) through the engine's guest epoch, which it reads once when it starts; `session_begin` checks it. No snapshot (the engine's state container allocates per call): the delay tier only, no rollback.
- **Proof so far:** the digest is the same in two processes that play the same script (30 digests over 3,000 frames of Mario Kart Super Circuit, none unstable, all different); two copies on one PC on the delay tier (`netplay_game_smoke.py --machine gba --delay 2 --latency 30 --jitter 10`, 3,000 frames): PASS, 50 digests equal on both seats. Physical latency is not measured.
- **The host's restart for everyone** (Shift+F1) works in place in a session. It used to relaunch the engine's start-up, which opened the kit's loop again and closed the session's pipes: every seat stopped with exit code 1 a few frames later. In a session the player now keeps the machine's state before its first frame in memory and a restart loads it back (the cartridge save of the present state replaces the boot one, as a power cycle keeps the battery save). Stamps against `spec/multiplayer` `864b9573`: the Game Boy Advance **game** stamp only (`2ac1bcdddb63` to `ba9e07105df1`), host and build unchanged, every other machine equal. Proof: `netplay_game_smoke.py ... --seats 2 --delay 2 --machine gba --frames 1200 --restart-at 600` PASS (20 digests equal, exit 0 on both seats); the digests of that run and of the same run without the restart are the same up to the restart and different after it (index 10 of 20), so the restart acts. Alone, a restart is as before.
- **The host's save travels to every seat** (session ABI 8, `session_save` / `session_save_put` in `rrhk_gba.c`). The image is the cartridge-save section of the engine's state container (the chip's memory, SRAM, Flash or EEPROM, as the machine reads it from power-on); a guest puts it back into the same section in memory before the boot digest and plays on it, and never writes its own file. A save whose size does not fit the guest's chip is refused with a notice (that seat keeps its own, and the boot digest says "another save"). Before this, a host with a save and a guest without one booted on different digests and the match was refused. Nobody writes a save file during a match (the kit holds `side_effects(false)` on every seat, the host included); at a clean end the host's `session_save_commit` writes the save as it is in memory to its own file through the engine's atomic write, after keeping the previous file as `<save>.bak` (also written atomically); a match whose memory save did not change writes nothing. The engine itself writes its save when its start-up function returns, whatever the player decided: a seat that must not write one now has the save marked unchanged first (a guest that had a changed save wrote a file at the end of the match before; no test had a guest with a changed save). The test switch `RETRORECOMP_GBA_SAVE_IMAGE=<file>` writes the image the host hands out. Stamps against `spec/multiplayer` `8b8477d4`: the Game Boy Advance **game** stamp (`ba9e07105df1` to `a32c53665d15`; `gba_machine.cpp`, `gba_machine.h`) and **host** stamp (`201e74171cae` to `ddbf3ade2101`; `rrhk_gba.c`) only; build and every other machine equal. Proof (Mario Kart Super Circuit, a 64 KB Flash save authored for the test, two copies on one PC, `--machine gba --delay 2`): both seats boot on the same digest, which is the one of the host's save; handed a blank image instead, the match is refused at boot ("another save"); with a game write simulated at frame 1000 (test switch `RETRORECOMP_GBA_SAVE_TOUCH`), after the match the host's file holds the final save, its `.bak` is the previous file byte for byte, and the guest's folder holds no save.
- **Alone,** nothing changes: the session code is reached only with the pipes, and the digest is never computed.

## Game Boy Advance: the link cable in a match (1.9.0)

A match can run the **consoles of a cable** (one Game Boy Advance per seat on the engine's own link hub) instead of one console with every seat's buttons merged. Full account, with the limits: [GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md#the-link-cable-in-a-match-20-november-2026-delay-tier). What moves, against `spec/multiplayer` at `070aae86` (`compilation_inputs.role_stamps`, every other machine equal): the Game Boy Advance **game** stamp (`c295d2020e01` to `afb7f45c9271`: `native/gba_machine.cpp` and `gba_machine.h` with the cable session and the digest, the saves and the restart of its consoles, `retrorecomp/gba_link.py` with the reviewed link roots, `gba_player.py` and `gba_conversion.py` that carry them, the profile's `netplay_link_seats = 2`) and its **host** stamp (`0764780cbbfb` to `165f06c7bb4c`: `rrhk_gba.c` answers `players()` with the consoles of the cable, declares `link_consoles` and gives `run_frame` both pad words). The **build** stamp and the engine's patch set (55 patches) do not move: the engine is not patched (the session and the hub are used as they are, never its network layer), so the shared paths and the site's limits do not change either. **Existing exports** keep working as they are (single machine, input sharing); a Game Boy Advance game is converted again once to gain the cable (its cartridge needs a reviewed row: today Mario Kart: Super Circuit (USA) only).
- **What works** (Mario Kart: Super Circuit, two consoles): the engine's probe on our generated code ends the engine author's 4,845-frame route on his own cycle count with no dispatch miss and no interpreted instruction; our player gives equal digests, pictures and sounds in two processes; two copies through the kit on the delay tier (`netplay_game_smoke.py --seats 2 --delay 2 --route`) agree on 17 digests, each seat showing its own kart in the same race; the host's restart for everyone, the host's save (carried to the guests, written back with `.bak` at a clean end, nothing written by a guest) and the refusal of a guest on another save are proven.
- **The limits, stated:** the same cartridge on every console; the host's save for everyone (not per seat); two consoles run (three and four untested); delay tier only; cost not measured on a quiet PC or on the ThinkPad; cable only (no wireless adapter, no multiboot, no UART or JOY bus); **two PCs not run** (one PC, a real LAN room, done). The room side follows the multiplayer specialist's LINK_CONTRACT: the machine declares `link_consoles` (HELLO's `RRHK_CAP_LINK`), the profile `netplay_link_seats = 2` makes the lobby offer the cable for the machine, and the worker puts `RETRORECOMP_NETPLAY_LINK` in the game's environment. (From 1.9.0's second step, [the link cable on every game](#game-boy-advance-the-link-cable-on-every-game-190), a game without a reviewed row links too, through a counted interpreter fallback.)
- **The five measures stay apart** in the report: native code counted on the route (zero misses), CPU fidelity the engine's own link model, hardware fidelity a cable model, gameplay validation a route that reaches a race, physical latency unmeasured.
- **Only the console this PC shows is drawn (perf wave, 20 November 2026; Arthur's go).** A link frame used to draw both consoles' pictures (about 29 % of the samples of a sampling profile of the engine's two-console probe: where the time goes, not a speed; the PC was not quiet). Now every console of the cable runs with the engine's rasterizer off, as the engine's own runner runs them, and the console of this PC's seat is watched by the engine's own presentation mirror (`GbaNetplayPresentation`, `multiplayer_view.cpp`, one more source of the player, nothing patched), which draws the same 240 x 160 picture from the scanlines the console sends. The canonical state of every console is then the same whichever seat a PC shows. **Identical output, checked:** on the engine author's 4,845-frame route, for each of the two seats, the per-frame picture hash, sound hash and audibility of the new player equal those of the previous one (all 4,845 rows each, both seats) and so do the last pictures; the digests of the two seats of one run are equal; two copies through the kit (`netplay_game_smoke.py --sharing link`, delay 3, latency 30, jitter 10) PASS with 17 digests equal, and a real LAN room on one PC (`--sharing link --route`) PASS with the same history digest on both seats and the two karts in one race. The digest definition changed (the pictures' buffers are no longer in it); nothing else did, both seats run the same code, an older export is refused by the stamp. The comparison switch `RETRORECOMP_GBA_LINK_RASTER=1` draws every console the old way. **Rebased on main's tip `60fc4790`, with the counted fallback, checked again:** per-frame picture hash, sound hash and audibility, both seats, `RETRORECOMP_GBA_LINK_RASTER=1` against the default: identical, all 5,600 rows each, on the Shy Guy Beach VS race route (Mario Kart, 32 reviewed roots, 0 missed, 0 interpreted) and, for Tetris Worlds (no reviewed roots), on 6,000 frames of its VS route and of the same route shifted by 3 frames (the second one runs 481,072 interpreted instructions); the digests of seat 0 and seat 1 of one run are equal (a PC's digest does not depend on which console it shows, and it never hashes a picture: the buffers are out of the session state); two worker processes through the kit PASS on Shy Guy Beach, Riverside Park and Tetris Worlds, equal digests. The digests of this build differ from those of the drawing-every-console build (the pictures were in it): both PCs of a match must run the same export, which the game stamp already says. Not rebuilt on this branch: Mario Kart with every root removed (the heavily interpreted case is the Tetris Worlds run). **Measured (the performance specialist, 21 November 2026, quiet PC, relative gate, core 4 pinned, 4,845 frames of the author's route, two interleaved runs a side, no audio device):** every console draws (`RETRORECOMP_GBA_LINK_RASTER=1`) 6.645 ms a frame (spread 1.8 %), only the watched console draws 5.751 ms (1.75 %): **-13.5 %**, all of it in `engine_and_delivery` (6.629 to 5.734 ms; `audio_queue`, drawing and present, 0.31 ms, unchanged). A frame cost on this PC, not latency. **Stamps** against main `60fc4790`: the Game Boy Advance game stamp only (`1f50ac1c9f6a` to `cb61fb5ef943`: `gba_machine.cpp`, `gba_player.py`), host and build unchanged, the other 20 profiles equal.
- **Alone,** nothing changes: the cable is reached only with `RETRORECOMP_NETPLAY_LINK` (the worker's, in a link match) or `RETRORECOMP_GBA_LINK` (a test) in the environment.

## Game Boy Advance: the link cable on every game (1.9.0)

Arthur's two-PC play test closed a Mario Kart link match a few seconds into a race. Cause: a race circuit no reviewed route had run reached code with no generated function, and inside a match the engine **stops** there. The fix (branch `spec/gba-link-fallback`, from main at `894dcafd`): the engine, in a match only, hands such an address to a hook and the reference interpreter runs it one instruction at a time, counted. Full account: [GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md#the-link-cable-in-a-match-20-november-2026-delay-tier).

- **What moves** (`compilation_inputs.role_stamps`): the Game Boy Advance **game** stamp (`edc281640275` to `1f50ac1c9f6a`: `native/gba_machine.cpp` with the fallback switch, the gate lifted and the counters, `retrorecomp/gba_link.py` with twenty-four more Mario Kart roots, `gba_patches.py` with four patches of the staged engine). Host and build stamps equal. Existing exports of a Game Boy Advance game keep working alone; a **match** needs the new export (the old one still stops in a race).
- **What the player sees:** every Game Boy Advance game accepts the cable (two consoles); a game without reviewed link roots says so in its log, and a match ends with `link cable coverage: native entries missed N (D distinct), interpreted instructions M, reviewed roots K console(s)`. The report's `coverage.link_cable` says `ready` or `fallback`. The converter's note for the Game Boy Advance options (the old "no link cable" line) is changed in the eight languages.
- **Our patch on the engine** (docs/UPSTREAMS.md, four anchors, off outside a match): a missing entry asks `g_runtime_session_miss_hook`; from a generated body it resumes from the session's loop as for a RAM callback, from the loop it runs one interpreter instruction. `RETRORECOMP_GBA_LINK_FALLBACK=0` is a maintainer's test switch that brings the stop back.
- **What it shows:** the build of main reproduces Arthur's close headless (VS-mode routes to Shy Guy Beach, Riverside Park, Peach Circuit); with the fallback and every root removed the routes run to the end and their digests equal the native build's at four checkpoints; two worker processes through the kit agree on 17 to 19 digests, with and without roots; with the 32 reviewed roots four VS-mode tracks and the Mario GP race run 5,200 to 5,600 frames with 0 missed and 0 interpreted. A second cartridge with no reviewed data, Tetris Worlds (USA), plays a two-console VS match: 6,050 frames, exit 0, 35 thousand interpreted instructions, and two worker processes through the kit give 20 equal digests (PASS).
- **The limits, stated:** the fallback's speed was measured only on Mario Kart (about 80 to 130 interpreted instructions a frame on these routes, no cost seen; a long interpreted wait loop could cost far more); the cable's timing differs from hardware by the length of an interpreted function (identical on every PC); two PCs not run for it; two consoles; delay tier; the host's save for everyone; **Single-Pak (multiboot) link modes are not supported yet** (Bomberman Tournament's Group mode, Mario Kart's one-cartridge race).

## Every machine: multiplayer, two to four players, Local or Internet (1.9.0)

What moves: the game stamp of the 21
profiles (the simulation identity that lets two players check they run the same game, and the recipe mode: modules of every
game stamp), so **every export is converted again once**; the host stamp of every machine with the host kit (the session code
of the shell: `hostkit_session.h` at session ABI 7 (the sticks travel since 7), `rrhk_session.inc`, the chat `rrhk_chat.inc`, new catalogue strings in the
eight locales). Alone, a game runs as before: the session code is reached only when the converter starts the game with its
pipes (`RETRORECOMP_NETPLAY_PIPE`), and the solo restart, controls, quick states and pacing are unchanged (tests of the kit's
session self-test, "restart alone" and "alone"). In a session the host's F8 / F9 save and load the match's state for everyone at
the same frame, in memory only and for that match only: the players' own quick-state files are never read or written, and the
format of a quick state does not change. Cartridge saves and preferences are untouched. **Proof so far** (17
November 2026, two Windows PCs on a home network, Contra NES): two-player matches with no desync, the host's restart for
everyone, 150 ms of simulated round trip on the rollback tier with no wait, the in-game chat on keyboard and gamepad.
Physical latency is not measured.
**19 November 2026:**
- Two-PC acceptance (`tools/netplay_lan_acceptance.py`, 3,000 frames: the host's save, load and restart for everyone, 50
  digests compared) PASS on every machine the second PC can run, with 4 seats across the two PCs on the Mega Drive (Gauntlet
  IV, Team Player). The N64 needs a Vulkan device that PC lacks; its 4-seat proof is on one PC.
- Three fixes the runs found:
  - a game with sticks (PlayStation, N64) now plays over the network: the datagram carries the records' FLAG_AXES;
  - a CPS-1 board's DIP switches pass the launch;
  - the two-PC tool spaces its guests (the room holds two handshakes per address at a time).
- **Protocol 4 of the room** (both rooms, the converter only, no stamp moves):
  - an X25519 exchange in the handshake, tied to the invitation's secret;
  - ChaCha20-Poly1305 on every control frame and match datagram, with the same sizes as the tags of protocol 3;
  - from `cryptography` 50.0.2, pinned in `requirements.txt` and now frozen into the Windows converter too (about +3.7 MB;
    notice `licenses/cryptography.md`).
  - This closes the stated limit of the local room (a guest who captured another's handshake could compute its keys), and is
    the base of the Internet room. A converter of protocol 3 and one of protocol 4 do not join each other.

**The Internet room (20 November 2026, commit `1414d571`).** The room offers **Local** (the default, every time) or **Internet**: an
Internet room gives an `RR2-` key holding the host's public address, port and code, found through the box (UPnP, then NAT-PMP),
then the PC's own IPv6 address, then, only when both fail and the window says so, the address retro-recomp.com sees; three
warnings are confirmed first ([MULTIPLAYER.md](MULTIPLAYER.md#playing-over-the-internet)). The converter only: no stamp moves. The
owner played over the Internet between two PCs on 19 November 2026, one of them on a phone's connection: a play test, not a
latency measure.

**Session ABI 9 (19 November 2026, after Arthur's first two-PC test):** the host stamp of every machine with the host kit moves
again (`hostkit_session.h`, `hostkit.h`, `rrhk_session.inc`, `rrhk_options.c`, `rrhk_events.c`, the catalogue), and so does the
host stamp of the Neo Geo (`rrhk_ng.c`), the Amiga 500 and 1200, the Atari ST, the MSX family and the X68000 (`rrhk_computer.inc`
and their adapters, `reference_host.c`). Alone, nothing changes for a player.
- **The host changes the options of the match.** In a session the host's run-changing rows (the sprite limits, the Neo Geo
  boost and its MVS / AES machine, the Amiga CPU speed, the CPS DIP switches; the PlayStation's PGXP, CPU resolution and renderer rows, below) are no longer faded:
  the host changes one, its game sends `RELAUNCH`, the match ends for everyone (`STOP_RELAUNCH`, lobby reason `relaunch`; no
  save written back) and the room starts it again at once with the new options (a power-on, as a restart). A guest's rows stay
  faded and show the host's values. A Neo Geo guest is started in the host's machine (`--aes` / `--mvs`), its own setting kept.
- **The host types on a computer.** Ctrl+Alt+K in a session is the host's: its held keys (a 16-byte bitmap of the typing keys,
  never a function key nor a Ctrl+Alt chord) travel in its input records (`input_records` protocol 3 of the datagrams) and
  every seat's Amiga, Atari ST, X68000 or MSX types them at the same frame; a guest stays on its pad. A seat's session input no
  longer depends on its window's focus (the Atari ST and MSX ran their joysticks neutral on an unfocused seat).
- Proof: the kit's session self-test (27 scenarios: the host's relaunch, a guest's change asking nothing, the host's keys) and an
  end-to-end relaunch between two worker processes; real games: see the multiplayer notes.

## Super Nintendo: multiplayer, digest and rollback on the boards without a chip (1.9.0)

On the multiplayer branch (`spec/snes-rollback`). The Super Nintendo answers a session: `SnesProfile` sets `netplay_session`, and the
adapter (`rrhk_snes.c`) gives the host kit a **digest**, a **snapshot** and **side effects**. The digest (`rr16_snes_digest`,
`snes_backend.c`) walks the engine's own serializers in a fixed order (65816 and its registers and cycle counters, WRAM and the beam,
interrupt and joypad state with the multitap, SPC700 and APU RAM with the S-DSP **without its output ring** (the audio thread moves its
read cursor), PPU registers, memories and ports (not the widescreen sprite classifier, which is presentation), DMA/HDMA, cartridge
RAM and every enhancement chip), each field named, none a pointer. The snapshot is the engine's rollback snapshot
(`RtlNetplaySnapshotToMemory` / `RtlRollbackLoadFromMemory`: the guest state, the execution residue, the output ring blanked on save
and kept live on load) in a buffer the kit owns, about 335 to 345 KiB, the bound measured once; the retained picture of the field
(presentation) is left out of a rollback snapshot, so a quick state file keeps one more byte (the flag that says it is there).
`side_effects(false)` stops the cartridge save write, for a silent frame and, for a guest, for the whole session (the periodic write
and the one at exit). **Boards proven for rollback: the ones without an enhancement chip, and one real game of each chip** (Super FX: Star Fox; SA-1: Kirby
Super Star; CX4: Mega Man X3; S-DD1: Street Fighter Alpha 2; DSP-1: Super Mario Kart), the chips' state being the engine's own
(`cart_saveload`); the other games of those chips run the same code and are not a proof of their own. **Stamps:** the Super Nintendo game stamp
moves (the profile) and its host stamp moves (`snes_backend.c`, `rrhk_snes.c`, the new `snes_cpu/machine_checks.c`): its exports are rebuilt and
converted again once; no other machine's stamp moves. **Quick states:** the Super Nintendo key hashes `snes_backend.c` and so moves; an
older quick state is refused cleanly (accepted by the multiplayer specialist, 17 November 2026). **Proof so far** (17 November 2026, one
PC, no ROM in the repository): `tools/snes_machine_selftest.py` (ROM-free: four authored cartridges, NTSC and PAL, with and without a
raster interrupt, 6,708 checks: a save over other bytes is the same bytes, load then save is the same bytes, a replay of 40 frames from
three save points equals the first run in digest, picture and sound, a wrong size and a too small capacity are refused); the same
checks over Super Mario World, Secret of Mana and Chrono Trigger (digests equal at every frame of every replay; the picture differs in at
most 3 of the first replayed, silent frames and the sound block differs because the live output ring is kept, both presentation);
`netplay_game_smoke.py --frames 3000 --rollback 5 --latency 30 --jitter 10 --hold 4 --save-at 600 --load-at 1500` on the same three
games, and on the five chip games above: PASS, tier rollback on both seats (Super Mario World: 499 and 279 corrections, deepest 4), the save and the load at the same
frames, digests equal; with `--save-digests`, equal up to frame 1499 and different from frame 1559 when the load acts. The
digest of every frame of a scripted two-pad route of 3,000 frames (`tools/snes_digest_cross_os.py`: the digest and its seven partitions) is **identical between
Windows (clang, llvm-mingw) and Linux (GCC 14, Debian 13)** on Super Mario World, Star Fox (Super FX) and Kirby Super Star (SA-1), 17 November
2026. Physical latency and the cost of a save or a load are not measured.

## Master System and Game Gear: rollback snapshot and the frame handed over at an instruction boundary (1.9.0)

The multiplayer branch asks every machine for an in-process snapshot (`snap_bound`, `snap_save`, `snap_load`) so that a session can
leave the delay tier. The banked engine now has one: `smsrecomp_snap_*` in `native/gamestate.inc`, with the raster state in
`video_mode4.inc` and the sound chip in `psg_state.inc`. It is the same content as the quick state (CPU, banks, RAM, VDP, raster
buffers and sprite history, PSG and its undrained samples, Light Phaser latches, the cycle and frame counters of the timeline), copied
as it stands in memory, about 460 KB, never a file and never sent. The cartridge has no RAM in this runtime. The functions engine
and the reference interpreter have none (size 0: they stay on the delay tier, as before). The frame also changes hands later: the
runner ends a frame inside the video step, which an `IN` or `OUT` on the VDP or the PSG runs in the middle of the instruction, so a
snapshot taken or loaded there would cut an instruction in two. In a session the adapter marks the frame and the banked loop gives
it to the kit at the end of the instruction that follows, on the request word it already tests after every instruction: a game
without a session runs the same code as before and pays nothing. What moves: `gamestate.inc`, `gamestate.h`, `state_io.h` and `psg_state.inc` are inputs of every console (the group `*`, as `core.py`), so the game stamp of
all nine consoles moves with this change (the generated game is the same for every console but the Master System and the Game Gear, whose runtime gains the
functions above); `video_mode4.inc` is the pair's own. The host stamp of the Master System and the Game Gear moves with their adapter. The quick state format
and its keys are unchanged. The digest values change by at most one instruction of timing, the same on every seat of a build. **Proof**: `tools/gamestate_selftest.py` mode 3 (save at a frame, run twenty frames, load, run them
again: every digest identical, from the frame edge the kit uses; a wrong size, a foreign buffer and a short buffer refused; the
odd latches restored after the machine was wiped), on the main loop and on an EI + HALT loop; the real-game proof and the timing
come with the kit change.

## Capcom CPS-1, CPS-1.5 and CPS-2: the rollback tier and the host's F8 / F9 for everyone (1.9.0)

The three boards give the multiplayer session what the NES gives it: the digest, an in-process snapshot (`snap_bound`, `snap_save`,
`snap_load`), a frame that can be run again silently, and `side_effects` (profiles `cps1` and `cps2`: `netplay_session = True`, four
seats). What moves: **the game stamp and the host stamp of the CPS-1 and of the CPS-2** (`cps1_machine.c`, `cps1_opm.cpp`, `cps1_main.c`
and the host files `cps1_host.c`, `cps1_persistence.c` and the adapter `rrhk_cps1.c`); no other machine, and the identity of the shared
paths of both boards changes with the machine's sources, as for any change of them.
- **One field list.** The quick states and the snapshot are written by the same routine (`state_put`); the quick-state format, key and
  magic do not change, so the quick states of earlier exports still load. The snapshot is the same bytes without the 344 KB picture (the
  next frame draws it again: checked by comparing the first pictures after a load with the reference's) and with the EEPROM's "file is
  behind" flag at 0. It is 347 to 401 KB, allocates nothing (the three chip buffers of a save are static, and the YM2151 state vector
  keeps its capacity), and the digest is the FNV-1a of the same fields in the same order.
- **The EEPROM in a session** (session ABI 8, 19 November 2026): the host's EEPROM image (128 bytes) travels to every seat before the boot digest
  and after a restart (`session_save`, `session_save_put` in `rrhk_cps1.c`, the code in `cps1_host.c`), and a guest plays on it in memory only:
  its frames ask for no file (`side_effects` off for the whole session) and its own file is as it was. Nobody writes the file during the match, the
  host included (the kit's rule of 19 November 2026): when the match ends cleanly the host's EEPROM, as it is in memory, is written back once over
  its own file (`session_save_commit`, `rr_cps1_save_commit`: a temporary file then a rename, the previous file kept whole as `.bak`; a file that
  could not be used at the start is never written over; a board without an EEPROM has no hook). This replaces the first rule of the rollback work (a blank EEPROM on every seat, nothing read or
  written). The digest covers the EEPROM, so a seat on another image is refused at boot. Proof: `netplay_game_smoke.py --seats 2 --host-save`
  with the real EEPROM of Super Street Fighter II, the raw 128 bytes as `--save-image`, `--save-at 600 --load-at 1500 --restart-at 2200`, rollback
  tier, 3000 frames: PASS, every seat boots on the same digest (not the blank one), only seat 1 holds the file; control: guests handed a blank
  image are refused at boot (`boot_mismatch`). The write-back, on 1944 (`1944j`, whose EEPROM changes on a coin) with its real save: after the match
  the host's file holds the memory of the game (its checksum equals the digest the game printed at the write), differs from the file before by the
  one byte the match changed, `.bak` equals the file before, the guest's folder has no `saves` folder, Arthur's own file is untouched.
- **The DIP switches are run-changing options** (session ABI 6): the adapter reports the host's three DIP words in its HELLO
  (`dips=00ff,00fc,009f`) and applies the host's to every seat from SETUP, in memory only (a guest's own settings file is never written and
  comes back when it plays alone). The DIP page was already run-changing, so its keys are refused in a session. Proof: 1941 with a guest whose
  settings file holds other DIP values: boot mismatch without the host's options, PASS (1200 frames, rollback tier) with them.
- **Players 3 and 4** are read in `run_frame` and no longer in `before_frame`: a frame run again after a correction (hostkit session,
  "silent") calls `run_frame` with the session's words but never `before_frame`, so pads set there were those of the last live frame and
  four-seat matches diverged at the first correction (found by the four-seat smoke run). Alone, the word is the same.
- **Proof** (17 November 2026, tree of `spec/cps-rollback`, converted with the portable llvm toolchain): the determinism probe in the
  game itself (`tools/cps1_snap_check.py`, the game's `--snapshot-check`: four save phases, 61 checks each: save over other bytes equal,
  wrong size refused with the machine left as it was, digests and pictures equal after a load and a replay of 120 frames, the digest
  sees a changed byte) passes on Super Street Fighter II (CPS-2), Warriors of Fate (CPS-1.5 with EEPROM), 1941 and Captain Commando
  (CPS-1); a game built with the work RAM left out of the load fails it on 14 checks (the probe sees an incomplete snapshot). Two copies
  on one PC, rollback tier, 3000 frames, 30 ms one way with 10 ms of jitter, the host's save at frame 600 and load at 1500 for
  everyone: PASS on Super Street Fighter II and Warriors of Fate; four seats PASS on Captain Commando. Super Street Fighter II with
  `--save-digests`: the rollback tier and the delay tier give the same digests and history; with and without the save and load the
  digests are equal up to frame 1499 and differ from the first one after the load. Not measured: the cost of a save or a load, physical
  latency, hardware fidelity.
## Capcom CPS-1, CPS-1.5 and CPS-2: two small changes to the frame cost, and the checks that go with them (1.9.0)

The performance wave of 20 November 2026 looked at what a CPS frame costs (about 16,000 native 68000 and 12,000 Z80 instructions a frame: the cost is
the per-step dispatch, not the instructions). Three changes were tried, each proven identical in output and timed by the performance specialist; two
stay, one was dropped. What moves: **the game stamp of the CPS-1 and of the CPS-2** (`cps1_machine.c`, `cps1_native.c`; the CPS-1 and CPS-2 stamps,
`2b95d4e7e0f7` to `594de6cc2ce5`, and `680e09ed6be2` to `d2ccc99ee1f8`, computed on the tree against main `f889087e`); no host stamp, no other machine,
none of the four 68000 files shared with the X68000. The CPS-1 generator revision goes from 14 to 15 only because the generated project now asks for C11
for real (see below); no translated code changes.

- **The native 68000 no longer compares a program-ROM step with the image it was decoded from** (`native/cps1_native.c`, `guarded_step`). The words of
  a step were decoded from this very image (the decrypted one on a CPS-2) and the lookup is keyed by the offset, so the compare could not fail; the RAM and
  graphics-RAM variants, whose bytes are live, are still compared. This is the change that carries the gain. A debug define, `RR_CPS1_VERIFY_GUARDS`
  (never in a shipped build), makes the skipped compare anyway and stops the game with a message on a mismatch.
- **The machine struct is aligned on a page** (`native/cps1_machine.c`). `M` is one megabyte of arrays that a frame sweeps; where it started modulo a
  page followed the size of the data linked before it (the host kit's), so a frame moved by a few per cent from one build to the next for that reason
  alone. It no longer depends on the link. The generated project now sets `CMAKE_C_STANDARD_REQUIRED` so the compiler is asked for C11 itself and never falls back to an
  older standard (`retrorecomp/cps1_build.py`).
- **Dropped: the native Z80 dispatch skipping its byte check.** Identical output, but no gain at all (Final Fight, with it and without: engine +0.2 %,
  loop −0.5 % of 1.0437 ms, inside the spread), and it removed a check: it is not in 1.9.0.

**Measured** (the performance specialist, a quiet PC, runs interleaved, one core, median ms a frame, spread in brackets; main against the branch's
changes added one after the other): Final Fight (CPS-1), engine 0.9229 (1.3 %), page alignment alone −0.3 %, with the dropped Z80 change −0.1 %, with the
68000 change −3.4 % (0.8912, spread 2.3 %); whole play loop 1.0437 (1.6 %), −1.9 %, −2.4 %, −2.7 % (1.0160). 19XX (CPS-2): every step within the
noise (engine +0.1 / −0.1 / −0.8 %, loop +0.2 / −1.2 / −0.7 %, spreads up to 6 %); nothing regresses. The last figure was timed with the dropped Z80
change still in; it adds nothing on Final Fight, and the final tip is timed again. These are costs of the host's code on one PC, never physical latency.
The CPS-2's +2.4 % to +3.6 % a frame between 1.8.0 and the multiplayer build is not explained by the machine's placement alone (a four-way timing recovers
about half of it on the play loop and none on the engine) and is left to the performance specialist's later passes.

**Checks added** (they hold for the code with or without the two changes): twelve authored vectors for the Z80 at a window edge
(`tools/cps1_z80_vector_selftest.py`: instructions of 2, 3 and 4 bytes starting at 7ffc, 7ffd, bffc and bffd, where the next bytes depend on the bank,
written from the Zilog manual and not from the corpus); with the 51,328 vectors of the corpus: 51,340, the native and the interpreted paths agree on
every one, clocks included, and the 68 known differences of the pinned baseline are unchanged. The record's « no instruction bytes » test
(`tests/test_cps1_knowledge.py`) looks past the 40-digit hashes, where a four-digit pattern turns up by chance.

**Proof of identical output:** `tools/ab_conversion.py`, main `8fd0f1d0` against this branch, on Final Fight (CPS-1), Warriors of Fate (CPS-1.5, Kabuki Z80) and 19XX (CPS-2): every file of the kept build folders equal except the three changed sources (`CMakeLists.txt`, `cps1_machine.c`, `cps1_native.c`), and the report's record, core and engine hashes, which follow them; the evidence under `checks/` (per-frame images, sound, CPU and RAM hashes, traces, the play route, the saves) equal, the executable and the 64 identity bytes of a quick state's header aside (the state's whole body is equal; 19XX keeps no build folder, its `checks/` were compared the same way). `--headless --frames 600`: the image, sound, CPU and RAM hashes and the native counters equal on the three games, with 0 interpreted 68000 and Z80 instructions on all of them (the counts of a run: 8,636,802 native 68000 and 3,726,673 Z80 on Final Fight). The vectors (51,340, all agree), `cps1_kabuki_selftest` (5 and 6 checks) and the debug guard pass (`RR_CPS1_VERIFY_GUARDS`, 6,000 frames of attract and 4,000 of the play route of the three games, `--snapshot-check`, 0 mismatch over about 794 million native steps, run on the earlier branch of the same 68000 code) pass.

**Stamps:** the CPS-1 and CPS-2 game stamps move (above); existing CPS exports are converted again to get the faster frame. Quick states unchanged (the
layout and the bytes of a state are the same, no key moves).

## Neo Geo: rollback and the host's F8 / F9 for everyone in a match (1.9.0)

**What changes.** A Neo Geo export answers a multiplayer session like the NES: the delay tier, the rollback tier (the console's frames
are run again on a corrected guess, five at most) and the host's F8 / F9 for everyone. Alone, nothing changes: the session code is
reached only when the converter starts the game with its pipes (`RETRORECOMP_NETPLAY_PIPE`).
- **The snapshot** (`rr_ng_snap_*`, `native/neogeo_state.c`): the same fields as the F8 state (both CPUs, work RAM, NVRAM and memory
  card, protection RAM, LSPC with its video RAM and palettes, YM2610, timers, RTC, pending interrupts, the 68000 slice, the YM and
  board latches, the LSPC pipeline, the frame index) in memory only, 225,417 bytes on NAM-1975 and 233,609 on KOF 2003 (PVC board),
  with no allocation and without the picture. A load keeps the fix-layer mask latch and the audio chain as they are, so a correction
  does not blink the edge band or cut the sound.
- **The digest** (`rr_ng_digest`): the three hashes the route traces already carry (68000 registers, the serialized hardware state with
  its latches, the Z80) and the frame index.
- **The clock of the match** (`session_begin`): the board's RTC starts from 1 January 2000 UTC on every seat, not from the PC's time.
- **The host's save for everyone** (session ABI 8, `session_save` and `session_save_put`): the image is "RNG1", the sizes of the MVS NVRAM and of the memory card, then both
  (67,596 bytes, the payload of the `.rrsave` file in memory). The host's travels to every seat before the boot digest, so a host whose NVRAM (bookkeeping, high
  scores) or memory card holds data and a blank guest start from the same machine; a guest writes nothing (`side_effects(false)`) and a size or header that is not
  this board's is refused (`refused: save`). Nobody writes a save file during a match, the host included (the kit holds `side_effects(false)` from SETUP to the end); when the
  match ends cleanly the kit calls `session_save_commit` on the host only: the in-memory NVRAM and card are written to the host's own `.rrsave`
  atomically (a temporary file, then a rename), the file it replaces kept as `.rrsave.bak`, with the same checks as the write at exit (an unchanged
  memory writes nothing; a file another copy changed is not overwritten). Proof: NAM-1975 with a real save (the card-save route's, 218 non-zero NVRAM
  bytes), two copies, rollback 5, F8 at 600, F9 at 1,500, restart at 2,200: PASS, one boot digest on both seats (different from the blank save's), only seat 1 holds the file; after the match the host's file is the final image (its NVRAM and card hashes are the ones the game logged
  from memory at the commit), `.bak` is byte for byte the previous file, no temporary file is left and the guests' folders hold nothing.
- **The host's values for everyone** (session ABI 6): the clock mode (the F5 boost: 24 MHz and 381 sprites, or standard) and the
  machine (MVS or AES) of the host's PC ride the room into every seat's SETUP as `clock=enhanced|standard` and `system=mvs|aes`
  (`session_options`, `session_option`), and F5 and F11 are refused (run-changing rows) for the match. The clock mode is applied
  in the game; a machine cannot be: MVS and AES boot different firmware, so a seat whose game runs the other one refuses the match
  naming `system` (the player switches with F11, which restarts the game, before the match).
- **The determinism probe:** `--snapshot-probe WARM RUN` on the game and `tools/neogeo_snapshot_probe.py` (save, run, load, run: every
  digest and the last snapshot byte for byte equal; a refused load changes nothing).

**What it does not change.** The code generated for the game, the F8 / F9 state of a game alone (`neogeo_state.c` keeps
`rr16_state_capture` and `rr16_state_restore` as they were), the 68000 and the Z80, the interpreter fallback counting.

**Hot path:** no. A frame does the same work when no session runs; the two records the fallback makes check one flag
(`rr_ng_feedback_off`) on the path that already runs the interpreter. The cost of a snapshot per frame has not been measured (timing
only with Arthur's word on a quiet PC).

**What moves:** the Neo Geo game stamp and the Neo Geo host stamp, besides what the multiplayer release moves for every machine; no
other console (nothing shared is edited). **Quick states:** unchanged. Evidence: the probe passes at four save points (300, 2,500,
3,001 and 4,700 frames) on NAM-1975 and KOF 2003; two copies on one PC, rollback tier 5, 30 ms latency and 10 ms jitter, the host's
save at frame 600 and load at 1,500: PASS on both games (NAM-1975: 307 and 498 rollbacks, KOF 2003: 340 and 425), digests equal on both
seats and, with `--save-digests` (NAM-1975), equal to a run without the save and load up to frame 1,499 and different after it.

## Neo Geo: the sprite scan resolved once per change of the sprite tables (1.9.0)

**What changes.** The line renderer of the Neo Geo walked the 381 sprites for every scanline, reading three tables and following the chain
bit, although a game rewrites those tables once a frame. The walk is now resolved once per change of the tables: the 381 decoded entries
and, for each of the 242 lines, the list of sprites that touch it (`native/neogeo_sprite_scan.h`, patched into the pinned `geo_lspc.c` by
`neogeo_build.py`, our patch). The tables are compared (3 KiB) at every line, so a write by any path (the data port, a state load, a rollback,
a reset) is seen without a hook; where they change again within three lines (a raster effect) the original walk runs, so a game that rewrites
them every line never pays more. The sprites reached, their order, their values and the 96 / 381 sprite limit are the same; the work per
sprite (tile map, palette, auto-animation, pixels) is not touched.

**Hot path:** yes, the per-line sprite pass (25 % of the headless engine in a sampling profile of Puzzle De Pon!).

**What moves:** the Neo Geo game stamp only (the new `neogeo_sprite_scan.h` and the patch step in `neogeo_build.py`, so the engine
identity of the conversion report changes: 90 files become 91); no other console, no host file. **Quick states:** unchanged, the key does not move
(the cache holds nothing that is saved: it is rebuilt from the tables, which a state load or a rollback rewrites and the next line sees).

**Identity proofs (CPU fidelity and picture, not hardware fidelity).**
- The board self-test (`tools/neogeo_board_selftest.py`, `native/neogeo_lspc_checks.c`) compares the scan with the pinned unpatched scalar
  renderer (`rr_ng_scalar_sprcalc`, generated from the untouched `geo_lspc.c`) over 96 random scenes of 14 consecutive lines each: chains, sizes
  up to 63, wraps of Y, both sprite limits (96 and 381), one word of the third table and a whole table rewritten between two lines, a size-33
  sprite, and a line past the list. Same sprites, same order, same values.
- `tools/ab_conversion.py` on Puzzle De Pon!, Metal Slug, Garou: Mark of the Wolves and Goal! Goal! Goal! (A = main 971df620, B = this
  change): the route image hashes of the conversion reports are identical on all four. The only differences listed are the engine identity
  (the new file) and the packed size, which follows from the code.
- A count on Metal Slug (a build with counters, 1,200 frames, not a timing): the tables change 6.5 times a frame, a list is built 0.5 times a
  frame and 96.5 % of the lines are served from it.

**Measured gain** (performance specialist, A/B interleaved, one core, host CPU time per frame, not latency; A = 971df620, B = 0a1e41d4):

| Game | engine A → B | loop A → B |
|---|---|---|
| Puzzle De Pon! | 1.6094 → 1.4486 ms, **-10.0 %** | 3.6731 → 3.4514 ms, **-6.0 %** |
| Metal Slug (attract) | 1.8099 → 1.7853 ms, -1.4 % | 3.3140 → 3.2679 ms, -1.4 % |

The gain follows how much of a frame the scan is: clear where there are few sprites to draw, within the noise on Metal Slug, whose frame is
dominated by drawing its sprites. No regression on either.

## Game Boy: rollback and the host's F8 / F9 for everyone (1.9.0)

Branch `spec/gb-rollback` (from `spec/multiplayer`). The Game Boy joins a session on the **rollback tier**, in input sharing (a handheld
plays "everyone" or "turns": `netplay_shared_only`), with the host's F8 / F9 for everyone, like the NES. Alone nothing changes: the session
code is reached only with the pipes, and the quick-state file of the runtime is not touched.

**What it adds.** `native/gb_machine_state.h` (appended to the runtime's `gbrt.c`, where the static core-state capture is): an in-memory
snapshot of the context (the quick-state file's core state: CPU, mapper registers, the MBC3 clock in cycles, DMA, HDMA, serial, LCD-off
bookkeeping), the five memory blocks, the cartridge RAM, the video unit's and the sound unit's own structs, and the five fields of the sound
unit's lazy scheduling. **A snapshot never synchronises the sound unit** (the quick-state file does), so taking one changes nothing of the
future. **One size for every game**: 343,696 bytes (the cartridge RAM counts at its largest, 128 KiB, a smaller one is padded), so that the
host kit can ask it when the session opens, before the guest registers its context. `rr_gb_snap_bound`, `rr_gb_snap_save` (0 on failure, no
allocation), `rr_gb_snap_load` (complete at once; refuses a wrong size, a damaged header, another ROM; the context is untouched).
`rr_gb_digest`: FNV-1a over named fields in a fixed byte order (CPU, mapper, clock, time, the sound unit's scheduling, DMA, HDMA, serial, the
memory blocks, the video unit by field, the sound unit by field in `audio.c`: `gameboy_hardware.adapt_audio_digest`), never a raw struct,
nothing of the pictures, the interpreter and performance counters or the host. The adapter (`rrhk_gb.inc`) adds the pad registers of the
platform layer and wires `snap_bound`, `snap_save`, `snap_load`, `digest`, `side_effects`, `session_begin`.

**In a session.** The kit's shared way for the machines whose guest owns the loop (session ABI 5) needs no hook of the Game Boy: a silent
frame is a frame the generated loop runs and ends at its next `rrhk_frame_done`. The adapter does the rest: a session's frame is one whole
machine frame (the smooth LCD slices of the loop are off in a session: `gb_platform_get_smooth_lcd_transitions`), the pads are the session's
words (fixed for the frame), nothing goes to the sound output and no picture is copied during a silent frame, and the cartridge RAM and
clock files are not written when `side_effects(false)` (a guest's whole session, silent frames: `write_persistence_transaction` is patched in
`gameboy_host.py`). The MBC3 clock runs on the session's clock (`session_begin`: 1 January 2000 UTC on every seat, the registers set from it,
no time stamp of the clock file or of this PC). Saves load as a game alone loads them and the boot digest refuses two seats whose cartridge
RAM differs, until the kit's transfer of the host's saves arrives.

**The host's save travels (session ABI 8).** `session_save` gives the host's cartridge RAM (its `.sav` file, read from the persistence folder
because the kit asks at HELLO, before the game has loaded anything; only the sizes a cartridge has), `session_save_put` takes it on a guest. The
guest's loop runs one frame before the session's SETUP, on its own save, so SETUP (`session_begin`, which is also called at every restart)
puts every seat back in **the state the game began in** (kept at the first slice, in a session only: the snapshot of the machine), then the
match's cartridge RAM (blank on every seat when the host has none), then the session's clock. A guest never reads or writes its own save
or clock file. The RTC counters are the session clock's, never the file's.

**The host's save is written back at a clean end.** Nobody writes a save file during a match (the kit holds the side effects off from SETUP to the end,
the host included). When the match ends cleanly the kit calls `session_save_commit` on the host: the in-memory cartridge RAM goes to the host's own `.sav`
through the runtime's atomic transaction (a staged file, then a replace), after the previous file was copied to `.bak` (no copy, no write). The clock
stays the session's and is never written; a guest writes nothing. **Proof** (19 November 2026, two copies of Super Mario Land 2, `--host-save`,
rollback tier, 3000 frames, save at 600, load at 1500, restart at 2200): the host's file after the match has the FNV-1a the game logged for the in-memory
image it wrote, its `.bak` is the planted file byte for byte, the host's file differs from it (the game rewrote the planted bytes, which are not a real
save), and the guests' folders hold no save, backup or temporary file.

**The link cable (branch `spec/gb-link`, from `spec/multiplayer`).** In a match whose seats each have a port (`rrhk_session_ports() >= 2`), the game runs
two consoles on a link cable: `native/gb_link.h` (runtime, appended after the machine state), the serial patches of `gameboy_runtime.py`
(`adapt_link_cable`: the end of a master transfer reads the other console's byte, `gb_run_cycles` runs the satellites in 256-cycle chunks; the
original body is kept as `rr_gb_run_cycles_one`, a console with no link goes through it unchanged; the generated init is registered so that
the satellite is made with it), and the adapter (one pad word per seat, this PC's seat shown and heard, snapshot and digest over both consoles).
**Game Boy game stamp and host stamp move** (no other machine); existing Game Boy exports must be converted again to play on a cable. The Game Boy profile sets `netplay_link_seats = 2` (the room's "Câble link" choice; the match is the SETUP flag `rrhk_session_link()`, the machine declares
`link_consoles = 2`). A match with
one console, and the game alone, are not changed. Test hooks of a headless run only (never read by an open window): `RETRO_RECOMP_GB_LINK`,
`RETRO_RECOMP_GB_LINK_VIEW`, `RETRO_RECOMP_GB_LINK_SCRIPT`, `RETRO_RECOMP_GB_LINK_LOG`. Proof: `tools/gameboy_link_selftest.py`,
`tools/gameboy_link_play.py` ([GAME_BOY.md](GAME_BOY.md#link-cable-in-multiplayer-190)).

**Proof.** `tools/gameboy_machine_selftest.py` + `native/gb_machine_checks.c`: three authored cartridges (MBC1 with RAM, MBC3 with a clock,
MBC5 on the colour hardware) in 420 random slices with random host writes between them (DMA, HDMA, sound, timer, serial, LCD, scroll,
mapper, memory), compared with an independent whole-state hash of the raw context: a run replayed from a snapshot gives the same digest,
the same whole-state hash and the same snapshot bytes after every step (2,055 steps replayed from two load points, on the same context and
on one allocated apart); a snapshot every step changes nothing of the run; the same bytes over any buffer; refusals leave the context as it
was; the digest moves with every group of fields and not with the pictures or the counters; snapshots were taken in the middle of an OAM DMA
(115), the DMA start-up (40), an HDMA (217), a timer reload (13), a serial transfer (253), a halted CPU, a switched-off screen and at a
finished frame (EI-pending: its own case). The same checks pass on four real cartridges read from the player's library, never copied
(Tetris, Super Mario Land 2, Link's Awakening, Pokemon Yellow: 4,420 snapshots compared each), through the interpreter.
**Two copies of a real game on one PC** (`tools/netplay_game_smoke.py`, input sharing "everyone", `--rollback 5 --latency 30 --jitter 10
--hold 4 --save-at 600 --load-at 1500`, 3000 frames, 17 November 2026): Tetris and Pokemon Yellow (MBC5 with battery RAM) PASS on the rollback
tier on both seats (Tetris: 260 and 426 corrections, deepest 5, 3,035 and 3,230 snapshots, equal boot digest and 50 equal digests, the save
and the load at the same frames); a delay-tier run and a rollback-tier run with the same pads and delay give the same digests; the same run
with `--save-at` / `--load-at` is equal to it before the load and different after (the load acts). Not measured: the cost of a snapshot on a
quiet PC (about 336 KB copied per frame), physical latency, a Linux run, a game with a clock.

**Stamps** (compared with `spec/multiplayer`, all 21 machines): only the Game Boy moves, its **game** stamp (the runtime part, the two
patches and the persistence patch; the multiplayer branch already moves every game stamp, so this adds no further reconversion) and its **host**
stamp (the adapter). Quick states: no key moves. The profile gets `netplay_session = True`.
## PC Engine / TurboGrafx-16: rollback and the host's F8 / F9 for everyone (1.9.0)

The PC Engine joins the multiplayer rollback tier at the level of the NES: its adapter gives the host kit an in-process snapshot, a digest and the side-effects switch ([PC_ENGINE.md](PC_ENGINE.md#multiplayer-rollback-and-the-hosts-f8--f9-for-everyone-17-november-2026)),
and its profile says `netplay_session`, with up to four seats through the multitap, which a session plugs in for every seat and whose players 3 and 4 are read inside `run_frame`; the host's Backup RAM travels to every seat, and the host writes it back once to its own file when a match ends cleanly (the previous file kept as `.bak`). **What moves:** the PC Engine game stamp (`native/pce_machine.cpp` and `.h`, the new `pce_machine_internal.hpp`, `pce_snapshot.cpp` and `.h`, `pce_main.c`,
`retrorecomp/pce_build.py` with its new files, `systems/pc_engine.py`) and the PC Engine host stamp (`adapters/rrhk_pce.c`); no other machine moves. A PC Engine export of the previous release is
converted again once, as every export is for the multiplayer release. **Quick states:** unchanged, and a session never reads or writes them. **Hot path:** none added to a solo game: the snapshot is reached only through the adapter's
pointers when the converter starts the game with its pipes; the only change a solo frame sees is one call that tells whether the player's record is on (it was a direct pointer). **Proof:** the probe of the snapshot on an authored card and the Street Fighter II
board, and Bomberman '93 in two copies on the rollback tier with a save and a load for everyone; nothing is timed.
**Alone, the multitap is plugged too:** solo pictures are unchanged on the panel (14 of 15 cards show the same pictures over 1,500 frames of the play walk; the fifteenth, Street Fighter II' CE, had its second fighter copy the first player), and two-player local play now works (pad II was a copy of pad I).

## NES: the Four Score, players 3 and 4 (multiplayer) (1.9.0)

On the multiplayer branch (`spec/nes-fourscore`, cut from `spec/multiplayer`). A NES game that reads the **Four Score** (the
adapter that gives two ports four controllers) now gets players 3 and 4, alone and in a session. **Machine:** each port's serial
register is 24 bits long instead of 8 (`nes_machine.py` `_four_score`, patching the engine's `hw_apu.c` in the staged copy only):
$4016 returns player 1's eight buttons, then player 3's, then the signature `00010000`; $4017 players 2 and 4 and `00100000`
(nesdev wiki, "Four Score"). A game built without it (`RR_NES_FOUR_SCORE 0`, every game but those in the catalogue) loads ones
behind the first byte, which is what the engine shifted in before: its reads are unchanged. The extra pads reach the machine as
controller ports 2 and 3 of `cyc_set_controller`, and the register is part of the saved APU (`RrFourScore`), so a quick state,
the in-process snapshot of the rollback tier and the digest carry it. **Adapter:** `rrhk_nes.c` reads players 3 and 4 inside
`run_frame`, not in `before_frame`, so a frame run again after a correction (silent, no `before_frame`) has the corrected words;
`players()` says 4 and the binding table has four rows only for those games. **Converter:** `nes_catalog.four_score_game` (NES 2.0
header, default expansion device 2, or the exact title of a game written for the adapter; never a Zapper game) sets
`RR_NES_FOUR_SCORE` in the project's CMake file; the report says `input_players` 4 and `four_score`; the NES profile has
`netplay_seats` 4 as a ceiling (`netplay_seats_ceiling`) and `lobby_check.players_in_report` reads the report's number, so the
lobby seats 4 for these games and 2 for every other. **Stamps:** the NES game stamp and host stamp move (every NES export is
converted again once, as for any NES engine change); **the NES quick-state key moves** (it hashes the staged `hw_apu.c`); an older
quick state is refused cleanly. No other machine moves. **Proof so far:** the ROM-free fixture `tools/nes_machine_selftest.py`
(authored cartridges, mappers 0 and 4, NTSC and PAL, 3 more checks than the two-player build): the 24 bits of both ports with the
four pads and the signatures, a new strobe, a read cut in the middle then saved and loaded (quick state and snapshot), the digest
seeing the pads of players 3 and 4; the build without the Four Score is unchanged (749 and 751 checks as before, plus its own). Not
proven: a Four Score game played on four seats (see the multiplayer notes of the same branch), the Famicom's own four-player adapter
(different wiring, not supported), and the catalogue's titles were not all checked against a dump.

## NES: the host's save travels in a session (1.9.0)

On the multiplayer branch (`spec/nes-session-save`, session ABI 8). `rrhk_nes.c` gives the kit `session_save` / `session_save_put`
over `rr_nes_session_save` (`nes_machine_state.inc`): one image of the cartridge's nonvolatile memory (region 0: battery RAM,
EEPROM) and the Datach's EEPROM (region 1), magic `RNS1`, the two lengths little endian, the two regions. A guest imports the
host's image before the boot digest, so every seat starts from the host's save; a wrong magic, length or size is refused and
changes nothing. A guest also writes **no save file**: `side_effects(false)` makes the program's end-of-game write return at once
(`rr_nes_saves_blocked`, the patched `cyc_save.inc`), where before a guest overwrote its own save file with the match's. Alone, a game
loads and saves as before. **Proof so far:** the ROM-free fixture (`tools/nes_machine_selftest.py`: a battery MMC1 cartridge, the size
query, a save over other bytes identical, a blank machine then the host's image gives the host's bytes and the same CPU, hardware and
memories as a machine that loaded that save before its power-on, wrong images refused, the ban on writing). With The Legend of Zelda
(MMC1, 32 KB of battery memory) on two seats, 300 frames, no seed anywhere: both boot digests equal and only the host's folder holds a
save file at the end (the guest writes none, though the same run changed the memory on both). **Not proven:** that a guest plays on the
host's save in a real match: `tools/netplay_game_smoke.py` does not carry the host's save to the other seats (only the room worker does),
so a run with a save on the host alone is refused there by the boot digest, as it would be without the feature; the same save on both
seats passes. The Datach's region 1 is checked by the layout only.

**Written back at a clean end (19 November 2026, `spec/nes-save-commit`, session hook `session_save_commit`).** The kit holds every
seat's side effects off during the match, the host's included; when the match ends cleanly it calls the hook on the host only, and
the program's host file (`cyc_host.c`, `nes_runtime.py`) writes the memory's save back atomically (the program's `save_write`: a
temporary file, then a rename), keeping the previous file as `<file>.bak`; a file already equal to the memory, or a blank memory with
no file yet, is left alone as at the end of a game played alone. A game with no cartridge save installs no hook. **Proof:** The
Legend of Zelda, two seats, `--host-save` with a raw 32 KB seed: PASS, equal boot digests and 25 equal digests, "the host's save was
written back", the host's `.sav` changed (8,154 bytes differ from the seed), its `.bak` is byte for byte the seed, and the guest's
folder holds no save file. Not compared: the written file against the machine's final memory by an independent reader (it is
`cyc_nvram_export` written by the existing `save_write`), the Datach's own file, a desync or a lost connection (no write by the kit's rule).

## NES: the APU's quiet cycles run together (1.9.0)

Performance pass (20 November 2026, `spec/nes-perf-apu`, cut from main `971df620`; the profile that led to it is in the lead's notes).
`apu_cycle()` ran once per CPU cycle, about 10 % (engine) to 13 % (with sound) of the samples of Metroid's frame, although on most
cycles nothing the CPU can see changes. The machine now counts those cycles (`rr_apu_pend`, `hw_machine.c`) and runs them together
(`native/nes_apu_batch.inc`, included in the staged `hw_apu.c`) up to the first cycle where something else can happen: a frame counter
step, the DMC timer, a delay (a `$4017` reset, a `$4015` DMC start, the controller shift), a DMA, a controller strobe, or the step of a
channel whose output is audible (length counter above 0). That cycle, and every one while such an event is pending, goes through
`apu_cycle()` itself. A register access, a state hash, a save, a state load and the sound read run the pending cycles first, and the
cycle after an access is a plain one, so the state at every access is the one the cycle-by-cycle machine has there. What is
computed at once is only what the cycles would have done without an event: counters and timers stepped by the number of cycles, the
steps of a silent pulse or triangle and the noise register, and the sound accumulator, whose floating-point additions keep the order of
the single cycles (the samples are bit for bit the same). A board with expansion sound (MMC5, VRC6, VRC7, Namco 163, Sunsoft 5B) keeps
the cycle by cycle path while its sound is on, as its level is read on every cycle.

**Checked, identical:** `tools/nes_ppu_selftest.py` runs the original machine and this one on the same authored activity and compares
them: its existing checks (hidden CPU, PPU, frame, bus, memory and APU hashes and the sound, four alignments, mappers 0 to 153, NTSC
and PAL) pass, and a new mode `apu` adds 28 scenarios of 14 runs each (1 to 40,000 cycles, channel and frame counter settings written
at random, `$4015` / `$4016` / `$4017` reads, `$4014` and `$4016` writes, a state hash taken at random) on mappers 0, 1, 4, 5, 69 and 85,
NTSC and PAL, Zapper on and off: the interrupt lines and the cycle count are hashed on **every** cycle (a DMA stall or an IRQ a cycle late
shows at once), the APU state, the sound and the machine at the end of each run. A mutant with the frame counter's horizon one cycle
too long is caught in the first scenario (positive control). On Metroid (USA), converted from this branch and from main: the per-frame
lines (CPU, memory, hardware state, picture, sound) and the whole PCM (5,750,444 bytes) are identical over 3,600 frames of the boot
and of the two input routes; a quick state saved at frame 1200 and loaded in a new process gives the same memory, CPU, cycle count,
hardware state and picture for the next 600 frames. **Not compared:** the sound after a quick-state load of that run (the state
carries the sound switch of the run that saved it: with the sound on, saving a state through this headless command line fails on main
as well, so only the ROM-free check covers a save and a load with the sound on), Metroid is one game on one board (the ROM-free
check covers the others), no timing here (the performance specialist measures).

**Stamps:** the NES **game** stamp moves (`nes_machine.py`, the new `nes_apu_batch.inc`, declared for `nes` only) and **the NES quick-state
key** (`nes_machine.prepare_machine` hashes the file; the saved layout is unchanged). The NES host stamp is unchanged.
## NES: the background tile of the deferred PPU runs in registers (1.9.0)

Performance pass (20 November 2026, `spec/nes-perf-tile`, cut from main `f5e889d0`). The deferred PPU clock (`native/nes_ppu_lazy.inc`)
runs a background tile of a visible line as eight pairs of dot and half dot (`rr_ppu_tile_pair`) on the global PPU; the compiler reloads
the fields after every store through a byte pointer, so the tiles were the largest share of a frame (28 to 38 % of the samples of Metroid's
frame in a sampling profile, not a speed figure). A tile with no sprite output now goes through `rr_ppu_tile_bg`: the fetch pipeline (the bus
address, the latch, the pattern address register, the planes), the shift registers, the colour pipeline and the scroll address are kept in
locals for the eight dots and written back once, and the values every pair sets and the next overwrites (the bus signals, the cleared
latches) are written once. Everything a pair does is done in the same order: the fields of the sprite evaluation stay in the PPU
(`eval_objects()` reads and writes them), the cartridge's A12 hook (MMC1) sees the address of every dot where it can react (a change of A12),
and the frame index gets the same pixels from the same colour pipeline. The nametable and CHR read is one function now,
`rr_ppu_fetch_at`, which the old path uses as well. The first tile of the odd frame's first line (the dropped dot), a tile while the PPU
open bus is decaying (its deadline counts dots) and a board that watches the bus other than the MMC1 keep the pairs. Tiles with a sprite
unit about to output are unchanged.

**Checked, identical:** `tools/nes_ppu_selftest.py` compares the original machine with this one on the same authored activity (hidden CPU,
PPU, frame, bus, memory and APU hashes and the sound, four alignments, mappers 0 to 153, NTSC and PAL, Zapper on and off): all pass. The harness fills the pattern memory with data (it was zeros, so a tile and a sprite fetched nothing different from byte to byte); with that data
it caught a first version of the tile that had dropped the status latches of `advance_dot()` (vblank set, the `$2002` clear, `overflow_late`): every
step now calls `advance_dot()` as the pairs do. A mutant of the attribute shift in the new tile is caught (positive control: the new path is exercised).
On Metroid (USA), converted from this branch and from main: the per-frame lines (CPU, memory, hardware state, picture, sound) and the whole PCM
(5,750,444 bytes) are identical over 3,600 frames of the boot and the two input routes; a quick state saved at frame 1200 and loaded in a new
process gives the same memory, CPU, cycle count, hardware state and picture for the next 600 frames. **Not compared:** the sound after a quick
state load (see the APU section: the headless command line refuses to save a state with the sound on, and a loaded state takes the sound
switch of the run that saved it), one game on one board (the ROM-free check covers the others), no timing here (the performance specialist measures).

**Stamps:** the NES **game** stamp moves (`nes_ppu_lazy.inc`) and **the NES quick-state key** (`prepare_machine` hashes the file; the saved
layout is unchanged). The NES host stamp is unchanged.

## NES: the sprite slots of the deferred PPU run in registers (1.9.0)

Performance pass (20 November 2026, `spec/nes-perf-slots`, stacked on the tile: it uses the tile's `rr_ppu_fetch_at`; on `spec/nes-perf-190` it is the third commit). The eight sprite slots of a visible line (dots 257 to 320: the dummy nametable fetches and the pattern fetches of the eight
objects) went through `rr_ppu_slot_pair` eight times each on the global PPU. They now go through `rr_ppu_slot_run`: the fetch pipeline (the
bus address, the latch, the pattern address register) and the colour pipeline in locals for the eight dots, written back once; the fields of
the sprite loading stay in the PPU (`par_context()` is called as it was, with the pattern address register put in the PPU for the call),
`advance_dot()` runs in every step, the A12 hook of an MMC1 sees the address of every dot where it can react, and a decaying open bus or a
board that watches the bus other than the MMC1 keep the pairs. `rr_ppu_slot_pair` stays as the reference for those cases.

**Checked, identical:** `tools/nes_ppu_selftest.py`, original machine against this one: all pass. Its random activity almost never had a
sprite in range (2,665 of its 2,800 checkpoints show only the empty secondary OAM), so it now has a **sprites mode**: OAM full of objects of
every kind (clusters of nine on a line, 8 x 8 and 8 x 16, both pattern tables, flips, priority, the left-column masks), the pattern memory
filled with data, frames run with no register access, the hidden PPU, the picture and the machine hashed every 331 cycles, 4 alignments x 12
settings x 420 checkpoints on mappers 0, 1, 2 and 4, NTSC and PAL, Zapper on and off. It is part of the public checks (`native/nes_ppu_checks.c`, run by `tools/nes_ppu_selftest.py`, both in the publication list). It passes for the tile and the slots together, and a
mutant of the horizontal flip test in a slot is caught (before the mode existed the same mutant was not: the harness did not reach the code).
On Metroid (USA), converted from this branch and from main: the per-frame lines (CPU, memory, hardware state, picture, sound) and the whole
PCM are identical over 3,600 frames of the boot and the two input routes, and a quick state saved at frame 1200 and loaded in a new process
gives the same memory, CPU, cycles, hardware state and picture for the next 600 frames. **Not compared:** the sound after a quick state load
(see the APU section), one game on one board for real games (the ROM-free check covers the others), no timing here (the performance
specialist measures).

**Stamps:** the NES game stamp and the NES quick-state key move with `nes_ppu_lazy.inc` (already moved by the tile; one file, one move); the
NES host stamp is unchanged.

## NES: the usual CPU cycle takes a short path (1.9.0)

Performance pass (20 November 2026, `spec/nes-perf-cycle`, on top of `spec/nes-perf-190`). `hw_cycle_start()` runs once per CPU cycle and was a function of
2,384 bytes (the ticks of four alignments, the PAL ticks, the DMA loop): every call paid its prologue (three registers saved) although the usual cycle
does very little. The usual cycle of an NTSC board on the deferred PPU clock, when its edges stay below the room the PPU may wait (`rr_ppu_due + 6 <
rr_ppu_room`, so that no flush can fall between them), now takes a short path: the three runs of edges of `run_ticks_1_to_11` become one count
(`5 + odd` edges) between the same two samples (the NMI input, the IRQ line), then the DMA test. A cycle that needs a flush, a DMA, a PAL board and
the eager clock take the whole loop, unchanged, which moved out of line (`hw_cycle_start_loop`, not inlined; entered after the ticks when the short
path found a DMA). In the compiled game the function now starts with no saved register on the short path and tail-jumps to the loop for the rest.

**Checked, identical:** `tools/nes_ppu_selftest.py`, all modes (the hidden-state checks, the APU runs and the sprites runs) pass on this branch, which
carries the three commits below it; a mutant of the edge count (4 for 5) is caught at once. On Metroid (USA), converted from this branch and from main:
the per-frame lines and the whole PCM are identical over 3,600 frames of the boot and the two input routes; a quick state saved at frame 1200 and
loaded in a new process gives the same memory, CPU, cycles, hardware state and picture for the next 600 frames. **Not compared:** the sound after a
quick-state load (see the APU section), one game on one board for real games, no timing here (the performance specialist measures).

**Stamps:** the NES **game** stamp moves (`nes_machine.py`, which stages the machine) and **the NES quick-state key** (the staged `hw_machine.c` is hashed); the saved layout and the NES host stamp are unchanged.
## NES: the sprite evaluation of a tile runs in registers (1.9.0)

Performance pass (20 November 2026, `spec/nes-perf-eval`, stacked on the slots). The tile of the deferred PPU (`rr_ppu_tile_bg`) already keeps the
background fetch and colour pipeline in locals; the sprite evaluation of the same eight dots (the secondary OAM clear of dots 1 to 64 and the
object evaluation of dots 65 to 256, `eval_objects`) still read and wrote the global PPU, so the compiler reloaded its fields at every dot. They
now sit in the tile's locals too: the OAM address, the secondary OAM address and its full flag and reset counter, the evaluation tick and its
three flags, the OAM buffer and its input, and the object row. `rr_eval_even` is `eval_objects(false)` on an even dot, statement for
statement, on those locals; the flags the rest of the PPU reads between dots (`overflow`, `next_has_s0`) are still written to the PPU at once,
and everything is written back after the eighth dot. The tile takes the pairs, as before, when the first line of an odd frame, a decaying open
bus, a board that watches the bus other than the MMC1, rendering that is not settled, or a corruption latch (`oamc_disabled_now`) is in play.

**Checked, identical:** `tools/nes_ppu_selftest.py`, original machine against this one (the random activity, the APU mode and the sprites
mode, which has the objects of every kind in range): all pass. Two mutants of `rr_eval_even` are caught by it (the overflow bug stepping by 4
instead of 5, and the sprite 0 flag tested at dot 68 instead of 66). On Metroid (USA), converted from this commit and from the one below it: the per-frame lines (CPU, memory, hardware state, picture, sound) and
the whole PCM are identical over 3,600 frames of the boot and the two input routes, and a quick state saved at frame 1200 and loaded in a new
process gives the same memory, CPU, cycles, hardware state and picture for the next 600 frames. **Not compared:** the sound after a quick state load (see the APU section), one game on one board for real games, no timing
here (the performance specialist measures).

**Stamps:** the NES game stamp and the NES quick-state key move with `nes_ppu_lazy.inc` (one file, one move with the tile and the slots); the
NES host stamp is unchanged.

## Mega Drive: the rollback tier and the host's F8 / F9 for everyone (1.9.0)

The Mega Drive leaves the delay tier: its adapter gives the in-process snapshot of `hostkit.h` (`snap_bound`, `snap_save`,
`snap_load`), so a session plays it on the rollback tier and the host's F8 / F9 save and load the match's state for everyone.
The snapshot is the whole state that decides later frames: the 68000, work RAM, the machine (VDP, bus, cartridge RAM, sound
CPU), the YM2612 and PSG with their undrained samples and timers, the queued sound events, the scheduler, the pads, the
cartridge chips and the gun. A frame can end with the 68000 suspended inside an instruction (a 68000-to-VRAM DMA, a bus wait),
with the sound CPU suspended in a read of the 68000's bus, or with a bus request not yet granted. A quick state refuses those
frame ends; the snapshot keeps them. It holds the two live continuations (the fibers' stacks, raw) and the statics those
instructions read when they resume, kept raw because nothing they point to moves in a process: fibers are now kept for the
whole run (a destroyed one is parked and reset in place when one of the same size is needed). Memory only, never written to a
file or sent; no allocation per call once the YM2612's two buffers exist. A silent frame (a rollback running frames already
heard again) gives the sound device nothing. All of it is added to the private runtime copies by
`retrorecomp/megadrive_rollback.py`; the files of the Mega Drive quick-state key are not touched, and a quick state keeps its
portable form. A build without step code (none of the current conversions) gives no snapshot and stays on the delay tier.
**Size:** `snap_bound` is 427,430 bytes; the largest save seen was 211,454 bytes (game fiber stack at most 1,844 bytes, sound
CPU's 1,288). Save and load times are not measured. **Proof** (17 November 2026, Streets of Rage 2, llvm build):
`tools/megadrive_rollback_selftest.py` (`native/md_rollback_checks.c`, linked with a game build's objects). First, an authored
program in work RAM with no game code: 224 rollbacks, each a save, eight frames with changing pads, a load and the same eight
frames, every frame's digest and sound identical and the snapshot after them the same. Of those, 153 at frame ends with the
68000 inside an instruction under DMA, 186 with the sound CPU suspended on the bus and 10 with a bus request pending. Seven
negative controls (a part from the later state: the game fiber, the bus scheduler, the glue, the interpreter, the sound CPU's
phase, the 68000, the RAM) are each noticed. A save over other bytes gives the same bytes; short buffers, wrong sizes and a
wrong header are refused. Second, the game itself: 1,800 frames from power-on, 434 rollbacks, all exact (128 with the 68000
inside an instruction, 242 with the sound CPU suspended). Two copies on one PC (`tools/netplay_game_smoke.py --frames 3000
--rollback 5 --latency 30 --jitter 10 --hold 4 --save-at 600 --load-at 1500`): PASS, both seats on the rollback tier (192 and
528 rollbacks, deepest 5), the save at frame 602 and the load at 1502 on both. With `--save-digests`, with and without the
save and load: 25 of 25 digests equal before the load, 0 of 25 after (the load acts). **Stamps:** the Mega Drive game, engine
and host stamps move (compared with `spec/multiplayer` 1f5b2340); no other machine's. **Existing exports:** a Mega Drive
game converted before stays on the delay tier until it is converted again (the multiplayer release converts every export
again anyway).

## Sony PlayStation: multiplayer, the digest and the host's settings (delay tier) (1.9.0)

On the multiplayer branch (`spec/psx-mp-digest`). The PlayStation's adapter gives the host kit a **digest** (`rr_psx_digest`:
CPU and GTE, RAM, scratchpad, sound RAM and the memory card in a fixed little-endian order, no VRAM), `side_effects` (a guest
records no runtime hint), `session_save` and `session_save_put` (session ABI 8: the host's memory card travels to every seat
before the boot digest; no seat writes a card file during the match; at a clean end the host's card is written back to its own
file through `session_save_commit`, atomically, the old file kept as `<card>.bak`; a restart carries the card as it is),
`session_begin` and `session_option` with four keys the host sets for everyone: `pgxp`, `pgxp_texture`, `cpu_resolution`
and, with PGXP On, `renderer`; their F3 rows are refused during a match. `rr_psx_session_values` (`session_options`, session ABI 6) gives the host's own values.
The profile answers a session (`netplay_session`); the sticks travel with the pads (session ABI 7). Alone, nothing changes: every
new path is reached only in a match (or by the headless `--match` and `--digests` of the evidence). What moves: the
PlayStation's game stamp (the profile, its runtime and Beetle's adaptation: `rr_psx_spu_ram`), so a PlayStation export is
converted again; the PlayStation's host stamp; one new catalogue string (« Not during a multiplayer game ») moves the host stamp
of every machine with the host kit, as the multiplayer line above already does. Quick states: unchanged. **Proof**:
[PLAYSTATION.md section 10](PLAYSTATION.md#10-multiplayer-the-digest-and-the-hosts-settings-190-delay-tier) (Ape
Escape: digests equal on the same run with PGXP Off and On, and between Windows and Linux; the settings that change the run
measured and pushed; two copies through the session on the delay tier PASS with the host's values). Physical latency is not
measured.

## Nintendo 64: multiplayer on the delay tier, and a change of resolution in play keeps the renderer's memory (1.9.0)

The Nintendo 64 gives the session what the delay tier needs. **Digest:** the machine's state as named fields folded as values in a
fixed order (`rr_n64_cpu_digest`: the VR4300's registers, PC and COP0 / COP1, the RSP's memory and registers, the RDP, MI / VI / AI
/ PI / RI / SI, PIF RAM, the whole RDRAM, then the save memory with the four paks), never the quick state's bytes (about a
kilobyte of the core's own block holds heap and code addresses that differ from run to run). **The host's saves travel to every
seat** (`session_save` / `session_save_put`, session ABI 8): the whole save memory, cartridge EEPROM, SRAM or flash and the four
controller paks (296,960 bytes), put in memory before the boot digest; **nobody writes a save during the match**, the host included (the kit's
`side_effects`), and **at a clean end the host writes its save back once** (`session_save_commit`: its saves.bin written
atomically, the previous file kept as saves.bin.bak). **The cartridge clock** (Animal Forest's) runs on the session's from `session_begin`, plus the emulated
seconds, the same date on every seat whatever its time zone; the core sets up its devices during the first frame, so the clock is
put back after it. **ParaLLEl-RDP records on the emulation thread** in a session even if asked otherwise (its own worker is not
deterministic). **The keyboard's Stick actions** read this PC's keys, so in a session every port's stick is the session's: the kit
folds them into the sticks this PC sends (`stick_actions`). The profile sets `netplay_session`, so the converter offers its games. The
host's restart is refused in a session (the Nintendo 64's restart starts the program again, which would end the match): the kit's
`session_no_restart` answers Shift+F1 and the pad's Restart combination with « Not during a multiplayer game » and asks nothing
of the other seats. The graphics rows stay per seat: they change the picture only. The blank controller paks needed nothing: the
core formats them before it seeds their serial generator, so their serials are zero on every run.

**The fix that comes with it, alone too:** a change of internal resolution (or supersampling) in play started ParaLLEl-RDP
again from scratch, so its hidden RDRAM, its TMEM, the count that seeds its dither noise and the last commands that set its
registers were lost: GoldenEye 007's RDRAM differed from the frame after the change (1,158 of 1,800 frames, 15 November gate
traces), and a seat changing its picture mid-match would have left the others. The renderer's memory now goes over to the new
renderer, as a quick state carries it. **Proof** (17 November 2026, Windows, RTX 3090, Quick conversions of Super Mario 64 and
GoldenEye 007, 3,600 frames of the main route, headless): two runs give the same 61 digests; inputs that differ from frame 1,500
give the same digests before and different ones after; another save memory changes the start digest; the resolution changed at
frame 1,800 leaves RDRAM, sound, CPU registers and PC equal to the run without it on every frame; a quick state resumed in a
fresh process gives the unbroken run's digests from its first frame on (the digest taken right after the load, before any frame,
differs: the delay tier never takes one there). **Two copies in a session on one PC** (`tools/netplay_game_smoke.py`, 30 ms
latency, 10 ms jitter, delay tier): Super Mario 64 and Mario Kart 64 with two seats over 1,800 frames, Mario Kart 64 with four seats
over 1,200 frames, every digest equal on every seat (`PASS`). **The sticks** (`--sticks`, Mario Kart 64, two seats, 1,800
frames): `PASS`, and against the same run without sticks (the same pad words: the same history) all 30 digests differ from frame
59 on: the sticks reach the machine, the same on both seats. **The host's save** (Mario Kart 64, four seats, 1,800 frames, the
host's real save from an earlier match, the guests' folders without one): `PASS`, every seat's boot digest the save's, no guest
writes a save file; without the transfer the same case was refused at boot (a Debian host's save against Windows guests, 19 November).
**The write-back:** after that match the host's saves.bin equals the final in-memory image (the checksum its game printed) and
saves.bin.bak the file it started from, the guests' folders hold no file; a host with no save (two seats, 3,000 frames) ends with
the save the game wrote during the match, and no backup.
Physical latency is not measured. **Stamps:** the Nintendo 64's game stamp (`n64_cpu.c`,
`n64_session.cpp`, `n64_player.c`) and host stamp (`rrhk_n64.inc`); Nintendo 64 quick states of 1.8.0 are refused cleanly (the
state key hashes the session sources).
## Super Nintendo: four players (Super Multitap) and the host's cartridge save in a session (1.9.0)

On the multiplayer branch, after the rollback of the section above. **Four players:** a game on the reviewed list of Super Multitap
games (`retrorecomp/snes_multitap.py`: the dump's SHA-256, the title, the pads the game uses, 3 or 4, and where the claim comes from;
Barkley Shut Up and Jam!, Capcom's Soccer Shootout, Secret of Mana, and the Super Bomberman series: Super Bomberman, 2, 4 in its English
translation and 5; Panic Bomber W and B-Daman are games of two players and stay off the list) gets a tap in console port 2 in a session of **three or
four seats** (`session_begin`, `rrhk_session_ports() >= 3`): seat 0 is port 1's pad and seats 1 to 4 are the tap's, the ones the game
does not use left unplugged; the adapter reads the pads 3 and 4 in `run_frame` (`rrhk_pad_word(2)` and `(3)`), never in
`before_frame`. The engine's tap is not transparent (every game reads its pads another way with it: a game of two pads ends in
another state), so a game that is not listed, and a listed game alone or in a room of two, plays as before. The profile says
`netplay_seats = 4` as a ceiling, the report of a game says `players 1 to N` (`qualification_scope.controls`, N from the list) and its
HELLO says the same. **The list is third-party data: the engine itself says no multitap title has been run, and no game was played
with that many pads here; it is a reviewed list, not a gameplay validation.** **The host's save:** `session_save` and
`session_save_put` give the board's battery RAM (the save RAM, the SA-1's BW-RAM, the Super FX's game pak RAM), so the host's cartridge
save travels to every seat for the match, in memory only. **Stamps:** the Super Nintendo game stamp (the list, the report, the header
define of a listed game) and host stamp (`snes_backend.c`, `rrhk_snes.c`, `snes_cpu/machine_checks.c`); the Super Nintendo quick-state key
moves again with `snes_backend.c` (already moving in the section above). Games that are not listed keep the same generated sources.
**Proof so far** (17 November 2026, one PC): `netplay_game_smoke.py --rollback 5 --seats 4 --save-at 600 --load-at 1500` on Barkley
Shut Up and Jam! and `--seats 3` on Secret of Mana: PASS, rollback tier on every seat, digests equal; Secret of Mana in a room of two:
PASS and its boot digest differs from the room of three (the tap is plugged from three seats only); `snes_machine_selftest.py --rom`
on Secret of Mana checks the save image out, back in and a wrong size refused (8 KiB). Super Bomberman 2 and Super Bomberman (USA), 4 seats, rollback with a save at 600, a load at 1500 and
a restart for everyone at 2200: PASS, the report says `players 1 to 4`. Not proven: the games' own use of four pads, a
host save that differs from a guest's.

## Super Nintendo, Mega Drive, PC Engine: the host's save written back at the end of a match (1.9.0)

Arthur's rule of 19 November 2026 (« Oui, réécris la carte de l'hôte à la fin »): nobody writes a save file during a match, the host included
(the host kit holds `side_effects(false)` on every seat from SETUP to the end), and at a **clean** end of the match (ended, the host closed the
room or quit its game; never after a desync, a refused boot or a lost connection) the kit calls the new hook `session_save_commit` on the host
only. **The Super Nintendo has it:** `rr_cart_save_commit` (new in `native/cart_save.c`, the file the three cartridge-save machines share)
writes the battery RAM as it is in memory to the host's own `.rrsram` once, atomically (a staged file, then a replace), after keeping the file
it replaces as `<file>.bak` (a staged copy, then a replace; the previous save, one step back); it answers false, and leaves the file that was
there untouched, when no file is open, or the previous file cannot be kept or the new one cannot be written. A board without a battery
leaves the hook empty (the kit lets the machine exit as alone). The Mega Drive and PC Engine adapters can call the same function with their
own file's words. **Stamps:** the Super Nintendo, Mega Drive and PC Engine game stamps (`native/cart_save.c`, `native/cart_save.h`) and host
stamps (`rrhk_snes.c`, `snes_backend.c`, `snes_battery.c`, `snes_cpu/machine_checks.c` for the Super Nintendo); a quick-state key that hashes
those files moves with them (no compatibility key is carried, as in every release since 1.6.5; battery saves are not concerned: the file format
is unchanged and a file written without the hook still loads). **Proof:** `tools/snes_machine_selftest.py` gains a cartridge with a 2 KiB
battery (type 2) and 27 checks: nothing is written with no file open; the first commit writes a file whose bytes are the memory and no `.bak`;
the second writes the new image and leaves a `.bak` equal to the first file; the next start reads what was committed back; a flush after the
commit writes nothing; a start with the file off commits nothing. A real game (Super Mario World, two seats, rollback tier, 1500 frames, 19 November 2026, one PC): without a file the host's folder
holds one after the match (the kit logs « the host's save was written back ») and the guest's none; with that file planted on the host
(and its bytes handed to the guest, as a room does) the match passes, the host's file is there after it and its `.bak` equals the file
planted. Super Mario World does not change its save on a title screen, so the file equals the planted one: the case of a memory that differs
from the file is the selftest's. Not proven: a match that really changes a save, two PCs, Linux.
## Windows packing: the call filter's last candidate (1.9.0)

**What was wrong.** A Windows game whose code leaves UPX no spare cto byte is packed with a shorter SizeOfCode (the call filter of 1.6.7,
`packing.call_filter_length`). The length it chose, `first - 1`, is always the end of the candidate that opens the interval where the cto value
is taken: that candidate (an E8 or E9, or the 8x of a 0F 8x) stands at length - 5. UPX's scan (`ctok.h`, `ic < size - 5`) stops at length - 6, so
it never saw the candidate and the value looked spare; the run-time stub (`arch/amd64/bxx.S`, which reads a candidate at p while p + 1 < length - 3,
so up to length - 5) does see it, finds the cto as its first operand byte and rewrites an operand the packer never filtered: the CALL or jump goes
elsewhere. `upx -t` and `upx -d` use the packer's bound, and a replay of a route that does not run that instruction cannot see it. Seen on Neo Geo
KOF 2003 (a crash in the multiplayer session's setup, 17 November 2026); checked on the four real exports of the maintainer that carry a
`call_filter` record, from three machines: KOF 2003 (cto 0x60), Sonic The Hedgehog 2 (Mega Drive, 0xb1), 2020 Super Baseball (Neo Geo, 0xbe)
and Dimahoo (CPS-2, 0x95): in all four the cto is the first operand byte of the candidate at length - 5. So it is not rare: **every export packed with a
shortened call filter carries one such site** (harmless while the instruction is never executed; a game that does run it crashes or misbehaves).

**What changes.** The model reads the stub's bound: a length is usable only if no value the packer may take as cto equals the first operand byte of the
candidate at length - 5. The search goes down from the top of every spare stretch (the limit, or the length before an interval) and moves to the next
stretch when the lengths of one fall into an interval of the same value. A packed file's real cto (`upx --fileinfo`, "filter 0x49/0x60") is checked
against the same window and the build is packed again one byte shorter if it hits (three times at most, then the game is published unpacked as built,
with the reason in the report). On the four real builds the length moves by one byte (for instance 1,398,064 to 1,398,063 bytes of KOF 2003), the file
size does not change and `upx -t` passes. Proof on the new code: KOF 2003 converted with a shortened filter (2,005,559 bytes) and the two-copy
rollback session smoke passes; Sonic 2 (Mega Drive), 2020 Super Baseball (Neo Geo) and Dimahoo (CPS-2) converted, their packed replay gate passes (those
builds needed no shortened filter this time). Linux is not touched (its ELF is packed without this filter).

**What moves:** the build stamp of every profile (`packing.py` is a build input: 21 profiles, no game and no host stamp, as
`tests/test_legacy_compat.py` checks for any packing change). Quick states unchanged. **Exports already delivered** with a `call_filter` record carry one
possibly corrupted call or jump; the multiplayer release converts every export again anyway.

## Mega Drive: four players with the Team Player, the 4 Way Play or the J-Cart (1.9.0)

A Mega Drive game made for three or four players gets players 3 and 4 through the adapter it was made for; the player plugs
nothing and chooses nothing (Arthur, 17 November 2026). `retrorecomp/megadrive_multitap.py` picks it per game and adds it to the
game's private bus copy:
- **The control ports** (the Team Player and the EA 4 Way Play, one adapter answering both protocols, as later Team Player units
  did, so a game that probes one then the other finds the one it wants). Chosen when the game declares the Team Player (a `4`
  in the header's I/O support at `$190`), when its code holds its own 4 Way Play probe (the instruction writing `$7C` to
  `$A10005`), or from the reviewed table `TEAM_PLAYER_DUMPS` for a Team Player game that declares nothing (Gauntlet IV).
- **The J-Cart** (Codemasters: two pad ports on the cartridge, at `$38FFFE` and `$3FFFFE`), from the reviewed table
  `JCART_DUMPS` of exact dumps (Pete Sampras Tennis, Sampras Tennis 96, Micro Machines 2, Military and Turbo Tournament 96,
  Super Skidmarks), since no header declares it.

Over a library of 997 Mega Drive dumps, 92 get an adapter (86 on the ports, 6 J-Cart); every other game keeps its two
ordinary pads, unchanged. Such a game has four players everywhere: its report says "players 1 to 4" (`input_players`,
`multitap`), the lobby seats four (`netplay_seats` 4, a ceiling the report and the game's HELLO set per game), alone the host
kit gives players 3 and 4 their own bindings, and in a session they are the session's port words 3 and 4, set inside
`run_frame` so a frame run again after a correction reads the same ones. The adapters' state is part of the rollback
snapshot; a quick state does not keep it (after a quick-state load the adapters start from idle and the game sets them again
on its next read). In a session (`session_begin`) the adapter on the control ports stays plugged only when the session has three
or four ports (`rrhk_session_ports`): two players play on two plain pads, as on a console without the adapter; the J-Cart is
the cartridge and stays. **The host's save** (session ABI 8): `session_save` / `session_save_put` give the cartridge's battery
SRAM or EEPROM, the bytes the game reads back (kept in the bus's save bytes for both), so every seat plays on the host's save,
in memory only; a guest writes none.

**Proof** (17 November 2026, llvm builds, no ROM in the repository): `tools/megadrive_rollback_selftest.py`, mode
`multitap`, drives the three protocols through the bus as a game does (the Team Player identified with TH alone, `3` then
`F`, then its handshake, the four pad types and every data nibble; the 4 Way Play's signature `$7C` and each pad selected
with both TH levels; the J-Cart's two pads at both addresses with both TH levels; an adapter's selection undone by a rollback
load). MAME 0.289 (no multitap attached) showed how the games probe: Columns III, Gauntlet IV and Mega Bomberman toggle TH
alone on both ports; Mega Bomberman first writes the 4 Way Play sequence `$43`, `$7C`, `$7F` to port B. Five games converted
(the internal reference comparison passes on each) and played by four copies on one PC, `tools/netplay_game_smoke.py
--seats 4 --frames 3000 --rollback 5 --latency 30 --jitter 10 --hold 4 --save-at 600 --load-at 1500`: PASS on the rollback
tier for all four seats, the match's save and load at the same frames on every seat, and each game's log says it reads
players 3 and 4 through its adapter: Team Player, Columns III (declared) and Gauntlet IV (from the table); 4 Way Play, General
Chaos and Mega Bomberman; J-Cart, Pete Sampras Tennis. With two seats Columns III passes too and its log shows no adapter
(unplugged below three ports); with four it identifies the Team Player. The host's save: NBA Jam (Team Player, a 256-byte
EEPROM), the host seat on a save file of known bytes and the guests on none (`--host-save`, `--save-image` its raw bytes):
PASS with four and with two seats, every seat starting from the same boot digest, which differs from the boot digest of the
same game without a save (the host's bytes reached every seat). Not proven: a game played to its four-player mode by hand, a Team
Player game expecting the adapter on port B, a fifth Team Player pad.

**Stamps:** the Mega Drive game, engine and host stamps move (`megadrive_multitap.py`, new; its hooks in `megadrive.py`,
`megadrive_cart.py`, `megadrive_rollback.py`; the adapter `rrhk_md.c`); `console16.py` (the report's player count) moves the game
stamps of the Super Nintendo, Neo Geo, CPS-1, CPS-2, PC Engine and PlayStation too, with no change to their games (the
multiplayer release converts every export again anyway). Quick-state keys: unchanged.

## Mega Drive, Super Nintendo, PC Engine: the host's save written back at a match's clean end (1.9.0)

The kit's rule of 19 November 2026 (Arthur: « Oui, réécris la carte de l'hôte à la fin »): nobody writes a save file during a match,
the host included, and when a match ends cleanly the host writes its save back once (`session_save_commit`). The cartridge save file
the three machines share (`native/cart_save.c`) gets that writer, `rr_cart_save_commit`: the memory as it is, at once (no quiet-time
pacing), atomically (a temporary file, then a rename), the file there before kept as `<file>.bak` and put back if the last rename
fails. The ordinary write is unchanged (the Super Nintendo's and the PC Engine's logs of `tools/cart_save_selftest.py` are equal to
those of the revision before, byte for byte). The Mega Drive uses it now (`rr_md_battery_commit`, `rrhk_md.c`); the Super Nintendo
and the PC Engine can call it from their adapters. The Mega Drive also no longer writes its save at exit while its side effects
are off (before, the exit's forced write ignored them: a guest that had its own file would have had the match written into it).
## Mega Drive: the host's save written back at a match's clean end (1.9.0)

The kit's rule of 19 November 2026 (Arthur: « Oui, réécris la carte de l'hôte à la fin »): nobody writes a save file during a match,
the host included, and when a match ends cleanly the host writes its save back once (`session_save_commit`). The Mega Drive calls
the shared writer of `native/cart_save.c` (`rr_cart_save_commit`, added for the Super Nintendo: the memory at once, atomically, the
file there before kept as `<file>.bak`) with its own identity words (`rr_md_battery_commit`, `rr16_md_session_save_commit`,
`rrhk_md.c`). The Mega Drive also no longer writes its save at exit while its side effects are off (before, the exit's forced write
ignored them: a guest that had its own file would have had the match written into it). At the end of a match each seat says its
save's size and FNV-1a on stderr, and the host also what it wrote back.

**Proof** (19 November 2026, Windows, llvm build, no ROM in the repository): `tools/cart_save_selftest.py` passes for the three
machines, with a new Mega Drive scenario (a commit with nothing open is refused and writes nothing; without a file before it writes
one and no backup; after the match changed the memory, the file is the memory at once and the backup is the previous file); the Super
Nintendo's and the PC Engine's logs equal those of `spec/multiplayer` 8b8477d4. Madden NFL 95 (4 Way Play, 8 KiB battery SRAM) on
Nintendo's and the PC Engine's logs equal those of `spec/multiplayer` 89a00c0e (their files are not touched). Madden NFL 95 (4 Way Play, 8 KiB battery SRAM) on
`tools/netplay_game_smoke.py`: two seats with no save anywhere, PASS, the host writes a file back at the end whose bytes equal the
memory every seat reports at the end (`[save]` lines), the guest writes nothing; then two seats on that file as the host's save
(`--host-save`, `--save-image`, `--save-at 600 --load-at 1500`): PASS, every seat on the same boot digest, the save changes during the
match, and at the end the host's file equals the final memory of both seats, its `.bak` equals the file planted before, and the
guest's folder holds no save. Four seats with no save pass too; four seats with the host's save did not start (every seat on the
same boot digest, then an exception in the smoke tool's link thread; reported to the multiplayer specialist). Not run: the two-PC run
with a real save.
guest's folder holds no save. The same with four seats on that file: PASS, the host's file equals the final memory of the four seats, its `.bak` equals the planted file, the guests write nothing. (Two earlier four-seat runs did not start, in the smoke tool's link thread; eight runs since, NBA Jam and Madden NFL 95, three and four seats, on the kit commits before and after the save rule and on this change, all pass.) Not run: the two-PC run with a real save.

## Every machine: F2 groups the players behind one Controls tile and gains a Display mode tile (1.9.0)

Arthur, 20 November 2026. F2's main page (titled **MENU**, a new text in the game languages) no longer lines up a keyboard
tile and a pad tile per player: it opens on one **Controls** tile (`RR_ICON_CONTROLS`, the menu's small keyboard behind its
small pad), then the machine's own page when it has one, Options, **Display mode**, and the tiles that followed before
(Graphics, Chat, the turns' tiles, Restart, Quit). `rrhk_menu.c`:

- **Controls** opens a sub-page titled CONTROLS with the players' tiles in lines of four, a player's keyboard then pad, two
  players a line (two players: one line; three: four and two, player 3 under player 1; four: two lines of four). Each tile
  opens the same page as before, with the same rules in a match; a page opened from it comes back to it. Esc, or the pad's
  B, comes back to the main page with Controls selected.
- **Display mode** is F4 (`rrhk_cycle_display`): each Enter moves to the next mode (window, pixel perfect, fit, stretched)
  at once and saves it as F4 and the options do; a failure to enter fullscreen leaves the mode as it was. The menu stays
  open; the tile's picture shows the current mode (`RR_ICON_DISPLAY_*`: a window, a picture with margins, the full height,
  the whole screen) and the line under the tiles reads « F4 Display: » and the mode. Each player's own in a match, as F4.
  The short notice is not shown over F2, whose line under the tiles names the mode instead.

**Proof:** the kit's capabilities self-test (a new script: the main page and its title, the sub-page and its title, a page
of player 2 and back to the sub-page, Esc and the pad's B back to the main page with Controls selected, four Enters on
Display mode through the four modes and back to the window, each saved; the existing scripts reach the players' pages
through the Controls tile). **Stamps:** no game stamp moves; the host stamp of the 21 profiles moves (every export is upgraded
once, rebuilt, none converted again). **Existing exports:** unchanged until that upgrade.

## Every machine: the Restart tile's icon redrawn, two arcs and their arrows (1.9.0)

The F2 tile **Restart the game** had a ring of one-cell steps that read as broken dashes, with a lumpy arrowhead (Arthur, 20
November 2026). `RR_ICON_RESTART` (`retro_menu.c`) is redrawn from geometry on its 30 x 18 grid: two quarters of a ring three
cells thick (from nine to twelve o'clock and from three to six, cut square), each ending in one arrowhead of the accent gold,
7 x 4 cells, axis-aligned so it stays a clean pixel triangle at every scale; the same gold and the same two tones as the other
tiles. Arthur chose this one among three variants (a single thick arc, the double arc, the arc with a play mark), each
captured in the real F2 menu at 1x, 2x and 3x beside the Quit, Pass and Give tiles. Only the picture changes: the tile, its
place, its text and what it does are those of before. **Stamps:** no game stamp moves; the host stamp of the 21 profiles moves
(every export is upgraded once, rebuilt, none converted again). **Existing exports:** unchanged until that upgrade.

## Every machine: a Restart the game tile in F2 (1.9.0)

[HOST_KIT.md](HOST_KIT.md#d32), D32. The F2 menu (`rrhk_menu.c`) gains a tile before Quit, **Restart the game** (`RR_ICON_RESTART`,
a new tile icon in `retro_menu.c`): it goes back to the game and asks the loop (`rrhk_hub_take_restart`, `rrhk_main.c`) for the
restart the pad's Restart combination does: the machine's `reset` alone, the host's restart of every seat in a multiplayer
session (`rrhk_session_restart`; the session pipe and its ABI do not change). A guest, and the Nintendo 64 in a session, have no
such tile. **Texts:** "Restart the game" in the eight locales, catalogue regenerated. **Proof:** the kit's capabilities
self-test (558 checks: the tile restarts once and goes back to the game; the graphics and options tiles are one step further
left; the host's « Change this option? » before a relaunch, ABI 9: No and Esc drop the key, Yes gives it back once). Two more
texts in the eight locales for that question. **Stamps:** no game stamp moves; the host stamp of the 21 profiles moves: every export is upgraded once (rebuilt), none
converted again. **Existing exports:** unchanged until that upgrade.

## Every machine: a Pause on a button of the restart combination waits for the combination (Master System: Start+Select) (1.9.0)

The Master System has no Start button, so its Pause is on the pad's Start; the restart combination is Start+Select (Back) held one
second. Pressing Start first opened the Pause menu before the combination was recognised. `rrhk_events.c`: a pad press of the host
Pause action that is a member of the restart combination, on player 1's pad (the one that owns the combination), now waits: it opens
or closes the Pause menu when the button is released or after 200 ms held, and is dropped if another button of the combination is
down by then, or already down at the press (`rrhk_restart_combo_state`, `rrhk_options.c`). A tap of Start still pauses at once, on
the release; Start+Select, in either order or together, never pauses and restarts after the second of holding, as on every machine.
The Game Gear (Pause on Select, the cartridge Start on Start) is the same. The other pads, the keyboard and the machines whose Pause is
not on a button of the combination (Game Boy: Guide) are unchanged. `tools/hostkit_capabilities/checks.c` drives it with a virtual
pad (tap, held, Start then Select, Select then Start, both together, released before the second) and fails on the former shell.
Host stamp of every profile with the host kit; no game stamp, quick states unchanged.

## Every machine: the pad's Options button opens the F2 tiles, Quit is their last tile (1.9.0)

[HOST_KIT.md](HOST_KIT.md#d31), D31. `game_options.h`: a seventh combination, **Options** (`RR_COMBO_OPTIONS`, last, so the stored
entries and capture ids of the six others do not move), the Guide button by default (`options_pad`; a preferences file of 1.8.0 has
no such entry and gets Guide), one button or a combination, F2 fixed on the keyboard page; the press that completes it on any pad
sets `menu_request`, and the kit opens or closes the F2 tiles (`rrhk_toggle_settings`), where the Guide button used to open the
options page itself. Its buttons are hidden from the game from that press until all are released (`menu_hold`,
`rrhk_options_hidden` in the kit's pad reading). A capture for Options equal to, inside or around another combination is refused
(and the other way round), as is one overlapping R3 + Select (`RR_CHAT_PAD`, the multiplayer chat's chord). The F2 menu
(`rrhk_menu.c`) gains a last tile, **Quit the game** (`RR_ICON_EXIT`, a new tile icon in `retro_menu.c`), which asks "Quit? No /
Yes" with No selected and comes back to the tiles on No or Esc; the options page loses its last row, Quit the game (D23, 1.7.6),
and `RRHK_KEY_QUIT` goes with it. Past two lines the tiles scroll, two lines at a time. **Texts:** three new entries in the eight
locales ("Press: open the menu", "F2: fixed key", "Kept for the chat (R3 + Select)"); "Options" and "Quit the game" were already
there. **Proof:** offscreen
captures of a fake console on the real shell (two players with a DIP page; one player at 160 x 144, the Game Boy's picture, at the
default scale and at 1x; four players: three lines of tiles), the kit's capabilities self-test (the Quit tile in place of the Quit
row; the graphics and options tiles before it), the players' self-test and the options self-test (Guide by default, a chord taken,
the chat's and Restart's refused, the held buttons hidden). **Stamps:** no game stamp moves; the host stamp of the 21
profiles moves (compared with `main` 36abf44b): every export is upgraded once (rebuilt), none converted again. **Existing
exports:** unchanged until that upgrade; an older preferences file keeps every binding and gets Guide for Options.

## Exports of 1.7.8 in 1.7.9

1.7.9 is the release after 1.7.8. This section is the index of its changes, one line per section below, with the stamps that section says move, computed for its own change on the tree of its branch.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Commodore Amiga 500 and 1200: play travels, the Amiga 1200 shares](#commodore-amiga-500-and-1200-play-travels-the-amiga-1200-shares-179) | **the Amiga and the Amiga 1200** (`amiga_conversion.py`, `amiga_knowledge.py`, `systems/amiga.py`, the new `a1200_knowledge.py`) | none | the Amiga and Amiga 1200 keys move (every input); the others are unchanged |
| [Mega Drive: shadow and highlight follow the chip](#mega-drive-shadow-and-highlight-follow-the-chip-179) | **the Mega Drive** (`megadrive_video.py`, `md_vdp_pixels.inc`) | none | the Mega Drive key moves (`md_vdp_pixels.inc`; older Mega Drive states refused cleanly, no compatibility key); the others are unchanged |
| [NES: a PAL NES 2.0 header is accepted](#nes-a-pal-nes-20-header-is-accepted-179) | **the Nintendo NES** (`nes_codegen.py`, `nes_machine.py`) | none | the key of a build made from LF files (every published release) does not move; a source checkout with CRLF files now gives that same key (it moved once, see the section) |
| [The converter: a welcome in the log panel and the developer's message](#the-converter-a-welcome-in-the-log-panel-and-the-developers-message-179) | none | none (window modules only) | unchanged |
| Time estimates in the window (RELEASE_NOTES 1.7.9) | none | none (window modules and `assets/conversion-times.json`, interface only) | unchanged |

## Commodore Amiga 500 and 1200: play travels, the Amiga 1200 shares (1.7.9)

On the owner's word of 16 November 2026 (« Je préfère que tu mettes en place directement le partage de chemin pour l'Amiga 500 et 1200. »; [COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md#commodore-amiga-1200-joins-the-base-and-play-travels-179-16-november-2026)).

- **What changes:** a conversion that passed puts into its shared record, beside its routes' instructions, the first instruction of each window of the player's F12 record that it made native, when it sits in the install (`amiga_conversion.promoted_record`; the report's `knowledge.promotion.play` counts it). The Amiga 1200 joins the experimental tier of the base (`SharedKnowledge`, module `retrorecomp/a1200_knowledge.py`, out of `DECLINED['path_sharing']`), and its record counts its Kickstart 3.x as 512 KiB at $F80000 (before, every Kickstart instruction of an A1200 stayed private); received Kickstart rows are split at the model's own window. The game itself, its routes and its checks are unchanged.
- **Stamps:** the game stamps of the Amiga 500 and of the Amiga 1200 (both convert through `amiga_conversion.py` and `amiga_knowledge.py`, and `systems/amiga.py` holds both profiles); `path_profiles.py` is not edited, so no other machine moves. No host or build stamp moves. An export of 1.7.8 is converted again in full on either machine; the player's own record of an install (`paths-record.json`) is read as before and gains rows.
- **A replay stopped from outside says so** (both Amigas): a player run that ends with an error code and no message of its own (on Windows, a process ended from the Task Manager or a converter closed) is reported with the frame it reached and as stopped from outside, not by the game (`amiga_conversion.replay_failure`; 1869, 16 November 2026).
- **Site:** the `a1200` limits must be on retro-recomp.com before the release, or an upload holding an A1200 game is refused whole.

## Mega Drive: shadow and highlight follow the chip (1.7.9)

From a player's report of 9 November 2026 (Puyo Puyo Tsuu, converted with 1.7.1: « the puyos are dark except when at the bottom or above another puyo »).

- **What changes:** in shadow/highlight mode, the pinned VDP shaded a pixel unless an opaque high-priority layer covered it. On the chip, a plane tile's priority bit lifts the shadow even where its pixel is transparent. The other three rules of the chip, also absent from the pinned VDP: an operator sprite pixel (palette 3, colour 14 or 15) is a sprite pixel that wins over later sprites and collides; a low-priority operator does nothing over an opaque high-priority plane pixel; sprite colours $0E, $1E and $2E are always at normal intensity. Outside shadow/highlight mode the picture is unchanged (operators exist only in that mode). The private VDP copy carries the rules, scalar and SSE2 (`megadrive_video.SHADE_NEW`, `native/md_vdp_pixels.inc`).
- **Checked:** `tools/megadrive_shadow_selftest.py` replays an authored grid of 256 cases (planes absent, transparent high, opaque low, opaque high, crossed with colours, colour 14 of each palette, operators of either priority, operators over and under another sprite) on the VDP as a game builds it, three ways (batched SSE2, batched scalar, unbatched scalar): all 256 match the rules; on the 1.7.8 VDP, 112 do not. The same grid as a small authored 68000 program, run in MAME 0.289 (`--rom`), gives the 256 values of the rules (MAME's 315-5313 and Genesis Plus GX agree on them). `megadrive_vdp_batch_selftest.py` (random lines, shadow/highlight on half of them) keeps scalar, batched and SSE2 equal. **Not checked:** Puyo Puyo Tsuu itself (no dump here); no game was played.
- **Stamps:** the Mega Drive game stamp (`3fd2b602140a` to `2b841c000d84`); no host or build stamp, no other machine. An export of 1.7.8 is converted again in full. The Mega Drive quick-state key moves because `md_vdp_pixels.inc` is one of its files; the state layout does not change, but no compatibility key is added: a quick state made before 1.7.9 is refused cleanly by the reconverted game. Cartridge saves are not touched.

## NES: a PAL NES 2.0 header is accepted (1.7.9)

Three players' reports (1.6.6 and 1.7.4: Super Mario Bros. 3, Mega Man 2 and Chip 'n Dale, European dumps) ended pass 1 with `[cyc] unsupported cartridge metadata for mapper 4 submapper 0` (mapper 1 for the others). The pinned `nes_cart_variant_supported` (nesrecomp `1b0c621`) refuses every NES 2.0 header whose timing field is not 0 (NTSC) or 2 (multi-region), so **every NES 2.0 dump that declares PAL (1) failed**, in the compiler and again in the runtime check. The converter models PAL itself (`RR_NES_PAL`); the refusal was a leftover of an engine that did not.

- **What changes:** the staged copy of `common/nes_cart.h` (the compiler's and the machine's) refuses only Dendy (3), as the engine's later revisions do (`nes_codegen.patched_cart_header`, a fail-closed replacement: it stops if the pinned line changes). The pin does not move. Dendy stays refused, with the converter's existing message.
- **Reproduced** with Super Mario Bros. 3 (USA) from the maintainer's library with its header rewritten in a scratch folder as NES 2.0 with timing 1 (PAL): the compiler of 1.7.8 stops with the message above; the corrected one generates the sources (tests: the four timings through the real compiler; the refusal is the only text that changes). The library holds no NES 2.0 dump of its own: the three reports are the only real ones.
- **Stamps:** the NES game stamp (`nes_codegen.py` and `nes_machine.py` are inputs). No host or build stamp moves. **Quick states:** the PAL header patch does not move `RR_NES_STATE_ABI` (the header is hashed as the engine wrote it; no saved structure changes; a test pins this). See the next point for the key. **Existing exports:** an NTSC or iNES export is converted again at its next conversion with identical code; nothing played changes.
- **The state key no longer depends on line ends** (16 November 2026, with Arthur's word). `prepare_machine` hashed eight native files (`retro_nes.h`, `nes_machine_state.inc`, `nes_mapper_state.inc`, `nes_state.c`, `nes_ppu_fast.inc`, `nes_ppu_lazy.inc`, `nes_sprite_extra.inc`, `nes_sprite_shift.h`) and appended `nes_ram.inc` to the staged mapper source as raw bytes, while the engine's own files were already hashed with `\r\n` read as `\n`. A source checkout with CRLF files (Windows with `autocrlf`) therefore gave another `RR_NES_STATE_ABI` than an LF one on the same commit (`3d647ca1…` against `e8c2939c…`). The files in question were stale CRLF copies in the maintainer's main checkout (checked out before the `eol=lf` rules; the index holds LF); they were rewritten from the index and `tests/test_stamp_inputs.py` now refuses a CRLF stamp input, and this normalisation stays as a second guard. Now the key names the text. **What moves:** only the key of a CRLF source checkout, once: quick states written by an export converted from such a tree are refused cleanly, like at any key change. **What does not:** a build made from LF files, which is what every published release bundles (the canonical source audit of 1.7.8 lists `native/nes_state.c` at 4,065 bytes, the LF size), keeps its key; so do the states of its games. A test builds the machine from an LF and a CRLF copy of the native files and requires one key; it fails when the normalisation is removed.
- **Not covered:** Dendy dumps (no Dendy timing in the converter); NES 2.0 variants the engine lists as unsupported for other reasons (the check names them the same way).

## The converter: a welcome in the log panel and the developer's message (1.7.9)

`retrorecomp/gui_welcome.py` and `retrorecomp/announcement.py`: the log panel shows an English ASCII welcome until a real line
is written, then the site's message to every player (`GET /api/v1/announcement`, `{"active", "message", "updated_utc"}`, read
at start while the start-up check is on), or « Not connected to the Internet. » when the site cannot be reached. Two new
interface modules and one changed hint in the eight languages (`assets/locales/` is outside the stamps); the window's single
side margin (`gui_common.EDGE`, 12 px, with the status bar's marks in the corners), the Knowledge button's picture
(`gui_drawing.py`) and the leaderboard's crown room (`gui_leaderboard.py`) are window code too.
**Stamps:** none (game, host and build stamps of the 21 profiles checked identical to `main`). **Existing exports:** unchanged.

## Exports of 1.7.7 in 1.7.8

1.7.8 is the release after 1.7.7. This section is the index of its changes, one line per section below, with the stamps that section says move, computed for its own change on the tree of its branch.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Commodore Amiga 1200: supported](#commodore-amiga-1200-supported-178) | **the Amiga and the Amiga 1200** (`retrorecomp/systems/amiga.py`) | none | refused (every build's are) |
| [Builds: the converter's own tools only, Release everywhere](#builds-the-converters-own-tools-only-release-everywhere-178) | **the Atari ST, the Game Boy Advance and the Nintendo 64** (`atarist_conversion.py`, `gba_build.py`, `gba_player.py`, `n64_conversion.py`) | **the build stamp of every profile** (`retrorecomp/toolchain.py`) | the Amiga, Atari ST and Nintendo 64 keys move (every input); the others are unchanged |
| [The converter: a window for missing box art](#the-converter-a-window-for-missing-box-art-178) | none | none (window modules only) | unchanged |
| [Find firmware in a folder: short paths](#find-firmware-in-a-folder-short-paths-178) | none | none (window module only) | unchanged |

## Commodore Amiga 1200: supported (1.7.8)

The Amiga 1200 leaves the experimental status on the owner's play test of eight installs, 16 November 2026 (G14; [AMIGA.md](AMIGA.md#leaving-the-experimental-status-16-november-2026)).

- **What changes:** the profile's status is `supported`, its Linux witness is declared (`linux = 'witnessed'`), its paths stay out of the sharing for now (`DECLINED['path_sharing']`, the owner's word, pending a measure); the Options note loses "experimental" (English and French; the six other languages never said it); the README marks it as running on an emulator core, as the Amiga 500. The machine, its conversion and the game are unchanged.
- **Stamps:** the game stamp of the Amiga 1200 **and of the Amiga 500**: `retrorecomp/systems/amiga.py` holds both profiles and is a game input of both, hashed as a whole, so the status line moves both. No host or build stamp moves (the interface strings are not stamp inputs). An export of 1.7.7 is converted again in full on either machine.

## Builds: the converter's own tools only, Release everywhere (1.7.8)

GitHub issue 1 (16 November 2026): a player with Visual Studio installed and without the portable tools had every Game Boy Advance
conversion stop with « The Game Boy Advance recompiler was not built ». The converter had picked Visual Studio by itself; its
multi-configuration build made a Debug program in `Debug/` while `platforms.build_executable` looks in `Release/`.

- **What changes:** `toolchain.select()` returns the portable tools, or Visual Studio only when `RETRO_RECOMP_TOOLCHAIN=msvc` asks for
  it; an installed Visual Studio is never picked by itself, so the window offers the download instead (the owner's rule: nobody needs
  Visual Studio). The failed-download message no longer suggests installing Visual Studio (its string is gone in the eight
  languages). The Game Boy Advance (recompiler, probe host, player), the Atari ST and the Nintendo 64 pass `--config Release` like
  every other machine; `tests/test_build_config.py` scans every `cmake --build` of the converter. The CI's Windows runner asks for
  Visual Studio by name.
- **Stamps:** the game stamps of the Atari ST, the Game Boy Advance and the Nintendo 64 (their build modules); the build stamp of
  every profile (`toolchain.py`). With the portable tools the programs built are the same: the option is ignored by Ninja.
- **Existing exports:** Atari ST, Game Boy Advance and Nintendo 64 exports are converted again once (the owner's word: « c'est pas
  grave si ça doit être reconverti »); every other export is upgraded (recompiled, checked again on its quick routes).

## The converter: a window for missing box art (1.7.8)

`retrorecomp/gui_covers.py`: with the option on (a window preference, on by default), a queue game that ends without box art joins
one window where the player drops or chooses an image; it becomes the game card's cover and reaches the export through the Compiled
Games reconversion, whose game part is unchanged, so only the shell is rebuilt. The queue's « Choose box art… » and the Compiled
Games card and right-click open the same window. **Stamps:** none (window modules). **Existing exports:** unchanged.

## Find firmware in a folder: short paths (1.7.8)

The already-set comparison resolves both paths, so a value in its Windows 8.3 form (`PROGRA~1`) is the same file. **Stamps:** none.

## Exports of 1.7.6 in 1.7.7

1.7.7 is the release after 1.7.6 (in preparation). This section is the index of its changes, one line per section below, with the stamps that section says move, computed for its own change on the tree of its branch.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Every machine: no crash when a machine has no picture yet](#every-machine-no-crash-when-a-machine-has-no-picture-yet-177) | none | **the host stamp of all 21 profiles** (`rrhk_video.c`, `hostkit/hostkit.h`) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Every machine: Sync to display (Auto / Locked / Free / Variable refresh)](#every-machine-sync-to-display-auto--locked--free--variable-refresh-177) | none | **the host stamp of all 21 profiles** (the shell, `hostkit/hostkit.h`, `audio_cushion.h`, `audio_output.inc`, `retro_menu.c` and `.h`, `runtime_catalog.inc`, the locale files, `rrhk_sms.c`, `rrhk_msx.inc`) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Mega Drive: its sound follows a game locked to the display](#mega-drive-its-sound-follows-a-game-locked-to-the-display-177) | none | the Mega Drive's host stamp (`retrorecomp/megadrive_audio.py`, `hostkit/adapters/rrhk_md.c`) | none |
| [Commodore Amiga: an AGA dual playfield with a priority above 4 is drawn](#commodore-amiga-an-aga-dual-playfield-with-a-priority-above-4-is-drawn-177) | the Amiga and the Amiga 1200 | none | refused (every build's are) |
| [Commodore Amiga: the weave of interlaced screens follows the motion](#commodore-amiga-the-weave-of-interlaced-screens-follows-the-motion-177) | the Amiga and the Amiga 1200 | none | `RRAMIGA-STATE-7` (refused) |
| [Commodore Amiga: a LoadSeg list keeps the sizes AmigaDOS stores](#commodore-amiga-a-loadseg-list-keeps-the-sizes-amigados-stores-177) | the Amiga and the Amiga 1200 (`rr_resload.c`) | none | refused (every build's are) |
| [Commodore Amiga 1200: the display's speed shortcuts under AGA](#commodore-amiga-1200-the-displays-speed-shortcuts-under-aga-177) | the Amiga and the Amiga 1200 (the adaptation's digest) | none | refused (every build's are) |
| [Sony PlayStation: anti-aliasing and texture filtering](#sony-playstation-anti-aliasing-and-texture-filtering-177) | the PlayStation's (`psx_main.c`, `psx_session.c`: a session opened again keeps its options) | the PlayStation's host stamp (`rrhk_psx.c`) and the host stamp of every profile (`runtime_catalog.inc`, the locales: five new strings) | none |
| [Sony PlayStation: geometry precision (PGXP)](#sony-playstation-geometry-precision-pgxp-177) | none | the PlayStation's host stamp (`rrhk_psx.c`) and the host stamp of every profile (`runtime_catalog.inc`, the locales: two new strings) | none |
| [Sony PlayStation: the graphics card draws the picture](#sony-playstation-the-graphics-card-draws-the-picture-177) | the PlayStation (`psx_main.c`, `psx_session.h`, `psx_build.py`, the shared Vulkan side compiled in) and the Nintendo 64 (the shared Vulkan side gains its closing functions) | the PlayStation's (`psx_session.c`, `rrhk_psx.c`), and the host stamp of all 20 profiles (`runtime_catalog.inc` and the locales: five new strings) | none (a state loads with either renderer) |
| [Sony PlayStation: the trace records the VRAM (format 2)](#sony-playstation-the-trace-records-the-vram-format-2-177) | the PlayStation (`psx_session.c`, `psx_session.h`, `psx_main.c`, `psx_conversion.py`) | the PlayStation's host stamp (`psx_session.c`) | none |
| [Nintendo 64 and PlayStation: one Vulkan frontend](#nintendo-64-and-playstation-one-vulkan-frontend-177) | the Nintendo 64 (`n64_session.cpp`, `CMakeLists.txt`, the new `native/libretro_vulkan_host.c` and `.h`), the PlayStation (the same two files, not yet compiled into its games) | none | **Nintendo 64 states of 1.7.6 are refused** (the state key hashes the session and the shared files) |
| [Sony PlayStation: the Vulkan renderer compiled in, not yet used](#sony-playstation-the-vulkan-renderer-compiled-in-not-yet-used-177) | the PlayStation (the prepared Beetle tree: its sources, defines, include folders and the Vulkan headers) | the PlayStation's host stamp (`psx_session.c`) | PlayStation states of 1.7.6 refused (another build: the state key holds the prepared tree's digest) |
| [Commodore Amiga: the Kickstart a slave's code asks for](#commodore-amiga-the-kickstart-a-slaves-code-asks-for-177) | the Amiga and the Amiga 1200 (`amiga_kickstart.py`) | none | none |
| [Commodore Amiga: resload_Decrunch unpacks the Imploder](#commodore-amiga-resload_decrunch-unpacks-the-imploder-177) | the Amiga and the Amiga 1200 (`rr_decrunch.c`, `rr_decrunch.h`) | none | refused (every build's are) |
| [Commodore Amiga 1200: a player's record walked with the 68EC020's lengths](#commodore-amiga-1200-a-players-record-walked-with-the-68ec020s-lengths-177) | the Amiga, the Amiga 1200 and the Atari ST (`amiga_conversion.py`, `m68k_record_walk.py`) | none | none |
| « Find firmware in a folder… » in Options › Consoles ([INSTALLING.md](INSTALLING.md#finding-firmware-in-a-folder); no section of this page; merge `246103b7`) | none | none (`firmware_search.py` and `gui_firmware.py` are interface modules, outside the stamps) | none |
| The converter's console menu: short labels, a field and a list as wide as their longest entry (no section of this page; merge `b318698e`) | none | none (`console_menu.py` is an interface module, outside the stamps) | none |
| The Amiga 1200's 68EC020 against an independent model (G10, [QUALIFICATION.md](QUALIFICATION.md#commodore-amiga-1200-evidence-behind-its-column-15-november-2026); no section of this page; commit `1f9c582a`) | none | none (`m68020_vector_checks.cpp` is a check, outside the stamps) | none |
| [Commodore Amiga: no battery clock](#commodore-amiga-no-battery-clock-177) | the Amiga and the Amiga 1200 (`amiga_session.cpp`) | none | refused (every build's are) |

## Every machine: Sync to display (Auto / Locked / Free / Variable refresh) (1.7.7)

On the owner's question of 15 November 2026 about vsync (« j'ai un petit écran 4:3 qui est en 60 Hz, et j'ai l'impression que
c'est plus visible là »), his go (« Oui, lance-le », then « Version complète »), FreeSync on his 144 Hz screen and « faut que ça
soit géré pour Linux aussi ». The study is `vsync-study-177` (private notes).

* **What changes for players.** The options page has a new row, **Sync to display**, kept per machine
  (`[<Console>.Video] sync`), default **Auto**: a game whose rate is within 1 % of the screen's measured refresh is locked to
  it (each frame shown for exactly one refresh, no more hitch every few seconds), running at the screen's rate (60.00 Hz
  instead of 59.92, +0.13 %) with its sound resampled by the same fraction; otherwise it runs as in 1.7.6. **Locked** goes up
  to 3 %, **Free** is the game's own clock with vsync off (on Linux too, where 1.7.6 always asked vsync), **Variable
  refresh** is for FreeSync / G-Sync / HDMI VRR screens (on Windows the Direct3D 12 renderer, from the next start). See
  [CONTROLS.md](CONTROLS.md#sync-to-display-177) and [HOST_KIT.md](HOST_KIT.md#d30) (D30).
* **What it is not.** No latency figure: the lock aligns frames to the refresh and adds no wait over Windows' composed present;
  physical latency stays unmeasured. Variable refresh cannot be detected (DXGI reports tearing support, not FreeSync): the
  player chooses it.
* **Never locked**: the conversion's hidden-window checks (their runs and stamps are unchanged), `SDL_RENDER_VSYNC` set, the
  menus, pause, fast forward and other speeds. An own-audio machine without the `audio_ratio` hook stays free and says so.
* **Stamps.** The host stamp of all 21 profiles moves; no game or build stamp. The quick-state keys of the Nintendo 64, the
  Amiga and the Atari ST move (they hash every input); the Mega Drive and Super Nintendo keys hash no host file and do not.
* **Checks.** `tools/hostkit_capabilities_selftest.py` run 15: Auto and Locked's decision for given rates (60 Hz with 59.92,
  60.10 and 59.73 Hz; the Neo Geo's 59.19 Hz beyond Auto and within Locked; PAL on 60 Hz and 144 Hz screens never locked),
  the sound factor's bounds, a ten-minute closed loop (also with the refresh measured 0.1 % off), then the real loop with a
  stand-in refresh: the row's four values and their preference, locked in play only (free in a menu and at max speed), the
  notice. `tools/audio_selftest.py`: the Master System / MSX converter locked for a simulated minute, nothing trimmed and no
  underrun, against a control without the factor that trims. Both also pass on Linux (Debian, headless). An offscreen gallery
  (hidden window) shows the four filters and the menus identical pixel for pixel on Direct3D 11 and Direct3D 12. Not
  checkable without a screen: the smoothness itself, judged by the owner on his 60 Hz and 144 Hz screens.

## Mega Drive: its sound follows a game locked to the display (1.7.7)

With « Sync to display » ([HOST_KIT.md](HOST_KIT.md), decision D30), a game Locked to the screen runs at the screen's rate (Sonic 2 at
60.00 Hz instead of 59.92, +0.13 %): the machine makes its sound that much faster while the device still plays it at its own rate. The kit
tells the machine the factor (`RrhkMachine.audio_ratio`, base = machine Hz / refresh Hz, exactly 1.0 when not locked, in menus, pause,
fast forward or a speed other than 100 %); the Mega Drive adapter hands it to the engine's bridge (`rr_md_audio_base`, written by
`retrorecomp/megadrive_audio.py`), which uses it as a feed-forward on its resampling step: each output frame consumes 1/base source
frames. The bridge's own fill controller (the pinned one: P on the fill error, low-pass, slew, +/-0.5 %) keeps correcting the rest, so the
kit's `rr_drc_ratio` is not stacked on it. The value is set from the producer side under the device lock, nothing is allocated in the
callback, a device opened again keeps it, and at 1.0 the pinned step runs alone.

- **Checked** (`tools/megadrive_audio_bridge_selftest.py` and its new `native/md_audio_locked_checks.c`, a development check outside the stamps, portable toolchain): at 1.0 the PCM and loop choices equal the pinned bridge's,
  hashes unchanged (`c4a3f668...`, steady `e467be96...`); a locked mode runs 300 simulated seconds: with the feed-forward the fill stays at
  25.93 ms for base 0.99871 and 1.003, as at 1.0 (the controller alone would hold it 0.7 ms high or 4.7 ms low), with no stretch, underrun or
  overflow. Sonic 2 converted on this tree: its routes run no interpreter and match the reference, the compressed copy too.
- **Not checked here:** a real locked run needs a window on a real screen (the kit's test runs and the dummy video driver do not lock); it
  is Arthur's eyes test on Sonic 2, where `md_audio_stretch_events` of the timing report and the stderr line « sync to display: ... locked »
  say whether it held. Physical latency stays unmeasured.
- **Stamps:** the Mega Drive's host stamp only (`megadrive_audio.py`, a host module, and `hostkit/adapters/rrhk_md.c`); no game stamp,
  nothing a game runs changes; no quick-state key moves (the locked check is a new file outside the stamps, so the key, which hashes the
  game-role native files, is not touched).

## Every machine: no crash when a machine has no picture yet (1.7.7)

Found by the PlayStation specialist on 15 November 2026: switching the PlayStation's renderer in F3 reopened its session, which
had no picture until its next frame, and the menu holds the machine; with the xBR or Scale2x filter the game closed (access
violation), because both read the picture themselves. Sharp pixels and scanlines survived (SDL refuses a NULL upload).

* **The kit** (`rrhk_video.c`, [HOST_KIT.md](HOST_KIT.md), Pictures): when `pixels()` returns NULL or the visible size is 0 x 0,
  the game's area is black under every filter and nothing is read; the picture comes back with the machine's next one. Any machine whose picture is missing
  for a moment (a session reopened, a Restart under a menu) is covered; the PlayStation's session also never returns NULL now
  (its own branch).
* **Stamps.** The host stamp of all 21 profiles moves (`rrhk_video.c`, `hostkit/hostkit.h`, a comment). No game or build
  stamp. The quick-state keys of the Nintendo 64, the Amiga and the Atari ST move (they hash every input); no other.
* **Checks.** `tools/hostkit_capabilities_selftest.py`, run 14: a machine with no picture (NULL, then 0 x 0) under each of the four
  filters, on a console (F3 cycles) and on the machine whose picture grows (the F3 page): a black game area, no crash, then the picture
  again. Without the change the same run ends in an access violation (exit 0xC0000005).

## Commodore Amiga: an AGA dual playfield with a priority above 4 is drawn (1.7.7)

In dual-playfield mode, OCS and ECS Denise draw a playfield transparent when its priority in `BPLCON2` is above 4. vAmiga applied
that on every chipset; AGA's Lisa draws the playfield. An Amiga 1200 game that writes 7 to both priorities (Pinball Illusions'
title, `BPLCON2` `$003F`, eight planes) showed colour 0 on every pixel: a black screen with the music playing. The adapted Core now
keeps the rule for OCS and ECS only; where the playfield stands among the sprites is unchanged.

- **What changes:** the picture of an AGA dual-playfield line whose priority is above 4, nothing else. On Pinball Illusions, 5,600
  frames before and after: sound, memory and CPU equal on every frame, pictures different from the title's first frame on. The Amiga
  500 is not concerned (the rule stays as it was for OCS and ECS).
- **Where:** a new module, `retrorecomp/amiga_vamiga_display.py`, holds the picture-only changes to the adapted vAmiga Core. It is
  not one of the generator's sources (`amiga_knowledge.GENERATOR_SOURCES`): a change that only decides a pixel's colour cannot be
  noticed by a path, so `GENERATOR_REVISION` stays 2 and the qualified paths stay qualified. `tests/test_amiga_vamiga_display.py`
  limits the module to the listed functions of Denise. `amiga_vamiga.py` is unchanged.
- **Stamps:** the game stamp of the Amiga and of the Amiga 1200 (the new module, and the adaptation's digest in the build's
  identity). Their exports of 1.7.6 are converted again in full on the first batch; no other machine moves. Quick states of an
  earlier build are refused, as every build's are.
- **Upstream:** a gap of vAmiga `f51a6bf` (`Denise::translateDPF`), offered as dirkwhoffmann/vAmiga#1039; kept as our patch until
  it is merged and the pin moves ([UPSTREAMS.md](UPSTREAMS.md)).

## Commodore Amiga: the weave of interlaced screens follows the motion (1.7.7)

Since 1.7.6 an interlaced screen (LACE) is shown woven: the long and the short field side by side, twice the lines. The two fields
are 1/50 s apart, so where the screen moves the picture combed (Pinball Illusions' whole-table view, F10, while the table scrolls:
every moving edge doubled). Owner's decision of 15 November 2026, « Oui, lance-le »: no option, for every interlaced screen.

- **What changes:** the session keeps the field of the frame before the held one (the same parity as the coming field). A pixel of
  the held field stays where this frame's field, on the lines just above and below it, equals that older field; where it changed,
  the pixel becomes the mean of those two lines. A still screen is the 1.7.6 weave byte for byte; a moving area shows this frame's
  field at its own rows (no comb, no line jump). Generic: the LACE bit and the long-frame bit only.
- **Measured on the interpreted reference machine, before and after:** Pinball Illusions' table pan in F10 (6,400 frames), pictures
  different on the pan only, comb index of the table 19.3 before, 0.7 after; Banshee's interlaced title, 1 picture of 1,200 different
  (its first interlaced fade-in); Fears, Super Stardust, Slam Tilt, Roadkill and Civilization (Amiga 500) identical, pictures
  included. Sound, memory and CPU equal on every frame of every game. Super Stardust's bonus screen is not reached without play.
- **Quick states:** `RRAMIGA-STATE-7`, the older field after the held one. A state saved in the F10 pan, loaded, gives the continuous
  run's pictures from the fourth frame on (sound, memory and CPU from the first). The first frames after a load differ in one field
  of the table in 1.7.6 already (2 frames, the bitplane state at a save, an open note); the motion test makes it 3.
- **Stamps:** the game stamp of the Amiga and of the Amiga 1200 (`amiga_session.cpp`), with the section above; nothing else moves.

## Sony PlayStation: anti-aliasing and texture filtering (1.7.7)

**What changes.** F3 gains two rows after the internal resolution, for the graphics card only, both Off by default:
« Anti-aliasing (GPU) » (MSAA 2x, 4x, 8x, or Supersampling as on the Nintendo 64: drawn at twice the internal resolution and
reduced by two as the frame is read back, so the picture keeps the size the resolution row gives; nothing at 8x) and
« Texture filtering (GPU) » (bilinear or 3-point). They change in play; with the CPU drawing they do nothing and the game says so once.
No mipmapping is offered (the console has none).

**What it does not change.** With both rows Off (the default) every frame is byte for byte what it was: on Ape Escape, 3,300 frames
on the CPU and on the card, every trace column equal to the build before this change, picture included. With the rows on, the
machine is the same: RAM, CPU state, sound and VRAM equal on every frame (MSAA 8x; Supersampling at 4x; bilinear; 3-point with
MSAA 4x at 4x), at 0 interpreted instructions; only the card's picture differs. Changing them in play (with the resolution, through
Supersampling's change of drawing size) was checked in a window of the real Windows video driver under each filter, on the
card and on the CPU: the game continues. MSAA changed in play opens the session again (a quick state, as a renderer switch does)
with its multisampling set before the renderer is built: the first build of this change rebuilt Beetle's renderer in place, which
kept the programs of the old sample count, and the picture broke at the game's next display mode change (the owner's report of
15 November 2026). A session opened again now starts with the core options it had (`RrPsxGame.options`). The proof compares the
picture as well as the machine: same size as the run without MSAA, content over the whole width.

**Stamps:** the PlayStation's host stamp (`rrhk_psx.c`), its game stamp (`psx_main.c`, `psx_session.c`), and the host stamp of every
profile (`runtime_catalog.inc`, the locales). **Existing exports:** converted again in full at their next conversion. **Quick
states:** unchanged. **Hot path:** with both rows Off, the same.

## Sony PlayStation: geometry precision (PGXP) (1.7.7)

**What changes.** F3 gains two rows after the internal resolution, both **On by default for the player** (the owner's decision of
15 November 2026, after trying them): « Geometry precision (PGXP) » (Beetle's PGXP in its "memory only" mode) and
« Perspective-correct textures » (held off while PGXP is Off: it corrects only what PGXP carries). A choice a player saved is kept.
They change in play, on the card and on the CPU, without reopening the session. Beetle's "memory + CPU" mode, its PGXP culling
and its vertex cache are not offered. **What a player sees by default is not the checked run:** with PGXP on the emulated run
differs slightly (RAM and CPU state on some frames, written on the PlayStation's page), and no fidelity is claimed for it.

**What it does not change.** The conversion's checks run with both rows Off, and there every frame is byte for byte what it was: on Ape Escape, 3,300 frames
on the CPU and on the card, every trace column equal to the build before this change, picture included. The checks of a
conversion run with PGXP off. With PGXP on the run stays at 0 interpreted instructions and differs slightly from the checked one
(RAM and CPU state on some frames: written on the PlayStation's page). Turning it on and off in play was checked headless and in a
window of the real Windows video driver under each filter, the machine held after each change: the game continues.

**Stamps:** the PlayStation's host stamp (`rrhk_psx.c`) and the host stamp of every profile (`runtime_catalog.inc`, the locales).
**Existing exports:** converted again in full at their next conversion. **Quick states:** unchanged (PGXP keeps nothing in a state;
after F9 its precision comes back as the game recomputes its vertices). **Hot path:** with PGXP off, the same; On (the player's
default) adds Beetle's PGXP bookkeeping to the GTE and memory steps (not timed: no timing run for this change).

## Sony PlayStation: the graphics card draws the picture (1.7.7)

**What changes** (the owner's decisions of 15 November 2026: Vulkan, by default, the CPU when no card can be used). A PlayStation
game opens Beetle PSX's Vulkan renderer through the libretro Vulkan side it shares with the Nintendo 64
(`native/libretro_vulkan_host.c`), reads each frame back from the card and shows it. F3 gains a first row, **Renderer**: Graphics
card (Vulkan), the default, or CPU (the software renderer). The software renderer keeps its copy of VRAM at 1x beside the card
(Beetle's "Software Framebuffer", forced on), so a game that reads VRAM back reads the console's. The internal resolution list is
1x, 2x, 4x and 8x (graphics card); 8x asked for on the CPU draws 4x and says so. A computer with no usable card opens on the CPU
and the player is told once ("No usable graphics card: the CPU draws the picture"); `RETRORECOMP_TEST_VULKAN=none|device` makes a
test run behave as such a computer. Changing the renderer in play takes a quick state, opens the session again on the other
renderer and loads it back; the same reopening (and a Restart) now gives every F3 row its value again (before, a Restart left the
core's defaults until the row was touched). A session that has drawn nothing yet gives the window a black picture, and a renderer
switch keeps the last picture until the next frame: the first build of this change closed the game when F3 switched the renderer
under the xBR or Scale2x filter (the owner's report of 15 November 2026), since those filters read the picture while the menu held
the machine. `--gfx-at FRAME:KEY=INDEX` changes a row during a headless run, as on the Nintendo 64.

**What it does not change.** Every check of a conversion: a headless run draws with the CPU at 1x unless `--gfx renderer=0` asks
for the card. Checked on Ape Escape (3,300 frames, a build of this tree): with the card at 1x and at 8x, the RAM, the CPU state, the
sound and the VRAM equal the CPU renderer's on every frame; both fallbacks (no loader, a device refused) run exactly as the CPU
renderer, picture included; a quick state saved on one renderer and loaded on the other continues for 600 frames equal to the
uninterrupted run.

**Stamps:** the PlayStation's game stamp (`psx_main.c`, `psx_session.h`, `psx_build.py`; the shared Vulkan side, declared for both
machines) and host stamp (`psx_session.c`, `rrhk_psx.c`); the Nintendo 64's game stamp (the shared side's two closing functions,
which the Nintendo 64 never calls); the host stamp of every profile (`runtime_catalog.inc`, the locales). **Existing exports:**
converted again in full at their next conversion. **Quick states:** none moves by this change; a state loads with either renderer.
**Hot path:** the card's frame is read back each frame (the Nintendo 64's way); the CPU renderer's path is unchanged.

**The device chosen** (the same release). Without a discrete GPU the shared Vulkan side now takes the best other device (an
integrated GPU, then a virtual one, then any other, a device emulated on the CPU last) instead of the first one listed; on a
computer with a discrete GPU the choice is unchanged (the Nintendo 64's included). The PlayStation refuses a device emulated on
the CPU (Mesa's llvmpipe, which WSL offers): its own CPU renderer is better than an emulated card, so it falls back with the
notice. The Nintendo 64, which needs Vulkan, still uses such a device when it is the only one.

## Sony PlayStation: the trace records the VRAM (format 2) (1.7.7)

**What changes.** The per-frame trace a PlayStation game writes for its checks (`--trace`) gains a ninth column, `vram`: the hash
of the core's VRAM, the 1 MiB the console drew into (larger when the software renderer draws at a raised resolution). With the
Vulkan renderer the picture a game shows is the graphics card's own and is never compared; the VRAM, kept by the software
renderer's copy at 1x, is what a check compares instead (on Ape Escape it is equal to the software renderer's on every frame,
with RAM, CPU state and sound). The trace has a format, named by its header line (`psx_conversion.TRACE_FORMATS`): format 1 is
the eight columns of 1.7.1 to 1.7.6, format 2 the nine of 1.7.7. Both are read; a trace of no known format is refused with a
sentence, and two traces of different formats are never compared (one of them comes from another build).

**Existing reports and qualified evidence.** A conversion report carries no trace, only what the routes showed (liveness fields):
reports of 1.7.6 are unchanged and still read. The traces kept as evidence of the 1.7.6 qualification are format 1 and stay
readable; they are never compared with a 1.7.7 trace (a comparison across builds was never a proof). The conversion compares
traces of one build only, so nothing it checks changes.

**Stamps:** the PlayStation's game stamp (`psx_main.c`, `psx_session.h`, `psx_conversion.py`) and host stamp (`psx_session.c`).
**Existing exports:** converted again in full at their next conversion. **Quick states:** unchanged by this change. **Hot path:**
no (the VRAM is hashed in the checks' headless runs only).

## Nintendo 64 and PlayStation: one Vulkan frontend (1.7.7)

**What changes.** The Vulkan side of the Nintendo 64's libretro frontend (the instance, the device the core creates through its
negotiation, the libretro Vulkan interface given to the core, the read-back of each frame into the picture) moves out of
`native/n64_machine/n64_session.cpp` into `native/libretro_vulkan_host.c`, so that the PlayStation's Vulkan renderer uses the same
code rather than a copy. The calls are the same, in the same order: the functions come from the same loader (the Nintendo 64 still
initialises volk and loads its tables at the same two points, through two hooks), the queue is behind one lock (an SDL mutex in
place of a C++ one), and the error messages are unchanged.

**What it does not change.** The Nintendo 64's pictures, sound, memory and CPU state: the gate is the Nintendo 64 specialist's
(three games, the same exes built from both trees at one folder path, every trace column, the captures and RDRAM byte-equal on the
main route and on the graphics paths the read-back touches; quick states equal apart from their key).

**Stamps:** the Nintendo 64's game stamp (`n64_session.cpp`, `CMakeLists.txt`, the shared files) and the PlayStation's (the shared
files, declared for both). **Existing exports:** converted again in full at their next conversion. **Quick states:** Nintendo 64
states of 1.7.6 are refused cleanly (the state key hashes the session and the shared files). **Hot path:** the read-back of each
frame, the same calls.

## Sony PlayStation: the Vulkan renderer compiled in, not yet used (1.7.7)

**What changes.** Step 1 of the graphics-card renderer ([PLAYSTATION.md](PLAYSTATION.md)): every PlayStation game now holds Beetle
PSX's Vulkan renderer (`rhi/rhi_lib_vulkan.c`, `rhi/rhi_upscaler.c`, MIT, with their prebuilt shaders and the texture tracker
they call), compiled with Beetle's `HAVE_VULKAN` and `HAVE_HW`. It is not opened yet: the session asks for the software renderer,
the reference of every check. What the renderer needs and the game cannot hold is replaced: SPIRV-Cross (Apache-2.0) by our
`native/psx_machine/psx_spirv_reflect.c` (equal on all 92 prebuilt shaders, `tools/psx_spirv_reflect_selftest.py`), the HDR
transform by `native/psx_machine/psx_hdr_none.c` ("off"), Beetle's Apache-2.0 copy of the Vulkan headers by Khronos's own,
pinned and taken under MIT (`psx_beetle.VULKAN_HEADERS_REV`, a new upstream). The game stays GPL-2.0-only as a whole; its notice
gains the renderer's MIT and ISC terms and Khronos's MIT terms. A core built with its hardware renderers names its options
`beetle_psx_hw_<name>`: the session answers them under the names it already used.

**What it does not change.** The picture and every check: the per-frame trace of a game built this way equals the trace of the
software-only build (frame, RAM, picture, sound, CPU state; checked on Ape Escape).

**Stamps:** the PlayStation's game stamp (the prepared tree's sources, defines and include folders, the two new files, the Vulkan
headers) and host stamp (`psx_session.c`). **Existing exports:** converted again in full at their next conversion. **Quick
states:** PlayStation states of 1.7.6 are refused cleanly (the state key holds the prepared tree's digest). **Site limits:**
unchanged. **Hot path:** no (the renderer is not opened; the game is about 5 MB larger).

## Commodore Amiga 1200: a player's record walked with the 68EC020's lengths (1.7.7)

A player's own record (F12, kind 22) is a list of windows of bytes, each noted where an instruction ran on the interpreter; the next
conversion walks each window into instructions (`retrorecomp/m68k_record_walk.py`). The Amiga 1200's walk used the length its opcodes
give alone, the 68000's rule. A 68EC020 instruction with a full extension word is longer than its first word says, so the walk cut it
and took its extension words for instructions of their own. That code is guarded by the opcode the CPU latches, so it never ran wrong,
but it was code that never runs, and what followed it in the window was lost.

- **What changes:** the Amiga 1200's walk reads the extension words (`m68020_lengths.length`, the lengths its sweep and its translator
  already use; `amiga_conversion.walk_record`); a window that cuts an instruction ends the walk there. The Amiga 500's walk is
  `amiga_codegen.walk_records`, unchanged, and the Atari ST's too (`m68k_record_walk.walk_windows` takes an optional length by bytes).
- **Measured on the owner's six Amiga 1200 records of 15 November 2026** (counts only): five of six walked differently; Fears' 4,096
  windows give 382 entries of the old walk the new one does not make (cut instructions and extension words read as code) and 79 it
  adds (the instructions after them).
- **Generator pins:** `amiga_codegen.py` is not edited, so `GENERATOR_REVISION` stays 2 and the Amiga 500's qualified paths stay
  qualified; the Amiga 1200 shares no path.
- **Stamps:** the game stamp of the Amiga, of the Amiga 1200 and of the Atari ST (the shared walk); the output of the Amiga 500 and of the
  Atari ST is unchanged. Their exports are converted again in full on the first batch.

## Commodore Amiga: a LoadSeg list keeps the sizes AmigaDOS stores (1.7.7)

`resload_Relocate` with `WHDLTAG_LOADSEG` lays an executable out as AmigaDOS's LoadSeg does: each segment is its size, the BPTR to the
next, then the hunk. The size was stored padded to the alignment (8 bytes); AmigaDOS stores the hunk's size plus 8, and the alignment
only decides where the next segment goes. `resload_PatchSeg` counts its offsets across the segments with the stored sizes, so each
padded segment moved the patches after it by 4 bytes. Alien Breed 3D's slave patches the game's third segment: its patches landed 8
bytes early, and the game stayed black.

- **What changes:** the stored size only (placement unchanged); `tests/amiga_resload_harness.c` checks the size and a patch past a
  padded segment.
- **Measured:** Alien Breed 3D shows its title with its music. Pinball Illusions, Slam Tilt, Banshee, Fears, Gloom, Zool 2, Roadkill and
  Super Stardust (Amiga 1200), and six Amiga 500 installs (Civilization among them; five of the fourteen call Relocate or PatchSeg):
  identical traces before and after, 2,500 frames each, pictures included.
- **Stamps:** the game stamp of the Amiga and of the Amiga 1200 (`rr_resload.c`); their exports are converted again in full.

## Commodore Amiga: no battery clock (1.7.7)

vAmiga gives every machine an OKI battery clock that reads the host's time. Neither a stock Amiga 500 nor a stock Amiga 1200 has one,
and a clock that follows the host makes two runs of the same game differ as soon as the game or its Kickstart reads it: the reference
run and the native one would disagree for a reason that is not the game's. The session now sets no clock (`Opt::RTC_MODEL` NONE).

- **Measured:** Pinball Illusions (5,000 frames), Slam Tilt, Civilization and Gloom (3,000), Banshee and Fears (2,000), before and after
  on the interpreted reference machine: identical traces, pictures included. None of them reads the clock.
- **Stamps:** the game stamp of the Amiga and of the Amiga 1200 (`amiga_session.cpp`); their exports are converted again in full.

## Commodore Amiga 1200: the display's speed shortcuts under AGA (1.7.7)

Owner's decision of 16 November 2026 (« c'est quelque chose qui est important »). The Amiga 500's display shortcuts, added stage by
stage (one pass for both parities of a line, the bitplane slots of a line in a batch, the quiet line, the idle sprites), were switched
off under AGA: an Amiga 1200 game ran vAmiga's slower path for every line.

- **What changes:** the four are open to AGA. One pass: both parities are prepared first (their state is disjoint). The batch: the
  range it checks is taken for FMODE's widest fetch, and a wide fetch leaves its last word on the data bus, as vAmiga's own path does
  (a read of a write-only register returns it; found by the self-test's AGA scenario 8008). The quiet line: BPLCON4's XOR and
  BPLCON3's playfield 2 offset are in its key. The idle sprites: unchanged rule.
- **Where:** `retrorecomp/amiga_vamiga_display.py`, whose rule widens from picture-only changes to the display pipeline: Denise's
  drawing and the bitplane and sprite slots of Agnus, each replayed against vAmiga's own path by the self-test; never the CPU, the
  memory, the CIAs, Paula, the Copper or the Blitter (`tests/test_amiga_vamiga_display.py`). `amiga_vamiga.py` is not edited:
  `GENERATOR_REVISION` stays 2 and the Amiga 500's qualified paths stay qualified.
- **Proof:** tools/amiga_display_selftest.py passes with 12 AGA scenarios beside the 12 OCS/ECS and 8 super-hires ones (1,568,415 instructions recorded, every record of the batched run equal to vAmiga's per-slot run, 64 of 64 planted faults seen); its AGA scenario 8008 found the data-bus difference above. Real games, reference machine, with and without: Pinball Illusions (6,400 frames, its F10 interlaced table), Slam Tilt, Banshee, Fears, Gloom, Zool 2, Roadkill, Super Stardust and Alien Breed 3D (3,000 frames each), Civilization and an Amiga 500 game (2,500): identical traces, pictures included; on Fears 936,000 of 939,000 lines are batched and 858,003 visible lines take the one-pass loop, against none before.
- **The bus model in shadow** (stage 7) is not compared on AGA scenarios: it holds the OCS/ECS slot table only; the self-test says so
  in its summary.
- **Not measured:** the gain per frame (a timing pass on a quiet PC, with the owner's agreement).
- **Stamps:** the game stamp of the Amiga and of the Amiga 1200 (the adaptation's digest); exports converted again in full.

## Commodore Amiga: the Kickstart a slave's code asks for (1.7.7)

A WHDLoad slave names the Kickstart it needs in its header, or passes it to `resload_LoadKick` in its registers: the size in D0, the
CRC-16 in D1, the name in A0. For the second kind the converter chose an image by version, 1.3 first and 256 KiB only; an Amiga 1200
slave that asks for 3.1 that way (All New World of Lemmings: 512 KiB, `$9FF5`, `40068.a1200`) got a 1.3 image and stopped at its
first frame, the player's 3.1 unused.

- **What changes:** `amiga_kickstart.request_of_slave` reads, in the 24 bytes before each call, `move.l #imm,d0` or `moveq #n,d0`
  with `swap d0` (the size), `move.w #imm,d1` or `move.l #imm,d1` (the CRC-16) and `lea d16(pc),a0` (the name); the request is then
  matched exactly, as a header's. A call it cannot read keeps the old choice. The call still checks the image at run time.
- **Measured:** All New World of Lemmings converts (quick level, every check passed; its 59,006 interpreted instructions are all the
  Kickstart's, 0.12 %); on 250 installs sampled in each NAS folder, 46 of the 47 LoadKick-only slaves are read, and the player's
  Kickstarts match all 46.
- **Stamps:** the game stamp of the Amiga and of the Amiga 1200 (`amiga_kickstart.py`); exports converted again in full.

## Commodore Amiga: resload_Decrunch unpacks the Imploder (1.7.7)

`resload_Decrunch` recognised the File Imploder (`IMP!`, `ATN!`) and refused it by name. Two Amiga 1200 installs of the NAS stopped at
their first frame for it (Alien Breed 2 and Body Blows Galactic, both AGA).

- **What changes:** an Imploder unpacker in `native/amiga_whdload/rr_decrunch.c`, our own C written from the format's description
  (temisu/ancient's, BSD-2, credited with Crunch-Mania): the stream read backward with its first 12 bytes in the trailer, literal
  runs and matches from short prefix codes and the trailer's tables, the closing checksum checked. RNC method 2 and TPWM are still
  refused by name.
- **Measured:** both installs convert (quick level, every check passed, 0 interpreted instructions); the three Imploder files of
  their archives unpack with their checksum; `tests/test_amiga_resload.py` unpacks an authored stream byte for byte and refuses a
  damaged one.
- **Stamps:** the game stamp of the Amiga and of the Amiga 1200; exports converted again in full.

## Exports of 1.7.5 in 1.7.6

1.7.6 is the release after 1.7.5 (in preparation). This section is the index of its changes, one line per section below, with the stamps that section says move, computed for its own change on the tree of its branch.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Game Boy Advance: supported](#game-boy-advance-supported-176) | the Game Boy Advance (`retrorecomp/systems/gba.py`, its status) | none | none |
| [Commodore Amiga 1200: an experimental profile beside the Amiga 500](#commodore-amiga-1200-an-experimental-profile-beside-the-amiga-500-176) | the Amiga, the Atari ST and the X68000 (the shared 68000 path records and their instruction lengths); the new `a1200` | the host stamps of `amiga` and `a1200` (interlaced screens woven) | **every Amiga state is refused** (format `RRAMIGA-STATE-6`) |
| [Commodore Amiga: the CPU's speed, a player's option](#commodore-amiga-the-cpus-speed-a-players-option-176) | the Amiga and the Amiga 1200 (`amiga_session.cpp`, `amiga_player.c`, `amiga_conversion.py`) | the Amiga and the Amiga 1200 (`rrhk_amiga.inc`) | none (`RRAMIGA-STATE-6`; a state of an earlier build is refused, as every build's are) |
| [Path records: one copy for the 68000 computers and the MSX2+](#path-records-one-copy-for-the-68000-computers-and-the-msx2-176) | the X68000, the Amiga and the Atari ST (`retrorecomp/m68k_media_knowledge.py` set on the new `retrorecomp/path_records.py`) | none | none |
| [MSX2+: MSX-MUSIC, the kanji font, shared paths](#msx2-msx-music-the-kanji-font-shared-paths-176) | the MSX, the MSX2 and the MSX2+ (the shared MSX machine files) | the MSX2+ (its option labels) | MSX, MSX2 and MSX2+: refused (layout `msx-state-6`) |
| [MSX2+: supported](#msx2-supported-176) | the MSX2+ (`retrorecomp/systems/msx.py`, its status) | the MSX2+ (its option note) | none |
| [Sony PlayStation: a stick pushed straight left no longer goes right](#sony-playstation-a-stick-pushed-straight-left-no-longer-goes-right-176) | none | the PlayStation's host stamp (`psx_session.c`) | none (the state holds no stick) |
| [Sony PlayStation: the graphics page without deinterlacing and 8x](#sony-playstation-the-graphics-page-without-deinterlacing-and-8x-176) | the PlayStation (`native/hostkit/adapters/rrhk_psx.c`) | none | none |
| [Sony PlayStation: supported](#sony-playstation-supported-176) | the PlayStation (`retrorecomp/systems/psx.py`, its status) | none | none |
| [Sony PlayStation: shared paths](#sony-playstation-shared-paths-176) | the PlayStation | none | none |
| [Sony PlayStation: the CPU state is compared, every interpreted instruction is listed, the GTE's quick state is fixed, the memory card is set aside when unusable](#sony-playstation-the-cpu-state-is-compared-every-interpreted-instruction-is-listed-the-gtes-quick-state-is-fixed-the-memory-card-is-set-aside-when-unusable-176) | the PlayStation | the PlayStation's host stamp | PlayStation states of 1.7.5 refused (another build) |
| [Every machine: a 16:9 screen format for the games' own widescreen mode, scanlines per console line](#every-machine-a-169-screen-format-for-the-games-own-widescreen-mode-scanlines-per-console-line-176) | none | **the host stamp of all 20 profiles** | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Every machine: stick directions as inputs, new keyboard defaults on S D F / E R T](#every-machine-stick-directions-as-inputs-new-keyboard-defaults-on-s-d-f--e-r-t-176) | none | **the host stamp of all 20 profiles** (`hostkit/hostkit.h`, the shell, the adapters' default keys) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Every machine: the pad's speed controls as combinations, the graphics page from F2 and from the pad](#every-machine-the-pads-speed-controls-as-combinations-the-graphics-page-from-f2-and-from-the-pad-176) | none | **the host stamp of all 20 profiles** (`game_options.h`, `retro_menu.c`, the shell, the locale files) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Machines' own rows and pages: their icons](#machines-own-rows-and-pages-their-icons-176) | none | **the host stamp of all 20 profiles** (`retro_menu.c`, `retro_menu.h`, `hostkit/hostkit.h` and six adapters) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Nintendo 64: supported](#nintendo-64-supported-176) | the Nintendo 64 (TLB-mapped code and the run after an MFC0 become native blocks, the report's interpreted listing, the quick state) | **the Nintendo 64's host stamp**, and the host stamp of every other profile (`runtime_catalog.inc`) | **the Nintendo 64 states of 1.7.5 are refused** (`RRN64QS2`); the Amiga and Atari ST keys move (every input) |
| [Nintendo 64: the graphics page in five rows](#nintendo-64-the-graphics-page-in-five-rows-176) | none | **the host stamp of all 20 profiles** (`runtime_catalog.inc`, the locale files), the Nintendo 64's for `rrhk_n64.inc` | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Nintendo 64: Supersampling and 8x on the graphics page](#nintendo-64-supersampling-and-8x-on-the-graphics-page-176) | none | **the host stamp of all 20 profiles** (`runtime_catalog.inc`, the locale files), the Nintendo 64's for `rrhk_n64.inc` | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Nintendo 64: the C buttons on the right stick, "Left stick", the 16:9 screen format](#nintendo-64-the-c-buttons-on-the-right-stick-left-stick-the-169-screen-format-176) | none | **the Nintendo 64's host stamp** (`rrhk_n64.inc`) | the Nintendo 64 key moves (every input, the host's included) |
| [Nintendo 64: "Picture area (auto)", the overscan crop by default](#nintendo-64-picture-area-auto-the-overscan-crop-by-default-176) | **the Nintendo 64** (the glue and the session) | **the host stamp of all profiles** (`runtime_catalog.inc`, the locale files), the Nintendo 64's for `rrhk_n64.inc` | **the Nintendo 64 key moves**; the Amiga and Atari ST keys move (every input, the host's included) |
| [Every machine: clear any binding, Restore defaults on each control page](#every-machine-clear-any-binding-restore-defaults-on-each-control-page-176) | none | **the host stamp of all 21 profiles** (the shell, `hostkit/hostkit_internal.h`, `runtime_catalog.inc`, the locale files) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Every machine: symmetric sticks, -32767..32767](#every-machine-symmetric-sticks-176) | none | **the host stamp of all 21 profiles** (`rrhk_input.c`, `hostkit/hostkit.h`) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Linux: a moved game folder keeps a working launcher](#linux-a-moved-game-folder-keeps-a-working-launcher-176) | none | **the host stamp of all 21 profiles** (`rrhk_main.c`, `hostkit/hostkit_internal.h`) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Every machine: "Quit the game", the last row of the options page](#every-machine-quit-the-game-the-last-row-of-the-options-page-176) | none | **the host stamp of all 20 profiles** (the shell, `retro_menu.c`, `runtime_catalog.inc`, the locale files) | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Game Boy Advance: the sound is compared, the quick state has a checksum, a save larger than its chip is set aside, the report names its units](#game-boy-advance-the-sound-is-compared-the-quick-state-has-a-checksum-a-save-larger-than-its-chip-is-set-aside-the-report-names-its-units-175) (titled 1.7.5, but not in the `v1.7.5` tag: it ships in 1.7.6 with the merge of `spec/gba-175`) | the Game Boy Advance | none | **the Game Boy Advance states of 1.7.5 are refused** (the checksum envelope) |
| emu2413's `LICENSE` keeps its exact bytes on a Windows checkout (`-text` in `.gitattributes`; no section of this page; commit `ffbaee01`) | none | none | none |
| The README's console order (no section of this page; merge `a87db1fe`) | none | none | none |

## Game Boy Advance: supported (1.7.6)

**Status.** The Game Boy Advance is supported from 1.7.6, on the owner's decision of 14 November 2026 after his play test of six cartridges (G14, the owner-acceptance table of
[QUALIFICATION.md](QUALIFICATION.md#owner-acceptance); [GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md#the-exit-from-the-experimental-status-14-november-2026-supported-from-176)). The profile's status is `supported`,
the conversion report's `status` is read from the profile, the Options note loses "experimental" in the eight languages and the credits no longer list the machine among the experimental ones. Nothing a conversion does changes.

**Stamps** (`compilation_inputs.role_stamps`, this branch against `spec/gba-175`, then against main `fe5ef2c3`): **the Game Boy Advance game stamp only**. Against `spec/gba-175` the status alone moves it (`e6e3909337ce` to `c336150515fd`;
`retrorecomp/systems/gba.py` and the docstring of `retrorecomp/gba.py` are among its inputs); against main, where the 1.7.5 changes of that branch are not yet merged, it is `f65705900b6a` to `c336150515fd`. The Game Boy Advance host and build stamps (`3f8e2ffea164`, `6b70933a9b0a`)
and every other machine's stamps equal main's.

**Existing exports:** the game stamp moves, so an export is converted again in full at its next conversion, from the player's own paths; the Game Boy Advance's exports are private (a game holds code derived from the player's BIOS) and
there is no frozen legacy stamp for them. The six exports of 14 November 2026 are not converted again for this change. **Quick states:** unchanged (the Game Boy Advance quick state is checked by the game's SHA-256 and the envelope's
schema, neither of which reads a stamp). **Site limits:** unchanged. **Hot path:** no.

## Commodore Amiga 1200: an experimental profile beside the Amiga 500 (1.7.6)

**What changes.** A new profile, `a1200` (experimental), converts Amiga 1200 WHDLoad installs on the same converter, session and host
adapter as the Amiga 500, run with the A1200 model: vAmiga's A1200 scheme (68EC020 with its instruction cache, AGA, 2 MiB of chip RAM, the
A1200 bank map), the 68EC020's instructions as native code (Moira's 68020 core specialised per opcode, lengths read from the extension words:
`retrorecomp/m68020_lengths.py`) and the player's Kickstart 3.x over `$F80000` ([AMIGA.md](AMIGA.md#7-the-amiga-1200-a1200)). The
Amiga 500's conversions give the same outputs: its opcode table is byte-identical, its generated code unchanged. On both Amigas,
`resload_Decrunch` now unpacks Crunch-Mania files (`native/amiga_whdload/rr_decrunch.c`): an install that stopped there converts.

**Stamps** (`compilation_inputs.role_stamps`, this branch against main `a87db1fe`): **the game stamps of the Amiga (`df26554edb79` to
`f518d06f1ee4`), the Atari ST (`6116a5b0bb28` to `2c7abad214e0`) and the X68000 (`d2ca5b2765b2` to `cec9c4a08a86`)**; no host or build stamp
moves. The Amiga's from its own files (the session, the resload layer, the opcode-table tool, the generator, the conversion); the three
together from `retrorecomp/m68k_media_knowledge.py` and `retrorecomp/path_records.py`: the common record handling cut out on the MSX2+ branch
(`eef2e984`, carried here as the same patch) and the instruction-length hook on it, whose 68000 answers are the old ones
(`tests/test_m68020_lengths.py`). The Amiga's `GENERATOR_REVISION` is 2: the Amiga paths qualified by revision 1 wait again.

**Interlaced screens (15 November 2026, after Arthur's play test).** On both Amigas, a screen with LACE set is shown woven: the long and the
short field in one picture of twice the lines (`amiga_session.cpp`), so it no longer moves a line every frame; the adapter shows the twice-as-many
rows in the same window (`rrhk_amiga.inc`). Generic: it keys on the machine's LACE bit and the frame's long-field bit, never on a game. The
picture hash of interlaced frames changes, the same in the reference and native runs; a game without LACE is unchanged byte for byte
(Slam Tilt: every field of its report equal). Banshee's title no longer alternates; a quick state saved during it continues 100 frames
equal in a fresh process. A quick state now carries the held field and, on the A1200, restores the window of a 512 KiB Kickstart. Stamps of
this part, against `4d875fbc`: **the game and host stamps of `amiga` and `a1200`**, nothing else.

**Existing exports:** the three game stamps move, so their exports are converted again in full at their next conversion. **Quick states:**
every Amiga state is refused (`RRAMIGA-STATE-6`: the resload state grew by the A1200's chip revision bits, and the held interlaced field follows the sound). The X68000's and
the Atari ST's states do not read these files. **Site limits:** the `a1200` machine is not shared (experimental). **Hot path:** the
A500's native steps are unchanged; the A1200's frame cost was measured on a quiet PC (Slam Tilt 10.6 ms a frame, Lotus 2 on the A500 7.0 ms).

## Commodore Amiga: the CPU's speed, a player's option (1.7.6)

**What changes.** Both Amiga models get the row « CPU speed: Normal / x2 / x4 » on F2's options page (`rrhk_amiga.inc`), Normal by
default, kept per game in `cpu.cfg`; the player's `--cpu-factor 1|2|4` sets it for one run. The session sets vAmiga's CPU overclocking
for it (`rr_amiga_cpu_factor`, `amiga_session.cpp`: A500 0, 2, 4; A1200 2, 4, 8) and sets the player's choice again after a quick-state
load (the snapshot carries the factor it was saved with). The exception to D14 is the owner's decision of 15 November 2026
([HOST_KIT.md](HOST_KIT.md#d14)). The conversion never passes the factor: routes, checks and state proofs run at Normal, and at Normal the
session changes nothing (it sets the option only when it differs). `amiga_conversion.CPU_STOCK_ONLY` (reviewed data by SHA-256, empty)
adds `RR_AMIGA_CPU_STOCK_ONLY` to the payload of a listed install, which keeps the row at Normal; no other install's payload changes.

**Proof.** Headless on Fears (A1200, converted at the quick level on this branch with every check passing): a new picture every 3.36,
2.19 and 1.33 frames at Normal, x2 and x4, the same place in the corridor at the same frame; a state saved at x4 and loaded with no factor
runs at Normal (3.0 frames a picture), loaded at x4 at x4 (1.0); the in-play state saved at Normal loaded at x4 runs at x4 (1.07). The menu
harness (`tests/amiga_menu_harness.c`, 48 checks): the row cycles and says the model's clock, the choice is kept, `--cpu-factor` is for one
run, an unknown value or a damaged file reads as Normal, a listed game stays at Normal. Host cost, indicative (a PC that was not quiet):
18.2, 19.4 and 20.5 ms a frame on Fears; the quiet-PC timing pass waits for the owner's OK. Normal changes nothing: Slam Tilt and Banshee
(A1200) and Five A Side Soccer (A500), converted again at the quick level on this branch, give reports whose every field of every route
equals their earlier conversions' (`2d92f029` and `eb6b6a6e`), trace digests included.

**Stamps** (`compilation_inputs.role_stamps`, this branch against main `3a03053e`): **the game and host stamps of `amiga` and `a1200`**
(`amiga_session.cpp`, `amiga_session.h`, `amiga_player.c`, `amiga_conversion.py`; `rrhk_amiga.inc`), nothing else. **Existing exports:**
converted again in full at their next conversion. **Quick states:** the format is unchanged (`RRAMIGA-STATE-6`); a state of an earlier
build is refused, as every build's are. **Site limits:** unchanged. **Hot path:** at Normal, none (one comparison after a state load); at
x2 and x4 the CPU runs that many more cycles a frame (the host figures above).

## Path records: one copy for the 68000 computers and the MSX2+ (1.7.6)

**What changes.** `retrorecomp/path_records.py` holds what every machine of the schema 3 tier does with its path records: naming a record
(`record_digest`), its engine, its comparable paths, whether two records are about the same images, uniting two records, salvaging a received
one, gathering the three banks for a conversion and the player's library record. The 68000 computers' `MediaKnowledge`
(`retrorecomp/m68k_media_knowledge.py`) is now a subclass of it and keeps only what its firmware rows add (the union, the rebuild, the
expansion of its rows); the MSX2+ (below) uses it directly. A pure refactor (commit `eef2e984`): `tests/test_m68k_media_knowledge.py` pins
every outcome, the X68000's records are byte for byte the same, nothing a conversion does changes.

**Stamps** (`compilation_inputs.role_stamps`, the commit against its parent): **the game stamps of the X68000, the Amiga and the Atari ST**
(a new group `shares:path_records`, and `m68k_media_knowledge` moved); their host and build stamps and every other machine's stamps are
unchanged. **Existing exports:** converted again in full at their next conversion, from the player's own paths; the records already in a
library or a bank keep being read (same format, same engine strings).

## MSX2+: supported (1.7.6)

**Status.** The MSX2+ is supported from 1.7.6, on the owner's decision of 14 November 2026 after his play test of the six games of the
checklist (G14, the owner-acceptance table of [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance); [MSX.md](MSX.md#9-the-msx2-msx2plus)).
The profile's status is `supported`, the report's `status` is read from the profile, the Options note loses "experimental" in the eight
languages (and now names MSX-MUSIC, the kanji font and the disk requests in place of a stale "not yet"). Nothing a conversion does changes.

**Stamps:** the MSX game stamps move with `retrorecomp/systems/msx.py` (shared by the MSX, the MSX2 and the MSX2+, already moving in this
release), and the MSX2+ host stamp with its option note. **Existing exports:** as in the section below.

## MSX2+: MSX-MUSIC, the kanji font, shared paths (1.7.6)

**What changes.** On the MSX2+: MSX-MUSIC (the YM2413 on emu2413 v1.5.9, MIT; C-BIOS's music ROM by default, your own FM BIOS as an
option), your own kanji font as an option (128 or 256 KiB, never shipped), and the shared paths of the experimental tier (the RAM windows a
conversion learned, as offsets in the cartridge or in the disks; Arthur's decision of 14 November 2026). The MSX and the MSX2 get none of
them: their games link nothing of MSX-MUSIC and their output is unchanged (Aleste as an MSX2 game: the same image and sound hashes as on
main). [MSX.md](MSX.md#9-the-msx2-msx2plus) has the details and the five measures.

**Stamps** (this branch against main `a87db1fe`, the path-records change included): **the game stamps of the MSX, the MSX2 and the MSX2+**
(the machine files they share: `msx_machine.c`, `msx_psg.c`, `msx_state.c`, the runners, `msx_conversion.py`, `systems/msx.py`), **the MSX2+
host stamp** (its option labels); plus the X68000, Amiga and Atari ST game stamps of the change above. Every other stamp is unchanged.

**Disk requests.** A game of several disks gets the next disk when it asks for one, in its routes and in play (the player is told;
Page Up / Page Down stay the player's); the routes no longer change disks at fixed frames (MSX.md, "Disk requests").

**Existing exports:** MSX, MSX2 and MSX2+ games are converted again in full at their next conversion. **Quick states:** the layout is
`msx-state-6` (the YM2413 and the kanji addresses are in it), so the quick states of 1.7.5 games are refused cleanly at load, never
misread; cartridge SRAM and the copies of written disks are kept.

## Every machine: clear any binding, Restore defaults on each control page (1.7.6)

On the owner's request of 15 November 2026 (a button he had put on the Nintendo 64's Stick rows could not be removed): any binding
of any machine can be cleared, and each control page can be put back to its defaults ([HOST_KIT.md](HOST_KIT.md#d28), D28).

* **Stamps.** The host stamp of all 21 profiles moves (`hostkit/hostkit.h` (a comment), `hostkit/hostkit_internal.h`, the shell's
  `rrhk_input.c`, `rrhk_events.c`, `rrhk_menu.c`, `rrhk_options.c`, `runtime_catalog.inc` and the seven locale files). No adapter,
  no game or build stamp: existing exports are not converted again for it. The quick-state keys of the machines that hash every
  input (the Nintendo 64, the Amiga, the Atari ST) move; no other quick-state key.
* **What players see.** Delete, Backspace or the pad's X on a binding or combination row clears it, and it stays cleared. A last
  row, **Restore defaults**, on every control page; so a page that showed fifteen rows exactly now scrolls by one. A button bound
  on a Nintendo 64 Stick row reads "X / Left stick". The ^ and v marks of a scrolling page are visible.
* **Preferences.** Unchanged formats: a cleared row is the key 0 / button -1 every machine already read as "no binding"; Restore
  writes the default values themselves.
* **Texts.** Two new entries in the five game languages: "Enter: remap | Del/X: clear | Left/Right: page" and "Enter / A: restore
  this page".
* **Checks.** `tools/hostkit_capabilities_selftest.py` run 13 (Delete, Backspace and the pad's X clear keys, buttons and a
  combination, read back as cleared at the next start; Restore defaults on the keyboard and gamepad pages, the swap, the other
  player untouched); a gallery of the owner's saved Nintendo 64 page (before, cleared, restored) in French and English.

## Every machine: symmetric sticks (1.7.6)

On the owner's word of 15 November 2026 (« Oui, inclus-la »), after the PlayStation's stick fix: SDL gives -32768 at a stick's
left or top edge, and a core may not take it. Beetle's DualShock turned it into the opposite edge (Ape Escape: full left went
right), and Mupen64Plus-Next's `x*x + y*y` overflows an int when both axes are -32768 (the stick read as centred in that corner).
The kit's `rrhk_pad_axes`, which every machine that reads the sticks calls, now gives -32768 as -32767, before and after the dead
zone; a replay's recorded axes are given as recorded. The PlayStation keeps its own clamp for its script and reference runs.

* **Stamps.** The host stamp of all 21 profiles moves (the shell's `rrhk_input.c`, `hostkit/hostkit.h` (a comment)). No adapter,
  no game or build stamp: existing exports are not converted again for it. The quick-state keys of the machines that hash every
  input (the Nintendo 64, the Amiga, the Atari ST) move, as 1.7.6 already moves them; no other quick-state key.
* **What players see.** A stick pushed fully left or up reaches the edge on every machine that reads the sticks (today the
  PlayStation and the Nintendo 64); one step of 32767 is lost on that side only, nothing a game can tell.
* **Checks.** `tools/hostkit_capabilities_selftest.py`: a virtual pad at -32768 (SDL really gives it) comes out -32767 at 0 %,
  32767 stays, the dead zone's corners stay at or above -32767, and a script's -32768 is given as recorded.

## Linux: a moved game folder keeps a working launcher (1.7.6)

On the owner's report of 15 November 2026 (Linux exports copied to another PC started from nothing): « qu'on puisse déplacer
notre jeu sans que ça casse tous les chemins ». The launcher `<game>.desktop` beside each Linux game holds absolute paths (no
relative form works on every desktop: GLib leaves `%k` empty), and up to 1.7.5 the game file itself was listed in the folder's
`.hidden`, so after a move nothing could be started.

* **The converter** (`retrorecomp/linux_desktop.py`) no longer hides the game file, and takes the line earlier versions wrote out
  of `.hidden` (the player's lines kept byte for byte) when it writes or retires a launcher.
* **The game** (the kit's `rrhk_main.c`, [HOST_KIT.md](HOST_KIT.md#d29), D29), at start on Linux: when its own launcher carries
  our identity marker and no longer names its folder, its Exec, Path and Icon lines are written again for the current folder
  (atomically, mode 0755, every other byte kept); our `.hidden` line is taken out the same way. Any failure is silent; a
  launcher without our marker is never touched; nothing runs on Windows. Adventure (ScummVM) games do not run the kit and are
  not healed: the converter refreshes their launcher.
* **What players do.** After moving a folder, double-click the game file once (it is visible now); its launcher works again
  from then on. A game rebuilt by 1.7.6 (its host stamp moves) carries the heal; a 1.7.5 game file moved as it is does not.
* **Stamps.** The host stamp of all 21 profiles moves (`rrhk_main.c`, `hostkit/hostkit_internal.h`); `linux_desktop.py` is
  interface code and moves none. No game or build stamp. The quick-state keys of the Nintendo 64, the Amiga and the Atari ST
  move, as 1.7.6 already moves them; no other.
* **Checks.** `tools/hostkit_capabilities_selftest.py`: the healed text equals the lines `linux_desktop.py` writes for a path
  with a space, `$`, `"`, a backquote, `%` and a backslash, every other byte kept (a second group's Exec untouched); a current
  launcher, one without our marker, one with an upper-case identity and a too-long path are left alone; on Linux, the files
  (mode 0755, the player's `.hidden` lines kept, an emptied `.hidden` removed, a foreign launcher byte-identical).
  `tests/test_linux_desktop.py` for the converter.

## Every machine: a 16:9 screen format for the games' own widescreen mode, scanlines per console line (1.7.6)

A machine whose games may draw an anamorphic widescreen picture can show it at 16:9, kept per game; the scanlines follow the
console's lines on every machine ([HOST_KIT.md](HOST_KIT.md#d27), D27).

* **Stamps.** The host stamp of all 20 profiles moves (`hostkit/hostkit.h`: `RrhkMachine.widescreen`, `RrhkUi.widescreen`;
  `hostkit/hostkit_internal.h`; the shell's `rrhk_video.c`, `rrhk_input.c`, `rrhk_options.c`, `rrhk_events.c`, `rrhk_main.c`,
  `rrhk_menu.c`; `retro_menu.c` and `retro_menu.h` for the icon; `runtime_catalog.inc` and the locales). No game or build
  stamp, no quick-state key. The row appears on a machine once its adapter sets `widescreen` (the Nintendo 64 and the
  PlayStation, by their specialists).
* **What players see.** On those machines a "Screen format" row (4:3 by default). On every machine, scanlines at 2x or 4x
  internal resolution: one dark line per console line, visible again (before: one per internal row, too thin to see at 2x and
  not drawn at all at 4x below a 1920-row screen).
* **Preferences.** One section, `[<Console>.Widescreen]`, one key per game (its title, letters and digits), 1 for 16:9.
* **Texts.** One new entry in the five game languages: "Screen format: %s" (the values 4:3 and 16:9 are not translated).
* **Checks.** `tools/hostkit_capabilities_selftest.py` run 12 (the row, the key kept for the game, the 16:9 rectangle, read back
  at the next start); the filter measurement of the 3D geometries before and after the scanline fix.

## Every machine: stick directions as inputs, new keyboard defaults on S D F / E R T (1.7.6)

A stick direction can be bound to any digital control, and player 1's keyboard defaults of the machines with few buttons move to
S D F / E R T ([HOST_KIT.md](HOST_KIT.md#d26), D26).

* **Stamps.** The host stamp of all 20 profiles moves (`hostkit/hostkit.h`: the stick values, `pad_label`, `former_letter`; the
  shell's `rrhk_input.c`, `rrhk_events.c`, `rrhk_menu.c`; `runtime_catalog.inc` and the locales). The adapters whose tables
  change are host files of their machines: `rrhk_gb.inc`, `rrhk_nes.c`, `rrhk_sms.c`, `rrhk_md.c`, `rrhk_snes.c`, `rrhk_gba.c`,
  `rrhk_ng.c`, `rrhk_cps1.c`, `rrhk_pce.c`, `rrhk_amiga.inc`, `rrhk_atarist.inc`, `rrhk_x68k.inc`, `rrhk_msx.inc`. No game or
  build stamp, no quick-state key.
* **What players see.** After the upgrade, buttons 1-3 on S D F and 4-6 on E R T on those machines; a key the player chose in
  F2 is kept. The PlayStation and the Nintendo 64 are unchanged. A stick direction appears on the gamepad page as "R stick right"
  and so on.
* **Preferences.** Nothing to migrate by hand: a saved key equal to the former default moves by itself; the stick values 66-73
  are new binding values (a 1.7.5 export reading them ignores them).
* **Texts.** Nine new entries in the five game languages: the eight stick directions and "Left stick".
* **Checks.** `tools/hostkit_capabilities_selftest.py` run 11 (a stick bound by F2, refused on a host-side row, held and
  released with the hysteresis) and `tools/hostkit_players_selftest.py` (the new defaults of the CPS-1 adapter, players 3 and 4,
  the migration of a former default, a default a saved key uses dropped).

## Every machine: the pad's speed controls as combinations, the graphics page from F2 and from the pad (1.7.6)

Fast forward and Max speed become rows of player 1's gamepad page; a machine with a graphics page gets a Graphics tile in F2
and an "F3 Graphics" row on its options page ([HOST_KIT.md](HOST_KIT.md#d25), D25).

* **Stamps.** The host stamp of all 20 profiles moves (`native/game_options.h`, `game_options_checks.c`, `retro_menu.c`,
  `retro_menu.h`, `runtime_catalog.inc`, `hostkit/hostkit_internal.h`, the shell's `rrhk_events.c`, `rrhk_input.c`,
  `rrhk_main.c`, `rrhk_menu.c`, `rrhk_options.c`, the seven locale files); no adapter, no game or build stamp, no quick-state key
  (none of these files fixes a state layout).
* **What players see.** Nothing changes in play: R2 still fast-forwards and L2 still toggles the maximum speed, unless the game
  has the trigger (as before) or the player moves or clears them. Two more rows on player 1's control pages; on the N64 and the
  PlayStation a Graphics tile and the "F3 Graphics" row.
* **Preferences.** Two keys, `[<Console>.Options] fast_forward_pad` and `max_speed_pad` (missing: R2 and L2; 0: cleared): a file
  of 1.7.5 loads unchanged.
* **Texts.** Six new entries in the five game languages: "Fast forward", "Max speed", their two hints, "Tab and `: fixed keys",
  "F3 Graphics".
* **Per-frame cost.** The trigger reading of the speed controls moves from the event loop to two combination checks a frame.
* **Checks.** `tools/game_options_selftest.py` (defaults, held and toggled, refusal while they hold a trigger) and
  `tools/hostkit_capabilities_selftest.py` runs 1, 4, 6 and 10 (290 checks).

## Machines' own rows and pages: their icons (1.7.6)

The rows and pages a machine draws or adds itself get their icons ([HOST_KIT.md](HOST_KIT.md#d24), D24).

* **Stamps.** The host stamp of all 20 profiles moves (the seven icons are in `native/retro_menu.c` and `retro_menu.h`, and
  `RRHK_ROW_KEYBOARD` moves to `hostkit/hostkit.h`); the adapters changed are `rrhk_gb.inc`, `rrhk_nes.c`, `rrhk_sms.c`,
  `rrhk_ng.c`, `rrhk_cps1.c` and `rrhk_computer.inc` (host files of their machines). No game or build stamp, no quick-state key.
* **What players see.** An icon instead of the generic gem on those rows; on the CPS-1 DIP page and the computers' shortcut page,
  an icon before each line.
* **Checks.** A quick conversion of one game per changed adapter (NES, Master System, Game Boy, Neo Geo, MSX for
  `rrhk_computer.inc`; the CPS-1 adapter is built by `tools/hostkit_players_selftest.py`), the gallery of the five pages in
  English and French, the suite.

## Nintendo 64: supported (1.7.6)

**Status.** The Nintendo 64 is supported from 1.7.6, on the owner's decision of 15 November 2026 after his play test of the eight panel
exports (G14, the owner-acceptance table of [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance);
[NINTENDO_64.md](NINTENDO_64.md#supported-from-176-15-november-2026)). It does not share its paths, on the same decision (the gain
judged too small: 2.3 % to 11.5 % of a play route at the Standard level). The profile's status is `supported`, the report's `status` is read
from the profile, the Options note loses "experimental" in the eight languages and the credits no longer list the machine among the
experimental ones.

**What else the branch brings** (`spec/n64-176`): TLB-mapped code and the run after an MFC0 become native blocks; the report lists every
interpreted instruction by class (the totals and the 256 most run sites; the whole listing in the qualification folder); the quick state
(format `RRN64QS5`) holds what the core and its plugins left out, carries a checksum and continues with its sound; the restart check gives
the save memory as it was; Majora's Mask and Rayman 2 have play routes.

**Stamps** (`compilation_inputs.role_stamps`, this branch against main `03b1daa7`): the Nintendo 64 game stamp (`b2f1227b519d` to
`8a8f380f9f2c`) and host stamp (`f8f6db677f10` to `e3bb3877160c`) move; its build stamp is unchanged. The host stamp of every other profile
moves for the game catalogue (`native/runtime_catalog.inc`, the graphics page below); their game and build stamps equal main's.

**Existing exports:** the game stamp moves, so a Nintendo 64 export is converted again in full at its next conversion. **Quick states:** the
1.7.5 ones (`RRN64QS2`) are refused cleanly (exit status 4 in a test run; in play, the kit's notice). **Cartridge saves:** unchanged, the same
file of 296,960 bytes beside the game. **Site limits:** unchanged (no shared paths). **Hot path:** the native blocks' dispatch adds a binary
search for TLB-mapped addresses only; KSEG0 dispatch is unchanged.

## Nintendo 64: the graphics page in five rows (1.7.6)

On the owner's word of 15 November 2026 (« Oui, valide »), the F3 page of the Nintendo 64 keeps five rows: Internal resolution, Edge
smoothing (console), Smooth scaling (console), Dither smoothing and Overscan crop (Native texture LOD left too once the owner
closed his F-Zero X remark: its level of detail is the game's own)
([NINTENDO_64.md](NINTENDO_64.md#4-in-the-game)).

* **Stamps.** The host stamp of all 20 profiles moves (`native/runtime_catalog.inc` and the seven locale files: three new entries,
  eight N64-only entries removed); the Nintendo 64's host stamp moves for its adapter `rrhk_n64.inc`. No game or build stamp, no
  quick-state key.
* **What players see.** Six rows fewer. The renderer's other settings are fixed at the defaults every check uses: no super-sampled
  read-back, native texture LOD off, Bob deinterlacing, the gamma dither and native texture rectangles on; the divot filter follows Edge smoothing. A player who
  had changed a removed row (Weave, the read-back) gets the default back; the kept rows keep their saved values (same ini keys).
* **Texts.** Three new entries in the five game languages: "Edge smoothing (console)", "Smooth scaling (console)", "Dither smoothing".
* **Checks.** A quick conversion of Super Mario 64, its game run headless with each kept row changed, and run with an ini that still
  holds the removed rows; the suite.

## Nintendo 64: Supersampling and 8x on the graphics page (1.7.6)

On the owner's word of 15 November 2026 (« Ok pour ta proposition d'anti-crénelage. », then « Dans la 1.7.6 »), the F3 page of the
Nintendo 64 gains a **Supersampling** row under Internal resolution, Off by default, and the resolution row gains **8x**
([NINTENDO_64.md](NINTENDO_64.md#4-in-the-game)). Supersampling draws at twice the internal resolution and ParaLLEl's scanout reduces
the picture by two: same picture size, each pixel the mean of four. At 8x, the renderer's largest, it does nothing.

* **Stamps** (`compilation_inputs.role_stamps`, branch `spec/n64-ssaa-176` against main `deb44dae`). The host stamp of all 20 profiles
  moves (`native/runtime_catalog.inc` and the seven locale files: one new entry); the Nintendo 64's host stamp (`e3bb3877160c` to
  `b6b4c55e1937`) moves also for its adapter `rrhk_n64.inc`. No game or build stamp moves: existing exports are not converted again
  for it. The Nintendo 64's quick-state key moves (it hashes every input, the host's included): a state of a build before is refused
  cleanly. Cartridge saves are unchanged.
* **What players see.** Six rows on the page. A player who touches nothing gets the same picture as before (the whole trace of a run
  equal). 8x is heavy: on an RTX 3090 it does not hold full speed (the read-back of a 5120 x 2304 picture each frame); 4x with
  Supersampling draws at 8x for the read-back cost of 4x. A weak or integrated graphics card may hold neither.
* **Texts.** One new entry in the five game languages: "Supersampling".
* **Checks.** A quick conversion of Super Mario 64; its game run headless at the defaults (trace equal to the build before), at 4x,
  4x with Supersampling, 1x with Supersampling, 8x and 8x with Supersampling (sizes, equal traces at 8x), with Supersampling turned on
  and off at given frames; a rough unpaced cost of each size; the suite. No hot-path change: the renderer's options only.

## Nintendo 64: "Picture area (auto)", the overscan crop by default (1.7.6)

On the owner's word of 15 November 2026 (« Oui, auto par défaut », then « auto par défaut, mais que ça soit une option qu'on puisse
désactiver »), the Overscan crop row of F3 gains **Picture area (auto)**, its new default: each frame is cut to the window the game's
video interface opens (its H_START and V_START registers, PAL told by V_SYNC as parallel-rdp tells it, less the VI's guard band of 8 and
7 pixels), through parallel-rdp's `crop_rect`, so the blank border a television hid is not shown; the pixels keep their shape (the
session reports the uncropped frame, `rr_n64_picture_frame`, and the adapter's display width follows it)
([NINTENDO_64.md](NINTENDO_64.md#4-in-the-game)). **Off** shows the console's whole picture, borders included; 8 and 16 pixels stay.

* **Stamps** (`compilation_inputs.role_stamps`, branch `spec/n64-overscan-176` against main `893748a9`). The Nintendo 64's game stamp
  moves (`8a8f380f9f2c` to `b187be879648`: the glue `parallel_glue.cpp` and `parallel.h`, the session `n64_session.cpp` and `.h`, which
  start every run with the crop, the reference player's included) and its host stamp (`68c9dd815779` to `fcf22888e83d`, the adapter);
  the host stamp of every other profile moves for the game catalogue (`runtime_catalog.inc` and the locale files: one new entry). No
  build stamp.
* **Existing exports:** the game stamp moves, so a Nintendo 64 export is converted again in full at its next conversion (already the
  case between 1.7.5 and 1.7.6). **Quick states:** the Nintendo 64 key moves (a state of a build before is refused cleanly).
  **Cartridge saves:** unchanged.
* **What players see.** A larger picture with no blank border in the window and in Fit to screen (Super Mario 64, PAL: 625 x 237
  instead of 640 x 288 with 8, 8, 25 and 26 blank pixels). A player who chose a value of the row keeps it (the row's values keep their
  index; the new one is last); one who never touched it gets the crop. The kit saves a row only when the player changes it.
* **Texts.** One new entry in the five game languages: "Picture area (auto)".
* **Checks.** The eight panel games converted at the Quick level (native against reference with the crop in both: all ready); each
  game run headless to frame 3,600 of its main route with the crop and with Off: no blank edge left with the crop except a game's own
  black (F-Zero X draws a black frame inside its picture; Majora's Mask's frame is a text screen), the HUDs whole; the suite.

## Nintendo 64: the C buttons on the right stick, "Left stick", the 16:9 screen format (1.7.6)

On the stick plan the owner saw, with the kit's stick directions as inputs (the section above): the four C buttons default to the right
stick's four directions (`RRHK_PAD_RSTICK_*`, rebindable in F2 like any button), Y and B are free, and the right stick's axes are no
longer handed to the core (which read them as C buttons past half way); the four keyboard Stick rows show "Left stick" on the gamepad
page; the adapter sets `widescreen`, so the options page offers **Screen format: 4:3 / 16:9** for games that squeeze a widescreen
picture with their own option ([NINTENDO_64.md](NINTENDO_64.md#4-in-the-game)).

* **Stamps** (`compilation_inputs.role_stamps`, branch `spec/n64-ssaa-176`): the Nintendo 64's host stamp (its adapter
  `rrhk_n64.inc`). No game or build stamp; the Nintendo 64's quick-state key moves (every input, the host's included).
* **What players see.** The C buttons on the right stick as before, now through the kit (the kit's threshold instead of the core's
  half way); Y and B do nothing until bound. A C binding saved in F2 is kept. The control stick is unchanged.
* **Checks.** `tools/n64_sticks_selftest.py` (the kit's shell and this adapter around a stub session, one virtual pad, no window): the
  left stick reaches the core as the kit reads it at several positions, each right-stick direction presses its C button past the
  threshold and none under it, the right stick's axes reach the core as 0, Y and B press nothing; an adapter that still passes the axes
  on fails it. A Super Mario 64 run of 3,600 frames (main route: the stick in every direction, C buttons) keeps its whole trace against
  the build before. GoldenEye 007's Ratio 16:9 set from its watch menu by a scripted route, captured without a window: the squeezed
  picture the 16:9 format stretches.

## Every machine: "Quit the game", the last row of the options page (1.7.6)

The options page ends with a **Quit the game** row ([HOST_KIT.md](HOST_KIT.md#d23), D23) that asks the same "Quit? No / Yes"
as Esc; No comes back to the page.

* **Stamps.** The host stamp of all 20 profiles moves (`hostkit/hostkit_internal.h`, the shell's `rrhk_options.c`,
  `rrhk_events.c`, `rrhk_menu.c`, `native/retro_menu.c` and `retro_menu.h` for the icon, `runtime_catalog.inc`, the seven
  locale files); no game or build stamp, no quick-state key (none of these files fixes a state layout).
* **What players see.** One more row, last; at most fourteen rows (the computers, the Neo Geo), no scrolling anywhere.
* **Texts.** One new entry in the five game languages: "Quit the game".
* **Checks.** `tools/hostkit_capabilities_selftest.py` run 9: the row asks, No and Esc come back to the page while the game
  waits, Esc then goes back to the tiles, Yes ends the loop (280 checks).

## Sony PlayStation: the CPU state is compared, every interpreted instruction is listed, the GTE's quick state is fixed, the memory card is set aside when unusable (1.7.6)

**What changes for a conversion.** The per-frame trace of every route carries a hash of the CPU state a game sees (the R3000A's 32
registers, LO, HI, the PC, the pending load, SR, CAUSE, EPC and the GTE's 64 registers), so the published game is compared with the
interpreter on it too, and so is the F9 continuation. Every instruction the interpreter runs on a route is listed by address in the
report with its reason (`final_checks[].interpreted_by_address`). Two gaps of the native steps are closed: a step that reaches a word
another step holds at the same address (code loaded over other code) hands it to that step, and a COP2 instruction, which Beetle runs
with an interrupt pending, is held by a step too. Ape Escape, at the extended level: 0 interpreted instructions on its three routes
(before: 6,527, 6,613 and 84,619).

**Two fixes of the machine.** Loading a quick state left five of the GTE's registers as they were before the load, and gave
LZCR a computed value instead of the register's (Beetle's `GTE_StateAction`; carried as our anchored fixes,
[UPSTREAMS.md](UPSTREAMS.md#playstation-a-fix-carried-on-beetle-psx-176)).

**Memory card.** A card file the game cannot use (another size, a folder, unreadable) is moved aside whole as
`<card>.mcr.unusable-N` and the game starts with an empty card; the window says so once. It used to be left in place, unread, and
nothing was saved for that session. The card stays the raw 128 KiB other programs read. The move is the new shared helper
`native/save_set_aside.c`, the PlayStation's alone for now.

**Stamps** (`compilation_inputs.role_stamps`, the branch as a whole, the shared paths and G11 included, against main `ffbaee01`, at `6a5d9e9b`): the PlayStation's game stamp (`55f0e406d72d` to `8a84b9740b28`) and host stamp (`bd8f35608de2` to `58aa32803f59`); every other machine's stamps equal main's. **Existing exports:** converted again in full at their next conversion. **Quick states:** a PlayStation state of 1.7.5 is
refused (another build), as for any change of the game. **Hot path:** the step hook calls one more step lookup when a step hands
back a word, which the routes measure as a gain (no interpreted instruction left on Ape Escape's routes); no timing was taken.

## Sony PlayStation: a stick pushed straight left no longer goes right (1.7.6)

**What changes** (Arthur, 15 November 2026, Ape Escape: « si je fais gauche bien droite sur le stick, gauche toute sur le stick,
ça part vers la droite », diagonals going left). A gamepad's stick at its very edge reads -32768 on its negative side. Beetle's
DualShock computes the byte the game reads as `32768 + right - left * 32768 / 32767`: for -32768 that is -1, shifted to 0xFF, the
other edge. The session now holds a stick value at -32767, the edge of libretro's analog range; nothing else of the stick changes.
Checked through the core on a private build (the byte the DualShock hands the game for the left stick's X): -32768 gave 255
before and gives 0 now; -32767, 0 and 32767 give 0, 128 and 255 as before.

**Stamps:** the PlayStation's host stamp (`psx_session.c`). **Existing exports:** rebuilt at their next conversion.
**Quick states:** unchanged. **Hot path:** no.

## Sony PlayStation: the graphics page without deinterlacing and 8x (1.7.6)

**What changes.** F3's page loses two choices (the owner, 15 November 2026). The **Deinterlacing** row is gone: the picture is always
progressive, the session's core setting that was already the row's default (« ok »). **8x** leaves the internal resolution list
(« le 8x, c'est injouable »: 64 times the pixels, never in time on one thread); 1x, 2x and 4x stay. A settings file of 1.7.5 loads
cleanly: its `deinterlace=` is a key no row reads any more (ignored, left in the file), and a saved `resolution=3` is out of range and
keeps the default, 1x.

**Stamps:** the PlayStation's host stamp (the adapter is among its host inputs); its game and build stamps do not move for this change.
**Existing exports:** converted again in full at their next conversion. **Quick states:** unchanged (the deinterlacer's setting was already progressive
by default; a state taken at 8x in 1.7.5 is refused cleanly like every PlayStation state of 1.7.5). **Site limits:** unchanged.
**Hot path:** no.

## Sony PlayStation: supported (1.7.6)

**Status.** The PlayStation is supported from 1.7.6, on the owner's decision of 15 November 2026 after his play test (G14, the owner-acceptance
table of [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance); [PLAYSTATION.md](PLAYSTATION.md#8-the-exit-from-the-experimental-status-15-november-2026-supported-from-176)).
The profile's status is `supported`, the conversion report's `status` is read from the profile and the Options note loses "experimental" in
the eight languages. Nothing a conversion does changes.

**Stamps:** the PlayStation's game stamp (the profile is among its inputs); its host and build stamps do not move for this change.
**Existing exports:** converted again in full at their next conversion. **Quick states:** unchanged by this change. **Site limits:**
unchanged by this change. **Hot path:** no.

## Sony PlayStation: shared paths (1.7.6)

**What changes.** The PlayStation joins the experimental tier of the shared base (Arthur, 14 November 2026: « Oui, elle partage »;
[PLAYSTATION.md](PLAYSTATION.md#6-shared-paths-the-experimental-tier-of-the-base-from-176)). A conversion receives the words of the qualified bank,
the player's library record and the imported bank before its native steps are written, and writes its own record into the player's library once
every check passed; the report gains `knowledge` (what was received, and the record's counts and digest). A failure of the sharing is reported there
and never fails a conversion. `PsxInput` keeps each disc's digest (`disc_digests`); the game's identity is unchanged.

**Stamps:** the PlayStation's game stamp only (`retrorecomp/psx_knowledge.py` and the profile's `shared_knowledge` are its inputs, with
`path_records`); its host and build stamps do not move for this change. **Existing exports:** converted again in full at their next conversion.
**Quick states:** unchanged by this change. **Site limits:** the site must know the PlayStation's records before 1.7.6 is published
(`RECORD_RULES`, sent to the web specialist on 14 November 2026). **Hot path:** no (received words become native steps like observed ones).

## Exports of 1.7.4 in 1.7.5

1.7.5 is the release after 1.7.4 (published on 14 November 2026). This section is the index of its changes, one line per section below, with the
stamps that section says move. Each section computed its stamps for its own change alone, on the tree of its branch.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [MSX and MSX2: the mapper probe of battery-backed boards, the exit panel and the exit from the experimental status](#msx-and-msx2-the-mapper-probe-of-battery-backed-boards-the-exit-panel-and-the-exit-from-the-experimental-status-175) | the MSX, the MSX2 and the MSX2+ | none | none (`msx-state-5`); a cartridge whose mapper the probe now reads differently refuses its old states (the mapper is in the binding) |
| [Game Boy Advance: the sound is compared, the quick state has a checksum, a save larger than its chip is set aside, the report names its units](#game-boy-advance-the-sound-is-compared-the-quick-state-has-a-checksum-a-save-larger-than-its-chip-is-set-aside-the-report-names-its-units-175) | the Game Boy Advance only (`f65705900b6a` to `e6e3909337ce`: its probe patches, its player, its conversion) | none | the quick state of a Game Boy Advance game converted before is refused cleanly (the new envelope) |
| [Commodore Amiga: the second joystick on port 1](#commodore-amiga-the-second-joystick-on-port-1-175) | the Amiga (`amiga_session.cpp`, `amiga_session.h`, `amiga_player.c`, `amiga_conversion.py`) | **the Amiga's host stamp** (`native/hostkit/adapters/rrhk_amiga.inc`) | **every Amiga state is refused** (format `RRAMIGA-STATE-4`) |
| [Commodore Amiga: supported](#commodore-amiga-supported-175) | the Amiga (`retrorecomp/systems/amiga.py`, its status) | none (the interface strings are in no stamp) | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: its paths are shared, as the experimental tier of the base](#commodore-amiga-its-paths-are-shared-as-the-experimental-tier-of-the-base-175-g16) | the Amiga (`amiga_knowledge.py`, `amiga_conversion.py`, its profile) and the X68000 (`knowledge.received` in its report) | none | the Amiga key moves, as between any two Amiga builds; the X68000 key does not |
| [Mega Drive and Super Nintendo: an interface change no longer refuses the quick states](#mega-drive-and-super-nintendo-an-interface-change-no-longer-refuses-the-quick-states-175) | the Mega Drive, the Super Nintendo, the Neo Geo, the CPS-1, the CPS-2, the PC Engine and the PlayStation (`console16_state.py`); nothing a game runs changes | none | Mega Drive and Super Nintendo keys move once; the 1.7.4 keys are accepted (Windows and Linux) |
| [68000 computers: the shared paths' common part cut out of the X68000's module](#68000-computers-the-shared-paths-common-part-cut-out-of-the-x68000s-module-175) | the X68000 (`m68k_media_knowledge.py` joins its game inputs); its outcomes do not change | none | none |
| [Every machine: row icons in the menus, Quick save and Quick load on the gamepad](#every-machine-row-icons-in-the-menus-quick-save-and-quick-load-on-the-gamepad-175) | none | host of all 20 profiles | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the Mega Drive and Super Nintendo keys do not, once they keep only the layout files (spec/state-key-175) |
| [Every machine: a machine's own row on a player's gamepad page](#every-machine-a-machines-own-row-on-a-players-gamepad-page-175) | none | host of all 20 profiles | the Amiga, Atari ST and Nintendo 64 keys move (every input, the host's included); the others do not |
| [Atari ST: its paths are shared, as the experimental tier of the base, and the checks toward leaving the experimental status](#atari-st-its-paths-are-shared-as-the-experimental-tier-of-the-base-175-g16-and-the-checks-toward-leaving-the-experimental-status) | the Atari ST (`atarist_knowledge.py`, `atarist_conversion.py`, `atarist_disk.py`, its profile) | none | the Atari ST key moves (it takes every input of the machine) |
| [Atari ST: a key held at F8 and let go before F9 no longer stays down](#atari-st-a-key-held-at-f8-and-let-go-before-f9-no-longer-stays-down-175-gate-g6) | the Atari ST (`atarist_hatari.py`) | the Atari ST (its adapter `rrhk_atarist.inc`) | the Atari ST key moves (it takes every input of the machine) |
| [Atari ST: supported](#atari-st-supported-175) | the Atari ST (`retrorecomp/systems/atari_st.py`, its status) | none | the Atari ST key moves (it takes every input of the machine) |
| The converter window keeps one dismiss binding per window for its hover hints (Linux: choosing a console 0.6-2.6 s to about 45 ms, closing the options up to 3.6 s to about 170 ms on a 4-core Debian 13 PC; no section of this page; merge `e9be9d44`) | none (`tooltips.py`, interface code) | none | none |

## Commodore Amiga: the second joystick on port 1 (1.7.5)

On a real Amiga a two-player game takes the mouse out of port 1 and a second joystick in (Lotus 2's split screen, Speedball 2). Arthur's
proposal, approved on 14 November 2026 (« Oui, on valide »), for 1.7.5:

- **Port 1 follows the device used last**, as vAmiga's own ports do: player 2's pad plugs the joystick into port 1, a motion or a click of
  the mouse plugs the mouse back. A plate says which device the port holds, in the five languages of the games. Nothing changes for a game
  where player 2's pad is not used: port 1 stays the mouse, as before.
- **Mouse port**, a row at the top of player 2's pad page (the shell's row and icon, by the interface specialist), keeps the port on one
  device for a game that needs it: Auto (the default), Mouse or Pad 2, kept per game in the game's own `port1.cfg`. The adapter's calls are
  `a_port1_mode`, `a_set_port1_mode` and `a_port1_device` (`rrhk_amiga.inc`); F2 offers two players' pages.
- **The session** (`rr_amiga_joystick2`, `rr_amiga_port1_mode`, `rr_amiga_port1_device`) keeps its own copy of the device port 1 holds:
  vAmiga's is private and its snapshot does not keep it. A quick state carries it with the second joystick's bits, in the header's field that
  was reserved (`RRAMIGA-STATE-4`, still 200 bytes; a state whose field holds other bits is refused).
- **Routes.** The headless player reads `joy2` events (port 1's joystick) and takes `--port1`. `amiga_conversion.ROUTE_PLAYER2` makes the
  main route of the installs it lists their two-player route (reviewed data by SHA-256); Lotus 2's chooses two players in its menu and races
  split-screen. No other install's route changes, so their traces do not either.
- **A held button survives F9** (an older flaw, every Amiga build before this one). vAmiga's joysticks and mouse buttons come back neutral
  from a snapshot, and the next frame's inputs, unchanged, did not press them again: a state saved with a button held (Lotus 2's race, fire
  held to accelerate) continued with it released (three bytes of slow RAM differ one frame after the load, the fire bit). Found by this
  proof, reproduced on the export of 13 November in a one-player race. After the load the session presses again, from neutral, what was held
  (port 2's joystick, port 1's, the mouse buttons), then plugs port 1 as saved. The panel's G6 had passed because nothing was held at its save.
- **Proof** (Lotus 2, this branch): the two-player route equals the fresh reference on every frame, the compressed copy too, and the quick
  state saved in the race (port 1 on the joystick, both players accelerating) continues for 600 frames in a fresh process; a state saved in
  the race and reloaded continues the saved timeline in the three cases tried (two players with and without player 2's inputs, one player);
  the adapter's checks pass in `tests/amiga_menu_harness.c` (34).

**Hot path:** two calls a frame (port 1's joystick and the mouse), each a comparison when nothing changes.

**What moves:** the Amiga's game stamp (the session, the player, the conversion) and its host stamp (the adapter); no other machine.

**Quick states:** every Amiga state is refused (`RRAMIGA-STATE-4`), as between any two Amiga builds.

## Game Boy Advance: the sound is compared, the quick state has a checksum, a save larger than its chip is set aside, the report names its units (1.7.5)

**What changes.**
- **The sound is part of the conversion's verdict** (gate G4). Three anchored patches of the engine (`docs/UPSTREAMS.md`, 55 patches in all) make the mixer keep a hash of every sample it produces; the
  probe's snapshot line prints it with the count, and the native run is compared with the interpreter's on it, next to the picture, the cycles and the memory and CPU hashes. None of the three touches what
  a path names: the shared paths, their key and the site's limits do not change.
- **The quick state is wrapped in a checksum** (gate G6). The player writes the engine's state inside the envelope the Z80 machines and the MSX share (`native/state_envelope.h`, already an input of every console: a magic, a schema, the game's SHA-256, a length and a CRC-32; no envelope of its own) and refuses a file damaged anywhere; a state of an earlier build
  has no envelope and is **refused cleanly** with a message, nothing else is lost.
- **A save file larger than the chip is set aside** (gate G7). The engine refused such a file and the game did not open (exit code 1); the player now moves it to `<file>.damaged` and starts without a save. A smaller or damaged file
  of the right size is read as before. The header of the player names the chip's largest save (`RR_GBA_SAVE_LIMIT`).
- **The report** (gate G2) names the picture processing unit and the sound unit as hardware devices, carries `route_warnings` and the qualification scope, and its rows give the sound hash and sample count of each scenario.
- **A batch of two conversions builds a new recompiler one after the other** (a lock file in `.deps`): two builds in one folder broke the second one's configuration.
- **Test switches of the player** (never read in play): `RETRORECOMP_GBA_SHOTS` and `RETRORECOMP_GBA_SHOT_DIR` write the picture of chosen frames; the tools `gba_route_captures.py` and `gba_fresh_process.py damaged-saves` use them.

**Hot path:** no. The player does one `getenv` per switch at start; the sound is hashed only when the rows file is asked for, and the state envelope is written and read at F8 and F9 only.

**What moves:** the Game Boy Advance **game** stamp only (`f65705900b6a` on the tree of 13 November, `e6e3909337ce` on this branch: `native/gba_machine.cpp`, `retrorecomp/gba_patches.py`, `gba_build.py`, `gba_conversion.py`, `gba_player.py` and
`systems/gba.py` are game inputs). The Game Boy Advance host and build stamps (`3f8e2ffea164`, `6b70933a9b0a`) and **every other console's stamp** are those of main (compared with main `19ad2cb8`: only that one differs).
**Existing exports:** the game stamp moves, so an export is converted again in full at its next conversion, from the player's own paths (the machine is experimental and its exports are private; no frozen legacy stamp). **Site limits:**
unchanged (the record, its key and `PATH_REVISION` do not move; the pinned-patch test passes).

## Commodore Amiga: supported (1.7.5)

**Status.** The Amiga is supported from 1.7.5, on the owner's decision of 14 November 2026 after his play test of six installs (G14, the
owner-acceptance table of [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance); [AMIGA.md](AMIGA.md#leaving-the-experimental-status-14-november-2026)).
The profile's status is `supported`, the Options note loses "(experimental)" in the eight languages and the credits no longer mark it. Nothing a
conversion does changes.

**What moves:** the Amiga's game stamp only (`retrorecomp/systems/amiga.py` holds the status; `compilation_inputs.role_stamps` against `efdc0585`).
The 1.7.5 update handles it as for the PC Engine and the MSX: the delivered exports are not converted again.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Mega Drive and Super Nintendo: an interface change no longer refuses the quick states (1.7.5)

The quick-state key of the two consoles hashes the files that fix the state layout only (`console16_state.state_layout_files`): the
console's listed native files minus the host role (the player shell: menus, fonts, options, display and audio output). Until 1.7.4 every
interface change moved it and refused the players' states. The list and the reason are in
[GAME_STATES.md](GAME_STATES.md#mega-drive-and-super-nintendo-the-key-hashes-the-layout-files-only-175).

- **Quick states:** the key moves once in 1.7.5, and the 1.7.4 key of the build's target is accepted (`RR16_STATE_COMPAT_ABI`; Windows,
  `linux-x86_64`, `linux-arm64`, computed by the same function as the build's key from the files of the v1.7.4 tag, the Windows values
  equal to the keys real 1.7.4 builds wrote): the layout files are byte for byte those of 1.7.4 for both consoles; a state saved by a 1.7.4
  Sonic 2 and Super Mario World (Windows) loads in the 1.7.5 build and continues with the same hashes as in 1.7.4 for 300 frames.
- **Stamps** (`tools/std_baseline.py`, tree `efdc0585` against this one): the game stamps of the Mega Drive, the Super Nintendo, the Neo Geo,
  the CPS-1, the CPS-2, the PC Engine and the PlayStation move (`retrorecomp/console16_state.py` is one of their game inputs); no host or build
  stamp. Nothing a game runs changes.
- **Not changed:** `compilation_inputs.state_native_files` (the full owned list) and the Master System / Game Gear build signature that uses it;
  the CPS-1, Neo Geo, PC Engine and PlayStation keys (explicit lists of their own).

## Commodore Amiga: its paths are shared, as the experimental tier of the base (1.7.5, G16)

The Amiga joins `path_profiles.SHARED_SYSTEMS` as the X68000 did: schema 3 records only, qualified per engine revision, withdrawable in one line
(`EXPERIMENTAL_SHARED`). `retrorecomp/amiga_knowledge.py` binds the common part (`m68k_media_knowledge`) to the Amiga's names.

- **What a path is.** A run of instructions a fresh reference run observed in RAM, found as it is in the install's media (the slave, then the
  files the slave may load by name, each padded to an even length): a row `[address, offset, length]`. A Kickstart instruction whose words are
  the image's: a row of the player's 256 KiB Kickstart, valid only for an image of that SHA-256. Numbers only. Code a game unpacks or relocates
  is not in the files: it stays private and is counted (`knowledge.promotion` in the report).
- **What a conversion does with received paths.** It rebuilds the instructions from the player's own archive (and Kickstart), checks them like
  an observation file, and makes them native next to its own; they are never added to the observations the library keeps. The routes then
  validate the game as always. A failure with imported paths is converted again without them (the batch, as for every machine); one with the
  player's own record is converted again without it, like the remembered observations. The quick check from shared paths is declined
  (`quick_check_from_shared=False`): a first conversion runs its own routes.
- **What it keeps.** The record of its fresh reference runs (never the player's F12 record, the remembered observations or the received
  paths), merged with the install's earlier one, in `<library>/amiga/<archive SHA-256>/paths-record.json`; the report names it
  (`knowledge.record_sha256`), which is what the sharing checks before sending it.
- **Engine identity.** `amiga_knowledge.engine()` hashes the vAmiga pin, the native files that run the steps and `GENERATOR_REVISION` (1),
  which tests/amiga_generator_pins.json ties to the generator's Python sources (`amiga_codegen`, `amiga_translate`, `amiga_vamiga`,
  `m68k_observed`): editing one of them fails that test until the revision is raised.
- **Schema.** In the Amiga's profile, its path sources become `install` and `kickstart` (256 KiB) and its windows gain the Kickstart's
  ($FC0000-$FFFFFF). Its layout stays empty, as the Game Boy Advance's (no format number of its own): a branch of `path_profiles` for it would
  move every machine's game stamp. `amiga_knowledge.RECORD_RULES` states the rest for the site's builder; the common part refuses a media of
  an odd size.
- **The player observes 12-byte windows.** The common part takes one instruction's words; `m68k_media_knowledge.exact` cuts each Amiga window to
  the instruction it starts with before a path is made or compared (the first proof conversions promoted nothing without it).
- **Proof and decision** (14 November 2026, [AMIGA.md](AMIGA.md#shared-paths-175)): a receiver of another player's paths for Lotus 2, Lemmings and
  Another World passed with one pass, the same interpreted counts and wall time as a control with nothing imported, and a few hundred instructions
  made native by the paths alone. The owner decided that the Amiga shares (« Oui, partage direct »).
- **Stamps** (`compilation_inputs.role_stamps`, this change against `01d1d7d1`): **the game stamps of the Amiga and the X68000** (the X68000 for
  `knowledge.received` in its report, below); no host or build stamp; no quick-state key.
- **What the received paths gave: `knowledge.received`**, the same field on the three 68000 computers (the Amiga, the X68000 from this release, the
  Atari ST when it shares): `offered` (instructions rebuilt from received paths), `reached` (those this conversion's own fresh reference runs ran
  too, so validated on its routes) and `added` (made native only because a path named them: their guard checks them when a player reaches them).
  Computed by the conversion (`m68k_media_knowledge.received_use`), no counter in the players. The common report carries it inside
  `knowledge.record` as it carries `knowledge.use`; no window shows either. The X68000's records do not change: only its report gains the field.

## 68000 computers: the shared paths' common part cut out of the X68000's module (1.7.5)

The Amiga and the Atari ST share their paths like the X68000: RAM code tied to positions in the player's own media, firmware instructions tied to the
player's own firmware image (the IPL, the Kickstart, the TOS). The code that does it was the X68000's (`x68_knowledge.py`); it is now
`retrorecomp/m68k_media_knowledge.py`, one `MediaKnowledge` per machine, and nothing in it names a machine.

- **What is common.** The word-count table, the search of runs of observed instructions in the media, the records (make, validate, merge,
  rebuild, entry set), promotion, the expansion of received paths from the player's own images, the guidance of the three banks and the player's
  library record.
- **What stays the X68000's** (`x68_knowledge.py`): its names, bounds, windows and the words of its refusals, its engine identity
  (`engine_core`, `GENERATOR_REVISION`), its disk content, the IPL as the machine maps it and which observed IPL entries become rows.
- **Identical results.** `tests/test_m68k_media_knowledge.py` runs twelve deterministic scenarios through every function of the X68000 module
  (records, counts, merges, rebuilds, expansions, the guidance a conversion receives, every refusal's words) and pins the SHA-256 of all outcomes,
  computed on the module before the cut (`9f9e9ce9`): it holds. `tests/test_x68_knowledge.py` passes, with one test now lowering the bound on the
  common part. The engine identity does not move, so every X68000 path qualified for its engine stays qualified.
- **Stamps** (`compilation_inputs.role_stamps`, this branch against `9f9e9ce9`): **the game stamp of the X68000 only** (the new module is in its
  inputs, the group `shares:m68k_media_knowledge`); no host or build stamp; no quick-state key. An X68000 export of 1.7.4 is converted once in full,
  with the same result.

## Atari ST: its paths are shared, as the experimental tier of the base (1.7.5, G16), and the checks toward leaving the experimental status

The Atari ST joins `path_profiles.SHARED_SYSTEMS` (Arthur, 14 November 2026: «Oui, il partage»): schema 3 records only, qualified per engine revision, withdrawable in one line (`EXPERIMENTAL_SHARED`).
`retrorecomp/atarist_knowledge.py` binds the common part (`m68k_media_knowledge`) to the Atari ST's names.

- **What a path is.** A TOS instruction: a row `[address, offset, length]` of the player's 192 KiB TOS, valid only for a TOS of the SHA-256 the record states. A run of instructions a fresh reference run
  observed in RAM and found as it is in the **logical content** of the disks (the standard-format sectors of every image, in (cylinder, side, sector) order, `atarist_disk.logical_content`): a row of that
  content. Numbers only. Code a loader relocates or unpacks, custom-format tracks, STX images and Hatari's own code of the desktop hook stay private and are counted (`knowledge.promotion`). The game is the
  SHA-256 of the file the player gave.
- **What a conversion does with received paths.** It rebuilds the instructions from the player's own images, makes them native next to its own (never added to the observations the library keeps), and the
  routes validate the game as always. A failure with imported paths is converted again without them (the batch, for every machine). The quick check from shared paths is declined. The report's
  `knowledge.received` (`offered`, `reached`, `added`, computed by `m68k_media_knowledge.received_use`, no counter in the player) is the field of the X68000 and the Amiga.
- **What it keeps.** The record of its fresh reference runs, in `<library>/atarist/<game>/tos-<key>/compilation.json` (one per TOS, united by `library_record`); the report names it
  (`knowledge.record_sha256`). **Engine identity:** `atarist_knowledge.engine()` hashes Hatari's pin, the four native files that run the steps and `GENERATOR_REVISION` (1), which
  `tests/atarist_generator_pins.json` ties to `atarist_codegen.py` and `atarist_hatari.py`.
- **Schema.** The layout stays empty, as the Amiga's and the Game Boy Advance's: `path_profiles` is not edited (a branch for it would move every machine's game stamp), so the record carries no format
  number of its own. `atarist_knowledge.RECORD_RULES` states the rest for the site's builder. The profile's sources were already `disk` and `tos`.
- **What it gives** (measured on Operation Stealth, The Lurking Horror and Turrican II, [ATARI_ST.md](ATARI_ST.md#2-how-the-conversion-works) item 9): no conversion pass saved (1 and 1), nothing
  changed on the routes the receiver runs, native code added beyond them (Turrican II: 30,455,168 interpreted instructions on a route the receiver did not run, 2,920,653 with the paths received; the two
  others within 1 % and 8 %); the speed value is not measured.
- **Also in this change**, none of it in a game: `tools/atarist_saves_game.py --exe` runs the save of The Lurking Horror on a delivered executable (G7); five risk cases for the Atari ST in
  `tools/campaign-risk-cases.json`; the owner's play checklist for seven games ([QUALIFICATION.md](QUALIFICATION.md#checklist-for-arthur-atari-st-play-test-g14)); `atarist_disk.logical_content`
  (all tracks of an IPF, where the desktop rules read two cylinders).
- **Stamps** (`compilation_inputs.role_stamps`, this branch against main `19ad2cb8`, `RetroRecomp.py` tree of each): **the game stamp of the Atari ST only** (`f414185b00f5` to `08644c6cc052`; its inputs are
  `atarist_knowledge.py`, `atarist_conversion.py`, `atarist_disk.py`, its profile and the group `shares:m68k_media_knowledge`); no other machine's game stamp, no host or build stamp, no native file, no
  quick-state key. An Atari ST export of 1.7.4 is converted once in full, with the same result on the routes; the seven games delivered for the owner's play were built one merge before the last
  (which added the function `exact` to `m68k_media_knowledge.py`, unused by the Atari ST): they carry the stamp before it.

## Atari ST: supported (1.7.5)

On the owner's decision of 14 November 2026 (the owner-acceptance table of [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance): « Oui, sors-le », after his play test of seven games), the Atari ST is
supported from 1.7.5; it opened as experimental in 1.7.1. The status lives in `retrorecomp/systems/atari_st.py`, which is an input of the Atari ST's game stamp, so the change moves that stamp once more (with
this release's other Atari ST changes); the 1.7.5 update handles it as for the PC Engine, the MSX and the Amiga, and the delivered exports are not converted again. The Options note loses "(experimental)" in
the eight languages (`options_atarist_note`) and the credits no longer list the Atari ST among the experimental machines; nothing else of the converter changes.

**Stamps** (`compilation_inputs.role_stamps`, this branch against main `6e4d6d1d`): **the game stamp of the Atari ST only** (`b5cfd4de57c4` to `6116a5b0bb28`); no other machine, no host or build stamp, no quick-state key.

## Atari ST: a key held at F8 and let go before F9 no longer stays down (1.7.5, gate G6)

**What was wrong.** The host sends the guest's keys as changes only. A typed key held when F8 saved the state and released before F9 loaded it was released in the old machine, then
the load brought back a snapshot that holds the key down: the key stayed down in the guest (The Lurking Horror: from the first frame after the load, 0 of 500 frames equal the timeline in which the
key was let go). A key still held at F9 but not at F8 was never pressed again (the host had already sent its press). The pad, the fire button and the mouse buttons are read again every frame and come
back right (checked on Bomb Jack: held and still held, held and released, pressed after, 300 of 300 frames equal the timeline each time, against a control where the holds change it).

**What changes.** After Hatari's restore (the adaptation of `memorySnapShot.c` in `retrorecomp/atarist_hatari.py`), every key that `Keyboard.KeyStates` shows as down gets its break code, as the host
had sent it before the load. In the host adapter (`native/hostkit/adapters/rrhk_atarist.inc`), a state load makes the adapter wait three frames (Hatari restores inside the next frame) and then forget what
it had sent, so the keys still held are pressed again. `tools/atarist_keys_check.py` runs the check on executables a conversion delivered (`--pad` on Bomb Jack, `--keys` on The Lurking Horror). **Results on the fixed build** (14 November 2026, Windows, Bomb Jack
and The Lurking Horror converted from this branch at the quick level, headless): the pad cases still 300 of 300 frames equal the timeline each (control: the holds change it), and the key held at F8 and
released before F9 **500 of 500 frames equal the timeline** (the 1.7.4 build, the same check: 0 of 500; the same check with no key held: 500 of 500).

**Stamps** (`compilation_inputs.role_stamps`, this branch against main `6115b82d`): **the Atari ST game stamp** (`08644c6cc052` to `b5cfd4de57c4`: `atarist_hatari.py` is one of its inputs) **and its host
stamp** (`ef245155bc7c` to `fd8405ed4de4`: the adapter); no other machine, no build stamp, no quick-state key (a state is tied to the build that wrote it and is refused between builds, as after any reconversion). **The engine identity of the shared
paths does not move** (`atarist_knowledge.GENERATOR_REVISION` stays 1): the generated native code and the guards are the same, so no path qualified for it waits again; `tests/atarist_generator_pins.json`
follows the new text of `atarist_hatari.py`, the one thing that test pins. The seven games delivered for the owner's play keep their stamp: the fix only touches a key held across F8.

## MSX and MSX2: the mapper probe of battery-backed boards, the exit panel and the exit from the experimental status (1.7.5)

**What changes.** The mapper probe of an ASCII cartridge runs the reference with a blank SRAM behind every bank value past the cartridge
(`--sram-probe` of `msx_reference_main.c`): the game's writes to that SRAM are counted apart (`sram_writes`) instead of as writes the cartridge
would ignore, and one register write is no longer evidence when another candidate's run made two (`msx_build.choose_mapper`). Deep Dungeon
(ASCII 8, 2 KiB SRAM) was read as ASCII 16 and Super Daisenryaku (ASCII 16, 2 KiB SRAM) as ASCII 8; both convert with their own mapper now,
and the sixteen other cartridges probed keep their choice. Five risk cases each for the MSX and the MSX2 join `tools/campaign-risk-cases.json`,
and the campaign's MSX share folder is `msx1`. Path sharing is declined for the MSX and the MSX2 (`DECLINED['path_sharing']`; the evidence is in
[MSX.md](MSX.md#7-where-it-stands-in-the-qualification)), so nothing of the base changes for them. The MSX2 profile's note says its clock's battery
memory is not kept.

**Hot path:** none; the probe runs before the conversion, on the reference only.

**What moves:** the MSX, MSX2 and MSX2+ game stamps (`msx_build.py`, `msx_conversion.py`, `msx_reference_main.c`, `systems/msx.py`). No other
machine's stamp moves (checked against `v1.7.4` and main with `RetroRecomp.py _compilation-stamps`). A previous export of an ASCII cartridge whose
probe now chooses another mapper was built with the wrong one: convert it again (Deep Dungeon and Super Daisenryaku among the panel's).

**Status.** The MSX and the MSX2 are supported from 1.7.5, on the owner's decision of 14 November 2026 after his play test (the owner-acceptance
table of [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)); the MSX2+ stays experimental. The status lives in `retrorecomp/systems/msx.py`,
which the three profiles share, so the change moves the MSX, MSX2 and MSX2+ game stamps once more; the 1.7.5 update handles it as for the PC
Engine, and the delivered exports are not converted again. `tools/status_lint.py` no longer reads the page name `MSX.md` in a link as the
MSX (the three profiles share their page).

**Quick states:** the layout is unchanged (`msx-state-5`).

## Every machine: a machine's own row on a player's gamepad page (1.7.5)

The shell gains `RrhkMachine.pad_rows` ([HOST_KIT.md](HOST_KIT.md#d22), D22): rows of a machine at the top of one player's
gamepad page. The Amiga's Mouse port row uses it (its adapter, on the Amiga's own branch); no other machine declares one.

* **Stamps.** The host stamp of all 20 profiles moves (`hostkit/hostkit.h`, `hostkit/hostkit_internal.h`, the shell's
  `rrhk_menu.c`, `rrhk_events.c`, `rrhk_input.c`, `native/retro_menu.c` and `retro_menu.h` for the two port icons,
  `runtime_catalog.inc` and the seven locale files); no game or build stamp, no quick-state key (none of these files fixes a
  state layout).
* **What players see.** Nothing on a machine without a row; on the Amiga, once its adapter declares it, the Mouse port row.
* **Texts.** Four new entries in the five game languages: "Mouse port", "Auto (last used)", "Mouse", "Pad 2".
* **Checks.** `tools/hostkit_capabilities_selftest.py` run 8: the row on player 2's gamepad page only, values chosen and wrapped,
  the controls below it still bound by F2 (271 checks).

## Every machine: row icons in the menus, Quick save and Quick load on the gamepad (1.7.5)

The player shell changes on every machine at once ([HOST_KIT.md](HOST_KIT.md#d20), decisions D20 and D21): each row of the
control, options and graphics pages has its icon, and player 1's gamepad page binds Quick save and Quick load.

* **Stamps.** The host stamp of **all 20 profiles** moves; no game stamp and no build stamp moves, so every export of 1.7.4 is
  upgraded without rediscovery. Files: `native/retro_menu.c`, `retro_menu.h`, `game_options.h`, `game_options_checks.c`,
  `runtime_catalog.inc`, `hostkit/hostkit.h`, `hostkit/hostkit_internal.h` and the shell's `rrhk_main.c`, `rrhk_menu.c`,
  `rrhk_options.c`; the seven locale files. Adventure (ScummVM) is among them because its profile lists the shared host files,
  although its games do not link the kit: nothing changes in them.
* **What players see.** An icon before every row of F2's control pages, the options page and the F3 graphics page; on player
  1's pages two rows more, **Quick save** and **Quick load** (F8 and F9 on the keyboard page). A control page with more than
  fifteen rows scrolls, as since 1.7.0.
* **Quick states.** The shell's change moves nothing in a state. The Mega Drive and Super Nintendo keys hashed every listed
  file directly below `native/`, the menus' included; spec/state-key-175 makes them hash only the files that fix the state
  layout, so that this section moves no key. Measured against that main before merging.
* **Preferences.** Two keys added, `[<Console>.Options] quick_save_pad` and `quick_load_pad` (button masks, missing =
  unassigned): a file of 1.7.4 loads unchanged. An export of 1.7.4 reading a file written by 1.7.5 ignores them.
* **Texts.** Six new entries in the catalogue of the five game languages (and in the seven locale files): "Quick save", "Quick
  load", their two hold hints, "Already used by %s" and "F8 and F9: fixed keys".
* **Triggers.** L2 and R2 (axes in SDL) count as buttons in the four combinations, alone or with others, with a hysteresis
  (pressed past 16000, released under 8000); the shell's game rows and speed controls read them through the same function. A
  trigger used by a combination is no longer a speed control. Masks keep the triggers in bits 24 and 25. A game control
  may be bound to L2 or R2 on every machine (until 1.7.4, the PlayStation and the Nintendo 64 only): F2 captures it, the
  preferences keep it (`RRHK_PAD_LEFT_TRIGGER` 64, `RRHK_PAD_RIGHT_TRIGGER` 65, as before), play reads it with the same
  function; a trigger bound to a control is no longer a speed control, an unbound one still is.
* **Per-frame cost.** Two more combination checks per frame, beside Quit and Restart (mask comparisons on player 1's pad); not
  measured on its own, covered by the release's frame-cost comparison.
* **Checks.** `tools/game_options_selftest.py` (defaults, fixed keyboard rows, refusal, the two holds once each, persistence)
  and `tools/hostkit_capabilities_selftest.py` (247 checks: binding on a virtual pad, refusal, save and load held in play,
  nothing inside a menu, a control page of 24 rows), with the portable toolchain.

## Exports of 1.7.3 in 1.7.4

1.7.4 is the release after 1.7.3 (published on 13 November 2026). This section is the index of its changes, one line per section below (or per page when a change has no
section here), with the stamps that section says move. Each section computed its stamps for its own change alone, on the tree of its branch; the totals are under the table and were
computed on `main` on 13 November 2026 (`ddfeb018`).

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [68000 machines: the decimal instructions follow Moira on every operand](#68000-machines-the-decimal-instructions-follow-moira-on-every-operand-174) | the Mega Drive, the Neo Geo, the CPS-1, the CPS-2 and the X68000 (their generated code changes; `GENERATOR_REVISION` of the CPS-1 and the X68000 raised) | none | **the X68000 key moves** (it hashes the generated `m68kcpu.c`); the others do not |
| [Mega Drive: what the report says](#mega-drive-what-the-report-says-174-gates-g2-and-g15) | the Mega Drive, the Super Nintendo, the Neo Geo, the CPS-1, the CPS-2, the PC Engine and the PlayStation (`console16.py`) | none | none |
| [Every machine: the menus drawn again, F2 as tiles, "Quit?", the opening plates and a stretched F4 mode](#every-machine-the-menus-drawn-again-f2-as-tiles-quit-the-opening-plates-and-a-stretched-f4-mode-174) | none | **the host stamp of every profile** (the host kit's shell, `retro_menu.c`, `game_options.h`, `runtime_catalog.inc`, `display_settings.h`) | **the Mega Drive and Super Nintendo keys move** (they hash `retro_menu.c`, `retro_menu.h`, `game_options.h`, `runtime_catalog.inc`), and the Amiga, Atari ST and Nintendo 64 keys (every input, the host's included); the others do not |
| [MSX2+: a third profile of the MSX family, with the V9958](#msx2-a-third-profile-of-the-msx-family-with-the-v9958-174-experimental-step-1) | the MSX and the MSX2 (their files); the MSX2+ is new | none | **the MSX and MSX2 states are refused** (layout `msx-state-4`) |
| [MSX2+: disk games](#msx2-disk-games-174-experimental-step-2) | the MSX, the MSX2 and the MSX2+ (`msx_fdc.c`, `msx_disk.py`) | none (`rom_sources.py` is in no stamp) | **the MSX and MSX2 states are refused** (layout `msx-state-5`) |
| [MSX and MSX2: the cartridge's battery SRAM is kept, the common report has the counts](#msx-and-msx2-the-cartridges-battery-sram-is-kept-the-common-report-has-the-counts-174) | the MSX and the MSX2, and **every machine that uses `conversion_gates.py`** (all but the Super Nintendo, the Game Boy Advance and ScummVM); the PC Engine's own conversion; no other game changes | none | **the MSX and MSX2 states are refused** (layout `msx-state-3`, the SRAM), and the Amiga, Atari ST and Nintendo 64 keys move (every input); the others do not |
| [Game Boy Advance: the delivered file is replayed against the player as built, the player can write a row per frame, a heal count in the report](#game-boy-advance-the-delivered-file-is-replayed-against-the-player-as-built-the-player-can-write-a-row-per-frame-a-heal-count-in-the-report-174) | the Game Boy Advance only | none | no key of ours: a state is the engine's own container; a state of a game converted before may be refused |
| [Atari ST: the root of a disk is read as the TOS reads it, two names more among the utilities, the interpreted instructions listed by address, the known stops in the report](#atari-st-the-root-of-a-disk-is-read-as-the-tos-reads-it-two-names-more-among-the-utilities-the-interpreted-instructions-listed-by-address-the-known-stops-in-the-report-174) | the Atari ST only | none | the Atari ST key moves |
| [Commodore Amiga: route scripts in LF on every system, the long route's script digest in the report](#commodore-amiga-route-scripts-in-lf-on-every-system-the-long-routes-script-digest-in-the-report-174) | the Amiga only | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: Another World and Lemmings answer their first screen; every route of such an install starts with the answer](#commodore-amiga-another-world-and-lemmings-answer-their-first-screen-every-route-of-such-an-install-starts-with-the-answer-174) | the Amiga only (the routes of Another World, Lemmings and Monkey Island 2 change) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: quick states carry a checksum and the install's identity; damaged ones are refused](#commodore-amiga-quick-states-carry-a-checksum-and-the-installs-identity-damaged-ones-are-refused-174-g6) | the Amiga only | none | **every Amiga state is refused** (format `RRAMIGA-STATE-3`) |
| [Sharp X68000: a game opened through a linked folder starts](#sharp-x68000-a-game-opened-through-a-linked-folder-starts-174) | the X68000 only (`payload.c`, `media_session.c`, `tools/x68000_reference.py`) | none | none (the key hashes neither file) |
| [Sharp X68000: a game that asks for its system disk again gets it back](#sharp-x68000-a-game-that-asks-for-its-system-disk-again-gets-it-back-174) | the X68000 only (`media_session.c`, `media_session.h`) | none | the X68000 key moves (`media_session.h`), as it already does in 1.7.4 |
| The converter window on Linux: a context menu closes when you click elsewhere (no section of this page; commit `e2512ecc`) | none (interface code) | none | none |
| The Mega Drive's native test harnesses link with the portable toolchain, Visual Studio only as a fallback (no section of this page; merge `8f0c85c9`) | none (tools) | none | none |
| Licences: the m68k-recomp-core author's permission for the Atari ST in `licenses/` and the third-party notices (no section of this page; commit `71c6acec`) | none (embedded in no game; `stamp_inputs.NOT_INPUTS`) | none | none |
| Tests: two failures seen only in the public CI of 1.7.3 (no section of this page; commit `96a70fa0`) | none | none | none |
| Qualification: the letters of the MSX, MSX2, MSX2+, Atari ST, Mega Drive, Game Boy Advance and Amiga columns ([QUALIFICATION.md](QUALIFICATION.md); no section of this page) | none | none | none |

Taken together (`compilation_inputs.role_stamps` of the twenty profiles, the tree of `v1.7.3` against `main`, Windows, Python 3.14): **the game stamp of every
profile but Adventure (ScummVM) moves**: the Master System, Game Gear, Game Boy, NES, Nintendo 64 and PlayStation through `conversion_gates.py` (and the PlayStation through
`console16.py`), the others through their own changes as well; **the host stamp of every profile moves**, with the new in-game interface; **no build stamp moves**. The MSX2+ is new.

| Machine | Game stamp (v1.7.3, now) | Host stamp | Build stamp |
| --- | --- | --- | --- |
| Master System | `0f2ae3577f5f`, `da7740751f6c` | `afcd7d80d268`, `9c85ab2c271f` | `fe2d99b3cd5e` (same) |
| Game Gear | `f6156c79361a`, `5659d9208ad1` | `1a50c71be834`, `207706f2e7e6` | `f5671c38cf26` (same) |
| Game Boy | `fda8a848fcba`, `4a7ee6ffd023` | `b0c6d1f25dcb`, `b5b3db390890` | `819a054ad881` (same) |
| NES | `d003f9637777`, `0766ec8cacdf` | `aace3c47c69a`, `d104374c07dd` | `8e0941f93b43` (same) |
| Mega Drive | `fcf472f6e2b0`, `99b2890365d8` | `ae954d97ef21`, `51731b499338` | `9615ff2e96c8` (same) |
| Super Nintendo | `830816cf1a5d`, `70b9bd7f54b0` | `1338832835c7`, `c18fd880c901` | `3f0a58ad3c7c` (same) |
| Neo Geo | `296e61d8c8b5`, `10c2a91887ed` | `209363c3cb2d`, `3fba6ce0ccc0` | `110349f043bd` (same) |
| X68000 | `6a1a3e6fffa6`, `4b3544e4c896` | `cd36f942cda8`, `f797a5fe02b9` | `5903c0449429` (same) |
| CPS-1 | `5bad58285e1e`, `d477757abcb7` | `1744a86d265c`, `b1d84d7c729a` | `2782cd370f91` (same) |
| CPS-2 | `3d06a5ebcc85`, `e87153ef3f90` | `5f073fe7a9ca`, `2d378c71769a` | `81a51ad49349` (same) |
| PC Engine / TurboGrafx-16 | `dc4e67408d8f`, `467ee58b350b` | `20772c959102`, `ee9194a1d5cc` | `66d912662e5c` (same) |
| Game Boy Advance | `20b869ddcba2`, `f65705900b6a` | `287e639d641a`, `3f8e2ffea164` | `6b70933a9b0a` (same) |
| Amiga | `f069a288af8a`, `b9c3b53105d9` | `7d590498bb06`, `ec0dd3422e72` | `92ca8a0c142c` (same) |
| Atari ST | `6c70ccd1ff7c`, `f414185b00f5` | `c1f3ab554861`, `71e4d66f2a87` | `54b75964897d` (same) |
| Nintendo 64 | `77b096906adf`, `b2f1227b519d` | `93684dc83103`, `b7e3362c659a` | `4f6fedf926c7` (same) |
| Adventure (ScummVM) | `7e79677b16a3` (same) | `2e274a46f2af`, `73f0cabdf927` | `05417bbcea96` (same) |
| Sony PlayStation | `c6a915039614`, `65cfde0bce50` | `34ac75fcabae`, `c6229c50d0ee` | `b6c9cf73b176` (same) |
| MSX | `5ad96cd2add4`, `15a037262516` | `7f3fdbbcf3d1`, `7f2e26ded315` | `3e7de8099a99` (same) |
| MSX2 | `cbb66977125c`, `2ffee6245075` | `e75758647762`, `5a5bc27e0c7c` | `d2329c8c61ad` (same) |
| MSX2+ | `8ae143afa6f8` (new) | `ccd13cd7df54` (new) | `88e08041d92f` (new) |

(First twelve hexadecimal digits of each stamp.) `LEGACY_GAME_STAMPS` stays empty. **So every export of 1.7.3 is converted again once at the upgrade**, at the quick level,
from its learned paths, and the window offers it, **except the games of Adventure (ScummVM)**, which are only upgraded (rebuilt with the new host files, no
rediscovery; they look the same, as ScummVM draws its own menus). The shared paths of the base are kept: they are qualified by the recompiler's revision, not by this stamp.

**Quick states.** The **Mega Drive and Super Nintendo keys move**: they hash their listed native files, which the new interface changes (`retro_menu.c`, `retro_menu.h`,
`game_options.h`, `runtime_catalog.inc`). The **Amiga, Atari ST and Nintendo 64 keys move**: each takes every input of its machine, the host's included; the Amiga's
state file also has a new format (`RRAMIGA-STATE-3`, with the install's identity and a checksum). The **X68000 key moves**: it hashes the generated CPU code, which the
decimal instructions change. The **MSX and MSX2 states are refused**: their layout went from `msx-state-2` to `msx-state-5` (the SRAM, the port F4h, the disk controller).
A quick state of 1.7.3 of those eight machines is refused cleanly (no compatibility key is carried, [GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state. The keys of
the NES, the Neo Geo, the CPS-1, the CPS-2, the PC Engine and the PlayStation hash none of the files that changed, so their states of 1.7.3 load in the rebuilt export; the Master
System, Game Gear and Game Boy have no such key. A quick state of the Game Boy Advance is the engine's own container, with no key of ours; its section says a state of a game
converted before may be refused. The MSX2+ is new. **Cartridge saves** are kept on every machine (the MSX and MSX2 now keep the battery SRAM of their ASCII cartridges); the game
saves of Adventure (ScummVM) are ScummVM's own. A game of 1.7.3 that reads the stretched F4 mode (`display_mode` 3) written by 1.7.4 opens in a window.

## Sharp X68000: a game opened through a linked folder starts (1.7.4)

Every X68000 game, those of earlier releases included, refused to start when its folder was reached through a link (a symbolic link, a junction, a drive
letter or a library folder that points elsewhere): it stopped with "Cannot prepare private game data (linked path, changed firmware, or another running
copy)". The host checked every folder from the root of the drive down to the game's data, and refused a link anywhere on the way.

- **What is checked now.** Only the game's own data: `datas`, `games`, `x68-<identity>` and what is under them, on Windows (no reparse point) and on Linux
  (`lstat`, no symbolic link). The folders above the executable's are the player's and are never inspected; the executable already runs from there. A link
  inside the game's data is still refused, as are a hard link in place of a file and a second running copy (the lock).
- **The media session** (`media_session.c`) checks its files the same way, from the folder that holds the media folder down. The converter's staging
  (`tools/x68000_reference.py`) checks from the output folder down, so a conversion whose output sits below a linked folder works too.
- **Proof.** Twins, converted from this tree: 30 headless frames exit 0 from its folder and from the same folder reached through a drive-level symbolic link, and
  exit 1 with the same message when `datas\games` is made a junction. Tests (`test_x68000_payload`, `test_x68000_media_session`, `test_x68000_reference`) build a
  linked parent (a junction on Windows, a symbolic link elsewhere) and show the start, and keep refusing a link at `datas`, `games`, `x68-<identity>`,
  `media` and `system`; they fail on the code of `4d7f4b65`.
- **Stamps** (`compilation_inputs.role_stamps`, this branch against `4d7f4b65`): **the game stamp of the X68000 only**; no host or build stamp; the quick-state key
  does not move (it hashes `media_session.h`, not these files). Only the X68000 has this check; the other machines' runtimes refuse no link in a folder above their data.

## Sharp X68000: a game that asks for its system disk again gets it back (1.7.4)

The automatic disk policy ([X68000.md](X68000.md#automatic-disk-changes)) never offered back the disk the game had just ejected. Lagoon ejects its System disk and
asks for a user disk or the System disk again; the policy offered the three data disks, the game refused each one, and FDD0 stayed empty under the message.

- **What changes.** The ejected disk is no longer excluded: it comes last, after every other disk of the set was refused. A blink request still never takes
  the other drive's disk, and a disk refused twice still ends the request with the drive empty. Nothing changes for a request that an earlier disk answers,
  which is every request the panel's routes reached (Metal Sight, Power Unit; Choujin and Super Hang-On make none): only a request in which every other disk
  was refused is affected, and that one used to leave the drive empty.
- **Proof.** Lagoon's keyboard route, before: System ejected at frame 1968, Disk 1, 2 and 3 refused, FDD0 empty with the message at frame 2600. The same
  route with the System disk put back by hand (and no key after frame 2200) reaches play at frame 4000; with this change the policy puts it back itself.
  The authored media-session harness checks the new order (the ejected disk offered last, then the request exhausted).
- **Stamps:** the game stamp of the X68000 only (`media_session.c`, `media_session.h`); no host or build stamp. The X68000 quick-state key moves (it hashes
  `media_session.h`), as it already does in 1.7.4; the format of a pending request in a state is unchanged.

## 68000 machines: the decimal instructions follow Moira on every operand (1.7.4)

`ABCD`, `SBCD` and `NBCD` on operands that are not decimal digits are left undefined by the manual; the four 68000 machines gave
their own answer, and 22 vectors of `tests/fixtures/m68k-groups` (`ABCD` 2, `SBCD` 2, `NBCD` 18) disagreed with it. They now follow Moira
(MIT, the 68000 of vAmiga) on the result and on the five flags X, C, N, Z and V, register and memory forms, written from its behaviour in our own
code (`retrorecomp/megadrive_rules.py` state rules 4 to 8, reached by the Neo Geo, CPS-1 and X68000 native steps through
`retrorecomp/m68000_state_rules.py`; the Musashi reference of those three through `retrorecomp/musashi_fixes.py`, 20 handlers). A valid
decimal operand gives the same result as before; V, which the native steps always cleared, now takes Moira's value (no hardware test or
documented source says otherwise; the manual calls it undefined).

- **Evidence** (`tools/megadrive_moira_vectors.py` with `native/md_bcd_checks.c`, a real run of Moira, portable toolchain): every operand pair,
  X and Z of each instruction (1,050,624 states), **0 differences** on the result and the five flags, on the Mega Drive's native steps and on its
  reference path (before: 41,616, 36,864 and 704 states outside V; 4,288 to 147,776 on V alone). `m68k-groups`: **2,895 of 2,895** vectors whole on the
  Mega Drive, the CPS-1, the X68000 and the Neo Geo, native and reference alike (before 2,873); both deviation lists are empty. The vectors come
  from MAME and Moira is a software model: neither is silicon.
- **What moves:** the generated code and the **game stamps of the Mega Drive, the Neo Geo, the CPS-1, the CPS-2 and the X68000**
  (`tools/std_baseline.py`; no host or build stamp). Of the quick-state keys, only the X68000's moves: it hashes the generated CPU code
  (`m68kcpu.c`) that the Musashi fixes change; the Mega Drive, Neo Geo, CPS-1 and CPS-2 keys hash none of the files changed; `GENERATOR_REVISION` of `cps1_knowledge.py` 13 to 14 and of
  `x68_knowledge.py` 1 to 2, with `tests/cps1_generator_pins.json` and `tests/x68_generator_pins.json`. Existing exports of these five machines are
  converted again in full. A game that never runs a decimal instruction on a non-decimal digit does the same thing as before.
- **Left as listed:** the same bench found that on 16 forms with no vector (`ADDI`, `SUBI`, `ANDI`, `ORI`, `EORI` `.L` and `CMPI` on `-(An)` and
  `(d8,An,Xn)`) the Mega Drive's first read comes two clocks later than Moira's (the same total clocks and data); and that Moira writes the high word of
  a long read-modify-write first where the MAME vectors write the low word first. Neither is changed (no vector for the first, the vectors win on the
  second).

## Mega Drive: what the report says (1.7.4, gates G2 and G15)

One writer change of `retrorecomp/console16.py` and `console16_optimization.py` (commit `50ce0d5f`): the report of a Mega Drive conversion now writes
`independent_cpu_oracle: false`, a `qualification_scope` with `universal_zero_fallback_claim: false`, `cpu_agreement`, the sound and main CPU's word over
every route, `native_percentage_scope`, `native_coverage` and a closing "ready (no interpreter on the routes played | interpreter fallback reported)" line;
the per-route line gives the native side. The state schema, machine and ROM identity, the ordinary saves (supported, scope, path), two players and the
pad or gun, and the SDL revision are recorded; a field that would claim a tool proof stays empty unless this conversion ran it. The common report reads
the route hashes, the main CPU's mode and share and the build fields (`report_schema.py`, an interface module). The Super Nintendo shares the writer: its
`audio_cpu` is now the word over every route, it gains `native_percentage_scope`, and two log lines change wording. **Game stamps that move:** the Mega Drive,
the Super Nintendo, the Neo Geo, the CPS-1, the CPS-2, the PC Engine and the PlayStation (`console16.py` is one of their inputs); no host or build stamp.
The window's fallback line of the machines counted in instructions says "on the tested routes, at most" and "hardware unverified" (interface strings, no stamp).

## Every machine: the menus drawn again, F2 as tiles, "Quit?", the opening plates and a stretched F4 mode (1.7.4)

The player shell changes on every machine at once ([HOST_KIT.md](HOST_KIT.md#d15), decisions D15 to D19): F2 opens a menu
of tiles, Esc and the Quit combination ask "Quit? No / Yes", notices are plates, each game says its keys when it opens, the
menus get icons, block letters and key caps, and F4 gains a fourth mode, stretched fullscreen.

* **Stamps** (`compilation_inputs.role_stamps`, compared with main `f57eb9e3` on Windows). The files changed are host inputs
  (`stamp_inputs.HOST_NATIVE`): `native/retro_menu.c`, `retro_menu.h`, `game_options.h`, `runtime_catalog.inc`,
  `display_settings.h`, `display_settings_checks.c`, `hostkit/hostkit.h`, `hostkit/hostkit_internal.h` and the shell's
  `rrhk_main.c`, `rrhk_menu.c`, `rrhk_events.c`, `rrhk_options.c`, `rrhk_input.c`, `rrhk_video.c`, `rrhk_pointer.c`. The **host stamp moves for all twenty profiles**: sms, gg, gb, nes, md, snes, ng, cps1,
  cps2, pce, gba, amiga, atarist, n64, psx, msx, msx2, msx2plus, x68 and scummvm. **No game stamp and no build stamp moves.**
  An export of 1.7.3 is **upgraded** (rebuilt from its learned paths, no rediscovery), as for any change of the shell.
  ScummVM's games do not use the kit (their menus are ScummVM's own), but their host stamp lists the same files: they are
  upgraded too, and look the same afterwards.
* **What players see** (every machine on the kit; nothing changes in ScummVM's games): F2 opens the tiles; Esc in play and
  L3+R3 ask "Quit? No / Yes"; a plate at the bottom of the picture for about 4.5 s when the game opens (F1, F2, Esc; with a
  gamepad, its Quit and Restart combinations; on a computer, who has the keyboard), which the new **Start-up reminders** row
  of the options page turns off; F4 gains a **stretched** fullscreen mode after fit (the whole screen, the aspect ignored),
  and names each mode in a notice; notices on a dark plate; the help, control pages, options, graphics and gun pages with the
  mark, block letters, icons and key caps; gamepad buttons named as printed on a pad. The Master System, Game Gear and MSX
  adapters still post their own opening notice (2.4 s), which shows above the kit's plates until their adapters drop it
  (adapter change, not in this step).
* **Quick states of the Mega Drive and the Super Nintendo.** Their state key hashes the listed files directly below `native/`
  (`compilation_inputs.state_native_files`, read by `console16_state.write_config`), which include `retro_menu.c`,
  `retro_menu.h`, `game_options.h` and `runtime_catalog.inc`: the key moves, and an F8 state written by 1.7.3 is refused with
  the usual notice ("No compatible quick state to load") instead of being loaded. Cartridge saves are not concerned. No other
  machine's state key reads these files (the CPS-1/CPS-2, Neo Geo, PC Engine, NES, PlayStation and MSX keys hash their own
  machine files; the Master System's `compiler_signature` that lists them is a record of the library, not a state key; the
  X68000's key hashes its own machine files and its generated CPU code), so their F8 states of 1.7.3 still load. The Amiga, Atari ST and
  Nintendo 64 keys take every input of their machine, the host's included (`sdk_stamp`), so they move with this change too (their game
  stamps move in 1.7.4 anyway).
* **Texts.** Thirteen new entries in the catalogue of the five game languages (and in the seven locale files): "Controls",
  "Options", "Help", "Yes", "No", "P%d", "Reset", "Start-up reminders: %s", "Stretched", "F4  Window / Pixel / Fit /
  Stretched", the tiles' hint line and the two lines about a computer's keyboard. Every
  other text is an existing one, drawn differently.
* **F4.** `[<Console>.Video] display_mode` keeps 0, 1 and 2 (window, pixel-perfect, fit) for what they meant, and adds 3
  (stretched); an exported game of 1.7.3 reading a 3 written by 1.7.4 falls back to the window, as for any unknown value.
  Checked: `tools/display_settings_selftest.py` (saved 0 to 3 read as themselves, 4 and -1 as the window, two rounds of F4)
  and the capabilities run (F4 four times, the notice, the whole output, a machine that clamps its former value).
* **Preferences.** One key added, `[Interface] start_help` (the new **Start-up reminders** row of the options page: 0 turns
  the opening plates off; absent or 1, they are shown); none renamed: bindings, combinations and options are read and written
  as before.
* **Unchanged.** What the pages do, the function keys, the pictures the machines produce (the plates and menus are drawn on
  the window after the picture), the headless runs, the routes and their hashes. A hidden-window test run shows no opening
  plate and still stops on Esc or on the Quit combination without a question.
* **Measured.** `tools/hostkit_capabilities_selftest.py` (205 checks: the tiles, the pages opened from them, "Quit?" with No,
  Esc and Yes, the Start-up reminders row and its preference, the four F4 modes) and `tools/hostkit_players_selftest.py` pass with the portable toolchain on Windows. The frame cost of the
  plates and of an open menu was **not** measured; nothing is drawn once the plates are gone and no menu is open.

## MSX2+: a third profile of the MSX family, with the V9958 (1.7.4, experimental, step 1)

**What changes.** The `msx2plus` profile opens as experimental for MSX2+ cartridges ([MSX.md](MSX.md#9-the-msx2-msx2plus)): the MSX2's board
with the V9958 (R#25-R#27, the ID in S#1, YJK and YAE in Graphic 7, the horizontal scroll with MSK and SP2, the command engine in every mode with
CMD) and the port F4h; C-BIOS 0.29a's MSX2+ images come from the same pinned archive. The MSX2 picture's points may be 15-bit colours (bit 15
set); a V9938 never makes one, so an MSX2 game's picture is unchanged (the MSX2 panel converted on this tree is equal to the panel of 13 November
on 15 fields of each of its 12 routes). The status lint and the registry test find a machine name by lookaround, not `\b`, so "MSX2+" is a name
and "MSX2" followed by "+" is another machine; every other name matches as before.

**Hot path:** a V9958 line with a scroll or the mask is drawn up to three times (the background of one or two pages, then the sprites); a V9938
line takes the same path as before.

**What moves:** the MSX and MSX2 game stamps (`msx_machine.c`, `msx_machine.h`, `msx_state.c`, `msx_v9938.c`, `msx_v9938_draw.c`,
`msx_v9938_cmd.c`, `msx_player.c`, `msx_native_main.c`, `msx_reference_main.c`, `msx_state_file.inc`, `rrhk_msx.inc`, `msx_cbios.py`,
`msx_conversion.py`, `systems/msx.py`); the MSX2+ is a new owner of the same files and of `cart_save.c` and `route_start.py`. No other
machine's stamp moves.

**Quick states:** the layout is `msx-state-4` (the port F4h); a state of an earlier build is refused cleanly.

## MSX2+: disk games (1.7.4, experimental, step 2)

**What changes.** The `msx2plus` profile converts disk games: a `.dsk` (720 or 360 KiB) or a set of one to ten, grouped into an M3U whose first
line names the machine ([MSX.md](MSX.md#disks-13-november-2026-branch-specmsx2plus-disk-174)). A disk game needs the player's own MSX2+ BIOS pair
and own disk ROM (a new path option, Options > MSX2+ disk ROM; nothing is shipped). The runtime gains the TC8566AF disk controller in slot 2 with
the disk ROM (`msx_fdc.c`, our own MIT code); the disks are embedded in the game, what a game writes goes to a copy beside its settings
(`datas/games/msx2plus-<id>/disk-N.dsk`), Page Up / Page Down change disk, and the long routes of a multi-disk game insert the next disks. The
report names the disk interface in the cartridge's place and has a `disk_writes` block (what the game wrote, checked in fresh processes).
`tools/msx_write_disk.py` builds an authored disk (our own boot sector, no game data) that writes one sector, which proves the write path
end to end; `tools/msx_fdc_selftest.py` checks the controller alone (a write changes exactly the sectors it is given).

**Shared:** `rom_sources.disk_sets` now groups disk sets for any machine that declares them (`DiskSetKind`: the profile, its suffixes, its
folder, its marker), and an M3U it writes for the MSX2+ starts with `# Retro-Recomp system: msx2plus`; the X68000's M3U bytes are unchanged
(a test pins them) and the Atari ST's sets are untouched. `rom_sources.py` is in no stamp.

**Hot path:** none: the controller is reached only when the program reads or writes its four registers; a cartridge game builds without it
(`RR_MSX_DISKS` is 0) and its loop is unchanged.

**What moves:** the MSX, MSX2 and MSX2+ game stamps (`msx_fdc.c` and `msx_fdc.h` are new files of the three; `msx_machine.c`,
`msx_machine.h`, `msx_cart.c`, `msx_glue.inc`, `msx_player.c`, `msx_state.c`, `msx_route.inc`, `msx_native_main.c`,
`msx_reference_main.c`, `msx_build.py`, `msx_conversion.py`, `msx_routes.py`, `systems/msx.py`, and the new `retrorecomp/msx_disk.py`). No other machine's
stamp moves.

**Quick states:** the layout is `msx-state-5` (the controller and the disk in the drive); a state of an earlier build is refused cleanly.

## MSX and MSX2: the cartridge's battery SRAM is kept, the common report has the counts (1.7.4)

**What changes.**
- **Battery SRAM** (gate G7). An ASCII 8 KiB or ASCII 16 KiB cartridge whose game selects a bank past its image (the bit above the
  bank number that its wiring uses for the SRAM: bit 5 on Xanadu, bit 7 on Royal Blood, bit 4 on Hydlide 2) gets its SRAM: the
  conversion finds the bit from the bank values the game writes while the start is chosen, then chooses the start again with it.
  The SRAM (8 KiB on ASCII 8, 2 KiB repeated over the page on ASCII 16) is readable where it is selected and written only in
  8000h-BFFFh. The player keeps it in `datas/saves/<game>-<cartridge>.rrsram` through the shared `native/cart_save.c` (the Mega
  Drive's, Super Nintendo's and PC Engine's), loaded at start and written two seconds after the game last wrote it and when it
  closes; a file it cannot use is set aside, never deleted. Each such conversion checks it on the delivered file in fresh
  processes (no file, a valid file, eleven damaged files, what the play route wrote surviving into the next process). Dragon
  Slayer II - Xanadu (Japan), standard level: bit 5 found, the play route writes it, the checks pass, 0 interpreted instructions.
- **The common report** (gate G2): the MSX's final rows also give `native_entries`, `interpreted_opcodes` and
  `interpreter_cycles`, so the report's main CPU block has its counts (they were `null`); `hardware_devices` names the mapper,
  the video chip, the PSG and the SCC; `route_warnings` uses the Master System's rule. The shared reader is unchanged.
- **Shared helpers:** the cartridge-save file format and its damaged copies (`conversion_gates.cart_save_file`,
  `damaged_cart_saves`, `fnv64`) are lifted from `pce_conversion.py`, whose `backup_file` and `damaged_backups` now call them with
  identical results (the PC Engine's tests unchanged).

**Hot path:** no. A cartridge with SRAM reads and writes its SRAM pages through the mapper's path, which only ASCII cartridges with
SRAM take; no other machine's code changes.

**What moves:**
- The MSX and MSX2 game stamps: `native/msx_machine/msx_cart.c`, `msx_machine.c`, `msx_machine.h`, `msx_state.c`, `msx_player.c`,
  `msx_native_main.c`, `msx_reference_main.c`, `msx_headless.inc`, the new `msx_sram.c` and `msx_sram.h`, `retrorecomp/msx_rom.py`
  and `retrorecomp/msx_conversion.py`; `native/cart_save.c` and `cart_save.h` become inputs of the MSX and MSX2 too (their bytes do
  not change, so the Mega Drive's, Super Nintendo's and PC Engine's stamps do not move for them).
- `retrorecomp/conversion_gates.py` moves the game stamps of the machines of `shares:conversion_gates`; `retrorecomp/pce_conversion.py`
  moves the PC Engine's.

**Quick states:** MSX and MSX2 states carry the SRAM: the layout is `msx-state-3`, and a state of 1.7.3 is refused cleanly (the build
binding differs). No other machine's state changes.

## Game Boy Advance: the delivered file is replayed against the player as built, the player can write a row per frame, a heal count in the report (1.7.4)

**What changes.**
- **The delivered file** (gates G5 and G8). The player writes one text line per frame (the frame, the hash of the picture, the hash of the sound of that frame, whether a
  sample was not zero) when `RETRORECOMP_GBA_ROWS` names a file: a test switch, like the player's other `RETRORECOMP_GBA_*` ones, never read in play, and the sound is hashed
  only when the switch is set. After the player is built the conversion runs it on both scenarios, then runs the compressed copy it delivers (`delivery_evidence`, the helper of the
  other machines) and **refuses to publish** a copy whose last picture, frame count or any row differs; a picture that never changes in the generic scenario refuses the
  conversion too. The report gets the liveness of each scenario, `packed_reference_match`, `delivered_file` and `sound_routes`. A conversion takes a few minutes more (two
  runs of the player per scenario).
- **The report counts the heals** the engine did (`healed_native` in the rows and in the log): on Linux the engine's `NOT_STATIC` label also counts a heal.
- **Checks** (tools, not the converter): `gba_fresh_process.py refusals` (damaged quick states refused, a missing one creates nothing) and `route` (a route's last picture, frame count and
  interpreted count); twelve key-script routes and three save scripts in `tools/gba_routes/`.

**Hot path:** no. The player does one `getenv` at start; with the switch unset it does nothing more per frame than before (one pointer test).

**What moves:** the Game Boy Advance **game** stamp only (`20b869ddcba2` on main at the 1.7.3 release, `f65705900b6a` on this branch: `native/gba_machine.cpp`, `retrorecomp/gba_build.py` and
`retrorecomp/gba_conversion.py` are game inputs). The host stamp and the build stamp of the Game Boy Advance do not move, and **no other console's** stamp moves (the stamps of the nineteen
profiles were compared with main `f3479c5a`: only that one differs). `delivery_evidence.py`, `conversion_gates.py` and `resources.py` are untouched. **Existing Game Boy Advance
exports:** the game stamp moves, so a 1.7.3 export is converted in full at its next conversion, from the player's own paths (experimental, private to the player, no frozen legacy stamp). **Quick
states and saves:** the cartridge save is untouched; a quick state of a game converted before may be refused by the build binding (a rule of [UPGRADES](#the-rule-the-previous-release-only)).

## Atari ST: the root of a disk is read as the TOS reads it, two names more among the utilities, the interpreted instructions listed by address, the known stops in the report (1.7.4)

The Atari ST game stamp moves, from `f61238ca2d46` to `f414185b00f5` (measured on main `be170091`; the host and build stamps do not move), so an Atari ST export of 1.7.3 is converted again in
full by the first batch of 1.7.4. What a converted game does is not changed, except where a disk's root was read wrongly or a name is now a utility:

- **The root directory of disk 1 is read after two FATs, as the TOS reads it.** The reader of `atarist_disk.py` believed the BPB's number of FATs, and the TOS takes every floppy to have two. Of the 275 disk 1 images
  of the library tried, 10 declare one FAT and three change: Battle Probe (empty root before; `PROBE.PRG`, started by the desktop autostart, which stays kept only when the reference run shows the boot reached the
  desktop), Pharaoh III (`PHAROAH.TOS`: it starts its menu with the player's own TOS 1.04 and ends in an EmuTOS "Panic: Bus Error") and Trailblazer (`EDITOR.PRG` and `TRAIL.PRG`). The other 272 decide as before.
- **"music" and "editor" are utilities** in rule 2 of the desktop autostart (exact words): Conquests of Camelot starts `SIERRA.PRG` (not `MUSIC.PRG`) and Trailblazer starts `TRAIL.PRG`. The rule stays a guess by name, and the
  player can open another program from the desktop. Language versions, game pairs and Mercenary are still left to the player.
- **Each report lists where the interpreted instructions ran**: `final_checks[].interpreted_sites` (address, opcode, count, most run first), `interpreted_sites_distinct`, `interpreted_sites_unlisted` and `interpreted_sites_complete`
  (the counts add up to the run's total; true on all 47 routes of the panel), asked of the delivered file's runs by the player's option `--interpreted-sites` (a table of 65,536 sites, off in a game that is played). The report also names the
  Shifter/GLUE/MMU and the YM2149 as devices (`hardware_devices`, no counter), the MFP, the IKBD and the WD1772 with its DMA in `machine.other_devices`, keeps the picture changes and the frame of the last one in the
  liveness record, and fills `route_warnings` (the Sega modules' function: a route whose picture stops changing in its first tenth).
- **`atarist_notes.py`: the known stops.** A table, keyed by a dump's SHA-256, of what the routes of the panel run of 13 November 2026 stop on: Another World (code wheel), Carrier Command (manual word), Elite (novella protection),
  Operation Stealth (colour codes), Leader Board (hardware key), Trinity (a resolution the machine does not start in), and Metro-Cross and Pharaoh III (EmuTOS; they start with the player's TOS 1.04). It adds a sentence to
  `route_warnings` and changes nothing a conversion does: no protection is answered, skipped or patched.

**Proof** (Windows, one tree, 13 November 2026): the panel of eight games, converted one at a time from an empty scratch library at the extended level (Lethal Xcess at the thorough level: the second long route changes the disk, and it reaches play);
on all 25 routes the native game and its compressed copy equal the fresh interpreted reference (picture, sound, RAM, CPU registers of every frame) and the state continues in a fresh process on 8 of 8 ([ATARI_ST.md](ATARI_ST.md#3-the-five-measures)). Seven more games
were converted in the same run and are outside the panel; the fifteen exports were delivered to the owner's folder with the same publish step as the batch (each published file's SHA-256 equals the compressed copy the conversion replayed).

## Commodore Amiga: route scripts in LF on every system, the long route's script digest in the report (1.7.4)

**What changes.** The input script of each route (`inputs-<route>.txt`) is written as LF bytes on every system. It used to be
written in text mode, so Windows wrote CRLF. The player reads both the same way, but `final_checks[].script_sha256` of the same
route differed between Windows and Linux. The Lotus 2 witness of 12 Nov showed it: every hash of both routes was equal, and only
these two digests differed. The long routes of `advanced_scan.long_routes` (so `scan.routes` of the common report) now also carry
their `script_sha256`.

**Hot path:** no. Conversion time and the report only. The events, and so the inputs a game receives, are the same.

**What moves:** the Amiga's game stamp (the conversion module); no other console. On Windows, the `script_sha256` of every route
changes once, to the LF file's digest, which is the one Linux already wrote.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: Another World and Lemmings answer their first screen; every route of such an install starts with the answer (1.7.4)

**What changes.**
- **Another World (FR).** Its routes answer the code wheel with the joystick: three submissions at frames 500, 900 and 1300. The
  generic route follows from frame 1500, without mouse events, because the slave maps the left button to the access-code screen,
  which locks a game whose protection has not passed. Headless on the delivered exe, the protection passes and the intro plays to
  the laboratory (5,217 audible frames of 7,000; before, 43).
- **Lemmings (Image).** After its intro, the pointer moves onto "1 PLAYER" and clicks, then the level's briefing is clicked. The
  generic route follows from frame 4800. Headless, level 1 is played from about frame 4,500 on.
- **Every route of an install in `ROUTE_ANSWERS`** now starts with the answer: main as before, and now also the exploration route
  (at least the answer's frames) and the long routes. Monkey Island 2's exploration and long routes change with it.
- Both are the inputs the game's owner would give (the lead, 13 Nov: Monkey Island 2's answer of 1.7.3 is the precedent; a
  protection is never patched or skipped). A route is a scripted input, not gameplay validation.
- **One writer of the routes.** `amiga_conversion.route_events` writes every route, answered or not, for the conversion and for
  `tools/amiga_route_captures.py`. Before, that tool rewrote the routes without the answer, so its pictures of an answered install were
  not of the route the conversion played. It now refuses a route whose rewritten script does not have the report's `script_sha256`.
  The 27 routes of the final panel (13 November, nine installs) give their recorded digests again: the conversion's scripts are unchanged.
- **Known stops in the report.** An install whose routes are known to stop before play is named with its reason in the report's
  `route_warnings` (read into `honesty.route_warnings`), from `amiga_conversion.ROUTE_STOPS`, as the Atari ST does: Monkey Island 2's
  routes end in its opening. Words about a game, never its bytes; no route is chosen from them.

**Hot path:** no. Conversion time only: these three installs run their answer on every route.

**What moves:** the Amiga's game stamp (the conversion module); no other console. The routes, the observed code and the native
counts of Another World, Lemmings and Monkey Island 2 change. The other installs' routes do not.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: quick states carry a checksum and the install's identity; damaged ones are refused (1.7.4, G6)

**What changes.**
- **The quick state file** (`RRAMIGA-STATE-3`, was 2). Its header now has the install's identity (its SHA-256) and a checksum of the
  whole file (FNV-1a 64). A state of another build or install, or one with a changed byte, a cut, or anything added after its end,
  is refused before the machine is touched. The game goes on as it was. The headless player exits 4 on a refused state, as the
  other machines' players do. The F9 page says the state could not be loaded, as before.
- **The conversion** checks quick states with the shared `conversion_gates.check_quick_states`, as the PC Engine and the MSX do.
  The state is saved 600 frames before the main route's end and continued by a fresh process of the compressed copy for those 600
  frames (it was 400). Then 17 damaged copies must each be refused and left byte for byte as they were: empty, header cut, one
  byte short, one byte more, half cut, a flipped bit in the magic, the ABI, the identity, the frame, the inputs, each size, the
  checksum, the resload state, the payload and the last byte, and a text file. Loading a missing state must be refused and create
  nothing. The report's `game_states.validation` carries these results.
- **The bitplane batch at a state** (stage 7's open note). A state taken while a batched line still has bitplane slots to run,
  which can happen when one instruction runs past line 0 before the state, now gives that line back first. The slots this colour
  clock has seen run, and the rest go back to vAmiga's events, which the snapshot keeps (`Agnus::rrBeforeSave`). The display
  self-test takes a state inside a batched line on 6 scenarios: every record is equal to the run with every line on vAmiga's
  events, and leaving the slots out (`--state-fault 3`) is seen on all 6. The rest of the self-test is unchanged (12 + 8
  scenarios, 40 of 40 faults, 0 bus-model differences).

**Hot path:** no. The check runs at a state's save and load only. The bitplane give-back runs only when a state is taken inside a
batched line.

**What moves:** the Amiga's game stamp (the session, the player, the adapter `rrhk_amiga.inc`, the conversion module and the
adaptation of vAmiga); no other console. The host kit's shell is not touched.

**Quick states:** every Amiga state saved before this change is refused cleanly (another format), as the rule of 1.6.5 allows.
Cartridge-like saves (the files an install writes through resload) are not affected.

## Exports of 1.7.2 in 1.7.3

1.7.3 is the release after 1.7.2 (published on 10 November 2026). This section is the index of its changes, one line per section below (or per page when a change has no
section here), with the stamps that section says move. Each section computed its stamps for its own change alone, on the tree of its branch; the totals are under the table and were
computed on `main` on 12 November 2026 (`6bdc7863`).

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [MSX and MSX2: the shared pieces the two new profiles use](#msx-and-msx2-the-shared-pieces-the-two-new-profiles-use-173); the MSX and the MSX2 open as experimental machines | **every machine's game stamp** (`native/gamestate.inc`, `state_envelope.h`, `runtime_feedback.h`), and the PC Engine's own conversion; no game of an existing machine changes; the MSX and the MSX2 are new | none (C-BIOS's notice is the MSX's own) | **the Mega Drive and Super Nintendo keys move**, and the Amiga, Atari ST and Nintendo 64 keys; the others do not; the MSX and MSX2 keys are new |
| [Every console: each game embeds the notices of its own components](#every-console-each-game-embeds-the-notices-of-its-own-components-173) | **every machine's game stamp** (the modules that write the notices) | **the host stamp of every machine, once** (`notices.py`, the notice files each machine owns, `THIRD_PARTY_NOTICES.md` leaving the inputs) | **the Neo Geo key moves** (`neogeo_build.py`), and the Amiga, Atari ST and Nintendo 64 keys; the others do not |
| [Game Boy Advance: the first conversion converges faster, a conversion that differs from the interpreter fails, shared paths](#game-boy-advance-the-first-conversion-converges-faster-a-conversion-that-differs-from-the-interpreter-fails-shared-paths-173) | the Game Boy Advance only | none | no key of ours: a state is the engine's own container (magic, version, the ROM's SHA-1); a state of a game converted before may be refused |
| The command line: `--gba-bios` has its own help text, and a test requires one for every firmware path flag (no section of this page; commit `c93ae7bd`) | none | none | none |
| [Commodore Amiga: what the sweep's bound leaves out is counted](#commodore-amiga-what-the-sweeps-bound-leaves-out-is-counted-173) | the Amiga only | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a border of one colour written four Texels at a time (colour step B)](#commodore-amiga-a-border-of-one-colour-written-four-texels-at-a-time-173-colour-step-b) | the Amiga only | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the texture in the host's order, the picture copied without a swap (colour step D)](#commodore-amiga-the-texture-in-the-hosts-order-the-picture-copied-without-a-swap-173-colour-step-d) | the Amiga only | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: one lookup per hires pixel inside the display window (colour step A)](#commodore-amiga-one-lookup-per-hires-pixel-inside-the-display-window-173-colour-step-a) | the Amiga only | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the sweep's bound shared between images and phases, the Kickstart part removed](#commodore-amiga-the-sweeps-bound-shared-between-images-and-phases-the-kickstart-part-removed-173) | the Amiga only | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the main route presses 1 and 2, and answers Monkey Island 2's protection](#commodore-amiga-the-main-route-presses-1-and-2-and-answers-monkey-island-2s-protection-173) | the Amiga only (the routes of every Amiga game change) | none | the Amiga key moves, as between any two Amiga builds |
| [Amiga, Atari ST and Sharp X68000: the click that captures the mouse stays the host's](#amiga-atari-st-and-sharp-x68000-the-click-that-captures-the-mouse-stays-the-hosts-173) | none | **the host stamps of the Amiga, the Atari ST and the X68000** (`native/hostkit/adapters/rrhk_computer.inc`) | the Amiga and Atari ST keys move (they take every input, the host's included); the X68000 key does not |
| [Mega Drive: a larger player's record, anchored static discovery, and a learning pass when the last one still ran the interpreter](#mega-drive-a-larger-players-record-anchored-static-discovery-and-a-learning-pass-when-the-last-one-still-ran-the-interpreter-173) | **every machine's game stamp** (`native/runtime_feedback.c`, `feedback.py`, the profiles), the Mega Drive's own files too | none | **the Mega Drive and Super Nintendo keys move** (`runtime_feedback.c`), and the Amiga, Atari ST and Nintendo 64 keys; the others do not |
| [Every console: a conversion with its own library reads no player's record of the player's exports](#every-console-a-conversion-with-its-own-library-reads-no-players-record-of-the-players-exports-173) | **every machine's game stamp** (`feedback.py`); no game changes | none | the Amiga, Atari ST and Nintendo 64 keys move; the others do not |
| The Z80 chain: the reference CPU's M1 count is taken back with R where it calls `inc_r` twice for one M1 cycle, for machines with M1 wait states (no section of this page; commit `b9f0d38f`; off for the Master System and the Game Gear) | the Master System and the Game Gear (`retrorecomp/cpu.py`); their output does not change | none | none (they have no key) |
| [Amiga, Atari ST, Nintendo 64, CPS-2, PlayStation, MSX: the build project is removed after publication](#amiga-atari-st-nintendo-64-cps-2-playstation-msx-the-build-project-is-removed-after-publication-173) | none (interface code) | none | none |
| [MSX, MSX2, Atari ST: a free firmware download refused by a mirror is tried three times](#msx-msx2-atari-st-a-free-firmware-download-refused-by-a-mirror-is-tried-three-times-173) | the MSX, the MSX2 and the Atari ST (`msx_cbios.py`, `atarist_emutos.py`); no game changes | none | none |
| [Mega Drive, Super Nintendo, PC Engine: one cartridge-save file for the three](#mega-drive-super-nintendo-pc-engine-one-cartridge-save-file-for-the-three-173) | the Mega Drive, the Super Nintendo and the PC Engine, and the Neo Geo, the CPS-1, the CPS-2 and the PlayStation through `console16.py` (their games do not change) | none | **the Mega Drive and Super Nintendo keys move** (they hash the listed native files); the others do not |
| [PC Engine / TurboGrafx-16: the player's own record, and a start with I after Run](#pc-engine--turbografx-16-the-players-own-record-and-a-start-with-i-after-run-173) | the PC Engine only | none | **the PC Engine key moves** (the bridge files change) |
| [Master System, Game Gear: the Z80 chain's second-machine seams completed](#master-system-game-gear-the-z80-chains-second-machine-seams-completed-173) | **every machine's game stamp** (`core.py`, `native/banked_emitter.inc`); the Master System and Game Gear output is byte-identical | none | the Amiga, Atari ST and Nintendo 64 keys move; the others do not |
| [Atari ST: the player's own record](#atari-st-the-players-own-record-173) | the Atari ST, and the Amiga through the walk they share (`m68k_record_walk.py`; no Amiga output changes) | none | the Atari ST and Amiga keys move (the Amiga's with its game stamp) |
| [Atari ST: a sweep over the memory at the end of the routes](#atari-st-a-sweep-over-the-memory-at-the-end-of-the-routes-173) | the Atari ST, and the Amiga through the same shared walk (no Amiga output changes) | none | the Atari ST and Amiga keys move |
| [Atari ST: the disks in the order their names mean, and a program chosen among several](#atari-st-the-disks-in-the-order-their-names-mean-and-a-program-chosen-among-several-173) | the Atari ST only | none | the Atari ST key moves |
| [Atari ST: Hatari's timer D patch chosen per game](#atari-st-hataris-timer-d-patch-chosen-per-game-173) | the Atari ST only (and the Hatari adaptation digest, so the machine core is built again once) | none | the Atari ST key moves |
| [Mega Drive: the limits of the learned code are counted, never silent](#mega-drive-the-limits-of-the-learned-code-are-counted-never-silent-173) | the Mega Drive, and the Super Nintendo, the Neo Geo, the CPS-1, the CPS-2, the PC Engine and the PlayStation through `console16.py` (their output does not change) | none | **the Mega Drive key moves** (`md_backend.c`); the others do not |
| [Neo Geo: the code the reference runs could not keep is counted and reported](#neo-geo-the-code-the-reference-runs-could-not-keep-is-counted-and-reported-173) | the Neo Geo only | none | **the Neo Geo key moves** (`native/neogeo_reference.c`) |
| [Super Nintendo: the rows the RAM-code limit leaves out are counted](#super-nintendo-the-rows-the-ram-code-limit-leaves-out-are-counted-173) | the Super Nintendo, and the Mega Drive, the Neo Geo, the CPS-1, the CPS-2, the PC Engine and the PlayStation through `console16.py` (their output does not change) | none | none |
| [Master System and Game Gear: the cap on compiled RAM windows is counted](#master-system-and-game-gear-the-cap-on-compiled-ram-windows-is-counted-173) | **every machine's game stamp** (`core.py`, `library.py`); no game changes | none | the Amiga, Atari ST and Nintendo 64 keys move; the others do not |
| The knowledge exchange: an import of shared paths counts the valid rows a limit leaves out (`knowledge_exchange.dropped`; no section of this page; merge `6d8e27b7`) | none (`knowledge_exchange.py` and `online.py` are out of the stamps) | none | none |
| The converter window: what a sync or an import of shared paths left out is said in one line, in the eight languages (no section of this page; commit `4924c803`) | none (interface strings) | none | none |
| [Master System, Game Gear: the Z80 chain made ready for a second Z80 machine](#master-system-game-gear-the-z80-chain-made-ready-for-a-second-z80-machine-173) | **every machine's game stamp** (`core.py`, `native/banked_emitter.inc`); the Master System and Game Gear output is byte-identical | none | the Amiga, Atari ST and Nintendo 64 keys move; the others do not |
| [Every console: a step still writing goes past its time limit](#every-console-a-step-still-writing-goes-past-its-time-limit-173) | **every machine's game stamp** (`core.py` and `batch.py`) | none | the Amiga, Atari ST and Nintendo 64 keys move; the others do not |
| [Commodore Amiga: Denise's line work by table and by word, Agnus's clock step inlined (Agnus/Denise step 1)](#commodore-amiga-denises-line-work-by-table-and-by-word-agnuss-clock-step-inlined-173-agnusdenise-step-1) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a line's bitplane slots taken in a batch (Agnus/Denise step 2)](#commodore-amiga-a-lines-bitplane-slots-taken-in-a-batch-173-agnusdenise-step-2) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a quiet line's pass in one loop (Agnus/Denise step 3)](#commodore-amiga-a-quiet-lines-pass-in-one-loop-173-agnusdenise-step-3) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: stage 7's bus model in shadow, never in an export (stage 7 checkpoints 0-2)](#commodore-amiga-stage-7s-bus-model-in-shadow-never-in-an-export-173-stage-7-checkpoints-0-2) | the Amiga only (the text of the hooks enters vAmiga's adaptation) | none | the Amiga key moves |
| [Commodore Amiga: the idle disk controller's events caught up (stage 7 checkpoint 3a)](#commodore-amiga-the-idle-disk-controllers-events-caught-up-173-stage-7-checkpoint-3a) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the idle sprites' slots left out of their lines (stage 7 checkpoint 3b)](#commodore-amiga-the-idle-sprites-slots-left-out-of-their-lines-173-stage-7-checkpoint-3b) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: quick states on a frame cut short, and the idle sprites counted once (stage 7)](#commodore-amiga-quick-states-on-a-frame-cut-short-and-the-idle-sprites-counted-once-173-stage-7) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the Blitter served alone on its colour clock, tried and reverted (stage 7 checkpoint 4)](#commodore-amiga-the-blitter-served-alone-on-its-colour-clock-tried-and-reverted-173-stage-7-checkpoint-4) | none: not in any build | none | none |
| [Commodore Amiga: checkpoint 3's counters in the conversion report (stage 7)](#commodore-amiga-checkpoint-3s-counters-in-the-conversion-report-173-stage-7) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| The converter window: a step that reaches its time limit is named in the player's language (no section of this page; commit `976e2a88`) | none (interface strings) | none | none |
| Qualification: the Game Boy Advance's G15 (honesty) is partial ([QUALIFICATION.md](QUALIFICATION.md); no section of this page) | none | none | none |

Taken together (`compilation_inputs.role_stamps` of the nineteen profiles, the tree of `v1.7.2` against `main`, Windows, Python 3.14): **the game stamp of every
profile moves**, through the converter's own build steps (`core.py`, `batch.py`, `native/banked_emitter.inc`) and the player's record
(`native/runtime_feedback.c`, `feedback.py`); **the host stamp of every profile moves**, once, because each game now embeds the notices of its own
components (the click that captures the mouse moves the Amiga, Atari ST and X68000 host stamps as well); **no build stamp moves**. The MSX and the MSX2 are new.

| Machine | Game stamp (v1.7.2, now) | Host stamp | Build stamp |
| --- | --- | --- | --- |
| Master System | `63c93fcb0264`, `0f2ae3577f5f` | `62a7e9f65d83`, `afcd7d80d268` | `fe2d99b3cd5e` (same) |
| Game Gear | `70eafce5937a`, `f6156c79361a` | `fa5e7fa22b05`, `1a50c71be834` | `f5671c38cf26` (same) |
| Game Boy | `b218f94d2c75`, `fda8a848fcba` | `2a0942586a4a`, `b0c6d1f25dcb` | `819a054ad881` (same) |
| NES | `af5a3a096738`, `d003f9637777` | `39c36bfa861a`, `aace3c47c69a` | `8e0941f93b43` (same) |
| Mega Drive | `ed3a49ab59a8`, `fcf472f6e2b0` | `8f4324fbcb85`, `ae954d97ef21` | `9615ff2e96c8` (same) |
| Super Nintendo | `064bd8544d76`, `830816cf1a5d` | `d35383911455`, `1338832835c7` | `3f0a58ad3c7c` (same) |
| Neo Geo | `b45ca489a2c9`, `296e61d8c8b5` | `f1fde4b7a652`, `209363c3cb2d` | `110349f043bd` (same) |
| X68000 | `107b51de2145`, `6a1a3e6fffa6` | `be9dae27aacf`, `cd36f942cda8` | `5903c0449429` (same) |
| CPS-1 | `28dd85714948`, `5bad58285e1e` | `0220746ac9ad`, `1744a86d265c` | `2782cd370f91` (same) |
| CPS-2 | `cb7b5d304275`, `3d06a5ebcc85` | `7889559074ad`, `5f073fe7a9ca` | `81a51ad49349` (same) |
| PC Engine / TurboGrafx-16 | `aa7913b68d39`, `dc4e67408d8f` | `3da7363bd893`, `20772c959102` | `66d912662e5c` (same) |
| Game Boy Advance | `1658c523234f`, `20b869ddcba2` | `7b18d021f143`, `287e639d641a` | `6b70933a9b0a` (same) |
| Amiga | `6854eee76d0e`, `f069a288af8a` | `8ca835ce1027`, `7d590498bb06` | `92ca8a0c142c` (same) |
| Atari ST | `e6f3506a6be7`, `6c70ccd1ff7c` | `3b7c6f50488a`, `c1f3ab554861` | `54b75964897d` (same) |
| Nintendo 64 | `ec87144eb331`, `77b096906adf` | `3c4f6ccca458`, `93684dc83103` | `4f6fedf926c7` (same) |
| Adventure (ScummVM) | `42dfc172e91c`, `7e79677b16a3` | `82088d749a09`, `2e274a46f2af` | `05417bbcea96` (same) |
| Sony PlayStation | `4a3b197254a5`, `c6a915039614` | `5dbdb5df79ca`, `34ac75fcabae` | `b6c9cf73b176` (same) |
| MSX | `5ad96cd2add4` (new) | `7f3fdbbcf3d1` (new) | `3e7de8099a99` (new) |
| MSX2 | `cbb66977125c` (new) | `e75758647762` (new) | `d2329c8c61ad` (new) |

(First twelve hexadecimal digits of each stamp.) `LEGACY_GAME_STAMPS` stays empty. **So every export of 1.7.2, on every machine, is converted again once at the
upgrade**, at the quick level, from its learned paths, and the window offers it. The shared paths of the base are kept: they are qualified by the recompiler's revision, not by
this stamp.

**Quick states.** The **Amiga, Atari ST and Nintendo 64 keys move**: each takes every input of its machine, which moves with the converter's build steps (and the Amiga's
own files, and the Amiga and Atari ST host, change too). The **Mega Drive and Super Nintendo keys move** too: they hash their listed native files, which the shared cartridge-save file and the player's record
(`runtime_feedback.c`) change (and the Mega Drive's learned-code counters). The **PC Engine key moves**: it hashes the bridge files the player's record changes. The **Neo Geo key moves**: it hashes
`native/neogeo_reference.c` (the counted variants) and the code of `neogeo_build.py` (the notices). A quick state of 1.7.2 of those seven
machines is refused cleanly (no compatibility key is carried, [GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state. The keys of the NES, the
CPS-1, the CPS-2, the PlayStation and the X68000 hash none of the files that changed (the X68000's host stamp moves, its key does not), so their states of 1.7.2 load in the rebuilt export; the Master System, Game Gear and Game Boy have no such key. A quick state of
the Game Boy Advance is the engine's own container (magic, version, the ROM's SHA-1), with no key of ours; its section says a state of a game converted before may be refused. The MSX and MSX2 keys are new. **Cartridge saves** are kept on every machine; the game saves of Adventure (ScummVM) are ScummVM's own.

## MSX and MSX2: the shared pieces the two new profiles use (1.7.3)

**What changes.** The MSX and the MSX2 open as experimental profiles ([MSX.md](MSX.md)); nothing of an existing export changes behaviour. What they
share with other machines was lifted out of those machines instead of copied a third time (STANDARDS rule 1), with identical
results, and two shared tables grow:
- **The quick-state envelope** (`native/state_envelope.h`, new): the Master System's 88-byte header, CRC and check-then-apply,
  lifted from `native/gamestate.inc`, which now calls it. The bytes of a Master System or Game Gear quick state are unchanged:
  Alex Kidd in Miracle World, quick states saved by an export built before and after, are equal byte for byte, and the Sega
  quick-state harness passes 6/6 on both.
- **The fresh-process quick-state check** (`conversion_gates.check_quick_states`), lifted from `pce_conversion.check_states`, which
  now calls it with the same texts and the same record.
- **The start chosen on the reference** (`retrorecomp/route_start.py`, new): `choose_start`, `liveness_score`, `divergence`,
  `reach` and `stuck_stretch`, lifted from `pce_conversion.py`, whose functions keep their names as callers. Alien Crush
  (Japan), standard level: the chosen start, every variant's numbers, the route scripts and `game_states` are equal before and
  after the three lifts.
- **The feedback kinds** (`native/runtime_feedback.h`): `RR_FB_MSX` 26 and `RR_FB_MSX2` 27, and `RR_FB_MAX_KIND` 27.

**Hot path:** no. The Master System's generated glue calls the same envelope code through one more function; the PC Engine's
changes are in its Python conversion only.

**What moves:**
- `native/gamestate.inc` and `native/state_envelope.h` are game-stamp inputs of every console (`ALL`): **every console's game
  stamp moves**.
- `native/runtime_feedback.h` is a game-stamp input of every console: **every console's game stamp moves** (the same release).
- `retrorecomp/conversion_gates.py` moves the game stamps of the machines of `shares:conversion_gates` (the Master System, Game
  Gear, Game Boy, NES, Mega Drive, Neo Geo, X68000, CPS-1, CPS-2, PC Engine, Amiga, Atari ST, Nintendo 64, PlayStation, and
  now the MSX and MSX2).
- `retrorecomp/pce_conversion.py` moves the PC Engine's game stamp; `retrorecomp/route_start.py` is a new game input of the PC
  Engine, the MSX and the MSX2.
- No other machine's host stamp moves: C-BIOS's notice (`licenses/cbios.md`) is an optional notice of the MSX and MSX2
  profiles only (embedded in a game that boots C-BIOS), and THIRD_PARTY_NOTICES.md is no longer a stamp input.

**Quick states:** the bytes of a state do not change on any existing machine (the Master System's and Game Gear's are equal; the PC
Engine's format is not touched). The Mega Drive and Super Nintendo keys move, because they hash `native/gamestate.inc` and
`native/runtime_feedback.h` among their listed files, and the Amiga, Atari ST and Nintendo 64 keys take every input of their machine: all five
move in 1.7.3 anyway. The PC Engine key hashes none of the files changed. The MSX and MSX2 states are new (layout `msx-state-2`).

## Every console: each game embeds the notices of its own components (1.7.3)

Until 1.7.2 the complete public list, `THIRD_PARTY_NOTICES.md`, was a host input of every console (and was embedded as it stood in
the Master System and Game Gear games), and most licence pages were listed for all consoles. One machine's new row therefore moved
the host stamp of every other machine. From 1.7.3:

- **A game embeds the notices of the components compiled into it, and no other.** The text is built in one place
  (`retrorecomp/notices.py`) from the lists its machine's profile declares: `notice_files` (the machine's engines and chips),
  `optional_notice_files` (only the games that use the part: EmuTOS on the Atari ST, the reused 68000 semantics on the Neo Geo's
  native route) and the player shell's `SHELL_NOTICE_FILES` (SDL2, the xBR filter, the menu fonts, the portable compiler's runtime,
  UPX). Retro-Recomp's own licence is always there. What only the pinned engine carries (a vendored library's licence file, a source
  header) is still read from the engine at its pin and added after the declared files (Mega Drive, Super Nintendo, Neo Geo, CPS-1,
  CPS-2). A declared file that is missing stops the conversion: a notice is never dropped silently. The CPS family's text is
  written by `cps1_conversion.write_notices` over the one `cps1_build.py` still prepares: that file is a pinned generator source, and a
  notice is no reason to raise `GENERATOR_REVISION` and make the qualified CPS paths wait again; its old list goes with the next revision.
- **Each notice file is a host input of the machines that embed it only.** `stamp_inputs.py` lists no licence file any more: it reads
  the same profile lists, so the owners of a notice are exactly the machines that declare it. `THIRD_PARTY_NOTICES.md` stays the
  complete public list of the converter distribution and is an input of no game. The notices of the converter's own runtime (Python,
  Tcl/Tk, Pillow, PyInstaller, OpenSSL, zlib, the Linux desktop parts, the Noto interface fonts) and of the development test vectors
  are declared out of the stamps (`NOT_INPUTS`).
- **The third-party content of each machine is complete, and in several cases better than before.** Nothing a game compiles lost its
  notice. Added: the X68000 games, which embedded no notice at all, now carry theirs as resource 203 (machine runtime, FMGEN, Musashi,
  the reused 68000 semantics); the Neo Geo's native route now carries GenesisRecomp's own terms (it looked for a file the pinned engine
  does not have, and silently carried only the decoder's); the Master System, Game Gear, Game Boy, NES and Game Boy Advance games
  carry UPX's notice like the others; every machine names the menu fonts (X.Org Misc Fixed, public domain;
  `licenses/misc-fixed.md`); the adventure executables carry the compiler runtime's notice. `licenses/smsggrecomp.md` is new: the
  permission and its limits, as the public list words them. Removed: the Noto font notice (no game holds a Noto glyph, see
  [LANGUAGES.md](LANGUAGES.md)), and, in the Master System and Game Gear games, the public list itself with its rows about the other
  machines and the converter; their second notice resource (104, `filter_legal.txt`) is folded into the one text, which
  `--credits` prints. The NES, the Neo Geo and the CPS family read their engines' own terms from the licence pages (the same texts as
  the pinned files) instead of the checkout.

**Hot path:** no. **Proof:** `tests/test_game_notices.py` (every profile's text holds each declared file; the declared lists cover
`MACHINE_UPSTREAMS`; a notice's owners are its embedders; a new machine's notice changes no other machine's inputs or stamps;
editing one machine's notice moves that machine's host stamp alone), `tests/test_stamp_inputs.py`.

**What moves:** **the host stamp of every console, once** (the new host module, the notice files each machine now owns, the public
list leaving the inputs). The modules that write the notices are game-side, so the game stamps move too (every game stamp moves in
1.7.3 anyway). **From now on a new machine's notice moves only its own stamps**: it declares its files on its profile and adds a row
to the public list, which no game reads. **Quick states:** the Neo Geo key moves (it hashes the code of `neogeo_build.py`, which now
writes the notices through `notices.py`); the Amiga, Atari ST and Nintendo 64 keys take every input of their machine, the host's included, so they
move too (all four move in 1.7.3 anyway); the other keys hash none of the files changed. The bytes of a state do not change.

## Game Boy Advance: the first conversion converges faster, a conversion that differs from the interpreter fails, shared paths (1.7.3)

The Game Boy Advance's engine patches (`retrorecomp/gba_patches.py`, 47 patches in 1.7.2, 52 now, `ENGINE_REV` unchanged, pin `c1a5fda3`) and converter, and its player's test
switch. **What changes for a player:** (1) the interpreter's bridge proposes the callees of a routine it interprets, so a *first* conversion from an empty library reaches
0 interpreted instructions in fewer passes (Golden Sun 7 passes with 3.86 million interpreted in generic before, 5 asked-and-settling passes and 0 now; Advance Wars 2,
The Minish Cap 3, Pokémon Emerald 2; [GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md#the-verdict-is-enforced-and-a-first-conversion-converges-faster-12-november-2026-173)); (2) a conversion
whose generated code differs from the engine's interpreter, or whose native run errored, now **fails** where it could pass, and a generator that does not end (it can loop on a wrong root; 300 s with received rows, 900 s otherwise) is stopped and the conversion made again without the received rows; (3) a Thumb `STMIA`/`PUSH` with an empty register list stores
the program counter plus six as the hardware does (interpreter and generated code); (4) the report counts the caps of the RAM code (`native_coverage.ram_code.caps`); (5) the machine can
share its paths in the experimental tier (`gba_knowledge.py`, a schema 3 record with an empty layout; not on until the site's limits for `gba` are deployed with the release); (6) the player reads
the test switch `RETRORECOMP_GBA_STATE` (a hidden player only).
**What moves:** the Game Boy Advance **game** stamp (`1658c523234f` in 1.7.2, `375fdcf55fc3` on the branch, `d89f30a66855` to `9ddd7055d88c` for this merge on main `3c593926`, then `ef6f51ae60c8` to `20b869ddcba2` when the module states its record rules for the site (`RECORD_RULES`, release 1.7.3 not yet published): the engine patches, the conversion code and the player source are game inputs). The host stamp
(`7b18d021f143`) and the build stamp (`6b70933a9b0a`) of the Game Boy Advance do not move, and **no other console's** stamp moves (the three stamps of the seventeen profiles were compared with the
merge base `a5379530`: only that one differs). `resources.py` is untouched. **Existing Game Boy Advance exports:** the game stamp moves, so an export of 1.7.2 is converted in full at its next conversion, from the player's own paths
(a game input changed; the machine is experimental and its exports are private to the player; no frozen legacy stamp is kept for it). **Quick states and saves:** the cartridge save is untouched; a quick state of a game converted before may be refused after the new build, by
the rule of [UPGRADES](#the-rule-the-previous-release-only). **Hot path:** none. The generated code differs from before only where the new roots add functions and where the Thumb empty-list store is
generated (two vectors of the self-test); the interpreter's replay is the proof, not a timing; `tools/gba_frame_cost.py` has not made its quiet-PC pass.

## Commodore Amiga: what the sweep's bound leaves out is counted (1.7.3)

**What changes.** The sweep beyond the routes stops at 150,000 instructions per conversion (`SWEEP_LIMIT`). Until now it stopped
there silently: Cyber Games reached it exactly. The bound stays where it is, but `native_forms` now reports what it left out:
- `sweep_limit` and `sweep_limit_reached`;
- `sweep_left_out.walk_places_left`: the places a branch walk had queued and not reached;
- `sweep_left_out.page_addresses_left`: the even addresses of the 4 KiB pages where code ran that were not tried.

The same figures are in `native_validation.generation.sweep_cut`. They count candidates, not instructions: most of those addresses
hold no code. Whatever they hold, if it ever runs, runs on the interpreter and is counted there, as before. The generated code is
unchanged: the same instructions are swept, in the same order.

**Proof.** Cyber Games at the standard scan level, by the real command line: 51,690 swept instructions, the bound not reached, and
every route equal to the conversion of main a5379530. At the extended level (a third route of 18,000 frames), the case where 1.7.1
reached the bound: 150,000 swept, `sweep_limit_reached` true, 74,308 walk places and 860,160 page addresses left out, and all three
routes equal to the reference, 0 interpreted outside the Kickstart.

**Hot path:** no. This is conversion time only.

**What moves:** the Amiga's game stamp (the code generator and the conversion module); no other console.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: a border of one colour written four Texels at a time (1.7.3, colour step B)

**What changes.** In step 3's colorize of a quiet line (`PixelEngine::rrColorize`), an 8-entry chunk whose border bytes are all
the same non-zero value is now written as four 64-bit Texels of that border colour. Before, each entry chose between the border
and the bitplane colour. A Texel holds its colour twice (`TEXEL`), so the texture row is the same byte for byte. Chunks with a
mixed border, and chunks inside the display window, are unchanged.

**Why.** On a normal PC, the border chunks were 7.5 % of a Lotus 2 frame and 8.4 % of a Rick Dangerous frame
(`PLAN-colour-20261112.md`). This is not a quiet-PC timing.

**Proofs.**
- The display self-test passes: 52 scenarios, every texture row equal to vAmiga's own colorize (`--per-slot`).
- A planted fault (`--colour-fault 1`: the one-colour chunk one bit off) is seen in 52 of 52 scenarios.
- Wave 1 by the real command line (Lotus 2, Rick Dangerous, Lemmings, Civilization, two routes each): every route equal to the conversions of main a5379530 (picture, sound, CPU, RAM and trace hashes, native and interpreted counts, the reference and compressed matches, the quick-state restart).

**Hot path:** yes, the per-line colorize: one comparison more per chunk that has a border, four stores instead of eight on one-colour
chunks. Measured in the quiet-PC pass at the end of the colour steps.

**What moves:** the Amiga's game stamp (the adaptation of vAmiga, the display checks); no other console. Denise stays emulated.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the texture in the host's order, the picture copied without a swap (1.7.3, colour step D)

**What changes.** The session sets vAmiga's texture format to ARGB (`Opt::HOST_TEX_FORMAT`), so the palette is packed in the host's
order once. Until now the option was never set, and the session swapped red and blue in every pixel of every frame. The copy of
the picture now moves one 32-bit value per hires pixel and sets the alpha byte. The picture handed to the host is meant to be the
same bytes as before. A Fable review of 12 Nov found it safe: until now the format was ABGR, because the option was never set and
`HostConfig` is value-initialised, so the old swap gave 0xAARRGGBB; every texel outside the palettes that reaches the copied area
reads the same in both orders.

**Proofs.**
- Wave 1 by the real command line (Lotus 2, Rick Dangerous, Lemmings, Civilization, two routes each): every route equal to the conversions of main a5379530 (picture, sound, CPU, RAM and trace hashes, native and interpreted counts, the reference and compressed matches, the quick-state restart).

**Why.** On a normal PC, the copy with its swap was 6.0 % of a Lotus 2 frame and 8.9 % of a Rick Dangerous frame
(`PLAN-colour-20261112.md`). This is not a quiet-PC timing.

**Hot path:** yes, the end of each frame: the per-pixel swap is gone.

**What moves:** the Amiga's game stamp (the session); no other console.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: one lookup per hires pixel inside the display window (1.7.3, colour step A)

**What changes.** In step 3's colorize of a quiet line, an 8-entry chunk inside the display window first checks that its four pairs
of entries (2k and 2k + 1) hold the same colour index. If they do, it writes one 64-bit Texel (the colour twice) per pair: four
lookups instead of eight. A chunk whose pairs differ keeps one lookup per entry, and is counted (`rrCellsRefused`).
- **Why pairs differ.** In lores and hires a pixel always fills two or four entries from an even position. Super-hires does not.
  This machine has an ECS Agnus and an OCS Denise, so Agnus can draw super-hires on a line Denise's guard still calls quiet. A
  resolution change at the line's start, or a quick state loaded in mid-line, can also leave pairs unequal.
- **Review.** Fable reviewed the design on 12 Nov and found the super-hires case; the pair check is its recommendation.

**Proofs.**
- The display self-test: the 52 scenarios, plus 8 new ones with BPLCON0's SHRES bit. The 52 old scenarios are generated as before.
- Every texture row of all 60 scenarios is equal to vAmiga's own colorize.
- Planted faults, each seen:
  - `--colour-fault 2`, a cell's second entry one bit off: 60 of 60 scenarios;
  - `--colour-fault 3`, cells taken without the pair check: exactly the 8 super-hires scenarios.
- 234,044 chunks were refused, and 0 cells were written from a Texel with two different halves (the census under `RR_AMIGA_SHADOW`).
- A second Fable read of the committed code found it safe.
- Wave 1 by the real command line (Lotus 2, Rick Dangerous, Lemmings, Civilization, two routes each): every route equal to the conversions of main a5379530 (picture, sound, CPU, RAM and trace hashes, native and interpreted counts, the reference and compressed matches, the quick-state restart).

**Hot path:** yes, the per-line colorize: one 8-byte load and three operations more per chunk inside the window, four lookups less
when the pairs match. Measured in the quiet-PC pass at the end of the colour steps.

**What moves:** the Amiga's game stamp (the adaptation of vAmiga, the display checks); no other console. Denise stays emulated.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the sweep's bound shared between images and phases, the Kickstart part removed (1.7.3)

**What changes.** The sweep first finds everything it can reach, up to 8 times the bound. When that is more than the bound
(150,000 instructions), the bound is now shared equally between each memory image's branch walk and its page fill (water-filling,
in order). Until now the first image's walk could take it all, and on Cyber Games at the extended level the page fill and the
other images never ran.
- **Under the bound nothing changes.** The same instructions are kept, in the same order, so a game below it gets the same code.
- **The Kickstart sweep is removed.** The Amiga's code apertures end at $DC0000, so it never added an instruction.
- **The report is exact now.** `native_forms` gives `sweep_reachable`, `sweep_left_out` (instructions, no longer candidate
  addresses) and `sweep_buckets` (image, phase, reached, kept). This replaces the counters added a few commits earlier, which were
  never released.

Arthur decided this on 12 Nov, from the measure in `SWEEP-MEASURE-20261112.md`. On an unseen route the sweep served up to 82 % of
the native entries (Civilization), and the cap cut 71 % of Cyber Games at the extended level.

**Proofs.** By the real command line, scratch library:
- **Cyber Games at the extended level.**
  - The sweep reaches 515,013 instructions; 150,000 are kept and 365,013 left out, counted. Before this change it also kept 150,000,
    but the first image's walk took them all.
  - The buckets now share them: image 0's walk 46,021 of 335,632, its fill 46,020 of 112,638, image 2's fill 46,020 of 54,804, and
    the small buckets whole.
  - Every field of the three routes is the same as before the change, hashes included, with 0 interpreted outside the Kickstart.
  - On an unseen route of 18,000 frames (headless, one run), interpreted instructions fall from 790,198 to 96,625, with the same
    trace.
- **Civilization at the standard level, under the bound.** The swept instructions, native forms, route fields and hashes are the
  same as main a5379530's. On the unseen route its native entries, swept entries and trace are the same as in the earlier measure.

**Hot path:** no. This is conversion time only. The generated code changes only for a game whose reachable code is above the bound.

**What moves:** the Amiga's game stamp (the code generator and the conversion module); no other console.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the main route presses 1 and 2, and answers Monkey Island 2's protection (1.7.3)

**What changes.**
- **Every game.** The generic main route also taps the keys 1 (frame 400) and 2 (frame 1300), never when one of them is the slave's
  quit key. Civilization's first screen, "1) Mouse + Keyboard / 2) Keyboard", waited for one of them, so its routes stayed silent.
- **Monkey Island 2 only.** The game is recognised by its install's SHA-256 (`ROUTE_ANSWERS`, numbers about the install). Its main
  route first answers the "lame-o" copy protection: Return, any recipe digits, Return, then a box clicked with the mouse. The
  generic route follows from frame 3100. The route is at least 7,000 frames long, because the first sound comes at about frame 6,000.

Arthur decided this on 12 Nov, after playing the games himself; the study is `SILENT-ROUTES-20261112.md`. Another World's answer
waits for the green-screen investigation. A route is a scripted input, not gameplay validation. The native code it finds is still
proved against the interpreted reference, as on every route.

**Hot path:** no. This is conversion time only. Monkey Island 2's conversion runs a longer main route.

**What moves:** the Amiga's game stamp (the conversion module); no other console. The routes of every Amiga game change, so their
observed code and their native counts can change too.

**Recheck.** On 12 Nov the 12 delivered games other than Another World were converted by the real command line, scratch library.
- **All 12 pass.** Native validation passed, both routes equal the reference and the compressed copy, the quick-state restart is
  equal, 0 interpreted outside the Kickstart, and the Kickstart installs keep their 19 counted opcodes.
- **Explore routes:** unchanged, all five hashes equal on all 12.
- **Main routes:** they changed on 10 games, as expected. On Pinball Dreams and Shadow of the Beast every hash is the same.
- **Civilization:** its main route is audible now (2,491 frames) and runs 36.8 M native entries instead of 4.4 M.
- **Monkey Island 2:** its main route of 7,000 frames is audible (272 frames) and runs 79.3 M native entries instead of 41.0 M.
- **Not investigated:** Pinball Dreams' main route has 48 more native entries with the same trace.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Amiga, Atari ST and Sharp X68000: the click that captures the mouse stays the host's (1.7.3)

**What changes.** On the disk computers a left click in the window captures the mouse. Until now that click also reached the guest:
the event went on, and the next frames read the button still held. The machine saw a left click the player never meant for it.
- **The new rule.** The capturing click is consumed. The guest's left button stays up until that click is released, and every later
  click is the guest's, as before.
- **Unchanged.** A mouse game captures at start without a click, and Ctrl+Alt+M captures without one either.
- **Why.** On Another World's protection screen that stray click locked the game: the lead's decision of 12 Nov, the same rule on
  every computer machine.

**Proof.** `tests/amiga_menu_harness.c` gains seven checks of the click, with SDL's dummy driver and no window shown:
- the capturing click is consumed and captures the mouse;
- the guest's left button stays up while that click is held, and after it is released;
- a click on the captured mouse is the guest's, press and release.

The same harness on the code before the change fails three of them. The Atari ST, X68000 and host kit unit tests pass. The one
X68000 failure needs the main checkout's `.deps` and is unrelated.

**Hot path:** no. One test per frame on a flag.

**What moves:** the host stamp of the Amiga, the Atari ST and the X68000 (`native/hostkit/adapters/rrhk_computer.inc`, host role,
`shares:hostkit_computer`). No game stamp moves. Exports already made keep the old behaviour until they are rebuilt.

**Quick states:** the Amiga and Atari ST keys take every input of their machine, the host's included, so they move (they move in 1.7.3
anyway); the X68000 key hashes its own state sources, which do not change.

## Mega Drive: a larger player's record, anchored static discovery, and a learning pass when the last one still ran the interpreter (1.7.3)

Three changes that act on what a Mega Drive player meets **past the conversion's routes**. Measures are kept apart: everything below is native code (and what the
interpreter still ran); none of it says anything about CPU fidelity, hardware fidelity, gameplay or latency. A walk is 36,000 frames of pseudo-random pad input with a
seed no conversion uses, run on the delivered game: a script, not a person playing.

### 1. The player's record: a bound per machine, the Mega Drive at 65,536 notes

The record an exported game writes (`datas/fallbacks/<system>-<sha256>.rrfb`, F12) held at most 4,096 notes for every machine, so one play session handed the next
conversion at most 4,096 roots. Ultimate Mortal Kombat 3 (not in the shared base) met 13,871 distinct unknown ROM entries in one walk and filled the file (131,168 bytes).
`retrorecomp/systems` now has `feedback_limit` per profile (default 4,096; **only the Mega Drive** sets 65,536), `native/runtime_feedback.c` takes it from
`RR_FEEDBACK_LIMIT` in the generated config header, and `retrorecomp/feedback.py` reads and writes the same two shapes. Designed and reviewed by a Fable agent
(`md-record-cap-design.md`).

- **Format:** the 96-byte header and the 32-byte records are unchanged. A file of 4,096 records or fewer is **version 1, byte for byte what 1.7.2 wrote** (two sha256 pins in
  `tests/test_feedback.py`); a file of 4,097 to 65,536 records is **version 2** (at most 2,097,248 bytes). An old file of any machine loads as before.
- **What is refused is counted:** the header's `dropped` now counts **distinct** refused records (a lower bound, from a small bit filter; before, the game added 1 per refused
  call). The conversion log says "at least M more were refused: the record is full at 65536" for the Mega Drive; the report key `runtime_feedback` gains `limit` and
  `refused_records` (null for a 4,096 machine) and `max_bytes_per_game` per machine. A 1.7.2 file's raw call count is read as 0 where the bound is above 4,096.
- **Every machine, what changes:** the recorder reserves 152 KiB (was 144 KiB) for a 4,096 machine and **2.6 MiB for the Mega Drive**; a full file of a 4,096 machine now ends
  its log line with "more were refused: the record is full at 4096" (true, and it stays on at every conversion of a game whose file is full); `dropped` counts distinct
  records instead of calls (every reader only tests it against zero); if the recorder cannot allocate its merge buffers at exit it writes nothing and keeps the old file
  (before, it overwrote it with the session alone). Machines: Master System, Game Gear, Game Boy, NES, Super Nintendo, Neo Geo, X68000, CPS-1, CPS-2, PC Engine, Game Boy
  Advance, Amiga, Atari ST, Nintendo 64, PlayStation: bound 4,096, files unchanged. Adventure (ScummVM): no record.
- **Sharing:** the shared bank keeps 4,096 observations per game (`OBSERVATION_LIMIT`, unchanged; sharing declared roots is a later decision). `shareable_observations` now
  stops at 4,096 rows that have a ROM position and looks at most 8,192 rows (each costs a search of the ROM), so a 65,536-row record still exports a file that imports.
- **Older builds:** a 1.7.2 game exiting beside a version 2 file does not read it and **overwrites it with its own session** (no crash, the file stays valid; the converter's
  private copy survives); a 1.7.2 converter refuses a file above 131,168 bytes (ignored, "unreadable" in the collection). Both are the previous-release rule, not a break.
- **Proof (UMK3, scratch library, the default level):** the delivered game, after two walks, wrote **6,556 notes, version 2, 209,888 bytes, 0 refused** (the 1.7.2 bound
  would have cut at 4,096). The conversion beside that file read 6,556 candidates, compiled 43,491 native instructions, 0 interpreted opcodes on its routes, native equal to
  the reference and the compressed copy equal to it. Same walks on the result: the recorded seed **0 interpreted opcodes**; a seed never recorded **0.30 %** (1.26 M opcodes,
  860 distinct unknown entries). For comparison, with the old bound one round gave 0.55 % and 0.54 % on the same game (4,096 notes, 9-10 k entries left).
- **Not done / not measured:** the recorder's hot path on the Mega Drive grows its tables from 144 KiB to 2.6 MiB (a note is one hash, one slot, one 32-byte compare per
  interpreted ROM instruction): **frame cost not measured** (needs a quiet PC and Arthur's go); the Linux (flock) run of the self-test and the one-off run of the 1.7.2
  `runtime_feedback.c` beside a version 2 file were not done.

### 2. Anchored static discovery of 68000 code (Mega Drive)

Code reached only through a pointer table or a computed jump was found by observed execution only. `retrorecomp/megadrive_static.py` (new, Mega Drive only) reads the tables
**that already reached code indexes** and adds their targets as roots, never a scan of the ROM: seven rules (`MOVEA.L (d8,PC,Xn)` / `LEA` / `ADDI.L` + an indexed `JMP`/`JSR` through
long pointers; offset-word tables of Sega and Treasure code; PC-indexed rows of `BRA`/`JMP`; long ROM operands of reached `LEA`/`PEA`/`MOVEA.L #`/`MOVE.L #`), a table read bounded at 256
entries, at most 12 rounds, and a ceiling of about 32,768 added instructions. Every target passes a legality test (the decoder's own, plus refusal of `MN_ILLEGAL` and
`MN_OTHER`, a $0000 word, an odd or out-of-ROM target, overlap with reached code, and a stream too short); each refusal has one counted reason and `targets = accepted + refused`
per rule. Two optional rules (c2, a1u) are coded and **off**. Designed and reviewed by a Fable agent (`md-static-design.md`); the prototype and its measures are in `.build/p174-static`.

- **A wrong guess never runs as native code:** ROM is immutable, so the body for an address is the decode of the bytes at that address and runs only when the CPU's PC is really
  there; a root on data is dead code (size and build time only). Odd addresses and RAM are excluded; a banked cartridge above 4 MiB skips the rules and is counted. The roots go to
  `generate_steps` only, never into `game.toml`, never into the library, the shared base or the record.
- **Counted:** the report key `static_discovery` (per rule: targets, accepted, refused by reason; `roots_accepted`, `roots_refused`, `extra_instructions`, `rounds_exhausted`, `skipped`)
  and one conversion-log line ("Static discovery: N roots from reached code (+M instructions), K candidates refused (X at the cap)").
- **Figures** (instructions, native code only): Ultimate Mortal Kombat 3, first conversion at the default level: the static start went from **8,443 to 26,966** native
  instructions (773 roots, +18,523, 516 refused, the round limit reached); the first routes' interpreted main-CPU opcodes fell from **3,237,163 and 3,399,555 to 296,670 and 385,852**
  (demo, play, 3,600 frames each); after the first learning pass 17,135 became 32,267 native instructions and the routes ran **0 interpreted**, native equal to the reference. The
  walk of 36,000 frames (not a conversion route): **2.40 % to 0.31 % and 0.28 %** interpreted (two walks; 13,871 unknown entries became 5,628 and 6,151). Gunstar Heroes (paths from the
  base, quick check): 453 roots, **+7,438** instructions on 27,509 (34,947), 838 refused, 0 interpreted, native equal to the reference. Sonic 2: 157 roots, +2,777 on 33,879 (36,656), 549 refused.
- **Cost:** more native code. In instruction counts, a first conversion grows 1.1 to 3.2 times (Sonic 2 1.1, Gunstar 1.7, UMK3 3.2 in the prototype) and a played one 1.07 to 1.5. The
  decoder runs about twice per round: UMK3's `code generation` phase read 40.6 s against 1.6 s before the change, and 33.0 s after the decoder tool was built once instead of at every
  run (a PC in use, up to two conversions at once: not a benchmark, only the order of magnitude). What is left beyond the anchored rule is dispatchers entered only through object data and computed jumps into unrolled loops:
  no static rule finds them (Gunstar 343 and UMK3 471 routine heads in the prototype).

### 3. A learning pass when the last pass still ran the interpreter (Mega Drive and Super Nintendo)

A quick check from shared paths (the base holds them) asks for one pass, so the code its routes had just recorded on the interpreter stayed on it in the delivered game: Sonic 2's final
line read "Sound CPU: 8,604 interpreted Z80 opcodes", and a walk of 36,000 frames ran 286,260 (28 variants). Now, when the last pass the settings allow still ran interpreted opcodes **and**
recorded something learnable, **one** more pass learns it and regenerates the code (`console16.convert16`; the log says so, the report carries `residual_learning_pass: true`;
never more than one, never when the last pass ran none, never when nothing new was learned).

- **Proof (Sonic 2, quick check, scratch library):** pass 1/1 ran 8,604 and 8,346 Z80 opcodes interpreted (demo, play), learned 37 variants, and the second pass ran **0 and 0** (100 % native
  on the sound CPU); native equal to the reference, the compressed copy equal to it; one more pass in the conversion (127 s against 70 s in that run, a busy PC: not a benchmark).
- **Which machines:** the Mega Drive and the **Super Nintendo** (they share `convert16`): the behaviour changes only under those conditions; Donkey Kong Country (standard level, three
  passes) ended its first pass at 0 and took no extra pass. The Neo Geo, CPS-1, CPS-2, PC Engine, X68000, Amiga and Atari ST use only helpers of `console16.py` (`dependencies16`,
  `REPOSITORIES`) and their own conversion loops: **behaviour unchanged**, only their game stamps move with the file.

### Checked, and what moves

- Unit tests: the record format, profiles, compiled games, sharing, stamps (`tests/test_feedback.py`, `test_system_profiles.py`, `test_compiled_games.py`,
  `test_knowledge_exchange.py`), `tests/test_megadrive_static.py` (authored bytes only, one test with the real decoder), the pass loop (`tests/test_console16.py`); the native recorder's self-test
  (`tools/runtime_feedback_selftest.py`, portable toolchain: both a 4,096 and a 65,536 build, old files, a damaged file, two exits at once).
- **Stamps** (`tools/std_baseline.py`, tree `751866b8` against this one): the **game stamp of every machine moves** (`native/runtime_feedback.c`, `retrorecomp/feedback.py` and the profiles are
  inputs of all), with the Mega Drive's own (`megadrive_static.py`, `console16.py`); **no host and no build stamp** moves. The **quick-state key** of the Mega Drive, the Super Nintendo and the
  Master System / Game Gear build signature move (they hash the listed native files, which now include `runtime_feedback.c`); the Mega Drive and Super Nintendo keys had already moved in 1.7.3
  (the cartridge-save file), so a 1.7.2 quick state is refused cleanly as before. The Master System and the Game Gear have no quick-state key; the keys of the
  Amiga, the Atari ST and the Nintendo 64 take every input of their machine, so they move too (they move in 1.7.3 anyway). The four pinned 68000 generator files and `megadrive_codegen.py`, `megadrive_z80.py` are untouched.
  New files and their role: `retrorecomp/megadrive_static.py` (game, md), `tests/test_megadrive_static.py`.
- Existing exports are affected: every game's next conversion is a full one in the sense of this page (its game stamp moved).

## Every console: a conversion with its own library reads no player's record of the player's exports (1.7.3)

A conversion given its own library (`RETRO_RECOMP_LIBRARY_DIR`: a test, a campaign) still read the player's own records
(`datas/fallbacks/*.rrfb`) beside the player's exports and in the folders the Options name, so a test's counts could depend on what the
player had played. It now reads only the records beside its own output, as its path banks were already set aside
(`feedback._isolated`). A player's normal conversion is unchanged. Proof: `tests/test_feedback.py`. **Hot path:** no. **What moves:**
`retrorecomp/feedback.py` is a game-stamp input of every console (every game stamp moves in 1.7.3 anyway). **Quick states:** the keys of the Amiga, the Atari ST and the Nintendo 64 take every input of their machine, so they move (they move in
1.7.3 anyway); the other keys hash none of the files changed.

## Amiga, Atari ST, Nintendo 64, CPS-2, PlayStation, MSX: the build project is removed after publication (1.7.3)

The cleanup of build projects (`build_cleanup.classify`) knew the folders of the first nine machines only. A conversion on
the Amiga (`amiga/<host>/<engine12>/<game16>`), the Atari ST (`atarist/<host>/<engine12>/<game16>/<TOS16>`), the Nintendo 64
(`n64/<host>/<engine12>/<game16>`), the CPS-2 (`cps2/<set>-<sha12>`), the PlayStation (`psx/<sha12>`) or the MSX and MSX2
(`msx/<sha12>-<BIOS8>`) left its project in `.build` after publication, and Options > Common > Disk space never listed it: a
few hundred MB per game, without limit. These shapes are now rules like the others: a published game's project goes, with
the same game's projects under an older engine; the shared bases (engine references, the vAmiga, Hatari and Mupen64Plus
builds) never match. Projects left by earlier versions appear in Disk space. A test fails when a registered machine has no
rule. Proof: `tests/test_build_cleanup.py`. **Hot path:** no. **What moves:** nothing: `build_cleanup` is interface code,
which no stamp hashes.

## MSX, MSX2, Atari ST: a free firmware download refused by a mirror is tried three times (1.7.3)

C-BIOS (MSX, MSX2) and EmuTOS (Atari ST) are fetched from SourceForge on first use, which sends each request to a mirror; a mirror may refuse it. Each fetch tried once more after a refusal. (A failure seen during the 1.7.3 release check came from the maintainer's firewall, which blocks outgoing connections of programs it does not know, not from a mirror: WinError 10013 for every host.) The two fetches now share `updater.download_pinned`: up to three tries on a refused or broken connection, 3 then 6 seconds apart; a file of the wrong size or hash is never fetched again, and the sentence the player reads when every try fails is unchanged. Proof: `tests/test_updater.py`, `tests/test_atarist_profile.py`. **Hot path:** no. **What moves:** the **game** stamps of the MSX, the MSX2 and the Atari ST (they move in 1.7.3 anyway); host and build stamps and quick-state keys do not.

## Mega Drive, Super Nintendo, PC Engine: one cartridge-save file for the three (1.7.3)

The cartridge's save file beside the game was written three times: `native/md_battery.c`, `native/snes_battery.c` and `native/pce_backup.c` each carried their own load at start, their own two-second pacing, atomic write, size and header checks and set-aside of a file the game cannot use ([STANDARDS.md](STANDARDS.md), rule 1). The rules are now written once in `native/cart_save.c` and `cart_save.h`, and each machine's file keeps only what is its own: the format (magic, the identity words the file repeats, where its hash sits, the largest memory), its memory and its guards. The differences between the machines are named capabilities of the format, not silent divergences: the Mega Drive leaves a file it cannot use where it is and opens without saving, where the Super Nintendo and the PC Engine move it to `.unusable-N` and start blank; the PC Engine also reports a file that exists and cannot be read (notice 2). Nothing a player can see changes: the same file under `datas/saves/<game>-<card>.rrsram`, the same 112-byte header and size, the same moments of writing (the memory quiet for two seconds, checked every half second, a failed write retried after ten seconds, at once on exit), the same handling of a missing, short, long, damaged or read-only file. An old save still loads, and a bad one is never deleted and never blocks a game. Two cases the old code could not reach are tidied: a file is read into the buffer reserved at start instead of an allocation whose failure counted as a damaged file (the Mega Drive and the Super Nintendo), and a PC Engine whose machine is not there is refused instead of read at address zero.

**Proof.** `tools/cart_save_selftest.py` builds each machine's own entry points with `native/cart_save_checks.c` over a stand-in memory, with the portable toolchain (llvm-mingw), and runs them in a scratch folder: a fresh save and its pacing, a reload, nineteen kinds of file (empty, short header, short or long payload, another magic, version, size, ROM, identity word or hash, a changed byte, bytes no field covers), a folder where the file should be, a file where the folder should be, read-only files, the ninety-nine names taken, and the cases where saving is off. The program checks the written file against its own writer of the format and prints every result, notice, memory hash and byte left on disk. With `--against 683f22ea` (the sources of 1.7.2) it builds those too and requires the same log: 289 lines for the Mega Drive, 306 for the Super Nintendo, 326 for the PC Engine, equal line by line, so the bytes on disk are equal before and after. A change of the pacing by one millisecond in the new file is caught by the same comparison. The other self-tests of these saves (`megadrive_sram_selftest.py` and the Mega Drive and Super Nintendo cartridge checks) read the new file list.

**Hot path:** no (the file is looked at twice a second, outside the frame). **What moves:** the Mega Drive, Super Nintendo and PC Engine game stamps (`native/cart_save.c`, `native/cart_save.h`, the three machines' files, `console16.py`, `pce_build.py`): md `ed3a49ab59a8` to `fe76d6ca02f8`, snes `064bd8544d76` to `9926f19eb43f`, pce `aa7913b68d39` to `bcb4ccd25784`. Because `retrorecomp/console16.py` is a module of the whole 16-bit family, the game stamps of the Neo Geo, the CPS-1, the CPS-2 and the PlayStation move with it (`b45ca489a2c9` to `7ac8db94e287`, `28dd85714948` to `8a2840f6e587`, `cb7b5d304275` to `dff3d26878f1`, `4a3b197254a5` to `8b76809837b2`) although what their games run does not change; their host and build stamps do not move, and neither do any other console's. **Quick states:** no state holds the save file and no layout moves, but the Mega Drive and Super Nintendo quick-state keys hash their listed native files, so their values move with this change (checked on main, `1ff81f47` against `751866b8`): a quick state of 1.7.2 of those two machines is refused cleanly (no compatibility key is carried, [GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state, and cartridge saves are kept. The PC Engine key does not hash these files.

## PC Engine / TurboGrafx-16: the player's own record, and a start with I after Run (1.7.3)

**The player's own record.** A PC Engine game now records, in a window, each instruction of the card that the interpreter ran (kind 20 of the shared recorder, F12, written at a normal
exit beside the game). The next conversion reads the notes back against the player's own ROM and declares them to the engine as roots, so the code the player reached becomes native; the report's
`runtime_feedback.recording_default` was true in 1.7.2 while no game recorded; it is now true because they do (and false on the Street Fighter II board). Proved on Blazing Lazers by script: an 18,000-frame walk went from 733,921 interpreted instructions to 0 after one
recording and one conversion, and equals its fresh reference on all 18,000 frames ([PC_ENGINE.md](PC_ENGINE.md#the-players-own-record-12-november-2026)). The Street Fighter II board does not record. If the engine refuses the roots, the conversion goes on without them.
**What the owner saw in 1.7.2 is answered once the owner plays:** code past the routes stays interpreted, counted and shown, until his own record has been converted.

**The start with I.** The conversion also tries one, two and three Run presses each followed by a tap of I, and keeps the best variant by the same rule. On the fifteen cards of the panel it was kept on two
(Military Madness, a real gain; Splatterhouse, a tie settled by one picture), and it does not help Boxyboy, whose start waits on a second Run. The panel of the new tree: 15 of 15 at 0 interpreted and 0 guard misses on every route,
on Windows.

**What moves:** only the PC Engine's game stamp (`native/pce_machine.cpp`, `native/pce_machine.h`, `native/pce_main.c`, `pce_conversion.py`, `pce_knowledge.py`); every game stamp moves in 1.7.3 anyway. A PC Engine
export of 1.7.2 is rebuilt when it is upgraded, and its quick states are refused cleanly, as after any change of the bridge. **Hot path (declared):** the game's step loop copies the program counter and the
eight bank registers and compares one counter at each step while the recorder is on (the default in a window); not timed. The frame cost against the 1.7.1 pin (1.09x and 1.04x, [below](#pc-engine--turbografx-16-the-larger-capture-format-shared-paths-the-walk-repair-and-the-exit-from-the-experimental-status-172))
is accepted by the owner and was not investigated further.

## Master System, Game Gear: the Z80 chain's second-machine seams completed (1.7.3)

**What changes.** The study of a second Z80 machine built its native stage on the chain of [the first step](#master-system-game-gear-the-z80-chain-made-ready-for-a-second-z80-machine-173) and found five places
where a machine that is not a Sega one had to work around it. They are closed in the shared chain; nothing is added to the Master
System or the Game Gear, and no machine is added.
- **A front end for a machine keyed by a region map.** With `--banked-step` its generator no longer gives the cartridge to the Sega
  cartridge parser (which strips 512 bytes from a file 512 bytes above a multiple of 16 KiB and looks for the TMR SEGA header):
  `z80_chain.generator_main` writes that machine's entry point, and `cg_emit_banked_mapped` (`native/banked_emitter.inc`) reads
  every source whole and pads it with FFh to whole regions. The Sega machines' entry point is the same text as before.
- **The start of a step.** `Z80Machine.step_begin` makes the loop call `smsrecomp_step_begin(prefix_pending)` at the start of every
  step. Off for the Sega mapper: the call is not written.
- **Redundant prefixes.** A machine that reads /INT at the end of the instruction (`irq_sample='instruction_end'`) no longer
  advances its hardware on each redundant DD/FD prefix. The Sega runner still does, as before.
- **The state copies.** `native/banked_reference_state.inc` (new) holds `state_to_hz` / `state_from_hz`, the copies between the
  translated registers and the reference CPU of the counted fallback; `Z80Machine.reference_state` pastes it ahead of the loop. The
  Master System and the Game Gear keep the pair of their pinned runner, because their generated glue must not change;
  `tests/test_z80_chain.py` compares the two pairs statement by statement.
- **A guarded window inside a region.** `BankedRegion` (region-map machines only) gains `guard_from` / `guard_to`: one window of a
  region that shows a source runs through the byte guards, the rest stays keyed by position.

**The output is identical.** For the Master System and the Game Gear nothing a conversion writes changes. `native/banked_runtime.inc`
is not edited. Proof, three conversions with the real command line (portable toolchain, Windows, a library of their own), once
with the code of main `6d8e27b7` and once with this change, both in the same folder:
- Sonic The Hedgehog (Master System, banked), Sonic The Hedgehog (Game Gear, banked), Alex Kidd in Miracle World (Master System,
  `--backend functions`).
- The 146 files the translator generates and the 77 other sources and inputs of the three projects are equal byte for byte; the
  three build logs differ by the times.
- The three delivered executables are equal byte for byte, and so are the unpacked ones and every object file.
- The 29 run records are equal but for wall-clock times (frames, VDP traces, RAM, final CPU state, native and interpreted counts).
- The two runs share one folder because the same code built in two different folders gave equal generated sources and executables
  that differ by a few bytes (43 in the Game Gear game, offsets to a few variables): the linked bytes can depend on the checkout
  path. This is true of main before this change too.

`tests/test_z80_chain.py` pins each seam as text (the Sega loop is still the file itself; what the other settings render). The
region-map form with the new front end and the window was run in an authored harness (44 checks: the 23 of [the first
step](#master-system-game-gear-the-z80-chain-made-ready-for-a-second-z80-machine-173), a cartridge of 32 KiB + 512 bytes read whole and padded, a window that guards the last quarter of a region). That
study's own comparison with its reference interpreter (authored cartridges, a free BIOS) was run on this change in a scratch copy of
its branch, with its glue as it is and with its glue moved onto the five seams: 14 of 14 cases equal both times. None of this is a
qualification of any machine, and it says nothing of CPU fidelity, hardware fidelity, gameplay or latency.

**Hot path:** no. The generated C of a Master System or Game Gear game is the same text, and the executables are the same bytes.

**What moves:** `native/banked_emitter.inc` and `retrorecomp/core.py` are game-stamp inputs of every console, so **every console's
game stamp moves** (it moves in 1.7.3 anyway); `retrorecomp/z80_chain.py` moves the game stamps of the Master System and the Game
Gear (group `shares:z80_main`). `native/banked_reference_state.inc` is declared out of the stamps (`NOT_INPUTS`) until a machine of
the converter uses it. Host and build stamps do not move.

**Quick states:** the keys of the Amiga, the Atari ST and the Nintendo 64 take their machine's build stamp, which `core.py` is an
input of, so they move (they move in 1.7.3 anyway). The Master System and the Game Gear have no such key; the other keys hash none of
the files changed.

## Atari ST: the player's own record (1.7.3)

An exported Atari ST game now keeps the player's own record (F12, on by default, in `datas/fallbacks` beside the game): windows of 16 bytes at instructions that ran on the interpreter, with the TOS they
ran on. The next conversion of that game reads it and makes native code of those instructions and of what a walk through each window finds, counted apart (`native_learned`, `native_walked`,
`player_record` in the report); no route proves them, the guard on the latched opcode is the same, and a window of another TOS or whose ROM bytes changed is not used. The record is private and never
shared. The walk is shared with the Amiga (`retrorecomp/m68k_record_walk.py`): the Amiga's `walk_records` now calls it, with identical results on three real records of players (Lotus 2 among them).
Measured on one scripted session each: Turrican II's window of play past its routes from 6.91 % native to 100.00 %, Indiana Jones from 569 interpreted instructions to 0; beyond the routes the native trace
equals the interpreted one. **What moves:** the Atari ST's game stamp and the Amiga's game stamp (the shared walk; no Amiga output changes); no host stamp, not the X68000's. **Quick states:** the Atari ST's
key moves, as between any two Atari ST builds. **Hot path:** nothing on native code; on an interpreted instruction, one test, and a 16-byte read and a record when a new window starts.

## Atari ST: a sweep over the memory at the end of the routes (1.7.3)

A conversion now walks an image of the RAM taken at the last frame of each fresh reference run, with the TOS ROM, from the instructions the routes ran, and compiles what it reaches as native code with the same
guard on the latched opcode (`retrorecomp/m68k_record_walk.py`, shared; `atarist_codegen.sweep`): branches, DBcc, JSR and JMP with an absolute or PC-relative address, and what falls through, from an
observed instruction the image still holds as observed, up to 60,000 instructions added (a capped sweep says so). They are counted apart (`sweep` and `final_checks.native_swept` in the report; the player's
headless report has `native_swept`); no route proves them, and on the routes the count is 0 by construction. The image is read by the conversion and deleted, never copied to the library or to the export; a page
fill (every even address of a page where code ran) is written and tested but off (measured once on Turrican II: 91.48 % native, 59,190 swept, 42.6 MB, trace equal). Measured on Windows, Standard level from an empty library, the delivered game on a play script of 5,200 (Turrican II, TOS 1.04) and
4,500 frames (Bomb Jack, EmuTOS): Turrican II's window of play from 6.91 % native to 73.00 %, Bomb Jack's 17 interpreted instructions to 0; native and interpreted traces of every frame byte-identical. Cost, on a PC shared with other sessions (so the times are indicative), a cold build of the same game's native code without and with the sweep, in turn: Turrican II 24-33 s and 19.6 MB against 61-81 s and 29.3 MB (packed 4.6 against 5.3 MB), Bomb Jack 38 s and 22.5 MB
against 49 s and 25.3 MB (packed 5.6 against 6.0 MB). `tools/atarist_sweep_guard_check.py` shows the guard on an authored program that rewrites a swept block before it runs it (another opcode: the routine never
runs, the interpreter does; the same opcode with another extension word: the routine runs and reads the new word). **What moves:** the Atari ST's game stamp, and the Amiga's game stamp as well, because
`retrorecomp/m68k_record_walk.py` (the walk shared by the two machines, which gained the sweep) is owned by both: no Amiga output changes, the Amiga's own sweep (`amiga_codegen.sweep`) is not touched. No
host stamp, not the X68000's. **Quick states:** the Atari ST's key moves, as between any two Atari ST builds. **Hot path:** nothing on native code (a swept instruction counts into one more counter); the exe is larger and
a conversion compiles longer in proportion to what is swept.

## Atari ST: the disks in the order their names mean, and a program chosen among several (1.7.3)

**What changes.** Two rules of the conversion, both read from names and from the root directory of disk 1, nothing run:
- **Disk order.** A ZIP's disks were taken in the alphabetical order of their member names, which put the wrong disk first when the boot disk is not the first by name
  (Battle Chess: the "Animation Disk" before the "StartUp Disk"; The Chessmaster 2000: "(Games Disk)" before the disk without a label; Mean 18: the "Famous Courses" disks before the
  "Program Disk"). `retrorecomp/atarist_disk.py` now puts them in disk order: the disk without a label and the boot disks (Boot, StartUp, Program, Main, Loader) first, then the numbered
  ones by number or letter (Disk 1, Disk A, Side B, Reel 2, Volume II; Disk 10 follows Disk 9), then the disks that only have a name; a name without brackets is read from its end
  (`game2.st`, `game_b.st`). Of the 79 multi-disk ZIPs of the library tried (names only), exactly those three change order.
- **Several programs on disk 1.** When disk 1 has no `AUTO` folder, the desktop autostart took the only program of the root and nothing otherwise. It now also takes, among several, the
  one program whose name is a word of the game's title (`CRICKET.PRG` for Championship Cricket), or else the only one that is not a utility by a short list of names (setup,
  config, format, read, view, help, backup, copy, unpack...). Two programs that fit, or none, leave the choice to the player, who opens the program at the desktop; `desktop_autostart` in the
  report gives the program, the `candidates` of the root, the `rule` (`only-program`, `title-word`, `only-non-utility`) and the `reason`. A lone program is started as before.

**Library.** Of the 18 ZIPs that stopped on the desktop in the census of 12 November 2026, six now start their program (Battle Chess, The Chessmaster 2000, Championship Cricket, Logical,
Outcast, Rody et Mastico III) and twelve are left to the player (Backgammon Royale, Chess Simulator, Conquests of Camelot, Mean 18 and Mercenary have several programs no rule picks; Battle
Probe, Kick Off 2 - Winning Tactics, Leader Board, Metro-Cross, Pac-Mania, Trailblazer and World Class Leader Board have no program at their root). The decision of the other 257 ZIPs is the one it was.

**Proof** (Windows, EmuTOS 1.4, Standard level, 3,600 frames on two routes, headless; every route of the native game and of its packed copy equals the fresh reference, and the saved state
continues the run): The Chessmaster 2000 (disk order, then `CMASTER.PRG`) reaches its title, which shows an alert from the game ("Lost my BIG pieces!"); Battle Chess (`CHESS.TOS`, the
StartUp disk first) reaches a screen of its own, a prompt that looks like its manual protection; Championship Cricket (`CRICKET.PRG`) reaches a match; Outcast (`OUTCAST_.PRG`) reaches
its title; Mercenary (two programs that both fit) stops on the EmuTOS desktop and the report says why. These are first screens on the tested routes, not played games.

**Hot path:** no. **What moves:** the Atari ST's game stamp (`9159a9d9c95b` to `9aad96e2808d` with the other Atari ST changes of 1.7.3, measured on main `6d8e27b7`; the conversion modules `atarist.py`, `atarist_disk.py` and `atarist_conversion.py`); its host stamp and its
build stamp do not, and no other machine moves. A game of this machine converted before is reconverted in full on its next conversion; an export keeps playing as it did. **Quick states:**
no native file of the session or the player changes, so the format of a state is the one of before.

## Atari ST: Hatari's timer D patch chosen per game (1.7.3)

**What changes.** Since 1.7.2 every Atari ST game ran Hatari's patch of the MFP's timer D, which slows down TOS's own start of that timer and changes what a game that uses the timer as TOS left it sees. Now the patch is chosen per game. The new option **Atari ST: timer D** (`atarist_timer_d`, `--atarist-timer-d`, in the request signature) is `auto` by default, `patched` or `exact`. On `auto` the fresh references run with the patch, and a detector in the adapted Hatari counts, from outside the TOS's addresses, a read of TDDR (A), timer D's interrupt left enabled and unmasked without a write of TDDR or a start (B) and TCDCR started before any write of TDDR (C); reads of TCDCR (D) are counted and never decide. A sign on any route makes the references run again with the patch off, and the game is built and validated on that machine. The reference, the native game and its packed copy always run the same mode: each run's report says which, and the conversion refuses a run of another mode (it refused any run without the patch before). `machine.timer_d` in the report says the mode, the choice, the reason (the sign, the frame, the pc, the route) and every sign by route. The detector sees the code the routes reach and nothing else, and the TOS's own code is not looked at ([ATARI_ST.md](ATARI_ST.md#5-known-limits)).
**Seen:** Bomb Jack (EmuTOS) shows no sign and stays patched; The Seven Gates of Jambala reads TDDR (A, frame 779, pc `$0106F8`) and runs exact, 4 interpreted instructions on a route; both validate on every route and on the packed copy. An `exact` game costs about 1.3 to 1.8 times the host cycles of the same game patched (the 9 November estimates, not a timing).
**Hot path:** no change for a game that stays patched; the detector is three comparisons on a register access of the MFP, none per instruction. A game that runs exact runs a heavier machine, as before 1.7.2.
**What moves:** the Atari ST's game stamp (`9159a9d9c95b` to `9aad96e2808d` with the other Atari ST changes of 1.7.3, measured on main `6d8e27b7`; the session, the player, the conversion, the Hatari adaptation and the profile are in it), the Hatari adaptation digest (`e89a52b7e31d` to `1bb961c240a8`: the machine core is built again once), and the request signature of every Atari ST export, which now holds the option; the host and build stamps and every other console's stamps do not move. An Atari ST export of an earlier version is rebuilt when it is upgraded, and a game that now shows a sign is reconverted on the exact machine. Quick states: the Atari ST's key moves, as between any two Atari ST builds. Tool: `tools/atarist_hardware_check.py` measures the detector (51 measurements, 49 agree, the same 2 recorded differences).

## Mega Drive: the limits of the learned code are counted, never silent (1.7.3)

The Mega Drive keeps three tables of code it learned from the runs: the work-RAM instructions (2,048 distinct variants, in the exported
game's recording table and in the library), the Z80 opcode variants (32,768) and the driver images whose 8,192 positions are all compiled
(4 per run). What did not fit was dropped without a trace: an instruction past the limit is not recorded, so no later pass compiles it, and it
stays on the counted interpreter, but nothing said why. It is now counted and reported at every place that cuts:

| Where it is cut | What counts it |
|---|---|
| the exported game's recording of work-RAM variants (`native/md_backend.c`, 2,048) | `ram_observation_overflows` (observations of a variant that no longer fit), `ram_variants_dropped` (distinct ones, from a table of 4,096; `ram_variants_dropped_exact` is false if that table saturated, and then the distinct count is a lower bound) and `ram_variant_limit`, in the report of each probe (so in each `final_checks` row and in each row of `passes`) and in the conversion log (the line the Super Nintendo already had, now for the Mega Drive too) |
| the library of work-RAM variants (`megadrive.py`: the lowest addresses are kept, as before) | `megadrive.ram_variant_overflow`: distinct variants known against the limit, and how many are past it |
| the Z80 variants the game could not record (`z80_dropped_variants`, already in the probe report) | now also in the conversion log, like the RAM line |
| the library of Z80 variants and the driver images (`megadrive_z80.py`: 32,768 variants, 4 images per run) | `megadrive_evidence.z80_limits`, read after the last learning: the library's size against the limit (`library_full` when it is at it), how many variants the runs observed are not in it (`observed_dropped`), and the driver images past the first four of a run (`images_dropped`); `megadrive_z80.py` itself is not edited (it is a pinned CPS-1 generator source) |

One block ties them together, `learning_limits` in the conversion report (`megadrive_evidence.learning_limits`): the limits, what is known, what is
past each, the game's own counts, `anything_cut`, and the claim that what is past a limit is not recorded and stays on the counted interpreter. When
anything was cut, the conversion log says so in one line. **What is dropped is the same as before:** the variants that are kept are the same, so no
generated code changes; the selection (lowest addresses first) is left as it was, and a "keep the newest" rule is not part of this change. The instructions
past a limit are already counted as interpreted fallback (`ram_fallback_opcodes`, `audio_interpreted_opcodes`, and `main_interpreted_opcodes` in the batch
result); what is new is the cause. The common report v2 (`report_schema.py`, the lead's) does not read `learning_limits` yet.

**Figures.** The 27 October snapshot gave the largest known records: 1,261 work-RAM variants (62 % of 2,048; the cartridge is not among the owner's
exports) and 23,436 Z80 variants (72 % of 32,768, Altered Beast). Read by this change's conversions (quick check, scratch library, shared paths on):
Altered Beast (USA) 34 RAM variants of 2,048 and **23,437 Z80 variants in the library, for a limit of 32,768 (71.5 %)**; Gunstar Heroes (USA) 389 of 2,048 (19 %) and 15,903 Z80 variants
(48.5 %); both with nothing cut, 0 interpreted on both routes, native equal to the reference. A limit **is** reached by an authored cartridge
(`tools/megadrive_variant_cap_selftest.py`: a loop writes 3,000 `MOVEQ` words to work RAM and calls them): 3,001 distinct RAM instructions against 2,048,
the game records 2,048 and reports 953 observations and 953 distinct variants dropped, the library holds exactly 2,048, native equals the reference; the same
cartridge converted whole (`batch`): pass 1 interprets 3,001 main CPU opcodes and says 953 were past the limit, pass 2 runs 2,048 natively and 953 stay
interpreted and counted on both routes, `learning_limits` says 3,001 known for 2,048 (953 past the limit), and the compressed copy matches the reference.
A control with 1,000 words reports 0 everywhere.

**Is a bigger limit cheap?** In the game, yes: the RAM table is `M68KInstr ram_variants[2048]`, 60 bytes each (123 kB; 8,192 would be 491 kB), and each
variant is one more guarded body to compile; the Z80 table indexes with 16 bits, so 32,768 could rise to 65,535 at about 128 kB more. In the shared record,
no: the field caps `('ram_refs', 2048)` and `('z80_refs', 32768)` of `path_profiles.LEGACY_FIELDS` (and the site's checks of the same table) decide what a record
may hold, so a bigger local limit would only be lost when shared. Raising them is a format revision, not a Mega Drive change. With 62 % and 72 % of the
limits used by the largest known games, and four driver images alone able to fill the Z80 limit (4 x 8,192 positions), the counters are what decides: raise a
limit when one of them shows a game that reaches it.

**What moves.** Game stamps: the Mega Drive (`md_backend.c`, `megadrive.py`, `megadrive_evidence.py`, `console16.py`), and the CPS-1, the CPS-2, the Super Nintendo, the
Neo Geo and the PC Engine through `console16.py` alone (their behaviour does not change: the line the Super Nintendo had is now written for both, and the
new block is the Mega Drive's alone). `megadrive_z80.py` is **not** edited (the CPS-1 pins it, `tests/cps1_generator_pins.json`; the Z80 counters read it from
outside), so no CPS-1 generator pin or `GENERATOR_REVISION` is involved. Host and build stamps of every
console: unchanged (stamp baseline, `tools/std_baseline.py`, before and after). **The quick-state key of the Mega Drive moves** (`md_backend.c` is one of the
native files `RR16_STATE_ABI` hashes: `d76e8413…` becomes `3b585e00…`): Mega Drive quick states written by a 1.7.2 game are refused cleanly by a 1.7.3
game (the N-1 rule of this page, no compat key); cartridge saves are not affected, and the state layout is not touched. The keys of the Super Nintendo, the
CPS-1 and the Neo Geo do not move (same digests). The four 68000 generator files that the CPS-1 and the X68000 pin (`m68000.py`, `m68000_state_rules.py`,
`megadrive_rules.py`, `neogeo_codegen.py`) are not touched. New file and its role: `tools/megadrive_variant_cap_selftest.py` (no stamp; in `PUBLIC_FILES`).

**Cost.** None on the hot path: the new code runs only when a RAM instruction does not fit, which is the slow path that already scans 2,048 entries.
The report grows by four numbers per probe.

**Checked.**

- unit tests: `LearnedCodeLimitsAreCountedTests` (the library counts, the Z80 library and its images count, the driver images learned are the first four of
  each run, the report block and its exactness flag), the console, report-writer, stamp and Mega Drive suites;
- `megadrive_variant_cap_selftest`: below and past the limit, native equal to the reference (figures above);
- the authored cartridge converted whole, and Altered Beast and Gunstar Heroes converted from a scratch library (figures above);
- A/B (`tools/ab_conversion.py`, `e4ec565b` against this branch, Gunstar Heroes (USA), standard scan, empty library on both sides): both convert, 504 files
  compared, and **only nine differ**: `md_backend.c` (the change), `generation-identity.json` (the stamps), `hardware-profile.profdata` (the compiler's profile of the
  rebuilt binary) and the six probe result files, whose only differences are the four new keys (`ram_observation_overflows`, `ram_variant_limit`,
  `ram_variants_dropped`, `ram_variants_dropped_exact`); in the conversion report the differences are those keys, `learning_limits` and the new fields of
  `passes`, and the packed size ratio (0.3488 against 0.3487, a different binary). Every generated step, every picture, sound, CPU, RAM, VDP and Z80 hash is equal.

## Neo Geo: the code the reference runs could not keep is counted and reported (1.7.3)

**What changes.** The reference runs of a Neo Geo conversion keep at most 4,096 variants of work-RAM 68000 code and 4,096 variants of
Z80 code (`RR_NG_VARIANT_CAP`, `native/neogeo_reference.h`). Past that, a note was dropped without a trace: the Z80 side had no counter,
and the 68000 side wrote a flag (`m68k_ram_observations_truncated`) that nothing read. Now:
- the executable's reference report writes `variant_cap`, `m68k_ram_variants_dropped` and `z80_variants_dropped` beside the flag;
- the conversion report has a `native_discovery` record: the cap, the same figures per route, their maximum over the routes (never a sum),
  the flag read from every route, and `observed_code_dropped`;
- when something was dropped, the conversion says so in its log. Dropped code is not translated: a run that reaches it uses the counted
  interpreter fallback, shown as before in `final_checks` and in the game.

A dropped count is a number of notes, not of distinct variants: a variant met again counts again. No game of the panel reaches the cap
(the most observed 68000 variants are 565, on Matrimelee, and 1 Z80 variant on every set read), so the counters read 0.

**What it does not change.** The code generated for the game: the counters sit after the point where a variant is kept or dropped, and
the generators are untouched. A report of an earlier build has no `native_discovery`.

**Hot path:** no. The counter is a store on the path that already drops a note, at conversion time only (the reference runs).

**What moves:** the Neo Geo game stamp (`native/neogeo_main.c`, `neogeo_reference.c`, `neogeo_reference.h` and `retrorecomp/neogeo_conversion.py`
are Neo Geo files); the CPS-1, CPS-2 and X68000 stamps and the two generator pins do not (`neogeo_codegen.py` is not edited). The
Neo Geo quick-state key **moves**: it hashes `native/neogeo_reference.c` among its state files (and the code of `neogeo_build`, `neogeo_codegen`
and `neogeo_z80`), so a Neo Geo quick state of 1.7.2 is refused cleanly.

## Super Nintendo: the rows the RAM-code limit leaves out are counted (1.7.3)

The three places of `supernintendo.py` that cut the RAM-code tables at `RAM_VARIANT_LIMIT` (16,384 rows) left no trace: the merged read of the
guarded RAM variants, the merged read of the RAM opcode guards, and the merge a conversion writes back into the library (`native-ram.json`). Each keeps the
lowest addresses and drops the rest, as before; what is new is that the number of rows there were is kept (`supernintendo.row_counts(rom)`, per kind: `ram_variants`,
`ram_opcodes`, their `_own` forms and `library_merge`). The conversion report of a Super Nintendo game carries it as `library_rows` (`{kind: {limit, rows,
dropped}}`), and the conversion log says so when a kind left rows out. The line printed when a run met more distinct RAM instructions than the native table keeps
(`ram_observation_overflows`) no longer says those instructions stay on the counted interpreter: since 1.6.7 they run from their live opcode, compiled and counted as
compiled and not observed. **What a game does is unchanged**: nothing that is read, kept or generated differs (counters only).

How near the limit is: two conversions at the standard level from an empty library (Dirt Racer, Star Fox 2 (USA), the two cartridges the shared base holds the most
RAM-code rows for) read 7,827 and 8,517 rows (48 % and 52 % of the limit, 0 left out); native equal to the reference on both routes, the compressed copy equal to it, 0
interpreted opcodes of the 65816 and the SPC700. The shared record of the base is nearer: Dirt Racer 13,354 rows of `ram_opcode_refs` of 16,384 (82 %), Godzilla - Kaijuu
Daikessen 12,330, the two Star Fox 2 11,974 and 11,469, of 314 records (four above 8,192). *Raising the limit:* the local limit is two constants (`RAM_VARIANT_LIMIT` and
`RR_SN_RAM_VARIANT_LIMIT` of `native/snes_native_steps.h`, a power of two for the hash of `snes_backend.c`; 32,768 would add 192 KiB of static arrays to the game, and moves
the Super Nintendo's quick-state key), but it is not the limit that binds: what travels is bounded by the field caps of `path_profiles.LEGACY_FIELDS` (`ram_refs` and
`ram_opcode_refs`, 16,384 rows each), which the exchange validates and from which the site's limits are generated (`tools/build_web_limits.py`); a record over a cap is refused
by a converter that does not know the new one and by the site until its limits are deployed. So a raise is a format and site decision, not a one-line change; none is made here.

Stamps (`compilation_inputs.role_stamps`, the tree of `e4ec565b` against this one): the game stamps of the Super Nintendo move, and of the Mega Drive, the Neo Geo, the CPS-1, the
CPS-2, the PC Engine and the PlayStation with it (`console16.py` is a game input of those machines: it holds the report key and the log line; `supernintendo.py` is the
Super Nintendo's); no host and no build stamp moves, and the quick-state key does not (no native file and no pinned revision changes).

## Master System and Game Gear: the cap on compiled RAM windows is counted (1.7.3)

The banked engine compiles at most 4,096 RAM windows per ROM (`library.PATTERN_LIMIT`; the generator reads the same file). `GameMemory.code_patterns()` cuts at that limit, so the
report's `compiled_windows` and `pending_windows`, both taken from it, could never show that a window was left out. The report now says it: `learning.native_profiles` gains
`window_limit` (4,096) and `windows_over_limit`, the number of distinct windows the ROM's journal, the candidates of its own feedback and the shared hints hold beyond the limit
(0 when none was left out; the journal itself keeps them). Nothing is compiled differently and no game changes: the largest known ROM holds 0 of them in the shared base, so the cap is a
bound today and now a visible one. Reports, not games.

**What moves.** `retrorecomp.core` and `retrorecomp.library` are inputs of every console: the game stamp of every machine then moves with this change like with any edit of `core.py`
(the generated game is the same); the host stamps do not move. The quick-state keys of the Amiga, the Atari ST and the Nintendo 64 take their machine's
build stamp, so they move (they move in 1.7.3 anyway); the other keys do not. An export made before carries no `windows_over_limit` (it reads as absent, not as 0).

## Master System, Game Gear: the Z80 chain made ready for a second Z80 machine (1.7.3)

**What changes.** The banked Z80 engine carried the Sega mapper as constants: the bank key `b0, b1, b2`, three 16 KiB slots, a first
KiB that never pages, code from RAM at `pc >= $C000`, the plain Z80 cycle table and /INT sampled at the start of a step. They are now
one description per machine, `Z80Machine` in the new `retrorecomp/z80_chain.py`, which the profiles of the Master System and the Game
Gear name (`z80_machine = SEGA_MAPPER`). The emitter (`native/banked_emitter.inc`) reads it and names no mapper or address of its
own; the step loop (`native/banked_runtime.inc`) is unchanged, and `z80_chain.runtime_source` renders its machine-dependent lines.
The description also has what a second machine will need and no machine uses yet: wait states per M1 cycle, /INT read at the end of
the instruction, and a second way to key the code, by a region map over several sources with RAM in any region (`Z80RegionMap`).
A machine also names the folders of its own build of the translator (`generator_tag`; `core.dependencies` and
`core.compiler_signature` take the machine), and `cpu.prepare_reference` can make the reference CPU count its M1 cycles
(`m1_counter`), from which the counted fallback adds the wait states. For the Sega mapper the tag is empty and the count is off:
the same folders, the same signature, the same reference CPU. No machine is added.

**The output is identical.** For the Master System and the Game Gear nothing a conversion writes changes. Proof, three conversions
with the real command line (portable toolchain, Windows), once from main `f12dc2df` and once from this change, in two separate
checkouts with a library of their own:
- Sonic The Hedgehog (Master System, banked), Sonic The Hedgehog (Game Gear, banked), Alex Kidd in Miracle World (Master System,
  `--backend functions`).
- The 146 files the translator generates and the 77 other sources and inputs of the three projects (the patched glue, the Z80 headers,
  the reference CPU, the configuration) are equal byte for byte; the three build logs differ by the checkout path and the times.
- The three delivered executables are equal byte for byte, and so are the unpacked ones.
- The 29 run records are equal but for wall-clock times and the checkout path (frames, VDP traces, RAM, final CPU state, native and
  interpreted counts).

`tests/test_z80_chain.py` pins that the step loop rendered for the Sega mapper is the file itself, and what another machine renders.
The region-map form was run once in an authored harness (two sources, a map that changes, RAM in a low region, an instruction across
a region edge, one wait state per M1): 23 checks. It is not a qualification of any machine, and it says nothing of CPU fidelity,
hardware fidelity, gameplay or latency.

**Hot path:** no. The generated C of a Master System or Game Gear game is the same text, and the executables are the same bytes.

**What moves:** the game stamps of the Master System and the Game Gear (their profiles, the new module, the group `shares:z80_main`
that now holds `retrorecomp/cpu.py`). `native/banked_emitter.inc` and `retrorecomp/core.py` are game-stamp inputs of every console,
so **every console's game stamp moves** (it moves in 1.7.3 anyway, see the next section). Host and build stamps do not move.

**Quick states:** the keys of the Amiga, the Atari ST and the Nintendo 64 take their machine's build stamp, which `core.py` is an
input of, so they move (they move in 1.7.3 anyway). The Master System and the Game Gear have no such key; the other keys hash none of
the files changed.

## Every console: a step still writing goes past its time limit (1.7.3)

A player's small PC needed more than 30 minutes to compile Kirby's Adventure, and the conversion stopped at the step's fixed limit
while the compiler was still finishing files. The build and generation steps (`core.run`: CMake, the compilers, the recompilers) now
go past their limit while they are still writing (a compiler prints a line per finished file), as long as their last line is younger
than the limit, up to four times the limit (`PROGRESS_LIMIT_FACTOR`). A step that writes nothing for a whole limit is stopped as
before, and Stop still kills it at once. Replays and probes keep their fixed limit. The shared setup lock (the SDL build) waits as long.
A step stopped this way is named with the time it ran, in minutes. The game report lists the five languages a generated game ships
(`ui_languages`; it listed the converter's eight), and the CPS-1 and CPS-2 print "no interpreter on the routes played" when a set is
ready without a fallback, as the PC Engine does. Proof: `tests/test_stop_now.py` (a writing step past its limit, a silent one stopped at
it, an endless writer stopped at the ceiling, text decoded as `subprocess.run` does). **Hot path:** no, nothing in a game changes.
**What moves:** `retrorecomp/core.py` and `batch.py` are game-stamp inputs of every console, so **every console's game stamp moves**:
an export of 1.7.2 is converted again at the upgrade (the quick upgrade above, from its learned paths). The shared paths of the base are kept (they are qualified by the
recompiler's revision, not by this stamp). **Quick states:** the keys of the Amiga, the Atari ST and the Nintendo 64 take their machine's build stamp, which this change moves, so they move; the other keys hash none of the files changed (see the index above).

## Commodore Amiga: Denise's line work by table and by word, Agnus's clock step inlined (1.7.3, Agnus/Denise step 1)

Hand optimisations of emulated code, through vAmiga's adaptation (`retrorecomp/amiga_vamiga.py`): the same events at the same instants and the same bytes in every buffer after each
function, fewer operations. Denise's draw routines take a shift register's slices from a table and write the line buffer four or two entries at a time; when both parities are armed
at the same offset one pass writes what the two passes wrote. The dual-playfield translation runs vAmiga's own loop once on the 256 possible bytes for a playfield state and then
looks each pixel up. The palette pass takes eight entries at a time where none is border. `Agnus::execute`, called at every colour clock, is defined in its header so it can be
inlined. Agnus and Denise stay emulated; nothing here is specialised from a game. ThinLTO of the Core, the session and the player (`RR_AMIGA_THINLTO`, clang only; llvm-mingw on
Windows) is on: a quiet-PC timing on 10 November 2026 (Lotus 2's native game, 2,400 frames of a racing route, one core, two interleaved runs per build) gave 2.571 ms of
machine time per frame before this step, 2.245 ms with it (-12.7 %) and 1.992 ms with it and ThinLTO (-11.2 % more), past the 3 % bar Arthur set; the two ThinLTO runs differed by
7 %. A second quiet pass on 11 November (four interleaved rounds, the rounds of each build within 3 %): 2.493 ms before, 2.158 ms with this step (-13.4 %), 1.887 ms with ThinLTO
(-12.6 % more); the 7 % did not come back. This is the cost of a frame on one PC, not a latency.
Proof: `tools/amiga_display_selftest.py --against` the build made before the change: 40 scenarios of 4 frames (1,301,275 instructions) and the 12 of the default run, every
instruction's record and every frame's record equal; each of the four new paths broken on purpose in its own build is seen (in 3 to 6 scenarios of 6). Lotus 2's native game and the
reference player, built before and after (and after with ThinLTO), give the same trace on every one of 3,600 frames of a racing route (picture, sound, RAM, registers). The first-read
conversions are not done yet. **What it brings:** the timing above, on one game; an earlier estimate from shares of a loaded PC was 12-17 % (21-25 % on a dual-playfield game). **Hot path:** this is one. **What moves:** vAmiga's adaptation and the Amiga's game stamp; no other console. **Quick states:** the Amiga's key moves, as between any two Amiga
builds; the dual-playfield table is derived and rebuilt after a load.

## Commodore Amiga: a line's bitplane slots taken in a batch (1.7.3, Agnus/Denise step 2)

Agnus no longer schedules an event for every bitplane slot of a line whose plan allows it. At the start of such a line its bitplane DMA slots are marked taken on the bus, as
vAmiga's own events mark them before anyone else in their colour clock, and they run later in their own order, each at the beam position of its slot, as soon as something could
see them: a custom register access by the CPU or the Copper, a chip RAM write (CPU, Blitter, disk DMA, the host's patches) into a fetch still to come, a read of the open bus,
the start of a register-change event (HSYNC and EOL among them), and vAmiga's own bitplane event. The data bus keeps the colour clock of its last value, so that a fetch run late
never covers a later one. The guard, decided per line: no AGA, never line 0 (where a host frame ends), every bitplane DMA slot between $18 and $E1, no super-hires fetch, each
plane's modulo on its last fetch, every fetch in chip RAM; a new plan in the middle of the line (DDF, BPLCON0, DMACON, the vertical window) or a pointer moved out of chip RAM gives
the rest of the line back to vAmiga's events. Through vAmiga's adaptation (`retrorecomp/amiga_vamiga.py`, MPL-2.0 edits). Agnus stays emulated: the same work, at fewer
scheduled instants; nothing is specialised from a game. The lines and words batched, on events and given back are counted per route in the conversion report
(`final_checks.agnus_denise`, with the device notes under `hardware_devices`).
Proof: `tools/amiga_display_selftest.py` now runs each scenario batched and with `--per-slot` (every line on vAmiga's events) in the same build: 12 scenarios of 4 frames (420,350
instructions; 9,755 lines batched, 488 given back midway, 5,069 on events), every instruction's record and every frame's record equal. `--against` the frozen build of step 0:
40 scenarios of 4 frames (1,297,343 instructions; 32,161 lines batched, 1,940 given back, 16,119 on events), all equal. The scenario program gained reads of write-only registers
(they write the last bus value into them), BPL1DAT writes and pointer writes. A first version missed one case, found by the self-test on 9 NTSC scenarios out of 52: on an NTSC
long line vAmiga runs the bitplane event of position 227, which came before slots still pending; that event now runs them first. Each barrier broken on purpose in its own build is seen against `--per-slot` on 8 other scenarios: the
register-event barrier 8 of 8, the give-back of the marks 8 of 8, the custom read barrier 7, the custom write barrier 6, the bus clock 6, the bitplane-event barrier 2 (the NTSC
ones), the chip RAM write barrier only 1 of 8 (a random write seldom lands ahead of the beam in the same line: that barrier is the least exercised). Lotus 2's native game and
the reference player built with this step (and ThinLTO) give the same trace as the build before step 1 on every one of 3,600 frames of a racing route. First-read conversions
with the real command line (11 November 2026): Lotus 2, Pinball Dreams (NTSC) and Shadow of the Beast, two routes of 3,600 frames each, every frame equal to the fresh
reference, 0 instructions interpreted. **What it brings:** on a quiet PC, 11 November 2026, one core, Lotus 2's racing route of 2,400 frames, four interleaved rounds, the
machine time per frame goes from 1.887 ms (step 1 with ThinLTO) to 1.809 ms (-4.1 %; rounds within 2.1 %), past the 3 % bar; one game, not a latency. **Hot path:** this is one. **What moves:** vAmiga's adaptation and the Amiga's game stamp; no other
console. **Quick states:** the Amiga's key moves, as between any two Amiga builds; the batch state is derived, never saved (line 0, where a state is taken, never has one).

## Commodore Amiga: a quiet line's pass in one loop (1.7.3, Agnus/Denise step 3)

At the end of every visible line Denise translates its line buffer into colour indices (`translate`), draws the sprites, checks playfield collisions and turns the indices
into the texture row (`colorize`). On a quiet line the colour index of each buffer byte depends only on that byte and on the line's start state, so `translate`'s own loop is run
once on the 256 possible bytes for that state (kept in a table, rebuilt when the state changes) and the row is written in one pass: index through the table, then the palette
or the border colour, eight entries at a time where none is border. Colour changes inside the line are applied between chunks, as `colorize` applies them; the collision check
runs as before. Quiet means: no sprite armed or recorded in the line, no BPLCON0, BPLCON2 or BPLCON4 change in it, no HAM, no super-hires, no border sprites, no hidden bitplanes
or X-ray layers, not AGA, and the next line visible (vAmiga's VBLANK branch reads the buffers `translate` leaves, so the last visible line takes vAmiga's pass). Every other line
takes vAmiga's line pass. Through vAmiga's adaptation (MPL-2.0 edits). Denise stays emulated; the plan's draw list and per-game routine keys were not needed for this first
form, so nothing is specialised from a game: it is a hand optimisation of the same work, with a guard. Counted per route in `final_checks.agnus_denise` (visible lines in one
pass, on vAmiga's pass).
Proof: the display self-test with steps 2 and 3 against `--per-slot` (both off) on the 12 default scenarios (12,176 visible lines in one pass, 1,460 on vAmiga's pass) and
`--against` the frozen build of step 0 on 40 more (37,896 and 6,560), every instruction's and every frame's record equal. A first version differed on Denise's snapshot only, with
the same pictures: `translate` writes its end-of-line entry into the change history before clearing it, and those entries are saved; the one-pass line now does the same. Each
rule broken on purpose in its own build is seen against `--per-slot` on 8 other scenarios: a wrong table entry 6 of 8, a colour change skipped 7, the border ignored in a block 6,
the collision check skipped 8, the sprite guard off 2, the BPLCON-change guard off 6, the history entry not written 1. Lotus 2's native game and the reference player built with steps 2 and 3 give the same trace as the
build before step 1 on every one of 3,600 frames of a racing route; on that route 1,123,512 lines were batched and 3,601 ran on events (line 0 of each frame, none given back),
and 1,029,889 visible lines were passed in one loop against 3,601 on vAmiga's pass (the last visible line of each frame). **What it brings:** on the same quiet pass, 1.809
to 1.710 ms per frame (-5.5 %; rounds within 0.7 %); steps 1 to 3 with ThinLTO together, 2.493 to 1.710 ms (-31.4 %) on Lotus 2's route, one PC, not a latency. **Hot
path:** this is one. **What moves:** vAmiga's adaptation and the Amiga's game stamp; no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds;
the table is derived, never saved.

## Commodore Amiga: stage 7's bus model in shadow, never in an export (1.7.3, stage 7 checkpoints 0-2)

**What changes.** A bus and DMA model of our own (`native/amiga_machine/amiga_bus.*`, MIT) can be computed beside vAmiga, line by
line, to compare its slots and its CPU waits with vAmiga's. Its hooks in vAmiga's adaptation (MPL-2.0 edits) sit under
`#ifdef RR_AMIGA_SHADOW`.
- The CMake option `RR_AMIGA_SHADOW` is OFF by default. An export is never built with it.
- Only the display self-test and private reference players turn it on.
- Without it, every hook is removed by the preprocessor, so an export compiles the same code as before.

**Hot path:** no, in an export: the hooks are not compiled.

**What moves:** the text of the hooks is part of vAmiga's adaptation, so its digest moves, and with it the Amiga's game stamp. No
other console moves.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the idle disk controller's events caught up (1.7.3, stage 7 checkpoint 3a)

**What changes.** vAmiga's disk controller has an event about every 56 colour clocks, whether or not a floppy is in use. In a WHDLoad
install that is 1,269 events per frame on every game, between 4 and 21 % of all the machine's events.

**The guard.** The controller is idle when:
- no drive is selected;
- its DMA is off;
- DSKSYNC is not zero;
- its shift register already holds zero.

An idle controller's event only shifts zeros in, writes a zero byte into its FIFO and advances the rotation delay: it cannot raise an
interrupt or touch memory.

**How the events are held back.**
- The events after one are taken off the scheduler, up to 64 of them, and never past the host frame's end (the first instruction after
  line 0's HSYNC) as it is known when they are taken. A frame cut short later can still end with some held back; the events that are
  due run before any quick state is taken (see "quick states on a frame cut short" below).
- One event is scheduled at the time of the last of them. The others run in order when it comes, or when something could see the
  controller first: its registers (DSKLEN, DSKDAT, DSKBYTR, DSKSYNC), the CIA-B port that selects a drive and its motor.
- Their times are those vAmiga's own arithmetic gives: each event runs on the first colour clock at or after its trigger, and the next
  is scheduled from there.
- A barrier inside Agnus's events (a Copper or delayed write) runs the events strictly before its colour clock. A CPU access runs those
  of its own clock too, as vAmiga's order is.

This is done through vAmiga's adaptation (MPL-2.0 edits). Paula stays emulated, and nothing is specialised from a game.

**Proof.**
- The display self-test now compares each scenario with every disk event on vAmiga's scheduler (`--per-slot` turns the catch-up
  off). Its programs also read DSKBYTR, write DSKSYNC (zero now and then) and DSKLEN, and select drive 0 and its motor through CIA-B.
- 52 scenarios of 4 frames: 167,806 disk events held back in 2,725 batches (420 of them run at a barrier), every instruction's and
  every frame's record equal (Paula's and Agnus's snapshots included).
- One held-back event lost on purpose is seen in 52 of 52 scenarios.
- Two first versions were caught by these records:
  - one added the delay to the trigger instead of to the colour clock the event runs on;
  - one let a batch run past the host frame's end.
- Lotus 2's native game and the reference player built with this change give the same trace as the build before step 1 on every one
  of 3,600 frames of a racing route.
- The reference player gives the same trace as before on Rick Dangerous, Lemmings and Civilization (main routes, 3,600 frames each).
- On those four games the disk events left on the scheduler go from 1,269 to 21 per frame.

**What it brings:** timed together with the idle sprite slots below (one quiet-PC pass for all of checkpoint 3).

**Hot path:** this is one.

**What moves:** vAmiga's adaptation and the Amiga's game stamp; no other console.

**Quick states:** the Amiga's key moves, as between any two Amiga builds. The held-back events that are due run before a state is
taken.

## Commodore Amiga: the idle sprites' slots left out of their lines (1.7.3, stage 7 checkpoint 3b)

**What changes.** With sprite DMA on, Agnus has two slot events per sprite on every line (16 per line), even when no sprite is shown.
On Lotus 2 that is 4,563 events per frame with 16 fetches. On Civilization it is 4,321 events with 73 fetches, a third of all its
events.

**The rule.** A sprite's cycle does nothing on a line where its DMA is off and that is not its stop line. Both are known at the line's
start, since the sprite's DMA state is updated at $E1 of the line before.
- Such a sprite's two events are left out of the line's schedule.
- A write to its SPRxPOS or SPRxCTL puts it back for the rest of the line. vAmiga always applies such a write by a register-change
  event, before the slot events of its colour clock.
- Line 0, where the host frame ends, keeps every event, and so does AGA.

This is done through vAmiga's adaptation (MPL-2.0 edits). Agnus stays emulated, and nothing is specialised from a game.

**Proof.**
- The display self-test compares each scenario with every sprite slot on the schedule (`--per-slot`, or `--spr-off` alone).
- 52 scenarios of 4 frames: 892,295 sprite slot events left out, every instruction's and every frame's record equal. (An earlier
  count, 892,752, counted some twice; see "quick states on a frame cut short" below.)
- An armed sprite taken for idle on purpose is seen in 51 of 51 scenarios that show sprites.
- Lotus 2's native game and the reference player built with checkpoints 3a and 3b give the same trace as the build before step 1 on
  every one of 3,600 frames of a racing route.
- The reference player gives the same trace on Rick Dangerous, Lemmings and Civilization (main routes, 3,600 frames each).
- First-read conversions with the real command line, checkpoints 3a and 3b together (11 November 2026): Lotus 2, Rick Dangerous,
  Lemmings and Civilization (with the player's Kickstart 1.3).
  - Two routes of 3,600 frames each, every frame equal to the fresh reference; the compressed copy, the resload log and the quick-state
    restart are equal too.
  - 0 instructions interpreted, but Civilization's 19, which are all the Kickstart's, as in 1.7.2.

**What it brings** (checkpoint 3 as a whole, idle disk and idle sprite slots together): the machine's time per frame, measured
in one quiet-PC pass on 11 Nov 2026 (Windows, one core, native game, 3 rounds of 2,400 frames, median of the rounds):

| Game | Before Agnus/Denise step 1 | Steps 1-3 (1.7.3) | Plus checkpoint 3 | Against steps 1-3 |
|---|--:|--:|--:|--:|
| Lotus 2 | 2.529 ms | 1.748 ms | 1.516 ms | -13.3 % |
| Rick Dangerous | 2.157 ms | 1.368 ms | 1.355 ms | about -1 % (inside the spread) |

- Lotus 2 gains in each round (-12.2 %, -13.8 %, -13.3 %); the rounds spread by 1.5 % at most.
- Rick Dangerous has no sprite event to leave out, and its gain is smaller than the spread of its rounds (up to 4.9 %).
- This is machine time only. It says nothing about physical latency.

**Hot path:** this is one.

**What moves:** vAmiga's adaptation and the Amiga's game stamp; no other console.

**Quick states:** the Amiga's key moves; the line's set of idle sprites is derived, never saved (line 0 has none).

## Commodore Amiga: quick states on a frame cut short, and the idle sprites counted once (1.7.3, stage 7)

**What changes.**
- **Before a quick state is taken,** the idle disk controller's held-back events that are due now run, and the next one is scheduled.
  A batch is bounded by the frame's end as known when it starts. A frame cut short after that can end with events held back: VPOSW
  clearing LOF, or BEAMCON0 switching from PAL to NTSC. A snapshot keeps none of those events.
- **After a quick state is loaded,** stage 7's derived state of the timeline that was left goes: the disk controller's held-back
  events, the line's idle sprites, and the mark of Agnus's event loop.
- **The count of idle sprite slot events** counts each slot once, when its line ends. A mid-line DMACON change or a sprite woken
  inside its line used to count some slots twice. This changes the report's counter only, not the machine.

This is done through vAmiga's adaptation (MPL-2.0 edits) and the session. Agnus and Paula stay emulated.

**Proof.**
- The display self-test runs two new scenarios: every frame starts long and PAL and is cut short near its end, through VPOSW in one
  and BEAMCON0 in the other. A quick state is taken at the end of frame 1 and loaded back at the end of frame 3.
  - Every record is equal to the run with every event on vAmiga's scheduler. Held-back events were run at a frame's end 5 times in
    each scenario.
  - Leaving out the run before the snapshot, or the clearing after the load, is seen in both scenarios.
- The 52 random scenarios are unchanged: every record is equal, with no frame ending with events held back.
- Stage 7's model in shadow on wave 1 (Lotus 2, Rick Dangerous, Lemmings and Civilization, 3,600 frames each, the reference player):
  0 differences, and every figure is the same as before this change.
- Lotus 2 converted by the real command line: two routes of 3,600 frames, each frame equal to the fresh reference, with 0
  instructions interpreted. The compressed copy and the quick-state restart are equal too.

**Hot path:** no. The run before a state is taken and the clearing after a load happen only at a quick state; the count of a line's
idle sprite slots happens once per line.

**What moves:** vAmiga's adaptation, the session, and so the Amiga's game stamp. No other console moves.

**Quick states:** the Amiga's key moves. A state of an earlier build is refused, as between any two Amiga builds.

## Commodore Amiga: the Blitter served alone on its colour clock, tried and reverted (1.7.3, stage 7 checkpoint 4)

Not in any build. Checkpoint 4 served the Blitter's event alone when no other slot could be due on its colour clock. Its checks were
equal to vAmiga's. On a quiet PC (12 Nov 2026), it timed 2 to 3 % slower than checkpoint 3 on Lotus 2 and on Rick Dangerous, so it was
reverted. Nothing of it remains, and no stamp moved.

## Commodore Amiga: checkpoint 3's counters in the conversion report (1.7.3, stage 7)

**What changes.** Each route's `final_checks.agnus_denise` now also counts what checkpoint 3 did:
- `disk_idle_batches`, `disk_idle_batches_at_event`, `disk_idle_batches_at_barrier` and `disk_events_held_back`, for the idle disk
  controller;
- `sprite_slot_events_left_out`, for the idle sprites.

The `hardware_devices` details of `agnus_copper` and `paula` say what these are. Agnus and Paula stay emulated. A report of an earlier
build reads 0 for each of them.

**Hot path:** no. The counters existed already; the session only writes them at the end of a run.

**What moves:** the Amiga's game stamp (the session and the conversion module); no other console.

**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Exports of 1.7.1 in 1.7.2

1.7.2 is the release after 1.7.1 (published on 8 November 2026). This section is the index of its changes, one line per section below (or per machine page when a change has no
section here), with the stamps that section says move. Each section computed its stamps for its own change alone, on the tree of its branch; the totals are under the table and were
computed on `main` on 10 November 2026.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Sony PlayStation: two discs at once no longer fetch Beetle PSX together](#sony-playstation-two-discs-at-once-no-longer-fetch-beetle-psx-together-172) | the PlayStation only (`920cf82497a6` to `4a3b197254a5`) | none | no key moves: the PlayStation key hashes the Beetle adaptation and the session files, which do not change |
| [PC Engine / TurboGrafx-16: the larger capture format, shared paths, the walk repair, and the exit from the experimental status](#pc-engine--turbografx-16-the-larger-capture-format-shared-paths-the-walk-repair-and-the-exit-from-the-experimental-status-172) | the PC Engine only (each section gives its step) | none | the PC Engine key moves (the bridge and the engine revision change) |
| [PC Engine / TurboGrafx-16: a Backup RAM beside the game](#pc-engine--turbografx-16-a-backup-ram-beside-the-game-172) | the PC Engine only (each section gives its step) | none | the PC Engine key moves (the bridge and the engine revision change) |
| [Atari ST: Hatari's timer D patch on, and the native code compiled better](#atari-st-hataris-timer-d-patch-on-and-the-native-code-compiled-better-172) | the Atari ST only | none | the Atari ST key moves, as between any two Atari ST builds |
| [Atari ST: a write after a seek without verify finds its sector](#atari-st-a-write-after-a-seek-without-verify-finds-its-sector-172) | the Atari ST only | none | the Atari ST key moves, as between any two Atari ST builds |
| [Atari ST: Hatari's code specialised per opcode, and chained](#atari-st-hataris-code-specialised-per-opcode-and-chained-172) | the Atari ST only | its host stamp, through its notice (`licenses/hatari.md`) | the Atari ST key moves, as between any two Atari ST builds |
| [PC Engine / TurboGrafx-16: the play route answers the game](#pc-engine--turbografx-16-the-play-route-answers-the-game-172) | the PC Engine only (each section gives its step) | none | the PC Engine key moves (the bridge and the engine revision change) |
| [Commodore Amiga: the icon's DATA ToolType names the data folder](#commodore-amiga-the-icons-data-tooltype-names-the-data-folder-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a file the game saves reaches the disk whole or not at all](#commodore-amiga-a-file-the-game-saves-reaches-the-disk-whole-or-not-at-all-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a conversion that fails with remembered data is tried again without it](#commodore-amiga-a-conversion-that-fails-with-remembered-data-is-tried-again-without-it-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the report and the F2 menu say less than they did](#commodore-amiga-the-report-and-the-f2-menu-say-less-than-they-did-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the keyboard's power-up handshake is over when a slave starts](#commodore-amiga-the-keyboards-power-up-handshake-is-over-when-a-slave-starts-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the player's own record](#commodore-amiga-the-players-own-record-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the keyboard reaches a game that never enables its interrupt; F1-F4 on the long route](#commodore-amiga-the-keyboard-reaches-a-game-that-never-enables-its-interrupt-f1-f4-on-the-long-route-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a long route at the extended level](#commodore-amiga-a-long-route-at-the-extended-level-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the Blitter's copy blits, specialised routines by shape (recompilation stage 6)](#commodore-amiga-the-blitters-copy-blits-specialised-routines-by-shape-172-recompilation-stage-6) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a sweep beyond the routes (recompilation stage 4)](#commodore-amiga-a-sweep-beyond-the-routes-172-recompilation-stage-4) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: 68000 forms translated to C (recompilation stage 3)](#commodore-amiga-68000-forms-translated-to-c-172-recompilation-stage-3) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the instructions' lengths come from Moira, and no recompiler is needed](#commodore-amiga-the-instructions-lengths-come-from-moira-and-no-recompiler-is-needed-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: Moira's code specialised per opcode, and chained (recompilation stage 2)](#commodore-amiga-moiras-code-specialised-per-opcode-and-chained-172-recompilation-stage-2) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: a debugging recorder off, the resload traps without breakpoints (recompilation stage 1)](#commodore-amiga-a-debugging-recorder-off-the-resload-traps-without-breakpoints-172-recompilation-stage-1) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: the guard compares what the CPU has latched](#commodore-amiga-the-guard-compares-what-the-cpu-has-latched-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: Kickstart words a slave patched run native too](#commodore-amiga-kickstart-words-a-slave-patched-run-native-too-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| [Commodore Amiga: an archive with an intro or editor slave beside the game](#commodore-amiga-an-archive-with-an-intro-or-editor-slave-beside-the-game-172) | the Amiga only (each section says so) | none | the Amiga key moves, as between any two Amiga builds |
| Computers: full guest typing gives F1 to the guest, and the help page names Ctrl+Alt+K ([CONTROLS.md](CONTROLS.md); no section of this page) | none | the host stamps of the X68000, the Amiga and the Atari ST (the shared computer adapter and their own) | no key moves |
| Atari ST: states that continue with their sound, disk writes kept beside the state, long routes, the panel ([ATARI_ST.md](ATARI_ST.md); no section of this page) | the Atari ST only | none | the Atari ST key moves |
| Tests: the window and reconvert tests no longer write the player's real `Export/datas` (no section of this page) | none | none | none |

Taken together (`compilation_inputs.role_stamps` of the seventeen profiles, the tree of `v1.7.1` against `main`, Windows, Python 3.14): **the game stamps of the PC Engine,
the Amiga, the Atari ST and the PlayStation move**, **the host stamps of the X68000, the Amiga and the Atari ST move**, and **no build stamp moves**. Every other machine is
unchanged.

| Machine | Game stamp (v1.7.1, now) | Host stamp (v1.7.1, now) | Build stamp |
| --- | --- | --- | --- |
| Master System | `63c93fcb0264` (same) | `62a7e9f65d83` (same) | `fe2d99b3cd5e` (same) |
| Game Gear | `70eafce5937a` (same) | `fa5e7fa22b05` (same) | `f5671c38cf26` (same) |
| Game Boy | `b218f94d2c75` (same) | `2a0942586a4a` (same) | `819a054ad881` (same) |
| NES | `af5a3a096738` (same) | `39c36bfa861a` (same) | `8e0941f93b43` (same) |
| Mega Drive | `ed3a49ab59a8` (same) | `8f4324fbcb85` (same) | `9615ff2e96c8` (same) |
| Super Nintendo | `064bd8544d76` (same) | `d35383911455` (same) | `3f0a58ad3c7c` (same) |
| Neo Geo | `b45ca489a2c9` (same) | `f1fde4b7a652` (same) | `110349f043bd` (same) |
| X68000 | `107b51de2145` (same) | `55ac9db11502`, `be9dae27aacf` | `5903c0449429` (same) |
| CPS-1 | `28dd85714948` (same) | `0220746ac9ad` (same) | `2782cd370f91` (same) |
| CPS-2 | `cb7b5d304275` (same) | `7889559074ad` (same) | `81a51ad49349` (same) |
| PC Engine / TurboGrafx-16 | `ebcbc2a403cd`, `aa7913b68d39` | `3da7363bd893` (same) | `66d912662e5c` (same) |
| Game Boy Advance | `1658c523234f` (same) | `7b18d021f143` (same) | `6b70933a9b0a` (same) |
| Amiga | `ba01a0a7e76e`, `6854eee76d0e` | `b264a452712e`, `8ca835ce1027` | `92ca8a0c142c` (same) |
| Atari ST | `fa09328f914f`, `e6f3506a6be7` | `f8a69516f53e`, `3b7c6f50488a` | `54b75964897d` (same) |
| Nintendo 64 | `ec87144eb331` (same) | `3c4f6ccca458` (same) | `4f6fedf926c7` (same) |
| Adventure (ScummVM) | `42dfc172e91c` (same) | `82088d749a09` (same) | `05417bbcea96` (same) |
| Sony PlayStation | `920cf82497a6`, `4a3b197254a5` | `5dbdb5df79ca` (same) | `b6c9cf73b176` (same) |

(First twelve hexadecimal digits of each stamp.) `LEGACY_GAME_STAMPS` stays empty. **So every export of 1.7.1 of the PC Engine, the Amiga, the Atari ST and the PlayStation is
converted again, from its qualified paths, once, when the player updates**, and the window offers it; it is not a quick host-only upgrade. **An X68000 export is upgraded**: its
host stamp alone moves, so it is rebuilt from its paths with no rediscovery. The exports of the other machines are not touched.

**Quick states.** The **PC Engine key moves** (it hashes the engine revision and the bridge files `pce_machine.cpp`, `pce_machine.h` and `pce_main.c`, which change), and the
**Amiga and Atari ST keys move** (each follows its machine's build, which changes): a quick state of 1.7.1 of those three machines is refused cleanly (no compatibility key is
carried, [GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state. The **PlayStation key does not move**: its game stamp moves for the setup gate, but the key hashes the
Beetle adaptation and the session files, which do not change, so a PlayStation state of 1.7.1 loads in the rebuilt export. The X68000 key hashes none of the files that changed (the
change is in the host adapter). The other machines are not rebuilt. **Cartridge saves** are kept on every machine, and the PC Engine's new Backup RAM file starts formatted.

## Sony PlayStation: two discs at once no longer fetch Beetle PSX together (1.7.2)

The pinned Beetle PSX checkout in `.deps` is shared by every disc, but only the game's own work folder was locked. Two discs converted at once on a fresh `.deps` could both clone it. Fetching it now goes through the shared setup gate, as the other machines' setups do. Nothing changes in the machine or in a game.

**What moves:** only the PlayStation's game stamp: game `920cf82497a6` to `4a3b197254a5` (`psx_beetle.py`). Its host and build stamps and every other console's stamps do not move. A PlayStation export of an earlier version is rebuilt when it is upgraded, to the same machine.

## PC Engine / TurboGrafx-16: the larger capture format, shared paths, the walk repair, and the exit from the experimental status (1.7.2)

**Engine pin** `81b5c231` to `6bb848e8` (pcenginerecomp, ABI 29). A card that needs more than 65,536 instruction identities gets the engine's larger capture format (up to 1,048,576, past it left out and counted): Street Fighter II' Champion Edition now runs 0 interpreted instructions on its three routes, where it ran 19.3 %, 33.5 % and 74.7 % interpreted; its game is 25.4 MB packed and its conversion takes about 34 minutes on its own. **Shared paths**, numbers only, in the experimental tier of the base: a record is made from a passed conversion's captures, and a conversion that receives paths gives them to the engine as declared roots, never as captures ([PC_ENGINE.md](PC_ENGINE.md#7-shared-paths)). **The walk repair:** where the play walk left a game paused, one more Run press is kept if the game answers (Gradius at frame 7,811). **The fetch of the engine** goes through the shared setup gate, so two cards at once on a fresh `.deps` no longer clone it together. **Status:** supported, on the owner's decision of 10 November 2026 after playing the fifteen exports of this tree ([QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)). **The limit he saw:** native code covers what the conversion's own routes ran (about one minute of play and five minutes of pseudo-random walk), not the whole game; code past that runs through the interpreter, counted and shown in the game. The routes are thinnest on Boxyboy (after Start it waits on a screen the walk does not confirm), Military Madness, Space Harrier and Santatlantean (their long walks stall on a prompt or a loop); the owner saw it on Boxyboy after Start. A PC Engine game keeps no player's record yet, so the code a player reaches is not made native at the next conversion. The conversion report's `runtime_feedback.recording_default` reads `true` for the PC Engine, but no PC Engine game records anything: its F12 line says the record is off and stays off. 1.7.3 corrects the field together with the record itself. Evidence: the 15-card panel on Windows and on a Debian 13 PC, 45 of 45 routes equal ([PC_ENGINE.md](PC_ENGINE.md#the-panel-of-the-release-tree-9-november-2026)).

**Hot path:** the new pin calls a bus observer on every read and write of the CPU (no observer is set in a game). **Speed**, measured on a quiet PC, 10 November 2026, one core, the headless attract route with no input, the best of three runs of 2,400 frames, host time only: against games built with the 1.7.1 pin `81b5c231` (no published 1.7.1 PC Engine export exists to measure), the frame cost is 1.09x on Blazing Lazers (4.44 to 4.84 ms a frame) and 1.04x on Street Fighter II' CE (4.49 to 4.69 ms; its old game ran 19.3 % interpreted on that route), and Street Fighter II' CE starts in 1.40 s instead of 0.21 s (its game is 25.4 MB). The bus observer of the new pin is ruled out as the cause: the same module of Blazing Lazers built with the observer compiled out costs the same (4.81 against 4.76 ms a frame, within noise). Where the rest comes from (the module the new engine emits, the rest of its runtime, the Backup RAM) is not measured apart. **What moves:** only the PC Engine's game stamp: game `4d4c66fc090c` to `aa7913b68d39` (`native/pce_machine.cpp`, `native/pce_machine.h`, `native/pce_main.c`, `pce_conversion.py`, `pce_build.py`, `pce_knowledge.py`, `systems/pc_engine.py`); its host and build stamps and every other console's stamps do not move. **Exports:** a PC Engine export of an earlier version is rebuilt when it is upgraded; its Backup RAM file is kept. **Quick states:** refused cleanly, as after any change of the bridge.

## PC Engine / TurboGrafx-16: a Backup RAM beside the game (1.7.2)

A game can now keep the 2 KiB of the console's backup unit between runs. Bank `$F7` is mapped as plain RAM by our bridge, on the same engine pin and with no change to the engine. With no file it starts with the file system's header, a written choice ([PC_ENGINE.md](PC_ENGINE.md#6-saves)). The file is `datas/saves/<game>-<card>.rrsram`, beside the other machines' saves; a damaged or wrong-size file is set aside as `.unusable-N` and never blocks a game. Boxyboy, which showed "FILE NOT CONNECTED. COPY THE PASSWORD", now starts and saves.

**What moves:** only the PC Engine's game stamp: game `750e062dca69` to `4d4c66fc090c` (`native/pce_backup.c`, `native/pce_machine.cpp`, `native/pce_main.c`, `pce_conversion.py`, `pce_build.py`, `systems/pc_engine.py`). Its host and build stamps and every other console's stamps do not move. A PC Engine export of an earlier version is rebuilt when it is upgraded. It has no save to lose: it starts formatted. Its quick states are refused cleanly, as after any change of the bridge. Tool, no stamp: `tools/pce_mame_compare.py` gives MAME the same formatted memory.

## Atari ST: Hatari's timer D patch on, and the native code compiled better (1.7.2)

TOS starts the MFP's timer D at a very high rate with its interrupt off, one event every couple of instructions, which is why the chains stayed short. This machine now runs Hatari's own option (`hatari_timerd`): when the code starting the timer is in the TOS's addresses, Hatari starts it far slower, and answers TOS the old value. **This changes the machine, on purpose, on the owner's decision of 9 November 2026: a game that uses this timer as TOS left it sees another rhythm, or another value in its data register.** No fidelity is claimed for it; a game that programs the timer itself is not touched; Hatari's list names Exterminator, The Seven Gates of Jambala and Super Sprint as needing the option off, and none of the ten panel games relies on it ([ATARI_ST.md](ATARI_ST.md#5-known-limits)).
The reference, the native game and its packed copy run the same machine: the frame comparison cannot see the patch, so each run's report says Hatari has it set, a conversion refuses a run without it, and the conversion report states it (`machine.timer_d`). `tools/atarist_hardware_check.py` measures it from RAM and from the ROM.
Compiled better: the test between two instructions inline in each instruction, the fault exits out of the hot path, link-time optimisation of the session and the native code with the player (not of Hatari's core); each changes no statement. The executable grows by about 12 % (Bomb Jack).
Proof: vectors, and all 45,814 forms against the table's handlers on random states, 0 differ, with LTO. The panel at the thorough level: all 40 routes equal to the fresh reference, the packed copy and the state continuation too. The three games tried with the player's TOS 1.04 too. On a Debian 13 PC with GCC and LTO, the panel at the Standard level: 20 of 20 traces byte equal to Windows.
An estimate on a loaded PC, headless, no hashing, host cycles of 3,000 frames. The option alone, off over on: on EmuTOS 1.30 to 1.70, on TOS 1.04 1.56 to 1.80, on three games. Against the export before this change, on the panel: 1.18 to 1.67. The native code over the table: 1.21 to 1.47. Not a timing.
**Hot path:** the chain's test and next are now inlined at each instruction; the rest is unchanged. **What moves:** the Atari ST's game stamp and the Hatari options of its session; no other machine. **Exports:** games from before keep their machine until they are converted again. **Quick states:** the Atari ST's key moves, as between any two Atari ST builds.

## Atari ST: a write after a seek without verify finds its sector (1.7.2)

Hatari's read commands load the track under the head; its write command did not, as an MFM write only ever ended in "record not found" before Retro-Recomp kept what a game writes. A TOS that seeks without verify, as EmuTOS does, then looked for the sector on the track last loaded:
The Lurking Horror's save answered "Failed." on EmuTOS. It now saves on EmuTOS and TOS 1.04, and restores in a new process, on Windows and a Debian 13 PC (`tools/atarist_saves_game.py`). **Exports:** a game that saved on EmuTOS keeps what it has; one
whose save failed had written nothing. **What moves:** the Hatari adaptation, so the Atari ST's game stamp; no other machine.

## Atari ST: Hatari's code specialised per opcode, and chained (1.7.2)

A native step was a call to Hatari's own handler behind a page-table look-up and a comparison of every word in memory, which made it slower than the interpreter (14 to 29 % on a loaded PC). Now a *form* is
Hatari's handler, its generated text compiled again with the opcode as a literal, on one shared copy of Hatari's bus path without its pointers, and each observed instruction (one per address
and opcode) goes straight on to the instruction it knows comes next. This is Hatari's code specialised, not a translation: same bus accesses, same cycles. A form reads its extension words on the bus, so
the guard is the opcode the CPU has latched and a word rewritten in memory needs no tracking; an instruction with the same opcode and other extension words now runs native where it was interpreted. The 68000 loop
sees what it saw: a chain stops, untouched, whenever something is due after an instruction (a clock event, an MFP update, a special flag, an interrupt level above the mask). Chains are short: the MFP's timer D, as TOS
programs it, makes an event every few instructions, about 2 instructions per entry on Bomb Jack (`chain_entries` in the report).
Vectors: every native form equals the interpreter on the vectors that have one, and with `tools/atarist_vector_selftest.py --all-forms` each of the 45,814 forms equals the table's handler on eight random states (366,512 runs, 834,101 bus accesses compared in order and clock, an interrupt line changing during the instruction, through the bank's functions and on direct RAM). The vectors found ADDX.L D6,D6 wrong with a literal opcode: the forms are compiled
with `-fwrapv`, and the same check without it finds that family. The whole panel at the thorough level: every frame of all 40 routes equal to the fresh reference, the packed copy and the state continuation too.
An estimate on a loaded PC, headless, no hashing, host cycles of 3,000 frames, table over native: Bomb Jack 1.05, Turrican II 1.09 to 1.17, Indiana Jones 0.98 to 1.00, Kick Off 2 1.04, Lethal Xcess 1.20; not a timing.
Licence: no text of `m68k_decoder.h` is in a game any more, so the notice of segagenesisrecomp leaves the exports; the decoder still runs during the conversion.
**Hot path:** the look-up and the word comparison are gone from the instructions inside a chain; two calls of one shared test per instruction instead, one count per entry. Handlers keep their pointers on the interpreted path. **What moves:** the
Atari ST's game stamp, and its host stamp through its notice (`licenses/hatari.md`); no other machine. **Quick states:** the Atari ST's key moves, as between any two Atari ST builds. The window title and the note "not fully recompiled" are unchanged.

## PC Engine / TurboGrafx-16: the play route answers the game (1.7.2)

The first panel pressed Run at fixed frames, and on 7 of 18 cards the play route then stayed on a menu, a story, a sound test or a password screen while every check passed. The conversion now tries 1, 2, 3, 4 and 6 Run presses, walks with the directions only for 900 frames (so a password screen is not typed into), keeps the variant whose walk showed the most pictures that the same frames without input never show, and presses Run twice now and then to leave stories and prompts (`pce_conversion.start_candidates`, `reach`, `choose_start`). Quick states are checked with 13 damaged states (all refused and left as they were) and a missing one (refused, creates nothing). The line printed when a game is ready says "no interpreter on the routes played" instead of "native code only", and the profile's scope note says a converted game is built for two players.

**What moves:** only the PC Engine's game stamp (`pce_conversion.py` and `systems/pc_engine.py` are inputs of it): game `750e062dca69` (it was `ebcbc2a403cd` on main); its host and build stamps and every other console's stamps do not. A PC Engine export of an earlier version is rebuilt when it is upgraded: the routes it was checked on change, the game does not. Tools only, no stamp: `tools/pce_mame_compare.py` (the delivered game against MAME 0.289, a private oracle), `tools/pce_route_captures.py` (pictures along each route) and the native vector tier widened on request (`--per-opcode 250`). Evidence: [PC_ENGINE.md](PC_ENGINE.md#the-extended-panel-9-november-2026).

## Commodore Amiga: the icon's DATA ToolType names the data folder (1.7.2)

An install whose slave leaves `ws_CurrentDir` empty and whose icon says `DATA=data` (Drakkhen, NTSC, French, German and the plain one) was read with its
data folder at the archive's top: the `Disk.N` images in `data/` were not found and the game stopped at boot with "DiskLoad failed with DOS error 205
(Disk.1)". The icon (`<slave>.info`, read the way `CUSTOM1` to `5` are) is now asked for `DATA`; when it names a folder of the archive that holds files, that is
the data folder, as WHDLoad lets it replace the slave's `ws_CurrentDir` (a ToolType in parentheses is off; a name that matches nothing leaves the earlier rule).
Run headless with the interpreted machine for 1,500 frames, the four Drakkhen installs reach the end with picture and sound (non-black frames 1,309 to
1,340 of 1,500), where the tree before stops at frame 135 (NTSC). Any other install whose icon carries a `DATA` ToolType (about 14 of the maintainer's library)
may now find its files where it did not; none of them was run again. **What moves:** the Amiga's game stamp for those installs only (the install's files
change); the code is `retrorecomp/amiga_whdload.py`. No other console.

## Commodore Amiga: a file the game saves reaches the disk whole or not at all (1.7.2)

What an install saves (`resload_SaveFile`) goes to `datas/games/amiga-<identity>/saves`. The write went through a temporary file but did not look at the
flush and the close, so a disk that took only part of the bytes could still replace a good save with a short one and tell the game it worked; the game's own view
of the file changed before the disk was asked. Now the temporary file replaces the old one only when every byte is flushed and closed, the game is told the save
failed (disk full) when anything refused, its view of the file and the file on disk stay as they were, and no temporary file stays behind. A name that would
leave the save folder (absolute, a volume or drive colon, a backslash, `.` or `..`) is refused with "write-protected" instead of being written elsewhere;
deleting follows the same rule. On 5th Gear (8 November 2026), with a folder where the file goes so that the replacing rename fails, the save was refused, the run stopped at it
with DOS error 221 as WHDLoad does for a slave that sets NoError, the folder stayed and no temporary file was left. The helper is `native/amiga_machine/amiga_savefile.h` and is checked by an authored program (`tests/test_amiga_resload.py`:
names, a first write, a replacement, a folder in the file's place, a file in the folder's place, a stale temporary). A disk that is really full cannot be made in
that test; a refused rename is. **What moves:** the Amiga's game stamp (`amiga_session.cpp`); no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: a conversion that fails with remembered data is tried again without it (1.7.2)

The library remembers, per install, the instructions earlier conversions saw (and the Kickstart addresses). A remembered file that cannot be read was ignored, but one
that is valid and too large (past the bound of an observation) stopped the conversion for good, since the file was only replaced by a conversion that finished. It
is now ignored like a damaged one, and a conversion that fails after it merged anything from that memory is tried once more without it; on success the
run's own observations replace the remembered ones. Checked on Rick Dangerous (quick level) with a valid file of 1,048,577 lines (13.6 MB): ignored, ready in 6 min 34 s, the file replaced
by the run's own 4,896 lines; the retry itself is tested with a fake conversion, not on a real failure. The report says what the memory added, what was ignored and, after a retry, why (`remembered_data`). The
Amiga does not share paths (G16 `-`). **What moves:** the converter only (`retrorecomp/amiga_conversion.py`), plus the report's wording below.

## Commodore Amiga: the report and the F2 menu say less than they did (1.7.2)

The report states what it measures: `native_coverage` names the Kickstart instructions of the player's image when the install uses one, `qualification_scope.media`
the installs that ask for a Kickstart 1.x, `machine.model` that the memory is laid out as WHDLoad lays it out, `video_model.fps_is: nominal` (the frame rate the
player paces by, not a measurement) and `native_validation.independent_cpu_oracle: false` (the native steps and the reference both run Moira). The F2 menu offers
one player's page (one joystick is wired; the mouse is port 1), no second page that led nowhere. The Options note and the Kickstart check ("recognised", since the
image is known by its size and CRC) are reworded in the eight languages. **What moves:** the Amiga's game stamp (`rrhk_amiga.inc`); no other console.

## Commodore Amiga: the keyboard's power-up handshake is over when a slave starts (1.7.2)

Twylyte and California Games stopped at boot with a guru, which 1.7.1 blamed on a 68020; that was wrong: the real WHDLoad boots them on a 68000
(a private run of Copperline). The cause: vAmiga's keyboard waits a second after a reset and then sends `$FD` and `$FE`. On a real machine that ended
long before WHDLoad started; here the slave starts a frame after the power-on, so the codes arrived about a second into the game, during the
Kickstart's boot, and reached a slave's keyboard handler that a player's key would reach much later (that handler then read a word at an odd
address, an address error on a 68000, as a real key press may also cause on such a slave; not checked). The machine now declares the handshake over
at its power-on (`Keyboard::rrHandshakeOver`, a build-time change of the MPL-2.0 file). Both installs boot with picture and sound; Time Runners 19
still stays black, for another reason not found yet. A game's run shifts by a few instructions around that second (Rick Dangerous: 24 more on each
route, the picture, sound and memory of each frame again equal to the fresh reference). **What moves:** the Amiga's game stamp; no other console.
**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the player's own record (1.7.2)

An exported Amiga game now records windows of 16 bytes at the 68000 instructions it interprets in RAM (feedback kind 22, the shared recorder, F12, written at a normal exit), and a reconversion beside that game makes them native, behind the same guard. What ran counts as `native_learned`, what a walk found after it as `native_walked`, apart from route-proved and swept code. These are private hints of that conversion: never in the library, never shared (G16 stays `-`). No shared file changes, so the 4,096-record limit holds. **What moves:** the Amiga's game stamp; no other console. **Hot path:** the instruction hook gains one test while a game runs, and each interpreted RAM instruction compares its window; a native instruction learned or walked adds one counter, as a swept one does. An export made before this records nothing until it is reconverted.

## Commodore Amiga: the keyboard reaches a game that never enables its interrupt; F1-F4 on the long route (1.7.2)

A key changing now sets `CIAICRF_SP` in CIA-A's interrupt mask, as WHDLoad's autodoc describes, unless the slave has `WHDLF_NoKbd` (`native/amiga_machine/amiga_session.cpp`). Found on Pinball Dreams, whose level 2 handler waits for a mask it never sets: no key reached it, with the native code or on the fresh vAmiga reference. The long route's menu keys gain F1 to F4. **What moves:** the Amiga's game stamp; no other console. **Hot path:** none, it runs when a key changes. An export keeps its old behaviour until it is reconverted.

## Commodore Amiga: a long route at the extended level (1.7.2)

The extended level now adds one route of 18,000 frames, seeded from the install (`computer_routes.long_events`, the same body as the Atari ST's, which a test shows; the ST keeps its own so that its stamps do not move), and the thorough level two. It is for route depth, not for native code: on Apidya and Lemmings 18,000 frames brought under 2 % more instructions. A route does not finish a game. `tools/amiga_route_captures.py` takes pictures along each route of a delivered game (`--capture-every`, headless only). **What moves:** the Amiga's game stamp; no other console. A conversion at the standard level runs the same routes as before.

## Commodore Amiga: the Blitter's copy blits, specialised routines by shape (1.7.2, recompilation stage 6)

A game's copy blits of the shapes its reference runs saw now go through a routine compiled for that shape: vAmiga's own microprogram (its accuracy level 2), whose text `amiga_vamiga.blitter_shape_header` takes at build time
with BLTCON0 and BLTCON1 without their shift fields as template parameters, so the compiler folds the channels, the direction, the fill and the minterm's 256-way switch. One step per bus slot, in the slots the reference uses,
everything else read live. Specialised routines, not a translated program. A routine checks its shape at every slot; a game that changes BLTCON during a blit goes on in vAmiga's table (`left_midway`). Line blits, shapes beyond
the 64 that move the most words, and shapes the routes never saw stay in vAmiga's microprogram. Native and interpreted counters by shape: `final_checks[].blitter`; the report's `hardware_devices` names the Blitter apart from Agnus and
the Copper, Denise and Paula, which stay emulated. The Copper is not compiled ([AMIGA.md](AMIGA.md), section 2).
Proof: `tools/amiga_blitter_selftest.py` runs 1,023 shapes (every channel set with every fill and direction, every minterm) on 8,184 random blits, a quarter with BLTCON changed on the way, through vAmiga's table and through the routine, with the same random bus from slot to slot:
the Blitter's whole snapshot and the slot's bus record after each of 970,162 slots, then Agnus, Paula and chip RAM, 0 differ; a routine that writes a wrong word is seen 16 times out of 16. Rick Dangerous, Apidya, Lemmings and Civilization: every frame equals the fresh reference on both routes,
with the same CPU counts and sound hashes as stage 4 and every copy word in a routine (shapes 1, 4, 3, 12). **What it brings:** little. On a loaded PC a slot took about 2 ns less out of 11 to 20 ns, with runs from 0.83 to 1.57 times, no timing; the Blitter is 0.1 to 3.6 % of a frame, so under 1 % of a frame at best.
**Hot path:** one pointer test per copy-blit slot, and a table lookup per blit. **Size:** 4 to 14 KiB more per compressed game on the four. **What moves:** vAmiga's adaptation and the Amiga's game stamp; no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds; a state saved during a blit goes on correctly in the table.

## Commodore Amiga: a sweep beyond the routes (1.7.2, recompilation stage 4)

What a player reaches beyond the scripted routes ran on the interpreter. The conversion now reads the memory each route's fresh reference leaves (in its private work folder, removed once read) and
goes outward from the observed code: what branches lead to, what follows them, then the rest of the 4 KiB pages where code ran, since a subroutine called through a pointer is reached by nothing
else; a Kickstart image is walked but not filled. A guess that is not code is only a routine that never runs. The swept instructions carry the same guard, the latched opcode. They count apart when
they run (`final_checks.native_swept`; `native_forms.swept_instructions` is what is known), so a report never presents swept code that did not run as proved on a route; the routes it was read from
ran the observed code, so on them the count stays at 0. Nothing swept enters the library.
Proof: Rick Dangerous, Apidya, Lemmings and Civilization as usual, equal to the reference with the same counts. And a build that learned only the main route, playing the explore route it never saw: every frame
and the resload log equal to the reference on the three games tried; 320,225 instructions swept and run with none interpreted on Rick, 1,227,349 and none on Lemmings. On Apidya it reaches 6 of 9,565: that code is no longer
in memory when the main route ends: later loads overwrite it (an image at frame 130 holds it), so it stays on the counted interpreter. Civilization has no such test: its routes run the same code.
The routes are scripts and these are about a minute of each game; this does not say what share of a whole game a sweep reaches. **Size:** 12,730 to 95,933 more instructions compiled; Rick's exe goes from 2.88 MB to 3.28 MB, Civilization's is 8.33 MB
against the first sweep. **Hot path:** one more count per swept instruction that runs. **What moves:** the Amiga's game stamp; no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: 68000 forms translated to C (1.7.2, recompilation stage 3)

The forms of 50 Moira handlers are now written out as C by a translator (`amiga_translate`): the effective address, the operation and the flags for that opcode, every register a
literal index, calling the machine's bus functions (`read`, `write`, `prefetch`, `readExt`, `sync`) in Moira's order. Extension words are still read on the bus, so the guard stays the latched
opcode. Other forms stay Moira's code specialised. Each route's report counts the two apart (`final_checks.native_translated`, `native_moira_specialised`), and `native_forms` gives the
static counts. Translated share of the instructions executed on two routes of 3,600 frames: Rick Dangerous 99.8 %, Apidya 99.9 %, Lemmings 99.9 %, Civilization 99.0 %. Translated is a statement about the 68000's code:
Agnus, Denise, Paula and the CIAs stay emulated, and this says nothing of hardware fidelity.
Proof: `tools/amiga_vector_selftest.py` now runs every one of the 40,586 translated opcodes against Moira's handler on 32 random states over a random memory, with the interrupt lines
changing at a random bus access: 1,298,752 runs, 0 differ on registers, SR, PC, queue, clock, each bus access, internal buffers, function code and flags. Deliberate errors were reported
(a flag, a clock, a moved poll of the lines, a register, the order of a long write, an address error frame); one was not (a `readBuffer` write that a later prefetch overwrites). This shows equality with Moira, not
with the hardware; the corpus of 6,762 vectors still runs through the steps, all equal. The same four games: every frame equal to the fresh reference, packed copy and state continuation too, with the same counts.
An estimate on a loaded PC, headless (hashing included), interpreted time over native time on 1,200 frames: Rick 1.00, Apidya 1.01, Lemmings 1.00, Civilization 1.00; the 68000 is a small part of a frame here, not a timing.
**Hot path:** one more count per translated instruction; the form's text differs, its bus accesses do not. **What moves:** the Amiga's game stamp; no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the instructions' lengths come from Moira, and no recompiler is needed (1.7.2)

The chain of the native code needs the length of an observed instruction and the address it names. Both came from the decoder of `m68k-recomp-core`, built during each
conversion. The length now comes from Moira's disassembler, in the table of its handlers, and the address from the handler and the instruction's words; a wrong guess could only
miss a chain, which still compares the pc at run time. An Amiga conversion no longer reads anything from segagenesisrecomp or m68k-recomp-core, so no PolyForm Noncommercial
text is involved in it, and a machine with extension words the decoder cannot read (a later Amiga) stays open. An opcode the decoder refused now runs native, Moira's code like
the rest. **Hot path:** none. **What moves:** the Amiga's game stamp; no other console.

## Commodore Amiga: Moira's code specialised per opcode, and chained (1.7.2, recompilation stage 2)

A native step was a call to Moira's own handler behind a look-up and a comparison of every word through the memory map, which made it slower than the interpreter. Now a *form*
is Moira's handler compiled for one opcode, with the opcode as a literal and Moira's code inlined, and each observed instruction (one per address and opcode) goes straight on
to the instruction it knows comes next. This is Moira's code specialised, not a translation: same bus accesses, same cycles, same code. A form reads its extension words on
the bus as the interpreter does, so it is right for its opcode at any address: the guard is now the opcode the CPU has latched, and a word rewritten in memory, by anything,
needs no tracking. An instruction with the same opcode and other extension words now runs native where it was interpreted. The run loops see what they saw: the chain stops
whenever a flag is pending for Moira or the Amiga, and returns there on anything it does not know.
Vectors: 6,762 of 6,762 equal to the interpreter on registers, SR, PC, prefetch, clock and each bus access. Rick Dangerous, Apidya, Lemmings and Civilization, two routes of
3,600 frames each: every frame equal to the fresh reference on picture, sound, RAM and registers, the packed copy and the state continuation too, with the same instruction counts.
An estimate on a loaded PC, headless (hashing included), interpreted time over native time on 1,200 frames: Rick 1.00, Apidya 1.07, Lemmings 1.00, Civilization 1.01; not a timing.
Licence: the index no longer contains `m68k_decoder.h`, so no PolyForm text enters an Amiga game, and its notice leaves the exports; the decoder still runs during the conversion.
**Hot path:** the look-up and the word comparison are gone from most instructions; one count, two flag reads and a pc and opcode comparison per instruction added. **What
moves:** the Amiga's game stamp; no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: a debugging recorder off, the resload traps without breakpoints (1.7.2, recompilation stage 1)

Two costs the machine paid for nothing a game can see. vAmiga's logic analyzer, a recorder for its debugger, is connected by default and took 12 to 14 % of a
frame's samples; it is off (`Opt::LA_CONNECT`). The resload traps were debugger breakpoints, which keep every 68000 instruction on Moira's slow path and walk a list (0.6 to
5.6 % of the samples); they are one comparison after each instruction (`rr_moira_trap`, a build-time change of Moira's MIT file). Shares of a sampling profile on a loaded PC,
not a timing. **Hot path:** one comparison per instruction added, the slow path and the breakpoint walk removed. Nothing here is recompilation: the counters do not change. **What
moves:** the Amiga's game stamp; no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the guard compares what the CPU has latched (1.7.2)

A native step was chosen by comparing the instruction's words in memory, while the CPU was about to run the opcode it had already prefetched. A word rewritten just
after its prefetch could therefore run the step of the new word with the old opcode. It never happened on a game (8 games, 16 routes, about 480 million instructions:
memory and the latched words never differed), and an authored program shows it (358 of 367 cases differ from the interpreter); the frame comparison covers the routes
only, so a player's play beyond them had no proof. The guard now compares the latched opcode and next word, and memory beyond them; on the same authored program no step
runs and nothing differs. **Hot path:** three stores per instruction, and two reads through the memory map less. **What moves:** the Amiga's game stamp; no other console.

## Commodore Amiga: Kickstart words a slave patched run native too (1.7.2)

A slave patches some of the Kickstart's instructions; a step written from the pristine image then missed its guard for ever, and those instructions, often
in loops, stayed on the interpreter. The observation of a run (`<observations>.kick`, in the conversion's private work folder, with the image itself) now
keeps the words as they stood; the steps come from those and from the image, and the library still keeps the addresses alone, no byte. Civilization: 14,988
Kickstart instructions interpreted on the main route become 19 of 4.42 million; California Games 48, Twylyte 10,638 of 49.0 million (0.022 %), on two routes of
3,600 frames, each frame equal to the fresh interpreted reference, the compressed copy too and the quick state with its sound. Native code and CPU fidelity only.
**What moves:** the Amiga's game stamp; no other console.

## Commodore Amiga: an archive with an intro or editor slave beside the game (1.7.2)

An archive with several slaves was refused. The slave named as the install's own folder is now the game, the others staying aside (`Superfrog/Superfrog.slave` beside
`SuperfrogIntro.slave`): 17 of the 25 such archives of the maintainer's library. A collection where no single slave is so named stays refused, never guessed.
**What moves:** the Amiga's game stamp; an install that was refused converts; nothing else changes.

## Exports of 1.7.0 in 1.7.1

1.7.1 is the release after 1.7.0 (published on 7 November 2026). This section is the index of its changes, one line per section below (or per machine page when a change has no
section here), with the stamps that section says move. Each section computed its stamps for its own change alone, on the tree of its branch; the totals are under the table and were
computed on `main` on 8 November 2026.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Adventure games (ScummVM): the options page, the keys and the supported status](#adventure-games-scummvm-the-options-page-the-keys-and-the-supported-status-171) | the Adventure (ScummVM) game stamp, and nothing else in that section | the Adventure (ScummVM) build stamp (`97d9ad0da628` to `fd819f80e824`) | no key moves; the saves are ScummVM's own, in `datas/` |
| [Host kit and resources: two small shared changes](#host-kit-and-resources-two-small-shared-changes-171) | **every machine's game stamp** (already moving in 1.7.1, so no conversion on top) | **every machine's host stamp** (already moving in 1.7.1); no build stamp | no key moves (the Mega Drive, Super Nintendo and CPS keys hash none of these files) |
| [Sony PlayStation opens as an experimental machine](#sony-playstation-opens-as-an-experimental-machine-171) | a new machine: the PlayStation stamps are new | its own | its key is new |
| [Atari ST opens as an experimental machine](ATARI_ST.md) (no section of this page; the facts are on the machine page) | a new machine: the Atari ST stamps are new | its own | its key is new |
| [Nintendo 64 opens as an experimental machine](NINTENDO_64.md) (no section of this page; the facts are on the machine page) | a new machine: the Nintendo 64 stamps are new | its own | its key is new |
| [Game Boy Advance: guarded native RAM code](GAME_BOY_ADVANCE.md#code-the-cartridge-does-not-hold-guarded-native-ram-code-7-november-2026) (no section of this page) | the Game Boy Advance | none stated | not stated |
| [Commodore Amiga: Examine no longer overwrites the memory behind a slave's FileInfoBlock](#commodore-amiga-examine-no-longer-overwrites-the-memory-behind-a-slaves-fileinfoblock-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |
| [Commodore Amiga: a route the game ends itself](#commodore-amiga-a-route-the-game-ends-itself-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |
| [Commodore Amiga: the icon's CUSTOM1 to 5, names with accents, a larger ExpMem and BaseMem, a registered WHDLoad](#commodore-amiga-the-icons-custom1-to-5-names-with-accents-a-larger-expmem-and-basemem-a-registered-whdload-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |
| [Commodore Amiga: the Kickstart's code runs as guarded native steps, written from the player's own image](#commodore-amiga-the-kickstarts-code-runs-as-guarded-native-steps-written-from-the-players-own-image-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |
| [Commodore Amiga: CIA-B enters the slave as the system leaves it](#commodore-amiga-cia-b-enters-the-slave-as-the-system-leaves-it-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |
| [Commodore Amiga: the chipset's collision detection is on](#commodore-amiga-the-chipsets-collision-detection-is-on-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |
| [Commodore Amiga: the window says so when the whole run is interpreted](#commodore-amiga-the-window-says-so-when-the-whole-run-is-interpreted-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |
| [Commodore Amiga: a quick state continues the sound sample for sample](#commodore-amiga-a-quick-state-continues-the-sound-sample-for-sample-171) | the Amiga only (each section says so) | none | the Amiga's key moves where the section says so (a state of an earlier Amiga build is refused cleanly) |

Taken together (`compilation_inputs.role_stamps` of the seventeen profiles, the tree of `v1.7.0` against `main`): **the game stamp and the host stamp of all fourteen earlier profiles move**
(the thirteen machines of 1.7.0 and Adventure (ScummVM)), and **no build stamp moves except the Adventure (ScummVM) one**. The Atari ST, the Nintendo 64 and the PlayStation are new, with
stamps of their own. The sections above that say "no other console's stamp moves" were computed before the three machines joined the registry and the notices; the sum is larger than
any of them.

| Machine | Game stamp (v1.7.0, now) | Host stamp (v1.7.0, now) | Build stamp |
| --- | --- | --- | --- |
| Master System | `ffb447e12968`, `63c93fcb0264` | `4c698ce40729`, `62a7e9f65d83` | `fe2d99b3cd5e` (same) |
| Game Gear | `9f3d2cd547bb`, `70eafce5937a` | `9e302b729213`, `fa5e7fa22b05` | `f5671c38cf26` (same) |
| Game Boy | `1c847126de1d`, `b218f94d2c75` | `d03f39763f54`, `2a0942586a4a` | `819a054ad881` (same) |
| NES | `88240b6d2e3b`, `af5a3a096738` | `a91c8c6c0d28`, `39c36bfa861a` | `8e0941f93b43` (same) |
| Mega Drive | `3c62c2e5c7a3`, `ed3a49ab59a8` | `b45d74b5e78f`, `8f4324fbcb85` | `9615ff2e96c8` (same) |
| Super Nintendo | `0bc2b194ed99`, `064bd8544d76` | `ebe78ef356a1`, `d35383911455` | `3f0a58ad3c7c` (same) |
| Neo Geo | `328279cbfc1c`, `b45ca489a2c9` | `098ae12034e1`, `f1fde4b7a652` | `110349f043bd` (same) |
| X68000 | `d42bb1882a76`, `107b51de2145` | `4cc410c21d5a`, `55ac9db11502` | `5903c0449429` (same) |
| CPS-1 | `b2ef983bc3fd`, `28dd85714948` | `ff2e8295501f`, `0220746ac9ad` | `2782cd370f91` (same) |
| CPS-2 | `71a11548e45d`, `cb7b5d304275` | `7f31bbdfb091`, `7889559074ad` | `81a51ad49349` (same) |
| PC Engine / TurboGrafx-16 | `78f5641c38ec`, `ebcbc2a403cd` | `bdcc346995e1`, `3da7363bd893` | `66d912662e5c` (same) |
| Game Boy Advance | `05e06c23687a`, `1658c523234f` | `f94b7ff7c92f`, `7b18d021f143` | `6b70933a9b0a` (same) |
| Amiga | `ff35e3b8af69`, `ba01a0a7e76e` | `136af9f804ed`, `b264a452712e` | `92ca8a0c142c` (same) |
| Atari ST | new, `fa09328f914f` | new, `f8a69516f53e` | new, `54b75964897d` |
| Nintendo 64 | new, `ec87144eb331` | new, `3c4f6ccca458` | new, `4f6fedf926c7` |
| Adventure (ScummVM) | `be8047b230ac`, `42dfc172e91c` | `4a96d24af08d`, `82088d749a09` | `97d9ad0da628`, `05417bbcea96` |
| Sony PlayStation | new, `920cf82497a6` | new, `5dbdb5df79ca` | new, `b6c9cf73b176` |

(First twelve hexadecimal digits of each stamp.) `LEGACY_GAME_STAMPS` stays empty. **So every export of 1.7.0, on every machine, is converted again, from its qualified paths, once, when the
player updates**, and the window offers it; it is not a quick host-only upgrade.

**Quick states.** The **Mega Drive and Super Nintendo keys move** (`native/runtime_catalog.inc` and `native/runtime_feedback.h`, which those two keys hash, changed): a quick state of 1.7.0 of
those two machines is refused cleanly (no compatibility key is carried, [GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state. The **Amiga's key moves** with its sound-carrying state (an
earlier Amiga state is refused). The keys of the NES, the Neo Geo, the CPS-1, the CPS-2, the PC Engine and the X68000 hash none of the files that changed, so their states of 1.7.0 load; the
Master System, Game Gear and Game Boy have no such key. **Cartridge saves** are kept on every machine; the game saves of Adventure (ScummVM) are ScummVM's own.

## Adventure games (ScummVM): the options page, the keys and the supported status (1.7.1)

"Adventure (ScummVM)" ([SCUMMVM.md](SCUMMVM.md)) leaves the experimental status on the owner's decision of 7 November 2026: `retrorecomp/systems/scummvm.py` says `supported`, the
interface note and the documents follow in the eight languages, and the criteria are written in [SCUMMVM.md](SCUMMVM.md#what-supported-means-here) because the qualification matrix
(gates G1 to G16, risk cases, shared paths) is made for recompiled machines; `tests/test_machine_registry.py` asks of an emulated supported category a Linux witness and that page,
instead. The same release carries the options page and the keys of the game (the ScummVM patch `0002-retrorecomp-options-page.patch`, [SCUMMVM.md](SCUMMVM.md)).

**What moves.** `compilation_inputs.role_stamps` of the fourteen machines on the tree before the status (`fa196008`) and on this one: **only the Adventure (ScummVM) game stamp**,
`4e3367b550d2` before, `0369d5533936` after (the profile is a game input of that machine only; the options-page patch was already counted in `4e3367b550d2`, which replaced the
released `be8047b230ac`). Its build stamp moves too, `97d9ad0da628` to `fd819f80e824` (`scummvm_build.py` finds `.deps` from a packaged exe); the host stamps and the build stamps of every other machine do not move, and no other game stamp moves.

**The ScummVM pack and the CMake fix** move those two stamps again, and only those: game `aa2b67d2bcd4` to `8af339f2af21` (`systems/scummvm.py`, `scummvm_export.py`), build `fd819f80e824` to `de9fefa86a8b` (`scummvm_build.py`). The button itself is interface code (`gui_options.py`, `i18n.py`), which no stamp hashes. A runtime that is already current is not rebuilt; a stale one starts from a new build folder the first time, because folders made before this version carry no record of how they were configured.

**The menu colours** (`0003-retrorecomp-theme-colours.patch`, `_pack_theme` in `scummvm_build.py`) move the same two stamps once more, and only those: game `8af339f2af21` to `42dfc172e91c`, build `de9fefa86a8b` to `05417bbcea96`. The patch digest is part of every runtime's identity, so each engine family's runtime is rebuilt by its next conversion.

**Exports.** An adventure executable of 1.7.0 is converted again when its game stamp is checked (it has the old options and no Ctrl+F1 to Ctrl+F4); no other export is. **Quick states** and **cartridge saves**:
none moves, a game's saves are ScummVM's own, in `datas/`.

## Host kit and resources: two small shared changes (1.7.1)

**What moves.** The game and host stamps of every machine, compared entry by entry before and after. They move in 1.7.1 anyway, so no export is converted again because of this alone. No build stamp moves. The quick-state keys of the Mega Drive, the Super Nintendo and the CPS boards hash none of these files.

**What changes.** Off Windows, `resources.embed_resources` no longer rewrites its three generated files with the same bytes, so a second preparation of a game relinks nothing; the Game Boy Advance's local workaround is gone. On Windows it does nothing, as before. `rrhk_action_pressed` and `rrhk_action_held` give an adapter the actions it handles itself, as the player bound them: the PlayStation's Analog button and the Nintendo 64's Stick actions use them, and neither adapter includes `hostkit_internal.h` any more. The rules are those the adapters had. `RrhkMachine.native_caption` names the window title's words while nothing is interpreted: the PlayStation, the Nintendo 64, the Atari ST and the Amiga say "Native CPU, emulated hardware", every other machine still "Native code".

**Checked.** The unit test of the embedding (on Windows, through `write_embedding`) and the kit's capabilities self-test with a virtual controller. **Not checked yet:** a game of either machine played or converted with these calls, and the embedding on Linux; both belong to the release checks.

## Sony PlayStation opens as an experimental machine (1.7.1)

The Sony PlayStation (profile `psx`, [PLAYSTATION.md](PLAYSTATION.md)) opens to players as an **experimental** machine. No export of
it exists before this release, so nothing is upgraded. It takes no path from the shared base and gives none. The machine is Beetle
PSX, pinned and fetched on the first conversion, with anchored changes listed in `psx_beetle.REPLACEMENTS`; the game executable
is GPL-2.0 as a whole. Its files are game inputs of `psx` alone: no other console's stamp moves for them.

## Commodore Amiga: Examine no longer overwrites the memory behind a slave's FileInfoBlock (1.7.1)

Installs that load their files through the slave's own operating-system emulation (the `Examine` flag: 1,180 of the 2,967
Amiga 500 installs of the maintainer's library that the profile reads, 1,040 of them with a Kickstart) stopped at boot with
"not enough memory" (AmigaDOS 103). The cause, found by tracing exec: the emulation calls `resload_Examine` with a
FileInfoBlock that has only 240 bytes before the next free chunk; the layer cleared and wrote all 260 bytes of a
FileInfoBlock, zeroing that chunk's header, so exec's fast-memory list held one chunk of size 0 and every later
allocation failed. `Examine` and `ExNext` now write only the fields they have values for (the name up to its NUL, the
sizes, the date, an empty comment) and leave the rest of the buffer alone. Another World (FR) and 4D Sports Boxing, the
two cases Arthur met, run; so do Maniac Mansion, Monkey Island 2 and Beneath a Steel Sky (the first two and the last
stopped before the change). **What moves:** the Amiga's game stamp (`native/amiga_whdload/rr_resload.c`); no other console.

## Commodore Amiga: a route the game ends itself (1.7.1)

A scripted route may make a game quit through its own menu (`resload_Abort` with `TDREASON_OK`): 4D Sports Boxing does so at
frame 1,702 of the exploration route. Such a reference run is accepted when it lasted at least 1,000 frames; every later run of
that route (native passes, the compressed copy, the quick-state continuation) must end the same way, and its trace and resload
log, the final call included, must equal the reference's. The report marks the route `ended_by_game` with the frames it ran.
Any other stop still fails the conversion. **What moves:** the Amiga's game stamp (`amiga_conversion.py`, the session and the
player); no other console.

## Commodore Amiga: the icon's CUSTOM1 to 5, names with accents, a larger ExpMem and BaseMem, a registered WHDLoad (1.7.1)

Four changes to what a slave may ask of the layer, found by running 24 installs of the library headless with the player's
Kickstart 1.3. **CUSTOM1 to CUSTOM5** are read from the install's own icon (`<slave>.info`, its ToolTypes, as WHDLoad does; a
ToolType in parentheses is off) and answered to `resload_Control`; there is no per-game setting in the window. 432 of the 2,967
installs carry one (413 CUSTOM1); Might & Magic 3 (DE) needs CUSTOM1=2 to start. **Names**: a guest name is ISO-8859-1 and the
install's file name UTF-8; they are converted both ways (23 archives have accents), so a slave finds a file it names with an
accent. **Memory**: an ExpMem that does not fit the 1.5 MiB of slow RAM (88 installs of the library did not fit) is given to a
Zorro II fast RAM board configured at `$200000` (up to 8 MiB), with the slave area staying in slow RAM; a BaseMem above 1 MiB
gets 2 MiB of chip RAM (3 installs). 72 of the 88 now fit (59 of them with Kickstart 1.x); the other 16 need a 512 KiB
Kickstart (a later step). **Registered**: 198 slaves of the library name
the undocumented `resload_Control` tag `WHDLTAG_Private3` and test its answer for non-zero (zero makes them stop with
`TDREASON_MUSTREG`, "WHDLoad must be registered", or skip patches); it is answered 1, a value of ours, not one read from
WHDLoad. Civilization, which stopped with that reason, runs. **Measure:** headless, interpreted, 1,500 frames, each with a
picture: Settlers, Conquests of the Longbow, Civilization, Ambermoon, Kings Quest 5, UFO Enemy Unknown, Zeewolf, Skidmarks,
Cyber Games (native code, CPU fidelity, hardware fidelity and gameplay are not measured by this run). **Known limit as written in
1.7.1, corrected in 1.7.2:** this note blamed a 68020 for three installs that stop at boot; the real WHDLoad boots them on a 68000 (see
the 1.7.2 entry on the keyboard's handshake).
**What moves:** the Amiga's game stamp (`amiga_session.cpp`, `rr_resload.c`, `amiga_player.c`, `amiga_conversion.py`); no other
console. **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the Kickstart's code runs as guarded native steps, written from the player's own image (1.7.1)

An install that runs with the player's Kickstart spent most of its instructions in the Kickstart (81 to 98 % in Might & Magic 3,
Civilization and Skidmarks), all on the counted interpreter. The player now observes the Kickstart's instructions by **address
only**; the conversion keeps those addresses in the private memory of that image (`converter-kickstart-addresses.txt`, numbers,
never a byte, one folder per image identity) and, when it writes the guarded steps, reads the words of each instruction from the
player's own image in memory. The steps keep the live-word guard of every step, so a Kickstart word a slave patched falls back to the
counted interpreter. The generated source and the game built from it exist only in that player's private work folder and export;
nothing derived from the image is shared, and the observation file and the library hold addresses only (**changed in 1.7.2:** the run's own
observation of the Kickstart keeps the words as they stood, a slave's patches included, in the conversion's private work folder only; the library
still keeps the addresses alone). **Measure** (Civilization,
the real converter, two routes of 3,600 frames, validated against the fresh interpreted reference, the compressed copy and the
quick state): the interpreted share fell from 97.7 % to 0.34 % (14,988 Kickstart instructions still interpreted, 4.30 million
native on the main route). This is the native-code measure only; CPU fidelity is the frame-by-frame equality with the interpreted
reference on those scripts, and hardware fidelity, gameplay and latency are not measured. **What moves:** the Amiga's game stamp
(`amiga_session.cpp`, `amiga_player.c`, `amiga_conversion.py`); no other console, and no shared 68000 file or path format is touched.
**Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: CIA-B enters the slave as the system leaves it (1.7.1)

Blood Money played noise ("a 56K modem") from the first tune on. Cause, found by comparing with the real WHDLoad (private run of Copperline):
the slave's loader wrapper adds 79 tracks to the offset of a `resload_DiskLoad` when bit 2 of CIA-B's port B (`$BFD100`, the disk side
select) reads 0, and our boot ROM left CIA-B at its reset state, every pin an input, so the bit always read 1: the music samples (track 107)
were read from track 28 instead, whose data the game played as sound (the same lengths, periods and pointers as on the real machine, other
bytes). The real machine has CIA-B DDRA `$C0` and DDRB `$FF` while a slave runs (the disk lines are outputs, so a read gives back the
latch). The boot ROM now sets CIA-B's PRA `$F8`, PRB `$FF` (no drive selected, motor off), DDRA `$C0` and DDRB `$FF`, in that order.
After the change the three sample regions of Blood Money are byte for byte those of the real machine (0 of 74,256 bytes differ) and the
sound has tonal structure instead of flat noise. 26 slaves of the maintainer's library name `$BFD100` in their own code (Blood Money,
Menace, Nebulus, North And South, Lotus, Space Ace and others), so other disk-side readers may have loaded wrong tracks too; the native
steps were never involved (the run on the interpreter plays the same noise). **What moves:** the Amiga's game stamp
(`native/amiga_machine/amiga_session.cpp`); no other console. **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the chipset's collision detection is on (1.7.1)

A real Amiga always detects collisions between sprites and between sprites and the playfields (CLXCON/CLXDAT); vAmiga ships the three
detections off for speed and the Amiga machine did not turn them on, so a game that reads CLXDAT never saw a collision. They are on now
(`native/amiga_machine/amiga_session.cpp`). Library check by counting CLXDAT reads over the standard route: Blood Money reads it (36
reads in 2,500 frames), Xenon 2, Turrican, Shadow of the Beast, R-Type, Menace, Armalyte, Battle Squadron, Rick Dangerous, Lotus 2, Speedball 2 and
Wings of Death do not (nor Apidya). **What moves:** the Amiga's game stamp; no other console. A game that reads CLXDAT may now play
differently from an earlier export of it (the detection a real Amiga performs; the match of the game's behaviour with hardware is not measured). **Quick states:** the Amiga's key moves, as between any two Amiga builds.

## Commodore Amiga: the window says so when the whole run is interpreted (1.7.1)

With `--reference-cpu` (every instruction on the interpreter) the window's title said "Native code", because no hook counts instructions in
that mode. The Amiga adapter now reports the run as interpreted, so the title reads "Interpreter fallback". Reports are unchanged (they count
through the player). **What moves:** the Amiga's host and game stamps (`amiga_player.c`, `rrhk_amiga.inc`); no other console.

## Commodore Amiga: a quick state continues the sound sample for sample (1.7.1)

vAmiga's snapshot leaves out the memory of its sound path, so the samples after a load differed from an unbroken run and the
conversion could not compare them. The adapted core (`retrorecomp/amiga_vamiga.py`, `Ports/AudioPort.h`, MPL-2.0 like the file) now
saves and restores the four samplers' pending samples, the three filters' memory, the sub-sample fraction, the master volume ramps
and the muted flag; the player appends them to its state file and clears the output stream after a load. Headless, a state
saved mid-run and resumed in a fresh process gives the same sound hash on all 200 frames compared (Apidya, Zeewolf, Cyber Games),
with the CPU registers, RAM and picture; the conversion now compares the sound after a load too. **What moves:** the Amiga's game
stamp (the adapted core, `amiga_session.cpp`, `amiga_conversion.py`); no other console. **Quick states:** the state file schema is
now `RRAMIGA-STATE-2`: states of earlier Amiga builds are refused cleanly. Hardware fidelity and physical latency are not
measured by this check.

## Exports of 1.6.9 in 1.7.0

1.7.0 is the release after 1.6.9 (published on 6 November 2026). This section is the index of its changes, one line per section below, with the stamps
that section says move. Each section computed its stamps for its own change alone; the totals are under the table. It lists what is on `main` so far.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Computers: a press of the middle button releases the mouse](#computers-a-press-of-the-middle-button-releases-the-mouse-170) | none | X68000 host (`rrhk_computer.inc`) | no key moves |
| [Game Boy Advance opens as an experimental machine](#game-boy-advance-opens-as-an-experimental-machine-170) | none (a new machine: Game Boy Advance stamps are new) | host stamp of all eleven other consoles (THIRD_PARTY_NOTICES) | none (no earlier export) |
| [Host kit: analog sticks, rumble, the 3D graphics page, larger pictures and disc change](#host-kit-analog-sticks-rumble-the-3d-graphics-page-larger-pictures-and-disc-change-170) | none | **host stamp of all eleven consoles** (the kit, `runtime_catalog.inc`) | **the Mega Drive and Super Nintendo keys move** (the catalogue); no other key |
| [Capcom CPS-2 leaves the experimental status](#capcom-cps-2-leaves-the-experimental-status-170) | CPS-1 (and CPS-1.5, the same board) and CPS-2; the other nine consoles keep theirs (`path_profiles.py` untouched) | **host stamp of every console** (`artwork.py`, box art of the CPS family) | no key moves (`native/cps1_persistence.c`, the EEPROM writer, is hashed by none) |
| [PC Engine / TurboGrafx-16: US cards, the reset-instruction tie-break, the Linux build](UPGRADES_HISTORY.md#pc-engine-an-experimental-machine-169) (the paragraph "US TurboGrafx-16 cards") | the PC Engine only (the reader, the profile and the report writer) | none | not stated |

| [The index of native steps may have its own language](#the-index-of-native-steps-may-have-its-own-language-170) | **every console** (`systems/specs.py`, an input of every game stamp), and the X68000 again (`m68k_observed.py`) | none | no key stated to move |
| [Covers: a subtitle that names the game, and extra names from a profile](#covers-a-subtitle-that-names-the-game-and-extra-names-from-a-profile-170) | none | **host stamp of every console** (`cover_titles.py`, `artwork.py`) | no key moves |
| [Commodore Amiga: an experimental machine](#commodore-amiga-an-experimental-machine-170) | a new machine: the Amiga stamps are new; its profile and converter modules are the only game inputs it adds | the notices (a vAmiga row) and the Amiga files; no build stamp | the Amiga's key is new; no other console's key moves for it |
| [The F12 recorder accepts the hints of every machine](#the-f12-recorder-accepts-the-hints-of-every-machine-170) | **the game stamp of all thirteen machines** (`runtime_feedback.c` and `.h`, `freshness.py`) | none | no key moves for it (the Mega Drive and Super Nintendo keys hash the recorder but already move) |
| [Commodore Amiga: the player's own Kickstart 1.3](#commodore-amiga-the-players-own-kickstart-13-170) | the Amiga only (`f68fb739871c` at the time of the section) | none | the Amiga's key moves (a state of an earlier Amiga build is refused cleanly); no other key |
| [Adventure games (ScummVM): a category of its own](#adventure-games-scummvm-a-category-of-its-own-170) | **the game stamp of the thirteen earlier machines** (`batch.py`, `report_schema.py`; no new conversion on top of the others); the ScummVM stamps are new | **host stamp of the thirteen earlier machines** (the notices, the licence pages); the ScummVM stamps are new | no key moves; the exports have no state of ours |

<!-- Rows of the changes merged after this index go here, in the order of their merge, with their new stamps and keys. -->

Taken together (`compilation_inputs.role_stamps` of the eleven consoles, the tree of `v1.6.9` against `main`, from the stamps each section lists): **the game stamp and the host stamp of the eleven consoles of 1.6.9 move; no build stamp moves** (the Amiga section computed it on the tree of `v1.6.9`; the game stamps move through
`systems/specs.py`, which every game stamp hashes, and the host stamps through the notices, the host kit and the box-art modules). The Game Boy Advance and the Amiga are new. So every export of 1.6.9
is converted again from its paths, once, when it is upgraded. `LEGACY_GAME_STAMPS` stays empty. The recorder change above moves the game stamp of all thirteen machines for itself, and adds no conversion on top of this total. Adventure (ScummVM) is a fourteenth profile with stamps of its own, new; it moves no stamp that was not already moving.

**Quick states.** Only **the Mega Drive and the Super Nintendo keys** move (the host kit's strings are in `native/runtime_catalog.inc`, which those two keys hash): a quick state
written by a Mega Drive or Super Nintendo export of 1.6.9 is refused cleanly (no compatibility key is carried, [GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state. The keys of the
NES, the Neo Geo, the CPS-1 and CPS-1.5, the CPS-2 and the X68000 hash none of the files that changed, so their 1.6.9 states load (the PC Engine section does not state its key); the Game Boy Advance and the Amiga have keys of their own, new; the Master System, Game Gear and Game Boy have no key.
**Cartridge saves** are kept on every console; the EEPROM of the CPS-1.5 and the CPS-2 is now written by a worker thread (a stop within about a second of the last change loses that change).

## Computers: a press of the middle button releases the mouse (1.7.0)

On the computers, a press of the middle mouse button (the wheel) now releases a captured mouse, as Ctrl+Alt+M does; the
button never reaches the game (the X68000's and the Amiga's mice had two buttons). The capture notices say so, in English
and French. What moves: the **host stamp of the X68000** (`native/hostkit/adapters/rrhk_computer.inc`, host role); no game
or build stamp, no quick-state key. An export of 1.6.9 keeps working as it is; reconverting it brings the middle-button release.

## Host kit: analog sticks, rumble, the 3D graphics page, larger pictures and disc change (1.7.0)

Five capabilities of the player shell for the PlayStation, written for every machine ([HOST_KIT.md section 2.4](HOST_KIT.md#24-sticks-the-graphics-page-larger-pictures-rumble-and-discs-170),
decision [D14](HOST_KIT.md#d14)): `rrhk_pad_axes` and a Stick dead zone row, the F3 graphics page, a picture that grows past
its opening size, `rrhk_rumble` and a shared Vibration row, a Change disc action, and up to twenty controls per machine
(`RRHK_MAX_ACTIONS` 12 to 20; an F2 page scrolls past fifteen rows; the triggers bindable as buttons with `trigger_buttons`).
Each one is a new field of the machine table (or a limit no machine of 1.6.9 reaches) that is off when an adapter leaves it
out, and **no adapter of 1.6.9 declares one**: on the eleven consoles F3, the menus, the input, the bindings and preferences
(the X68000's `player.cfg` included) and the pictures are unchanged (A/B below).

**What moves.** Computed with `compilation_inputs.role_stamps` of the eleven consoles, the tree of `main` at `27e30e0` against
this change (all five capabilities, the twenty controls and the review fixes, recomputed on the final tree): **the host stamp of all eleven consoles** (`native/hostkit/hostkit.h`, `hostkit_internal.h`, seven files of
`native/hostkit/shell/` and `native/runtime_catalog.inc` are host inputs). **No game stamp and no build stamp moves**: an export
of 1.6.9 that has nothing else to rebuild is upgraded (rebuilt from its paths, no rediscovery).

| Console | Game stamp | Host stamp (before, after) | Build stamp |
| --- | --- | --- | --- |
| Master System | `3e16a0301d90` (same) | `1b834d7b9fbc`, `5e19fd3e1507` | `fe2d99b3cd5e` (same) |
| Game Gear | `4f9d69e86e89` (same) | `c9e0e360f031`, `6a0a2110937d` | `f5671c38cf26` (same) |
| Game Boy | `ff30f88ca9f1` (same) | `772d06158394`, `c545c7240609` | `819a054ad881` (same) |
| NES | `a3537f590fcf` (same) | `21b599f4ec81`, `82968356d271` | `8e0941f93b43` (same) |
| Mega Drive | `a0de8eae71a4` (same) | `7bda64083b03`, `d6f288c77b93` | `9615ff2e96c8` (same) |
| Super Nintendo | `ae2146874e49` (same) | `2a4bc2c7b468`, `45d3816ac86c` | `3f0a58ad3c7c` (same) |
| Neo Geo | `a3733e1113ff` (same) | `1f2e8a0e2450`, `57af9580985d` | `110349f043bd` (same) |
| X68000 | `6c7509bf49d2` (same) | `47212d53043d`, `1df1d70e5a4b` (with the middle-click release above) | `5903c0449429` (same) |
| CPS-1 | `e6380523c2d1` (same) | `0f8432dcd5c5`, `33eca10a92c8` | `2782cd370f91` (same) |
| CPS-2 | `8d2c63c4b35a` (same) | `0f2bade664f6`, `453594c99c49` | `81a51ad49349` (same) |
| PC Engine | `c8545bf9018e` (same) | `6ea8ea8ac8eb`, `98e3865903b4` | `66d912662e5c` (same) |

(First twelve hexadecimal digits of each stamp.)

**Quick states.** The kit's nine new strings are in the five-language game catalogue, `native/runtime_catalog.inc`, which the
**Mega Drive and Super Nintendo** keys hash (`compilation_inputs.state_native_files`): **those two keys move**, and a quick state
written by a Mega Drive or Super Nintendo export of 1.6.9 is refused cleanly by its 1.7.0 build (no compatibility key is carried,
[GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state. The keys of the NES, the Neo Geo, the CPS-1, the CPS-2, the
PC Engine and the X68000 hash none of the changed files and do not move; the Master System, the Game Gear and the Game Boy have
no key of this kind. `native/game_options.h` and `native/retro_menu.c` are unchanged. **Cartridge saves** are kept on every console.

**Preferences.** Nothing is renamed or read differently on the eleven consoles. A machine that declares the new fields adds
`deadzone` to `[<Console>.Gamepad.PlayerN]`, its options' keys to `[<Console>.Video]`, and `rumble` to `[Manettes]`.

**A/B** (Windows, llvm-mingw, offscreen SDL, `tools/hostkit_ab.py` with its virtual clock and modelled audio device; the A side
built from `git archive 27e30e0 native tools`, the B side from this tree, both against the same kept builds):

* X68000 (`build-x68`, the kept conversion of `.build/x68`): the scripts `play` (3,280 frames), `autofire`, `keyboard`, `mouse`,
  `states` and `ui` (518 frames, 47 pictures of help, F2 and options pages in five languages) with the machine's per-frame trace
  (`--trace`): **identical**, every file (pictures, trace, audio, window log, preferences).
* CPS-1, Warriors of Fate (three players, a DIP page; `build --refresh-kit`), the standard battery of 3,968 iterations (both
  players' keys and pads, the filters and display modes, every language, every F2 page, states, preferences): **identical** (61
  files: 3,968 picture hashes, 52 captures, 2,768 audio pushes, the state file, the preferences).
* Both A/B runs were made again on the final tree (the twenty controls, the scrolling pages, `trigger_buttons` and the review fixes): identical
  again, every file.
* ROM-free: `tests/test_hostkit_capabilities.py` (the five capabilities on a fake machine of eighteen controls, its scrolling F2
  page and its triggers as L2 and R2, then the same machine with every field left out), `tests/test_hostkit_players.py`, `tests/test_hostkit.py` and the X68000 harnesses of the suite.

Not measured: a real gamepad (stick values and rumble go through SDL's virtual controller only), a real display, Linux, the other
consoles by A/B (same shell code; only the X68000 and the CPS-1 were run), and a 3D machine itself (none exists yet).

## Game Boy Advance opens as an experimental machine (1.7.0)

The Game Boy Advance (profile `gba`, [GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md)) opens to players as an **experimental** machine in 1.7.0. It is new:
no export of it exists before this release, so nothing is upgraded. It takes no path from the shared base and gives none (it is not in the base). It asks for
your own BIOS (`gba_bios.bin`, checked by its SHA-1); a converted game holds code derived from it and stays private to you. The engine is
[mstan/gbarecomp](https://github.com/mstan/gbarecomp) pinned at `c1a5fda36fb4` (PolyForm Noncommercial, with the author's permission) and its submodule
`arm-recomp-core` (MIT), fetched on the first conversion and carried with 44 anchored patches ([UPSTREAMS.md](UPSTREAMS.md)).

What the change moves, computed with `compilation_inputs.role_stamps` on `main` (27e30e03) and on the branch (game, host, build, first 12 hexadecimal digits):

| Console | Game stamp | Host stamp | Build stamp |
|---|---|---|---|
| sms | 3e16a0301d90 (same) | 1b834d7b9fbc → 033d55196e25 | same |
| gg | 4f9d69e86e89 (same) | c9e0e360f031 → 1a565bafd044 | same |
| gb | ff30f88ca9f1 (same) | 772d06158394 → 67546878fe4b | same |
| nes | a3537f590fcf (same) | 21b599f4ec81 → b49e7d1d6a9a | same |
| md | a0de8eae71a4 (same) | 7bda64083b03 → 75dc61baeb8b | same |
| snes | ae2146874e49 (same) | 2a4bc2c7b468 → ab414537de23 | same |
| ng | a3733e1113ff (same) | 1f2e8a0e2450 → a17e0dd77249 | same |
| cps1 | e6380523c2d1 (same) | 0f8432dcd5c5 → 28aaed430011 | same |
| x68 | 6c7509bf49d2 (same) | 47212d53043d → be0daff05bb1 | same |
| cps2 | 8d2c63c4b35a (same) | 0f2bade664f6 → 56a02d1ee4c6 | same |
| pce | c8545bf9018e (same) | 6ea8ea8ac8eb → 78d65184c1bf | same |
| gba (new) | a90b434c6d70 | 8eb4c3a0974e | 6b70933a9b0a |

- **No game stamp and no build stamp of another console moves.** The profile declares its own ZIP limit (`archived_rom_limits`), its own path order (11), its own
  feedback kind (21) and its own files in `stamp_inputs.py`; no shared module was edited for it besides the registry (an interface module that no stamp hashes).
- **The host stamp of the eleven other consoles moves**, because `THIRD_PARTY_NOTICES.md` (a host input) gains the row of gbarecomp and arm-recomp-core. No
  export changes behaviour: a host stamp that moved only means the licence page of the next conversion is newer.
- `.gba` is no longer a "foreign" extension: a `.gba` file is claimed by the Game Boy Advance profile (or reported as unavailable when the installation lacks its files).

## The index of native steps may have its own language (1.7.0)

The shared generator of observed 68000 code (`retrorecomp/m68k_observed.py`) wrote the index of native steps in the language of the steps. The index is
C (its page tables are array designators); the Amiga's steps are C++ (they call Moira's instruction templates), and a C++ index needed a warning switched
off. `ObservedCode.index_extension` (`retrorecomp/systems/specs.py`) names the extension of `steps/index` when it differs from the steps'; `None`, the
default, keeps the steps' extension. The Amiga sets `'.c'`: its steps are C++ functions with C linkage and its index is C. One line of `write_steps`
reads the field; no other line of the shared module changes. A contract test (`tests/test_observed_index_contract.py`) writes the index of every
machine that declares an `ObservedCode` and compiles it, warnings as errors, in the language its extension names; the former C++ index of the Amiga fails it.

**Proof that the X68000 does not change.** The native project of two games (R-Type and Lemmings, the variants of their recorded observations) was written
with the converter of `main` and with this tree: **78 files, 0 differences** (the decoder's build folder and the logs name the tree and are left out).
The generator's revision (`x68_knowledge.GENERATOR_REVISION`) stays 1, as for the move of the generator in 1.6.9, so no qualified path is lost; the
digest of `retrorecomp/m68k_observed.py` in `tests/x68_generator_pins.json` is updated.

**What moves**: `retrorecomp/systems/specs.py` is an input of the game stamp of all nine consoles, so **the game stamp of every console moves**;
`retrorecomp/m68k_observed.py` moves the game stamp of the X68000 again. No host or build stamp moves. The output of the X68000's generator is
identical, but an export upgraded across this change is converted again once, as the stamps say.

## Commodore Amiga: resload_Abort read as documented, and said in words (1.7.0)

`resload_Abort(success, primary, secondary)` takes its arguments at `(a7)`, as the autodoc's synopsis says (the documented call
jumps through `rts`, so no return address lies above them); the layer read them one slot too far, so an aborting slave
showed three meaningless numbers ("the slave ended the program (103, 53452, 16730414)"). It now reads them at `(a7)`
(skipping a return address when a slave arrived with `jsr`) and says what the slave could not do: "the install could not
read the file '4DBoxing' (not enough memory, AmigaDOS error 103; resload_Abort reason 1)". **What moves:** the Amiga's game
stamp (`native/amiga_whdload/rr_resload.c`); no other console.

## Commodore Amiga: the player's own Kickstart 1.3 (1.7.0)

An install that asks for a Kickstart 1.x (in its slave header or through `resload_LoadKick`) now converts with the player's own
image, chosen in Options > Commodore Amiga ([AMIGA.md](AMIGA.md), section 2a). The image goes only into the conversion's private
work folder and the player's own export; its code is interpreted and counted apart. Installs that need none are converted as
before. Kickstart installs were not run on Linux (the same machine path; not witnessed there).

**What moves** (`compilation_inputs.role_stamps` of `main` at 575c900a against this branch, 6 November 2026): **the game stamp of the Amiga only** (`f68fb739871c`); no other console's stamp moves, no host or build stamp moves.
**Quick states:** the Amiga's key moves (its
session sources changed): Amiga states of earlier builds are refused cleanly, as they are between any two Amiga builds.

## Covers: a subtitle that names the game, and extra names from a profile (1.7.0)

Two generic changes to the box lookup (`retrorecomp/cover_titles.py`, `retrorecomp/artwork.py`). A query without a subtitle that
equals a catalogue entry's main title no longer drops that entry for an edition word found only in its subtitle, when the
subtitle holds other words too ("Speedball 2" finds "Speedball 2 - Brutal Deluxe"; "Super Metroid - Redux", "Tetris DX" and
bracketed tags still count as editions). And a profile may offer extra names for its games' boxes (`cover_titles(path)`, an
optional capability read with `getattr`), tried only after the file's name and the title find nothing: the Amiga offers the
slave's own name, cleaned of its decorations ("Lotus 2" finds "Lotus Turbo Challenge 2").

**Proof without conversions:** the box choice was replayed for the 1,232 conversion reports of `Export` (nine machines) against
the cached catalogues, with the tree before and after: 2 choices change, both Amiga (Lotus 2 and Speedball 2, none before).

**What moves:** both modules are host inputs of every console (`HOST_MODULES`): **the host stamp of every console moves**, no
game stamp; an export of 1.6.9 is upgraded without rediscovery for that part.

## Commodore Amiga: an experimental machine (1.7.0)

The Amiga 500 opens as an experimental profile (`amiga`, [AMIGA.md](AMIGA.md)): WHDLoad installs that need no Kickstart, on the
vAmiga Core (MPL-2.0 per file) and its 68000 Moira (MIT), with our own resload layer. Each Amiga game carries its notices as
resource 203, and THIRD_PARTY_NOTICES has a vAmiga row.

**Offered to players.** The profile is no longer for developer installations only: like the Game Boy Advance and the PC
Engine, it is listed when the installation carries its converter files (`amiga.converter_available`), its options note no
longer says otherwise in the eight languages, and the credits list it as experimental. Linux is `witnessed` (one install
converted and validated on a Debian 13 PC; G13 `P`). Against the merged `main` this moves **the Amiga's game stamp only**
(its profile and converter modules); no other console's stamp moves. The check reads the Amiga's native files only: a
packaged converter keeps its Python modules inside the executable, so a check of `amiga_conversion.py` as a file had hidden
the profile from every packaged 1.7.0 build (found by the release check of the packaged executable; fixed before
publication, the Amiga's game stamp only). The same check then found the Amiga's decoder looking for the shared
generated decoder folder in the packaged converter's unpacked files instead of its working folder (`ROOT`, as the X68000
does); fixed too, the Amiga's game stamp only.

**What moves** (`compilation_inputs.role_stamps` of the tree of `main` at 27e30e03 against this branch, computed on 6 November
2026, the change of `index_extension` above included): **the game stamp and the host stamp of the eleven consoles of 1.6.9**; no
build stamp. The game stamps move through the profile modules and `systems/specs.py`, the host stamps through
THIRD_PARTY_NOTICES. The Amiga's stamps are new. **Quick states:** the Amiga's key is new. Outside the Amiga's own folders the
branch changes no native file (`git diff 27e30e03 -- native`), and the X68000's generated code is identical (section above), so
no other console's key moves and their 1.6.9 states load.

## The F12 recorder accepts the hints of every machine (1.7.0)

A game's player keeps a small set of the interpreter misses it meets (the hints for the next recompilation, written at normal shutdown, recording switched on and off by F12,
[RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md)). `native/runtime_feedback.c` refused every kind above `RR_FB_CPS1_Z80` (16), the last kind of the CPS-1, so **the interpreter misses of
the CPS-2, the PC Engine, the Game Boy Advance and the Amiga, whose kinds are 17 and above, were never recorded**: no hint of those machines could reach a feedback file. The bound is now `RR_FB_MAX_KIND` (`native/runtime_feedback.h`, 23, the largest kind a profile may declare; a larger one
is still refused as garbage), and `tests/test_system_profiles.py` fails when a profile declares a kind above it. Alongside, `retrorecomp/freshness.py` identifies a game that is a
folder (not a file) by its `item.sha256` instead of hashing it as a file, which would fail.

**What moves.** Computed with `compilation_inputs.role_stamps` of the thirteen machines on the tree of `main` before this change (`575c900a`) and on this tree (first twelve
hexadecimal digits of each stamp, 6 November 2026):

| Machine | Game stamp (before, after) | Host stamp | Build stamp |
| --- | --- | --- | --- |
| Master System | `e79637610588`, `49fe6e32e245` | `52732894c705` (same) | `fe2d99b3cd5e` (same) |
| Game Gear | `c42ec7af339f`, `8c00b18cbb84` | `12ddf0d7f71c` (same) | `f5671c38cf26` (same) |
| Game Boy | `e9fd59f69c23`, `84ee8993f728` | `cf765eccafd3` (same) | `819a054ad881` (same) |
| NES | `e1e7dbd43df6`, `70294cfa87ce` | `71877ffa5602` (same) | `8e0941f93b43` (same) |
| Mega Drive | `405fbb268e93`, `a51188bb861f` | `81f2da5cd72d` (same) | `9615ff2e96c8` (same) |
| Super Nintendo | `75e3f274ba12`, `183e40e13480` | `86e398dab378` (same) | `3f0a58ad3c7c` (same) |
| Neo Geo | `d507c3759c6a`, `dc211c9479da` | `b7fe8c803579` (same) | `110349f043bd` (same) |
| X68000 | `2f70a9be8803`, `ad8e4bc0f227` | `1ca7429d24bd` (same) | `5903c0449429` (same) |
| CPS-1 | `e14379ea4193`, `da3f9a93f08f` | `075e0ff74ad2` (same) | `2782cd370f91` (same) |
| CPS-2 | `aece1f235d63`, `d0dfdf7fcd0a` | `6d09623637fd` (same) | `81a51ad49349` (same) |
| PC Engine / TurboGrafx-16 | `dd23d12432c7`, `61785d10f6b3` | `e688aeb8d524` (same) | `66d912662e5c` (same) |
| Game Boy Advance | `25a43b11f017`, `a8f3639ad2c9` | `f91cddfbe6b9` (same) | `6b70933a9b0a` (same) |
| Amiga | `55862e6f7665`, `f6905ac1baf4` | `8e7c7e682d10` (same) | `92ca8a0c142c` (same) |

(First twelve hexadecimal digits of each stamp.) **The game stamp of all thirteen machines moves** (`native/runtime_feedback.c` and `.h` are game inputs of every machine, as is
`retrorecomp/freshness.py`); no host stamp and no build stamp moves for this change. Against the tree of `v1.6.9` the game stamps of the eleven machines of 1.6.9 had already moved
(see the index above), so this adds no conversion to a player who upgrades from 1.6.9.

**What it means for players.** A moved game stamp means that an export is not upgraded in the quick host-only way (rebuilt from its learned paths, without discovery): it is
**converted again, with its discovery routes**, from its qualified paths, once, when the player updates. Every export of 1.6.9, on every console, is in that case in 1.7.0; the cost
is the length of a conversion per game. The reason: an export made by 1.6.9 carries the recorder that drops the hints, and only a rebuilt game carries the new one; Arthur decided it
knowingly (« fix it in 1.7.0 »).

**Quick states.** No key moves for this change: the Mega Drive and Super Nintendo keys hash `runtime_feedback.c` and `.h` too, and they already move for the host kit's catalogue
(a quick state of 1.6.9 of those two machines is refused once, not twice); the other machines' keys hash none of the files changed. **Cartridge saves** are kept.

**Not measured.** The cost of the changed test in the recorder (one comparison per recorded miss) and a game of each new machine played to a normal shutdown to see its feedback file
written: the change is proved by the bound test and by the stamps, not by an A/B of a game.

## Adventure games (ScummVM): a category of its own (1.7.0)

"Adventure (ScummVM)" ([SCUMMVM.md](SCUMMVM.md), profile `scummvm`) is added as an **experimental** category of its own: a folder of an adventure game that ScummVM's
detection recognises becomes one executable holding ScummVM and the player's own game files, **emulated and 0 % native by design**. It is new: no export of it exists before 1.7.0, so
nothing is upgraded, and it takes no part in the shared base of paths or in the qualification matrix. The measures of native code and CPU fidelity do not apply to it; gameplay is
validated game by game (the owner played ten prototype executables, a play trial) and physical latency is not measured. ScummVM and Retro-Recomp's patch of it are under the GPL
(version 3 or later), kept apart from the MIT code and carried with a written offer of the source ([licenses/scummvm.md](../licenses/scummvm.md)); Windows is built and Linux is
witnessed on one small game.

**What moves.** Computed with `compilation_inputs.role_stamps` of the fourteen machines on the tree of `main` before this merge (`f03a713e`) and on this tree (first twelve
hexadecimal digits of each stamp, 6 November 2026):

| Machine | Game stamp (before, after) | Host stamp (before, after) | Build stamp |
| --- | --- | --- | --- |
| Master System | `49fe6e32e245`, `ffb447e12968` | `52732894c705`, `4c698ce40729` | same |
| Game Gear | `8c00b18cbb84`, `9f3d2cd547bb` | `12ddf0d7f71c`, `9e302b729213` | same |
| Game Boy | `84ee8993f728`, `1c847126de1d` | `cf765eccafd3`, `d03f39763f54` | same |
| NES | `70294cfa87ce`, `88240b6d2e3b` | `71877ffa5602`, `a91c8c6c0d28` | same |
| Mega Drive | `a51188bb861f`, `3c62c2e5c7a3` | `81f2da5cd72d`, `b45d74b5e78f` | same |
| Super Nintendo | `183e40e13480`, `0bc2b194ed99` | `86e398dab378`, `ebe78ef356a1` | same |
| Neo Geo | `dc211c9479da`, `328279cbfc1c` | `b7fe8c803579`, `098ae12034e1` | same |
| X68000 | `ad8e4bc0f227`, `d42bb1882a76` | `1ca7429d24bd`, `4cc410c21d5a` | same |
| CPS-1 | `da3f9a93f08f`, `2d6bdc5b1ca4` | `075e0ff74ad2`, `ff2e8295501f` | same |
| CPS-2 | `d0dfdf7fcd0a`, `b841f976989c` | `6d09623637fd`, `7f31bbdfb091` | same |
| PC Engine / TurboGrafx-16 | `61785d10f6b3`, `78f5641c38ec` | `e688aeb8d524`, `bdcc346995e1` | same |
| Game Boy Advance | `a8f3639ad2c9`, `05e06c23687a` | `f91cddfbe6b9`, `f94b7ff7c92f` | same |
| Amiga | `c7a44bc35458`, `a82d6ccb72ca` | `8e7c7e682d10`, `136af9f804ed` | same |
| Adventure (ScummVM) | new, `c7d5b2bf31be` | new, `4a96d24af08d` | new, `1b3f09984ccc` |

Five fixes made before publication move only the stamps of the machine they belong to: the Amiga's availability check (native files only, so a packaged
converter offers the profile), its decoder reading the working folder and resload_Abort said in words give the Amiga the game stamp `ff35e3b8af69`; the ScummVM patch that leaves no route to a modal window, and the folder scan that
refuses with a sentence when the build tools are missing instead of starting a build, give Adventure (ScummVM) the game stamp `be8047b230ac` and the build stamp
`97d9ad0da628` (the released tree). The CPS EEPROM writer's two flags and spin lock go through the Interlocked functions under Visual Studio
(the fallback toolchain compiles C11 atomics only with an experimental switch, so every CPS-1 and CPS-2 conversion failed
there; the portable clang and GCC keep `<stdatomic.h>` and the same code): the game stamps of the CPS-1 `b2ef983bc3fd` and the
CPS-2 `71a11548e45d`, which were moving in 1.7.0 already. On Linux a second Game Boy Advance player preparation no longer rewrites its three embedded resource files with equal bytes
(found by the Linux CI): the Game Boy Advance game stamp in the table above is the released one.

**The game stamp and the host stamp of the thirteen earlier machines move again** (`retrorecomp/batch.py` and `report_schema.py` are game inputs of every machine, and
`THIRD_PARTY_NOTICES.md` and the new licence pages are host inputs); no build stamp moves for them. This adds no conversion on top of 1.7.0: against `v1.6.9` every game stamp had already
moved (the index above). The ScummVM stamps are new.

**Quick states.** No key moves: no native file listed in a key changed, and the ScummVM exports have no F8/F9 state of ours (a game's saves are ScummVM's own, in `datas/`).
**Cartridge saves** of the other machines are kept.

**Not measured.** The speed of a ScummVM game, a Linux run of any engine family but the one witnessed, and the cost of the new test in `batch.py`.

## Capcom CPS-2 leaves the experimental status (1.7.0)

The CPS-2 (profile `cps2`, [CPS2.md](CPS2.md)) is a supported machine, the decision being the owner's ([QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)). What moves,
computed with `compilation_inputs.role_stamps` on the commit the branch was cut from (27e30e03) and on the branch `spec/cps2-exit-170` (first 12 hexadecimal digits of each stamp):

| Console | Game stamp | Host stamp | Build stamp |
|---|---|---|---|
| sms | 3e16a0301d90 → 3e16a0301d90 (same) | 1b834d7b9fbc → 013be1c42081 (moves) | same |
| gg | 4f9d69e86e89 → 4f9d69e86e89 (same) | c9e0e360f031 → 69bcb747bee3 (moves) | same |
| gb | ff30f88ca9f1 → ff30f88ca9f1 (same) | 772d06158394 → d7f2d1b91dbd (moves) | same |
| nes | a3537f590fcf → a3537f590fcf (same) | 21b599f4ec81 → 09e18a69af7c (moves) | same |
| md | a0de8eae71a4 → a0de8eae71a4 (same) | 7bda64083b03 → 774f6daae149 (moves) | same |
| snes | ae2146874e49 → ae2146874e49 (same) | 2a4bc2c7b468 → 423b38546baf (moves) | same |
| ng | a3733e1113ff → a3733e1113ff (same) | 1f2e8a0e2450 → 76460953331d (moves) | same |
| cps1 | e6380523c2d1 → aa1a80f01e09 (moves) | 0f8432dcd5c5 → a01cacaa9528 (moves) | same |
| x68 | 6c7509bf49d2 → 6c7509bf49d2 (same) | 47212d53043d → 1d8e4c116284 (moves) | same |
| cps2 | 8d2c63c4b35a → 34899059c985 (moves) | 0f2bade664f6 → 14e9a20d9fe2 (moves) | same |
| pce | c8545bf9018e → c8545bf9018e (same) | 6ea8ea8ac8eb → 9f41cb76dbf1 (moves) | same |

- **Game stamps: only the CPS-1 and the CPS-2 move**; the other nine consoles keep theirs, because `path_profiles.py` is untouched (a CPS-2 path record has an empty layout, checked by
  `cps1_knowledge.validate_record`). **Host stamps: every console moves**, through `artwork.py` (the optional `cover_titles` capability); build stamps do not move.
- **The CPS-1 and the CPS-2 find their box art.** Their profiles name the libretro-thumbnails `MAME` repository, which files its images under MAME's description
  of each set, and the platform numbers of ScreenScraper (6 and 7, read on its system pages) and TheGamesDB (23, "Arcade"). The search uses the optional profile
  capability `cover_titles(path)`: the set's catalogue title, then its parent's, tried after the file's name and the title (a clone shows its parent's box; no list
  of games). For these machines, a repository that files one box under two spellings of the same name ("Street Fighter II - ..." and "Street Fighter II_ ...") no longer
  makes the choice ambiguous when downloading. Replayed over the reports of `Export`, before and after: no choice of another machine changes. `artwork.py` is a host module
  of every console, so every host stamp moves; the game stamps move only for the CPS-1 family. Existing exports get their icon on the next conversion.
- **The EEPROM of the CPS-1.5 and the CPS-2 is saved off the frame path.** A game changes its cells one after another at start and on a coin, and each change
  wrote the file at once, with a flush to disk that can wait a long while on a busy disk (a frame log of `ssf2` showed single frames of several seconds with the disk
  busy, against 36 ms at most without the write). A worker thread now writes the last contents after the EEPROM has been stable for about a second, and play
  ending writes it at once; a stop of the program within that second loses that last change. `native/cps1_persistence.c` is a host file of the CPS-1 family.
- **The CPS-2 game stamp moves**: its report now says `completed` (not `experimental`), its board tier is `supported`, it shares its paths and its
  profile, translations and notices changed. An export of the CPS-2 of 1.6.9 is rebuilt once on its next conversion, with the same code, pictures and sound.
- **The CPS-1 family's game stamp moves** (the CPS-1 and CPS-1.5 share the board model): `native/cps1_machine.c` now includes `native/cps1_cps2_board.inc`, `cps1_knowledge`
  takes the board as a keyword, `capcom_sets` reads a ROM that FBNeo stores twice over. The final A/B comparison of `1941` and `wof` against `main`
  (`tools/ab_conversion.py`): the generated steps, the board folder and every piece of evidence (CPU, RAM, picture and sound hashes, traces, states, the compressed copy)
  are identical; the files that differ are the changed native sources and the new include, `notices.txt` and the receipt, engine and record digests of the report.
- **Hot path of the CPS-1, as in 1.6.9**: nothing new here (the guards of 1.6.9 stay: a branch per bus access, `if (tile_priority)` per tile pixel); its frame cost is
  still to be measured with the comparison of frame costs of the release, on a quiet PC.
- **The CPS-2 shares its paths** like the CPS-1: its record is tied to its own engine identity (`cps2-m68k` and `cps2-z80` digests), points into the decrypted program, and
  holds no key and no ROM byte. None of the sets observes a path, so nothing is qualified.

## Exports of 1.6.7 in 1.6.8

1.6.8 is the release after 1.6.7 (published on 3 November 2026). This section is the index of its changes, one line per section
below, with the stamps that section says move. Each section computed its stamps for its own change alone; the totals are under the table.

| Change | Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- | --- |
| [Lead: the engine sources and SDL follow their pins in an older library](#lead-the-engine-sources-and-sdl-follow-their-pins-in-an-older-library-168) (with the review retouches at its end) | all nine consoles (`core.py`, `delivery_evidence.py`) | none | no key moves |
| [Game Boy: the state after the boot ROM, the serial clock phase and the sound unit](#game-boy-the-state-after-the-boot-rom-the-serial-clock-phase-and-the-sound-unit-168-gates-g10-and-g11) | Game Boy | none | no key (the Game Boy has none) |
| [Sharp X68000: the picture is converted only when the host reads it](#sharp-x68000-the-picture-is-converted-only-when-the-host-reads-it-168-frame-cost) | Sharp X68000 | none | **`RR_X68K_STATE_ABI` moves**: states of 1.6.7 refused |
| [Super Nintendo: the ROM address without a division, the 65816 stack pages, the SPC700 EI and DI, the evidence](#super-nintendo-the-rom-address-without-a-division-the-65816-stack-pages-the-spc700-ei-and-di-the-evidence-168) | Super Nintendo, Mega Drive, Neo Geo, CPS-1 (`console16.py`) | none | **the Super Nintendo and Mega Drive keys move** (the snesrecomp pin): states of 1.6.7 refused |
| [Mega Drive: the bus layout of the 68000 follows the independent vectors, and the Z80 hash of the report is portable](#mega-drive-the-bus-layout-of-the-68000-follows-the-independent-vectors-and-the-z80-hash-of-the-report-is-portable-168) | Mega Drive (and the X68000 and CPS-1, with no change of behaviour for them) | none | **the Mega Drive key moves**: states of 1.6.7 refused |
| Notices: the SameBoy palette tables of the Game Boy runtime, and the machines no longer called experimental in the notices | none | **host stamp of every console** (`THIRD_PARTY_NOTICES.md` and the licence pages are host inputs) | none |

Taken together (`compilation_inputs.role_stamps` of the nine consoles, the tree of `v1.6.7` against the tree of this release, computed on
4 November 2026): **the game stamp and the host stamp of every console move; no build stamp moves.** `LEGACY_GAME_STAMPS` stays empty, as in
every release since 1.6.4: the pins section changes `core.py`, which every game stamp hashes, and proving that a console's games come out
the same from it would take a real receipt per console. So every export of 1.6.7 is converted again from its paths when it is upgraded.

**Quick states.** The keys move for **the Mega Drive, the Super Nintendo and the X68000**: a quick state written by a 1.6.7 export is refused
cleanly there (no compatibility key is carried, [GAME_STATES.md](GAME_STATES.md)); nothing is lost but that state. The keys of the Neo Geo, the
CPS-1 and the NES do not move (the files they hash did not change), so their 1.6.7 quick states load. The Master System, the Game Gear and the
Game Boy have no key of this kind. **Cartridge saves** are kept on every console.

## Lead: the engine sources and SDL follow their pins in an older library (1.6.8)

Every conversion of every console first prepares the shared pieces in `.deps` (`core.dependencies()`): the Master System and
Game Gear engine sources (`.deps/smsggrecomp`, `core.ENGINE_REV`) and the SDL2 sources (`.deps/SDL`, `core.SDL_REV`). Up to
1.6.7, a checkout of another revision than the pin was refused ("Version inattendue de SDL"), and nothing converted. SDL moved
in 1.6.4 (2.32.8 to 2.32.10), so a library whose `.deps` a release up to 1.6.3 had made refused every conversion from 1.6.4 on
(found on 3 November 2026 by the CPS-1 release check, which reused an old workspace). Deleting `.deps/SDL` was the workaround.

From 1.6.8, `core.follow_pin` brings both checkouts to their pins through the shared `conversion_common.pinned_checkout`:

- a clean checkout of another revision fetches the pinned revision (no fetch when the checkout already has it), checks it out
  detached and updates its submodules; the window and the log say "Updating SDL to the pinned revision…". The SDL install is
  keyed by its revision (`platforms.sdl_install_key`) and the Z80 → C translator by its patched sources, so both rebuild by
  themselves, once;
- untracked files (the SDL build and install folders live inside `.deps/SDL`) are not edits;
- the conversion still stops, and the folder is left as it is, when tracked files carry edits (now also at the pinned
  revision, as the other consoles' engines already did), when the folder is not a git checkout, or when the revision cannot be
  fetched (offline). Each case has its own message in the log, in French and English; the window's steps are in the eight
  interface languages. A missing or empty folder is cloned, as before.

| Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- |
| all nine consoles (`retrorecomp.core` is a game input of every console; read with `compilation_inputs.role_stamps` before and after) | none (`i18n`, `gui_updates` and the locales are interface files) | no key moves (no native file changes) |

What a game does is unchanged: the pins themselves do not move, and a library already at the pins runs the same commands as
before plus the edit check. `tests/test_dependency_pins.py` covers each case with local repositories (no network).

*Review retouches (1.6.8, structure only).* The hash of a silent sound frame is now read in one place: `delivery_evidence.silent_hash`
(per number of samples, the Neo Geo and the CPS-1) and `silent_hashes` (every even count, the Super Nintendo), instead of three
readings of the same multiplies; the sets are the same as before (checked value for value). The DSP-1 and CX4 adaptations of the
Super Nintendo find their pinned text through `snes_chips.anchor`, so a moved text refuses the conversion with its message instead
of a Python error. Game stamps that move: every console (`delivery_evidence`), already moving with the pins above; what a game
does is unchanged.

*Linux keeps NRV packing (measured, 1.6.8).* The start-up cost of UPX `--lzma` on Linux was measured on 4 November 2026 with
`tools/startup_cost.py` (pack `--determinism`, then start `--runs 9`, one pinned core) on a Debian 13 PC (Intel Core i7-6600U, 2015),
four games converted unpacked from the 1.6.8 tree. LZMA makes the files 25 to 50 % smaller (Secret of Mana 6.8 MB against 13.7 MB) but
adds 100 to 150 ms to the start of the small games and **451 ms** to the largest (Kirby's Adventure and Secret of Mana: 0.62 to 0.67 s
against 0.16 to 0.21 s), beyond the margin of about 0.3 s that decided Windows in 1.6.7. So `packing.LINUX_METHOD` stays `'nrv'`; a faster
machine would likely show less, which is not measured. Both methods passed `upx -t` and packed to the same bytes twice. The tool now
copies with `shutil.copy`, which keeps the executable bit that UPX needs on Linux (it copied with `copyfile`). No stamp moves.

## Game Boy: the state after the boot ROM, the serial clock phase and the sound unit (1.6.8, gates G10 and G11)

The public test ROMs ([GAME_BOY.md](GAME_BOY.md#the-public-test-roms-of-blargg-and-mooneye-167-gates-g10-and-g11)) showed where the runtime differs from the console right after the boot ROM and in the sound unit.
Four corrections, all `replace_once` patches of the private generated project (a moved upstream marker refuses the conversion; `tests/test_gameboy_boot_apu.py`):

- **The sound unit starts where the boot ROM leaves it** (`gameboy_hardware.adapt_post_boot_apu`): channel 1 is on at volume 0 with the 64 of the length counter the boot ROM's note wrote, so `$FF26` reads
  `$F1` (it read `$F0`). The mix is unchanged: the channel is silent.
- **The LCD starts where the common console leaves it** (`gameboy_runtime.adapt_boot_ppu_phase`): the pinned reset has the LCD where the first revision of the console leaves it, at line 145; the common revision
  (DMG ABC) leaves it in vertical blank with LY already reading 0 (STAT `$85`), late in line 153. Mooneye's `boot_hwio` accepts a window of phases (it passes at the steps tried from 3,950 to 4,108 dots after the reset and fails
  at 3,900 and below and at 4,150 and above); the PPU is stepped by 4,096 dots after its reset in a DMG without boot ROM (line 153, dot 452, mode 1, LY reading 0; no vertical-blank edge is crossed). The exact dot within
  the window is not measured. Only the PPU is stepped, the divider keeps its value: the phase between DIV and the PPU is not tested.
- **A serial transfer with the internal clock ends on the phase of the divider** (`gameboy_runtime.adapt_serial_phase`): the first bit comes at the next falling edge of bit 8 of the divider, not 4,096 dots after the start.
- **Rules of the sound unit** (`gameboy_hardware.adapt_power_off`, `adapt_length_clock`, `adapt_sweep_calculation`): the power switch of `$FF26` keeps the wave RAM and the length counters, and the length part of
  NR11, NR21, NR31 and NR41 is writable while the unit is off; enabling a length in the first half of a length period clocks it once and a trigger of an empty counter loads one less; a sweep with a shift of 0 still
  calculates at every sweep clock (nothing is written back, an overflow turns the channel off); leaving negate mode after a calculation made in it turns channel 1 off. The negate flag lives in the unused `freq` field of
  channel 1, so the saved sound state keeps its size.

*Proof.* On the 152 test ROMs of blargg and Mooneye, 128 passed on the 1.6.7 tree and 144 pass now: `boot_hwio-dmgABCmgb` and `boot_sclk_align-dmgABCmgb` pass, and `dmg_sound` goes from 4 to 18 of 24
(both versions of each test). Native code and interpreter stay equal step by step on every test but `oam_bug` `7-timing_effect` (see [KNOWN_FAILURES.md](KNOWN_FAILURES.md)). Six `dmg_sound` tests (the wave
channel read, trigger and write while it plays) still fail.

*Hot path: not touched.* The generated code and the per-sample mix are unchanged. The serial rule runs when a transfer starts, the PPU rule once at reset, the sound rules on writes to the
power switch, NR10, NRx1 and NRx4 and on the 128 Hz sweep clock. Channel 1 is enabled from the reset, so its timer and its 64 Hz envelope step from frame 0 (a contribution of 0 at volume 0). No timing was taken.

| Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- |
| Game Boy only (`retrorecomp.gameboy_runtime` and `retrorecomp.gameboy_hardware` are inputs of its `game` stamp; read with `compilation_inputs.role_stamps` against the base of the branch: the other eight consoles do not move) | none | no key moves (the saved sound state keeps its size) |

*What it changes in practice, measured on twelve games.* The twelve games of the 1.6.7 campaign were converted on the 1.6.8 tree and replayed with the three runtimes (1.6.7, the new sound unit alone, everything) on
their four routes (boot, two play runs and the pseudo-random route of 18,000 frames), comparing the picture, sound, work RAM and program counter of every frame (`tools/gameboy_cross_os.py`):

- **The sound rules alone change no picture, no work RAM and no program counter on any frame of the 48 routes**; the sound hash of the frame differs on ten of the twelve games (not on Contra or Pokémon Yellow),
  probably from the phase of channel 1, which now runs from the boot ROM on, and where a length edge case occurs. This was not heard against a console.
- **A behaviour change, decided on 4 November 2026: the LCD starts where the common console leaves it (the DMG ABC, LY reading 0 in vertical blank, confirmed by `boot_hwio`).** The game starts 4,096 dots (nine lines) later in the frame. A game of 1.6.7 that is converted
  again **no longer replays frame for frame what it did**: the program counter and the work RAM at the end of a frame differ from the first frames on most games (table below), and what depends on the timing follows
  (Tetris deals other pieces on its long route; animations and random numbers elsewhere). All twelve stay alive: the number of different pictures per route stays within a few percent except Metroid II's boot route and
  the long routes of Final Fantasy Legend II, Pokémon Red and Tetris, which show more because the game reaches other screens. Same policy as the corrections found by the independent vectors.
- One figure to read with care: the count of frames with a non-zero sample falls on some games (Metroid II 17,645 to 14,304 frames of 18,000). It counts a constant offset of the output filter left at silence
  (142 on each side of 32,768 on Metroid II in 1.6.7), which the new start does not keep; the mixed channels are silent in both.

| Game | Routes (of 4) with the sound hash of 1.6.7, sound rules alone | Routes (of 4) equal to 1.6.7 in picture / sound / work RAM / program counter, everything | Frames with another picture (of 21,600) |
|---|---|---|---|
| Contra: The Alien Wars | 4 | 0 / 0 / 0 / 0 | 768 |
| Exodus | 3 | 4 / 0 / 0 / 0 | 0 |
| Final Fantasy Legend II | 0 | 0 / 0 / 0 / 0 | 20,448 |
| Link's Awakening | 0 | 0 / 0 / 0 / 0 | 2,373 |
| Mega Man V | 3 | 4 / 0 / 4 / 0 | 0 |
| Metroid II | 0 | 3 / 0 / 2 / 0 | 166 |
| Pokémon Red | 0 | 0 / 0 / 0 / 0 | 4,334 |
| Pokémon Yellow | 4 | 0 / 0 / 0 / 0 | 1,257 |
| Super Mario Land | 1 | 0 / 0 / 0 / 0 | 453 |
| Tetris | 0 | 3 / 0 / 3 / 0 | 17,021 |
| The Ren & Stimpy Show: Veediots! | 2 | 4 / 0 / 4 / 4 | 0 |
| Wario Land II | 0 | 4 / 0 / 4 / 4 | 0 |

The routes are the boot, the two play runs and the pseudo-random route of 18,000 frames of each conversion (quick level, an empty library); with the sound rules alone the picture, the work RAM and the program counter are equal to 1.6.7 on every route of every game. Final Fantasy Legend II shows another picture on nearly every frame (its title and menus animate on the timing); this was not looked at screen by screen.

## Sharp X68000: the picture is converted only when the host reads it (1.6.8, frame cost)

*Frame cost (1.6.8 item).* R-Type measured 1.05 against 1.6.6 on 3 November 2026 (+0.028 ms a frame, 0.591 to 0.619, quiet PC, start-up taken out
of both). Found by reading and counting, nothing timed. R-Type draws 256 x 256 pixels a frame (read from the report of a headless run: 65,536 pixels).
**The cause is the colour correction of 1.6.7** ([the intensity bit](UPGRADES_HISTORY.md#sharp-x68000-the-intensity-bit-of-the-palette-lifts-red-green-and-blue-167)),
in this way: until 1.6.6 the core handed its RGB565 buffer to the host as it was, and the conversion to the window's pixels lived in the window kit
(`player_picture`, only reached when a window is open). 1.6.7 moved the work into the core: every frame, `convert_frame` reads the machine's 16-bit
colour word of each pixel, looks it up in a 65,536-entry table and writes a 32-bit pixel, whatever the host does with the picture. A headless run
(the benchmark, a user's `--headless`) reads nothing, so it paid 65,536 lookups, loads and stores a frame
for no one: about one cycle a pixel is 22 microseconds on a 3 GHz core, which is the size of the +28 microseconds measured, the rest being the 256 KB
table and the 256 KB of 32-bit pixels competing for the cache with the emulation. The other candidates were read and eliminated by count: the
Musashi corrections touch only the overflow path of `DIVU` and `DIVS`, `CHK`, `LINK A7` and the opcodes `F620`-`F627`; the shared state rules touch
`LINK`, `UNLK` and `NEGX`, a local variable and one test that fold at compile time; the libretro comparison base leaves the build files without a
change of compile flag (`-O2`, no profile-guided build for this machine, so no profile to go stale); the host kit changed only in the Super Nintendo adapter.

**The fix.** The core asks libretro's "video enabled" bit (`RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE`) at each frame and converts only when it is set.
The reference host, which is also the host of a window, answers from what it does with the picture: a trace or a report hashes it, a capture or a window
keeps it; a headless run with none of these does not read it, and the core hands it the last converted picture again. The machine, its state,
its sound and every hash are untouched. A host that does not answer is treated as wanting the picture. A saved state redraws through the full
conversion whatever the answer (`rr_x68k_framebuffer`). In a window nothing changes for the player: the conversion still runs each frame, and it is
expected not to be more expensive than in 1.6.6 (a table lookup in the core and a plain copy in the kit, against three multiplications and divisions per pixel in
the kit), not timed. In a window in fast forward the core converts every frame while the kit reads one in eight: that is outside the measured path, left as it is.

**Proof.** (1) Counted, not timed: a build of this tree with a counter in `present_frame` (not kept) ran R-Type for 900 frames. Headless with no report,
as the benchmark runs it: 0 frames converted, 899 skipped. Headless with `--report`: 899 frames converted (138,870,784 pixels, the start-up pictures
being larger than the 256 x 256 of the game), 0 skipped. (2) The machine is untouched: both runs saved a state at frame 800 (`--state-slot`, `--state-save-at`)
and the two files are the same, 19,410,352 bytes, same SHA-256. (3) The fingerprints are the same: the conversion hashes the picture of every route, so its runs convert every
frame: a conversion of R-Type on this tree has the CPU, RAM, picture and sound hashes of the same conversion before the change, on the three routes
(R-Type and Bubble Bobble, 253 values of the checks compared, 0 differ in hashes, counters and interpreted opcodes; the one difference is the report field `packed.method`, added to main after the baseline was converted). (4) `tests/test_x68000_colour.py` fixes the contract in the sources.
The speed itself is not timed here: the measurement on a quiet PC is the lead's.

**What moves.** The Sharp X68000 game stamp (`libretro_api.c` and `reference_host.c` are game inputs): an export of 1.6.7 stays as it is, and a 1.6.8 export is
a full reconversion. **The state compatibility key `RR_X68K_STATE_ABI` moves too** (it hashes `reference_host.c`): a quick state written by a 1.6.7 export is
refused cleanly by a 1.6.8 game (no compatibility key, no crash, no overwrite); the layout of the state is the same. Host and build stamps and the other
consoles do not move.

## Super Nintendo: the ROM address without a division, the 65816 stack pages, the SPC700 EI and DI, the evidence (1.6.8)

*Frame cost (1.6.8 item 1).* Secret of Mana measured 1.04 against 1.6.6 on 3 November 2026 (+0.23 ms a frame, quiet PC, start-up taken
out). Found by reading and counting, nothing timed: the training run of the conversion (1,800 frames, `hardware-profile.profdata`)
counts, per frame, 97,126 calls of `cart_getRomPtr`, 52,020 of `cpu_read8` and 41,870 evaluations of `rr_snes_cart_ram_offset`. The
pinned `cart_getRomPtr` ended every ROM byte read (the CPU, the instruction fetch, a DMA) in `off % cart->romSize`, a 32-bit division,
inlined in `cpu_read8`, `bridge_bus_read`, `rr_snes_cpu_read_begin` and the interpreter's step. What 1.6.7 added on that path is small by the
same count: the image-size comparison of the ExHiROM board in the HiROM read (two instructions), the S-DD1 board test in
`rr_snes_cart_ram_offset`, the emulation-flag tests of the branches and of the indexed direct-page addressing; the hot functions grew by
13 to 38 instructions (`interp816_runOpcode` 439 to 477, `cpu_read8` 373 to 406, `cart_getRomPtr` 186 to 201) and the step's frame by 16 bytes. That is
about half a million instructions a frame at most, under 1 %: it does not explain 4 % alone, and a code layout that moved is a reasonable
remainder. The change: the remainder is the mask when the size is a power of two (every image the loader pads), and is the division for any other
size, so the address is the same in every case (`snes_cart.adapt_cart`, `native/snes_cart_checks.c` compares the pointers of 7 sizes, 2 of them not
powers of two, over every bank); the Super FX board's code lookup, which had its own remainder, divides by the constant length that
`rr_snes_native_bind` has already checked. *Hot path: touched, expected faster, not timed* (the lead asks Arthur for the quiet-PC slot).
Proof: A/B of the 1.6.7 tree and this one, from an empty library, Secret of Mana: the 19 hash fields of each of the six probe files
(native, packed copy, reference; demo and play) are equal; what differs is `cart.c`, the compiler's profile data and the analysis file.

*Stack pages of the 65816 in emulation mode (gate G10).* `PEA`, `PEI`, `PER`, `PHD`, `PLD`, `JSL`, `RTL` and `JSR (a,x)` step the 16-bit
stack pointer without wrapping and set its high byte back to 1 only at the end; the 6502 instructions keep wrapping after every byte
(`snes_codegen.correct_stack_pages`, fail-closed on the pinned text; native mode is the same text as before, and `JSL` is cheaper: no flag test
after each byte). The vectors: 0 semantic differences in the 130,448 cases of the larger run (it was 11) and in the 32,768 of the usual one.
A game that stays in emulation mode and keeps its stack at the edge of page 1 is the only one concerned.
`PEA` also loses a hack of the pinned engine, which zeroed Y when the operand was `$C2AE` (no counterpart on the chip; Super Metroid holds 38 sites of those
bytes and is the likely target). Six cartridges that hold the bytes convert with identical hashes before and after on the standard routes (Super Metroid, Axelay,
Breath of Fire, Terranigma, Samurai Shodown, Battle Clash); a game whose later routes run that exact `PEA` could still move, and would then be showing what the chip does.

*SPC700 `EI` and `DI`* take 3 cycles (the pinned table said 2; the chip's timing and the vectors agree, `snes_spc.interrupt_flag_cycles`).
This one changes what a game does where its sound driver runs these instructions: **Chrono Trigger's driver does** (the observed
positions hold four of them), and its conversion, A/B against the tree before, keeps the same pictures in the demo but a different count of APU
cycles (+11), a different sound hash and a main CPU that is 390 cycles shorter over the 24,000 frames; the other games of the panel that do not
use them are identical. It is its own commit (`878ec77`): it can be left out of a release that wants every hash identical.

*Audible frames.* A frame is audible when its sound hash is not the hash of silence for its number of samples (`snes_evidence.silent_blocks`,
the method of the Neo Geo and the CPS-1; the host does not change). Every final check now carries `liveness.audible_frames` and
`last_audible_frame` instead of `None` (gate G8).

*Report.* `qualification_scope.universal_zero_fallback_claim: false` and `native_validation.independent_cpu_oracle: false` (the conversion's
reference is the engine's own interpreter), read back by the common `honesty` block (gate G15).

*Engine pin* (`snesrecomp` from `a00df26` to `fb8cf15`, the reasons and the four reworked adapters in [UPSTREAMS.md](UPSTREAMS.md#super-nintendo-the-pin-of-168)).
What a game does is unchanged on the panel: the tree of this release at the old pin and at the new one give the same 21 hash fields (picture, sequence,
CPU, RAM, video, colour and sprite memory, sound RAM, PCM, program counter, cycles, device state) in each of the six probe files (native, compressed copy,
reference; demo and play) on eight games, one per board: Secret of Mana (HiROM), Super Mario World (LoROM), Lock On (DSP-1 on HiROM), Street Fighter Alpha 2
(S-DD1), Star Fox (Super FX), Mega Man X3 (CX4), Kirby Super Star (SA-1) and Dragon Quest III (ExHiROM). The twelve games of the panel convert at the new
pin with the native run equal to the reference, the compressed copy equal to it, and 0 interpreted opcodes of the 65816 and of the SPC700. The Linux build (GCC)
of the new engine builds and runs; its per-frame traces equal the Windows ones on four games and twelve routes (Secret of Mana, Super Mario World, Star Fox and
Kirby Super Star: the attract and play routes of 3,600 frames and one pseudo-random route of 18,000 frames of each, `tools/snes_cross_os.py`). Two adaptations are
beyond the anchors: the engine counts the native-mode `BRK` cycle itself (our correction of 1.6.3 is retired, the adapter requires the engine's line), and
its UTF-8 manifest resource is left out of the Windows link (the game carries the converter's manifest; two do not link). Not enabled: what the range offers
behind a build selection (fused ROM reads, fused DSP mixing, APU spans, HD Mode 7).

*Stamps* (`compilation_inputs.role_stamps`, the tree of 1.6.7 against this one):

| Game stamps that move | Host and build stamps | Quick states |
| --- | --- | --- |
| the Super Nintendo, the Mega Drive, the Neo Geo and the CPS-1 (`console16.py` is a game input of the four: it holds the pin and the report block); the other five do not (the game stamps of all nine already move with the pins of the lead's section above) | none | the Super Nintendo's `RR16_STATE_ABI` moves (it hashes the pinned revisions and the fingerprints of the `snes_*` modules); so does the Mega Drive's, because `console16_state.write_config` hashes the whole `revisions` dictionary, which holds the snesrecomp pin (moot for the release, which moves it anyway): a quick state of 1.6.7 is refused cleanly; a battery save is not concerned |

*Tools that change no export.* `tools/snes_cross_os.py` (the per-frame witness between two systems, gate G13), `tools/snes_route_captures.py`
(the last picture of each route, gate G9), `tools/snes_game_saves_check.py` (the battery save of a delivered game across three processes,
gate G7). `tools/snes_cpu_vector_selftest.py` takes the larger sample with `--samples 256`.

## Mega Drive: the bus layout of the 68000 follows the independent vectors, and the Z80 hash of the report is portable (1.6.8)

The 452 vectors of `tests/fixtures/m68k-groups` that still differed from the Mega Drive after 1.6.7 (the total of clocks was right, the
layout of the bus transactions was not, [CPU_68000.md](CPU_68000.md#what-the-groups-fixture-found-since-166)) are corrected: **2,873 of 2,895
vectors now agree on every check, on the native steps and on the reference path; the 22 left are `ABCD`, `SBCD` and `NBCD` on operands that
are not decimal digits, which the manual leaves undefined.** The causes, by instruction:

| Cause | Vectors | Where it is corrected |
|---|---|---|
| a long read-modify-write to memory (`ADD`, `SUB`, `AND`, `OR`, `EOR`, `NEG`, `NEGX`, `NOT`, `CLR`) writes its low word first | 111 | `retrorecomp/megadrive_bus_rules.py` (the executor's `mem_write`) |
| `ADDX.L`, `SUBX.L` on two predecrement operands: each long is read from its low word; the result is written low word, next prefetch, high word | 13 | the same module (`mem_write_split`) and `rr_md_prefetch_hold`/`release` in `native/md_prefetch.inc` |
| the two internal clocks of the predecrement forms of `ABCD`, `SBCD`, `ADDX`, `SUBX` come before the first read | 98 (the 13 above included) | `native/md_prefetch.inc` (live preparation) and `megadrive_codegen.prefetch_plan` (static plan) |
| a byte or word immediate (or a bit number) with a memory destination: the internal clocks come after the word that follows the immediate | 17 | the same two places, plan flag `RR_PF_IDLE_AFTER_FIRST` |
| `ANDI`, `ORI`, `EORI`, `MOVE` to the condition code register read the second word of the queue again after 8 (4 for `MOVE`) internal clocks, then prefetch as usual | 147 | `rr_pf_finish` |
| `LINK` and `MOVEP` fetch their last word after their writes, not before | 79 | `RR_PF_BEFORE_WRITE` is off for them, in the live preparation and in the plan |

**Not proved:** the long immediate forms with a memory destination that needs an address calculation (`ADDI.L`, `SUBI.L`, `ANDI.L`, `ORI.L`, `EORI.L` and `CMPI.B`, `.W`, `.L` on `-(An)` or `(d8,An,Xn)`) have no vector in the
fixture; their layout stays the pinned model's. The corrections change where the transactions of an instruction fall, not the total of its
clocks, so a frame-timed effect can still shift by the clocks between two accesses (VDP, Z80 and I/O ports see the order and the instant of
each access).

**Z80 hash of the report.** `z80_cpu_hash` (the Mega Drive's report and trace field) hashed the bytes of the Z80 structure: that structure holds a
`unsigned long` (32 bits on Windows, 64 on Linux), bit fields and padding, so the same Z80 gave a different value on the two systems. It is now
taken field by field (`z80_state_hash`, `native/md_backend.c`: registers, flags, interrupt state and the low 32 bits of the cycle count). What reads
it: `retrorecomp/console16.py` (`MD_AUDIO_FIELDS`: copied into each route's `final_checks` row and compared between the native run and the
reference run of the same conversion) and `tools/state_checks.py` (`GUEST_FIELDS`: compared between a run and the run resumed from a quick state).
Both compare two values taken by the same executable, so they are unaffected; no golden, no shared path and no knowledge record holds it. **A report of
1.6.7 and a report of 1.6.8 are no longer comparable on this one field (on Windows too: the value of the same state is different), and the
tool that compares reports across systems (`tools/megadrive_cross_os.py`) must be given two reports of 1.6.8 or later.** Elsewhere: the Neo Geo and
the CPS-1 do not use this structure for their hash (`rr_ng_z80_state_hash` and `cps1_cpu_hash` read registers one at a time; the CPS-1 writes
its Z80 field by field in its states); the engine's machine snapshot, which the Mega Drive quick states use, still writes the Z80 structure as it is,
and is not changed (a state is not claimed portable between systems; changing its layout would need a compat key).

**What moves.** The Mega Drive game stamp (the generated steps and the runtime change). `native/md_prefetch.inc` and `megadrive_codegen.py` are
inputs of the X68000 stamp (`native/md_prefetch.inc`) and of the X68000 and CPS-1 stamps (`megadrive_codegen.py`, `shares:megadrive_codegen`): their
**game stamps move too, with no change of behaviour**: they take only the arithmetic part of `md_prefetch.inc` and apply none of the Mega Drive's rules; the replays of the vectors give the same figures as before (X68000: 2,873 native and
2,889 Musashi of 2,895 on `m68k-groups`, 2,171 of 2,171 on `md-prefetch`; CPS-1: the same, 864 of 864 on `md-exceptions`, 834 of 834 on
`m68k-shifts`). The Neo Geo stamp **does not move**: the new rules are in a module of their own, `megadrive_bus_rules.py`, because
`megadrive_rules.py` is an input of the Neo Geo stamp (it reads the state rules) and is left as it was. Host and build stamps of every console:
unchanged (checked on the stamp baseline, `tools/std_baseline.py`, before and after). **The quick-state key of the Mega Drive moves**: `RR16_STATE_ABI` hashes the native files the console owns
(`console16_state.write_config` through `compilation_inputs.state_native_files`), and `md_backend.c`, `md_prefetch.inc`, `md_native_steps.h` and
`md_prefetch.h` changed (digest `366b24f1…` on `main`, `5bf4260b…` here). The Mega Drive quick states written by a 1.6.7 game are therefore
**refused cleanly by a 1.6.8 game** (the N-1 rule of this page: no compat key, no crash, no overwrite); cartridge saves are not affected. The state
layout itself is not touched. The keys of the Neo Geo, the CPS-1 and the Super Nintendo do not move (same digests; the X68000 does not read that
digest). **CPS-1 path identities:** `retrorecomp/cps1_knowledge.py` lists `native/md_prefetch.inc` in its `NATIVE_INPUTS`, so the identities of the
`cps1-m68k` and `cps1-z80` paths move with this change; the behaviour is unchanged (the CPS-1 and the Neo Geo cut only the multiply and divide part
out of that file, which this change does not touch), and whether to raise `GENERATOR_REVISION` is the CPS-1 specialist's call. New files and their roles: `retrorecomp/megadrive_bus_rules.py` (game, owner Mega Drive), the new tools
`tools/megadrive_mame_compare.py` and `tools/megadrive_cross_os.py` (no stamp), all in `PUBLIC_FILES`.

**Cost.** On the hot path of the translated steps, small and **not measured**: the long read-modify-write sets and clears one flag around its write
and takes one branch in `mem_write`; the preparation of an instruction tests one more plan flag; the end of every instruction with a pending
prefetch switches on four mnemonics (`rr_pf_refetch_idle`). The lead measures the cost per frame at the release, on a quiet PC.

**Checked.**

- *Vectors:* `megadrive_groups_selftest` 2,873 of 2,895 (the 22 listed, same on both paths); `megadrive_prefetch_selftest` 2,171 of 2,171 (with the 82
  authored cases), on `m68k-shifts` 834 of 834; `megadrive_prefetch_plan_selftest` (live preparation against static plan) passed;
  `megadrive_exception_selftest` 864 of 864; `megadrive_cycles_selftest`, `megadrive_native_selftest`, `megadrive_timing_selftest` passed.
- *Campaign of 11 games* (the 1.6.7 list, `batch --system md`, one conversion at a time, quick check from the base), compared with the 1.6.7 tree:
  all `supported`; the hashes of the last frame, of the sequence of frames and of the CPU/prefetch state are **identical on 21 of 22 routes**.
  The exception is the play route of Shinobi III (PAL): the two runs equal each other up to frame 1,096, then at the end of frame 1,097 the 68000 of the new
  tree stands five instructions further (PC `$1924` against `$1912`, Z flag different), the picture hash of that frame is still equal, and the sound and
  the later pictures differ. Both addresses are in the same straight-line routine of the ROM (it reads script bytes with `(A5)+` and writes the fields of
  an object), so neither run is polling anything there. The cause was traced with every 68000 bus access and every instruction retirement of frame 1,097
  logged on both trees (kept builds with a log added in their private copy of the glue, rebuilt and run with `--frames 1200 --play`; nothing of it is in the
  repository): (1) the 68000 and the Z80 meet at the scheduler's rendezvous, a budget of a few clocks set by the Z80's timeline; the old tree yields at the
  access to `$14D4` at clock 92 and the Z80's last instruction overshoots by 5 clocks, the new tree yields elsewhere (clocks 88, 115, 123, 127), because the
  corrected layout moved the 68000's accesses by a few clocks, so the same instructions fall on the other side of a rendezvous; (2) from the fifth
  instruction of the frame the two timelines differ by 5 to 13 clocks (the new tree earlier by 13 at `$0520`); (3) the vertical-blank interrupt, asserted at the
  same absolute clock, is accepted at the next instruction boundary: the old tree takes it after the instruction at `$0520` (vector read of `$78` at clock
  109,578), the new tree runs the loop `$0512`-`$0522` once more and takes it 5 clocks later, so the frame ends five instructions apart. It is the
  arbitration approximation between the two processors that already made BUSACK dating a limit (the rendezvous is not the hardware's cycle-exact bus
  sharing), not a poll of the VDP, the horizontal-vertical counter or the Z80 bus request. The interpreted counts of this campaign are **not**
  comparable with 1.6.7's: the 1.6.8 tree started with an empty private library, so the quick check had no learned variants of RAM code (OutRun
  171,603 and 126,569 interpreted instructions, Contra play 52,785, Sonic 2's Z80 8,604 and 8,346, Sonic 3 two); OutRun converted again with a
  standard scan and no shared base reaches 0 interpreted in its second pass (2.9 and 3.0 million in the first), as any discovery does.
- *Cross-OS witness (gate G13)*, three games (Sonic The Hedgehog 2, NBA Jam - Tournament Edition, Streets of Rage 2, all USA) converted with the
  same tree on Windows and on a Debian 13 PC, standard scan, no shared base, empty library: the demo and play routes of 3,600 frames of each, **6 of 6
  routes identical** on every field of `final_checks` (picture, frame sequence, CPU/prefetch, VDP, RAM, Z80, YM, counters of native and interpreted
  68000 and Z80 instructions, bus and Z80 timing misses). A first round showed `z80_cpu_hash` different on all six: the cause above. Not covered: the
  other cartridges of the panel, long and authored routes, interactive play on Linux.
- *MAME 0.289, pictures (gate G11):* see [QUALIFICATION.md](QUALIFICATION.md#mega-drive-evidence-behind-its-column-4-november-2026).

## Host or game: the classification

Every input that shapes an export is fingerprinted (`retrorecomp/compilation_inputs.py`).
`role()` splits them in two. **Host** inputs are the interactive player
shell. They are never used by the headless runs that discover and validate a
game's code; those go through each console's entry (launcher, main, runner),
which is game-side. **Everything not listed as host is game-side**, so a new
or unclassified file triggers a full conversion until it is classified.

The same categories apply to every machine:

| Category | Host inputs |
| --- | --- |
| Shared menu core (identical everywhere) | `retro_menu.c/.h`, `game_options.h`, `autofire.h`, `retro_keyboard.h` |
| On-screen text and fonts | `runtime_catalog.inc`, `runtime_i18n.h`, `font6x10.h`, `font10x20.h` |
| Presentation | `scale2x.h`, `scanlines.h`, `scanline_sdl.h`, `xbr_filter.h`, `xbr_sdl.h`, `display_settings.h`, `icon.c/.h` |
| Sound output after the emulated mixer | `audio_filter.h`, `audio_cushion.h`, `audio_output.inc`, `hostkit/shell/rrhk_ring.c`, `md_audio_loop.inc`, `md_audio_resample.inc`, `megadrive_audio.py` |
| Artwork, metadata, publishing | `artwork.py`, `cover_*.py`, `metadata.py`, `languages.py`, `publishing.py`, `windows.py`, `notices.py`, the `licenses/*.md` a machine's profile declares, application icons |
| Checks of the above | `game_options_checks.c`, `language_checks.c`, `xbr_checks.c`, `display_settings_checks.c`, `icon_checks.c`, `audio_checks.c`, `nes_audio_checks.c` |

Each machine family has one shell for its window, menus and input:

| Machine | Shell (host) | Entry used by discovery and validation (game) |
| --- | --- | --- |
| Master System, Game Gear | the host kit, staged beside the common runtime: the shell and `hostkit/adapters/rrhk_sms.c` (with `audio_output.inc`) | `launcher.c` and the Z80 runtime |
| Game Boy | the host kit, staged in the project's runtime: the shell, `hostkit/adapters/rrhk_gb.inc` (included by the patched `platform_sdl.cpp`) and `gameboy_host.py` | `game_main.c`, `gameboy_runtime.py` |
| Mega Drive, SNES, Neo Geo, CPS-1, NES | the host kit: `native/hostkit/shell/rrhk_*.c` (shared) and `native/hostkit/adapters/rrhk_<machine>.c`, copied by `hostkit.py` | `console16_main.c`, `neogeo_main.c`, `cps1_main.c`, machine adapters; for the NES, the runner adapted by `nes_runtime.py` |
| Sharp X68000 | the host kit, compiled from the tree: the shell and `hostkit/adapters/rrhk_x68k.inc`, included by the frontend | `x68000_reference/reference_host.c` (frame loop, reports, states, disks) and the SDK |
| MSX and MSX2 (experimental) | the host kit, compiled from the tree: the shell and `hostkit/adapters/rrhk_msx.inc`, included by the player (`native/msx_machine/msx_player.c`) | `native/msx_machine/msx_native_main.c` (frame loop, reports) and `msx_reference_main.c` (the reference interpreter's host) |

Files that are used both by the shell and by headless checks stay game-side:
`platform_io.c/.h` (quick-state files), `embedded_resources.h`, the
machine adapters `cps1_host.c` and `neogeo_host.c` (input and state
mapping), and every CPU, video, sound-chip, timing, learning and validation
file. Since 1.2.8 the Game Boy shell patches live in `gameboy_host.py`,
separate from the runtime patches in `gameboy_runtime.py`; the guest-side
JOYP refresh hook moved from `gameboy_timing.py` to
`gameboy_runtime.adapt_input_refresh_hook`. The generated Game Boy project is
byte-identical before and after that split. (Since 1.6.3 `gameboy_timing.py` is gone: the Game Boy shell is the host kit and its
adapter.)

The modules that read the paths (`knowledge.py`, `path_profiles.py`, `feedback.py`,
`neogeo_knowledge.py`, `snes_knowledge.py`) are game-side, `knowledge.py`,
`path_profiles.py` and `feedback.py` for every console: they decide which code a
game starts from. Since 1.6.0 `knowledge.py` delegates to `path_profiles.py`, so
that module is in every console's game stamp (it was an interface module while
only the exchange and the shared base used it). The modules that only share
discoveries (`knowledge_exchange.py`, `knowledge_build.py`, `online.py`) stay
interface modules. Neo Geo receipts of releases before 1.6.0 hashed the whole Neo Geo bank in their knowledge part; 1.6.0 hashes the
game's own record, which is one more reason none of them is listed.
A Neo Geo receipt is written with the game's key as the conversion found it. The paths' own stamp (`knowledge_stamp`) hashes the game's
record, not the bank: see [the paths and the stamps](COMPILATION_LIBRARY.md#stage-b3-the-conversions-follow-the-module-27-october-2026).

## Reproducible stamps

A stamp hashes a list, never what is on disk (docs/STANDARDS.md rule 5). The
list is `INPUTS` in `retrorecomp/stamp_inputs.py`: every converter module and
every file that can enter a stamp, grouped by the consoles that own it, plus
`NOT_INPUTS` for the tracked files that are deliberately out (interface
pictures, locales, credits, the knowledge snapshot, the UPX tools). A file on
disk that is not listed changes no stamp; a listed file that is missing is an
error; `tests/test_stamp_inputs.py` fails when a tracked file is neither
listed nor declared out, or when a listed file is not bundled in the
executable. Text is hashed with CRLF turned into LF (and `.gitattributes`
pins LF for these types), so a Windows working tree, an archive of a tag and
Linux give the same stamps; the two catalogues that are checksummed byte for
byte are hashed as they are. The save-state key of the Mega Drive and Super
Nintendo and the Master System / Game Gear compiler signature read the same
list (the native files their console owns), not the folder.

`compilation_inputs.py` (the algorithm) and `stamp_inputs.py` (the data) are
interface modules: no stamp hashes them, so registering an interface module,
adding a file to one console's list or editing `LEGACY_GAME_STAMPS` moves no
game stamp. A change of the algorithm itself bumps `STAMP_LABEL`, which a test
pins on a synthetic input.

## Adding or changing a file

- Every new file under `native/`, `assets/`, `profiles/` or `licenses/`, and
  every new converter module, is added to `INPUTS` with its owners (or to
  `NOT_INPUTS` / `INTERFACE_MODULES` when no game depends on it). The
  completeness test names what is missing. Its role (host, build or game) comes
  from the tables below. A licence page a game embeds is not listed there: the machine's profile declares it
  (`notice_files`) and that makes it a host input of that machine only.
- A new menu, text, filter or shell file: add it to `HOST_NATIVE` or
  `HOST_MODULES`, and to the tables above, only if no headless discovery or
  validation run uses it.
- A Python patch module must not mix shell and machine patches; split it as
  `gameboy_host.py` / `gameboy_runtime.py` do.
- `tests/test_compilation_inputs.py` checks the classification of every
  machine's shell and entry.
