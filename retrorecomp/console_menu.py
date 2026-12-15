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

import unicodedata

# Only the machines whose full name is long or ambiguous; the others show their name.
MENU_LABELS = {
    'amiga': 'Amiga 500',
    'a1200': 'Amiga 1200',
    'pce': 'PC Engine',
    'psx': 'PlayStation',
    'scummvm': 'ScummVM',
}

# The families in the order the lists show them, and each machine's.
FAMILIES = ('home', 'handheld', 'arcade', 'computer', 'adventure')
FAMILY = {
    'nes': 'home', 'snes': 'home', 'n64': 'home', 'sms': 'home', 'md': 'home', 'megacd': 'home', 's32x': 'home', 'saturn': 'home',
    'sg1000': 'home', 'pce': 'home', 'pcecd': 'home', 'psx': 'home', 'coleco': 'home', 'cdi': 'home',
    'gb': 'handheld', 'gbc': 'handheld', 'gba': 'handheld', 'gg': 'handheld',
    'ng': 'arcade', 'cps1': 'arcade', 'cps2': 'arcade', 'konami': 'arcade', 'gx400': 'arcade', 'sys16': 'arcade', 'sys18': 'arcade',
    'sys24': 'arcade', 'sys32': 'arcade', 'xboard': 'arcade', 'yboard': 'arcade',
    'amiga': 'computer', 'a1200': 'computer', 'atarist': 'computer', 'x68': 'computer', 'msx': 'computer', 'msx2': 'computer',
    'msx2plus': 'computer', 'zxs': 'computer', 'cpc': 'computer', 'c64': 'computer',
    'scummvm': 'adventure',
}

# Width of the closed field, in characters of its font; a label that needs more makes the field wider.
FIELD_CHARACTERS = 14
# The list's border and scrollbar room around the longest entry, in pixels.
LIST_PADDING = 28


def menu_label(profile) -> str:
    return MENU_LABELS.get(profile.id, profile.name)


def label_key(text: str) -> str:
    """The sort key of a name as shown: accents aside, case folded (« Équipe » beside « Euro », « amiga » beside « Amiga »)."""
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).casefold()


def family(profile) -> str:
    """The machine's family (FAMILIES); a machine missing from the table is shown with the home consoles."""
    return FAMILY.get(profile.id, 'home')


def alphabetical(profiles, label=menu_label) -> list:
    """`profiles` by family, then in the alphabetical order of `label(profile)`, the name the list shows (Arthur, 7 and
    15 December 2026): every list of machines the window shows, so a new machine lands in its place without a hand-kept order."""
    return sorted(profiles, key=lambda profile: (FAMILIES.index(family(profile)), label_key(label(profile))))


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
