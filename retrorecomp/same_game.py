"""« Is this game converted already, from another file? », asked by the batch just before a game is built (Arthur, 27 December 2026).

A game's identity is its file's SHA-256, so the same game in a file packed again (an Amiga WHDLoad install from another collection,
an .hdf of an .lha) is another identity, and « Convert all » would build it again beside the first (« Game (2).exe »). A machine
that can tell has a reader here (`SAME_GAME_READERS`, by the kind of media its profile declares): the module's
`same_game_export(system, reading, machine_folder, reports, core)` gives the executable of the same game converted from another file,
or None. Never asked during a scan, which reads nothing more for it; the command line's batch asks it as the window's does.

A table here, not a profile method: a profile's module is hashed as code into its machine's game stamps, and a lookup of the batch
must move no export. A judge module: it decides what is built; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

from importlib import import_module

SAME_GAME_READERS = {'whdload': 'amiga_same_game'}


def same_game_export(profile, reading, machine_folder, reports, options: dict):
    """The executable of the same game converted from another file, None for a machine without a reader or when there is none.
    A reader that fails leaves its line (game_logs.swallowed) and the game is converted as before: a lookup never stops a batch."""
    kinds = getattr(profile, 'media_kinds', None) or ()
    reader = next((SAME_GAME_READERS[kind] for kind in kinds if kind in SAME_GAME_READERS), None)
    if reader is None:
        return None
    try:
        from .machine_cores import UNCHOSEN, cores, for_game, primary
        # The core this game would be converted with: the primary for one the chosen core cannot run. On a copy, for_game writes in it.
        core, _ = for_game(profile.id, dict(options), reading.path, reading.variant)
        wanted = [core]
        if profile.id in options.get(UNCHOSEN, ()):         # no core was chosen: the game made with another one is the game too
            wanted += [other for other in cores(profile.id) if other != core]
        find = import_module('.' + reader, __package__).same_game_export
        names = ['' if core is None or core == primary(profile.id) else core.id for core in wanted]
        return next(filter(None, (find(profile.id, reading, machine_folder, reports, own) for own in names)), None)
    except Exception as error:      # noqa: BLE001 - a lookup that fails converts the game, as without it
        from .game_logs import swallowed
        swallowed('same_game.same_game_export', error)
        return None
