## Sega Saturn: two pictures of Virtua Fighter Remix (1.20.0)

- **A band across the screen** when a fighter left by the right side: the game places a sprite's corner past the 11 bits Sega documents, and the engine folded it back to the other side. Patch 47 is mstan's own later change
  to saturnllr (`48541a8`), used with his permission and put on the revision used here; a sprite whose corners are swapped is drawn inverted, as the manual says.
- **The upper half of the title missing** after the demo: the disc's data arrived at once, before the game had cleared its screen, and the game wiped them. A data read now takes the drive the time to get to its place (patch 48). The time,
  about 9 milliseconds (250,000 clocks), the same for every place on the disc, is a choice: Virtua Fighter Remix needs more than 50,000 clocks, and with 530,000, the figure the engine gives to the music, Sonic R lost 13 seconds at its start. No manual read
  gives one and no console was measured. It concerns every game: each read starts that much later, and the scenes that follow come a few pictures later.
- **Sound processor:** a sound driver that starts inside the vector table (Die Hard Arcade) is compiled too; it ran interpreted.
- **What moves:** the Sega Saturn's stamp only.
