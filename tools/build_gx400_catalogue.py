"""Build the ROM-free catalogue of the Konami GX400 family of boards from pinned MAME driver sources.

Development tool only: the converter reads the generated JSON, never MAME. The driver `nemesis.cpp` is BSD-3-Clause (copyright-holders: Bryan McPhail),
as are the input macros of `konamipt.h` (Manuel Abadia); the catalogue keeps their revision, hashes and notice. The generic reading of MAME sources is
shared with the other arcade builders (tools/mame_driver_parse.py), the file's layout with the X Board's. Unknown ROM macros,
input macros or machines stop the build instead of being guessed.

The board constants (memory map, clocks, chips) are not here: they are the board model's, chosen by the set's `board` column, which is the name of the
MAME machine. The wheels and the pedals (ports WHEEL and ACCEL) are not read yet. The sets of the Bubble System are named refusals: MAME simulates their bubble memory controller and marks them so.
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
from mame_driver_parse import (MAME_REPOSITORY, MAME_REVISION, default_strings, drivers, expand, input_ports, object_macros, rom_sets, source_text,  # noqa: E402
                               strip_comments, toggles)

DRIVER, PORTS, STRINGS = 'src/mame/konami/nemesis.cpp', 'src/mame/konami/konamipt.h', 'src/emu/ioport.cpp'
SOURCES = {DRIVER: 'e0a789843edf96ea5cf545f600f17ba24df81dd20ea8a3f4ce45d88071f1d632',
           PORTS: '21b2bc4878925afd0ed025836c29fc5d2f772337ba7f65e16428a1c367ff3416',
           STRINGS: 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/konami/nemesis.cpp, license BSD-3-Clause, copyright-holders: Bryan McPhail; input macros of '
          'src/mame/konami/konamipt.h, license BSD-3-Clause, copyright-holders: Manuel Abadia; switch labels of src/emu/ioport.cpp, license BSD-3-Clause, '
          'copyright-holders: Aaron Giles. See licenses/konami-gx400.md.')
BOARDS = frozenset(('nemesis', 'konamigt', 'gx400', 'gradius', 'rf2_gx400', 'salamand', 'blkpnthr', 'citybomb', 'nyanpani', 'hcrash'))
BUBBLE = frozenset(('bubsys', 'bs_gradius', 'bs_rf2'))


def support(row: dict, regions: list[dict]) -> tuple[str, str]:
    if row['machine'] in BUBBLE:
        return 'excluded', 'bubble_system'
    if row['machine'] not in BOARDS:
        raise SystemExit(f"{row['set']}: unknown board {row['machine']}")
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if any(load.get('no_dump') for region in regions for load in region['loads']):
        return 'excluded', 'incomplete_dump'
    return 'phase1', ''


def with_bare_macros(text: str) -> str:
    """The input blocks with the macros of konamipt.h that take no argument written out: the shared reading sees calls alone, and would leave such a port empty."""
    bare = {name: value for name, value in object_macros(text).items() if name.startswith('KONAMI') and 'PORT_' in expand(value, object_macros(text))}
    return re.sub(r'INPUT_PORTS_START\(.*?INPUT_PORTS_END', lambda block: expand(block.group(0), bare), text, flags=re.S)


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline) for path, sha in SOURCES.items()}
    text = strip_comments(texts[PORTS]) + '\n' + strip_comments(texts[DRIVER])
    macros = object_macros(text)
    sets, rows = rom_sets(text, macros, frozenset(('pld',))), drivers(text)          # a logic chip's dump: nothing loads it
    blocks = with_bare_macros(text)
    ports, switches = input_ports(blocks, macros, default_strings(texts[STRINGS]))
    levers = toggles(blocks, macros)
    catalogue = {'schema': 1, 'notice': NOTICE,
                 'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
                 'dip_blocks': {}, 'games': []}
    for row in rows:
        regions = sets[row['set']]
        status, reason = support(row, regions)
        game = dict(row, support=status, reason=reason, regions=regions, board=row['machine'], mapper='')
        if status == 'phase1':
            block = ports[row['input']]
            if 'coin1' not in {kind for port in block.values() for _, kind, _ in port['inputs']}:
                raise SystemExit(f"{row['set']}: no coin among its controls; a macro was not read.")
            game.update(inputs=block, players=max((player for port in block.values() for _, kind, player in port['inputs'] if kind.startswith('button')), default=1),
                        toggles=levers[row['input']])
            catalogue['dip_blocks'][row['input']] = switches[row['input']]
        catalogue['games'].append(game)
    names = [game['set'] for game in catalogue['games']]
    if len(set(names)) != len(names) or {game['parent'] for game in catalogue['games'] if game['parent']} - set(names):
        raise SystemExit('Duplicate set or unknown parent.')
    return catalogue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-gx400-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=ROOT / 'assets/gx400-catalogue.json')
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    catalogue = build(args.cache, offline=args.offline)
    data = encode(catalogue)
    args.output.write_bytes(data)
    print(f'{args.output}: {len(catalogue["games"])} sets, {sum(g["support"] == "phase1" for g in catalogue["games"])} in scope, {len(data)} bytes, '
          f'sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
