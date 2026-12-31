## Multiplayer: a mouse click bound to a trigger works in a match too (1.20.0)

In a mouse game of a computer (Amiga, Atari ST and the others), the pad moves the mouse and its buttons click. A click that the player had bound to L2 or R2, or to a direction of a
stick, worked alone and did nothing in a match. The match now reads the pad as the game does alone (`rrhk_action_on_pad`).

**Checked:** `tools/hostkit_padkeys_selftest.py`, each computer's own part with a virtual pad; the check fails on the former code. No match was played.

**What moves:** the host stamps of the computers, already moved in this release.
