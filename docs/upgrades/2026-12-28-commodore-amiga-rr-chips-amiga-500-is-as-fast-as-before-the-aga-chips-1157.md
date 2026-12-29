## Commodore Amiga: RR-Chips' Amiga 500 is as fast as before the AGA chips (1.15.7)

RR-Chips had become slower on the Amiga 500 when it learned the Amiga 1200: Lotus 2 by 7 %, Turrican II by 4 % on our Linux machine, more on Windows. On that Linux machine both take
the time they took before again ([native/amiga_chips](../native/amiga_chips/README.md#speed)), and the Amiga 1200 is no slower. On Windows, joined to our own savings of the same days and looked at with the PC in use, Lotus 2 and Turrican II take a few per cent less than without it, and Zool 2 the same; not timed on a quiet PC yet. What the chips answer is the same: picture, sound and saves do not change.

A new test starts blits without waiting for the one before.

Work of Lorenzo Castelletta (pull request 45).

**What moves:** RR-Chips' own stamps (`amiga/chips`, `a1200/chips`), so the games made with it; converted again, they refuse the quick states of the earlier build. No game of vAmiga moves.
