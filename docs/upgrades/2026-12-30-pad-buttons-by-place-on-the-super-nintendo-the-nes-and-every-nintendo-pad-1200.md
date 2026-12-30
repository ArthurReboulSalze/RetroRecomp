## Pad buttons by place on the Super Nintendo, the NES and every Nintendo pad (1.20.0)

A player's report (issue 49): on a PlayStation or Xbox pad, the four buttons of a Super Nintendo game were each in the wrong place.

- **Super Nintendo:** the bottom button is now B, the right one A, the left one Y and the top one X, as on the console's own pad. **NES:** the bottom button is B, the right one A, as on
  our Game Boy. For both players.
- **A Nintendo pad, or a pad with Nintendo's letters (many 8BitDo pads), on every machine:** the default buttons now stand at the same places as on any other pad. This puts the Game Boy
  and the Game Boy Advance right, whose A and B were swapped there; on the Super Nintendo and the NES such a pad was right and stays so. The menus do not change: A accepts, B goes back,
  and F2 shows the letters printed on your pad.
- **Buttons you chose yourself do not move**, whatever the pad. If you had changed even one of the four buttons on a player's page, that whole page stays as it was.
- **You want the new places on a page you had changed:** F2, that player's gamepad page, **Restore defaults**, the last row.
- A page once given back by an older version's **Restore defaults** counts as chosen by you: that version wrote its buttons in the file. Restore defaults again gives the new places.
- **You prefer the former ones:** on the same page, choose A and press the button you want: the two buttons change places. On the Super Nintendo, do the same with X. It is kept for all the
  games of the console, or for one game only with « Settings: This game ».
- A game converted before keeps its former buttons until it is converted again. The pad drawn on a phone's screen does not change.
- **What moves:** the host stamp of every machine (`native/hostkit/shell/rrhk_place.inc` is new; `hostkit.h`, `rrhk_input.c`, `rrhk_pointer.c`), as already declared for this release; no
  game stamp of its own.
