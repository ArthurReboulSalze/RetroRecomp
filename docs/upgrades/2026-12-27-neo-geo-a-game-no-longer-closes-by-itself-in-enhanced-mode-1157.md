## Neo Geo: a game no longer closes by itself in enhanced mode (1.15.7)

**Blazing Star could close by itself after a few minutes of play, with no message.** In enhanced mode (on by default), a long burst of sound commands
within one picture made more sound than its buffer holds; what was too much overwrote the memory beside it. Since 1.15.0 the same could happen to any
Neo Geo game that sends such bursts. The buffer now holds two pictures' sound and the sound ends a picture at most one picture ahead. Standard mode was never concerned.

**Music no longer goes missing in enhanced mode.** Some games ask for a tune with two commands sent close together. When a picture ended between the two,
the second replaced the first before the sound processor had read it: Blazing Star could then stay silent, from its opening or later in a game. The two
commands now keep their distance across pictures as well. A program that waits for the sound processor's reply after each command is no longer slowed down.

Counted without a window, in enhanced mode, over the same 26,000 pictures of Blazing Star: 3 commands replaced unread before and none after with NeoFree
BIOS, 4 and none with the player's own BIOS. Street Hoop, Metal Slug 3 and Puzzle De Pon!, over 7,200 pictures of attract and 7,200 of play each,
lost none before or after. At the logo of Blazing Star with NeoFree BIOS, where the program waits for each reply, six commands of six are sent again (two
before), in the same 3.9 ms as in standard mode. In standard mode the picture, the sound and both processors are identical to the build before in all of
them. Nobody has confirmed the sound by ear yet, and no match between two PCs was played.

**Compatibility**: convert your Neo Geo games again to receive it (their game stamp moves). Saves are kept; quick states made before the new conversion
are refused cleanly.
