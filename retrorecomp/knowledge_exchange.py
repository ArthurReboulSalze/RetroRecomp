"""Share compilation discoveries as one ROM-free file.

An export holds, for each exact ROM identity, the numeric hints that the
user's own successful conversions added to the base's qualified paths, and the raw
gameplay observations not yet turned into hints by a conversion, as positions
in the ROM: no ROM byte, path, image or code. An import validates the file like the qualified
bank and adds it to a separate imported bank; every later conversion still
checks native code against the reference CPU, so a wrong hint costs at most
a fallback, never a different game. Paths fetched from the shared base before
a batch (`import_fetched`) join the same banks under the same checks.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile
import zlib

from . import __version__, kept_base, path_profiles
from .knowledge import (ASSETS, FIELDS, MAX_BYTES, OBSERVATION_LIMIT, RESOURCE, imported_observations_path,
                        imported_path, imported_v3_path, load, merge_records, qualified_v3_path, read, read_observations,
                        read_side_bank, refuse_to_drop_games, refuse_to_overwrite_side_bank, schema3_module, valid_observation_rows,
                        validate_payload, write_packed, write_side_bank)
from .knowledge_build import SYSTEMS as CARTRIDGE_SYSTEMS, build_record, compact_snes, engines, qualified_reports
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


def collect_knowledge(games, locate=None, context: str = '', progress=None) -> dict:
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
    that is interrupted does not start over.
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
            if signature:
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


# --- The shared base's game entries (online.sync_base) ------------------------
#
# An entry is one game as the base holds it, named by the SHA-256 of its
# canonical text: {"format": 2, "system", "identity", "qualified": [{"engine",
# "level", "by", "record"}], "parts": [{"source", "level", "record" | null,
# "observations"}]}. `qualified` holds the paths a successful conversion of
# another player (or a campaign of the maintainer) reached and validated, one
# element per engine revision; `parts` the paths still waiting, one per upload,
# so a revocation or a local rejection can target a part, not the whole game.
# Format 1 (parts only) is still read.
#
# Format 3 (1.6.0, the second line of the base) has the same shape with the
# CPU-keyed records of `path_profiles` (schema 3) in `record`, and `cores` in
# place of `engine`: the engine identity of the whole record, the very string
# The base holds one format since 1.6.1, 3 (the paths in schema 3, `cores` for
# the engines of a game's qualified element). `base_entry` hands an entry back in
# the shape the rest of the converter works on (`engine`, schema 1 records), so
# that nothing after it (the qualified bank, the imported banks, the claims)
# knows the schema of the base. Entries and indexes of format 1 and 2, which
# converters before 1.6.0 read, are not read any more.

BASE_FORMAT = 3
BASE_PARTS_LIMIT = 4096
QUALIFIED_BY = ('maintainer', 'players')
ENGINE_LIMIT = 128


def canonical_bytes(value) -> bytes:
    """The canonical text of a JSON value, which the service hashes and signs."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def record_engine(system: str, record) -> str:
    """The engine revision a record was built with, as the base names it: the
    compiler revision of a cartridge console, the emulator core and the loader
    together for the Neo Geo."""
    if not isinstance(record, dict):
        return ''
    module = schema3_module(system)
    if module is not None:
        return module.record_engine(record)
    if system == 'ng':
        return f"{record.get('engine')}:{record.get('loader')}"
    value = record.get('engine')
    return value if isinstance(value, str) else ''


def current_engines() -> dict:
    """This converter's engine revision for each console the base serves, in
    the form `record_engine` gives (empty when it cannot be told)."""
    try:
        return _current_engines()
    except (ImportError, OSError, KeyError, ValueError):
        return {}


def record_to_v3(system: str, identity: str, record):
    """A schema 1 record as a checked schema 3 game record, or None when it has
    no valid schema 3 form (schema 3 is stricter than schema 1 where the local
    code that uses a hint is: `path_profiles.STRICTER_THAN_V2`). The record of a schema 3-only machine is the
    document already."""
    module = schema3_module(system)
    if module is not None:
        return _valid_record(system, identity, record)
    try:
        return path_profiles.validate_game(path_profiles.to_v3(system, identity, record))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def record_from_v3(system: str, identity: str, document):
    """A schema 3 game record of this game as a schema 1 record, or None when
    it is not a valid one or belongs to another game. A schema 3-only machine's record is the document
    itself, checked (None for a format this converter does not know)."""
    module = schema3_module(system)
    if module is not None:
        return _valid_record(system, identity, document)
    try:
        kind, key, record = path_profiles.to_legacy(document)
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return record if (kind, key) == (system, identity) else None


def entry_to_v3(entry: dict, report: dict | None = None) -> dict:
    """The format 3 entry of an entry in the shape the builder groups a game's
    parts in (`engine`, schema 1 records; a dict, not its text): the same
    games' paths, the same parts and sources, each record in schema 3. A
    record without a valid schema 3 form is left out (a qualified element) or
    kept as a part without its record (its observations stay), and counted in
    `report` ("qualified", "parts")."""
    system, identity = entry['system'], entry['identity']
    qualified, parts = [], []
    for item in entry.get('qualified', []):
        record = record_to_v3(system, identity, item['record'])
        if record is None:
            if report is not None:
                report['qualified'] = report.get('qualified', 0) + 1
            continue
        qualified.append({'cores': item['engine'], 'level': item['level'], 'by': item['by'], 'record': record})
    for part in entry['parts']:
        record = None if part['record'] is None else record_to_v3(system, identity, part['record'])
        if record is None and part['record'] is not None and report is not None:
            report['parts'] = report.get('parts', 0) + 1
        parts.append({'source': part['source'], 'level': part['level'], 'record': record,
                      'observations': part['observations']})
    return {'format': 3, 'system': system, 'identity': identity,
            'qualified': sorted(qualified, key=lambda item: item['cores']), 'parts': parts}


def base_entry(sha: str, value, system: str, identity: str) -> dict | None:
    """The game entry `value` named `sha` for this ROM, with its well-formed
    parts and qualified elements only (a malformed one is skipped, not the
    game, though `sources` still names every part); None when it is not the
    entry asked for: its canonical text must hash to `sha`, be format 3 and
    name this ROM. The entry is returned with `engine` and schema 1 records
    (`format` says 3): an element whose schema 3 record is not valid, or has no
    schema 1 form, is skipped like a malformed one."""
    from .scan_levels import LEVELS
    if not isinstance(value, dict) or value.get('format') != BASE_FORMAT or type(value.get('format')) is not int:
        return None
    if (set(value) != {'format', 'system', 'identity', 'parts', 'qualified'}
            or value['system'] != system or value['identity'] != identity
            or not isinstance(value['parts'], list)
            or not isinstance(value['qualified'], list)):
        return None
    try:
        if hashlib.sha256(canonical_bytes(value)).hexdigest() != sha:
            return None
    except (TypeError, ValueError, RecursionError, UnicodeError):
        return None
    parts, seen = [], set()
    # Every source the entry names, whether its part is well-formed or not.
    # Parts and qualified elements past BASE_PARTS_LIMIT are not read: a bound of the entry's format
    # (a malformed or oversized entry), counted nowhere.
    sources = sorted({part['source'] for part in value['parts'][:BASE_PARTS_LIMIT]
                      if isinstance(part, dict) and type(part.get('source')) is int and part['source'] >= 0})
    for part in value['parts'][:BASE_PARTS_LIMIT]:
        if (not isinstance(part, dict) or type(part.get('source')) is not int or part['source'] < 0
                or part['source'] in seen or part.get('level') not in (*LEVELS, None)
                or not (part.get('record') is None or isinstance(part['record'], dict))
                or not isinstance(part.get('observations'), list)):
            continue
        record = part['record']
        if record is not None:
            record = record_from_v3(system, identity, record)
            if record is None:
                continue
        seen.add(part['source'])
        rows = [] if system in path_profiles.SCHEMA3_ONLY else part['observations']
        parts.append({'source': part['source'], 'level': part['level'], 'record': record, 'observations': rows})
    qualified, engines = [], set()
    name = 'cores'
    for item in value['qualified'][:BASE_PARTS_LIMIT]:
        if (not isinstance(item, dict) or not isinstance(item.get(name), str)
                or not 0 < len(item[name]) <= ENGINE_LIMIT or item[name] in engines
                or item.get('level') not in LEVELS or item.get('by') not in QUALIFIED_BY
                or not isinstance(item.get('record'), dict)):
            continue
        record = record_from_v3(system, identity, item['record'])
        if record is None:
            continue
        engines.add(item[name])
        qualified.append({'engine': item[name], 'level': item['level'], 'by': item['by'], 'record': record})
    return {'format': value['format'], 'system': system, 'identity': identity, 'parts': parts, 'sources': sources,
            'qualified': qualified}


def split_qualified(system: str, items, engine: str | None) -> tuple:
    """(the element of `items` for this converter's engine revision or None,
    the other elements). An element counts for the engine only when its record
    was really built with it."""
    current, others = None, []
    for item in items:
        if (current is None and engine and item['engine'] == engine
                and record_engine(system, item['record']) == engine):
            current = item
        else:
            others.append(item)
    return current, others


def usable_part(system: str, identity: str, part: dict) -> tuple[bool, int]:
    """(its record is valid, how many of its rows are valid) for one part of a
    base entry: what `import_fetched` will keep of it."""
    record = part.get('record') is not None and _valid_record(system, identity, part['record']) is not None
    rows = 0
    for row in (part.get('observations') or ()) if system != 'ng' and system not in path_profiles.SCHEMA3_ONLY else ():
        try:
            valid_observation_rows(system, [row])
            rows += 1
        except (ValueError, TypeError, KeyError):
            pass
    return record, rows


# --- The local base: datas/knowledge/base/ and the installer's copy -------------
#
# One base of paths, kept outside the executable. The installer lays a copy
# beside the program (`Retro-Recomp-base.zip`: manifest.json, index.json and
# entries/<sha>.json); it is only ever read, never unpacked wholesale. Updates
# (online.update_base) keep the newer index in `base/index.json` and, in
# `base/entries/<sha>.json`, only the entries the installer's copy lacks. An
# entry is looked up in the local folder first, then in the copy, and the
# entries no index names any more are removed. `base/state.json` says which
# version is in use and where its index lives (`origin`: "installer" points at
# the copy, without a copy of it; "download" at base/index.json).
# A complete base that is downloaded is not unpacked any more (1.15.0): it stays
# the archive it is, in `base/v2/` (kept_base.py). The base in use is the one of
# the highest version of the three: this store's, kept_base's, the copy.

INSTALLER_BASE = 'Retro-Recomp-base.zip'
# A base archive, its manifest and its index are all of the one format of the base. An archive of
# another one (the format 2 line of the converters before 1.6.0) is not a base for this converter.
BASE_INDEX_FORMATS = (BASE_FORMAT,)
BASE_INDEX_JSON_LIMIT = 64 * 1024 * 1024
BASE_ENTRY_LIMIT = 16 * 1024 * 1024
BASE_MANIFEST_LIMIT = 64 * 1024
BASE_ZIP_MEMBERS = 250000
# The ceiling on the sum of the unpacked sizes of a base archive. It exists only against a damaged or hostile archive (a zip
# bomb): it is not a size the base is meant to reach. The base grows with the players' discoveries (no. 28: 1,218,222,201 bytes
# unpacked in 5,370 members, 261 MB zipped), so the SERVER MUST STAY WELL BELOW IT, and below the ceiling of the oldest
# converter it still serves (`base_unpacked_ceiling`, which the site mirrors): a converter refuses a base above its own ceiling.
BASE_UNPACKED_LIMIT = 8 * 1024 * 1024 * 1024
# What a converter of each release accepts, newest first: (the first release with it, its ceiling in bytes). Releases up to 1.9.1
# bounded the unpacked size to 1 GiB, which the full base no. 28 already passed.
BASE_CEILING_HISTORY = (((1, 9, 2), BASE_UNPACKED_LIMIT), ((0, 0, 0), 1024 * 1024 * 1024))
# Room the disk must keep beyond the unpacked size of a base before it is unpacked (the store, its temporary files, the state).
BASE_DISK_MARGIN = 256 * 1024 * 1024


def base_unpacked_ceiling(converter_version: str) -> int:
    """The unpacked-size ceiling of the converter of this release ('1.9.1', '1.9.2'...): the largest base it reads. Pure, so
    the site can mirror it and publish a base no supported converter would refuse (the minimum over the oldest release it
    still serves)."""
    try:
        version = tuple(int(part) for part in re.findall(r'\d+', converter_version)[:3])
        version += (0,) * (3 - len(version))
    except ValueError:
        version = (0, 0, 0)
    return next(ceiling for first, ceiling in BASE_CEILING_HISTORY if version >= first)


class BaseRoomError(OSError):
    """The disk has not got the room a base needs (`needed` and `free`, in bytes): the 'room' reason of an update."""
    reason = 'room'

    def __init__(self, needed: int, free: int):
        import errno
        super().__init__(errno.ENOSPC, f'not enough room for the base ({needed} bytes needed, {free} free)')
        self.needed, self.free = needed, free


def require_room_for(path: Path, size: int) -> None:
    """BaseRoomError unless the disk holding `path` keeps `size` bytes and the margin free."""
    import shutil
    folder = path
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        return   # cannot be measured: the write itself will say
    if free < size + BASE_DISK_MARGIN:
        raise BaseRoomError(size + BASE_DISK_MARGIN, free)
BASE_ORIGINS = ('installer', 'download')
_GAME_KEY = path_profiles.game_key(SYSTEMS)
_SHA256 = re.compile(r'[0-9a-f]{64}')
_ENTRY_NAME = re.compile(r'entries/([0-9a-f]{64})\.json')


class BaseArchiveError(ValueError):
    """A base archive that is not what it claims to be (`reason`: 'format',
    'checksum', 'incomplete' or 'too_large': beyond the bounds this version reads)."""

    def __init__(self, reason: str, message: str = ''):
        super().__init__(message or reason)
        self.reason = reason


def installer_base_path() -> Path:
    """The installer's copy of the base: beside the executable, or, from the
    source tree, at the repository root."""
    import sys
    from .paths import ROOT
    folder = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else ROOT
    return folder / INSTALLER_BASE


def base_directory() -> Path:
    return imported_path().with_name('base')


def qualified_bank_path() -> Path:
    """The bank of qualified paths for this converter's engines, filled from
    the base before a batch (knowledge.qualified_path() names the same file)."""
    return imported_path().with_name('qualified.json.gz')


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _count(value) -> bool:
    return type(value) is int and value >= 0


def _short(value) -> str | None:
    return value[:64] if isinstance(value, str) else None


def parse_base_index(raw: bytes, version: int | None = None) -> dict | None:
    """{'format', 'version', 'built_utc', 'games': {key: {'entry', 'sources'}}}
    from an index file's bytes, or None when it is not a format 3 index (of
    `version`, when given). A malformed game is left out; the file is bounded."""
    if len(raw) > BASE_INDEX_JSON_LIMIT:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if (not isinstance(data, dict) or type(data.get('format')) is not int or data['format'] not in BASE_INDEX_FORMATS
            or not _count(data.get('version')) or (version is not None and data['version'] != version)
            or not isinstance(data.get('games'), dict)):
        return None
    games = {}
    for key, value in data['games'].items():
        if (isinstance(key, str) and _GAME_KEY.fullmatch(key) and isinstance(value, dict)
                and isinstance(value.get('entry'), str) and _SHA256.fullmatch(value['entry'])
                and isinstance(value.get('sources'), list)):
            games[key] = {'entry': value['entry'], 'sources': sorted({s for s in value['sources'] if _count(s)})}
    return {'format': data['format'], 'version': data['version'], 'built_utc': _short(data.get('built_utc')),
            'games': games}


def _member(archive: zipfile.ZipFile, name: str, limit: int) -> bytes | None:
    """One archive member, read within `limit` bytes (None when absent)."""
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > limit:
        raise BaseArchiveError('too_large', f'{name} is too large')
    with archive.open(info) as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise BaseArchiveError('too_large', f'{name} is too large')
    return raw


def read_archive_head(archive: zipfile.ZipFile, version: int | None = None) -> dict:
    """The verified manifest and index of a base archive: {'format',
    'version', 'built_utc', 'games', 'index_sha256', 'index', 'raw_index'}.
    Raises BaseArchiveError when the archive is not a format 3 base (of
    `version`, when given), or its index is not the one its manifest names."""
    infos = archive.infolist()
    if len(infos) > BASE_ZIP_MEMBERS or sum(info.file_size for info in infos) > BASE_UNPACKED_LIMIT:
        raise BaseArchiveError('too_large', 'the archive is too large')
    try:
        manifest = json.loads(_member(archive, 'manifest.json', BASE_MANIFEST_LIMIT) or b'')
    except ValueError as error:
        raise BaseArchiveError('format', 'no manifest') from error
    if (not isinstance(manifest, dict) or type(manifest.get('format')) is not int
            or manifest['format'] not in BASE_INDEX_FORMATS
            or not _count(manifest.get('version')) or (version is not None and manifest['version'] != version)
            or not isinstance(manifest.get('index_sha256'), str) or not _SHA256.fullmatch(manifest['index_sha256'])):
        raise BaseArchiveError('format', 'unknown manifest')
    raw = _member(archive, 'index.json', BASE_INDEX_JSON_LIMIT)
    if raw is None or hashlib.sha256(raw).hexdigest() != manifest['index_sha256']:
        raise BaseArchiveError('checksum', 'the index is not the one the manifest names')
    index = parse_base_index(raw, manifest['version'])
    if index is None:
        raise BaseArchiveError('format', 'unknown index')
    return {'format': manifest['format'], 'version': manifest['version'], 'built_utc': _short(manifest.get('built_utc')) or index['built_utc'],
            'games': len(index['games']), 'index_sha256': manifest['index_sha256'], 'index': index,
            'raw_index': raw}


@lru_cache(maxsize=2)
def _installer_head(path: str, size: int, modified: int):
    try:
        with zipfile.ZipFile(path) as archive:
            head = read_archive_head(archive)
            names = frozenset(match.group(1) for match in map(_ENTRY_NAME.fullmatch, archive.namelist()) if match)
    except (OSError, zipfile.BadZipFile, BaseArchiveError, NotImplementedError, RuntimeError):
        return None
    head.pop('raw_index')
    return {**head, 'entries': names}


def installer_base() -> dict | None:
    """The installer's copy as {'version', 'built_utc', 'games',
    'index_sha256', 'index', 'entries' (the entry hashes it holds)}, or None
    when it is absent or not a base. Read again when the file changes."""
    path = installer_base_path()
    try:
        stat = path.stat()
    except OSError:
        return None
    return _installer_head(str(path), stat.st_size, stat.st_mtime_ns)


def _state_path() -> Path:
    return base_directory() / 'state.json'


def read_base_state() -> dict | None:
    """base/state.json as {'version', 'index_sha256', 'origin', 'service',
    'cursor'}, or None when it is absent or malformed."""
    try:
        data = json.loads(_state_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or not _count(data.get('version')) or data.get('origin') not in BASE_ORIGINS
            or not isinstance(data.get('index_sha256'), str) or not _SHA256.fullmatch(data['index_sha256'])):
        return None
    return {'version': data['version'], 'index_sha256': data['index_sha256'], 'origin': data['origin'],
            'service': data['service'] if isinstance(data.get('service'), str) else '',
            'cursor': data['cursor'] if _count(data.get('cursor')) else 0}


def write_base_state(base: dict, service: str = '') -> None:
    state = {'version': base['version'], 'index_sha256': base['index_sha256'], 'origin': base['origin'],
             'service': service, 'cursor': base.get('cursor', 0)}
    _atomic_write(_state_path(), (json.dumps(state, indent=1, sort_keys=True) + '\n').encode('utf-8'))


def _downloaded_base(state: dict | None) -> dict | None:
    if not state or state['origin'] != 'download':
        return None
    try:
        with open(base_directory() / 'index.json', 'rb') as file:
            raw = file.read(BASE_INDEX_JSON_LIMIT + 1)
    except OSError:
        return None
    if hashlib.sha256(raw).hexdigest() != state['index_sha256']:
        return None
    index = parse_base_index(raw, state['version'])
    if index is None:
        return None
    return {'format': index['format'], 'version': state['version'], 'built_utc': index['built_utc'],
            'games': len(index['games']),
            'index_sha256': state['index_sha256'], 'index': index, 'origin': 'download', 'cursor': state['cursor'], 'store': 'files'}


def local_base() -> dict | None:
    """The base in use: {'version', 'built_utc', 'games', 'index_sha256',
    'index', 'origin', 'cursor', 'store' ('copy', the program's; 'archive', kept_base's; 'files', unpacked)} or None. The
    downloaded one (the highest version, kept_base's on a tie), unless the
    installer's copy is newer (a program update brought a later base), is the very same base (the same index file: the
    copy needs nothing unpacked) or the download is damaged; without either, the copy. `cursor` is the highest record id the
    base is known to hold (0 when not known). Reads only."""
    state = read_base_state()
    local, kept = _downloaded_base(state), kept_base.local()
    if kept and (local is None or kept['version'] >= local['version']):
        local = kept
    installer = installer_base()
    if installer and (local is None or installer['version'] > local['version']
                      or (installer['version'] == local['version'] and installer['index_sha256'] == local['index_sha256'])):
        cursor = next((known['cursor'] for known in (state, local) if known and known['version'] == installer['version']
                       and known['index_sha256'] == installer['index_sha256']), 0)
        return {'format': installer['format'], 'version': installer['version'], 'built_utc': installer['built_utc'],
                'games': installer['games'], 'index_sha256': installer['index_sha256'], 'index': installer['index'],
                'origin': 'installer', 'cursor': cursor, 'store': 'copy'}
    return local


def settle_local_base(service: str = '') -> dict | None:
    """`local_base`, with the store made to say so: the first run on the
    installer's copy points state.json at it (nothing is copied), a newer copy
    replaces the download, and the entries no index names any more are removed.
    When the copy is the base in use, the entries it holds itself go too: a
    complete base downloaded before a program update leaves about 1 GB of them."""
    kept_base.settle()
    base = local_base()
    if base is None or base['store'] == 'archive':
        return base
    state = read_base_state()
    if (state is None or state['version'] != base['version'] or state['origin'] != base['origin']
            or state['index_sha256'] != base['index_sha256']):
        if base['origin'] == 'installer':
            try:
                (base_directory() / 'index.json').unlink(missing_ok=True)
            except OSError:
                pass
        write_base_state(base, service)
        prune_entries(base['index'])
    if base['origin'] == 'installer':
        drop_held_entries()
        kept_base.forget()
    return base


class BaseEntries:
    """Entry texts of the local base: the local folder first, then the archive kept_base holds, then the
    installer's copy (both opened read-only for as long as this object is used)."""

    def __init__(self):
        self.folder = base_directory() / 'entries'
        self.archive = None
        self.held = frozenset()
        self.kept = kept_base.Reader()

    def __enter__(self):
        self.kept.open()
        head = installer_base()
        if head:
            try:
                self.archive = zipfile.ZipFile(installer_base_path())
                self.held = head['entries']
            except (OSError, zipfile.BadZipFile):
                self.archive = None
        return self

    def __exit__(self, *exc):
        self.kept.close()
        if self.archive is not None:
            self.archive.close()
            self.archive = None

    def text(self, sha: str) -> bytes | None:
        """The bytes of entry `sha` (their hash is the caller's to check), or
        None when none of them has it."""
        if not _SHA256.fullmatch(sha):
            return None
        try:
            with open(self.folder / f'{sha}.json', 'rb') as file:
                raw = file.read(BASE_ENTRY_LIMIT + 1)
            if len(raw) <= BASE_ENTRY_LIMIT:
                return raw
        except OSError:
            pass
        raw = self.kept.text(sha)
        if raw is not None:
            return raw
        if self.archive is not None and sha in self.held:
            try:
                return _member(self.archive, f'entries/{sha}.json', BASE_ENTRY_LIMIT)
            except (OSError, zipfile.BadZipFile, BaseArchiveError, RuntimeError, NotImplementedError):
                return None
        return None


RESUME_KEPT = 7 * 86400.0       # seconds the beginning of a complete base waits for the next update (online._resume_path)


def clean_leftovers(older: float = 3600.0, now: float | None = None) -> int:
    """Remove the unfinished files of a base update that ended with its process: a download never applied, an entry never
    put in place. Only files this module and online.py name so, and not touched for `older` seconds."""
    import time
    now, removed = time.time() if now is None else now, 0
    for folder, pattern, age in ((base_directory(), 'download-*.part', older), (base_directory() / 'entries', '*.tmp', older),
                                 (kept_base.entries_directory(), '*.tmp', older), (kept_base.directory(), '*.tmp', older),
                                 (base_directory(), 'resume-*.part', max(older, RESUME_KEPT))):
        for path in folder.glob(pattern):
            try:
                if now - path.stat().st_mtime > age:
                    path.unlink()
                    removed += 1
            except OSError:
                pass
    return removed


def prune_entries(index: dict) -> int:
    """Remove the local entries no game of `index` names. The count removed."""
    wanted = {game['entry'] for game in index['games'].values()}
    removed = 0
    try:
        names = list((base_directory() / 'entries').iterdir())
    except OSError:
        return 0
    for path in names:
        match = re.fullmatch(r'([0-9a-f]{64})\.json', path.name)
        if match and match.group(1) not in wanted:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def drop_held_entries() -> int:
    """Remove the local entries the installer's copy holds too. Only for a base in use that is that copy: one that came later
    by differences keeps them, so that a program put back to an older copy still finds every entry its index names. Each entry is
    read from the copy and its hash checked before the local file goes. The count removed."""
    folder, removed = base_directory() / 'entries', 0
    try:
        names = {match.group(1) for match in (re.fullmatch(r'([0-9a-f]{64})\.json', path.name) for path in folder.iterdir()) if match}
    except OSError:
        return 0
    head = installer_base() if names else None
    if head is None:
        return 0
    try:
        with zipfile.ZipFile(installer_base_path()) as archive:
            for sha in sorted(names & head['entries']):
                try:
                    raw = _member(archive, f'entries/{sha}.json', BASE_ENTRY_LIMIT)
                except (zipfile.BadZipFile, zlib.error, BaseArchiveError, RuntimeError, NotImplementedError):
                    continue             # the copy's is damaged: the local one stays, and is read first
                if raw is None or hashlib.sha256(raw).hexdigest() != sha:
                    continue
                try:
                    (folder / f'{sha}.json').unlink()
                    removed += 1
                except OSError:
                    pass
    except (OSError, zipfile.BadZipFile):
        pass
    return removed


# A base's entries are written by a few threads (2 December 2026: one after the other, each waits for the disk): at most this
# many, within the PC's logical CPUs or, while conversions run, their share of them (core_budget).
BASE_WRITERS = 8
BASE_WAITING_BYTES = 64 * 1024 * 1024       # entries read and not yet on the disk, beyond the one being handed over


def _write_flushed(fd: int, raw: bytes) -> None:
    """One entry's temporary file, on the disk when this returns; `fd` is closed whatever happens."""
    with os.fdopen(fd, 'wb') as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())


def apply_base_archive(path: Path, *, version: int, service: str = '', cursor: int = 0, progress=None, complete: bool = False) -> dict:
    """Make the base archive at `path` the local base. A `complete` one is kept as it is (kept_base.install, which moves the
    file). A difference, whose index is the complete index of `version`, is verified and its entries are laid in the store of the
    base in use:
    every entry it carries is checked against the hash that names it, the
    index against its manifest, and every entry the index names must be held
    by the archive, the local folder or the installer's copy. Nothing changes
    until all of it holds; the state file is written last. Raises
    BaseArchiveError (nothing applied) or OSError (the store may keep entries
    that nothing names, removed by the next pruning). Returns `local_base`.
    The archive is read and checked on the calling thread; a few others write
    (BASE_WRITERS). Every file is flushed to the disk before the first one takes
    its name, and all the writes are over before anything is undone.
    `progress(stage, done, total)` hears, on the calling thread, ('base_check',
    entries checked and on the disk, in the archive's order, entries) then
    ('base_install', entries put in place, entries)."""
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from . import core_budget
    if complete:
        try:
            return kept_base.install(path, version=version, service=service, cursor=cursor, progress=progress)
        except zipfile.BadZipFile as error:
            raise BaseArchiveError('format', 'not a zip file') from error
    kept = local_base()
    kept = kept if kept and kept['store'] == 'archive' else None
    folder = kept_base.entries_directory() if kept else base_directory() / 'entries'
    written = []
    told = progress if progress is not None else lambda stage, done, total: None
    try:
        with zipfile.ZipFile(path) as archive:
            head = read_archive_head(archive, version)
            require_room_for(folder, sum(info.file_size for info in archive.infolist()))
            index = head['index']
            wanted = {game['entry'] for game in index['games'].values()}
            installer = (installer_base() or {}).get('entries', frozenset())
            # What need not be written: the copy's entries, or, on a kept archive, that archive's own (it stands without the copy).
            held = kept['entries'] if kept else installer
            carried = set()
            entries = [(match.group(1), info) for info in archive.infolist()
                       if (match := _ENTRY_NAME.fullmatch(info.filename)) and match.group(1) in wanted and not info.is_dir()]
            done, waiting = 0, deque()       # (the write or None for an entry already held, its size), in the archive's order

            def settle():
                nonlocal done
                write, _ = waiting.popleft()
                if write is not None:
                    write.result()           # raises what the write raised
                done += 1
                if done < len(entries):
                    told('base_check', done, len(entries))
            writers = core_budget.workers(BASE_WRITERS)
            with ThreadPoolExecutor(writers, thread_name_prefix='base-write') as pool:
                # Leaving this block, by a failure too, waits for every write handed over: no file is left open.
                if entries:
                    told('base_check', 0, len(entries))
                for sha, info in entries:
                    carried.add(sha)
                    if sha in held or (folder / f'{sha}.json').is_file():
                        waiting.append((None, 0))   # content-addressed: what is held under this name is this entry
                    else:
                        raw = _member(archive, info.filename, BASE_ENTRY_LIMIT)
                        if raw is None or hashlib.sha256(raw).hexdigest() != sha:
                            raise BaseArchiveError('checksum', f'entry {sha[:12]} is not the one its name says')
                        folder.mkdir(parents=True, exist_ok=True)
                        fd, temporary = tempfile.mkstemp(prefix=sha + '.', suffix='.tmp', dir=folder)
                        written.append((temporary, folder / f'{sha}.json'))
                        waiting.append((pool.submit(_write_flushed, fd, raw), len(raw)))
                    while waiting and (len(waiting) > 2 * writers or sum(size for _, size in waiting) > BASE_WAITING_BYTES
                                       or waiting[0][0] is None or waiting[0][0].done()):
                        settle()
                while waiting:
                    settle()
            for sha in wanted - carried - held - installer:
                if not (folder / f'{sha}.json').is_file():
                    raise BaseArchiveError('incomplete', f'entry {sha[:12]} is nowhere')
            told('base_check', len(entries), len(entries))
        for done, (temporary, target) in enumerate(written):
            told('base_install', done, len(written))
            os.replace(temporary, target)
        told('base_install', len(written), len(written))
        written = []
        if kept:
            return kept_base.commit_difference(head, service=service, cursor=cursor)
        target = base_directory() / 'index.json'
        try:
            earlier = target.read_bytes()
        except OSError:
            earlier = None
        _atomic_write(target, head['raw_index'])
        base = {'format': head['format'], 'version': head['version'], 'built_utc': head['built_utc'],
                'games': head['games'], 'index_sha256': head['index_sha256'], 'index': index, 'origin': 'download',
                'cursor': cursor, 'store': 'files'}
        try:
            write_base_state(base, service)
        except BaseException:
            # The state is the commit point: until it is written, the earlier index stays.
            try:
                if earlier is None:
                    target.unlink(missing_ok=True)
                else:
                    _atomic_write(target, earlier)
            except OSError:
                pass
            raise
        prune_entries(index)
        return base
    except zipfile.BadZipFile as error:
        raise BaseArchiveError('format', 'not a zip file') from error
    finally:
        for temporary, _ in written:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def base_facts() -> dict:
    """The local base in a few figures, for `doctor` and the command line: {'version' (None without a base), 'store' ('copy': the
    program's own, read in place; 'archive': a complete base kept as downloaded; 'files': unpacked), 'files' and 'bytes' (what
    datas/knowledge/base holds), 'copy_version' (the program's copy, or None)}. Reads only."""
    base, copy = local_base(), installer_base()
    sizes = []
    for folder, _, names in os.walk(base_directory()):
        for name in names:
            try:
                sizes.append(os.path.getsize(os.path.join(folder, name)))
            except OSError:
                pass
    return {'version': base['version'] if base else None, 'store': base['store'] if base else None, 'files': len(sizes),
            'bytes': sum(sizes), 'copy_version': copy['version'] if copy else None}


def read_qualified_bank() -> dict:
    """{system: {identity: record}} of the qualified bank ({} when absent or
    unreadable), CPS-1's schema 3 side bank included."""
    path = qualified_bank_path()
    try:
        bank = read(path)['consoles'] if path.is_file() else {}
    except (OSError, ValueError, EOFError, zlib.error):
        bank = {}
    try:
        side = read_side_bank(qualified_v3_path()) if qualified_v3_path().is_file() else {}
    except (OSError, ValueError, EOFError, zlib.error):
        side = {}
    for key, record in side.items():
        system, _, identity = key.partition(':')
        bank.setdefault(system, {})[identity] = record
    return bank


def write_qualified_bank(consoles: dict) -> None:
    """The schema 1 bank and, apart, the schema 3 side bank. The schema 1 file is rewritten from its own consoles
    only, so it is byte for byte what it was before CPS-1 shared (and a side bank never reaches a schema 1
    writer). The side bank keeps, as stored, the games this converter does not read (`write_side_bank`)."""
    legacy, only = split_payload({'schema': 1, 'consoles': consoles})
    refuse_to_drop_games(qualified_bank_path())
    refuse_to_overwrite_side_bank(qualified_v3_path())
    write_packed(qualified_bank_path(), validate_payload(
        {'schema': 1, 'consoles': {system: games for system, games in sorted(legacy['consoles'].items()) if games}}))
    side = {record['game']: record for games in only.values() for record in games.values()}
    if side or qualified_v3_path().is_file():
        write_side_bank(qualified_v3_path(), side)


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
