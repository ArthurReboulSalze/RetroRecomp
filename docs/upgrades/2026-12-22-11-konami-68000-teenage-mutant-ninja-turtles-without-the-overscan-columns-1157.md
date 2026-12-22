## Konami 68000: Teenage Mutant Ninja Turtles without the overscan columns (1.15.7)

The Teenage Mutant Ninja Turtles board sends 320 columns, and its first 8 fall in the overscan of the monitor: a test on a real US 4-player
board found them drawn there, hidden on a monitor set up for the game ([MAME Testers 04790](https://mametesters.org/view.php?id=4790)).
At the start of a level the game leaves its own scenery there, a bar of wall colour down the left edge until the picture scrolls. The
picture of the 14 sets of this board (`tmnt` and its clones, two and four players) now starts at column 9: 312 columns, the right edge as before.
The flip of the screen still turns the 320 columns the chips send. Reported by Dax Rider on Discord.

- **What moves:** the **game stamps of the « base » unit of the Konami 68000** (`native/konami_machine/konami_board1.c`,
  `retrorecomp/konami_base.py`): the 14 Turtles sets and M.I.A. (`mia`, `mia2`), whose picture is unchanged. Their exports are converted
  again once; the quick states of 1.15.6 are refused (their key holds that file), the in-game saves are kept. The Turtles in Time, X-Men and Run and Gun boards do not move, and no other machine.
- **Checked** against MAME 0.289, whose picture keeps the 8 columns: with them taken off, MAME's frames and ours are compared pixel
  for pixel (`tools/konami_mame_compare.py`).
