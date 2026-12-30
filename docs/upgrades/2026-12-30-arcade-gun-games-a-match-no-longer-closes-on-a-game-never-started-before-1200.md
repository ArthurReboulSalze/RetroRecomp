## Arcade gun games: a match no longer closes on a game never started before (1.20.0)

- **The fault.** Line of Fire (X Board) and Alien3: The Gun (System 32) set their guns by themselves the first time they start. When that first time was a match, the match closed at once, without a word, unless both players had each started the game alone before.
- **Now** the host's game sets its guns just before the match, once, and every player starts from it. The game's window comes a few seconds later that first time (a little under ten for Alien3 on a busy PC, more on an old one).
- **A guest's own game is not touched:** it sets its guns the next time that player starts it alone.
- A match can no longer save a memory whose guns are not set.
- **To have it:** convert these two games again, on every PC that plays the match, with this version. A copy made before still needs one start alone on each PC.
- **What moves:** the host stamps of the arcade boards that share this player (System 16, 18, 24 and 32, X Board, Y Board, Konami, GX400, Mitchell). What a game computes does not change.
