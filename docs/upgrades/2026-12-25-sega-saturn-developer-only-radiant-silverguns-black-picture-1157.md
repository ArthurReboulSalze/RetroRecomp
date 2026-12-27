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
  second one alone native. With both interpreted, 8,729 arrive (9,598 without). In the six games played for this change,
  the second processor sends one answer to a signal (4,692 of its 4,693 signals).
- **Limit, an answer that comes late:** a processor that works for more than 64 clocks before it answers, and reads its work only after that, may
  find it changed, in every mix of native and interpreted processors. Measured with a wait of 40 loops before the answer, on 3,232 pieces of
  work, replaced 200 clocks or more after the signal, read in time with the patch and without: both native 3,059 and 2,813, the second one alone
  native 3,200 and 3,046, but the first one alone native 2,578 and 3,065, and both interpreted 1,453 and 3,232. So the last two are worse
  than before.
- Two small limits: while a processor waits like this, an event of the board (the end of a field, of a transfer) can reach the other one up to
  256 clocks late, about 9 microseconds; and keeping a quick state first plays the game on until no processor waits: some hundred clocks, but up
  to about 18,400 (0.7 milliseconds) measured where signals go back and forth without end. After 512 turns no new wait begins,
  so such a game keeps its state too. A field that ends just then is shown and heard while the state is being kept.
- The patch's test holds each of these exchanges at 150 distances, in every mix of native and interpreted processors, against the figures of the
  engine without the patch, with the second processor stopped, the clock changed and quick states kept in the middle of them.
- **What moves:** the Sega Saturn's stamp only, a machine offered to nobody yet. Its preparation runs stay valid. Quick states of earlier Saturn
  builds are refused, cleanly.
