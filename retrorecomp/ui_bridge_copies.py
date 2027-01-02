"""The window's question about the player's own copies of games about to be converted again (player_copies; gui/src/copies.rs).

The window asks `copies` just before `convert` or `reconvert`, when no line runs: it is answered from a worker, no lock of the line or
of the queue is held while the folders are looked at nor while the player reads the card. The copies offered are kept here; the request
that follows brings the question's number back (`copies`) and the answer (`remove_copies`: « Remove them »), so only what was shown can be
removed, once. With an older number, or none, every copy stays. The list then goes with the request (player_copies.Asked): the line says
what became of each copy of the card, and how many exes the question had no time to look at, when it ends; a request that starts nothing
says it at once.
"""
from __future__ import annotations

from pathlib import Path
import threading

from .game_removal import inside
from .player_copies import Asked, beside, offered
from .ui_bridge_games import background

_lock = threading.Lock()


class CopiesServices:
    """Mixed into the Bridge (`items`, `saved`, `line`, `compiled_inventory`, `chosen_games`, `output_folders`, `log`)."""

    copies_offered = (0, None)      # the last question's number and its copies (player_copies.Asked), until it is answered

    @background
    def op_copies(self, keys, kind='queue', core=None):
        """The player's copies of the games of these rows (`queue`) or of these exports (`games`): {'id', 'copies': [{'path',
        'machine'}]}, but for the ones a new version made with another core replaces (one_version; `core`: « Reconvert with… »). Empty while a line runs (what joins it is not asked about), and whatever goes wrong: then they all stay."""
        with _lock:
            number = self.copies_offered[0] + 1
            self.copies_offered = (number, None)
        if self.line is not None:
            return {'id': number, 'copies': []}
        try:
            copies, unread = self.find_copies(list(keys), kind, core)
            roots = [folder.resolve() for folder in self.output_folders()]
            asked = Asked([copy for copy in copies if inside(Path(copy['path']).parent, roots)], roots, unread)
        except Exception as error:
            from .game_logs import swallowed
            swallowed('copies of the games to convert', error)
            return {'id': number, 'copies': []}
        shown = [{'path': copy['path'], 'machine': ' · '.join(filter(None, (copy['machine'], copy['build'])))}
                 for copy in asked.copies.values()]
        with _lock:
            if self.copies_offered[0] == number:
                self.copies_offered = (number, asked)
        return {'id': number, 'copies': shown}

    def find_copies(self, keys, kind, core=None):
        from .gui_common import run_options
        from .ui_bridge import QUEUE_LOCK, conversion_preferences
        rows = self.compiled_inventory.snapshot()
        if kind == 'games':
            games, options = self.chosen_games(keys), run_options(conversion_preferences(self.saved))
            if core is not None:
                from .machine_cores import choose
                for system in {game.system for game in games}:
                    options = choose(options, system, core)
            found, unread = beside(games, rows, options=options)
            return [copy for copies in found.values() for copy in copies], unread
        preferences = conversion_preferences(self.saved)
        if preferences.get('overwrite', True) is False:
            return [], 0                    # a game already there is not converted again
        with QUEUE_LOCK:
            items = [self.items[key] for key in keys if key in self.items]
        options = run_options({**preferences, 'language': self.language})       # the run's own (Bridge.settings)
        return offered(items, preferences['output'], rows, options=options)

    def copies_answered(self, number, remove) -> Asked:
        """The copies of the question `number` with the player's answer: once, and only the last one asked; none otherwise."""
        with _lock:
            known, asked = self.copies_offered
            if asked is None or number != known:
                return Asked()
            self.copies_offered = (known, None)
        return asked.answer(remove is True)

    def copies_left(self, line) -> None:
        """At the end of a line: a word on the copies of its cards that no conversion reached. It never keeps the line from closing."""
        for side in (line.batch_side, line.reconvert_side):
            try:
                if side is not None:
                    results = side.results.values() if isinstance(side.results, dict) else side.results
                    side.copies.rest(self.log, list(results), self.cancel.is_set())
            except Exception as error:
                from .game_logs import swallowed
                swallowed('copies of the games converted', error)
