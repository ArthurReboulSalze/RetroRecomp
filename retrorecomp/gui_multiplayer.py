"""The window's Multiplayer button and its window (multiplayer_view.py): host or join a room on the local network. One window
at a time; closing the converter with a room open asks first, as closing that window does."""
from __future__ import annotations


class MultiplayerMixin:
    """The toolbar button, the window's one instance, and the converter's closing."""

    multiplayer_window = None
    multiplayer_auto_ready = False      # a guest's « Ready automatically » (Retro-Recomp.json, multiplayer_auto_ready)
    nearby = None                       # « Visible » (multiplayer_nearby.NearbyService), off at every start
    nearby_friends: tuple = ()          # addresses added by hand on the Nearby page (Retro-Recomp.json, nearby_friends)
    online_blocked: tuple = ()          # tags of the accounts the host blocked on the online list (Retro-Recomp.json)
    nearby_badge = None

    def remember_multiplayer(self, auto_ready):
        """The window's « Ready automatically », saved at once with the other preferences."""
        self.multiplayer_auto_ready = bool(auto_ready)
        import tkinter as tk
        from .paths import save_preferences
        try:
            save_preferences(self.preferences())
        except (OSError, ValueError, tk.TclError):
            pass

    def multiplayer_button_create(self, toolbar):
        button = self.icon_button(toolbar, 'mp_title', 'tip_multiplayer', self.show_multiplayer, 'players', managed=False,
                                  accent=True)
        # a bit larger, in the middle of the bar beside Front-end (Arthur, 20 Nov 2026)
        button.configure(style='Centre.Feature.Toolbar.TButton')
        self.decorate_button(button, 'players', accent=True, feature=True)
        button.configure(compound='image')
        self.multiplayer_button = button
        return button

    def visible_switch_create(self, toolbar):
        """« Visible », a toggle right of the Multiplayer button (M1; the place agreed with the interface specialist, 6 Dec 2026), and
        the gold count of the PCs nearby on that button while it is on."""
        import tkinter as tk
        from .gui_toggle import Toggle
        from .multiplayer_nearby import NearbyService
        from .tooltips import Tooltip
        self.nearby = NearbyService(self)
        self.nearby.on_count = self.nearby_count_changed
        self.visible_var = tk.BooleanVar(value=False)
        # A small toggle in the window's own look (Arthur, 6 Dec 2026, sheet 01 C), where the plain check box stood; upright, as
        # high as the Multiplayer button, a picture and no word beside it (7 Dec 2026): its hint says what it does.
        height = self.multiplayer_button.winfo_reqheight() if getattr(self, 'multiplayer_button', None) else None
        switch = Toggle(toolbar, self.tr('mp_visible'), self.visible_var, command=self.visible_toggled, picture='visible',
                        height=height)
        self.visible_switch = switch
        self.tooltips.append(Tooltip(switch, lambda: self.tr('tip_visible')))
        return switch

    def visible_toggled(self):
        from tkinter import messagebox
        if self.visible_var.get():
            if not self.nearby.start():
                self.visible_var.set(False)
                messagebox.showinfo(self.tr('mp_visible'), self.tr('mp_visible_failed'), parent=self.app)
        else:
            self.nearby.stop()

    def nearby_count_changed(self, count):
        """The badge on the Multiplayer button: the number of PCs nearby, gone at 0; a click opens the Nearby page."""
        import tkinter as tk
        from .themes import PALETTE
        badge = self.nearby_badge
        if count <= 0:
            if badge is not None:
                badge.place_forget()
            return
        if badge is None:
            badge = self.nearby_badge = tk.Label(self.multiplayer_button, bg=PALETTE['gold'], fg=PALETTE['gold_text'],
                                                 font=(self.ui_font, 8, 'bold'), padx=3, pady=0, cursor='hand2')
            badge.bind('<Button-1>', lambda event: self.show_nearby())
        badge.configure(text=str(min(count, 99)))
        badge.place(relx=1.0, rely=0.0, x=-2, y=2, anchor='ne')      # inside the rounded corner (interface specialist)

    def show_nearby(self):
        window = self.show_multiplayer()
        if window.role is None:
            window.mode.set('local')
            window.nearby_open()

    def remember_nearby_friends(self, friends):
        """The addresses added by hand on the Nearby page (Tailscale carries no broadcast), saved at once."""
        import tkinter as tk
        from .paths import save_preferences
        self.nearby_friends = tuple(friends)
        try:
            save_preferences(self.preferences())
        except (OSError, ValueError, tk.TclError):
            pass

    def remember_online_blocked(self, tags):
        """The online list's block list (per-host tags, no account id or name), saved at once."""
        import tkinter as tk
        from .paths import save_preferences
        self.online_blocked = tuple(tags)
        try:
            save_preferences(self.preferences())
        except (OSError, ValueError, tk.TclError):
            pass

    def multiplayer_signing_out(self):
        """Before the account's token goes (gui_account.sign_out, on its worker thread): the room published on the online
        list is withdrawn with it (2 s at most). The callable is taken on Tk's thread; None when nothing is published."""
        window = self.multiplayer_window
        service = getattr(window, 'online', None) if window is not None else None
        return service.sign_out if service is not None else None

    def multiplayer_name(self):
        """The nickname a room starts with: the retro-recomp.com pseudonym when signed in, else empty."""
        player = getattr(self, 'player', None) or {}
        profile = player.get('profile') or {}
        account = player.get('account') or {}
        return str(profile.get('pseudonym') or account.get('pseudonym') or '')[:16]

    def show_multiplayer(self, pick=None):
        """Open the window (or bring it forward). `pick`: a compiled game chosen before, from Compiled Games."""
        window = self.multiplayer_window
        if window is not None and not window.closing and window.window.winfo_exists():
            window.window.deiconify()
            window.window.lift()
            window.window.focus_set()
            return window
        from .multiplayer_view import MultiplayerWindow
        from .netplay.lobby_check import LocalLibrary
        self.multiplayer_window = MultiplayerWindow(self, LocalLibrary(self.compiled_inventory),
                                                    name=self.multiplayer_name(), pick=pick)
        return self.multiplayer_window

    def multiplayer_may_close(self):
        """The converter is closing: a room open asks first (leaving ends a match for this player). False: stay open.
        « Visible » stops with the converter."""
        closing = self.multiplayer_room_may_close()
        if closing and self.nearby is not None:
            self.nearby.stop()
        return closing

    def multiplayer_room_may_close(self):
        window = self.multiplayer_window
        if window is None or window.closing:
            return True
        try:
            if not window.window.winfo_exists():
                return True
        except Exception:
            return True
        return window.ask_close(app_closing=True)       # the question names the converter closing, not the room alone
