## Game Boy Advance on Linux: the system's SDL2 no longer stops a conversion (1.15.7)

- **The fault:** the pinned Game Boy Advance engine looks for an SDL2 by itself. On a Linux where SDL2's development files are installed, as on Arch
  and its relatives, it took the system's shared library, and the conversion stopped at the link: « undefined reference: dlopen@GLIBC_2.34 »,
  « referenced by /usr/lib/libSDL2.so ». Told by a player of 1.15.6. Without Retro-Anvil the link could pass, and the game then asked for that library.
- **Now** the engine is given no SDL2 to find. The game keeps the one it is built with, inside its executable, and needs nothing from the system.
- The other machines name the SDL2 they build with; none looks for the system's.
- **What moves:** the **game stamp** of the Game Boy Advance. The game's own code computes the same.
