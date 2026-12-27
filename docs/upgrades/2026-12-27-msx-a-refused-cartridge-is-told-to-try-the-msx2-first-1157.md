## MSX: a refused cartridge is told to try the MSX2 first (1.15.7)

Nothing in an MSX cartridge says which machine it is for, so a plain `.rom` or a ZIP outside an `msx2` folder is converted as an MSX1 game
unless you choose otherwise. An MSX2 cartridge given that way often failed, and the refusal only advised your own MSX BIOS, which could not
help. It now says first: « If it is an MSX2 game, choose MSX2 in the system menu and convert it again. », then, under C-BIOS, that your own
BIOS may start an MSX1 game. It does not claim that the cartridge is an MSX2 one.

- **Where it says so:** a game that never gets past the BIOS's start-up, one that runs into empty memory, one whose mapper is not recognised,
  one whose picture never changes, and a cartridge that starts as an MSX-BASIC program.
- A cartridge already converted as an MSX2 or MSX2+ game keeps the advice it had; the BASIC refusal now names that machine's own BIOS.
- **What does not change:** how the machine is chosen, which cartridges are refused, and every game that converts.
- **What moves:** the **game stamps of the MSX, the MSX2 and the MSX2+** (`msx_conversion.py`), already moved in 1.15.7 by the quick states of
  the disk games. No host or build stamp, and no other machine's.
