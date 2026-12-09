"""Build the ROM-free catalogue of the Konami 68000 boards from pinned MAME driver sources.

Development tool only: the converter reads the generated JSON, never MAME. The drivers `tmnt.cpp`, `tmnt2.cpp` and `xmen.cpp` are BSD-3-Clause
(copyright-holders: Nicola Salmoria), `rungun.cpp` too (R. Belmont), as are the input macros of `konamipt.h` (Manuel Abadia); the catalogue keeps their revision,
hashes and notice. The generic reading of MAME sources is shared with the Capcom catalogues (tools/mame_driver_parse.py). Unknown ROM
macros, hash flags or input macros stop the build instead of being guessed.

The board constants (memory map, clocks, chips) are not here: they are the board model's, chosen by the set's `board` column, which is
the name of the MAME machine. The `eeprom` region is the contents MAME starts a new EEPROM with: a file of the player's own romset,
recorded by its name, size and hashes like any ROM.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mame_driver_parse import (MAME_REPOSITORY, MAME_REVISION, default_strings, drivers, input_ports, object_macros,  # noqa: E402
                               rom_sets, source_text, strip_comments)

DRIVERS = ('src/mame/konami/tmnt.cpp', 'src/mame/konami/tmnt2.cpp', 'src/mame/konami/xmen.cpp', 'src/mame/konami/rungun.cpp')
PORTS = 'src/mame/konami/konamipt.h'
STRINGS = 'src/emu/ioport.cpp'
SOURCES = {'src/mame/konami/tmnt.cpp': '0269f855bb118a7c337f986e058bcb3890b806ee02cc9fe59e5de29a834a8dd3',
           'src/mame/konami/tmnt2.cpp': '9356e57d9c84ad46bbd988ecbd1f7306a7d5fb1179203d628896069dc0ba33f4',
           'src/mame/konami/xmen.cpp': '0b497b65f01811b38ad54b435863b392b42ca0298dd70b8c860243c27c639514',
           'src/mame/konami/rungun.cpp': '745613d45a62252608a25e47221511c90592133fa79970b01d81dd8a5eee8ee0',
           PORTS: '21b2bc4878925afd0ed025836c29fc5d2f772337ba7f65e16428a1c367ff3416',
           STRINGS: 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/konami/tmnt.cpp, tmnt2.cpp and xmen.cpp, license BSD-3-Clause, copyright-holders: Nicola Salmoria; '
          'src/mame/konami/rungun.cpp, license BSD-3-Clause, copyright-holders: R. Belmont; input macros of src/mame/konami/konamipt.h, license BSD-3-Clause, copyright-holders: Manuel Abadia; switch labels of '
          'src/emu/ioport.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles. See licenses/konami-machine.md.')
OUTPUT = ROOT / 'assets/konami-catalogue.json'
# The boards in scope (docs/KONAMI.md); the other machines of the drivers are named refusals.
BOARDS = frozenset(('tmnt', 'mia', 'punkshot', 'thndrx2', 'lgtnfght', 'blswhstl', 'ssriders', 'tmnt2', 'xmen', 'rng'))
# Run and Gun's « dual screen » sets are the one-screen sets' ROMs behind a demultiplexer; the twin cabinet's own versions exist on two screens alone.
EXCLUDED_BOARDS = {'cuebrick': 'no_sound_cpu', 'prmrsocr': 'rotation_board', 'glfgreat': 'not_working', 'xmen6p': 'two_screens', 'rng_dual': 'two_screens_demux'}
EXCLUDED_SETS = {'rungunuabd': 'two_screens', 'rungunuaad': 'two_screens'}


def support(row: dict) -> tuple[str, str]:
    # MAME names the maker: 'bootleg' is the only modified company of these drivers. `punkshot2a` is Konami's for MAME, which only
    # wonders whether it was hacked: it stays a set like the others.
    if row['company'].casefold() == 'bootleg':
        return 'excluded', 'bootleg_or_hack'
    if row['set'] in EXCLUDED_SETS:
        return 'excluded', EXCLUDED_SETS[row['set']]
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if row['machine'] in EXCLUDED_BOARDS:
        return 'excluded', EXCLUDED_BOARDS[row['machine']]
    if row['machine'] not in BOARDS:
        raise SystemExit(f"{row['set']}: unknown board {row['machine']}")
    return 'phase1', ''


def players(inputs: dict) -> int:
    """The players a set's controls serve: the highest player with a first attack button."""
    return max(player for port in inputs.values() for _mask, kind, player in port['inputs'] if kind == 'button1')


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline) for path, sha in SOURCES.items()}
    strings, port_macros, games = default_strings(texts[STRINGS]), strip_comments(texts[PORTS]), []
    for path in DRIVERS:
        driver = strip_comments(texts[path])
        macros = object_macros(driver)
        sets, rows = rom_sets(driver, macros), drivers(driver)
        ports, switches = input_ports(port_macros + '\n' + driver, macros, strings)
        for row in rows:
            regions = sets[row['set']]
            status, reason = support(row)
            if status == 'phase1' and any(load.get('no_dump') for region in regions for load in region['loads']):
                status, reason = 'excluded', 'incomplete_dump'
            game = dict(row, support=status, reason=reason, regions=regions, board=row['machine'], mapper='')
            if status == 'phase1':          # the cocktail controls of two excluded sets are not read by the shared parser
                game.update(inputs=ports[row['input']], switches=switches[row['input']], players=players(ports[row['input']]))
            games.append(game)
    if len({game['set'] for game in games}) != len(games):
        raise SystemExit('Duplicate set.')
    return {'schema': 1, 'notice': NOTICE,
            'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
            'games': games}


def encode(catalogue: dict) -> bytes:
    """Stable bytes: one game per line keeps reviews of later updates readable."""
    head = {key: value for key, value in catalogue.items() if key != 'games'}
    text = json.dumps(head, sort_keys=True, separators=(',', ':'))[:-1]
    rows = ',\n'.join(json.dumps(game, sort_keys=True, separators=(',', ':')) for game in catalogue['games'])
    return (text + ',"games":[\n' + rows + '\n]}\n').encode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-konami-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    data = encode(build(args.cache, offline=args.offline))
    args.output.write_bytes(data)
    print(f'{args.output}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
