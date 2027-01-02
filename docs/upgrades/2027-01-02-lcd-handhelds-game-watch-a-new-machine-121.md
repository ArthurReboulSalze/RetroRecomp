## LCD handhelds (Game & Watch), a new machine (1.21)

Drop a `.mgw` file of yours, alone or in a ZIP, and it becomes one executable: the whole little console on your desktop, in a window of its shape, clear around it. Click its
buttons, or use the keyboard (F1 shows the keys) or a controller. Drag it to move it, turn the wheel to resize it, right-click for the menu. Nintendo's Game & Watch of the 1980s
and other makers' LCD games; the 54 files we tried all convert ([GAME_AND_WATCH.md](GAME_AND_WATCH.md)).

- **Emulated, 0 % native by nature**, beside Adventure (ScummVM): a `.mgw` is a simulation of the console, not its program. The lists of machines call that family « Emulated » in
  the place of « Adventure ».
- **On Windows and Linux x86-64.** On Linux the console has its shape on X11 and through XWayland, and a plain black window under Wayland alone.
- **Linux, what is proved and what is not.** Proved on hidden screens (Debian 13 in WSL): the games convert, give the same pictures and sound as on Windows, and the
  window answered the mouse (Donkey Kong) and the keyboard (Egg). Not proved: a real desktop (GNOME, KDE, Steam Deck...), where nobody has looked or played yet. Tell us what you see.
- **No quick states, no picture effects, no multiplayer.** Scores, place and size are kept.
- A `.mgw` is a stranger's program: it has its limits of memory, work and files. When a game's script fails now and then, the game goes on and says so once, in its own language.
- **What moves:** no stamp of another machine. In the saved queue, only the `.mgw` files refused until now are read again. A ZIP that holds a cartridge and a `.mgw` together is
  now refused, as any ZIP of two games.
