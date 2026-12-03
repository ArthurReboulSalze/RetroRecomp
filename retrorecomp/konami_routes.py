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


def route(game: dict, seed: str, frames: int, coin_frame: int = 600) -> str:
    """A coin and a start for each player, again now and then after a minute, and directions (more often to the right) and buttons drawn from a seed. Words of the player's script."""
    players, rng = game['players'], random.Random(seed)
    rows = [(0, [0] * players)]
    at = coin_frame
    for player in range(players):
        for offset, word in ((0, COIN), (8, 0), (40, START | B1), (48, 0)):
            rows.append((at + offset, [word if n == player else 0 for n in range(players)]))
        at += 60
    for step, frame in enumerate(range(at, frames - 24, 24)):
        if frame >= AGAIN_FROM and step % AGAIN_EVERY < 2:
            rows += [(frame, [COIN if step % AGAIN_EVERY == 0 else START | B1] * players), (frame + 12, [0] * players)]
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
    return rows + [(f'long-{n + 1}', budget['route_frames'], route(game, f'{identity}:long-{n + 1}', budget['route_frames'], coin_frame)) for n in range(budget['route_count'])]
