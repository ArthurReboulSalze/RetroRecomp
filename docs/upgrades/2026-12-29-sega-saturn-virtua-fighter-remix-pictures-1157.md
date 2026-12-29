## Sega Saturn: two pictures of Virtua Fighter Remix (1.15.7)

- **A band across the screen** when a fighter left by the right side: the game places a sprite's corner past the 11 bits Sega documents, and the engine folded it back to the other side. Patch 47 is mstan's own later change
  to saturnllr (`48541a8`), used with his permission and put on the revision used here; a sprite whose corners are swapped is drawn inverted, as the manual says.
- **The upper half of the title missing** after the demo: the disc's data arrived at once, before the game had cleared its screen, and the game wiped them. A data read now takes the drive the time to get to its place (patch 48). The time,
  about 18 milliseconds (530,000 clocks), is the figure the engine already gave to the music, the same for every place on the disc; no manual read gives one and no console was measured. It concerns every game: each read starts that much later.
- **What moves:** the Sega Saturn's stamp only.
