"""The interface's own words, English and French, a module per area; `i18n.STRINGS` is all of them together.

A string is one line of `strings_<area>.STRINGS`, `'key': ('English', 'French'),`: add it beside the strings it lives with, and in the
six files of assets/locales (docs/LANGUAGES.md). The area is only a place: a key is unique among all of them.

Interface modules (stamp_inputs.INTERFACE_MODULES): no stamp hashes them.
"""
from importlib import import_module

AREAS = ('multiplayer', 'machines', 'options', 'games', 'online', 'help', 'window')
MODULES = tuple('strings_' + area for area in AREAS)


def joined() -> dict:
    """The strings of every area; a key in two areas is an error."""
    found = {}
    for module in MODULES:
        strings = import_module(f'{__name__}.{module}').STRINGS
        if twice := sorted(found.keys() & strings.keys()):
            raise ValueError(f'{module}: written in another area too: {twice}')
        found |= strings
    return found
