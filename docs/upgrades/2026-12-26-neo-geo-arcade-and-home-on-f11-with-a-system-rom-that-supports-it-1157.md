## Neo Geo: Arcade and Home on F11 with a system ROM that supports it (1.15.7)

A Neo Geo game asks the machine whether it is an arcade board or a console by one bit (bit 7 of `$380000`). A system ROM can say, by a mark at `$C00600`,
that it supports a program that shows this bit as a console's for the whole session, while everything else stays the arcade board.

- **Now**, in a game converted with such a system ROM, **F11** restarts the game in **Home** or in **Arcade**, and the choice is kept (the same key as AES, for all
  the Neo Geo games of the folder). Where the archive also has `neo-epo.bin`, F11 has Arcade and Home only.
- **Without the mark nothing changes:** the bit is never touched, F11 has Arcade MVS and Console AES with `neo-epo.bin`, and says what is
  missing without it, as before.
- **Quick states** belong to one mode: a state of the other is refused and the game goes on. **Scores and memory card** are shared by both.
- **In a match** the host's mode is every seat's: `system=home` beside `mvs` and `aes`.
- **The conversion** plays a demo, a game and every button in Home against the reference, and checks states and saves in both modes. The report counts the
  interpreter fallback of these routes as it does for the others.
- An arcade-only cartridge still says « Arcade Only ».

**What moves:** the **game** and **host stamps** of the Neo Geo, and the **game stamps** of the machines that share its build file (CPS-1, CPS-2, Konami, System 16,
18, 24 and 32, X Board, Y Board, Mega-CD, X68000), where one optional argument was added and the games are the same. All of them already move in this release:
no game is converted again for this alone.

**Quick states:** kept.

**Proof:** `tests/test_neogeo_home.py` (the mark, the generated headers and the engine with it and without it, the routes).
With the usual BIOS, Puzzle De Pon! and Metal Slug converted before and after give the same picture, sound, processor and memory fingerprints on 15 runs (standard,
enhanced and console AES), native and reference. With a trial system ROM that carries the mark, Metal Slug, Last Resort and Zupapa play in Home: three routes each,
equal to the reference, no interpreted instruction; F11 both ways; a score of one mode read in the other. Not played: a match in Home between two computers.
