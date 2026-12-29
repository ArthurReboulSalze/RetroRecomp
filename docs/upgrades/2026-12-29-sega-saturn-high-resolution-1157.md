## Sega Saturn: high resolution and interlace written again from the manuals (1.15.7)

- An independent reader held the high-resolution part of the engine (patch 28) against Sega's two video manuals and found rules without a source and faults. Those parts were taken out and written again from the manuals by an author who did
  not see them (patch 50): both fields of an interlaced picture, the 8-bit sprites, the edges of the windows, the limits of colour calculation, the mosaic, the moment when the sprite chip takes its settings.
- **What a player sees:** in 640 or 704 dots a turned plane was half as wide as it should be. The ring of **Virtua Fighter Remix** now goes on where it stopped short, the GAME OVER of **Die Hard Arcade** fills the screen, and its
  « LOADING... » is drawn. Games in normal resolution show the same pictures as before.
- Pairs of modes the manuals do not give (640 or 704 dots over 16-bit sprites, among others) are refused with the last picture kept, as every picture the engine cannot draw.
- **Sonic 3D Blast** stopped 30 seconds into its check: it loads a program over the loop in which the second processor waits. That processor goes on with what its cache holds, as on the console (patch 49).
- **What moves:** the Sega Saturn's stamp only. Quick states of games converted again are refused, as after every conversion.
