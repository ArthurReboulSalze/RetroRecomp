"""The choice between the player's own BIOS and a free one that comes with Retro-Recomp, for the machines that offer it (`CHOICES`).

An interface module, in no stamp: it only says which archive a conversion is given. The archive's identity is in the game's request:
changing the setting marks no game « to reconvert », and a game that is converted again takes the BIOS chosen. The setting's values: `free`, the free BIOS; `own`, the player's.
No answer saved: the free one, also when the player has a BIOS set (its field, or our BIOS folder; Arthur, 27 December 2026). A game
already made with the player's own BIOS is never made again with the free one without their agreement: it takes the BIOS set (`kept`);
with none set it is left as it is (`waits`), and the command line says how to choose. The window asks once, before such a game is made
again (ui_bridge_bios.py); the command line never asks. The free one chosen, a game made with theirs that is up to date with it stays
(`STAYS`), unless the player picked it (batch.BatchItem.picked) or forces it.
Original work: MIT."""
from __future__ import annotations

from dataclasses import dataclass
import importlib
from pathlib import Path
import threading

OWN = 'own'
SCORES = 'own_bios_scores'      # the report's record of what became of the scores made with the player's own BIOS
UNASKED = 'bios_unasked'        # a run's option (`Unasked`): the machines given the free BIOS with no answer; no conversion sees it


STAYS = 'bios_stays'            # another: {machine whose player chose the free BIOS: their own archive}, for the games that are up to date with it


class Unasked(dict):
    """{machine: the player's own archive, '' = none set}. One object for the whole run, shared by the options of all its games: it
    remembers what the run has said."""

    def __init__(self, *values):
        super().__init__(*values)
        self.told, self.lock = set(), threading.Lock()

    def free_for_new(self, system: str) -> str:
        """The log's line, always English, for a game never made: the free BIOS is used although one of the player's is set. Once per run."""
        with self.lock:
            if not self.get(system) or system in self.told:
                return ''
            self.told.add(system)
        from .systems import get_profile
        return (f'{get_profile(system).name}: new games are made with {CHOICES[system].source().LABEL}; to use your own BIOS, '
                'choose it in Options.')


@dataclass(frozen=True)
class Choice:
    option: str         # the setting's name in the preferences
    path: str           # the firmware option it goes with: the player's own archive
    module: str         # OFFERED, FAMILY, LABEL and `archive()` of the free BIOS
    check: str          # `module:function`, the machine's check of an archive
    saves: str = ''     # its `take_over`: the scores made with the player's BIOS, for the game made with the free one ('' = nothing to do)
    unnamed_own: bool = False   # its reports name a BIOS only since the free one is there: one with none is of a game made with the player's

    @property
    def free(self) -> str:
        return self.source().FAMILY

    def source(self):
        return importlib.import_module('.' + self.module, __package__)

    def validate(self, path: Path) -> dict:
        """The report's `bios` record of an archive."""
        module, _, name = self.check.partition(':')
        return getattr(importlib.import_module('.' + module, __package__), name)(path)

    def offered(self) -> bool:
        return self.source().archive() is not None

    def values(self) -> tuple:
        return self.free, OWN


CHOICES = {'ng': Choice('ng_firmware', 'ng_bios', 'neogeo_neofree', 'neogeo:validate_bios', 'neogeo_takeover'),
           # its save file is the cartridge's, whatever the BIOS: nothing to take over
           'gba': Choice('gba_firmware', 'gba_bios', 'gba_emibios', 'gba_bios:validate', unnamed_own=True)}


def of(system: str) -> Choice | None:
    """The machine's choice, None when it has none or when its free BIOS is not in this version."""
    choice = CHOICES.get(system)
    return choice if choice is not None and choice.offered() else None


def answer(choice: Choice, saved: dict) -> str | None:
    value = saved.get(choice.option)
    return value if value in choice.values() else None


def used(choice: Choice, saved: dict) -> str:
    """The value the conversion of a game never made takes: the answer, else the free one."""
    return answer(choice, saved) or choice.free


def apply(options: dict, saved: dict, given=()) -> dict:
    """`options` of a run with each choice made: the free BIOS's archive in the firmware's place. `options` had their empty firmware
    fields filled already (`bios_tree.fill_options`). `given`: the firmware options named on the command line, which win."""
    for system in CHOICES:
        choice = of(system)
        if choice is None:
            continue
        if choice.path in given:            # `--ng-bios neofree`, `--gba-bios emibios` name the free one; a file of that name wins
            named = Path(str(options.get(choice.path) or '.'))
            if named.name.casefold() == choice.free and not named.is_file():
                options = {**options, choice.path: str(choice.source().archive())}
            continue
        own = str(options.get(choice.path) or '').strip()
        if used(choice, saved) == choice.free:
            options = {**options, choice.path: str(choice.source().archive())}
            if answer(choice, saved) is None:
                options[UNASKED] = Unasked({**options.get(UNASKED, {}), system: own})
            elif own:
                options[STAYS] = {**options.get(STAYS, {}), system: own}
    return options


def saved_change(choice: Choice, saved: dict, shown) -> dict:
    """What an Options save writes: the value shown when the player changed it, nothing when it is the one that was in use, so that
    saving another option is no answer."""
    return {choice.option: shown} if shown in choice.values() and shown != used(choice, saved) else {}


def present(executables) -> list:
    return [path for path in executables if path and Path(path).is_file()]


def made_with_own(system: str, report: dict | None, executables=()) -> bool:
    """Whether a game was made with the player's own BIOS: what its report says, also when its exe is gone (its scores may be there
    still), else the first of its `executables` that is there (`of_export`). A game that is there and whose BIOS cannot be told counts as
    made with theirs: one made with the free BIOS always says so."""
    said = of_report(system, report or {})
    if said is None:
        there = next(iter(present(executables)), None)
        if there is None:
            return False                    # never made
        said = of_export(system, there)
    return said != CHOICES[system].free


def unagreed(system: str, options: dict, unasked: dict, report: dict | None, executables=()) -> bool:
    """Whether a game `made_with_own` is given the free one with no answer."""
    choice = of(system) if system in unasked else None
    if choice is None or options.get(choice.path) != str(choice.source().archive()):
        return False
    return made_with_own(system, report, executables)


def kept(system: str, options: dict, unasked: dict, report: dict | None, executables=()) -> dict:
    """`options` for the game of `report`: where it is `unagreed`, with the player's own BIOS when one is set."""
    own = unasked.get(system)
    return {**options, CHOICES[system].path: own} if own and unagreed(system, options, unasked, report, executables) else options


def waits(system: str, options: dict, unasked: dict, report: dict | None, executables=()) -> bool:
    """Whether a run must leave the game of `report` as it is: `unagreed`, and no BIOS of the player is set to make it with. One whose
    exe is gone is then a new game: there is nothing to leave, and the library shows no row to ask about."""
    return not unasked.get(system) and bool(present(executables)) and unagreed(system, options, unasked, report, executables)


def unread(system: str, own: str) -> str:
    """Why the player's own archive cannot be read now (a disk that is off, a file that moved), '' when it can."""
    from .paths import selected_bios_path
    try:
        CHOICES[system].validate(selected_bios_path(own))
        return ''
    except (OSError, ValueError, TypeError) as exc:
        return str(exc) or type(exc).__name__


def needed(system: str) -> str:
    """The text (i18n) said of a game left by `waits`: how to choose."""
    return CHOICES[system].option + '_needed'


def stays_line(system: str, title: str) -> str:
    """The log's line, always English, for a game left as it is by `STAYS`."""
    return (f'{title}: up to date with your own BIOS; to switch it to {CHOICES[system].source().LABEL}, Reconvert it in Compiled Games '
            '(--force).')


def unread_line(system: str, title: str, why: str) -> str:
    """The log's line, always English, for a game left as it is because `unread` says why."""
    return (f'{title}: left as it is: it was made with your own BIOS, which cannot be read now ({why}). To switch it to '
            f'{CHOICES[system].source().LABEL}, Reconvert it in Compiled Games (--force).')


def own_of_export(game, options: dict) -> dict:
    """`options` for one game made again from Compiled Games: where it is `unagreed`, the field is the player's own BIOS, or empty when
    none is set; empty, or naming a file that is gone, the game's own firmware is taken back from its export (firmware_back.complete)."""
    from .compiled_games import read_json
    unasked = options.get(UNASKED, {})
    if game.system not in unasked:
        return options
    try:
        report = read_json(game.report) if game.report else None
    except (OSError, ValueError):
        report = None
    own = unagreed(game.system, options, unasked, report if isinstance(report, dict) else None, [game.executable])
    return {**options, CHOICES[game.system].path: unasked[game.system]} if own else options


def _saves(system: str):
    choice = CHOICES.get(system)
    return importlib.import_module('.' + choice.saves, __package__) if choice is not None and choice.saves else None


def delivered(system: str, folder: Path, executable: Path, report: dict, open_now=lambda: False, earlier: dict | None = None):
    """A game made by the converter is in `folder`: what became of its scores of the other BIOS (`card`, `scores`, `line`, `final`,
    `record()`), or None when there was nothing to take. `open_now()`: whether the game is being played, which leaves them for later.
    `earlier`: what the report said before; scores it left for later are lost once the game has a save of its own."""
    module = _saves(system)
    done = module.take_over(folder, executable, report, open_now, _tries(earlier)) if module else None
    if done is None and module and earlier and not earlier.get('final') and of_report(system, report) != OWN:
        return module.refused('the game has a save of its own now, or theirs is gone')
    return done


def _tries(earlier: dict | None) -> int:
    """The failed tries of a record that is not final: a game made again after a refusal starts anew."""
    count = earlier.get('tries') if earlier and not earlier.get('final') else 0
    return count if isinstance(count, int) else 0


def not_yet(system: str, why: str, earlier: dict | None = None):
    """`delivered` that could not be done now, and is tried again later; None for a machine that takes no scores over."""
    module = _saves(system)
    return module.waiting(why, _tries(earlier)) if module else None


def of_report(system: str, report: dict) -> str | None:
    """The value a made game stands for, from its report; None when the report does not say."""
    choice, bios = CHOICES.get(system), report.get('bios')
    if choice is None:
        return None
    if not isinstance(bios, dict) or not bios.get('sha256'):
        # a report rebuilt from an exe older than 1.11.0 may have no version
        return OWN if choice.unnamed_own and bios is None and (report.get('version') or report.get('rebuilt')) else None
    # a report rebuilt from the exe (compiled_games.rebuild_report) has the identity only
    return choice.free if bios.get('family') == choice.free or bios['sha256'] in choice.source().identities() else OWN


def game_report(game) -> dict:
    """The report of a compiled game (compiled_games.Game) of a machine with the choice; {} when it cannot be read."""
    from .compiled_games import read_json
    try:
        report = read_json(game.report) if game.system in CHOICES and game.report else None
    except (OSError, ValueError, TypeError):
        report = None
    return report if isinstance(report, dict) else {}


def of_game(game) -> str | None:
    """`of_report` of a compiled game, whose report is read; None when it cannot be."""
    return of_report(game.system, game_report(game))


def scores_wait(game) -> bool:
    """Whether its scores of the player's own BIOS were left for later: its next conversion tries again."""
    record = game_report(game).get(SCORES)
    return isinstance(record, dict) and not record.get('final')


def of_export(system: str, executable) -> str | None:
    """`of_report` from the exe itself: its identity record (1.11.0), else the BIOS it holds. None when neither says."""
    from .compiled_games import trailer_record
    choice, executable = CHOICES.get(system), Path(executable)
    if choice is None or not executable.is_file():
        return None
    said = of_report(system, trailer_record(executable) or {})
    if said:
        return said
    import tempfile
    from types import SimpleNamespace
    from .firmware_back import complete
    with tempfile.TemporaryDirectory(prefix='rr-bios-', ignore_cleanup_errors=True) as folder:
        found = complete(SimpleNamespace(system=system, executable=str(executable)), {choice.path: ''}, folder).options[choice.path]
        try:
            return of_report(system, {'bios': choice.validate(Path(found))}) if found else None
        except (OSError, ValueError):
            return None


def label(system: str, value: str, tr) -> str:
    choice = CHOICES[system]
    return choice.source().LABEL if value == choice.free else tr(f'{choice.option}_choice_{OWN}')
