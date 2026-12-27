## Nintendo NES: the save kept in a folder with an accent (1.15.7)

On Windows, a NES game placed in a folder whose name has a letter beyond ASCII (« Été », « 日本 ») never kept its cartridge's save.
It played, wrote nothing when it closed, and said so only in its log: the player found no progress at the next start. The engine opened
the file by a call that Windows reads in the PC's own code page, and the folder was not found. Quick states (F8, F9) and the settings
were never concerned, nor was a game in a plain folder, nor Linux.

- **The save** is now read, written beside its file, put in its place and, at a match's end, kept as `.bak` by its full path in any alphabet.
- **The command line** of an exported game takes such paths too: `--save-file`, the Datach's `--datach-save-file`, the miss log with its RAM trace,
  the pictures, the sound and the traces.
- **Nothing changes in a plain folder:** the same files, the same names, the same bytes. A save made before is found again.
- **One case where an earlier game did keep its save:** beside a Game Boy or Game Boy Color game, whose own save had made a second folder with a misspelled
  name (« Ã‰tÃ© »), the NES save went there. The game now looks there once and copies it, by the
  [same rule as the Game Boy](UPGRADES.md#windows-games-in-a-folder-with-an-accent-or-another-alphabet-1157). Otherwise none was written.
- **Still true:** a save that cannot be written when the game closes (a full disk, a folder that refuses files) leaves the previous one as it was, and is
  told in the log only.

**What moves:** the **game stamp** and the **host stamp** of the NES, which already move in this release: no game is converted again for this alone.

**Quick states:** kept. Their key does not change.

**Proof:** `tests/test_nes_accent_save.py` runs the save code of an exported game in five folders (plain, accented, Japanese, Cyrillic, an emoji): with the code of before,
the plain one passes and the four others fail.
Zoda's Revenge - StarTropics II converted with the change, run without a window or sound in five folders: the same save, byte for byte, in each; the game of before
wrote it in the plain one only. The command line gives the same files in a plain folder and in « 日本 é ».
The Legend of Zelda, converted for real and started without a window in « Été 日本 »: the save that the game of an earlier version had left in the misspelled folder is found, once, and stays where it was;
a save cut short or too long is set aside whole, and the game writes its own again.
