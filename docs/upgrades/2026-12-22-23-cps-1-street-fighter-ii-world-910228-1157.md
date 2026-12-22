## CPS-1: Street Fighter II World 910228 (1.15.7)

`sf2ee` and `sf2ue` convert ([CPS1.md](CPS1.md#street-fighter-ii-world-910228)); they were refused before. The board model gained the
address of the CPS-B registers (`native/cps1_machine.*`), which moves the **CPS-1 and CPS-2 game stamps**, both already moving in 1.15.7.
Every other game's board description is unchanged. The quick states of 1.15.6 are refused on both machines, because their key holds that file;
the in-game saves are kept.
