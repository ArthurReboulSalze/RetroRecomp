"""The light gun of each PlayStation port, for the games that read one (Retro-Recomp's own data, MIT).

Beetle PSX has the GunCon (Namco's G-Con 45) and the Justifier (Konami's), but no list of the games that read them, and a gun
cannot be detected from a disc: a game asks the port what is plugged in. So the guns are a reviewed table, keyed by the disc's serial
(SYSTEM.CNF's boot file, the same for every dump of one edition), never by a condition in code. A row says what each port holds; a
game not in it gets the DualShock on both ports, as before. Most guns go in port 1; a game that wants its gun in port 2 beside port 1's
pad (Die Hard Trilogy 2) has the pad in port 1 and the gun in port 2, aimed by player 1, who plays the pad too. `CHOICE` names the
one-gun games whose gun port may hold the pad instead: the gun serves only part of the game, or it sits beside a pad. The player
chooses in F2 (« Port 1 » or « Port 2 »: native/hostkit/adapters/rrhk_psx.c); the routes of a conversion run with the default.

`evidence` says where a row comes from: `tested` (a conversion of that disc, scripted shots aimed at two targets reached the
game as two different choices: docs/PLAYSTATION.md), or `listed` (the device named by the game's packaging or by the reviewed
lists the row's comment cites, not tested here). Each
edition has its own serial: the European and Japanese ones of the same games are listed with the US edition's devices (the
Japanese Justifier is Konami's Hyper Blaster). A wrong row only means the port holds the wrong device; the player then sees the
game ask for its controller.
"""
from __future__ import annotations

from . import gun_rows

PAD, GUNCON, JUSTIFIER = 0, 1, 2          # psx_session.h: RR_PSX_PAD, RR_PSX_GUNCON, RR_PSX_JUSTIFIER
GUN_FIRST, PAD_FIRST = 1, 2               # psx_game.h: RR_PSX_GUN_CHOICE (0: no choice)
NAMES = {PAD: 'DualShock', GUNCON: 'GunCon', JUSTIFIER: 'Justifier'}

# The rows are data in gun_rows.py (PSX_GUNS, PSX_GUN_CHOICE), in no stamp; a game's request holds its own row.
_DEVICE = {gun_rows.PAD: PAD, gun_rows.GUNCON: GUNCON, gun_rows.JUSTIFIER: JUSTIFIER}
_FIRST = {gun_rows.GUN_FIRST: GUN_FIRST, gun_rows.PAD_FIRST: PAD_FIRST}
GUNS: dict[str, tuple[int, int, str, str]] = {serial: (_DEVICE[one], _DEVICE[two], evidence, title)
                                              for serial, (one, two, evidence, title) in gun_rows.PSX_GUNS.items()}
CHOICE: dict[str, int] = {serial: _FIRST[first] for serial, first in gun_rows.PSX_GUN_CHOICE.items()}


def choice(serial: str | None) -> int:
    """Whether the player may plug the pad instead of the game's one gun, and which comes first (RR_PSX_GUN_CHOICE)."""
    return CHOICE.get((serial or '').upper(), 0)


def gun_port(serial: str | None) -> int:
    """The port of player 1's gun: 1, 2 (a gun beside port 1's pad), 0 for a game without a gun."""
    first, second = devices(serial)
    return 1 if first != PAD else 2 if second != PAD else 0


def devices(serial: str | None) -> tuple[int, int]:
    """The device of each port for a disc of this serial (the DualShock when the disc is not in the table)."""
    row = GUNS.get((serial or '').upper())
    return (row[0], row[1]) if row else (PAD, PAD)


def describe(serial: str | None) -> dict | None:
    """The report's line for a gun game, None for the others."""
    row = GUNS.get((serial or '').upper())
    if not row:
        return None
    result = {'port1': NAMES[row[0]], 'port2': NAMES[row[1]], 'evidence': row[2], 'source': 'retrorecomp/psx_guns.py'}
    first, port = choice(serial), gun_port(serial)
    if first:
        gun = NAMES[row[port - 1]]
        result['gun_choice'] = {'port': port, 'options': [gun, NAMES[PAD]], 'default': gun if first == GUN_FIRST else NAMES[PAD],
                                'routes': 'the default device'}
    return result
