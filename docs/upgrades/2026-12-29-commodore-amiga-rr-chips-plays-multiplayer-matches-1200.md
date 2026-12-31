## Commodore Amiga: RR-Chips plays multiplayer matches (1.20.0)

A game made with RR-Chips can now be hosted and joined, on the Amiga 500 and the Amiga 1200, as one made with vAmiga: the rollback tier, the host's F8 / F9 and restart for everyone, the host's saves for the match and written back once at its
end. Both players need the same core: when it differs, the window names each one's.

- **A state is checked before it is loaded.** Every index and count the chips rely on is in range, or the whole image is refused and the machine stays as it was (`native/amiga_chips/src/fits.cpp`).
- **It is smaller**: the rows of the picture that were drawn, not the whole table. About 2.1 MB on the Amiga 500 and 3.7 MB on the Amiga 1200 for the self-test's program (at most 6.2 and 8.3 MB), where the Amiga 1200's was 9.8 MB.
- **A rollback shows the right picture**, also when a long blit ends a frame late: every row already drawn of the next picture is in the state. Only the picture was ever concerned, never what the match compares.
- **A guest who has the same game on both cores keeps their last session in the other one.** The host's is set aside when the match changed a save, so that it cannot bring an older save back.
- **A window always goes on answering.** A program that keeps the beam from the end of a frame gets it after the longest one a beam can make. No game known does it, and none of those tried moves by a frame.
- **It is the same bytes on Windows and Linux**, compared on that program.

Not there: joining a match already under way, closed for the Amiga with either core, and matches of games on floppy disks. Physical latency is not measured ([AMIGA.md](AMIGA.md#8-multiplayer-190)).

**What to do:** convert a game made with RR-Chips again to play a match with it. Its quick states of before are refused, with a message; its saves stay.

**What moves:** the game stamps of the Amiga 500 and the Amiga 1200, which had moved already in this version. The session of a vAmiga game shares its save table and its checks with this one now (`amiga_match_saves.h`,
`amiga_image_fits.h`); it plays the same.
