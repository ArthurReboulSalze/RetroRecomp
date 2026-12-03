<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="MEDIAS/RetroRecomp_header_dark.png?v=53948e3aeef2">
    <img src="MEDIAS/RetroRecomp_header_light.png?v=2b2c99e819e9" alt="RetroRecomp: rediscover your games" width="720">
  </picture>
</h1>

**RetroRecomp turns your own game dumps into standalone Windows and Linux programs, with as much native code as possible: 26 consoles, computers and arcade boards so far.**

**[Download](https://github.com/ArthurReboulSalze/RetroRecomp/releases/latest)** · [Website](https://retro-recomp.com) · [What's new](docs/RELEASE_NOTES.md) · [Discord](https://discord.gg/VZeJYfNZgz)

AI agents and coding assistants: start with [docs/AGENTS_GUIDE.md](docs/AGENTS_GUIDE.md) (repository map, checks that need no ROM, pitfalls); to drive the converter, [docs/COMMAND_LINE.md](docs/COMMAND_LINE.md).

![Release version 1.12.1](https://img.shields.io/badge/release-1.12.1-d4a737)
![Windows x64 and Linux x86-64](https://img.shields.io/badge/platforms-Windows_x64_%7C_Linux_x86--64-343434)
![Original contributions: MIT](https://img.shields.io/badge/original_code-MIT-d4a737)

<sub>Powered by [mstan](https://github.com/mstan) and [RetroPortingToolKit](https://github.com/RetroPortingToolKit)</sub>

<p align="center">
  <img src="MEDIAS/RetroRecomp_Converter_en.png" alt="The converter's window: the toolbar with Front-end and Multiplayer in the middle, a queue of eleven games from seven machines, and the Convert button" width="860">
</p>

## What it does

You drop your ROMs, arcade romsets or disc images on the window and press Convert. Each game becomes a program that
starts by itself. There is no emulator to set up and no FPGA to buy.

On most machines, RetroRecomp translates the game's own code to C and compiles it on your PC. Code it hasn't seen
runs in an interpreter, and the game's report counts it. A few machines keep a complete emulator core inside the
game, with native code for the main CPU only. They have an asterisk in the table below.

Games share the same menus for controls and options, with quick saves and CRT or LCD looks. You can also play from a
wall of covers with a gamepad.

Watch the [video](https://retro-recomp.com/#video-explainer) (under two minutes), or look at the
[screenshots and other videos](docs/SCREENSHOTS.md).

## Install in 3 steps

1. **Download** the file for your computer from the [latest release](https://github.com/ArthurReboulSalze/RetroRecomp/releases/latest):
   the one ending in `windows-x64-setup.exe` on Windows, `amd64.deb` on Debian or Ubuntu, `linux-x86_64-install.run` on another
   64-bit Linux.
   Windows may say *unknown publisher*, because the installer has no paid certificate:
   **More info → Run anyway** ([why](docs/INSTALLING.md#windows-security-warnings)).
2. **Add your games.** Drop files, ZIPs or whole folders on the window and leave the console on **Automatic**.
   No ROM and no box art comes with RetroRecomp.
3. **Press Convert.** The first time, it offers to install the build tools it needs. Say yes. Your games land in
   **Games**, one folder per console.

Some machines need a file of your own, such as a BIOS: [the list](docs/INSTALLING.md#files-some-machines-need-from-you).
More help: [installing](docs/INSTALLING.md), [Linux](docs/LINUX.md), [controls](docs/CONTROLS.md).

<a id="play-together-new-in-190"></a>

## Multiplayer

Play with friends on every supported machine except ScummVM. One player hosts a room, the others join with an invitation, on a local network or over the Internet.
Up to four players on the machines that had four, two on the others. The Game Boy, Game Boy Color, Game Gear and Game Boy Advance have their link cable.
Only the controllers travel between the PCs. [How to host and join](docs/MULTIPLAYER.md).

## Console support

The 26 supported machines are in 1.12.1, the current release, with Adventure (ScummVM) beside them: point-and-click games,
emulated, [a category of its own](docs/SCUMMVM.md). The experimental ones are still being built and no installation offers them. The next
version is 1.15.0 and it has no date.

<!-- qualification-gauges:begin (written by tools/qualification_gauges.py from docs/QUALIFICATION.md: edit the matrix there, not this block) -->

| Console | Status | Qualification | Multiplayer | CPU per frame |
| --- | --- | --- | --- | --- |
| [Amstrad CPC](docs/AMSTRAD_CPC.md) | supported | `█████` 97 % | Advanced rollback | [Win 0.74 ms · Linux 0.83 ms](docs/PERFORMANCE.md#the-figures) |
| [Atari ST](docs/ATARI_ST.md)\* | supported | `█████` 91 % | Advanced rollback | [Win 0.99 ms (−1 %)](docs/PERFORMANCE.md#the-figures) |
| [Capcom CPS-1](docs/CPS1.md) | supported | `█████` 90 % | Advanced rollback | [Win 1.01 ms (+4 %)](docs/PERFORMANCE.md#the-figures) |
| [Capcom CPS-2](docs/CPS2.md) | supported | `█████` 94 % | Advanced rollback | [Win 1.10 ms (−1 %)](docs/PERFORMANCE.md#the-figures) |
| [ColecoVision](docs/COLECOVISION.md) | supported | `█████` 96 % | Advanced rollback | [Win 0.32 ms · Linux 0.31 ms](docs/PERFORMANCE.md#the-figures) |
| [Commodore Amiga](docs/AMIGA.md)\* | supported | `█████` 91 % | Advanced rollback | [Win 0.96 ms (+1 %) · Linux 1.07 ms (+1 %)](docs/PERFORMANCE.md#the-figures) |
| [Commodore Amiga 1200](docs/AMIGA.md)\* | supported | `████░` 84 % | Advanced rollback | [Win 2.00 ms (−1 %)](docs/PERFORMANCE.md#the-figures) |
| [Game Boy](docs/GAME_BOY.md) | supported | `█████` 97 % | Advanced rollback · link cable | [Win 0.24 ms (±0 %)](docs/PERFORMANCE.md#the-figures) |
| [Game Boy Advance](docs/GAME_BOY_ADVANCE.md) | supported | `█████` 91 % | Standard synchronised · link cable | [Win 1.44 ms (−2 %)](docs/PERFORMANCE.md#the-figures) |
| [Game Boy Color](docs/GAME_BOY_COLOR.md) | supported | `████░` 84 % | Advanced rollback · link cable | [Win 1.02 ms · Linux 0.92 ms](docs/PERFORMANCE.md#the-figures) |
| [Game Gear](docs/GAME_GEAR.md) | supported | `█████` 93 % | Advanced rollback · link cable | [Win 0.37 ms (±0 %)](docs/PERFORMANCE.md#the-figures) |
| [Master System](docs/MASTER_SYSTEM.md) | supported | `█████` 97 % | Advanced rollback | [Win 0.31 ms (−4 %) · Linux 0.31 ms (+1 %)](docs/PERFORMANCE.md#the-figures) |
| [Mega Drive](docs/MEGADRIVE.md) | supported | `█████` 97 % | Advanced rollback | [Win 1.66 ms (±0 %) · Linux 1.58 ms (−2 %)](docs/PERFORMANCE.md#the-figures) |
| [MSX](docs/MSX.md) | supported | `█████` 93 % | Advanced rollback | [Win 0.27 ms (−1 %)](docs/PERFORMANCE.md#the-figures) |
| [MSX2](docs/MSX.md) | supported | `█████` 90 % | Advanced rollback | [Win 0.37 ms (−1 %)](docs/PERFORMANCE.md#the-figures) |
| [MSX2+](docs/MSX.md) | supported | `█████` 91 % | Advanced rollback | [Win 0.52 ms (+1 %)](docs/PERFORMANCE.md#the-figures) |
| [Neo Geo](docs/NEOGEO.md) | supported | `█████` 94 % | Advanced rollback | [Win 3.00 ms (+3 %)](docs/PERFORMANCE.md#the-figures) |
| [Nintendo 64](docs/NINTENDO_64.md)\* | supported | `█████` 90 % | Standard synchronised | [Win 4.16 ms (+3 %)](docs/PERFORMANCE.md#the-figures) |
| [Nintendo NES](docs/NES.md) | supported | `█████` 91 % | Advanced rollback | [Win 1.68 ms (−3 %)](docs/PERFORMANCE.md#the-figures) |
| [PC Engine / TurboGrafx-16](docs/PC_ENGINE.md) | supported | `█████` 94 % | Advanced rollback | [Win 3.31 ms (−11 %)](docs/PERFORMANCE.md#the-figures) |
| [PC Engine CD / TurboGrafx-CD](docs/PC_ENGINE_CD.md) | supported | `█████` 93 % | Advanced rollback | [Win 4.63 ms (−22 %) · Linux 5.32 ms](docs/PERFORMANCE.md#the-figures) |
| [SG-1000](docs/SG1000.md) | supported | `█████` 96 % | Advanced rollback | [Win 0.33 ms · Linux 0.35 ms](docs/PERFORMANCE.md#the-figures) |
| [Sharp X68000](docs/X68000.md) | supported | `█████` 91 % | Advanced rollback | [Win 0.97 ms (+1 %)](docs/PERFORMANCE.md#the-figures) |
| [Sony PlayStation](docs/PLAYSTATION.md)\* | supported | `████░` 81 % | Standard synchronised | [Win 3.39 ms (±0 %)](docs/PERFORMANCE.md#the-figures) |
| [Super Nintendo](docs/SNES.md) | supported | `█████` 94 % | Advanced rollback | [Win 3.98 ms (±0 %) · Linux 4.70 ms (±0 %)](docs/PERFORMANCE.md#the-figures) |
| [ZX Spectrum](docs/ZX_SPECTRUM.md) | supported | `████░` 89 % | Advanced rollback | [Win 0.42 ms · Linux 0.40 ms](docs/PERFORMANCE.md#the-figures) |
| [Konami 68000](docs/KONAMI.md) | experimental (developer-only) | `████░` 72 % | Advanced rollback | not measured |
| [Konami GX400](docs/KONAMI_GX400.md) | experimental (developer-only) | `████░` 73 % | Advanced rollback | not measured |
| [Mega-CD](docs/MEGACD.md) | experimental (developer-only) | `███░░` 59 % | not offered | not measured |
| [Philips CD-i](docs/CDI.md) | experimental (developer-only) | `███░░` 56 % | Advanced rollback | not measured |
| [Sega 32X](docs/SEGA_32X.md) | experimental (developer-only) | `█░░░░` 28 % | not offered | not measured |
| [Sega System 16](docs/SEGA_SYSTEM16.md) | experimental (developer-only) | `███░░` 69 % | Advanced rollback | not measured |
| [Sega System 18](docs/SEGA_SYSTEM16.md) | experimental (developer-only) | `███░░` 69 % | Advanced rollback | not measured |
| [Sega System 24](docs/SEGA_SYSTEM24.md) | experimental (developer-only) | `██░░░` 47 % | Advanced rollback | not measured |
| [Sega System 32](docs/SYSTEM32.md) | experimental (developer-only) | `███░░` 63 % | Advanced rollback | not measured |
| [Sega X Board](docs/SEGA_XBOARD.md) | experimental (developer-only) | `███░░` 50 % | Advanced rollback | not measured |
| [Sega Y Board](docs/SEGA_YBOARD.md) | experimental (developer-only) | `███░░` 50 % | Advanced rollback | not measured |
| **[Adventure (ScummVM)](docs/SCUMMVM.md)** | supported | outside this list: emulated, 0 % native code | not offered | not measured |
| [Sega Multi 32](docs/ROADMAP.md#next-machines-order-of-1-december-2026) | in progress | not started | — | — |
| [Sega Saturn](docs/ROADMAP.md#next-machines-order-of-1-december-2026) | waiting | not started | — | — |

\* The PlayStation, the Nintendo 64, the Atari ST and the two Amigas are not fully recompiled systems: each game runs on a complete emulator core inside its executable, with native code for the main CPU only, so their native share is not comparable with the other machines' ([how to read it](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core); detail on each machine's page).

**Multiplayer**: every machine but the ScummVM adventures plays with friends on a local network or over the Internet ([MULTIPLAYER.md](docs/MULTIPLAYER.md)). Advanced: the game does not wait for the other players' buttons, it predicts them and corrects itself when they arrive, so a far player does not slow it down. Standard: the game waits one or two frames for every player's buttons.

**In progress**: a machine being worked on since 2 December 2026, in the order of the [roadmap](docs/ROADMAP.md#next-machines-order-of-1-december-2026). It is not a machine of the
converter yet and nothing of it can be converted; no date is promised. **Waiting**: on the list, with no work under way.

**Qualification**, approximate: the share of the gates that apply to a machine that are met (half a point for a
partial one), drawn from the matrix of [QUALIFICATION.md](docs/QUALIFICATION.md#progress-through-the-qualification-list). It is not a quality score, it mixes none of the five
measures, and it never decides a status: leaving the experimental status is the owner's own decision.

**CPU per frame**: the host's computing time for one frame of a game in solo on the reference PC ([PERFORMANCE.md](docs/PERFORMANCE.md#the-figures)), not latency. « Win » is Windows 11, « Linux » is WSL2 on the same PC. In parentheses, the change from the previous version measured; a minus sign means faster. A 60 Hz frame lasts 16.7 ms, and other PCs differ.

<!-- qualification-gauges:end -->

There is no fixed game list. What works depends on the game and its revision: see [compatibility](docs/COMPATIBILITY.md) and
[known failures](docs/KNOWN_FAILURES.md).

We keep five measures apart: native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency.
One says nothing about the others. A game with a lot of native code can still have bugs, and physical latency has
not been measured.

## Community

Come and talk on [Discord](https://discord.gg/VZeJYfNZgz). Found a bug? Use **Report a problem** in the converter or open a
[GitHub issue](https://github.com/ArthurReboulSalze/RetroRecomp/issues) ([how to report](CONTRIBUTING.md#reports-and-roms)). Never attach a ROM.

## Documentation

- [Index of every page](docs/INDEX.md), [roadmap](docs/ROADMAP.md), [release notes](docs/RELEASE_NOTES.md)
- [How it works](docs/ARCHITECTURE.md) and [what it costs per frame](docs/PERFORMANCE.md)
- [Build from source](docs/BUILDING.md), [contribute](CONTRIBUTING.md), [the project's rules](docs/STANDARDS.md)
- [Command line](docs/COMMAND_LINE.md) and [guide for coding agents](docs/AGENTS_GUIDE.md)

## Credits and licence

Created and integrated by [Arthur Reboul Salze](https://github.com/ArthurReboulSalze). The Master System and Game Gear
engine is [mstan/smsggrecomp](https://github.com/mstan/smsggrecomp). The app's **Credits** page links the independent
projects behind each console.

Original RetroRecomp contributions use the [MIT license](LICENSE). Imported
components retain their own terms, including noncommercial restrictions;
MIT does not override them. See [third-party notices](THIRD_PARTY_NOTICES.md).
Notices are embedded in the converter; the matching
[UPX source archive](licenses/upx-5.3.0-src.tar.xz) is available in this repository.
