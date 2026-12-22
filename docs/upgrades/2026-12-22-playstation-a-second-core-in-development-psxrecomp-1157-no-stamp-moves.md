## PlayStation: a second core in development, PSXRecomp (1.15.7), no stamp moves

Nothing changes for a player: Beetle PSX stays the PlayStation's core and the only one offered. A second core, built on
[PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp) (RetroPortingToolKit, mstan), is in development: a developer who names a
checkout of it can build and measure a game, and no game of it is published ([PLAYSTATION.md](PLAYSTATION.md)).

- The batch never publishes a game of a core that is developer only, whatever that core's converter returns. The export there, its report
  and its saves stay as they are.
- Such a game ends as « Measured · no game made », neither a success nor an error: the command line returns 0 and says `measured`
  ([COMMAND_LINE.md](COMMAND_LINE.md#a-game-measured-and-not-made)), and a reconversion asks for no original.
- A core that does not read the paths other players shared is not converted a second time without them after a failure.
- A core that is developer only has no key in the table of the releases' stamps.

**What moves:** no stamp, of any machine.
