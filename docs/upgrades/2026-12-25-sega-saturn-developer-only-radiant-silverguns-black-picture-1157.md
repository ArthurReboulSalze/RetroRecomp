## Sega Saturn, developer-only: Radiant Silvergun's black picture (1.15.7)

- Radiant Silvergun (Japan) stayed black in its native build. Its first SH-2 empties a list of work, signals the second one, fills the list again
  182 clocks later and signals again. The native processors took turns of up to 256 clocks, so the second one saw one signal only, found the list
  as long as before, and never drew.
- A processor that signals the other one now waits, inside that very instruction, until the other has looked at its signal, for 256 clocks at
  most; one that waits for a signal, in a loop of any shape or asleep, stays within 16 clocks of the sender (patch 36). The console's flag
  holds one signal until the program has read it (SH7604 Hardware Manual, rev. 4.0, 11.2.5).
- What it does not do: turns are still taken, so the two processors are not in step clock for clock. A signal the other leaves unread for more
  than 256 clocks is lost to the next one, as it is on the console, and two signals a few instructions apart, which the console may count as one,
  are both seen. The patch's own test covers signals written by the program; one sent by a DMA controller is not in it.
- An answer ends the wait of the signal it answers, so two answers sent from inside that wait ("started", "done") both arrive. A second processor
  that is stopped, or a change of clock, ends every wait; the patch's test does both, and an NMI, at 80 moments, quick states included.
- Two small limits: while a processor waits like this, an event of the board (the end of a field, of a transfer) can reach the other one up to
  256 clocks late, about 9 microseconds; and keeping a quick state first plays the game on to the end of the wait, a few hundred clocks, so a
  field that ends just then is shown and heard while the state is being kept.
- **What moves:** the Sega Saturn's stamp only, a machine offered to nobody yet. Its preparation runs stay valid. Quick states of earlier Saturn
  builds are refused, cleanly.
