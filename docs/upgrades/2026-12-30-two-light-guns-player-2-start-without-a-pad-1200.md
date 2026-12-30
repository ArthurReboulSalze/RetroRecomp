## Two light guns: player 2 has a Start without a gamepad (1.20.0)

In Lethal Enforcers I and II on the Mega Drive, the Mega-CD and the Super Nintendo, a second player who aims with a second mouse or a second gun, and has no gamepad, could not press
Start. That player's own Start key gives it now: **keypad 7**. F2 › Controls › player 2's keyboard moves it.

- It works before the second gun has been aimed or fired; so does the Start of a second player's gamepad, which waited for that until now. Player 1 (Enter, or the pad's Start) does not change.
- **The other two-gun games needed nothing:** on the arcade boards player 2's Start key already worked, and on the PlayStation the buttons of the gun are the mouse's.
- Nothing changes in a match, where each player is player 1 of their own PC.
- **What moves:** the host stamp of every machine (`native/hostkit/shell/rrhk_pointer.c`, `rrhk_input.c`, `hostkit_internal.h`), as already declared for this release.
