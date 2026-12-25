# The Amiga 500's chips in Rust (RR-Chips)

The Amiga's second core, in development and offered to no player (`retrorecomp/machine_cores.py`, [AMIGA.md](../../docs/AMIGA.md)). One small MIT library of our own, no
dependency, with a C interface (`include/rr_amiga_chipset.h`): Agnus (OCS/ECS, PAL) with its Copper and its Blitter, Denise (OCS), Paula with the Amiga 500's two filters, the two
CIAs, the keyboard and the control ports, and `machine`, which joins them with the memory map and the CPU's bus. Written with an AI (Claude) for Lorenzo Castelletta.

One call moves the machine by one colour clock; another is a word or byte the CPU reads or writes, which answers with the data and the clocks the CPU had to wait. The states are plain
values: a copy is a snapshot. The CPU is the caller's: a random program's in `check`, a game that Retro-Recomp has translated in `session`.

`session/session.cpp` takes the place of `native/amiga_machine/amiga_session.cpp` behind the same `amiga_session.h`. Retro-Recomp's player, its resload layer and the routines it
generated for the game are compiled unchanged. No file of vAmiga is, apart from Moira (MIT): the translated routines call its bus functions, and its interpreter is the counted fallback.

These chips are emulated, clock by clock, in our own code: they are not a translated program, and no figure here says hardware fidelity or latency.

## Try it

- `cargo test`: forty-six short tests, no other tool needed.
- `cargo run --release --example screen -- screen.bmp`: a whole screen by Agnus and Denise together: two playfields, a sky the Copper changes line by line, sprites, a high
  resolution band. `--example tune -- tune.wav`: twenty seconds of a tune of our own, played by Agnus and Paula. `bus` and `picture` draw one chip's work each.
- `python -B tools/amiga_chips_selftest.py` (from Retro-Recomp's root): an authored WHDLoad install, no game and no ROM, converted and played on both machines.
- `python -B check/run.py --rr <Retro-Recomp source folder>`: each chip and the whole machine against vAmiga (Retro-Recomp's pinned one) on random scenes and programs. It writes
  only in `--work`. `--scenes` and `--first` choose how many scenes, and which. The numbers name the same scenes with clang only: GCC works out a call's arguments in another order.
- A game: set `RETRO_RECOMP_AMIGA_CHIPS=1` and convert it with `--amiga-core chips`. It is measured and not published.

## What was compared

All with vAmiga, on Linux with clang, 24 December 2026, on scenes never run before; each run was repeated in part on Windows 11 with Retro-Recomp's compiler.

| What | Run | Differ | Compared at every |
|---|---|---|---|
| Agnus, six kinds of scenes | 3,000 | 0 | clock: who has the bus, address, word |
| Denise, six kinds of scenes, and collisions | 4,000 | 2 | pixel; line, for the collisions |
| Paula, six kinds of scenes | 12,000 | 0 | clock: converters, INTREQ, INTENA, ADKCON, level, bus |
| A CIA alone, seven kinds; both in the machine | 56,000; 4,000 | 0 | tick |
| Keyboard with answers of every length; control ports | 1,000; 100,000 readings | 0 | bit |
| The whole machine: random 68000 programs, seven kinds | 28,000 | 5 | instruction: registers, status, prefetch, clock; who has the bus; pixel; the RAM at the end |

- The scenes that differ are rare cases of bitplane DMA turned on in mid-line, Copper writes in the clock something else looks, and the left edge of the visible picture. Faults planted on the
  Rust side were noticed: 20 programs of 20, 12 to 20 scenes of 20 by kind.
- **Games** (the player's own installs, nothing of them is here): Rick Dangerous, Lotus Turbo Challenge 2, Shadow of the Beast, Turrican II, Pinball Dreams and Stunt Car Racer, converted by
  Retro-Recomp 1.15.6. Picture, RAM and registers of every frame, and the resload calls, equal to the conversion's vAmiga reference: 187,200 frames with the translated game, 180,000 with the
  interpreted CPU. Then on Windows 11, 43,200 frames, the same as on Linux. Lorenzo played all six there and found them good (25 December 2026).
- Those comparisons ran « like vAmiga » (`RR_LIKE_VAMIGA=1`, `rr_machine_like_vamiga`, off by default). In five places vAmiga does what the published hardware does not: a Copper that works in odd
  clocks after its DMA came on in one; sprite fetches before line 25 after a DMACON change; the mouse button's pin and POTGOR's lines, which a program cannot drive low; a keyboard that starts
  again and loses a code nobody answered; one that remembers nine keys and does not say when there were more. A game that polls such a thing takes another path, or the same one a clock later, and nothing after
  it could be compared. As shipped, the pictures of `main` and `explore` were all the same too.
- **The sound is not the same sample for sample**, and cannot be: the filters and the mixing are different code. For Rick Dangerous, over 3.46 million samples a route, the correlation is 0.997 or more, with
  one gain, one delay and the sides exchanged. It comes 3.2 ms earlier; channels 0 and 3 are left, 1 and 2 right, while today's games have them the other way round; a side does not leak into
  the other (6 of 35 parts in today's games). The other games' sound was heard, not compared.
- Interpreted instructions were 0 to 16 % in the short scripts and up to 59 % in a long one, past what the conversion had seen: it is the translation's coverage, the same with either machine.
- The picture's window: the box around the display windows of a frame (`rr_machine_take_window`) equals the reference's on one route of each game. One difference on purpose: where a game opens a
  window wider on one side, the other side gets the same margin.

## Where we leave vAmiga on purpose

The check stops the scene there, or sets the lines aside, and counts them. None of these was checked on a real Amiga.

Agnus:

- `stopped_odd_copper`: after bitplane DMA goes off, or Copper DMA comes on, in the middle of a line, vAmiga's Copper can go on in odd clocks. The published
  hardware gives it even clocks only.
- `stopped_outside_window`: with bitplane DMA off, or outside the vertical window, vAmiga can still fetch bitplanes, or keep sprites out, after
  a register write in mid-line.
- `stopped_early_sprite`: sprite fetches before line 25 after a DMACON write.

Denise:

- `lines_two_modes`: when BPLCON0 is written several times in a line and dual playfield or hold and modify changes, vAmiga draws everything after the first
  write in the mode of the last one. Here every write counts from its own place on.
- `stopped_sprite_tie`: a sprite's control word written up to five clocks before Agnus fetches the sprite's data. In vAmiga the control word can win over the data
  that came later. Here the later one wins.
- `lines_window_early`: DIWSTRT written at the start of a line (clocks $10 to $26). vAmiga decides early for windows that open left of the visible picture.
- `lines_past_the_end`: sprites at the far right, where the horizontal counter has started again: vAmiga never draws them. Lines are counted here when they differ there and nowhere else.
- Collisions: lines with attached sprites are not compared (vAmiga finds their collisions by colour and priority, the published rule by the sprites' bits). In
  dual playfield the four bits "odd planes with sprites" are not compared: vAmiga wants the even planes to match too where playfield 1 is in front.

Paula:

- `vamiga_skips`: vAmiga's output leaves out a byte when no new word came since the last byte of the same half, a guard its own header calls experimental. It
  is meant for very short periods, but with a normal one (124 or more) it also drops the low byte of a word when the next word comes late in it: 4 % of the bytes in
  the steady scenes. The published diagram plays them, and so does this Paula. The check applies vAmiga's rule to its own states and finds every output of vAmiga's
  (`unexplained_outputs` 0), so this is the only difference in what is heard.
- `stopped_odd_copper`: as for Agnus.
- POTGOR: a line driven low reads 0 here. In vAmiga the mouse's port reads 1 (not compared).

CIAs and keyboard:

- `port_b_quirks`: vAmiga leaves port B's bit 6 high when CRA is written, for pulses, in the tick timer B runs out: it asks the other timer's pulse. The bit is then not compared.
- Sending a second byte with timer A running out every other tick is left out: vAmiga is one turn of the clock short there.
- A key nobody answers: here, as published, the keyboard says $F9 and sends it again. vAmiga starts anew ($FD, $FE) and loses it. More than ten keys waiting: $FA, vAmiga is silent. Caps Lock:
  here the keyboard has its light and reports presses only.
- An alarm that matches a number the counter never shows (the lower twelve bits are back to 0, the upper not yet moved) rings, as in vAmiga. How long a pulse takes to reach a reading (20 ticks in CIA A, 43 in CIA B)
  is vAmiga's too: we have no document for it.

## Not covered

- Equality with vAmiga is not equality with the hardware.
- Known differences left in Agnus, with the kind and number of a scene that shows each (the built `agnus KIND 1 NUMBER` runs it alone):
  - the vertical window opened by a write in mid-line while bitplane DMA comes on (5: 70185);
  - a CPU write to COPJMP close to one of the Copper's own fetches (5: 30145, 50498);
  - a bitplane pointer written in a line's last clocks (5: 30155);
  - a sprite's pointer at the first line of sprite DMA (3: 50494).
  The causes are our reading of the traces, not proven one by one.
- Left out of Agnus's random scenes because they differ or were not worked out: DDFSTRT at $d8 or above, and DDFSTOP below $18; two writes to BPLCON0 less than about
  six clocks apart; a DMACON write two clocks after a BPLCON0 write; two writes to the same sprite register three clocks apart (a 68000 does not do that).
- The Blitter's one difference of the first step (four channels and fill: vAmiga leaves the last word unfilled) is left out of the scenes.
- Denise is the OCS one (8362): no ECS super high resolution, border or genlock bits, no NTSC. The half-brite pixel is given as a colour and a mark.
- Denise, open: with DIWSTRT's horizontal part below the counter's first position and DIWSTOP's beyond its last, neither comparator ever meets, and the window stays as it was. vAmiga shows
  the picture again on the first line of the next frame, we keep the border (5: 11000158). We do not know which the hardware does.
- The first line with bitplanes of each scene is not compared: vAmiga's window starts open after a reset.
- Two illegal modes follow vAmiga without a document to support them: hold and modify in high resolution is ignored, and which of the two high resolution pixels
  counts for a sprite's collision.
- No disk (DMA, controller, its interrupts), no serial port, no paddles (POTxDAT). A write to VPOSW sets LOF and does not move the beam; VHPOSW does nothing.
- No Kickstart has run on the machine. Not there either: Amiga 1200, NTSC, multiplayer, CD32 pads, a faster CPU.
- The two filters follow the circuit's component values and are tested against its formula, within 3 %. They were not compared with vAmiga's or with a real Amiga. The change of rate is
  an average of the clocks of each sample.
- Speed was measured for the Blitter alone: about the same as vAmiga's (9 to 13 ns a slot, both).

## Origin

Written from the published hardware description (DMA slots, fetch units, sprites, the Copper's instructions, the Blitter; parallel to serial converters, scroll,
priorities, collisions; the sound channels' state diagram), then settled by observing vAmiga from outside. vAmiga's Copper, Blitter, sequencer, Denise, pixel engine, Paula, CIA and keyboard code was not read, only class
headers, the event dispatch of the Blitter and the first lines of its DMA and register files; the check drives it through its class interface. Rules that come from
observation alone are marked "Observed on vAmiga" in the source.
