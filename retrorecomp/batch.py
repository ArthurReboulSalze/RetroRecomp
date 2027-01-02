"""Bounded mixed-console ROM queue and atomic per-console exports."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Event, Lock
import time

from .core import slug, executable_name, ConversionError, StopRequested, reset_stop, serialized_setup
from .i18n import tr
from .library import atomic_json, file_sha256
from .build_cleanup import release_build
from . import bios_choice, conversion_counts, core_budget, disc_digests, export_identity, machine_cores, one_reading, one_version, player_copies, report_folders, same_game, title_saves
from . import __version__, timings
from .publishing import publish_build, stage_build
from .report_schema import fallback_summary, with_schema_v2
from .rom_patch import patched_title
from .systems import (ALL_PROFILES, profile_for_path, get_profile, drop_foreign_options, find_profile,
                      UnsupportedConsoleError, ConsoleMismatchError)

disc_digests.bind()


def _write_report(path: Path, report: dict) -> dict:
    """Write the report again after the fields the batch adds (the converter wrote it in schema 2 beside its own
    keys): the schema-2 sections are derived anew from the keys, so they carry what was added. A report that
    no converter wrote in schema 2 (a stand-in, or a machine whose writer is not on it yet) is written as it is.
    The time of each phase so far (retrorecomp/timings.py) is written with it, each time, so the last write holds
    the whole conversion."""
    figures = timings.snapshot()
    if figures is not None:
        report = {**report, 'timings': figures}
    paused = timings.paused_seconds()
    if paused >= 0.05:
        # U13: the window's Pause held this conversion; ``timings`` leave it out, the other time figures do not
        report = {**report, 'paused_seconds': round(paused, 1)}
    if 'schema' in report:
        report = with_schema_v2(report)
    atomic_json(path, report)
    return report


@dataclass
class BatchItem:
    path: Path
    title: str
    system: str = ""
    sha256: str = ""
    size: int = 0
    error: str = ""
    cover: Path | None = None
    video_hint: str = ""
    standard_override: str | None = None
    selected_system: str = ""
    unknown: bool = False
    skipped: bool = False
    refusal: str = ""          # why the machine's own source is refused (an interface string), shown in the row's status
    variant: str = ""          # one game of a file that holds several (the profile's `variants`): docs/ARCHITECTURE.md
    edition: str = ""          # the label the queue gave this edition of a game it holds several of (editions.py), '' none
    # The title a readable one replaced (gui_titles: the file's own name) and whether a readable one was looked for already.
    file_title: str = ""
    title_checked: bool = False
    # The parts of this game exported as games of their own by an earlier conversion (earlier_exports: a PlayStation game converted
    # one exe per disc before 1.20.0), their identities in order; and the row's choice for them: « Replace » takes disc 1's name.
    earlier: tuple = ()
    replace_earlier: bool = False
    # What this row makes beside this computer's game: `android` (« PC and Android », android_copies.py). Empty: the PC's game alone.
    also_for: tuple = ()

    # Not a field (no queue keeps it): the player asked for this very game, not for all of them or a folder (bios_choice.STAYS).
    picked = False
    # Nor is it kept: the same as `also_for`, asked by the list « For » and not by this row's own menu. The list's present choice decides it again.
    also_by_list = False
    # Not a field either: what else is built from this game's project, given its report and that report's file before the project goes (android_build).
    also_build = None

    def __post_init__(self):
        self.earlier = tuple(self.earlier or ())      # a recovered queue gives it back as a JSON list
        self.also_for = tuple(self.also_for or ())

    @property
    def key(self) -> str:
        """The name a report folder had up to 1.15.3 (`<title slug>-<sha12>`) and the stem of the oldest exports: never where
        a report is looked for (report_folders finds it by the game's identity)."""
        return f"{slug(self.title)}-{self.sha256[:12]}"


def source_variants(system, path: Path) -> list[tuple[str, str]]:
    """The games of a file that holds several, as (key, title), from the profile's optional `variants(path)` hook
    (docs/ARCHITECTURE.md, « Variants »); empty for a file of one game, and for every machine without the hook."""
    hook = getattr(system, 'variants', None)
    found = list(hook(path)) if hook is not None else []
    return found if len(found) >= 2 else []


def read_source(system, path: Path, variant: str = ''):
    """The machine's reading of `path`, or of one game in it (`variant`); its `sha256` is the item's identity."""
    if not variant:
        from .format_routing import prepared_reading
        prepared = prepared_reading(system, path)       # a cartridge outside the machine's catalogue (neogeo_homebrew)
        if prepared is not None:
            return prepared
    return system.read_rom(path, variant=variant) if variant else system.read_rom(path)


def _variant_with(path: Path, selected_system: str | None, identity: str) -> str:
    """The key of the game of `path` whose identity is `identity` (a report's rom.sha256, a recipe's), '' when the file holds one
    game or none of its games has it."""
    try:
        system = profile_for_path(path, selected_system)
        return next((key for key, _ in source_variants(system, path)
                     if read_source(system, path, key).sha256 == identity), '')
    except (UnsupportedConsoleError, ConversionError, OSError, ValueError):
        return ''


def identify_all(path: Path, selected_system: str | None = None) -> list[BatchItem]:
    """Every game of `path`: one item, or one per game of a file that holds several (`source_variants`), each with its own
    identity, title and export. Use it wherever a file becomes rows; `identify` with `identity` finds one of them again.
    The file is recognised once: its games are asked for only when the machine's reader refused it as several (`refusal`)."""
    with one_reading.one_file():
        return _identify_all(path.resolve(), selected_system)


def _identify_all(path: Path, selected_system: str | None) -> list[BatchItem]:
    first, system = _identified(path, selected_system, scan=True)
    if not first.refusal or system is None:
        return [first]
    games = source_variants(system, path)
    if not games:
        return [first]
    return [_identified(path, selected_system, system, key, title)[0] for key, title in games]


def identify(path: Path, selected_system: str | None = None, *, variant: str = '', identity: str = '') -> BatchItem:
    """The batch item of `path`. `variant` names one game of a file that holds several; `identity` (what a report or a recipe
    recorded) finds that game again. A file of several games read without either is refused with its reason (`refusal`)."""
    path = path.resolve()
    if identity and not variant:
        variant = _variant_with(path, selected_system, identity)
    return _identified(path, selected_system, variant=variant)[0]


def audio_cd(path: Path) -> bool:
    """Whether the file is a disc of CD audio tracks alone: a soundtrack or a music CD, which any disc machine's import can meet."""
    if path.suffix.casefold() not in ('.cue', '.ccd', '.chd'):
        return False
    from . import psx_disc
    try:
        disc = psx_disc.open_disc(path)
    except (OSError, ValueError):
        return False
    try:
        return psx_disc.audio_only(disc)
    finally:
        disc.close()


def _remembers(system) -> bool:
    """A machine whose files a scan names again without reading them (disc_digests.known_identity): a disc is read whole for its
    identity; its title is the file's own name, never one the reading gives."""
    return 'disc' in (getattr(system, 'media_kinds', None) or ()) and not system.title_from_romset


def _identified(path: Path, selected_system: str | None, system=None, variant: str = '', variant_title: str = '', scan: bool = False):
    """(the item, the profile that recognised the file or None): `system` given, the file is not recognised again. `scan`: a disc file
    a scan already identified, whose files did not change since, is named from what that scan remembered (disc_digests)."""
    stem = path.stem.encode('utf-8', 'replace').decode('utf-8')       # a Linux file name need not be UTF-8; the game's title is
    title = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", stem).strip() or stem
    files = None
    if scan and system is None and not variant:
        known = disc_digests.known_identity(path, selected_system or '')
        profile = find_profile(known['system']) if known is not None else None
        if profile is not None and _remembers(profile):
            return BatchItem(path, patched_title(path) or title, profile.id, known['sha256'], known['size'],
                             video_hint=known['video_hint'], selected_system=selected_system or ""), profile
        files = disc_digests.input_files(path)      # as they are before the reading: a file that changes meanwhile is read again
    try:
        system = system or profile_for_path(path, selected_system)
        rom = read_source(system, path, variant)
        if variant:
            # The game's own name (its brackets kept: they may be all that sets two games of one file apart).
            title = variant_title or dict(source_variants(system, path)).get(variant) or title
        if system.title_from_romset:
            title = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", rom.title.split(' / ',1)[0]).strip() or path.stem
        # A copy the player patched (rom_patch.py) keeps « Title [hack] », which the bracket rule above would drop.
        title = patched_title(path) or title
        byte_size = rom.size if hasattr(rom, 'size') else len(rom.data)
        with disc_digests.remembered():         # a disc is read whole for its identity: known at once when its files did not change
            identity = rom.sha256
        item = BatchItem(path, title, system.id, identity, byte_size,
                         video_hint=system.default_video_mode(path),
                         selected_system=selected_system or "", variant=variant)
        if files and _remembers(system):
            disc_digests.remember_identity(path, selected_system or '', files, item)
        return item, system
    except ConsoleMismatchError as exc:
        return BatchItem(path, title, system=exc.detected_system, error=str(exc),
                         selected_system=selected_system or "", skipped=True), None
    except UnsupportedConsoleError as exc:
        if not getattr(exc, 'refusal', None) and audio_cd(path):
            # Asked after every machine, so a disc one of them reads or refuses in its own words keeps that answer (a CD-i Ready
            # disc is audio tracks too). No unknown system: it is known for what it is, and there is nothing to convert.
            return BatchItem(path, title, error=f'{path.name}: an audio CD (CD audio tracks only): there is no game on it to convert.',
                             refusal='audio_cd', skipped=True, selected_system=selected_system or ''), None
        if getattr(exc, 'refusal', None):
            # The machine's own source, refused as it is (an Amiga archive of several games): the row names the machine and says
            # why in the words of `exc.refusal`, an interface string, instead of « Unknown console ».
            # A format no machine reads (format_routing.UnreadFormatError) names no machine: it is an unrecognised row, with its reason.
            return BatchItem(path, title, system=exc.detected_system, error=str(exc), refusal=exc.refusal,
                             unknown=not exc.detected_system, selected_system=selected_system or ""), system
        return BatchItem(path, title, error=str(exc), unknown=True,
                         selected_system=selected_system or ""), None
    except Exception as exc:            # whatever a reader raises on a damaged file (zlib.error, struct.error): this item's error
        return BatchItem(path, title, error=str(exc) or type(exc).__name__, selected_system=selected_system or ""), None


def _variant_titles(items: list[BatchItem]) -> dict[int, str]:
    """The export title of each edition of a game that has several in the batch, or that the queue labelled (editions.py:
    the machine's label, then the file's name, then « version A/B »)."""
    from . import editions
    return {index: f'{items[index].title} ({label})' for index, label in editions.labels(items).items()}


def _embedded_export_identity(path: Path, seen=None) -> str | None:
    """Recover our exact cartridge marker, including from compacted EXEs. `seen`: called with each piece of the file as the first pass reads it, for
    a caller that wants more of the same read (compiled_games.ExeRead); it is then told of a read that fails (OSError) instead of « no marker »."""
    explicit = re.compile(re.escape(b'[Retro-Recomp]\x00') + rb'([0-9a-f]{64})\x00')
    legacy = re.compile(rb'(?<![0-9a-f])([0-9a-f]{64})\x00')
    branded = False
    try:
        with path.open('rb') as stream:
            header = stream.read(4)
            if not header.startswith((b'MZ', b'\x7fELF')):
                return None
            def scan(pattern, track_brand=False):
                nonlocal branded
                found, carry = set(), b''
                stream.seek(0)
                while chunk := stream.read(1024 * 1024):
                    data = carry + chunk
                    if track_brand and seen is not None:
                        seen(chunk)
                    elif seen is not None:
                        seen.go_on()                    # the second pass is as long as the first: Stop is heard in it too
                    if track_brand:
                        branded |= b'[Retro-Recomp]' in data
                    # Enough overlap for a full marker plus its lookbehind.
                    # Ignore matches wholly inside it: the first overlap byte
                    # is not the file start and must not invent a legacy SHA.
                    for match in pattern.finditer(data):
                        if match.end() > len(carry):
                            found.add(match[1])
                            if seen is not None:
                                seen.markers = len(found)
                            if len(found) == 2:
                                return found
                    carry = data[-96:]
                return found
            marked = scan(explicit, track_brand=True)
            if marked:
                return next(iter(marked)).decode('ascii') if len(marked) == 1 else None
            # Legacy SHA scanning is costlier. Modern explicit markers do not
            # need it, even when the marker is at the very end of a large game.
            identities = scan(legacy) if branded else set()
    except OSError:
        if seen is not None:
            raise
        return None
    if not branded:
        return None
    # Older generated runtimes used separate brand and null-terminated SHA
    # strings. Preserve their existing fail-closed, unique-identity rule.
    return next(iter(identities)).decode('ascii') if len(identities) == 1 else None


def _foreign_binary(path: Path) -> bool:
    """Never retire another target's game from a shared export folder."""
    try:
        with path.open('rb') as stream:
            header = stream.read(20)
    except OSError:
        return False
    if header.startswith(b'MZ'):
        return os.name != 'nt'
    if header.startswith(b'\x7fELF'):
        if os.name == 'nt':
            return True
        from .platforms import target_id
        machine = 183 if target_id().endswith('arm64') else 62
        return len(header) < 20 or header[4:6] != b'\x02\x01' or int.from_bytes(header[18:20], 'little') != machine
    return False


def _unknown_machine(record) -> bool:
    """A report, or an executable's identity record, that names a machine this converter has no profile for."""
    system = record.get('system') if isinstance(record, dict) else None
    machine = system.get('id') if isinstance(system, dict) else None
    return isinstance(machine, str) and find_profile(machine) is None


def _proven_ours(path: Path, reports: list) -> bool:
    """`path` is an export of a machine this converter knows: its identity record says so, or a report of one (`reports`,
    never one the scan rebuilt) holds the receipt of these very bytes."""
    if isinstance((export_identity.read(path) or {}).get('system'), dict):
        return True                                   # the caller has ruled out an unknown one
    receipts = [report['export_receipt'].get('sha256') for report in reports
                if report.get('executable') == path.name and isinstance(report.get('export_receipt'), dict)]
    try:
        return bool(receipts) and file_sha256(path) in receipts
    except OSError:
        return False


def newer_export(folder: Path, identity: str, executables=()) -> bool:
    """Whether `folder` (one console's export folder) holds an export of this dump made for a machine this converter does
    not know, so by a later Retro-Recomp: nothing of the dump is then rebuilt over, replaced or deleted (14 December 2026).

    Said by the identity record at the end of one of `executables` (the files the caller would touch), or by a conversion
    report of the dump: a folder of `datas/reports` with the dump's first 12 hex digits in its name, which a later release
    keeps. Such a report holds while its executable, or one of `executables`, is there and not proven ours (a renamed
    export; a report left behind by a deleted one holds nothing against our own). An unreadable report says nothing."""
    folder = Path(folder)
    files = [Path(path) for path in executables if Path(path).is_file()]
    if any(_unknown_machine(export_identity.read(path)) for path in files):
        return True
    newer, known = [], []
    for path in (folder / 'datas/reports').glob(f'*{identity[:12]}*/conversion-report.json'):
        report = report_folders.read_report(path)
        if _unknown_machine(report):
            newer.append(report.get('executable'))
        elif isinstance(report, dict) and not report.get('rebuilt'):
            known.append(report)
    if not newer:
        return False
    named = [folder / name for name in newer if isinstance(name, str) and name and Path(name).name == name]
    return not all(_proven_ours(path, known) for path in {*files, *(path for path in named if path.is_file())})


def _read_reports(output: Path, cancel=None) -> list:
    """(path, content) of every report of a machine's folder that can be read."""
    found = []
    for path in report_folders.report_files(output):
        if cancel and cancel.is_set():
            break
        report = report_folders.read_report(path)
        if report is not None:
            found.append((path, report))
    return found


def _export_records(output: Path, *, identities: set[str] | None = None, cancel=None, reports=None):
    """Recover exact ROM ownership from reports (`reports`: already read, _read_reports) or branded generated EXEs."""
    reported = {}
    for path, report in _read_reports(output, cancel) if reports is None else reports:
        if cancel and cancel.is_set():
            return
        try:
            name, identity = report['executable'], report['rom']['sha256']
            if Path(name).name != name or (os.name == 'nt' and not name.lower().endswith('.exe')):
                continue
            from .platforms import target_id
            if report.get('target', target_id()) != target_id():
                continue
            if not isinstance(identity, str) or not re.fullmatch('[0-9a-f]{64}', identity):
                continue
            record = reported.setdefault(name.casefold(), (name, set()))
            record[1].add(identity)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    for name, claims in reported.values():
        if cancel and cancel.is_set():
            return
        # Reports are cheap metadata. Opening every unrelated generated EXE
        # can make a one-game conversion wait on hundreds of filesystem checks.
        # Keep *all* claims for a selected filename to detect stale/conflicting
        # revision reports, but inspect only identities needed by this queue.
        if identities is not None and claims.isdisjoint(identities):
            continue
        if _foreign_binary(output / name):
            continue
        # A bundle (docs/BUNDLES.md) is never one game's export, even where a stale report of a deleted game names its file:
        # it is never listed as that game, set aside or overwritten by that game's next conversion (bundle review S4).
        from .bundle_format import is_bundle
        if is_bundle(output / name):
            continue
        # A deleted/replaced export can leave older revision reports using the
        # same filename. The current binary's branded identity wins over those
        # conflicting records; ambiguous/unbranded files remain protected.
        embedded = _embedded_export_identity(output / name) if len(claims) > 1 else None
        for identity in ({embedded} if embedded else claims):
            if identities is None or identity in identities or len(claims) > 1 and not embedded:
                yield name, identity
    # Reports can be deleted while games and the converter library remain.
    # Every generated runtime embeds its full null-terminated ROM SHA256.
    # Require our runtime marker and a unique identity; preserve unknown files.
    index = None
    for path in sorted(output.glob('*.exe') if os.name == 'nt' else output.iterdir()):       # of two, the same one on every system
        if cancel and cancel.is_set():
            return
        if not path.is_file():
            continue
        if path.name.casefold() in reported:
            continue
        # The list's index of the folder (compiled_games.ExeIndex) says which game a file already read is: another game than this queue's is not
        # read whole again at each conversion. One of this queue's is: what it proves decides what may be written over.
        if index is None:
            from .compiled_games import ExeIndex
            index = ExeIndex(output)
        try:
            facts = index.known(path, path.stat())
        except OSError:
            continue
        # (« no game inside » is not taken from it: the file says so itself, before anything is written over)
        if facts is not None and (facts.get('bundle') or facts.get('identity') and identities is not None and facts['identity'] not in identities):
            continue
        if _foreign_binary(path):
            continue
        from .bundle_format import is_bundle
        if is_bundle(path):
            continue
        identity = _embedded_export_identity(path)
        if identity and (identities is None or identity in identities):
            yield path.name, identity


def reported_owner(path: Path, identity: str) -> bool:
    """The queue's ownership rule for one file: reports beside it claim it for
    this exact cartridge only. Old exports (before receipts and embedded
    markers) are recognized this way, as the batch already overwrites them."""
    claims = {found for name, found in _export_records(path.parent, identities={identity})
              if name.casefold() == path.name.casefold()}
    return claims == {identity}


def system_output(output: Path, system_id: str) -> Path:
    """Route every batch, including a custom destination, by console."""
    return output.resolve() / get_profile(system_id).export_folder


def same_source(item: BatchItem, name: str, original) -> bool:
    """Whether the export `name` was made from this row's file: by the names its reports give their source (`original`, casefolded
    stems), else by its own name."""
    stem = Path(name).stem.casefold()
    return (item.path.stem.casefold() in original if original else
            stem == item.title.casefold() or stem.startswith(item.title.casefold() + ' (') or stem == item.key.casefold())


def kept_name(names, base: str, plain: str, free=lambda name: True) -> str | None:
    """The exe, among a game's own `names`, that its conversion replaces and whose name it keeps: `base` (its title with its edition's
    label) or `plain` (its title) first, then a labelled or numbered one; None: the conversion takes a new name. `free`: the name may be
    taken. player_copies.offered chooses by it too, so the question before a line is about what the conversion then does."""
    from .editions import LABEL_PATTERN
    ending = r'\.exe' if os.name == 'nt' else ''
    bare = lambda name: re.escape(name[:-4] if os.name == 'nt' else name)
    for name in sorted(names, key=lambda value: (value.casefold() != base.casefold(), value.casefold() != plain.casefold(),
                                                 os.path.splitext(value)[0].casefold() if os.name == 'nt' else value.casefold())):
        # An edition converted already keeps its name, whatever label the batch gives it now (« A-Train (version B) »
        # or « A-Train » stays when its label becomes « De »: Arthur, 21 December 2026, no rename on a reconversion).
        preserved_edition = re.fullmatch(bare(plain) + f'(?:{LABEL_PATTERN})?' + ending, name)
        if (name == base or preserved_edition or re.fullmatch(bare(base) + r' \(\d+\)' + ending, name)) and free(name):
            return name
    return None


# In a game's report: its exe keeps the name it has, that of the version made with another core whose place it took (one_version), at its next
# conversions too; any other game is named by its title.
NAME_KEPT = 'name_kept'


class _OutputNames:
    """Snapshot existing ownership before workers start writing reports."""

    def __init__(self, output: Path, *, identities: set[str] | None = None, cancel=None):
        self.output = output
        self.owners: dict[str, set[str]] = {}
        self.original: list[tuple[Path, str]] = []
        self.sources: dict[tuple[str, str], set[str]] = {}
        # Every report of the folder by its game (report_folders): where a conversion of the game writes, whatever the
        # folder's name (a title up to 1.15.3).
        self.reports: dict[str, list] = {}
        self.kept_names: dict[str, Path] = {}           # the games that keep a name which is not their title's (NAME_KEPT)
        self.unfinished: dict[str, tuple] = {}          # the ones whose last conversion stopped halfway (one_version.REPLACES): report, content
        self.made: set[str] = set()                     # where this batch has put games: nothing it does removes one
        self.naming = Lock()
        read = _read_reports(output, cancel)            # once, for the owners below too
        self.read = read                                # and for same_game, just before a game is built
        for path, report in read:
            try:
                found = report_folders.entry(path, report)
                if found is not None:
                    self.reports.setdefault(found.identity, []).append(found)
                    if report.get(NAME_KEPT) is True:
                        self.kept_names[found.identity] = output / found.executable
                    if report.get(one_version.REPLACES):
                        self.unfinished[found.identity] = path, report
                name = report['executable']
                source = report['rom']['name']
                identity = report['rom']['sha256']
                if Path(name).name == name and isinstance(source, str) and isinstance(identity, str):
                    self.sources.setdefault((name.casefold(), identity), set()).add(Path(source).stem.casefold())
            except (OSError, ValueError, KeyError, TypeError):
                continue
        for name, identity in _export_records(output, identities=identities, cancel=cancel, reports=read):
            self.owners.setdefault(name.casefold(), set()).add(identity)
            self.original.append((output / name, identity))
        self.existing = {path.name.casefold() for path in output.iterdir()}
        self.reserved: dict[str, str] = {}

    @classmethod
    def again(cls, names: '_OutputNames', identities, cancel=None) -> '_OutputNames':
        """The folder read once more, after something in it changed that no row of this batch made; what this batch holds goes on."""
        fresh = cls(names.output, identities=identities, cancel=cancel)
        fresh.made, fresh.reserved, fresh.naming = names.made, names.reserved, names.naming
        fresh.unfinished = {identity: left for identity, left in fresh.unfinished.items() if identity in names.unfinished}
        return fresh

    def report_folder(self, item: BatchItem, executable: Path | None = None) -> Path:
        """The folder this game's conversion writes its report into: its existing one, else its new name (report_folders)."""
        return report_folders.folder_for(self.output, item.sha256, executable=executable.name if executable else '',
                                         entries=self.reports.get(item.sha256, ()), fallback=item.key)

    def report_of(self, item: BatchItem, executable: Path) -> Path:
        return self.report_folder(item, executable) / report_folders.REPORT

    def matching_export(self, item: BatchItem) -> Path | None:
        """The executable of this game's previous export: the one the queue shows (report_folders.find_export) when it is this
        game's for sure (`owners`), else the first that is there."""
        own = [path for path, identity in self.original if identity == item.sha256 and report_folders.is_there(path)]
        shown = report_folders.find_export(self.output, item.sha256, entries=self.reports.get(item.sha256, ()))
        if shown is not None and shown.executable in own:
            return shown.executable
        # one made from this file before another: a copy the player named never makes the game « there under another name »
        return next((path for path in own if self.same_source_name(item, path)), own[0] if own else None)

    def same_source_name(self, item: BatchItem, previous: Path) -> bool:
        return same_source(item, previous.name, self.sources.get((previous.name.casefold(), item.sha256)))

    def titled(self, item: BatchItem, export_title: str | None, path: Path | None) -> bool:
        """Whether this exe has a name the game's title gives (`kept_name`)."""
        return path is not None and kept_name([path.name], executable_name(export_title or item.title), executable_name(item.title)) is not None

    def reserve(self, item: BatchItem, export_title: str | None = None, replacing=None, keeping: Path | None = None) -> tuple[Path, list[Path]]:
        """The exe's name and the earlier exes of the same game it replaces: those a real report names (player_copies.former_export; the
        others are `copies`). `replacing` (earlier_exports.Earlier): an export of a part of this game whose name the row's « Replace »
        takes, when the game has no export of its own yet; or the same game made from another file with another core (one_version.Former).
        `keeping`: the exe of this dump whose name the new game keeps when none has the game's own: one made with another core, or one that
        kept such a name (NAME_KEPT)."""
        from .player_copies import former_export
        base = executable_name(export_title or item.title)
        own_names = [path.name for path, identity in self.original if identity == item.sha256]
        plain = executable_name(item.title)
        target = None
        if replacing is not None and not own_names and replacing.executable.name.casefold() not in self.reserved:
            target = self.output / replacing.executable.name
        if target is None:
            kept = kept_name(own_names, base, plain, lambda name: self.owners.get(name.casefold()) == {item.sha256}
                             and name.casefold() not in self.reserved)
            if (keeping is not None and report_folders.is_there(keeping) and (kept is None or not report_folders.is_there(self.output / kept))
                    and self.owners.get(keeping.name.casefold()) == {item.sha256} and keeping.name.casefold() not in self.reserved):
                kept = keeping.name
            target = self.output / kept if kept is not None else None
        if target is None:
            candidate = base
            suffix = 2
            while (candidate.casefold() in self.reserved or
                   (candidate.casefold() in self.existing and
                    self.owners.get(candidate.casefold()) != {item.sha256})):
                candidate = executable_name(export_title or item.title, suffix=f' ({suffix})')
                suffix += 1
            target = self.output / candidate
        self.reserved[target.name.casefold()] = item.sha256
        there = target.name if report_folders.is_there(target) else None
        previous = [path for path in self.others(item, target) if former_export(path.name, self.reports.get(item.sha256, ()), there)]
        return target, previous

    def others(self, item: BatchItem, target: Path) -> list[Path]:
        """The other exes of the same game."""
        return [path for path, identity in self.original
                if identity == item.sha256 and self.owners[path.name.casefold()] == {item.sha256} and path != target]

    def copies(self, item: BatchItem, target: Path, previous) -> list[Path]:
        """The player's own among them: kept, unless the window's question was answered « Remove them » (player_copies.settle)."""
        return [path for path in self.others(item, target) if path not in previous and report_folders.is_there(path)]

    def finish(self, target: Path, identity: str, succeeded: bool, result=None, read: bool = True) -> None:
        """`result`: the conversion's. The report it wrote is known from now on, so that the same game in another file of this very line finds
        it (same_game); and the exe's name, which is not `target` when the version there could not make room (set_aside_earlier). `read` False: the
        report is not opened (a machine of one core, whose reports may be large: nothing there asks for it)."""
        self.reserved.pop(target.name.casefold(), None)
        if not succeeded:
            return
        result = result or {}
        for row in result.get('versions_replaced') or ():
            self.forget(Path(row['path']), row['identity'])
        if result.get('executable'):
            target = Path(result['executable'])
            self.reserved.pop(target.name.casefold(), None)
            self.forget(target)
            self.original.append((target, identity))
        self.existing.add(target.name.casefold())
        self.owners[target.name.casefold()] = {identity}
        report = Path(result['report']) if read and result.get('report') else None
        if report is not None and (said := report_folders.read_report(report)) is not None:
            self.read = [(path, content) for path, content in self.read if path != report] + [(report, said)]
            if (found := report_folders.entry(report, said)) is not None:
                self.reports[identity] = [*(entry for entry in self.reports.get(identity, ()) if entry.report != report), found]

    def forget(self, path: Path, identity: str | None = None) -> None:
        """This exe is not that game's any more (`identity`; None: nobody's): its name stays taken while it is there."""
        self.original = [(there, owner) for there, owner in self.original if there.name.casefold() != path.name.casefold()
                         or identity is not None and owner != identity]
        self.owners[path.name.casefold()] = {owner for there, owner in self.original if there.name.casefold() == path.name.casefold()}

    def own_export(self, item: BatchItem, version, emit) -> Path | None:
        """`matching_export`, once the file is asked what it holds: a name a report gives this game may be another game's by now. With a named core
        (`version`), one of another core that proves nothing is no longer this game's either."""
        while (found := self.matching_export(item)) is not None:
            other = version.other(found) if version is not None else None
            record = export_identity.read(found)
            if other is None and record is None or _unknown_machine(record):
                return found                # its end says nothing: as the reports have it, and asked again before it is written over. A later
                # Retro-Recomp's game is left as it is, its whole dump with it (newer_export)
            why = one_version.proves(found, item.system, item.sha256, [data for _, data in self.read if isinstance(data.get('rom'), dict)
                                                                       and data['rom'].get('sha256') == item.sha256])
            if why is None or why == one_version.NO_PROOF and other is None:
                return found
            if other is not None:
                version.stays(found, other, why, emit)
            else:
                emit(f'{item.title}: {found.name} stays ({why}).')
            self.forget(found, item.sha256)
        return None

    def free_name(self, item: BatchItem) -> Path:
        """Another name for a game being published, whose own turns out to be taken: no exe has it, and no other game of the batch gets it."""
        with self.naming:
            path = free_name(self.output, item.title, self.reserved)
            self.reserved[path.name.casefold()] = item.sha256
            return path


def free_name(folder: Path, title: str, reserved=()) -> Path:
    suffix, path = 2, folder / executable_name(title)
    while path.exists() or path.name.casefold() in reserved:
        path = folder / executable_name(title, suffix=f' ({suffix})')
        suffix += 1
    return path


def _replacing(item: BatchItem, game_output: Path, emit, in_use=None):
    """The export of disc 1 whose name the row's « Replace » takes (earlier_exports), or None: « Keep both », no such export, or one
    that is not the converter's own or is being played (said in the log: the new game then keeps its own name)."""
    if not item.replace_earlier or not item.earlier:
        return None
    from . import earlier_exports
    first = next(iter(earlier_exports.found(game_output, item.earlier[:1])), None)
    if first is None:
        return None
    reason = earlier_exports.why_kept(first, [game_output], in_use)
    if reason is not None:
        emit(f'{item.title}: {first.executable.name} is kept ({reason}): the new game keeps its own name.')
        return None
    return first


def _same_game(system, reading, game_output: Path, names, options: dict):
    """The executable of the same game converted from another file (same_game.py: an Amiga install packed again), or None."""
    return same_game.same_game_export(system, reading, game_output, names.read, options)


def earlier_restore(taken) -> bool:
    from .earlier_exports import restore
    return restore(taken)


def _missing_hardware(report_path) -> dict:
    """The result's `missing_hardware`, from a finished report that names hardware the game needs and is not emulated."""
    found = (report_folders.read_report(report_path) or {}).get('missing_hardware')
    return {'missing_hardware': found} if found else {}


# The outcome of a game whose core publishes none (machine_cores.Core): it was built and measured, and no file of the player's changed.
# Neither a success nor a failure: never converted again for it, no original asked for, exit code 0 (docs/COMMAND_LINE.md).
MEASURED = 'measured'


# A row's mark, for `_convert_admitted` alone: the core this game is converted with reads no discovery other players shared.
OWN_PATHS = '_own_paths_only'


class NotPublished(ConversionError):
    """A converter made a game of a core that is developer only (`_Conversion.convert`)."""
    nothing_published = True


def _convert_one(index: int, item: BatchItem, count: int, system, game_output: Path,
                 reports: Path, target: Path, previous_executables: list[Path],
                 emit, options: dict, replacing=None, in_use=None, copies=(), version=None, names=None) -> dict:
    """Convert one game of a batch and publish it: the row's result. `copies`: the player's own (player_copies), only looked at here.
    `version`: what the new game replaces when the player named a core (one_version). `names`: the folder's (_OutputNames), None outside a batch."""
    result = {"rom": str(item.path), "title": item.title, "system": item.system,
              "sha256": item.sha256}
    # Before anything is read or written for this game: what a later converter made stays as it is.
    if newer_export(game_output, item.sha256, [target, *previous_executables, *copies]):
        message = tr('newer_export', options.get('language') or 'en')
        emit(f'[{index+1}/{count} - {item.title}] {message}')
        result.update(status='skipped', message=message)
        return result
    _recorder, clock_token = timings.start()
    try:
        _Conversion(f'{index+1}/{count}', item, system, game_output, reports, target, previous_executables, emit, options,
                    result, replacing, in_use, copies, version, names).run()
    except StopRequested:
        # Killed by Stop: the earlier export, if any, is untouched.
        result.update(status="stopped", message="Conversion arrêtée ; l’export précédent est conservé.")
        emit(f"{item.title} : {result['message']}")
    except Exception as exc:
        if getattr(exc, 'nothing_published', False):
            # A core in development did all it does today, and publishes no game (machine_cores.Core.converter): not a failure, so
            # it is not converted again, and the export there keeps its place, its report and its saves.
            result.update(status=MEASURED, message=str(exc))
            emit(f'{item.title}: {exc}')
            return result
        result.update(status="error", message=str(exc))
        import traceback
        result['_trace'] = traceback.format_exc()[-6000:]       # for its conversion log only, never kept
        if _past_time_limit(exc):
            result['timed_out'] = True
        emit(f"{item.title} : {exc}")
    finally:
        timings.stop(clock_token)
    return result


def leaves_as_it_is(item: BatchItem, game_output: Path, target: Path, report_path: Path, options: dict) -> bool:
    """Whether the batch, asked with these `options`, would find this export current and convert nothing: the same test, before the
    run, with nothing said and no folder's choices written."""
    options = {key: value for key, value in options.items() if key != 'overwrite'}       # convert_batch's own, in no request
    conversion = _Conversion('', replace(item), get_profile(item.system), game_output, report_path.parent, target, [],
                             lambda text: None, options, {})
    conversion.settle_cover()
    conversion.resolve_settings()
    return conversion.is_current() or bool(conversion.own_unread) or conversion.waits_for_choice()


class _Conversion:
    """One game converted and published, in its steps (`run`); `result` is filled for the row."""
    copies: tuple = ()
    names = version = None      # the folder's names in a batch (_OutputNames); what the new game replaces (one_version.Version)
    former_report: dict = {}    # the one the game had, and `report`, its new one: never written to here
    report: dict = {}
    pending = False             # the new exe waits for the one that runs to close

    def __init__(self, position, item, system, game_output, reports, target, previous_executables, emit, options, result,
                 replacing=None, in_use=None, copies=(), version=None, names=None):
        self.names = names
        self.version = version                  # one_version.Version: what was made with another core and goes once this game is there
        self.copies = copies                    # the player's own copies of the game (player_copies), a renamed exe among them: only looked at
        self.position, self.item, self.system, self.game_output = position, item, system, game_output
        # « Replace » (earlier_exports): the export of disc 1 whose name convert_batch gave this game, and the window's check that a
        # game is being played; `earlier_taken` is that export once it has made room (set_aside), then is gone (retire).
        self.replacing, self.in_use, self.earlier_taken = replacing, in_use, None
        self.reports, self.target, self.previous_executables = reports, target, previous_executables
        self.named = target                     # the name given before the conversion (set_aside_earlier may have to take another)
        self.emit, self.options, self.result = emit, options, result
        self.report_path = reports / report_folders.REPORT
        self.pending, self.scores_record, self.bios_unasked = False, None, bios_choice.Unasked()
        self.stays, self.own_unread = False, ''
        # read before the converter writes it anew, and only where it is asked something: a machine of several cores (a report may be large)
        said = self.former_report = report_folders.read_report(self.report_path) or {} if machine_cores.cores(item.system) else {}
        self.name_kept = (said.get(NAME_KEPT) is True and said.get('executable') == target.name
                          or version is not None and version.names(target))
        self.core_instead = ''                  # why this game is not converted with the core the player chose (machine_cores.for_game)
        self.shown = set()                      # what the conversion said: the publication does not repeat it
        self.inherited = self.legacy = self.shared_used = self.known_used = None

    def run(self):
        self.settle_cover()
        self.resolve_settings()
        if self.left_for_choice():
            return
        if self.core_instead:
            self.emit(f'[{self.position} - {self.item.title}] {self.core_instead}')
            self.result['core_instead'] = self.core_instead
        self.keep_folder_choices()
        if self.up_to_date():
            return
        if self.new_with_free:
            said = self.bios_unasked.free_for_new(self.system.id)
            if said:
                self.emit(said)
        self.scores_record = (report_folders.read_report(self.report_path) or {}).get(bios_choice.SCORES)     # the converter writes the report anew
        self.choose_paths()
        self.convert()
        self.complete_report()
        self.publish()
        self.record_receipt()
        self.finish()

    # --- what to convert with ---------------------------------------------------------------------------------------------
    def settle_cover(self):
        """The player's own cover for this game, or none when the player removed it."""
        item = self.item
        if item.cover is None:
            from .compiled_games import Game
            from .game_details import Cards
            cards, game = Cards(), Game('',item.system,item.sha256,item.title)
            item.cover, removed = cards.override(game), cards.removed(game)
            if item.cover is None and not removed:
                item.cover, removed = one_version.cover_of(self.version, cards)
            if item.cover is None and removed:
                self.options = {**self.options, 'use_cover': False}      # none is looked for

    def resolve_settings(self):
        """The settings this game is converted with, its core and its scan plan, and the request they make (`parts`)."""
        item, system = self.item, self.system
        settings = self.settings = dict(self.options)
        self.force = settings.pop('force', False)
        # Forcing from the queue rediscovers; Reconvert may still upgrade.
        self.rediscover = settings.pop('rediscover', self.force)
        self.bios_unasked = settings.pop(bios_choice.UNASKED, None) or bios_choice.Unasked()     # never part of the request: bios_choice.apply
        stays = settings.pop(bios_choice.STAYS, {}).get(system.id)        # nor this one
        self.new_with_free, self.stays, self.own_unread, given = False, False, '', settings
        if self.bios_unasked.get(system.id):                              # a game made with the player's own BIOS keeps it
            settings = self.settings = bios_choice.kept(system.id, settings, self.bios_unasked, *self.made_before())
            self.new_with_free = settings is given and not bios_choice.present(self.made_before()[1])
        # What the shared base gave this ROM before the batch (online.prepare_batch):
        # it may choose the quick plan below and is never part of the request.
        self.shared = (settings.pop('shared_paths', None) or {}).get(f'{system.id}:{item.sha256}')
        # Console-specific options reach their own console's converter only:
        # x68_*, ng_* and gb_* keys, md_advanced_scan (md, snes) and
        # nes_advanced_scan are the profiles' option_keys.
        drop_foreign_options(system.id, settings)
        # A machine of several cores (machine_cores.py): the request names its core only when it is not the primary one, and
        # every other machine's core preference is dropped. A core that is not the primary reads shared paths only when it says so
        # (`Core.imported`), and never takes the quick check they allow.
        # A game the chosen core cannot run is the primary core's, request included, and `core_instead` says why.
        from .machine_cores import UNCHOSEN, for_game, made_with, option_name, primary as primary_core, reads_imported
        # A player who chose no core (`UNCHOSEN`) keeps the one of the game that is there; the default is for a game never made.
        kept, said = None, {}
        if system.id in settings.pop(UNCHOSEN, ()):
            said = report_folders.read_report(self.report_path) or {}
            kept = made_with(system.id, said, (self.target, *self.previous_executables))
            if kept is not None:
                settings[option_name(system.id)] = kept.id
        self.core, self.core_instead = for_game(system.id, settings, item.path, item.variant)
        if kept is not None and kept == self.core == primary_core(system.id):
            self.core_instead = said.get('core_instead') or ''
        self.other_core = self.core is not None and self.core != primary_core(system.id)
        if not reads_imported(system.id, settings):
            self.result[OWN_PATHS] = True
            self.shared = None
        # Scan level, pass limit and frame budget resolve per console: a
        # command-line level, else the console's saved entry, else the former
        # switches. The former switch keys keep their meaning (and the request
        # signature of standard conversions) for the consoles that had them.
        from .scan_levels import plan_for
        plan = self.plan = plan_for(system.id, settings.pop('console_scan', None),
                                    passes=settings.get('passes', 3), frames=settings.get('frames'),
                                    level=settings.pop('scan_level', None),
                                    md_advanced_scan=bool(settings.get('md_advanced_scan')),
                                    nes_advanced_scan=bool(settings.get('nes_advanced_scan')))
        settings['passes'], settings['frames'] = plan.passes, plan.frames
        for key in ('md_advanced_scan', 'nes_advanced_scan'):
            if key in system.option_key_names:
                settings[key] = plan.level in ('extended', 'thorough')
        if plan.level != 'standard':
            settings['scan_level'] = plan.level
        if item.standard_override is not None:
            settings['standard_override'] = item.standard_override
        if system.converter_publishes:
            settings['publish_result'] = False
        from .freshness import request_parts
        if stays and not self.force and not item.picked and bios_choice.made_with_own(system.id, *self.made_before()):
            self.own_unread = bios_choice.unread(system.id, stays)
            if not self.own_unread:
                self.settings = {**settings, bios_choice.CHOICES[system.id].path: stays}
                self.parts = request_parts(item, self.settings)
                self.stays = self.is_current()
        if self.stays:
            settings = self.settings
        else:
            self.settings = settings
            self.parts = request_parts(item, settings)
        self.run_settings = settings
        # the report of the export of another core being replaced, read before it is rewritten
        self.replaced = (report_folders.read_report(self.report_path) or {}) if self.other_core else {}

    def keep_folder_choices(self):
        """The console's folder takes the language and the pad light its games start with."""
        settings = self.settings
        from .paths import save_game_language, save_game_pad_light
        save_game_language(self.game_output, settings.get('language', 'en'))
        save_game_pad_light(self.game_output, keep=True)     # D61: a new console's folder gets the converter's choice

    def is_current(self) -> bool:
        from .freshness import current
        return self.stays or not self.force and self.target.is_file() and bool(current(
            self.item, self.target, self.report_path, self.parts['request'], self.emit, self.parts.get('former_requests', ())))

    def up_to_date(self) -> bool:
        """The export there is the one this request would make: nothing to do."""
        item, target, report_path, emit = self.item, self.target, self.report_path, self.emit
        if not self.is_current():
            return False
        self.report = json.loads(report_path.read_text(encoding='utf-8'))
        self.keep_core_told()
        self.place_launcher(self.report)
        emit(f'{item.title}: up to date; same version/settings and no new fallback hints.')
        if self.stays:
            emit(bios_choice.stays_line(self.system.id, item.title))
        from .msu1_pack import place_for
        place_for(self.system.id, item.path, target, item.title, item.sha256, emit)
        self.carry_saves()
        self.other_bios_saves(made=False)
        self.result.update(status='current', executable=str(target), report=str(report_path), **_missing_hardware(report_path))
        self.tell_core()
        return True

    def keep_core_told(self):
        """The export stays as it is, and its report says what this request found: the primary core in the place of the chosen one, or no longer.
        The times in it stay those of its conversion."""
        if (self.report.get('core_instead') or '') == self.core_instead:
            return
        self.report.pop('core_instead', None)
        if self.core_instead:
            self.report['core_instead'] = self.core_instead
        try:
            atomic_json(self.report_path, self.report)
        except OSError as exc:                                  # a folder that refuses writes: the log has said the core
            self.emit(f'{self.item.title}: its report could not be written ({exc}).')

    def tell_core(self):
        """The row names the core the game really runs on, where it could be taken for another (machine_cores.told_core)."""
        from .machine_cores import told_core
        name = told_core(self.system.id, self.report)
        if name:
            self.result['core'] = name

    def choose_paths(self):
        """The paths known before any discovery (`inherited`: the export there, `shared_used`, `known_used`), and the quick
        settings when one of them makes discovery useless."""
        from .freshness import upgradable
        from .scan_levels import plan_for
        item, system, emit, settings = self.item, self.system, self.emit, self.settings
        # Only the player shell changed and no new paths were found: rebuild
        # from the paths already learned, checked on the quick routes only.
        self.inherited = None if self.rediscover or not self.target.is_file() else upgradable(
            item, self.target, self.report_path, self.parts, emit)
        self.legacy = self.inherited.get('legacy_release') if self.inherited else None
        if self.legacy:
            emit(f'{item.title}: exported by Retro-Recomp {self.legacy}; its game code is listed as equivalent, so the '
                 'executable is rebuilt with the current tools and rechecked on the quick routes '
                 '(a full conversion follows if that does not pass).')
        elif self.inherited:
            emit(f'{item.title}: only menus/presentation changed and no new paths were found; '
                 'upgrading the executable without rediscovery (quick check).')
        # A machine whose discovery finds more than the shared paths hold (docs/X68000.md) keeps its full scan; its received paths still guide it.
        quick_allowed = getattr(system.shared_knowledge, 'quick_check_from_shared', True) and not self.other_core
        if self.shared and not self.inherited:
            self.shared_used = self.use_shared(quick_allowed)
        # A game whose paths are qualified in the base: they come from a qualified
        # Standard conversion, so a Standard scan would find nothing more. Rebuild
        # from them with the quick check rather than rediscover (Extended and
        # Thorough still search further).
        if (not self.inherited and not (self.shared_used and self.shared_used['quick']) and not self.rediscover and quick_allowed
                and self.plan.level == 'standard' and not self.other_core):
            from .knowledge_exchange import _bundled, _entries
            if _entries(system.id, _bundled(system.id, item.sha256)):
                self.known_used = {'level': 'standard', 'quick': True}
                emit(f'{item.title}: paths qualified in the base: quick check instead of discovery.')
        if self.inherited or (self.shared_used and self.shared_used['quick']) or self.known_used:
            quick = plan_for(system.id, None, passes=settings['passes'], frames=settings['frames'], level='quick')
            self.run_settings = {**settings, 'passes': quick.passes, 'frames': quick.frames, 'scan_level': 'quick'}
            for key in ('md_advanced_scan', 'nes_advanced_scan'):
                if key in self.run_settings:
                    self.run_settings[key] = False

    def use_shared(self, quick_allowed) -> dict | None:
        """What the paths received for this game allow, while the imported banks hold them (not set aside after a failure)."""
        from .knowledge import imported_game, imported_observations, imported_record
        from .scan_levels import LEVELS
        item, system, shared, plan = self.item, self.system, self.shared, self.plan
        if not (imported_record(system.id, item.sha256) or imported_observations(system.id, item.sha256)
                or imported_game(system.id, item.sha256)):
            return None
        level = shared.get('level') if shared.get('level') in LEVELS else None
        used = {'level': level, 'records': int(shared.get('records') or 0),
                'quick': bool(level and not self.rediscover and quick_allowed
                              and LEVELS.index(level) >= LEVELS.index(plan.level))}
        self.emit(f'{item.title}: shared paths, level {level}: quick check instead of discovery.'
                  if used['quick'] else
                  f'{item.title}: shared paths{f", level {level}" if level else ""}: '
                  f'{plan.level} discovery starting from them.')
        return used

    # --- the conversion ---------------------------------------------------------------------------------------------------
    def convert_emit(self, message):
        self.shown.add(message)
        self.emit(f"[{self.position} - {self.item.title}] {message}")

    def publish_emit(self, message):
        # A console that packs its executable during the conversion (Neo Geo, CPS-1) has already said
        # why UPX left it unpacked; the publication packs the same build again and finds the same reason.
        if message not in self.shown:
            self.emit(f"{self.item.title}: {message}")

    def convert_with(self, arguments, output=None):
        # A core choice is part of the request and the identity, never a converter argument: the converter is told its
        # core's mode through `backend` (machine_cores.resolve).
        from .machine_cores import converter as core_converter, option_names as core_options
        from .format_routing import prepared_input
        item = self.item
        arguments = {key: value for key, value in arguments.items() if key not in core_options()}
        with prepared_input(self.system, item.path, self.convert_emit) as source:
            return core_converter(self.core, self.system)(source, title=item.title, output=output or self.reports, cover=item.cover,
                emit=self.convert_emit, **({'variant': item.variant} if item.variant else {}), **arguments)

    def convert(self):
        """The machine's converter; a quick rebuild that does not pass its checks is followed by the conversion in full."""
        item = self.item
        if self.core is not None and self.core.developer_only:
            return self.convert_unpublished()
        try:
            self.executable = self.convert_with(self.run_settings)
        except Exception as exc:
            if not (self.legacy or self.known_used) or isinstance(exc, StopRequested) or getattr(exc, 'nothing_published', False):
                raise
            # The earlier export is still in place: nothing was published. Never leave it
            # half-upgraded; convert the game in full, with every route, instead.
            reason = str(exc).strip().splitlines()[0][:200] if str(exc).strip() else type(exc).__name__
            self.emit(f'{item.title}: the rebuilt export of Retro-Recomp {self.legacy} did not pass its checks ({reason}); '
                      'converting the game in full instead.' if self.legacy else
                      f'{item.title}: the quick check from the qualified paths in the base did not pass ({reason}); '
                      'discovering the game in full instead.')
            self.inherited, self.known_used, self.run_settings = None, None, self.settings
            timings.collapse(timings.FAILED_QUICK)
            self.executable = self.convert_with(self.run_settings)

    def convert_unpublished(self):
        """A developer-only core publishes no game, whatever its converter does: a game it returns is refused here, before the
        report and the publication, and its converter is given an empty folder in place of the export's own report folder, so
        that nothing it writes there, and no moment it could die at, touches the export."""
        with tempfile.TemporaryDirectory(prefix='retro-recomp-unpublished-', ignore_cleanup_errors=True) as folder:
            made = self.convert_with(self.run_settings, Path(folder))
        stays = f' The game it built stays at {made}.' if made and Path(made).is_file() else ''      # not one built in that folder
        raise NotPublished(f'{self.core.label} is in development: nothing was published.{stays}')

    # --- its report and its publication -----------------------------------------------------------------------------------
    def complete_report(self):
        """The converter's report with what the batch knows: the verdict on its routes, the paths used, the core."""
        report = self.report = json.loads(self.report_path.read_text(encoding="utf-8"))
        from .languages import GAME_LANGUAGES
        report.update(ui_languages=list(GAME_LANGUAGES),language_switch_key='F7',
                      language_scope='Retro-Recomp host menus; cartridge text unchanged')
        # A game whose every test route is still or black is delivered, and said so: the report's words, the log, the window.
        from . import route_verdict
        self.verdict = route_verdict.verdict(report, fallback_summary(report, lenient=True)['interpreter_percent'])
        report.pop('route_verdict', None)
        if self.verdict:
            report['route_verdict'] = self.verdict
            for sentence in route_verdict.sentences(self.verdict):
                report['route_warnings'] = [*(line for line in report.get('route_warnings') or [] if line != sentence), sentence]
                self.publish_emit(sentence)
        if self.inherited:
            from .freshness import upgrade_record
            report['upgrade'] = upgrade_record(self.inherited)
        if self.shared_used:
            report['shared_paths'] = self.shared_used
        if self.known_used:
            report['bundled_paths'] = self.known_used
        # Do two exports of this game compute the same frames (multiplayer)? Read from the generated sources
        # while the build project is still there; never from the cover, the title or the folder.
        from . import simulation_identity
        from .machine_cores import offered as offered_cores
        if self.core is not None and (self.other_core or len(offered_cores(self.system.id)) > 1):
            # only where there is a choice: a game of a machine with one core offered keeps the report it had
            report['core'] = self.core.id     # the core the game was converted with: its identity, its stamps, the lobby's check
        if self.core_instead:
            report['core_instead'] = self.core_instead
        if self.version is not None or self.former_report.get(one_version.FORMER_FACTS):
            one_version.with_former_facts(self.former_report, report)
        if (saved := self.former_report.get(title_saves.SAVED_AS)) and saved == self.saved_as():     # another core or title: they are to be looked at (carry_saves)
            report[title_saves.SAVED_AS] = self.former_report[title_saves.SAVED_AS]
        if self.former_report.get(one_version.REPLACES):         # not ended yet (one_version.resume): it waits for the next conversion
            report[one_version.REPLACES] = self.former_report[one_version.REPLACES]
        if not (self.other_core and report.get(simulation_identity.REPORT_KEY)):       # a core with a converter of its own may have said it, from files the machine does not know
            report[simulation_identity.REPORT_KEY] = simulation_identity.for_conversion(self.system, self.item.sha256, self.settings, report)

    def publish(self):
        """The build takes the place of the game there, or waits for it to close (`pending`); the report is finished first. With
        « Replace », disc 1's export makes room first and is removed only once the new game is in place: a publication that fails
        gives it back its name (review of 21 December 2026)."""
        taken, before = self.set_aside_earlier(), None
        if taken is None:
            self.keep_what_is_there()
            if self.target.is_file():
                before = one_version.facts_of(self.target, [self.former_report])['standard']
        if self.names is not None:
            self.names.made.add(player_copies.place(self.target))
        try:
            self.publish_build()
        except BaseException:
            if taken is not None and not earlier_restore(taken):
                self.emit(f'{self.item.title}: {taken.earlier.executable.name} could not take its name back; it waits as '
                          f'{taken.aside.name}.')
            raise
        if not self.pending:
            one_version.standard_changed(before, one_version.facts(self.report)['standard'], self.item.title, self.emit)
        if taken is not None:
            self.retire_earlier(taken)

    def keep_what_is_there(self):
        """Just before the exe is written: the file under that name is asked what it is (one_version.in_the_way), and the new game takes another
        name when that file must stay."""
        reason = one_version.in_the_way(self.target, self.item.system, self.item.sha256, self.report, self.version, [self.former_report])
        if reason is None:
            return
        there, self.target = self.target, self.names.free_name(self.item) if self.names is not None else free_name(self.game_output, self.item.title)
        self.emit(f'{self.item.title}: {there.name} stays ({reason}): the game is named {self.target.name}.')

    def publish_build(self):
        report, target, emit = self.report, self.target, self.emit
        temporary = self.reports / "published-executable.tmp"
        stage_build(report, self.executable, temporary)
        # Linux with Retro-Anvil: the program needs no glibc above the kit's (anvil.GLIBC), or nothing is published.
        from .anvil import check_glibc_ceiling
        try:
            check_glibc_ceiling(temporary)
        except RuntimeError:
            temporary.unlink(missing_ok=True)
            raise
        report.setdefault('rom', {})['sha256'] = self.item.sha256
        report.update(executable=target.name, published_directory=str(self.game_output),
                      source_rom=str(self.item.path.resolve()))
        if self.name_kept and self.target == self.named:
            report[NAME_KEPT] = True
        report = _write_report(self.report_path, report)
        # Finish the report before replacing a working executable.
        from . import kept_original
        from .packing import file_identity, packing_record
        unpacked_identity = file_identity(temporary)
        try:
            # What this game would not give back of its original: kept at the end of its file (kept_original).
            kept = kept_original.missing(self.system.id, self.item.path, temporary, self.run_settings)
            with timings.phase('publication'):
                pending = self.pending = publish_build(temporary, target, report, trailer=self.system.identity_trailer,
                                                       emit=self.publish_emit)
                if kept:
                    pending = self.pending = kept_original.publish(target, kept, report, pending, emit=self.publish_emit)
        finally:
            temporary.unlink(missing_ok=True)
        # Record what was published (a pending installation waits as a staged copy).
        try:
            from .publishing import job_path
            staged = Path(json.loads(job_path(target).read_text(encoding='utf-8'))['staged']) if pending else target
            replayed = (report.get('native_validation') or {}).get('packed_reference_match') is True
            report['packing'] = packing_record(unpacked_identity, staged, packed_replayed=replayed)
        except (OSError, ValueError, KeyError):
            report['packing'] = {'recorded': False}
        # Its machine keeps a game's files where a bundle's launcher says (SystemProfile.bundle_home): this export may go into a
        # bundle, whose assembly checks it (bundle.check_member). Recorded per report: an export made before is never bundled.
        if self.system.bundle_home:
            from .bundle_format import HOME_CONTRACT
            report['bundle_home'] = HOME_CONTRACT
        self.report = report = _write_report(self.report_path, report)
        if pending:
            emit(f"Nouvelle version prête ; remplacement à la fermeture du jeu : {target}")
            return
        self.place_launcher(report)
        from .linux_desktop import retire_launcher
        for previous_executable in self.previous_executables:
            if not previous_executable.is_file():
                continue
            same_file = self.names is None or self.names.same_source_name(self.item, previous_executable)
            before = one_version.facts_of(previous_executable, [self.former_report])['standard']
            reason = one_version.retirable(previous_executable, self.item.system, self.item.sha256, report, self.version,
                                           self.names.made if self.names is not None else (), [self.former_report, *(self.version.reports if self.version else ())],
                                           same_file)
            if reason is not None:
                emit(f'{self.item.title}: {previous_executable.name} stays ({reason}).')
                continue
            try:
                previous_executable.unlink(missing_ok=True)
                retire_launcher(previous_executable, self.item.sha256)
                one_version.standard_changed(before, one_version.facts(report)['standard'], self.item.title, emit)
            except OSError as exc:
                emit(f"Ancien exécutable conservé : {previous_executable.name} : {exc}")

    def place_launcher(self, report):
        """The Linux launcher. The game is in place already: a launcher that cannot be written is said, never an error of the game."""
        from .linux_desktop import publish_launcher
        try:
            publish_launcher(self.target, self.report_path, report)
        except (OSError, ValueError) as exc:
            self.emit(f'{self.item.title}: no launcher was made ({exc}).')

    def set_aside_earlier(self):
        """« Replace »: the export of disc 1 that convert_batch chose for this row (never one found again by name) makes room for the
        new game: earlier_exports.set_aside. When it cannot (in use, not the converter's own), the game keeps a name of its own. The
        choice was made when convert_batch reserved disc 1's name: it is not read again here, so a row's choice changed meanwhile
        never lets the new exe be written over disc 1's (second review, N1; op_set_earlier also refuses while a line runs)."""
        replacing = self.replacing
        if replacing is None:
            return None
        if replacing.executable.name.casefold() != self.target.name.casefold():
            return None
        from . import earlier_exports
        former = isinstance(replacing, one_version.Former)
        if former:              # written down first: what stops halfway is ended by the next conversion
            self.report[one_version.REPLACES] = one_version.journal(replacing)
            self.report = _write_report(self.report_path, self.report)
        taken = (one_version.set_aside(replacing, self.game_output, self.in_use, self.names.made if self.names is not None else ()) if former
                 else earlier_exports.set_aside(replacing, [self.game_output], self.in_use))
        if not isinstance(taken, str):
            return taken
        if former:
            self.report.pop(one_version.REPLACES, None)
        candidate = self.names.free_name(self.item) if self.names is not None else free_name(self.game_output, self.item.title)
        self.emit(f'{self.item.title}: {replacing.executable.name} could not be removed ({taken}): it is kept, and the game '
                  f'is named {candidate.name}.')
        self.target = candidate
        return None

    def retire_earlier(self, taken):
        """The new game is in place under disc 1's name: disc 1's export is removed (earlier_exports.retire), its saves kept."""
        from . import earlier_exports
        if isinstance(taken.earlier, one_version.Former):
            taken.earlier.state = 'taken'
            try:
                row = one_version.resume(self.system, self.game_output, self.item.sha256, self.item.title, self.report_path, self.report,
                                         self.emit, self.in_use)
            except Exception as error:      # noqa: BLE001 - the game is published: what is left is in its report
                row = None
                self.emit(f'{self.item.title}: its former version is not removed yet ({error}); the next conversion tries again.')
            if row:
                one_version.replaced(self.version, taken.earlier.core)
                self.version.rows.append(row)
            return
        reason = earlier_exports.retire(taken)
        replaced = taken.earlier
        if reason is None:
            self.earlier_taken = replaced
            where = 'went to the Recycle Bin' if taken.plan.trash else 'was deleted for good (no Recycle Bin on its drive)'
            self.emit(f'{self.item.title}: {replaced.executable.name} (disc {replaced.disc} alone) {where}; '
                      'the game takes its name. Its saves stay.')
        else:
            self.earlier_taken = replaced           # its name is the game's now; its saves still go into the new card
            self.emit(f'{self.item.title}: the game takes the name of {replaced.executable.name} (disc {replaced.disc} alone); '
                      f'that exe could not be removed ({reason}) and stays as {taken.aside.name if taken.aside else "it was"}.')

    def earlier_left(self):
        """After the game is delivered: its disc exports still there (the window offers to remove them) and its saves made from theirs."""
        from . import earlier_exports
        item = self.item
        if not item.earlier:
            return
        left = [part for part in earlier_exports.found(self.game_output, item.earlier) if part.executable != self.target]
        parts = sorted([*left, *([self.earlier_taken] if getattr(self, 'earlier_taken', None) else [])], key=lambda part: part.disc)
        for line in earlier_exports.carry_saves(self.system, self.game_output, item.title, item.sha256, parts):   # disc 1's card first
            self.emit(f'{item.title}: {line}')
        if left:
            self.result['earlier'] = [part.record() for part in left]
            self.emit(f'{item.title}: also converted one exe per disc before: '
                      + ', '.join(f'{part.executable.name} (disc {part.disc})' for part in left) + '.')
        if getattr(self, 'earlier_taken', None):
            self.result['earlier_replaced'] = self.earlier_taken.executable.name

    def other_bios_saves(self, made=True):
        """The scores this game had with the player's own BIOS, when it was made again with a free one (bios_choice.py). `made`: just now;
        False: the export there is left as it is, and what an earlier delivery left for later is tried again. The game is delivered
        already: what goes wrong here, Stop included, is said and tried again later, never an error of the game."""
        earlier = self.scores_record if made else self.report.get(bios_choice.SCORES)
        if not isinstance(earlier, dict) or bios_choice.of_report(self.system.id, self.report) == bios_choice.OWN:
            earlier = None
        if not made and earlier and earlier.get('final'):
            return
        exes = [self.target, *self.previous_executables]
        try:
            done = bios_choice.delivered(self.system.id, self.game_output, self.target, self.report,
                                         lambda: bool(self.pending) or player_copies.game_running(exes), earlier)
        except StopRequested:
            done = bios_choice.not_yet(self.system.id, 'Stop was pressed. It is tried again the next time the game is converted.', earlier)
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
            done = bios_choice.not_yet(self.system.id, f'{exc}. It is tried again the next time the game is converted.', earlier)
        record = done.record() if done is not None else earlier
        if done is not None:
            self.emit(f'{self.item.title}: {done.line}')
        if record is not None and record != self.report.get(bios_choice.SCORES):
            self.report[bios_choice.SCORES] = record
            try:
                if made:
                    self.report = _write_report(self.report_path, self.report)
                else:
                    atomic_json(self.report_path, self.report)      # the times in it stay those of its conversion
            except OSError as exc:                                  # a folder that refuses writes: the line above said what became of them
                self.emit(f'{self.item.title}: its report could not be written ({exc}).')
        if record is not None and not record.get('final'):
            self.result[bios_choice.SCORES] = record                # for the window: the player closes the game and converts again

    def waits_for_choice(self) -> bool:
        """The game was made with the player's own BIOS, none is set any more and the player chose nothing: it is never made
        again with the free one unasked (bios_choice.py)."""
        return self.system.id in self.bios_unasked and bios_choice.waits(self.system.id, self.settings, self.bios_unasked, *self.made_before())

    def made_before(self) -> tuple:
        """The game's report, None without one, and every exe it may have: its own, the earlier ones, the player's copies."""
        return report_folders.read_report(self.report_path), [self.target, *self.previous_executables, *self.copies]

    def left_for_choice(self) -> bool:
        if self.own_unread:             # whether it is up to date cannot be told: nothing long starts because a disk is off
            self.emit(bios_choice.unread_line(self.system.id, self.item.title, self.own_unread))
            self.result.update(status='skipped', message=tr(bios_choice.CHOICES[self.system.id].path + '_invalid',
                                                            self.options.get('language') or 'en', error=self.own_unread))
            return True
        if not self.waits_for_choice():
            return False
        message = tr(bios_choice.needed(self.system.id), self.options.get('language') or 'en')
        self.emit(f'[{self.position} - {self.item.title}] {message}')
        self.result.update(status='skipped', message=message)
        return True

    def record_receipt(self):
        """The receipt freshness compares at the next batch: the request, the stamps and the bytes published."""
        from .freshness import digest, feedback, request_parts
        report, target, system = self.report, self.target, self.system
        if report.get('version') != __version__ or not (feedback(report).get('fingerprint') or not system.records_play):
            return
        if self.pending:
            from .publishing import job_path
            published_hash = json.loads(job_path(target).read_text(encoding='utf-8'))['sha256']
        else:
            published_hash = digest(target)
        if system.knowledge_identity_after_conversion:
            # The conversion has just found the game's key in the banks (Neo Geo: the prepared
            # cartridge of a ZIP set). The receipt carries the request as the next batch will
            # compute it, with the record this conversion used. Fresh and upgrade decisions
            # above still used the parts computed before the conversion.
            self.parts = request_parts(self.item, self.settings)
        report['export_receipt'] = {'schema': 3, 'request': self.parts['request'], 'game': self.parts['game'],
                                   'host': self.parts['host'], 'sha256': published_hash,
                                   **({'core': self.core.id} if self.other_core else {})}
        self.report = _write_report(self.report_path, report)

    def saved_as(self) -> str:
        """The core and the title this game's saves go by (title_saves.SAVED_AS), '' where they do not."""
        return f'{self.core.id}/{title_saves.stem(self.system.id, self.item.title)}' if self.core and title_saves.NAMED.get(self.system.id) else ''

    def carry_saves(self):
        """The newest save follows the player when the game's core or its title is another than at its last conversion (title_saves; a machine whose
        cores keep saves apart has its own words: `machine_cores.Core.carry_saves`). The game is delivered already: what goes wrong here, Stop
        included, is said, never an error of the game. While it, or a copy of it, is being played it may still save: nothing is touched, and the
        next conversion, which finds it up to date, does this."""
        system = self.system.id
        place = next((core.carry_saves for core in machine_cores.cores(system) if getattr(core, 'carry_saves', '')), '')
        if self.core is None or not place and not title_saves.NAMED.get(system):
            return
        now = self.saved_as()
        if now and self.report.get(title_saves.SAVED_AS) == now:
            return
        try:
            if self.pending or player_copies.game_running([self.target, *self.previous_executables, *self.copies]):
                if self.other_core or self.former_report.get(title_saves.SAVED_AS):
                    self.emit(f'{self.item.title}: it is open, so the saves of its other core or title were not looked at: once it is closed, convert it again before you play.')
                return
            if place:
                lines = [machine_cores._function(place)(self.target.parent, self.item.title, self.item.sha256, self.core.id)]
            else:
                lines = title_saves.follow(system, self.target.parent, self.item.title, self.item.sha256, self.core.id)
            for line in filter(None, lines):
                self.emit(f'{self.item.title}: {line}')
            if now:
                self.report[title_saves.SAVED_AS] = now
                atomic_json(self.report_path, self.report)
        except title_saves.NotNow as held:      # not written down as done: the next conversion looks again
            self.emit(f'{self.item.title}: {held}')
        except StopRequested:
            self.emit(f"{self.item.title}: Stop was pressed: the saves of this game's other core were not copied; they stay where they are, and the next conversion looks at them again.")
        except Exception as exc:                # whatever a core's own function meets: the game is published, and its row says so
            self.emit(f"{self.item.title}: the saves of this game's other core could not be copied ({exc}); they stay where they are.")

    def finish(self):
        """The build's files leave, those the game reads beside it are placed, and the row gets its result."""
        item, system, target, emit, report = self.item, self.system, self.target, self.emit, self.report
        try:
            if self.executable != target and self.executable != Path(report.get('build_executable', '')):
                self.executable.unlink()
        except OSError:
            pass
        # Files the game reads beside it (an MSU-1 pack of the player's own): placed after the game, whatever happens to them.
        from .msu1_pack import place_for
        place_for(system.id, item.path, target, item.title, item.sha256, emit)
        if self.other_core:
            from .core_records import keep_recording_choice
            keep_recording_choice(target.parent, system.id, item.sha256, self.core, self.replaced)
        self.carry_saves()
        # Published: nothing reads the game's build project again.
        try:
            if item.also_build is not None:
                item.also_build(report, self.report_path)
        finally:
            release_build(item, report, emit)
        summary = fallback_summary(report, lenient=True)
        summary['video_standard'] = summary['video_standard'] or item.video_hint
        self.result.update(status="success", executable=str(target), report=str(self.report_path),
            upgraded=bool(self.inherited), pending_install=self.pending, **summary)
        if self.verdict:
            self.result['route_verdict'] = self.verdict
        if report.get('missing_hardware'):
            self.result['missing_hardware'] = report['missing_hardware']
        self.tell_core()
        if self.shared_used:
            self.result['shared_paths'] = self.shared_used
        self.earlier_left()
        self.other_bios_saves()
        line = timings.describe(report.get('timings'))
        if line:
            emit(f'{item.title}: {line}')


def _past_time_limit(error: BaseException | None) -> bool:
    """Whether a step of the conversion went past its time limit: the error, or one it was raised from or during."""
    seen = set()
    while error is not None and id(error) not in seen:
        if isinstance(error, subprocess.TimeoutExpired):
            return True
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    return False


def _convert_in_budget(parallel_games, *args, copies=(), asked=None, in_use=None, version=None, names=None):
    """One game of a batch (the window's queue, the command line, Reconvert in the collection), and what it said kept in
    `datas/logs/conversions` (game_logs.write_conversion_log; 4 December 2026, a player saw only « Error »): its lines, its
    outcome, the trace of a failure. The result names the file (`conversion_log`). `copies`: the player's own copies of the game
    the caller found; those of the window's card (`asked`, player_copies.Asked) join them, and are removed after a success when the player
    said so (player_copies.settle). `version` (one_version.Version): the player named a core, so what was made of this game with another one
    goes once it is there; the copies the card did not show among them. `names`: the folder's (_OutputNames), None outside a batch."""
    if version is not None:
        replaceable = [path for path in copies if asked is None or path not in asked]
        before = one_version.Before(version, args[6], args[5] / report_folders.REPORT)
    if asked is not None:
        from .player_copies import place
        shown = asked.of(args[1].system, args[1].sha256, args[4])
        copies = list({place(path): path for path in [*copies, *shown]}.values())
    from .game_logs import write_conversion_log
    lines, emit = [], args[8]

    def recorded(message):
        lines.append(message)
        emit(message)
    # no scan moves a report folder of this game while it converts (report_folders.retire_duplicates)
    with report_folders.converting(getattr(args[1], 'sha256', '')):
        result = _convert_admitted(parallel_games, *args[:8], recorded, *args[9:], **({'copies': copies} if copies else {}),
                                   **({'version': version} if version is not None else {}), **({'names': names} if names is not None else {}))
        if version is not None:
            settled = {str(path) for path in one_version.settle(version, before, result, replaceable, recorded, in_use,
                                                                names.made if names is not None else ())}
            copies = [path for path in copies if str(path) not in settled]
    if copies:
        from .player_copies import Asked, settle
        settle(args[1].title, args[1].system, args[1].sha256, copies, asked or Asked(), result, recorded, in_use)
    trace = result.pop('_trace', None)
    if result.get('status') in ('success', 'error', 'stopped'):
        options = args[9] if len(args) > 9 and isinstance(args[9], dict) else {}
        path = write_conversion_log(args[1].title, lines, result, options.get('language') or 'en', trace)
        if path is not None:
            result['conversion_log'] = str(path)
    return result


def _convert_admitted(parallel_games, *args, **named):
    # Context-local caps cannot leak between simultaneous workers.
    from .platforms import compilation_budget
    from .core import stop_requested
    from .knowledge import (discard_imported, imported_game, imported_observations, imported_record, imported_set_aside,
                            recipe_directory)
    item, emit = args[1], args[8]
    # The conversion waits for room in memory (and on the graphics card) first.
    with core_budget.admission(item.system or '', stop_requested), compilation_budget(parallel_games):
        paused_before = core_budget.paused_seconds()
        result = _convert_one(*args, **named)
        own_paths = result.pop(OWN_PATHS, False)
        # U13, the lead's R4 (7 December 2026): a conversion that failed after the window's Pause held it may have failed for the
        # pause alone (a server that closed a transfer frozen mid-way): converted again once, unchanged (same inputs, imported
        # discoveries kept). Only a second failure goes on to the retry below.
        if result['status'] == 'error' and core_budget.paused_seconds() > paused_before and not stop_requested():
            emit(f'{item.title}: failed after a pause; converting it again once, unchanged.')
            result = _convert_one(*args, **named)
            result.pop(OWN_PATHS, None)
        if recipe_directory() is not None:
            # Recipe mode (multiplayer): the paths are the host's record; without them it would be another game.
            return result
        if own_paths:
            return result           # its core reads none of them: without them it would fail the same way
        # Shared hints may come from another converter and be wrong: a failed
        # conversion that had some (hints or observations) is retried once
        # without them. If it then succeeds, they caused the failure and leave
        # the imported banks, except when the failure was a step past its time
        # limit: a busy computer does that too, so nothing is discarded then.
        if result['status'] != 'error' or not item.system or not (
                imported_record(item.system, item.sha256) or imported_observations(item.system, item.sha256)
                or imported_game(item.system, item.sha256)):
            return result
        emit(f'{item.title}: failed with imported discoveries; converting again without them.')
        with imported_set_aside(item.system, item.sha256):
            retry = _convert_one(*args, **named)
            retry.pop(OWN_PATHS, None)
        if retry['status'] in ('success', 'current') and result.get('timed_out'):
            emit(f'{item.title}: converted without the imported discoveries after a step ran out of time; they are kept '
                 'for the next conversion.')
        elif retry['status'] in ('success', 'current'):
            discard_imported(item.system, item.sha256, result.get('message', ''))
            emit(f'{item.title}: imported discoveries for this cartridge set aside; they caused the failure.')
            retry['imported_hints_rejected'] = True
        return retry


def _prepare_shared(emit) -> None:
    """Build the shared pieces (engine sources, translator, static SDL2) once, here, before the workers start.

    Every worker calls `core.dependencies()` inside its compilation budget (platforms.compilation_budget): after an update that
    changes how SDL is built, the first worker would compile it with the share of CPUs of one game, and the others would wait
    for the same build. Done here, outside any budget, the build uses the whole computer, once. A failure is not raised: each
    game then meets it and reports it (a missing compiler, no network), as before."""
    from .core import dependencies, dependencies_ready
    try:
        if not dependencies_ready():
            dependencies(emit)
    except StopRequested:
        raise
    except Exception as exc:
        emit(f'Shared dependencies: {exc}')


# The machines whose own conversion calls `core.dependencies()` whatever is installed (the Z80 chain builds its translator from
# the engine sources; the Game Boy asks for it too): for them, and only them, the batch prepares those pieces beforehand.
FULL_SHARED_SYSTEMS = frozenset(('gb', 'gbc'))


def _wants_z80_chain(items: list[BatchItem], queued: list[int]) -> bool:
    """True when a queued game needs the engine sources and the Z80 → C translator (a machine of the banked Z80 chain, or the
    Game Boy); a batch of other machines needs only the static SDL2 (measured 15 December 2026: a first Game Boy Advance or
    PlayStation batch cloned smsggrecomp and compiled the Z80 translator it never used)."""
    games = [items[i] for i in queued if items[i].system and not (items[i].skipped or items[i].unknown or items[i].error)]
    if not games:
        return True
    return any(getattr(get_profile(item.system), 'z80_machine', None) is not None or item.system in FULL_SHARED_SYSTEMS
               for item in games)


@serialized_setup
def _prepare_sdl(emit) -> None:
    """Only the static SDL2, once, before the workers start: Retro-Anvil's prebuilt one when the kit holds it (platforms.
    sdl_install puts it in place), else built from the pinned sources as `core.dependencies()` would. Never raises."""
    from .core import ROOT, SDL_REV, ensure_sdl, follow_pin, toolchain
    from .platforms import claim_cache, sdl_install, sdl_install_current
    try:
        prefix = sdl_install()
        if sdl_install_current(prefix):
            return
        cmake, generator = toolchain()
        dep = ROOT / '.deps'
        dep.mkdir(exist_ok=True)
        claim_cache(dep)
        log = dep / 'setup.log'
        follow_pin(dep / 'SDL', 'https://github.com/libsdl-org/SDL.git', SDL_REV, log, emit)
        ensure_sdl(cmake, generator, dep / 'SDL', prefix, log, emit)
    except StopRequested:
        raise
    except Exception as exc:
        emit(f'Shared dependencies: {exc}')


def _needs_shared(items: list[BatchItem], queued: list[int]) -> bool:
    """True when a queued game belongs to a machine that is not emulated: an emulated machine (Adventure (ScummVM)) builds its own
    runtime and needs neither the engine sources, the Z80 translator nor the shared SDL2 here."""
    from .systems.registry import emulated
    games = [items[i] for i in queued if items[i].system and not (items[i].skipped or items[i].unknown or items[i].error)]
    return not games or any(not emulated(get_profile(item.system)) for item in games)


def convert_batch(items: list[BatchItem], output: Path, *, cancel: Event | None = None,
                  on_event=lambda kind, index, value: None, emit=print, jobs: int = 1,
                  overwrite: bool = True, prepare_shared: bool = False, clear_stop: bool = True,
                  in_use=None, asked=None, **options) -> dict:
    """`asked`: the player's copies of these games the window's card showed, and the answer (player_copies.Asked); without it they all
    stay."""
    if not isinstance(jobs, int) or jobs < 0:
        raise ValueError('Concurrent conversions must be 0 (automatic) or more.')
    jobs = core_budget.resolve_conversions(jobs)
    options = {**options, **{profile.parallel_games_option: jobs for profile in ALL_PROFILES
                             if profile.parallel_games_option}}
    started = time.perf_counter()
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    results: list[dict | None] = [None] * len(items)
    seen: dict[tuple[str, str], str] = {}
    active: set[tuple[str, str]] = set()
    families: dict[int, tuple] = {}     # row -> what it shares with another file of the same game (same_game.family); of the running ones, `running`
    running: dict[int, tuple] = {}
    ended: dict[int, list] = {}         # row -> what a former conversion of its file had left to remove, and went (one_version.resume_before)
    names: dict[str, _OutputNames] = {}
    variant_titles = _variant_titles(items)
    requested_identities = defaultdict(set)
    for item in items:
        if item.system and item.sha256 and not item.error:
            requested_identities[item.system].add(item.sha256)
    emit_lock = Lock()
    original_emit = emit

    def emit(message):
        with emit_lock:
            original_emit(message)

    stopped = False
    queued = list(range(len(items)))
    # A run of its own starts with the Stop flag down. A caller with several calls running together (the window's
    # line) lowers it once itself: a call that joins must not lower a « Stop now » that is being obeyed.
    if clear_stop:
        reset_stop()
    if prepare_shared and _needs_shared(items, queued):
        if _wants_z80_chain(items, queued):
            _prepare_shared(emit)
        else:
            _prepare_sdl(emit)
    with ThreadPoolExecutor(max_workers=jobs, thread_name_prefix='retro-recomp') as executor:
        pending = {}
        while queued or pending:
            core_budget.hold_while_paused() # the window's Pause (U13): no game is read or submitted until the resume
            while queued and len(pending) < jobs and not (cancel and cancel.is_set()):
                # A second copy of the same ROM waits for the first result: if
                # the first failed, the later copy is still allowed to retry.
                # It must not prevent unrelated ROMs from using vacant workers.
                # Nor does another file of a game being converted start: it finds that game once it is there (same_game).
                position = next((p for p, i in enumerate(queued) if (items[i].system, items[i].sha256) not in active
                                 and (i not in families or families[i] not in running.values())), None)
                if position is None:
                    break
                index = queued.pop(position)
                item = items[index]
                identity = (item.system, item.sha256)
                result = {"rom": str(item.path), "title": item.title, "system": item.system,
                          "sha256": item.sha256}
                try:
                    if item.skipped or item.unknown:
                        result.update(status="skipped" if item.skipped else "unrecognized",
                                      message=item.error)
                        emit(f"{item.title} : {item.error}")
                    elif item.error:
                        raise ConversionError(item.error)
                    else:
                        system = get_profile(item.system)
                        if profile_for_path(item.path, item.selected_system or None).id != system.id:
                            raise ConversionError("La console de cette ROM a changé depuis son ajout au lot.")
                        reading = read_source(system, item.path, item.variant)
                        if reading.sha256 != item.sha256:
                            raise ConversionError("La ROM a changé depuis son ajout au lot ; ajoute-la à nouveau.")
                        item.earlier = tuple(getattr(reading, 'earlier_games', ()) or ())
                        if identity in seen:
                            result.update(status="duplicate", duplicate_of=seen[identity],
                                message=f"Contenu ROM identique à « {seen[identity]} » malgré le nom différent.")
                            emit(f"{item.title} : {result['message']}")
                        else:
                            game_output = system_output(output, system.id)
                            game_output.mkdir(parents=True, exist_ok=True)
                            if system.id not in names:
                                emit(f'{system.name}: checking existing exports for the queued ROMs...')
                                names[system.id] = _OutputNames(game_output,
                                    identities=requested_identities[system.id], cancel=cancel)
                            if cancel and cancel.is_set():
                                # No compiler owns this row yet. Leave it
                                # pending rather than starting after Stop.
                                queued.insert(0, index)
                                break
                            if jobs > 1 and index not in families and (family := same_game.family(system, reading)):
                                families[index] = system.id, family
                                if families[index] in running.values():
                                    queued.insert(position, index)
                                    continue
                            if item.sha256 in names[system.id].unfinished:     # what a stopped conversion of this file left to do
                                path, left = names[system.id].unfinished.pop(item.sha256)
                                ended[index] = one_version.resume_before(system, item, path, left, emit, in_use)
                                names[system.id] = _OutputNames.again(names[system.id], requested_identities[system.id], cancel)
                            version = one_version.of(system, item, options, names[system.id].reports.get(item.sha256, ()), reading)
                            previous_export = names[system.id].own_export(item, version, emit)
                            if version is not None:         # the player named a core: what another one made is replaced
                                version.look(reading, game_output, names[system.id].read)
                            same_file = previous_export is not None and names[system.id].same_source_name(item, previous_export)
                            takes = version.keep(previous_export, same_file, names[system.id].titled(item, variant_titles.get(index), previous_export),
                                                 emit) if version is not None else None
                            keeping = previous_export if takes else None
                            if takes is False and same_file:       # two games under one title: this one gets another name
                                names[system.id].forget(previous_export, item.sha256)
                                previous_export = None
                            if previous_export and keeping is None and not names[system.id].same_source_name(item, previous_export):
                                result.update(status='duplicate', duplicate_of=previous_export.stem,
                                    message=f"Contenu ROM identique à « {previous_export.stem} » malgré le nom différent.")
                                emit(f"{item.title} : {result['message']}")
                            elif previous_export is None and not item.replace_earlier and (same := _same_game(system, reading, game_output, names[system.id], options)
                                                                                         or (version.formers[0].executable if version is not None and version.formers
                                                                                             and not overwrite else None)) is not None:
                                result.update(status='duplicate', duplicate_of=same.stem, same_game_as=same.name,
                                              executable=str(same), message=tr('same_game', options.get('language') or 'en',
                                                                               title=same.stem))
                                seen[identity] = item.title
                                emit(f"{item.title} : {result['message']}")
                            elif previous_export and not overwrite:
                                result.update(status='existing', executable=str(previous_export),
                                    message='Jeu déjà généré ; remplacement désactivé.', **_missing_hardware(
                                        names[system.id].report_of(item, previous_export)))
                                seen[identity] = item.title
                                emit(f"{item.title} : {result['message']}")
                            else:
                                replacing = _replacing(item, game_output, emit, in_use)
                                if replacing is None and version is not None and previous_export is None:
                                    replacing = version.take_place(game_output, emit, names[system.id].made)
                                keeping = keeping or names[system.id].kept_names.get(item.sha256)
                                target, previous = names[system.id].reserve(item, variant_titles.get(index), replacing, keeping)
                                if isinstance(replacing, one_version.Former) and target.name.casefold() != replacing.executable.name.casefold():
                                    replacing = version.replacing = None        # another game of this line has that name: it goes at the end
                                if replacing is not None and target.name.casefold() != replacing.executable.name.casefold():
                                    emit(f'{item.title}: « Replace » changes nothing, the game keeps its own exe ({target.name}); '
                                         f'{replacing.executable.name} stays.')
                                    replacing = None
                                if asked is not None:       # what the card showed is the player's, whatever its name
                                    previous = [path for path in previous if path not in asked]
                                if version is not None:     # one made with another core is not retired without a word: one_version.settle
                                    previous = [path for path in previous if version.other(path) is None]
                                reports = names[system.id].report_folder(item, target)
                                on_event("start", index, item.title)
                                future = executor.submit(_convert_in_budget, jobs, index, item, len(items), system,
                                    game_output, reports, target, previous, emit, options, replacing, in_use,
                                    copies=names[system.id].copies(item, target, previous), asked=asked, in_use=in_use,
                                    names=names[system.id], **({'version': version} if version is not None else {}))
                                if index in families:
                                    running[index] = families[index]
                                pending[future] = (index, identity, target)
                                active.add(identity)
                                continue
                except Exception as exc:
                    result.update(status="error", message=str(exc))
                    emit(f"{item.title} : {exc}")
                on_event("start", index, item.title)
                results[index] = result
                conversion_counts.converted([result])
                on_event("result", index, result)
            if pending:
                finished, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in sorted(finished, key=lambda value: pending[value][0]):
                    index, identity, target = pending.pop(future)
                    active.remove(identity)
                    running.pop(index, None)
                    result = future.result()
                    one_version.add_rows(result, ended.pop(index, ()))
                    succeeded = result['status'] in ('success', 'current')
                    names[identity[0]].finish(target, identity[1], succeeded, result, bool(machine_cores.cores(identity[0])))
                    if succeeded or result['status'] == MEASURED:
                        seen[identity] = items[index].title     # a second copy of the ROM would give the same
                    if succeeded:
                        from . import take_back_marks
                        take_back_marks.clear(*identity)        # a game whose reconversion from its export failed: its export may be asked again
                    results[index] = result
                    conversion_counts.converted([result])       # at once: a batch cut short keeps what it made
                    on_event("result", index, result)
            elif cancel and cancel.is_set():
                stopped = bool(queued)
                break
    completed = [result for result in results if result is not None]
    record = {"tool": "Retro-Recomp", "version": __version__,
        "created_utc": datetime.now(timezone.utc).isoformat(), "output": str(output),
        "requested": len(items), "jobs": jobs, "cancelled": stopped,
        # Rows killed by Stop count as remaining: they were not converted.
        "pending": len(items)-len(completed) + sum(r["status"] == "stopped" for r in completed),
        "stopped": sum(r["status"] == "stopped" for r in completed),
        "succeeded": sum(r["status"] == "success" for r in completed),
        "failed": sum(r["status"] == "error" for r in completed),
        "unrecognized": sum(r["status"] == "unrecognized" for r in completed),
        "skipped": sum(r["status"] == "skipped" for r in completed),
        "measured": sum(r["status"] == MEASURED for r in completed),
        "duplicates": sum(r["status"] == "duplicate" for r in completed), "games": completed}
    record['existing'] = sum(r['status'] == 'existing' for r in completed)
    record['current'] = sum(r['status'] == 'current' for r in completed)
    record['pending_installations'] = sum(r.get('pending_install', False) for r in completed)
    record['elapsed_seconds'] = round(time.perf_counter() - started, 3)
    directory = output / "datas"
    directory.mkdir(parents=True, exist_ok=True)
    atomic_json(directory / "Retro-Recomp-batch.json", record)
    return record
