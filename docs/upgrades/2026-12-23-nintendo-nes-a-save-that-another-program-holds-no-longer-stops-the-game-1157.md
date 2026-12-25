## Nintendo NES: a save that another program holds no longer stops the game (1.15.7)

A backup, a synchronisation or an antivirus can hold a battery save at the moment a game starts. A NES game then closed at once without a word. The
save itself was safe: a game never started without it, and it has always been written beside its file, then put in its place.

- **What happens now.** The file is tried again for two seconds: most programs let it go by then, and the game starts with its save. Still held, the
  game starts without it, says « Save file in use elsewhere: nothing is saved », and leaves the file alone until it is closed. Start the game again
  once the other program has let the file go, and the save is there.
- **The end of a match** follows the same rule on the host's PC: a held file is not replaced, and the game says « Save not updated ». Before, on
  Linux, a file that could not be read at that moment was replaced without a copy of it. A guest is told nothing of its own save, which a match never uses.
- **« Resume last session »** follows the computers' rule: a run without the game's save writes no session. One that resumed a session writes its own,
  since the battery memory came with it, and the next start uses it only if the save file has not changed.
- **Nothing else changes:** a free save is read and written as before, a file of another size is never replaced (what becomes of it has its own section), and the
  quick states of 1.15.6 still load.

**What moves:** the **game stamp** of the NES, and its **host stamp** for the notice; both already move in this release. The games play the same.

**Proof:** `tests/test_nes_held_save.py` builds the save code that a conversion writes and runs it on files that cannot be read: at the start for the whole
two seconds, let go after half a second, two files at once, at a match's end only, of another size, and as a guest. It passes on Windows and Linux; the
code of before fails it on both. Then StarTropics II, converted and run without a window. Its save free: the same pictures, sound and save file as
the game converted before. Held for the whole run, or let go once the game plays: the file is untouched. Held for 0.7 seconds: the game reads it and plays as if it
had been free. With « Resume last session » on, a held run leaves the file and writes no session; one that resumed a session is continued by the next start,
and gives way to a save put in the file meanwhile. The quick states of the two builds load in each other. The notice was looked at on a picture drawn
without a window, not on a screen, and no match was played between two PCs.
