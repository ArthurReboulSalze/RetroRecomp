# Contributing to RetroRecomp

Keep the five validation areas separate: native execution coverage, CPU
fidelity, hardware fidelity, gameplay validation and physical latency.
Describe the exact path, frame count and conditions behind a measurement.
Do not infer full-game fidelity or zero latency from a native-cycle count.
Interpreter fallback is always counted, per CPU and per device, never hidden.

## What happens to your pull request

Thank you for helping! Here is what happens once you open a pull request:

1. **We read it and test it** on real games, on Windows and on Linux. If something needs to change, we tell you in the
   pull request.
2. **We port it to our release line.** The public `main` only moves at releases, so your commit is not merged on GitHub
   directly: we bring it onto the branch the next version is built from, with you kept as its author.
3. **It ships in the next version**, and the release notes name you. Then we close the pull request, with thanks.

**What helps most:**

- a small test program written for the purpose, rather than a commercial game, when a reproducer is needed;
- the checks that need no ROM, run before you send ([Checks](#checks) below, and the fuller list in
  [docs/AGENTS_GUIDE.md](docs/AGENTS_GUIDE.md#checks-that-need-no-rom));
- one machine per pull request;
- numbers that were measured, each with its method: the path, the number of frames and the PC.

**What never goes in:** ROMs, BIOS files, keys of any kind (decryption keys included), box art and converted games. Numbers
about a ROM (addresses, positions, masks) are fine. The one ROM here is our own: [NeoFree BIOS](licenses/neofree-bios.md), MIT,
pinned by its checksum.

**Written with an AI?** That's fine, as long as you tested it and say so in the pull request.

## Reports and ROMs

Questions and help: the [RetroRecomp Discord server](https://discord.gg/VZeJYfNZgz). Bug reports: a GitHub issue, the Discord
server, or the converter's **Report a problem** button. Attach the game's conversion report
(`conversion-report.json`, under `datas/reports/` beside the converter), **never a ROM, a BIOS or a
converted game**, on GitHub or on Discord.

For bug reports, include the version, operating system, machine, ROM hash and
steps to reproduce. Remove personal paths from logs. Do not upload commercial
ROMs, generated game executables, cover image files or box art; none belongs in
this repository. Screenshots of Retro-Recomp's own interface are the one
exception: they may show covers as they appear in the app (Arthur, 20 November
2026).
Use a small authored diagnostic program when a public reproducer is needed.
Shared knowledge carries numbers about a ROM (addresses, positions, masks),
never ROM bytes.

## Before you change code

- Read [docs/STANDARDS.md](docs/STANDARDS.md): the rules every change follows
  (no third copy of shared logic, one profile per machine, versioned formats,
  unification with identical results, written "supported" criteria, clean
  licences, credits kept current and short).
- Every file has a declared role and every stamp hashes explicit lists, not the
  disk: a new native, asset or converter file is added to
  `retrorecomp/stamp_inputs.py` with its owners (a file one machine owns alone:
  `retrorecomp/machine_inputs/inputs_<machine>.py`), and a change to a host or game
  file says which exports it affects, in a change note of its own
  ([docs/upgrades/](docs/upgrades/README.md), joined into
  [docs/UPGRADES.md](docs/UPGRADES.md) at release).
- A new machine follows [docs/NEW_MACHINE.md](docs/NEW_MACHINE.md) (an
  experimental profile first) and is judged by the checklist in
  [docs/QUALIFICATION.md](docs/QUALIFICATION.md).
- A file is published only if it is on the explicit list in
  `tools/public-files.txt`, one path per line, sorted (and, under `docs/`,
  un-ignored in `.gitignore`).
- Pinned upstream repositories (revisions, licences, how to check them and when to move a pin) are
  tracked in [docs/UPSTREAMS.md](docs/UPSTREAMS.md); a new machine declares its upstreams in
  `retrorecomp/upstreams.py`.
- Coding assistants: [docs/AGENTS_GUIDE.md](docs/AGENTS_GUIDE.md) is the short
  map and list of pitfalls.

## Checks

These need no ROM (Python 3.14). The public CI job runs the first two, on Windows, Linux and 64-bit ARM Linux, and the window's own tests (`cargo test` in `gui/`); the third checks the links of the pages:

```
python -B -m unittest discover -s tests -q
python -B tools/prepare_publication.py --tracked
python -B tools/check_doc_links.py --public
```

`python -B tools/run_tests.py` runs the same unittest suite in parallel (one process per
module, several at once): minutes instead of tens of minutes. A test that fails is run once
more alone at the end; one that then passes is named as failing under load only. It runs below
normal priority (`--normal-priority` to keep the normal class) and every process it starts is a
test run with its own scratch data folder. It takes half the logical cores (`-j` or
`RETRO_RECOMP_TEST_JOBS` for another number): a full run is a heavy job.

Run `cargo test` in `gui/` after interface changes, and look at the window's offscreen pictures (`RETRO_RECOMP_PREVIEW`, [docs/BUILDING.md](docs/BUILDING.md#the-window)). Native changes
require the relevant CPU, input and host self-tests (`tools/*_selftest.py`);
some need a compiler or locally supplied ROMs and cannot run in the public CI
job. See [docs/BUILDING.md](docs/BUILDING.md).

## Licences

Dependency revisions remain pinned. Describe the source and license of any
reused code, and retain third-party notices. Contributions to original
RetroRecomp code use MIT; third-party terms are not replaced by that license.
