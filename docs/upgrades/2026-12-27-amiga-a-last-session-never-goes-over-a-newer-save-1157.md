## Amiga: a last session never goes over a newer save (1.15.7)

- **« Resume last session » on the Amiga 500 and the Amiga 1200** now compares the game's saves with those the session knew. The games of one archive share their saves folder and each keeps a session of
  its own: a session left on one could bring back an older game, which then wrote its older saves over those made on the other. The same after `play --headless`, and when a game was open twice.
  The newest save wins, the game starts anew and says so.
- **Kept with its date, on every machine:** a session that gives way to a newer save stays beside the quick states as `.last.<date it was left>.old`, the five most recent of them. It was the one `.last.old` before.
- **On every machine, a session that another program has open** (a backup, a synchronisation) and that could not be set aside is no longer loaded over the newer save.
- A save held by another program when the game starts is not taken for a newer one: the session waits for the next start.
- **Every machine says it in the game:** « Saved since the last session: new start ». Only the log did.

**What moves:** the host stamp of every machine (the host kit: `rrhk_resume.inc`, `rrhk_last_session.inc`, `hostkit.h`, the words of the game menus), and the game and host stamps of the Amiga, the Amiga 1200, the CD32 and the CDTV
(`amiga_session.cpp`, `amiga_session.h`, `amiga_savefile.h`, `amiga_disksave.h`), all of which move in this release already. No game's picture, sound or code changes.
