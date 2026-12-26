"""The choice between the player's own BIOS and a free one that comes with Retro-Recomp, for the machines that offer it (`CHOICES`).

An interface module, in no stamp: it only says which archive a conversion is given. The archive's identity is in the game's request:
changing the setting marks no game « to reconvert », and a game that is converted again takes the BIOS chosen. The setting's values: `free`, the free BIOS; `own`, the player's.
No answer saved: the player's BIOS when one is set (its field, or our BIOS folder), the free one otherwise (Arthur, 26 December 2026:
« pour les nouveaux seulement »). A player with a BIOS set is asked once (ui_bridge_bios.py); the command line never asks. With no
BIOS set and no answer, a game already made with the player's own BIOS is never made again with the free one (`waits`): the window asks,
the command line leaves the game and says how to choose. A game never made takes the free one.
Original work: MIT."""
from __future__ import annotations

from dataclasses import dataclass
import importlib
from pathlib import Path

OWN = 'own'
SCORES = 'own_bios_scores'      # the report's record of what became of the scores made with the player's own BIOS
UNASKED = 'bios_unasked'        # a run's option: the machines given the free BIOS by the rule, with no answer; no conversion sees it


@dataclass(frozen=True)
class Choice:
    option: str         # the setting's name in the preferences
    path: str           # the firmware option it goes with: the player's own archive
    module: str         # OFFERED, FAMILY, LABEL and `archive()` of the free BIOS
    check: str          # `module:function`, the machine's check of an archive
    saves: str = ''     # its `take_over`: the scores made with the player's BIOS, for the game made with the free one ('' = they start again)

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


CHOICES = {'ng': Choice('ng_firmware', 'ng_bios', 'neogeo_neofree', 'neogeo:validate_bios', 'neogeo_takeover')}


def of(system: str) -> Choice | None:
    """The machine's choice, None when it has none or when its free BIOS is not in this version."""
    choice = CHOICES.get(system)
    return choice if choice is not None and choice.offered() else None


def answer(choice: Choice, saved: dict) -> str | None:
    value = saved.get(choice.option)
    return value if value in choice.values() else None


def own_set(choice: Choice, saved: dict) -> bool:
    """Whether the player's own BIOS is set: its field, or our BIOS folder (bios_tree.fill_options)."""
    from .bios_tree import lookup
    return bool(str(saved.get(choice.path) or '').strip()) or choice.path in lookup([choice.path])


def used(choice: Choice, saved: dict) -> str:
    """The value a conversion takes: the answer, else the rule of the players who gave none."""
    return answer(choice, saved) or (OWN if own_set(choice, saved) else choice.free)


def apply(options: dict, saved: dict, given=()) -> dict:
    """`options` of a run with each choice made: the free BIOS's archive in the firmware's place. `options` had their empty firmware
    fields filled already (`bios_tree.fill_options`). `given`: the firmware options named on the command line, which win."""
    for system in CHOICES:
        choice = of(system)
        if choice is None:
            continue
        if choice.path in given:            # `--ng-bios neofree` names the free one; a file of that name wins
            named = Path(str(options.get(choice.path) or '.'))
            if named.name.casefold() == choice.free and not named.exists():
                options = {**options, choice.path: str(choice.source().archive())}
            continue
        own, answered = str(options.get(choice.path) or '').strip(), answer(choice, saved)
        if (answered or (OWN if own else choice.free)) == choice.free:
            options = {**options, choice.path: str(choice.source().archive())}
            if answered is None:
                options[UNASKED] = (*options.get(UNASKED, ()), system)
    return options


def saved_change(choice: Choice, saved: dict, shown) -> dict:
    """What an Options save writes: the value shown when the player changed it, nothing when it is the one that was in use, so that
    saving another option is no answer."""
    return {choice.option: shown} if shown in choice.values() and shown != used(choice, saved) else {}


def waits(system: str, options: dict, unasked, report: dict | None, executables=()) -> bool:
    """Whether a run must leave the game of `report` as it is: made with the player's own BIOS, and given the free one with no answer.
    `executables`: its exes, read when the report is missing or does not say (`of_export`)."""
    choice = of(system) if system in unasked else None
    if choice is None or options.get(choice.path) != str(choice.source().archive()):
        return False
    return (of_report(system, report or {}) or next(filter(None, (of_export(system, path) for path in executables)), None)) == OWN


def needed(system: str) -> str:
    """The text (i18n) said of a game left by `waits`: how to choose."""
    return CHOICES[system].option + '_needed'


def own_of_export(game, options: dict) -> dict:
    """`options` for one game made again from Compiled Games: where `waits` would leave it, the field is emptied, so that the game's own
    firmware is taken back from its export (firmware_back.complete)."""
    from .compiled_games import read_json
    if game.system not in options.get(UNASKED, ()):
        return options
    try:
        report = read_json(game.report) if game.report else None
    except (OSError, ValueError):
        report = None
    left = waits(game.system, options, options[UNASKED], report if isinstance(report, dict) else None, [game.executable])
    return {**options, CHOICES[game.system].path: ''} if left else options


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
    if choice is None or not isinstance(bios, dict) or not bios.get('sha256'):
        return None
    # a report rebuilt from the exe (compiled_games.rebuild_report) has the identity only
    return choice.free if bios.get('family') == choice.free or bios['sha256'] in choice.source().identities() else OWN


def _report_of(game) -> dict:
    """The report of a compiled game (compiled_games.Game) of a machine with the choice; {} when it cannot be read."""
    from .compiled_games import read_json
    try:
        report = read_json(game.report) if game.system in CHOICES and game.report else None
    except (OSError, ValueError, TypeError):
        report = None
    return report if isinstance(report, dict) else {}


def of_game(game) -> str | None:
    """`of_report` of a compiled game, whose report is read; None when it cannot be."""
    return of_report(game.system, _report_of(game))


def scores_wait(game) -> bool:
    """Whether its scores of the player's own BIOS were left for later: its next conversion tries again."""
    record = _report_of(game).get(SCORES)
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
