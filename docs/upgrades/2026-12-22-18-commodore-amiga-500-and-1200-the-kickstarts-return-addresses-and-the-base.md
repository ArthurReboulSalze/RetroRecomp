## Commodore Amiga 500 and 1200: the Kickstart's return addresses and the base directory's name (1.15.7)

Contributed by Lorenzo Castelletta (GitHub pull request 23).

Street Rod 2 (A500, StingRay's v1.2 slave) stopped on a « Stack Overflow » requester, then, once past it, on « Insert 'SR_DISK2' floppy ».

- **The Kickstart's return addresses.** WHDLoad runs the Kickstart relocated inside ExpMem; ours keeps its ROM addresses, so a return address
  it left on a stack was `$FCxxxx`, above every process stack, where WHDLoad's lies below them. The slave calls the game from a CLI command
  without the stack size a CLI pushes, and the game's Lattice C startup took the Kickstart's return address for that size: every stack
  check failed. A JSR of the Kickstart to code outside it now leaves the address of its copy in ExpMem, as WHDLoad's would, and an
  instruction reached in the copy runs at its ROM address (Moira's `execJsr`, the CPU loop, the translated JSR: `amiga_vamiga.py`,
  `amiga_translate.py`). Only a 256 KiB Kickstart (1.x) is redirected: the slaves that load the 512 KiB Kickstart 3.1 themselves
  (`resload_LoadKick`) showed a green screen with it (Spot, Jouster 3, Super Loopz on the Amiga 1200). `amiga_knowledge.GENERATOR_REVISION` is 4: the Amiga paths of the base are validated again.
- **The base directory's name.** `resload_Examine` of `""` gave the data folder an empty name; a slave's file system gives it to the game as
  the volume's, and Street Rod 2 matched it with the null volume name of an empty DF0:. Leisure Suit Larry 5 stopped on « Couldn't load
  amiga3v.drv », then on « Please insert Startup Disk ». It is now the volume name the kickemu's file system mounts, « WHDLoad »,
  with the type of a volume's root, `ST_ROOT` (1), as WHDLoad 20.1 answers (`rr_resload.c`), for every slave.
- **Which change each game needs:** Leisure Suit Larry 5 the name alone; Street Rod 2 both; Trivial Pursuit: A New Beginning (black before) the
  return addresses alone.
- **Not this cause:** Berlin 1948, black for a reason of its own ([AMIGA.md](AMIGA.md#4-known-limits)).

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_vamiga.py`, `amiga_translate.py`, `amiga_knowledge.py`,
`native/amiga_machine/amiga_session.cpp`, `native/amiga_whdload/`). A game converted before is unchanged until it is converted again;
only the installs that run a Kickstart, or Examine the base directory, can behave differently. Every Amiga state of
an earlier build is refused, as between any two Amiga builds.

**Proof:** on the interpreted machine, Street Rod 2 reaches its driving-licence screen on the main route (4,000 frames, 3,372 pictures not
black), where it stopped on the requester; Leisure Suit Larry 5 reaches the Sierra logo, its introduction and the meeting with Vinnie
and Bruno (12,000 frames); `tests/test_amiga_translate.py` (both JSRs call the same function, which is compiled and checked
on seven cases; only a 256 KiB Kickstart is redirected, checked on the session's own lines) and `tests/amiga_resload_harness.c`
(the base directory named « WHDLoad », type `ST_ROOT`). Converted by the maintainers, Street Rod 2 reaches the garage and Leisure Suit
Larry 5 plays its introduction and first scenes, natively, identical to the reference.

**Proof (both sections, 18 installs as above, against 1.15.6's code with the 1.15.7 changes before them):** 7 whole traces equal (Armageddon
Man, Cannon Fodder, Lotus 2, Jouster 3, Spot, Super Loopz, Zool 2); Ambermoon (DE), Banshee and Pinball Illusions differ in memory only;
Butcher Hill, Dune 2, Skidmarks and Arcade Pool show the same pictures a few frames apart; Street Rod 2, Leisure Suit Larry 5 and
Trivial Pursuit: A New Beginning are corrected. Only Alien Breed: Tower Assault differs between the two sections.
