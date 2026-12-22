## The window's scrollbars follow the hand, a narrowed column stays, a game's ROM is shown (1.15.7; no stamp moves)

Three defects of the window reported by a player on 19 December 2026.

- **What moves:** no stamp (the window is in none).
- Every scrollbar can be held and dragged. Those of the drop-down lists, the file picker (its files and its places), the list sheets, the
  box-art window, Game memory and the multiplayer window only paged, jumped or did nothing, and a press on a drop-down's bar chose the row
  beside it. They share one drag (`gui/src/bars.rs`); a press above or under the thumb scrolls by a page.
- A column of Compiled Games pulled to its narrowest keeps that width at every scale. At 125 % its width, kept in whole pixels, came back a
  fraction under the least one and was refused, so the column sprang back to its first width.
- « Open the ROM folder » opens the folder with the ROM selected on Windows. On Linux the folder opens alone, as before.
