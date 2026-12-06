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
* a romset or WHDLoad archive, a playlist, a CHD or PBP image, a game folder: not yet (``target_for`` says why).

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

from .rom_patch_formats import FORMAT_NAMES, PatchError, apply_patch, detect, ppf_check, ppf_facts, ppf_records

SCHEMA = 1
SIDECAR = 'patch.json'
PATCH_SUFFIXES = ('.ips', '.ups', '.bps', '.ppf', '.xdelta', '.vcdiff', '.delta', '.xd', '.xd3', '.patch')
# A patch larger than this is not a hack of a file the converter reads (the biggest are whole-disc xdelta files).
MOST_PATCH_BYTES = 1 << 30
# Files that hold several of a game's files: patching one member is a later step.
CONTAINERS = {'.zip': 'romset', '.7z': 'romset', '.lha': 'whdload', '.lzh': 'whdload', '.m3u': 'playlist',
              '.chd': 'chd', '.pbp': 'pbp', '.ccd': 'clone_cd',
              # Flux-level disk images: patches are made on plain sector images, never on these (Atari ST row, 6 Dec).
              '.ipf': 'flux', '.stx': 'flux', '.msa': 'msa'}
LATER_REASONS = {
    'romset': 'a ZIP romset: patching one file of a set comes later',
    'whdload': 'a WHDLoad archive: patching a file inside it comes later',
    'playlist': 'a playlist of disks: patch the one disk image instead',
    'chd': 'a CHD image: patching it needs unpacking it to .cue/.bin first, which comes later',
    'pbp': 'a PBP image: patching it comes later',
    'clone_cd': 'a CloneCD image: patching it comes later',
    'folder': 'a game folder: replacing its files comes later',
    'flux': 'a flux-level disk image (IPF, STX): patches are made on plain disk images such as .st, never on these',
    'msa': 'a compressed .msa disk image: patches are made on the plain .st image; unpacking it first comes later',
}
CHECKED = ('crc32', 'adler32', 'block')
# The refusals the window says in the player's language (i18n keys; the others print their English sentence).
WINDOW_KEYS = ('patch_unknown_format', 'patch_damaged', 'patch_source_mismatch', 'patch_already_applied',
               'patch_target_mismatch', 'patch_unsupported', 'patch_game_unreadable', 'patch_media_later',
               'patch_unreadable', 'patch_result_unreadable')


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
    if kind:
        return '', LATER_REASONS[kind]
    if path.suffix.casefold() == '.cue':
        return 'disc_track', ''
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
    stem = Path(patch).stem.strip()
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


def _safe_file_stem(title: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', title).strip(' .')
    return stem[:120] or 'Game'


def _canonical_bytes(profile, path: Path) -> bytes | None:
    """The machine's own image of the game when it differs from the file (byte order, copier header), else None."""
    try:
        rom = profile.read_rom(path)
    except Exception:
        return None
    data = getattr(rom, 'data', None)
    if callable(data):
        try:
            data = data()
        except Exception:
            return None
    return bytes(data) if isinstance(data, (bytes, bytearray)) else None


def _apply_to_file(profile, path: Path, patch: bytes, raw: bytes | None = None):
    """(Applied, view, CRC-32 of the bytes patched): the patch applied to the file as given (`raw`: the cartridge inside a
    ZIP), or to the machine's own image of it."""
    raw = Path(path).read_bytes() if raw is None else raw
    try:
        return apply_patch(raw, patch), 'file', zlib.crc32(raw) & 0xFFFFFFFF
    except PatchError as first:
        if first.key not in ('patch_source_mismatch', 'patch_already_applied'):
            raise
        canonical = _canonical_bytes(profile, path)
        if canonical is None or canonical == raw:
            raise
        try:
            return apply_patch(canonical, patch), 'machine_image', zlib.crc32(canonical) & 0xFFFFFFFF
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


def apply(source: Path, patch_file: Path, *, system: str | None = None, name: str | None = None,
          directory: Path | None = None, result_system: str | None = None) -> PatchedGame:
    """Apply `patch_file` to a copy of the game `source` (its dump, or its .cue) and return the copy to convert.

    `result_system`: the patch makes the game another machine's (one of `other_machines`): the copy takes that machine's
    own extension and converts as its game; patch.json keeps the original's machine and dump.

    Raises PatchError with a translatable key on any refusal: the game unrecognised, its media not patchable yet, the
    patch unknown, damaged or made for another dump, or a result the machine's reader refuses."""
    source, patch_file = Path(source).resolve(), Path(patch_file).resolve()
    original = _identify(source, system)
    if original.error or not original.system:
        raise PatchError('patch_game_unreadable', f'The game itself is not recognised: {original.error or "unknown file"}',
                         reason=original.error or '')
    from .systems import get_profile
    profile = get_profile(original.system)
    target, reason = target_for(profile, source)
    if not target:
        raise PatchError('patch_media_later', f'This game cannot take a patch yet: it is {reason}.', reason=reason)
    result = profile
    if result_system and result_system != original.system:
        allowed = {other.id: other for other in other_machines(original.system)}
        if result_system not in allowed or target == 'disc_track':
            names = ', '.join(sorted(allowed)) or 'none'
            raise PatchError('patch_machine_refused',
                             f'A patch cannot make a {profile.name} game a {result_system} one here '
                             f'(machines with the same processor: {names}).', reason=result_system)
        result = allowed[result_system]
    try:
        if patch_file.stat().st_size > MOST_PATCH_BYTES:
            raise PatchError('patch_unknown_format', 'This file is too large to be a patch.')
        patch = patch_file.read_bytes()
    except OSError as exc:
        raise PatchError('patch_unreadable', f'The patch cannot be read: {exc.strerror or exc}', reason=str(exc)) from None
    if detect(patch) is None:
        apply_patch(b'', patch)                             # raises the unknown-format refusal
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
        stem = _safe_file_stem(title)
        if target in ('file', 'archived_file'):
            raw, suffix = None, source.suffix
            if target == 'archived_file':
                from .systems import archive_rom
                try:
                    suffix, raw = archive_rom(source)
                except Exception as exc:
                    raise PatchError('patch_game_unreadable', f'The cartridge cannot be read from its ZIP: {exc}',
                                     reason=str(exc)) from None
            applied, view, source_crc = _apply_to_file(profile, source, patch, raw)
            if (view == 'machine_image' or result is not profile) and result.extensions:
                suffix = result.extensions[0]               # the machine's own form, as its first extension names it
            out = staging / f'{stem}{suffix}'
            out.write_bytes(applied.data)
            patched_sha = hashlib.sha256(applied.data).hexdigest()
            replaced = source.name
            queued = out
        else:
            applied, view, out, replaced = _apply_to_disc(source, patch, staging)
            patched_sha = _sha256_file(out)
            source_crc = _crc32_file(source.parent / replaced)
            queued = staging / f'{stem}.cue'
            shutil.copyfile(source, queued)
        record = {
            'schema': SCHEMA, 'title': title, 'hack': hack, 'system': result.id,
            'created_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'original': {'title': base_title, 'file': source.name, 'path': str(source), 'sha256': original.sha256,
                         'system': original.system, 'replaced': replaced,
                         # What the player compares with the CRC a readme names: IPS and PPF without a block check nothing.
                         'crc32': f'{source_crc:08X}'},
            'patch': {'file': patch_file.name, 'sha256': hashlib.sha256(patch).hexdigest(), 'format': applied.format,
                      'format_name': FORMAT_NAMES[applied.format], 'check': applied.check, 'checked': applied.check in CHECKED,
                      'detail': applied.detail, 'applied_to': view, 'description': applied.description[:500]},
            'patched': {'file': queued.name, 'sha256': patched_sha},
        }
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
