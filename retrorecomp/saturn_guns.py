"""Sega Saturn games that take the light gun (Sega's Virtua Gun, the Stunner in North America).

No list is needed: the disc says it. The header names the devices a game takes, one letter each, and « G » is the Virtua Gun (Sega's note STN-41,
"Virtual Gun User's Manual", 4; at 50h of the header). A gun option is shown only for a game that says so (the rule of every machine: a gun only
where a game uses one). Read from the discs on 30 December 2026: Virtua Cop MK-81015, Virtua Cop 2 MK-81043, The House of the Dead MK-81802,
Crypt Killer T-9509H.

Each of the two ports holds a gun, or its pad again on the player's choice (F2, « Ports »: native/hostkit/adapters/rrhk_saturn.c). The letter says
that a game takes the gun, not that it is played with it all along: `GUN_FIRST` names the games that start with the guns. Any other game that takes
one starts with the pads and is prepared as every game, and the player plugs the guns."""
from __future__ import annotations

from .saturn_title import A, B, C, LEFT, RIGHT, START, UP

NAME = 'Virtua Gun'
# The product codes of the games played with the gun from end to end, each read from its disc.
GUN_FIRST = {'MK-81015': 'Virtua Cop', 'MK-81043': 'Virtua Cop 2', 'MK-81802': 'The House of the Dead', 'T-9509H': 'Crypt Killer'}
# Those of them seen to start, to start again and to play with the pads too: only they have the choice. A game that starts with the pads always has it,
# since its conversion plays with them.
PADS_SEEN = {'MK-81043'}
# How late the gun sees the beam, in dots and lines: a real one does, and each game takes away its own measure of it. Read in the game's memory after
# scripted shots at four places (30 December 2026); with the game's own value a shot lands where the player aims. A game not here has the engine's
# value between the two, and its own page to adjust the aim.
LATE = {'MK-81015': (33, 7), 'MK-81043': (45, 7)}
TRIGGER, GUN_START = 0x10, 0x20          # machine.h: SATURN_GUN_TRIGGER, SATURN_GUN_START

# What the preparation and the checks of a gun game press, in place of the common route: the gun in port 1 and the pad in port 2, so that both ways to
# play are reached and are native. The demo first; Start; then shots all over the picture and one beside it (the reload) in turn.
STARTS = (1500, 1800, 2100, 2400)
SHOTS_FROM, SHOT_EVERY, SHOT_FOR = 2600, 45, 6
PLACES = ((500, 450), (250, 500), (750, 500), None, (400, 350), (600, 600), (150, 400), None, (850, 400), (500, 650), (330, 550), None)
SHOTS_MAX = 88                           # the runner takes 96 pulses for a gun
PAD_HELD = (B, A, C, RIGHT, B | RIGHT, LEFT, B | LEFT, UP, A | UP)


def takes_gun(peripherals: str) -> bool:
    """Whether the disc's header (SaturnHeader.peripherals) names the light gun."""
    return 'G' in peripherals


def gun_first(peripherals: str, product: str) -> bool:
    """Whether the game starts with the guns, and is prepared with one."""
    return takes_gun(peripherals) and product in GUN_FIRST


def has_choice(product: str) -> bool:
    """Whether a gun game's player may give the pads back (F2, « Ports »)."""
    return product not in GUN_FIRST or product in PADS_SEEN


def config(peripherals: str, product: str) -> str:
    """The lines of the game's own header that give it a gun in each port; empty for the other games."""
    if not takes_gun(peripherals):
        return ''
    late = LATE.get(product)
    return (f'#define RR_SATURN_GUN {1 if product in GUN_FIRST else 2}\n' + ('' if has_choice(product) else '#define RR_SATURN_GUN_ONLY 1\n')
            + (f'#define RR_SATURN_GUN_LATE {late[0]}, {late[1]}\n' if late else ''))


def _shots() -> list[str]:
    shots = [f'1:{field}:8:500:500:{GUN_START:x}' for field in STARTS]
    for turn in range(SHOTS_MAX - len(STARTS)):
        place = PLACES[turn % len(PLACES)]
        where = '-:-' if place is None else f'{place[0]}:{place[1]}'
        shots.append(f'1:{SHOTS_FROM + SHOT_EVERY * turn}:{SHOT_FOR}:{where}:{TRIGGER:x}')
    return shots


def _second_pad() -> list[str]:
    joins = [(3000, 10, START)]          # once: in the play another Start would pause the game to the end of the route
    held = [(3200 + 100 * turn, 60, PAD_HELD[turn % len(PAD_HELD)]) for turn in range(31)]
    return [f'2:{field}:{fields}:{mask:04x}' for field, fields, mask in joins + held]


def route() -> list[str]:
    """What the runs of a gun game press, in the form of saturn_title.inputs."""
    return _shots() + _second_pad()


def describe(peripherals: str, product: str) -> dict | None:
    """The report's lines for a gun game, None for the others."""
    if not takes_gun(peripherals):
        return None
    first = gun_first(peripherals, product)
    return {'port1': NAME, 'port2': NAME, 'evidence': 'named', 'source': 'the disc\'s header (supported devices: G)',
            'gun_choice': {'ports': [1, 2], 'options': [NAME, 'Pad'] if has_choice(product) else [NAME], 'default': NAME if first else 'Pad',
                           'routes': 'a gun in port 1, a pad in port 2' if first else 'the pads'}}
