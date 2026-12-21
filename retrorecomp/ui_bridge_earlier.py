"""The window's requests about a game's earlier exports (earlier_exports): a PlayStation game converted one exe per disc before 1.15.7.

- The row's menu (op_row_info's `earlier`): the disc exports already in the games folder, and the row's choice « Keep both » (the
  default) or « Replace » (op_set_earlier: the new game takes disc 1's name, which goes to the Recycle Bin).
- After the conversion, the row's result names the disc exports still there (`earlier`); the window asks « Remove » or « Keep », and
  « Remove » sends them to the Recycle Bin or trash, their saves kept (op_remove_earlier). Nothing is ever deleted for good here.
"""
from __future__ import annotations

from pathlib import Path


class EarlierServices:
    """Mixed into the Bridge (`items`, `results`, `saved`, `queue_changed`, `log`)."""

    def earlier_info(self, key) -> list:
        """The disc exports of the row's game already in its games folder: [{'name', 'disc'}] (empty for most rows)."""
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
        return [{'name': part.executable.name, 'disc': part.disc} for part in earlier_exports.found(output, parts)]

    def op_set_earlier(self, key, replace=False):
        """The row's choice for its disc exports: « Replace » (True) or « Keep both ». A converted row keeps its result."""
        item = self.items.get(key)
        if item is None:
            return {}
        item.replace_earlier = bool(replace)
        self.queue_changed()
        return {'replace': item.replace_earlier}

    def op_remove_earlier(self, keys):
        """« Remove » after the conversion: the disc exports the rows' results name go to the Recycle Bin or trash, all of them in one
        removal (counted together: a second one must not push the first out of a small bin), their saves kept. When the bin would not
        really take them all, nothing goes: `no_trash`, and the log says why."""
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
            return {'removed': [], 'kept': [], 'no_trash': False}
        outcome = earlier_exports.remove(parts, roots)
        if outcome.reason:
            self.log(f'Exes made one per disc kept: {outcome.reason}.')
        gone = set(outcome.removed)
        for result, found in rows:
            result['earlier'] = [part.record() for part in found if part.executable not in gone]
        for path in outcome.removed:
            self.log(f'{path.name} went to the Recycle Bin (one exe per disc, made before the discs were one game); its saves stay.')
        return {'removed': [path.name for path in outcome.removed], 'kept': [path.name for path in outcome.kept],
                'no_trash': outcome.no_trash}
