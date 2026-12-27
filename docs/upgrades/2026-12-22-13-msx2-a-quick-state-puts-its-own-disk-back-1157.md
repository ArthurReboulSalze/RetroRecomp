## MSX2+: a quick state puts its own disk back (1.15.7)

A quick state holds the bytes of the disk that was in drive A, but not which disk of the set that was. Loaded with another disk in, it wrote those
bytes on the disk in the drive: a game disk or the user disk then read as another one, and a write by the game afterwards (a save) kept that on the
copy beside the game. « Resume last session » loads the same way, so quitting with another disk than the first did it at the next start. A
state of a game of several disks now names its disk, and loading it puts that disk back in drive A first.

In a match, the host's F9 (and a correction under rollback) also puts a disk the game first wrote **after** the loaded state back as the match
began; before, that disk kept the later bytes. And asking a game for its save image, which only a match did and « Resume last session » now does
too, no longer puts the original disks back when almost every sector of three disks or more was rewritten: that is done where such a match
begins, and the game alone keeps its disks and saves them.

- **Quick states and last sessions of multi-disk games made before are refused**, the game going on and no disk touched (« No compatible quick
  state to load », « Last session is from another version: new start »; the old last session is set aside, not deleted). In-game saves on the user
  disk are not concerned. Cartridges and one-disk games keep their states.
- **A disk already damaged stays so**, this way or by the automatic change before 1.15.0 (below, the 1.15 betas included): delete the game's
  copies `datas/games/msx2plus-<identity>/disk-N.dsk` of the game disks (keep the user disk's) and the disks built into the game are used again.
- **What moves:** the **game stamps of the MSX, the MSX2 and the MSX2+** (`native/msx_machine/`): their exports are outdated once. No host or
  build stamp moves, and no other machine's.
