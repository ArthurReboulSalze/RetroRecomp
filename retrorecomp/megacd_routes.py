"""The routes a Mega-CD conversion plays by itself: no input at all, then Start on the titles and a deterministic walk (docs/MEGACD.md).

A route finds code to make native and checks that code against the interpreter; it proves nothing about the game being playable. The script is
"frame pad1 pad2" with hexadecimal masks (native/megacd_machine/megacd_machine.h).
"""
from __future__ import annotations

UP, DOWN, LEFT, RIGHT, B, C, A, START = (1 << n for n in range(8))
FIRST_PRESS = 500                 # a BIOS takes about eight seconds to show a disc's title
PRESS_SPACING = 240
PRESSES = 6
WALK_SETTLE = 240
PLAY_FRAMES, LONG_FRAMES = 7200, 18000
LONG_ROUTES = {'quick': 0, 'standard': 0, 'extended': 1, 'thorough': 3}


def script(rows) -> str:
    return ''.join(f'{frame} {pad:03x} 000\n' for frame, pad in rows) or '0 000 000\n'


def walk(frames: int, seed: int) -> list[tuple[int, int]]:
    """Start pressed through the titles, then held directions that change every second or so with A, B and C tapped, and now and then Start twice (a pause
    and its end, or the way out of a screen that waits)."""
    rows = []
    for index in range(PRESSES):
        at = FIRST_PRESS + PRESS_SPACING * index
        rows += [(at, START), (at + 8, 0)]
    frame, state = FIRST_PRESS + PRESS_SPACING * PRESSES + WALK_SETTLE, seed & 0x7FFFFFFF or 1
    pair = frame + 1200
    directions = (RIGHT, RIGHT | UP, RIGHT | DOWN, LEFT, UP, DOWN, RIGHT)
    while frame < frames:
        if frame >= pair:
            rows += [(frame, START), (frame + 8, 0), (frame + 40, START), (frame + 48, 0)]
            frame, pair = frame + 60, frame + 1260
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        held, span = directions[state % len(directions)], 30 + (state >> 8) % 60
        rows.append((frame, held))
        for tap in range(6, span - 8, 16):
            rows += [(frame + tap, held | (A, B, C)[(state >> tap % 11) % 3]), (frame + tap + 6, held)]
        frame += span
    return [row for row in rows if row[0] < frames]


def aimed(text: str, seed: int) -> str:
    """The lines of a walk with the gun of port 2: it points somewhere else at each one, and its trigger follows the pad's buttons (megacd_gun.h)."""
    rows, state = [], seed & 0x7FFFFFFF or 1
    for line in text.splitlines():
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        pads = int(line.split()[1], 16)
        rows.append(f'{line} {16 + (state >> 8) % 224} {16 + (state >> 16) % 192} {int(bool(pads & (A | B | C))) | 8 * bool(pads & START)}\n')
    return ''.join(rows)


def routes(identity: str, level: str, frames: int = PLAY_FRAMES, gun: bool = False) -> list[tuple[str, int, str]]:
    """(name, frames, script) of every route of a scan level. `gun`: the disc reads a light gun, and the walks aim it."""
    seed = int(identity[:8], 16)
    rows = [] if level == 'quick' else [('attract', frames, script([]))]
    rows.append(('play', frames, script(walk(frames, seed))))
    for index in range(LONG_ROUTES[level]):
        rows.append((f'long-{index + 1}', LONG_FRAMES, script(walk(LONG_FRAMES, seed + 7919 * (index + 1)))))
    if gun:
        rows = [(name, count, text if name == 'attract' else aimed(text, seed)) for name, count, text in rows]
    return rows
