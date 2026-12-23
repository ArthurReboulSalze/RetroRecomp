<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="MEDIAS/RetroRecomp_header_dark.png?v=933d8724e339">
    <img src="MEDIAS/RetroRecomp_header_light.png?v=68deebe9ce81" alt="RetroRecomp: rediscover your games" width="720">
  </picture>
</h1>
<p align="center"><strong>Static recompiler for 34 retro machines. Native Windows &amp; Linux games, a gamepad front-end, and rollback multiplayer for up to 4 players.</strong></p>
<p align="center"><em>Less emulation. No FPGA. As native as possible.</em></p>

<p align="center">
  <img src="https://img.shields.io/badge/release-1.15.6-d4a737" alt="Release version 1.15.6">
  <img src="https://img.shields.io/badge/recompiled_machines-34-626262" alt="34 statically recompiled machines">
  <a href="#multiplayer"><img src="https://img.shields.io/badge/multiplayer-rollback_%C2%B7_up_to_4_players_%C2%B7_LAN_%26_Internet-2ea44f" alt="Multiplayer: rollback, up to 4 players, on the local network or over the Internet"></a>
  <img src="https://img.shields.io/badge/platforms-Windows_x64_%7C_Linux_x86--64-343434" alt="Windows x64 and Linux x86-64">
  <img src="https://img.shields.io/badge/original_code-MIT-d4a737" alt="Original contributions: MIT">
  <a href="https://discord.gg/VZeJYfNZgz"><img src="https://img.shields.io/badge/Discord-join_the_community-5865F2?logo=discord&logoColor=white" alt="Join the RetroRecomp Discord server"></a>
</p>

<p align="center">
  <a href="https://github.com/ArthurReboulSalze/RetroRecomp/releases">Download</a> ·
  <a href="docs/FAQ.md#questions"><b>FAQ</b></a> ·
  <a href="docs/BUILDING.md">Build from source</a> ·
  <a href="docs/COMPATIBILITY.md#current-scope">Compatibility</a> ·
  <a href="docs/RELEASE_NOTES.md">What's new</a> ·
  <a href="THIRD_PARTY_NOTICES.md#components-terms-and-notices">Credits and licensing</a> ·
  <a href="https://retro-recomp.com">Website</a>
</p>

<p align="center">Contributions are welcome! See <a href="CONTRIBUTING.md#what-happens-to-your-pull-request">CONTRIBUTING</a>.</p>

<p align="center">AI agents and coding assistants: start with <a href="docs/AGENTS_GUIDE.md">docs/AGENTS_GUIDE.md</a> and <a href="docs/COMMAND_LINE.md#driving-retro-recomp-with-an-ai-agent">docs/COMMAND_LINE.md</a>.</p>

<p align="center"><sub>Powered by <a href="https://github.com/mstan">mstan</a> &amp; <a href="https://github.com/RetroPortingToolKit">RetroPortingToolKit</a></sub></p>

<p align="center">
  <a href="https://retro-recomp.com/#video-explainer"><img src="MEDIAS/RetroRecomp_Video_Explainer.jpg" alt="Play the video: RetroRecomp in under two minutes, on the website" width="640"></a>
</p>
<p align="center"><sub><em>RetroRecomp in under two minutes: how your own game dumps become native Windows and Linux programs.</em><br>Watch on the website: <a href="https://retro-recomp.com/#video-explainer">English</a> · <a href="https://retro-recomp.com/fr/#video-explainer">Français</a> · <a href="https://retro-recomp.com/de/#video-explainer">Deutsch</a> · <a href="https://retro-recomp.com/es/#video-explainer">Español</a> · <a href="https://retro-recomp.com/it/#video-explainer">Italiano</a> · <a href="https://retro-recomp.com/ja/#video-explainer">日本語</a> · <a href="https://retro-recomp.com/zh/#video-explainer">中文</a> · <a href="https://retro-recomp.com/ru/#video-explainer">Русский</a></sub></p>

## How it started

It started with a bit of curiosity. I came across [smsggrecomp](https://github.com/mstan/smsggrecomp), mstan's Master System
recompiler, and tried it on Alex Kidd in Miracle World. That one was my childhood game: I spent hours on it on the original
console and knew it by heart. The result was so good that I couldn't stop there: if it worked this well on the Master System, why not the Game Gear? Then the NES, then the Mega Drive… One machine at a time, it grew
into what you see here: a single tool that turns your own dumps into native games, for more than thirty machines.

It's still a passion project, built step by step, and it owes a lot to the people whose work it stands on.

**How it's built:** one human and a team of specialised AI agents, with written rules, reviews and tests at every step
([the agent team](docs/AGENT_TEAM.md)).

<p align="center">
  <img src="MEDIAS/RetroRecomp_Collection_en.png" alt="Compiled Games filtered to the Master System, Alex Kidd in Miracle World chosen with its cover and card" width="860">
</p>
<p align="center"><sub><em>Compiled Games: your converted games, their scan level and fallback status, and the chosen game's cover and card.</em></sub></p>

<p align="center">
  <img src="MEDIAS/RetroRecomp_FrontEnd_fr.jpg" alt="The front-end in French: the Master System shelf, seven covers per row, The Addams Family chosen, with the pad's hints at the bottom" width="860">
</p>
<p align="center"><sub><em>The front-end: a wall of covers per machine, played with a gamepad or the mouse, full screen or in the window.</em></sub></p>

<p align="center">
  <img src="MEDIAS/RetroRecomp_Multiplayer_en.png" alt="Compiled Games with the multiplayer pane under the list: an Internet room for four players on NBA Jam, the seats with their checks, the invitation key and the Launch button, sample players and a documentation address" width="860">
</p>
<p align="center"><sub><em>Multiplayer: a room, an invitation, and up to four players (sample players).</em></sub></p>

## Find it fast

| Question | Go to |
| --- | --- |
| What do players ask most? | [FAQ, short answers](docs/FAQ.md#questions) |
| Which machines are supported? | [Table of the machines](#machines) |
| What does each machine take, and what are its limits? | [One page per machine](docs/INDEX.md#machines) |
| Which games fail? | [The list](docs/KNOWN_FAILURES.md#the-list) |
| Which file do I download? | [Table of the files](docs/INSTALLING.md#which-file-do-i-download) · [Linux](docs/INSTALLING.md#linux-x86-64) |
| Do I need a BIOS? | [Files by machine](docs/INSTALLING.md#files-some-machines-need-from-you) |
| What are the keys? | [Every game](docs/CONTROLS.md#keys-of-every-game) · [by machine](docs/CONTROLS.md#controls-by-machine) |
| How many players, and how? | [Multiplayer by machine](docs/MULTIPLAYER.md#machines) · [host and join](docs/MULTIPLAYER.md#hosting-and-joining) |
| What does a frame cost? | [CPU time figures](docs/PERFORMANCE.md#the-figures) (not latency) |
| What has been checked? | [Qualification matrix](docs/QUALIFICATION.md#progress-through-the-qualification-list) · [what each measure proves](docs/COMPATIBILITY.md#separate-validation-areas) |
| Do I have to convert again after an update? | [When a game is upgraded](docs/UPGRADES.md#when-an-export-is-upgraded) · [do I need my ROM?](docs/FAQ.md#do-i-need-my-rom-to-update-a-game) |
| How do I script it? | [Commands](docs/COMMAND_LINE.md#commands) · [exit codes](docs/COMMAND_LINE.md#exit-codes) · [with an AI agent](docs/COMMAND_LINE.md#driving-retro-recomp-with-an-ai-agent) |
| Where is the code, and how do I test it? | [Repository map](docs/AGENTS_GUIDE.md#map-of-the-repository) · [checks without a ROM](docs/AGENTS_GUIDE.md#checks-that-need-no-rom) · [pitfalls](docs/AGENTS_GUIDE.md#rules-that-are-easy-to-break) |
| Which licence? | [Components and terms](THIRD_PARTY_NOTICES.md#components-terms-and-notices) · [engines by machine](docs/UPSTREAMS.md#the-pins) · [their licences](docs/UPSTREAMS.md#role-licence-what-we-compile-and-the-last-review) |
| What's new, and what's next? | [Latest release](docs/RELEASE_NOTES.md) · [next machines](docs/ROADMAP.md#next-machines-order-of-1-december-2026) |

Every page is in the [index](docs/INDEX.md), and the [agents' guide](docs/AGENTS_GUIDE.md) is worth reading whole before you change the code.

## What it does

<p align="center">
  <img src="MEDIAS/RetroRecomp_Converter_en.png" alt="The converter's window: four tiles at the top for the queue, the compiled games, the front-end and multiplayer, a queue of eleven games from eleven machines, and the Convert all button" width="860">
</p>

You drop your ROMs, arcade romsets or disc images on the window and press Convert. Each game becomes a program that
starts by itself. There is no emulator to set up and no FPGA to buy.

On most machines, RetroRecomp [translates the game's own code to C](docs/ARCHITECTURE.md#offline-conversion) and compiles it on your PC. Code it hasn't seen
runs in an [interpreter](docs/ARCHITECTURE.md#runtime-and-fallback), and the game's report counts it. A few machines keep a complete emulator core inside the
game, with native code for the main CPU only. They have an asterisk in the
[table](#machines) ([how they work](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core)).

Games share the same [menus](docs/CONTROLS.md#f2-settings-pages), with quick saves and
[CRT or LCD looks](docs/VIDEO.md#crt-and-lcd-looks). You can also play from a
[wall of covers](docs/COMPILED_GAMES.md#front-end-180) with a gamepad.

More to watch: [under the hood](https://retro-recomp.com/#video-architecture) and
[multiplayer](https://retro-recomp.com/#video-multiplayer), [in eight languages](docs/SCREENSHOTS.md#videos). More to see: the
[screenshots](docs/SCREENSHOTS.md#the-converter).

## Install in 3 steps

1. **Download** the file for your computer from the [latest release](https://github.com/ArthurReboulSalze/RetroRecomp/releases/latest):
   the one ending in `windows-x64-setup.exe` on Windows, `amd64.deb` on Debian or Ubuntu, `linux-x86_64-install.run` on another
   64-bit Linux.
   Windows may say *unknown publisher*, because the installer has no paid certificate:
   **More info → Run anyway** ([why](docs/INSTALLING.md#windows-security-warnings)).
2. **Add your games.** Drop files, ZIPs or whole folders on the window and leave the list on **Machine: auto**.
   No ROM and no box art comes with RetroRecomp.
3. **Press Convert.** The first time, it offers to install the build tools it needs. Say yes. Your games land in
   **Games**, one folder per machine.

Some machines need a file of your own, such as a BIOS: [the list](docs/INSTALLING.md#files-some-machines-need-from-you).
More help: [your first game](docs/INSTALLING.md#your-first-game), [Linux](docs/INSTALLING.md#linux-x86-64), [keys](docs/CONTROLS.md#keys-of-every-game).

<a id="play-together-new-in-190"></a>

## Multiplayer

Play with friends on every supported machine except ScummVM. One player hosts a room, the others join with an invitation, on a local network or over the Internet.
[Up to four players](docs/MULTIPLAYER.md#machines) on the machines that had four, two on the others. The Game Boy, Game Boy Color, Game Gear and Game Boy Advance have their link cable.
Only the controllers travel between the PCs. [How to host and join](docs/MULTIPLAYER.md#hosting-and-joining).

<a id="console-support"></a>

## Machines

34 machines are statically recompiled, five more are supported on an emulator core (the asterisk: native code for their main CPU),
and Adventure (ScummVM) comes beside them: point-and-click games, emulated, [a category of its own](docs/SCUMMVM.md).
New in 1.15.6: a library that agrees with itself and scans twice as fast; 1.15.5 brought big queues back at once; 1.15.4 brought one identity per game across the queue, the front-end and the scans, a queue that stays between starts, and batches that start
at once. Mitchell's arcade board, Pang and its family, comes with 1.15.7. The Commodore 64 came with 1.15.2; the Philips CD-i, the Mega-CD, the 32X, Sega's System 16, 18, 24, 32, X Board and Y Board, and Konami's
68000 and GX400 boards with 1.15.0 ([what each version brought](docs/RELEASE_NOTES.md)).
A line marked « experimental » can be tried and is not accepted as supported yet ([Amiga CD32](docs/AMIGA_CD32.md) and [Commodore CDTV](docs/AMIGA_CDTV.md), new in 1.15.7); one « in development » is still to come, and no installation offers it ([what is planned](docs/ROADMAP.md#next-machines-order-of-1-december-2026)).

<!-- qualification-gauges:begin (written by tools/qualification_gauges.py from docs/QUALIFICATION.md: edit the matrix there, not this block) -->

| System | Status | Qualification | Multiplayer | CPU per frame |
| --- | --- | --- | --- | --- |
| **Home consoles** | | | | |
| [ColecoVision](docs/COLECOVISION.md) | supported | `█████` 96 % | Advanced rollback | [Win 0.33 ms (+1 %) · Linux 0.31 ms](docs/PERFORMANCE.md#the-figures) |
| [Master System](docs/MASTER_SYSTEM.md) | supported | `█████` 97 % | Advanced rollback | [Win 0.29 ms (−13 %) · Linux 0.31 ms (+1 %)](docs/PERFORMANCE.md#the-figures) |
| [Mega Drive](docs/MEGADRIVE.md) | supported | `█████` 97 % | Advanced rollback | [Win 1.77 ms (+2 %) · Linux 1.58 ms (−2 %)](docs/PERFORMANCE.md#the-figures) |
| [Mega-CD](docs/MEGACD.md) | supported | `█████` 91 % | Standard synchronised | [Win 4.59 ms](docs/PERFORMANCE.md#the-figures) |
| [Nintendo 64](docs/NINTENDO_64.md)\* | supported | `█████` 90 % | Standard synchronised | [Win 3.39 ms (−2 %)](docs/PERFORMANCE.md#the-figures) |
| [Nintendo NES](docs/NES.md) | supported | `█████` 91 % | Advanced rollback | [Win 1.32 ms (−24 %)](docs/PERFORMANCE.md#the-figures) |
| [PC Engine / TurboGrafx-16](docs/PC_ENGINE.md) | supported | `█████` 94 % | Advanced rollback | [Win 3.16 ms (−3 %)](docs/PERFORMANCE.md#the-figures) |
| [PC Engine CD / TurboGrafx-CD](docs/PC_ENGINE_CD.md) | supported | `█████` 93 % | Advanced rollback | [Win 4.63 ms · Linux 5.32 ms](docs/PERFORMANCE.md#the-figures) |
| [Philips CD-i](docs/CDI.md) | supported | `█████` 97 % | Advanced rollback | [Win 2.93 ms](docs/PERFORMANCE.md#the-figures) |
| [Sega 32X](docs/SEGA_32X.md) | supported | `█████` 93 % | Standard synchronised | [Win 2.45 ms](docs/PERFORMANCE.md#the-figures) |
| [SG-1000](docs/SG1000.md) | supported | `█████` 96 % | Advanced rollback | [Win 0.37 ms (+7 %) · Linux 0.35 ms](docs/PERFORMANCE.md#the-figures) |
| [Sony PlayStation](docs/PLAYSTATION.md)\* | supported | `█████` 94 % | Standard synchronised | [Win 4.18 ms (+22 %)](docs/PERFORMANCE.md#the-figures) |
| [Super Nintendo](docs/SNES.md) | supported | `█████` 94 % | Advanced rollback | [Win 4.08 ms (+2 %) · Linux 4.70 ms (±0 %)](docs/PERFORMANCE.md#the-figures) |
| [Amiga CD32](docs/AMIGA_CD32.md)\* | experimental | `░░░░░` 0 % | not offered | not measured |
| [Commodore CDTV](docs/AMIGA_CDTV.md)\* | experimental | `░░░░░` 0 % | not offered | not measured |
| **Handhelds** | | | | |
| [Game Boy](docs/GAME_BOY.md) | supported | `█████` 97 % | Advanced rollback · link cable | [Win 0.26 ms (+2 %)](docs/PERFORMANCE.md#the-figures) |
| [Game Boy Advance](docs/GAME_BOY_ADVANCE.md) | supported | `█████` 91 % | Standard synchronised · link cable | [Win 1.50 ms (+2 %)](docs/PERFORMANCE.md#the-figures) |
| [Game Boy Color](docs/GAME_BOY_COLOR.md) | supported | `█████` 94 % | Advanced rollback · link cable | [Win 1.07 ms (+1 %) · Linux 0.92 ms](docs/PERFORMANCE.md#the-figures) |
| [Game Gear](docs/GAME_GEAR.md) | supported | `█████` 93 % | Advanced rollback · link cable | [Win 0.34 ms (−11 %)](docs/PERFORMANCE.md#the-figures) |
| **Arcade** | | | | |
| [Capcom CPS-1](docs/CPS1.md) | supported | `█████` 97 % | Advanced rollback | [Win 1.03 ms (+4 %)](docs/PERFORMANCE.md#the-figures) |
| [Capcom CPS-2](docs/CPS2.md) | supported | `█████` 94 % | Advanced rollback | [Win 1.16 ms (−4 %)](docs/PERFORMANCE.md#the-figures) |
| [Konami 68000](docs/KONAMI.md) | supported | `█████` 97 % | Advanced rollback | [Win 1.57 ms](docs/PERFORMANCE.md#the-figures) |
| [Konami GX400](docs/KONAMI_GX400.md) | supported | `█████` 96 % | Advanced rollback | [Win 1.43 ms](docs/PERFORMANCE.md#the-figures) |
| [Mitchell](docs/MITCHELL.md) | supported | `█████` 93 % | Advanced rollback | not measured |
| [Neo Geo](docs/NEOGEO.md) | supported | `█████` 94 % | Advanced rollback | [Win 3.00 ms (+3 %)](docs/PERFORMANCE.md#the-figures) |
| [Sega System 16](docs/SEGA_SYSTEM16.md) | supported | `█████` 93 % | Advanced rollback | [Win 1.70 ms](docs/PERFORMANCE.md#the-figures) |
| [Sega System 18](docs/SEGA_SYSTEM16.md) | supported | `█████` 97 % | Advanced rollback | [Win 1.75 ms](docs/PERFORMANCE.md#the-figures) |
| [Sega System 24](docs/SEGA_SYSTEM24.md) | supported | `█████` 97 % | Advanced rollback | [Win 2.41 ms](docs/PERFORMANCE.md#the-figures) |
| [Sega System 32](docs/SYSTEM32.md) | supported | `█████` 93 % | Advanced rollback | [Win 2.15 ms](docs/PERFORMANCE.md#the-figures) |
| [Sega X Board](docs/SEGA_XBOARD.md) | supported | `█████` 97 % | Advanced rollback | [Win 2.88 ms](docs/PERFORMANCE.md#the-figures) |
| [Sega Y Board](docs/SEGA_YBOARD.md) | supported | `█████` 97 % | Advanced rollback | [Win 3.87 ms](docs/PERFORMANCE.md#the-figures) |
| **Computers** | | | | |
| [Amstrad CPC](docs/AMSTRAD_CPC.md) | supported | `█████` 97 % | Advanced rollback | [Win 0.86 ms (+9 %) · Linux 0.83 ms](docs/PERFORMANCE.md#the-figures) |
| [Atari ST](docs/ATARI_ST.md)\* | supported | `█████` 97 % | Advanced rollback | [Win 1.05 ms (+2 %)](docs/PERFORMANCE.md#the-figures) |
| [Commodore 64](docs/COMMODORE_64.md) | supported | `█████` 90 % | Advanced rollback | not measured |
| [Commodore Amiga](docs/AMIGA.md)\* | supported | `█████` 91 % | Advanced rollback | [Win 0.99 ms (+1 %) · Linux 1.07 ms (+1 %)](docs/PERFORMANCE.md#the-figures) |
| [Commodore Amiga 1200](docs/AMIGA.md)\* | supported | `████░` 84 % | Advanced rollback | [Win 1.99 ms (±0 %)](docs/PERFORMANCE.md#the-figures) |
| [MSX](docs/MSX.md) | supported | `█████` 93 % | Advanced rollback | [Win 0.29 ms](docs/PERFORMANCE.md#the-figures) |
| [MSX2](docs/MSX.md) | supported | `█████` 90 % | Advanced rollback | [Win 0.40 ms](docs/PERFORMANCE.md#the-figures) |
| [MSX2+](docs/MSX.md) | supported | `█████` 91 % | Advanced rollback | [Win 0.52 ms (+1 %)](docs/PERFORMANCE.md#the-figures) |
| [Sharp X68000](docs/X68000.md) | supported | `█████` 91 % | Advanced rollback | [Win 0.96 ms (+2 %)](docs/PERFORMANCE.md#the-figures) |
| [ZX Spectrum](docs/ZX_SPECTRUM.md) | supported | `█████` 96 % | Advanced rollback | [Win 0.44 ms (±0 %) · Linux 0.40 ms](docs/PERFORMANCE.md#the-figures) |
| **Adventure** | | | | |
| **[Adventure (ScummVM)](docs/SCUMMVM.md)** | supported | outside this list: emulated, 0 % native code | not offered | not measured |
| **In development** | | | | |
| [Sega Saturn](docs/ROADMAP.md#next-machines-order-of-1-december-2026) | in development | `███░░` ~60 % † | — | — |

\* The PlayStation, the Nintendo 64, the Atari ST, the two Amigas, the Amiga CD32 and the Commodore CDTV are not fully recompiled systems: each game runs on a complete emulator core inside its executable, with native code for the main CPU only, so their native share is not comparable with the other machines' ([how to read it](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core); detail on each machine's page).

**Multiplayer**: every supported machine but the ScummVM adventures plays with friends on a local network or over the Internet ([MULTIPLAYER.md](docs/MULTIPLAYER.md)). Advanced: the game does not wait for the other players' buttons, it predicts them and corrects itself when they arrive, so a far player does not slow it down. Standard: the game waits one or two frames for every player's buttons.

**In development**: a machine being worked on, in the order of the [roadmap](docs/ROADMAP.md#next-machines-order-of-1-december-2026). It is not a machine of the converter yet: nothing of it can be converted, no installation offers it, and no date is promised.

† A rough estimate of the way to a first public version, by the maintainer: not a count of the qualification gates.

**Qualification**, approximate: the share of the gates that apply to a machine that are met (half a point for a
partial one), drawn from the matrix of [QUALIFICATION.md](docs/QUALIFICATION.md#progress-through-the-qualification-list). It is not a quality score, it mixes none of the five
measures, and it never decides a status: leaving the experimental status is the owner's own decision.

**CPU per frame**: the host's computing time for one frame of a game in solo on the reference PC ([PERFORMANCE.md](docs/PERFORMANCE.md#the-figures)), not latency. « Win » is Windows 11, « Linux » is WSL2 on the same PC. In parentheses, the change from the previous version timed the same day; a minus sign means faster. A 60 Hz frame lasts 16.7 ms, and other PCs differ. The PlayStation's change is the first four seconds of the game only; over 1,500 frames it was 9 % faster.

<!-- qualification-gauges:end -->

There is no fixed game list. What works depends on the game and its revision: see
[each machine's page](docs/INDEX.md#machines) and the [games that fail](docs/KNOWN_FAILURES.md#the-list).

We keep five measures apart: native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency.
One says nothing about the others
([what each one proves](docs/COMPATIBILITY.md#separate-validation-areas)). A game with a lot of native code can still have bugs, and physical latency has
not been measured.

## Community

Come and talk on [Discord](https://discord.gg/VZeJYfNZgz). Found a bug? Use **Report a problem** in the converter or open a
[GitHub issue](https://github.com/ArthurReboulSalze/RetroRecomp/issues) ([how to report](CONTRIBUTING.md#reports-and-roms)). Never attach a ROM.

## Documentation

[Find it fast](#find-it-fast) goes straight to the tables. To read whole: [how it works](docs/ARCHITECTURE.md),
[build from source](docs/BUILDING.md), [contribute](CONTRIBUTING.md), [the project's rules](docs/STANDARDS.md).

## Credits and licence

Created and integrated by [Arthur Reboul Salze](https://github.com/ArthurReboulSalze). The Master System and Game Gear
engine is [mstan/smsggrecomp](https://github.com/mstan/smsggrecomp). The app's **Credits** page links the independent
projects behind each machine.

Original RetroRecomp contributions use the [MIT license](LICENSE). Imported
components retain their own terms, including noncommercial restrictions;
MIT does not override them. See the [components and their terms](THIRD_PARTY_NOTICES.md#components-terms-and-notices).
Notices are embedded in the converter; the matching
[UPX source archive](licenses/upx-5.3.1-src.tar.xz) is available in this repository.
