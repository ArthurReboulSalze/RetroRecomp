## Commodore Amiga 500 and 1200: games on IPF disks, experimental (1.15.7)

Contributed by Lorenzo Castelletta.

An `.ipf` image that names the Amiga now converts like the other floppy disks: alone, as several files of one folder, in a `.zip` or in an
`.m3u`, with the player's own Kickstart ([AMIGA.md](AMIGA.md#2d-games-on-floppy-disks)). An IPF keeps the tracks as they were mastered, copy
protection included; the machine is given the file itself, never a cracked or rewritten copy.

**This format is not supported at 100% yet.** What to expect:

- **Read:** AmigaDOS tracks, tracks in a game's own format, unformatted tracks, and the usual Copylock (its slower and faster sectors).
- **Refused, with the reason and the track in the row:** weak bits, Speedlock, Adam Brierley and the rarer Copylock timings.
- A game that is read may still stop later, where its protection or its loader does something not met yet. If one does, please send it with « Report
  this problem », giving the file's name and its format.
- An IPF is a game of its own: its saves and its paths are not shared with the ADF of the same game.
- An Atari ST `.ipf` stays the Atari ST's: the file says which machine it is for.

**What moves:** the game stamps of the Amiga 500 and the Amiga 1200 (session, conversion, reader). No other machine's. For a game on ADF, ADZ or DMS disks and for
a WHDLoad install the machine is the same: the timing of protected tracks and the word restarted at each sync mark act only when a disk
of the game is an IPF, so `amiga_knowledge.GENERATOR_REVISION` does not move. The queue reads its `.ipf`, `.zip` and `.m3u` files again, once.
