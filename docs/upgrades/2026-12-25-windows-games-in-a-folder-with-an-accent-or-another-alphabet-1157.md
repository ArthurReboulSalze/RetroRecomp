## Windows: games in a folder with an accent or another alphabet (1.15.7)

On Windows, some games did not find their own files when a folder of their path had a letter beyond plain English ones, for example a
folder « Été » or the personal folder of a user called « Éric ». The other games already handled such folders, and nothing changes in a plain one.

- **Game Boy, Game Boy Color, Game Boy Advance:** the cartridge save went to a second folder with a misspelled name (« Ã‰tÃ© » beside
  « Été »), or was not kept at all where that folder could not be made. The save now stays with the game. On the Game Boy, quick states and
  « Resume last session » work there too.
- **X68000:** the game did not start from such a folder; it does.
- **Adventure (ScummVM):** ScummVM opened without the game; the game starts.
- **Your saves come back.** At its first start, a Game Boy, Game Boy Color, Game Boy Advance or NES game looks once in the misspelled folder. A save
  there is copied to the game's folder when there is none, or when it is newer than the one there; the older one is then kept beside it, as
  `<save>.older-1`. An older save, or one of the same age, is left where it is.
- **Nothing is lost:** the old file is never changed, moved or deleted. A small empty file beside it, `<save>.copied`, says that the question is
  settled, so that a save you delete later stays deleted. If that folder refuses the empty file, the game starts as usual and looks again at
  its next start: a deleted save would then come back. Once the game shows your save, the misspelled folder can be deleted by hand. Quick states
  left in it are not copied.
- **« Newer » is the date of the file:** a program that gives a copy today's date makes an old save look new. The other one is still there, as `.older-1`.
- **How:** Windows is asked, through the manifest of every game, to read the names our engines give it as UTF-8 (`retrorecomp/metadata.py`;
  ScummVM's own manifest by patch 0011). The settings shared by your games (`Retro-Recomp.ini`) stay written as before, so that games of
  different versions read the same names of controllers and sound devices.
- **Needs Windows 10 version 1903 (May 2019) or later.** An older Windows ignores the request: there these games do as before, and so does a
  game built with Visual Studio instead of Retro-Recomp's own tools. A plain folder remains the way around.
- **What moves:** the **host and game stamps** of every machine. All of them already move in this release.

**Quick states:** not concerned (their format, names and place are the same).
