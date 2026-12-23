## Game Boy Advance: a save that another program holds is never written over (1.15.7)

A backup, a synchronisation or an antivirus can hold a save file at the moment a game starts. In a match on the link cable, the Game Boy Advance then took
the file for « no save »: the consoles started on a blank cartridge, and at the end of the match the host's file was replaced (the old one went to `.bak`, if it
could be read by then). Alone, the file was safe, but the game did not open and said nothing.

- **What happens now.** The file is tried again for two seconds. Still held, it is left alone until the game is closed: the game starts without its save, saves
  nothing over it, and says « Save file in use elsewhere: nothing is saved » at the start, then each time the game has saved. Start the game again once the other
  program has let the file go, and the save is there.
- **A restart in such a run** (F2, Restart) starts without a save again: what the game saved since is not kept.
- **The end of a match**, on the cable or not, follows the same rule on the host's PC: a file held at the start or at that moment is not replaced, and the game says
  that the save was not updated. A guest is told nothing of its own save, which a match never uses.
- **« Resume last session »** writes no session when such a run closes, or, if the run did resume one, a session that the next start uses only when the save file
  has not changed. A blank cartridge counts as no save, and only what the cartridge holds is compared.
- **A save file larger than the cartridge's chip** is still set aside whole, now as `<file>.unusable-1`, `-2`... as on the other machines: one set aside earlier
  is never replaced (before, a second `.damaged` took the place of the first).
- **Nothing else changes:** a game whose save is free plays and saves as before, in the same file.

**What moves:** the **game and host stamps** of the Game Boy Advance.

**Proof:** `tests/test_gba_held_save.py` takes the player's own functions and runs them on a file held without sharing, alone and at the end of a match; with the code of before, it fails.
Then The Legend of Zelda: The Minish Cap (a save of 8 KB), played without a window. In a match of two consoles on the cable whose save was held for seven seconds, the
game converted before replaces the host's file when the match ends; now it does not. Alone with its save held, the game of before does not open; now it plays, and the file
is untouched. A save held for one second is read as usual. With the save free, the pictures and the sound of every frame, and the bytes of the file, are those of before. « Resume last
session » was tried with a save held, then with the same save and with a newer one, which was kept. The notice was looked at on a picture drawn without a window, not on a screen.
