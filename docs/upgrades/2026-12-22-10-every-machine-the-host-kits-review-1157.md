<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Every machine: the host kit's review (1.15.7)

Four corrections of the player shell, in one move of the **host stamp of every machine**: a game made earlier is only upgraded (its
shell is rebuilt, nothing is discovered again). **No game stamp moves**, no text of the window changes, in-game saves are read as before.
Quick states are too, except on six machines whose states name the whole build: the **C64, Nintendo 64, X68000, Amiga 500 and 1200 and Atari ST**
refuse those of 1.15.6 (« No compatible quick state to load », the file is left as it is).

- **Linux, a match:** when Retro-Recomp closes or stops during a match, the game says « Connection to Retro-Recomp lost » and closes
  properly, as on Windows. It was killed at once.
- **F8 and F9** are refused while the game has not named its quick state file (the Game Boy during its first frame, or for a whole test
  run); nothing is written in the current folder any more. The Game Boy's F8 works in those runs too.
- **Resume last session** never loads over a save written since by a run that does not resume (`play --headless`, or a hidden
  test run of the game in its own folder): the waiting session is set aside as `<state>.last.old` and the game starts from the newer save. One
  limit: a save too large for a match is not compared ([HOST_KIT.md, D38](HOST_KIT.md#d38)).
- **For who writes an adapter:** `RrhkMachine.state_deferred` and `rrhk_state_done` are gone (no machine used them); `no_states` says
  that a build keeps no quick state ([HOST_KIT.md](HOST_KIT.md), D38 and D60).
