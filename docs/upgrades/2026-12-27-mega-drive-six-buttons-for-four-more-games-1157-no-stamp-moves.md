## Mega Drive: six buttons for four more games (1.15.7), no stamp moves

These games now get the six-button pad: X, Y, Z and Mode beside A, B and C (keys and pads: [MEGADRIVE.md](MEGADRIVE.md)).

- **WWF Royal Rumble**: its header names the ordinary pad only, but its own code looks for the six-button one and reads it.
- **Beyond Oasis (USA), Comix Zone (Japan) and Contra - Hard Corps (USA)**: their header asks for it, and our own table of games left it out.

**What moves:** no stamp. These four games are marked to be converted again, and no other.

**Proof:** `tests/test_game_rows.py`. The four were converted: native and interpreted runs match, and no interpreter was used on the routes. In a match of WWF Royal Rumble, X, Y and Z
each change what happens. Not checked: the extra buttons inside the three other games, a play by hand, Linux.
