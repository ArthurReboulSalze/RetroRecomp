"""The scripted routes of the Konami arcade boards (the 68000 boards and the GX400 family): every player of the cabinet plays, with or without a Start button.

The scripts are the arcade player's (docs/ARCADE_PLAYER.md). `coin_frame`: when the first coin falls, after the self-test of the board.
"""
from __future__ import annotations

import random

from .scan_levels import cps1_budget

B1, START, COIN, UP, DOWN, LEFT, RIGHT = 1 << 0, 1 << 6, 1 << 7, 1 << 8, 1 << 9, 1 << 10, 1 << 11      # arcade_board.h


AGAIN_FROM, AGAIN_EVERY = 3600, 50         # a long route asks for a new game every 50 steps of 24 frames: otherwise it waits on a title after its first game over


def has_start(game: dict) -> bool:
    return any(name.startswith('start') for port in game['inputs'].values() for _, name, _ in port['inputs'])


def route(game: dict, seed: str, frames: int, coin_frame: int = 600, together: bool = False) -> str:
    """A coin and a start for each player, again now and then after a minute, and directions (more often to the right) and buttons drawn from a seed. Words of the player's script.

    `together`: every coin falls first and the last player starts first. On a game where Start 1 begins a game for one, the second player has no seat
    with the other order; where everybody joins when he likes, both orders seat them all. The short play route keeps the first order, so both are seen.
    On the new games of a cabinet with Start buttons each Start is pressed alone, the last player's first: X-Men queues the wrong command for the
    second of two players who join in the same frame (with players 1 and 3, the text of its I/O check over the play; MAME 0.289 does the same)."""
    players, rng = game['players'], random.Random(seed)
    alone = together and has_start(game)
    rows = [(0, [0] * players)]
    at, seats = coin_frame, range(players)

    def press(player: int, frame: int, word: int) -> None:
        rows.extend(((frame, [word if n == player else 0 for n in seats]), (frame + 8, [0] * players)))

    for player in seats:
        press(player, at, COIN)
        if not together:
            press(player, at + 40, START | B1)
        at += 60
    if together:
        for player in reversed(seats):
            press(player, at, START | B1)
            at += 60
    for step, frame in enumerate(range(at, frames - 24, 24)):
        if frame >= AGAIN_FROM and step % AGAIN_EVERY < 2:
            word = COIN if step % AGAIN_EVERY == 0 else START | B1
            if alone and word != COIN:              # one Start a row, 24 / players frames apart: with two players, the rows of the order below
                rows += [(frame + k * (24 // players), [word if n == player else 0 for n in seats]) for k, player in enumerate(reversed(seats))]
                continue
            last_first = together and word != COIN
            rows +=[(frame, [word if n == players - 1 or not last_first else 0 for n in seats]), (frame + 12, [word if n < players - 1 and last_first else 0 for n in seats])]
            continue
        words = []
        for _ in range(players):
            move = rng.choice((RIGHT, RIGHT, LEFT, UP, DOWN))
            words.append((move, sum(B1 << n for n in range(3) if rng.random() < 0.4)))
        rows.append((frame, [move | buttons for move, buttons in words]))
        rows.append((frame + 12, [move for move, _ in words]))
    return ''.join(f'{frame} ' + ' '.join(f'{word:03x}' for word in words) + '\n' for frame, words in rows)


def routes(game: dict, identity: str, level: str, frames: int, coin_frame: int = 600) -> list[tuple[str, int, str]]:
    budget, long = cps1_budget(level), max(frames, 1800)
    rows = [('attract', frames, '0 000 000\n')] if budget['attract'] else []
    rows.append(('play', long, route(game, f'{identity}:play', long, coin_frame)))
    return rows + [(f'long-{n + 1}', budget['route_frames'], route(game, f'{identity}:long-{n + 1}', budget['route_frames'], coin_frame, True)) for n in range(budget['route_count'])]
