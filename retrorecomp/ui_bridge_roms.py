"""The bridge requests of the ROM folders sheet (rom_folder_map.py). No interface here: the window draws and words.

Every request reads the disk, which may be a network share, so each answers from a worker (`background`):

* `rom_library` {} -> the root, the family and each machine's folder;
* `rom_library_set` {root?, model?, folders?: {machine: name}} ("" clears, model "" = no family) -> the same; creates
  nothing. `folders` carries the names the player typed only, so that a family never freezes into them;
* `rom_library_list` {inside?} -> {inside, folders, ok}: the directories under the root, never above it;
* `rom_library_create` {ids} -> {created, failed: [{id, error}], ...the same as rom_library}: on the player's order only;
* `rom_library_add` {system} -> {count}: scans that machine's games into the queue (`rows` events, then `scan_done`).
"""
from __future__ import annotations

from . import rom_folder_map
from .ui_bridge_online import background


class RomFolderServices:
    """The ROM folder requests (op_*); `self` is the Bridge (saved preferences, log, tr, op_scan)."""

    @background
    def op_rom_library(self):
        self.setup_recognise_late()
        return rom_folder_map.state(self.saved, self.language)

    @background
    def op_rom_library_set(self, root=None, model=None, folders=None):
        changes = {}
        if root is not None:
            changes['rom_root'] = str(root).strip()
        if model is not None:
            if model and model not in rom_folder_map.table()['models']:
                raise ValueError(f'unknown ROM folder family: {model}')
            changes['rom_model'] = model
        if folders is not None:
            names = dict(rom_folder_map.custom_names(self.saved))
            for system, raw in dict(folders).items():
                name = rom_folder_map.clean_name(raw)
                if name:
                    names[system] = name
                elif str(raw or '').strip():
                    raise ValueError(self.tr('rom_folder_bad_name', name=str(raw).strip()))
                else:
                    names.pop(system, None)
            changes['rom_folder_names'] = names
        if changes:
            self.set_preferences(changes)
        return rom_folder_map.state(self.saved, self.language)

    @background
    def op_rom_library_list(self, inside=''):
        return rom_folder_map.list_folders(self.saved, str(inside or ''))

    @background
    def op_rom_library_create(self, ids):
        done, failed = rom_folder_map.create(self.saved, [str(system) for system in ids])
        return {'created': done, 'failed': [{'id': system, 'error': error} for system, error in failed],
                **rom_folder_map.state(self.saved, self.language)}

    @background
    def op_rom_library_add(self, system):
        from .rom_sources import walk_files
        paths = rom_folder_map.add_paths(self.saved, str(system), walk_files)
        if paths:
            self.op_scan(paths, mode=str(system))
        return {'count': len(paths)}
