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
- An answer is given at once and its sender goes on, so a processor that answers first and does its work afterwards, as in Panzer Dragoon II,
  still finds it unchanged. A second processor that is stopped, or a change of clock, ends every wait.
- **Limit, two answers in a row** ("started", "done") sent while the first processor still waits: the second is often lost, as it was before, and in
  some cases more often. Of 9,600 answers 4 to 600 clocks apart, 7,290 arrive with both processors native (7,826 without the patch), 7,614 with the
  second one alone native. With both interpreted, two answers 20 clocks apart count as one, which they did not before (60 apart, both arrive). In
  the six games played for this change, the second processor sends one answer to a signal (4,692 of its 4,693 signals).
- **Limit, an answer that comes late:** a processor that works for more than 64 clocks before it answers, and reads its work only after that, may
  find it changed. With the first one alone native, 550 of 600 pieces of work are still read in time (495 without the patch), but with both
  interpreted 270 of 600 (526 without). With both native, or the second one, none is missed.
- Two small limits: while a processor waits like this, an event of the board (the end of a field, of a transfer) can reach the other one up to
  256 clocks late, about 9 microseconds; and keeping a quick state first plays the game on until no processor waits: some hundred clocks, but up
  to 13,762 (half a millisecond) measured, before the last correction, where signals go back and forth without end. After 512 turns no new wait
  begins, so such a game keeps its state too. A field that ends just then is shown and heard while the state is being kept.
- The patch's test holds each of these exchanges at 150 distances, in every mix of native and interpreted processors, against the figures of the
  engine without the patch, with the second processor stopped, the clock changed and quick states kept in the middle of them.
- **What moves:** the Sega Saturn's stamp only, a machine offered to nobody yet. Its preparation runs stay valid. Quick states of earlier Saturn
  builds are refused, cleanly.
