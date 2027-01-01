"""The lobby's game check: does this PC hold the game the host chose, and the same version of it?

The host's side turns the report of its own compiled game into a `control.Game` (`game_from_report`); each guest turns the
reports of ITS OWN compiled games of the same machine and dump into the same shape and compares (`compare`). Both read the
converter's own inventory (`compiled_games.Inventory`, the `compiled-games.json` of the data folder, or a scratch one in tests)
and the conversion reports it names (`report_folders.read_report`); nothing is converted, nothing is written, nothing is
executed, and no path, file name or command line ever goes on the wire: the answer carries a status, reason bits and a
converter version, and the guest's converter keeps the executable it found for the launch.

What is compared (`control.Game`):

* always: the machine, the dump's SHA-256 (how a guest finds its candidates), the engine content part of the simulation
  identity, the run-changing options, the firmware identity the report names, and the simulation identity's schema number;
* the converter version of the export, unless the engine and the generated sources are both equal (`compare`);
* the generated sources (which hold what the player's own learned paths made the converter write) only in MODE_FULL. A machine
  is MODE_PORTABLE when its mixed-build gate passed: two exports of one dump with different learned paths computed the same
  frames from power-on and across a quick state (profile `netplay_portable`). Anywhere else the full simulation identity is compared
  and the reconversion with the host's paths (`netplay_recipe`) is the fallback, which stays dormant: the check only says
  "reconvert" and which part differs.

A guest never trusts the host's claim about the mode: it compares in the stricter of the two (its own table, and the host's
mode), so a host that calls a machine portable when this converter does not, or that sends no sources, gets "other version".

Answers: `CHECK_SAME` ("same game"), `CHECK_OTHER` ("same game, other version (reconvert: ...)", with the reason bits of
`REASONS`) and `CHECK_MISSING` ("not found (needs <title>, SHA-256 ...)"); `CHECK_FAILED` is the guest's way of saying it could
not look at all.

A player who copied only the executable to this PC: the collection finds it by the dump's marker it carries and recreates a
minimal report beside it, marked `rebuilt`, with what the executable says. An executable of 1.11.0 says only the dump's SHA-256
(and, on most machines, its converter version in its menu label): the converter version, the simulation identity (engine, run
options, generated sources), the firmware, the gun modes and the seats are the original report's. So a rebuilt report with no
simulation identity is never taken for the same game: `CHECK_REBUILT` tells the player to copy the original
`datas/reports/<game>` folder or to reconvert. A rebuilt report that holds a whole identity (an executable that embeds one) is
compared like any other. `CHECK_NO_REPORT` is the executable whose report is not there at all (the collection could not
recreate it, a read-only folder for one): the player is told to copy that folder. A readable original report always decides. The English lines (`CheckAnswer.text`) are for logs and tests: the window words each answer from its fields.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import re

from . import control, gun_modes, seat_map
from ..machine_cores import no_session
from .control import CHECK_FAILED, CHECK_MISSING, CHECK_NO_REPORT, CHECK_OTHER, CHECK_REBUILT, CHECK_SAME, MODE_FULL, MODE_PORTABLE

# The per-machine facts live in the machine profiles (`SystemProfile.netplay_*`, moved there on 17 Nov 2026; the multiplayer
# release moves every game stamp anyway):
# * `netplay_portable`: the MIXED-BUILD GATE passed: two exports of one dump that differ only by their learned paths compute the
#   same frames, so the lobby compares them without the learned paths and nobody recompiles. Evidence:
#   .build/multiplayer/MIXED_BUILD_GATE.md (NES: Battletoads-Double Dragon; Mega Drive: Sonic The Hedgehog 2; Master System:
#   Gauntlet, from power-on). The Game Gear shares the Master System's engine but was not run: it is compared in full.
# * `netplay_seats`: the players a room seats in one controller per player; a machine with 1 is refused there, and the handhelds
#   (`netplay_shared_only`) play in input sharing, whose seats all drive the same controls (up to four). The CPS boards say 4,
#   the most a board has (`netplay_seats_ceiling`): the number of THIS game is what its HELLO reports and, when the conversion
#   report says it (`players_in_report`), what the report says. `scummvm` has 1 and is not a handheld.
# * `netplay_session`: the export answers a session (its kit adapter gives a digest): only those games are offered.


def _profile(machine):
    from ..systems import find_profile
    return find_profile(machine) if isinstance(machine, str) else None


def portable(machine) -> bool:
    """Its mixed-build gate passed (profile `netplay_portable`)."""
    profile = _profile(machine)
    return bool(profile is not None and profile.netplay_portable)


def machine_seats(machine) -> int:
    """The players a room seats for that machine (profile `netplay_seats`; 1 for an unknown machine)."""
    profile = _profile(machine)
    return max(1, min(control.MAX_SEATS, profile.netplay_seats)) if profile is not None else 1


def session_capable(machine) -> bool:
    """Its exports answer a session (profile `netplay_session`: the host kit's adapter gives a digest)."""
    profile = _profile(machine)
    return bool(profile is not None and profile.netplay_session)


def seats_ceiling(machine) -> bool:
    profile = _profile(machine)
    return bool(profile is not None and profile.netplay_seats_ceiling)

R_CONVERTER, R_ENGINE, R_OPTIONS, R_SOURCES, R_FIRMWARE, R_SCHEMA, R_NO_IDENTITY = 1, 2, 4, 8, 16, 32, 64
REASONS = {R_CONVERTER: 'converter version', R_ENGINE: 'engine', R_OPTIONS: 'options', R_SOURCES: 'learned paths',
           R_FIRMWARE: 'firmware', R_SCHEMA: 'identity rules', R_NO_IDENTITY: 'no simulation identity'}
# Where a report names the firmware it was converted with: top-level keys holding a record with a `sha256` (Neo Geo and
# PlayStation write `bios`). A machine whose report names none has its firmware, if any, inside the generated sources.
from ..export_identity import FIRMWARE_KEYS      # noqa: E402  the one list, also what the identity trailer carries
ZERO = bytes(32)
_HEX = re.compile(r'[0-9a-f]{64}')


_PLAYERS_OF_BOARD = re.compile(r'players 1 to ([1-4])(?!\d)')


def players_in_report(raw: dict) -> int | None:
    """The players a CPS board's game offers controls for, as its conversion report says (`qualification_scope.controls`, "players
    1 to N", written from the catalogue's input table), or None when the report does not say. Only for the machines whose table
    value is a ceiling and not a number (profile `netplay_seats_ceiling`); the game's own HELLO has the last word."""
    system = raw.get('system') if isinstance(raw, dict) else None
    scope = raw.get('qualification_scope') if isinstance(raw, dict) else None
    controls = scope.get('controls') if isinstance(scope, dict) else None
    if not isinstance(system, dict) or not seats_ceiling(system.get('id')):
        return None
    found = _PLAYERS_OF_BOARD.search(controls) if isinstance(controls, str) else None
    if found:
        return max(2, int(found.group(1)))
    # The NES says its number as the report's `input_players` (2, or 4 for a game that reads the Four Score).
    players = raw.get('input_players')
    return players if system.get('id') == 'nes' and type(players) is int and 2 <= players <= 4 else None


def reason_names(bits: int) -> list[str]:
    return [name for bit, name in REASONS.items() if bits & bit]


def parse_version(text) -> tuple | None:
    """'1.7.9' as (1, 7, 9); a text that is not three numbers (a development build) is None: it is compared as unknown."""
    from ..updater import parse_version as shared      # the one parser (a leading 'v' is not a version here)
    return shared(text) if isinstance(text, str) and not text.strip().startswith('v') else None


def mode_for(machine: str) -> int:
    return MODE_PORTABLE if portable(machine) else MODE_FULL


def _digest(value) -> bytes | None:
    return bytes.fromhex(value) if isinstance(value, str) and _HEX.fullmatch(value) else None


def firmware_digest(raw: dict) -> bytes:
    """One digest of the firmware identities a report names (`FIRMWARE_KEYS`), or 32 zero bytes when it names none."""
    found = {}
    for key in FIRMWARE_KEYS:
        value = raw.get(key)
        if isinstance(value, dict) and _digest(value.get('sha256')) is not None:
            found[key] = value['sha256']
    if not found:
        return ZERO
    return hashlib.sha256(json.dumps(found, sort_keys=True, separators=(',', ':')).encode('ascii')).digest()


def options_digest(options) -> bytes | None:
    if not isinstance(options, dict):
        return None
    try:
        text = json.dumps(options, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(b'lobby-options\0' + text.encode('ascii')).digest()


def run_options_text(options) -> str:
    """A record's run options as the room carries them in clear (lobby 8): ASCII JSON with sorted keys, '' when they are not a
    record or do not fit control.MAX_RUN_OPTIONS."""
    if not isinstance(options, dict):
        return ''
    try:
        text = json.dumps(options, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    except (TypeError, ValueError):
        return ''
    return text if len(text) <= control.MAX_RUN_OPTIONS else ''


def option_differences(host: str, mine: str) -> list:
    """[(name, value here, value on the host's)] of the run options that differ, in name order; [] when either side said none
    (a converter before lobby 8, or options too long to travel)."""
    try:
        theirs, ours = json.loads(host) if host else None, json.loads(mine) if mine else None
    except ValueError:
        return []
    if not isinstance(theirs, dict) or not isinstance(ours, dict):
        return []
    return [(name, ours.get(name), theirs.get(name)) for name in sorted(set(theirs) | set(ours))
            if ours.get(name) != theirs.get(name)]


def cores_named(option: str, here, there) -> tuple | None:
    """The two sides of a « Core » option as the player reads them (machine_cores.short_name; no value: the machine's primary core), or None for
    another option."""
    from .. import machine_cores
    system = next((system for system in machine_cores.CORES if machine_cores.option_name(system) == option), None)
    if system is None:
        return None
    names = {core.id: machine_cores.short_name(core) for core in machine_cores.cores(system)}
    first = machine_cores.short_name(machine_cores.primary(system))
    return tuple(first if value in (None, '') else names.get(value, value) for value in (here, there))


def clean_title(title, machine: str) -> str:
    from .lobby import clean_chat
    line = clean_chat(title if isinstance(title, str) else '', 64)
    while len(line.encode('utf-8')) > control.MAX_TITLE_BYTES:
        line = line[:-1].rstrip()
    return line or machine


def rebuilt(raw) -> bool:
    """The report was rebuilt by the collection from an executable that had lost it (its `rebuilt` key), not written by a
    conversion."""
    return isinstance(raw, dict) and bool(raw.get('rebuilt'))


@dataclass(frozen=True)
class Stale:
    """An export listed for the host's pick that this version cannot compare yet (an identity of an earlier version, or
    none): picking it offers to reconvert it."""
    machine: str
    title: str
    reason: str = ''
    stale = True

    @property
    def seats_max(self) -> int:
        return machine_seats(self.machine)


@dataclass(frozen=True)
class Candidate:
    """What one report says about its game: the comparable `game`, or None with `reason` (a sentence for a log)."""
    game: control.Game | None
    reason: str = ''
    version: tuple = (0, 0, 0)
    rebuilt: bool = False           # the report was rebuilt from the executable (`rebuilt`), not written by its conversion
    other_core: control.Game | None = None      # the game as compared, for one whose core plays no match: never picked nor « the same », it names the core that differs


def _no_match_core(raw) -> bool:
    """The game plays no match for its core alone (machine_cores.Core.no_match): made with another, it would."""
    from ..machine_cores import core_of_report
    core = core_of_report(raw['system']['id'], raw)
    return core is not None and bool(core.no_match)


def game_from_report(raw, title: str = '', *, seats_max: int | None = None, game_options: str = '', matched: bool = False) -> Candidate:
    """The comparable game of one conversion report (the JSON a conversion wrote, already read). Never raises on a report that
    lacks something: it answers `Candidate(None, why)`, and a report that lacks the identity is one to reconvert. `matched`: whether the game plays a
    match is not asked."""
    from .. import simulation_identity
    if not isinstance(raw, dict):
        return Candidate(None, 'the report is not a record')
    system = raw.get('system')
    machine = system.get('id') if isinstance(system, dict) else None
    version = parse_version(raw.get('version'))
    if not isinstance(machine, str) or not control._MACHINE.fullmatch(machine):
        return Candidate(None, 'the report names no machine')
    if version is None:
        return Candidate(None, 'the report does not name the converter version of the export')
    if not matched and no_session(raw):
        compared = game_from_report(raw, title, seats_max=seats_max, game_options=game_options, matched=True).game if _no_match_core(raw) else None
        return Candidate(None, no_session(raw), version, other_core=compared)
    record = raw.get('simulation_identity')
    if not isinstance(record, dict) or record.get('schema') != simulation_identity.SCHEMA:
        return Candidate(None, 'the export carries no simulation identity (reconvert it with this version)', version)
    rom_record, rom = raw.get('rom'), _digest(record.get('rom'))
    engine = record.get('engine')
    engine = _digest(engine.get('sha256')) if isinstance(engine, dict) else None
    options = options_digest(record.get('options'))
    if rom is None or engine is None or options is None or not isinstance(rom_record, dict) or rom_record.get('sha256') != rom.hex():
        return Candidate(None, record.get('reason') or 'the simulation identity is incomplete', version)
    sources = record.get('sources')
    sources = _digest(sources.get('sha256')) if isinstance(sources, dict) else None
    mode = mode_for(machine)
    if mode == MODE_FULL and (sources is None or not isinstance(record.get('identity'), str)):
        return Candidate(None, record.get('reason') or 'the export has no identity of its generated sources', version)
    seats = min(control.MAX_SEATS, (players_in_report(raw) or machine_seats(machine)) if seats_max is None else seats_max)
    return Candidate(control.Game(mode, simulation_identity.SCHEMA, seats, machine, version, rom, engine, options, sources or ZERO,
                                  firmware_digest(raw), clean_title(title or raw.get('title'), machine), game_options,
                                  gun_modes.of_report(raw, machine), gun_modes.gun_on_port2(raw),
                                  run_options_text(record.get('options'))), '', version)


def compare(host: control.Game, mine: control.Game) -> int:
    """The reason bits that make `mine` another version of the host's game (0: the same game). Machine and dump are what
    found `mine`, so they are not compared here."""
    reasons = 0
    # Two converter versions play together when the whole identity is equal, the generated sources included on every machine: the
    # engine digest holds the native files, not the generators, so a generator that changed shows in the sources only. Where the
    # sources differ, learned paths and a changed generator cannot be told apart: the version counts (review of 20 December, N8).
    same_build = host.engine == mine.engine and host.sources == mine.sources != ZERO
    for bit, same in ((R_SCHEMA, host.schema == mine.schema), (R_CONVERTER, host.converter == mine.converter or same_build),
                      (R_ENGINE, host.engine == mine.engine), (R_OPTIONS, host.options == mine.options),
                      (R_FIRMWARE, host.firmware == mine.firmware)):
        if not same:
            reasons |= bit
    if (host.mode == MODE_FULL or mine.mode == MODE_FULL) and host.sources != mine.sources:
        reasons |= R_SOURCES
    return reasons


@dataclass(frozen=True)
class CheckAnswer:
    status: int
    reasons: int = 0
    version: tuple = (0, 0, 0)
    found: object = None            # the inventory entry (a `compiled_games.Game`) this PC would launch; never sent
    text: str = ''
    run_options: str = ''           # those of the export compared (lobby 8): the host names an option that differs
    entry: object = None            # the inventory entry compared, same or not (a « reconvert » acts on it); never sent


class LocalLibrary:
    """This PC's compiled games as the converter's inventory knows them. `inventory` is a `compiled_games.Inventory`: the real
    one in the product, a scratch one in tests (`Inventory(path)` reads only that path)."""

    def __init__(self, inventory):
        self.inventory = inventory

    def _read(self, entry) -> dict | None:
        from ..report_folders import read_report
        try:
            if not entry.report or not Path(entry.executable).is_file():
                return None
            return read_report(entry.report)
        except (OSError, ValueError, TypeError):
            return None

    @staticmethod
    def _of(entry, machine: str, rom: str) -> bool:
        # A row found by its executable's marker alone may not know its machine (''): the dump's SHA-256 then decides.
        return entry.identity == rom and entry.system in (machine, '')

    def candidates(self, machine: str, rom: str) -> list:
        """(inventory entry, Candidate) of every export of that dump on this machine whose executable and report are there."""
        found = []
        for entry in self.inventory.snapshot():
            if not self._of(entry, machine, rom):
                continue
            raw = self._read(entry)
            if raw is not None:
                candidate = game_from_report(raw, entry.title)
                if candidate.game is not None and candidate.game.machine != machine:
                    continue            # a row that did not know its machine: the report does, and it is another one
                found.append((entry, replace(candidate, rebuilt=True) if rebuilt(raw) else candidate))
        return sorted(found, key=lambda item: -item[0].modified)

    def unreported(self, machine: str, rom: str) -> list:
        """The inventory entries of that dump whose executable is there but whose conversion report is not (none named, or a
        file that is gone or cannot be read): what the player copied without its `datas/reports` folder."""
        found = []
        for entry in self.inventory.snapshot():
            try:
                present = bool(entry.executable) and Path(entry.executable).is_file()
            except (OSError, TypeError, ValueError):
                present = False
            if self._of(entry, machine, rom) and present and self._read(entry) is None:
                found.append(entry)
        return found

    def discs_apart(self, game: control.Game) -> bool:
        """This PC holds the host's game with its discs grouped otherwise (since 1.20.0 the separate disc files of a game are one game,
        before they were one exe per disc): « other version », by its identity rules, instead of « not found ». Either an export here
        of all the discs names the host's as one of them (its report's `rom.disc_games`), or the host's is the game of all the discs
        and an export here of the same machine and title was made of one numbered disc (the identity of a game of several discs
        cannot be found from one disc's: the title then decides). Nothing to reconvert is offered: the host's grouping differs.
        Only for a machine whose discs were exported one per disc before (its profile's `earlier_games`: the PlayStation); the other
        machines' numbered disks (« Disk 1 of 2 ») keep their « not found », and no report of theirs is read here."""
        from ..rom_sources import disk_tag
        profile = _profile(game.machine)
        if profile is None or getattr(profile, 'earlier_games', None) is None:
            return False
        rom, title = game.rom.hex(), game.title.casefold()
        for entry in self.inventory.snapshot():
            if entry.system != game.machine:
                continue
            raw = self._read(entry)
            record = raw.get('rom') if isinstance(raw, dict) else None
            if not isinstance(record, dict):
                continue
            listed = record.get('disc_games')
            if isinstance(listed, list) and rom in listed:
                return True
            name = record.get('name')
            if (isinstance(name, str) and str(entry.title).casefold() == title and not record.get('disc_games')
                    and disk_tag(name, disc=True) is not None):
                return True
        return False

    def check(self, game: control.Game) -> CheckAnswer:
        """The answer to the host's pick, from this PC's own exports of the same dump."""
        from .lobby import check_text
        found = self.candidates(game.machine, game.rom.hex())
        if not found:
            if self.discs_apart(game):
                return CheckAnswer(CHECK_OTHER, R_SCHEMA, text=check_text(game, CHECK_OTHER, R_SCHEMA))
            status = CHECK_NO_REPORT if self.unreported(game.machine, game.rom.hex()) else CHECK_MISSING
            return CheckAnswer(status, text=check_text(game, status))
        best, only_rebuilt = None, True
        for entry, candidate in found:
            if candidate.other_core is not None:
                # Made with a core that plays no match: never the same game, and the options that differ name the core the host's has.
                outcome = (compare(game, candidate.other_core) | R_OPTIONS, entry, candidate.version, candidate.other_core.run_options)
                only_rebuilt = False
            elif candidate.game is None:
                outcome = (R_NO_IDENTITY, entry, candidate.version, '')
                only_rebuilt &= candidate.rebuilt
            else:
                outcome = (compare(game, candidate.game), entry, candidate.version, candidate.game.run_options)
                only_rebuilt = False
            if best is None or bin(outcome[0]).count('1') < bin(best[0]).count('1'):
                best = outcome            # the first of equals is the newest export
            if outcome[0] == 0:
                break
        reasons, entry, version, run_options = best
        if reasons and only_rebuilt:          # nothing but reports rebuilt from executables that do not say what to compare
            return CheckAnswer(CHECK_REBUILT, 0, version, None, check_text(game, CHECK_REBUILT), entry=entry)
        status = CHECK_SAME if reasons == 0 else CHECK_OTHER
        text = check_text(game, status, reasons, version)
        for name, here, there in option_differences(game.run_options, run_options):
            if cores_named(name, here, there) is not None:
                text += '; its core is {}, the host\'s {}'.format(*cores_named(name, here, there))
        return CheckAnswer(status, reasons, version, entry, text, run_options, entry)

    def hostable(self) -> list:
        """(inventory entry, control.Game or Stale) of every export that could be picked as the host: a second player, and an
        identity of this version, or one of an earlier version (`Stale`: listed, to be reconverted when picked; Arthur, 7 Dec
        2026: after the identity's schema 3 the room offered only the one game converted that evening)."""
        games = []
        for entry in self.inventory.snapshot():
            raw = self._read(entry)
            candidate = game_from_report(raw, entry.title) if raw is not None else None
            if candidate is None or no_session(raw):
                continue
            if candidate.game is not None:
                if session_capable(candidate.game.machine) and (candidate.game.seats_max >= 2
                                                                or seat_map.forced(candidate.game.machine)):
                    games.append((entry, candidate.game))
                continue
            from .. import simulation_identity
            system = raw.get('system') if isinstance(raw, dict) else None
            machine = system.get('id') if isinstance(system, dict) else None
            record = raw.get('simulation_identity') if isinstance(raw, dict) else None
            older = not isinstance(record, dict) or record.get('schema') != simulation_identity.SCHEMA
            if (older and isinstance(machine, str) and session_capable(machine) and not rebuilt(raw)
                    and (machine_seats(machine) >= 2 or seat_map.forced(machine))):
                games.append((entry, Stale(machine, entry.title, candidate.reason)))
        return games

    def game_of(self, entry, game_options: str = '') -> Candidate:
        """The comparable game of one inventory entry (the host's pick), with the options the host pushes."""
        raw = self._read(entry)
        if raw is None:
            return Candidate(None, 'the report or the executable of this game cannot be read')
        return game_from_report(raw, entry.title, game_options=game_options)


def game_config(entry) -> dict:
    """What the worker needs to start an inventory entry's game: its executable and its folder (the window may add the
    environment and log files, as the converter's own launcher does)."""
    path = Path(entry.executable)
    return {'exe': str(path), 'cwd': str(path.parent)}
