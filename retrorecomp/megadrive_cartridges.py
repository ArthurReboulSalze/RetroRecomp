"""What is known of a few Mega Drive dumps whose header cannot say it, as data (megadrive_rom reads it).

Each entry is a number or a name about one exact dump, by the SHA-256 of its plain image; never ROM bytes. The header
stays the rule (megadrive_rom.is_megadrive): a dump enters here only when no rule of the header can recognise it.

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES): a game's request holds its own row (request_rows.py).
"""

# Commercial dumps without a header at $100: converted with this title and these regions (the mask of
# megadrive_rom.megadrive_regions; 4: the Americas, NTSC).
HEADERLESS = {
    # Accolade, unlicensed (1990): exception stubs where the header would be. Made for consoles without TMSS.
    'b9c2618d70beb245a10b4f90852be3c8d88f265a6b830a202a3dfedb571782f3':
        {'id': 'ishido', 'title': 'Ishido - The Way of Stones', 'regions': 4},
    # Ballistic (Accolade), unlicensed (1991): its header starts 8 bytes late.
    'e288f1b5896a8e833272e869b91566c7ac166a43389e61a8b882282b8413253b':
        {'id': 'onslaught', 'title': 'Onslaught', 'regions': 4},
}

# Unfinished programs without a header, recognised so that the refusal says what they are.
PROTOTYPES_WITHOUT_HEADER = frozenset((
    'e92de132b0e1d0aa418f1875b2769512a0e25bcd29743cb23d1cac4d296cac0b',    # Frog Dude
    '183a9b38e8fba1fade37c5f1b856437e57c77a50f6b49f65ea79f96a08e41dff',    # Zombie High
))
