## Nintendo 64: a conversion on Linux no longer stops on a missing OpenGL header (1.20.0)

- **On Linux, every Nintendo 64 conversion with Retro-Anvil stopped at its first step** with « GL/gl.h file not found », whatever the distribution and the packages installed. Retro-Anvil,
  the build kit used by default on Linux since 1.15.2, holds no OpenGL header and never reads the system's. One file of the core asked for it, for a renderer that these games do not
  have: their picture is drawn with Vulkan. It no longer asks. Same kit, nothing to download again.
- **A graphics card that cannot draw these games is named as the cause.** When its driver lacks what the renderer needs (a software renderer such as llvmpipe, for one), the converter
  said that the game was not supported. It now says that the card or its driver is not enough, and why.
- **For developers:** `tests/test_linux_headers.py` reads our sources, for every machine, as Linux does, and fails on a header that the kit lacks. For the Nintendo 64 it reads
  the core's too, where its checkout is there ([BUILDING.md](BUILDING.md#retro-anvil)).

**What moves:** the Nintendo 64's **game stamp**. On Windows the generated game is the same: the code and the data of the one file concerned are identical before and after.

**Proof:** Super Mario 64 (PAL), converted from the first step with Retro-Anvil on WSL Debian 13 and with llvm-mingw on Windows: the same 2,474 native blocks, and the traces of the two
routes (1,200 frames each: picture, sound, memory and processor) are identical byte for byte. WSL has no graphics card for Vulkan: the picture was drawn by llvmpipe, through a small
test layer that announces one extension the renderer asks for and never uses. No game was played on Linux.
