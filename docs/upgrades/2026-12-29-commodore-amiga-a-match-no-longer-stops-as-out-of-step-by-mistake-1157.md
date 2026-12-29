## Commodore Amiga: a match no longer stops as out of step by mistake (1.15.7)

With vAmiga, going back to an earlier state could go wrong when a long blit had held the processor past the end of a frame: what that frame had put off for the picture then ran in the state gone back to. A match goes back a few frames to take in a late
press, so two PCs could be told they were no longer in step; a quick state loaded at such a moment could show it too. The comparison between the PCs also spoilt one word it was comparing, the last on the chips' data bus. Both were found on a program written for our own
tests, and corrected. No game is known to have met them: Turrican II, which has such blits, played its matches to the end before and after.

**What to do:** convert your games again to play a match with somebody who has this version. A game that goes back to no state plays the same: the same pictures, sound and memory.

**What moves:** the game stamps of the Amiga 500 and the Amiga 1200, which had moved already in this version.
