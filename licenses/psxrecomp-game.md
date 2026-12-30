# This game was made with PSXRecomp

This program runs a PlayStation game with [PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp), Copyright (c) 2026 Matthew
Stanley (mstan, RetroPortingToolKit), with parts by the contributors named below. Retro-Recomp made it from the player's own disc.

**It is free, and it must stay free.** PSXRecomp is under the
[PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0). Nobody may sell this program, or ask for
a payment to download, open or play it. Its author's
[additional permissions](https://github.com/RetroPortingToolKit/psxrecomp/blob/main/PERMISSIONS.md) allow voluntary donations, sponsorship
and advertising around a project that uses it, as long as the program, its updates and its content remain free for everyone. Both texts
follow in full; they are what counts, not this summary.

**Changes.** Retro-Recomp builds PSXRecomp from the revision named in this game's report, with small corrections of its own, listed
in Retro-Recomp's source (`FIXES` in `retrorecomp/psxr_engine.py`). The corrections are Retro-Recomp's own lines, under Retro-Recomp's licence
(MIT), applied to PSXRecomp when the game is built; the program that results is under PSXRecomp's terms. Two files of Retro-Recomp do some of PSXRecomp's
work again, quicker, and follow its text (the drawing of the console's own picture, and where PGXP has nothing to do): they are under PSXRecomp's terms too,
used with its author's permission.

**Where some of PSXRecomp's code comes from.** Its authors say (`docs/PROVENANCE.md` in PSXRecomp) that parts of it follow the source of Beetle PSX, which is under the GPL: the
sound's envelopes, the instruction cache and the clock, the film decoder, times of the disc drive, the places of texture points and the cost of one sound copy. They are replacing them,
and this game holds them as they are today. They also name parts that follow DuckStation. **This game holds none of those**: Retro-Recomp takes them out when the game is built, or
puts its own in their place, written from public hardware documentation (`retrorecomp/psxr_parts.py` in Retro-Recomp lists each place). Those pieces are Retro-Recomp's own, under the MIT licence.

**The game itself.** These licences give no right to the original game or to the console's BIOS. They belong to their owners and are not to be
passed on. **This program's own file holds the player's disc**, and the player's BIOS when one was given; a copy of that BIOS (`bios.bin`) then stays in the
folder `datas/psxrecomp` beside it. Neither the file nor that folder is to be shared, not even for free. When no BIOS was given, the game runs on OpenBIOS, which
is free: its licence is below.

The texts below are, in order: PSXRecomp's licence, its additional permissions, its list of third-party parts, the licences of those parts,
and Retro-Recomp's own licence (MIT) with the parts it adds.
