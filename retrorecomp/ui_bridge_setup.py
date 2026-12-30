"""The bridge requests of the first start's panels (first_start.py says what they are; gui/src/first_start.rs draws them).

Each choice is kept as it is made, with the settings' own names, so a player who closes the panels in the middle keeps it. The panels ask:

* `setup` {} -> {language: the one of this PC or of the installer, and the theme as in the hello}; what the settings were is remembered for `setup_end`;
* `setup_roms` {root?} -> the ROM folder kept (`first_start.rom_folder`), `root` kept first when it is given. No game is looked at;
* `setup_bios` {} -> the machines that need the player's own BIOS, and which have one (`first_start.bios_machines`);
* `setup_search` {folder} -> the same after a search of that folder, with `found` and `already` (Options' own search, `firmware_progress` events);
* `setup_copy` {} -> the same once what was found is copied into the converter's BIOS folder and set;
* `setup_end` {keep?} -> they are not shown again. `keep`: the settings are put back as `setup` found them.
"""
from __future__ import annotations

from . import first_start
from .paths import data_directory, path_option_names, update_preferences
from .ui_bridge_games import background

# What the panels may change, put back by « Keep my settings ».
CHANGED = ('language', 'theme', 'theme_random', 'theme_custom', 'theme_saved_name', 'rom_root', 'rom_model')


class SetupServices:
    """The first start's panels (op_setup*); `self` is the Bridge."""

    setup_before: dict | None = None
    setup_asked = 0                         # the last folder given: a slower answer about an earlier one writes nothing

    def setup_new(self) -> bool:
        """The player never had a window of this installation before the panels were first due (asked before the first hello is kept)."""
        from . import data_places
        from .ui_bridge import START_FILE
        kept = first_start.state(self.saved)
        return kept['new'] is True if 'new' in kept else not data_places.file(START_FILE, data_directory()).exists()

    def setup_due(self) -> dict | None:
        """For the hello: {'updated': the version a player who had an earlier one now has, '' for a new player}; None when nothing is to be
        shown. Never beside the player's own window (a test, a scratch run)."""
        if not first_start.installation_only() or not first_start.due(self.saved):
            return None
        new = self.setup_new()
        if 'new' not in first_start.state(self.saved):
            self.set_preferences({first_start.PREFERENCE: {'number': first_start.state(self.saved).get('number', 0), 'new': new}})
        from . import version_text
        return {'updated': '' if new else version_text()}

    def op_setup(self):
        self.setup_before = {name: self.saved[name] for name in CHANGED if name in self.saved}
        return {'language': first_start.first_language() or '', **self.setup_theme()}

    @background
    def op_setup_roms(self, root=None):
        self.setup_asked += 1
        asked = self.setup_asked
        if root is None:
            return first_start.rom_folder(self.saved, self.language)
        # kept before anything is looked at: a share that does not answer is kept all the same
        self.set_preferences({'rom_root': str(root).strip()})
        folder = first_start.rom_folder_path(self.saved)
        names = first_start.within(first_start.WAIT, lambda: first_start.subfolders(folder)) if folder else None
        if asked != self.setup_asked:
            return {'late': True}
        if names is not None:
            self.set_preferences({'rom_model': first_start.recognise(names, folder)})
        return first_start.rom_folder(self.saved, self.language, names, names is not None)

    # --- the BIOS --------------------------------------------------------------------------------------------------------------
    def setup_machines(self, more=()):
        return first_start.bios_machines(self.language, first_start.held_firmware(self.saved) | set(more))

    @background
    def op_setup_bios(self):
        return {'machines': self.setup_machines()}

    @background
    def op_setup_search(self, folder):
        """The search of Options, in this folder alone and the BIOS folders beside it; only what it is sure of is counted."""
        current = {name: str(self.saved.get(name) or '') for name in path_option_names()}
        answer = self.op_firmware_search(folder, current)
        if answer.get('cancelled'):
            return answer
        found = {line.option for line in self.firmware_lines if line.ticked and not line.same}
        return {'found': len(found), 'already': sum(1 for line in self.firmware_lines if line.same), 'machines': self.setup_machines(found)}

    @background
    def op_setup_copy(self):
        from .bios_tree import free_choices
        done = self.op_firmware_fetch({line.option: bool(line.ticked) for line in self.firmware_lines})
        values = done['values']
        if values:
            self.set_preferences({**values, 'bios_free': free_choices(self.saved, {**{name: self.saved.get(name) for name in path_option_names()}, **values})})
        return {'copied': done['copied'] + done['same'], 'failed': len(done['failed']), 'machines': self.setup_machines()}

    # --- the end ---------------------------------------------------------------------------------------------------------------
    def op_setup_end(self, keep=False):
        before, self.setup_before = self.setup_before, None
        answer = {}
        if keep and before is not None:
            language, shown = self.language, self.setup_theme()

            def put_back(latest):
                return {**{name: value for name, value in latest.items() if name not in CHANGED}, **before}
            try:
                self.saved = update_preferences(put_back)
            except OSError as error:
                self.preferences_refused(error)
            from .languages import language_code
            wanted = language_code(before.get('language') or self.setup_language or language)
            if wanted != language:
                answer = self.op_strings(wanted)
            answer['language'] = self.language
            if self.setup_theme() != shown:         # a random one that nobody touched stays the one on the screen
                answer.update(self.setup_theme())
        self.set_preferences({first_start.PREFERENCE: {**first_start.state(self.saved), 'number': first_start.NUMBER}})
        return answer

    setup_language = None                   # the language the window opened in

    def setup_theme(self) -> dict:
        """The theme's part of a hello, for the window to show again."""
        from .gui_common import CUSTOM_THEME_START, DEFAULT_THEME, custom_theme, random_theme
        return {'theme': str(self.saved.get('theme') or DEFAULT_THEME), 'theme_random': random_theme(self.saved),
                'theme_last': str(self.saved.get('theme_last') or ''), 'theme_custom': custom_theme(self.saved) or list(CUSTOM_THEME_START)}
