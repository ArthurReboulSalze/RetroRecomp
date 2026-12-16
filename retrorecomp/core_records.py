"""Gameplay records and learned seeds kept apart by core, for the machines with more than one (machine_cores.py).

The primary core's records keep the names and the bank they always had: a record made before cores were named (1.15.1 and
before, untagged) is therefore the primary's, and a converter of one version back still reads the primary's games. A game of
any other core writes `<system>-<identity>.<core>.rrfb` (`tag`), and only that core reads it: never an untagged record, never
a path another player shared. Shared paths are the primary's: only its conversions are ever shared (knowledge_build), and
only its records are offered as raw observations (knowledge_document).

A machine that gets a second core stages its recorder with `tag` after `feedback.stage` and reads through `ingest` and
`memory` here; feedback.py, library.py and native/runtime_feedback.c, which every machine shares, know nothing of cores.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import struct
import tempfile

from . import feedback
from .library import GameMemory, classify, entry_lock, read_code_patterns, read_observations
from .machine_cores import core_of_report, cores, library_root, primary


def side(system: str, core) -> bool:
    """Whether `core` (machine_cores.Core or None) keeps records of its own: any core but the primary."""
    return core is not None and core != primary(system)


def file_name(system: str, identity: str, core) -> str:
    """The record a game of `core` writes beside itself, in datas/fallbacks."""
    return f'{system}-{identity}.{core.id}.rrfb' if side(system, core) else f'{system}-{identity}.rrfb'


def bank(system: str, identity: str, core) -> Path:
    """The converter's own copy of a game's records, in the core's library."""
    if not side(system, core):
        return feedback.private_file(system, identity)
    feedback._identity(system, identity)
    return library_root(system, core) / '_runtime-feedback' / (identity + '.rrfb')


def tag(project: Path, system: str, identity: str, core) -> None:
    """After feedback.stage: make a game of a core that is not the primary write its records under its core's name. The shared
    recorder puts the whole of RR_FEEDBACK_IDENTITY in the file name and only its first 64 characters, the dump's hash, in the
    header, which is what every reader checks."""
    if not side(system, core):
        return
    # The recorder cuts silently: its F12 key is raw[80] in preference_key (the file name, name[100], is longer).
    if len(f'{system}.{identity}.{core.id}') > 79:
        raise ValueError(f'The id of core {core.id} is too long for the recorder: its F12 choice would be cut.')
    path = project / 'runtime_feedback_config.h'
    text = path.read_text(encoding='ascii')
    plain = f'#define RR_FEEDBACK_IDENTITY "{identity}"\n'
    if plain not in text:
        raise ValueError('The staged recorder does not name this game: its records cannot be tagged.')
    path.write_text(text.replace(plain, f'#define RR_FEEDBACK_IDENTITY "{identity}.{core.id}"\n'), encoding='ascii')


def records(system: str, identity: str, core, kind: int | None = None) -> list:
    """The records `core` reads: its own bank's. (The primary's also take the shared rows: feedback.records.)"""
    if not side(system, core):
        return feedback.records(system, identity, kind)
    rows, _ = feedback._read(bank(system, identity, core), system, identity)
    return [row for row in rows if kind is None or row.kind == kind]


def retain(system: str, identity: str, core, rows: list, dropped: int = 0):
    """feedback._retain into the bank of `core`: (the merged rows, the refused count, whether it was written)."""
    if not side(system, core):
        return feedback._retain(system, identity, rows, dropped)
    target = bank(system, identity, core)
    if not rows:
        old, overflow = feedback._read(target, system, identity)
        return old, overflow, False
    with entry_lock(target.parent):
        old, overflow = feedback._read(target, system, identity)
        if set(rows).issubset(old) and dropped <= overflow:
            return old, overflow, False
        payload = feedback.encode(rows + old, system, identity, max(dropped, overflow))
        fd, name = tempfile.mkstemp(prefix=identity + '.', suffix='.tmp', dir=target.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, target)
        finally:
            if os.path.exists(name):
                os.unlink(name)
        merged, overflow = feedback.decode(payload, system, identity)
        return merged, overflow, True


def ingest(system: str, identity: str, core, output: Path | None, *, emit=lambda message: None) -> dict:
    """feedback.ingest for the games of `core`: the same folders, its own file names, its own bank."""
    if not side(system, core):
        return feedback.ingest(system, identity, output, emit=emit)
    from .knowledge import recipe_directory
    from .paths import feedback_search_paths, load_preferences
    preferences = load_preferences()
    isolated = feedback._isolated()
    name = file_name(system, identity, core)
    folders = [] if isolated else feedback._export_locations(system, preferences)
    if output is not None and recipe_directory() is None:
        selected = Path(output).resolve()
        folders += [selected, *selected.parents]
    files = [folder / 'datas/fallbacks' / name for folder in set(folders)]
    extra = None if isolated else feedback_search_paths(preferences).get(system)
    if extra is not None:
        # The shared bounded walk: the identity is a piece of its file pattern, so this finds the core's names.
        files += [path for path, _ in feedback._feedback_files(extra, system, f'{identity}[.]{core.id}', emit=emit)]
    found, dropped = {}, 0
    for path in files:
        rows, overflow = feedback._read(path, system, identity)
        if rows:
            stamp = path.stat().st_mtime_ns
            for row in rows:
                found[row] = max(stamp, found.get(row, 0))
        dropped = max(dropped, overflow)
    bound = feedback.limit(system)
    rows, overflow, _ = retain(system, identity, core, sorted(found, key=lambda row: (-found[row], row)), dropped)
    if rows:
        emit(f'Gameplay feedback ({core.label}): {len(rows)} unique fallback candidates; fresh validation required.')
    size = feedback.HEADER.size + feedback.RECORD.size * len(rows) if rows else 0
    return {'schema': 1, 'identity': identity,
            'fingerprint': hashlib.sha256(feedback.encode(sorted(rows), system, identity)).hexdigest(),
            'unique_candidates': len(rows), 'limit_reached': bool(overflow), 'limit': bound,
            'refused_records': overflow if bound > feedback.LIMIT else None, 'toggle_key': 'F12', 'recording_default': True,
            'bytes': size, 'max_bytes_per_game': feedback.max_bytes(system), 'saved_at': 'normal_process_exit',
            'fresh_validation_required': True}


def import_saved_feedback(system: str, preferences: dict, *, emit=lambda message: None) -> dict:
    """feedback.import_saved_feedback for every core: the files the others' games wrote go into their own banks. The counts add
    up per game and per core."""
    report = feedback.import_saved_feedback(system, preferences, emit=emit)
    for core in cores(system)[1:]:
        files = {}
        for root in feedback._export_locations(system, preferences):
            for path, found in feedback._feedback_files(root, system, f'[0-9a-f]{{64}}[.]{core.id}', emit=emit):
                try:
                    files.setdefault(found.partition('.')[0], {})[path] = path.stat().st_mtime_ns
                except OSError:
                    pass
        for identity, sources in files.items():
            candidates, dropped = {}, 0
            for path in sorted(sources, key=sources.get, reverse=True):     # newest first, kept when the bank is full
                try:
                    rows, overflow = feedback._load(path, system, identity)
                except (OSError, ValueError, struct.error):
                    report['invalid_files'] += 1
                    continue
                dropped = max(dropped, overflow)
                report['files'] += bool(rows)
                candidates.update(dict.fromkeys(rows))
            if not candidates:
                continue
            bound = feedback.limit(system)
            dropped = max(dropped, len(candidates) - bound)
            kept, _, changed = retain(system, identity, core, list(candidates)[:bound], dropped)
            report['games'] += 1
            report['updated_games'] += changed
            report['observations'] += len(kept)
            report['bytes'] += feedback.HEADER.size + feedback.RECORD.size * len(kept)
    return report


def keep_recording_choice(folder: Path, system: str, identity: str, core, previous: dict) -> None:
    """F12 « off » saved by a 1.15.1 export of `core`, under the key that names no core, carried to the core's own key in the
    settings file of the game in `folder`. `previous` is the report of the export being replaced: only one that names no core
    and ran the core's mode counts, and a choice already saved for the core is left alone."""
    if (not side(system, core) or not isinstance(previous, dict) or not previous or 'core' in previous
            or core_of_report(system, previous) != core):
        return
    path = folder / 'datas' / 'Retro-Recomp.ini'
    try:
        data = path.read_bytes()
        text = data.decode('utf-16') if data[:2] in (b'\xff\xfe', b'\xfe\xff') else data.decode('utf-8-sig', 'replace')
        section, saved = None, {}
        for line in text.splitlines():
            line = line.strip()
            if line.startswith('[') and line.endswith(']'):
                section = line[1:-1].strip().lower()
            elif section == 'fallbackrecording' and '=' in line:
                name, _, value = line.partition('=')
                saved[name.strip().lower()] = value.strip()
        own = f'{system}.{identity}.{core.id}'
        if saved.get(f'{system}.{identity}') == '0' and own not in saved:
            from .paths import write_ini_entries
            write_ini_entries(path, {'FallbackRecording': {own: '0'}})
    except (OSError, UnicodeError):
        return


def sega_rows(rom, rows) -> tuple[set, set[bytes]]:
    """feedback.sega_candidates for the given rows only. It cannot call this: feedback.py is hashed by every machine's game
    stamp. tests/test_core_records.py holds the two equal; make it call this one when feedback.py next moves."""
    seeds, patterns = set(), set()
    for row in rows:
        pc, packed = row.address, row.auxiliary
        if row.kind != 1 or pc > 0xffff or packed > 0xffffff or len(row.data) != 4:
            continue
        banks = [(packed >> (8*n)) & 255 for n in range(3)]
        if pc + 255 < 0xc000:
            data = bytes(rom.data[(addr if addr < 0x400 else
                banks[addr >> 14] * 0x4000 + (addr & 0x3fff)) % len(rom.data)]
                for addr in range(pc, pc+256))
            if data[:4] == row.data:
                seeds.add((pc, *banks, feedback.checksum(data)))
                patterns.add(row.data)
        if pc >= 0xc000:
            patterns.add(row.data)
    return seeds, patterns


class _CoreMemory(GameMemory):
    """The memory of a core that is not the primary: its journals and its own records, nothing bundled or shared."""

    def __init__(self, rom, core):
        super().__init__(rom, library_root(rom.system_id, core))
        self.core = core

    def _recorded(self):
        return sega_rows(self.rom, records(self.rom.system_id, self.rom.sha256, self.core, 1))

    def seeds(self) -> set:
        entries = read_observations(self.journal) | self._recorded()[0]
        return {entry for entry in entries if classify(self.rom, entry) == 'rom'}

    def code_patterns(self) -> set[bytes]:
        return read_code_patterns(self.code_journal) | self._recorded()[1]


def memory(rom, core) -> GameMemory:
    """The memory a Master System or Game Gear conversion with `core` learns into and reads from."""
    if side(rom.system_id, core):
        return _CoreMemory(rom, core)
    return GameMemory(rom, library_root(rom.system_id, core))
