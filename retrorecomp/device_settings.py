"""This PC's devices, the same on every machine (HOST_KIT.md D40, D41): the wheel a player set up in one game
([Wheel.<device>]) and the border of a camera gun ([LightGun]) are kept in the base file of that console's folder.
Before Retro-Recomp starts a game, the sections its console's base file lacks are copied from the other consoles' of the
same Export folder. Nothing is ever replaced: a console where the player set the same device up keeps its own; a section
two consoles have comes from the base file written last. A folder without a base file is left alone (a Master System or a
Game Gear reads its former file until the first write). Converter side only: no game, no stamp."""
from __future__ import annotations

import configparser
from pathlib import Path

from .game_profiles import _decode
from .paths import write_ini_entries

BASE = Path('datas') / 'Retro-Recomp.ini'
LIMIT = 64          # keys of one section: the kit writes eight


def shared(section: str) -> bool:
    name = section.strip().lower()
    return name == 'lightgun' or (name.startswith('wheel.') and len(name) > 6)


def device_sections(path: Path) -> dict[str, dict[str, str]]:
    """The shared sections of a base file, {} when it cannot be read."""
    parser = configparser.ConfigParser(interpolation=None, strict=False, default_section='\0')
    parser.optionxform = str
    try:
        parser.read_string(_decode(path.read_bytes())[0].lstrip('﻿'))
    except (OSError, UnicodeError, configparser.Error):
        return {}
    return {name: dict(list(parser[name].items())[:LIMIT]) for name in parser.sections() if shared(name) and len(parser[name])}


def share_devices(executable) -> list[str]:
    """Give the base file of this game's console the sections it lacks; their names. Never an error: a game starts all the same."""
    try:
        folder = Path(executable).resolve().parent
        target = folder / BASE
        if not target.is_file():
            return []
        own = {name.lower() for name in device_sections(target)}
        others = sorted((path for path in (child / BASE for child in folder.parent.iterdir() if child != folder) if path.is_file()),
                        key=lambda path: path.stat().st_mtime_ns, reverse=True)
        wanted: dict[str, dict[str, str]] = {}
        for path in others:
            for name, entries in device_sections(path).items():
                if name.lower() not in own:
                    own.add(name.lower())
                    wanted[name] = entries
        if wanted:
            write_ini_entries(target, wanted)
        return sorted(wanted)
    except (OSError, ValueError):
        return []
