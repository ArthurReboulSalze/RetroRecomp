# Sega Y Board

**Experimental, for developers only, and in development since 2 December 2026** (machine id `yboard`): the arcade board of Galaxy Force 2, G-LOC,
Power Drift, Rail Chase and Strike Fighter (1988 to 1991). The profile recognises romsets and is offered in no installation; development conversions exist
(section 3). Nobody has played one. Hardware fidelity, gameplay validation and physical latency are not claimed; what was measured is below, and equal to
MAME means equal to an emulator.

Sources and licences: [sega-yboard.md](../licenses/sega-yboard.md). The machine is a board model of our own after MAME's BSD-3-Clause files, the shared
68000 translation for the three 68000, and a counted interpreter for the rest. Much of it is shared with the [X Board](SEGA_XBOARD.md).

## 1. Scope

| In | Out |
|---|---|
| the romsets of MAME's `segaybd.cpp`: 20 sets of 21 | the link version of Power Drift (`pdriftl`), whose network board nothing emulates |

The program of a cabinet's drive board (`epr-11830.ic37`, `epr-11485.ic27`) and the R360's motion computer are not asked for: nothing runs them, and FBNeo's
archives do not hold them. No set is encrypted. The twin of an archive that FBNeo merges (a clone inside its parent's file) is read from it.

## 2. The board

| Part | What |
|---|---|
| Main, X and Y 68000 | 12.5 MHz each; 64 KiB shared RAM; 64 KiB for the main one and for Y, 32 KiB for X, of which 16 KiB with a battery |
| Maths | a 315-5248 multiplier and a 315-5249 divider for each |
| Sound | a Z80 at 4.03 MHz, a YM2151, a 315-5218 (SegaPCM) |
| Picture | zoomed sprites drawn in a plane of 512 x 512, read along slanted lines (the rotation); the sprites of the System 16B over it; 8,192 colours |
| Inputs | a 315-5296 and an MSM6253 converter whose fourth input is multiplexed |
| Interrupts | one « timer » interrupt (level 2) on line 170, the vertical blank (level 4) on line 223, both together 6, to the three 68000, for one line each |

The rate is MAME's: 60 pictures a second, « to be verified » in its source (the X Board's is 59.637). The place of the timer interrupt was found by trial in
MAME. Neither was measured on a board.

## 3. Where the work stands

| Stage | State |
|---|---|
| 1. Profile, catalogue, romset reader, registries | done: the five parent sets of FBNeo are read |
| 2. The board model, compared with MAME | begun: five games run, see below |
| 3. Conversions through the shared arcade player and loop | begun, see below |

<!-- YBOARD-MEASURES -->

## 4. Controls

With the shared arcade player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)): the left stick or the directions move the flight stick or the wheel (pulling back climbs, as on the
cabinet); the right stick's height moves the throttle, which stays where it is put, or the pedals; so do the first buttons of the pad that the game does not
read. Rail Chase has two guns. Power Drift's gear lever keeps its place on the cabinet (MAME: a toggle) and is a held button here: Button 3 pressed is the
other gear, until the player learns to keep one.
