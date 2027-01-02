# Install Retro-Recomp

Retro-Recomp turns the game files you own (cartridge dumps, arcade romsets, disk
images) into programs that start by themselves on your computer. This page
tells you which file to download, how to install it, and how to make your first
game. If you know nothing about it yet, read the first two sections and stop
there.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Which file do I download?

Open the [latest release](https://github.com/ArthurReboulSalze/RetroRecomp/releases/latest)
and take the file that matches your computer:

| Your computer | File to download |
| --- | --- |
| Windows 10 or 11, 64-bit | `Retro-Recomp-<version>-windows-x64-setup.exe` |
| Debian, Ubuntu and derivatives | `retro-recomp_<version>_amd64.deb` (double-click it) |
| Another 64-bit Linux | `Retro-Recomp-<version>-linux-x86_64-install.run` (see [Linux](#linux-x86-64)) |

Portable downloads, which need no installation, are also on the release page.
Download Retro-Recomp only from [retro-recomp.com](https://retro-recomp.com) or
the project's GitHub releases. On Windows, the first launch may show a warning
about an unknown publisher: it is explained in
[Windows security warnings](#windows-security-warnings) and is not a virus
alert.

## The first start

A few panels open over the window the first time, and once after the update to 1.20.0. Each applies at once and can be changed later in
Options:

1. **The language**, the installer's or your computer's already chosen.
2. **The colours**: one of the ten themes, or your own from a background and an accent.
3. **The style**: Retro, or Modern with its bar at the left. The same functions in both.
4. **Your ROM folder**, when all your games are already in one. It is only remembered: no game in it is read, counted, added to the list
   or converted, then or at the next start. Retro-Recomp looks at the names of its direct subfolders to know which machine has which (the names
   Batocera, Recalbox, RetroPie and RetroBat use). A network folder that does not answer within three seconds is kept as you gave it, and its machines are recognised the next time you open these
   panels or **ROM folders** while it answers. One
   exception, said on the panel: Retro-Recomp's own `ROMS` folder, whose games join the list at each start because an option of its own says
   so ([ROM folders](#rom-folders)).
5. **The BIOS files**, for the machines whose games need yours: it looks in a folder when you ask, and copies what it finds when you ask,
   never what you had set elsewhere. When several files fit one machine, you choose in Options › Machines ([below](#files-some-machines-need-from-you)).
6. **Your Android phone**, only when this version comes with the Android app: it downloads the app when you ask, shows you the file, and says how to put it on
   the phone ([ANDROID.md](ANDROID.md)). The same button is on the card of **My phone** where the phone's number is typed.

**Skip setup**, on the first panel of a new player, ends them all with the language shown; everything can be set later. **Skip** changes nothing. Closed before the end (Escape, or the window), they come back at the next start with what you had chosen. After an update
they show your present settings, and **Keep my settings** ends them at once, with the language, the colours, the style and the ROM folder as they were (BIOS files
you had copied stay). Your list and a batch that was interrupted are behind them and there afterwards, and games dropped on them join the list when they
end. A folder dropped on the ROM folder's panel is the ROM folder, on the BIOS panel the folder to search (a BIOS file dropped there stands for its folder). The keyboard (arrows, Tab, Enter) and the gamepad (directions, A, B to go back) work
too. To see them again: Options › General › **First-start panels…**. The command line never shows them.

## Your first game

1. Start Retro-Recomp.
2. Add your ROMs or folders (you can drop them on the window), leave machine
   detection on **Machine: auto**, and press Convert. Some machines need one extra
   file of your own: see
   [Files some machines need from you](#files-some-machines-need-from-you).
   A split CPS-1 clone also needs the ZIP of its parent beside it. If your BIOS files are in one
   folder (a Batocera `bios` folder, or files in bulk), **Options > BIOS and
   firmware > Find firmware in a folder…** fills the firmware paths of every machine at
   once: see [Finding firmware in a folder](#finding-firmware-in-a-folder).
   **A `.bin`, a `.rom`, a `.dsk` or a ZIP can belong to several machines.** For the
   best detection, keep each machine's games in a folder named after it
   (`ColecoVision`, `MSX`…), or choose the machine yourself before you add them.
   A `.mgw` file is an LCD handheld ([Game & Watch](GAME_AND_WATCH.md)): it is recognised by itself, alone or in a ZIP.
3. The first conversion offers to install the missing build tools itself (a
   portable Git and a portable compiler on Windows, without administrator
   rights; a few packages on Debian and Ubuntu), because every game is compiled
   on your computer. Accept, and wait a few minutes once. See
   [BUILDING.md](BUILDING.md).
4. Open the finished games in their machine folders under **Games**, beside the
   application. The **Compiled Games** page lists them too
   ([COMPILED_GAMES.md](COMPILED_GAMES.md)); the keys are in
   [CONTROLS.md](CONTROLS.md).

Playing a converted game needs no development tools. ROMs and downloaded box art
are never included with Retro-Recomp: bring your own.

When you choose a file or a folder, your system's own dialog opens: Explorer on Windows, with your network places;
`zenity` or `kdialog` on Linux, when one is installed. Without them, or when they fail to open, Retro-Recomp draws its own list of
folders, where you can also type or paste a path, a network one included. On Linux, if no dialog comes to the front, click the
button again: Retro-Recomp's own list opens.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
### Files some machines need from you

The Neo Geo and the Game Boy Advance come with a free BIOS; nothing else in this table comes with Retro-Recomp. You choose the file in **Options**, on the
page of the machine (the list at the top right), or let **Find firmware in a folder…** fill the paths. Each
machine's page gives the accepted images.

| Machine | What it needs |
| --- | --- |
| [Neo Geo](NEOGEO.md) | nothing: NeoFree BIOS comes with Retro-Recomp; your own BIOS ZIP if you prefer it |
| [Game Boy Advance](GAME_BOY_ADVANCE.md) | nothing: emibios, a free BIOS, comes with Retro-Recomp; your own `gba_bios.bin` if you prefer it |
| [ColecoVision](COLECOVISION.md) | your BIOS |
| [PC Engine CD](PC_ENGINE_CD.md) | your Super System Card 3.0 (USA or Japan) |
| [Philips CD-i](CDI.md) | your player ROM (CD-i 220 F2 or CD-i 200) |
| [Mega-CD](MEGACD.md) | your BIOS of the disc's zone (USA, Europe or Japan); for a Japanese disc, a Mega-CD 2 BIOS (2.00 or later) |
| [Sega Saturn](SEGA_SATURN.md) | your BIOS of the disc's region: MPR-17933 (North America), 1.00 or 1.01 (Japan) |
| [Sharp X68000](X68000.md) | your IPL ROM and your font ROM |
| [Capcom CPS-1](CPS1.md) | nothing, except for its 18 QSound boards (CPS-1.5): your QSound DSP ROM |
| [Capcom CPS-2](CPS2.md) | your QSound DSP ROM, and a romset that holds its key file |
| [Commodore Amiga and Amiga 1200](AMIGA.md) | your Kickstart image, for the games on floppy disks and the installs that ask for one |
| [Amiga CD32](AMIGA_CD32.md) | your Kickstart 3.1 (40.60) and your extended ROM (40.60), in one folder or one file |
| [Commodore CDTV](AMIGA_CDTV.md) | your Kickstart 1.3 and your extended ROM 1.0, in one folder or one file |
| [Commodore 64](COMMODORE_64.md) | your four ROMs: KERNAL, BASIC, characters and the 1541 drive's |
| [MSX2+](MSX.md) disks | your MSX2+ BIOS and disk ROM |

These machines work without a file of yours, and take your own as an option:

| Machine | Your own file | Without it |
| --- | --- | --- |
| [Sony PlayStation](PLAYSTATION.md) | a BIOS | OpenBIOS |
| [Atari ST](ATARI_ST.md) | a TOS | EmuTOS |
| [MSX, MSX2 and MSX2+](MSX.md) cartridges | a BIOS | C-BIOS |
| [ZX Spectrum](ZX_SPECTRUM.md) and [Amstrad CPC](AMSTRAD_CPC.md) | the system ROMs | the converter fetches them once, under Amstrad's permission |

The other supported machines need no firmware. An encrypted arcade set (CPS-2, and some of Sega's boards) must hold its key file, which is part of the
romset. Six Konami games need their EEPROM file too, which recent romsets hold ([which ones](KONAMI.md#9-what-supported-means-here)).

### Finding firmware in a folder

**Options > BIOS and firmware > Find firmware in a folder…** (since 1.7.7) looks through
the folder you choose and its subfolders once and proposes, machine by machine
and option by option, the files that fill the firmware paths: the Neo Geo BIOS
archive, the QSound DSP ROM (CPS-1.5 and CPS-2), the Game Boy Advance BIOS, the
PlayStation BIOS, the Mega-CD BIOS of each zone, the Saturn BIOS, the CD-i player ROM, the PC Engine CD
System Card, the ColecoVision BIOS, the Amiga 500 and Amiga 1200 Kickstarts, the ROMs of the Amiga CD32
and of the Commodore CDTV, the four ROMs of the Commodore 64, the Atari ST TOS, the X68000 IPL and font ROM, the ZX Spectrum and Amstrad CPC system ROMs, and the MSX,
MSX2 and MSX2+ BIOS files (with the MSX2+ sub-ROM, disk ROM, MSX-MUSIC BIOS and kanji ROM).

- The PlayStation and the Mega-CD take a BIOS per zone and the Amiga a Kickstart per install: give them a folder, and each game
  gets the image it asks for. Images that lie in several folders are copied into one folder of the converter. The page of the
  machine says what it holds, zone by zone (« Japan: 2.11, USA: 2.00w, Europe: missing »).
- A file is recognised by its content, with the check the converter already
  makes when it converts (hashes, sizes, headers), never by its name: a renamed
  BIOS is found, an unknown or damaged one is left out. For the X68000, whose
  conversion checks sizes only, the search knows the public digests of the IPL
  and font ROM images. C-BIOS, OpenBIOS and emibios are not proposed (the converter brings
  its own).
- The PlayStation, Mega-CD, Amiga and Atari ST options receive the folder that holds the
  images: the converter picks the one each game needs there.
- Nothing changes before you confirm. Each line has a checkbox; a path you
  already set is shown and left unticked, and where several different files fit
  one option with no preference of the converter (several MSX BIOS images, or
  MSX ROMs that only a header tells apart) you choose in the list before ticking.
  **Use the ticked paths** writes only the ticked ones into the fields, as
  Browse does; they are saved with the other options.
- Your files are only read: never moved, renamed, changed or sent. A box, ticked
  in advance, copies the files you accept into Retro-Recomp's own BIOS folder
  (`datas/bios`), and the fields then name the copies, so the folder that was
  searched may move or go away. Copies are compared by content: an identical one
  is reused, a different file of the same name is kept beside it, nothing is
  overwritten.
  Links and junctions are not followed, so nothing outside the chosen folder is
  read; files over 16 MiB are skipped, the search stops after 100,000 files and
  Cancel stops it at any time.

### ROM folders

<p align="center">
  <img src="../MEDIAS/RetroRecomp_RomFolders_en.png" alt="The ROM folders sheet: the main folder, the Batocera / Recalbox model chosen, and each machine's folder with its state, found or missing" width="640">
</p>

For a library sorted by a front-end, open **Options** and press **ROM folders**, under the games folder. The same
sheet is the last line of the machine list (**Machine: auto**) at the left of the conversion queue. It takes
one **main folder**. A **folder model** is optional: **Batocera / Recalbox**,
**RetroPie / ES-DE / EmuDeck** or **RetroBat** fills in the folder of each
machine; with none, only the names you type are used. In both cases you may type
a name or pick an existing folder under the main one, and your names stay when you
change or clear the model. The models' names, and their sources, are in
`assets/rom-folders.json`.

- A reconversion finds a missing ROM in those folders by itself, by content, as
  in the folder saved for the machine.
- The button at the end of a machine's line puts that machine's games in the queue. From a
  folder that several machines share, only the files of that machine are taken:
  in `mame`, `fbneo` or `arcade`, a board gets the sets of its own catalogue.
- **Create missing folders** makes them, only on your click. Nothing is ever
  renamed, overwritten or deleted, and the main folder itself is never created.
- A machine's folder may be a link (a symbolic link or a junction to a network drive, say). Nothing is created
  through it.
- **Find BIOS files…** is the search above, started in the same place.

## What the installers contain

Installers and portable downloads contain the same converter. No ROM, no BIOS but the free ones
of the Neo Geo and the Game Boy Advance, no
downloaded cover, save or personal compilation library is included. Installing
the converter does not install the native development tools needed to compile
games; see [BUILDING.md](BUILDING.md). Exported games need no development tools.

## Windows x64

Download `Retro-Recomp-<version>-windows-x64-setup.exe` from the
[latest release](https://github.com/ArthurReboulSalze/RetroRecomp/releases/latest).
Run the setup wizard. The default is a per-user installation in
`%LOCALAPPDATA%\Programs\Retro-Recomp`, with a Start menu shortcut and an optional
desktop shortcut. It requires no administrator password. Keep a directory your
account can write to, so the in-app updater can replace the converter.

The installer is not code-signed. Windows may show its usual downloaded-app
warning (see below). Release checksums are provided in `SHA256SUMS.txt`.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
### Windows security warnings

Retro-Recomp is not signed with a paid code-signing certificate yet. On first
launch Windows may show **"Windows protected your PC"**: it means *unknown
publisher*, not *virus found*. To continue, choose **More info > Run anyway**.
Everything can be checked: the full source code is public, every release lists
the SHA-256 of each file (`SHA256SUMS.txt`), and the executables are built from
the released source. Download Retro-Recomp only from
[retro-recomp.com](https://retro-recomp.com) or the project's
[GitHub releases](https://github.com/ArthurReboulSalze/RetroRecomp/releases).

The games you convert are compiled on your own computer, so they cannot carry
any publisher signature, ours included. On Windows 11 with **Smart App
Control** turned on, Windows may refuse to start them without offering to run
them anyway; Smart App Control has to be turned off (Windows Security > App &
browser control) to play them.

If your antivirus flags a file, please tell us: it is a false positive (often
caused by executable compression) that we will report to the vendor. Windows
Defender in particular sometimes flags a freshly built compressed game. If that
happens, turn off **Options > Conversion > Compress games** (or add `--no-compress`
to `batch` or `convert`) and convert the game again with **Force regeneration**:
it is then published uncompressed, the same program, 3 to 4 times larger.

`Retro-Recomp.exe` is one file. The first start of a version unpacks it once (about 80 MB) into `%LOCALAPPDATA%\Retro-Recomp\runtime`, and
later starts run it from there. If an antivirus or a cleaner takes a file away from that folder, the next start puts it back; if it cannot (a full disk,
a file still blocked), the program starts with what is there, or says why it does not. Deleting the folder is safe.

Uninstall through Windows Settings or the Start menu entry. Games, `Artwork`, `datas`
(settings, library, discoveries, covers) are always kept. The uninstaller then
removes the unpacked copy too, unless a converter runs from it, and
asks, with the size, whether to also remove the **build tools and compiler
caches** that Retro-Recomp installed beside itself (`datas\tools`, `.deps` and
`.build` in the installation folder, often several hundred megabytes). The
default answer is No: installing again in the same location then reuses them.
Answer Yes and only those three folders go; a link or junction is never
followed. A silent uninstall (`/SILENT`, `/VERYSILENT`) keeps them unless you
add `/PURGETOOLS`:

```bat
"%LOCALAPPDATA%\Programs\Retro-Recomp\uninstall\unins000.exe" /VERYSILENT /PURGETOOLS
```

The question comes with the uninstaller of a setup from version 1.5.2 or later;
an older installation gets it once you run the newer setup over it. If you
keep them and want the space back later, delete those three folders by hand or
use **Options > Disk space > Remove build tools and caches** (below).
The next conversion offers to install the tools again.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Linux x86-64

**Debian, Ubuntu and derivatives (simplest):** download
`retro-recomp_<version>_amd64.deb` from the release and double-click it: the
software center installs it after asking for your password (or run
`sudo apt install ./retro-recomp_<version>_amd64.deb`). Retro-Recomp then
appears in your applications menu. The package puts the application in
`/opt/retro-recomp`; on first start, each user gets a private copy in
`~/.local/opt/Retro-Recomp`, where settings, games and compiler caches are
kept and where **Check for updates** keeps working without a password. A newer
package refreshes that copy on the next start. Removing the package
(`sudo apt remove retro-recomp`) keeps every user's copy and data: a package
removal cannot ask questions and never touches home folders. To leave nothing
behind, first open **Options > Disk space** in Retro-Recomp and use
**Remove build tools and caches** (see below), then remove the package; your
games, settings and discoveries stay in `~/.local/opt/Retro-Recomp`.

**Fedora and relatives (Rocky, Alma; Bazzite), SteamOS:** use the `.tar.gz` or the per-user
`.run` installer below. Since 1.15.2 converting needs no system package: the first conversion
downloads [Retro-Anvil](BUILDING.md#retro-anvil), the converter's own build kit (about 67 MB to
download, 560 MB installed, no password), into the installation folder. This is what makes image-based systems such as
**Bazzite** and **SteamOS** convert without a container. If the kit cannot be downloaded, the
system's own build packages are used when they are all there ([LINUX.md](LINUX.md) names them).
We have not tested Bazzite or a Steam Deck ourselves; a player reports that Bazzite works well
(December 2026).

**Any distribution (per-user `.run` installer):** download
`Retro-Recomp-<version>-linux-x86_64-install.run` from the same release. Browsers
remove the execute permission from downloads, so a double-click does nothing:
run it in a terminal as your normal desktop user, **without sudo** (the
installer refuses sudo, since it installs in your home folder):

```sh
bash Retro-Recomp-<version>-linux-x86_64-install.run
```

Confirm installation in `~/.local/opt/Retro-Recomp`. The installer checks its
payload and the native converter before installing, then adds **Retro-Recomp**
to your applications menu with its icon. To choose another new, writable folder:

```sh
bash Retro-Recomp-<version>-linux-x86_64-install.run --prefix "$HOME/Applications/Retro-Recomp"
```

`--yes` skips the confirmation for unattended installation. Re-running the
installer in its existing installation folder keeps your data. A folder without
the installation marker is refused to avoid taking over an unrelated directory.
The installer needs Bash, the usual GNU utilities and **glibc 2.38 or newer** ([how it was read](LINUX.md)). On X11 the window
needs `libxkbcommon-x11`, which most desktops have ([if it does not open](LINUX.md));
the native application is checked on **Debian 13 x86-64**. Other distribution
baselines and ARM64 remain unqualified. Python is included in the converter.

To uninstall while keeping all games, settings and learning data:

```sh
"$HOME/.local/opt/Retro-Recomp/uninstall.sh"
```

Use your chosen prefix instead if you installed elsewhere. The uninstaller
removes its managed program files, the unpacked copy in `~/.cache/Retro-Recomp`
(unless another installation runs from it) and the matching application-menu entry, and
keeps your games, settings and discoveries. In a terminal it also asks
`Also remove the build tools and compiler caches (size)? [y/N]` (default No):
Yes removes `datas/tools`, `.deps` and `.build` under the installation folder
and nothing else, and never follows a symbolic link. In a script, add
`--purge-tools` to remove them, otherwise they are kept:

```sh
"$HOME/.local/opt/Retro-Recomp/uninstall.sh" --purge-tools
```

Close the converter and any conversions before installation or uninstall.

### Removing the build tools and compiler caches from the application

Whatever the installer, **Options > Disk space** has a second action,
**Remove build tools and caches (size)**, after the removal of leftover
per-game build folders. It asks for confirmation, then removes `datas/tools`
(Retro-Anvil: the compiler, CMake, Ninja, SDL2, and Git on Windows), `.deps` (engine sources,
SDL2, translators) and `.build` (shared caches, leftover projects) from the
installation folder, and keeps games, settings, discoveries and covers. It is
the way to free this space before removing the Debian package, and it is
offered only by an installed application (not by a copy run from a project's
`Export` folder or from the sources). The next conversion offers to install the
missing tools again, then prepares the shared pieces (a few minutes).

## Updates and existing portable data

Use **Check for updates** inside the installed application. When a newer
version exists, the dialog shows what changed since your version (the
published release notes of every skipped version, in English) before you
choose to download it. The Windows installer shows the same notes before
installing. When the window opens, the converter also looks quietly (at most every
6 hours, downloading nothing) for a new version and a new shared base, and shows a
dot on the button, and it reads the developer's short message to players, if there is one,
shown in the log panel (a plain request to retro-recomp.com that sends nothing about
you or your games); **Options › General › Check for updates at startup** turns that
off. The update downloads the
matching native converter, checks size, SHA-256, architecture and version, then asks
**Restart** or **Later**; Restart replaces the application and the base copy of the same release
(`Retro-Recomp-base.zip`, beside it) and restarts it (during a conversion, the question waits for its end). Every
download that runs in the background (the update, the shared base of paths, the build tools) shows as a line with its bar
in the toolbar, between its two groups of buttons, and the window stays in use; its × stops it and keeps nothing of it
(the build tools have none: a conversion asked meanwhile waits for them). You do not need to download the
installer again for a converter update. The install location and shortcuts remain
unchanged. An installed current version offers no update to itself. If you close the window while an update runs, it
asks first; the update then stops at its next step, and what is installed stays as it is.

Settings, favorites, cards, downloaded covers and compilation observations stay
in `datas` in the installation folder; generated games default to `Games` there.
The installer and updater preserve these directories, including your private
compilation library. Uninstall also leaves them in place (only the build tools
and compiler caches can be removed with it, when you ask). Back them up if needed.

An existing portable installation is not imported automatically. You can keep
using it, or close both copies and copy its `datas` and `Games` into the new
installation before first use. Leave your ROMs where they are. Set per-machine
ROM/export folders in Options (when Reconvert cannot find the original ROM, it takes it back from the game
[itself](COMPILED_GAMES.md#finding-a-source-again) where it can, else asks for the machine's ROM folder and
remembers it); rescan games or repair
paths after moving them.
Do not share compiler caches between Windows and Linux.

### Beta versions

From 1.15.0 on, we can publish a **beta** between two releases, for the players who want to try what comes next. You get none unless you ask for it:
**Options › General › Test versions (beta)**, off by default, adds them to what **Check for updates** and the look at startup offer you.

- The number says what it is: `1.15.1-beta.2` is the second beta of 1.15.1. It has been tested less than a release, and your reports are what it is for.
- With the box ticked, you are offered each newer beta, then the release it prepares.
- You can untick it at any time: no beta is offered or installed any more, and the converter never goes back to an older version. You keep the one you have until the next release.
- As with any new version, some games may have to be converted again.
- The versions before 1.15.0 do not know the betas and are never offered one.

## Build installers

First build and audit the native converter for the target OS. The installer
builder copies only that binary, the app icon, notices and installation guide;
it never collects a directory of local exports or user data.

Windows uses [Inno Setup 6.7.3](https://jrsoftware.org/isdl.php), with
[`PrivilegesRequired=lowest`](https://jrsoftware.org/ishelp/topic_setup_privilegesrequired.htm)
for per-user installation. Run on Windows:

```powershell
python -B tools/package_installers.py --target windows --version <version> --executable Export/Retro-Recomp.exe --output .build/installers --iscc "path/to/ISCC.exe"
```

Build the Linux installer on Linux, using the already audited native binary:

```sh
python3 -B tools/package_installers.py --target linux --version <version> --executable Export/Retro-Recomp --output .build/installers
```

Launchers follow the [Desktop Entry specification](https://specifications.freedesktop.org/desktop-entry/latest-single/).
The `.audit.json` next to each built installer records its SHA-256 and each
payload file. Release checksums cover the installers as well as the portable
assets. Build tools and private audit receipts are not release assets.
