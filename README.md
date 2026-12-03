<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="MEDIAS/RetroRecomp_header_dark.png?v=53948e3aeef2">
    <img src="MEDIAS/RetroRecomp_header_light.png?v=2b2c99e819e9" alt="RetroRecomp: rediscover your games" width="720">
  </picture>
</h1>
<p align="center"><strong>Static recompiler for 26 retro consoles and computers. Native Windows &amp; Linux games, a gamepad front-end, and rollback multiplayer for up to 4 players.</strong></p>
<p align="center">Amstrad CPC · Atari ST · Capcom CPS-1 · Capcom CPS-2 · ColecoVision · Commodore Amiga · Commodore Amiga 1200 · Game Boy · Game Boy Advance · Game Boy Color · Game Gear · Master System · Mega Drive · MSX · MSX2 · MSX2+ · Neo Geo · NES · Nintendo 64 · PC Engine / TurboGrafx-16 · PC Engine CD · SG-1000 · Sharp X68000 · Sony PlayStation · Super Nintendo · ZX Spectrum · and Adventure (ScummVM)</p>
<p align="center"><em>Less emulation. No FPGA. As native as possible.</em></p>

<p align="center">
  <img src="https://img.shields.io/badge/release-1.12.1-d4a737" alt="Release version 1.12.1">
  <img src="https://img.shields.io/badge/machines-26_%2B_Adventure-626262" alt="Twenty-six machines, and Adventure (ScummVM) as a category of its own">
  <a href="#play-together-new-in-190"><img src="https://img.shields.io/badge/multiplayer-rollback_%C2%B7_up_to_4_players_%C2%B7_LAN_%26_Internet-2ea44f" alt="Multiplayer: rollback, up to 4 players, on the local network or over the Internet"></a>
  <img src="https://img.shields.io/badge/platforms-Windows_x64_%7C_Linux_x86--64-343434" alt="Windows x64 and Linux x86-64">
  <img src="https://img.shields.io/badge/original_code-MIT-d4a737" alt="Original contributions: MIT">
  <a href="https://discord.gg/VZeJYfNZgz"><img src="https://img.shields.io/badge/Discord-join_the_community-5865F2?logo=discord&logoColor=white" alt="Join the RetroRecomp Discord server"></a>
</p>

<p align="center">
  <a href="https://github.com/ArthurReboulSalze/RetroRecomp/releases">Download</a> ·
  <a href="docs/BUILDING.md">Build from source</a> ·
  <a href="docs/COMPATIBILITY.md">Compatibility</a> ·
  <a href="docs/RELEASE_NOTES.md">What's new</a> ·
  <a href="THIRD_PARTY_NOTICES.md">Credits and licensing</a> ·
  <a href="https://retro-recomp.com">Website</a>
</p>
<p align="center"><sub>Powered by <a href="https://github.com/mstan">mstan</a> &amp; <a href="https://github.com/RetroPortingToolKit">RetroPortingToolKit</a></sub></p>

<p align="center">
  <a href="https://retro-recomp.com/#video-explainer"><img src="MEDIAS/RetroRecomp_Video_Explainer.jpg" alt="Play the video: RetroRecomp in under two minutes, on the website" width="640"></a>
</p>
<p align="center"><sub><em>RetroRecomp in under two minutes: how your own game dumps become native Windows and Linux programs.</em><br>Watch on the website: <a href="https://retro-recomp.com/#video-explainer">English</a> · <a href="https://retro-recomp.com/fr/#video-explainer">Français</a> · <a href="https://retro-recomp.com/de/#video-explainer">Deutsch</a> · <a href="https://retro-recomp.com/es/#video-explainer">Español</a> · <a href="https://retro-recomp.com/it/#video-explainer">Italiano</a> · <a href="https://retro-recomp.com/ja/#video-explainer">日本語</a> · <a href="https://retro-recomp.com/zh/#video-explainer">中文</a> · <a href="https://retro-recomp.com/ru/#video-explainer">Русский</a></sub></p>

<p align="center">
  <a href="https://retro-recomp.com/#video-architecture"><img src="MEDIAS/RetroRecomp_Video_Architecture.jpg" alt="Play the video: under the hood of RetroRecomp, on the website" width="640"></a>
</p>
<p align="center"><sub><em>Under the hood, in under three minutes: how RetroRecomp is built and how it works.</em><br>Watch on the website: <a href="https://retro-recomp.com/#video-architecture">English</a> · <a href="https://retro-recomp.com/fr/#video-architecture">Français</a> · <a href="https://retro-recomp.com/de/#video-architecture">Deutsch</a> · <a href="https://retro-recomp.com/es/#video-architecture">Español</a> · <a href="https://retro-recomp.com/it/#video-architecture">Italiano</a> · <a href="https://retro-recomp.com/ja/#video-architecture">日本語</a> · <a href="https://retro-recomp.com/zh/#video-architecture">中文</a> · <a href="https://retro-recomp.com/ru/#video-architecture">Русский</a></sub></p>

<p align="center">
  <img src="MEDIAS/RetroRecomp_Collection_en.png" alt="Compiled Games filtered to the Master System, Alex Kidd in Miracle World chosen with its cover and card" width="860">
</p>
<p align="center"><sub><em>Compiled Games: your converted games, their scan level and fallback status, and the chosen game's cover and card.</em></sub></p>

<p align="center">
  <img src="MEDIAS/RetroRecomp_FrontEnd_fr.jpg" alt="The front-end in French: the Master System shelf, seven covers per row, The Addams Family chosen, with the pad's hints at the bottom" width="860">
</p>
<p align="center"><sub><em>The front-end: a wall of covers per machine, played with a gamepad or the mouse, full screen or in the window.</em></sub></p>

<p align="center">
  <img src="MEDIAS/RetroRecomp_Looks.jpg" alt="F3 looks on five converted games, each with a zoom on its pixels: curved CRT, flat sharp CRT, and the LCD screens of the Game Boy, Game Gear and Game Boy Advance" width="640">
</p>
<p align="center"><sub><em>F3 looks in every game: CRT curved or flat, and the handhelds' LCD screens (zooms on the pixels).</em></sub></p>

RetroRecomp brings several recompilers together in one application. It turns
your own game dumps into standalone Windows or Linux executables, with as much
native code as possible: no emulator to configure, no dedicated FPGA hardware.

## Play together (new in 1.9.0)

Every converted game can now be played with friends, each on their own PC. One player hosts a room from the **Multiplayer**
window, the others join with the invitation, and only the controllers travel between the PCs.

- **Local or Internet:** a room on your local network, or over the Internet with a key you send to your friends.
- **Up to four players** on the machines that had four (NES Four Score, Mega Drive Team Player, Super Nintendo and PC Engine
  multitaps, CPS boards, Nintendo 64), two on the others.
- **Rollback:** most machines do not wait for a far player's buttons; they guess them and correct themselves when they arrive.
  The PlayStation, the Nintendo 64 and the Game Boy Advance wait a frame or two instead.
- **Link cable:** two players can link their own Game Boy, Game Gear or Game Boy Advance consoles, as with a real cable.

Every PC checks that its game stays identical to the host's. Physical latency is not measured. How to host and join:
[docs/MULTIPLAYER.md](docs/MULTIPLAYER.md).

<p align="center">
  <img src="MEDIAS/RetroRecomp_Multiplayer_en.png" alt="The Multiplayer window: an Internet room for four players on NBA Jam, the seats with their checks, the invitation key and the Launch button, sample players and a documentation address" width="640">
</p>

<p align="center">
  <a href="https://retro-recomp.com/#video-multiplayer"><img src="MEDIAS/RetroRecomp_Video_Multiplayer.jpg" alt="Play the video: multiplayer in RetroRecomp, on the website" width="640"></a>
</p>
<p align="center"><sub><em>Multiplayer in RetroRecomp: a room, an invitation key, and every machine played together.</em><br>Watch on the website: <a href="https://retro-recomp.com/#video-multiplayer">English</a> · <a href="https://retro-recomp.com/fr/#video-multiplayer">Français</a> · <a href="https://retro-recomp.com/de/#video-multiplayer">Deutsch</a> · <a href="https://retro-recomp.com/es/#video-multiplayer">Español</a> · <a href="https://retro-recomp.com/it/#video-multiplayer">Italiano</a> · <a href="https://retro-recomp.com/ja/#video-multiplayer">日本語</a> · <a href="https://retro-recomp.com/zh/#video-multiplayer">中文</a> · <a href="https://retro-recomp.com/ru/#video-multiplayer">Русский</a></sub></p>

## Install in 3 steps

1. **Download.** Open the
   [latest release](https://github.com/ArthurReboulSalze/RetroRecomp/releases/latest) and take
   the file for your computer: `Retro-Recomp-<version>-windows-x64-setup.exe` on Windows,
   `retro-recomp_<version>_amd64.deb` on Debian or Ubuntu (double-click it), or
   `Retro-Recomp-<version>-linux-x86_64-install.run` on another 64-bit Linux. Windows may say
   *unknown publisher* because the installer is not signed with a paid certificate: choose
   **More info → Run anyway** (it is not a virus alert, see
   [Windows security warnings](docs/INSTALLING.md#windows-security-warnings)).
2. **Add your ROMs.** Start Retro-Recomp, drop your own ROM files, ZIPs, arcade romsets, disk
   images or whole folders on the window, and leave the console on **Automatic**. ROMs and box
   art are never included.
3. **Convert and play.** Press Convert. The first time, Retro-Recomp offers to install the build
   tools it needs; accept. Your games appear in one folder per console under **Games**, beside
   the application, and in the **Compiled Games** window.

<p align="center">
  <img src="MEDIAS/RetroRecomp_Converter_en.png" alt="The converter's window: the toolbar with Front-end and Multiplayer in the middle, a queue of eleven games from seven machines, and the Convert button" width="860">
</p>
<p align="center"><sub><em>The converter: drop your games, press Convert. Front-end and Multiplayer are in the middle of the toolbar.</em></sub></p>

**Linux got particular care.** The converter recognises Debian and Ubuntu, Fedora and its relatives (RHEL, Rocky, Alma) and
image-based systems such as Bazzite, and checks or names the build packages each one needs. Release 1.11.0 passed the full
test suite, graphical tests included, on Debian 13 and Fedora 45 (in WSL), with real conversions, and its window was opened
by hand on Debian, Fedora and Ubuntu 26.04 ([LINUX.md](docs/LINUX.md)).

The full guide, with portable downloads, updates and uninstalling, is
[docs/INSTALLING.md](docs/INSTALLING.md); the keys of every game are in
[docs/CONTROLS.md](docs/CONTROLS.md).

## Console support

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
| [Konami 68000](docs/KONAMI.md) | experimental (developer-only) | `███░░` 66 % | Advanced rollback | not measured |
| [Konami GX400](docs/KONAMI_GX400.md) | experimental (developer-only) | `███░░` 63 % | Advanced rollback | not measured |
| [Mega-CD](docs/MEGACD.md) | experimental (developer-only) | `███░░` 50 % | not offered | not measured |
| [Philips CD-i](docs/CDI.md) | experimental (developer-only) | `███░░` 56 % | Advanced rollback | not measured |
| [Sega 32X](docs/SEGA_32X.md) | experimental (developer-only) | `█░░░░` 28 % | not offered | not measured |
| [Sega System 16](docs/SEGA_SYSTEM16.md) | experimental (developer-only) | `██░░░` 47 % | Advanced rollback | not measured |
| [Sega System 18](docs/SEGA_SYSTEM16.md) | experimental (developer-only) | `██░░░` 47 % | Advanced rollback | not measured |
| [Sega System 24](docs/SEGA_SYSTEM24.md) | experimental (developer-only) | `██░░░` 47 % | Advanced rollback | not measured |
| [Sega System 32](docs/SYSTEM32.md) | experimental (developer-only) | `███░░` 63 % | Advanced rollback | not measured |
| [Sega X Board](docs/SEGA_XBOARD.md) | experimental (developer-only) | `███░░` 50 % | Advanced rollback | not measured |
| [Sega Y Board](docs/SEGA_YBOARD.md) | experimental (developer-only) | `███░░` 50 % | Advanced rollback | not measured |
| **[Adventure (ScummVM)](docs/SCUMMVM.md)** | supported | outside this list: emulated, 0 % native code | not offered | not measured |
| [Sega Multi 32](docs/ROADMAP.md#next-machines-order-of-1-december-2026) | in progress | not started | — | — |
| [Sega Saturn](docs/ROADMAP.md#next-machines-order-of-1-december-2026) | in progress | not started | — | — |

\* The PlayStation, the Nintendo 64, the Atari ST and the two Amigas are not fully recompiled systems: each game runs on a complete emulator core inside its executable, with native code for the main CPU only, so their native share is not comparable with the other machines' ([how to read it](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core); detail on each machine's page).

**Multiplayer**: every machine but the ScummVM adventures plays with friends on a local network or over the Internet ([MULTIPLAYER.md](docs/MULTIPLAYER.md)). Advanced: the game does not wait for the other players' buttons, it predicts them and corrects itself when they arrive, so a far player does not slow it down. Standard: the game waits one or two frames for every player's buttons.

**In progress**: a machine being worked on since 2 December 2026, in the order of the [roadmap](docs/ROADMAP.md#next-machines-order-of-1-december-2026). It is not a machine of the
converter yet and nothing of it can be converted; no date is promised.

**Qualification**, approximate: the share of the gates that apply to a machine that are met (half a point for a
partial one), drawn from the matrix of [QUALIFICATION.md](docs/QUALIFICATION.md#progress-through-the-qualification-list). It is not a quality score, it mixes none of the five
measures, and it never decides a status: leaving the experimental status is the owner's own decision.

**CPU per frame**: the host's computing time for one frame of a game in solo on the reference PC ([PERFORMANCE.md](docs/PERFORMANCE.md#the-figures)), not latency. « Win » is Windows 11, « Linux » is WSL2 on the same PC. In parentheses, the change from the previous version measured; a minus sign means faster. A 60 Hz frame lasts 16.7 ms, and other PCs differ.

<!-- qualification-gauges:end -->

**Adventure (ScummVM)** is a category of its own, supported since 1.7.1: point-and-click adventure games run in ScummVM, emulated
(0 % native code, by design), each packed with its own files into one executable with its saves in `datas/`
([how it works and what supported means here](docs/SCUMMVM.md)). It is not part of the qualification matrix of the recompiled consoles.

The Capcom CPS-1 line includes its 18 QSound boards (CPS-1.5). Some machines need files you supply yourself: the Neo Geo
and the Game Boy Advance (their BIOS), the Sharp X68000 (its IPL and font ROM), and the QSound boards and the Capcom CPS-2 (their DSP ROM, and for the
CPS-2 the key file of the romset). The Atari ST (a TOS), the PlayStation (a BIOS) and the MSX, MSX2 and MSX2+ cartridges (an MSX, MSX2 or MSX2+ BIOS) take your own as an option and have a free fallback; MSX2+ disks need your own MSX2+ BIOS and disk ROM. The Commodore Amiga takes your own Kickstart image, needed only by the installs that ask for one. What each machine converts, its options
and its limits are on its page.

### Status

With 1.11.0, Retro-Recomp reaches the goals set for this stage of the project: its 26 machines are supported, each with multiplayer (the ScummVM adventures stay a category of their own). Eight more machines are in progress since 2 December 2026, in the order of the [roadmap](docs/ROADMAP.md#next-machines-order-of-1-december-2026), from the Sega System 16 to the Saturn. It is the version to convert a whole collection with; the next versions should mainly bring fixes from players' reports. Earlier versions are described in the [release notes](docs/RELEASE_NOTES.md), and ideas for later in the [roadmap](docs/ROADMAP.md).

Compatibility depends on the game and the revision; there is no fixed game list. See the
[compatibility guide](docs/COMPATIBILITY.md). Interpreter fallback is always reported: native
code, CPU fidelity, hardware fidelity, gameplay validation and physical latency are separate
measures, and native execution alone guarantees neither complete compatibility nor zero latency.

**New in 1.12.1.** Big batches say where the shared paths stand while they prepare, with counts, and keep other players' paths one file per game: 1,300 Super Nintendo games take all their paths at a 315 MB memory peak instead of 1.1 to 1.7 GB. Every 1.12.0 export takes the quick upgrade once ([release notes](docs/RELEASE_NOTES.md), [UPGRADES.md](docs/UPGRADES.md#exports-of-1120-in-1121)).

**New in 1.12.0.** A compiled-code cache makes a game's next conversion or upgrade faster (Sonic 2 118 → 84 s, R4 on the PlayStation 220 → 159 s, Zelda: A Link to the Past 157 → 119 s, the same executable byte for byte); the PC Engine and PC Engine CD draw a frame up to 23 % cheaper; a change to one machine now moves only its own games; the X68000 takes the quick upgrade; the mouse cursor hides while playing ([release notes](docs/RELEASE_NOTES.md)).

**New in 1.11.2.** Reconvert from the front-end no longer locks the converter, and a small ring in the front-end shows the recompilations running. Games made by 1.11.1 are compatible as they are ([release notes](docs/RELEASE_NOTES.md)).

**New in 1.11.1.** A fix release: PlayStation and PC Engine CD games converted by 1.11.0 start again, four Game Boy Advance games reported by players now convert (an interrupt was taken one instruction late; the fix was offered upstream), the Mega Drive recognises more cartridges, the PlayStation and the Nintendo 64 get looks made for 3D pictures, the queue sorts by any column, and covers apply to disc games ([release notes](docs/RELEASE_NOTES.md), [UPGRADES.md](docs/UPGRADES.md#exports-of-1110-in-1111)).

**New in 1.11.0.** **Faster conversions:** a conversion now uses the whole PC, so Sonic 2 (Mega Drive) converts in 143 s instead of 228 s (−37 %) and Mega Man X2 (Super Nintendo) in 209 s instead of 285 s (−27 %), with the same generated code (each measured once on a quiet PC); a batch of 4 large games takes 16 % less time. **A complete command line** (`games`, `play`, `covers`, `sync`, `profile`, `doctor`, with `--json` answers and documented exit codes) drives Retro-Recomp without its window, from scripts or an AI assistant ([COMMAND_LINE.md](docs/COMMAND_LINE.md)). Light guns aim with the pad as well as the mouse and play in multiplayer, with the Justifier on the Super Nintendo and the Mega Drive and the GunCon on the PlayStation. A game can resume its last session and keep custom settings of its own. The window gains ten colour themes and smooth pictograms, the front-end a fitted Actions menu, and conversions share the whole PC instead of a fixed eight at once. New engine versions for the PC Engine, the Amiga, the Atari ST and the PlayStation, and Linux was tested in WSL on Debian 13 and Fedora 45 ([release notes](docs/RELEASE_NOTES.md)). Every export of 1.10.0 is rebuilt once ([UPGRADES.md](docs/UPGRADES.md#exports-of-1100-in-1110)).

## Community

Questions, help and news: join the [RetroRecomp Discord server](https://discord.gg/VZeJYfNZgz). Bugs go to [GitHub issues](https://github.com/ArthurReboulSalze/RetroRecomp/issues) or the converter's **Report a problem** button ([CONTRIBUTING.md](CONTRIBUTING.md#reports-and-roms)).

## Learn more

How it works, what each machine does and how the project is run: start from the
[documentation index](docs/INDEX.md). The windows of the converter are in the
[screenshots](docs/SCREENSHOTS.md), each release's changes in the
[release notes](docs/RELEASE_NOTES.md), and the machines planned next in the
[roadmap](docs/ROADMAP.md).

## For developers

- [docs/BUILDING.md](docs/BUILDING.md): build and run from source, and the dependencies.
- [CONTRIBUTING.md](CONTRIBUTING.md): how to propose a change.
- [docs/COMMAND_LINE.md](docs/COMMAND_LINE.md): every command, exit code and JSON answer of the command line, and how to drive Retro-Recomp with an AI assistant.
- [docs/AGENTS_GUIDE.md](docs/AGENTS_GUIDE.md): the repository map, the checks that need no ROM and the pitfalls, for coding agents and people alike.
- [docs/STANDARDS.md](docs/STANDARDS.md): the rules every change follows.

## Credits and licence

Created and integrated by [Arthur Reboul Salze](https://github.com/ArthurReboulSalze).
The app's **Credits** page links the independent projects behind each console.

Original RetroRecomp contributions use the [MIT license](LICENSE). Imported
components retain their own terms, including noncommercial restrictions;
MIT does not override them. See [third-party notices](THIRD_PARTY_NOTICES.md).
Notices are embedded in the converter; the matching
[UPX source archive](licenses/upx-5.3.0-src.tar.xz) is available in this repository.
