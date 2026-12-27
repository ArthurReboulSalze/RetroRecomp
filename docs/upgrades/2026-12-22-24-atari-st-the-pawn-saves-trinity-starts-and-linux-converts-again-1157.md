## Atari ST: The Pawn saves, Trinity starts and Linux converts again (1.15.7)

- **The Pawn saves.** A disk you change (Ctrl+Alt+Page Up or Page Down) is now noticed even after a game's own loader: the machine shows the
  write-protect signal of the disk leaving after any command, where Hatari showed it after some only. The Pawn saves to the blank save disk
  and a later game restores it; the first save or restore after the change still fails once, the second works. This behaviour is chosen, not
  measured on a real floppy controller ([ATARI_ST.md](ATARI_ST.md#5-known-limits)).
- **Trinity starts.** It asks for more than the low resolution: its desktop now starts in medium resolution (TOS 1.04 or EmuTOS). Only the
  disks of a reviewed list are changed.
- **On Linux**, a conversion with the bundled build tools (Retro-Anvil) stopped while the machine was compiled. It converts again.
- A game made earlier needs one new conversion. Quick saves made before may be refused; the file is left as it is.
- **What moves:** the **game stamp of the Atari ST** (the adapted Hatari, the player, the conversion). No other machine's.
