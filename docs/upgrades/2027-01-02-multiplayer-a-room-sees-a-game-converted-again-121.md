## Multiplayer: a room sees a game converted again (1.21)

When your game was not the host's version, converting it again was not enough: unless you used the room's own button, the room went on
saying « Other version » until you left it and came back. The room now looks again by itself, within a second or two, whatever way the game was
converted, and also when it is renamed, moved, added or deleted. If the host converts the room's game again, it is picked again and
everyone is checked again. Nobody leaves the room.

A guest with another version now reads what to do in one sentence, with a **Reconvert** button and the progress of the conversion. When the
host's game is the older one, or comes from a newer Retro-Recomp, the room says that instead. The others read in the chat that the game
is being converted again, then that it is ready, or that the conversion failed.

After a match, the room's log (`datas/logs/room.log`) no longer says « the host's save could not be written back » for a game that keeps no save:
nothing was lost there. The game itself may still show « Save not updated » for a moment.

- **With 1.20.0:** the protocol is the same. A guest on 1.21 is seen by a host on 1.20.0; a guest on 1.20.0 still has to leave and come back.
- **What moves:** no stamp, no game converted again.
