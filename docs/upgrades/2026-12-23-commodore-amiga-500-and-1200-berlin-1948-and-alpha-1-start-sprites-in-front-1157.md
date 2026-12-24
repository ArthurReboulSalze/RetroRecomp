## Commodore Amiga 500 and 1200: Berlin 1948 and Alpha-1 start, sprites in front by default (1.15.7)

Contributed by Lorenzo Castelletta.

Three faults of the machine a WHDLoad slave runs on, each found on one game.

- **Alpha-1 as an Amiga 1200 game stayed black.** It waits for the vertical-blank bit of INTREQR while its own interrupt handler clears it, and the
  two took the same time every frame. From a 68010 up WHDLoad reads the keyboard's CIA at each interrupt of levels 1 to 3 before the
  program's handler, a wait for the E clock that moves the handler from frame to frame. The Amiga 1200 session now makes that wait, unless
  the slave has `WHDLF_NoKbd`. The rest of
  WHDLoad's handler, about 130 clocks on the real one, has no cost here.
- **Sprites behind the picture.** The system leaves `BPLCON2` at `$0024`, every sprite in front of the playfields; our boot program left the reset's
  0. The real WHDLoad starts a slave with the same value on both machines. A game that never writes the register drew its sprites behind: Alpha-1's ship flew behind the stars and the clouds.
- **Berlin 1948 stayed black on the Amiga 500.** Its slave reads its own data at an odd address, which a 68020 allows and a 68000 answers with an
  address error. A tolerance, since a real 68000 stops there: the instructions of the slave's image now reach an odd address on the Amiga 500 too; the game, the Kickstart, and any odd program
  counter or stack pointer keep the 68000's address error. The game can still stop on a blue screen later: a fault of its own (a name
  kept on a freed stack), left as it is.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_vamiga.py`, `amiga_translate.py`, `amiga_knowledge.py`,
`native/amiga_machine/amiga_session.cpp`). `amiga_knowledge.GENERATOR_REVISION` is 5: the Amiga paths of the base are validated again. A game
converted before is unchanged until it is converted again. Every Amiga state of an earlier build is refused, as between any two Amiga builds.
