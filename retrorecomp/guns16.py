"""Explicit 16-bit peripheral catalogue, separate from CPU qualification.

Hardware references and validation scope are in docs/GUNS_16BIT.md.
Names identify a peripheral, never authorize another cartridge's native code.
"""
from dataclasses import dataclass
import re
from pathlib import Path
from .peripherals import _name


DEVICES = {'menacer': 1, 'justifier': 2, 'super_scope': 3}
LABELS = {'menacer': 'Menacer', 'justifier': 'Konami Justifier',
          'super_scope': 'Super Scope'}


@dataclass(frozen=True)
class GunGame:
    system: str
    title: str
    device: str
    crcs: tuple[int, ...] = ()
    x_offset: int = 0
    y_offset: int = 0
    # The guns the game reads: 2 for a second Justifier chained to the first. The one source of the count on both consoles:
    # RR16_GUNS for the adapters (rrhk_md.c, rrhk_snes.c), the report's `peripheral.guns` for the lobby (gun_modes).
    guns: int = 1
    # A game that plays on the pad, the gun being an option (RR16_GUN_OPTIONAL: the Interface's G1, pad aiming off by default).
    optional: bool = False
    # The Mega-CD only: the dots of the sensor's scale for 320 of the picture's, measured for each disc (0: not given, the Mega Drive's own rule in gun16.h).
    x_scale: int = 0


# The Super Nintendo cartridges built for the Konami Justifier, as reviewed data keyed by the dump (`Rom.sha256`, without a
# copier header), never by a name: the guns the game takes and the sensor's offsets from the beam. Its other regional dumps
# take no gun until someone adds them with their own SHA-256.
SNES_JUSTIFIER = {
    # Lethal Enforcers (USA). Two guns: its box and manual offer two players with a second Justifier chained to the first.
    '3bc5f296c3dbee012e93a5cf25568f9288ce87b34d74085401a560350eaca03f':
        GunGame('snes', 'Lethal Enforcers', 'justifier', guns=2),
}


# Super Scope cartridges whose own sight does not sit on the aim with the gun's usual latch (H = x + 40, V = y + 1), as
# reviewed data keyed by the dump: the offsets put the cartridge's sight on the pointer. Measured by shooting known positions
# and reading where the cartridge draws its sight. A cartridge that calibrates itself needs none.
SNES_SCOPE = {
    # T2 - The Arcade Game (USA): no calibration of its own; without these its sight sat 3 dots right of and 8 lines below.
    '365f10f9d9f68cc59e769eeb451c417e1ff7415022a625de9976a3b924c0bd61':
        GunGame('snes', 'T2 - The Arcade Game', 'super_scope', x_offset=-3, y_offset=-8, optional=True),
}


# The Mega-CD discs that read a gun on port 2, as reviewed data keyed by the number of the disc's header, without what follows it (T-95035 is Snatcher's in the
# US and in Europe). The device and the word "optional" are those of MAME 0.289's list (hash/megacd.xml, CC0). A header's own list of devices says `G` on four of the five
# discs of the maintainer's library and not on Snatcher, and never which gun: it is checked against this table, it fills none of it. "Menacer or Justifier" in MAME's list: the Menacer.
# THE NUMBERS (x_offset, y_offset, x_scale) ARE OURS, measured on 3 December 2026 on the interpreting machine (docs/MEGACD.md): scripted aims at known places, first with no offset at all, and
# the numbers that put the game's own hit mark where the aim was. A disc that could not be measured has none: the sensor's plain answer. Headers read: MEGACD_READ.
MEGACD = {
    'T-11105': GunGame('megacd', 'Mad Dog McCree', 'menacer', x_offset=48, x_scale=320, optional=True),                        # the disc's own number: MAME's list has T-111015
    'T-111015': GunGame('megacd', 'Mad Dog McCree', 'menacer', x_offset=48, x_scale=320, optional=True),
    'T-111065': GunGame('megacd', 'Mad Dog II - The Lost Gold', 'menacer', x_offset=70, y_offset=20, x_scale=301, optional=True),
    'T-111045': GunGame('megacd', 'Who Shot Johnny Rock?', 'menacer', x_offset=57, y_offset=30, x_scale=320, optional=True),
    # Not measured: the game calibrates itself.
    'T-95035': GunGame('megacd', 'Snatcher', 'justifier', optional=True),
    # Not measured: held back (MEGACD_HELD), then no disc here.
    'T-162055': GunGame('megacd', 'Corpse Killer', 'menacer', optional=True),
    'T-111055': GunGame('megacd', 'Crime Patrol', 'menacer', optional=True),
    'T-95015': GunGame('megacd', 'Lethal Enforcers', 'justifier', guns=2, optional=True),
    'T-95014': GunGame('megacd', 'Lethal Enforcers', 'justifier', guns=2, optional=True),
    'T-95025': GunGame('megacd', 'Lethal Enforcers II - Gun Fighters', 'justifier', guns=2, optional=True),
    'T-95034': GunGame('megacd', 'Lethal Enforcers II - The Western', 'justifier', guns=2, optional=True),
}
# Known to read a gun, and converted with two pads all the same: the reason.
MEGACD_HELD = {'T-162055': 'with the Menacer the game stops answering (frame 3,096 when the trigger skips a film, near 5,700 without a shot); with two pads it ran 7,500 frames'}
MEGACD_READ = frozenset(('T-162055', 'T-11105', 'T-111065', 'T-111045', 'T-95035'))          # the maintainer's discs, 3 December 2026


# Where the Mega Drive's numbers come from (looked up on 3 December 2026 in the history of release 0.20.0): Eke-Eke's hardware notes (gen_lightgun.pdf, the link of
# docs/GUNS_16BIT.md), which give 0x52, 0x84 and 0x44 for the H counter, 8 and 16 lines for T2 and Body Count, and 0x18 for Lethal Enforcers II. The 0x52 and the Menacer's scale
# (289 of 320, gun16.h) are also measured by us, on the Menacer 6-Game Cartridge; the others are not.
GAMES = (
    GunGame('md', 'Menacer 6-Game Cartridge', 'menacer', (0x936B85F7,), 0x52),
    # The dumps of each Mega Drive title as MAME 0.289 lists them (hash/megadriv.xml): the first one is the one that was tried, a renamed file keeps its gun.
    GunGame('md', 'T2 - The Arcade Game', 'menacer', (0xA1264F17, 0x5E6FE52C, 0x94255703), 0x84, 8, optional=True),          # World, Japan, a prototype
    GunGame('md', 'Body Count', 'menacer', (0x3575A030, 0x649607D1, 0xB4FFB6CE, 0xC5FED897, 0x66CA4E71, 0x6ABC6E77, 0x8965213F), 0x44, 16,
            optional=True),                                                                                                   # Europe, Brazil, five prototypes
    # The two Mega Drive Justifier games read two guns, the second chained to the first (« 2 players gun & gun » checked on
    # Lethal Enforcers, the European dump CA2BF99D, by the md specialist, 28 Nov 2026; Gun Fighters by the catalogue and the series).
    GunGame('md', 'Lethal Enforcers', 'justifier', (0xCA2BF99D, 0x51D9A84A, 0xF25F1E49, 0xF4010503), 0, guns=2),              # Europe, USA, Japan, a prototype
    GunGame('md', 'Lethal Enforcers II - Gun Fighters', 'justifier', (0x4BFE045C, 0xE5FDD28B), 0x18, guns=2),                 # Europe, USA
    GunGame('snes', 'Super Scope 6', 'super_scope', (0xB141EA99,)),
    GunGame('snes', "Yoshi's Safari", 'super_scope'),
    GunGame('snes', 'Yoshi no Road Hunting', 'super_scope'),
    GunGame('snes', 'Battle Clash', 'super_scope'),
    GunGame('snes', "Metal Combat - Falcon's Revenge", 'super_scope'),
    GunGame('snes', 'Bazooka Blitzkrieg', 'super_scope'),
    GunGame('snes', 'Destructive', 'super_scope'),
    GunGame('snes', 'X Zone', 'super_scope'),
    GunGame('snes', 'T2 - The Arcade Game', 'super_scope', optional=True),
    GunGame('snes', 'Tin Star', 'super_scope', optional=True),
    GunGame('snes', 'Lamborghini American Challenge', 'super_scope', optional=True),
)


def gun_game(system: str, crc32: int, filename: str, sha256: str = '') -> GunGame | None:
    if system == 'snes':
        by_dump = SNES_JUSTIFIER.get(sha256) or SNES_SCOPE.get(sha256)
        if by_dump:
            return by_dump
    games = [game for game in GAMES if game.system == system]
    for game in games:
        if crc32 in game.crcs:
            return game
    name = _name(Path(filename).stem)
    if system == 'md' and name in ('menacer', 'menacer6in1', 'menacer6gamecartridge'):
        return GAMES[0]
    return next((game for game in games if _name(game.title) == name), None)


def disc_number(serial: str) -> str:
    found = re.search(r'\b(T-\d+)', serial)
    return found[1] if found else ''


def disc_gun(serial: str) -> GunGame | None:
    """The gun port 2 of a Mega-CD disc holds, from the number in its header ("GM T-95035 -00"); None without one, or when the gun is held back (MEGACD_HELD)."""
    number = disc_number(serial)
    return None if number in MEGACD_HELD else MEGACD.get(number)


def disc_gun_notice(serial: str, named: bool) -> str:
    """What to say of a disc converted without a gun though it reads one, '' when there is nothing to say. `named`: the header's own list has a gun."""
    number = disc_number(serial)
    if number in MEGACD_HELD:
        return f'{MEGACD[number].title} reads a light gun, left out: {MEGACD_HELD[number]}.'
    if named and number not in MEGACD:
        return f'the header of {serial} names a light gun, and the disc is not in the reviewed list: two pads, no gun.'
    return ''


def header_text(game: GunGame | None) -> str:
    return ('/* Generated cartridge peripheral, selected before compilation. */\n'
        f'#define RR16_GUN {DEVICES[game.device] if game else 0}\n'
        f'#define RR16_GUNS {game.guns if game else 1}\n'
        f'#define RR16_GUN_OPTIONAL {int(game.optional) if game else 0}\n'
        f'#define RR16_GUN_X_OFFSET {game.x_offset if game else 0}\n'
        f'#define RR16_GUN_Y_OFFSET {game.y_offset if game else 0}\n'
        + (f'#define RR16_GUN_X_SCALE {game.x_scale}\n' if game and game.x_scale else ''))


def write_header(project: Path, rom) -> GunGame | None:
    game = gun_game(rom.system_id, rom.crc32, rom.path.name, getattr(rom, 'sha256', ''))
    # Qualification is performed before this; never select by ROM name alone.
    (project / 'retro_gun_game.h').write_text(header_text(game), encoding='ascii')
    return game
