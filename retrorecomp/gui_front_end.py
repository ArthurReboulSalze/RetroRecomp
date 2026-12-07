"""The window's Front-end mode: the compiled games as a wall of box art (front_end_view.py), in place of the queue or
Compiled Games, and back. Also the one launch of a compiled game shared by both views, which remembers when it was
played (front_end.Memory)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class FrontEndMixin:
    """The Front-end switch, its view and the shared launch of a compiled game."""

    def front_end_button_create(self, centre, toolbar=None):
        """The Front-end button, in `centre` (the middle of the bar), and the Full screen one, made in `toolbar` and
        placed by enter_front_end left of Knowledge. Both show only their picture (their hints carry the names) in the
        accent style."""
        button = ttk.Button(centre, text=self.tr('front_end'), command=self.toggle_front_end,
                            style='Centre.Feature.Toolbar.TButton')
        self.decorate_button(button, 'front_end', accent=True, feature=True)
        button.configure(compound='image')
        self.hint(button, 'tip_front_end', 'front_end')
        self.front_end_button = button
        # Full screen: shown while the front-end is open (Arthur, 17 Nov 2026: the Front-end button opens it in the
        # window, this button goes full screen), left of Discord (28 Nov; it was left of Knowledge since 19 Nov). Its picture is arrows out to the corners,
        # and arrows in while the front-end already fills the screen.
        screen = ttk.Button(toolbar if toolbar is not None else centre, text=self.tr('front_end_fullscreen'),
                            style='Feature.Toolbar.TButton',
                            command=lambda: self.set_front_end_fullscreen(not self.front_end_fullscreen))
        self.front_end_screen_button = screen
        self.front_end_screen_picture()
        self.hint(screen, 'tip_front_end_fullscreen',
                  lambda: 'front_end_window' if self.front_end_fullscreen else 'front_end_fullscreen')
        return button

    def front_end_screen_picture(self):
        """The Full screen button's picture, text and (through its hint) name for the state it is in."""
        screen = self.front_end_screen_button
        out = not getattr(self, 'front_end_fullscreen', False)
        self.decorate_button(screen, 'fullscreen_enter' if out else 'fullscreen_exit', accent=True)
        screen.configure(compound='image', text=self.tr('front_end_fullscreen' if out else 'front_end_window'))

    def front_end_localize(self):
        """A new interface language: the button, and the front-end's fonts (Chinese and Japanese have their own) and
        texts when it exists."""
        self.front_end_button.configure(text=self.tr('front_end'))
        self.front_end_screen_picture()
        view = getattr(self, 'front_end_view', None)
        if view is not None:
            view.relocalize()

    def front_end_start_options(self, parent, checkbox):
        """Options › Common: « Start in Front-end mode », then « …in full screen » below it, greyed while the first
        is off (it only counts with the first)."""
        first = checkbox(parent, 'start_front_end', self.start_front_end, 'tip_start_front_end')
        second = ttk.Checkbutton(parent, text=self.tr('start_front_end_fullscreen'),
                                 variable=self.start_front_end_fullscreen)
        second.pack(anchor='w', padx=(24, 0), pady=(0, 8))
        self.hint(second, 'tip_start_front_end_fullscreen')
        def follow(*unused):
            if second.winfo_exists():
                second.state(['!disabled'] if self.start_front_end.get() else ['disabled'])
        first.configure(command=follow)
        follow()
        self.start_front_end_controls = (first, second)
        return first, second

    def front_end_menu_row(self, parent):
        """Options › Common: the actions menu's style, « Wheel » or « Whole list ». It applies the next time the menu
        opens: no restart."""
        row = ttk.Frame(parent)
        row.pack(anchor='w', pady=(0, 8))
        ttk.Label(row, text=self.tr('front_end_menu_style'), wraplength=260, justify='left').pack(anchor='w', pady=(0, 4))
        names = {style: self.tr('front_end_menu_' + style) for style in ('wheel', 'list')}
        shown = tk.StringVar(value=names.get(self.front_end_menu.get(), names['wheel']))
        from .gui_options import fit_combobox
        box = fit_combobox(ttk.Combobox(row, textvariable=shown, values=list(names.values()), width=18, state='readonly'))
        box.pack(anchor='w')
        self.wheel_guard(box)
        box.bind('<<ComboboxSelected>>', lambda _event: self.front_end_menu.set(
            next(style for style, text in names.items() if text == shown.get())))
        self.option_controls.append((box, 'readonly'))
        self.hint(box, 'tip_front_end_menu_style')
        self.front_end_menu_control = box
        return box

    def pad_light_row(self, parent):
        """Options › Common: « Pad light » (HOST_KIT D61), Dim orange, Off or Leave as it is. Applied at once to the pads the
        front-end and the converted-games list hold, and copied into every console folder's settings file, where F2 › Options
        changes it too."""
        from .paths import PAD_LIGHTS
        row = ttk.Frame(parent)
        row.pack(anchor='w', pady=(0, 8))
        ttk.Label(row, text=self.tr('pad_light'), wraplength=260, justify='left').pack(anchor='w', pady=(0, 4))
        names = {choice: self.tr('pad_light_' + choice) for choice in PAD_LIGHTS}
        shown = tk.StringVar(value=names.get(self.pad_light.get(), names['orange']))
        from .gui_options import fit_combobox
        box = fit_combobox(ttk.Combobox(row, textvariable=shown, values=list(names.values()), width=18, state='readonly'))
        box.pack(anchor='w')
        self.wheel_guard(box)
        box.bind('<<ComboboxSelected>>', lambda _event: self.change_pad_light(
            next(choice for choice, text in names.items() if text == shown.get())))
        self.option_controls.append((box, 'readonly'))
        self.hint(box, 'tip_pad_light')
        self.pad_light_control = box
        return box

    def change_pad_light(self, choice):
        """The pads open now take it, and every console folder of the games keeps it (as the language is kept)."""
        self.pad_light.set(choice)
        for view in (getattr(self, 'front_end_view', None), getattr(self, 'compiled_view', None)):
            controller = getattr(view, 'controller', None)
            if controller is not None:
                controller.light(choice)
        from pathlib import Path
        from .batch import system_output
        from .gui_common import PROFILES
        from .paths import save_game_pad_light
        try:
            output = Path(self.output.get()).expanduser()
            for profile in PROFILES:
                folder = system_output(output, profile.id)
                if folder.is_dir():
                    save_game_pad_light(folder, choice)
        except (OSError, ValueError, tk.TclError):
            pass        # a folder that cannot be written keeps its choice; the front-end's pads have the new one

    def played_memory(self):
        if getattr(self, 'front_end_memory', None) is None:
            from .front_end import Memory
            self.front_end_memory = Memory()
        return self.front_end_memory

    def ensure_compiled_view(self):
        if self.compiled_view is None:
            from .compiled_games_view import CompiledGamesView
            self.compiled_view = CompiledGamesView(self, self.body)
        return self.compiled_view

    def launch_compiled_game(self, game):
        """Play a compiled game (from Compiled Games or the front-end): one game at a time; its date is remembered."""
        if self.ensure_compiled_view().launch(game):
            self.played_memory().mark_played(game)
            return True
        return False

    # ---- Custom settings per game (game_profiles.py, docs/HOST_KIT.md D36): the right-click entries of both views
    def custom_settings_hint(self, game):
        """Why the entries are greyed, as a catalogue key (the export predates profiles, or its console has none), or None."""
        from . import game_profiles
        if game_profiles.supported(game):
            return None
        return 'custom_settings_old_hint' if game_profiles.offered(game) else 'custom_settings_not_offered'

    def custom_settings_on(self, game):
        """The line shows ticked: ticked, supported, and its profile is there."""
        from . import game_profiles
        return game_profiles.active(game)

    def custom_settings_profile(self, game):
        """« Reset custom settings » is offered: the game has a profile (ticked or not)."""
        from . import game_profiles
        return game_profiles.supported(game) and game_profiles.has_profile(game.executable)

    def game_running(self, game):
        """The converter started this game and it still runs (a game opened some other way is not known)."""
        view = getattr(self, 'compiled_view', None)
        if view is not None and view.is_running(game):
            return True
        process, key = getattr(self, 'queue_game', None) or (None, None)
        return bool(process is not None and process.poll() is None and key == game.key)

    def toggle_custom_settings(self, game):
        """Tick the line (the first time, the machine's settings are copied into the game's profile), or untick it: the
        profile stays, and ticking again uses it as it was. True when the line is ticked afterwards."""
        from tkinter import messagebox
        from . import game_profiles
        from .paths import APP_NAME
        if not game_profiles.supported(game):
            return False
        if game_profiles.active(game):
            game_profiles.untick(game, self.compiled_inventory)
            return False
        try:
            game_profiles.tick(game, self.compiled_inventory)
        except OSError:
            messagebox.showerror(APP_NAME, self.tr('custom_settings_failed'), parent=self.app)
            return False
        return True

    def reset_custom_settings(self, game):
        """« Reset custom settings », after the view's confirmation: the profile is made again from the machine's settings.
        Refused with a short message while the converter's own start of this game still runs (it may be writing the
        profile). True when it was reset."""
        from tkinter import messagebox
        from . import game_profiles
        from .paths import APP_NAME
        if not self.custom_settings_profile(game):
            return False
        if self.game_running(game):
            messagebox.showinfo(APP_NAME, self.tr('custom_settings_running'), parent=self.app)
            return False
        try:
            game_profiles.create_profile(game, replace=True)
        except OSError:
            messagebox.showerror(APP_NAME, self.tr('custom_settings_failed'), parent=self.app)
            return False
        return True

    def game_environment(self, game):
        """The environment of a game this window starts (compiled_games_view.launch, the queue's Play): the profile's name
        when the line is ticked and the profile exists. Multiplayer never comes here (retrorecomp/netplay)."""
        from . import device_settings, game_profiles
        device_settings.share_devices(game.executable)         # a wheel set up on another console, before the game reads its settings
        return game_profiles.launch_environment(game)

    def game_environment_for(self, executable):
        """The same for a game known only by its executable (the queue's Play): a game not in the library has no profile."""
        import os
        game = self.compiled_inventory.games.get(os.path.normcase(os.path.abspath(executable)))
        if game is None:
            from . import game_profiles
            environment = dict(os.environ)
            environment.pop(game_profiles.ENV, None)
            return environment
        return self.game_environment(game)

    def toggle_front_end(self):
        if getattr(self, 'front_end_visible', False):
            self.leave_front_end()
        else:
            self.enter_front_end()

    def enter_front_end(self, fullscreen=False):
        if self.options_panel is not None and self.options_panel.winfo_exists():
            self.close_options()
            if self.options_panel is not None:
                return
        # The queue's widgets come back first, so the front-end hides one known layout and restores it on leaving.
        self.front_end_after = 'collection' if self.collection_visible else 'queue'
        if self.collection_visible:
            self.toggle_compiled_games()
        if getattr(self, 'front_end_view', None) is None:
            from .front_end_view import FrontEndView
            self.front_end_view = FrontEndView(self, self.body)
        for widget in self.compiler_widgets:
            widget.grid_remove()
        self.queue_actions_show(False)
        self.count_label.pack_forget()
        self.body.rowconfigure(1, weight=1, minsize=100)
        self.body.rowconfigure(7, weight=0, minsize=0)
        self.front_end_view.grid(row=1, column=0, rowspan=7, sticky='nsew')
        self.front_end_visible = True
        self.front_end_button.state(['pressed'])
        self.front_end_screen_button.pack(side='right', padx=(0, 8), after=self.discord_button)
        self.front_end_view.show()
        self.app.after(60, self.front_end_view.take_focus)
        # The Front-end button opens it in the window; the Full screen button, X or F11 go full screen, and the start-up
        # option can open it there directly (Arthur, 17 Nov 2026).
        if fullscreen:
            self.set_front_end_fullscreen(True)
        self.queue_background(self.body)

    def leave_front_end(self, then=None):
        """Back to the view the front-end was opened from (or `then`: 'queue' or 'collection')."""
        if not getattr(self, 'front_end_visible', False):
            return
        if getattr(self, 'front_end_fullscreen', False):
            self.set_front_end_fullscreen(False)
        self.front_end_view.grid_remove()
        self.front_end_view.close_controller()
        self.front_end_visible = False
        self.front_end_button.state(['!pressed'])
        self.front_end_screen_button.pack_forget()
        self.body.rowconfigure(1, weight=4, minsize=100)
        self.body.rowconfigure(7, weight=2, minsize=52)
        for widget in self.compiler_widgets:
            widget.grid()
        self.queue_actions_show(True)
        self.place_count_label()
        if (then or self.front_end_after) == 'collection':
            self.toggle_compiled_games()
        self.queue_background(self.body)

    def set_front_end_fullscreen(self, on):
        """Full screen: the whole screen for the wall, without the window's header, toolbar and status line (X, F11
        or the strip's corner button go back to the window; leaving the front-end leaves it too)."""
        self.front_end_fullscreen = bool(on)
        self.front_end_screen_picture()
        footer = self.status_dot.master
        if on:
            self.header.pack_forget()
            self.header_stripe.pack_forget()
            self.toolbar.grid_remove()
            footer.grid_remove()
        else:
            self.header.pack(fill='x', before=self.body)
            self.header_stripe.pack(fill='x', before=self.body)
            self.toolbar.grid()
            footer.grid()
        try:
            self.app.attributes('-fullscreen', bool(on))
        except tk.TclError:
            pass
        if getattr(self, 'front_end_view', None) is not None:
            self.front_end_view.apply_scale()
            # Twice: Windows settles the full-screen switch a moment later and may move the focus again.
            for delay in (60, 400):
                self.app.after(delay, self.front_end_view.take_focus)
