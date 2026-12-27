"""Numeric, ROM-free CPS-1 and CPS-2 paths for one exact romset: no ROM byte, no RAM word, no code.

Both boards share this logic; the `system` keyword of each function says which one (`cps1` by default; `cps2_knowledge.py` binds `cps2`). A CPS-2
record points into the decrypted program image (the one the translated code is built from) and its section maps are `cps2` and `cps2-sound`.

CPS-1 is supported since 1.6.6 and still the experimental tier of the shared base, so its paths are shared as such: a path is qualified only for
the engine revision (`cores`) that validated it, the record carries its own format number, and the whole
sharing can be withdrawn with one line (`path_profiles.EXPERIMENTAL_SHARED`).

What is shared. The 68000 program ROM and the Z80 sound ROM are translated whole, so the only paths a CPS-1
game has are the instructions it ran from RAM (68000 work RAM at 0xFF0000, Z80 sound RAM at 0xD000): code the
game copied there, or code it built. The reference runs of a conversion see all of it. To share one, its
bytes are turned into numbers about the player's own ROM images, exactly as Neo Geo does
(`neogeo_codegen.generate`, `neogeo_knowledge.numeric_record`):

* 68000: the bytes of the instruction alone (its length comes from the generator's own decoder, so the
  neighbouring words of the observed window, which are other data, are left out) are searched at an even offset of
  the assembled program image: row `[address, offset, length]`.
* Z80: the instruction's structural bytes (`megadrive_z80.opcode_key`: opcodes and prefixes, never operands) are
  searched at any offset of the assembled sound image: row `[address, offset, 4, mask]`.

A player with the same romset rebuilds the bytes from the ROMs they supplied and gets the same instructions.
An observation whose bytes are not in those images (code unpacked or generated at run time, or run from
graphics RAM as Street Fighter II' Champion Edition does; the native code guards it like work-RAM code, from the
player's private observations) cannot be tied to a ROM and **stays private**: it is counted, never shared.

Promotion. A record is made only from the fresh reference runs of a conversion that then passed every check
(`promote`, `cps1_conversion`): never from feedback rows, never from the hints the conversion was offered.

Feedback kind 14 (a ROM instruction the native code did not cover) is recorded by the game and read by nobody
on purpose: the program ROM is swept whole, so a ROM position that is interpreted is one the decoder rejects,
and no path can change that. It is diagnostic only; it is never shared or promoted. Kinds 15 and 16 (work-RAM and
sound-RAM code met while playing) are the player's private build hints; they are not persisted.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

from . import path_profiles as pp
from .paths import ASSETS
from .pinned_text import ARITHMETIC_CLOCKS, input_digest

SYSTEM = 'cps1'
# What differs between the two boards: the label of messages, the two section maps, the image the 68000 rows point into, the catalogue.
BOARDS = {'cps1': {'label': 'CPS-1', 'm68k_map': 'cps1', 'z80_map': 'cps1-sound', 'program': 'maincpu.bin'},
          'cps2': {'label': 'CPS-2', 'm68k_map': 'cps2', 'z80_map': 'cps2-sound', 'program': 'maincpu-op.bin'}}
# Version of the record. It is `layout.format` of the schema 3 document. A reader skips (never refuses) a
# record of a format it does not know; a format that changes keeps a function here that reads the old one.
FORMAT = 1
FORMATS = (1,)
RAM_BASE = 0xff0000
RAM_BYTES = 0x10000
Z80_RAM = (0xd000, 0xd800)
ROW_LIMIT = 4096                  # the profiles' cap, and the generator's own bound on observed RAM variants
LONGEST_INSTRUCTION = 10          # 68000: five words
# The ceiling of each kind of path, by the name `entry_set` gives it (the one form every schema 3 module exposes: the site's base builder reads
# it instead of a name of its own). ROW_LIMIT stays for what still reads it.
PATH_CAPS = {'m68k_ram': ROW_LIMIT, 'z80_ram': ROW_LIMIT}

# --- The engine identity (`cores`) ---------------------------------------------------------------------------
#
# A path is qualified for the revision of the engine that consumed it. The two section cores below are
# 40-digit digests that move whenever anything that decides what a RAM path becomes moves:
#   * the pins of the code the translation is built from (the Mega Drive recompiler's semantics and decoder,
#     the Geolith 68000 and Z80 cores);
#   * the text of the native files that guard and run it (hashed here, line ends normalised);
#   * GENERATOR_REVISION, for the Python that generates it. Python sources cannot be hashed as text in a packaged
#     executable (and a bytecode hash differs between Python versions, which would split the players), so
#     GENERATOR_SOURCES are pinned by tests/test_cps1_knowledge.py: editing one without raising the revision
#     fails the test. Raise GENERATOR_REVISION whenever the generator, the guards or the semantics change in a
#     way a RAM path could notice. A new revision makes every qualified path "waiting" again for it.
# 2: cps1_build.state_config also writes the compatibility key of the 1.5.6 quick states (27 October 2026). Nothing a RAM
# path could notice moved; the revision is raised because the pin covers the whole file, and no CPS-1 path was qualified
# yet, so no qualification is lost.
# 3: cps1_build.state_config no longer writes the compatibility keys of the 1.4.1 and 1.5.6 quick states (28 October
# 2026: backward compatibility is owed to the previous release only). Same reason, same cost: nothing a RAM path could
# notice moved.
# 4: cps1_build.state_config writes the compatibility key of the 1.6.0 quick states (28 October 2026, release 1.6.1:
# backward compatibility is owed to the previous release only). Same reason, same cost: nothing a RAM path could
# notice moved.
# 5: cps1_build.state_config writes the compatibility key of the 1.6.1 quick states and drops the 1.6.0 one (28 October
# 2026, 1.6.2 state-key rollover: backward compatibility is owed to the previous release only). Same reason, same cost:
# nothing a RAM path could notice moved.
# 6: two changes of 1.6.3 share the revision. cps1_build writes its files and patches the pinned sources through
# conversion_common (P5b: the shared helpers replace the local copies); its generated files are byte for byte those of
# revision 5 (A/B on a real conversion). retrorecomp.m68000 corrects ROXL/ROXR with a register count of zero (C takes X)
# and ASL.L by 31 (29 October 2026); a RAM path can notice that, so every qualified path waits for this revision. The
# shipped snapshot holds no qualified CPS-1 path, so nothing is lost today.
# Still 6 (29 October 2026, 1.6.3 state-key rollover): cps1_build.state_config now writes the compatibility key of the
# 1.6.2 quick states and drops the 1.6.1 one, which edits a pinned generator source again. Revision 6 has not shipped,
# so no path was qualified by the code between the edits, and the edit changes nothing a RAM path could notice (the
# serialized bytes and the generated files are the same): the revision is not raised a seventh time, the pins follow.
# 7: the 68000 native code also guards instructions run from graphics RAM (Street Fighter II' Champion Edition runs a
# loop there): `cps1_codegen` generates them from the library's `m68k_gfx` observations and `cps1_machine.c`/`cps1_native.c`
# look them up. A work-RAM path is unchanged, but the pin covers the whole generator, so every qualified path waits
# for this revision. The shipped snapshot holds no qualified CPS-1 path, so nothing is lost today.
# Still 7 (29 October 2026, 1.6.4 state-key rollover): cps1_build.state_config no longer writes the compatibility key of
# the 1.6.2 quick states, which edits a pinned generator source once more. Revision 7 has not shipped, no path was
# qualified by the code between the edits, and the edit changes nothing a RAM path could notice (the generated files are
# the same; the CPS-1 quick state of 1.6.4 is another format, magic CPS1S002, and the 1.6.3 key is not carried): the
# revision is not raised an eighth time, the pins follow.
# 8: the Z80 interrupt mode 0 opcode supplied by the interrupting device runs on the reference core and is now counted as
# an interpreted Z80 instruction (it was not, unlike on the Neo Geo; 1.6.5). The generated code and the RAM paths are the
# same; the revision is raised because the pin covers the whole generator. The shipped snapshot holds no qualified CPS-1
# path, so nothing is lost today.
# 9: the pinned Geolith Z80 is corrected in the converter's copy (`neogeo_z80.FIXES`: WZ of the IX/IY loads and of IN r,(C), X and Y
# of IN r,(C), LD A,I, LD A,R and of the repeating block instructions, the port address and flags of OUTI/OUTD, CPIR/CPDR WZ, RETI
# restoring IFF1, the undocumented ED encodings), so the translated Z80 bodies change for those opcodes (1 November 2026, 1.6.6). No
# CPS-1 path was qualified, so nothing is lost today.
# 10: the CPS-1.5 (QSound) boards' Kabuki Z80 (`retrorecomp/cps1_kabuki.py`, 2 November 2026): a board with an opcode image reads
# instruction bytes from it, the generator takes the instruction form from it, and `cps1_build` patches the core for it. The
# generated code of a board without a Kabuki is byte for byte that of revision 9 (checked by generating the same set on both
# trees); the revision is raised because the pins cover the whole generator and the native files changed. No CPS-1 path was
# qualified, so nothing is lost today.
# 11: `cps1_build._engine` copies the Geolith Musashi `m68kops.c` through `musashi_fixes.adapt_musashi_ops` (3 November 2026: the flags of a
# divide overflow, DIVS of 0x80000000 by -1, the flags and clocks of CHK, line F on F620-F627). Only the interpreter (the fresh reference
# and the counted fallback) changes, and only on those cases: the generated code, traces and pictures of 1941 are identical to revision 10
# (tools/ab_conversion.py); the revision is raised because the pins cover the whole file. No CPS-1 path was qualified, so nothing is lost today.
# 12: the translated 68000 steps take the Mega Drive's state rules for `LINK A7`, `UNLK A7` and `NEGX` (`m68000_state_rules`, applied by
# `cps1_codegen` after `adapt_semantics`, 3 November 2026: the independent vectors of m68k-groups), and Musashi pushes A7 as it was for
# `LINK A7`. The generated code changes only for those three instructions; the two modules that hold the rules are pinned with the generator.
# On 1941 the traces and pictures are identical to revision 11 (A/B of 3 November 2026). No CPS-1 path was qualified, so nothing is lost today.
# 13: the CPS-2 board (5 November 2026): a board with a decrypted program image (`maincpu-op.bin`) translates that image, and its translated
# PC-relative operand reads go through the instruction-fetch view (`adapt_decrypted_reads`). The generated code of every other board is
# byte for byte that of revision 12 (checked by generating the same sets on both trees); the revision is raised because the pins cover the
# whole generator. No CPS-1 path was qualified, so nothing is lost today.
# 14: ABCD, SBCD and NBCD on bytes that are not two decimal digits (13 November 2026, the Mega Drive's G10 study; Arthur's direction: follow the independent
# model Moira on the four 68000 machines): the translated steps take the three new state rules of `m68000_state_rules` (two helpers and the three call
# sites), and Musashi's twenty decimal handlers take the same arithmetic (`musashi_fixes`), so the two paths agree and the 22 decimal vectors of
# m68k-groups pass. The generated code changes only for those three instructions; V follows Moira too (the five flags). The shipped snapshot holds no
# qualified CPS-1 path, so nothing is lost today.
# 15: the generated CPS project asks for C11 for real (`set(CMAKE_C_STANDARD_REQUIRED ON)` in cps1_build.CMAKE_HEAD), as the page-aligned machine struct of
# 1.9.0 needs `_Alignas`; the translated code and its results are unchanged (A/B of 20 November 2026, Final Fight, Warriors of Fate, 19XX). The pins cover the
# whole generator, so the revision is raised.
# 16: the next release's inputs (28 November 2026): the service switch of the CPS-1.5's test menu (a row of the switch table and the IN0 bit in
# native/cps1_machine.c), then, before any release, the CPS-2 spinner, paddle and single-board sets (board lines, a switch row). The translated
# code is unchanged; the revision is raised because the pins cover the whole generator.
# 17: the step index's maps (ROM, RAM chains, graphics keys) are written by retrorecomp/dense_tables.py (4 December 2026, table slimming): the
# narrowest type and pages where they pay, read through `name_at()`. Which step a position finds is unchanged, and so is every translated step;
# the revision is raised because the pins cover the whole generator, and dense_tables.py joins the pinned sources.
# 18: megadrive_z80.py's variants name their body by a number into one table, and its offsets go through dense_tables (4 December 2026,
# table slimming). The body run for each fetch is unchanged. A revision of its own, so that lead/wave3 never holds two generator states at 17.
# 19: the review of the shared 68000 chain (22 December 2026): NEGX borrows whenever X is set (it cleared C and X on a zero operand, where
# Musashi sets them); every word that is no 68000 instruction decodes as the illegal instruction.
# The adapters' anchors are strict (same text generated), and the small shared helpers come from pinned_text.py (same text generated).
# 20: the words that are no instruction (illegal, line A, line F) share one step body, which reads the word from the descriptor of its step
# (22 December 2026). The vector, the frame and the clocks are the same; the revision is raised because the pins cover the whole generator.
# 24 December 2026, revision kept: cps1_build.py copies two more headers beside the save file's (save_read.h, save_set_aside.h); no generated text
# is made from that list (19XX: every translated file is the same before and after).
# 25 December 2026, revision kept: save_set_aside.c joins that list and the link line of the game. The other lines of cps1_build.py, which write the
# translated files, are untouched.
GENERATOR_REVISION = 20
# native/md_prefetch.inc is the source of the generated cps1_arithmetic.c (cps1_codegen._semantics cuts the
# multiply/divide timing out of it), so it decides what a RAM path becomes like the CPS-1 files do; that part alone is hashed.
# The decoder (neogeo_decode.c and the decode rules it includes), the helpers every step includes and the reference's configuration
# joined in 19. tests/test_engine_inputs.py fails when a file the engine is built from is neither here nor named there with its reason.
NATIVE_INPUTS = ('native/cps1_native.c', 'native/cps1_native.h', 'native/cps1_z80_native.h',
                 'native/cps1_machine.c', 'native/cps1_machine.h', 'native/cps1_cps2_board.inc', 'native/md_prefetch.inc',
                 'native/md_exception_decode.h', 'native/neogeo_decode.c', 'native/m68000_state_helpers.h', 'native/cps1_m68kconf.h')
GENERATOR_SOURCES = ('retrorecomp/cps1_codegen.py', 'retrorecomp/cps1_build.py', 'retrorecomp/cps1_kabuki.py', 'retrorecomp/m68000.py',
                     'retrorecomp/neogeo_codegen.py', 'retrorecomp/neogeo_z80.py', 'retrorecomp/megadrive_z80.py',
                     'retrorecomp/m68000_state_rules.py', 'retrorecomp/megadrive_rules.py', 'retrorecomp/dense_tables.py',
                     'retrorecomp/m68000_decoder_tool.py', 'retrorecomp/musashi_fixes.py', 'retrorecomp/megadrive_z80_timing.py')


def text_digest(name: str, root: Path | None = None) -> str:
    """SHA-256 of an input of the engine, line ends normalised; of a text the generator cuts, the part it takes."""
    return input_digest((root or ASSETS) / name, {'native/md_prefetch.inc': ARITHMETIC_CLOCKS}.get(name))


@lru_cache(maxsize=2)
def engine_parts(system: str = SYSTEM) -> tuple[str, str]:
    """(68000 section core, Z80 section core) of a board (the two boards have engines of their own: the same files, another name)."""
    from .engine_checkouts import REPOSITORIES
    from .neogeo_build import GEOLITH_REV
    native = hashlib.sha256(''.join(name + text_digest(name) for name in NATIVE_INPUTS).encode()).hexdigest()
    return (hashlib.sha1(f'{system}-m68k:{GENERATOR_REVISION}:{REPOSITORIES["md"][1]}:{GEOLITH_REV}:{native}'.encode()).hexdigest(),
            hashlib.sha1(f'{system}-z80:{GENERATOR_REVISION}:{GEOLITH_REV}:{native}'.encode()).hexdigest())


def engine(system: str = SYSTEM) -> str:
    """The `cores` string of the base for this converter: both section cores, joined."""
    return ':'.join(engine_parts(system))


def record_engine(record) -> str:
    """The `cores` string a record was built with ('' when it is not a CPS-1 record)."""
    try:
        cpus = record['cpus']
        return f"{cpus['m68k']['core']}:{cpus['z80']['core']}"
    except (KeyError, TypeError):
        return ''


UnknownFormat = pp.UnknownFormat


# --- Images --------------------------------------------------------------------------------------------------

def images_from_board(board: Path, game: dict, system: str = SYSTEM) -> dict:
    """The program and sound images of an assembled board folder (`cps1_board.write_board`); for a CPS-2 the program is the decrypted one."""
    from .cps1_codegen import program_size
    return {'maincpu': (Path(board) / BOARDS[system]['program']).read_bytes()[:program_size(game)],
            'audiocpu': (Path(board) / 'audiocpu.bin').read_bytes()}


def source_facts(images: dict) -> dict:
    return {name: {'bytes': len(images[name]), 'sha256': hashlib.sha256(images[name]).hexdigest()}
            for name in ('maincpu', 'audiocpu')}


# --- Records (schema 3 documents) ----------------------------------------------------------------------------

def _catalogue_revision(system: str = SYSTEM) -> str:
    from . import cps1_catalogue, cps2_catalogue
    return (cps2_catalogue if system == 'cps2' else cps1_catalogue).MAME_REVISION


def make_record(identity: str, images: dict, ram_rows=(), z80_rows=(), *, cores: tuple | None = None, system: str = SYSTEM) -> dict:
    """The schema 3 document of a romset: its sources (sizes and hashes of the two images), the engine, and the
    rows. Rows are `[address, offset, length]` (68000) and `[address, offset, 4, mask]` (Z80); duplicates are
    removed and the order is the sorted one, so equal hints give equal documents."""
    m68k_core, z80_core = cores or engine_parts(system)
    ram_rows = sorted({tuple(row) for row in ram_rows})
    z80_rows = sorted({tuple(row) for row in z80_rows})
    m68k_paths, z80_paths = {}, {}
    if ram_rows:
        m68k_paths['ram_code'] = [pp._table_block('insn', ram_rows, 3, 'maincpu')]
    if z80_rows:
        z80_paths['ram_code'] = [pp._table_block('insn_masked', z80_rows, 4, 'audiocpu')]
    board = BOARDS[system]
    # A CPS-2 record has no layout: the offsets are positions in images whose hashes the record states, whatever the catalogue's revision, and
    # `path_profiles` (which every console's game stamp hashes) knows no layout for a machine it was not edited for. A format change will add one.
    layout = {} if system == 'cps2' else {'catalogue': _catalogue_revision(system), 'format': FORMAT}
    return {'schema': pp.SCHEMA, 'game': f'{system}:{identity}',
            'identity': {'system': system, 'sources': source_facts(images), 'layout': layout},
            'cpus': {'m68k': {'map': board['m68k_map'], 'core': m68k_core, 'paths': m68k_paths},
                     'z80': {'map': board['z80_map'], 'core': z80_core, 'paths': z80_paths}},
            'devices': {}}


def validate_record(record, identity: str | None = None, system: str = SYSTEM) -> dict:
    """Strict numeric allowlist of one CPS-1 or CPS-2 record (the schema 3 validator, then what is the board's own), or
    ValueError (`UnknownFormat` for a format this converter cannot read)."""
    label = BOARDS[system]['label']
    if (isinstance(record, dict) and isinstance(record.get('identity'), dict)
            and isinstance(record['identity'].get('layout'), dict)):
        version = record['identity']['layout'].get('format', 1)
        if type(version) is int and version not in FORMATS and 1 <= version <= 255:
            raise UnknownFormat(f'{label} record of an unknown format.')
    try:
        pp.validate_game(record)
        if not isinstance(record, dict) or not record['game'].startswith(system + ':'):
            raise ValueError(f'Not a {label} record.')
        if identity is not None and record['game'] != f'{system}:{identity}':
            raise ValueError(f'{label} hints do not match their romset identity.')
        layout = record['identity']['layout']
        if system == 'cps2':
            if layout != {} or record['identity']['sources']['maincpu']['bytes'] & 1:
                raise ValueError(f'Invalid {label} layout.')
        elif set(layout) != {'catalogue', 'format'} or layout['format'] not in FORMATS:
            raise ValueError(f'Invalid {label} layout.')
        if set(record['cpus']) != {'m68k', 'z80'} or record['devices']:
            raise ValueError(f'A {label} record lists its 68000 and Z80 sections.')
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f'Invalid {label} record.') from error
    return record


def record_digest(record) -> str:
    """SHA-256 of a record's canonical text: how a report names the record a conversion made."""
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()


def rows(record) -> tuple[list, list]:
    """(68000 rows, Z80 rows) of a validated record."""
    out = {'m68k': [], 'z80': []}
    for cpu, section in record['cpus'].items():
        profile = pp.PROFILES[(cpu, section['map'])]
        for block in section['paths'].get('ram_code', []):
            width = len(pp.SHAPES[block['shape']][1])
            out[cpu] += [tuple(row) for row in pp.decode_table(block['table'], width, profile.caps[block['shape']])]
    return out['m68k'], out['z80']


def entry_set(record) -> set:
    """Every path of a record as comparable tuples (what the base compares between players)."""
    if not isinstance(record, dict):
        return set()
    try:
        ram, z80 = rows(record)
    except (KeyError, TypeError, ValueError):
        return set()
    return {('m68k_ram', row) for row in ram} | {('z80_ram', row) for row in z80}


def same_images(first: dict, second: dict) -> bool:
    """Two records point into the very same images: same sources, same layout, same machine."""
    return (first['game'] == second['game'] and first['identity'] == second['identity'])


def rebuild(skeleton: dict, hints, *, cores: tuple | None = None, system: str = SYSTEM) -> dict:
    """A record of the skeleton's images holding exactly `hints` (as `entry_set` names them)."""
    ram = [row for name, row in hints if name == 'm68k_ram']
    z80 = [row for name, row in hints if name == 'z80_ram']
    out = {**skeleton, 'cpus': {cpu: dict(section, paths={}) for cpu, section in skeleton['cpus'].items()}}
    if ram:
        out['cpus']['m68k']['paths'] = {'ram_code': [pp._table_block('insn', sorted(ram), 3, 'maincpu')]}
    if z80:
        out['cpus']['z80']['paths'] = {'ram_code': [pp._table_block('insn_masked', sorted(z80), 4, 'audiocpu')]}
    return validate_record(out, system=system)


def merged(identity: str, first: dict, second: dict, system: str = SYSTEM) -> dict:
    """Union of two records of one romset. Records of another engine or other images never mix: the one built
    by the current engine is kept, else the first. ValueError when the union exceeds a bound."""
    if not second:
        return first
    if not first:
        return second
    if not same_images(first, second) or record_engine(first) != record_engine(second):
        current = engine(system)
        return second if record_engine(second) == current and record_engine(first) != current else first
    return rebuild(first, entry_set(first) | entry_set(second), system=system)


def salvaged_record(identity: str, record, system: str = SYSTEM) -> dict | None:
    """A received record, or None. A record is all or nothing: it is checked as a whole (its rows are numbers
    about images whose hashes it states, there is no row worth saving from a record that fails)."""
    try:
        return validate_record(record, identity, system)
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


# --- Observations to paths -----------------------------------------------------------------------------------

def _ram_window(row):
    if not isinstance(row, dict):
        return None
    offset, words = row.get('offset'), row.get('words')
    if (type(offset) is not int or not 0 <= offset < RAM_BYTES or offset & 1 or not isinstance(words, str)
            or len(words) % 4 or not re.fullmatch(r'[0-9a-fA-F]{4,32}', words)):
        return None
    data = bytes.fromhex(words)
    return (offset, data) if offset + len(data) <= RAM_BYTES else None


def _find_even(image: bytes, needle: bytes) -> int:
    position = image.find(needle)
    while position >= 0 and position & 1:
        position = image.find(needle, position + 1)
    return position


def _z80_pattern(mask: int, normal: bytes) -> re.Pattern:
    return re.compile(b''.join(re.escape(normal[n:n + 1]) if mask >> n & 1 else b'.' for n in range(4)), re.DOTALL)


def translate(images: dict, fresh: dict, lengths) -> tuple[list, list, dict]:
    """Paths for the observations of the fresh reference runs that sit in the game's own images.

    `fresh` holds {'m68k_ram': [{'offset', 'words'}], 'z80_ram': [{'address', 'bytes'}]}. `lengths(windows)`
    answers {(offset, data): byte length of the first instruction or None} (the generator's decoder:
    `cps1_codegen.ram_instruction_lengths`). Returns the sorted 68000 and Z80 rows and the counts: observed (valid
    shape, duplicates removed), tied to a ROM offset, kept private (and why). Nothing but numbers is returned."""
    from .megadrive_z80 import opcode_key
    windows = []
    for row in fresh.get('m68k_ram', ()):
        item = _ram_window(row)
        if item is not None and item not in windows:
            windows.append(item)
    sizes = lengths(windows) if windows else {}
    ram_rows, untranslatable, not_in_rom = set(), 0, 0
    for offset, data in windows:
        length = sizes.get((offset, data))
        if not length or length & 1 or not 2 <= length <= 16 or offset + length > RAM_BYTES:
            untranslatable += 1
            continue
        position = _find_even(images['maincpu'], data[:length])
        if position < 0:
            not_in_rom += 1
            continue
        ram_rows.add((RAM_BASE + offset, position, length))
    z80_rows, z80_seen, z80_untied, z80_odd = set(), set(), 0, 0
    for row in fresh.get('z80_ram', ()):
        address, raw = (row.get('address'), row.get('bytes')) if isinstance(row, dict) else (None, None)
        if (type(address) is not int or not Z80_RAM[0] <= address < Z80_RAM[1] or not isinstance(raw, str)
                or not re.fullmatch('[0-9a-fA-F]{8}', raw)):
            continue
        item = (address, bytes.fromhex(raw))
        if item in z80_seen:
            continue
        z80_seen.add(item)
        key = opcode_key(item[1])
        if key is None:
            z80_odd += 1
            continue
        match = _z80_pattern(*key).search(images['audiocpu'])
        if match is None:
            z80_untied += 1
            continue
        z80_rows.add((address, match.start(), 4, key[0]))
    # Code run from graphics RAM is built at run time: it has no place in a ROM image to point at, so it stays
    # private (counted here, guarded in the player's own build through the library's observations).
    gfx = {(row.get('offset'), row.get('words')) for row in fresh.get('m68k_gfx', ()) if isinstance(row, dict)}
    counts = {'m68k_gfx': {'observed': len(gfx), 'tied': 0, 'private': len(gfx)},
              'm68k_ram': {'observed': len(windows), 'tied': len(ram_rows),
                           'private': untranslatable + not_in_rom,
                           'untranslatable': untranslatable, 'not_in_program_rom': not_in_rom},
              'z80_ram': {'observed': len(z80_seen), 'tied': len(z80_rows), 'private': z80_odd + z80_untied,
                          'untranslatable': z80_odd, 'not_in_sound_rom': z80_untied}}
    return sorted(ram_rows), sorted(z80_rows), counts


def promote(identity: str, images: dict, fresh: dict, lengths, *, previous: dict | None = None, system: str = SYSTEM) -> tuple[dict, dict]:
    """(record, counts) from the fresh reference runs of a verified conversion. `previous` is the library's
    record of these very images and engine; its paths are kept. The record holds no ROM byte, no RAM word and
    no code. ROW_LIMIT bounds each CPU (`counts['truncated']`)."""
    ram, z80, counts = translate(images, fresh, lengths)
    if previous and not isinstance(previous, dict):
        previous = None
    base = make_record(identity, images, system=system)
    if previous:
        try:
            validate_record(previous, identity, system)
            if same_images(previous, base) and record_engine(previous) == engine(system):
                held_ram, held_z80 = rows(previous)
                ram, z80 = sorted(set(ram) | set(held_ram)), sorted(set(z80) | set(held_z80))
        except ValueError:
            pass
    counts['truncated'] = len(ram) > ROW_LIMIT or len(z80) > ROW_LIMIT
    record = make_record(identity, images, ram[:ROW_LIMIT], z80[:ROW_LIMIT], system=system)
    validate_record(record, identity, system)
    counts['paths'] = {'m68k_ram': len(rows(record)[0]), 'z80_ram': len(rows(record)[1])}
    counts['raw_ram_words_stored'] = False
    return record, counts


# --- Paths to observations -----------------------------------------------------------------------------------

def expanded_rows(record: dict, images: dict, system: str = SYSTEM) -> dict:
    """Observation rows rebuilt from the player's own images, in the form `cps1_codegen` reads. ValueError when
    the record is not for exactly these images. Local build input; it never leaves the process."""
    validate_record(record, system=system)
    if record['identity']['sources'] != source_facts(images):
        raise ValueError(f'{BOARDS[system]["label"]} hints are for other images.')
    ram, z80 = rows(record)
    return {'m68k_ram': [{'offset': address - RAM_BASE, 'words': images['maincpu'][offset:offset + length].hex()}
                         for address, offset, length in ram],
            'z80_ram': [{'address': address, 'bytes': images['audiocpu'][offset:offset + 4].hex()}
                        for address, offset, _, _ in z80]}


def shared_rows(identity: str, images: dict, *, qualified=None, imported=None, library=None, system: str = SYSTEM) -> tuple[dict, dict]:
    """(rows, info): the guidance of the shared and library records for this romset, expanded from its images.

    Three sources, counted apart: the qualified bank (used only for the engine that qualified it), the player's
    own library record, and the imported bank (other players' paths, whatever their engine, which guide discovery
    and are rechecked like everything else). The rows are build input only: they are never added to the
    private observations a conversion keeps. `info` says what each gave and what was ignored and why."""
    rows_out = {'m68k_ram': [], 'z80_ram': []}
    info = {'qualified': 0, 'library': 0, 'imported': 0, 'ignored': {}}
    current = engine(system)
    for name, record in (('qualified', qualified), ('library', library), ('imported', imported)):
        if not record:
            continue
        try:
            if name == 'qualified' and record_engine(record) != current:
                info['ignored'][name] = 'another engine revision'
                continue
            expanded = expanded_rows(record, images, system)
        except UnknownFormat:
            info['ignored'][name] = 'unknown record format'
            continue
        except ValueError as error:
            info['ignored'][name] = str(error)[:120]
            continue
        info[name] = len(expanded['m68k_ram']) + len(expanded['z80_ram'])
        for key in rows_out:
            rows_out[key] += expanded[key]
    return rows_out, info


# --- The player's library ------------------------------------------------------------------------------------

def library_record(identity: str, system: str = SYSTEM) -> dict | None:
    """This player's own record: the paths that fresh, verified conversions reached (`cps1_conversion` writes
    it into the library's compilation.json), or None."""
    from .library import library_root
    path = library_root(system) / identity / 'compilation.json'
    try:
        with path.open('rb') as stream:
            raw = stream.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            return None
        data = json.loads(raw)
        if data.get('system') != system or data.get('source_identity') != identity or not data.get('fresh_reference_passed'):
            return None
        return validate_record(data['record'], identity, system)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
