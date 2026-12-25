## Windows: games in a folder with an accent or another alphabet (1.15.7)

On Windows, some games did not find their own files when a folder of their path had a letter beyond plain English ones, for example a
folder « Été » or the personal folder of a user called « Éric ». The other games already handled such folders, and nothing changes in a plain one.

- **Game Boy, Game Boy Color, Game Boy Advance:** the cartridge save went to a second folder with a misspelled name (« Ã‰tÃ© » beside
  « Été »), or was not kept at all where that folder could not be made. The save now stays with the game. On the Game Boy, quick states and
  « Resume last session » work there too.
- **X68000:** the game did not start from such a folder; it does.
- **Adventure (ScummVM):** ScummVM opened without the game; the game starts.
- **Your saves come back.** When a Game Boy, Game Boy Color or Game Boy Advance game finds no save in its folder and one in the misspelled
  folder, it copies it, once. The old file is never changed, moved or deleted, and a save already in the right place always wins. The
  misspelled folder can be deleted by hand once the game shows your save; as long as it is there, a save deleted from the right place comes
  back from it. Quick states left in that folder are not copied.
- **How:** Windows is asked, through the manifest of every game, to read the names our engines give it as UTF-8 (`retrorecomp/metadata.py`;
  ScummVM's own manifest by patch 0011). The settings shared by your games (`Retro-Recomp.ini`) stay written as before, so that games of
  different versions read the same names of controllers and sound devices.
- **Needs Windows 10 version 1903 (May 2019) or later.** An older Windows ignores the request: there these games do as before, and so does a
  game built with Visual Studio instead of Retro-Recomp's own tools. A plain folder remains the way around.
- **What moves:** the **host and game stamps** of every machine. All of them already move in this release.

**Quick states:** not concerned (their format, names and place are the same).
