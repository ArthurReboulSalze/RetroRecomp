## Neo Geo: the black edges close at the bottom corners (1.15.7)

Metal Slug hides the 8 columns at each side of the picture behind black tiles, and in arcade mode the credit line (`LEVEL-4   CREDIT 00`) then
writes the whole last row of the same layer. Its blanks are transparent, so a square of scenery showed in the two bottom corners. MAME
0.289 shows the same corners: it is the game's own picture, not a fault of the conversion. The two corners are now painted in the black of
the edge above them. The picture keeps its 320 columns, nothing is cropped. Reported by Daxr1der on Discord.

The rule is general, with no list of games ([NEOGEO.md](NEOGEO.md)): an edge column that is black on at least 26 of its 28 rows is closed on the rows
its top or its bottom leaves transparent. A tile that draws anything is left as it is, and so is a game without a black edge.
It is a step of the display: the frames the conversion compares, the sound and the quick states are the same as before.

- **What moves:** the **game stamp of the Neo Geo** (`native/neogeo_fixmask.h`), which already moves in 1.15.7: its games are converted
  again once. No other machine moves, no engine revision is raised, and this change does not touch the key of the quick states.
- **Checked:** Metal Slug, 2020 Super Baseball, Puzzle De Pon! and Metal Slug 3 converted with 0 interpreted instruction on the
  qualification routes. Over 6,000 frames of play from a script, one frame in ten compared, the picture shown differs from the frame
  the engine sent in the two corner cells of Metal Slug only (2020 Super Baseball keeps its right band painted, as before). On 7,200
  frames of Metal Slug the hashes of the image, the sound, the processors and the RAM equal those of its 1.15.0 export. ROM-free: `tests/test_neogeo_fixmask.py`.
  Not checked: AES, and a whole game played by hand.
