## Pad buttons by place, on every machine (1.20.0)

A player's report (issue 49): on a PlayStation or Xbox pad, the four buttons of a Super Nintendo game were each in the wrong place. A game's buttons now stand where the
console's own pad, or the arcade's panel, had them:

| Machine | Left | Bottom | Right | Top | L1 | R1 |
|---|---|---|---|---|---|---|
| Super Nintendo | Y | B | A | X | L | R |
| NES | | B | A | | | |
| Mega Drive, Mega-CD, 32X | A | B | C | Y | X | Z |
| Saturn (L and R on the triggers) | A | B | C | Y | X | Z |
| CPS-1 and CPS-2, games with six buttons | light punch | light kick | medium kick | medium punch | heavy punch | heavy kick |
| CD32 | green | red | blue | yellow | reverse | forward |

- **The other machines do not move**, nor do the arcade games with two or three buttons.
- **A Nintendo pad, or a pad with Nintendo's letters (many 8BitDo pads), on every machine:** the buttons stand at the same places as on any other pad. This puts the Game Boy and the Game
  Boy Advance right, whose A and B were swapped there. In the menus A still accepts and B still goes back, as printed.
- **A PlayStation pad's buttons are shown by their signs** (cross, circle, square, triangle) in the games' menus, on the gamepad page and in the notices, instead of A, B, X and Y.
- **On the CPS-1 and CPS-2, the games with six buttons now have a gamepad page of their own:** what you change in Street Fighter II no longer reaches Final Fight, nor the other way round,
  and what you had chosen before stays in both.
- **Buttons you chose yourself do not move.** If you had changed even one button of these on a player's page, that whole page stays as it was.
- **You want the new places on a page you had changed:** F2, that player's gamepad page, **Restore defaults**, the last row.
- A page once given back by an older version's **Restore defaults** counts as chosen by you: that version wrote its buttons in the file. Restore defaults again gives the new places.
- **You prefer the former ones:** on the same page, choose a button of the game and press the one you want on the pad: the two change places. It is kept for all the games of the
  machine, or for one game only with « Settings: This game ».
- A game converted before keeps its former buttons until it is converted again. The pad drawn on a phone's screen does not change.
- **What moves:** the host stamp of every machine (`native/hostkit/shell/rrhk_place.inc` is new; `hostkit.h`, `rrhk_input.c`, `rrhk_pointer.c`, `retro_menu.c` and the adapters), as already
  declared for this release; no game stamp of its own.
