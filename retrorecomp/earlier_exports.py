"""Earlier exports of a game: the exes a conversion made of its parts before they were one game (Retro-Recomp's own code, MIT).

Until 1.15.7 the discs of a PlayStation game kept as separate files were converted one exe per disc (« Game.exe », « Game (2).exe »).
Since then they are one game, with its own identity and exe. A player who converts it again finds both in the games folder. The
machine names the identities of the parts as games of their own (its profile's optional `earlier_games(path, variant)`, in order); here:

- `identities` asks the machine once for a queue row (kept on the item);
- `found` lists the parts' exports still in the games folder, by their reports (report_folders.find_export);
- `replaceable` says whether the row's « Replace » can take disc 1's name: its exe is the converter's own (game_removal.plan); else
  the new game keeps its own name, as with « Keep both » (the default);
- `retire` removes what « Replace » takes over (disc 1's exe, its report folder and settings, never its saves), and `remove` does the
  same for the other parts when the player answers « Remove » after the conversion, both through game_removal.delete: to the Recycle
  Bin or trash, for good on a network or removable drive (`trash`: the « Remove » question says so first, as « Delete game » does, and
  the log says it for both). No size or setting of a Recycle Bin is read: a player who asks to remove gets it removed (Arthur,
  21 December 2026);
- `carry_saves` gives the new game, the first time it is delivered, the saves of its parts (the profile's optional
  `merge_earlier_saves`: psx_cards for the PlayStation). The parts' saves are only read: they stay where they are.

Interface module (stamp_inputs), like game_removal: it decides names and removals and puts nothing into a game.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace


@dataclass(frozen=True)
class Earlier:
    disc: int                   # its place in the game, from 1
    identity: str
    executable: Path
    report: Path | None = None
    trash: bool = True          # its drive has a Recycle Bin or trash (else « Remove » deletes it for good, and the question says so)

    def record(self) -> dict:
        """What a row's result carries (the window lists the names, op_remove_earlier acts on them again from here)."""
        return {'disc': self.disc, 'identity': self.identity, 'executable': str(self.executable),
                'report': str(self.report) if self.report else '', 'trash': self.trash}

    @classmethod
    def of(cls, record) -> 'Earlier | None':
        try:
            return cls(int(record['disc']), str(record['identity']), Path(record['executable']),
                       Path(record['report']) if record.get('report') else None, bool(record.get('trash', True)))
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
    from . import game_removal, report_folders
    out = []
    for disc, identity in enumerate(parts, 1):
        try:
            export = report_folders.find_export(output, identity)
        except OSError:
            continue
        if export is not None and report_folders.is_there(export.executable):
            executable = Path(export.executable)
            out.append(Earlier(disc, identity, executable, Path(export.report) if export.report else None,
                               game_removal.trash_available(executable)))
    return out


def _plan(earlier: Earlier, roots):
    from . import game_removal
    game = SimpleNamespace(executable=str(earlier.executable), identity=earlier.identity,
                           report=str(earlier.report) if earlier.report else '')
    return game_removal.plan(game, roots, leaving=())


def why_kept(earlier: Earlier, roots) -> str | None:
    """Why « Replace » may not take this export's name (English, for the log), or None: it is the converter's own. On a network or
    removable drive it is then deleted for good (the player asked for it to be replaced; the log says so)."""
    from . import game_removal
    try:
        _plan(earlier, roots)
    except game_removal.Refused as error:
        return f'not a converter\'s own export ({error})'
    return None


def replaceable(earlier: Earlier, roots) -> bool:
    return why_kept(earlier, roots) is None


def retire(earlier: Earlier, roots) -> str | None:
    """Its exe, report folder and settings removed (game_removal.delete, never its saves): None when they went, else why they
    stayed (English)."""
    from . import game_removal
    reason = why_kept(earlier, roots)
    if reason is not None:
        return reason
    try:
        game_removal.delete(_plan(earlier, roots), with_saves=False)
        return None
    except Exception as error:          # a file in use, a Recycle Bin that refused: kept
        return str(error) or type(error).__name__


@dataclass
class Removal:
    removed: list               # the exes (paths) removed: to the Recycle Bin or trash, or for good where their drive has none
    kept: list                  # those that stayed: in use, or not the converter's own
    final: list = field(default_factory=list)   # among `removed`, those deleted for good (a network or removable drive)
    reason: str = ''            # why the kept ones stayed (English, for the log)


def remove(parts, roots) -> Removal:
    """« Remove » after the conversion: the exports of `parts` (Earlier, of one or several games), each game through
    game_removal.delete, their saves kept. Where their drive has no Recycle Bin or trash the deletion is final: the window's question
    said so (Earlier.trash, the same warning as « Delete game »)."""
    from . import game_removal
    removed, kept, final, reasons = [], [], [], []
    for earlier in parts:
        try:
            plan = _plan(earlier, roots)
            game_removal.delete(plan, with_saves=False)
        except game_removal.Refused as error:
            kept.append(earlier.executable)
            reasons.append(f'{earlier.executable.name}: not a converter\'s own export ({error})')
        except Exception as error:      # a file in use, a Recycle Bin that refused: kept
            kept.append(earlier.executable)
            reasons.append(f'{earlier.executable.name}: {error or type(error).__name__}')
        else:
            removed.append(earlier.executable)
            if not plan.trash:
                final.append(earlier.executable)
    return Removal(removed, kept, final, '; '.join(reasons))


def carry_saves(system, folder: Path, title: str, identity: str, parts) -> list[str]:
    """The new game's saves made from its parts' (the profile's `merge_earlier_saves`), the first time only: the log's lines."""
    hook = getattr(system, 'merge_earlier_saves', None)
    if hook is None or not parts:
        return []
    try:
        return list(hook(Path(folder), title, identity, list(parts)) or [])
    except Exception as error:          # the game is delivered all the same; the parts' saves were only read
        return [f'the saves of the exes made per disc were not carried over ({type(error).__name__}); they stay in their own files']
