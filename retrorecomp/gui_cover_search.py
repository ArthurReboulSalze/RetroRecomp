"""The typed-title field of the online box-art search (R23): when the automatic search misses, the player types the game's name.

One small modal dialog, `ask_cover_title`, placed by whoever calls it (the game card after a miss, the front-end's menu): it
only returns the text. What the text is worth is decided in game_details.Cards.online_cover (the typed title is the search
text, the file's own name is not used), and a title that found a box is kept for the game (game_titles.remember)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .dialogs import center_dialog
from .themes import PALETTE as COLORS

TITLE_LIMIT = 120


def clean_typed(text: str) -> str:
    """What the player typed, as a search title: spaces collapsed, controls dropped, bounded. '' when nothing is left."""
    text = ''.join(ch if ord(ch) >= 32 and ord(ch) != 127 else ' ' for ch in str(text or ''))
    return ' '.join(text.split())[:TITLE_LIMIT]


def cover_title_entry(frame, tr, title: str = '') -> tk.StringVar:
    """The typed-title field as a widget, for a window that has its own layout (the cover picker): a label and an entry packed in
    `frame`. Returns the variable; `clean_typed(variable.get())` is the text, '' meaning nothing was typed."""
    value = tk.StringVar(value=clean_typed(title))
    ttk.Label(frame, text=tr('cover_title_ask', title=''), wraplength=420, justify='left').pack(anchor='w')
    ttk.Entry(frame, textvariable=value).pack(fill='x', pady=(2, 0))
    return value


def ask_cover_title(parent, tr, initial: str = '', *, missed: bool = True) -> str | None:
    """Ask for a game's title. `missed`: the automatic search found nothing (the first line says so); False for a search the
    player asked for by title. The text, cleaned, or None when cancelled or empty."""
    panel = tk.Toplevel(parent)
    panel.title(tr('cover_title_window'))
    panel.transient(parent)
    panel.configure(bg=COLORS['background'])
    center_dialog(panel, parent, 520, 170)
    ttk.Label(panel, text=tr('cover_title_missed' if missed else 'cover_title_ask', title=clean_typed(initial)),
              wraplength=480, padding=(14, 12, 14, 6), justify='left').pack(anchor='w')
    value = tk.StringVar(value=clean_typed(initial))
    field = ttk.Entry(panel, textvariable=value)
    field.pack(fill='x', padx=14)
    chosen: list[str] = []

    def accept(event=None):
        text = clean_typed(value.get())
        if text:
            chosen.append(text)
            panel.destroy()

    bottom = ttk.Frame(panel, padding=14)
    bottom.pack(fill='x', side='bottom')
    ttk.Button(bottom, text=tr('front_end_cancel'), command=panel.destroy).pack(side='right')
    ttk.Button(bottom, text=tr('cover_title_search'), command=accept).pack(side='right', padx=8)
    panel.bind('<Return>', accept)
    panel.bind('<Escape>', lambda event: panel.destroy())
    field.focus_set()
    field.selection_range(0, 'end')
    panel.grab_set()
    parent.wait_window(panel)
    return chosen[0] if chosen else None
