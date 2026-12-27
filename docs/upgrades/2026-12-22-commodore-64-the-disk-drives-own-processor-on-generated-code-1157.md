## Commodore 64: the disk drive's own processor on generated code (1.15.7)

The 1541 drive is a computer of its own, with a 6502 that runs all the time, a third to a half of the instructions of a Commodore 64 game. Until now it
ran on the interpreter of the core (Peddle). It now runs on generated code, like the 6510 of the machine, and the report counts it as a second
processor, apart. Its native share is that of the code a game sends to it (a fast loader); its DOS ROM has a line of its own, as the KERNAL and BASIC have, and is in
no share. Most games send the drive no code: the report says so and gives no share. The interrupts of the 6510 leave the interpreter too, so most games now show none at all: what is left to it is the opcodes that
lock a real chip and a few unstable ones, always counted (a game that ran a locking opcode did not count it before). The same rule as for the 6510 says what is native: an address and an opcode that the conversion saw run.

What the conversion did not see is shown as fallback, for both processors, even when it is a few hundred instructions out of 25 million. A conversion also checks that its counters add up to what the interpreter ran on the same route.

Pictures, sound, RAM and the drive's memory are the same as before on every frame compared, and the interpreter is still there: every
conversion compares its game with a run on it alone (`--peddle-cpu --peddle-drive` in the player).

- **What does not change:** saves on the disks, controls, the chips (the VIC-II, the SID, the CIAs, the drive's VIAs and its disk are still emulated).
- **Quick states** made before are refused after the reconversion, as after every change of the machine; the saves of the games are kept.
- **What moves:** the **game stamp of the Commodore 64** only: its exports are outdated once. No host or build stamp moves, and no other machine's.
