"""« Sync with the shared base » without a window: the steps of the Knowledge menu's sync, shared by the interface and the
command line (`RetroRecomp.py sync`).

The interface runs them on its own worker and says each result in its log; the command line runs them in order and reports
one record. What is shared is the collector of discoveries (`discoveries_collector`): the same function counts what a
signed-in player may send, whoever asks. This module never opens a window and never prompts: a player who is not signed in
gets the base updated and is told that sending needs a sign-in. Interface module (no game reads it).
"""
from __future__ import annotations

import json


def discoveries_collector(inventory, options, known, cancel, progress=None, log=None, search=True):
    """A function collecting the shareable discoveries of `inventory` (the Compiled Games list), for the interface's send
    and the command line's. `options`: the saved preferences (their ROM folders locate the sources); `known`: more
    entries (games of the queue) that help to find a moved ROM; `progress(stage, done, total)` follows the slow part;
    `search` False: for a send that nobody asked for (after a batch, at a start). A ROM that moved is then not looked for in the player's ROM
    folders, and the game is not remembered as one whose ROM is missing: the next count the player asks for looks for it.
    `log(text)` gets one diagnostic line after a count: why games were counted again (`knowledge_exchange.recount_line`)."""
    from .compiled_games import refresh_changed
    from .knowledge_exchange import collect_knowledge, recount_line
    known = [*inventory.snapshot(), *known]

    def locate(pending):
        from .rom_sources import RomSources
        pairs = RomSources().resolve(pending, options, known=known, cancel=cancel, search=search)
        return {(game.system, game.identity): source for game, source in pairs if source}

    def collect():
        # Discoveries saved since the last look count without a full scan.
        refresh_changed(inventory, options)
        # Cached results stay valid while the ROM folders stay the same.
        # Spelled as the interface does (absolute, `rom_folders`), so the window and the command line share one cache:
        # the saved preferences write a folder inside Export relative, the window's fields hold it absolute.
        from .rom_sources import rom_folders
        context = json.dumps({system: str(path) for system, path in rom_folders(options).items()}, sort_keys=True)
        collected = collect_knowledge(inventory.snapshot(), locate, context, progress, keep_missing=search)
        if log is not None:
            log(recount_line(collected['recount']))
        return collected
    return collect


def sync(inventory, options, cancel, *, send: bool = True, say=lambda step: None, progress=None) -> dict:
    """The sync, in order: the local base is brought up to the service's latest version, then, when a player is signed in
    and `send` is True, the new discoveries are sent. `progress(stage, done, total)` hears the steps of the base's update
    (`online.update_base`). Returns a record and never raises for a network or service problem:

    {'base': online.update_base()'s answer, 'signed_in': bool, 'sign_in_needed': bool, 'sent': None | online.send()'s
     answer, 'pending_games': int | None, 'error': None | 'offline' | a service reason}"""
    from . import online
    record = {'base': None, 'signed_in': False, 'sign_in_needed': False, 'sent': None, 'pending_games': None,
              'error': None}
    say('base')
    record['base'] = online.update_base(progress)
    if record['base'].get('error') == 'offline':
        record['error'] = 'offline'       # the send would fail the same way
        return record
    record['signed_in'] = bool(online.account())
    if not record['signed_in']:
        record['sign_in_needed'] = True
        return record
    if not send:
        return record
    if not inventory.snapshot():
        record['pending_games'] = 0
        return record
    say('collect')
    pending = online.pending(discoveries_collector(inventory, options, [], cancel)())
    record['pending_games'] = pending['games']
    if not pending['games']:
        return record
    say('send')
    try:
        record['sent'] = online.send(pending)
    except online.ServiceConnectionError:
        record['error'] = 'offline'
    except online.ServiceError as error:
        record['error'] = getattr(error, 'reason', '') or 'service'
    return record
