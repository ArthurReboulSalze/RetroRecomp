## PlayStation, PSXRecomp core: a game that answers BREAK itself (1.21)

Some games use the processor's BREAK instruction for themselves: they put their own handler on the exception and read what it leaves. F1 2000 does, and stops
when the answer is wrong. The PSXRecomp core refused such a game; now its handler runs, in translated code as in interpreted code, and the game goes on. The
report of a conversion counts the answers on each route (`breaks_its_own_handler_answered`), and a game's own report does too (`own_breaks_answered`).

One case is answered: the handler comes back just after the BREAK, with the stack and the status register as they were. Anything else (a handler that goes
elsewhere, calls the system or never comes back, a BREAK in the slot of a branch, no handler at all) is refused as before, and the message still names Beetle PSX.
The choice « Automatic » is unchanged: Beetle PSX stays the default.

- **What moves:** the game stamp of the PlayStation's PSXRecomp core alone: its games are offered an update, and nothing changes in them unless they use BREAK
  themselves. The games of Beetle PSX do not move.
- **Proof:** `tools/psxr_break_selftest.py` (sixteen small programs, no ROM), and F1 2000 to a race.
