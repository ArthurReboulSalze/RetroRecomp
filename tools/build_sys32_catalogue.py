"""Build the ROM-free Sega System 32 catalogue from a pinned MAME driver source.

Development tool only: the converter reads the generated JSON, never MAME. The driver `segas32.cpp` is BSD-3-Clause (copyright-holders:
Aaron Giles). The generic reading of MAME sources is shared with the Capcom builders (tools/mame_driver_parse.py). The catalogue
describes boards and ROM layouts, never ROM contents: the sets of the single boards are in the scope (docs/SYSTEM32.md), the others are
named refusals. Unknown ROM macros, hash flags or input macros stop the build instead of being guessed.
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

from mame_driver_parse import (MAME_REPOSITORY, default_strings, drivers, function_macros, input_ports, object_macros,  # noqa: E402
                               rom_sets, source_text, split_arguments, strip_comments)
from retrorecomp.sys32_catalogue import MAME_REVISION  # noqa: E402

DRIVER = 'src/mame/sega/segas32.cpp'
SOURCES = {DRIVER: 'a658559f4cd00c08d7ee9137055b35a4898cc69de0cdf3a57366c373b2524c0a',
           'src/emu/ioport.cpp': 'd0c69fcfe5a2d8ca7d8518972f02e2f2b6576b71d6944cb3e051e54ef4a02604'}
NOTICE = ('Derived from MAME src/mame/sega/segas32.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles; switch labels of '
          'src/emu/ioport.cpp, license BSD-3-Clause, copyright-holders: Aaron Giles. See licenses/sys32-mame.md.')
OUTPUT = ROOT / 'assets/sys32-catalogue.json'
# The board of each machine configuration of the driver. Scope of the first version: the single System 32 boards.
BOARDS = {'sega_system32': 'plain', 'sega_system32_4p': '4p', 'sega_system32_ga2': 'v25-ga2', 'sega_system32_arf': 'v25-arf',
          'sega_system32_analog': 'analog', 'sega_system32_track': 'trackball'}
EXCLUDED = {'sega_system32_cd': 'cd_printer', 'sega_system32_dual_direct': 'linked_boards',
            'sega_system32_dual_direct_upd7725': 'linked_boards', 'sega_multi32': 'multi32', 'sega_multi32_analog': 'multi32',
            'sega_multi32_6p': 'multi32'}


def expand_load_macros(text: str) -> str:
    """The driver's own repeated loads (ROM_LOAD_x4 and the like: one ROM_LOAD and its RELOADs), written out."""
    macros = {name: value for name, value in function_macros(text).items() if re.fullmatch(r'ROM_LOAD\w*_x\d+', name)}
    if not macros:
        raise SystemExit('The repeated-load macros of the driver were not found.')
    body = re.sub(r'^#define[ \t]+(?:[^\n]*\\\n)*[^\n]*', '', text, flags=re.M)
    result, position = [], 0
    for match in re.finditer(r'\b(ROM_LOAD\w*_x\d+)\s*\(', body):
        depth, index = 1, match.end()
        while depth:
            depth += {'(': 1, ')': -1}.get(body[index], 0)
            index += 1
        params, template = macros[match.group(1)]
        for param, value in zip(params, split_arguments(body[match.end():index - 1])):
            template = re.sub(r'\b' + param + r'\b', lambda _, value=value: value, template)
        result += [body[position:match.start()], template]
        position = index
    return ''.join(result) + body[position:]


def support(row: dict) -> tuple[str, str]:
    if 'MACHINE_NOT_WORKING' in row['flags']:
        return 'excluded', 'not_working'
    if row['machine'] in EXCLUDED:
        return 'excluded', EXCLUDED[row['machine']]
    if row['machine'] not in BOARDS:
        raise SystemExit(f"{row['set']}: unknown machine configuration {row['machine']}")
    return 'phase1', ''


def build(cache: Path, *, offline: bool = False) -> dict:
    texts = {path: source_text(cache, path, sha, offline=offline, revision=MAME_REVISION) for path, sha in SOURCES.items()}
    driver = strip_comments(texts[DRIVER])
    flipped = frozenset(re.findall(r'\bGAMEL?\(\s*\d+\s*,\s*(\w+)\s*,[^\n]*ORIENTATION_FLIP_Y', driver))
    driver = driver.replace('ORIENTATION_FLIP_Y', 'ROT0')
    macros = object_macros(driver)
    roms = re.sub(r'^\s*DISK_(?:REGION|IMAGE\w*)\([^\n]*$', '', expand_load_macros(driver), flags=re.M)   # the CD sets are out of the scope
    sets = rom_sets(roms, macros)
    ports, _ = input_ports(driver, macros, default_strings(texts['src/emu/ioport.cpp']))
    games = []
    for row in drivers(driver):
        regions = [dict(region, tag=region['tag'].removeprefix('mainpcb:')) for region in sets[row['set']]]
        status, reason = support(row)
        # The default EEPROM contents some sets carry are a start value the board rewrites: never required of the player.
        dumped = [load for region in regions if region['tag'] != 'eeprom' for load in region['loads']]
        if status == 'phase1' and any(load.get('no_dump') for load in dumped):
            status, reason = 'excluded', 'incomplete_dump'
        games.append(dict(row, support=status, reason=reason, regions=regions, board=BOARDS.get(row['machine'], ''), mapper='',
                          flip_y=row['set'] in flipped,
                          inputs={tag.removeprefix('mainpcb:'): port for tag, port in ports[row['input']].items()}))
    if len({game['set'] for game in games}) != len(games):
        raise SystemExit('Duplicate set.')
    return {'schema': 1, 'notice': NOTICE,
            'source': {'repository': MAME_REPOSITORY, 'revision': MAME_REVISION, 'sha256': SOURCES, 'license': 'BSD-3-Clause'},
            'games': games}


def main():
    from build_cps2_catalogue import encode
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.deps' / ('mame-sys32-' + MAME_REVISION[:7]))
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--offline', action='store_true', help='use only the cached pinned sources')
    args = parser.parse_args()
    data = encode(build(args.cache, offline=args.offline))
    args.output.write_bytes(data)
    print(f'{args.output}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
