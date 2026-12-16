"""Verified spelling and long-title aliases for cover lookup, data only (read by cover_titles.py).

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES), and no request holds it: covers are never a reason to convert
again. A game that gains an alias gets its box when a cover is next looked up for it (applying a cover converts nothing).
"""

# Verified spelling/long-title aliases; no images or local collection paths.
TITLE_ALIASES = {
    'castleofillusion': 'Castle of Illusion Starring Mickey Mouse',
    'aresshadegyoukoumd': 'A Ressha de Ikou MD',
    'sonicthehedgehogspinball': 'Sonic Spinball',
    # Arcade sets: MAME's title and the box's name differ, and a subtitle no longer stands for its absence there.
    'cyberpoliceeswat': 'E-Swat - Cyber Police',
    'powerdriftlinkversion': 'Power Drift',
}
