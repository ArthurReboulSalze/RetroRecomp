"""The per-game gun tables, data only (stamps after 1.15.0; Arthur, 7 December 2026).

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES): each game's request holds its own row instead
(peripherals.request_row), so a row added or changed converts that game again and no other, and a game without a gun is
reached by no edit here. peripherals.py and guns16.py, which are game inputs, read these rows and hold everything that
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
