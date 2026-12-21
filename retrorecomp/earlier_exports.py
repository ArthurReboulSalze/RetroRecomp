"""Earlier exports of a game: the exes a conversion made of its parts before they were one game (Retro-Recomp's own code, MIT).

Until 1.15.7 the discs of a PlayStation game kept as separate files were converted one exe per disc (« Game.exe », « Game (2).exe »).
Since then they are one game, with its own identity and exe. A player who converts it again finds both in the games folder. The
machine names the identities of the parts as games of their own (its profile's optional `earlier_games(path, variant)`, in order); here:

- `identities` asks the machine once for a queue row (kept on the item);
- `found` lists the parts' exports still in the games folder, by their reports (report_folders.find_export);
- `replaceable` says whether the row's « Replace » can take disc 1's name: its exe is the converter's own (game_removal.plan) and can
  go to the Recycle Bin or trash; else the new game keeps its own name, as with « Keep both » (the default);
- `retire` sends what « Replace » takes over to the Recycle Bin (disc 1's exe, its report folder and settings, never its saves), and
  `remove` does the same for the other parts when the player answers « Remove » after the conversion. Where there is no Recycle Bin
  or trash, nothing is removed and the answer says so: a file is never deleted for good here (Arthur, 21 December 2026);
- `carry_saves` gives the new game, the first time it is delivered, the saves of its parts (the profile's optional
  `merge_earlier_saves`: psx_cards for the PlayStation). The parts' saves are only read: they stay where they are.

Interface module (stamp_inputs), like game_removal: it decides names and removals and puts nothing into a game.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace


@dataclass(frozen=True)
class Earlier:
    disc: int                   # its place in the game, from 1
    identity: str
    executable: Path
    report: Path | None = None

    def record(self) -> dict:
        """What a row's result carries (the window lists the names, op_remove_earlier acts on them again from here)."""
        return {'disc': self.disc, 'identity': self.identity, 'executable': str(self.executable),
                'report': str(self.report) if self.report else ''}

    @classmethod
    def of(cls, record) -> 'Earlier | None':
        try:
            return cls(int(record['disc']), str(record['identity']), Path(record['executable']),
                       Path(record['report']) if record.get('report') else None)
        except (KeyError, TypeError, ValueError):
            return None


def identities(system, item) -> tuple[str, ...]:
    """The identities of the parts of this row's game as games of their own, in order (empty: none, or a machine without the hook).
    Asked once per row: the answer is kept on the item (`earlier`)."""
    known = tuple(getattr(item, 'earlier', ()) or ())
    if known or getattr(item, 'earlier_asked', False):
        return known
    hook = getattr(system, 'earlier_games', None) if system is not None else None
    found = ()
    if hook is not None and getattr(item, 'sha256', '') and not getattr(item, 'error', ''):
        try:
            found = tuple(hook(Path(item.path), getattr(item, 'variant', '') or ''))
        except Exception:               # a part that cannot be read now: no earlier export is looked for
            found = ()
    item.earlier, item.earlier_asked = found, True
    return found


def found(output: Path, parts) -> list[Earlier]:
    """The exports of these parts still in the games folder `output`, in disc order."""
    from . import report_folders
    out = []
    for disc, identity in enumerate(parts, 1):
        try:
            export = report_folders.find_export(output, identity)
        except OSError:
            continue
        if export is not None and report_folders.is_there(export.executable):
            out.append(Earlier(disc, identity, Path(export.executable), Path(export.report) if export.report else None))
    return out


def _plan(earlier: Earlier, roots):
    from . import game_removal
    game = SimpleNamespace(executable=str(earlier.executable), identity=earlier.identity,
                           report=str(earlier.report) if earlier.report else '')
    return game_removal.plan(game, roots, leaving=())


def why_kept(earlier: Earlier, roots) -> str | None:
    """Why « Replace » may not take this export's name (English, for the log), or None: it is the converter's own and its files can
    really go to the Recycle Bin or trash (game_removal.plan: a bin too small for them, or set to delete at once, refuses)."""
    from . import game_removal
    try:
        plan = _plan(earlier, roots)
    except game_removal.Refused as error:
        return f'not a converter\'s own export ({error})'
    if plan.refusal:
        return plan.refusal
    return None if plan.trash else 'no Recycle Bin on its drive'


def replaceable(earlier: Earlier, roots) -> bool:
    return why_kept(earlier, roots) is None


def retire(earlier: Earlier, roots) -> str | None:
    """Its exe, report folder and settings to the Recycle Bin or trash (never its saves): None when they went, else why they stayed
    (English; nothing was deleted for good)."""
    from . import game_removal
    reason = why_kept(earlier, roots)
    if reason is not None:
        return reason
    try:
        game_removal.to_trash(_plan(earlier, roots).files)
        return None
    except (game_removal.Refused, OSError, RuntimeError, ValueError) as error:
        return str(error) or type(error).__name__
    except Exception as error:          # a Recycle Bin that refused (a file in use): kept
        return str(error) or type(error).__name__


@dataclass
class Removal:
    removed: list               # the exes (paths) that went to the Recycle Bin or trash
    kept: list                  # those that stayed: in use, not the converter's own, or no Recycle Bin for them
    no_trash: bool = False      # the Recycle Bin or trash would not really take them: nothing was removed
    reason: str = ''            # why they stayed (English, for the log)


def remove(parts, roots) -> Removal:
    """« Remove » after the conversion: the exports of `parts` (Earlier, of one or several games) to the Recycle Bin or trash in one removal (their files
    counted together, game_removal.delete_selection), their saves kept. When the bin would not really take all of them, nothing is
    removed (no_trash, with the reason)."""
    from . import game_removal
    plans, kept, reasons = [], [], []
    for earlier in parts:
        try:
            plans.append((earlier, _plan(earlier, roots)))
        except game_removal.Refused as error:
            kept.append(earlier.executable)
            reasons.append(f'{earlier.executable.name}: not a converter\'s own export ({error})')
    refusal = (next((plan.refusal for _, plan in plans if plan.refusal), None)
               or ('no Recycle Bin on their drive' if any(not plan.trash for _, plan in plans) else None)
               or (game_removal.selection_refusal([plan for _, plan in plans]) if plans else None))
    if refusal:
        return Removal([], [earlier.executable for earlier, _ in plans] + kept, no_trash=True,
                       reason='; '.join([refusal, *reasons]))
    failed = {id(plan): error for plan, error in game_removal.delete_selection([plan for _, plan in plans], with_saves=False)}
    removed = [earlier.executable for earlier, plan in plans if id(plan) not in failed]
    kept += [earlier.executable for earlier, plan in plans if id(plan) in failed]
    reasons += [f'{earlier.executable.name}: {failed[id(plan)]}' for earlier, plan in plans if id(plan) in failed]
    return Removal(removed, kept, reason='; '.join(reasons))


def carry_saves(system, folder: Path, title: str, identity: str, parts) -> list[str]:
    """The new game's saves made from its parts' (the profile's `merge_earlier_saves`), the first time only: the log's lines."""
    hook = getattr(system, 'merge_earlier_saves', None)
    if hook is None or not parts:
        return []
    try:
        return list(hook(Path(folder), title, identity, list(parts)) or [])
    except Exception as error:          # the game is delivered all the same; the parts' saves were only read
        return [f'the saves of the exes made per disc were not carried over ({type(error).__name__}); they stay in their own files']
