# Standards for adding to Retro-Recomp

Retro-Recomp converts games for thirty-three machines (Master System, Game Gear, Game
Boy, NES, Mega Drive, Super Nintendo, Neo Geo, Capcom CPS-1, Sharp X68000, Capcom CPS-2, the PC Engine / TurboGrafx-16, the MSX, the MSX2, the MSX2+, the Commodore Amiga, the Atari ST, the Game Boy Advance, the Nintendo 64, the Sony PlayStation and the
Commodore Amiga 1200, the SG-1000, the ColecoVision, the Game Boy Color, the ZX Spectrum, the Amstrad CPC, the PC Engine CD, the Philips CD-i and the Sega arcade boards System 16, System 18, System 24, System 32, X Board and Y Board),
and runs adventure games through ScummVM as a category of its own; more are planned. This page states the rules every change follows and the
shape the code is converging to, so that a new machine costs a profile, a CPU
core and a host adapter, not a copy of everything. The inventory behind it
(27 October 2026) measured where the code is today; the target sections say
"target" where the code does not follow them yet. How the pipeline works
today is described in [ARCHITECTURE.md](ARCHITECTURE.md).

## The rules

1. **No third copy.** When logic appears for a second machine, it moves into a
   shared module instead of being copied a third time. A deliberate per-machine
   difference is a named capability of that machine, documented, not a silent
   divergence between two copies.
   Documented differences: the SN76489. The Master System, the Game Gear and the Mega Drive use the Sega variant (16-bit noise register, taps on
   bits 0 and 3) of the pinned engine's runner, which is stereo and low-passed for the Game Gear; the SG-1000 and the ColecoVision use the Texas
   Instruments SN76489A (15-bit register, taps on bits 0 and 1) as our own MIT module `native/sn76489`. Two chips, two routes, one module for the
   second; the SG-1000 and the ColecoVision share it (header of `native/sn76489/sn76489.h`).
2. **Shared pieces first.** A new machine plugs into the profile, the host kit,
   the CPU-keyed path schema and the report schema. Anything it cannot use is
   written down in its own document with the reason.
3. **One place says what a machine is.** Its `SystemProfile` (in
   `retrorecomp/systems/`) carries its identity, status, CPUs, devices, export
   folder, scan settings and capabilities. Code reads the profile instead of
   testing `if system == ...`. *The profile carries this data (v2) and the
   lists of consoles, the batch's option filtering and the request identity
   read it. Registries that still hold a console list of their own (knowledge
   exchange, artwork, build layout, routes, command line, interface option
   tabs) are being moved onto it; `tests/test_system_profiles.py` fails when a
   list disagrees with the profiles.*
4. **Every file has a declared role.** `retrorecomp/compilation_inputs.py`
   classifies inputs as **host** (the player shell: an export is rebuilt, never
   rediscovered), **build** (toolchain) or **game** (discovery and generated
   code: exports need the upgrade path or a reconversion). A module that only
   decides, schedules, locates or records and puts nothing into a game is a
   **judge** (`stamp_inputs.JUDGE_MODULES`): no stamp hashes it, and a fix that
   must overturn its earlier verdicts raises `freshness.JUDGE_REVISION`. A new
   file gets its role and its owners (the machines whose build uses it) when it
   is created, and the change notes say which exports it affects. See
   [UPGRADES.md](UPGRADES.md#roles).
5. **Stamps hash explicit lists, never what is on disk.** A fingerprint, ABI key
   or SDK stamp names its files: the manifest in `retrorecomp/stamp_inputs.py`
   lists every module and file with the consoles that own it; a file that is
   not listed is ignored, a listed one that is missing is an error. Text inputs
   are hashed with normalised line ends and pinned to LF in `.gitattributes`.
   The definition of the stamps (`compilation_inputs`, `stamp_inputs`) is never
   an input itself, so editing a console's file list or the interface list moves
   no stamp. A stamp computed from a release tag must equal the stamp of the
   released executable (`RetroRecomp.py _compilation-stamps`, seventeen profiles);
   module fingerprints are bytecode, so the Python version must match too.
   `tests/test_stamp_inputs.py` pins all of this.
6. **Formats are versioned.** Paths, shared-base archives, quick states,
   battery files, reports and route scripts carry a schema version. Readers
   accept the previous version or refuse it cleanly, never misread it.
7. **Unify with identical results.** Moving code into a shared piece is done
   machine by machine, with proof that nothing observable changed: generated
   sources byte-identical, frames, audio and states identical before and
   after, on Windows and Linux. A behaviour change is its own documented step.
8. **Measurements stay separate.** Native code, CPU fidelity, hardware fidelity,
   gameplay validation and physical latency are reported separately everywhere
   (reports, interface, documents). Interpreter fallback is always counted and
   shown per CPU and per cartridge device, never folded away. Nothing says
   "exact" or "zero latency" without proof.
9. **"Supported" has written criteria**, the same for every machine (the
   checklist below), measured by tools where possible.
10. **Clean licences in shared code.** Shared code is MIT. Engines under other
    terms (PolyForm Noncommercial for the SNES engine, the GPL-free X68000 route
    with its private GPL comparison mode) stay behind a clear boundary and keep
    their notices. Third-party semantics come from documentation or permissive
    sources.
11. **ROM-free knowledge.** Paths are numbers about the ROM (addresses,
    positions, masks), never ROM bytes; imported paths are always checked
    again and dropped when a conversion fails with them.
12. **Files stay readable.** Beyond about 1,500 lines a module is split by
    responsibility.
13. **Credits stay current, and short.** The credits window's "Made by
    Retro-Recomp" part names what the project built itself. A release that
    brings a major piece of our own work (a machine, a chip, a recompiler or
    a shared system) adds or updates its line there, in the eight interface
    languages; small features and fixes never do. The part stays about the
    size of the other credit sections: lines are merged or shortened rather
    than added. The release check list includes it.

## Target shape

### Profile (converter)

`SystemProfile` v2 is data first, hooks second: `id`, names, `status`
(`experimental` or `supported`), CPUs (with their roles: main, sound),
cartridge devices, media kinds, export folder, scan settings, quick-state
family, capabilities (guns, mouse, keyboard, battery, disks) and the hooks the
pipeline calls (identify, convert, report, freshness). Adding a machine means
adding a profile and its modules, not editing lists across the pipeline.

In code (`retrorecomp/systems/__init__.py`) the data attributes are `status`,
`scope_note`, `cpus` (`Cpu`: architecture, role, counter unit),
`cartridge_devices`, `media_kinds`, `firmware`, `quick_state_family`,
`capabilities` (`Capabilities`: guns, mouse, keyboard, battery, disks),
`linux`, `feedback_kinds`, `default_frames`, `quick_frames`,
`fallback_display`, `title_from_romset`, `converter_publishes` and
`option_keys` (`OptionKey`: the console-specific converter options and whether
each one enters the request signature). Defaults sit on the base class; the
`request_identity` hook adds a console's firmware or machine to the request.
`ALL_PROFILES` and `system_ids()` list the seventeen profiles whether or not this
installation can convert them.

### Paths (discovery)

Paths are keyed by **CPU**, not by console: a game record owns one section per
CPU (Z80, 68000, 6502, SM83, 65816, SPC700...) and per cartridge device, plus
named sources (ROM, BIOS, IPL, disks). One validator applies per-CPU bounds;
the same limits are generated for the website's checks. Machines that share a
CPU share its path kinds. *Schema 3 is `retrorecomp/path_profiles.py`; the seven
older consoles still keep schema 1 banks, CPS-1 (shared since
1.6.0, still the experimental tier of the base) exists only as schema 3 documents with its own versioned record and
engine identity, and so does the X68000 (shared since 1.6.9, the experimental tier too). A machine still in
development is listed in `path_profiles.EXPERIMENTAL_SHARED`: emptying that list
withdraws it from the sharing in one move (see COMPILATION_LIBRARY.md).*

### Reports

One `conversion-report.json` schema, versioned, with a section per CPU and per
device (native counts, interpreted counts in one unit, per scenario), separate
sections for each kind of measurement, the scan level, routes, states and
saves. Readers (interface, freshness, uploads) read it through one module.
*Today: the seven writers write schema 2 beside their own keys through one
builder (`report_schema.write_report`), the batch result, the window and the
collection's scan level read it through `report_schema`, and the old keys stay
for one version (see [ARCHITECTURE.md](ARCHITECTURE.md)). Freshness, the
knowledge builder, the library and the website still read the old keys.*

### Host kit (exported games)

The machine core provides a frame buffer, audio samples, pad and pointer state,
state blobs and battery blobs. The kit provides the rest: window, scaling and
filters, fullscreen, input and bindings, menus and languages, audio output,
quick-state and battery files, preferences, the headless options the converter
uses (input scripts, captures, reports) and the window title that shows
fallback. The contract grows from the existing 16-bit one
(`native/retro_console16.h`). *Target: five host code bases today.*

The full contract is [HOST_KIT.md](HOST_KIT.md): the machine interface, the one behaviour chosen for each of the 21 host divergences, the preferences migration and the migration order.

## "Supported" checklist

A machine is `supported` when its conversions meet these gates on a panel of
exact ROMs converted from an empty private library; each gate is reported in
its own measure category.

| Gate | What is shown |
|---|---|
| Status | profile status, README, documents, release notes and interface agree |
| Report | the versioned report with separate main, audio and device counters |
| Native coverage | 0 interpreted main and audio instructions on every final scenario, or each one listed with its count; devices counted apart |
| CPU fidelity | a fresh reference run equals the native run (CPU, RAM, image, sound) on every scenario |
| Delivered file | the published executable is replayed against the reference |
| States | fresh-process F8/F9, damaged states refused, a missing state creates nothing |
| Saves | battery and similar saves survive without F8/F9 |
| Liveness and depth | pictures and sound change; long or authored routes reach play; captures inspected |
| Independent evidence | CPU vectors or an independent model; hardware fixtures or an external emulator for named behaviours |
| Panel and platforms | varied boards, none dropped for failing; Windows and Linux give identical route hashes |
| Owner acceptance | the owner's play test, recorded |
| Honesty | hardware fidelity, full-game coverage and latency are never claimed without proof |
| Shared knowledge | hints are numeric, rechecked, and the conversion retries without them on failure; a machine on which sharing serves no purpose (its panel shows that received paths would add no native instruction and save no pass), or on which the panel shows a gain the maintainer judges too small to be worth it (15 November 2026), does not share, on the maintainer's decision (14 November 2026), and G16 reads `-` |

Leaving `experimental` keeps the bar very high (every gate proved, none relaxed) and is always the maintainer's own decision: no tool
and no agent fills the owner-acceptance gate or sets a profile to `supported` without his explicit yes
([QUALIFICATION.md](QUALIFICATION.md#leaving-the-experimental-status)).

Per-console qualification record (gates G1-G16, status matrix, owner-acceptance
log): [QUALIFICATION.md](QUALIFICATION.md).

## Adding a machine

1. Profile v2 with status `experimental`.
2. CPU cores: reuse an existing one when the CPU is shared; otherwise add its
   path kinds and bounds to the schema.
3. Host adapter on the host kit; machine-specific inputs (keyboard, mouse,
   guns, media) as declared capabilities.
4. Reports, states and saves through the shared formats.
5. Tests: the shared kinds (states, saves, packed replay, languages, headless
   routes) plus the machine's own.
6. Qualification against the checklist, then `supported`.
