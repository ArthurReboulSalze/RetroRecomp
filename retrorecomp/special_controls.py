"""The special controls a converted game reads, for every machine: light guns, wheels, pedals, yokes, throttles, dials,
trackballs and swing levers (Arthur's P1 and U15 of 6 December 2026). The converter's lists (converted games, Play) show
them in a column and the front-end groups every gun game in a « Light Gun » category; both read `of_report` here, never
a machine's tables.

Sources, each the one the game's adapter is built from, so the column cannot disagree with what the game reads:

* **Light guns**, every machine: `netplay.gun_modes.guns_of_report`, which reads the report's own words (the NES Zapper,
  the Master System's Light Phaser, the Mega Drive's Menacer and Justifier, the Super Scope, the PlayStation's GunCon and
  Justifier, an arcade cabinet's guns).
* **Analogue cabinet controls** of the boards on the shared arcade loop: the machine's `controls(game)` (the rows of
  `arcade_game.c`), found by the report's `system.id` and `rom.set`. A machine joins `ARCADE_BOARDS` when it gets
  analogue rows; `tests/test_special_controls.py` fails when an arcade-loop profile is in neither table.
* **The other arcade machines** (CPS-1, CPS-2, Neo Geo, Konami): the input names of the set in the profile's own
  catalogue (`catalogues.local_catalogue`, MAME's names), the same rows their players are built from.
* **Reviewed**: where MAME's name for a control is not what the player holds (a steering wheel read as a dial, a golf
  swing read as a pedal), data keyed by machine and parent set (Arthur's rule of 14 Nov 2026: rare cases as reviewed data).

Existing exports get it with no conversion: the report and the catalogues are all it reads. It judges and builds
nothing: in no stamp (stamp_inputs.INTERFACE_MODULES).
"""
from __future__ import annotations

import importlib
import json
from functools import lru_cache
from types import SimpleNamespace

# Display order. A label is `label_key(kind)`, translated in the eight interface languages.
KINDS = ('gun', 'wheel', 'pedals', 'flight_stick', 'throttle', 'dial', 'trackball', 'swing')
GUN = 'gun'

# arcade_board.h's ArcadeAnalogKind -> a kind.
ANALOG_KINDS = {'ARCADE_WHEEL': 'wheel', 'ARCADE_PEDAL': 'pedals', 'ARCADE_THROTTLE': 'throttle', 'ARCADE_STICK_X': 'flight_stick',
                'ARCADE_STICK_Y': 'flight_stick', 'ARCADE_DIAL': 'dial', 'ARCADE_TRACKBALL_X': 'trackball', 'ARCADE_TRACKBALL_Y': 'trackball',
                'ARCADE_TRACKBALL': 'trackball', 'ARCADE_SPRING': 'swing'}
# A kind that several controls share, told apart by the MAME name of the catalogue's analogue row on the same channel (the row's slot):
# a spring is a baseball bat or a golf swing (sys16), or since spec/sys24-13 a flight cabinet's throttle, which comes back to the middle
# on a pad (sega_cabinets). Never resolved by machine: the catalogue's own name says it.
SHARED_KINDS = {'ARCADE_SPRING': {'ad_stick_z': 'throttle'}}
# MAME's input names in a catalogue -> a kind. 'paddle' is Puzz Loop 2's spinner on the CPS-2, the only catalogue outside the
# arcade loop that has one (the CPS-2 player reads it as its dial).
INPUT_KINDS = {'dial': 'dial', 'dial_v': 'dial', 'paddle': 'dial', 'paddle_v': 'dial', 'trackball_x': 'trackball', 'trackball_y': 'trackball',
               'pedal': 'pedals', 'pedal2': 'pedals', 'pedal3': 'pedals', 'ad_stick_x': 'flight_stick', 'ad_stick_y': 'flight_stick',
               'ad_stick_z': 'throttle', 'lightgun_x': GUN, 'lightgun_y': GUN, 'positional': 'dial'}

# The boards on the shared arcade loop (arcade_conversion) whose catalogue has analogue controls: profile id -> the module of
# their `MACHINE`. Konami's 68000 boards have none.
ARCADE_BOARDS = {'sys16': 'retrorecomp.sys16_board', 'sys18': 'retrorecomp.sys18_board', 'sys24': 'retrorecomp.sys24_board',
                 'sys32': 'retrorecomp.sys32_machine', 'xboard': 'retrorecomp.xboard_board', 'yboard': 'retrorecomp.yboard_board',
                 'gx400': 'retrorecomp.gx400_board', 'mitchell': 'retrorecomp.mitchell_board'}
# Arcade-loop machines with no analogue control in their catalogue (checked by the test).
NO_ANALOGUE = frozenset(('konami',))

# Reviewed (peripherals specialist, 6 Dec 2026, from the catalogues' rows and MAME's port names): (machine, parent set) ->
# {kind read: kind held}. Clones follow their parent.
REVIEWED: dict[tuple[str, str], dict[str, str]] = {
    # Racing cabinets steered by a wheel that turns without end, which MAME reads as a dial.
    ('gx400', 'konamigt'): {'dial': 'wheel'},
    ('sys24', 'hotrod'): {'dial': 'wheel'},
    ('sys24', 'roughrac'): {'dial': 'wheel'},
    # Golf: the port is MAME's « PADDLE », a swing lever read as a pedal.
    ('sys24', 'sgmast'): {'pedals': 'swing'},
    ('sys24', 'dcclub'): {'pedals': 'swing'},
}


def label_key(kind: str) -> str:
    """The interface string of a kind (i18n.STRINGS)."""
    return 'special_' + kind


def _system(report: dict) -> str:
    system = report.get('system')
    value = system.get('id') if isinstance(system, dict) else system
    return value if isinstance(value, str) else ''


def _set(report: dict) -> str:
    rom = report.get('rom')
    value = rom.get('set') if isinstance(rom, dict) else None
    return value if isinstance(value, str) else ''


@lru_cache(maxsize=None)
def _catalogue(system: str) -> dict:
    """set name -> its catalogue row, from the profile's own catalogue; {} for a machine without one."""
    from .paths import ASSETS
    from .systems.lookup import find_profile
    profile = find_profile(system)
    path = getattr(getattr(profile, 'catalogues', None), 'local_catalogue', None)
    if not path:
        return {}
    try:
        data = json.loads((ASSETS / path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    games = data.get('games', ()) if isinstance(data, dict) else data
    return {row['set']: row for row in games if isinstance(row, dict) and isinstance(row.get('set'), str)}


def _parent(system: str, name: str) -> str:
    row = _catalogue(system).get(name) or {}
    return row.get('parent') or name


@lru_cache(maxsize=4096)
def of_set(system: str, name: str) -> tuple[str, ...]:
    """The kinds of an arcade set, from its machine's own controls; () for a set or machine it does not know."""
    found: set[str] = set()
    module = ARCADE_BOARDS.get(system)
    try:
        if module:
            row = _catalogue(system).get(name)
            if row is None:
                return ()
            machine = importlib.import_module(module).MACHINE
            extra = machine.controls(machine.game(SimpleNamespace(set_name=name, board=row.get('board'), parent=row.get('parent'))))
            names = {c.get('channel'): c.get('kind') for c in row.get('analogue') or () if isinstance(c, dict)}
            found = {SHARED_KINDS.get(analog[0], {}).get(names.get(analog[2]), ANALOG_KINDS[analog[0]])
                     for analog in extra.get('analogs', ()) if analog[0] in ANALOG_KINDS} | ({GUN} if extra.get('guns') else set())
        else:
            row = _catalogue(system).get(name)
            if row is None:
                return ()
            inputs = row.get('inputs') if isinstance(row.get('inputs'), dict) else {}
            found = {INPUT_KINDS[entry[1]] for port in inputs.values() if isinstance(port, dict)
                     for entry in port.get('inputs', ()) if isinstance(entry, (list, tuple)) and len(entry) > 1 and entry[1] in INPUT_KINDS}
    except Exception:       # noqa: BLE001 - a column must never stop a list: a set a machine cannot describe shows no special control
        return ()
    changes = REVIEWED.get((system, _parent(system, name)), {})
    return _ordered({changes.get(kind, kind) for kind in found})


def _ordered(kinds) -> tuple[str, ...]:
    return tuple(kind for kind in KINDS if kind in kinds)


def of_report(report) -> tuple[str, ...]:
    """The special controls of a converted game, in `KINDS` order, from its conversion report; () for a game played with pads
    alone (or a report it cannot read)."""
    if not isinstance(report, dict):
        return ()
    from .netplay.gun_modes import guns_of_report
    kinds = set(of_set(_system(report), _set(report))) if _set(report) else set()
    try:
        if guns_of_report(report):
            kinds.add(GUN)
    except (TypeError, ValueError):     # a malformed field (a list where a name is expected): no gun, never a stopped list
        pass
    return _ordered(kinds)


def is_gun_game(report) -> bool:
    """The front-end's « Light Gun » category: a game that reads a light gun, on any machine."""
    return GUN in of_report(report)
