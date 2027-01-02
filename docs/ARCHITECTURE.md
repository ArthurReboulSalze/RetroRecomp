# Architecture

A [video of under three minutes](https://retro-recomp.com/#video-architecture) on the website shows how RetroRecomp is built and how it works
([other languages](SCREENSHOTS.md#videos)).

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Offline conversion

The Python converter identifies the ROM, loads verified compilation facts,
prepares local adaptations of pinned dependencies and emits C. CMake/MSVC
builds a game with ROM data, CPU code, hardware runtime and SDL2 host.
No JIT compiler is added to the resulting game.

The Neo Geo and the arcade boards share the corrected 68000 generator helpers
and stack/exception helpers of the Mega Drive, behind explicit board interfaces ([CPU_68000.md](CPU_68000.md#used-by)).

The converter combines its local observations with the compressed, ROM-free
snapshot embedded in `Retro-Recomp.exe`. Records are bound to the machine,
exact ROM SHA256, byte size and engine revision. Numeric hints and ROM offsets
do not bypass validation or live-memory guards. See the
[compilation library](COMPILATION_LIBRARY.md) for its schema and refresh workflow.

`retrorecomp/systems` registers a machine profile before a ROM reaches the batch
compiler. The Master System profile owns `.sms` identification, its PAL/NTSC
default, output category and backend adapter. New machine modules must supply
their own parser, runtime and timing vocabulary. A video mode belongs to its
machine profile, never to a global PAL/NTSC switch. See
[machine profiles](SYSTEM_PROFILES.md).

Game Gear shares the Sega Z80 toolchain with its own VDP/control profile.
Original Game Boy uses a separate pinned SM83 recompiler and runtime; its
converter-only ROM entry traces live under a `gb` library namespace. Its
fallback report has instruction/cycle counts but no comparable cycle
percentage, and its CPU differential check does not validate the PPU/APU.
`gameboy_coverage.py` adds short ROM branch candidates to the compiler's
heuristic scan. Every normal-length pass probes boot and three scripted input paths; observed
ROM entries are deduplicated and merged across passes and conversions.
Static hints and observed entries remain distinct in the conversion report.
The mandatory reference CPU comparison covers up to 30 boot frames;
deep validation, enabled by default, adds up to 240 frames for each of the three
input paths. These slower
instruction-by-instruction checks are independent of native discovery and
the coverage probes, which run in both modes. Reports identify the
validation mode, checked scenarios and elapsed time for each conversion stage.

Nintendo NES uses a pinned 6502 cycle recompiler and a separate NTSC/PAL hardware
runtime. Its converter first compiles discovered ROM instruction starts, then
probes boot and two scripted inputs. Interpreter ROM misses are retained under
`library/nes/<ROM SHA256>/<engine revision>` for the next pass or regeneration.
The final short internal differential compares frame hashes of native execution
with the same runtime's interpreter. The report keeps exact remaining fallback
cycles; this is distinct from independent hardware fidelity and gameplay.
The source ROM, license notices and Windows icon are embedded as resources in
the game executable, while the engine checkout remains untouched. Battery
saves are written only after NVRAM changes.

Generated games share the RetroRecomp SDL menu canvas in `native/retro_menu.c`:
the 256 × 192 layout, pixel font and blue/fuchsia frame are independent of the
console CPU backend. The adapters of the host kit (`native/hostkit/adapters/rrhk_sms.c`
for the Master System and Game Gear, `rrhk_nes.c`, `rrhk_x68k.inc`, `rrhk_gb.inc` for the Game Boy, and the 16-bit ones) supply their
own actions and labels to that canvas: since 1.6.3 every machine's player shell is the kit's. Game Boy builds copy the kit and its
adapter into each generated project's private runtime, where the patched `platform_sdl.cpp` includes the adapter; the pinned upstream checkout is
untouched. Future compiler adapters can reuse the canvas rather than exposing
an imported runtime's settings panel.

The default banked backend translates supported instruction starts across
physical ROM banks. Guest PC and mapper state select the appropriate native
body, reducing dependence on discovering every indirect destination. The
classic function backend remains available as the « Functions (smsggrecomp, mstan) » core (or `--backend functions`), see « Selectable cores ».

## Variants: one file, several games

A file the player gives is one game, with one identity: the SHA-256 the
machine's reader gives it (`read_rom(path).sha256`). A few files hold several
games: an Amiga WHDLoad archive with two installs (« Bloodwych &amp; Extended
Levels », one slave each). The batch turns such a file into one item per game
through an optional profile hook; machines without it are untouched.

- **The hook.** `variants(path)` on the `SystemProfile` returns the games of
  the file as `(key, title)` pairs, in a stable order. Absent, or fewer than two
  pairs, means one game: the file is read as before. The batch never names a
  machine (`batch.source_variants`).
- **What a variant is.** One game the file holds, named by its `key`: a string
  the machine chooses that stays the same for the same bytes (the Amiga uses the
  slave's member name in the archive). Whether a file holds several games
  depends on its bytes only, never on its name. `read_rom(path, variant=key)` reads that
  game; `read_rom(path)` of a file of several games is refused with its reason
  (an `UnsupportedConsoleError` carrying `refusal`, shown in the row).
- **Its identity.** The SHA-256 of the text `<file SHA-256>:<key>`, computed by
  the machine and returned as the read game's `sha256`. A file of one game keeps
  the file's own SHA-256, exactly as before. The identity is what every record
  keys on: `BatchItem.sha256`, the report's `rom.sha256`, the export's marker,
  the library folder, the shared paths and the lobby's dump. The report also
  records `rom.variant` (the key) and `rom.archive_sha256` (the file's own).
  The box follows the game too: the Amiga gives its box search a stand-in
  named after the game, and a card's search uses the game's title. One thing
  follows the file on purpose: the files the install saves (the Amiga keeps
  them under the archive's SHA-256, shared by its games as the slaves of one
  WHDLoad folder share them; « Delete game » takes them with the last game).
- **Recognised once.** `identify_all` recognises the file once and asks for its
  games only when the machine's reader refused it as several; no machine reads
  a file more often than before the hook.
- **Its title.** The game's own name as the machine reads it (the Amiga: the
  slave's `ws_name`), made distinct within the file when two are alike; brackets
  are kept, since they may be all that sets two games apart. The window's
  readable-title lookup (`game_titles.readable_title`) leaves a variant its
  name: it reads the whole file and would give all its games one name.
- **The way back.** A file becomes rows through `batch.identify_all` (window,
  command line). Everything that starts from a report or a recipe finds its game
  with `identify(path, system, identity=…)`, which picks the variant whose
  identity equals the one recorded: the collection's reconversion and upgrade,
  the recipe mode (making, checking and running a recipe), the ROM lookup
  (`RomSources.identities` accepts the file for each of its games). The window
  keys a queued row by its file and its variant (recovery, reload, removal). A file none of whose games has that identity is refused,
  never another game. A queue saved before the `variant` field existed is
  restored with it empty.

A variant is one game read out of one source file. It is not an edition (two
dumps of one title, labelled « version A / B » by `batch._variant_titles`), nor
a bundle (several finished exports packed into one executable afterwards).

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Runtime and fallback

The runtime maintains guest CPU state, bus, VDP, PSG, input ports, timing and
interrupts. Native execution uses those interfaces. Unknown instructions or
RAM variants can use the corrected reference interpreter. Fallback cycles,
in-memory dispatch observations and the window title make that use visible. Fullscreen
does not overlay interpreter diagnostics on gameplay.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Machines that run on an emulator core

Most machines are recompiled: the converter translates the game's own code into C, and the game is that C plus a hardware runtime. Some work differently: the
**Sony PlayStation**, the **Nintendo 64**, the **Atari ST**, the **Commodore 64**, the **Commodore Amiga**, the **Amiga 1200**, the **Amiga CD32** and the **Commodore CDTV** (the adventure games of ScummVM and the LCD handhelds are emulated outright, with no native code at all). The game
executable holds a **complete emulator core**, with its machine, its chips and their timing: Beetle PSX; Mupen64Plus-Next with ParaLLEl-RSP and ParaLLEl-RDP; Hatari; VirtualC64; vAmiga with the
Moira 68000. A new Amiga 500 or Amiga 1200 game gets RR-Chips instead of vAmiga, our own chips with that same Moira ([AMIGA.md](AMIGA.md#a-second-core-rr-chips)). The converter watches the game run on the core's interpreter and keeps the main CPU's instructions it saw executing. Each straight run of them becomes a "native" step or
block: a piece of C in which every instruction is **the core's own handler** for that instruction (called directly, or on the PlayStation its body expanded in place), with the opcode fixed (decoded once, at conversion time), behind a guard.
The step runs only when the live words are the words it was made for; for any other code, and for code never seen, the core's interpreter runs and is counted.
The Commodore 64 is a little apart: its 6510, and its disk drive's processor, run on generated code for each instruction, chosen by the opcode read
([COMMODORE_64.md](COMMODORE_64.md)); its chips are VirtualC64's.

This is **not a standalone translation of the game**. Everything that is not the main CPU stays the core's own code: on the PlayStation the GTE, the GPU, the SPU and the CD-ROM
controller; on the Nintendo 64 the RSP, whose microcode ParaLLEl-RSP recompiles at run time, and the RDP, which runs on the graphics card through Vulkan; on the Atari ST and the Amiga
the video, sound, disk and custom chips of Hatari, and of RR-Chips or vAmiga.

**How to read the native share of these machines.** It measures how much of the main CPU's code avoids the core's interpreter. It cannot be compared with the native share of a
machine whose game code is translated (the same percentage means something else there), and it says nothing about hardware fidelity, which is the core's and is not measured here. The
five measures stay separate: native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency.

## Selectable cores

A machine may declare several **cores** (engines) in `retrorecomp/machine_cores.py`, an interface module no stamp hashes: the
first is its primary core, the others are being developed beside it, and the player leaves the choice on « Automatic » or names one per machine on its Options page
(« Core », shown once two are offered; a developer-only core only where its files are), or one for a single game (« Reconvert with… » in Compiled Games). The primary core is the whole machine
for the stamps, the request and the simulation identity, exactly as before the machine declared cores; every other core is a
stamp unit `machine/<core>` (`stamp_units.units`) with its own files, request, knowledge part, report field (`core`) and
identity, so work on a new core never moves the games of the working one, and two players on two cores never share a room.
A core that is not the primary sends no shared path, and reads them only if it says so (`Core.imported`). A game never made is converted with the machine's default core when the
player chose none: the primary, or the one that says so (the Amigas' RR-Chips); a game already made keeps its own. The playbook is [NEW_MACHINE.md](NEW_MACHINE.md#adding-a-core).
The Master System and the Game Gear are the first machines with two cores (1.15.2): « RR-Banked », the primary, and « Functions
(smsggrecomp, mstan) », experimental, the reference engine,
two modes of one build (the pinned generator with our banked emitter appended), each naming the `backend` value it runs with
(`Core.backend`); a request that chooses no core takes the one of its `backend` setting, so `--backend` and the former
« extended » switch keep their meaning. Each core keeps its learned paths in its own library folder. The other machines' converters take
`backend` too but run one engine: they have no core declared.

## Report schema 2

Before schema 2, seven converters wrote `conversion-report.json` in seven shapes: Master System
and Game Gear, Game Boy, NES, Mega Drive and Super Nintendo, Neo Geo, CPS-1 and
X68000. They counted the interpreter in cycles (Master System, Game Gear, Game
Boy, NES) or in opcodes, under several key names. The one-line fallback
summary used to be computed twice, in `batch.py` and in the window.
`retrorecomp/report_schema.py` defines schema 2, the one builder the writers go
through and the one reader of every shape. It is an interface module: no stamp
hashes it, because the report does not change what a game is or does.

- **Shape.** One section per CPU (`main`, `sub`, `sub2`, `sub3`, `audio`) and per cartridge device, with
  interpreted counts per scenario in one unit, instructions. A processor a board runs in an emulator on purpose (the System 32's V25, a
  microcontroller of Sega's boards) is a device of kind `emulated_processor`, outside the native share. A writer that only
  counted cycles keeps them beside the counts under `cycles`, and the
  instruction count stays `None`. Counters of different CPUs or devices are
  never added together.
- **Five measures.** `validation` holds native code, CPU fidelity, hardware
  fidelity, gameplay and latency as five separate objects, each with a `claim`
  that is never stronger than the flag the writer stored. Scan level, routes,
  states, saves, the packed-executable check and the honesty flags have their
  own sections.
- **Writing (dual-write, one version).** Every writer, those seven and all the machines since, ends with
  `write_report(path, report)`. It keeps every key the writer always wrote, with
  the same value, and adds `schema` (first), `read_from` and the sections above
  to the same document, derived from those keys by the code that reads an old
  report. It fills `created_utc` and `target` when the writer had none (Game Boy
  had no time; five writers had no target), and replaces the file atomically.
  `batch.py` adds its fields after the conversion (ROM hash, executable,
  packing, upgrade, shared paths, receipt) and writes again through
  `with_schema_v2`, which derives the sections anew, so they carry what was
  added. Every report has `scan_level` at the top (before 1.6.0 the Mega Drive, Super Nintendo
  and NES kept it under `advanced_scan` only, which is no longer read for the collection or the upgrade record). Keys the old shapes share with
  schema 2 are never written as null (`upgrade`, `export_receipt`, `target`,
  `created_utc`: old readers take a null for a value), and `knowledge`, which
  Neo Geo already used, holds that writer's keys and the schema-2 keys
  together. A later version drops the old keys.
- **Reading.** `read_report(data_or_path)` turns any existing shape, or a
  schema-2 document, into the schema-2 keys without guessing: a field a shape
  does not carry is `None`, never zero. A shape or schema number it does not
  know raises `ReportShapeError`. `fallback_summary(report)` returns the
  fallback figures of the batch result and the window; both read them from here.
  Their `lenient=True` reads a report as the callers always did, whatever the
  file holds beyond a `final_checks` list (an export of an older release, a
  report written by hand). `compiled_games.report_level` also reads
  `scan.level`; `freshness`, `knowledge_build`, `library` and the website read
  the old keys, which are still there.
- **Where the time goes (`timings`, 1.6.2).** The report carries one optional
  object, `timings`: `{phase: seconds, ..., "total": seconds}`, wall clock at
  0.1 s, written by `batch.py` (every write of the report refreshes it, so the
  last one holds the whole game). Schema 2 keeps its number: the key is optional
  on disk, a report from before it, or an object that is not a set of figures,
  reads `None`, and nothing else reads it. `retrorecomp/timings.py` is the one
  recorder (an interface module, no stamp hashes it): `batch._convert_one` starts
  it, each converter marks its steps with `timings.phase(name)` and its learning
  loop with `begin_pass` / `end_passes`, and without a recorder every call does
  nothing. Phases are disjoint (a phase opened inside another takes its time
  from it); what is in none of them is `other`, so the phases add up to `total`
  within 0.1 s each. The batch log ends each game with one line,
  `times: code generation 2.0 s, compile 40.0 s, ..., total 96.8 s`.

  | Phase | What it holds |
  |---|---|
  | `code_generation` | the translators and the analysis that write the game's C (Mega Drive and Super Nintendo: also the preparation of the build project) |
  | `compile` | CMake configure and build together; the host and runtime files and the generated code are one target, so they are not told apart |
  | `profile_training` | the short native run that guides the compiler (Mega Drive, Super Nintendo, NES) |
  | `native_runs` | the generated executable on the tested routes (also the strict-mode runs) |
  | `reference_runs` | the same routes on the reference interpreter, and the comparison; Neo Geo: the reference observation inside `compile_native`, with the writing of the native project files and the hints; Game Boy: the instruction-by-instruction comparison |
  | `reference_and_native_runs` | CPS-1, first pass only: the two kinds share one pool and are not told apart |
  | `packed_replays`, `state_checks`, `save_checks` | the compressed executable against the reference (Neo Geo, CPS-1); F8/F9 in fresh processes (Neo Geo, CPS-1, X68000); ordinary saves (Neo Geo) |
  | `packing` | UPX, wherever it runs (`packing.compact_executable`) |
  | `publication` | placing the executable, without its packing |
  | `discovery` | the learning passes after the first, whole; `0.0` when the game was built in one pass (what a quick check does); absent for Neo Geo, which has no passes |
  | `failed_quick_attempt` | a quick check that did not pass, before the full conversion |
  | `other`, `total` | the rest (ROM, artwork, hashing, report); the whole game, from the start of its conversion to the last report written |

  Master System, Game Gear, Game Boy, NES and the Mega Drive / Super Nintendo
  keep no F8/F9 check in their conversion, so they have no `state_checks`. A figure
  is one run on one machine, not a property of the game; the converters' own
  `conversion_phases_seconds` and `stage_seconds` keep their meaning beside it.
- **Two readings changed on purpose.** The summary's `main_interpreted_opcodes`
  carries the instruction count of the main CPU when the writer measured one
  (Game Boy: 900 where it read 0; the window still shows Game Boy in cycles),
  and a count the writer does not carry still reads 0. The X68000 report writes
  `reference_vdp_trace_match: null`: the key was a constant `true` that compared
  nothing, and the window has not read it for X68000 since the profile chose the
  opcode display.

## Input freshness and presentation

Every adapter of the host kit stages the same `native/xbr_filter.h` and
`native/xbr_sdl.h`. The xBR host retains the previous source pixels and filtered
texture, dilates exact pixel changes by the filter's two-pixel radius, and
recalculates only affected 4x blocks. Resolution changes or failed texture uploads
invalidate reuse. There is no temporal blending or change to the filtered output;
the cache uses local process memory and creates no files. Source staging and the
converter resource manifest carry updates into regenerated exports for every
profile. `tools/xbr_selftest.py` checks cache equivalence across native and
high-resolution/interlaced sizes, padded strides, borders and resets.

The Sega host's [audio output](AUDIO.md) uses a short causal sample-rate filter
and a bounded callback ring. Its buffering is separate from guest timing,
native CPU coverage and physical latency measurements.

Starting with 0.10.5, live windows expose an optional input-refresh callback
to the machine runtime. The Master System adapter calls it when the CPU reads
a controller port. The host refreshes keyboard and both gamepads together on
the main thread, at most once per millisecond during CPU execution. Frame
boundaries still sample after pacing, immediately before the next CPU frame.
This avoids holding an entire frame's old snapshot when fresh input is already
available during a longer CPU frame. It is a polling budget, not a claim of
1ms physical latency or a change to the controller's report rate.

The callback is absent in headless checks and is cleared on reset/shutdown.
It changes neither guest cycle timing nor scripted reference input. System
actions stay in the frame event loop so pause/reset can unwind safely. Other
systems can connect their own input-port/latch semantics to the same host
snapshot boundary; they must not read SDL or Windows APIs in generated CPU code.

On Windows the host prefers SDL's Direct3D 11 renderer, whose pinned backend
sets maximum queued frame latency to one, with automatic renderer fallback.
SDL's raw-input message thread is enabled by default. Explicit SDL environment
overrides are respected. The host reports the actual renderer and VSync flag
in its existing log; these settings do not establish input-to-photon latency.

Stick thresholds, button mappings, integer scaling, guest frame pacing and
frame content are preserved. Physical input-to-photon improvement still needs
a controlled hardware measurement. A higher polling rate cannot remove a
game's original input/animation delay or the display's scanout time.

## Light Phaser

The 0.10.6 Light Phaser adapter is another machine-side input endpoint. An
explicit cartridge catalogue embeds the peripheral choice during conversion;
the SDL host only supplies pointer/trigger snapshots. The C hardware adapter
exposes TL, TH and a latched H counter on the same ports to either CPU backend.
Its raster pulses use guest cycles, independent of window size and reticle
settings. In 0.10.7 the host draws the cross/dot overlay and its menu preview
with the same pixel-grid routine. Shape, common size and color are shared
presentation settings; game-generated gun flashes are preserved.
See [Light Phaser](LIGHT_PHASER.md) for selection, tests and fidelity limits.

In 0.10.8, `peripherals.game_tags` maps catalogue classification to stable icon
tag IDs. `artwork.ICON_TAGS` supplies their bundled graphics. The converter
composes badges separately at each ICO resolution, then embeds the complete
resource at build time. The tag choice is separate from gameplay input and
has no rendering or input work during play. Original box art is preserved.

## Improvement between generations

Starting with 0.10.9, the generated video core composes mode-4 lines along the
guest VDP timeline. CRAM and VRAM are used while each active line is processed;
horizontal scrolling is latched at line boundaries and vertical scrolling at
the next frame boundary. Two buffers preserve the completed display while
the guest prepares the next one. Presentation reads that completed buffer,
so vblank palette/VRAM updates cannot rewrite an already displayed frame.

The correction is part of `prepare_runtime` and `native/video_mode4.inc` for
every new Master System conversion. It has no title-specific switches. See
[video timing, authored checks and limits](VIDEO.md). This is a scanline model,
not pixel-clock-exact VDP emulation.

Starting with 0.10.10, a frame limit or host stop reached during a hardware
port callback is deferred until the current CPU step completes. Raster
synchronization still happens before the port operation. Native, reference
and fallback execution therefore stop with complete instructions, rather
than partial register updates. Reset clears the pending stop.

In 0.10.11, presentation can fill fullscreen at a fractional scale while
preserving the visible image's ratio. The same viewport maps mouse gun
coordinates and reticle placement. Integer mode remains the first F4 step.
Held-button autofire affects only mapped gamepad fire actions; each player
and button tracks its own simulated-time phase, without modifying cartridge
instructions or pacing the CPU with the host display.

Generated `.rc` resources also include Windows VERSIONINFO independently of
cover availability. Game title, machine, controls and generator version use
standard description/product/version fields; the Shell chooses which fields
appear in its Details pane. No custom property handler or sidecar is required.

Observations are tied to ROM identity and checked against current ROM bytes.
Four-byte RAM windows encountered by fallback during converter probes are stored locally as
`native.patterns`. A later generation can compile those variants, with guards
checking the complete instruction bytes before selecting the native body.
Changed or unknown variants use fallback.

Each candidate is tested through two scripted scenarios, strict native checks
and comparison with the corrected reference CPU. CPU state, RAM, image and
VDP traces, including every completed frame's pixel hash in 0.10.9, are
compared. Both paths share the hardware runtime; agreement
alone cannot certify hardware fidelity.

Publication happens after successful checks. Regeneration replaces the same
filename; a running game is replaced after it exits. Converter observations and
settings stay outside the public repository.
If conversion reports were deleted, generated EXEs can recover their ownership
from the runtime's brand and unique embedded ROM SHA256. Regeneration keeps the
plain game filename and removes the former export a conversion's own report of
the ROM names (a title that changed); unrelated files and other ROM revisions
are preserved. Any other EXE of the same ROM (`Title - Copy.exe`, or the
`Title (2).exe` Explorer pastes) is the player's copy: it stays,
unless the answer is « Remove » to the window's question before the conversion
(`retrorecomp/player_copies.py`), or unless it was made with another core than the
one the player named for this conversion: the new game then replaces the versions
proved to be this game made with that other core (`retrorecomp/one_version.py`).

## Responsibilities

In 0.10.13, ordinary game startup is read-only: path helpers resolve locations
without creating them, defaults stay in memory, and INI migration waits for an
explicit edit. F8 writes its per-game state directory; F9 reads without creating
it. Automatic run/miss logs are disabled; `--log` explicitly enables diagnostics.
Persistent learning is disabled in normal games. Only headless conversion
probes opt in with `RETRO_RECOMP_LEARNING=1`; even these reads create no library
directory until a new observation must be written. Interactive launch clears
that opt-in. Runtime fallback counters/window reporting remain active.

In 0.10.12, persistent quick states capture machine data at completed banked
instruction boundaries. A versioned, ROM-identified payload is validated in
full before applying it; guest PC dispatch then resumes the native loop.
Host handles/addresses and learning/telemetry are excluded. Generated
`runtime_audio.c` adapts the pinned PSG locally with an explicit state codec;
the dependency itself is unchanged. See [game-state format and limits](GAME_STATES.md).

| Area | Files |
| --- | --- |
| Desktop/CLI | `RetroRecomp.py`, `gui/` and `retrorecomp/ui_bridge*.py` (the window, below), `retrorecomp/i18n.py` and its strings (`retrorecomp/interface_strings/`) |
| Machine profiles | `retrorecomp/systems/__init__.py`, `retrorecomp/systems/master_system.py` |
| Conversion and CPU adaptations | `retrorecomp/core.py`, `retrorecomp/cpu.py`, `native/banked_*` |
| Learning and file identity | `retrorecomp/library.py`, `native/learning.c`, `native/manifest.inc` |
| Inputs and presentation | `native/hostkit/shell/rrhk_*.c` (shared), `native/hostkit/adapters/rrhk_sms.c` |
| Video hardware | `native/video_mode4.inc`, `native/video_frame.h`, generated `runtime_video.c` |
| Covers and icons | `retrorecomp/artwork.py`, `native/icon.c` |
| Regeneration | `retrorecomp/batch.py`, `retrorecomp/publishing.py` |
| Validation | `retrorecomp/validation.py`, `native/*checks.c`, `tools/*selftest.py` |

### The window

The window is a Rust program, `gui/` (`RetroRecomp-gui`): it draws everything itself (winit for the window and its
events, softbuffer to put pixels on screen, fontdue to rasterise the bundled fonts) and holds no converter logic. It
starts `RetroRecomp.py _bridge` and asks it for everything else: newline-separated JSON requests and answers, plus events
(the log, a conversion's progress, the music). `RetroRecomp.py` starts the window through `retrorecomp/window.py`, which
finds or builds it before the converter's heavy imports, and the bridge keeps one converter per installation folder (a
second start raises the first window).

The converter's own data folder holds no loose file but two (since 1.20.0). `retrorecomp/data_places.py` names the place of each
(`settings`, `online` and its `portraits` and `frames`), and a module asks `data_places.file` for its path: a new file is added to
that table, or it is refused. At a start the bridge and the command line move what an older version left at the root, one rename
each, unless another window of the installation is open or may be; the living copy is the one in its place, else the one at the root,
so a file that would not move is used where it is. An object that keeps its path for a whole session asks again at each use
(`data_places.Kept`). The two that stay, `cover-sources.json` and `cdi-video.json`, belong to modules the stamps hash.

A first start, and once the start after an update that brings them, shows a few panels over the window (`gui/src/first_start.rs` draws them,
`first_start_app.rs` asks): the hello says whether they are due (`retrorecomp/first_start.py`, the preference `setup` with the number of
the panels gone through), never in a test nor beside the installation. What would open by itself meanwhile waits until they end. Nothing
they do reads a ROM: the folder is kept (`ui_bridge_setup.py`), and the one thing that runs by itself with it, the send of discoveries,
looks at known paths only. The last panel, the phone's, is among them only when the hello says that the Android app can be had
(`retrorecomp/android_app.py`: a file pinned by its hash, of this converter's own release); the window keeps where its download stands
(`gui/src/phone_app.rs`) for that panel and for the card of « My phone » alike.

The window has two styles (`theme.rs`, `WindowStyle`; the preference `window_style`), chosen in Options › Appearance or on a first start and
applied at the next frame. The second one, « Modern », fills the same `view::Layout` from its own functions (`modern.rs`), so what a button does
is written once; the first one never goes through them.

The window does not wait for the bridge to draw. Each `hello` is kept in the data folder (`settings/window-start.json`,
`ui_bridge.START_FILE`), and the next start opens with it, the preferences read again on top (`gui/src/local.rs`). The
bridge's own hello, a moment later, replaces it. That file is a cache: the strings and the machines stay the converter's,
never copied into Rust. What only reads this PC is the window's own, with no bridge: the file picker's folders and the
clipboard (`local.rs`, answered through the same path as the bridge's answers), the bundled licences, and the web pages
of fixed addresses it opens (Help's documents, Discord, the credits' projects: `extras.rs`, `credits.rs`, which also holds the
credits' list). The bridge opens only the addresses it must work out: the FAQ, the site's pages, a cover service's page.

| Rust module | Responsibility |
| --- | --- |
| `app.rs`, `view.rs`, `model.rs` | the state of the window, its layout and painting, the queue's rows |
| `app/` | what the app does, by kind: `state.rs` (words, status, what may be pressed), `answers.rs` (the services' answers and events), `acts.rs` (buttons, menus, conversions), `input.rs` (mouse and keyboard), `frame.rs` (when to draw what, the window's size), `run.rs` (the window's own events), `tests.rs` |
| `modern.rs`, `modern/` | the second style: its side bar (`side.rs`), its page (`page.rs`), the menus of its own buttons (`acts.rs`), its drawing pieces and thin icons (`kit.rs`, `pictures.rs`) |
| `first_start.rs`, `first_start_app.rs` | the panels of a first start: drawn, then what they ask |
| `paint.rs`, `raster.rs`, `text.rs`, `gfx.rs`, `icons.rs`, `png.rs` | drawing: shapes, text layout, the toolbar's pictures, PNG reading |
| `qr.rs` | a QR code from a text (byte mode, level M, versions 1 to 10), for the address a phone scans to get the Android app |
| `overlay.rs`, `prompt.rs`, `sheet.rs`, `form.rs`, `bars.rs` | menus, dialogs, the file picker, lists of choices, text fields, the drag of their scrollbars |
| `options*.rs`, `games*.rs`, `covers.rs`, `memory.rs` | Options, Compiled Games, box art, Game memory |
| `progress.rs` | the queue at a glance in the left panel: done, one line per outcome, the time left |
| `band.rs`, `band_motion.rs` | the four tiles of the header, their drawings, the radio switch; how they play once under the pointer |
| `account*.rs`, `board.rs`, `welcome.rs` | the player corner and sign-in, the leaderboard, the log's welcome |
| `wall*.rs`, `mp*.rs` | the front-end, multiplayer |
| `help.rs`, `credits.rs`, `extras*.rs` | Help, the credits and their music, notices, updates, build tools, problem reports, estimates, ROM patches, the firmware search |
| `bridge.rs`, `json.rs`, `i18n.rs`, `theme.rs`, `looks.rs` | the converter's services, JSON, the strings, the colour themes, the shop's looks |
| `process.rs` | the one place another program is started from, without a console |
| `roms.rs`, `native_pick.rs`, `wheel_pick.rs` | the ROM folders; the system's own file dialog; a field's value turned with the wheel |
| `local.rs` | the early start, the file picker's folders, the clipboard, the licences, opening a web page |

| Python module | Services |
| --- | --- |
| `ui_bridge.py` | the protocol, the queue, scans, conversions, the log |
| `ui_bridge_options.py`, `options_service.py`, `ui_bridge_roms.py` | Options, the ROM folders |
| `ui_bridge_games.py`, `reconvert_run.py`, `cover_requests.py` | Compiled Games, reconversions, box art |
| `ui_bridge_online.py`, `board_data.py` | the account, sharing, the leaderboard (Game memory is read by the window itself: `gui/src/memory.rs`) |
| `ui_bridge_front_end.py` | the front-end |
| `ui_bridge_multiplayer.py`, `ui_bridge_room_games.py`, `ui_bridge_nearby.py`, `multiplayer_services.py` | multiplayer |
| `ui_bridge_extras.py` | the FAQ's address, the credits' music, updates, build tools, reports, estimates, patches, firmware search |
| `queue_import.py`, `conversion_run.py`, `shared_run.py` | what a queued path becomes, a conversion line, the sends after a batch |

All of them are interface modules: no stamp hashes them (`INTERFACE_MODULES` in `retrorecomp/stamp_inputs.py`).
`branding.py`, the colours of the window before 1.15.0, is imported by nothing but stays unchanged because every host stamp hashes it.

AI exploration is a future direction. The current converter learns from
fixed conversion scripts; it does not ship a local LLM or AI player.
