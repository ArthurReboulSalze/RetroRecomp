"""Verified spelling and long-title aliases for cover lookup, data only (read by cover_titles.py).

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES), and no request holds it: covers are never a reason to convert
again. A game that gains an alias gets its box when a cover is next looked up for it (applying a cover converts nothing).
"""

# Verified spelling/long-title aliases; no images or local collection paths.
TITLE_ALIASES = {
    'castleofillusion': 'Castle of Illusion Starring Mickey Mouse',
    'aresshadegyoukoumd': 'A Ressha de Ikou MD',
    'sonicthehedgehogspinball': 'Sonic Spinball',
    'dungeonsanddragons': 'Dungeons & Dragons Computer Fantasy Game',      # Mattel's LCD handheld (libretro, Handheld Electronic Game)
}

# Arcade boards only: MAME's title and the box's name differ, and a subtitle does not stand for its absence there.
ARCADE_TITLE_ALIASES = {
    'cyberpoliceeswat': 'E-Swat - Cyber Police',
    'powerdriftlinkversion': 'Power Drift',
}
