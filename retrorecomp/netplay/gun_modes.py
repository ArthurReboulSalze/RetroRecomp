"""How a light-gun game is played in a match (Arthur, 28 Nov 2026; the study in .build/next-version/gun-games.md). Pure.

Four modes, chosen in the lobby before the launch, carried with the host's pick (`control.Game.gun_mode`, lobby version 5) and
given to the match as its input mode (`sharing`):

* NONE (0): the game reads no gun; the host's input mode stands.
* TURNS (1), mode a, the default of every gun game: one gun, turn by turn (`seat_map.SHARED_TURNS`): only the holder aims, the
  gun goes with the turn, no two mice fight over it.
* GUN_AND_PAD (2), mode b: one gun for seat 1 and a pad for seat 2 at the same time, one controller per player (Duck Hunt's
  second player steers the ducks), only on a machine that still reads port 2's pad beside the gun (its profile's
  `netplay_gun_pad`: the Master System, the NES, the PlayStation; not the Mega Drive or the Super Nintendo, whose gun takes port 2).
* TWO_GUNS (3), mode c: two guns at the same time, one controller per player, seat 1 aims gun 1 and seat 2 gun 2 (Lethal
  Enforcers I and II with two Justifiers, Point Blank).

How many guns a game reads has one source per machine, the one its adapter is built from, written in its report: the Mega Drive's
and the Super Nintendo's `peripheral.guns` (guns16.py, RR16_GUNS), an arcade set's `peripheral.guns` (arcade_conversion.py), the PlayStation's `light_guns` ports (psx_guns.py); the Master
System's `peripheral.type` and the NES's `zapper` are one gun. A two-gun game plays TWO_GUNS and nothing else; a one-gun game plays
TURNS, or GUN_AND_PAD where the machine allows it and the game's gun is not port 2's (`choices`). What no machine can know,
a one-gun game whose second player plays a pad, is REVIEWED, data keyed by the dump (its SHA-256, the report's `rom.sha256`),
never game conditions in code; the host may choose GUN_AND_PAD for a game the table does not know. An export whose report says no gun (an older one included) has no gun mode;
its game's own HELLO still says its guns, and the worker refuses a mode that cannot play them (`session_pipe.check_hello`), so
nothing ever crashes on it.
"""
from __future__ import annotations

import re

from . import seat_map

NONE, TURNS, GUN_AND_PAD, TWO_GUNS = 0, 1, 2, 3
MODES = (NONE, TURNS, GUN_AND_PAD, TWO_GUNS)
NAMES = {NONE: 'none', TURNS: 'turns', GUN_AND_PAD: 'gun_and_pad', TWO_GUNS: 'two_guns'}
BY_NAME = {name: mode for mode, name in NAMES.items()}

# The devices a report names for a light gun (core.py, nes.py, console16.py, guns16.py), and the gun names of a port (the
# PlayStation's psx_guns.NAMES, the Saturn's saturn_guns.NAME).
GUN_DEVICES = frozenset(('light_phaser', 'zapper', 'menacer', 'justifier', 'super_scope', 'cabinet_gun'))
PORT_GUNS = frozenset(('GunCon', 'Justifier', 'Virtua Gun'))

# Reviewed (the machines' specialists, from conversions they already ran; Arthur's rule of 14 Nov 2026: rare cases as data keyed
# by the dump): SHA-256 of the dump -> GUN_AND_PAD, the one-gun games whose second player plays a pad. Every other one-gun game is
# TURNS; the two-gun games are their report's (TWO_GUNS), never this table's.
REVIEWED: dict[str, int] = {
    # NES, Duck Hunt (World), CRC32 4644085E: Game A's second player steers the ducks on a pad (nes specialist, 28 Nov 2026,
    # from a 1.6.6 conversion report; both console ports steer the duck in our engine, seat 2 stays on port 2).
    'ca0d31e6f3aa70204fa5af67803c6533851a28fa48a133e15d772d3667fa675a': GUN_AND_PAD,
}

_SHA256 = re.compile(r'[0-9a-f]{64}')


def valid(mode) -> bool:
    return isinstance(mode, int) and not isinstance(mode, bool) and mode in MODES


def guns_of_report(raw) -> int:
    """The light guns a conversion report says its game reads: 0 (anything it does not say, or says otherwise), 1, or 2 when the
    machine's own device table says two (the PlayStation's and the Saturn's `light_guns` ports, from psx_guns.py by serial and saturn_guns.py by the disc's header; the Mega Drive's and
    the Super Nintendo's `peripheral.guns`, from guns16.py; an arcade board's, from its set). A match carries two, so the third gun of
    a set that has three is not counted. A report from before `peripheral.guns` says one."""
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
    if peripheral.get('type') not in GUN_DEVICES and peripheral.get('device') not in GUN_DEVICES:
        return 0
    guns = peripheral.get('guns')
    return min(guns, 2) if isinstance(guns, int) and not isinstance(guns, bool) and guns >= 1 else 1


def pads_first(raw) -> bool:
    """Whether a two-gun game starts with a pad in both ports, the guns being the player's choice (a Sega Saturn disc that only names the gun:
    saturn_guns.describe). It is offered as a pad game, turns included; its own options say what the ports hold in the match."""
    ports = raw.get('light_guns') if isinstance(raw, dict) else None
    choice = ports.get('gun_choice') if isinstance(ports, dict) else None
    return isinstance(choice, dict) and choice.get('default') == 'Pad' and guns_of_report(raw) == 2


def pads_in_a_match(raw) -> bool:
    """Whether a game that reads a gun holds pads alone in a match (the PlayStation's PSXRecomp core: psxr_report.light_guns)."""
    ports = raw.get('light_guns') if isinstance(raw, dict) else None
    return isinstance(ports, dict) and ports.get('match') == 'DualShock'


def gun_on_port2(raw) -> bool:
    """Whether a conversion report says its one gun is port 2's, port 1 holding a pad (the PlayStation's `light_guns`: Die Hard
    Trilogy 2, Gunfighter). The holder then plays the pad and the gun as one player does on the console, and port 2 has no pad
    left for a second seat: « a gun and a pad » is not offered (`choices`), as on a machine whose gun takes port 2."""
    ports = raw.get('light_guns') if isinstance(raw, dict) else None
    if not isinstance(ports, dict):
        return False
    return ports.get('port2') in PORT_GUNS and ports.get('port1') not in PORT_GUNS


def has_gun(raw) -> bool:
    """Whether a conversion report says its game reads a light gun."""
    return guns_of_report(raw) > 0


def of_report(raw, machine: str | None = None) -> int:
    """The mode a game is offered in, from its conversion report: NONE without a gun or when its two guns are only a choice, TWO_GUNS for two, else the reviewed table's
    for its dump when its machine can play it (`choices`), else TURNS."""
    guns = guns_of_report(raw)
    if not guns or pads_first(raw) or pads_in_a_match(raw):
        return NONE
    if guns >= 2:
        return TWO_GUNS
    rom = raw.get('rom')
    sha = rom.get('sha256') if isinstance(rom, dict) else None
    if isinstance(sha, str) and _SHA256.fullmatch(sha) and REVIEWED.get(sha) in choices(TURNS, machine, gun_on_port2(raw)):
        return REVIEWED[sha]
    return TURNS


def sharing(mode: int, chosen: int) -> int:
    """The input mode a match plays in: the gun mode's when there is one, the host's `chosen` otherwise."""
    if mode == TURNS:
        return seat_map.SHARED_TURNS
    if mode in (GUN_AND_PAD, TWO_GUNS):
        return seat_map.PER_PLAYER
    return chosen


def pad_beside(machine: str | None) -> bool:
    """Whether a one-gun game of `machine` still reads port 2's pad beside the gun (its profile's `netplay_gun_pad`)."""
    profile = seat_map._profile(machine)
    return bool(getattr(profile, 'netplay_gun_pad', False)) if profile is not None else False


def choices(mode: int, machine: str | None, port2: bool = False) -> tuple:
    """The modes a gun game can be played in, the one in force included (the host's manual choice, Arthur's override for a game
    the table does not know): a two-gun game TWO_GUNS only; a one-gun game TURNS, and GUN_AND_PAD where its machine reads a pad
    beside the gun and the game's gun is not port 2's (`port2`: `gun_on_port2` of its report, `control.Game.gun_port2`).
    « Two guns » on a one-gun game would drop seat 2's aim, « a gun and a pad » where port 2 is the gun's would leave seat 2
    nothing: neither is offered. A mode decides the guns: TWO_GUNS is never a one-gun game's, so the game's count follows from
    the mode in force, whichever the host chose."""
    if mode == TWO_GUNS:
        return (TWO_GUNS,)
    if mode in (TURNS, GUN_AND_PAD):
        return (TURNS, GUN_AND_PAD) if pad_beside(machine) and not port2 else (TURNS,)
    return ()


def refusal(mode: int, chosen: int, machine: str | None, port2: bool = False) -> str | None:
    """Why `chosen` cannot be played for a game offered in `mode` (an interface string key, i18n `mp_gun_refused_*`), None when
    it can."""
    if chosen in choices(mode, machine, port2):
        return None
    if mode == TWO_GUNS:
        return 'mp_gun_refused_two_guns'
    if chosen == TWO_GUNS:
        return 'mp_gun_refused_one_gun'
    return 'mp_gun_refused_no_pad'


def note(mode: int, machine: str | None, seats: int = 0, port2: bool = False) -> str | None:
    """The line the host's choice shows under the modes it offers: why the others are missing (an i18n key), None when all are. A two-gun
    match of a game for three players says instead what its third player does."""
    offered = choices(mode, machine, port2)
    if not offered or len(offered) == 3:
        return None
    if mode == TWO_GUNS:
        return 'mp_gun_note_third' if seats == 3 else 'mp_gun_note_two_guns'      # 3 is a report's: a machine's own table never says it
    return 'mp_gun_note_one_gun' if GUN_AND_PAD in offered else 'mp_gun_note_no_pad'
