## Commodore 64: the disk drive's own processor on generated code (1.15.7)

The 1541 drive is a computer of its own, with a 6502 that runs all the time, a third to a half of the instructions of a Commodore 64 game. Until now it
ran on the interpreter of the core (Peddle). It now runs on generated code, like the 6510 of the machine, and the report counts it as a second
processor, apart: its DOS ROM, the code a game sends to its RAM (a fast loader), what the table of the conversion does not hold, and what
stayed on the interpreter. The interrupts of the 6510 leave the interpreter too, so most games now show none at all: what is left to it is the opcodes that
lock a real chip and a few unstable ones, always counted (a game that ran a locking opcode did not count it before). The same rule as for the 6510 says what is native: an address and an opcode that the conversion saw run.

Pictures, sound, RAM and the drive's memory are the same as before on every frame compared, and the interpreter is still there: every
conversion compares its game with a run on it alone (`--peddle-cpu --peddle-drive` in the player).

- **What does not change:** saves on the disks, controls, the chips (the VIC-II, the SID, the CIAs, the drive's VIAs and its disk are still emulated).
- **Quick states** made before are refused after the reconversion, as after every change of the machine; the saves of the games are kept.
- **What moves:** the **game stamp of the Commodore 64** only: its exports are outdated once. No host or build stamp moves, and no other machine's.
