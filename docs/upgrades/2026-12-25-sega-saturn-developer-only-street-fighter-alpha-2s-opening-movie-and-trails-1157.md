## Sega Saturn, developer-only: Street Fighter Alpha 2's opening movie and trails (1.15.7)

- The opening movie of Street Fighter Alpha 2 (USA) was not drawn: it uses the VDP2's vertical cell scroll, a scroll value for each column of
  eight dots, which the engine refused. It is drawn now (patches 34 and 35), in high resolution too, and mosaic has priority over it.
- What moved left a trail after the console's change of clock, which had cleared the VDP1's erase area. The area is kept now (patch 33).
- **What moves:** the Sega Saturn's stamp only, a machine offered to nobody yet. Its preparation runs are made again once (patch 33).
