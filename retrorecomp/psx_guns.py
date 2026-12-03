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

PAD, GUNCON, JUSTIFIER = 0, 1, 2          # psx_session.h: RR_PSX_PAD, RR_PSX_GUNCON, RR_PSX_JUSTIFIER
NAMES = {PAD: 'DualShock', GUNCON: 'GunCon', JUSTIFIER: 'Justifier'}

# serial: (port 1, port 2, evidence, title)
GUNS: dict[str, tuple[int, int, str, str]] = {
    # Tested on 28 November 2026 (the player's own disc): a shot aimed at the menu's Mission 1 panel starts Mission 1, one aimed at
    # its Mission 2 panel starts Mission 2. With the GunCon the same aim never selected Mission 2: the game reads the Justifier.
    'SLUS-00503': (JUSTIFIER, PAD, 'tested', 'Maximum Force (USA)'),
    # Listed: serials from Beetle's Redump table (database/psx_games.inc), devices from the games' own packaging. Two guns where the
    # game takes a second GunCon on port 2; a second Justifier plugs into the first one (not modelled), so those stay one gun.
    'SLUS-00405': (GUNCON, PAD, 'listed', 'Time Crisis (USA)'),
    'SLUS-01336': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (USA)'),
    'SLUS-00481': (GUNCON, GUNCON, 'listed', 'Point Blank (USA)'),
    'SLUS-00796': (GUNCON, GUNCON, 'listed', 'Point Blank 2 (USA)'),
    'SLUS-01354': (GUNCON, GUNCON, 'listed', 'Point Blank 3 (USA)'),
    'SLUS-00654': (GUNCON, PAD, 'listed', 'Elemental Gearbolt (USA)'),
    'SLUS-00293': (JUSTIFIER, PAD, 'listed', 'Lethal Enforcers I & II (USA)'),
    'SLUS-00335': (JUSTIFIER, PAD, 'listed', 'Crypt Killer (USA)'),
    # Tested on 3 December 2026 (the player's own disc): with the Justifier in port 1 the game starts its Die Hard 2 part (the shooter)
    # at once, with the pad its Die Hard part (the garage level). A mixed game: CHOICE below, the pad first.
    'SLUS-00119': (JUSTIFIER, PAD, 'tested', 'Die Hard Trilogy (USA)'),
    # Die Hard Trilogy 2: the gun in port 2, beside the pad in port 1. Tested on 3 December 2026 (the player's own USA disc): with a
    # GunCon in port 1 it stops at « Unsupported controller in controller port 1. Please insert either a standard controller or
    # DualShock into controller port 1 ». Batocera's light-gun spreadsheet (wiki.batocera.org, emulators:light_gun_game_spreadsheet,
    # read on 3 December 2026): « Gun scenes only (gun in port 2) »; its packaging and Wikipedia's GunCon page: the GunCon.
    'SLUS-01015': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (USA)'),
    # The other editions of the same games (serials and titles from Beetle's database/psx_games.inc at b76bfc5, Redump DAT 10974;
    # where a row names two serials, both are listed). Japanese titles: GunBullet is Point Blank, Gunbarl Point Blank 2, Gunbalina
    # Point Blank 3, Henry Explorers Crypt Killer.
    'SLES-01001': (JUSTIFIER, PAD, 'listed', 'Maximum Force (Europe) (En,Fr,Es,It)'),
    'SCES-00657': (GUNCON, PAD, 'listed', 'Time Crisis (Europe) (En,Fr,De)'),
    'SLPS-00666': (GUNCON, PAD, 'listed', 'Time Crisis (Japan)'),
    'SLPS-91087': (GUNCON, PAD, 'listed', 'Time Crisis (Japan)'),
    'SLPS-00635': (GUNCON, PAD, 'listed', 'Time Crisis (Japan) (Time Crisis + GunCon)'),
    'SCES-02776': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (Europe) (En,Fr,De,Es,It)'),
    'SCPS-45514': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (Japan, Asia)'),
    'SLPS-03188': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (Japan, Asia)'),
    'SCES-00886': (GUNCON, GUNCON, 'listed', 'Point Blank (Europe) (En,Fr,De)'),
    'SLPS-00930': (GUNCON, GUNCON, 'listed', 'GunBullet (Japan)'),
    'SLPS-91147': (GUNCON, GUNCON, 'listed', 'GunBullet (Japan) (Rev 1)'),
    'SLPS-00929': (GUNCON, GUNCON, 'listed', 'GunBullet (Japan) (GunBullet + GunCon)'),
    'SCES-02180': (GUNCON, GUNCON, 'listed', 'Point Blank 2 (Europe, Australia) (En,Fr,De,Es,It)'),
    'SCPS-45299': (GUNCON, GUNCON, 'listed', 'Gunbarl (Japan, Asia)'),
    'SLPS-01500': (GUNCON, GUNCON, 'listed', 'Gunbarl (Japan, Asia)'),
    'SLPS-91195': (GUNCON, GUNCON, 'listed', 'Gunbarl (Japan) (Rev 1)'),
    'SCES-03383': (GUNCON, GUNCON, 'listed', 'Point Blank 3 (Europe, Australia) (En,Fr,De,Es,It)'),
    'SLPS-03100': (GUNCON, GUNCON, 'listed', 'Gunbalina (Japan)'),
    'SCPS-10038': (GUNCON, PAD, 'listed', 'Gensei Kyokou Seirei Kidoudan - Elemental Gearbolt (Japan, Asia)'),
    'SCPS-45181': (GUNCON, PAD, 'listed', 'Gensei Kyokou Seirei Kidoudan - Elemental Gearbolt (Japan, Asia)'),
    'SLES-00542': (JUSTIFIER, PAD, 'listed', 'Lethal Enforcers (Europe)'),
    'SLPM-86025': (JUSTIFIER, PAD, 'listed', 'Lethal Enforcers Deluxe Pack (Japan)'),
    'SLES-00292': (JUSTIFIER, PAD, 'listed', 'Crypt Killer (Europe)'),
    'SLPM-86021': (JUSTIFIER, PAD, 'listed', 'Henry Explorers (Japan)'),
    'SLES-00445': (JUSTIFIER, PAD, 'listed', 'Die Hard Trilogy (Europe) (En,Fr,De,Es,It,Sv)'),
    'SLPS-00585': (JUSTIFIER, PAD, 'listed', 'Die Hard Trilogy (Japan)'),
    'SLES-02746': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (Europe)'),
    'SLES-02747': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (France)'),
    'SLES-02748': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (Germany)'),
    'SLES-02749': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (Italy)'),
    # Added on 3 December 2026 (none tested on a disc). Serials and titles: database/psx_games.inc. The gun is the one the edition's own
    # page on psxdatacenter.com names ("Compatible Light Guns" and the fields after it; P), and Wikipedia's "List of light-gun games",
    # PlayStation section (W), both opened that day; each comment says what they print. A game that takes either gun gets the GunCon.
    # No source says which of these read a second GunCon, so port 2 stays a pad.
    # P: "Konami HyperBlaster" on each of the five pages; W: Justifier/Hyperblaster.
    'SLUS-00164': (JUSTIFIER, PAD, 'listed', 'Area 51 (USA)'),
    'SLES-00578': (JUSTIFIER, PAD, 'listed', 'Area 51 (Europe) (En,Fr,De,Es)'),
    'SLES-03783': (JUSTIFIER, PAD, 'listed', 'Area 51 (Europe) (En,Fr,De,Es) (Midway Classics)'),
    'SLPS-00726': (JUSTIFIER, PAD, 'listed', 'Area 51 (Japan)'),
    'SLPS-00725': (JUSTIFIER, PAD, 'listed', 'Area 51 (Japan) (Special Pack)'),
    # P: "Yes", and its text "KONAMI ENFORCER Gun support" (Konami's gun); W: Justifier/Hyperblaster.
    'SCUS-94408': (JUSTIFIER, PAD, 'listed', 'Project - Horned Owl (USA)'),
    'SCPS-10016': (JUSTIFIER, PAD, 'listed', 'Horned Owl (Japan)'),
    'SCPS-10017': (JUSTIFIER, PAD, 'listed', 'Horned Owl (Japan)'),
    # P: "GunCon / Synchronized LightGun" on each page; W: GunCon, Europe and Japan only. The US edition (SLUS-01087) is left out: W
    # does not list it and P's own text says Capcom took the gun out of it, although its field prints the GunCon.
    'SLES-02732': (GUNCON, PAD, 'listed', 'Resident Evil - Survivor (Europe)'),
    'SLES-02744': (GUNCON, PAD, 'listed', 'Resident Evil - Survivor (France)'),
    'SLPS-02553': (GUNCON, PAD, 'listed', 'Biohazard - Gun Survivor (Japan)'),
    'SLPM-86749': (GUNCON, PAD, 'listed', 'Biohazard - Gun Survivor (Japan)'),
    # P: "Synchronized LightGun", other controllers "GunCon"; W: GunCon.
    'SCES-02543': (GUNCON, PAD, 'listed', 'Ghoul Panic (Europe) (En,Fr,De,Es,It)'),
    'SLPS-02680': (GUNCON, PAD, 'listed', 'Oh! Bakyuuun (Japan)'),
    # P: "Yes", other controllers "Guncon"; W: GunCon.
    'SCES-02569': (GUNCON, PAD, 'listed', 'Rescue Shot (Europe) (En,Fr,De,Es,It)'),
    'SLPS-02555': (GUNCON, PAD, 'listed', 'Rescue Shot Bubibo (Japan)'),
    # P: "Namco Guncon"; W: either gun.
    'SLUS-00630': (GUNCON, PAD, 'listed', 'Judge Dredd (USA)'),
    'SLES-00755': (GUNCON, PAD, 'listed', 'Judge Dredd (Europe)'),
    # P: "Guncon / Standard Light Gun"; W: GunCon. The port: Batocera's light-gun spreadsheet (read on 3 December 2026), « GunCon on
    # port 2 », the only source that names one: the pad in port 1, the gun in port 2 (since 3 December 2026; port 1 before).
    'SLUS-01398': (PAD, GUNCON, 'listed', 'Gunfighter - The Legend of Jesse James (USA)'),
    'SLES-03689': (PAD, GUNCON, 'listed', 'Gunfighter - The Legend of Jesse James (Europe) (En,Fr,De,Es,It)'),
    # P: "Yes (Konami Hyper Blaster)"; W: Justifier/Hyperblaster.
    'SLPS-00583': (JUSTIFIER, PAD, 'listed', 'Mighty Hits (Japan)'),
    # P: "Synchronized Light Gun Controller / Standard light Gun"; W: either gun.
    'SLES-02244': (GUNCON, PAD, 'listed', 'Mighty Hits Special (Europe) (En,Fr,De)'),
    'SLPS-02165': (GUNCON, PAD, 'listed', 'Mighty Hits Special (Japan)'),
    # P: "Synchronised Light Gun Controller [SLEH-00007]", the GunCon's number on P's own Rescue Shot page; W: either gun.
    'SLES-03278': (GUNCON, PAD, 'listed', 'Moorhuhn 2 - Die Jagd Geht Weiter (Germany)'),
    'SLES-03846': (GUNCON, PAD, 'listed', 'Moorhen 3 - Chicken Chase (Europe) (En,Fr,De)'),
    'SLES-03898': (GUNCON, PAD, 'listed', 'Moorhen 3 - Chicken Chase (Europe) (Es,It)'),
    'SLES-04174': (GUNCON, PAD, 'listed', 'Moorhuhn X (Germany) (En,De)'),
    # P: "GunCon (SLPH-00034)"; W: GunCon.
    'SLPM-86816': (GUNCON, PAD, 'listed', 'Simple 1500 Series Vol. 63 - The Gun Shooting 2 (Japan)'),
    # Not here, because the sources do not say it plainly: The Gun Shooting (SLPS-02474; P prints "No" and, two fields on, "GunCon") and
    # Guntu (SLPS-01106; P prints "None", W the GunCon).
    # The gun serves only part of the play, or no source says how much: CHOICE below lets the player plug the pad or the gun.
    # W: Justifier/Hyperblaster, "Ground Combat Sequences - Chapters 2, 11, and 12"; P (US, disc 1): other controllers "Konami Hyper
    # Blaster". Both discs of each edition.
    'SLES-00654': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Europe) (Disc 1)'),
    'SLES-10654': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Europe) (Disc 2)'),
    'SLES-00656': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (France) (Disc 1)'),
    'SLES-10656': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (France) (Disc 2)'),
    'SLES-00584': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Germany) (Disc 1)'),
    'SLES-10584': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Germany) (Disc 2)'),
    'SLES-00643': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Italy) (Disc 1)'),
    'SLES-10643': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Italy) (Disc 2)'),
    'SLPS-00638': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Japan) (Disc 1)'),
    'SLPS-00639': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Japan) (Disc 2)'),
    'SLES-00644': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Spain) (Disc 1)'),
    'SLES-10644': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Spain) (Disc 2)'),
    'SLUS-00381': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (USA) (Disc 1)'),
    'SLUS-00386': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (USA) (Disc 2)'),
    # P: "Yes"; W: GunCon (the Justifier works too, not stated on the box).
    'SLES-03990': (GUNCON, PAD, 'listed', 'Extreme Ghostbusters - The Ultimate Invasion (Europe) (En,Fr,De,Es,It,Nl)'),
    # P: "Guncon (SLPH-00034)", and a review that plays with the gun and the pad; W: GunCon.
    'SLPS-01322': (GUNCON, PAD, 'listed', 'Gunbare! Game Tengoku - The Game Paradise 2 (Japan)'),
    # P: "Guncom" (sic), "uses a Light-Gun"; W: GunCon.
    'ESPM-70003': (GUNCON, PAD, 'listed', 'Puffy no P.S. I Love You (Japan)'),
    # P: gun field "No", special controllers "GunCon [SLPH-00034]"; W: GunCon. The pad by default: a wrong row costs a player nothing.
    'SLPS-01081': (GUNCON, PAD, 'listed', 'Cellophanes (Japan)'),
}

# serial: GUN_FIRST (the gun by default) or PAD_FIRST (the pad plays it, the gun some of it). Only one-gun serials of GUNS: the choice
# is the port of that gun. A gun in port 2 beside port 1's pad comes first (port 1's pad plays the rest); the pad there serves a game
# that reads a second pad, or a player without a mouse.
GUN_FIRST, PAD_FIRST = 1, 2               # psx_game.h: RR_PSX_GUN_CHOICE (0: no choice)
CHOICE: dict[str, int] = {serial: PAD_FIRST for serial in (
    'SLES-00654', 'SLES-10654', 'SLES-00656', 'SLES-10656', 'SLES-00584', 'SLES-10584', 'SLES-00643',
    'SLES-10643', 'SLPS-00638', 'SLPS-00639', 'SLES-00644', 'SLES-10644', 'SLUS-00381', 'SLUS-00386',
    'SLES-03990', 'SLPS-01322', 'ESPM-70003', 'SLPS-01081', 'SLUS-00119', 'SLES-00445', 'SLPS-00585')}
CHOICE.update({serial: GUN_FIRST for serial in (
    'SLUS-01015', 'SLES-02746', 'SLES-02747', 'SLES-02748', 'SLES-02749', 'SLUS-01398', 'SLES-03689')})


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
