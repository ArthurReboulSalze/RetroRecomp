## Commodore Amiga 500 and 1200 on Linux: a conversion with Retro-Anvil builds (1.15.7)

Reported on GitHub (issue 22). On Linux every Amiga conversion with the default kit stopped while compiling vAmiga: its build stamp
(`utlib`'s `chrono/Time.cpp`, `__DATE__` and `__TIME__`) is a warning for Retro-Anvil's clang, and vAmiga builds its own files with
`-Werror`. It stays a warning now (`native/amiga_machine/CMakeLists.txt`, `-Wno-error=date-time` on vAmiga's libraries, not on
Windows' MSVC). The Amiga's build folder on Linux is also one per toolchain (`linux` and `linux-anvil`, as Windows already had): a
conversion with `RETRO_RECOMP_TOOLCHAIN=system` after a failed one with the kit reused the kit's folder, whose compiler CMake keeps,
and failed the same way.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`native/amiga_machine/CMakeLists.txt`, `retrorecomp/amiga_conversion.py`).
The flag changes nothing the compiler makes; a game converted before is unchanged until it is converted again.

**Proof:** on a Debian 13 PC (WSL), with Retro-Anvil 1 (zig 0.17.1) and vAmiga placed by the kit's own git: Lotus 2 (Kickstart 1.3) stopped
on `Time.cpp:26` before, and converts after, supported, 0 interpreted instructions on both routes, every frame equal to the reference.
