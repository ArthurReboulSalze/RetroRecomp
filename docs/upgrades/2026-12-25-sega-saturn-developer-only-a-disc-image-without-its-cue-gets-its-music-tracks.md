## Sega Saturn, developer-only: a disc image without its .cue gets its music tracks back (1.15.7)

- A lone raw image (`.bin`, `.img`) of a disc with music was read as one data track: no music, and a game that looks for its music in the
  disc's table of contents left for the console's CD player (Panzer Dragoon II). The converter now works the tracks out of the image
  (`retrorecomp/saturn_tracks.py`). Only the start of the first music track is sure, the next ones are guessed from the silences: the log, the
  report (`disc.track_list`) and a warning in the window say so.
- Measured on eight discs whose tracks are known: their 106 music tracks found, none invented, each start 0 to 2 sectors after the real one.
- A disc whose tracks cannot be worked out, a cut image, or a file that is only the first track of its disc is refused with the reason. A
  `.cue` of the same folder that names the image always wins, whatever its own name; when it cannot be read its own reason is given, never a
  guess; beside a lone image that holds for an empty sheet, or one saved in an encoding the reader does not know, too. Nothing is written beside the player's file.
- **What moves:** the Sega Saturn's stamp only, a machine offered to nobody yet. The identity of such an image changes with its tracks, so an
  older export made from it is no longer matched to it.
