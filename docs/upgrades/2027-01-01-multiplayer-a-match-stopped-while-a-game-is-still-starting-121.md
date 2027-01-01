## Multiplayer: a match stopped while a game is still starting (1.21)

When a player left or the host stopped while your game was still opening, your room could go on believing that the match was running: no
other match could start until you closed the room. The match now ends there as it does anywhere else. And a room you close
while your game is starting closes at once; it waited for the game before.

- **What moves:** no stamp, no game converted again. The fix is in the converter, and the protocol is the same as in 1.20.0.
