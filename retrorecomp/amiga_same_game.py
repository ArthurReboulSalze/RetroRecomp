"""The same Amiga game in another archive: a WHDLoad install packed again (another LHA tool, other dates, another collection's
icons and readme, an .hdf of an .lha) is not converted a second time beside the first (MIT).

A game's identity stays the SHA-256 of the file the player gave (amiga.py): reports, saves, paths and the library are keyed by it,
and nothing here changes that. Two files of one install differ in their bytes as soon as they were packed again: a player who
converted a WHDLoad collection, then queued another collection of the same games (2,300 of them, 21 December 2026), saw every row
« waiting », and « Convert all » would have converted each game again beside the first (« Game (2).exe »).

Asked by the batch only, just before a game is built (same_game.py): never during a scan, which reads nothing more for it
(Arthur's measures of 27 December 2026 on a NAS: a scan that opened the old archives read a third more and waited 20 to 40 seconds
for a PC switched off). The old archives are never opened: a converted game is known by its report's `recovery` record
(amiga_conversion.recovery_record: the SHA-256 of the slave and of every file the game holds, and the icon's CUSTOM and DATA
lines), so an archive moved or deleted since, or an .hdf beside an .lha, still matches.

The key is what makes the exported game what it is, from both sides alike:
- the slave's SHA-256 and each data file's path below the data folder (letter case ignored) and SHA-256, the install's packaging left
  out (a readme, a guide, a FILE_ID.DIZ, a launcher's picture, icons);
- the icon's CUSTOM1..5 and DATA lines (the slave's options and its data folder);
- the video the conversion gives the game (« NTSC » in the archive's name: amiga_conversion.ntsc_install);
- the pads (a CD32 folder or the slave's own words give CD32 pads instead of joysticks: amiga_conversion.cd32_pad);
- the core it is converted with (machine_cores: RR-Chips, vAmiga). The same key but for the core is the same game made with another core:
  when the player names a core, the version made with the other one is replaced by the new one (`same_game_exports`, one_version.py);
and the machine, by the folder searched (the Amiga 500's or the Amiga 1200's).

Strict on purpose: two installs that differ in one of these stay two games, and the batch converts the second as before. The worst
case is the old behaviour, never a game left out that is not converted. The queued file's data files are decompressed only when a
converted game has the same slave. A file that cannot be read (cut short, damaged) is not compared, and its conversion says why.

Only a game of this system (the report's `target`) whose executable still holds it (its marker) is answered. A game found
out of date is not built again either: Compiled Games updates it, as any other.

A judge module: it says which converted game a queued file holds; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

import hashlib
import posixpath
import shutil
import struct
from pathlib import Path

from . import report_folders

# Files of an install that are its packaging, not the game (compared by their lower-case name, anywhere below the data folder).
PACKAGING_NAMES = frozenset(('readme', 'readme.txt', 'readme.md', 'read.me', 'file_id.diz', 'igame.iff', 'igame.png',
                             'manual.txt', 'manual.guide', 'manual'))
PACKAGING_SUFFIXES = ('.info', '.guide', '.diz')
# What a damaged file or report raises in the readers (a header cut short is a struct.error, not a ValueError).
UNREADABLE = (OSError, ValueError, struct.error, IndexError, KeyError, StopIteration, TypeError, AttributeError)


def packaging(relative: str) -> bool:
    """Whether a file below the data folder is the install's packaging rather than the game's."""
    name = posixpath.basename(relative).casefold()
    return name in PACKAGING_NAMES or name.endswith(PACKAGING_SUFFIXES)


def key(slave_sha256: str, files, tooltypes, ntsc: bool, cd32: bool, core: str) -> str:
    """The key of a game (see the module's text). `files`: (path below the data folder, SHA-256); `tooltypes`: the icon's
    CUSTOM and DATA lines as the conversion read them; `core`: '' for the machine's primary core, else its id."""
    digest = hashlib.sha256(b'rr-amiga-same-game\0' + f'{slave_sha256}\0{int(ntsc)}\0{int(cd32)}\0{core}\0'.encode())
    for line in sorted(text.strip() for text in tooltypes):
        digest.update(f't\0{line}\n'.encode('utf-8', 'surrogateescape'))
    for name, sha in sorted((name.casefold(), sha) for name, sha in files if not packaging(name)):
        digest.update(f'f\0{name}\0{sha}\n'.encode('utf-8', 'surrogateescape'))
    return digest.hexdigest()


def report_core(system: str, report: dict) -> str | None:
    """The core a report's game was built with, as `key` takes it ('' the primary); None for a core this version does not declare."""
    from . import machine_cores
    if not machine_cores.cores(system):
        return ''
    found = machine_cores.core_of_report(system, report)
    if found is None:
        return None
    return '' if found == machine_cores.primary(system) else found.id


def report_key(report: dict, system: str) -> tuple[str, str] | None:
    """(slave SHA-256, key) of a converted WHDLoad game from its report; None for a report without a recovery record (a floppy game,
    a report of 1.12 or before), one rebuilt by the scan, of an unknown core, or one that cannot be read."""
    try:
        rom, recovery, whdload = report.get('rom'), report.get('recovery'), report.get('whdload')
        if (not isinstance(rom, dict) or not str(rom.get('format', '')).startswith('whdload-') or report.get('rebuilt')
                or not isinstance(recovery, dict) or not isinstance(whdload, dict)):
            return None
        slave = recovery['slave'][1]
        files = [(str(name), str(sha)) for name, sha in recovery['files']]
        tooltypes = [str(text) for text in recovery.get('tooltypes') or ()]
        ntsc, cd32 = whdload.get('video') == 'NTSC', whdload.get('pad') == 'CD32 pad'
        core = report_core(system, report)
    except UNREADABLE:
        return None
    if core is None or not report_folders.valid(slave):
        return None
    return slave, key(slave, files, tooltypes, ntsc, cd32, core)


def _tooltypes(blob: bytes, install) -> list[str]:
    """The icon's CUSTOM and DATA lines, as amiga_conversion.recovery_record keeps them."""
    from . import amiga_media, amiga_whdload
    icon = amiga_whdload.slave_icon(amiga_media.members(blob), install.slave_path)
    if icon is None:
        return []
    return [text for text in amiga_whdload.icon_strings(amiga_media.extract(blob, icon))
            if amiga_whdload._CUSTOM.match(text.strip()) or amiga_whdload._DATA_TOOLTYPE.match(text.strip())]


def _slave(reading) -> bytes:
    from . import amiga_media, amiga_whdload
    blob = reading.data()
    path = amiga_whdload.install(blob, choose=reading.slave_path).slave_path
    return amiga_media.extract(blob, next(member for member in amiga_media.members(blob) if member.name == path))


def family(reading) -> str | None:
    """The slave's SHA-256 of a queued install; None for a game on floppy disks, which no other file is compared with."""
    from . import amiga_conversion
    return None if amiga_conversion.is_floppy(reading) else hashlib.sha256(_slave(reading)).hexdigest()


def facts(reading) -> dict:
    """What the name or the folder of a file says of the game to be made from it: its video standard and its pads, as the report has them."""
    from . import amiga_conversion
    found = {'standard': 'ntsc' if amiga_conversion.ntsc_install(reading) else 'pal'}
    if not amiga_conversion.is_floppy(reading):
        found['pad'] = 'CD32 pad' if amiga_conversion.cd32_pad(reading, _slave(reading)) else 'joystick'
    return found


def same_game_export(system: str, reading, machine_folder, reports, core: str = '') -> Path | None:
    """The first of `same_game_exports` made with this core, or None."""
    return next((executable for _, executable, _, _ in same_game_exports(system, reading, machine_folder, reports, (core,))), None)


def same_game_exports(system: str, reading, machine_folder, reports, cores) -> list[tuple[str, Path, Path, dict]]:
    """[(core, executable, its report, what it says)] of the same game converted from other files with one of `cores`, in `machine_folder`.
    `system`: the machine's id; `reading`: the queued file as the machine reads it (amiga.AmigaInput); `reports`: the folder's reports as
    the batch read them, [(path, content)]; a core: '' for the machine's primary one, else its id. The queued file's own identity is never
    answered here (the batch's own export of it is found before)."""
    from . import amiga_conversion, amiga_media, amiga_whdload
    if not any(_slave_of(report) and report_core(system, report) in cores for _, report in reports):
        return []               # no game made with these cores: the queued file is not read for it
    try:
        if amiga_conversion.is_floppy(reading):
            return []
        blob = reading.data()
        install = amiga_whdload.install(blob, choose=reading.slave_path)
        slave = amiga_media.extract(blob, next(m for m in amiga_media.members(blob) if m.name == install.slave_path))
    except UNREADABLE:
        return []
    slave_sha = hashlib.sha256(slave).hexdigest()
    from .platforms import target_id
    here = target_id()
    candidates = []
    for path, report in reports:
        if _slave_of(report) != slave_sha:
            continue                # the slave first: most reports end here, before their key is built (Arthur, 28 December)
        if report['rom'].get('sha256') == reading.sha256 or report.get('target', here) != here:
            continue                # the file's own game, or a game built for another system in a folder they share
        keyed = report_key(report, system)
        if keyed is not None:
            candidates.append((str(path), report, keyed[1]))
    if not candidates:
        return []               # no converted game has this slave: nothing more is read
    try:
        files = [(name, hashlib.sha256(amiga_media.extract(blob, member)).hexdigest())
                 for name, member in install.files.items() if not packaging(name)]
        said = (slave_sha, files, _tooltypes(blob, install), amiga_conversion.ntsc_install(reading), amiga_conversion.cd32_pad(reading, slave))
        wanted = {key(*said, core): core for core in cores}
    except UNREADABLE:
        return []
    exports = []
    for path, report, found in sorted(candidates, key=lambda entry: entry[0]):
        name = report.get('executable')
        if found in wanted and isinstance(name, str) and name and Path(name).name == name:
            executable = Path(machine_folder) / name
            if report_folders.is_there(executable) and _holds(executable, report['rom'].get('sha256')):
                exports.append((wanted[found], executable, Path(path), report))
    return exports


# What a game keeps in its own folder beside its saves, the same for both cores (amiga_player.c): the pad, the mouse port and the CPU's speed.
OWN_SETTINGS = ('player.cfg', 'port1.cfg', 'cpu.cfg')


def _own_folder(machine_folder, report: dict, saves: bool) -> Path:
    """`datas/games/amiga-<identity>` of a report's game; `saves`: the one that holds the files it saves, its archive's for a game of several
    (RR_AMIGA_SAVES_IDENTITY). ValueError for a report that names none."""
    rom = report.get('rom') if isinstance(report.get('rom'), dict) else {}
    identity = (saves and rom.get('archive_sha256')) or rom.get('sha256')
    if not report_folders.valid(identity):
        raise ValueError('a report names no ROM')
    return Path(machine_folder) / 'datas' / 'games' / f'amiga-{identity}'


def carry_saves(machine_folder, former: dict, report: dict) -> str:
    """The files the former version of a game saved, and its settings, copied for the one made from another file (`former`, `report`: their
    reports) where that one has none: both name them by the install's own files, which are the same. Quick states and last sessions are
    not: they are their build's. Never over a file; a copy that stops half way has another name. The sentence for the log."""
    source, wanted = (_own_folder(machine_folder, each, True) / 'saves' for each in (former, report))
    before, own = (_own_folder(machine_folder, each, False) for each in (former, report))
    for name in OWN_SETTINGS:
        if (before / name).is_file() and not (own / name).exists():
            own.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(before / name, own / name)
    if source == wanted or not source.is_dir() or not any(source.iterdir()):
        return ''
    if wanted.is_dir() and any(wanted.iterdir()):
        return f'it has saves of its own already; those of the former version stay in {source.relative_to(machine_folder).as_posix()}.'
    wanted.parent.mkdir(parents=True, exist_ok=True)
    part = wanted.with_name('saves.part')
    shutil.rmtree(part, ignore_errors=True)
    try:
        shutil.copytree(source, part)
        if wanted.is_dir():
            wanted.rmdir()
        part.rename(wanted)
    finally:
        shutil.rmtree(part, ignore_errors=True)
    return f'the saves of the former version were copied for this one; the first stay in {source.relative_to(machine_folder).as_posix()}.'


def _slave_of(report) -> str | None:
    """The slave's SHA-256 a report's recovery record holds, None for any other report; nothing else of it is read."""
    try:
        if isinstance(report, dict) and isinstance(report.get('rom'), dict):
            value = report['recovery']['slave'][1]
            return value if isinstance(value, str) else None
    except UNREADABLE:
        pass
    return None


def _holds(executable: Path, identity) -> bool:
    """Whether the executable is still the report's game: a game deleted by hand whose name another game took since names
    that game in its marker (batch._embedded_export_identity), and is not a match. An executable without a marker is the
    report's, as the batch's own lookups take it."""
    from .batch import _embedded_export_identity
    marker = _embedded_export_identity(executable)
    return marker is None or marker == identity
