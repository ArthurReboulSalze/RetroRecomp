## Amiga CD32 and Commodore CDTV on Linux: a conversion with Retro-Anvil builds (1.20.0)

With the default kit on Linux no disc of the two consoles could be converted: the build stopped on vAmiga's build stamp (`__DATE__`, `__TIME__`), as the Amiga 500's did
until 22 December. It stays a warning now (`native/amiga_cd32/CMakeLists.txt`).

**What moves:** the game stamps of the Amiga CD32 and the Commodore CDTV, both unreleased. The flag changes nothing the compiler makes.
