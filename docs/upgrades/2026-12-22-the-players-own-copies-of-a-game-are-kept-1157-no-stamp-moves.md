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
- **An executable that a conversion's own report of this ROM names is the converter's former export** (a game whose title changed) and is still
  replaced without a question; any other executable of the ROM is taken for the player's, « Title (2).exe » included (the name Explorer
  gives a pasted copy), and so is a copy that was itself reconverted from Compiled Games.
- **What moves:** no stamp (`player_copies.py` and `ui_bridge_copies.py` judge and ask, they put nothing into a game).
