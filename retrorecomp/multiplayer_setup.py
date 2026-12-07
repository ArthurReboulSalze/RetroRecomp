"""The Multiplayer window's first pages (multiplayer_view.py): where to play (Local or Internet, with the
Internet warnings), the host's form (game, controls, address, port, public address) and the guest's (the invitation or
the address and code). A mixin of `MultiplayerWindow`. Interface module: no game reads it."""

from __future__ import annotations

import sys
import threading
import tkinter as tk
from tkinter import ttk

from .themes import PALETTE as COLORS
from . import tk_later
from .ui_fonts import scaled
from .multiplayer_common import (INTROS, SHARINGS, LINK, ADDRESSES_S, ADAPTER_KINDS, KEY_ERRORS, CARD, DEEP, BG, WARN,
                                 open_firewall_settings, handheld)


class MultiplayerSetup:
    """The entry, host and join pages of `MultiplayerWindow`."""

    # ---- entry: where, then host or join ----

    def build_entry(self):
        page = self.page('entry')
        tk.Label(page, text=self.tr('mp_title'), bg=BG, fg=COLORS['text'], font=(self.font, 18, 'bold')).pack(anchor='w')
        # One sentence for each mode (Arthur, 20 Nov 2026: Internet had none); the label keeps the height of the longer one,
        # so the page does not move when the mode changes.
        self.intro = self.label(page, 'mp_intro', muted=True, wrap=840)
        self.intro.configure(anchor='nw')
        self.intro.pack(anchor='w', fill='x', pady=(4, 0))
        self.intro.configure(height=max(self.text_lines(self.intro, self.tr(key)) for key in INTROS.values()))
        where = tk.Frame(page, bg=BG)
        where.pack(fill='x', pady=(14, 0))
        self.where_row = where
        self.label(where, 'mp_where', muted=True).pack(side='left', padx=(0, 12))
        track = ttk.Frame(where, style='MpDeepBg.TFrame', padding=3)
        track.pack(side='left')
        self.mode_buttons = {}
        for mode, icon in (('local', 'home'), ('internet', 'globe')):
            button = ttk.Radiobutton(track, text=self.tr('mp_mode_' + mode), value=mode, variable=self.mode,
                                     style='MpSeg.TRadiobutton', compound='left')
            button.pack(side='left')
            self.mode_buttons[mode] = button
        if not self.internet_ready:
            self.mode_buttons['internet'].state(['disabled'])
            self.label(where, 'mp_internet_soon', muted=True, size=9).pack(side='left', padx=(12, 0))
        # the three warnings, confirmed before Internet is on (Arthur, 19 Nov 2026)
        warn = self.warn_card = ttk.Frame(page, style='MpWarn.TFrame', padding=16)
        tk.Label(warn, text=self.tr('mp_warn_title'), bg=WARN, fg=COLORS['gold_hover'], font=(self.font, 11, 'bold')).pack(
            anchor='w')
        for key in ('mp_warn_address', 'mp_warn_port', 'mp_warn_trust'):
            line = tk.Frame(warn, bg=WARN)
            line.pack(fill='x', pady=(6, 0))
            tk.Label(line, image=self.picture('icon', 'shield', COLORS['gold_hover'], WARN, 14), bg=WARN).pack(
                side='left', anchor='n', pady=(2, 0))
            self.label(line, key, bg=WARN, wrap=780).pack(side='left', padx=(8, 0))
        actions = tk.Frame(warn, bg=WARN)
        actions.pack(fill='x', pady=(12, 0))
        self.warn_ok = ttk.Button(actions, text=self.tr('mp_warn_ok'), style='MpGoldWarn.TButton', command=self.confirm_internet)
        self.warn_ok.pack(side='left')
        ttk.Button(actions, text=self.tr('mp_warn_stay'), style='MpGhostWarn.TButton',
                   command=lambda: self.mode.set('local')).pack(side='left', padx=(8, 0))
        # host, join, or the PCs nearby with « Visible » on (M1, Arthur, 6 Dec 2026: a page beside Host and Join)
        cards = self.choice_cards = tk.Frame(page, bg=BG)
        cards.pack(fill='x', pady=(16, 0))
        self.choice_buttons = []
        choices = (('mp_host_card', 'mp_host_card_note', 'mp_host', 'home', lambda: self.show('host')),
                   ('mp_join_card', 'mp_join_card_note', 'mp_join', 'globe', lambda: self.show('join')),
                   ('mp_nearby_card', 'mp_nearby_card_short', 'mp_nearby_open', 'nearby', self.nearby_open),
                   ('mp_online_card', 'mp_online_card_short', 'mp_online_open', 'globe', self.online_open))
        for column, (title, note, button, icon, command) in enumerate(choices):
            cards.columnconfigure(column, weight=1, uniform='choice')
            card = self.card(cards, padding=20)
            card.grid(row=0, column=column, sticky='nsew', padx=(0, 10) if column < len(choices) - 1 else 0)
            tk.Label(card, image=self.picture('icon', icon, COLORS['gold_hover'], CARD, 34), bg=CARD).pack(anchor='w')
            heading = self.label(card, title, size=14, bold=True, bg=CARD, wrap=200)
            heading.pack(anchor='w', pady=(10, 4))
            line = self.label(card, note, muted=True, bg=CARD, wrap=200)
            line.pack(anchor='w')
            # the four cells share the window's width: their title and line wrap at the cell's own width, never cut off
            card.bind('<Configure>', lambda event, labels=(heading, line): [
                label.configure(wraplength=max(1, event.width - 2 * scaled(event.widget, 20))) for label in labels], add='+')
            bar = tk.Frame(card, bg=CARD)
            bar.pack(anchor='w', pady=(14, 0))
            action = ttk.Button(bar, text=self.tr(button), style='MpGold.TButton', command=command)
            action.grid(row=0, column=0, sticky='ew')
            self.choice_buttons.append(action)
        self.nearby_button = self.choice_buttons[2]
        # « Online games »: Browse, and Create beside it (Arthur, 7 Dec 2026): a room opened from here is published to the
        # list as soon as it can be. Internet only: in Local both are greyed, with a short hint (Local players use Nearby).
        browse = self.choice_buttons[3]
        bar = browse.master
        create = ttk.Button(bar, text=self.tr('mp_online_create'), style='MpSoft.TButton', command=self.online_create)
        # the same size as Browse (one uniform column width); side by side while the cell holds both, else under it
        bar.columnconfigure(0, uniform='online')
        bar.columnconfigure(1, uniform='online')
        browse.grid_configure(padx=(0, 4))     # the gap split between the two: both keep the column's width
        create.grid(row=0, column=1, sticky='ew', padx=(4, 0))
        self.choice_buttons.append(create)
        self.online_buttons = (browse, create)

        def place_create(event, bar=bar, browse=browse, create=create):
            room = event.width - 2 * scaled(event.widget, 20)
            pair = 2 * max(browse.winfo_reqwidth(), create.winfo_reqwidth()) + scaled(event.widget, 8)
            stacked = pair > room
            if stacked != getattr(bar, 'stacked', None):
                bar.stacked = stacked
                browse.grid_configure(padx=0 if stacked else (0, 4))
                create.grid_configure(row=1 if stacked else 0, column=0 if stacked else 1,
                                      padx=0 if stacked else (4, 0), pady=(6, 0) if stacked else 0)
                bar.columnconfigure(1, uniform='' if stacked else 'online')
        bar.master.bind('<Configure>', place_create, add='+')
        from .tooltips import Tooltip
        self.online_hints = [Tooltip(widget, lambda: self.tr('mp_internet_only') if self.mode.get() != 'internet' else '')
                             for widget in self.online_buttons]
        row = self.bottom(page)
        ttk.Button(row, text=self.tr('mp_close'), style='MpGhostBg.TButton', command=self.ask_close).pack(side='right')
        self.mode_changed()

    def mode_changed(self):
        """Local or Internet on the first page: Internet shows the warnings until they are confirmed."""
        internet = self.mode.get() == 'internet'
        if internet and not self.internet_ready:
            self.mode.set('local')
            return
        asking = internet and not self.internet_ok()
        if asking:
            self.warn_card.pack(fill='x', pady=(14, 0), after=self.where_row)
        else:
            self.warn_card.pack_forget()
        for button in self.choice_buttons:
            button.state(['disabled'] if asking else ['!disabled'])
        if internet:                            # the PCs nearby are on the local network only
            self.nearby_button.state(['disabled'])
        else:                                   # and the online list is for Internet rooms only
            for button in self.online_buttons:
                button.state(['disabled'])
            self.publish_wanted = False
        self.intro.configure(text=self.tr(INTROS['internet' if internet else 'local']))
        icons = {'local': 'home', 'internet': 'globe'}
        for mode, button in self.mode_buttons.items():
            chosen = mode == self.mode.get()
            button.configure(image=self.picture('icon', icons[mode], COLORS['gold_text'] if chosen else COLORS['muted'],
                                                COLORS['gold'] if chosen else DEEP, 14))
        if hasattr(self, 'host_form'):
            self.draw_host_form()
            self.draw_join_form()
        self.draw_chips()
        self.repaint()

    def internet_ok(self) -> bool:
        """Internet may go on: its three warnings were confirmed in this window, or Options › « Internet warning » is off
        (read now, so a change in Options counts at the next click, the window open or not)."""
        warning = getattr(self.app, 'internet_warning', None)
        off = warning is not None and not (warning.get() if hasattr(warning, 'get') else warning)
        return self.internet_confirmed or off

    def confirm_internet(self):
        self.internet_confirmed = True
        self.mode_changed()

    # ---- host setup ----

    def build_host(self):
        page = self.page('host')
        self.head(page, 'mp_host_title')
        card = self.card(page, padding=18)
        card.pack(fill='x', pady=(14, 0))
        form = self.host_form = tk.Frame(card, bg=CARD)
        form.pack(fill='x')
        form.columnconfigure(1, weight=1)

        def row(number, key, widget, sticky='ew'):
            label = self.label(form, key, bg=CARD, muted=True)
            label.grid(row=number, column=0, sticky='w', padx=(0, 14), pady=5)
            widget.grid(row=number, column=1, sticky=sticky, pady=5)
            return label, widget

        # the console first, then its games (Arthur, 19 Nov 2026: « on est censé pouvoir choisir la console »)
        self.console_choice = tk.StringVar(value=self.tr('mp_games_loading'))
        _label, self.console_box = row(0, 'mp_console', ttk.Combobox(form, textvariable=self.console_choice, state='readonly'))
        self.game_choice = tk.StringVar(value='')
        _label, self.game_box = row(1, 'mp_game', ttk.Combobox(form, textvariable=self.game_choice, state='readonly'))
        self.console_box.bind('<<ComboboxSelected>>', lambda event: (self.fill_games(
            self.game_box, self.game_choice, self.system_of(self.console_choice)), self.draw_host_sharing()))
        self.sharing = tk.StringVar(value='per_player')
        modes = tk.Frame(form, bg=CARD)
        self.sharing_buttons, self.sharing_note = self.sharing_choice(modes, self.sharing)
        row(2, 'mp_sharing', modes)
        row(3, 'mp_name', self.deep_entry(form, self.name, width=24, hint=self.tr('mp_default_host')), sticky='w')
        self.address = tk.StringVar()
        self.address_row = row(4, 'mp_address', ttk.Combobox(form, textvariable=self.address, state='readonly'))
        self.address_box = self.address_row[1]
        self.address_automatic = True       # until the player chooses one: a better network that appears is taken
        self.address_box.bind('<<ComboboxSelected>>', lambda event: setattr(self, 'address_automatic', False))
        self.port = tk.StringVar(value='')
        from .netplay import invitation
        row(5, 'mp_port', self.deep_entry(form, self.port, width=8, mono=True, hint=str(invitation.DEFAULT_PORT)), sticky='w')
        # an Internet room's public address: found by itself when the room opens; typing it is a fallback, folded (Arthur,
        # 19 Nov 2026: nobody understood whether the field was needed)
        self.typed_public = tk.StringVar()
        public = tk.Frame(form, bg=CARD)
        self.label(public, 'mp_public_auto', bg=CARD, wrap=560).pack(anchor='w')
        self.public_fold = self.fold(public, 'mp_public_type', self.toggle_public)
        self.public_fold.pack(anchor='w', pady=(4, 0))
        self.public_field = self.deep_entry(public, self.typed_public, width=24, mono=True, hint='203.0.113.7')
        self.public_open = False
        self.public_row = row(6, 'mp_public_address', public, sticky='w')
        self.host_status = self.label(page, text='', muted=True, wrap=840)
        self.host_status.pack(anchor='w', pady=(12, 0))
        bar = self.bottom(page)
        ttk.Button(bar, text=self.tr('mp_back'), style='MpGhostBg.TButton', command=lambda: self.show('entry')).pack(side='left')
        self.open_button = ttk.Button(bar, text=self.tr('mp_open_room'), style='MpGoldBg.TButton', command=self.open_room)
        self.open_button.pack(side='right')
        self.port.set(str(invitation.DEFAULT_PORT))
        self.draw_host_form()

    def draw_host_form(self):
        """The Internet room's own row: its public address is found when the room opens; an address typed by hand (in the
        fold) is taken instead."""
        label, widget = self.public_row
        if self.mode.get() == 'internet':
            label.grid()
            widget.grid()
        else:
            label.grid_remove()
            widget.grid_remove()

    def sharing_choice(self, parent, variable, command=None, wrap=430):
        """The three control modes as radio buttons, and the note a handheld shows under them (greyed « One controller per
        player »: Arthur, 19 Nov 2026). `wrap`: the notes' width (the room's narrow game cell gives its own)."""
        buttons = {}
        for mode in SHARINGS:
            buttons[mode] = ttk.Radiobutton(parent, text=self.tr('mp_sharing_' + mode), value=mode, variable=variable,
                                            style='MpCard.TRadiobutton', command=command)
            buttons[mode].pack(anchor='w')
            if mode != 'per_player':        # what Everyone and Turns mean, in one line each (Arthur, 20 Nov 2026)
                self.label(parent, f'mp_sharing_{mode}_help', muted=True, size=8, bg=CARD, wrap=wrap).pack(
                    anchor='w', padx=(22, 0))
        note = self.label(parent, 'mp_sharing_handheld', muted=True, size=9, bg=CARD, wrap=wrap)
        # a handheld with a link cable: « One controller per player » plays through it, said in a line under it
        note.link_help = self.label(parent, 'mp_sharing_link_help', muted=True, size=8, bg=CARD, wrap=wrap)
        return buttons, note

    def draw_sharing_choice(self, buttons, note, variable, machine, usable=True):
        """The same three modes on every machine (Arthur, 20 Nov 2026). On a handheld with a link cable (GB, GG, GBA)
        « One controller per player » keeps its name and value and says under it that it plays through the link cable: the
        room plays it as the cable (seat_map.effective). A handheld without a cable greys it and says why (a choice of it
        moves to « Everyone »: returns True then)."""
        shared, link = handheld(machine)
        greyed = shared and not link
        if variable.get() == LINK:          # a room opened by a release that offered the cable as a fourth mode
            variable.set('per_player')
        for mode, button in buttons.items():
            button.state(['disabled'] if not usable or (greyed and mode == 'per_player') else ['!disabled'])
        if greyed:
            note.pack(anchor='w', padx=(22, 0), after=buttons['per_player'])
        else:
            note.pack_forget()
        if link:
            note.link_help.pack(anchor='w', padx=(22, 0), after=buttons['per_player'])
        else:
            note.link_help.pack_forget()
        if greyed and variable.get() == 'per_player':
            variable.set('everyone')
            return True
        return False

    def draw_host_sharing(self):
        self.draw_sharing_choice(self.sharing_buttons, self.sharing_note, self.sharing, self.system_of(self.console_choice))

    def toggle_public(self):
        self.public_open = not self.public_open
        self.fold_state(self.public_fold, self.public_open)
        if self.public_open:
            self.public_field.pack(anchor='w', pady=(6, 0))
        else:
            self.public_field.pack_forget()

    def load_games(self):
        """The host's games and this PC's addresses, read on a thread (reports, a host name lookup); `poll` shows them."""
        def work():
            try:
                games = self.library.hostable()
            except Exception:                   # a library this PC cannot read: no game to offer, said on the page
                games = []
            self.found = (games, self.read_addresses())     # taken by `poll` on Tk's thread (Tk is never called from here)
        self.found = None
        threading.Thread(target=work, name='multiplayer-games', daemon=True).start()

    def read_addresses(self):
        """This PC's addresses (`adapters.LocalAddress`, or plain text from a test), on a thread."""
        try:
            if self.addresses is not None:
                return list(self.addresses())
            from .netplay.lan_transport import local_networks
            return local_networks()
        except OSError:
            return []

    def refresh_addresses(self):
        """While the host's page waits for its room: the addresses again, so a hotspot started or joined meanwhile is listed
        without closing the window. One reading at a time, on a thread."""
        if self.current != 'host' or self.role is not None:
            return
        thread, now = self.addresses_thread, self.window.tk.call('clock', 'seconds')
        if thread is not None:
            if not thread.is_alive():
                self.addresses_thread = None
                self.addresses_loaded(thread.found)
        elif now - self.addresses_at >= ADDRESSES_S:
            self.addresses_at = now

            def work():
                thread.found = self.read_addresses()
            thread = threading.Thread(target=work, name='multiplayer-addresses', daemon=True)
            thread.found = []
            self.addresses_thread = thread
            thread.start()

    def address_label(self, found):
        """« 192.168.1.20   ·   Ethernet », and what it is when it is not an ordinary network (hotspot, VPN, virtual network)."""
        if isinstance(found, str):
            return found
        kind = ADAPTER_KINDS.get(found.kind)
        name = ' '.join(part for part in (found.adapter, f'({self.tr(kind)})' if kind else '') if part)
        return f'{found.address}   ·   {name}' if name else found.address

    def addresses_loaded(self, found):
        """The address box: the likeliest network first and chosen, unless the player's choice is still there."""
        networks = {self.address_label(item): item if isinstance(item, str) else item.address for item in found}
        if networks == self.networks and list(networks) == list(self.networks) and (networks or self.host_status.cget('text')):
            return
        before, chosen = self.networks, self.address.get()
        self.networks = networks
        self.address_box.configure(values=list(networks))
        if chosen not in networks or (self.address_automatic and chosen == next(iter(before), '')):
            self.address.set(next(iter(networks), ''))
        if networks and self.host_status.cget('text') == self.tr('mp_no_address'):
            self.host_status.configure(text='')
        elif not networks:
            self.host_status.configure(text=self.tr('mp_no_address'))
        self.update_open_button()

    def game_label(self, entry, game=None):
        """A game in its console's list: its title (the console is chosen in the box before), « (to reconvert) » after an
        export of an earlier version (lobby_check.Stale)."""
        if entry.executable in getattr(self, 'stale_games', ()):
            return f"{entry.title} {self.tr('mp_game_stale_tag')}"
        return entry.title

    @staticmethod
    def console_name(system):
        from .systems import get_profile
        try:
            return get_profile(system).name
        except (KeyError, ValueError):
            return system or ''

    def games_loaded(self, games, found):
        if not self.window.winfo_exists():
            return
        self.loaded = True
        self.games = sorted(games, key=lambda item: item[0].title.casefold())
        self.stale_games = {entry.executable for entry, game in self.games if getattr(game, 'stale', False)}
        self.console_list = sorted({(entry.system, self.console_name(entry.system)) for entry, _game in self.games},
                                   key=lambda item: item[1].casefold())
        names = [name for _system, name in self.console_list]
        self.console_box.configure(values=names)
        self.lobby_console_box.configure(values=names)
        chosen = None
        if self.first_pick is not None:
            chosen = next((entry for entry, _game in self.games if entry.executable == self.first_pick.executable), None)
        if chosen is None and self.console_list:
            chosen = next(entry for entry, _game in self.games if entry.system == self.console_list[0][0])
        if chosen is None:
            self.console_choice.set(self.tr('mp_games_none'))
            self.game_box.configure(values=[])
            self.game_choice.set('')
        else:
            self.console_choice.set(self.console_name(chosen.system))
            self.fill_games(self.game_box, self.game_choice, chosen.system, chosen)
        self.draw_host_sharing()
        self.addresses_loaded(found)
        self.update_open_button()

    def choose_address(self, address):
        """The host's page offers `address` (the network a nearby call came over), when it is one of this PC's."""
        label = next((label for label, value in self.networks.items() if value == address), None)
        if label is not None:
            self.address.set(label)
            self.address_automatic = False
        return label is not None

    def update_open_button(self):
        ready = bool(self.games) and bool(self.address.get()) and self.role is None
        self.open_button.state(['!disabled'] if ready else ['disabled'])

    def system_of(self, console_variable):
        name = console_variable.get()
        return next((system for system, console in self.console_list if console == name), None)

    def games_of(self, system):
        return [(entry, game) for entry, game in self.games if entry.system == system]

    def fill_games(self, box, variable, system, chosen=None, placeholder=None):
        """`box` lists the games of `system`; it shows `chosen` (an entry), else `placeholder`, else the console's first game."""
        labels = [self.game_label(entry) for entry, _game in self.games_of(system)]
        box.configure(values=labels)
        if chosen is not None and chosen.system == system:
            variable.set(self.game_label(chosen))
        else:
            variable.set(placeholder if placeholder is not None else labels[0] if labels else '')

    def chosen_entry(self, variable, console_variable=None):
        """The entry `variable` names among the games of the console `console_variable` names (a title may be on two consoles)."""
        system = self.system_of(self.console_choice if console_variable is None else console_variable)
        return next((entry for entry, _game in self.games_of(system) if self.game_label(entry) == variable.get()), None)

    def open_room(self):
        try:
            port = int(self.port.get())
            if not 1024 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.host_status.configure(text=self.tr('mp_bad_port'), fg=COLORS['error'])
            return
        entry = self.chosen_entry(self.game_choice)
        if entry is None:
            return
        host_config, _guest, start, _close_room = self.configs
        internet = self.mode.get() == 'internet' and self.internet_ok()
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            arguments = (self.networks[self.address.get()], port, self.player_name(), self.sharing.get(), self.log_dir)
            if internet:
                typed = (self.typed_public.get().strip() if self.public_open else '') or None
                config, self.invitation_text = host_config(*arguments, internet=True, public_address=typed)
            else:
                config, self.invitation_text = host_config(*arguments)
        except (OSError, ValueError):               # host_config refuses an address off the local network
            self.host_status.configure(text=self.tr('mp_room_failed', detail=self.tr('mp_error_not_local')), fg=COLORS['error'])
            return
        self.role, self.pending_pick = 'host', entry
        self.room_mode = 'internet' if internet else 'local'
        self.host_status.configure(text=self.tr('mp_opening'), fg=COLORS['muted'])
        self.update_open_button()
        self.start_room(config)

    def player_name(self):
        name = ' '.join(self.name.get().split())[:16]
        return name or self.tr('mp_default_host' if self.role == 'host' or self.current == 'host' else 'mp_default_guest')

    # ---- join ----

    def build_join(self):
        page = self.page('join')
        self.head(page, 'mp_join_title')
        card = self.card(page, padding=18)
        card.pack(fill='x', pady=(14, 0))
        self.join_by = tk.StringVar(value='key')
        track = ttk.Frame(card, style='MpDeep.TFrame', padding=3)
        track.pack(anchor='w')
        self.join_by_buttons = {}
        for value, key in (('key', 'mp_by_key'), ('address', 'mp_by_address')):
            button = ttk.Radiobutton(track, text=self.tr(key), value=value, variable=self.join_by, style='MpSeg.TRadiobutton',
                                     command=self.draw_join_form)
            button.pack(side='left')
            self.join_by_buttons[value] = button
        # one grid for every field, the key's and the address's, and the name: their labels in one column (Arthur, 19 Nov
        # 2026: « le nom est décalé »); each empty field shows an example
        self.key_note = self.label(card, 'mp_paste_key', muted=True, bg=CARD)
        grid = self.join_grid = tk.Frame(card, bg=CARD)
        grid.pack(fill='x', pady=(8, 0))
        grid.columnconfigure(1, weight=1)
        self.join_rows = {}

        def row(number, key, widget, sticky='w'):
            label = self.label(grid, key, muted=True, bg=CARD)
            label.grid(row=number, column=0, sticky='w', padx=(0, 14), pady=5)
            widget.grid(row=number, column=1, sticky=sticky, pady=5)
            self.join_rows[number] = (label, widget)
            return label, widget

        self.invite = tk.StringVar()
        tk_later.follow(self.window, self.invite, lambda *unused: self.invite_changed())
        key_line = tk.Frame(grid, bg=CARD)
        self.key_field = self.deep_entry(key_line, self.invite, mono=True)
        self.key_field.pack(side='left', fill='x', expand=True)
        self.paste_button = ttk.Button(key_line, text=self.tr('mp_paste'), style='MpGold.TButton', compound='left',
                                       command=self.paste_key,
                                       image=self.picture('icon', 'copy', COLORS['gold_text'], COLORS['gold'], 14))
        self.paste_button.pack(side='left', padx=(8, 0))
        self.key_label = row(0, 'mp_by_key', key_line, sticky='ew')[0]
        self.join_address, self.join_port, self.join_code = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.join_address_field = row(1, 'mp_host_address', self.deep_entry(grid, self.join_address, width=26, mono=True))[1]
        from .netplay import invitation
        row(2, 'mp_port', self.deep_entry(grid, self.join_port, width=8, mono=True, hint=str(invitation.DEFAULT_PORT)))
        code_line = tk.Frame(grid, bg=CARD)
        self.join_code_field = self.deep_entry(code_line, self.join_code, width=34, mono=True, show='•')
        self.join_code_field.pack(side='left')
        self.join_code_entry = self.join_code_field.entry
        self.join_code_toggle = ttk.Button(code_line, text=self.tr('mp_show'), style='MpSoft.TButton',
                                           command=self.toggle_join_code)
        self.join_code_toggle.pack(side='left', padx=(8, 0))
        row(3, 'mp_code', code_line)
        row(4, 'mp_name', self.deep_entry(grid, self.name, width=24, hint=self.tr('mp_default_guest')))
        self.join_status = self.label(page, text='', muted=True, wrap=840)
        self.join_status.pack(anchor='w', pady=(12, 0))
        self.privacy_line = self.label(page, 'mp_privacy', muted=True, size=9)
        self.firewall_row = tk.Frame(page, bg=BG)
        self.label(self.firewall_row, 'mp_firewall_note', muted=True, wrap=640, size=9).pack(side='left', anchor='w')
        if sys.platform == 'win32':
            ttk.Button(self.firewall_row, text=self.tr('mp_firewall_open'), style='MpGhostBg.TButton',
                       command=open_firewall_settings).pack(side='right', anchor='n')
        bar = self.bottom(page)
        ttk.Button(bar, text=self.tr('mp_back'), style='MpGhostBg.TButton', command=self.leave_join).pack(side='left')
        self.join_button = ttk.Button(bar, text=self.tr('mp_join'), style='MpGoldBg.TButton', command=self.join_room)
        self.join_button.pack(side='right')
        self.draw_join_form()

    def draw_join_form(self):
        by_key = self.join_by.get() == 'key'
        internet = self.mode.get() == 'internet'
        word = self.tr('mp_by_key' if internet else 'mp_invitation')
        self.join_by_buttons['key'].configure(text=word)
        self.key_label.configure(text=word)
        # the examples: a key or an invitation in the shape this mode gives, an address of that kind, a code
        from .netplay import invitation
        example = invitation.format_invitation('192.168.1.20', invitation.DEFAULT_PORT, bytes(range(16)))
        self.set_hint(self.key_field, 'RR2-7H3QK-M9XPA-2ZD4R-…' if internet else example[:24] + '…')
        self.set_hint(self.join_address_field, '203.0.113.7' if internet else '192.168.1.20')
        self.set_hint(self.join_code_field, '7H3QK-M9XPA-2ZD4R-…' if internet else invitation.encode_secret(bytes(range(16)))[:16] + '…')
        # the labels' column as wide as its widest label, shown or not: the fields stay put between Key and Address
        self.join_grid.columnconfigure(0, minsize=max(label.winfo_reqwidth() for label, _w in self.join_rows.values()) + 14)
        for number, (label, widget) in self.join_rows.items():
            shown = number == 4 or (number == 0) == by_key
            label.grid() if shown else label.grid_remove()
            widget.grid() if shown else widget.grid_remove()
        if by_key:
            self.key_note.pack(anchor='w', pady=(12, 0), before=self.join_grid)
        else:
            self.key_note.pack_forget()
        if self.mode.get() == 'internet':
            self.privacy_line.pack(anchor='w', pady=(6, 0), after=self.join_status)
        else:
            self.privacy_line.pack_forget()

    def paste_key(self):
        """Paste: the clipboard's text in the key field (an invitation fills the address fields as typing it does)."""
        try:
            text = self.window.clipboard_get()
        except tk.TclError:                     # an empty clipboard, or a picture
            text = ''
        text = ' '.join(text.split())
        if not text:
            self.join_status.configure(text=self.tr('mp_clipboard_empty'), fg=COLORS['error'])
            return
        self.invite.set(text)
        self.key_field.entry.icursor('end')

    def toggle_join_code(self):
        shown = self.join_code_entry.cget('show') == ''
        self.join_code_entry.configure(show='•' if shown else '')
        self.join_code_toggle.configure(text=self.tr('mp_show' if shown else 'mp_hide'))

    def leave_join(self):
        if self.role is not None:
            self.leave_room()
        self.show('entry')

    def invite_changed(self):
        """A LAN invitation pasted fills the three fields (they stay editable). An Internet key is kept as it is."""
        from .netplay import invitation
        text = self.invite.get().strip()
        if not text or text.upper().startswith('RR2'):
            self.join_status.configure(text='', fg=COLORS['muted'])
            return
        try:
            found = invitation.parse(text)
        except invitation.InvitationError:
            self.join_status.configure(text=self.tr('mp_bad_invitation'), fg=COLORS['error'])
            return
        self.join_address.set(found.address)
        self.join_port.set(str(found.port))
        self.join_code.set(invitation.encode_secret(found.secret))
        self.join_status.configure(text='', fg=COLORS['muted'])

    def join_text(self):
        """The invitation the three fields say (they stay editable after a paste)."""
        from .netplay import invitation
        secret = invitation.decode_secret(self.join_code.get().strip())
        if secret is None:
            raise invitation.InvitationError('bad code')
        return invitation.format_invitation(self.join_address.get().strip(), int(self.join_port.get()), secret)

    def join_room(self):
        from .netplay import invitation
        _host, guest_config, _start_room, _close_room = self.configs
        internet = self.mode.get() == 'internet' and self.internet_ok()
        key = self.invite.get().strip()
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            self.role = 'guest'
            if self.join_by.get() == 'key' and key.upper().startswith('RR2'):
                config = guest_config(key, self.player_name(), self.log_dir)
            elif internet and self.join_by.get() == 'address':
                manual = self.guest_manual or self.lobby_hook('guest_config_manual')
                if manual is None:
                    raise invitation.InvitationError('no manual form')
                config = manual(self.join_address.get().strip(), int(self.join_port.get() or 0), self.join_code.get().strip(),
                                self.player_name(), self.log_dir)
            else:
                config = guest_config(self.join_text(), self.player_name(), self.log_dir)
        except (invitation.InvitationError, ValueError, OSError) as error:
            self.role = None
            code = getattr(error, 'code', None)
            self.join_status.configure(text=self.tr(KEY_ERRORS[code]) if code in KEY_ERRORS else self.tr('mp_bad_invitation'),
                                       fg=COLORS['error'])
            return
        passed = getattr(self, 'online_pass', None)       # an accepted online ask: its pass, for this key only (M2)
        self.online_pass = None
        if passed is not None and passed[0] == key and isinstance(config.get('room'), dict):
            config['room']['pass'] = passed[1].hex()
        self.room_mode = 'internet' if internet else 'local'
        self.join_status.configure(text=self.tr('mp_joining'), fg=COLORS['muted'])
        self.firewall_row.pack_forget()
        self.join_button.state(['disabled'])
        self.joined_at = self.window.tk.call('clock', 'seconds')
        self.start_room(config)

    @staticmethod
    def lobby_hook(name):
        from .netplay import lobby_client
        return getattr(lobby_client, name, None)
