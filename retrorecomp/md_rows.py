"""The reviewed per-dump tables of Mega Drive cartridges (also read by the 32X): settings, adapters, EEPROM boards.

Headerless dumps have their own data module, megadrive_cartridges.py.

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES): each game's request holds what its conversion uses of these
tables (request_rows.py), so a row added, changed or removed converts that game again and no other, and a game without a row
is reached by no edit here. Data only: keep code and rules that reach every game out of this module.
"""

PROFILES = {
    '46160baa06362c711c9f1a5017cb7371026444936c8af5e93a78996cf32ff2a6':
        {'id': 'sonic', 'title': 'Sonic the Hedgehog', 'prefix': 'sonic', 'sonic': True},
    '85c1cbf2eb0a40d1c33dbe05576676381995c4fdab70726e7ea0aa50016eafa7':
        {'id': 'columns', 'title': 'Columns', 'prefix': 'game', 'sonic': False,
         'legacy_region_mask': 1},
    'e9f5340ecf8151253eb6fcda136c4d4d8940e373340ce2eeb2bf24f9f6c1004d':
        {'id': 'golden-axe', 'title': 'Golden Axe', 'prefix': 'game', 'sonic': False,
         'legacy_region_mask': 1},
    '2d535ff7eda650a64a9093ba6fabf8d5ac87801b898a76b591db41a1c8e47c4f':
        {'id': 'castle-of-illusion', 'title': 'Castle of Illusion', 'prefix': 'game', 'sonic': False,
         'legacy_region_mask': 4},
    # Empty region field; exact image matched to the Libretro/No-Intro Japan
    # record (CRC 8A5ED856, SHA1 0BD83099EDD3938A0F127ED399CB01046E36AC32).
    # https://github.com/libretro/libretro-database/blob/master/metadat/no-intro/Sega%20-%20Mega%20Drive%20-%20Genesis.dat
    'bd412e0c8861db976e3ed7ded7389080e54fc29895e4325295297786fdac519e':
        {'id': 'alex-kidd-japan', 'title': 'Alex Kidd - Tenkuu Majou', 'prefix': 'game', 'sonic': False,
         'legacy_region_mask': 1},
    '7f6f00dbe774cee92cb91d0f1d26e898a199e5a5a8b77bf199a1b7f8a0d44b7b':
        {'id': 'menacer', 'title': 'Menacer 6-Game Cartridge', 'prefix': 'game', 'sonic': False},
    'cd2fbb02b42cb0f4e26b4aa5fa1c79ba798c48233ae4e02e19012b08c6848071':
        {'id': 't2-arcade', 'title': 'T2 - The Arcade Game', 'prefix': 'game', 'sonic': False},
    '121b5e2a0fc03816dc5d42e3069ef41120efc9a7d3728363c91449e762e7b7cc':
        {'id': 'aladdin-japan', 'title': 'Aladdin', 'prefix': 'game', 'sonic': False},
    '4a314edbfee92282850fe95c4c764921916efd9d3c2277fdec2581279b1369b1':
        {'id': 'streets-of-rage-2', 'title': 'Streets of Rage 2', 'prefix': 'game', 'sonic': False},
    'd2163f1cc7a200075e1129f038a245c421688e2d62afca9934fedeffdf833cf5':
        {'id': 'revenge-of-shinobi', 'title': 'The Revenge of Shinobi', 'prefix': 'game', 'sonic': False},
    '549b1731062c24195ae7fa8ca84ad34ae5bfa2972c9eb2535df880d06880ea86':
        {'id': 'gunstar-heroes-japan', 'title': 'Gunstar Heroes', 'prefix': 'game', 'sonic': False},
    '48b280520c4f1b36d43a252d4a137443a714f78832e17b729811ac0d28eefef7':
        {'id': 'ecco', 'title': 'Ecco the Dolphin', 'prefix': 'game', 'sonic': False},
    'deae2e33345244707c62dbc8ed1b087899463e67e217843a4b6c8b4d9c8b47c4':
        {'id': 'desert-strike', 'title': 'Desert Strike - Return to the Gulf', 'prefix': 'game', 'sonic': False},
    # A row replaces what the header says: a dump whose device field ($190) holds '6' needs `six_buttons` here too (the next three do).
    'eb19bda4982366a2fd43d65ab8a7f9709d83a8cc902c14a682c088c16359c263':
        {'id': 'beyond-oasis', 'title': 'Beyond Oasis', 'prefix': 'game', 'sonic': False,
         'six_buttons': True},
    'ec6cee3af3cc7cc6113d1443d5b5c27f18c2506d5ef61a453a42d6655c5e07c4':
        {'id': 'comix-zone-japan', 'title': 'Comix Zone', 'prefix': 'game', 'sonic': False,
         'six_buttons': True},
    'f8feee8e3f2768bec97419c3b278a87827e248fa4d5ae35a1af46a14366c6856':
        {'id': 'contra-hard-corps', 'title': 'Contra - Hard Corps', 'prefix': 'game', 'sonic': False,
         'six_buttons': True},
    '697af64f489935f9d2ca5f1b89b2467c042a0113edfbe913e354f4765ce221e0':
        {'id': 'dynamite-headdy', 'title': 'Dynamite Headdy', 'prefix': 'game', 'sonic': False},
    '040b833996c84e1ac30711287f38c0264c4370cd45fa4d30138e6e972c4d50bc':
        {'id': 'rocket-knight-japan', 'title': 'Rocket Knight Adventures', 'prefix': 'game', 'sonic': False},
    'ae07a6fd26590571d4bfc73b678e1aa38cb1a1466cf93f3af3714a45cad4bf60':
        {'id': 'street-fighter-2-japan', 'title': "Street Fighter II' Plus - Champion Edition", 'prefix': 'game', 'sonic': False},
    '1950560594416d2bba700c05c6ce21591647c59863fa4afe2d10f871f290679d':
        {'id': 'thunder-force-4-japan', 'title': 'Thunder Force IV', 'prefix': 'game', 'sonic': False},
    '65ea2386f5f4eda45335d8298ab30bc19d38b9bd5483ffa592818b645c14c163':
        {'id': 'toejam-and-earl', 'title': 'ToeJam & Earl', 'prefix': 'game', 'sonic': False},
    '8d167aa613cbc17377314c920642a9d7bc8d4204eead3cfbc84dbc23c86a6e09':
        {'id': 'vectorman', 'title': 'Vectorman', 'prefix': 'game', 'sonic': False},
    '6b2ac36f624f914ad26e32baa87d1253aea9dcfc13d2a5842ecdd2bd4a7a43b9':
        {'id': 'wonder-boy-monster-world', 'title': 'Wonder Boy in Monster World', 'prefix': 'game', 'sonic': False},
    '193bc4064ce0daf27ea9e908ed246d87ec576cc294833badebb590b6ad8e8f6b':
        {'id': 'sonic-2', 'title': 'Sonic the Hedgehog 2', 'prefix': 'game', 'sonic': False},
    'c452d3306a1f2f040f6b04ce876c6cd14cb1c5d072ff41ba791bbd3797fe9113':
        {'id': 'earthworm-jim-pal', 'title': 'Earthworm Jim', 'prefix': 'game', 'sonic': False,
         'standards': ('pal',)},
    'e8d4514ebcb91e09ffa636268660e7b3e24317e95179c3a9572f58c40866b747':
        {'id': 'mortal-kombat-2', 'title': 'Mortal Kombat II', 'prefix': 'game', 'sonic': False,
         'six_buttons': True},
    'c7a609019b1f052bcee6204a3a09ea77a5150a748de90b51382fedf4df207848':
        {'id': 'road-rash-2', 'title': 'Road Rash II', 'prefix': 'game', 'sonic': False},
    '3802900c87d0c62cfd0f75f9922f16713f30c7616843af6c946995451040234c':
        {'id': 'shining-force-2-pal', 'title': 'Shining Force II', 'prefix': 'game', 'sonic': False,
         'standards': ('pal',)},
    # The header names the ordinary pad only ('J'). The game's own code reads the other: the routine at $4BEA6 pulses TH four times, tests
    # the third low read for the six-button pad's mark, then takes X, Y, Z and Mode (read on 27 December 2026).
    'fa8d80b0646fe463bea669c14590ddbfe0a55142ae924098503185b864cc66a4':
        {'id': 'wwf-royal-rumble', 'title': 'WWF Royal Rumble', 'prefix': 'game', 'sonic': False,
         'six_buttons': True},
}

# Codemasters' J-Cart dumps, keyed by SHA-256 (reviewed 17 November 2026 against MAME's jcart.cpp list of J-Cart games; each
# dump's code addresses $38FFFE or $3FFFFE). The value is the title, for the review only.
JCART_DUMPS = {
    '6e21848dd36d9a5843c73875f0a3eb59a23981d3d31a17c824664dc963ed7fa8': 'Pete Sampras Tennis (USA)',
    '533b0fbd59f720d4a8db17fe80887730d2a3d8e32751236dc2953958619b41b9': 'Sampras Tennis 96 (USA)',
    '57fa3662f589929d180648090104f8c802894602a6f660755121cb44918f382c': 'Micro Machines 2 - Turbo Tournament (USA)',
    '43e68f99620bb3dd0ff3b28d232ae43c5b6489716c4cde09725ab4b71704937e': 'Micro Machines Military (USA)',
    '77ff023aa9f88aeb1605d3060b1331b816752b12b64ff2fe95d4a9f3c5dff946': 'Micro Machines Turbo Tournament 96 (USA)',
    '78705e4d3c91c8dc078fb61a08bf37c9c8e2f7ee9e9b13ddfe8279e54e6e9c6b': 'Super Skidmarks (USA)',
}

# Team Player games whose header does not declare it (no '4' at $190), keyed by SHA-256; each entry is checked by a session
# log in which the game reads players 3 and 4 through the Team Player.
TEAM_PLAYER_DUMPS = {
    '473f66ab64bdcf4a3460c583cdc06c473d0a47a47f28091809225852cd9653b2': 'Gauntlet IV (USA)',
}

# Chip and wiring family are different capabilities. In particular, the
# original X24C01 uses a seven-bit address command, not the 24Cxx device byte.
EEPROM_PRODUCTS = {
    'T-12046': ('X24C01', 'sega'),
    'T-12053': ('X24C01', 'sega'),
    'T-81033': ('X24C02', 'acclaim_16m'),
    'T-081326': ('X24C02', 'acclaim_16m'),
    'T-81406': ('24C04', 'acclaim_32m'),
}
