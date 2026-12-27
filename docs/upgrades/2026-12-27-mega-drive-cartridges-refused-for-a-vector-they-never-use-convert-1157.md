## Mega Drive: cartridges refused for a vector they never use convert (1.15.7)

Seven cartridges of a library of 1,015 were refused at the conversion, with "vector outside the ROM" or "stack outside the RAM": Fun 'n Games, Jerry Glanville's
Pigskin Footbrawl, Snake Rattle n Roll, Home Alone, Exodus, Joshua & the Battle of Jericho, and a prototype of The Young Indiana Jones Chronicles. Modified
games that start in the unused end of the header were refused too. A console starts all of these: it only loads the first two values of the
cartridge, and reads an interrupt's address when that interrupt comes.

- The address of an interrupt is no reason to refuse any more, nor is a first stack outside the RAM (Home Alone sets its own before it uses one).
- The program may start anywhere from `$8`, where the first two values end; it had to be at `$200` or later.
- A file that is no cartridge is still refused, and the message says what is wrong: an odd stack, or a first instruction outside the file or at an odd address.

The other cartridges of that library are read as before, and the five that are refused for another reason still are (three with a mapper that is not supported, two prototypes).

**What moves:** the **game stamps** of the Mega Drive and the 32X, which share this check and already move in this release. The games that converted before are the same.

**Proof:** `tests/test_megadrive.py`, `tests/test_megadrive_illegal_start.py`, and the conversion of the seven: each reached play, and its
native program and the same one interpreted gave the same pictures, sound and memory over 2 x 3,600 frames. Six used no interpreter on those routes; Young Indiana Jones used it
for 5,118 instructions of the main processor out of 77 million. Not checked: the modified games, none of which is in that library; played by hand; Linux.
