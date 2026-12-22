## Atari ST: a 50 Hz game is no longer locked to a 60 Hz screen (1.15.7)

On a 60 Hz screen, with « Sync to display » on its usual Auto, a European Atari ST game ran about 20 % too fast and its sound came
later and later: almost five seconds late after half a minute of play. A player reported it on Captain Blood; any 50 Hz game had it.

The game asked the machine for its picture rate before the first frame, when an ST has just been reset and is still at 60 Hz; the TOS
sets 50 Hz three frames later. The player kept 60 Hz, locked the game to the screen, and the sound of a 50 Hz machine waited in a queue that
nothing emptied fast enough. The player now follows the machine's rate, once it has held ten frames, for the whole game:

- a 50 Hz game on a 60 Hz screen runs free, at its own speed, its sound with the picture; on a 50 Hz screen, or in Real full screen
  at 50 Hz, it is now the one that is locked;
- a 60 Hz game is locked to a 60 Hz screen, as before;
- a game that changes its rate while it runs is followed: Sync to display decides again a fifth of a second later.

- **What does not change:** the machine, its picture and its sound, the saves and the quick states.
- **Before the update:** « Sync to display: Free » in the game's options avoids it.
- **What moves:** the **host stamp of the Atari ST** only (its adapter, `rrhk_atarist.inc`, which no other machine owns). No game or build
  stamp, and no other machine's.
