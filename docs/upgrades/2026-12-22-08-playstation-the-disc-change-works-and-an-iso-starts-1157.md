## PlayStation: the disc change works, and an ISO starts (1.15.7)

« Change disc » closed the lid on an empty drive in every game of several discs: the core holds only the discs it was given when the game loads, and it was given the
first one. The game's pack now holds a playlist of its discs (`psx_pack.py`) and the session loads it (`psx_session.c`); Restart keeps the disc in the drive (`psx_main.c`);
a quick state keeps a swap that was going on, and the core's lid follows a loaded state (`psx_beetle.py`). A 2,048-byte `.iso` opened the console's CD player instead of
the game: it is now read as Mode 2, and the checksum table the core computes for such sectors is fixed (`psx_beetle.py`, `psx_pack.py`). Such an image still lacks the
game's films and XA sound. Every conversion now changes to each further disc, restarts on it, plays it and loads a quick state of it; a disc the core does not have in its
drive refuses the conversion (`psx_conversion.py`). **What moves:** the PlayStation's game stamp: each PlayStation game is converted once more. A game of one disc plays the
same. Memory cards are kept (same file, same name); a quick state of an earlier export is refused with its notice and left as it is, as at every move of this stamp.

Three behaviours of the machine now match the console's (SWC2 with the GTE off, GPUSTAT bit 15 after GP0(E1h), a DMA channel disabled in DPCR):
six games play the same, frame by frame (docs/PLAYSTATION.md, section 5).

A game of several discs now changes disc by itself when it asks for another one and waits for the lid (Final Fantasy VII, Metal Gear Solid);
the options' « Automatic disc change » row turns it off, and Change disc (N) stays (docs/PLAYSTATION.md, section 1).

The discs of one game kept as separate files (« Game (Disc 1).cue », « Game (Disc 2).cue ») are now one row and one game holding them all, instead of one game
per disc (docs/PLAYSTATION.md, section 1). Such a game is a new game with its own identity: the exports made of each disc alone stay as they are, and their
memory cards stay beside them. When such exports are in the games folder, the row's menu offers « Old exes, one per disc »: Keep both (the default, the new game
gets a name of its own) or Replace disc 1's exe (it is removed like Delete game, for good on a network or removable drive, and the new game takes its name). After the line, the disc exes still there are
removed (Remove, as Delete game does: to the Recycle Bin, for good on a network or removable drive, which the question says) or kept
(Keep, the default); their saves always stay.
The new game's memory card is made from the disc exes' cards the first time it is delivered, never over a card (`earlier_exports.py`, `psx_cards.py`).
Compiled Games and the front-end's gamelist show a disc exe beside its whole game as « (Disc 2 of 2) ». In a multiplayer room, a guest whose discs are grouped
otherwise than the host's is told « other version », by the identity rules, instead of « not found ». Nothing here moves a stamp beyond the PlayStation's.
An EBOOT made by some PSP tools (the same table of contents on every disc: one data track, a lead-out of 27:19:22) gave the game a disc cut at
about 270 MB: the game stopped after the PlayStation logo, on a black screen (Arthur's French Command & Conquer and Red Alert). The game now gets
the whole image the EBOOT holds; its identity is unchanged, so its reconversion replaces the export and keeps its memory card.

The names a disc set is read from grow for every machine of CDs (the PlayStation and the Philips CD-i): « (CD 1) », « (Disque 1) », « (Disco 1) »,
« (1 of 2) », and « - Disc 1 » or « CD1 » at the end of a name, beside « (Disc 1) »; what the discs hold still decides. A sheet and the image of the same
name beside it are one disc. On a pad, Change disc is Select + R1 held half a second (the F1 page names it).

The same move of the stamp carries three checks of the conversion (`psx_conversion.py`, the PlayStation's own): each route row of the report says that the
route equals its reference and that the routes ran on the delivered file (the release check read them as differing); the quick-state check refuses twenty
damaged states and checks that loading a missing one creates nothing (`console16_states.py`, owned by the PlayStation alone); and an EBOOT whose table of
contents lists no music track while it holds CD audio is named in the log and the report (its music is not heard; the game plays the same). A disc the
conversion only identified reports the profile's status. No other machine's stamp moves.
