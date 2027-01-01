"""The window's requests about a game's earlier exports (earlier_exports): a PlayStation game converted one exe per disc before 1.20.0.

- The row's menu (op_row_info's `earlier`): the disc exports already in the games folder, and the row's choice « Keep both » (the
  default) or « Replace » (op_set_earlier: the new game takes disc 1's name, which goes to the Recycle Bin).
- After the conversion, the row's result names the disc exports still there (`earlier`, each with `trash`); the window asks « Remove »
  or « Keep » (saying, as « Delete game » does, when their drive has no Recycle Bin and the deletion is final), and « Remove » removes
  them through game_removal.delete, their saves kept (op_remove_earlier).
"""
from __future__ import annotations

import os
from pathlib import Path


class EarlierServices:
    """Mixed into the Bridge (`items`, `results`, `saved`, `queue_changed`, `log`)."""

    def earlier_info(self, key) -> list:
        """The disc exports of the row's game already in its games folder: [{'name', 'disc', 'trash'}] (empty for most rows)."""
        from . import earlier_exports
        from .batch import system_output
        from .ui_bridge import conversion_preferences
        from .systems import find_profile
        item = self.items.get(key)
        if item is None or item.error or not item.system:
            return []
        system = find_profile(item.system)
        parts = earlier_exports.identities(system, item)
        if not parts:
            return []
        output = system_output(Path(conversion_preferences(self.saved)['output']).expanduser(), item.system)
        return [{'name': part.executable.name, 'disc': part.disc, 'trash': part.trash} for part in earlier_exports.found(output, parts)]

    def earlier_in_use(self, path) -> bool:
        """Whether this exe is the game the window started and still runs (« Delete game »'s own check, game_running)."""
        played = self.played
        return (played is not None and os.path.normcase(os.path.abspath(path)) == played.key
                and self.game_running(played))

    def op_set_earlier(self, key, replace=False):
        """The row's choice for its disc exports: « Replace » (True) or « Keep both ». A converted row keeps its result."""
        item = self.items.get(key)
        if item is None:
            return {}
        if self.line is not None:       # the line reserved the names already: the choice waits for it to end
            raise ValueError(self.tr('object_store_busy'))
        item.replace_earlier = bool(replace)
        self.queue_changed()
        return {'replace': item.replace_earlier}

    def op_remove_earlier(self, keys):
        """« Remove » after the conversion: the disc exports the rows' results name are removed, each game through
        game_removal.delete (to the Recycle Bin or trash, for good where their drive has none: the question said so), their saves
        kept. Those that stay (in use, not the converter's own) are named in the answer and the log says why."""
        from . import earlier_exports
        from .batch import system_output
        from .ui_bridge import conversion_preferences
        output = Path(conversion_preferences(self.saved)['output']).expanduser()
        rows, parts, roots = [], [], []
        for key in keys:
            result, item = self.results.get(key) or {}, self.items.get(key)
            if item is None or result.get('status') != 'success':
                continue
            # what the conversion itself found (the batch's result, kept here): the window sends only the rows' keys
            found = [part for part in map(earlier_exports.Earlier.of, result.get('earlier') or ()) if part is not None]
            rows.append((result, found))
            parts += found
            roots.append(system_output(output, item.system))
        if not parts:
            return {'removed': [], 'kept': []}
        # « Delete game »'s own guards (op_delete_plan): nothing goes while a line, an update or a scan runs, or the game is played
        if self.games_running or self.line is not None:
            raise ValueError(self.tr('delete_game_busy'))
        if any(self.earlier_in_use(part.executable) for part in parts):
            raise ValueError(self.tr('delete_game_running'))
        outcome = earlier_exports.remove(parts, roots)
        if outcome.reason:
            self.log(f'Exes made one per disc kept: {outcome.reason}.')
        gone = set(outcome.removed)
        for result, found in rows:
            result['earlier'] = [part.record() for part in found if part.executable not in gone]
        # Compiled Games forgets them at once, as after « Delete game » (op_delete)
        from .compiled_games import Game
        for part in parts:
            if part.executable in gone:
                self.compiled_inventory.forget(Game(str(part.executable), '', part.identity, part.executable.stem))
        if gone:
            self.compiled_inventory.save()
            self.take_back_pictures(outcome.removed)
        final = set(outcome.final)
        for path in outcome.removed:
            where = 'was deleted for good (no Recycle Bin on its drive)' if path in final else 'went to the Recycle Bin'
            self.log(f'{path.name} {where} (one exe per disc, made before the discs were one game); its saves stay.')
        return {'removed': [path.name for path in outcome.removed], 'kept': [path.name for path in outcome.kept]}
