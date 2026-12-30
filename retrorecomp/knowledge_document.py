"""The `.rrknowledge` document (knowledge_exchange.py's first part): what a player's conversions add to the
paths already known, collected from the reports (with its cache of discoveries), written and exported, read, validated,
previewed and imported, and the paths fetched from the service merged into the imported banks. Interface module: no
game reads it."""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zlib

from . import __version__, path_profiles
from .knowledge import (FIELDS, MAX_BYTES, OBSERVATION_LIMIT, imported_path, imported_v3_path, merge_records,
                        read_side_bank, refuse_to_overwrite_side_bank, schema3_module, valid_observation_rows,
                        validate_payload, write_packed, write_side_bank)
from .knowledge_build import build_record, compact_snes, engines, qualified_reports
from .systems import profile_for_path


# Consoles whose discoveries travel. Neo Geo's are numeric offsets into the
# player's cartridge and BIOS, named by key(cartridge, BIOS) and checked by
# neogeo_knowledge.validate_record; it shares no raw gameplay observations.
SYSTEMS = path_profiles.SHARED_SYSTEMS   # the cartridge consoles of `knowledge_build` and Neo Geo

FORMAT = 'retro-recomp-knowledge'
# Version 2 adds ROM-free raw observations; version 1 files still import.
# Version 3 (1.6.0) carries the CPU-keyed paths of `path_profiles` (schema 3) in
# place of the console-keyed records of schema 1; the observations, titles and
# header are the same. Every version up to LATEST_VERSION is read; VERSION is
# what a file is written as by hand (a converter older than 1.6.0 refuses
# version 3 as "not a knowledge file"); an account upload is version 3 since 1.6.1. `read_exchange` always hands the paths back as schema 1 records.
VERSION = 2
LATEST_VERSION = 3
READ_VERSIONS = (1, 2, 3)
SUFFIX = '.rrknowledge'
TITLE_LIMIT = 160
CACHE_NAME = 'discoveries-cache.json.gz'
# Games per console in a knowledge payload (validate_payload's bound).
CONSOLE_LIMIT = 4096

# What an import leaves out is counted, never dropped silently. `import_fetched`,
# `import_knowledge` and `_import_document` return these counters under 'dropped'
# (all keys always present). Two kinds:
#   loss of valid data (a bound was hit; nothing wrong with the rows themselves):
#     record_rows_over_limit   valid rows of a record's field beyond the field's bound
#     records_over_bounds      a valid record not merged because the union would exceed a bound
#     observations_over_limit  valid observations beyond OBSERVATION_LIMIT for a game
#     games_over_limit         a game with unknown hints not added: the console already holds CONSOLE_LIMIT games
#   legitimate filtering (the data is refused, as it must be):
#     record_rows_invalid      a malformed or incoherent row of a record, left out alone
#     records_invalid          a received record that fails the checks as a whole
#     observations_invalid     a malformed observation row
#     observations_duplicate   an observation already received for the game (same kind, address, auxiliary, length)
DROPPED_KEYS = ('record_rows_over_limit', 'records_over_bounds', 'observations_over_limit', 'games_over_limit',
                'record_rows_invalid', 'records_invalid', 'observations_invalid', 'observations_duplicate')


def new_dropped() -> dict:
    """A fresh counter of what an import leaves out (see DROPPED_KEYS)."""
    return dict.fromkeys(DROPPED_KEYS, 0)


def add_dropped(total: dict, other: dict | None) -> dict:
    """`total` plus the counts of `other`, in place."""
    for name in DROPPED_KEYS:
        total[name] = total.get(name, 0) + (other or {}).get(name, 0)
    return total


def schema3_only() -> tuple:
    """The shared machines whose records are schema 3 documents only (CPS-1): in the exchange and the base a
    "record" of theirs is that document, and they travel only in version 3 files and in the base (format 3)."""
    return tuple(system for system in SYSTEMS if system in path_profiles.SCHEMA3_ONLY)


def validate_mixed_payload(payload) -> dict:
    """`validate_payload` for a payload that may also hold the records of a schema 3-only machine, as
    {"schema": 1, "consoles": {...,"cps1": {identity: schema 3 record}}}: the others are checked as always, those
    by their machine's module. ValueError otherwise."""
    if not isinstance(payload, dict) or set(payload) != {'schema', 'consoles'} or not isinstance(payload['consoles'], dict):
        raise ValueError('Invalid compilation knowledge schema.')
    only = {system for system in payload['consoles'] if system in path_profiles.SCHEMA3_ONLY}
    validate_payload({'schema': payload['schema'],
                      'consoles': {s: g for s, g in payload['consoles'].items() if s not in only}})
    for system in only:
        module = schema3_module(system)
        games = payload['consoles'][system]
        if module is None or not isinstance(games, dict) or len(games) > CONSOLE_LIMIT:
            raise ValueError('Unsupported console in knowledge file.')
        for identity, record in games.items():
            module.validate_record(record, identity)
    return payload


def split_payload(payload: dict) -> tuple[dict, dict]:
    """(the schema 1 payload, {system: {identity: record}} of the schema 3-only machines)."""
    only = {system: games for system, games in payload['consoles'].items() if system in path_profiles.SCHEMA3_ONLY}
    legacy = {system: games for system, games in payload['consoles'].items() if system not in only}
    return {**payload, 'consoles': legacy}, only


def _same_rom(system: str, first: dict, second: dict) -> bool:
    module = schema3_module(system)
    if module is not None:
        return bool(first) and bool(second) and module.same_images(first, second)
    return first.get('rom_bytes') == second.get('rom_bytes')


def _entries(system: str, record: dict) -> set:
    module = schema3_module(system)
    if module is not None:
        return module.entry_set(record)
    if system == 'ng':
        from .neogeo_knowledge import entry_set
        return entry_set(record)
    from .snes_knowledge import SPC_FIELDS, references
    if system not in FIELDS:
        return set()   # CPS-1 and X68000 have no shared knowledge (1.5.2 raised KeyError before every Standard batch)
    entries = {(name, tuple(entry)) for name in FIELDS[system] if name not in SPC_FIELDS
               for entry in record.get(name, [])}
    if system == 'snes':
        entries |= {('spc', reference) for reference in references(record)}
    return entries


def _bundled(system: str, identity: str) -> dict:
    from .knowledge import qualified_game, qualified_record
    return (qualified_game if schema3_module(system) is not None else qualified_record)(system, identity)


def unknown_hints(system: str, record: dict, *known: dict) -> int:
    """How many hints of `record` none of `known` holds for the same ROM."""
    entries = _entries(system, record)
    for other in known:
        if other and _same_rom(system, other, record):
            entries -= _entries(system, other)
    return len(entries)


def without_known(system: str, record: dict, *known: dict) -> dict | None:
    """`record` cut down to the hints none of `known` holds for the same ROM: what an account upload carries (1.6.9).
    The local base already sent the rest to the service; leaving it out keeps the uploads and the online database
    small (a few confirmations of paths of a base not purged yet are given up, by the owner's choice of 5 November
    2026: simple and light). None when nothing is left. The SPC references of the Super Nintendo and a Neo Geo record
    travel whole: their parts are bound to each other."""
    entries = _entries(system, record)
    keep = set(entries)
    for other in known:
        if other and _same_rom(system, other, record):
            keep -= _entries(system, other)
    if not keep:
        return None
    if keep == entries or system == 'ng':
        return record
    module = schema3_module(system)
    if module is not None:
        return module.rebuild(record, keep)
    from .snes_knowledge import SPC_FIELDS
    if system == 'snes' and any(name == 'spc' for name, _ in entries - keep):
        return record
    out = dict(record)
    for name in FIELDS.get(system, ()):
        if name not in SPC_FIELDS and name in record:
            out[name] = [entry for entry in record[name] if (name, tuple(entry)) in keep]
    return out


def adds_to(system: str, record: dict, known: dict) -> bool:
    """True when `record` holds a hint `known` lacks for the same compiler."""
    return unknown_hints(system, record, known) > 0


def _side_bank() -> dict:
    """{game key: record} of the schema 3 side bank ({} when absent or unreadable)."""
    try:
        return read_side_bank(imported_v3_path()) if imported_v3_path().is_file() else {}
    except (OSError, ValueError, EOFError, zlib.error):
        return {}


def _imported_bank() -> dict:
    """{system: {identity: record}} of the imported banks: the per-game store (imported_store) and the schema 3
    side bank. Every game is read: for a whole-bank use (an export, a test), never for one batch's games."""
    from . import imported_store
    bank = imported_store.whole_bank()['consoles']
    for key, record in _side_bank().items():
        system, _, identity = key.partition(':')
        bank.setdefault(system, {})[identity] = record
    return bank


def _observation_bank() -> dict:
    from . import imported_store
    return imported_store.whole_observations()


def _merge(system: str, identity: str, first: dict, second: dict):
    """Union of two records of one game; None when a Neo Geo union would
    exceed its bounds (the caller keeps what it had)."""
    module = schema3_module(system)
    if module is not None:
        try:
            return module.merged(identity, first, second)
        except (ValueError, TypeError, KeyError):
            return None
    if system != 'ng':
        return merge_records(system, first, second)
    from .neogeo_knowledge import merged_record
    try:
        return merged_record(identity, first, second)
    except (ValueError, TypeError, KeyError):
        return None


def _observation_key(row) -> tuple:
    """A shared row's identity: kind, address, auxiliary and length."""
    return tuple(row[:4])


def shareable_observations(system: str, identity: str, rom) -> tuple[list, int]:
    """This player's raw observations as ROM-free numbers: the bytes become
    their position in the player's own ROM. Code found only in RAM (built by
    the game, not copied from its ROM) has no such position and stays local.
    A record can hold more rows than one game may share (OBSERVATION_LIMIT): the
    rows are taken in the record's order, newest first, and the walk stops at
    that many rows that have a ROM position. The rest stay local, silently."""
    from .feedback import records
    data = bytes(rom.data)
    rows, ram_only, examined = [], 0, 0
    for row in records(system, identity):
        # Each row costs one search of the ROM: a record of 65,536 rows made of work-RAM code must not cost 16 times a full
        # record of 4,096, so the walk also stops after twice the sharing limit of rows looked at.
        if len(rows) >= OBSERVATION_LIMIT or examined >= 2 * OBSERVATION_LIMIT:
            break
        examined += 1
        offset = data.find(row.data)
        if offset < 0:
            ram_only += 1
            continue
        rows.append([row.kind, row.address, row.auxiliary, len(row.data), offset])
    return sorted(rows), ram_only


def _local_keys(system: str, identity: str) -> set:
    from .feedback import records
    return {(row.kind, row.address, row.auxiliary, len(row.data)) for row in records(system, identity)}


# 3 (1.5.6): counts made before held Standard for the Mega Drive, Super
# Nintendo and NES games converted deeper.
CACHE_SCHEMA = 3


def _cache_path() -> Path:
    return imported_path().with_name(CACHE_NAME)


def clear_discoveries_cache() -> bool:
    """Forget every cached count (Options › Disk space); True when there was one.
    Nothing else is touched: the next count reads every game again."""
    try:
        _cache_path().unlink()
        return True
    except FileNotFoundError:
        return False


def _read_cache() -> tuple[dict, str]:
    """(the cached games, why there are none: '' when the cache is read, 'no_cache_file', 'cache_unreadable' or
    'cache_schema')."""
    try:
        raw = gzip.decompress(_cache_path().read_bytes())
    except FileNotFoundError:
        return {}, 'no_cache_file'
    except (OSError, ValueError, EOFError):
        return {}, 'cache_unreadable'
    try:
        data = json.loads(raw) if len(raw) <= MAX_BYTES else {}
        # Schema 2 (1.5.5): no longer tied to the converter's version number, so
        # an update that changes no engine keeps every counted game. Raise
        # CACHE_SCHEMA when the way a contribution is counted changes.
        if data.get('schema') != CACHE_SCHEMA:
            return {}, 'cache_schema'
        games = data.get('games', {})
        return (games, '') if isinstance(games, dict) else ({}, 'cache_unreadable')
    except (ValueError, AttributeError):
        return {}, 'cache_unreadable'


def _load_cache() -> dict:
    return _read_cache()[0]


WATCH_PARTS = ('executable', 'report', 'fallbacks', 'feedback')   # the four stat signatures of compiled_games.watch_signature


def recount_reason(entry, signature: str, cache_why: str = '') -> str:
    """Why a game is counted again: 'no_cache_file', 'cache_unreadable', 'cache_schema' (the cache as a whole),
    'no_entry', 'no_watch' (no file signature, never cached), then the first signature part that differs: 'watch:<part>'
    (the files of the game: executable, report, fallbacks, feedback), 'engine', 'context' (the ROM folders), 'status'.
    A diagnostic: it reads nothing but the two signatures."""
    if cache_why:
        return cache_why
    if not signature:
        return 'no_watch'
    if not isinstance(entry, dict) or not isinstance(entry.get('signature'), str):
        return 'no_entry'
    old, new = entry['signature'].rsplit('|', 3), signature.rsplit('|', 3)
    if len(old) != 4 or len(new) != 4:
        return 'signature_format'
    for name, before, after in zip(('watch', 'engine', 'context', 'status'), old, new):
        if before != after:
            if name == 'watch':
                parts_before, parts_after = before.split('|'), after.split('|')
                if len(parts_before) == len(parts_after) == len(WATCH_PARTS):
                    return 'watch:' + next(part for part, x, y in zip(WATCH_PARTS, parts_before, parts_after) if x != y)
            return name
    return 'unchanged'


def recount_line(recount: dict) -> str:
    """The diagnostic line of a count (a plain line of the converter's log, not translated): the games counted
    again per reason, a few titles for the reasons that name files, and how many were kept."""
    reasons = recount.get('reasons', {})
    again = sum(reasons.values())
    text = ', '.join(f'{name} {count}' for name, count in sorted(reasons.items())) or 'none'
    samples = '; '.join(f'{name}: {", ".join(titles)}' for name, titles in sorted(recount.get('samples', {}).items()))
    return (f'Discoveries count: {again} of {again + recount.get("kept", 0)} games counted again ({text}), '
            f'{recount.get("kept", 0)} kept' + (f' [{samples}]' if samples else ''))


# Misses counted between two saves of the cache (a full count takes minutes on a large library).
CACHE_CHECKPOINT = 100


def _save_cache(fresh: dict) -> None:
    """The cache is a speed-up: a failed write never stops a count. It is packed fast (level 1, a second less than
    `write_packed`'s level 9 for a large library): it is rewritten after every batch."""
    path = _cache_path()
    raw = json.dumps({'schema': CACHE_SCHEMA, 'games': fresh}, separators=(',', ':'), sort_keys=True,
                     ensure_ascii=True).encode('ascii')
    temporary = ''
    try:
        if len(raw) > MAX_BYTES:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
        with os.fdopen(handle, 'wb') as file:
            file.write(gzip.compress(raw, compresslevel=1, mtime=0))
        os.replace(temporary, path)
    except OSError:
        pass
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _validated_payload(consoles: dict, recounted: set) -> dict:
    """`validate_mixed_payload` for the records counted again in this call. The cached ones were validated when they
    were counted (raise CACHE_SCHEMA when the rules tighten), so a count after a batch checks what the batch changed;
    the size bounds of a whole console are checked on all of them. The payload, as `validate_mixed_payload` returns it."""
    only = set(schema3_only())
    new = {system: {identity: record for identity, record in games.items() if (system, identity) in recounted}
           for system, games in consoles.items()}
    validate_mixed_payload({'schema': 1, 'consoles': {system: games for system, games in new.items() if games}})
    for system, games in consoles.items():
        if len(games) > (CONSOLE_LIMIT if system in only else path_profiles.GAMES_PER_SYSTEM):
            raise ValueError('Invalid compilation knowledge catalogue.')
    return {'schema': 1, 'consoles': consoles}


def _signature(game, engine: str, context: str) -> str:
    """When a game's contribution may have changed: its files (the
    collection's stat signature), its compiler and the ROM search folders.
    Without a file signature nothing is cached."""
    watch = getattr(game, 'watch', '')
    if not watch:
        return ''
    return '|'.join((watch, engine, context, getattr(game, 'status', '')))


def _empty_outcome() -> dict:
    return {'omitted': dict.fromkeys(('unqualified', 'ram_without_rom_source', 'missing_rom',
                                      'already_known', 'ram_only'), 0),
            'record': None, 'found': 0, 'observations': []}


def _current_engines() -> dict:
    """The compiler revision each console's records are built with. Neo Geo's
    is the emulator core and the loader together."""
    from .neogeo_build import GEOLITH_REV, LITHOGEN_REV
    found = {**engines(), 'ng': f'{GEOLITH_REV}:{LITHOGEN_REV}'}
    for system in schema3_only():
        module = schema3_module(system)
        if module is not None:
            # CPS-1: the revision of the engine that consumes its paths (`cps1_knowledge.engine`).
            found[system] = module.engine()
    return found


def _collect_neo_geo(game, report: dict | None, outcome: dict) -> None:
    """A Neo Geo game's contribution, counted in `outcome`. Its record is
    already numbers (offsets into the cartridge and the BIOS) in the player's
    library, written only from routes a fresh reference run reached, so no ROM
    is read here. It is shared only when the library's record is the one the
    qualified report was built with: same cartridge, BIOS and compiler."""
    from .neogeo_build import GEOLITH_REV, LITHOGEN_REV
    from .neogeo_knowledge import IDENTITY_FIELDS, compact_record, key, library_record
    omitted = outcome['omitted']
    try:
        cart, bios = report['prepared_cartridge']['sha256'], report['bios']['sha256']
        compiler = report['compiler']
        identity = key(cart, bios)
    except (KeyError, TypeError):
        omitted['unqualified'] += 1
        return
    record = library_record(identity)
    if (record is None or compiler.get('revision') != GEOLITH_REV or compiler.get('loader_revision') != LITHOGEN_REV
            or (record['engine'], record['loader'], record['cart'], record['bios']) != (GEOLITH_REV, LITHOGEN_REV, cart, bios)):
        omitted['unqualified'] += 1
        return
    shared = compact_record(identity, record)
    outcome['identity'] = identity
    found = unknown_hints('ng', shared, _bundled('ng', identity))
    if found:
        outcome.update(record=shared, found=found, level=str(report.get('scan_level') or 'standard'))
    else:
        omitted['already_known'] += 1
        from .compiled_games import report_level
        # The record without hints that stands for a conversion with nothing new.
        outcome['converted'] = {'engine': shared['engine'], 'rom_bytes': shared['rom_bytes'],
                                'level': report_level(report),
                                'record': {**{name: shared[name] for name in IDENTITY_FIELDS},
                                           'rom_entries': [], 'ram_refs': [], 'z80_refs': []}}


def _collect_schema3(game, report: dict | None, outcome: dict) -> None:
    """A schema 3-only machine's game (CPS-1, X68000), counted in `outcome`. Its record is already numbers (offsets into the
    images of the player's own romset or disks), made by the machine's conversion from the fresh reference runs of a
    conversion that passed, so no ROM is read here. It is shared only when the library's record is the one the qualified
    report was built with: same images, same engine revision. These machines are in the experimental tier of the base; the
    status label changes nothing here. A CPS-1 board of the experimental tier (the QSound boards of the CPS-1.5,
    `board_tier` of its report) keeps its paths local until it leaves that tier."""
    module = schema3_module(game.system)
    omitted = outcome['omitted']
    if not report or report.get('board_tier', 'supported') != 'supported':
        omitted['unqualified'] += 1
        return
    record = module.library_record(game.identity)
    made = (report.get('knowledge') or {}) if isinstance(report.get('knowledge'), dict) else {}
    if (record is None or module.record_engine(record) != module.engine()
            or made.get('record_sha256') != module.record_digest(record)):
        omitted['unqualified'] += 1
        return
    found = unknown_hints(game.system, record, _bundled(game.system, game.identity))
    if found:
        outcome.update(record=record, found=found, level=str(report.get('scan_level') or 'standard'))
    else:
        omitted['already_known'] += 1
        from .compiled_games import report_level
        # The record without paths that stands for a conversion with nothing new.
        outcome['converted'] = {'engine': module.record_engine(record), 'level': report_level(report),
                                'record': module.rebuild(record, set())}


# The name the CPS-1 tests and documents know it by.
_collect_cps1 = _collect_schema3


def collect_knowledge(games, locate=None, context: str = '', progress=None, keep_missing: bool = True) -> dict:
    """The discoveries of `games` (compiled-games entries), counted, unwritten.

    Qualified hints come from successful conversions; raw observations are
    included for games whose gameplay hints are newer than their last
    conversion (once reconverted, they are shared as qualified hints). Only
    those games need their ROM; `locate(games)` may return
    {(system, identity): path} from the converter's own ROM lookup. Each
    game's result is cached under its file signature, so a later export only
    revisits the games that changed. `progress(stage, done, total)`, when
    given, follows the slow part: 'roms' while the ROMs are looked for, then
    'games' for each game counted again (the cached ones cost nothing: no ROM is
    located or read, nothing is validated again and the cache file is not
    rewritten when no game changed). The cache is also saved every
    CACHE_CHECKPOINT games and when the count stops on an error, so a count
    that is interrupted does not start over. `keep_missing` False (`locate` looked nowhere): a game whose ROM was not
    found is not kept so.
    """
    current = _current_engines()
    (cache, cache_why), fresh, outcomes, misses, seen = _read_cache(), {}, {}, [], set()
    reasons, samples, kept = {}, {}, 0
    counted = set()   # the games counted again in this call: the only records still to validate
    for game in games:
        key = (game.system, game.identity)
        if game.system not in SYSTEMS or key in seen:
            continue
        seen.add(key)
        signature = _signature(game, current[game.system], context)
        entry = cache.get(f'{game.system}:{game.identity}')
        if signature and isinstance(entry, dict) and entry.get('signature') == signature:
            outcomes[key] = (game, entry['outcome'])
            fresh[f'{game.system}:{game.identity}'] = entry
            kept += 1
        else:
            misses.append((game, signature))
            reason = recount_reason(entry, signature, cache_why)
            reasons[reason] = reasons.get(reason, 0) + 1
            if len(samples.setdefault(reason, [])) < 3 and reason not in ('no_cache_file', 'cache_unreadable', 'cache_schema'):
                samples[reason].append(str(game.title)[:40])
    qualified = qualified_reports([game.report for game, _ in misses if game.report])
    wanted = [game for game, _ in misses if game.system != 'ng' and schema3_module(game.system) is None
              and ((game.system, game.identity) in qualified or getattr(game, 'status', '') == 'new_hints')]
    if progress and wanted and locate:
        progress('roms', 0, len(wanted))
    sources = locate(wanted) if locate and wanted else {}
    try:
        for done, (game, signature) in enumerate(misses):
            if progress:
                progress('games', done, len(misses))
            key = (game.system, game.identity)
            outcome = _empty_outcome()
            raw = getattr(game, 'status', '') == 'new_hints'
            if game.system == 'ng':
                _collect_neo_geo(game, qualified.get(key), outcome)
            elif schema3_module(game.system) is not None:
                _collect_schema3(game, qualified.get(key), outcome)
            elif key not in qualified and not raw:
                outcome['omitted']['unqualified'] += 1
            else:
                path = sources.get(key) or (Path(game.source) if game.source else None)
                try:
                    # Same reader as the ROM lookup, ZIPs included.
                    rom = profile_for_path(path, game.system).read_rom(path) if path and path.is_file() else None
                except (OSError, ValueError, RuntimeError):
                    rom = None
                if rom is None or rom.sha256 != game.identity:
                    outcome['omitted']['missing_rom'] += 1
                else:
                    if key in qualified:
                        record = build_record(rom, game.system, qualified[key], current[game.system], outcome['omitted'])
                        if record is not None:
                            if game.system == 'snes':
                                compact_snes(record)
                            found = unknown_hints(game.system, record, _bundled(game.system, game.identity))
                            if found:
                                from .compiled_games import report_level
                                outcome.update(record=record, found=found, level=report_level(qualified[key]))
                            else:
                                outcome['omitted']['already_known'] += 1
                                # Converted with nothing new: enough for an account upload to
                                # say so (online.pending; a record without hints), never exported.
                                # Its level: the deepest discovery completed (a quick check counts as standard).
                                from .compiled_games import report_level
                                outcome['converted'] = {'engine': record['engine'], 'rom_bytes': record['rom_bytes'],
                                                        'level': report_level(qualified[key])}
                    else:
                        outcome['omitted']['unqualified'] += 1
                    if raw:
                        rows, ram_only = shareable_observations(game.system, game.identity, rom)
                        outcome['observations'] = rows
                        outcome['omitted']['ram_only'] += ram_only
            outcomes[key] = (game, outcome)
            counted.add(key)
            if signature and (keep_missing or not outcome['omitted']['missing_rom']):
                fresh[f'{game.system}:{game.identity}'] = {'signature': signature, 'outcome': outcome}
            if (done + 1) % CACHE_CHECKPOINT == 0:
                _save_cache(fresh)
    finally:
        if misses or set(fresh) != set(cache):
            _save_cache(fresh)
    consoles, observations, titles, levels, discoveries, converted = {}, {}, {}, {}, 0, {}
    schema3_found = {}   # the discoveries counted for the games only a version 3 file carries (CPS-1)
    recounted = set()   # (console, identity as the payload names it) of the records made in this call
    omitted = _empty_outcome()['omitted']
    for (system, identity), (game, outcome) in outcomes.items():
        was_counted = (system, identity) in counted
        identity = outcome.get('identity', identity)   # Neo Geo: key(cartridge, BIOS), not the file's hash
        for name, value in outcome['omitted'].items():
            omitted[name] = omitted.get(name, 0) + value
        if outcome['record']:
            consoles.setdefault(system, {})[identity] = outcome['record']
            if was_counted:
                recounted.add((system, identity))
            discoveries += outcome['found']
            if schema3_module(system) is not None:
                schema3_found.setdefault(system, {})[identity] = outcome['found']
            # The scan level of the qualified conversion; the online board
            # rewards longer scans. Never written into the shared file.
            levels.setdefault(system, {})[identity] = outcome.get('level', 'standard')
        if outcome['observations']:
            observations.setdefault(system, {})[identity] = outcome['observations']
            discoveries += len(outcome['observations'])
        if outcome['record'] or outcome['observations']:
            titles.setdefault(system, {})[identity] = str(game.title)[:TITLE_LIMIT]
        if outcome.get('converted'):
            converted.setdefault(system, {})[identity] = {**outcome['converted'], 'title': str(game.title)[:TITLE_LIMIT]}
    sharing = {system: len(names) for system, names in sorted(titles.items())}
    return {'games': sum(sharing.values()), 'consoles': sharing,
            'discoveries': discoveries, 'omitted': omitted,
            'observations': observations, 'observation_count': sum(
                len(rows) for games in observations.values() for rows in games.values()),
            'payload': _validated_payload(consoles, recounted), 'titles': titles,
            'levels': levels, 'converted': converted, 'schema3_only_found': schema3_found,
            'recount': {'reasons': reasons, 'samples': {k: v for k, v in samples.items() if v}, 'kept': kept}}


def paths_to_v3(payload: dict) -> dict:
    """A schema 1 payload ({"schema": 1, "consoles"}) as the CPU-keyed schema 3
    one ({"schema": 3, "games"}), checked by `path_profiles.validate_games`.
    ValueError when a record has no valid schema 3 form. The records of a schema 3-only machine (CPS-1) are
    schema 3 documents already and go in as they are."""
    legacy, only = split_payload(validate_mixed_payload(payload))
    document = path_profiles.bank_to_v3(legacy)
    for games in only.values():
        document['games'].update({record['game']: record for record in games.values()})
    return path_profiles.validate_games(document)


def paths_from_v3(knowledge, unreadable: list | None = None) -> dict:
    """The down-projection: a schema 3 payload as the schema 1 payload that every
    reader of the games' paths (banks, `merge_records`, the builder) works on.
    Both validators must accept it: schema 3's own, then schema 1's (Neo Geo's
    included), so nothing reaches the rest of the converter that an older
    converter would have refused. ValueError otherwise. A game of a schema 3-only
    machine whose record is of a format this converter does not know is left out
    alone (its key goes to `unreadable`): CPS-1's record format may move while the
    machine is developed, and a file from a newer converter stays readable."""
    document = path_profiles.validate_games(knowledge)
    # A machine taken out of the sharing (path_profiles.WITHDRAWN): its games are left out, one by one.
    gone = [key for key in document['games'] if key.split(':', 1)[0] in path_profiles.WITHDRAWN]
    if gone:
        if unreadable is None:
            raise ValueError('Unsupported console in knowledge file.')
        unreadable.extend(gone)
        document = {**document, 'games': {k: g for k, g in document['games'].items() if k not in gone}}
    only = {key: game for key, game in document['games'].items() if key.split(':', 1)[0] in path_profiles.SCHEMA3_ONLY}
    legacy = {'schema': document['schema'], 'games': {k: g for k, g in document['games'].items() if k not in only}}
    payload = validate_payload(path_profiles.bank_to_legacy(legacy, validate=False))
    for key, game in only.items():
        system, _, identity = key.partition(':')
        module = schema3_module(system)
        if module is None:
            raise ValueError('Unsupported console in knowledge file.')
        try:
            payload['consoles'].setdefault(system, {})[identity] = module.validate_record(game, identity)
        except path_profiles.UnknownFormat:
            if unreadable is None:
                raise
            unreadable.append(key)
    return payload


def without_schema3_only(collected: dict) -> dict:
    """`collected` without the games of the schema 3-only machines (what a version 2 file can carry)."""
    legacy, only = split_payload(collected['payload'])
    if not only:
        return collected
    drop = {(system, identity) for system, games in only.items() for identity in games}
    keep = lambda values: {system: {i: v for i, v in games.items() if (system, i) not in drop}
                           for system, games in values.items()}
    titles = {s: g for s, g in keep(collected['titles']).items() if g}
    sharing = {system: len(names) for system, names in sorted(titles.items())}
    return {**collected, 'payload': legacy, 'titles': titles, 'games': sum(sharing.values()), 'consoles': sharing,
            'discoveries': max(0, collected['discoveries'] - sum(
                collected.get('schema3_only_found', {}).get(system, {}).get(identity, 0) for system, identity in drop)),
            'schema3_only_found': {},
            'observations': {s: g for s, g in keep(collected.get('observations', {})).items() if g},
            'levels': {s: g for s, g in keep(collected.get('levels', {})).items() if g},
            'converted': {s: g for s, g in keep(collected.get('converted', {})).items() if g},
            'schema3_only_left_out': sum(len(games) for games in only.values())}


def write_knowledge(collected: dict, destination: Path, channel: str | None = 'file',
                    version: int | None = None, fallback: bool = True) -> dict:
    """Write what `collect_knowledge` found to one shared file. With no
    `channel`, nothing is marked as shared: an upload marks it once accepted.
    `version` 3 writes the paths in schema 3; when a record has no valid schema
    3 form the file is written as version 2 (`fallback`) or ValueError is
    raised. `None` is version 2, which every converter reads: a game only
    version 3 can carry (CPS-1) is left out of it (the answer's
    `schema3_only_left_out` counts them), is not marked as shared, and travels
    by the online account, which sends version 3 when the service reads it. The
    answer's `version` is the one written."""
    if version not in (None, 2, 3):
        raise ValueError('Knowledge files are written as version 2 or 3.')
    if version is None:
        version = VERSION
    knowledge = collected['payload']
    if version == 3:
        try:
            knowledge = paths_to_v3(knowledge)
        except ValueError:
            if not fallback:
                raise
            version = 2
    if version == 2:
        collected = without_schema3_only(collected)
        knowledge = collected['payload']
    document = {'format': FORMAT, 'version': version, 'converter': __version__,
                'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                'titles': collected['titles'], 'knowledge': knowledge,
                'observations': collected.get('observations', {})}
    packed = write_packed(Path(destination), document)
    if channel:
        mark_shared(channel, collected)
    return {**{key: collected[key] for key in ('games', 'consoles', 'discoveries', 'omitted')},
            'observation_count': collected.get('observation_count', 0), 'bytes': len(packed), 'version': version,
            'schema3_only_left_out': collected.get('schema3_only_left_out', 0)}


def game_document(system: str, identity: str, record: dict | None, observations=(), title: str = '') -> dict:
    """The version 3 document of one game alone, in memory: what `write_knowledge` would write for it, nothing marked
    as shared and no file. `record` is its schema 1 record (or the schema 3 document of a schema 3-only machine), None
    when the game has rows only. Checked by `validate_exchange` before it is returned, so ValueError when a record or
    a row would be refused on import. The multiplayer recipe carries its paths this way (`netplay_recipe`)."""
    consoles = {system: {identity: record}} if record else {}
    rows = sorted(list(row) for row in observations)
    named = bool(title) and (bool(record) or bool(rows))
    document = {'format': FORMAT, 'version': LATEST_VERSION, 'converter': __version__,
                'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                'titles': {system: {identity: str(title)[:TITLE_LIMIT]}} if named else {},
                'knowledge': paths_to_v3(validate_mixed_payload({'schema': 1, 'consoles': consoles})),
                'observations': {system: {identity: rows}} if rows else {}}
    # The answer is the document as written; the check works on a copy (it replaces the paths by their projection).
    validate_exchange(json.loads(json.dumps(document)))
    return document


def export_knowledge(games, destination: Path, locate=None, context: str = '', version: int | None = None) -> dict:
    """Collect then write the discoveries of `games` to one file."""
    return write_knowledge(collect_knowledge(games, locate, context), destination, version=version)


def _shared_path() -> Path:
    return imported_path().with_name('shared.json')


def _contributions(collected: dict) -> dict:
    """One digest per game and kind of discovery, to tell what is new."""
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    result = {}
    for system, records in collected['payload'].get('consoles', {}).items():
        for identity, record in records.items():
            result.setdefault(f'{system}:{identity}', {})['hints'] = digest(record)
    for system, games in collected.get('observations', {}).items():
        for identity, rows in games.items():
            result.setdefault(f'{system}:{identity}', {})['observations'] = digest(rows)
    return result


def pending_since_shared(channel: str, collected: dict) -> list:
    """Games whose discoveries changed since they were last shared on
    `channel` ('file' for exports; a future account upload sends only these)."""
    try:
        shared = json.loads(_shared_path().read_text(encoding='utf-8')).get(channel, {})
    except (OSError, ValueError, AttributeError):
        shared = {}
    return sorted(key for key, parts in _contributions(collected).items()
                  if any(shared.get(key, {}).get(kind) != value for kind, value in parts.items()))


def forget_shared(channel: str, keys) -> None:
    """Forget that the games `keys` ('system:identity') were shared on
    `channel`: their next send or export carries them again."""
    path = _shared_path()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return
    entries = data.get(channel) if isinstance(data, dict) else None
    if not isinstance(entries, dict) or not any(key in entries for key in keys):
        return
    for key in keys:
        entries.pop(key, None)
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + '\n', encoding='utf-8')


def mark_shared(channel: str, collected: dict) -> None:
    path = _shared_path()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    entries = data.setdefault(channel, {})
    for key, parts in _contributions(collected).items():
        entries.setdefault(key, {}).update(parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + '\n', encoding='utf-8')


def read_exchange(path: Path) -> dict:
    """Validate a shared file: header, titles, the numeric knowledge and the
    ROM-free observations (version 2). A version 3 file holds its paths in
    schema 3; `document['knowledge']` is then their schema 1 projection, like
    any other version's, and `document['version']` still says 3."""
    with gzip.open(path, 'rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Knowledge file exceeds its size limit.')
    return validate_exchange(json.loads(raw))


def validate_exchange(document) -> dict:
    """`read_exchange` for a document already in memory (a shared file's content, or the paths a multiplayer recipe
    carries: `netplay_recipe`): the same checks, the same answer."""
    if (not isinstance(document, dict) or document.get('format') != FORMAT
            or type(document.get('version')) is not int or document['version'] not in READ_VERSIONS
            or not set(document) <= {'format', 'version', 'converter', 'created_utc', 'titles',
                                     'knowledge', 'observations'}
            or (document.get('version') == 1 and 'observations' in document)):
        raise ValueError('Not a Retro-Recomp knowledge file.')
    unreadable = []
    if document['version'] == 3:
        payload = document['knowledge'] = paths_from_v3(document.get('knowledge'), unreadable)
    else:
        payload = validate_payload(document.get('knowledge'))
    if not set(payload['consoles']) <= set(SYSTEMS):
        raise ValueError('Unsupported console in knowledge file.')
    observations = document.setdefault('observations', {})
    if not isinstance(observations, dict) or not set(observations) <= set(SYSTEMS):
        raise ValueError('Unsupported console in knowledge file.')
    for system, games in observations.items():
        if not isinstance(games, dict):
            raise ValueError('Invalid shared observations.')
        for identity, rows in games.items():
            if not isinstance(identity, str) or len(identity) != 64 or set(identity) - set('0123456789abcdef'):
                raise ValueError('Invalid shared observations.')
            if system == 'ng' and rows:
                raise ValueError('Neo Geo shares no raw observations.')
            if system in path_profiles.SCHEMA3_ONLY and rows:
                raise ValueError('This machine shares no raw observations.')
            games[identity] = valid_observation_rows(system, rows)
    titles = document.get('titles', {})
    if unreadable and isinstance(titles, dict):
        titles = document['titles'] = {system: ({i: t for i, t in names.items() if f'{system}:{i}' not in unreadable}
                                                if isinstance(names, dict) else names) for system, names in titles.items()}
    document['unreadable_games'] = sorted(unreadable)
    if not isinstance(titles, dict) or any(
            not isinstance(names, dict) or any(
                (identity not in payload['consoles'].get(system, {})
                 and identity not in observations.get(system, {}))
                or not isinstance(title, str) or len(title) > TITLE_LIMIT or not title.isprintable()
                for identity, title in names.items())
            for system, names in titles.items()):
        raise ValueError('Invalid titles in knowledge file.')
    for name in ('converter', 'created_utc'):
        value = document.get(name, '')
        if not isinstance(value, str) or len(value) > 64:
            raise ValueError('Invalid knowledge file header.')
    return document


PATH_LIMIT = 4096


def _path_key(value) -> str:
    return hashlib.sha256(json.dumps(value, separators=(',', ':')).encode()).hexdigest()[:16]


def discovery_paths(document: dict) -> dict:
    """The discoveries of a validated shared file, as short stable keys per
    game, for the online leaderboard: hints the base's qualified paths lack and
    raw observations (by kind, address, auxiliary and length). `known` tells
    whether the qualified paths already had this ROM. At most PATH_LIMIT
    keys of each kind per game (the smallest ones), so a game converted for
    the first time cannot flood the board."""
    games = {}
    for system, records in document['knowledge']['consoles'].items():
        for identity, record in records.items():
            bundled = _bundled(system, identity)
            known = _entries(system, bundled) if bundled and _same_rom(system, bundled, record) else set()
            # An entry is a tuple of numbers on most machines, a single number on some (a Game Boy Advance root):
            # 1.9.0 raised « 'int' object is not iterable » here and held every automatic send.
            keys = sorted({_path_key([name, list(entry) if isinstance(entry, (tuple, list)) else entry])
                           for name, entry in _entries(system, record) - known})
            games[(system, identity)] = {'known': bool(bundled), 'hints': keys[:PATH_LIMIT], 'observations': []}
    for system, rows_by_game in document['observations'].items():
        for identity, rows in rows_by_game.items():
            game = games.setdefault((system, identity), {'known': bool(_bundled(system, identity)), 'hints': [],
                                                         'observations': []})
            game['observations'] = sorted({_path_key(['obs', *row[:4]]) for row in rows})[:PATH_LIMIT]
    return games


def _unknown_observations(system: str, identity: str, rows, imported) -> list:
    known = _local_keys(system, identity) | {_observation_key(row) for row in imported}
    return [row for row in rows if _observation_key(row) not in known]


def preview_import(path: Path) -> dict:
    """Check a shared file before importing it: how many of its hints and
    observations are unknown here (neither bundled, local nor already
    imported), whatever compiler revision found them."""
    document = read_exchange(Path(path))
    side = _side_bank()
    found = {}
    for system, records in document['knowledge']['consoles'].items():
        for identity, record in records.items():
            count = unknown_hints(system, record, _bundled(system, identity), _stored(system, identity, side)[0])
            if count:
                found[(system, identity)] = found.get((system, identity), 0) + count
    for system, games in document['observations'].items():
        for identity, rows in games.items():
            count = len(_unknown_observations(system, identity, rows, _stored(system, identity, side)[1]))
            if count:
                found[(system, identity)] = found.get((system, identity), 0) + count
    consoles = {}
    for system, _ in found:
        consoles[system] = consoles.get(system, 0) + 1
    return {'games': len(found), 'discoveries': sum(found.values()), 'consoles': consoles,
            'converter': document.get('converter', '')}


def import_knowledge(path: Path) -> dict:
    """Add a shared file to the imported banks; nothing is ever removed.

    Records of every compiler revision are kept and merged: hints only guide
    discovery, and each conversion still validates the native code. Raw
    observations join their own ROM-free bank.
    """
    return _import_document(read_exchange(Path(path)))


def import_document(document) -> dict:
    """`import_knowledge` for a document already in memory, checked first by `validate_exchange` (the paths of a
    multiplayer recipe, imported into the recipe's own banks: `knowledge.recipe_directory`)."""
    return _import_document(validate_exchange(document))


def _valid_record(system: str, identity: str, record) -> dict | None:
    """One cartridge record checked like a shared file's, or None."""
    module = schema3_module(system)
    if module is not None:
        try:
            return module.validate_record(record, identity)
        except (ValueError, TypeError, KeyError, AttributeError):
            return None
    try:
        return validate_payload({'schema': 1, 'consoles': {system: {identity: record}}})['consoles'][system][identity]
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def _salvaged_record(system: str, identity: str, record, dropped: dict | None = None) -> dict | None:
    """A received record without its rows that fail the checks: one malformed
    or incoherent row is left out alone, never the record's other paths.
    With `dropped` (see DROPPED_KEYS), the rows left out are counted in it, but
    only when a record comes back: a rejected record is the caller's to count.
    The Neo Geo and the schema 3 machines salvage in their own modules and
    count nothing here."""
    if schema3_module(system) is not None:
        return _valid_record(system, identity, record)
    if system == 'ng':
        from .neogeo_knowledge import salvaged_record
        return salvaged_record(identity, record)
    clean = _valid_record(system, identity, record)
    if clean is not None or not isinstance(record, dict):
        return clean
    base = {name: record[name] for name in ('engine', 'rom_bytes') if name in record}
    if _valid_record(system, identity, base) is None:
        return None
    salvaged, lost = dict(base), new_dropped()
    for name, (_, limit) in FIELDS[system].items():
        rows = record.get(name)
        if isinstance(rows, list):
            kept = [row for row in rows if _valid_record(system, identity, {**base, name: [row]}) is not None]
            # A row failing its checks is filtering; a valid row past the field's bound is a loss.
            lost['record_rows_invalid'] += len(rows) - len(kept)
            lost['record_rows_over_limit'] += max(0, len(kept) - limit)
            if kept:
                salvaged[name] = kept[:limit]
    result = _valid_record(system, identity, salvaged)
    if result is not None and dropped is not None:
        add_dropped(dropped, lost)
    return result


def salvaged_record(system: str, identity: str, record) -> dict | None:
    """`record` as the banks would keep it (its malformed rows left out), or None."""
    return _salvaged_record(system, identity, record)


def import_fetched(roms: dict, progress=None) -> dict:
    """Add what the shared base served before a batch (`online.fetch_knowledge`:
    {'system:sha256': {'records': [...], 'observations': [...]}}) to the
    imported banks, exactly like an imported file. Each record and row is
    checked like a shared file's; an invalid row is skipped, not its record,
    and an invalid record not the ROM.
    `accepted` counts, per ROM, the valid records and distinct rows received;
    `dropped` counts, for the whole call, what was left out (DROPPED_KEYS):
    the valid rows lost to a bound and the invalid or duplicate rows refused.
    `progress(stage, done, total)` hears ('import', ROMs checked, ROMs), then
    _import_document's ('merge', ...) and ('save', 0, 0).
    The ROMs are taken in the order of `roms` (the batch's) while the banks stay
    within MAX_BYTES (_import_document `order`): `deferred` names those left out,
    in order, and `accepted` leaves them out. Each ROM's received rows are
    dropped from `roms` once checked (its 'records' and 'observations' become
    empty lists), so the raw answer and the checked records are not held
    together (1 December 2026: 1,300 SNES ROMs reached 5 GB)."""
    consoles, observations, accepted, dropped, order = {}, {}, {}, new_dropped(), []
    for done, (key, value) in enumerate(roms.items()):
        if progress is not None:
            progress('import', done, len(roms))
        system, _, identity = key.partition(':') if isinstance(key, str) else ('', '', '')
        if system not in SYSTEMS or len(identity) != 64 or set(identity) - set('0123456789abcdef') \
                or not isinstance(value, dict):
            continue
        record, count = None, 0
        for raw in value.get('records') if isinstance(value.get('records'), list) else ():
            candidate = _salvaged_record(system, identity, raw, dropped)
            if candidate is None:
                dropped['records_invalid'] += 1   # filtering: a record that fails the checks as a whole
                continue
            count += 1
            merged = _merge(system, identity, record, candidate) if record else candidate
            if system == 'snes' and merged is not candidate:
                compact_snes(merged)
            # Merging never pushes a record past the bank's own limits.
            if merged is candidate:
                record = merged
            else:
                fitting = _valid_record(system, identity, merged) if merged is not None else None
                if fitting is None:
                    dropped['records_over_bounds'] += 1   # loss: the candidate's valid paths are not kept
                else:
                    record = fitting
        rows, seen = [], set()
        # Neo Geo and the schema 3 machines share no raw observations: whatever arrives for them is
        # not part of the exchange by design, so it is not counted as lost.
        for row in (value.get('observations') if isinstance(value.get('observations'), list)
                    and system != 'ng' and system not in path_profiles.SCHEMA3_ONLY else ()):
            try:
                clean = valid_observation_rows(system, [row])[0]
            except (ValueError, TypeError, KeyError):
                dropped['observations_invalid'] += 1   # filtering: a malformed row
                continue
            if _observation_key(clean) in seen:
                dropped['observations_duplicate'] += 1   # filtering: the same observation twice
            elif len(rows) >= OBSERVATION_LIMIT:
                dropped['observations_over_limit'] += 1   # loss: a valid row past the bank's bound
            else:
                seen.add(_observation_key(clean))
                rows.append(clean)
        value['records'], value['observations'] = [], []      # the raw rows: checked, no longer needed
        if record:
            consoles.setdefault(system, {})[identity] = record
        if rows:
            observations.setdefault(system, {})[identity] = rows
        accepted[key] = {'records': count, 'observations': len(rows)}
        order.append((system, identity))
    if progress is not None:
        progress('import', len(roms), len(roms))
    outcome = (_import_document({'knowledge': {'schema': 1, 'consoles': consoles}, 'observations': observations,
                                 'titles': {}, 'converter': ''}, progress, order)
               if consoles or observations else {'games': 0, 'consoles': {}, 'converter': '',
                                                  'new': 0, 'enriched': 0, 'unchanged': 0, 'deferred': []})
    deferred = [f'{system}:{identity}' for system, identity in outcome.get('deferred', ())]
    for key in deferred:
        accepted.pop(key, None)
    return {**outcome, 'accepted': accepted, 'deferred': deferred,
            'dropped': add_dropped(dropped, outcome.get('dropped'))}


def _stored(system: str, identity: str, side: dict) -> tuple[dict, list]:
    """(record, rows) imported for one game, as the writers see them (set-aside games included): the store's for a
    schema 1 machine, the side bank's record for a schema 3 one."""
    if system in path_profiles.SCHEMA3_ONLY:
        return side.get(f'{system}:{identity}', {}), []
    from . import imported_store
    return imported_store.read_game(system, identity)


def merge_into(system: str, identity: str, record, rows) -> tuple[dict | None, list | None]:
    """A game of a former bank file joined to what the store holds for it (imported_store.migrate): the store's
    record merged with the file's, as an import merges (a union past a field's bound keeps the store's), and the
    store's rows followed by the file's that it lacks. With nothing stored, the file's own record and rows."""
    from . import imported_store
    known, current = imported_store.read_game(system, identity)
    if record and known:
        merged = _merge(system, identity, known, record)
        if merged is not None and system == 'snes':
            compact_snes(merged)
        record = (_valid_record(system, identity, merged) if merged is not None else None) or known
    else:
        record = record or known or None
    if rows and current:
        rows = (current + [row for row in rows if row not in current])[:OBSERVATION_LIMIT]
    else:
        rows = rows or current or None
    return record, rows


def _import_document(document: dict, progress=None, order=None) -> dict:
    """The additive merge behind `import_knowledge` and `import_fetched`; `progress` hears ('merge', games merged,
    games), then ('save', 0, 0) before the index and the side bank are written.
    Each game is merged with what the store holds for it and written alone (imported_store): the other games are
    neither read nor written (1 December 2026: the former whole-bank files held over a gigabyte for 1,300 SNES
    cartridges and refused everything past `MAX_BYTES`). The schema 3 machines' records go to the side bank, as
    before. With `order` (import_fetched: the batch's games as (system, identity)) the games are taken in that
    order while the store stays within its bound (imported_store.STORE_LIMIT): the first that would pass it and
    every game after it are left out, named in 'deferred'. Without it a file the player imports is taken whole."""
    from . import imported_store
    target = imported_path()
    imported_store.ensure()
    index = imported_store.load_index()
    side_path = imported_v3_path()
    records = document['knowledge']['consoles']
    if any(system in path_profiles.SCHEMA3_ONLY for system in records):
        refuse_to_overwrite_side_bank(side_path)
    side = _side_bank()
    side_changed = False
    outcome, dropped = {}, new_dropped()
    rank = None if order is None else {game: number for number, game in reversed(list(enumerate(order)))}
    left = None if order is None else imported_store.STORE_LIMIT - imported_store.used(index)
    cut = None                                      # the rank of the first game left out
    games_in = {}
    for system, values in records.items():
        for identity, record in values.items():
            games_in.setdefault((system, identity), [None, None])[0] = record
    for system, values in document['observations'].items():
        for identity, rows in values.items():
            games_in.setdefault((system, identity), [None, None])[1] = rows
    flat = list(games_in)
    if rank is not None:
        flat.sort(key=lambda game: rank.get(game, len(rank)))
    counts = {}

    def console_games(system):
        if system not in counts:
            counts[system] = (sum(key.split(':', 1)[0] == system for key in side) if system in path_profiles.SCHEMA3_ONLY
                              else imported_store.games(index, system))
        return counts[system]

    for merged_count, (system, identity) in enumerate(flat):
        if progress is not None:
            progress('merge', merged_count, len(flat))
        if cut is not None:
            continue
        record, rows = games_in[(system, identity)]
        known, current = _stored(system, identity, side)
        stored_record, stored_rows, decided = known, current, {}
        if record is not None:
            existed = bool(known) or bool(current)
            # The bank keeps the bundled catalogue's bound of games per console.
            full = not known and console_games(system) >= CONSOLE_LIMIT
            unknown = unknown_hints(system, record, _bundled(system, identity), known)
            if full or not unknown:
                if full and unknown:
                    dropped['games_over_limit'] += 1   # loss: a game with new hints the bank has no room for
                decided.setdefault('state', 'unchanged')   # nothing new here: filtering
            else:
                new_record = record
                if known:
                    merged = _merge(system, identity, known, record)
                    if system == 'snes':
                        compact_snes(merged)
                    new_record = _valid_record(system, identity, merged)
                if new_record is None:
                    # The union would exceed a field's bound: keep what is there.
                    dropped['records_over_bounds'] += 1
                    decided.setdefault('state', 'unchanged')
                else:
                    stored_record = new_record
                    decided['state'] = 'enriched' if existed else 'new'
        if rows is not None and system not in path_profiles.SCHEMA3_ONLY:
            existed = bool(current) or bool(stored_record) or 'state' in decided
            added = _unknown_observations(system, identity, rows, current)
            if not added:
                decided.setdefault('state', 'unchanged')
            else:
                # The bank keeps OBSERVATION_LIMIT rows per game: the valid rows past it are a loss, counted.
                lost = max(0, len(current) + len(added) - OBSERVATION_LIMIT)
                stored_rows = valid_observation_rows(system, (current + added)[:OBSERVATION_LIMIT])
                dropped['observations_over_limit'] += lost
                if decided.get('state') not in ('new', 'enriched'):
                    decided['state'] = 'enriched' if existed else 'new'
        if decided.get('state') in ('new', 'enriched'):
            if system in path_profiles.SCHEMA3_ONLY:
                if not known:
                    counts[system] = console_games(system) + 1
                side[f'{system}:{identity}'] = stored_record
                side_changed = True
            else:
                key = f'{system}:{identity}'
                if left is not None:
                    size = imported_store.packed_length({'format': imported_store.FORMAT, **(
                        {'record': stored_record} if stored_record else {}), **(
                        {'observations': stored_rows} if stored_rows else {})})
                    grown = size - index['games'].get(key, 0)
                    if grown > left:
                        cut = rank.get((system, identity), len(rank))   # the store is full from this game on
                        continue
                    left -= grown
                if not known:
                    counts[system] = console_games(system) + 1
                imported_store.write_game(system, identity, stored_record, stored_rows, index, checked=True)
        if 'state' in decided:
            outcome[(system, identity)] = decided['state']
    deferred = [] if cut is None else [game for game in dict.fromkeys(order) if rank.get(game, len(rank)) >= cut]
    for game in deferred:
        outcome.pop(game, None)
    if progress is not None:
        progress('save', 0, 0)
    imported_store.save_index(index)
    if side_changed:
        write_side_bank(side_path, side)
    titles_path = target.with_name('imported-titles.json')
    try:
        names = json.loads(titles_path.read_text(encoding='utf-8'))
        names = names if isinstance(names, dict) else {}
    except (OSError, ValueError):
        names = {}
    for system, values in document.get('titles', {}).items():
        previous = names.get(system) if isinstance(names.get(system), dict) else {}
        names[system] = {**previous, **values}
    titles_path.write_text(json.dumps(names, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    counts = {name: sum(value == name for value in outcome.values()) for name in ('new', 'enriched', 'unchanged')}
    consoles = {}
    for system, _ in outcome:
        consoles[system] = consoles.get(system, 0) + 1
    return {'games': len(outcome), 'consoles': dict(sorted(consoles.items())),
            'converter': document.get('converter', ''), **counts, 'dropped': dropped, 'deferred': deferred}


def report_game_key(report) -> tuple[str | None, bool]:
    """(the identity the shared base knows a Neo Geo conversion by, whether it
    set imported hints aside) from the conversion's report. The batch names a
    Neo Geo cartridge by its file's hash, the base by cartridge and BIOS
    together, which only the report holds."""
    from .neogeo_knowledge import key
    try:
        data = json.loads(Path(report).read_text(encoding='utf-8'))
        identity = key(data['prepared_cartridge']['sha256'], data['bios']['sha256'])
        rejected = bool((data.get('knowledge') or {}).get('imported_hints_rejected'))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, False
    return identity, rejected
