## Multiplayer: an Internet room listens on the VPN address its host types (1.15.7)

A host who chose **Internet** and typed his Tailscale address (100.x) as the public address gave a key that led to a closed port: the room
listened on the address of his home network only, and every guest was told that the port was closed. When the typed address is one of
the PC's own, the room now listens on it as well, on the same port, and the key names it once it does.

- **Typed before the room opens or while it is open:** both work, and nobody in the room is put out. An address of the PC typed before the
  room opens is kept: it was replaced by the one the box or the site gave.
- **If the room cannot listen there** (another program has that port, or the VPN's addresses are out of the ranges a room accepts, as
  Radmin VPN's 26.x and Hamachi's 25.x are), the room says so, the address stays out of the key, and the public
  address is looked for as usual.
- **Nothing changes for a host behind a box:** a public address that is not the PC's own is taken as before. The converter does not check
  it: if it does not lead to the PC, guests get no answer.
- **Local rooms** are the same. For friends on a VPN, a Local room on the VPN's address is still the simplest way.
- The protocol and the key are the same: a guest of 1.15.6 joins such a room.

Tested with two addresses of one PC, on Windows and on Linux (WSL); not yet through a real VPN.

**What moves:** no stamp.
