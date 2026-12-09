"""Build the ROM-free Sega System 16 and System 18 catalogues from pinned MAME driver sources.

Development tool only: the converter reads the generated JSON, never MAME. The drivers `segas16a.cpp`, `segas16b.cpp` and `segas18.cpp`
and the header `segaipt.h` are BSD-3-Clause (copyright-holders: Aaron Giles); the catalogues keep their revision, hashes and notice. The
generic reading of MAME sources is shared with the Capcom builders (tools/mame_driver_parse.py). Two catalogues come out of one run:
`assets/sys16-catalogue.json` (the 16A and 16B boards) and `assets/sys18-catalogue.json`.

No key and no microcontroller program is ever in these files: MAME keeps them in ROM regions (`maincpu:key`, `soundcpu:key`, `mcu`) that the
player's own romset carries; only the file's name, size and hashes are recorded so that the file a player supplies can be recognised.
Unknown ROM macros, hash flags, input macros, machines or start-up functions stop the build instead of being guessed.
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

from mame_driver_parse import (MAME_REPOSITORY, MAME_REVISION, default_strings, drivers, input_ports, object_macros,  # noqa: E402
                               rom_sets, source_text, strip_comments)

SOURCES = {'src/mame/sega/segas16a.cpp': 'b31a1ba9dbc885733d7b56adfaac10e3aac20169a8a856b36401af2b92e62300',
           'src/mame/sega/segas16b.cpp': '74e56609282b458584cd4ea8ef4679cc51b970b01c239670bbfd5d49d9592392',
           'src/mame/sega/segas18.cpp': 'eb68700885ea4de1e0059ba17c75a2e11e1224da9036fcc28e735fb0334dc68e',
           'src/mame/sega/segaipt.h': 'e5adc6801642b886929e8dff8aa9b7d0803454dc95797f25a87aa677c287bfd9',
           'src/emu/ioport.cpp': 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/sega/segas16a.cpp, segas16b.cpp, segas18.cpp and segaipt.h, license BSD-3-Clause, copyright-holders: '
          'Aaron Giles; switch labels of src/emu/ioport.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles. '
          'The file holds no encryption key and no microcontroller program. See licenses/sega-system16.md.')
# (driver, catalogue): the 16A and the 16B are one machine of the converter, the System 18 another.
DRIVERS = (('segas16a', 'sys16'), ('segas16b', 'sys16'), ('segas18', 'sys18'))
# Programmable logic dumps document the boards; they are never loaded.
PLD_REGIONS = frozenset(('plds',))
# What encrypts or protects the 68000 and the sound Z80, read from the machine's name (the rest of the name says the ROM board).
PROTECTIONS = (('fd1094_i8751', 'fd1094+i8751'), ('fd1094', 'fd1094'), ('fd1089a', 'fd1089a'), ('fd1089b', 'fd1089b'), ('mc8123', 'mc8123'),
               ('i8751', 'i8751'))
# Machines of the drivers that are not the boards the converter models, with the reason a player reads.
OTHER_MACHINES = {
    'system16a_no7751p': 'sound_encryption',               # a 315-5177 sound CPU
    'aceattaca_fd1094': 'special_input', 'aceattacb_fd1094': 'special_input', 'hwchamp': 'special_input', 'hwchamp_fd1094': 'special_input',
    'wwally': 'special_input', 'wwally_fd1094': 'special_input',
    'wfishing': 'special_input', 'system16c': 'other_hardware', 'atomicp': 'other_hardware', 'lockonph': 'other_hardware',
    'dfjail': 'other_hardware', 'fpointbl': 'bootleg_or_hack', 'fpointbla': 'bootleg_or_hack', 'system16b_split': 'bootleg_or_hack'}
MACHINES = frozenset((
    'system16a', 'system16a_no7751', 'system16a_fd1089a', 'system16a_fd1089a_no7751', 'system16a_fd1089b', 'system16a_fd1089b_no7751',
    'system16a_fd1094', 'system16a_fd1094_no7751', 'system16a_i8751',
    'system16b', 'system16b_mc8123', 'system16b_fd1089a', 'system16b_fd1089b', 'system16b_fd1094', 'system16b_i8751', 'system16b_5797',
    'system16b_i8751_5797', 'system16b_fd1094_5797',
    'system18', 'system18_fd1094', 'system18_fd1094_i8751', 'system18_i8751', 'ddcrew4p', 'ddcrew4p_fd1094', 'lghost', 'lghost_fd1094'))
# Input types that need a control the converter does not have. Light guns: Laser Ghost's, the only ones of the three drivers, are in the System 18 board.
SPECIAL_INPUTS = re.compile(r'trackball|dial|paddle|pedal|ad_stick|positional|mahjong|hanafuda')
ROM_BOARDS_16B = re.compile(r'_(5358_small|5358|5521|5704|5797)$')
ROM_BOARDS_18 = {'init_generic_shad': '171-5873', 'init_generic_5874': '171-5874', 'init_generic_5987': '171-5987',
                 'init_ddcrew4p': '171-5987', 'init_lghost': '171-5987', 'init_wwally': '171-5987', 'init_hamaway': '837-7525'}
# Start-up functions of the 16B that choose the alternate tile word.
ALTERNATE_TILES = frozenset(('init_dunkshot_5358_small', 'init_timescan_5358_small', 'init_sjryuko_5358_small'))


def protection(machine: str) -> str:
    return next((value for part, value in PROTECTIONS if part in machine), 'none')


def board(driver: str, row: dict) -> str:
    """The ROM board a set sits on, as the runtime names it; the empty string when it is no board of the converter."""
    if driver == 'segas16a':
        return 'system16a'
    if driver == 'segas16b':
        match = ROM_BOARDS_16B.search(row['init'])
        return '171-' + match.group(1).replace('_', '-') if match else ''
    return ROM_BOARDS_18.get(row['init'], '')


def support(driver: str, row: dict, ports: dict, regions: list) -> tuple[str, str]:
    title, company = row['title'].casefold(), row['company'].casefold()
    if 'bootleg' in company or 'bootleg' in title or 'hack' in company or 'hack' in title:
        return 'excluded', 'bootleg_or_hack'
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if row['machine'] in OTHER_MACHINES:
        return 'excluded', OTHER_MACHINES[row['machine']]
    if row['machine'] not in MACHINES:
        raise SystemExit(f"{row['set']}: unknown machine {row['machine']}")
    if any(SPECIAL_INPUTS.search(kind) for port in ports.values() for _, kind, _ in port['inputs']):
        return 'excluded', 'special_input'
    if not board(driver, row):
        return 'excluded', 'other_hardware'
    missing = [region['tag'] for region in regions for load in region['loads'] if load.get('no_dump')]
    if missing:
        return 'excluded', 'mcu_undumped' if missing == ['mcu'] else 'incomplete_dump'
    return 'phase1', ''


def players(ports: dict) -> int:
    """How many players the set's inputs name: the highest player with a joystick or a button."""
    return max((player for port in ports.values() for _, kind, player in port['inputs']
                if kind.startswith(('joystick', 'button'))), default=2)


def expand_coinage(text: str) -> str:
    """The header's coin switches are written with macros inside macros (SEGA_COINAGE_A_PART_H...), which the parser does not open: their lines take the place of their
    names, or a switch would be left with its last setting only and dropped."""
    parts = dict(re.findall(r'^#define (SEGA_COINAGE_[AB]_PART_[HL])[ \t]*\\\n((?:.*\\\n)*.*)\n', text, flags=re.M))
    if len(parts) != 4:
        raise SystemExit('segaipt.h: the coinage macros changed')
    return re.sub(r'^([ \t]+)(SEGA_COINAGE_[AB]_PART_[HL])\b', lambda match: parts[match[2]].rstrip(), text, flags=re.M)


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline) for path, sha in SOURCES.items()}
    strings = default_strings(texts['src/emu/ioport.cpp'])
    shared = expand_coinage(strip_comments(texts['src/mame/sega/segaipt.h']))
    catalogues = {}
    for driver, system in DRIVERS:
        text = shared + strip_comments(texts[f'src/mame/sega/{driver}.cpp'])
        macros = object_macros(text)
        sets, rows = rom_sets(text, macros, PLD_REGIONS), drivers(text)
        port_blocks, switches = input_ports(text, macros, strings)
        catalogue = catalogues.setdefault(system, {
            'schema': 1, 'notice': NOTICE,
            'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
            'dip_blocks': {}, 'games': []})
        for row in rows:
            ports = port_blocks[row['input']]
            status, reason = support(driver, row, ports, sets[row['set']])
            block = f"{driver}:{row['input']}"                  # two drivers may use one name for different inputs
            catalogue['dip_blocks'][block] = switches[row['input']]
            catalogue['games'].append(dict(
                row, input=block, driver=driver, support=status, reason=reason, regions=sets[row['set']], board=board(driver, row),
                mapper=protection(row['machine']), players=players(ports), inputs=ports,
                speech=driver == 'segas16a' and 'no7751' not in row['machine'], alternate_tiles=row['init'] in ALTERNATE_TILES))
    for system, catalogue in catalogues.items():
        names = [game['set'] for game in catalogue['games']]
        if len(set(names)) != len(names):
            raise SystemExit(f'{system}: duplicate set.')
        unknown = {game['parent'] for game in catalogue['games'] if game['parent']} - set(names)
        if unknown:
            raise SystemExit(f'{system}: unknown parents {sorted(unknown)}')
        catalogue['dip_blocks'] = dict(sorted(catalogue['dip_blocks'].items()))
    return catalogues


def encode(catalogue: dict) -> bytes:
    """Stable bytes: one game per line keeps reviews of later updates readable."""
    head = {key: value for key, value in catalogue.items() if key != 'games'}
    text = json.dumps(head, sort_keys=True, separators=(',', ':'))[:-1]
    rows = ',\n'.join(json.dumps(game, sort_keys=True, separators=(',', ':')) for game in catalogue['games'])
    return (text + ',"games":[\n' + rows + '\n]}\n').encode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-sega16-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=ROOT / 'assets', help='the folder of the catalogues')
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    for system, catalogue in build(args.cache, offline=args.offline).items():
        data = encode(catalogue)
        target = args.output / f'{system}-catalogue.json'
        target.write_bytes(data)
        print(f'{target}: {len(catalogue["games"])} sets, {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
