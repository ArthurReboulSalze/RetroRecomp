## Neo Geo: no BIOS file needed, NeoFree BIOS is built in, with Arcade and Home on F11 (1.15.7)

**A Neo Geo game needs no BIOS file any more.** [NeoFree BIOS](https://github.com/ArthurReboulSalze/NeoFree-BIOS) 0.3.1, our own free system ROM (MIT),
is inside Retro-Recomp. Drop a game, press Convert.

- **NeoFree BIOS is the BIOS of every new Neo Geo game**, even if you have set a BIOS of your own. Prefer yours? Choose **My own BIOS** in
  **Options → Machines → Neo Geo**; your archive's field shows there with that choice only. The log says so
  once per run while a BIOS of yours is set and you chose nothing. **If your BIOS has the console mode (AES), new games have NeoFree's Home on
  F11 in its place.**
- **The games you made with your own BIOS keep it.** Nothing you converted changes by itself. The first time you convert one of them again, a card asks you
  once, whatever starts it (Convert, Reconvert, the front-end, a multiplayer room): **Keep my BIOS** or **Switch to NeoFree**. Close it and nothing is
  converted; it asks again the next time. Your answer is the setting for your new games too, and you can change it in Options: no game is marked "to
  reconvert" because of it.
- **Switching never starts a long run by surprise.** With NeoFree BIOS chosen, "Convert all" leaves the games that are up to date with your own BIOS as
  they are. To switch one, select it and press Convert, or use Reconvert in Compiled Games. A game that has to be made again anyway takes the BIOS
  chosen. While the archive you set cannot be read (a disk that is off), the games made with it are left as they are. If no BIOS is set any more,
  every game of the run made with yours is converted again. The card of a game in Compiled Games names its BIOS.
  The command line never asks; `--ng-bios` still takes your archive, or `neofree`.
- **A game made with your BIOS is never made again with NeoFree BIOS unasked.** If you chose nothing, the command line makes it again with the BIOS
  you have set; if none is set any more, it leaves that game as it is and says how to choose. This holds for a game whose exe you
  renamed, or, while your BIOS is set, deleted by hand with its report still there. The same cartridge converted into another folder is a new game.
- **F11 changes between Arcade and Home** in a game made with NeoFree BIOS: the game restarts as on an arcade board or as on a console, and the choice
  is kept for the Neo Geo games of the folder. With your own BIOS, F11 is what it was (arcade MVS, and console AES with `neo-epo.bin`). If your BIOS has that console
  mode, the card says that Home takes its place. An arcade-only cartridge still says "Arcade Only". In a match, the host's mode is every seat's.
- **Your scores and your memory card follow.** A game you played with your BIOS and convert with NeoFree BIOS takes them over, after a check that it reads
  them; the settings of the BIOS menu and the memory card of the console mode are not taken. Your old save stays where it is, untouched. If the
  check fails, the game starts fresh. The report says what came, the card and the scores apart. **Close the game before you convert it**: while it
  is open nothing is taken, and it is tried again the next time you convert it, as long as you have not played the new one. The game's row in
  the queue and its card in Compiled Games say so while the scores wait.
- **Quick states** belong to one BIOS and one mode: a state of another is refused and the game goes on.

**What moves:** the **game** and **host stamps** of the Neo Geo, and the **game stamps** of the machines that share its build file (CPS-1, CPS-2, Konami,
System 16, 18, 24 and 32, X Board, Y Board, Mega-CD, X68000), where one optional argument was added and the games are the same. All of them
already move in this release: no game is converted again for this alone. The ROM itself is in no stamp: the BIOS a game was made with is part of that
game's own request.

**Quick states:** those a Neo Geo game made in 1.15.6 are refused once the game is converted again, with your own BIOS too: the build file is part of
their key, which other changes of this release move as well. **Scores, saves and the memory card are kept.**

**Proof:** `tests/test_neogeo_home.py`, `tests/test_neogeo_neofree.py`, `tests/test_neogeo_takeover.py`, `tests/test_bios_choice.py`, and the window's own (`gui/src/firmware_app.rs`); what was played with this release of
NeoFree BIOS, and what was not, is in [NEOGEO.md](NEOGEO.md#neofree-bios). Not checked: Linux, a match in Home between two computers.
