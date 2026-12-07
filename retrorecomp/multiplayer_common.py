"""What the Multiplayer window's parts share (multiplayer_view.py): its timings and limits, the codes the room
speaks in (modes, checks, notices, errors, reach and key errors), the window's sizes and colours, and the small helpers
that ask the netplay package and the profiles (`room_configs`, `internet_ready`, `handheld`, `shared_only`). Interface
module: no game reads it."""

from __future__ import annotations

import re
import subprocess
import sys

from . import themes
from .themes import PALETTE as COLORS


POLL_MS = 150
CHAT_MAX = 80                    # the lobby's own limit (LOBBY.md section 2); the entry stops there
# The first page's explanation, by mode.
INTROS = {'local': 'mp_intro', 'internet': 'mp_intro_internet'}
SHARINGS = ('per_player', 'everyone', 'turns')
GUN_MODES = ('turns', 'gun_and_pad', 'two_guns')         # gun_modes.NAMES but none: how a light-gun game is played
LINK = 'link'                    # a handheld's link cable: one console per player (the room's value, LINK_CONTRACT)
MODES = SHARINGS + (LINK,)
CHECKS = ('none', 'asking', 'same', 'other', 'missing', 'failed', 'no_report', 'rebuilt')
BLOCKING_CHECKS = ('other', 'missing', 'failed', 'no_report', 'rebuilt')   # a guest with one of these cannot be ready
BACKS = ('ended', 'game_closed', 'pipe_lost', 'left', 'seat_left', 'seat_silent', 'host_closed', 'desync', 'boot_mismatch',
         'error', 'launch_failed', 'relaunch')     # relaunch: the host changed an option, the match starts again (ABI 9)
NOTICES = ('chat_too_fast', 'bad_text', 'busy', 'bad_pick', 'wrong_key_attempts', 'firewall_blocked', 'firewall_ok',
           'ping_refused')
# A game that refused one of the host's options (RRHK_REFUSED_OPTION, its text the option key), as the match driver says it
# (lockstep.py: « the game refused (1): <key> »), in a match_over or a launch event's detail.
REFUSED_OPTION = re.compile(r'the game refused \(1\): (\S+)')
REASONS = {'converter version': 'mp_reason_converter', 'engine': 'mp_reason_engine', 'options': 'mp_reason_options',
           'learned paths': 'mp_reason_paths', 'firmware': 'mp_reason_firmware', 'identity rules': 'mp_reason_rules',
           'no simulation identity': 'mp_reason_old'}
ERRORS = ('launch_error', 'launch_failed', 'launch_refused', 'lobby_error')
PHRASES = ('GG', 'Ready?', 'Again?', 'Pause please', 'One moment', 'Thanks!')   # RRHK_PHRASE_GG..THANKS (hostkit_session.h)
ADDRESSES_S = 5                  # the host's page reads this PC's addresses again this often (a hotspot just started)
ADAPTER_KINDS = {'hotspot': 'mp_adapter_hotspot', 'vpn': 'mp_adapter_vpn', 'virtual': 'mp_adapter_virtual'}
# Why the firewall closes a host's room (firewall_check.CAUSES) in plain words; no_rule and the rest: the notice's text.
FIREWALL_CAUSES = {cause: 'mp_fw_' + cause for cause in ('block_all', 'block_rule', 'profile', 'remote', 'no_profile', 'firewalld')}
JOIN_WAIT_S = 20                 # a guest's room that has not answered by then: the firewall line
# How the Internet host is reached (the model's `reach`), its line and the colour of its dot.
REACH = {'probing': ('mp_reach_probing', 'muted'), 'upnp': ('mp_reach_upnp', 'green'), 'ipv6': ('mp_reach_ipv6', 'green'),
         'site': ('mp_reach_site', 'gold'), 'typed': ('mp_reach_typed', 'green'),
         'forward_needed': ('mp_reach_forward', 'gold'), 'cgnat': ('mp_reach_cgnat', 'error'),
         'waiting': ('mp_reach_waiting', 'green')}
PATHS = ('lan', 'ipv4', 'ipv6')
KEY_ERRORS = {'typo': 'mp_error_key_typo', 'other_version': 'mp_error_key_version', 'code_typo': 'mp_error_code_typo'}

WIDTH, HEIGHT = 900, 740         # the room with two players, unscrolled (its natural height is about 732 px)
CARD, CARD2, DEEP = COLORS['card'], COLORS['card2'], COLORS['field']
BG = COLORS['background']
# The Internet warnings' box: the default look keeps its warm brown; another theme washes its own accent faintly into the
# card, as far as its title, text and muted button still read (4.5:1).
WARN = ('#3a3122' if themes.current == themes.DEFAULT
        else themes.accent_wash(CARD, COLORS['gold_hover'], COLORS['text'], COLORS['muted']))
SEAT_COLOURS = ('#d4a737', '#5aa9e6', '#45c565', '#d77fd0')
STATE_DOTS = {'host': COLORS['gold'], 'ready': COLORS['green'], 'waiting': COLORS['disabled'], 'other': COLORS['error'],
              'playing': COLORS['gold_hover']}


def room_configs():
    """(host_config, guest_config, start, close): lobby_client's (a gallery or a test passes its own)."""
    from .netplay import lobby_client
    return (lobby_client.host_config, lobby_client.guest_config, lobby_client.LobbyController.start,
            lobby_client.LobbyController.close)


def internet_ready():
    """True once the netplay package says its Internet room works (`lobby_client.INTERNET`)."""
    from .netplay import lobby_client
    return getattr(lobby_client, 'INTERNET', False) is True


def scroll_column(parent, bg, max_height=None, fill=False):
    """A frame that scrolls vertically once its content is taller than its room (Arthur's room window, 7 Dec 2026: nothing
    cut off). A thin scrollbar shows only then; the wheel scrolls it while the pointer is over it. `max_height`: the column
    is as tall as its content up to that, then scrolls (a list that grows). `fill`: a column taller than its content stretches
it, so a child packed with expand takes the extra height. Returns (outer frame to pack, inner frame to fill)."""
    from tkinter import ttk
    import tkinter as tk
    outer = tk.Frame(parent, bg=bg)
    canvas = tk.Canvas(outer, bg=bg, highlightthickness=0, borderwidth=0, yscrollincrement=20)
    bar = ttk.Scrollbar(outer, orient='vertical', command=canvas.yview, style='Slim.Vertical.TScrollbar')
    canvas.configure(yscrollcommand=bar.set)
    canvas.pack(side='left', fill='both', expand=True)
    inner = tk.Frame(canvas, bg=bg)
    item = canvas.create_window(0, 0, window=inner, anchor='nw')

    def fit(event=None):
        try:
            need = inner.winfo_reqheight()
            if max_height is not None and int(canvas.cget('height')) != min(need, max_height):
                canvas.configure(height=min(need, max_height))
            width, room = canvas.winfo_width(), canvas.winfo_height()
            canvas.itemconfigure(item, width=width, **({'height': max(need, room)} if fill else {}))
            canvas.configure(scrollregion=(0, 0, width, need))
            if need <= room + 1:
                if bar.winfo_ismapped():
                    bar.pack_forget()
                canvas.yview_moveto(0)
            elif not bar.winfo_ismapped() and room > 1:
                bar.pack(side='right', fill='y', padx=(4, 0), before=canvas)
        except tk.TclError:
            pass

    def wheel(event):
        try:
            widget = outer.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return
        while widget is not None and widget is not outer:
            widget = getattr(widget, 'master', None)
        if widget is outer and bar.winfo_ismapped():
            canvas.yview_scroll(-3 if event.delta > 0 else 3, 'units')

    canvas.bind('<Configure>', fit)
    inner.bind('<Configure>', fit)
    outer.winfo_toplevel().bind('<MouseWheel>', wheel, add='+')
    outer.scroll_canvas, outer.scroll_bar = canvas, bar
    return outer, inner


def open_firewall_settings():
    """Windows' own firewall page; the converter changes nothing there (the lead's rule). Nothing elsewhere."""
    if sys.platform == 'win32':
        subprocess.Popen(['control.exe', 'firewall.cpl'], creationflags=subprocess.CREATE_NO_WINDOW)


def handheld(machine):
    """(a handheld, its link proven) for a machine id: a handheld (GB, GG, GBA) has one set of controls (its profile's
    netplay_shared_only); « one console per player » needs its link cable, offered once the profile gives its link seats
    (netplay_link_seats > 0, the multiplayer specialist's LINK_CONTRACT; 0 until it exists)."""
    from .systems import get_profile
    try:
        profile = get_profile(machine)
    except (KeyError, ValueError, TypeError):
        return False, False
    shared = bool(getattr(profile, 'netplay_shared_only', False))
    seats = getattr(profile, 'netplay_link_seats', 0)
    return shared, shared and isinstance(seats, int) and seats > 0


def shared_only(machine):
    """A handheld whose « one console per player » is not offered (its link not proven): input sharing only."""
    shared, link = handheld(machine)
    return shared and not link


def refused_setting(detail):
    """The host's option key a game refused, or None."""
    found = REFUSED_OPTION.search(detail or '')
    return found.group(1) if found else None
