"""The window's question about the player's own copies of games about to be converted again (player_copies; gui/src/copies.rs).

The window asks `copies` just before `convert` or `reconvert`, when no line runs: it is answered from a worker, no lock of the line or
of the queue is held while the folders are looked at nor while the player reads the card. The copies offered are kept here; « Remove them » comes
back as the question's number with the request that follows (`remove_copies`), so only what was shown can be removed, once. Without it,
or with an older number, every copy stays.
"""
from __future__ import annotations

import threading

from . import player_copies
from .ui_bridge_games import background

_lock = threading.Lock()


class CopiesServices:
    """Mixed into the Bridge (`items`, `saved`, `line`, `compiled_inventory`, `chosen_games`, `log`)."""

    copies_offered = (0, {})        # the last question's number and its copies, by place

    @background
    def op_copies(self, keys, kind='queue'):
        """The player's copies of the games of these rows (`queue`) or of these exports (`games`): {'id', 'copies': [{'path',
        'machine'}]}. Empty while a line runs (what joins it is not asked about), and whatever goes wrong: then they all stay."""
        with _lock:
            number = self.copies_offered[0] + 1
            self.copies_offered = (number, {})
        if self.line is not None:
            return {'id': number, 'copies': []}
        try:
            copies, unread = self.find_copies(list(keys), kind)
        except Exception as error:
            from .game_logs import swallowed
            swallowed('copies of the games to convert', error)
            return {'id': number, 'copies': []}
        if unread:
            self.log(f'{unread} exe(s) of the games folders are not in the list yet and were not looked at: if one is a copy of a game '
                     'converted now, it stays.')
        with _lock:
            if self.copies_offered[0] == number:
                self.copies_offered = (number, {player_copies.place(copy['path']): copy for copy in copies})
        return {'id': number, 'copies': [{'path': copy['path'], 'machine': copy['machine']} for copy in copies]}

    def find_copies(self, keys, kind):
        rows = self.compiled_inventory.snapshot()
        if kind == 'games':
            found, unread = player_copies.beside(self.chosen_games(keys), rows)
            return [{**copy, 'game': key} for key, copies in found.items() for copy in copies], unread
        from .ui_bridge import QUEUE_LOCK, conversion_preferences
        preferences = conversion_preferences(self.saved)
        if preferences.get('overwrite', True) is False:
            return [], 0                    # a game already there is not converted again
        with QUEUE_LOCK:
            items = [self.items[key] for key in keys if key in self.items]
        from .gui_common import run_options
        options = run_options({**preferences, 'language': self.language})       # the run's own (Bridge.settings)
        return player_copies.offered(items, preferences['output'], rows, options=options)

    def copies_to_remove(self, number) -> dict:
        """The copies of the question `number`, answered « Remove them »: once, and only the last one asked."""
        if number is None:
            return {}
        with _lock:
            asked, copies = self.copies_offered
            if number != asked:
                return {}
            self.copies_offered = (asked, {})
            return copies
