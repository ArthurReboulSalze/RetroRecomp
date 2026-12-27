## The window stands upright and follows a finger (1.15.7; no stamp moves)

For a phone or a screen turned on its side (Arthur, 23 December 2026). A window wider than high is drawn as before, to the pixel.

- **Upright layout**, for a window higher than wide and under 900 pixels (before the display's scale). The header keeps the four tiles, the
  Visible switch, Leaderboard and Sign in; the logo, the motto and the player's name go. The conversion buttons stand over the list, which
  takes the whole width and the height. In Compiled Games the cover and its details stand under the list; the chevron beside the
  multiplayer handle folds them. A download has its own line under the buttons.
- The lists leave out what they can do without (file, box art, ROM size) until the others have a fair width. The player's choice of columns is not touched.
- The leaderboard keeps its points column when narrow (the gems without their names), and a multiplayer room uses the window's whole height.
- **Touch screens:** a tap is a click, a finger that slides scrolls the list, half a second without moving is a right click; handles, bars,
  sliders and the front-end's covers are pulled.
- The least window stays 1060 x 530, except where the first screen is higher than wide or `RETRO_RECOMP_TURNING_SCREEN` is set (a phone): 480 x 530.
- **What moves:** no stamp (the window is in none).
