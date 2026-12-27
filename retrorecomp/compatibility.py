"""The newest converter version an export is compatible with (Arthur, 20 Nov 2026).

A release that changes only the converter (its window, its tools) leaves an export as it is: its role stamps (game,
host and build, `compilation_inputs.role_stamps`, the inputs the upgrade logic compares through the receipt's game and
host parts) are those of the running converter, so nothing would be rebuilt. The library then shows that export as
compatible with the running version (« Converti avec 1.9.0 · compatible 1.9.1 »).

Stamps are not all that converts a game again: the per-game tables (request_rows.py) and the arcade catalogues are in no
stamp, and the judge can overturn its verdicts (freshness.JUDGE_REVISION). So each release also records, per console, one
digest of what that machine reads there (`rows`, `rows_digest`): another digest, or none recorded (releases up to 1.12.1),
no label for that machine. It only removes a label: which game is converted again is its request's affair.

The stamps an export was made with are not in its report (the receipt keeps only hashes of whole request parts), so
each release records its own role stamps, per console, in `assets/release-stamps.json` (tools/release_stamps.py, at
release time). An export whose release is recorded there with the running converter's stamps for its console is
compatible; one whose release is not recorded, or whose stamps differ in any role, is not: it gets upgraded or
reconverted as today and then carries the new version itself.

Only the library's row is stamped (`Game.compatible`). The conversion report keeps the version it was made with, and
the game keeps showing that version (RR_RECOMP_VERSION): no file of the export is written, no stamp moves.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import importlib
import json
from pathlib import Path

from . import __version__
from .paths import ASSETS

RESOURCE = 'assets/release-stamps.json'
# Schema 2 (1.15.0, stamps after 1.15.0 P1): a console's key is its id, or 'machine/unit' for each stamp unit of a machine
# that has units (retrorecomp/stamp_units.py). Schema 1 (up to 1.12.1) has machine ids only; it is still read (N-1).
SCHEMA = 2
READ_SCHEMAS = (1, 2)
# Where and how a release's stamps were computed: schema 2 records it per release under `recorded_with` (platform, Python,
# stamp label). The releases of schema 1 (up to 1.12.1) were recorded by the Windows converter with Python 3.14 and label
# v3, whose modules were hashed by their compiled bytecode: only that platform and Python give those stamps. Label v4
# hashes a module's syntax tree, the same on Windows and Linux.
RECORDED_BEFORE_SCHEMA_2 = {'platform': 'win32', 'python': '3.14', 'label': 'v3'}
ROLES = ('game', 'host', 'build')
# The tables no stamp hashes: (the machines that read them, the data module, the tables). A table left out of this list
# would leave a label that claims too much: tests/test_compatibility.py refuses it.
ROWS_READ = (
    (('sms',), 'gun_rows', ('LIGHT_PHASER', 'LIGHT_PHASER_NOT', 'LIGHT_PHASER_NAMES')),
    (('md', 's32x', 'snes'), 'gun_rows', ('CARTRIDGES', 'CARTRIDGE_NAMES')),
    (('snes',), 'gun_rows', ('SNES_JUSTIFIER', 'SNES_SCOPE')),
    (('megacd',), 'gun_rows', ('MEGACD', 'MEGACD_HELD', 'MEGACD_READ')),
    (('psx',), 'gun_rows', ('PSX_GUNS', 'PSX_GUN_CHOICE')),
    (('md', 's32x'), 'md_rows', ('PROFILES', 'JCART_DUMPS', 'TEAM_PLAYER_DUMPS', 'EEPROM_PRODUCTS')),
    (('md', 's32x'), 'megadrive_cartridges', ('HEADERLESS', 'PROTOTYPES_WITHOUT_HEADER')),
    (('snes',), 'snes_rows', ('PROFILES', 'MULTITAP_GAMES', 'ROUTES')),
    (('amiga', 'a1200'), 'amiga_rows', ('SLAVES_FOR_A_68020', 'ROUTE_ANSWERS', 'ROUTE_STOPS', 'ROUTE_PLAYER2',
                                       'CPU_STOCK_ONLY')),
    (('nes',), 'nes_rows', ('ZAPPER_OPTIONAL', 'ZAPPER_TITLES', 'FOUR_SCORE_TITLES')),
)
KEEP_RELEASES = 12              # the oldest entries are dropped when a release adds its own
# Rows whose export cannot be vouched for: gone, not a file the converter can read, or changed since its receipt.
UNVOUCHED = frozenset(('missing', 'unverified', 'changed', 'unknown_core'))
UNKNOWN_CORE = '?'                # export_unit: built with a core this version no longer declares, so never compatible


def _document(path: Path | None = None) -> dict:
    try:
        data = json.loads((Path(path) if path is not None else ASSETS / RESOURCE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) and data.get('schema') in READ_SCHEMAS else {}


def recorded_with(version: str, path: Path | None = None) -> dict:
    """{'platform', 'python'} the stamps of `version` were computed with."""
    where = _document(path).get('recorded_with', {})
    found = where.get(version) if isinstance(where, dict) else None
    return dict(found) if isinstance(found, dict) else dict(RECORDED_BEFORE_SCHEMA_2)


def load(path: Path | None = None) -> dict:
    """{version: {console: {'game', 'host', 'build'}}}; {} for a missing or unknown file (nothing is then compatible)."""
    try:
        data = json.loads((Path(path) if path is not None else ASSETS / RESOURCE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get('schema') not in READ_SCHEMAS or not isinstance(data.get('releases'), dict):
        return {}
    return {version: consoles for version, consoles in data['releases'].items()
            if isinstance(version, str) and isinstance(consoles, dict)}


@lru_cache(maxsize=None)
def _table() -> dict:
    return load()


@lru_cache(maxsize=None)
def running_stamps(key: str) -> tuple:
    """The running converter's role stamps for one console, or one stamp unit ('machine/unit'), in ROLES order."""
    from .compilation_inputs import role_stamps
    stamps = role_stamps(*key.split('/', 1))
    return tuple(stamps.get(role, '') for role in ROLES)


def _canonical(value):
    """A table's value as JSON that two runs write alike: sets and keys in a fixed order."""
    if isinstance(value, dict):
        return {'keys': sorted(([_canonical(key), _canonical(item)] for key, item in value.items()), key=json.dumps)}
    if isinstance(value, (set, frozenset)):
        return {'set': sorted((_canonical(item) for item in value), key=json.dumps)}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    return {'bytes': value.hex()} if isinstance(value, bytes) else value


@lru_cache(maxsize=None)
def rows_digest(system: str) -> str:
    """One digest of what converts a game of `system` again without moving a stamp: its per-game tables, its arcade
    catalogue (and those it shares), its discovery budgets, its stamp units, the rules of the simulation identity, the keys
    of a request (added and removed) and the judge revision."""
    from . import scan_levels, simulation_identity, stamp_units
    from .freshness import GAME_KEYS_ADDED, GAME_KEYS_REMOVED, JUDGE_REVISION
    from .systems import get_profile
    read = {'judge': JUDGE_REVISION, 'request_keys': sorted(GAME_KEYS_ADDED), 'removed_keys': sorted(GAME_KEYS_REMOVED),
            'simulation_identity': simulation_identity.SCHEMA,
            'budgets': {level: scan_levels.budget(system, level) for level in scan_levels.LEVELS},
            'units': stamp_units.UNITS.get(system)}
    for machines, module, names in ROWS_READ:
        if system in machines:
            tables = importlib.import_module('.' + module, __package__)
            read.update({f'{module}.{name}': getattr(tables, name) for name in names})
    catalogues = get_profile(system).catalogues
    if catalogues and catalogues.local_catalogue:
        from . import catalogue_record
        module = catalogue_record.module_for(catalogues.local_catalogue)
        for index, source in enumerate((module, *getattr(module, 'shared_catalogues', tuple)())):
            read[f'catalogue{index}'] = {key: value for key, value in catalogue_record._data(source).items()
                                         if key not in ('source', 'notice')}       # no game reads them
    text = json.dumps(_canonical(read), sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(text.encode('ascii')).hexdigest()


def stamp_keys(system: str) -> list:
    """The keys of one machine in the table: its id, or one 'machine/unit' per stamp unit (its id for a primary core)."""
    from .compilation_inputs import stamp_units
    return [f'{system}/{unit}' if unit else system for unit in stamp_units(system)] or [system]


def released_keys(system: str) -> list:
    """The keys a released game of the machine may have, and the only ones a release records (tools/release_stamps.py, the packaged
    `_compilation-stamps`): `stamp_keys` without those of its developer-only cores, whose stamps are still computed."""
    from .machine_cores import cores
    return [key for key in stamp_keys(system) if key not in {f'{system}/{core.id}' for core in cores(system) if core.developer_only}]


def export_unit(system: str, report_path) -> str | None:
    """The stamp unit of an export of a machine of several cores (machine_cores.py), read from its report: '' for the primary
    core, the core's id for another, UNKNOWN_CORE for one this version no longer declares; a report of 1.15.1 or before names
    its engine by `backend` only. None for a machine without cores, or when the report cannot be read (then every unit is
    asked: never more than proved)."""
    from . import machine_cores
    if not machine_cores.cores(system) or not report_path:
        return None
    try:
        report = json.loads(Path(report_path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(report, dict):
        return None
    core = machine_cores.core_of_report(system, report)
    if core is None:
        return UNKNOWN_CORE
    return '' if core == machine_cores.primary(system) else core.id


def compatible_version(version: str, system: str, table: dict | None = None, stamps=running_stamps,
                       running: str = __version__, rows=rows_digest, unit: str | None = None) -> str:
    """`running` when an export made by release `version` for `system` would be left as it is by the running converter
    (every role stamp recorded for that release, and its digest of the tables, equal the running ones); '' otherwise, and
    for an export of the running version itself."""
    if not version or version == running or unit == UNKNOWN_CORE:
        return ''
    entries = (table if table is not None else _table()).get(version, {})
    # A machine with stamp units is compatible when every one of its units is (the library's row does not say which unit
    # its game is: never more than what is proved).
    # An export of a machine of several cores is judged on its own core's key alone (`unit`, export_unit): a Banked export on
    # 'sms', a Functions export on 'sms/functions'.
    # A core that is developer only has made no released game: its key is not asked of an export that does not say its core.
    for key in released_keys(system) if unit is None else [f'{system}/{unit}' if unit else system]:
        recorded = entries.get(key)
        if not isinstance(recorded, dict):
            return ''
        try:
            now = stamps(key)
            digest = rows(system)
        except (OSError, ValueError, KeyError):
            return ''
        if recorded.get('rows') != digest or not all(recorded.get(role) == value and value for role, value in zip(ROLES, now)):
            return ''
    return running


def update(inventory, table: dict | None = None, stamps=running_stamps, running: str = __version__,
           rows=rows_digest) -> int:
    """Stamp every row of the library with its compatible version (or clear it); the number of rows changed. The caller
    saves the library."""
    changed = 0
    for game in inventory.snapshot():
        value = '' if game.status in UNVOUCHED else compatible_version(game.version, game.system, table, stamps, running,
                                                                       rows, export_unit(game.system, game.report))
        if game.compatible != value:
            game.compatible = value
            changed += 1
    return changed


def record(path: Path, version: str, consoles: dict, where: dict | None = None) -> dict:
    """The table with `version`'s stamps ({console: {role: stamp, 'rows': digest}}) added or replaced, the oldest releases dropped, and
    where each kept release's stamps were computed (`where`: {'platform', 'python'}, this release's)."""
    releases = load(path)
    releases.pop(version, None)
    releases[version] = consoles
    kept = dict(list(releases.items())[-KEEP_RELEASES:])
    previous = _document(path).get('recorded_with', {})
    places = {name: (where if name == version and where else previous.get(name) or recorded_with(name, path))
              for name in kept}
    return {'schema': SCHEMA, 'releases': kept, 'recorded_with': places}
