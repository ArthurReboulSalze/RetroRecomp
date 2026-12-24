"""Build the ROM-free catalogue of Mitchell's Kabuki board from pinned MAME driver sources.

Development tool only: the converter reads the generated JSON, never MAME. The driver `mitchell.cpp` and the keys of `kabuki.cpp` are BSD-3-Clause
(copyright-holders: Nicola Salmoria); the catalogue keeps their revision, hashes and notice. The generic reading of MAME sources is shared with the other
arcade builders (tools/mame_driver_parse.py), the file's layout with the X Board's. Unknown ROM macros, machines or start-up functions stop the build instead
of being guessed.

The board constants (memory map, clocks, chips) are not here: they are the board model's. Two columns say what the driver's start-up function does: `kabuki`,
the four numbers of the decryption (numbers about the algorithm, no ROM data) or nothing for a set whose dump holds the decrypted instructions apart, and
`dials`, the game that reads its dials through a counter of the board.
"""
import argparse
import hashlib
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_xboard_catalogue import encode  # noqa: E402
from mame_driver_parse import (MAME_REPOSITORY, MAME_REVISION, calls, default_strings, drivers, input_ports, number, object_macros, rom_sets, source_text,  # noqa: E402
                               split_arguments, string, strip_comments)

DRIVER, KEYS, STRINGS = 'src/mame/capcom/mitchell.cpp', 'src/mame/capcom/kabuki.cpp', 'src/emu/ioport.cpp'
SOURCES = {DRIVER: 'fcd124f709629c22c36ee71dd99cfd309c720d179b836881835604859260e76d',
           KEYS: '620f5f1eafe31cef8abeca54d03dba6fbcfa6bb903d900920b4bd158e9947a6a',
           STRINGS: 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/capcom/mitchell.cpp and the Kabuki keys of src/mame/capcom/kabuki.cpp, license BSD-3-Clause, copyright-holders: '
          'Nicola Salmoria; switch labels of src/emu/ioport.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles. See licenses/mitchell.md.')
BOARDS = frozenset(('pang', 'pangnv'))                                          # the second keeps its work RAM on a battery
PANELS = frozenset(('mgakuen', 'marukin', 'pkladies', 'pkladiesbl'))            # the input blocks of the mahjong and poker panels
OTHER_SOUND = frozenset(('pangba', 'spangbl', 'mstworld', 'mstworld2'))         # bootlegs with a second Z80 and chips of their own


def start_up(driver: str, keys: str) -> dict:
    """What each init function of the driver sets: {'kabuki': the four numbers or None, 'dials': whether the board counts the dials}."""
    text = strip_comments(keys)
    body = re.search(r'static void mitchell_decode\([^)]*\)\s*\{(.*?)\n\}', text, re.S)
    wanted = (r'kabuki_decode\(src,dst,src,0x0000,0x8000,', r'src \+= 0x10000', r'dst \+= 0x10000', r'kabuki_decode\(src\+i\*0x4000,dst\+i\*0x4000,src\+i\*0x4000,0x8000,0x4000,')
    if not body or not all(re.search(part, body.group(1)) for part in wanted):
        raise SystemExit('mitchell_decode of kabuki.cpp changed: check the decoded ranges.')
    numbers = {name: tuple(int(value, 16) for value in values) for name, *values in re.findall(
        r'void\s+(\w+)_decode\(uint8_t \*src, uint8_t \*dst, int size\)\s*\{\s*mitchell_decode\(src,dst,size,(0x\w+),(0x\w+),(0x\w+),(0x\w+)\)', text)}
    table = {}
    for name, body in re.findall(r'void\s+mitchell_state::(init_\w+)\(\)\s*\{(.*?)\n\}', driver, re.S):
        kind = re.search(r'm_input_type\s*=\s*(\d)\s*;', body)
        decode, bootleg = re.search(r'configure_banks\((\w+)_decode\)', body), 'bootleg_decode()' in body
        if kind is None or bool(decode) == bootleg:
            continue                                       # a board that is out of scope; a set in scope that names it stops the build below
        kabuki = None
        if decode:
            swap1, swap2, address, xor = numbers[decode.group(1)]
            kabuki = {'swap_key1': swap1, 'swap_key2': swap2, 'addr_key': address, 'xor_key': xor}
        table[name] = {'kabuki': kabuki, 'dials': int(kind.group(1)) == 2}
    return table


def support(row: dict, regions: list[dict]) -> tuple[str, str]:
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if row['input'] in PANELS:
        return 'excluded', 'panel'
    if row['machine'] in OTHER_SOUND:
        return 'excluded', 'other_board'
    if row['machine'] not in BOARDS:
        raise SystemExit(f"{row['set']}: unknown board {row['machine']}")
    if any(load.get('no_dump') for region in regions for load in region['loads']):
        return 'excluded', 'incomplete_dump'
    return 'phase1', ''


def dials(text: str, macros: dict, name: str) -> list[dict]:
    """The dials of an input block, as the X Board's catalogue writes its analogue rows."""
    block = re.search(r'INPUT_PORTS_START\(\s*' + name + r'\s*\)(.*?)INPUT_PORTS_END', text, re.S).group(1)
    rows, port = [], None
    for call, raw in calls(block):
        args = split_arguments(raw)
        if call == 'PORT_START':
            port = string(args[0])
        elif call == 'PORT_BIT' and port.startswith('DIAL'):
            if args[2].strip() != 'IPT_DIAL' or number(args[0], macros) != 0xff:
                raise SystemExit(f'{name}: unsupported control on {port}')
            rows.append({'channel': int(port[4:]) - 1, 'kind': 'dial', 'player': 1, 'default': number(args[1], macros), 'min': 0, 'max': 255, 'reverse': False,
                         'sensitivity': 100, 'key_delta': 10})
        elif port and port.startswith('DIAL') and call in ('PORT_SENSITIVITY', 'PORT_KEYDELTA', 'PORT_PLAYER'):
            rows[-1][{'PORT_SENSITIVITY': 'sensitivity', 'PORT_KEYDELTA': 'key_delta', 'PORT_PLAYER': 'player'}[call]] = number(args[0], macros)
    return rows


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline) for path, sha in SOURCES.items()}
    text = strip_comments(texts[DRIVER])
    macros = object_macros(text)
    sets, rows = rom_sets(text, macros, frozenset(('pld', 'plds', 'proms'))), drivers(text)          # logic chips' dumps: nothing loads them
    ports, switches = input_ports(text, macros, default_strings(texts[STRINGS]))
    starts = start_up(text, texts[KEYS])
    games = []
    for row in rows:
        regions = sets[row['set']]
        status, reason = support(row, regions)
        game = dict(row, support=status, reason=reason, regions=regions, board=row['machine'], mapper='')
        if status == 'phase1':
            # `custom` rows are the lines of the board itself: the blanking and the EEPROM's data out, the direction of a dial. The model gives them.
            block = {port: {**entry, 'inputs': [field for field in entry['inputs'] if field[1] != 'custom']} for port, entry in ports[row['input']].items()
                     if not port.startswith('DIAL')}
            kinds = {kind for port in block.values() for _, kind, _ in port['inputs']}
            if 'coin1' not in kinds or switches[row['input']]:
                raise SystemExit(f"{row['set']}: no coin among its controls, or switches this board does not have.")
            if row['init'] not in starts:
                raise SystemExit(f"{row['set']}: unknown start-up function {row['init']}")
            start = starts[row['init']]
            split = sum(region['bytes'] for region in regions if region['tag'] == 'maincpu') == 0xa0000
            if split != (start['kabuki'] is None):
                raise SystemExit(f"{row['set']}: the program and its start-up function do not agree.")
            controls = dials(text, macros, row['input'])
            if start['dials'] != row['set'].startswith('block'):
                raise SystemExit(f"{row['set']}: the dials changed.")
            game.update(kabuki=start['kabuki'], dials=start['dials'], analogue=controls, inputs=block, toggles=[],
                        players=max(player for port in block.values() for _, kind, player in port['inputs'] if kind.startswith('button')))
        games.append(game)
    names = [game['set'] for game in games]
    if len(set(names)) != len(names) or {game['parent'] for game in games if game['parent']} - set(names):
        raise SystemExit('Duplicate set or unknown parent.')
    return {'schema': 1, 'notice': NOTICE,
            'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
            'dip_blocks': {}, 'games': games}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-mitchell-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=ROOT / 'assets/mitchell-catalogue.json')
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    catalogue = build(args.cache, offline=args.offline)
    data = encode(catalogue)
    args.output.write_bytes(data)
    print(f'{args.output}: {len(catalogue["games"])} sets, {sum(g["support"] == "phase1" for g in catalogue["games"])} in scope, {len(data)} bytes, '
          f'sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
