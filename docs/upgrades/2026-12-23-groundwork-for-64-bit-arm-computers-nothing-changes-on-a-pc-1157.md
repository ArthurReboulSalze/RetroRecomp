## Groundwork for 64-bit ARM computers, nothing changes on a PC (1.15.7)

Retro-Recomp still runs on Windows and Linux PCs only (x86-64). This prepares the day it can also build a game on a 64-bit ARM Linux
computer:

- **Sega 32X:** the cache lookup of its two SH-2 processors used an instruction set only x86 has. The ARM version is plain C; the PC's is
  the same as before.
- **Compiler settings:** on ARM the compilers are told not to join a multiplication and an addition into one rounding, and to keep `char`
  signed, so that sounds and coprocessors compute as they do on a PC. The commands on a PC are the same as before, byte for byte.
- **Checks:** the project's ROM-free checks also run on an ARM computer at each change.
- **Checked** so far on an emulated ARM system only, never on a real one.
- **What moves:** the **game stamp** of the Sega 32X, and the **build stamp** of every machine. Both already move in 1.15.7.
