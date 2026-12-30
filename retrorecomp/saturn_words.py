"""Sega Saturn: the games whose two SH-2 use the same words of memory at the same time, each safe behind its own cache.

On the console a processor goes on with what its cache holds while the other one writes the memory. Native code reads the memory itself: the second
SH-2 then takes the first one's words, and a fighter of Virtua Fighter Remix went off the screen for a picture. In the games listed here the second
SH-2 has its own copy of those words, read again whenever the game empties its cache (56-own-words.patch, saturn_machine_set_own_words). It is close
to the console, not the same (a line can also leave the cache by itself, and that processor's writes reach the memory there), so it is asked for
game by game, after a look, and the report names it.

A game is known by the SHA-256 of its first program, as the disc's header has it loaded: the addresses are that program's, whatever file holds the
disc. An entry is reviewed by hand. Counted on 29 December 2026 with the engine's interpreter, which has the caches, over 4,000 to 5,000 fields of
the converter's route: Sonic R, Road Rash, Die Hard Arcade, Guardian Heroes, Street Fighter Alpha 2 and Virtual On have no such word; Sega Rally one
read and Sonic 3D Blast two; Quake and PowerSlave three words (the place of the eye) that changed nothing worth it in their drawing lists; Panzer
Dragoon II Zwei one word, listed below: on 4,000 fields of the interpreter, without the cache 936 have another picture memory (VDP1) than with it, and none
once the second processor has its own copy of that word."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib


@dataclass(frozen=True)
class OwnWords:
    game: str
    start: int            # whole cache lines (16 bytes) of the high work RAM, in the cached area
    size: int
    what: str


GAMES = {
    'be368795b418f2522827fa75849c055d1ac19efbde5fcb6524f9c62ed7f7af6f':
        OwnWords('Virtua Fighter Remix (North America, V0.003)', 0x06049600, 0x650, 'the stack of 3D matrices and its pointer'),
    'bea6689d91555667e5ba3567701b6ee7a018e4c8417cdf52295f26f37b4489fd':
        OwnWords('Panzer Dragoon II Zwei (North America, V1.000)', 0x06073e80, 0x10, 'a word its drawing lists are made with'),
}


def own_words(program: bytes) -> OwnWords | None:
    return GAMES.get(hashlib.sha256(program).hexdigest())


def config(words: OwnWords | None) -> str:
    """The line of the game's own header that asks its engine for them (native/saturn_machine/saturn_game.c); empty for the other games."""
    return f'#define RR_SATURN_OWN_WORDS "0x{words.start:08x}", "{words.size}"\n' if words else ''
