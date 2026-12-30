## Sega Saturn: the light gun (1.20.0)

- **The light gun** (Sega's Virtua Gun, the Stunner in North America), from Sega's note STN-41 (patch 77): a game whose disc names it has one in each port, aimed with the mouse, a pad or a real gun that acts as a mouse, with the kit's gun page (F2), two guns in a match, and a row **Ports** that gives the pads back, kept for each game (`datas/ports`). Four games start with the guns
  (`saturn_guns.GUN_FIRST`), and only Virtua Cop 2 among them has the row, the one seen to start with the pads; any other that names the gun starts with the pads.
  Virtua Cop 2 plays with it, and a shot lands on the crosshair. Such a game's preparation plays with a gun and a pad (`retrorecomp/saturn_guns.py`), and its report has `light_guns`. Not modelled, and named in the report (`light_gun_light`): a real gun sees nothing in a dark place of the picture.
- **The engine's licence page, in each game,** gives the address of its author's written permission of 30 December 2026.
- **What moves:** the Sega Saturn's stamp only. Its games ask to be converted again; quick states of the earlier files are refused, saves are kept.
