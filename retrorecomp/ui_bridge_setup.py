"""The bridge requests of the first start's panels (first_start.py says what they are; gui/src/first_start.rs draws them).

Each choice is kept as it is made, with the settings' own names, so a player who closes the panels in the middle keeps it. The panels ask:

* `setup` {} -> {language: the one of this PC or of the installer, and the theme as in the hello}; what the settings were is remembered for `setup_end`;
* `setup_roms` {root?, number} -> the ROM folder kept (`first_start.rom_folder`), `root` kept first when it is given. No game is looked at.
  `number` grows with each request: one that a later one overtook writes nothing and answers `late`;
* `setup_bios` {} -> the machines that need the player's own BIOS, and which have one (`first_start.bios_machines`);
* `setup_search` {folder} -> the same after a search of that folder (Options' own search, `firmware_progress` events), with how many machines'
  BIOS it `found` and may copy, how many are there `already`, how many the player must `choose` in Options, and `limited`, the files looked at when
  the search stopped before the end of the folder. A folder that cannot be read is an error;
* `setup_copy` {} -> the same once what was found is copied into the converter's BIOS folder and set; no other BIOS setting is touched;
* `setup_end` {keep?} -> they are not shown again. `keep`: the settings are put back as `setup` found them, and the answer says what the
  window must show again: the language, and the theme and the style when they had changed.
"""
from __future__ import annotations

from . import first_start
from .paths import _PREFERENCES_LOCK, PreferencesUnreadable, data_directory, path_option_names, preferences_set, read_preferences, update_preferences
from .ui_bridge_games import background

# What the panels may change, put back by « Keep my settings » (BIOS files that were copied stay).
CHANGED = ('language', 'theme', 'theme_random', 'theme_custom', 'theme_saved_name', 'window_style', 'rom_root', 'rom_model')


def changed_part(values: dict) -> dict:
    return {name: values[name] for name in CHANGED if name in values}


def others(values: dict) -> dict:
    return {name: value for name, value in values.items() if name not in CHANGED}


# What stands for a setting that was not there, in a file that cannot be written now.
UNSET = {'language': '', 'theme': '', 'theme_random': False, 'theme_custom': None, 'theme_saved_name': '', 'window_style': '',
         'rom_root': '', 'rom_model': ''}


class SetupServices:
    """The first start's panels (op_setup*); `self` is the Bridge."""

    setup_open = False                      # from `setup` to `setup_end`
    setup_before: dict | None = None        # what the settings file said of CHANGED; None while it could not be read
    setup_memory = ({}, {})                 # the same of this run's settings and of those that wait for the file
    setup_number = 0                        # the last folder asked about: a slower answer about an earlier one writes nothing
    setup_put_back = False                  # « Keep my settings » was the end: nothing asked before it writes any more
    setup_found = ()                        # the firmware options the last search found, for the copy

    def setup_new(self) -> bool:
        """The player never had a window of this installation before the panels were first due (asked before the first hello is kept)."""
        from . import data_places
        from .ui_bridge import START_FILE
        kept = first_start.state(self.saved)
        if kept.get('number'):                  # they went through earlier panels: `new` says what they were then
            return False
        return kept['new'] is True if 'new' in kept else not data_places.file(START_FILE, data_directory()).exists()

    def setup_due(self) -> dict | None:
        """For the hello: {'updated': the version a player who had an earlier one now has, '' for a new player}; None when nothing is to be
        shown. Never beside the player's own window (a test, a scratch run), nor while the settings cannot be read: they may say the panels
        were gone through, and « Keep my settings » would have nothing to keep. The next start asks again."""
        if not first_start.installation_only() or not first_start.due(self.saved):
            return None
        try:
            if not first_start.due(read_preferences()):
                return None
        except PreferencesUnreadable:
            return None
        new = self.setup_new()
        if 'new' not in first_start.state(self.saved):
            self.set_preferences({first_start.PREFERENCE: {'number': first_start.state(self.saved).get('number', 0), 'new': new}})
        from . import version_text
        return {'updated': '' if new else version_text()}

    def op_setup(self):
        self.setup_open, self.setup_put_back = True, False
        self.setup_memory = (changed_part(self.saved), changed_part(self.preferences_pending))
        try:
            self.setup_before = {**changed_part(read_preferences()), **self.setup_memory[1]}
        except PreferencesUnreadable:
            self.setup_before = None
        return {'language': first_start.first_language() or '', **self.setup_theme()}

    def setup_seen(self, latest: dict):
        """The settings file just before a write (Bridge.set_preferences, under the file's lock): what it said, when `setup` could not read it."""
        if self.setup_open and self.setup_before is None:
            self.setup_before = {**changed_part(latest), **self.setup_memory[1]}

    @background
    def op_setup_roms(self, root=None, number=None):
        number = self.setup_number + 1 if number is None else number
        self.setup_number = max(self.setup_number, number)
        wanted = lambda: number == self.setup_number and not self.setup_put_back
        names = None
        if root is not None:
            # kept before anything is looked at: a share that does not answer is kept all the same, without the family of the one before
            kept = {'rom_root': str(root).strip()}
            if first_start.rom_folder_path(kept) != first_start.rom_folder_path(self.saved):
                kept['rom_model'] = first_start.LATER
            self.set_preferences(kept, wanted)
        folder = first_start.rom_folder_path(self.saved)
        if wanted() and folder:
            names = first_start.within(first_start.WAIT, lambda: first_start.subfolders(folder))
        if names is not None and (root is not None or self.saved.get('rom_model') == first_start.LATER):
            self.set_preferences({'rom_model': first_start.recognise(names, folder)}, wanted)
        if not wanted():
            return {'late': True}
        answer = first_start.rom_folder(self.saved, self.language, names, names is not None)
        return answer if wanted() else {'late': True}

    def setup_recognise_late(self):
        """A folder that did not answer when the panels were given it: its family, now that the ROM folders sheet looks at it."""
        folder = first_start.rom_folder_path(self.saved)
        if folder is None or self.saved.get('rom_model') != first_start.LATER:
            return
        names = first_start.within(first_start.WAIT, lambda: first_start.subfolders(folder))
        if names is not None:
            same = lambda: self.saved.get('rom_model') == first_start.LATER and first_start.rom_folder_path(self.saved) == folder
            self.set_preferences({'rom_model': first_start.recognise(names, folder)}, same)

    # --- the BIOS --------------------------------------------------------------------------------------------------------------
    def setup_machines(self, more=()):
        return first_start.bios_machines(self.language, first_start.held_firmware(self.saved) | set(more))

    @background
    def op_setup_bios(self):
        return {'machines': self.setup_machines()}

    @background
    def op_setup_search(self, folder):
        """The search of Options, in this folder alone and the BIOS folders beside it. Every BIOS it recognises is told: the ones that may be
        copied, the ones there is a file for already, and the ones only the player can choose (two that differ, or a part of a set)."""
        self.setup_found = ()
        current = {name: str(self.saved.get(name) or '') for name in path_option_names()}
        try:
            answer = self.op_firmware_search(folder, current)
            if answer.get('cancelled'):
                return answer
            looked = self.firmware_result
            if looked.unreadable and not looked.files:
                raise OSError(f'{folder} cannot be read')
        except Exception as error:
            self.log(f'BIOS search: {error}')
            raise
        held = first_start.held_firmware(self.saved)
        # a ticked line whose field says something is one to replace (C-BIOS, a part of a set): the review says so
        found = {line.option for line in self.firmware_lines if line.ticked and (line.current or line.option not in held)}
        rest = {line.option for line in self.firmware_lines} - found
        self.setup_found = found
        return {'found': len(found), 'already': len(rest & held), 'choose': len(rest - held), 'limited': looked.files if looked.limited else 0,
                'machines': self.setup_machines(found)}

    @background
    def op_setup_copy(self):
        """Copies what the search found and nothing else: a BIOS the player set elsewhere stays where it is, and its setting too."""
        from . import bios_tree
        try:
            done = bios_tree.fetch(self.firmware_lines, {}, ticked={line.option: line.option in self.setup_found for line in self.firmware_lines})
            for option, error in done.failed:
                self.log(f'{option}: {error}')
            if done.values:
                fields = {name: self.saved.get(name) for name in path_option_names()}
                self.set_preferences({**done.values, 'bios_free': bios_tree.free_choices(self.saved, {**fields, **done.values})})
        except Exception as error:
            self.log(f'BIOS copy: {error}')
            raise
        return {'copied': len(done.values), 'failed': len(done.failed), 'machines': self.setup_machines()}

    # --- the end ---------------------------------------------------------------------------------------------------------------
    def op_setup_end(self, keep=False):
        answer = self.setup_keep() if keep and self.setup_open else {}
        if not keep or self.setup_before is not None:
            self.set_preferences({first_start.PREFERENCE: {**first_start.state(self.saved), 'number': first_start.NUMBER}})
        self.setup_open, self.setup_before = False, None
        return answer

    def setup_keep(self) -> dict:
        """« Keep my settings »: the file, this run and what waits for the file say again what they said before the panels. With a file that
        could not be read then and that nothing was written to since, there is nothing to put back in it: it is not touched."""
        from .gui_common import window_style
        from .languages import language_code
        self.setup_put_back = True              # a folder still being looked at writes nothing after this
        shown, style, answer = self.setup_theme(), window_style(self.saved), {}
        wanted = language_code((self.setup_before or self.setup_memory[0]).get('language') or self.setup_language or self.language)
        if wanted != self.language:
            answer = self.op_strings(wanted)    # the games' folders too; it writes `language`, put back below with the rest
        wait = others(self.preferences_pending)
        waiting = preferences_set(wait)         # its paths normalised before the lock
        with _PREFERENCES_LOCK:
            before = self.setup_before
            if before is None:
                self.saved = {**others(self.saved), **self.setup_memory[0]}
                self.preferences_pending = {**wait, **self.setup_memory[1]}
            else:
                try:
                    self.saved = update_preferences(lambda latest: {**others(latest), **waiting({}), **before})
                    self.preferences_pending = {}
                except OSError as error:
                    # the file keeps what it has for now: the next save that works puts them back, one that was not there as if it were not
                    gone = {name: UNSET[name] for name in CHANGED if name in self.saved and name not in before}
                    self.saved = {**others(self.saved), **before}
                    self.preferences_pending = {**wait, **gone, **before}
                    self.preferences_refused(error)
        answer['language'] = self.language
        if self.setup_theme() != shown:         # a random one that nobody touched stays the one on the screen
            answer.update(self.setup_theme())
        if window_style(self.saved) != style:   # apart from the theme: one that changed alone keeps a random theme on the screen
            answer['window_style'] = window_style(self.saved)
        return answer

    setup_language = None                   # the language the window opened in

    def setup_theme(self) -> dict:
        """The theme's part of a hello, for the window to show again."""
        from .gui_common import CUSTOM_THEME_START, DEFAULT_THEME, custom_theme, random_theme
        return {'theme': str(self.saved.get('theme') or DEFAULT_THEME), 'theme_random': random_theme(self.saved),
                'theme_last': str(self.saved.get('theme_last') or ''), 'theme_custom': custom_theme(self.saved) or list(CUSTOM_THEME_START)}
