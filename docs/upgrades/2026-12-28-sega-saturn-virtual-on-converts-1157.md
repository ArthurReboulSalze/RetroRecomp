## Sega Saturn: Virtual On converts (1.15.7)

- **Virtual On: Cyber Troopers (USA)** was refused after a quarter of an hour: 56 seconds into its route the game writes a sector into the CD drive's own memory, and it does so 2,604 times by the first fight. The engine now has that command (Put
  Sector Data, patch 43), written from Sega's « CD Communication Interface User's Manual »: the buffers are kept when the command is given, the sectors go through the drive's filters when the transfer ends, a full memory is said as the
  manual says, and a quick state keeps what was written.
- It serves every game, not this one. What the manual does not settle stops the game with its reason instead of a guess.
- A game may still ask the drive for something the engine lacks: copying or moving sectors between its buffers, the details of a buffered sector, a search by address, the subcodes. It is then refused by name, as before.
- **Two rotating planes in one layer** are drawn (patch 44): the parameter each dot takes is chosen by a table or by a window. Panzer Dragoon II Zwei needs it.
- **What moves:** the Sega Saturn's stamp only. Five games already converted (Guardian Heroes, Sonic R, Sega Rally Championship, PowerSlave, Quake) give the same pictures, sound and instruction counts with patch 43.
