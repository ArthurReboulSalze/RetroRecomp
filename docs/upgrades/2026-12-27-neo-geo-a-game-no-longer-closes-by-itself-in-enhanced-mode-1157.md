## Neo Geo: a game no longer closes by itself in enhanced mode (1.15.7)

**Blazing Star could close by itself after a few minutes of play, with no message.** In enhanced mode (on by default), a long burst of sound commands
within one picture made more sound than its buffer holds; what was too much overwrote the memory beside it. Since 1.15.0 the same could happen to any
Neo Geo game that sends such bursts. The buffer now holds two pictures' sound and the sound runs at most one picture ahead. Standard mode was never concerned.

**Compatibility**: convert your Neo Geo games again to receive it (their game stamp moves). Saves are kept.
