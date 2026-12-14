"""The per-game gun tables, data only (stamps after 1.15.0; Arthur, 7 December 2026).

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES): each game's request holds its own row instead
(peripherals.request_row), so a row added or changed converts that game again and no other, and a game without a gun is
reached by no edit here. peripherals.py, guns16.py and psx_guns.py, which are game inputs, read these rows and hold everything that
acts on them: keep code and rules that reach every game out of this module.

A field a row does not give has the default of its class (peripherals.LightPhaserGame, guns16.GunGame). The dumps (`crcs`,
the SHA-256 keys), the disc numbers and the file names say which game a row is; they are not part of its request.
"""

# Master System Light Phaser cartridges. Identities: MEKA's verified software database and Genesis Plus GX's SMS cartridge
# table (docs/LIGHT_PHASER.md). Another dump of a title is known by its file name.
LIGHT_PHASER = (
    {'title': 'Assault City', 'crcs': (0x861B6E79,)},
    {'title': 'Gangster Town', 'crcs': (0x5FC74D2A,), 'hcounter_offset': 16},
    # C5083000 is a documented, working overdump; preserve the supplied ROM.
    {'title': 'Hang-On & Safari Hunt', 'crcs': (0xE167A561, 0xA120B77F, 0x91E93385, 0xC5083000)},
    {'title': 'Laser Ghost', 'crcs': (0x0CA95637,), 'trigger_on_p2': True},
    {'title': 'Marksman Shooting & Trap Shooting', 'crcs': (0xE8EA842C,)},
    {'title': 'Marksman Shooting / Trap Shooting / Safari Hunt', 'crcs': (0xE8215C2E,)},
    {'title': 'Missile Defense 3-D', 'crcs': (0xFBE5CFBB, 0x43DEF05D, 0xE79BB689), 'hcounter_offset': 22},
    {'title': 'Operation Wolf', 'crcs': (0x205CAAE8, 0x23283F37)},
    {'title': 'Rambo III', 'crcs': (0xDA5A7013,)},
    {'title': 'Rescue Mission', 'crcs': (0x79AC8E7F,)},
    {'title': 'Shooting Gallery', 'crcs': (0x4B051022,)},
    {'title': 'Space Gun', 'crcs': (0xA908CFF5,)},
    {'title': 'Wanted', 'crcs': (0x5359762D,), 'hcounter_offset': 16},
    {'title': '3D Gunner', 'crcs': (0x56DCB2D4,), 'hcounter_offset': 20},
    # SMS Power's peripheral catalogue and authors' manuals document these.
    # Selection is not a claim of gameplay qualification for these programs.
    {'title': 'Die Hard 2', 'crcs': ()},  # Unreleased; no verified ROM identity yet.
    {'title': 'Color & Switch Test', 'crcs': (0x7253C3EC,)},  # Sega diagnostic cartridge.
    {'title': 'Porkpolis', 'crcs': ()},
    {'title': 'Shootagem', 'crcs': ()},
    {'title': 'Shooting Stars', 'crcs': ()},
    {'title': 'SMS-A-Sketch 1.2', 'crcs': ()},
)
# A dump that takes no Light Phaser whatever its name says: the two editions of the game have different peripherals.
LIGHT_PHASER_NOT = (0x0BD8DA96,)
# Other file names (letters and digits only, without what is in brackets) of a title above, and what the whole name must also
# say for the gun to be given, None for nothing more.
LIGHT_PHASER_NAMES = {
    'assaultcity': ('Assault City', r'light[ _-]*phaser'),
    # Light-gun support was added in 1.2. Do not tag older/bare filenames.
    'smsasketch': ('SMS-A-Sketch 1.2', r'\b(?:v|version\s*)?1[._]2\b'),
    'safarihunt': ('Hang-On & Safari Hunt', None),
    'marksmanshooting': ('Marksman Shooting & Trap Shooting', None),
    'trapshooting': ('Marksman Shooting & Trap Shooting', None),
    'rambo3': ('Rambo III', None),
    'shootingg': ('Shooting Gallery', None),
    'm4padchk': ('Color & Switch Test', None),
}

# The Super Nintendo cartridges built for the Konami Justifier, keyed by the dump (`Rom.sha256`, without a copier header),
# never by a name: the guns the game takes and the sensor's offsets from the beam. Its other regional dumps take no gun
# until someone adds them with their own SHA-256.
SNES_JUSTIFIER = {
    # Lethal Enforcers (USA). Two guns: its box and manual offer two players with a second Justifier chained to the first.
    '3bc5f296c3dbee012e93a5cf25568f9288ce87b34d74085401a560350eaca03f':
        {'system': 'snes', 'title': 'Lethal Enforcers', 'device': 'justifier', 'guns': 2},
}

# Super Scope cartridges whose own sight does not sit on the aim with the gun's usual latch (H = x + 40, V = y + 1), keyed by
# the dump: the offsets put the cartridge's sight on the pointer. Measured by shooting known positions and reading where the
# cartridge draws its sight. A cartridge that calibrates itself needs none.
SNES_SCOPE = {
    # T2 - The Arcade Game (USA): no calibration of its own; without these its sight sat 3 dots right of and 8 lines below.
    '365f10f9d9f68cc59e769eeb451c417e1ff7415022a625de9976a3b924c0bd61':
        {'system': 'snes', 'title': 'T2 - The Arcade Game', 'device': 'super_scope', 'x_offset': -3, 'y_offset': -8,
         'optional': True},
}

# The Mega Drive and Super Nintendo gun cartridges, by CRC-32, else by the file's name (the title).
# Where the Mega Drive's numbers come from (looked up on 3 December 2026 in the history of release 0.20.0): Eke-Eke's hardware
# notes (gen_lightgun.pdf, the link of docs/GUNS_16BIT.md), which give 0x52, 0x84 and 0x44 for the H counter, 8 and 16 lines
# for T2 and Body Count, and 0x18 for Lethal Enforcers II. The 0x52 and the Menacer's scale (289 of 320, gun16.h) are also
# measured by us, on the Menacer 6-Game Cartridge; the others are not.
CARTRIDGES = (
    {'system': 'md', 'title': 'Menacer 6-Game Cartridge', 'device': 'menacer', 'crcs': (0x936B85F7,), 'x_offset': 0x52},
    # The dumps of each Mega Drive title as MAME 0.289 lists them (hash/megadriv.xml): the first one is the one that was tried,
    # a renamed file keeps its gun.
    {'system': 'md', 'title': 'T2 - The Arcade Game', 'device': 'menacer', 'crcs': (0xA1264F17, 0x5E6FE52C, 0x94255703),
     'x_offset': 0x84, 'y_offset': 8, 'optional': True},                                          # World, Japan, a prototype
    {'system': 'md', 'title': 'Body Count', 'device': 'menacer',
     'crcs': (0x3575A030, 0x649607D1, 0xB4FFB6CE, 0xC5FED897, 0x66CA4E71, 0x6ABC6E77, 0x8965213F),
     'x_offset': 0x44, 'y_offset': 16, 'optional': True},                                         # Europe, Brazil, five prototypes
    # The two Mega Drive Justifier games read two guns, the second chained to the first (« 2 players gun & gun » checked on
    # Lethal Enforcers, the European dump CA2BF99D, by the md specialist, 28 Nov 2026; Gun Fighters by the catalogue and the series).
    {'system': 'md', 'title': 'Lethal Enforcers', 'device': 'justifier',
     'crcs': (0xCA2BF99D, 0x51D9A84A, 0xF25F1E49, 0xF4010503), 'guns': 2},                        # Europe, USA, Japan, a prototype
    {'system': 'md', 'title': 'Lethal Enforcers II - Gun Fighters', 'device': 'justifier', 'crcs': (0x4BFE045C, 0xE5FDD28B),
     'x_offset': 0x18, 'guns': 2},                                                                # Europe, USA
    {'system': 'snes', 'title': 'Super Scope 6', 'device': 'super_scope', 'crcs': (0xB141EA99,)},
    {'system': 'snes', 'title': "Yoshi's Safari", 'device': 'super_scope'},
    {'system': 'snes', 'title': 'Yoshi no Road Hunting', 'device': 'super_scope'},
    {'system': 'snes', 'title': 'Battle Clash', 'device': 'super_scope'},
    {'system': 'snes', 'title': "Metal Combat - Falcon's Revenge", 'device': 'super_scope'},
    {'system': 'snes', 'title': 'Bazooka Blitzkrieg', 'device': 'super_scope'},
    {'system': 'snes', 'title': 'Destructive', 'device': 'super_scope'},
    {'system': 'snes', 'title': 'X Zone', 'device': 'super_scope'},
    {'system': 'snes', 'title': 'T2 - The Arcade Game', 'device': 'super_scope', 'optional': True},
    {'system': 'snes', 'title': 'Tin Star', 'device': 'super_scope', 'optional': True},
    {'system': 'snes', 'title': 'Lamborghini American Challenge', 'device': 'super_scope', 'optional': True},
)
# Other file names (letters and digits only) of a cartridge above, by machine.
CARTRIDGE_NAMES = {
    'md': {name: 'Menacer 6-Game Cartridge' for name in ('menacer', 'menacer6in1', 'menacer6gamecartridge')},
}

# The Mega-CD discs that read a gun on port 2, keyed by the number of the disc's header, without what follows it (T-95035 is
# Snatcher's in the US and in Europe). The device and the word "optional" are those of MAME 0.289's list (hash/megacd.xml,
# CC0). A header's own list of devices says `G` on four of the five discs of the maintainer's library and not on Snatcher, and
# never which gun: it is checked against this table, it fills none of it. "Menacer or Justifier" in MAME's list: the Menacer.
# THE NUMBERS (x_offset, y_offset, x_scale) ARE OURS, measured on 3 December 2026 on the interpreting machine (docs/MEGACD.md):
# scripted aims at known places, first with no offset at all, and the numbers that put the game's own hit mark where the aim
# was. A disc that could not be measured has none: the sensor's plain answer. Headers read: MEGACD_READ.
_MAD_DOG = {'system': 'megacd', 'title': 'Mad Dog McCree', 'device': 'menacer', 'x_offset': 48, 'x_scale': 320, 'optional': True}
_ENFORCERS = {'system': 'megacd', 'title': 'Lethal Enforcers', 'device': 'justifier', 'guns': 2, 'optional': True}
MEGACD = {
    'T-11105': _MAD_DOG,                               # the disc's own number: MAME's list has T-111015
    'T-111015': _MAD_DOG,
    'T-111065': {'system': 'megacd', 'title': 'Mad Dog II - The Lost Gold', 'device': 'menacer', 'x_offset': 70,
                 'y_offset': 20, 'x_scale': 301, 'optional': True},
    'T-111045': {'system': 'megacd', 'title': 'Who Shot Johnny Rock?', 'device': 'menacer', 'x_offset': 57,
                 'y_offset': 30, 'x_scale': 320, 'optional': True},
    # Not measured: the game calibrates itself.
    'T-95035': {'system': 'megacd', 'title': 'Snatcher', 'device': 'justifier', 'optional': True},
    # Not measured: held back (MEGACD_HELD), then no disc here.
    'T-162055': {'system': 'megacd', 'title': 'Corpse Killer', 'device': 'menacer', 'optional': True},
    'T-111055': {'system': 'megacd', 'title': 'Crime Patrol', 'device': 'menacer', 'optional': True},
    'T-95015': _ENFORCERS,
    'T-95014': _ENFORCERS,
    'T-95025': {'system': 'megacd', 'title': 'Lethal Enforcers II - Gun Fighters', 'device': 'justifier', 'guns': 2,
                'optional': True},
    'T-95034': {'system': 'megacd', 'title': 'Lethal Enforcers II - The Western', 'device': 'justifier', 'guns': 2,
                'optional': True},
}
# Known to read a gun, and converted with two pads all the same: the reason.
MEGACD_HELD = {'T-162055': 'with the Menacer the game stops answering (frame 3,096 when the trigger skips a film, near 5,700 without a shot); with two pads it ran 7,500 frames'}
MEGACD_READ = ('T-162055', 'T-11105', 'T-111065', 'T-111045', 'T-95035')          # the maintainer's discs, 3 December 2026

# PlayStation discs by serial (psx_guns.py says what the fields and the evidence words mean).
PAD, GUNCON, JUSTIFIER = 'pad', 'guncon', 'justifier'          # the words of the rows; psx_guns.py gives each its number
# serial: (port 1, port 2, evidence, title)
PSX_GUNS = {
    # Tested on 28 November 2026 (the player's own disc): a shot aimed at the menu's Mission 1 panel starts Mission 1, one aimed at
    # its Mission 2 panel starts Mission 2. With the GunCon the same aim never selected Mission 2: the game reads the Justifier.
    'SLUS-00503': (JUSTIFIER, PAD, 'tested', 'Maximum Force (USA)'),
    # Listed: serials from Beetle's Redump table (database/psx_games.inc), devices from the games' own packaging. Two guns where the
    # game takes a second GunCon on port 2; a second Justifier plugs into the first one (not modelled), so those stay one gun.
    'SLUS-00405': (GUNCON, PAD, 'listed', 'Time Crisis (USA)'),
    'SLUS-01336': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (USA)'),
    'SLUS-00481': (GUNCON, GUNCON, 'listed', 'Point Blank (USA)'),
    'SLUS-00796': (GUNCON, GUNCON, 'listed', 'Point Blank 2 (USA)'),
    'SLUS-01354': (GUNCON, GUNCON, 'listed', 'Point Blank 3 (USA)'),
    'SLUS-00654': (GUNCON, PAD, 'listed', 'Elemental Gearbolt (USA)'),
    'SLUS-00293': (JUSTIFIER, PAD, 'listed', 'Lethal Enforcers I & II (USA)'),
    'SLUS-00335': (JUSTIFIER, PAD, 'listed', 'Crypt Killer (USA)'),
    # Tested on 3 December 2026 (the player's own disc): with the Justifier in port 1 the game starts its Die Hard 2 part (the shooter)
    # at once, with the pad its Die Hard part (the garage level). A mixed game: CHOICE below, the pad first.
    'SLUS-00119': (JUSTIFIER, PAD, 'tested', 'Die Hard Trilogy (USA)'),
    # Die Hard Trilogy 2: the gun in port 2, beside the pad in port 1. Tested on 3 December 2026 (the player's own USA disc): with a
    # GunCon in port 1 it stops at « Unsupported controller in controller port 1. Please insert either a standard controller or
    # DualShock into controller port 1 ». Batocera's light-gun spreadsheet (wiki.batocera.org, emulators:light_gun_game_spreadsheet,
    # read on 3 December 2026): « Gun scenes only (gun in port 2) »; its packaging and Wikipedia's GunCon page: the GunCon.
    'SLUS-01015': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (USA)'),
    # The other editions of the same games (serials and titles from Beetle's database/psx_games.inc at b76bfc5, Redump DAT 10974;
    # where a row names two serials, both are listed). Japanese titles: GunBullet is Point Blank, Gunbarl Point Blank 2, Gunbalina
    # Point Blank 3, Henry Explorers Crypt Killer.
    'SLES-01001': (JUSTIFIER, PAD, 'listed', 'Maximum Force (Europe) (En,Fr,Es,It)'),
    'SCES-00657': (GUNCON, PAD, 'listed', 'Time Crisis (Europe) (En,Fr,De)'),
    'SLPS-00666': (GUNCON, PAD, 'listed', 'Time Crisis (Japan)'),
    'SLPS-91087': (GUNCON, PAD, 'listed', 'Time Crisis (Japan)'),
    'SLPS-00635': (GUNCON, PAD, 'listed', 'Time Crisis (Japan) (Time Crisis + GunCon)'),
    'SCES-02776': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (Europe) (En,Fr,De,Es,It)'),
    'SCPS-45514': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (Japan, Asia)'),
    'SLPS-03188': (GUNCON, PAD, 'listed', 'Time Crisis - Project Titan (Japan, Asia)'),
    'SCES-00886': (GUNCON, GUNCON, 'listed', 'Point Blank (Europe) (En,Fr,De)'),
    'SLPS-00930': (GUNCON, GUNCON, 'listed', 'GunBullet (Japan)'),
    'SLPS-91147': (GUNCON, GUNCON, 'listed', 'GunBullet (Japan) (Rev 1)'),
    'SLPS-00929': (GUNCON, GUNCON, 'listed', 'GunBullet (Japan) (GunBullet + GunCon)'),
    'SCES-02180': (GUNCON, GUNCON, 'listed', 'Point Blank 2 (Europe, Australia) (En,Fr,De,Es,It)'),
    'SCPS-45299': (GUNCON, GUNCON, 'listed', 'Gunbarl (Japan, Asia)'),
    'SLPS-01500': (GUNCON, GUNCON, 'listed', 'Gunbarl (Japan, Asia)'),
    'SLPS-91195': (GUNCON, GUNCON, 'listed', 'Gunbarl (Japan) (Rev 1)'),
    'SCES-03383': (GUNCON, GUNCON, 'listed', 'Point Blank 3 (Europe, Australia) (En,Fr,De,Es,It)'),
    'SLPS-03100': (GUNCON, GUNCON, 'listed', 'Gunbalina (Japan)'),
    'SCPS-10038': (GUNCON, PAD, 'listed', 'Gensei Kyokou Seirei Kidoudan - Elemental Gearbolt (Japan, Asia)'),
    'SCPS-45181': (GUNCON, PAD, 'listed', 'Gensei Kyokou Seirei Kidoudan - Elemental Gearbolt (Japan, Asia)'),
    'SLES-00542': (JUSTIFIER, PAD, 'listed', 'Lethal Enforcers (Europe)'),
    'SLPM-86025': (JUSTIFIER, PAD, 'listed', 'Lethal Enforcers Deluxe Pack (Japan)'),
    'SLES-00292': (JUSTIFIER, PAD, 'listed', 'Crypt Killer (Europe)'),
    'SLPM-86021': (JUSTIFIER, PAD, 'listed', 'Henry Explorers (Japan)'),
    'SLES-00445': (JUSTIFIER, PAD, 'listed', 'Die Hard Trilogy (Europe) (En,Fr,De,Es,It,Sv)'),
    'SLPS-00585': (JUSTIFIER, PAD, 'listed', 'Die Hard Trilogy (Japan)'),
    'SLES-02746': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (Europe)'),
    'SLES-02747': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (France)'),
    'SLES-02748': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (Germany)'),
    'SLES-02749': (PAD, GUNCON, 'listed', 'Die Hard Trilogy 2 - Viva Las Vegas (Italy)'),
    # Added on 3 December 2026 (none tested on a disc). Serials and titles: database/psx_games.inc. The gun is the one the edition's own
    # page on psxdatacenter.com names ("Compatible Light Guns" and the fields after it; P), and Wikipedia's "List of light-gun games",
    # PlayStation section (W), both opened that day; each comment says what they print. A game that takes either gun gets the GunCon.
    # No source says which of these read a second GunCon, so port 2 stays a pad.
    # P: "Konami HyperBlaster" on each of the five pages; W: Justifier/Hyperblaster.
    'SLUS-00164': (JUSTIFIER, PAD, 'listed', 'Area 51 (USA)'),
    'SLES-00578': (JUSTIFIER, PAD, 'listed', 'Area 51 (Europe) (En,Fr,De,Es)'),
    'SLES-03783': (JUSTIFIER, PAD, 'listed', 'Area 51 (Europe) (En,Fr,De,Es) (Midway Classics)'),
    'SLPS-00726': (JUSTIFIER, PAD, 'listed', 'Area 51 (Japan)'),
    'SLPS-00725': (JUSTIFIER, PAD, 'listed', 'Area 51 (Japan) (Special Pack)'),
    # P: "Yes", and its text "KONAMI ENFORCER Gun support" (Konami's gun); W: Justifier/Hyperblaster.
    'SCUS-94408': (JUSTIFIER, PAD, 'listed', 'Project - Horned Owl (USA)'),
    'SCPS-10016': (JUSTIFIER, PAD, 'listed', 'Horned Owl (Japan)'),
    'SCPS-10017': (JUSTIFIER, PAD, 'listed', 'Horned Owl (Japan)'),
    # P: "GunCon / Synchronized LightGun" on each page; W: GunCon, Europe and Japan only. The US edition (SLUS-01087) is left out: W
    # does not list it and P's own text says Capcom took the gun out of it, although its field prints the GunCon.
    'SLES-02732': (GUNCON, PAD, 'listed', 'Resident Evil - Survivor (Europe)'),
    'SLES-02744': (GUNCON, PAD, 'listed', 'Resident Evil - Survivor (France)'),
    'SLPS-02553': (GUNCON, PAD, 'listed', 'Biohazard - Gun Survivor (Japan)'),
    'SLPM-86749': (GUNCON, PAD, 'listed', 'Biohazard - Gun Survivor (Japan)'),
    # P: "Synchronized LightGun", other controllers "GunCon"; W: GunCon.
    'SCES-02543': (GUNCON, PAD, 'listed', 'Ghoul Panic (Europe) (En,Fr,De,Es,It)'),
    'SLPS-02680': (GUNCON, PAD, 'listed', 'Oh! Bakyuuun (Japan)'),
    # P: "Yes", other controllers "Guncon"; W: GunCon.
    'SCES-02569': (GUNCON, PAD, 'listed', 'Rescue Shot (Europe) (En,Fr,De,Es,It)'),
    'SLPS-02555': (GUNCON, PAD, 'listed', 'Rescue Shot Bubibo (Japan)'),
    # P: "Namco Guncon"; W: either gun.
    'SLUS-00630': (GUNCON, PAD, 'listed', 'Judge Dredd (USA)'),
    'SLES-00755': (GUNCON, PAD, 'listed', 'Judge Dredd (Europe)'),
    # P: "Guncon / Standard Light Gun"; W: GunCon. The port: Batocera's light-gun spreadsheet (read on 3 December 2026), « GunCon on
    # port 2 », the only source that names one: the pad in port 1, the gun in port 2 (since 3 December 2026; port 1 before).
    'SLUS-01398': (PAD, GUNCON, 'listed', 'Gunfighter - The Legend of Jesse James (USA)'),
    'SLES-03689': (PAD, GUNCON, 'listed', 'Gunfighter - The Legend of Jesse James (Europe) (En,Fr,De,Es,It)'),
    # P: "Yes (Konami Hyper Blaster)"; W: Justifier/Hyperblaster.
    'SLPS-00583': (JUSTIFIER, PAD, 'listed', 'Mighty Hits (Japan)'),
    # P: "Synchronized Light Gun Controller / Standard light Gun"; W: either gun.
    'SLES-02244': (GUNCON, PAD, 'listed', 'Mighty Hits Special (Europe) (En,Fr,De)'),
    'SLPS-02165': (GUNCON, PAD, 'listed', 'Mighty Hits Special (Japan)'),
    # P: "Synchronised Light Gun Controller [SLEH-00007]", the GunCon's number on P's own Rescue Shot page; W: either gun.
    'SLES-03278': (GUNCON, PAD, 'listed', 'Moorhuhn 2 - Die Jagd Geht Weiter (Germany)'),
    'SLES-03846': (GUNCON, PAD, 'listed', 'Moorhen 3 - Chicken Chase (Europe) (En,Fr,De)'),
    'SLES-03898': (GUNCON, PAD, 'listed', 'Moorhen 3 - Chicken Chase (Europe) (Es,It)'),
    'SLES-04174': (GUNCON, PAD, 'listed', 'Moorhuhn X (Germany) (En,De)'),
    # P: "GunCon (SLPH-00034)"; W: GunCon.
    'SLPM-86816': (GUNCON, PAD, 'listed', 'Simple 1500 Series Vol. 63 - The Gun Shooting 2 (Japan)'),
    # Not here, because the sources do not say it plainly: The Gun Shooting (SLPS-02474; P prints "No" and, two fields on, "GunCon") and
    # Guntu (SLPS-01106; P prints "None", W the GunCon).
    # The gun serves only part of the play, or no source says how much: CHOICE below lets the player plug the pad or the gun.
    # W: Justifier/Hyperblaster, "Ground Combat Sequences - Chapters 2, 11, and 12"; P (US, disc 1): other controllers "Konami Hyper
    # Blaster". Both discs of each edition.
    'SLES-00654': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Europe) (Disc 1)'),
    'SLES-10654': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Europe) (Disc 2)'),
    'SLES-00656': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (France) (Disc 1)'),
    'SLES-10656': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (France) (Disc 2)'),
    'SLES-00584': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Germany) (Disc 1)'),
    'SLES-10584': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Germany) (Disc 2)'),
    'SLES-00643': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Italy) (Disc 1)'),
    'SLES-10643': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Italy) (Disc 2)'),
    'SLPS-00638': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Japan) (Disc 1)'),
    'SLPS-00639': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Japan) (Disc 2)'),
    'SLES-00644': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Spain) (Disc 1)'),
    'SLES-10644': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (Spain) (Disc 2)'),
    'SLUS-00381': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (USA) (Disc 1)'),
    'SLUS-00386': (JUSTIFIER, PAD, 'listed', 'Star Wars - Rebel Assault II - The Hidden Empire (USA) (Disc 2)'),
    # P: "Yes"; W: GunCon (the Justifier works too, not stated on the box).
    'SLES-03990': (GUNCON, PAD, 'listed', 'Extreme Ghostbusters - The Ultimate Invasion (Europe) (En,Fr,De,Es,It,Nl)'),
    # P: "Guncon (SLPH-00034)", and a review that plays with the gun and the pad; W: GunCon.
    'SLPS-01322': (GUNCON, PAD, 'listed', 'Gunbare! Game Tengoku - The Game Paradise 2 (Japan)'),
    # P: "Guncom" (sic), "uses a Light-Gun"; W: GunCon.
    'ESPM-70003': (GUNCON, PAD, 'listed', 'Puffy no P.S. I Love You (Japan)'),
    # P: gun field "No", special controllers "GunCon [SLPH-00034]"; W: GunCon. The pad by default: a wrong row costs a player nothing.
    'SLPS-01081': (GUNCON, PAD, 'listed', 'Cellophanes (Japan)'),
}

# serial: GUN_FIRST (the gun by default) or PAD_FIRST (the pad plays it, the gun some of it). Only one-gun serials of GUNS: the choice
# is the port of that gun. A gun in port 2 beside port 1's pad comes first (port 1's pad plays the rest); the pad there serves a game
# that reads a second pad, or a player without a mouse.
GUN_FIRST, PAD_FIRST = 'gun_first', 'pad_first'
PSX_GUN_CHOICE = {serial: PAD_FIRST for serial in (
    'SLES-00654', 'SLES-10654', 'SLES-00656', 'SLES-10656', 'SLES-00584', 'SLES-10584', 'SLES-00643',
    'SLES-10643', 'SLPS-00638', 'SLPS-00639', 'SLES-00644', 'SLES-10644', 'SLUS-00381', 'SLUS-00386',
    'SLES-03990', 'SLPS-01322', 'ESPM-70003', 'SLPS-01081', 'SLUS-00119', 'SLES-00445', 'SLPS-00585')}
PSX_GUN_CHOICE.update({serial: GUN_FIRST for serial in (
    'SLUS-01015', 'SLES-02746', 'SLES-02747', 'SLES-02748', 'SLES-02749', 'SLUS-01398', 'SLES-03689')})
