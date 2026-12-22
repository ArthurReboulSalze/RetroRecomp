## Game Boy and Game Boy Color: the LY=LYC interrupt on time, and the speed profile used again (1.15.7)

A game can ask for an interrupt when the line being drawn reaches a number it chose (LY=LYC). On a visible line the runtime raised it 76 dots late, when the
line's picture transfer began instead of when the equality shows, and on the Game Boy a CPU waiting in HALT woke later still. A game that
changes the sprites' size or the background from that interrupt changed them after the line had taken them: the test pictures
`cgb-acid2` and `dmg-acid2` had 40 and 32 wrong pixels, now 0 ([GAME_BOY_COLOR.md](GAME_BOY_COLOR.md), [GAME_BOY.md](GAME_BOY.md)). Since 1.15.0 a Game Boy conversion
also built without its recorded speed profile (the runtime had changed after it was recorded); the profiles are recorded again.
A game made earlier needs one new conversion.

- **Which games change:** those that use this interrupt. Ten programs were run with and without the two changes (pictures, sound and final state of every frame):
  eight are identical (Pokémon Red, Pokémon Gold, Wario Land 3 and five test ROMs). Over 6,000 frames, Super Mario Land (interrupt on line 15) has the same pictures
  and a sound that differs on 117 frames; Kirby's Dream Land 2 (line 95) has the same sound and 14 pictures that differ (frames 913 to 926) by 29 pixels: the left
  end of the status bar's first line, light before, is now dark like the rest of it. In both the interrupt now leaves about 76 cycles earlier.
- **Speed:** with and without the profile, five games give the same pictures, sound and final state; the gain in time is not measured.
- **Quick saves made before still load**: the machine state's layout did not change.
- **What moves:** the **game stamps of the Game Boy and the Game Boy Color** (`retrorecomp/gameboy_hardware.py`, `retrorecomp/gameboy_runtime.py`,
  `native/gb_pgo_dmg.profdata`, `native/gb_pgo_cgb.profdata`). No host or build stamp moves, and no other machine's.
