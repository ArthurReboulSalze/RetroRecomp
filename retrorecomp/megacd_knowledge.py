"""Numeric, disc-free shared paths of a Mega-CD game: no disc byte, no BIOS byte, no RAM word, no code.

The Mega-CD shares its paths as the experimental tier of the base, like the Amiga and the PlayStation: a path is qualified only for the
engine revision (`cores`) that validated it, and the whole sharing can be withdrawn with one line (`path_profiles.EXPERIMENTAL_SHARED`).
The record's shape is the one the profile declares (`systems/mega_cd.py`, `path_spec`): one section per 68000, `m68k` for the console's
(map `megacd`) and `m68k-sub` for the CD unit's (map `megacd-sub`), so the two processors, whose addresses overlap, are told apart by their
section and each is checked against its own windows. A row is one instruction, `[address, offset, length]` (`insn`), of the player's disc
or of his BIOS; a block that holds rows of both lists `srcs: [disc, bios]` and leads each row with the source's index. Both sources are
always named, with their size and SHA-256 (the profile hashes both): a Mega-CD conversion always runs the player's BIOS, and two records are
about the same images only when the disc and the BIOS are the same, so rows of two BIOS never mix.

What is shared. A conversion observes the instructions both 68000 ran (the 28-byte rows of `Seen`: processor, word count, address, words,
native/megacd_machine/megacd_machine.c). The bytes become numbers about the player's own images:

* The disc: the offset counts the user data of the disc's data track (track 1, 2,048 bytes a sector) from its first sector, so a player
  with the same dump (the disc's digest, `psx_disc.Disc.digest`, which is also the game's identity) reads the same bytes. A game copies its
  programs from the disc into memory whole, so the difference between an address and its disc offset is the same for every instruction
  of one file: a run of consecutive observed instructions is searched, a few times, in the disc, and every other observed instruction of
  the same processor is placed by a difference found and checked byte for byte.
* The BIOS: an instruction of the console's 68000 in its BIOS window (128 KiB at $000000) whose bytes are the image's at its place, and a
  run copied from the image into memory (found in it), is a row of the BIOS, valid only for a BIOS with the SHA-256 the record states.

The search is bounded (the disc can hold hundreds of MB): it reads the first SEARCH_BYTES of the data track (256 MiB) once, searches at
most FIND_BUDGET runs (each the first FIND_BYTES of a run of at least FIND_MIN_BYTES), and stops after FIND_MISSES searches in a row that
found nothing. Measured on 13 December 2026 with a synthetic 256 MiB image (a search that finds nothing reads all of it, about 0.1 s):
runs found nowhere stop after FIND_MISSES searches, 3 s; every other run found, 128 searches, 5 s; the bound is FIND_BUDGET full reads,
about 12 s. Seconds, never minutes; a real game finds its programs in the first searches. Reading the image is counted apart.

What stays private, counted and never shared: an instruction in neither image (code a game unpacks or builds in memory), a run the bounded
search did not reach, the CD unit's BIOS (unpacked from the BIOS into its program RAM, below $6000: searched in the BIOS image only), and
the Z80's places (counted; a later version may share them). A record is made only from the fresh reference runs of a conversion that then
passed every check, and from the instructions the player's own game ran on the interpreter in play (F12) that this conversion made native:
never from the paths it received.

Only what is the Mega-CD's is here: the record's identity, the engine pin, the machine's rules (`RECORD_RULES`, `validate_record`), the
search and the use of the paths in a conversion. Comparing, uniting, keeping and gathering records is `path_records`.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
from pathlib import Path
import struct

from . import path_profiles as pp
from .path_records import PathRecords, record_digest

SYSTEM = 'megacd'
DISC, BIOS = 'disc', 'bios'
USER = 2048
BIOS_BYTES = 128 * 1024                     # megacd_bios.BIOS_BYTES
SUB_BIOS_END = 0x6000                       # the CD unit's BIOS in its program RAM; a disc's sub program starts here
SEEN = struct.Struct('<BBHI10H')            # Seen: processor, word count, zero, address, ten words (native/megacd_machine/megacd_machine.c)
# The two 68000: their processor number in an observation, their section and map in a record, the name `entry_set` gives their rows.
SECTIONS = {0: ('m68k', 'megacd', 'megacd_main'), 1: ('m68k-sub', 'megacd-sub', 'megacd_sub')}
KIND_CPU = {kind: cpu for cpu, (_, _, kind) in SECTIONS.items()}
_PROFILES = {cpu: pp.PROFILES[(section, name)] for cpu, (section, name, _) in SECTIONS.items()}
PATH_CAPS = {kind: _PROFILES[cpu].caps['insn'] for cpu, (_, _, kind) in SECTIONS.items()}
SEARCH_BYTES = 256 << 20
FIND_MIN_BYTES = 16                         # a run searched on its own holds at least this many bytes
FIND_BYTES = 32                             # what of a run is searched (the rest is checked by placement)
FIND_BUDGET = 128                           # searches of the disc at most
FIND_MISSES = 32                            # searches in a row that find nothing end the search
UnknownFormat = pp.UnknownFormat

# What `validate_record` enforces on top of the schema 3 check, as data (the form the site's builder reads, `tools/build_web_limits.py`):
# no layout; the disc (its SHA-256 is the disc's digest and the game id) and the player's BIOS (128 KiB), both hashed and always named;
# exactly the two 68000 sections, built by one engine; RAM instructions only (`insn`), each inside a window of its processor (the profile).
RECORD_RULES = {
    'layout': [],
    'sources': {'only': [DISC, BIOS], 'required': [DISC, BIOS], 'hashed': True, 'game': DISC, 'sizes': {BIOS: [BIOS_BYTES]}},
    'sections': {section: name for section, name, _ in SECTIONS.values()},
    'paths': {section: {'ram_code': {'shape': 'insn', 'srcs': [DISC, BIOS], 'requires': {BIOS: BIOS}}} for section, _, _ in SECTIONS.values()},
    'same_core': True,
}

# --- The engine identity (`cores`) ---------------------------------------------------------------------------
#
# A path is qualified for the revision of the engine that consumed it. The core moves whenever anything that decides what an observed
# instruction becomes moves: the pins of the engine (segacdrecomp, the Genesis recompiler and its 68000 core, whose decoder and step
# generator make the steps), the text of the native files that observe, generate and run them, and GENERATOR_REVISION for the Python that
# patches the engine and writes the steps' project. Python sources cannot be hashed as text in a packaged executable, so GENERATOR_SOURCES
# are pinned by tests/test_megacd_knowledge.py (tests/megacd_generator_pins.json): editing one without raising the revision fails the test.
# 1: the Mega-CD joins the base (13 December 2026). 2: the VDP drops a word sent under a read command (same day). 3: the six-button pad after its fourth pulse.
# 4: a VRAM fill takes its time (15 December 2026).
# 5: NEGX borrows whenever X is set (the shared state rule of megadrive_rules.py), and a word that is no 68000 instruction is the illegal
# instruction; TAS on memory loses its write on the console's 68000 (22 December 2026).
# 6: the program counter keeps its upper byte where a program sees it, and the Z80's bus is not granted while the Z80 is held in reset (27 December 2026).
# The parts of two shared native texts its engine takes join NATIVE_INPUTS in 5, and the modules its patches come from GENERATOR_SOURCES;
# tests/test_engine_inputs.py fails when a file the engine is built from is neither here nor named there with its reason.
GENERATOR_REVISION = 6
NATIVE_INPUTS = ('native/megacd_machine/megacd_machine.c', 'native/megacd_machine/megacd_machine.h', 'native/megacd_machine/megacd_steps.c',
                 'native/md_prefetch.inc', 'native/md_exception_decode.h')
GENERATOR_SOURCES = ('retrorecomp/megacd_build.py', 'retrorecomp/megacd_patches.py', 'retrorecomp/megacd_engine.py', 'retrorecomp/m68000_state_rules.py',
                     'retrorecomp/megadrive_rules.py')


def text_digest(name: str, root: Path | None = None) -> str:
    """SHA-256 of an input of the engine, line ends normalised; of a text the generator cuts, the part it takes."""
    from .megacd_engine import INSTRUCTION_WORDS
    from .paths import ASSETS
    from .pinned_text import ARITHMETIC_CLOCKS, input_digest
    parts = {'native/md_prefetch.inc': ARITHMETIC_CLOCKS, 'native/md_exception_decode.h': INSTRUCTION_WORDS}
    return input_digest((root or ASSETS) / name, parts.get(name))


@lru_cache(maxsize=1)
def engine_core() -> str:
    from .megacd_engine import GENESIS_REV, M68K_REV, SEGACD_REV
    native = hashlib.sha256(''.join(name + text_digest(name) for name in NATIVE_INPUTS).encode()).hexdigest()
    return hashlib.sha1(f'megacd-m68k:{GENERATOR_REVISION}:{SEGACD_REV}:{GENESIS_REV}:{M68K_REV}:{native}'.encode()).hexdigest()


def engine() -> str:
    """The `cores` string of the base for this converter: the machine's pins and the revision of our use of the paths, not our game stamp."""
    return engine_core()


# --- Records -------------------------------------------------------------------------------------------------

def source_facts(digest: str, disc_bytes: int, bios: bytes) -> dict:
    """The disc (the user bytes of its data track, and its digest) and the BIOS image."""
    return {DISC: {'bytes': disc_bytes, 'sha256': digest}, BIOS: {'bytes': len(bios), 'sha256': hashlib.sha256(bios).hexdigest()}}


def _block(rows) -> dict | None:
    """The `insn` block of one section's rows `(source, address, offset, length)`: one source, or both with the source's index first."""
    names = [name for name in (DISC, BIOS) if any(row[0] == name for row in rows)]
    if not names:
        return None
    if len(names) == 1:
        return pp._table_block('insn', [list(row[1:]) for row in rows], 3, names[0])
    return pp._table_block('insn', [[names.index(row[0]), *row[1:]] for row in rows], 4, sources=names)


def _assemble(identity: str, sources: dict, hints, core: str) -> dict:
    cpus = {}
    for cpu, (section, name, kind) in SECTIONS.items():
        rows = sorted({tuple(row) for path, row in hints if path == kind})
        block = _block(rows)
        cpus[section] = {'map': name, 'core': core, 'paths': {'ram_code': [block]} if block else {}}
    return {'schema': pp.SCHEMA, 'game': f'{SYSTEM}:{identity}', 'identity': {'system': SYSTEM, 'sources': sources, 'layout': {}},
            'cpus': cpus, 'devices': {}}


def rows(record) -> dict:
    """{kind name: [(source, address, offset, length)]} of a validated record."""
    out = {}
    for cpu, (section, _, kind) in SECTIONS.items():
        found = []
        for block in record['cpus'][section]['paths'].get('ram_code', ()):
            if 'srcs' in block:
                found += [(block['srcs'][row[0]], *row[1:]) for row in pp.decode_table(block['table'], 4, PATH_CAPS[kind])]
            else:
                found += [(block['src'], *row) for row in pp.decode_table(block['table'], 3, PATH_CAPS[kind])]
        out[kind] = found
    return out


def _hints(record) -> set:
    return {(kind, row) for kind, found in rows(record).items() for row in found}


def validate_record(record, identity: str | None = None) -> dict:
    """Strict numeric allowlist of one Mega-CD record (the schema 3 validator, then what is the Mega-CD's own), or ValueError."""
    try:
        pp.validate_game(record)
        if not isinstance(record, dict) or not record['game'].startswith(SYSTEM + ':'):
            raise ValueError('Not a Mega-CD record.')
        if identity is not None and record['game'] != f'{SYSTEM}:{identity}':
            raise ValueError('Mega-CD hints do not match their disc.')
        sources = record['identity']['sources']
        if record['identity']['layout'] != {} or set(sources) != {DISC, BIOS}:
            raise ValueError('Invalid Mega-CD layout.')
        if any('sha256' not in source for source in sources.values()):
            raise ValueError('A Mega-CD source states its SHA-256.')
        if record['game'] != f'{SYSTEM}:{sources[DISC]["sha256"]}':
            raise ValueError('A Mega-CD record is keyed by its disc.')
        if sources[BIOS]['bytes'] != BIOS_BYTES:
            raise ValueError('A Mega-CD BIOS is 128 KiB.')
        cpus = record['cpus']
        if set(cpus) != {section for section, _, _ in SECTIONS.values()} or record['devices']:
            raise ValueError('A Mega-CD record holds the sections of its two 68000 only.')
        if len({cpus[section]['core'] for section in cpus}) != 1:
            raise ValueError('The two sections of a Mega-CD record name one engine.')
        for section, name, _ in SECTIONS.values():
            paths = cpus[section]['paths']
            if cpus[section]['map'] != name or set(paths) - {'ram_code'} or len(paths.get('ram_code', ())) > 1:
                raise ValueError('A Mega-CD record holds RAM instructions only.')
            for block in paths.get('ram_code', ()):
                named = block.get('srcs') or [block.get('src')]
                if block.get('shape') != 'insn' or named not in ([DISC], [BIOS], [DISC, BIOS]):
                    raise ValueError('A Mega-CD row points into the wrong image.')
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError('Invalid Mega-CD record.') from error
    return record


def _image_sources(sources: dict) -> tuple:
    """What says two records are about the same images: the disc and the BIOS (BIOS rows of two images never mix)."""
    return sources.get(DISC), sources.get(BIOS)


@lru_cache(maxsize=None)
def records() -> PathRecords:
    """The machine's records: the common handling (`path_records`) with the Mega-CD's identity, engine, rules and rows."""
    return PathRecords(system=SYSTEM, cpu=SECTIONS[0][0], primary=_image_sources, engine=engine, validate_record=validate_record,
                       assemble=_assemble, hints=_hints)


def make_record(identity: str, disc_bytes: int, bios: bytes, hints=(), *, core: str | None = None) -> dict:
    """The schema 3 document of a disc: its data track and the BIOS, the engine, and the rows (`(kind, row)`)."""
    hints = {(kind, tuple(row)) for kind, row in hints}
    return validate_record(_assemble(identity, source_facts(identity, disc_bytes, bios), hints, core or engine()), identity)


# The common handling, bound to the machine (the names `knowledge.schema3_module` reads).
def record_engine(record) -> str: return records().record_engine(record)
def entry_set(record) -> set: return records().entry_set(record)
def same_images(first: dict, second: dict) -> bool: return records().same_images(first, second)
def rebuild(skeleton: dict, hints, *, core: str | None = None) -> dict: return records().rebuild(skeleton, hints, core=core)
def merged(identity: str, first: dict, second: dict) -> dict: return records().merged(identity, first, second)
def salvaged_record(identity: str, record) -> dict | None: return records().salvaged_record(identity, record)
def library_record(identity: str) -> dict | None: return records().library_record(identity)


# --- The player's own disc -----------------------------------------------------------------------------------------

def data_track(path, limit: int = SEARCH_BYTES) -> tuple[bytes, int]:
    """(the first `limit` user bytes of the disc's data track, the user bytes of the whole track). Read by blocks of sectors as the disc's
    digest reads them; ValueError (`psx_disc.DiscError`) when the disc cannot be read."""
    from . import megacd_disc
    disc = megacd_disc.open_disc(Path(path))
    try:
        track = disc.tracks[0]
        if track.mode not in ('MODE1/2048', 'MODE1/2352'):
            raise megacd_disc.DiscError(f'{Path(path).name}: the first track is not a MODE1 data track')
        total = track.length * USER
        stride, raw = track.source.stride, track.mode == 'MODE1/2352'
        unit = 2352 if raw else USER
        out = bytearray()
        sectors = min(track.length, -(-min(limit, total) // USER))
        for first in range(0, sectors, 256):
            n = min(256, sectors - first)
            data = track.source.read(track.offset + first * stride, (n - 1) * stride + unit)
            if not raw and stride == USER:
                out += data
            else:
                skip = 16 if raw else 0
                for i in range(n):
                    out += data[i * stride + skip:i * stride + skip + USER]
        return bytes(out[:limit]), total
    finally:
        disc.close()


# --- Observations to paths -----------------------------------------------------------------------------------------

def instruction(row: bytes):
    """(processor, address, bytes) of one 28-byte observation that is an instruction of a 68000 inside a window of its processor, else None."""
    if len(row) != SEEN.size:
        return None
    cpu, count, zero, address, *words = SEEN.unpack(row)
    profile = _PROFILES.get(cpu)
    if profile is None or zero or not 1 <= count <= 5 or address & 1 or any(words[count:]):
        return None
    raw = b''.join(word.to_bytes(2, 'big') for word in words[:count])
    if not pp._in_window(profile.windows, address, address + len(raw) - 1):
        return None
    return cpu, address, raw


def _find_even(image: bytes, needle: bytes) -> int:
    at = image.find(needle)
    while at != -1 and at & 1:
        at = image.find(needle, at + 1)
    return at


def _runs(pending: dict) -> list:
    """Runs of consecutive addresses of each processor, as (processor, address, bytes of the run, its first instruction), the longest first."""
    out = []
    for cpu, items in pending.items():
        current = None
        for address, raw in sorted(items):
            if current and address == current[1] + len(current[2]):
                current[2] += raw
            else:
                current = [cpu, address, bytearray(raw), raw]
                out.append(current)
    return sorted(((cpu, address, bytes(run), first) for cpu, address, run, first in out), key=lambda run: (-len(run[2]), run[0], run[1]))


def _place(image: bytes, pending: dict, cpu: int, delta: int, source: str, found: list) -> int:
    """Every pending instruction of `cpu` whose bytes are the image's at its address minus `delta` becomes a row of `source`."""
    placed = 0
    for address, raw in list(pending[cpu]):
        offset = address - delta
        if 0 <= offset and image[offset:offset + len(raw)] == raw:
            found.append((cpu, (source, address, offset, len(raw))))
            pending[cpu].discard((address, raw))
            placed += 1
    return placed


def translate(disc: bytes, bios: bytes | None, observed) -> tuple[set, dict]:
    """(hints `(kind, row)`, counts): the observed 28-byte rows as rows of the player's own disc (its first user bytes, `data_track`) and
    BIOS. Instructions in neither, and runs the bounded search does not reach, stay private and are counted."""
    pending, malformed, total = {cpu: set() for cpu in SECTIONS}, 0, 0
    for row in observed:
        found = instruction(row)
        if found is None:
            malformed += 1
            continue
        cpu, address, raw = found
        if (address, raw) not in pending[cpu]:
            pending[cpu].add((address, raw))
            total += 1
    hits: list = []
    bios_ok = bios is not None and len(bios) == BIOS_BYTES
    # The console's BIOS where it runs: its bytes at their own place (the window maps the image at $000000).
    for address, raw in list(pending[0]):
        if address < BIOS_BYTES and bios_ok and bios[address:address + len(raw)] == raw:
            hits.append((0, (BIOS, address, address, len(raw))))
            pending[0].discard((address, raw))
    # The disc: a few runs are searched, every pending instruction of the processor is placed by each difference found. The CD unit's BIOS
    # (unpacked into its program RAM) is never searched there.
    searches = differences = misses = 0
    for cpu, address, run, first in _runs(pending):
        if searches >= FIND_BUDGET or misses >= FIND_MISSES:
            break
        if len(run) < FIND_MIN_BYTES or cpu == 1 and address < SUB_BIOS_END or (address, first) not in pending[cpu]:
            continue
        searches += 1
        at = _find_even(disc, run[:FIND_BYTES])
        if at < 0:
            misses += 1
            continue
        misses, differences = 0, differences + 1
        _place(disc, pending, cpu, address - at, DISC, hits)
    # The BIOS copied into memory: runs found in the image (128 KiB, searched whole), then every instruction their difference places.
    in_bios_copies = 0
    if bios_ok:
        for cpu, address, run, first in _runs(pending):
            if len(run) < FIND_MIN_BYTES or (address, first) not in pending[cpu]:
                continue
            at = _find_even(bios, run[:FIND_BYTES])
            if at >= 0 and bios[at:at + len(run)][:FIND_MIN_BYTES] == run[:FIND_MIN_BYTES]:
                in_bios_copies += _place(bios, pending, cpu, address - at, BIOS, hits)
    out = {(SECTIONS[cpu][2], row) for cpu, row in hits}
    counts = {'observed': total, 'malformed': malformed, 'in_disc': sum(1 for _, row in out if row[0] == DISC),
              'in_bios': sum(1 for _, row in out if row[0] == BIOS), 'bios_copies': in_bios_copies,
              'private': sum(len(items) for items in pending.values()),
              'private_by_cpu': {SECTIONS[cpu][2]: len(items) for cpu, items in pending.items()},
              'searches': searches, 'differences': differences, 'searched_bytes': len(disc)}
    return out, counts


def promote(identity: str, disc: bytes, disc_bytes: int, bios: bytes, observed, *, previous: dict | None = None,
            played=()) -> tuple[dict, dict]:
    """(record, counts): the observed instructions as rows of the player's disc and BIOS, united with his previous record of the same disc
    and engine. The ceilings bound each section (`counts['truncated']`). `played`: the rows of `observed` that only play named (F12), whose
    fate `counts['play']` gives (tied to an image, or private)."""
    hints, counts = translate(disc, bios, observed)
    tied = {}
    for kind, (source, address, offset, length) in hints:
        tied.setdefault((KIND_CPU[kind], address), set()).add(bytes((disc if source == DISC else bios)[offset:offset + length]))
    play = [found for found in map(instruction, played) if found]
    in_images = sum(1 for cpu, address, raw in play if raw in tied.get((cpu, address), ()))
    counts['play'] = {'new': len(play), 'tied': in_images, 'private': len(play) - in_images}
    kept, truncated = set(), 0
    for kind, cap in PATH_CAPS.items():
        mine = sorted(row for name, row in hints if name == kind)
        truncated += max(0, len(mine) - cap)
        kept |= {(kind, row) for row in mine[:cap]}
    record = make_record(identity, disc_bytes, bios, kept)
    if previous:
        try:
            record = merged(identity, record, previous)
        except ValueError:
            pass                                   # the union is over a bound: this conversion's record alone
    now = rows(record)
    counts.update(truncated=truncated, paths={kind: len(found) for kind, found in now.items()}, raw_words_stored=False)
    return record, counts


# --- Paths to observations -----------------------------------------------------------------------------------------

def seen_row(cpu: int, address: int, raw: bytes) -> bytes:
    """One observation row (the 28 bytes of `Seen`) of an instruction."""
    words = [int.from_bytes(raw[n:n + 2], 'big') for n in range(0, len(raw), 2)]
    return SEEN.pack(cpu, len(words), 0, address, *words, *[0] * (10 - len(words)))


def expanded_rows(record: dict, path, bios: bytes | None, *, disc_reader=data_track) -> tuple[list, dict]:
    """The observation rows of a record, read from the player's own disc and BIOS, and what was left out and why. ValueError when the record
    is not for this disc. Local build input; it never leaves the process."""
    found = rows(record)
    sources = record['identity']['sources']
    wanted = [row for items in found.values() for row in items]
    end = max((offset + length for source, _, offset, length in wanted if source == DISC), default=0)
    disc, total = disc_reader(path, end) if end else (b'', sources[DISC]['bytes'])
    if total != sources[DISC]['bytes'] or len(disc) < end:
        raise ValueError('Mega-CD hints are for another disc.')
    out, left = [], {}
    same_bios = bios is not None and sources[BIOS]['sha256'] == hashlib.sha256(bios).hexdigest()
    for kind, items in found.items():
        cpu = KIND_CPU[kind]
        for source, address, offset, length in items:
            if source == BIOS and not same_bios:
                left['bios_rows'] = "another BIOS than this player's"
                continue
            image = disc if source == DISC else bios
            out.append(seen_row(cpu, address, image[offset:offset + length]))
    return out, left


def shared_rows(identity: str, path, bios: bytes | None, *, qualified=None, imported=None, library=None, disc_reader=data_track) -> tuple[set, dict]:
    """(rows, info): the observation rows of the qualified bank (its engine only), the player's library record and the imported bank for
    this disc (`path_records.PathRecords.gathered_rows`), and what each gave or why it was ignored."""
    found, info = records().gathered_rows(identity, lambda record: expanded_rows(record, path, bios, disc_reader=disc_reader),
                                          qualified=qualified, imported=imported, library=library)
    return set(found), info


# --- A conversion's use of the sharing (megacd_conversion) ---------------------------------------------------------

def receive(identity: str, path, bios: bytes | None) -> tuple[set, dict]:
    """Before the native steps are written: the rows the qualified bank, the player's library record and the imported bank give for this
    disc, so the build makes them native too (each step runs only when the words in memory are its own, and the routes are checked like
    any other). A machine out of the sharing receives nothing; a sharing failure never fails a conversion."""
    if SYSTEM not in pp.SHARED_SYSTEMS:
        return set(), {'shared': False}
    from . import knowledge
    try:
        found, info = shared_rows(identity, path, bios, qualified=knowledge.qualified_game(SYSTEM, identity),
                                  imported=knowledge.imported_game(SYSTEM, identity), library=library_record(identity))
    except (ValueError, OSError) as error:
        return set(), {'shared': True, 'error': str(error)[:200]}
    return found, {'shared': True, **info}


RECORD_SOURCE = "fresh reference runs of this conversion and the instructions the player's game ran on the interpreter in play (F12) that it made native"


def conclude(identity: str, path, bios: bytes | None, fresh: set, played: set, received: set, use: dict, z80_places: int, title: str) -> dict:
    """After every check passed: the record of this conversion's fresh observations and of what play named (`played`), united with the
    library's, written into the game's summary in the player's library, and the report's `knowledge` section. `shared` says whether the
    machine is in the sharing at all, not that this conversion shared anything."""
    from .systems import get_profile
    block = {'machine_status': get_profile(SYSTEM).status, 'shared': SYSTEM in pp.SHARED_SYSTEMS, 'use': dict(use),
             'received': {'offered': len(received), 'reached': len(received & fresh), 'added': len(received - fresh)}}
    if SYSTEM not in pp.SHARED_SYSTEMS:
        return block
    try:
        disc, total = data_track(path)
        record, counts = promote(identity, disc, total, bios, fresh | played, previous=library_record(identity), played=played - fresh)
        counts['play']['offered'] = len(played)
    except (ValueError, OSError) as error:      # psx_disc.DiscError is a ValueError: a sharing failure never fails a conversion
        return {**block, 'record_error': str(error)[:200]}
    counts['z80_places_private'] = z80_places
    records().write_library_record(identity, record, title=title, record_source=RECORD_SOURCE, record_counts=counts)
    return {**block, 'cores': engine(), 'record_sha256': record_digest(record), 'paths': counts['paths'], 'promotion': counts,
            'source': RECORD_SOURCE, 'received_are_not_shared_until_observed': True, 'raw_words_stored': False, 'fresh_validation_required': True}
