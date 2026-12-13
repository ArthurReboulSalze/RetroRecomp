"""What the Python sides of the X Board and the Y Board share: their analogue controls for the arcade player and their scripted routes.

The routes: a coin, Start, then the stick, the wheel and the pedals, or the guns. The scripts are the arcade player's (docs/ARCADE_PLAYER.md):
« frame p1 p2 [aSLOT=VALUE ...] [gN=X,Y ...] », held until the next line. Every route is a function of the set's own identity and of its number: the same
conversion plays the same route on every PC. They say what ran, not that a game was played well.
"""
from __future__ import annotations

import hashlib
import random

from .scan_levels import cps1_budget

# The catalogue's analogue controls as the player's (arcade_board.h). A `custom` channel is the cabinet's own motor: the board gives its resting value.
# A flight cabinet's throttle (`ad_stick_z`) is a spring on a pad (6 December 2026): the right stick's height, or two buttons, say where it goes, and let go it
# comes back to MAME's resting value, which is the middle speed (read on the speed gauge of After Burner II and from the progress of Galaxy Force 2:
# docs/SEGA_XBOARD.md, section 4). Until then it stayed where it was put, moved 79 steps a frame, and nothing on the screen said where it was.
KINDS = {'ad_stick_x': 'ARCADE_STICK_X', 'ad_stick_y': 'ARCADE_STICK_Y', 'ad_stick_z': 'ARCADE_SPRING', 'paddle': 'ARCADE_WHEEL', 'pedal': 'ARCADE_PEDAL',
         'pedal2': 'ARCADE_PEDAL'}


def rest(control: dict) -> int:
    """A control with nothing touched. MAME turns the value of a reversed pedal over (GP Rider): its rest is then the high one, and it is pressed toward the low one."""
    return control['min'] + control['max'] - control['default'] if control['reverse'] and control['kind'].startswith('pedal') else control['default']


# A held key or D-pad moves a stick or a wheel by MAME's own step a frame (its KEYDELTA, 4 on these cabinets) and lets it come back by the same step, as MAME does with a
# keyboard. A pad's stick is at full travel at once, so on the widest controls the D-pad felt far slower than it (Galaxy Force 2, 13 December 2026: 32 frames from the
# centre to the end). A control that would take more than SLOW_KEYS frames (24: Power Drift's wheel, found good in play) takes QUICK_KEYS instead (16: After Burner II's
# vertical axis). The stick itself is not touched: it says the position.
SLOW_KEYS, QUICK_KEYS = 24, 16


def key_step(control: dict) -> int:
    """The step a frame of a held direction on this control (the catalogue's KEYDELTA, quicker where it would take too long)."""
    if control['kind'] not in ('ad_stick_x', 'ad_stick_y', 'paddle'):
        return control['key_delta']
    travel = max(control['max'] - rest(control), rest(control) - control['min'])
    return control['key_delta'] if travel <= SLOW_KEYS * control['key_delta'] else -(-travel // QUICK_KEYS)


def controls(game: dict) -> dict:
    """The analogue controls and the guns of a set: (kind, player, slot, reversed, accelerator, minimum, maximum, centre, sensitivity, key delta)."""
    # A spring goes to its high end with the stick pulled down (arcade_core.h): turned, the stick pushed up gives the high value, the faster one on these cabinets.
    rows = [(KINDS[c['kind']], c['player'] - 1, c['channel'], int(c['reverse']) ^ (c['kind'] == 'ad_stick_z'), int(c['kind'] == 'pedal'), c['min'], c['max'], rest(c),
             c['sensitivity'], key_step(c)) for c in game['analogue'] if c['kind'] in KINDS]
    rows.sort(key=lambda row: not row[4])                   # the accelerator gets the first button that the game does not read, the brake the next one
    return {'analogs': rows, 'guns': sum(c['kind'] == 'lightgun_x' for c in game['analogue'])}


WIDTH, HEIGHT = 320, 224
# The channel values of a gun for every column, then every row, of the picture: what the boards' C reads (xboard_board.c, yboard_board.c).
PICTURE = (0, 319), (0, 223)


def aim(places=PICTURE) -> bytes:
    """`places`: where the game shows the values 0 and 255 of each axis, read from its own marker. The values then stay in 4 to 251: Rail Chase
    ignores the others and shoots at the last place it took."""
    tables = b''
    for (low, high), size in zip(places, (WIDTH, HEIGHT)):
        bounds = (0, 255) if places is PICTURE else (4, 251)
        tables += bytes(min(max(((value - low) * 510 + high - low) // (2 * (high - low)), bounds[0]), bounds[1]) for value in range(size))
    return tables


# The bits of a player's pad word (arcade_board.h).
BUTTON_1, BUTTON_2, START, COIN, UP, DOWN, LEFT, RIGHT = 0x001, 0x002, 0x040, 0x080, 0x100, 0x200, 0x400, 0x800
COIN_AT, START_AT, PLAY_AT = 600, 720, 900      # frames: the boards test themselves for some seconds before they read a coin


def _random(system: str, identity: str, number: int) -> random.Random:
    return random.Random(int.from_bytes(hashlib.sha256(f'{system}:{identity}:{number}'.encode()).digest()[:8], 'big'))


def walk(system: str, game: dict, identity: str, number: int, frames: int, late: int = 0, first: str = '0 000 000') -> str:
    """One credited route, `late` frames later than usual on a board that loads a disk or after `first`, the lines of what the cabinet asks before. Absolute controls go to a new place every half second to two seconds; an accelerator stays down four times out of five."""
    rng, rows = _random(system, identity, number), first.splitlines()
    for at in (late + COIN_AT, late + COIN_AT + 60):
        rows += [f'{at} {COIN:03x} 000', f'{at + 6} 000 000']
    for at in range(late + START_AT, late + PLAY_AT, 60):     # Start is asked again: a title or a choice may come first
        both = START if game['players'] > 1 else 0
        rows += [f'{at} {START:03x} {both:03x}', f'{at + 6} 000 000']
    controls, guns = [c for c in game['analogue'] if not c['kind'].startswith('lightgun')], any(c['kind'] == 'lightgun_x' for c in game['analogue'])
    at, turned = late + PLAY_AT, {}
    while at < frames:
        pads = [sum(bit for bit, odds in ((BUTTON_1, 0.6), (BUTTON_2, 0.2)) if rng.random() < odds) | (0 if game['analogue'] else rng.choice((UP, DOWN, LEFT, RIGHT, 0)))
                for _ in range(2)]
        if game['players'] < 2:
            pads[1] = 0
        extra = []
        for control in controls:
            low, high, kind = control['min'], control['max'], control['kind']
            if kind == 'custom':
                continue
            if kind == 'dial':          # a place 300 steps away at most: the counter is what moves
                turned[control['channel']] = (turned.get(control['channel'], 0) + rng.randint(-300, 300)) & high
            if kind.startswith('pedal') and control['reverse']:
                low, high = high, low
            value = (turned[control['channel']] if kind == 'dial' else (high if rng.random() < 0.8 else low) if kind == 'pedal' else (low if rng.random() < 0.8 else high) if kind == 'pedal2'
                     else rng.randint(low, high))
            extra.append(f"a{control['channel']}={value}")
        extra += [f'g{gun}={rng.randrange(WIDTH)},{rng.randrange(HEIGHT)}' for gun in range(2) if guns]
        rows.append(' '.join([str(at), f'{pads[0]:03x}', f'{pads[1]:03x}', *extra]))
        # a new coin and Start now and then: a continue screen would stop the route
        if rng.random() < 0.15:
            at += 20
            rows += [f'{at} {COIN:03x} 000', f'{at + 6} {START:03x} 000', f'{at + 12} 000 000']
            at += 12
        at += rng.randint(30, 120)
    return '\n'.join(row for row in rows if int(row.split()[0]) < frames) + '\n'


def routes(system: str, game: dict, identity: str, level: str, frames: int, *, late: int = 0, first: str = '0 000 000') -> list[tuple[str, int, str]]:
    """(name, frames, script) of a conversion at a scan level: attract, a play route, the long routes."""
    budget, play = cps1_budget(level), max(frames, 2400)
    rows = [('attract', frames, first + '\n')] if budget['attract'] else []
    rows.append(('play', play, walk(system, game, identity, 0, play, late, first)))
    return rows + [(f'long-{number}', budget['route_frames'], walk(system, game, identity, number, budget['route_frames'], late, first)) for number in range(1, budget['route_count'] + 1)]
