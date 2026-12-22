## Sega System 32: opaque tile pens, sprites that blend with a layer below, pen priority (1.15.7)

The System 32 picture now also follows two newer MAME commits, checked by their author against real boards: pen 0 of a tile plane can be
opaque (`2ff302b`), a sprite can blend with a layer below that asks for it, and a tile plane's pens 8 to F can cover a sprite of its own
priority (`3fbae46`). A few games' pictures change where they use these: Dark Edge's sky, the title screens of Dark Edge, Rad Mobile and
Dragon Ball Z: V.R. V.S., Title Fight's backgrounds, Rad Mobile's rear-view mirror. What the games run is the same. A game made earlier keeps
its old picture until it is converted again: System 32 games are on the 1.15.7 reconversion list.

- **Quick saves made before are refused** with « No compatible quick state to load », and the file is left as it is: each sprite buffer
  now keeps a blend mark beside it, part of the state.
- **What moves:** the **game stamp of the Sega System 32**. No other machine's.
