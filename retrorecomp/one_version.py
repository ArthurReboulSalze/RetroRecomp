"""One game, one version, whichever core (Arthur, 2 January 2027): a player who names another core for a machine (machine_cores: in Options,
with « Reconvert with… », by `--core`) and converts a game again ends with the new version alone. For every machine with several cores.

What the version made with the former core may be, and where it goes:
- the same dump under the same name: the conversion writes over it, as it always did;
- the same dump under a name the player gave, when the game has no other: the new one takes its place and that name (`Version.keep`);
- other exes of the same dump (a renamed or pasted copy): removed without the window's question (player_copies, which still asks about
  the copies made with this very core);
- the same game from another file (same_game: an install packed again), which has another identity: the new one takes its place and its name
  (`Version.replacing`), or keeps its own when it has one already; the former one is removed, and what is the player's goes on (`_carry`).

The rules:
- **when in doubt, both files stay, and the log says so**;
- only when the player named a core (`named_core`) and that core made the game: « Automatic » changes nothing, nor does a game the named core
  cannot run, nor a multiplayer recipe;
- only a plain file (no link, no bundle) that proves it holds this very game (`proves`), asked again just before it goes; whose core is known
  (`core_of`) and is another; and which differs from the new one by nothing else (`compare`: PAL beside NTSC, CD32 pads beside joysticks).
  The PlayStation, the CD32 and the CDTV write no record at the end of their exes: there, only a conversion's own report that names the exe
  says its core, and a renamed or pasted one that no such report names stays;
- only once the new one is in place (converted now, or found up to date) and the player's saves are copied. Until then the former one is only
  moved aside for the time of the publication, and comes back if that fails (earlier_exports); its report comes back too (`Before`);
- nothing a batch made is removed by that batch (`batch._OutputNames.made`);
- one that runs, is locked or protected stays. The next conversion, up to date or not, looks at it again.
Its saves are never removed, only copied. An exe goes to the Recycle Bin or the trash where its drive has one.

What an error or a power cut leaves half done is written in the new game's report until it is done (`REPLACES`): the next conversion of that
file ends it, whatever core is asked (`resume`).

A judge module: it decides which finished games stay; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shutil
from types import SimpleNamespace

from . import machine_cores, report_folders

# In the new game's report while the version it takes the place of is not gone: {'identity', 'executable', 'core', 'rom'} of that one.
REPLACES = 'replaces'
# In the new game's report too: what the reports it wrote over said of the pads, by the simulation and the receipt of those conversions. A copy of
# a former version that could not go yet (it was running) is still known by it at the next conversion.
FORMER_FACTS, FORMER_MOST = 'former_versions', 4
DIFFERENT, UNSURE = 'it differs by more than its core', 'nothing says whether it differs by its core alone'
OTHER_GAME, NO_PROOF = 'it holds another game', 'the file does not prove that it is this game'
BUSY, RUNNING = 'it is being converted', 'the game is running'


# --- what a file is -----------------------------------------------------------------------------------------------------------------
@dataclass
class Former:
    """The same game made from another file with another core. It answers to the names of earlier_exports.Earlier, whose moves it uses."""
    core: machine_cores.Core
    identity: str
    executable: Path
    report: Path
    data: dict                  # what its report says
    state: str = ''             # 'taken': the new game has its place; 'kept': it could not make room, and the log said why
    disc: int = 0


def named_core(system: str, options: dict):
    """The core the player named for this machine; None on « Automatic », where nothing names one, and in a multiplayer recipe."""
    from .knowledge import recipe_directory
    options = options or {}
    if not machine_cores.cores(system) or system in options.get(machine_cores.UNCHOSEN, ()) or recipe_directory() is not None:
        return None
    if options.get(machine_cores.option_name(system)) in (None, '', machine_cores.AUTOMATIC):
        said = machine_cores.by_backend(system, options.get('backend') or '')
        if said is None or said == machine_cores.default(system):
            return None
    try:
        core = machine_cores.chosen(system, options)
    except ValueError:
        return None                         # the conversion refuses it in its own words
    return None if core.developer_only else core        # such a core publishes no game


def _record(executable: Path) -> dict | None:
    from .compiled_games import trailer_record
    return trailer_record(executable)


def holds(executable: Path, system: str) -> str | None:
    """The dump an exe of this machine holds, by its own bytes: '' for another machine's game, None when it does not say."""
    from .compiled_games import trailer_identity
    from .game_removal import identity_of
    record = _record(executable)
    if record is not None and isinstance(record.get('system'), dict):
        named = trailer_identity(record)
        return named[1] if named is not None and named[0] == system else ''
    return identity_of(executable)


def proves(executable: Path, system: str, identity: str, reports=()) -> str | None:
    """None when this file proves that it holds this dump: by its own bytes, else by the receipt of the conversion that made it (`reports`:
    contents), as « Delete game » has it. Else why not."""
    found = holds(executable, system)
    if found is None:
        receipts = {(report.get('export_receipt') or {}).get('sha256') for report in reports if not report.get('rebuilt')
                    and isinstance(report.get('export_receipt'), dict) and (report.get('rom') or {}).get('sha256') == identity}
        receipts.discard(None)
        return None if receipts and _digest(executable) in receipts else NO_PROOF
    return None if found == identity else OTHER_GAME


def _digest(path: Path) -> str | None:
    from .library import file_sha256
    try:
        return file_sha256(path)
    except OSError:
        return None


def core_of(executable, system: str, reports=()):
    """The core an exe was made with: what its own end says, else a conversion's own report that names it (`reports`: contents). None when
    neither says, or for another machine's game."""
    from .compiled_games import trailer_identity
    executable = Path(executable)
    if not report_folders.is_there(executable):
        return None
    record = _record(executable)
    if record is not None:
        return machine_cores.core_of_report(system, record) if (trailer_identity(record) or ('',))[0] == system else None
    named = _named(reports, executable)
    return machine_cores.core_of_report(system, named) if named else None


def _named(reports, path: Path) -> dict:
    """The conversion's own report that names this exe, {} without one."""
    return next((report for report in reports if isinstance(report, dict) and report.get('executable') == path.name
                 and not report.get('rebuilt')), {})


def _simulation(source) -> dict:
    from .simulation_identity import REPORT_KEY
    found = source.get(REPORT_KEY) if isinstance(source, dict) else None
    return found if isinstance(found, dict) else {}


def facts(source: dict) -> dict:
    """What tells two games of one dump apart besides their core, as a report or an exe's record says it: the video standard it runs at (None:
    not said), the options that change the run, the pads of an Amiga install."""
    from .simulation_identity import effective_standard
    options = _simulation(source).get('options')
    found = {name: str(value).casefold() for name, value in (options if isinstance(options, dict) else {}).items()
             if value is not None and name not in machine_cores.option_names()}
    found['standard'] = found.get('standard') or effective_standard(source)
    install = source.get('whdload') if isinstance(source, dict) else None
    if isinstance(install, dict) and install.get('pad'):
        found['pad'] = install['pad']
    return found


def facts_of(executable: Path, reports=(), pad=lambda: None) -> dict:
    """`facts` of an exe: of its own record, with the pads from the report of the conversion that made it, whatever name that report has for
    it (the same simulation, or the receipt of these very bytes); of the report that names it when it has no record. `pad`: asked last, what the dump itself says of them."""
    record = _record(executable)
    if record is None:
        return facts(_named(reports, executable))
    found, same = facts(record), _simulation(record).get('identity')
    if 'pad' not in found:
        known = [report for report in reports if 'pad' in facts(report)]
        made = next((report for report in known if same and _simulation(report).get('identity') == same), None)
        if made is None and known:
            digest = _digest(executable)
            made = next((report for report in known if (report.get('export_receipt') or {}).get('sha256') == digest), None)
        said = facts(made)['pad'] if made is not None else pad()
        if said:
            found['pad'] = said
    return found


def compare(old: dict, new: dict, but: tuple = ()) -> str:
    """'' when two games of one dump differ by their core alone, and by what `but` names; else DIFFERENT or UNSURE. `new` is known whole."""
    if any(old[name] != new[name] for name in old.keys() & new.keys() if old[name] is not None and new[name] is not None and name not in but):
        return DIFFERENT
    return UNSURE if old.get('standard') is None or new.get('standard') is None or 'pad' in new and 'pad' not in old else ''


def plain(path: Path) -> str | None:
    """None for a plain file; else why it is never touched."""
    from .bundle_format import is_bundle
    return 'it is a link' if path.is_symlink() else 'it is a bundle' if is_bundle(path) else None


# --- before a conversion ------------------------------------------------------------------------------------------------------------
@dataclass
class Version:
    """What one conversion with a named core may replace. `core`: the one named; `reports`: the contents of the game's reports."""
    system: object
    item: object
    options: dict
    core: machine_cores.Core
    reports: list = field(default_factory=list)
    formers: list = field(default_factory=list)
    replacing: Former | None = None
    kept: Path | None = None    # the exe of this dump whose place and name the new game takes
    old: dict | None = None     # its `facts`
    same_file: bool = False     # it was made from this very file: another standard is then a setting the player changed, not another game
    titled: bool = False        # it has the game's own title
    reading: object = None      # the file as its machine reads it
    spoken: set = field(default_factory=set)        # the exes the log has said stay
    gone: dict = field(default_factory=dict)        # a former core's name -> what the line about it names
    rows: list = field(default_factory=list)        # the result's `versions_replaced`
    _able: bool | None = None

    def able(self) -> bool:
        """Whether the named core makes this game (machine_cores.refusal), asked once and only when there is something to replace."""
        if self._able is None:
            self._able = not machine_cores.refusal(self.core, self.system.id, self.item.path, self.item.variant)
        return self._able

    def other(self, executable):
        """The core of this exe when it is another than the one named; None when it is the same, or not known."""
        core = core_of(executable, self.system.id, self.reports)
        return core if core is not None and core != self.core else None

    def names(self, target: Path) -> bool:
        """Whether the new game has a name that is not its title's from a version it replaces (batch.NAME_KEPT)."""
        from .core import executable_name
        return target.name != executable_name(self.item.title) and target in (self.kept, self.replacing.executable if self.replacing is not None else None)

    def coming(self, reading) -> dict:
        """`facts` of the game about to be made: as its machine's reader has them (same_game.facts), else the standard the conversion takes, asked
        for or from the file (request_rows.hold_standard)."""
        from .same_game import facts as of_reading
        from .simulation_identity import forced_standard
        found = of_reading(self.system, reading)
        if found is None:
            asked = self.item.standard_override or self.options.get('standard_override')
            found = {'standard': forced_standard({'standard_override': asked}) or str(self.item.video_hint or '').casefold() or None}
        return found

    def pad(self) -> str | None:
        from .same_game import slave_pad
        return slave_pad(self.system, self.reading)

    def keep(self, previous, same_file: bool, titled: bool, emit) -> bool | None:
        """Whether the new game takes the place of `previous`, an exe of this dump (`proves` was asked), whatever the player called it: None when
        that is not asked (no exe, or not one of another core); False when both stay, and the log has said why. `same_file`: it was made from
        this file; `titled`: it has the game's own title."""
        if previous is None or not self.able():
            return None
        if core_of(previous, self.system.id, self.reports) is None and not titled:
            emit(f'{self.item.title}: {Path(previous).name} stays (neither its end nor a report says which core it was made with).')
        core = self.other(previous)
        if core is None:
            return None
        self.same_file, self.titled = same_file, titled
        self.old = facts_of(Path(previous), self.reports, self.pad)
        why = plain(Path(previous)) or self.parts(self.coming(self.reading))
        if why:
            self.stays(Path(previous), core, why, emit)
            return False
        self.kept = Path(previous)
        return True

    def parts(self, new: dict) -> str:
        """What makes the exe there (`old`) and the new game two games, '' for one: of the same file, or under the game's own title, what
        nothing says is no reason."""
        why = compare(self.old, new, ('standard',) if self.same_file else ())
        return '' if why == UNSURE and (self.same_file or self.titled) else why

    def stays(self, path: Path, core, why: str, emit) -> None:
        if path in self.spoken:
            return
        self.spoken.add(path)
        emit(f'{self.item.title}: {path.name}, its {_name(core)} version, stays ({why}).')

    def look(self, reading, folder: Path, reports) -> None:
        """Find the same game made from other files with other cores (`formers`). `reports`: the folder's, [(path, content)]."""
        from .same_game import has_reader, other_core_exports
        if has_reader(self.system) and self.able():
            self.formers = [former for former in other_core_exports(self.system, reading, folder, reports, self.core)
                            if core_of(former.executable, self.system.id, [former.data]) == former.core]

    def take_place(self, folder: Path, emit, made=()) -> Former | None:
        """The former version whose place and name a game with no exe of its own takes: the first that is the converter's own."""
        for former in self.formers:
            if (reason := _why_kept(former, folder, made)) is None:
                self.replacing = former
                return former
            former.state = 'kept'
            self.stays(former.executable, former.core, reason, emit)
        return None


def _why_kept(former: Former, folder: Path, made=(), in_use=None) -> str | None:
    """Why a former version made from another file may not be touched now, None when it may."""
    from .earlier_exports import why_kept
    from .player_copies import place
    if place(former.executable) in made:
        return 'this batch has just made it'
    if report_folders.busy(former.identity):
        return BUSY                         # another row makes that one again, in the same report folder
    return plain(former.executable) or why_kept(former, [folder], in_use)


def of(system, item, options: dict, entries=(), reading=None) -> Version | None:
    """What this conversion may replace; None when the player named no core, and nothing is then read. `entries`: this dump's reports
    (report_folders.Entry)."""
    core = named_core(system.id, options)
    if core is None:
        return None
    reports = [report for entry in entries if (report := report_folders.read_report(entry.report)) is not None]
    return Version(system, item, options, core, reports + [each for report in reports for each in former_facts(report)],
                   reading=reading)


def former_facts(report: dict) -> list[dict]:
    found = report.get(FORMER_FACTS)
    return [each for each in found if isinstance(each, dict)] if isinstance(found, list) else []


def with_former_facts(said: dict, report: dict) -> None:
    """`report`, about to be written over `said`, this dump's: what only `said` knows of the exes it made (`FORMER_FACTS`)."""
    found = former_facts(said)
    if 'pad' in facts(said):
        made = {'simulation_identity': {'identity': _simulation(said).get('identity')}, 'whdload': {'pad': said['whdload']['pad']},
                'export_receipt': {'sha256': (said.get('export_receipt') or {}).get('sha256')}}
        found = [*(each for each in found if each != made), made]
    if found:
        report[FORMER_FACTS] = found[-FORMER_MOST:]


def standard_changed(old, new, title: str, emit) -> None:
    """The line of a game made again in another video standard, whatever the cores."""
    if old and new and old != new:
        emit(f'{title}: the {str(old).upper()} version was replaced by the {str(new).upper()} one.')


def _name(core) -> str:
    return machine_cores.short_name(core)


class Before:
    """The game that is there before its conversion: its core, and its report, which comes back when the conversion publishes nothing (a
    converter that fails late has written its own in the same place)."""

    def __init__(self, version: Version, target: Path, report: Path):
        self.target, self.report = Path(target), Path(report)
        former = version.replacing          # its exe is there: said once it is gone (batch.retire_earlier)
        self.core = version.other(target) if former is None or former.executable != Path(target) else None
        self.mark, self.text = self._mark(), None
        if self.core is not None:
            try:
                self.text = self.report.read_bytes()
            except OSError:
                pass

    def _mark(self):
        try:
            found = self.target.stat()
            return found.st_size, found.st_mtime_ns
        except OSError:
            return None

    def restore(self) -> None:
        if self.text is None or self.mark is None or self._mark() != self.mark:
            return                          # nothing was there, or the new game is in place whatever went wrong after
        try:
            if not self.report.is_file() or self.report.read_bytes() != self.text:
                self.report.parent.mkdir(parents=True, exist_ok=True)
                self.report.write_bytes(self.text)
        except OSError as error:
            from .game_logs import swallowed
            swallowed('the report of a game that stays', error)


# --- the publication ----------------------------------------------------------------------------------------------------------------
def open_now(in_use=None):
    """Whether a game runs: the window's own check, and the system's (a running exe can be renamed, on both systems)."""
    from . import player_copies
    return lambda path: bool(in_use is not None and in_use(path)) or player_copies.game_running([path])


def in_the_way(target: Path, system: str, identity: str, report: dict, version: Version | None, reports=()) -> str | None:
    """Asked just before the new game is written over `target`: why what is there must stay, None when it may go. Another game always stays,
    for every conversion. With a named core, so do a file that proves nothing and a version that turns out to differ by more than its core."""
    if not report_folders.is_there(target):
        return None
    why = proves(target, system, identity, reports)
    if why is not None:
        return why if why == OTHER_GAME or version is not None and version.other(target) is not None else None
    if version is not None and version.kept == target and version.old is not None:
        return version.parts(facts(report)) or None
    return None


def retirable(path: Path, system: str, identity: str, report: dict, version: Version | None, made=(), reports=(), same_file=False) -> str | None:
    """Asked just before an exe a former report of this dump names is removed once its game is made under another name: why it stays, None
    when it may go. `same_file`: it was made from the file converted now, in another standard perhaps: a setting the player changed. One that proves nothing (an export of 1.10 or before) goes on that report's word as it always did, but for a named core."""
    from .player_copies import place
    if place(path) in made:
        return 'this batch has just made it'
    why = proves(path, system, identity, reports)
    if why is not None and (why == OTHER_GAME or version is not None):
        return why
    return 'it runs in another video standard' if not same_file and compare({'standard': facts_of(path, reports)['standard']},
                                                          {'standard': facts(report)['standard']}) == DIFFERENT else None


def journal(former: Former) -> dict:
    """What `resume` needs of a former version once its report is gone."""
    rom = former.data.get('rom') or {}
    return {'identity': former.identity, 'executable': former.executable.name, 'core': former.core.id,
            'rom': {key: rom[key] for key in ('sha256', 'archive_sha256') if rom.get(key)}}


def set_aside(former: Former, folder: Path, in_use=None, made=()):
    """earlier_exports.set_aside for a former version: moved beside, or why it stays."""
    from . import earlier_exports
    taken = _why_kept(former, folder, made, open_now(in_use)) or earlier_exports.set_aside(former, [folder], open_now(in_use))
    if isinstance(taken, str):
        former.state = 'kept'
    return taken


def resume(profile, folder: Path, identity: str, title: str, report_path: Path, report: dict, emit, in_use=None) -> dict | None:
    """End what the publication of a game in the place of a former version began (`REPLACES`): just after it, or at the next conversion of the
    same file when something stopped it. The saves are copied first, then the former exe (beside, « … (replaced) ») and its report go. None
    while it is not ended, the log says why; else the row for `versions_replaced`, {} when there was nothing left to do or the former
    version has its place back."""
    from .library import atomic_json
    left = report.get(REPLACES)
    name = left.get('executable') if isinstance(left, dict) else None
    if (not isinstance(name, str) or Path(name).name != name or not report_folders.valid(left.get('identity'))
            or left['identity'] == identity):           # a damaged report: a game is never its own former version
        if report.pop(REPLACES, None) is not None:
            atomic_json(report_path, report)
        return {}
    folder = Path(folder)
    place, former = folder / name, left['identity']
    beside = [path for path in sorted(folder.glob(_literal(place.stem) + ' (replaced*)' + place.suffix))
              if path.is_file() and plain(path) is None and holds(path, profile.id) == former]
    there = holds(place, profile.id) if report_folders.is_there(place) else None
    core = next((core for core in machine_cores.cores(profile.id) if core.id == left.get('core')), None)
    row = {}
    if not report_folders.is_there(place):
        if beside:                          # stopped before the new one was there
            os.replace(beside[0], place)
            for entry in report_folders.entries_of(folder, former):
                if entry.executable == beside[0].name:          # a scan made in between gave its report that name
                    atomic_json(entry.report, {**(report_folders.read_report(entry.report) or {}), 'executable': place.name})
            emit(f'{title}: {place.name}, moved aside by a conversion that was stopped, has its name back.')
    elif there == identity:
        if report_folders.busy(former) or open_now(in_use)(place):
            emit(f'{title}: {place.name} is in use: what is left of its {_name(core)} version is looked at again at the next conversion.')
            return None
        lines, whole = _carry(profile, folder, left, identity, report, place)
        for line in lines:
            emit(f'{title}: {line}')
        stays = f'{beside[0].name} stays' if beside else 'its report stays'
        if not whole:
            emit(f'{title}: {stays}; the next conversion tries again.')
            return None
        reason = _discard(folder, place, former, beside)
        if reason is not None:
            emit(f'{title}: the {_name(core)} version could not be removed ({reason}): {stays}; the next conversion tries again.')
            return None
        row = {'path': str(place), 'identity': former, 'core': left.get('core')}
    elif there != former and beside:
        emit(f'{title}: {beside[0].name} is its {_name(core)} version, moved aside by a conversion that was stopped: it stays, another game has its name now.')
    report.pop(REPLACES, None)
    try:
        atomic_json(report_path, report)
    except OSError as error:                # asked again next time, and nothing is left to do then
        from .game_logs import swallowed
        swallowed('the report of a game that replaced another', error)
    return row


def resume_before(profile, item, report_path: Path, report: dict, emit, in_use=None) -> list[dict]:
    """`resume` at the start of a conversion: the rows of what went, said here. Nothing that goes wrong with it stops the conversion."""
    try:
        row = resume(profile, Path(report_path).parents[3], item.sha256, item.title, Path(report_path), report, emit, in_use)
    except Exception as error:              # noqa: BLE001
        emit(f'{item.title}: what an earlier conversion left to do could not be ended ({error}); the next one tries again.')
        return []
    if not row:
        return []
    names = [_name(core) for core in (next((each for each in machine_cores.cores(profile.id) if each.id == row['core']), None),
                                      machine_cores.core_of_report(profile.id, report))]
    emit(f'{item.title}: the {names[0]} version was replaced by the {names[1]} one.')
    return [row]


def add_rows(result: dict, rows) -> None:
    if rows and result.get('status') in ('success', 'current'):
        result['versions_replaced'] = [*(result.get('versions_replaced') or ()), *rows]


def _literal(text: str) -> str:
    return re.sub(r'([*?[])', r'[\1]', text)


def _discard(folder: Path, place: Path, former: str, beside) -> str | None:
    """The former exe beside the new game, its report folder and its launcher's picture removed; None, else why not. The custom settings are
    the name's: they stay."""
    from . import game_removal
    files = list(beside)
    for entry in report_folders.entries_of(folder, former):
        if entry.executable in (place.name, *(path.name for path in beside)) and entry.folder.parent == report_folders.reports_folder(folder):
            files.append(entry.folder)
    picture = folder / 'datas/launchers' / f'{former}.png'
    files += [picture] if picture.is_file() else []
    if not files:
        return None
    try:
        game_removal.delete(game_removal.Plan(None, files=files, trash=game_removal.trash_available(*files)), with_saves=False)
    except Exception as error:              # noqa: BLE001 - a file in use, a Recycle Bin that refused
        return str(error) or type(error).__name__
    return None


# --- once the new game is in place --------------------------------------------------------------------------------------------------
def settle(version: Version, before: Before, result: dict, others, emit, in_use=None, made=()) -> list[Path]:
    """After a conversion: what was made with another core goes (see the module's text), one line says what was replaced. `others`: the
    other exes of this dump. Returns those the log has spoken of. Nothing here fails the game: it is delivered."""
    spoken = []
    if result.get('status') in ('success', 'current') and result.get('executable') and not result.get('pending_install'):
        spoken = _settle(version, before, result, others, emit, in_use, made)
    elif result.get('status') not in ('success', 'current'):
        before.restore()
    if version.rows:
        result['versions_replaced'] = version.rows
    for name, files in version.gone.items():
        emit(f'{version.item.title}: the {name} version was replaced by the {_name(version.core)} one.'
             + (f' Removed: {", ".join(files)}.' if files else ''))
    return spoken


def replaced(version: Version, core, file: str = '') -> None:
    version.gone.setdefault(_name(core), []).extend([file] if file else [])


def _settle(version: Version, before: Before, result: dict, others, emit, in_use, made) -> list[Path]:
    item, system, core = version.item, version.system.id, version.core
    target = Path(result['executable'])
    report = report_folders.read_report(result.get('report')) or {}
    if report.get('core_instead') or machine_cores.core_of_report(system, report) != core:
        return []
    from .game_removal import trash_available
    from .player_copies import _remove, place
    new, spoken = facts(report), []
    if result['status'] == 'success' and before.core is not None and place(before.target) == place(target):
        replaced(version, before.core)
    for path in map(Path, others):
        former = version.other(path) if place(path) != place(target) and place(path) not in made else None
        if former is None:
            continue
        spoken.append(path)
        reason = plain(path) or compare(facts_of(path, version.reports, version.pad), new)
        if not reason:
            in_bin = trash_available(path)
            try:
                reason = _remove(path, system, item.sha256, [target.parent], open_now(in_use), trash=in_bin)
            except Exception as error:      # noqa: BLE001 - the game is delivered
                reason = str(error) or type(error).__name__
        if reason:
            version.stays(path, former, reason, emit)
            continue
        replaced(version, former, f'{path.name} {_where(in_bin)}')
        version.rows.append({'path': str(path), 'identity': item.sha256, 'core': former.id})
    for former in version.formers:
        # as it is now: an earlier game of this run may have been made in its place
        if former.state or not report_folders.is_there(former.executable) or core_of(former.executable, system, [former.data]) != former.core:
            continue
        reason, in_bin = _remove_former(version, former, report, target, emit, in_use, made)
        if reason is not None:
            version.stays(former.executable, former.core, reason, emit)
            continue
        replaced(version, former.core, f'{former.executable.name} {_where(in_bin)}')
        version.rows.append({'path': str(former.executable), 'identity': former.identity, 'core': former.core.id})
    return spoken


def _where(in_bin: bool) -> str:
    return '(to the Recycle Bin)' if in_bin else '(for good: no Recycle Bin on its drive)'


def _remove_former(version, former: Former, report: dict, target: Path, emit, in_use, made) -> tuple[str | None, bool]:
    """A former version whose name the new game does not have: its saves and settings copied, then its exe, its report folder and its settings
    removed. (None, whether they went to the Recycle Bin), else why it stays."""
    from . import earlier_exports
    reason = _why_kept(former, target.parent, made, open_now(in_use))
    if reason is not None:
        return reason, False
    try:
        with former.executable.open('r+b'):         # refused while something holds the file, or when it is protected
            pass
    except OSError as error:
        return f'it is running, locked or protected: {error.strerror or type(error).__name__}', False
    lines, whole = _carry(version.system, target.parent, journal(former), version.item.sha256, report, target)
    for line in lines:
        emit(f'{version.item.title}: {line}')
    if not whole:
        return 'its saves could not be copied', False
    done = earlier_exports.remove([former], [target.parent])
    return (None if done.removed else done.reason or 'it could not be removed'), not done.final


def _carry(profile, folder: Path, former: dict, identity: str, report: dict, target: Path) -> tuple[list[str], bool]:
    """What the converter and the game keep by the former file's identity and that is the player's, copied for the new one's where it has
    none: the saves (the machine's own reader knows where: same_game.carry_saves), the cover and the card, the name given in the list, the
    custom settings when the new exe has another name. (The lines for the log, whether all of it is copied.) `former`: `journal`."""
    from . import game_names
    from .game_details import Cards
    from .game_profiles import profile_path
    from .same_game import carry_saves
    from .title_saves import NotNow
    system = profile.id

    def name():
        given = game_names.names()
        if (kept := given.get(game_names.key(system, former['identity']))) and game_names.key(system, identity) not in given:
            game_names.rename(system, identity, kept)

    def settings():
        source, wanted = profile_path(folder / former['executable']), profile_path(target)
        if source.is_file() and not wanted.exists():
            shutil.copyfile(source, wanted)
    lines, whole = [], True
    for what, step in (('saves', lambda: carry_saves(profile, folder, former, report)), ('custom settings', settings),
                       ('cover', lambda: Cards().carry(_game(system, former['identity']), _game(system, identity))), ('name in the list', name)):
        try:
            said = step()
        except NotNow as held:
            said, whole = str(held), False
        except Exception as error:          # noqa: BLE001 - the former one's are only read: they are still there
            said, whole = f'its {what} could not be copied from the former version ({error}); they stay where they are.', False
        if isinstance(said, str) and said:
            lines.append(said)
    return lines, whole


def _game(system: str, identity: str):
    return SimpleNamespace(system=system, identity=identity, executable='', report='', title='')


def cover_of(version: Version | None, cards) -> tuple[Path | None, bool]:
    """(the player's own cover of the former version, whether the player took its box art away), for a new one that has no word of its own."""
    former = version.replacing if version is not None else None
    if former is None:
        return None, False
    game = _game(version.system.id, former.identity)
    return cards.override(game), cards.removed(game)


# --- the library's list -------------------------------------------------------------------------------------------------------------
def _replaced(result: dict):
    return [row for row in result.get('versions_replaced') or () if isinstance(row, dict)]


def enlist(inventory, result: dict, game, memory=None) -> None:
    """The new game in the library's list (compiled_games.Inventory.remember) with the favourite, the « Custom settings » line and the last
    date played of the versions it replaced, which leave the list. The caller saves it. `memory`: front_end.Memory."""
    from .compiled_games import Game
    rows = {row.key: row for row in inventory.snapshot()}
    leaving = []
    for row in _replaced(result):
        old = Game(row['path'], game.system, row['identity'], '')
        leaving.append(old)
        known = rows.get(old.key)
        if row['identity'] == game.identity:
            continue                        # the same dump: the list keeps its favourite by itself
        game.favorite |= any(each.favorite for each in rows.values() if (each.system, each.identity) == (game.system, row['identity']))
        if known is not None and known.identity == row['identity']:
            game.custom_settings |= known.custom_settings
        _played(memory, old, game)
    inventory.remember(game)
    for old in leaving:
        if old.key != game.key:
            inventory.forget(old)


def memory_of(host, result: dict):
    """The front-end's memory of a run's host (ui_bridge_front_end.played_memory), only when a date has to follow its game."""
    return host.played_memory() if _replaced(result) and hasattr(host, 'played_memory') else None


def _played(memory, old, game) -> None:
    from .front_end import game_key
    when = memory.played.get(game_key(old)) if memory is not None else None
    if when and when > memory.played.get(game_key(game), 0):
        memory.mark_played(game, when)


def enlist_later(results) -> None:
    """After the command line's conversions, which hold no list: what `enlist` does, left in the files for the next scan of the list
    (Inventory.left). Nothing is opened when no game took the place of one from another file."""
    from .compiled_games import Game, Inventory
    from .front_end import Memory
    moved = [(result, row) for result in results for row in _replaced(result) if row['identity'] != result.get('sha256')]
    if not moved:
        return
    try:
        inventory, memory = Inventory(), Memory()
        for result, row in moved:
            game = Game(result['executable'], result['system'], result['sha256'], result.get('title') or '')
            old = Game(row['path'], result['system'], row['identity'], '')
            _played(memory, old, game)
            known = inventory.games.get(old.key)
            if known is None or known.identity != row['identity']:
                continue
            inventory.forget(old)
            if known.favorite or known.custom_settings:
                inventory.left[game.key] = {'system': game.system, 'identity': game.identity, 'favorite': known.favorite,
                                            'custom_settings': known.custom_settings}
        inventory.save()
    except (OSError, ValueError, KeyError) as error:
        from .game_logs import swallowed
        swallowed('the list after a game was replaced', error)


# --- the window's question and Reconvert --------------------------------------------------------------------------------------------
def asked_about(system: str, source, options, folder, names, own) -> list[str]:
    """Among the copies `names` of a game about to be converted, those the window asks about: not the ones the conversion removes by
    itself. `source`: gives (the game's file, its variant), () when it is not known; `folder`: player_copies.Folder, which has read or reads the
    end of each; `own`: the game's exe, None without one."""
    core = named_core(system, options)
    if core is None:
        return list(names)
    first, game = machine_cores.primary(system), folder.options(own) or {}
    said = lambda found: facts({'simulation_identity': {'options': found}})

    def goes(name):
        found = folder.options(name)
        return (found is not None and (found.get(machine_cores.option_name(system)) or first.id) != core.id
                and compare(said(found), said(game)) != DIFFERENT)
    going = [name for name in names if goes(name)]
    if going and (known := source()) and machine_cores.refusal(core, system, *known):
        return list(names)
    return [name for name in names if name not in going]


def reports_of_others(inventory, game, core) -> list[tuple[Path, dict]]:
    """The reports that can name a version of `game` made with another core than `core`: in its own folder, the ones of the other games the
    library's list does not know to be made with it. No other report is opened."""
    folder, name = os.path.dirname(game.key), _name(core)
    found = [(Path(row.report), report_folders.read_report(row.report)) for row in inventory.snapshot()
             if row.system == game.system and row.identity != game.identity and row.report and not row.rebuilt
             and os.path.dirname(row.key) == folder and inventory.core_name(row) != name]
    return [(path, report) for path, report in found if report is not None]


def same_dump(rows, game, chosen=()) -> list[Path]:
    """The other exes of a game of the library in its own folder, by the library's `rows`; not those reconverted with it (`chosen`: keys)."""
    folder = os.path.dirname(game.key)
    return [Path(row.executable) for row in rows if (row.system, row.identity) == (game.system, game.identity)
            and row.key != game.key and row.key not in chosen and os.path.dirname(row.key) == folder]
