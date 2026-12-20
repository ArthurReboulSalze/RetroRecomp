"""Apply a player's patch (a ROM hack, a translation) to a copy of their own dump, for every machine, through one interface.

``apply(source, patch)`` → a ``PatchedGame``: the patched copy, written in the data folder (``datas/patched/<machine>/``,
never beside the player's dump and never in the repository), with a ``patch.json`` beside it that names the original, the
patch and the checks made. The copy is a game of its own: its own SHA-256 (so its own paths, report and executable) and
the title « Title [hack name] », which ``batch.identify`` reads from that file. The original dump is only read.

What is patched comes from the kind of file the player gave, the same rule for every machine (docs/STANDARDS.md rule 3):

* one file (a cartridge, a snapshot, a disk image, an ISO): the whole file; a ZIP holding one cartridge, on a machine that
  reads its cartridges from a ZIP (``archived_rom_limits``): that cartridge, and the copy is the cartridge unzipped;
* a CD sheet (``.cue``): the one ``.bin`` the patch was made for (found by the patch's own check; an unchecked patch goes
  on the first data track); the other tracks are linked or copied unchanged beside a copy of the sheet;
* a game on several disks (an ``.m3u``, the player's own or the one the queue writes): each patch on the disk it is for (a
  checked patch finds it by its own check, an unchecked one by the disk number in its name, « Disk 2 »); the other disks are
  linked or copied, and a new playlist keeps the original's order and marker line;
* an arcade ZIP set (a machine whose media include romsets): each patch on the member it is for (by its check, else by the
  member its file name names), the others copied into a new ZIP the machine's reader identifies; a machine whose reader
  picks the set by the ZIP's name names the copy after the set it now is (``profile.patched_set_name``), or refuses it;
* a WHDLoad archive, a CHD or PBP image, a flux disk image, a game folder: not yet (``target_for`` says why).

A machine whose games need another rule declares ``SystemProfile.rom_patching`` (``specs.RomPatching``); none does yet.
When a checked patch (UPS, BPS, PPF with its block, xdelta with checksums) does not match the file as given, it is tried
on the machine's own image of the game (``read_rom``: the N64 in big-endian order, the SNES without a copier header), the
form patch authors work from. The formats themselves are ``rom_patch_formats.py``.

Interface module: no stamp hashes it (``stamp_inputs.INTERFACE_MODULES``). A patched copy is converted like any dump and
is known by its bytes; this module never changes how a given dump converts.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .game_logs import swallowed
from .rom_patch_formats import FORMAT_NAMES, PatchError, apply_patch, detect, ppf_check, ppf_facts, ppf_records

SCHEMA = 1
SIDECAR = 'patch.json'
PATCH_SUFFIXES = ('.ips', '.ups', '.bps', '.ppf', '.xdelta', '.vcdiff', '.delta', '.xd', '.xd3', '.patch')
# A patch larger than this is not a hack of a file the converter reads (the biggest are whole-disc xdelta files).
MOST_PATCH_BYTES = 1 << 30
# Files that hold several of a game's files: patching one member is a later step.
CONTAINERS = {'.zip': 'romset', '.7z': 'romset', '.lha': 'whdload', '.lzh': 'whdload',
              '.chd': 'chd', '.pbp': 'pbp', '.ccd': 'clone_cd',
              # Flux-level disk images: patches are made on plain sector images, never on these (Atari ST row, 6 Dec).
              '.ipf': 'flux', '.stx': 'flux', '.msa': 'msa'}
LATER_REASONS = {
    'romset': 'a ZIP romset: patching one file of a set comes later',
    'whdload': 'a WHDLoad archive: patching a file inside it comes later',
    'chd': 'a CHD image: patching it needs unpacking it to .cue/.bin first, which comes later',
    'pbp': 'a PBP image: patching it comes later',
    'clone_cd': 'a CloneCD image: patching it comes later',
    'folder': 'a game folder: replacing its files comes later',
    'flux': 'a flux-level disk image (IPF, STX): patches are made on plain disk images such as .st, never on these',
    'msa': 'a compressed .msa disk image: patches are made on the plain .st image; unpacking it first comes later',
}
CHECKED = ('crc32', 'adler32', 'block')
# How a patch of a set names its disk: « (Disk 2 of 4) », « Disk2 », « disc_3 », « (Disk B) ».
DISK_WORDS = re.compile(r'[\s_\-]*\(?\s*(?<![a-z0-9])dis[kc][\s_\-]*(\d{1,2}|[a-j])(?![a-z0-9])(?:\s*of\s*\d{1,2})?\s*\)?', re.I)
# The refusals the window says in the player's language (i18n keys; the others print their English sentence).
WINDOW_KEYS = ('patch_unknown_format', 'patch_damaged', 'patch_source_mismatch', 'patch_already_applied',
               'patch_target_mismatch', 'patch_unsupported', 'patch_game_unreadable', 'patch_media_later',
               'patch_unreadable', 'patch_result_unreadable', 'patch_one_file', 'patch_set_ambiguous',
               'patch_member_ambiguous')


@dataclass
class PatchedGame:
    path: Path                 # the file to queue: the patched image, or the copied .cue
    title: str
    hack: str
    system: str
    sha256: str                # of the patched file (for a .cue: of the patched track)
    record: dict = field(default_factory=dict)
    reused: bool = False       # the same patch on the same dump was applied before: its copy is used again


def patches_directory() -> Path:
    from .paths import data_directory
    return data_directory() / 'patched'


def target_for(profile, path: Path) -> tuple[str, str]:
    """('file' | 'disc_track' | '', reason): what a patch replaces in this game, from the file given and the machine's
    declaration. An empty target comes with the reason it is not offered yet."""
    declared = getattr(profile, 'rom_patching', None)
    if declared is not None:
        return declared.target, declared.reason
    path = Path(path)
    if path.is_dir():
        return '', LATER_REASONS['folder']
    kind = CONTAINERS.get(path.suffix.casefold())
    if kind == 'romset' and getattr(profile, 'archived_rom_limits', ()) and 'romset' not in profile.media_kinds:
        return 'archived_file', ''      # a ZIP holding one cartridge, which the machine reads as such (systems.archive_rom)
    if kind == 'romset' and path.suffix.casefold() == '.zip' and 'romset' in profile.media_kinds:
        return 'romset', ''             # an arcade set: each patch on the member it is for, the machine's reader names the result
    if kind:
        return '', LATER_REASONS[kind]
    if path.suffix.casefold() == '.cue':
        return 'disc_track', ''
    if path.suffix.casefold() == '.m3u':
        return 'disk_set', ''           # a game on several disks: each patch goes on the disk it names
    return 'file', ''


def offered(item) -> bool:
    """The window's menu entry: a recognised game whose file a patch can apply to."""
    if not getattr(item, 'system', '') or getattr(item, 'error', ''):
        return False
    from .systems import get_profile
    return bool(target_for(get_profile(item.system), item.path)[0])


def patched_record(path: Path) -> dict | None:
    """The ``patch.json`` of a patched copy, or None for any other file."""
    sidecar = Path(path).parent / SIDECAR
    try:
        record = json.loads(sidecar.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or record.get('schema') != SCHEMA:
        return None
    if record.get('patched', {}).get('file') != Path(path).name:
        return None
    return record


def patched_identities() -> frozenset:
    """'system:sha256' of every patched copy in the data folder. They never reach the shared base and earn no conversion
    claim (online.pending, online.note_conversion, shared_batch.rom_keys): a patched game is the player's own, and anyone
    could make endless new ones."""
    found = set()
    try:
        sidecars = list(patches_directory().glob(f'*/*/{SIDECAR}'))
    except OSError:
        return frozenset()
    for sidecar in sidecars:
        try:
            record = json.loads(sidecar.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        identity = record.get('patched', {}).get('identity') if isinstance(record, dict) else None
        if isinstance(identity, str) and identity and isinstance(record.get('system'), str):
            found.add(f"{record['system']}:{identity}")
    return frozenset(found)


def patched_title(path: Path) -> str | None:
    record = patched_record(path)
    title = record.get('title') if record else None
    return title if isinstance(title, str) and title else None


def hack_name(patch: Path, title: str = '') -> str:
    """The name a patch gives its game: the patch's file name without the game's own title, region and version marks."""
    stem = DISK_WORDS.sub('', Path(patch).stem).strip(' -_.')
    inner = re.findall(r'[\[(]([^\])]+)[\])]', stem)
    bare = re.sub(r'\s*[\[(][^\])]*[\])]', '', stem).strip(' -_.')
    wanted = _squashed(title) if title else ''
    if wanted and _squashed(bare).startswith(wanted):
        # The game's title starts the name, whatever its punctuation (« Ristar - The… » / « Ristar the… »): cut it off.
        seen = 0
        for index, char in enumerate(bare):
            if _squashed(char):              # counted as _squashed counts
                seen += 1
                if seen == len(wanted):
                    bare = bare[index + 1:].strip(' -_.')
                    break
    if not bare:
        regions = re.compile(r'^(usa|europe|japan|world|en|fr|de|es|it|ja|rev ?\w+|v[\d.]+|[a-z]{1,2}(,[a-z]{1,2})*)$', re.I)
        named = [part for part in inner if not regions.match(part.strip())]
        bare = named[-1].strip() if named else stem
    return re.sub(r'[\\/:*?"<>|]+', ' ', bare).strip()[:60] or 'Patch'


def original_tags(source: Path) -> str:
    """The parenthesised tags of a dump's file name (« (Europe) », « (Rev 1) », « (Disk 1 of 2) » excepted), each with
    its leading space; a patched copy's own name keeps them after its « [hack] »."""
    tags = [tag for tag in re.findall(r'\([^()]*\)', Path(source).stem) if not DISK_WORDS.fullmatch(tag)]
    return ''.join(f' {tag}' for tag in dict.fromkeys(tags))


def _safe_file_stem(title: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', title).strip(' .')
    return stem[:120] or 'Game'


def _canonical_bytes(profile, path: Path) -> bytes | None:
    """The machine's own image of the game when it differs from the file (byte order, copier header), else None."""
    try:
        rom = profile.read_rom(path)
    except Exception as error:
        swallowed('rom reader', error, ValueError)
        return None
    data = getattr(rom, 'data', None)
    if callable(data):
        try:
            data = data()
        except Exception as error:
            swallowed('rom reader', error, ValueError)
            return None
    return bytes(data) if isinstance(data, (bytes, bytearray)) else None


COPIER_HEADER = 512


# The reorderings a machine's image may apply to its file, each on one 16 KiB-aligned block: the 16-bit byte swap (an N64
# .v64), the 32-bit swap (an N64 .n64) and the .smd interleave (each 16 KiB: the odd bytes, then the even ones). A
# same-length image is « the file's own bytes reordered » only when sampled blocks match one of them exactly.
FORM_BLOCK = 16 * 1024
FORM_SAMPLES = 8


def _swap16(block: bytes) -> bytes:
    out = bytearray(block)
    out[0::2], out[1::2] = block[1::2], block[0::2]
    return bytes(out)


def _swap32(block: bytes) -> bytes:
    out = bytearray(block)
    out[0::4], out[1::4], out[2::4], out[3::4] = block[3::4], block[2::4], block[1::4], block[0::4]
    return bytes(out)


def _deinterleave(block: bytes) -> bytes:
    half = len(block) // 2
    out = bytearray(len(block))
    out[1::2], out[0::2] = block[:half], block[half:2 * half]
    return bytes(out)


REORDERINGS = {'order': (_swap16, _swap32), 'header_order': (_deinterleave,)}
# What the command line says of each form (the window says it in the player's language: i18n keys patch_form_<form>).
FORM_WORDS = {'header': 'the image without its copier header', 'order': "the image in the machine's own byte order",
              'header_order': 'the image without its copier header, de-interleaved',
              'image': "the machine's own image of the game"}


def image_form(raw: bytes, image: bytes) -> str:
    """How `image` is `raw`'s own bytes in another form: 'header' (the file without a leading header), 'order' (the same
    bytes in another byte order: an N64 .v64 or .n64), 'header_order' (without a 512-byte copier header and interleaved: a
    Mega Drive .smd), or '' (other bytes: a decoded, decrypted or decompressed image, never used for a patch that checks
    nothing). A reordering is checked on sampled 16 KiB blocks against the known ones: well under a millisecond, whatever
    the dump's size."""
    if not image or image == raw:
        return ''
    if len(image) < len(raw) and raw[len(raw) - len(image):] == image:
        return 'header'
    if len(image) == len(raw):
        body, form = raw, 'order'
    elif len(raw) - len(image) == COPIER_HEADER and len(image) % FORM_BLOCK == 0:
        body, form = raw[COPIER_HEADER:], 'header_order'
    else:
        return ''
    last = (len(image) - 1) // FORM_BLOCK * FORM_BLOCK
    offsets = sorted({last} | {len(image) * k // FORM_SAMPLES // FORM_BLOCK * FORM_BLOCK for k in range(FORM_SAMPLES)})
    for reorder in REORDERINGS[form]:
        if all(reorder(body[offset:offset + FORM_BLOCK]) == image[offset:offset + FORM_BLOCK] for offset in offsets):
            return form
    return ''


def other_form(raw: bytes, image: bytes) -> bool:
    """True when `image` is `raw`'s own bytes in another form (`image_form`)."""
    return bool(image_form(raw, image))


def checks_nothing(patch: bytes) -> bool:
    """A patch that cannot tell a wrong dump before it is applied: IPS, and PPF without its image block."""
    kind = detect(patch)
    return kind == 'ips' or (kind == 'ppf' and ppf_facts(patch)['block'] is None)


def has_copier_header(path: Path) -> bool:
    """True when a cartridge file carries a 512-byte copier header: its size is 512 over a multiple of 8 KiB (SNES, PC Engine,
    Mega Drive .smd dumps). For a ZIP holding one cartridge, its member's size. The window then offers « Apply a hack to the
    file with its header », for old patches made on the headered file (Arthur, 6 Dec)."""
    path = Path(path)
    try:
        if path.suffix.casefold() == '.zip':
            from zipfile import ZipFile
            with ZipFile(path) as archive:
                sizes = [entry.file_size for entry in archive.infolist() if not entry.is_dir()]
            size = sizes[0] if len(sizes) == 1 else 0
        else:
            size = path.stat().st_size
    except (OSError, ValueError):
        return False
    return size > COPIER_HEADER and size % 0x2000 == COPIER_HEADER


def _apply_to_file(profile, path: Path, patch: bytes, raw: bytes | None = None, on_file: bool = False):
    """(Applied, view, CRC-32 of the bytes patched, form of the image: `image_form`, 'image' for another one a checked
    patch matched, '' for the file): the patch applied to the file as given (`raw`: the cartridge inside a
    ZIP), or to the machine's own image of it.

    A patch that checks nothing (IPS) goes first on the machine's own image when that image is the file's own bytes in
    another form: the same length in another order (an N64 dump byte-swapped, a Mega Drive .smd interleaved) or the file
    without a leading header (an SNES copier header) — the form patch authors work from (machine rows, 6 Dec). An image that
    is something else (a decompressed snapshot) is never used for it; a machine whose image is its whole file (the NES, with
    its iNES header) keeps the file. No machine declares anything: the rule is the same for all."""
    raw = Path(path).read_bytes() if raw is None else raw
    if checks_nothing(patch) and not on_file:            # on_file: the player chose the file with its header
        canonical = _canonical_bytes(profile, path)
        form = image_form(raw, canonical) if canonical is not None else ''
        if form:
            return apply_patch(canonical, patch), 'machine_image', zlib.crc32(canonical) & 0xFFFFFFFF, form
    try:
        return apply_patch(raw, patch), 'file', zlib.crc32(raw) & 0xFFFFFFFF, ''
    except PatchError as first:
        if first.key not in ('patch_source_mismatch', 'patch_already_applied'):
            raise
        canonical = _canonical_bytes(profile, path)
        if canonical is None or canonical == raw:
            raise
        try:
            return (apply_patch(canonical, patch), 'machine_image', zlib.crc32(canonical) & 0xFFFFFFFF,
                    image_form(raw, canonical) or 'image')
        except PatchError as second:
            if second.key in ('patch_source_mismatch', 'patch_already_applied'):
                raise first from None
            raise


def cue_files(cue: Path, data_first: bool = False) -> list[Path]:
    """The files a CD sheet names, in order (the first is the first track's). With `data_first`, the files holding a data
    track (MODE1, MODE2: not AUDIO) come first: the PC Engine CD and others keep their program on track 2."""
    names, data = [], set()
    current = None
    for line in Path(cue).read_text(encoding='utf-8', errors='replace').splitlines():
        match = re.match(r'\s*FILE\s+(?:"([^"]+)"|(\S+))\s+\S+', line, re.I)
        if match:
            current = match.group(1) or match.group(2)
            if current not in names:
                names.append(current)
            continue
        track = re.match(r'\s*TRACK\s+\d+\s+(\S+)', line, re.I)
        if track and current and track.group(1).upper() != 'AUDIO':
            data.add(current)
    if data_first:
        names = [name for name in names if name in data] + [name for name in names if name not in data]
    return [Path(cue).parent / name for name in names]


def _apply_ppf_streamed(track: Path, patch: bytes, destination: Path):
    """A PPF on a large disc track, without holding the image in memory: check, copy, then write the records."""
    from .rom_patch_formats import Applied
    facts = ppf_facts(patch)
    size = track.stat().st_size
    with open(track, 'rb') as stream:
        def read(offset, count):
            stream.seek(offset)
            return stream.read(count)
        check = ppf_check(read, size, facts)
    shutil.copyfile(track, destination)
    with open(destination, 'r+b') as stream:
        for offset, chunk in ppf_records(patch, facts):
            stream.seek(offset)
            stream.write(chunk)
    detail = (f"PPF {facts['version']}.0: " +
              ('the image block it recorded matches' if check == 'block' else 'no image block recorded: the dump could not be checked'))
    return Applied(b'', 'ppf', check, detail, facts['description'])


def _crc32_file(path: Path) -> int:
    crc = 0
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            crc = zlib.crc32(block, crc)
    return crc & 0xFFFFFFFF


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _link_or_copy(source: Path, destination: Path) -> None:
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)


def _identify(path: Path, system: str | None):
    from .batch import identify
    return identify(Path(path), system)


def main_cpus(profile) -> frozenset:
    return frozenset(cpu.arch for cpu in profile.cpus if cpu.role == 'main')


def other_machines(system: str) -> list:
    """The machines a patch may turn a game of `system` into (a Game Gear game made a Master System one, a Game Boy game
    coloured for the Game Boy Color): the other convertible machines of its family — the same main CPU and the same host-kit
    adapter (Master System and Game Gear, Game Boy and Color, the MSX generations, Mega Drive and 32X) — whose games are
    one file."""
    from .systems import convertible_profiles, get_profile
    origin = get_profile(system)
    own = main_cpus(origin)
    return [profile for profile in convertible_profiles()
            if profile.id != system and own and main_cpus(profile) & own and profile.extensions
            and origin.host_adapter and profile.host_adapter == origin.host_adapter
            and not {'romset', 'disc', 'folder', 'whdload'} & set(profile.media_kinds)]


def _squashed(text: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', text.casefold())


def suggested_system(patch_file: Path, system: str) -> str | None:
    """The machine a patch says it makes the game for, or None: its file or folder name, or a text file beside it, names
    the move as « GG2SMS », « GG to SMS » (the machines' ids, as hacking sites name them). Only a machine `other_machines`
    allows is ever suggested."""
    patch_file = Path(patch_file)
    texts = [patch_file.stem, patch_file.parent.name]
    try:
        for readme in sorted(patch_file.parent.glob('*.txt'))[:8]:
            if readme.stat().st_size <= 256 * 1024:
                texts.append(readme.read_text(encoding='utf-8', errors='replace'))
    except OSError:
        pass
    squashed = [_squashed(text) for text in texts]
    for profile in other_machines(system):
        moves = (f'{system}2{profile.id}', f'{system}to{profile.id}')
        if any(move in text for move in moves for text in squashed):
            return profile.id
    return None


def _read_patch(path: Path) -> bytes:
    try:
        if path.stat().st_size > MOST_PATCH_BYTES:
            raise PatchError('patch_unknown_format', 'This file is too large to be a patch.')
        patch = path.read_bytes()
    except OSError as exc:
        raise PatchError('patch_unreadable', f'The patch cannot be read: {exc.strerror or exc}', reason=str(exc)) from None
    if detect(patch) is None:
        apply_patch(b'', patch)                             # raises the unknown-format refusal
    return patch


def _patch_entry(file_name: str, patch: bytes, applied, view: str) -> dict:
    return {'file': file_name, 'sha256': hashlib.sha256(patch).hexdigest(), 'format': applied.format,
            'format_name': FORMAT_NAMES[applied.format], 'check': applied.check, 'checked': applied.check in CHECKED,
            'detail': applied.detail, 'applied_to': view, 'description': applied.description[:500]}


def apply(source: Path, patch_file, *, system: str | None = None, name: str | None = None,
          directory: Path | None = None, result_system: str | None = None, on_file: bool = False) -> PatchedGame:
    """Apply `patch_file` (one path, or several for a game on several disks) to a copy of the game `source` (its dump, its
    .cue or its .m3u) and return the copy to convert.

    `on_file`: a patch that checks nothing goes on the file as the player keeps it (an old patch made on a headered dump),
    not on the machine's own image.

    `result_system`: the patch makes the game another machine's (one of `other_machines`): the copy takes that machine's
    own extension and converts as its game; patch.json keeps the original's machine and dump.

    Raises PatchError with a translatable key on any refusal: the game unrecognised, its media not patchable yet, the
    patch unknown, damaged or made for another dump, or a result the machine's reader refuses."""
    patch_files = [patch_file] if isinstance(patch_file, (str, os.PathLike)) else list(patch_file)
    if not patch_files:
        raise PatchError('patch_unreadable', 'No patch file was given.', reason='')
    source = Path(source).resolve()
    patch_files = [Path(path).resolve() for path in patch_files]
    original = _identify(source, system)
    if original.error or not original.system:
        raise PatchError('patch_game_unreadable', f'The game itself is not recognised: {original.error or "unknown file"}',
                         reason=original.error or '')
    from .systems import get_profile
    profile = get_profile(original.system)
    target, reason = target_for(profile, source)
    if not target:
        raise PatchError('patch_media_later', f'This game cannot take a patch yet: it is {reason}.', reason=reason)
    if len(patch_files) > 1 and target not in ('disk_set', 'romset'):
        raise PatchError('patch_one_file', 'Choose one patch file for this game: several go only to a game on several disks.')
    result = profile
    if result_system and result_system != original.system:
        allowed = {other.id: other for other in other_machines(original.system)}
        if result_system not in allowed or target in ('disc_track', 'disk_set', 'romset'):
            names = ', '.join(sorted(allowed)) or 'none'
            raise PatchError('patch_machine_refused',
                             f'A patch cannot make a {profile.name} game a {result_system} one here '
                             f'(machines with the same processor: {names}).', reason=result_system)
        result = allowed[result_system]
    patches = [(path, _read_patch(path)) for path in patch_files]
    patch_file, patch = patches[0]
    base_title = original.title
    previous = patched_record(source)
    if previous:                                            # a hack applied on top of a hack keeps the original's title
        base_title = previous.get('original', {}).get('title') or base_title
    hack = (name or '').strip() or hack_name(patch_file, base_title)
    if previous:
        hack = f"{previous.get('hack', '')} + {hack}".strip(' +')
    title = f'{base_title} [{hack}]'
    root = Path(directory) if directory else patches_directory()
    staging = root / result.id / f'.staging-{os.getpid()}'
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        # The original's tags stay in the copy's name: machines read the region (PAL or NTSC) and more from « (Europe) »,
        # « (Rev 1) »… (NES row, 6 Dec: a patched PAL game converted as NTSC without them).
        stem = _safe_file_stem(title + original_tags(source))
        if target in ('file', 'archived_file'):
            raw, suffix = None, source.suffix
            if target == 'archived_file':
                from .systems import archive_rom
                try:
                    suffix, raw = archive_rom(source)
                except Exception as exc:
                    raise PatchError('patch_game_unreadable', f'The cartridge cannot be read from its ZIP: {exc}',
                                     reason=str(exc)) from None
            applied, view, source_crc, form = _apply_to_file(profile, source, patch, raw, on_file)
            if (view == 'machine_image' or result is not profile) and result.extensions:
                suffix = result.extensions[0]               # the machine's own form, as its first extension names it
            out = staging / f'{stem}{suffix}'
            out.write_bytes(applied.data)
            patched_sha = hashlib.sha256(applied.data).hexdigest()
            replaced = source.name
            queued = out
            entries = [dict(_patch_entry(patch_file.name, patch, applied, view), applied_form=form)]
        elif target == 'disc_track':
            applied, view, out, replaced = _apply_to_disc(source, patch, staging)
            patched_sha = _sha256_file(out)
            source_crc = _crc32_file(source.parent / replaced)
            queued = staging / f'{stem}.cue'
            shutil.copyfile(source, queued)
            entries = [_patch_entry(patch_file.name, patch, applied, view)]
        else:
            done, queued = (_apply_to_set(source, patches, staging, stem) if target == 'disk_set' else
                            _apply_to_romset(source, patches, staging, stem, profile))
            by_name = dict((path.name, data) for path, data in patches)
            part = 'disk' if target == 'disk_set' else 'member'
            entries = [dict(_patch_entry(file_name, by_name[file_name], applied, part), **{part: name}, crc32=f'{crc:08X}')
                       for file_name, applied, name, crc in done]
            applied = done[0][1]
            replaced = ', '.join(entry[part] for entry in entries)
            source_crc = done[0][3]
            # The copy's key: the set's disks in order, or the new ZIP's members, by content.
            digest = hashlib.sha256()
            if target == 'disk_set':
                for disk_name in playlist_entries(queued)[0]:
                    digest.update(_sha256_file(disk_name).encode('ascii'))
            else:
                from zipfile import ZipFile
                with ZipFile(queued) as made:
                    for entry in made.infolist():
                        digest.update(entry.filename.encode('utf-8') + b'\0' + hashlib.sha256(made.read(entry)).hexdigest().encode('ascii'))
            patched_sha = digest.hexdigest()
        record = {
            'schema': SCHEMA, 'title': title, 'hack': hack, 'system': result.id,
            'created_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'original': {'title': base_title, 'file': source.name, 'path': str(source), 'sha256': original.sha256,
                         'system': original.system, 'replaced': replaced,
                         # What the player compares with the CRC a readme names: IPS and PPF without a block check nothing.
                         'crc32': f'{source_crc:08X}'},
            'patch': dict(entries[0], checked=all(entry['checked'] for entry in entries)),
            'patched': {'file': queued.name, 'sha256': patched_sha},
        }
        if target in ('disk_set', 'romset'):
            record['patches'] = entries                 # one per disk or member patched, with its name and CRC-32
        final = root / result.id / f"{re.sub(r'[^A-Za-z0-9]+', '_', stem).strip('_')[:60] or 'Game'}-{patched_sha[:12]}"
        reused = (final / queued.name).is_file() and patched_record(final / queued.name) is not None
        if not reused:
            (staging / SIDECAR).write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            item = _identify(queued, result.id)
            if item.error or item.system != result.id:
                raise PatchError('patch_result_unreadable',
                                 f'The patched game is not a valid {result.name} image: {item.error or "another machine"}. '
                                 'The patch was probably made for another version of the game.', reason=item.error or '')
            record['patched']['identity'] = item.sha256      # the machine's own key of the copy (patched_identities)
            (staging / SIDECAR).write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            shutil.rmtree(final, ignore_errors=True)
            final.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging, final)
        else:
            record = patched_record(final / queued.name)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return PatchedGame(final / queued.name, title, hack, result.id, patched_sha, record, reused)


def disk_number(name: str) -> int | None:
    """The disk a file name says it is for (« Disk 2 », « (Disk B of 4) »), or None."""
    match = DISK_WORDS.search(Path(name).stem)
    if not match:
        return None
    value = match.group(1)
    return int(value) if value.isdigit() else ord(value.casefold()) - ord('a') + 1


def playlist_entries(m3u: Path) -> tuple[list, list]:
    """(the disks of a playlist in order, its marker lines), resolved like the machines' readers."""
    from .rom_sources import PLAYLIST_MARKER
    disks, markers = [], []
    for line in Path(m3u).read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if line.startswith(PLAYLIST_MARKER):
            markers.append(line)
        if not line or line.startswith('#') or '\x00' in line or '://' in line:
            continue
        value = Path(line)
        disks.append(value if value.is_absolute() else Path(m3u).parent / value)
    return disks, markers


def member_named(patch_name: str, names: list) -> int | None:
    """The member of a set a patch file names: the longest member name its file name holds (« 36.11f.ips », « ff_36.11f
    fix.ips »), case ignored; None when it names none."""
    stem = Path(patch_name).name.casefold()
    found = [(len(name), index) for index, name in enumerate(names) if name.casefold() in stem]
    return max(found)[1] if found else None


def _apply_to_romset(archive: Path, patches: list, staging: Path, stem: str, profile):
    """Each patch on the member of the ZIP set it is for: a checked patch finds it by its own check (the member its name says
    first), an unchecked one goes on the member its file name names. The other members are copied unchanged into a new ZIP
    in the same order. A machine whose reader chooses the set inside a ZIP by the ZIP's name (a merged set holds every clone)
    names the copy through ``profile.patched_set_name(path, members)`` — members as [(name, CRC-32, size)] after patching —
    which returns the one catalogued set the patched members form, or None: the copy is then refused, never guessed. Returns
    (the applied patches as (file name, Applied, member, CRC-32 of the bytes patched), the new ZIP)."""
    from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
    try:
        with ZipFile(archive) as source:
            entries = [(entry.filename, source.read(entry)) for entry in source.infolist() if not entry.is_dir()]
    except (BadZipFile, OSError, RuntimeError) as exc:
        raise PatchError('patch_game_unreadable', f'The set cannot be read: {exc}', reason=str(exc)) from None
    if not entries:
        raise PatchError('patch_game_unreadable', 'The set holds no file.', reason='')
    names = [Path(name).name for name, _ in entries]
    current = {index: data for index, (_, data) in enumerate(entries)}
    done = []
    for patch_path, patch in patches:
        said = member_named(patch_path.name, names)
        order = ([said] if said is not None else []) + [index for index in range(len(entries)) if index != said]
        first_error, chosen = None, None
        for index in order:
            before = current[index]
            try:
                applied = apply_patch(before, patch)
            except PatchError as exc:
                if exc.key not in ('patch_source_mismatch', 'patch_already_applied'):
                    raise
                first_error = first_error or exc
                continue
            if applied.check not in CHECKED and index != said and len(entries) > 1:
                raise PatchError('patch_member_ambiguous',
                                 f'The patch « {patch_path.name} » checks nothing and its name does not name the file of the '
                                 f'set it is for: name it after that file (« {names[0]}.ips »).',
                                 file=patch_path.name, example=f'{names[0]}.ips')
            chosen = (index, applied, zlib.crc32(before) & 0xFFFFFFFF)
            break
        if chosen is None:
            raise first_error or PatchError('patch_source_mismatch', f'« {patch_path.name} » matches no file of the set.',
                                            format='', expected='', found='')
        index, applied, crc = chosen
        current[index] = applied.data
        done.append((patch_path.name, applied, entries[index][0], crc))
    name_set = getattr(profile, 'patched_set_name', None)
    zip_stem = stem
    if callable(name_set):
        members = [(name, zlib.crc32(current[index]) & 0xFFFFFFFF, len(current[index])) for index, (name, _) in enumerate(entries)]
        zip_stem = name_set(archive, members)
        if not zip_stem or Path(zip_stem).name != zip_stem or zip_stem.startswith('.'):
            raise PatchError('patch_result_unreadable',
                             'The patched set matches no set the catalogue knows (or several): it is not converted.', reason='')
    out = staging / f'{zip_stem}.zip'
    with ZipFile(out, 'w', compression=ZIP_DEFLATED) as target:
        for index, (name, _) in enumerate(entries):
            target.writestr(name, current[index])
    return done, out


def _apply_to_set(m3u: Path, patches: list, staging: Path, stem: str):
    """Each patch on the disk it is for: a checked patch finds its disk by its own check (the disk its name says first);
    an unchecked one goes on the disk its name says, or on the only disk. The other disks are linked or copied under their
    own names, and a playlist with the original's order and marker lines names them. Returns (the applied patches as
    (file name, Applied, disk name, CRC-32 of the bytes patched), the playlist)."""
    disks, markers = playlist_entries(m3u)
    if not disks or not all(disk.is_file() for disk in disks):
        raise PatchError('patch_game_unreadable', 'The playlist names a disk that does not exist.', reason='')
    names = [disk.name for disk in disks]
    if len(set(name.casefold() for name in names)) != len(names):
        raise PatchError('patch_game_unreadable', 'Two disks of the set have the same file name.', reason='')
    numbers = [disk_number(name) or index + 1 for index, name in enumerate(names)]
    current = {}
    done = []

    def data(index):
        if index not in current:
            current[index] = disks[index].read_bytes()
        return current[index]

    for patch_path, patch in patches:
        said = disk_number(patch_path.name)
        named = [index for index, number in enumerate(numbers) if said is not None and number == said]
        order = named + [index for index in range(len(disks)) if index not in named]
        first_error, chosen = None, None
        for index in order:
            before = data(index)
            try:
                applied = apply_patch(before, patch)
            except PatchError as exc:
                if exc.key not in ('patch_source_mismatch', 'patch_already_applied'):
                    raise
                first_error = first_error or exc
                continue
            if applied.check not in CHECKED and not (named and index == named[0]) and len(disks) > 1:
                raise PatchError('patch_set_ambiguous',
                                 f'The patch « {patch_path.name} » checks nothing and its name does not say which disk it is '
                                 'for (« Disk 2 »…): add the disk number to its name.', file=patch_path.name)
            chosen = (index, applied, zlib.crc32(before) & 0xFFFFFFFF)
            break
        if chosen is None:
            raise first_error or PatchError('patch_source_mismatch', f'« {patch_path.name} » matches none of the disks.',
                                            format='', expected='', found='')
        index, applied, crc = chosen
        current[index] = applied.data
        done.append((patch_path.name, applied, names[index], crc))
    patched = {names.index(disk) for _, _, disk, _ in done}
    for index, disk in enumerate(disks):
        if index in patched:
            (staging / disk.name).write_bytes(current[index])
        else:
            _link_or_copy(disk, staging / disk.name)
    playlist = staging / f'{stem}.m3u'
    playlist.write_text('# Retro-Recomp: a patched copy of a disk set; the original disks are unchanged.\n'
                        + ''.join(line + '\n' for line in markers) + ''.join(name + '\n' for name in names),
                        encoding='utf-8', newline='\n')
    return done, playlist


def _apply_to_disc(cue: Path, patch: bytes, staging: Path):
    """Patch the one track a patch was made for; link or copy the others under their own names beside the sheet."""
    tracks = [track for track in cue_files(cue, data_first=True) if track.is_file()]
    if not tracks:
        raise PatchError('patch_game_unreadable', 'The CD sheet names no track file that exists.', reason='')
    kind = detect(patch)
    first_error, chosen = None, None
    for track in tracks:
        out = staging / track.name
        try:
            if kind == 'ppf':
                applied = _apply_ppf_streamed(track, patch, out)
            else:
                applied = apply_patch(track.read_bytes(), patch)
                out.write_bytes(applied.data)
        except PatchError as exc:
            out.unlink(missing_ok=True)
            if exc.key not in ('patch_source_mismatch', 'patch_already_applied'):
                raise
            first_error = first_error or exc
            continue
        if applied.check not in CHECKED and track is not tracks[0]:
            out.unlink(missing_ok=True)                       # an unchecked patch only ever goes on the first data track
            continue
        chosen = (applied, track, out)
        break
    if chosen is None:
        raise first_error or PatchError('patch_source_mismatch', 'The patch matches none of the disc\'s tracks.',
                                        format='', expected='', found='')
    applied, track, out = chosen
    for other in tracks:
        if other != track:
            _link_or_copy(other, staging / other.name)
    return applied, 'disc_track', out, track.name
