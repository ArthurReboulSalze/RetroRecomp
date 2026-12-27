## Game Boy Advance: games refused at the check convert (1.15.7)

Many games stopped at the check against the interpreter, most often with "exit code 3" and nothing else. Four faults of the engine were behind the ones we could
reproduce; each is corrected for every game, not for one title ([GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md#games-refused-at-the-check-27-december-2026)):

- a jump into ARM code now runs the word its address falls in, as the console does (Donkey Kong Country, Golden Sun - The Lost Age, Mario Golf -
  Advance Tour);
- a long loop made of calls no longer fills a table and stops the game, and a write to the processor's status register that clears its mode gives user mode
  (Banjo-Kazooie - Grunty's Revenge needed both);
- a game that switches threads in an interrupt goes on with the right thread (The Ant Bully).

A game that is still refused now says why: the engine's last words are kept, and the check names what differs (picture, cycles, memory, processor or sound).
When the recompiler does not end on a later pass, the conversion goes back once to the last pass that ran.

Games that were refused can be converted again. A game that converted before works as it did; converting it again is not needed.

**What moves:** the game and host stamps of the Game Boy Advance.
