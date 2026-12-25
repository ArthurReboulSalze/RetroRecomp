## Game Boy and Game Boy Color: a save that another program holds is never written over (1.15.7)

A backup, a synchronisation or an antivirus can hold a save file at the moment a game starts. The game then took it for « no save », started with an
empty one, and the player's file was replaced when it closed.

- **What happens now.** The two files of a game, the cartridge's save (`.sav`) and its clock (`.rtc`), are tried again for two seconds in all. If one
  is still held, neither is written until the game is closed: the game plays, and says « Save file in use elsewhere: nothing is saved » at the start.
  Start it again once the other program has let the file go, and the save is there.
- **« Resume last session »** writes no session when such a run closes. A run that did resume a session writes its own, and the next start uses it
  only if the save file has not changed. Never for a cartridge with a clock, whose time that comparison does not see.
- **The end of a match** follows the same rule on the host's PC: when one of the two files was held at the start, or is at the end, the save is left as it
  is and the game says « Save not updated ». So is a save file whose size is not the game's: before, the match's save replaced it (the file was kept as
  `.bak`). A guest is told nothing of its own save, which a match never uses.
- **Nothing else changes:** a missing file is a new save, the files and their names are the same, and a file of the wrong size is still refused (it is set aside since: see the
  saves cut short, in this release).

**What moves:** the **game and host stamps** of the Game Boy and the Game Boy Color, which already move in this release. The runtime's recorded speed
profile still applies: none of the files it covers changed.

**Proof:** `tests/test_gameboy_held_save.py` takes the adapter's own functions and the two readings of the runtime as our patch leaves them, and runs them
on files held without sharing: at the start, in a held run that resumed a session, and at a match's end. It fails with the reading of before, and with
each of nine other faults put back one at a time. Then Pokémon Gold (a cartridge with a clock), converted and run without a window with a save of our own bytes: with the `.sav`
held at the start and let go during the run, the game converted before replaces it at the close; converted now, the `.sav` and the `.rtc` keep their bytes, whichever is held.
Held for less than a second, or free, the pictures, the sound, the `.sav` and the `.rtc` are those of the game converted before (5,000 frames). With « Resume last session » on, a held run and a
newer save put in the file before the next start, the game converted before puts the older save back; converted now, the newer one stays. The
notice was not looked at on a screen, no match was played with a held save, and the original Game Boy's games, whose player has the same source, were not converted.
