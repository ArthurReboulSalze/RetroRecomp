"""The choice between the player's own BIOS and a free one that comes with Retro-Recomp, for the machines that offer it (`CHOICES`).

An interface module, in no stamp: it only says which archive a conversion is given. The archive's identity is in the game's request,
so changing the setting makes no game « to reconvert » by itself. The setting's values: `free`, the free BIOS; `own`, the player's.
No answer saved: the player's BIOS when one is set (its field, or our BIOS folder), the free one otherwise (Arthur, 26 December 2026:
« pour les nouveaux seulement »). A player with a BIOS set is asked once (ui_bridge_bios.py); the command line never asks.
Original work: MIT."""
from __future__ import annotations

from dataclasses import dataclass
import importlib
from pathlib import Path

OWN = 'own'


@dataclass(frozen=True)
class Choice:
    option: str         # the setting's name in the preferences
    path: str           # the firmware option it goes with: the player's own archive
    module: str         # OFFERED, FAMILY, LABEL and `archive()` of the free BIOS
    saves: str = ''     # its `take_over`: the scores made with the player's BIOS, for the game made with the free one ('' = they start again)

    @property
    def free(self) -> str:
        return self.source().FAMILY

    def source(self):
        return importlib.import_module('.' + self.module, __package__)

    def offered(self) -> bool:
        return self.source().archive() is not None

    def values(self) -> tuple:
        return self.free, OWN


CHOICES = {'ng': Choice('ng_firmware', 'ng_bios', 'neogeo_neofree', 'neogeo_takeover')}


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
        if choice is None or choice.path not in options or choice.path in given:
            continue
        own = str(options.get(choice.path) or '').strip()
        if (answer(choice, saved) or (OWN if own else choice.free)) == choice.free:
            options = {**options, choice.path: str(choice.source().archive())}
    return options


def saved_change(choice: Choice, saved: dict, shown) -> dict:
    """What an Options save writes: the value shown when the player changed it, nothing when it is the one that was in use, so that
    saving another option is no answer."""
    return {choice.option: shown} if shown in choice.values() and shown != used(choice, saved) else {}


def delivered(system: str, folder: Path, executable: Path, report: dict) -> tuple[bool, str] | None:
    """After a game made by the converter is in `folder`: its scores of the other BIOS are taken over. Whether they were and the line
    for the log, or None when there was nothing to take."""
    choice = CHOICES.get(system)
    if choice is None or not choice.saves:
        return None
    return importlib.import_module('.' + choice.saves, __package__).take_over(folder, executable, report)


def of_report(system: str, report: dict) -> str | None:
    """The value a made game stands for, from its report; None when the report does not say."""
    choice, bios = CHOICES.get(system), report.get('bios')
    if choice is None or not isinstance(bios, dict) or not bios.get('sha256'):
        return None
    return choice.free if bios.get('family') == choice.free else OWN


def of_game(game) -> str | None:
    """`of_report` of a compiled game (compiled_games.Game), whose report is read; None when it cannot be."""
    from .compiled_games import read_json
    if game.system not in CHOICES or not game.report:
        return None
    try:
        report = read_json(game.report)
    except (OSError, ValueError, TypeError):
        return None
    return of_report(game.system, report) if isinstance(report, dict) else None


def label(system: str, value: str, tr) -> str:
    choice = CHOICES[system]
    return choice.source().LABEL if value == choice.free else tr(f'{choice.option}_choice_{OWN}')
