# Guide for coding agents and assistants

A short entry page for AI coding tools (Claude Code, Codex and others) and for
people who want the shape of the repository fast. It states facts and pitfalls;
the reasons live in [STANDARDS.md](STANDARDS.md) and
[ARCHITECTURE.md](ARCHITECTURE.md). Claude Code loads this page through the
one-line `CLAUDE.md` at the repository root. Codex and other tools that read
`AGENTS.md` find it through that short page, also at the root.
How the team of agents behind the project is organised: [AGENT_TEAM.md](AGENT_TEAM.md).

## What the project is

Retro-Recomp converts a player's own game dumps into standalone Windows or
Linux executables, with as much native code as possible and a counted
interpreter fallback for the rest. 33 machines are statically recompiled, eight more are supported on an emulator core (the table of
the [README](../README.md#console-support)), plus Adventure (ScummVM) and the LCD handhelds (Game & Watch), a category of their own
(supported, emulated, 0 % native). The registry (`retrorecomp/systems/`) also holds machines in
development: `status = 'experimental'` and `developer_only = True`, offered in no installation. Original code is MIT; some third-party engines
keep other terms ([THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)).

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Map of the repository

| Path | What is there |
|---|---|
| `RetroRecomp.py` | Entry point: interface, command line ([COMMAND_LINE.md](COMMAND_LINE.md)), internal stamp commands |
| `retrorecomp/` | The converter (Python): pipeline, the window's services (`ui_bridge*.py`), per-machine discovery and code generation ([ARCHITECTURE.md](ARCHITECTURE.md)) |
| `retrorecomp/systems/` | One `SystemProfile` per machine: identity, status, CPUs, devices, options |
| `retrorecomp/stamp_inputs.py`, `compilation_inputs.py` | What each stamp hashes and which role every file has |
| `retrorecomp/path_profiles.py`, `report_schema.py` | CPU-keyed paths (schema 3) and the common conversion report (v2) |
| `native/` | C and C++ runtime and host code compiled into exported games; `native/hostkit/` is the common host kit |
| `gui/` | The window, in Rust (winit, softbuffer, fontdue; no `unsafe`); `RetroRecomp.py` starts it (`retrorecomp/window.py`) and it asks the converter over `RetroRecomp.py _bridge` (`retrorecomp/ui_bridge.py`): [BUILDING.md](BUILDING.md#the-window) |
| `tools/` | Self-tests, release check, qualification campaigns, publication and documentation checks |
| `tests/` | The `unittest` suite, which needs no ROM |
| `assets/`, `profiles/`, `licenses/` | Pictures, fonts, locales, the knowledge snapshot, example profile, notices |
| `docs/`, `MEDIAS/` | Public documents, indexed in [INDEX.md](INDEX.md), and their pictures |

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Checks that need no ROM

Python 3.14. Run from the repository root:

```
python -B -m unittest discover -s tests -q
python -B tools/prepare_publication.py --tracked
python -B tools/check_doc_links.py --public
(cd gui && cargo test)
python -B tools/qualification_gauges.py --check
```

The public CI job runs the first (through the parallel runner below), the second and the fourth, on Windows, Linux and 64-bit ARM Linux. `python -B tools/run_tests.py` runs the same suite one process per module, side by side
(several at once): minutes instead of tens of minutes, the failed tests run once more alone at the end (wall-clock bounds a busy PC
misses); `run_tests.py netplay` runs only the matching modules. It runs below normal priority, every process it starts is a test
run with its own scratch data folder; it takes half the logical cores (`-j` or `RETRO_RECOMP_TEST_JOBS`), a full run
being a heavy job. The matrix of [QUALIFICATION.md](QUALIFICATION.md) is written in letters; its gauges and symbol
table are generated from it (`--write` rewrites them, never edit that block by hand). Native self-tests in `tools/*_selftest.py`
build C code and need a compiler (see [BUILDING.md](BUILDING.md)). Anything
that converts a real game needs the player's own ROM, outside the repository.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Rules that are easy to break

- **No ROM in the repository**, ever: no dump, no generated game executable,
  no cover image files and no commercial box art as standalone files. Paths and
  hints are numbers about a ROM (addresses, positions, masks), never ROM bytes.
  Use a small authored program when a reproducer is needed. One exception, on
  purpose: screenshots of Retro-Recomp's own interface (`MEDIAS/`, the README)
  may show covers as they appear in the app (Arthur, 20 November 2026); do not
  flag them.
  Two system ROMs are held here, both free, which `prepare_publication.py` lets through by their hash alone: the project's own
  NeoFree BIOS (MIT, `assets/neofree-bios/`) and emibios for the Game Boy Advance (LGPL, `assets/emibios/`, with its source).
- **Every file has a declared role** (host, build or game) and its owners in
  `retrorecomp/stamp_inputs.py`, or in `retrorecomp/machine_inputs/inputs_<machine>.py` when one machine owns it
  alone; stamps hash those explicit lists, never what is on disk. A new file under `native/`, `assets/`, `profiles/` or
  `licenses/`, or a new converter module, is added there (with its owners, or
  declared out of the stamps) when it is created (a licence page a game embeds is
  declared on its machine's profile instead, `notice_files`: `retrorecomp/notices.py`), or
  `tests/test_stamp_inputs.py` fails. Editing a host or game file moves the
  stamps of the consoles that own it and affects existing exports: say so in
  the change notes: one file per change in [upgrades/](upgrades/README.md) (`python -B tools/upgrade_notes.py --new "Title (version)"`),
  joined into [UPGRADES.md](UPGRADES.md) at release.
  A module that only decides, schedules, locates or records (freshness, batch, scan levels, paths) is a **judge**:
  in no stamp (`JUDGE_MODULES`); to overturn its earlier verdicts, raise `freshness.JUDGE_REVISION`. Owners follow
  the builds and imports: `tests/test_stamp_isolation.py` fails when one machine's change would move another's stamp.
  Three rules keep a new machine or board from moving the others (since 1.15.0): a file every machine owns never names one (`tests/test_shared_names_no_machine.py`); an arcade
  catalogue (`assets/*-catalogue.json`) is in no stamp, each game hashes the record of its own set (`catalogue_record.py`, `SLICED_FILES`); and a family of boards can be cut into
  units (`stamp_units.py`), so that a new board moves its own sets only.
- **The public file list is explicit.** A file ships only if it is in
  `tools/public-files.txt` (one path per line, sorted; `prepare_publication.py --sort` puts it in order) and, for `docs/`,
  is un-ignored in `.gitignore`. Check with `prepare_publication.py --tracked`. One exception: a change note,
  `docs/upgrades/<year>-<month>-<day>-<title>.md`, is public by its name alone, because its text goes into a public page.
  Private notes, site and service tools, secrets and the user's ROM library
  stay out.
- **Five measures stay separate** everywhere (code, reports, interface,
  documents): native code, CPU fidelity, hardware fidelity, gameplay
  validation and physical latency. Interpreter fallback is always counted and
  shown per CPU and per device. Never write "exact" or "zero latency" without
  proof.
- **Follow [STANDARDS.md](STANDARDS.md)**: no third copy of shared logic, one
  profile per machine instead of `if system == ...`, versioned formats,
  unification with identical results, written criteria for "supported", clean
  licences in shared code, files split beyond about 1,500 lines, and the
  credits window kept current and short.
- **A new machine** follows the playbook of [NEW_MACHINE.md](NEW_MACHINE.md),
  from the study to the release: experimental profile first, then the checklist
  in [QUALIFICATION.md](QUALIFICATION.md), multiplayer, optimisation, release kit.
  `tests/test_machine_registry.py` lists the registries a new machine must join.
- **Upstream pins are tracked in one place.** Each machine declares its upstreams in
  `retrorecomp/upstreams.py`; [UPSTREAMS.md](UPSTREAMS.md) has the table, the rules
  (bump a pin or carry a fix as our patch) and the review record;
  `python -B tools/check_upstreams.py` shows where each upstream stands.
  `tests/test_upstreams.py` fails when a pin is missing from the page.
- **Shared 68000 files are pinned by several machines.** `retrorecomp/m68000.py`, `m68000_state_rules.py`, `megadrive_rules.py`, `neogeo_codegen.py` and `musashi_fixes.py` are generator
  sources of the CPS-1 (`tests/cps1_generator_pins.json`) and the X68000 (`tests/x68_generator_pins.json`), the two rule files of the Mega-CD too (`tests/megacd_generator_pins.json`).
  An edit made for the Mega Drive or the Neo Geo in one of them fails those pin tests until each pin file is updated. Where the text generated for a machine may differ, raise
  `GENERATOR_REVISION` in its `*_knowledge.py` first. Where that text is the same, the pin follows without a raise: a raise makes its players' qualified paths wait again for
  nothing. Show it (the body generated for every operation, before and after: one game holds its own instructions only) and add a dated line above the revision, as `x68_knowledge.py` does.
  `tests/test_engine_inputs.py` fails when an engine (these three, the Amiga, the Atari ST) reads a file its key does not see: add the file, or write there why no path can notice it.
- **How a file is recognised is pinned** (`tests/reading_pins.json`): the saved queue keeps its readings across updates. A change to a machine's reader or
  hooks fails `tests/test_reading_revision.py` until `queue_state.READING_REVISION` is raised (the same file can now give another answer) or the pins
  are written again (it cannot): `python -B -m tests.test_reading_revision --write`.
- Text files are LF (`.gitattributes`). A user-visible string is translated in
  the eight interface languages (English and French in `retrorecomp/interface_strings/strings_<area>.py`, the six others in
  `assets/locales/*.json`, sorted by key: `python -B tools/build_languages.py --sort`); characters must exist in the font subsets
  (`tests/test_languages.py` checks this).
- **A test run never writes the real `Export/datas`.** `paths.data_directory()` gives a unittest, pytest, `tests/` script,
  or self-test process a scratch folder (and `RETRO_RECOMP_DATA_DIR` redirects any tool);
  `tests/test_data_directory_guard.py` checks it. A tool outside these still needs the variable.
- **A test never shows a window.** The converter has no window of its own (no Tk); the Rust window's tests run its logic
  without one, and its pictures are drawn offscreen (`RETRO_RECOMP_PREVIEW`, [BUILDING.md](BUILDING.md#the-window)).
  A bridge started by a test takes a scratch data folder and never the installation's single instance. The owner works
  at the PC while suites run. A game started hidden takes `REAL_PADS_OFF` of `retrorecomp/hidden_runs.py`, the one list of SDL's
  switches: without a test frame count it hears the pad the owner plays with (`tests/test_hidden_runs.py`).
- Do not push, publish or release without being asked.

## Command line

The converter is fully drivable without its window (`games`, `play`, `covers`, `sync`, `profile`, `doctor`, `--json`, documented exit
codes): see [COMMAND_LINE.md](COMMAND_LINE.md), including its section on driving it with an agent (no visible window, low priority, never
the player's real saves). Tests of it: `tests/test_cli.py`.

## Where to read next

[README](../README.md) · [CONTRIBUTING](../CONTRIBUTING.md) ·
[INDEX.md](INDEX.md) · [STANDARDS.md](STANDARDS.md) ·
[HOST_KIT.md](HOST_KIT.md) · [COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md) ·
[UPGRADES.md](UPGRADES.md) · [UPSTREAMS.md](UPSTREAMS.md)
