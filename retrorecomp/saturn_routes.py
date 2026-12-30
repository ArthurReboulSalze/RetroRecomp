"""Sega Saturn: the discs whose preparation presses their own buttons, because the route every game gets never reaches their play.

A conversion learns the code its preparation run goes through (`saturn_title.play_route`: the demo, Start six times, then each button and direction
in turn). That is enough for nearly every disc. It is not for one whose menus want something else at another moment: the play is never reached, and
its code would run interpreted for the player. Such a disc has its own route here, in place of the common one, for the preparation, the check and the
delivered file's check alike.

A disc is known by the SHA-256 of its first program, as `saturn_words` does: the moments are that program's, whatever file holds the disc. An entry is
reviewed by hand, after the whole route was played on the interpreter and its pictures looked at. The pulses are the runner's own: first field,
fields held, buttons; at most `saturn_title.PADS_MAX`, in order, within `saturn_title.PREPARE_FRAMES`."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib

from .saturn_title import A, B, C, LEFT, R, RIGHT, START, UP, play_route


@dataclass(frozen=True)
class OwnRoute:
    game: str
    why: str
    pulses: tuple[tuple[int, int, int], ...]


ROUTES = {
    '3394d833871fa3f12e31f8872f91d0fe7bb4b7a8f74ce0d48bd1b2d154898bf2':
        OwnRoute('Tomb Raider (North America, V1.000)', 'its title takes one Start, then its passport wants A twice; the common route stays in the menu', (
            (1200, 10, START), (1380, 10, START), (1580, 8, A), (1730, 8, A), (1960, 10, START),         # the film, the title, the passport, the second film
            (2750, 30, RIGHT), (2800, 120, UP), (2940, 60, UP | A), (3020, 100, UP), (3140, 30, LEFT), (3180, 200, UP), (3390, 40, UP | A), (3440, 120, UP),
            (3570, 20, LEFT), (3600, 160, UP),                                                           # the caves: she runs, turns, jumps
            (3780, 16, C), (3850, 50, B), (3920, 60, UP | A), (4000, 16, R), (4060, 120, UP), (4200, 60, LEFT | B), (4280, 60, UP | RIGHT), (4350, 200, UP),
            (4570, 10, START), (4660, 10, START),                                                        # draws, fires, rolls; the bats; the inventory
            (4780, 200, UP), (4990, 12, C), (5030, 200, UP), (5250, 60, UP | A), (5340, 200, UP | B), (5560, 16, R), (5620, 760, UP))),
}


def own_route(program: bytes) -> OwnRoute | None:
    return ROUTES.get(hashlib.sha256(program).hexdigest())


def pads(route: OwnRoute | None) -> list[str]:
    """What the runs of this disc press, as the engine's title and runner take it (start:fields:mask)."""
    return play_route() if route is None else [f'{field}:{fields}:{mask:04x}' for field, fields, mask in route.pulses]
