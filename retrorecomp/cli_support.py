"""The command line's shared parts: exit codes, the versioned JSON envelope, the console of a packaged Windows program, the
priority of heavy work and how a game is named on the command line (docs/COMMAND_LINE.md).

Interface module: nothing here changes what a game is or does, so no stamp reads it.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# The exit codes (docs/COMMAND_LINE.md). `play` is the exception: it returns the game's own code.
OK = 0
FAILED = 1            # anything unexpected (a file that cannot be written, a bug)
USAGE = 2             # a wrong or missing option (argparse's own code)
MISSING_DEPENDENCY = 3   # a compiler, a pinned source or a tool is missing: `setup`, or install what is named
CONVERSION_FAILED = 4    # a conversion ended in an error, or a batch had at least one
REFUSED = 5           # the input is refused: not a game of this converter, no such game, a choice that is not offered
NETWORK_UNAVAILABLE = 6  # the service or the host could not be reached
EXIT_CODES = {OK: 'ok', FAILED: 'failed', USAGE: 'usage', MISSING_DEPENDENCY: 'missing_dependency',
              CONVERSION_FAILED: 'conversion_failed', REFUSED: 'refused', NETWORK_UNAVAILABLE: 'network_unavailable'}
SCHEMA = 3


def envelope(command: str, code: int, result=None, error: str | None = None, status: str | None = None) -> dict:
    """The one object `--json` prints on stdout: {"schema": 3, "command", "ok", "exit_code", "status", "result", "error"}.
    Keys never change inside a schema; a new key means a new schema number."""
    return {'schema': SCHEMA, 'command': command, 'ok': code == OK, 'exit_code': code,
            'status': status or EXIT_CODES.get(code, 'failed'), 'result': result,
            'error': {'message': error} if error else None}


def emit(args, command: str, result, text=None, code: int = OK, status: str | None = None) -> int:
    """Say a command's answer: the envelope on stdout under --json, else `text` (a string or a function of `result`), else the
    result as indented JSON. Returns `code`."""
    if getattr(args, 'json', False):
        print(json.dumps(envelope(command, code, result, status=status), indent=2, ensure_ascii=False), file=vars(args).get('answer'))
    elif text is None:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(text(result) if callable(text) else text)
    return code


def fail(args, command: str, code: int, message: str, result=None) -> int:
    """A refusal or a failure: the envelope under --json (the message in `error`), else one line on stderr."""
    if getattr(args, 'json', False):
        print(json.dumps(envelope(command, code, result, message), indent=2, ensure_ascii=False), file=vars(args).get('answer'))
    else:
        print('Retro-Recomp: ' + message, file=sys.stderr)
    return code


def exit_code_for(error: BaseException) -> int:
    """The exit code of an error the command line reports: a missing compiler or pinned source, a refused input, a network
    that cannot be reached, a conversion that failed, else FAILED."""
    import urllib.error
    from .core import ConversionError
    if isinstance(error, ConversionError):
        cause = type(error.__cause__).__name__ if error.__cause__ is not None else ''
        missing = str(error).startswith('Missing Linux build tools') or cause == 'ToolchainError'
        return MISSING_DEPENDENCY if missing else CONVERSION_FAILED
    if isinstance(error, (ValueError, FileNotFoundError, IsADirectoryError, NotADirectoryError)):
        return REFUSED
    if isinstance(error, (urllib.error.URLError, ConnectionError, TimeoutError)):
        return NETWORK_UNAVAILABLE if not isinstance(error, TimeoutError) else FAILED
    return FAILED


def keep_stdout(args) -> None:
    """Under --json stdout is for the envelope alone (`emit`, `fail`): whatever else a module prints there goes to stderr. A first conversion's
    « Downloading pinned … » came before the envelope, on several machines."""
    if getattr(args, 'json', False):
        args.answer, sys.stdout = sys.stdout, sys.stderr


def give_stdout_back(args) -> None:
    if vars(args).get('answer') is not None:
        sys.stdout, args.answer = args.answer, None


def log_line(args):
    """Where a command's progress lines go: stdout, or stderr under --json so stdout holds the envelope alone."""
    stream = sys.stderr if getattr(args, 'json', False) else sys.stdout
    return lambda text: print(text, file=stream)


# ---- the console of a packaged Windows program ---------------------------------------------------------------------------

def attach_console(argv=None) -> str:
    """The packaged Windows program is a windowed one (no console of its own), so its stdout and stderr are None and a
    terminal shows nothing. For a command-line command (anything but the window and the internal `_...` commands) it
    attaches to the console of the process that started it and points stdout and stderr there, or keeps a redirection
    the shell made (`> file`, `| more`). Returns what it did: 'redirected', 'console', 'null' or '' (nothing to do: not a
    packaged Windows program, or no command-line command). cmd.exe does not wait for a windowed program: `start /wait`
    (or PowerShell's `Start-Process -Wait`, or piping its output) is how a script gets the exit code."""
    argv = sys.argv[1:] if argv is None else argv
    if os.name != 'nt' or not getattr(sys, 'frozen', False):
        return ''
    if not argv or argv[0] in ('gui',) or argv[0].startswith('_'):
        return ''
    import ctypes
    kernel = ctypes.windll.kernel32
    attached = bool(kernel.AttachConsole(-1))        # ATTACH_PARENT_PROCESS
    if not attached and _started_by_one_file():
        # unpacked from the one file (gui/src/runtime.rs), whose window program has no console either: the console is
        # that of the process that started it
        starter = _parent_of(os.getppid())
        attached = bool(starter and kernel.AttachConsole(starter))
    how = ''
    for name, handle_id in (('stdout', -11), ('stderr', -12)):
        stream, how_one = _open_standard_stream(kernel, handle_id, attached)
        setattr(sys, name, stream)
        setattr(sys, '__' + name + '__', stream)
        how = how or how_one
    return how


def _started_by_one_file() -> bool:
    from .paths import LAUNCHER_VARIABLE
    return bool(os.environ.get(LAUNCHER_VARIABLE))


def _parent_of(pid: int) -> int | None:
    """The process that started process `pid` (Windows), or None."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):                       # PROCESSENTRY32W
        _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('process', wintypes.DWORD),
                    ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD),
                    ('parent', wintypes.DWORD), ('priority', ctypes.c_long), ('flags', wintypes.DWORD),
                    ('name', ctypes.c_wchar * 260)]
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)   # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return None
    try:
        entry = Entry()
        entry.size = ctypes.sizeof(Entry)
        found = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while found:
            if entry.process == pid:
                return entry.parent or None
            found = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return None


def _open_standard_stream(kernel, handle_id: int, attached: bool):
    """A text stream for one standard handle: the shell's redirection when there is one, else the console, else nowhere."""
    import msvcrt
    handle = kernel.GetStdHandle(handle_id)
    if handle not in (None, 0, -1, 0xFFFFFFFF) and kernel.GetFileType(handle) in (1, 3):    # a disk file or a pipe
        try:
            descriptor = msvcrt.open_osfhandle(handle, os.O_WRONLY)
            return os.fdopen(descriptor, 'w', encoding='utf-8', errors='replace', buffering=1), 'redirected'
        except OSError:
            pass
    if attached:
        try:
            return open('CONOUT$', 'w', encoding='utf-8', errors='replace', buffering=1), 'console'
        except OSError:
            pass
    return open(os.devnull, 'w', encoding='utf-8'), 'null'


def lower_priority() -> bool:
    """`--low-priority`: this process and the compilers and games it starts run behind the player's own work (below-normal on
    Windows, nice 10 elsewhere). True when it took effect."""
    try:
        if os.name == 'nt':
            import ctypes
            kernel = ctypes.windll.kernel32
            return bool(kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x00004000))   # BELOW_NORMAL_PRIORITY_CLASS
        os.nice(10)
        return True
    except (OSError, AttributeError):
        return False


# ---- naming a game ---------------------------------------------------------------------------------------------------------

class Ambiguous(ValueError):
    """More than one game answers to the name: `choices` lists them."""

    def __init__(self, choices):
        super().__init__('several games match')
        self.choices = choices


def find_game(inventory, name: str, system: str | None = None):
    """The game of the collection a command line names, or None: an executable path (as the list records it, or any path of
    an exported game found in it), else a title, whole and then as a part, without case. Raises Ambiguous when several
    games answer; `system` narrows to one console's id."""
    games = [game for game in inventory.snapshot() if not system or game.system == system]
    path = Path(name).expanduser()
    if path.suffix or path.exists():
        key = os.path.normcase(os.path.abspath(path))
        for game in games:
            if game.key == key:
                return game
    wanted = name.casefold().strip()
    for matches in ([g for g in games if g.title.casefold() == wanted],
                    [g for g in games if Path(g.executable).stem.casefold() == wanted],
                    [g for g in games if wanted in g.title.casefold()]):
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise Ambiguous(matches)
    return None
