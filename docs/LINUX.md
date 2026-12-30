# Retro-Recomp on Linux

This first native package targets **Linux x86-64, built on Debian 13**; it needs
**glibc 2.38 or newer**. Older distributions and ARM64 are not qualified yet. It uses the
same machine implementations and verified compilation knowledge as Windows.

How the glibc floor was read (15 December 2026): `objdump -T` lists the highest `GLIBC_` symbol version each file
needs. On the Debian 13 build system, the converter's bundled Python 3.13 (`libpython3.13`, its `_decimal` and
`_curses` modules) and every library the build venv's modules load stop at `GLIBC_2.38`; the window stops at
`GLIBC_2.14`. Debian 13's own `libc.so.6` is 2.41, but a package never carries the C library: the system's is used.
Earlier pages said 2.41, the version of the build system, not what the package needs. Not yet tried on a system with
glibc 2.38 to 2.40.

**The window of 1.15.0** is a new program, written in Rust ([BUILDING.md](BUILDING.md#the-window)). What was seen of it on Linux so far (14 December 2026): the packaged
converter opened its window on Debian 13 in WSL2, on a virtual X11 screen, and that same package converted a Game Boy game. Not tried yet: a real desktop, Wayland, Fedora or
any other distribution. If it fails on yours, [tell us](../README.md#community).

**X11 or Wayland** (1.15.2): the window opens through X11 whenever the session has an X display, XWayland included, because
dragging ROMs onto it only works there; on a Wayland desktop without XWayland it uses Wayland and the empty list points to
« Add ROMs… »; so does a Wayland desktop without `libxkbcommon-x11` (Debian, Ubuntu: `libxkbcommon-x11-0`), which X11 needs.
`RETRO_RECOMP_WAYLAND=1` keeps it on Wayland (sharper on fractional scales, no drag and drop).

**Tested before, with the former window** (29 November 2026, the 1.11.0 tree): Debian 13 (Python 3.13, Tk 8.6) and Fedora 45 (Python 3.15, Tk 9.0), both in
WSL2 on one Windows 11 PC (kernel 6.18.58.1-microsoft-standard-WSL2). On each: the full test suite under a virtual X server (Xvfb,
96 dpi), so the window tests ran too, with one test failure on Debian and two on Fedora, all in the tests themselves and fixed since
(the full suite was not run again after the fix); the window's smoke test, both checks passed; two real conversions, all exit 0
(Master System and Mega Drive on Debian, NES and Game Boy on Fedora); « Resume last session » saved and resumed on a converted game,
without a window. The owner also opened the converter's window by hand in WSL on Debian 13, Fedora 45 and Ubuntu 26.04. Not tested:
a Linux graphics driver (WSL draws through the Windows graphics card, so the CRT and LCD looks on a Linux graphics card are not
measured yet), sound, gamepads, physical latency, the installers, and Python 3.14 on Linux. Details:
[QUALIFICATION.md](QUALIFICATION.md#linux-in-wsl-29-november-2026).
The conversions and the games of this record do not depend on the window; what it says of the window is about the one written with Tk.

On Debian and Ubuntu, double-click the `.deb` package of the release (see
[installation](INSTALLING.md)). Elsewhere, use the per-user `.run` installer to
add Retro-Recomp to your applications menu:
`bash Retro-Recomp-<version>-linux-x86_64-install.run`. It installs without sudo in
`~/.local/opt/Retro-Recomp`, keeps the in-app updater writable and preserves your
games and settings on uninstall; `uninstall.sh` also offers to remove the build
tools and compiler caches (`--purge-tools` in scripts), and Options > Disk space
does the same before removing the `.deb`. See [installation](INSTALLING.md).

For a portable copy, extract the archive into a writable local folder. Run `./Retro-Recomp` (or make
it executable with `chmod +x Retro-Recomp`). Python is included; no virtual
environment is needed to open the converter. The file is the window with the
converter appended: the first start of a version unpacks the converter once (about
80 MB) into `~/.cache/Retro-Recomp/runtime` (`$XDG_CACHE_HOME` when set), and every
later start runs it from there. A version no start has used for a week is removed
there once another is unpacked; a file gone from it is put back at the next start, and deleting the folder is safe. To create or refresh a local
launcher with its icon after moving the folder, run
`./Retro-Recomp _install-launcher`. Dolphin may ask you to trust that launcher.
Generated games have their own cover launchers beside their native executables.
Since 1.5.0, a validated game ELF is packed with the bundled UPX 5.3.1 before it
is published, as on Windows, for every machine including the X68000. UPX
restores the program in memory when it starts; `upx -d` gives the unpacked file
back. Sizes and start-up times measured on Debian are in
[BUILDING.md](BUILDING.md#linux-game-compression). If UPX cannot pack and test a
game, the game is published unpacked rather than failing the conversion; the
conversion log and the report say so. UPX 5.2.1 did this with the 78 MB Metal
Slug 3; with 5.3.0 (1.6.2) it is published packed, 45 MB.

**Converting needs no system package since 1.15.2.** Before the first conversion the converter offers
[Retro-Anvil](BUILDING.md#retro-anvil), its own build kit: one archive of about 67 MB (560 MB once installed), unpacked beside the
converter without sudo, with Zig (the compiler, aimed at glibc 2.28), CMake, Ninja, a prebuilt SDL2 and the
headers a game needs, and a `git` of its own for a system that has none. Games converted with it run on any
x86-64 Linux with glibc 2.28 or newer. This is what lets SteamOS, Bazzite and other systems whose packages
cannot be installed convert games (GitHub issue 18); the first Steam Deck witness will come from a player.
The kit also brings clang's optimisation of the hardware code with a profile to Linux (Mega Drive, Super Nintendo, NES): those
games run as fast as with gcc or faster ([BUILDING.md](BUILDING.md#retro-anvil)).

**When the kit cannot be downloaded** (offline, an ARM computer, or `RETRO_RECOMP_TOOLCHAIN=system`), the
system's own build tools are used, as before 1.15.2:
`build-essential`, `cmake`,
`ninja-build`, `git`, `pkg-config`, `curl` and the SDL2 development dependencies
(X11, Wayland, ALSA, PulseAudio, udev, OpenGL/EGL/GLES, DRM/GBM, D-Bus), and
`libxkbcommon-x11`, which the window itself loads on X11 (see below). On
Debian and Ubuntu the converter checks them (`dpkg-query`) before the first
conversion and, with your consent, installs only the missing ones through
`pkexec apt-get install --no-install-recommends`, with a progress window. On
Fedora and its relatives (RHEL, Rocky, Alma; detected from `ID` and `ID_LIKE` in
`/etc/os-release`) it checks the same set with `rpm -q` and installs through
`pkexec dnf install`. On another distribution it names the missing commands.
No machine needs Rust/Cargo since 1.4.1. See [BUILDING.md](BUILDING.md).

On Fedora, to install them yourself in one command (the 28 packages the
converter checks; they are the apt list name for name, `build-essential` being
`gcc`, `gcc-c++` and `make`):

```sh
sudo dnf install -y --setopt=install_weak_deps=False gcc gcc-c++ make cmake ninja-build   pkgconf-pkg-config git curl libX11-devel libXext-devel libXrandr-devel libXcursor-devel   libXi-devel libXinerama-devel libXScrnSaver-devel libXfixes-devel libxkbcommon-devel   wayland-devel alsa-lib-devel pulseaudio-libs-devel systemd-devel mesa-libGL-devel   mesa-libEGL-devel libglvnd-devel libdrm-devel mesa-libgbm-devel dbus-devel   libxkbcommon-x11
```

From Fedora 45 the OpenGL ES headers come from `libglvnd-devel` (the package
`mesa-libGLES-devel` of earlier releases is gone). On Fedora 44 and earlier, and
on Rocky or Alma, replace `libglvnd-devel` by `mesa-libGLES-devel` (the converter
does it by itself). The converter checks what it needs, the header files, not a
package name: a system that already has them is never asked for the package.

**The window does not open, and a message names `libxkbcommon-x11`**: on X11 the window
reads the keyboard's layout through that library. Most desktops have it, a minimal
system does not. The `.deb` brings it. With the `.run` installer, the archive or an
update from an older version, install it once. On Debian and Ubuntu:

```sh
sudo apt install --no-install-recommends libxkbcommon-x11-0
```

On Fedora and its relatives:

```sh
sudo dnf install libxkbcommon-x11
```

The message is written in the terminal, and shown on the desktop when `zenity`, `kdialog` or `notify-send` is there.

**In a container** (Distrobox, Toolbox) there is no `pkexec`: the converter says so
and prints the command; run it in a terminal inside the container, with `sudo`,
then convert again.

**Bazzite and other image-based Fedora systems** (rpm-ostree, `/usr` read-only) need nothing of this with
Retro-Anvil. Without it (the kit not downloaded), `dnf install` does not work on the system itself, so the
converter does not try: it names the command and asks for a container. Install the packages in a
`toolbox` or `distrobox` container (`toolbox create`, `toolbox enter`, then the
command above) and run Retro-Recomp from inside it. We have not tested Bazzite
ourselves; a player reports that Retro-Recomp works well on it, with screenshots
(December 2026; whether through a container is not known yet).
Keep Linux and Windows compiler caches separate. The package contains no game,
and no BIOS but two free ones: NeoFree BIOS, our own for the Neo Geo, and emibios for the
Game Boy Advance. Supply your own game files.
Each game is built in its own folder under `.build` beside the converter
(`~/.local/opt/Retro-Recomp/.build` for the per-user install), removed once the
game is published, after its launcher has taken the game's icon. Folders left
by earlier versions or by failed conversions are removed from **Options ›
Disk space**; see [build folders](BUILDING.md#build-folders).

Drag ROMs or folders into the main window, including filenames with spaces or
accents. The converter identifies machines automatically and ignores duplicate
queue entries. Drops do not change a conversion already in progress.
The main window can shrink to 1,060 x 530 pixels; the tip at the foot of the left panel, then the log, give way
first, and the action buttons remain accessible. Files and folders are chosen in the desktop's own dialog when `zenity` or
`kdialog` is installed and opens; otherwise the window draws its own, where a path can be typed or pasted. If the dialog stays out
of sight, a second click on the button closes it and opens the window's own.

Cover downloads use the same front-cover preference, cache and curated links
as Windows. Public downloads need no account. Optional API credentials in
Options use the desktop's **Secret Service keyring** (for example GNOME Keyring
or a compatible KWallet service). Open and unlock that keyring first. If it is
unavailable, credentials are not saved as plaintext. The settings file holds
only a random keyring reference. API access requirements of each provider
still apply; Arcade Italia has no credential fields.

Use **Check for updates** to request a GitHub update. When the window opens, the
converter also looks (at most every 6 hours, quietly, downloading nothing) for a
new version and a new shared base, and shows a dot on the button, and it reads
the developer's short message to players, if there is one, shown in the log panel (a
plain request to retro-recomp.com that sends nothing about you or your games);
**Options › General › Check for updates at startup** turns that off.
Only the Linux x86-64 asset is selected; its size, SHA-256, ELF architecture and
reported version are checked before installation. A temporary helper waits for
the converter to close, replaces it and restarts it. Installation failure rolls
back to the previous converter. `datas`, generated games and the local
compilation library are preserved.
In-game visual quality, gameplay, controller behavior and physical latency must
be checked on the target machine; compilation validation is a separate check.

## Runtime performance work

NES and SNES rendering and audio optimizations live in the shared console code
and apply to both Windows and Linux. They avoid repeated work while preserving
CPU and PPU events, every output pixel and the generated audio. NES mixing
reuses a DAC level only until a channel changes; accumulation and cartridge
audio still run every cycle. The SNES tile-row cache and active layer order
reset for each scanline and each live palette-bus snapshot. Hires rendering
computes each main/sub pair once. These caches never replace guest bus
transactions or become part of a save state.

With GCC on Linux, Mega Drive and SNES builds also optimize the hardware helpers
across source files using a short, private training run. Large generated game
bodies remain ordinary native objects. Compiler profiles are temporary, are
not compilation-library observations and are not exported. An incomplete
training run or failed final build stops the conversion. Normal game validation
still runs on the final, non-instrumented executable.

These changes require regenerating an existing game. Headless comparison times
measure engine work, not the framerate of a desktop session or physical latency.

The Mega Drive audio recovery path also avoids repeatedly dividing ring-buffer
indices during its correlation search. On the Debian test machine, the original
search could hold SDL's audio mutex for about 250 ms and block the game producer.
The replacement searches the same periods, in the same order, using scratch
allocated at initialization. Large searches use an exact integer convolution
under two prime moduli, with signed reconstruction of the original dot products.
The bridge inputs are normalized 16-bit samples, so their products and sums
can be reconstructed exactly. Small searches and unavailable optional workspace
retain the scalar path. Resampling, buffer targets, guest audio and machine
timing are unchanged. The ROM-free bridge check compares complete output PCM,
loop choices and recovery behavior with the pinned implementation on both systems.
This establishes audio equivalence for those cases, not desktop framerate or
physical latency. The subsequent user-run Sonic measurements still showed slow
simulation and substantial host-audio waits, so those audio changes alone did
not resolve the reported slowdown.

On x86-64, the normal 5--25 ms recovery window now uses exact SSE2 packed
integer dot products. Pair products are extended to 64 bits before accumulation,
including the full-scale negative-input overflow case. The same periods,
normalization, tie order and output PCM are retained. Larger searches and other
architectures keep the modular-transform/scalar paths. No shorter search,
additional audio thread, larger buffer or guest clock change is introduced.
On the Debian machine, the 96-search authored workload takes about 0.18 seconds
instead of 0.39 with the preceding modular-transform implementation. This is an
isolated recovery-search measurement, not a Sonic speed or latency result.

For an explicitly requested host-output comparison, launch a Mega Drive game
with `RETRORECOMP_HOST_TEST_NO_AUDIO=1` to omit only its host sound device.
Guest PSG/YM synthesis and machine timing still run. `SDL_RENDER_VSYNC=0` is the
separate SDL override for an unsynchronized display comparison. These diagnostic
overrides are process-local; normal launches keep their usual output settings.

The host audio sampler also walks contiguous ring spans and the FM/PSG mixer
advances its exact sample index with quotient/remainder increments. These avoid
per-tap and per-sample integer division without changing the signal. The 68000
decoder copies its ROM view only when a fallback decode is actually needed.

For a user-run timing investigation, `RETRORECOMP_TIMING_REPORT=<path>` writes
one small JSON report when the game closes. Counters stay in memory during play.
It separates event/queue waits, engine/audio delivery, drawing, presentation and
pacing, and records the main thread's CPU time and the spread of the frames' work
([HOST_KIT.md](HOST_KIT.md#24b-timing-a-game-the-report-and-a-played-scene)). This diagnostic is
off by default and does not change machine speed or output settings.

Mega Drive also uses the existing tile-span renderer: shared tile addresses and
attributes are resolved once per span instead of for every pixel. A ROM-free
differential corpus compares 12,029,952 pixels plus sprite collision/overflow
flags with the scalar renderer, in both PAL and NTSC builds on Windows and
Linux. It covers scroll modes, window boundaries, interlace, priorities,
shadow/highlight and sprite limits. Raster-latch checks run on both paths.

The Z80 arbiter coalesces consecutive checkpoints only when no guest clock has
advanced and no bus request/reset or slice boundary intervenes. It retains all
actual memory transactions, DMA waits and instruction guards. Authored programs
compare CPU state, RAM, clocks and timestamped bus accesses against the original
checkpoint path. Pending-fetch mutation and save-state tests remain separate.
Guest CPU fibers remain on the same simulation thread; their coroutine library
therefore uses its single-thread configuration, matching the existing runtime
contract. None of these changes disables guest audio, skips rendered frames or
changes the machine clock. Desktop speed and sound quality still require a new
user test of the regenerated executable.

At a completed Z80 instruction retirement, a main CPU which has already paid
the current slice also avoids an immediate host round trip. Fetches and waits
still suspend normally; the next instruction still returns at the slice limit.
The authored scheduler corpus retains the same state and timed transactions.

Within an active bus slice, an ordinary Z80 checkpoint can also call the same
68000 scheduler budget directly. The existing minicoro backend supports nested
resume/yield; the main CPU returns to its current caller before the ordinary
host owner is restored. The host still handles reset, ownership acknowledgement,
external bus requests and slice exits. A checkpoint already serviced before a
control change is not executed twice. No guest time is batched away, and portable
states still wait for both instructions to retire. The ROM-free corpus compares
the original, coalesced and nested paths, including shared RAM writes, bus control,
reset, suspended fetch changes, clock wrap and snapshot/parent replacement.
Reduced host transitions do not by themselves establish a game-speed improvement.

The tile-span path now expands eight indexed pixels with packed integer
arithmetic and composes sixteen pixels at a time with SSE2 on x86-64. It keeps
the scalar composition path on other targets. Palette indices, transparency,
priorities and shadow/highlight remain identical on the differential corpus.
These optimizations are shared with Windows. The synthetic 65,536-row rendering
workload on Debian takes about 0.72 seconds instead of 1.11 seconds with the
previous tile-span path. This isolated workload is not a Sonic framerate test.

The main 68000 step borrows its immutable translated instruction descriptor;
relocated RAM aliases and changed fetch images still receive a private copy.
Translated entries now also carry a small precomputed bus-preparation plan.
The native loop avoids recalculating invariant EA/control decisions while still
performing all live fetches, branch/privilege checks and bus waits. The separate
reference preparation and the 2,171-case synthetic prefetch corpus validate
the same states and transactions. This is shared Windows/Linux code, not a
change to machine speed or a new audio thread. Preparation microbenchmarks
must not be presented as whole-game speed gains.
Condition flags are evaluated during prefetch preparation only for instructions
which use that result. An idle VDP advances its clock directly when no queued
write, DMA, asynchronous read or V-interrupt transition needs servicing.
The Z80 also retains its current continuation when the 68000 has already
completed the requested checkpoint. Real bus accesses, control changes, waits
and slice boundaries still pass through the scheduler. CPU, prefetch, bus,
save-state and DMA fixtures check these paths on both Windows and Debian.

The opt-in timing JSON additionally reports `md_cpu_bus_seconds`,
`md_vdp_raster_seconds` and `md_simulation_other_seconds`. The first two measure
elapsed raster-sized phases; the remainder includes chip synthesis and other
simulation work. Measurements are accumulated in memory and written at exit.
They are diagnostic phase timings, not a physical audio-latency measurement.
The audio fields `md_audio_lock_wait_seconds`, `md_audio_callback_seconds`,
`md_audio_callbacks` and `md_audio_stretch_events` separate producer blocking
from callback work and recovery frequency. Callback time belongs to the audio
thread and must not be added to the main-thread phase totals. These counters
are also opt-in, use the existing device lock and write only at shutdown.

The shared [runtime optimizations](RUNTIME_PERFORMANCE.md) also cover the other
profiles: per-span Sega tile rows, parallel NES sprite shifters, SNES bitplane
decoding, shared exact Scale2x and cheaper host audio conversion. Windows and
Debian run the same numeric output comparisons. Isolated workload speedups do
not establish whole-game framerate or physical latency on another machine.

## Build the package

Use native Linux Python 3.13 and Rust (Cargo builds the window, which the package carries). In a virtual environment, install
`requirements.txt` and `PyInstaller==6.22.3`, then run
`python tools/package_linux.py`. PyInstaller builds the converter as a folder,
which the build audits (allowlisted resources and all compiled Retro-Recomp
Python modules) and appends to the window (`prepare_publication.make_one_file`,
read by `gui/src/runtime.rs`) before replacing `Export/Retro-Recomp`.
The `.build/linux-package/audit.json` report records the executable hash and
build platform. The tarball contains only the converter and two usage/build guides.
