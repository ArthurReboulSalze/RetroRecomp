# The agent team

Retro-Recomp is written by AI agents. Most of them are Claude Code sessions, and Codex has written parts too. They work under the
rules of this repository, and each change is reviewed and tested. One person directs them and decides: the maintainer.
This page says who does what and how a change travels from an idea to a release. The rules themselves are in
[STANDARDS.md](STANDARDS.md); what each machine has passed is in [QUALIFICATION.md](QUALIFICATION.md).

## The tree

- **The maintainer**: see [The human's part](#the-humans-part).
- **The lead session** orchestrates the others. It writes their briefs, reviews and merges their branches, integrates the code
  shared by every machine, runs the full test suites, prepares the releases and talks to the maintainer.
- **The specialists.** Each is a long-lived session with its own role file, which it keeps up to date with what it learns. A
  matter that belongs to one machine goes to that machine's specialist.
  - **Machines:** NES; Super Nintendo; Game Boy and Game Boy Color; Game Boy Advance; Master System, Game Gear, SG-1000 and
    ColecoVision; Mega Drive and Mega-CD; 32X; PC Engine; MSX; Amstrad CPC; ZX Spectrum; Amiga; Atari ST; X68000; Neo Geo;
    CPS-1, CPS-1.5 and CPS-2; the Konami boards; System 16 and 18; System 24, X Board and Y Board; System 32; CD-i;
    PlayStation; Nintendo 64; Saturn; Commodore 64; ScummVM. Some of these machines are still in development or waiting: the
    [README](../README.md#console-support) gives each one's status.
  - **Across machines:** the interface (the converter's window and the in-game menu), multiplayer, shaders, peripherals (light
    guns, wheels, gyro and touchpad aiming), hacks (ROM patches), performance and comparisons, documentation, upstream (fixes
    offered back to the projects Retro-Recomp builds on), the website, Discord, covers, and an adviser that reads everything and
    changes nothing.
- **Sub-agents.** A specialist can start its own sub-agents, several at once, for a search, a review or a batch of checks.
  Their results come back to the specialist; a sub-agent merges nothing.

Each session picks its model by the job: the strongest one for debugging, code reviews and drawings, a lighter one for
documentation, translation and mechanical changes.

## How the work flows

1. **One branch and one worktree per piece of work.** A specialist commits only on its own branch, in its own copy of the
   repository (a git worktree), staging its files by name. It never pushes and never merges.
2. **Heavy jobs take turns.** Full test suites, conversion panels and large builds go through one shared queue, so the PC is
   never overloaded. While the maintainer is at the PC, the agents' heavy work runs at low priority.
3. **Timings need a quiet PC.** A CPU time per frame is taken only when nothing else runs, on the maintainer's go, with the method of
   [PERFORMANCE.md](PERFORMANCE.md#the-method).
4. **Integration first, then main.** The lead merges finished branches into an integration branch and runs the tests each
   change touches. The full suite runs before main moves.
5. **Every file has a declared role and owners**: host, build or game, and the machines it belongs to
   ([AGENTS_GUIDE.md](AGENTS_GUIDE.md#rules-that-are-easy-to-break)). The stamps that tell when a game needs converting again
   hash these lists, and a test fails when one machine's change would move another machine's stamp.
6. **Numbers are measured.** A figure in a page or a report comes from a run, with its version and date. The five measures
   stay apart: native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency. The interpreter fallback
   is always counted, and nothing says « exact » or « zero latency » without proof.
7. **Stop and ask.** On an unknown, a blocker or a question that belongs to the maintainer, an agent stops, says what it tried and
   waits. The briefs' house rules are in [NEW_MACHINE.md](NEW_MACHINE.md#step-7-who-does-what).
8. **An identity bench guards every optimisation.** Each machine gets a headless run that takes a test ROM and a few real
   games, plays a fixed number of frames with a fixed input, and prints the test's score, one SHA-256 over every frame in
   order and one over every audio sample. A speed change is kept only when every hash and the score are unchanged and the
   gain is larger than the noise (interleaved before/after runs), one change per commit, every attempt written down, kept or
   rejected. Build-level changes come first (link-time and profile-guided optimisation), then code, then architecture. With
   that gate, even a smaller, cheaper model can optimise unattended: any change in what the machine computes is refused.
   Development timings from it are signals only; published figures come from the quiet-PC method above.
9. **One living roadmap per machine.** Each specialist keeps a single file for its machine: what is done, what is in
   progress, what is next, its branches and what blocks it. It is read first when work resumes and brought up to date before
   every stop, instead of a new dated note each time, so nothing is lost between sessions and the state of a machine reads
   at a glance. It keeps five parts apart, so an old diagnosis is never taken for a fact: **established** (each point names
   the file, test or commit that proves it), **hypotheses** (leads not confirmed yet), **resolved** (with the fixing commit),
   **open** (with its real state) and **next** (with what each task depends on).
10. **Independent review where it matters most.** Several models can share the same wrong assumption, so the checks that
   decide are the ones that are not models: tests, identity hashes, comparison with the reference, hardware-verified test
   ROMs and the maintainer playing. On top of them, a change to a shared part (the host kit, the stamps, the common formats and
   reports, the registry) gets a reviewer that took no part in it: it receives the diff and the contract the change must keep,
   never the author's reasoning, and its job is to find what breaks. Where it helps, that reviewer runs on another model
   family, whose mistakes differ.
11. **Shared knowledge goes where every specialist reads it.** A finding about a processor or chip that several machines share
   (the 68000, the Z80, the 6502…) does not stay in one specialist's notes. Once it is proven by a test or a commit, it goes
   into that processor's page ([CPU_68000.md](CPU_68000.md), [CPU_Z80.md](CPU_Z80.md), [CPU_6502.md](CPU_6502.md),
   [CPU_SM83.md](CPU_SM83.md), [CPU_65816_SPC700.md](CPU_65816_SPC700.md)) with its proof, and the specialists of the other
   machines on that processor read it when they resume.
12. **A coherence pass before each release.** Once per release, before the final merge, an agent that changes nothing reads
   the whole project for code copied in more than two places, dependencies turning risky and technical decisions that
   contradict each other, and hands the lead a short list. It is one reading per release, not a permanent gate.
13. **Every fast path can be swapped back for the exact one.** An optimised part (a high-level shortcut, a catch-up loop, a
   fast path) keeps its exact reference version, which a build or debug option brings back, and the game starts either way.
   The exact version is the oracle for the identity bench, the fallback for a game that needs it, and the way out of any
   corner. The bar stays bit-identical; a difference ever accepted is reported under hardware fidelity. (A rule learned
   from mstan: accuracy first, then fast layers that can always be swapped for the accurate ones.)

### Who owns the shared parts

A specialist may propose a change to a shared part; its owner decides and merges it.

| Shared part | Owner |
|---|---|
| Host kit core, stamps, registry, shared CPU chains, build system, installer, releases, merges | the lead session |
| The converter's window and the in-game menu | the interface specialist |
| Conversion reports and common formats | the lead session, with the specialists who read them |
| Multiplayer protocol and sessions | the multiplayer specialist |
| CRT and LCD looks | the shaders specialist |
| Light guns, wheels, gyro and touchpad aiming | the peripherals specialist |
| Timing method and reference emulators | the performance specialist |
| Cross-machine documentation | the documentation specialist |

Overnight, the agents work only within what the maintainer has approved, and nothing leaves the PC before he has read it.

## The human's part

The maintainer decides the direction, the machines, the licences, the releases and everything public. He plays the converted games
and reports what he sees; players' reports reach the specialist of their machine. A machine leaves the experimental status
only on his decision, after he has played it ([Leaving the experimental status](QUALIFICATION.md#leaving-the-experimental-status)).
Nothing is pushed, posted or published without his word.

He is also the link with the community. He reads Discord, Reddit and GitHub, answers players, and brings their bug reports and ideas back to the team:
each one is written down and handed to the specialist of its machine, and the answer goes back to the player.

## Plainly

The code of Retro-Recomp is written by AI agents under these rules. The lead session reviews each change before
merging it, a separate review agent reads some larger ones as well, and the changes are tested: by the test suite, by each
machine's qualification and by the maintainer playing. The engines and cores Retro-Recomp builds on are the work of their own authors
([UPSTREAMS.md](UPSTREAMS.md)).
