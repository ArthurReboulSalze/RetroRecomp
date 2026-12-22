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
import threading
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
BRIDGE_LOG = 'bridge.log'
PER_PLACE = 5               # distinct lines one place may write in a run: an error at each frame or each file never fills the file
PER_RUN = 120               # distinct lines in a run, all places together
_PLACES: dict = {}
_LOCK = threading.RLock()
_BRIDGE_STATE = {'cut': False, 'lines': 0, 'full': False}
_SECRET = re.compile(r'(?i)\b(token|secret|password|passwd|authorization|api[_-]?key|code|key)\b(\s*[=:]\s*)[^\s,;\'")]+|\b(bearer)(\s+)[^\s,;\'")]+')
_BEARER = re.compile(r'(?i)(\bbearer\s+)[^\s,;\'")]+')
_EMAIL_ADDRESS = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
_LONG_TOKEN = re.compile(r'(?<![\w/\\.-])[A-Za-z0-9_-]{24,}(?![\w/\\.-])')


def bridge_log_path() -> Path:
    """`datas/logs/bridge.log`: where an error nobody was told about is kept, on Windows and Linux, from the source and from the exe."""
    return logs_folder() / BRIDGE_LOG


def redact(text: str) -> str:
    """A failure's words without what identifies the player or opens his account: e-mail addresses, tokens and codes after their
    name, long opaque strings, and the home folder."""
    text = _BEARER.sub(r'\1<secret>', _EMAIL_ADDRESS.sub('<email>', str(text)))
    text = _SECRET.sub(lambda found: f'{found.group(1) or found.group(3)}{found.group(2) or found.group(4)}<secret>', text)
    text = _LONG_TOKEN.sub('<secret>', text)
    try:
        home = str(Path.home())
        if len(home) > 3:
            text = text.replace(home, '~').replace(home.replace('\\', '/'), '~')
    except (RuntimeError, OSError):
        pass
    return text


def short_trace(error: BaseException | None, frames: int = 4) -> str:
    """The last `frames` places of an error's traceback, as `folder/file.py:line in function` (the place, not the player's folders)."""
    import traceback
    if error is None or error.__traceback__ is None:
        return ''
    from .paths import ROOT
    lines = []
    for frame in traceback.extract_tb(error.__traceback__)[-frames:]:
        name = frame.filename
        try:
            name = str(Path(name).resolve().relative_to(Path(ROOT).resolve())).replace('\\', '/')
        except (ValueError, OSError):
            name = Path(name).name
        lines.append(f'    {name}:{frame.lineno} in {frame.name}')
    return '\n'.join(lines)


def append_bridge_log(text: str) -> bool:
    """Adds `text` to `datas/logs/bridge.log`; the file is cut to its last `KEEP_BYTES` at the first write of a run (and again if a run
    makes it twice as large). False when it cannot be written: a failure's trace never stops anything."""
    try:
        path = bridge_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if not _BRIDGE_STATE['cut'] or (_BRIDGE_STATE['lines'] % 25 == 0 and path.exists() and path.stat().st_size > 2 * KEEP_BYTES):
            _BRIDGE_STATE['cut'] = True
            cut(path)
        _BRIDGE_STATE['lines'] += 1
        with open(path, 'a', encoding='utf-8', errors='replace') as stream:
            stream.write(text if text.endswith('\n') else text + '\n')
        return True
    except (OSError, ValueError):
        return False


def _echo(line: str) -> None:
    """The line on stderr when there is one (not twice: the bridge's own stderr may already be bridge.log)."""
    try:
        stream = sys.stderr
        if stream is None or getattr(stream, 'name', None) == str(bridge_log_path()):
            return
        print(line, file=stream, flush=True)
    except (OSError, ValueError, RuntimeError):
        pass                        # a closed stderr


def record_failure(where: str, error: BaseException) -> bool:
    """One failure nobody is told about: its line (`[where] Type: message`, redacted) and its short trace in bridge.log, the line
    also on stderr. Each distinct line once a run, a place at most `PER_PLACE` distinct lines, a run at most `PER_RUN`: a failure
    at each frame or each file leaves a few lines, then one that says the rest is not written. Returns whether it was written. Never raises."""
    try:
        with _LOCK:
            line = f'[{where}] {type(error).__name__}: {redact(error)}'
            if line in _SWALLOWED:
                return False
            if len(_SWALLOWED) >= PER_RUN:                  # the run's share is spent: the set stops growing too
                if not _BRIDGE_STATE['full']:
                    _BRIDGE_STATE['full'] = True
                    append_bridge_log('further failures are not written in this run')
                return False
            _SWALLOWED.add(line)
            count = _PLACES.get(where, 0) + 1
            _PLACES[where] = count
            if count > PER_PLACE:
                if count == PER_PLACE + 1:
                    append_bridge_log(f'[{where}] further failures of this kind are not written in this run')
                return False
            trace = short_trace(error)
            append_bridge_log(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {line}' + ('\n' + trace if trace else ''))
            _echo(line)
            return True
    except Exception:           # noqa: BLE001 - the helper that reports failures is the one that never fails
        return False


def start_bridge_log() -> None:
    """At the bridge's start: bridge.log is cut to its last `KEEP_BYTES`, and the uncaught errors of every thread are written to it
    (`threading.excepthook`, `sys.excepthook`)."""
    try:
        _BRIDGE_STATE['cut'] = True
        cut(bridge_log_path())
    except (OSError, ValueError):
        pass
    if _BRIDGE_STATE.get('hooks'):
        return
    _BRIDGE_STATE['hooks'] = True
    import threading
    previous_thread, previous_main = threading.excepthook, sys.excepthook

    def thread_hook(args):
        if args.exc_value is not None and not issubclass(args.exc_type, SystemExit):
            record_failure(f'thread {getattr(args.thread, "name", "?")}', args.exc_value)
        previous_thread(args)

    def main_hook(kind, value, trace):
        if value is not None and not issubclass(kind, (SystemExit, KeyboardInterrupt)):
            record_failure('uncaught', value)
        previous_main(kind, value, trace)
    threading.excepthook, sys.excepthook = thread_hook, main_hook


def record_exception(where: str) -> bool:
    """`record_failure` for the exception being handled (in an `except`): what `traceback.print_exc()` did, in bridge.log."""
    error = sys.exc_info()[1]
    return record_failure(where, error) if error is not None else False


def swallowed(where: str, error: BaseException, *expected) -> None:
    """A failure that stops nothing on purpose and that nobody is told: it leaves its line and short trace in
    datas/logs/bridge.log (every platform, source or exe) and its line on stderr when there is one (`record_failure`). Silent
    for what is normal there (offline, a file in use: OSError, and the kinds `expected`). Never raises."""
    if isinstance(error, (OSError, *expected)):
        return
    record_failure(where, error)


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
    """Writes what the conversion of `title` said in the log panel (`lines`, as the panel shows them: always English, whatever
    the interface's language; `language` is only the one the core wrote them in), then its outcome and, for a failure, the Python trace, to `<title>-<date-time>.log`; returns the file, None when
    it cannot be written (the conversion is never stopped for it). A long log keeps its end, where a failure is."""
    from . import __version__
    from .i18n import log_back, log_text
    path = _new_log(Path(folder) if folder is not None else conversions_folder(), title)
    if path is None:
        return None
    message = str(result.get('message') or '').strip()
    text = [f'Retro-Recomp {__version__}: {title}', time.strftime('%Y-%m-%d %H:%M:%S'),
            f"ROM: {result.get('rom', '')}", f"System: {result.get('system', '')}", '']
    english = lambda line: log_text(log_back(str(line), language), 'en')      # the file says what the log panel said: English in every language
    text += [english(line) for line in lines]
    text += ['', f"Result: {result.get('status', '')}" + (f': {english(message)}' if message else '')]
    if trace:
        text += ['', trace.rstrip()]
    try:
        path.write_text('\n'.join(text) + '\n', encoding='utf-8', errors='backslashreplace')      # a Linux file name need not be UTF-8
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
