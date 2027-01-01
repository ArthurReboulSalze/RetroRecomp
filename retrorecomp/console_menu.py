"""The system menu at the top right of the window: short labels, the families and the size of its list.

A profile's `name` is the machine's full name (reports, folders, covers, stamps); it is too long for the
small header field, so the menu shows a short label instead. The labels are data keyed by the profile id and
belong to the interface: this module moves no stamp. A machine without an entry shows its `name`.

Each machine also belongs to a family (Arthur, 15 December 2026, after a player's remark that arcade boards and computers are no
consoles): home consoles, handhelds, arcade boards, computers, and the adventure games apart. Every list of machines shows them by
family, then by name, and the README's table is cut the same way. A family is presentation: it moves no stamp, and every
registered machine has one (tests/test_machine_registry.py).
"""
from __future__ import annotations

import re
import unicodedata

# The name every list of the window shows, without its maker (Arthur, 16 December 2026, after a player's remark that some names
# carried their maker and others not): the maker is the list's sub-heading (MAKER). A machine without an entry shows its `name`.
MENU_LABELS = {
    'coleco': 'ColecoVision', 'cdi': 'CD-i', 'nes': 'NES', 'snes': 'Super Nintendo', 'n64': 'Nintendo 64', 'pce': 'PC Engine',
    'pcecd': 'PC Engine CD', 'sms': 'Master System', 'md': 'Mega Drive', 'megacd': 'Mega-CD', 's32x': '32X', 'sg1000': 'SG-1000',
    'saturn': 'Saturn', 'psx': 'PlayStation',
    'gb': 'Game Boy', 'gbc': 'Game Boy Color', 'gba': 'Game Boy Advance', 'gg': 'Game Gear',
    'cps1': 'CPS-1', 'cps2': 'CPS-2', 'konami': '68000 boards', 'gx400': 'GX400', 'mitchell': 'Kabuki board', 'ng': 'Neo Geo', 'sys16': 'System 16',
    'sys18': 'System 18', 'sys24': 'System 24', 'sys32': 'System 32', 'xboard': 'X Board', 'yboard': 'Y Board',
    'amiga': 'Amiga 500', 'a1200': 'Amiga 1200', 'cd32': 'Amiga CD32', 'cdtv': 'CDTV', 'c64': 'C64', 'cpc': 'CPC', 'atarist': 'ST', 'msx': 'MSX', 'msx2': 'MSX2',
    'msx2plus': 'MSX2+', 'x68': 'X68000', 'zxs': 'ZX Spectrum',
    'scummvm': 'ScummVM', 'gamewatch': 'Game & Watch',
}

# The labels that are words, not names: translated in the interface's language (Arthur, 16 December 2026: « Cartes 68000 »). The
# English one stands in MENU_LABELS for a list that has no language.
TRANSLATED_LABELS = {'konami': 'machine_konami'}

# A word on a machine where the lists show it, as a tooltip (Arthur, 16 December 2026: the Neo Geo is one entry, its MVS and AES
# chosen in the game).
MACHINE_TIPS = {'ng': 'tip_machine_ng'}

# Each machine's maker, the sub-heading it is listed under inside its family; '' lists it without one (the adventure games). The
# MSX is a standard several makers built: its own name stands for them. Presentation only, like the families: no stamp moves,
# and every registered machine has one (tests/test_machine_registry.py).
MAKER = {
    'coleco': 'Coleco', 'cdi': 'Philips', 'nes': 'Nintendo', 'snes': 'Nintendo', 'n64': 'Nintendo', 'pce': 'NEC', 'pcecd': 'NEC',
    'sms': 'Sega', 'md': 'Sega', 'megacd': 'Sega', 's32x': 'Sega', 'sg1000': 'Sega', 'saturn': 'Sega', 'psx': 'Sony',
    'gb': 'Nintendo', 'gbc': 'Nintendo', 'gba': 'Nintendo', 'gg': 'Sega',
    'cps1': 'Capcom', 'cps2': 'Capcom', 'konami': 'Konami', 'gx400': 'Konami', 'mitchell': 'Mitchell', 'ng': 'SNK', 'sys16': 'Sega', 'sys18': 'Sega',
    'sys24': 'Sega', 'sys32': 'Sega', 'xboard': 'Sega', 'yboard': 'Sega',
    'amiga': 'Commodore', 'a1200': 'Commodore', 'cd32': 'Commodore', 'cdtv': 'Commodore', 'c64': 'Commodore', 'cpc': 'Amstrad', 'atarist': 'Atari', 'msx': 'MSX',
    'msx2': 'MSX', 'msx2plus': 'MSX', 'x68': 'Sharp', 'zxs': 'Sinclair',
    'scummvm': '', 'gamewatch': '',
}

# The families in the order the lists show them, and each machine's.
FAMILIES = ('home', 'handheld', 'arcade', 'computer', 'adventure')
FAMILY = {
    'nes': 'home', 'snes': 'home', 'n64': 'home', 'sms': 'home', 'md': 'home', 'megacd': 'home', 's32x': 'home', 'saturn': 'home',
    'sg1000': 'home', 'pce': 'home', 'pcecd': 'home', 'psx': 'home', 'coleco': 'home', 'cdi': 'home', 'cd32': 'home', 'cdtv': 'home',
    'gb': 'handheld', 'gbc': 'handheld', 'gba': 'handheld', 'gg': 'handheld',
    'ng': 'arcade', 'cps1': 'arcade', 'cps2': 'arcade', 'konami': 'arcade', 'gx400': 'arcade', 'mitchell': 'arcade', 'sys16': 'arcade', 'sys18': 'arcade',
    'sys24': 'arcade', 'sys32': 'arcade', 'xboard': 'arcade', 'yboard': 'arcade',
    'amiga': 'computer', 'a1200': 'computer', 'atarist': 'computer', 'x68': 'computer', 'msx': 'computer', 'msx2': 'computer',
    'msx2plus': 'computer', 'zxs': 'computer', 'cpc': 'computer', 'c64': 'computer',
    'scummvm': 'adventure', 'gamewatch': 'adventure',
}

# Width of the closed field, in characters of its font; a label that needs more makes the field wider.
FIELD_CHARACTERS = 14
# The list's border and scrollbar room around the longest entry, in pixels.
LIST_PADDING = 28


def menu_label(profile, language: str | None = None) -> str:
    """The name every list of the window shows, without the maker; a word (TRANSLATED_LABELS) in `language` when one is given."""
    key = TRANSLATED_LABELS.get(profile.id)
    if key and language:
        from .i18n import tr
        return tr(key, language)
    return MENU_LABELS.get(profile.id, profile.name)


def machine_tip(profile, language: str) -> str:
    """The machine's tooltip in the lists (MACHINE_TIPS), '' for none."""
    key = MACHINE_TIPS.get(profile.id)
    if not key:
        return ''
    from .i18n import tr
    return tr(key, language)


def label_key(text: str) -> str:
    """The sort key of a name as shown: accents aside, case folded (« Équipe » beside « Euro », « amiga » beside « Amiga »)."""
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).casefold()


def natural_key(text: str) -> tuple:
    """label_key with its numbers by value (Arthur, 16 December 2026): « Amiga 500 » before « Amiga 1200 », « System 16 » before
    « System 24 »."""
    return tuple((0, int(part)) if part.isdigit() else (1, part) for part in re.split(r'(\d+)', label_key(text)) if part)


def maker(profile) -> str:
    """The machine's maker (MAKER), its sub-heading in every list; '' for none."""
    return MAKER.get(profile.id, '')


def family(profile) -> str:
    """The machine's family (FAMILIES); a machine missing from the table is shown with the home consoles."""
    return FAMILY.get(profile.id, 'home')


def alphabetical(profiles, label=menu_label) -> list:
    """`profiles` by family, then by maker, then in the alphabetical order of `label(profile)` (numbers by value), the name the list shows (Arthur, 7,
    15 and 16 December 2026): every list of machines the window shows, so a new machine lands in its place without a hand-kept
    order. A machine without a maker comes first in its family."""
    return sorted(profiles, key=lambda profile: (FAMILIES.index(family(profile)), natural_key(maker(profile)), natural_key(label(profile))))


def console_names(profiles) -> list:
    """The labels of `profiles` as every list of the window shows them (menu_label, the header menu's), alphabetical: Compiled
    Games' console filter, the memory view, the firmware search's machines. A list finds the machine back by its label
    (profile_for_label), never by its position (review of 7 December 2026: the filter read the registry's order)."""
    return [menu_label(profile) for profile in alphabetical(profiles)]


def profile_for_label(profiles, label: str):
    """The profile a menu label stands for, or None (the 'automatic' entry)."""
    return next((profile for profile in profiles if menu_label(profile) == label), None)


def field_characters(font, labels, minimum: int = FIELD_CHARACTERS) -> int:
    """The `width` (in characters of `font`) a closed field needs to show every label whole."""
    zero = max(1, font.measure('0'))
    widest = max((font.measure(label) for label in labels), default=0)
    # The arrow button and the field's inner margin take about two characters.
    return max(minimum, -(-widest // zero) + 2)


def popdown_extra(font, entries, field_pixels: int) -> int:
    """How many pixels the drop-down list must be wider than its field to show its longest entry whole."""
    widest = max((font.measure(entry) for entry in entries), default=0)
    return max(0, widest + LIST_PADDING - field_pixels)
