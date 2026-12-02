"""Build the ROM-free Sega Y Board catalogue from pinned MAME driver sources.

Development tool only: the converter reads the generated JSON, never MAME. The driver `segaybd.cpp` and the header `segaipt.h` are BSD-3-Clause
(copyright-holders: Aaron Giles); the catalogue keeps their revision, hashes and notice. The generic reading of MAME sources is shared with the other
arcade builders (tools/mame_driver_parse.py), the analogue ports and the file's layout with the X Board's.

The programs of the drive boards and of the link board are not read: nothing emulates those boards, so a set is complete without them. Unknown ROM
macros, input macros, machines or analogue controls stop the build instead of being guessed.
"""
import argparse
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_xboard_catalogue import analogue_inputs, encode  # noqa: E402
from mame_driver_parse import (MAME_REPOSITORY, MAME_REVISION, default_strings, drivers, input_ports, object_macros, rom_sets, source_text,  # noqa: E402
                               strip_comments, toggles)

SOURCES = {'src/mame/sega/segaybd.cpp': '0bfd60fa462a9f7e61a7c7b1d9096e7b651c1506c0346e671118c3de3469a566',
           'src/mame/sega/segaipt.h': 'e5adc6801642b886929e8dff8aa9b7d0803454dc95797f25a87aa677c287bfd9',
           'src/emu/ioport.cpp': 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/sega/segaybd.cpp and segaipt.h, license BSD-3-Clause, copyright-holders: Aaron Giles; switch labels of '
          'src/emu/ioport.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles. See licenses/sega-yboard.md.')
# `user1`: the samples of Power Drift once more, as four ROMs of a daughter card; `driver`: the R360's motion computer.
OPTIONAL_REGIONS = frozenset(('drive_board', 'motorcpu', 'linkcpu', 'user1', 'driver'))
MACHINES = {'yboard': '', 'yboard_deluxe': '', 'yboard_link': 'link'}              # what the cabinet adds: the deluxe one a drive board nothing emulates
INITS = {'init_gforce2', 'init_gloc', 'init_r360', 'init_pdrift', 'init_rchase'}    # they only name the cabinet's lamps and motors


def support(row: dict, regions: list[dict]) -> tuple[str, str]:
    if 'bootleg' in row['company'].casefold() or 'bootleg' in row['title'].casefold():
        return 'excluded', 'bootleg_or_hack'
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if MACHINES[row['machine']] == 'link':
        return 'excluded', 'link_board'
    if any(load.get('no_dump') for region in regions for load in region['loads']):
        return 'excluded', 'incomplete_dump'
    return 'phase1', ''


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline) for path, sha in SOURCES.items()}
    strings = default_strings(texts['src/emu/ioport.cpp'])
    text = strip_comments(texts['src/mame/sega/segaipt.h']) + strip_comments(texts['src/mame/sega/segaybd.cpp'])
    macros = object_macros(text)
    sets, rows = rom_sets(text, macros, OPTIONAL_REGIONS), drivers(text)
    ports, switches = input_ports(text, macros, strings)
    analogue, levers = analogue_inputs(text, macros, ''), toggles(text, macros)
    used = {row['input'] for row in rows}
    catalogue = {'schema': 1, 'notice': NOTICE,
                 'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
                 'dip_blocks': {name: found for name, found in sorted(switches.items()) if name in used}, 'games': []}
    for row in rows:
        if row['machine'] not in MACHINES or row['init'] not in INITS:
            raise SystemExit(f"{row['set']}: unknown machine or start-up function {row['machine']} {row['init']}")
        regions = sets[row['set']]
        status, reason = support(row, regions)
        block = ports[row['input']]
        players = max((player for port in block.values() for _, kind, player in port['inputs'] if kind.startswith(('joystick', 'button'))), default=1)
        catalogue['games'].append(dict(row, support=status, reason=reason, regions=regions, board='yboard', mapper='none', players=players, inputs=block,
                                       analogue=analogue[row['input']], toggles=levers[row['input']]))
    names = [game['set'] for game in catalogue['games']]
    if len(set(names)) != len(names) or {game['parent'] for game in catalogue['games'] if game['parent']} - set(names):
        raise SystemExit('Duplicate set or unknown parent.')
    return catalogue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-yboard-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=ROOT / 'assets/yboard-catalogue.json')
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    catalogue = build(args.cache, offline=args.offline)
    data = encode(catalogue)
    args.output.write_bytes(data)
    print(f'{args.output}: {len(catalogue["games"])} sets, {sum(g["support"] == "phase1" for g in catalogue["games"])} in scope, {len(data)} bytes, '
          f'sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
