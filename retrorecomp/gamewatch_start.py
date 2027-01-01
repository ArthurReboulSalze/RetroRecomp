"""Which start script of the engine's own repository a .mgw game is started with. MIT, Retro-Recomp.

A .mgw begins with a start script (`main.bs`). The files in circulation are older than the engine at its pin: in some of them the script hands the
engine nothing back and then reads a table it no longer returns, and the drawn cross and action buttons of most answer no press, because the
original program was dragged by them. The engine's author rewrote these scripts (gw-libretro, `games/<name>/main.lua`, zlib licence) with the place,
the name and the key of every button. The player's file keeps its game script, pictures and sounds; only this start is replaced.

One row per game script, by the SHA-256 of its `unit1.bs` (gamewatch_rom.Simulation.script_sha256), written after the game was played with it. A
game with no row starts with its own script. This is data about one game: each game's request holds its own row (`request_identity`), so a row
added converts that game alone again.
"""
from __future__ import annotations

START_SCRIPTS = {
    'aa0668d3c42e96806c15de501ca662224cc9edd263c9d018f21a9e47225d1ad3': 'dkong',        # Donkey Kong (Nintendo, Multi Screen)
}


def start_script(script_sha256: str) -> str:
    """The engine's folder name of the game's start script, '' when it starts with its own."""
    return START_SCRIPTS.get(script_sha256, '')
