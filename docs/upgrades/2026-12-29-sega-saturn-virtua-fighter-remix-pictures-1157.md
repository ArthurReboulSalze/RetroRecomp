## Sega Saturn: two pictures of Virtua Fighter Remix (1.15.7)

- **A band across the screen** when a fighter left by the right side: the game places a sprite's corner past the 11 bits Sega documents, and the engine folded it back to the other side. Patch 47 is saturnllr's own later change, put
  on the revision used here; a sprite whose corners are swapped is drawn inverted, as the manual says.
- **The upper half of the title missing** after the demo: the disc's data arrived at once, before the game had cleared its screen, and the game wiped them. A data read now takes the drive the time to get to its place (patch 48). The time
  is the engine's own estimate, not a measure on a console; loadings are longer by that much.
- **What moves:** the Sega Saturn's stamp only.
