## Commodore Amiga 1200: RR-Chips runs in stretches too (1.20.0), no stamp moves

Nothing changes for a player. What made the second Amiga core in development fast on the Amiga 500 now holds for the Amiga 1200: a frame costs it about half of what it did, and no more than vAmiga in most authored
scenes ([native/amiga_chips](../native/amiga_chips/README.md#speed)). The Blitter moves its words many at a time where nobody looks at them in between, on both machines. What the Amiga 1200's chips answer is the same.
The Amiga 500's answers changed in three small places with the AGA chips: DMACONR's zero flag moves with the Blitter's own slots, no longer while it waits for the bus; a held fire button keeps its line low
whatever the program drives there; and the serial port sends, so SERDATR and its interrupt follow the words written to SERDAT (before, it always said it was ready).
Its development players refuse the quick states of an earlier build.

**What moves:** no stamp of any core that is offered. RR-Chips' own stamps move; no game of it is published.
