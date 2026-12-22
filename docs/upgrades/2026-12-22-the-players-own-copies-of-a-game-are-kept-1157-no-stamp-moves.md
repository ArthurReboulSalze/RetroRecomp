## The player's own copies of a game are kept (1.15.7, no stamp moves)

Until 1.15.6, converting a game again deleted every other executable of the same ROM in its games folder, a copy the player had made
included (« Sonic - Copy.exe », « Sonic for Tom.exe »).

- **The window asks once**, after Convert, Convert all or Reconvert (Compiled Games) and before the first conversion, only when there is such
  a copy of a game that is not up to date: « Keep them » (the default, also Escape, or a card that another message replaces) or « Remove them ». A copy
  converted another way (another core, PAL beside NTSC) says so on its line. Nothing is remembered for the next time.
- **A copy goes only on « Remove »**, once its own game is converted and in place, and once the file is checked as « Delete game » checks one: in the
  output folders, and an export of that ROM; one whose end names another machine (a Game Gear build beside the Master System's) stays.
  It is deleted for good; saves, reports and settings stay. A conversion that fails, is stopped or finds the game up to date removes nothing,
  and a copy that runs or is locked stays. The log has one line for every copy, kept or removed, and why.
- **Without an answer every copy stays:** the command line, a reconversion started from the front-end or for multiplayer, a game added while
  others are being converted.
- **The names the converter gives itself are still cleaned without a question:** « Title (2).exe » and the oldest « title-1a2b3c4d5e6f.exe ».
  « Title (De).exe » or « Title (version B).exe » beside the game's executable is taken for the player's.
- An executable under an older title of its game now counts as a copy too: it was replaced without a word before.
- **What moves:** no stamp (`player_copies.py` and `ui_bridge_copies.py` judge and ask, they put nothing into a game).
