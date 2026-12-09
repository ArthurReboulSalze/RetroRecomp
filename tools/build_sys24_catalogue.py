"""Build the ROM-free Sega System 24 catalogue from pinned MAME driver sources.

Development tool only: the converter reads the generated JSON, never MAME. The driver `segas24.cpp` (copyright-holders: Olivier Galibert) and the header
`segaipt.h` (copyright-holders: Aaron Giles) are BSD-3-Clause; the catalogue keeps their revision, hashes and notice. The generic reading of MAME
sources is shared with the other arcade builders (tools/mame_driver_parse.py), the file's layout with the X Board's.

No key and no disk is ever in the file: MAME keeps the key of an encrypted second 68000 in a ROM region (`subcpu:key`) and the floppy disk as an image
(`floppy`) that the player's own romset carries; only their names, sizes and hashes are recorded. Unknown macros, machines or start-up functions stop the
build instead of being guessed.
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

SOURCES = {'src/mame/sega/segas24.cpp': 'd035396ceddc1dcf5e4e79b8d5551a1a7f5cfff257de56e268ce1690105fe8c2',
           'src/mame/sega/segaipt.h': 'e5adc6801642b886929e8dff8aa9b7d0803454dc95797f25a87aa677c287bfd9',
           'src/emu/ioport.cpp': 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/sega/segas24.cpp, license BSD-3-Clause, copyright-holders: Olivier Galibert, and segaipt.h, license BSD-3-Clause, '
          'copyright-holders: Aaron Giles; switch labels of src/emu/ioport.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles. '
          'The file holds no encryption key and no disk. See licenses/sega-system24.md.')
# The machine configurations: what the second 68000 is, and what the cabinet adds to the board.
MACHINES = {'system24_floppy': ('none', ''), 'system24_floppy_rom': ('none', 'rom'), 'system24_floppy_hotrod': ('none', 'hotrod'), 'system24_rom': ('none', 'rom'),
            'system24_floppy_fd1094': ('fd1094', ''), 'system24_floppy_fd_upd': ('fd1094', 'dials'), 'system24_floppy_dcclub': ('fd1094', 'golf'),
            'sgmastj': ('fd1094', 'golf dials'), 'dcclub': ('none', 'rom golf'), 'dcclubj': ('none', 'rom golf dials'), 'mahmajn': ('none', 'rom mahjong')}


def start_up(text: str) -> dict[str, dict]:
    """What each start-up function sets: the bytes of a track of the disk (0: no drive) and the protection table of the ROM board, by name and value."""
    tables = {name: [int(value) for value in body.split(',')] for name, body in re.findall(r'segas24_state::s_(\w+)_mlt\[8\]\s*=\s*\{([^}]*)\}', text)}
    found = {}
    for name, body in re.findall(r'void segas24_state::(init_\w+)\(\)\s*\{(.*?)\n\}', text, re.S):
        track, table = re.search(r'm_track_size = (\w+);', body), re.search(r'm_mlatch_table = (\w+);', body)
        if not track or not table:
            raise SystemExit(f'{name}: start-up function not understood.')
        found[name] = {'track_bytes': int(track.group(1), 0),
                       'latch_table': [] if table.group(1) == 'nullptr' else tables[table.group(1).removeprefix('s_').removesuffix('_mlt')],
                       'slow_second_cpu': 'm_gground_hack_timer' in body}
    return found


def analogue_inputs(text: str, macros: dict) -> dict[str, list[dict]]:
    """The dials (slots 0 to 3), the pedals (4 to 7) and the golf club (4), per input block: kind, player, resting value, limits, direction, speed."""
    blocks = {m.group(1): m.group(2) for m in re.finditer(r'INPUT_PORTS_START\(\s*(\w+)\s*\)(.*?)INPUT_PORTS_END', text, re.S)}
    bare = re.compile(r'\bPORT_REVERSE\b(?!\s*\()')

    def read(name: str) -> dict[str, dict]:
        found: dict[str, dict] = {}
        port, control = None, None
        for call, raw in calls(bare.sub('PORT_REVERSE()', blocks[name])):
            args = split_arguments(raw)
            if call == 'PORT_INCLUDE':
                found.update(read(args[0]))
            elif call in ('PORT_START', 'PORT_MODIFY'):
                port, control = string(args[0]), None
            elif port is None or not re.fullmatch(r'DIAL[1-4]|PEDAL[1-4]|PADDLE', port):
                continue
            elif call == 'PORT_BIT':
                kind = args[2].strip().removeprefix('IPT_').lower()
                if kind == 'unused':
                    found.pop(port, None)
                    continue
                if kind not in ('dial', 'pedal') or number(args[0], macros) != (0xfff if kind == 'dial' else 0xff):
                    raise SystemExit(f'{name}: unsupported analogue control {raw}')
                slot = 4 if port == 'PADDLE' else int(port[-1]) - 1 + (4 if port.startswith('PEDAL') else 0)
                control = found[port] = {'channel': slot, 'kind': kind, 'player': 1, 'default': number(args[1], macros), 'min': 0, 'max': number(args[0], macros), 'reverse': False,
                                         'sensitivity': 100, 'key_delta': 10}
            elif call == 'PORT_MINMAX':
                control['min'], control['max'] = (number(value, macros) for value in args)
            elif call in ('PORT_SENSITIVITY', 'PORT_KEYDELTA'):
                control['sensitivity' if call == 'PORT_SENSITIVITY' else 'key_delta'] = number(args[0], macros)
            elif call == 'PORT_REVERSE':
                control['reverse'] = True
            elif call == 'PORT_PLAYER':
                control['player'] = number(args[0], macros)
        return found
    return {name: sorted(read(name).values(), key=lambda control: control['channel']) for name in blocks}


def support(row: dict, regions: list[dict]) -> tuple[str, str]:
    if 'bootleg' in row['company'].casefold() or 'bootleg' in row['title'].casefold():
        return 'excluded', 'bootleg_or_hack'
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if any(load.get('no_dump') for region in regions for load in region['loads']):
        return 'excluded', 'incomplete_dump'
    return 'phase1', ''


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline) for path, sha in SOURCES.items()}
    strings = default_strings(texts['src/emu/ioport.cpp'])
    text = strip_comments(texts['src/mame/sega/segaipt.h']) + strip_comments(texts['src/mame/sega/segas24.cpp'])
    macros = object_macros(text)
    sets, rows, inits = rom_sets(text, macros), drivers(text), start_up(text)
    ports, switches = input_ports(text, macros, strings)
    analogue = analogue_inputs(text, macros)
    used = {row['input'] for row in rows}
    catalogue = {'schema': 1, 'notice': NOTICE,
                 'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
                 'dip_blocks': {name: found for name, found in sorted(switches.items()) if name in used}, 'games': []}
    for row in rows:
        if row['machine'] not in MACHINES or row['init'] not in inits:
            raise SystemExit(f"{row['set']}: unknown machine or start-up function {row['machine']} {row['init']}")
        regions = sets[row['set']]
        status, reason = support(row, regions)
        mapper, cabinet = MACHINES[row['machine']]
        block, setup = ports[row['input']], inits[row['init']]
        floppy = next((region['bytes'] for region in regions if region['tag'] == 'floppy'), 0)
        if bool(floppy) != bool(setup['track_bytes']) or (floppy and floppy != 160 * setup['track_bytes']):
            raise SystemExit(f"{row['set']}: the disk is not 160 tracks of {setup['track_bytes']} bytes.")
        players = max([1, *(player for port in block.values() for _, kind, player in port['inputs'] if kind.startswith(('joystick', 'button'))), *(c['player'] for c in analogue[row['input']])])
        catalogue['games'].append(dict(row, support=status, reason=reason, regions=regions, board='sys24', mapper=mapper, cabinet=cabinet, setup=setup,
                                       players=players, inputs=block, analogue=analogue[row['input']]))
    names = [game['set'] for game in catalogue['games']]
    if len(set(names)) != len(names) or {game['parent'] for game in catalogue['games'] if game['parent']} - set(names):
        raise SystemExit('Duplicate set or unknown parent.')
    return catalogue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-sys24-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=ROOT / 'assets/sys24-catalogue.json')
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    catalogue = build(args.cache, offline=args.offline)
    data = encode(catalogue)
    args.output.write_bytes(data)
    print(f'{args.output}: {len(catalogue["games"])} sets, {sum(g["support"] == "phase1" for g in catalogue["games"])} in scope, {len(data)} bytes, '
          f'sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
