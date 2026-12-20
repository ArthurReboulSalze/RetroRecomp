"""What a game the converter starts says, kept: its stderr and stdout in `datas/logs/games`, one file per launch; and what a
conversion said in the log panel, in `datas/logs/conversions`, one file per game converted (4 December 2026: a player saw
only « Error » and could not find the log).

A game started by Compiled Games, the Front-end or a multiplayer room writes its own lines (« [host] … », « [session] … »)
to a file here instead of nowhere, so a game that closes by itself leaves its reason (Mario Kart: Super Circuit's link
cable, 20 Nov 2026: « the link cable stopped: … dispatch entry is missing » was lost on both PCs). The folder stays small:
each file is cut to its last `KEEP_BYTES` once its game is over (or at the next launch), and only the `KEEP_FILES` most
recent are kept, in each folder. Nothing here is ever sent anywhere: the files stay on this PC (`doctor` reads them, with
personal data redacted, only into a bundle the player writes himself).
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

KEEP_BYTES = 64 * 1024
KEEP_FILES = 20
# The lines that say why a game stopped, looked for first among its own « [host] » / « [session] » lines.
REASON_WORDS = ('stopped', 'refused', 'error', 'missing', 'lost', 'failed', 'cannot', 'desync')
REASON = re.compile(r'\b(?:' + '|'.join(REASON_WORDS) + r')\b(?!\s*=)', re.IGNORECASE)


def logs_folder(root: Path | None = None) -> Path:
    """`datas/logs` of the converter (the room log and the games' folder live there)."""
    from . import paths
    return paths.data_directory(root) / 'logs'


_SWALLOWED: set = set()


def swallowed(where: str, error: BaseException, *expected) -> None:
    """One line on the converter's stderr (datas/logs/bridge.log from a windowed build, ui_bridge.quiet_stderr) for a failure that
    stops nothing on purpose and that nobody is told: the next reader knows it happened. Silent for what is normal there
    (offline, a file in use: OSError, and the kinds `expected`), and said once a run for each failure. Never raises."""
    if isinstance(error, (OSError, *expected)):
        return
    try:
        line = f'[{where}] {type(error).__name__}: {error}'
        if line not in _SWALLOWED and sys.stderr is not None:
            _SWALLOWED.add(line)
            print(line, file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass                        # a closed stderr


def unexpected(where: str, error: BaseException) -> None:
    """`swallowed` for a place where nothing is normal, OSError included."""
    swallowed(where, RuntimeError(f'{type(error).__name__}: {error}'))


def _safe(name: str) -> str:
    text = re.sub(r'[^A-Za-z0-9._ -]+', '_', name).strip(' ._')
    return text[:60] or 'game'


def cut(path: Path, keep: int = KEEP_BYTES) -> None:
    """Keeps the last `keep` bytes of a log, from a line start. A file a running game still holds is left as it is."""
    try:
        size = path.stat().st_size
        if size <= keep:
            return
        with open(path, 'rb') as stream:
            stream.seek(size - keep)
            tail = stream.read()
        start = tail.find(b'\n')
        tail = tail[start + 1:] if 0 <= start < len(tail) - 1 else tail
        path.write_bytes(b'[log] the start of this log was cut (only the last 64 KB are kept)\n' + tail)
    except OSError:
        pass


def tidy(folder: Path, room_for: int = 0) -> None:
    """Cuts every log to `KEEP_BYTES` and removes the oldest beyond `KEEP_FILES - room_for` (a new one is coming)."""
    try:
        logs = sorted(folder.glob('*.log'), key=lambda path: path.stat().st_mtime, reverse=True)
    except OSError:
        return
    keep = max(0, KEEP_FILES - room_for)
    for path in logs[keep:]:
        try:
            path.unlink()
        except OSError:
            pass                    # a game still writing it: removed at a later launch
    for path in logs[:keep]:
        cut(path)


def _new_log(folder: Path, name: str) -> Path | None:
    """A new `<name>-<date-time>.log` in `folder`, after the folder is tidied; None when it cannot be made."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    tidy(folder, room_for=1)
    stem = f'{_safe(name)}-{time.strftime("%Y%m%d-%H%M%S")}'
    path, number = folder / f'{stem}.log', 2
    while path.exists():
        path, number = folder / f'{stem}-{number}.log', number + 1
    return path


def new_game_log(executable, folder: Path | None = None) -> Path | None:
    """The file a game about to start writes its lines to (`<title>-<date-time>.log` in `datas/logs/games`), after the
    folder is tidied; None when the folder cannot be made (the game then starts without one, as before)."""
    return _new_log(Path(folder) if folder is not None else logs_folder() / 'games', Path(executable).stem)


def conversions_folder() -> Path:
    """`datas/logs/conversions`: one log a game converted, the newest `KEEP_FILES` kept, each cut to `KEEP_BYTES`."""
    return logs_folder() / 'conversions'


def write_conversion_log(title: str, lines, result: dict, language: str = 'en', trace: str | None = None,
                         folder: Path | None = None) -> Path | None:
    """Writes what the conversion of `title` said in the log panel (`lines`, in the player's language as the panel shows
    them), then its outcome and, for a failure, the Python trace, to `<title>-<date-time>.log`; returns the file, None when
    it cannot be written (the conversion is never stopped for it). A long log keeps its end, where a failure is."""
    from . import __version__
    from .i18n import log_text
    path = _new_log(Path(folder) if folder is not None else conversions_folder(), title)
    if path is None:
        return None
    message = str(result.get('message') or '').strip()
    text = [f'Retro-Recomp {__version__}: {title}', time.strftime('%Y-%m-%d %H:%M:%S'),
            f"ROM: {result.get('rom', '')}", f"System: {result.get('system', '')}", '']
    text += [log_text(str(line), language) for line in lines]
    text += ['', f"Result: {result.get('status', '')}" + (f': {log_text(message, language)}' if message else '')]
    if trace:
        text += ['', trace.rstrip()]
    try:
        path.write_text('\n'.join(text) + '\n', encoding='utf-8')
    except OSError:
        return None
    cut(path)
    return path


def latest_conversion_log(title: str, folder: Path | None = None) -> Path | None:
    """The newest conversion log of `title` (a game converted before this window opened), None when there is none."""
    folder = Path(folder) if folder is not None else conversions_folder()
    stem = _safe(title)
    try:
        found = [path for path in folder.glob('*.log') if re.fullmatch(re.escape(stem) + r'-\d{8}-\d{6}(?:-\d+)?', path.stem)]
        return max(found, key=lambda path: path.stat().st_mtime) if found else None
    except OSError:
        return None


def reason_line(path: Path | None) -> str:
    """The line of a game's log that best says why it stopped: the last « [host] » / « [session] » line with one of
    `REASON_WORDS`, else its last such line at all; '' when there is none (or no log)."""
    if path is None:
        return ''
    try:
        with open(path, 'rb') as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - KEEP_BYTES))
            text = stream.read().decode('utf-8', 'replace')
    except OSError:
        return ''
    own = [line.strip() for line in text.splitlines() if line.strip().startswith(('[host]', '[session]'))]
    # a word that says why, never a counter of the same name (« missing=326 » in the audio line)
    told = [line for line in own if REASON.search(line)]
    return (told or own or [''])[-1][:300]
