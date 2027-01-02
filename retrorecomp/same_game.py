"""« Is this game converted already, from another file? », asked by the batch just before a game is built (Arthur, 27 December 2026).

A game's identity is its file's SHA-256, so the same game in a file packed again (an Amiga WHDLoad install from another collection,
an .hdf of an .lha) is another identity, and « Convert all » would build it again beside the first (« Game (2).exe »). A machine
that can tell has a reader here (`SAME_GAME_READERS`, by the kind of media its profile declares): the module's
`same_game_export(system, reading, machine_folder, reports, core)` gives the executable of the same game converted from another file,
or None. Never asked during a scan, which reads nothing more for it; the command line's batch asks it as the window's does.

The same game made with another core than the one the player named is another question (`other_core_exports`): that version is replaced,
never left beside the new one (one_version.py), and `carry_saves` copies its saves.

A table here, not a profile method: a profile's module is hashed as code into its machine's game stamps, and a lookup of the batch
must move no export. A judge module: it decides what is built; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

from importlib import import_module

SAME_GAME_READERS = {'whdload': 'amiga_same_game'}


def _reader(profile):
    kinds = getattr(profile, 'media_kinds', None) or ()
    name = next((SAME_GAME_READERS[kind] for kind in kinds if kind in SAME_GAME_READERS), None)
    return None if name is None else import_module('.' + name, __package__)


def has_reader(profile) -> bool:
    return any(kind in SAME_GAME_READERS for kind in getattr(profile, 'media_kinds', None) or ())


def facts(profile, reading) -> dict | None:
    """What tells two games of one file apart besides their core, which its name or its folder says (one_version.facts); None for a machine
    without a reader, {} when it cannot be read."""
    if not has_reader(profile):
        return None
    try:
        return _reader(profile).facts(reading)
    except Exception as error:      # noqa: BLE001 - not known: both games are kept
        from .game_logs import swallowed
        swallowed('same_game.facts', error)
        return {}


def slave_pad(profile, reading) -> str | None:
    """The pads of a game of this very file whose report is lost; None when nothing says them."""
    try:
        return _reader(profile).slave_pad(profile.id, reading) if reading is not None and has_reader(profile) else None
    except Exception as error:      # noqa: BLE001
        from .game_logs import swallowed
        swallowed('same_game.slave_pad', error)
        return None


def family(profile, reading) -> str | None:
    """What two files of one game share, cheaper to read than the whole key: the batch converts one game of a family at a time, so that the
    second file finds the game made from the first. None for a machine without a reader, or a file that says nothing."""
    try:
        return _reader(profile).family(reading) if has_reader(profile) else None
    except Exception as error:      # noqa: BLE001
        from .game_logs import swallowed
        swallowed('same_game.family', error)
        return None


def same_game_export(profile, reading, machine_folder, reports, options: dict):
    """The executable of the same game converted from another file, None for a machine without a reader or when there is none.
    A reader that fails leaves its line (game_logs.swallowed) and the game is converted as before: a lookup never stops a batch."""
    if not has_reader(profile):
        return None
    try:
        from .machine_cores import UNCHOSEN, cores, for_game, primary
        # The core this game would be converted with: the primary for one the chosen core cannot run. On a copy, for_game writes in it.
        core, _ = for_game(profile.id, dict(options), reading.path, reading.variant)
        wanted = [core]
        if profile.id in options.get(UNCHOSEN, ()):         # no core was chosen: the game made with another one is the game too
            wanted += [other for other in cores(profile.id) if other != core]
        find = _reader(profile).same_game_export
        names = ['' if core is None or core == primary(profile.id) else core.id for core in wanted]
        return next(filter(None, (find(profile.id, reading, machine_folder, reports, own) for own in names)), None)
    except Exception as error:      # noqa: BLE001 - a lookup that fails converts the game, as without it
        from .game_logs import swallowed
        swallowed('same_game.same_game_export', error)
        return None


def other_core_exports(profile, reading, machine_folder, reports, core) -> list:
    """The same game converted from other files with other cores than `core`, the one the player named: [one_version.Former]. A lookup that
    fails finds none, as above."""
    try:
        from .machine_cores import cores, primary
        from .one_version import Former
        by_name = {'' if other == primary(profile.id) else other.id: other for other in cores(profile.id) if other != core}
        found = []
        for name, executable, path, report in _reader(profile).same_game_exports(profile.id, reading, machine_folder, reports, tuple(by_name)):
            if report.get('executable') != executable.name:         # renamed since: its report takes the name, as the next scan would give it
                from .compiled_games import claim_orphan
                if claim_orphan(executable, [path], identified=True) is None:
                    continue
                report['executable'] = executable.name              # the list the batch holds is told too
            found.append(Former(by_name[name], report['rom']['sha256'], executable, path, report))
        return found
    except Exception as error:      # noqa: BLE001
        from .game_logs import swallowed
        swallowed('same_game.other_core_exports', error)
        return []


def carry_saves(profile, machine_folder, former: dict, report: dict) -> str:
    """The saves of a replaced version made from another file, copied for the new one that has none (`former`, `report`: what their reports
    say). The sentence for the log, '' for nothing done."""
    return _reader(profile).carry_saves(machine_folder, former, report)
