<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="MEDIAS/RetroRecomp_header_dark.png?v=933d8724e339">
    <img src="MEDIAS/RetroRecomp_header_light.png?v=68deebe9ce81" alt="RetroRecomp: rediscover your games" width="720">
  </picture>
</h1>
<p align="center"><strong>Static recompiler for 33 retro machines. Native Windows &amp; Linux games, a gamepad front-end, and rollback multiplayer for up to 4 players.</strong></p>
<p align="center"><em>Less emulation. No FPGA. As native as possible.</em></p>

<p align="center">
  <img src="https://img.shields.io/badge/release-1.20.0-d4a737" alt="Release version 1.20.0">
  <img src="https://img.shields.io/badge/recompiled_machines-33-626262" alt="33 statically recompiled machines">
  <a href="#multiplayer"><img src="https://img.shields.io/badge/multiplayer-rollback_%C2%B7_up_to_4_players_%C2%B7_LAN_%26_Internet-2ea44f" alt="Multiplayer: rollback, up to 4 players, on the local network or over the Internet"></a>
  <img src="https://img.shields.io/badge/platforms-Windows_x64_%7C_Linux_x86--64_%7C_Android_ARM64_(beta)-343434" alt="Windows x64, Linux x86-64, and Android on ARM64 (beta)">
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

<p align="center"><sub><a href="CONTRIBUTING.md#what-happens-to-your-pull-request">Contributions are welcome</a> · AI agents and coding assistants: start with <a href="docs/AGENTS_GUIDE.md">AGENTS_GUIDE</a> and <a href="docs/COMMAND_LINE.md#driving-retro-recomp-with-an-ai-agent">COMMAND_LINE</a></sub></p>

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

## What it does

You drop your ROMs, arcade romsets or disc images on the window and press Convert. Each game becomes a program that
starts by itself. There is no emulator to set up and no FPGA to buy.

On most machines, RetroRecomp [translates the game's own code to C](docs/ARCHITECTURE.md#offline-conversion) and compiles it on your PC. Code it hasn't seen
runs in an [interpreter](docs/ARCHITECTURE.md#runtime-and-fallback), and the game's report counts it. A few machines keep a complete emulator core inside the
game, with native code for the main CPU only. They have an asterisk in the
[table](#machines) ([how they work](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core)).

Games share the same [menus](docs/CONTROLS.md#f2-settings-pages), with quick saves and
[CRT or LCD looks](docs/VIDEO.md#crt-and-lcd-looks). You can also play from a
[wall of covers](docs/COMPILED_GAMES.md#front-end-180) with a gamepad.

<table>
<tr>
<td width="50%" valign="top"><a href="MEDIAS/RetroRecomp_Converter_en.png"><img src="MEDIAS/RetroRecomp_Converter_en.png" alt="The converter's window in its Modern style: a bar at the left with the pages, the Convert all button and the progress, a queue of twelve games from twelve machines, four of them converting, and the log"></a><br><b>The converter</b><br><sub>Drop your games, press Convert: one queue for every machine.</sub></td>
<td width="50%" valign="top"><a href="MEDIAS/RetroRecomp_Collection_en.png"><img src="MEDIAS/RetroRecomp_Collection_en.png" alt="Compiled Games in the Modern style: the machines in the bar at the left, games from many machines with their core, scan level and conversion, Blazing Star chosen with its cover and card"></a><br><b>Compiled Games</b><br><sub>Your games, their covers, and how each one was made.</sub></td>
</tr>
<tr>
<td width="50%" valign="top"><a href="MEDIAS/RetroRecomp_FrontEnd_fr.jpg"><img src="MEDIAS/RetroRecomp_FrontEnd_fr.jpg" alt="The front-end in French: the Master System shelf, seven covers per row, The Addams Family chosen, the switch between the list and the front-end at the top, the pad's hints at the bottom"></a><br><b>The front-end</b><br><sub>A wall of covers per machine, made for a gamepad.</sub></td>
<td width="50%" valign="top"><a href="MEDIAS/RetroRecomp_Multiplayer_en.png"><img src="MEDIAS/RetroRecomp_Multiplayer_en.png" alt="The Multiplayer page in the Modern style, its pane under the list of games: an Internet room for four players on NBA Jam, the seats with their checks, the invitation key and the Launch button, sample players and a documentation address"></a><br><b>Multiplayer</b><br><sub>A room, an invitation, up to four players.</sub></td>
</tr>
</table>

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
   No game and no box art comes with RetroRecomp.
3. **Press Convert.** The first time, it offers to install the build tools it needs. Say yes. Your games land in
   **Games**, one folder per machine.

Some machines need a file of your own, such as a BIOS: [the list](docs/INSTALLING.md#files-some-machines-need-from-you).
More help: [your first game](docs/INSTALLING.md#your-first-game), [Linux](docs/INSTALLING.md#linux-x86-64), [keys](docs/CONTROLS.md#keys-of-every-game).

<a id="console-support"></a>

## Machines

33 machines are statically recompiled, eight more are supported on an emulator core (the asterisk: native code for their main CPU),
and Adventure (ScummVM) comes beside them: point-and-click games, emulated, [a category of its own](docs/SCUMMVM.md).
So do the LCD handhelds (Game & Watch), emulated too: each game is its little console, in a window of its shape ([what it is](docs/GAME_AND_WATCH.md)).
On Linux they were tried on hidden screens only, not yet on a real desktop.
Each name opens the machine's page: what it takes, and its limits. The table also has [a page of its own](docs/MACHINES.md).
See too [what each version brought](docs/RELEASE_NOTES.md) and [what is planned](docs/ROADMAP.md#next-machines-order-of-1-december-2026).

<!-- qualification-gauges:begin (written by tools/qualification_gauges.py from docs/QUALIFICATION.md: edit the matrix there, not this block) -->

### Home consoles

<table>
<tr><th width="196" align="left">Machine</th><th width="112" align="left">Status</th><th width="148" align="left">Qualification</th><th width="200" align="left">Multiplayer</th><th width="98" align="right">Windows</th><th width="84" align="right">Linux</th></tr>
<tr><td><a href="docs/AMIGA_CD32.md">Amiga CD32</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-75.svg" alt="">&nbsp;&nbsp;<b>75&nbsp;%</b></td><td>–</td><td align="right">2.02&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/COLECOVISION.md">ColecoVision</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-96.svg" alt="">&nbsp;&nbsp;<b>96&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.33&nbsp;ms</td><td align="right">0.31&nbsp;ms</td></tr>
<tr><td><a href="docs/AMIGA_CDTV.md">Commodore CDTV</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-72.svg" alt="">&nbsp;&nbsp;<b>72&nbsp;%</b></td><td>–</td><td align="right">1.42&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/MASTER_SYSTEM.md">Master System</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.28&nbsp;ms</td><td align="right">0.31&nbsp;ms</td></tr>
<tr><td><a href="docs/MEGADRIVE.md">Mega Drive</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.72&nbsp;ms</td><td align="right">1.58&nbsp;ms</td></tr>
<tr><td><a href="docs/MEGACD.md">Mega-CD</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-91.svg" alt="">&nbsp;&nbsp;<b>91&nbsp;%</b></td><td><img src="MEDIAS/table/standard.svg" alt="">&nbsp;Standard</td><td align="right">4.59&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/NINTENDO_64.md">Nintendo 64</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-90.svg" alt="">&nbsp;&nbsp;<b>90&nbsp;%</b></td><td><img src="MEDIAS/table/standard.svg" alt="">&nbsp;Standard</td><td align="right">3.39&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/NES.md">Nintendo NES</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-91.svg" alt="">&nbsp;&nbsp;<b>91&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.27&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/PC_ENGINE.md">PC Engine / TurboGrafx-16</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-94.svg" alt="">&nbsp;&nbsp;<b>94&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">3.13&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/PC_ENGINE_CD.md">PC Engine CD / TurboGrafx-CD</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-93.svg" alt="">&nbsp;&nbsp;<b>93&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">4.63&nbsp;ms</td><td align="right">5.32&nbsp;ms</td></tr>
<tr><td><a href="docs/CDI.md">Philips CD-i</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">2.93&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SEGA_32X.md">Sega 32X</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-93.svg" alt="">&nbsp;&nbsp;<b>93&nbsp;%</b></td><td><img src="MEDIAS/table/standard.svg" alt="">&nbsp;Standard</td><td align="right">2.45&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SG1000.md">SG-1000</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-96.svg" alt="">&nbsp;&nbsp;<b>96&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.37&nbsp;ms</td><td align="right">0.35&nbsp;ms</td></tr>
<tr><td><a href="docs/PLAYSTATION.md">Sony PlayStation</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-94.svg" alt="">&nbsp;&nbsp;<b>94&nbsp;%</b></td><td><img src="MEDIAS/table/standard.svg" alt="">&nbsp;Standard</td><td align="right">3.44&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SNES.md">Super Nintendo</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-94.svg" alt="">&nbsp;&nbsp;<b>94&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">3.96&nbsp;ms</td><td align="right">4.70&nbsp;ms</td></tr>
<tr><td><a href="docs/SEGA_SATURN.md">Sega Saturn</a></td><td><img src="MEDIAS/table/experimental.svg" alt="experimental"></td><td>to come</td><td><img src="MEDIAS/table/standard.svg" alt="">&nbsp;Standard</td><td align="right">9.06&nbsp;ms</td><td align="right">–</td></tr>
</table>

### Handhelds

<table>
<tr><th width="196" align="left">Machine</th><th width="112" align="left">Status</th><th width="148" align="left">Qualification</th><th width="200" align="left">Multiplayer</th><th width="98" align="right">Windows</th><th width="84" align="right">Linux</th></tr>
<tr><td><a href="docs/GAME_BOY.md">Game Boy</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced + link&nbsp;cable</td><td align="right">0.22&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/GAME_BOY_ADVANCE.md">Game Boy Advance</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-91.svg" alt="">&nbsp;&nbsp;<b>91&nbsp;%</b></td><td><img src="MEDIAS/table/standard.svg" alt="">&nbsp;Standard + link&nbsp;cable</td><td align="right">1.50&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/GAME_BOY_COLOR.md">Game Boy Color</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-94.svg" alt="">&nbsp;&nbsp;<b>94&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced + link&nbsp;cable</td><td align="right">1.07&nbsp;ms</td><td align="right">0.92&nbsp;ms</td></tr>
<tr><td><a href="docs/GAME_GEAR.md">Game Gear</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-93.svg" alt="">&nbsp;&nbsp;<b>93&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced + link&nbsp;cable</td><td align="right">0.34&nbsp;ms</td><td align="right">–</td></tr>
</table>

### Arcade

<table>
<tr><th width="196" align="left">Machine</th><th width="112" align="left">Status</th><th width="148" align="left">Qualification</th><th width="200" align="left">Multiplayer</th><th width="98" align="right">Windows</th><th width="84" align="right">Linux</th></tr>
<tr><td><a href="docs/CPS1.md">Capcom CPS-1</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.98&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/CPS2.md">Capcom CPS-2</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-94.svg" alt="">&nbsp;&nbsp;<b>94&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.16&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/KONAMI.md">Konami 68000</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.57&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/KONAMI_GX400.md">Konami GX400</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-96.svg" alt="">&nbsp;&nbsp;<b>96&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.43&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/MITCHELL.md">Mitchell</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-93.svg" alt="">&nbsp;&nbsp;<b>93&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">–</td><td align="right">–</td></tr>
<tr><td><a href="docs/NEOGEO.md">Neo Geo</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-94.svg" alt="">&nbsp;&nbsp;<b>94&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">2.90&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SEGA_SYSTEM16.md">Sega System 16</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-93.svg" alt="">&nbsp;&nbsp;<b>93&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.70&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SEGA_SYSTEM16.md">Sega System 18</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.75&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SEGA_SYSTEM24.md">Sega System 24</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">2.41&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SYSTEM32.md">Sega System 32</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-93.svg" alt="">&nbsp;&nbsp;<b>93&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">2.15&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SEGA_XBOARD.md">Sega X Board</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">2.88&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/SEGA_YBOARD.md">Sega Y Board</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">3.87&nbsp;ms</td><td align="right">–</td></tr>
</table>

### Computers

<table>
<tr><th width="196" align="left">Machine</th><th width="112" align="left">Status</th><th width="148" align="left">Qualification</th><th width="200" align="left">Multiplayer</th><th width="98" align="right">Windows</th><th width="84" align="right">Linux</th></tr>
<tr><td><a href="docs/AMSTRAD_CPC.md">Amstrad CPC</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.86&nbsp;ms</td><td align="right">0.83&nbsp;ms</td></tr>
<tr><td><a href="docs/ATARI_ST.md">Atari ST</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-97.svg" alt="">&nbsp;&nbsp;<b>97&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.05&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/COMMODORE_64.md">Commodore 64</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-90.svg" alt="">&nbsp;&nbsp;<b>90&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">–</td><td align="right">–</td></tr>
<tr><td><a href="docs/AMIGA.md">Commodore Amiga</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-91.svg" alt="">&nbsp;&nbsp;<b>91&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.95&nbsp;ms</td><td align="right">1.07&nbsp;ms</td></tr>
<tr><td><a href="docs/AMIGA.md">Commodore Amiga 1200</a>&nbsp;*</td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-84.svg" alt="">&nbsp;&nbsp;<b>84&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">1.99&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/MSX.md">MSX</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-93.svg" alt="">&nbsp;&nbsp;<b>93&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.29&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/MSX.md">MSX2</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-90.svg" alt="">&nbsp;&nbsp;<b>90&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.40&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/MSX.md">MSX2+</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-91.svg" alt="">&nbsp;&nbsp;<b>91&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.52&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/X68000.md">Sharp X68000</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-91.svg" alt="">&nbsp;&nbsp;<b>91&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.96&nbsp;ms</td><td align="right">–</td></tr>
<tr><td><a href="docs/ZX_SPECTRUM.md">ZX Spectrum</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td><img src="MEDIAS/table/bar-96.svg" alt="">&nbsp;&nbsp;<b>96&nbsp;%</b></td><td><img src="MEDIAS/table/advanced.svg" alt="">&nbsp;Advanced</td><td align="right">0.44&nbsp;ms</td><td align="right">0.40&nbsp;ms</td></tr>
</table>

### Emulated

<table>
<tr><th width="196" align="left">Machine</th><th width="112" align="left">Status</th><th width="148" align="left">Qualification</th><th width="200" align="left">Multiplayer</th><th width="98" align="right">Windows</th><th width="84" align="right">Linux</th></tr>
<tr><td><a href="docs/SCUMMVM.md">Adventure (ScummVM)</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td>emulated, 0&nbsp;% native&nbsp;code</td><td>–</td><td align="right">–</td><td align="right">–</td></tr>
<tr><td><a href="docs/GAME_AND_WATCH.md">LCD handhelds (Game &amp; Watch)</a></td><td><img src="MEDIAS/table/supported.svg" alt="supported"></td><td>emulated, 0&nbsp;% native&nbsp;code</td><td>–</td><td align="right">–</td><td align="right">–</td></tr>
</table>

\* Runs on a complete emulator core, with native code for the main CPU only: it is not fully recompiled, and its native share is not comparable with the others' ([how to read it](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core)). On the Commodore 64 the disk drive's processor is native too. On the Amiga 500 and 1200, a new game gets RR-Chips: our own chips in the place of that core's. On the PlayStation, PSXRecomp (by mstan), an experimental choice on Windows, translates the game's program ahead of time.

**Qualification**: how much of our own checklist is met; not a quality score. **Multiplayer**: Advanced predicts and corrects, Standard waits for every player's buttons. **Windows, Linux**: computing time for one frame, out of 16.7 ms at 60 Hz; not latency. [All the details, on the page of the table](docs/MACHINES.md#how-to-read-it).

<!-- qualification-gauges:end -->

There is no fixed game list. What works depends on the game and its revision: see
[each machine's page](docs/INDEX.md#machines) and the [games that fail](docs/KNOWN_FAILURES.md#the-list).

We keep five measures apart: native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency.
One says nothing about the others
([what each one proves](docs/COMPATIBILITY.md#separate-validation-areas)). A game with a lot of native code can still have bugs, and physical latency has
not been measured.

<a id="play-together-new-in-190"></a>

## Multiplayer

Play with friends on every supported machine except ScummVM, the LCD handhelds, the Amiga CD32 and the Commodore CDTV. One player hosts a room, the others join with an invitation, on a local network or over the Internet.
[Up to four players](docs/MULTIPLAYER.md#machines) on the machines that had four, two on the others. The Game Boy, Game Boy Color, Game Gear and Game Boy Advance have their link cable.
Only the controllers travel between the PCs. [How to host and join](docs/MULTIPLAYER.md#hosting-and-joining).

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
To read whole: [how it works](docs/ARCHITECTURE.md), [build from source](docs/BUILDING.md), [contribute](CONTRIBUTING.md), [the project's rules](docs/STANDARDS.md).

## Community

Come and talk on [Discord](https://discord.gg/VZeJYfNZgz). Found a bug? Use **Report a problem** in the converter or open a
[GitHub issue](https://github.com/ArthurReboulSalze/RetroRecomp/issues) ([how to report](CONTRIBUTING.md#reports-and-roms)). Never attach a ROM.

## Credits and licence

Created and integrated by [Arthur Reboul Salze](https://github.com/ArthurReboulSalze). The Master System and Game Gear
engine is [mstan/smsggrecomp](https://github.com/mstan/smsggrecomp). The app's **Credits** page links the independent
projects behind each machine.

Original RetroRecomp contributions use the [MIT license](LICENSE). Imported
components retain their own terms, including noncommercial restrictions;
MIT does not override them. See the [components and their terms](THIRD_PARTY_NOTICES.md#components-terms-and-notices).
Notices are embedded in the converter; the matching
[UPX source archive](licenses/upx-5.3.1-src.tar.xz) is available in this repository.
