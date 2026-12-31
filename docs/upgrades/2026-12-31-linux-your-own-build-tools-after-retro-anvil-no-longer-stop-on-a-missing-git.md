## Linux: your own build tools after Retro-Anvil no longer stop on a missing git repository (1.20.0)

Reported on Discord (BootZ, Arch Linux). Retro-Anvil fetches the engines as archives, which are no git repositories. A player who then started the converter
with `RETRO_RECOMP_TOOLCHAIN=system` had each conversion stop on « fatal: not a git repository », on every machine whose engine the kit had fetched.

- **Now** the kit's own `git` stays in use for these folders; the compiler and all the other tools are the player's.
- **What moves:** no game changes.

**Proof:** on Debian 13 (WSL), the Nintendo 64's engine fetched by the kit, then asked for with the system's tools: refused with that message before, accepted after.
