"""The reviewed per-dump tables of Super Nintendo cartridges: settings, Super Multitap games, authored routes.

What each table means is said where it is read: supernintendo.py, snes_multitap.py, snes_routes.py.

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES): each game's request holds what its conversion uses of these
tables (request_rows.py), so a row added, changed or removed converts that game again and no other, and a game without a row
is reached by no edit here. Data only: keep code and rules that reach every game out of this module.
"""

PROFILES = {
    # Super Mario World has no entry since 1.4.1: like any cartridge without one,
    # it gets the generic analysis (no Rust, no foreign function list).
    '7a8ffaf8bb549b400ec2f0bda9f3c0dbf5852c38618cdb21cd783c368383e2c7':
        {'id': 'super-scope-6', 'title': 'Super Scope 6', 'legacy_functions': False},
    '66871d66be19ad2c34c927d6b14cd8eb6fc3181965b6e517cb361f7316009cfb':
        {'id': 'zelda-alttp', 'title': 'The Legend of Zelda - A Link to the Past',
         'legacy_functions': False},
    '12b77c4bc9c1832cee8881244659065ee1d84c70c3d29e6eaf92e6798cc2ca72':
        {'id': 'super-metroid', 'title': 'Super Metroid', 'legacy_functions': False},
    '628147468c3539283197f58f03b94df49758a332831857481ea9cc31645f0527':
        {'id': 'donkey-kong-country', 'title': 'Donkey Kong Country',
         'legacy_functions': False, 'mapping': 'hirom'},
    '0ef6f4cce5a2273fa49fe1ce724e0048a8e39c91da6b00dbb693fe1ba909177d':
        {'id': 'super-castlevania-iv', 'title': 'Super Castlevania IV', 'legacy_functions': False},
    'bf16c3c867c58e2ab061c70de9295b6930d63f29f81cc986f5ecae03e0ad18d2':
        {'id': 'f-zero', 'title': 'F-Zero', 'legacy_functions': False},
    'b8f70a6e7fb93819f79693578887e2c11e196bdf1ac6ddc7cb924b1ad0be2d32':
        {'id': 'mega-man-x', 'title': 'Mega Man X', 'legacy_functions': False},
    '06d1c2b06b716052c5596aaa0c2e5632a027fee1a9a28439e509f813c30829a9':
        {'id': 'chrono-trigger', 'title': 'Chrono Trigger', 'legacy_functions': False,
         'mapping': 'hirom'},
    '4efab3f49cbe91ec77b6cba747ddfedfdc0b080c755a8b6ba51234f0676c000f':
        {'id': 'super-bomberman', 'title': 'Super Bomberman', 'legacy_functions': False,
         'mapping': 'hirom'},
    'a9e3e57d591e995e8e0dd228b619b6aed42205eaf55316fa8ff33f236b3a32b3':
        {'id': 'super-mario-all-stars', 'title': 'Super Mario All-Stars', 'legacy_functions': False},
    '979572fe92501a409207399817911d04438f4078bc6832cbc851e98eb2f1c2d2':
        {'id': 'popn-twinbee-pal', 'title': "Pop'n TwinBee", 'legacy_functions': False,
         'standard': 'pal', 'video_scope': 'standard_ppu'},
}

MULTITAP_GAMES: dict[str, dict] = {
    # Barkley Shut Up and Jam! (USA)
    'fe1ad128313b2b9a47f89cf0d95d4c0cc2cb35a817ac5d915ee6c4d98d47d675': {
        'title': 'Barkley Shut Up and Jam!', 'pads': 4, 'source': 'a community list of Super Multitap games (MiSTer forum thread)'},
    # Capcom's Soccer Shootout (USA)
    'fd5761f9dd1f2b87ad11df6085046d0dfcdc3a79139263e47b0cff707966ba51': {
        'title': "Capcom's Soccer Shootout", 'pads': 4, 'source': 'a community list of Super Multitap games (MiSTer forum thread)'},
    # Secret of Mana (USA): three players on a multitap
    '4c15013131351e694e05f22e38bb1b3e4031dedac77ec75abecebe8520d82d5f': {
        'title': 'Secret of Mana', 'pads': 3, 'source': 'the game\'s manual and its published descriptions (three players with a multitap)'},
    # The Super Bomberman series: the original takes four players with a tap, the later ones up to five (the host kit seats four, so
    # the tap's fifth pad stays unplugged). Super Bomberman 4 is the dump of the English translation (a patched ROM, its own SHA-256).
    # Source: the Wikipedia pages of the games ("Super Bomberman", "Super Bomberman 4", "Super Bomberman 5") and the one of the Super
    # Multitap, which names Super Bomberman as the game released with it; the MiSTer thread above lists Super Bomberman 2 and 3.
    '4efab3f49cbe91ec77b6cba747ddfedfdc0b080c755a8b6ba51234f0676c000f': {
        'title': 'Super Bomberman', 'pads': 4, 'source': 'Wikipedia (the game and the Super Multitap pages)'},
    '0a4b4a783a7faf6ada3e1326ecf85de77e8c2a171659b42a78a1fae43f806ca6': {
        'title': 'Super Bomberman 2', 'pads': 4, 'source': 'a community list of Super Multitap games (MiSTer forum thread) and Wikipedia'},
    '4bc9ae0ba1313bb35e4c5b71cc7962774f599b3e09efdaf2fa1d574ba8d5e153': {
        'title': 'Super Bomberman 4 (English translation of the Japanese game)', 'pads': 4, 'source': 'Wikipedia (the game page: up to five players)'},
    'b8ea7591bd957c67cc27955e00609f1d659db9ac91a9bd321750de2ab4d1d676': {
        'title': 'Super Bomberman 5 (Japan)', 'pads': 4, 'source': 'Wikipedia (the game page: up to five players)'},
}

ROUTES = {
    '82e39dfbb3e4fe5c28044e80878392070c618b298dd5a267e5ea53c8f72cc548': {
        'title': 'Star Fox (USA)', 'frames': 9000,
        'reaches': (
            'Start taps through title, controls and map; A taps pick Corneria and the briefing; '
            'Corneria flight from about frame 3,900 (direction cycle with B).'),
        'events': ((0, 0, 0), ('rep', 300, 200, 10, ((0, 8, 0), (4, 0, 0))),
             ('rep', 2200, 200, 8, ((0, 256, 0), (4, 0, 0))),
             ('rep', 4000, 540, 9,
              ((0, 128, 0), (6, 129, 0), (12, 128, 0), (18, 129, 0), (24, 128, 0), (30, 129, 0), (36, 128, 0),
               (42, 129, 0), (48, 128, 0), (54, 129, 0), (60, 128, 0), (66, 129, 0), (72, 128, 0), (78, 129, 0),
               (84, 128, 0), (90, 17, 0), (96, 16, 0), (102, 17, 0), (108, 16, 0), (114, 17, 0), (120, 16, 0),
               (126, 17, 0), (132, 16, 0), (138, 17, 0), (144, 16, 0), (150, 17, 0), (156, 16, 0), (162, 17, 0),
               (168, 16, 0), (174, 17, 0), (180, 64, 0), (186, 65, 0), (192, 64, 0), (198, 65, 0), (204, 64, 0),
               (210, 65, 0), (216, 64, 0), (222, 65, 0), (228, 64, 0), (234, 65, 0), (240, 64, 0), (246, 65, 0),
               (252, 64, 0), (258, 65, 0), (264, 64, 0), (270, 33, 0), (276, 32, 0), (282, 33, 0), (288, 32, 0),
               (294, 33, 0), (300, 32, 0), (306, 33, 0), (312, 32, 0), (318, 33, 0), (324, 32, 0), (330, 33, 0),
               (336, 32, 0), (342, 33, 0), (348, 32, 0), (354, 33, 0), (360, 144, 0), (366, 145, 0), (372, 144, 0),
               (378, 145, 0), (384, 144, 0), (390, 145, 0), (396, 144, 0), (402, 145, 0), (408, 144, 0),
               (414, 145, 0), (420, 144, 0), (426, 145, 0), (432, 144, 0), (438, 145, 0), (444, 144, 0),
               (450, 97, 0), (456, 96, 0), (462, 97, 0), (468, 96, 0), (474, 97, 0), (480, 96, 0), (486, 97, 0),
               (492, 96, 0), (498, 97, 0), (504, 96, 0), (510, 97, 0), (516, 96, 0), (522, 97, 0), (528, 96, 0),
               (534, 97, 0))),
             ('rep', 8860, 12, 7, ((0, 128, 0), (6, 129, 0))), (8944, 128, 0),
             ('rep', 8950, 12, 4, ((0, 17, 0), (6, 16, 0))), (8998, 17, 0))},
    'e134f20f6ee7d422d06faea6b1ae1e4101d1d0a200a0571d715d1cf23d959e8c': {
        'title': 'Star Fox 2 (USA)', 'frames': 12000,
        'reaches': (
            'Start taps to the pilot select and launch; B taps through the tutorial; the map, then '
            'a battle from about frame 7,300 (direction blocks with B).'),
        'events': ((0, 0, 0), ('rep', 240, 240, 11, ((0, 8, 0), (4, 0, 0))),
             ('rep', 3300, 90, 30, ((0, 1, 0), (4, 0, 0))),
             ('rep', 6000, 1920, 3,
              ((0, 16, 0), (30, 17, 0), (34, 16, 0), (60, 16, 0), (90, 17, 0), (94, 16, 0), (120, 16, 0),
               (150, 17, 0), (154, 16, 0), (180, 16, 0), (210, 17, 0), (214, 16, 0), (240, 128, 0), (270, 129, 0),
               (274, 128, 0), (300, 128, 0), (330, 129, 0), (334, 128, 0), (360, 128, 0), (390, 129, 0),
               (394, 128, 0), (420, 128, 0), (450, 129, 0), (454, 128, 0), (480, 32, 0), (510, 33, 0), (514, 32, 0),
               (540, 32, 0), (570, 33, 0), (574, 32, 0), (600, 32, 0), (630, 33, 0), (634, 32, 0), (660, 32, 0),
               (690, 33, 0), (694, 32, 0), (720, 64, 0), (750, 65, 0), (754, 64, 0), (780, 64, 0), (810, 65, 0),
               (814, 64, 0), (840, 64, 0), (870, 65, 0), (874, 64, 0), (900, 64, 0), (930, 65, 0), (934, 64, 0),
               (960, 144, 0), (990, 145, 0), (994, 144, 0), (1020, 144, 0), (1050, 145, 0), (1054, 144, 0),
               (1080, 144, 0), (1110, 145, 0), (1114, 144, 0), (1140, 144, 0), (1170, 145, 0), (1174, 144, 0),
               (1200, 96, 0), (1230, 97, 0), (1234, 96, 0), (1260, 96, 0), (1290, 97, 0), (1294, 96, 0),
               (1320, 96, 0), (1350, 97, 0), (1354, 96, 0), (1380, 96, 0), (1410, 97, 0), (1414, 96, 0),
               (1440, 160, 0), (1470, 161, 0), (1474, 160, 0), (1500, 160, 0), (1530, 161, 0), (1534, 160, 0),
               (1560, 160, 0), (1590, 161, 0), (1594, 160, 0), (1620, 160, 0), (1650, 161, 0), (1654, 160, 0),
               (1680, 80, 0), (1710, 81, 0), (1714, 80, 0), (1740, 80, 0), (1770, 81, 0), (1774, 80, 0),
               (1800, 80, 0), (1830, 81, 0), (1834, 80, 0), (1860, 80, 0), (1890, 81, 0), (1894, 80, 0))),
             ('rep', 11760, 60, 4, ((0, 16, 0), (30, 17, 0), (34, 16, 0))))},
    'c04d80b84514202ff319384ca20641eb0189e975eed5612915bd9c224b2ab30a': (
        {'name': 'authored', 'title': 'Stunt Race FX (USA)', 'frames': 6000,
         'reaches': (
             'Ten Start taps through the menus to Speed Trax; B held to accelerate from about frame '
             '3,000.'),
         'events': ((0, 0, 0), ('rep', 240, 240, 10, ((0, 8, 0), (4, 0, 0))), (3000, 1, 0))},
        # Two controllers: Game Selection > Battle Trax, car selection by pad 1 then pad 2,
        # Cotton Farm (split screen), both pads accelerate (B) and steer on opposite phases with
        # an A tap for the boost. Pad 1 is wrecked near frame 6,600 ("WIN" on pad 2's half), the
        # TRY AGAIN / CHANGE COURSE / CHANGE CAR menu follows; CHANGE COURSE, Toxic Desert, a second
        # split-screen race with the steering phases swapped until the end of the route.
        {'name': 'authored-2p', 'title': 'Stunt Race FX (USA), two players', 'frames': 12000,
         'reaches': (
             'Start taps to Game Selection; Down twice and Start pick Battle Trax; pad 1 then pad 2 pick '
             'a car; Cotton Farm split-screen race from about frame 1,800 (both pads drive, pad 1 wrecked '
             'near 6,600); CHANGE COURSE, Right and Start pick Toxic Desert for a second split-screen '
             'race from about frame 8,100.'),
         'events': ((0, 0, 0), (240, 8, 0), (244, 0, 0), (360, 8, 0), (364, 0, 0), (600, 8, 0), (604, 0, 0),
                    (840, 32, 0), (844, 0, 0), (860, 32, 0), (864, 0, 0), (900, 8, 0), (904, 0, 0),
                    (1020, 8, 0), (1024, 0, 0), (1110, 0, 8), (1114, 0, 0), (1350, 8, 0), (1354, 0, 0),
                    (1500, 8, 0), (1504, 0, 0),
                    ('rep', 1800, 240, 22,
                     ((0, 1, 1), (20, 1, 129), (50, 1, 1), (60, 65, 1), (90, 1, 1), (110, 1, 65), (140, 1, 1),
                      (150, 129, 1), (180, 1, 1), (200, 1, 257), (210, 1, 1))),
                    (7080, 0, 0), (7320, 32, 0), (7324, 0, 0), (7350, 8, 0), (7354, 0, 0),
                    (7600, 128, 0), (7604, 0, 0), (7650, 8, 0), (7654, 0, 0), (7890, 8, 0), (7894, 0, 0),
                    ('rep', 8130, 240, 16,
                     ((0, 1, 1), (20, 129, 1), (50, 1, 1), (60, 1, 65), (90, 1, 1), (110, 65, 1), (140, 1, 1),
                      (150, 1, 129), (180, 1, 1), (200, 257, 1), (210, 1, 1))))}),
    'bd763c1a56365c244be92e6cffefd318780a2a19eda7d5baf1c6d5bd6c1b3e06': {
        'title': "Super Mario World 2 - Yoshi's Island (USA)", 'frames': 9000,
        'reaches': (
            'Start, then A taps through the file select and intro; level 1-1 from about frame 4,000 '
            '(Right with A, Y and X).'),
        'events': ((0, 0, 0), (300, 8, 0), (304, 0, 0), ('rep', 700, 40, 83, ((0, 256, 0), (4, 0, 0))), (4000, 386, 0),
             (4025, 640, 0), (4050, 128, 0), (4075, 128, 0), (4100, 128, 0), (4125, 128, 0), (4150, 384, 0),
             (4175, 128, 0), (4200, 128, 0), (4225, 128, 0), (4250, 128, 0), (4275, 640, 0), (4300, 384, 0),
             (4325, 128, 0), (4350, 130, 0), (4375, 128, 0), (4400, 128, 0), (4425, 128, 0), (4450, 384, 0),
             (4475, 128, 0), (4500, 128, 0), (4525, 640, 0), (4550, 128, 0), (4575, 128, 0), (4600, 384, 0),
             (4625, 128, 0), (4650, 128, 0), (4675, 128, 0), (4700, 130, 0), (4725, 128, 0), (4750, 384, 0),
             (4775, 640, 0), (4800, 128, 0), (4825, 128, 0), (4850, 128, 0), (4875, 128, 0), (4900, 384, 0),
             (4925, 128, 0), (4950, 128, 0), (4975, 128, 0), (5000, 128, 0), (5025, 640, 0), (5050, 386, 0),
             ('rep', 5075, 25, 5, ((0, 128, 0),)), (5200, 384, 0), (5225, 128, 0), (5250, 128, 0), (5275, 640, 0),
             (5300, 128, 0), (5325, 128, 0), (5350, 384, 0), (5375, 128, 0), (5400, 130, 0), (5425, 128, 0),
             (5450, 128, 0), (5475, 128, 0), (5500, 384, 0), (5525, 640, 0), (5550, 128, 0), (5575, 128, 0),
             (5600, 128, 0), (5625, 128, 0), (5650, 384, 0), (5675, 128, 0), (5700, 128, 0), (5725, 128, 0),
             (5750, 130, 0), (5775, 640, 0), (5800, 384, 0), ('rep', 5825, 25, 5, ((0, 128, 0),)), (5950, 384, 0),
             (5975, 128, 0), (6000, 128, 0), (6025, 640, 0), (6050, 128, 0), (6075, 128, 0), (6100, 386, 0),
             ('rep', 6125, 25, 5, ((0, 128, 0),)), (6250, 384, 0), (6275, 640, 0), (6300, 128, 0), (6325, 128, 0),
             (6350, 128, 0), (6375, 128, 0), (6400, 384, 0), (6425, 128, 0), (6450, 130, 0), (6475, 128, 0),
             (6500, 128, 0), (6525, 640, 0), (6550, 384, 0), ('rep', 6575, 25, 5, ((0, 128, 0),)), (6700, 384, 0),
             (6725, 128, 0), (6750, 128, 0), (6775, 640, 0), (6800, 130, 0), (6825, 128, 0), (6850, 384, 0),
             ('rep', 6875, 25, 5, ((0, 128, 0),)), (7000, 384, 0), (7025, 640, 0), (7050, 128, 0), (7075, 128, 0),
             (7100, 128, 0), (7125, 128, 0), (7150, 386, 0), (7175, 128, 0), (7200, 128, 0), (7225, 128, 0),
             (7250, 128, 0), (7275, 640, 0), (7300, 384, 0), ('rep', 7325, 25, 5, ((0, 128, 0),)), (7450, 384, 0),
             (7475, 128, 0), (7500, 130, 0), (7525, 640, 0), (7550, 128, 0), (7575, 128, 0), (7600, 384, 0),
             ('rep', 7625, 25, 5, ((0, 128, 0),)), (7750, 384, 0), (7775, 640, 0), (7800, 128, 0), (7825, 128, 0),
             (7850, 130, 0), (7875, 128, 0), (7900, 384, 0), (7925, 128, 0), (7950, 128, 0), (7975, 128, 0),
             (8000, 128, 0), (8025, 640, 0), (8050, 384, 0), ('rep', 8075, 25, 5, ((0, 128, 0),)), (8200, 386, 0),
             (8225, 128, 0), (8250, 128, 0), (8275, 640, 0), (8300, 128, 0), (8325, 128, 0), (8350, 384, 0),
             ('rep', 8375, 25, 5, ((0, 128, 0),)), (8500, 384, 0), (8525, 640, 0), (8550, 130, 0), (8575, 128, 0),
             (8600, 128, 0), (8625, 128, 0), (8650, 384, 0), (8675, 128, 0), (8700, 128, 0), (8725, 128, 0),
             (8750, 128, 0), (8775, 640, 0), (8800, 384, 0), (8825, 128, 0), (8850, 128, 0), (8875, 128, 0),
             (8900, 130, 0), (8925, 128, 0), (8950, 384, 0), (8975, 128, 0))},
    '41b5561de9e4984276e52987ea46c5f4fa8526d8141c70c738875a9eb9fe9d70': {
        'title': 'Vortex (USA)', 'frames': 8000,
        'reaches': (
            'Start taps through the menus; the first mission from about frame 2,800 (directions '
            'with B and A).'),
        'events': ((0, 0, 0), ('rep', 240, 240, 10, ((0, 8, 0), (4, 0, 0))), (3000, 385, 0), (3030, 128, 0),
             (3060, 129, 0), (3090, 128, 0), (3120, 129, 0), (3150, 128, 0), (3180, 65, 0), (3210, 64, 0),
             (3240, 65, 0), (3270, 272, 0), (3300, 17, 0), (3330, 16, 0), (3360, 33, 0), (3390, 32, 0),
             (3420, 33, 0), (3450, 128, 0), (3480, 129, 0), (3510, 128, 0), (3540, 321, 0), (3570, 64, 0),
             (3600, 65, 0), (3630, 0, 0), (3660, 1, 0), (3690, 0, 0), (3720, 129, 0), (3750, 128, 0),
             (3780, 129, 0), (3810, 384, 0), (3840, 129, 0), (3870, 128, 0), (3900, 65, 0), (3930, 64, 0),
             (3960, 65, 0), (3990, 16, 0), (4020, 17, 0), (4050, 16, 0), (4080, 289, 0), (4110, 32, 0),
             (4140, 33, 0), (4170, 128, 0), (4200, 129, 0), (4230, 128, 0), (4260, 65, 0), (4290, 64, 0),
             (4320, 65, 0), (4350, 256, 0), (4380, 1, 0), (4410, 0, 0), (4440, 129, 0), (4470, 128, 0),
             (4500, 129, 0), (4530, 128, 0), (4560, 129, 0), (4590, 128, 0), (4620, 321, 0), (4650, 64, 0),
             (4680, 65, 0), (4710, 16, 0), (4740, 17, 0), (4770, 16, 0), (4800, 33, 0), (4830, 32, 0),
             (4860, 33, 0), (4890, 384, 0), (4920, 129, 0), (4950, 128, 0), (4980, 65, 0), (5010, 64, 0),
             (5040, 65, 0), (5070, 0, 0), (5100, 1, 0), (5130, 0, 0), (5160, 385, 0), (5190, 128, 0),
             (5220, 129, 0), (5250, 128, 0), (5280, 129, 0), (5310, 128, 0), (5340, 65, 0), (5370, 64, 0),
             (5400, 65, 0), (5430, 272, 0), (5460, 17, 0), (5490, 16, 0), (5520, 33, 0), (5550, 32, 0),
             (5580, 33, 0), (5610, 128, 0), (5640, 129, 0), (5670, 128, 0), (5700, 321, 0), (5730, 64, 0),
             (5760, 65, 0), (5790, 0, 0), (5820, 1, 0), (5850, 0, 0), (5880, 129, 0), (5910, 128, 0),
             (5940, 129, 0), (5970, 384, 0), (6000, 129, 0), (6030, 128, 0), (6060, 65, 0), (6090, 64, 0),
             (6120, 65, 0), (6150, 16, 0), (6180, 17, 0), (6210, 16, 0), (6240, 289, 0), (6270, 32, 0),
             (6300, 33, 0), (6330, 128, 0), (6360, 129, 0), (6390, 128, 0), (6420, 65, 0), (6450, 64, 0),
             (6480, 65, 0), (6510, 256, 0), (6540, 1, 0), (6570, 0, 0), (6600, 129, 0), (6630, 128, 0),
             (6660, 129, 0), (6690, 128, 0), (6720, 129, 0), (6750, 128, 0), (6780, 321, 0), (6810, 64, 0),
             (6840, 65, 0), (6870, 16, 0), (6900, 17, 0), (6930, 16, 0), (6960, 33, 0), (6990, 32, 0),
             (7020, 33, 0), (7050, 384, 0), (7080, 129, 0), (7110, 128, 0), (7140, 65, 0), (7170, 64, 0),
             (7200, 65, 0), (7230, 0, 0), (7260, 1, 0), (7290, 0, 0), (7320, 385, 0), (7350, 128, 0),
             (7380, 129, 0), (7410, 128, 0), (7440, 129, 0), (7470, 128, 0), (7500, 65, 0), (7530, 64, 0),
             (7560, 65, 0), (7590, 272, 0), (7620, 17, 0), (7650, 16, 0), (7680, 33, 0), (7710, 32, 0),
             (7740, 33, 0), (7770, 128, 0), (7800, 129, 0), (7830, 128, 0), (7860, 321, 0), (7890, 64, 0),
             (7920, 65, 0), (7950, 0, 0), (7980, 1, 0))},
    '3994e7dc9f86d2dd06bc0bb431567d3e7c83eff1d89e2f10bb0cc5a400e762b0': {
        'title': 'Dirt Racer (Europe)', 'frames': 7000,
        'reaches': (
            'Start taps, Down and Start into Cup, then Start and A alternating; the first race from '
            'about frame 2,400.'),
        'events': ((0, 0, 0), ('rep', 240, 240, 4, ((0, 8, 0), (4, 0, 0))), (1300, 32, 0), (1304, 0, 0), (1400, 8, 0),
             (1408, 0, 0), ('rep', 1600, 240, 22, ((0, 8, 0), (6, 0, 0), (120, 256, 0), (126, 0, 0))), (6880, 8, 0),
             (6886, 0, 0))},
}
