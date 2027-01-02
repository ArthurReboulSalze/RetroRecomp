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
- only when the player named a core (`named_core`) and that core made the game: « Automatic » changes nothing, nor does a game the named core
  cannot run, nor a multiplayer recipe;
- only once the new one is in place (converted now, or found up to date). Until then the former one is only moved aside for the time of the
  publication, and comes back if that fails (earlier_exports.set_aside, restore); its report comes back too (`Before`);
- only a file proved as « Delete game » or the removal of a copy proves one, whose core is known (`core_of`) and is another, and which
  differs from the new one by nothing else its record says (`differs`: PAL beside NTSC stays two games);
- one that runs, is locked or protected stays, and the log says so. The next conversion, up to date or not, looks at it again.
Its saves are never removed, only copied. An exe goes to the Recycle Bin or the trash where its drive has one.

A judge module: it decides which finished games stay; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

from . import machine_cores, report_folders


# --- what is there ------------------------------------------------------------------------------------------------------------------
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
    return next((machine_cores.core_of_report(system, report) for report in reports
                 if isinstance(report, dict) and not report.get('rebuilt') and report.get('executable') == executable.name), None)


def _run(record) -> dict:
    """The run's options a report or a record says (simulation_identity), {} when it says none."""
    from .simulation_identity import REPORT_KEY
    run = record.get(REPORT_KEY) if isinstance(record, dict) else None
    options = run.get('options') if isinstance(run, dict) else None
    return options if isinstance(options, dict) else {}


def differs(system: str, first: dict, second: dict) -> bool:
    """Whether two games differ by more than their core, as far as the options of their runs say: by one that both name."""
    option = machine_cores.option_name(system)
    return any(str(first[name]).casefold() != str(second[name]).casefold() for name in first.keys() & second.keys()
               if name != option and first[name] is not None and second[name] is not None)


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

    def keep(self, previous) -> bool:
        """Whether the new game takes the place of `previous`, the one exe of this dump, whatever the player called it. Not when one of the two
        was asked for in a video standard of its own: then they are two games."""
        from .simulation_identity import forced_in, forced_standard
        if previous is None or self.other(previous) is None or not self.able():
            return False
        record = _record(previous) or next((report for report in self.reports if report.get('executable') == Path(previous).name), {})
        asked = self.item.standard_override or self.options.get('standard_override')
        if forced_in(record) != forced_standard({'standard_override': asked}):
            return False
        self.kept = Path(previous)
        return True

    def look(self, reading, folder: Path, reports) -> None:
        """Find the same game made from other files with other cores (`formers`). `reports`: the folder's, [(path, content)]."""
        from .same_game import has_reader, other_core_exports
        if has_reader(self.system) and self.able():
            self.formers = [former for former in other_core_exports(self.system, reading, folder, reports, self.core)
                            if core_of(former.executable, self.system.id, [former.data]) == former.core]

    def take_place(self, folder: Path, emit) -> Former | None:
        """The former version whose place and name a game with no exe of its own takes: the first that is the converter's own."""
        from .earlier_exports import why_kept
        for former in self.formers:
            reason = why_kept(former, [folder])
            if reason is None:
                self.replacing = former
                return former
            former.state = 'kept'
            emit(f'{self.item.title}: {former.executable.name}, its {_name(former.core)} version, stays ({reason}).')
        return None


def of(system, item, options: dict, entries=()) -> Version | None:
    """What this conversion may replace; None when the player named no core, and nothing is then read. `entries`: this dump's reports
    (report_folders.Entry)."""
    core = named_core(system.id, options)
    if core is None:
        return None
    return Version(system, item, options, core, list(filter(None, (report_folders.read_report(entry.report) for entry in entries))))


def _name(core) -> str:
    return machine_cores.short_name(core)


class Before:
    """The game that is there before its conversion: its core, and its report, which comes back when the conversion publishes nothing (a
    converter that fails late has written its own in the same place)."""

    def __init__(self, version: Version, target: Path, report: Path):
        self.target, self.report = Path(target), Path(report)
        self.core = version.other(target)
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


# --- the publication under the former one's name ------------------------------------------------------------------------------------
def open_now(in_use=None):
    """Whether a game runs: the window's own check, and the system's (a running exe can be renamed, on both systems)."""
    from . import player_copies
    return lambda path: bool(in_use is not None and in_use(path)) or player_copies.game_running([path])


BUSY = 'it is being converted'


def set_aside(former: Former, folder: Path, in_use=None):
    """earlier_exports.set_aside for a former version: moved beside, or why it stays."""
    from . import earlier_exports
    taken = BUSY if report_folders.busy(former.identity) else earlier_exports.set_aside(former, [folder], open_now(in_use))
    if isinstance(taken, str):
        former.state = 'kept'
    return taken


def retire(taken) -> str | None:
    """The new game is in place under the former one's name: that one goes (earlier_exports.retire), but for the custom settings, which are
    the name's. None, else why it stays beside (English)."""
    from .earlier_exports import retire as retire_export
    from .game_profiles import profile_path
    former = taken.earlier
    former.state = 'taken'
    settings = profile_path(former.executable)
    taken.plan.files = [path for path in taken.plan.files if path != settings]
    return retire_export(taken)


# --- once the new game is in place --------------------------------------------------------------------------------------------------
def settle(version: Version, before: Before, result: dict, others, emit, in_use=None) -> list[Path]:
    """After a conversion: what was made with another core goes (see the module's text), one line says what was replaced. `others`: the
    other exes of this dump. Returns those the log has spoken of. Nothing here fails the game: it is delivered."""
    item, system, core = version.item, version.system.id, version.core
    if result.get('status') not in ('success', 'current') or result.get('pending_install') or not result.get('executable'):
        if result.get('status') not in ('success', 'current'):
            before.restore()
        return []
    target = Path(result['executable'])
    report = report_folders.read_report(result.get('report')) or {}
    if report.get('core_instead') or machine_cores.core_of_report(system, report) != core:
        return []
    from .compiled_games import trailer_identity
    from .game_removal import trash_available
    from .player_copies import _remove, place
    new, spoken, gone = _run(report) or _run(_record(target)), [], {}         # gone: the former core -> what the line names
    rows = result['versions_replaced'] = []

    def replaced(former, files=''):
        gone.setdefault(_name(former), []).extend([files] if files else [])

    if result['status'] == 'success' and before.core is not None and place(before.target) == place(target):
        replaced(before.core)
    for path in others:
        path = Path(path)
        former = version.other(path) if place(path) != place(target) else None
        if former is None or _is_bundle(path) or differs(system, _run(_record(path)) or _run(_named(version.reports, path)), new):
            continue
        spoken.append(path)
        in_bin = trash_available(path)
        try:
            reason = _remove(path, system, item.sha256, [target.parent], open_now(in_use), trash=in_bin)
        except Exception as error:          # noqa: BLE001 - the game is delivered
            reason = str(error) or type(error).__name__
        if reason is None:
            replaced(former, f'{path.name} {_where(in_bin)}')
            rows.append({'path': str(path), 'identity': item.sha256, 'core': former.id})
        else:
            emit(f'{item.title}: {path.name}, its {_name(former)} version, stays ({reason}).')
    for former in version.formers:
        if former.state == 'kept':
            continue
        if former.state != 'taken':
            # as it is now: an earlier game of this run may have been made in its place
            if not report_folders.is_there(former.executable) or core_of(former.executable, system, [former.data]) != former.core:
                continue
            _carry_settings(former.executable, target)
            reason, in_bin = _remove_former(former, target.parent, in_use)
            if reason is not None:
                emit(f'{item.title}: {former.executable.name}, its {_name(former.core)} version, stays ({reason}).')
                continue
            replaced(former.core, f'{former.executable.name} {_where(in_bin)}')
        else:
            replaced(former.core)
        rows.append({'path': str(former.executable), 'identity': former.identity, 'core': former.core.id})
        for line in _carry(version, former, report, target):
            emit(f'{item.title}: {line}')
    if not rows:
        del result['versions_replaced']
    for name, files in gone.items():
        emit(f'{item.title}: the {name} version was replaced by the {_name(core)} one.' + (f' Removed: {", ".join(files)}.' if files else ''))
    return spoken


def _where(in_bin: bool) -> str:
    return '(to the Recycle Bin)' if in_bin else '(for good: no Recycle Bin on its drive)'


def _named(reports, path: Path) -> dict:
    return next((report for report in reports if report.get('executable') == path.name and not report.get('rebuilt')), {})


def _is_bundle(path: Path) -> bool:
    from .bundle_format import is_bundle
    return is_bundle(path)


def _remove_former(former: Former, folder: Path, in_use) -> tuple[str | None, bool]:
    """(None once the former version, its report folder and its settings are gone, else why it stays; whether they went to the Recycle Bin)."""
    from . import earlier_exports
    if report_folders.busy(former.identity):
        return BUSY, False                  # another row of this line makes that one again, in the same report folder
    if open_now(in_use)(former.executable):
        return 'the game is running', False
    try:
        with former.executable.open('r+b'):         # refused while something holds the file, or when it is protected
            pass
    except OSError as error:
        return f'it is running, locked or protected: {error.strerror or type(error).__name__}', False
    done = earlier_exports.remove([former], [folder])
    return (None if done.removed else done.reason or 'it could not be removed'), not done.final


def _carry_settings(former: Path, target: Path) -> None:
    """The custom settings of a former version whose name the new game does not take: copied when that one has none."""
    from .game_profiles import profile_path
    source, wanted = profile_path(former), profile_path(target)
    try:
        if source.is_file() and not wanted.exists():
            shutil.copyfile(source, wanted)
    except OSError as error:
        from .game_logs import swallowed
        swallowed('the custom settings of a replaced game', error)


def _carry(version: Version, former: Former, report: dict, target: Path):
    """What the converter and the game keep by the former file's identity and that is the player's, copied for the new one's where it has
    none: the saves (the machine's own reader knows where: same_game.carry_saves), the cover and the card, the name given in the list.
    The lines for the log."""
    from . import game_names
    from .game_details import Cards
    from .same_game import carry_saves
    system, identity = version.system.id, version.item.sha256

    def name():
        given = game_names.names()
        if (kept := given.get(game_names.key(system, former.identity))) and game_names.key(system, identity) not in given:
            game_names.rename(system, identity, kept)
    steps = (('saves', lambda: carry_saves(version.system, target.parent, former.data, report)),
             ('cover', lambda: Cards().carry(_game(system, former.identity), _game(system, identity))), ('name in the list', name))
    for what, step in steps:
        try:
            said = step()
        except Exception as error:          # noqa: BLE001 - the former one's are only read: they are still there
            said = f'its {what} could not be copied from the former version ({error}); they stay where they are.'
        if isinstance(said, str) and said:
            yield said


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
        if known is not None and known.identity == row['identity']:
            game.favorite |= known.favorite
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
def asked_about(system: str, item, options, folder, names, own) -> list[str]:
    """Among the copies `names` of a game about to be converted, those the window asks about: not the ones the conversion removes by
    itself. `folder`: player_copies.Folder, which has read or reads the end of each; `own`: the game's exe, None without one."""
    core = named_core(system, options)
    if core is None:
        return list(names)
    first, game = machine_cores.primary(system), folder.options(own) or {}

    def goes(name):
        found = folder.options(name)
        return (found is not None and (found.get(machine_cores.option_name(system)) or first.id) != core.id
                and not differs(system, found, game))
    going = [name for name in names if goes(name)]
    if going and item is not None and machine_cores.refusal(core, system, item.path, item.variant):
        return list(names)
    return [name for name in names if name not in going]


def same_dump(rows, game, chosen=()) -> list[Path]:
    """The other exes of a game of the library in its own folder, by the library's `rows`; not those reconverted with it (`chosen`: keys)."""
    folder = os.path.dirname(game.key)
    return [Path(row.executable) for row in rows if (row.system, row.identity) == (game.system, game.identity)
            and row.key != game.key and row.key not in chosen and os.path.dirname(row.key) == folder]
