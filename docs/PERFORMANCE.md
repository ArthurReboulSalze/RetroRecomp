# Performance: CPU time per frame

This page gives, for each machine, the **CPU time per frame**: how long the PC's processor takes to compute one frame
of a converted game, on the player's path. It is the host's cost of running the game. It is **not latency** and not
response time: it says nothing about how long a button takes to reach the picture, which is not measured. It is also
none of the other measures: native code, CPU fidelity, hardware fidelity and gameplay validation are on each machine's
page and in [QUALIFICATION.md](QUALIFICATION.md).

The [table of the machines](MACHINES.md), in the README too, shows these figures in its « Windows » and « Linux » columns, written by
`tools/qualification_gauges.py` from the table below: the newest figure on each system, a dash for a machine without a row. The change from
one version to the next is read here, between figures timed the same day. The older release-to-release comparisons are in
[RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md).

## How to read a figure

A game shown at 60 frames a second has **16.7 ms** for each frame (20 ms at 50 Hz). A figure of 2 ms means the processor
needs about an eighth of that frame to compute it; the rest of the frame it waits. The figures come from **one PC**:
another processor, another operating system or another load gives other numbers. A small figure is not a faster
reaction to a button, and a large one under 16.7 ms does not make the game slower.

## The method

- **The PC.** A Windows 11 desktop with an AMD Ryzen 9 3900X (12 cores, 24 threads, 3.8 GHz) and 64 GB of RAM, kept quiet
  during the timed pass (no conversion or test running), the game's process pinned to one core at high priority.
- **The path.** The game is the delivered executable, started with no argument, as a player starts it, alone (no
  multiplayer session), in a hidden-window test run of 240 frames: SDL's dummy video and sound drivers, so no window, no
  sound device and the software renderer. There is no scripted input: the boot and the attract mode.
- **The figure.** The shell's own timing report gives the work of each frame: the machine's frame and its delivery, the
  sound queue and the drawing. Frame pacing and the wait for room in the sound queue are left out, since they are waiting,
  not work. The figure also leaves out putting the picture on screen (the present), which depends on the graphics driver
  more than on the machine: a player's window uses Direct3D on Windows and OpenGL on Linux, and on this PC a real
  Direct3D 11 window of a Master System game spent about 0.4 ms of each frame in it (one measurement); the test run's
  software renderer spends about as much. It comes on top of the figure, whatever the machine. The drawing that the figure keeps (preparing the picture for
  the screen) is 0.01-0.2 ms per frame in the test run; a real Direct3D 11 window spends somewhat more on it (0.13 ms
  against 0.02 ms for that Master System game), as the picture's upload goes to the graphics card. Since 1.9.0 a Game
  Gear game uploads only its visible 160 × 144 picture: in a real Direct3D 11 window this made Sonic the Hedgehog's
  drawing 3.7 % cheaper and its whole figure 2.6 % cheaper (0.777 to 0.756 ms, three runs on each side, 21 November
  2026), with the same picture. Each run gives the work per frame; the table gives the median of the timed runs (three to
  nine, as each row says), after one warm-up run that is dropped.
- **Linux** figures are measured in **WSL2** on the same PC, with the same method. WSL2 is a light virtual machine: its CPU
  figures are close to a native Linux's on that processor, not identical, and they are not a measure of another Linux PC.
- **The spread** is (max − min) / median of the runs, in percent: how much the runs disagree.
- **The change** in the README is (this median − the previous version's median) / the previous version's median, rounded to
  the percent, for the same machine, game (and BIOS) and system, and only when both were timed the same day: two days differ by more
  than most versions do. A change within the spread of either version is noise.
- **The version** is the converter's that built the game, with its commit when it was not a published release; the date
  is the day of the timed pass.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## The figures

| Machine id | Machine | System | Game | Median ms per frame | Spread | Runs x frames | Version | Date |
|---|---|---|---|---|---|---|---|---|
| sms | Master System | Windows | Sonic The Hedgehog | 0.4363 | 2.1 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| sms | Master System | Windows | Sonic The Hedgehog | 0.4432 | 7.7 % | 3 x 240 | 1.9.0 (main d8dba7b2) | 2026-11-20 |
| sms | Master System | Linux | Sonic The Hedgehog | 0.3841 | 5.0 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-21 |
| sms | Master System | Windows | Sonic The Hedgehog | 0.3267 | 6.4 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| sms | Master System | Windows | Sonic The Hedgehog | 0.3138 | 3.6 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| sms | Master System | Linux | Sonic The Hedgehog | 0.3073 | 3.7 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| sms | Master System | Linux | Sonic The Hedgehog | 0.3100 | 1.3 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| sms | Master System | Windows | Sonic The Hedgehog | 0.3368 | 2.1 % | 3 x 240 | 1.12.1 | 2026-12-14 |
| sms | Master System | Windows | Sonic The Hedgehog | 0.2931 | 7.4 % | 3 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| sms | Master System | Windows | Sonic The Hedgehog | 0.2863 | 4.1 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| sms | Master System | Windows | Sonic The Hedgehog | 0.2828 | 6.7 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| gg | Game Gear | Windows | Sonic The Hedgehog | 0.4934 | 3.7 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| gg | Game Gear | Windows | Sonic The Hedgehog | 0.5004 | 0.7 % | 3 x 240 | 1.9.0 (main d8dba7b2) | 2026-11-20 |
| gg | Game Gear | Windows | Sonic The Hedgehog | 0.3701 | 2.5 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| gg | Game Gear | Windows | Sonic The Hedgehog | 0.3689 | 1.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| gg | Game Gear | Windows | Sonic The Hedgehog | 0.3841 | 0.2 % | 3 x 240 | 1.12.1 | 2026-12-14 |
| gg | Game Gear | Windows | Sonic The Hedgehog | 0.3429 | 1.1 % | 3 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| gb | Game Boy | Windows | Super Mario Land | 0.2569 | 6.1 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| gb | Game Boy | Windows | Super Mario Land | 0.2569 | 7.5 % | 3 x 240 | 1.9.0 (main d8dba7b2) | 2026-11-20 |
| gb | Game Boy | Windows | Super Mario Land | 0.2375 | 2.9 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| gb | Game Boy | Windows | Super Mario Land | 0.2365 | 0.5 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| gb | Game Boy | Windows | Super Mario Land | 0.2492 | 0.6 % | 3 x 240 | 1.12.1 | 2026-12-14 |
| gb | Game Boy | Windows | Super Mario Land | 0.2550 | 2.7 % | 3 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| gb | Game Boy | Windows | Super Mario Land | 0.2373 | 4.3 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| gb | Game Boy | Windows | Super Mario Land | 0.2160 | 4.4 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| nes | NES | Windows | Metroid | 2.5531 | 4.5 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| nes | NES | Windows | Metroid | 2.5119 | 2.2 % | 3 x 240 | 1.9.0 (main d8dba7b2) | 2026-11-20 |
| nes | NES | Windows | Metroid | 1.7354 | 0.6 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| nes | NES | Windows | Metroid | 1.6800 | 1.5 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| nes | NES | Windows | Metroid | 1.7313 | 8.9 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| nes | NES | Windows | Metroid | 1.3193 | 7.6 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| nes | NES | Windows | Metroid | 1.2913 | 1.9 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| nes | NES | Windows | Metroid | 1.2681 | 2.4 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.7129 | 1.9 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.7357 | 0.2 % | 3 x 240 | 1.9.0 (main d8dba7b2) | 2026-11-20 |
| md | Mega Drive | Linux | Sonic The Hedgehog 2 | 1.6514 | 2.2 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-21 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.6584 | 1.9 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.6576 | 0.7 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| md | Mega Drive | Linux | Sonic The Hedgehog 2 | 1.6014 | 0.5 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| md | Mega Drive | Linux | Sonic The Hedgehog 2 | 1.5753 | 2.6 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.7306 | 1.2 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.7712 | 2.3 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.7306 | 1.0 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| md | Mega Drive | Windows | Sonic The Hedgehog 2 | 1.7162 | 1.4 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| pce | PC Engine | Windows | Blazing Lazers | 5.2165 | 2.0 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| pce | PC Engine | Windows | Blazing Lazers | 5.2231 | 0.6 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| pce | PC Engine | Windows | Blazing Lazers | 3.6844 | 0.6 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| pce | PC Engine | Windows | Blazing Lazers | 3.7108 | 1.9 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| pce | PC Engine | Windows | Blazing Lazers | 3.3079 | 1.3 % | 3 x 240 | 1.12.0 (main b28d7d93) | 2026-12-01 |
| pce | PC Engine | Windows | Blazing Lazers | 3.2654 | 1.5 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| pce | PC Engine | Windows | Blazing Lazers | 3.1617 | 1.9 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| pce | PC Engine | Windows | Blazing Lazers | 3.2130 | 0.9 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| pce | PC Engine | Windows | Blazing Lazers | 3.1350 | 1.7 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| snes | Super Nintendo | Windows | Mega Man X2 | 4.2649 | 2.8 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| snes | Super Nintendo | Windows | Mega Man X2 | 4.2113 | 0.5 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| snes | Super Nintendo | Linux | Mega Man X2 | 4.5580 | 2.1 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-21 |
| snes | Super Nintendo | Windows | Mega Man X2 | 3.9609 | 0.4 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| snes | Super Nintendo | Windows | Mega Man X2 | 3.9752 | 2.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| snes | Super Nintendo | Linux | Mega Man X2 | 4.7111 | 1.0 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| snes | Super Nintendo | Linux | Mega Man X2 | 4.7038 | 0.9 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| snes | Super Nintendo | Windows | Mega Man X2 | 4.0130 | 0.8 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| snes | Super Nintendo | Windows | Mega Man X2 | 4.0757 | 1.5 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| snes | Super Nintendo | Windows | Mega Man X2 | 3.9806 | 1.7 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| snes | Super Nintendo | Windows | Mega Man X2 | 3.9632 | 0.6 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| ng | Neo Geo | Windows | Puzzle De Pon! | 3.0899 | 0.6 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| ng | Neo Geo | Windows | Puzzle De Pon! | 3.1988 | 0.9 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| ng | Neo Geo | Windows | Puzzle De Pon! | 2.9226 | 3.7 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| ng | Neo Geo | Windows | Puzzle De Pon! | 3.0019 | 1.6 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| ng | Neo Geo | Windows | Puzzle De Pon! | 2.9084 | 3.1 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| ng | Neo Geo | Windows | Puzzle De Pon! | 2.9027 | 3.3 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| cps1 | CPS-1 | Windows | Final Fight | 1.0628 | 1.0 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| cps1 | CPS-1 | Windows | Final Fight | 1.0478 | 1.6 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| cps1 | CPS-1 | Windows | Final Fight | 0.9761 | 1.5 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| cps1 | CPS-1 | Windows | Final Fight | 1.0144 | 1.2 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| cps1 | CPS-1 | Windows | Final Fight | 0.9948 | 2.1 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| cps1 | CPS-1 | Windows | Final Fight | 1.0310 | 1.1 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| cps1 | CPS-1 | Windows | Final Fight | 0.9811 | 2.6 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| cps1 | CPS-1 | Windows | Final Fight | 0.9806 | 1.2 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| cps2 | CPS-2 | Windows | 19XX | 1.1482 | 1.6 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| cps2 | CPS-2 | Windows | 19XX | 1.1901 | 0.5 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| cps2 | CPS-2 | Windows | 19XX | 1.1092 | 0.8 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| cps2 | CPS-2 | Windows | 19XX | 1.0972 | 1.3 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| cps2 | CPS-2 | Windows | 19XX | 1.2111 | 6.8 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| cps2 | CPS-2 | Windows | 19XX | 1.1649 | 7.0 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| x68 | Sharp X68000 | Windows | R-Type | 1.0624 | 1.4 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| x68 | Sharp X68000 | Windows | R-Type | 1.0679 | 1.8 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| x68 | Sharp X68000 | Windows | R-Type | 0.9599 | 3.6 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| x68 | Sharp X68000 | Windows | R-Type | 0.9712 | 0.9 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| x68 | Sharp X68000 | Windows | R-Type | 0.9379 | 3.0 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| x68 | Sharp X68000 | Windows | R-Type | 0.9576 | 2.0 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| amiga | Amiga 500 | Windows | Lotus 2 | 1.1190 | 2.5 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| amiga | Amiga 500 | Windows | Lotus 2 | 1.1189 | 4.0 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| amiga | Amiga 500 | Linux | Lotus 2 | 1.1532 | 11.0 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-21 |
| amiga | Amiga 500 | Windows | Lotus 2 | 0.9564 | 3.2 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| amiga | Amiga 500 | Windows | Lotus 2 | 0.9642 | 2.7 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| amiga | Amiga 500 | Linux | Lotus 2 | 1.0645 | 1.9 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| amiga | Amiga 500 | Linux | Lotus 2 | 1.0743 | 1.7 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| amiga | Amiga 500 | Windows | Lotus 2 | 0.9839 | 1.4 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| amiga | Amiga 500 | Windows | Lotus 2 | 0.9890 | 2.5 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| amiga | Amiga 500 | Windows | Lotus 2 | 0.9676 | 1.8 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| amiga | Amiga 500 | Windows | Lotus 2 (RR-Chips) | 0.9457 | 4.1 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| a1200 | Amiga 1200 | Windows | Pinball Illusions | 2.1407 | 1.1 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| a1200 | Amiga 1200 | Windows | Pinball Illusions | 2.1114 | 1.0 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| a1200 | Amiga 1200 | Windows | Pinball Illusions | 2.0122 | 1.0 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| a1200 | Amiga 1200 | Windows | Pinball Illusions | 1.9980 | 2.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| a1200 | Amiga 1200 | Windows | Pinball Illusions | 1.9883 | 1.0 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| a1200 | Amiga 1200 | Windows | Pinball Illusions | 1.9878 | 1.3 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| atarist | Atari ST | Windows | Bomb Jack | 1.1335 | 8.7 % | 9 x 600 | 1.8.0 | 2026-11-20 |
| atarist | Atari ST | Windows | Bomb Jack | 1.0322 | 20.4 % | 9 x 600 | 1.9.0 (main 6d82f07b) | 2026-11-20 |
| atarist | Atari ST | Windows | Bomb Jack | 0.9990 | 2.5 % | 9 x 600 | 1.9.1 | 2026-11-28 |
| atarist | Atari ST | Windows | Bomb Jack | 0.9913 | 3.2 % | 9 x 600 | 1.10.0 | 2026-11-28 |
| atarist | Atari ST | Windows | Bomb Jack | 1.0381 | 4.8 % | 5 x 600 | 1.12.1 | 2026-12-14 |
| atarist | Atari ST | Windows | Bomb Jack | 1.0538 | 5.9 % | 5 x 600 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| msx | MSX | Windows | Nemesis | 0.4063 | 2.1 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| msx | MSX | Windows | Nemesis | 0.4037 | 3.0 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| msx | MSX | Windows | Nemesis | 0.2737 | 1.8 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| msx | MSX | Windows | Nemesis | 0.2709 | 2.9 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| msx | MSX | Windows | Nemesis | 0.2946 | 0.7 % | 3 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| msx2 | MSX2 | Windows | Space Manbow | 0.6924 | 2.3 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| msx2 | MSX2 | Windows | Space Manbow | 0.6790 | 0.6 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| msx2 | MSX2 | Windows | Space Manbow | 0.3768 | 1.8 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| msx2 | MSX2 | Windows | Space Manbow | 0.3742 | 1.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| msx2 | MSX2 | Windows | Space Manbow | 0.4010 | 1.4 % | 3 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| msx2plus | MSX2+ | Windows | Manbow 2 | 0.9668 | 1.0 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| msx2plus | MSX2+ | Windows | Manbow 2 | 0.9600 | 1.7 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| msx2plus | MSX2+ | Windows | Manbow 2 | 0.5150 | 0.8 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| msx2plus | MSX2+ | Windows | Manbow 2 | 0.5197 | 2.2 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| gba | Game Boy Advance | Windows | Advance Wars | 1.4141 | 5.2 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| gba | Game Boy Advance | Windows | Advance Wars | 1.4197 | 0.5 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| gba | Game Boy Advance | Windows | Advance Wars | 1.4655 | 0.4 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| gba | Game Boy Advance | Windows | Advance Wars | 1.4359 | 0.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| gba | Game Boy Advance | Windows | Advance Wars | 1.4774 | 1.0 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| gba | Game Boy Advance | Windows | Advance Wars | 1.5033 | 0.6 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| n64 | Nintendo 64 | Windows | Super Mario 64 | 4.6941 | 17.3 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| n64 | Nintendo 64 | Windows | Super Mario 64 | 4.6870 | 8.0 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| n64 | Nintendo 64 | Windows | Super Mario 64 | 4.0536 | 4.8 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| n64 | Nintendo 64 | Windows | Super Mario 64 | 4.1641 | 8.3 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| n64 | Nintendo 64 | Windows | Super Mario 64 | 3.4478 | 15.6 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| n64 | Nintendo 64 | Windows | Super Mario 64 | 3.3879 | 9.5 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| psx | PlayStation | Windows | Ape Escape | 3.6681 | 1.3 % | 3 x 240 | 1.8.0 | 2026-11-20 |
| psx | PlayStation | Windows | Ape Escape | 3.8317 | 2.5 % | 3 x 240 | 1.9.0 (main 4aafb3fd) | 2026-11-20 |
| psx | PlayStation | Windows | Ape Escape | 3.4042 | 4.6 % | 3 x 240 | 1.9.1 | 2026-11-28 |
| psx | PlayStation | Windows | Ape Escape | 3.3882 | 6.8 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| psx | PlayStation | Windows | Ape Escape | 3.4159 | 8.5 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| psx | PlayStation | Windows | Ape Escape (free BIOS) | 4.1797 | 6.6 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| psx | PlayStation | Windows | Ape Escape (SCPH-5501 BIOS) | 3.4219 | 9.3 % | 5 x 240 | 1.15.6 | 2026-12-31 |
| psx | PlayStation | Windows | Ape Escape (SCPH-5501 BIOS) | 3.4410 | 6.6 % | 5 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| zxs | ZX Spectrum | Windows | Manic Miner | 0.4220 | 3.7 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| zxs | ZX Spectrum | Linux | Manic Miner | 0.4025 | 4.5 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| zxs | ZX Spectrum | Windows | Manic Miner | 0.4351 | 1.9 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| zxs | ZX Spectrum | Windows | Manic Miner | 0.4357 | 2.5 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| cpc | Amstrad CPC | Windows | Bomb Jack | 0.7440 | 3.6 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| cpc | Amstrad CPC | Linux | Bomb Jack | 0.8261 | 0.9 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| cpc | Amstrad CPC | Windows | Bomb Jack | 0.7913 | 2.7 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| cpc | Amstrad CPC | Windows | Bomb Jack | 0.8616 | 6.2 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| sg1000 | SG-1000 | Windows | Congo Bongo | 0.3268 | 4.9 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| sg1000 | SG-1000 | Linux | Congo Bongo | 0.3530 | 0.9 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| sg1000 | SG-1000 | Windows | Congo Bongo | 0.3448 | 1.3 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| sg1000 | SG-1000 | Windows | Congo Bongo | 0.3680 | 2.3 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| coleco | ColecoVision | Windows | Donkey Kong | 0.3179 | 0.2 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| coleco | ColecoVision | Linux | Donkey Kong | 0.3071 | 3.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| coleco | ColecoVision | Windows | Donkey Kong | 0.3288 | 1.1 % | 3 x 240 | 1.12.1 | 2026-12-14 |
| coleco | ColecoVision | Windows | Donkey Kong | 0.3332 | 1.3 % | 3 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| gbc | Game Boy Color | Windows | Wario Land 3 | 1.0229 | 0.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| gbc | Game Boy Color | Linux | Wario Land 3 | 0.9244 | 4.1 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| gbc | Game Boy Color | Windows | Wario Land 3 | 1.0562 | 6.2 % | 5 x 240 | 1.12.1 | 2026-12-14 |
| gbc | Game Boy Color | Windows | Wario Land 3 | 1.0670 | 4.1 % | 5 x 240 | 1.15.0 (main 55dcf05b) | 2026-12-14 |
| pcecd | PC Engine CD | Windows | Akumajō Dracula X | 5.9127 | 2.5 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| pcecd | PC Engine CD | Linux | Akumajō Dracula X | 5.3169 | 1.2 % | 3 x 240 | 1.10.0 | 2026-11-28 |
| pcecd | PC Engine CD | Windows | Akumajō Dracula X | 4.6262 | 1.3 % | 3 x 240 | 1.12.0 (main b28d7d93) | 2026-12-01 |
| cdi | CD-i | Windows | Lemmings | 2.9260 | 0.5 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| megacd | Mega-CD | Windows | Sonic CD | 4.5871 | 4.5 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| s32x | 32X | Windows | Doom | 2.4542 | 0.9 % | 3 x 240 | 1.15.0 (main 06c90830) | 2026-12-14 |
| sys16 | System 16 | Windows | Shinobi | 1.7004 | 2.1 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| sys18 | System 18 | Windows | Shadow Dancer | 1.7465 | 1.4 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| sys24 | System 24 | Windows | Bonanza Bros | 2.4103 | 0.9 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| sys32 | System 32 | Windows | Golden Axe: The Revenge of Death Adder | 2.1510 | 0.9 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| xboard | X Board | Windows | After Burner II | 2.8761 | 1.0 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| yboard | Y Board | Windows | Power Drift | 3.8668 | 3.2 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| konami | Konami 68000 | Windows | X-Men | 1.5668 | 1.0 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| gx400 | Konami GX400 | Windows | Salamander | 1.4261 | 1.1 % | 3 x 240 | 1.15.0 (main 15dd169a) | 2026-12-14 |
| saturn | Sega Saturn | Windows | Sega Rally Championship | 9.0635 | 0.5 % | 3 x 240 | 1.20.0 (copy of 30 December) | 2026-12-31 |
| cd32 | Amiga CD32 | Windows | Rise of the Robots | 2.0154 | 2.0 % | 3 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |
| cdtv | Commodore CDTV | Windows | Defender of the Crown II | 1.4175 | 1.1 % | 3 x 240 | 1.20.0 (main ef0127976) | 2026-12-31 |

1.8.0 is the published release (tag `v1.8.0`), 1.9.0 the release line before its tag (main `d8dba7b2` for the first five
machines, main `4aafb3fd` for the others); both sides of a machine were converted from source with the same tools and timed
in one pass, interleaved, on an otherwise idle PC. Each row is one game in its attract scene (no input): a busy in-game scene
costs more. The MSX2+ row is a cartridge game (Manbow 2). The Atari ST rows were timed again with nine runs of 600 frames (its
loop is noisy: one slow run makes the 1.9.0 spread); four separate passes agreed on a 9 to 11 % gain. The Linux rows (WSL2, 21 November 2026) are games converted by the
Linux converter of main `4aafb3fd`, timed in one pass interleaved with the Windows copies of the same commit: against those
copies, Linux was faster on the Master System (−15 %) and the Mega Drive (−6 %), slower on the Super Nintendo (+13 %) and
about level on the Amiga 500 (+6 %, within its spread). There is no 1.8.0 Linux figure.

The 1.9.1 and 1.10.0 rows of the twenty machines first measured on 20 November (timed on 28 November 2026) are the same
games converted from the tags `v1.9.1` and `v1.10.0` on Windows with the same tools and, for the four Linux games, by the
published 1.9.1 and 1.10.0 Linux converters. The two versions of a game were timed interleaved in one pass, under an 8 %
quiet gate. They are compared with each other and not with the 1.9.0 rows: the 1.8.0 builds of 20 November, timed again
that night, came out 1 to 9 % under their published figures (Nintendo 64: 3 % above), so a difference between two nights
is not a difference between two versions. From 1.9.1 to 1.10.0 every change is within 4 %; the largest beyond the spread,
repeated in a second pass of nine runs, are CPS-1 +4 %, Neo Geo +3 % and NES −3 %. The large drops between the 1.9.0 and
1.9.1 rows (a quarter to a half on the Master System, Game Gear, NES, PC Engine and the three MSX) were already there
in 1.9.1.

The ZX Spectrum, Amstrad CPC, SG-1000, ColecoVision, Game Boy Color and PC Engine CD rows (28 November 2026) are the first
figures of these machines: the Windows copies delivered from the 1.10.0 release candidate and Linux copies from the
published 1.10.0 Linux converter, timed the same night with the same method. On this PC the desktop's own compositor kept
the total load at 6 to 7 % with nothing building or converting, so the quiet gate was 8 % for the Windows pass (before
and after: 6 % and 4 %). Adventure (ScummVM) has no row: it is emulated by ScummVM's own engine and loop, which gives no
host kit timing report, so a figure by this method does not exist and none would compare with the others. The LCD handhelds have none for the same reason.

The 1.12.1 and 1.15.0 rows (14 December 2026, Windows only) are the same game files converted that day by the published
1.12.1 and by the 1.15.0 preview of main `55dcf05b`, and timed with the two sides interleaved, in two passes:

- **At midday**, the PC unused, total load 1 to 3 %: five runs a side for ten machines, three for the Master System, the
  Game Gear, the Game Boy and the ColecoVision.
- **In the afternoon**, five runs a side, the PC in light use, total load 3 to 5 %: NES, PC Engine, CPS-2, Game Boy Color,
  Atari ST, ZX Spectrum and Amstrad CPC. The spreads are larger there.

A figure of that day has a row when its spread is under 10 % or another reading of the day agrees with it, and when no
other reading of the day contradicts it.

- **Faster, beyond the spread:** NES −24 %, Master System −13 %, Game Gear −11 % and PC Engine −3 %.
- **Slower, beyond the spread:** Amstrad CPC +9 %, SG-1000 +7 % (+5 % in the afternoon), CPS-1 +4 %, Game Boy Advance +2 %
  and Super Nintendo +2 %. On the CPC and the SG-1000 that is 0.07 and 0.02 ms a frame.
- **Noise:** Nintendo 64, Amiga 500, Amiga 1200, Atari ST, X68000, Mega Drive, Game Boy, Game Boy Color, ColecoVision, CPS-2
  and ZX Spectrum.

**The PlayStation's two figures of that day are not a comparison** (found on 24 December 2026; this page and the README gave
+22 %). The 1.12.1 copy had been converted with the console's own BIOS (`scph1001.bin`), the 1.15.0 copy with the free one
(OpenBIOS), so the 240 frames from power-on were two different programs. With the console's BIOS the first 95 frames are a
small black picture (256 × 240) and the large one (640 × 480) starts at frame 100; with the free BIOS a 640 × 472 picture is
drawn and moves from frame 10 on. Converted again with the same BIOS on both sides, the two versions run the same number of
instructions and give the same pictures and the same sound over 1,500 frames, with either BIOS. The −9 % given here for 1,500
frames compared the same two copies and is withdrawn too. The 1.15.0 row says « free BIOS » and is compared with no other
row.

The MSX and MSX2 have a 1.15.0 row, timed at midday, without a 1.12.1 one: the afternoon's pairs show no difference beyond
the noise (+1 % and +3 %), but their spreads reach 17 % and 11 %. So their figures are not a comparison with 1.10.0.

The CD-i, Mega-CD, 32X, System 16, System 18, System 24, System 32, X Board, Y Board, Konami 68000 and Konami GX400 rows are
the first figures of these machines. Their games were converted some hours earlier, from main `15dd169a` (`06c90830` for the
32X). A second 32X game, Virtua Racing Deluxe, took 3.81 ms (spread 8.8 %).

The Neo Geo, PC Engine CD and MSX2+ have no 1.15.0 row yet; the MSX2+ was not timed.

- **PC Engine CD:** 1.12.1 and 1.15.0 are level in both readings of the day, but the two readings differ by 11 to 13 %.
- **Neo Geo:** the two versions are level on Puzzle De Pon!, the game of the table, but with a spread of 11 % and no second
  reading. Another game, Pochi and Nyaa, takes 12 % more time in 1.15.0, in two readings: the optimisation profile its conversion records helps the new build less; built without a profile, both versions cost the same.

The 1.15.6 and 1.20.0 rows (31 December 2026, Windows only) are the same game files converted that evening by the published 1.15.6
and by main `ef0127976`, and timed with the two sides interleaved, five runs a side, nothing else building or converting (total load
3 % in the middle of the pass, 8 % at most). The game's process was pinned to one core at **normal** priority that evening, not at high.

**Nothing is slower than 1.15.6 beyond the spread.** A first pass the same evening, with light work beside it, says the same.

| Machine | Game | 1.15.6 | 1.20.0 | Change | Spread, 1.15.6 / 1.20.0 |
|---|---|---|---|---|---|
| Master System | Sonic The Hedgehog | 0.2863 ms | 0.2828 ms | −1.2 % | 4.1 % / 6.7 % |
| Game Boy | Super Mario Land | 0.2373 ms | 0.2160 ms | −9.0 % | 4.3 % / 4.4 % |
| NES | Metroid | 1.2913 ms | 1.2681 ms | −1.8 % | 1.9 % / 2.4 % |
| Super Nintendo | Mega Man X2 | 3.9806 ms | 3.9632 ms | −0.4 % | 1.7 % / 0.6 % |
| Mega Drive | Sonic The Hedgehog 2 | 1.7306 ms | 1.7162 ms | −0.8 % | 1.0 % / 1.4 % |
| CPS-1 | Final Fight | 0.9811 ms | 0.9806 ms | −0.1 % | 2.6 % / 1.2 % |
| Neo Geo | Puzzle De Pon! | 2.9084 ms | 2.9027 ms | −0.2 % | 3.1 % / 3.3 % |
| PC Engine | Blazing Lazers | 3.2130 ms | 3.1350 ms | −2.4 % | 0.9 % / 1.7 % |
| Amiga 500 (vAmiga) | Lotus 2 | 0.9676 ms | 0.9568 ms | −1.1 % | 1.8 % / 0.7 % |
| PlayStation (Beetle PSX) | Ape Escape | 3.4219 ms | 3.4410 ms | +0.6 % | 9.3 % / 6.6 % |

- **Faster, beyond the spread:** Game Boy −9 % (0.02 ms a frame; the first pass gave −12 % with a spread of 15 %) and PC Engine −2 % (both passes).
- **Noise:** the eight others.
- **PlayStation:** both copies hold the same console BIOS (SCPH-5501), so they are compared with each other, and with no older row.
- **Sega Saturn:** the row's 240 frames are the start from the disc, so its reads are in the figure. The scenes played are further down.

**Two cores for one machine.** Same evening, same pass, 240 frames from power-on:

| Machine | Game | 1.20.0, first core | 1.20.0, second core |
|---|---|---|---|
| Amiga 500 | Lotus 2 | vAmiga 0.9568 ms (0.7 %) | RR-Chips 0.9457 ms (4.1 %): level |
| PlayStation | Ape Escape | Beetle PSX 3.4410 ms (6.6 %) | PSXRecomp 2.2416 ms (5.5 %): −35 % |

The table above gives RR-Chips for the Amiga 500, the core a new game takes, and Beetle PSX for the PlayStation. These 240 frames are
Lotus 2's start: they say nothing of a race. On the PlayStation the two cores do not draw the same way: Beetle PSX drew in software with
PGXP on, PSXRecomp through OpenGL on the graphics card. So the difference is not the processor's emulation alone. Over 3,600 frames
without input it was 5.34 against 3.34 ms (−37 %), and 6.0 against 5.3 ms a frame when every thread of the game and its start are counted.

**Does the game keep its pace?** The Saturn's games are copies of those delivered on 29 to 31 December, not converted again. They
were played by the route every Saturn conversion plays (the demo, Start six times, then each button and direction); the CD32 and the
CDTV had no input. Default settings (1x picture), software renderer, three runs, the game free to use every core. A long frame is one
whose work takes more than the machine's own frame (16.7 ms on the Saturn, 20 ms on the two others).

| Machine | Game | Frames | Median frame | 99 % under | Long frames | In the worst 10 s | Speed held |
|---|---|---|---|---|---|---|---|
| Sega Saturn | Sega Rally Championship | 3 x 6,400 | 7.02 ms | 19.32 ms | 3.20 % | 34.0 % | 99.8 % |
| Sega Saturn | Virtua Fighter Remix | 3 x 6,400 | 6.30 ms | 9.60 ms | 0.00 % | 0.0 % | 100.0 % |
| Sega Saturn | Sonic 3D Blast | 3 x 6,400 | 5.24 ms | 8.38 ms | 0.23 % | 2.3 % | 99.7 % |
| Sega Saturn | Road Rash | 3 x 6,400 | 5.81 ms | 10.11 ms | 0.02 % | 0.2 % | 100.0 % |
| Amiga CD32 | Rise of the Robots | 3 x 3,600 | 2.18 ms | 3.81 ms | 0.00 % | 0.0 % | 100.0 % |
| Commodore CDTV | Defender of the Crown II | 3 x 3,600 | 1.54 ms | 2.36 ms | 0.00 % | 0.0 % | 99.9 % |

- **Virtua Fighter Remix and Road Rash** keep their pace: no long frame for the first, a single one for the second, as it starts.
- **Sega Rally Championship** has one slow stretch: about 200 frames in a row at 17.9 ms, 38 seconds in, just after the third Start. For 3.4 seconds
  it runs at about 94 % of its speed. The rest keeps its pace.
- **Sonic 3D Blast** has one hitch: 14 frames at about 50 ms, half a minute in, just after the first Start (half a second lost). The rest keeps its pace.
- **CD32 and CDTV:** no long frame.

The three runs count the same long frames, within one; where they fall was read in a fourth run. The cause of the two stretches was not looked for.
This is one route on one PC: a slower PC has less margin.

## Adding or updating a row

One row per machine, system and version, keyed by the machine's profile id (`retrorecomp/systems`), in the format above:
the system `Windows` or `Linux` (WSL2), the median in ms with four decimals, the spread in percent, the runs and frames, the
converter version as `X.Y.Z` (followed by `(main <commit>)` before a release), the date in ISO form. Keep the older rows:
the README compares the newest version of each machine and system with an earlier one timed the same day, so time the
previous version again in the same pass. Then run
`python -B tools/qualification_gauges.py --write` so the README's column follows, and `--check` passes. A timed pass
needs a quiet PC and the owner's go first.
