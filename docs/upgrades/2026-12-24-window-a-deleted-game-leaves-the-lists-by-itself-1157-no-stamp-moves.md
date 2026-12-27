## Window: a deleted game leaves the lists by itself (1.15.7; no stamp moves)

A game deleted outside Retro-Recomp could stay in the list, greyed « Executable not found », until a scan by hand (a player's report).

- **It leaves at once**, in Compiled Games and in the front-end, when its folder answers and its executable is not there: when the window
  comes back to the front, when a list opens, and every three seconds while one shows for the disks of the PC itself. A network drive is
  not asked every few seconds, so that it may sleep.
- **It stays, greyed, with the reason** (« Drive not answering ») when its drive or its NAS does not answer, and comes back as it was once
  that drive answers. The front-end, which hid those games, shows them greyed too.
- **Why it stayed:** a game greyed while its drive was away, then deleted, had files that « did not change », and was never looked at again.
- **Nothing on the disk is touched:** saves, card, box art and records stay. A game that comes back has its favourite, its last date played
  and its « Custom settings » line again (the favourite and that line were lost before).
- A game renamed outside is found again under its new name, since its folder is read again.
- Each drive is asked by a thread of its own: a sleeping NAS holds neither the window nor the other drives.
- On Linux, a disk or a share that is not mounted is no longer taken for a folder of deleted games.
- The front-end keeps its chosen game when another leaves; when the chosen one leaves, the next takes its place.
- **What moves:** no stamp (the list, the window and its services are in none).
