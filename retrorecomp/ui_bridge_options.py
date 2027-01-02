"""The services of the Rust window's Options (gui/src/options.rs), mixed into the bridge (ui_bridge.Bridge): what the page shows
and what it saves, the firmware checks, disk space, the compiled-code cache, gameplay feedback, the machines' long tasks and
the pads' light (the clipboard is the window's own: gui/src/local.rs). The page itself (its layout, words and formatting) is Rust's; the values cross the bridge flat,
one key each (`values`), as the Tk window keeps them in its variables (gui.py), and are saved with the same checks as
gui_options.close_options."""
from __future__ import annotations

from contextlib import contextmanager
import threading

from . import box_art_cache, core_budget, folder_icons, run_priority
from .gui_common import CUSTOM_THEME, CUSTOM_THEME_START, DEFAULT_THEME, PROFILES, saved_theme_shown, saved_themes, custom_theme, hex_colour, random_theme, SENDING_AVAILABLE, corner_strength, window_style
from .i18n import STRINGS, english_of, log_text
from .options_service import firmware_row, firmware_status, level_estimate_text, page_note, PAGE_LAYOUT
from .ui_bridge_games import LINE_LOCK
from .paths import (PreferencesUnreadable, console_options, games_root, load_preferences, preferences_change, preferred_games_root, read_preferences,
                    update_preferences)

# The common options the page shows, by preference name, and their value when nothing was saved (gui.py's variables).
COMMON_FLAGS = (('use_shared_base', True), ('startup_update_check', True), ('beta_channel', False), ('start_front_end', False),
                ('start_front_end_fullscreen', False), ('load_roms_at_start', True), ('restore_queue_at_start', True), ('internet_warning', True), ('show_tips', True), ('overwrite', True), ('force', False),
                ('low_priority_conversions', False), ('compress_games', True), ('rounded_corners', False), ('log_timestamps', False),
                ('use_cover', True), ('icon_tags', True), ('online_cover', True), ('ask_missing_cover', True),
                ('machine_icon_always', False), ('send_after_batch', True), ('object_store', True), ('write_gamelist', True),
                (folder_icons.PREFERENCE, folder_icons.DEFAULT_ON))
FRONT_END_MENUS = ('wheel', 'list')
LEFTOVERS_AFTER = 60.0          # seconds after the start: the window, its scan and the player's first click come first
LEFTOVERS_LOOK = 15.0           # between two looks at whether a conversion or a game still runs


class PlayerBusy(Exception):
    """A conversion, a game or a match runs: the clean-up waits (never an OSError, which build_cleanup takes for a folder in use)."""


def _text(value) -> str:
    return '' if value is None else str(value)


class OptionsServices:
    """The Options requests of the bridge (op_*); `self` is the Bridge (saved preferences, language, tr, channel, log)."""

    # --- what the page shows ----------------------------------------------------------------------------------------------
    def op_options(self):
        """The page's values (flat keys) and what it is built from: each machine's options, the lists, the cover services."""
        from . import object_store
        from .cover_settings import FIELDS, load_settings
        from .cover_sources import PROVIDERS
        from .paths import PAD_LIGHTS, preferred_games_root
        from .scan_levels import CONSOLES, LEVELS, normalize as normalize_scan
        from .queue_state import normalize_console_jobs
        from .rom_sources import rom_folders
        from .paths import feedback_search_paths, selected_bios_path
        from .packing import compression_from_preferences
        from .build_cleanup import managed_root
        saved = self.saved = load_preferences()
        output, custom = preferred_games_root(saved)
        values = {'output': str(output), 'custom_output': bool(custom)}
        for name, default in COMMON_FLAGS:
            values[name] = saved.get(name, True) is not False if default else saved.get(name) is True
        values[folder_icons.PREFERENCE] = folder_icons.enabled(saved)
        values['compress_games'] = compression_from_preferences(saved)
        values['object_store'] = saved.get(object_store.PREFERENCE_ENABLED, True) is not False
        values['force'] = False
        values['object_store_gb'] = str(object_store.settings(saved)['gb'])
        values[box_art_cache.PREFERENCE] = str(box_art_cache.chosen_mb(saved))
        values['corner_strength'] = str(corner_strength(saved))
        values['window_style'] = window_style(saved)
        values['theme'] = str(saved.get('theme') or DEFAULT_THEME)
        values['theme_random'] = random_theme(saved)
        values['theme_background'], values['theme_accent'] = custom_theme(saved) or CUSTOM_THEME_START
        values['theme_saved_name'] = saved_theme_shown(saved, [values['theme_background'], values['theme_accent']])
        values['front_end_menu'] = 'list' if saved.get('front_end_menu') == 'list' else 'wheel'
        light = saved.get('pad_light')
        values['pad_light'] = light if light in PAD_LIGHTS else 'orange'
        passes, frames, jobs = saved.get('passes', 3), saved.get('frames', 3600), saved.get('jobs', 0)
        values['passes'] = str(passes if isinstance(passes, int) else 3)
        values['frames'] = str(frames if isinstance(frames, int) else 3600)
        values['jobs'] = str(min(jobs, core_budget.max_conversions()) if isinstance(jobs, int) and jobs >= 0 else 0)
        scan, console_jobs = normalize_scan(saved.get('console_scan')), normalize_console_jobs(saved.get('console_jobs'))
        for console in CONSOLES:
            entry = scan.get(console, {})
            values['scan_level/' + console] = entry.get('level', 'standard')
            values['scan_passes/' + console] = _text(entry.get('passes') or '')
            values['scan_frames/' + console] = _text(entry.get('frames') or '')
            values['console_jobs/' + console] = _text(console_jobs.get(console) or '')
        feedback, roms = feedback_search_paths(saved), rom_folders(saved)
        for profile in PROFILES:
            values['feedback_paths/' + profile.id] = _text(feedback.get(profile.id, ''))
            values['rom_paths/' + profile.id] = _text(roms.get(profile.id, ''))
        from . import machine_cores
        core_options = machine_cores.option_names()
        saved = machine_cores.usable(saved)      # a core that is gone shows, and is saved, as « Automatic »
        for profile, key in console_options('path', 'choice', 'flag'):
            if key.kind == 'path':
                if firmware_row(key.name)['resolve']:
                    found = selected_bios_path(saved.get(key.name))
                    values[key.name] = str(found) if found else ''
                else:
                    values[key.name] = _text(saved.get(key.name, ''))
            elif key.kind == 'choice':
                values[key.name] = (machine_cores.shown_choice(profile.id, saved) if key.name in core_options
                                    else _text(saved.get(key.name, key.default)))
            elif key.label:
                if key.name == 'gb_deep_validation':
                    from .i18n import game_boy_validation_default
                    values[key.name] = game_boy_validation_default(saved)
                else:
                    values[key.name] = bool(saved.get(key.name, key.default))
        from . import bios_choice
        for system in bios_choice.CHOICES:
            choice = bios_choice.of(system)
            if choice is not None:
                values[choice.option] = bios_choice.used(choice, saved)
        covers = load_settings()
        values['cover_box_3d'] = bool(covers['box_3d'])
        for provider, fields in FIELDS.items():
            for field in fields:
                values[f'cover/{provider}/{field}'] = covers['accounts'][provider][field]
        account = None
        if SENDING_AVAILABLE:
            from .online_account import account as signed_in
            account = signed_in()
        from .console_menu import alphabetical, menu_label
        return {
            'values': values, 'default_output': str(games_root()), 'themes_saved': saved_themes(saved),
            # in the order every list of machines shows (by family, maker and name): the window keeps it
            'machines': [self.machine_page(profile, values, CONSOLES)
                         for profile in alphabetical(PROFILES, lambda profile: menu_label(profile, self.language))],
            'scan_levels': list(LEVELS), 'pad_lights': list(PAD_LIGHTS), 'front_end_menus': list(FRONT_END_MENUS),
            'max_jobs': core_budget.max_conversions(), 'automatic_jobs': core_budget.automatic_conversions(),
            'covers': {'providers': [{'id': provider, 'name': name, 'fields': [
                           {'name': field, 'secret': field not in ('devid', 'ssid', 'client_id')} for field in FIELDS.get(provider, ())]}
                                     for provider, (name, _) in PROVIDERS.items()],
                       'credential_error': bool(covers.get('credential_error'))},
            'tools_space': managed_root() is not None,
            'account': {'available': SENDING_AVAILABLE, 'email': (account or {}).get('email', '') if account else None},
        }

    def machine_page(self, profile, values, scan_consoles):
        """One machine's page as the window builds it (gui_options.build_console_tab): its title and note, the Sega mapper box,
        its on/off options, firmware rows, choices and long tasks, in that order."""
        from .machine_cores import hint_words, label as core_label, option_keys, option_name
        from . import bios_choice
        core_option, options, bios = option_name(profile.id), [], bios_choice.of(profile.id)
        if bios is not None:            # a row of its own at the head of the page; the player's archive shows with `own` only
            options.append({'kind': 'choice', 'name': bios.option, 'label': bios.option + '_label', 'label_key': True,
                            'hint': bios.option + '_hint', 'top': True,
                            'choices': [{'value': value, 'key': f'{bios.option}_choice_{value}'} for value in bios.values()]})
        for kind in ('flag', 'path', 'choice', 'action'):
            for key in option_keys(profile):
                if key.kind != kind or (kind == 'flag' and not key.label):
                    continue
                entry = {'kind': kind, 'name': key.name, 'label': key.label or key.name,
                         'label_key': (key.label or key.name) in STRINGS, 'hint': key.hint or ''}
                if kind == 'path':
                    row = firmware_row(key.name)
                    entry.update(folder=bool(row.get('folder')), check=bool(row.get('check')),
                                 title=row['title'], patterns=[pattern for _, patterns in row['filetypes']
                                                               for pattern in patterns.split() if pattern != '*.*'])
                    if bios is not None and key.name == bios.path:
                        entry['when'] = [bios.option, bios_choice.OWN]
                    if row.get('check'):
                        entry['status'] = self.tr(key.name + ('_not_checked' if values.get(key.name) else '_missing'))
                elif kind == 'choice':
                    entry['choices'] = [{'value': str(value), 'key': f'{key.name}_choice_{value}'
                                         if f'{key.name}_choice_{value}' in STRINGS else None} for value in key.choices]
                    if key.name == core_option:
                        entry['top'] = True             # the window shows it first, under the machine list
                        entry['tip'] = hint_words(profile.id, self.tr)      # the names in it are the cores' own
                    for choice in entry['choices']:
                        name = core_label(profile.id, choice['value'], self.tr) if key.name == core_option else ''
                        if name and not choice['key']:
                            choice['text'] = name       # a core is shown by its name (never translated)
                options.append(entry)
        from .console_menu import family, machine_tip, maker, menu_label
        return {'id': profile.id, 'family': family(profile), 'maker': maker(profile), 'label': menu_label(profile, self.language),
                'tip': machine_tip(profile, self.language), 'tab': profile.options_tab, 'note': page_note(profile.id),
                'scan': profile.id in scan_consoles,
                'options': options}

    def op_level_estimate(self, console, level):
        """The « i » after a machine's scan level: the time one game takes at `level`."""
        try:
            return {'text': level_estimate_text(console, level, self.tr)}
        except Exception:                 # no table: no sentence, never a broken page
            return {'text': ''}

    # --- saving -----------------------------------------------------------------------------------------------------------
    def op_save_options(self, values):
        """Save the page (gui_options.close_options): ValueError with the sentence to show when a number is out of its range
        or the games folder is empty, or when the keyring is locked; nothing is saved then."""
        from . import machine_cores, object_store
        from .cover_keyring import KeyringError
        from .cover_settings import FIELDS, load_settings, save_settings
        from .scan_levels import CONSOLES, LEVELS
        invalid = ValueError(self.tr('invalid_limits'))

        def number(text, low, high, empty=None):
            text = _text(text).strip()
            if not text and empty is not None:
                return empty
            try:
                value = int(text)
            except ValueError:
                raise invalid from None
            if not low <= value <= high:
                raise invalid
            return value
        from .paths import preferred_games_root
        # the file as it is on disk: when it cannot be read, nothing is changed and the page says why (it stays open)
        try:
            saved = read_preferences()
        except PreferencesUnreadable as error:
            raise OSError(self.preferences_words(error)) from None
        before = preferred_games_root(saved)
        flag = lambda name, default=False: bool(values.get(name, default))
        custom = flag('custom_output')
        output = _text(values.get('output')).strip() if custom else str(games_root())
        if not output:
            raise invalid
        # what the window's writes could not save before; a saved core that is gone, or that no one named, is rewritten by this save
        prefs = machine_cores.usable({**folder_icons.settled(saved), **self.preferences_pending})
        prefs[machine_cores.REVISION] = 1
        prefs.update(output=output, custom_output=custom, coverage_default_revision=2, gb_validation_default_revision=1,
                     # The former « extended » switch (gone in 1.15.2): its saved value is kept as it is, so that no machine's
                     # request moves; the Master System and the Game Gear read it once, as their Core choice (op_options).
                     backend=machine_cores.former_backend(saved),
                     passes=number(values.get('passes'), 1, 10), frames=number(values.get('frames'), 1, 10000),
                     jobs=number(values.get('jobs'), 0, core_budget.max_conversions()))
        for name, default in COMMON_FLAGS:
            prefs[name] = flag(name, default)
        if prefs[folder_icons.PREFERENCE]:         # switched on: nothing is left to clean from before 1.21
            prefs.pop(folder_icons.CLEANUP, None)
        prefs[object_store.PREFERENCE_ENABLED] = flag('object_store', True)
        prefs['low_priority_conversions'] = flag('low_priority_conversions')
        prefs['online_cover'] = flag('online_cover', True)
        size = _text(values.get('object_store_gb')).strip()
        prefs['object_store_gb'] = int(size) if size.isdigit() and int(size) >= 1 else object_store.DEFAULT_GB
        prefs[box_art_cache.PREFERENCE] = number(values.get(box_art_cache.PREFERENCE), box_art_cache.LEAST_MB, box_art_cache.MOST_MB,
                                                 empty=box_art_cache.DEFAULT_MB)
        theme = _text(values.get('theme')) or DEFAULT_THEME
        prefs['theme'], prefs['theme_random'] = theme, flag('theme_random')
        # the custom theme's colours: kept when both fields are colours and the theme is the custom one or they were changed (the
        # starting pair is never written for a player on another theme who never touched it); a custom theme without them shows
        # the starting pair
        colours = [hex_colour(values.get('theme_background')), hex_colour(values.get('theme_accent'))]
        if all(colours) and (theme == CUSTOM_THEME or colours != (custom_theme(saved) or list(CUSTOM_THEME_START))):
            prefs['theme_custom'] = colours
        # the saved theme shown, by its name: kept while it is one and the custom theme shows its colours
        shown = saved_theme_shown({**saved, 'theme_saved_name': _text(values.get('theme_saved_name'))}, colours)
        if theme == CUSTOM_THEME and shown:
            prefs['theme_saved_name'] = shown
        else:
            prefs.pop('theme_saved_name', None)
        prefs['front_end_menu'] = 'list' if values.get('front_end_menu') == 'list' else 'wheel'
        # the corners' strength (Options' slider, 1.15.4); « Rounded corners » kept beside it for a converter of before
        prefs['corner_strength'] = number(values.get('corner_strength'), 0, 100, empty=corner_strength(saved))
        prefs['rounded_corners'] = prefs['corner_strength'] > 0
        # a page that does not name the style leaves it as it was
        prefs['window_style'] = window_style(values if 'window_style' in values else prefs)
        prefs['pad_light'] = _text(values.get('pad_light')) or 'orange'
        scan, console_jobs = {}, {}
        for console in CONSOLES:
            entry = {}
            level = values.get('scan_level/' + console, 'standard')
            if level in LEVELS and level != 'standard':
                entry['level'] = level
            for key, limit in (('passes', 10), ('frames', 10000)):
                value = number(values.get(f'scan_{key}/{console}'), 1, limit, empty=0)
                if value:
                    entry[key] = value
            if entry:
                scan[console] = entry
            jobs = number(values.get('console_jobs/' + console), 1, core_budget.max_conversions(), empty=0)
            if jobs:
                console_jobs[console] = jobs
        prefs['console_scan'], prefs['console_jobs'] = scan, console_jobs
        for profile, key in console_options('path', 'choice', 'flag'):
            if key.kind == 'path':
                prefs[key.name] = _text(values.get(key.name)).strip()
            elif key.kind == 'choice':
                shown = _text(values.get(key.name))
                if key.name == machine_cores.option_name(profile.id):
                    prefs.update(machine_cores.saved_change(profile.id, shown))
                    continue
                prefs[key.name] = next((value for value in key.choices if str(value) == shown), key.default)
            elif key.label:
                prefs[key.name] = flag(key.name, key.default)
        from . import bios_choice
        for system in bios_choice.CHOICES:
            choice = bios_choice.of(system)
            if choice is not None:
                prefs.update(bios_choice.saved_change(choice, saved, _text(values.get(choice.option))))
        # a firmware field the player emptied is the choice of the free replacement (OpenBIOS, C-BIOS, EmuTOS): bios_tree.py
        from .bios_tree import free_choices
        prefs['bios_free'] = free_choices(saved, {key.name: prefs[key.name] for _, key in console_options('path')})
        for field in ('feedback_paths', 'rom_paths'):
            prefs[field] = {profile.id: _text(values.get(f'{field}/{profile.id}')).strip() for profile in PROFILES
                            if _text(values.get(f'{field}/{profile.id}')).strip()}
        covers = load_settings()
        chosen = {'box_3d': flag('cover_box_3d'), 'accounts': {
            provider: {field: _text(values.get(f'cover/{provider}/{field}')).strip() for field in fields}
            for provider, fields in FIELDS.items() if fields}}
        try:
            if chosen != {key: covers[key] for key in ('box_3d', 'accounts')}:
                chosen['credential_error'] = covers.get('credential_error', False)
                save_settings(chosen)
        except KeyringError:
            raise ValueError(self.tr('cover_unlock_failed')) from None
        # what this save changed, merged into the file as it is now: a background writer's change made since the read above (the
        # update check, a ROM lookup) is kept (coherence pass of 1.15.2)
        try:
            written = update_preferences(preferences_change(saved, prefs))
        except OSError as error:            # unreadable (left as it is) or not writable: the page stays open and says why
            raise OSError(self.preferences_words(error)) from None
        self.saved, self.preferences_pending = written, {}
        self.sending_chosen(saved.get('send_after_batch', True) is not False, prefs['send_after_batch'])
        if prefs['object_store_gb'] != object_store.settings(saved)['gb']:
            threading.Thread(target=_apply_cap, args=(prefs['object_store_gb'],), daemon=True).start()
        if prefs[box_art_cache.PREFERENCE] != box_art_cache.chosen_mb(saved):
            threading.Thread(target=box_art_cache.choose, args=(prefs[box_art_cache.PREFERENCE],), daemon=True,
                             name='retro-recomp-box-art').start()
        self.folder_icons_changed(saved, prefs)
        # the other channel: what the last look offered is forgotten, the window looks again
        channel_changed = bool(saved.get('beta_channel')) != prefs['beta_channel']
        if channel_changed:
            self.update_found = None
        return {'output_changed': preferred_games_root(prefs) != before, 'channel_changed': channel_changed}

    # --- folder icons -----------------------------------------------------------------------------------------------------
    def folder_icons_changed(self, before: dict, after: dict) -> None:
        """The option switched on (or the games folder changed while it is on): the existing folders are marked; switched off: ours
        are taken away. In a worker, never a failure of the save."""
        from .paths import preferred_games_root
        on_before, on_after = folder_icons.enabled(before), folder_icons.enabled(after)
        root_before, root_after = preferred_games_root(before)[0], preferred_games_root(after)[0]
        changed = on_before != on_after or (on_after and root_before != root_after)
        if not changed:
            return
        folder_icons.stop_passes()             # a pass in flight (« on » while « off » is pressed) ends at its next folder
        if on_before:                          # off, or another games folder: the old one is cleaned
            self.start_folder_icons(root_before, 'remove', after)
        if on_after:
            self.start_folder_icons(root_after, 'apply', after)

    def start_folder_icons(self, root, what='apply', preferences=None) -> None:
        """A pass over the games folder in a daemon thread (`what`: 'apply', 'remove', or 'clean', the cleaning still to do): one
        English log line, once a folder, when it stops on a folder."""
        preferences = self.saved if preferences is None else preferences
        online, generation = folder_icons.online(preferences), folder_icons.generation()

        def worker():
            try:
                if what == 'clean':
                    report = folder_icons.clean_pending(generation=generation)
                elif what == 'apply':
                    report = folder_icons.apply(root, online=online, generation=generation)
                else:
                    report = folder_icons.remove(root, generation=generation)
            except Exception as error:  # noqa: BLE001 - a folder icon is never worth a failure
                report = folder_icons.Report(stopped=(root, str(error)))
            if what == 'clean' and report and report.removed:
                self.log(folder_icons.taken_away(report))
            said = folder_icons.to_say(report)
            if said:
                self.log_tr('folder_icons_stopped', folder=said[0], error=said[1])
        threading.Thread(target=worker, daemon=True, name='retro-recomp-folder-icons').start()

    # --- firmware ---------------------------------------------------------------------------------------------------------
    def op_firmware_status(self, name, value):
        """Check a firmware file off the requests' thread (a folder of Kickstarts on a share takes a second): the status
        line comes as the `firmware_status` event, with the value it is about (the field may have changed since). An option
        without a check of its own says what it holds (firmware_held.py)."""
        def worker():
            if firmware_row(name).get('check'):
                ok, text = firmware_status(self.tr, self.language, name, value)
            else:
                from .firmware_held import held
                ok, text = True, held(name, value, self.tr)
            self.channel.event('firmware_status', name=name, value=value, ok=ok, text=text)
        threading.Thread(target=worker, daemon=True, name='retro-recomp-firmware').start()
        return {}

    # --- disk space -------------------------------------------------------------------------------------------------------
    def op_space_measure(self):
        """Measure the build folders, the build tools (a packaged installation) and the compiled-code cache in workers;
        each part comes as a `space` event."""
        from . import build_cleanup, object_store
        self.space_generation = generation = getattr(self, 'space_generation', 0) + 1
        cancel = self.space_cancel = threading.Event()

        def current():
            return generation == self.space_generation and not cancel.is_set()

        def disk():
            try:
                projects = build_cleanup.leftover_projects(cancel=cancel)
            except InterruptedError:
                return
            except Exception as exc:
                self.space_event('disk', phase='error', error=str(exc))
                return
            if current():
                self.space_projects = projects
                self.space_event('disk', **_projects_figures(projects))

        def tools():
            root = build_cleanup.managed_root()
            if root is None:
                self.space_event('tools', phase='unavailable')
                return
            try:
                folders = build_cleanup.tool_folders(root, cancel=cancel)
            except InterruptedError:
                return
            except Exception as exc:
                self.space_event('tools', phase='error', error=str(exc))
                return
            if current():
                self.space_tools = (root, folders)
                self.space_event('tools', phase='measured', size=sum(folder.size for folder in folders), any=bool(folders))

        def store():
            try:
                self.space_event('store', phase='measured', used=object_store.usage(), free=object_store.free_bytes(),
                                 available=object_store.supported())
            except Exception as exc:
                self.space_event('store', phase='error', error=str(exc))
        def box_art():
            try:
                self.space_event('boxart', phase='measured', **box_art_cache.measure())
            except Exception as exc:
                self.space_event('boxart', phase='error', error=str(exc))
        for work in (disk, tools, store, box_art):
            threading.Thread(target=work, daemon=True, name='retro-recomp-space').start()
        return {}

    def op_space_cancel(self):
        """Options closed: a measurement still running stops."""
        cancel = getattr(self, 'space_cancel', None)
        if cancel is not None:
            cancel.set()
        return {}

    def space_event(self, part, **figures):
        if part == 'disk':
            figures['cleaned'] = self.leftovers_said()
        self.channel.event('space', part=part, **figures)

    # --- what earlier versions left, removed by itself (leftovers.py) --------------------------------------------------------
    def leftovers_said(self) -> str:
        """The last clean-up's line of the log, for the page and in its language; '' when none freed anything."""
        from . import leftovers
        done = leftovers.last()
        return leftovers.words(done, self.tr) if done else ''

    def leftovers_at_start(self) -> None:
        """Once per start: the clean-up, when one is due, in a low-priority worker. Only a packaged installation: the folders of a
        source tree are the developer's."""
        from .build_cleanup import keep_requested, managed_root
        root = managed_root()
        if getattr(self, 'leftovers_started', False) or root is None or keep_requested():
            return
        self.leftovers_started = True
        threading.Thread(target=self.clean_leftovers, args=(root,), daemon=True, name='retro-recomp-leftovers').start()

    def player_busy(self) -> bool:
        """A conversion, a ROM lookup, a removal the player asked for, an update, a game, a program of « Other » or a room of the multiplayer;
        and what else reads the player's disk at length: a scan of a list, the move of the covers at the first start."""
        game, move = getattr(self, 'game_process', None), getattr(self, 'media_move', None)
        return bool(self.line is not None or self.converting or self.cleaning or getattr(self, 'looking_up', False)
                    or getattr(self, 'games_running', False) or move is not None and move.is_alive()
                    or game is not None and game.poll() is None or getattr(self, 'program_running', None) is not None
                    or getattr(self, 'updating', False) or getattr(self, 'update_ready', None) is not None
                    or getattr(self, 'mp_role', None) is not None)

    def wait_for_quiet(self) -> bool:
        """Until the player's conversion or game is over; False when the window closes."""
        while self.player_busy():
            if self.stop_update.wait(LEFTOVERS_LOOK):
                return False
        return not self.stop_update.is_set()

    @contextmanager
    def no_line_opens(self, root):
        """Held while a work folder leaves its name: a conversion opens before, and the folder stays, or after, and makes a new one.
        Of this window (its line) and of any other process (the command line: build_cleanup.hold_work_folders)."""
        from . import build_cleanup
        with LINE_LOCK:
            if self.player_busy():
                raise PlayerBusy
            try:
                with build_cleanup.no_run_begins(root):
                    yield
            except build_cleanup.ConversionRuns:
                raise PlayerBusy from None

    def clean_leftovers(self, root, data=None) -> None:
        """A line in the log when it begins to look (once a version, and only if something may be there: the measure can take
        minutes), one when it begins to remove, one when it ends, and none when nothing was left. It waits while the player is busy
        or the disk is (`player_busy`) between two folders; a window closed meanwhile leaves the rest to the next start."""
        from types import SimpleNamespace
        from . import __version__, leftovers
        from .game_logs import swallowed
        from .paths import data_directory
        try:
            run_priority.background_thread()
            data = data or data_directory()
            if not leftovers.due(__version__, data) or self.stop_update.wait(LEFTOVERS_AFTER):
                return
            cancel = SimpleNamespace(is_set=lambda: self.stop_update.is_set() or self.player_busy())
            while True:
                if not self.wait_for_quiet():
                    return
                if leftovers.may_be_there(root) and leftovers.first_look(__version__, data):
                    self.log('Looking for what earlier versions left, in the background…')
                with self.compiled_inventory.lock:
                    games, folders = list(self.compiled_inventory.games.values()), list(self.compiled_inventory.roots)
                try:
                    pieces = leftovers.plan(games, data, root, folders=[*folders, preferred_games_root(self.saved)[0]], cancel=cancel)
                    break
                except InterruptedError:
                    continue
            done = dict.fromkeys(('freed', *leftovers.KINDS), 0)
            if pieces:
                self.log_tr('leftovers_begin', size=leftovers.size_text(sum(piece.size for piece in pieces), self.tr_en))
            for piece in pieces:
                while self.wait_for_quiet():
                    try:
                        with self.leftovers_lock:
                            freed = leftovers.remove(piece, root, gate=lambda: self.no_line_opens(root))
                    except PlayerBusy:
                        self.stop_update.wait(LEFTOVERS_LOOK)       # another process cannot say when it ends: asked now and then
                        continue
                    if freed is not None:
                        done['freed'] += freed
                        done[piece.kind] += 1
                    break
                else:
                    leftovers.remember('', done if any(done.values()) else None, data)     # no version: the next start goes on
                    return
            something = any(done[kind] for kind in leftovers.KINDS)
            leftovers.remember(__version__, done if something else None, data)
            if pieces:
                self.log(leftovers.words(done, self.tr_en) if something else self.tr_en('leftovers_nothing'))
            if something and getattr(self, 'space_generation', 0) and not self.space_cancel.is_set():
                self.op_space_measure()             # the page is open: its figures are made again
        except Exception as error:                  # never in the player's way
            swallowed('clean-up', error)

    def op_space_free(self, part):
        """Remove what the page offers (the player confirmed): the build folders no conversion uses, the build tools of a
        packaged installation, the compiled-code cache, or the box-art cache. No conversion starts meanwhile (`cleaning`), except
        while the box art goes: no conversion reads it. Refused during a conversion, or the ROM lookup that will start one."""
        if part == 'boxart':
            def clear():
                try:
                    freed = box_art_cache.clear()
                    self.space_event('boxart', phase='cleared', freed=freed, **box_art_cache.measure())
                except Exception as exc:
                    self.space_event('boxart', phase='error', error=str(exc))
                finally:
                    self.channel.event('cleaning_done', part=part)
            threading.Thread(target=clear, daemon=True, name='retro-recomp-box-art').start()
            return {'started': True}
        def refuse_busy():
            if self.converting or getattr(self, 'cleaning', False) or getattr(self, 'looking_up', False):
                raise ValueError(self.tr('object_store_busy'))
        refuse_busy()
        from . import build_cleanup, object_store
        emit = self.log
        if part == 'disk':
            removable = [project for project in getattr(self, 'space_projects', []) if not project.in_use]
            if not removable:
                return {'started': False}
        elif part == 'tools' and getattr(self, 'space_tools', None) is None:
            return {'started': False}
        with LINE_LOCK:                     # a lookup's worker may have opened a line since
            refuse_busy()
            self.cleaning = True

        def worker():
            try:
                with self.leftovers_lock:       # the folder the clean-up is removing goes first; it then waits (`cleaning`)
                    pass
                if part == 'disk':
                    outcome = build_cleanup.remove_projects(removable, emit=emit)
                    self.space_event('disk', phase='done', freed=outcome['freed'], removed=outcome['removed'],
                                     not_removed=outcome['kept'] + len(outcome['errors']))
                elif part == 'tools':
                    outcome = build_cleanup.remove_tool_folders(self.space_tools[0], emit=emit)
                    self.space_event('tools', phase='done', freed=outcome['freed'],
                                     not_removed=outcome['kept'] + len(outcome['errors']))
                    self.space_event('disk', phase='measuring')
                    projects = build_cleanup.leftover_projects()      # the per-game folders went with .build
                    self.space_projects = projects
                    self.space_event('disk', **_projects_figures(projects))
                else:
                    freed = object_store.clear()
                    self.space_event('store', phase='cleared', freed=freed, used=object_store.usage(),
                                     free=object_store.free_bytes(), available=True)
            except Exception as exc:
                self.space_event(part, phase='error', error=str(exc))
            finally:
                self.cleaning = False
                self.channel.event('cleaning_done', part=part)
                self.start_deferred()
        threading.Thread(target=worker, daemon=True, name='retro-recomp-cleanup').start()
        return {'started': True}

    def op_discoveries_clear(self):
        """Forget the cached count of each game's discoveries (confirmed by the player): the key of the sentence to show."""
        if self.converting:
            return {'key': 'discoveries_cache_busy'}
        from .knowledge_exchange import clear_discoveries_cache
        try:
            removed = clear_discoveries_cache()
        except OSError as error:
            return {'key': 'discoveries_cache_error', 'error': str(error)}
        return {'key': 'discoveries_cache_done' if removed else 'discoveries_cache_empty'}

    # --- gameplay feedback ------------------------------------------------------------------------------------------------
    def op_feedback_import(self, system, output, custom_output, feedback_paths):
        """Recover the hints of every game of `system` from its export folders (the page's folders, saved or not): the
        `feedback_done` event carries the report's figures, or `error`."""
        preferences = {'output': output, 'custom_output': bool(custom_output),
                       'feedback_paths': {key: _text(value).strip() for key, value in (feedback_paths or {}).items()}}

        def worker():
            from .core_records import import_saved_feedback
            try:
                report = import_saved_feedback(system, preferences, emit=self.log)
                self.channel.event('feedback_done', system=system, report=report)
            except Exception as exc:
                self.log(f'Gameplay feedback ({system}): {exc}')
                self.channel.event('feedback_done', system=system, error=str(exc))
        threading.Thread(target=worker, daemon=True, name='retro-recomp-feedback').start()
        return {}

    # --- a machine's long task --------------------------------------------------------------------------------------------
    def op_option_action(self, system, name):
        """The button of an option of kind 'action' (the ScummVM pack): run off the requests' thread; what it is doing comes
        as `option_action` events (a string key and its values), then its end (`done` with the result's key, or `failed`)."""
        from .systems import get_profile
        profile = get_profile(system)
        key = next(key for key in profile.option_keys if key.kind == 'action' and key.name == name)
        running = getattr(self, 'option_running', set())
        self.option_running = running
        if name in running or self.converting:
            return {'started': False}
        running.add(name)

        def say(phase, text_key, values=None, error=None, error_log=None):
            self.channel.event('option_action', name=name, phase=phase, key=text_key, values=values or {}, error=error)
            if error:
                self.log(error_log or error)
            elif text_key:
                self.log_tr(text_key, **(values or {}))

        def worker():
            from .core import outside_conversions
            say('working', key.label + '_working')
            try:
                with outside_conversions():     # the window's own work: a batch's Pause and Stop leave it alone (R3)
                    result = profile.run_option_action(name, lambda text_key, **values: say('working', text_key, values))
                say('done', result)
            except Exception as exc:          # the page says what stopped it: never a worker that ends in silence
                say('failed', None, error=log_text(str(exc) or type(exc).__name__, self.language),
                        error_log=log_text(english_of(exc), 'en'))
            finally:
                running.discard(name)
        threading.Thread(target=worker, daemon=True, name='retro-recomp-action').start()
        return {'started': True}

    # --- the pads' light --------------------------------------------------------------------------------------------------
    def op_pad_light(self, choice, output):
        """Every console folder of the games keeps the new pad light (as the language is kept); the preference is saved with
        the page."""
        from pathlib import Path
        from .batch import system_output
        from .paths import PAD_LIGHTS, save_game_pad_light
        if choice not in PAD_LIGHTS:
            raise ValueError(f'unknown pad light: {choice}')
        root = Path(output).expanduser()
        for profile in PROFILES:
            folder = system_output(root, profile.id)
            if folder.is_dir():
                try:
                    save_game_pad_light(folder, choice)
                except OSError:
                    pass        # a folder that cannot be written keeps its choice
        controller = getattr(self, 'pad_controller', None)     # the front-end's pads take it at once (ui_bridge_front_end)
        if controller is not None:
            try:
                controller.light(choice)
            except OSError:
                pass
        return {}

    # --- the clipboard ----------------------------------------------------------------------------------------------------


def _apply_cap(gb):
    from . import object_store
    try:
        object_store.apply_cap(gb)
    except Exception as error:          # the cache keeps its size until the next change
        from .game_logs import swallowed
        swallowed('cache size', error)


def _projects_figures(projects):
    removable = [project for project in projects if not project.in_use]
    kept = [project for project in projects if project.in_use]
    return {'phase': 'measured', 'removable': len(removable), 'removable_size': sum(project.size for project in removable),
            'kept': len(kept), 'kept_size': sum(project.size for project in kept)}
