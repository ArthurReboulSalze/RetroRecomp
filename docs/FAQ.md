# Questions players ask

Short answers, with a link to the page that says more. « I » is Arthur, who makes RetroRecomp. « Today » means 1.21.0. What I say is planned has no date, and a plan can change.

<!-- People paste links to these questions (Discord, Reddit): keep a heading's words, or change every link to it. -->
## Questions

**The project**

- [Will you add the Switch, the PlayStation 5...?](#will-you-add-the-switch-the-playstation-5)
- [And the Dreamcast, the GameCube, the PlayStation 2?](#and-the-dreamcast-the-gamecube-the-playstation-2)
- [Is it an emulator?](#is-it-an-emulator)
- [Is it just RetroArch?](#is-it-just-retroarch)
- [Does it feel faster? What about latency?](#does-it-feel-faster-what-about-latency)
- [Is it legal? Where are the ROMs?](#is-it-legal-where-are-the-roms)

**Machines and files**

- [Which machines work, and which come next?](#which-machines-work-and-which-come-next)
- [A game is taken for another machine. What can I do?](#a-game-is-taken-for-another-machine-what-can-i-do)
- [Can it turn any MAME game into a program?](#can-it-turn-any-mame-game-into-a-program)
- [Which arcade romsets do I need?](#which-arcade-romsets-do-i-need)
- [Do I need a BIOS?](#do-i-need-a-bios)
- [Do ROM hacks and translations work?](#do-rom-hacks-and-translations-work)

**Converting**

- [Why does the first conversion take so long?](#why-does-the-first-conversion-take-so-long)
- [What are the discoveries and the leaderboard?](#what-are-the-discoveries-and-the-leaderboard)
- [What does sharing send?](#what-does-sharing-send)
- [Why is the knowledge folder so big?](#why-is-the-knowledge-folder-so-big)
- [The base update fails. Am I blocked?](#the-base-update-fails-am-i-blocked)
- [A game fails or is slow. What do I send, and where?](#a-game-fails-or-is-slow-what-do-i-send-and-where)
- [Do I have to convert again after an update?](#do-i-have-to-convert-again-after-an-update)
- [Do I need my ROM to update a game?](#do-i-need-my-rom-to-update-a-game)

**Playing**

- [What does each player need for multiplayer?](#what-does-each-player-need-for-multiplayer)
- [How do I play in full screen?](#how-do-i-play-in-full-screen)
- [Is there a widescreen mode?](#is-there-a-widescreen-mode)
- [Can I play at 60 fps, or remove the slowdowns?](#can-i-play-at-60-fps-or-remove-the-slowdowns)
- [Is there a rewind?](#is-there-a-rewind)
- [Shaders, bezels, texture packs?](#shaders-bezels-texture-packs)
- [Does the Super Nintendo play MSU-1 music?](#does-the-super-nintendo-play-msu-1-music)
- [Do light guns work? Sinden?](#do-light-guns-work-sinden)
- [Do steering wheels work?](#do-steering-wheels-work)
- [Can I play keyboard games with a pad?](#can-i-play-keyboard-games-with-a-pad)
- [Does the Steam Controller work?](#does-the-steam-controller-work)

**Windows, Linux and the rest**

- [Windows says "unknown publisher". Is it a virus?](#windows-says-unknown-publisher-is-it-a-virus)
- [Does it run on Linux, Bazzite or a Steam Deck?](#does-it-run-on-linux-bazzite-or-a-steam-deck)
- [Is there a Mac or Android version?](#is-there-a-mac-or-android-version)

**AI, and helping**

- [Does the project use AI?](#does-the-project-use-ai)
- [Can an AI agent drive it?](#can-an-ai-agent-drive-it)
- [Can it help a decompilation, or a mod?](#can-it-help-a-decompilation-or-a-mod)
- [How can I help?](#how-can-i-help)

## The project

### Will you add the Switch, the PlayStation 5...?

No, never, and there's no need to ask. No recent console, none that's still sold, and the same goes for their games. RetroRecomp
is about retro gaming: playing the old games you own. It's not here for piracy.

### And the Dreamcast, the GameCube, the PlayStation 2?

Not planned. They're built very differently, there isn't always a base to start from, and a PlayStation 2 disc would give an
executable of several gigabytes. Maybe one day for some of them, but please don't wait for it.

### Is it an emulator?

On most machines, no: the game's own code is [translated to C and compiled](ARCHITECTURE.md#offline-conversion) on your PC, and
the machine's chips (picture, sound...) are modelled in software. The machines with an asterisk in the
[table](../README.md#machines) (PlayStation, Nintendo 64, Atari ST and the two Amigas) keep a [complete emulator
core](ARCHITECTURE.md#machines-that-run-on-an-emulator-core) in the game, with native code for the main CPU only. The ScummVM
adventures and the LCD handhelds are emulated. What isn't native runs in an [interpreter](ARCHITECTURE.md#runtime-and-fallback), and the game's report
counts it.

### Is it just RetroArch?

No. There is no RetroArch in it, and a converted game starts by itself. Some parts do come from open-source projects that
RetroArch uses too (Beetle PSX for the PlayStation, for example). They are all [named, with their
licences](UPSTREAMS.md#role-licence-what-we-compile-and-the-last-review).

### Does it feel faster? What about latency?

I can't give you a figure: the time between your button and the picture isn't measured, so I promise nothing. Take a game you know
by heart and try it. The [CPU times](PERFORMANCE.md#the-figures) only say how long a frame takes to compute. There is no run-ahead
today, but F2 has several [display sync modes](CONTROLS.md#sync-to-display-177), one of them for FreeSync and G-Sync screens.

### Is it legal? Where are the ROMs?

There are none here: RetroRecomp works with copies of your own games. The law on those copies depends on your country. Please don't ask for ROMs, BIOS files or converted games on Discord or GitHub, and don't post any. A converted game
contains the game, so keep it for yourself.

## Machines and files

### Which machines work, and which come next?

33 machines are statically recompiled, eight more are supported on an emulator core, and the ScummVM adventures and the LCD handhelds come on top: the
[table](../README.md#machines) has them all. New in 1.20.0: Mitchell's arcade board (Pang and its family), the [Amiga CD32](AMIGA_CD32.md) and
the [Commodore CDTV](AMIGA_CDTV.md).

New in 1.21: the [LCD handhelds](GAME_AND_WATCH.md) (Game & Watch and others), from your own `.mgw` files, emulated.

One more can be tried since 1.20.0, as an experimental machine: the [Saturn](SEGA_SATURN.md) (North American and Japanese discs, few of them tried so far). What may come next is in the [roadmap](ROADMAP.md#next-machines-order-of-1-december-2026).

### A game is taken for another machine. What can I do?

Some extensions (`.bin`, `.rom`, `.dsk`, `.zip`) are used by several machines, mostly the home computers and the ColecoVision. Put each
machine's games in a folder named after it, or choose the machine yourself in the field under **Convert** before you add them.

### Can it turn any MAME game into a program?

No, each arcade board has to be done one by one. Today it's the [Neo Geo](NEOGEO.md#at-a-glance), the [CPS-1](CPS1.md#at-a-glance),
the [CPS-2](CPS2.md#at-a-glance), and Sega's [System 16 and 18](SEGA_SYSTEM16.md), [System 24](SEGA_SYSTEM24.md), [System 32](SYSTEM32.md),
[X Board](SEGA_XBOARD.md) and [Y Board](SEGA_YBOARD.md), Konami's [68000](KONAMI.md) and [GX400](KONAMI_GX400.md) boards, and [Mitchell's board](MITCHELL.md) of Pang. Progear (Cave), Dimahoo and 1944 (Raizing) run on the CPS-2, so they are in it. Cave's and
Raizing's own boards are on my list, without a date.

### Which arcade romsets do I need?

A recent MAME ZIP, or an FBNeo one on most boards; a `.neo` file works for the [Neo Geo](NEOGEO.md#at-a-glance) too. The converter looks at what is
inside, not at the name. A clone that doesn't hold all its files needs its parent's ZIP [in the same folder](CPS1.md#at-a-glance).
A CPS-2 set must contain [its own key file](CPS2.md#at-a-glance), and so must Sega's encrypted sets; six Konami games need their EEPROM file. Most bootlegs are refused.

### Do I need a BIOS?

Only on some machines: the ColecoVision, the PC Engine CD, the Mega-CD, the Saturn, the CD-i, the Amiga CD32, the Commodore CDTV, the Commodore 64
(its four ROMs), the X68000, the MSX2+'s disks, a Kickstart for some Amiga games, and a sound ROM for the CPS-2 and a few CPS-1 games. [This table](INSTALLING.md#files-some-machines-need-from-you) says what each one needs, and where you
can do without. The Neo Geo and the Game Boy Advance come with a free one, and take yours if you prefer it. **Options > BIOS and firmware > Find firmware in a folder…** [finds yours for
you](INSTALLING.md#finding-firmware-in-a-folder).

### Do ROM hacks and translations work?

Many should, but I can't promise for each one. Since 1.15.0 you can right-click a game in the queue and choose **Apply a hack / translation…**
with your own patch (IPS, UPS, BPS, PPF or xdelta). Your ROM isn't changed: the patched copy is converted as a game of its own. A hack counts
as another game, so it doesn't start with the paths known for the original. On the CPS-1, hacks are [refused](KNOWN_FAILURES.md#the-list).

## Converting

### Why does the first conversion take so long?

The very first time, it installs the build tools and prepares the engines, a few minutes once. Then each game is started and
played by scripts to find its code, compiled, and compared with a reference CPU. A game other players already shared can often
skip the long search. You can also choose a lighter [scan level](CONSOLES_16BIT.md#scan-levels) in Options, but it finds less.

### What are the discoveries and the leaderboard?

When the app converts a game, it finds the code paths that game uses. If you share them, the next person who converts it [starts
with them](COMPILATION_LIBRARY.md#the-shared-base), so it can be faster and more of the game can be native. The leaderboard shows
who found the most. It's all optional, and you can ignore it. A dash in its Games column is a player who keeps that number private.

### What does sharing send?

Numbers about the game: addresses, positions and the dump's fingerprint, with a short title and the converter's version. No ROM, no file of yours, no folder
name ([the details](COMPILATION_LIBRARY.md#sharing-discoveries-between-converters)). The same option also sends how many games you recompiled: one
number per machine, never which ones ([what is sent](COMPILATION_LIBRARY.md#the-conversion-counts)). Sending needs an account, made with your
e-mail address, which other players don't see, and Options can turn off the sending after each batch. Receiving the base works
without an account.

### Why is the knowledge folder so big?

That's the shared base: the paths of more than 12,000 known games, and it keeps growing. It doesn't come from the game you converted, and
[it holds no game data](COMPILATION_LIBRARY.md#the-shared-base). Since 1.15.0 it stays in one file, about 320 MB
in December 2026. Before, it was unpacked and took much more.

### The base update fails. Am I blocked?

There is no region lock, and you can convert and play without this update. The full base is a large file that comes from GitHub. Since 1.15.0 a
download that is cut goes on where it stopped, and the message says which site didn't answer. If it still fails, try from another network (a VPN
must cover the whole PC, one inside the browser doesn't help the app).

### A game fails or is slow. What do I send, and where?

Update first: several reported games already work in the newest version, and some are [known to fail](KNOWN_FAILURES.md#the-list).
To see what went wrong yourself, right-click the game in the list and choose **Open the conversion log**: every conversion
keeps its whole log in `datas/logs/conversions` beside the converter (the newest 20).
Then right-click the game and choose **Report this problem** (you see everything before it leaves), or write on
[Discord](https://discord.gg/VZeJYfNZgz) or [GitHub](https://github.com/ArthurReboulSalze/RetroRecomp/issues). Give the exact
version of the game, your system, what you see and the [conversion report](../CONTRIBUTING.md#reports-and-roms), plus your
processor and graphics card if it's slow. Please, no ROM, no BIOS and no converted game. If the service can't be reached, a report
waits on your PC (20 at most, for 30 days) and goes at a later start.

### Do I have to convert again after an update?

Usually not everything: [it depends on what changed](UPGRADES.md#when-an-export-is-upgraded) for each machine, and many games only
need a quick rebuild. 1.21.0 changes only a few arcade games and the PlayStation games made with PSXRecomp. 1.20.0 was an exception, as
1.15.0 was: coming from an older version, every game has to be converted again, once, to get what is new
([what to do](UPGRADES.md#exports-of-1156-in-1200)). A game you leave as it is keeps working. You almost never [need the ROM any more](#do-i-need-my-rom-to-update-a-game). The game's own
saves are kept. F8 quick saves often don't survive an update, so save inside the game first.

### Do I need my ROM to update a game?

No, on every machine. When your file isn't on the PC any more, the converter takes the ROM, disc, disks or romset back from the game
you already converted, and checks that it is the same one ([how](UPGRADES.md#reconvert-or-update-a-game-without-its-original)). No
machine is left in this table:

<!-- needs-original -->
| Machine | Why the converter can't take the original back |
| --- | --- |
<!-- /needs-original -->

The BIOS comes back too: the game carries the one it was converted with (the PlayStation's, the Mega-CD's, the Neo Geo's, the Amiga's
Kickstart, the system card of the PC Engine CD, the computers' ROMs), and when the converter finds none on your PC it takes that one,
checked the same way, for that conversion only. It never copies it into your BIOS folder. A game whose BIOS can't be checked (your own
TOS, the MSX2+ kanji ROM, without the digest in its report) is converted again without it (with the free replacement where there is one), and the log says so.

An encrypted arcade game (CPS-2, some of Sega's boards) doesn't need its key file either: the game holds what its processor runs, already
decrypted, and the converter uses that. The key itself is never stored anywhere.

Older games: a few give their original back only if they were converted recently enough. An older one asks for its file once, and
converting it again records what's needed.

- Amiga (WHDLoad), Adventure (ScummVM) and PC Engine CD (CUE sheet): 1.15.0 or later.
- ZX Spectrum: 1.20.0 or later for a tape or a `.szx`, and for about one `.z80` in ten.
- F1 Super Lap, Jurassic Park, Rad Mobile and Rad Rally (System 32), M.I.A. and the first Teenage Mutant Ninja Turtles (Konami), and the prototype of Fantasy Zone (System 16):
  1.20.0 or later. On the Neo Geo, the bootlegs and a few second versions (Fatal Fury Special, Fight Fever, Real Bout Fatal Fury).

- The QSound chip's file of a CPS-1.5 or CPS-2 game: 1.20.0 or later (older games hold only part of it).

When a game can't give its file back for another reason (no room on the disk for a disc), or the conversion from it fails, the converter
says so, asks for its folder at once, and keeps asking for it until a conversion of that game works again.

## Playing

### What does each player need for multiplayer?

The same game, converted with the same version of RetroRecomp, and the same BIOS where there is one. The host opens a room and
sends an invitation, and the others [paste it](MULTIPLAYER.md#hosting-and-joining). Only the controllers travel, never the game.
Over the Internet, the host's port 24611 must be open, or everybody joins the same VPN such as Tailscale ([how
to](MULTIPLAYER.md#playing-over-the-internet)).

### How do I play in full screen?

Press F4 (Ctrl+F4 on the Amiga, Atari ST, Amstrad CPC, MSX and X68000): it goes through pixel-perfect, fit and stretched full screen, then back to the window ([every
key](CONTROLS.md#keys-of-every-game)). Alt+Enter works too. It's borderless, at your desktop's resolution. If you want your screen at the game's own rate, 50 Hz
for a PAL game, turn on **Real full screen** in F2, then Options.

### Is there a widescreen mode?

Only when the game has its own, on the [PlayStation](PLAYSTATION.md) and the [Nintendo 64](NINTENDO_64.md): turn it on in the game
(GoldenEye 007 has one), then choose 16:9 on F2's options page. An automatic widescreen mode is an idea for later, nothing is
decided. F4 can also stretch the picture, if you like it that way.

### Can I play at 60 fps, or remove the slowdowns?

Games keep their own speed, so a 30 fps game stays at 30. Three machines can give the game's processor more room against slowdowns:
F5 on the [Neo Geo](NEOGEO.md), and **CPU speed** in F2 on the [Amiga](AMIGA.md) and the [Nintendo 64](NINTENDO_64.md). On the Nintendo 64
(Perfect Dark and friends), the game can draw more pictures without running faster. It's off by default, because some games don't like it.

### Is there a rewind?

Yes, since 1.15.0, on the NES, the Super Nintendo, the Mega Drive, the PC Engine, the CPS-1 and the CPS-2. Turn it on in F2, then Options, and hold
Backspace. It goes back up to a minute, never further than the game's own last save. A game that writes its save memory all the time
(Super Mario RPG, Yoshi's Island) turns it off, and the row says « Not with this game ». On every machine, F8 saves a [quick state](GAME_STATES.md) and F9 loads it (with Ctrl on the Amiga, Atari ST, Amstrad CPC, MSX and X68000).

### Shaders, bezels, texture packs?

F3 has the built-in looks: [CRT and LCD screens](VIDEO.md#crt-and-lcd-looks), a light CRT style, light or strong scanlines, xBR. Bezels won't go inside the
games, so that they stay light; they could come one day as an option of the front-end, like RetroArch's shaders. Texture packs are only an idea.

### Does the Super Nintendo play MSU-1 music?

Yes, since 1.15.0, with your own patched game and [your own music pack](SNES.md#msu-1-the-players-own-pack): I don't supply either.

### Do light guns work? Sinden?

Gun games are aimed with the mouse or the pad: Light Phaser, Zapper, Menacer, Super Scope, Justifier, the PlayStation's guns and the arcade's
([controls by machine](CONTROLS.md#controls-by-machine)). With two mice, two players can aim in the games that take two guns. Since 1.15.0, a real gun
that points like a mouse works too, with the white border a Sinden needs, and so does aiming with a PlayStation pad's gyro or touchpad. If you have a real gun, tell me how it
does on [Discord](https://discord.gg/VZeJYfNZgz).

### Do steering wheels work?

Yes, since 1.15.0: **Wheel and pedals** in F2 sets up any wheel your PC sees as a joystick. A pad works too, with its triggers as the pedals. I'd love to
hear from people with a real wheel, so tell me on [Discord](https://discord.gg/VZeJYfNZgz).

### Can I play keyboard games with a pad?

Yes. On the computers (Amiga, ZX Spectrum, Atari ST...), the pad is the joystick, and since 1.15.0 you can put any key of the computer on a pad
button, in F2's gamepad page ([how](CONTROLS.md#a-key-of-the-computer-on-the-pad)). To play at the real keyboard, press **Ctrl+Alt+K**, or use the **Keyboard** row in F2,
then Options ([how it works](CONTROLS.md#keyboard-games-on-a-computer)). The choice is kept for each game.

### Does the Steam Controller work?

Through Steam, yes: add the game, or Retro-Recomp itself, to Steam as a non-Steam game and start it from there. Steam then shows it as a normal pad.
Started outside Steam, the controller usually acts as a keyboard and a mouse. The 2015 model can work without Steam on Linux, with Steam closed, because
the system has a driver for it. The 2026 model isn't supported without Steam yet.

## Windows, Linux and the rest

### Windows says "unknown publisher". Is it a virus?

No. That message means I haven't paid for a certificate. Choose **More info**, then **Run anyway**, and only download it from
[retro-recomp.com](https://retro-recomp.com) or GitHub. Smart App Control and some antivirus programs can also stop your converted
games: [what to do](INSTALLING.md#windows-security-warnings).

### Does it run on Linux, Bazzite or a Steam Deck?

Linux yes, on a 64-bit PC with [glibc 2.38 or newer](INSTALLING.md#linux-x86-64). I test on Debian 13, and Fedora 45 was tried in
WSL. A player says it works well on Bazzite, [where the build tools go in a container](LINUX.md). I haven't tested a Steam Deck. A
handheld PC under Windows takes the Windows version.

### Is there a Mac or Android version?

For Android, yes, a beta: your PC makes the games and your phone plays them, for twelve machines so far ([ANDROID.md](ANDROID.md)). For the Mac, not today: the work hasn't started and there is no date. I'd like to do it after the main retro machines.

## AI, and helping

### Does the project use AI?

Yes, for the code, and for the texts and the videos too. This isn't a project one person can build by hand: it's more than thirty machines, and
without AI it just wouldn't exist. I do my best with it. What was checked, and what wasn't, is [written
down](QUALIFICATION.md#progress-through-the-qualification-list).

### Can an AI agent drive it?

Yes. Everything the window does for your games also works [from the command line](COMMAND_LINE.md#commands), and there is a page
on [driving it with an agent](COMMAND_LINE.md#driving-retro-recomp-with-an-ai-agent). Agents that read the code start with
[AGENTS.md](../AGENTS.md).

### Can it help a decompilation, or a mod?

A bit. The C it writes is made by a machine, for a machine: it runs, but it isn't readable source code. The map of where a game's
code is can still help a decompilation project. To change a game, make or find a ROM hack and [convert
that](#do-rom-hacks-and-translations-work).

### How can I help?

Play, and [tell me what breaks](#a-game-fails-or-is-slow-what-do-i-send-and-where). Share your discoveries if you want. Try what I
can't: light guns, wheels, handheld PCs, other Linux systems. Ideas for the window, the texts or the translations are welcome on
[Discord](https://discord.gg/VZeJYfNZgz), and for code there is [CONTRIBUTING.md](../CONTRIBUTING.md).
