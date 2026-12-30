## Game Boy Advance: no BIOS file needed, emibios, a free BIOS, is built in (1.20.0)

**A Game Boy Advance game needs no BIOS file any more.** [emibios](https://github.com/coolbho3k/emibios) 0.2.2, a free BIOS by coolbho3k (LGPL), is inside
Retro-Recomp. Drop a game, press Convert.

- **emibios is the BIOS of every new game**, even if you have set a BIOS of your own; the log says so once per run. Prefer yours? Choose **My own
  BIOS** in **Options → Machines → Game Boy Advance**; the field of your file shows there with that choice only. On the command line,
  `--gba-bios` takes your file, or `emibios`.
- **The games you made with your own BIOS keep it.** The first time you convert one of them again, a card asks you once: **Keep my BIOS** or **Switch to
  emibios**. Close it and nothing is converted. The rule is the Neo Geo's, for both machines now
  ([NEOGEO.md](NEOGEO.md#neofree-bios)); with games of both waiting, each has its own card.
- **What you will notice:** a game starts on emibios's own screen for about four and a half seconds, in place of the original's.
- **Your saved games stay.** Quick states (F8) belong to one BIOS: a game refuses one made with another BIOS, says why and goes on. Those of your
  games made with your own BIOS still load as long as they keep it.
- **In a multiplayer match, both players need the same BIOS.** When they differ, the room now says that, instead of "reconvert (firmware)". This
  sentence is new for every machine whose BIOS can differ.
- **Your own version of emibios** is accepted as your BIOS file: the LGPL gives you the right to change it and to use the change. A game made
  with emibios carries its licences and its source, and writes the source out with `Game.exe --write-sources FOLDER`.
- **Known limit.** About ten games play their music with the sound driver of the BIOS. We could run none of them with emibios. If one sounds wrong,
  choose your own BIOS for it. What was checked, and how, is in [GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md#the-bios).

**What moves:** the **game** and **host stamps** of the Game Boy Advance, which other changes of this release move already. The BIOS a game was made with is part of
that game's own request: no game is marked "to reconvert" because of the choice.

**Proof:** `tests/test_gba_bios.py`, `tests/test_bios_choice.py`, and the window's own (`gui/src/firmware_app.rs`).
