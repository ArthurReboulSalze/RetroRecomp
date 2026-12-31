## Sega Saturn: internal resolution, supersampling and texture filtering (1.20.0)

- The graphics page (F3) of a Saturn game has three choices, with the PlayStation's words: **Internal resolution** 1x or 2x, **Supersampling**, and **Texture filtering** Off, Bilinear or 3-point. All are off by default.
- **They are for the eye only.** The machine goes on drawing its own picture; each shape is drawn a second time, finer, by threads of its own, and the planes are composed again at that size (patch 45). The machine's picture, the sound and the
  quick states are the same whatever is chosen: checked on 4,400 fields of Sega Rally with six settings on 28 December. A part of the code
  was written again the day after; an independent reader then found the sprite chip's memory the same with and without the options over 900 rounds of drawings made at random.
- **Smoothing mixes colours, never colour numbers.** A palette is looked up first; transparent dots and end codes lend nothing. A sprite or a plane shown dot for dot stays sharp.
- A high-resolution or interlaced picture is shown as the console makes it: no effect in Virtua Fighter Remix's fights.
- No graphics card is asked for. 2x costs little; on a busy or slow PC, Supersampling at 2x may not hold full speed.
- **What moves:** the Sega Saturn's stamp only.
