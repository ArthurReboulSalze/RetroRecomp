"""Numeric, ROM-free shared paths of a 68000 computer: RAM code tied to the player's own media, firmware code tied to the player's own
firmware image. No media byte, no firmware byte, no RAM word, no code.

The common part of the X68000 (disks and IPL), the Amiga (an install's files and the Kickstart) and the Atari ST (disks and TOS): a game loads
its program from the media into RAM and runs it there, and runs some of the firmware. To share what a conversion observed, the bytes are turned
into numbers about the player's own images:

* RAM code that comes from the media: the observed instructions of one run of consecutive addresses are searched, as one string of bytes, at
  an even offset of the media (the machine's own concatenation of its images). A run found there becomes one row `[address, offset, length]`
  of a `span`. Where each instruction of a span starts is not stored: it is decoded from the span's first words by the 68000 word-count
  table (`word_count`), and a span is made only when that decoding gives exactly the observed instructions.
* Firmware code: an observed firmware instruction is a row `[address, offset, length]` of the firmware image, valid only for a firmware with
  the SHA-256 the record states. Which observations are firmware instructions, and where they sit in the image, is the machine's
  (`MediaKnowledge.firmware_rows`).

A player with the same media rebuilds the bytes from the images they supplied and gets the same instructions. What cannot be tied to an image
(code unpacked, relocated or generated at run time) stays private: it is counted, never shared. A record is made only from the fresh reference
runs of a conversion that then passed every check (`promote`): never from feedback rows, never from the hints the conversion was offered.

One `MediaKnowledge` per machine holds what is the machine's: its names (system, memory map, the two source roles, the two path kinds), its
bounds, the words of its refusals, its engine identity and its firmware view. Nothing below names a machine. Cut out of `x68_knowledge` on
14 November 2026 without changing an X68000 outcome (tests/test_m68k_media_knowledge.py pins them); the same day set on `path_records`, the
schema 3 handling every machine shares (naming, comparing, uniting, salvaging and gathering records, the player's library record), keeping
here only what the firmware adds (the union, the rebuild and the expansion of its rows), again without changing an outcome.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from functools import lru_cache
import hashlib
from typing import Callable
import zlib

from . import path_profiles as pp
from .path_records import PathRecords, record_digest

LONGEST_INSTRUCTION = 16          # eight words, the bound of the observations
UnknownFormat = pp.UnknownFormat

# The number of words of an instruction from its first word, for the 65,536 first words: the table the Mega Drive recompiler's decoder writes
# (`decode --lengths`, `tools/x68000_native.py`), deflated. The X68000's engine identity names the decoder pin and tests/test_x68_knowledge.py
# compares it, byte for byte, with the table of the decoder when a compiler is present. The 68000's instruction lengths are those of the
# instruction set, the same on every machine that runs one.
_WORD_COUNTS = (
    'eNrt3O1ugjAYBeCUdvd/yyNRkw0pCOXrledk+7GMN3p8HGpD13WPpGe6SvIwpT/2z/Fr518/vuZzJWWYn+nb+zTD+50qeS/0'
    '/+Dl8+O/P3q+489/pd8W8/z584/o/zA7+/nTOs/f6z9/5/+7+89l7PyfFzzOtfn8Yd79+69ld4H/xPxc5vrvndbb32u+5f1T'
    'vsA8/9j+618/+2/+4f2jPP78+fPnz58/f/784/tn803rZ+UC8/xj+zetn/IL7+/8z58/f/78+fPnz/9O6y9XWf9Zdf3LBeb5'
    'x/Zv+fxf+IX3d/7nz58/f/78+fPnf4z/vebPzh7PX3787/v3f+z1a/z585+//dr1kHP797ea5+/9H//r9Ey1fY1l/ONP6zz/'
    'be7nxBGb9U9f+Px3/o/y/w/0119//fXXX3/99ddff/311z9O/1CLIHusq+ivv/7666+//vrrr7/++uuvv4iIiIiIiIhIsv/4'
    'zPlz/39dutX+V/78+fPnz58/f/78+fPnz59/TP/Mnz9//vz58+fPnz9//vz5i4iIiIiIiEhy/b/1H+t//Pnz58+fP3/+/Pnz'
    '58+fP3/7P/jz58+fP3/+/Pnz58+fP3/+1n/48+fPnz9//vz58+fPn7/9/2nn/QspJf31119//fXXX0REREREREREREREviS/'
    '475NaA=='
)


@lru_cache(maxsize=1)
def word_counts() -> bytes:
    data = zlib.decompress(base64.b64decode(''.join(_WORD_COUNTS)))
    if len(data) != 65536 or not all(1 <= n <= 8 for n in data):
        raise ValueError('Invalid MC68000 word-count table.')
    return data


def word_count(first_word: int) -> int:
    return word_counts()[first_word]


@dataclass(frozen=True)
class InstructionSet:
    """How long an instruction is, for the CPU a machine runs: `length(raw)` is the bytes of the instruction `raw` starts with (None when it
    cannot tell from those bytes), `longest` the bound of an instruction and of an observation. The 68000's lengths come from the first word
    alone (`MC68000`, every machine's default); a 68020's also read the extension words (`retrorecomp/m68020_lengths.py`)."""
    name: str
    longest: int
    length: Callable[[bytes], int | None]


def _length_68000(raw: bytes) -> int | None:
    return 2 * word_count(raw[0] << 8 | raw[1]) if len(raw) >= 2 else None


MC68000 = InstructionSet('68000', LONGEST_INSTRUCTION, _length_68000)


def instruction(words, isa: InstructionSet = MC68000) -> bytes | None:
    """The bytes of an observed instruction when they are one complete instruction of the CPU's lengths, else None."""
    if not isinstance(words, str) or len(words) % 4 or not 4 <= len(words) <= 2 * isa.longest:
        return None
    try:
        raw = bytes.fromhex(words)
    except ValueError:
        return None
    return raw if isa.length(raw) == len(raw) else None


def exact(words, isa: InstructionSet = MC68000) -> str | None:
    """The words of the instruction a window of observed words starts with, cut to its length by the CPU's lengths (a machine that observes
    a fixed window, the Amiga's 12 bytes, gives more than the instruction), or None when the window is malformed or shorter than it. The form
    `translate` and `received_use` compare."""
    if not isinstance(words, str) or len(words) % 4 or not 4 <= len(words) <= 2 * isa.longest:
        return None
    try:
        raw = bytes.fromhex(words)
    except ValueError:
        return None
    size = isa.length(raw)
    return raw[:size].hex() if size is not None and len(raw) >= size else None


def instructions_of_span(data: bytes, address: int, isa: InstructionSet = MC68000) -> list[tuple[int, str]]:
    """The (pc, words) of the instructions of a span's bytes, decoded from its first word; ValueError when the last one overruns."""
    out, position = [], 0
    while position < len(data):
        if position + 2 > len(data):
            raise ValueError('A span ends inside an instruction.')
        size = isa.length(data[position:position + isa.longest])
        if size is None or size > isa.longest or position + size > len(data):
            raise ValueError('A span ends inside an instruction.')
        out.append((address + position, data[position:position + size].hex()))
        position += size
    return out


def received_use(received, own) -> dict:
    """The report's `knowledge.received`, the same on every 68000 computer: of the instructions rebuilt from received paths (`offered`), those this
    conversion's own fresh reference runs observed too (`reached`: run and validated against the reference on its routes) and those made native
    only because a path named them (`added`: the routes did not run them, so they are checked by their guard alone when a player reaches them).
    `received` and `own` are sets of the same hashable form (the machine's `(pc, words)`, or its own key for firmware rows)."""
    received, own = set(received), set(own)
    return {'offered': len(received), 'reached': len(received & own), 'added': len(received - own)}


def _find_even(image: bytes, needle: bytes) -> int:
    at = image.find(needle)
    while at != -1 and at & 1:
        at = image.find(needle, at + 1)
    return at


def _slot(window: bytes) -> int:
    return (int.from_bytes(window, 'big') * 2654435761 >> 8) & 0xffffff


class Image:
    """The media and a cheap way to know that a string is NOT in them: an instruction that no even offset of the media begins is private, and
    finding that out by a search of the whole image costs milliseconds each (a game that unpacks its code has tens of thousands). Two tables
    built once: the 16-bit words found at even offsets, and a bit per 4-byte window at even offsets (hashed, so a hit may be a false alarm and is
    then searched; a miss is certain). The answer for one instruction is kept, many addresses carry the same bytes."""

    def __init__(self, data: bytes):
        self.data = data
        self.words = words = bytearray(65536)
        self.quads = quads = bytearray(1 << 24)
        for at in range(0, len(data) - 1, 2):
            words[data[at] << 8 | data[at + 1]] = 1
        for at in range(0, len(data) - 3, 2):
            quads[_slot(data[at:at + 4])] = 1
        self.kept: dict = {}

    def may_contain(self, raw: bytes) -> bool:
        if not self.words[raw[0] << 8 | raw[1]]:
            return False
        return len(raw) < 4 or bool(self.quads[_slot(raw[:4])])

    def find(self, raw: bytes) -> int:
        """The first even offset of `raw` in the media, -1 when there is none (the same answer is not searched twice)."""
        if raw not in self.kept:
            self.kept[raw] = _find_even(self.data, raw) if self.may_contain(raw) else -1
        return self.kept[raw]

    def find_run(self, blob: bytes) -> int:
        return _find_even(self.data, blob) if self.may_contain(blob) else -1


def _longest(image: Image, raws: list, start: int) -> tuple[int, int]:
    """(how many instructions from `start` on begin a string found in the image, where), (0, -1) when not even the first does."""
    if image.find(raws[start]) < 0:
        return 0, -1
    count = len(raws) - start
    at = image.find_run(b''.join(raws[start:]))
    if at >= 0:
        return count, at
    low, high, best = 1, count - 1, (1, image.find(raws[start]))
    while low <= high:
        middle = (low + high) // 2
        at = image.find_run(b''.join(raws[start:start + middle]))
        if at >= 0:
            best, low = (middle, at), middle + 1
        else:
            high = middle - 1
    return best


@dataclass(frozen=True)
class Words:
    """The words a machine's refusals and notes use (they reach the reports: `shared_rows` names why a record was ignored)."""
    machine: str                 # 'X68000'
    article: str                 # 'an' (an X68000, an Amiga, an Atari ST)
    media_set: str               # 'disk set': the thing a record's game identity names
    media_plural: str            # 'disks': what the media of another player is ('hints are for other disks')
    firmware: str                # 'IPL'
    firmware_article: str        # 'an' (an IPL, a Kickstart, a TOS)
    firmware_size: str           # '128 KiB': what a firmware source must hold

    @property
    def a_machine(self) -> str:
        return f'{self.article} {self.machine}'

    @property
    def an_machine(self) -> str:
        return f'{self.article.capitalize()} {self.machine}'


class MediaKnowledge(PathRecords):
    """The shared paths of one 68000 computer. Every function of an `x68_knowledge`-like module is a method here or of `PathRecords`; the
    machine's module binds them to its names. The bounds are attributes (a test may lower one)."""

    def __init__(self, *, system: str, memory_map: str, media: str, firmware: str, firmware_sizes: tuple, firmware_window: tuple,
                 ram_limit: int, span_limit: int, firmware_limit: int, span_bytes: int, anchor_bytes: int, span_path: str,
                 firmware_path: str, format: int, formats: tuple, words: Words, engine: Callable[[], str],
                 firmware_view: Callable[[bytes | None], bytes | None], firmware_rows: Callable, isa: InstructionSet = MC68000):
        super().__init__(system=system, cpu='m68k', primary=media, engine=engine)
        self.system, self.memory_map, self.media, self.firmware = system, memory_map, media, firmware
        self.firmware_sizes, self.firmware_window, self.ram_limit = tuple(firmware_sizes), tuple(firmware_window), ram_limit
        self.span_limit, self.firmware_limit, self.span_bytes, self.anchor_bytes = span_limit, firmware_limit, span_bytes, anchor_bytes
        self.span_path, self.firmware_path, self.format, self.formats = span_path, firmware_path, format, tuple(formats)
        self.words, self._engine, self._firmware_view, self._firmware_rows = words, engine, firmware_view, firmware_rows
        self.isa = isa                # the CPU's instruction lengths (the 68000's unless the machine runs another)
        # The record's layout: `{'format': n}` for a machine whose record carries its own format number (the X68000), `{}` for one whose
        # `path_profiles` layout is empty (`format=None`, as the Game Boy Advance's): a later format then needs a layout of its own there.
        self.layout = {'format': format} if format is not None else {}

    # --- Bounds ---------------------------------------------------------------------------------------------

    @property
    def path_caps(self) -> dict:
        """The ceiling of each kind of path, by the name `entry_set` gives it (the form every schema 3 module exposes)."""
        return {self.span_path: self.span_limit, self.firmware_path: self.firmware_limit}

    # --- Images ---------------------------------------------------------------------------------------------

    def source_facts(self, media: bytes, firmware: bytes | None = None) -> dict:
        facts = {self.media: {'bytes': len(media), 'sha256': hashlib.sha256(media).hexdigest()}}
        if firmware is not None:
            facts[self.firmware] = {'bytes': len(firmware), 'sha256': hashlib.sha256(firmware).hexdigest()}
        return facts

    # --- Records (schema 3 documents) -----------------------------------------------------------------------

    def _blocks(self, span_rows, firmware_rows) -> dict:
        paths = {}
        if span_rows:
            paths['spans'] = [pp._table_block('span', span_rows, 3, self.media)]
        if firmware_rows:
            paths['ram_code'] = [pp._table_block('insn', firmware_rows, 3, self.firmware)]
        return paths

    def _assemble(self, identity: str, sources: dict, span_rows, firmware_rows, core: str) -> dict:
        span_rows = sorted({tuple(row) for row in span_rows})
        firmware_rows = sorted({tuple(row) for row in firmware_rows})
        return {'schema': pp.SCHEMA, 'game': f'{self.system}:{identity}',
                'identity': {'system': self.system, 'sources': sources, 'layout': dict(self.layout)},
                'cpus': {'m68k': {'map': self.memory_map, 'core': core, 'paths': self._blocks(span_rows, firmware_rows)}},
                'devices': {}}

    def make_record(self, identity: str, media: bytes, firmware: bytes | None, span_rows=(), firmware_rows=(), *, core: str | None = None) -> dict:
        """The schema 3 document of the media: its sources (sizes and hashes of the media and of the firmware when it holds firmware rows),
        the engine, and the rows. Rows are `[address, offset, length]`; duplicates are removed and the order is the sorted one, so equal
        hints give equal documents."""
        facts = self.source_facts(media, firmware if firmware_rows else None)
        return self._assemble(identity, facts, span_rows, firmware_rows, core or self.engine())

    def validate_record(self, record, identity: str | None = None) -> dict:
        """Strict numeric allowlist of one record (the schema 3 validator, then what is the machine's own), or ValueError (`UnknownFormat`
        for a format this converter cannot read)."""
        w = self.words
        if (self.format is not None and isinstance(record, dict) and isinstance(record.get('identity'), dict)
                and isinstance(record['identity'].get('layout'), dict)):
            version = record['identity']['layout'].get('format', 1)
            if type(version) is int and version not in self.formats and 1 <= version <= 255:
                raise UnknownFormat(f'{w.machine} record of an unknown format.')
        try:
            pp.validate_game(record)
            if not isinstance(record, dict) or not record['game'].startswith(self.system + ':'):
                raise ValueError(f'Not {w.a_machine} record.')
            if identity is not None and record['game'] != f'{self.system}:{identity}':
                raise ValueError(f'{w.machine} hints do not match their {w.media_set} identity.')
            sources = record['identity']['sources']
            if record['identity']['layout'] != self.layout or self.media not in sources or not set(sources) <= {self.media, self.firmware}:
                raise ValueError(f'Invalid {w.machine} layout.')
            if any('sha256' not in source for source in sources.values()):
                raise ValueError(f'{w.an_machine} source states its SHA-256.')
            # The media is made of whole words (each part padded to an even length, or disks of whole sectors).
            if sources[self.media]['bytes'] & 1:
                raise ValueError(f'{w.an_machine} {w.media_set} has an odd size.')
            if self.firmware in sources and sources[self.firmware]['bytes'] not in self.firmware_sizes:
                raise ValueError(f'{w.an_machine} {w.firmware} has {w.firmware_size}.')
            if set(record['cpus']) != {'m68k'} or record['devices']:
                raise ValueError(f'{w.an_machine} record lists its 68000 section.')
            paths = record['cpus']['m68k']['paths']
            if set(paths) - {'spans', 'ram_code'}:
                raise ValueError(f'{w.an_machine} record holds RAM spans and {w.firmware} instructions only.')
            for kind, source in (('spans', self.media), ('ram_code', self.firmware)):
                for block in paths.get(kind, ()):
                    if block.get('src') != source or (source == self.firmware and self.firmware not in sources):
                        raise ValueError(f'{w.an_machine} block points into the wrong image.')
            spans, firmware_rows = self.rows(record)
            # Media code runs in RAM and firmware code in the firmware window, nowhere else (the profile's windows also hold the other).
            if any(address + length > self.ram_limit for address, _, length in spans):
                raise ValueError(f'{w.an_machine} span is outside the RAM.')
            low, end = self.firmware_window
            if any(address < low or address + length > end for address, _, length in firmware_rows):
                raise ValueError(f'{w.an_machine} {w.firmware} row is outside the {w.firmware} window.')
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError(f'Invalid {w.machine} record.') from error
        return record

    def rows(self, record) -> tuple[list, list]:
        """(span rows, firmware rows) of a validated record."""
        out = {'spans': [], 'ram_code': []}
        section = record['cpus']['m68k']
        profile = pp.PROFILES[('m68k', section['map'])]
        for kind in out:
            for block in section['paths'].get(kind, []):
                width = len(pp.SHAPES[block['shape']][1])
                out[kind] += [tuple(row) for row in pp.decode_table(block['table'], width, profile.caps[block['shape']])]
        return out['spans'], out['ram_code']

    def hints(self, record) -> set:
        """Every path of a record as `(kind name, row)`: its spans and its firmware rows (`entry_set` reads them)."""
        spans, firmware_rows = self.rows(record)
        return {(self.span_path, row) for row in spans} | {(self.firmware_path, row) for row in firmware_rows}

    def rebuild(self, skeleton: dict, hints, *, core: str | None = None) -> dict:
        """A record of the skeleton's images holding exactly `hints` (as `entry_set` names them)."""
        spans = [row for name, row in hints if name == self.span_path]
        firmware_rows = [row for name, row in hints if name == self.firmware_path]
        sources = skeleton['identity']['sources']
        if not firmware_rows:
            sources = {name: value for name, value in sources.items() if name != self.firmware}
        return self.validate_record(self._assemble(skeleton['game'].split(':', 1)[1], sources, spans, firmware_rows,
                                                   core or self.record_engine(skeleton)))

    def _union(self, identity: str, first: dict, second: dict) -> dict:
        """The union of two records of one media and engine (`PathRecords.merged` keeps the current engine's record otherwise). The media
        paths are united; the firmware paths only when both records were made with the same firmware (a record keeps the firmware paths it
        has, the first's when both have some for different firmware). ValueError when the union exceeds a bound."""
        spans = set(self.rows(first)[0]) | set(self.rows(second)[0])
        firmware_first, firmware_second = self.rows(first)[1], self.rows(second)[1]
        facts_first, facts_second = first['identity']['sources'].get(self.firmware), second['identity']['sources'].get(self.firmware)
        if not firmware_first and firmware_second:
            chosen, firmware_rows = facts_second, firmware_second
        elif firmware_first and firmware_second and facts_first == facts_second:
            chosen, firmware_rows = facts_first, set(firmware_first) | set(firmware_second)
        else:
            chosen, firmware_rows = facts_first, firmware_first
        sources = {self.media: first['identity']['sources'][self.media], **({self.firmware: chosen} if firmware_rows and chosen else {})}
        return self.validate_record(self._assemble(identity, sources, spans, firmware_rows if sources.get(self.firmware) else (),
                                                   self.record_engine(first)))

    # --- Observations to paths ------------------------------------------------------------------------------

    def translate(self, media: bytes, firmware: bytes | None, variants, spans) -> tuple[list, list, dict]:
        """Paths for the observations of the fresh reference runs that sit in the player's own images.

        `variants` are the observed `{'pc', 'words'}` rows; `spans` is what the machine's `firmware_rows` reads its firmware observations
        from. Returns the sorted span rows (media), the sorted firmware rows and the counts: observed, tied to an image (a ceiling) and anchored
        (in a long enough span), kept private (and why). Nothing but numbers is returned."""
        ram, other, malformed = {}, 0, 0
        for row in variants:
            pc = row.get('pc') if isinstance(row, dict) else None
            raw = instruction(row.get('words'), self.isa) if isinstance(row, dict) else None
            if type(pc) is not int or pc & 1 or raw is None:
                malformed += 1
            elif 0 <= pc and pc + len(raw) <= self.ram_limit:
                ram.setdefault(pc, set()).add(raw)
            else:
                other += 1
        # Runs of consecutive addresses: the next instruction starts where the last one ends.
        span_rows, tied, anchored, private, run = [], 0, 0, 0, []
        image = Image(media)

        def close():
            nonlocal tied, anchored, private
            raws = [raw for _, raw in run]
            start = 0
            while start < len(run):
                count, at = _longest(image, raws, start)
                if not count:
                    private += 1
                    start += 1
                    continue
                length = sum(len(raw) for raw in raws[start:start + count])
                span_rows.append((run[start][0], at, length))
                tied += count
                anchored += count if length >= self.anchor_bytes else 0
                start += count
            run.clear()

        for pc, raw in sorted((pc, raw) for pc, raws in ram.items() for raw in raws):
            if run and pc == run[-1][0] + len(run[-1][1]):
                run.append((pc, raw))
            else:
                close()
                run.append((pc, raw))
        close()
        firmware_rows, firmware_seen, firmware_private = self._firmware_rows(firmware, spans)
        span_rows, firmware_rows = sorted(set(span_rows)), sorted(set(firmware_rows))
        # `tied` is a ceiling: an instruction counts when its bytes sit at an even offset of the media, and a short one (two bytes) sits
        # somewhere by chance; `anchored` counts only those in a span of at least `anchor_bytes` bytes, the instructions that really come from
        # the media. Both are shared.
        counts = {'ram': {'observed': sum(len(v) for v in ram.values()), 'tied': tied, 'anchored': anchored, 'private': private, 'spans': len(span_rows)},
                  'other_windows': {'observed': other, 'tied': 0, 'private': other},
                  'malformed': malformed,
                  self.firmware: {'observed': firmware_seen, 'tied': len(firmware_rows), 'private': firmware_private}}
        return span_rows, firmware_rows, counts

    def promote(self, identity: str, media: bytes, firmware: bytes | None, variants, spans, *, previous: dict | None = None) -> tuple[dict, dict]:
        """(record, counts) from the fresh reference runs of a verified conversion. `previous` is the library's record of these very media
        and engine; its media paths are kept (and its firmware paths when the firmware is the same). The record holds no media byte, no
        firmware byte, no RAM word and no code. The limits bound each block (`counts['truncated']`)."""
        span_rows, firmware_rows, counts = self.translate(media, firmware, variants, spans)
        if previous and not isinstance(previous, dict):
            previous = None
        if previous:
            try:
                self.validate_record(previous, identity)
                facts = self.source_facts(media)
                if previous['identity']['sources'][self.media] == facts[self.media] and self.record_engine(previous) == self.engine():
                    held_spans, held_firmware = self.rows(previous)
                    span_rows = sorted(set(span_rows) | set(held_spans))
                    if firmware is not None and previous['identity']['sources'].get(self.firmware) == self.source_facts(media, firmware)[self.firmware]:
                        firmware_rows = sorted(set(firmware_rows) | set(held_firmware))
            except ValueError:
                pass
        covered = 0
        kept = []
        for row in span_rows:
            covered += row[2]
            if covered > self.span_bytes or len(kept) >= self.span_limit:
                break
            kept.append(row)
        counts['truncated'] = len(kept) < len(span_rows) or len(firmware_rows) > self.firmware_limit
        record = self.make_record(identity, media, firmware, kept, firmware_rows[:self.firmware_limit])
        self.validate_record(record, identity)
        counts['paths'] = {'ram_spans': len(self.rows(record)[0]), self.firmware: len(self.rows(record)[1])}
        counts['raw_words_stored'] = False
        return record, counts

    # --- Paths to observations ------------------------------------------------------------------------------

    def expanded_rows(self, record: dict, media: bytes, firmware: bytes | None) -> tuple[list, dict]:
        """Observation rows `(pc, words)` rebuilt from the player's own images, in the form the generator reads, and what was left out.
        ValueError when the record is not for exactly this media. The firmware rows are used only for the very firmware the record states.
        Local build input; it never leaves the process."""
        w = self.words
        self.validate_record(record)
        sources = record['identity']['sources']
        if sources[self.media] != self.source_facts(media)[self.media]:
            raise ValueError(f'{w.machine} hints are for other {w.media_plural}.')
        spans, firmware_rows = self.rows(record)
        out, left = [], {}
        for address, offset, length in spans:
            out += instructions_of_span(media[offset:offset + length], address, self.isa)
        if firmware_rows:
            view = self._firmware_view(firmware)
            if firmware is None or sources.get(self.firmware) != self.source_facts(media, firmware).get(self.firmware):
                left[self.firmware] = f'another {w.firmware}'
            elif view is None:
                left[self.firmware] = f'{w.firmware_article} {w.firmware} that is not mapped as the file is'
            else:
                out += [(address, bytes(view[offset:offset + length]).hex()) for address, offset, length in firmware_rows]
        return out, left

    def shared_rows(self, identity: str, media: bytes, firmware: bytes | None, *, qualified=None, imported=None, library=None) -> tuple[list, dict]:
        """(rows, info): the guidance of the shared and library records for this media, expanded from its images.

        Three sources, counted apart: the qualified bank (used only for the engine that qualified it), the player's own library record, and
        the imported bank (other players' paths, whatever their engine, which guide discovery and are rechecked like everything else). The
        rows are build input only: they are never added to the private observations a conversion keeps. `info` says what each gave and what
        was ignored and why."""
        return self.gathered_rows(identity, lambda record: self.expanded_rows(record, media, firmware), qualified=qualified,
                                  imported=imported, library=library, validate=False, unique=False)

