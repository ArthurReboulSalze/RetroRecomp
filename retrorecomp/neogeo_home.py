"""Home mode held by the program: the arcade board, the same firmware, one bit. Neo Geo only.

A console and an arcade board differ for a game by bit 7 of the word at $380000 (REG_STATUS_B): 0 on a console, 1 on a board. A
system ROM that carries the mark below supports a program that shows that bit as 0 from the first instruction and for the whole
session; everything else stays the arcade board (backup RAM, fix tiles, Z80 program, coin inputs). With the mark, F11 changes
between Arcade and Home; without it the bit is never touched, and the engine, the identities and the routes are those of before.

The mark, as the 68000 reads it: the 8 bytes `NeoFree\\0` at $C00600, then bit 0 of the word at $C0060A.

The Neo Geo conversion gives this module to `neogeo_build` as its `extension`: `staged` is called on each staged
project, `routes` on the planned routes. The machines that share the Geolith sources hash `neogeo_build` too, so nothing more of this
is in that file. Original work: MIT."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from zipfile import ZipFile

from . import zip_sets

PROGRAM_ROM = 'sp-s2.sp1'
MARK_OFFSET, MARK = 0x600, b'NeoFree\0'
FEATURES_OFFSET, HOLDS_HOME = 0x60a, 0x0001
STATUS_BIT = '(geo_get_system() == SYSTEM_AES ? 0x00 : 0x80)'
HELD_BIT = '(geo_get_system() == SYSTEM_AES || rr_ng_home_held ? 0x00 : 0x80)'
PREFIX = 'home-'
CONSOLE_BIOS = 'neo-epo.bin'
FAMILY_NOTICE = 'licenses/neofree-bios.md'


def marked(program: bytes) -> bool:
    """`program`: the system ROM as the 68000 reads it."""
    return (program[MARK_OFFSET:MARK_OFFSET + len(MARK)] == MARK and
            bool(int.from_bytes(program[FEATURES_OFFSET:FEATURES_OFFSET + 2], 'big') & HOLDS_HOME))


def home_by_program(bios: Path) -> bool:
    """Whether the archive's system ROM lets the program hold Home. Its content is checked by `neogeo.validate_bios`, not here."""
    with ZipFile(bios) as archive:
        entry = next((item for item in archive.infolist() if zip_sets.flat_name(item.filename) == PROGRAM_ROM), None)
        if entry is None:
            return False
        with archive.open(entry) as stream:
            stored = stream.read(FEATURES_OFFSET + 2)
    if len(stored) < FEATURES_OFFSET + 2:
        return False
    head = bytearray(stored)
    head[0::2], head[1::2] = stored[1::2], stored[0::2]      # stored with the two bytes of each word exchanged
    return marked(bytes(head))


def home_available(content: Path, bios: Path) -> bool:
    """An arcade-only cartridge keeps « Arcade Only »: to offer Home there, take this one condition out."""
    from .neogeo_build import aes_compatible
    return home_by_program(bios) and aes_compatible(content)


def bios_status(path: Path) -> dict:
    """`neogeo.validate_bios` for the Options page, which offers F11 to the console where the archive has its BIOS: with the mark,
    no game converted with this archive has a console mode."""
    from .neogeo import validate_bios
    found = validate_bios(path)
    return {key: value for key, value in found.items() if key != 'aes'} if home_by_program(path) else found


def project_home(project: Path) -> bool:
    return (project / 'bios.zip').is_file() and home_available(project / 'cartridge.neo', project / 'bios.zip')


def home_identity(cart: str, firmware: dict) -> str:
    """The quick states' identity in Home. The ordinary save and the learned paths keep the arcade one: the same board and ROMs."""
    return hashlib.sha256(json.dumps({'cart': cart, 'bios': firmware['sha256'], 'system': 'mvs-home', 'region': 'eu'},
                                     sort_keys=True).encode()).hexdigest()


def home_routes(set_name: str) -> dict:
    """The arcade routes that show what differs: a demo long enough for the restart after it, a game started, every button."""
    from .neogeo_validation import qualification_routes
    routes = qualification_routes(set_name)
    return {PREFIX + 'attract': routes['long-attract'], PREFIX + 'play': routes['play'], PREFIX + 'actions': routes['actions']}


def _replace(source: str, old: str, new: str, count: int = 1) -> str:
    if source.count(old) != count:
        raise ValueError(f'Pinned Neo Geo source changed at {old[:65]!r}.')
    return source.replace(old, new)


def patch_engine(engine: Path) -> None:
    """The two readings (byte and word) of REG_STATUS_B in a staged engine copy, which every staging writes again."""
    from .pinned_text import write_changed
    for name in ('geo_m68k.c', 'reference_m68k.c'):
        source = _replace((engine / name).read_text(encoding='utf-8'), STATUS_BIT, HELD_BIT, 2)
        write_changed(engine / name, _replace(source, '#include "geo_z80.h"\n', '#include "geo_z80.h"\n'
                      'extern int rr_ng_home_held;   /* neogeo_main.c: set before the first reset (retrorecomp/neogeo_home.py) */\n'))


def mode_lines(config: str) -> str:
    """The game header with the mark: F11 has two places, Arcade and Home; a console BIOS of the same archive is not offered."""
    return config.replace('#define RR_NG_AES_AVAILABLE 1\n', '#define RR_NG_AES_AVAILABLE 0\n') + '#define RR_NG_HOME_AVAILABLE 1\n'


def state_lines(config: str, home: str) -> str:
    """RR16_STATE_ROM (quick states) gets a third value; RR_NG_SAVE_ROM (scores and card) keeps the two it had."""
    start = '#define RR16_STATE_ROM ('
    line = next((row for row in config.split('\n') if row.startswith(start)), '')
    if not line:
        raise ValueError('The Neo Geo quick-state identity changed its form.')
    value = line[len(start) - 1:]
    return config.replace(line, f'#define RR16_STATE_ROM (rr_ng_home()?{json.dumps(home)}:{value})\n#define RR_NG_SAVE_ROM {value}')


def family_identity(cart: str, family: str) -> str:
    """The name of the save (scores, settings, memory card) of a game made with a free system ROM: the same for each of its releases,
    where a player's own BIOS is named by its exact content. The number goes up if a release cannot read the memory of the one before."""
    return hashlib.sha256(json.dumps({'cart': cart, 'bios': family, 'saves': 1, 'system': 'mvs', 'region': 'eu'},
                                     sort_keys=True).encode()).hexdigest()


def family_save_lines(config: str, family: str) -> str:
    """RR_NG_SAVE_ROM with the family's name for the board; the console's, and every quick state's, stay those of the exact ROM."""
    state, save = '#define RR16_STATE_ROM (', '#define RR_NG_SAVE_ROM ('
    line = next((row for row in config.split('\n') if row.startswith(save)), None)
    source = line or next((row for row in config.split('\n') if row.startswith(state)), '')
    found = re.fullmatch(r'#define \w+ (\(rr_ng_aes\(\)\?"[0-9a-f]{64}":)"[0-9a-f]{64}"\)', source)
    if not found:
        raise ValueError('The Neo Geo save identity changed its form.')
    chosen = f'#define RR_NG_SAVE_ROM {found[1]}{json.dumps(family)})'
    return config.replace(line, chosen) if line else config.replace(source, source + '\n' + chosen)


def drop_console_bios(archive: Path) -> None:
    """The project's own copy of the archive, without the console BIOS that no mode of this game starts: not packed, not translated."""
    with ZipFile(archive) as source:
        kept = [(entry, source.read(entry)) for entry in source.infolist() if entry.filename != CONSOLE_BIOS]
        if len(kept) == len(source.infolist()):
            return
    smaller = archive.with_suffix('.tmp')
    with ZipFile(smaller, 'w') as target:
        for entry, data in kept:
            target.writestr(entry, data)
    smaller.replace(archive)


def staged(project: Path) -> None:
    """`extension.staged` of the build's staging: nothing for a player's own BIOS."""
    if not (project / 'bios.zip').is_file():
        return
    if project_home(project):
        staged_home(project)
    from .neogeo import parse_neo, validate_bios
    from .pinned_text import write_changed
    family = validate_bios(project / 'bios.zip').get('family')
    if family:
        config, game = project / 'retro16_state_config.h', project / 'ng_game.h'
        name = family_identity(parse_neo(project / 'cartridge.neo').sha256, family)
        write_changed(config, family_save_lines(config.read_text(encoding='utf-8'), name))
        write_changed(game, game.read_text(encoding='utf-8') + '#define RR_NG_START_SHOWN 1\n')
        from .notices import notice_files
        from .paths import ASSETS
        notice_files('ng', (FAMILY_NOTICE,))      # an error if the profile does not declare it
        terms = project / 'notices.txt'
        write_changed(terms, terms.read_text(encoding='utf-8') + '\n## neofree-bios\n\n' + (ASSETS / FAMILY_NOTICE).read_text(encoding='utf-8').strip() + '\n')


def staged_home(project: Path) -> None:
    drop_console_bios(project / 'bios.zip')
    from .neogeo import parse_neo, validate_bios
    from .pinned_text import write_changed
    patch_engine(project / 'engine')
    home = home_identity(parse_neo(project / 'cartridge.neo').sha256, validate_bios(project / 'bios.zip'))
    for name, lines in (('ng_game.h', mode_lines), ('retro16_state_config.h', lambda text: state_lines(text, home))):
        write_changed(project / name, lines((project / name).read_text(encoding='utf-8')))


def routes(project: Path, set_name: str, planned: dict) -> dict:
    """`extension.routes` of the native build, and of the packed game's check: the game's own Home routes join the planned ones. A developer
    plan may add others, under other names; without the mark it cannot ask for Home (as for the console, `extended_routes`)."""
    if not project_home(project):
        if any(name.startswith(PREFIX) for name in planned):
            raise ValueError('Home qualification requested for an unavailable machine mode.')
        return planned
    own = home_routes(set_name)
    if own.keys() & planned.keys():
        raise ValueError('Extra Neo Geo route cannot replace a mandatory route.')
    return planned | own


def check_both_modes(executable: Path, project: Path) -> dict:
    """The delivered game in both modes: a quick state of one is refused by the other and changes nothing; the scores and the
    memory card written in one are read, unchanged, in the other. Home needs `state-checks` and `home-state-checks` made before."""
    from .conversion_common import check_exit, spawn
    from .core import ConversionError
    output = project / 'home-mode-checks'
    output.mkdir(exist_ok=True)

    def run(label, mode, frames, *extra, cwd=None, binary=None):
        report = output / (label + '.json')
        result = spawn([str(binary or executable), '--headless', '--' + mode, '--frames', str(frames), '--rtc-seed', '1760000000',
                        '--report', str(report), *map(str, extra)], cwd=cwd or output, timeout=max(240, frames / 60 * 4), capture_output=True)
        check_exit(result, lambda failed: ConversionError(f'Neo Geo Home mode check {label} failed ({failed.returncode}).'))
        return json.loads(report.read_text(encoding='utf-8'))

    for mode, folder in (('home', 'state-checks'), ('mvs', 'home-state-checks')):
        state = sorted((project / folder).glob('frame-*.rrstate'))[0]
        fresh = run('fresh-' + mode, mode, 60)
        refused = run('refused-' + mode, mode, 60, '--load-state', state, '--ignore-load-error')
        if not refused['load_rejected'] or refused['state_loaded'] or any(
                refused[key] != fresh[key] for key in ('image_hash', 'pcm_hash', 'extended_cpu_hash', 'extended_hardware_hash')):
            raise ConversionError('Neo Geo: a quick state of the other mode was not refused cleanly.')
    result = {'states_of_the_other_mode_refused': True, 'saves_read_by_the_other_mode': {}}
    hashes = lambda row, prefix='': tuple(row['persistent_memory'][prefix + key] for key in ('nvram_hash', 'card_hash'))
    for first, second in (('mvs', 'home'), ('home', 'mvs')):
        with tempfile.TemporaryDirectory(prefix='game-', dir=output) as temporary:
            folder = Path(temporary)
            binary = folder / 'game.exe'
            shutil.copy2(executable, binary)
            script = project / 'native-discovery' / ('play.inputs' if first == 'mvs' else PREFIX + 'play.inputs')
            wrote = run(f'save-{first}', first, 7200, '--persistent-memory', '--script', script, cwd=folder, binary=binary)
            shared = result['saves_read_by_the_other_mode']
            shared[first] = None                          # this route changes no memory: nothing to read, said by None
            if not wrote['persistent_memory']['saved']:
                continue
            files = [(path.name, path.read_bytes()) for path in folder.glob('datas/saves/*.rrsave')]
            read = run(f'save-{first}-read-{second}', second, 1, '--persistent-memory', cwd=folder, binary=binary)
            if len(files) != 1 or not read['persistent_memory']['loaded'] or hashes(read, 'initial_') != hashes(wrote) or \
                    [(path.name, path.read_bytes()) for path in folder.glob('datas/saves/*.rrsave')] != files:
                raise ConversionError('Neo Geo: the scores written in one mode were not read in the other.')
            shared[first] = True
    return result


def both_modes_text(checked: dict) -> str:
    """The log's line after `check_both_modes`: only what was seen."""
    names = {'mvs': 'Arcade', 'home': 'Home'}
    read = [f'{names[first]} read in {names[second]}' for first, second in (('mvs', 'home'), ('home', 'mvs'))
            if checked['saves_read_by_the_other_mode'][first]]
    return ('Neo Geo: a quick state of the other mode is refused; ' +
            ('scores of ' + ', scores of '.join(read) + '.' if read else 'no score was written on these routes, so none was read in the other mode.'))
