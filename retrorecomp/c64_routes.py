"""The Commodore 64 conversion's routes (retrorecomp/c64_conversion.py): what the headless runs play once the first program runs. MIT.

A C64 disk is loaded by the real drive, so the first program starts after ten seconds or after a minute and a half: the conversion first
measures that frame on the game (`started_frame`), and every route counts from it. Then most disks ask something before the game: a
cracker's intro (SPACE), its pages of instructions (RUN/STOP), a trainer's questions (N: the game as it was), a menu or a title screen (fire, RETURN, f1, 1). The `main` route
answers them in turn, then plays: the joystick of port 2 held in one direction at a time, the fire sometimes, a start key now and then
for a game that ended. The others are longer or play otherwise. Each route is drawn from the game's SHA-256, so a game plays the same
routes on every PC. A route does not finish a game.

Events are (first frame, last frame, kind, code), the player's --input-events file: `joy` (port 2) and `joy1` (port 1) with the bits of
RR_C64_JOY_*, `key` with RR_C64_KEY(row, column).
"""
from __future__ import annotations

import random

UP, DOWN, LEFT, RIGHT, FIRE = 1, 2, 4, 8, 16


def key(row: int, column: int) -> int:
    return row * 8 + column


SPACE, RETURN, F1, N, ONE, STOP = key(7, 4), key(0, 1), key(0, 4), key(4, 7), key(7, 0), key(7, 7)
# What a player tries at an intro, a trainer and a title screen, in this order, then again.
ANSWERS = (('key', SPACE), ('joy', FIRE), ('key', STOP), ('key', N), ('joy', FIRE), ('key', RETURN), ('key', SPACE), ('key', N), ('key', F1),
           ('joy1', FIRE), ('key', ONE))
EXPLORE_ANSWERS = (('joy', FIRE), ('key', SPACE)) * 5 + (('key', N), ('joy', FIRE), ('key', RETURN), ('joy', FIRE)) * 3
ANSWERS_FROM, ANSWER_EVERY, ANSWER_HOLD = 200, 100, 8      # frames after the program started, between two answers, held
ANSWER_ROUNDS = 3
LATER_EVERY = 600                                          # in play, one answer again (a game that ended, « press fire »)
DIRECTIONS = (UP, DOWN, LEFT, RIGHT, RIGHT, LEFT, UP | LEFT, UP | RIGHT, DOWN | LEFT, DOWN | RIGHT)


def route(identity: str, name: str, started: int, frames: int) -> list[tuple[int, int, str, int]]:
    """The events of the route `name` of the game `identity`, whose first program starts at frame `started`, over `frames` frames."""
    rng = random.Random(f'c64-route-1:{identity}:{name}')
    events = []
    at = started + ANSWERS_FROM
    for kind, code in EXPLORE_ANSWERS if name == 'explore' else ANSWERS * ANSWER_ROUNDS:
        events.append((at, at + ANSWER_HOLD, kind, code))
        at += ANSWER_EVERY
    later, turn = at + LATER_EVERY, 0
    while at < frames:
        if at >= later:
            kind, code = ANSWERS[turn % len(ANSWERS)]
            events.append((at, at + ANSWER_HOLD, kind, code))
            at, later, turn = at + 20, later + LATER_EVERY, turn + 1
            continue
        held = rng.randint(6, 60 if name == 'explore' else 40)
        bits = rng.choice(DIRECTIONS) | (FIRE if rng.random() < 1 / 3 else 0)
        events.append((at, at + held, 'joy', bits))
        if not bits & FIRE and rng.random() < 0.4:         # a tap of the fire on the way
            tap = at + rng.randint(1, max(1, held - 4))
            events.append((tap, tap + 4, 'joy', FIRE))
        at += held + rng.randint(1, 10)
    return sorted(event for event in events if event[1] <= frames)


def script(events) -> str:
    return ''.join(f'{begin} {end} {kind} {code}\n' for begin, end, kind, code in events)
