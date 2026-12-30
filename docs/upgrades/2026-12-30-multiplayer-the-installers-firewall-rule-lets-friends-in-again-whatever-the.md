## Multiplayer: the installer's firewall rule lets friends in again, whatever the version (1.20.0, no stamp moves)

- **The fault.** Since 1.15.0 the converter runs from a folder of its own version, and the optional firewall rule of the Windows installer named another file: a host who had ticked it was closed to friends all the same. A permission given by hand in Windows was lost at each new version too.
- **Now** the installer's rule opens the ports the rooms use (24611, TCP and UDP, and 24612, UDP, to find PCs nearby), on private networks only, whatever the version. It replaces the former one. It is still optional, and not ticked at first.
- **If you update from the window,** the former rule stays as it was and lets nobody in: run the installer once and tick multiplayer. On a private network, a room says it: « Firewall: port 24611 is closed (TCP and UDP). The installer can open it: tick multiplayer. »
- To join a friend, there is nothing to allow in.
- A room on another port than 24611 is not covered by the rule; the room says which port is closed.
- The converter still reads the firewall only, and never changes it.
- **What moves:** no stamp.
