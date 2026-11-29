"""Explicit 16-bit peripheral catalogue, separate from CPU qualification.

Hardware references and validation scope are in docs/GUNS_16BIT.md.
Names identify a peripheral, never authorize another cartridge's native code.
"""
from dataclasses import dataclass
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


GAMES = (
    GunGame('md', 'Menacer 6-Game Cartridge', 'menacer', (0x936B85F7,), 0x52),
    GunGame('md', 'T2 - The Arcade Game', 'menacer', (0xA1264F17,), 0x84, 8, optional=True),
    GunGame('md', 'Body Count', 'menacer', (), 0x44, 16, optional=True),
    # The two Mega Drive Justifier games read two guns, the second chained to the first (« 2 players gun & gun » checked on
    # Lethal Enforcers USA by the md specialist, 28 Nov 2026; Gun Fighters by the catalogue and the series).
    GunGame('md', 'Lethal Enforcers', 'justifier', (0xCA2BF99D,), 0, guns=2),
    GunGame('md', 'Lethal Enforcers II - Gun Fighters', 'justifier', (0x4BFE045C,), 0x18, guns=2),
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


def write_header(project: Path, rom) -> GunGame | None:
    game = gun_game(rom.system_id, rom.crc32, rom.path.name, getattr(rom, 'sha256', ''))
    # Qualification is performed before this; never select by ROM name alone.
    (project / 'retro_gun_game.h').write_text(
        '/* Generated cartridge peripheral, selected before compilation. */\n'
        f'#define RR16_GUN {DEVICES[game.device] if game else 0}\n'
        f'#define RR16_GUNS {game.guns if game else 1}\n'
        f'#define RR16_GUN_OPTIONAL {int(game.optional) if game else 0}\n'
        f'#define RR16_GUN_X_OFFSET {game.x_offset if game else 0}\n'
        f'#define RR16_GUN_Y_OFFSET {game.y_offset if game else 0}\n', encoding='ascii')
    return game
