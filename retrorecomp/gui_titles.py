"""The queue's titles: a game's readable title in place of its file's name (R23).

A row waiting for its first conversion takes the title game_titles finds for its dump (a title the player typed, the media's
name, what a search learned, the DAT's name for its fingerprint). A row whose game already has an export keeps its title:
the export's report and executable are found by it, and a second name would make the same game a new one. The first look
costs nothing on the network (the cache only); with « online covers » on, a machine's DAT is fetched once in a thread and the
rows still waiting are retitled when it arrives."""
from __future__ import annotations

import threading

from . import game_titles
from .batch import BatchItem


class TitlesMixin:
    def readable_title(self, item: BatchItem, has_export: bool) -> None:
        """Retitle one identified item from what is already known (the cache, the media): never a request. Safe in a worker.
        One game of a file that holds several keeps its own name (docs/ARCHITECTURE.md, « Variants »): the lookup reads the
        whole file and would give all its games one name."""
        if (has_export or item.error or item.skipped or item.unknown or not item.system or not item.sha256
                or getattr(item, 'variant', '')):
            return
        item.title_checked = True
        try:
            found = game_titles.readable_title(item.system, item.path, item.sha256)
        except (OSError, ValueError, KeyError):
            return
        if found is not None and found.text and found.text != item.title:
            item.file_title = item.title
            item.title = found.text

    def waiting_rows(self):
        return [row for row, item in self.items.items()
                if self.row_status.get(row) == 'waiting' and row not in self.results and not item.error
                and item.system and item.sha256]

    def learn_titles(self):
        """After rows were added: with « online covers » on, fetch the DATs the waiting rows' machines still lack (once per
        machine a week) in a thread, then retitle the rows still waiting. Nothing runs while a line converts."""
        if self.busy or getattr(self, 'line', None) is not None or getattr(self, 'learning_titles', False):
            return
        try:
            online = bool(self.online.get())
        except Exception:
            online = False
        systems = sorted({self.items[row].system for row in self.waiting_rows()
                          if not self.items[row].title_checked} & game_titles.DAT_SYSTEMS)
        if not systems or not online:
            return
        self.learning_titles = True
        state = {'done': False, 'systems': []}

        def worker():
            try:
                for system in systems:
                    if game_titles.dat_index(system, download=True) is not None:
                        state['systems'].append(system)
            finally:
                state['done'] = True

        def poll():
            if not state['done']:
                self.app.after(300, poll)
                return
            self.learning_titles = False
            self.apply_titles(set(state['systems']))

        threading.Thread(target=worker, daemon=True).start()
        poll()

    def apply_titles(self, systems):
        """Retitle the waiting rows of these machines from the cache (each file is read once) and say how many."""
        if self.busy or getattr(self, 'line', None) is not None:
            return
        changed = 0
        for row in self.waiting_rows():
            item = self.items[row]
            if item.system not in systems or item.title_checked:
                continue
            self.readable_title(item, False)
            if item.file_title:
                self.table.set(row, 'title', item.title)
                changed += 1
        if changed:
            self.messages.put(('log', self.tr('titles_readable', count=changed)))
            self.apply_queue_sort()
