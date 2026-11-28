"""How a light-gun game is played in a match (Arthur, 28 Nov 2026; the study in .build/next-version/gun-games.md). Pure.

Four modes, chosen in the lobby before the launch, carried with the host's pick (`control.Game.gun_mode`, lobby version 5) and
given to the match as its input mode (`sharing`):

* NONE (0): the game reads no gun; the host's input mode stands.
* TURNS (1), mode a, the default of every gun game: one gun, turn by turn (`seat_map.SHARED_TURNS`): only the holder aims, the
  gun goes with the turn, no two mice fight over it.
* GUN_AND_PAD (2), mode b: one gun for seat 1 and a pad for seat 2 at the same time, one controller per player (Duck Hunt's
  second player steers the ducks, T2 on the Mega Drive).
* TWO_GUNS (3), mode c: two guns at the same time, one controller per player, seat 1 aims gun 1 and seat 2 gun 2 (Lethal
  Enforcers I and II with two Justifiers).

No emulator we read tells « two guns needed » at run time (the study), so modes b and c come from REVIEWED, a table of data keyed
by the dump (its SHA-256, the conversion report's `rom.sha256`), never from game conditions in code; the host may still choose
another mode in the lobby for a game the table does not know. Whether a game has a gun at all is its report's: the Master
System's `peripheral.type`, the NES's `zapper`, the Mega Drive's and the Super Nintendo's `peripheral.device`, the
PlayStation's `light_guns` (its own reviewed table by disc serial, which also says two guns: Point Blank 1 to 3). An export whose
report says none (an older one included) has no gun mode; its game's own HELLO still says its guns, and the worker refuses a mode
that cannot play them (`session_pipe.check_hello`), so nothing ever crashes on it.
"""
from __future__ import annotations

import re

from . import seat_map

NONE, TURNS, GUN_AND_PAD, TWO_GUNS = 0, 1, 2, 3
MODES = (NONE, TURNS, GUN_AND_PAD, TWO_GUNS)
NAMES = {NONE: 'none', TURNS: 'turns', GUN_AND_PAD: 'gun_and_pad', TWO_GUNS: 'two_guns'}
BY_NAME = {name: mode for mode, name in NAMES.items()}

# The devices a report names for a light gun (core.py, nes.py, console16.py, guns16.py), and the PlayStation's gun names of a
# port (psx_guns.NAMES).
GUN_DEVICES = frozenset(('light_phaser', 'zapper', 'menacer', 'justifier', 'super_scope'))
PORT_GUNS = frozenset(('GunCon', 'Justifier'))

# Reviewed (the machines' specialists, from conversions they already ran; Arthur's rule of 14 Nov 2026: rare cases as data keyed
# by the dump): SHA-256 of the dump -> GUN_AND_PAD or TWO_GUNS. Every other gun game is TURNS.
REVIEWED: dict[str, int] = {
    # NES, Duck Hunt (World), CRC32 4644085E: Game A's second player steers the ducks on a pad (nes specialist, 28 Nov 2026,
    # from a 1.6.6 conversion report; both console ports steer the duck in our engine, seat 2 stays on port 2).
    'ca0d31e6f3aa70204fa5af67803c6533851a28fa48a133e15d772d3667fa675a': GUN_AND_PAD,
    # Super Nintendo, Lethal Enforcers (USA): two Justifiers at once, proven in a two-player round (snes specialist, 28 Nov
    # 2026, from its conversion report; also the key of guns16.SNES_JUSTIFIER).
    '3bc5f296c3dbee012e93a5cf25568f9288ce87b34d74085401a560350eaca03f': TWO_GUNS,
    # Mega Drive, Lethal Enforcers (USA), CRC32 CA2BF99D: « 2 players gun & gun », each gun scores, checked headless (md
    # specialist, 28 Nov 2026, from its conversion).
    'afb7db0900395cdfdc95f8efb577a9aa815a83f95e36b03f5c702640e36360aa': TWO_GUNS,
    # Mega Drive, Lethal Enforcers II - Gun Fighters (USA), CRC32 4BFE045C: two Justifiers by the catalogue and the series, not
    # tried yet (hash of the player's dump by our reader, no conversion). T2 The Arcade Game stays out (« Menacer and pad » is
    # unverified): the host chooses it in the lobby if it plays so.
    '1e2786f1757efd8ff0674a90cf33bfc5a16395de698105db2ef04e425d756e7d': TWO_GUNS,
}

_SHA256 = re.compile(r'[0-9a-f]{64}')


def valid(mode) -> bool:
    return isinstance(mode, int) and not isinstance(mode, bool) and mode in MODES


def guns_of_report(raw) -> int:
    """The light guns a conversion report says its game reads: 0 (anything it does not say, or says otherwise), 1, or 2 when the
    machine's own reviewed device table puts a gun on two ports (the PlayStation's `light_guns`, from psx_guns.py by serial)."""
    if not isinstance(raw, dict):
        return 0
    ports = raw.get('light_guns')
    if isinstance(ports, dict):
        guns = sum(1 for key in ('port1', 'port2') if isinstance(ports.get(key), str) and ports[key] in PORT_GUNS)
        if guns:
            return guns
    if raw.get('zapper') is True:
        return 1
    peripheral = raw.get('peripheral')
    if not isinstance(peripheral, dict):
        return 0
    return 1 if peripheral.get('type') in GUN_DEVICES or peripheral.get('device') in GUN_DEVICES else 0


def has_gun(raw) -> bool:
    """Whether a conversion report says its game reads a light gun."""
    return guns_of_report(raw) > 0


def of_report(raw) -> int:
    """The mode a game is offered in, from its conversion report: NONE without a gun, the reviewed table's for its dump, else
    TURNS."""
    guns = guns_of_report(raw)
    if not guns:
        return NONE
    rom = raw.get('rom')
    sha = rom.get('sha256') if isinstance(rom, dict) else None
    if isinstance(sha, str) and _SHA256.fullmatch(sha) and sha in REVIEWED:
        return REVIEWED[sha]
    return TWO_GUNS if guns >= 2 else TURNS


def sharing(mode: int, chosen: int) -> int:
    """The input mode a match plays in: the gun mode's when there is one, the host's `chosen` otherwise."""
    if mode == TURNS:
        return seat_map.SHARED_TURNS
    if mode in (GUN_AND_PAD, TWO_GUNS):
        return seat_map.PER_PLAYER
    return chosen


def overrides(mode: int) -> tuple:
    """The modes the host may choose instead for a gun game (Arthur's manual override, for a game the table does not know)."""
    return (TURNS, GUN_AND_PAD, TWO_GUNS) if mode != NONE else ()
