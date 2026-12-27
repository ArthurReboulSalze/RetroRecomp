"""Starts a program of « Other » (other_programs.py) and says when it has ended, the programs it started included.

- Windows: the program begins inside a job object of its own (it is created stopped, put in the job, then let go, so that nothing it starts is missed), and
  it has ended when the job is empty: a launcher that starts its game and leaves is followed. The job has no limit: closing Retro-Recomp ends nothing. One that asks
  for administrator rights is started through the shell, where Windows asks; that process alone is followed.
- Linux: a session of its own and a mark in its environment, both kept by what it starts.
- What cannot be followed: a program that hands over to one already running (Steam open), and a launcher's address. They are said to have ended at once, and the
  window waits a moment all the same (ui_bridge_programs.LEAST_HELD).

A test run never reaches a launcher, a browser or Windows' question about administrator rights: `outside` refuses it outright.

Nothing here goes through a shell's command line, but a `.bat` or `.cmd`, which only `cmd.exe` runs."""
from __future__ import annotations

import contextlib
import ctypes
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import threading

from . import run_priority
from .other_programs import LINK, Refused, file_allowed, here, link_allowed
from .paths import running_tests

MARK = 'RETRO_RECOMP_STARTED'
_starting = threading.Lock()


class Cancelled(Exception):
    """Windows asked for administrator rights and the player said no."""


def outside(what):
    """Before anything that leaves for a program of the player's PC that nobody chose here. A test run, and a converter started by one (its window's tests, a
    probe: RETRO_RECOMP_SINGLE_INSTANCE=0), stop there: on 27 December 2026 a test opened the owner's own Steam."""
    if running_tests() or os.environ.get('RETRO_RECOMP_SINGLE_INSTANCE') == '0':
        raise RuntimeError(f'A test run never reaches {what}.')


class Ended:
    """Nothing to follow."""
    followed = False

    def ended(self) -> bool:
        return True

    def leave(self):
        """It is not followed any more, whether or not it has ended."""


# Set by the window for its converter's own streams (gui/src/bridge.rs), and by the build tools for theirs.
OURS = ('PYTHONIOENCODING', 'ZIG_GLOBAL_CACHE_DIR')


def environment(environ=None) -> dict:
    """What the program is given: the system's variables, without what belongs to Retro-Recomp or to its packaged program, and without its
    build tools (updater.use_installed_tools puts them first on PATH): a program would find our compiler's libraries before its own."""
    from .toolchain import tools_directory
    environ = os.environ if environ is None else environ
    kept = {key: value for key, value in environ.items()
            if not key.upper().startswith(('RETRO_RECOMP_', '_PYI_', '_MEIPASS', 'PYINSTALLER_')) and key.upper() not in OURS}
    tools = os.path.normcase(os.path.abspath(tools_directory()))
    for key in [key for key in kept if key.upper() == 'PATH']:
        folders = [folder for folder in kept[key].split(os.pathsep) if folder]
        kept[key] = os.pathsep.join(folder for folder in folders if not (os.path.normcase(os.path.abspath(folder)) + os.sep).startswith(tools + os.sep))
    return kept


def start(program, owner=0):
    """Start it; the answer's `ended()` says when it and what it started are over. Refused('other_gone') when its file is not there. `owner`: the window
    over which Windows asks its question about administrator rights."""
    if program.kind == LINK:
        if here() != 'windows' or not link_allowed(program.target):
            raise Refused('other_start_failed')
        try:
            open_link(program.target)
        except OSError:
            raise Refused('other_no_launcher') from None
        return Ended()
    if not file_allowed(program.target, here()):
        raise Refused('other_start_failed')
    if not os.path.isfile(program.target):
        raise Refused('other_gone')
    folder = program.folder if program.folder and os.path.isdir(program.folder) else str(Path(program.target).parent)
    try:
        return _windows(program, folder, owner) if here() == 'windows' else _linux(program, folder)
    except OSError:
        raise Refused('other_start_failed') from None


# --- Windows ---------------------------------------------------------------------------------------------------------

CREATE_SUSPENDED, CREATE_NEW_CONSOLE = 0x4, 0x10
ELEVATION_REQUIRED, CANCELLED = 740, 1223


def command(program) -> tuple:
    """(what the system opens, the command line it is given)."""
    words = f' {program.arguments}' if program.arguments else ''
    if program.target.lower().endswith(('.bat', '.cmd')):
        # its path through a variable: cmd replaces the %words% of a line, once, and never those of what it put there
        shell = system_program('cmd.exe')
        return shell, f'"{shell}" /d /v:off /c ""%{BATCH}%"{words}"'
    return program.target, f'"{program.target}"{words}'


BATCH = 'RETRO_RECOMP_BATCH'


def system_program(name) -> str:
    return os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', name)


def link_opener(address) -> tuple:
    """(the system's program that opens an address, the words before it). OSError when no launcher is there for it."""
    outside('a launcher')
    import winreg
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, address.partition(':')[0]) as known:
        winreg.QueryValueEx(known, 'URL Protocol')
    return system_program('rundll32.exe'), 'url.dll,FileProtocolHandler'


def open_link(address):
    """A launcher's address, opened by the system from a process of its own: what it starts is given what a program is, not our environment, our libraries
    or the low priority of a conversion."""
    opener, words = link_opener(address)
    with _apart():
        process = subprocess.Popen(f'"{opener}" {words} {address}', executable=opener, env=environment(), creationflags=run_priority.player_flags(),
                                   startupinfo=_shown())
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(5)                 # it hands the address over and leaves


@contextlib.contextmanager
def _apart():
    """Around the creation of a process: the packaged program's folder of libraries, which it would inherit, is not searched meanwhile. One at a time."""
    frozen = getattr(sys, '_MEIPASS', None)
    with _starting:
        if frozen:
            _kernel().SetDllDirectoryW(None)
        try:
            yield
        finally:
            if frozen:
                _kernel().SetDllDirectoryW(frozen)


def _kernel():
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.restype, kernel.CreateJobObjectW.argtypes = wintypes.HANDLE, [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.SetDllDirectoryW.argtypes = [wintypes.LPCWSTR]
    return kernel


class _Accounting(ctypes.Structure):
    """JOBOBJECT_BASIC_ACCOUNTING_INFORMATION."""
    _fields_ = [('user', ctypes.c_int64), ('kernel', ctypes.c_int64), ('period_user', ctypes.c_int64), ('period_kernel', ctypes.c_int64),
                ('faults', ctypes.c_uint32), ('processes', ctypes.c_uint32), ('active', ctypes.c_uint32), ('terminated', ctypes.c_uint32)]


class _Job:
    """A program and all that it started."""
    followed = True

    def __init__(self, process, job):
        self.process, self.job, self.over = process, job, False

    def ended(self) -> bool:
        if self.over:
            return True
        left = self.process.poll() is not None
        if self.job:
            now = _Accounting()
            if _kernel().QueryInformationJobObject(self.job, 1, ctypes.byref(now), ctypes.sizeof(now), None):
                left = left and now.active == 0
        self.over = left
        if left:
            self.leave()
        return left

    def leave(self):
        """The job goes with its last process: closing its handle ends none."""
        if self.job:
            _kernel().CloseHandle(self.job)
            self.job = None


class _Elevated:
    """A program started with administrator rights: its process alone, when Windows gives it."""
    followed = True

    def __init__(self, handle):
        self.handle = handle

    def ended(self) -> bool:
        if self.handle and _kernel().WaitForSingleObject(self.handle, 0) == 0x102:     # WAIT_TIMEOUT: it runs
            return False
        self.leave()
        return True

    def leave(self):
        if self.handle:
            _kernel().CloseHandle(self.handle)
            self.handle = None


def _windows(program, folder, owner):
    opened, line = command(program)
    kernel = _kernel()
    given = environment()
    if BATCH in line:
        given[BATCH] = program.target
    process = None
    with _apart():
        job = kernel.CreateJobObjectW(None, None)
        try:
            process = subprocess.Popen(line, executable=opened, cwd=folder, env=given,
                                       creationflags=CREATE_SUSPENDED | CREATE_NEW_CONSOLE | run_priority.player_flags(), startupinfo=_shown())
        except OSError as error:
            if job:
                kernel.CloseHandle(job)
            if error.winerror != ELEVATION_REQUIRED:
                raise
        if process is not None:
            try:
                if job and not kernel.AssignProcessToJobObject(job, int(process._handle)):
                    kernel.CloseHandle(job)
                    job = None
            finally:
                ntdll = ctypes.WinDLL('ntdll')
                ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
                ntdll.NtResumeProcess(int(process._handle))
    if process is None:                 # Windows asks the player, for as long as they take: nothing of ours is held meanwhile
        return _elevated(program, folder, owner)
    return _Job(process, job)


def _shown():
    """None: as the program shows itself. A test puts a hidden window here."""
    return None


class _Execute(ctypes.Structure):
    """SHELLEXECUTEINFOW."""
    _fields_ = [('size', ctypes.c_uint32), ('mask', ctypes.c_ulong), ('window', ctypes.c_void_p), ('verb', ctypes.c_wchar_p), ('file', ctypes.c_wchar_p),
                ('parameters', ctypes.c_wchar_p), ('directory', ctypes.c_wchar_p), ('show', ctypes.c_int), ('instance', ctypes.c_void_p),
                ('list', ctypes.c_void_p), ('name', ctypes.c_wchar_p), ('key', ctypes.c_void_p), ('hot', ctypes.c_uint32), ('icon', ctypes.c_void_p),
                ('process', ctypes.c_void_p)]


def _shell_execute(request) -> int:
    """0, or the error of the system."""
    outside('Windows\' question about administrator rights')
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    ctypes.windll.ole32.CoInitializeEx(None, 2)
    return 0 if shell.ShellExecuteExW(ctypes.byref(request)) else ctypes.get_last_error() or 1


def _elevated(program, folder, owner):
    request = _Execute(size=ctypes.sizeof(_Execute), mask=0x40 | 0x100 | 0x400,        # its process; no return before it began; no message of the shell
                       window=owner or None, file=program.target, parameters=program.arguments or None, directory=folder, show=1)
    error = _shell_execute(request)
    if error == CANCELLED:
        raise Cancelled
    if error:
        raise OSError(error, 'ShellExecuteEx')
    return _Elevated(request.process)


# --- Linux -----------------------------------------------------------------------------------------------------------

class _Session:
    """A program and all that it started: its session, or the mark they were given."""
    followed = True

    def __init__(self, process, mark):
        self.process, self.mark, self.over = process, f'{MARK}={mark}'.encode(), False

    def alive(self) -> bool:
        for folder in Path('/proc').iterdir():
            if not folder.name.isdigit():
                continue
            try:
                # after the name in parentheses, which may hold anything: state, parent, group, session
                state, _, _, session = (folder / 'stat').read_bytes().rpartition(b')')[2].split()[:4]
                if state in (b'Z', b'X'):
                    continue
                if int(session) == self.process.pid or self.mark in (folder / 'environ').read_bytes().split(b'\0'):
                    return True
            except (OSError, ValueError):
                continue
        return False

    def leave(self):
        """Nothing is held for it."""

    def ended(self) -> bool:
        self.over = self.over or self.process.poll() is not None and not self.alive()
        return self.over


def _linux(program, folder):
    mark = secrets.token_hex(8)
    process = subprocess.Popen([program.target, *shlex.split(program.arguments)], cwd=folder, env={**environment(), MARK: mark}, start_new_session=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return _Session(process, mark)
