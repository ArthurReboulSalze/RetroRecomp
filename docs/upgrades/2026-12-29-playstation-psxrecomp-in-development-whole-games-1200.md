## PlayStation: PSXRecomp in development, whole games for a developer (1.20.0), no stamp moves

Nothing changes for a player: Beetle PSX stays the PlayStation's core and the only one offered, and no game of PSXRecomp is published ([PLAYSTATION.md](PLAYSTATION.md)). A second core
built on [PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp) (RetroPortingToolKit, mstan) has been in development since 22 December 2026. What a developer who names a
checkout of it gets:

- **A finished game** in Retro-Recomp's own window, with its menus, its report and its notices, whose every route is played again in the finished file. It is made and measured; it is
  published only once `retrorecomp/psxr_gate.py` names the engine's revision.
- **The other core's graphics rows** (resolution, anti-aliasing with MSAA and supersampling, texture filters, PGXP, aspect ratio, crop), drawn by the graphics card, and the CPU's own
  picture for the console's memory. Quick states, disc changes, and two players over the network, tried on one PC.
- **The introduction of the BIOS translated** from the developer's own version 3.0 BIOS, and one clock for translated and interpreted code.
- **What follows DuckStation's source is taken out** of the game, and six small pieces are written again from the public hardware documentation. What follows Beetle PSX stays, credited
  ([UPSTREAMS.md](UPSTREAMS.md#playstation-second-core-what-is-taken-out-of-psxrecomp-and-written-again)).
- **55,000 processor instructions** tried one at a time on the translated code and on the interpreter: eight known differences, each written down ([QUALIFICATION.md](QUALIFICATION.md)).
- **Refused, with the reason:** a light gun's game, a BIOS of another version, a game that uses the BREAK instruction for itself, a set of discs whose second one has another program, a game that shows and plays nothing. Code that cannot be translated is interpreted, and counted.

For every machine with a second core that has a converter of its own: a game keeps the identity that core wrote, which a multiplayer room compares, and a core may copy a game's saves the
first time the game changes core. The batch never publishes a game of a core that is developer only: the game ends as « Measured · no game made »
([COMMAND_LINE.md](COMMAND_LINE.md#a-game-measured-and-not-made)).

**What moves:** no stamp of a game players have; `psx/psxrecomp` alone, which is in no release.
