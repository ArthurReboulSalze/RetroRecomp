## Amiga CD32: two playfields in their own colours (1.20.0)

Dangerous Streets drew its backgrounds in wrong colours down to a straight line across the stage, and right below it. The game moves the second playfield's colours at the start of every line (`BPLCON3`, PF2OF), and
vAmiga read that register when it drew the line, a little into the next one. It counts from the pixel it is written at now, in the two disc consoles' copy of vAmiga. The same stage in MAME 0.289 has the colours the
game has now. RR-Chips, the Amiga 1200's own core, had them right already.

**What to do:** convert Dangerous Streets again.

**What moves:** the game stamps of the Amiga CD32 and the Commodore CDTV, both unreleased.
