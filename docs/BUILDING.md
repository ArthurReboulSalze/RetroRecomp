# Build and run

Prebuilt per-user installers are available for Windows and Linux; portable
downloads remain available. See [installation and installer builds](INSTALLING.md).

Release 1.1.6 retains portable collection paths and repairs older copied
inventories in a background task when opening Compiled Games. A complete scan
cleans confirmed missing entries. This is collection metadata only; existing
games need no regeneration. See [compiled games](COMPILED_GAMES.md).

## Collection data in 1.1.5

Both systems keep the collection, favorites, optional ROM folders, covers and
manually requested game summaries in private `datas` beside the converter.
These files are excluded from source snapshots and converter packages.
See [compiled games](COMPILED_GAMES.md) for locations and regeneration behavior.

## Credits music in converter packages

Both converter packaging scripts build a small native MOD player with CMake and
a C compiler. `python tools/build_credits_audio.py` downloads hash-verified,
pinned libxmp-lite and miniaudio sources; packaged users need no compiler or
separate audio player. Three original ChipLoom MODs and the player are embedded
in the converter, never in generated games. See [credits](CREDITS.md).

After building, `python tools/credits_selftest.py` checks the actual decoder (the bundled tracks, PCM identical to the full
libxmp); `--device` also checks playback, mute and shutdown.

## Linux x86-64

The first Linux package has bounded witnesses for all seven machines on
Debian 13 x86-64: Master System, Game Gear, Game Boy, NES, Mega Drive, Super
Nintendo and Neo Geo. Native/reference checks, language persistence and selected
fresh-process state checks pass; this does not qualify every cartridge. This is
not an ARM64 qualification. Build and run on Linux itself;
WSL is unnecessary. Keep the
Linux source workspace and caches separate from Windows. A target marker rejects
reuse of caches belonging to another OS/architecture.

Install CMake, Ninja, pkg-config, a C/C++ toolchain, Rust (Cargo, for the window), Python 3.11+ with venv/dev,
and development headers for X11/Wayland, ALSA/PulseAudio, udev, OpenGL, DRM/GBM and
DBus. The SDL2 source revision remains pinned and is built locally. Use a Python
virtual environment for `requirements.txt`: Debian 13's system Pillow 11 does
not satisfy the current Pillow >=12 requirement.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python RetroRecomp.py setup
.venv/bin/python RetroRecomp.py gui
.venv/bin/python RetroRecomp.py convert "/path/to/your-game.sms" --output Export/Games
```

The game is an executable ELF, with its ROM, SDL2, menu font and notices embedded.
It needs compatible Linux system/display/audio libraries, with no Python or
compiler required to play. Validated Linux x86-64 game ELFs, X68000 games
included, are packed with the bundled UPX 5.3.1, like Windows games (below).
The converter supports manual GitHub updates. `--credits` prints the game notices. Settings,
quick states and shutdown-only fallback hints use `datas` beside the game.
Source usage exports to `Export/Games/<console>`.

**Processor and memory** (`retrorecomp/core_budget.py`). The conversions running at once share the logical CPUs: at the
start of each phase a conversion gets the CPUs divided by the conversions running then, for its compiler tasks and for
its own side-by-side runs, so a game converted alone, or the last one of a batch, uses the whole PC. The free memory
bounds both (512 MB per compiler task: clang's largest process measured 737 MB, on one CPS-1 unit).
`RETRO_RECOMP_BUILD_JOBS` still sets the compiler tasks, within that share. How many games convert at once is automatic
by default (one per processor core, half the logical CPUs); you may choose any number up to the logical CPUs, within 1 GB
of memory each. A game also waits before it starts until the memory has room for it beside the ones running (1 GB for the
8-bit machines, 2 GB for the 16-bit machines and the computers, 4 GB for the others: a CPS-2 conversion measured 2.9 GB),
and at most four Nintendo 64 games run at once (one graphics card).

Release 1.1.3 adds interrupted-batch recovery. On reopening the
converter, unfinished rows are restored without reading their ROMs or starting
conversion automatically. Press Convert to resume, or Convert selected to process
only the chosen rows. Other recovered rows remain available after closing.
Remove/Clear retires them. Small checkpoint files wait in the converter's private
`datas/pending-batches` until their run is over (since 1.20.0 they are then deleted);
they contain paths and progress, never ROM copies.

Linux games request VSync by default, keeping the machine's clock limiter; since
1.7.7 the options page's **Sync to display** row may lock a game to the screen's
refresh or turn VSync off (Free, Variable refresh), as on Windows
([HOST_KIT.md](HOST_KIT.md#d30), D30). `SDL_RENDER_VSYNC=0` is an explicit
diagnostic override: the game then leaves VSync alone and is never locked. Window managers and
display drivers still determine physical presentation; a renderer flag alone
does not prove tear-free output. Menus draw plain ASCII with the public-domain
Misc Fixed 10x20 bitmap in 5 x 10 cells, scaled to the window by area coverage (6x10 at 1x);
games carry no glyph table. The converter uses process-private
font subsets; it does not install system fonts. See [languages](LANGUAGES.md).

Cover lookup and offline reuse share the Windows pipeline. Source usage caches
downloads in `Export/datas/BoxArt/<console>/Downloaded` and associations in `Saved`.
The game's window icon is embedded in the ELF. Linux file managers and app menus
use a `.desktop` launcher whose `Icon` references a PNG; the raw ELF does not have
a Windows Explorer-style file icon. Exports now create that launcher and a local
PNG in `datas/launchers`; the ELF stays visible beside it (since 1.7.6: GNOME Files
does not start a `.desktop` file outside the menus, and the line earlier versions
wrote in `.hidden` is taken out again). Existing current exports can repair their
launcher without recompilation. The launcher uses absolute paths (no relative
form works on every desktop); after the folder is moved, start the game once from
its ELF and it writes its own launcher again for the new place (1.7.6, games of
the host kit). Optional API credentials use the desktop Secret Service keyring;
public cover sources need no API account. See [LINUX.md](LINUX.md).

Useful target-native checks (an optional `--rom` is a private supplied witness):

```sh
.venv/bin/python -m unittest discover -s tests
.venv/bin/python tools/linux_sms_selftest.py --rom "/path/to/your-game.sms"
.venv/bin/python tools/runtime_feedback_selftest.py
.venv/bin/python tools/gamestate_selftest.py
.venv/bin/python tools/gamestate_selftest.py --pal
.venv/bin/python tools/frame_stop_selftest.py
.venv/bin/python tools/language_selftest.py
.venv/bin/python tools/nes_ppu_selftest.py
.venv/bin/python tools/nes_machine_selftest.py
.venv/bin/python tools/neogeo_board_selftest.py
```

The Linux prototype preserves the mandatory native/reference and strict checks.
Matching those checks does not establish full-game coverage, physical hardware
fidelity or measured controller/audio latency. The current development host is
Debian 13/glibc 2.41; older distributions require separate build/compatibility work.

## Retro-Anvil

Retro-Anvil is the converter's own build kit (1.15.2): what compiles a game, pinned, kept in `datas/tools` beside the
converter, installed without administrator rights or sudo (`retrorecomp/anvil.py`, a build input).

| | Windows x64 | Linux x86-64 |
|---|---|---|
| Compiler | llvm-mingw 20261006 (clang, lld, `windres`, UCRT) | Zig 0.17.1 (`zig cc` / `zig c++`: clang, lld, libc++), aimed at `x86_64-linux-gnu.2.28`, CPU `baseline` |
| CMake, Ninja | 4.4.4, 1.13.2 | 4.4.4, 1.13.2 |
| SDL2 | prebuilt static 2.32.10 (`core.SDL_REV`), same compiler and settings as the converter's own build | prebuilt static 2.32.10, X11, Wayland, ALSA, PulseAudio, KMSDRM, Vulkan, udev, D-Bus loaded when a game starts (`SDL_*_SHARED`) |
| Also | MinGit, when git is missing | the X11 headers a game includes (Xlib, XInput2, Xfixes, xorgproto), `pkg-config`, `cc` `c++` `ar` `ranlib` `strip` wrappers, a `git` front |
| Fetched as | the upstream archives (llvm-mingw, CMake, Ninja), plus `retro-anvil-sdl-1-windows-x86_64.zip` | one archive, `retro-anvil-1-linux-x86_64.tar.xz` |
| Compiled-code cache | ccache 4.14.3 from ccache's release | ccache 4.14.3 (static build) from ccache's release |

The kit's own two files are the assets of one release per kit version of its own repository, [RetroRecomp-anvil](https://github.com/ArthurReboulSalze/RetroRecomp-anvil) (tag `anvil-1` for kit 1), independent of the converter's releases; each holds the licence texts of everything in it (`licenses/README.md` in the Linux archive, `NOTICE.md` in the Windows one). Every archive is pinned by size and SHA-256 in `anvil.py`, `toolchain.py` and `object_store.py`; an unpacked kit is moved into
place only after it has compiled and run a C and a C++ program (on Linux through CMake and Ninja, linked with its SDL2).
`RETRO_RECOMP_ANVIL_ARCHIVE=<file>` installs from a local copy instead of the download (the release check, offline use).

**Why glibc 2.28.** A game built on a recent system with its gcc asks for that system's glibc (2.41 on Debian 13) and does not
start on an older one. Zig carries the headers and symbol lists of every glibc, so the kit aims at a fixed one: 2.28, the floor
of manylinux_2_28 (RHEL 8, Debian 10) and of the Steam Linux Runtime 2 « soldier »; SteamOS 3, Bazzite and the Steam Linux
Runtime 3 « sniper » (2.31) are above it. Lower gains nothing (the converter itself needs 2.38, [LINUX.md](LINUX.md)) and takes
functions the engines use (`memfd_create` 2.27, `getrandom` 2.25). The CPU is plain x86-64, as with gcc: Zig's own default
would be the converting PC's processor. Before a game the kit built is published, the batch reads the glibc versions its
program asks for (`anvil.check_glibc_ceiling`, from the ELF's `.gnu.version_r`, before packing): above 2.28, nothing is
published and the error names the version, so a system library or header that leaked into a build never reaches a Steam Deck.
The games of the kit measured ask for 2.27 at most; the same games built by Debian 13's gcc ask for 2.38.

**Which compiler builds.** Windows: Retro-Anvil, or Visual Studio when asked for by name (`RETRO_RECOMP_TOOLCHAIN=msvc`).
Linux: Retro-Anvil for every machine when it is installed; the system's compiler and packages only when the kit cannot be fetched
(offline, an ARM computer) or when asked for by name (`RETRO_RECOMP_TOOLCHAIN=system`); `RETRO_RECOMP_TOOLCHAIN=anvil` refuses
to fall back. Each one keeps its own build folders (`-llvm`, `-anvil` suffixes) and its own SDL install key (the kit's carries its
number: a new kit's SDL2 is never mistaken for an older one).

**What a source may include on Linux.** The kit gives the headers of the C and C++ libraries, of Linux, of SDL2 and X11 (`tests/anvil_kit_headers.txt`), and never reads the system's: a
header that only a development package brings (`<GL/gl.h>`, `<alsa/asoundlib.h>`) stops the conversion on every player's PC. `tests/test_linux_headers.py` checks it from any computer, without a ROM: our own
sources for every machine, and everything a machine's Linux build compiles, its upstream included, for those in its table `MACHINES` (the Nintendo 64), where the checkout is in `.deps`. A machine with a CMake project joins with one function that names it.

**The prebuilt SDL2.** `platforms.sdl_install()` is where every machine finds SDL (installs in `.deps/SDL-installs`, beside the
source checkout `.deps/SDL` and never inside it, so that a prebuilt one placed first never stops the clone; the
build folders stay in the checkout); when the SDL of the current settings
(`sdl_install_key`: revision, flags, toolchain) is missing and the kit holds one built for exactly that key, it is copied there
with its marker written last, and nothing configures or compiles SDL. Measured before (15 December 2026, development timings on
a 24-thread PC): the SDL configure took 102 to 106 s and its build 11 s with llvm-mingw, 72 s and 9 s with Debian's gcc, out of
about 162 s for a first Master System conversion on Windows. Measured after, PC quiet (16 December 2026, development timings,
Alex Kidd, cold: no SDL, no translator, no project, an empty library, the compiled-code cache off, sources already on disk):
20.2 and 20.5 s with the prebuilt SDL2, 135.9 and 139.2 s when the converter builds it. Two builds of the Windows library from two folders differ only in
each object's COFF time stamp, which no game keeps (`--no-insert-timestamp`). `RETRO_RECOMP_PREBUILT_SDL=0` turns the
prebuilt SDL2 off on both systems: SDL is configured and compiled again as before, which gives the same library. The window's
status query never downloads the Windows one; the first conversion or the tools install does.

**The git front.** The kit puts its own `git` first on PATH: a short script that hands the command to the converter
(`RetroRecomp.py _anvil-git`, `retrorecomp/anvil_git.py`), so that a Linux system without git (SteamOS) can convert. It carries
out only what the converter's modules use (clone, init, remote add, fetch, checkout, update-ref, rev-parse, status, cat-file,
submodule update, ls-tree, clean, apply, archive, describe; `tests/test_anvil_git.py` fails when a module starts using another)
and serves each pinned commit from GitHub's archive of it, without history (SDL: about 9 MB instead of 160 MB). When the
system has git, the front hands it a checkout git made, a new `git init` and any revision the sources file does not record
(a pin that moved before the file was written again: the checkout becomes a git repository of the same remote), with the
`-c` options it was given; without git, that revision is refused and nothing is changed. `assets/anvil-sources.json` records, for each pinned commit and its submodules, the digest of the
tree `git archive` gives (paths, links, executable bits, bytes): an archive that gives another tree is refused and nothing is
changed. `tools/retro_anvil_sources.py --deps <a .deps at the pins>` writes it again after a pin moves. `tools/retro_anvil_apply_check.py`, run where git
is installed, applies every patch series the converter carries (ScummVM's, the Saturn's) with git and with the front on two copies
of the pinned tree and compares them, tries the cases where a lenient `apply` would part from git (line ends, a missing last
newline, git's rule that a hunk at line 1 matches at the start of the file and one with no trailing context at its end), and
lists the pinned upstreams' `export-ignore` and `export-subst` attributes, which a GitHub archive follows (none on 16 December
2026: the same trees, every case alike). A checkout git made
is handed to the system's git unchanged. `git apply` of the front applies text patches exactly as git does (checked on the ten
ScummVM patches: the same 33 files).

**What a Linux game built with the kit is** (Alex Kidd, 15 December 2026): compiled by clang 22.1.8 (Zig 0.17.1), it asks for
`GLIBC_2.27` at most and needs only `libc`, `libm`, `libpthread` and `libdl`; the same game built with Debian 13's gcc asked for
`GLIBC_2.38`. Programs are linked stripped (`-Wl,--strip-all`, as Windows' `-s`): Zig's runtime carries debug sections, and
`zig objcopy` cannot strip these programs afterwards, so the kit's `strip` has nothing left to do. Nothing of the converter
reads a game's symbols.

**A SteamOS-like check, not a Steam Deck test** (15 December 2026): five games built with the kit (Master System, Mega Drive,
Super Nintendo, Game Boy Advance, NES; their raw executables, before UPX) were started by the loader of the Steam Linux Runtime 3
« sniper » with its libraries only (glibc 2.31), hidden and without sound: each ran its 600 frames, and its pictures were the
same as on Debian 13. The same Mega Drive game built with Debian's gcc does not start there (it asks for `GLIBC_2.38`). Not
covered: X11, Wayland, sound and pads (SDL loads them when a game opens them; the check used SDL's dummy drivers), and a real
Steam Deck.

**LLVM's compiler-rt builtins.** Zig's own `compiler_rt` is one object that also defines `memcmp`, `bcmp`, `memcpy`, `memset` and
libm functions (`sin`, `exp`, `log`...). A program that needs any helper only it defines (libc++'s 128-bit division, `__divti3`)
pulled that object, and its copies then replaced the glibc's in the whole program: measured on a Game Boy game, the validation ran
24 times slower (99 % of the time in Zig's byte-by-byte `bcmp`), and math routines other than the libm's could change results. The
kit therefore carries LLVM compiler-rt 22.1.8 (the version of Zig's clang) built by itself, one function per archive member and no
libc function, and its `cc` and `c++` append it to every link, so the helpers come from it and the glibc keeps its functions; the
recipe checks it on a C++ program that needs `__divti3`. The profile runtime of the same source is in the kit too (`-fprofile-instr-generate`).

**Link-time optimisation and profiles on Linux** (1.15.2). The Mega Drive (and the 32X through it), the Super Nintendo and the
NES optimise their hardware code across files and with the profile of a short training run on the game. That step used to be
gcc's on Linux and clang's on Windows (`console16_optimization`, `nes_runtime`, `nes_optimization`); since 1.15.2 the clang step
runs on Linux too, with the kit's `llvm-profdata` (LLVM 22.1.8, built by the recipe) and its profile runtime (the wrappers add
`-u __llvm_profile_runtime`, and uncompressed names, which the kit's zlib-free `llvm-profdata` reads). The Windows-only options
(COFF time stamps, lld's call-graph sort) stay under `WIN32`: Windows games are byte for byte what they were (checked on Sonic and
Super Mario Bros.). CMake's archiver for link-time optimisation is the kit's `ar` (LLVM's), named to CMake (the Neo Geo's hardware
library).

**Speed of the games** (16 December 2026, WSL Debian 13 on the reference PC, published games, 600 frames, pinned to one core:
development timings, not [PERFORMANCE.md](PERFORMANCE.md) figures). Same pictures and evidence on both sides; gcc with its LTO and
profile where the machine has them, the kit with clang's (kit 1). The five games marked *quiet*: PC quiet, normal priority, seven
pairs taken in turn after a warm-up pair, gcc then the kit, nothing else running beside them; the ratio is the median of the
pairs' ratios, with their lowest and highest. The others: PC not quiet, medians of five runs, each side in a row.

| Game | gcc (ms per frame) | Retro-Anvil (ms per frame) | Ratio |
|---|---|---|---|
| Super Nintendo, Super Mario World (profile, quiet) | 5.162 | 4.148 | 0.80 (0.78 to 0.83) |
| NES, Super Mario Bros. (profile, quiet) | 1.246 | 1.189 | 0.96 (0.91 to 0.99) |
| Mega Drive, Sonic the Hedgehog (profile, quiet) | 2.185 | 2.179 | 1.00 (0.98 to 1.00) |
| Master System, Alex Kidd | 0.423 | 0.414 | 0.98 |
| PC Engine, Bomberman '93 | 2.991 | 2.992 | 1.00 |
| CPS-1, Final Fight | 1.076 | 1.099 | 1.02 |
| Game Boy Advance, Kirby: Nightmare in Dream Land | 1.637 | 1.679 | 1.03 |
| Neo Geo, Metal Slug (quiet) | 2.226 | 2.375 | 1.07 (1.05 to 1.09) |
| Game Boy, Kirby's Dream Land (quiet) | 0.595 | 0.649 | 1.09 (1.03 to 1.12) |

Before the profile step reached Linux, the kit's Sonic cost 4.25 ms and Super Mario World 8.33 ms (1.93 and 1.62 times gcc's).
The Game Boy and the Neo Geo have no profile step on Linux on either side; the Neo Geo's Windows clang profile
(`neogeo_optimization`) could follow the same way.

**Not shipped prebuilt, on purpose:** the translators (SmsRecomp, GenesisRecomp, NESRecomp and the others). They are built from
the pinned engines with Retro-Recomp's own patches, which are game inputs; a prebuilt copy would tie the kit to every patch.
They take a few seconds each.

## Windows x64 prerequisites

**Packaged converter:** before the first conversion, Retro-Recomp checks for
Git and a C/C++ compiler and offers to install what is missing, with a progress
window. Everything goes into `datas/tools` beside the converter, without
administrator rights: a portable MinGit (40 MB), and the build tools, pinned and
SHA-256-checked: llvm-mingw 20261006 (clang and lld with the MinGW-w64 headers
and `windres`, UCRT variant), CMake 4.4.4 and Ninja 1.13.2. The download is about
245 MB and 380 MB are installed once the unused parts (32-bit and ARM targets,
Python, debugger) are left out. Every machine uses the same tools, and none needs
Rust any more (Super Mario World uses the generic SNES analysis since 1.4.1).
Games built this way need Windows 10 or later (UCRT). Nobody needs Visual Studio:
since 1.7.8 the converter builds only with these tools, even when Visual Studio is
installed (before, it fell back to an installed Visual Studio, a toolchain no check
runs with, and a player's Game Boy Advance recompiler came out as a Debug build).
Visual Studio Build Tools is used only when asked for by name,
`RETRO_RECOMP_TOOLCHAIN=msvc` (a developer's choice, and the CI's Windows runner,
which has no portable tools); the two never share a build folder, and switching
rebuilds. Source usage keeps the list below.

With the portable tools, a Super Nintendo game (since 1.6.5 a Mega Drive game too) is built twice: once with clang's
instrumentation and ThinLTO, run for 1,800 frames of the standard play route
(a private training run, nothing of it is kept but a 400 KB profile in the build
folder), then again with that profile and ThinLTO. It is the clang counterpart
of the Linux profile-guided build and changes how fast the same code runs, not
what it does (`RETRO_RECOMP_PGO=0` switches it off; Visual Studio keeps the ordinary build). The
Game Boy, the Game Boy Color, the Master System and the Game Gear use a profile recorded once for the runtime their games share (`native/sms_runtime.profdata` for the two Sega consoles;
`retrorecomp/gameboy_pgo.py`, `retrorecomp/sega8_pgo.py`), only with the compiler and the sources it was recorded with; the other machines keep the ordinary build. The Mega Drive gain is not measured yet. Measured on a Ryzen 9 3900X: 44 to 57 % less host time per frame
in Super FX gameplay and in F-Zero, see [SNES_SUPERFX.md](SNES_SUPERFX.md#host-cost-26-october-2026).

A NES game gets the same kind of build for its machine core, with a safeguard of its own: the plain build is made and kept first,
and the profile-guided one is exported only when it gives the plain build's per-frame hashes and cycle counts over 1,200 frames of a
fixed input, else the plain build is exported with the reason (`retrorecomp/nes_optimization.py`; [NES.md](NES.md#runtime-performance-the-linux-and-windows-builds)).
`RETRO_RECOMP_PGO=0` switches it off there too.

- Python 3.11 or newer for source usage (release built with 3.14.5).
- Git on PATH.
- Rust (Cargo) for source usage only: it builds the converter's window once ([the window](#the-window)).
- The portable build tools above (installed by the converter on first use). A developer
  may ask for Visual Studio Build Tools 2022 instead (`RETRO_RECOMP_TOOLCHAIN=msvc`,
  x64 C++ tools, CMake and Windows SDK); the converter never picks it by itself.
- Internet for first-time dependency setup; optional for missing-cover lookup.

The packaged converter includes Python. Generated games include their runtime
and SDL2 and do not need a development environment to play.
The converter bundles UPX 5.3.1 and compacts each validated game executable
before replacing the previous export, then has UPX test it. On Windows
(`assets/tools/upx.exe`, `-9 --compress-resources=0 --compress-icons=0`; `--lzma` from 1.6.7 to 1.8.x) every
machine is packed; resources stay readable. On Linux x86-64
(`assets/tools/upx-amd64_linux`, `-9`) every machine is packed too, the X68000
included. Both
binaries are the unmodified official builds of the v5.3.1 release, checked by
SHA-256 before each use (`retrorecomp/packing.py`): the Linux one is `upx` from
`upx-5.3.1-amd64_linux.tar.xz` (archive
`a559745c9de96101f77cab4a71c396556181b748fcade73e51cc5a6268dcecad`, binary
`8cdbad936829094c42bec43270e94449e2e45c0dea9b263bb539b23fe63af1e1`). Each
converter carries only its own packer. Neo Geo and CPS-1 replay their routes
on the packed executable; the other machines validate the build before packing.
UPX restores the same program in memory at start-up: Linux games still find
their folder through `/proc/self/exe`, and the Neo Geo MVS/AES switch re-runs
the same file. No game reads its own file: an X68000 game's disks, IPL and font
ROM are linked into the program (`retrorecomp/resources.py`), restored by UPX
with the rest and copied from memory to `datas/games/x68-<identity>`; on Windows
they are PE resources, read from memory too. A Linux ELF packs its marker with
the rest of the program, so a Linux game moved without its `datas/reports` is no longer recognized by its
content (like Master System, Game Gear and Game Boy games on Windows); it is
then kept, never overwritten. Packing is a build input: changing it rebuilds
exports without rediscovery ([compilation library](COMPILATION_LIBRARY.md)).
**The call filter on Windows (1.6.7).** Before it compresses the x86-64 code, UPX replaces the relative operands of
E8, E9 and 0F 8x bytes by absolute addresses (its "call trick" filter, id 0x49 for win64/pe), which shrinks a game by 1 %
to 25 %. The filter needs one spare byte value that is the first operand byte of no such byte whose target leaves the code,
and every such byte counts, also inside other instructions and tables. A few MB of code can use up the 256 values
(Super Mario Land of 1.6.6: 1.5 KB more code, no value left, UPX chose no filter, the packed game grew from 1.33 MB to
1.65 MB). `retrorecomp/packing.py` runs UPX's own scan on the build (`call_filter_length`); when the whole code has no
spare value it writes the longest length that has one in the SizeOfCode field of the PE header (UPX bounds its filter by
that field; the delivered file carries UPX's own SizeOfCode, the patched value exists only in UPX's input and in `upx -d`
output) and packs; the packed file must pass `upx -t` and `upx --fileinfo` must show filter 0x49, else (or if the staged copy
cannot be patched) the build is put back and packed exactly as before. The report's `packing.call_filter` says when it was used. The packer and its flags are unchanged. Builds whose longest filterable part is under a
quarter of the code (the NES, 10 MB or more of code) are packed as before.
**LZMA, a reproducible link and a manifest on Windows (1.6.7).** Three standard choices, none of them an antivirus
measure. (1) Windows games were packed with UPX's LZMA method from 1.6.7 to 1.8.x (`--lzma`, `packing.WINDOWS_METHOD`):
about 14 % smaller than NRV on average and packed about twice as fast, for a start that decompresses longer. Since 1.9.0
both systems use UPX's default NRV method (`packing.WINDOWS_METHOD`, `packing.LINUX_METHOD`): on the reference PC LZMA saved
4-23 % of the file but cost 60-260 ms more at every start (`python -B tools/startup_cost.py` measures both; it needs a quiet
PC). The report's `packing.method` says `lzma` or `nrv`. (2) The portable linker writes 0 instead of the link time in the PE header
(`-Wl,--no-insert-timestamp`, `toolchain.LLVM_LINKER_FLAGS`), so the same game built twice, in any folder, is byte for byte
the same file; the static SDL2 is built with `-ffile-prefix-map` so that its source folder is written `SDL` in the library (three
SDL files keep their name for assertions), and the install and the build folder are named after a key of the revision, the build flags and the toolchain
(`.deps/SDL-installs/install-llvm-<key>`, `platforms.sdl_install`), so that an SDL built another way is built again beside the old one, once, and never
kept silently, overwritten or deleted (the `convert` and `batch` commands do it once, before the workers start). (3) Every Windows game carries an application manifest (`metadata.MANIFEST_XML`, resource 1 of type 24, in the
resource script; not for the Visual Studio fallback, whose MSBuild embeds its own): it runs as the user who starts it, names Windows 7 to 11, and states the per-monitor DPI awareness the
host already asks SDL for at start (`SDL_HINT_WINDOWS_DPI_AWARENESS` "permonitorv2"). Since 1.20.0 it also asks for the UTF-8 code page
(`activeCodePage`, Windows 10 version 1903 and later; an older Windows ignores it): the engines open files by UTF-8 names with narrow calls, which
missed a folder with an accent. One thing must not follow it, the settings file shared with other games (`rr_ini_get` and `rr_ini_set`, `native/platform_io.h`,
keep it in the PC's own code page). ScummVM has a manifest of its own, given the same line by its patch 0011. Nothing else is asked. Whether any of this
changes what an antivirus says about a game is not demonstrated. When UPX fails on a Windows game with a sign of an
antivirus that removed its output (`IOException`, `Invalid argument`, ...), the validated build is put back and the very same
command runs once more after 5 seconds (`packing.DEFENDER_RETRY_WAIT`; once per packing); if it fails again the game is published unpacked as
before. No other option or form of the file is tried to get past a detection.
**Compress games (1.6.6).** Windows Defender's machine-learning detection sometimes mistakes a
freshly built, UPX-packed game for a threat (`Program:Win32/Contebrew.A!ml`, a false positive).
The global option **Options > Conversion > Compress games** (preference `compress_games`, on by
default) and the switch `--no-compress` of `convert` and `batch` (`--compress` forces it on for
one run; without a switch the saved option applies) turn the compression off: UPX is not run,
each game is published exactly as built and validated (3 to 4 times larger, the same program),
and the conversion log says "Published uncompressed: the player turned the "Compress games"
option off" for each game, with `packing.packed` false and `packing.unpacked_reason` in the
report. The Neo Geo, CPS-1 and X68000 packed replay then replays that unpacked file against the
reference (delivered file kind `unpacked`, the comparison line says "unpacked"). The option
applies to the conversions started afterwards and does not enter a game's request signature: a
game that is up to date is not rebuilt because it was switched; use **Force regeneration** or
`--force` to publish it again.
A Neo Geo or Game Boy Advance game needs no BIOS file: NeoFree BIOS and emibios are in the converter. A player's own archive is used when chosen, never downloaded.
The UPX license and packed-executable exception are in
[licenses/UPX.md](../licenses/UPX.md).

### Linux game compression

Measured on the Debian 13 build machine (4 cores), one game per machine, quick
scan level, 25 October 2026. Each game was converted by the commit before this
change (uncompressed) and again by this change (compressed, full conversion).
`upx -d` of every compressed game gives back, byte for byte, the uncompressed
export of the earlier commit, except the NES one: 136 bytes differ, a 64-digit
key and the ELF build ID, because the NES state key then covered the project folder,
which differed between the two source trees (since 1.6.5, commit `c71038a`, the key no
longer depends on any path). Start-up is the time from
launch to the first visible window under Xvfb, median of 7 runs with a warm
file cache; it includes SDL start-up and is not a latency measurement.

| Machine | Game | Uncompressed | Compressed | Ratio | Start-up, uncompressed → compressed |
| --- | --- | ---: | ---: | ---: | ---: |
| Master System | Alex Kidd in Miracle World | 5,954,280 | 1,890,160 | 0.32 | 235 → 208 ms |
| Game Gear | Sonic The Hedgehog | 8,401,680 | 2,637,684 | 0.31 | 223 → 207 ms |
| Game Boy | Tetris | 6,326,048 | 1,775,320 | 0.28 | 512 → 506 ms |
| NES | Super Mario Bros. | 10,177,128 | 3,278,740 | 0.32 | 198 → 231 ms |
| Mega Drive | Sonic The Hedgehog | 12,560,192 | 3,555,956 | 0.28 | 414 → 531 ms |
| Super Nintendo | ActRaiser | 36,434,712 | 7,469,468 | 0.21 | 211 → 274 ms |
| Neo Geo (MVS) | 2020 Super Baseball | 21,829,440 | 7,413,940 | 0.34 | 196 → 265 ms |
| CPS-1 | 1941: Counter Attack | 17,560,992 | 4,975,132 | 0.28 | 211 → 294 ms |
| X68000 | Active Shoot | 14,836,976 | 3,756,180 | 0.25 | 121 → 170 ms |
| X68000 | Alien Syndrome | 11,534,544 | 3,307,136 | 0.29 | 115 → 160 ms |

Separately for every game: native validation passed before and after, with
zero interpreted instructions both times (main and audio CPUs); `upx -t`
passes; the compressed game keeps its execute bit and its `.desktop` launcher
is unchanged; it was still running after 10 s under `xvfb-run`. Quick states
between the uncompressed and compressed builds of the same game: a state saved
by one resumes in the other with identical per-frame traces and the same state
size, both ways (`tools/state16_cross.py` for Mega Drive and Super Nintendo,
`tools/neogeo_state_cross.py` for Neo Geo and CPS-1, `tools/nes_state_cross.py`,
`tools/x68000_cross.py --same-compiler` for X68000).
Master System, Game Gear and Game Boy were checked only through their window
(F8 in the earlier build, then F9 and F8 in the compressed one): the state file
has the same size and the game keeps running; the restored frame was not
compared. The Neo Geo AES restart could not be exercised (no AES BIOS in the
test archive); a packed test program re-running `/proc/self/exe` works. CPU
fidelity, hardware fidelity, gameplay and physical latency are not measured by
these checks.

**A game UPX cannot test is published unpacked (1.6.0).** UPX 5.2.0 and 5.2.1 can reject,
with `compressed data violation`, their own default packing of a large ELF at `upx -t` and
`upx -d` although the data are valid and the packed program runs
([upx/upx issue 18937](https://github.com/upx/upx/issues/18937): the test unpacks each block
in place with too little slack; fixed in 5.3.0, released on 28 October 2026 and bundled
since 1.6.2). It showed on the
Neo Geo Metal Slug 3 game (78,476,040 bytes, a 59 MB read-only segment) on Debian 13 with
1.5.6 as with 1.6.0, where the conversion stopped at the packing step; Metal Slug (42.7 MB) and
Gururin (11.5 MB) pack and pass. With a UPX built from the development branch, `upx -t` passes
on the file packed by 5.2.1 and `upx -d` returns the exact original, so the file is valid and
the 5.2.1 test is the false negative. `-1`, `--best`, `--nrv2b`/`--nrv2d`/`--nrv2e`, `--no-filter` and a
stripped file fail the same way. `--lzma` passes the test and gives 40.1 MB instead of 45.1 MB,
but a start takes 2.7 s instead of 0.17 s on a Core i7-6600U (the unpacked file starts in
0.01 s) and the Neo Geo F11 machine switch starts the file again, so it is not used. On Linux,
when UPX cannot pack and test a game, the validated original is put back and published as
built: a larger file, the same program, with the reason in the conversion log (the interface and
the batch command line, once per game) and in the report (`packing.packed` false,
`packing.unpacked_reason`); the Neo Geo `native-validation.json` reads `validated_candidate:
unpacked`. Since 1.6.6 Windows does the same instead of stopping the conversion: Windows Defender's
machine-learning detection (`Program:Win32/Contebrew.A!ml`, a false positive) has removed UPX's temporary output while
it packed freshly built Neo Geo and NES games, which ended whole conversions with "UPX could not compact or verify ...
Invalid argument"; the notice then says the antivirus most likely removed the file. Games that pack and pass are byte for byte what they were: a Master System and a Game
Gear game converted by the commit before and by this change are identical files.

**A compressed copy that fails its replay is published unpacked (1.6.7).** Every conversion replays a compressed copy
of the build on all its routes against the fresh reference (gate G5, `retrorecomp/delivery_evidence.py`). On Linux one
X68000 game builds and runs unpacked and `upx -t` passes, but the compressed copy stopped at start (SIGTRAP, exit
133) at `-9`, `-1` and `--lzma` (a bug of UPX 5.3.0's 64-bit Linux stub, upx/upx#18967, for about 0.27 % of builds, by where the executable segment ends; fixed in UPX 5.3.1, bundled since 1.20.0), and the replay refused the whole conversion. When the replay of a copy that really
was compressed fails (the replay raises, or the comparison does not hold), the compressed copy is kept aside
(`<file>.upx-failed`), the build exactly as built and validated takes its place, the conversion log says "the compressed
copy failed its replay on this system (...); replaying the unpacked build instead", and every route is replayed again on
the unpacked file. The compression is blamed only for a failure that repeats: once the build has passed every route, the
compressed copy is put back and replayed once more on the first route that failed.
- If it fails again, the conversion goes on with the unpacked file (that route is replayed once more on it, so that its
  outputs are the build's) and `packed_reference_match` is true for the file actually delivered. The build is then
  registered with `packing.refuse_compression`, so the publication leaves the same build unpacked (UPX would pack it into
  the same failing file), and the report says `packing.packed` false with the notice "The compressed copy (UPX 5.3.1) did
  not replay correctly on this system, twice (...). It is published unpacked, exactly as built and validated: a larger
  file, the same program." as `packing.unpacked_reason`.
- If it passes, the first failure was not reproducible (a loaded host, a race): the first error is raised with a note and
  a log line saying so ("could not be reproduced (non-deterministic)"), nothing is delivered and nothing is registered, so
  a later conversion of the same build in the same process is compressed as usual.
- If the unpacked file fails too, the first error is refused as before, chained to the second.

A file that has not passed every route is never published. Nothing changes when the file was not compressed (the option
Compress games is off, or UPX already left the build as it was), or when the player stops the conversion. The mechanism
is shared by every machine that replays a compressed copy (not the Super Nintendo); the Neo Geo
`native-validation.json` reads `validated_candidate: unpacked` with the reason. A genuine native mismatch costs one more
replay of every route before the conversion is refused.

The X68000 rows were measured afterwards on the same machine and day: the
uncompressed export by the commit that still left X68000 games as built, the
compressed one by the commit that packs them. `upx -d` of each compressed game
gives back that uncompressed export byte for byte. The headless X68000 state
check used the converter's input route, with a state saved at frame 3,200 and
resumed for 400 frames, and one saved during boot (frame 120) and resumed for
40. X68000 quick states were also exercised through the window, with XTest keys
under Xvfb: F8 in the uncompressed export, then the compressed one, published
over it, loaded that state with F9 (none rejected) and saved again with F8,
same state size. The X68000 start-up times come from a separate probe with the
same definition (median of 7 launches, alternated between the two builds after
one warm-up each; a second pass gave 116 → 168 and 113 → 161 ms): compare them
within a row. Resident memory 13 s after launch differed by less than 4 MB.

```powershell
python -m pip install -r requirements.txt
python RetroRecomp.py gui
python RetroRecomp.py setup
python RetroRecomp.py convert "ROMS/your-game.sms" --no-online-cover
python RetroRecomp.py convert "ROMS/your-game.gb" --no-online-cover
python RetroRecomp.py convert "ROMS/your-game.nes" --no-online-cover
python RetroRecomp.py convert "ROMS/nam1975.zip"
python RetroRecomp.py convert "ROMS/nam1975.zip" --ng-bios "D:/your-bios/neogeo.zip"
python RetroRecomp.py batch --rom-dir ROMS --frames 3600 --passes 3 --no-online-cover
python RetroRecomp.py batch --rom-dir "D:/mixed-a" --rom-dir "D:/mixed-b" --system auto
python RetroRecomp.py batch --rom-dir ROMS --no-overwrite
python RetroRecomp.py batch --rom-dir ROMS --no-compress
```

`batch` applies the shared base before converting, as the window does: a game
whose paths the base qualified for this converter takes the quick check instead
of a discovery. With the "Use the shared base" option (or `--shared-base`) the
local base is first brought up to date, at most once a day; `--no-shared-base`
uses the local base as it is, without the network.

`ROMS` is a local folder for your own ROMs; it is not committed. Source usage
exports to `Export`; build files and dependencies stay in `.build` and `.deps`.
The packaged converter creates `Games` beside its executable. Automatic
identification routes supported ROMs into one subfolder per machine
(`Master System`, `CPS-1`, `Philips CD-i`...); unknown formats are reported and skipped. `--output`
selects another Games root, and `--system ID` (`convert --help` lists the ids) resolves ambiguous
`.bin`/`.rom` dumps when their machine is known to the user. The GUI offers
the same Automatic/manual machine selector and an opt-in custom export folder.
The supported Neo Geo `ng` profile also detects multi-region cartridge ZIPs and `.neo`
containers. To use your own BIOS, choose **My own BIOS** in **Options → Machines → Neo Geo**, select its ZIP and use **Check BIOS**.
The current MVS Europe scope verifies `sp-s2.sp1`, `sfix.sfix`, `sm1.sm1` and
`000-lo.lo` by size, CRC and selected-component SHA identity. Paths inside the
converter folder are saved relatively; external paths are remembered explicitly.
The CLI accepts `--system ng` and `--ng-bios` for single games or mixed batches.
Without `--ng-bios`, and unless "My own BIOS" is chosen in Options, a new game is made with NeoFree BIOS, one of the two
BIOSes bundled in the converter (the other is the Game Boy Advance's emibios); no cartridge is. Locally generated Neo Geo
games embed the selected data and need no separate BIOS file to play.
Optional verified `neo-epo.bin` enables console AES on F11 for compatible
cartridges; no extra firmware means MVS-only output. Switching restarts the game
and isolates saves by mode. Arcade-only cartridges instead show "Arcade Only"
without restarting; conversion retains their mandatory MVS checks.

Batch conversion keeps current exports when their converter/runtime fingerprint,
ROM, options, manual cover, selected BIOS and imported fallback candidates match
the successful export receipt and the EXE's SHA-256. Missing or older receipts
regenerate conservatively. **Convert selected** limits work to selected rows.
**Options → Conversion → Force regeneration of up-to-date games** overrides freshness checks; disabling
overwrite still protects existing games. New unsupported hints are attempted
once per changed set, not repeatedly for an identical file.
Merged ZIP revisions are selected only through matching program/component
CRCs; an unresolved revision is reported, never guessed from a different game.
Batch conversion runs an automatic number of games at once by default, for any
mix of supported machines (**Processor and memory**, above). Set **Concurrent
games** in the window or use `batch --jobs N` (0, the default: automatic).
`--jobs 1` runs sequentially. Stopping waits for
already active games and leaves the rest of the queue untouched.
Each machine's page of **Options** also has its own **Concurrent games** field
(for example 8 for Master System, 2 for Neo Geo, 1 for X68000). Empty follows
the shared value, which stays the default and the overall limit: a machine never
runs more games at once than the shared value. The window applies it by cutting
the queue: machines set below the shared value each run as their own group, all
the other rows stay together with the shared value (with nothing set, the queue
is one group, as before). Groups run side by side while their workers fit in the
shared value (a group waits for room, the first that fits starts), each through
the usual batch, with the queue's order inside a group, one cancel, one
progress bar and one end summary and announcement. The machine's number also
sets how many compiler tasks each of its games gets, so a heavy machine set to 1
or 2 compiles with a larger share. Reconvert from the collection follows the
same per-machine numbers. The command line keeps a single `--jobs`.
**Overwrite existing executables** is enabled by default; disable it to keep already
exported games when running a large batch. Distinct ROM bytes with the same
base title receive region/revision labels from filenames when available, or
version A/B labels. Identical ROM bytes under different names are reported
with the existing name and are not exported as a different game.

Game Boy keeps its all-bank discovery and four coverage scenarios enabled
(boot, left/right play and varied input for tests of at least 750 frames).
**Deep Game Boy validation (slow)** is now on by default: it adds three longer
instruction-by-instruction play comparisons, including varied input, to the
mandatory boot CPU check.
For a faster standard validation, uncheck it under Options → Machines → Game Boy or pass
`--no-gb-deep-validation` to `convert` or `batch`. Native discovery is the same
in both modes; other machines ignore this setting. The conversion log and
report show timings and validation scope.

Game Boy's optimized C generation and reuse of byte-identical generated files
reduce build work without changing native discovery or the CPU comparisons.
An initial conversion still compiles new code; repeat-build timings should not
be presented as cold-build timings. See [Game Boy build evidence](GAME_BOY.md).

## Build folders

Each conversion builds its game in a project folder of its own under `.build`
beside the converter (the project root from source, the converter's folder
when packaged): generated C, object files, the raw executable and validation
runs, about 25 to 110 MB for an 8-bit game and more for 16-bit and arcade games.
Since 1.5.1 that folder is removed once the game is published in the games
folder; a failed or stopped conversion keeps it, as its messages point into
it. Shared caches stay: `.deps`, `.build/native-source`, the NES and Mega Drive
compilers and step decoders, `neogeo-preparation`, `cps1-reference` and the
X68000 SDK bases. Learned paths live in the library under `datas`, so a later
upgrade or reconversion needs nothing from the removed folder; it only rebuilds
from scratch, without the incremental build an earlier folder allowed.
**Options › Disk space** measures the folders left by earlier versions
or by failed and stopped conversions, and removes them after a confirmation.
Only folders named like one game's project are counted (per machine, by the
ROM identity in the name); links are not followed, and a folder used within the
last hour, or locked by a running CPS-1 or X68000 conversion, is kept.

What earlier versions left also goes by itself (`retrorecomp/leftovers.py`, 1.21): once after an update, then every week, an
installation's window removes, in the background and never during a conversion (the command line's too), an update, a game, a
match, a scan of a list or the first start's move of the covers:

| What | When |
|---|---|
| The work folder of a conversion whose game is there | every file in it is older than the game and than the date of its report |
| The work folder of a failed or stopped conversion | untouched for 30 days |
| A removal an earlier session did not end | at once |
| The shared engine of a former version (Amiga, Atari ST, Commodore 64, Nintendo 64, X68000) | untouched for 30 days, no game's folder in it |
| `validation/<route>/vdp.csv` in the reports of the Master System and the Game Gear (a check's trace, read by nothing afterwards) | at the next clean-up |
| Four old copies of the converter's own lists, in `datas` | once what replaced them is there |

Nothing else is looked at: saves, memory cards, quick states, settings, play records, reports, covers, firmware and the library
have no rule. Links are not followed, and a work folder that holds a games folder stays, whole. The log says when it begins to
look (once a version), when it begins to remove and what it freed; Disk space shows the last of these.
A source tree is never cleaned. A process that converts holds `.build/conversions.lock`, which the clean-up asks for before a folder goes.

`--keep-build` on `convert` and `batch` (or `RETRO_RECOMP_KEEP_BUILD=1`) keeps
the folder for the developer checks below. In an installation the automatic clean-up takes it later as any other, unless the window
is started with that variable.

## Compiled-code cache

Since the build project is removed after publication, the next conversion of a game (an upgrade after a release, a
Reconvert) used to compile everything again. The compiled-code cache (`retrorecomp/object_store.py`) keeps what the
compiler made and gives it back only when every input is the same:

- **Objects**, through [ccache](https://ccache.dev) 4.14.3 (GPL-3.0-or-later; a separate program the converter starts
  like the compiler, nothing of it linked into a game). The converter downloads the pinned Windows archive beside the
  portable compiler (`datas/tools/ccache`, checked by size and SHA-256; its minisign signature was checked when it was
  pinned), with the build tools or, for an installation that has them already, in the background at the next
  conversion. Every CMake build of a conversion inherits the launcher (`CMAKE_C_COMPILER_LAUNCHER`, set when the
  conversion starts, `core_budget.enter`). ccache runs in preprocessor mode only: the key of an object is the
  preprocessed text of its file, the options that shape code, the compiler's bytes and, when there is one, the
  profile's bytes. A header that changes always changes the key; a definition the file does not use (the version
  label every game carries, the title) does not, so a new release recompiles `retro_menu.c` and the files it changed.
  Two games share the object of the same file (`CCACHE_BASEDIR`, the `.build` folder, since 1.20.0): the paths ccache hashes
  and gives the compiler are relative to the game's folder. What is shared is the player shell above all, on the machines that
  compile it without a profile of the game: the Super Nintendo and the Mega Drive compile everything with the game's own
  profile, and find none of another game's objects. The published games had the same bytes with the cache and without it (NES,
  Master System and two Super Nintendo games, 22 December 2026, Linux).
- **Compiler profiles** of the Mega Drive and the Super Nintendo (`console16_optimization`): the profile a training
  run measured is kept under the key of the game-side files it was measured on (`profile_key`: the project's sources,
  cartridge and CMake file without the version, title and job count, the host kit and the host files left out, the
  machine, the training length and the pinned toolchain). A build of the same game code (an upgrade whose host alone
  changed) uses it and does not train: a profile only chooses code layout and inlining, and clang compiles a function
  it does not describe without profile data.

A build with the cache gives the same bytes as one without it, cold or warm (measured 1 December 2026 on one game of the
Master System, Mega Drive, PlayStation and X68000, and on main `ba7270f8` on the Super Nintendo too, whose build is
byte-reproducible since spec/snes-repro; quiet-PC figures in [UPGRADES.md](UPGRADES.md#every-machine-the-compiled-code-cache-1120)).
**Options › Disk space** sets it: on by default, one size for the whole cache, 5 GB by default and the
player's choice with no low upper limit (a size larger than the free disk space is said, never refused); the oldest
objects and profiles go first so that `.build/object-store` stays under that size (ccache keeps its objects under 90 %
of it, the profiles under 5 %); « Clear the cache » empties it. Turned off, the launcher stays and `CCACHE_DISABLE` is
set: CMake records the launcher in every folder it configures, shared helpers included, so a folder never points at a
missing program. `RETRO_RECOMP_OBJECT_STORE=0` turns it off for one process; a test run has it off unless its test sets
`RETRO_RECOMP_OBJECT_STORE=1`. Linux builds use it with [Retro-Anvil](#retro-anvil) since 1.15.2 (the static ccache of the same
version, from ccache's release); with the system's gcc they go without it. The cache changes how
long a build takes, never what it builds: like `core_budget`, `object_store` is hashed by no stamp.

## Box-art cache

The window's covers have two bounds, kept apart. **On disk**, **Options › Disk space › Box art cache** sets one size, 128 to
4,096 MB (1,024 by default), for the services' thumbnails (`datas/ui-thumbnails`, 60 %, `retrorecomp/box_art_cache.py`) and the
covers the window scaled to its slots (`datas/wall-covers`, 40 %, `gui/src/cover_cache.rs`); full, each folder loses its least
recently used pictures down to 90 % of its share, and « Clear the cache » empties both. **In memory**, the window keeps at most
96 MB of scaled covers (`MEMORY_BYTES` in `gui/src/wall.rs`), whatever the setting. Presentation only: no stamp reads either folder.

## Pinned game dependencies

| Dependency | Revision |
| --- | --- |
| smsggrecomp | `224d5bb2c150a2c295033d35dec629ef9ee42940` |
| SDL2 | `5d249570393f7a37e037abf22cd6012a4cc56a71` |
| gb-recompiled (original Game Boy) | `9150f87d82fa98abcb6ea22329170463f9702eb8` |
| nesrecomp (NES; noncommercial license) | `1b0c621a927db17afa9723bf456a89ad15809907` |
| Independent SingleStepTests/Z80 corpus | `ebe1875d48f374bcfd4b505d8eb8ee751568b5f7` |

Every other machine's pins are in [UPSTREAMS.md](UPSTREAMS.md#the-pins).
The converter checks revisions and applies adaptations to generated copies.
It does not edit the pinned checkouts. Dependencies are downloaded at setup,
not vendored in the release. Read [the licensing notices](../THIRD_PARTY_NOTICES.md)
before redistributing a toolchain or generated game.

## Checks

```powershell
python -m unittest discover -s tests
python tools/player2_selftest.py
python tools/banked_vector_selftest.py
python tools/gameboy_latency_selftest.py
python tools/gameboy_ram_selftest.py
python tools/megadrive_native_selftest.py
python tools/snes_native_selftest.py
```

Python tests use temporary synthetic fixtures and require no commercial ROM.
Native CPU/input checks build authored diagnostic programs locally. Host
checks need an already converted game supplied by the tester, converted with
`--keep-build` so that its build folder is still there:

```powershell
python RetroRecomp.py batch "ROMS/your-game.sms" --keep-build
python tools/host_selftest.py --game "Your game title"
```

The same applies to every helper that reads a report's `build_directory`
(`icon_selftest`, `banked_cpu_selftest`, `sms_sprite_selftest`,
`video_selftest`, `banked_verify`, `neogeo_campaign_review`) and to
`build_neogeo_knowledge.py`, which refuses a removed Neo Geo build folder.
`RETRO_RECOMP_KEEP_BUILD=1` does the same for scripts; `publishing_selftest`
sets it.

Some historical helpers target the locally tested titles and need those ROMs.
These checks are not part of the ROM-free public CI; games and reports are not distributed.

## The window

The window is a Rust program, in `gui/` (`RetroRecomp-gui`); `RetroRecomp.py` (with no command, or `gui`) starts it through
`retrorecomp/window.py`. It draws itself (winit, softbuffer and fontdue are its only crates; its pictures, text layout, PNG
reader, JSON and the reader of the fonts' GPOS kerning, which fontdue ignores, are its own) and asks the converter for everything else over `RetroRecomp.py _bridge`: newline-separated
JSON on the standard streams (`retrorecomp/ui_bridge.py` and its `ui_bridge_*.py` parts). The converter shows no Tk window
and needs no Tk. The window draws before the bridge answers, from the last `hello` the bridge kept in the data folder
(`settings/window-start.json`); the very first start, with none kept yet, waits for the bridge once.

From source, `RetroRecomp.py` looks for the window in the installation folder, then in `gui/target/release` (or
`$CARGO_TARGET_DIR/release`), and builds it once with `cargo build --release` when none is found and Cargo is installed;
`RETRO_RECOMP_GUI` names another. Started by hand, the window looks for `RetroRecomp.py` (or the packaged `Retro-Recomp`)
beside itself or in a folder above it; `RETRO_RECOMP_ROOT` names that folder, `RETRO_RECOMP_PYTHON` the Python to run. One
converter runs per installation folder: a second start brings the first window to the front.

```sh
cd gui
cargo build --release          # target/release/RetroRecomp-gui
cargo test                     # no window, no Python
cargo test -- --ignored        # the real services, and pictures of the window (RETRO_RECOMP_PREVIEW=<folder>)
```

`RETRO_RECOMP_PREVIEW=<folder> cargo test preview -- --ignored` draws the window offscreen at several sizes and scales
into pictures (`RETRO_RECOMP_PREVIEW_ONLY=help,credits` keeps the pictures whose names start so; `RETRO_RECOMP_PREVIEW_SIZE=554x1230` draws them all at that size, here a phone held upright). The release profile keeps
the program small (size-optimised, fat LTO, one codegen unit, stripped, no unwinding) and the crate forbids `unsafe`. A
text field pastes and copies through the system's own clipboard tool (PowerShell and clip, pbpaste and pbcopy,
wl-clipboard, xclip or xsel). The crates' notices are `licenses/Rust-window.md`, written by
`tools/build_window_notices.py` (run it after a dependency changes; `tests/test_window_notices.py` checks it).

## Package the converter

For the native Debian 13 x86-64 preview, see [LINUX.md](LINUX.md) and run
`python tools/package_linux.py` on Linux. It produces `Export/Retro-Recomp`,
a local icon launcher, and an audited tarball. Windows packaging stays separate;
neither build is a cross-compiler. Both build the window first (`cargo build --release` in `gui/`, Cargo needed), and
the download stays one file that an update replaces whole: the window, with the converter (a PyInstaller folder build)
appended to it (`prepare_publication.make_one_file`, `tools/runtime_payload.py`, format 1). The first start of a build
unpacks the converter once into the user's cache (`~/.cache/Retro-Recomp/runtime` on Linux,
`%LOCALAPPDATA%\Retro-Recomp\runtime` on Windows; `gui/src/runtime.rs`); later starts open the window at once, then run the
unpacked converter for its services and for the command line, which the window passes on unchanged (its arguments, output
and exit code). On Windows the window takes the converter's icon and version details, and a command run from a terminal
writes to the terminal that started the window (`cli_support.attach_console`). On the reference Linux PC that took the
converter's `--help` from 0.85 s to 0.28 s and the window's first answer from its services from 0.91 s to 0.32 s; the one
unpacking takes about 1.3 s. A build no start has used for a week is removed once another is unpacked. Release
preparation audits a one file's appended converter like a folder build (`audit_one_file`).
Linux requirements include the pinned SecretStorage dependency in `requirements.txt`.

For ROM-free numeric Sega audio checks, including an optional silent run on
the default sound device, see [AUDIO.md](AUDIO.md).

```powershell
python -m pip install "PyInstaller==6.22.3"
powershell -File tools/package.ps1
```

Packaging writes `Export/Retro-Recomp.exe`. `tools/prepare_publication.py` stages an
explicit list of public files, audits it and prepares a standalone release EXE.
It never pushes or uploads. See `--help` for source and release preparation.

After qualifying new cartridge cases, refresh the ROM-free compressed hint
snapshot. It stays in the repository as the source of the maintainer
campaigns, but the converter no longer embeds it: qualified hints come from the
shared base, which a release ships as `Retro-Recomp-base.zip` beside the EXE and
which the converter reads into its local qualified bank before a batch;
validation remains mandatory. See the
[compilation library workflow](COMPILATION_LIBRARY.md), including how to
disable local and shared hints for a cold timing comparison.

```powershell
python tools/prepare_publication.py --stage .build/publication/repository
python tools/prepare_publication.py --staged
```

Build from that snapshot to keep private profiles and observations out of the
frozen converter. Then audit its decompressed assets and create the release:

```powershell
powershell -File .build/publication/repository/tools/package.ps1
python tools/prepare_publication.py --source .build/publication/repository --exe .build/publication/repository/Export/Retro-Recomp.exe --standalone Export/Releases/Retro-Recomp.exe
```

The EXE contains the converter and its legal notices. The matching
[UPX 5.3.1 source archive](https://github.com/upx/upx/releases/download/v5.3.1/upx-5.3.1-src.tar.xz)
stays in the public repository. Link it clearly beside the EXE on every
download page. No loose license files are needed beside the local EXE.
Keep source staging and
release audit reports private. The publication tool checks an explicit allowlist
and common credential patterns; review the outgoing diff as well. Public CI
runs the same checks on all tracked files and ROM-free Python tests.
