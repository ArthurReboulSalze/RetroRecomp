"""Build the ROM-free Sega X Board catalogue from pinned MAME driver sources.

Development tool only: the converter reads the generated JSON, never MAME. The driver `segaxbd.cpp` and the header `segaipt.h` are BSD-3-Clause
(copyright-holders: Aaron Giles); the catalogue keeps their revision, hashes and notice. The generic reading of MAME sources is shared with the other
arcade builders (tools/mame_driver_parse.py).

No key is ever in the file: MAME keeps the key of an encrypted 68000 in a ROM region (`maincpu:key`) that the player's own romset carries; only the
file's name, size and hashes are recorded so that the file a player supplies can be recognised. The programs of the network and motor boards are not
read: nothing emulates those boards, so a set is complete without them. Unknown ROM macros, input macros, machines or analogue controls stop the
build instead of being guessed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mame_driver_parse import (MAME_REPOSITORY, MAME_REVISION, calls, default_strings, drivers, input_ports, number, object_macros,  # noqa: E402
                               rom_sets, source_text, split_arguments, string, strip_comments)

SOURCES = {'src/mame/sega/segaxbd.cpp': '0163f656ea3da2d1f42cc2a2ffab89242593cd9d461e041314431be5e3a16ad8',
           'src/mame/sega/segaipt.h': 'e5adc6801642b886929e8dff8aa9b7d0803454dc95797f25a87aa677c287bfd9',
           'src/emu/ioport.cpp': 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/sega/segaxbd.cpp and segaipt.h, license BSD-3-Clause, copyright-holders: Aaron Giles; switch labels of '
          'src/emu/ioport.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles. The file holds no encryption key. See licenses/sega-xboard.md.')
PCB = 'mainpcb:'               # MAME's name of the one board of a cabinet; the second board of a twin cabinet is `subpcb:`
OPTIONAL_REGIONS = frozenset(PCB + tag for tag in ('commcpu', 'motorcpu'))
# The machine configurations of the driver: what the main 68000 is, and what the cabinet adds to the board.
MACHINES = {'sega_xboard': ('none', ''), 'sega_xboard_fd1094': ('fd1094', ''), 'sega_aburner2': ('none', ''),
            'sega_lastsurv': ('none', 'lastsurv'), 'sega_lastsurv_fd1094': ('fd1094', 'lastsurv'),
            'sega_smgp': ('none', 'smgp'), 'sega_smgp_fd1094': ('fd1094', 'smgp'),
            'sega_rascot': ('none', 'rascot'), 'sega_xboard_fd1094_double': ('fd1094', 'double')}
# Start-up functions: what they change on the board (segaxbd_new_state::init_*).
INITS = {'empty_init': '', 'init_aburner2': 'aburner2', 'init_loffire': 'loffire', 'init_smgp': 'smgp', 'init_gprider': 'gprider',
         'init_gprider_double': 'gprider'}
ANALOGUE = frozenset(('ad_stick_x', 'ad_stick_y', 'ad_stick_z', 'paddle', 'pedal', 'pedal2', 'lightgun_x', 'lightgun_y'))


def analogue_inputs(text: str, macros: dict, board: str = PCB) -> dict[str, list[dict]]:
    """The controls behind the analogue to digital converter, per input block: channel, kind, player, resting value, limits, direction, speed.
    The ports are MAME's `ADCn` or `ADC.n` of one board."""
    blocks = {m.group(1): m.group(2) for m in re.finditer(r'INPUT_PORTS_START\(\s*(\w+)\s*\)(.*?)INPUT_PORTS_END', text, re.S)}
    bare = re.compile(r'\bPORT_REVERSE\b(?!\s*\()')

    def read(name: str) -> dict[str, dict]:
        channels: dict[str, dict] = {}
        port, control = None, None
        for call, raw in calls(bare.sub('PORT_REVERSE()', blocks[name])):
            args = split_arguments(raw)
            if call == 'PORT_INCLUDE':
                channels.update(read(args[0]))
            elif call in ('PORT_START', 'PORT_MODIFY'):
                port, control = string(args[0]), None
            elif port is None or not port.rpartition(':')[2].startswith('ADC'):
                continue
            elif call == 'PORT_BIT':
                kind = args[2].strip().removeprefix('IPT_').lower()
                if kind not in ANALOGUE | {'custom'} or number(args[0], macros) != 0xff:
                    raise SystemExit(f'{name}: unsupported analogue control {raw}')
                control = channels[port] = {'channel': int(port[-1]), 'kind': kind, 'player': 1, 'default': number(args[1], macros),
                                            'min': 0, 'max': 255, 'reverse': False, 'sensitivity': 100, 'key_delta': 10}
            elif call == 'PORT_MINMAX':
                control['min'], control['max'] = (number(value, macros) for value in args)
            elif call in ('PORT_SENSITIVITY', 'PORT_KEYDELTA'):
                control['sensitivity' if call == 'PORT_SENSITIVITY' else 'key_delta'] = number(args[0], macros)
            elif call == 'PORT_REVERSE':
                control['reverse'] = True
            elif call == 'PORT_PLAYER':
                control['player'] = number(args[0], macros)
        return channels
    return {name: [control for port, control in sorted(read(name).items()) if port.startswith(board)] for name in blocks}


def board_regions(regions: list[dict]) -> list[dict]:
    """Region names without the board's name; the second board of a twin cabinet keeps its own."""
    return [dict(region, tag=region['tag'].removeprefix(PCB)) for region in regions]


def support(row: dict, regions: list[dict]) -> tuple[str, str]:
    if 'bootleg' in row['company'].casefold() or 'bootleg' in row['title'].casefold():
        return 'excluded', 'bootleg_or_hack'
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if MACHINES[row['machine']][1] == 'double':
        return 'excluded', 'two_boards'
    if any(load.get('no_dump') for region in regions for load in region['loads']):
        return 'excluded', 'incomplete_dump'
    return 'phase1', ''


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline) for path, sha in SOURCES.items()}
    strings = default_strings(texts['src/emu/ioport.cpp'])
    text = strip_comments(texts['src/mame/sega/segaipt.h']) + strip_comments(texts['src/mame/sega/segaxbd.cpp'])
    macros = object_macros(text)
    sets, rows = rom_sets(text, macros, OPTIONAL_REGIONS), drivers(text)
    ports, switches = input_ports(text, macros, strings)
    analogue = analogue_inputs(text, macros)
    catalogue = {'schema': 1, 'notice': NOTICE,
                 'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
                 'dip_blocks': {name: [dict(dip, port=dip['port'].removeprefix(PCB)) for dip in found if dip['port'].startswith(PCB)]
                                for name, found in sorted(switches.items()) if name in {row['input'] for row in rows}}, 'games': []}
    for row in rows:
        if row['machine'] not in MACHINES or row['init'] not in INITS:
            raise SystemExit(f"{row['set']}: unknown machine or start-up function {row['machine']} {row['init']}")
        regions = board_regions(sets[row['set']])
        status, reason = support(row, regions)
        mapper, cabinet = MACHINES[row['machine']]
        block = {port.removeprefix(PCB): value for port, value in ports[row['input']].items() if port.startswith(PCB)}
        players = max((player for port in block.values() for _, kind, player in port['inputs'] if kind.startswith(('joystick', 'button'))), default=1)
        catalogue['games'].append(dict(row, support=status, reason=reason, regions=regions, board='xboard', mapper=mapper, cabinet=cabinet,
                                       setup=INITS[row['init']], players=players, inputs=block, analogue=analogue[row['input']]))
    names = [game['set'] for game in catalogue['games']]
    if len(set(names)) != len(names) or {game['parent'] for game in catalogue['games'] if game['parent']} - set(names):
        raise SystemExit('Duplicate set or unknown parent.')
    return catalogue


def encode(catalogue: dict) -> bytes:
    """Stable bytes: one game per line keeps reviews of later updates readable."""
    head = {key: value for key, value in catalogue.items() if key != 'games'}
    text = json.dumps(head, sort_keys=True, separators=(',', ':'))[:-1]
    rows = ',\n'.join(json.dumps(game, sort_keys=True, separators=(',', ':')) for game in catalogue['games'])
    return (text + ',"games":[\n' + rows + '\n]}\n').encode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-xboard-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=ROOT / 'assets/xboard-catalogue.json')
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    catalogue = build(args.cache, offline=args.offline)
    data = encode(catalogue)
    args.output.write_bytes(data)
    print(f'{args.output}: {len(catalogue["games"])} sets, {sum(g["support"] == "phase1" for g in catalogue["games"])} in scope, {len(data)} bytes, '
          f'sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
